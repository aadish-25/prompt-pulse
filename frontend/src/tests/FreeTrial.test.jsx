import { describe, it, expect, vi } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { RunCycleModal } from '../components/modals/RunModals';
import { engineAvailability, ownKeysCoverRun, pickUsableModel, PROVIDER_PRESETS } from '../constants/providers';

const TRIAL = {
  is_unlimited: false,
  runs_used: 1,
  runs_limit: 2,
  runs_left: 1,
  prompts_per_run: 5,
  engines_per_run: 2,
  suggestions_used: 0,
  suggestions_limit: 3,
  trial_models: ['OR: nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free', 'GM: gemini-2.5-flash', 'GROQ: openai/gpt-oss-120b'],
};
const preset = (id) => PROVIDER_PRESETS.find((p) => p.id === id);
const prompts = (n) => Array.from({ length: n }, (_, i) => ({ id: i + 1, text: `Prompt ${i + 1}`, active: true }));

function renderModal(props = {}) {
  const onStart = vi.fn().mockResolvedValue(undefined);
  render(
    <RunCycleModal
      prompts={prompts(3)}
      defaultModels={['OR: nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free']}
      supportedModels={[]}
      byokKeys={{}}
      trial={TRIAL}
      onStart={onStart}
      onClose={() => {}}
      onNavigate={() => {}}
      {...props}
    />
  );
  return onStart;
}

describe('engine availability on the free trial', () => {
  it('opens trial models and locks the expensive ones', () => {
    expect(engineAvailability(preset('openai'), [], {}, TRIAL)).toMatchObject({ available: true, freeTrial: true });
    expect(engineAvailability(preset('claude'), [], {}, TRIAL)).toMatchObject({ available: false, locked: true, reason: 'Needs your OpenRouter key' });
    expect(engineAvailability(preset('claude'), [], { openrouter: 'k' }, TRIAL)).toMatchObject({ available: true, reason: 'Your key' });
  });

  it('needs a Tavily key as well as AI keys to leave the trial', () => {
    expect(ownKeysCoverRun(['OR: nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free'], { openrouter: 'k' })).toBe(false);
    expect(ownKeysCoverRun(['OR: nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free'], { openrouter: 'k', tavily: 't' })).toBe(true);
    expect(ownKeysCoverRun(['OR: nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free', 'AR: some-model'], { openrouter: 'k', tavily: 't' })).toBe(false);
  });

  it('picks a model the user can actually run', () => {
    expect(pickUsableModel(['OR: anthropic/claude-3.5-sonnet', 'GROQ: openai/gpt-oss-120b'], TRIAL, {})).toBe('GROQ: openai/gpt-oss-120b');
    expect(pickUsableModel(['OR: anthropic/claude-3.5-sonnet'], TRIAL, {})).toBe('OR: nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free');
    expect(pickUsableModel(['OR: anthropic/claude-3.5-sonnet'], TRIAL, { openrouter: 'k' })).toBe('OR: anthropic/claude-3.5-sonnet');
  });
});

describe('Run tracking dialog on the free trial', () => {
  it('says the run uses a free run and warns about unused prompt slots', () => {
    renderModal();
    expect(screen.getByText(/uses 1 of your 1 free run left/i)).toBeInTheDocument();
    expect(screen.getByText(/2 prompt slots will go unused/i)).toBeInTheDocument();
    expect(screen.queryByLabelText(/rounds per prompt/i)).not.toBeInTheDocument();
    expect(screen.getByText(/needs your own key/i)).toBeInTheDocument();
  });

  it('caps the run at 5 prompts and sends the chosen ids', async () => {
    const onStart = renderModal({ prompts: prompts(7) });
    expect(screen.getByText(/prompts in this run/i)).toBeInTheDocument();
    const boxes = screen.getAllByRole('checkbox');
    expect(boxes.filter((b) => b.checked)).toHaveLength(5);
    expect(boxes[6]).toBeDisabled();

    fireEvent.click(boxes[0]); // free a slot
    fireEvent.click(boxes[6]);
    fireEvent.click(screen.getByRole('button', { name: /start free run/i }));
    await vi.waitFor(() => expect(onStart).toHaveBeenCalled());
    expect(onStart.mock.calls[0][0]).toMatchObject({ rounds: 1, promptIds: [2, 3, 4, 5, 7] });
  });

  it('stops a third engine from being picked', () => {
    renderModal({ defaultModels: ['OR: nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free', 'GROQ: openai/gpt-oss-120b'] });
    expect(screen.getByRole('button', { name: /gemini/i })).toBeDisabled();
  });

  it('blocks the run when no free runs are left', () => {
    renderModal({ trial: { ...TRIAL, runs_used: 2, runs_left: 0 } });
    expect(screen.getByText(/used all your free runs/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /start free run/i })).toBeDisabled();
  });

  it('drops the limits with own AI and Tavily keys', () => {
    renderModal({ prompts: prompts(7), byokKeys: { openrouter: 'k', tavily: 't' } });
    expect(screen.queryByText(/each run tracks up to/i)).not.toBeInTheDocument();
    expect(screen.getByLabelText(/rounds per prompt/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /start 7 runs/i })).toBeEnabled();
  });
});
