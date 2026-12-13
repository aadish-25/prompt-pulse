"""
The owner's status email (STATUS_EMAIL_TO) and the automatic retry of failed
scheduled answers, both run from the scheduler tick.
"""
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import BackgroundTasks

from app import models
from app.core import email
from app.services import status_report

ENGINE = "OR: meta/muse-ember-1.1:free"
IST = ZoneInfo("Asia/Calcutta")


def _noon_ist() -> datetime:
    today = datetime.now(timezone.utc).astimezone(IST).date()
    return datetime.combine(today, time(12, 0), tzinfo=IST).astimezone(timezone.utc).replace(tzinfo=None)


def _brand(client, user, project_factory, test_db, name, at):
    project = project_factory(user["headers"], brand_name=name)
    client.post(f"/api/projects/{project['id']}/prompts/bulk",
                json={"texts": [f"{name} question {i}" for i in range(2)]}, headers=user["headers"])
    settings = test_db.get(models.ProjectSettings, project["id"])
    if settings is None:
        settings = models.ProjectSettings(project_id=project["id"])
        test_db.add(settings)
    settings.models = [ENGINE]
    settings.schedule = {"frequency": "daily", "enabled": True, "time": at, "timezone": "Asia/Calcutta"}
    test_db.commit()
    return project


def _cycle(test_db, project_id, created_at, results, options=None, status="completed"):
    """A finished cycle on ENGINE: one answer per (prompt_id, status) in results."""
    ok = sum(1 for _, s in results if s == "done")
    cycle = models.TrackingCycle(project_id=project_id, status=status, total_runs=len(results), completed_runs=ok,
                                 failed_runs=len(results) - ok, engines=[ENGINE],
                                 options=options if options is not None else {"scheduled": True}, created_at=created_at)
    test_db.add(cycle)
    test_db.flush()
    batch = models.TrackingBatch(project_id=project_id, cycle_id=cycle.id, model=ENGINE, rounds=1,
                                 total_runs=len(results), status=status)
    test_db.add(batch)
    test_db.flush()
    for prompt_id, s in results:
        test_db.add(models.PromptExecution(prompt_id=prompt_id, model=ENGINE, status=s, batch_id=batch.id,
                                           created_at=created_at))
    test_db.commit()
    return cycle


def _prompt_ids(test_db, project_id):
    return [p.id for p in test_db.query(models.Prompt).filter_by(project_id=project_id).order_by(models.Prompt.id)]


def _setup(client, user_factory, project_factory, test_db, ran_minutes_ago=60):
    user = user_factory()
    done = _brand(client, user, project_factory, test_db, "Duroflex", "10:00")
    _brand(client, user, project_factory, test_db, "Ather", "18:00")
    now = _noon_ist()
    p1, p2 = _prompt_ids(test_db, done["id"])
    _cycle(test_db, done["id"], now - timedelta(minutes=ran_minutes_ago), [(p1, "done"), (p2, "failed")])
    return user, done, now


def _as_admin(test_db, project_id):
    from app.auth import ADMIN_USERNAME
    admin = test_db.query(models.User).filter_by(username=ADMIN_USERNAME).first()
    if admin is None:
        admin = models.User(username=ADMIN_USERNAME, email="admin@admin.invalid", role="admin", password_hash="x")
        test_db.add(admin)
        test_db.flush()
    test_db.get(models.Project, project_id).owner_id = admin.id
    test_db.commit()


class TestStatusEmail:
    def test_reports_done_waiting_and_failures_to_one_address(self, client, user_factory, project_factory, test_db, monkeypatch):
        _, _, now = _setup(client, user_factory, project_factory, test_db)
        sent = []
        monkeypatch.setattr(email, "send", lambda *a, **k: sent.append((a, k)) or True)
        monkeypatch.setenv("STATUS_EMAIL_TO", "me@example.com")
        monkeypatch.setenv("RESEND_API_KEY", "re_test")

        assert status_report.maybe_send(test_db, now) is True
        (to, subject, text, _html), kwargs = sent[0]
        assert to == "me@example.com" and kwargs["sender"] == status_report.DEFAULT_SENDER
        assert "1 of 2 brands done, 1 waiting" in subject
        assert "Answers: 1 ok, 1 failed" in text and "not retried yet" in text
        assert "Duroflex: ran at 11:00 AM, 1 ok, 1 failed" in text
        assert "Ather: waiting, runs at 6:00 PM" in text
        # Nothing changed: no second email.
        assert status_report.maybe_send(test_db, now + timedelta(hours=2)) is False

    def test_waits_an_hour_between_emails_unless_the_day_is_finished(self, client, user_factory, project_factory, test_db, monkeypatch):
        _, done, now = _setup(client, user_factory, project_factory, test_db)
        monkeypatch.setattr(email, "send", lambda *a, **k: True)
        monkeypatch.setenv("STATUS_EMAIL_TO", "me@example.com")
        monkeypatch.setenv("RESEND_API_KEY", "re_test")
        assert status_report.maybe_send(test_db, now) is True
        p1, p2 = _prompt_ids(test_db, done["id"])
        _cycle(test_db, done["id"], now + timedelta(minutes=5), [(p2, "done")], options={"retry": "manual"})
        assert status_report.maybe_send(test_db, now + timedelta(minutes=20)) is False
        assert status_report.maybe_send(test_db, now + timedelta(minutes=61)) is True

    def test_off_without_recipient(self, client, user_factory, project_factory, test_db, monkeypatch):
        _, _, now = _setup(client, user_factory, project_factory, test_db)
        monkeypatch.setattr(email, "send", lambda *a, **k: True)
        monkeypatch.setenv("RESEND_API_KEY", "re_test")
        monkeypatch.delenv("STATUS_EMAIL_TO", raising=False)
        assert status_report.maybe_send(test_db, now) is False

    def test_retries_are_reported_and_fixed_answers_drop_out(self, client, user_factory, project_factory, test_db):
        _, done, now = _setup(client, user_factory, project_factory, test_db)
        p1, p2 = _prompt_ids(test_db, done["id"])
        _cycle(test_db, done["id"], now - timedelta(minutes=20), [(p2, "done")], options={"scheduled": True, "auto_retry": 1})
        statuses = status_report.todays_status(test_db, now)
        duroflex = next(s for s in statuses if s.brand == "Duroflex")
        assert duroflex.still_failing == 0 and len(duroflex.retries) == 1
        _, text, _ = status_report.compose(statuses, now)
        assert "auto retry at 11:40 AM: 1 fixed, 0 failed again; all fixed now" in text


