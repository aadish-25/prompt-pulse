"""Creates the "Fabricated freeCodeCamp" demo project: six weeks of made-up runs
on every engine, varied on purpose, so the dashboards can be shown with data
that moves (one engine always mentions the brand, another rarely, ranks shift,
4 of 8 one week and 7 of 8 the next).

Everything in it is fabricated. Nothing calls an AI engine or a search API.
Mentions are found with the real mention finder, and citations follow the
[n] markers in the made-up answers, exactly as for a real run.

Usage (from backend/):
    python scripts/seed_demo_project.py            # create or rebuild it
    python scripts/seed_demo_project.py --owner-email someone@example.com
    python scripts/seed_demo_project.py --delete   # remove it

Only a project with exactly this name, owned by that account, is ever replaced.
"""

from __future__ import annotations

import argparse
import os
import random
import sys
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(os.path.join(os.path.dirname(__file__), "..", "..", ".env"))

from app import models  # noqa: E402
from app.config import DEMO_PROJECT_NAME, ENGINES  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.services.citations import extract_cited  # noqa: E402
from app.services.extraction import find_target_mentions  # noqa: E402

PROJECT_NAME = DEMO_PROJECT_NAME
ALIASES = ["freeCodeCamp", "freeCodeCamp.org"]
OWN_DOMAIN = "freecodecamp.org"
COMPETITOR_DOMAINS = ["codecademy.com", "theodinproject.com", "w3schools.com", "coursera.org", "udemy.com"]
FALLBACK_MODEL = "OR: nvidia/nemotron-3.5-lightning:free"

# name -> (domain, one-line description)
BRANDS = {
    "Codecademy": ("codecademy.com", "interactive lessons in the browser, with a paid Pro plan for projects and career paths"),
    "The Odin Project": ("theodinproject.com", "a free, open-source full-stack curriculum built around real projects"),
    "MDN Web Docs": ("developer.mozilla.org", "the reference documentation and guides for HTML, CSS and JavaScript"),
    "Coursera": ("coursera.org", "university courses and professional certificates, free to audit"),
    "Udemy": ("udemy.com", "a large marketplace of paid video courses, often on sale"),
    "W3Schools": ("w3schools.com", "short tutorials and a try-it editor for quick reference"),
    "Khan Academy": ("khanacademy.org", "free beginner programming lessons with a visual editor"),
    "edX": ("edx.org", "university courses such as Harvard's CS50, free to audit"),
    "Scrimba": ("scrimba.com", "interactive screencasts where you edit the instructor's code"),
    "Exercism": ("exercism.org", "free practice exercises with mentor feedback in 70+ languages"),
    "LeetCode": ("leetcode.com", "coding interview problems sorted by company and difficulty"),
    "DataCamp": ("datacamp.com", "paid, hands-on data science and Python courses"),
    "Kaggle Learn": ("kaggle.com", "short free micro-courses on Python, pandas and machine learning"),
    "General Assembly": ("generalassemb.ly", "paid immersive bootcamps with career coaching"),
    "Springboard": ("springboard.com", "paid mentor-led bootcamps with a job guarantee"),
}
EXTRA_DOMAINS = ["reddit.com", "youtube.com", "dev.to", "medium.com", "stackoverflow.blog", "github.com"]

# (prompt, how often the brand fits it 0..1, brands that fit it)
PROMPTS = [
    ("What are the best free websites to learn coding?", 0.95,
     ["The Odin Project", "Codecademy", "Khan Academy", "MDN Web Docs", "W3Schools", "Exercism"]),
    ("Best way to learn JavaScript from scratch in 2026", 0.8,
     ["MDN Web Docs", "The Odin Project", "Scrimba", "Codecademy", "W3Schools"]),
    ("Where can I get a free web development certification?", 0.9,
     ["Coursera", "edX", "Codecademy", "W3Schools", "Khan Academy"]),
    ("Codecademy vs The Odin Project vs other options: which is better for beginners?", 0.85,
     ["Codecademy", "The Odin Project", "Scrimba", "Udemy"]),
    ("Best paid coding bootcamps for career changers", 0.15,
     ["General Assembly", "Springboard", "Codecademy", "Coursera", "Udemy"]),
    ("How do I prepare for a junior developer job interview?", 0.5,
     ["LeetCode", "Exercism", "The Odin Project", "MDN Web Docs", "Coursera"]),
    ("Best platforms to learn Python for data science", 0.45,
     ["DataCamp", "Kaggle Learn", "Coursera", "edX", "Codecademy"]),
    ("Free alternatives to Udemy for programming courses", 0.8,
     ["Coursera", "edX", "The Odin Project", "Khan Academy", "Scrimba"]),
]

