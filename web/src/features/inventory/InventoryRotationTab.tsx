import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';

import type { InventoryRotationFormat } from '../../api/inventory';
import { queryKeys } from '../../api/queryKeys';
import { inventoryApi } from '../../api/runtime';
import { useAuth } from '../../auth/AuthProvider';
import { Button } from '../../components/ui/Button';
import { EmptyState } from '../../components/ui/EmptyState';
import { ErrorBanner } from '../../components/ui/ErrorBanner';
import { Field, Input, Select } from '../../components/ui/Field';
import { Pagination } from '../../components/ui/Pagination';
import { Skeleton } from '../../components/ui/Skeleton';
import { formatMoney } from '../../lib/format';

function localDate(offsetDays = 0) {
  const date = new Date();
  date.setDate(date.getDate() + offsetDays);
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, '0');
  const day = String(date.getDate()).padStart(2, '0');
  return `${year}-${month}-${day}`;
}

export function InventoryRotationTab() {
  const { company } = useAuth();
  const [dateFrom, setDateFrom] = useState(() => localDate(-29));
  const [dateTo, setDateTo] = useState(() => localDate());
  const [warehouse, setWarehouse] = useState('');
  const [page, setPage] = useState(1);
  const [downloading, setDownloading] = useState<InventoryRotationFormat | null>(null);
  const [downloadError, setDownloadError] = useState('');
  const params = { date_from: dateFrom, date_to: dateTo, warehouse: warehouse || undefined };
  const warehouses = useQuery({
    queryKey: queryKeys.inventoryWarehouses(company?.id ?? ''),
    queryFn: () => inventoryApi.listWarehouses(),
    enabled: Boolean(company),
  });
  const query = useQuery({
    queryKey: ['inventory-rotation', company?.id ?? '', params],
    queryFn: () => inventoryApi.getRotation(params),
    enabled: Boolean(company) && Boolean(dateFrom) && Boolean(dateTo) && dateFrom <= dateTo,
  });
  const rows = query.data?.results ?? [];
  const pageSize = 20;
  const visibleRows = rows.slice((page - 1) * pageSize, page * pageSize);

  async function download(fmt: InventoryRotationFormat) {
    setDownloading(fmt);
    setDownloadError('');
    try {
      const result = await inventoryApi.exportRotation(params, fmt);
      const objectUrl = URL.createObjectURL(result.blob);
      const anchor = window.document.createElement('a');
      anchor.href = objectUrl;
      anchor.download = result.filename ?? `rotacion-inventario-${dateFrom}-${dateTo}.${fmt === 'excel' ? 'xlsx' : fmt}`;
      window.document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      setTimeout(() => URL.revokeObjectURL(objectUrl), 0);
    } catch (error) {
      setDownloadError(error instanceof Error ? error.message : 'No se pudo exportar el análisis.');
    } finally {
      setDownloading(null);
    }
  }

  return (
    <div>
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <Field label="Desde" htmlFor="rotation-from"><Input id="rotation-from" type="date" value={dateFrom} max={dateTo} onChange={(event) => { setDateFrom(event.target.value); setPage(1); }} /></Field>
        <Field label="Hasta" htmlFor="rotation-to"><Input id="rotation-to" type="date" value={dateTo} min={dateFrom} onChange={(event) => { setDateTo(event.target.value); setPage(1); }} /></Field>
        <Field label="Bodega" htmlFor="rotation-warehouse"><Select id="rotation-warehouse" value={warehouse} onChange={(event) => { setWarehouse(event.target.value); setPage(1); }}><option value="">Todas</option>{(warehouses.data?.results ?? []).map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</Select></Field>
        <div className="flex flex-wrap gap-2"><Button onClick={() => void download('csv')} loading={downloading === 'csv'} disabled={!query.data || Boolean(downloading)}>CSV</Button><Button variant="secondary" onClick={() => void download('excel')} loading={downloading === 'excel'} disabled={!query.data || Boolean(downloading)}>Excel</Button><Button variant="secondary" onClick={() => void download('pdf')} loading={downloading === 'pdf'} disabled={!query.data || Boolean(downloading)}>PDF</Button></div>
      </div>
      {dateFrom > dateTo ? <ErrorBanner message="La fecha inicial debe ser anterior o igual a la fecha final." /> : null}
      {downloadError ? <div className="mb-3"><ErrorBanner message={downloadError} /></div> : null}
      {query.isError ? <ErrorBanner message={query.error instanceof Error ? query.error.message : 'No se pudo calcular la rotación.'} onRetry={() => void query.refetch()} /> : null}
      {query.isLoading ? <Skeleton rows={5} /> : null}
      {query.data ? <>
        <p className="mb-3 text-sm text-muted">{query.data.days} días analizados · {rows.length} combinaciones de producto y bodega</p>
        {query.data.totals_by_unit.length > 0 ? <div className="mb-4 flex flex-wrap gap-3">{query.data.totals_by_unit.map((item) => <article key={item.unit} className="min-w-52 rounded-lg border border-line bg-panel p-4"><p className="text-xs uppercase text-muted">Rotación · {item.unit}</p><p className="mt-1 text-xl font-semibold text-ink">{item.turnover_ratio ?? '—'}×</p><p className="mt-1 text-xs text-muted">Consumo {item.consumed_quantity} · stock promedio {item.average_quantity}</p></article>)}</div> : null}
        {rows.length === 0 ? <EmptyState title="Sin datos para el período" description="La rotación se calcula con ventas y consumos de servicios registrados en las fechas elegidas." /> : <>
          <div className="overflow-x-auto rounded-lg border border-line bg-panel"><table className="w-full min-w-[1000px] text-left text-sm"><thead className="border-b border-line text-xs uppercase tracking-wide text-muted"><tr><th className="p-3">Producto</th><th className="p-3">Bodega</th><th className="p-3">Inicio</th><th className="p-3">Actual</th><th className="p-3">Consumo</th><th className="p-3">Rotación</th><th className="p-3">Cobertura</th><th className="p-3">Valor actual</th></tr></thead><tbody className="divide-y divide-line">{visibleRows.map((row) => <tr key={`${row.warehouse}-${row.product}-${row.variant ?? 'base'}`}><td className="p-3"><span className="block font-medium text-ink">{row.product_name}{row.variant_name ? ` · ${row.variant_name}` : ''}</span><span className="text-xs text-muted">{row.product_sku}</span></td><td className="p-3">{row.warehouse_name}</td><td className="p-3">{row.opening_quantity} {row.unit}</td><td className="p-3">{row.current_quantity} {row.unit}</td><td className="p-3">{row.consumed_quantity} {row.unit}</td><td className="p-3">{row.turnover_ratio === null ? '—' : `${row.turnover_ratio}×`}</td><td className="p-3">{row.days_of_stock === null ? '—' : `${row.days_of_stock} días`}</td><td className="p-3">{formatMoney(row.current_value)}</td></tr>)}</tbody></table></div>
          <Pagination page={page} count={rows.length} onPage={setPage} pageSize={pageSize} />
        </>}
      </> : null}
      <p className="mt-3 text-xs text-muted">La rotación considera salidas por ventas y servicios, compara el consumo del período con el promedio entre stock inicial y actual; la cobertura estima días al ritmo diario observado.</p>
    </div>
  );
}
