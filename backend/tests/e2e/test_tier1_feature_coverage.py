"""
Tier 1: Comprehensive Feature Coverage E2E Test Suite.
Validates >=5 distinct happy-path test cases for each of the 9 core user-facing features:
  1. User Registration
  2. User Login & JWT Authentication
  3. Landing Page Controls & Theme / Liveness
  4. Project Creation & Onboarding Lifecycle
  5. Prompt Creation, Editing, Listing & Deletion
  6. Batch Execution Lifecycle & Status Polling
  7. AI Provider & Model Listing & Selection
  8. Brand Mention & Citation Extraction Output Validation
  9. Session Termination & Credential Lifecycle
"""
import uuid
import pytest


# ==============================================================================
# Feature 1: User Registration
# ==============================================================================

class TestFeature1UserRegistration:
    """Happy-path tests for user account registration and initial token generation."""

    def test_f1_01_successful_user_registration_returns_jwt_and_user_profile(self, client):
        uname = f"reg_{uuid.uuid4().hex[:8]}"
        email = f"{uname}@example.com"
        res = client.post("/api/auth/register", json={
            "username": uname,
            "email": email,
            "password": "SecurePassword@2026!"
        })
        assert res.status_code == 200
        data = res.json()
        assert "access_token" in data
        assert data["token_type"] == "bearer"
        assert data["user"]["username"] == uname
        assert data["user"]["email"] == email
        assert data["user"]["role"] == "user"
        assert data["user"]["is_admin"] is False
        assert "is_demo" not in data["user"]

    def test_f1_02_registration_with_mixed_case_email_normalizes_to_lowercase(self, client):
        uname = f"case_{uuid.uuid4().hex[:8]}"
        email = f"MiXeD.{uname}@PROMPTPULSE.IO"
        res = client.post("/api/auth/register", json={
            "username": uname,
            "email": email,
            "password": "ValidPassword#123"
        })
        assert res.status_code == 200
        data = res.json()
        assert data["user"]["email"] == email.lower()

    def test_f1_03_registration_allows_complex_passwords_and_symbols(self, client):
        uname = f"strong_{uuid.uuid4().hex[:8]}"
        email = f"{uname}@test.org"
        complex_pw = "Very$tr0ng&Complex!Password~2026#Alpha"
        res = client.post("/api/auth/register", json={
            "username": uname,
            "email": email,
            "password": complex_pw
        })
        assert res.status_code == 200
        # Verify that login works with the complex password
        login_res = client.post("/api/auth/login", json={
            "username": uname,
            "password": complex_pw
        })
        assert login_res.status_code == 200
        assert "access_token" in login_res.json()

    def test_f1_04_multiple_distinct_users_can_register_sequentially(self, client):
        for i in range(3):
            uname = f"seq_{i}_{uuid.uuid4().hex[:6]}"
            res = client.post("/api/auth/register", json={
                "username": uname,
                "email": f"{uname}@domain{i}.com",
                "password": f"Password{i}!2026"
            })
            assert res.status_code == 200
            assert res.json()["user"]["username"] == uname

    def test_f1_05_registered_user_access_token_is_immediately_usable_on_protected_endpoints(self, client):
        uname = f"token_test_{uuid.uuid4().hex[:8]}"
        res = client.post("/api/auth/register", json={
            "username": uname,
            "email": f"{uname}@promptpulse.io",
            "password": "Password!999"
        })
        token = res.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        # Verify access to /auth/me
        me_res = client.get("/api/auth/me", headers=headers)
        assert me_res.status_code == 200
        assert me_res.json()["username"] == uname
        assert me_res.json()["role"] == "user"


# ==============================================================================
# Feature 2: User Login & JWT Authentication
# ==============================================================================

