import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';

import type { SaleRecord } from '../../api/sales';
import { branchesApi, salesApi } from '../../api/runtime';
import { queryKeys } from '../../api/queryKeys';
import { useAuth } from '../../auth/AuthProvider';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { Dialog } from '../../components/ui/Dialog';
import { EmptyState } from '../../components/ui/EmptyState';
import { ErrorBanner } from '../../components/ui/ErrorBanner';
import { Field, Select } from '../../components/ui/Field';
import { PageHeader } from '../../components/ui/PageHeader';
import { Pagination } from '../../components/ui/Pagination';
import { Skeleton } from '../../components/ui/Skeleton';
import { formatMoney } from '../../lib/format';

const LINE_KINDS = { product: 'Producto', service: 'Servicio', package: 'Plan de sesiones' };

/** A draft with money in it is a booking whose deposit was paid. */
function saleStatusLabel(sale: SaleRecord): string {
  return sale.status === 'draft' && Number(sale.paid_total) > 0 ? 'Con abono' : sale.status_display;
}

export function SalesPage() {
  const { company } = useAuth();
  const companyId = company?.id ?? '';
  const [branch, setBranch] = useState('');
  const [status, setStatus] = useState<SaleRecord['status'] | ''>('');
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<SaleRecord | null>(null);
  const branches = useQuery({
    queryKey: queryKeys.branches(companyId),
    queryFn: () => branchesApi.list(),
    enabled: Boolean(company),
  });
  const sales = useQuery({
    queryKey: ['sales', companyId, { branch, status, page }],
    queryFn: () => salesApi.listSales({
      ...(branch ? { branch } : {}),
      ...(status ? { status } : {}),
      page,
    }),
    enabled: Boolean(company),
  });

  return (
    <section>
      <PageHeader
        title="Ventas"
        description="Consulta ventas y sus líneas, filtradas por sucursal y estado."
      />
      {sales.isError ? <ErrorBanner message="No se pudieron cargar las ventas." onRetry={() => void sales.refetch()} /> : null}
      <div className="mb-4 flex flex-wrap gap-3">
        <Field label="Sucursal" htmlFor="sales-branch-filter">
          <Select id="sales-branch-filter" value={branch} onChange={(event) => {
            setBranch(event.target.value); setPage(1);
          }}>
            <option value="">Todas las sucursales</option>
            {(branches.data?.results ?? []).map((item) => (
              <option key={item.id} value={item.id}>{item.name}</option>
            ))}
          </Select>
        </Field>
        <Field label="Estado" htmlFor="sales-status-filter">
          <Select id="sales-status-filter" value={status} onChange={(event) => {
            setStatus(event.target.value as SaleRecord['status'] | ''); setPage(1);
          }}>
            <option value="">Todos</option>
            <option value="draft">Borrador</option>
            <option value="completed">Completada</option>
            <option value="canceled">Anulada</option>
          </Select>
        </Field>
      </div>
      {sales.isPending ? <Skeleton rows={5} /> : null}
      {sales.isSuccess && sales.data.results.length === 0 ? (
        <EmptyState title="Sin ventas" description="No hay ventas que coincidan con los filtros seleccionados." />
      ) : null}
      {sales.data && sales.data.results.length > 0 ? (
        <>
          <div className="overflow-x-auto rounded-card border border-line bg-panel">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-line text-xs uppercase text-muted">
                <tr><th className="px-4 py-3">Número</th><th className="px-4 py-3">Fecha</th><th className="px-4 py-3">Sucursal</th><th className="px-4 py-3">Cliente</th><th className="px-4 py-3">Estado</th><th className="px-4 py-3 text-right">Total</th><th className="px-4 py-3 text-right">Pagado</th><th className="px-4 py-3">Detalle</th></tr>
              </thead>
              <tbody className="divide-y divide-line">
                {sales.data.results.map((sale) => (
                  <tr key={sale.id}>
                    <td className="px-4 py-3 font-semibold">{sale.number}</td>
                    <td className="px-4 py-3">{new Date(sale.completed_at ?? sale.created_at).toLocaleDateString('es-CL')}</td>
                    <td className="px-4 py-3">{sale.branch_name}</td>
                    <td className="px-4 py-3">{sale.customer_name ?? 'Venta rápida'}</td>
                    <td className="px-4 py-3"><Badge tone={sale.status === 'completed' ? 'completed' : sale.status === 'canceled' ? 'inactive' : 'scheduled'}>{saleStatusLabel(sale)}</Badge></td>
                    <td className="px-4 py-3 text-right">{formatMoney(sale.total)}</td>
                    <td className="px-4 py-3 text-right">{formatMoney(sale.paid_total)}</td>
                    <td className="px-4 py-3"><Button variant="ghost" onClick={() => setSelected(sale)}>Ver</Button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pagination page={page} count={sales.data.count} onPage={setPage} />
        </>
      ) : null}
      <SaleDetailDialog sale={selected} onClose={() => setSelected(null)} />
    </section>
  );
}

function SaleDetailDialog({ sale, onClose }: { sale: SaleRecord | null; onClose: () => void }) {
  return (
    <Dialog
      open={Boolean(sale)}
      onOpenChange={(open) => { if (!open) onClose(); }}
      title={sale ? `Venta ${sale.number}` : 'Detalle de venta'}
      description={sale ? `${sale.branch_name} · ${sale.customer_name ?? 'Venta rápida'}` : ''}
      footer={<Button variant="secondary" onClick={onClose}>Cerrar</Button>}
    >
      {sale ? (
        <div className="space-y-3">
          {sale.lines.map((line) => (
            <div key={line.id} className="flex items-start justify-between gap-3 border-b border-line pb-2 text-sm">
              <div><p className="font-medium text-ink">{line.description}</p><p className="text-xs text-muted">{LINE_KINDS[line.kind]} · {line.quantity} × {formatMoney(line.unit_price)}</p></div>
              <span className="font-semibold">{formatMoney(line.line_total)}</span>
            </div>
          ))}
          <div className="flex justify-between font-semibold text-ink"><span>Total</span><span>{formatMoney(sale.total)}</span></div>
          <div className="flex justify-between text-sm text-muted"><span>Saldo</span><span>{formatMoney(sale.balance)}</span></div>
        </div>
      ) : null}
    </Dialog>
  );
}
