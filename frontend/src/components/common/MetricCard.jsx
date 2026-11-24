export function MetricCard({
  label,
  value,
  detail,
  icon: Icon,
  accent = 'blue',
  footnote,
}) {
  return (
    <article className="metric-card">
      <div className="metric-top">
        <span>{label}</span>
        <span className={`metric-icon metric-${accent}`}>
          <Icon size={17} />
        </span>
      </div>
      <div className="metric-value">{value}</div>
      <div className="metric-bottom">
        <span>{detail}</span>
        {footnote && <span className="metric-footnote">{footnote}</span>}
      </div>
    </article>
  );
}

export default MetricCard;