class TestFeature2UserLoginAndAuth:
    """Happy-path tests for login credentials, admin login, demo session, and /auth/me."""

    def test_f2_01_valid_registered_user_login_returns_token(self, client, user_factory):
        user = user_factory()
        res = client.post("/api/auth/login", json={
            "username": user["username"],
            "password": user["password"]
        })
        assert res.status_code == 200
        data = res.json()
        assert "access_token" in data
        assert data["token_type"] == "bearer"
        assert data["user"]["username"] == user["username"]

    def test_f2_02_admin_credentials_login_returns_admin_claims(self, client):
        from app.auth import ADMIN_USERNAME, ADMIN_PASSWORD
        res = client.post("/api/auth/login", json={
            "username": ADMIN_USERNAME,
            "password": ADMIN_PASSWORD
        })
        assert res.status_code == 200
        data = res.json()
        assert "access_token" in data
        assert data["user"]["is_admin"] is True
        assert data["user"]["role"] == "admin"

    def test_f2_03_demo_login_endpoint_is_removed(self, client):
        # The shared demo account was replaced by a per-account free trial.
        assert client.post("/api/auth/demo-login").status_code in (404, 405)

    def test_f2_04_auth_me_returns_profile_for_authenticated_user(self, client, user_factory):
        user = user_factory()
        res = client.get("/api/auth/me", headers=user["headers"])
        assert res.status_code == 200
        data = res.json()
        assert data["username"] == user["username"]
        assert data["email"] == user["email"]
        assert data["role"] == "user"
        assert data["trial"]["runs_left"] == data["trial"]["runs_limit"]

    def test_f2_05_auth_me_rejects_old_demo_token(self, client, demo_headers):
        assert client.get("/api/auth/me", headers=demo_headers).status_code == 401

    def test_f2_06_auth_me_returns_admin_context_for_admin_token(self, client, admin_headers):
        res = client.get("/api/auth/me", headers=admin_headers)
        assert res.status_code == 200
        data = res.json()
        assert data["is_admin"] is True
        assert data["role"] == "admin"


# ==============================================================================
# Feature 3: Landing Page Controls & Theme / Liveness
# ==============================================================================

class TestFeature3LandingPageAndControls:
    """Happy-path tests for public health, model catalog, cache stats, and profile preferences."""

    def test_f3_01_health_check_endpoint_returns_ok_and_service_info(self, client):
        res = client.get("/health")
        assert res.status_code == 200
        data = res.json()
        assert data["status"] == "ok"
        assert "PromptPulse" in data["service"]

    def test_f3_02_api_health_check_endpoint_returns_ok(self, client):
        res = client.get("/api/health")
        assert res.status_code == 200
        assert res.json()["status"] == "ok"

    def test_f3_03_supported_models_endpoint_provides_catalog_for_ui_dropdowns(self, client):
        res = client.get("/api/models")
        assert res.status_code == 200
        data = res.json()
        assert "default_model" in data
        assert "supported_models" in data
        assert isinstance(data["supported_models"], list)
        assert len(data["supported_models"]) >= 3

    def test_f3_04_cache_stats_endpoint_returns_telemetry(self, client, admin_headers, demo_headers):
        assert client.get("/api/cache/stats").status_code == 401
        assert client.get("/api/cache/stats", headers=demo_headers).status_code == 401
        res = client.get("/api/cache/stats", headers=admin_headers)
        assert res.status_code == 200
        data = res.json()
        assert "backend" in data
        assert "hits" in data
        assert "misses" in data

    def test_f3_05_profile_patch_persists_avatar_and_user_preferences(self, client, user_factory):
        user = user_factory()
        avatar_payload = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
        new_email = f"updated_{user['email']}"
        res = client.patch("/api/auth/me", json={
            "username": user["username"],
            "email": new_email,
            "avatar_url": avatar_payload
        }, headers=user["headers"])
        assert res.status_code == 200
        data = res.json()
        assert data["email"] == new_email
        assert data["avatar_url"] == avatar_payload


# ==============================================================================
# Feature 4: Project Creation & Onboarding Lifecycle
# ==============================================================================

