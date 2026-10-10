"""OpenAI-compatible provider (Groq, OpenAI, OpenRouter...) against a mocked HTTP API, plus deploy config."""

import json

import httpx
import pytest

from app.config import Settings, get_settings
from app.services import ai
from app.services.ai import AIError, OpenAICompatibleProvider
from tests.conftest import make_client

SCHEMA = {"type": "object", "properties": {"draft": {"type": "string"}}, "required": ["draft"]}


def completion(content: str, finish="stop"):
    return httpx.Response(200, json={"model": "llama-test", "choices": [{"message": {"content": content}, "finish_reason": finish}],
                                     "usage": {"prompt_tokens": 50, "completion_tokens": 12}})


@pytest.fixture
def groq(monkeypatch):
    calls, replies = [], []

    def handler(req):
        calls.append(req)
        return replies.pop(0)

    monkeypatch.setattr(OpenAICompatibleProvider, "transport", httpx.MockTransport(handler))
    monkeypatch.setattr(ai.time, "sleep", lambda s: None)
    provider = OpenAICompatibleProvider("groq", OpenAICompatibleProvider.PRESETS["groq"], "gsk_test", "llama-test", 10)
    return provider, calls, replies


def _ask(provider):
    return provider.complete_json(task="review_draft", system="Return JSON.", user="notes", schema=SCHEMA,
                                  context={}, max_tokens=100, effort="low")


def test_request_shape_and_parsing(groq):
    provider, calls, replies = groq
    replies.append(completion('{"draft": "Staff was helpful."}'))
    result = _ask(provider)
    assert result.data == {"draft": "Staff was helpful."} and (result.input_tokens, result.output_tokens) == (50, 12)
    req = calls[0]
    assert str(req.url) == "https://api.groq.com/openai/v1/chat/completions"
    assert req.headers["authorization"] == "Bearer gsk_test"
    body = json.loads(req.content)
    assert body["model"] == "llama-test" and body["response_format"] == {"type": "json_object"}
    assert '"required": ["draft"]' in body["messages"][0]["content"]  # schema is given to the model


def test_retries_rate_limit_then_succeeds(groq):
    provider, calls, replies = groq
    replies += [httpx.Response(429, headers={"retry-after": "1"}), completion('{"draft": "ok"}')]
    assert _ask(provider).data == {"draft": "ok"} and len(calls) == 2


@pytest.mark.parametrize("response, message", [
    (httpx.Response(401, json={"error": "bad key"}), "not available"),
    (httpx.Response(429), "busy"),
    (completion("not json"), "unexpected"),
    (completion('{"other": 1}'), "incomplete"),
    (completion('{"draft": "cut', finish="length"), "too long"),
])
def test_failures_become_user_safe_errors(groq, response, message):
    provider, _, replies = groq
    replies += [response] * 3
    with pytest.raises(AIError, match=message):
        _ask(provider)


def test_suggestions_endpoint_works_through_groq(owner, groq, monkeypatch):
    provider, calls, replies = groq
    monkeypatch.setattr(ai, "get_provider", lambda: provider)
    replies.append(completion('{"suggestions": ["Helpful staff.", "The staff were helpful and billing was quick.", "Quick billing."]}'))
    _, biz, link = owner
    r = make_client().post(f"/api/v1/public/links/{link['slug']}/suggestions",
                           json={"rating": 5, "liked": ["staff", "speed"], "text": "quick billing"})
    assert r.json()["suggestions"][1] == "The staff were helpful and billing was quick."


def test_provider_selection_from_env(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "ai_provider", "groq")
    monkeypatch.setattr(s, "ai_api_key", "")
    monkeypatch.setattr(s, "ai_model", "llama-test")
    ai.get_provider.cache_clear()
    with pytest.raises(RuntimeError, match="API key"):
        ai.get_provider()
    monkeypatch.setattr(s, "ai_api_key", "gsk_x")
    ai.get_provider.cache_clear()
    p = ai.get_provider()
    assert isinstance(p, OpenAICompatibleProvider) and p.base_url == "https://api.groq.com/openai/v1"
    monkeypatch.setattr(s, "ai_provider", "openai_compatible")
    ai.get_provider.cache_clear()
    with pytest.raises(RuntimeError, match="base URL"):
        ai.get_provider()


def test_render_style_config(monkeypatch):
    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://reviewpilot.onrender.com")
    s = Settings(_env_file=None, database_url="postgres://u:p@host:5432/db", public_app_url="")
    assert s.database_url == "postgresql+psycopg://u:p@host:5432/db"
    assert s.public_app_url == s.api_base_url == "https://reviewpilot.onrender.com"
    assert s.cors_origins == ["https://reviewpilot.onrender.com"]
    custom = Settings(_env_file=None, public_app_url="https://reviews.mybrand.in/")
    assert custom.public_app_url == custom.api_base_url == "https://reviews.mybrand.in"
