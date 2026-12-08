import { useEffect, useState } from 'react';
import { RefreshCw, ShieldAlert } from 'lucide-react';
import { Badge, Button, Card, EmptyState, PageHeader, Pagination, SearchField, Spinner } from '../components/common/ui';
import { apiGetAdminUsers } from '../services/api';
import { useDebounced } from '../hooks/useProjectQuery';
import { toDate } from '../utils/formatters';
import { engineFor } from '../constants/providers';

const KEY_LABELS = { openrouter: 'OpenRouter', groq: 'Groq', gemini: 'Gemini', deepseek: 'DeepSeek', tavily: 'Tavily' };
const QUEUE_LABELS = { qstash: 'Upstash QStash', inline: 'The API process' };

// "OR: google/gemini-2.5-flash" -> "Gemini 2.5 Flash (OpenRouter)", so models with the same family stay distinct.
const ROUTES = { OR: 'OpenRouter', GROQ: 'Groq', GM: 'Google', DS: 'DeepSeek', AR: 'Anthropic' };
function engineName(model = '') {
  const engine = engineFor(model);
  if (engine) return engine.name;
  const [prefix, id = ''] = model.includes(':') ? model.split(/:\s*/, 2) : ['', model];
  const name = id.split('/').pop().replace(/-/g, ' ');
  return ROUTES[prefix] ? `${name} (${ROUTES[prefix]})` : name;
}

const sum = (obj = {}) => Object.values(obj).reduce((a, b) => a + (b || 0), 0);
const n = (v) => (v ?? 0).toLocaleString();

function formatValue(value) {
  if (value === null || value === undefined) return '—';
  if (typeof value === 'boolean') return value ? 'Yes' : 'No';
  if (typeof value === 'number') return value.toLocaleString();
  if (typeof value === 'object') return JSON.stringify(value);
  return String(value);
}

function OnOff({ on, onLabel = 'On', offLabel = 'Off' }) {
  return on ? <Badge tone="ok">{onLabel}</Badge> : <span className="muted">{offLabel}</span>;
}

function CronStatus({ cron }) {
  if (!cron?.last_tick_at) return <Badge tone="bad">Never ran</Badge>;
  const ago = cron.minutes_since_tick === 0 ? 'just now' : `${n(cron.minutes_since_tick)} min ago`;
  return <Badge tone={cron.healthy ? 'ok' : 'bad'}>{cron.healthy ? `Ran ${ago}` : `Last ran ${ago}`}</Badge>;
}

function AnswerWindow({ label, counts = {} }) {
  const total = counts.total ?? sum(counts);
  const inProgress = (counts.running || 0) + (counts.queued || 0);
  return (
    <div>
      <dt>{label}</dt>
      <dd>
        <span className="num">{n(total)}</span>
        {total > 0 && (
          <span className="muted small">
            {' '}
            ({n(counts.done)} done, {n(counts.failed)} failed{inProgress ? `, ${n(inProgress)} in progress` : ''}
            {counts.other ? `, ${n(counts.other)} other` : ''})
          </span>
        )}
      </dd>
    </div>
  );
}

const USERS_PAGE = 25;

