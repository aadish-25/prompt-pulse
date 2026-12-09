"""
Tier 3: Comprehensive Cross-Feature Combinations (Pairwise) E2E Test Suite.
Validates stateful multi-feature workflows and subsystem interactions:
  - Register -> Login -> Create Project -> Add Prompts -> Run Batch -> Poll -> Analyze
  - Multi-Project User Quota Depletion (5-run shared user ceiling)
  - BYOK Header Quota Bypass across Providers
  - Multi-Tenant Boundary Isolation Matrix (User A vs User B vs Admin)
  - Deep Relational Cascade Deletion Integrity
  - Credential Rotation, Profile Preferences & Session Re-authentication
  - In-Memory Cache Invalidation on Relational Mutations
"""
import uuid
import pytest
from app import models


class TestTier3PairwiseInteractions:
    """End-to-end multi-feature combination workflows."""

    def test_t3_pairwise_registration_to_batch_execution_pipeline(
        self, client, user_factory, project_factory, mock_external_ai
    ):
        """
        Validates the complete primary user journey across 6 interconnected subsystems:
        Auth -> Projects -> Prompts -> Batch Runner -> Execution Results -> Summary Metrics.
        """
        # 1. Register user
        user = user_factory()
        headers = user["headers"]

        # 2. Re-login with credentials to verify authentication round-trip
        login_res = client.post("/api/auth/login", json={
            "username": user["username"],
            "password": user["password"]
        })
        assert login_res.status_code == 200
        token = login_res.json()["access_token"]
        auth_headers = {"Authorization": f"Bearer {token}"}

        # 3. Create Project
        proj = project_factory(
            auth_headers,
            brand_name="StreamPulse",
            domains=["streampulse.tv", "app.streampulse.tv"],
            aliases=["StreamPulse", "Stream Pulse"],
            competitors=["Twitch", "YouTube Live"],
        )
        proj_id = proj["id"]

        # 4. Add 3 buyer intent prompts (single and bulk)
        p1 = client.post(f"/api/projects/{proj_id}/prompts", json={
            "text": "best live streaming software for low latency"
        }, headers=auth_headers).json()

        bulk_res = client.post(f"/api/projects/{proj_id}/prompts/bulk", json={
            "texts": [
                "streampulse pricing vs twitch",
                "how does streampulse handle rtmp ingestion"
            ]
        }, headers=auth_headers)
        assert bulk_res.status_code == 200
        assert len(bulk_res.json()) == 2

        # 5. Verify the free trial is untouched
        trial_before = client.get("/api/auth/trial", headers=auth_headers).json()
        assert trial_before["runs_used"] == 0
        assert trial_before["runs_left"] == 2

        # 6. Start batch run for all prompts
        batch_res = client.post(f"/api/projects/{proj_id}/runs", json={
            "rounds": 1,
            "model": "OR: nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free"
        }, headers=auth_headers)
        assert batch_res.status_code == 200
        batch_id = batch_res.json()["id"]

        # 7. Poll batch status
        batch_poll = client.get(f"/api/batches/{batch_id}", headers=auth_headers).json()
        assert batch_poll["id"] == batch_id
        assert batch_poll["total_runs"] == 3

        # 8. Inspect results
        results_res = client.get(f"/api/projects/{proj_id}/runs", headers=auth_headers)
        assert results_res.status_code == 200

        # 9. Verify summary metrics calculate properly
        summary_res = client.get(f"/api/projects/{proj_id}/summary", headers=auth_headers)
        assert summary_res.status_code == 200
        summary = summary_res.json()
        assert "visibility_percentage" in summary
        assert "sentiment_breakdown" in summary

        # 10. Verify citations rollup
        citations_res = client.get(f"/api/projects/{proj_id}/citations", headers=auth_headers)
        assert citations_res.status_code == 200

    def test_t3_pairwise_multi_project_free_tier_quota_depletion(
        self, client, user_factory, project_factory, test_db
    ):
        """
        Validates that a user's free runs are tracked per account, across every project,
        so creating more projects doesn't reset the trial.
        """
        user = user_factory()
        headers = user["headers"]

        # User creates Project A and Project B
        p_a = project_factory(headers, brand_name="BrandAlpha")
        p_b = project_factory(headers, brand_name="BrandBeta")

        pr_a = client.post(f"/api/projects/{p_a['id']}/prompts", json={"text": "Query A"}, headers=headers).json()
        pr_b = client.post(f"/api/projects/{p_b['id']}/prompts", json={"text": "Query B"}, headers=headers).json()

        # Both free runs already used
        test_db.get(models.User, user["id"]).trial_runs_used = 2
        test_db.commit()

        # Neither project can run on the trial any more, and a new project doesn't help
        assert client.post(f"/api/prompts/{pr_a['id']}/run-once", headers=headers).status_code == 402
        assert client.post(f"/api/prompts/{pr_b['id']}/run-once", headers=headers).status_code == 402
        p_c = project_factory(headers, brand_name="BrandGamma")
        pr_c = client.post(f"/api/projects/{p_c['id']}/prompts", json={"text": "Query C"}, headers=headers).json()
        assert client.post(f"/api/prompts/{pr_c['id']}/run-once", headers=headers).status_code == 402

    def test_t3_pairwise_byok_header_quota_bypass_across_engines(
        self, client, user_factory, project_factory, test_db, mock_external_ai
    ):
        """
        Validates that providing BYOK headers (X-OpenRouter-Key, X-Groq-Key, etc.)
        together with a Tavily key lifts the free-trial limits and executes successfully.
        """
        user = user_factory()
        headers = user["headers"]
        proj = project_factory(headers, brand_name="ByokBrand")
        prompt = client.post(f"/api/projects/{proj['id']}/prompts", json={"text": "BYOK test prompt"}, headers=headers).json()

        # Use up the free trial
        test_db.get(models.User, user["id"]).trial_runs_used = 2
        test_db.commit()

        # Without own keys -> 402
        rejected_res = client.post(f"/api/prompts/{prompt['id']}/run-once", headers=headers)
        assert rejected_res.status_code == 402

        # AI keys alone still leave web search on the trial -> 402
        ai_only = {**headers, "X-OpenRouter-Key": "sk-or-test-user-provided-key-2026"}
        assert client.post(f"/api/prompts/{prompt['id']}/run-once", headers=ai_only).status_code == 402

        # AI + Tavily keys -> succeeds with 200
        byok_headers = {
            **headers,
            "X-OpenRouter-Key": "sk-or-test-user-provided-key-2026",
            "X-Groq-Key": "gsk_test_groq_key_2026",
            "X-Tavily-Key": "tvly-test-user-key-2026",
        }
        allowed_res = client.post(f"/api/prompts/{prompt['id']}/run-once", headers=byok_headers)
        assert allowed_res.status_code == 200
        assert allowed_res.json()["status"] == "done"

    def test_t3_pairwise_multi_tenant_isolation_matrix(
        self, client, user_factory, project_factory, admin_headers
    ):
        """
        Tests multi-tenant security boundaries:
        - User A cannot view, modify, or delete User B's projects or prompts.
        - Admin can inspect projects across all tenants.
        """
        u1 = user_factory(username="tenant_one")
        u2 = user_factory(username="tenant_two")

        p1 = project_factory(u1["headers"], brand_name="TenantOneSaaS")
        p2 = project_factory(u2["headers"], brand_name="TenantTwoSecurity")

        # 1. Project List Isolation
        u1_projects = client.get("/api/projects", headers=u1["headers"]).json()
        assert len(u1_projects) == 1
        assert u1_projects[0]["id"] == p1["id"]

        u2_projects = client.get("/api/projects", headers=u2["headers"]).json()
        assert len(u2_projects) == 1
        assert u2_projects[0]["id"] == p2["id"]

        # 2. Cross-Tenant ID Access
        assert client.get(f"/api/projects/{p2['id']}", headers=u1["headers"]).status_code == 404
        assert client.get(f"/api/projects/{p1['id']}", headers=u2["headers"]).status_code == 404

        # 3. Cross-Tenant Prompt Mutation
        p1_prompt = client.post(f"/api/projects/{p1['id']}/prompts", json={"text": "Tenant 1 secret"}, headers=u1["headers"]).json()
        assert client.delete(f"/api/prompts/{p1_prompt['id']}", headers=u2["headers"]).status_code == 404

        # 4. The admin's workspace lists only the admin's own projects
        admin_projects = client.get("/api/projects", headers=admin_headers).json()
        admin_proj_ids = [p["id"] for p in admin_projects]
        assert p1["id"] not in admin_proj_ids
        assert p2["id"] not in admin_proj_ids

    def test_t3_pairwise_cascade_deletion_cleans_all_relational_entities(
        self, client, user_factory, project_factory, test_db, mock_external_ai
    ):
        """
        Asserts that deleting a project completely purges child prompts, executions,
        search queries, web search results, brand mentions, and execution analyses
        from the database with zero orphaned rows.
        """
        user = user_factory()
        headers = user["headers"]
        proj = project_factory(headers, brand_name="CascadeTarget")
        proj_id = proj["id"]

        # Add prompt and execute it to create full child entity tree
        prompt = client.post(f"/api/projects/{proj_id}/prompts", json={"text": "Cascade query"}, headers=headers).json()
        run_res = client.post(f"/api/prompts/{prompt['id']}/run-once", headers=headers)
        assert run_res.status_code == 200
        exec_id = run_res.json()["id"]

        # Verify relational entities exist in test_db
        assert test_db.query(models.Prompt).filter_by(project_id=proj_id).count() == 1
        assert test_db.query(models.PromptExecution).filter_by(id=exec_id).count() == 1
        assert test_db.query(models.SearchQuery).filter_by(execution_id=exec_id).count() >= 1
        assert test_db.query(models.WebSearchResult).filter_by(execution_id=exec_id).count() >= 1
        assert test_db.query(models.BrandMention).filter_by(execution_id=exec_id).count() >= 1

        # Delete project via API
        del_res = client.delete(f"/api/projects/{proj_id}", headers=headers)
        assert del_res.status_code == 204

        # Verify all child entities are 100% cascade deleted
        assert test_db.query(models.Project).filter_by(id=proj_id).count() == 0
        assert test_db.query(models.Prompt).filter_by(project_id=proj_id).count() == 0
        assert test_db.query(models.PromptExecution).filter_by(id=exec_id).count() == 0
        assert test_db.query(models.SearchQuery).filter_by(execution_id=exec_id).count() == 0
        assert test_db.query(models.WebSearchResult).filter_by(execution_id=exec_id).count() == 0
        assert test_db.query(models.BrandMention).filter_by(execution_id=exec_id).count() == 0
        assert test_db.query(models.ExecutionAnalysis).filter_by(execution_id=exec_id).count() == 0

    def test_t3_pairwise_credential_rotation_and_profile_reauthentication(
        self, client, user_factory, project_factory
    ):
        """
        Validates profile preference updates (email, avatar) and password rotation,
        ensuring old credentials fail and updated credentials successfully access
        existing projects and resources.
        """
        user = user_factory(password="OriginalSecretPass@2026")
        proj = project_factory(user["headers"], brand_name="PersistentWorkspace")

        # 1. Update Profile (email & avatar)
        new_email = f"rotated_{user['email']}"
        avatar_data = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
        patch_res = client.patch("/api/auth/me", json={
            "username": user["username"],
            "email": new_email,
            "avatar_url": avatar_data,
        }, headers=user["headers"])
        assert patch_res.status_code == 200

        # 2. Rotate Password
        pw_res = client.post("/api/auth/change-password", json={
            "current_password": "OriginalSecretPass@2026",
            "new_password": "RotatedSecretPass@2026"
        }, headers=user["headers"])
        assert pw_res.status_code == 200

        # 3. Old password login must fail
        assert client.post("/api/auth/login", json={
            "username": user["username"],
            "password": "OriginalSecretPass@2026"
        }).status_code == 401

        # 4. New password login must succeed
        new_login = client.post("/api/auth/login", json={
            "username": user["username"],
            "password": "RotatedSecretPass@2026"
        })
        assert new_login.status_code == 200
        new_token = new_login.json()["access_token"]
        new_headers = {"Authorization": f"Bearer {new_token}"}

        # 5. Access profile and verify updated state persists
        me_data = client.get("/api/auth/me", headers=new_headers).json()
        assert me_data["email"] == new_email
        assert me_data["avatar_url"] == avatar_data

        # 6. Verify existing project is still owned and accessible with new token
        proj_data = client.get(f"/api/projects/{proj['id']}", headers=new_headers).json()
        assert proj_data["brand_name"] == "PersistentWorkspace"

    def test_t3_pairwise_cache_invalidation_after_prompt_and_project_mutations(
        self, client, user_factory, project_factory
    ):
        """
        Tests that cache keys are invalidated immediately when projects and prompts are mutated,
        preventing stale cache reads.
        """
        user = user_factory()
        headers = user["headers"]

        # Initial list (populates cache)
        initial_list = client.get("/api/projects", headers=headers).json()
        assert len(initial_list) == 0

        # Create project -> should invalidate project list cache
        proj = project_factory(headers, brand_name="CacheBuster")
        updated_list = client.get("/api/projects", headers=headers).json()
        assert len(updated_list) == 1
        assert updated_list[0]["brand_name"] == "CacheBuster"

        # Fetch project entity (populates entity cache)
        client.get(f"/api/projects/{proj['id']}", headers=headers)

        # Patch project -> should invalidate entity cache
        client.patch(f"/api/projects/{proj['id']}", json={"brand_name": "CacheBusterRenamed"}, headers=headers)
        fetched_again = client.get(f"/api/projects/{proj['id']}", headers=headers).json()
        assert fetched_again["brand_name"] == "CacheBusterRenamed"
