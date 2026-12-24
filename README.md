# PromptPulse

**See how AI assistants talk about your brand.** PromptPulse asks ChatGPT-, Gemini-, Perplexity-, Claude-, AI Mode- and DeepSeek-style engines the questions your customers ask, keeps every answer with the web pages it was built from, and tracks whether your brand is mentioned, how it is ranked and described, which competitors appear instead, and whose pages get cited.

It is a full-stack app: a React workspace, a FastAPI backend that runs on Vercel as one serverless function, and a queue that runs each answer as its own short task.

## What you can do with it

1. **Set up a brand:** its name, aliases, website domains, competitors and a short description.
2. **Add prompts:** one at a time, in bulk, or from generated suggestions.
3. **Run a tracking cycle** across the engines you pick, now or on a schedule.
4. **Read the results:** a 0–100 visibility score with a weekly trend, every answer with its searches and sources, brand mentions and sentiment, each competitor's mention and citation rate, share of voice by mentions or citations, and the domains the engines cite most.
5. **Get alerts** when a cycle finishes or a competitor overtakes you, in the app or by email.

## How one answer is made

Every engine gets the same treatment, so answers are comparable across engines and over time.

```mermaid
flowchart LR
    P["Prompt"] --> S["Plan searches<br/>(3 queries at once)"]
    S --> T["Tavily web search<br/>5 results per query"]
    T --> X["700-char excerpts,<br/>numbered [1], [2]..."]
    X --> A["Engine writes the answer<br/>and cites sources by number"]
    A --> M["Find brand mentions<br/>(rules + fuzzy match)"]
    A --> L["Small fast model reads<br/>sentiment and competitors"]
    M --> D[("Answer, sources,<br/>mentions, analysis")]
    L --> D
    D --> G["After each cycle:<br/>group rival names by company"]
    G --> V["Visibility score,<br/>trends, alerts"]
```

- The engine can ask for one optional follow-up round of searches before it writes.
- Brand mentions are found in code, not by a model, so they are repeatable. Exact matches of the name or an alias count, and so do close misspellings; a word that is only a piece of the brand name ("course" for Coursera) does not.
- If the analysis step fails, the answer and its mentions are still kept.
- When a cycle ends with rival names not seen before, one model call groups the spellings and products of the same company. If it fails, a code rule groups them instead.
- Code: [`services/llm.py`](backend/app/services/llm.py), [`services/extraction.py`](backend/app/services/extraction.py), [`services/runner.py`](backend/app/services/runner.py), [`services/rivals.py`](backend/app/services/rivals.py).

## Architecture

```mermaid
flowchart TB
    U["React + Vite workspace"] -->|"/api"| F["FastAPI on Vercel<br/>(one Python function)"]
    F --> DB[("PostgreSQL")]
    F --> R[("Redis cache<br/>and rate limits")]
    F -->|"one message per answer"| Q["Upstash QStash"]
    F -->|"Groq answers"| GQ["QStash queue for Groq<br/>(one answer a minute)"]
    Q -->|"signed, retried<br/>/internal/tasks/answer"| F
    GQ -->|"signed, retried<br/>/internal/tasks/answer"| F
    C["Cron tick every 15 min"] -->|"/internal/cron/tick"| F
    F --> J["On each tick: start due runs,<br/>close stuck cycles, auto-retry failed<br/>scheduled answers, status email"]
    F --> W["Tavily web search"]
    F --> E["Engines: OpenRouter, Google AI Studio,<br/>Groq, DeepSeek"]
    F --> M["Resend email"]
```

**Why a queue:** starting a cycle saves one queued row per answer and returns at once. Each answer then runs as its own short request, so a cycle of any length fits inside Vercel's function limits. Rows are claimed atomically, so an answer delivered twice runs once, and the last answer to finish closes the cycle and sends the alert. Without QStash (local development, or a long-running host), the same tasks run inside the API process.

**Staying up on free models:** every call is tried on each server key in turn, and a key that hits a rate limit hands over to the next at once. A rate-limited model and key pair rests until the reset time the provider gives, or for 24 hours if it gives none (5 minutes when the limit is upstream). When every key for an engine is spent, another free model writes the answer, never one that is another engine in the same cycle. The answer is labelled "via free fallback", counts under the original engine and is marked with a dot in the engine charts. Server errors and timeouts get two retries. See [`core/model_health.py`](backend/app/core/model_health.py) and [`core/retry.py`](backend/app/core/retry.py).

**Parallel engines (optional):** with `PARALLEL_ENGINES=ON`, each engine in a cycle is a lane, lanes run side by side and each provider key has at most one call in flight. It is off by default, because engines that share one pool of free keys only produce more 429s in parallel. See [`services/parallelism.py`](backend/app/services/parallelism.py).

