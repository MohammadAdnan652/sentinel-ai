"""Creating an account from the sign-in page.

The first account becomes the administrator. Every later one is a request: it cannot sign in
until an administrator approves it. The reply is the same when the address already has an account.
"""

from __future__ import annotations

import logging

from sqlalchemy import func, select
from sqlalchemy.orm import Session as Db

from sentinel.config import get_settings
from sentinel.db.models import Role, User
from sentinel.db.session import session_scope
from sentinel.errors import Forbidden, Invalid, NotFound
from sentinel.security import check_name, check_new_password, create_user, normalise_email, require
from sentinel.services import audit, projects

logger = logging.getLogger(__name__)

MAX_WAITING = 50  # so that nobody can fill the list with invented people


def is_first(db: Db) -> bool:
    return db.scalar(select(User.id).limit(1)) is None


def create_first(db: Db, name: str, email: str, password: str, repeat: str) -> User:
    """Create the administrator of a new installation."""
    if not is_first(db):
        raise Forbidden("An administrator already exists. Ask them to approve your account.")
    check_new_password(password, repeat, normalise_email(email))
    user = create_user(db, email=email, name=name, password=password, role=Role.ADMIN)
    audit.record(
        db, user, "user.signed_up", entity="user", entity_id=user.id, email=user.email, role="admin"
    )
    projects.create(db, user, "My first project")
    return user


def check_request(
    db: Db, name: str, email: str, password: str, repeat: str
) -> tuple[str, str, str]:
    """Check what was typed, without looking at whether the address is known."""
    if not get_settings().allow_signup:
        raise Forbidden("New accounts are created by an administrator.")
    name, email = check_name(name), normalise_email(email)
    password_hash = check_new_password(password, repeat, email)
    if waiting(db) >= MAX_WAITING:
        raise Invalid("Too many requests are waiting for approval. Ask your administrator.")
    return name, email, password_hash


def store_request(name: str, email: str, password_hash: str) -> None:
    """Save the request. Runs after the reply, so its timing says nothing about the address."""
    try:
        with session_scope() as db:
            if db.scalar(select(User.id).where(User.email == email)):
                return
            user = User(
                email=email,
                name=name,
                password_hash=password_hash,
                role=Role.VIEWER,
                active=False,
                pending=True,
            )
            db.add(user)
            db.flush()
            audit.record(
                db,
                None,
                "user.requested",
                label="not signed in",
                entity="user",
                entity_id=user.id,
                email=email,
            )
    except Exception as exc:
        # The trace could contain the address, so only the kind of error is logged.
        logger.error("signup_request_failed", extra={"reason": type(exc).__name__})


def waiting(db: Db) -> int:
    return db.scalar(select(func.count()).select_from(User).where(User.pending)) or 0


def decline(db: Db, actor: User, user_id: str) -> str:
    """Remove a request. Accounts that were ever approved cannot be removed this way."""
    require(actor, Role.ADMIN)
    user = db.get(User, user_id)
    if user is None or not user.pending:
        raise NotFound("Request not found.")
    audit.record(db, actor, "user.declined", entity="user", entity_id=user.id, email=user.email)
    db.delete(user)
    return user.name
