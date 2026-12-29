import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';

import { queryKeys } from '../../api/queryKeys';
import { customersApi } from '../../api/runtime';
import { useAuth } from '../../auth/AuthProvider';
import { EmptyState } from '../../components/ui/EmptyState';
import { ErrorBanner } from '../../components/ui/ErrorBanner';
import { Field, Select } from '../../components/ui/Field';
import { Pagination } from '../../components/ui/Pagination';
import { Skeleton } from '../../components/ui/Skeleton';

const PERIODS = [
  { days: 30, label: 'Últimos 30 días' },
  { days: 90, label: 'Últimos 3 meses' },
  { days: 180, label: 'Últimos 6 meses' },
  { days: 365, label: 'Último año' },
];

export function FrequentTab() {
  const { company, bootstrap } = useAuth();
  const [days, setDays] = useState(90);
  const [page, setPage] = useState(1);
  const params = { days, page };
  const query = useQuery({
    queryKey: queryKeys.frequentCustomers(company?.id ?? '', params),
    queryFn: () => customersApi.frequent(params),
    enabled: Boolean(company),
  });
  const customers = query.data?.results ?? [];
  const formatDay = (value: string) =>
    new Intl.DateTimeFormat('es-CL', {
      timeZone: bootstrap?.branches[0]?.timezone ?? 'America/Santiago',
      day: 'numeric',
      month: 'short',
      year: 'numeric',
    }).format(new Date(value));

  return (
    <>
      <p className="mb-4 text-sm text-muted">
        Clientes con 3 o más visitas en el período. No cuentan las citas canceladas ni las ausencias.
      </p>
      <div className="mb-4 sm:w-56">
        <Field label="Período" htmlFor="frequent-days">
          <Select
            id="frequent-days"
            value={days}
            onChange={(event) => {
              setDays(Number(event.target.value));
              setPage(1);
            }}
          >
            {PERIODS.map((period) => (
              <option key={period.days} value={period.days}>{period.label}</option>
            ))}
          </Select>
        </Field>
      </div>

      {query.isError ? (
        <ErrorBanner
          message="No se pudieron cargar los clientes frecuentes."
          onRetry={() => void query.refetch()}
        />
      ) : null}
      {query.isPending ? <Skeleton rows={5} /> : null}
      {query.isSuccess && customers.length === 0 ? (
        <EmptyState
          title="Sin clientes frecuentes"
          description="Nadie ha venido 3 veces o más en este período."
        />
      ) : null}
      {customers.length > 0 ? (
        <>
          <ul className="divide-y divide-line rounded-lg border border-line bg-panel">
            {customers.map((customer) => (
              <li
                key={customer.id}
                className="flex items-center justify-between gap-3 px-4 py-3 text-sm"
              >
                <div className="min-w-0">
                  <p className="font-medium text-ink">{customer.display_name}</p>
                  <p className="text-muted">
                    Última cita: {formatDay(customer.last_booking_at)} · {customer.last_service_name}
                  </p>
                  {customer.phone ? <p className="text-xs text-muted">{customer.phone}</p> : null}
                </div>
                <span className="shrink-0 font-semibold text-ink">{customer.visits} visitas</span>
              </li>
            ))}
          </ul>
          <Pagination page={page} count={query.data?.count ?? 0} onPage={setPage} />
        </>
      ) : null}
    </>
  );
}
