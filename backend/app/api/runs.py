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
from app.api.public_errors import execution_out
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
    return execution_out(res, user)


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
    return _cycle_out(cycle, batches, project_id, "Multi-model cycle initiated")


def _cycle_out(cycle, batches, project_id: int, message: str) -> schemas.MultiModelCycleOut:
    return schemas.MultiModelCycleOut(
        id=cycle.id,
        cycle_id=cycle.id,
        project_id=project_id,
        status=cycle.status,
        total_runs=cycle.total_runs,
        completed_runs=cycle.completed_runs,
        failed_runs=cycle.failed_runs,
        batch_ids=[b.id for b in batches],
        batches=[schemas.TrackingBatchOut.model_validate(b) for b in batches],
        message=message,
        created_at=cycle.created_at,
    )


def _ensure_no_active_cycle(db: Session, project: models.Project) -> None:
    active_cycle = (
        db.query(models.TrackingCycle)
        .filter(
            models.TrackingCycle.project_id == project.id,
            models.TrackingCycle.status.in_(("queued", "running")),
        )
        .first()
    )
    if active_cycle:
        raise HTTPException(
            409,
            f"Cycle #{active_cycle.id} is currently running for {project.brand_name}. Please wait for it to complete.",
        )


def failed_pairs(db: Session, project_id: int, execution_ids: list[int] | None = None) -> dict[str, list[int]]:
    """Engine -> prompts whose run failed and hasn't succeeded on that engine since."""
    E = models.PromptExecution
    q = (
        db.query(E.prompt_id, E.model, E.created_at)
        .join(models.Prompt, models.Prompt.id == E.prompt_id)
        .filter(models.Prompt.project_id == project_id, E.status == "failed", E.model.isnot(None))
    )
    if execution_ids:
        q = q.filter(E.id.in_(execution_ids))
    latest_fail: dict[tuple[int, str], object] = {}
    for prompt_id, model, created_at in q:
        key = (prompt_id, current_model(model))
        if key not in latest_fail or (created_at and created_at > latest_fail[key]):
            latest_fail[key] = created_at
    if not latest_fail:
        return {}
    done = (
        db.query(E.prompt_id, E.model, E.created_at)
        .join(models.Prompt, models.Prompt.id == E.prompt_id)
        .filter(models.Prompt.project_id == project_id, E.status == "done")
    )
    for prompt_id, model, created_at in done:
        key = (prompt_id, current_model(model or ""))
        if key in latest_fail and created_at and (latest_fail[key] is None or created_at > latest_fail[key]):
            del latest_fail[key]
    plan: dict[str, list[int]] = {}
    for prompt_id, engine in sorted(latest_fail):
        plan.setdefault(engine, []).append(prompt_id)
    return plan


@router.get("/projects/{project_id}/runs/failed-pairs")
def get_failed_pairs(project_id: int, db: Session = Depends(get_db), user: UserContext = Depends(get_current_user_optional)):
    """How many failed prompt-and-engine pairs a retry would run, per engine."""
    get_project_or_404(db, project_id, user)
    plan = failed_pairs(db, project_id)
    return {"total": sum(len(v) for v in plan.values()), "by_engine": {k: len(v) for k, v in plan.items()}}


@router.post("/projects/{project_id}/runs/retry-failed", response_model=schemas.MultiModelCycleOut)
def retry_failed(
    project_id: int,
    body: schemas.RetryFailedRequest,
    background_tasks: BackgroundTasks,
    request: Request,
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user_optional),
):
    """Runs each failed prompt again on the engine it failed on, as one cycle."""
    project = get_project_or_404(db, project_id, user)
    run_lifecycle.expire_stuck_runs(db, project_id)
    _ensure_no_active_cycle(db, project)
    plan = failed_pairs(db, project_id, body.execution_ids)
    if not plan:
        raise HTTPException(400, "There are no failed runs to retry.")
    engines = list(plan)
    user_keys = trial.authorize_tracking(
        db,
        user,
        keystore.keys_for(request, db, user),
        engines=engines,
        prompt_count=len({pid for ids in plan.values() for pid in ids}),
    )
    cycle, batches = cycles.start_cycle(
        db,
        project,
        engines=engines,
        prompt_ids=[],
        rounds=1,
        keys=user_keys,
        trial_user_id=user.user_id,
        background_tasks=background_tasks,
        prompts_by_engine=plan,
        options={"retry": "manual"},  # the owner's status email reports retries
    )
    app_cache.invalidate_prefix(f"project:{project_id}")
    return _cycle_out(cycle, batches, project_id, "Retrying failed runs")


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

