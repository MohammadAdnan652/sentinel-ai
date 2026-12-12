"""Schema, migration, append-only history and persistence."""

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DatabaseError, IntegrityError

from sentinel.db.models import AuditEvent, Base, Project, Result, Run, RunStatus
from sentinel.db.session import alembic_config, get_engine, reset_caches, session_scope
from sentinel.services import audit, runs


def test_migration_matches_the_models():
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext

    with get_engine().connect() as connection:
        assert compare_metadata(MigrationContext.configure(connection), Base.metadata) == []


def test_migration_can_be_undone_and_repeated():
    from alembic import command

    command.downgrade(alembic_config(), "base")
    with get_engine().connect() as connection:
        left = connection.execute(text("SELECT name FROM sqlite_master WHERE name = 'runs'"))
        assert left.all() == []
    command.upgrade(alembic_config(), "head")


@pytest.mark.parametrize(
    "statement", ["UPDATE audit_events SET action = 'x'", "DELETE FROM audit_events"]
)
def test_audit_events_cannot_be_changed(db, statement):
    audit.record(db, None, "test.event")
    db.commit()
    with pytest.raises(DatabaseError, match="append-only"):
        db.execute(text(statement))
    db.rollback()
    assert db.scalar(select(func.count()).select_from(AuditEvent)) == 1


def test_foreign_keys_are_enforced(db):
    with pytest.raises(IntegrityError):
        db.execute(
            text(
                "INSERT INTO chunks (id, document_id, ordinal, text, embedding) VALUES ('a','missing',0,'x',x'00')"
            )
        )
        db.commit()
    db.rollback()


def test_errors_do_not_contain_the_data(db):
    with pytest.raises(IntegrityError) as caught:
        db.execute(
            text(
                "INSERT INTO chunks (id, document_id, ordinal, text, embedding) VALUES (:a,'missing',0,:t,x'00')"
            ),
            {"a": "1", "t": "private words"},
        )
        db.commit()
    db.rollback()
    assert "private words" not in str(caught.value)


def run_for(user, project_id, db, **item):
    return runs.create(
        db,
        user,
        project_id,
        name="R",
        kind="single",
        items=[runs.Item(prompt="Q?", response="A short answer.", **item)],
        config=runs.parse_config({"metrics": ["safety", "format_compliance"]}),
    )


def test_results_survive_a_restart(make_user, make_project):
    user = make_user()
    project = make_project(user)
    with session_scope() as db:
        run_id = run_for(user, project, db, constraints={"format": "json"}).id
    runs.execute(run_id)
    reset_caches()  # new engine and connections, as after a restart
    with session_scope() as db:
        run = db.get_one(Run, run_id)
        assert run.status == "completed" and run.finished_at is not None
        assert {m.metric: m.score for m in run.results[0].metrics} == {
            "safety": 1,
            "format_compliance": 0,
        }
        assert run.config["local_models"] and run.config["weights"]


def test_a_failed_transaction_leaves_nothing_behind():
    with pytest.raises(RuntimeError), session_scope() as db:
        db.add(Project(name="Half done"))
        db.flush()
        raise RuntimeError
    with session_scope() as db:
        assert db.scalar(select(func.count()).select_from(Project)) == 0


def test_interrupted_runs_are_closed_at_startup(db, make_user, make_project):
    user = make_user()
    run = run_for(user, make_project(user), db)
    run.status = RunStatus.RUNNING
    db.flush()
    assert runs.fail_interrupted(db) == 1
    db.refresh(run)
    assert run.status == "failed" and run.error


def test_an_internal_error_marks_the_run_failed(make_user, make_project, monkeypatch):
    user = make_user()
    project = make_project(user)
    with session_scope() as db:
        run_id = run_for(user, project, db).id

    def boom(*_args, **_kwargs):
        raise RuntimeError("secret detail")

    monkeypatch.setattr(runs, "evaluate", boom)
    runs.execute(run_id)
    with session_scope() as db:
        run = db.get_one(Run, run_id)
        assert run.status == "failed" and "secret detail" not in run.error
        assert db.scalar(select(Result.status)) == "failed"


def test_other_databases_are_refused(settings):
    settings(SENTINEL_DATABASE_URL="postgresql://localhost/x")
    reset_caches()
    with pytest.raises(RuntimeError, match="Only SQLite"):
        get_engine()
