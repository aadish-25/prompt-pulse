import { describe, it, expect } from 'vitest';
import { render } from '@testing-library/react';
import { EngineTrendChart } from '../components/common/EngineCharts';

const A = 'OR: nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free';
const B = 'GM: gemini-flash-lite-latest';
const C = 'GM: gemini-3-flash-preview';

describe('EngineTrendChart', () => {
  it('draws a visible dot for every engine even when they share the same rate', () => {
    const cell = { answers: 5, mentioned: 4 };
    const trend = [{ date: '2026-12-11', answers: 15, mentioned: 12, engines: { [A]: cell, [B]: cell, [C]: cell } }];
    const { container } = render(<EngineTrendChart trend={trend} engines={[{ model: A }, { model: B }, { model: C }]} />);
    const dots = [...container.querySelectorAll('circle.series-dot, circle.chart-dot')];
    expect(container.querySelectorAll('circle.series-dot')).toHaveLength(3);
    expect(new Set(dots.map((d) => d.getAttribute('cx'))).size).toBe(4);
  });

  it('leaves dots that do not overlap where they are', () => {
    const trend = [
      { date: '2026-12-11', answers: 10, mentioned: 5, engines: { [A]: { answers: 5, mentioned: 5 }, [B]: { answers: 5, mentioned: 0 } } },
    ];
    const { container } = render(<EngineTrendChart trend={trend} engines={[{ model: A }, { model: B }]} />);
    const xs = [...container.querySelectorAll('circle')].map((d) => d.getAttribute('cx'));
    expect(new Set(xs).size).toBe(1);
  });
});

describe('EngineTrendChart legend', () => {
  it('can hide the All engines line', async () => {
    const { fireEvent, screen } = await import('@testing-library/react');
    const trend = [{ date: '2026-12-11', answers: 5, mentioned: 4, engines: { [A]: { answers: 5, mentioned: 4 } } }];
    const { container } = render(<EngineTrendChart trend={trend} engines={[{ model: A }]} />);
    expect(container.querySelector('.chart-line-all')).not.toBeNull();
    fireEvent.click(screen.getByRole('button', { name: /All engines/ }));
    expect(container.querySelector('.chart-line-all')).toBeNull();
    expect(container.querySelectorAll('circle.chart-dot')).toHaveLength(0);
    expect(container.querySelectorAll('circle.series-dot')).toHaveLength(1);
  });
});
