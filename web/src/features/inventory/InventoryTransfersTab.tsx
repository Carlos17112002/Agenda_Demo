import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';

import { queryKeys } from '../../api/queryKeys';
import { inventoryApi, transfersApi } from '../../api/runtime';
import type {
  Transfer, TransferReceiveLineInput, TransferStatus,
} from '../../api/transfers';
import { useAuth } from '../../auth/AuthProvider';
import { Button } from '../../components/ui/Button';
import { Dialog } from '../../components/ui/Dialog';
import { EmptyState } from '../../components/ui/EmptyState';
import { ErrorBanner } from '../../components/ui/ErrorBanner';
import { Field, Input, Select, Textarea } from '../../components/ui/Field';
import { Pagination } from '../../components/ui/Pagination';
import { Skeleton } from '../../components/ui/Skeleton';
import { formatQuantity } from '../../lib/format';

const PAGE_SIZE = 10;
const STATUS_LABELS: Record<TransferStatus, string> = {
  draft: 'Borrador', requested: 'Solicitada', approved: 'Aprobada',
  dispatched: 'Despachada', received: 'Recibida', canceled: 'Cancelada',
};
const STATUS_CLASS: Record<TransferStatus, string> = {
  draft: 'bg-surface text-muted',
  requested: 'bg-amber-50 text-amber-700 dark:bg-amber-950 dark:text-amber-300',
  approved: 'bg-sky-50 text-sky-700 dark:bg-sky-950 dark:text-sky-300',
  dispatched: 'bg-indigo-50 text-indigo-700 dark:bg-indigo-950 dark:text-indigo-300',
  received: 'bg-success-soft text-success',
  canceled: 'bg-red-50 text-red-700 dark:bg-red-950 dark:text-red-300',
};

export function InventoryTransfersTab() {
  const { company, can } = useAuth();
  const companyId = company?.id ?? '';
  const canWrite = can('inventory.write');
  const queryClient = useQueryClient();
  const [status, setStatus] = useState<TransferStatus | ''>('');
  const [page, setPage] = useState(1);
  const [receiving, setReceiving] = useState<Transfer | null>(null);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState('');

  const params = { page, ...(status ? { status } : {}) };
  const transfersQuery = useQuery({
    queryKey: queryKeys.transfers(companyId, params),
    queryFn: () => transfersApi.list(params),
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
    queryClient.invalidateQueries({ queryKey: ['transfers', companyId] });
    queryClient.invalidateQueries({ queryKey: ['inventory-stock', companyId] });
  };
  const action = (transfer: Transfer, name: 'request' | 'approve' | 'dispatch' | 'cancel') => {
    setError('');
    const call = name === 'cancel'
      ? transfersApi.cancel(transfer.id, 'Cancelada desde el panel')
      : transfersApi[name](transfer.id);
    call.then(refresh).catch((cause: Error) => setError(cause.message));
  };

  const transfers = transfersQuery.data?.results ?? [];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <Field label="Estado" htmlFor="transfers-status">
          <Select id="transfers-status" value={status}
            onChange={(event) => {
              setStatus(event.target.value as TransferStatus | '');
              setPage(1);
            }}>
            <option value="">Todas</option>
            {Object.entries(STATUS_LABELS).map(([value, label]) => (
              <option key={value} value={value}>{label}</option>
            ))}
          </Select>
        </Field>
        <Button type="button" onClick={() => setCreating(true)} disabled={!canWrite}>
          Nuevo traspaso
        </Button>
      </div>

      {error ? <ErrorBanner message={error} /> : null}
      {transfersQuery.isLoading ? <Skeleton rows={4} /> : null}
      {!transfersQuery.isLoading && transfers.length === 0 ? (
        <EmptyState title="Sin traspasos" description="Crea un traspaso y recórrelo por sus etapas." />
      ) : null}
      {transfers.length > 0 ? (
        <div className="space-y-3">
          {transfers.map((transfer) => (
            <article key={transfer.id} className="rounded-card border border-line bg-panel p-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <p className="font-semibold text-ink">{transfer.number}</p>
                  <p className="text-sm text-muted">
                    {transfer.from_warehouse_name} → {transfer.to_warehouse_name}
                  </p>
                </div>
                <span className={`inline-flex rounded-full px-2.5 py-1 text-[11px] font-semibold ${STATUS_CLASS[transfer.status]}`}>
                  {transfer.status_display}
                </span>
              </div>
              <ul className="mt-2 text-sm text-muted">
                {transfer.lines.map((line) => (
                  <li key={line.id}>
                    {line.product_sku} · {formatQuantity(line.quantity)} · recibido {formatQuantity(line.received_quantity)}
                  </li>
                ))}
              </ul>
              {canWrite ? (
                <div className="mt-3 flex flex-wrap gap-2">
                  {transfer.status === 'draft' ? (
                    <Button variant="secondary" type="button" onClick={() => action(transfer, 'request')}>Solicitar</Button>
                  ) : null}
                  {transfer.status === 'requested' ? (
                    <Button variant="secondary" type="button" onClick={() => action(transfer, 'approve')}>Aprobar</Button>
                  ) : null}
                  {transfer.status === 'approved' ? (
                    <Button variant="secondary" type="button" onClick={() => action(transfer, 'dispatch')}>Despachar</Button>
                  ) : null}
                  {transfer.status === 'dispatched' ? (
                    <Button variant="secondary" type="button" onClick={() => setReceiving(transfer)}>Recibir</Button>
                  ) : null}
                  {transfer.status !== 'received' && transfer.status !== 'canceled' ? (
                    <Button variant="ghost" type="button" onClick={() => action(transfer, 'cancel')}>Cancelar</Button>
                  ) : null}
                </div>
              ) : null}
            </article>
          ))}
        </div>
      ) : null}

      <Pagination page={page} pageSize={PAGE_SIZE} count={transfersQuery.data?.count ?? 0} onPage={setPage} />

      <TransferReceiveDialog transfer={receiving} onClose={() => setReceiving(null)}
        onDone={() => { setReceiving(null); refresh(); }} />
      <CreateTransferDialog open={creating} onClose={() => setCreating(false)}
        onDone={() => { setCreating(false); refresh(); }}
        warehouses={warehousesQuery.data?.results ?? []}
        products={productsQuery.data?.results ?? []} />
    </div>
  );
}

