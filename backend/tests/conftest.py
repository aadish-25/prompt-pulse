"""
Root test configuration: runs before any test module imports the app.

The app reads DATABASE_URL (and every provider key) from the environment, and
load_dotenv() fills in anything missing from the project's .env. Setting the values
here first means a plain `pytest backend/tests` uses a throwaway SQLite file and no
real credentials, instead of the production database and API keys from .env.
"""
import os
import tempfile

_TEST_DB = os.path.join(tempfile.mkdtemp(prefix="promptpulse-tests-"), "test.db")

_TEST_ENV = {
    "DATABASE_URL": f"sqlite:///{_TEST_DB}",
    "REDIS_URL": "",
    "UPSTASH_REDIS_REST_URL": "",
    "UPSTASH_REDIS_REST_TOKEN": "",
    "KEEP_ALIVE_URL": "",
    "ADMIN_USERNAME": "admin",
    "ADMIN_PASSWORD": "test-admin-pass-123",
    "JWT_SECRET_KEY": "test-jwt-secret-not-for-production",
    "LLM_BASE_URL": "",
    "LLM_API_KEY": "",
    # Many tests sign up and log in from the same test client; the rate-limit
    # tests lower these back down with monkeypatch.
    "SIGNUPS_PER_IP_PER_DAY": "100000",
    "LOGIN_MAX_FAILURES": "100000",
    "LOGIN_MAX_FAILURES_PER_IP": "100000",
}
for _name in (
    "OPENROUTER_API_KEY", "AGENTROUTER_API_KEY", "GROQ_API_KEY", "DEEPSEEK_API_KEY",
    "GEMINI_API_KEY", "GOOGLE_API_KEY", "TAVILY_API_KEY",
    "DEMO_OPENROUTER_API_KEY", "DEMO_GROQ_API_KEY", "DEMO_TAVILY_API_KEY", "DEMO_GEMINI_API_KEY",
):
    _TEST_ENV[_name] = ""

# Explicit overrides (e.g. a CI database) are allowed only if they are SQLite.
for _name, _value in _TEST_ENV.items():
    if _name == "DATABASE_URL" and os.environ.get("PROMPTPULSE_TEST_DATABASE_URL"):
        _value = os.environ["PROMPTPULSE_TEST_DATABASE_URL"]
    os.environ[_name] = _value

if not os.environ["DATABASE_URL"].startswith("sqlite"):
    raise RuntimeError(
        "Refusing to run tests against a non-SQLite database: "
        "tests create and delete rows freely."
    )

from app.main import init_db  # noqa: E402  (must come after the environment is set)

init_db()
