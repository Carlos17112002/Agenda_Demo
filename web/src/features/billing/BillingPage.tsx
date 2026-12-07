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

  const checkout = useMutation({
    mutationFn: () => billingApi.checkout(),
    onSuccess: (data) => {
      setCheckoutUrl(data.checkout_url);
      setNotice('Abre Mercado Pago y registra tu tarjeta.');
    },
  });

  const refresh = useMutation({
    mutationFn: () => billingApi.refresh(),
    onSuccess: async (data) => {
      queryClient.setQueryData(queryKeys.billing(companyId), data);
      await refreshBootstrap();
      if (!data.requires_payment_method) {
        setConfirming(false);
        setNotice('Método de pago registrado. Ya puedes usar el panel.');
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

  useEffect(() => {
    if (!bootstrap?.billing?.requires_payment_method) return;
    const returned = new URLSearchParams(window.location.search).get('retorno');
    if (!returned) return;
    setConfirming(true);
    window.history.replaceState({}, '', '/facturacion');
    refresh.mutate();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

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
  const error = checkout.error ?? refresh.error ?? cancel.error ?? changePlan.error;
  const plans = plansQuery.data?.results ?? [];
  const selectedPlan = plans.find((plan) => plan.id === selectedPlanId)
    ?? plans.find((plan) => plan.code === data.plan?.code);
  const canChangePlan = Boolean(
    canManage && selectedPlan && selectedPlan.code !== data.plan?.code,
  );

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

        {data.requires_payment_method ? (
          <section className="rounded-xl border border-brand/40 bg-brand-soft p-6">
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

        <section className="rounded-xl border border-line bg-panel p-6">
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
              <dt className="text-xs uppercase text-muted">Método de pago</dt>
              <dd className="text-sm font-medium text-ink">
                {data.card_last4 ? `Tarjeta terminada en ${data.card_last4}` : 'Sin tarjeta'}
              </dd>
            </div>
          </dl>
          {data.payment_method_status === 'paused' ? (
            <p className="mt-4 rounded-lg border border-warning bg-warning-soft px-4 py-3 text-sm text-warning">
              Mercado Pago pausó el cobro. Actualiza la tarjeta para evitar el bloqueo.
            </p>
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
      </div>
    </main>
  );
}
