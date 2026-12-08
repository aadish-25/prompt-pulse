import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { ProfilePage } from '../pages/ProfilePage';

const json = (body) => ({ status: 200, ok: true, headers: new Headers({ 'content-type': 'application/json' }), json: async () => body });
const PREFS = { web_enabled: true, batch_complete: true, batch_failed: true, email_enabled: true };

describe('Notification settings', () => {
  afterEach(() => vi.restoreAllMocks());

  it('saves a toggle and locks the others when in-app alerts are off; email is coming soon', async () => {
    const fetch = vi.spyOn(global, 'fetch').mockImplementation(async (url, opts = {}) =>
      json(opts.method === 'PUT' ? { ...PREFS, ...JSON.parse(opts.body) } : PREFS)
    );
    render(<ProfilePage profile={{ username: 'sam' }} onSaveProfile={vi.fn()} onChangePassword={vi.fn()} onSaveKeys={vi.fn()} />);

    const finished = await screen.findByRole('switch', { name: 'Tracking cycle finished' });
    expect(finished).toHaveAttribute('aria-checked', 'true');
    expect(screen.getByRole('switch', { name: /email \(coming soon\)/i })).toBeDisabled();

    fireEvent.click(screen.getByRole('switch', { name: 'In-app alerts' }));
    await waitFor(() => expect(screen.getByRole('switch', { name: 'Tracking cycle finished' })).toBeDisabled());
    const put = fetch.mock.calls.find(([, o]) => o?.method === 'PUT');
    expect(JSON.parse(put[1].body)).toEqual({ web_enabled: false });
  });
});
