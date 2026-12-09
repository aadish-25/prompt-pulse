"""
Regression tests for the December 2026 audit fixes: model allow-list, cycle
concurrency, and a few correctness bugs in summary/results. The free-trial rules
that replaced the old quota are covered in test_free_trial.py.
"""
from app import models


def _add_prompts(client, headers, project_id, count=1):
    texts = [f"best observability tool question {i}" for i in range(count)]
    res = client.post(f"/api/projects/{project_id}/prompts/bulk", json={"texts": texts}, headers=headers)
    assert res.status_code == 200, res.text
    return res.json()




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
        assert "o1-pro isn't part of the free trial" in res.json()["detail"]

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


class TestCycleConcurrencyGuard:
    def test_queued_cycle_blocks_a_second_start(self, client, user_factory, project_factory, test_db):
        user = user_factory()
        project = project_factory(user["headers"])
        _add_prompts(client, user["headers"], project["id"])
        test_db.add(models.TrackingCycle(project_id=project["id"], status="queued"))
        test_db.commit()

        res = client.post(
            f"/api/projects/{project['id']}/runs/multi-model",
            json={"models": ["OR: nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free"], "rounds": 1},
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

        rows = client.get(f"/api/projects/{project['id']}/runs", headers=user["headers"]).json()["items"]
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
