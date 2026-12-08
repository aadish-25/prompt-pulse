import os
from dotenv import load_dotenv
from openai import OpenAI
from app.logger import logger

load_dotenv()

DATABASE_URL = os.environ.get("DATABASE_URL", "")
ROUNDS = 1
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
ENGINES = [
    {"model": "OR: openai/gpt-4o-mini", "name": "ChatGPT", "maker": "OpenAI"},
    {"model": "OR: google/gemini-2.5-flash-lite", "name": "Gemini", "maker": "Google"},
    {"model": "OR: meta-llama/llama-3.3-70b-instruct", "name": "Llama", "maker": "Meta"},
    {"model": "OR: deepseek/deepseek-v4-flash", "name": "DeepSeek", "maker": "DeepSeek"},
    {"model": "OR: anthropic/claude-haiku-5.5", "name": "Claude", "maker": "Anthropic"},
    # Perplexity searches the web itself and cannot use our search tool; see llm.run_prompt.
    {"model": "OR: perplexity/sonar", "name": "Perplexity", "maker": "Perplexity"},
]
SUPPORTED_MODELS = [e["model"] for e in ENGINES]

DEFAULT_MODEL = "OR: openai/gpt-4o-mini"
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
RETIRED_MODELS = {
    # Removed by their provider.
    "GROQ: llama-3.3-70b-versatile": "OR: meta-llama/llama-3.3-70b-instruct",
    "GROQ: llama-3.1-8b-instant": "OR: meta-llama/llama-3.3-70b-instruct",
    "GROQ: mixtral-8x7b-32768": "OR: meta-llama/llama-3.3-70b-instruct",
    "OR: google/gemini-2.5-flash": "OR: google/gemini-2.5-flash-lite",
    "OR: anthropic/claude-3.5-sonnet": "OR: anthropic/claude-haiku-5.5",
    "OR: perplexity/sonar-pro": "OR: perplexity/sonar",
    # Engines now reached through OpenRouter instead of a direct provider.
    "GM: gemini-2.5-flash": "OR: google/gemini-2.5-flash-lite",
    "GM: gemini-2.5-flash-lite": "OR: google/gemini-2.5-flash-lite",
    "DS: deepseek-chat": "OR: deepseek/deepseek-v4-flash",
    "DS: deepseek-reasoner": "OR: deepseek/deepseek-v4-flash",
}


def current_model(model_name: str) -> str:
    """The model to call for `model_name`, following RETIRED_MODELS."""
    return RETIRED_MODELS.get((model_name or "").strip(), model_name)


_TRIAL_KEYS = {
    "OR": lambda: DEMO_OPENROUTER_API_KEY,
    "GROQ": lambda: DEMO_GROQ_API_KEY,
    "GM": lambda: DEMO_GEMINI_API_KEY,
}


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
CONCURRENT_WORKERS = 1  # sequential execution to prevent in-flight credit budget exhaustion

# Prompt Variant Generation
DEFAULT_VARIANT_COUNT = 5
MAX_VARIANT_COUNT = 10
