"""Benchmarks one tracking cycle run one answer at a time against the same cycle run in parallel.

Usage (from backend/):
    python scripts/metrics/bench_cycle.py <project_id> [--workers 3] [--engines ChatGPT,Gemini] [--prompts 3]

What it does:
  1. Starts a cycle on the project (its active prompts x the chosen engines, 1 round)
     and runs every answer in this process, one at a time. Times the whole cycle.
  2. Starts a second, identical cycle and runs it with --workers answers at once
     (default 3, the same as QSTASH_PARALLELISM in production). Times it.
  3. Prints both wall-clock times, the speed-up, and the success count of each run.

It makes REAL calls with the server keys from .env (like scripts/run_cycle_now.py)
and stores the answers in the project, like any other cycle. Free engines rate-limit,
so keep the cycle small (the default is 3 prompts) and don't run it twice in a row:
a rate limit in one run but not the other makes the comparison unfair. The order is
sequential first, so any rate limit it triggers hurts the parallel run, not the other way.

Use a real project, never the fabricated demo project.
"""
import argparse
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from dotenv import load_dotenv  # noqa: E402

load_dotenv(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".env"))
os.environ.pop("PUBLIC_API_URL", None)  # run answers here, not through the queue

from app import models  # noqa: E402
from app.config import ENGINES  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.services import cycles, runner  # noqa: E402


class _Capture:
    """Stands in for FastAPI's BackgroundTasks: keeps the answer ids instead of running them."""

    def __init__(self):
        self.ids: list[int] = []
        self.keys = None

    def add_task(self, fn, execution_ids, keys=None, *args, **kwargs):
        self.ids = list(execution_ids)
        self.keys = keys


def run_cycle(project_id: int, engines: list[str], prompt_ids: list[int], workers: int, label: str) -> dict:
    db = SessionLocal()
    try:
        project = db.get(models.Project, project_id)
        capture = _Capture()
        cycle, _ = cycles.start_cycle(
            db, project, engines=engines, prompt_ids=prompt_ids, rounds=1, keys={},
            trial_user_id=None, background_tasks=capture, options={"source": f"benchmark-{label}"},
        )
        cycle_id = cycle.id
    finally:
        db.close()

    start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        statuses = list(pool.map(lambda eid: runner.run_answer(eid, capture.keys), capture.ids))
    wall = time.perf_counter() - start

    db = SessionLocal()
    try:
        rows = (
            db.query(models.PromptExecution.status, models.PromptExecution.duration_ms, models.PromptExecution.answered_by)
            .filter(models.PromptExecution.id.in_(capture.ids))
            .all()
        )
    finally:
        db.close()
    summed = sum((r.duration_ms or 0) for r in rows) / 1000
    return {
        "label": label,
        "cycle_id": cycle_id,
        "workers": workers,
        "answers": len(rows),
        "done": statuses.count("done"),
        "failed": statuses.count("failed"),
        "rescued_by_failover": sum(1 for r in rows if r.status == "done" and r.answered_by),
        "wall_s": round(wall, 1),
        "summed_answer_s": round(summed, 1),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project_id", type=int)
    ap.add_argument("--workers", type=int, default=3, help="answers at once in the parallel run (default 3)")
    ap.add_argument("--engines", default="", help="comma-separated engine names (default: all six)")
    ap.add_argument("--prompts", type=int, default=3, help="how many of the project's active prompts to use (default 3)")
    ap.add_argument("--json", help="also write the result to this file")
    args = ap.parse_args()

    by_name = {e["name"].lower(): e["model"] for e in ENGINES}
    if args.engines:
        unknown = [n for n in args.engines.split(",") if n.strip().lower() not in by_name]
        if unknown:
            sys.exit(f"Unknown engine(s): {unknown}. Choose from: {[e['name'] for e in ENGINES]}")
        engines = [by_name[n.strip().lower()] for n in args.engines.split(",")]
    else:
        engines = [e["model"] for e in ENGINES]

    db = SessionLocal()
    try:
        project = db.get(models.Project, args.project_id)
        if project is None:
            sys.exit(f"No project #{args.project_id}.")
        if project.brand_name.lower().startswith("fabricated"):
            sys.exit("That is the fabricated demo project; benchmark a real one.")
        prompt_ids = [
            p.id for p in db.query(models.Prompt).filter_by(project_id=args.project_id, active=True).order_by(models.Prompt.id)
        ][: args.prompts]
    finally:
        db.close()
    if not prompt_ids:
        sys.exit("The project has no active prompts.")

    print(f"Project #{args.project_id}: {len(prompt_ids)} prompts x {len(engines)} engines = {len(prompt_ids) * len(engines)} answers per run")
    seq = run_cycle(args.project_id, engines, prompt_ids, 1, "sequential")
    print(f"  sequential: {seq['wall_s']}s wall, {seq['done']}/{seq['answers']} done")
    par = run_cycle(args.project_id, engines, prompt_ids, args.workers, f"parallel-{args.workers}")
    print(f"  parallel x{args.workers}: {par['wall_s']}s wall, {par['done']}/{par['answers']} done")

    result = {"sequential": seq, "parallel": par,
              "speedup": round(seq["wall_s"] / par["wall_s"], 2) if par["wall_s"] else None,
              "comparable": seq["done"] == seq["answers"] and par["done"] == par["answers"]}
    print(json.dumps(result, indent=2))
    if not result["comparable"]:
        print("Warning: some answers failed, so the two runs did different work. Treat the speed-up as rough.")
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(result, f, indent=2)


if __name__ == "__main__":
    main()
