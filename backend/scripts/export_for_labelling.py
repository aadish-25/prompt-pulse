"""Exports real answers from the database into the labelling sheet.

Usage (from backend/):
    python scripts/export_for_labelling.py                    # 100 answers -> ../eval/labelled/answers.csv
    python scripts/export_for_labelling.py --limit 120 --project 15 --seed 7
    python scripts/export_for_labelling.py --out other.csv

Read-only: nothing is written to the database. Leaves out the fabricated demo
projects (brand names starting with "Fabricated"), and by default every answer the
AI judge already graded (eval/judge-cache.json), so the sheet is a held-out set:
the earlier 100% mention precision was measured on the answers that exposed the
bug, and this checks it on answers the fix never saw. Picks answers evenly across
engines and prompts, with a fixed seed so the same command gives the same sheet.

The pred_* columns hold what the pipeline stored for each answer. The gold_*
columns are left blank for a person to fill in; see eval/labelled/README.md.
It refuses to overwrite an existing sheet (labels are slow to make) unless --force.
"""
import argparse
import csv
import json
import os
import random
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), ".env"))

from sqlalchemy import text  # noqa: E402

from app.config import ENGINES  # noqa: E402
from app.db import engine  # noqa: E402
from evals.labelled import COLUMNS, DEFAULT_FILE  # noqa: E402

ENGINE_NAMES = {e["model"]: e["name"] for e in ENGINES}
JUDGE_CACHE = os.path.join(os.path.dirname(DEFAULT_FILE), os.pardir, "judge-cache.json")


def judged_ids() -> set[int]:
    """Execution ids the LLM-judge mention eval (scripts/eval_mentions.py) already used."""
    if not os.path.exists(JUDGE_CACHE):
        return set()
    with open(JUDGE_CACHE, encoding="utf-8") as f:
        return {int(k) for k in json.load(f)}


def _aliases(value) -> list[str]:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return [value] if value else []
    return [str(a) for a in (value or [])]


def pick(rows: list, limit: int, seed: int) -> list:
    """Round-robin across engines, so no engine dominates. Within an engine, one
    answer per prompt comes first; repeats of a prompt are used only after that."""
    rng = random.Random(seed)
    by_engine = defaultdict(list)
    for r in rows:
        by_engine[r.model or "unknown"].append(r)
    queues = []
    for model in sorted(by_engine):
        group = by_engine[model]
        rng.shuffle(group)
        first, repeats, seen = [], [], set()
        for r in group:
            (repeats if r.prompt_id in seen else first).append(r)
            seen.add(r.prompt_id)
        queues.append(first + repeats)
    picked = []
    while len(picked) < limit and any(queues):
        for q in queues:
            if q and len(picked) < limit:
                picked.append(q.pop(0))
    return sorted(picked, key=lambda r: r.id)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=DEFAULT_FILE)
    ap.add_argument("--limit", type=int, default=100)
    ap.add_argument("--project", type=int, help="only this project id")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--force", action="store_true", help="overwrite an existing sheet")
    ap.add_argument("--include-judged", action="store_true",
                    help="also allow answers the AI-judge eval already graded (not a held-out set then)")
    args = ap.parse_args()

    if os.path.exists(args.out) and not args.force:
        sys.exit(f"{args.out} already exists. Pass --force to overwrite it (any labels in it will be lost).")

    sql = """
        select e.id, e.model, e.raw_answer, p.id as prompt_id, p.text as prompt, pj.id as project_id,
               pj.brand_name, pj.aliases, a.other_brands, a.target_sentiment
        from prompt_executions e
        join prompts p on p.id = e.prompt_id
        join projects pj on pj.id = p.project_id
        left join execution_analyses a on a.execution_id = e.id
        where e.status = 'done' and e.raw_answer is not null and e.raw_answer <> ''
          and pj.brand_name not like 'Fabricated%'
    """
    params = {}
    if args.project:
        sql += " and pj.id = :pid"
        params["pid"] = args.project
    with engine.connect() as c:
        rows = c.execute(text(sql), params).all()
    excluded = 0
    if not args.include_judged:
        used = judged_ids()
        kept = [r for r in rows if r.id not in used]
        excluded = len(rows) - len(kept)
        rows = kept
    if not rows:
        sys.exit("No real answers found" + (f" ({excluded} left out as already judged)." if excluded else "."))

    picked = pick(rows, args.limit, args.seed)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", newline="", encoding="utf-8-sig") as f:  # BOM so Excel reads UTF-8
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        for r in picked:
            other = r.other_brands
            if isinstance(other, str):
                other = json.loads(other or "[]")
            w.writerow({
                "id": f"E{r.id}",
                "sample": "no",
                "execution_id": r.id,
                "project_id": r.project_id,
                "engine": ENGINE_NAMES.get(r.model, r.model or ""),
                "prompt": r.prompt,
                "target_brand": r.brand_name,
                "aliases": "; ".join(_aliases(r.aliases)),
                "answer": r.raw_answer,
                # "-" = analysed, no competitors found; blank = never analysed.
                "pred_competitors": ("; ".join(other) or "-") if r.target_sentiment is not None else "",
                "pred_sentiment": r.target_sentiment or "",
            })
    engines = defaultdict(int)
    for r in picked:
        engines[ENGINE_NAMES.get(r.model, r.model)] += 1
    print(f"Wrote {len(picked)} of {len(rows)} real answers to {args.out}")
    if excluded:
        print(f"Left out {excluded} answers the AI-judge eval already graded (held-out set).")
    if len(picked) < args.limit:
        print(f"Only {len(picked)} eligible answers: run another cycle first for a full {args.limit}.")
    print("Per engine: " + ", ".join(f"{k} {v}" for k, v in sorted(engines.items())))


if __name__ == "__main__":
    main()
