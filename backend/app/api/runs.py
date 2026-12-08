from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, Query, Request
from sqlalchemy.orm import Session
from app.db import SessionLocal, get_db
from app import models, schemas
from app.config import MODEL, SUPPORTED_MODELS
from app.services.runner import execute_single_execution, execute_batch
from app.auth import (
    get_current_user_optional,
    get_byok_keys_from_request,
    UserContext,
)
from app import trial
from app.logger import logger
from app.core.cache import app_cache
from app.api.projects import get_project_or_404

router = APIRouter()


@router.get("/models", response_model=schemas.SupportedModelsOut)
def get_supported_models():
    """Returns the pool of supported AI models for the frontend dropdown."""
    return schemas.SupportedModelsOut(
        default_model=MODEL,
        supported_models=SUPPORTED_MODELS,
    )


@router.post("/prompts/{prompt_id}/run-once", response_model=schemas.PromptExecutionOut)
def run_once(
    prompt_id: int,
    request: Request,
    model: str | None = Query(None, description="Optional model override"),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user_optional),
):
    prompt = db.get(models.Prompt, prompt_id)
    if not prompt:
        raise HTTPException(404, "Prompt not found")

    project = get_project_or_404(db, prompt.project_id, user)
    engine = (model or MODEL).strip()
    user_keys = trial.authorize_tracking(
        db, user, get_byok_keys_from_request(request), engines=[engine], prompt_count=1
    )

    try:
        res = execute_single_execution(db, prompt, project, model=model, user_keys=user_keys)
    except Exception:
        if trial.is_trial(user_keys):
            trial.refund_run(db, user.user_id)
        raise
    if trial.is_trial(user_keys) and getattr(res, "status", None) == "failed":
        trial.refund_run(db, user.user_id)
    app_cache.invalidate_prefix(f"project:{prompt.project_id}")
    return res


def _run_batch_background(
    batch_id: int,
    project_id: int,
    rounds: int,
    model: str | None,
    user_keys: dict[str, str] | None = None,
):
    db = SessionLocal()
    try:
        execute_batch(db, batch_id, project_id, rounds, model=model, user_keys=user_keys)
        app_cache.invalidate_prefix(f"project:{project_id}")
    except Exception as exc:
        logger.error(f"[BATCH TASK ERROR] Batch #{batch_id}: {exc}", exc_info=True)
        try:
            batch = db.get(models.TrackingBatch, batch_id)
            if batch:
                batch.status = "failed"
                db.commit()
        except Exception:
            pass
    finally:
        try:
            batch = db.get(models.TrackingBatch, batch_id)
            # A free run where nothing succeeded (outage, missing trial key) is given back.
            if batch and batch.trial_user_id and not batch.completed_runs:
                trial.refund_run(db, batch.trial_user_id)
                batch.trial_user_id = None
                db.commit()
        except Exception as exc:
            logger.error(f"[BATCH TASK ERROR] Refund check for batch #{batch_id}: {exc}")
        db.close()


@router.post("/projects/{project_id}/runs", response_model=schemas.TrackingBatchOut)
def start_batch(
    project_id: int,
    body: schemas.TrackingBatchCreate,
    background_tasks: BackgroundTasks,
    request: Request,
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user_optional),
):
    project = get_project_or_404(db, project_id, user)

    # Guard against concurrent duplicate batches on the same project
    active_batch = (
        db.query(models.TrackingBatch)
        .filter(
            models.TrackingBatch.project_id == project_id,
            models.TrackingBatch.status.in_(("queued", "running")),
        )
        .first()
    )
    if active_batch:
        raise HTTPException(
            409,
            f"Batch #{active_batch.id} is currently running for {project.brand_name}. Please wait for it to complete.",
        )

    prompt_count = (
        db.query(models.Prompt).filter_by(project_id=project_id, active=True).count()
    )
    if prompt_count == 0:
        raise HTTPException(400, "Project has no active prompts")

    user_keys = trial.authorize_tracking(
        db,
        user,
        get_byok_keys_from_request(request),
        engines=[(body.model or MODEL).strip()],
        prompt_count=prompt_count,
        rounds=body.rounds,
    )
    total_requested_runs = prompt_count * body.rounds

    batch = models.TrackingBatch(
        project_id=project_id,
        rounds=body.rounds,
        total_runs=total_requested_runs,
        trial_user_id=user.user_id if trial.is_trial(user_keys) else None,
    )
    db.add(batch)
    db.commit()
    db.refresh(batch)

    logger.info(
        f"[START BATCH] Created Batch #{batch.id} for Project #{project_id} ({project.brand_name}) "
        f"with {total_requested_runs} runs | Free trial: {trial.is_trial(user_keys)} | User: {user.username}"
    )

    background_tasks.add_task(
        _run_batch_background,
        batch.id,
        project_id,
        body.rounds,
        body.model,
        user_keys,
    )
    return batch


