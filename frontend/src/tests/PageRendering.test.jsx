import { describe, it, expect, vi } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { OverviewPage } from '../pages/OverviewPage';
import { PromptsPage } from '../pages/PromptsPage';
import { DiagnosticsPage } from '../pages/DiagnosticsPage';
import { NotificationsPage } from '../pages/NotificationsPage';
import { ProfilePage } from '../pages/ProfilePage';

describe('Page rendering and role guarding', () => {
  it('renders the Overview from per-engine performance', async () => {
    const perf = {
      days: 30,
      answers: 4,
      mentioned: 3,
      engines: [
        { model: 'OR: nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free', answers: 2, mentioned: 2, own_cited: 1, positive: 2, neutral: 0, negative: 0 },
        { model: 'OR: perplexity/sonar', answers: 2, mentioned: 1, own_cited: 0, positive: 0, neutral: 1, negative: 0 },
      ],
      trend: [{ date: '2026-12-01', answers: 4, mentioned: 3, engines: { 'OR: nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free': { answers: 2, mentioned: 2 }, 'OR: perplexity/sonar': { answers: 2, mentioned: 1 } } }],
      prompts: [{ prompt_id: 1, text: 'Top AI tools', answers: 4, mentioned: 3, engines: { 'OR: nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free': { answers: 2, mentioned: 2 } } }],
    };
    vi.spyOn(global, 'fetch').mockImplementation(async () => ({
      status: 200,
      ok: true,
      headers: new Headers({ 'content-type': 'application/json' }),
      json: async () => perf,
    }));

    render(
      <OverviewPage
        project={{ id: 9, brand_name: 'Acme AI', domain: ['acme.ai'] }}
        summary={{ own_domain_citation_percentage: 42 }}
        prompts={[{ id: 1, text: 'Top AI tools', active: true }]}
        dataVersion={1}
        citations={[{ domain: 'acme.ai', retrieved: 10, cited: 5 }]}
        onRun={vi.fn()}
        onNavigate={vi.fn()}
      />
    );

    expect((await screen.findAllByText('75%')).length).toBeGreaterThan(0);
    expect(screen.getByText('100% mention rate')).toBeInTheDocument();
    expect(screen.getAllByText('ChatGPT').length).toBeGreaterThan(0);
    expect(screen.getAllByText('Perplexity').length).toBeGreaterThan(0);
    expect(screen.getByRole('img', { name: /mention rate by day for 2 engines/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Top AI tools' })).toBeInTheDocument();
    const urls = global.fetch.mock.calls.map((c) => String(c[0]));
    expect(urls.some((u) => u.includes('/projects/9/engine-performance'))).toBe(true);
    vi.restoreAllMocks();
  });

  it('filters prompts by the search text', () => {
    const prompts = [
      { id: 1, text: 'best travel headphones', active: true },
      { id: 2, text: 'cheap earbuds for gym', active: true },
    ];
    const { rerender } = render(<PromptsPage prompts={prompts} search="" setSearch={vi.fn()} />);
    expect(screen.getByText('cheap earbuds for gym')).toBeInTheDocument();

    rerender(<PromptsPage prompts={prompts} search="travel" setSearch={vi.fn()} />);
    expect(screen.getByText('best travel headphones')).toBeInTheDocument();
    expect(screen.queryByText('cheap earbuds for gym')).not.toBeInTheDocument();
  });

  it('restricts DiagnosticsPage for non-admin users', () => {
    render(<DiagnosticsPage profile={{ username: 'regular_user', is_admin: false }} cacheStats={{ hits: 10 }} onRefresh={vi.fn()} />);

    expect(screen.getByText('Administrators only')).toBeInTheDocument();
    expect(screen.queryByText('hits')).not.toBeInTheDocument();
  });

  it('shows only real readings on the Admin page, including a failed health check', async () => {
    vi.spyOn(global, 'fetch').mockImplementation(async () => ({
      status: 200,
      ok: true,
      headers: new Headers({ 'content-type': 'application/json' }),
      json: async () => ({
        page: 1,
        size: 25,
        total: 1,
        pages: 1,
        items: [{ id: 1, username: 'alice', email: 'a@x.com', role: 'user', created_at: '2026-12-01T10:00:00', trial_runs_used: 2, projects: 1, answers: 14, saved_keys: ['groq'] }],
      }),
    }));
    const usage = {
      users: {
        total: 2,
        new_7d: 1,
        trial_runs_used: 3,
      },
      answers: { '24h': { done: 4, failed: 1, queued: 0, running: 0, other: 0, total: 5 }, '7d': {}, '30d': {} },
      answers_by_engine_30d: { 'GROQ: openai/gpt-oss-120b': 14 },
      cycles_running: 0,
      system: {
        queue_mode: 'qstash',
        cron: { last_tick_at: null },
        email: false,
        key_storage: true,
        trial: { runs: 2, prompts_per_run: 5, engines: [] },
        keys: { server: { openrouter: true }, trial: { openrouter: false } },
      },
    };
    render(<DiagnosticsPage profile={{ username: 'admin', is_admin: true }} usage={usage} cacheStats={{ hits: 45, misses: 5 }} apiHealth={{ status: 'error' }} onRefresh={vi.fn()} />);

    expect(screen.getByText('error')).toBeInTheDocument();
    expect(screen.queryByText(/healthy|online/i)).not.toBeInTheDocument();
    expect(screen.getByText('hits')).toBeInTheDocument();
    expect(screen.getByText('Never ran')).toBeInTheDocument(); // the scheduler has never checked in
    expect(screen.getByText('Upstash QStash')).toBeInTheDocument();
    expect(screen.getByText(/no engines \(no trial keys set\)/)).toBeInTheDocument();
    expect(screen.getByText(/4 done, 1 failed/)).toBeInTheDocument();
    // Accounts come a page at a time from /admin/users.
    expect(await screen.findByText('alice')).toBeInTheDocument();
    expect(global.fetch.mock.calls.some((c) => String(c[0]).includes('/admin/users?page=1&size=25'))).toBe(true);
    vi.restoreAllMocks();
  });

  it('renders NotificationsPage items and actions', () => {
    const onRead = vi.fn();
    render(
      <NotificationsPage
        items={[{ id: 7, title: 'Tracking cycle finished', message: 'Completed 5 runs', read: false, created_at: new Date().toISOString() }]}
        onRead={onRead}
        onReadAll={vi.fn()}
        onDismiss={vi.fn()}
      />
    );

    expect(screen.getByText('Tracking cycle finished')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /^mark read$/i }));
    expect(onRead).toHaveBeenCalledWith(7);
  });

  it('locks the admin’s username and password, which are set on the server', () => {
    render(
      <ProfilePage
        profile={{ id: 1, username: 'admin', email: 'admin@promptpulse.local', is_admin: true }}
        onSaveProfile={vi.fn()}
        onChangePassword={vi.fn()}
      />
    );

    const note = screen.getByTestId('locked-profile-note');
    expect(note).toHaveTextContent(/ADMIN_USERNAME/);
    expect(note).toHaveTextContent(/ADMIN_PASSWORD/);
    expect(screen.getByRole('button', { name: /update password/i })).toBeDisabled();
    expect(screen.getByDisplayValue('admin')).toBeDisabled();
  });

  it('lets database users save their profile and change password', async () => {
    const onSaveProfile = vi.fn().mockResolvedValue(true);
    const onChangePassword = vi.fn().mockResolvedValue(true);
    render(
      <ProfilePage
        profile={{ id: 42, username: 'regular_user', email: 'user@example.com' }}
        onSaveProfile={onSaveProfile}
        onChangePassword={onChangePassword}
      />
    );

    expect(screen.queryByTestId('locked-profile-note')).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /save profile/i }));
    await waitFor(() => expect(onSaveProfile).toHaveBeenCalledWith({ username: 'regular_user', email: 'user@example.com', avatar_url: null }));

    const passwordBtn = screen.getByRole('button', { name: /update password/i });
    expect(passwordBtn).toBeDisabled();
    fireEvent.change(screen.getByLabelText(/current password/i), { target: { value: 'oldpassword' } });
    fireEvent.change(screen.getByLabelText(/new password/i), { target: { value: 'newpassword123' } });
    fireEvent.click(passwordBtn);
    await waitFor(() => expect(onChangePassword).toHaveBeenCalledWith({ current_password: 'oldpassword', new_password: 'newpassword123' }));
  });

  it('keeps keys in this tab when the server can’t store them', () => {
    const applyMemoryKeys = vi.fn();
    render(<ProfilePage profile={{ id: 1, username: 'u', email: 'u@x.com' }} keys={{ storageEnabled: false, byokKeys: {}, applyMemoryKeys }} onSaveProfile={vi.fn()} onChangePassword={vi.fn()} />);
    fireEvent.change(screen.getByLabelText(/openrouter/i), { target: { value: 'sk-or-123' } });
    fireEvent.click(screen.getByRole('button', { name: /use these keys/i }));
    expect(applyMemoryKeys).toHaveBeenCalledWith(expect.objectContaining({ openrouter: 'sk-or-123' }));
  });

  it('saves keys to the account, showing only the last 4 characters', async () => {
    const saveKey = vi.fn().mockResolvedValue(undefined);
    const removeKey = vi.fn().mockResolvedValue(undefined);
    render(
      <ProfilePage
        profile={{ id: 1, username: 'u', email: 'u@x.com' }}
        keys={{ storageEnabled: true, savedKeys: [{ provider: 'tavily', last4: 'abcd' }], byokKeys: { tavily: true }, saveKey, removeKey }}
        onSaveProfile={vi.fn()}
        onChangePassword={vi.fn()}
      />
    );
    expect(screen.getByText('•••• abcd')).toBeInTheDocument();
    const groq = screen.getByLabelText(/groq key/i);
    fireEvent.change(groq, { target: { value: 'gsk_123' } });
    fireEvent.click(groq.closest('form').querySelector('button[type="submit"]'));
    await waitFor(() => expect(saveKey).toHaveBeenCalledWith('groq', 'gsk_123'));
    fireEvent.click(screen.getByRole('button', { name: /remove/i }));
    await waitFor(() => expect(removeKey).toHaveBeenCalledWith('tavily'));
  });
});
