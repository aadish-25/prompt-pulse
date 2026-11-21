import { useState } from 'react';
import { Activity, Loader2, Play, Search, Trash2 } from 'lucide-react';
import { SectionHeading } from '../components/common/SectionHeading';
import { Button } from '../components/common/Button';
import { StatusPill } from '../components/common/StatusPill';
import { EmptyState } from '../components/common/EmptyState';
import { dateTime } from '../utils/formatters';

export function RunsPage({
  results = [],
  filter,
  setFilter,
  search,
  setSearch,
  onRun,
  onOpen,
  onDelete,
  onClear,
  loading,
}) {
  const [roundFilter, setRoundFilter] = useState('all');
  const [batchFilter, setBatchFilter] = useState('all');
  const [fromDate, setFromDate] = useState('');
  const [toDate, setToDate] = useState('');

  const batchIds = [
    ...new Set(results.map((r) => r.batch_id).filter(Boolean).map(String)),
  ];

  const counts = {
    all: results.length,
    done: results.filter((r) => r.status === 'done').length,
    failed: results.filter((r) => r.status === 'failed').length,
    running: results.filter((r) => ['running', 'queued'].includes(r.status)).length,
  };

  const statusRows = results.filter((r) =>
    filter === 'all'
      ? true
      : filter === 'running'
      ? ['running', 'queued'].includes(r.status)
      : r.status === filter
  );

  const visible = statusRows.filter(
    (r) =>
      `${r.prompt_text || ''} ${r.model || ''} ${r.id}`
        .toLowerCase()
        .includes(search.toLowerCase()) &&
      (roundFilter === 'all' || String(r.round) === roundFilter) &&
      (batchFilter === 'all' || String(r.batch_id || '') === batchFilter) &&
      (!fromDate || new Date(r.created_at) >= new Date(`${fromDate}T00:00:00`)) &&
      (!toDate || new Date(r.created_at) <= new Date(`${toDate}T23:59:59`))
  );

  const resetFilters = () => {
    setSearch('');
    setRoundFilter('all');
    setBatchFilter('all');
    setFromDate('');
    setToDate('');
  };

  return (
    <>
      <SectionHeading
        eyebrow="EXECUTION HISTORY"
        title="Tracking runs"
        description="Inspect individual executions, batch progress and the evidence behind every answer."
        action={
          <div className="button-row">
            <Button
              variant="secondary"
              icon={Trash2}
              onClick={onClear}
              disabled={!results.length}
            >
              Clear history
            </Button>
            <Button icon={Play} onClick={onRun}>
              New tracking cycle
            </Button>
          </div>
        }
      />

      <section className="panel">
        <div className="list-toolbar">
          <div className="filter-tabs">
            {[
              ['all', 'All runs'],
              ['done', 'Completed'],
              ['failed', 'Failed'],
              ['running', 'In progress'],
            ].map(([id, label]) => (
              <button
                key={id}
                type="button"
                onClick={() => setFilter(id)}
                className={filter === id ? 'filter-active' : ''}
              >
                {label}
                <span>{counts[id]}</span>
              </button>
            ))}
          </div>
          <span className="toolbar-count">Newest first</span>
        </div>

        <div className="run-filter-row">
          <label className="run-search-field">
            <Search size={14} />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search prompt or model…"
            />
          </label>
          <label>
            Batch
            <select
              value={batchFilter}
              onChange={(e) => setBatchFilter(e.target.value)}
            >
              <option value="all">All batches</option>
              {batchIds.map((id) => (
                <option key={id} value={id}>
                  Batch {id}
                </option>
              ))}
            </select>
          </label>
          <label>
            Round
            <select
              value={roundFilter}
              onChange={(e) => setRoundFilter(e.target.value)}
            >
              <option value="all">All rounds</option>
              <option value="1">Round 1</option>
              <option value="2">Round 2</option>
              <option value="3">Round 3</option>
            </select>
          </label>
          <label>
            From
            <input
              type="date"
              value={fromDate}
              onChange={(e) => setFromDate(e.target.value)}
            />
          </label>
          <label>
            To
            <input
              type="date"
              value={toDate}
              onChange={(e) => setToDate(e.target.value)}
            />
          </label>
          <button type="button" onClick={resetFilters}>
            Reset filters
          </button>
        </div>

        {visible.length ? (
          <div className="table-wrap">
            <table className="runs-table">
              <thead>
                <tr>
                  <th>Prompt</th>
                  <th>Batch</th>
                  <th>Model</th>
                  <th>Status</th>
                  <th>Duration</th>
                  <th>Created</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {visible.map((r) => (
                  <tr
                    key={r.id}
                    className="click-row"
                    onClick={() => onOpen(r)}
                  >
                    <td>
                      <span className="prompt-cell">
                        {r.prompt_text || `Prompt #${r.prompt_id}`}
                      </span>
                      <small className="table-subline">
                        Execution #{r.id} · Round {r.round}
                      </small>
                    </td>
                    <td>
                      {r.batch_id ? (
                        <span className="batch-tag">Batch {r.batch_id}</span>
                      ) : (
                        'Single'
                      )}
                    </td>
                    <td>
                      <span className="model-cell">{r.model || '—'}</span>
                    </td>
                    <td>
                      <StatusPill status={r.status} />
                    </td>
                    <td>
                      {r.duration_ms
                        ? `${(r.duration_ms / 1000).toFixed(1)}s`
                        : '—'}
                    </td>
                    <td>{dateTime(r.created_at)}</td>
                    <td>
                      <button
                        type="button"
                        className="row-more"
                        onClick={(e) => {
                          e.stopPropagation();
                          onDelete(r.id);
                        }}
                        title="Delete execution"
                      >
                        <Trash2 size={15} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <EmptyState
            icon={Activity}
            title="No runs in this view"
            description="Adjust the filters or start a tracking batch to see executions."
            action={
              <Button icon={Play} onClick={onRun}>
                Start tracking
              </Button>
            }
          />
        )}
      </section>

      {loading && (
        <div className="page-loading">
          <Loader2 size={15} /> Refreshing execution history…
        </div>
      )}
    </>
  );
}

export default RunsPage;
