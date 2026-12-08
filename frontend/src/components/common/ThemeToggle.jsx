import { Moon, Sun } from 'lucide-react';
import { useTheme } from '../../context/ThemeContext';
import { cx } from '../../utils/formatters';

/** Sun or moon button that switches between light and dark. */
export function ThemeToggle({ className }) {
  const { toggleTheme, isDark } = useTheme();
  const label = `Switch to ${isDark ? 'light' : 'dark'} mode`;
  const Icon = isDark ? Sun : Moon;
  return (
    <button type="button" className={cx('icon-btn', className)} onClick={toggleTheme} aria-label={label} title={label}>
      <Icon size={16} data-testid={isDark ? 'sun-icon' : 'moon-icon'} aria-hidden />
    </button>
  );
}

export default ThemeToggle;
