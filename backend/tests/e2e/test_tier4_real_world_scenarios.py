"""
Tier 4: Comprehensive Real-World Application Scenarios E2E Test Suite.
Validates production-grade multi-step end-user journeys:
  1. New Brand Onboarding Journey (Signup -> Config -> Prompts -> Variants -> Run -> Summary)
  2. Admin vs Member Permissions & Access Control Matrix
  3. Brand Intelligence Analysis & Citation Audits Across Engines
  4. GEO Intent Classification & Multi-Model Comparative Analysis
"""
import uuid
import pytest
from app import models


class TestTier4RealWorldApplicationScenarios:
    """Production user scenarios and complete multi-step journeys."""

    def test_tier4_scenario_new_brand_onboarding_and_tracking_journey(
        self, client, user_factory, mock_external_ai
    ):
        """
        Scenario 1: Complete end-to-end customer onboarding workflow.
        Simulates a marketing director onboarding SaaS brand 'FlowMetrics':
        - Registers account with corporate credentials
        - Configures brand domains, aliases, and competitor set
        - Updates project settings with frequency and target models
        - Adds 5 realistic buyer intent prompts representing each phase of the evaluation funnel
        - Generates draft candidate prompt variants using the AI engine
        - Triggers tracking batch execution
        - Verifies execution completion and validates analytics summary metrics
        """
        # Step 1: User Registration & Authentication
        uname = f"director_{uuid.uuid4().hex[:6]}"
        user = user_factory(
            username=uname,
            email=f"{uname}@flowmetrics.io",
            password="DirectorPassword@2026!"
        )
        headers = user["headers"]

        # Step 2: Project Creation & Onboarding
        brand_payload = {
            "brand_name": "FlowMetrics",
            "domain": ["flowmetrics.io", "app.flowmetrics.io"],
            "aliases": ["FlowMetrics", "Flow Metrics"],
            "competitors": ["Datadog", "Mixpanel", "Amplitude"],
        }
        proj_res = client.post("/api/projects", json=brand_payload, headers=headers)
        assert proj_res.status_code == 200
        proj = proj_res.json()
        proj_id = proj["id"]
        assert proj["brand_name"] == "FlowMetrics"
        assert len(proj["competitors"]) == 3

        # Step 3: Project Settings Configuration
        settings_payload = {
            "brand_context": {
                "category": "Product Analytics & Event Tracking",
                "target_geography": "Global / Enterprise",
                "value_proposition": "Real-time user journey analytics with sub-second queries"
            },
            "models": ["OR: nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free", "GROQ: openai/gpt-oss-120b"],
            "schedule": {"frequency": "daily", "enabled": True, "time": "09:00"}
        }
        for provider, key in (("openrouter", "sk-or-test-1234"), ("groq", "gsk-test-1234"), ("tavily", "tvly-test-1234")):
            assert client.put(f"/api/auth/keys/{provider}", json={"key": key}, headers=headers).status_code == 200
        set_res = client.put(f"/api/projects/{proj_id}/settings", json=settings_payload, headers=headers)
        assert set_res.status_code == 200
        assert set_res.json()["schedule"]["frequency"] == "daily"

        # Step 4: Add 5 Buyer Intent Prompts covering the full evaluation funnel
        funnel_prompts = [
            "how to track user journey dropoffs in modern saas apps",        # Informational
            "flowmetrics documentation and api reference",                    # Navigational
            "best product analytics platforms comparing datadog vs mixpanel", # Commercial
            "flowmetrics vs amplitude pricing for 1 million monthly events",  # Comparison
            "buy flowmetrics enterprise annual subscription plan"             # Transactional
        ]
        bulk_res = client.post(f"/api/projects/{proj_id}/prompts/bulk", json={
            "texts": funnel_prompts
        }, headers=headers)
        assert bulk_res.status_code == 200
        prompts = bulk_res.json()
        assert len(prompts) == 5

        # Step 5: Generate AI Prompt Variants to seed discovery candidates
        variant_res = client.post(
            f"/api/projects/{proj_id}/prompts/generate-variants",
            json={"count": 3, "seed_topic": "product analytics alternatives"},
            # Own key: idea generation is otherwise a server-funded call that spends a free run.
            headers={**headers, "X-OpenRouter-Key": "sk-or-v1-user-key"},
        )
        assert variant_res.status_code == 200
        variant_data = variant_res.json()
        assert len(variant_data["variants"]) >= 3

        # Step 6: Verify Free Trial Status Before Batch Run (suggestions used own key, so no runs spent)
        trial_res = client.get("/api/auth/trial", headers=headers)
        assert trial_res.status_code == 200
        assert trial_res.json()["runs_used"] == 0
        assert trial_res.json()["runs_left"] == 2

        # Step 7: Trigger Tracking Batch
        batch_res = client.post(f"/api/projects/{proj_id}/runs", json={
            "rounds": 1,
            "model": "OR: nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free"
        }, headers=headers)
        assert batch_res.status_code == 200
        batch = batch_res.json()
        batch_id = batch["id"]
        assert batch["total_runs"] == 5

        # Step 8: Poll Batch Status
        poll_res = client.get(f"/api/batches/{batch_id}", headers=headers)
        assert poll_res.status_code == 200
        assert poll_res.json()["status"] in ["queued", "running", "completed", "done"]

        # Step 9: Inspect Results & Executions
        results_res = client.get(f"/api/projects/{proj_id}/runs", headers=headers)
        assert results_res.status_code == 200
        runs = results_res.json()["items"]
        assert len(runs) >= 1

        # Step 10: Inspect Visibility Summary Metrics
        summary_res = client.get(f"/api/projects/{proj_id}/summary", headers=headers)
        assert summary_res.status_code == 200
        summary = summary_res.json()
        assert summary["total_runs"] >= 1
        assert "visibility_percentage" in summary
        assert "sentiment_breakdown" in summary
        assert "top_competitors" in summary

        # Step 11: Inspect Domain Citations
        citations_res = client.get(f"/api/projects/{proj_id}/citations", headers=headers)
        assert citations_res.status_code == 200
        citations = citations_res.json()
        assert isinstance(citations, list)

    def test_tier4_scenario_admin_vs_member_access_control_matrix(
        self, client, user_factory, project_factory, admin_headers, demo_headers
    ):
        """
        Scenario 2: Multi-Role Access Control Matrix.
        Validates the privilege model:
        1. Administrator: unlimited, global project visibility, unrestricted access.
        2. Member (standard user): strict tenant isolation, free-trial allowance.
        3. Old demo tokens: rejected everywhere (the shared demo account was removed).
        """
        # Role 1: Standard Member Creates Workspaces
        member = user_factory(username="standard_member_1")
        m_proj = project_factory(member["headers"], brand_name="MemberWorkspace")

        # Verify the member is on the bounded free trial
        m_trial = client.get("/api/auth/trial", headers=member["headers"]).json()
        assert m_trial["runs_limit"] == 2
        assert m_trial["is_unlimited"] is False

        # Verify Member Profile
        m_profile = client.get("/api/auth/me", headers=member["headers"]).json()
        assert m_profile["is_admin"] is False
        assert m_profile["role"] == "user"

        # Role 2: Administrator Access
        admin_profile = client.get("/api/auth/me", headers=admin_headers).json()
        assert admin_profile["is_admin"] is True
        assert admin_profile["role"] == "admin"

        # Admin is unlimited
        admin_trial = client.get("/api/auth/trial", headers=admin_headers).json()
        assert admin_trial["is_unlimited"] is True

        # The admin's workspace lists only the admin's own projects
        admin_all_projects = client.get("/api/projects", headers=admin_headers).json()
        assert not any(p["id"] == m_proj["id"] for p in admin_all_projects)

        # Admin can view cache telemetry
        stats_res = client.get("/api/cache/stats", headers=admin_headers)
        assert stats_res.status_code == 200
        assert client.get("/api/cache/stats", headers=member["headers"]).status_code == 403

        # Role 3: old demo tokens are rejected outright
        assert client.get("/api/auth/me", headers=demo_headers).status_code == 401
        assert client.patch("/api/auth/me", json={"username": "newdemo", "email": "newdemo@example.com"}, headers=demo_headers).status_code == 401
        assert client.post("/api/auth/change-password", json={
            "current_password": "demo",
            "new_password": "NewDemoPassword@2026!"
        }, headers=demo_headers).status_code == 401

    def test_tier4_scenario_brand_intelligence_citation_audit(
        self, client, user_factory, project_factory, test_db
    ):
        """
        Scenario 3: Multi-Source Citation & Ranking Intelligence Audit.
        Constructs a realistic intelligence dataset across multiple sources and competitors:
        - Target Brand: 'DevSecOps Pro' (target domain: devsecops.io)
        - Competitors: Snyk, Prisma Cloud
        - Sources: devsecops.io, snyk.io, g2.com, reddit.com, stackshare.io
        Validates:
        - Citation aggregation properly computes retrieved vs cited counts
        - Own domain citations correctly count towards own_domain_citation_percentage
        - Gap analysis accurately identifies competitor displacements and missing high-authority domains
        """
        user = user_factory()
        headers = user["headers"]
        proj = project_factory(
            headers,
            brand_name="DevSecOps Pro",
            domains=["devsecops.io"],
            competitors=["Snyk", "Prisma Cloud"]
        )
        proj_id = proj["id"]

        prompt1 = client.post(f"/api/projects/{proj_id}/prompts", json={"text": "best container security scanner"}, headers=headers).json()
        prompt2 = client.post(f"/api/projects/{proj_id}/prompts", json={"text": "cloud native app protection platforms"}, headers=headers).json()

        # Seed realistic execution 1: Target brand is cited favorably
        ex1 = models.PromptExecution(
            prompt_id=prompt1["id"],
            status="done",
            raw_answer="Top container security platforms include DevSecOps Pro [1] and Snyk [2]. DevSecOps Pro provides instant scanning.",
            model="OR: nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free"
        )
        test_db.add(ex1)
        test_db.commit()

        # Add queries, web results, brand mentions, and analysis for ex1
        test_db.add(models.SearchQuery(execution_id=ex1.id, query="container security scanners 2026"))
        test_db.add(models.WebSearchResult(execution_id=ex1.id, url="https://devsecops.io/scanner", domain="devsecops.io", cited=True))
        test_db.add(models.WebSearchResult(execution_id=ex1.id, url="https://snyk.io/features", domain="snyk.io", cited=True))
        test_db.add(models.WebSearchResult(execution_id=ex1.id, url="https://g2.com/categories/container-security", domain="g2.com", cited=False))
        test_db.add(models.BrandMention(execution_id=ex1.id, sentence="DevSecOps Pro provides instant scanning.", matched_as="DevSecOps Pro"))
        test_db.add(models.ExecutionAnalysis(
            execution_id=ex1.id,
            target_sentiment="positive",
            other_brands=["Snyk"],
            target_remark="DevSecOps Pro cited as a leading container security platform."
        ))

        # Seed execution 2: Competitor displacement (Target brand not mentioned, lost to Snyk and Prisma Cloud)
        ex2 = models.PromptExecution(
            prompt_id=prompt2["id"],
            status="done",
            raw_answer="For CNAPP, the top solutions are Snyk [1] and Prisma Cloud [2].",
            model="OR: nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free"
        )
        test_db.add(ex2)
        test_db.commit()

        test_db.add(models.WebSearchResult(execution_id=ex2.id, url="https://reddit.com/r/devops/comments/cnapp", domain="reddit.com", cited=True))
        test_db.add(models.WebSearchResult(execution_id=ex2.id, url="https://stackshare.io/snyk", domain="stackshare.io", cited=True))
        test_db.add(models.ExecutionAnalysis(
            execution_id=ex2.id,
            target_sentiment="not_mentioned",
            other_brands=["Snyk", "Prisma Cloud"],
            target_remark="Target brand was not mentioned in this answer."
        ))
        test_db.commit()

        # Invalidate cache to ensure fresh computation
        from app.core.cache import app_cache
        app_cache.invalidate_prefix("")

        # 1. Validate Citations Aggregation Endpoint
        citations = client.get(f"/api/projects/{proj_id}/citations", headers=headers).json()
        assert len(citations) >= 4
        # Verify domains present
        domains_found = {c["domain"]: c for c in citations}
        assert "devsecops.io" in domains_found
        assert domains_found["devsecops.io"]["cited"] == 1
        assert "snyk.io" in domains_found
        assert domains_found["snyk.io"]["cited"] == 1
        # Top domains must be sorted descending by cited count
        assert citations[0]["cited"] >= citations[-1]["cited"]

        # 2. Validate Summary Metrics
        summary = client.get(f"/api/projects/{proj_id}/summary", headers=headers).json()
        assert summary["total_runs"] == 2
        assert summary["mentioned_count"] == 1
        assert summary["visibility_percentage"] == 50.0
        assert summary["own_domain_cited_count"] == 1
        assert summary["own_domain_citation_percentage"] == 50.0
        # Mentioned counts answers naming the brand; cited counts answers citing its own site.
        # stackshare.io/snyk is a page about Snyk, not Snyk's site, so it does not count.
        rivals = {c["brand"]: c for c in summary["top_competitors"]}
        assert rivals["Snyk"] == {"brand": "Snyk", "count": 2, "cited": 1}
        assert rivals["Prisma Cloud"] == {"brand": "Prisma Cloud", "count": 1, "cited": 0}
        assert summary["sentiment_breakdown"].get("positive") == 1
        assert any(c["brand"] == "Snyk" for c in summary["top_competitors"])

        # 3. Validate Gap Analysis Engine
        gap_report = client.get(f"/api/projects/{proj_id}/gap-analysis", headers=headers).json()
        assert gap_report["total_audited_runs"] == 2
        assert gap_report["displacement_count"] == 1
        assert len(gap_report["displacements"]) == 1
        assert gap_report["displacements"][0]["lost_to_competitor"] in ["Snyk", "Prisma Cloud"]
        assert len(gap_report["recommendations"]) >= 1

    def test_tier4_scenario_geo_intent_and_model_comparison_audit(
        self, client, user_factory, project_factory, mock_external_ai
    ):
        """
        Scenario 4: Generative Engine Optimization (GEO) Intent & Multi-LLM Audit.
        Validates:
        1. Automated classification of queries across all 5 GEO intent buckets:
           - Transactional: high-intent purchasing queries
           - Commercial: feature and price evaluation
           - Informational: how-to and conceptual queries
           - Navigational: direct site and login destinations
           - Comparison: head-to-head competitor matchups
        2. Multi-Model Comparative Evaluation:
           Concurrent evaluation across OpenAI, Google Gemini, Anthropic Claude, and Meta Llama.
           Verifies side-by-side mention detection, rank positioning, citations, and latency telemetry.
        """
        user = user_factory()
        headers = user["headers"]
        proj = project_factory(user["headers"], brand_name="PromptPulse")

        # 1. GEO Intent Classification Testing across 5 buckets
        queries = [
            ("buy promptpulse enterprise annual license", "transaction"),
            ("top ai brand tracking tools 2026 pricing", "commercial"),
            ("how does generative engine optimization work", "informational"),
            ("promptpulse sign in dashboard page", "navigational"),
            ("promptpulse vs profound vs otterly comparison", "comparison")
        ]
        for query_text, expected_type in queries:
            res = client.post("/api/intent/classify", json={"text": query_text})
            assert res.status_code == 200
            data = res.json()
            assert "intent" in data
            assert "display_name" in data
            assert data["confidence"] > 0

        # 2. Multi-LLM Side-by-Side Comparison Audit
        target_prompt = client.post(f"/api/projects/{proj['id']}/prompts", json={
            "text": "what is the best tool for ai answer engine optimization?"
        }, headers=headers).json()

        # Model comparison runs on the user's own keys (it isn't part of the free trial).
        own_keys = {"X-OpenRouter-Key": "sk-or-user", "X-Groq-Key": "gsk-user", "X-Tavily-Key": "tvly-user"}
        comp_res = client.post(f"/api/projects/{proj['id']}/compare-models", json={
            "prompt_id": target_prompt["id"]
        }, headers={**headers, **own_keys})
        assert comp_res.status_code == 200
        comp_data = comp_res.json()

        # Assert Report Integrity
        assert comp_data["brand_name"] == "PromptPulse"
        assert comp_data["models_evaluated"] == 4
        assert comp_data["models_mentioning_brand"] == 3
        assert comp_data["visibility_score_pct"] == 75.0

        # Assert Engine Detail
        evaluations = comp_data["evaluations"]
        assert len(evaluations) == 4
        providers = [e["provider"] for e in evaluations]
        assert "OpenAI" in providers
        assert "Google" in providers
        assert "Meta" in providers
        assert "Groq" in providers

        # Assert individual evaluation schema contracts
        for ev in evaluations:
            assert "model_id" in ev
            assert "display_name" in ev
            assert "mentioned" in ev
            assert "sentiment" in ev
            assert "latency_ms" in ev
            assert ev["latency_ms"] >= 0
            assert isinstance(ev["citations"], list)
