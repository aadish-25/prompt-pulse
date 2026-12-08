"""Runs one tracking cycle for a project on every engine, in this process.

Usage (from backend/): python scripts/run_cycle_now.py <project_id>
Uses the server keys, like a run started by the administrator. Prints the
outcome per engine when it finishes.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv  # noqa: E402

load_dotenv(os.path.join(os.path.dirname(__file__), "..", "..", ".env"))
os.environ.pop("PUBLIC_API_URL", None)  # run here, not through the queue

from app import models  # noqa: E402
from app.config import SUPPORTED_MODELS  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.services import cycles  # noqa: E402


class _RunNow:
    def add_task(self, fn, *args, **kwargs):
        fn(*args, **kwargs)


def main(project_id: int) -> None:
    db = SessionLocal()
    project = db.get(models.Project, project_id)
    prompt_ids = [p.id for p in db.query(models.Prompt).filter_by(project_id=project_id, active=True)]
    cycle, _ = cycles.start_cycle(
        db, project, engines=list(SUPPORTED_MODELS), prompt_ids=prompt_ids, rounds=1,
        keys={}, trial_user_id=None, background_tasks=_RunNow(), options={"source": "script"},
    )
    db.expire_all()
    rows = (
        db.query(models.PromptExecution.model, models.PromptExecution.status, models.PromptExecution.answered_by,
                 models.PromptExecution.duration_ms)
        .join(models.TrackingBatch, models.TrackingBatch.id == models.PromptExecution.batch_id)
        .filter(models.TrackingBatch.cycle_id == cycle.id)
        .all()
    )
    print(f"Cycle #{cycle.id}: {len(rows)} answers")
    for model in SUPPORTED_MODELS:
        mine = [r for r in rows if r.model == model]
        done = [r for r in mine if r.status == "done"]
        own = [r for r in done if not r.answered_by]
        secs = sorted((r.duration_ms or 0) / 1000 for r in done)
        median = secs[len(secs) // 2] if secs else 0
        print(f"  {model:45} done {len(done)}/{len(mine)}  by the engine itself {len(own)}  median {median:.1f}s")
    db.close()


if __name__ == "__main__":
    main(int(sys.argv[1]))
