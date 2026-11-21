"""
Tier 2: Comprehensive Boundary & Corner Cases E2E Test Suite.
Validates robust edge-case handling and HTTP error status codes across all 9 features:
  400 Bad Request, 401 Unauthorized, 402 Payment Required, 403 Forbidden,
  404 Not Found, 409 Conflict, 422 Unprocessable Entity.
"""
import uuid
import pytest
from app.auth import create_access_token
from datetime import timedelta


# ==============================================================================
# Feature 1 Boundaries: User Registration
# ==============================================================================

class TestFeature1RegistrationBoundaries:
    """Boundary and corner cases for account registration."""

    def test_f1_b01_invalid_email_missing_at_returns_422(self, client):
        res = client.post("/api/auth/register", json={
            "username": f"user_{uuid.uuid4().hex[:6]}",
            "email": "invalidemailformat.com",
            "password": "Password@123"
        })
        assert res.status_code == 422

    def test_f1_b02_invalid_email_missing_domain_returns_422(self, client):
        res = client.post("/api/auth/register", json={
            "username": f"user_{uuid.uuid4().hex[:6]}",
            "email": "user@nodomain",
            "password": "Password@123"
        })
        assert res.status_code == 422

    def test_f1_b03_reserved_admin_username_returns_409(self, client):
        for name in ["admin", "ADMIN", "Admin"]:
            res = client.post("/api/auth/register", json={
                "username": name,
                "email": f"{name}@example.com",
                "password": "Password@123"
            })
            assert res.status_code == 409
            assert "reserved" in res.json()["detail"].lower()

    def test_f1_b04_reserved_demo_username_case_insensitive_returns_409(self, client):
        for name in ["demo", "DEMO", "Demo"]:
            res = client.post("/api/auth/register", json={
                "username": name,
                "email": f"{name}@example.com",
                "password": "Password@123"
            })
            assert res.status_code == 409
            assert "reserved" in res.json()["detail"].lower()

    def test_f1_b05_duplicate_username_returns_409(self, client):
        uname = f"dup_{uuid.uuid4().hex[:8]}"
        payload = {"username": uname, "email": f"{uname}@mail.io", "password": "Password@123"}
        r1 = client.post("/api/auth/register", json=payload)
        assert r1.status_code == 200

        # Duplicate username with different email
        r2 = client.post("/api/auth/register", json={
            "username": uname,
            "email": f"diff_{uname}@mail.io",
            "password": "Password@123"
        })
        assert r2.status_code == 409

    def test_f1_b06_duplicate_email_returns_409(self, client):
        email = f"shared_{uuid.uuid4().hex[:8]}@mail.io"
        r1 = client.post("/api/auth/register", json={
            "username": f"u1_{uuid.uuid4().hex[:6]}",
            "email": email,
            "password": "Password@123"
        })
        assert r1.status_code == 200

        # Duplicate email with different username
        r2 = client.post("/api/auth/register", json={
            "username": f"u2_{uuid.uuid4().hex[:6]}",
            "email": email,
            "password": "Password@123"
        })
        assert r2.status_code == 409

    def test_f1_b07_empty_username_or_password_payload_returns_422(self, client):
        res = client.post("/api/auth/register", json={
            "username": "",
            "email": "test@mail.com",
            "password": ""
        })
        assert res.status_code == 422


# ==============================================================================
# Feature 2 Boundaries: User Login & JWT Auth
# ==============================================================================

