import { ArrowRight, Play } from 'lucide-react';
import { apiGetEnginePerformance, apiGetVisibilityScore } from '../services/api';
import { useProjectQuery } from '../hooks/useProjectQuery';
import { Button, Card, PageHeader } from '../components/common/ui';
import { EngineBreakdown, EngineTrendChart, PromptEngineGrid } from '../components/common/EngineCharts';
import { BarLegend, DomainBars } from '../components/common/DomainBars';
import { OvertakeAlerts, ScoreStat } from '../components/common/VisibilityScore';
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

      <OvertakeAlerts
        alerts={report?.alerts}
        brand={project.brand_name}
        projectId={project.id}
        weekEnd={report?.trend?.at(-1)?.week_end}
        onOpen={() => onNavigate('competitors')} />

      <div className="stats">
        <ScoreStat report={report} onOpen={() => onNavigate('analysis')} />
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
              <span className="fallback-dot" aria-hidden /> {number(data.fallback_answers)}{' '}
              {data.fallback_answers === 1 ? 'answer was' : 'answers were'} written by a fallback model when the engine failed. They
              count under the original engine; hover the dot to see which model wrote them.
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
