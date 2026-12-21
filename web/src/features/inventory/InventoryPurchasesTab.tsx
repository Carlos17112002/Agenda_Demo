import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';

import { queryKeys } from '../../api/queryKeys';
import { branchesApi } from '../../api/runtime';
import type {
  PaymentStatus, PurchaseOrder, PurchaseStatus, ReceiptLineInput,
} from '../../api/purchases';
import { inventoryApi, purchasesApi } from '../../api/runtime';
import { useAuth } from '../../auth/AuthProvider';
import { Button } from '../../components/ui/Button';
import { Dialog } from '../../components/ui/Dialog';
import { EmptyState } from '../../components/ui/EmptyState';
import { ErrorBanner } from '../../components/ui/ErrorBanner';
import { Field, Input, Select, Textarea } from '../../components/ui/Field';
import { Pagination } from '../../components/ui/Pagination';
import { Skeleton } from '../../components/ui/Skeleton';
import { formatDateLabel } from '../../lib/dates';
import { formatMoney, formatQuantity } from '../../lib/format';

const PAGE_SIZE = 10;
const STATUS_LABELS: Record<PurchaseStatus, string> = {
  draft: 'Borrador', ordered: 'Pedida', partially_received: 'Recibida parcialmente',
  received: 'Recibida', canceled: 'Cancelada',
};
const PAYMENT_LABELS: Record<PaymentStatus, string> = {
  pending: 'Pendiente', partial: 'Abonada', paid: 'Pagada', credit: 'Crédito a favor',
};
const PAYMENT_CLASS: Record<PaymentStatus, string> = {
  pending: 'bg-amber-50 text-amber-700 dark:bg-amber-950 dark:text-amber-300',
  partial: 'bg-sky-50 text-sky-700 dark:bg-sky-950 dark:text-sky-300',
  paid: 'bg-success-soft text-success',
  credit: 'bg-violet-50 text-violet-700 dark:bg-violet-950 dark:text-violet-300',
};
const METHODS = [
  ['transfer', 'Transferencia'], ['cash', 'Efectivo'], ['card', 'Tarjeta'],
  ['check', 'Cheque'], ['other', 'Otro'],
] as const;

function StatusBadge({ order }: { order: PurchaseOrder }) {
  return (
    <span className={`inline-flex rounded-full px-2.5 py-1 text-[11px] font-semibold ${PAYMENT_CLASS[order.payment_status]}`}>
      {PAYMENT_LABELS[order.payment_status]}
    </span>
  );
}