class TestFeature2LoginBoundaries:
    """Boundary and corner cases for login credentials, tokens, and authorization."""

    def test_f2_b01_unknown_username_login_returns_401(self, client):
        res = client.post("/api/auth/login", json={
            "username": "non_existent_user_9999",
            "password": "AnyPassword@123"
        })
        assert res.status_code == 401

    def test_f2_b02_incorrect_password_login_returns_401(self, client, user_factory):
        user = user_factory()
        res = client.post("/api/auth/login", json={
            "username": user["username"],
            "password": "CompletelyWrongPassword!"
        })
        assert res.status_code == 401

    def test_f2_b03_malformed_jwt_token_returns_401(self, client):
        res = client.get("/api/auth/me", headers={"Authorization": "Bearer not.a.valid.jwt.token"})
        assert res.status_code == 401
        assert "WWW-Authenticate" in res.headers or "www-authenticate" in res.headers

    def test_f2_b04_expired_jwt_token_returns_401(self, client):
        expired_token = create_access_token(
            {"sub": "expired_user", "role": "user"},
            expires_delta=timedelta(minutes=-30)
        )
        res = client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired_token}"})
        assert res.status_code == 401

    def test_f2_b05_non_bearer_auth_scheme_returns_401(self, client):
        # Passing invalid scheme returns 401 unauthenticated
        res = client.get("/api/auth/me", headers={"Authorization": "Basic dXNlcjpwYXNz"})
        assert res.status_code == 401

    def test_f2_b06_empty_credentials_payload_returns_422(self, client):
        res = client.post("/api/auth/login", json={})
        assert res.status_code == 422


# ==============================================================================
# Feature 3 Boundaries: Landing Page Controls & Theme / Preferences
# ==============================================================================

class TestFeature3LandingAndProfileBoundaries:
    """Boundary cases for profile update, avatar formatting, and demo account restrictions."""

    def test_f3_b01_profile_update_on_demo_account_returns_403(self, client, demo_headers):
        res = client.patch("/api/auth/me", json={
            "username": "demo_new",
            "email": "demo_new@pulse.io"
        }, headers=demo_headers)
        assert res.status_code == 403

    def test_f3_b02_profile_update_invalid_email_returns_422(self, client, user_factory):
        user = user_factory()
        res = client.patch("/api/auth/me", json={
            "username": user["username"],
            "email": "invalid-email-no-at"
        }, headers=user["headers"])
        assert res.status_code == 422

    def test_f3_b03_profile_update_invalid_avatar_data_url_returns_422(self, client, user_factory):
        user = user_factory()
        res = client.patch("/api/auth/me", json={
            "username": user["username"],
            "email": user["email"],
            "avatar_url": "http://malicious-external-url.com/avatar.png"
        }, headers=user["headers"])
        assert res.status_code == 422

    def test_f3_b04_profile_update_conflicting_email_returns_409(self, client, user_factory):
        u1 = user_factory()
        u2 = user_factory()

        # u2 tries to take u1's email
        res = client.patch("/api/auth/me", json={
            "username": u2["username"],
            "email": u1["email"]
        }, headers=u2["headers"])
        assert res.status_code == 409

    def test_f3_b05_profile_update_conflicting_username_returns_409(self, client, user_factory):
        u1 = user_factory()
        u2 = user_factory()

        # u2 tries to take u1's username
        res = client.patch("/api/auth/me", json={
            "username": u1["username"],
            "email": u2["email"]
        }, headers=u2["headers"])
        assert res.status_code == 409


# ==============================================================================
# Feature 4 Boundaries: Project Creation & Onboarding Lifecycle
# ==============================================================================

class TestFeature4ProjectBoundaries:
    """Boundary cases for project CRUD, tenant isolation, and not-found handling."""

    def test_f4_b01_get_nonexistent_project_returns_404(self, client, user_factory):
        user = user_factory()
        res = client.get("/api/projects/9999999", headers=user["headers"])
        assert res.status_code == 404

    def test_f4_b02_patch_nonexistent_project_returns_404(self, client, user_factory):
        user = user_factory()
        res = client.patch("/api/projects/9999999", json={"brand_name": "Ghost"}, headers=user["headers"])
        assert res.status_code == 404

    def test_f4_b03_delete_nonexistent_project_returns_404(self, client, user_factory):
        user = user_factory()
        res = client.delete("/api/projects/9999999", headers=user["headers"])
        assert res.status_code == 404

    def test_f4_b04_tenant_cannot_access_another_users_project_returns_404(self, client, user_factory, project_factory):
        u1 = user_factory()
        u2 = user_factory()
        p1 = project_factory(u1["headers"], brand_name="UserOneProject")

        # User 2 attempts to get User 1's project -> 404
        assert client.get(f"/api/projects/{p1['id']}", headers=u2["headers"]).status_code == 404
        # User 2 attempts to update User 1's project -> 404
        assert client.patch(f"/api/projects/{p1['id']}", json={"brand_name": "Hacked"}, headers=u2["headers"]).status_code == 404
        # User 2 attempts to delete User 1's project -> 404
        assert client.delete(f"/api/projects/{p1['id']}", headers=u2["headers"]).status_code == 404

    def test_f4_b05_create_project_missing_brand_name_returns_422(self, client, user_factory):
        user = user_factory()
        res = client.post("/api/projects", json={}, headers=user["headers"])
        assert res.status_code == 422


