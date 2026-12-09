"""
GEO visibility score: one 0-100 number per brand per week, its week-over-week
trend, and alerts when a competitor overtakes the brand.

Everything here is computed from data the runs already store (answers, brand
mentions, the analysis of each answer, cited sources), so there is nothing to
backfill: old answers are scored the same way as new ones.

The formula
-----------
For a window of completed answers (one week by default):

    M  mention rate     answers that mention the brand / all answers
    P  position         mean over answers that mention the brand of
                        1.0 for the 1st list item, 0.8 for the 2nd, 0.6, 0.4,
                        and 0.2 for the 5th or later; 0.5 when the brand is
                        named only in running text (no list item)
    S  sentiment        mean over answers that mention the brand of
                        positive 1.0, neutral 0.5, negative 0.0
                        (0.5 when the answer has no analysis)
    C  citations        answers that cite a page on the brand's own domain / all answers
    V  share of voice   answers mentioning the brand /
                        (answers mentioning the brand + answers mentioning each competitor,
                         one count per competitor per answer)

Position and sentiment describe how the brand is shown *when* it is shown, so
they are multiplied by M: one top placement in fifty answers can't lift the
score much. The score is the weighted mean

    score = 100 * (0.35*M + 0.20*M*P + 0.15*M*S + 0.15*C + 0.15*V) / total weight

When the project has no domain set, C is dropped and the other weights are
rescaled to add up to 1. A window with no completed answers has no score.

Overtake alerts compare competitor and brand *mention rates*, because only the
brand has position, sentiment and citation data. A competitor overtakes the
brand when, in the latest week, it was mentioned in more answers than the brand
while in the week before it was mentioned in no more. Both weeks need at least
MIN_ANSWERS_FOR_ALERT completed answers so one answer can't trigger an alert.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from sqlalchemy import case, exists
from sqlalchemy.orm import Session

from app import models
from app.core import email
from app.logger import logger
from app.services.multi_llm import list_position

WEIGHTS = {
    "mention_rate": 0.35,
    "position": 0.20,
    "sentiment": 0.15,
    "citations": 0.15,
    "share_of_voice": 0.15,
}
SENTIMENT_VALUE = {"positive": 1.0, "neutral": 0.5, "negative": 0.0}
UNLISTED_POSITION = 0.5
MIN_ANSWERS_FOR_ALERT = 3
WEEK = timedelta(days=7)
ALERT_CATEGORY = "visibility"


@dataclass
class AnswerFacts:
    """What one completed answer says about the brand."""

    created_at: datetime
    mentioned: bool
    rank: int | None = None
    sentiment: str | None = None
    own_cited: bool = False
    competitors: list[str] = field(default_factory=list)


# ── Pure scoring ─────────────────────────────────────────────────────────────

def position_value(rank: int | None) -> float:
    """1st list item 1.0, then 0.2 less per place down to 0.2; running text 0.5."""
    if rank is None:
        return UNLISTED_POSITION
    return max(0.2, 1.0 - 0.2 * (max(rank, 1) - 1))


def _brand_key(name: str) -> str:
    return re.sub(r"\s+", " ", (name or "").strip()).casefold()


def competitor_counts(answers: list[AnswerFacts], brand_keys: set[str]) -> dict[str, int]:
    """Answers mentioning each competitor, keyed by case-folded name. A name that is
    the brand or one of its aliases is not a competitor."""
    counts: dict[str, int] = {}
    for a in answers:
        for key in {_brand_key(c) for c in a.competitors if c and c.strip()}:
            if key and key not in brand_keys:
                counts[key] = counts.get(key, 0) + 1
    return counts


def score_window(answers: list[AnswerFacts], *, has_domain: bool, brand_keys: set[str] | None = None) -> dict:
    """Score one window of answers. Returns the score (None if there are no answers),
    each component's raw value (0-1) and the points it contributed."""
    total = len(answers)
    weights = dict(WEIGHTS)
    if not has_domain:
        weights.pop("citations")
    weight_sum = sum(weights.values())

    if total == 0:
        return {
            "score": None,
            "answers": 0,
            "mentioned": 0,
            "components": {k: None for k in WEIGHTS},
            "points": {k: None for k in WEIGHTS},
        }

    mentioned = [a for a in answers if a.mentioned]
    m = len(mentioned) / total
    p = sum(position_value(a.rank) for a in mentioned) / len(mentioned) if mentioned else 0.0
    s = (
        sum(SENTIMENT_VALUE.get(a.sentiment or "", 0.5) for a in mentioned) / len(mentioned)
        if mentioned
        else 0.0
    )
    c = sum(1 for a in answers if a.own_cited) / total
    rivals = sum(competitor_counts(answers, brand_keys or set()).values())
    v = len(mentioned) / (len(mentioned) + rivals) if (mentioned or rivals) else 0.0

    raw = {"mention_rate": m, "position": p, "sentiment": s, "citations": c, "share_of_voice": v}
    effective = {"mention_rate": m, "position": m * p, "sentiment": m * s, "citations": c, "share_of_voice": v}
    points = {k: (100 * weights[k] * effective[k] / weight_sum if k in weights else None) for k in WEIGHTS}
    score = sum(x for x in points.values() if x is not None)
    return {
        "score": round(score, 1),
        "answers": total,
        "mentioned": len(mentioned),
        "components": {
            k: (round(raw[k], 4) if k in weights and (k not in ("position", "sentiment") or mentioned) else None)
            for k in WEIGHTS
        },
        "points": {k: (round(v_, 1) if v_ is not None else None) for k, v_ in points.items()},
    }


