import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { describe, expect, test } from 'vitest';

import type { InventoryProduct, ProductVariant } from '../../api/inventory';
import { AuthContext } from '../../auth/AuthProvider';
import { makeAuthValue, makeBootstrap } from '../../test/factories';
import { server } from '../../test/server';
import { InventoryCatalogTab } from './InventoryCatalogTab';

const product: InventoryProduct = {
  id: 'product-1', company: 'company-a', kind: 'stock', kind_display: 'Insumo con stock',
  status: 'available', status_display: 'Disponible', sku: 'SKU-1', name: 'Tinte',
  description: '', category: null, category_name: null, category_path: '', unit: 'unit', unit_display: 'Unidad',
  cost: '1000.00', price: '2380.00', reorder_point: '5.000', brand: 'Marca Sur',
  tax_rate: '19.00', min_stock: '2.000', max_stock: '40.000', track_batches: false,
  track_serials: false, barcode: '', branch: null, branch_name: null, assigned_worker: null,
  assigned_worker_name: '', serial_number: '', internal_code: '', quantity: 1, purchase_date: null,
  supplier: null, supplier_name: null, warranty_until: null, notes: '', photo_url: '',
  photo_content_type: '', photo_size: 0, active: true,
  created_at: '2026-11-30T12:00:00Z', updated_at: '2026-11-30T12:00:00Z',
};

const variant: ProductVariant = {
  id: 'variant-1', company: 'company-a', product: 'product-1', name: 'Rubio / M',
  attributes: { color: 'Rubio' }, sku: 'SKU-1-RM', barcode: '', price: '2500.00',
  cost: null, effective_price: '2500.00', effective_cost: '1000.0000', active: true,
  created_at: '2026-11-30T12:00:00Z', updated_at: '2026-11-30T12:00:00Z',
};

function auth() {
  const base = makeBootstrap();
  return makeAuthValue({
    bootstrap: makeBootstrap({
      permissions: ['inventory.read', 'inventory.write'],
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
        <InventoryCatalogTab />
      </QueryClientProvider>
    </AuthContext.Provider>,
  );
}

describe('InventoryCatalogTab', () => {
  test('lista insumos con marca, IVA y mínimos', async () => {
    server.use(http.get('http://api.test/api/v1/inventory/products/', () =>
      HttpResponse.json({ count: 1, next: null, previous: null, results: [product] })));

    renderTab();

    const row = await screen.findByRole('row', { name: /Tinte/ });
    expect(within(row).getByText('Marca Sur')).toBeInTheDocument();
    expect(within(row).getByText('19 %')).toBeInTheDocument();
    expect(within(row).getByText('2 / 40')).toBeInTheDocument();
  });

  test('crea un producto con IVA y stock mínimo', async () => {
    let body: Record<string, unknown> | undefined;
    server.use(
      http.get('http://api.test/api/v1/inventory/products/', () =>
        HttpResponse.json({ count: 1, next: null, previous: null, results: [product] })),
      http.get('http://api.test/api/v1/inventory/categories/', () => HttpResponse.json({
        count: 1, next: null, previous: null,
        results: [{ id: 'category-1', company: 'company-a', name: 'Cuidado', description: '', parent: null, parent_name: null, active: true }],
      })),
      http.post('http://api.test/api/v1/inventory/products/', async ({ request }) => {
        body = (await request.json()) as Record<string, unknown>;
        return HttpResponse.json({ ...product, id: 'product-2', name: 'Brillo' }, { status: 201 });
      }),
    );
    renderTab();

    await userEvent.click(await screen.findByRole('button', { name: 'Nuevo producto' }));
    await userEvent.type(screen.getByLabelText('Nombre'), 'Brillo');
    await userEvent.type(screen.getByLabelText('SKU'), 'SKU-B');
    await userEvent.clear(screen.getByLabelText('Precio'));
    await userEvent.type(screen.getByLabelText('Precio'), '5000');
    await userEvent.type(screen.getByLabelText('Marca'), 'Norte');
    await userEvent.type(screen.getByLabelText('Stock mínimo'), '3');
    await userEvent.selectOptions(screen.getByLabelText('Categoría o subcategoría'), 'category-1');
    await userEvent.click(screen.getByRole('button', { name: 'Guardar producto' }));

    await waitFor(() => expect(body).toBeDefined());
    expect(body).toMatchObject({
      name: 'Brillo', sku: 'SKU-B', brand: 'Norte', price: '5000',
      category: 'category-1', tax_rate: '19.00', min_stock: '3',
    });
  });

  test('crea categorías y subcategorías desde el catálogo', async () => {
    let submitted: Record<string, unknown> | undefined;
    server.use(
      http.get('http://api.test/api/v1/inventory/products/', () => HttpResponse.json({ count: 0, next: null, previous: null, results: [] })),
      http.get('http://api.test/api/v1/inventory/categories/', () => HttpResponse.json({ count: 1, next: null, previous: null, results: [
        { id: 'category-1', company: 'company-a', name: 'Cuidado', description: '', parent: null, parent_name: null, active: true },
      ] })),
      http.post('http://api.test/api/v1/inventory/categories/', async ({ request }) => {
        submitted = (await request.json()) as Record<string, unknown>;
        return HttpResponse.json({ id: 'category-2', company: 'company-a', name: 'Capilar', parent: 'category-1', parent_name: 'Cuidado', active: true }, { status: 201 });
      }),
    );
    renderTab();
    await userEvent.click(await screen.findByRole('button', { name: 'Categorías' }));
    await userEvent.type(screen.getByLabelText('Nombre'), 'Capilar');
    await userEvent.selectOptions(screen.getByLabelText('Categoría padre'), 'category-1');
    await userEvent.click(screen.getByRole('button', { name: 'Crear categoría' }));
    await waitFor(() => expect(submitted).toMatchObject({ name: 'Capilar', parent: 'category-1' }));
  });

  test('agrega una variante al producto', async () => {
    let body: Record<string, unknown> | undefined;
    server.use(
      http.get('http://api.test/api/v1/inventory/products/', () =>
        HttpResponse.json({ count: 1, next: null, previous: null, results: [product] })),
      http.get('http://api.test/api/v1/inventory/products/product-1/variants/', () =>
        HttpResponse.json([])),
      http.post('http://api.test/api/v1/inventory/products/product-1/variants/', async ({ request }) => {
        body = (await request.json()) as Record<string, unknown>;
        return HttpResponse.json(variant, { status: 201 });
      }),
    );
    renderTab();

    await userEvent.click(await screen.findByRole('button', { name: 'Variantes de Tinte' }));
    await userEvent.click(await screen.findByRole('button', { name: 'Nueva variante' }));
    await userEvent.type(screen.getByLabelText('Nombre de la variante'), 'Rubio / M');
    await userEvent.type(screen.getByLabelText('SKU de la variante'), 'SKU-1-RM');
    await userEvent.type(screen.getByLabelText('Atributos'), 'color=Rubio');
    await userEvent.click(screen.getByRole('button', { name: 'Guardar variante' }));

    await waitFor(() => expect(body).toBeDefined());
    expect(body).toMatchObject({
      name: 'Rubio / M', sku: 'SKU-1-RM', attributes: { color: 'Rubio' },
    });
  });
});
