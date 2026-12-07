import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';

import { queryKeys } from '../../api/queryKeys';
import { inventoryApi } from '../../api/runtime';
import { useAuth } from '../../auth/AuthProvider';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { Dialog } from '../../components/ui/Dialog';
import { EmptyState } from '../../components/ui/EmptyState';
import { ErrorBanner } from '../../components/ui/ErrorBanner';
import { Field, Input, Select, Textarea } from '../../components/ui/Field';
import { Pagination } from '../../components/ui/Pagination';
import { Skeleton } from '../../components/ui/Skeleton';
import { formatMoney } from '../../lib/format';
import { useDebouncedValue } from '../../lib/useDebouncedValue';

export function InventoryStockTab() {
  const { company } = useAuth();
  const { can } = useAuth();
  const companyId = company?.id ?? '';
  const canWrite = can('inventory.write');
  const queryClient = useQueryClient();
  const [movementOpen, setMovementOpen] = useState(false);
  const [movementKind, setMovementKind] = useState<'internal_consumption' | 'loss' | 'expired' | 'damaged'>('internal_consumption');
  const [productId, setProductId] = useState('');
  const [movementWarehouse, setMovementWarehouse] = useState('');
  const [quantity, setQuantity] = useState('1');
  const [note, setNote] = useState('');
  const [movementError, setMovementError] = useState('');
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
  const products = useQuery({
    queryKey: queryKeys.inventoryProducts(companyId, { kind: 'stock', active: true }),
    queryFn: () => inventoryApi.listProducts({ kind: 'stock', active: true }),
    enabled: Boolean(company && canWrite && movementOpen),
  });
  const movementMutation = useMutation({
    mutationFn: () => inventoryApi.createMovement({
      warehouse: movementWarehouse, product: productId, kind: movementKind, quantity, note: note.trim(),
    }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: queryKeys.inventoryStock(companyId, params) });
      await queryClient.invalidateQueries({ queryKey: ['inventory-stock', companyId] });
      setMovementOpen(false);
      setNote('');
      setMovementError('');
    },
    onError: () => setMovementError('No se pudo registrar el movimiento. Revisa el saldo y los datos.'),
  });

  return (
    <div>
      <div className="mb-4 flex flex-wrap items-end gap-2">
        {canWrite ? <Button onClick={() => { setMovementWarehouse(warehouseId); setMovementOpen(true); }}>Registrar consumo o merma</Button> : null}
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
      <Dialog open={movementOpen} onOpenChange={setMovementOpen} title="Registrar salida de inventario"
        description="El movimiento quedará en el Kardex con el usuario, fecha y motivo." footer={
          <><Button variant="secondary" onClick={() => setMovementOpen(false)}>Cancelar</Button>
            <Button loading={movementMutation.isPending} disabled={!productId || !movementWarehouse || !quantity || !note.trim()}
              onClick={() => { setMovementError(''); movementMutation.mutate(); }}>Registrar</Button></>
        }>
        <div className="grid gap-3">
          <Field label="Tipo" htmlFor="manual-movement-kind"><Select id="manual-movement-kind" value={movementKind}
            onChange={(event) => setMovementKind(event.target.value as typeof movementKind)}>
            <option value="internal_consumption">Consumo interno</option><option value="loss">Merma / pérdida</option>
            <option value="expired">Producto vencido</option><option value="damaged">Producto dañado</option>
          </Select></Field>
          <Field label="Producto" htmlFor="manual-movement-product"><Select id="manual-movement-product" value={productId}
            onChange={(event) => setProductId(event.target.value)}><option value="">Selecciona producto</option>
            {(products.data?.results ?? []).map((product) => <option key={product.id} value={product.id}>{product.sku} · {product.name}</option>)}
          </Select></Field>
          <Field label="Bodega" htmlFor="manual-movement-warehouse"><Select id="manual-movement-warehouse" value={movementWarehouse}
            onChange={(event) => setMovementWarehouse(event.target.value)}><option value="">Selecciona bodega</option>
            {(warehouses.data?.results ?? []).map((warehouse) => <option key={warehouse.id} value={warehouse.id}>{warehouse.name}</option>)}
          </Select></Field>
          <Field label="Cantidad" htmlFor="manual-movement-quantity"><Input id="manual-movement-quantity" type="number" min="0.001" step="0.001"
            value={quantity} onChange={(event) => setQuantity(event.target.value)} /></Field>
          <Field label="Motivo obligatorio" htmlFor="manual-movement-note"><Textarea id="manual-movement-note" value={note}
            onChange={(event) => setNote(event.target.value)} maxLength={240} /></Field>
          {movementError ? <ErrorBanner message={movementError} /> : null}
        </div>
      </Dialog>
    </div>
  );
}
