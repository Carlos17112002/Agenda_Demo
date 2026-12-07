import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { describe, expect, test } from 'vitest';

import type { PurchaseOrder } from '../../api/purchases';
import { AuthContext } from '../../auth/AuthProvider';
import { makeAuthValue, makeBootstrap } from '../../test/factories';
import { server } from '../../test/server';
import { InventoryPurchasesTab } from './InventoryPurchasesTab';

function renderTab() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <AuthContext.Provider
      value={makeAuthValue({
        bootstrap: makeBootstrap({ permissions: ['inventory.read', 'purchases.read', 'purchases.write'] }),
      })}
    >
      <QueryClientProvider client={client}>
        <InventoryPurchasesTab />
      </QueryClientProvider>
    </AuthContext.Provider>,
  );
}

const line = {
  id: 'line-1', product: 'product-1', product_name: 'Shampoo', product_sku: 'SKU-1',
  variant: null, variant_name: null, quantity: '5.000', received_quantity: '2.000',
  pending_quantity: '3.000', returned_quantity: '0.000', returnable_quantity: '2.000',
  return_batches: [], return_serials: [], unit_cost: '1000.0000', lot_code: '', expires_on: null,
  subtotal: '5000.0000', track_batches: false, track_serials: false,
};

const purchase: PurchaseOrder = {
  id: 'po-1', company: 'company-a', number: 'OC-100', supplier: 'sup-1',
  supplier_name: 'Distribuidora Sur', warehouse: 'wh-1', warehouse_name: 'Central',
  status: 'partially_received', status_display: 'Recibida parcialmente',
  expected_at: null, due_date: '2026-12-15', ordered_at: '2026-12-01T10:00:00Z',
  received_at: null, canceled_at: null, notes: '', lines: [line], total: '5000.0000',
  paid_amount: '2000.00', balance_due: '3000.00', payment_status: 'partial',
  supplier_credit: '0.00', payment_status_display: 'Abonada', payments: [], supplier_returns: [],
  created_by_email: 'owner@agenda.app',
  created_at: '', updated_at: '',
};

function mockCatalogs() {
  server.use(
    http.get('http://api.test/api/v1/inventory/suppliers/', () =>
      HttpResponse.json({ count: 1, next: null, previous: null, results: [
        { id: 'sup-1', name: 'Distribuidora Sur', active: true },
      ] })),
    http.get('http://api.test/api/v1/inventory/warehouses/', () =>
      HttpResponse.json({ count: 1, next: null, previous: null, results: [
        { id: 'wh-1', name: 'Central', code: 'C', active: true, branch: null },
      ] })),
    http.get('http://api.test/api/v1/inventory/products/', () =>
      HttpResponse.json({ count: 1, next: null, previous: null, results: [
        { id: 'product-1', sku: 'SKU-1', name: 'Shampoo', track_batches: false,
          track_serials: false, active: true, kind: 'stock', cost: '1000' },
      ] })),
  );
}

