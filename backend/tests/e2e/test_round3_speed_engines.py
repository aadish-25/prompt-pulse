"""
Round 3: the retry rule, rate-limit cooldowns with free fallbacks, the faster
answer pipeline, engines routed through OpenRouter, the per-engine Overview
data, and the Admin fixes.
"""
import datetime as dt
import json
import time
from types import SimpleNamespace

import httpx
import openai
import pytest

from app import models
from app.core import model_health, retry


def _api_error(cls, status, body=None, headers=None):
    request = httpx.Request("POST", "https://openrouter.ai/api/v1/chat/completions")
    response = httpx.Response(status, request=request, headers=headers or {}, json=body or {})
    return cls(message=f"error {status}", response=response, body=body)


# ── Retry rule: 1 attempt + 2 retries, only for temporary failures ─────────────

class TestRetryRule:
    def test_rate_limit_is_retried_twice_then_raised(self):
        calls, waits = [], []

        def boom():
            calls.append(1)
            raise _api_error(openai.RateLimitError, 429)

        with pytest.raises(openai.RateLimitError):
            retry.with_retries(boom, "test", sleep=waits.append)
        assert len(calls) == 3
        assert len(waits) == 2

    def test_bad_key_is_not_retried(self):
        calls = []

        def boom():
            calls.append(1)
            raise _api_error(openai.AuthenticationError, 401)

        with pytest.raises(openai.AuthenticationError):
            retry.with_retries(boom, "test", sleep=lambda s: None)
        assert len(calls) == 1

    def test_retry_after_header_is_respected(self):
        exc = _api_error(openai.RateLimitError, 429, headers={"retry-after": "7"})
        assert retry.delay_for(1, exc) >= 7

    def test_recovers_when_a_retry_succeeds(self):
        attempts = iter([_api_error(openai.InternalServerError, 503), "ok"])

        def flaky():
            item = next(attempts)
            if isinstance(item, Exception):
                raise item
            return item

        assert retry.with_retries(flaky, "test", sleep=lambda s: None) == "ok"


# ── Cooldowns: a rate-limited model stays off until its limit resets ───────────

class FakeCompletions:
    def __init__(self, log, limited):
        self.log, self.limited = log, limited

    def create(self, model, **kwargs):
        self.log.append(model)
        if model in self.limited:
            raise _api_error(openai.RateLimitError, 429)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=f"answer from {model}", tool_calls=None))])


@pytest.fixture
def fake_openrouter(monkeypatch):
    """resolve_llm returns a fake client; `limited` lists bare model ids that answer 429."""
    log, limited = [], set()

    def fake_resolve(model_name=None, user_keys=None):
        clean = model_name.split(":", 1)[1].strip()
        client = SimpleNamespace(api_key="server-key", chat=SimpleNamespace(completions=FakeCompletions(log, limited)))
        return client, clean

    monkeypatch.setattr("app.config.resolve_llm", fake_resolve)
    monkeypatch.setattr("app.services.llm.resolve_llm", fake_resolve)
    monkeypatch.setattr(retry.time, "sleep", lambda s: None)
    model_health._local.clear()
    return SimpleNamespace(log=log, limited=limited)


