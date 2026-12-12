"""Passwords, sessions, API tokens, permissions and rate limits."""

from __future__ import annotations

import hashlib
import re
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy import delete, select
from sqlalchemy.orm import Session as Db

from sentinel.config import get_settings
from sentinel.db.models import ApiToken, Role, Session, User, utcnow
from sentinel.errors import Forbidden, Invalid, TooManyRequests

MIN_PASSWORD = 12
_hasher = PasswordHasher()
# Verified when the account does not exist, so both cases take the same time.
_DUMMY_HASH = _hasher.hash(secrets.token_hex(16))
_EMAIL = re.compile(r"[^@\s]{1,64}@[^@\s]{1,189}")

# Each role includes everything the roles before it can do.
_RANK = {Role.VIEWER: 0, Role.EVALUATOR: 1, Role.REVIEWER: 2, Role.ADMIN: 3}


def can(user: User, needed: Role) -> bool:
    return _RANK[Role(user.role)] >= _RANK[needed]


def require(user: User, needed: Role) -> None:
    if not can(user, needed):
        raise Forbidden(f"This needs the {needed.value} role. Your role is {user.role}.")


def digest(token: str) -> str:
    # Tokens carry 256 random bits, so a fast hash is enough.
    return hashlib.sha256(token.encode()).hexdigest()


def normalise_email(email: str) -> str:
    email = email.strip().lower()
    if not _EMAIL.fullmatch(email):
        raise Invalid("Enter a valid email address.")
    return email


def hash_password(password: str, email: str = "") -> str:
    if len(password) < MIN_PASSWORD:
        raise Invalid(f"Use a password of at least {MIN_PASSWORD} characters.")
    if len(set(password)) < 5 or password.strip().lower() == email:
        raise Invalid("That password is too easy to guess. Choose another one.")
    if len(password) > 256:
        raise Invalid("Use a password of at most 256 characters.")
    return _hasher.hash(password)


def check_name(name: str) -> str:
    name = name.strip()
    if not 1 <= len(name) <= 120:
        raise Invalid("Enter a name of up to 120 characters.")
    return name


def check_new_password(password: str, repeat: str, email: str) -> str:
    """Check a password someone chose for themselves, and return its hash."""
    if password != repeat:
        raise Invalid("The two passwords do not match.")
    return hash_password(password, email)


def create_user(db: Db, *, email: str, name: str, password: str, role: str) -> User:
    email, name = normalise_email(email), check_name(name)
    if role not in set(Role):
        raise Invalid("Choose a valid role.")
    if db.scalar(select(User.id).where(User.email == email)):
        raise Invalid("An account with this email already exists.")
    user = User(email=email, name=name, password_hash=hash_password(password, email), role=role)
    db.add(user)
    db.flush()
    return user


def find_by_password(db: Db, email: str, password: str) -> User | None:
    """The account with this email and password, even if it may not sign in."""
    user = db.scalar(select(User).where(User.email == email.strip().lower()))
    stored = user.password_hash if user else _DUMMY_HASH
    try:
        _hasher.verify(stored, password[:256])
    except (VerificationError, InvalidHashError):
        return None
    return user


def authenticate(db: Db, email: str, password: str) -> User | None:
    user = find_by_password(db, email, password)
    return user if user and user.active else None


def password_matches(user: User, password: str) -> bool:
    try:
        return _hasher.verify(user.password_hash, password[:256])
    except (VerificationError, InvalidHashError):
        return False


def start_session(db: Db, user: User) -> str:
    db.execute(delete(Session).where(Session.expires_at < utcnow()))
    token = secrets.token_urlsafe(32)
    db.add(
        Session(
            token_hash=digest(token),
            user_id=user.id,
            csrf_token=secrets.token_urlsafe(32),
            expires_at=utcnow() + timedelta(hours=get_settings().session_hours),
        )
    )
    return token


def find_session(db: Db, token: str) -> Session | None:
    session = db.get(Session, digest(token))
    if session is None or session.expires_at < utcnow() or not session.user.active:
        return None
    return session


def end_session(db: Db, token: str) -> None:
    db.execute(delete(Session).where(Session.token_hash == digest(token)))


def end_all_sessions(db: Db, user: User) -> None:
    db.execute(delete(Session).where(Session.user_id == user.id))


def issue_api_token(db: Db, user: User, name: str) -> tuple[ApiToken, str]:
    """Return the record and the token. The token itself is shown once and never stored."""
    name = name.strip()
    if not 1 <= len(name) <= 80:
        raise Invalid("Enter a token name of up to 80 characters.")
    token = f"sntl_{secrets.token_urlsafe(32)}"
    record = ApiToken(user_id=user.id, name=name, token_hash=digest(token), prefix=token[:10])
    db.add(record)
    db.flush()
    return record, token


def find_api_user(db: Db, token: str) -> User | None:
    record = db.scalar(select(ApiToken).where(ApiToken.token_hash == digest(token)))
    if record is None or not record.user.active:
        return None
    record.last_used_at = utcnow()
    return record.user


class RateLimiter:
    """Sliding one-minute window, kept in memory. One process only (see SECURITY.md)."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def hit(self, key: str, limit: int) -> None:
        now = time.monotonic()
        with self._lock:
            if len(self._hits) > 10_000:
                self._hits = defaultdict(
                    deque, {k: v for k, v in self._hits.items() if v and now - v[-1] < 60}
                )
            hits = self._hits[key]
            while hits and now - hits[0] >= 60:
                hits.popleft()
            if len(hits) >= limit:
                wait = int(60 - (now - hits[0])) + 1
                raise TooManyRequests(f"Too many requests. Try again in {wait} seconds.")
            hits.append(now)

    def clear(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = RateLimiter()
