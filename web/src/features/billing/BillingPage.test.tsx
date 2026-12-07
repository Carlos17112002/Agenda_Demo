import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { describe, expect, test } from 'vitest';

import type { BillingSnapshot } from '../../api/types';
import { AuthContext } from '../../auth/AuthProvider';
import { makeAuthValue, makeBootstrap } from '../../test/factories';
import { server } from '../../test/server';
import { BillingPage } from './BillingPage';

const plans = {
  count: 2,
  next: null,
  previous: null,
  results: [
    {
      id: 'plan-pro',
      code: 'pro',
      name: 'Pro',
      description: 'Para equipos en crecimiento',
      price: '19990.00',
      currency: 'CLP',
      billing_period: 'monthly' as const,
      trial_days: 14,
      is_default: true,
      features: [],
    },
    {
      id: 'plan-business',
      code: 'business',
      name: 'Empresa',
      description: 'Para operaciones con varias sucursales',
      price: '29990.00',
      currency: 'CLP',
      billing_period: 'monthly' as const,
      trial_days: 14,
      is_default: false,
      features: [],
    },
  ],
};

const required: BillingSnapshot = {
  requires_payment_method: true,
  exempt: false,
  plan_limits: [],
  plan: { code: 'pro', name: 'Pro', price: '19990.00', currency: 'CLP', billing_period: 'monthly' },
  subscription_status: 'trialing',
  trial_ends_at: '2026-12-11T12:00:00Z',
  next_charge_at: '2026-12-11T12:00:00Z',
  card_last4: null,
  payment_method_status: null,
  days_remaining: 14,
};

function renderPage(billing = required) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const auth = makeAuthValue({ bootstrap: makeBootstrap({ billing }) });
  render(
    <AuthContext.Provider value={auth}>
      <QueryClientProvider client={queryClient}>
        <BillingPage />
      </QueryClientProvider>
    </AuthContext.Provider>,
  );
}

describe('BillingPage', () => {
  test('explica el bloqueo de módulos y muestra el enlace de Mercado Pago', async () => {
    server.use(
      http.get('http://api.test/api/v1/billing/payment-method/', () => HttpResponse.json(required)),
      http.get('http://api.test/api/v1/plans/', () => HttpResponse.json(plans)),
      http.post('http://api.test/api/v1/billing/payment-method/checkout/', () =>
        HttpResponse.json({ checkout_url: 'https://mp/checkout/1', reference: '1' }, { status: 201 }),
      ),
    );
    renderPage();
    expect(await screen.findByText(/Registra una tarjeta para seguir usando los módulos/i))
      .toBeInTheDocument();
    expect(screen.getByText(/agenda, clientes, equipo/i)).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: /Registrar método de pago/i }));
    const link = await screen.findByRole('link', { name: /Continuar en Mercado Pago/i });
    expect(link).toHaveAttribute('href', 'https://mp/checkout/1');
  });

  test('muestra tarjeta y próximo cobro cuando está activo', async () => {
    const active: BillingSnapshot = {
      ...required, requires_payment_method: false, subscription_status: 'active',
      card_last4: '4242', payment_method_status: 'authorized',
    };
    server.use(
      http.get('http://api.test/api/v1/billing/payment-method/', () => HttpResponse.json(active)),
      http.get('http://api.test/api/v1/plans/', () => HttpResponse.json(plans)),
    );
    renderPage(active);
    expect(await screen.findByText(/Tarjeta terminada en 4242/i)).toBeInTheDocument();
    expect(screen.getByText(/11 de diciembre de 2026/i)).toBeInTheDocument();
  });

  test('permite cambiar al plan elegido desde facturación', async () => {
    let current = required;
    let changedPlan = '';
    server.use(
      http.get('http://api.test/api/v1/billing/payment-method/', () =>
        HttpResponse.json(current),
      ),
      http.get('http://api.test/api/v1/plans/', () => HttpResponse.json(plans)),
      http.post('http://api.test/api/v1/subscription/change-plan/', async ({ request }) => {
        const body = await request.json() as { plan: string };
        changedPlan = body.plan;
        current = {
          ...required,
          plan: {
            code: 'business',
            name: 'Empresa',
            price: '29990.00',
            currency: 'CLP',
            billing_period: 'monthly',
          },
        };
        return HttpResponse.json({ id: 'subscription-1' });
      }),
    );
    renderPage();

    await userEvent.click(await screen.findByRole('button', { name: /Empresa/ }));
    await userEvent.click(screen.getByRole('button', { name: /Cambiar a Empresa/ }));

    expect(await screen.findByText(/Empresa ·/)).toBeInTheDocument();
    expect(changedPlan).toBe('plan-business');
  });
});
