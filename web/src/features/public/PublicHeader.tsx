import { Link } from 'react-router-dom';

export function PublicHeader({ action }: { action?: { label: string; to: string } }) {
  return (
    <header className="mx-auto flex w-full max-w-6xl items-center justify-between px-6 py-6 print:hidden">
      <Link
        to="/precios"
        className="flex items-center gap-2 text-[10px] font-bold uppercase tracking-[0.2em] text-muted"
      >
        <span className="h-1 w-6 rounded-full bg-brand" aria-hidden="true" />
        AGENDA
      </Link>
      {action ? (
        <Link to={action.to} className="text-sm font-semibold text-ink hover:underline">
          {action.label}
        </Link>
      ) : null}
    </header>
  );
}