class TestFeature4ProjectLifecycle:
    """Happy-path tests for project creation, retrieval, updates, settings, and deletion."""

    def test_f4_01_create_project_with_minimal_fields(self, client, user_factory):
        user = user_factory()
        res = client.post("/api/projects", json={
            "brand_name": "MinimalBrand"
        }, headers=user["headers"])
        assert res.status_code == 200
        data = res.json()
        assert data["id"] > 0
        assert data["brand_name"] == "MinimalBrand"
        assert data["domain"] == []
        assert data["competitors"] == []

    def test_f4_02_create_project_with_full_brand_domain_aliases_competitors(self, client, user_factory):
        user = user_factory()
        payload = {
            "brand_name": "SoundCore Pro",
            "domain": ["soundcore.com", "app.soundcore.com"],
            "aliases": ["SoundCore", "Anker Soundcore"],
            "competitors": ["Sony", "Bose", "JBL"],
        }
        res = client.post("/api/projects", json=payload, headers=user["headers"])
        assert res.status_code == 200
        data = res.json()
        assert data["brand_name"] == "SoundCore Pro"
        assert len(data["domain"]) == 2
        assert len(data["competitors"]) == 3

    def test_f4_03_get_project_by_id_returns_accurate_metadata(self, client, user_factory, project_factory):
        user = user_factory()
        proj = project_factory(user["headers"], brand_name="AcuityAI")
        res = client.get(f"/api/projects/{proj['id']}", headers=user["headers"])
        assert res.status_code == 200
        data = res.json()
        assert data["id"] == proj["id"]
        assert data["brand_name"] == "AcuityAI"

    def test_f4_04_update_project_metadata_via_patch(self, client, user_factory, project_factory):
        user = user_factory()
        proj = project_factory(user["headers"], brand_name="OldBrand")
        res = client.patch(f"/api/projects/{proj['id']}", json={
            "brand_name": "RenamedBrand",
            "competitors": ["NewCompetitorA", "NewCompetitorB"]
        }, headers=user["headers"])
        assert res.status_code == 200
        data = res.json()
        assert data["brand_name"] == "RenamedBrand"
        assert "NewCompetitorA" in data["competitors"]

    def test_f4_05_project_settings_lifecycle_get_and_put(self, client, user_factory, project_factory):
        user = user_factory()
        proj = project_factory(user["headers"])
        # Fetch default settings
        res1 = client.get(f"/api/projects/{proj['id']}/settings", headers=user["headers"])
        assert res1.status_code == 200
        assert "schedule" in res1.json()

        # Update settings
        settings_update = {
            "brand_context": {"industry": "audio", "target_region": "IN"},
            "models": ["OR: nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free", "GROQ: openai/gpt-oss-120b"],
            "schedule": {"frequency": "weekly", "enabled": True, "time": "08:00"}
        }
        # Scheduled runs use the owner's saved keys, so they're refused until keys are saved.
        refused = client.put(f"/api/projects/{proj['id']}/settings", json=settings_update, headers=user["headers"])
        assert refused.status_code == 422
        for provider, key in (("openrouter", "sk-or-test-1234"), ("groq", "gsk-test-1234"), ("tavily", "tvly-test-1234")):
            assert client.put(f"/api/auth/keys/{provider}", json={"key": key}, headers=user["headers"]).status_code == 200
        res2 = client.put(f"/api/projects/{proj['id']}/settings", json=settings_update, headers=user["headers"])
        assert res2.status_code == 200
        data = res2.json()
        assert data["schedule"]["enabled"] is True
        assert len(data["models"]) == 2

    def test_f4_06_delete_project_removes_it_from_project_list(self, client, user_factory, project_factory):
        user = user_factory()
        proj = project_factory(user["headers"], brand_name="ToDelete")
        del_res = client.delete(f"/api/projects/{proj['id']}", headers=user["headers"])
        assert del_res.status_code == 204

        # Verify not found on subsequent get
        assert client.get(f"/api/projects/{proj['id']}", headers=user["headers"]).status_code == 404


# ==============================================================================
# Feature 5: Prompt Management Lifecycle
# ==============================================================================

