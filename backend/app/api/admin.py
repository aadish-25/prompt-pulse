"""Feature switches for the UI, and the administrator's usage overview."""
import os
import time
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app import models, trial
from app.auth import UserContext, require_admin_user
from app.core import email, queue, secrets_box
from app.db import get_db
from app.services import scheduler

router = APIRouter(tags=["admin"])


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _cron_status(db: Session) -> dict:
    last = scheduler.last_tick(db)
    at = last.get("last_tick_at") if last else None
    minutes = None
    if at:
        minutes = int((_utcnow() - datetime.fromisoformat(at.rstrip("Z"))).total_seconds() // 60)
    return {"last_tick_at": at, "minutes_since_tick": minutes, "healthy": minutes is not None and minutes <= 30, "last_result": last}


@router.get("/config")
def public_config(db: Session = Depends(get_db)):
    """Which optional features this deployment has switched on (no secrets)."""
    return {
        "email_enabled": email.is_configured(),
        "password_reset_enabled": email.is_configured(),
        "key_storage_enabled": secrets_box.is_configured(),
        "queue_mode": queue.mode(),
        "schedules_running": _cron_status(db)["healthy"],
    }


# Every status an answer can have. Success is stored as "done".
ANSWER_STATUSES = ("done", "failed", "queued", "running")


@router.get("/admin/users")
def admin_users(
    page: int = Query(1, ge=1),
    size: int = Query(25, ge=1, le=100),
    q: str = Query("", max_length=80),
    db: Session = Depends(get_db),
    _admin: UserContext = Depends(require_admin_user),
):
    """One page of accounts, newest first, with their usage."""
    E = models.PromptExecution
    query = db.query(models.User)
    term = q.strip()
    if term:
        like = f"%{term}%"
        query = query.filter(or_(models.User.username.ilike(like), models.User.email.ilike(like)))
    total = query.count()
    users = query.order_by(models.User.created_at.desc(), models.User.id.desc()).offset((page - 1) * size).limit(size).all()
    ids = [u.id for u in users]

    projects, answers, saved = {}, {}, {}
    if ids:
        projects = dict(
            db.query(models.Project.owner_id, func.count(models.Project.id))
            .filter(models.Project.owner_id.in_(ids))
            .group_by(models.Project.owner_id)
            .all()
        )
        answers = dict(
            db.query(models.Project.owner_id, func.count(E.id))
            .join(models.Prompt, models.Prompt.project_id == models.Project.id)
            .join(E, E.prompt_id == models.Prompt.id)
            .filter(models.Project.owner_id.in_(ids))
            .group_by(models.Project.owner_id)
            .all()
        )
        for user_id, provider in db.query(models.UserApiKey.user_id, models.UserApiKey.provider).filter(models.UserApiKey.user_id.in_(ids)):
            saved.setdefault(user_id, []).append(provider)

    return {
        "page": page,
        "size": size,
        "total": total,
        "pages": max(1, -(-total // size)),
        "items": [
            {
                "id": u.id,
                "username": u.username,
                "email": u.email,
                "role": u.role,
                "created_at": u.created_at,
                "trial_runs_used": u.trial_runs_used or 0,
                "projects": projects.get(u.id, 0),
                "answers": answers.get(u.id, 0),
                "saved_keys": sorted(saved.get(u.id, [])),
            }
            for u in users
        ],
    }


@router.get("/admin/usage")
def admin_usage(db: Session = Depends(get_db), _admin: UserContext = Depends(require_admin_user)):
    now = _utcnow()
    since = {"24h": now - timedelta(hours=24), "7d": now - timedelta(days=7), "30d": now - timedelta(days=30)}
    E = models.PromptExecution

    def tally(start) -> dict:
        raw = dict(db.query(E.status, func.count(E.id)).filter(E.created_at >= start).group_by(E.status).all())
        counts = {status: int(raw.pop(status, 0)) for status in ANSWER_STATUSES}
        counts["other"] = int(sum(raw.values()))
        counts["total"] = sum(counts.values())
        return counts

    answers = {label: tally(start) for label, start in since.items()}
    by_model = dict(
        db.query(E.model, func.count(E.id)).filter(E.created_at >= since["30d"]).group_by(E.model).order_by(func.count(E.id).desc()).all()
    )

    total_users = db.query(func.count(models.User.id)).scalar() or 0
    new_users = db.query(func.count(models.User.id)).filter(models.User.created_at >= since["7d"]).scalar() or 0

    def configured(name: str) -> bool:
        return bool(os.environ.get(name, "").strip())

    return {
        "users": {
            "total": total_users,
            "new_7d": new_users,
            "trial_runs_used": db.query(func.coalesce(func.sum(models.User.trial_runs_used), 0)).scalar(),
        },
        "projects": db.query(func.count(models.Project.id)).scalar() or 0,
        "answers": answers,
        "answers_by_engine_30d": {(m or "unknown"): n for m, n in by_model.items()},
        "cycles_running": db.query(func.count(models.TrackingCycle.id)).filter(models.TrackingCycle.status.in_(("queued", "running"))).scalar(),
        "system": {
            "queue_mode": queue.mode(),
            "cron": _cron_status(db),
            "email": email.is_configured(),
            "key_storage": secrets_box.is_configured(),
            "trial": {"runs": trial.TRIAL_RUNS, "prompts_per_run": trial.TRIAL_PROMPTS_PER_RUN, "engines": trial.available_trial_models()},
            "keys": {
                "server": {p: configured(v) for p, v in (("openrouter", "OPENROUTER_API_KEY"), ("groq", "GROQ_API_KEY"), ("gemini", "GEMINI_API_KEY"), ("deepseek", "DEEPSEEK_API_KEY"), ("tavily", "TAVILY_API_KEY"))},
                "trial": {p: configured(v) for p, v in (("openrouter", "DEMO_OPENROUTER_API_KEY"), ("groq", "DEMO_GROQ_API_KEY"), ("gemini", "DEMO_GEMINI_API_KEY"), ("tavily", "DEMO_TAVILY_API_KEY"))},
            },
        },
    }


# ── Observability ──────────────────────────────────────────────────────────────
# Reliability and speed of real answers over a time range. The fabricated demo
# project is left out, so every number here comes from real engine calls.

OBSERVABILITY_RANGES = {"24h": timedelta(hours=24), "7d": timedelta(days=7), "30d": timedelta(days=30), "90d": timedelta(days=90)}
_RATE_LIMIT_MARKERS = ("429", "402", "rate limit", "rate-limit", "ratelimit", "too many requests", "quota")


def percentile(values: list[int], pct: float) -> int | None:
    """Nearest-rank percentile (the value at or below which pct% of values fall)."""
    if not values:
        return None
    ordered = sorted(values)
    rank = max(1, -(-len(ordered) * pct // 100))  # ceil(n * pct / 100)
    return int(ordered[int(rank) - 1])


def is_rate_limit_error(error: str | None) -> bool:
    text = (error or "").lower()
    return any(marker in text for marker in _RATE_LIMIT_MARKERS)


def _rate(part: int, whole: int) -> float | None:
    return round(part / whole * 100, 1) if whole else None


def _summarise(rows: list) -> dict:
    """Counts, success rate, latency percentiles and fallback share for answer rows
    of (status, duration_ms, answered_by, error)."""
    done = [r for r in rows if r.status == "done"]
    failed = [r for r in rows if r.status == "failed"]
    finished = len(done) + len(failed)
    fallback = sum(1 for r in done if r.answered_by)
    limited_failed = sum(1 for r in failed if is_rate_limit_error(r.error))
    rate_limited = fallback + limited_failed
    latencies = [r.duration_ms for r in done if r.duration_ms is not None]
    return {
        "answers": finished,
        "done": len(done),
        "failed": len(failed),
        "in_progress": sum(1 for r in rows if r.status in ("queued", "running")),
        "success_rate_pct": _rate(len(done), finished),
        "latency_ms": {
            "p50": percentile(latencies, 50),
            "p95": percentile(latencies, 95),
            "mean": int(sum(latencies) / len(latencies)) if latencies else None,
            "samples": len(latencies),
        },
        # An engine hit a rate limit (429/402) on this answer: either a free fallback
        # answered it, or it failed with a rate-limit error.
        "rate_limited": rate_limited,
        "rate_limited_pct": _rate(rate_limited, finished),
        "fallback_answers": fallback,
        "fallback_share_pct": _rate(fallback, len(done)),
        "rate_limit_failures": limited_failed,
        # Of the answers that hit a rate limit, how many failover still answered.
        "failover_recovery_pct": _rate(fallback, rate_limited),
    }


@router.get("/admin/observability")
def admin_observability(
    window: str = Query("7d", alias="range", pattern="^(24h|7d|30d|90d|all)$"),
    db: Session = Depends(get_db),
    _admin: UserContext = Depends(require_admin_user),
):
    """Answer latency, success rate, rate-limit failover and cache hit rate."""
    from app.config import DEMO_PROJECT_NAME
    from app.core.cache import app_cache

    now = _utcnow()
    start = now - OBSERVABILITY_RANGES[window] if window in OBSERVABILITY_RANGES else None
    E = models.PromptExecution
    query = (
        db.query(E.status, E.duration_ms, E.answered_by, E.error, E.model, E.created_at)
        .join(models.Prompt, models.Prompt.id == E.prompt_id)
        .join(models.Project, models.Project.id == models.Prompt.project_id)
        .filter(models.Project.brand_name != DEMO_PROJECT_NAME)
    )
    if start is not None:
        query = query.filter(E.created_at >= start)
    rows = query.all()

    by_engine: dict[str, list] = {}
    by_day: dict[str, list] = {}
    for r in rows:
        by_engine.setdefault(r.model or "unknown", []).append(r)
        if r.created_at:
            by_day.setdefault(r.created_at.date().isoformat(), []).append(r)

    engines = [{"model": model, **_summarise(group)} for model, group in by_engine.items()]
    engines.sort(key=lambda e: -e["answers"])
    days = [{"date": day, **_summarise(by_day[day])} for day in sorted(by_day)]

    cooling = 0
    for key, value in db.query(models.SystemState.key, models.SystemState.value).filter(models.SystemState.key.like("cd:%")):
        try:
            if float((value or {}).get("until") or 0) > time.time():
                cooling += 1
        except (TypeError, ValueError, AttributeError):
            continue

    try:
        cache = app_cache.stats()
    except Exception:  # a broken cache must not hide the rest
        cache = None

    return {
        "range": window,
        "since": start.isoformat() + "Z" if start else None,
        "until": now.isoformat() + "Z",
        "excludes": [DEMO_PROJECT_NAME],
        "totals": _summarise(rows),
        "by_engine": engines,
        "by_day": days,
        "cooldowns_active": cooling,
        "cache": cache,
    }