class TestCooldowns:
    def test_rate_limited_model_falls_back_and_stays_off(self, fake_openrouter):
        from app.services.llm import _chat_completion_with_retry

        fake_openrouter.limited.add("openai/gpt-4o-mini")
        first = _chat_completion_with_retry(model="OR: openai/gpt-4o-mini", messages=[])
        assert model_health.FREE_POOL[0].split(": ", 1)[1] in first.choices[0].message.content
        # A 429 with another key or model to try hands over at once, without retries.
        assert fake_openrouter.log.count("openai/gpt-4o-mini") == 1

        # The original is not tried again while it cools down, even after the limit clears.
        fake_openrouter.limited.clear()
        fake_openrouter.log.clear()
        second = _chat_completion_with_retry(model="OR: openai/gpt-4o-mini", messages=[])
        assert "openai/gpt-4o-mini" not in fake_openrouter.log
        assert model_health.FREE_POOL[0].split(": ", 1)[1] in second.choices[0].message.content

    def test_cooldown_is_shared_through_the_database(self, fake_openrouter, test_db):
        until = time.time() + 3600
        model_health.cool_down("OR: deepseek/deepseek-v4-flash", "server-key", until, "429")
        model_health._local.clear()  # as if on another server instance
        assert model_health.cooling_until("OR: deepseek/deepseek-v4-flash", "server-key") == pytest.approx(until)
        assert model_health.cooling_until("OR: deepseek/deepseek-v4-flash", "another-key") is None

    def test_model_is_used_again_once_the_cooldown_ends(self, fake_openrouter):
        from app.services.llm import _chat_completion_with_retry

        model_health.cool_down("OR: openai/gpt-4o-mini", "server-key", time.time() - 1, "expired")
        _chat_completion_with_retry(model="OR: openai/gpt-4o-mini", messages=[])
        assert fake_openrouter.log == ["openai/gpt-4o-mini"]

    def test_reset_time_comes_from_openrouter_metadata(self):
        reset_ms = (time.time() + 5000) * 1000
        body = {"error": {"code": 429, "metadata": {"headers": {"X-RateLimit-Reset": str(int(reset_ms))}}}}
        exc = _api_error(openai.RateLimitError, 429, body=body)
        assert model_health.reset_at(exc) == pytest.approx(reset_ms / 1000, abs=1)

    def test_without_a_reset_time_the_cooldown_is_24_hours(self):
        now = time.time()
        assert model_health.reset_at(_api_error(openai.RateLimitError, 429), now=now) == pytest.approx(now + 24 * 3600)

    def test_openrouter_and_gemini_engines_have_free_fallbacks(self):
        assert model_health.fallbacks_for("GM: gemini-flash-lite-latest")
        assert "GM: gemini-flash-lite-latest" not in model_health.fallbacks_for("GM: gemini-flash-lite-latest")
        assert model_health.fallbacks_for("GM: gemini-3-flash-preview")[0] == model_health.FREE_POOL[0]
        assert model_health.fallbacks_for("GROQ: openai/gpt-oss-20b") == []


# ── Answer pipeline ─────────────────────────────────────────────────────────────

def _tool_call(i, query):
    return SimpleNamespace(id=f"t{i}", function=SimpleNamespace(name="web_search", arguments=json.dumps({"query": query})))


class TestPipeline:
    def test_planned_searches_run_together_and_snippets_are_short(self, monkeypatch):
        from app.services import llm
        from app.services.search import SearchResult

        replies = iter(
            [
                SimpleNamespace(content="", tool_calls=[_tool_call(1, "a"), _tool_call(2, "b"), _tool_call(3, "c")]),
                SimpleNamespace(content="Final answer [1].", tool_calls=None),
            ]
        )
        seen_messages = []

        def fake_chat(user_keys=None, **kw):
            seen_messages.append(list(kw["messages"]))
            return SimpleNamespace(choices=[SimpleNamespace(message=next(replies))])

        searched = []

        def fake_search(query, max_results=10, api_key=None, trial=False):
            searched.append((query, max_results))
            return [SearchResult(title=f"{query}{i}", url=f"https://{query}.com/{i}", content="x" * 5000) for i in range(max_results)]

        monkeypatch.setattr(llm, "_chat_completion_with_retry", fake_chat)
        monkeypatch.setattr(llm, "search", fake_search)
        result = llm.run_prompt("best laptops", model="OR: openai/gpt-4o-mini")

        assert sorted(q for q, _ in searched) == ["a", "b", "c"]
        assert all(n == llm.RESULTS_PER_SEARCH for _, n in searched)
        assert len(result.sources) == 3 * llm.RESULTS_PER_SEARCH
        assert all(len(s.content) == 5000 for s in result.sources)  # full text is stored
        tool_text = [m["content"] for m in seen_messages[-1] if m.get("role") == "tool"]
        assert max(len(t) for t in tool_text) < llm.RESULTS_PER_SEARCH * (llm.SNIPPET_CHARS + 200)
        assert result.answer == "Final answer [1]."

    def test_groq_answer_inside_tool_use_failed_is_used(self, monkeypatch):
        from app.services import llm

        body = {"error": {"code": "tool_use_failed", "failed_generation": "Written answer without searching."}}

        def fake_chat(user_keys=None, **kw):
            raise _api_error(openai.BadRequestError, 400, body=body)

        monkeypatch.setattr(llm, "_chat_completion_with_retry", fake_chat)
        result = llm.run_prompt("q", model="OR: openai/gpt-4o-mini")
        assert result.answer == "Written answer without searching."

    def test_analysis_uses_the_fast_model_on_server_keys(self, monkeypatch):
        from app.services import extraction

        monkeypatch.setenv("GROQ_API_KEY", "server-groq")
        assert extraction.analysis_model("OR: openai/gpt-4o-mini", {}) == extraction.FAST_ANALYSIS_MODEL
        # Someone with their own OpenRouter key but no Groq key: analysed on their own engine.
        assert extraction.analysis_model("OR: openai/gpt-4o-mini", {"openrouter": "k"}) == "OR: openai/gpt-4o-mini"


