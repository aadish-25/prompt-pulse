"""Grades the rule-based brand-mention detector against an AI judge.

Usage (from backend/): python scripts/eval_mentions.py [project_id]

For every successful real answer in the project, a Gemini model reads the answer
and says which of a fixed list of brands it names. The detector
(`find_target_mentions`) is run on the same answer and brand. Prints precision,
recall, F1 and the disagreements, so each one can be checked by hand.
Read-only: nothing is written to the database.
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), ".env"))

from sqlalchemy import text  # noqa: E402

from app.config import resolve_llm, server_key_pool  # noqa: E402
from app.db import engine  # noqa: E402
from app.services.extraction import find_target_mentions  # noqa: E402

# Judges in order: when one runs out of free requests, the next takes over.
JUDGES = ["GM: gemini-flash-lite-latest", "OR: nvidia/nemotron-3-ultra-550b-a55b:free", "GM: gemini-3.5-flash-lite"]
CACHE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "eval", "judge-cache.json")
# Brand -> the aliases a user would enter for it.
BRANDS = {
    "freeCodeCamp": ["freeCodeCamp.org"],
    "W3Schools": [],
    "Codecademy": [],
    "The Odin Project": ["Odin Project"],
    "Coursera": [],
    "Udemy": [],
    "edX": [],
    "Khan Academy": [],
    "MDN Web Docs": ["MDN"],
    "Scrimba": [],
    "CS50": ["Harvard CS50"],
    "LinkedIn Learning": [],
}

PROMPT = (
    "Below is an answer written by an AI assistant. For each brand in the list, say whether the answer "
    "names that brand or its product (any spelling, capitalisation or URL form counts; a merely similar "
    "generic phrase does not). Reply with JSON only: an object mapping each brand exactly as listed to true or false.\n\n"
    "Brands: {brands}\n\nAnswer:\n\"\"\"\n{answer}\n\"\"\""
)


def _parse(content: str) -> dict:
    content = (content or "").strip()
    start, end = content.find("{"), content.rfind("}")
    return json.loads(content[start:end + 1])


def judge(answer: str) -> tuple[dict, str]:
    last = None
    for model in JUDGES:
        client, clean = resolve_llm(model)
        keys = list(dict.fromkeys([client.api_key] + server_key_pool(model)))
        for key in keys:
            for _ in range(2):
                try:
                    resp = client.with_options(api_key=key, timeout=180).chat.completions.create(
                        model=clean,
                        messages=[{"role": "user", "content": PROMPT.format(brands=json.dumps(list(BRANDS)), answer=answer)}],
                    )
                    return _parse(resp.choices[0].message.content), model
                except Exception as exc:  # out of quota, rate limited or bad JSON: retry, then next key
                    last = exc
                    if getattr(exc, "status_code", None) == 429:
                        break
                    time.sleep(3)
    raise last


def main():
    project_id = int(sys.argv[1]) if len(sys.argv) > 1 else 15
    with engine.connect() as c:
        answers = c.execute(text("""
            select e.id, e.raw_answer from prompt_executions e join prompts p on p.id = e.prompt_id
            where p.project_id = :pid and e.status = 'done' and e.raw_answer is not null order by e.id
        """), {"pid": project_id}).all()

    cache = json.load(open(CACHE, encoding="utf-8")) if os.path.exists(CACHE) else {}
    tp = fp = fn = tn = 0
    misses = []
    judged_by = {}
    for i, (eid, answer) in enumerate(answers, 1):
        if str(eid) not in cache:
            verdict, model = judge(answer)
            cache[str(eid)] = {"verdict": verdict, "judge": model}
            with open(CACHE, "w", encoding="utf-8") as f:
                json.dump(cache, f)
        truth = cache[str(eid)]["verdict"]
        judged_by[cache[str(eid)]["judge"]] = judged_by.get(cache[str(eid)]["judge"], 0) + 1
        for brand, aliases in BRANDS.items():
            gold = bool(truth.get(brand))
            pred = bool(find_target_mentions(answer, brand, aliases))
            tp += gold and pred
            tn += not gold and not pred
            fp += pred and not gold
            fn += gold and not pred
            if gold != pred:
                misses.append({"execution": eid, "brand": brand, "judge": gold, "detector": pred})
        print(f"{i}/{len(answers)} graded", file=sys.stderr)

    n = tp + tn + fp + fn
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    f1 = 2 * precision * recall / (precision + recall) if precision and recall else None
    po = (tp + tn) / n
    pe = ((tp + fp) * (tp + fn) + (fn + tn) * (fp + tn)) / (n * n)
    print(json.dumps({
        "answers": len(answers), "judged_by": judged_by, "pairs": n, "positives": tp + fn, "negatives": tn + fp,
        "tp": tp, "tn": tn, "fp": fp, "fn": fn,
        "precision": precision, "recall": recall, "f1": f1, "accuracy": po,
        "cohen_kappa": (po - pe) / (1 - pe) if pe < 1 else None,
        "disagreements": misses,
    }, indent=2))


if __name__ == "__main__":
    main()
