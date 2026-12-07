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
    download: vi.fn(async (path: string, params?: unknown) => {
      calls.push({ method: 'download', path, payload: params });
      return { blob: new Blob(), filename: null };
    }),
  } as unknown as ApiClient;
  return { client, calls };
}

describe('inventory api', () => {
  test('consulta y crea categorías con jerarquía', async () => {
    const { client, calls } = fakeClient();
    const api = createInventoryApi(client);
    await api.listCategories();
    await api.createCategory({ name: 'Capilar', description: '', parent: 'category-1' });
    expect(calls.map((call) => `${call.method} ${call.path}`)).toEqual([
      'get /api/v1/inventory/categories/', 'post /api/v1/inventory/categories/',
    ]);
    expect(calls[0].payload).toEqual({ page_size: 100, active: true });
    expect(calls[1].payload).toEqual({ name: 'Capilar', description: '', parent: 'category-1' });
  });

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

  test('administra recetas de servicio por sus rutas de inventario', async () => {
    const { client, calls } = fakeClient();
    const api = createInventoryApi(client);
    await api.listServiceRecipes('service-1');
    await api.createServiceRecipe({
      service: 'service-1', branch: 'branch-1', warehouse: 'warehouse-1',
      product: 'product-1', variant: null, quantity: '0.250',
    });
    await api.updateServiceRecipe('recipe-1', { quantity: '0.500' });
    await api.deleteServiceRecipe('recipe-1');

    expect(calls.map((call) => `${call.method} ${call.path}`)).toEqual([
      'get /api/v1/inventory/service-recipes/',
      'post /api/v1/inventory/service-recipes/',
      'patch /api/v1/inventory/service-recipes/recipe-1/',
      'delete /api/v1/inventory/service-recipes/recipe-1/',
    ]);
    expect(calls[0].payload).toEqual({ service: 'service-1', page_size: 100 });
  });

  test('consulta y exporta rotación con el mismo filtro de fechas', async () => {
    const { client, calls } = fakeClient();
    const api = createInventoryApi(client);
    const params = { date_from: '2026-12-01', date_to: '2026-12-03', warehouse: 'warehouse-1' };
    await api.getRotation(params);
    await api.exportRotation(params, 'csv');
    await api.exportRotation(params, 'excel');
    await api.exportRotation(params, 'pdf');
    expect(calls.map((call) => `${call.method} ${call.path}`)).toEqual([
      'get /api/v1/inventory/stock/rotation/',
      'download /api/v1/inventory/stock/rotation/',
      'download /api/v1/inventory/stock/rotation/',
      'download /api/v1/inventory/stock/rotation/',
    ]);
    expect(calls[0].payload).toEqual(params);
    expect(calls.slice(1).map((call) => call.payload)).toEqual([
      { ...params, fmt: 'csv' }, { ...params, fmt: 'excel' }, { ...params, fmt: 'pdf' },
    ]);
  });
});
