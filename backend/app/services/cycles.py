"""Starting tracking cycles, shared by the Run button and the scheduler."""
from sqlalchemy.orm import Session

from app import models, trial
from app.core import queue
from app.logger import logger
from app.services import runner


def start_cycle(
    db: Session,
    project: models.Project,
    *,
    engines: list[str],
    prompt_ids: list[int],
    rounds: int,
    keys,
    trial_user_id: int | None,
    background_tasks,
    options: dict | None = None,
    prompts_by_engine: dict[str, list[int]] | None = None,
) -> tuple[models.TrackingCycle, list[models.TrackingBatch]]:
    """Creates the cycle, one batch per engine and every answer as a queued row, then dispatches them.

    prompts_by_engine sends each engine its own prompts (retrying failed runs); otherwise
    every engine gets every prompt in prompt_ids.
    """
    plan = prompts_by_engine or {engine: prompt_ids for engine in engines}
    engines = list(plan)
    cycle = models.TrackingCycle(
        project_id=project.id,
        total_runs=sum(len(ids) for ids in plan.values()) * rounds,
        engines=engines,
        options=options or {},
        status="queued",
        trial_user_id=trial_user_id if trial.is_trial(keys) else None,
    )
    db.add(cycle)
    db.flush()

    batches, execution_ids, lanes = [], [], []
    for engine in engines:
        batch = models.TrackingBatch(
            project_id=project.id,
            cycle_id=cycle.id,
            model=engine,
            rounds=rounds,
            total_runs=len(plan[engine]) * rounds,
            status="queued",
        )
        db.add(batch)
        db.flush()
        batches.append(batch)
        batch_ids = runner.plan_batch(db, batch, plan[engine], rounds)
        execution_ids += batch_ids
        lanes.append(batch_ids)  # one lane per engine, for PARALLEL_ENGINES=ON
    db.commit()
    db.refresh(cycle)
    for b in batches:
        db.refresh(b)

    used = queue.dispatch(execution_ids, keys, background_tasks, group=f"cycle-{cycle.id}", lanes=lanes)
    logger.info(
        f"[START CYCLE] Cycle #{cycle.id} for project #{project.id}: {len(execution_ids)} answers on "
        f"{engines} via {used} | free trial: {trial.is_trial(keys)}"
    )
    return cycle, batches
