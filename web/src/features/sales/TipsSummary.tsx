import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';

import { ApiError } from '../../api/client';
import { queryKeys } from '../../api/queryKeys';
import { summaryApi } from '../../api/runtime';
import type { TipsPeriod } from '../../api/summary';
import { useAuth } from '../../auth/AuthProvider';
import { Button } from '../../components/ui/Button';
import { Dialog } from '../../components/ui/Dialog';
import { EmptyState } from '../../components/ui/EmptyState';
import { ErrorBanner } from '../../components/ui/ErrorBanner';
import { Field, Select } from '../../components/ui/Field';
import { Skeleton } from '../../components/ui/Skeleton';
import { formatDateTime, monthRange, shiftDate, shiftMonth, todayInZone } from '../../lib/dates';
import { formatMoney } from '../../lib/format';

type Period = 'today' | 'week' | 'month' | 'last-month' | 'all';

const PERIODS: { value: Period; label: string }[] = [
  { value: 'today', label: 'Hoy' },
  { value: 'week', label: 'Últimos 7 días' },
  { value: 'month', label: 'Este mes' },
  { value: 'last-month', label: 'Mes pasado' },
  { value: 'all', label: 'Todas' },
];

// The API cuts the days with this time zone.
const API_ZONE = 'America/Santiago';

function rangeOf(period: Period): TipsPeriod {
  if (period === 'all') return {};
  const today = todayInZone(API_ZONE);
  if (period === 'today') return { date_from: today, date_to: today };
  if (period === 'week') return { date_from: shiftDate(today, -6), date_to: today };
  const { date_from, date_to } = monthRange(period === 'month' ? today : shiftMonth(today, -1));
  return { date_from, date_to };
}

/** What each worker received in tips during a period. */
export function TipsSummary() {
  const { company, can } = useAuth();
  const companyId = company?.id ?? '';
  const canManage = can('commissions.manage');
  const queryClient = useQueryClient();
  const [period, setPeriod] = useState<Period>('month');
  const [delivering, setDelivering] = useState<string | null>(null);
  const params = rangeOf(period);
  const query = useQuery({
    queryKey: queryKeys.tipsSummary(companyId, params),
    queryFn: () => summaryApi.tips(params),
    enabled: Boolean(company),
  });
  const rows = query.data?.by_worker ?? [];
  const deliveries = query.data?.deliveries ?? [];
  // Taken from the latest data, so a refused delivery shows the new amount.
  const target = rows.find((row) => row.worker === delivering && Number(row.to_deliver) > 0);

  // Also after an error: someone else may have changed the tips.
  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ['tips-summary', companyId] });
    void queryClient.invalidateQueries({ queryKey: ['booking-tips', companyId] });
  };
  const deliver = useMutation({
    mutationFn: (row: { worker: string; to_deliver: string }) =>
      summaryApi.deliverTips({ ...params, worker: row.worker, amount: row.to_deliver }),
    onSuccess: () => setDelivering(null),
    onSettled: refresh,
  });
  const undo = useMutation({
    mutationFn: (id: string) => summaryApi.undoTipDelivery(id),
    onSettled: refresh,
  });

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
                <th scope="col" className="hidden px-4 py-3 text-right sm:table-cell">Efectivo</th>
                <th scope="col" className="hidden px-4 py-3 text-right sm:table-cell">Entregado</th>
                <th scope="col" className="px-2 py-3 text-right sm:px-4">Por entregar</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {rows.map((row) => (
                <tr key={row.worker}>
                  <td className="px-2 py-3 sm:px-4">
                    {row.worker_name}
                    <span className="block text-xs text-muted">Total {formatMoney(row.total)}</span>
                    <span className="block text-xs text-muted sm:hidden">
                      Efectivo {formatMoney(row.cash)} · Entregado {formatMoney(row.delivered)}
                    </span>
                  </td>
                  <td className="hidden whitespace-nowrap px-4 py-3 text-right sm:table-cell">{formatMoney(row.cash)}</td>
                  <td className="hidden whitespace-nowrap px-4 py-3 text-right sm:table-cell">{formatMoney(row.delivered)}</td>
                  <td className="whitespace-nowrap px-2 py-3 text-right font-semibold sm:px-4">
                    {formatMoney(row.to_deliver)}
                    {canManage && Number(row.to_deliver) > 0 ? (
                      <Button
                        variant="secondary"
                        className="ml-3"
                        aria-label={`Entregar propinas a ${row.worker_name}`}
                        onClick={() => {
                          deliver.reset();
                          setDelivering(row.worker);
                        }}
                      >
                        Entregar
                      </Button>
                    ) : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
      {undo.isError ? (
        <ErrorBanner
          message={undo.error instanceof ApiError ? undo.error.message : 'No se pudo deshacer la entrega.'}
        />
      ) : null}
      {deliveries.length > 0 ? (
        <div className="mt-3">
          <h3 className="text-sm font-semibold text-ink">Últimas entregas</h3>
          <ul className="divide-y divide-line">
            {deliveries.map((item) => (
              <li key={item.id} className="flex flex-wrap items-center justify-between gap-2 py-1 text-sm">
                <span className="text-ink">
                  {formatMoney(item.amount)} · {item.worker_name}
                  <span className="text-muted"> · {formatDateTime(item.delivered_at, API_ZONE)}</span>
                </span>
                {canManage ? (
                  <Button
                    variant="ghost"
                    disabled={undo.isPending}
                    aria-label={`Deshacer entrega de ${formatMoney(item.amount)} a ${item.worker_name}`}
                    onClick={() => undo.mutate(item.id)}
                  >
                    Deshacer
                  </Button>
                ) : null}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      <Dialog
        open={Boolean(target)}
        onOpenChange={(open) => { if (!open) setDelivering(null); }}
        title="Entregar propinas"
        description={target
          ? `Confirma que ya le entregaste ${formatMoney(target.to_deliver)} a ${target.worker_name}.`
          : ''}
        footer={(
          <>
            <Button variant="secondary" onClick={() => setDelivering(null)}>Cancelar</Button>
            <Button
              loading={deliver.isPending}
              disabled={query.isFetching}
              onClick={() => { if (target) deliver.mutate(target); }}
            >
              Marcar como entregadas
            </Button>
          </>
        )}
      >
        {deliver.isError ? (
          <ErrorBanner
            message={deliver.error instanceof ApiError
              ? deliver.error.message
              : 'No se pudo anotar la entrega.'}
          />
        ) : null}
        <p className="text-sm text-muted">
          Solo queda anotado: AGENDA no mueve dinero ni lo descuenta de la caja. Puedes deshacerlo
          después.
        </p>
      </Dialog>
    </section>
  );
}
