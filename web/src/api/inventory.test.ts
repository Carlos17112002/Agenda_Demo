import { describe, expect, test, vi } from 'vitest';

import type { ApiClient } from './client';
import { createInventoryApi } from './inventory';

function fakeClient() {
  const calls: { method: string; path: string; payload?: unknown }[] = [];
  const client = {
    get: vi.fn(async (path: string, params?: unknown) => {
      calls.push({ method: 'get', path, payload: params });
      return { results: [], count: 0, next: null, previous: null } as never;
    }),
    post: vi.fn(async (path: string, body?: unknown) => {
      calls.push({ method: 'post', path, payload: body });
      return {} as never;
    }),
    patch: vi.fn(async (path: string, body?: unknown) => {
      calls.push({ method: 'patch', path, payload: body });
      return {} as never;
    }),
    delete: vi.fn(async (path: string) => {
      calls.push({ method: 'delete', path });
      return undefined as never;
    }),
    download: vi.fn(),
  } as unknown as ApiClient;
  return { client, calls };
}

describe('inventory api', () => {
  test('lista productos con kind stock por defecto', async () => {
    const { client, calls } = fakeClient();
    await createInventoryApi(client).listProducts({ search: 'tinte' });
    expect(calls[0]).toEqual({
      method: 'get',
      path: '/api/v1/inventory/products/',
      payload: { search: 'tinte', kind: 'stock' },
    });
  });

  test('crea y edita variantes en la ruta anidada', async () => {
    const { client, calls } = fakeClient();
    const api = createInventoryApi(client);
    await api.createVariant('product-1', {
      name: 'Rubio / M', sku: 'SKU-RM', attributes: {}, barcode: '',
      price: null, cost: null, active: true,
    });
    await api.updateVariant('product-1', 'variant-1', { active: false });
    await api.deleteVariant('product-1', 'variant-1');

    expect(calls.map((call) => `${call.method} ${call.path}`)).toEqual([
      'post /api/v1/inventory/products/product-1/variants/',
      'patch /api/v1/inventory/products/product-1/variants/variant-1/',
      'delete /api/v1/inventory/products/product-1/variants/variant-1/',
    ]);
  });

  test('consulta stock con filtros y bodegas', async () => {
    const { client, calls } = fakeClient();
    const api = createInventoryApi(client);
    await api.listStock({ below_reorder: true, warehouse: 'w1' });
    await api.listWarehouses();

    expect(calls[0].path).toBe('/api/v1/inventory/stock/');
    expect(calls[0].payload).toEqual({ below_reorder: true, warehouse: 'w1' });
    expect(calls[1].path).toBe('/api/v1/inventory/warehouses/');
  });
});
