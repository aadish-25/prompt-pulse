"""Measures the tracking pipeline on the real answers in the database.

Usage (from backend/): python scripts/evaluate.py [--json out.json]

Read-only. Leaves out the fabricated demo projects (brand names starting with
"Fabricated"). "Old" answers are those made before the round-3 pipeline
(created before 2026-12-08 UTC); "new" answers are those made by the six free
engines, which only the new pipeline runs.
"""
import argparse
import json
import os
import statistics
import sys
from collections import Counter, defaultdict
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), ".env"))

import tiktoken  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.config import ENGINES  # noqa: E402
from app.db import engine  # noqa: E402
from app.services.citations import extract_cited  # noqa: E402
from app.services.llm import SNIPPET_CHARS  # noqa: E402

OLD_BEFORE = datetime(2026, 12, 8)
NEW_MODELS = {e["model"] for e in ENGINES}
# GPT-4o mini list prices (USD per token): the default engine before the switch.
PRICE_IN, PRICE_OUT = 0.15 / 1e6, 0.60 / 1e6
enc = tiktoken.get_encoding("o200k_base")


def pct(values, q):
    if not values:
        return None
    values = sorted(values)
    k = (len(values) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(values) - 1)
    return values[lo] + (values[hi] - values[lo]) * (k - lo)


