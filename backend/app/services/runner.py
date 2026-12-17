"""
Running answers.

A tracking cycle is split into one task per answer (prompt x engine x round).
The rows are created up front as "queued"; each task then runs one answer and,
if it was the last one, closes its batch and cycle. Because every task is short
and independent, they can run in a thread on a long-lived server or one HTTP
request each through a queue (core/queue.py) on serverless hosts, whose
functions are stopped soon after replying.
"""
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import update
from sqlalchemy.orm import Session

from app import models, trial
from app.config import MODEL
from app.core.cache import app_cache
from app.core.model_health import excluding
from app.db import SessionLocal
from app.logger import log_span, logger
from app.services.extraction import ExtractionResult, analyze_answer, find_target_mentions
from app.services.llm import run_prompt
from app.services import parallelism, rivals, visibility_score

IN_PROGRESS = ("queued", "running")
# A "running" answer older than this was abandoned (its worker died) and may be retried.
RETRY_RUNNING_AFTER = timedelta(minutes=10)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


# ── One answer ─────────────────────────────────────────────────────────────────

def _other_engines(db: Session, execution: models.PromptExecution) -> list[str]:
    """The other engines in this answer's tracking cycle. A backup model must not be
    one of them, so two engines in one run are never the same model."""
    from app.config import current_model

    try:
        batch = db.get(models.TrackingBatch, execution.batch_id) if execution.batch_id else None
        cycle = db.get(models.TrackingCycle, batch.cycle_id) if batch is not None and batch.cycle_id else None
    except Exception as exc:  # noqa: BLE001 - never fail an answer over this
        logger.warning(f"[RUNNER] Couldn't read the cycle of answer #{execution.id}: {exc}")
        return []
    if cycle is None:
        return []
    own = current_model(execution.model or "")
    return [e for e in (cycle.engines or []) if current_model(e) != own]


def perform(db: Session, execution: models.PromptExecution, prompt: models.Prompt, project: models.Project, user_keys=None) -> models.PromptExecution:
    """Asks the engine, analyses the answer and stores everything on `execution`."""
    model = execution.model
    start = time.time()
    with log_span("single_execution", execution_id=execution.id, prompt=prompt.text[:40]):
        try:
            with excluding(_other_engines(db, execution)):
                result = run_prompt(prompt.text, model=model, user_keys=user_keys)
            mentions = find_target_mentions(result.answer, project.brand_name, project.aliases)
            try:
                analysis = analyze_answer(result.answer, project.brand_name, model=model, user_keys=user_keys)
            except Exception as exc:  # noqa: BLE001 - the answer itself is still good
                # The written answer and its mentions are kept; only the sentiment
                # and competitor list are missing, and say so.
                logger.warning(f"[ANALYSIS FAILED] Execution #{execution.id}: {type(exc).__name__}: {str(exc)[:200]}")
                analysis = ExtractionResult(
                    other_brands=[],
                    target_sentiment="neutral" if mentions else "not_mentioned",
                    target_remark="Sentiment couldn't be read for this answer.",
                )

            execution.raw_answer = result.answer
            execution.model = result.model or model
            execution.answered_by = result.answered_by
            execution.duration_ms = int((time.time() - start) * 1000)
            execution.status = "done"
            execution.error = None
            execution.search_queries = [models.SearchQuery(query=q) for q in result.queries]
            execution.web_search_results = [
                models.WebSearchResult(
                    url=s.url, domain=s.domain, title=s.title, snippet=s.content, cited=s.cited, raw_response=s.raw_response
                )
                for s in result.sources
            ]
            execution.brand_mentions = [models.BrandMention(sentence=m.sentence, matched_as=m.matched_as) for m in mentions]
            execution.analysis = models.ExecutionAnalysis(
                other_brands=analysis.other_brands,
                target_sentiment=analysis.target_sentiment,
                target_remark=analysis.target_remark,
            )
        except Exception as e:
            logger.error(f"[EXECUTION FAILED] Prompt #{prompt.id}: {e}", exc_info=True)
            db.rollback()
            db.expire_all()
            execution = db.get(models.PromptExecution, execution.id)
            if execution:
                execution.status = "failed"
                execution.error = str(e)
                execution.duration_ms = int((time.time() - start) * 1000)

        db.commit()
        db.refresh(execution)
        return execution


def execute_single_execution(
    db: Session,
    prompt: models.Prompt,
    project: models.Project,
    round_num: int = 1,
    batch_id: int | None = None,
    model: str | None = None,
    user_keys: dict[str, str] | None = None,
) -> models.PromptExecution:
    """Runs one answer right now, in this request (used by "re-run this prompt")."""
    # The engine is recorded up front so failed answers still show (and filter by) it.
    execution = models.PromptExecution(
        prompt_id=prompt.id, round=round_num, batch_id=batch_id, status="running", model=(model or MODEL), started_at=_utcnow()
    )
    db.add(execution)
    db.commit()
    return perform(db, execution, prompt, project, user_keys)


# ── Planning a batch ───────────────────────────────────────────────────────────

def plan_batch(db: Session, batch: models.TrackingBatch, prompt_ids: list[int], rounds: int) -> list[int]:
    """Creates the batch's answers as queued rows and returns their ids (not committed)."""
    rows = [
        models.PromptExecution(prompt_id=pid, round=r, batch_id=batch.id, status="queued", model=batch.model or MODEL)
        for r in range(1, rounds + 1)
        for pid in prompt_ids
    ]
    db.add_all(rows)
    db.flush()
    return [row.id for row in rows]


# ── Running a queued answer ────────────────────────────────────────────────────

