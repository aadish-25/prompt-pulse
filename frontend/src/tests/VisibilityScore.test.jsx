import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { ScoreBreakdown, ScoreStat, WeeklyRivals } from '../components/common/VisibilityScore';
import { OverviewPage } from '../pages/OverviewPage';
import { CompetitorsPage } from '../pages/CompetitorsPage';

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

function mockApi(extra = {}) {
  vi.spyOn(global, 'fetch').mockImplementation(async (url) => ({
    status: 200,
    ok: true,
    headers: new Headers({ 'content-type': 'application/json' }),
    json: async () =>
      String(url).includes('visibility-score') ? { ...report, ...extra } : { days: 30, answers: 0, mentioned: 0, engines: [], trend: [], prompts: [] },
  }));
}

describe('Visibility score', () => {
  it('Overview tile shows the score, weekly change and one line of context', () => {
    const onOpen = vi.fn();
    render(<ScoreStat report={report} onOpen={onOpen} />);
    expect(screen.getByLabelText('Score 42.5 out of 100')).toBeInTheDocument();
    expect(screen.getByText(/7\.5 vs last week/)).toBeInTheDocument();
    expect(screen.getByText('Mentioned in 1 of 4 answers this week')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /breakdown/i }));
    expect(onOpen).toHaveBeenCalled();
  });

  it('tile shows no pill when there is no score last week, and a short empty state before any run', () => {
    const { unmount } = render(<ScoreStat report={{ ...report, delta: null }} />);
    expect(screen.queryByText(/last week/)).not.toBeInTheDocument();
    unmount();
    render(<ScoreStat report={null} />);
    expect(screen.getByLabelText('No score yet')).toBeInTheDocument();
    expect(screen.getByText('After your first completed run')).toBeInTheDocument();
  });

  it('breakdown lists the parts and the weekly line', () => {
    render(<ScoreBreakdown report={report} />);
    expect(screen.getByText('Share of voice')).toBeInTheDocument();
    expect(screen.getByText('8.8 / 35')).toBeInTheDocument();
    expect(screen.getByRole('img', { name: /visibility score by week, 3 weeks with data/i })).toBeInTheDocument();
  });

  it('breakdown hides citations without a domain and shows no trend note before two weeks', () => {
    const { citations, ...weights } = report.weights;
    const trend = report.trend.map((w, i) => (i < 3 ? { ...w, score: null } : w));
    render(<ScoreBreakdown report={{ ...report, weights, trend }} />);
    expect(screen.queryByText('Citations')).not.toBeInTheDocument();
    expect(screen.queryByRole('img', { name: /by week/i })).not.toBeInTheDocument();
    expect(screen.queryByText(/weekly trend appears/i)).not.toBeInTheDocument();
  });

  it('weekly rivals list you and each competitor against last week', () => {
    render(<WeeklyRivals report={report} brand="Acme" />);
    const rows = [...document.querySelectorAll('.week-list li')].map((li) => li.textContent);
    expect(rows[0]).toMatch(/Rival.*Passed you.*100%.*\+100 pts/);
    expect(rows[1]).toMatch(/Acme.*You.*25%.*−75 pts/);
  });

  it('Overview shows the score tile and a one-line alert, but not the breakdown', async () => {
    mockApi();
    const onNavigate = vi.fn();
    render(
      <OverviewPage
        project={{ id: 7, brand_name: 'Acme', domain: ['acme.io'] }}
        summary={{}}
        prompts={[]}
        dataVersion={1}
        citations={[]}
        onRun={vi.fn()}
        onNavigate={onNavigate}
      />
    );
    expect(await screen.findByLabelText('Score 42.5 out of 100')).toBeInTheDocument();
    expect(screen.getByText('Rival overtook Acme this week')).toBeInTheDocument();
    expect(screen.queryByText('Share of voice')).not.toBeInTheDocument();
    expect(screen.queryByText(/Competitors this week/)).not.toBeInTheDocument();
    expect(screen.queryByText('Mention rate, all engines')).not.toBeInTheDocument();
    expect(global.fetch.mock.calls.some((c) => String(c[0]).includes('/projects/7/visibility-score?weeks=8'))).toBe(true);
    fireEvent.click(screen.getByRole('button', { name: /breakdown/i }));
    expect(onNavigate).toHaveBeenCalledWith('analysis');
  });

  it('Competitors page loads this week vs last week', async () => {
    mockApi();
    render(
      <CompetitorsPage
        project={{ id: 7, brand_name: 'Acme', competitors: [] }}
        summary={{ total_runs: 4, mentioned_count: 1, top_competitors: [{ brand: 'Rival', count: 4, cited: 0 }] }}
        search=""
        setSearch={() => {}}
        dataVersion={1}
      />
    );
    expect(await screen.findByText('This week')).toBeInTheDocument();
    expect(screen.getByText('Passed you')).toBeInTheDocument();
  });
});