# ── Engines ─────────────────────────────────────────────────────────────────────

class TestEngines:
    def test_engines_run_on_free_models(self):
        from app.config import ENGINES

        names = [e["name"] for e in ENGINES]
        assert names == ["ChatGPT", "Perplexity", "Gemini", "Claude", "AI Mode", "DeepSeek"]
        for e in ENGINES:
            assert e["model"].endswith(":free") or e["model"].startswith("GM: "), e

    def test_retired_models_map_to_current_ones(self):
        from app.config import SUPPORTED_MODELS, current_model

        for old in ("GROQ: llama-3.3-70b-versatile", "GM: gemini-2.5-flash", "DS: deepseek-chat", "OR: google/gemini-2.5-flash"):
            assert current_model(old) in SUPPORTED_MODELS

    def test_model_lab_rank_is_list_position(self):
        from app.services.multi_llm import list_position

        answer = "Intro\n1. **HP** good\n2. **Lenovo LOQ** fast\n- Dell"
        assert list_position(answer, ["Lenovo"]) == 2
        assert list_position("Lenovo is fine.", ["Lenovo"]) is None


# ── Overview: per-engine performance ──────────────────────────────────────────

def test_engine_performance_groups_by_engine_day_and_prompt(client, user_factory, project_factory, test_db):
    user = user_factory()
    project = project_factory(user["headers"], domains=["pulsemetrics.io"])
    prompt = models.Prompt(project_id=project["id"], text="best analytics tool")
    test_db.add(prompt)
    test_db.flush()
    now = dt.datetime.utcnow()
    rows = [
        ("OR: openai/gpt-4o-mini", True, 0),
        ("OR: openai/gpt-4o-mini", False, 0),
        ("GM: gemini-2.5-flash", True, 1),  # retired id, counted as Gemini
        ("OR: google/gemini-2.5-flash-lite", True, 1),
        ("OR: perplexity/sonar", True, 0, "OR: nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free"),  # written by a fallback
    ]
    for model, mentioned, days_ago, *fallback in rows:
        ex = models.PromptExecution(
            prompt_id=prompt.id, status="done", model=model, answered_by=(fallback or [None])[0],
            created_at=now - dt.timedelta(days=days_ago),
        )
        test_db.add(ex)
        test_db.flush()
        if mentioned:
            test_db.add(models.BrandMention(execution_id=ex.id, sentence="PulseMetrics", matched_as="PulseMetrics"))
            test_db.add(models.WebSearchResult(execution_id=ex.id, url="https://pulsemetrics.io/a", domain="pulsemetrics.io", title="A", cited=True))
    test_db.commit()

    from app.config import CHATGPT, GEMINI, PERPLEXITY

    data = client.get(f"/api/projects/{project['id']}/engine-performance", headers=user["headers"]).json()
    engines = {e["model"]: e for e in data["engines"]}
    assert engines[CHATGPT]["answers"] == 2
    assert engines[CHATGPT]["mentioned"] == 1
    assert engines[GEMINI]["answers"] == 2
    assert engines[GEMINI]["own_cited"] == 2
    assert len(data["trend"]) == 2
    assert data["prompts"][0]["engines"][CHATGPT] == {"answers": 2, "mentioned": 1}
    # A fallback's answer stays under the engine it was asked for, marked as a fallback.
    nemotron = "OR: nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free"
    assert engines[PERPLEXITY]["answers"] == 1 and engines[PERPLEXITY]["fallback"] == 1
    assert engines[PERPLEXITY]["fallback_models"] == [nemotron]
    assert engines[CHATGPT]["fallback"] == 0 and engines[CHATGPT]["fallback_models"] == []
    assert data["prompts"][0]["engines"][PERPLEXITY]["fallback"] == 1
    assert data["answers"] == 5 and data["fallback_answers"] == 1


