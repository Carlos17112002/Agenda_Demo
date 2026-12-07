import { Link } from 'react-router-dom';

import { useAuth } from '../../auth/AuthProvider';
import { Button } from './Button';

export type StatusPageKind =
  | 'payment-required'
  | 'limit-reached'
  | 'not-found'
  | 'forbidden'
  | 'error';

const COPY: Record<StatusPageKind, { status: string; title: string; description: string }> = {
  'payment-required': {
    status: '402 · Pago requerido',
    title: 'Hace falta un método de pago',
    description:
      'Registra una tarjeta para seguir usando los módulos de tu empresa. El cobro se procesa de forma segura.',
  },
  'limit-reached': {
    status: '402 · Límite del plan',
    title: 'Tu plan llegó a su límite',
    description:
      'No pudimos completar esta acción porque alcanzaste el límite de tu plan. Revisa el uso o cambia de plan.',
  },
  'not-found': {
    status: '404 · Página no encontrada',
    title: 'Esta página no está disponible',
    description:
      'Puede que el enlace haya cambiado o que la dirección esté escrita incorrectamente.',
  },
  forbidden: {
    status: '403 · Acceso restringido',
    title: 'No tienes acceso a esta sección',
    description:
      'Tu rol no permite abrir esta página. Puedes volver al panel y continuar con las secciones disponibles.',
  },
  error: {
    status: '500 · Error inesperado',
    title: 'Algo salió mal',
    description:
      'No pudimos cargar esta página. Inténtalo nuevamente; si el problema continúa, vuelve al panel.',
  },
};

export function StatusPage({
  kind,
  statusCode,
  description,
  actionTo,
  actionLabel,
  showAction = true,
  onRetry,
}: {
  kind: StatusPageKind;
  statusCode?: number;
  description?: string;
  actionTo?: string;
  actionLabel?: string;
  showAction?: boolean;
  onRetry?: () => void;
}) {
  const { company, status } = useAuth();
  const copy = COPY[kind];
  const statusLabel = statusCode
    ? `${statusCode} · ${copy.status.split('·').slice(1).join('·').trim()}`
    : copy.status;
  const defaultDestination =
    status === 'saasAdmin'
      ? '/saas'
      : status === 'ready'
        ? '/'
        : status === 'choosingCompany'
          ? '/empresa'
          : '/precios';
  const destination =
    actionTo ??
    (kind === 'payment-required'
      ? '/facturacion'
      : kind === 'limit-reached'
        ? '/facturacion'
        : defaultDestination);
  const primaryLabel =
    actionLabel ??
    (kind === 'payment-required' || kind === 'limit-reached'
      ? 'Revisar facturación'
      : status === 'ready'
        ? 'Volver al panel'
        : status === 'saasAdmin'
          ? 'Ir al panel SaaS'
          : status === 'choosingCompany'
            ? 'Elegir empresa'
            : 'Ver planes');

  return (
    <main className="grid min-h-screen place-items-center bg-surface px-4 py-10">
      <section className="w-full max-w-2xl overflow-hidden rounded-card border border-line bg-panel shadow-card">
        <div className="border-b border-line px-6 py-5 sm:px-8">
          <div className="flex items-center gap-3">
            {company?.logo_url ? (
              <img
                src={company.logo_url}
                alt=""
                className="h-10 w-10 rounded-control border border-line object-contain p-1"
              />
            ) : (
              <span className="grid h-10 w-10 place-items-center rounded-control bg-brand text-base font-extrabold text-brand-fg">
                {(company?.display_name || company?.name || 'A').slice(0, 1)}
              </span>
            )}
            <div className="min-w-0">
              <p className="text-[10px] font-bold uppercase tracking-[0.2em] text-muted">
                AGENDA
              </p>
              <p className="truncate text-sm font-semibold text-ink">
                {company?.display_name || company?.name || 'Gestión para tu negocio'}
              </p>
            </div>
          </div>
        </div>

        <div className="px-6 py-10 text-center sm:px-12 sm:py-14">
          <span className="inline-flex rounded-full border border-brand/20 bg-brand-soft px-4 py-1.5 text-xs font-bold tracking-wide text-brand">
            {statusLabel}
          </span>
          <h1 className="mt-5 text-2xl font-extrabold tracking-tight text-ink sm:text-3xl">
            {copy.title}
          </h1>
          <p className="mx-auto mt-3 max-w-lg text-sm leading-6 text-muted">
            {description ?? copy.description}
          </p>

          <div className="mt-7 flex flex-wrap justify-center gap-3">
            {showAction ? (
              <Link
                to={destination}
                className="inline-flex items-center justify-center rounded-control bg-brand px-5 py-2.5 text-sm font-semibold text-brand-fg shadow-raised transition hover:-translate-y-0.5 hover:brightness-110 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand focus-visible:ring-offset-2"
              >
                {primaryLabel}
              </Link>
            ) : null}
            {onRetry ? (
              <Button variant="secondary" onClick={onRetry}>
                Intentar de nuevo
              </Button>
            ) : null}
          </div>
        </div>
      </section>
    </main>
  );
}
