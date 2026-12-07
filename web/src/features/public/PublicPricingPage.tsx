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

const SEALS = ['Agenda pública', 'Permisos por rol', 'Control por sucursal'];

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
  [
    '¿AGENDA sirve para varias sucursales?',
    'Sí. Puedes organizar sucursales, equipo, agenda e inventario desde una misma empresa. El límite depende del plan elegido.',
  ],
];

export function PublicPricingPage() {
  const [selected, setSelected] = useState<PublicPlan | null>(null);
  const plansQuery = useQuery({
    queryKey: queryKeys.publicPlans(),
    queryFn: () => publicAccountsApi.plans(),
  });
  const legalQuery = useQuery({
    queryKey: queryKeys.publicLegal(),
    queryFn: () => publicAccountsApi.legal(),
  });
  const plans = plansQuery.data?.results ?? [];
  const contactEmail = legalQuery.data?.contact_email.trim();
  const contactHref = contactEmail
    ? `mailto:${contactEmail}?subject=${encodeURIComponent('Consulta sobre AGENDA para varias sucursales')}`
    : null;

  return (
    <main className="min-h-screen bg-surface">
      <PublicHeader action={{ label: 'Ya tengo cuenta', to: '/login' }} />

      <section className="public-hero mx-auto max-w-6xl rounded-card px-6 py-14 sm:px-10">
        <p className="text-[11px] font-bold uppercase tracking-[0.2em] text-white/60">Planes</p>
        <h1 className="mt-3 max-w-2xl text-4xl font-extrabold tracking-tight sm:text-5xl">
          Agenda, equipo e inventario para empresas de servicios
        </h1>
        <p className="mt-4 max-w-xl text-sm leading-relaxed text-white/75">
          Organiza las reservas, el equipo y las ventas de una o varias sucursales desde un solo
          lugar. Revisa qué incluye cada plan y empieza cuando tu operación esté lista.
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
        <div className="mt-8 flex flex-wrap gap-3">
          <a
            href="#planes"
            className="inline-flex min-h-11 items-center justify-center rounded-control bg-brand px-5 py-2.5 text-sm font-bold text-brand-fg transition hover:brightness-95"
          >
            Comparar planes
          </a>
          {contactHref ? (
            <a
              href={contactHref}
              className="inline-flex min-h-11 items-center justify-center rounded-control border border-white/25 bg-white/10 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-white/15"
            >
              Consultar por varias sucursales
            </a>
          ) : null}
        </div>
      </section>

      <section
        aria-labelledby="product-fit-title"
        className="mx-auto max-w-6xl px-6 py-10"
      >
        <div className="max-w-3xl">
          <p className="text-xs font-bold uppercase tracking-[0.16em] text-brand">
            Una operación conectada
          </p>
          <h2 id="product-fit-title" className="mt-2 text-2xl font-extrabold tracking-tight text-ink">
            Diseñada para negocios que atienden por agenda
          </h2>
          <p className="mt-3 text-sm leading-relaxed text-muted">
            AGENDA reúne la atención a clientes y el trabajo diario del equipo, con herramientas
            para administrar productos y ventas cuando tu operación también los necesita.
          </p>
        </div>
        <div className="mt-6 grid gap-4 md:grid-cols-3">
          <article className="rounded-card border border-line bg-panel p-5 shadow-card">
            <h3 className="font-bold text-ink">Reservas y clientes</h3>
            <p className="mt-2 text-sm leading-relaxed text-muted">
              Publica un enlace de reservas y administra la agenda, servicios e historial de tus
              clientes.
            </p>
          </article>
          <article className="rounded-card border border-line bg-panel p-5 shadow-card">
            <h3 className="font-bold text-ink">Equipo y sucursales</h3>
            <p className="mt-2 text-sm leading-relaxed text-muted">
              Organiza personal, horarios y permisos para trabajar desde una o varias ubicaciones.
            </p>
          </article>
          <article className="rounded-card border border-line bg-panel p-5 shadow-card">
            <h3 className="font-bold text-ink">Inventario y ventas</h3>
            <p className="mt-2 text-sm leading-relaxed text-muted">
              Controla existencias, compras, ventas y caja en los módulos incluidos en tu plan.
            </p>
          </article>
        </div>
        <p className="mt-3 text-xs text-muted">
          Las funciones y límites disponibles dependen del plan seleccionado.
        </p>
      </section>

      <section aria-labelledby="workflow-title" className="mx-auto max-w-6xl px-6 pb-10">
        <h2 id="workflow-title" className="text-xl font-extrabold tracking-tight text-ink">
          De la reserva a la operación diaria
        </h2>
        <ol className="mt-4 grid gap-3 md:grid-cols-3">
          <li className="rounded-card border border-line bg-panel p-5">
            <p className="text-xs font-bold uppercase tracking-wide text-brand">01 · Reserva</p>
            <h3 className="mt-2 font-bold text-ink">El cliente elige un horario</h3>
            <p className="mt-1 text-sm leading-relaxed text-muted">
              Comparte el portal público con tus servicios, sucursales y disponibilidad.
            </p>
          </li>
          <li className="rounded-card border border-line bg-panel p-5">
            <p className="text-xs font-bold uppercase tracking-wide text-brand">02 · Atención</p>
            <h3 className="mt-2 font-bold text-ink">El equipo gestiona la agenda</h3>
            <p className="mt-1 text-sm leading-relaxed text-muted">
              Organiza horarios, clientes y cambios de reserva desde el panel.
            </p>
          </li>
          <li className="rounded-card border border-line bg-panel p-5">
            <p className="text-xs font-bold uppercase tracking-wide text-brand">03 · Control</p>
            <h3 className="mt-2 font-bold text-ink">Revisa la operación</h3>
            <p className="mt-1 text-sm leading-relaxed text-muted">
              Usa inventario, ventas y reportes cuando esos módulos estén incluidos en tu plan.
            </p>
          </li>
        </ol>
      </section>

      <section id="planes" aria-labelledby="plans-title" className="mx-auto max-w-6xl px-6 py-6">
        <div className="mb-5">
          <p className="text-xs font-bold uppercase tracking-[0.16em] text-brand">Precios claros</p>
          <h2 id="plans-title" className="mt-2 text-2xl font-extrabold tracking-tight text-ink">
            Elige el plan para tu operación
          </h2>
          <p className="mt-2 text-sm text-muted">
            Compara precio, período de prueba y funciones. Los límites de sucursales y trabajadores
            se muestran en cada plan cuando aplican.
          </p>
        </div>
        {plansQuery.isError ? (
          <ErrorBanner
            message="No pudimos cargar los planes. Reintenta para consultar los precios y contratar."
            onRetry={() => void plansQuery.refetch()}
          />
        ) : plansQuery.isLoading ? (
          <Skeleton rows={6} />
        ) : plans.length === 0 ? (
          <EmptyState
            title="Todavía no hay planes publicados"
            description={
              contactEmail
                ? 'Cuéntanos cuántas sucursales quieres organizar y te orientaremos por correo.'
                : 'Estamos preparando la contratación en línea. Vuelve pronto para consultar los planes.'
            }
            action={contactHref ? (
              <a
                href={contactHref}
                className="inline-flex min-h-10 items-center justify-center rounded-control bg-brand px-4 py-2 text-sm font-semibold text-brand-fg hover:brightness-95"
              >
                Consultar por correo
              </a>
            ) : undefined}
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
        {legalQuery.isError ? (
          <p role="status" className="mt-4 text-xs text-muted">
            No pudimos cargar los datos de contacto. Si necesitas una propuesta para varias
            sucursales, inténtalo nuevamente más tarde.
          </p>
        ) : null}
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
