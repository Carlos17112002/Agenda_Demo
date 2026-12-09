import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { describe, expect, test, vi } from 'vitest';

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
  card_brand: null,
  payment_method_status: null,
  pending_payment_method: false,
  days_remaining: 14,
  recurring_total: '19990.00',
  addons: [],
  pending_addon_checkouts: [],
};

const invoices = { count: 0, next: null, previous: null, results: [] };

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
      http.get('http://api.test/api/v1/subscription/invoices/', () => HttpResponse.json(invoices)),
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
      card_last4: '4242', card_brand: 'visa', payment_method_status: 'authorized',
    };
    server.use(
      http.get('http://api.test/api/v1/billing/payment-method/', () => HttpResponse.json(active)),
      http.get('http://api.test/api/v1/plans/', () => HttpResponse.json(plans)),
      http.get('http://api.test/api/v1/subscription/invoices/', () => HttpResponse.json(invoices)),
    );
    renderPage(active);
    expect(await screen.findByText(/visa · Tarjeta terminada en 4242/i)).toBeInTheDocument();
    expect(screen.getByText(/11 de diciembre de 2026/i)).toBeInTheDocument();
  });

  test('permite actualizar la tarjeta sin exponer los datos en AGENDA', async () => {
    const active: BillingSnapshot = {
      ...required, requires_payment_method: false, subscription_status: 'active',
      card_last4: '4242', card_brand: 'visa', payment_method_status: 'authorized',
    };
    server.use(
      http.get('http://api.test/api/v1/billing/payment-method/', () => HttpResponse.json(active)),
      http.get('http://api.test/api/v1/plans/', () => HttpResponse.json(plans)),
      http.get('http://api.test/api/v1/subscription/invoices/', () => HttpResponse.json(invoices)),
      http.post('http://api.test/api/v1/billing/payment-method/checkout/', () =>
        HttpResponse.json({ checkout_url: 'https://mp/replace/1', reference: 'replace-1' }, { status: 201 }),
      ),
    );
    renderPage(active);

    await userEvent.click(await screen.findByRole('button', { name: 'Actualizar tarjeta' }));

    expect(await screen.findByRole('link', { name: 'Continuar en Mercado Pago' }))
      .toHaveAttribute('href', 'https://mp/replace/1');
    expect(screen.getByText(/no recibe ni almacena el número completo ni el CVV/i))
      .toBeInTheDocument();
  });

  test('permite cambiar al plan elegido desde facturación', async () => {
    let current = required;
    let changedPlan = '';
    server.use(
      http.get('http://api.test/api/v1/billing/payment-method/', () =>
        HttpResponse.json(current),
      ),
      http.get('http://api.test/api/v1/plans/', () => HttpResponse.json(plans)),
      http.get('http://api.test/api/v1/subscription/invoices/', () => HttpResponse.json(invoices)),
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

  test('muestra límites y permite preparar el pago de cupos adicionales', async () => {
    const active: BillingSnapshot = {
      ...required,
      requires_payment_method: false,
      payment_method_status: 'authorized',
      plan_limits: [
        {
          code: 'branches', label: 'Sucursales activas', base_limit: 3, addon_quantity: 0,
          limit: 3, used: 3, remaining: 0, at_limit: true,
        },
        {
          code: 'workers', label: 'Trabajadores activos', base_limit: 10, addon_quantity: 0,
          limit: 10, used: 2, remaining: 8, at_limit: false,
        },
      ],
      addons: [
        {
          code: 'branches', name: 'Sucursales', quantity: 0,
          cancel_at_renewal_quantity: 0, monthly_price: '19990.00',
          unit_price_for_new_purchase: '19990.00', currency: 'CLP', active: true,
        },
        {
          code: 'workers', name: 'Trabajadores', quantity: 0,
          cancel_at_renewal_quantity: 0, monthly_price: '4990.00',
          unit_price_for_new_purchase: '4990.00', currency: 'CLP', active: true,
        },
      ],
    };
    server.use(
      http.get('http://api.test/api/v1/billing/payment-method/', () => HttpResponse.json(active)),
      http.get('http://api.test/api/v1/plans/', () => HttpResponse.json(plans)),
      http.get('http://api.test/api/v1/subscription/invoices/', () => HttpResponse.json(invoices)),
      http.post('http://api.test/api/v1/billing/add-ons/purchase/', () =>
        HttpResponse.json({
          checkout_id: 'checkout-1',
          checkout_url: 'https://mp/checkout/addon',
          addon: 'branches',
          quantity: 1,
          prorated_amount: '10000',
          recurring_addition: '19990',
          currency: 'CLP',
          period_end: '2026-12-11T12:00:00Z',
        }, { status: 201 }),
      ),
    );
    renderPage(active);

    expect(await screen.findByText(/te quedan 0/i)).toBeInTheDocument();
    await userEvent.click(await screen.findByRole('button', { name: 'Comprar sucursal' }));
    expect(await screen.findByRole('link', { name: 'Continuar al pago' }))
      .toHaveAttribute('href', 'https://mp/checkout/addon');
    expect(screen.getByText(/10\.000/)).toBeInTheDocument();
  });

  test('programa la cancelación de cupos para la próxima renovación', async () => {
    const active: BillingSnapshot = {
      ...required,
      requires_payment_method: false,
      payment_method_status: 'authorized',
      plan_limits: [
        {
          code: 'branches', label: 'Sucursales activas', base_limit: 3, addon_quantity: 2,
          limit: 5, used: 3, remaining: 2, at_limit: false,
        },
      ],
      addons: [{
        code: 'branches', name: 'Sucursales', quantity: 2,
        cancel_at_renewal_quantity: 0, monthly_price: '19990.00',
        unit_price_for_new_purchase: '19990.00', currency: 'CLP', active: true,
      }],
    };
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(true);
    server.use(
      http.get('http://api.test/api/v1/billing/payment-method/', () => HttpResponse.json(active)),
      http.get('http://api.test/api/v1/plans/', () => HttpResponse.json(plans)),
      http.get('http://api.test/api/v1/subscription/invoices/', () => HttpResponse.json(invoices)),
      http.post('http://api.test/api/v1/billing/add-ons/cancel/', () => HttpResponse.json({})),
    );
    renderPage(active);

    await userEvent.click(await screen.findByRole('button', { name: 'Programar cancelación' }));
    expect(await screen.findByText(/cancelación del cupo quedó programada/i)).toBeInTheDocument();
    expect(confirm).toHaveBeenCalled();
    confirm.mockRestore();
  });
});
