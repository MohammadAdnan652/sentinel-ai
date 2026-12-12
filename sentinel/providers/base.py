"""Provider contract. A provider either returns a real completion or raises ProviderError."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol

ErrorKind = Literal[
    "not_configured",
    "authentication",
    "permission",
    "unknown_model",
    "rate_limit",
    "timeout",
    "connection",
    "bad_request",
    "unavailable",
    "refused",
    "empty",
    "unreadable",
]

MESSAGES: dict[ErrorKind, str] = {
    "not_configured": "This provider is not configured.",
    "authentication": "The provider rejected the API key.",
    "permission": "The API key is not allowed to use this model or feature.",
    "unknown_model": "The provider does not recognise this model name.",
    "rate_limit": "The provider is rate limiting requests. Try again later.",
    "timeout": "The provider did not answer in time.",
    "connection": "Could not connect to the provider.",
    "bad_request": "The provider rejected the request.",
    "unavailable": "The provider reported a server error. Try again later.",
    "refused": "The model declined to answer.",
    "empty": "The model returned no text.",
    "unreadable": "The reply was not in the expected format. Check the provider address.",
}


class ProviderError(Exception):
    """A failure that is safe to show. Raw provider text is never included: it may echo input."""

    def __init__(self, kind: ErrorKind, *, status: int | None = None, detail: str = "") -> None:
        self.kind = kind
        self.status = status
        message = MESSAGES[kind]
        if detail:
            message += f" {detail}"
        if status:
            message += f" (HTTP {status})"
        super().__init__(message)


@dataclass(frozen=True)
class Turn:
    role: Literal["user", "assistant"]
    content: str


@dataclass(frozen=True)
class Completion:
    text: str
    model: str  # as reported by the provider
    latency_ms: int
    input_tokens: int | None = None
    output_tokens: int | None = None
    finish_reason: str | None = None

    @property
    def truncated(self) -> bool:
        return self.finish_reason in {"length", "max_tokens"}


class Provider(Protocol):
    name: str

    def complete(
        self, *, model: str, turns: list[Turn], system: str = "", max_tokens: int | None = None
    ) -> Completion: ...


def kind_for_status(status: int) -> ErrorKind:
    known: dict[int, ErrorKind] = {
        401: "authentication",
        403: "permission",
        404: "unknown_model",
        408: "timeout",
        429: "rate_limit",
    }
    return known.get(status, "unavailable" if status >= 500 else "bad_request")
