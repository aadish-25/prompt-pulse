from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session, selectinload
from app.db import get_db
from app import models, schemas
from app.core.cache import app_cache
from app.auth import (
    get_byok_keys_from_request,
    get_current_user_optional,
    UserContext,
    byok_covers,
    charge_untracked_llm_calls,
)
from app.api.projects import get_project_or_404
from app.services.gap_analysis import generate_gap_analysis
from app.services.multi_llm import COMPARISON_PRESETS, compare_prompt_across_models
from app.services.intent import classify_prompt_intent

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


@router.get("/batches/{batch_id}/runs", response_model=list[schemas.PromptExecutionOut])
def list_batch_runs(batch_id: int, db: Session = Depends(get_db), user: UserContext = Depends(get_current_user_optional)):
    batch = db.get(models.TrackingBatch, batch_id)
    if not batch:
        raise HTTPException(404, "Batch not found")
    get_project_or_404(db, batch.project_id, user)
    return (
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


@router.get("/projects/{project_id}/results", response_model=list[schemas.PromptExecutionOut])
def project_results(
    project_id: int, round: int | None = Query(None), db: Session = Depends(get_db), user: UserContext = Depends(get_current_user_optional)
):
    get_project_or_404(db, project_id, user)
    q = (
        db.query(models.PromptExecution)
        .options(
            selectinload(models.PromptExecution.brand_mentions),
            selectinload(models.PromptExecution.web_search_results),
            selectinload(models.PromptExecution.search_queries),
            selectinload(models.PromptExecution.analysis),
            selectinload(models.PromptExecution.prompt),
        )
        .join(models.Prompt)
        .filter(models.Prompt.project_id == project_id)
    )
    if round is not None:
        q = q.filter(models.PromptExecution.round == round)
    results = q.all()
    # Newest first. Sorting by batch_id pushed single runs (batch_id NULL) to the end.
    results.sort(key=lambda x: (x.created_at is not None, x.created_at, x.id), reverse=True)
    return results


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
    executions = (
        db.query(models.PromptExecution)
        .join(models.Prompt)
        .filter(models.Prompt.project_id == project_id)
        .all()
    )
    for ex in executions:
        db.query(models.SearchQuery).filter_by(execution_id=ex.id).delete()
        db.query(models.WebSearchResult).filter_by(execution_id=ex.id).delete()
        db.query(models.BrandMention).filter_by(execution_id=ex.id).delete()
        db.query(models.ExecutionAnalysis).filter_by(execution_id=ex.id).delete()
        db.delete(ex)

    db.query(models.TrackingBatch).filter_by(project_id=project_id).delete()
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
    competitor_counts: dict[str, int] = {}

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
            for c in e.analysis.other_brands:
                competitor_counts[c] = competitor_counts.get(c, 0) + 1

    top_competitors = sorted(competitor_counts.items(), key=lambda x: -x[1])

    summary_result = schemas.SummaryOut(
        total_runs=total,
        mentioned_count=len(mentioned),
        visibility_percentage=round(len(mentioned) / total * 100, 1),
        own_domain_retrieved_count=own_domain_retrieved,
        own_domain_cited_count=own_domain_cited,
        own_domain_citation_percentage=round(own_domain_cited / total * 100, 1),
        sentiment_breakdown=sentiments,
        top_competitors=[{"brand": b, "count": c} for b, c in top_competitors],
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

    user_keys = get_byok_keys_from_request(request)
    preset_models = [p["model_id"] for p in COMPARISON_PRESETS]
    charge_untracked_llm_calls(
        db, project_id, user, byok_covers(preset_models, user_keys), len(preset_models)
    )

    return compare_prompt_across_models(
        prompt_text=prompt_text,
        brand_name=project.brand_name,
        aliases=project.aliases,
        prompt_id=prompt_id,
        user_keys=user_keys,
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

