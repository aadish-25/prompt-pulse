"""
Password reset by email, email alerts, and sessions ending when a password changes.
"""
import datetime as dt
import re

import pytest

from app import models
from app.core import email
from app.services import run_lifecycle


@pytest.fixture
def outbox(monkeypatch):
    monkeypatch.setenv("RESEND_API_KEY", "re_test")
    monkeypatch.setenv("EMAIL_FROM", "PromptPulse <test@example.com>")
    monkeypatch.setenv("APP_BASE_URL", "https://pp.example.com")
    sent = []

    def fake_send(to, subject, text, html_body=None):
        sent.append({"to": to, "subject": subject, "text": text, "html": html_body})
        return True

    monkeypatch.setattr(email, "send", fake_send)
    return sent


def _token_from(mail) -> str:
    return re.search(r"token=([\w\-]+)", mail["text"]).group(1)


def _email_of(client, headers):
    return client.get("/api/auth/me", headers=headers).json()["email"]


class TestPasswordReset:
    def test_off_without_an_email_provider(self, client):
        assert client.post("/api/auth/password-reset", json={"email": "a@example.com"}).status_code == 501
        assert client.get("/api/config").json()["password_reset_enabled"] is False

    def test_same_reply_for_known_and_unknown_addresses(self, client, user_factory, outbox):
        user = user_factory()
        known = client.post("/api/auth/password-reset", json={"email": _email_of(client, user["headers"])})
        unknown = client.post("/api/auth/password-reset", json={"email": "nobody@example.com"})
        assert known.status_code == unknown.status_code == 200
        assert known.json() == unknown.json()
        assert len(outbox) == 1
        assert outbox[0]["text"].count("https://pp.example.com/reset-password?token=") == 1

    def test_reset_sets_the_password_and_ends_other_sessions(self, client, user_factory, outbox):
        user = user_factory()
        old_headers = user["headers"]
        client.post("/api/auth/password-reset", json={"email": _email_of(client, old_headers)})
        token = _token_from(outbox[0])

        res = client.post("/api/auth/password-reset/confirm", json={"token": token, "new_password": "brand-new-pass-1"})
        assert res.status_code == 200
        assert client.get("/api/auth/me", headers=old_headers).status_code == 401  # old session ended
        new_headers = {"Authorization": f"Bearer {res.json()['access_token']}"}
        assert client.get("/api/auth/me", headers=new_headers).status_code == 200
        login = client.post("/api/auth/login", json={"username": user["username"], "password": "brand-new-pass-1"})
        assert login.status_code == 200
        # Single use.
        again = client.post("/api/auth/password-reset/confirm", json={"token": token, "new_password": "another-pass-2"})
        assert again.status_code == 400

    def test_only_the_newest_link_works_and_links_expire(self, client, user_factory, outbox, test_db):
        user = user_factory()
        address = _email_of(client, user["headers"])
        client.post("/api/auth/password-reset", json={"email": address})
        client.post("/api/auth/password-reset", json={"email": address})
        first, second = _token_from(outbox[0]), _token_from(outbox[1])
        assert client.post("/api/auth/password-reset/confirm", json={"token": first, "new_password": "brand-new-pass-1"}).status_code == 400
        test_db.query(models.PasswordResetToken).update({"expires_at": dt.datetime(2000, 1, 1)})
        test_db.commit()
        assert client.post("/api/auth/password-reset/confirm", json={"token": second, "new_password": "brand-new-pass-1"}).status_code == 400

    def test_tokens_are_stored_hashed(self, client, user_factory, outbox, test_db):
        user = user_factory()
        client.post("/api/auth/password-reset", json={"email": _email_of(client, user["headers"])})
        stored = test_db.query(models.PasswordResetToken).one()
        assert _token_from(outbox[0]) not in stored.token_hash

    def test_at_most_three_emails_per_address_per_hour(self, client, user_factory, outbox):
        user = user_factory()
        address = _email_of(client, user["headers"])
        for _ in range(5):
            assert client.post("/api/auth/password-reset", json={"email": address}).status_code == 200
        assert len(outbox) == 3

    def test_requests_per_network_are_limited(self, client, outbox, monkeypatch):
        monkeypatch.setenv("PASSWORD_RESETS_PER_IP_PER_HOUR", "2")
        codes = [client.post("/api/auth/password-reset", json={"email": "x@example.com"}).status_code for _ in range(3)]
        assert codes == [200, 200, 429]