# Brand mentions per engine in each weekly cycle (out of 8 prompts), oldest first.
# Picked to show different shapes: steady, rising, falling, low, near zero.
MENTIONS = {
    "ChatGPT": [6, 5, 7, 6, 8, 7],
    "Perplexity": [5, 6, 6, 7, 7, 8],
    "Gemini": [4, 3, 5, 4, 6, 5],
    "Claude": [3, 2, 2, 4, 3, 3],
    "AI Mode": [6, 7, 5, 6, 4, 5],
    "DeepSeek": [1, 2, 1, 0, 2, 3],
}
# Where the brand tends to sit in each engine's list (1 = first).
RANK_RANGE = {"ChatGPT": (1, 2), "Perplexity": (1, 3), "Gemini": (2, 4), "Claude": (3, 5), "AI Mode": (1, 3), "DeepSeek": (4, 6)}
# Chance of each sentiment when mentioned: (positive, neutral, negative).
SENTIMENT = {
    "ChatGPT": (0.8, 0.18, 0.02), "Perplexity": (0.7, 0.25, 0.05), "Gemini": (0.6, 0.35, 0.05),
    "Claude": (0.35, 0.6, 0.05), "AI Mode": (0.65, 0.3, 0.05), "DeepSeek": (0.3, 0.45, 0.25),
}
# How often the engine links freecodecamp.org when it names the brand.
OWN_CITE = {"ChatGPT": 0.55, "Perplexity": 0.9, "Gemini": 0.5, "Claude": 0.35, "AI Mode": 0.7, "DeepSeek": 0.2}
SPEED = {"ChatGPT": (12, 20), "Perplexity": (18, 32), "Gemini": (14, 24), "Claude": (30, 45), "AI Mode": (10, 18), "DeepSeek": (15, 24)}
CYCLE_DAYS_AGO = [37, 30, 23, 16, 9, 2]
# (cycle, engine, prompt index): answers that failed, and answers a fallback wrote.
FAILED = {(1, "Claude", 6), (3, "DeepSeek", 2), (4, "Gemini", 7)}
FELL_BACK = {(2, "AI Mode", 1), (5, "Claude", 4)}

FCC_LINES = {
    "positive": [
        "a nonprofit with a free, project-based curriculum and verified certifications that many self-taught developers start with",
        "free from start to finish, with thousands of hours of lessons, real projects and an active forum",
        "one of the most recommended free options: you build projects for each certification and keep them for your portfolio",
    ],
    "neutral": [
        "free courses and certifications; the self-paced format suits disciplined learners more than people who need structure",
        "a free curriculum covering web development, Python and data analysis, with certificates after each set of projects",
    ],
    "negative": [
        "free, but its certificates carry less weight with employers than an accredited degree, and there is no live mentoring",
        "a good start, though some learners find the later projects a big jump with little guidance",
    ],
}
REMARK = {
    "positive": "Recommended as a free, project-based way to learn with recognised certifications.",
    "neutral": "Listed as a free option without a strong recommendation either way.",
    "negative": "Mentioned with reservations about certificate value and lack of mentoring.",
}


def sentence_case(text: str) -> str:
    return text[0].upper() + text[1:]


