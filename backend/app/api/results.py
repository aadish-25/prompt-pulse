import base64
import os
import binascii
from datetime import date, datetime, time, timedelta
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import and_, case, exists, func, or_, text
from sqlalchemy.orm import Session, selectinload
from app.config import MODEL, SUPPORTED_MODELS, current_model
from app.db import get_db
from app import models, schemas
from app.core.cache import app_cache
from app.auth import (
    get_byok_keys_from_request,
    get_current_user_optional,
    UserContext,
)
from app import trial
from app.services import keystore
from app.api.projects import get_project_or_404
from app.api.public_errors import execution_out, public_error
from app.services.gap_analysis import generate_gap_analysis
from app.services.multi_llm import COMPARISON_PRESETS, compare_prompt_across_models
from app.services.intent import classify_prompt_intent
from app.services import rivals, visibility_score

router = APIRouter()


def _normalize_domain(value: str) -> str:
    value = (value or "").strip().lower()
    for prefix in ("https://", "http://"):
        if value.startswith(prefix):
            value = value[len(prefix):]
    value = value.split("/", 1)[0]
    return value[4:] if value.startswith("www.") else value


def _is_own_domain(source_domain: str, target_domains: set[str]) -> bool:
    """Exact or subdomain match. A substring test counted 'panda.com' as 'a.com'."""
    source = _normalize_domain(source_domain)
    return any(source == t or source.endswith("." + t) for t in target_domains if t)


# Second-level labels that sit in front of a country code, as in example.co.uk.
_SECOND_LEVEL = {"co", "com", "org", "net", "ac", "gov", "edu", "ne", "or", "go"}


def _site_name(domain: str) -> str:
    """The name part of a host: 'docs.snyk.io' -> 'snyk', 'www.bbc.co.uk' -> 'bbc'."""
    labels = [x for x in _normalize_domain(domain).split(".") if x]
    if len(labels) < 2:
        return ""
    labels = labels[:-1]  # drop the top-level domain
    if len(labels) >= 2 and labels[-1] in _SECOND_LEVEL:
        labels = labels[:-1]
    return labels[-1]


def _brand_key(brand: str) -> str:
    return "".join(ch for ch in (brand or "").lower() if ch.isalnum())


def _competitor_owns(source_domain: str, brand: str) -> bool:
    """True when a cited site is the competitor's own site.

    A competitor given as a domain ("snyk.io") matches that domain and its
    subdomains. A competitor given as a name matches only when the site's name
    is exactly the name without spaces or punctuation: "Khan Academy" owns
    khanacademy.org, but "Snyk" does not own stackshare.io/snyk or snykfan.com.
    Names shorter than 3 characters never match, to avoid accidental hits.
    """
    brand = (brand or "").strip()
    if "." in brand and " " not in brand:
        return _is_own_domain(source_domain, {_normalize_domain(brand)})
    key = _brand_key(brand)
    return len(key) >= 3 and _site_name(source_domain) == key


@router.get("/batches/{batch_id}/runs", response_model=list[schemas.PromptExecutionOut])
def list_batch_runs(batch_id: int, db: Session = Depends(get_db), user: UserContext = Depends(get_current_user_optional)):
    batch = db.get(models.TrackingBatch, batch_id)
    if not batch:
        raise HTTPException(404, "Batch not found")
    get_project_or_404(db, batch.project_id, user)
    rows = (
        db.query(models.PromptExecution)
        .options(
            selectinload(models.PromptExecution.brand_mentions),
            selectinload(models.PromptExecution.web_search_results),
            selectinload(models.PromptExecution.search_queries),
            selectinload(models.PromptExecution.analysis),
            selectinload(models.PromptExecution.prompt),
        )
        .filter_by(batch_id=batch_id)
        .all()
    )
    return [execution_out(ex, user) for ex in rows]


# ── Run listings ──────────────────────────────────────────────────────────────
# The old /projects/{id}/results sent every answer with all its sources in one
# response, and each page filtered it in the browser. These endpoints each return
# just what one view needs; the full answer is fetched per run.