# ==============================================================================
# Feature 5 Boundaries: Prompt Management
# ==============================================================================

class TestFeature5PromptBoundaries:
    """Boundary cases for prompt CRUD, empty validations, and tenant access."""

    def test_f5_b01_add_prompt_to_nonexistent_project_returns_404(self, client, user_factory):
        user = user_factory()
        res = client.post("/api/projects/999999/prompts", json={"text": "Hello"}, headers=user["headers"])
        assert res.status_code == 404

    def test_f5_b02_bulk_add_with_empty_texts_list_returns_400(self, client, user_factory, project_factory):
        user = user_factory()
        proj = project_factory(user["headers"])
        res = client.post(f"/api/projects/{proj['id']}/prompts/bulk", json={"texts": ["", "   "]}, headers=user["headers"])
        assert res.status_code == 400

    def test_f5_b03_update_nonexistent_prompt_returns_404(self, client, user_factory):
        user = user_factory()
        res = client.patch("/api/prompts/999999", json={"active": False}, headers=user["headers"])
        assert res.status_code == 404

    def test_f5_b04_update_prompt_content_with_empty_text_returns_422(self, client, user_factory, project_factory):
        user = user_factory()
        proj = project_factory(user["headers"])
        p_res = client.post(f"/api/projects/{proj['id']}/prompts", json={"text": "Original text"}, headers=user["headers"])
        prompt_id = p_res.json()["id"]

        patch_res = client.patch(f"/api/prompts/{prompt_id}/content", json={"text": "   "}, headers=user["headers"])
        assert patch_res.status_code == 422

    def test_f5_b05_delete_nonexistent_prompt_returns_404(self, client, user_factory):
        user = user_factory()
        res = client.delete("/api/prompts/999999", headers=user["headers"])
        assert res.status_code == 404

    def test_f5_b06_tenant_cannot_update_another_users_prompt_returns_404(self, client, user_factory, project_factory):
        u1 = user_factory()
        u2 = user_factory()
        proj = project_factory(u1["headers"])
        p_res = client.post(f"/api/projects/{proj['id']}/prompts", json={"text": "User 1 prompt"}, headers=u1["headers"])
        prompt_id = p_res.json()["id"]

        # User 2 tries to update content
        res = client.patch(f"/api/prompts/{prompt_id}/content", json={"text": "Hijacked"}, headers=u2["headers"])
        assert res.status_code == 404

        # User 2 tries to delete prompt
        del_res = client.delete(f"/api/prompts/{prompt_id}", headers=u2["headers"])
        assert del_res.status_code == 404


# ==============================================================================
# Feature 6 Boundaries: Batch Execution & Free-Tier Quota
# ==============================================================================