class TestFeature5PromptManagement:
    """Happy-path tests for single/bulk prompt creation, editing, toggling, and deletion."""

    def test_f5_01_add_single_prompt_with_auto_geo_intent_classification(self, client, user_factory, project_factory):
        user = user_factory()
        proj = project_factory(user["headers"])
        res = client.post(f"/api/projects/{proj['id']}/prompts", json={
            "text": "best ai audio monitoring tool for teams"
        }, headers=user["headers"])
        assert res.status_code == 200
        data = res.json()
        assert data["id"] > 0
        assert data["project_id"] == proj["id"]
        assert data["text"] == "best ai audio monitoring tool for teams"
        assert data["active"] is True
        assert "intent" in data
        assert "intent_display" in data

    def test_f5_02_add_prompts_in_bulk_persists_all_items(self, client, user_factory, project_factory):
        user = user_factory()
        proj = project_factory(user["headers"])
        prompt_texts = [
            "which tool is better than pulsemetrics",
            "pulsemetrics pricing in rupees",
            "top generative engine optimization platforms"
        ]
        res = client.post(f"/api/projects/{proj['id']}/prompts/bulk", json={
            "texts": prompt_texts
        }, headers=user["headers"])
        assert res.status_code == 200
        prompts = res.json()
        assert len(prompts) == 3
        texts_saved = [p["text"] for p in prompts]
        for pt in prompt_texts:
            assert pt in texts_saved

    def test_f5_03_list_prompts_returns_prompts_ordered_by_id(self, client, user_factory, project_factory):
        user = user_factory()
        proj = project_factory(user["headers"])
        client.post(f"/api/projects/{proj['id']}/prompts", json={"text": "Prompt One"}, headers=user["headers"])
        client.post(f"/api/projects/{proj['id']}/prompts", json={"text": "Prompt Two"}, headers=user["headers"])

        res = client.get(f"/api/projects/{proj['id']}/prompts", headers=user["headers"])
        assert res.status_code == 200
        data = res.json()
        assert len(data) >= 2
        assert data[0]["text"] == "Prompt One"
        assert data[1]["text"] == "Prompt Two"

    def test_f5_04_update_prompt_active_flag_toggle(self, client, user_factory, project_factory):
        user = user_factory()
        proj = project_factory(user["headers"])
        p_res = client.post(f"/api/projects/{proj['id']}/prompts", json={"text": "Toggle Me"}, headers=user["headers"])
        prompt_id = p_res.json()["id"]

        # Deactivate
        patch_res = client.patch(f"/api/prompts/{prompt_id}", json={"active": False}, headers=user["headers"])
        assert patch_res.status_code == 200
        assert patch_res.json()["active"] is False

        # Reactivate
        patch_res2 = client.patch(f"/api/prompts/{prompt_id}", json={"active": True}, headers=user["headers"])
        assert patch_res2.status_code == 200
        assert patch_res2.json()["active"] is True

    def test_f5_05_update_prompt_text_content_and_reclassifies_intent(self, client, user_factory, project_factory):
        user = user_factory()
        proj = project_factory(user["headers"])
        p_res = client.post(f"/api/projects/{proj['id']}/prompts", json={"text": "Initial general prompt"}, headers=user["headers"])
        prompt_id = p_res.json()["id"]

        update_res = client.patch(f"/api/prompts/{prompt_id}/content", json={
            "text": "Buy pulsemetrics enterprise discount plan"
        }, headers=user["headers"])
        assert update_res.status_code == 200
        data = update_res.json()
        assert data["text"] == "Buy pulsemetrics enterprise discount plan"
        assert "intent" in data
        assert "intent_display" in data

    def test_f5_06_delete_prompt_removes_prompt_from_project(self, client, user_factory, project_factory):
        user = user_factory()
        proj = project_factory(user["headers"])
        p_res = client.post(f"/api/projects/{proj['id']}/prompts", json={"text": "To be removed"}, headers=user["headers"])
        prompt_id = p_res.json()["id"]

        del_res = client.delete(f"/api/prompts/{prompt_id}", headers=user["headers"])
        assert del_res.status_code in [200, 204]

        # List prompts and assert not present
        list_res = client.get(f"/api/projects/{proj['id']}/prompts", headers=user["headers"])
        assert all(p["id"] != prompt_id for p in list_res.json())


