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

  it('renders public landing page by default when not logged in', async () => {
    render(<App />);

    // Should render the public hero headline
    expect(
      await screen.findByRole('heading', { name: /be the brand/i, level: 1 })
    ).toBeInTheDocument();

    // Should render the interactive theme toggle button on the landing page
    const themeBtn = screen.getByRole('button', { name: /switch to dark mode/i });
    expect(themeBtn).toBeInTheDocument();

    // Should render Explore the demo and Create account CTAs
    expect(screen.getByRole('button', { name: /explore the demo/i })).toBeInTheDocument();
  });

  it('navigates to login view when Login button is clicked', async () => {
    render(<App />);

    const loginNavBtn = await screen.findByRole('button', { name: /^login$/i });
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

    const loginNavBtn = await screen.findByRole('button', { name: /^login$/i });
    fireEvent.click(loginNavBtn);

    const forgotBtn = await screen.findByRole('button', { name: /forgot password\?/i });
    fireEvent.click(forgotBtn);

    // Should show reset form with clean user copy (no developer apology)
    expect(
      screen.getByText(/enter the email associated with your account/i)
    ).toBeInTheDocument();
    expect(
      screen.queryByText(/the reset flow will activate when the backend endpoint is available/i)
    ).not.toBeInTheDocument();
  });
});
