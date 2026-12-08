from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, Query, Request
from sqlalchemy.orm import Session
from app.db import SessionLocal, get_db
from app import models, schemas
from app.config import MODEL, SUPPORTED_MODELS, current_model
from app.services.runner import execute_single_execution
from app.services import cycles, runner
from app.core import queue
from app.auth import (
    get_current_user_optional,
    get_byok_keys_from_request,
    UserContext,
)
from app import trial
from app.services import keystore
from app.services import run_lifecycle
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
    engine = current_model((model or MODEL).strip())
    user_keys = trial.authorize_tracking(
        db, user, keystore.keys_for(request, db, user), engines=[engine], prompt_count=1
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
    run_lifecycle.expire_stuck_runs(db, project_id)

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
        keystore.keys_for(request, db, user),
        engines=[current_model((body.model or MODEL).strip())],
        prompt_count=prompt_count,
        rounds=body.rounds,
    )
    total_requested_runs = prompt_count * body.rounds

    engine = current_model((body.model or MODEL).strip())
    batch = models.TrackingBatch(
        project_id=project_id,
        model=engine,
        rounds=body.rounds,
        total_runs=total_requested_runs,
        status="queued",
        trial_user_id=user.user_id if trial.is_trial(user_keys) else None,
    )
    db.add(batch)
    db.flush()
    prompt_ids = [p.id for p in db.query(models.Prompt).filter_by(project_id=project_id, active=True)]
    execution_ids = runner.plan_batch(db, batch, prompt_ids, body.rounds)
    db.commit()
    db.refresh(batch)

    logger.info(
        f"[START BATCH] Created Batch #{batch.id} for Project #{project_id} ({project.brand_name}) "
        f"with {total_requested_runs} runs | Free trial: {trial.is_trial(user_keys)} | User: {user.username}"
    )

    queue.dispatch(execution_ids, user_keys, background_tasks, group=f"batch-{batch.id}")
    return batch


@router.get("/batches/{batch_id}", response_model=schemas.TrackingBatchOut)
def get_batch(batch_id: int, db: Session = Depends(get_db), user: UserContext = Depends(get_current_user_optional)):
    batch = db.get(models.TrackingBatch, batch_id)
    if not batch:
        raise HTTPException(404, "Batch not found")
    get_project_or_404(db, batch.project_id, user)
    if run_lifecycle.expire_stuck_runs(db, batch.project_id):
        db.refresh(batch)
    return batch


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
    run_lifecycle.expire_stuck_runs(db, project_id)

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
    engines = list(dict.fromkeys(current_model(e.strip()) for e in candidate_engines if e and isinstance(e, str) and e.strip()))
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
        keystore.keys_for(request, db, user),
        engines=engines,
        prompt_count=len(prompt_ids),
        rounds=rounds,
    )

    cycle, batches = cycles.start_cycle(
        db,
        project,
        engines=engines,
        prompt_ids=prompt_ids,
        rounds=rounds,
        keys=user_keys,
        trial_user_id=user.user_id,
        background_tasks=background_tasks,
        options=body.options,
    )
    batch_ids = [b.id for b in batches]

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
    if run_lifecycle.expire_stuck_runs(db, cycle.project_id):
        db.refresh(cycle)

    batches = (
        db.query(models.TrackingBatch)
        .filter_by(cycle_id=cycle_id)
        .order_by(models.TrackingBatch.id.asc())
        .all()
    )
    # Read-only: the status is set by whichever answer finishes last (services/runner.py).
    # Changing it here raced with that and skipped its notification and refund.
    if batches and cycle.status in ("queued", "running"):
        cycle.completed_runs = sum(b.completed_runs or 0 for b in batches)
        cycle.failed_runs = sum(b.failed_runs or 0 for b in batches)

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