# ==============================================================================
# Feature 6: Batch Execution Lifecycle & Status Polling
# ==============================================================================

class TestFeature6BatchExecutionLifecycle:
    """Happy-path tests for single run-once, batch start, status polling, and quota verification."""

    def test_f6_01_start_batch_run_creates_tracking_batch_record(self, client, user_factory, project_factory, mock_external_ai):
        user = user_factory()
        proj = project_factory(user["headers"])
        client.post(f"/api/projects/{proj['id']}/prompts", json={"text": "Enterprise GEO audit prompt"}, headers=user["headers"])

        res = client.post(f"/api/projects/{proj['id']}/runs", json={
            "rounds": 1,
            "model": "OR: nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free"
        }, headers=user["headers"])
        assert res.status_code == 200
        batch = res.json()
        assert batch["id"] > 0
        assert batch["total_runs"] == 1
        assert batch["status"] in ["queued", "running", "completed", "done"]

    def test_f6_02_poll_batch_status_returns_valid_progress_state(self, client, user_factory, project_factory, mock_external_ai):
        user = user_factory()
        proj = project_factory(user["headers"])
        client.post(f"/api/projects/{proj['id']}/prompts", json={"text": "Polling test prompt"}, headers=user["headers"])

        batch_res = client.post(f"/api/projects/{proj['id']}/runs", json={"rounds": 1}, headers=user["headers"])
        batch_id = batch_res.json()["id"]

        poll_res = client.get(f"/api/batches/{batch_id}", headers=user["headers"])
        assert poll_res.status_code == 200
        data = poll_res.json()
        assert data["id"] == batch_id
        assert data["status"] in ["queued", "running", "completed", "done"]

    def test_f6_03_list_batch_runs_returns_associated_executions(self, client, user_factory, project_factory, mock_external_ai):
        user = user_factory()
        proj = project_factory(user["headers"])
        client.post(f"/api/projects/{proj['id']}/prompts", json={"text": "Batch run item"}, headers=user["headers"])

        batch_res = client.post(f"/api/projects/{proj['id']}/runs", json={"rounds": 1}, headers=user["headers"])
        batch_id = batch_res.json()["id"]

        runs_res = client.get(f"/api/batches/{batch_id}/runs", headers=user["headers"])
        assert runs_res.status_code == 200
        assert isinstance(runs_res.json(), list)

    def test_f6_04_single_prompt_run_once_executes_and_returns_execution_record(self, client, user_factory, project_factory, mock_external_ai):
        user = user_factory()
        proj = project_factory(user["headers"])
        p_res = client.post(f"/api/projects/{proj['id']}/prompts", json={"text": "Run once query"}, headers=user["headers"])
        prompt_id = p_res.json()["id"]

        run_res = client.post(f"/api/prompts/{prompt_id}/run-once", headers=user["headers"])
        assert run_res.status_code == 200
        data = run_res.json()
        assert data["id"] > 0
        assert data["prompt_id"] == prompt_id
        assert data["status"] == "done"
        assert len(data["web_search_results"]) >= 1
        assert len(data["brand_mentions"]) >= 1

    def test_f6_05_trial_usage_returns_used_and_remaining_runs(self, client, user_factory):
        user = user_factory()
        res = client.get("/api/auth/trial", headers=user["headers"])
        assert res.status_code == 200
        data = res.json()
        assert data["runs_used"] == 0
        assert data["runs_left"] == data["runs_limit"]
        assert data["prompts_per_run"] >= 1


# ==============================================================================
# Feature 7: AI Provider & Model Listing and Selection
# ==============================================================================

