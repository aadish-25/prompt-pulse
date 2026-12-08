"""
PromptPulse Multi-LLM Side-by-Side Comparison Engine.

Evaluates a single target prompt concurrently across 4 distinct AI reasoning engines:
- OpenAI (GPT-4o Mini / GPT-4o)
- Google Gemini (Gemini 2.5 Flash)
- Anthropic Claude (Claude 3.5 Haiku)
- Perplexity / Sonar (Deep Web Search Reasoning)

Extracts brand mention presence, rank position, sentiment, citations, and latency per engine.
"""
import re
import time
import concurrent.futures
from pydantic import BaseModel
from app.config import ENGINES, resolve_llm
from app.core.model_health import call_with_fallback
from app.core.retry import with_retries
from app.services.extraction import analyze_answer, find_target_mentions
from app.logger import logger, log_span


class ModelEvaluationResult(BaseModel):
    model_id: str
    display_name: str
    provider: str
    mentioned: bool
    rank: int | None
    sentiment: str  # "positive" | "neutral" | "negative" | "not_mentioned"
    summary: str
    full_response: str
    citations: list[str]
    latency_ms: float
    error: str | None = None


class MultiLLMComparisonReport(BaseModel):
    prompt_id: int | None
    prompt_text: str
    brand_name: str
    models_evaluated: int
    models_mentioning_brand: int
    visibility_score_pct: float
    evaluations: list[ModelEvaluationResult]


# Model Lab asks every tracked engine, in the order the UI lists them.
COMPARISON_PRESETS = [
    {"model_id": e["model"], "display_name": e["name"], "provider": e["maker"]} for e in ENGINES
]


_LIST_ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)]|#{1,6})\s+")


def list_position(answer: str, names: list[str]) -> int | None:
    """Where the brand sits among the answer's list items (1 = first item listed),
    or None when it is mentioned only in running text."""
    position = 0
    for line in answer.splitlines():
        if not _LIST_ITEM.match(line):
            continue
        position += 1
        if any(re.search(rf"\b{re.escape(n)}\b", line, flags=re.IGNORECASE) for n in names):
            return position
    return None


def _evaluate_single_model(
    preset: dict,
    prompt_text: str,
    brand_name: str,
    aliases: list[str],
    user_keys: dict[str, str] | None = None,
    timeout_secs: float = 25.0,
) -> ModelEvaluationResult:
    start_time = time.perf_counter()
    model_id = preset["model_id"]
    display_name = preset["display_name"]
    provider = preset["provider"]

    try:
        messages = [
            {
                "role": "system",
                "content": (
                    "You are a helpful, objective research assistant. Answer the user prompt directly, "
                    "recommending the most reputable, high-performing tools or solutions. "
                    "Include relevant links, product names, and brief pros/cons where appropriate."
                ),
            },
            {"role": "user", "content": prompt_text},
        ]

        response, _used = call_with_fallback(
            model_id,
            user_keys,
            lambda candidate, client, clean_model: with_retries(
                lambda: client.chat.completions.create(
                    model=clean_model,
                    messages=messages,
                    temperature=0.3,
                    max_tokens=600,
                    timeout=timeout_secs,
                ),
                label=f"compare {candidate}",
            ),
        )

        latency_ms = (time.perf_counter() - start_time) * 1000.0
        content = response.choices[0].message.content or ""

        names = [brand_name] + [a for a in (aliases or []) if a]
        mentioned = bool(find_target_mentions(content, brand_name, aliases or []))
        rank = list_position(content, names) if mentioned else None

        # Sentiment toward the brand itself, read by the analysis model; not a
        # count of words like "expensive" anywhere in the answer.
        sentiment = "not_mentioned"
        if mentioned:
            try:
                sentiment = analyze_answer(content, brand_name, model=model_id, user_keys=user_keys).target_sentiment
            except Exception as exc:  # the answer itself is still worth showing
                logger.warning(f"[MULTI-LLM] Sentiment analysis failed for {display_name}: {exc}")
                sentiment = "neutral"

        citations = re.findall(r"https?://[^\s)\]]+", content)[:5]

        # Concise summary (first 240 chars)
        summary = content[:240].strip() + ("..." if len(content) > 240 else "")

        return ModelEvaluationResult(
            model_id=model_id,
            display_name=display_name,
            provider=provider,
            mentioned=mentioned,
            rank=rank,
            sentiment=sentiment,
            summary=summary,
            full_response=content,
            citations=citations,
            latency_ms=round(latency_ms, 1),
            error=None,
        )

    except Exception as exc:
        latency_ms = (time.perf_counter() - start_time) * 1000.0
        logger.warning(f"[MULTI-LLM] Evaluation failed for {display_name}: {exc}")
        return ModelEvaluationResult(
            model_id=model_id,
            display_name=display_name,
            provider=provider,
            mentioned=False,
            rank=None,
            sentiment="not_mentioned",
            summary="",
            full_response="",
            citations=[],
            latency_ms=round(latency_ms, 1),
            error=str(exc),
        )


def compare_prompt_across_models(
    prompt_text: str,
    brand_name: str,
    aliases: list[str] | None = None,
    prompt_id: int | None = None,
    user_keys: dict[str, str] | None = None,
    models: list[str] | None = None,
) -> MultiLLMComparisonReport:
    """Runs the prompt simultaneously across the comparison models (all, or `models`)."""
    presets = [p for p in COMPARISON_PRESETS if models is None or p["model_id"] in models]
    with log_span("multi_llm_comparison", prompt=prompt_text[:40], brand=brand_name):
        evaluations: list[ModelEvaluationResult] = []

        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, len(presets))) as executor:
            future_to_preset = {
                executor.submit(
                    _evaluate_single_model,
                    preset,
                    prompt_text,
                    brand_name,
                    aliases or [],
                    user_keys,
                ): preset
                for preset in presets
            }

            for future in concurrent.futures.as_completed(future_to_preset):
                try:
                    res = future.result()
                    evaluations.append(res)
                except Exception as exc:
                    preset = future_to_preset[future]
                    evaluations.append(
                        ModelEvaluationResult(
                            model_id=preset["model_id"],
                            display_name=preset["display_name"],
                            provider=preset["provider"],
                            mentioned=False,
                            rank=None,
                            sentiment="not_mentioned",
                            summary="",
                            full_response="",
                            citations=[],
                            latency_ms=0.0,
                            error=str(exc),
                        )
                    )

        # Sort evaluations according to original preset order
        order_map = {p["display_name"]: i for i, p in enumerate(COMPARISON_PRESETS)}
        evaluations.sort(key=lambda x: order_map.get(x.display_name, 99))

        models_count = len(evaluations)
        mention_count = sum(1 for e in evaluations if e.mentioned)
        visibility_score = round((mention_count / models_count * 100.0), 1) if models_count > 0 else 0.0

        return MultiLLMComparisonReport(
            prompt_id=prompt_id,
            prompt_text=prompt_text,
            brand_name=brand_name,
            models_evaluated=models_count,
            models_mentioning_brand=mention_count,
            visibility_score_pct=visibility_score,
            evaluations=evaluations,
        )
