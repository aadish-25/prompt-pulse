import { useMemo } from 'react';
import { pct } from '../../utils/formatters';

const W = 640;
const H = 200;
const PAD = { left: 36, right: 12, top: 12, bottom: 28 };

/** Daily brand-mention rate across completed runs (last 14 days with data). */
export function VisibilityChart({ results = [] }) {
  const series = useMemo(() => {
    const days = new Map();
    results
      .filter((r) => r.status === 'done' && r.created_at)
      .forEach((r) => {
        const d = new Date(r.created_at);
        const key = `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`;
        const entry = days.get(key) || { date: new Date(d.getFullYear(), d.getMonth(), d.getDate()), total: 0, hits: 0 };
        entry.total += 1;
        if (r.brand_mentions?.length) entry.hits += 1;
        days.set(key, entry);
      });
    return [...days.values()]
      .sort((a, b) => a.date - b.date)
      .slice(-14)
      .map((d) => ({ ...d, value: (d.hits / d.total) * 100 }));
  }, [results]);

  if (!series.length) {
    return <p className="chart-empty">The trend appears after your first completed run.</p>;
  }

  const innerW = W - PAD.left - PAD.right;
  const innerH = H - PAD.top - PAD.bottom;
  const x = (i) => PAD.left + (series.length === 1 ? innerW / 2 : (i * innerW) / (series.length - 1));
  const y = (v) => PAD.top + ((100 - v) / 100) * innerH;
  const points = series.map((d, i) => ({ ...d, x: x(i), y: y(d.value) }));
  const line = points.map((p, i) => `${i ? 'L' : 'M'}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ');
  const area = `${line} L${points.at(-1).x},${PAD.top + innerH} L${points[0].x},${PAD.top + innerH} Z`;
  const labelEvery = Math.ceil(series.length / 7);
  const fmt = (d) => d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' });

  return (
    <figure className="chart">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Brand mention rate by day, ${series.length} days. Latest: ${pct(series.at(-1).value)}.`}>
        {[0, 50, 100].map((v) => (
          <g key={v}>
            <line className="chart-grid" x1={PAD.left} x2={W - PAD.right} y1={y(v)} y2={y(v)} />
            <text className="chart-axis" x={PAD.left - 8} y={y(v) + 4} textAnchor="end">
              {v}%
            </text>
          </g>
        ))}
        <path className="chart-area" d={area} />
        <path className="chart-line" d={line} />
        {points.map((p, i) => (
          <g key={p.date.toISOString()}>
            <circle className="chart-dot" cx={p.x} cy={p.y} r="3.5">
              <title>{`${fmt(p.date)}: ${pct(p.value)} (${p.hits} of ${p.total} answers)`}</title>
            </circle>
            {(i % labelEvery === 0 || i === points.length - 1) && (
              <text className="chart-axis" x={p.x} y={H - 8} textAnchor="middle">
                {fmt(p.date)}
              </text>
            )}
          </g>
        ))}
      </svg>
    </figure>
  );
}
