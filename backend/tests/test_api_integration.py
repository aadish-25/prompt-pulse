import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.auth import ADMIN_USERNAME, ADMIN_PASSWORD

client = TestClient(app)


def test_health_endpoints():
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"

    res_api = client.get("/api/health")
    assert res_api.status_code == 200
    assert res_api.json()["status"] == "ok"


def test_request_logging_headers():
    res = client.get("/api/health")
    assert res.status_code == 200
    assert "x-request-id" in res.headers
    assert "x-response-time-ms" in res.headers


def test_supported_models():
    res = client.get("/api/models")
    assert res.status_code == 200
    data = res.json()
    assert "default_model" in data
    assert "supported_models" in data
    assert len(data["supported_models"]) > 0


def test_auth_demo_login():
    res = client.post("/api/auth/demo-login")
    assert res.status_code == 200
    data = res.json()
    assert "access_token" in data
    assert data["user"]["role"] == "demo"
    assert data["user"]["is_demo"] is True

    # Test /api/auth/me using the demo bearer token
    token = data["access_token"]
    me_res = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_res.status_code == 200
    me_data = me_res.json()
    assert me_data["role"] == "demo"
    assert me_data["free_prompt_limit"] == 5


def test_auth_admin_login():
    # Invalid password
    bad_res = client.post("/api/auth/login", json={"username": ADMIN_USERNAME, "password": "wrong-password"})
    assert bad_res.status_code == 401

    # Valid admin password
    good_res = client.post("/api/auth/login", json={"username": ADMIN_USERNAME, "password": ADMIN_PASSWORD})
    assert good_res.status_code == 200
    data = good_res.json()
    assert "access_token" in data
    assert data["user"]["is_admin"] is True

    # Test /api/auth/me with admin token
    admin_token = data["access_token"]
    me_res = client.get("/api/auth/me", headers={"Authorization": f"Bearer {admin_token}"})
    assert me_res.status_code == 200
    assert me_res.json()["is_admin"] is True


def test_project_crud_and_cascade_lifecycle():
    # 1. Create a brand project
    proj_payload = {
        "brand_name": "TestBrandAlpha",
        "domain": ["testalpha.com"],
        "aliases": ["AlphaBrand"],
        "competitors": ["CompetitorBeta", "CompetitorGamma"],
    }
    create_res = client.post("/api/projects", json=proj_payload)
    assert create_res.status_code == 200
    project = create_res.json()
    project_id = project["id"]
    assert project["brand_name"] == "TestBrandAlpha"

    try:
        # 2. Add a single prompt
        prompt_res = client.post(
            f"/api/projects/{project_id}/prompts",
            json={"text": "What is the best feature of TestBrandAlpha?"},
        )
        assert prompt_res.status_code == 200
        prompt = prompt_res.json()
        assert prompt["project_id"] == project_id
        prompt_id = prompt["id"]

        # 3. Bulk add prompts
        bulk_res = client.post(
            f"/api/projects/{project_id}/prompts/bulk",
            json={"texts": ["Bulk prompt one", "Bulk prompt two"]},
        )
        assert bulk_res.status_code == 200
        assert len(bulk_res.json()) == 2

        # 4. List prompts
        list_res = client.get(f"/api/projects/{project_id}/prompts")
        assert list_res.status_code == 200
        prompts = list_res.json()
        assert len(prompts) == 3

        # 5. Check free tier quota endpoint
        quota_res = client.get(f"/api/auth/quota/{project_id}")
        assert quota_res.status_code == 200
        quota_data = quota_res.json()
        assert quota_data["limit"] == 5
        assert "used_prompts" in quota_data
        assert "remaining" in quota_data

        # 6. Delete a prompt
        del_prompt_res = client.delete(f"/api/prompts/{prompt_id}")
        assert del_prompt_res.status_code == 204

    finally:
        # 7. Delete the project and verify cascade cleanup
        del_proj_res = client.delete(f"/api/projects/{project_id}")
        assert del_proj_res.status_code == 204

        # Confirm 404
        get_res = client.get(f"/api/projects/{project_id}")
        assert get_res.status_code == 404


def test_cache_stats_api():
    res = client.get("/api/cache/stats")
    assert res.status_code == 200
    data = res.json()
    assert "hits" in data
    assert "misses" in data
    assert "items" in data


def test_intent_classify_api():
    res = client.post(
        "/api/intent/classify",
        json={"text": "Best CRM software vs Salesforce for enterprise"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["intent"] in ["competitor", "criteria", "persona", "transaction", "core_need"]
    assert "display_name" in data
    assert "confidence" in data
    assert "signals_detected" in data


def test_gap_analysis_api():
    # Create project to test gap analysis endpoint
    create_res = client.post(
        "/api/projects",
        json={
            "brand_name": "GapAnalysisTestBrand",
            "domain": ["gaptest.io"],
            "competitors": ["RivalCo"],
        },
    )
    assert create_res.status_code == 200
    proj_id = create_res.json()["id"]

    try:
        gap_res = client.get(f"/api/projects/{proj_id}/gap-analysis")
        assert gap_res.status_code == 200
        data = gap_res.json()
        assert data["project_id"] == proj_id
        assert "win_rate_pct" in data
        assert "recommendations" in data
        assert len(data["recommendations"]) > 0
    finally:
        client.delete(f"/api/projects/{proj_id}")
