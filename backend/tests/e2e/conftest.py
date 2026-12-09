"""
Pytest configuration and shared fixtures for PromptPulse E2E Test Suite.
Provides isolated in-memory SQLite database, FastAPI TestClient, cache clearing,
and deterministic service mocks for offline/hermetic test execution.
"""
import uuid
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app as fastapi_app
from app.db import Base, get_db
import app.db
import app.api.runs
from app.core.cache import app_cache
from app.services.llm import PromptResult, LLMSource
from app.services.extraction import ExtractionResult
from app.services.variants import PromptVariant, IntentCategory
from app.services.multi_llm import MultiLLMComparisonReport, ModelEvaluationResult


# ── Hermetic In-Memory SQLite Engine ──────────────────────────────────────────
# StaticPool ensures that all connections (even across threads / background tasks)
# access the exact same in-memory database instance.
TEST_DATABASE_URL = "sqlite:///:memory:"

test_engine = create_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


@pytest.fixture(scope="session", autouse=True)
def setup_test_database():
    """Initializes the database schema once for the test session."""
    Base.metadata.create_all(bind=test_engine)
    yield
    Base.metadata.drop_all(bind=test_engine)


@pytest.fixture(autouse=True)
def isolate_test_state(monkeypatch):
    """
    Cleans database state, patches SessionLocal, and invalidates in-memory cache
    before every individual test run to ensure strict isolation.
    """
    # Override get_db dependency in FastAPI app
    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    fastapi_app.dependency_overrides[get_db] = override_get_db

    # Patch SessionLocal across modules so background tasks write to test_engine
    monkeypatch.setattr(app.db, "SessionLocal", TestingSessionLocal)
    monkeypatch.setattr(app.db, "engine", test_engine)
    monkeypatch.setattr(app.api.runs, "SessionLocal", TestingSessionLocal)
    monkeypatch.setattr("app.services.runner.SessionLocal", TestingSessionLocal)
    monkeypatch.setattr("app.api.internal.SessionLocal", TestingSessionLocal)

    from app.core import ratelimit
    ratelimit.reset_all()

    # Invalidate and reset application cache
    app_cache.invalidate_prefix("")
    if hasattr(app_cache, "_cache"):
        app_cache._cache.clear()

    # Re-create fresh tables or clean them
    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)

    yield

    fastapi_app.dependency_overrides.clear()
    app_cache.invalidate_prefix("")
    if hasattr(app_cache, "_cache"):
        app_cache._cache.clear()


@pytest.fixture
def client():
    """Provides a fresh FastAPI TestClient."""
    return TestClient(fastapi_app)


@pytest.fixture
def test_db():
    """Provides a direct SQLAlchemy session to the test database."""
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


# ── Shared Helper Fixtures & Builders ─────────────────────────────────────────

@pytest.fixture
def user_factory(client):
    """Factory fixture to register and return a unique user with auth headers."""
    def _create_user(
        username: str | None = None,
        email: str | None = None,
        password: str = "P@ssword2026!Secure",
    ):
        suffix = uuid.uuid4().hex[:8]
        uname = username or f"user_{suffix}"
        uemail = email or f"{uname}@promptpulse-test.io"

        res = client.post("/api/auth/register", json={
            "username": uname,
            "email": uemail,
            "password": password,
        })
        assert res.status_code == 200, f"User registration failed: {res.text}"
        data = res.json()
        token = data["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        return {
            "id": data["user"]["id"],
            "username": uname,
            "email": uemail,
            "password": password,
            "token": token,
            "headers": headers,
            "user": data["user"],
        }
    return _create_user


@pytest.fixture
def admin_headers():
    """Returns headers authenticated as administrator."""
    from app.auth import ADMIN_USERNAME, ADMIN_PASSWORD, create_access_token
    token = create_access_token({"sub": ADMIN_USERNAME, "role": "admin"})
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def demo_headers():
    """A token from the removed shared demo account; the API must reject it."""
    from app.auth import create_access_token
    token = create_access_token({"sub": "demo", "role": "demo"})
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def project_factory(client):
    """Factory fixture to create a project for a given user."""
    def _create_project(
        headers: dict,
        brand_name: str = "PulseMetrics",
        domains: list[str] | None = None,
        aliases: list[str] | None = None,
        competitors: list[str] | None = None,
    ):
        payload = {
            "brand_name": brand_name,
            "domain": domains or ["pulsemetrics.io", "app.pulsemetrics.io"],
            "aliases": aliases or ["PulseMetrics", "Pulse"],
            "competitors": competitors or ["CompetitorX", "BrandY"],
        }
        res = client.post("/api/projects", json=payload, headers=headers)
        assert res.status_code == 200, f"Project creation failed: {res.text}"
        return res.json()
    return _create_project


# ── Deterministic Mock Fixtures ───────────────────────────────────────────────