def test_answer_records_the_fallback_that_wrote_it(monkeypatch):
    from app.services import llm

    class Client:
        api_key = "k"

        class chat:
            class completions:
                @staticmethod
                def create(**kw):
                    raise AssertionError("not reached")

    def fake_fallback(model, user_keys, call):
        return _Resp("plain answer"), "OR: nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free"

    monkeypatch.setattr(llm, "call_with_fallback", fake_fallback)
    monkeypatch.setattr(llm, "searches_itself", lambda m: False)
    result = llm.run_prompt("best crm", model="OR: openai/gpt-4o-mini", user_keys={"openrouter": "k", "tavily": "t"})
    assert result.model == "OR: openai/gpt-4o-mini"
    assert result.answered_by == "OR: nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free"


class _Resp:
    def __init__(self, text):
        msg = type("M", (), {"content": text, "tool_calls": None, "annotations": None})()
        self.choices = [type("C", (), {"message": msg})()]


# ── Admin ───────────────────────────────────────────────────────────────────────

class TestAdmin:
    def test_answer_counts_add_up(self, client, admin_headers, user_factory, project_factory, test_db):
        user = user_factory()
        project = project_factory(user["headers"])
        prompt = models.Prompt(project_id=project["id"], text="q")
        test_db.add(prompt)
        test_db.flush()
        for status in ("done", "done", "failed", "queued"):
            test_db.add(models.PromptExecution(prompt_id=prompt.id, status=status, model="OR: openai/gpt-4o-mini"))
        test_db.commit()
        counts = client.get("/api/admin/usage", headers=admin_headers).json()["answers"]["24h"]
        assert counts["done"] >= 2 and counts["failed"] >= 1 and counts["queued"] >= 1
        assert counts["total"] == counts["done"] + counts["failed"] + counts["queued"] + counts["running"] + counts["other"]

    def test_users_are_paged(self, client, admin_headers, user_factory):
        for _ in range(3):
            user_factory()
        first = client.get("/api/admin/users?size=2&page=1", headers=admin_headers).json()
        second = client.get("/api/admin/users?size=2&page=2", headers=admin_headers).json()
        assert len(first["items"]) == 2 and first["total"] >= 3 and first["pages"] >= 2
        assert {u["id"] for u in first["items"]}.isdisjoint({u["id"] for u in second["items"]})

    def test_users_page_needs_admin(self, client, user_factory):
        assert client.get("/api/admin/users", headers=user_factory()["headers"]).status_code in (401, 403)

    def test_admin_workspace_lists_only_their_own_projects(self, client, admin_headers, user_factory, project_factory):
        other = user_factory()
        project_factory(other["headers"], brand_name="SomeoneElse")
        names = [p["brand_name"] for p in client.get("/api/projects", headers=admin_headers).json()]
        assert "SomeoneElse" not in names


def test_perplexity_fallback_searches_the_web_instead_of_answering_blind(monkeypatch):
    from app.services import llm

    calls = []

    def fake_fallback(model, user_keys, call):
        calls.append(model)
        return _Resp("an answer"), "OR: nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free"

    monkeypatch.setattr(llm, "call_with_fallback", fake_fallback)
    monkeypatch.setattr(llm, "_cooling", lambda m, k: False)
    result = llm.run_prompt("best crm", model="OR: perplexity/sonar", user_keys={"openrouter": "k", "tavily": "t"})
    # The blind self-search answer was dropped and the search pipeline ran instead.
    assert len(calls) >= 2
    assert result.answered_by == "OR: nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free"


def test_an_empty_answer_fails_instead_of_counting_as_done(monkeypatch):
    from app.services import llm

    monkeypatch.setattr(llm, "call_with_fallback", lambda model, keys, call: (_Resp(""), model))
    monkeypatch.setattr(llm, "searches_itself", lambda m: False)
    with pytest.raises(RuntimeError, match="empty answer"):
        llm.run_prompt("best crm", model="OR: openai/gpt-4o-mini", user_keys={"openrouter": "k", "tavily": "t"})