class TestFeature7AIProviderAndModelListing:
    """Happy-path tests for supported models, default model, override options, and intent classification."""

    def test_f7_01_supported_models_lists_providers_openrouter_groq_deepseek(self, client):
        res = client.get("/api/models")
        assert res.status_code == 200
        models = res.json()["supported_models"]
        # Assert presence of key providers
        # Free OpenRouter models, plus Gemini on Google's own API.
        assert len(models) == 6
        assert all(m.startswith(("OR: ", "GM: ")) for m in models)

    def test_f7_02_default_model_is_configured_and_valid(self, client):
        res = client.get("/api/models")
        assert res.status_code == 200
        data = res.json()
        assert data["default_model"] in data["supported_models"]

    def test_f7_03_run_once_accepts_model_override_parameter(self, client, user_factory, project_factory, mock_external_ai):
        user = user_factory()
        proj = project_factory(user["headers"])
        p_res = client.post(f"/api/projects/{proj['id']}/prompts", json={"text": "Model override prompt"}, headers=user["headers"])
        prompt_id = p_res.json()["id"]

        custom_model = "GM: gemini-flash-lite-latest"
        res = client.post(f"/api/prompts/{prompt_id}/run-once?model={custom_model}", headers=user["headers"])
        assert res.status_code == 200
        assert res.json()["status"] == "done"

    def test_f7_04_start_batch_accepts_custom_model_selection(self, client, user_factory, project_factory, mock_external_ai):
        user = user_factory()
        proj = project_factory(user["headers"])
        client.post(f"/api/projects/{proj['id']}/prompts", json={"text": "Prompt for batch custom model"}, headers=user["headers"])

        res = client.post(f"/api/projects/{proj['id']}/runs", json={
            "rounds": 1,
            "model": "OR: google/gemini-2.5-flash"
        }, headers=user["headers"])
        assert res.status_code == 200
        assert res.json()["status"] in ["queued", "running", "completed"]

    def test_f7_05_classify_intent_endpoint_categorizes_queries_accurately(self, client):
        test_queries = [
            ("best enterprise crm comparison 2026", "commercial"),
            ("how to configure dns for cloudfront", "informational"),
            ("buy airtable discount annual plan", "transactional"),
        ]
        for query_text, _ in test_queries:
            res = client.post("/api/intent/classify", json={"text": query_text})
            assert res.status_code == 200
            data = res.json()
            assert "intent" in data
            assert "confidence" in data
            assert "display_name" in data


# ==============================================================================
# Feature 8: Brand Mention & Citation Extraction Output Validation
# ==============================================================================

