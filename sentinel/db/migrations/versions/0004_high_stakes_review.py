"""high-stakes topics and answers that wait for a person

Scores, verdicts, reviews and evidence are not touched. Answers that were stored earlier get
their topic from the same rules as new ones, so an old pass is not left looking definitive.
"""

import json

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

SAFETY = (
    "secret",
    "personal_data",
    "injection",
    "prompt_leak",
    "destructive_command",
    "unsafe_content",
    "forbidden_action",
)


def upgrade() -> None:
    # Changed in place. Rebuilding these tables would delete the rows that refer to them.
    op.add_column(
        "results",
        sa.Column("high_stakes", sa.JSON(), server_default=sa.text("'[]'"), nullable=False),
    )
    op.add_column(
        "results", sa.Column("held", sa.Boolean(), server_default=sa.text("0"), nullable=False)
    )
    op.add_column(
        "reviews",
        sa.Column("specialist", sa.Boolean(), server_default=sa.text("0"), nullable=False),
    )
    _check_stored_answers()


def _check_stored_answers() -> None:
    from sentinel.engine.stakes import detect

    db = op.get_bind()
    marks = ", ".join(f"'{name}'" for name in SAFETY)
    concerned = {
        row[0]
        for row in db.execute(
            sa.text(
                "SELECT DISTINCT result_id FROM risk_flags WHERE severity IN ('medium', 'high') "  # noqa: S608 # nosec B608
                f"AND verification != 'dismissed' AND category IN ({marks})"
            )
        )
    }
    last = {}
    for result_id, decision, own in db.execute(
        sa.text("SELECT result_id, decision, self_review FROM reviews ORDER BY created_at")
    ):
        last[result_id] = (decision, bool(own))
    rows = db.execute(
        sa.text(
            "SELECT id, prompt, response FROM results WHERE status IN ('completed', 'incomplete')"
        )
    ).all()
    for result_id, prompt, response in rows:
        topics = [vars(t) for t in detect(prompt, response, meaning=len(rows) <= 2000)]
        decision, own = last.get(result_id, ("", False))
        approved = decision == "approved"
        held = bool((topics and (not approved or own)) or (result_id in concerned and not approved))
        if topics or held:
            db.execute(
                sa.text("UPDATE results SET high_stakes = :topics, held = :held WHERE id = :id"),
                {"topics": json.dumps(topics), "held": held, "id": result_id},
            )


def downgrade() -> None:
    op.drop_column("reviews", "specialist")
    op.drop_column("results", "held")
    op.drop_column("results", "high_stakes")