class TestFeature6BatchAndQuotaBoundaries:
    """Boundary cases for batch start preconditions, concurrency locks, and quota limits."""

    def test_f6_b01_start_batch_on_project_with_zero_prompts_returns_400(self, client, user_factory, project_factory):
        user = user_factory()
        proj = project_factory(user["headers"])
        res = client.post(f"/api/projects/{proj['id']}/runs", json={"rounds": 1}, headers=user["headers"])
        assert res.status_code == 400

    def test_f6_b02_start_batch_on_nonexistent_project_returns_404(self, client, user_factory):
        user = user_factory()
        res = client.post("/api/projects/999999/runs", json={"rounds": 1}, headers=user["headers"])
        assert res.status_code == 404

    def test_f6_b03_get_nonexistent_batch_returns_404(self, client, user_factory):
        user = user_factory()
        res = client.get("/api/batches/999999", headers=user["headers"])
        assert res.status_code == 404

    def test_f6_b04_start_duplicate_batch_while_one_is_running_returns_409(self, client, user_factory, project_factory, test_db):
        from app import models
        user = user_factory()
        proj = project_factory(user["headers"])
        client.post(f"/api/projects/{proj['id']}/prompts", json={"text": "Active prompt"}, headers=user["headers"])

        # Manually seed a running batch
        running_batch = models.TrackingBatch(
            project_id=proj["id"],
            status="running",
            rounds=1,
            total_runs=1,
        )
        test_db.add(running_batch)
        test_db.commit()

        # Try starting a second batch
        res = client.post(f"/api/projects/{proj['id']}/runs", json={"rounds": 1}, headers=user["headers"])
        assert res.status_code == 409

    def test_f6_b05_free_tier_quota_exhaustion_returns_402_or_403(self, client, user_factory, project_factory, test_db):
        from app import models
        user = user_factory()
        proj = project_factory(user["headers"])
        p_res = client.post(f"/api/projects/{proj['id']}/prompts", json={"text": "Quota prompt"}, headers=user["headers"])
        prompt_id = p_res.json()["id"]

        # Seed 5 executions to exhaust free limit
        for i in range(5):
            ex = models.PromptExecution(prompt_id=prompt_id, status="done")
            test_db.add(ex)
        test_db.commit()

        # Attempt 6th run without BYOK key -> should be rejected
        res = client.post(f"/api/prompts/{prompt_id}/run-once", headers=user["headers"])
        assert res.status_code in [402, 403]


# ==============================================================================
# Feature 7 Boundaries: AI Model Listing & Selection
# ==============================================================================

class TestFeature7ModelListingBoundaries:
    """Boundary cases for run-once invalid IDs, comparison constraints, and classification."""

    def test_f7_b01_run_once_on_nonexistent_prompt_returns_404(self, client, user_factory):
        user = user_factory()
        res = client.post("/api/prompts/999999/run-once", headers=user["headers"])
        assert res.status_code == 404

    def test_f7_b02_run_once_on_another_users_prompt_returns_404(self, client, user_factory, project_factory):
        u1 = user_factory()
        u2 = user_factory()
        proj = project_factory(u1["headers"])
        p_res = client.post(f"/api/projects/{proj['id']}/prompts", json={"text": "U1 Prompt"}, headers=u1["headers"])

        res = client.post(f"/api/prompts/{p_res.json()['id']}/run-once", headers=u2["headers"])
        assert res.status_code == 404

    def test_f7_b03_compare_models_on_nonexistent_project_returns_404(self, client, user_factory):
        user = user_factory()
        res = client.post("/api/projects/999999/compare-models", json={"prompt_text": "hello"}, headers=user["headers"])
        assert res.status_code == 404

    def test_f7_b04_compare_models_with_no_prompt_and_empty_project_returns_400(self, client, user_factory, project_factory):
        user = user_factory()
        proj = project_factory(user["headers"])
        # Project has zero prompts and request body omits prompt_text
        res = client.post(f"/api/projects/{proj['id']}/compare-models", json={}, headers=user["headers"])
        assert res.status_code == 400

    def test_f7_b05_intent_classify_with_empty_body_returns_422(self, client):
        res = client.post("/api/intent/classify", json={})
        assert res.status_code == 422


# ==============================================================================
# Feature 8 Boundaries: Brand Mention & Citation Output
# ==============================================================================

