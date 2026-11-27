import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';

import { queryKeys } from '../../api/queryKeys';
import { publicAccountsApi } from '../../api/runtime';
import type { PublicPlan } from '../../api/types';
import { Button } from '../../components/ui/Button';
import { EmptyState } from '../../components/ui/EmptyState';
import { ErrorBanner } from '../../components/ui/ErrorBanner';
import { Skeleton } from '../../components/ui/Skeleton';
import { featureSummary, formatAmount } from '../saas/planFormat';
import { PublicFooter } from './PublicFooter';
import { PublicHeader } from './PublicHeader';
import { SignupDialog } from './SignupDialog';

const PERIOD_LABEL: Record<string, string> = { monthly: 'mes', yearly: 'año' };

const SEALS = ['Mercado Pago', 'Datos protegidos', 'Sin permanencia'];

const FAQ = [
  [
    '¿Cuánto dura la prueba?',
    'Cada plan indica sus días de prueba. Al terminar, debes registrar un método de pago para mantener el acceso.',
  ],
  [
    '¿Cuándo se cobra?',
    'El primer cobro ocurre al activar tu método de pago. Luego se renueva automáticamente según el período del plan.',
  ],
  [
    '¿Puedo cancelar?',
    'Sí. Cancela desde Facturación y mantienes el acceso hasta el final del período ya pagado.',
  ],
  [
    '¿AGENDA guarda mi tarjeta?',
    'No. El cobro lo procesa Mercado Pago; AGENDA solo guarda la marca, los últimos 4 dígitos y el correo del pagador.',
  ],
];

export function PublicPricingPage() {
  const [selected, setSelected] = useState<PublicPlan | null>(null);
  const plansQuery = useQuery({
    queryKey: queryKeys.publicPlans(),
    queryFn: () => publicAccountsApi.plans(),
  });
  const plans = plansQuery.data?.results ?? [];

  return (
    <main className="min-h-screen bg-surface">
      <PublicHeader action={{ label: 'Ya tengo cuenta', to: '/login' }} />

      <section className="public-hero mx-auto max-w-6xl rounded-card px-6 py-14 sm:px-10">
        <p className="text-[11px] font-bold uppercase tracking-[0.2em] text-white/60">Planes</p>
        <h1 className="mt-3 max-w-2xl text-4xl font-extrabold tracking-tight sm:text-5xl">
          Agenda para tu negocio
        </h1>
        <p className="mt-4 max-w-xl text-sm leading-relaxed text-white/75">
          Reservas, clientes, equipo, inventario y reportes en un solo panel. Elige un plan y
          activa tu cuenta desde tu correo.
        </p>
        <ul className="mt-8 flex flex-wrap gap-2">
          {SEALS.map((seal) => (
            <li
              key={seal}
              className="rounded-full border border-white/15 bg-white/10 px-3 py-1 text-[11px] font-semibold text-white/80"
            >
              {seal}
            </li>
          ))}
        </ul>
      </section>

      <section className="mx-auto max-w-6xl px-6 py-10">
        {plansQuery.isError ? (
          <ErrorBanner message="No pudimos cargar los planes. Recarga la página." />
        ) : plansQuery.isLoading ? (
          <Skeleton rows={6} />
        ) : plans.length === 0 ? (
          <EmptyState
            title="Pronto habrá planes disponibles"
            description="Estamos preparando la contratación en línea."
          />
        ) : (
          <div className="grid gap-4 md:grid-cols-3">
            {plans.map((plan, index) => {
              const recommended = plans.length === 3 && index === 1;
              return (
                <article
                  key={plan.id}
                  className={`relative flex flex-col rounded-card border bg-panel p-6 shadow-card ${
                    recommended ? 'border-brand' : 'border-line'
                  }`}
                >
                  {recommended ? (
                    <span className="absolute -top-3 left-6 rounded-full bg-brand px-3 py-1 text-[10px] font-bold uppercase tracking-wide text-brand-fg">
                      Recomendado
                    </span>
                  ) : null}
                  <h2 className="text-lg font-extrabold tracking-tight text-ink">{plan.name}</h2>
                  <p className="mt-1 text-sm text-muted">{plan.description}</p>
                  <p className="mt-5 text-3xl font-extrabold tracking-tight text-ink">
                    {formatAmount(plan)}
                    <span className="text-sm font-medium text-muted">
                      {' '}/ {PERIOD_LABEL[plan.billing_period] ?? plan.billing_period}
                    </span>
                  </p>
                  <p className="mt-1 text-[11px] font-bold uppercase tracking-[0.12em] text-muted">
                    {plan.trial_days} días de prueba
                  </p>
                  <ul className="mt-4 flex-1 space-y-2 text-sm text-ink">
                    {featureSummary(plan)
                      .split('·')
                      .map((item) => item.trim())
                      .filter((item) => item && item !== '—')
                      .map((item) => (
                        <li key={item} className="flex gap-2">
                          <span
                            className="mt-1 h-1.5 w-1.5 shrink-0 rounded-full bg-brand"
                            aria-hidden="true"
                          />
                          {item}
                        </li>
                      ))}
                  </ul>
                  <Button className="mt-6 w-full" onClick={() => setSelected(plan)}>
                    Contratar
                  </Button>
                </article>
              );
            })}
          </div>
        )}
      </section>

      <section className="mx-auto max-w-3xl px-6 pb-4">
        <h2 className="text-xl font-extrabold tracking-tight text-ink">Preguntas frecuentes</h2>
        <div className="mt-4 divide-y divide-line rounded-card border border-line bg-panel">
          {FAQ.map(([question, answer]) => (
            <details key={question} className="group px-5 py-4">
              <summary className="cursor-pointer list-none text-sm font-semibold text-ink marker:content-none">
                {question}
              </summary>
              <p className="mt-2 text-sm leading-relaxed text-muted">{answer}</p>
            </details>
          ))}
        </div>
      </section>

      <PublicFooter />
      <SignupDialog
        plan={selected}
        onOpenChange={(open) => {
          if (!open) setSelected(null);
        }}
      />
    </main>
  );
}
