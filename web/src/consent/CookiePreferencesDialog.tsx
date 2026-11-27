import { useEffect, useState } from 'react';

import { Button } from '../components/ui/Button';
import { Dialog } from '../components/ui/Dialog';
import { useConsent } from './ConsentProvider';

export function CookiePreferencesDialog() {
  const {
    consent, preferencesOpen, preferencesAllowed, closePreferences,
    savePreferences, acceptAll, rejectOptional,
  } = useConsent();
  const [preferences, setPreferences] = useState(preferencesAllowed);

  useEffect(() => {
    if (preferencesOpen) setPreferences(preferencesAllowed);
  }, [preferencesAllowed, preferencesOpen]);

  return (
    <Dialog
      open={preferencesOpen}
      onOpenChange={(open) => { if (!open) closePreferences(); }}
      title="Preferencias de cookies"
      description="Elige qué cookies opcionales permites. Las necesarias no se pueden desactivar."
      footer={
        <>
          <Button variant="ghost" onClick={rejectOptional}>Solo necesarias</Button>
          <Button variant="secondary" onClick={acceptAll}>Aceptar todas</Button>
          <Button onClick={() => savePreferences(preferences)}>Guardar preferencias</Button>
        </>
      }
    >
      <div className="space-y-4 text-sm">
        <div className="rounded-control border border-line p-4">
          <p className="font-semibold text-ink">Necesarias</p>
          <p className="mt-1 text-muted">
            Mantienen tu sesión, tu empresa y tus preferencias de cookies.
            Siempre activas.
          </p>
        </div>
        <div className="rounded-control border border-line p-4">
          <label
            htmlFor="cookie-preferences"
            className="flex items-start gap-3 font-semibold text-ink"
          >
            <input
              id="cookie-preferences"
              type="checkbox"
              className="mt-1 h-4 w-4 accent-[var(--brand-primary)]"
              checked={preferences}
              onChange={(event) => setPreferences(event.target.checked)}
            />
            <span>Preferencias</span>
          </label>
          <p className="mt-1 pl-7 text-muted">
            Recuerda tu tema elegido. Si lo desactivas, se usa el tema de la
            empresa en cada visita.
          </p>
        </div>
        <p className="text-xs text-muted">
          Versión {consent?.version ?? '1.0'} · vigente desde 2026-11-27 ·{' '}
          <a href="/legal/cookies" className="font-semibold text-brand hover:underline">
            Política de cookies
          </a>
        </p>
      </div>
    </Dialog>
  );
}
