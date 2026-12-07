import { useMemo, useState } from 'react';
import { BrainCircuit } from 'lucide-react';
import { EmptyState, PageHeader, SearchField, StatusPill } from '../components/common/ui';
import { RunEvidence } from '../components/RunEvidence';
import { shortModel } from '../constants/providers';
import { cx, dateTime, includesText, seconds, shortDate } from '../utils/formatters';

/** Groups runs by prompt, newest activity first. */
function groupByPrompt(results) {
  const groups = new Map();
  results.forEach((r) => {
    const key = String(r.prompt_id ?? r.prompt_text ?? r.id);
    if (!groups.has(key)) groups.set(key, { key, text: r.prompt_text || `Prompt #${r.prompt_id}`, runs: [] });
    groups.get(key).runs.push(r);
  });
  const time = (r) => new Date(r.created_at || 0).getTime();
  return [...groups.values()]
    .map((g) => ({ ...g, runs: g.runs.sort((a, b) => time(b) - time(a)) }))
    .sort((a, b) => time(b.runs[0]) - time(a.runs[0]));
}

export function AnalysisPage({ results = [], project, activeRunId, setActiveRunId }) {
  const [query, setQuery] = useState('');
  const groups = useMemo(() => groupByPrompt(results), [results]);
  const visible = groups.filter((g) => includesText(g.text, query));

  const activeGroup =
    groups.find((g) => g.runs.some((r) => String(r.id) === String(activeRunId))) || visible[0] || groups[0];
  const activeRun = activeGroup?.runs.find((r) => String(r.id) === String(activeRunId)) || activeGroup?.runs[0];

  if (!groups.length) {
    return (
      <>
        <PageHeader title="Analysis" />
        <EmptyState icon={BrainCircuit} title="Nothing to analyse yet" description="Once a run completes, you can read each answer here with its sources and brand analysis." />
      </>
    );
  }

  return (
    <>
      <PageHeader title="Analysis" description="Read each answer and the evidence behind it, engine by engine." />

      <div className="split">
        <aside className="split-rail card" aria-label="Prompts with runs">
          <div className="rail-head">
            <SearchField value={query} onChange={setQuery} placeholder="Find a prompt" />
            <small className="muted num">
              {groups.length} prompts · {results.length} runs
            </small>
          </div>
          <ul className="rail-list">
            {visible.map((g) => {
              const mentioned = g.runs.filter((r) => r.brand_mentions?.length).length;
              const done = g.runs.filter((r) => r.status === 'done').length;
              return (
                <li key={g.key}>
                  <button
                    type="button"
                    className={cx('rail-item', activeGroup?.key === g.key && 'is-active')}
                    aria-current={activeGroup?.key === g.key ? 'true' : undefined}
                    onClick={() => setActiveRunId(g.runs[0].id)}
                  >
                    <span className="rail-text">{g.text}</span>
                    <small className="muted num">
                      {done ? `Mentioned in ${mentioned}/${done}` : 'No completed runs'} · {shortDate(g.runs[0].created_at)}
                    </small>
                  </button>
                </li>
              );
            })}
            {!visible.length && <li className="muted rail-empty">No prompts match.</li>}
          </ul>
        </aside>

        <section className="card split-detail" aria-label="Selected run">
          {activeRun && (
            <>
              <header className="detail-head">
                <h2>{activeGroup.text}</h2>
                <div className="detail-meta">
                  <label className="run-picker">
                    <span className="sr-only">Run</span>
                    <select className="input input-sm" value={activeRun.id} onChange={(e) => setActiveRunId(Number(e.target.value))}>
                      {activeGroup.runs.slice(0, 50).map((r) => (
                        <option key={r.id} value={r.id}>
                          {shortModel(r.model) || 'Unknown engine'} · {dateTime(r.created_at)}
                        </option>
                      ))}
                    </select>
                  </label>
                  <StatusPill status={activeRun.status} />
                  <span className="muted num">{seconds(activeRun.duration_ms)}</span>
                </div>
              </header>
              <RunEvidence run={activeRun} ownDomains={project?.domain || []} />
            </>
          )}
        </section>
      </div>
    </>
  );
}
