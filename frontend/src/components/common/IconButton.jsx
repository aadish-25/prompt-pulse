import { cx } from '../../utils/formatters';

export function IconButton({
  icon: Icon,
  label,
  onClick,
  className = '',
  disabled = false,
  ...props
}) {
  return (
    <button
      type="button"
      className={cx('icon-button', className)}
      onClick={onClick}
      aria-label={label}
      title={label}
      disabled={disabled}
      {...props}
    >
      <Icon size={17} strokeWidth={1.8} />
    </button>
  );
}

export default IconButton;
