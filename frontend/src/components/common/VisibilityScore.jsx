import { useState } from 'react';
import { ArrowRight, Info, TrendingDown, TrendingUp, TriangleAlert } from 'lucide-react';
import { Badge, Card } from './ui';
import { number, pct, shortDate } from '../../utils/formatters';

// The score lives in three places so no page carries all of it:
//   Overview     -> ScoreStat (number, weekly change) + OvertakeAlerts
//   Analysis     -> ScoreBreakdown (the five parts and the weekly line)
//   Competitors  -> WeeklyRivals (each rival's mention rate this week vs last)

// Matches WEIGHTS in backend/app/services/visibility_score.py.
const PARTS = [
  { key: 'mention_rate', label: 'Mentions', hint: 'Share of answers that name you' },
  { key: 'position', label: 'Position', hint: 'How high you sit in listed answers (scaled by mentions)' },
  { key: 'sentiment', label: 'Sentiment', hint: 'How kindly answers describe you (scaled by mentions)' },
  { key: 'citations', label: 'Citations', hint: 'Share of answers that cite your own site' },
  { key: 'share_of_voice', label: 'Share of voice', hint: 'Your mentions against all competitor mentions' },
];

const SCORE_HINT = 'A 0-100 score for the last 7 days: mentions, position in lists, sentiment, citations of your site and share of voice.';

const hasReport = (report) => Boolean(report && Array.isArray(report.trend));
const ratePct = (r) => pct((r || 0) * 100);

const W = 320;
const H = 96;
const PAD = { left: 6, right: 6, top: 10, bottom: 10 };

/** Weekly score line: one brand-coloured series, a dot per scored week. Nothing until two weeks have a score. */
export function WeeklyScoreChart({ trend = [] }) {
  const [hover, setHover] = useState(null);
  const points = trend
    .map((w, i) => ({ ...w, i }))
    .filter((w) => w.score !== null && w.score !== undefined);
  if (points.length < 2) return null;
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

/** Week-over-week change; nothing at all when there is no score last week to compare with. */
function Delta({ delta }) {
  if (delta === null || delta === undefined) return null;
  if (delta === 0) return <Badge>No change</Badge>;
  const up = delta > 0;
  const Icon = up ? TrendingUp : TrendingDown;
  return (
    <Badge tone={up ? 'ok' : 'bad'}>
      <Icon size={13} aria-hidden /> {up ? '+' : '−'}
      {Math.abs(delta)} vs last week
    </Badge>
  );
}

/** One line per competitor that passed you this week; the detail lives on the Competitors page. */
export function OvertakeAlerts({ alerts = [], brand, onOpen }) {
  if (!alerts.length) return null;
  return (
    <div className="score-alerts">
      {alerts.map((a) => (
        <p key={a.competitor} className="alert alert-warn" role="status">
          <TriangleAlert size={16} aria-hidden />
          <span>
            <strong>{a.competitor} overtook {brand} this week</strong>: {ratePct(a.competitor_rate)} of answers against your{' '}
            {ratePct(a.brand_rate)}.
          </span>
          {onOpen && (
            <button type="button" className="link" onClick={onOpen}>
              Competitors <ArrowRight size={13} aria-hidden />
            </button>
          )}
        </p>
      ))}
    </div>
  );
}

/** The Overview's score tile: the number, its weekly change and one line of context. Sits in a `.stats` strip. */
export function ScoreStat({ report, onOpen }) {
  const ready = hasReport(report);
  const score = ready ? report.score : null;
  return (
    <div className="stat stat-score">
      <span className="stat-label stat-label-row">
        <span>
          Visibility score
          <span className="hint-icon" title={SCORE_HINT} aria-label={SCORE_HINT} role="img">
            <Info size={13} aria-hidden />
          </span>
        </span>
        {ready && onOpen && (
          <button type="button" className="link" onClick={onOpen}>
            Breakdown <ArrowRight size={13} aria-hidden />
          </button>
        )}
      </span>
      <span className="stat-value-row">
        <strong className="stat-value num" aria-label={score === null ? 'No score yet' : `Score ${score} out of 100`}>
          {score === null ? '—' : score}
          {score !== null && <span className="score-max">/100</span>}
        </strong>
        {ready && <Delta delta={report.delta} />}
      </span>
      <span className="stat-detail">
        {!ready
          ? 'After your first completed run'
          : report.answers
            ? `Mentioned in ${number(report.mentioned)} of ${number(report.answers)} answers this week`
            : 'No completed answers this week'}
      </span>
    </div>
  );
}

/** What this week's score is made of, with the weekly line beside it once there are two weeks. */
export function ScoreBreakdown({ report }) {
  if (!hasReport(report) || report.score === null || report.score === undefined) return null;
  const { score, delta, points = {}, weights = {} } = report;
  const parts = PARTS.filter((p) => p.key in weights);
  const total = Object.values(weights).reduce((s, w) => s + w, 0);
  const scoredWeeks = report.trend.filter((w) => w.score !== null && w.score !== undefined).length;

  return (
    <Card
      title="Visibility score"
      description="How this week's score adds up. Hover a part for what it measures."
      className="score-card"
      actions={
        <span className="score-head">
          <strong className="num" aria-label={`Score ${score} out of 100`}>
            {score}
            <span className="score-max">/100</span>
          </strong>
          <Delta delta={delta} />
        </span>
      }
    >
      <div className={scoredWeeks >= 2 ? 'score-panel' : 'score-panel score-panel-solo'}>
        <dl className="score-parts" aria-label="What the score is made of">
          {parts.map((p) => {
            const got = points[p.key];
            const max = total ? (100 * weights[p.key]) / total : 0;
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
    </Card>
  );
}

/** You and each rival: share of this week's answers that name them, against last week. */
export function WeeklyRivals({ report, brand }) {
  if (!hasReport(report)) return null;
  const rivals = (report.competitors || []).filter((c) => c.mention_rate || c.previous_mention_rate).slice(0, 6);
  if (!rivals.length) return null;
  const overtook = new Set((report.alerts || []).map((a) => a.competitor));
  const rows = [
    { brand, mention_rate: report.brand_mention_rate, previous_mention_rate: report.previous_brand_mention_rate, you: true },
    ...rivals,
  ].sort((a, b) => (b.mention_rate || 0) - (a.mention_rate || 0) || Number(!!b.you) - Number(!!a.you));

  return (
    <Card title="This week" description="Share of the last 7 days' answers that name each brand, against the week before.">
      <ul className="week-list">
        {rows.map((r) => {
          const was = r.previous_mention_rate;
          const change = was === null || was === undefined ? null : Math.round(((r.mention_rate || 0) - was) * 100);
          return (
            <li key={r.brand} className={r.you ? 'is-own' : undefined}>
              <span className="voice-name truncate">
                {r.brand} {r.you && <Badge tone="brand">You</Badge>}
                {overtook.has(r.brand) && <Badge tone="warn">Passed you</Badge>}
              </span>
              <span className="num">{ratePct(r.mention_rate)}</span>
              <span className={`num week-change${change > 0 ? ' is-up' : change < 0 ? ' is-down' : ''}`}>
                {change === null ? 'new' : change === 0 ? '±0' : `${change > 0 ? '+' : '−'}${Math.abs(change)} pts`}
              </span>
            </li>
          );
        })}
      </ul>
    </Card>
  );
}
