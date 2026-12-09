"""
The free trial that replaced the shared demo account: 2 runs of up to 5 prompts on
up to 2 cheap engines, paid only by the trial keys, lifted only by the user's own
AI + Tavily keys.
"""
import pytest
from fastapi import HTTPException

import app.config as config
import app.services.search as search_module
from app import models, trial
from app.auth import create_access_token
from app.config import resolve_llm
from app.services.llm import PromptResult
from app.trial import Credentials, TrialNotConfigured

CHEAP = "OR: nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free"
CHEAP_GROQ = "GM: gemini-flash-lite-latest"
OWN_KEYS = {"X-OpenRouter-Key": "sk-or-user", "X-Gemini-Key": "gm-user", "X-Groq-Key": "gsk-user", "X-Tavily-Key": "tvly-user"}


def _prompts(client, headers, project_id, count):
    res = client.post(
        f"/api/projects/{project_id}/prompts/bulk",
        json={"texts": [f"which analytics tool is best, take {i}" for i in range(count)]},
        headers=headers,
    )
    assert res.status_code == 200, res.text
    return res.json()


def _cycle(client, headers, project_id, models_=(CHEAP,), rounds=1, prompt_ids=None):
    body = {"models": list(models_), "rounds": rounds}
    if prompt_ids is not None:
        body["prompt_ids"] = prompt_ids
    return client.post(f"/api/projects/{project_id}/runs/multi-model", json=body, headers=headers)


def _trial(client, headers):
    res = client.get("/api/auth/trial", headers=headers)
    assert res.status_code == 200, res.text
    return res.json()


@pytest.fixture
def member(user_factory, project_factory, client):
    user = user_factory()
    project = project_factory(user["headers"])
    prompts = _prompts(client, user["headers"], project["id"], 5)
    return {**user, "project": project, "prompts": prompts}


class TestAllowance:
    def test_new_account_starts_with_two_runs(self, client, member, monkeypatch):
        monkeypatch.setattr(config, "DEMO_OPENROUTER_API_KEY", "sk-or-trial")
        usage = _trial(client, member["headers"])
        assert usage["runs_used"] == 0
        assert usage["runs_limit"] == 2
        assert usage["runs_left"] == 2
        assert usage["prompts_per_run"] == 5
        assert usage["engines_per_run"] == 2
        assert CHEAP in usage["trial_models"]
        assert "OR: openai/gpt-5" not in usage["trial_models"]

    def test_me_reports_the_trial(self, client, member):
        me = client.get("/api/auth/me", headers=member["headers"]).json()
        assert me["trial"]["runs_left"] == 2
        assert "is_demo" not in me

    def test_two_runs_then_blocked(self, client, member, mock_external_ai):
        pid = member["project"]["id"]
        assert _cycle(client, member["headers"], pid).status_code == 200
        assert _cycle(client, member["headers"], pid).status_code == 200
        third = _cycle(client, member["headers"], pid)
        assert third.status_code == 402
        detail = third.json()["detail"]
        assert detail["code"] == "TRIAL_EXHAUSTED"
        assert "2 free runs" in detail["message"]
        assert _trial(client, member["headers"])["runs_left"] == 0

    def test_runs_are_shared_across_projects(self, client, member, project_factory, mock_external_ai):
        other = project_factory(member["headers"], brand_name="SecondBrand")
        _prompts(client, member["headers"], other["id"], 1)
        assert _cycle(client, member["headers"], member["project"]["id"]).status_code == 200
        assert _cycle(client, member["headers"], other["id"]).status_code == 200
        assert _cycle(client, member["headers"], other["id"]).status_code == 402

    def test_a_small_run_still_uses_a_whole_run(self, client, member, mock_external_ai):
        one_prompt = [member["prompts"][0]["id"]]
        assert _cycle(client, member["headers"], member["project"]["id"], prompt_ids=one_prompt).status_code == 200
        assert _trial(client, member["headers"])["runs_used"] == 1

    def test_single_prompt_rerun_uses_a_run(self, client, member, mock_external_ai):
        res = client.post(f"/api/prompts/{member['prompts'][0]['id']}/run-once", headers=member["headers"])
        assert res.status_code == 200, res.text
        assert _trial(client, member["headers"])["runs_used"] == 1

    def test_the_last_run_cannot_be_taken_twice(self, client, member, test_db):
        """The reservation is a conditional UPDATE, so it can't over-spend even if two requests race."""
        record = test_db.get(models.User, member["id"])
        record.trial_runs_used = 1
        test_db.commit()

        class Caller:
            is_admin = False
            user_id = member["id"]

        assert trial._reserve(test_db, member["id"], models.User.trial_runs_used, trial.TRIAL_RUNS) is True
        assert trial._reserve(test_db, member["id"], models.User.trial_runs_used, trial.TRIAL_RUNS) is False
        with pytest.raises(HTTPException) as exc:
            trial.authorize_tracking(test_db, Caller(), {}, engines=[CHEAP], prompt_count=1)
        assert exc.value.status_code == 402
        test_db.refresh(record)
        assert record.trial_runs_used == trial.TRIAL_RUNS


