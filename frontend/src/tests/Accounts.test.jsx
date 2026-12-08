import { describe, it, expect, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import { SettingsPage } from '../pages/SettingsPage';
import { engineAvailability, pickUsableModel, PROVIDER_PRESETS, usesOwnKeys } from '../constants/providers';
import { toDate } from '../utils/formatters';

const preset = (id) => PROVIDER_PRESETS.find((p) => p.id === id);
const TRIAL = { is_unlimited: false, trial_models: ['OR: openai/gpt-4o-mini', 'GROQ: llama-3.3-70b-versatile'] };

describe('engines with your own keys', () => {
  it('counts as own keys only with a search key and an AI key', () => {
    expect(usesOwnKeys({ groq: true })).toBe(false);
    expect(usesOwnKeys({ tavily: true })).toBe(false);
    expect(usesOwnKeys({ groq: true, tavily: true })).toBe(true);
  });

  it('offers only the engines your keys cover, not trial engines', () => {
    const keys = { groq: true, tavily: true };
    expect(engineAvailability(preset('llama'), [], keys, TRIAL)).toMatchObject({ available: true, reason: 'Your key' });
    expect(engineAvailability(preset('openai'), [], keys, TRIAL)).toMatchObject({ available: false, locked: true });
    expect(pickUsableModel(['OR: openai/gpt-4o-mini', 'GROQ: llama-3.3-70b-versatile'], TRIAL, keys)).toBe('GROQ: llama-3.3-70b-versatile');
  });

  it('with only an AI key, its engines join the trial engines', () => {
    const keys = { gemini: true };
    expect(engineAvailability(preset('gemini'), [], keys, TRIAL).available).toBe(true);
    expect(engineAvailability(preset('openai'), [], keys, TRIAL)).toMatchObject({ available: true, freeTrial: true });
  });
});

describe('schedule controls', () => {
  const base = {
    project: { id: 1, brand_name: 'Acme', domain: [], aliases: [], competitors: [] },
    projectConfig: { models: ['GROQ: llama-3.3-70b-versatile'], frequency: 'manual', scheduleTime: '09:00', brandContext: {} },
    supportedModels: [],
    trial: TRIAL,
    onSaveConfig: vi.fn(),
    onEditProject: vi.fn(),
    onDeleteProject: vi.fn(),
  };

  it('are locked, with the reason, until a search key and an AI key are saved', () => {
    render(<SettingsPage {...base} byokKeys={{ groq: true }} serverConfig={{ key_storage_enabled: true }} />);
    expect(screen.getByLabelText(/automatic runs/i)).toBeDisabled();
    expect(screen.getByText(/save a tavily key/i)).toBeInTheDocument();
  });

  it('open up with saved keys', () => {
    render(<SettingsPage {...base} byokKeys={{ groq: true, tavily: true }} serverConfig={{ key_storage_enabled: true, schedules_running: true }} />);
    expect(screen.getByLabelText(/automatic runs/i)).toBeEnabled();
  });

  it('explain when the server cannot store keys', () => {
    render(<SettingsPage {...base} byokKeys={{ groq: true, tavily: true }} serverConfig={{ key_storage_enabled: false }} />);
    expect(screen.getByText(/isn’t set up to store them/i)).toBeInTheDocument();
  });

  it('show why the last scheduled run was skipped', () => {
    render(
      <SettingsPage
        {...base}
        projectConfig={{ ...base.projectConfig, frequency: 'daily', scheduleStatus: 'No saved Tavily key.' }}
        byokKeys={{ groq: true }}
        serverConfig={{ key_storage_enabled: true, schedules_running: true }}
      />
    );
    // Still switchable off even though keys are missing.
    expect(screen.getByLabelText(/automatic runs/i)).toBeEnabled();
    expect(screen.getByText(/last scheduled run skipped: no saved tavily key/i)).toBeInTheDocument();
  });

  it('let the admin schedule on server keys', () => {
    render(<SettingsPage {...base} isAdmin byokKeys={{}} serverConfig={{ key_storage_enabled: false, schedules_running: true }} />);
    expect(screen.getByLabelText(/automatic runs/i)).toBeEnabled();
  });
});

describe('API times', () => {
  it('reads zone-less timestamps as UTC', () => {
    expect(toDate('2026-12-08T09:00:00').toISOString()).toBe('2026-12-08T09:00:00.000Z');
    expect(toDate('2026-12-08T09:00:00.123456').getTime()).toBe(Date.UTC(2026, 11, 8, 9, 0, 0, 123));
    expect(toDate('2026-12-08T09:00:00+05:30').toISOString()).toBe('2026-12-08T03:30:00.000Z');
    expect(toDate('2026-12-08T09:00:00Z').toISOString()).toBe('2026-12-08T09:00:00.000Z');
  });
});
