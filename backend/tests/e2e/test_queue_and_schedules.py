"""
Per-answer tasks (inline and through QStash), the scheduler tick, and saved keys.
"""
import base64
import datetime as dt
import hashlib
import json
import time

import jwt
import pytest

from app import models
from app.core import queue
from app.services import runner, scheduler

CHEAP = "OR: meta/muse-ember-1.1:free"
GROQ = "GM: gemini-flash-lite-latest"
SIGNING_KEY = "sig_test_current_signing_key_0123456789abcdef"


def _save_keys(client, headers, **keys):
    for provider, key in keys.items():
        res = client.put(f"/api/auth/keys/{provider}", json={"key": key}, headers=headers)
        assert res.status_code == 200, res.text


def _project_with_prompts(client, user, project_factory, n=2):
    project = project_factory(user["headers"])
    client.post(
        f"/api/projects/{project['id']}/prompts/bulk",
        json={"texts": [f"best analytics tool, take {i}" for i in range(n)]},
        headers=user["headers"],
    )
    return project


def _sign(url: str, body: bytes, key: str = SIGNING_KEY) -> str:
    now = int(time.time())
    claims = {
        "iss": "Upstash",
        "sub": url,
        "iat": now,
        "nbf": now,
        "exp": now + 300,
        "body": base64.urlsafe_b64encode(hashlib.sha256(body).digest()).decode().rstrip("="),
    }
    return jwt.encode(claims, key, algorithm="HS256")


@pytest.fixture
def qstash(monkeypatch):
    """Turns on QStash mode and captures what would be published."""
    monkeypatch.setenv("QSTASH_TOKEN", "qstash-test-token")
    monkeypatch.setenv("QSTASH_CURRENT_SIGNING_KEY", SIGNING_KEY)
    monkeypatch.setenv("PUBLIC_API_URL", "https://pp.example.com")
    # Groq (ChatGPT) answers get a paced queue of their own; TestPacedProviders covers that.
    monkeypatch.setattr(queue, "PACED_PROVIDERS", {})
    sent = []
    monkeypatch.setattr(queue, "_publish_batch", lambda messages: sent.extend(messages))
    return sent


def _deliver(client, message):
    """Plays QStash: calls the task endpoint with a valid signature."""
    body = message["body"].encode()
    return client.post(
        "/api/internal/tasks/answer",
        content=body,
        headers={"Content-Type": "application/json", "Upstash-Signature": _sign(message["destination"], body)},
    )


# ── Answers as tasks ───────────────────────────────────────────────────────────

