import { useMemo, useState } from 'react';
import { engineFor, shortModel } from '../../constants/providers';
import { cx, pct } from '../../utils/formatters';

/** CSS colour variable for an engine's series ("--eng-openai"), with a neutral fallback. */
export const engineColor = (model) => `var(--eng-${engineFor(model)?.id || 'other'})`;

const rate = (part, whole) => (whole ? (part / whole) * 100 : 0);

/** Small amber dot: some of this engine's answers were written by a backup model. */
function FallbackDot({ count, models = [] }) {
  if (!count) return null;
  const who = models.length ? models.map(shortModel).join(', ') : 'a backup model';
  const label = `${count} ${count === 1 ? 'answer was' : 'answers were'} written by a fallback (${who}) when this engine failed`;
  return <span className="fallback-dot" title={label} aria-label={label} role="img" />;
}

const W = 1100;
const H = 250;
// INSET keeps the first and last day off the axes so dates and the 0% label don't touch.
const PAD = { left: 40, right: 16, top: 12, bottom: 28 };
const INSET = 28;
// Dots closer than this (in chart units) are treated as overlapping.
const DOT_GAP = 9;
// Legend key for the bold "All engines" line.
const ALL = '__all__';

/**
 * Mention rate per day: one bold line for all engines together and one thin line
 * per engine. Any line, including "All engines", can be switched off from the legend.
 */
export function EngineTrendChart({ trend = [], engines = [] }) {
  const [hidden, setHidden] = useState(() => new Set());
  const days = useMemo(
    () =>
      trend.map((d) => {
        const [y, m, day] = d.date.split('-').map(Number);
        return { ...d, at: new Date(y, m - 1, day) };
      }),
    [trend]
  );

  if (!days.length) {
    return <p className="chart-empty">The trend appears after your first completed run.</p>;
  }

  const innerW = W - PAD.left - PAD.right - 2 * INSET;
  const innerH = H - PAD.top - PAD.bottom;
  const x = (i) => PAD.left + INSET + (days.length === 1 ? innerW / 2 : (i * innerW) / (days.length - 1));
  const y = (v) => PAD.top + ((100 - v) / 100) * innerH;
  const fmt = (d) => d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
  const labelEvery = Math.ceil(days.length / 7);

  const path = (points) => points.map((p, i) => `${i && points[i - 1] ? 'L' : 'M'}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ');
  const series = engines.map((e) => ({
    model: e.model,
    points: days
      .map((d, i) => {
        const cell = d.engines?.[e.model];
        return cell?.answers ? { x: x(i), y: y(rate(cell.mentioned, cell.answers)), cell, day: d } : null;
      })
      .filter(Boolean),
  }));
  const overall = days.map((d, i) => ({ x: x(i), y: y(rate(d.mentioned, d.answers)), day: d }));

  // Engines with the same rate on a day would draw their dots on top of each other (and
  // under the "All engines" ring), so dots that land within a few pixels are spread sideways.
  const nudge = new Map();
  days.forEach((d) => {
    const here = [
      ...series.filter((s) => !hidden.has(s.model)).flatMap((s) => s.points.filter((p) => p.day === d)),
      ...(hidden.has(ALL) ? [] : overall.filter((p) => p.day === d)),
    ].sort((a, b) => a.y - b.y);
    let group = [];
    const spread = () => {
      group.forEach((p, k) => nudge.set(p, (k - (group.length - 1) / 2) * DOT_GAP));
      group = [];
    };
    here.forEach((p) => {
      if (group.length && p.y - group[group.length - 1].y > DOT_GAP) spread();
      group.push(p);
    });
    spread();
  });
  const dx = (p) => p.x + (nudge.get(p) || 0);

  const toggle = (model) =>
    setHidden((old) => {
      const next = new Set(old);
      next.has(model) ? next.delete(model) : next.add(model);
      return next;
    });

  return (
    <div className="engine-trend">
      <ul className="engine-legend" aria-label="Show or hide engines">
        <li>
          <button
            type="button"
            className={cx('engine-legend-item is-all', hidden.has(ALL) && 'is-off')}
            aria-pressed={!hidden.has(ALL)}
            onClick={() => toggle(ALL)}
          >
            <i aria-hidden /> All engines
          </button>
        </li>
        {engines.map((e) => (
          <li key={e.model}>
            <button
              type="button"
              className={cx('engine-legend-item', hidden.has(e.model) && 'is-off')}
              style={{ '--series': engineColor(e.model) }}
              aria-pressed={!hidden.has(e.model)}
              onClick={() => toggle(e.model)}
            >
              <i aria-hidden /> {shortModel(e.model)}
            </button>
          </li>
        ))}
      </ul>
      <figure className="chart">
        <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Mention rate by day for ${engines.length} engines over ${days.length} days.`}>
          {[0, 25, 50, 75, 100].map((v) => (
            <g key={v}>
              <line className="chart-grid" x1={PAD.left} x2={W - PAD.right} y1={y(v)} y2={y(v)} />
              <text className="chart-axis" x={PAD.left - 8} y={y(v) + 4} textAnchor="end">
                {v}%
              </text>
            </g>
          ))}
          {days.map(
            (d, i) =>
              (i % labelEvery === 0 || i === days.length - 1) && (
                <text key={d.date} className="chart-axis" x={x(i)} y={H - 8} textAnchor="middle">
                  {fmt(d.at)}
                </text>
              )
          )}
          {series
            .filter((s) => !hidden.has(s.model) && s.points.length)
            .map((s) => (
              <g key={s.model} style={{ '--series': engineColor(s.model) }}>
                <path className="series-line" d={path(s.points)} />
                {s.points.map((p) => (
                  <circle key={p.day.date} className="series-dot" cx={dx(p)} cy={p.y} r="3">
                    <title>{`${shortModel(s.model)}, ${fmt(p.day.at)}: ${pct(rate(p.cell.mentioned, p.cell.answers))} (${p.cell.mentioned} of ${p.cell.answers})`}</title>
                  </circle>
                ))}
              </g>
            ))}
          {!hidden.has(ALL) && <path className="chart-line chart-line-all" d={path(overall)} />}
          {!hidden.has(ALL) && overall.map((p) => (
            <circle key={p.day.date} className="chart-dot" cx={dx(p)} cy={p.y} r="3.5">
              <title>{`All engines, ${fmt(p.day.at)}: ${pct(rate(p.day.mentioned, p.day.answers))} (${p.day.mentioned} of ${p.day.answers})`}</title>
            </circle>
          ))}
        </svg>
      </figure>
    </div>
  );
}