def find_overtakes(current: list[AnswerFacts], previous: list[AnswerFacts], brand_keys: set[str]) -> list[dict]:
    """Competitors mentioned more often than the brand this week but not last week."""
    if len(current) < MIN_ANSWERS_FOR_ALERT or len(previous) < MIN_ANSWERS_FOR_ALERT:
        return []
    brand_now = sum(1 for a in current if a.mentioned) / len(current)
    brand_before = sum(1 for a in previous if a.mentioned) / len(previous)
    now = competitor_counts(current, brand_keys)
    before = competitor_counts(previous, brand_keys)
    alerts = []
    for key, n in now.items():
        rate_now = n / len(current)
        rate_before = before.get(key, 0) / len(previous)
        if rate_now > brand_now and rate_before <= brand_before:
            alerts.append({
                "competitor_key": key,
                "competitor_rate": round(rate_now, 4),
                "brand_rate": round(brand_now, 4),
                "previous_competitor_rate": round(rate_before, 4),
                "previous_brand_rate": round(brand_before, 4),
            })
    return sorted(alerts, key=lambda x: -x["competitor_rate"])


# ── Loading answers ──────────────────────────────────────────────────────────

def _utcnow() -> datetime:
    # Columns are naive UTC (see run_lifecycle._utcnow).
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _normalize_domain(value: str) -> str:
    value = (value or "").strip().lower()
    for prefix in ("https://", "http://"):
        if value.startswith(prefix):
            value = value[len(prefix):]
    value = value.split("/", 1)[0]
    return value[4:] if value.startswith("www.") else value


def _is_own_domain(source: str, own: set[str]) -> bool:
    source = _normalize_domain(source)
    return any(source == d or source.endswith("." + d) for d in own if d)


def brand_names(project: models.Project) -> list[str]:
    return [n for n in [project.brand_name, *(project.aliases or [])] if n and n.strip()]


