"""An empty answer hands over to a backup model; a Tavily key out of credits hands over to the next key."""
import pytest

from app.services import llm, search


def _result(model):
    return llm.PromptResult(answer="ok", queries=[], sources=[], model=model, forced_min_searches=False)


def test_empty_answer_is_asked_again_on_a_backup_model(monkeypatch):
    asked = []

    def fake_run(prompt, model, user_keys):
        asked.append(model)
        if len(asked) == 1:
            raise llm.EmptyAnswer(f"{model} returned an empty answer")
        return _result(model)

    monkeypatch.setattr(llm, "_run_prompt", fake_run)
    monkeypatch.setattr(llm, "fallbacks_for", lambda m: ["OR: backup-a:free", "OR: backup-b:free"])
    result = llm.run_prompt("q", model="OR: engine:free")
    assert asked == ["OR: engine:free", "OR: backup-a:free"]
    assert result.model == "OR: engine:free"  # still counts for the engine
    assert result.answered_by == "OR: backup-a:free"


def test_empty_answer_on_every_model_still_fails(monkeypatch):
    def always_empty(prompt, model, user_keys):
        raise llm.EmptyAnswer("empty")

    monkeypatch.setattr(llm, "_run_prompt", always_empty)
    monkeypatch.setattr(llm, "fallbacks_for", lambda m: ["OR: a:free", "OR: b:free", "OR: c:free"])
    with pytest.raises(llm.EmptyAnswer):
        llm.run_prompt("q", model="OR: engine:free")


def test_tavily_key_out_of_credits_hands_over(monkeypatch):
    from tavily import errors as tavily_errors

    used = []

    class FakeTavily:
        def __init__(self, api_key):
            self.key = api_key

        def search(self, **kw):
            used.append(self.key)
            if self.key == "k1":
                raise tavily_errors.UsageLimitExceededError("This request exceeds your plan's set usage limit.")
            return {"results": [{"title": "t", "url": "https://a.com", "content": "c"}]}

    monkeypatch.setenv("TAVILY_API_KEY", "k1")
    monkeypatch.setenv("TAVILY_API_KEYS", "k1,k2")
    monkeypatch.setattr(search, "TavilyClient", FakeTavily)
    monkeypatch.setattr("app.core.retry.with_retries", lambda fn, label, **kw: fn())
    monkeypatch.setattr(search, "with_retries", lambda fn, label, **kw: fn())
    results = search.search("q")
    assert [r.url for r in results] == ["https://a.com"]
    assert used == ["k1", "k2"]


def test_provider_glitch_hands_over_but_a_bad_request_does_not(monkeypatch):
    import httpx
    import openai

    def bad(msg):
        req = httpx.Request("POST", "https://x")
        return openai.BadRequestError(msg, response=httpx.Response(400, request=req), body=None)

    monkeypatch.setattr(llm, "fallbacks_for", lambda m: ["OR: backup:free"])
    calls = []

    def glitch_then_ok(prompt, model, user_keys):
        calls.append(model)
        if len(calls) == 1:
            raise bad("Error code: 400 - Provider returned error")
        return _result(model)

    monkeypatch.setattr(llm, "_run_prompt", glitch_then_ok)
    assert llm.run_prompt("q", model="OR: engine:free").answered_by == "OR: backup:free"

    def always_bad(prompt, model, user_keys):
        raise bad("Error code: 400 - invalid parameter")

    monkeypatch.setattr(llm, "_run_prompt", always_bad)
    with pytest.raises(openai.BadRequestError):
        llm.run_prompt("q", model="OR: engine:free")


def test_brand_analysis_moves_to_the_next_key_on_a_rate_limit(monkeypatch):
    import httpx
    import openai
    from types import SimpleNamespace
    from app import config
    from app.core import model_health
    from app.services import extraction

    tried = []
    parsed = extraction.ExtractionResult(other_brands=["Puma"], target_sentiment="positive", target_remark="ok")

    class Client:
        def __init__(self, key):
            self.api_key = key
            self.beta = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(parse=self.parse)))

        def with_options(self, api_key):
            return Client(api_key)

        def parse(self, **kw):
            tried.append(self.api_key)
            if self.api_key == "spent":
                req = httpx.Request("POST", "https://x")
                raise openai.RateLimitError("429 free-models-per-day", response=httpx.Response(429, request=req), body=None)
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(parsed=parsed))])

    monkeypatch.setattr(config, "resolve_llm", lambda m, user_keys=None: (Client("spent"), m.split(":", 1)[1].strip()))
    monkeypatch.setattr(config, "server_key_pool", lambda m: ["spent", "fresh"])
    monkeypatch.setattr(model_health, "_session", lambda: None)
    monkeypatch.setattr(model_health, "_local", {})
    monkeypatch.setattr(extraction, "analysis_model", lambda engine, keys=None: engine)
    monkeypatch.setattr("app.core.retry.time.sleep", lambda s: None)
    import app.core.retry as retry
    monkeypatch.setattr(retry.with_retries, "__defaults__", (2, lambda s: None, True))

    result = extraction.analyze_answer("Nike and Puma are good.", "Nike", model="OR: engine:free")
    assert result.target_sentiment == "positive"
    assert tried[-1] == "fresh"


def test_raw_errors_are_hidden_from_normal_users_only():
    from types import SimpleNamespace
    from app.api.public_errors import public_error, GENERIC

    raw = "Error code: 429 - Rate limit exceeded: free-models-per-day. Add 10 credits"
    assert public_error(raw, SimpleNamespace(is_admin=True)) == raw
    shown = public_error(raw, SimpleNamespace(is_admin=False))
    assert "429" not in shown and "usage limit" in shown
    assert public_error("3 validation errors for ExtractionResult", None) == GENERIC
    assert public_error(None, None) is None


def test_provider_error_is_asked_again_then_hands_over_to_the_next_model(monkeypatch):
    import httpx
    import openai
    from app import config
    from app.core import model_health

    def provider_error():
        req = httpx.Request("POST", "https://x")
        return openai.BadRequestError("Error code: 400 - Provider returned error", response=httpx.Response(400, request=req), body=None)

    tried = []

    class Client:
        api_key = "k1"

        def with_options(self, api_key):
            return self

    def call(candidate, client, clean):
        tried.append(candidate)
        if candidate != "OR: backup:free":
            raise provider_error()
        return "ok"

    monkeypatch.setattr(config, "resolve_llm", lambda m, user_keys=None: (Client(), m))
    monkeypatch.setattr(config, "server_key_pool", lambda m: ["k1", "k2"])
    monkeypatch.setattr(model_health, "fallbacks_for", lambda m: ["OR: backup:free"])
    monkeypatch.setattr(model_health, "_session", lambda: None)
    monkeypatch.setattr(model_health, "_local", {})

    result, used = model_health.call_with_fallback("OR: engine:free", None, call)
    assert (result, used) == ("ok", "OR: backup:free")
    # Asked twice on the engine (same key), then handed over; no other key, no cooldown.
    assert tried == ["OR: engine:free", "OR: engine:free", "OR: backup:free"]
    assert all(until is None for _, until in model_health._local.values())

    # A real bad request still fails at once.
    def bad_request(candidate, client, clean):
        req = httpx.Request("POST", "https://x")
        raise openai.BadRequestError("Error code: 400 - invalid parameter", response=httpx.Response(400, request=req), body=None)

    with pytest.raises(openai.BadRequestError):
        model_health.call_with_fallback("OR: engine:free", None, bad_request)
