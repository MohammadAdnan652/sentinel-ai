"""Audit trail. Callers pass identifiers and labels, never document text or secrets."""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session as Db

from sentinel.db.models import AuditEvent, User


def record(
    db: Db,
    actor: User | None,
    action: str,
    *,
    entity: str = "",
    entity_id: str = "",
    project_id: str | None = None,
    label: str = "system",  # shown when nobody is signed in
    **detail: Any,
) -> None:
    db.add(
        AuditEvent(
            actor_id=actor.id if actor else None,
            actor_label=actor.email if actor else label,
            action=action,
            entity=entity,
            entity_id=entity_id,
            project_id=project_id,
            detail=detail,
        )
    )


def search(
    db: Db,
    *,
    action: str = "",
    actor: str = "",
    start: date | None = None,
    end: date | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[AuditEvent], bool]:
    query = select(AuditEvent).order_by(AuditEvent.id.desc())
    if action:
        query = query.where(AuditEvent.action == action)
    if actor:
        query = query.where(AuditEvent.actor_label.contains(actor.strip().lower(), autoescape=True))
    if start:
        query = query.where(AuditEvent.at >= datetime.combine(start, time.min, UTC))
    if end:
        after = datetime.combine(end + timedelta(days=1), time.min, UTC)
        query = query.where(AuditEvent.at < after)
    rows = list(db.scalars(query.offset(offset).limit(limit + 1)))
    return rows[:limit], len(rows) > limit


def known_actions(db: Db) -> list[str]:
    return list(db.scalars(select(AuditEvent.action).distinct().order_by(AuditEvent.action)))