def _claim(db: Session, execution_id: int) -> bool:
    """Marks a queued (or abandoned) answer as running. False if another worker has it or it's finished.

    One conditional UPDATE, so a task delivered twice runs once.
    """
    now = _utcnow()
    result = db.execute(
        update(models.PromptExecution)
        .where(
            models.PromptExecution.id == execution_id,
            (models.PromptExecution.status == "queued")
            | (
                (models.PromptExecution.status == "running")
                & (models.PromptExecution.started_at < now - RETRY_RUNNING_AFTER)
            ),
        )
        .values(status="running", started_at=now)
        .execution_options(synchronize_session=False)
    )
    db.commit()
    return result.rowcount == 1


def run_answer(execution_id: int, user_keys=None) -> str:
    """Runs one queued answer and closes its batch/cycle if it was the last. Safe to call twice.

    Returns "done", "failed" or "skipped".
    """
    db = SessionLocal()
    try:
        if not _claim(db, execution_id):
            return "skipped"
        execution = db.get(models.PromptExecution, execution_id)
        prompt = db.get(models.Prompt, execution.prompt_id) if execution else None
        project = db.get(models.Project, prompt.project_id) if prompt else None
        batch = db.get(models.TrackingBatch, execution.batch_id) if execution and execution.batch_id else None
        if batch is not None and batch.status == "queued":
            batch.status = "running"
        if batch is not None and batch.cycle_id:
            db.execute(
                update(models.TrackingCycle)
                .where(models.TrackingCycle.id == batch.cycle_id, models.TrackingCycle.status == "queued")
                .values(status="running")
            )
        db.commit()

        if not prompt or not project:
            execution.status = "failed"
            execution.error = "The prompt or project was deleted before this answer ran."
            db.commit()
        else:
            execution = perform(db, execution, prompt, project, user_keys)

        status = execution.status if execution else "failed"
        if execution and execution.batch_id:
            _count(db, execution.batch_id, done=status == "done")
            close_batch_if_finished(db, execution.batch_id)
        return status
    except Exception as exc:
        logger.error(f"[ANSWER TASK ERROR] Execution #{execution_id}: {exc}", exc_info=True)
        return "failed"
    finally:
        db.close()


def run_inline(execution_ids: list[int], user_keys=None, lanes: list[list[int]] | None = None) -> None:
    """Runs answers in this process (local development, long-running servers).

    `lanes` (one id list per engine) lets engines run side by side when
    PARALLEL_ENGINES is ON; see services/parallelism.py."""
    schedule = parallelism.plan(execution_ids, lanes)
    parallelism.run(schedule, lambda eid: run_answer(eid, user_keys))


# ── Closing batches and cycles ─────────────────────────────────────────────────

def _count(db: Session, batch_id: int, done: bool) -> None:
    column = models.TrackingBatch.completed_runs if done else models.TrackingBatch.failed_runs
    db.execute(update(models.TrackingBatch).where(models.TrackingBatch.id == batch_id).values({column: column + 1}))
    db.commit()


def close_batch_if_finished(db: Session, batch_id: int) -> None:
    batch = db.get(models.TrackingBatch, batch_id)
    if batch is None:
        return
    db.refresh(batch)
    if (batch.completed_runs or 0) + (batch.failed_runs or 0) < (batch.total_runs or 0):
        return
    # Only the task that flips the status does the closing work.
    flipped = db.execute(
        update(models.TrackingBatch)
        .where(models.TrackingBatch.id == batch_id, models.TrackingBatch.status.in_(IN_PROGRESS))
        .values(status="done")
    ).rowcount
    db.commit()
    if not flipped:
        return
    db.refresh(batch)
    logger.info(f"[BATCH DONE] Batch #{batch_id}: {batch.completed_runs} done, {batch.failed_runs} failed")
    if batch.cycle_id:
        close_cycle_if_finished(db, batch.cycle_id)
    else:
        app_cache.invalidate_prefix(f"project:{batch.project_id}")
        if batch.trial_user_id and not batch.completed_runs:
            trial.refund_run(db, batch.trial_user_id)
            batch.trial_user_id = None
            db.commit()


def close_cycle_if_finished(db: Session, cycle_id: int) -> None:
    from app.services import run_lifecycle

    batches = db.query(models.TrackingBatch).filter_by(cycle_id=cycle_id).all()
    for b in batches:
        db.refresh(b)
    if any(b.status in IN_PROGRESS for b in batches):
        return
    completed = sum(b.completed_runs or 0 for b in batches)
    failed = sum(b.failed_runs or 0 for b in batches)
    final = "completed" if completed > 0 or failed == 0 else "failed"
    flipped = db.execute(
        update(models.TrackingCycle)
        .where(models.TrackingCycle.id == cycle_id, models.TrackingCycle.status.in_(IN_PROGRESS))
        .values(status=final, completed_runs=completed, failed_runs=failed)
    ).rowcount
    db.commit()
    if not flipped:
        return
    cycle = db.get(models.TrackingCycle, cycle_id)
    db.refresh(cycle)
    app_cache.invalidate_prefix(f"project:{cycle.project_id}")
    project = db.get(models.Project, cycle.project_id)
    run_lifecycle.notify_cycle_finished(db, cycle, project.owner_id if project else None)
    db.commit()
    if project and cycle.completed_runs:
        # New rival names get grouped once, after the run, not per answer.
        if rivals.refresh_learned_groups(db, project):
            app_cache.invalidate_prefix(f"project:{project.id}")
        visibility_score.notify_overtakes(db, project)
    if cycle.trial_user_id and completed == 0:
        trial.refund_run(db, cycle.trial_user_id)
        cycle.trial_user_id = None
        db.commit()
    logger.info(f"[CYCLE DONE] Cycle #{cycle_id}: {final} ({completed} done, {failed} failed)")
