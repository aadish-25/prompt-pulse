"""Scores the analysis pipeline against a hand-labelled set of real answers.

Usage (from backend/):
    python -m evals.labelled                          # ../eval/labelled/answers.csv
    python -m evals.labelled path/to/file.csv --json out.json
    python -m evals.labelled ../eval/labelled/samples.csv --include-samples
    python -m evals.labelled --live                   # re-run the LLM analysis instead of stored output
    python -m evals.labelled --min target_mention.precision=0.95   # fail (exit 1) below a floor

What it measures, each only on the rows where that gold column is filled in:
  * target_mention  - does the rule-based detector (find_target_mentions) find the
                      tracked brand? Binary precision / recall / F1.
  * competitors     - the competitor brands the LLM analysis listed, against the
                      hand-labelled list. Micro precision / recall / F1.
  * sentiment       - the LLM's sentiment toward the tracked brand. Accuracy, macro-F1.
  * intent          - the regex intent classifier (classify_prompt_intent), once per
                      distinct prompt. Accuracy, macro-F1, and how many prompts a
                      regex rule decided versus the "no rule matched" default.

The rule-based parts (target_mention, intent) run live and need no keys. Competitors
and sentiment use the pipeline's stored output (pred_* columns, filled in by
scripts/export_for_labelling.py), or a fresh LLM call with --live.

Rows marked sample=yes are made-up examples of the format. They are skipped unless
--include-samples is passed, so they never leak into a reported number.
"""
import argparse
import csv
import json
import os
import re
import sys

from evals.metrics import binary_report, multiclass_report, set_report, wilson

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_FILE = os.path.join(REPO_ROOT, "eval", "labelled", "answers.csv")

COLUMNS = [
    "id", "sample", "execution_id", "project_id", "engine", "prompt", "target_brand", "aliases", "answer",
    "pred_competitors", "pred_sentiment",
    "gold_target_mentioned", "gold_competitors", "gold_sentiment", "gold_intent", "notes",
]
SENTIMENTS = ["positive", "neutral", "negative", "not_mentioned"]
INTENTS = ["core_need", "criteria", "competitor", "persona", "transaction"]
YES = {"yes", "y", "true", "1"}
NO = {"no", "n", "false", "0"}


class LabelError(ValueError):
    pass


def _bool(value: str, field: str, row_id: str) -> bool | None:
    v = (value or "").strip().lower()
    if not v:
        return None
    if v in YES:
        return True
    if v in NO:
        return False
    raise LabelError(f"row {row_id}: {field} must be yes or no, got {value!r}")


def _choice(value: str, allowed: list[str], field: str, row_id: str) -> str | None:
    v = (value or "").strip().lower().replace(" ", "_").replace("-", "_")
    if not v:
        return None
    if v not in allowed:
        raise LabelError(f"row {row_id}: {field} must be one of {', '.join(allowed)}, got {value!r}")
    return v


def _list(value: str) -> list[str]:
    return [x.strip() for x in (value or "").split(";") if x.strip()]


def _pred_list(value: str) -> list[str] | None:
    """Blank = no stored prediction; "-" = the pipeline found no competitors."""
    v = (value or "").strip()
    if not v:
        return None
    return [] if v.lower() in {"-", "none"} else _list(v)


def norm_brand(name: str) -> str:
    """'The Odin Project' == 'Odin Project', 'freeCodeCamp.org' == 'FreeCodeCamp'."""
    s = name.strip().lower()
    s = re.sub(r"^https?://", "", s)
    s = re.sub(r"^www\.", "", s)
    s = re.sub(r"\.(com|org|net|io|dev|ai|co|app|edu)(/.*)?$", "", s)
    s = re.sub(r"^the\s+", "", s)
    return re.sub(r"[^a-z0-9]+", "", s)


def gold_groups(value: str) -> list[set[str]]:
    """'Udemy; CS50 | Harvard CS50' -> [{'udemy'}, {'cs50', 'harvardcs50'}]."""
    groups = []
    for item in _list(value):
        group = {norm_brand(alt) for alt in item.split("|") if norm_brand(alt)}
        if group:
            groups.append(group)
    return groups


