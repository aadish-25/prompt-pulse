import os
import time
import uuid
from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends, Request, Response
from sqlalchemy import text, inspect
from sqlalchemy.orm import Session
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from app.db import engine, Base, get_db
from app import models
from app.api import projects, runs, results, auth, notifications, internal, admin
from app.logger import logger
from app.trial import TrialNotConfigured

@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title="PromptPulse API", version="1.0.0", lifespan=lifespan)

# Request Logging and Profiling Middleware
class RequestLoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        req_id = str(uuid.uuid4())[:8]
        start_time = time.perf_counter()
        method = request.method
        path = request.url.path
        client_host = request.client.host if request.client else "unknown"

        logger.info(f"--> [{req_id}] {method} {path} from {client_host}")
        try:
            response: Response = await call_next(request)
            duration_ms = (time.perf_counter() - start_time) * 1000.0
            response.headers["X-Request-ID"] = req_id
            response.headers["X-Response-Time-Ms"] = f"{duration_ms:.2f}"
            logger.info(f"<-- [{req_id}] {method} {path} -> Status {response.status_code} ({duration_ms:.1f}ms)")
            return response
        except Exception as exc:
            duration_ms = (time.perf_counter() - start_time) * 1000.0
            logger.error(f"<-- [{req_id}] {method} {path} -> FAILED with {type(exc).__name__}: {exc} ({duration_ms:.1f}ms)", exc_info=True)
            raise exc

app.add_middleware(RequestLoggingMiddleware)


@app.exception_handler(TrialNotConfigured)
async def trial_not_configured(_request: Request, exc: TrialNotConfigured):
    # A free-trial call needed a trial key that isn't set; the main keys are never used instead.
    return JSONResponse(status_code=503, content={"detail": str(exc)})

# Allowed CORS origins
allowed_origins_env = os.environ.get("ALLOWED_ORIGINS", "")
if allowed_origins_env:
    origins = [o.strip() for o in allowed_origins_env.split(",") if o.strip()]
else:
    origins = [
        "http://localhost:5173",
        "http://localhost:3000",
        "http://localhost:4173",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:3000",
    ]

# The deployed frontend calls /api on its own origin, so production needs no CORS grant.
# The old default regex accepted every *.vercel.app site; previews can opt in with
# ALLOWED_ORIGIN_REGEX (e.g. r"https://prompt-pulse-[a-z0-9-]+\.vercel\.app").
origin_regex = os.environ.get("ALLOWED_ORIGIN_REGEX") or r"https?://(localhost|127\.0\.0\.1)(:\d+)?"

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_origin_regex=origin_regex,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers for both local dev (where Vite might proxy directly) and /api standard
app.include_router(auth.router, prefix="/api")
app.include_router(projects.router, prefix="/api")
app.include_router(runs.router, prefix="/api")
app.include_router(results.router, prefix="/api")
app.include_router(notifications.router, prefix="/api")
app.include_router(internal.router, prefix="/api")
app.include_router(admin.router, prefix="/api")

app.include_router(auth.router)
app.include_router(projects.router)
app.include_router(runs.router)
app.include_router(results.router)
app.include_router(notifications.router)


_db_ready = False


def init_db() -> None:
    """
    Creates missing tables and columns. Called by the server entry points (uvicorn's
    lifespan below, api/index.py on Vercel) and by the test setup, never at import time:
    importing the app used to write to whatever DATABASE_URL pointed at.
    """
    global _db_ready
    if _db_ready or not engine:
        return
    try:
        Base.metadata.create_all(engine)
        # Additive migration for installations created before project ownership was introduced.
        project_columns = {column["name"] for column in inspect(engine).get_columns("projects")}
        with engine.begin() as connection:
            if "owner_id" not in project_columns:
                connection.execute(text("ALTER TABLE projects ADD COLUMN owner_id INTEGER REFERENCES users(id)"))
            connection.execute(text("CREATE INDEX IF NOT EXISTS ix_projects_owner_id ON projects (owner_id)"))

        batch_columns = {column["name"] for column in inspect(engine).get_columns("tracking_batches")}
        with engine.begin() as connection:
            if "cycle_id" not in batch_columns:
                connection.execute(text("ALTER TABLE tracking_batches ADD COLUMN cycle_id INTEGER REFERENCES tracking_cycles(id)"))
            if "model" not in batch_columns:
                connection.execute(text("ALTER TABLE tracking_batches ADD COLUMN model VARCHAR(100)"))
            if "trial_user_id" not in batch_columns:
                connection.execute(text("ALTER TABLE tracking_batches ADD COLUMN trial_user_id INTEGER"))

        cycle_columns = {column["name"] for column in inspect(engine).get_columns("tracking_cycles")}
        user_columns = {column["name"] for column in inspect(engine).get_columns("users")}
        with engine.begin() as connection:
            if "trial_user_id" not in cycle_columns:
                connection.execute(text("ALTER TABLE tracking_cycles ADD COLUMN trial_user_id INTEGER"))
            for column in ("trial_runs_used", "trial_suggestions_used", "password_version"):
                if column not in user_columns:
                    connection.execute(text(f"ALTER TABLE users ADD COLUMN {column} INTEGER NOT NULL DEFAULT 0"))

        execution_columns = {column["name"] for column in inspect(engine).get_columns("prompt_executions")}
        settings_columns = {column["name"] for column in inspect(engine).get_columns("project_settings")}
        with engine.begin() as connection:
            if "started_at" not in execution_columns:
                connection.execute(text("ALTER TABLE prompt_executions ADD COLUMN started_at TIMESTAMP"))
            if "answered_by" not in execution_columns:
                connection.execute(text("ALTER TABLE prompt_executions ADD COLUMN answered_by VARCHAR(100)"))
            if "last_scheduled_run_at" not in settings_columns:
                connection.execute(text("ALTER TABLE project_settings ADD COLUMN last_scheduled_run_at TIMESTAMP"))
            if "schedule_status" not in settings_columns:
                connection.execute(text("ALTER TABLE project_settings ADD COLUMN schedule_status TEXT"))

        # One-off: email used to be a dead switch that defaulted to on. Real email is
        # opt-in, so nobody starts getting mail they never chose.
        with Session(engine) as session:
            if session.get(models.SystemState, "migration.email_opt_in") is None:
                session.query(models.NotificationPreference).update({"email_enabled": False})
                session.add(models.SystemState(key="migration.email_opt_in", value={}))
                session.commit()
    except Exception as e:
        logger.warning(f"Database initialization warning: {e}")
    _db_ready = True


@app.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "service": "PromptPulse API"}


@app.get("/api/health")
def health_api(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "service": "PromptPulse API"}
