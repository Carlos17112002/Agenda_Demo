import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';

import { queryKeys } from '../../api/queryKeys';
import { summaryApi } from '../../api/runtime';
import { useAuth } from '../../auth/AuthProvider';
import { EmptyState } from '../../components/ui/EmptyState';
import { ErrorBanner } from '../../components/ui/ErrorBanner';
import { Field, Select } from '../../components/ui/Field';
import { Skeleton } from '../../components/ui/Skeleton';
import { monthRange, shiftDate, shiftMonth, todayInZone } from '../../lib/dates';
import { formatMoney } from '../../lib/format';

type Period = 'today' | 'week' | 'month' | 'last-month';

const PERIODS: { value: Period; label: string }[] = [
  { value: 'today', label: 'Hoy' },
  { value: 'week', label: 'Últimos 7 días' },
  { value: 'month', label: 'Este mes' },
  { value: 'last-month', label: 'Mes pasado' },
];

// The API cuts the days with this time zone.
const API_ZONE = 'America/Santiago';

function rangeOf(period: Period): { date_from: string; date_to: string } {
  const today = todayInZone(API_ZONE);
  if (period === 'today') return { date_from: today, date_to: today };
  if (period === 'week') return { date_from: shiftDate(today, -6), date_to: today };
  const { date_from, date_to } = monthRange(period === 'month' ? today : shiftMonth(today, -1));
  return { date_from, date_to };
}

/** What each worker received in tips during a period. */
export function TipsSummary() {
  const { company } = useAuth();
  const [period, setPeriod] = useState<Period>('month');
  const params = rangeOf(period);
  const query = useQuery({
    queryKey: queryKeys.tipsSummary(company?.id ?? '', params),
    queryFn: () => summaryApi.tips(params),
    enabled: Boolean(company),
  });
  const rows = query.data?.by_worker ?? [];

  return (
    <section aria-labelledby="tips-title" className="mb-7">
      <div className="mb-3 flex flex-wrap items-end justify-between gap-3">
        <div className="max-w-xl">
          <h2 id="tips-title" className="text-lg font-semibold text-ink">Propinas</h2>
          <p className="text-sm text-muted">
            Se anotan en el detalle de cada reserva. El efectivo se entrega en el momento; lo demás
            lo recibe el negocio y debe entregarlo al trabajador.
          </p>
        </div>
        <Field label="Período de propinas" htmlFor="tips-period" className="w-48">
          <Select
            id="tips-period"
            value={period}
            onChange={(event) => setPeriod(event.target.value as Period)}
          >
            {PERIODS.map((item) => (
              <option key={item.value} value={item.value}>{item.label}</option>
            ))}
          </Select>
        </Field>
      </div>
      {query.isError ? (
        <ErrorBanner
          message="No se pudieron cargar las propinas."
          onRetry={() => void query.refetch()}
        />
      ) : null}
      {query.isPending ? <Skeleton rows={2} /> : null}
      {query.isSuccess && rows.length === 0 ? (
        <EmptyState title="Sin propinas" description="No hay propinas anotadas en este período." />
      ) : null}
      {rows.length > 0 ? (
        <div className="overflow-x-auto rounded-card border border-line bg-panel">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-line text-[11px] uppercase sm:text-xs text-muted">
              <tr>
                <th scope="col" className="px-2 py-3 sm:px-4">Trabajador</th>
                <th scope="col" className="px-2 py-3 sm:px-4 text-right">Efectivo</th>
                <th scope="col" className="px-2 py-3 sm:px-4 text-right">Por entregar</th>
                <th scope="col" className="px-2 py-3 sm:px-4 text-right">Total</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {rows.map((row) => (
                <tr key={row.worker}>
                  <td className="whitespace-nowrap px-2 py-3 sm:px-4">{row.worker_name}</td>
                  <td className="whitespace-nowrap px-2 py-3 sm:px-4 text-right">{formatMoney(row.cash)}</td>
                  <td className="whitespace-nowrap px-2 py-3 sm:px-4 text-right font-semibold">{formatMoney(row.to_deliver)}</td>
                  <td className="whitespace-nowrap px-2 py-3 sm:px-4 text-right">{formatMoney(row.total)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </section>
  );
}
