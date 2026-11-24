import { describe, it, expect, beforeEach } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { ThemeProvider, useTheme } from '../context/ThemeContext';
import { ThemeToggle } from '../components/common/ThemeToggle';

function ThemeConsumer() {
  const { theme, isDark } = useTheme();
  return (
    <div>
      <span data-testid="theme-label">{theme}</span>
      <span data-testid="is-dark">{isDark ? 'true' : 'false'}</span>
      <ThemeToggle />
    </div>
  );
}

describe('ThemeToggle & ThemeContext', () => {
  beforeEach(() => {
    localStorage.clear();
    document.documentElement.dataset.theme = 'light';
    document.documentElement.classList.remove('dark');
  });

  it('renders with initial light theme and Moon icon', () => {
    render(
      <ThemeProvider>
        <ThemeConsumer />
      </ThemeProvider>
    );

    expect(screen.getByTestId('theme-label')).toHaveTextContent('light');
    expect(screen.getByTestId('is-dark')).toHaveTextContent('false');
    expect(screen.getByTestId('moon-icon')).toBeInTheDocument();
    expect(document.documentElement.dataset.theme).toBe('light');
    expect(document.documentElement.classList.contains('dark')).toBe(false);
  });

  it('toggles theme to dark when button is clicked', () => {
    render(
      <ThemeProvider>
        <ThemeConsumer />
      </ThemeProvider>
    );

    const toggleBtn = screen.getByRole('button', { name: /switch to dark mode/i });
    fireEvent.click(toggleBtn);

    expect(screen.getByTestId('theme-label')).toHaveTextContent('dark');
    expect(screen.getByTestId('is-dark')).toHaveTextContent('true');
    expect(screen.getByTestId('sun-icon')).toBeInTheDocument();
    expect(document.documentElement.dataset.theme).toBe('dark');
    expect(document.documentElement.classList.contains('dark')).toBe(true);
    expect(localStorage.getItem('pp_theme')).toBe('dark');
  });

  it('toggles back to light when clicked again', () => {
    render(
      <ThemeProvider>
        <ThemeConsumer />
      </ThemeProvider>
    );

    const toggleBtn = screen.getByRole('button', { name: /switch to dark mode/i });
    fireEvent.click(toggleBtn);

    const toggleBackBtn = screen.getByRole('button', { name: /switch to light mode/i });
    fireEvent.click(toggleBackBtn);

    expect(screen.getByTestId('theme-label')).toHaveTextContent('light');
    expect(screen.getByTestId('moon-icon')).toBeInTheDocument();
    expect(document.documentElement.dataset.theme).toBe('light');
    expect(document.documentElement.classList.contains('dark')).toBe(false);
    expect(localStorage.getItem('pp_theme')).toBe('light');
  });

  it('initializes from localStorage if saved preference exists', () => {
    localStorage.setItem('pp_theme', 'dark');

    render(
      <ThemeProvider>
        <ThemeConsumer />
      </ThemeProvider>
    );

    expect(screen.getByTestId('theme-label')).toHaveTextContent('dark');
    expect(document.documentElement.dataset.theme).toBe('dark');
    expect(document.documentElement.classList.contains('dark')).toBe(true);
  });

  it('supports the icon variant as used in TopBar', () => {
    render(
      <ThemeProvider>
        <ThemeToggle variant="icon" />
      </ThemeProvider>
    );

    const iconBtn = screen.getByRole('button', { name: /switch to dark mode/i });
    expect(iconBtn).toHaveClass('top-icon');
    expect(iconBtn).toHaveClass('theme-toggle');

    fireEvent.click(iconBtn);
    expect(screen.getByRole('button', { name: /switch to light mode/i })).toBeInTheDocument();
  });
});
