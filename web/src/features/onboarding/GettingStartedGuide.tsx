import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';

import { ApiError } from '../../api/client';
import { queryKeys } from '../../api/queryKeys';
import { servicesApi } from '../../api/runtime';
import { teamApi } from '../../api/runtime';
import type { Branch, CompanySummary } from '../../api/types';
import { ErrorBanner } from '../../components/ui/ErrorBanner';
import { Skeleton } from '../../components/ui/Skeleton';

type Props = {
  companyId: string;
  company: CompanySummary;
  branches: Branch[];
  access: {
    branches: boolean;
    services: boolean;
    workforce: boolean;
    bookings: boolean;
  };
};

export function GettingStartedGuide({ companyId, company, branches, access }: Props) {
  const servicesQuery = useQuery({
    queryKey: queryKeys.services(companyId, { active: true, page: 1 }),
    queryFn: () => servicesApi.list({ active: true, page: 1 }),
    enabled: Boolean(companyId && access.services),
  });
  const workersQuery = useQuery({
    queryKey: queryKeys.workers(companyId, { active: true, page: 1 }),
    queryFn: () => teamApi.workers.list({ active: true, page: 1 }),
    enabled: Boolean(companyId && access.workforce),
  });

  const activeWorker = workersQuery.data?.results[0];
  const hoursQuery = useQuery({
    queryKey: queryKeys.workingHours(companyId, activeWorker?.id ?? ''),
    queryFn: () => teamApi.workingHours.list({ worker: activeWorker?.id ?? '', page: 1 }),
    enabled: Boolean(companyId && access.workforce && activeWorker),
  });

  const failedQuery = [servicesQuery, workersQuery, hoursQuery].find((query) => query.isError);
  const loading =
    (access.services && servicesQuery.isPending)
    || (access.workforce && workersQuery.isPending)
    || Boolean(activeWorker && hoursQuery.isPending);

  const steps = [
    ...(access.branches
      ? [{
          title: 'Crea tu primera sucursal',
          description: 'Define el local donde atenderás y operarás tu agenda.',
          href: '/sucursales',
          complete: branches.some((branch) => branch.active),
        }]
      : []),
    ...(access.services
      ? [{
          title: 'Añade un servicio',
          description: 'Configura su duración y precio para abrir horas disponibles.',
          href: '/servicios',
          complete: (servicesQuery.data?.count ?? 0) > 0,
        }]
      : []),
    ...(access.workforce
      ? [{
          title: 'Configura equipo y horarios',
          description: 'Añade al menos una persona y define cuándo puede atender.',
          href: '/equipo',
          complete:
            (workersQuery.data?.count ?? 0) > 0
            && (hoursQuery.data?.count ?? 0) > 0,
        }]
      : []),
  ];
  const completedSteps = steps.filter((step) => step.complete).length;
  const ready = steps.length > 0 && completedSteps === steps.length;

  if (steps.length === 0) return null;

  function retry() {
    if (access.services) void servicesQuery.refetch();
    if (access.workforce) void workersQuery.refetch();
    if (activeWorker) void hoursQuery.refetch();
  }

  const queryError = failedQuery?.error;
  const errorMessage = queryError instanceof ApiError
    ? queryError.message
    : queryError
      ? 'No pudimos comprobar el avance de la configuración inicial.'
      : null;

  return (
    <section
      aria-labelledby="getting-started-title"
      className="mb-6 rounded-card border border-brand/25 bg-brand-soft/40 p-5"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="text-[11px] font-bold uppercase tracking-[0.16em] text-brand">
            Puesta en marcha
          </p>
          <h2 id="getting-started-title" className="mt-1 text-lg font-extrabold text-ink">
            {ready ? 'Tu empresa está lista para recibir reservas' : 'Completa la configuración inicial'}
          </h2>
          <p className="mt-1 text-sm text-muted">
            AGENDA está pensado para empresas de servicios que organizan agenda, equipo e inventario
            desde una o varias sucursales.
          </p>
        </div>
        {!loading && !errorMessage ? (
          <span className="rounded-full border border-line bg-panel px-3 py-1 text-xs font-semibold text-ink">
            {completedSteps} de {steps.length} pasos
          </span>
        ) : null}
      </div>

      {errorMessage ? (
        <div className="mt-4">
          <ErrorBanner message={errorMessage} onRetry={retry} />
        </div>
      ) : loading ? (
        <div className="mt-4">
          <Skeleton rows={2} />
        </div>
      ) : ready ? (
        <div className="mt-4 flex flex-wrap items-center gap-3 rounded-control border border-line bg-panel p-4">
          <p className="min-w-0 flex-1 text-sm text-ink">
            {access.bookings
              ? 'Comparte el enlace de reservas para que tus clientes puedan elegir un servicio y horario.'
              : 'La configuración disponible en tu plan está lista.'}
          </p>
          {access.bookings && company.booking_url ? (
            <a
              href={company.booking_url}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex min-h-10 items-center justify-center rounded-control bg-brand px-4 py-2 text-sm font-semibold text-brand-fg hover:brightness-95"
            >
              Probar enlace de reservas
            </a>
          ) : access.bookings ? (
            <Link
              to="/marca"
              className="inline-flex min-h-10 items-center justify-center rounded-control bg-brand px-4 py-2 text-sm font-semibold text-brand-fg hover:brightness-95"
            >
              Configurar enlace
            </Link>
          ) : null}
          {access.bookings ? (
            <Link
              to="/agenda"
              className="inline-flex min-h-10 items-center justify-center rounded-control border border-line px-4 py-2 text-sm font-semibold text-ink hover:bg-surface"
            >
              Abrir agenda
            </Link>
          ) : null}
        </div>
      ) : (
        <>
          <div
            className="mt-4 h-2 overflow-hidden rounded-full bg-panel"
            role="progressbar"
            aria-label="Progreso de puesta en marcha"
            aria-valuemin={0}
            aria-valuemax={steps.length}
            aria-valuenow={completedSteps}
          >
            <div
              className="h-full rounded-full bg-brand transition-[width]"
              style={{ width: `${(completedSteps / steps.length) * 100}%` }}
            />
          </div>
          <ol className="mt-4 grid gap-3 md:grid-cols-3">
            {steps.map((step, index) => (
              <li key={step.href} className="rounded-control border border-line bg-panel p-4">
                <p className="text-[11px] font-bold uppercase tracking-wide text-muted">
                  Paso {index + 1} {step.complete ? '· Listo' : ''}
                </p>
                <h3 className="mt-1 font-bold text-ink">{step.title}</h3>
                <p className="mt-1 text-sm leading-relaxed text-muted">{step.description}</p>
                {!step.complete ? (
                  <Link
                    to={step.href}
                    className="mt-3 inline-block text-sm font-semibold text-brand hover:underline"
                  >
                    Configurar →
                  </Link>
                ) : null}
              </li>
            ))}
          </ol>
        </>
      )}
    </section>
  );
}
