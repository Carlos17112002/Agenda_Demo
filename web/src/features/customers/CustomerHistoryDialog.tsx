import { useQuery } from '@tanstack/react-query';

import type { Customer } from '../../api/customers';
import { customersApi } from '../../api/runtime';
import { queryKeys } from '../../api/queryKeys';
import { useAuth } from '../../auth/AuthProvider';
import { Badge } from '../../components/ui/Badge';
import { Dialog } from '../../components/ui/Dialog';
import { EmptyState } from '../../components/ui/EmptyState';
import { ErrorBanner } from '../../components/ui/ErrorBanner';
import { Skeleton } from '../../components/ui/Skeleton';
import { formatDateTime } from '../../lib/dates';
import { CustomerSummary } from './CustomerSummary';

export function CustomerHistoryDialog({
  customer,
  onClose,
}: {
  customer: Customer | null;
  onClose: () => void;
}) {
  const { company, bootstrap } = useAuth();
  const query = useQuery({
    queryKey: queryKeys.customerHistory(company?.id ?? '', customer?.id ?? ''),
    queryFn: () => customersApi.history(customer!.id),
    enabled: Boolean(company && customer),
  });

  if (!customer) {
    // Se mantiene montado para que el Dialog pueda devolver el foco al cerrar.
    return (
      <Dialog open={false} onOpenChange={() => onClose()} title="Historial de reservas">
        <span />
      </Dialog>
    );
  }

  const timezoneFor = (branchId: string) =>
    bootstrap?.branches.find((branch) => branch.id === branchId)?.timezone ?? 'America/Santiago';

  const events = query.data?.events ?? [];

  return (
    <Dialog
      open
      onOpenChange={(next) => {
        if (!next) onClose();
      }}
      title={`Historial de ${customer.display_name}`}
      description="Reservas y ventas visibles según tus permisos en esta empresa."
      wide
    >
      {query.isPending ? <Skeleton rows={3} /> : null}
      {query.isError ? (
        <ErrorBanner
          message="No se pudo cargar el historial."
          onRetry={() => void query.refetch()}
        />
      ) : null}
      <CustomerSummary summary={query.data?.booking_summary} />
      {query.isSuccess && events.length === 0 ? (
        <EmptyState
          title="Sin actividad"
          description="Este cliente todavía no tiene reservas ni ventas visibles."
        />
      ) : null}
      {events.length > 0 ? (
        <>
          <ul className="divide-y divide-line">
            {events.map((event) => (
              <li
                key={`${event.kind}-${event.id}`}
                className="flex flex-wrap items-center justify-between gap-2 py-3"
              >
                <div>
                  <p className="text-sm font-medium text-ink">{event.title}</p>
                  <p className="text-xs text-muted">
                    {formatDateTime(event.occurred_at, timezoneFor(event.branch))} · {event.detail} · {event.branch_name}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <span className="text-xs font-medium text-muted">${Number(event.amount).toLocaleString('es-CL')}</span>
                  <Badge tone={event.status as 'scheduled' | 'confirmed' | 'completed' | 'canceled' | 'no_show'}>
                    {event.status_display}
                  </Badge>
                </div>
              </li>
            ))}
          </ul>
          <p className="mt-3 text-xs text-muted">
            Se muestran hasta 50 actividades recientes.
          </p>
        </>
      ) : null}
    </Dialog>
  );
}
