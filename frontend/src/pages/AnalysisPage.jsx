import { useCallback, useEffect, useState } from 'react';
import { BrainCircuit, CalendarDays, PanelLeftClose, PanelLeftOpen, SlidersHorizontal, X } from 'lucide-react';
import { Button, EmptyState, PageHeader, SearchField, Spinner, StatusPill, useDismiss } from '../components/common/ui';
import { apiGetExecution, apiGetRunsByPrompt, apiGetVisibilityScore, apiListRuns } from '../services/api';
import { useProjectQuery } from '../hooks/useProjectQuery';
import { RunEvidence } from '../components/RunEvidence';
import { ScoreBreakdown } from '../components/common/VisibilityScore';
import { shortModel } from '../constants/providers';
import { cx, dateTime, includesText, seconds, shortDate } from '../utils/formatters';

const daysAgo = (n) => {
  const d = new Date();
  d.setHours(0, 0, 0, 0);
  d.setDate(d.getDate() - n);
  return d;
};

const WHEN = [
  { id: 'all', label: 'Any time', since: () => null },
  { id: 'today', label: 'Today', since: () => daysAgo(0) },
  { id: '7', label: 'Last 7 days', since: () => daysAgo(6) },
  { id: '30', label: 'Last 30 days', since: () => daysAgo(29) },
];

const NO_FILTERS = { engines: [], when: 'all', day: '', hideFailed: false };

const localDay = (iso) => {
  const d = new Date(iso);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
};

/** Does a run pass the filters? The same filters apply to every prompt. */
function matches(r, f) {
  if (f.engines.length && !f.engines.includes(r.model)) return false;
  if (f.hideFailed && r.status === 'failed') return false;
  if (f.when === 'day') return !f.day || localDay(r.created_at) === f.day;
  const since = WHEN.find((w) => w.id === f.when)?.since();
  return !since || new Date(r.created_at) >= since;
}

