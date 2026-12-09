import { useState } from 'react';
import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor, within } from '@testing-library/react';
import { AnalysisPage } from '../pages/AnalysisPage';

const GPT = 'OR: openai/gpt-5';
const CLAUDE = 'OR: anthropic/claude-sonnet-4.6';
const at = (daysAgo, h) => new Date(Date.now() - daysAgo * 864e5 - h * 36e5).toISOString().slice(0, 19);
// Prompt 1: GPT ran three times, Claude twice; the newest run is first, as the API returns them.
const runs = [
  { id: 15, prompt_id: 1, model: GPT, status: 'done', created_at: at(0, 1) },
  { id: 14, prompt_id: 1, model: CLAUDE, status: 'failed', created_at: at(0, 2) },
  { id: 13, prompt_id: 1, model: GPT, status: 'done', created_at: at(3, 1) },
  { id: 12, prompt_id: 1, model: CLAUDE, status: 'done', created_at: at(20, 1) },
  { id: 11, prompt_id: 1, model: GPT, status: 'done', created_at: at(20, 2) },
];
const groups = [
  { prompt_id: 1, text: 'best shoes', runs: 5, done: 4, mentioned: 2, last_run_at: at(0, 1) },
  { prompt_id: 2, text: 'cheap shoes', runs: 1, done: 1, mentioned: 1, last_run_at: at(1, 1) },
];

function mockApi() {
  vi.spyOn(global, 'fetch').mockImplementation(async (url) => {
    const u = String(url);
    const body = u.includes('by-prompt')
      ? groups
      : u.includes('/runs?')
        ? { items: u.includes('prompt_id=2') ? [{ id: 20, prompt_id: 2, model: GPT, status: 'done', created_at: at(1, 1) }] : runs, next_cursor: null }
        : u.includes('/executions/')
          ? { id: Number(u.split('/').pop()), prompt_id: 1, project_id: 7, status: 'done', raw_answer: 'ok', search_queries: [], web_search_results: [], brand_mentions: [] }
          : null;
    return { status: 200, ok: true, headers: new Headers({ 'content-type': 'application/json' }), json: async () => body };
  });
}

function Harness() {
  const [id, setId] = useState(null);
  return <AnalysisPage project={{ id: 7, domain: [] }} engines={[GPT, CLAUDE]} dataVersion={1} activeRunId={id} setActiveRunId={setId} />;
}

const strip = () => [...document.querySelectorAll('.run-pill')].map((el) => el.querySelector('strong').textContent.replace('latest', '').trim());
const engineOf = () => [...document.querySelectorAll('.run-pill small')].map((el) => el.textContent.split(' · ')[0]);

describe('Analysis runs', () => {
  afterEach(() => vi.restoreAllMocks());

  it('numbers each run of a prompt once, oldest first, and opens the latest', async () => {
    mockApi();
    render(<Harness />);
    await waitFor(() => expect(strip()).toHaveLength(5));
    expect(strip()).toEqual(['Run 5', 'Run 4', 'Run 3', 'Run 2', 'Run 1']);
    expect(new Set(engineOf()).size).toBe(2);
    expect(document.querySelector('.run-pill.is-active strong').textContent).toContain('Run 5');
  });

  it('filters by engine and time, and keeps the filters for other prompts', async () => {
    mockApi();
    render(<Harness />);
    await waitFor(() => expect(strip()).toHaveLength(5));
    fireEvent.click(screen.getByRole('button', { name: /^Filters/ }));
    const panel = screen.getByRole('dialog', { name: 'Filter runs' });
    fireEvent.click(within(panel).getAllByRole('checkbox')[1]); // untick the second engine
    fireEvent.click(within(panel).getByLabelText('Last 7 days'));
    expect(strip()).toHaveLength(2);
    expect(strip()).toEqual(['Run 5', 'Run 3']);
    expect(new Set(engineOf()).size).toBe(1);
    fireEvent.click(screen.getByLabelText('Hide failed'));
    fireEvent.click(screen.getByRole('button', { name: /cheap shoes/ }));
    await waitFor(() => expect(strip()).toEqual([expect.stringContaining('Run 1')]));
    expect(screen.getByRole('button', { name: /^Filters · 2/ })).toBeInTheDocument();
    expect(screen.getByLabelText('Hide failed')).toBeChecked();
  });
});
