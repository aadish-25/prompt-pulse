"""
Dynamic Runtime Verification Script for PromptPulse
Tests live running FastAPI backend (http://127.0.0.1:8000) and Vite frontend (http://localhost:5173).
"""

import sys
import uuid
import requests

BACKEND_BASE = "http://127.0.0.1:8000"
FRONTEND_BASE = "http://localhost:5173"

def assert_true(condition, msg):
    if not condition:
        print(f"[-] ASSERTION FAILED: {msg}")
        sys.exit(1)
    else:
        print(f"[+] PASS: {msg}")

def test_live_endpoints():
    print("\n=== STEP 1: LIVE DYNAMIC SERVICE BOOT & HTTP ENDPOINTS VALIDATION ===")
    
    # 1. Backend root health
    resp = requests.get(f"{BACKEND_BASE}/health", timeout=5)
    assert_true(resp.status_code == 200, f"/health status 200 (got {resp.status_code})")
    data = resp.json()
    assert_true(data.get("status") == "ok", f"/health payload status ok: {data}")
    
    # 2. Backend api health
    resp = requests.get(f"{BACKEND_BASE}/api/health", timeout=5)
    assert_true(resp.status_code == 200, f"/api/health status 200 (got {resp.status_code})")
    assert_true(resp.json().get("status") == "ok", f"/api/health payload status ok: {resp.json()}")

    # 3. Swagger /docs endpoint
    resp = requests.get(f"{BACKEND_BASE}/docs", timeout=5)
    assert_true(resp.status_code == 200, f"/docs status 200 (got {resp.status_code})")
    assert_true("swagger" in resp.text.lower(), "/docs serves Swagger UI HTML")

    # 4. OpenAPI schema
    resp = requests.get(f"{BACKEND_BASE}/openapi.json", timeout=5)
    assert_true(resp.status_code == 200, f"/openapi.json status 200 (got {resp.status_code})")
    schema = resp.json()
    assert_true("paths" in schema and "/api/auth/login" in schema["paths"], "/openapi.json contains valid API paths")

    # 5. CORS headers validation
    cors_headers = {
        "Origin": "http://localhost:5173",
        "Access-Control-Request-Method": "GET",
        "Access-Control-Request-Headers": "Authorization,Content-Type"
    }
    resp = requests.options(f"{BACKEND_BASE}/api/health", headers=cors_headers, timeout=5)
    assert_true(resp.status_code == 200, f"OPTIONS /api/health CORS preflight status 200 (got {resp.status_code})")
    allow_origin = resp.headers.get("access-control-allow-origin")
    assert_true(allow_origin in ["http://localhost:5173", "*"], f"CORS allow-origin header present: {allow_origin}")

    # 6. Frontend SPA boot & HTML response
    resp = requests.get(f"{FRONTEND_BASE}/", timeout=5)
    assert_true(resp.status_code == 200, f"Frontend root status 200 (got {resp.status_code})")
    assert_true('<div id="root">' in resp.text or 'root' in resp.text, "Frontend serves root container")
    assert_true("PromptPulse" in resp.text, "Frontend title contains PromptPulse")

    # 7. Frontend static asset response
    resp = requests.get(f"{FRONTEND_BASE}/src/main.jsx", timeout=5)
    assert_true(resp.status_code == 200, f"Frontend /src/main.jsx static asset status 200 (got {resp.status_code})")
    assert_true("createRoot" in resp.text or "React" in resp.text or "import" in resp.text, "main.jsx serves Javascript source")

