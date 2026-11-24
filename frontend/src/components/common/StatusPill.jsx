export function StatusPill({ status }) {
  const key = (status || 'unknown').toLowerCase();
  const label =
    key === 'done'
      ? 'Completed'
      : key === 'running'
      ? 'Running'
      : key === 'queued'
      ? 'Queued'
      : key === 'failed'
      ? 'Failed'
      : key;
  return (
    <span className={`status-pill status-${key}`}>
      <i />
      {label}
    </span>
  );
}

export default StatusPill;
