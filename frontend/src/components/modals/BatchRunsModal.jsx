import { useEffect } from 'react';
import { ArrowRight, X } from 'lucide-react';
import { EmptyState } from '../common/EmptyState';
import { StatusPill } from '../common/StatusPill';
import { shortDate } from '../../utils/formatters';

export function BatchRunsModal({ batchId, runs = [], onClose, onOpenRun }) {
  useEffect(() => {
    const handleKeyDown = (e) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [onClose]);

  return (
    <div
      className="wp-modal-backdrop"
      role="presentation"
      onMouseDown={(e) => e.target === e.currentTarget && onClose()}
    >
      <section className="wp-modal wp-batch-modal" role="dialog" aria-modal="true" aria-label={`Batch #${batchId}`}>
        <header>
          <div>
            <span>BATCH DETAIL</span>
            <h2>Batch #{batchId}</h2>
            <p>{runs.length} execution records.</p>
          </div>
          <button type="button" onClick={onClose} aria-label="Close">
            <X size={18} />
          </button>
        </header>

        {runs.length ? (
          <div className="wp-batch-run-list">
            {runs.map((run) => (
              <button
                key={run.id}
                type="button"
                onClick={() => onOpenRun(run)}
              >
                <span>
                  <strong>{run.prompt_text || `Prompt #${run.prompt_id}`}</strong>
                  <small>
                    Execution #{run.id} · Round {run.round} · {shortDate(run.created_at)}
                  </small>
                </span>
                <StatusPill status={run.status} />
                <ArrowRight size={15} />
              </button>
            ))}
          </div>
        ) : (
          <EmptyState
            title="No executions in this batch"
            description="The batch returned no execution records."
          />
        )}

        <footer>
          <button type="button" className="wp-secondary" onClick={onClose}>
            Close
          </button>
        </footer>
      </section>
    </div>
  );
}

export default BatchRunsModal;