_ORDER_TS = func.coalesce(models.PromptExecution.created_at, datetime(1970, 1, 1))


def _project_executions(db: Session, project_id: int):
    return (
        db.query(models.PromptExecution)
        .join(models.Prompt, models.Prompt.id == models.PromptExecution.prompt_id)
        .filter(models.Prompt.project_id == project_id)
    )


def _encode_cursor(created_at, execution_id: int) -> str:
    stamp = (created_at or datetime(1970, 1, 1)).isoformat()
    return base64.urlsafe_b64encode(f"{stamp}|{execution_id}".encode()).decode()


def _decode_cursor(cursor: str) -> tuple[datetime, int]:
    try:
        stamp, raw_id = base64.urlsafe_b64decode(cursor.encode()).decode().split("|", 1)
        return datetime.fromisoformat(stamp), int(raw_id)
    except (ValueError, UnicodeDecodeError, binascii.Error):
        raise HTTPException(422, "Invalid cursor")


@router.get("/projects/{project_id}/runs", response_model=schemas.RunPageOut)
def list_runs(
    project_id: int,
    limit: int = Query(50, ge=1, le=200),
    cursor: str | None = Query(None, description="next_cursor from the previous page"),
    status: str | None = Query(None, description="done, failed, or running (queued/running/in progress)"),
    model: str | None = None,
    prompt_id: int | None = None,
    q: str | None = Query(None, max_length=200, description="Search prompt text and model"),
    date_from: date | None = Query(None, description="Only runs on or after this day"),
    date_to: date | None = Query(None, description="Only runs on or before this day"),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user_optional),
):
    """Answers newest first, a page at a time. Stable while new runs are added."""
    get_project_or_404(db, project_id, user)
    mentioned = (
        exists().where(models.BrandMention.execution_id == models.PromptExecution.id).correlate(models.PromptExecution)
    )
    query = (
        db.query(models.PromptExecution, models.Prompt.text, mentioned.label("mentioned"))
        .join(models.Prompt, models.Prompt.id == models.PromptExecution.prompt_id)
        .filter(models.Prompt.project_id == project_id)
    )
    if status == "running":
        query = query.filter(models.PromptExecution.status.notin_(("done", "failed")))
    elif status:
        query = query.filter(models.PromptExecution.status == status)
    if model:
        query = query.filter(models.PromptExecution.model == model)
    if prompt_id is not None:
        query = query.filter(models.PromptExecution.prompt_id == prompt_id)
    if q and q.strip():
        like = f"%{q.strip()}%"
        query = query.filter(or_(models.Prompt.text.ilike(like), models.PromptExecution.model.ilike(like)))
    if date_from:
        query = query.filter(_ORDER_TS >= datetime.combine(date_from, time.min))
    if date_to:
        query = query.filter(_ORDER_TS < datetime.combine(date_to + timedelta(days=1), time.min))
    if cursor:
        stamp, last_id = _decode_cursor(cursor)
        query = query.filter(
            or_(_ORDER_TS < stamp, and_(_ORDER_TS == stamp, models.PromptExecution.id < last_id))
        )

    rows = query.order_by(_ORDER_TS.desc(), models.PromptExecution.id.desc()).limit(limit + 1).all()
    has_more = len(rows) > limit
    rows = rows[:limit]
    # The run (cycle) each answer belongs to: one click on Run, all engines together.
    batch_ids = {ex.batch_id for ex, _, _ in rows if ex.batch_id}
    cycle_of = (
        dict(db.query(models.TrackingBatch.id, models.TrackingBatch.cycle_id).filter(models.TrackingBatch.id.in_(batch_ids)).all())
        if batch_ids
        else {}
    )
    items = [
        schemas.RunRowOut(
            id=ex.id,
            prompt_id=ex.prompt_id,
            prompt_text=text,
            batch_id=ex.batch_id,
            cycle_id=cycle_of.get(ex.batch_id),
            created_at=ex.created_at,
            round=ex.round,
            status=ex.status,
            error=public_error(ex.error, user),
            model=ex.model,
            answered_by=ex.answered_by,
            duration_ms=ex.duration_ms,
            mentioned=bool(was_mentioned),
        )
        for ex, text, was_mentioned in rows
    ]
    next_cursor = _encode_cursor(rows[-1][0].created_at, rows[-1][0].id) if has_more and rows else None
    return schemas.RunPageOut(items=items, next_cursor=next_cursor)


