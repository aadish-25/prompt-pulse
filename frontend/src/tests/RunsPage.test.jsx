import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { RunsPage } from '../pages/RunsPage';

const row = (id) => ({ id, prompt_id: 1, prompt_text: `Prompt ${id}`, model: 'OR: nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free', status: 'done', round: 1, created_at: '2026-12-01T10:00:00' });

function mockPages() {
  return vi.spyOn(global, 'fetch').mockImplementation(async (url) => {
    const u = new URL(String(url), 'http://x');
    const page = u.searchParams.get('cursor')
      ? { items: [row(3)], next_cursor: null }
      : { items: [row(1), row(2)], next_cursor: 'c2' };
    return { status: 200, ok: true, headers: new Headers({ 'content-type': 'application/json' }), json: async () => page };
  });
}

const props = {
  projectId: 5,
  runStats: { total: 3, by_status: { done: 3 }, by_model: { 'OR: nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free': 3 } },
  dataVersion: 1,
  search: '',
  setSearch: vi.fn(),
  onRun: vi.fn(),
  onOpen: vi.fn(),
  onDelete: vi.fn(),
  onClear: vi.fn(),
};

describe('RunsPage', () => {
  afterEach(() => vi.restoreAllMocks());

  it('loads runs a page at a time', async () => {
    mockPages();
    render(<RunsPage {...props} />);
    expect(await screen.findByText('Prompt 1')).toBeInTheDocument();
    expect(screen.getByText(/showing 2 of 3 runs/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /load more/i }));
    expect(await screen.findByText('Prompt 3')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /load more/i })).not.toBeInTheDocument();
    expect(String(global.fetch.mock.calls[1][0])).toContain('cursor=c2');
  });

  it('sends filters to the server instead of filtering in the browser', async () => {
    mockPages();
    render(<RunsPage {...props} />);
    await screen.findByText('Prompt 1');
    fireEvent.click(screen.getByRole('tab', { name: /failed/i }));
    await waitFor(() => expect(String(global.fetch.mock.calls.at(-1)[0])).toContain('status=failed'));
    // Counts come from the stats endpoint, not from the rows loaded so far.
    expect(screen.getByRole('tab', { name: /all/i })).toHaveTextContent('3');
  });
});