def make_answer(rng, prompt, brands, mention_rank, sentiment):
    """A made-up answer: a short intro, a numbered list with [n] source markers, a close.
    Returns (answer, sources) where sources are (url, domain, title, cited)."""
    names = list(brands)
    rng.shuffle(names)
    names = names[: rng.randint(4, 5)]
    if mention_rank:
        names.insert(min(mention_rank - 1, len(names)), "freeCodeCamp")
    sources: list[tuple[str, str, str]] = []

    def source_for(domain, title):
        sources.append((f"https://{domain}/{title.lower().replace(' ', '-')[:40]}", domain, title))
        return len(sources)

    lines = [f"Here are strong options for \"{prompt.rstrip('?')}\", based on current reviews and course listings.\n"]
    for i, name in enumerate(names, start=1):
        if name == "freeCodeCamp":
            desc = rng.choice(FCC_LINES[sentiment])
            n = source_for(OWN_DOMAIN, "freeCodeCamp curriculum") if rng.random() < OWN_CITE_CURRENT[0] else source_for(rng.choice(EXTRA_DOMAINS), "Learners compare free coding sites")
        else:
            domain, desc = BRANDS[name]
            n = source_for(domain, f"{name} overview")
        lines.append(f"{i}. **{name}**: {sentence_case(desc)} [{n}].")
    # Retrieved but not cited: extra search results the engine read.
    for domain in rng.sample(EXTRA_DOMAINS, 3):
        source_for(domain, "Discussion of the best ways to learn to code")
    if mention_rank and rng.random() < 0.2:
        source_for(OWN_DOMAIN, "freeCodeCamp news")  # read but not linked
    lines.append("\nPick one main path and build projects as you go; switching platforms often slows progress more than any choice of site.")
    answer = "\n".join(lines)
    cited = extract_cited(answer)
    return answer, [(url, domain, title, (i in cited)) for i, (url, domain, title) in enumerate(sources, start=1)]


OWN_CITE_CURRENT = [0.5]


def pick_sentiment(rng, engine):
    pos, neu, _ = SENTIMENT[engine]
    roll = rng.random()
    return "positive" if roll < pos else "neutral" if roll < pos + neu else "negative"


def owner_id(db, email: str | None) -> int:
    query = db.query(models.User)
    user = query.filter(models.User.email == email).first() if email else query.filter(models.User.role == "admin").order_by(models.User.id).first()
    if user is None:
        sys.exit(f"No account found for {email or 'the administrator'}")
    return user.id


def delete_project(db, project) -> None:
    pid = project.id
    prompt_ids = [p.id for p in db.query(models.Prompt.id).filter_by(project_id=pid)]
    ex_ids = [e.id for e in db.query(models.PromptExecution.id).filter(models.PromptExecution.prompt_id.in_(prompt_ids or [0]))]
    for table in (models.SearchQuery, models.WebSearchResult, models.BrandMention, models.ExecutionAnalysis):
        db.query(table).filter(table.execution_id.in_(ex_ids or [0])).delete(synchronize_session=False)
    db.query(models.PromptExecution).filter(models.PromptExecution.id.in_(ex_ids or [0])).delete(synchronize_session=False)
    db.query(models.TrackingBatch).filter_by(project_id=pid).delete(synchronize_session=False)
    db.query(models.TrackingCycle).filter_by(project_id=pid).delete(synchronize_session=False)
    db.query(models.Prompt).filter_by(project_id=pid).delete(synchronize_session=False)
    db.query(models.ProjectSettings).filter_by(project_id=pid).delete(synchronize_session=False)
    db.query(models.Project).filter_by(id=pid).delete(synchronize_session=False)


