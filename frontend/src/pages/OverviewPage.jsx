import { Activity, ArrowRight, Play } from 'lucide-react';
import { apiGetVisibilityTrend, apiListRuns } from '../services/api';
import { useProjectQuery } from '../hooks/useProjectQuery';
import { Button, Card, EmptyState, PageHeader, StatusPill } from '../components/common/ui';
import { VisibilityChart } from '../components/common/VisibilityChart';
import { BarLegend, DomainBars } from '../components/common/DomainBars';
import { shortModel } from '../constants/providers';
import { number, pct, seconds, shortDate } from '../utils/formatters';

function Stat({ label, value, detail }) {
  return (
    <div className="stat">
      <span className="stat-label">{label}</span>
      <strong className="stat-value num">{value}</strong>
      {detail && <span className="stat-detail">{detail}</span>}
    </div>
  );
}

function LinkAction({ children, onClick }) {
  return (
    <button type="button" className="link" onClick={onClick}>
      {children} <ArrowRight size={13} aria-hidden />
    </button>
  );
}

export function OverviewPage({ project, summary, prompts = [], runStats, dataVersion, citations = [], onRun, onNavigate, onOpenRun, cycleActive }) {
  const trend = useProjectQuery(() => apiGetVisibilityTrend(project.id), [project.id, dataVersion]);
  const recent = useProjectQuery(() => apiListRuns(project.id, { limit: 6 }), [project.id, dataVersion]);
  const recentRuns = recent.data?.items || [];
  const total = runStats?.total || 0;
  const doneCount = runStats?.by_status?.done || 0;
  const competitors = summary?.top_competitors || [];
  const maxMentions = Math.max(1, ...competitors.slice(0, 6).map((c) => c.count));
  const activePrompts = prompts.filter((p) => p.active).length;

  return (
    <>
      <PageHeader
        title="Overview"
        description={`How AI answers talk about ${project.brand_name}.`}
        actions={
          <Button icon={Play} onClick={onRun} disabled={cycleActive}>
            {cycleActive ? 'Tracking…' : 'Run tracking'}
          </Button>
        }
      />

      <div className="stats">
        <Stat
          label="Mention rate"
          value={pct(summary?.visibility_percentage)}
          detail={summary?.total_runs ? `${summary.mentioned_count} of ${summary.total_runs} answers` : 'No completed runs yet'}
        />
        <Stat
          label="Your domain cited"
          value={pct(summary?.own_domain_citation_percentage)}
          detail={summary?.total_runs ? `${summary.own_domain_cited_count} answers cite it` : '—'}
        />
        <Stat label="Completed runs" value={number(doneCount)} detail={`${number(total - doneCount)} other`} />
        <Stat label="Active prompts" value={number(activePrompts)} detail={`${prompts.length} in library`} />
      </div>

      <div className="grid grid-main">
        <Card title="Mention rate by day" description="Share of completed answers that mention your brand.">
          <VisibilityChart trend={trend.data || []} />
        </Card>

        <Card title="Top sources" actions={<LinkAction onClick={() => onNavigate('sources')}>All sources</LinkAction>}>
          <DomainBars citations={citations} ownDomains={project.domain || []} />
          {citations.length > 0 && <BarLegend />}
        </Card>
      </div>

      <div className="grid grid-main">
        <Card title="Recent runs" flush actions={<LinkAction onClick={() => onNavigate('runs')}>All runs</LinkAction>}>
          {recentRuns.length ? (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>Prompt</th>
                    <th>Engine</th>
                    <th>Status</th>
                    <th className="num">Time</th>
                    <th className="num">Date</th>
                  </tr>
                </thead>
                <tbody>
                  {recentRuns.map((r) => (
                    <tr key={r.id} className="is-clickable" onClick={() => onOpenRun(r)}>
                      <td className="cell-main">
                        <button type="button" className="row-link truncate" onClick={(e) => { e.stopPropagation(); onOpenRun(r); }}>
                          {r.prompt_text || `Prompt #${r.prompt_id}`}
                        </button>
                      </td>
                      <td className="muted nowrap">{shortModel(r.model) || '—'}</td>
                      <td>
                        <StatusPill status={r.status} />
                      </td>
                      <td className="num">{seconds(r.duration_ms)}</td>
                      <td className="num nowrap">{shortDate(r.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <EmptyState
              icon={Activity}
              title="No runs yet"
              description="Run your active prompts to see what AI engines say."
              action={
                <Button size="sm" icon={Play} onClick={onRun} disabled={cycleActive}>
                  Run tracking
                </Button>
              }
            />
          )}
        </Card>

        <Card title="Competitors mentioned" actions={<LinkAction onClick={() => onNavigate('competitors')}>All</LinkAction>}>
          {competitors.length ? (
            <ol className="rank-list">
              {competitors.slice(0, 6).map((c) => (
                <li key={c.brand}>
                  <span className="truncate">{c.brand}</span>
                  <span className="bar bar-thin">
                    <span className="bar-retrieved" style={{ width: `${(c.count / maxMentions) * 100}%` }} />
                  </span>
                  <span className="num">{c.count}</span>
                </li>
              ))}
            </ol>
          ) : (
            <p className="muted">Brands named alongside yours will show up here.</p>
          )}
        </Card>
      </div>
    </>
  );
}