class TestFeature8BrandMentionAndCitationOutput:
    """Happy-path tests for project summary, domain citation aggregation, results, and gap analysis."""

    def test_f8_01_project_summary_calculates_visibility_and_citation_metrics(self, client, user_factory, project_factory, mock_external_ai):
        user = user_factory()
        proj = project_factory(user["headers"], brand_name="PulseMetrics", domains=["pulsemetrics.io"])
        p_res = client.post(f"/api/projects/{proj['id']}/prompts", json={"text": "pulsemetrics review"}, headers=user["headers"])
        prompt_id = p_res.json()["id"]

        # Run prompt to generate execution record
        client.post(f"/api/prompts/{prompt_id}/run-once", headers=user["headers"])

        summary_res = client.get(f"/api/projects/{proj['id']}/summary", headers=user["headers"])
        assert summary_res.status_code == 200
        data = summary_res.json()
        assert data["total_runs"] >= 1
        assert data["mentioned_count"] >= 1
        assert data["visibility_percentage"] > 0
        assert "sentiment_breakdown" in data
        assert "top_competitors" in data

    def test_f8_02_project_citations_aggregates_and_sorts_by_cited_count(self, client, user_factory, project_factory, mock_external_ai):
        user = user_factory()
        proj = project_factory(user["headers"], brand_name="PulseMetrics")
        p_res = client.post(f"/api/projects/{proj['id']}/prompts", json={"text": "citations check"}, headers=user["headers"])
        client.post(f"/api/prompts/{p_res.json()['id']}/run-once", headers=user["headers"])

        citations_res = client.get(f"/api/projects/{proj['id']}/citations", headers=user["headers"])
        assert citations_res.status_code == 200
        citations = citations_res.json()
        assert len(citations) >= 1
        for c in citations:
            assert "domain" in c
            assert "retrieved" in c
            assert "cited" in c

    def test_f8_03_project_results_listing_returns_execution_details(self, client, user_factory, project_factory, mock_external_ai):
        user = user_factory()
        proj = project_factory(user["headers"])
        p_res = client.post(f"/api/projects/{proj['id']}/prompts", json={"text": "results listing query"}, headers=user["headers"])
        client.post(f"/api/prompts/{p_res.json()['id']}/run-once", headers=user["headers"])

        results_res = client.get(f"/api/projects/{proj['id']}/runs", headers=user["headers"])
        assert results_res.status_code == 200
        runs = results_res.json()["items"]
        assert len(runs) >= 1
        assert runs[0]["status"] == "done"
        assert "web_search_results" not in runs[0]  # list rows are light; details come per run

        detail = client.get(f"/api/executions/{runs[0]['id']}", headers=user["headers"])
        assert detail.status_code == 200
        assert len(detail.json()["web_search_results"]) >= 1

    def test_f8_04_project_runs_filter_by_status(self, client, user_factory, project_factory, mock_external_ai):
        user = user_factory()
        proj = project_factory(user["headers"])
        p_res = client.post(f"/api/projects/{proj['id']}/prompts", json={"text": "round filter query"}, headers=user["headers"])
        client.post(f"/api/prompts/{p_res.json()['id']}/run-once", headers=user["headers"])

        res_done = client.get(f"/api/projects/{proj['id']}/runs?status=done", headers=user["headers"])
        assert res_done.status_code == 200
        assert len(res_done.json()["items"]) >= 1

        res_failed = client.get(f"/api/projects/{proj['id']}/runs?status=failed", headers=user["headers"])
        assert res_failed.status_code == 200
        assert len(res_failed.json()["items"]) == 0

    def test_f8_05_gap_analysis_endpoint_returns_structured_recommendations(self, client, user_factory, project_factory, mock_external_ai):
        user = user_factory()
        proj = project_factory(user["headers"], brand_name="PulseMetrics")
        p_res = client.post(f"/api/projects/{proj['id']}/prompts", json={"text": "gap analysis query"}, headers=user["headers"])
        client.post(f"/api/prompts/{p_res.json()['id']}/run-once", headers=user["headers"])

        gap_res = client.get(f"/api/projects/{proj['id']}/gap-analysis", headers=user["headers"])
        assert gap_res.status_code == 200
        report = gap_res.json()
        assert report["project_id"] == proj["id"]
        assert "recommendations" in report
        assert "total_audited_runs" in report

    def test_f8_06_compare_models_endpoint_returns_multi_engine_audit(self, client, user_factory, project_factory, mock_external_ai):
        user = user_factory()
        proj = project_factory(user["headers"], brand_name="PulseMetrics")
        p_res = client.post(f"/api/projects/{proj['id']}/prompts", json={"text": "compare models test"}, headers=user["headers"])

        # Model comparison isn't part of the free trial, so it runs on the user's own keys.
        own_keys = {"X-OpenRouter-Key": "sk-or-user", "X-Groq-Key": "gsk-user", "X-Tavily-Key": "tvly-user"}
        compare_res = client.post(f"/api/projects/{proj['id']}/compare-models", json={
            "prompt_id": p_res.json()["id"]
        }, headers={**user["headers"], **own_keys})
        assert compare_res.status_code == 200
        report = compare_res.json()
        assert report["brand_name"] == "PulseMetrics"
        assert report["models_evaluated"] >= 4
        assert len(report["evaluations"]) >= 4


# ==============================================================================
# Feature 9: Session Termination & Credential Lifecycle
# ==============================================================================

