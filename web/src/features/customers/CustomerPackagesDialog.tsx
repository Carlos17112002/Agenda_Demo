import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';

import { ApiError } from '../../api/client';
import type { Customer } from '../../api/customers';
import type { CustomerPackage, PaymentMethod } from '../../api/packages';
import { queryKeys } from '../../api/queryKeys';
import { packagesApi } from '../../api/runtime';
import { useAuth } from '../../auth/AuthProvider';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { Dialog } from '../../components/ui/Dialog';
import { ErrorBanner } from '../../components/ui/ErrorBanner';
import { Field, Input, Select } from '../../components/ui/Field';
import { Skeleton } from '../../components/ui/Skeleton';
import { formatMoney } from '../../lib/format';
import { formatExpiry, sessionsLabel } from '../../lib/packages';

function messageOf(error: unknown, fallback: string): string {
  return error instanceof ApiError ? error.message : fallback;
}

function statusOf(item: CustomerPackage): { label: string; tone: 'active' | 'inactive' | 'canceled' } {
  if (item.status === 'canceled') return { label: 'Anulado', tone: 'canceled' };
  if (item.sessions_remaining === 0) return { label: 'Terminado', tone: 'inactive' };
  if (item.expired) return { label: 'Vencido', tone: 'inactive' };
  return { label: 'Activo', tone: 'active' };
}

