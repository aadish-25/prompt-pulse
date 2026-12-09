"""
Retrying failed runs: each failed prompt goes back to the engine it failed on, and
one user can never see or retry another user's runs.
"""
from datetime import datetime, timedelta

from app import models

ENGINE_A = "OR: openai/o1-pro"
ENGINE_B = "OR: anthropic/claude-sonnet-4.6"


def _prompts(client, headers, project_id, count=2):
    texts = [f"best observability tool question {i}" for i in range(count)]
    res = client.post(f"/api/projects/{project_id}/prompts/bulk", json={"texts": texts}, headers=headers)
    assert res.status_code == 200, res.text
    return res.json()


def _run(test_db, prompt_id, model, status, minutes_ago):
    ex = models.PromptExecution(
        prompt_id=prompt_id, model=model, status=status, created_at=datetime.utcnow() - timedelta(minutes=minutes_ago)
    )
    test_db.add(ex)
    test_db.commit()
    return ex


def _setup(client, user_factory, project_factory, test_db):
    user = user_factory()
    project = project_factory(user["headers"])
    p1, p2 = _prompts(client, user["headers"], project["id"])
    _run(test_db, p1["id"], ENGINE_A, "failed", 60)
    _run(test_db, p2["id"], ENGINE_B, "failed", 60)
    # p1 failed on B too but has succeeded on B since, so it isn't retried there.
    _run(test_db, p1["id"], ENGINE_B, "failed", 50)
    _run(test_db, p1["id"], ENGINE_B, "done", 10)
    return user, project, p1, p2


class TestRetryFailed:
    def test_failed_pairs_skip_runs_that_succeeded_later(self, client, user_factory, project_factory, test_db):
        user, project, _, _ = _setup(client, user_factory, project_factory, test_db)
        res = client.get(f"/api/projects/{project['id']}/runs/failed-pairs", headers=user["headers"])
        assert res.status_code == 200, res.text
        assert res.json() == {"total": 2, "by_engine": {ENGINE_A: 1, ENGINE_B: 1}}

    def test_retry_runs_each_prompt_on_the_engine_it_failed_on(
        self, client, user_factory, project_factory, test_db, mock_external_ai
    ):
        user, project, p1, p2 = _setup(client, user_factory, project_factory, test_db)
        headers = {**user["headers"], "X-OpenRouter-Key": "sk-or-v1-user-key"}
        res = client.post(f"/api/projects/{project['id']}/runs/retry-failed", json={}, headers=headers)
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["total_runs"] == 2
        planned = {(b["model"], b["total_runs"]) for b in body["batches"]}
        assert planned == {(ENGINE_A, 1), (ENGINE_B, 1)}
        batch_prompts = {
            b.model: {e.prompt_id for e in test_db.query(models.PromptExecution).filter_by(batch_id=b.id)}
            for b in test_db.query(models.TrackingBatch).filter_by(cycle_id=body["cycle_id"])
        }
        assert batch_prompts == {ENGINE_A: {p1["id"]}, ENGINE_B: {p2["id"]}}

    def test_nothing_to_retry_is_a_400(self, client, user_factory, project_factory):
        user = user_factory()
        project = project_factory(user["headers"])
        res = client.post(f"/api/projects/{project['id']}/runs/retry-failed", json={}, headers=user["headers"])
        assert res.status_code == 400

    def test_another_user_cannot_retry_or_read_your_runs(self, client, user_factory, project_factory, test_db):
        user, project, p1, _ = _setup(client, user_factory, project_factory, test_db)
        intruder = user_factory()
        assert client.post(f"/api/projects/{project['id']}/runs/retry-failed", json={}, headers=intruder["headers"]).status_code == 404
        assert client.get(f"/api/projects/{project['id']}/runs/failed-pairs", headers=intruder["headers"]).status_code == 404
        run = test_db.query(models.PromptExecution).filter_by(prompt_id=p1["id"]).first()
        assert client.get(f"/api/executions/{run.id}", headers=intruder["headers"]).status_code == 404
        own = client.get(f"/api/executions/{run.id}", headers=user["headers"])
        assert own.status_code == 200
        assert own.json()["project_id"] == project["id"]