class TestAnswerTasks:
    def test_inline_cycle_runs_every_answer_and_closes_once(self, client, user_factory, project_factory, test_db, mock_external_ai):
        user = user_factory()
        project = _project_with_prompts(client, user, project_factory, 3)
        res = client.post(f"/api/projects/{project['id']}/runs/multi-model", json={"models": [CHEAP]}, headers=user["headers"])
        assert res.status_code == 200, res.text
        cycle = client.get(f"/api/cycles/{res.json()['id']}", headers=user["headers"]).json()
        assert cycle["status"] == "completed" and cycle["completed_runs"] == 3
        notes = test_db.query(models.Notification).filter_by(user_id=user["id"]).all()
        assert [n.title for n in notes] == ["Tracking cycle completed"]

    def test_a_task_delivered_twice_runs_once(self, client, user_factory, project_factory, test_db, qstash, mock_external_ai):
        user = user_factory()
        project = _project_with_prompts(client, user, project_factory, 1)
        cycle_id = client.post(f"/api/projects/{project['id']}/runs/multi-model", json={"models": [CHEAP]}, headers=user["headers"]).json()["id"]
        assert len(qstash) == 1
        assert _deliver(client, qstash[0]).json()["status"] == "done"
        assert _deliver(client, qstash[0]).json()["status"] == "skipped"
        test_db.expire_all()
        batch = test_db.query(models.TrackingBatch).filter_by(cycle_id=cycle_id).one()
        assert (batch.completed_runs, batch.failed_runs, batch.status) == (1, 0, "done")
        assert test_db.query(models.Notification).filter_by(user_id=user["id"]).count() == 1

    def test_qstash_cycle_completes_as_tasks_arrive(self, client, user_factory, project_factory, test_db, qstash, mock_external_ai):
        user = user_factory()
        project = _project_with_prompts(client, user, project_factory, 2)
        cycle_id = client.post(
            f"/api/projects/{project['id']}/runs/multi-model", json={"models": [CHEAP, GROQ]}, headers=user["headers"]
        ).json()["id"]
        # Nothing ran in the request: all four answers are queued.
        assert len(qstash) == 4
        assert client.get(f"/api/cycles/{cycle_id}", headers=user["headers"]).json()["status"] == "queued"
        assert qstash[0]["headers"]["Upstash-Flow-Control-Key"] == f"cycle-{cycle_id}"
        assert qstash[0]["destination"] == "https://pp.example.com/api/internal/tasks/answer"

        for message in qstash[:3]:
            assert _deliver(client, message).status_code == 200
        assert client.get(f"/api/cycles/{cycle_id}", headers=user["headers"]).json()["status"] == "running"
        _deliver(client, qstash[3])
        cycle = client.get(f"/api/cycles/{cycle_id}", headers=user["headers"]).json()
        assert cycle["status"] == "completed" and cycle["completed_runs"] == 4

    def test_task_endpoint_rejects_unsigned_and_tampered_calls(self, client, user_factory, project_factory, qstash, mock_external_ai):
        user = user_factory()
        project = _project_with_prompts(client, user, project_factory, 1)
        client.post(f"/api/projects/{project['id']}/runs/multi-model", json={"models": [CHEAP]}, headers=user["headers"])
        message = qstash[0]
        body = message["body"].encode()
        assert client.post("/api/internal/tasks/answer", content=body).status_code == 401
        other = json.dumps({"execution_id": 999, "credentials": None}).encode()
        forged = client.post("/api/internal/tasks/answer", content=other, headers={"Upstash-Signature": _sign(message["destination"], body)})
        assert forged.status_code == 401  # signature is for a different body
        wrong_key = client.post("/api/internal/tasks/answer", content=body, headers={"Upstash-Signature": _sign(message["destination"], body, "a-different-signing-key-0123456789abcdef")})
        assert wrong_key.status_code == 401
        # The cron secret is not accepted on the task endpoint.
        assert client.post("/api/internal/tasks/answer", content=body, headers={"Authorization": "Bearer x" * 3}).status_code == 401

    def test_keys_in_task_messages_are_encrypted(self, client, user_factory, project_factory, qstash, mock_external_ai):
        user = user_factory()
        _save_keys(client, user["headers"], openrouter="sk-or-very-secret-1", tavily="tvly-very-secret-1")
        project = _project_with_prompts(client, user, project_factory, 1)
        client.post(f"/api/projects/{project['id']}/runs/multi-model", json={"models": [CHEAP]}, headers=user["headers"])
        body = qstash[0]["body"]
        assert "very-secret" not in body
        creds = queue.open_credentials(json.loads(body)["credentials"])
        assert creds["openrouter"] == "sk-or-very-secret-1" and creds.trial is False

    def test_keys_without_encryption_secret_run_inline(self, client, user_factory, project_factory, qstash, monkeypatch, mock_external_ai):
        user = user_factory()
        project = _project_with_prompts(client, user, project_factory, 1)
        monkeypatch.delenv("ENCRYPTION_SECRET")
        headers = {**user["headers"], "X-OpenRouter-Key": "sk-or-header", "X-Tavily-Key": "tvly-header"}
        res = client.post(f"/api/projects/{project['id']}/runs/multi-model", json={"models": [CHEAP]}, headers=headers)
        assert qstash == []  # never put plaintext keys on the queue
        assert client.get(f"/api/cycles/{res.json()['id']}", headers=user["headers"]).json()["status"] == "completed"

    def test_queue_outage_falls_back_to_inline(self, client, user_factory, project_factory, qstash, monkeypatch, mock_external_ai):
        def down(messages):
            raise RuntimeError("qstash unavailable")

        monkeypatch.setattr(queue, "_publish_batch", down)
        user = user_factory()
        project = _project_with_prompts(client, user, project_factory, 2)
        res = client.post(f"/api/projects/{project['id']}/runs/multi-model", json={"models": [CHEAP]}, headers=user["headers"])
        assert client.get(f"/api/cycles/{res.json()['id']}", headers=user["headers"]).json()["status"] == "completed"

    def test_abandoned_running_answer_can_be_retried(self, client, user_factory, project_factory, test_db, qstash, mock_external_ai):
        user = user_factory()
        project = _project_with_prompts(client, user, project_factory, 1)
        client.post(f"/api/projects/{project['id']}/runs/multi-model", json={"models": [CHEAP]}, headers=user["headers"])
        execution_id = json.loads(qstash[0]["body"])["execution_id"]
        # A worker claimed it, then the host killed it 15 minutes ago.
        test_db.query(models.PromptExecution).filter_by(id=execution_id).update(
            {"status": "running", "started_at": runner._utcnow() - dt.timedelta(minutes=15)}
        )
        test_db.commit()
        assert _deliver(client, qstash[0]).json()["status"] == "done"