function TransferReceiveDialog({ transfer, onClose, onDone }: {
  transfer: Transfer | null; onClose: () => void; onDone: () => void;
}) {
  const [quantities, setQuantities] = useState<Record<string, string>>({});
  const [reason, setReason] = useState('');
  const [error, setError] = useState('');

  const submit = () => {
    if (!transfer) return;
    const lines: TransferReceiveLineInput[] = transfer.lines.map((line) => ({
      line: line.id,
      received_quantity: quantities[line.id] ?? line.quantity,
      ...(line.serials.length > 0 ? { serials: line.serials } : {}),
    }));
    transfersApi.receive(transfer.id, { lines, reason })
      .then(onDone)
      .catch((cause: Error) => setError(cause.message));
  };

  return (
    <Dialog open={Boolean(transfer)} onOpenChange={(value) => { if (!value) onClose(); }}
      title={transfer ? `Recibir traspaso ${transfer.number}` : 'Recibir traspaso'}
      footer={<div className="flex justify-end gap-2">
        <Button variant="ghost" type="button" onClick={onClose}>Cerrar</Button>
        <Button type="button" onClick={submit}>Registrar recepción</Button>
      </div>}>
      <div className="space-y-3">
        {error ? <ErrorBanner message={error} /> : null}
        {transfer?.lines.map((line) => (
          <Field key={line.id} label={`${line.product_name} · despachado ${formatQuantity(line.quantity)}`} htmlFor={`transfer-${line.id}`}>
            <Input id={`transfer-${line.id}`} aria-label={`Recibir ${line.product_sku}`}
              type="number" min="0" step="0.001" max={line.quantity}
              value={quantities[line.id] ?? line.quantity}
              onChange={(event) => setQuantities((current) => ({ ...current, [line.id]: event.target.value }))} />
          </Field>
        ))}
        <Field label="Motivo de la diferencia" htmlFor="transfer-reason">
          <Textarea id="transfer-reason" aria-label="Motivo" value={reason}
            onChange={(event) => setReason(event.target.value)} />
        </Field>
      </div>
    </Dialog>
  );
}

