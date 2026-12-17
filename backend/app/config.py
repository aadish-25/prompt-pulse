import os
from dotenv import load_dotenv
from openai import OpenAI
from app.logger import logger

load_dotenv()

DATABASE_URL = os.environ.get("DATABASE_URL", "")
ROUNDS = 1

# The fabricated demo project (scripts/seed_demo_project.py). Its made-up answers
# are left out of every real measurement, such as /admin/observability.
DEMO_PROJECT_NAME = "Fabricated freeCodeCamp"
MAX_SEARCH_STEPS = 5

# Server Provider API Keys (Fallbacks)
OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY", "")
AGENTROUTER_API_KEY = os.environ.get("AGENTROUTER_API_KEY", "")
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")
DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
TAVILY_API_KEY = os.environ.get("TAVILY_API_KEY", "")
CUSTOM_LLM_API_KEY = os.environ.get("LLM_API_KEY", "")
CUSTOM_LLM_BASE_URL = os.environ.get("LLM_BASE_URL", "")
# Dedicated Demo / Free-Tier Keys (Optional Segregation)
DEMO_OPENROUTER_API_KEY = os.environ.get("DEMO_OPENROUTER_API_KEY", "")
DEMO_GROQ_API_KEY = os.environ.get("DEMO_GROQ_API_KEY", "")
DEMO_TAVILY_API_KEY = os.environ.get("DEMO_TAVILY_API_KEY", "")
DEMO_GEMINI_API_KEY = os.environ.get("DEMO_GEMINI_API_KEY", "")

