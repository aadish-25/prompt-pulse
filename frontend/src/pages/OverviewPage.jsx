import { ArrowRight, Play } from 'lucide-react';
import { apiGetEnginePerformance, apiGetVisibilityScore } from '../services/api';
import { useProjectQuery } from '../hooks/useProjectQuery';
import { Button, Card, PageHeader } from '../components/common/ui';
import { EngineBreakdown, EngineTrendChart, PromptEngineGrid } from '../components/common/EngineCharts';
import { BarLegend, DomainBars } from '../components/common/DomainBars';
import { VisibilityScorePanel } from '../components/common/VisibilityScore';
import { shortModel } from '../constants/providers';
import { number, pct } from '../utils/formatters';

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

const rate = (part, whole) => (whole ? (part / whole) * 100 : 0);

export function OverviewPage({ project, summary, prompts = [], dataVersion, citations = [], onRun, onNavigate, cycleActive }) {
  const perf = useProjectQuery(() => apiGetEnginePerformance(project.id), [project.id, dataVersion]);
  const scoreQuery = useProjectQuery(() => apiGetVisibilityScore(project.id), [project.id, dataVersion]);
  const report = scoreQuery.data;
  const rivals = (report?.competitors || []).filter((c) => c.mention_rate).slice(0, 5);
  const data = perf.data || { engines: [], trend: [], prompts: [], answers: 0, mentioned: 0 };
  const engines = data.engines || [];
  const ranked = engines.filter((e) => e.answers).sort((a, b) => rate(b.mentioned, b.answers) - rate(a.mentioned, a.answers));
  const best = ranked[0];
  const worst = ranked.length > 1 ? ranked.at(-1) : null;
  const activePrompts = prompts.filter((p) => p.active).length;

  return (
    <>
      <PageHeader
        title="Overview"
        description={`How AI engines answer questions about ${project.brand_name}, engine by engine.`}
        actions={
          <Button icon={Play} onClick={onRun} disabled={cycleActive}>
            {cycleActive ? 'Tracking…' : 'Run tracking'}
          </Button>
        }
      />

      <Card
        title="Visibility score"
        description="One 0-100 number for how visible you are in AI answers: mentions, position in lists, sentiment, citations of your site and share of voice against competitors."
      >
        <VisibilityScorePanel report={report} brand={project.brand_name} />
        {rivals.length > 0 && (
          <p className="legend-line muted">
            Competitors this week:{' '}
            {rivals
              .map((c) => `${c.brand} ${pct(c.mention_rate * 100)}${c.previous_mention_rate !== null ? ` (was ${pct(c.previous_mention_rate * 100)})` : ''}`)
              .join(' · ')}
            {report?.brand_mention_rate !== null && report?.brand_mention_rate !== undefined && ` · you ${pct(report.brand_mention_rate * 100)}`}
          </p>
        )}
      </Card>

      <div className="stats">
        <Stat
          label="Mention rate, all engines"
          value={pct(rate(data.mentioned, data.answers))}
          detail={data.answers ? `${number(data.mentioned)} of ${number(data.answers)} answers, last ${data.days || 30} days` : 'No completed answers yet'}
        />
        <Stat
          label="Strongest engine"
          value={best ? shortModel(best.model) : '—'}
          detail={best ? `${pct(rate(best.mentioned, best.answers))} mention rate` : 'Run on two or more engines'}
        />
        <Stat
          label="Weakest engine"
          value={worst ? shortModel(worst.model) : '—'}
          detail={worst ? `${pct(rate(worst.mentioned, worst.answers))} mention rate` : 'Run on two or more engines'}
        />
        <Stat
          label="Your domain cited"
          value={pct(summary?.own_domain_citation_percentage)}
          detail={`${number(activePrompts)} active prompts · ${number(engines.length)} engines`}
        />
      </div>

      <Card
        title="Mention rate over time"
        description="Share of answers that mention you, per day. The bold line is all engines together; click an engine to hide it."
      >
        <EngineTrendChart trend={data.trend} engines={engines} />
      </Card>

      <div className="grid grid-main">
        <Card title="By engine" description="How often each engine mentions you, and how it describes you.">
          <EngineBreakdown engines={engines} />
          {data.fallback_answers > 0 && (
            <p className="legend-line muted">
              {number(data.fallback_answers)} {data.fallback_answers === 1 ? 'answer was' : 'answers were'} written by a free
              fallback model while an engine was rate-limited, so {data.fallback_answers === 1 ? 'it is' : 'they are'} not counted here.
            </p>
          )}
          {engines.length > 0 && (
            <p className="legend-line muted">
              <span className="sentiment-key is-pos" /> positive <span className="sentiment-key is-neu" /> neutral <span className="sentiment-key is-neg" /> negative
            </p>
          )}
        </Card>

        <Card
          title="Top sources"
          description="Sites the answers read, ranked by how often search found them."
          className="card-fill"
          actions={<LinkAction onClick={() => onNavigate('sources')}>All sources</LinkAction>}
        >
          <DomainBars citations={citations} ownDomains={project.domain || []} />
          <BarLegend />
        </Card>
      </div>

      <Card
        title="Prompts by engine"
        description="Mention rate for each prompt on each engine. Darker means mentioned more often."
        flush
        actions={<LinkAction onClick={() => onNavigate('analysis')}>Read the answers</LinkAction>}
      >
        <PromptEngineGrid prompts={data.prompts} engines={engines} onOpenPrompt={() => onNavigate('analysis')} />
      </Card>
    </>
  );
}
