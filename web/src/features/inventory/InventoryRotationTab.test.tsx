import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, within } from '@testing-library/react';
import { http, HttpResponse } from 'msw';
import { describe, expect, test } from 'vitest';

import { AuthContext } from '../../auth/AuthProvider';
import { makeAuthValue, makeBootstrap } from '../../test/factories';
import { server } from '../../test/server';
import { InventoryRotationTab } from './InventoryRotationTab';

function renderTab() {
  const base = makeBootstrap();
  const value = makeAuthValue({ bootstrap: makeBootstrap({
    permissions: ['inventory.read'],
    features: { ...base.features, inventory: true },
    modules: { ...base.modules, inventory: true },
  }) });
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<AuthContext.Provider value={value}><QueryClientProvider client={client}><InventoryRotationTab /></QueryClientProvider></AuthContext.Provider>);
}

describe('InventoryRotationTab', () => {
  test('muestra indicadores y rotación por producto', async () => {
    server.use(
      http.get('http://api.test/api/v1/inventory/warehouses/', () => HttpResponse.json({
        count: 1, next: null, previous: null,
        results: [{ id: 'warehouse-1', name: 'Central', code: 'CEN', branch: null, active: true }],
      })),
      http.get('http://api.test/api/v1/inventory/stock/rotation/', () => HttpResponse.json({
        date_from: '2026-12-01', date_to: '2026-12-30', days: 30,
        totals_by_unit: [{ unit: 'unit', consumed_quantity: '12.000', average_quantity: '8.000', turnover_ratio: '1.500' }],
        results: [{
          warehouse: 'warehouse-1', warehouse_name: 'Central', product: 'product-1',
          product_name: 'Tinte', product_sku: 'SKU-1', variant: null, variant_name: null,
          unit: 'unit', opening_quantity: '10.000', current_quantity: '6.000',
          average_quantity: '8.000', consumed_quantity: '12.000', daily_average: '0.400',
          turnover_ratio: '1.500', days_of_stock: '15.0', current_value: '6000.00',
        }],
      })),
    );
    renderTab();
    const table = await screen.findByRole('table');
    expect(within(table).getByText('Tinte')).toBeInTheDocument();
    expect(within(table).getByText('15.0 días')).toBeInTheDocument();
    expect(within(table).getByText('1.500×')).toBeInTheDocument();
  });
});