class TestEmailAlerts:
    def test_alert_emails_are_opt_in(self, client, user_factory, test_db, outbox):
        user = user_factory()
        run_lifecycle.notify(test_db, user["id"], failed=False, title="Tracking cycle completed", message="Cycle #1: 3 completed")
        assert outbox == []
        current = client.get("/api/notification-preferences", headers=user["headers"]).json()
        client.put("/api/notification-preferences", json={**current, "email_enabled": True}, headers=user["headers"])
        run_lifecycle.notify(test_db, user["id"], failed=False, title="Tracking cycle completed", message="Cycle #1: 3 completed")
        assert len(outbox) == 1 and outbox[0]["subject"] == "Tracking cycle completed"

    def test_event_switches_apply_to_email_too(self, client, user_factory, test_db, outbox):
        user = user_factory()
        current = client.get("/api/notification-preferences", headers=user["headers"]).json()
        client.put("/api/notification-preferences", json={**current, "email_enabled": True, "web_enabled": False, "batch_complete": False}, headers=user["headers"])
        run_lifecycle.notify(test_db, user["id"], failed=False, title="done", message="m")
        assert outbox == []
        run_lifecycle.notify(test_db, user["id"], failed=True, title="failed", message="m")
        assert [m["subject"] for m in outbox] == ["failed"]
        assert test_db.query(models.Notification).filter_by(user_id=user["id"]).count() == 0  # in-app off

    def test_email_html_escapes_content(self):
        html = email.layout("<b>x</b>", ["<script>alert(1)</script>"], ("Go", 'https://a.com/"onmouseover="x'))
        assert "<script>" not in html and "&lt;script&gt;" in html and '"onmouseover' not in html


class TestSessions:
    def test_changing_password_keeps_this_session_and_ends_others(self, client, user_factory):
        user = user_factory()
        other_device = user["headers"]
        res = client.post(
            "/api/auth/change-password",
            json={"current_password": user["password"], "new_password": "changed-pass-123"},
            headers=user["headers"],
        )
        assert res.status_code == 200
        assert client.get("/api/auth/me", headers=other_device).status_code == 401
        this_device = {"Authorization": f"Bearer {res.json()['access_token']}"}
        assert client.get("/api/auth/me", headers=this_device).status_code == 200

    def test_deleted_account_session_is_rejected(self, client, user_factory, test_db):
        user = user_factory()
        test_db.query(models.User).filter_by(id=user["id"]).delete()
        test_db.commit()
        assert client.get("/api/auth/me", headers=user["headers"]).status_code == 401

    def test_renaming_returns_a_working_session(self, client, user_factory):
        user = user_factory()
        res = client.patch("/api/auth/me", json={"username": user["username"] + "_new", "email": f"{user['username']}@example.com"}, headers=user["headers"])
        assert res.status_code == 200, res.text
        assert client.get("/api/auth/me", headers=user["headers"]).status_code == 401  # old name in the old token
        fresh = {"Authorization": f"Bearer {res.json()['access_token']}"}
        assert client.get("/api/auth/me", headers=fresh).json()["username"] == user["username"] + "_new"

    def test_token_naming_a_different_account_is_rejected(self, client, user_factory):
        from app.auth import create_access_token

        alice, bob = user_factory(), user_factory()
        # Same secret, but the id belongs to someone else (as with a token from another database).
        forged = create_access_token({"sub": alice["username"], "role": "user", "user_id": bob["id"], "pwv": 0})
        assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401
