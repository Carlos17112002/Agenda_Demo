import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { describe, expect, test } from 'vitest';

import type { StockBatch, StockSerial } from '../../api/inventory';
import { AuthContext } from '../../auth/AuthProvider';
import { makeAuthValue, makeBootstrap } from '../../test/factories';
import { server } from '../../test/server';
import { InventoryBatchesTab } from './InventoryBatchesTab';

function renderTab() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <AuthContext.Provider
      value={makeAuthValue({ bootstrap: makeBootstrap({ permissions: ['inventory.read'] }) })}
    >
      <QueryClientProvider client={client}>
        <InventoryBatchesTab />
      </QueryClientProvider>
    </AuthContext.Provider>,
  );
}

const batch: StockBatch = {
  id: 'batch-1', warehouse: 'warehouse-1', warehouse_name: 'Central',
  product: 'product-1', product_name: 'Tinte', product_sku: 'SKU-1',
  variant: null, variant_name: null, lot_code: 'L-2027', expires_on: '2027-01-15',
  quantity: '4.000', unit_cost: '1000.0000', active: true, expiry_status: 'expiring',
  created_at: '', updated_at: '',
};

const serial: StockSerial = {
  id: 'serial-1', warehouse: 'warehouse-1', warehouse_name: 'Central',
  product: 'product-1', product_name: 'Tinte', product_sku: 'SKU-1',
  variant: null, variant_name: null, batch: 'batch-1', lot_code: 'L-2027',
  serial: 'SN-1', status: 'sold', status_display: 'Vendida', sale: 'sale-1',
  sale_number: 'VTA-1234', created_at: '', updated_at: '',
};

describe('InventoryBatchesTab', () => {
  test('muestra lotes por vencer y vencidos', async () => {
    server.use(
      http.get('http://api.test/api/v1/inventory/batches/', ({ request }) => {
        const expired = new URL(request.url).searchParams.get('expired') === 'true';
        return HttpResponse.json({
          count: 1, next: null, previous: null,
          results: [{ ...batch, expiry_status: expired ? 'expired' : 'expiring' }],
        });
      }),
    );
    renderTab();
    expect(await screen.findByText('Por vencer (30 días)')).toBeInTheDocument();
    expect((await screen.findAllByText('L-2027')).length).toBeGreaterThan(0);
  });

  test('busca series y muestra estado y venta', async () => {
    server.use(
      http.get('http://api.test/api/v1/inventory/batches/', () =>
        HttpResponse.json({ count: 0, next: null, previous: null, results: [] })),
      http.get('http://api.test/api/v1/inventory/serials/', ({ request }) => {
        const q = new URL(request.url).searchParams.get('q');
        return HttpResponse.json({
          count: q ? 1 : 0, next: null, previous: null, results: q ? [serial] : [],
        });
      }),
    );
    renderTab();
    await userEvent.type(screen.getByPlaceholderText('Buscar número de serie'), 'SN-1');
    await waitFor(() => expect(screen.getByText('VTA-1234')).toBeInTheDocument());
    expect(screen.getByText('Vendida')).toBeInTheDocument();
    expect(screen.getByText('Central')).toBeInTheDocument();
  });
});
