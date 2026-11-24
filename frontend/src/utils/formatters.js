export const cx = (...parts) => parts.filter(Boolean).join(' ');

export const pct = (v) => `${Number(v || 0).toFixed(1).replace(/\.0$/, '')}%`;

export const number = (v) => new Intl.NumberFormat('en-US').format(Number(v || 0));

export const shortDate = (value) =>
  value ? new Date(value).toLocaleDateString(undefined, { month: 'short', day: 'numeric' }) : '—';

export const dateTime = (value) =>
  value
    ? new Date(value).toLocaleString(undefined, {
        month: 'short',
        day: 'numeric',
        hour: 'numeric',
        minute: '2-digit',
      })
    : '—';

export const domainName = (value = '') => {
  const raw = String(value || '').trim();
  if (!raw) return '';
  try {
    return new URL(raw.includes('://') ? raw : `https://${raw}`).hostname
      .replace(/^www\./i, '')
      .toLowerCase();
  } catch {
    return raw.replace(/^https?:\/\//i, '').replace(/^www\./i, '').split('/')[0].toLowerCase();
  }
};

export const matchesOwnDomain = (sourceDomain, domains = []) => {
  const source = domainName(sourceDomain);
  return (Array.isArray(domains) ? domains : [domains]).some((value) => {
    const target = domainName(value);
    return target && (source === target || source.endsWith(`.${target}`));
  });
};

export const sentimentTone = (value = '') =>
  value.toLowerCase().includes('pos')
    ? 'positive'
    : value.toLowerCase().includes('neg')
    ? 'negative'
    : 'neutral';
