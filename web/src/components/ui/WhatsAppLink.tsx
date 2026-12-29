import type { AnchorHTMLAttributes } from 'react';

/** Link with the look of a secondary button; opens WhatsApp in another tab. */
export function WhatsAppLink({
  className = '',
  children,
  ...props
}: AnchorHTMLAttributes<HTMLAnchorElement> & { href: string }) {
  return (
    <a
      {...props}
      target="_blank"
      rel="noopener noreferrer"
      className={`inline-flex items-center justify-center gap-2 rounded-control border border-line bg-panel px-4 py-2.5 text-sm font-semibold text-ink transition duration-150 ease-out hover:-translate-y-0.5 hover:border-brand focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand focus-visible:ring-offset-2 focus-visible:ring-offset-surface ${className}`}
    >
      {children}
    </a>
  );
}