/** Accounts, newest first, a page at a time from the server. */
function AccountsCard() {
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState('');
  const q = useDebounced(search);
  const [state, setState] = useState({ loading: true, data: null, error: '' });
  useEffect(() => setPage(1), [q]);
  useEffect(() => {
    let live = true;
    setState((s) => ({ ...s, loading: true }));
    apiGetAdminUsers({ page, size: USERS_PAGE, q })
      .then((data) => live && setState({ loading: false, data, error: '' }))
      .catch((err) => live && setState({ loading: false, data: null, error: err.message || 'Could not load accounts.' }));
    return () => {
      live = false;
    };
  }, [page, q]);
  const data = state.data;

  return (
    <Card flush title="Accounts" description={data ? `${n(data.total)} accounts, newest first.` : undefined}>
      <div className="toolbar">
        <SearchField value={search} onChange={setSearch} placeholder="Search username or email" className="toolbar-search" />
        {state.loading && <Spinner label="Loading…" />}
      </div>
      {state.error && <p className="alert alert-error">{state.error}</p>}
      {data?.items?.length ? (
        <div className="table-wrap">
          <table className="table table-accounts">
            <colgroup>
              <col />
              <col className="col-date" />
              <col className="col-n" />
              <col className="col-n" />
              <col className="col-n" />
              <col className="col-keys" />
            </colgroup>
            <thead>
              <tr>
                <th scope="col">Account</th>
                <th scope="col">Joined</th>
                <th scope="col" className="num">Projects</th>
                <th scope="col" className="num">Answers</th>
                <th scope="col" className="num">Free runs used</th>
                <th scope="col">Own keys</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((u) => (
                <tr key={u.id}>
                  <td className="cell-main">
                    <strong className="truncate">{u.username}</strong> {u.role === 'admin' && <Badge>Admin</Badge>}
                    <div className="muted small truncate">{u.email}</div>
                  </td>
                  <td className="muted small">{u.created_at ? toDate(u.created_at).toLocaleDateString() : 'Unknown'}</td>
                  <td className="num">{n(u.projects)}</td>
                  <td className="num">{n(u.answers)}</td>
                  <td className="num">{n(u.trial_runs_used)}</td>
                  <td className="small">{u.saved_keys.length ? u.saved_keys.map((k) => KEY_LABELS[k] || k).join(', ') : <span className="muted">None</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        !state.loading && <EmptyState compact title={q ? 'No accounts match' : 'No accounts yet'} />
      )}
      {data && data.pages > 1 && (
        <div className="card-foot">
          <span className="muted num">
            Page {data.page} of {data.pages}
          </span>
          <Pagination page={data.page} pages={data.pages} onChange={setPage} />
        </div>
      )}
    </Card>
  );
}

/** Admin-only: usage across all accounts, key and background-job health, cache stats. */
export function DiagnosticsPage({ profile, usage, cacheStats, apiHealth, loading, onRefresh }) {
  if (!profile?.is_admin) {
    return (
      <>
        <PageHeader title="Admin" />
        <EmptyState icon={ShieldAlert} title="Administrators only" description="Ask a workspace administrator if you need system diagnostics." />
      </>
    );
  }

  const healthy = apiHealth?.status === 'ok';
  const system = usage?.system;
  const engines = Object.entries(usage?.answers_by_engine_30d || {});

  return (
    <>
      <PageHeader
        title="Admin"
        description="Usage across every account, and the health of the work that runs in the background."
        actions={
          <Button variant="secondary" icon={RefreshCw} onClick={onRefresh} loading={loading}>
            Refresh
          </Button>
        }
      />

      {!usage && !loading && (
        <p className="alert alert-error" role="alert">
          Couldn’t load usage. Check the API is reachable, then refresh.
        </p>
      )}

      {usage && (
        <>
          <div className="grid grid-2">
            <Card title="Usage">
              <dl className="facts">
                <div>
                  <dt>Accounts</dt>
                  <dd>
                    <span className="num">{n(usage.users.total)}</span> <span className="muted small">({n(usage.users.new_7d)} new this week)</span>
                  </dd>
                </div>
                <div>
                  <dt>Free runs used</dt>
                  <dd className="num">{n(usage.users.trial_runs_used)}</dd>
                </div>
                <AnswerWindow label="Answers, 24 hours" counts={usage.answers['24h']} />
                <AnswerWindow label="Answers, 7 days" counts={usage.answers['7d']} />
                <AnswerWindow label="Answers, 30 days" counts={usage.answers['30d']} />
                <div>
                  <dt>Cycles in progress</dt>
                  <dd className="num">{n(usage.cycles_running)}</dd>
                </div>
              </dl>
            </Card>

            <Card title="Background work">
              <dl className="facts">
                <div>
                  <dt>API</dt>
                  <dd>{apiHealth ? <Badge tone={healthy ? 'ok' : 'bad'}>{apiHealth.status}</Badge> : <span className="muted">Not checked yet</span>}</dd>
                </div>
                <div>
                  <dt>Answers run in</dt>
                  <dd>{QUEUE_LABELS[system.queue_mode] || system.queue_mode}</dd>
                </div>
                <div>
                  <dt>Scheduler</dt>
                  <dd>
                    <CronStatus cron={system.cron} />
                  </dd>
                </div>
                {system.cron?.last_result && (
                  <div>
                    <dt>Last check</dt>
                    <dd className="small">
                      {n(system.cron.last_result.started_cycles?.length)} scheduled cycles started, {n(system.cron.last_result.skipped_projects?.length)} skipped,{' '}
                      {n(system.cron.last_result.stuck_closed)} stuck cycles closed
                    </dd>
                  </div>
                )}
                <div>
                  <dt>Email</dt>
                  <dd>
                    <OnOff on={system.email} offLabel="Not set up" />
                  </dd>
                </div>
                <div>
                  <dt>Saved user keys</dt>
                  <dd>
                    <OnOff on={system.key_storage} offLabel="Off (ENCRYPTION_SECRET not set)" />
                  </dd>
                </div>
              </dl>
            </Card>
          </div>

          <div className="grid grid-2">
            <Card title="Server keys" description="Whether each key is set. The keys themselves never leave the server.">
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th scope="col">Provider</th>
                      <th scope="col">Main</th>
                      <th scope="col">Free trial</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.keys(KEY_LABELS).map((k) => (
                      <tr key={k}>
                        <td>{KEY_LABELS[k]}</td>
                        <td>
                          <OnOff on={system.keys.server[k]} onLabel="Set" offLabel="Not set" />
                        </td>
                        <td>{k in system.keys.trial ? <OnOff on={system.keys.trial[k]} onLabel="Set" offLabel="Not set" /> : <span className="muted">—</span>}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="muted small">
                Free trial: {system.trial.runs} runs of up to {system.trial.prompts_per_run} prompts, on{' '}
                {system.trial.engines.length ? system.trial.engines.map(engineName).join(', ') : 'no engines (no trial keys set)'}.
              </p>
            </Card>

            <Card title="Answers by engine, 30 days">
              {engines.length ? (
                <dl className="facts">
                  {engines.map(([model, count]) => (
                    <div key={model}>
                      <dt>{engineName(model)}</dt>
                      <dd className="num">{n(count)}</dd>
                    </div>
                  ))}
                </dl>
              ) : (
                <p className="muted">No answers in the last 30 days.</p>
              )}
            </Card>
          </div>

          <AccountsCard />
        </>
      )}

      <Card title="Cache">
        {cacheStats ? (
          <dl className="facts facts-grid">
            {Object.entries(cacheStats).map(([k, v]) => (
              <div key={k}>
                <dt>{k.replace(/_/g, ' ')}</dt>
                <dd className="mono">{formatValue(v)}</dd>
              </div>
            ))}
          </dl>
        ) : (
          <p className="muted">{loading ? 'Loading…' : 'Cache statistics are unavailable.'}</p>
        )}
      </Card>
    </>
  );
}
