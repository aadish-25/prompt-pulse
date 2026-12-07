"""
Regression tests for the December 2026 audit fixes: server-funded usage must stay
inside the free tier, and a few correctness bugs in summary/results.
"""
from app import models


def _add_prompts(client, headers, project_id, count=1):
    texts = [f"best observability tool question {i}" for i in range(count)]
    res = client.post(f"/api/projects/{project_id}/prompts/bulk", json={"texts": texts}, headers=headers)
    assert res.status_code == 200, res.text
    return res.json()


def _seed_executions(db, prompt_id, count):
    for _ in range(count):
        db.add(models.PromptExecution(prompt_id=prompt_id, status="done", model="OR: openai/gpt-4o-mini"))
    db.commit()


class TestPartialByokDoesNotLiftQuota:
    def test_unrelated_provider_key_is_not_byok_for_openrouter_runs(
        self, client, user_factory, project_factory, test_db, mock_external_ai
    ):
        user = user_factory()
        project = project_factory(user["headers"])
        prompt = _add_prompts(client, user["headers"], project["id"])[0]
        _seed_executions(test_db, prompt["id"], 5)  # free tier fully used

        # A Tavily key alone must not unlock unlimited OpenRouter runs on the server key.
        headers = {**user["headers"], "X-Tavily-Key": "tvly-anything"}
        res = client.post(
            f"/api/projects/{project['id']}/runs/multi-model",
            json={"models": ["OR: openai/gpt-4o-mini"], "rounds": 1},
            headers=headers,
        )
        assert res.status_code == 402

    def test_matching_provider_key_still_bypasses_quota(
        self, client, user_factory, project_factory, test_db, mock_external_ai
    ):
        user = user_factory()
        project = project_factory(user["headers"])
        prompt = _add_prompts(client, user["headers"], project["id"])[0]
        _seed_executions(test_db, prompt["id"], 5)

        headers = {**user["headers"], "X-OpenRouter-Key": "sk-or-v1-user-key"}
        res = client.post(
            f"/api/projects/{project['id']}/runs/multi-model",
            json={"models": ["OR: openai/gpt-4o-mini"], "rounds": 1},
            headers=headers,
        )
        assert res.status_code == 200, res.text

    def test_mixed_engines_need_a_key_for_every_provider(
        self, client, user_factory, project_factory, test_db, mock_external_ai
    ):
        user = user_factory()
        project = project_factory(user["headers"])
        prompt = _add_prompts(client, user["headers"], project["id"])[0]
        _seed_executions(test_db, prompt["id"], 5)

        headers = {**user["headers"], "X-OpenRouter-Key": "sk-or-v1-user-key"}
        res = client.post(
            f"/api/projects/{project['id']}/runs/multi-model",
            json={"models": ["OR: openai/gpt-4o-mini", "GROQ: llama-3.3-70b-versatile"], "rounds": 1},
            headers=headers,
        )
        assert res.status_code == 402


class TestServerFundedModelAllowlist:
    def test_unsupported_model_rejected_without_byok(self, client, user_factory, project_factory):
        user = user_factory()
        project = project_factory(user["headers"])
        _add_prompts(client, user["headers"], project["id"])
        res = client.post(
            f"/api/projects/{project['id']}/runs/multi-model",
            json={"models": ["OR: openai/o1-pro"], "rounds": 1},
            headers=user["headers"],
        )
        assert res.status_code == 422
        assert "o1-pro" in res.json()["detail"]

    def test_unsupported_model_allowed_with_own_key(self, client, user_factory, project_factory, mock_external_ai):
        user = user_factory()
        project = project_factory(user["headers"])
        _add_prompts(client, user["headers"], project["id"])
        headers = {**user["headers"], "X-OpenRouter-Key": "sk-or-v1-user-key"}
        res = client.post(
            f"/api/projects/{project['id']}/runs/multi-model",
            json={"models": ["OR: openai/o1-pro"], "rounds": 1},
            headers=headers,
        )
        assert res.status_code == 200, res.text


class TestDemoQuotaIsShared:
    def test_new_demo_project_does_not_reset_allowance(self, client, demo_headers, test_db, project_factory):
        first = project_factory(demo_headers, brand_name="DemoOne")
        prompt = _add_prompts(client, demo_headers, first["id"])[0]
        _seed_executions(test_db, prompt["id"], 5)

        second = project_factory(demo_headers, brand_name="DemoTwo")
        _add_prompts(client, demo_headers, second["id"])

        quota = client.get(f"/api/auth/quota/{second['id']}", headers=demo_headers).json()
        assert quota["remaining"] == 0

        res = client.post(
            f"/api/projects/{second['id']}/runs/multi-model",
            json={"models": ["OR: openai/gpt-4o-mini"], "rounds": 1},
            headers=demo_headers,
        )
        assert res.status_code == 402