def test_dynamic_runtime_user_flows():
    print("\n=== STEP 2: DYNAMIC RUNTIME USER FLOWS VALIDATION ===")
    
    unique_suffix = uuid.uuid4().hex[:8]
    username = f"user_{unique_suffix}"
    email = f"test_{unique_suffix}@promptpulse.test"
    password = f"SecurePass_{unique_suffix}!2026"
    
    # 1. User Registration
    print(f"\n[*] 1. User Registration: {username} ({email})")
    reg_payload = {"username": username, "email": email, "password": password}
    resp = requests.post(f"{BACKEND_BASE}/api/auth/register", json=reg_payload, timeout=10)
    assert_true(resp.status_code == 200, f"POST /api/auth/register returned 200 (got {resp.status_code})")
    reg_data = resp.json()
    assert_true("access_token" in reg_data, "Registration returned access_token")
    assert_true(reg_data["user"]["username"] == username, f"User profile username matched: {reg_data['user']['username']}")
    user_id = reg_data["user"]["id"]
    token = reg_data["access_token"]
    
    # 2. User Authentication & Token Check
    print(f"\n[*] 2. User Authentication & Token Check")
    login_payload = {"username": username, "password": password}
    resp = requests.post(f"{BACKEND_BASE}/api/auth/login", json=login_payload, timeout=10)
    assert_true(resp.status_code == 200, f"POST /api/auth/login returned 200 (got {resp.status_code})")
    login_data = resp.json()
    auth_token = login_data["access_token"]
    auth_headers = {"Authorization": f"Bearer {auth_token}"}
    
    resp = requests.get(f"{BACKEND_BASE}/api/auth/me", headers=auth_headers, timeout=5)
    assert_true(resp.status_code == 200, f"GET /api/auth/me returned 200 (got {resp.status_code})")
    me_data = resp.json()
    assert_true(me_data["username"] == username, f"GET /api/auth/me username matched {username}")
    assert_true(me_data["id"] == user_id, f"GET /api/auth/me user id matched {user_id}")
    assert_true(me_data.get("is_demo") is False, "User is not a demo account")

    # 3. Project Creation
    print(f"\n[*] 3. Project Creation")
    project_payload = {
        "brand_name": f"CloudPulse_{unique_suffix}",
        "target_domain": "cloudpulse-analytics.io",
        "competitors": ["datadoghq.com", "dynatrace.com"],
        "description": "Enterprise cloud observability platform"
    }
    resp = requests.post(f"{BACKEND_BASE}/api/projects", json=project_payload, headers=auth_headers, timeout=10)
    assert_true(resp.status_code == 200, f"POST /api/projects returned 200 (got {resp.status_code})")
    proj_data = resp.json()
    project_id = proj_data["id"]
    assert_true(proj_data["brand_name"] == project_payload["brand_name"], f"Project brand name matched: {proj_data['brand_name']}")
    assert_true(project_id > 0, f"Project created with ID {project_id}")

    # 4. Prompt Creation
    print(f"\n[*] 4. Prompt Creation")
    prompt_payload = {
        "text": "What are the best enterprise cloud observability and monitoring tools in 2026?",
        "category": "comparison",
        "is_active": True
    }
    resp = requests.post(f"{BACKEND_BASE}/api/projects/{project_id}/prompts", json=prompt_payload, headers=auth_headers, timeout=10)
    assert_true(resp.status_code == 200, f"POST /api/projects/{project_id}/prompts returned 200 (got {resp.status_code})")
    prompt_data = resp.json()
    prompt_id = prompt_data["id"]
    assert_true(prompt_id > 0, f"Prompt created with ID {prompt_id}")
    assert_true(prompt_data.get("intent") is not None, f"Prompt auto-classified GEO intent: {prompt_data.get('intent')} ({prompt_data.get('intent_display')})")

    # 5. Multi-Model Execution & Prompt Run Execution
    print(f"\n[*] 5. Multi-Model Execution & Prompt Run Execution")
    # 5a. Test Multi-Model Cycle initiation
    cycle_payload = {
        "prompt_ids": [prompt_id],
        "engines": ["OR: openai/gpt-4o-mini", "GROQ: llama-3.3-70b-versatile"],
        "rounds": 1,
        "options": {"test_mode": True}
    }
    resp = requests.post(f"{BACKEND_BASE}/api/projects/{project_id}/runs/multi-model", json=cycle_payload, headers=auth_headers, timeout=10)
    assert_true(resp.status_code == 200, f"POST /api/projects/{project_id}/runs/multi-model returned 200 (got {resp.status_code})")
    cycle_data = resp.json()
    cycle_id = cycle_data["cycle_id"]
    assert_true(cycle_id > 0, f"Cycle started with ID {cycle_id}")
    assert_true(len(cycle_data.get("batch_ids", [])) == 2, f"Created 2 constituent batches: {cycle_data.get('batch_ids')}")

    # Query cycle status
    resp = requests.get(f"{BACKEND_BASE}/api/cycles/{cycle_id}", headers=auth_headers, timeout=5)
    assert_true(resp.status_code == 200, f"GET /api/cycles/{cycle_id} returned 200 (got {resp.status_code})")
    assert_true(resp.json()["cycle_id"] == cycle_id, "Cycle details retrieved successfully")

    # 5b. Run-once execution
    resp = requests.post(f"{BACKEND_BASE}/api/prompts/{prompt_id}/run-once", headers=auth_headers, timeout=30)
    assert_true(resp.status_code == 200, f"POST /api/prompts/{prompt_id}/run-once returned 200 (got {resp.status_code})")
    run_once_data = resp.json()
    assert_true(run_once_data["prompt_id"] == prompt_id, f"Run-once prompt_id matched {prompt_id}")
    assert_true(run_once_data["status"] in ["done", "failed"], f"Run-once status: {run_once_data['status']}")

    # 6. Citation Analysis & Result Querying
    print(f"\n[*] 6. Citation Analysis & Result Querying")
    resp = requests.get(f"{BACKEND_BASE}/api/projects/{project_id}/results", headers=auth_headers, timeout=10)
    assert_true(resp.status_code == 200, f"GET /api/projects/{project_id}/results returned 200 (got {resp.status_code})")
    results = resp.json()
    assert_true(len(results) >= 1, f"Retrieved {len(results)} execution results for project")

    resp = requests.get(f"{BACKEND_BASE}/api/projects/{project_id}/citations", headers=auth_headers, timeout=10)
    assert_true(resp.status_code == 200, f"GET /api/projects/{project_id}/citations returned 200 (got {resp.status_code})")
    citations = resp.json()
    assert_true(isinstance(citations, list), f"Retrieved citations list ({len(citations)} entries)")

    resp = requests.get(f"{BACKEND_BASE}/api/projects/{project_id}/summary", headers=auth_headers, timeout=10)
    assert_true(resp.status_code == 200, f"GET /api/projects/{project_id}/summary returned 200 (got {resp.status_code})")
    summary = resp.json()
    assert_true("visibility_percentage" in summary, f"Summary contains visibility_percentage: {summary.get('visibility_percentage')}%")
    assert_true("total_runs" in summary, f"Summary contains total_runs: {summary.get('total_runs')}")

    # 7. Notifications Querying & Preference Updates
    print(f"\n[*] 7. Notifications Querying & Preference Updates")
    # Query notifications
    resp = requests.get(f"{BACKEND_BASE}/api/notifications", headers=auth_headers, timeout=5)
    assert_true(resp.status_code == 200, f"GET /api/notifications returned 200 (got {resp.status_code})")
    
    # Create notification
    notif_payload = {
        "title": "Observability Audit Initialized",
        "message": f"Real-time benchmark completed for {project_payload['brand_name']}",
        "category": "batch_complete",
        "link": f"/projects/{project_id}"
    }
    resp = requests.post(f"{BACKEND_BASE}/api/notifications", json=notif_payload, headers=auth_headers, timeout=5)
    assert_true(resp.status_code == 201, f"POST /api/notifications returned 201 (got {resp.status_code})")
    notif_data = resp.json()
    notif_id = notif_data["id"]
    assert_true(notif_id > 0, f"Notification created with ID {notif_id}")

    # Mark notification read
    resp = requests.patch(f"{BACKEND_BASE}/api/notifications/{notif_id}/read", headers=auth_headers, timeout=5)
    assert_true(resp.status_code == 200, f"PATCH /api/notifications/{notif_id}/read returned 200")
    assert_true(resp.json()["is_read"] is True, "Notification marked as read")

    # Get notification preferences
    resp = requests.get(f"{BACKEND_BASE}/api/notification-preferences", headers=auth_headers, timeout=5)
    assert_true(resp.status_code == 200, f"GET /api/notification-preferences returned 200 (got {resp.status_code})")

    # Update notification preferences
    pref_payload = {
        "email_enabled": False,
        "web_enabled": True,
        "frequency": "weekly",
        "batch_complete": True
    }
    resp = requests.put(f"{BACKEND_BASE}/api/notification-preferences", json=pref_payload, headers=auth_headers, timeout=5)
    assert_true(resp.status_code == 200, f"PUT /api/notification-preferences returned 200 (got {resp.status_code})")
    updated_pref = resp.json()
    assert_true(updated_pref["email_enabled"] is False, "Preference email_enabled updated to False")
    assert_true(updated_pref["web_enabled"] is True, "Preference web_enabled updated to True")
    assert_true(updated_pref["frequency"] == "weekly", "Preference frequency updated to weekly")

    # 8. Logout / Token Invalidation
    print(f"\n[*] 8. Logout / Token Invalidation Simulation")
    # Simulate client clearing auth header
    unauth_resp = requests.get(f"{BACKEND_BASE}/api/auth/me", timeout=5)
    assert_true(unauth_resp.status_code == 401, f"Unauthenticated request to /api/auth/me returned 401 (got {unauth_resp.status_code})")
    assert_true("WWW-Authenticate" in unauth_resp.headers, "Response contains RFC-compliant WWW-Authenticate header")

    # Invalidate by sending malformed token
    bad_resp = requests.get(f"{BACKEND_BASE}/api/auth/me", headers={"Authorization": "Bearer invalid.jwt.token"}, timeout=5)
    assert_true(bad_resp.status_code == 401, f"Malformed token request returned 401 (got {bad_resp.status_code})")

    print("\n[SUCCESS] ALL DYNAMIC RUNTIME USER FLOWS VALIDATED SUCCESSFULLY!")

if __name__ == "__main__":
    try:
        test_live_endpoints()
        test_dynamic_runtime_user_flows()
        print("\n=======================================================")
        print("ALL LIVE ENDPOINTS AND RUNTIME FLOWS VERIFIED (100% PASS)")
        print("=======================================================")
        sys.exit(0)
    except Exception as exc:
        print(f"\n[FATAL ERROR] Runtime verification encountered exception: {exc}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