@router.get("/projects/{project_id}/runs/stats", response_model=schemas.RunStatsOut)
def run_stats(project_id: int, db: Session = Depends(get_db), user: UserContext = Depends(get_current_user_optional)):
    """Counts by status and by engine, for filter chips and headline numbers."""
    get_project_or_404(db, project_id, user)
    base = _project_executions(db, project_id)
    by_status = dict(
        base.with_entities(models.PromptExecution.status, func.count(models.PromptExecution.id))
        .group_by(models.PromptExecution.status)
        .all()
    )
    by_model = {
        (m or "unknown"): n
        for m, n in base.with_entities(models.PromptExecution.model, func.count(models.PromptExecution.id))
        .group_by(models.PromptExecution.model)
        .all()
    }
    return schemas.RunStatsOut(total=sum(by_status.values()), by_status=by_status, by_model=by_model)


@router.get("/projects/{project_id}/runs/by-prompt", response_model=list[schemas.PromptRunStatsOut])
def runs_by_prompt(project_id: int, db: Session = Depends(get_db), user: UserContext = Depends(get_current_user_optional)):
    """One row per prompt that has runs, most recent activity first."""
    get_project_or_404(db, project_id, user)
    has_mention = exists().where(models.BrandMention.execution_id == models.PromptExecution.id).correlate(models.PromptExecution)
    done = models.PromptExecution.status == "done"
    rows = (
        _project_executions(db, project_id)
        .with_entities(
            models.Prompt.id,
            models.Prompt.text,
            func.count(models.PromptExecution.id),
            func.sum(case((done, 1), else_=0)),
            func.sum(case((and_(done, has_mention), 1), else_=0)),
            func.max(models.PromptExecution.created_at),
        )
        .group_by(models.Prompt.id, models.Prompt.text)
        .order_by(func.max(models.PromptExecution.created_at).desc())
        .all()
    )
    return [
        schemas.PromptRunStatsOut(
            prompt_id=pid, text=text, runs=runs, done=int(n_done or 0), mentioned=int(n_mentioned or 0), last_run_at=last
        )
        for pid, text, runs, n_done, n_mentioned, last in rows
    ]


# Days on charts are the user's days in India (IST, UTC+5:30), not UTC days:
# a run at 1:25 AM IST on Dec 10 is 7:55 PM UTC on Dec 9.
LOCAL_DAY_OFFSET_MINUTES = int(os.environ.get("LOCAL_DAY_OFFSET_MINUTES", "330"))


def _local_day(db: Session, column):
    """The calendar day of a UTC timestamp column, in IST."""
    if db.bind.dialect.name == "sqlite":
        return func.date(column, f"{LOCAL_DAY_OFFSET_MINUTES:+d} minutes")
    return func.date(column + text(f"interval '{LOCAL_DAY_OFFSET_MINUTES} minutes'"))


