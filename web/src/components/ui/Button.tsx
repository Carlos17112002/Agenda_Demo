import type { ButtonHTMLAttributes } from 'react';

type Variant = 'primary' | 'secondary' | 'ghost' | 'danger';

const base =
  'inline-flex items-center justify-center gap-2 rounded-control px-4 py-2.5 text-sm font-semibold transition duration-150 ease-out focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand focus-visible:ring-offset-2 focus-visible:ring-offset-surface active:translate-y-px disabled:pointer-events-none disabled:opacity-50';

const styles: Record<Variant, string> = {
  primary: 'bg-brand text-brand-fg shadow-raised hover:-translate-y-0.5 hover:brightness-110',
  secondary:
    'border border-line bg-panel text-ink hover:-translate-y-0.5 hover:border-brand hover:text-ink',
  ghost: 'text-muted hover:bg-surface hover:text-ink',
  danger: 'bg-danger text-white shadow-raised hover:-translate-y-0.5 hover:brightness-105',
};

type Props = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: Variant;
  loading?: boolean;
  loadingLabel?: string;
};

export function Button({
  variant = 'primary',
  loading = false,
  loadingLabel = 'Procesando…',
  className = '',
  disabled,
  children,
  ...props
}: Props) {
  return (
    <button
      {...props}
      disabled={disabled || loading}
      className={`${base} ${styles[variant]} ${className}`}
    >
      {loading ? loadingLabel : children}
    </button>
  );
}