def test_a_rate_limited_key_hands_over_to_the_next_key_in_the_pool(monkeypatch):
    """Free models have a daily allowance per key: the next server key goes first,
    before the engine falls back to another model."""
    from app.core import model_health as mh

    monkeypatch.setenv("OPENROUTER_API_KEYS", "key-a,key-b")
    monkeypatch.setenv("OPENROUTER_API_KEY", "key-a")
    mh._local.clear()
    used = []

    def call(candidate, client, clean):
        used.append((candidate, client.api_key))
        if client.api_key == "key-a":
            raise _api_error(openai.RateLimitError, 429)
        return "ok"

    monkeypatch.setattr(mh, "cool_down", lambda *a, **k: None)
    result, model = mh.call_with_fallback("OR: nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free", {}, call)
    assert (result, model) == ("ok", "OR: nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free")
    assert used == [("OR: nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free", "key-a"), ("OR: nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free", "key-b")]


def test_a_dead_server_key_is_skipped_but_a_users_own_dead_key_fails(monkeypatch):
    from app.core import model_health as mh

    monkeypatch.setenv("OPENROUTER_API_KEYS", "dead-key,key-b")
    monkeypatch.setenv("OPENROUTER_API_KEY", "dead-key")
    mh._local.clear()
    cooled = []
    monkeypatch.setattr(mh, "cool_down", lambda model, key, *a, **k: cooled.append(key))

    def call(candidate, client, clean):
        if client.api_key in ("dead-key", "users-dead-key"):
            raise _api_error(openai.AuthenticationError, 401)
        return "ok"

    result, _ = mh.call_with_fallback("OR: nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free", {}, call)
    assert result == "ok" and cooled == ["dead-key"]

    with pytest.raises(openai.AuthenticationError):
        mh.call_with_fallback("OR: nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free", {"openrouter": "users-dead-key"}, call)


def test_an_upstream_provider_limit_cools_down_for_minutes_not_a_day():
    now = time.time()
    body = {"error": {"code": 429, "message": "Provider returned error", "metadata": {"provider_name": "Google AI Studio", "raw": "rate-limited upstream"}}}
    exc = _api_error(openai.RateLimitError, 429, body=body)
    assert model_health.reset_at(exc, now=now) == pytest.approx(now + model_health.UPSTREAM_COOLDOWN)


# ── Gemini limits: per-minute vs per-day cooldowns ───────────────────────────────

def _gemini_body(quota_id, delay="37s"):
    return [{"error": {
        "code": 429,
        "message": f"You exceeded your current quota. Please retry in {delay[:-1]}.2s.",
        "status": "RESOURCE_EXHAUSTED",
        "details": [
            {"@type": "type.googleapis.com/google.rpc.QuotaFailure",
             "violations": [{"quotaId": quota_id}]},
            {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": delay},
        ],
    }}]


class TestGeminiCooldown:
    def test_per_minute_limit_cools_down_for_the_retry_delay_not_a_day(self):
        now = time.time()
        exc = _api_error(openai.RateLimitError, 429, body=_gemini_body("GenerateRequestsPerMinutePerProjectPerModel-FreeTier"))
        assert model_health.reset_at(exc, now=now) == pytest.approx(now + 60, abs=1)  # 37s, floored to MIN_COOLDOWN

    def test_long_retry_delay_is_used(self):
        now = time.time()
        exc = _api_error(openai.RateLimitError, 429, body=_gemini_body("GenerateRequestsPerMinutePerProjectPerModel-FreeTier", "90s"))
        assert model_health.reset_at(exc, now=now) == pytest.approx(now + 90, abs=1)

    def test_per_day_limit_cools_down_until_pacific_midnight(self):
        now = dt.datetime(2026, 12, 11, 4, 0, tzinfo=dt.timezone.utc).timestamp()  # 8 PM Pacific, Dec 10
        exc = _api_error(openai.RateLimitError, 429, body=_gemini_body("GenerateRequestsPerDayPerProjectPerModel-FreeTier"))
        assert model_health.reset_at(exc, now=now) == dt.datetime(2026, 12, 11, 8, 0, tzinfo=dt.timezone.utc).timestamp()

    def test_retry_in_message_is_read_without_details(self):
        now = time.time()
        body = {"error": {"code": 429, "message": "Quota exceeded. Please retry in 120.5s."}}
        exc = _api_error(openai.RateLimitError, 429, body=body)
        assert model_health.reset_at(exc, now=now) == pytest.approx(now + 120.5, abs=1)