class TestUntrackedLlmEndpointsAreMetered:
    def test_demo_compare_requires_own_key(self, client, demo_headers, project_factory, mock_external_ai):
        project = project_factory(demo_headers, brand_name="DemoCompare")
        res = client.post(
            f"/api/projects/{project['id']}/compare-models",
            json={"prompt_text": "best tools?"},
            headers=demo_headers,
        )
        assert res.status_code == 402
        assert res.json()["detail"]["code"] == "BYOK_REQUIRED"

    def test_member_compare_spends_free_runs(self, client, user_factory, project_factory, mock_external_ai):
        user = user_factory()
        project = project_factory(user["headers"])
        res = client.post(
            f"/api/projects/{project['id']}/compare-models",
            json={"prompt_text": "best tools?"},
            headers=user["headers"],
        )
        assert res.status_code == 200, res.text
        quota = client.get(f"/api/auth/quota/{project['id']}", headers=user["headers"]).json()
        assert quota["used_prompts"] == 4

        # Second comparison would exceed the 5-run allowance.
        res = client.post(
            f"/api/projects/{project['id']}/compare-models",
            json={"prompt_text": "best tools?"},
            headers=user["headers"],
        )
        assert res.status_code == 402


class TestCycleConcurrencyGuard:
    def test_queued_cycle_blocks_a_second_start(self, client, user_factory, project_factory, test_db):
        user = user_factory()
        project = project_factory(user["headers"])
        _add_prompts(client, user["headers"], project["id"])
        test_db.add(models.TrackingCycle(project_id=project["id"], status="queued"))
        test_db.commit()

        res = client.post(
            f"/api/projects/{project['id']}/runs/multi-model",
            json={"models": ["OR: openai/gpt-4o-mini"], "rounds": 1},
            headers=user["headers"],
        )
        assert res.status_code == 409


class TestSummaryDomainMatching:
    def test_substring_domain_is_not_counted_as_own(self, client, user_factory, project_factory, test_db):
        user = user_factory()
        project = project_factory(user["headers"], domains=["a.com"])
        prompt = _add_prompts(client, user["headers"], project["id"])[0]
        ex = models.PromptExecution(prompt_id=prompt["id"], status="done")
        test_db.add(ex)
        test_db.flush()
        test_db.add(models.WebSearchResult(execution_id=ex.id, url="https://panda.com/x", domain="panda.com", cited=True))
        test_db.commit()

        summary = client.get(f"/api/projects/{project['id']}/summary", headers=user["headers"]).json()
        assert summary["own_domain_cited_count"] == 0

    def test_subdomain_is_counted_as_own(self, client, user_factory, project_factory, test_db):
        user = user_factory()
        project = project_factory(user["headers"], domains=["https://www.a.com/"])
        prompt = _add_prompts(client, user["headers"], project["id"])[0]
        ex = models.PromptExecution(prompt_id=prompt["id"], status="done")
        test_db.add(ex)
        test_db.flush()
        test_db.add(models.WebSearchResult(execution_id=ex.id, url="https://blog.a.com/x", domain="blog.a.com", cited=True))
        test_db.commit()

        summary = client.get(f"/api/projects/{project['id']}/summary", headers=user["headers"]).json()
        assert summary["own_domain_cited_count"] == 1


class TestResultsOrdering:
    def test_results_are_newest_first_including_single_runs(self, client, user_factory, project_factory, test_db):
        import datetime as dt

        user = user_factory()
        project = project_factory(user["headers"])
        prompt = _add_prompts(client, user["headers"], project["id"])[0]
        batch = models.TrackingBatch(project_id=project["id"], rounds=1, status="done")
        test_db.add(batch)
        test_db.flush()
        now = dt.datetime(2026, 12, 1, 12, 0)
        old_batched = models.PromptExecution(prompt_id=prompt["id"], status="done", batch_id=batch.id, created_at=now - dt.timedelta(days=2))
        new_single = models.PromptExecution(prompt_id=prompt["id"], status="done", created_at=now)
        test_db.add_all([old_batched, new_single])
        test_db.commit()

        rows = client.get(f"/api/projects/{project['id']}/results", headers=user["headers"]).json()
        assert [r["id"] for r in rows] == [new_single.id, old_batched.id]


class TestUsernameUniqueness:
    def test_underscore_is_not_a_wildcard(self, client, user_factory):
        user_factory(username="axb")
        res = client.post(
            "/api/auth/register",
            json={"username": "a_b", "email": "a_b@promptpulse-test.io", "password": "P@ssword2026!Secure"},
        )
        assert res.status_code == 200, res.text

    def test_case_insensitive_duplicate_rejected(self, client, user_factory):
        user_factory(username="CaseUser")
        res = client.post(
            "/api/auth/register",
            json={"username": "caseuser", "email": "other@promptpulse-test.io", "password": "P@ssword2026!Secure"},
        )
        assert res.status_code == 409
