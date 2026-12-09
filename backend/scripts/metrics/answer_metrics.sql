-- Prompt Pulse: answer latency, success rate and failover rate, from the live database.
--
-- Postgres only (percentile_cont). Read-only: every statement is a SELECT.
-- Run it in the Neon / Supabase SQL editor, or:
--     psql "$DATABASE_URL" -f backend/scripts/metrics/answer_metrics.sql
--
-- What is counted:
--   * Only real projects: the fabricated demo data (seed_demo_project.py, brand
--     names starting with "Fabricated") is left out everywhere.
--   * Latency = prompt_executions.duration_ms, the time for one answer end to end
--     (web search + engine answer + brand/sentiment analysis), from runner.perform().
--     It does not include time spent waiting in the queue.
--   * An answer counts as "rescued by failover" when answered_by is set: the engine
--     was rate-limited (429/402) and a free fallback model wrote the answer
--     (app/core/model_health.py).
--   * Change the date in the `since` CTE to measure a window (e.g. after a release).

-- 1. Latency per answer, successful answers only: overall and per engine.
with since as (select timestamp '2000-01-01' as t),
real as (
    select e.*
    from prompt_executions e
    join prompts pr on pr.id = e.prompt_id
    join projects p on p.id = pr.project_id
    where p.brand_name not ilike 'Fabricated%'
      and e.created_at >= (select t from since)
)
select coalesce(model, 'ALL ENGINES')                                         as engine,
       count(*)                                                               as answers,
       round((percentile_cont(0.50) within group (order by duration_ms) / 1000.0)::numeric, 1) as p50_s,
       round((percentile_cont(0.95) within group (order by duration_ms) / 1000.0)::numeric, 1) as p95_s,
       round((avg(duration_ms) / 1000.0)::numeric, 1)                         as mean_s
from real
where status = 'done' and duration_ms is not null
group by grouping sets ((model), ())
order by (model is null) desc, p50_s;

-- 2. Success and failover rate: overall and per engine.
--    success_rate          = done / (done + failed)   (queued/running rows are not finished yet)
--    failover_share        = answers written by a fallback model / done answers
--    success_without_fallback = what the success rate would be with no failover
with since as (select timestamp '2000-01-01' as t),
real as (
    select e.*
    from prompt_executions e
    join prompts pr on pr.id = e.prompt_id
    join projects p on p.id = pr.project_id
    where p.brand_name not ilike 'Fabricated%'
      and e.created_at >= (select t from since)
)
select coalesce(model, 'ALL ENGINES')                                          as engine,
       count(*) filter (where status = 'done')                                 as done,
       count(*) filter (where status = 'failed')                               as failed,
       count(*) filter (where status = 'done' and answered_by is not null)     as rescued_by_failover,
       round(100.0 * count(*) filter (where status = 'done')
             / nullif(count(*) filter (where status in ('done', 'failed')), 0), 1) as success_rate_pct,
       round(100.0 * count(*) filter (where status = 'done' and answered_by is null)
             / nullif(count(*) filter (where status in ('done', 'failed')), 0), 1) as success_without_failover_pct,
       round(100.0 * count(*) filter (where status = 'done' and answered_by is not null)
             / nullif(count(*) filter (where status = 'done'), 0), 1)         as failover_share_pct
from real
group by grouping sets ((model), ())
order by (model is null) desc, model;

-- 3. Why answers failed, most common first (first 120 characters of the error).
with real as (
    select e.*
    from prompt_executions e
    join prompts pr on pr.id = e.prompt_id
    join projects p on p.id = pr.project_id
    where p.brand_name not ilike 'Fabricated%'
)
select left(coalesce(error, '(no message)'), 120) as error, count(*) as answers
from real
where status = 'failed'
group by 1
order by 2 desc
limit 15;

-- 4. Cycle wall-clock time against summed answer time, per finished cycle.
--    speedup = sum of answer durations / wall-clock time. About 1.0 means the
--    answers ran one at a time; about 3.0 means three ran at once (QSTASH_PARALLELISM=3).
--    Wall-clock runs from the cycle's creation to the end of its last answer, so it
--    includes queue delay.
select c.id                                                                    as cycle_id,
       c.created_at,
       count(e.id)                                                             as answers_done,
       round((sum(e.duration_ms) / 1000.0)::numeric)                           as summed_answer_s,
       round(extract(epoch from max(e.started_at + e.duration_ms * interval '1 millisecond') - c.created_at)::numeric) as wall_s,
       round((sum(e.duration_ms) / 1000.0
              / nullif(extract(epoch from max(e.started_at + e.duration_ms * interval '1 millisecond') - c.created_at), 0))::numeric, 2) as speedup,
       max(c.options ->> 'source')                                             as started_by
from tracking_cycles c
join projects p on p.id = c.project_id
join tracking_batches b on b.cycle_id = c.id
join prompt_executions e on e.batch_id = b.id
where p.brand_name not ilike 'Fabricated%'
  and c.status in ('completed', 'failed')
  and e.status = 'done' and e.started_at is not null and e.duration_ms is not null
group by c.id, c.created_at
having count(e.id) >= 6
order by c.created_at desc;
