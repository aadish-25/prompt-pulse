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

JUDGE = "GM: gemini-3-flash-preview"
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


def judge(answer: str) -> dict:
    client, clean = resolve_llm(JUDGE)
    keys = list(dict.fromkeys([client.api_key] + server_key_pool(JUDGE)))
    last = None
    for attempt in range(3):
        for key in keys:
            try:
                resp = client.with_options(api_key=key, timeout=90).chat.completions.create(
                    model=clean,
                    messages=[{"role": "user", "content": PROMPT.format(brands=json.dumps(list(BRANDS)), answer=answer)}],
                    response_format={"type": "json_object"},
                )
                return json.loads(resp.choices[0].message.content)
            except Exception as exc:  # rate limit or bad reply: next key
                last = exc
        time.sleep(10 * (attempt + 1))
    raise last


def main():
    project_id = int(sys.argv[1]) if len(sys.argv) > 1 else 15
    with engine.connect() as c:
        answers = c.execute(text("""
            select e.id, e.raw_answer from prompt_executions e join prompts p on p.id = e.prompt_id
            where p.project_id = :pid and e.status = 'done' and e.raw_answer is not null order by e.id
        """), {"pid": project_id}).all()

    tp = fp = fn = tn = 0
    misses = []
    for i, (eid, answer) in enumerate(answers, 1):
        truth = judge(answer)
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
        "answers": len(answers), "pairs": n, "positives": tp + fn, "negatives": tn + fp,
        "tp": tp, "tn": tn, "fp": fp, "fn": fn,
        "precision": precision, "recall": recall, "f1": f1, "accuracy": po,
        "cohen_kappa": (po - pe) / (1 - pe) if pe < 1 else None,
        "disagreements": misses,
    }, indent=2))


if __name__ == "__main__":
    main()
