import { useEffect, useId, useRef } from 'react';
import { createPortal } from 'react-dom';
import { AlertTriangle, X } from 'lucide-react';
import { Button, IconButton } from './ui';
import { cx } from '../../utils/formatters';

const FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

/** Dialog shell: portal, focus trap, Escape and backdrop close, focus restore. */
function DialogFrame({ onClose, labelledBy, describedBy, role = 'dialog', className, children }) {
  const panel = useRef(null);
  const closeRef = useRef(onClose);
  closeRef.current = onClose;

  useEffect(() => {
    const previous = document.activeElement;
    const node = panel.current;
    const first = node?.querySelector('[autofocus]') || node?.querySelector(FOCUSABLE);
    (first || node)?.focus();

    const onKey = (e) => {
      if (e.key === 'Escape') {
        e.stopPropagation();
        closeRef.current();
        return;
      }
      if (e.key !== 'Tab' || !node) return;
      const items = [...node.querySelectorAll(FOCUSABLE)];
      if (!items.length) return;
      const [head, tail] = [items[0], items[items.length - 1]];
      if (e.shiftKey && document.activeElement === head) {
        e.preventDefault();
        tail.focus();
      } else if (!e.shiftKey && document.activeElement === tail) {
        e.preventDefault();
        head.focus();
      }
    };
    window.addEventListener('keydown', onKey);
    const { overflow } = document.body.style;
    document.body.style.overflow = 'hidden';
    return () => {
      window.removeEventListener('keydown', onKey);
      document.body.style.overflow = overflow;
      previous?.focus?.();
    };
  }, []);

  return createPortal(
    <div className="modal-backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <section
        ref={panel}
        className={className}
        role={role}
        aria-modal="true"
        aria-labelledby={labelledBy}
        aria-describedby={describedBy}
        tabIndex={-1}
      >
        {children}
      </section>
    </div>,
    document.body
  );
}

export function Modal({ title, subtitle, onClose, children, footer, size = 'md', className }) {
  const id = useId();
  return (
    <DialogFrame onClose={onClose} labelledBy={`${id}-title`} className={cx('modal', `modal-${size}`, className)}>
      <header className="modal-head">
        <div>
          <h2 id={`${id}-title`}>{title}</h2>
          {subtitle && <p>{subtitle}</p>}
        </div>
        <IconButton icon={X} label="Close dialog" onClick={onClose} />
      </header>
      <div className="modal-body">{children}</div>
      {footer && <footer className="modal-foot">{footer}</footer>}
    </DialogFrame>
  );
}

export function ConfirmDialog({ config, onClose }) {
  const id = useId();
  if (!config) return null;
  const confirm = async () => {
    onClose();
    await config.onConfirm?.();
  };
  return (
    <DialogFrame
      onClose={onClose}
      role="alertdialog"
      labelledBy={`${id}-title`}
      describedBy={`${id}-desc`}
      className="modal modal-sm confirm"
    >
      <div className="modal-body">
        {config.danger && (
          <span className="confirm-icon" aria-hidden>
            <AlertTriangle size={18} />
          </span>
        )}
        <h2 id={`${id}-title`}>{config.title}</h2>
        <p id={`${id}-desc`}>{config.description}</p>
      </div>
      <footer className="modal-foot">
        <Button variant="secondary" onClick={onClose}>
          Cancel
        </Button>
        <Button variant={config.danger ? 'danger' : 'primary'} onClick={confirm}>
          {config.confirmLabel || 'Confirm'}
        </Button>
      </footer>
    </DialogFrame>
  );
}
