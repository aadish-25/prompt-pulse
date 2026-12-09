import { describe, it, expect } from 'vitest';
import { render, screen, within, fireEvent } from '@testing-library/react';
import { CompetitorsPage } from '../pages/CompetitorsPage';

const project = { brand_name: 'Acme', competitors: ['Rival', 'snyk.io'] };

function summaryWith(n) {
  // Brand 1 is named most, brand n least; every third brand has a cited page.
  const top_competitors = Array.from({ length: n }, (_, i) => ({ brand: `Brand ${i + 1}`, count: 100 - i, cited: i % 3 === 0 ? 2 : 0 }));
  return { total_runs: 200, mentioned_count: 40, top_competitors };
}

function renderPage(summary) {
  return render(<CompetitorsPage summary={summary} project={project} search="" setSearch={() => {}} />);
}

describe('Competitors page', () => {
  it('shows Mentioned and Cited counts for each brand', () => {
    renderPage({ total_runs: 10, mentioned_count: 3, top_competitors: [{ brand: 'Snyk', count: 7, cited: 4 }, { brand: 'Rival', count: 2, cited: 0 }] });
    const table = screen.getByRole('table');
    expect(within(table).getByRole('columnheader', { name: 'Mentioned' })).toBeInTheDocument();
    expect(within(table).getByRole('columnheader', { name: 'Cited' })).toBeInTheDocument();
    expect(within(table).queryByRole('columnheader', { name: 'Answers' })).not.toBeInTheDocument();
    expect(within(table).getByRole('columnheader', { name: 'Mention rate' })).toBeInTheDocument();
    expect(screen.getByText('Most mentioned competitor')).toBeInTheDocument();
    expect(screen.getByText('You were mentioned in')).toBeInTheDocument();
    const snyk = within(table).getByText('Snyk').closest('tr');
    const cells = within(snyk).getAllByRole('cell').map((c) => c.textContent);
    expect(cells).toContain('7');
    expect(cells).toContain('4');
  });

  it('shows 10 brands per page', () => {
    renderPage(summaryWith(23));
    const rows = () => within(screen.getByRole('table')).getAllByRole('row').slice(1);
    expect(rows()).toHaveLength(10);
    const table = () => within(screen.getByRole('table'));
    expect(table().getByText('Brand 1')).toBeInTheDocument();
    expect(table().queryByText('Brand 11')).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Next page' }));
    expect(rows()).toHaveLength(10);
    expect(table().getByText('Brand 11')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Next page' }));
    expect(rows()).toHaveLength(3);
  });

  it('sorts share of voice by percent and highlights your brand', () => {
    renderPage({
      total_runs: 20,
      mentioned_count: 5,
      top_competitors: [
        { brand: 'Big', count: 9, cited: 0 },
        { brand: 'Mid', count: 5, cited: 0 },
        { brand: 'Small', count: 1, cited: 0 },
      ],
    });
    const items = document.querySelectorAll('.voice-list li');
    const names = [...items].map((li) => li.querySelector('.voice-name').textContent.replace('You', '').trim());
    // Acme ties Mid at 5 and goes first on the tie.
    expect(names).toEqual(['Big', 'Acme', 'Mid', 'Small']);
    const shares = [...items].map((li) => parseFloat(li.querySelector('.num').textContent));
    expect([...shares].sort((a, b) => b - a)).toEqual(shares);
    expect(items[1]).toHaveClass('is-own');
    expect(items[0]).not.toHaveClass('is-own');
  });
});