def build(db, owner: int, seed: int = 7) -> int:
    rng = random.Random(seed)
    project = models.Project(
        owner_id=owner, brand_name=PROJECT_NAME, domain=[OWN_DOMAIN], aliases=ALIASES, competitors=COMPETITOR_DOMAINS,
    )
    db.add(project)
    db.flush()
    db.add(models.ProjectSettings(
        project_id=project.id,
        brand_context={"description": "Demo project with fabricated answers, for showing the dashboards."},
        models=[e["model"] for e in ENGINES],
        schedule={},
    ))
    prompts = []
    for i, (text, _, _) in enumerate(PROMPTS):
        p = models.Prompt(project_id=project.id, text=text, active=True, created_at=datetime.utcnow() - timedelta(days=40, minutes=-i))
        db.add(p)
        prompts.append(p)
    db.flush()

    now = datetime.utcnow().replace(second=0, microsecond=0)
    for c, days_ago in enumerate(CYCLE_DAYS_AGO):
        start = (now - timedelta(days=days_ago)).replace(hour=9, minute=0)
        cycle = models.TrackingCycle(
            project_id=project.id, status="completed", engines=[e["model"] for e in ENGINES],
            options={"rounds": 1, "source": "fabricated"}, created_at=start,
        )
        db.add(cycle)
        db.flush()
        clock = start
        done_total = failed_total = 0
        for engine in ENGINES:
            name = engine["name"]
            OWN_CITE_CURRENT[0] = OWN_CITE[name]
            batch = models.TrackingBatch(project_id=project.id, cycle_id=cycle.id, model=engine["model"], rounds=1, status="done",
                                         total_runs=len(prompts), created_at=start)
            db.add(batch)
            db.flush()
            # The prompts that mention the brand this week: the best-fitting ones, with some shuffle.
            ranked = sorted(range(len(PROMPTS)), key=lambda i: -(PROMPTS[i][1] + rng.uniform(-0.35, 0.35)))
            mentioned = set(ranked[: MENTIONS[name][c]])
            done = failed = 0
            for i, prompt in enumerate(prompts):
                text, _, brands = PROMPTS[i]
                seconds = rng.uniform(*SPEED[name])
                clock += timedelta(seconds=seconds / 3)  # engines run side by side
                ex = models.PromptExecution(prompt_id=prompt.id, round=1, batch_id=batch.id, model=engine["model"],
                                            created_at=clock, started_at=clock, duration_ms=int(seconds * 1000))
                if (c, name, i) in FAILED:
                    ex.status, ex.error = "failed", f"{name} is rate-limited by its provider (429) after 2 retries"
                    db.add(ex)
                    failed += 1
                    continue
                sentiment = pick_sentiment(rng, name)
                rank = rng.randint(*RANK_RANGE[name]) if i in mentioned else None
                answer, sources = make_answer(rng, text, brands, rank, sentiment)
                ex.status, ex.raw_answer = "done", answer
                if (c, name, i) in FELL_BACK:
                    ex.answered_by = FALLBACK_MODEL
                words = text.lower().rstrip("?").split()
                ex.search_queries = [models.SearchQuery(query=q) for q in (
                    " ".join(words[:7]), f"{' '.join(words[-4:])} reviews 2026", f"{words[0]} {words[-1]} comparison")]
                ex.web_search_results = [
                    models.WebSearchResult(url=url, domain=domain, title=title, snippet=f"{title}. Fabricated result for the demo.", cited=cited)
                    for url, domain, title, cited in sources
                ]
                ex.brand_mentions = [models.BrandMention(sentence=m.sentence, matched_as=m.matched_as)
                                     for m in find_target_mentions(answer, PROJECT_NAME, ALIASES)]
                others = [b for b in brands if b in answer]
                ex.analysis = models.ExecutionAnalysis(
                    other_brands=others,
                    target_sentiment=sentiment if rank else "not_mentioned",
                    target_remark=REMARK[sentiment] if rank else "freeCodeCamp is not mentioned in this answer.",
                )
                db.add(ex)
                done += 1
            batch.completed_runs, batch.failed_runs = done, failed
            done_total += done
            failed_total += failed
        cycle.total_runs = done_total + failed_total
        cycle.completed_runs, cycle.failed_runs = done_total, failed_total
    db.commit()
    return project.id


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--owner-email", help="Account that owns the project (default: the first administrator)")
    parser.add_argument("--delete", action="store_true", help="Only remove the demo project")
    args = parser.parse_args()
    db = SessionLocal()
    try:
        owner = owner_id(db, args.owner_email)
        for old in db.query(models.Project).filter_by(owner_id=owner, brand_name=PROJECT_NAME).all():
            delete_project(db, old)
            print(f"Removed the previous demo project #{old.id}")
        db.commit()
        if args.delete:
            return
        pid = build(db, owner)
        n = db.query(models.PromptExecution).join(models.Prompt).filter(models.Prompt.project_id == pid).count()
        print(f"Created project #{pid} '{PROJECT_NAME}' with {n} fabricated answers")
    finally:
        db.close()


if __name__ == "__main__":
    main()
