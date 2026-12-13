"""
Scheduled tracking runs.

Something outside the app calls POST /api/internal/cron/tick every few minutes
(a QStash schedule by default; Vercel Cron, GitHub Actions or cron-job.org work
too). Each tick closes stuck runs and starts every scheduled cycle that is due.
Ticks are idempotent: a slot is claimed with a conditional UPDATE, so overlapping
or repeated ticks start a cycle once.

Scheduled runs never use the free trial: they run on the owner's saved keys
(only engines those keys cover), or the server keys for the administrator.
"""
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import HTTPException
from sqlalchemy import update
from sqlalchemy.orm import Session

from app import models
from app.config import current_model
from app.auth import ADMIN_USERNAME, provider_for_model
from app.logger import logger
from app.services import cycles, keystore, run_lifecycle, status_report
from app.trial import Credentials

FREQUENCIES = {"daily": 1, "weekly": 7, "monthly": 30}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def is_admin_user(user: models.User | None) -> bool:
    return bool(user and user.role == "admin" and user.username == ADMIN_USERNAME)


# ── Validating what the settings form saves ────────────────────────────────────

def normalize(schedule: dict) -> dict:
    """Cleans a schedule from the settings form; raises 422 on bad values."""
    schedule = dict(schedule or {})
    frequency = schedule.get("frequency") or "manual"
    if frequency != "manual" and frequency not in FREQUENCIES:
        raise HTTPException(422, "Frequency must be manual, daily, weekly or monthly")
    tz = schedule.get("timezone") or "UTC"
    try:
        ZoneInfo(tz)
    except (ZoneInfoNotFoundError, ValueError):
        raise HTTPException(422, f"Unknown time zone: {tz}")
    at = schedule.get("time") or "09:00"
    try:
        datetime.strptime(at, "%H:%M")
    except ValueError:
        raise HTTPException(422, "Time must look like 09:00")
    return {**schedule, "frequency": frequency, "enabled": frequency != "manual", "timezone": tz, "time": at}


def runnable_engines(db: Session, owner: models.User | None, engines: list[str]) -> tuple[list[str], Credentials | None, str]:
    """Which engines a scheduled run can use, the keys to run them with, and why not if none."""
    if is_admin_user(owner):
        return engines, Credentials(), ""
    keys = keystore.saved_keys(db, owner.id if owner else None)
    if "tavily" not in keys:
        return [], None, "Save a Tavily key in My Profile: scheduled runs search the web with your own key."
    usable = [e for e in engines if provider_for_model(e) in keys]
    if not usable:
        return [], None, "Save a key in My Profile for at least one of this project's default engines."
    return usable, Credentials(keys, trial=False), ""


# ── When a schedule is due ─────────────────────────────────────────────────────

def due_slot(schedule: dict, last_run: datetime | None, now: datetime) -> datetime | None:
    """The UTC time of the slot that is due now, or None. `last_run` and `now` are naive UTC."""
    if not schedule.get("enabled") or schedule.get("frequency") not in FREQUENCIES:
        return None
    tz = ZoneInfo(schedule.get("timezone") or "UTC")
    hour, minute = (int(x) for x in (schedule.get("time") or "09:00").split(":"))
    now_local = now.replace(tzinfo=timezone.utc).astimezone(tz)
    slot_local = datetime.combine(now_local.date(), time(hour, minute), tzinfo=tz)
    if now_local < slot_local:
        slot_local -= timedelta(days=1)
    slot = slot_local.astimezone(timezone.utc).replace(tzinfo=None)
    if last_run is None:
        return slot
    # At most one run per interval: the last one must be before this slot minus (interval - 1) days.
    # A schedule saved just before its slot still runs, since the save only sets the baseline.
    gap = timedelta(days=FREQUENCIES[schedule["frequency"]] - 1)
    return slot if last_run < slot - gap else None


# ── The tick ───────────────────────────────────────────────────────────────────

def _claim(db: Session, settings: models.ProjectSettings, previous, now: datetime) -> bool:
    condition = (
        models.ProjectSettings.last_scheduled_run_at.is_(None)
        if previous is None
        else models.ProjectSettings.last_scheduled_run_at == previous
    )
    claimed = db.execute(
        update(models.ProjectSettings)
        .where(models.ProjectSettings.project_id == settings.project_id, condition)
        .values(last_scheduled_run_at=now)
        .execution_options(synchronize_session=False)
    ).rowcount
    db.commit()
    return claimed == 1


