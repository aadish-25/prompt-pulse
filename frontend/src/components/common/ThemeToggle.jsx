import { Sun, Moon } from 'lucide-react';
import { useTheme } from '../../context/ThemeContext';
import { cx } from '../../utils/formatters';

export function ThemeToggle({ variant = 'pill', className = '' }) {
  const { theme, toggleTheme, isDark } = useTheme();

  if (variant === 'icon') {
    return (
      <button
        type="button"
        className={cx('top-icon theme-toggle', className)}
        onClick={toggleTheme}
        aria-label={`Switch to ${isDark ? 'light' : 'dark'} mode`}
        title={`Switch to ${isDark ? 'light' : 'dark'} mode`}
      >
        {isDark ? <Sun size={17} data-testid="sun-icon" /> : <Moon size={17} data-testid="moon-icon" />}
      </button>
    );
  }

  return (
    <button
      type="button"
      className={cx('public-theme', className)}
      onClick={toggleTheme}
      aria-label={`Switch to ${isDark ? 'light' : 'dark'} mode`}
      title={`Switch to ${isDark ? 'light' : 'dark'} mode`}
    >
      {isDark ? <Sun size={15} data-testid="sun-icon" /> : <Moon size={15} data-testid="moon-icon" />}
      <span>{isDark ? 'Light mode' : 'Dark mode'}</span>
    </button>
  );
}

export default ThemeToggle;
