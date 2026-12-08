export const cx = (...parts) => parts.filter(Boolean).join(' ');

export const pct = (v) => `${Number(v || 0).toFixed(1).replace(/\.0$/, '')}%`;

export const number = (v) => new Intl.NumberFormat('en-US').format(Number(v || 0));

export const seconds = (ms) => (ms ? `${(ms / 1000).toFixed(1)}s` : '—');

/**
 * The API stores times in UTC and sends them without a zone ("2026-12-08T09:00:00"),
 * which browsers would read as local time. Treat a zone-less timestamp as UTC.
 */
export const toDate = (value) => {
  if (value instanceof Date) return value;
  const s = String(value);
  return new Date(/T\d{2}:\d{2}(:\d{2}(\.\d+)?)?$/.test(s) ? `${s}Z` : s);
};

export const shortDate = (value) => (value ? toDate(value).toLocaleDateString(undefined, { month: 'short', day: 'numeric' }) : '—');

export const dateTime = (value) =>
  value ? toDate(value).toLocaleString(undefined, { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }) : '—';

export const domainName = (value = '') => {
  const raw = String(value || '').trim();
  if (!raw) return '';
  try {
    return new URL(raw.includes('://') ? raw : `https://${raw}`).hostname.replace(/^www\./i, '').toLowerCase();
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

export const sentimentTone = (value = '') => {
  const v = String(value || '').toLowerCase();
  if (v.includes('pos')) return 'positive';
  if (v.includes('neg')) return 'negative';
  return 'neutral';
};

export const includesText = (haystack, needle) =>
  String(haystack || '').toLowerCase().includes(String(needle || '').trim().toLowerCase());

export const splitList = (value) =>
  Array.isArray(value)
    ? value
    : String(value || '')
        .split(',')
        .map((x) => x.trim())
        .filter(Boolean);