def tokens(s):
    return len(enc.encode(s or "", disallowed_special=()))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json")
    args = ap.parse_args()

    with engine.connect() as c:
        answers = c.execute(text("""
            select e.id, e.model, e.status, e.answered_by, e.duration_ms, e.created_at, e.started_at,
                   e.raw_answer, e.batch_id, b.cycle_id, pr.project_id
            from prompt_executions e
            join prompts pr on pr.id = e.prompt_id
            join projects p on p.id = pr.project_id
            left join tracking_batches b on b.id = e.batch_id
            where p.brand_name not ilike 'Fabricated%'
        """)).mappings().all()
        results = defaultdict(list)
        for r in c.execute(text("select execution_id, url, title, snippet, cited from web_search_results")).mappings():
            results[r["execution_id"]].append(r)
        mentioned = {r[0] for r in c.execute(text("select distinct execution_id from brand_mentions"))}
        analysis = dict(c.execute(text("select execution_id, target_sentiment from execution_analyses")).all())
        projects = c.execute(text("select count(*) from projects where brand_name not ilike 'Fabricated%'")).scalar()

    old = [a for a in answers if a["created_at"] < OLD_BEFORE and a["model"] not in NEW_MODELS]
    new = [a for a in answers if a["model"] in NEW_MODELS]
    out = {"answers_total": len(answers), "projects": projects, "old_answers": len(old), "new_answers": len(new)}

    # 1. Latency per answer (search + answer + analysis), successful answers only.
    def latency(rows):
        d = [a["duration_ms"] / 1000 for a in rows if a["status"] == "done" and a["duration_ms"]]
        return {"n": len(d), "p50_s": pct(d, 0.5), "p95_s": pct(d, 0.95), "mean_s": statistics.fmean(d) if d else None}

    out["latency_old"] = latency(old)
    out["latency_new"] = latency([a for a in new if not a["answered_by"]])
    out["latency_new_by_engine"] = {
        label: latency([a for a in new if a["model"] == model and not a["answered_by"]])
        for label, model in ((e["name"], e["model"]) for e in ENGINES)
    }

    # 2. Reliability: answers that finished, out of answers that finished or failed.
    def reliability(rows):
        st = Counter(a["status"] for a in rows)
        done, failed = st["done"], st["failed"]
        fb = sum(1 for a in rows if a["status"] == "done" and a["answered_by"])
        return {"done": done, "failed": failed, "success_rate": done / (done + failed) if done + failed else None,
                "rescued_by_fallback": fb,
                "success_without_fallback": (done - fb) / (done + failed) if done + failed else None}

    out["reliability_old"] = reliability(old)
    out["reliability_new"] = reliability(new)

    # 3. What the final answer reads: search context tokens per answer.
    def context(rows, cut):
        per = []
        for a in rows:
            rs = results.get(a["id"])
            if a["status"] != "done" or not rs:
                continue
            body = "\n\n".join(
                f"[{i}] {r['title']}\nURL: {r['url']}\n{(r['snippet'] or '')[:cut] if cut else (r['snippet'] or '')}"
                for i, r in enumerate(rs, 1)
            )
            per.append(tokens(body))
        return {"n": len(per), "mean_tokens": statistics.fmean(per) if per else None, "p50_tokens": pct(per, 0.5)}

    out["context_old"] = context(old, None)
    out["context_new"] = context(new, SNIPPET_CHARS)
    out["results_per_answer_old"] = statistics.fmean([len(results[a["id"]]) for a in old if results.get(a["id"])] or [0])
    out["results_per_answer_new"] = statistics.fmean([len(results[a["id"]]) for a in new if results.get(a["id"])] or [0])

    # 4. Cost of the old default engine at the measured old context size.
    if out["context_old"]["mean_tokens"]:
        out_tokens = statistics.fmean([tokens(a["raw_answer"]) for a in old if a["status"] == "done" and a["raw_answer"]] or [0])
        per_answer = out["context_old"]["mean_tokens"] * PRICE_IN + out_tokens * PRICE_OUT
        out["cost_old_per_1000_answers_usd"] = per_answer * 1000
        out["cost_new_per_1000_answers_usd"] = 0.0

    # 5. Mention detection: rule-based detector against the separate AI analysis.
    pairs = [(a["id"] in mentioned, analysis[a["id"]] != "not_mentioned")
             for a in answers if a["status"] == "done" and a["id"] in analysis]
    tp = sum(1 for r, m in pairs if r and m)
    tn = sum(1 for r, m in pairs if not r and not m)
    fp = sum(1 for r, m in pairs if r and not m)
    fn = sum(1 for r, m in pairs if not r and m)
    n = len(pairs)
    po = (tp + tn) / n if n else None
    pe = (((tp + fp) * (tp + fn)) + ((fn + tn) * (fp + tn))) / (n * n) if n else None
    out["mention_agreement"] = {
        "n": n, "agreement": po, "cohen_kappa": (po - pe) / (1 - pe) if n and pe < 1 else None,
        "precision_vs_ai": tp / (tp + fp) if tp + fp else None, "recall_vs_ai": tp / (tp + fn) if tp + fn else None,
        "tp": tp, "tn": tn, "fp": fp, "fn": fn,
    }

    # 6. Citation grounding: cited numbers that point at a source the search really returned.
    cited_total = cited_valid = with_cite = graded = 0
    for a in new:
        rs = results.get(a["id"])
        if a["status"] != "done" or not rs or not a["raw_answer"]:
            continue
        graded += 1
        nums = extract_cited(a["raw_answer"])
        cited_total += len(nums)
        cited_valid += sum(1 for k in nums if 1 <= k <= len(rs))
        with_cite += bool(nums)
    out["citations_new"] = {"answers": graded, "answers_with_citation": with_cite / graded if graded else None,
                            "grounded_share": cited_valid / cited_total if cited_total else None,
                            "cited_per_answer": cited_valid / graded if graded else None}

    # 7. Parallelism: summed answer time over wall-clock time per finished cycle.
    by_cycle = defaultdict(list)
    for a in new:
        if a["cycle_id"] and a["status"] == "done" and a["duration_ms"] and a["started_at"]:
            by_cycle[a["cycle_id"]].append(a)
    speedups = []
    for rows in by_cycle.values():
        if len(rows) < 6:
            continue
        start = min(r["created_at"] for r in rows)
        end = max(r["started_at"].timestamp() + r["duration_ms"] / 1000 for r in rows)
        wall = end - start.timestamp()
        if wall > 0:
            speedups.append((sum(r["duration_ms"] for r in rows) / 1000 / wall, len(rows), wall))
    out["cycles_parallel"] = [{"speedup": round(s, 2), "answers": n_, "wall_s": round(w)} for s, n_, w in speedups]

    print(json.dumps(out, indent=2, default=str))
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(out, f, indent=2, default=str)


if __name__ == "__main__":
    main()
