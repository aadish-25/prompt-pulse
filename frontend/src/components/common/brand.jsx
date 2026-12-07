import { useState } from 'react';
import { cx } from '../../utils/formatters';

/** The pulse-bars logo mark. */
export function BrandMark({ size = 'md' }) {
  return (
    <span className={cx('brand-mark', `brand-mark-${size}`)} aria-hidden>
      <i />
      <i />
      <i />
      <i />
    </span>
  );
}

export function Wordmark() {
  return (
    <span className="wordmark">
      prompt<b>pulse</b>
    </span>
  );
}

/** Provider logo from Simple Icons with a letter fallback while loading or offline. */
export function ProviderMark({ provider }) {
  const [state, setState] = useState(provider.icon ? 'loading' : 'failed');
  return (
    <span className={cx('provider-mark', state === 'loaded' && 'has-logo')} aria-hidden>
      {provider.icon && state !== 'failed' && (
        <img
          src={`https://cdn.simpleicons.org/${provider.icon}`}
          alt=""
          loading="lazy"
          onLoad={() => setState('loaded')}
          onError={() => setState('failed')}
        />
      )}
      <span>{provider.mark}</span>
    </span>
  );
}

/** Favicon for a source domain, hidden if the lookup fails. */
export function Favicon({ domain }) {
  const [failed, setFailed] = useState(false);
  if (!domain || failed) return <span className="favicon favicon-blank" aria-hidden />;
  return (
    <img
      className="favicon"
      src={`https://www.google.com/s2/favicons?domain=${encodeURIComponent(domain)}&sz=32`}
      alt=""
      loading="lazy"
      onError={() => setFailed(true)}
    />
  );
}
