# PromptPulse

PromptPulse is an AI visibility monitoring workspace. It runs customer-style prompts through selected AI engines, stores their answers and source evidence, and analyses brand mentions, sentiment, competitor mentions and citation visibility.

## What it does

1. Create a project for a brand: name, website domains, aliases, competitors and brand context.
2. Add prompts manually, in bulk, or generate candidate ideas.
3. Run prompts across selected AI engines and inspect each execution.
4. Review brand visibility, target sentiment, competitor mentions and cited/retrieved sources.
5. Compare domain performance and competitor mention share across completed runs.

## Main workspace pages

- **Overview:** visibility rate, completed-run count, top cited domains, recent tracking activity and competitor mentions.
- **Prompt Library:** search, add one or multiple prompts, edit, activate/pause and paginate.
- **Tracking:** start tracking cycles and filter executions by status, batch, round and date.
- **Run Analysis:** inspect a selected prompt's final answer, target sentiment, brand remark, matched mentions, competitors, sources and search queries.
- **Sources & Citations:** domain ranking and individual observed sources, with configured brand domains highlighted.
- **Competitors:** ranked competitor mention counts and share of all competitor mentions.
- **Project Settings:** project brand identity/context, selected engines, tracking cadence preferences and project deletion.
- **My Profile:** username, email, profile image, password and provider API keys.

## Engines and the models behind them

The app tracks six engines by their familiar names. Behind each name is a free model, so tracking costs nothing per answer:

| Engine shown | Model used | Provider |
|---|---|---|
| ChatGPT | `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free` | OpenRouter (`OR:`) |
| Gemini | `gemini-3-flash-preview` | Google AI Studio (`GM:`) |
| Perplexity | `gemini-flash-lite-latest` | Google AI Studio (`GM:`) |
| Claude | `recursive/flint-v1.1:free` | OpenRouter (`OR:`) |
| AI Mode | `gemini-3.5-flash-lite` | Google AI Studio (`GM:`) |
| DeepSeek | `liquid/lfm-3-1.7b:free` | OpenRouter (`OR:`) |

The list lives in `backend/app/config.py` (`ENGINES`) and `frontend/src/constants/providers.js`. Saved settings that still name an older paid model (GPT-4o mini, Claude, Llama and so on) are mapped to the engine above on load (`RETIRED_MODELS`). The three OpenRouter models were changed on 2026-12-09 because the NVIDIA Nemotron free models before them often returned empty answers or provider errors; answers saved under those old ids still count for the same engine. Groq (`GROQ:`) and DeepSeek (`DS:`) stay available for users' own keys.

**Rate limits and fallbacks** (`backend/app/core/model_health.py`):