# ── Saved keys ─────────────────────────────────────────────────────────────────

class TestSavedKeys:
    def test_save_list_and_remove(self, client, user_factory, test_db):
        user = user_factory()
        _save_keys(client, user["headers"], groq="gsk_abcdefgh1234")
        listed = client.get("/api/auth/keys", headers=user["headers"]).json()
        assert listed["storage_enabled"] is True
        assert listed["keys"][0]["provider"] == "groq" and listed["keys"][0]["last4"] == "1234"
        assert "gsk_abcdefgh1234" not in json.dumps(listed)
        stored = test_db.query(models.UserApiKey).one()
        assert "gsk_abcdefgh1234" not in stored.ciphertext
        assert client.delete("/api/auth/keys/groq", headers=user["headers"]).status_code == 204
        assert client.get("/api/auth/keys", headers=user["headers"]).json()["keys"] == []

    def test_unknown_provider_and_bad_key(self, client, user_factory):
        user = user_factory()
        assert client.put("/api/auth/keys/anthropic", json={"key": "x"}, headers=user["headers"]).status_code == 404
        assert client.put("/api/auth/keys/groq", json={"key": "has space"}, headers=user["headers"]).status_code == 422

    def test_storage_off_without_encryption_secret(self, client, user_factory, monkeypatch):
        user = user_factory()
        monkeypatch.delenv("ENCRYPTION_SECRET")
        assert client.put("/api/auth/keys/groq", json={"key": "gsk_x"}, headers=user["headers"]).status_code == 503
        assert client.get("/api/auth/keys", headers=user["headers"]).json()["storage_enabled"] is False

    def test_saved_keys_pay_for_runs_on_their_engines(self, client, user_factory, project_factory, mock_external_ai):
        user = user_factory()
        _save_keys(client, user["headers"], openrouter="sk-or-1234", tavily="tvly-1234")
        project = _project_with_prompts(client, user, project_factory, 7)  # more than the trial's 5
        res = client.post(f"/api/projects/{project['id']}/runs/multi-model", json={"models": [CHEAP], "rounds": 2}, headers=user["headers"])
        assert res.status_code == 200, res.text
        assert client.get("/api/auth/trial", headers=user["headers"]).json()["runs_used"] == 0

    def test_keys_belong_to_their_owner(self, client, user_factory):
        alice, bob = user_factory(), user_factory()
        _save_keys(client, alice["headers"], groq="gsk_alice_1234")
        assert client.get("/api/auth/keys", headers=bob["headers"]).json()["keys"] == []


# ── Scheduling ─────────────────────────────────────────────────────────────────

def _utc(*args):
    return dt.datetime(*args)


class TestDueSlots:
    daily = {"enabled": True, "frequency": "daily", "time": "09:00", "timezone": "UTC"}

    def test_daily(self):
        now = _utc(2026, 12, 8, 9, 5)
        assert scheduler.due_slot(self.daily, None, now) == _utc(2026, 12, 8, 9, 0)
        assert scheduler.due_slot(self.daily, _utc(2026, 12, 8, 9, 1), now) is None  # already ran
        assert scheduler.due_slot(self.daily, _utc(2026, 12, 7, 9, 1), now) == _utc(2026, 12, 8, 9, 0)
        # Before 09:00 the due slot is yesterday's, which already ran.
        assert scheduler.due_slot(self.daily, _utc(2026, 12, 7, 9, 1), _utc(2026, 12, 8, 8, 0)) is None

    def test_time_zone(self):
        kolkata = {**self.daily, "timezone": "Asia/Kolkata"}  # 09:00 IST = 03:30 UTC
        assert scheduler.due_slot(kolkata, _utc(2026, 12, 7, 4, 0), _utc(2026, 12, 8, 3, 35)) == _utc(2026, 12, 8, 3, 30)
        assert scheduler.due_slot(kolkata, _utc(2026, 12, 7, 4, 0), _utc(2026, 12, 8, 3, 25)) is None

    def test_weekly_runs_once_a_week(self):
        weekly = {**self.daily, "frequency": "weekly"}
        last = _utc(2026, 12, 1, 9, 2)
        assert scheduler.due_slot(weekly, last, _utc(2026, 12, 5, 9, 30)) is None
        assert scheduler.due_slot(weekly, last, _utc(2026, 12, 8, 9, 30)) == _utc(2026, 12, 8, 9, 0)

    def test_manual_never_due(self):
        assert scheduler.due_slot({"frequency": "manual", "enabled": False}, None, _utc(2026, 12, 8)) is None