/** One line saying which filters are on, for the button's neighbour. */
function describe(f) {
  const parts = [];
  if (f.engines.length) parts.push(f.engines.length > 2 ? `${f.engines.length} engines` : f.engines.map(shortModel).join(', '));
  if (f.when === 'day' && f.day) parts.push(new Date(`${f.day}T00:00`).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' }));
  else if (f.when !== 'all' && f.when !== 'day') parts.push(WHEN.find((w) => w.id === f.when)?.label);
  return parts;
}

/** The Filters button and its panel: engines, a time range or one calendar day. */
function RunFilters({ filters, onChange, engines }) {
  const [open, setOpen] = useState(false);
  const close = useCallback(() => setOpen(false), []);
  const ref = useDismiss(open, close);
  const set = (patch) => onChange({ ...filters, ...patch });
  // No engines picked means all of them, so unticking one keeps the rest.
  const toggleEngine = (m) => {
    const current = filters.engines.length ? filters.engines : engines;
    const next = current.includes(m) ? current.filter((x) => x !== m) : [...current, m];
    set({ engines: next.length === engines.length ? [] : next });
  };
  const active = describe(filters);

  return (
    <div className="run-filter-bar">
      <div className="run-filter" ref={ref}>
        <Button variant="secondary" size="sm" icon={SlidersHorizontal} aria-expanded={open} onClick={() => setOpen((v) => !v)}>
          Filters{active.length ? ` · ${active.length}` : ''}
        </Button>
        {open && (
          <div className="menu run-filter-panel" role="dialog" aria-label="Filter runs">
            <fieldset className={engines.length > 3 ? 'engine-cols' : undefined}>
              <legend>Engines</legend>
              {engines.map((m) => (
                <label key={m} className="check-row">
                  <input type="checkbox" checked={!filters.engines.length || filters.engines.includes(m)} onChange={() => toggleEngine(m)} />
                  {shortModel(m)}
                </label>
              ))}
              {filters.engines.length > 0 && (
                <button type="button" className="link" onClick={() => set({ engines: [] })}>
                  All engines
                </button>
              )}
            </fieldset>
            <fieldset>
              <legend>When</legend>
              {WHEN.map((w) => (
                <label key={w.id} className="check-row">
                  <input type="radio" name="run-when" checked={filters.when === w.id} onChange={() => set({ when: w.id })} />
                  {w.label}
                </label>
              ))}
              <label className="check-row">
                <input type="radio" name="run-when" checked={filters.when === 'day'} onChange={() => set({ when: 'day' })} />
                <CalendarDays size={14} aria-hidden /> On a date
              </label>
              {filters.when === 'day' && (
                <input
                  className="input input-sm"
                  type="date"
                  value={filters.day}
                  max={localDay(new Date().toISOString())}
                  onChange={(e) => set({ day: e.target.value })}
                  aria-label="Date"
                />
              )}
            </fieldset>
            <div className="run-filter-foot">
              <button type="button" className="link" onClick={() => onChange({ ...NO_FILTERS, hideFailed: filters.hideFailed })}>
                Reset
              </button>
              <Button size="sm" onClick={close}>
                Done
              </Button>
            </div>
          </div>
        )}
      </div>
      <label className="filter-check">
        <input type="checkbox" checked={filters.hideFailed} onChange={(e) => set({ hideFailed: e.target.checked })} /> Hide failed
      </label>
      {active.map((label) => (
        <span key={label} className="filter-tag">
          {label}
        </span>
      ))}
      {active.length > 0 && (
        <button type="button" className="icon-link" onClick={() => onChange({ ...NO_FILTERS, hideFailed: filters.hideFailed })} aria-label="Clear filters">
          <X size={13} aria-hidden /> Clear
        </button>
      )}
    </div>
  );
}

/**
 * Read answers prompt by prompt. The rail comes from a per-prompt rollup; the run
 * picker loads that prompt's runs; the answer itself is fetched when it's shown.
 */
export function AnalysisPage({ project, engines: projectEngines = [], dataVersion, activeRunId, setActiveRunId, onOpenProject }) {
  const [query, setQuery] = useState('');
  const [promptId, setPromptId] = useState(null);
  const [railOpen, setRailOpen] = useState(true);
  // One set of filters for every prompt, so switching prompts keeps them.
  const [filters, setFilters] = useState(NO_FILTERS);

  const byPrompt = useProjectQuery(() => apiGetRunsByPrompt(project.id), [project.id, dataVersion]);
  const score = useProjectQuery(() => apiGetVisibilityScore(project.id), [project.id, dataVersion]);
  const groups = byPrompt.data || [];
  const visible = groups.filter((g) => includesText(g.text, query));
  const totalRuns = groups.reduce((n, g) => n + g.runs, 0);

  const detail = useProjectQuery(() => apiGetExecution(activeRunId), [activeRunId, dataVersion], { enabled: Boolean(activeRunId) });
  // A run opened by link or from the Runs page selects its own prompt. Until that run
  // has loaded, no prompt is picked, so the newest prompt can't override it.
  const waitingForRun = promptId == null && activeRunId && !detail.data && !detail.error;
  const selectedPromptId = promptId ?? (waitingForRun ? null : detail.data?.prompt_id ?? groups[0]?.prompt_id ?? null);
  const activeGroup = groups.find((g) => g.prompt_id === selectedPromptId);
  // Hold on to the prompt once known, so picking another of its runs never blanks the pane.
  useEffect(() => {
    if (promptId == null && selectedPromptId != null) setPromptId(selectedPromptId);
  }, [promptId, selectedPromptId]);

  const promptRuns = useProjectQuery(
    () => apiListRuns(project.id, { promptId: selectedPromptId, limit: 200 }),
    [project.id, selectedPromptId, dataVersion],
    { enabled: selectedPromptId != null }
  );
  const allRuns = promptRuns.data?.items || [];
  // "Run 7" is the 7th time this prompt was run, on any engine, counted oldest first.
  const runNumber = {};
  [...allRuns]
    .sort((a, b) => new Date(a.created_at) - new Date(b.created_at) || a.id - b.id)
    .forEach((r, i) => {
      runNumber[r.id] = i + 1;
    });
  const engines = [...new Set([...projectEngines, ...allRuns.map((r) => r.model)].filter(Boolean))];
  // Newest first, so the first card is always the latest run.
  const runs = allRuns
    .filter((r) => matches(r, filters))
    .sort((a, b) => new Date(b.created_at) - new Date(a.created_at) || b.id - a.id);

  const pickPrompt = (id) => {
    if (id !== selectedPromptId) setActiveRunId(null);
    setPromptId(id);
  };

  // Show the newest run that matches the filters until the user picks one.
  useEffect(() => {
    if (!promptRuns.data) return;
    if (runs.length && !runs.some((r) => String(r.id) === String(activeRunId))) setActiveRunId(runs[0].id);
  }, [promptRuns.data, filters]); // eslint-disable-line react-hooks/exhaustive-deps

  // A link to a run in another of your projects switches to that project.
  const runProject = detail.data?.project_id;
  useEffect(() => {
    if (runProject && project.id && String(runProject) !== String(project.id) && onOpenProject) onOpenProject(runProject);
  }, [runProject, project.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const activeRow = allRuns.find((r) => String(r.id) === String(activeRunId));
  const activeRun = detail.data && String(detail.data.id) === String(activeRunId) ? detail.data : null;

  if (byPrompt.loading && !groups.length) {
    return (
      <>
        <PageHeader title="Analysis" />
        <div className="page-loading">
          <Spinner label="Loading answers…" />
        </div>
      </>
    );
  }

  if (!groups.length) {
    return (
      <>
        <PageHeader title="Analysis" />
        <EmptyState
          icon={BrainCircuit}
          title="Nothing to analyse yet"
          description="Once a run completes, you can read each answer here with its sources and brand analysis."
        />
      </>
    );
  }

  return (
    <>
      <PageHeader
        title="Analysis"
        description={`Read every answer with the sources behind it. ${groups.length} prompts, ${totalRuns} answers.`}
        actions={
          <Button variant="secondary" icon={railOpen ? PanelLeftClose : PanelLeftOpen} onClick={() => setRailOpen((v) => !v)}>
            {railOpen ? 'Hide prompts' : 'Show prompts'}
          </Button>
        }
      />

      <ScoreBreakdown report={score.data} />

      <div className={cx('split split-panes', !railOpen && 'is-rail-hidden')}>
        <aside className="split-rail card" aria-label="Prompts with runs" hidden={!railOpen}>
          <div className="rail-head">
            <h2 className="rail-title">
              Prompts <span className="muted num">{groups.length}</span>
            </h2>
            <SearchField value={query} onChange={setQuery} placeholder="Find a prompt" />
          </div>
          <ul className="rail-list">
            {visible.map((g) => {
              const on = g.prompt_id === selectedPromptId;
              return (
                <li key={g.prompt_id}>
                  <button
                    type="button"
                    className={cx('rail-item', on && 'is-active')}
                    aria-current={on ? 'true' : undefined}
                    onClick={() => pickPrompt(g.prompt_id)}
                  >
                    <span className="rail-text">{g.text}</span>
                    <small className="muted num">
                      {g.done ? `Mentioned in ${g.mentioned}/${g.done}` : 'No completed runs'} · {shortDate(g.last_run_at)}
                    </small>
                  </button>
                </li>
              );
            })}
            {!visible.length && <li className="muted rail-empty">No prompts match.</li>}
          </ul>
        </aside>

        <section className="card split-detail" aria-label="Selected run">
          {activeGroup && (
            <>
              <header className="detail-head">
                <h2>{activeGroup.text}</h2>
                {activeRow?.answered_by && (
                  <p className="cell-note">
                    {shortModel(activeRow.model)} was rate-limited, so a free fallback model wrote this answer. It isn’t counted in the
                    per-engine numbers.
                  </p>
                )}
                <RunFilters filters={filters} onChange={setFilters} engines={engines} />
                {runs.length ? (
                  <ol className="run-strip" aria-label={`${runs.length} runs`}>
                    {runs.map((r, i) => {
                      const on = String(r.id) === String(activeRunId);
                      return (
                        <li key={r.id}>
                          <button
                            type="button"
                            className={cx('run-pill', on && 'is-active', r.status === 'failed' && 'is-failed')}
                            aria-current={on ? 'true' : undefined}
                            title={`Run #${r.id}`}
                            onClick={() => setActiveRunId(r.id)}
                          >
                            <strong>
                              Run {runNumber[r.id]}
                              {i === 0 && <span className="run-pill-tag">latest</span>}
                            </strong>
                            <small className="num">
                              {`${shortModel(r.model) || 'Unknown engine'} · ${dateTime(r.created_at)}`}
                              {r.status === 'failed' && <span className="run-pill-failed"> · failed</span>}
                            </small>
                          </button>
                        </li>
                      );
                    })}
                  </ol>
                ) : (
                  !promptRuns.loading && (
                    <p className="muted run-strip-empty">
                      No runs of this prompt match the filters.{' '}
                      <button type="button" className="link" onClick={() => setFilters(NO_FILTERS)}>
                        Clear filters
                      </button>
                    </p>
                  )
                )}
                {activeRow && (
                  <div className="detail-meta">
                    <span>
                      Run {runNumber[activeRow.id]} · {shortModel(activeRow.model) || 'Unknown engine'} · {dateTime(activeRow.created_at)}
                    </span>
                    <StatusPill status={activeRow.status} />
                    <span className="muted num">{seconds(activeRow.duration_ms)}</span>
                  </div>
                )}
              </header>
              {activeRun ? (
                <RunEvidence run={activeRun} ownDomains={project?.domain || []} />
              ) : detail.error ? (
                <p className="alert alert-error">
                  <span>{detail.error}</span>
                </p>
              ) : (
                <div className="page-loading">
                  <Spinner label="Loading answer…" />
                </div>
              )}
            </>
          )}
        </section>
      </div>
    </>
  );
}
