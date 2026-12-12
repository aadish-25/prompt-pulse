"""
Comprehensive API Integration Test Suite for PromptPulse Projects, Settings,
Prompts, Runs, Analytics, and Multi-Tenant Isolation.
"""
import uuid
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.db import SessionLocal
from app import models

client = TestClient(app)


def _create_user_and_headers(prefix: str = "tenant") -> tuple[str, dict]:
    uname = f"{prefix}_{uuid.uuid4().hex[:8]}"
    res = client.post("/api/auth/register", json={
        "username": uname,
        "email": f"{uname}@testpulse.io",
        "password": "Password@2026!"
    })
    token = res.json()["access_token"]
    return uname, {"Authorization": f"Bearer {token}"}


class TestSystemDiagnosticsAndCatalogs:
    """Tests health, model catalog, and cache telemetry."""

    def test_health_checks(self):
        res1 = client.get("/health")
        assert res1.status_code == 200
        assert res1.json()["status"] == "ok"

        res2 = client.get("/api/health")
        assert res2.status_code == 200
        assert res2.json()["status"] == "ok"

    def test_models_catalog(self):
        res = client.get("/api/models")
        assert res.status_code == 200
        data = res.json()
        assert "default_model" in data
        assert len(data["supported_models"]) >= 5
        assert any("gemini" in m for m in data["supported_models"])

    def test_cache_telemetry_stats(self):
        from app.auth import ADMIN_USERNAME, create_access_token
        admin = {"Authorization": f"Bearer {create_access_token({'sub': ADMIN_USERNAME, 'role': 'admin'})}"}
        assert client.get("/api/cache/stats").status_code == 401
        res = client.get("/api/cache/stats", headers=admin)
        assert res.status_code == 200
        stats = res.json()
        assert "backend" in stats
        assert "hits" in stats
        assert "misses" in stats


class TestProjectsAndTenantIsolation:
    """Tests multi-tenant project isolation, settings CRUD, and zero-state."""

    def test_clean_zero_state_onboarding_for_new_user(self):
        _, headers = _create_user_and_headers("fresh")
        res = client.get("/api/projects", headers=headers)
        assert res.status_code == 200
        assert res.json() == []

    def test_project_crud_and_tenant_boundary(self):
        # User 1 creates project
        _, h1 = _create_user_and_headers("user1")
        p_res = client.post("/api/projects", json={
            "brand_name": "PulseAudio",
            "domain": ["pulse.io", "pulseaudio.com"],
            "aliases": ["Pulse", "PA"],
            "competitors": ["Sony", "Bose"]
        }, headers=h1)
        assert p_res.status_code == 200
        proj1 = p_res.json()
        assert proj1["brand_name"] == "PulseAudio"
        p1_id = proj1["id"]

        # User 2 lists projects -> must be empty
        _, h2 = _create_user_and_headers("user2")
        p2_list = client.get("/api/projects", headers=h2).json()
        assert len(p2_list) == 0

        # User 2 attempts to view User 1's project -> 404
        assert client.get(f"/api/projects/{p1_id}", headers=h2).status_code == 404

    def test_project_settings_lifecycle(self):
        _, headers = _create_user_and_headers("settings_usr")
        p_res = client.post("/api/projects", json={
            "brand_name": "SaaSFlow",
            "domain": ["saasflow.com"]
        }, headers=headers)
        proj_id = p_res.json()["id"]

        # Default settings
        get_s = client.get(f"/api/projects/{proj_id}/settings", headers=headers)
        assert get_s.status_code == 200

        for provider, key in (("openrouter", "sk-or-test-1234"), ("groq", "gsk-test-1234"), ("tavily", "tvly-test-1234")):
            assert client.put(f"/api/auth/keys/{provider}", json={"key": key}, headers=headers).status_code == 200
        # Update settings
        put_s = client.put(f"/api/projects/{proj_id}/settings", json={
            "brand_context": {
                "industry": "B2B SaaS",
                "market": "Global",
                "audience": "CTOs, VPs of Eng",
                "topics": ["developer tools", "cloud observability"]
            },
            "models": ["OR: liquid/lfm-3-1.7b:free", "OR: anthropic/claude-3.5-sonnet"],
            "schedule": {"frequency": "daily", "autoRun": True, "time": "08:00"}
        }, headers=headers)
        assert put_s.status_code == 200
        data = put_s.json()
        assert data["brand_context"]["industry"] == "B2B SaaS"
        assert len(data["models"]) == 2
        assert data["schedule"]["frequency"] == "daily"


