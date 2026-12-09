import { useEffect, useState } from 'react';
import { BrainCircuit, PanelLeftClose, PanelLeftOpen } from 'lucide-react';
import { Button, EmptyState, PageHeader, SearchField, Spinner, StatusPill } from '../components/common/ui';
import { apiGetExecution, apiGetRunsByPrompt, apiGetVisibilityScore, apiListRuns } from '../services/api';
import { useProjectQuery } from '../hooks/useProjectQuery';
import { RunEvidence } from '../components/RunEvidence';
import { ScoreBreakdown } from '../components/common/VisibilityScore';
import { shortModel } from '../constants/providers';
import { cx, dateTime, includesText, seconds, shortDate } from '../utils/formatters';

/**
 * Read answers prompt by prompt. The rail comes from a per-prompt rollup; the run
 * picker loads that prompt's runs; the answer itself is fetched when it's shown.
 */
export function AnalysisPage({ project, dataVersion, activeRunId, setActiveRunId }) {
  const [query, setQuery] = useState('');
  const [promptId, setPromptId] = useState(null);
  const [railOpen, setRailOpen] = useState(true);
  const [engine, setEngine] = useState('');

  const byPrompt = useProjectQuery(() => apiGetRunsByPrompt(project.id), [project.id, dataVersion]);
  const score = useProjectQuery(() => apiGetVisibilityScore(project.id), [project.id, dataVersion]);
  const groups = byPrompt.data || [];
  const visible = groups.filter((g) => includesText(g.text, query));
  const totalRuns = groups.reduce((n, g) => n + g.runs, 0);

  const detail = useProjectQuery(() => apiGetExecution(activeRunId), [activeRunId, dataVersion], { enabled: Boolean(activeRunId) });
  // A run opened from elsewhere selects its prompt; otherwise the latest prompt.
  const selectedPromptId = promptId ?? detail.data?.prompt_id ?? groups[0]?.prompt_id ?? null;
  const activeGroup = groups.find((g) => g.prompt_id === selectedPromptId);

  const promptRuns = useProjectQuery(
    () => apiListRuns(project.id, { promptId: selectedPromptId, limit: 50 }),
    [project.id, selectedPromptId, dataVersion],
    { enabled: selectedPromptId != null },
  );
  const allRuns = promptRuns.data?.items || [];
  // One prompt can run on several engines, many times: pick the engine, then the run.
  const engines = [...new Set(allRuns.map((r) => r.model).filter(Boolean))];
  const runs = engine && engines.includes(engine) ? allRuns.filter((r) => r.model === engine) : allRuns;

  // A new prompt starts on all engines.
  useEffect(() => setEngine(''), [selectedPromptId]);

  // Show the newest run for the chosen engine until the user picks one.
  useEffect(() => {
    if (runs.length && !runs.some((r) => String(r.id) === String(activeRunId))) setActiveRunId(runs[0].id);
  }, [promptRuns.data, engine]); // eslint-disable-line react-hooks/exhaustive-deps

  const activeRow = runs.find((r) => String(r.id) === String(activeRunId));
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
                    onClick={() => setPromptId(g.prompt_id)}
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
                <div className="detail-meta">
                  {engines.length > 1 && (
                    <label className="run-picker">
                      <span className="sr-only">Engine</span>
                      <select className="input input-sm" value={engine} onChange={(e) => setEngine(e.target.value)}>
                        <option value="">All engines ({allRuns.length})</option>
                        {engines.map((m) => (
                          <option key={m} value={m}>
                            {shortModel(m)} ({allRuns.filter((r) => r.model === m).length})
                          </option>
                        ))}
                      </select>
                    </label>
                  )}
                  <label className="run-picker">
                    <span className="sr-only">Run</span>
                    <select className="input input-sm" value={activeRunId || ''} onChange={(e) => setActiveRunId(Number(e.target.value))}>
                      {runs.map((r, i) => (
                        <option key={r.id} value={r.id}>
                          {`Run ${r.id} · ${dateTime(r.created_at)}${engine ? '' : ` · ${shortModel(r.model) || 'Unknown engine'}`}${i === 0 ? ' (latest)' : ''}`}
                        </option>
                      ))}
                    </select>
                  </label>
                  {activeRow && <StatusPill status={activeRow.status} />}
                  {activeRow && <span className="muted num">{seconds(activeRow.duration_ms)}</span>}
                </div>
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