describe('InventoryPurchasesTab', () => {
  test('lista compras con saldo y estado de pago', async () => {
    mockCatalogs();
    server.use(http.get('http://api.test/api/v1/purchases/', () =>
      HttpResponse.json({ count: 1, next: null, previous: null, results: [purchase] })));
    renderTab();
    expect(await screen.findByText('OC-100')).toBeInTheDocument();
    expect(screen.getByText('Distribuidora Sur')).toBeInTheDocument();
    expect(screen.getByText('Abonada', { selector: 'span' })).toBeInTheDocument();
    expect(screen.getByText('$ 3.000')).toBeInTheDocument();
  });

  test('recibe lo pendiente de una línea', async () => {
    mockCatalogs();
    let payload: unknown = null;
    server.use(
      http.get('http://api.test/api/v1/purchases/', () =>
        HttpResponse.json({ count: 1, next: null, previous: null, results: [purchase] })),
      http.post('http://api.test/api/v1/purchases/po-1/receive/', async ({ request }) => {
        payload = await request.json();
        return HttpResponse.json({ ...purchase, status: 'received', status_display: 'Recibida' });
      }),
    );
    renderTab();
    await userEvent.click(await screen.findByRole('button', { name: 'Recibir' }));
    expect(await screen.findByText('Recibir compra OC-100')).toBeInTheDocument();
    const input = screen.getByLabelText('Recibir SKU-1');
    await userEvent.clear(input);
    await userEvent.type(input, '3');
    await userEvent.click(screen.getByRole('button', { name: 'Registrar recepción' }));
    await waitFor(() => expect(payload).not.toBeNull());
    expect(payload).toMatchObject({ lines: [{ line: 'line-1', quantity: '3' }] });
  });

  test('registra un pago parcial', async () => {
    mockCatalogs();
    let payload: unknown = null;
    server.use(
      http.get('http://api.test/api/v1/purchases/', () =>
        HttpResponse.json({ count: 1, next: null, previous: null, results: [purchase] })),
      http.post('http://api.test/api/v1/purchases/po-1/payments/', async ({ request }) => {
        payload = await request.json();
        return HttpResponse.json({ id: 'pay-1' }, { status: 201 });
      }),
    );
    renderTab();
    await userEvent.click(await screen.findByRole('button', { name: 'Pagar' }));
    const amount = screen.getByLabelText('Monto');
    await userEvent.clear(amount);
    await userEvent.type(amount, '3000');
    await userEvent.click(screen.getByRole('button', { name: 'Guardar pago' }));
    await waitFor(() => expect(payload).toMatchObject({ amount: '3000' }));
  });

  test('registra devolución al proveedor con motivo y cantidad', async () => {
    mockCatalogs();
    let payload: unknown = null;
    server.use(
      http.get('http://api.test/api/v1/purchases/', () =>
        HttpResponse.json({ count: 1, next: null, previous: null, results: [purchase] })),
      http.post('http://api.test/api/v1/purchases/po-1/returns/', async ({ request }) => {
        payload = await request.json();
        return HttpResponse.json(purchase, { status: 201 });
      }),
    );
    renderTab();
    await userEvent.click(await screen.findByRole('button', { name: 'Devolver' }));
    await userEvent.type(screen.getByLabelText('Cantidad'), '1');
    await userEvent.type(screen.getByLabelText('Motivo obligatorio'), 'Producto dañado en recepción');
    await userEvent.click(screen.getByRole('button', { name: 'Registrar devolución' }));
    await waitFor(() => expect(payload).not.toBeNull());
    expect(payload).toMatchObject({
      reason: 'Producto dañado en recepción',
      lines: [{ purchase_line: 'line-1', quantity: '1' }],
    });
  });

  test('devolución por lote usa el lote recibido', async () => {
    mockCatalogs();
    let payload: unknown = null;
    const lotLine = { ...line, track_batches: true,
      return_batches: [{ id: 'batch-1', lot_code: 'L-1', returnable_quantity: '2.000' }] };
    server.use(
      http.get('http://api.test/api/v1/purchases/', () => HttpResponse.json({
        count: 1, next: null, previous: null, results: [{ ...purchase, lines: [lotLine] }],
      })),
      http.post('http://api.test/api/v1/purchases/po-1/returns/', async ({ request }) => {
        payload = await request.json();
        return HttpResponse.json(purchase, { status: 201 });
      }),
    );
    renderTab();
    await userEvent.click(await screen.findByRole('button', { name: 'Devolver' }));
    await userEvent.type(screen.getByLabelText('Cantidad'), '1');
    await userEvent.selectOptions(screen.getByLabelText('Lote'), 'batch-1');
    await userEvent.type(screen.getByLabelText('Motivo obligatorio'), 'Daño del lote');
    await userEvent.click(screen.getByRole('button', { name: 'Registrar devolución' }));
    await waitFor(() => expect(payload).toMatchObject({
      lines: [{ purchase_line: 'line-1', quantity: '1', batch: 'batch-1' }],
    }));
  });

  test('devolución de producto seriado envía las series seleccionadas', async () => {
    mockCatalogs();
    let payload: unknown = null;
    const serialLine = { ...line, track_serials: true, return_serials: ['SN-R1', 'SN-R2'] };
    server.use(
      http.get('http://api.test/api/v1/purchases/', () => HttpResponse.json({
        count: 1, next: null, previous: null, results: [{ ...purchase, lines: [serialLine] }],
      })),
      http.post('http://api.test/api/v1/purchases/po-1/returns/', async ({ request }) => {
        payload = await request.json();
        return HttpResponse.json(purchase, { status: 201 });
      }),
    );
    renderTab();
    await userEvent.click(await screen.findByRole('button', { name: 'Devolver' }));
    await userEvent.selectOptions(screen.getByLabelText('Series devueltas'), 'SN-R1');
    await userEvent.type(screen.getByLabelText('Motivo obligatorio'), 'Falla de fábrica');
    await userEvent.click(screen.getByRole('button', { name: 'Registrar devolución' }));
    await waitFor(() => expect(payload).toMatchObject({
      lines: [{ purchase_line: 'line-1', quantity: '1', serials: ['SN-R1'] }],
    }));
  });

  test('pide lote y vencimiento al recibir un producto con lotes', async () => {
    mockCatalogs();
    let payload: unknown = null;
    server.use(
      http.get('http://api.test/api/v1/purchases/', () => HttpResponse.json({
        count: 1, next: null, previous: null,
        results: [{ ...purchase, lines: [{ ...line, lot_code: 'LOTE-9', expires_on: '2027-01-31',
          track_batches: true }] }],
      })),
      http.post('http://api.test/api/v1/purchases/po-1/receive/', async ({ request }) => {
        payload = await request.json();
        return HttpResponse.json(purchase);
      }),
    );
    renderTab();
    await userEvent.click(await screen.findByRole('button', { name: 'Recibir' }));
    const lot = screen.getByLabelText('Lote SKU-1');
    expect(lot).toHaveValue('LOTE-9');
    await userEvent.clear(lot);
    await userEvent.type(lot, 'LOTE-7');
    await userEvent.click(screen.getByRole('button', { name: 'Registrar recepción' }));
    await waitFor(() => expect(payload).not.toBeNull());
    expect((payload as { lines: Record<string, unknown>[] }).lines[0]).toMatchObject({
      line: 'line-1', quantity: '3.000', lot_code: 'LOTE-7', expires_on: '2027-01-31',
    });
  });

  test('convierte las series en cantidad al recibir un producto seriado', async () => {
    mockCatalogs();
    let payload: unknown = null;
    server.use(
      http.get('http://api.test/api/v1/purchases/', () => HttpResponse.json({
        count: 1, next: null, previous: null,
        results: [{ ...purchase, lines: [{ ...line, track_serials: true }] }],
      })),
      http.post('http://api.test/api/v1/purchases/po-1/receive/', async ({ request }) => {
        payload = await request.json();
        return HttpResponse.json(purchase);
      }),
    );
    renderTab();
    await userEvent.click(await screen.findByRole('button', { name: 'Recibir' }));
    await userEvent.type(screen.getByLabelText('Series SKU-1'), 'S-1{Enter}S-2{Enter}S-3');
    await userEvent.click(screen.getByRole('button', { name: 'Registrar recepción' }));
    await waitFor(() => expect(payload).not.toBeNull());
    expect((payload as { lines: Record<string, unknown>[] }).lines[0]).toMatchObject({
      line: 'line-1', quantity: '3', serials: ['S-1', 'S-2', 'S-3'],
    });
  });
});