## Results

Measured on real answers from the production database on 2026-12-09 (the fabricated demo project is excluded). Full write-up, method and raw outputs: [`eval/RESULTS.md`](eval/RESULTS.md).

| What was measured | Result | Data |
|---|---|---|
| Brand-mention detection, against an AI judge with every disagreement checked by hand | Precision **0.884 → 1.000**, recall 0.997, F1 **0.937 → 0.998**, Cohen's κ 0.889 → 0.997 | 768 answer–brand pairs (64 answers × 12 brands) |
| Search context sent to the answering model | **−52%**, mean 8,364 → 4,018 tokens (median 5,402 → 2,609) | 26 answers, same answers before and after |
| Citation grounding | **100%** of ~250 cited source numbers point at a page the search really returned; every answer cites (9.6 per answer on average) | 26 answers |

What the mention evaluation found: the fuzzy matcher counted the word "course" as a mention of Coursera (86% similar) and "Schools" as W3Schools. That one bug made up 41 of the 42 errors. The fix is a general rule with a regression test. The "after" score was measured on the same answers that exposed the bug.

Not claimed: a speed-up per answer (free models write about as slowly as the old paid ones did), a fallback recovery rate, or a parallel speed-up on the live site. [`eval/RESULTS.md`](eval/RESULTS.md) explains why.

Rerun the evaluations against your own database:

```bash
cd backend
python scripts/evaluate.py          # pipeline metrics
python scripts/eval_mentions.py 15  # mention detector against an AI judge
```

## Visibility score

The Overview leads with one 0–100 score per brand, from the last 7 days of completed answers ([`services/visibility_score.py`](backend/app/services/visibility_score.py)):

| Part | Weight | Value (0–1) |
|---|---|---|
| Mentions (M) | 35% | answers naming the brand / all answers |
| Position | 20% | M × mean list position: 1st 1.0, 2nd 0.8, 3rd 0.6, 4th 0.4, 5th+ 0.2, running text only 0.5 |
| Sentiment | 15% | M × mean sentiment: positive 1.0, neutral 0.5, negative 0 |
| Citations | 15% | answers citing a page on the brand's own domain / all answers (dropped, and the rest rescaled, when no domain is set) |
| Share of voice | 15% | brand mentions / (brand + competitor mentions), once per brand per answer |

Position and sentiment are scaled by M, so one good placement can't lift a brand that is rarely mentioned. The same score is computed for each past week to draw the trend. When a competitor is named in more answers than the brand this week, after not being ahead last week, the Overview raises an alert (both weeks need 3+ answers).

## Engines

Each engine name stands for a free model, so tracking costs nothing per answer:

| Engine | Model | Provider |
|---|---|---|
| ChatGPT | `openai/gpt-oss-120b` | Groq |
| Gemini | `gemini-3-flash-preview` | Google AI Studio |
| Perplexity | `gemini-flash-lite-latest` | Google AI Studio |
| Claude | `z-ai/glm-5.3:free` | OpenRouter |
| AI Mode | `gemini-3.5-flash-lite` | Google AI Studio |
| DeepSeek | `liquid/lfm-3-1.7b:free` | OpenRouter |

The list lives in [`backend/app/config.py`](backend/app/config.py) (`ENGINES`) and [`frontend/src/constants/providers.js`](frontend/src/constants/providers.js). Older saved model ids are mapped to these engines on load (`RETIRED_MODELS`), so past answers keep counting for the same engine. Users can bring their own OpenRouter, Google, Groq, DeepSeek and Tavily keys.

## Run it locally

You need Python 3.11+, Node.js 18+ and a PostgreSQL database.

```bash
# 1. Configure: copy the example and fill in at least DATABASE_URL, JWT_SECRET_KEY,
#    ADMIN_USERNAME, ADMIN_PASSWORD, TAVILY_API_KEY and one model key
cp .env.example .env

# 2. Backend (http://127.0.0.1:8000, health check at /health)
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --app-dir backend --reload --port 8000

# 3. Frontend, in a second terminal (http://localhost:5173, proxies /api to the backend)
cd frontend
npm install
npm run dev
```

Set `VITE_API_PROXY_TARGET` to point the dev server at another backend, or `VITE_API_BASE_URL` when a deployed frontend's API isn't at `/api` on the same origin.

**Demo data:** `python backend/scripts/seed_demo_project.py` creates "Fabricated freeCodeCamp" for the administrator: 8 prompts, 6 weekly cycles and 288 made-up answers, run through the real detection code. Use it only for demos; remove it with `--delete`. `python backend/scripts/run_cycle_now.py <project_id>` runs one real cycle on every engine and prints the result per engine.

