import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';

import { ApiError } from '../../api/client';
import { queryKeys } from '../../api/queryKeys';
import { billingApi, publicAccountsApi } from '../../api/runtime';
import { useAuth } from '../../auth/AuthProvider';
import { Button } from '../../components/ui/Button';
import { ErrorBanner } from '../../components/ui/ErrorBanner';
import { Skeleton } from '../../components/ui/Skeleton';
import { featureSummary } from '../saas/planFormat';

function money(value: string, currency: string) {
  const amount = Number(value);
  return new Intl.NumberFormat('es-CL', {
    style: 'currency', currency, maximumFractionDigits: 0,
  }).format(Number.isFinite(amount) ? amount : 0);
}

function formatDate(value: string | null) {
  if (!value) return '—';
  return new Intl.DateTimeFormat('es-CL', {
    day: '2-digit', month: 'long', year: 'numeric',
  }).format(new Date(value));
}

const STATUS_LABEL: Record<string, string> = {
  trialing: 'En prueba',
  active: 'Activa',
  past_due: 'Pago pendiente',
  expired: 'Vencida',
  canceled: 'Cancelada',
};

export function BillingPage() {
  const { bootstrap, refreshBootstrap, logout } = useAuth();
  const queryClient = useQueryClient();
  const companyId = bootstrap?.company.id ?? '';
  const canManage = Boolean(bootstrap?.permissions.includes('subscription.manage'));
  const [checkoutUrl, setCheckoutUrl] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [selectedPlanId, setSelectedPlanId] = useState('');
  const [addonQuantity, setAddonQuantity] = useState<Record<'branches' | 'workers', number>>({
    branches: 1,
    workers: 1,
  });
  const [addonCancellationQuantity, setAddonCancellationQuantity] = useState<
    Record<'branches' | 'workers', number>
  >({ branches: 1, workers: 1 });
  const [addonCheckout, setAddonCheckout] = useState<{
    checkout_id: string;
    checkout_url: string;
    addon: string;
    quantity: number;
    prorated_amount: string;
    recurring_addition: string;
    currency: string;
    period_end: string;
  } | null>(null);
  const [invoiceDownloadError, setInvoiceDownloadError] = useState<string | null>(null);
  const [downloadingInvoiceId, setDownloadingInvoiceId] = useState<string | null>(null);
  const returnedAddonId = new URLSearchParams(window.location.search).get('complemento');

  const query = useQuery({
    queryKey: queryKeys.billing(companyId),
    queryFn: () => billingApi.snapshot(),
    enabled: Boolean(companyId),
  });

  const plansQuery = useQuery({
    queryKey: queryKeys.publicPlans(),
    queryFn: () => publicAccountsApi.plans(),
    enabled: canManage,
  });

  const invoicesQuery = useQuery({
    queryKey: queryKeys.billingInvoices(companyId),
    queryFn: () => billingApi.invoices(),
    enabled: Boolean(companyId),
  });

  const checkout = useMutation({
    mutationFn: () => billingApi.checkout(),
    onSuccess: async (data) => {
      setCheckoutUrl(data.checkout_url);
      setNotice('Mercado Pago te pedirá los datos de forma segura. AGENDA no recibe el número completo ni el CVV.');
      await queryClient.invalidateQueries({ queryKey: queryKeys.billing(companyId) });
    },
  });

  const refresh = useMutation({
    mutationFn: () => billingApi.refresh(),
    onSuccess: async (data) => {
      queryClient.setQueryData(queryKeys.billing(companyId), data);
      await refreshBootstrap();
      if (data.pending_payment_method) {
        setNotice('Mercado Pago aún confirma la tarjeta nueva. La tarjeta actual sigue activa.');
      } else if (!data.requires_payment_method) {
        setConfirming(false);
        setNotice('Método de pago actualizado correctamente.');
      }
    },
  });

  const cancel = useMutation({
    mutationFn: () => billingApi.cancel(),
    onSuccess: async (data) => {
      queryClient.setQueryData(queryKeys.billing(companyId), data);
      await refreshBootstrap();
      setNotice('Suscripción cancelada. Mantiene acceso hasta el fin del período.');
    },
  });

  const changePlan = useMutation({
    mutationFn: (planId: string) => billingApi.changePlan(planId),
    onSuccess: async (_result, planId) => {
      setSelectedPlanId(planId);
      setCheckoutUrl(null);
      await queryClient.invalidateQueries({ queryKey: queryKeys.billing(companyId) });
      await refreshBootstrap();
      setNotice('El plan de tu empresa fue actualizado.');
    },
  });

  const purchaseAddon = useMutation({
    mutationFn: ({ addon, quantity }: { addon: 'branches' | 'workers'; quantity: number }) =>
      billingApi.purchaseAddon(addon, quantity),
    onSuccess: (result) => {
      setAddonCheckout(result);
      setNotice('El cupo se habilitará después de que Mercado Pago confirme el pago.');
    },
  });

  const cancelAddon = useMutation({
    mutationFn: ({ addon, quantity }: { addon: 'branches' | 'workers'; quantity: number }) =>
      billingApi.cancelAddon(addon, quantity),
    onSuccess: async () => {
      setAddonCheckout(null);
      await queryClient.invalidateQueries({ queryKey: queryKeys.billing(companyId) });
      await refreshBootstrap();
      setNotice('La cancelación del cupo quedó programada para la próxima renovación.');
    },
  });

  useEffect(() => {
    const returned = new URLSearchParams(window.location.search).get('retorno');
    if (!returned) return;
    setConfirming(true);
    window.history.replaceState({}, '', '/facturacion');
    refresh.mutate();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!returnedAddonId) return undefined;
    window.history.replaceState({}, '', '/facturacion');
    let attempts = 0;
    const timer = window.setInterval(() => {
      attempts += 1;
      void queryClient.invalidateQueries({ queryKey: queryKeys.billing(companyId) });
      if (attempts >= 20) window.clearInterval(timer);
    }, 3000);
    return () => window.clearInterval(timer);
  }, [companyId, queryClient, returnedAddonId]);

  useEffect(() => {
    if (!confirming) return;
    let attempts = 0;
    const timer = window.setInterval(() => {
      attempts += 1;
      refresh.mutate(undefined, {
        onSettled: () => {
          if (attempts >= 12) setConfirming(false);
        },
      });
    }, 5000);
    return () => window.clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [confirming]);

  if (query.isLoading || !bootstrap) {
    return <main className="mx-auto max-w-3xl p-8"><Skeleton rows={6} /></main>;
  }

  if (query.isError) {
    return (
      <main className="mx-auto max-w-3xl p-8">
        <ErrorBanner message={
          query.error instanceof ApiError
            ? query.error.message : 'No se pudo cargar la facturación.'
        } />
      </main>
    );
  }

  const data = query.data!;
  const error = checkout.error ?? refresh.error ?? cancel.error ?? changePlan.error
    ?? purchaseAddon.error ?? cancelAddon.error;
  const plans = plansQuery.data?.results ?? [];
  const invoices = invoicesQuery.data?.results ?? [];
  const selectedPlan = plans.find((plan) => plan.id === selectedPlanId)
    ?? plans.find((plan) => plan.code === data.plan?.code);
  const canChangePlan = Boolean(
    canManage && selectedPlan && selectedPlan.code !== data.plan?.code,
  );
  const returnedCheckout = data.pending_addon_checkouts.find(
    (item) => item.id === returnedAddonId,
  );
  const addonOptions = [
    { code: 'branches' as const, label: 'Sucursales', unit: 'sucursal', plural: 'sucursales' },
    { code: 'workers' as const, label: 'Trabajadores', unit: 'trabajador', plural: 'trabajadores' },
  ];

  async function downloadInvoice(invoiceId: string) {
    setDownloadingInvoiceId(invoiceId);
    setInvoiceDownloadError(null);
    try {
      const result = await billingApi.downloadInvoice(invoiceId);
      const objectUrl = URL.createObjectURL(result.blob);
      const anchor = document.createElement('a');
      anchor.href = objectUrl;
      anchor.download = result.filename ?? 'factura.pdf';
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      setTimeout(() => URL.revokeObjectURL(objectUrl), 0);
    } catch (downloadError) {
      setInvoiceDownloadError(
        downloadError instanceof Error ? downloadError.message : 'No se pudo descargar la factura.',
      );
    } finally {
      setDownloadingInvoiceId(null);
    }
  }

  return (
    <main className="min-h-screen bg-surface px-4 py-10">
      <div className="mx-auto max-w-3xl space-y-6">
        <header className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wide text-muted">
              {bootstrap.company.display_name}
            </p>
            <h1 className="text-2xl font-bold text-ink">Facturación</h1>
          </div>
          <div className="flex gap-2">
            {!data.requires_payment_method ? (
              <Button variant="secondary" onClick={() => { window.location.href = '/'; }}>
                Volver al panel
              </Button>
            ) : null}
            <Button variant="secondary" onClick={() => logout()}>Salir</Button>
          </div>
        </header>

        {error ? (
          <ErrorBanner message={
            error instanceof ApiError ? error.message
              : 'No se pudo completar la operación.'
          } />
        ) : null}
        {notice ? (
          <p className="rounded-lg border border-line bg-panel px-4 py-3 text-sm text-ink">
            {notice}
          </p>
        ) : null}
        {returnedAddonId ? (
          <p
            role="status"
            className="rounded-lg border border-line bg-panel px-4 py-3 text-sm text-ink"
          >
            {returnedCheckout?.status === 'paid'
              ? 'Pago confirmado. Los cupos adicionales ya están activos.'
              : returnedCheckout?.status === 'failed'
                ? 'El pago no fue aprobado. No se habilitaron cupos adicionales.'
                : 'Estamos confirmando el pago. Los cupos se habilitarán cuando Mercado Pago lo apruebe.'}
          </p>
        ) : null}

        {data.requires_payment_method ? (
          <section id="payment-method" className="rounded-xl border border-brand/40 bg-brand-soft p-6">
            <h2 className="text-lg font-semibold text-ink">
              Registra una tarjeta para seguir usando los módulos de tu empresa
            </h2>
            <p className="mt-2 text-sm text-muted">
              Tu plan {data.plan?.name ?? ''} se cobrará{' '}
              {data.plan ? money(data.plan.price, data.plan.currency) : ''} al finalizar
              el período de prueba. Sin tarjeta no puedes usar la agenda, clientes, equipo ni
              los demás módulos.
            </p>
            <p className="mt-2 text-xs text-muted">
              La página pública de reservas sigue funcionando mientras regularizas el cobro.
            </p>
            <p className="mt-2 text-xs text-muted">
              El pago se registra en Mercado Pago. AGENDA no recibe el número completo ni el CVV.
            </p>
            {checkoutUrl ? (
              <a
                className="mt-4 inline-block rounded-lg bg-brand px-4 py-2 text-sm font-semibold text-white"
                href={checkoutUrl}
              >
                Continuar en Mercado Pago
              </a>
            ) : (
              <Button className="mt-4" onClick={() => checkout.mutate()} disabled={!canManage || checkout.isPending}>
                Registrar método de pago
              </Button>
            )}
            {!canManage ? (
              <p className="mt-2 text-xs text-muted">
                Solo el propietario o un administrador puede registrar la tarjeta.
              </p>
            ) : null}
            {confirming ? (
              <p className="mt-3 text-sm font-medium text-brand">Confirmando con Mercado Pago…</p>
            ) : null}
            <Button
              className="mt-3"
              variant="secondary"
              onClick={() => { setConfirming(true); refresh.mutate(); }}
              disabled={refresh.isPending}
            >
              Ya registré mi tarjeta
            </Button>
          </section>
        ) : null}

        <section id="subscription" className="rounded-xl border border-line bg-panel p-6">
          <h2 className="text-lg font-semibold text-ink">Suscripción</h2>
          <dl className="mt-4 grid gap-4 sm:grid-cols-2">
            <div>
              <dt className="text-xs uppercase text-muted">Plan</dt>
              <dd className="text-sm font-medium text-ink">
                {data.plan?.name ?? 'Sin plan'}
                {data.plan ? ` · ${money(data.plan.price, data.plan.currency)}` : ''}
              </dd>
            </div>
            <div>
              <dt className="text-xs uppercase text-muted">Estado</dt>
              <dd className="text-sm font-medium text-ink">
                {STATUS_LABEL[data.subscription_status ?? ''] ?? data.subscription_status ?? '—'}
                {data.days_remaining !== null ? ` · ${data.days_remaining} días` : ''}
              </dd>
            </div>
            <div>
              <dt className="text-xs uppercase text-muted">Próximo cobro</dt>
              <dd className="text-sm font-medium text-ink">{formatDate(data.next_charge_at)}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase text-muted">Total recurrente</dt>
              <dd className="text-sm font-medium text-ink">
                {data.recurring_total && data.plan
                  ? `${money(data.recurring_total, data.plan.currency)} / ${data.plan.billing_period === 'yearly' ? 'año' : 'mes'}`
                  : '—'}
              </dd>
            </div>
            <div>
              <dt className="text-xs uppercase text-muted">Método de pago</dt>
              <dd className="text-sm font-medium text-ink">
                {data.card_last4
                  ? `${data.card_brand ? `${data.card_brand} · ` : ''}Tarjeta terminada en ${data.card_last4}`
                  : 'Sin tarjeta'}
              </dd>
            </div>
          </dl>
          {data.payment_method_status === 'paused' ? (
            <p className="mt-4 rounded-lg border border-warning bg-warning-soft px-4 py-3 text-sm text-warning">
              Mercado Pago pausó el cobro. Actualiza la tarjeta para evitar el bloqueo.
            </p>
          ) : null}
          {data.pending_payment_method ? (
            <p className="mt-4 rounded-lg border border-line bg-surface px-4 py-3 text-sm text-muted">
              Estamos verificando la nueva tarjeta. La tarjeta actual seguirá activa hasta que Mercado Pago la autorice.
            </p>
          ) : null}
          {canManage && !data.requires_payment_method
            && ['authorized', 'paused'].includes(data.payment_method_status ?? '') ? (
              <div className="mt-5 rounded-lg border border-line bg-surface p-4">
                <h3 className="font-semibold text-ink">Método de pago</h3>
                <p className="mt-1 text-sm text-muted">
                  Puedes cambiar la tarjeta cuando lo necesites. La actual no se reemplaza hasta que Mercado Pago autorice la nueva.
                </p>
                {checkoutUrl ? (
                  <a
                    className="mt-3 inline-block rounded-lg bg-brand px-4 py-2 text-sm font-semibold text-white"
                    href={checkoutUrl}
                  >
                    Continuar en Mercado Pago
                  </a>
                ) : (
                  <Button
                    className="mt-3"
                    variant="secondary"
                    onClick={() => checkout.mutate()}
                    disabled={checkout.isPending}
                  >
                    Actualizar tarjeta
                  </Button>
                )}
                {data.pending_payment_method ? (
                  <Button
                    className="ml-2 mt-3"
                    variant="secondary"
                    onClick={() => { setConfirming(true); refresh.mutate(); }}
                    disabled={refresh.isPending}
                  >
                    Verificar cambio
                  </Button>
                ) : null}
                <p className="mt-2 text-xs text-muted">
                  El formulario se completa en Mercado Pago. AGENDA no recibe ni almacena el número completo ni el CVV; solo muestra la marca y los últimos cuatro dígitos.
                </p>
              </div>
            ) : null}
          {canManage ? (
            <div className="mt-6 border-t border-line pt-5">
              <h3 className="font-semibold text-ink">Cambiar plan</h3>
              <p className="mt-1 text-sm text-muted">
                El nuevo precio se aplicará a los próximos cobros. No se calcula prorrateo por el
                período en curso.
              </p>
              {plansQuery.isLoading ? (
                <p className="mt-3 text-sm text-muted">Cargando planes disponibles…</p>
              ) : plansQuery.isError ? (
                <ErrorBanner message={
                  plansQuery.error instanceof ApiError
                    ? plansQuery.error.message : 'No se pudieron cargar los planes.'
                } />
              ) : plans.length ? (
                <>
                  <div className="mt-4 grid gap-3 sm:grid-cols-2">
                    {plans.map((plan) => {
                      const selected = selectedPlan?.id === plan.id;
                      const current = data.plan?.code === plan.code;
                      return (
                        <button
                          key={plan.id}
                          type="button"
                          aria-pressed={selected}
                          onClick={() => setSelectedPlanId(plan.id)}
                          className={`rounded-lg border p-4 text-left transition ${
                            selected
                              ? 'border-brand bg-brand-soft'
                              : 'border-line bg-surface hover:border-brand/50'
                          }`}
                        >
                          <span className="flex items-center justify-between gap-2">
                            <span className="font-semibold text-ink">{plan.name}</span>
                            {current ? (
                              <span className="text-xs font-medium text-brand">Plan actual</span>
                            ) : null}
                          </span>
                          <span className="mt-1 block text-sm text-ink">
                            {money(plan.price, plan.currency)} / {plan.billing_period === 'yearly' ? 'año' : 'mes'}
                          </span>
                          {plan.description ? (
                            <span className="mt-2 block text-xs text-muted">{plan.description}</span>
                          ) : null}
                          <span className="mt-2 block text-xs text-muted">
                            {featureSummary(plan)}
                          </span>
                        </button>
                      );
                    })}
                  </div>
                  {selectedPlan ? (
                    <Button
                      className="mt-4"
                      onClick={() => changePlan.mutate(selectedPlan.id)}
                      disabled={!canChangePlan || changePlan.isPending}
                    >
                      {changePlan.isPending
                        ? 'Actualizando plan…'
                        : `Cambiar a ${selectedPlan.name}`}
                    </Button>
                  ) : null}
                </>
              ) : (
                <p className="mt-3 text-sm text-muted">No hay otros planes disponibles.</p>
              )}
            </div>
          ) : null}
          {!data.requires_payment_method && canManage && data.payment_method_status !== 'cancelled' ? (
            <Button
              className="mt-5"
              variant="secondary"
              onClick={() => cancel.mutate()}
              disabled={cancel.isPending}
            >
              Cancelar suscripción
            </Button>
          ) : null}
        </section>

        <section className="rounded-xl border border-line bg-panel p-6">
          <h2 className="text-lg font-semibold text-ink">Cupos adicionales</h2>
          <p className="mt-1 text-sm text-muted">
            Compra sucursales o trabajadores sin cambiar de plan. Se cobra ahora el prorrateo
            del período restante y el precio mensual se suma a las próximas renovaciones.
          </p>
          {data.payment_method_status !== 'authorized' ? (
            <p className="mt-4 rounded-lg border border-warning bg-warning-soft px-4 py-3 text-sm text-warning">
              Para comprar cupos, primero registra una tarjeta autorizada en{' '}
              <a className="font-semibold underline" href="#payment-method">Facturación</a>.
            </p>
          ) : null}
          <div className="mt-4 grid gap-4 md:grid-cols-2">
            {addonOptions.map((option) => {
              const addon = data.addons.find((item) => item.code === option.code);
              const limit = data.plan_limits.find((item) => item.code === option.code);
              const activeQuantity = Math.max(
                0,
                (addon?.quantity ?? 0) - (addon?.cancel_at_renewal_quantity ?? 0),
              );
              const canBuy = Boolean(
                canManage && addon?.active && limit && limit.base_limit !== null
                && data.payment_method_status === 'authorized',
              );
              const cancelableQuantity = Math.max(
                0,
                (addon?.quantity ?? 0) - (addon?.cancel_at_renewal_quantity ?? 0),
              );
              return (
                <article key={option.code} className="rounded-lg border border-line bg-surface p-4">
                  <h3 className="font-semibold text-ink">{option.label}</h3>
                  <p className="mt-1 text-sm text-muted">
                    {money(addon?.unit_price_for_new_purchase ?? addon?.monthly_price ?? '0', addon?.currency ?? data.plan?.currency ?? 'CLP')}
                    {' / '}{option.unit} al mes
                  </p>
                  <p className="mt-2 text-sm text-ink">
                    {limit
                      ? `Usas ${limit.used} de ${limit.limit ?? 'sin límite'} ${option.plural}; te quedan ${limit.remaining ?? 'sin límite'}.`
                      : 'Este cupo no está incluido en tu plan.'}
                  </p>
                  <p className="mt-1 text-xs text-muted">
                    {activeQuantity} {option.plural} extra activos
                    {addon?.cancel_at_renewal_quantity
                      ? ` · ${addon.cancel_at_renewal_quantity} se cancelarán en la próxima renovación`
                      : ''}
                  </p>
                  {canManage ? (
                    <div className="mt-4 space-y-3">
                      <label className="block text-xs font-medium text-ink">
                        Cantidad a comprar
                        <select
                          className="mt-1 block w-full rounded-md border border-line bg-panel px-3 py-2 text-sm"
                          value={addonQuantity[option.code]}
                          onChange={(event) => setAddonQuantity((current) => ({
                            ...current,
                            [option.code]: Number(event.target.value),
                          }))}
                        >
                          {Array.from({ length: 10 }, (_, index) => index + 1).map((quantity) => (
                            <option key={quantity} value={quantity}>{quantity}</option>
                          ))}
                        </select>
                      </label>
                      <Button
                        onClick={() => purchaseAddon.mutate({
                          addon: option.code,
                          quantity: addonQuantity[option.code],
                        })}
                        disabled={!canBuy || purchaseAddon.isPending}
                      >
                        {purchaseAddon.isPending
                          ? 'Preparando pago…'
                          : `Comprar ${addonQuantity[option.code] === 1 ? option.unit : option.plural}`}
                      </Button>
                      {cancelableQuantity > 0 ? (
                        <>
                          <label className="block text-xs font-medium text-ink">
                            Cantidad a cancelar
                            <select
                              className="mt-1 block w-full rounded-md border border-line bg-panel px-3 py-2 text-sm"
                              value={Math.min(
                                addonCancellationQuantity[option.code],
                                cancelableQuantity,
                              )}
                              onChange={(event) => setAddonCancellationQuantity((current) => ({
                                ...current,
                                [option.code]: Number(event.target.value),
                              }))}
                            >
                              {Array.from({ length: cancelableQuantity }, (_, index) => index + 1)
                                .map((quantity) => (
                                  <option key={quantity} value={quantity}>{quantity}</option>
                                ))}
                            </select>
                          </label>
                          <Button
                            variant="secondary"
                            onClick={() => {
                              const quantity = Math.min(
                                addonCancellationQuantity[option.code],
                                cancelableQuantity,
                              );
                              if (window.confirm(
                                `¿Programar la cancelación de ${quantity} ${quantity === 1 ? option.unit : option.plural} para la próxima renovación?`,
                              )) {
                                cancelAddon.mutate({ addon: option.code, quantity });
                              }
                            }}
                            disabled={cancelAddon.isPending}
                          >
                            Programar cancelación
                          </Button>
                        </>
                      ) : null}
                    </div>
                  ) : null}
                </article>
              );
            })}
          </div>
          {!canManage ? (
            <p className="mt-3 text-xs text-muted">
              Solo el propietario o un administrador puede comprar o cancelar cupos.
            </p>
          ) : null}
          {addonCheckout ? (
            <div className="mt-4 rounded-lg border border-brand/40 bg-brand-soft p-4">
              <p className="text-sm text-ink">
                Paga ahora {money(addonCheckout.prorated_amount, addonCheckout.currency)} por{' '}
                {addonCheckout.quantity} {addonCheckout.addon === 'branches' ? 'sucursal(es)' : 'trabajador(es)'}.
                {' '}Luego se agregarán {money(addonCheckout.recurring_addition, addonCheckout.currency)} a cada renovación.
              </p>
              <a
                className="mt-3 inline-block rounded-lg bg-brand px-4 py-2 text-sm font-semibold text-white"
                href={addonCheckout.checkout_url}
              >
                Continuar al pago
              </a>
            </div>
          ) : null}
        </section>

        <section className="rounded-xl border border-line bg-panel p-6">
          <h2 className="text-lg font-semibold text-ink">Facturas</h2>
          {invoicesQuery.isLoading ? (
            <p className="mt-3 text-sm text-muted">Cargando facturas…</p>
          ) : invoicesQuery.isError ? (
            <ErrorBanner message={
              invoicesQuery.error instanceof ApiError
                ? invoicesQuery.error.message : 'No se pudieron cargar las facturas.'
            } />
          ) : invoices.length ? (
            <ul className="mt-4 divide-y divide-line">
              {invoices.map((invoice) => (
                <li key={invoice.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                  <div>
                    <p className="text-sm font-medium text-ink">
                      {invoice.number} · {money(invoice.total, invoice.currency)}
                    </p>
                    <p className="text-xs text-muted">
                      {formatDate(invoice.issued_at)} · {invoice.description}
                    </p>
                    {invoice.items.length ? (
                      <ul className="mt-2 space-y-1">
                        {invoice.items.map((item, index) => (
                          <li key={`${invoice.id}-${index}`} className="text-xs text-muted">
                            {item.quantity} × {item.description}: {money(item.total, invoice.currency)}
                          </li>
                        ))}
                      </ul>
                    ) : null}
                  </div>
                  <Button
                    variant="secondary"
                    onClick={() => void downloadInvoice(invoice.id)}
                    disabled={downloadingInvoiceId === invoice.id}
                  >
                    {downloadingInvoiceId === invoice.id ? 'Descargando…' : 'Descargar PDF'}
                  </Button>
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-3 text-sm text-muted">Todavía no hay facturas disponibles.</p>
          )}
          {invoiceDownloadError ? <ErrorBanner message={invoiceDownloadError} /> : null}
        </section>
      </div>
    </main>
  );
}
