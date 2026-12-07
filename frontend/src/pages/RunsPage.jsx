import { useEffect, useMemo, useState } from 'react';
import { Activity, Play, Trash2 } from 'lucide-react';
import { Button, Card, EmptyState, Field, IconButton, PageHeader, Pagination, SearchField, StatusPill, Tabs, paginate } from '../components/common/ui';
import { shortModel } from '../constants/providers';
import { dateTime, includesText, seconds } from '../utils/formatters';

const PAGE_SIZE = 20;
const IN_PROGRESS = ['running', 'queued'];

export function RunsPage({ results = [], search, setSearch, onRun, onOpen, onDelete, onClear, cycleActive }) {
  const [status, setStatus] = useState('all');
  const [model, setModel] = useState('all');
  const [from, setFrom] = useState('');
  const [to, setTo] = useState('');
  const [page, setPage] = useState(1);
  useEffect(() => setPage(1), [status, model, from, to, search]);

  const models = useMemo(() => [...new Set(results.map((r) => r.model).filter(Boolean))].sort(), [results]);
  const counts = {
    all: results.length,
    done: results.filter((r) => r.status === 'done').length,
    failed: results.filter((r) => r.status === 'failed').length,
    running: results.filter((r) => IN_PROGRESS.includes(r.status)).length,
  };

  const filtered = results.filter((r) => {
    if (status === 'running' ? !IN_PROGRESS.includes(r.status) : status !== 'all' && r.status !== status) return false;
    if (model !== 'all' && r.model !== model) return false;
    if (from && new Date(r.created_at) < new Date(`${from}T00:00:00`)) return false;
    if (to && new Date(r.created_at) > new Date(`${to}T23:59:59`)) return false;
    return includesText(`${r.prompt_text} ${r.model} #${r.id}`, search);
  });
  const view = paginate(filtered, page, PAGE_SIZE);
  const filtersSet = model !== 'all' || from || to || search;

  return (
    <>
      <PageHeader
        title="Runs"
        description="Every answer collected, newest first. Open one to see its sources and analysis."
        actions={
          <>
            <Button variant="secondary" icon={Trash2} onClick={onClear} disabled={!results.length}>
              Clear history
            </Button>
            <Button icon={Play} onClick={onRun} disabled={cycleActive}>
              {cycleActive ? 'Tracking…' : 'Run tracking'}
            </Button>
          </>
        }
      />

      <Card flush>
        <div className="toolbar">
          <Tabs
            label="Filter by status"
            value={status}
            onChange={setStatus}
            tabs={[
              { id: 'all', label: 'All', count: counts.all },
              { id: 'done', label: 'Completed', count: counts.done },
              { id: 'failed', label: 'Failed', count: counts.failed },
              { id: 'running', label: 'In progress', count: counts.running },
            ]}
          />
        </div>
        <div className="filters">
          <SearchField value={search} onChange={setSearch} placeholder="Search prompt or engine" />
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
          {filtersSet && (
            <Button
              variant="ghost"
              size="sm"
              onClick={() => {
                setModel('all');
                setFrom('');
                setTo('');
                setSearch('');
              }}
            >
              Reset
            </Button>
          )}
        </div>

        {view.rows.length ? (
          <div className="table-wrap">
            <table className="table">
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
                        {r.batch_id ? ` · batch ${r.batch_id}` : ' · single run'}
                        {r.round > 1 ? ` · round ${r.round}` : ''}
                      </small>
                    </td>
                    <td className="muted nowrap">{shortModel(r.model) || '—'}</td>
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
        ) : results.length ? (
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

        {view.pages > 1 && (
          <div className="card-foot">
            <span className="muted num">{filtered.length} runs</span>
            <Pagination page={view.page} pages={view.pages} onChange={setPage} />
          </div>
        )}
      </Card>
    </>
  );
}
