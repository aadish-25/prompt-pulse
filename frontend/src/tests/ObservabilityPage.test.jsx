import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { ObservabilityPage, formatMs, resumeLines } from '../pages/ObservabilityPage';

const summary = (over = {}) => ({
  answers: 10,
  done: 9,
  failed: 1,
  in_progress: 0,
  success_rate_pct: 90,
  latency_ms: { p50: 4200, p95: 18500, mean: 6000, samples: 9 },
  rate_limited: 3,
  rate_limited_pct: 30,
  fallback_answers: 2,
  fallback_share_pct: 22.2,
  rate_limit_failures: 1,
  failover_recovery_pct: 66.7,
  ...over,
});

function mockFetch() {
  global.fetch = vi.fn(async () => ({
    ok: true,
    status: 200,
    headers: new Headers({ 'content-type': 'application/json' }),
    json: async () => ({
      range: '7d',
      excludes: ['Fabricated freeCodeCamp'],
      totals: summary(),
      by_engine: [{ model: 'GROQ: some/model', ...summary() }],
      by_day: [{ date: '2026-12-08', ...summary() }],
      cooldowns_active: 1,
      cache: { backend: 'memory', hits: 45, misses: 5, hit_ratio_pct: 90 },
    }),
  }));
}

describe('ObservabilityPage', () => {
  afterEach(() => vi.restoreAllMocks());

  it('builds resume lines only from numbers that exist', () => {
    expect(resumeLines(null)).toEqual([]);
    expect(resumeLines({ totals: summary({ answers: 0 }) })).toEqual([]);
    const none = resumeLines({ totals: summary({ rate_limited: 0 }), by_engine: [{ answers: 10 }, { answers: 0 }], cache: { hits: 0, misses: 0 } });
    expect(none.map((l) => l.id)).toEqual(['reliability']);
    expect(none[0].text).toContain('across 1 LLM engine');
    const all = resumeLines({ totals: summary(), by_engine: [{ answers: 10 }], cache: { hits: 450, misses: 50, hit_ratio_pct: 90 } });
    expect(all.map((l) => l.id)).toEqual(['reliability', 'failover', 'cache']);
    expect(all[1].text).toContain('66.7% of 3 rate-limited answers');
    expect(all[2].sample).toBe(500);
  });

  it('formats latency', () => {
    expect(formatMs(850)).toBe('850 ms');
    expect(formatMs(12400)).toBe('12.4 s');
    expect(formatMs(null)).toBe('—');
  });

  it('is for administrators only', () => {
    global.fetch = vi.fn();
    render(<ObservabilityPage profile={{ is_admin: false }} />);
    expect(screen.getByText('Administrators only')).toBeInTheDocument();
    expect(global.fetch).not.toHaveBeenCalled();
  });

  it('shows the metrics and reloads when the range changes', async () => {
    mockFetch();
    render(<ObservabilityPage profile={{ is_admin: true }} />);
    expect((await screen.findAllByText('4.2 s')).length).toBe(2); // stat, engine row
    expect(screen.getByText(/^p95 18\.5 s ·/)).toBeInTheDocument();
    expect(screen.getByText('Success rate')).toBeInTheDocument();
    expect(screen.getByText(/failover saved 66\.7%/)).toBeInTheDocument();
    expect(screen.getByText(/Ran 10 AI-engine answers across 1 LLM engine at 90% success, with p50 4\.2 s \/ p95 18\.5 s/)).toBeInTheDocument();
    expect(screen.getAllByText(/Small sample/).length).toBe(3);
    expect(screen.getByText(/45 hits, 5 misses/)).toBeInTheDocument();
    expect(String(global.fetch.mock.calls[0][0])).toContain('/admin/observability?range=all');

    fireEvent.click(screen.getByRole('tab', { name: '30 days' }));
    await screen.findAllByText('4.2 s');
    expect(global.fetch.mock.calls.some((c) => String(c[0]).includes('range=30d'))).toBe(true);
  });
});
