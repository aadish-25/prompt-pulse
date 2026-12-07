import { Moon, Sun } from 'lucide-react';
import { useTheme } from '../../context/ThemeContext';
import { cx } from '../../utils/formatters';

export function ThemeToggle({ variant = 'pill', className }) {
  const { toggleTheme, isDark } = useTheme();
  const label = `Switch to ${isDark ? 'light' : 'dark'} mode`;
  const Icon = isDark ? Sun : Moon;
  const icon = <Icon size={16} data-testid={isDark ? 'sun-icon' : 'moon-icon'} aria-hidden />;

  if (variant === 'icon') {
    return (
      <button type="button" className={cx('icon-btn', className)} onClick={toggleTheme} aria-label={label} title={label}>
        {icon}
      </button>
    );
  }
  return (
    <button type="button" className={cx('btn btn-ghost btn-sm', className)} onClick={toggleTheme} aria-label={label} title={label}>
      {icon}
      <span>{isDark ? 'Light' : 'Dark'}</span>
    </button>
  );
}

export default ThemeToggle;