# A direct Groq engine: an OpenRouter key alone does not cover it.
GROQ_DIRECT = "GROQ: openai/gpt-oss-120b"


def _schedule(client, user, project, models_=(CHEAP, GROQ_DIRECT)):
    return client.put(
        f"/api/projects/{project['id']}/settings",
        json={"models": list(models_), "schedule": {"frequency": "daily", "time": "09:00", "timezone": "UTC"}},
        headers=user["headers"],
    )


def _make_due(db, project_id):
    db.query(models.ProjectSettings).filter_by(project_id=project_id).update(
        {"last_scheduled_run_at": scheduler._utcnow() - dt.timedelta(days=2)}
    )
    db.commit()


def _tick(client, secret="cron-secret-for-tests-123"):
    return client.post("/api/internal/cron/tick", headers={"Authorization": f"Bearer {secret}"})


@pytest.fixture
def cron_secret(monkeypatch):
    monkeypatch.setenv("CRON_SECRET", "cron-secret-for-tests-123")


class TestScheduledRuns:
    def test_schedule_needs_saved_keys(self, client, user_factory, project_factory):
        user = user_factory()
        project = _project_with_prompts(client, user, project_factory)
        res = _schedule(client, user, project)
        assert res.status_code == 422 and "Tavily" in res.json()["detail"]

    def test_saving_a_schedule_does_not_fire_at_once(self, client, user_factory, project_factory, test_db, cron_secret, mock_external_ai):
        user = user_factory()
        _save_keys(client, user["headers"], openrouter="sk-or-1234", tavily="tvly-1234")
        project = _project_with_prompts(client, user, project_factory)
        assert _schedule(client, user, project).status_code == 200
        assert _tick(client).json()["started_cycles"] == []

    def test_due_schedule_runs_on_the_owners_engines_once(self, client, user_factory, project_factory, test_db, cron_secret, mock_external_ai):
        user = user_factory()
        _save_keys(client, user["headers"], openrouter="sk-or-1234", tavily="tvly-1234")
        project = _project_with_prompts(client, user, project_factory, 2)
        _schedule(client, user, project)
        _make_due(test_db, project["id"])

        started = _tick(client).json()["started_cycles"]
        assert len(started) == 1
        cycle = test_db.get(models.TrackingCycle, started[0])
        test_db.refresh(cycle)
        assert cycle.engines == [CHEAP]  # no Groq key saved, so Groq is left out
        assert cycle.status == "completed" and cycle.trial_user_id is None
        assert _tick(client).json()["started_cycles"] == []  # not twice for one slot
        assert client.get("/api/auth/trial", headers=user["headers"]).json()["runs_used"] == 0

    def test_owner_is_told_once_when_keys_disappear(self, client, user_factory, project_factory, test_db, cron_secret):
        user = user_factory()
        _save_keys(client, user["headers"], openrouter="sk-or-1234", tavily="tvly-1234")
        project = _project_with_prompts(client, user, project_factory)
        _schedule(client, user, project)
        client.delete("/api/auth/keys/tavily", headers=user["headers"])
        for _ in range(2):
            _make_due(test_db, project["id"])
            assert _tick(client).json()["skipped_projects"] == [project["id"]]
        notes = test_db.query(models.Notification).filter_by(user_id=user["id"], title="Scheduled run skipped").count()
        assert notes == 1
        status = client.get(f"/api/projects/{project['id']}/settings", headers=user["headers"]).json()["schedule_status"]
        assert "Tavily" in status

    def test_settings_still_save_after_keys_are_removed(self, client, user_factory, project_factory):
        user = user_factory()
        _save_keys(client, user["headers"], openrouter="sk-or-1234", tavily="tvly-1234")
        project = _project_with_prompts(client, user, project_factory)
        assert _schedule(client, user, project).status_code == 200
        client.delete("/api/auth/keys/tavily", headers=user["headers"])
        # Same schedule, new brand context: allowed. The tick skips and tells the owner instead.
        res = client.put(
            f"/api/projects/{project['id']}/settings",
            json={"models": [CHEAP, GROQ], "brand_context": {"industry": "Audio"},
                  "schedule": {"frequency": "daily", "time": "09:00", "timezone": "UTC"}},
            headers=user["headers"],
        )
        assert res.status_code == 200
        # Changing the schedule without keys is refused.
        changed = client.put(
            f"/api/projects/{project['id']}/settings",
            json={"models": [CHEAP], "schedule": {"frequency": "weekly", "time": "09:00", "timezone": "UTC"}},
            headers=user["headers"],
        )
        assert changed.status_code == 422

    def test_tick_needs_auth(self, client, cron_secret, monkeypatch):
        assert client.post("/api/internal/cron/tick").status_code == 401
        assert _tick(client, "wrong-secret-wrong-secret").status_code == 401
        monkeypatch.setenv("CRON_SECRET", "short")
        assert _tick(client, "short").status_code == 401  # too short to trust

    def test_tick_accepts_qstash_signature(self, client, qstash):
        url = "https://pp.example.com/api/internal/cron/tick"
        res = client.post("/api/internal/cron/tick", content=b"", headers={"Upstash-Signature": _sign(url, b"")})
        assert res.status_code == 200

    def test_tick_closes_stuck_runs_everywhere_and_is_recorded(self, client, user_factory, project_factory, test_db, cron_secret):
        user = user_factory()
        project = _project_with_prompts(client, user, project_factory, 1)
        test_db.add(models.TrackingCycle(project_id=project["id"], status="running", total_runs=1,
                                         created_at=scheduler._utcnow() - dt.timedelta(hours=2)))
        test_db.commit()
        assert _tick(client).json()["stuck_closed"] == 1
        assert client.get("/api/config").json()["schedules_running"] is True