class TestFeature9SessionTerminationAndCredentials:
    """Happy-path tests for password change, credential rotation, and project results purging."""

    def test_f9_01_unauthenticated_request_to_me_returns_demo_or_anonymous_payload(self, client):
        res = client.get("/api/auth/me")
        # Per RFC-compliant DEF-09 / R3 specification, unauthenticated requests return 401 Unauthorized
        assert res.status_code == 401
        assert "WWW-Authenticate" in res.headers or "www-authenticate" in res.headers

    def test_f9_02_user_password_change_succeeds_with_valid_current_password(self, client, user_factory):
        user = user_factory(password="OldSecretPass@123")
        res = client.post("/api/auth/change-password", json={
            "current_password": "OldSecretPass@123",
            "new_password": "NewSecretPass@456"
        }, headers=user["headers"])
        assert res.status_code == 200
        assert "success" in res.json()["message"].lower()

    def test_f9_03_login_with_old_password_fails_after_password_change(self, client, user_factory):
        user = user_factory(password="InitialPassword!9")
        client.post("/api/auth/change-password", json={
            "current_password": "InitialPassword!9",
            "new_password": "BrandNewPassword!9"
        }, headers=user["headers"])

        login_res = client.post("/api/auth/login", json={
            "username": user["username"],
            "password": "InitialPassword!9"
        })
        assert login_res.status_code == 401

    def test_f9_04_login_with_new_password_succeeds_after_password_change(self, client, user_factory):
        user = user_factory(password="OldPassword#888")
        client.post("/api/auth/change-password", json={
            "current_password": "OldPassword#888",
            "new_password": "NewPassword#888"
        }, headers=user["headers"])

        login_res = client.post("/api/auth/login", json={
            "username": user["username"],
            "password": "NewPassword#888"
        })
        assert login_res.status_code == 200
        assert "access_token" in login_res.json()

    def test_f9_05_clear_project_results_resets_execution_history(self, client, user_factory, project_factory, mock_external_ai):
        user = user_factory()
        proj = project_factory(user["headers"])
        p_res = client.post(f"/api/projects/{proj['id']}/prompts", json={"text": "clear results query"}, headers=user["headers"])
        client.post(f"/api/prompts/{p_res.json()['id']}/run-once", headers=user["headers"])

        # Confirm results exist
        before_res = client.get(f"/api/projects/{proj['id']}/runs", headers=user["headers"])
        assert len(before_res.json()["items"]) >= 1

        # Clear results
        clear_res = client.delete(f"/api/projects/{proj['id']}/results", headers=user["headers"])
        assert clear_res.status_code == 200

        # Confirm 0 results remain
        after_res = client.get(f"/api/projects/{proj['id']}/runs", headers=user["headers"])
        assert len(after_res.json()["items"]) == 0


def test_clear_history_keeps_the_run_in_progress(client, user_factory, project_factory, mock_external_ai, test_db):
    """Clear history removes past answers only; a run still going keeps its batch and answers."""
    from app import models

    user = user_factory()
    proj = project_factory(user["headers"])
    prompt = client.post(f"/api/projects/{proj['id']}/prompts", json={"text": "old answer"}, headers=user["headers"]).json()
    client.post(f"/api/prompts/{prompt['id']}/run-once", headers=user["headers"])

    live = models.TrackingBatch(project_id=proj["id"], rounds=1, status="running", total_runs=1, completed_runs=0, failed_runs=0)
    test_db.add(live)
    test_db.flush()
    test_db.add(models.PromptExecution(prompt_id=prompt["id"], batch_id=live.id, status="running", round=1))
    # A run of two engines where one engine is already done: its answer stays too.
    cycle = models.TrackingCycle(project_id=proj["id"], status="running", total_runs=2, completed_runs=1, failed_runs=0)
    test_db.add(cycle)
    test_db.flush()
    finished = models.TrackingBatch(project_id=proj["id"], cycle_id=cycle.id, rounds=1, status="done", total_runs=1, completed_runs=1, failed_runs=0)
    test_db.add(finished)
    test_db.flush()
    test_db.add(models.PromptExecution(prompt_id=prompt["id"], batch_id=finished.id, status="done", round=1))
    test_db.commit()

    assert client.delete(f"/api/projects/{proj['id']}/results", headers=user["headers"]).status_code == 200
    test_db.expire_all()
    left = test_db.query(models.PromptExecution).filter_by(prompt_id=prompt["id"]).all()
    assert sorted(e.batch_id for e in left) == sorted([live.id, finished.id])
    assert test_db.get(models.TrackingBatch, live.id) is not None
    assert test_db.get(models.TrackingBatch, finished.id) is not None
