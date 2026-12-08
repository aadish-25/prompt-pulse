import { describe, it, expect, beforeEach, vi } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import App from '../App';

describe('App Root Component', () => {
  beforeEach(() => {
    localStorage.clear();
    sessionStorage.clear();
    window.history.pushState({}, '', '/');
    vi.restoreAllMocks();
  });

  it('a stale token left from an earlier visit is cleared without a "session expired" message', async () => {
    localStorage.setItem('promptpulse_token', 'stale-token');
    vi.spyOn(global, 'fetch').mockResolvedValue({
      status: 401,
      ok: false,
      headers: new Headers({ 'content-type': 'application/json' }),
      json: async () => ({ detail: 'Invalid token' }),
    });

    render(<App />);
    expect(
      await screen.findByRole('heading', { name: /see what ai says about your brand/i, level: 1 })
    ).toBeInTheDocument();
    expect(screen.queryByText(/session expired/i)).not.toBeInTheDocument();
    expect(localStorage.getItem('promptpulse_token')).toBeNull();
  });

  it('renders public landing page by default when not logged in', async () => {
    render(<App />);

    // Should render the public hero headline
    expect(
      await screen.findByRole('heading', { name: /see what ai says about your brand/i, level: 1 })
    ).toBeInTheDocument();

    // Should render the interactive theme toggle button on the landing page
    const themeBtn = screen.getByRole('button', { name: /switch to dark mode/i });
    expect(themeBtn).toBeInTheDocument();

    // The free-trial CTA replaces the old shared demo
    expect(screen.getByRole('button', { name: /start free: 2 runs included/i })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /demo/i })).not.toBeInTheDocument();
  });

  it('navigates to login view when Login button is clicked', async () => {
    render(<App />);

    const loginNavBtn = await screen.findByRole('button', { name: /^log in$/i });
    fireEvent.click(loginNavBtn);

    // Should show login form
    expect(await screen.findByPlaceholderText(/enter your username/i)).toBeInTheDocument();
    expect(screen.getByPlaceholderText(/enter your password/i)).toBeInTheDocument();
  });

  it('navigates to registration view when Create account is clicked', async () => {
    render(<App />);

    const registerNavBtn = await screen.findByRole('button', { name: /create account/i });
    fireEvent.click(registerNavBtn);

    // Should show register form
    expect(await screen.findByPlaceholderText(/choose a username/i)).toBeInTheDocument();
    expect(screen.getByPlaceholderText(/you@company\.com/i)).toBeInTheDocument();
  });

  it('shows Forgot password as disabled until reset exists', async () => {
    render(<App />);

    fireEvent.click(await screen.findByRole('button', { name: /^log in$/i }));
    const forgotBtn = await screen.findByRole('button', { name: /forgot password\?/i });
    expect(forgotBtn).toBeDisabled();
    expect(forgotBtn).toHaveTextContent(/coming soon/i);
    fireEvent.click(forgotBtn);
    // Still on the login form.
    expect(screen.getByPlaceholderText(/enter your password/i)).toBeInTheDocument();
  });

  it('offers password reset when the server can send email', async () => {
    const calls = [];
    vi.spyOn(global, 'fetch').mockImplementation(async (url, init = {}) => {
      calls.push({ url: String(url), init });
      const body = String(url).endsWith('/config') ? { password_reset_enabled: true, email_enabled: true } : { message: 'ok' };
      return { status: 200, ok: true, headers: new Headers({ 'content-type': 'application/json' }), json: async () => body };
    });
    render(<App />);

    fireEvent.click(await screen.findByRole('button', { name: /^log in$/i }));
    const forgot = await screen.findByRole('button', { name: /^forgot password\?$/i });
    await waitFor(() => expect(forgot).toBeEnabled());
    fireEvent.click(forgot);
    fireEvent.change(await screen.findByPlaceholderText(/you@company\.com/i), { target: { value: 'me@example.com' } });
    fireEvent.click(screen.getByRole('button', { name: /send reset link/i }));
    expect(await screen.findByText(/we’ve sent it a link/i)).toBeInTheDocument();
    const sent = calls.find((c) => c.url.endsWith('/auth/password-reset'));
    expect(JSON.parse(sent.init.body)).toEqual({ email: 'me@example.com' });
    expect(window.location.pathname).toBe('/forgot-password');
  });

  it('sets a new password from the emailed link and signs in', async () => {
    window.history.pushState({}, '', '/reset-password?token=abc123');
    const calls = [];
    vi.spyOn(global, 'fetch').mockImplementation(async (url, init = {}) => {
      calls.push({ url: String(url), init });
      const u = String(url);
      let body = {};
      if (u.endsWith('/password-reset/confirm')) body = { access_token: 'new-token', user: { id: 3, username: 'me', is_admin: false } };
      else if (u.includes('/projects')) body = [];
      return { status: 200, ok: true, headers: new Headers({ 'content-type': 'application/json' }), json: async () => body };
    });
    render(<App />);

    fireEvent.change(await screen.findByPlaceholderText(/at least 8 characters/i), { target: { value: 'a-new-password' } });
    fireEvent.click(screen.getByRole('button', { name: /set password and log in/i }));
    await waitFor(() => expect(localStorage.getItem('promptpulse_token')).toBe('new-token'));
    const confirm = calls.find((c) => c.url.endsWith('/password-reset/confirm'));
    expect(JSON.parse(confirm.init.body)).toEqual({ token: 'abc123', new_password: 'a-new-password' });
  });
});
