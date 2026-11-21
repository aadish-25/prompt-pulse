import { cx } from '../../utils/formatters';

export function Button({
  children,
  icon: Icon,
  variant = 'primary',
  size = '',
  onClick,
  disabled = false,
  type = 'button',
  className = '',
  ...props
}) {
  return (
    <button
      type={type}
      className={cx('button', `button-${variant}`, size && `button-${size}`, className)}
      onClick={onClick}
      disabled={disabled}
      {...props}
    >
      {Icon && <Icon size={16} strokeWidth={1.9} />}
      {children}
    </button>
  );
}

export default Button;