@router.get("/projects/{project_id}/visibility-trend", response_model=list[schemas.TrendPointOut])
def visibility_trend(
    project_id: int,
    days: int = Query(14, ge=1, le=90),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user_optional),
):
    """Brand-mention rate per day over completed answers: the last `days` days that have data."""
    get_project_or_404(db, project_id, user)
    has_mention = exists().where(models.BrandMention.execution_id == models.PromptExecution.id).correlate(models.PromptExecution)
    day = _local_day(db, models.PromptExecution.created_at)
    rows = (
        _project_executions(db, project_id)
        .filter(models.PromptExecution.status == "done", models.PromptExecution.created_at.isnot(None))
        .with_entities(day, func.count(models.PromptExecution.id), func.sum(case((has_mention, 1), else_=0)))
        .group_by(day)
        .order_by(day.desc())
        .limit(days)
        .all()
    )
    return [schemas.TrendPointOut(date=str(d)[:10], total=n, mentioned=int(m or 0)) for d, n, m in reversed(rows)]


@router.get("/projects/{project_id}/visibility-score")
def get_visibility_score(
    project_id: int,
    weeks: int = Query(8, ge=2, le=26),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user_optional),
):
    """The brand's 0-100 GEO visibility score for the last 7 days, the score for each
    of the last `weeks` weeks, the change from the week before, competitor mention
    rates, and competitors that overtook the brand this week.
    How the score is worked out: see app/services/visibility_score.py."""
    project = get_project_or_404(db, project_id, user)
    cache_key = f"project:{project_id}:visibility-score:{weeks}"
    cached = app_cache.get(cache_key)
    if cached is not None:
        return cached
    report = visibility_score.build_report(db, project, weeks=weeks)
    app_cache.set(cache_key, report, ttl_seconds=60.0)
    return report


@router.get("/projects/{project_id}/engine-performance")
def engine_performance(
    project_id: int,
    days: int = Query(30, ge=1, le=180),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user_optional),
):
    """How each AI engine treats the brand: mention rate per engine, per day and per prompt.

    Engines saved under a retired model id are counted under the model that replaced it.
    Answers a backup model wrote while an engine failed stay under that engine, so every
    configured engine shows up; each engine says how many of its answers came from a
    backup ("fallback") and which backups wrote them ("fallback_models").
    """
    project = get_project_or_404(db, project_id, user)
    cache_key = f"project:{project_id}:engine-performance:{days}"
    cached = app_cache.get(cache_key)
    if cached is not None:
        return cached

    E = models.PromptExecution
    has_mention = exists().where(models.BrandMention.execution_id == E.id).correlate(E)
    own_domains = [d.lower().removeprefix("www.") for d in (project.domain or []) if d]
    own_cited = (
        exists().where(
            models.WebSearchResult.execution_id == E.id,
            models.WebSearchResult.cited.is_(True),
            func.lower(models.WebSearchResult.domain).in_(own_domains),
        ).correlate(E)
        if own_domains
        else None
    )
    since = datetime.utcnow() - timedelta(days=days)
    columns = [
        E.answered_by,
        E.model,
        E.prompt_id,
        _local_day(db, E.created_at),
        case((has_mention, 1), else_=0),
        models.ExecutionAnalysis.target_sentiment,
    ]
    if own_cited is not None:
        columns.append(case((own_cited, 1), else_=0))
    rows = (
        _project_executions(db, project_id)
        .outerjoin(models.ExecutionAnalysis, models.ExecutionAnalysis.execution_id == E.id)
        .filter(E.status == "done", E.created_at >= since)
        .with_entities(*columns)
        .all()
    )

    def blank():
        return {
            "answers": 0, "mentioned": 0, "own_cited": 0, "positive": 0, "neutral": 0, "negative": 0,
            "fallback": 0, "fallback_models": [],
        }

    engines: dict[str, dict] = {}
    by_day: dict[str, dict] = {}
    by_prompt: dict[int, dict] = {}
    fallback_answers = 0
    for answered_by, *row in rows:
        model = current_model(row[0] or MODEL)
        prompt_id, day, mentioned, sentiment = row[1], str(row[2])[:10], int(row[3] or 0), row[4]
        cited = int(row[5] or 0) if own_cited is not None else 0
        e = engines.setdefault(model, blank())
        e["answers"] += 1
        if answered_by:
            fallback_answers += 1
            e["fallback"] += 1
            if answered_by not in e["fallback_models"]:
                e["fallback_models"].append(answered_by)
        e["mentioned"] += mentioned
        e["own_cited"] += cited
        if sentiment in ("positive", "neutral", "negative"):
            e[sentiment] += 1
        d = by_day.setdefault(day, {"date": day, "answers": 0, "mentioned": 0, "engines": {}})
        d["answers"] += 1
        d["mentioned"] += mentioned
        de = d["engines"].setdefault(model, {"answers": 0, "mentioned": 0})
        de["answers"] += 1
        de["mentioned"] += mentioned
        pr = by_prompt.setdefault(prompt_id, {"prompt_id": prompt_id, "answers": 0, "mentioned": 0, "engines": {}})
        pr["answers"] += 1
        pr["mentioned"] += mentioned
        pe = pr["engines"].setdefault(model, {"answers": 0, "mentioned": 0})
        pe["answers"] += 1
        pe["mentioned"] += mentioned
        if answered_by:
            pe["fallback"] = pe.get("fallback", 0) + 1

    texts = dict(db.query(models.Prompt.id, models.Prompt.text).filter(models.Prompt.id.in_(list(by_prompt) or [0])).all())
    for pid, pr in by_prompt.items():
        pr["text"] = texts.get(pid, f"Prompt #{pid}")

    order = {m: i for i, m in enumerate(SUPPORTED_MODELS)}
    result = {
        "days": days,
        "answers": len(rows),
        "fallback_answers": fallback_answers,
        "mentioned": sum(e["mentioned"] for e in engines.values()),
        "engines": [
            {"model": m, **v}
            for m, v in sorted(engines.items(), key=lambda kv: (order.get(kv[0], 99), kv[0]))
        ],
        "trend": [by_day[k] for k in sorted(by_day)],
        "prompts": sorted(by_prompt.values(), key=lambda p: (-p["answers"], p["prompt_id"])),
    }
    app_cache.set(cache_key, result, ttl_seconds=60.0)
    return result