@router.get("/batches/{batch_id}", response_model=schemas.TrackingBatchOut)
def get_batch(batch_id: int, db: Session = Depends(get_db), user: UserContext = Depends(get_current_user_optional)):
    batch = db.get(models.TrackingBatch, batch_id)
    if not batch:
        raise HTTPException(404, "Batch not found")
    get_project_or_404(db, batch.project_id, user)
    return batch


def _run_cycle_background(
    cycle_id: int,
    project_id: int,
    batch_specs: list[dict],
    user_keys: dict[str, str] | None = None,
    user_id: int | None = None,
):
    db = SessionLocal()
    try:
        cycle = db.get(models.TrackingCycle, cycle_id)
        if cycle:
            cycle.status = "running"
            db.commit()

        for spec in batch_specs:
            try:
                execute_batch(
                    db,
                    batch_id=spec["batch_id"],
                    project_id=project_id,
                    rounds=spec["rounds"],
                    model=spec["model"],
                    user_keys=user_keys,
                    prompt_ids=spec.get("prompt_ids"),
                )
            except Exception as batch_exc:
                logger.error(f"[CYCLE BATCH ERROR] Batch #{spec['batch_id']}: {batch_exc}", exc_info=True)

        cycle = db.get(models.TrackingCycle, cycle_id)
        if cycle:
            batches = db.query(models.TrackingBatch).filter_by(cycle_id=cycle_id).all()
            completed = sum(b.completed_runs for b in batches)
            failed = sum(b.failed_runs for b in batches)
            cycle.completed_runs = completed
            cycle.failed_runs = failed
            cycle.status = "completed" if failed == 0 or completed > 0 else "failed"
            db.commit()

            # user_id=None means "system-wide" to the notifications API, so a demo
            # cycle must not create one: every account would see it.
            if user_id:
                db.add(
                    models.Notification(
                        user_id=user_id,
                        title="Tracking cycle completed",
                        message=f"Cycle #{cycle_id}: {completed} completed, {failed} failed.",
                        category="tracking",
                    )
                )
                db.commit()

        app_cache.invalidate_prefix(f"project:{project_id}")
    except Exception as exc:
        logger.error(f"[CYCLE TASK ERROR] Cycle #{cycle_id}: {exc}", exc_info=True)
        try:
            cycle = db.get(models.TrackingCycle, cycle_id)
            if cycle:
                cycle.status = "failed"
                db.commit()
        except Exception:
            pass
    finally:
        try:
            _refund_cycle_if_nothing_succeeded(db, cycle_id)
        except Exception as exc:
            logger.error(f"[CYCLE TASK ERROR] Refund check for cycle #{cycle_id}: {exc}")
        db.close()


def _refund_cycle_if_nothing_succeeded(db: Session, cycle_id: int) -> None:
    """A free run where no answer succeeded (outage, missing trial key) is given back once."""
    cycle = db.get(models.TrackingCycle, cycle_id)
    if not cycle or not cycle.trial_user_id or cycle.status in ("queued", "running"):
        return
    completed = sum(b.completed_runs or 0 for b in db.query(models.TrackingBatch).filter_by(cycle_id=cycle_id))
    if completed == 0:
        trial.refund_run(db, cycle.trial_user_id)
        cycle.trial_user_id = None
        db.commit()


