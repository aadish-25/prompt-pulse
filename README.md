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

## Providers and supported models

The provider prefix selects the corresponding OpenAI-compatible endpoint:

| Prefix | Provider | Supported model IDs |
|---|---|---|
| `OR:` | OpenRouter | `openai/gpt-4o-mini`, `google/gemini-2.5-flash`, `meta-llama/llama-3.3-70b-instruct`, `openai/gpt-4o` |
| `GROQ:` | Groq | `llama-3.3-70b-versatile`, `llama-3.1-8b-instant`, `mixtral-8x7b-32768` |
| `DS:` | DeepSeek | `deepseek-chat`, `deepseek-reasoner` |
| `AR:` | AgentRouter | Provider routing is configured; add a model ID to `SUPPORTED_MODELS` before exposing it in the UI |

Provider API keys can be supplied as server environment variables or entered in My Profile for the current app session. Browser-entered keys are sent with PromptPulse API requests and are not stored in the database or browser storage.

## Environment variables

Create a `.env` file in the repository root. Configure only the providers you intend to use.

```env
DATABASE_URL=postgresql://user:password@host/database?sslmode=require
JWT_SECRET_KEY=replace-with-a-long-random-secret
ADMIN_USERNAME=admin
ADMIN_PASSWORD=use-a-unique-strong-password

TAVILY_API_KEY=tvly-...
OPENROUTER_API_KEY=sk-or-v1-...
GROQ_API_KEY=gsk_...
DEEPSEEK_API_KEY=...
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

# Free-trial size (defaults shown)
TRIAL_RUNS=2
TRIAL_PROMPTS_PER_RUN=5
TRIAL_ENGINES_PER_RUN=2
TRIAL_PROMPT_SUGGESTIONS=3

# Rate limits (defaults shown); counters use REDIS_URL when set
LOGIN_MAX_FAILURES=5
LOGIN_MAX_FAILURES_PER_IP=30
SIGNUPS_PER_IP_PER_DAY=3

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
- Existing databases receive an additive startup migration for `projects.owner_id` and its index. New tables are created through SQLAlchemy metadata initialization.

## API routes added/used by the workspace

| Method | Route | Purpose |
|---|---|---|
| `POST` | `/auth/register` | Create an account and issue a token |
| `POST` | `/auth/login` | Authenticate a registered or administrator account (rate-limited) |
| `GET` | `/auth/trial` | Free-trial runs and suggestions used and left |
| `GET` / `PATCH` | `/auth/me` | Read or update account profile |
| `POST` | `/auth/change-password` | Verify and change the account password |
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
| `GET` | `/projects/{id}/sources` | One row per web page the engines read |
| `GET` | `/executions/{id}` | One answer with its searches, sources, mentions and analysis |
| `DELETE` | `/projects/{id}/results` | Clear project execution history |
| `DELETE` | `/executions/{id}` | Delete one execution |
| `GET` | `/projects/{id}/summary` | Retrieve visibility and competitor metrics |
| `GET` | `/projects/{id}/citations` | Retrieve domain citation metrics |

The backend mounts its API routers with and without the `/api` prefix. The frontend uses `/api` by default.

## Usage limits

Every account gets a free trial, paid by the `DEMO_*` trial keys:

- **2 free runs.** A run is one tracking cycle of up to 5 prompts on up to 2 engines, once. A run with fewer prompts still uses a whole run. Re-running a single prompt also uses a run. A run where every answer failed is given back.
- **Cheap engines only:** GPT-4o mini, Gemini Flash, Llama 3.3 (OpenRouter and Groq) and Llama 3.1 8B. Other engines need the user's own key for that provider.
- **Web search on the trial uses Tavily "basic" depth** (1 credit per search instead of 2).
- **3 free prompt-suggestion requests.** Model comparison isn't part of the trial and needs the user's own keys.
- **The limits are lifted** when the user's own keys cover every engine in the run **and** they add a Tavily key. An AI key alone still leaves web search on the trial.
- The administrator is unlimited and uses the main keys. `/cache/stats` is admin-only.

## Current limitations

- Project schedule preferences are persisted, but automatic daily/weekly/monthly execution requires a scheduler/worker service to be configured.
- Password changes are supported. Password-reset email delivery is not enabled until an email provider and reset-token flow are configured.
- Tracking cycles run as FastAPI background tasks. On serverless hosts (Vercel) these can be stopped once the response is sent; a worker queue is needed for reliable long cycles.
- Provider API keys entered in My Profile remain in frontend memory and are cleared on logout or refresh. They are not persisted to the user account.
- The administrator account is configured through environment variables and can't edit its profile through the registered-account profile endpoint.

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