def _set_status(db: Session, settings: models.ProjectSettings, owner_id: int | None, status: str, failed: bool) -> None:
    changed = settings.schedule_status != status
    settings.schedule_status = status
    if failed and changed:
        # Tell the owner once per new problem, not every day.
        run_lifecycle.notify(db, owner_id, failed=True, title="Scheduled run skipped", message=status)
    db.commit()


def run_due_schedules(db: Session, background_tasks, now: datetime | None = None) -> dict:
    now = now or _utcnow()
    started, skipped = [], []
    rows = (
        db.query(models.ProjectSettings)
        .filter(models.ProjectSettings.schedule.isnot(None))
        .all()
    )
    for settings in rows:
        schedule = settings.schedule or {}
        try:
            slot = due_slot(schedule, settings.last_scheduled_run_at, now)
        except Exception as exc:
            logger.warning(f"[SCHEDULE] Project #{settings.project_id} has an unreadable schedule: {exc}")
            continue
        if slot is None:
            continue
        if not _claim(db, settings, settings.last_scheduled_run_at, now):
            continue  # another tick took it

        project = db.get(models.Project, settings.project_id)
        if project is None:
            continue
        owner = db.get(models.User, project.owner_id) if project.owner_id else None
        busy = (
            db.query(models.TrackingCycle)
            .filter(models.TrackingCycle.project_id == project.id, models.TrackingCycle.status.in_(("queued", "running")))
            .first()
        )
        if busy:
            _set_status(db, settings, project.owner_id, f"Skipped {slot:%Y-%m-%d %H:%M} UTC: cycle #{busy.id} was still running.", failed=False)
            skipped.append(project.id)
            continue
        engines, keys, reason = runnable_engines(db, owner, [current_model(m) for m in (settings.models or [])])
        prompt_ids = [p.id for p in db.query(models.Prompt).filter_by(project_id=project.id, active=True)]
        if not prompt_ids:
            reason = "This project has no active prompts."
        if reason:
            _set_status(db, settings, project.owner_id, f"Scheduled run skipped: {reason}", failed=True)
            skipped.append(project.id)
            continue

        cycle, _ = cycles.start_cycle(
            db, project, engines=engines, prompt_ids=prompt_ids, rounds=1, keys=keys,
            trial_user_id=None, background_tasks=background_tasks, options={"scheduled": True},
        )
        _set_status(db, settings, project.owner_id, f"Started cycle #{cycle.id} at {now:%Y-%m-%d %H:%M} UTC.", failed=False)
        started.append(cycle.id)
    return {"started_cycles": started, "skipped_projects": skipped}


def sweep_stuck(db: Session) -> int:
    project_ids = {
        pid
        for (pid,) in db.query(models.TrackingCycle.project_id).filter(models.TrackingCycle.status.in_(("queued", "running"))).distinct()
    } | {
        pid
        for (pid,) in db.query(models.TrackingBatch.project_id).filter(models.TrackingBatch.status.in_(("queued", "running"))).distinct()
    }
    return sum(run_lifecycle.expire_stuck_runs(db, pid) for pid in project_ids)


def record_tick(db: Session, summary: dict) -> None:
    state = db.get(models.SystemState, "cron")
    if state is None:
        state = models.SystemState(key="cron", value={})
        db.add(state)
    state.value = {**summary, "last_tick_at": _utcnow().isoformat(timespec="seconds") + "Z"}
    db.commit()


def tick(db: Session, background_tasks) -> dict:
    summary = {"stuck_closed": sweep_stuck(db)}
    summary.update(run_due_schedules(db, background_tasks))
    # Side jobs must never stop the tick from being recorded.
    try:
        summary["auto_retry_cycles"] = status_report.auto_retry_failed(db, background_tasks)
    except Exception as exc:
        db.rollback()
        logger.error(f"[AUTO-RETRY] failed: {exc}")
    try:
        summary["status_email_sent"] = status_report.maybe_send(db)
    except Exception as exc:
        db.rollback()
        logger.error(f"[STATUS-EMAIL] failed: {exc}")
    record_tick(db, summary)
    logger.info(f"[CRON] {summary}")
    return summary


def last_tick(db: Session) -> dict | None:
    state = db.get(models.SystemState, "cron")
    return dict(state.value) if state and state.value else None
