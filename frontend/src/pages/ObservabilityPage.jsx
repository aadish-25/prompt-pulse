import { useCallback, useEffect, useState } from 'react';
import { RefreshCw, ShieldAlert } from 'lucide-react';
import { Button, Card, EmptyState, PageHeader, Spinner, Tabs } from '../components/common/ui';
import { apiGetObservability } from '../services/api';
import { engineFor } from '../constants/providers';

export const RANGES = [
  { id: '24h', label: '24 hours' },
  { id: '7d', label: '7 days' },
  { id: '30d', label: '30 days' },
  { id: '90d', label: '90 days' },
  { id: 'all', label: 'All time' },
];

const n = (v) => (v ?? 0).toLocaleString();
const pct = (v) => (v === null || v === undefined ? '—' : `${v.toLocaleString(undefined, { maximumFractionDigits: 1 })}%`);

/** 850 -> "850 ms", 12400 -> "12.4 s". */
export function formatMs(ms) {
  if (ms === null || ms === undefined) return '—';
  if (ms < 1000) return `${Math.round(ms)} ms`;
  return `${(ms / 1000).toLocaleString(undefined, { maximumFractionDigits: 1 })} s`;
}

function engineName(model = '') {
  return engineFor(model)?.name || model;
}

function Stat({ label, value, detail }) {
  return (
    <div className="stat">
      <span className="stat-label">{label}</span>
      <strong className="stat-value num">{value}</strong>
      {detail && <span className="stat-detail">{detail}</span>}
    </div>
  );
}

function MetricsTable({ rows, first, firstLabel }) {
  return (
    <div className="table-wrap">
      <table className="table">
        <thead>
          <tr>
            <th scope="col">{firstLabel}</th>
            <th scope="col" className="num">Answers</th>
            <th scope="col" className="num">Success</th>
            <th scope="col" className="num">p50</th>
            <th scope="col" className="num">p95</th>
            <th scope="col" className="num">Rate-limited</th>
            <th scope="col" className="num">By fallback</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={first(r)}>
              <td>{first(r)}</td>
              <td className="num">{n(r.answers)}</td>
              <td className="num">{pct(r.success_rate_pct)}</td>
              <td className="num">{formatMs(r.latency_ms.p50)}</td>
              <td className="num">{formatMs(r.latency_ms.p95)}</td>
              <td className="num">{pct(r.rate_limited_pct)}</td>
              <td className="num">{pct(r.fallback_share_pct)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Admin-only: how fast and how reliably real answers come back, over a chosen time range. */
export function ObservabilityPage({ profile }) {
  const isAdmin = Boolean(profile?.is_admin);
  const [range, setRange] = useState('7d');
  const [state, setState] = useState({ loading: true, data: null, error: '' });

  const load = useCallback(() => {
    let live = true;
    setState((s) => ({ ...s, loading: true }));
    apiGetObservability(range)
      .then((data) => live && setState({ loading: false, data, error: '' }))
      .catch((err) => live && setState({ loading: false, data: null, error: err.message || 'Could not load metrics.' }));
    return () => {
      live = false;
    };
  }, [range]);

  useEffect(() => (isAdmin ? load() : undefined), [isAdmin, load]);

  if (!isAdmin) {
    return (
      <>
        <PageHeader title="Observability" />
        <EmptyState icon={ShieldAlert} title="Administrators only" description="Ask a workspace administrator if you need system metrics." />
      </>
    );
  }

  const { data, loading, error } = state;
  const t = data?.totals;
  const cache = data?.cache;

  return (
    <>
      <PageHeader
        title="Observability"
        description="How fast and how reliably engines answer. Counts real answers only; the fabricated demo project is left out."
        actions={
          <Button variant="secondary" icon={RefreshCw} onClick={load} loading={loading}>
            Refresh
          </Button>
        }
      />

      <div className="toolbar">
        <Tabs tabs={RANGES} value={range} onChange={setRange} label="Time range" />
        {loading && <Spinner label="Loading…" />}
      </div>

      {error && (
        <p className="alert alert-error" role="alert">
          {error}
        </p>
      )}

      {t && (
        <>
          <div className="stats">
            <Stat label="Answer latency, p50" value={formatMs(t.latency_ms.p50)} detail={`p95 ${formatMs(t.latency_ms.p95)} · ${n(t.latency_ms.samples)} answers`} />
            <Stat label="Success rate" value={pct(t.success_rate_pct)} detail={`${n(t.done)} of ${n(t.answers)} finished answers`} />
            <Stat
              label="Hit a rate limit"
              value={pct(t.rate_limited_pct)}
              detail={`${n(t.rate_limited)} answers · failover saved ${pct(t.failover_recovery_pct)}`}
            />
            <Stat label="Answered by fallback" value={pct(t.fallback_share_pct)} detail={`${n(t.fallback_answers)} answers on a free fallback model`} />
          </div>

          {t.answers === 0 && !t.in_progress ? (
            <EmptyState compact title="No answers in this range" description="Pick a longer range, or run a cycle first." />
          ) : (
            <>
              <Card flush title="By engine">
                <MetricsTable rows={data.by_engine} first={(r) => engineName(r.model)} firstLabel="Engine" />
              </Card>
              <Card flush title="By day" description="Days are in UTC.">
                <MetricsTable rows={[...data.by_day].reverse()} first={(r) => r.date} firstLabel="Day" />
              </Card>
            </>
          )}
        </>
      )}

      {data && (
        <Card title="Rate limits and cache">
          <dl className="facts">
            <div>
              <dt>Engines cooling down now</dt>
              <dd className="num">{n(data.cooldowns_active)}</dd>
            </div>
            <div>
              <dt>Rate-limit failures</dt>
              <dd className="num">{n(t?.rate_limit_failures)}</dd>
            </div>
            <div>
              <dt>Cache hit rate</dt>
              <dd>
                {cache ? (
                  <>
                    <span className="num">{pct(cache.hit_ratio_pct)}</span>{' '}
                    <span className="muted small">
                      ({n(cache.hits)} hits, {n(cache.misses)} misses, {cache.backend}; since this server instance started)
                    </span>
                  </>
                ) : (
                  <span className="muted">Unavailable</span>
                )}
              </dd>
            </div>
          </dl>
        </Card>
      )}
    </>
  );
}