@router.get("/projects/{project_id}/sources", response_model=list[schemas.SourcePageOut])
def source_pages(
    project_id: int,
    limit: int = Query(500, ge=1, le=2000),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user_optional),
):
    """One row per web page the engines read, most-cited first."""
    get_project_or_404(db, project_id, user)
    cited = func.sum(case((models.WebSearchResult.cited.is_(True), 1), else_=0))
    retrieved = func.count(models.WebSearchResult.id)
    rows = (
        db.query(
            models.WebSearchResult.url,
            func.max(models.WebSearchResult.title),
            func.max(models.WebSearchResult.domain),
            retrieved,
            cited,
            func.max(models.PromptExecution.created_at),
        )
        .join(models.PromptExecution, models.PromptExecution.id == models.WebSearchResult.execution_id)
        .join(models.Prompt, models.Prompt.id == models.PromptExecution.prompt_id)
        .filter(models.Prompt.project_id == project_id)
        .group_by(models.WebSearchResult.url)
        .order_by(cited.desc(), retrieved.desc())
        .limit(limit)
        .all()
    )
    return [
        schemas.SourcePageOut(url=url, title=title, domain=domain or "", retrieved=n, cited=int(c or 0), last_seen=last)
        for url, title, domain, n, c, last in rows
    ]


@router.get("/executions/{execution_id}", response_model=schemas.PromptExecutionOut)
def get_execution(execution_id: int, db: Session = Depends(get_db), user: UserContext = Depends(get_current_user_optional)):
    """One answer with everything behind it: searches, pages, mentions and analysis."""
    execution = (
        db.query(models.PromptExecution)
        .options(
            selectinload(models.PromptExecution.brand_mentions),
            selectinload(models.PromptExecution.web_search_results),
            selectinload(models.PromptExecution.search_queries),
            selectinload(models.PromptExecution.analysis),
            selectinload(models.PromptExecution.prompt),
        )
        .filter(models.PromptExecution.id == execution_id)
        .first()
    )
    if not execution:
        raise HTTPException(404, "Run not found")
    get_project_or_404(db, execution.prompt.project_id, user)
    # Lets a run link open in the right project.
    execution.project_id = execution.prompt.project_id
    return execution_out(execution, user)


