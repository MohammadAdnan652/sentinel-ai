"""Provider adapters against a local HTTP server that speaks each wire format.

These prove request and error handling. They do not prove that a live account works.
"""

import pytest

from sentinel.providers.anthropic_provider import AnthropicProvider
from sentinel.providers.base import ProviderError, Turn
from sentinel.providers.openai_provider import OpenAIProvider
from sentinel.providers.registry import (
    available_targets,
    describe_providers,
    estimate_cost,
    get_provider,
    parse_target,
)
from tests.conftest import anthropic_reply, openai_reply

TURNS = [Turn("user", "Hi"), Turn("assistant", "Hello"), Turn("user", "Again")]


def openai_client(server, **kw):
    options = {"timeout": 5, "max_retries": 0, "max_tokens": 50, "base_url": server.url + "/v1"}
    return OpenAIProvider("secret-key", **{**options, **kw})


def anthropic_client(server, **kw):
    options = {"timeout": 5, "max_retries": 0, "max_tokens": 50, "base_url": server.url}
    return AnthropicProvider("secret-key", **{**options, **kw})


def test_openai_request_and_reply(provider_server):
    provider_server.replies = [(200, openai_reply(" Hi there. "))]
    done = openai_client(provider_server).complete(model="m", turns=TURNS, system="Be kind")
    sent = provider_server.requests[0]
    assert [m["role"] for m in sent["messages"]] == ["system", "user", "assistant", "user"]
    assert sent["max_completion_tokens"] == 50 and "temperature" not in sent
    assert (done.text, done.model, done.input_tokens, done.output_tokens) == (
        "Hi there.",
        "test-model-2026",
        10,
        4,
    )
    assert done.latency_ms >= 0


def test_compatible_servers_get_the_older_limit_name(provider_server):
    provider_server.replies = [(200, openai_reply())]
    openai_client(provider_server, name="compatible").complete(model="m", turns=TURNS)
    assert provider_server.requests[0]["max_tokens"] == 50


def test_anthropic_request_and_reply(provider_server):
    provider_server.replies = [(200, anthropic_reply())]
    done = anthropic_client(provider_server).complete(model="m", turns=TURNS, system="Be kind")
    sent = provider_server.requests[0]
    assert provider_server.paths == ["/v1/messages"]
    assert sent["system"] == "Be kind" and len(sent["messages"]) == 3
    assert not {"temperature", "top_p", "top_k"} & set(sent)
    assert (done.text, done.input_tokens, done.output_tokens) == ("Hello.", 12, 5)


@pytest.mark.parametrize("client", [openai_client, anthropic_client])
@pytest.mark.parametrize(
    ("status", "kind"),
    [
        (401, "authentication"),
        (403, "permission"),
        (404, "unknown_model"),
        (429, "rate_limit"),
        (400, "bad_request"),
        (500, "unavailable"),
    ],
)
def test_http_errors_become_readable_and_hide_provider_text(provider_server, client, status, kind):
    provider_server.replies = [(status, {"error": {"message": "echo: secret-key and prompt"}})]
    with pytest.raises(ProviderError) as caught:
        client(provider_server).complete(model="m", turns=TURNS)
    assert caught.value.kind == kind and str(status) in str(caught.value)
    assert "secret-key" not in str(caught.value) and "echo" not in str(caught.value)


@pytest.mark.parametrize("client", [openai_client, anthropic_client])
def test_timeout_and_connection_errors(provider_server, client):
    provider_server.replies, provider_server.delay = [(200, {})], 3
    with pytest.raises(ProviderError) as caught:
        client(provider_server, timeout=0.2).complete(model="m", turns=TURNS)
    assert caught.value.kind == "timeout"
    provider_server.url = "http://127.0.0.1:9"
    with pytest.raises(ProviderError) as caught:
        client(provider_server).complete(model="m", turns=TURNS)
    assert caught.value.kind == "connection"


def test_a_temporary_failure_is_retried(provider_server):
    provider_server.replies = [(503, {"error": {"message": "busy"}}), (200, openai_reply())]
    done = openai_client(provider_server, max_retries=1).complete(model="m", turns=TURNS)
    assert done.text == "Hello." and len(provider_server.requests) == 2


@pytest.mark.parametrize(
    ("client", "reply", "kind"),
    [
        (openai_client, openai_reply(None), "empty"),
        (openai_client, openai_reply("x", "content_filter"), "refused"),
        (openai_client, {**openai_reply(), "choices": []}, "empty"),
        (anthropic_client, anthropic_reply("", "max_tokens"), "empty"),
        (anthropic_client, anthropic_reply("x", "refusal"), "refused"),
    ],
)
def test_empty_and_refused_replies_are_errors(provider_server, client, reply, kind):
    provider_server.replies = [(200, reply)]
    with pytest.raises(ProviderError) as caught:
        client(provider_server).complete(model="m", turns=TURNS)
    assert caught.value.kind == kind


def test_nothing_is_configured_by_default():
    assert available_targets() == []
    assert not any(p.configured for p in describe_providers())
    with pytest.raises(ProviderError, match="OPENAI_API_KEY"):
        get_provider("openai")


def test_only_configured_models_are_accepted(compatible):
    assert parse_target("compatible/small") == ("compatible", "small")
    for bad in ("compatible/other", "openai/gpt", "small", ""):
        with pytest.raises(ValueError):
            parse_target(bad)


def test_cost_needs_a_price_and_token_counts(settings, tmp_path, compatible):
    done = get_provider("compatible").complete(model="small", turns=TURNS)
    assert estimate_cost("compatible", "small", done) is None
    (tmp_path / "prices.json").write_text('{"compatible/small": {"input": 1, "output": 2}}')
    settings(SENTINEL_PRICING_FILE=str(tmp_path / "prices.json"))
    assert estimate_cost("compatible", "small", done) == pytest.approx(18 / 1_000_000)
    assert estimate_cost("compatible", "large", done) is None