class TestFeature8CitationAndSummaryBoundaries:
    """Boundary cases for zero-state metrics, missing entities, and execution deletions."""

    def test_f8_b01_summary_on_nonexistent_project_returns_404(self, client, user_factory):
        user = user_factory()
        res = client.get("/api/projects/999999/summary", headers=user["headers"])
        assert res.status_code == 404

    def test_f8_b02_summary_on_project_with_zero_runs_returns_clean_zeros(self, client, user_factory, project_factory):
        user = user_factory()
        proj = project_factory(user["headers"])
        res = client.get(f"/api/projects/{proj['id']}/summary", headers=user["headers"])
        assert res.status_code == 200
        data = res.json()
        assert data["total_runs"] == 0
        assert data["mentioned_count"] == 0
        assert data["visibility_percentage"] == 0.0
        assert data["own_domain_cited_count"] == 0

    def test_f8_b03_citations_on_nonexistent_project_returns_404(self, client, user_factory):
        user = user_factory()
        res = client.get("/api/projects/999999/citations", headers=user["headers"])
        assert res.status_code == 404

    def test_f8_b04_citations_on_project_with_zero_runs_returns_empty_list(self, client, user_factory, project_factory):
        user = user_factory()
        proj = project_factory(user["headers"])
        res = client.get(f"/api/projects/{proj['id']}/citations", headers=user["headers"])
        assert res.status_code == 200
        assert res.json() == []

    def test_f8_b05_delete_nonexistent_execution_returns_404(self, client, user_factory):
        user = user_factory()
        res = client.delete("/api/executions/999999", headers=user["headers"])
        assert res.status_code == 404

    def test_f8_b06_delete_execution_of_another_user_returns_404(self, client, user_factory, project_factory, test_db):
        from app import models
        u1 = user_factory()
        u2 = user_factory()
        p1 = project_factory(u1["headers"])
        pr1 = client.post(f"/api/projects/{p1['id']}/prompts", json={"text": "Test"}, headers=u1["headers"]).json()

        ex = models.PromptExecution(prompt_id=pr1["id"], status="done")
        test_db.add(ex)
        test_db.commit()

        # User 2 tries to delete User 1's execution
        del_res = client.delete(f"/api/executions/{ex.id}", headers=u2["headers"])
        assert del_res.status_code == 404


# ==============================================================================
# Feature 9 Boundaries: Session Termination & Credential Lifecycle
# ==============================================================================

class TestFeature9SessionAndSecurityBoundaries:
    """Boundary cases for password changes, demo restrictions, and cascade clearance."""

    def test_f9_b01_password_change_with_wrong_current_password_returns_400(self, client, user_factory):
        user = user_factory(password="CorrectPass@123")
        res = client.post("/api/auth/change-password", json={
            "current_password": "WrongPassword@123",
            "new_password": "NewValidPass@456"
        }, headers=user["headers"])
        assert res.status_code == 400

    def test_f9_b02_password_change_on_demo_account_returns_403(self, client, demo_headers):
        res = client.post("/api/auth/change-password", json={
            "current_password": "demo",
            "new_password": "NewDemoPassword@123"
        }, headers=demo_headers)
        assert res.status_code == 403

    def test_f9_b03_password_change_on_admin_account_returns_403(self, client, admin_headers):
        res = client.post("/api/auth/change-password", json={
            "current_password": "admin",
            "new_password": "NewAdminPassword@123"
        }, headers=admin_headers)
        assert res.status_code == 403

    def test_f9_b04_clear_results_on_nonexistent_project_returns_404(self, client, user_factory):
        user = user_factory()
        res = client.delete("/api/projects/999999/results", headers=user["headers"])
        assert res.status_code == 404

    def test_f9_b05_clear_results_on_another_users_project_returns_404(self, client, user_factory, project_factory):
        u1 = user_factory()
        u2 = user_factory()
        p1 = project_factory(u1["headers"])

        res = client.delete(f"/api/projects/{p1['id']}/results", headers=u2["headers"])
        assert res.status_code == 404