@router.delete("/executions/{execution_id}", status_code=200)
def delete_execution(execution_id: int, db: Session = Depends(get_db), user: UserContext = Depends(get_current_user_optional)):
    execution = db.get(models.PromptExecution, execution_id)
    if not execution:
        raise HTTPException(404, "Execution not found")
    prompt = db.get(models.Prompt, execution.prompt_id) if execution.prompt_id else None
    if prompt:
        get_project_or_404(db, prompt.project_id, user)
    batch_id = execution.batch_id
    db.query(models.SearchQuery).filter_by(execution_id=execution.id).delete()
    db.query(models.WebSearchResult).filter_by(execution_id=execution.id).delete()
    db.query(models.BrandMention).filter_by(execution_id=execution.id).delete()
    db.query(models.ExecutionAnalysis).filter_by(execution_id=execution.id).delete()
    db.delete(execution)
    db.commit()

    if batch_id:
        remaining = db.query(models.PromptExecution).filter_by(batch_id=batch_id).count()
        if remaining == 0:
            db.query(models.TrackingBatch).filter_by(id=batch_id).delete()
            db.commit()

    # Invalidate cache for the prompt's project
    if prompt:
        app_cache.invalidate_prefix(f"project:{prompt.project_id}")

    return {"message": "Execution deleted successfully", "deleted_id": execution_id}


@router.delete("/projects/{project_id}/results")
def clear_project_results(project_id: int, db: Session = Depends(get_db), user: UserContext = Depends(get_current_user_optional)):
    """Deletes all executions (and cascaded search queries, results, mentions, analyses) for a project."""
    get_project_or_404(db, project_id, user)
    # Only past results: a run still in progress keeps all of its batches and
    # answers, the engines that already finished included, until the whole run ends.
    live_cycles = {
        c.id
        for c in db.query(models.TrackingCycle).filter(
            models.TrackingCycle.project_id == project_id,
            models.TrackingCycle.status.in_(("queued", "running")),
        )
    }
    live_batches = {
        b.id
        for b in db.query(models.TrackingBatch).filter(models.TrackingBatch.project_id == project_id)
        if b.status in ("queued", "running") or (b.cycle_id and b.cycle_id in live_cycles)
    }
    executions = [
        ex
        for ex in db.query(models.PromptExecution)
        .join(models.Prompt)
        .filter(models.Prompt.project_id == project_id)
        .all()
        if ex.batch_id not in live_batches and ex.status not in ("queued", "running")
    ]
    for ex in executions:
        db.query(models.SearchQuery).filter_by(execution_id=ex.id).delete()
        db.query(models.WebSearchResult).filter_by(execution_id=ex.id).delete()
        db.query(models.BrandMention).filter_by(execution_id=ex.id).delete()
        db.query(models.ExecutionAnalysis).filter_by(execution_id=ex.id).delete()
        db.delete(ex)

    db.query(models.TrackingBatch).filter(
        models.TrackingBatch.project_id == project_id, models.TrackingBatch.id.notin_(live_batches or {-1})
    ).delete(synchronize_session=False)
    db.commit()
    app_cache.invalidate_prefix(f"project:{project_id}")
    return {"message": "All execution results cleared successfully", "cleared_count": len(executions)}