class TestGmail:
    def test_sends_from_your_gmail_to_itself(self, client, user_factory, project_factory, test_db, monkeypatch):
        _, _, now = _setup(client, user_factory, project_factory, test_db)
        monkeypatch.delenv("STATUS_EMAIL_TO", raising=False)
        monkeypatch.setenv("GMAIL_ADDRESS", "me@gmail.com")
        monkeypatch.setenv("GMAIL_APP_PASSWORD", "abcd efgh ijkl mnop")
        sent = []

        class FakeSMTP:
            def __init__(self, host, port, timeout):
                assert (host, port) == ("smtp.gmail.com", 465)
            def __enter__(self):
                return self
            def __exit__(self, *exc):
                return False
            def login(self, user, password):
                sent.append(("login", user, password))
            def send_message(self, message):
                sent.append(("mail", message["From"], message["To"], message["Subject"]))

        monkeypatch.setattr(status_report.smtplib, "SMTP_SSL", FakeSMTP)
        monkeypatch.setattr(email, "send", lambda *a, **k: (_ for _ in ()).throw(AssertionError("Resend used")))
        assert status_report.maybe_send(test_db, now) is True
        assert sent[0] == ("login", "me@gmail.com", "abcdefghijklmnop")
        assert sent[1][1:3] == ("Prompt Pulse <me@gmail.com>", "me@gmail.com")


class TestAutoRetry:
    def test_retries_failed_answers_after_the_wait(self, client, user_factory, project_factory, test_db):
        _, done, now = _setup(client, user_factory, project_factory, test_db)
        _as_admin(test_db, done["id"])
        started = status_report.auto_retry_failed(test_db, BackgroundTasks(), now)
        assert len(started) == 1
        cycle = test_db.get(models.TrackingCycle, started[0])
        assert cycle.options == {"scheduled": True, "auto_retry": 1} and cycle.total_runs == 1
        # Never while that retry is still going, and never before the wait has passed again.
        assert status_report.auto_retry_failed(test_db, BackgroundTasks(), now) == []

    def test_not_before_the_wait(self, client, user_factory, project_factory, test_db):
        _, done, now = _setup(client, user_factory, project_factory, test_db, ran_minutes_ago=10)
        _as_admin(test_db, done["id"])
        assert status_report.auto_retry_failed(test_db, BackgroundTasks(), now) == []

    def test_stops_after_the_daily_limit(self, client, user_factory, project_factory, test_db, monkeypatch):
        _, done, now = _setup(client, user_factory, project_factory, test_db)
        _as_admin(test_db, done["id"])
        p1, p2 = _prompt_ids(test_db, done["id"])
        for n in (1, 2):
            _cycle(test_db, done["id"], now - timedelta(minutes=50 - n * 10), [(p2, "failed")],
                   options={"scheduled": True, "auto_retry": n})
        assert status_report.auto_retry_failed(test_db, BackgroundTasks(), now) == []
        monkeypatch.setenv("AUTO_RETRY_MAX_ATTEMPTS", "3")
        assert len(status_report.auto_retry_failed(test_db, BackgroundTasks(), now)) == 1

    def test_can_be_turned_off(self, client, user_factory, project_factory, test_db, monkeypatch):
        _, done, now = _setup(client, user_factory, project_factory, test_db)
        _as_admin(test_db, done["id"])
        monkeypatch.setenv("AUTO_RETRY_MAX_ATTEMPTS", "0")
        assert status_report.auto_retry_failed(test_db, BackgroundTasks(), now) == []

    def test_manual_retry_button_is_marked(self, client, user_factory, project_factory, test_db, mock_external_ai):
        user, done, _ = _setup(client, user_factory, project_factory, test_db)
        headers = {**user["headers"], "X-OpenRouter-Key": "sk-or-v1-user-key"}
        res = client.post(f"/api/projects/{done['id']}/runs/retry-failed", json={}, headers=headers)
        assert res.status_code == 200, res.text
        assert test_db.get(models.TrackingCycle, res.json()["cycle_id"]).options == {"retry": "manual"}
