"""
Regression tests for the second security pass: login and sign-up rate limits,
JWT error messages, the password-reset endpoint and the LLM_BASE_URL gateway.
"""
import app.config as config
from app.config import resolve_llm


def _register(client, name):
    return client.post(
        "/api/auth/register",
        json={"username": name, "email": f"{name}@example.com", "password": "P@ssword2026!Secure"},
    )


def test_login_is_blocked_after_repeated_failures(client, user_factory, monkeypatch):
    monkeypatch.setenv("LOGIN_MAX_FAILURES", "5")
    user = user_factory()
    for _ in range(5):
        res = client.post("/api/auth/login", json={"username": user["username"], "password": "wrong-password"})
        assert res.status_code == 401

    blocked = client.post("/api/auth/login", json={"username": user["username"], "password": "wrong-password"})
    assert blocked.status_code == 429
    assert "Try again in" in blocked.json()["detail"]
    assert int(blocked.headers["Retry-After"]) > 0

    # Even the right password waits out the lockout.
    correct = client.post("/api/auth/login", json={"username": user["username"], "password": user["password"]})
    assert correct.status_code == 429


def test_lockout_is_per_username(client, user_factory, monkeypatch):
    monkeypatch.setenv("LOGIN_MAX_FAILURES", "2")
    victim, other = user_factory(), user_factory()
    for _ in range(2):
        client.post("/api/auth/login", json={"username": victim["username"], "password": "nope-nope"})
    assert client.post("/api/auth/login", json={"username": victim["username"], "password": "nope-nope"}).status_code == 429
    ok = client.post("/api/auth/login", json={"username": other["username"], "password": other["password"]})
    assert ok.status_code == 200


def test_successful_login_clears_failures(client, user_factory, monkeypatch):
    monkeypatch.setenv("LOGIN_MAX_FAILURES", "3")
    user = user_factory()
    for _ in range(2):
        client.post("/api/auth/login", json={"username": user["username"], "password": "wrong-password"})
    assert client.post("/api/auth/login", json={"username": user["username"], "password": user["password"]}).status_code == 200
    for _ in range(2):
        assert client.post("/api/auth/login", json={"username": user["username"], "password": "wrong-password"}).status_code == 401


def test_admin_login_is_rate_limited_too(client, monkeypatch):
    monkeypatch.setenv("LOGIN_MAX_FAILURES", "3")
    for _ in range(3):
        assert client.post("/api/auth/login", json={"username": "admin", "password": "guess-guess"}).status_code == 401
    assert client.post("/api/auth/login", json={"username": "admin", "password": "guess-guess"}).status_code == 429


def test_signups_are_limited_per_network(client, monkeypatch):
    monkeypatch.setenv("SIGNUPS_PER_IP_PER_DAY", "3")
    for i in range(3):
        assert _register(client, f"farm_{i}").status_code == 200
    res = _register(client, "farm_3")
    assert res.status_code == 429
    assert "new accounts" in res.json()["detail"]


def test_failed_signups_do_not_use_up_the_allowance(client, monkeypatch):
    monkeypatch.setenv("SIGNUPS_PER_IP_PER_DAY", "1")
    assert _register(client, "admin").status_code == 409  # reserved name
    assert _register(client, "real_person").status_code == 200


def test_forwarded_for_is_ignored_off_vercel(client, monkeypatch):
    """Off Vercel the header is client-controlled, so rotating it must not reset the limit."""
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.setenv("SIGNUPS_PER_IP_PER_DAY", "1")
    assert _register(client, "first_one").status_code == 200
    res = client.post(
        "/api/auth/register",
        json={"username": "second_one", "email": "second_one@example.com", "password": "P@ssword2026!Secure"},
        headers={"X-Forwarded-For": "203.0.113.9"},
    )
    assert res.status_code == 429


def test_invalid_token_error_does_not_leak_library_details(client):
    res = client.get("/api/auth/me", headers={"Authorization": "Bearer not-a-real-token"})
    assert res.status_code == 401
    detail = res.json()["detail"]
    assert detail == "Your session has expired or is invalid. Log in again."
    for leak in ("segments", "Signature", "decode", "jwt"):
        assert leak.lower() not in detail.lower()


def test_password_reset_says_it_is_unavailable(client):
    res = client.post("/api/auth/password-reset", json={"email": "someone@example.com"})
    assert res.status_code == 501
    assert "isn't available" in res.json()["detail"]


def test_users_own_keys_never_go_to_the_gateway(monkeypatch):
    monkeypatch.setattr(config, "CUSTOM_LLM_BASE_URL", "https://gateway.example.com/v1")
    monkeypatch.setattr(config, "CUSTOM_LLM_API_KEY", "gateway-key")

    byok_client, _ = resolve_llm("GROQ: llama-3.3-70b-versatile", user_keys={"groq": "user-secret"})
    assert "gateway.example.com" not in str(byok_client.base_url)
    assert "api.groq.com" in str(byok_client.base_url)

    server_client, _ = resolve_llm("GROQ: llama-3.3-70b-versatile", user_keys={})
    assert "gateway.example.com" in str(server_client.base_url)

    unprefixed, _ = resolve_llm("openai/gpt-4o-mini", user_keys={"openrouter": "user-secret"})
    assert "gateway.example.com" not in str(unprefixed.base_url)


def test_gateway_url_alone_is_ignored(monkeypatch):
    """Without the gateway's own key, LLM_BASE_URL would receive the provider keys."""
    monkeypatch.setattr(config, "CUSTOM_LLM_BASE_URL", "https://gateway.example.com/v1")
    monkeypatch.setattr(config, "CUSTOM_LLM_API_KEY", "")
    server_client, _ = resolve_llm("GROQ: llama-3.3-70b-versatile", user_keys={})
    assert "gateway.example.com" not in str(server_client.base_url)