/** One row per engine: mention rate bar, answers, and how it described the brand. */
export function EngineBreakdown({ engines = [] }) {
  if (!engines.length) return <p className="chart-empty">Run tracking on one or more engines to compare them.</p>;
  const best = Math.max(...engines.map((e) => rate(e.mentioned, e.answers)));
  return (
    <ul className="engine-rows">
      {engines.map((e) => {
        const r = rate(e.mentioned, e.answers);
        const judged = e.positive + e.neutral + e.negative;
        return (
          <li key={e.model} style={{ '--series': engineColor(e.model) }}>
            <span className="engine-rows-name">
              <i aria-hidden />
              {shortModel(e.model)}
              <FallbackDot count={e.fallback} models={e.fallback_models} />
            </span>
            <span className="bar" title={`${e.mentioned} of ${e.answers} answers mention you`}>
              <span className="bar-series" style={{ width: `${r}%` }} />
            </span>
            <strong className={cx('num', r === best && r > 0 && 'is-best')}>{pct(r)}</strong>
            <span className="engine-rows-meta muted">
              {e.mentioned} of {e.answers}
              {judged > 0 && (
                <span className="sentiment-split" aria-label={`${e.positive} positive, ${e.neutral} neutral, ${e.negative} negative`}>
                  <span className="is-pos" style={{ flexGrow: e.positive }} />
                  <span className="is-neu" style={{ flexGrow: e.neutral }} />
                  <span className="is-neg" style={{ flexGrow: e.negative }} />
                </span>
              )}
            </span>
          </li>
        );
      })}
    </ul>
  );
}

/** Prompts down, engines across: how often each engine mentions you for each prompt. */
export function PromptEngineGrid({ prompts = [], engines = [], onOpenPrompt }) {
  if (!prompts.length) return <p className="chart-empty">Each prompt’s results per engine appear after a run.</p>;
  return (
    <div className="table-wrap">
      <table className="table heat">
        <thead>
          <tr>
            <th>Prompt</th>
            {engines.map((e) => (
              <th key={e.model} className="heat-col">
                {shortModel(e.model)}
              </th>
            ))}
            <th className="heat-col">All</th>
          </tr>
        </thead>
        <tbody>
          {prompts.map((p) => (
            <tr key={p.prompt_id}>
              <td className="cell-main">
                {onOpenPrompt ? (
                  <button type="button" className="row-link truncate" onClick={() => onOpenPrompt(p.prompt_id)}>
                    {p.text}
                  </button>
                ) : (
                  <span className="truncate">{p.text}</span>
                )}
              </td>
              {engines.map((e) => {
                const c = p.engines?.[e.model];
                if (!c?.answers) {
                  return (
                    <td key={e.model} className="heat-cell is-empty">
                      –
                    </td>
                  );
                }
                const r = rate(c.mentioned, c.answers);
                return (
                  <td key={e.model} className={cx('heat-cell', r >= 60 && 'is-hot')} style={{ '--heat': r / 100 }} title={`${c.mentioned} of ${c.answers} answers mention you`}>
                    {pct(r)}
                    {c.fallback > 0 && <FallbackDot count={c.fallback} models={e.fallback_models} />}
                  </td>
                );
              })}
              <td className={cx('heat-cell heat-total', rate(p.mentioned, p.answers) >= 60 && 'is-hot')} style={{ '--heat': rate(p.mentioned, p.answers) / 100 }}>
                {pct(rate(p.mentioned, p.answers))}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
