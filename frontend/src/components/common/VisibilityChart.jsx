import { useMemo } from 'react';
import { Activity } from 'lucide-react';

export function VisibilityChart({ results = [] }) {
  const series = useMemo(() => {
    const done = results
      .filter((r) => r.status === 'done' && r.created_at)
      .slice()
      .sort((a, b) => new Date(a.created_at) - new Date(b.created_at));
    if (!done.length) return [];
    const groups = new Map();
    done.forEach((run) => {
      const key = new Date(run.created_at).toLocaleDateString(undefined, {
        month: 'short',
        day: 'numeric',
      });
      const entry = groups.get(key) || { label: key, total: 0, mentioned: 0 };
      entry.total += 1;
      if ((run.brand_mentions || []).length) entry.mentioned += 1;
      groups.set(key, entry);
    });
    return [...groups.values()]
      .slice(-10)
      .map((d) => ({ ...d, value: d.total ? (d.mentioned / d.total) * 100 : 0 }));
  }, [results]);

  if (!series.length)
    return (
      <div className="chart-empty">
        <Activity size={22} />
        <span>Visibility history will appear after your first tracking run.</span>
      </div>
    );

  const width = 640;
  const height = 208;
  const left = 28;
  const right = 14;
  const top = 16;
  const bottom = 34;

  const points = series.map((d, i) => ({
    ...d,
    x:
      left +
      (series.length === 1
        ? (width - left - right) / 2
        : (i * (width - left - right)) / (series.length - 1)),
    y: top + ((100 - d.value) / 100) * (height - top - bottom),
  }));

  const path = points.map((p, i) => `${i ? 'L' : 'M'} ${p.x} ${p.y}`).join(' ');
  const area = `${path} L ${points.at(-1).x} ${height - bottom} L ${points[0].x} ${
    height - bottom
  } Z`;

  return (
    <div className="chart-wrap">
      <div className="chart-legend">
        <span>
          <i className="legend-dot" /> Brand mention rate
        </span>
        <span className="chart-period">Observed across completed runs</span>
      </div>
      <svg
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        aria-label="Brand mention rate across completed runs"
      >
        <defs>
          <linearGradient id="visibility-fill" x1="0" x2="0" y1="0" y2="1">
            <stop offset="0%" stopColor="#2c756b" stopOpacity=".18" />
            <stop offset="100%" stopColor="#2c756b" stopOpacity="0" />
          </linearGradient>
        </defs>
        {[0, 25, 50, 75, 100].map((v) => {
          const y = top + ((100 - v) / 100) * (height - top - bottom);
          return (
            <g key={v}>
              <line x1={left} x2={width - right} y1={y} y2={y} className="chart-grid" />
              <text x="0" y={y + 4} className="chart-axis">
                {v}%
              </text>
            </g>
          );
        })}
        <path d={area} fill="url(#visibility-fill)" />
        <path d={path} className="chart-line" />
        {points.map((p, i) => (
          <g key={`${p.label}-${i}`}>
            <circle cx={p.x} cy={p.y} r="4" className="chart-point" />
            <text x={p.x} y={height - 10} textAnchor="middle" className="chart-axis">
              {p.label}
            </text>
          </g>
        ))}
      </svg>
    </div>
  );
}

export default VisibilityChart;
