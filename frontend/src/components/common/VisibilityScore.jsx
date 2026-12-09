import { useState } from 'react';
import { TrendingDown, TrendingUp, TriangleAlert } from 'lucide-react';
import { Badge } from './ui';
import { number, pct, shortDate } from '../../utils/formatters';

// Matches WEIGHTS in backend/app/services/visibility_score.py.
const PARTS = [
  { key: 'mention_rate', label: 'Mentions', hint: 'Share of answers that name you' },
  { key: 'position', label: 'Position', hint: 'How high you sit in listed answers (scaled by mentions)' },
  { key: 'sentiment', label: 'Sentiment', hint: 'How kindly answers describe you (scaled by mentions)' },
  { key: 'citations', label: 'Citations', hint: 'Share of answers that cite your own site' },
  { key: 'share_of_voice', label: 'Share of voice', hint: 'Your mentions against all competitor mentions' },
];

const W = 320;
const H = 96;
const PAD = { left: 6, right: 6, top: 10, bottom: 10 };

/** Weekly score line: one brand-coloured series, a dot per scored week, hover for the value. */
export function WeeklyScoreChart({ trend = [] }) {
  const [hover, setHover] = useState(null);
  const points = trend
    .map((w, i) => ({ ...w, i }))
    .filter((w) => w.score !== null && w.score !== undefined);
  if (points.length < 2) {
    return <p className="score-chart-empty">The weekly trend appears after two weeks with completed runs.</p>;
  }
  const step = (W - PAD.left - PAD.right) / Math.max(trend.length - 1, 1);
  const x = (i) => PAD.left + i * step;
  const y = (v) => PAD.top + (1 - v / 100) * (H - PAD.top - PAD.bottom);
  const d = points.map((p, k) => `${k ? 'L' : 'M'}${x(p.i).toFixed(1)},${y(p.score).toFixed(1)}`).join(' ');
  const active = hover !== null ? points.find((p) => p.i === hover) : null;

  return (
    <figure className="chart score-chart" onMouseLeave={() => setHover(null)}>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Visibility score by week, ${points.length} weeks with data`}>
        <line className="chart-grid" x1={PAD.left} x2={W - PAD.right} y1={y(50)} y2={y(50)} />
        <path className="chart-line" d={d} />
        {points.map((p) => (
          <g key={p.week_end} onMouseEnter={() => setHover(p.i)} onFocus={() => setHover(p.i)} tabIndex={0}>
            <rect x={x(p.i) - step / 2} y={0} width={step} height={H} fill="transparent" />
            <circle className="chart-dot" cx={x(p.i)} cy={y(p.score)} r={hover === p.i ? 5 : 4} />
            <title>{`Week ending ${shortDate(p.week_end)}: ${p.score} (${p.answers} answers)`}</title>
          </g>
        ))}
      </svg>
      <figcaption className="score-chart-caption">
        {active
          ? `Week ending ${shortDate(active.week_end)}: ${active.score} from ${number(active.answers)} answers`
          : `Last ${trend.length} weeks`}
      </figcaption>
    </figure>
  );
}

function Delta({ delta }) {
  if (delta === null || delta === undefined) return <Badge>No score last week</Badge>;
  if (delta === 0) return <Badge>No change vs last week</Badge>;
  const up = delta > 0;
  const Icon = up ? TrendingUp : TrendingDown;
  return (
    <Badge tone={up ? 'ok' : 'bad'}>
      <Icon size={13} aria-hidden /> {up ? '+' : '−'}
      {Math.abs(delta)} vs last week
    </Badge>
  );
}

export function OvertakeAlerts({ alerts = [], brand }) {
  if (!alerts.length) return null;
  return (
    <div className="score-alerts">
      {alerts.map((a) => (
        <p key={a.competitor} className="alert alert-warn" role="status">
          <TriangleAlert size={16} aria-hidden />
          <span>
            <strong>{a.competitor} overtook {brand} this week.</strong> It appeared in {pct(a.competitor_rate * 100)} of
            answers against your {pct(a.brand_rate * 100)} (last week {pct(a.previous_competitor_rate * 100)} vs{' '}
            {pct(a.previous_brand_rate * 100)}).
          </span>
        </p>
      ))}
    </div>
  );
}

/** The 0-100 GEO visibility score with its parts, weekly trend and overtake alerts. */
export function VisibilityScorePanel({ report, brand }) {
  if (!report || !Array.isArray(report.trend)) {
    return <p className="chart-empty">Your visibility score appears after your first completed run.</p>;
  }
  const { score, delta, points = {}, weights = {}, answers, mentioned } = report;
  const parts = PARTS.filter((p) => p.key in weights);

  return (
    <>
      <OvertakeAlerts alerts={report.alerts} brand={brand} />
      <div className="score-panel">
        <div className="score-hero">
          <span className="stat-label">Visibility score, last 7 days</span>
          <strong className="score-value num" aria-label={score === null ? 'No score yet' : `Score ${score} out of 100`}>
            {score === null ? '—' : score}
            <span className="score-max">/100</span>
          </strong>
          <Delta delta={delta} />
          <span className="stat-detail">
            {answers ? `${number(mentioned)} of ${number(answers)} answers mention you` : 'No completed answers this week'}
          </span>
        </div>

        <dl className="score-parts" aria-label="What the score is made of">
          {parts.map((p) => {
            const got = points[p.key];
            const max = (100 * weights[p.key]) / Object.values(weights).reduce((s, w) => s + w, 0);
            return (
              <div key={p.key} className="score-part" title={p.hint}>
                <dt>{p.label}</dt>
                <dd>
                  <span className="score-bar" aria-hidden>
                    <span style={{ width: `${max ? Math.min(100, ((got || 0) / max) * 100) : 0}%` }} />
                  </span>
                  <span className="num">
                    {got === null || got === undefined ? '—' : got} / {Math.round(max)}
                  </span>
                </dd>
              </div>
            );
          })}
        </dl>

        <WeeklyScoreChart trend={report.trend} />
      </div>
    </>
  );
}