type LineDraft = { product: string; quantity: string; serials: string };

function CreateTransferDialog({ open, onClose, onDone, warehouses, products }: {
  open: boolean; onClose: () => void; onDone: () => void;
  warehouses: { id: string; name: string }[];
  products: { id: string; name: string; sku: string; track_serials: boolean }[];
}) {
  const [fromWarehouse, setFromWarehouse] = useState('');
  const [toWarehouse, setToWarehouse] = useState('');
  const [notes, setNotes] = useState('');
  const [lines, setLines] = useState<LineDraft[]>([{ product: '', quantity: '1', serials: '' }]);
  const [error, setError] = useState('');

  const submit = () => {
    const payload = {
      from_warehouse: fromWarehouse,
      to_warehouse: toWarehouse,
      notes,
      lines: lines.filter((line) => line.product).map((line) => ({
        product: line.product,
        quantity: line.quantity,
        ...(line.serials.trim()
          ? { serials: line.serials.split(/[\n,]+/).map((value) => value.trim()).filter(Boolean) }
          : {}),
      })),
    };
    if (!payload.from_warehouse || !payload.to_warehouse || payload.lines.length === 0) {
      setError('Elige bodegas y al menos una línea.');
      return;
    }
    transfersApi.create(payload).then(onDone).catch((cause: Error) => setError(cause.message));
  };

  return (
    <Dialog open={open} onOpenChange={(value) => { if (!value) onClose(); }}
      title="Nuevo traspaso" wide
      footer={<div className="flex justify-end gap-2">
        <Button variant="ghost" type="button" onClick={onClose}>Cerrar</Button>
        <Button type="button" onClick={submit}>Crear traspaso</Button>
      </div>}>
      <div className="space-y-3">
        {error ? <ErrorBanner message={error} /> : null}
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Origen" htmlFor="transfer-from">
            <Select id="transfer-from" value={fromWarehouse}
              onChange={(event) => setFromWarehouse(event.target.value)}>
              <option value="">Selecciona</option>
              {warehouses.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </Select>
          </Field>
          <Field label="Destino" htmlFor="transfer-to">
            <Select id="transfer-to" value={toWarehouse}
              onChange={(event) => setToWarehouse(event.target.value)}>
              <option value="">Selecciona</option>
              {warehouses.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </Select>
          </Field>
        </div>
        {lines.map((line, index) => {
          const product = products.find((item) => item.id === line.product);
          return (
            <div key={index} className="grid gap-2 rounded-card border border-line p-3 sm:grid-cols-3">
              <Field label="Producto" htmlFor={`transfer-line-${index}`}>
                <Select id={`transfer-line-${index}`} value={line.product}
                  onChange={(event) => setLines((current) => current.map((item, position) =>
                    position === index ? { ...item, product: event.target.value } : item))}>
                  <option value="">Selecciona</option>
                  {products.map((item) => (
                    <option key={item.id} value={item.id}>{item.sku} · {item.name}</option>
                  ))}
                </Select>
              </Field>
              <Field label="Cantidad" htmlFor={`transfer-qty-${index}`}>
                <Input id={`transfer-qty-${index}`} type="number" step="0.001" value={line.quantity}
                  onChange={(event) => setLines((current) => current.map((item, position) =>
                    position === index ? { ...item, quantity: event.target.value } : item))} />
              </Field>
              {product?.track_serials ? (
                <Field label="Series (una por línea)" htmlFor={`transfer-serials-${index}`}>
                  <Textarea id={`transfer-serials-${index}`} value={line.serials}
                    onChange={(event) => setLines((current) => current.map((item, position) =>
                      position === index ? { ...item, serials: event.target.value } : item))} />
                </Field>
              ) : <span />}
            </div>
          );
        })}
        <Field label="Notas" htmlFor="transfer-notes">
          <Textarea id="transfer-notes" value={notes}
            onChange={(event) => setNotes(event.target.value)} />
        </Field>
        <Button variant="secondary" type="button"
          onClick={() => setLines((current) => [...current, { product: '', quantity: '1', serials: '' }])}>
          Agregar línea
        </Button>
      </div>
    </Dialog>
  );
}
