import {
  Activity,
  ArrowRight,
  ChevronRight,
  Loader2,
  Play,
  Target,
} from 'lucide-react';
import { SectionHeading } from '../components/common/SectionHeading';
import { Button } from '../components/common/Button';
import { StatusPill } from '../components/common/StatusPill';
import { EmptyState } from '../components/common/EmptyState';
import { VisibilityChart } from '../components/common/VisibilityChart';
import { CitationBars } from '../components/common/CitationBars';
import { pct, number, shortDate } from '../utils/formatters';

export function OverviewPage({
  project,
  summary,
  prompts = [],
  results = [],
  citations = [],
  onRun,
  onNavigate,
  onOpenRun,
  loading,
}) {
  const topCompetitors = summary?.top_competitors || [];
  const activePromptsCount = prompts.filter((p) => p.active).length;

  return (
    <>
      <SectionHeading
        eyebrow="WORKSPACE OVERVIEW"
        title="Visibility overview"
        description={`A clear view of how ${project.brand_name} appears across AI-generated answers.`}
        action={
          <Button icon={Play} onClick={onRun}>
            Run tracking
          </Button>
        }
      />

      <div className="overview-meta">
        <span className="meta-brand">
          <span className="brand-mini">{project.brand_name.slice(0, 1).toUpperCase()}</span>
          <strong>{project.brand_name}</strong>
        </span>
        <span className="meta-separator" />
        <span>
          <Target size={14} />
          {activePromptsCount} active prompts
        </span>
      </div>

      <div className="dashboard-grid dashboard-grid-main">
        <section className="panel visibility-panel">
          <div className="panel-heading">
            <div>
              <h2>Brand visibility</h2>
              <p>Share of completed answers that mention your brand</p>
            </div>
            <span className="panel-period">ALL TIME</span>
          </div>
          <div className="visibility-summary">
            <div className="visibility-rate">
              <strong>{pct(summary?.visibility_percentage)}</strong>
              <span>Brand mention rate</span>
            </div>
            <div className="visibility-run-count">
              <span>Completed runs</span>
              <strong>{number(results.filter((r) => r.status === 'done').length)}</strong>
            </div>
          </div>
          <VisibilityChart results={results} />
        </section>

        <section className="panel source-panel">
          <div className="panel-heading">
            <div>
              <h2>Top cited sources</h2>
              <p>Domains appearing in AI answers</p>
            </div>
            <button
              type="button"
              className="text-action"
              onClick={() => onNavigate('sources')}
            >
              View all <ArrowRight size={14} />
            </button>
          </div>
          <div className="overview-domain-signal">
            <div>
              <span>Domain citation rate</span>
              <strong>{pct(summary?.own_domain_citation_percentage)}</strong>
            </div>
            <div>
              <span>Answers citing your domain</span>
              <strong>{number(summary?.own_domain_cited_count || 0)}</strong>
            </div>
          </div>
          <CitationBars citations={citations} limit={5} ownDomains={project.domain || []} />
          <div className="panel-footnote">
            <span>Retrieved / cited appearances</span>
            <span className="footnote-key">
              <i /> Cited
            </span>
          </div>
        </section>
      </div>

      <div className="dashboard-grid dashboard-grid-bottom">
        <section className="panel table-panel">
          <div className="panel-heading">
            <div>
              <h2>Recent tracking activity</h2>
              <p>Latest completed runs across this project</p>
            </div>
            <button
              type="button"
              className="text-action"
              onClick={() => onNavigate('runs')}
            >
              All runs <ArrowRight size={14} />
            </button>
          </div>
          {results.length ? (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Prompt</th>
                    <th>Model</th>
                    <th>Status</th>
                    <th>Duration</th>
                    <th>Run date</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {results.slice(0, 5).map((r) => (
                    <tr
                      key={r.id}
                      onClick={() => onOpenRun(r)}
                      className="click-row"
                    >
                      <td>
                        <span className="prompt-cell">
                          {r.prompt_text || `Prompt #${r.prompt_id}`}
                        </span>
                      </td>
                      <td>
                        <span className="model-cell">
                          {(r.model || '—').replace(/^(OR|GROQ|DS):\s*/, '')}
                        </span>
                      </td>
                      <td>
                        <StatusPill status={r.status} />
                      </td>
                      <td>
                        {r.duration_ms
                          ? `${(r.duration_ms / 1000).toFixed(1)}s`
                          : '—'}
                      </td>
                      <td>{shortDate(r.created_at)}</td>
                      <td>
                        <ChevronRight size={15} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <EmptyState
              icon={Activity}
              title="No tracking activity yet"
              description="Run your active prompts to start collecting real AI visibility data."
              action={
                <Button size="small" onClick={onRun} icon={Play}>
                  Start first run
                </Button>
              }
            />
          )}
        </section>

        <section className="panel competitor-panel">
          <div className="panel-heading">
            <div>
              <h2>Competitor mentions</h2>
              <p>Brands appearing alongside yours</p>
            </div>
            <button
              type="button"
              className="text-action"
              onClick={() => onNavigate('competitors')}
            >
              Explore <ArrowRight size={14} />
            </button>
          </div>
          {topCompetitors.length ? (
            <div className="competitor-list">
              {topCompetitors.slice(0, 5).map((c, i) => (
                <div className="competitor-row" key={c.brand}>
                  <span className="competitor-rank">{String(i + 1).padStart(2, '0')}</span>
                  <span className="competitor-name">{c.brand}</span>
                  <span className="competitor-count">
                    {c.count} <small>mentions</small>
                  </span>
                </div>
              ))}
            </div>
          ) : (
            <div className="muted-empty">
              Competitor intelligence will appear as completed answers are analysed.
            </div>
          )}
        </section>
      </div>

      {loading && (
        <div className="page-loading">
          <Loader2 size={15} /> Updating project data…
        </div>
      )}
    </>
  );
}

export default OverviewPage;
