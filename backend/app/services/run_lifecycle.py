"""
What happens around a tracking run: telling the owner how it went (respecting
their notification settings) and closing out runs the server stopped mid-way.

Why runs get stuck: a cycle runs in a background task after the API has replied.
On serverless hosts (Vercel) the function can be frozen or killed soon after
that reply, so the task never finishes and the cycle stays "running" forever,
which also blocks every new cycle on the project. Each answer gets a row when it
starts, so a cycle with no new answer for STUCK_AFTER_MINUTES is not coming back.
"""
import logging
import os
from datetime import datetime, timedelta, timezone

from sqlalchemy import func
from sqlalchemy.orm import Session

from app import models, trial

logger = logging.getLogger(__name__)

IN_PROGRESS = ("queued", "running")
STOPPED_ERROR = "Stopped before it finished: the server ended this run. Start a new run to try again."


def _stuck_after() -> timedelta:
    try:
        minutes = int(os.getenv("STUCK_AFTER_MINUTES", "20"))
    except ValueError:
        minutes = 20
    return timedelta(minutes=max(minutes, 1))


def _utcnow() -> datetime:
    # Columns are naive and filled by the database's now(), which is UTC on SQLite and on hosted Postgres.
    return datetime.now(timezone.utc).replace(tzinfo=None)


# ── Notifications ──────────────────────────────────────────────────────────────

def notify(db: Session, user_id: int | None, *, failed: bool, title: str, message: str) -> bool:
    """Adds an in-app notification unless the user turned it off. Returns whether one was added.

    user_id=None means "everyone" to the notifications API, so it is never used here.
    """
    if not user_id:
        return False
    prefs = db.query(models.NotificationPreference).filter_by(user_id=user_id).first()
    if prefs is not None:
        wanted = prefs.batch_failed if failed else prefs.batch_complete
        if not prefs.web_enabled or not wanted:
            return False
    db.add(models.Notification(user_id=user_id, title=title, message=message, category="tracking"))
    return True


def notify_cycle_finished(db: Session, cycle: models.TrackingCycle, user_id: int | None) -> None:
    completed, failed = cycle.completed_runs or 0, cycle.failed_runs or 0
    if cycle.status == "failed":
        notify(db, user_id, failed=True, title="Tracking cycle failed",
               message=f"Cycle #{cycle.id}: no answers came back ({failed} failed).")
    else:
        notify(db, user_id, failed=failed > 0, title="Tracking cycle completed",
               message=f"Cycle #{cycle.id}: {completed} completed, {failed} failed.")


# ── Stuck runs ─────────────────────────────────────────────────────────────────

def _last_activity(db: Session, started_at, batch_ids: list[int]):
    latest = None
    if batch_ids:
        latest = (
            db.query(func.max(models.PromptExecution.created_at))
            .filter(models.PromptExecution.batch_id.in_(batch_ids))
            .scalar()
        )
    stamps = [s for s in (started_at, latest) if s is not None]
    return max(stamps) if stamps else None


def _close_batches(db: Session, batches: list[models.TrackingBatch]) -> None:
    ids = [b.id for b in batches]
    if ids:
        (
            db.query(models.PromptExecution)
            .filter(models.PromptExecution.batch_id.in_(ids), models.PromptExecution.status.notin_(("done", "failed")))
            .update({"status": "failed", "error": STOPPED_ERROR}, synchronize_session=False)
        )
    for b in batches:
        if b.status in IN_PROGRESS:
            b.status = "failed"
            # Answers that never ran count as failed, so the totals add up.
            b.failed_runs = max(b.failed_runs or 0, (b.total_runs or 0) - (b.completed_runs or 0))


def expire_stuck_runs(db: Session, project_id: int) -> int:
    """Marks this project's cycles and batches that stopped making progress as failed,
    refunds free runs that produced nothing, and tells the owner. Returns how many it closed."""
    cutoff = _utcnow() - _stuck_after()
    closed = 0

    cycles = (
        db.query(models.TrackingCycle)
        .filter(models.TrackingCycle.project_id == project_id, models.TrackingCycle.status.in_(IN_PROGRESS))
        .all()
    )
    for cycle in cycles:
        batches = db.query(models.TrackingBatch).filter_by(cycle_id=cycle.id).all()
        last = _last_activity(db, cycle.created_at, [b.id for b in batches])
        if last is None or last >= cutoff:
            continue
        _close_batches(db, batches)
        db.flush()
        cycle.completed_runs = sum(b.completed_runs or 0 for b in batches)
        cycle.failed_runs = sum(b.failed_runs or 0 for b in batches)
        cycle.status = "completed" if cycle.completed_runs else "failed"
        if cycle.trial_user_id and not cycle.completed_runs:
            trial.refund_run(db, cycle.trial_user_id)
            cycle.trial_user_id = None
        project = db.get(models.Project, project_id)
        notify(db, project.owner_id if project else None, failed=True, title="Tracking cycle stopped",
               message=f"Cycle #{cycle.id} stopped before it finished: {cycle.completed_runs} of {cycle.total_runs} answers came back.")
        logger.warning(f"[STUCK] Closed cycle #{cycle.id} (project #{project_id}); last activity {last}")
        closed += 1

    batches = (
        db.query(models.TrackingBatch)
        .filter(
            models.TrackingBatch.project_id == project_id,
            models.TrackingBatch.cycle_id.is_(None),
            models.TrackingBatch.status.in_(IN_PROGRESS),
        )
        .all()
    )
    for batch in batches:
        last = _last_activity(db, None, [batch.id])
        # Batches have no created_at; one that never started an answer counts from the
        # newest answer of the project as a stand-in, so it isn't closed immediately.
        if last is None:
            last = (
                db.query(func.max(models.PromptExecution.created_at))
                .join(models.Prompt, models.Prompt.id == models.PromptExecution.prompt_id)
                .filter(models.Prompt.project_id == project_id)
                .scalar()
            )
        if last is None or last >= cutoff:
            continue
        _close_batches(db, [batch])
        if batch.trial_user_id and not batch.completed_runs:
            trial.refund_run(db, batch.trial_user_id)
            batch.trial_user_id = None
        logger.warning(f"[STUCK] Closed batch #{batch.id} (project #{project_id}); last activity {last}")
        closed += 1

    if closed:
        db.commit()
    return closed
