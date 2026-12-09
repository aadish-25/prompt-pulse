# Metrics scripts

Numbers for the README and resume that need the live database or real API keys.
Everything already measured is in `eval/RESULTS.md`; these scripts fill the gaps
and can be rerun after any change.

The fabricated demo project (`seed_demo_project.py`, brand names starting with
"Fabricated") is left out of every number.

## 1. Latency, success rate and failover rate (read-only)

```
psql "$DATABASE_URL" -f backend/scripts/metrics/answer_metrics.sql
```

Or paste the file into the Neon / Supabase SQL editor. It prints four tables:

1. p50 / p95 / mean time per answer, overall and per engine (successful answers).
2. Success rate, success rate without failover, and the share of answers written
   by a free fallback model after a rate limit (`answered_by`), overall and per engine.
3. The most common failure messages.
4. Per finished cycle: summed answer time against wall-clock time. A speed-up near
   1.0 means one answer at a time; near 3.0 means three at once.

Edit the date in the `since` CTE to measure only recent answers.

## 2. Sequential vs parallel cycle benchmark (makes real calls)

```
cd backend
python scripts/metrics/bench_cycle.py <project_id> --workers 3 --prompts 3
python scripts/metrics/bench_cycle.py <project_id> --engines ChatGPT,Perplexity,"AI Mode"
```

Runs the same small cycle twice in this process with the server keys from `.env`:
once one answer at a time, then `--workers` answers at once (3 matches
`QSTASH_PARALLELISM` in production). Prints both wall-clock times and the speed-up.
The answers are stored in the project like any other cycle. It reports
`"comparable": false` if any answer failed in either run, because then the two runs
did different work. Free engines rate-limit, so keep it small and don't run it
twice in a row.

Note: local runs default to `CONCURRENT_WORKERS = 1` in `app/config.py`, so the
only cycle in `eval/RESULTS.md` (speed-up 0.8) was sequential by design. Production
runs through QStash with parallelism 3; query 4 above measures those cycles.

## 3. Coverage

Backend (from the repo root):

```
uv run --with pytest-cov pytest --cov=backend/app --cov-report=term backend/tests
```

Frontend (from `frontend/`; the coverage plugin isn't a dependency, so add it without saving):

```
npm i --no-save @vitest/coverage-v8@2.1.9
npx vitest run --coverage --coverage.include='src/**' --coverage.exclude='src/tests/**'
```