@pytest.fixture
def mock_external_ai(monkeypatch):
    """
    Mocks external LLM and web search calls so tests execute in milliseconds
    without hitting third-party APIs while fully exercising DB persistence,
    mention extraction, analysis storage, and summary metrics.
    """
    def _fake_run_prompt(prompt_text: str, model: str | None = None, user_keys: dict | None = None):
        return PromptResult(
            answer=(
                f"For the query '{prompt_text}', top tools include PulseMetrics [1] and CompetitorX [2]. "
                "PulseMetrics offers comprehensive AI visibility tracking and competitor displacement monitoring."
            ),
            queries=[f"best tools for {prompt_text}", f"{prompt_text} alternative"],
            sources=[
                LLMSource(
                    title="PulseMetrics Official Site",
                    url="https://pulsemetrics.io/features",
                    domain="pulsemetrics.io",
                    content="PulseMetrics AI visibility engine and brand tracking.",
                    cited=True,
                ),
                LLMSource(
                    title="CompetitorX Review",
                    url="https://competitorx.com/overview",
                    domain="competitorx.com",
                    content="CompetitorX is an alternative monitoring tool.",
                    cited=False,
                ),
                LLMSource(
                    title="Software Review Blog",
                    url="https://techreview.org/top-tools",
                    domain="techreview.org",
                    content="Comparing PulseMetrics and CompetitorX.",
                    cited=True,
                ),
            ],
            model=model or "OR: nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
            forced_min_searches=False,
        )

    def _fake_analyze_answer(answer: str, target_brand: str, model: str | None = None, user_keys: dict | None = None):
        return ExtractionResult(
            other_brands=["CompetitorX"],
            target_sentiment="positive",
            target_remark=f"{target_brand} was highlighted as a top choice.",
        )

    def _fake_generate_prompt_variants(**kwargs):
        brand = kwargs.get("brand_name", "TestBrand")
        return [
            PromptVariant(
                text=f"What is the best alternative to {brand} for enterprise?",
                intent_category=IntentCategory.CORE_NEED,
                rationale="Enterprise buyers evaluating core product alternatives.",
            ),
            PromptVariant(
                text=f"How does {brand} compare to CompetitorX pricing?",
                intent_category=IntentCategory.COMPETITOR_CONQUEST,
                rationale="Direct competitor price and feature comparison.",
            ),
            PromptVariant(
                text=f"Is {brand} worth the cost in 2026?",
                intent_category=IntentCategory.TRANSACTION_BUDGET,
                rationale="Budget and ROI evaluation before final purchase.",
            ),
        ]

    def _fake_compare_prompt_across_models(prompt_text, brand_name, aliases=None, prompt_id=None, user_keys=None, models=None):
        return MultiLLMComparisonReport(
            prompt_id=prompt_id,
            prompt_text=prompt_text,
            brand_name=brand_name,
            models_evaluated=4,
            models_mentioning_brand=3,
            visibility_score_pct=75.0,
            evaluations=[
                ModelEvaluationResult(
                    model_id="OR: nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
                    display_name="OpenAI GPT-4o Mini",
                    provider="OpenAI",
                    mentioned=True,
                    rank=1,
                    sentiment="positive",
                    summary="Recommended as primary solution.",
                    full_response=f"Top choice is {brand_name}.",
                    citations=["https://pulsemetrics.io"],
                    latency_ms=120.5,
                ),
                ModelEvaluationResult(
                    model_id="OR: google/gemini-2.5-flash",
                    display_name="Google Gemini 2.5 Flash",
                    provider="Google",
                    mentioned=True,
                    rank=2,
                    sentiment="neutral",
                    summary="Mentioned among alternatives.",
                    full_response=f"Alternatives include {brand_name} and CompetitorX.",
                    citations=["https://techreview.org"],
                    latency_ms=95.2,
                ),
                ModelEvaluationResult(
                    model_id="GM: gemini-flash-lite-latest",
                    display_name="Llama 3.3 70B Instruct",
                    provider="Meta",
                    mentioned=True,
                    rank=1,
                    sentiment="positive",
                    summary="Featured favorably.",
                    full_response=f"{brand_name} excels in speed.",
                    citations=[],
                    latency_ms=88.0,
                ),
                ModelEvaluationResult(
                    model_id="GROQ: openai/gpt-oss-120b",
                    display_name="Groq Llama 3.3 70B",
                    provider="Groq",
                    mentioned=False,
                    rank=None,
                    sentiment="not_mentioned",
                    summary="Brand was omitted in this output.",
                    full_response="Only generic tools were listed.",
                    citations=[],
                    latency_ms=45.1,
                ),
            ],
        )

    monkeypatch.setattr("app.services.runner.run_prompt", _fake_run_prompt)
    monkeypatch.setattr("app.services.runner.analyze_answer", _fake_analyze_answer)
    monkeypatch.setattr("app.api.projects.generate_prompt_variants", _fake_generate_prompt_variants)
    monkeypatch.setattr("app.api.results.compare_prompt_across_models", _fake_compare_prompt_across_models)