class TestPromptManagement:
    """Tests single prompt CRUD and bulk prompt ingestion."""

    def test_prompt_crud_lifecycle(self):
        _, headers = _create_user_and_headers("prompts_usr")
        p_res = client.post("/api/projects", json={
            "brand_name": "CloudDB",
            "domain": ["clouddb.io"]
        }, headers=headers)
        proj_id = p_res.json()["id"]

        # 1. Create single prompt
        pr_res = client.post(f"/api/projects/{proj_id}/prompts", json={
            "text": "What are the best managed Postgres databases in 2026?"
        }, headers=headers)
        assert pr_res.status_code == 200
        prompt = pr_res.json()
        prompt_id = prompt["id"]
        assert prompt["active"] is True

        # 2. Toggle prompt active status
        patch_res = client.patch(f"/api/prompts/{prompt_id}", json={"active": False}, headers=headers)
        assert patch_res.status_code == 200
        assert patch_res.json()["active"] is False

        # 3. Update prompt text
        content_res = client.patch(f"/api/prompts/{prompt_id}/content", json={
            "text": "Updated: What is the fastest cloud database?"
        }, headers=headers)
        assert content_res.status_code == 200
        assert "fastest" in content_res.json()["text"]

        # 4. Delete prompt
        del_res = client.delete(f"/api/prompts/{prompt_id}", headers=headers)
        assert del_res.status_code == 200

    def test_bulk_prompt_creation(self):
        _, headers = _create_user_and_headers("bulk_usr")
        p_res = client.post("/api/projects", json={
            "brand_name": "BulkBrand", "domain": ["bulk.io"]
        }, headers=headers)
        proj_id = p_res.json()["id"]

        bulk_texts = [
            "Best alternatives to competitor X?",
            "How reliable is BulkBrand for production workloads?",
            "Pricing comparison between BulkBrand and competitor Y"
        ]
        res = client.post(f"/api/projects/{proj_id}/prompts/bulk", json={"texts": bulk_texts}, headers=headers)
        assert res.status_code == 200
        prompts = res.json()
        assert len(prompts) == 3


class TestQuotaGuardAndExecutionSecurity:
    """Tests the free-trial limit and the own-keys bypass."""

    def test_lifetime_free_tier_enforcement(self):
        uname, headers = _create_user_and_headers("quota_enforce")
        p_res = client.post("/api/projects", json={
            "brand_name": "QuotaCorp", "domain": ["quotacorp.io"]
        }, headers=headers)
        proj_id = p_res.json()["id"]

        pr_res = client.post(f"/api/projects/{proj_id}/prompts", json={
            "text": "Quota test prompt?"
        }, headers=headers)
        prompt_id = pr_res.json()["id"]

        # Both free runs used
        db = SessionLocal()
        user = db.query(models.User).filter(models.User.username == uname).first()
        user.trial_runs_used = 2
        db.commit()
        db.close()

        # Another run without own keys -> 402 Payment Required
        res = client.post(f"/api/prompts/{prompt_id}/run-once", headers=headers)
        assert res.status_code == 402
        assert res.json()["detail"]["code"] == "TRIAL_EXHAUSTED"

        # Own AI + Tavily keys -> limit lifted (does not return 402)
        byok_headers = {**headers, "X-OpenRouter-Key": "sk-or-v1-custom-byok-key", "X-Groq-Key": "gsk-custom-byok-key", "X-Tavily-Key": "tvly-custom-key"}
        byok_res = client.post(f"/api/prompts/{prompt_id}/run-once", headers=byok_headers)
        assert byok_res.status_code != 402

    def test_cross_tenant_prompt_execution_forbidden(self):
        _, h1 = _create_user_and_headers("owner_usr")
        _, h2 = _create_user_and_headers("attacker_usr")

        p_res = client.post("/api/projects", json={"brand_name": "SecureCo", "domain": ["sec.io"]}, headers=h1)
        proj_id = p_res.json()["id"]
        pr_res = client.post(f"/api/projects/{proj_id}/prompts", json={"text": "Confidential prompt"}, headers=h1)
        prompt_id = pr_res.json()["id"]

        # Attacker tries to execute owner's prompt -> 404 Not Found
        res = client.post(f"/api/prompts/{prompt_id}/run-once", headers=h2)
        assert res.status_code == 404


