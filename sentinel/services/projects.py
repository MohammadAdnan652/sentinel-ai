"""Projects are the unit of data isolation: people see only projects they belong to."""

from __future__ import annotations

from sqlalchemy import Select, delete, select
from sqlalchemy.orm import Session as Db

from sentinel.db.models import Project, ProjectMember, Role, User
from sentinel.errors import Invalid, NotFound
from sentinel.security import can, require
from sentinel.services import audit


def visible_ids(user: User) -> Select[str]:
    """Subquery of project ids the user may read. Admins see every project."""
    if can(user, Role.ADMIN):
        return select(Project.id)
    return select(ProjectMember.project_id).where(ProjectMember.user_id == user.id)


def visible(db: Db, user: User) -> list[Project]:
    query = select(Project).where(Project.id.in_(visible_ids(user)))
    return list(db.scalars(query.order_by(Project.is_sample, Project.name)))


def get(db: Db, user: User, project_id: str) -> Project:
    """Other people's projects look exactly like projects that do not exist."""
    query = select(Project).where(Project.id == project_id, Project.id.in_(visible_ids(user)))
    if project := db.scalar(query):
        return project
    raise NotFound("Project not found.")


def create(
    db: Db, user: User, name: str, description: str = "", *, is_sample: bool = False
) -> Project:
    require(user, Role.REVIEWER)
    name, description = name.strip(), description.strip()
    if not 1 <= len(name) <= 120 or len(description) > 500:
        raise Invalid("Enter a name of up to 120 and a description of up to 500 characters.")
    if db.scalar(select(Project.id).where(Project.name == name)):
        raise Invalid("A project with this name already exists.")
    project = Project(name=name, description=description, is_sample=is_sample)
    db.add(project)
    db.flush()
    db.add(ProjectMember(project_id=project.id, user_id=user.id))
    audit.record(
        db, user, "project.created", entity="project", entity_id=project.id,
        project_id=project.id, name=name,
    )  # fmt: skip
    return project


def members(db: Db, project_id: str) -> list[User]:
    query = select(User).join(ProjectMember).where(ProjectMember.project_id == project_id)
    return list(db.scalars(query.order_by(User.name)))


def set_member(db: Db, actor: User, project_id: str, user_id: str, *, member: bool) -> None:
    require(actor, Role.ADMIN)
    project, user = get(db, actor, project_id), db.get(User, user_id)
    if user is None:
        raise NotFound("User not found.")
    current = db.get(ProjectMember, (project.id, user.id))
    if member and current is None:
        db.add(ProjectMember(project_id=project.id, user_id=user.id))
    elif not member and current is not None:
        db.execute(
            delete(ProjectMember).where(
                ProjectMember.project_id == project.id, ProjectMember.user_id == user.id
            )
        )
    else:
        return
    audit.record(
        db, actor, "project.member_added" if member else "project.member_removed",
        entity="project", entity_id=project.id, project_id=project.id, member=user.email,
    )  # fmt: skip
