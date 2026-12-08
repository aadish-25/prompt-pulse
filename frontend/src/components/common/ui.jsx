import { useEffect, useId, useRef, useState } from 'react';
import { ChevronLeft, ChevronRight, Eye, EyeOff, Loader2, Search, X } from 'lucide-react';
import { cx } from '../../utils/formatters';

export function Button({ children, icon: Icon, variant = 'primary', size, loading = false, className, type = 'button', disabled, ...props }) {
  return (
    <button
      type={type}
      className={cx('btn', `btn-${variant}`, size && `btn-${size}`, className)}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      {...props}
    >
      {loading ? <Loader2 className="spin" size={15} aria-hidden /> : Icon && <Icon size={15} strokeWidth={2} aria-hidden />}
      {children}
    </button>
  );
}

export function IconButton({ icon: Icon, label, className, size = 16, ...props }) {
  return (
    <button type="button" className={cx('icon-btn', className)} aria-label={label} title={label} {...props}>
      <Icon size={size} strokeWidth={1.9} aria-hidden />
    </button>
  );
}

export function Spinner({ size = 15, label }) {
  return (
    <span className="spinner" role={label ? 'status' : undefined}>
      <Loader2 className="spin" size={size} aria-hidden />
      {label && <span>{label}</span>}
    </span>
  );
}

export function PageHeader({ title, description, actions }) {
  return (
    <header className="page-head">
      <div>
        <h1>{title}</h1>
        {description && <p>{description}</p>}
      </div>
      {actions && <div className="page-actions">{actions}</div>}
    </header>
  );
}

export function Card({ title, description, actions, children, className, flush = false, ...props }) {
  return (
    <section className={cx('card', flush && 'card-flush', className)} {...props}>
      {(title || actions) && (
        <header className="card-head">
          <div>
            {title && <h2>{title}</h2>}
            {description && <p>{description}</p>}
          </div>
          {actions && <div className="card-actions">{actions}</div>}
        </header>
      )}
      {children}
    </section>
  );
}

export function EmptyState({ icon: Icon, title, description, action, compact = false }) {
  return (
    <div className={cx('empty', compact && 'empty-compact')}>
      {Icon && (
        <span className="empty-icon">
          <Icon size={18} aria-hidden />
        </span>
      )}
      <h3>{title}</h3>
      {description && <p>{description}</p>}
      {action && <div className="empty-action">{action}</div>}
    </div>
  );
}

const STATUS_LABELS = { done: 'Completed', completed: 'Completed', running: 'Running', queued: 'Queued', failed: 'Failed' };

export function StatusPill({ status }) {
  const key = String(status || 'unknown').toLowerCase();
  return (
    <span className={cx('status', `status-${key}`)}>
      <i aria-hidden />
      {STATUS_LABELS[key] || key}
    </span>
  );
}

export function Badge({ tone = 'muted', children, className }) {
  return <span className={cx('badge', `badge-${tone}`, className)}>{children}</span>;
}

export function SearchField({ value, onChange, placeholder, label, className }) {
  return (
    <label className={cx('search', className)}>
      <Search size={15} aria-hidden />
      <input
        type="search"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        aria-label={label || placeholder}
      />
      {value && (
        <button type="button" className="search-clear" onClick={() => onChange('')} aria-label="Clear search">
          <X size={14} aria-hidden />
        </button>
      )}
    </label>
  );
}

export function Field({ label, hint, children, className }) {
  return (
    <label className={cx('field', className)}>
      <span className="field-label">
        {label}
        {hint && <span className="field-hint">{hint}</span>}
      </span>
      {children}
    </label>
  );
}

export function Switch({ checked, onChange, label, disabled = false }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      title={label}
      className={cx('switch', checked && 'is-on')}
      onClick={onChange}
      disabled={disabled}
    >
      <i aria-hidden />
    </button>
  );
}

export function Tabs({ tabs, value, onChange, label, variant }) {
  const id = useId();
  const refs = useRef([]);
  const onKeyDown = (e, i) => {
    const delta = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0;
    if (!delta) return;
    e.preventDefault();
    const next = (i + delta + tabs.length) % tabs.length;
    onChange(tabs[next].id);
    refs.current[next]?.focus();
  };
  return (
    <div className={cx('tabs', variant === 'underline' && 'tabs-underline')} role="tablist" aria-label={label}>
      {tabs.map((t, i) => (
        <button
          key={t.id}
          ref={(el) => (refs.current[i] = el)}
          id={`${id}-${t.id}`}
          type="button"
          role="tab"
          aria-selected={value === t.id}
          tabIndex={value === t.id ? 0 : -1}
          className="tab"
          onClick={() => onChange(t.id)}
          onKeyDown={(e) => onKeyDown(e, i)}
        >
          {t.label}
          {t.count !== undefined && <span className="tab-count">{t.count}</span>}
        </button>
      ))}
    </div>
  );
}

export function Pagination({ page, pages, onChange }) {
  if (pages <= 1) return null;
  const items = [];
  const push = (n) => items.push(n);
  push(1);
  if (page > 3) push('start-gap');
  for (let n = Math.max(2, page - 1); n <= Math.min(pages - 1, page + 1); n += 1) push(n);
  if (page < pages - 2) push('end-gap');
  push(pages);

  return (
    <nav className="pagination" aria-label="Pagination">
      <button type="button" className="page-btn" disabled={page <= 1} onClick={() => onChange(page - 1)} aria-label="Previous page">
        <ChevronLeft size={15} aria-hidden />
      </button>
      {items.map((n) =>
        typeof n === 'string' ? (
          <span key={n} className="page-gap" aria-hidden>
            …
          </span>
        ) : (
          <button
            type="button"
            key={n}
            className="page-btn"
            aria-current={page === n ? 'page' : undefined}
            onClick={() => onChange(n)}
          >
            {n}
          </button>
        )
      )}
      <button type="button" className="page-btn" disabled={page >= pages} onClick={() => onChange(page + 1)} aria-label="Next page">
        <ChevronRight size={15} aria-hidden />
      </button>
    </nav>
  );
}

/** Closes a popover on outside pointer-down or Escape. */
export function useDismiss(open, onClose) {
  const ref = useRef(null);
  useEffect(() => {
    if (!open) return undefined;
    const onPointer = (e) => {
      if (ref.current && !ref.current.contains(e.target)) onClose();
    };
    const onKey = (e) => {
      if (e.key === 'Escape') onClose();
    };
    document.addEventListener('pointerdown', onPointer);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('pointerdown', onPointer);
      document.removeEventListener('keydown', onKey);
    };
  }, [open, onClose]);
  return ref;
}

/** Client-side pagination of an array. */
export function paginate(rows, page, size = 10) {
  const pages = Math.max(1, Math.ceil(rows.length / size));
  const current = Math.min(page, pages);
  return { pages, page: current, rows: rows.slice((current - 1) * size, current * size) };
}

/** A password or secret field with a show/hide eye button. No eye while disabled. */
export function PasswordInput({ className, disabled, ...props }) {
  const [show, setShow] = useState(false);
  const label = show ? 'Hide' : 'Show';
  return (
    <span className="input-affix">
      <input className={cx('input', className)} type={show && !disabled ? 'text' : 'password'} disabled={disabled} {...props} />
      {!disabled && (
        <button type="button" className="input-eye" onClick={() => setShow((v) => !v)} aria-label={`${label} password`} title={`${label} password`}>
          {show ? <EyeOff size={16} aria-hidden /> : <Eye size={16} aria-hidden />}
        </button>
      )}
    </span>
  );
}