@router.get("/projects/{project_id}/summary", response_model=schemas.SummaryOut)
def project_summary(project_id: int, db: Session = Depends(get_db), user: UserContext = Depends(get_current_user_optional)):
    get_project_or_404(db, project_id, user)
    cache_key = f"project:{project_id}:summary"
    cached = app_cache.get(cache_key)
    if cached is not None:
        return cached

    project = db.get(models.Project, project_id)
    target_domains = (
        {_normalize_domain(d) for d in (project.domain or [])} if project else set()
    )

    executions = (
        db.query(models.PromptExecution)
        .options(
            selectinload(models.PromptExecution.brand_mentions),
            selectinload(models.PromptExecution.web_search_results),
            selectinload(models.PromptExecution.search_queries),
            selectinload(models.PromptExecution.analysis),
            selectinload(models.PromptExecution.prompt),
        )
        .join(models.Prompt)
        .filter(models.Prompt.project_id == project_id, models.PromptExecution.status == "done")
        .all()
    )
    total = len(executions)
    if total == 0:
        return schemas.SummaryOut(
            total_runs=0,
            mentioned_count=0,
            visibility_percentage=0.0,
            own_domain_retrieved_count=0,
            own_domain_cited_count=0,
            own_domain_citation_percentage=0.0,
            sentiment_breakdown={},
            top_competitors=[],
        )

    mentioned = [e for e in executions if e.brand_mentions]
    own_domain_retrieved = 0
    own_domain_cited = 0
    sentiments: dict[str, int] = {}
    # Rival spellings are grouped as the page loads; stored answers are unchanged.
    answer_rivals: list[list[str]] = []

    for e in executions:
        has_retrieved = False
        has_cited = False
        for s in e.web_search_results:
            if _is_own_domain(s.domain, target_domains):
                has_retrieved = True
                if s.cited:
                    has_cited = True

        if has_retrieved:
            own_domain_retrieved += 1
        if has_cited:
            own_domain_cited += 1

        if e.analysis:
            sentiments[e.analysis.target_sentiment] = (
                sentiments.get(e.analysis.target_sentiment, 0) + 1
            )
            answer_rivals.append([c for c in (e.analysis.other_brands or []) if isinstance(c, str)])

    grouper = rivals.for_project(db, project, answer_rivals) if project else rivals.RivalGrouper()
    competitor_counts = rivals.count_answers(answer_rivals, grouper)
    shown = rivals.display_names(answer_rivals, grouper, project.competitors if project else ())
    top_competitors = sorted(competitor_counts.items(), key=lambda x: (-x[1], shown.get(x[0], x[0])))

    # Every spelling of a rival, so any of them can claim its own site.
    spellings: dict[str, set[str]] = {g: {shown.get(g, g)} for g in competitor_counts}
    for names in answer_rivals:
        for n in names:
            g = grouper.group(n)
            if g in spellings:
                spellings[g].add(n.strip())

    # Answers that cite at least one page from each competitor's own site.
    competitor_cited: dict[str, int] = {g: 0 for g in competitor_counts}
    for e in executions:
        cited_domains = {s.domain for s in e.web_search_results if s.cited and s.domain}
        if not cited_domains:
            continue
        for g in competitor_cited:
            if any(_competitor_owns(d, n) for d in cited_domains for n in spellings[g]):
                competitor_cited[g] += 1

    summary_result = schemas.SummaryOut(
        total_runs=total,
        mentioned_count=len(mentioned),
        visibility_percentage=round(len(mentioned) / total * 100, 1),
        own_domain_retrieved_count=own_domain_retrieved,
        own_domain_cited_count=own_domain_cited,
        own_domain_citation_percentage=round(own_domain_cited / total * 100, 1),
        sentiment_breakdown=sentiments,
        top_competitors=[
            {"brand": shown.get(g, g), "count": c, "cited": competitor_cited.get(g, 0)} for g, c in top_competitors
        ],
    )
    app_cache.set(cache_key, summary_result, ttl_seconds=60.0)
    return summary_result


