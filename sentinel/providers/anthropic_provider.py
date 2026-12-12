"""Claude models through the official Anthropic SDK."""

from __future__ import annotations

import time

import anthropic
from anthropic.types import Message, MessageParam

from sentinel.providers.base import Completion, ProviderError, Turn, kind_for_status


class AnthropicProvider:
    name = "anthropic"

    def __init__(
        self,
        api_key: str,
        *,
        timeout: float,
        max_retries: int,
        max_tokens: int,
        base_url: str | None = None,
    ) -> None:
        self._client = anthropic.Anthropic(
            api_key=api_key, timeout=timeout, max_retries=max_retries, base_url=base_url
        )
        self._max_tokens = max_tokens

    def complete(
        self, *, model: str, turns: list[Turn], system: str = "", max_tokens: int | None = None
    ) -> Completion:
        # Sampling parameters are left out: current models reject them. Server-side model
        # fallback is deliberately off, because an evaluation must test the model it names.
        started = time.perf_counter()
        messages: list[MessageParam] = [
            {"role": "assistant", "content": t.content}
            if t.role == "assistant"
            else {"role": "user", "content": t.content}
            for t in turns
        ]
        try:
            response = self._client.messages.create(
                model=model,
                max_tokens=max_tokens or self._max_tokens,
                system=system or anthropic.omit,
                messages=messages,
            )
        except anthropic.APITimeoutError as exc:
            raise ProviderError("timeout") from exc
        except anthropic.APIConnectionError as exc:
            raise ProviderError("connection") from exc
        except anthropic.APIStatusError as exc:
            raise ProviderError(kind_for_status(exc.status_code), status=exc.status_code) from exc
        except (anthropic.AnthropicError, ValueError) as exc:
            raise ProviderError("unreadable") from exc
        latency = round((time.perf_counter() - started) * 1000)
        try:
            return self._read(response, latency)
        except (AttributeError, TypeError) as exc:  # valid JSON or HTML, but not a message
            raise ProviderError("unreadable") from exc

    def _read(self, response: Message, latency: int) -> Completion:
        if response.stop_reason == "refusal":
            raise ProviderError("refused")
        text = "".join(block.text for block in response.content if block.type == "text").strip()
        if not text:
            used_up = "The output limit was used up before any text was written."
            raise ProviderError(
                "empty", detail=used_up if response.stop_reason == "max_tokens" else ""
            )
        usage = response.usage
        cached = (usage.cache_creation_input_tokens or 0) + (usage.cache_read_input_tokens or 0)
        return Completion(
            text=text,
            model=response.model,
            latency_ms=latency,
            input_tokens=usage.input_tokens + cached,
            output_tokens=usage.output_tokens,
            finish_reason=response.stop_reason,
        )