class TestRunShape:
    def test_more_than_five_prompts_is_refused(self, client, member, mock_external_ai):
        _prompts(client, member["headers"], member["project"]["id"], 1)  # now 6 active
        res = _cycle(client, member["headers"], member["project"]["id"])
        assert res.status_code == 422
        assert "up to 5 prompts" in res.json()["detail"]
        assert _trial(client, member["headers"])["runs_used"] == 0

    def test_more_than_two_engines_is_refused(self, client, member):
        res = _cycle(
            client, member["headers"], member["project"]["id"],
            models_=(CHEAP, CHEAP_GROQ, "OR: google/gemini-2.5-flash"),
        )
        assert res.status_code == 422
        assert "up to 2 engines" in res.json()["detail"]

    def test_repeated_engine_counts_once(self, client, member, mock_external_ai):
        res = _cycle(client, member["headers"], member["project"]["id"], models_=(CHEAP, CHEAP, CHEAP_GROQ))
        assert res.status_code == 200, res.text

    def test_extra_rounds_are_refused(self, client, member):
        res = _cycle(client, member["headers"], member["project"]["id"], rounds=2)
        assert res.status_code == 422
        assert "once" in res.json()["detail"]

    def test_expensive_model_needs_own_key(self, client, member):
        res = _cycle(client, member["headers"], member["project"]["id"], models_=("OR: openai/gpt-5",))
        assert res.status_code == 422
        assert res.json()["detail"] == "gpt-5 isn't part of the free trial. Add your own OpenRouter key in My Profile to use it."

    def test_expensive_model_with_own_ai_key_still_uses_trial_search(self, client, member, mock_external_ai):
        headers = {**member["headers"], "X-OpenRouter-Key": "sk-or-user"}
        res = _cycle(client, headers, member["project"]["id"], models_=("OR: openai/gpt-5",))
        assert res.status_code == 200, res.text
        assert _trial(client, member["headers"])["runs_used"] == 1


class TestOwnKeysLiftTheLimits:
    def test_ai_key_without_tavily_is_still_the_trial(self, client, member, test_db, mock_external_ai):
        record = test_db.get(models.User, member["id"])
        record.trial_runs_used = 2
        test_db.commit()
        headers = {**member["headers"], "X-OpenRouter-Key": "sk-or-user"}
        assert _cycle(client, headers, member["project"]["id"]).status_code == 402

    def test_key_for_one_engine_does_not_cover_another(self, client, member, test_db):
        record = test_db.get(models.User, member["id"])
        record.trial_runs_used = 2
        test_db.commit()
        # Every engine goes through OpenRouter now, so a Groq key covers none of them.
        headers = {**member["headers"], "X-Groq-Key": "gsk-user", "X-Tavily-Key": "tvly-user"}
        assert _cycle(client, headers, member["project"]["id"], models_=(CHEAP, CHEAP_GROQ)).status_code == 402

    def test_full_own_keys_are_unlimited(self, client, member, test_db, mock_external_ai):
        record = test_db.get(models.User, member["id"])
        record.trial_runs_used = 2
        test_db.commit()
        headers = {**member["headers"], **OWN_KEYS}
        _prompts(client, member["headers"], member["project"]["id"], 5)  # 10 prompts
        res = _cycle(client, headers, member["project"]["id"], models_=(CHEAP, CHEAP_GROQ, "OR: openai/gpt-5"), rounds=2)
        assert res.status_code == 200, res.text
        assert _trial(client, member["headers"])["runs_used"] == 2


