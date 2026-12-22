"""Which providers are configured, and how to get one."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

from sentinel.config import Settings, get_settings, load_pricing, split_csv
from sentinel.providers.base import Completion, Provider, ProviderError


@dataclass(frozen=True)
class ProviderInfo:
    name: str
    label: str
    configured: bool
    models: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)  # names of settings, never values


def describe_providers(settings: Settings | None = None) -> list[ProviderInfo]:
    s = settings or get_settings()

    def info(name: str, label: str, models: str, needs: dict[str, bool]) -> ProviderInfo:
        missing = [key for key, present in needs.items() if not present]
        return ProviderInfo(name, label, not missing, split_csv(models), missing)

    return [
        info(
            "openai",
            "OpenAI",
            s.openai_models,
            {
                "OPENAI_API_KEY": s.openai_api_key is not None,
                "OPENAI_MODELS": bool(split_csv(s.openai_models)),
            },
        ),
        info(
            "anthropic",
            "Anthropic",
            s.anthropic_models,
            {
                "ANTHROPIC_API_KEY": s.anthropic_api_key is not None,
                "ANTHROPIC_MODELS": bool(split_csv(s.anthropic_models)),
            },
        ),
        info(
            "compatible",
            s.compat_label,
            s.compat_models,
            {
                "COMPAT_BASE_URL": bool(s.compat_base_url),
                "COMPAT_MODELS": bool(split_csv(s.compat_models)),
            },
        ),
    ]


def available_targets() -> list[tuple[str, str, str]]:
    """(provider, label, model) for every model that can be called."""
    return [
        (p.name, p.label, model) for p in describe_providers() if p.configured for model in p.models
    ]


def stays_here(provider: str) -> bool:
    """Whether text sent to this provider stays on this machine."""
    host = urlsplit(get_settings().compat_base_url).hostname or ""
    return provider == "compatible" and host in ("localhost", "127.0.0.1", "::1")


def parse_target(value: str) -> tuple[str, str]:
    """Turn `provider/model` into its parts. Only configured models are accepted."""
    provider, _, model = value.partition("/")
    if not any(p == provider and m == model for p, _, m in available_targets()):
        raise ValueError("That model is not configured.")
    return provider, model


def get_provider(name: str) -> Provider:
    s = get_settings()
    info = next((p for p in describe_providers(s) if p.name == name), None)
    if info is None:
        raise ProviderError("not_configured")
    if not info.configured:
        raise ProviderError("not_configured", detail=f"Missing: {', '.join(info.missing)}.")
    limits: dict[str, Any] = {
        "timeout": s.provider_timeout_s,
        "max_retries": s.provider_max_retries,
        "max_tokens": s.provider_max_output_tokens,
    }
    if name == "anthropic" and s.anthropic_api_key:
        from sentinel.providers.anthropic_provider import AnthropicProvider

        return AnthropicProvider(s.anthropic_api_key.get_secret_value(), **limits)
    from sentinel.providers.openai_provider import OpenAIProvider

    if name == "openai" and s.openai_api_key:
        return OpenAIProvider(s.openai_api_key.get_secret_value(), **limits)
    key = s.compat_api_key.get_secret_value() if s.compat_api_key else "not-needed"
    return OpenAIProvider(
        key,
        base_url=s.compat_base_url,
        name="compatible",
        reasoning_effort=s.compat_reasoning_effort,
        **limits,
    )


def estimate_cost(provider: str, model: str, completion: Completion) -> float | None:
    """USD cost, only when the operator supplied a price and the provider reported usage."""
    price = load_pricing(get_settings().pricing_file).get(f"{provider}/{model}")
    if not price or completion.input_tokens is None or completion.output_tokens is None:
        return None
    total = completion.input_tokens * price["input"] + completion.output_tokens * price["output"]
    return round(total / 1_000_000, 6)