def load_answers(db: Session, project: models.Project, since: datetime) -> list[AnswerFacts]:
    E = models.PromptExecution
    in_project = (
        db.query(E)
        .join(models.Prompt, models.Prompt.id == E.prompt_id)
        .filter(models.Prompt.project_id == project.id, E.status == "done", E.created_at >= since)
    )
    has_mention = exists().where(models.BrandMention.execution_id == E.id).correlate(E)
    rows = (
        in_project.outerjoin(models.ExecutionAnalysis, models.ExecutionAnalysis.execution_id == E.id)
        .with_entities(
            E.id,
            E.created_at,
            E.raw_answer,
            case((has_mention, 1), else_=0),
            models.ExecutionAnalysis.target_sentiment,
            models.ExecutionAnalysis.other_brands,
        )
        .all()
    )
    own = {_normalize_domain(d) for d in (project.domain or []) if d}
    cited_ids: set[int] = set()
    if own:
        for ex_id, domain in (
            in_project.join(models.WebSearchResult, models.WebSearchResult.execution_id == E.id)
            .filter(models.WebSearchResult.cited.is_(True))
            .with_entities(E.id, models.WebSearchResult.domain)
            .all()
        ):
            if _is_own_domain(domain, own):
                cited_ids.add(ex_id)

    names = brand_names(project)
    answers = []
    for ex_id, created_at, raw_answer, mentioned, sentiment, others in rows:
        answers.append(AnswerFacts(
            created_at=created_at,
            mentioned=bool(mentioned),
            rank=list_position(raw_answer or "", names) if mentioned else None,
            sentiment=sentiment,
            own_cited=ex_id in cited_ids,
            competitors=[c for c in (others or []) if isinstance(c, str)],
        ))
    return answers


# ── Report ───────────────────────────────────────────────────────────────────

def _display_names(project: models.Project, answers: list[AnswerFacts]) -> dict[str, str]:
    """Case-folded competitor name -> how to show it: the project's own spelling if it
    lists that competitor, otherwise the spelling the answers used most."""
    seen: dict[str, dict[str, int]] = {}
    for a in answers:
        for c in a.competitors:
            if c and c.strip():
                spellings = seen.setdefault(_brand_key(c), {})
                spellings[c.strip()] = spellings.get(c.strip(), 0) + 1
    names = {k: max(v.items(), key=lambda kv: kv[1])[0] for k, v in seen.items()}
    for c in project.competitors or []:
        if isinstance(c, str) and c.strip():
            names[_brand_key(c)] = c.strip()
    return names


def build_report(db: Session, project: models.Project, weeks: int = 8, now: datetime | None = None) -> dict:
    """Score, week-over-week trend, competitor standings and overtake alerts."""
    now = now or _utcnow()
    since = now - WEEK * weeks
    answers = load_answers(db, project, since)
    has_domain = any(d for d in (project.domain or []))
    brand_keys = {_brand_key(n) for n in brand_names(project)}

    windows: list[list[AnswerFacts]] = [[] for _ in range(weeks)]  # 0 = latest week
    for a in answers:
        if a.created_at is None:
            continue
        idx = int((now - a.created_at) / WEEK)
        if 0 <= idx < weeks:
            windows[idx].append(a)

    trend = []
    for i in reversed(range(weeks)):
        end = now - WEEK * i
        scored = score_window(windows[i], has_domain=has_domain, brand_keys=brand_keys)
        trend.append({
            "week_start": (end - WEEK).isoformat(),
            "week_end": end.isoformat(),
            "score": scored["score"],
            "answers": scored["answers"],
            "mentioned": scored["mentioned"],
        })

    current = score_window(windows[0], has_domain=has_domain, brand_keys=brand_keys)
    previous = score_window(windows[1], has_domain=has_domain, brand_keys=brand_keys) if weeks > 1 else None
    delta = (
        round(current["score"] - previous["score"], 1)
        if previous and current["score"] is not None and previous["score"] is not None
        else None
    )

    display = _display_names(project, answers)
    now_counts = competitor_counts(windows[0], brand_keys)
    before_counts = competitor_counts(windows[1], brand_keys) if weeks > 1 else {}
    n_now, n_before = len(windows[0]), len(windows[1]) if weeks > 1 else 0
    competitors = [
        {
            "brand": display.get(k, k),
            "mention_rate": round(now_counts.get(k, 0) / n_now, 4) if n_now else None,
            "previous_mention_rate": round(before_counts.get(k, 0) / n_before, 4) if n_before else None,
        }
        for k in sorted(set(now_counts) | set(before_counts), key=lambda k: (-now_counts.get(k, 0), -before_counts.get(k, 0), k))
    ][:10]

    alerts = []
    if weeks > 1:
        for a in find_overtakes(windows[0], windows[1], brand_keys):
            key = a.pop("competitor_key")
            alerts.append({"competitor": display.get(key, key), **a})

    return {
        "brand": project.brand_name,
        "weeks": weeks,
        "score": current["score"],
        "previous_score": previous["score"] if previous else None,
        "delta": delta,
        "answers": current["answers"],
        "mentioned": current["mentioned"],
        "components": current["components"],
        "points": current["points"],
        "weights": {k: w for k, w in WEIGHTS.items() if has_domain or k != "citations"},
        "brand_mention_rate": current["components"]["mention_rate"],
        "previous_brand_mention_rate": previous["components"]["mention_rate"] if previous else None,
        "trend": trend,
        "competitors": competitors,
        "alerts": alerts,
    }


