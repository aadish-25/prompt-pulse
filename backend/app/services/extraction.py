import re
import difflib
from typing import Literal
from pydantic import BaseModel
import os

from app.config import MODEL, has_trial_key, resolve_llm
from app.trial import is_trial
from app.services.structured_output import structured_completion
from app.core.model_health import call_with_fallback, fallbacks_for
from app.logger import logger, log_span


class ExtractedBrandMention(BaseModel):
    sentence: str
    matched_as: str


class ExtractionResult(BaseModel):
    other_brands: list[str]
    target_sentiment: Literal["positive", "neutral", "negative", "not_mentioned"]
    target_remark: str


EXTRACTION_SYSTEM_PROMPT = (
    "Analyze this product answer for brand {target_brand}.\n"
    "1. List all OTHER competitor brands mentioned (exclude {target_brand} and typos of it). "
    "Write each name short, without Co., Company, Motor(s), Inc or Ltd.\n"
    "2. Judge sentiment toward {target_brand}: positive, neutral, negative, or not_mentioned.\n"
    "3. One concise sentence remark explaining the judgment."
)


# A small, very fast model for reading answers. The analysis is a short
# classification task; running it on the tracked engine made it the slowest step.
FAST_ANALYSIS_MODEL = os.environ.get("ANALYSIS_MODEL", "GROQ: openai/gpt-oss-20b")


def analysis_model(engine: str, user_keys=None) -> str:
    """The model that reads an answer, billed the same way as the run:
    the trial's own key on the free trial, the user's key when they brought one
    (their tracked engine if they have no Groq key), the server key otherwise."""
    keys = user_keys or {}
    if is_trial(keys):
        return FAST_ANALYSIS_MODEL if has_trial_key(FAST_ANALYSIS_MODEL) else engine
    if keys.get("groq"):
        return FAST_ANALYSIS_MODEL
    if any(v for k, v in keys.items() if k != "tavily"):
        return engine
    return FAST_ANALYSIS_MODEL if os.environ.get("GROQ_API_KEY", "").strip() else engine


def find_target_mentions(
    answer: str, brand_name: str, aliases: list[str]
) -> list[ExtractedBrandMention]:
    results: list[ExtractedBrandMention] = []
    names_to_check = [brand_name] + (aliases or [])

    for line in answer.splitlines():
        clean_line = line.strip()
        if not clean_line:
            continue
        matched = False
        for name in names_to_check:
            if re.search(rf"\b{re.escape(name)}\b", clean_line, flags=re.IGNORECASE):
                results.append(ExtractedBrandMention(sentence=clean_line, matched_as=name))
                matched = True
                break

        if not matched and len(brand_name) >= 4:
            brand_lower = brand_name.lower()
            for token in re.findall(r"\b[A-Za-z0-9\-_]{4,}\b", clean_line):
                token_lower = token.lower()
                # A piece of the brand name is an ordinary word, not the brand:
                # "course" is not Coursera, "Schools" is not W3Schools.
                if len(token_lower) < len(brand_lower) and token_lower in brand_lower:
                    continue
                if difflib.SequenceMatcher(None, token_lower, brand_lower).ratio() >= 0.82:
                    results.append(ExtractedBrandMention(sentence=clean_line, matched_as=token))
                    break

    return results


def analyze_answer(
    answer: str,
    target_brand: str,
    model: str | None = None,
    user_keys: dict[str, str] | None = None,
) -> ExtractionResult:
    with log_span("analyze_answer", brand=target_brand, model=model or MODEL):
        engine = model or MODEL
        messages = [
            {"role": "system", "content": EXTRACTION_SYSTEM_PROMPT.format(target_brand=target_brand)},
            {"role": "user", "content": answer},
        ]
        result = None
        fast = analysis_model(engine, user_keys)
        # A small model sometimes writes JSON that doesn't fit; the engine's backup
        # models get a turn before the analysis gives up.
        chain = list(dict.fromkeys((fast, engine, *fallbacks_for(engine)[:2])))
        for raw_model in chain:
            try:
                # Same key pool, cooldowns and backup models as the answer itself:
                # a spent key must not fail an answer that was already written.
                result, _used = call_with_fallback(
                    raw_model,
                    user_keys,
                    lambda candidate, client, clean_model: structured_completion(
                        client=client,
                        model=clean_model,
                        messages=messages,
                        response_model=ExtractionResult,
                        max_tokens=1500 if candidate.upper().startswith("OR") else 800,
                        raw_model=candidate,
                    ),
                )
                break
            except Exception as exc:
                if raw_model == chain[-1]:
                    raise
                logger.warning(f"[EXTRACTION] {raw_model} failed ({type(exc).__name__}); trying the next model")

        # Safety net: strip target brand and close typos from competitor list
        result.other_brands = [
            b for b in result.other_brands
            if b.lower() != target_brand.lower()
            and (len(target_brand) < 4 or difflib.SequenceMatcher(None, b.lower(), target_brand.lower()).ratio() < 0.82)
        ]

        logger.info(
            f"[EXTRACTION] Brand: {target_brand} | Sentiment: {result.target_sentiment} | "
            f"Competitors: {result.other_brands}"
        )
        return result
