import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { describe, expect, test } from 'vitest';

import type { Customer } from '../../api/customers';
import type { CustomerPackage, SessionPackage } from '../../api/packages';
import { AuthContext } from '../../auth/AuthProvider';
import { makeAuthValue } from '../../test/factories';
import { server } from '../../test/server';
import { CustomerPackagesDialog } from './CustomerPackagesDialog';

const customer = { id: 'customer-1', display_name: 'Ana Díaz', active: true } as Customer;

const plan: SessionPackage = {
  id: 'plan-1',
  company: 'company-a',
  name: 'Pack láser',
  description: '',
  session_count: 10,
  price: '150000.00',
  validity_days: 180,
  services: ['service-1'],
  service_names: ['Láser'],
  active: true,
  created_at: '2026-11-01T12:00:00Z',
  updated_at: '2026-11-01T12:00:00Z',
};

const purchase: CustomerPackage = {
  id: 'purchase-1',
  customer: 'customer-1',
  customer_name: 'Ana Díaz',
  package: 'plan-1',
  name: 'Pack láser',
  branch: 'branch-1',
  branch_name: 'Providencia',
  services: ['service-1'],
  service_names: ['Láser'],
  session_count: 10,
  sessions_used: 0,
  sessions_remaining: 10,
  session_value: '15000.00',
  price: '150000.00',
  expires_on: '2027-05-01',
  expired: false,
  status: 'active',
  status_display: 'Activo',
  sale: 'sale-1',
  sale_number: 'VTA-1',
  created_at: '2026-11-01T12:00:00Z',
};

const page = (results: unknown[]) =>
  HttpResponse.json({ count: results.length, next: null, previous: null, results });

function renderDialog(purchases: () => CustomerPackage[], permissions: string[]) {
  server.use(
    http.get('http://api.test/api/v1/customer-packages/', () => page(purchases())),
    http.get('http://api.test/api/v1/session-packages/', () => page([plan])),
  );
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <AuthContext.Provider
      value={makeAuthValue({ can: (required) => permissions.includes(String(required)) })}
    >
      <QueryClientProvider client={queryClient}>
        <CustomerPackagesDialog customer={customer} onClose={() => {}} />
      </QueryClientProvider>
    </AuthContext.Provider>,
  );
}

const SELLER = ['sales.read', 'sales.write', 'catalog.read'];

describe('CustomerPackagesDialog', () => {
  test('vende un plan y muestra el saldo', async () => {
    let purchases: CustomerPackage[] = [];
    let body: unknown;
    server.use(
      http.post('http://api.test/api/v1/customer-packages/', async ({ request }) => {
        body = await request.json();
        purchases = [purchase];
        return HttpResponse.json(purchase, { status: 201 });
      }),
    );
    renderDialog(() => purchases, SELLER);

    expect(await screen.findByText(/todavía no tiene planes/)).toBeInTheDocument();
    await screen.findByRole('option', { name: /Pack láser/ });
    await userEvent.selectOptions(screen.getByLabelText('Plan'), 'plan-1');
    await userEvent.selectOptions(screen.getByLabelText('Medio de pago'), 'transfer');
    await userEvent.click(screen.getByRole('button', { name: 'Cobrar $ 150.000' }));

    expect(await screen.findByText('Plan vendido: Pack láser, 10 sesiones.')).toBeInTheDocument();
    expect(await screen.findByText(/Vence 01-05-2027/)).toBeInTheDocument();
    expect(body).toEqual({
      branch: 'branch-1',
      customer: 'customer-1',
      package: 'plan-1',
      method: 'transfer',
      reference: '',
    });
  });

  test('muestra el motivo cuando no se puede vender', async () => {
    server.use(
      http.post('http://api.test/api/v1/customer-packages/', () =>
        HttpResponse.json({ detail: 'No hay una caja abierta en la sucursal.' }, { status: 409 }),
      ),
    );
    renderDialog(() => [], SELLER);

    await screen.findByRole('option', { name: /Pack láser/ });
    await userEvent.click(screen.getByRole('button', { name: 'Vender plan' }));
    expect(await screen.findByText('Elige el plan y la sucursal.')).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText('Plan'), 'plan-1');
    await userEvent.click(screen.getByRole('button', { name: 'Cobrar $ 150.000' }));
    expect(await screen.findByText(/No hay una caja abierta/)).toBeInTheDocument();
  });

  test('anula solo después de confirmar', async () => {
    let canceled = 0;
    server.use(
      http.post('http://api.test/api/v1/customer-packages/purchase-1/cancel/', () => {
        canceled += 1;
        return HttpResponse.json({ ...purchase, status: 'canceled' });
      }),
    );
    renderDialog(
      () => [canceled ? { ...purchase, status: 'canceled' } : purchase],
      SELLER,
    );

    await userEvent.click(await screen.findByRole('button', { name: 'Anular' }));
    expect(canceled).toBe(0);
    await userEvent.click(screen.getByRole('button', { name: 'Confirmar anulación' }));
    await waitFor(() => expect(screen.getByText('Anulado')).toBeInTheDocument());
    expect(canceled).toBe(1);
  });

  test('quien solo consulta no vende ni anula, y ve los planes terminados', async () => {
    renderDialog(
      () => [
        purchase,
        { ...purchase, id: 'purchase-2', sessions_used: 10, sessions_remaining: 0 },
        { ...purchase, id: 'purchase-3', sessions_used: 1, sessions_remaining: 9, expired: true },
      ],
      ['sales.read'],
    );

    expect(await screen.findByText('Terminado')).toBeInTheDocument();
    expect(screen.getByText('Vencido')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Anular' })).not.toBeInTheDocument();
    expect(screen.queryByText('Vender un plan')).not.toBeInTheDocument();
  });
});
