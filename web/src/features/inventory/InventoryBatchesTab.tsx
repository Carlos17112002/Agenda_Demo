import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';

import type { BatchListParams, StockBatch } from '../../api/inventory';
import { queryKeys } from '../../api/queryKeys';
import { inventoryApi } from '../../api/runtime';
import { useAuth } from '../../auth/AuthProvider';
import { EmptyState } from '../../components/ui/EmptyState';
import { ErrorBanner } from '../../components/ui/ErrorBanner';
import { Field, Input, Select } from '../../components/ui/Field';
import { Pagination } from '../../components/ui/Pagination';
import { Skeleton } from '../../components/ui/Skeleton';
import { formatDateLabel } from '../../lib/dates';
import { formatQuantity } from '../../lib/format';
import { useDebouncedValue } from '../../lib/useDebouncedValue';

type BatchFilter = 'all' | 'expiring' | 'expired';

const EXPIRY_BADGES = {
  expired: {
    label: 'Vencido',
    className: 'bg-red-50 text-red-700 dark:bg-red-950 dark:text-red-300',
  },
  expiring: {
    label: 'Por vencer',
    className: 'bg-amber-50 text-amber-700 dark:bg-amber-950 dark:text-amber-300',
  },
  ok: {
    label: 'OK',
    className: 'bg-success-soft text-success',
  },
} as const;