export function InventoryPurchasesTab() {
  const { company, can } = useAuth();
  const companyId = company?.id ?? '';
  const canWrite = can('purchases.write');
  const queryClient = useQueryClient();
  const [status, setStatus] = useState<PurchaseStatus | ''>('');
  const [paymentStatus, setPaymentStatus] = useState<PaymentStatus | ''>('');
  const [branch, setBranch] = useState('');
  const [page, setPage] = useState(1);
  const [creating, setCreating] = useState(false);
  const [receiving, setReceiving] = useState<PurchaseOrder | null>(null);
  const [paying, setPaying] = useState<PurchaseOrder | null>(null);
  const [returning, setReturning] = useState<PurchaseOrder | null>(null);
  const [error, setError] = useState('');

  const params = {
    page,
    ...(status ? { status } : {}),
    ...(paymentStatus ? { payment_status: paymentStatus } : {}),
    ...(branch ? { branch } : {}),
  };
  const ordersQuery = useQuery({
    queryKey: queryKeys.purchases(companyId, params),
    queryFn: () => purchasesApi.list(params),
    enabled: Boolean(company),
  });
  const suppliersQuery = useQuery({
    queryKey: queryKeys.suppliers(companyId),
    queryFn: () => purchasesApi.listSuppliers(),
    enabled: Boolean(company),
  });
  const branchesQuery = useQuery({
    queryKey: queryKeys.branches(companyId),
    queryFn: () => branchesApi.list(),
    enabled: Boolean(company),
  });
  const warehousesQuery = useQuery({
    queryKey: queryKeys.inventoryWarehouses(companyId),
    queryFn: () => inventoryApi.listWarehouses(),
    enabled: Boolean(company),
  });
  const productsQuery = useQuery({
    queryKey: queryKeys.inventoryProducts(companyId, { kind: 'stock', active: true }),
    queryFn: () => inventoryApi.listProducts({ kind: 'stock', active: true }),
    enabled: Boolean(company),
  });

  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: ['purchases', companyId] });
    queryClient.invalidateQueries({ queryKey: ['inventory-stock', companyId] });
  };
  const submitMutation = useMutation({
    mutationFn: (order: PurchaseOrder) => purchasesApi.submit(order.id),
    onSuccess: refresh,
    onError: (cause: Error) => setError(cause.message),
  });
  const cancelMutation = useMutation({
    mutationFn: (order: PurchaseOrder) => purchasesApi.cancel(order.id, 'Cancelada desde el panel'),
    onSuccess: refresh,
    onError: (cause: Error) => setError(cause.message),
  });

  const orders = ordersQuery.data?.results ?? [];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="flex flex-wrap items-end gap-3">
          <Field label="Estado" htmlFor="purchases-status">
            <Select
              id="purchases-status"
              value={status}
              onChange={(event) => {
                setStatus(event.target.value as PurchaseStatus | '');
                setPage(1);
              }}
            >
              <option value="">Todos</option>
              {Object.entries(STATUS_LABELS).map(([value, label]) => (
                <option key={value} value={value}>{label}</option>
              ))}
            </Select>
          </Field>
          <Field label="Pago" htmlFor="purchases-payment">
            <Select
              id="purchases-payment"
              value={paymentStatus}
              onChange={(event) => {
                setPaymentStatus(event.target.value as PaymentStatus | '');
                setPage(1);
              }}
            >
              <option value="">Todos</option>
              {Object.entries(PAYMENT_LABELS).map(([value, label]) => (
                <option key={value} value={value}>{label}</option>
              ))}
            </Select>
          </Field>
          <Field label="Sucursal" htmlFor="purchases-branch">
            <Select
              id="purchases-branch"
              value={branch}
              onChange={(event) => {
                setBranch(event.target.value);
                setPage(1);
              }}
            >
              <option value="">Todas</option>
              {(branchesQuery.data?.results ?? []).map((item) => (
                <option key={item.id} value={item.id}>{item.name}</option>
              ))}
            </Select>
          </Field>
        </div>
        <Button type="button" onClick={() => setCreating(true)} disabled={!canWrite}>
          Nueva compra
        </Button>
      </div>

      {error ? <ErrorBanner message={error} /> : null}

      {ordersQuery.isLoading ? <Skeleton rows={4} /> : null}
      {!ordersQuery.isLoading && orders.length === 0 ? (
        <EmptyState title="Sin compras" description="Crea una orden de compra para recibir stock y registrar pagos." />
      ) : null}
      {orders.length > 0 ? (
        <div className="overflow-x-auto rounded-card border border-line">
          <table className="w-full text-left text-sm">
            <thead className="bg-surface text-[11px] uppercase tracking-[0.12em] text-muted">
              <tr>
                <th className="px-3 py-2">Número</th>
                <th className="px-3 py-2">Proveedor</th>
                <th className="px-3 py-2">Estado</th>
                <th className="px-3 py-2 text-right">Total</th>
                <th className="px-3 py-2 text-right">Pagado</th>
                <th className="px-3 py-2 text-right">Saldo</th>
                <th className="px-3 py-2 text-right">Crédito</th>
                <th className="px-3 py-2">Pago</th>
                <th className="px-3 py-2">Vence</th>
                <th className="px-3 py-2">Acciones</th>
              </tr>
            </thead>
            <tbody>
              {orders.map((order) => (
                <tr key={order.id} className="border-t border-line">
                  <td className="px-3 py-2 font-semibold text-ink">{order.number}</td>
                  <td className="px-3 py-2">{order.supplier_name}</td>
                  <td className="px-3 py-2">{order.status_display}</td>
                  <td className="px-3 py-2 text-right">{formatMoney(order.total)}</td>
                  <td className="px-3 py-2 text-right">{formatMoney(order.paid_amount)}</td>
                  <td className="px-3 py-2 text-right">{formatMoney(order.balance_due)}</td>
                  <td className="px-3 py-2 text-right">{formatMoney(order.supplier_credit)}</td>
                  <td className="px-3 py-2"><StatusBadge order={order} /></td>
                  <td className="px-3 py-2">{order.due_date ? formatDateLabel(order.due_date) : '—'}</td>
                  <td className="px-3 py-2">
                    <div className="flex flex-wrap gap-1">
                      {canWrite && order.status === 'draft' ? (
                        <Button variant="secondary" type="button" onClick={() => submitMutation.mutate(order)}>
                          Pedir
                        </Button>
                      ) : null}
                      {canWrite && (order.status === 'ordered' || order.status === 'partially_received') ? (
                        <Button variant="secondary" type="button" onClick={() => setReceiving(order)}>
                          Recibir
                        </Button>
                      ) : null}
                      {canWrite && order.lines.some((line) => Number(line.returnable_quantity) > 0) ? (
                        <Button variant="secondary" type="button" onClick={() => setReturning(order)}>
                          Devolver
                        </Button>
                      ) : null}
                      {canWrite && order.status !== 'canceled' && Number(order.balance_due) > 0 ? (
                        <Button variant="secondary" type="button" onClick={() => setPaying(order)}>
                          Pagar
                        </Button>
                      ) : null}
                      {canWrite && order.status !== 'received' && order.status !== 'canceled' ? (
                        <Button variant="ghost" type="button" onClick={() => cancelMutation.mutate(order)}>
                          Cancelar
                        </Button>
                      ) : null}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}

      <Pagination page={page} pageSize={PAGE_SIZE} count={ordersQuery.data?.count ?? 0} onPage={setPage} />

      <ReceiveDialog
        order={receiving}
        onClose={() => setReceiving(null)}
        onDone={() => { setReceiving(null); refresh(); }}
      />
      <PaymentDialog
        order={paying}
        onClose={() => setPaying(null)}
        onDone={() => { setPaying(null); refresh(); }}
      />
      <SupplierReturnDialog
        order={returning}
        onClose={() => setReturning(null)}
        onDone={() => { setReturning(null); refresh(); }}
      />
      <CreatePurchaseDialog
        open={creating}
        onClose={() => setCreating(false)}
        onDone={() => { setCreating(false); refresh(); }}
        suppliers={suppliersQuery.data?.results ?? []}
        warehouses={warehousesQuery.data?.results ?? []}
        products={productsQuery.data?.results ?? []}
      />
    </div>
  );
}

function SupplierReturnDialog({ order, onClose, onDone }: {
  order: PurchaseOrder | null; onClose: () => void; onDone: () => void;
}) {
  const [quantities, setQuantities] = useState<Record<string, string>>({});
  const [batches, setBatches] = useState<Record<string, string>>({});
  const [serials, setSerials] = useState<Record<string, string[]>>({});
  const [reason, setReason] = useState('');
  const [error, setError] = useState('');
  const returnable = order?.lines.filter((line) => Number(line.returnable_quantity) > 0) ?? [];

  const submit = () => {
    if (!order) return;
    const lines = [];
    for (const line of returnable) {
      const selectedSerials = serials[line.id] ?? [];
      const quantity = line.track_serials ? String(selectedSerials.length) : (quantities[line.id] ?? '');
      if (Number(quantity) <= 0) continue;
      if (Number(quantity) > Number(line.returnable_quantity)) {
        setError(`No devuelvas más unidades que las recibidas de ${line.product_sku}.`);
        return;
      }
      if (line.track_batches && !batches[line.id]) {
        setError(`Selecciona el lote recibido de ${line.product_sku}.`);
        return;
      }
      const batch = line.return_batches.find((item) => item.id === batches[line.id]);
      if (batch && Number(quantity) > Number(batch.returnable_quantity)) {
        setError(`El lote ${batch.lot_code} no tiene esa cantidad disponible para devolución.`);
        return;
      }
      lines.push({
        purchase_line: line.id, quantity,
        ...(line.track_batches ? { batch: batches[line.id] } : {}),
        ...(line.track_serials ? { serials: selectedSerials } : {}),
      });
    }
    if (!reason.trim() || lines.length === 0) {
      setError('Indica el motivo y al menos una cantidad o serie que devolver.');
      return;
    }
    purchasesApi.returnGoods(order.id, { reason: reason.trim(), lines })
      .then(onDone)
      .catch((cause: Error) => setError(cause.message));
  };

  return (
    <Dialog open={Boolean(order)} onOpenChange={(value) => { if (!value) onClose(); }}
      title={order ? `Devolver a proveedor · ${order.number}` : 'Devolver a proveedor'} wide
      description="La devolución se descuenta del inventario y del saldo neto de la orden."
      footer={<div className="flex justify-end gap-2">
        <Button variant="ghost" type="button" onClick={onClose}>Cerrar</Button>
        <Button type="button" onClick={submit}>Registrar devolución</Button>
      </div>}>
      <div className="space-y-3">
        {error ? <ErrorBanner message={error} /> : null}
        {returnable.map((line) => (
          <div key={line.id} className="space-y-2 rounded-card border border-line p-3">
            <p className="text-sm font-semibold text-ink">{line.product_name} · recibido disponible {formatQuantity(line.returnable_quantity)}</p>
            {line.track_serials ? (
              <Field label="Series devueltas" htmlFor={`supplier-return-serials-${line.id}`}>
                <Select id={`supplier-return-serials-${line.id}`} multiple size={Math.min(5, Math.max(2, line.return_serials.length))}
                  value={serials[line.id] ?? []}
                  onChange={(event) => setSerials((current) => ({
                    ...current, [line.id]: Array.from(event.target.selectedOptions, (option) => option.value),
                  }))}>
                  {line.return_serials.map((serial) => <option key={serial} value={serial}>{serial}</option>)}
                </Select>
              </Field>
            ) : (
              <Field label="Cantidad" htmlFor={`supplier-return-quantity-${line.id}`}>
                <Input id={`supplier-return-quantity-${line.id}`} type="number" min="0.001" step="0.001"
                  max={line.returnable_quantity} value={quantities[line.id] ?? ''}
                  onChange={(event) => setQuantities((current) => ({ ...current, [line.id]: event.target.value }))} />
              </Field>
            )}
            {line.track_batches ? (
              <Field label="Lote" htmlFor={`supplier-return-batch-${line.id}`}>
                <Select id={`supplier-return-batch-${line.id}`} value={batches[line.id] ?? ''}
                  onChange={(event) => setBatches((current) => ({ ...current, [line.id]: event.target.value }))}>
                  <option value="">Selecciona lote</option>
                  {line.return_batches.map((batch) => <option key={batch.id} value={batch.id}>
                    {batch.lot_code} · disponible {formatQuantity(batch.returnable_quantity)}
                  </option>)}
                </Select>
              </Field>
            ) : null}
          </div>
        ))}
        <Field label="Motivo obligatorio" htmlFor="supplier-return-reason">
          <Textarea id="supplier-return-reason" value={reason} onChange={(event) => setReason(event.target.value)} maxLength={240} />
        </Field>
        {order?.supplier_credit && Number(order.supplier_credit) > 0 ? (
          <p className="text-sm text-muted">Crédito actual a favor: {formatMoney(order.supplier_credit)}</p>
        ) : null}
      </div>
    </Dialog>
  );
}

function splitSerials(value: string) {
  return value.split(/[\n,]+/).map((item) => item.trim()).filter(Boolean);
}

function ReceiveDialog({ order, onClose, onDone }: {
  order: PurchaseOrder | null; onClose: () => void; onDone: () => void;
}) {
  const [quantities, setQuantities] = useState<Record<string, string>>({});
  const [lots, setLots] = useState<Record<string, { code: string; expires: string }>>({});
  const [serials, setSerials] = useState<Record<string, string>>({});
  const [error, setError] = useState('');
  const pending = order?.lines.filter((line) => Number(line.pending_quantity) > 0) ?? [];

  const change = (lineId: string, value: string) =>
    setQuantities((current) => ({ ...current, [lineId]: value }));

  const changeLot = (lineId: string, patch: Partial<{ code: string; expires: string }>) =>
    setLots((current) => ({ ...current, [lineId]: { ...current[lineId], ...patch } }));

  const submit = () => {
    if (!order) return;
    const lines: ReceiptLineInput[] = [];
    for (const item of pending) {
      const codes = item.track_serials ? splitSerials(serials[item.id] ?? '') : [];
      const quantity = item.track_serials
        ? String(codes.length)
        : (quantities[item.id] ?? item.pending_quantity);
      if (Number(quantity) <= 0) continue;
      if (Number(quantity) > Number(item.pending_quantity)) {
        setError(`No recibas más de lo pedido en ${item.product_sku}.`);
        return;
      }
      lines.push({
        line: item.id,
        quantity,
        ...(item.track_batches ? {
          lot_code: lots[item.id]?.code ?? item.lot_code,
          expires_on: lots[item.id]?.expires ?? item.expires_on ?? null,
        } : {}),
        ...(codes.length > 0 ? { serials: codes } : {}),
      });
    }
    if (lines.length === 0) {
      setError('Indica al menos una cantidad a recibir.');
      return;
    }
    purchasesApi.receive(order.id, { lines })
      .then(onDone)
      .catch((cause: Error) => setError(cause.message));
  };

  return (
    <Dialog
      open={Boolean(order)}
      onOpenChange={(value) => { if (!value) onClose(); }}
      title={order ? `Recibir compra ${order.number}` : 'Recibir compra'}
      footer={
        <div className="flex justify-end gap-2">
          <Button variant="ghost" type="button" onClick={onClose}>Cerrar</Button>
          <Button type="button" onClick={submit}>Registrar recepción</Button>
        </div>
      }
    >
      <div className="space-y-3">
        {error ? <ErrorBanner message={error} /> : null}
        {pending.length === 0 ? <p className="text-sm text-muted">No quedan cantidades pendientes.</p> : null}
        {pending.map((line) => {
          const lot = lots[line.id] ?? { code: line.lot_code, expires: line.expires_on ?? '' };
          const codes = splitSerials(serials[line.id] ?? '');
          return (
            <div key={line.id} className="space-y-2 rounded-card border border-line p-3">
              {line.track_serials ? (
                <Field
                  label={`${line.product_name} · pendiente ${formatQuantity(line.pending_quantity)}`}
                  htmlFor={`receive-serials-${line.id}`}
                >
                  <Textarea
                    id={`receive-serials-${line.id}`}
                    aria-label={`Series ${line.product_sku}`}
                    placeholder="Una serie por línea"
                    value={serials[line.id] ?? ''}
                    onChange={(event) => setSerials((current) => ({ ...current, [line.id]: event.target.value }))}
                  />
                </Field>
              ) : (
                <Field
                  label={`${line.product_name} · pendiente ${formatQuantity(line.pending_quantity)}`}
                  htmlFor={`receive-${line.id}`}
                >
                  <Input
                    id={`receive-${line.id}`}
                    aria-label={`Recibir ${line.product_sku}`}
                    type="number"
                    min="0.001"
                    step="0.001"
                    max={line.pending_quantity}
                    value={quantities[line.id] ?? line.pending_quantity}
                    onChange={(event) => change(line.id, event.target.value)}
                  />
                </Field>
              )}
              {line.track_serials ? (
                <p className="text-xs text-muted">
                  {codes.length} serie{codes.length === 1 ? '' : 's'} · se reciben {codes.length} unidades
                </p>
              ) : null}
              {line.track_batches ? (
                <div className="grid gap-2 sm:grid-cols-2">
                  <Field label="Lote" htmlFor={`receive-lot-${line.id}`}>
                    <Input
                      id={`receive-lot-${line.id}`}
                      aria-label={`Lote ${line.product_sku}`}
                      value={lot.code}
                      onChange={(event) => changeLot(line.id, { code: event.target.value })}
                    />
                  </Field>
                  <Field label="Vence" htmlFor={`receive-exp-${line.id}`}>
                    <Input
                      id={`receive-exp-${line.id}`}
                      aria-label={`Vence ${line.product_sku}`}
                      type="date"
                      value={lot.expires}
                      onChange={(event) => changeLot(line.id, { expires: event.target.value })}
                    />
                  </Field>
                </div>
              ) : null}
            </div>
          );
        })}
      </div>
    </Dialog>
  );
}

function PaymentDialog({ order, onClose, onDone }: {
  order: PurchaseOrder | null; onClose: () => void; onDone: () => void;
}) {
  const [amount, setAmount] = useState('');
  const [method, setMethod] = useState('transfer');
  const [reference, setReference] = useState('');
  const [error, setError] = useState('');
  const open = Boolean(order);

  useEffect(() => {
    setAmount(order ? order.balance_due : '');
  }, [order]);

  const submit = () => {
    if (!order) return;
    purchasesApi.pay(order.id, { amount: amount || order.balance_due, method, reference })
      .then(onDone)
      .catch((cause: Error) => setError(cause.message));
  };

  return (
    <Dialog
      open={open}
      onOpenChange={(value) => { if (!value) onClose(); }}
      title={order ? `Registrar pago ${order.number}` : 'Registrar pago'}
      footer={
        <div className="flex justify-end gap-2">
          <Button variant="ghost" type="button" onClick={onClose}>Cerrar</Button>
          <Button type="button" onClick={submit}>Guardar pago</Button>
        </div>
      }
    >
      <div className="space-y-3">
        {error ? <ErrorBanner message={error} /> : null}
        <Field label={`Monto (saldo ${formatMoney(order?.balance_due)})`} htmlFor="payment-amount">
          <Input id="payment-amount" aria-label="Monto" type="number" step="0.01"
            value={amount} onChange={(event) => setAmount(event.target.value)} />
        </Field>
        <Field label="Método" htmlFor="payment-method">
          <Select id="payment-method" aria-label="Método" value={method}
            onChange={(event) => setMethod(event.target.value)}>
            {METHODS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </Select>
        </Field>
        <Field label="Referencia" htmlFor="payment-reference">
          <Input id="payment-reference" aria-label="Referencia" value={reference}
            onChange={(event) => setReference(event.target.value)} />
        </Field>
      </div>
    </Dialog>
  );
}

type LineDraft = { product: string; quantity: string; unit_cost: string; lot_code: string; expires_on: string };

function CreatePurchaseDialog({ open, onClose, onDone, suppliers, warehouses, products }: {
  open: boolean;
  onClose: () => void;
  onDone: () => void;
  suppliers: { id: string; name: string }[];
  warehouses: { id: string; name: string }[];
  products: { id: string; name: string; sku: string; track_batches: boolean }[];
}) {
  const [supplier, setSupplier] = useState('');
  const [warehouse, setWarehouse] = useState('');
  const [dueDate, setDueDate] = useState('');
  const [notes, setNotes] = useState('');
  const [lines, setLines] = useState<LineDraft[]>([{ product: '', quantity: '1', unit_cost: '0', lot_code: '', expires_on: '' }]);
  const [error, setError] = useState('');

  const update = (index: number, patch: Partial<LineDraft>) =>
    setLines((current) => current.map((line, position) => position === index ? { ...line, ...patch } : line));

  const submit = () => {
    const payload = {
      supplier, warehouse,
      ...(dueDate ? { due_date: dueDate } : {}),
      notes,
      lines: lines.filter((line) => line.product).map((line) => ({
        product: line.product,
        quantity: line.quantity,
        unit_cost: line.unit_cost,
        ...(line.lot_code ? { lot_code: line.lot_code } : {}),
        ...(line.expires_on ? { expires_on: line.expires_on } : {}),
      })),
    };
    if (!payload.supplier || !payload.warehouse || payload.lines.length === 0) {
      setError('Completa proveedor, bodega y al menos una línea.');
      return;
    }
    purchasesApi.create(payload).then(onDone).catch((cause: Error) => setError(cause.message));
  };

  return (
    <Dialog open={open} onOpenChange={(value) => { if (!value) onClose(); }}
      title="Nueva compra" wide
      footer={<div className="flex justify-end gap-2">
        <Button variant="ghost" type="button" onClick={onClose}>Cerrar</Button>
        <Button type="button" onClick={submit}>Crear compra</Button>
      </div>}>
      <div className="space-y-3">
        {error ? <ErrorBanner message={error} /> : null}
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Proveedor" htmlFor="purchase-supplier">
            <Select id="purchase-supplier" value={supplier}
              onChange={(event) => setSupplier(event.target.value)}>
              <option value="">Selecciona</option>
              {suppliers.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </Select>
          </Field>
          <Field label="Bodega" htmlFor="purchase-warehouse">
            <Select id="purchase-warehouse" value={warehouse}
              onChange={(event) => setWarehouse(event.target.value)}>
              <option value="">Selecciona</option>
              {warehouses.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </Select>
          </Field>
          <Field label="Vencimiento del pago" htmlFor="purchase-due">
            <Input id="purchase-due" type="date" value={dueDate}
              onChange={(event) => setDueDate(event.target.value)} />
          </Field>
          <Field label="Notas" htmlFor="purchase-notes">
            <Textarea id="purchase-notes" value={notes}
              onChange={(event) => setNotes(event.target.value)} />
          </Field>
        </div>
        {lines.map((line, index) => {
          const product = products.find((item) => item.id === line.product);
          return (
            <div key={index} className="grid gap-2 rounded-card border border-line p-3 sm:grid-cols-5">
              <Field label="Producto" htmlFor={`purchase-line-${index}`}>
                <Select id={`purchase-line-${index}`} value={line.product}
                  onChange={(event) => update(index, { product: event.target.value })}>
                  <option value="">Selecciona</option>
                  {products.map((item) => (
                    <option key={item.id} value={item.id}>{item.sku} · {item.name}</option>
                  ))}
                </Select>
              </Field>
              <Field label="Cantidad" htmlFor={`purchase-qty-${index}`}>
                <Input id={`purchase-qty-${index}`} type="number" step="0.001" value={line.quantity}
                  onChange={(event) => update(index, { quantity: event.target.value })} />
              </Field>
              <Field label="Costo unitario" htmlFor={`purchase-cost-${index}`}>
                <Input id={`purchase-cost-${index}`} type="number" step="0.01" value={line.unit_cost}
                  onChange={(event) => update(index, { unit_cost: event.target.value })} />
              </Field>
              {product?.track_batches ? (
                <>
                  <Field label="Lote" htmlFor={`purchase-lot-${index}`}>
                    <Input id={`purchase-lot-${index}`} value={line.lot_code}
                      onChange={(event) => update(index, { lot_code: event.target.value })} />
                  </Field>
                  <Field label="Vence" htmlFor={`purchase-exp-${index}`}>
                    <Input id={`purchase-exp-${index}`} type="date" value={line.expires_on}
                      onChange={(event) => update(index, { expires_on: event.target.value })} />
                  </Field>
                </>
              ) : <span />}
            </div>
          );
        })}
        <Button variant="secondary" type="button"
          onClick={() => setLines((current) => [...current, { product: '', quantity: '1', unit_cost: '0', lot_code: '', expires_on: '' }])}>
          Agregar línea
        </Button>
      </div>
    </Dialog>
  );
}
