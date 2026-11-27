import { Button } from '../components/ui/Button';

export function CookieBanner({
  onAcceptAll,
  onRejectOptional,
  onOpenPreferences,
}: {
  onAcceptAll: () => void;
  onRejectOptional: () => void;
  onOpenPreferences: () => void;
}) {
  return (
    <section
      aria-label="Preferencias de cookies"
      className="fixed inset-x-0 bottom-0 z-30 border-t border-line bg-panel/95 px-4 py-4 shadow-card backdrop-blur"
    >
      <div className="mx-auto flex max-w-5xl flex-col gap-3 sm:flex-row sm:items-center">
        <p className="flex-1 text-sm leading-relaxed text-muted">
          Usamos cookies necesarias para tu sesión y, si aceptas, preferencias
          como el tema. Sin publicidad ni seguimiento.
        </p>
        <div className="flex flex-wrap gap-2">
          <Button variant="ghost" onClick={onOpenPreferences}>Preferencias</Button>
          <Button variant="secondary" onClick={onRejectOptional}>Solo necesarias</Button>
          <Button onClick={onAcceptAll}>Aceptar todas</Button>
        </div>
      </div>
    </section>
  );
}
