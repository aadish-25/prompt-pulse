import { useState, useMemo, useEffect } from 'react';
import {
  BrainCircuit,
  ChevronRight,
  Filter,
  Search,
} from 'lucide-react';
import { SectionHeading } from '../components/common/SectionHeading';
import { StatusPill } from '../components/common/StatusPill';
import { Pagination } from '../components/common/Pagination';
import { MarkdownAnswer } from '../components/common/MarkdownAnswer';
import {
  dateTime,
  domainName,
  matchesOwnDomain,
  sentimentTone,
  shortDate,
  cx,
} from '../utils/formatters';

export function AnalysisPage({
  results = [],
  prompts = [],
  project,
  activeRunId,
  setActiveRunId,
}) {
  const [query, setQuery] = useState('');
  const [tab, setTab] = useState('answer');
  const [competitorPage, setCompetitorPage] = useState(1);
  const [runScope, setRunScope] = useState('all');

  const promptGroups = useMemo(() => {
    const filtered = results.filter(
      (r) =>
        runScope === 'all' ||
        String(r.cycle_id || r.batch_id || 'single') === runScope
    );
    const groups = new Map();
    filtered.forEach((r) => {
      const key = String(r.prompt_id || r.prompt_text || r.id);
      if (!groups.has(key)) {
        groups.set(key, {
          key,
          prompt_id: r.prompt_id,
          prompt_text: r.prompt_text || `Prompt #${r.prompt_id}`,
          runs: [],
        });
      }
      groups.get(key).runs.push(r);
    });
    return [...groups.values()]
      .map((g) => ({
        ...g,
        runs: g.runs.sort(
          (a, b) => new Date(b.created_at || 0) - new Date(a.created_at || 0)
        ),
      }))
      .filter((g) => g.prompt_text.toLowerCase().includes(query.toLowerCase()))
      .sort(
        (a, b) =>
          new Date(b.runs[0]?.created_at || 0) - new Date(a.runs[0]?.created_at || 0)
      );
  }, [results, runScope, query]);

  const [selectedPromptKey, setSelectedPromptKey] = useState('');
  const selectedPrompt =
    promptGroups.find((g) => g.key === selectedPromptKey) ||
    promptGroups.find((g) => g.runs.some((r) => String(r.id) === String(activeRunId))) ||
    promptGroups[0];

  const activeRun =
    selectedPrompt?.runs.find((r) => String(r.id) === String(activeRunId)) ||
    selectedPrompt?.runs[0];

  const visibleResponseOptions = selectedPrompt?.runs.slice(0, 30) || [];
  const ownDomains = project?.domain || [];

  useEffect(() => {
    if (selectedPrompt && !promptGroups.some((g) => g.key === selectedPromptKey)) {
      setSelectedPromptKey(selectedPrompt.key);
    }
  }, [selectedPrompt, promptGroups, selectedPromptKey]);

  useEffect(() => {
    if (activeRun && String(activeRun.id) !== String(activeRunId)) {
      setActiveRunId(activeRun.id);
    }
  }, [activeRun, activeRunId, setActiveRunId]);

  return (
    <>
      <SectionHeading
        eyebrow="RUN INTELLIGENCE"
        title="Analysis"
        description={`Inspect every prompt from ${
          project?.brand_name || 'this project'
        }, compare the engines that answered it, and follow the evidence behind each response.`}
      />

      <div className="analysis-workbench">
        <aside className="analysis-prompt-rail">
          <div className="analysis-rail-head">
            <div>
              <strong>Prompt results</strong>
              <small>
                {promptGroups.length} prompts · {results.length} executions
              </small>
            </div>
            <span>{results.length}</span>
          </div>

          <div className="analysis-filter-stack">
            <label className="analysis-search">
              <Search size={15} />
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Find a prompt…"
              />
            </label>
            <label className="analysis-search">
              <Filter size={14} />
              <select
                value={runScope}
                onChange={(e) => setRunScope(e.target.value)}
              >
                <option value="all">All batches</option>
                {[
                  ...new Set(
                    results.map((r) => String(r.cycle_id || r.batch_id || 'single'))
                  ),
                ].map((id) => (
                  <option value={id} key={id}>
                    {id === 'single' ? 'Single runs' : `Batch ${id}`}
                  </option>
                ))}
              </select>
            </label>
          </div>

          <div className="analysis-prompt-list">
            {promptGroups.map((g, i) => (
              <button
                key={g.key}
                type="button"
                className={`analysis-prompt-item ${
                  selectedPrompt?.key === g.key ? 'active' : ''
                }`}
                onClick={() => {
                  setSelectedPromptKey(g.key);
                  setActiveRunId(g.runs[0]?.id);
                  setTab('answer');
                  setCompetitorPage(1);
                }}
              >
                <span className="analysis-prompt-number">
                  {String(i + 1).padStart(2, '0')}
                </span>
                <span>
                  <strong>{g.prompt_text}</strong>
                  <small>
                    {g.runs.length} execution{g.runs.length === 1 ? '' : 's'} ·{' '}
                    {shortDate(g.runs[0]?.created_at)}
                  </small>
                </span>
                <ChevronRight size={15} />
              </button>
            ))}
          </div>
        </aside>

        <section className="analysis-detail-pane">
          {selectedPrompt && activeRun ? (
            <>
              <div className="analysis-detail-heading">
                <div>
                  <span className="analysis-label">PROMPT</span>
                  <h2>{selectedPrompt.prompt_text}</h2>
                  <div className="analysis-meta-line">
                    <span>
                      <StatusPill status={activeRun.status} />
                    </span>
                    <span>{dateTime(activeRun.created_at)}</span>
                    <span>Round {activeRun.round || 1}</span>
                    <span>
                      {activeRun.batch_id
                        ? `Batch ${activeRun.batch_id}`
                        : 'Single run'}
                    </span>
                  </div>
                </div>
                <div className="analysis-response-select">
                  <span>AI ENGINE</span>
                  <select
                    className="analysis-run-select"
                    value={activeRun.id}
                    onChange={(e) => setActiveRunId(Number(e.target.value))}
                  >
                    {visibleResponseOptions.map((r) => (
                      <option key={r.id} value={r.id}>
                        {(r.model || 'Unknown model').replace(
                          /^(OR|GROQ|DS):\s*/,
                          ''
                        )}{' '}
                        · {shortDate(r.created_at)} · Round {r.round || 1} ·{' '}
                        {r.batch_id ? `Batch ${r.batch_id}` : 'Single run'}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="analysis-tabs">
                {[
                  ['answer', 'Final answer'],
                  ['brand', 'Sentiment'],
                  ['competitors', 'Competitors'],
                  [
                    'sources',
                    `Sources (${activeRun.web_search_results?.length || 0})`,
                  ],
                  [
                    'searches',
                    `Search queries (${activeRun.search_queries?.length || 0})`,
                  ],
                ].map(([id, label]) => (
                  <button
                    key={id}
                    type="button"
                    className={tab === id ? 'active' : ''}
                    onClick={() => setTab(id)}
                  >
                    {label}
                  </button>
                ))}
              </div>

              <div className="analysis-content" key={`${activeRun.id}-${tab}`}>
                {tab === 'answer' && (
                  <div className="analysis-answer">
                    <div className="analysis-answer-meta">
                      <span>
                        {activeRun.duration_ms
                          ? `${(activeRun.duration_ms / 1000).toFixed(1)}s response time`
                          : 'Latency unavailable'}
                      </span>
                    </div>
                    {activeRun.raw_answer ? (
                      <MarkdownAnswer text={activeRun.raw_answer} />
                    ) : (
                      <div className="muted-empty">
                        No final answer was stored for this execution.
                      </div>
                    )}
                  </div>
                )}

                {tab === 'brand' && (
                  <div className="analysis-brand-grid">
                    <article className="analysis-brand-card analysis-sentiment-card">
                      <span>Target sentiment</span>
                      <strong
                        className={`sentiment-chip ${sentimentTone(
                          activeRun.analysis?.target_sentiment || ''
                        )}`}
                      >
                        {activeRun.analysis?.target_sentiment || 'Not classified'}
                      </strong>
                    </article>
                    <article className="analysis-brand-card analysis-remark-card">
                      <span>Brand remark</span>
                      <p>
                        {activeRun.analysis?.target_remark ||
                          'No brand remark was recorded.'}
                      </p>
                    </article>
                    <section className="analysis-mentions-section">
                      <h3>Matched brand mentions</h3>
                      {(activeRun.brand_mentions || []).length ? (
                        (activeRun.brand_mentions || []).map((m, i) => (
                          <article className="analysis-mention-card" key={i}>
                            <strong>{m.matched_as}</strong>
                            <p>{m.sentence}</p>
                          </article>
                        ))
                      ) : (
                        <div className="muted-empty">
                          No matched brand mentions were recorded.
                        </div>
                      )}
                    </section>
                  </div>
                )}

                {tab === 'competitors' && (
                  <div className="analysis-compact-list">
                    {(activeRun.analysis?.other_brands || []).length ? (
                      <>
                        <div className="analysis-list-head">
                          {activeRun.analysis.other_brands.length} brands detected in this answer
                        </div>
                        {activeRun.analysis.other_brands
                          .slice((competitorPage - 1) * 10, competitorPage * 10)
                          .map((brand, i) => (
                            <div className="analysis-compact-row" key={brand}>
                              <span>
                                {String((competitorPage - 1) * 10 + i + 1).padStart(2, '0')}
                              </span>
                              <strong>{brand}</strong>
                              <small>Detected in this response</small>
                            </div>
                          ))}
                        <Pagination
                          page={competitorPage}
                          pages={Math.max(
                            1,
                            Math.ceil(activeRun.analysis.other_brands.length / 10)
                          )}
                          onChange={setCompetitorPage}
                        />
                      </>
                    ) : (
                      <div className="muted-empty">
                        No competing brands were detected in this answer.
                      </div>
                    )}
                  </div>
                )}

                {tab === 'sources' &&
                  (activeRun.web_search_results?.length ? (
                    <div className="analysis-compact-list">
                      {activeRun.web_search_results.map((src, i) => {
                        const isOwn = matchesOwnDomain(src.domain || src.url, ownDomains);
                        return (
                          <a
                            className={cx('analysis-source-compact', isOwn && 'own-source-row')}
                            key={`${src.url}-${i}`}
                            href={src.url}
                            target="_blank"
                            rel="noreferrer"
                          >
                            <span className="analysis-source-number">
                              <img
                                src={`https://www.google.com/s2/favicons?domain=${encodeURIComponent(
                                  domainName(src.domain)
                                )}&sz=32`}
                                alt=""
                                onError={(e) => {
                                  e.currentTarget.style.display = 'none';
                                }}
                              />
                              <b>{String(i + 1).padStart(2, '0')}</b>
                            </span>
                            <span>
                              <strong>
                                {src.title || src.domain}
                                {isOwn && <em>Your brand</em>}
                              </strong>
                              <small>{domainName(src.domain)}</small>
                            </span>
                            <b className={src.cited ? 'cited' : 'retrieved'}>
                              {src.cited ? 'Cited' : 'Retrieved'}
                            </b>
                          </a>
                        );
                      })}
                    </div>
                  ) : (
                    <div className="muted-empty">
                      No source records were stored for this execution.
                    </div>
                  ))}

                {tab === 'searches' &&
                  (activeRun.search_queries?.length ? (
                    <ol className="analysis-query-list">
                      {activeRun.search_queries.map((q, i) => (
                        <li key={i}>
                          <span>{String(i + 1).padStart(2, '0')}</span>
                          {q.query}
                        </li>
                      ))}
                    </ol>
                  ) : (
                    <div className="muted-empty">
                      No search queries were stored for this execution.
                    </div>
                  ))}
              </div>
            </>
          ) : (
            <div className="analysis-empty">
              <BrainCircuit size={28} />
              <h3>No run analysis yet</h3>
              <p>
                Once a tracking cycle has completed, select a prompt here to inspect its answer, sentiment, competitors, sources and search queries in one place.
              </p>
            </div>
          )}
        </section>
      </div>
    </>
  );
}

export default AnalysisPage;