# Base URLs
OPENROUTER_BASE_URL = os.environ.get("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
AGENTROUTER_BASE_URL = os.environ.get("AGENTROUTER_BASE_URL", "https://co.agentrouter.org/v1")
GROQ_BASE_URL = os.environ.get("GROQ_BASE_URL", "https://api.groq.com/openai/v1")
DEEPSEEK_BASE_URL = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1")
# Google's OpenAI-compatible endpoint for Gemini.
GEMINI_BASE_URL = os.environ.get("GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/")

# The AI engines PromptPulse tracks. Every one is reached through OpenRouter,
# under the model each brand sells today (checked with a real tool call on
# 2026-12-08). The UI names them by brand: "ChatGPT", "Gemini" and so on.
# The engines Prompt Pulse tracks. The name is what people see; the model is what
# answers. Most run on free OpenRouter models (":free"), which cost nothing and have
# a daily request allowance per key, instead of paid models that stop once a key's
# credit runs out. Gemini uses Google's own free API key. Swap a model id here for
# the real paid model once a funded key is set; the name and the data stay.
ENGINES = [
    {"model": "GROQ: openai/gpt-oss-120b", "name": "ChatGPT", "maker": "OpenAI"},
    {"model": "GM: gemini-flash-lite-latest", "name": "Perplexity", "maker": "Perplexity"},
    {"model": "GM: gemini-3-flash-preview", "name": "Gemini", "maker": "Google"},
    {"model": "OR: z-ai/glm-5.3:free", "name": "Claude", "maker": "Anthropic"},
    {"model": "GM: gemini-3.5-flash-lite", "name": "AI Mode", "maker": "Google"},
    {"model": "OR: liquid/lfm-3-1.7b:free", "name": "DeepSeek", "maker": "DeepSeek"},
]
SUPPORTED_MODELS = [e["model"] for e in ENGINES]

DEFAULT_MODEL = "GROQ: openai/gpt-oss-120b"
MODEL = DEFAULT_MODEL

# Provider Configuration mapping
PROVIDER_CONFIG = {
    "OR": {
        "name": "openrouter",
        "base_url": OPENROUTER_BASE_URL,
        "server_key": lambda: os.environ.get("OPENROUTER_API_KEY", OPENROUTER_API_KEY) or CUSTOM_LLM_API_KEY,
    },
    "GROQ": {
        "name": "groq",
        "base_url": GROQ_BASE_URL,
        "server_key": lambda: os.environ.get("GROQ_API_KEY", GROQ_API_KEY) or CUSTOM_LLM_API_KEY,
    },
    "AR": {
        "name": "agentrouter",
        "base_url": AGENTROUTER_BASE_URL,
        "server_key": lambda: os.environ.get("AGENTROUTER_API_KEY", AGENTROUTER_API_KEY) or CUSTOM_LLM_API_KEY,
    },
    "GM": {
        "name": "gemini",
        "base_url": GEMINI_BASE_URL,
        # Not LLM_API_KEY: a gateway key is meaningless to Google.
        "server_key": lambda: os.environ.get("GEMINI_API_KEY", GEMINI_API_KEY),
    },
    "DS": {
        "name": "deepseek",
        "base_url": DEEPSEEK_BASE_URL,
        "server_key": lambda: os.environ.get("DEEPSEEK_API_KEY", DEEPSEEK_API_KEY) or CUSTOM_LLM_API_KEY,
    },
}


def mask_key(k: str) -> str:
    if not k:
        return "[empty]"
    if len(k) <= 8:
        return "***"
    return f"{k[:4]}...{k[-4:]}"


def _base_url_for(provider_url: str, is_byok: bool) -> str:
    """
    LLM_BASE_URL redirects requests to a gateway (a proxy in front of the providers).
    A user's own key must never be sent there: whoever runs the gateway would receive
    it. So the override applies only to the server's own keys, and only when the
    gateway's key (LLM_API_KEY) is configured alongside it.
    """
    if CUSTOM_LLM_BASE_URL and CUSTOM_LLM_API_KEY and not is_byok:
        return CUSTOM_LLM_BASE_URL
    return provider_url


# Models a provider has retired, mapped to what now replaces them, so projects
# saved with an old engine keep running.
CHATGPT, PERPLEXITY, GEMINI, CLAUDE, AI_MODE, DEEPSEEK = (e["model"] for e in ENGINES)
RETIRED_MODELS = {
    # Paid models that stop once a key's credit is spent, and models a provider
    # removed: saved settings and past answers move to the engine's current model.
    "OR: openai/gpt-4o-mini": CHATGPT,
    "OR: openai/gpt-4o": CHATGPT,
    "OR: google/gemini-2.5-flash": GEMINI,
    "OR: google/gemini-2.5-flash-lite": GEMINI,
    "GM: gemini-2.5-flash": GEMINI,
    "GM: gemini-2.5-flash-lite": GEMINI,
    "OR: anthropic/claude-haiku-5.5": CLAUDE,
    "OR: anthropic/claude-3.5-sonnet": CLAUDE,
    "OR: perplexity/sonar": PERPLEXITY,
    "OR: perplexity/sonar-pro": PERPLEXITY,
    "OR: deepseek/deepseek-v4-flash": DEEPSEEK,
    "DS: deepseek-chat": DEEPSEEK,
    "DS: deepseek-reasoner": DEEPSEEK,
    # Llama is no longer tracked; its saved selections fall to ChatGPT.
    "OR: meta-llama/llama-3.3-70b-instruct": CHATGPT,
    "GROQ: llama-3.3-70b-versatile": CHATGPT,
    "GROQ: llama-3.1-8b-instant": CHATGPT,
    "GROQ: mixtral-8x7b-32768": CHATGPT,
    # Free NVIDIA models replaced on 2026-12-09: they often returned empty answers
    # (nemotron-3.5-lightning, nemotron-3.5-super-vl) or a provider 400 (ultra).
    "OR: nvidia/nemotron-3.5-super-vl:free": CHATGPT,
    "OR: nvidia/nemotron-3-ultra-550b-a55b:free": CLAUDE,
    "OR: nvidia/nemotron-3.5-lightning:free": DEEPSEEK,
    # flint-v1.1 spent its whole reply budget thinking and wrote nothing (2026-12-09).
    "OR: recursive/flint-v1.1:free": CLAUDE,
    # Replaced on 2026-12-12: it used up OpenRouter's free daily allowance and some answers hung for ~20 min.
    "OR: nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free": CHATGPT,
    # OpenRouter stopped serving it for free on 2026-12-17 (404 "unavailable for free").
    "OR: meta/muse-ember-1.1:free": CLAUDE,
}


def current_model(model_name: str) -> str:
    """The model to call for `model_name`, following RETIRED_MODELS."""
    return RETIRED_MODELS.get((model_name or "").strip(), model_name)


_TRIAL_KEYS = {
    "OR": lambda: DEMO_OPENROUTER_API_KEY,
    "GROQ": lambda: DEMO_GROQ_API_KEY,
    "GM": lambda: DEMO_GEMINI_API_KEY,
}


def _split_keys(value: str) -> list[str]:
    return [k.split(":NOTWORKING")[0].strip() for k in (value or "").split(",") if k.strip() and ":NOTWORKING" not in k]


def server_key_pool(model_name: str) -> list[str]:
    """Extra server keys for a provider (OPENROUTER_API_KEYS, GEMINI_API_KEYS: comma
    separated). Free models have a daily allowance per key, so a rate-limited key
    hands over to the next before the engine falls back to another model."""
    raw = (model_name or "").strip()
    prefix = raw.split(":", 1)[0].strip().upper() if ":" in raw else "OR"
    names = {"OR": "OPENROUTER_API_KEYS", "GM": "GEMINI_API_KEYS"}
    return _split_keys(os.environ.get(names.get(prefix, ""), "")) if prefix in names else []


def has_trial_key(model_name: str) -> bool:
    """Whether the free trial has its own key for the provider this model bills to."""
    raw = (model_name or "").strip()
    prefix = raw.split(":", 1)[0].strip().upper() if ":" in raw else "OR"
    return bool(_TRIAL_KEYS.get(prefix, lambda: "")())


def resolve_llm(
    model_name: str | None = None,
    user_keys: dict[str, str] | None = None,
) -> tuple[OpenAI, str]:
    """
    Returns an OpenAI-compatible client and the bare model id for a prefixed model
    ("GROQ: openai/gpt-oss-120b"). Key order:
      1. the user's own key for that provider;
      2. on a free-trial request (see app.trial.Credentials), the trial key; a missing
         trial key raises TrialNotConfigured instead of spending the main keys;
      3. otherwise the main server key.
    """
    from app.trial import TrialNotConfigured, is_trial

    raw = current_model((model_name or MODEL or DEFAULT_MODEL).strip())
    user_keys = user_keys if user_keys is not None else {}
    trial = is_trial(user_keys)

    if ":" in raw:
        prefix, clean_model = (part.strip() for part in raw.split(":", 1))
        prefix = prefix.upper()
        cfg = PROVIDER_CONFIG.get(prefix)
    else:
        # Unprefixed ids go to OpenRouter.
        prefix, clean_model, cfg = "OR", raw, PROVIDER_CONFIG["OR"]
    if cfg is None:
        prefix, clean_model, cfg = "OR", raw, PROVIDER_CONFIG["OR"]

    chosen_key = user_keys.get(cfg["name"]) or user_keys.get(prefix.lower())
    source = "user key"
    if not chosen_key and trial:
        chosen_key = _TRIAL_KEYS.get(prefix, lambda: "")()
        source = "trial key"
        if not chosen_key:
            logger.error(f"[LLM RESOLVE] Free trial has no key for {prefix}; refusing to use the main key")
            raise TrialNotConfigured("The free trial isn't set up for this engine yet. Try another engine, or add your own key.")
    if not chosen_key:
        chosen_key = cfg["server_key"]()
        source = "server key"

    logger.info(f"[LLM RESOLVE] Provider: {prefix} ({clean_model}) | Source: {source} | Key: {mask_key(chosen_key)}")
    # max_retries=0: retries follow app.core.retry (1 attempt + 2 retries), not the SDK's own.
    client = OpenAI(
        base_url=_base_url_for(cfg["base_url"], source == "user key"),
        api_key=chosen_key or "no-key",
        max_retries=0,
        timeout=90,
    )
    return client, clean_model


def get_llm_client(model_name: str | None = None, user_keys: dict[str, str] | None = None) -> OpenAI:
    client, _ = resolve_llm(model_name, user_keys=user_keys)
    return client


def normalize_model_for_provider(model_name: str) -> str:
    _, clean = resolve_llm(model_name)
    return clean


# Search ground enforcement
FORCE_MIN_SEARCHES = True  # when True, model must search at least MIN_SEARCHES times
MIN_SEARCHES = 3  # minimum searches floor

# Batch Execution Concurrency
CONCURRENT_WORKERS = 1  # sequential execution to prevent in-flight credit budget exhaustion (PARALLEL_ENGINES=OFF; see services/parallelism.py)

# Prompt Variant Generation
DEFAULT_VARIANT_COUNT = 5
MAX_VARIANT_COUNT = 10
