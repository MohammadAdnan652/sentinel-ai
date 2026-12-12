"""Outgoing email over SMTP. Addresses, message text and credentials are never logged."""

from __future__ import annotations

import smtplib
import ssl
from email.message import EmailMessage

from sentinel.config import Settings, get_settings

TIMEOUT_S = 10


class MailError(Exception):
    """The mail server refused or could not be reached. Holds no address or credential."""


def missing_settings(settings: Settings | None = None) -> list[str]:
    """Names of the settings that email still needs. Empty when email is configured."""
    settings = settings or get_settings()
    needed = {
        "SENTINEL_PUBLIC_URL": settings.public_url,
        "SENTINEL_SMTP_HOST": settings.smtp_host,
        "SENTINEL_SMTP_FROM": settings.smtp_from,
    }
    return [name for name, value in needed.items() if not value]


def _connect(settings: Settings) -> smtplib.SMTP:
    # Server certificates are checked. There is no setting that turns this off.
    tls = ssl.create_default_context()
    server: smtplib.SMTP
    if settings.smtp_security == "tls":
        server = smtplib.SMTP_SSL(
            settings.smtp_host, settings.smtp_port, timeout=TIMEOUT_S, context=tls
        )
    else:
        server = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=TIMEOUT_S)
    try:
        if settings.smtp_security == "starttls":
            server.starttls(context=tls)  # raises if the server does not offer encryption
        if settings.smtp_username:
            password = settings.smtp_password.get_secret_value() if settings.smtp_password else ""
            server.login(settings.smtp_username, password)
    except (OSError, smtplib.SMTPException):
        server.close()
        raise
    return server


def check() -> None:
    """Connect and sign in to the mail server without sending anything."""
    try:
        with _connect(get_settings()) as server:
            server.noop()
    except (OSError, smtplib.SMTPException) as exc:
        raise MailError(type(exc).__name__) from None


def send(to: str, subject: str, text: str) -> None:
    settings = get_settings()
    message = EmailMessage()  # refuses line breaks in headers
    message["From"] = settings.smtp_from
    message["To"] = to
    message["Subject"] = subject
    message["Auto-Submitted"] = "auto-generated"
    message.set_content(text)
    try:
        with _connect(settings) as server:
            server.send_message(message)
    except (OSError, smtplib.SMTPException) as exc:
        # The original text can hold the recipient's address.
        raise MailError(type(exc).__name__) from None
