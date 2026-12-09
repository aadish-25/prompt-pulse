"""
Runs the server stopped mid-way are closed out instead of staying "running"
forever, and in-app notifications follow the user's settings.
"""
import datetime as dt

from app import models
from app.services import run_lifecycle

CHEAP = "OR: nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free"


def _ago(minutes):
    return run_lifecycle._utcnow() - dt.timedelta(minutes=minutes)


def _stuck_cycle(db, project_id, user_id=None, *, started_minutes_ago=60, answers=1, answer_minutes_ago=50, trial_user=False):
    """A cycle the background task abandoned: 4 planned answers, `answers` done, the rest never ran."""
    prompt = models.Prompt(project_id=project_id, text="which tool is best")
    db.add(prompt)
    db.flush()
    cycle = models.TrackingCycle(
        project_id=project_id, status="running", total_runs=4, engines=[CHEAP],
        created_at=_ago(started_minutes_ago), trial_user_id=user_id if trial_user else None,
    )
    db.add(cycle)
    db.flush()
    batch = models.TrackingBatch(project_id=project_id, cycle_id=cycle.id, model=CHEAP, rounds=1,
                                 status="running", total_runs=4, completed_runs=answers)
    db.add(batch)
    db.flush()
    for _ in range(answers):
        db.add(models.PromptExecution(prompt_id=prompt.id, batch_id=batch.id, status="done", model=CHEAP,
                                      created_at=_ago(answer_minutes_ago)))
    db.add(models.PromptExecution(prompt_id=prompt.id, batch_id=batch.id, status="running", model=CHEAP,
                                  created_at=_ago(answer_minutes_ago)))
    db.commit()
    return cycle, batch


class TestStuckRuns:
    def test_abandoned_cycle_is_closed_when_polled(self, client, user_factory, project_factory, test_db):
        user = user_factory()
        project = project_factory(user["headers"])
        cycle, batch = _stuck_cycle(test_db, project["id"], answers=1)

        res = client.get(f"/api/cycles/{cycle.id}", headers=user["headers"]).json()
        assert res["status"] == "completed"
        assert res["completed_runs"] == 1 and res["failed_runs"] == 3
        test_db.expire_all()
        leftover = test_db.query(models.PromptExecution).filter_by(batch_id=batch.id, status="running").count()
        assert leftover == 0
        failed = test_db.query(models.PromptExecution).filter_by(batch_id=batch.id, status="failed").one()
        assert "stopped before it finished" in failed.error.lower()

    def test_stuck_cycle_no_longer_blocks_a_new_one(self, client, user_factory, project_factory, test_db, mock_external_ai):
        user = user_factory()
        project = project_factory(user["headers"])
        client.post(f"/api/projects/{project['id']}/prompts", json={"text": "best crm"}, headers=user["headers"])
        _stuck_cycle(test_db, project["id"])
        res = client.post(f"/api/projects/{project['id']}/runs/multi-model", json={"models": [CHEAP]}, headers=user["headers"])
        assert res.status_code == 200, res.text

    def test_cycle_still_making_progress_is_left_alone(self, client, user_factory, project_factory, test_db):
        user = user_factory()
        project = project_factory(user["headers"])
        # Started an hour ago but its last answer began 2 minutes ago: slow, not stuck.
        cycle, _ = _stuck_cycle(test_db, project["id"], started_minutes_ago=60, answer_minutes_ago=2)
        assert client.get(f"/api/cycles/{cycle.id}", headers=user["headers"]).json()["status"] == "running"
        res = client.post(f"/api/projects/{project['id']}/runs/multi-model", json={"models": [CHEAP]}, headers=user["headers"])
        assert res.status_code == 409

    def test_free_run_that_produced_nothing_is_refunded(self, client, user_factory, project_factory, test_db):
        user = user_factory()
        project = project_factory(user["headers"])
        test_db.query(models.User).filter_by(id=user["id"]).update({"trial_runs_used": 1})
        test_db.commit()
        cycle, _ = _stuck_cycle(test_db, project["id"], user["id"], answers=0, trial_user=True)

        assert client.get(f"/api/cycles/{cycle.id}", headers=user["headers"]).json()["status"] == "failed"
        assert client.get("/api/auth/trial", headers=user["headers"]).json()["runs_used"] == 0

    def test_owner_is_told_the_cycle_stopped(self, client, user_factory, project_factory, test_db):
        user = user_factory()
        project = project_factory(user["headers"])
        cycle, _ = _stuck_cycle(test_db, project["id"])
        client.get(f"/api/cycles/{cycle.id}", headers=user["headers"])
        titles = [n.title for n in test_db.query(models.Notification).filter_by(user_id=user["id"])]
        assert "Tracking cycle stopped" in titles

    def test_threshold_is_configurable(self, monkeypatch):
        monkeypatch.setenv("STUCK_AFTER_MINUTES", "90")
        assert run_lifecycle._stuck_after() == dt.timedelta(minutes=90)
        monkeypatch.setenv("STUCK_AFTER_MINUTES", "nonsense")
        assert run_lifecycle._stuck_after() == dt.timedelta(minutes=20)


class TestNotificationSettings:
    def _prefs(self, client, headers, **changes):
        current = client.get("/api/notification-preferences", headers=headers).json()
        res = client.put("/api/notification-preferences", json={**current, **changes}, headers=headers)
        assert res.status_code == 200, res.text

    def _run_cycle(self, client, user, project):
        client.post(f"/api/projects/{project['id']}/prompts", json={"text": "best crm"}, headers=user["headers"])
        res = client.post(f"/api/projects/{project['id']}/runs/multi-model", json={"models": [CHEAP]}, headers=user["headers"])
        assert res.status_code == 200, res.text

    def _titles(self, db, user):
        db.expire_all()
        return [n.title for n in db.query(models.Notification).filter_by(user_id=user["id"])]

    def test_completed_cycle_notifies_by_default(self, client, user_factory, project_factory, test_db, mock_external_ai):
        user = user_factory()
        self._run_cycle(client, user, project_factory(user["headers"]))
        assert self._titles(test_db, user) == ["Tracking cycle completed"]

    def test_turning_off_cycle_finished_is_respected(self, client, user_factory, project_factory, test_db, mock_external_ai):
        user = user_factory()
        self._prefs(client, user["headers"], batch_complete=False)
        self._run_cycle(client, user, project_factory(user["headers"]))
        assert self._titles(test_db, user) == []

    def test_turning_off_in_app_alerts_silences_everything(self, client, user_factory, project_factory, test_db, mock_external_ai):
        user = user_factory()
        self._prefs(client, user["headers"], web_enabled=False)
        self._run_cycle(client, user, project_factory(user["headers"]))
        assert self._titles(test_db, user) == []

    def test_failures_follow_the_failed_toggle(self, test_db, user_factory):
        user = user_factory()
        test_db.add(models.NotificationPreference(user_id=user["id"], batch_complete=False, batch_failed=True))
        test_db.commit()
        assert run_lifecycle.notify(test_db, user["id"], failed=True, title="t", message="m") is True
        assert run_lifecycle.notify(test_db, user["id"], failed=False, title="t", message="m") is False

    def test_no_user_means_no_notification(self, test_db):
        # user_id=None would be shown to every account by the notifications API.
        assert run_lifecycle.notify(test_db, None, failed=False, title="t", message="m") is False