## Deploy

[`vercel.json`](vercel.json) builds the frontend into `frontend/dist` and routes `/api/*` to [`api/index.py`](api/index.py), which wraps the FastAPI app. For long cycles, add QStash (`QSTASH_TOKEN`, both signing keys and `PUBLIC_API_URL`). Scheduled runs and clean-up need a call to `/api/internal/cron/tick` every 15 minutes; `python backend/scripts/setup_cron.py` sets that up as a QStash schedule, or any cron service can call it with `Authorization: Bearer <CRON_SECRET>`.

## Tests

```bash
python -m pytest -q backend/tests          # backend
cd frontend && npx vitest run              # frontend
```

The backend suite runs against a temporary SQLite file and blanks every provider key before the app is imported, so it never touches your database or keys. It refuses to run against a non-SQLite database.

## Reference

<details>
<summary><b>Environment variables</b></summary>

Create `.env` in the repository root and set only the providers you use. `JWT_SECRET_KEY` must be a stable random value when deployed, or sessions won't survive a restart.

```env
DATABASE_URL=postgresql://user:password@host/database?sslmode=require
JWT_SECRET_KEY=replace-with-a-long-random-secret
ADMIN_USERNAME=admin
ADMIN_PASSWORD=use-a-unique-strong-password
REDIS_URL=                                       # optional; cache and rate-limit counters

TAVILY_API_KEY=tvly-...
TAVILY_API_KEYS=tvly-...,tvly-...                # optional pool, used in turn as keys run out of credits
OPENROUTER_API_KEY=sk-or-v1-...
OPENROUTER_API_KEYS=sk-or-v1-...,sk-or-v1-...    # optional pool, tried in turn on rate limits
GEMINI_API_KEY=...                               # Google AI Studio
GEMINI_API_KEYS=...,...                          # optional pool for the Google engines
GROQ_API_KEY=gsk_...                             # the ChatGPT engine, and the fast model that reads answers
DEEPSEEK_API_KEY=...
AGENTROUTER_API_KEY=...

# Optional gateway for the server's own keys (users' keys always go straight to the provider)
LLM_BASE_URL=
LLM_API_KEY=

# Free-trial keys: every free run is paid by these, never by the main keys
DEMO_OPENROUTER_API_KEY=
DEMO_GROQ_API_KEY=
DEMO_TAVILY_API_KEY=
DEMO_GEMINI_API_KEY=

# Free-trial size (defaults shown)
TRIAL_RUNS=2
TRIAL_PROMPTS_PER_RUN=5
TRIAL_ENGINES_PER_RUN=2
TRIAL_PROMPT_SUGGESTIONS=3

# Rate limits (defaults shown)
LOGIN_MAX_FAILURES=5
LOGIN_MAX_FAILURES_PER_IP=30
SIGNUPS_PER_IP_PER_DAY=3
PASSWORD_RESETS_PER_IP_PER_HOUR=10

STUCK_AFTER_MINUTES=20          # a cycle with no new answer for this long is stopped

# Encrypts saved user keys. Without it, users' keys stay in their browser tab and
# only the administrator can schedule runs. Don't change it later.
ENCRYPTION_SECRET=replace-with-a-long-random-secret

# Background answers through Upstash QStash (all needed; otherwise answers run in the API process)
QSTASH_TOKEN=
QSTASH_CURRENT_SIGNING_KEY=
QSTASH_NEXT_SIGNING_KEY=
PUBLIC_API_URL=https://your-app.vercel.app
QSTASH_PARALLELISM=4

PARALLEL_ENGINES=OFF            # ON once each engine has its own key
PARALLEL_MAX_WORKERS=3

CRON_SECRET=                    # 16+ characters, for /internal/cron/tick

# Email through Resend: password reset and opt-in alerts
RESEND_API_KEY=
EMAIL_FROM=PromptPulse <alerts@your-domain.com>
APP_BASE_URL=https://your-app.vercel.app
ADMIN_EMAIL=

# Status email to the owner about scheduled runs, sent through Gmail,
# or through Resend when the Gmail pair is not set
GMAIL_ADDRESS=
GMAIL_APP_PASSWORD=             # a Google App Password, not the normal password
STATUS_EMAIL_TO=                # defaults to GMAIL_ADDRESS; needed for Resend
STATUS_EMAIL_EVERY_MINUTES=60   # 0 = an email on every change
STATUS_EMAIL_TIMEZONE=Asia/Calcutta

# Automatic retry of failed scheduled answers (defaults shown)
AUTO_RETRY_AFTER_MINUTES=30
AUTO_RETRY_MAX_ATTEMPTS=2       # per brand per day; 0 turns it off

ALLOWED_ORIGIN_REGEX=           # CORS; defaults to localhost only
```