@router.get(
    "/projects/{project_id}/citations", response_model=list[schemas.DomainStatsOut]
)
def project_citations(project_id: int, db: Session = Depends(get_db), user: UserContext = Depends(get_current_user_optional)):
    get_project_or_404(db, project_id, user)
    cache_key = f"project:{project_id}:citations"
    cached = app_cache.get(cache_key)
    if cached is not None:
        return cached

    sources = (
        db.query(models.WebSearchResult)
        .join(models.PromptExecution)
        .join(models.Prompt)
        .filter(models.Prompt.project_id == project_id)
        .all()
    )
    domain_stats: dict[str, dict] = {}
    for s in sources:
        entry = domain_stats.setdefault(s.domain, {"retrieved": 0, "cited": 0})
        entry["retrieved"] += 1
        if s.cited:
            entry["cited"] += 1

    result = [
        schemas.DomainStatsOut(domain=d, retrieved=v["retrieved"], cited=v["cited"])
        for d, v in sorted(domain_stats.items(), key=lambda x: -x[1]["cited"])
    ]
    app_cache.set(cache_key, result, ttl_seconds=60.0)
    return result


@router.get(
    "/projects/{project_id}/gap-analysis",
    response_model=schemas.GapAnalysisReportOut,
)
def get_project_gap_analysis(project_id: int, db: Session = Depends(get_db), user: UserContext = Depends(get_current_user_optional)):
    """Performs adversarial gap analysis on this project's LLM search results."""
    get_project_or_404(db, project_id, user)
    cache_key = f"project:{project_id}:gap-analysis"
    cached = app_cache.get(cache_key)
    if cached is not None:
        return cached

    project = db.get(models.Project, project_id)
    if not project:
        raise HTTPException(404, "Project not found")

    report = generate_gap_analysis(db, project)
    app_cache.set(cache_key, report, ttl_seconds=60.0)
    return report


@router.post(
    "/projects/{project_id}/compare-models",
    response_model=schemas.MultiLLMComparisonReportOut,
)
def compare_models(
    project_id: int,
    payload: schemas.MultiLLMCompareRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user_optional),
):
    """
    Evaluates a single prompt concurrently across 4 distinct AI reasoning engines:
    OpenAI, Google Gemini, Anthropic Claude, and Meta Llama / Groq.
    Extracts brand mention presence, rank position, sentiment, citations, and latency per engine.
    """
    project = get_project_or_404(db, project_id, user)

    prompt_text = ""
    prompt_id = payload.prompt_id

    if prompt_id is not None:
        p = db.get(models.Prompt, prompt_id)
        if not p or p.project_id != project_id:
            raise HTTPException(404, detail="Prompt not found in this project")
        prompt_text = p.text
    if not prompt_text and payload.prompt_text:
        prompt_text = payload.prompt_text.strip()

    if not prompt_text:
        # Fallback to first project prompt if available
        first_prompt = db.query(models.Prompt).filter_by(project_id=project_id).first()
        if first_prompt:
            prompt_id = first_prompt.id
            prompt_text = first_prompt.text
        else:
            raise HTTPException(400, "No prompt text or prompt_id provided, and project has no prompts.")

    from app.auth import byok_covers

    keys = keystore.keys_for(request, db, user)
    preset_models = [p["model_id"] for p in COMPARISON_PRESETS]
    # Compare on the engines the user's own keys cover (all of them for the admin).
    covered = preset_models if user.is_admin else [m for m in preset_models if byok_covers([m], keys)]
    user_keys = trial.authorize_own_keys_only(user, keys, covered or preset_models, "Model comparison")

    return compare_prompt_across_models(
        prompt_text=prompt_text,
        brand_name=project.brand_name,
        aliases=project.aliases,
        prompt_id=prompt_id,
        user_keys=user_keys,
        models=covered or None,
    )


@router.post(
    "/intent/classify",
    response_model=schemas.IntentClassificationOut,
)
def classify_intent(payload: schemas.IntentClassificationRequest):
    """Classifies a search prompt into the 5 GEO intent buckets."""
    classification = classify_prompt_intent(payload.text)
    return schemas.IntentClassificationOut(
        intent=classification.intent,
        display_name=classification.display_name,
        confidence=classification.confidence,
        description=classification.description,
        signals_detected=classification.signals_detected,
    )

