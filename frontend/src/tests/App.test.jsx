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

    // Should render Explore the demo and Create account CTAs
    expect(screen.getByRole('button', { name: /explore the demo/i })).toBeInTheDocument();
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

  it('navigates to reset view and shows user-friendly recovery copy', async () => {
    render(<App />);

    const loginNavBtn = await screen.findByRole('button', { name: /^log in$/i });
    fireEvent.click(loginNavBtn);

    const forgotBtn = await screen.findByRole('button', { name: /forgot password\?/i });
    fireEvent.click(forgotBtn);

    // The reset view is honest that email reset doesn't exist, and offers real ways forward.
    expect(screen.getByText(/email password reset isn.t available yet/i)).toBeInTheDocument();
    expect(screen.queryByText(/we sent|check your inbox/i)).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: /back to log in/i })).toBeInTheDocument();
  });
});