def load(path: str, include_samples: bool = False) -> tuple[list[dict], int]:
    """Read and validate the CSV. Returns (rows, skipped sample rows)."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        missing = [c for c in ("id", "prompt", "target_brand", "answer") if c not in (reader.fieldnames or [])]
        if missing:
            raise LabelError(f"{path}: missing column(s) {', '.join(missing)}")
        raw = list(reader)

    rows, skipped, seen = [], 0, set()
    for r in raw:
        rid = (r.get("id") or "").strip()
        if not rid and not any((v or "").strip() for v in r.values()):
            continue  # blank line from a spreadsheet
        if not rid:
            raise LabelError(f"{path}: a row has no id")
        if rid in seen:
            raise LabelError(f"{path}: duplicate id {rid}")
        seen.add(rid)
        is_sample = _bool(r.get("sample", ""), "sample", rid) or False
        if is_sample and not include_samples:
            skipped += 1
            continue
        rows.append({
            "id": rid,
            "sample": is_sample,
            "prompt": (r.get("prompt") or "").strip(),
            "target_brand": (r.get("target_brand") or "").strip(),
            "aliases": _list(r.get("aliases", "")),
            "answer": r.get("answer") or "",
            "pred_competitors": _pred_list(r.get("pred_competitors", "")),
            "pred_sentiment": _choice(r.get("pred_sentiment", ""), SENTIMENTS, "pred_sentiment", rid),
            "gold_target_mentioned": _bool(r.get("gold_target_mentioned", ""), "gold_target_mentioned", rid),
            "gold_competitors": (r.get("gold_competitors") or "").strip(),
            "gold_sentiment": _choice(r.get("gold_sentiment", ""), SENTIMENTS, "gold_sentiment", rid),
            "gold_intent": _choice(r.get("gold_intent", ""), INTENTS, "gold_intent", rid),
        })
    return rows, skipped


def run_live(rows: list[dict]) -> None:
    """Replace pred_competitors / pred_sentiment with a fresh run of the LLM analysis."""
    from app.services.extraction import analyze_answer

    for i, r in enumerate(rows, 1):
        if not r["answer"].strip():
            continue
        result = analyze_answer(r["answer"], r["target_brand"])
        r["pred_competitors"] = list(result.other_brands)
        r["pred_sentiment"] = result.target_sentiment
        print(f"live analysis {i}/{len(rows)}", file=sys.stderr)


def evaluate(rows: list[dict]) -> dict:
    from app.services.extraction import find_target_mentions
    from app.services.intent import classify_prompt_intent

    report: dict = {"rows": len(rows)}

    # 1. Tracked-brand mention detection (rule-based, run live).
    mention_pairs, mention_misses = [], []
    for r in rows:
        if r["gold_target_mentioned"] is None or not r["answer"].strip():
            continue
        pred = bool(find_target_mentions(r["answer"], r["target_brand"], r["aliases"]))
        mention_pairs.append((r["gold_target_mentioned"], pred))
        if pred != r["gold_target_mentioned"]:
            mention_misses.append({"id": r["id"], "brand": r["target_brand"], "gold": r["gold_target_mentioned"], "predicted": pred})
    report["target_mention"] = {**binary_report(mention_pairs), "errors": mention_misses}

    # 2. Competitor extraction (LLM output). A row counts once its gold column has been
    # touched: "-" or "none" means the answer names no competitor.
    comp_items, comp_misses, comp_no_pred = [], [], 0
    for r in rows:
        gold_raw = r["gold_competitors"]
        if not gold_raw:
            continue
        if r["pred_competitors"] is None:
            comp_no_pred += 1
            continue
        gold = [] if gold_raw.lower() in {"-", "none"} else gold_groups(gold_raw)
        pred = {norm_brand(b) for b in r["pred_competitors"] if norm_brand(b)}
        pred.discard(norm_brand(r["target_brand"]))
        comp_items.append((gold, pred))
        flat_gold = set().union(*gold) if gold else set()
        extra = sorted(p for p in pred if p not in flat_gold)
        missed = sorted(min(g) for g in gold if not (g & pred))
        if extra or missed:
            comp_misses.append({"id": r["id"], "extra": extra, "missed": missed})
    report["competitors"] = {**set_report(comp_items), "rows_without_prediction": comp_no_pred, "errors": comp_misses}

    # 3. Sentiment toward the tracked brand (LLM output).
    sent_pairs, sent_misses, sent_no_pred = [], [], 0
    for r in rows:
        if r["gold_sentiment"] is None:
            continue
        if r["pred_sentiment"] is None:
            sent_no_pred += 1
            continue
        sent_pairs.append((r["gold_sentiment"], r["pred_sentiment"]))
        if r["gold_sentiment"] != r["pred_sentiment"]:
            sent_misses.append({"id": r["id"], "gold": r["gold_sentiment"], "predicted": r["pred_sentiment"]})
    report["sentiment"] = {**multiclass_report(sent_pairs, SENTIMENTS), "rows_without_prediction": sent_no_pred, "errors": sent_misses}

    # 4. Prompt intent (regex rules, run live). One vote per distinct prompt: the same
    # prompt runs on six engines and would otherwise count six times.
    prompts: dict[str, str] = {}
    conflicts = []
    for r in rows:
        if r["gold_intent"] is None or not r["prompt"]:
            continue
        key = " ".join(r["prompt"].lower().split())
        if key in prompts and prompts[key] != r["gold_intent"]:
            conflicts.append({"prompt": r["prompt"], "labels": sorted({prompts[key], r["gold_intent"]})})
            continue
        prompts.setdefault(key, r["gold_intent"])
    intent_pairs, rule_pairs, default_pairs, intent_misses = [], [], [], []
    for text, gold in prompts.items():
        c = classify_prompt_intent(text)
        by_rule = c.signals_detected != ["general inquiry"]
        intent_pairs.append((gold, c.intent))
        (rule_pairs if by_rule else default_pairs).append((gold, c.intent))
        if gold != c.intent:
            intent_misses.append({"prompt": text, "gold": gold, "predicted": c.intent, "decided_by": "rule" if by_rule else "default"})
    n_rule = len(rule_pairs)
    report["intent"] = {
        **multiclass_report(intent_pairs, INTENTS),
        # The classifier is regex-only today, so no prompt needs an LLM call. The useful
        # split is whether a rule actually fired or the prompt fell to the core_need default.
        "llm_calls": 0,
        "decided_by_rule": n_rule,
        "decided_by_rule_share": n_rule / len(intent_pairs) if intent_pairs else None,
        "decided_by_rule_share_ci95": wilson(n_rule, len(intent_pairs)),
        "accuracy_when_rule_fired": sum(g == p for g, p in rule_pairs) / n_rule if n_rule else None,
        "accuracy_when_defaulted": sum(g == p for g, p in default_pairs) / len(default_pairs) if default_pairs else None,
        "label_conflicts": conflicts,
        "errors": intent_misses,
    }
    return report


def _pct(x) -> str:
    return "  n/a " if x is None else f"{x * 100:5.1f}%"


def _ci(ci) -> str:
    return "" if not ci else f" (95% CI {ci[0] * 100:.0f}-{ci[1] * 100:.0f}%)"


def summary(report: dict) -> str:
    m, c, s, i = report["target_mention"], report["competitors"], report["sentiment"], report["intent"]
    lines = [f"Labelled rows: {report['rows']}", ""]
    lines.append(f"Tracked-brand mention detection  n={m['n']}")
    lines.append(f"  precision {_pct(m['precision'])}{_ci(m['precision_ci95'])}")
    lines.append(f"  recall    {_pct(m['recall'])}{_ci(m['recall_ci95'])}")
    lines.append(f"  F1        {_pct(m['f1'])}   (tp {m['tp']}, fp {m['fp']}, fn {m['fn']}, tn {m['tn']})")
    lines.append("")
    lines.append(f"Competitor extraction  answers={c['n']}  (no stored prediction: {c['rows_without_prediction']})")
    lines.append(f"  precision {_pct(c['precision'])}{_ci(c['precision_ci95'])}")
    lines.append(f"  recall    {_pct(c['recall'])}{_ci(c['recall_ci95'])}")
    lines.append(f"  F1        {_pct(c['f1'])}   exact list match {_pct(c['exact_match'])}")
    lines.append("")
    lines.append(f"Sentiment  n={s['n']}  (no stored prediction: {s['rows_without_prediction']})")
    lines.append(f"  accuracy  {_pct(s['accuracy'])}{_ci(s['accuracy_ci95'])}   macro-F1 {_pct(s['macro_f1'])}")
    lines.append("")
    lines.append(f"Intent (distinct prompts)  n={i['n']}")
    lines.append(f"  accuracy  {_pct(i['accuracy'])}{_ci(i['accuracy_ci95'])}   macro-F1 {_pct(i['macro_f1'])}")
    lines.append(f"  decided by a regex rule {_pct(i['decided_by_rule_share'])} ({i['decided_by_rule']}/{i['n']}), LLM calls {i['llm_calls']}")
    lines.append(f"  accuracy when a rule fired {_pct(i['accuracy_when_rule_fired'])}, when defaulted {_pct(i['accuracy_when_defaulted'])}")
    if i["label_conflicts"]:
        lines.append(f"  WARNING: {len(i['label_conflicts'])} prompt(s) labelled with two different intents")
    return "\n".join(lines)


def check_floors(report: dict, floors: list[str]) -> list[str]:
    """'target_mention.precision=0.95' -> a failure message if the metric is below 0.95 or missing."""
    failures = []
    for floor in floors:
        key, _, value = floor.partition("=")
        section, _, metric = key.partition(".")
        actual = report.get(section, {}).get(metric)
        if actual is None or actual < float(value):
            failures.append(f"{key} = {actual} is below the floor {value}")
    return failures


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", nargs="?", default=DEFAULT_FILE)
    ap.add_argument("--json", help="also write the full report, with every error, to this file")
    ap.add_argument("--include-samples", action="store_true", help="score the made-up sample rows too")
    ap.add_argument("--live", action="store_true", help="re-run the LLM analysis (needs API keys) instead of the stored output")
    ap.add_argument("--min", action="append", default=[], metavar="SECTION.METRIC=VALUE", help="exit 1 if a metric is below this")
    args = ap.parse_args(argv)

    if not os.path.exists(args.file):
        print(f"No labelled file at {args.file}. Create it with scripts/export_for_labelling.py.")
        return 0
    try:
        rows, skipped = load(args.file, include_samples=args.include_samples)
    except LabelError as exc:
        print(f"Label file error: {exc}", file=sys.stderr)
        return 2
    if skipped:
        print(f"Skipped {skipped} sample row(s); they are made-up examples, not real data.")
    if not rows:
        print("No labelled rows yet.")
        return 0 if not args.min else 1
    if args.live:
        run_live(rows)

    report = evaluate(rows)
    report["file"] = os.path.relpath(args.file, REPO_ROOT)
    report["includes_sample_rows"] = any(r["sample"] for r in rows)
    print(summary(report))
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)
    failures = check_floors(report, args.min)
    for msg in failures:
        print(f"FAIL: {msg}", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
