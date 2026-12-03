import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { describe, expect, test } from 'vitest';

import type { InventoryStockRow } from '../../api/inventory';
import { AuthContext } from '../../auth/AuthProvider';
import { makeAuthValue, makeBootstrap } from '../../test/factories';
import { server } from '../../test/server';
import { InventoryStockTab } from './InventoryStockTab';

const row: InventoryStockRow = {
  id: 'balance-1', warehouse: 'warehouse-1', warehouse_name: 'Central',
  product: 'product-1', product_name: 'Tinte', product_sku: 'SKU-1',
  variant: 'variant-1', variant_name: 'Rubio / M', quantity: '3.000',
  average_cost: '1000.0000', value: '3000.00', reserved: '0.000', available: '3.000',
  min_stock: '5.000', max_stock: '40.000', low_stock: true,
};

function auth() {
  const base = makeBootstrap();
  return makeAuthValue({
    bootstrap: makeBootstrap({
      permissions: ['inventory.read'],
      features: { ...base.features, inventory: true },
      modules: { ...base.modules, inventory: true },
    }),
  });
}

function renderTab() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <AuthContext.Provider value={auth()}>
      <QueryClientProvider client={client}>
        <InventoryStockTab />
      </QueryClientProvider>
    </AuthContext.Provider>,
  );
}

function handlers(urls: string[]) {
  server.use(
    http.get('http://api.test/api/v1/inventory/warehouses/', () =>
      HttpResponse.json({
        count: 1, next: null, previous: null,
        results: [{ id: 'warehouse-1', name: 'Central', code: 'CEN', branch: null, active: true }],
      })),
    http.get('http://api.test/api/v1/inventory/stock/', ({ request }) => {
      urls.push(request.url);
      return HttpResponse.json({ count: 1, next: null, previous: null, results: [row] });
    }),
  );
}

describe('InventoryStockTab', () => {
  test('muestra disponible, reservado y alerta de mínimo', async () => {
    handlers([]);
    renderTab();

    const table = await screen.findByRole('table');
    expect(within(table).getByText('Rubio / M')).toBeInTheDocument();
    expect(within(table).getAllByText('3.000')).toHaveLength(2);
    expect(within(table).getByText('0.000')).toBeInTheDocument();
    expect(within(table).getByText('Bajo mínimo')).toBeInTheDocument();
  });

  test('filtra por bodega y bajo mínimo', async () => {
    const urls: string[] = [];
    handlers(urls);
    renderTab();
    await screen.findByRole('table');

    await userEvent.click(screen.getByLabelText('Solo bajo mínimo'));
    await waitFor(() => expect(urls.at(-1)).toContain('below_reorder=true'));

    await userEvent.selectOptions(screen.getByLabelText('Bodega'), 'warehouse-1');
    await waitFor(() => expect(urls.at(-1)).toContain('warehouse=warehouse-1'));
  });
});