@router.post("/projects/{project_id}/runs/multi-model", response_model=schemas.MultiModelCycleOut)
def start_multi_model_cycle(
    project_id: int,
    body: schemas.MultiModelRunRequest,
    background_tasks: BackgroundTasks,
    request: Request,
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user_optional),
):
    """Executes or queues batches across multiple selected engines in a tracking cycle."""
    project = get_project_or_404(db, project_id, user)

    # Concurrency check
    active_cycle = (
        db.query(models.TrackingCycle)
        .filter(
            models.TrackingCycle.project_id == project_id,
            models.TrackingCycle.status.in_(("queued", "running")),
        )
        .first()
    )
    if active_cycle:
        raise HTTPException(
            409,
            f"Cycle #{active_cycle.id} is currently running for {project.brand_name}. Please wait for it to complete.",
        )

    # Select engines
    candidate_engines = body.engines or body.models
    engines = list(dict.fromkeys(e.strip() for e in candidate_engines if e and isinstance(e, str) and e.strip()))
    if not engines:
        engines = [MODEL]

    # Select prompts
    if body.prompt_ids:
        prompts = (
            db.query(models.Prompt)
            .filter(models.Prompt.project_id == project_id, models.Prompt.id.in_(body.prompt_ids))
            .all()
        )
        if not prompts:
            raise HTTPException(400, "No valid prompts found for the specified IDs")
    else:
        prompts = (
            db.query(models.Prompt)
            .filter_by(project_id=project_id, active=True)
            .all()
        )
        if not prompts:
            raise HTTPException(400, "Project has no active prompts")

    prompt_ids = [p.id for p in prompts]
    rounds = body.rounds
    total_requested_runs = len(prompt_ids) * len(engines) * rounds

    user_keys = trial.authorize_tracking(
        db,
        user,
        get_byok_keys_from_request(request),
        engines=engines,
        prompt_count=len(prompt_ids),
        rounds=rounds,
    )

    cycle = models.TrackingCycle(
        project_id=project_id,
        total_runs=total_requested_runs,
        engines=engines,
        options=body.options,
        status="queued",
        trial_user_id=user.user_id if trial.is_trial(user_keys) else None,
    )
    db.add(cycle)
    db.flush()

    batches = []
    for engine in engines:
        batch = models.TrackingBatch(
            project_id=project_id,
            cycle_id=cycle.id,
            model=engine,
            rounds=rounds,
            total_runs=len(prompt_ids) * rounds,
            status="queued",
        )
        db.add(batch)
        batches.append(batch)

    db.commit()
    db.refresh(cycle)
    for b in batches:
        db.refresh(b)

    batch_ids = [b.id for b in batches]
    batch_specs = [
        {
            "batch_id": b.id,
            "model": b.model,
            "rounds": rounds,
            "prompt_ids": prompt_ids,
        }
        for b in batches
    ]

    logger.info(
        f"[START MULTI-MODEL CYCLE] Created Cycle #{cycle.id} with {len(batches)} batch(es) "
        f"across engines {engines} for Project #{project_id} ({total_requested_runs} runs total)"
    )

    background_tasks.add_task(
        _run_cycle_background,
        cycle.id,
        project_id,
        batch_specs,
        user_keys,
        user.user_id,
    )

    return schemas.MultiModelCycleOut(
        id=cycle.id,
        cycle_id=cycle.id,
        project_id=project_id,
        status=cycle.status,
        total_runs=cycle.total_runs,
        completed_runs=cycle.completed_runs,
        failed_runs=cycle.failed_runs,
        batch_ids=batch_ids,
        batches=[schemas.TrackingBatchOut.model_validate(b) for b in batches],
        message="Multi-model cycle initiated",
        created_at=cycle.created_at,
    )


@router.get("/cycles/{cycle_id}", response_model=schemas.MultiModelCycleOut)
def get_cycle(
    cycle_id: int,
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user_optional),
):
    """Retrieves cycle details and current execution status across all constituent batches."""
    cycle = db.get(models.TrackingCycle, cycle_id)
    if not cycle:
        raise HTTPException(404, "Cycle not found")
    get_project_or_404(db, cycle.project_id, user)

    batches = (
        db.query(models.TrackingBatch)
        .filter_by(cycle_id=cycle_id)
        .order_by(models.TrackingBatch.id.asc())
        .all()
    )
    if batches:
        completed = sum(b.completed_runs for b in batches)
        failed = sum(b.failed_runs for b in batches)
        cycle.completed_runs = completed
        cycle.failed_runs = failed

        statuses = [b.status for b in batches]
        if all(s in ("done", "completed") for s in statuses):
            cycle.status = "completed"
        elif any(s == "running" for s in statuses):
            cycle.status = "running"
        elif any(s == "failed" for s in statuses) and all(s in ("done", "completed", "failed") for s in statuses):
            cycle.status = "completed" if completed > 0 else "failed"

        db.commit()
        db.refresh(cycle)

    return schemas.MultiModelCycleOut(
        id=cycle.id,
        cycle_id=cycle.id,
        project_id=cycle.project_id,
        status=cycle.status,
        total_runs=cycle.total_runs,
        completed_runs=cycle.completed_runs,
        failed_runs=cycle.failed_runs,
        batch_ids=[b.id for b in batches],
        batches=[schemas.TrackingBatchOut.model_validate(b) for b in batches],
        message=f"Cycle is {cycle.status}",
        created_at=cycle.created_at,
    )

