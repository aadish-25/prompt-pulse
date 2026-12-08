import { useCallback, useEffect, useRef, useState } from 'react';

/**
 * Loads data for the current view and reloads it when `deps` change (pass the
 * project's dataVersion so it refetches after a run). Stale responses are dropped.
 */
export function useProjectQuery(fetcher, deps, { enabled = true } = {}) {
  const [state, setState] = useState({ data: null, loading: enabled, error: '' });
  const seq = useRef(0);

  const load = useCallback(async () => {
    const id = ++seq.current;
    setState((s) => ({ ...s, loading: true, error: '' }));
    try {
      const data = await fetcher();
      if (id === seq.current) setState({ data, loading: false, error: '' });
    } catch (e) {
      if (id === seq.current) setState((s) => ({ ...s, loading: false, error: e.message || 'Could not load this data.' }));
    }
  }, deps); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (enabled) load();
  }, [load, enabled]);

  return { ...state, reload: load };
}

/** Waits `ms` after the last change before returning `value` (for search boxes that hit the API). */
export function useDebounced(value, ms = 250) {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const t = window.setTimeout(() => setDebounced(value), ms);
    return () => window.clearTimeout(t);
  }, [value, ms]);
  return debounced;
}

/**
 * A run list read a page at a time with "Load more". `filters` change → starts over.
 * Returns { items, loading, error, hasMore, loadMore, reload }.
 */
export function useRunPages(fetchPage, filtersKey, version) {
  const [items, setItems] = useState([]);
  const [cursor, setCursor] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const seq = useRef(0);

  const fetchFrom = useCallback(
    async (from, append) => {
      const id = ++seq.current;
      setLoading(true);
      setError('');
      try {
        const page = await fetchPage(from);
        if (id !== seq.current) return;
        setItems((old) => (append ? [...old, ...page.items] : page.items));
        setCursor(page.next_cursor || null);
      } catch (e) {
        if (id === seq.current) setError(e.message || 'Could not load runs.');
      } finally {
        if (id === seq.current) setLoading(false);
      }
    },
    [filtersKey] // eslint-disable-line react-hooks/exhaustive-deps
  );

  useEffect(() => {
    fetchFrom(null, false);
  }, [fetchFrom, version]);

  return {
    items,
    loading,
    error,
    hasMore: Boolean(cursor),
    loadMore: () => cursor && fetchFrom(cursor, true),
    reload: () => fetchFrom(null, false),
  };
}