class TestTrialUsesOnlyTrialKeys:
    def test_trial_run_is_marked_as_trial(self, client, member, monkeypatch):
        seen = []

        def fake_run_prompt(prompt_text, model=None, user_keys=None):
            seen.append(user_keys)
            return PromptResult(answer="ok", queries=[], sources=[], model=model or CHEAP, forced_min_searches=False)

        monkeypatch.setattr("app.services.runner.run_prompt", fake_run_prompt)
        monkeypatch.setattr("app.services.runner.analyze_answer", lambda *a, **k: None)
        client.post(f"/api/prompts/{member['prompts'][0]['id']}/run-once", headers=member["headers"])
        assert seen and all(trial.is_trial(k) for k in seen)

    def test_resolve_llm_uses_trial_key_not_main_key(self, monkeypatch):
        monkeypatch.setattr(config, "DEMO_OPENROUTER_API_KEY", "sk-or-TRIAL")
        monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-MAIN")
        client, model = resolve_llm(CHEAP, user_keys=Credentials(trial=True))
        assert client.api_key == "sk-or-TRIAL"
        assert model == "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free"

        server_client, _ = resolve_llm(CHEAP, user_keys=Credentials())
        assert server_client.api_key == "sk-or-MAIN"

    def test_missing_trial_key_never_falls_back_to_main(self, monkeypatch):
        monkeypatch.setattr(config, "DEMO_GROQ_API_KEY", "")
        monkeypatch.setenv("GROQ_API_KEY", "gsk-MAIN")
        with pytest.raises(TrialNotConfigured):
            resolve_llm(CHEAP_GROQ, user_keys=Credentials(trial=True))

    def test_users_own_key_wins_over_trial_key(self, monkeypatch):
        monkeypatch.setattr(config, "DEMO_OPENROUTER_API_KEY", "sk-or-TRIAL")
        client, _ = resolve_llm(CHEAP, user_keys=Credentials({"openrouter": "sk-or-USER"}, trial=True))
        assert client.api_key == "sk-or-USER"

    def test_unknown_provider_on_trial_is_refused(self, monkeypatch):
        monkeypatch.setenv("DEEPSEEK_API_KEY", "ds-MAIN")
        with pytest.raises(TrialNotConfigured):
            resolve_llm("DS: deepseek-chat", user_keys=Credentials(trial=True))

    def test_trial_search_uses_trial_tavily_key_and_basic_depth(self, monkeypatch):
        calls = {}

        class FakeTavily:
            def __init__(self, api_key):
                calls["key"] = api_key

            def search(self, query, max_results, search_depth, timeout=None):
                calls["depth"] = search_depth
                return {"results": []}

        monkeypatch.setattr(search_module, "TavilyClient", FakeTavily)
        monkeypatch.setenv("TAVILY_API_KEY", "tvly-MAIN")
        monkeypatch.setenv("DEMO_TAVILY_API_KEY", "tvly-TRIAL")
        search_module.search("q", trial=True)
        assert calls == {"key": "tvly-TRIAL", "depth": "basic"}

        search_module.search("q")
        assert calls == {"key": "tvly-MAIN", "depth": "advanced"}

    def test_trial_search_without_trial_key_is_refused(self, monkeypatch):
        monkeypatch.setenv("TAVILY_API_KEY", "tvly-MAIN")
        monkeypatch.setenv("DEMO_TAVILY_API_KEY", "")
        with pytest.raises(TrialNotConfigured):
            search_module.search("q", trial=True)


class TestRefunds:
    def test_run_where_everything_failed_is_given_back(self, client, member, monkeypatch):
        def broken(*args, **kwargs):
            raise RuntimeError("provider outage")

        monkeypatch.setattr("app.services.runner.run_prompt", broken)
        res = _cycle(client, member["headers"], member["project"]["id"])
        assert res.status_code == 200
        assert _trial(client, member["headers"])["runs_used"] == 0

    def test_partly_successful_run_is_not_given_back(self, client, member, mock_external_ai):
        assert _cycle(client, member["headers"], member["project"]["id"]).status_code == 200
        assert _trial(client, member["headers"])["runs_used"] == 1


class TestOtherFeatures:
    def test_three_free_prompt_suggestions(self, client, member, mock_external_ai):
        url = f"/api/projects/{member['project']['id']}/prompts/generate-variants"
        for _ in range(3):
            assert client.post(url, json={"count": 3}, headers=member["headers"]).status_code == 200
        res = client.post(url, json={"count": 3}, headers=member["headers"])
        assert res.status_code == 402
        assert res.json()["detail"]["code"] == "TRIAL_SUGGESTIONS_EXHAUSTED"
        # Suggestions don't touch tracking runs.
        assert _trial(client, member["headers"])["runs_used"] == 0

    def test_failed_suggestion_is_given_back(self, client, member, monkeypatch):
        def broken(**kwargs):
            raise RuntimeError("provider outage")

        monkeypatch.setattr("app.api.projects.generate_prompt_variants", broken)
        url = f"/api/projects/{member['project']['id']}/prompts/generate-variants"
        with pytest.raises(RuntimeError):
            client.post(url, json={"count": 3}, headers=member["headers"])
        assert _trial(client, member["headers"])["suggestions_used"] == 0

    def test_model_comparison_needs_own_key(self, client, member, mock_external_ai):
        url = f"/api/projects/{member['project']['id']}/compare-models"
        res = client.post(url, json={"prompt_text": "best tools?"}, headers=member["headers"])
        assert res.status_code == 402
        assert res.json()["detail"]["code"] == "BYOK_REQUIRED"

        ok = client.post(url, json={"prompt_text": "best tools?"}, headers={**member["headers"], **OWN_KEYS})
        assert ok.status_code == 200, ok.text

    def test_missing_trial_key_returns_503_not_main_key(self, client, member, monkeypatch):
        def needs_trial_key(**kwargs):
            raise TrialNotConfigured("The free trial isn't set up for this engine yet.")

        monkeypatch.setattr("app.api.projects.generate_prompt_variants", needs_trial_key)
        url = f"/api/projects/{member['project']['id']}/prompts/generate-variants"
        res = client.post(url, json={"count": 3}, headers=member["headers"])
        assert res.status_code == 503
        assert "isn't set up" in res.json()["detail"]