- Every call is tried on each server key in turn. `OPENROUTER_API_KEYS` and `GEMINI_API_KEYS` take comma-separated lists. A key that hits a rate limit (429) hands over to the next one at once, with no waiting.
- A rate-limited model and key pair is left alone for 24 hours. If the provider says the limit is upstream (another user's traffic), it's left alone for 5 minutes.
- When every key for an engine is limited, the answer is written by another free model. It is stored with `answered_by` and shown as "via free fallback". It's left out of that engine's statistics, so it never counts as the engine's own answer.
- Server errors and timeouts get 1 attempt plus 2 retries. Bad keys and unknown models fail at once.

Provider API keys can also be entered in My Profile for the current session. They're sent with each request and not stored in the browser.

## Environment variables

Create a `.env` file in the repository root. Configure only the providers you intend to use.

```env
DATABASE_URL=postgresql://user:password@host/database?sslmode=require
JWT_SECRET_KEY=replace-with-a-long-random-secret
ADMIN_USERNAME=admin
ADMIN_PASSWORD=use-a-unique-strong-password

TAVILY_API_KEY=tvly-...
OPENROUTER_API_KEY=sk-or-v1-...
OPENROUTER_API_KEYS=sk-or-v1-...,sk-or-v1-...   # optional pool, tried in turn on rate limits
GEMINI_API_KEYS=...,...                          # optional pool for the Google engines
GROQ_API_KEY=gsk_...
DEEPSEEK_API_KEY=...
GEMINI_API_KEY=...        # Google AI Studio key, for the direct Gemini engine
AGENTROUTER_API_KEY=...

# Optional gateway for the server's own keys (used only when both are set;
# users' own keys always go straight to the provider)
LLM_BASE_URL=
LLM_API_KEY=

# Free-trial keys: every free run is paid by these, never by the main keys above.
# If one is missing, trial runs on that provider fail instead of using a main key.
DEMO_OPENROUTER_API_KEY=
DEMO_GROQ_API_KEY=
DEMO_TAVILY_API_KEY=
DEMO_GEMINI_API_KEY=

# Free-trial size (defaults shown)
TRIAL_RUNS=2
TRIAL_PROMPTS_PER_RUN=5
TRIAL_ENGINES_PER_RUN=2
TRIAL_PROMPT_SUGGESTIONS=3

# Rate limits (defaults shown); counters use REDIS_URL when set
LOGIN_MAX_FAILURES=5
LOGIN_MAX_FAILURES_PER_IP=30
SIGNUPS_PER_IP_PER_DAY=3

# A cycle with no new answer for this long is marked as stopped (default 20)
STUCK_AFTER_MINUTES=20

# Saved user keys are encrypted with this. Without it, users' keys stay in their
# browser tab only, and scheduled runs are available to the administrator only.
ENCRYPTION_SECRET=replace-with-a-long-random-secret   # don't change it later: saved keys become unreadable

# Background answers through Upstash QStash (all three needed; otherwise answers run in the API process)
QSTASH_TOKEN=
QSTASH_CURRENT_SIGNING_KEY=
QSTASH_NEXT_SIGNING_KEY=
PUBLIC_API_URL=https://your-app.vercel.app   # where QStash can reach this API
QSTASH_PARALLELISM=4                         # answers per cycle run at once

# Run a cycle's engines side by side (ChatGPT, Gemini, Perplexity... at once). OFF = one answer at a time.
# Leave OFF while engines share OpenRouter free keys; turn ON once each engine has its own key.
PARALLEL_ENGINES=OFF
PARALLEL_MAX_WORKERS=3                       # with ON: most engines running at once

# Lets a cron service call /api/internal/cron/tick with "Authorization: Bearer <CRON_SECRET>" (16+ characters)
CRON_SECRET=

# Email (Resend): password reset and opt-in email alerts
RESEND_API_KEY=
EMAIL_FROM=PromptPulse <alerts@your-domain.com>   # an address on a domain verified in Resend
APP_BASE_URL=https://your-app.vercel.app           # used in links in emails
ADMIN_EMAIL=                                       # optional: where the admin's own alerts go
PASSWORD_RESETS_PER_IP_PER_HOUR=10

# CORS: origins allowed to call the API from a browser. Defaults to localhost only.
# Set this to your deployed frontend, e.g. https://promptpulse\.example\.com
ALLOWED_ORIGIN_REGEX=
```

The backend loads environment values from the root `.env` file. `JWT_SECRET_KEY` must be set to a stable random value in deployed environments; otherwise a temporary process secret is generated and tokens will not survive a restart. Do not commit real credentials.

## Local development

### Prerequisites

- Python 3.11 or newer (use the version required by your deployment lockfile)
- Node.js 18 or newer
- PostgreSQL, or a compatible SQLAlchemy database URL for local testing

### Backend

From the repository root:

```bash
python -m venv .venv

# Windows PowerShell
.venv\Scripts\Activate.ps1

# macOS/Linux
source .venv/bin/activate

pip install -r requirements.txt
uvicorn app.main:app --app-dir backend --reload --port 8000
```

The API health endpoint is `http://127.0.0.1:8000/health`.

### Frontend

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Vite serves the frontend at `http://localhost:5173` and proxies `/api` to `http://127.0.0.1:8000` by default. Set `VITE_API_PROXY_TARGET` to change the development backend target. For a deployed frontend, set `VITE_API_BASE_URL` if the API is not mounted at `/api` on the same origin.

## Account and project data model

- `users` stores registered accounts, unique usernames/emails, password hashes and optional profile images.
- Passwords are hashed with PBKDF2-HMAC-SHA256; plaintext passwords are never stored.
- `projects.owner_id` scopes each registered user's projects. Project, prompt, batch, execution, settings, summary and citation endpoints enforce ownership.
- Administrator access is cross-project and is disabled unless `ADMIN_PASSWORD` is configured. Only the administrator can open legacy projects without an owner (left over from the removed demo account).
- `project_settings` stores brand context, selected engines and schedule preferences independently of account profile settings.
- `user_api_keys` stores users' provider keys encrypted with `ENCRYPTION_SECRET` (Fernet). Only the provider and last 4 characters are ever returned.
- Sessions carry a password version: changing or resetting a password ends every other session.
- The administrator signs in with `ADMIN_USERNAME` / `ADMIN_PASSWORD`. On first login it gets an account row (role `admin`) so it can own projects, save keys and receive alerts; that row can't be signed into with a stored password. An existing regular account with the same name is never promoted.
- Existing databases receive an additive startup migration for `projects.owner_id` and its index. New tables are created through SQLAlchemy metadata initialization.

## API routes added/used by the workspace

| Method | Route | Purpose |
|---|---|---|
| `POST` | `/auth/register` | Create an account and issue a token |
| `POST` | `/auth/login` | Authenticate a registered or administrator account (rate-limited) |
| `GET` | `/auth/trial` | Free-trial runs and suggestions used and left |
| `GET` / `PATCH` | `/auth/me` | Read or update account profile |
| `POST` | `/auth/change-password` | Verify and change the account password; returns a fresh token and ends other sessions |
| `POST` | `/auth/password-reset` | Email a single-use reset link (30 minutes); same reply whether or not the address exists |
| `POST` | `/auth/password-reset/confirm` | Set a new password from the emailed token and sign in |
| `GET` | `/auth/keys` | Which provider keys the user has saved (last 4 characters only) |
| `PUT` / `DELETE` | `/auth/keys/{provider}` | Save or remove a key (`openrouter`, `groq`, `gemini`, `deepseek`, `tavily`) |
| `GET` | `/config` | Which optional features this deployment has on (no secrets) |
| `GET` | `/admin/usage` | Admin only: accounts, answers, engines, key and background-job status |
| `POST` | `/internal/tasks/answer` | Called by QStash (signed) to run one answer |
| `GET` / `POST` | `/internal/cron/tick` | Called every 15 minutes: starts due schedules, closes stuck cycles |
| `GET` | `/projects` | List projects visible to the current account |
| `POST` | `/projects` | Create an owned project |
| `GET` / `PATCH` / `DELETE` | `/projects/{id}` | Read, update or delete a project |
| `GET` / `PUT` | `/projects/{id}/settings` | Read or persist project settings |
| `GET` / `POST` | `/projects/{id}/prompts` | List or add prompts |
| `POST` | `/projects/{id}/prompts/bulk` | Add multiple prompts |
| `PATCH` | `/prompts/{id}` | Activate or pause a prompt |
| `PATCH` | `/prompts/{id}/content` | Edit prompt text without changing its ID |
| `DELETE` | `/prompts/{id}` | Delete a prompt and its execution history |
| `POST` | `/projects/{id}/runs` | Start a tracking batch |
| `GET` | `/projects/{id}/runs` | Answers newest first, a page at a time (`limit`, `cursor`, `status`, `model`, `prompt_id`, `q`, `date_from`, `date_to`); returns `items` and `next_cursor` |
| `GET` | `/projects/{id}/runs/stats` | Answer counts by status and by engine |
| `GET` | `/projects/{id}/runs/by-prompt` | One row per prompt: runs, completed, mentioned |
| `GET` | `/projects/{id}/visibility-trend` | Brand-mention rate per day |
| `GET` | `/projects/{id}/visibility-score` | 0-100 GEO visibility score for the last 7 days, its weekly trend (`weeks`, default 8), competitor mention rates and overtake alerts |
| `GET` | `/projects/{id}/sources` | One row per web page the engines read |
| `GET` | `/executions/{id}` | One answer with its searches, sources, mentions and analysis |
| `DELETE` | `/projects/{id}/results` | Clear project execution history |
| `DELETE` | `/executions/{id}` | Delete one execution |
| `GET` | `/projects/{id}/summary` | Retrieve visibility and competitor metrics |
| `GET` | `/projects/{id}/citations` | Retrieve domain citation metrics |

The backend mounts its API routers with and without the `/api` prefix. The frontend uses `/api` by default.

## Visibility score

The Overview leads with one 0-100 score per brand, worked out from the last 7 days of completed answers
(`backend/app/services/visibility_score.py`):

| Part | Weight | Value (0-1) |
|---|---|---|
| Mentions (M) | 35% | answers naming the brand / all answers |
| Position | 20% | M × mean list position: 1st item 1.0, 2nd 0.8, 3rd 0.6, 4th 0.4, 5th+ 0.2, running text only 0.5 |
| Sentiment | 15% | M × mean sentiment: positive 1.0, neutral 0.5, negative 0 |
| Citations | 15% | answers citing a page on the brand's own domain / all answers (dropped, and the rest rescaled, when no domain is set) |
| Share of voice | 15% | brand mentions / (brand mentions + competitor mentions), counted once per brand per answer |

Position and sentiment are scaled by M so one good placement can't lift a brand that is rarely mentioned.
The same score is computed for each of the last weeks to show the trend and the change from the week before.

When a cycle finishes, competitor mention rates for this week and last week are compared. A competitor that is
named in more answers than the brand this week, after being named in no more last week, raises an alert on the
Overview and one notification per competitor per week (both weeks need 3+ answers). The alert follows the
"visibility change" switch in My Profile and goes by email too when email is on.

## Usage limits

Every account gets a free trial, paid by the `DEMO_*` trial keys:

- **2 free runs.** A run is one tracking cycle of up to 5 prompts on up to 2 engines, once. A run with fewer prompts still uses a whole run. Re-running a single prompt also uses a run. A run where every answer failed is given back.
- **Engines:** the six free engines above. Only engines whose provider has a `DEMO_*` key are offered (`DEMO_OPENROUTER_API_KEY` for ChatGPT, Claude and DeepSeek; `DEMO_GEMINI_API_KEY` for Gemini, Perplexity and AI Mode).
- **Web search on the trial uses Tavily "basic" depth** (1 credit per search instead of 2).
- **3 free prompt-suggestion requests.** Model comparison isn't part of the trial and needs the user's own keys.
- **Own keys:** with a Tavily key and at least one AI key, the user picks from the engines their keys cover, with no limits. With only an AI key, they can use its engines too, but web search stays on the trial and the run uses a free run.
- The administrator is unlimited and uses the main keys. `/cache/stats` is admin-only.

## Background work

**Answers run as separate tasks.** Starting a cycle saves one queued row per answer and returns at once. Each answer then runs on its own, so no single request has to last for the whole cycle. That's what makes long cycles work on Vercel, whose functions stop shortly after replying.

- **With QStash configured**, each answer is a message that QStash delivers to `/api/internal/tasks/answer`: one short request per answer, retried if it fails, at most `QSTASH_PARALLELISM` at a time per cycle. Requests are verified with QStash's signature. Users' keys travel inside the message encrypted with `ENCRYPTION_SECRET`; if that isn't set, runs with user keys run in the API process instead.
- **Without QStash** (local development, or a long-running host such as Render or Railway), answers run in the API process.
- A delivered-twice task runs once (rows are claimed atomically), and the last task to finish closes the cycle and sends the alert.

**Parallel engines (`PARALLEL_ENGINES`, default `OFF`).** The scheduling lives in `backend/app/services/parallelism.py`.

- `OFF`: nothing changes. In the API process answers run one at a time (`CONCURRENT_WORKERS = 1`), and QStash keeps `QSTASH_PARALLELISM`. Use this while every engine runs on the same OpenRouter free keys, where parallel calls only produce 429s.
- `ON`: each engine in a cycle is a lane. Lanes run side by side, up to `PARALLEL_MAX_WORKERS` at once (default 3), and inside a lane answers still go one at a time, so each provider key has at most one call in flight per cycle. On QStash the messages are queued round-robin across engines and the cycle's parallelism becomes `min(PARALLEL_MAX_WORKERS, engines)`, overriding `QSTASH_PARALLELISM`. A single-engine run stays sequential.
- Retries, key rotation and 429 cooldowns (`core/retry.py`, `core/model_health.py`) work per call, the same in both modes. The setting is read on every dispatch, so changing the env var (and redeploying on Vercel) is all it takes.

QStash is Upstash's HTTP message queue and scheduler. It's a separate product from Upstash Redis, in the same Upstash account, with a free tier.

**Scheduled runs and clean-up need a tick every 15 minutes** on `/api/internal/cron/tick`. Any one of these works:

- **QStash schedule** (recommended once QStash is set up): `python backend/scripts/setup_cron.py`. Re-run it if `PUBLIC_API_URL` changes; `--check` calls the tick once.
- **Any cron service** (cron-job.org, GitHub Actions, a server's crontab) calling `POST /api/internal/cron/tick` with `Authorization: Bearer <CRON_SECRET>`.
- **Vercel Cron**: works if your plan allows a run every 15 minutes (Hobby plans have allowed only one a day).

The Admin page shows when the tick last ran. A tick:

- starts each due schedule once (a schedule set at 10:00 for 09:00 waits for the next day);
- closes cycles with no new answer for `STUCK_AFTER_MINUTES`.

**Who can schedule:** the administrator (main keys), or users with a saved Tavily key and a saved key for at least one of the project's engines. Scheduled runs use only the engines the owner has a key for, never the free trial. If keys go missing, the run is skipped and the owner gets one alert.

## Demo data

`backend/scripts/seed_demo_project.py` creates "Fabricated freeCodeCamp" for the administrator: 8 prompts, 6 weekly cycles, 288 made-up answers with realistic variety. The brand is mentioned in some answers and not others, ranks move, sentiment is mixed, there are a few failures and fallbacks. Mentions and citations are found by the real detection code. Every answer in it is fabricated, so use it only for demos. Remove it with `--delete`.

`backend/scripts/run_cycle_now.py <project_id>` runs one real cycle on every engine in the current process and prints the result per engine.

## Browser cache

`frontend/src/services/api.js` keeps GET responses in memory for 60 seconds per session. Identical requests in flight share one fetch. Any change, sign-in or sign-out, and every new answer during a run clear it. Cycle status, notifications, auth and admin readings are never cached.

## Current limitations

- **Email needs a verified domain.** Without `RESEND_API_KEY` and `EMAIL_FROM`, password reset shows "coming soon" and alerts are in-app only. Email alerts are opt-in per user.
- **Without `ENCRYPTION_SECRET`,** users' keys stay in their browser tab, are cleared on refresh, and can't be used for scheduled runs.
- The administrator's username and password are set through environment variables, so they can't be changed in the app.

## Tests and checks

Backend tests live in `backend/tests`. Run them with:

```bash
python -m pytest -q backend/tests
```

`backend/tests/conftest.py` points the suite at a temporary SQLite file and blanks every provider key before the app is imported, so tests never touch the database or API keys in your `.env`. It refuses to run against a non-SQLite database; set `PROMPTPULSE_TEST_DATABASE_URL` to use a specific SQLite file.

Frontend tests and build:

```bash
cd frontend
npx vitest run
npm run build
```
