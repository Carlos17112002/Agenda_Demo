import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';

import { queryKeys } from '../../api/queryKeys';
import { inventoryApi } from '../../api/runtime';
import { useAuth } from '../../auth/AuthProvider';
import { Badge } from '../../components/ui/Badge';
import { EmptyState } from '../../components/ui/EmptyState';
import { ErrorBanner } from '../../components/ui/ErrorBanner';
import { Field, Input, Select } from '../../components/ui/Field';
import { Pagination } from '../../components/ui/Pagination';
import { Skeleton } from '../../components/ui/Skeleton';
import { formatMoney } from '../../lib/format';
import { useDebouncedValue } from '../../lib/useDebouncedValue';

export function InventoryStockTab() {
  const { company } = useAuth();
  const [search, setSearch] = useState('');
  const [warehouseId, setWarehouseId] = useState('');
  const [onlyLow, setOnlyLow] = useState(false);
  const [page, setPage] = useState(1);
  const debouncedSearch = useDebouncedValue(search, 300);
  const warehouses = useQuery({
    queryKey: queryKeys.inventoryWarehouses(company?.id ?? ''),
    queryFn: () => inventoryApi.listWarehouses(),
    enabled: Boolean(company),
  });
  const params = {
    search: debouncedSearch || undefined,
    warehouse: warehouseId || undefined,
    below_reorder: onlyLow || undefined,
    page,
  };
  const query = useQuery({
    queryKey: queryKeys.inventoryStock(company?.id ?? '', params),
    queryFn: () => inventoryApi.listStock(params),
    enabled: Boolean(company),
  });
  const rows = query.data?.results ?? [];

  return (
    <div>
      <div className="mb-4 flex flex-wrap items-end gap-2">
        <Field label="Buscar" htmlFor="stock-search" className="min-w-[220px]">
          <Input
            id="stock-search"
            value={search}
            placeholder="Producto, SKU o bodega"
            onChange={(event) => {
              setSearch(event.target.value);
              setPage(1);
            }}
          />
        </Field>
        <Field label="Bodega" htmlFor="stock-warehouse">
          <Select
            id="stock-warehouse"
            value={warehouseId}
            onChange={(event) => {
              setWarehouseId(event.target.value);
              setPage(1);
            }}
          >
            <option value="">Todas</option>
            {(warehouses.data?.results ?? []).map((warehouse) => (
              <option key={warehouse.id} value={warehouse.id}>{warehouse.name}</option>
            ))}
          </Select>
        </Field>
        <label className="flex items-center gap-2 pb-2 text-sm text-ink">
          <input
            type="checkbox"
            className="h-4 w-4 accent-brand"
            checked={onlyLow}
            onChange={(event) => {
              setOnlyLow(event.target.checked);
              setPage(1);
            }}
          />
          Solo bajo mínimo
        </label>
      </div>

      {query.isError ? (
        <ErrorBanner message="No se pudieron cargar las existencias." onRetry={() => void query.refetch()} />
      ) : query.isLoading ? (
        <Skeleton rows={5} />
      ) : rows.length === 0 ? (
        <EmptyState
          title={onlyLow ? 'Sin alertas de stock' : 'Sin existencias registradas'}
          description="Los saldos aparecen al registrar entradas, compras, traspasos o ventas."
        />
      ) : (
        <>
          <div className="overflow-x-auto rounded-lg border border-line bg-panel">
            <table className="w-full min-w-[900px] text-left text-sm">
              <thead className="border-b border-line text-xs uppercase tracking-wide text-muted">
                <tr>
                  <th scope="col" className="p-3">Producto</th>
                  <th scope="col" className="p-3">Variante</th>
                  <th scope="col" className="p-3">Bodega</th>
                  <th scope="col" className="p-3">Cantidad</th>
                  <th scope="col" className="p-3">Reservado</th>
                  <th scope="col" className="p-3">Disponible</th>
                  <th scope="col" className="p-3">Mín / Máx</th>
                  <th scope="col" className="p-3">Valor</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {rows.map((item) => (
                  <tr key={item.id}>
                    <td className="p-3">
                      <p className="font-medium text-ink">{item.product_name}</p>
                      <p className="text-xs text-muted">{item.product_sku}</p>
                    </td>
                    <td className="p-3 text-ink">
                      {item.variant_name ?? <span className="text-muted">Sin variante</span>}
                    </td>
                    <td className="p-3 text-ink">{item.warehouse_name}</td>
                    <td className="p-3 text-ink">{item.quantity}</td>
                    <td className="p-3 text-ink">{item.reserved}</td>
                    <td className="p-3 text-ink">
                      <div className="flex items-center gap-2">
                        {item.available}
                        {item.low_stock ? <Badge tone="scheduled">Bajo mínimo</Badge> : null}
                      </div>
                    </td>
                    <td className="p-3 text-ink">
                      {`${item.min_stock} / ${item.max_stock ?? '—'}`}
                    </td>
                    <td className="p-3 text-ink">{formatMoney(item.value)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {query.data ? <Pagination page={page} count={query.data.count} onPage={setPage} /> : null}
        </>
      )}
    </div>
  );
}