# ── Notifications ────────────────────────────────────────────────────────────

def alert_title(competitor: str, brand: str) -> str:
    return f"{competitor} overtook {brand} in AI answers"[:255]


def notify_overtakes(db: Session, project: models.Project, now: datetime | None = None) -> int:
    """After a cycle finishes, tells the owner about each competitor that newly
    overtook the brand, once per competitor per week. Respects the owner's
    "visibility change" switch and their in-app / email choices. Returns how many
    in-app notifications it added. Never raises: alerts must not break a run."""
    try:
        if not project.owner_id:
            return 0
        prefs = db.query(models.NotificationPreference).filter_by(user_id=project.owner_id).first()
        if prefs is not None and not prefs.visibility_change:
            return 0
        now = now or _utcnow()
        report = build_report(db, project, weeks=2, now=now)
        added = 0
        for alert in report["alerts"]:
            title = alert_title(alert["competitor"], project.brand_name)
            # One alert per competitor per week, whichever channels it goes to.
            digest = hashlib.sha1(_brand_key(alert["competitor"]).encode()).hexdigest()[:12]
            state_key = f"overtake:{project.id}:{digest}"
            state = db.get(models.SystemState, state_key)
            last = (state.value or {}).get("at") if state else None
            if last and datetime.fromisoformat(last) > now - WEEK:
                continue
            if state is None:
                db.add(models.SystemState(key=state_key, value={"at": now.isoformat()}))
            else:
                state.value = {"at": now.isoformat()}
            message = (
                f"This week {alert['competitor']} appeared in {alert['competitor_rate']:.0%} of answers "
                f"and {project.brand_name} in {alert['brand_rate']:.0%}. "
                f"Last week it was {alert['previous_competitor_rate']:.0%} vs {alert['previous_brand_rate']:.0%}."
            )
            if prefs is None or prefs.web_enabled:
                db.add(models.Notification(
                    user_id=project.owner_id, title=title, message=message,
                    category=ALERT_CATEGORY, created_at=now,
                ))
                added += 1
            if prefs is not None and prefs.email_enabled and email.is_configured():
                user = db.get(models.User, project.owner_id)
                if user and user.email and not user.email.endswith(".invalid"):
                    email.send(
                        user.email,
                        title,
                        "\n\n".join([message, f"Open PromptPulse: {email.app_url('/')}"]),
                        email.layout(title, [message], ("Open PromptPulse", email.app_url("/"))),
                    )
        if report["alerts"]:
            db.commit()
        return added
    except Exception as exc:  # pragma: no cover - logged, never fatal
        db.rollback()
        logger.warning(f"[VISIBILITY] Overtake check failed for project #{project.id}: {type(exc).__name__}: {exc}")
        return 0