class TestDemoAccountIsGone:
    def test_demo_login_endpoint_is_removed(self, client):
        assert client.post("/api/auth/demo-login").status_code in (404, 405)

    def test_demo_demo_credentials_are_rejected(self, client):
        res = client.post("/api/auth/login", json={"username": "demo", "password": "demo"})
        assert res.status_code == 401

    def test_old_demo_tokens_are_rejected(self, client, demo_headers):
        assert client.get("/api/projects", headers=demo_headers).status_code == 401

    def test_requests_without_a_session_are_rejected(self, client):
        assert client.get("/api/projects").status_code == 401
        assert client.post("/api/projects", json={"brand_name": "X", "domain": ["x.com"]}).status_code == 401

    def test_token_without_account_id_is_rejected(self, client):
        token = create_access_token({"sub": "someone", "role": "user"})
        assert client.get("/api/projects", headers={"Authorization": f"Bearer {token}"}).status_code == 401

    def test_old_ownerless_projects_are_admin_only(self, client, member, admin_headers, test_db):
        legacy = models.Project(brand_name="OldDemo", domain=["olddemo.com"], aliases=[], competitors=[])
        test_db.add(legacy)
        test_db.commit()
        assert client.get(f"/api/projects/{legacy.id}", headers=member["headers"]).status_code == 404
        assert all(p["id"] != legacy.id for p in client.get("/api/projects", headers=member["headers"]).json())
        assert client.get(f"/api/projects/{legacy.id}", headers=admin_headers).status_code == 200

    def test_admin_is_unlimited(self, client, admin_headers, project_factory, mock_external_ai):
        project = project_factory(admin_headers, brand_name="AdminBrand")
        _prompts(client, admin_headers, project["id"], 7)
        res = _cycle(client, admin_headers, project["id"], models_=(CHEAP, CHEAP_GROQ, "OR: openai/gpt-5"))
        assert res.status_code == 200, res.text
        assert _trial(client, admin_headers)["is_unlimited"] is True


# A Gemini id with no OpenRouter mapping, so it still goes to Google directly.
GM_MODEL = "GM: gemini-direct-test"


class TestGeminiDirect:
    def test_gemini_routes_to_google_with_the_server_key(self, monkeypatch):
        monkeypatch.setenv("GEMINI_API_KEY", "server-gemini")
        client, model = resolve_llm(GM_MODEL, {})
        assert model == "gemini-direct-test"
        assert str(client.base_url).startswith("https://generativelanguage.googleapis.com/")
        assert client.api_key == "server-gemini"

    def test_users_gemini_key_is_read_from_its_header(self, client, member, monkeypatch):
        from app.auth import get_byok_keys_from_request

        class Req:
            headers = {"X-Gemini-Key": " user-gemini "}

        assert get_byok_keys_from_request(Req()) == {"gemini": "user-gemini"}
        gm_client, _ = resolve_llm(GM_MODEL, {"gemini": "user-gemini"})
        assert gm_client.api_key == "user-gemini"

    def test_trial_gemini_uses_only_the_trial_gemini_key(self, monkeypatch):
        monkeypatch.setenv("GEMINI_API_KEY", "server-gemini")
        monkeypatch.setattr(config, "DEMO_GEMINI_API_KEY", "")
        with pytest.raises(TrialNotConfigured):
            resolve_llm(GM_MODEL, Credentials({}, trial=True))
        monkeypatch.setattr(config, "DEMO_GEMINI_API_KEY", "trial-gemini")
        gm_client, _ = resolve_llm(GM_MODEL, Credentials({}, trial=True))
        assert gm_client.api_key == "trial-gemini"

    def test_trial_lists_only_engines_with_a_trial_key(self, client, member, monkeypatch):
        monkeypatch.setattr(config, "DEMO_OPENROUTER_API_KEY", "")
        monkeypatch.setattr(config, "DEMO_GROQ_API_KEY", "gsk-trial")
        monkeypatch.setattr(config, "DEMO_GEMINI_API_KEY", "")
        # Every trial engine is on OpenRouter, so without its trial key none is offered.
        assert _trial(client, member["headers"])["trial_models"] == []
