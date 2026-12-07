import { Link } from 'react-router-dom';

import { useConsent } from '../../consent/ConsentProvider';

export function PublicFooter() {
  const { openPreferences } = useConsent();
  return (
    <footer className="mt-16 border-t border-line/70 py-8 print:hidden">
      <div className="mx-auto flex max-w-6xl flex-col gap-3 px-6 text-xs text-muted sm:flex-row sm:items-center sm:justify-between">
        <p>© {new Date().getFullYear()} AGENDA · Hecho en Chile</p>
        <nav aria-label="Legal" className="flex flex-wrap gap-4">
          <Link to="/legal/terminos" className="hover:text-ink">
            Términos
          </Link>
          <Link to="/legal/privacidad" className="hover:text-ink">
            Privacidad
          </Link>
          <Link to="/legal/cookies" className="hover:text-ink">
            Cookies
          </Link>
          <Link to="/legal/reembolsos" className="hover:text-ink">
            Reembolsos
          </Link>
          <button type="button" onClick={openPreferences} className="hover:text-ink">
            Preferencias de cookies
          </button>
        </nav>
      </div>
    </footer>
  );
}