</details>

<details>
<summary><b>Free trial and own keys</b></summary>

- **2 free runs** per account, paid by the `DEMO_*` keys. A run is one cycle of up to 5 prompts on up to 2 engines. Re-running one prompt also uses a run. A run where every answer failed is given back.
- Only engines whose provider has a `DEMO_*` key are offered on the trial. Every web search, trial or not, uses Tavily "basic" depth (1 credit).
- **3 free prompt-suggestion requests.** Model comparison needs the user's own keys.
- **Own keys:** with a Tavily key and at least one model key, a user picks from the engines their keys cover, with no limits. Keys are saved encrypted (Fernet) and only the provider and last 4 characters are ever returned.
- **Scheduling** is open to the administrator, and to users with a saved Tavily key and a key for at least one of the project's engines. Scheduled runs never use the trial; if keys go missing the run is skipped and the owner gets one alert.
- The administrator is unlimited and uses the main keys.

</details>

<details>
<summary><b>Accounts and data</b></summary>

- Passwords are hashed with PBKDF2-HMAC-SHA256. Changing or resetting a password ends every other session.
- Every project, prompt, run and result endpoint checks ownership. The administrator signs in with `ADMIN_USERNAME` / `ADMIN_PASSWORD` and can open every project.
- Main tables: `users`, `projects`, `project_settings`, `prompts`, tracking cycles, batches and executions (answers), with their search queries, web results, brand mentions and analysis, plus `user_api_keys` and notifications.
- New tables are created from the SQLAlchemy models on start-up; older databases get additive migrations.
- The browser keeps most GET responses for the signed-in session. Most changes clear only the data they affect, and anything older than 10 minutes is refreshed in the background ([`services/api.js`](frontend/src/services/api.js)).

</details>

<details>
<summary><b>API routes</b></summary>

All routes are mounted with and without the `/api` prefix.

| Method | Route | Purpose |
|---|---|---|
| `POST` | `/auth/register`, `/auth/login` | Create an account or sign in (rate-limited) |
| `GET` / `PATCH` | `/auth/me` | Read or update the profile |
| `POST` | `/auth/change-password` | Change the password; ends other sessions |
| `POST` | `/auth/password-reset`, `/auth/password-reset/confirm` | Email a single-use reset link (30 minutes) and use it |
| `GET` | `/auth/trial` | Free-trial use and what's left |
| `GET` / `PUT` / `DELETE` | `/auth/keys`, `/auth/keys/{provider}` | List, save or remove provider keys |
| `GET` | `/config` | Which optional features are on (no secrets) |
| `GET` | `/admin/usage` | Admin: accounts, answers, engines, keys, background jobs |
| `POST` | `/internal/tasks/answer` | QStash (signed): run one answer |
| `GET` / `POST` | `/internal/cron/tick` | Start due schedules, close stuck cycles |
| `GET` / `POST` | `/projects` | List or create projects |
| `GET` / `PATCH` / `DELETE` | `/projects/{id}` | Read, update or delete a project |
| `GET` / `PUT` | `/projects/{id}/settings` | Project settings |
| `GET` / `POST` | `/projects/{id}/prompts`, `/projects/{id}/prompts/bulk` | List or add prompts |
| `PATCH` / `DELETE` | `/prompts/{id}`, `/prompts/{id}/content` | Pause, edit or delete a prompt |
| `GET` / `POST` | `/projects/{id}/runs` | Start a cycle; list answers a page at a time |
| `GET` | `/projects/{id}/runs/stats`, `/projects/{id}/runs/by-prompt` | Counts by status, engine and prompt |
| `GET` | `/projects/{id}/visibility-score`, `/projects/{id}/visibility-trend` | Score, weekly trend, competitor rates and overtake alerts |
| `GET` | `/projects/{id}/summary`, `/projects/{id}/citations`, `/projects/{id}/sources` | Visibility, competitor and citation metrics |
| `GET` / `DELETE` | `/executions/{id}` | One answer with its searches, sources, mentions and analysis |
| `DELETE` | `/projects/{id}/results` | Clear a project's history |

</details>

## Known limits

- Email needs a domain verified in Resend. Without `RESEND_API_KEY` and `EMAIL_FROM`, password reset shows "coming soon" and alerts are in-app only.
- The administrator's username and password come from environment variables and can't be changed in the app.
- Free models are slower and less steady than paid ones; the fallbacks above keep answers coming but are labelled, and don't count as the engine's own.

## License

[MIT](LICENSE)
