"""Runtime configuration. Everything comes from environment variables or `.env`."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Literal, Self
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent

_LOOPBACK = ("localhost", "127.0.0.1", "::1")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_prefix="SENTINEL_",
        extra="ignore",
        populate_by_name=True,
    )

    data_dir: Path = BASE_DIR / "data"
    database_url: str = ""
    model_dir: Path = BASE_DIR / "models"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    log_format: Literal["json", "text"] = "text"

    # Cookies are marked Secure whenever this is true. Set it behind HTTPS.
    secure_cookies: bool = False
    # Host headers the app will answer to, comma separated.
    allowed_hosts: str = "localhost,127.0.0.1,[::1]"
    session_hours: int = Field(12, ge=1, le=24 * 30)
    # Lets people ask for an account. An administrator still has to approve each one.
    allow_signup: bool = True
    # A public, read-only demo: visitors are signed in as a viewer of the sample projects
    # and every change is refused. Run `demo-setup` once before `serve`.
    demo_mode: bool = False

    max_upload_mb: int = Field(10, ge=1, le=100)
    max_document_chars: int = Field(2_000_000, ge=1_000)
    extract_timeout_s: int = Field(45, ge=5, le=600)

    # Per user (or per IP before sign-in), per minute.
    rate_limit_login: int = Field(10, ge=1)
    rate_limit_upload: int = Field(20, ge=1)
    rate_limit_evaluate: int = Field(60, ge=1)
    rate_limit_generate: int = Field(20, ge=1)

    # Email, used only for password resets. All three of public_url, smtp_host and smtp_from
    # are needed. Links use public_url, never the address a request claims to be for.
    public_url: str = ""
    smtp_host: str = ""
    smtp_port: int = Field(587, ge=1, le=65535)
    smtp_security: Literal["starttls", "tls", "none"] = "starttls"
    smtp_username: str = ""
    smtp_password: SecretStr | None = None
    smtp_from: str = ""
    reset_minutes: int = Field(30, ge=5, le=24 * 60)

    worker_threads: int = Field(2, ge=1, le=16)

    provider_timeout_s: float = Field(120, gt=0, le=900)
    provider_max_retries: int = Field(2, ge=0, le=6)
    provider_max_output_tokens: int = Field(8192, ge=64, le=64_000)

    # Optional price list. Cost is shown only for models named in it.
    pricing_file: Path | None = None

    openai_api_key: SecretStr | None = Field(None, validation_alias="OPENAI_API_KEY")
    openai_models: str = Field("", validation_alias="OPENAI_MODELS")
    anthropic_api_key: SecretStr | None = Field(None, validation_alias="ANTHROPIC_API_KEY")
    anthropic_models: str = Field("claude-opus-5-5", validation_alias="ANTHROPIC_MODELS")
    compat_base_url: str = Field("", validation_alias="COMPAT_BASE_URL")
    compat_api_key: SecretStr | None = Field(None, validation_alias="COMPAT_API_KEY")
    compat_models: str = Field("", validation_alias="COMPAT_MODELS")
    compat_label: str = Field("OpenAI-compatible", validation_alias="COMPAT_LABEL")
    # Sent as is, for models that think before they answer. "none" turns it off in Ollama.
    compat_reasoning_effort: str = Field("", validation_alias="COMPAT_REASONING_EFFORT")

    @field_validator("openai_api_key", "anthropic_api_key", "compat_api_key", mode="before")
    @classmethod
    def _blank_is_unset(cls, value: object) -> object:
        return None if isinstance(value, str) and not value.strip() else value

    @field_validator("public_url")
    @classmethod
    def _site_address(cls, value: str) -> str:
        value = value.strip().rstrip("/")
        if value:
            parts = urlsplit(value)
            if parts.scheme not in ("http", "https") or not parts.hostname:
                raise ValueError("SENTINEL_PUBLIC_URL must look like https://sentinel.example.com")
            if parts.scheme == "http" and parts.hostname not in _LOOPBACK:
                raise ValueError("SENTINEL_PUBLIC_URL must use https, except on this computer")
        return value

    @model_validator(mode="after")
    def _no_plain_text_mail(self) -> Self:
        if self.smtp_security == "none" and self.smtp_host and self.smtp_host not in _LOOPBACK:
            raise ValueError("SENTINEL_SMTP_SECURITY=none is only allowed for a local mail server")
        return self

    @property
    def db_url(self) -> str:
        return self.database_url or f"sqlite:///{(self.data_dir / 'sentinel.db').as_posix()}"

    @property
    def hosts(self) -> list[str]:
        return split_csv(self.allowed_hosts)


def split_csv(value: str) -> list[str]:
    return [part.strip() for part in value.split(",") if part.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]


def load_pricing(path: Path | None) -> dict[str, dict[str, float]]:
    """Return `{"provider/model": {"input": usd_per_mtok, "output": usd_per_mtok}}`."""
    if path is None:
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    return {
        str(key): {"input": float(value["input"]), "output": float(value["output"])}
        for key, value in raw.items()
        if not str(key).startswith("_")
    }