/** Balance of session plans of a customer, and the place to sell a new one. */
export function CustomerPackagesDialog({
  customer,
  onClose,
}: {
  customer: Customer;
  onClose: () => void;
}) {
  const { company, bootstrap, can } = useAuth();
  const companyId = company?.id ?? '';
  const queryClient = useQueryClient();
  const canSell = can('sales.write') && can('catalog.read') && customer.active;
  const branches = (bootstrap?.branches ?? []).filter((branch) => branch.active);
  const [planId, setPlanId] = useState('');
  const [branchId, setBranchId] = useState(branches[0]?.id ?? '');
  const [method, setMethod] = useState<PaymentMethod>('card');
  const [reference, setReference] = useState('');
  const [sellError, setSellError] = useState('');
  const [message, setMessage] = useState('');
  const [canceling, setCanceling] = useState<string | null>(null);

  const query = useQuery({
    queryKey: queryKeys.customerPackages(companyId, customer.id),
    queryFn: () => packagesApi.listForCustomer(customer.id),
    enabled: Boolean(company),
  });
  const plansQuery = useQuery({
    queryKey: [...queryKeys.sessionPackages(companyId), 'active'],
    queryFn: () => packagesApi.listAll({ active: true }),
    enabled: canSell && Boolean(company),
  });
  const purchases = query.data ?? [];
  const plans = plansQuery.data ?? [];
  const plan = plans.find((item) => item.id === planId);

  function refresh() {
    void queryClient.invalidateQueries({
      queryKey: queryKeys.customerPackages(companyId, customer.id),
    });
    void queryClient.invalidateQueries({ queryKey: ['package-options', companyId] });
    void queryClient.invalidateQueries({
      queryKey: queryKeys.customerHistory(companyId, customer.id),
    });
    void queryClient.invalidateQueries({ queryKey: ['sales', companyId] });
    void queryClient.invalidateQueries({ queryKey: ['sales-summary', companyId] });
    void queryClient.invalidateQueries({ queryKey: ['cash-summary', companyId] });
    void queryClient.invalidateQueries({ queryKey: queryKeys.cashSessions(companyId) });
  }

  const sell = useMutation({
    mutationFn: packagesApi.sell,
    onSuccess: (sold) => {
      setPlanId('');
      setReference('');
      setMessage(`Plan vendido: ${sold.name}, ${sessionsLabel(sold.session_count)}.`);
      refresh();
    },
    onError: (error) => setSellError(messageOf(error, 'No se pudo vender el plan.')),
  });

  const cancel = useMutation({
    mutationFn: (id: string) => packagesApi.cancelPurchase(id),
    onSuccess: (item) => {
      setMessage(`Plan anulado. La venta ${item.sale_number} quedó anulada.`);
      refresh();
    },
    onSettled: () => setCanceling(null),
  });

  function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setMessage('');
    if (!planId || !branchId) {
      setSellError('Elige el plan y la sucursal.');
      return;
    }
    setSellError('');
    sell.mutate({
      branch: branchId,
      customer: customer.id,
      package: planId,
      method,
      reference: reference.trim(),
    });
  }

  return (
    <Dialog
      open
      onOpenChange={(next) => {
        if (!next) onClose();
      }}
      title={`Planes de ${customer.display_name}`}
      description="Sesiones compradas y las que le quedan. Se descuentan al agendar cada cita."
      wide
    >
      {message ? (
        <p role="status" className="mb-3 rounded-md bg-success-soft px-3 py-2 text-sm text-success">
          {message}
        </p>
      ) : null}

      {query.isError ? (
        <ErrorBanner
          message="No se pudieron cargar los planes del cliente."
          onRetry={() => void query.refetch()}
        />
      ) : null}
      {cancel.isError ? (
        <ErrorBanner message={messageOf(cancel.error, 'No se pudo anular el plan.')} />
      ) : null}
      {query.isPending ? <Skeleton rows={2} /> : null}
      {query.isSuccess && purchases.length === 0 ? (
        <p className="py-4 text-center text-sm text-muted">Este cliente todavía no tiene planes.</p>
      ) : null}

      <ul className="divide-y divide-line">
        {purchases.map((item) => {
          const state = statusOf(item);
          return (
            <li key={item.id} className="py-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <p className="text-sm font-medium text-ink">{item.name}</p>
                  <p className="text-xs text-muted">{item.service_names.join(', ')}</p>
                  <p className="text-xs text-muted">
                    {formatMoney(item.price)} · {item.sale_number} ·{' '}
                    {item.expires_on ? `Vence ${formatExpiry(item.expires_on)}` : 'No vence'}
                  </p>
                </div>
                <div className="flex items-center gap-3">
                  <p className="text-sm text-ink">
                    Quedan <strong>{item.sessions_remaining}</strong> de {item.session_count}
                  </p>
                  <Badge tone={state.tone}>{state.label}</Badge>
                  {can('sales.write') && item.status === 'active' && item.sessions_used === 0 ? (
                    <Button variant="ghost" onClick={() => setCanceling(item.id)}>
                      Anular
                    </Button>
                  ) : null}
                </div>
              </div>
              {canceling === item.id ? (
                <div className="mt-2 rounded-md border border-danger/40 bg-danger-soft/40 p-3">
                  <p className="text-sm text-ink">
                    Se anulará la venta {item.sale_number} y su pago quedará como reembolsado.
                    Devuelve tú el dinero al cliente.
                  </p>
                  <div className="mt-2 flex gap-2">
                    <Button
                      variant="danger"
                      loading={cancel.isPending}
                      onClick={() => {
                        setMessage('');
                        cancel.mutate(item.id);
                      }}
                    >
                      Confirmar anulación
                    </Button>
                    <Button variant="secondary" onClick={() => setCanceling(null)}>
                      Volver
                    </Button>
                  </div>
                </div>
              ) : null}
            </li>
          );
        })}
      </ul>

      {canSell ? (
        <form
          className="mt-4 grid gap-3 rounded-lg border border-line p-4 sm:grid-cols-2"
          onSubmit={submit}
          noValidate
        >
          <h3 className="text-sm font-semibold text-ink sm:col-span-2">Vender un plan</h3>
          {plansQuery.isError ? (
            <div className="sm:col-span-2">
              <ErrorBanner
                message="No se pudieron cargar los planes a la venta."
                onRetry={() => void plansQuery.refetch()}
              />
            </div>
          ) : null}
          {plansQuery.isSuccess && plans.length === 0 ? (
            <p className="text-sm text-muted sm:col-span-2">
              No hay planes a la venta. Créalos en Servicios, con el botón «Planes de sesiones».
            </p>
          ) : (
            <>
              <Field label="Plan" htmlFor="sell-package">
                <Select
                  id="sell-package"
                  value={planId}
                  onChange={(event) => setPlanId(event.target.value)}
                >
                  <option value="">Selecciona un plan</option>
                  {plans.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.name} · {formatMoney(item.price)}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label="Sucursal de la venta" htmlFor="sell-branch">
                <Select
                  id="sell-branch"
                  value={branchId}
                  onChange={(event) => setBranchId(event.target.value)}
                >
                  {branches.map((branch) => (
                    <option key={branch.id} value={branch.id}>
                      {branch.name}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field
                label="Medio de pago"
                htmlFor="sell-method"
                hint={method === 'cash' ? 'Necesita una caja abierta en la sucursal. Se abre en la sección Caja.' : undefined}
              >
                <Select
                  id="sell-method"
                  value={method}
                  onChange={(event) => setMethod(event.target.value as PaymentMethod)}
                >
                  <option value="card">Tarjeta</option>
                  <option value="transfer">Transferencia</option>
                  <option value="cash">Efectivo</option>
                  <option value="other">Otro</option>
                </Select>
              </Field>
              <Field label="Referencia (opcional)" htmlFor="sell-reference">
                <Input
                  id="sell-reference"
                  maxLength={120}
                  placeholder="Número de comprobante"
                  value={reference}
                  onChange={(event) => setReference(event.target.value)}
                />
              </Field>
              {sellError ? (
                <div className="sm:col-span-2">
                  <ErrorBanner message={sellError} />
                </div>
              ) : null}
              <div className="sm:col-span-2">
                <Button type="submit" loading={sell.isPending} loadingLabel="Vendiendo…">
                  {plan ? `Cobrar ${formatMoney(plan.price)}` : 'Vender plan'}
                </Button>
                <p className="mt-2 text-xs text-muted">
                  Registra un pago que ya recibiste; no hace cobros a la tarjeta.
                </p>
              </div>
            </>
          )}
        </form>
      ) : null}
    </Dialog>
  );
}
