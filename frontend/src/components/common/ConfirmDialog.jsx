import { useEffect } from 'react';
import { AlertTriangle, Trash2 } from 'lucide-react';
import { Button } from './Button';
import { cx } from '../../utils/formatters';

export function ConfirmDialog({ config, onClose, onConfirm }) {
  useEffect(() => {
    const handleKeyDown = (e) => {
      if (e.key === 'Escape') {
        onClose();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [onClose]);

  if (!config) return null;

  return (
    <div
      className="modal-backdrop"
      role="presentation"
      onMouseDown={(e) => e.target === e.currentTarget && onClose()}
    >
      <section
        className="confirm-dialog"
        role="alertdialog"
        aria-modal="true"
        aria-labelledby="confirm-title"
      >
        <div className={cx('confirm-dialog-icon', config.danger && 'is-danger')}>
          {config.danger ? <AlertTriangle size={20} /> : <Trash2 size={20} />}
        </div>
        <h2 id="confirm-title">{config.title}</h2>
        <p>{config.description}</p>
        <div className="modal-actions">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button
            variant={config.danger ? 'danger' : 'primary'}
            onClick={onConfirm}
          >
            {config.confirmLabel || 'Confirm'}
          </Button>
        </div>
      </section>
    </div>
  );
}

export default ConfirmDialog;
