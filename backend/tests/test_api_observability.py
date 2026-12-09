"""/api/admin/observability: latency, success, rate-limit failover and cache, from real answers only."""
import uuid
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app import models
from app.api.admin import is_rate_limit_error, percentile
from app.config import DEMO_PROJECT_NAME
from app.db import SessionLocal
from app.main import app

client = TestClient(app)


def _admin() -> dict:
    from app.auth import ADMIN_USERNAME, create_access_token

    return {"Authorization": f"Bearer {create_access_token({'sub': ADMIN_USERNAME, 'role': 'admin'})}"}


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _seed(brand: str, model: str, answers: list[dict]) -> None:
    db = SessionLocal()
    try:
        project = models.Project(brand_name=brand, domain=[], aliases=[], competitors=[])
        db.add(project)
        db.flush()
        prompt = models.Prompt(project_id=project.id, text="best tools?")
        db.add(prompt)
        db.flush()
        for a in answers:
            db.add(models.PromptExecution(prompt_id=prompt.id, model=model, **a))
        db.commit()
    finally:
        db.close()


def _engine(body: dict, model: str) -> dict | None:
    return next((e for e in body["by_engine"] if e["model"] == model), None)


def test_percentile_nearest_rank():
    assert percentile([], 50) is None
    assert percentile([7], 95) == 7
    values = list(range(1, 101))  # 1..100
    assert percentile(values, 50) == 50
    assert percentile(values, 95) == 95
    assert percentile([400, 100, 300, 200], 50) == 200


def test_rate_limit_errors_are_recognised():
    assert is_rate_limit_error("Error code: 429 - Too Many Requests")
    assert is_rate_limit_error("Rate limit exceeded for model")
    assert is_rate_limit_error("402 insufficient credits")
    assert not is_rate_limit_error("Connection reset by peer")
    assert not is_rate_limit_error(None)


def test_observability_is_admin_only():
    assert client.get("/api/admin/observability").status_code == 401


def test_observability_rejects_unknown_range():
    assert client.get("/api/admin/observability?range=1y", headers=_admin()).status_code == 422


def test_observability_metrics_for_an_engine():
    model = f"TEST: obs-{uuid.uuid4().hex[:8]}"
    now = _now()
    _seed(
        f"Real brand {uuid.uuid4().hex[:6]}",
        model,
        [
            {"status": "done", "duration_ms": 1000, "created_at": now - timedelta(hours=1)},
            {"status": "done", "duration_ms": 2000, "created_at": now - timedelta(hours=2)},
            {"status": "done", "duration_ms": 3000, "created_at": now - timedelta(hours=3), "answered_by": "OR: free/fallback"},
            {"status": "done", "duration_ms": 9000, "created_at": now - timedelta(hours=4)},
            {"status": "failed", "duration_ms": 500, "created_at": now - timedelta(hours=5), "error": "Error code: 429 rate limit"},
            {"status": "failed", "duration_ms": 500, "created_at": now - timedelta(hours=6), "error": "Bad JSON"},
            {"status": "queued", "created_at": now - timedelta(minutes=5)},
            # Outside the 24h window, inside 7d.
            {"status": "done", "duration_ms": 100, "created_at": now - timedelta(days=3)},
        ],
    )

    res = client.get("/api/admin/observability?range=24h", headers=_admin())
    assert res.status_code == 200
    body = res.json()
    assert body["range"] == "24h"
    assert DEMO_PROJECT_NAME in body["excludes"]
    assert "hits" in body["cache"]
    eng = _engine(body, model)
    assert eng["answers"] == 6  # done + failed; the queued one is still in progress
    assert eng["done"] == 4 and eng["failed"] == 2 and eng["in_progress"] == 1
    assert eng["success_rate_pct"] == 66.7
    assert eng["latency_ms"] == {"p50": 2000, "p95": 9000, "mean": 3750, "samples": 4}
    assert eng["fallback_answers"] == 1
    assert eng["fallback_share_pct"] == 25.0
    assert eng["rate_limit_failures"] == 1
    assert eng["rate_limited"] == 2
    assert eng["rate_limited_pct"] == 33.3
    assert eng["failover_recovery_pct"] == 50.0

    week = _engine(client.get("/api/admin/observability?range=7d", headers=_admin()).json(), model)
    assert week["done"] == 5
    assert week["latency_ms"]["p50"] == 2000  # 100, 1000, [2000], 3000, 9000

    body = client.get("/api/admin/observability?range=all", headers=_admin()).json()
    assert body["since"] is None
    assert any(d["done"] >= 1 for d in body["by_day"])


def test_observability_leaves_out_the_demo_project():
    model = f"TEST: demo-{uuid.uuid4().hex[:8]}"
    _seed(DEMO_PROJECT_NAME, model, [{"status": "done", "duration_ms": 1, "created_at": _now() - timedelta(hours=1)}])
    body = client.get("/api/admin/observability?range=all", headers=_admin()).json()
    assert _engine(body, model) is None