class TestMultiModelCycles:
    """Tests multi-model parallel tracking cycle orchestration, batch creation, and cycle polling."""

    def test_start_multi_model_cycle_success(self):
        _, headers = _create_user_and_headers("mm_user")
        p_res = client.post("/api/projects", json={
            "brand_name": "MultiModelBrand", "domain": ["mmb.io"]
        }, headers=headers)
        proj_id = p_res.json()["id"]

        # Add 2 prompts
        client.post(f"/api/projects/{proj_id}/prompts/bulk", json={
            "texts": ["What is MultiModelBrand?", "How does MultiModelBrand compare?"]
        }, headers=headers)

        # Trigger multi-model run across 2 engines
        # Provide BYOK header to avoid exhausting free quota in test
        byok_headers = {**headers, "X-OpenRouter-Key": "sk-or-v1-test-key"}
        cycle_res = client.post(f"/api/projects/{proj_id}/runs/multi-model", json={
            "engines": ["openai/gpt-4o", "anthropic/claude-3-5-sonnet"],
            "rounds": 1,
            "options": {"temperature": 0.7}
        }, headers=byok_headers)

        assert cycle_res.status_code == 200
        cycle_data = cycle_res.json()
        assert "cycle_id" in cycle_data
        assert cycle_data["status"] in ("queued", "running")
        assert len(cycle_data["batch_ids"]) == 2
        assert cycle_data["total_runs"] == 4  # 2 prompts * 2 engines * 1 round
        assert cycle_data["message"] == "Multi-model cycle initiated"

        cycle_id = cycle_data["cycle_id"]

        # Poll cycle status via /api/cycles/{id}
        poll_res = client.get(f"/api/cycles/{cycle_id}", headers=headers)
        assert poll_res.status_code == 200
        poll_data = poll_res.json()
        assert poll_data["cycle_id"] == cycle_id
        assert poll_data["project_id"] == proj_id
        assert len(poll_data["batches"]) == 2
        assert poll_data["total_runs"] == 4

        # Root route /cycles/{id} also works
        root_poll = client.get(f"/cycles/{cycle_id}", headers=headers)
        assert root_poll.status_code == 200
        assert root_poll.json()["cycle_id"] == cycle_id

    def test_multi_model_cycle_with_prompt_ids_subset(self):
        _, headers = _create_user_and_headers("subset_user")
        p_res = client.post("/api/projects", json={
            "brand_name": "SubsetBrand", "domain": ["subset.io"]
        }, headers=headers)
        proj_id = p_res.json()["id"]

        pr1 = client.post(f"/api/projects/{proj_id}/prompts", json={"text": "Prompt 1"}, headers=headers).json()
        pr2 = client.post(f"/api/projects/{proj_id}/prompts", json={"text": "Prompt 2"}, headers=headers).json()

        byok_headers = {**headers, "X-OpenRouter-Key": "sk-or-v1-test-key"}
        # Run only on Prompt 1
        cycle_res = client.post(f"/api/projects/{proj_id}/runs/multi-model", json={
            "prompt_ids": [pr1["id"]],
            "models": ["google/gemini-2.0-flash"],
            "rounds": 1
        }, headers=byok_headers)

        assert cycle_res.status_code == 200
        data = cycle_res.json()
        assert data["total_runs"] == 1  # 1 prompt * 1 engine * 1 round

    def test_multi_model_cycle_validation_and_not_found(self):
        _, headers = _create_user_and_headers("val_user")
        p_res = client.post("/api/projects", json={
            "brand_name": "EmptyBrand", "domain": ["empty.io"]
        }, headers=headers)
        proj_id = p_res.json()["id"]

        byok_headers = {**headers, "X-OpenRouter-Key": "sk-or-v1-test-key"}
        # Project has no prompts -> 400
        res = client.post(f"/api/projects/{proj_id}/runs/multi-model", json={
            "engines": ["gpt-4o"]
        }, headers=byok_headers)
        assert res.status_code == 400

        # Non-existent cycle -> 404
        missing_cycle = client.get("/api/cycles/999999", headers=headers)
        assert missing_cycle.status_code == 404

    def test_multi_model_cycle_cross_tenant_isolation(self):
        _, h_alice = _create_user_and_headers("alice_cycle")
        _, h_bob = _create_user_and_headers("bob_cycle")

        p_res = client.post("/api/projects", json={
            "brand_name": "AliceBrand", "domain": ["alice.io"]
        }, headers=h_alice)
        proj_id = p_res.json()["id"]
        client.post(f"/api/projects/{proj_id}/prompts", json={"text": "Alice Prompt"}, headers=h_alice)

        byok_alice = {**h_alice, "X-OpenRouter-Key": "sk-or-v1-test-key"}
        cycle_res = client.post(f"/api/projects/{proj_id}/runs/multi-model", json={
            "engines": ["gpt-4o"]
        }, headers=byok_alice)
        cycle_id = cycle_res.json()["cycle_id"]

        # Bob attempts to start cycle on Alice's project -> 404
        byok_bob = {**h_bob, "X-OpenRouter-Key": "sk-or-v1-test-key"}
        attack_post = client.post(f"/api/projects/{proj_id}/runs/multi-model", json={
            "engines": ["gpt-4o"]
        }, headers=byok_bob)
        assert attack_post.status_code == 404

        # Bob attempts to inspect Alice's cycle -> 404
        attack_get = client.get(f"/api/cycles/{cycle_id}", headers=h_bob)
        assert attack_get.status_code == 404

