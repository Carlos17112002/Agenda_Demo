import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { describe, expect, test } from 'vitest';

import type { Transfer } from '../../api/transfers';
import { AuthContext } from '../../auth/AuthProvider';
import { makeAuthValue, makeBootstrap } from '../../test/factories';
import { server } from '../../test/server';
import { InventoryTransfersTab } from './InventoryTransfersTab';

function renderTab() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <AuthContext.Provider
      value={makeAuthValue({
        bootstrap: makeBootstrap({ permissions: ['inventory.read', 'inventory.write'] }),
      })}
    >
      <QueryClientProvider client={client}>
        <InventoryTransfersTab />
      </QueryClientProvider>
    </AuthContext.Provider>,
  );
}

const transfer: Transfer = {
  id: 'tr-1', company: 'company-a', number: 'TR-100', from_warehouse: 'wh-1',
  from_warehouse_name: 'Central', to_warehouse: 'wh-2', to_warehouse_name: 'Anexo',
  status: 'approved', status_display: 'Aprobada', requested_at: '2026-12-01T10:00:00Z',
  approved_at: '2026-12-01T11:00:00Z', dispatched_at: null, received_at: null,
  canceled_at: null, notes: '', created_by_email: 'owner@agenda.app', created_at: '', updated_at: '',
  lines: [{
    id: 'tl-1', product: 'product-1', product_name: 'Shampoo', product_sku: 'SKU-1',
    variant: null, variant_name: null, quantity: '4.000', received_quantity: '0.000',
    unit_cost: '0.0000', serials: [],
  }],
};

function mockCatalogs() {
  server.use(
    http.get('http://api.test/api/v1/inventory/warehouses/', () =>
      HttpResponse.json({ count: 2, next: null, previous: null, results: [
        { id: 'wh-1', name: 'Central', code: 'C', active: true, branch: null },
        { id: 'wh-2', name: 'Anexo', code: 'A', active: true, branch: null },
      ] })),
    http.get('http://api.test/api/v1/inventory/products/', () =>
      HttpResponse.json({ count: 1, next: null, previous: null, results: [
        { id: 'product-1', sku: 'SKU-1', name: 'Shampoo', track_batches: false,
          track_serials: false, active: true, kind: 'stock', cost: '1000' },
      ] })),
  );
}

describe('InventoryTransfersTab', () => {
  test('muestra la etapa y despacha una transferencia aprobada', async () => {
    mockCatalogs();
    let called = false;
    server.use(
      http.get('http://api.test/api/v1/inventory/transfers/', () =>
        HttpResponse.json({ count: 1, next: null, previous: null, results: [transfer] })),
      http.post('http://api.test/api/v1/inventory/transfers/tr-1/dispatch/', () => {
        called = true;
        return HttpResponse.json({ ...transfer, status: 'dispatched', status_display: 'Despachada' });
      }),
    );
    renderTab();
    expect(await screen.findByText('TR-100')).toBeInTheDocument();
    expect(screen.getByText('Aprobada', { selector: 'span' })).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Despachar' }));
    await waitFor(() => expect(called).toBe(true));
  });

  test('recibe con diferencia y exige motivo', async () => {
    mockCatalogs();
    let payload: unknown = null;
    server.use(
      http.get('http://api.test/api/v1/inventory/transfers/', () =>
        HttpResponse.json({ count: 1, next: null, previous: null, results: [
          { ...transfer, status: 'dispatched', status_display: 'Despachada' },
        ] })),
      http.post('http://api.test/api/v1/inventory/transfers/tr-1/receive/', async ({ request }) => {
        payload = await request.json();
        return HttpResponse.json({ ...transfer, status: 'received', status_display: 'Recibida' });
      }),
    );
    renderTab();
    await userEvent.click(await screen.findByRole('button', { name: 'Recibir' }));
    const input = screen.getByLabelText('Recibir SKU-1');
    await userEvent.clear(input);
    await userEvent.type(input, '3');
    await userEvent.type(screen.getByLabelText('Motivo'), 'Faltó una caja');
    await userEvent.click(screen.getByRole('button', { name: 'Registrar recepción' }));
    await waitFor(() => expect(payload).toMatchObject({
      lines: [{ line: 'tl-1', received_quantity: '3' }],
      reason: 'Faltó una caja',
    }));
  });
});
