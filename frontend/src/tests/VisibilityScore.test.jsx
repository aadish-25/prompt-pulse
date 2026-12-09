import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen } from '@testing-library/react';
import { VisibilityScorePanel } from '../components/common/VisibilityScore';
import { OverviewPage } from '../pages/OverviewPage';

const report = {
  brand: 'Acme',
  weeks: 4,
  score: 42.5,
  previous_score: 50,
  delta: -7.5,
  answers: 4,
  mentioned: 1,
  components: { mention_rate: 0.25, position: 0.8, sentiment: 0.5, citations: 0.25, share_of_voice: 0.2 },
  points: { mention_rate: 8.8, position: 4, sentiment: 1.9, citations: 3.8, share_of_voice: 3 },
  weights: { mention_rate: 0.35, position: 0.2, sentiment: 0.15, citations: 0.15, share_of_voice: 0.15 },
  brand_mention_rate: 0.25,
  previous_brand_mention_rate: 1,
  trend: [
    { week_start: '2026-11-11T12:00:00', week_end: '2026-11-18T12:00:00', score: null, answers: 0, mentioned: 0 },
    { week_start: '2026-11-18T12:00:00', week_end: '2026-11-25T12:00:00', score: 61, answers: 5, mentioned: 4 },
    { week_start: '2026-11-25T12:00:00', week_end: '2026-12-02T12:00:00', score: 50, answers: 3, mentioned: 3 },
    { week_start: '2026-12-02T12:00:00', week_end: '2026-12-09T12:00:00', score: 42.5, answers: 4, mentioned: 1 },
  ],
  competitors: [{ brand: 'Rival', mention_rate: 1, previous_mention_rate: 0 }],
  alerts: [{ competitor: 'Rival', competitor_rate: 1, brand_rate: 0.25, previous_competitor_rate: 0, previous_brand_rate: 1 }],
};

afterEach(() => vi.restoreAllMocks());

describe('Visibility score', () => {
  it('shows the score, the weekly change, its parts and overtake alerts', () => {
    render(<VisibilityScorePanel report={report} brand="Acme" />);
    expect(screen.getByLabelText('Score 42.5 out of 100')).toBeInTheDocument();
    expect(screen.getByText(/7\.5 vs last week/)).toBeInTheDocument();
    expect(screen.getByText('Share of voice')).toBeInTheDocument();
    expect(screen.getByText('8.8 / 35')).toBeInTheDocument();
    expect(screen.getByText('Rival overtook Acme this week.')).toBeInTheDocument();
    expect(screen.getByRole('img', { name: /visibility score by week, 3 weeks with data/i })).toBeInTheDocument();
  });

  it('hides citations when the project has no domain', () => {
    const { citations, ...weights } = report.weights;
    render(<VisibilityScorePanel report={{ ...report, weights, alerts: [] }} brand="Acme" />);
    expect(screen.queryByText('Citations')).not.toBeInTheDocument();
    expect(screen.queryByText(/overtook/)).not.toBeInTheDocument();
  });

  it('explains an empty state before any run', () => {
    render(<VisibilityScorePanel report={null} brand="Acme" />);
    expect(screen.getByText(/appears after your first completed run/)).toBeInTheDocument();
  });

  it('is loaded on the Overview from the visibility-score endpoint', async () => {
    vi.spyOn(global, 'fetch').mockImplementation(async (url) => ({
      status: 200,
      ok: true,
      headers: new Headers({ 'content-type': 'application/json' }),
      json: async () =>
        String(url).includes('visibility-score') ? report : { days: 30, answers: 0, mentioned: 0, engines: [], trend: [], prompts: [] },
    }));
    render(
      <OverviewPage
        project={{ id: 7, brand_name: 'Acme', domain: ['acme.io'] }}
        summary={{}}
        prompts={[]}
        dataVersion={1}
        citations={[]}
        onRun={vi.fn()}
        onNavigate={vi.fn()}
      />
    );
    expect(await screen.findByLabelText('Score 42.5 out of 100')).toBeInTheDocument();
    expect(screen.getByText(/Competitors this week: Rival 100% \(was 0%\) · you 25%/)).toBeInTheDocument();
    expect(global.fetch.mock.calls.some((c) => String(c[0]).includes('/projects/7/visibility-score?weeks=8'))).toBe(true);
  });
});
