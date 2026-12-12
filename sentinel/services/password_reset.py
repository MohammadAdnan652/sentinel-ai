"""Password reset by email.

Links are single use and expire. Only a hash of each token is stored. Nothing here tells the
person asking whether an account exists: `deliver` runs after they already have their answer.
"""

from __future__ import annotations

import logging
import secrets
from datetime import timedelta
from typing import cast

from sqlalchemy import CursorResult, delete, func, select, update
from sqlalchemy.orm import Session as Db

from sentinel import mail
from sentinel.config import get_settings
from sentinel.db.models import PasswordReset, User, utcnow
from sentinel.db.session import session_scope
from sentinel.errors import Invalid
from sentinel.security import (
    check_new_password,
    digest,
    end_all_sessions,
    normalise_email,
    password_matches,
)
from sentinel.services import audit

logger = logging.getLogger(__name__)

MAX_PER_HOUR = 3  # for one account, so nobody can flood an inbox


class InvalidLink(Invalid):
    def __init__(self) -> None:
        super().__init__("This reset link is not valid. It may have expired or been used already.")


def deliver(email: str) -> None:
    """Send a link if the address belongs to an active account. Runs in the background."""
    try:
        with session_scope() as db:
            found = issue(db, email)
        if found:
            user, token = found
            mail.send(user.email, "Reset your SENTINEL AI password", _link_text(token))
    except mail.MailError as exc:
        logger.error("reset_email_failed", extra={"reason": str(exc)})
    except Exception as exc:
        # The trace could contain the address, so only the kind of error is logged.
        logger.error("reset_request_failed", extra={"reason": type(exc).__name__})


def issue(db: Db, email: str) -> tuple[User, str] | None:
    """Create a token for an active account, or return None."""
    now = utcnow()
    db.execute(delete(PasswordReset).where(PasswordReset.created_at < now - timedelta(days=1)))
    user = db.scalar(select(User).where(User.email == normalise_email(email)))
    if user is None or not user.active:
        return None
    recent = select(func.count()).where(
        PasswordReset.user_id == user.id, PasswordReset.created_at > now - timedelta(hours=1)
    )
    if (db.scalar(recent) or 0) >= MAX_PER_HOUR:
        logger.warning("reset_limit_reached", extra={"user_id": user.id})
        return None
    token = secrets.token_urlsafe(32)
    db.add(
        PasswordReset(
            token_hash=digest(token),
            user_id=user.id,
            expires_at=now + timedelta(minutes=get_settings().reset_minutes),
        )
    )
    audit.record(
        db, None, "user.reset_requested", label="not signed in", entity="user", entity_id=user.id
    )
    return user, token


def find(db: Db, token: str) -> User:
    """The account a usable link belongs to. Looking does not use the link up."""
    record = db.get(PasswordReset, digest(token[:200]))
    if record is None or record.used_at or record.expires_at <= utcnow() or not record.user.active:
        raise InvalidLink
    return record.user


def complete(db: Db, token: str, password: str, repeat: str) -> User:
    """Set the new password, use the link up and sign the account out everywhere."""
    user = find(db, token)
    new_hash = check_new_password(password, repeat, user.email)
    if password_matches(user, password):
        raise Invalid("Choose a password that is different from your current one.")
    # One statement decides who uses the link, so two requests at once cannot both succeed.
    used = cast(
        "CursorResult[None]",
        db.execute(
            update(PasswordReset)
            .where(
                PasswordReset.token_hash == digest(token),
                PasswordReset.used_at.is_(None),
                PasswordReset.expires_at > utcnow(),
            )
            .values(used_at=utcnow())
        ),
    )
    if used.rowcount != 1:
        raise InvalidLink
    user.password_hash = new_hash
    cancel_all(db, user)
    end_all_sessions(db, user)
    audit.record(db, user, "user.password_reset", entity="user", entity_id=user.id)
    return user


def cancel_all(db: Db, user: User) -> None:
    """Make every outstanding link for this account useless."""
    db.execute(
        update(PasswordReset)
        .where(PasswordReset.user_id == user.id, PasswordReset.used_at.is_(None))
        .values(used_at=utcnow())
    )


def confirm_by_email(email: str) -> None:
    """Tell the owner their password changed, in case it was not them."""
    try:
        mail.send(email, "Your SENTINEL AI password was changed", _CHANGED_TEXT)
    except mail.MailError as exc:
        logger.error("reset_notice_failed", extra={"reason": str(exc)})


def _link_text(token: str) -> str:
    settings = get_settings()
    # The address comes from the settings. A request's Host header could be forged.
    link = f"{settings.public_url}/reset-password?token={token}"
    return (
        "Someone asked to reset the password of your SENTINEL AI account.\n\n"
        f"To choose a new password, open this link within {settings.reset_minutes} minutes. "
        f"It works once.\n\n{link}\n\n"
        "If this was not you, ignore this email. Your password stays the same.\n"
    )


_CHANGED_TEXT = (
    "The password of your SENTINEL AI account was just changed, and every device was signed out."
    "\n\nIf this was not you, tell your administrator straight away. They can deactivate the "
    "account and any API tokens it has.\n"
)