function ExpiryBadge({ batch }: { batch: StockBatch }) {
  const badge = EXPIRY_BADGES[batch.expiry_status];
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-1 text-[11px] font-semibold tracking-wide ${badge.className}`}
    >
      {badge.label}
    </span>
  );
}

function filterParams(filter: BatchFilter, page: number): BatchListParams {
  if (filter === 'expiring') return { expiring: 30, positive: true, page };
  if (filter === 'expired') return { expired: true, positive: true, page };
  return { page };
}

export function InventoryBatchesTab() {
  const { company } = useAuth();
  const companyId = company?.id ?? '';
  const [filter, setFilter] = useState<BatchFilter>('all');
  const [page, setPage] = useState(1);
  const [serialSearch, setSerialSearch] = useState('');
  const [serialPage, setSerialPage] = useState(1);
  const debouncedSerial = useDebouncedValue(serialSearch, 300);

  const expiringParams: BatchListParams = { expiring: 30, positive: true, page: 1 };
  const expiredParams: BatchListParams = { expired: true, positive: true, page: 1 };
  const expiringQuery = useQuery({
    queryKey: queryKeys.inventoryBatches(companyId, expiringParams),
    queryFn: () => inventoryApi.listBatches(expiringParams),
    enabled: Boolean(company),
  });
  const expiredQuery = useQuery({
    queryKey: queryKeys.inventoryBatches(companyId, expiredParams),
    queryFn: () => inventoryApi.listBatches(expiredParams),
    enabled: Boolean(company),
  });

  const params = filterParams(filter, page);
  const batchesQuery = useQuery({
    queryKey: queryKeys.inventoryBatches(companyId, params),
    queryFn: () => inventoryApi.listBatches(params),
    enabled: Boolean(company),
  });
  const batches = batchesQuery.data?.results ?? [];

  const serialParams = { q: debouncedSerial.trim(), page: serialPage };
  const serialsQuery = useQuery({
    queryKey: queryKeys.inventorySerials(companyId, serialParams),
    queryFn: () => inventoryApi.listSerials(serialParams),
    enabled: Boolean(company) && serialParams.q.length >= 2,
  });
  const serials = serialsQuery.data?.results ?? [];

  return (
    <div className="space-y-6">
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="rounded-card border border-amber-200 bg-amber-50 p-4 dark:border-amber-900 dark:bg-amber-950/40">
          <p className="text-[11px] font-bold uppercase tracking-[0.12em] text-amber-700 dark:text-amber-300">
            Por vencer (30 días)
          </p>
          <p className="mt-1 text-2xl font-semibold text-ink">
            {expiringQuery.data?.count ?? 0}
          </p>
        </div>
        <div className="rounded-card border border-red-200 bg-red-50 p-4 dark:border-red-900 dark:bg-red-950/40">
          <p className="text-[11px] font-bold uppercase tracking-[0.12em] text-red-700 dark:text-red-300">
            Vencidos
          </p>
          <p className="mt-1 text-2xl font-semibold text-ink">{expiredQuery.data?.count ?? 0}</p>
        </div>
      </div>

      <div>
        <div className="mb-4 flex flex-wrap items-end gap-2">
          <Field label="Vencimiento" htmlFor="batches-filter">
            <Select
              id="batches-filter"
              value={filter}
              onChange={(event) => {
                setFilter(event.target.value as BatchFilter);
                setPage(1);
              }}
            >
              <option value="all">Todos los lotes</option>
              <option value="expiring">Por vencer en 30 días</option>
              <option value="expired">Lotes vencidos</option>
            </Select>
          </Field>
        </div>

        {batchesQuery.isError ? (
          <ErrorBanner
            message="No se pudieron cargar los lotes."
            onRetry={() => void batchesQuery.refetch()}
          />
        ) : batchesQuery.isLoading ? (
          <Skeleton rows={5} />
        ) : batches.length === 0 ? (
          <EmptyState
            title="Sin lotes para este filtro"
            description="Los lotes aparecen al ingresar stock de productos con seguimiento por lote."
          />
        ) : (
          <>
            <div className="overflow-x-auto rounded-lg border border-line bg-panel">
              <table className="w-full min-w-[760px] text-left text-sm">
                <thead className="border-b border-line text-xs uppercase tracking-wide text-muted">
                  <tr>
                    <th scope="col" className="p-3">Lote</th>
                    <th scope="col" className="p-3">Producto</th>
                    <th scope="col" className="p-3">Variante</th>
                    <th scope="col" className="p-3">Bodega</th>
                    <th scope="col" className="p-3">Vence</th>
                    <th scope="col" className="p-3">Cantidad</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {batches.map((item) => (
                    <tr key={item.id}>
                      <td className="p-3">
                        <p className="font-medium text-ink">{item.lot_code}</p>
                        <ExpiryBadge batch={item} />
                      </td>
                      <td className="p-3">
                        <p className="text-ink">{item.product_name}</p>
                        <p className="text-xs text-muted">{item.product_sku}</p>
                      </td>
                      <td className="p-3 text-ink">
                        {item.variant_name ?? <span className="text-muted">Sin variante</span>}
                      </td>
                      <td className="p-3 text-ink">{item.warehouse_name}</td>
                      <td className="p-3 text-ink">
                        {item.expires_on ? formatDateLabel(item.expires_on) : '—'}
                      </td>
                      <td className="p-3 text-ink">{formatQuantity(item.quantity)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {batchesQuery.data ? (
              <Pagination page={page} count={batchesQuery.data.count} onPage={setPage} />
            ) : null}
          </>
        )}
      </div>

      <div>
        <h2 className="mb-2 text-sm font-semibold text-ink">Buscar serie</h2>
        <Field label="Número de serie" htmlFor="serial-search" className="max-w-sm">
          <Input
            id="serial-search"
            value={serialSearch}
            placeholder="Buscar número de serie"
            onChange={(event) => {
              setSerialSearch(event.target.value);
              setSerialPage(1);
            }}
          />
        </Field>

        {serialParams.q.length < 2 ? (
          <p className="mt-3 text-sm text-muted">
            Escribe al menos 2 caracteres para buscar una serie.
          </p>
        ) : serialsQuery.isError ? (
          <ErrorBanner
            message="No se pudieron buscar las series."
            onRetry={() => void serialsQuery.refetch()}
          />
        ) : serialsQuery.isLoading ? (
          <Skeleton rows={3} />
        ) : serials.length === 0 ? (
          <p className="mt-3 text-sm text-muted">Sin resultados para esa serie.</p>
        ) : (
          <>
            <div className="mt-3 overflow-x-auto rounded-lg border border-line bg-panel">
              <table className="w-full min-w-[680px] text-left text-sm">
                <thead className="border-b border-line text-xs uppercase tracking-wide text-muted">
                  <tr>
                    <th scope="col" className="p-3">Serial</th>
                    <th scope="col" className="p-3">Producto</th>
                    <th scope="col" className="p-3">Estado</th>
                    <th scope="col" className="p-3">Bodega</th>
                    <th scope="col" className="p-3">Venta</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {serials.map((item) => (
                    <tr key={item.id}>
                      <td className="p-3 font-medium text-ink">{item.serial}</td>
                      <td className="p-3">
                        <p className="text-ink">{item.product_name}</p>
                        <p className="text-xs text-muted">{item.product_sku}</p>
                      </td>
                      <td className="p-3 text-ink">{item.status_display}</td>
                      <td className="p-3 text-ink">{item.warehouse_name}</td>
                      <td className="p-3 text-ink">{item.sale_number ?? '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {serialsQuery.data ? (
              <Pagination
                page={serialPage}
                count={serialsQuery.data.count}
                onPage={setSerialPage}
              />
            ) : null}
          </>
        )}
      </div>
    </div>
  );
}
