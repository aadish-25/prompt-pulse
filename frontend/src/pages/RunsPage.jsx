import { useCallback, useState } from 'react';
import { Activity, Play, RotateCcw, Trash2 } from 'lucide-react';
import { Button, Card, EmptyState, Field, IconButton, PageHeader, SearchField, Spinner, StatusPill, Tabs } from '../components/common/ui';
import { shortModel } from '../constants/providers';
import { apiGetFailedPairs, apiListRuns } from '../services/api';
import { useDebounced, useProjectQuery, useRunPages } from '../hooks/useProjectQuery';
import { dateTime, number, seconds } from '../utils/formatters';

const PAGE_SIZE = 50;

/** Every answer, newest first, read from the server a page at a time. */
export function RunsPage({ projectId, runStats, dataVersion, search, setSearch, onRun, onRetryFailed, onOpen, onDelete, onClear, cycleActive }) {
  const [status, setStatus] = useState('all');
  const [model, setModel] = useState('all');
  const [from, setFrom] = useState('');
  const [to, setTo] = useState('');
  const q = useDebounced(search);

  const filters = { status: status === 'all' ? '' : status, model: model === 'all' ? '' : model, q, from, to };
  const filtersKey = `${projectId}|${JSON.stringify(filters)}`;
  const fetchPage = useCallback((cursor) => apiListRuns(projectId, { limit: PAGE_SIZE, cursor, ...filters }), [filtersKey]); // eslint-disable-line react-hooks/exhaustive-deps
  const { items: rows, loading, error, hasMore, loadMore } = useRunPages(fetchPage, filtersKey, dataVersion);

  const retry = useProjectQuery(() => apiGetFailedPairs(projectId), [projectId, dataVersion]);
  const retryable = retry.data?.total || 0;
  const retryEngines = Object.keys(retry.data?.by_engine || {}).map(shortModel);

  const byStatus = runStats?.by_status || {};
  const total = runStats?.total || 0;
  const running = total - (byStatus.done || 0) - (byStatus.failed || 0);
  const models = Object.keys(runStats?.by_model || {}).filter((m) => m !== 'unknown').sort();
  const filtersSet = model !== 'all' || from || to || search;
  const view = { rows };

  return (
    <>
      <PageHeader
        title="Runs"
        description="Every answer collected, newest first. Open one to see its sources and analysis."
        actions={
          <>
            <Button variant="secondary" icon={Trash2} onClick={onClear} disabled={!total}>
              Clear history
            </Button>
            <Button icon={Play} onClick={onRun} disabled={cycleActive}>
              {cycleActive ? 'Tracking…' : 'Run tracking'}
            </Button>
          </>
        }
      />

      <Card className="runs-filters">
        <div className="runs-tabs-row">
        <Tabs
          label="Filter by status"
          variant="underline"
          value={status}
          onChange={setStatus}
          tabs={[
            { id: 'all', label: 'All', count: total },
            { id: 'done', label: 'Completed', count: byStatus.done || 0 },
            { id: 'failed', label: 'Failed', count: byStatus.failed || 0 },
            { id: 'running', label: 'In progress', count: running },
          ]}
        />
        {retryable > 0 && (status === 'all' || status === 'failed') && (
          <div className="retry-failed">
            <span className="muted">
              {retryable} failed {retryable === 1 ? 'run' : 'runs'} to retry · {retryEngines.join(', ')}
            </span>
            <Button variant="secondary" size="sm" icon={RotateCcw} onClick={onRetryFailed} disabled={cycleActive}>
              Retry failed
            </Button>
          </div>
        )}
        </div>
        <div className="runs-filter-row">
          <div className="field">
            <span className="field-label" aria-hidden>
              Search
            </span>
            <SearchField value={search} onChange={setSearch} placeholder="Prompt or engine" label="Search runs" />
          </div>
          <Field label="Engine">
            <select className="input" value={model} onChange={(e) => setModel(e.target.value)}>
              <option value="all">All engines</option>
              {models.map((m) => (
                <option key={m} value={m}>
                  {shortModel(m)}
                </option>
              ))}
            </select>
          </Field>
          <Field label="From">
            <input className="input" type="date" value={from} onChange={(e) => setFrom(e.target.value)} />
          </Field>
          <Field label="To">
            <input className="input" type="date" value={to} onChange={(e) => setTo(e.target.value)} />
          </Field>
          <Button
            variant="ghost"
            className="runs-reset"
            disabled={!filtersSet}
            onClick={() => {
              setModel('all');
              setFrom('');
              setTo('');
              setSearch('');
            }}
          >
            Reset
          </Button>
        </div>
      </Card>

      <Card flush className="runs-table-card">
        {view.rows.length ? (
          <div className="table-wrap">
            <table className="table table-runs">
              <colgroup>
                <col />
                <col className="col-engine" />
                <col className="col-status" />
                <col className="col-time" />
                <col className="col-created" />
                <col className="col-actions" />
              </colgroup>
              <thead>
                <tr>
                  <th>Prompt</th>
                  <th>Engine</th>
                  <th>Status</th>
                  <th className="num">Time</th>
                  <th className="num">Created</th>
                  <th>
                    <span className="sr-only">Actions</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {view.rows.map((r) => (
                  <tr key={r.id} className="is-clickable" onClick={() => onOpen(r)}>
                    <td className="cell-main">
                      <button type="button" className="row-link truncate" onClick={(e) => { e.stopPropagation(); onOpen(r); }}>
                        {r.prompt_text || `Prompt #${r.prompt_id}`}
                      </button>
                      <small className="muted num">
                        #{r.id}
                        {r.cycle_id ? ` · run #${r.cycle_id}` : r.batch_id ? ` · batch ${r.batch_id}` : ' · single run'}
                        {r.round > 1 ? ` · round ${r.round}` : ''}
                      </small>
                    </td>
                    <td className="muted nowrap">
                      {shortModel(r.model) || '—'}
                      {r.answered_by && (
                        <small className="cell-note" title={`Written by ${r.answered_by} while ${shortModel(r.model)} was rate-limited`}>
                          via free fallback
                        </small>
                      )}
                    </td>
                    <td>
                      <StatusPill status={r.status} />
                    </td>
                    <td className="num">{seconds(r.duration_ms)}</td>
                    <td className="num nowrap">{dateTime(r.created_at)}</td>
                    <td className="cell-actions">
                      <IconButton
                        icon={Trash2}
                        label={`Delete run #${r.id}`}
                        className="is-danger"
                        onClick={(e) => {
                          e.stopPropagation();
                          onDelete(r.id);
                        }}
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : loading ? (
          <div className="page-loading">
            <Spinner label="Loading runs…" />
          </div>
        ) : error ? (
          <EmptyState compact title="Couldn’t load runs" description={error} />
        ) : total ? (
          <EmptyState compact title="No runs match these filters" />
        ) : (
          <EmptyState
            icon={Activity}
            title="No runs yet"
            description="Start a tracking cycle to send your active prompts to AI engines."
            action={
              <Button icon={Play} onClick={onRun} disabled={cycleActive}>
                Run tracking
              </Button>
            }
          />
        )}

        {rows.length > 0 && (
          <div className="card-foot">
            <span className="muted num">
              Showing {number(rows.length)}
              {!filtersSet && status === 'all' ? ` of ${number(total)}` : ''} runs
            </span>
            {hasMore && (
              <Button variant="secondary" size="sm" loading={loading} onClick={loadMore}>
                Load more
              </Button>
            )}
          </div>
        )}
      </Card>
    </>
  );
}