# ── Admin ──────────────────────────────────────────────────────────────────────

def _admin_login(client):
    from app.auth import ADMIN_PASSWORD, ADMIN_USERNAME

    res = client.post("/api/auth/login", json={"username": ADMIN_USERNAME, "password": ADMIN_PASSWORD})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}, res.json()["user"]


class TestAdmin:
    def test_admin_gets_an_account_row_and_full_access(self, client, user_factory, project_factory, test_db, mock_external_ai):
        headers, profile = _admin_login(client)
        assert profile["is_admin"] is True and profile["id"]
        me = client.get("/api/auth/me", headers=headers).json()
        assert me["is_admin"] is True and me["trial"]["is_unlimited"] is True
        # Sees and runs other people's projects, on the server keys, with no trial limits.
        user = user_factory()
        project = _project_with_prompts(client, user, project_factory, 7)
        assert client.get(f"/api/projects/{project['id']}", headers=headers).status_code == 200
        res = client.post(f"/api/projects/{project['id']}/runs/multi-model", json={"models": [CHEAP, GROQ, "OR: openai/gpt-5"]}, headers=headers)
        assert res.status_code == 200, res.text
        # Has notifications and can save keys like any account.
        _save_keys(client, headers, groq="gsk_admin_1234")
        assert _admin_login(client)[1]["id"] == profile["id"]  # same row next time

    def test_usage_is_admin_only(self, client, user_factory):
        headers, _ = _admin_login(client)
        user = user_factory()
        usage = client.get("/api/admin/usage", headers=headers)
        assert usage.status_code == 200
        body = usage.json()
        assert body["users"]["total"] >= 2 and "keys" in body["system"]
        assert client.get("/api/admin/usage", headers=user["headers"]).status_code == 403

    def test_admin_row_cannot_sign_in_with_a_stored_password(self, client, test_db):
        from app.auth import ADMIN_USERNAME

        _admin_login(client)
        assert client.post("/api/auth/login", json={"username": ADMIN_USERNAME, "password": "anything-else"}).status_code == 401

    def test_existing_regular_account_named_admin_is_not_promoted(self, client, test_db):
        from app.auth import ADMIN_USERNAME, get_password_hash

        test_db.add(models.User(username=ADMIN_USERNAME, email="squatter@example.com", password_hash=get_password_hash("squatter-pass-1"), role="user"))
        test_db.commit()
        headers, profile = _admin_login(client)
        assert profile["is_admin"] is True
        test_db.expire_all()
        assert test_db.query(models.User).filter_by(username=ADMIN_USERNAME).one().role == "user"
        squatter = client.post("/api/auth/login", json={"username": ADMIN_USERNAME, "password": "squatter-pass-1"}).json()
        me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {squatter['access_token']}"}).json()
        assert me["is_admin"] is False
