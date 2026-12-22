"""OpenAI, and any server that speaks the OpenAI chat completions protocol."""

from __future__ import annotations

import time
from typing import Any

import openai

from sentinel.providers.base import Completion, ProviderError, Turn, kind_for_status


class OpenAIProvider:
    def __init__(
        self,
        api_key: str,
        *,
        timeout: float,
        max_retries: int,
        max_tokens: int,
        base_url: str | None = None,
        name: str = "openai",
        reasoning_effort: str = "",
    ) -> None:
        self.name = name
        self._client = openai.OpenAI(
            api_key=api_key, timeout=timeout, max_retries=max_retries, base_url=base_url
        )
        self._max_tokens = max_tokens
        # OpenAI replaced `max_tokens`; most compatible servers still expect the old name.
        self._extra = {"reasoning_effort": reasoning_effort} if reasoning_effort else {}
        self._limit_name = "max_completion_tokens" if name == "openai" else "max_tokens"

    def complete(
        self, *, model: str, turns: list[Turn], system: str = "", max_tokens: int | None = None
    ) -> Completion:
        messages: list[Any] = [{"role": "system", "content": system}] if system else []
        messages += [{"role": t.role, "content": t.content} for t in turns]
        limit: dict[str, Any] = {self._limit_name: max_tokens or self._max_tokens, **self._extra}
        started = time.perf_counter()
        try:
            response = self._client.chat.completions.create(model=model, messages=messages, **limit)
        except openai.APITimeoutError as exc:
            raise ProviderError("timeout") from exc
        except openai.APIConnectionError as exc:
            raise ProviderError("connection") from exc
        except openai.APIStatusError as exc:
            raise ProviderError(kind_for_status(exc.status_code), status=exc.status_code) from exc
        except (openai.OpenAIError, ValueError) as exc:
            raise ProviderError("unreadable") from exc
        latency = round((time.perf_counter() - started) * 1000)
        try:
            return self._read(response, model, latency)
        except (AttributeError, TypeError) as exc:  # valid JSON or HTML, but not a chat reply
            raise ProviderError("unreadable") from exc

    def _read(self, response: Any, model: str, latency: int) -> Completion:
        if not response.choices:
            raise ProviderError("empty")
        choice = response.choices[0]
        if choice.finish_reason == "content_filter" or choice.message.refusal:
            raise ProviderError("refused")
        text = (choice.message.content or "").strip()
        if not text:
            raise ProviderError("empty")
        usage = response.usage
        return Completion(
            text=text,
            model=response.model or model,
            latency_ms=latency,
            input_tokens=usage.prompt_tokens if usage else None,
            output_tokens=usage.completion_tokens if usage else None,
            finish_reason=choice.finish_reason,
        )
