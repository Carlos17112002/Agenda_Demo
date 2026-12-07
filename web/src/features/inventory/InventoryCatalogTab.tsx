import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { useForm } from 'react-hook-form';
import type { Resolver } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';

import { ApiError } from '../../api/client';
import type {
  InventoryCategory, InventoryProduct, ProductInput, ProductVariant, VariantInput,
} from '../../api/inventory';
import { queryKeys } from '../../api/queryKeys';
import { inventoryApi } from '../../api/runtime';
import { useAuth } from '../../auth/AuthProvider';
import { Button } from '../../components/ui/Button';
import { Dialog } from '../../components/ui/Dialog';
import { EmptyState } from '../../components/ui/EmptyState';
import { ErrorBanner } from '../../components/ui/ErrorBanner';
import { Field, FormRow, Input, Select } from '../../components/ui/Field';
import { Pagination } from '../../components/ui/Pagination';
import { Skeleton } from '../../components/ui/Skeleton';
import { formatMoney, formatPercent, formatQuantity } from '../../lib/format';
import { useDebouncedValue } from '../../lib/useDebouncedValue';

const money = z.string().trim().regex(/^\d+(\.\d{1,2})?$/, 'Usa un monto como 12000 o 12000.50.');
const quantity = z.string().trim().regex(/^\d+(\.\d{1,3})?$/, 'Usa una cantidad como 2 o 2.500.');

const productSchema = z.object({
  name: z.string().trim().min(2, 'Ingresa al menos 2 caracteres.').max(180, 'Máximo 180 caracteres.'),
  sku: z.string().trim().min(1, 'El SKU es obligatorio.').max(64, 'Máximo 64 caracteres.'),
  category: z.string(),
  brand: z.string().trim().max(120, 'Máximo 120 caracteres.'),
  price: money,
  cost: money,
  tax_rate: z.string().trim().regex(/^\d{1,3}(\.\d{1,2})?$/, 'Usa una tasa como 19 o 19.00.'),
  min_stock: z.union([z.literal(''), quantity]),
  max_stock: z.union([z.literal(''), quantity]),
  reorder_point: quantity,
  barcode: z.string().trim().max(64, 'Máximo 64 caracteres.'),
  active: z.boolean(),
});

type ProductFormValues = z.infer<typeof productSchema>;

type VariantFormValues = {
  name: string;
  sku: string;
  attributes: string;
  price: string;
  cost: string;
  active: boolean;
};

function parseAttributes(text: string): Record<string, string> {
  return Object.fromEntries(
    text
      .split(',')
      .map((entry) => entry.split('='))
      .filter(([key, value]) => key?.trim() && value !== undefined)
      .map(([key, value]) => [key.trim(), value.trim()]),
  );
}

function productValues(product: InventoryProduct | null): ProductFormValues {
  return {
    name: product?.name ?? '',
    sku: product?.sku ?? '',
    category: product?.category ?? '',
    brand: product?.brand ?? '',
    price: product?.price ?? '0',
    cost: product?.cost ?? '0',
    tax_rate: product?.tax_rate ?? '19.00',
    min_stock: product?.min_stock ?? '',
    max_stock: product?.max_stock ?? '',
    reorder_point: product?.reorder_point ?? '0',
    barcode: product?.barcode ?? '',
    active: product?.active ?? true,
  };
}

function CategoryManagementDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const { company } = useAuth();
  const queryClient = useQueryClient();
  const [name, setName] = useState('');
  const [parent, setParent] = useState('');
  const categories = useQuery({
    queryKey: queryKeys.inventoryCategories(company?.id ?? ''),
    queryFn: () => inventoryApi.listCategories(),
    enabled: open && Boolean(company),
  });
  const save = useMutation({
    mutationFn: (input: Pick<InventoryCategory, 'name' | 'description' | 'parent'>) => inventoryApi.createCategory(input),
    onSuccess: () => {
      if (company) void queryClient.invalidateQueries({ queryKey: queryKeys.inventoryCategories(company.id) });
      setName(''); setParent('');
    },
  });
  const roots = (categories.data?.results ?? []).filter((item) => item.parent === null);

  return <Dialog open={open} onOpenChange={onOpenChange} title="Categorías de inventario" description="Organiza productos en categorías y subcategorías.">
    {save.error ? <div className="mb-3"><ErrorBanner message={save.error instanceof Error ? save.error.message : 'No se pudo guardar la categoría.'} /></div> : null}
    <form className="space-y-3" onSubmit={(event) => { event.preventDefault(); save.mutate({ name: name.trim(), description: '', parent: parent || null }); }}>
      <Field label="Nombre" htmlFor="inventory-category-name"><Input id="inventory-category-name" minLength={2} maxLength={120} required value={name} onChange={(event) => setName(event.target.value)} /></Field>
      <Field label="Categoría padre" htmlFor="inventory-category-parent"><Select id="inventory-category-parent" value={parent} onChange={(event) => setParent(event.target.value)}><option value="">Categoría principal</option>{roots.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</Select></Field>
      <div className="flex justify-end"><Button type="submit" loading={save.isPending} disabled={!name.trim()}>Crear categoría</Button></div>
    </form>
    <div className="mt-4 border-t border-line pt-3">
      {categories.isError ? <ErrorBanner message="No se pudieron cargar las categorías." onRetry={() => void categories.refetch()} /> : null}
      <ul className="space-y-1 text-sm">{(categories.data?.results ?? []).map((item) => <li key={item.id} className="text-ink">{item.parent_name ? <span className="text-muted">{item.parent_name} / </span> : null}{item.name}</li>)}</ul>
    </div>
  </Dialog>;
}

function ProductFormDialog({
  open, product, onOpenChange, onSaved,
}: {
  open: boolean;
  product: InventoryProduct | null;
  onOpenChange: (open: boolean) => void;
  onSaved: () => void;
}) {
  const { company } = useAuth();
  const {
    register, handleSubmit, reset, formState: { errors },
  } = useForm<ProductFormValues>({
    resolver: zodResolver(productSchema) as Resolver<ProductFormValues>,
    defaultValues: productValues(product),
  });
  const categories = useQuery({
    queryKey: queryKeys.inventoryCategories(company?.id ?? ''),
    queryFn: () => inventoryApi.listCategories(),
    enabled: open && Boolean(company),
  });
  const mutation = useMutation({
    mutationFn: (input: ProductInput) =>
      product ? inventoryApi.updateProduct(product.id, input) : inventoryApi.createProduct(input),
    onSuccess: () => {
      onSaved();
      onOpenChange(false);
    },
  });

  useEffect(() => {
    if (open) {
      mutation.reset();
      reset(productValues(product));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, product, reset]);

  const onSubmit = handleSubmit((values) => {
    mutation.mutate({
      name: values.name,
      sku: values.sku,
      category: values.category || null,
      description: product?.description ?? '',
      unit: product?.unit ?? 'unit',
      cost: values.cost,
      price: values.price,
      reorder_point: values.reorder_point,
      brand: values.brand,
      tax_rate: values.tax_rate,
      min_stock: values.min_stock || null,
      max_stock: values.max_stock || null,
      track_batches: product?.track_batches ?? false,
      track_serials: product?.track_serials ?? false,
      barcode: values.barcode,
      active: values.active,
    });
  });

  return (
    <Dialog open={open} onOpenChange={onOpenChange} title={product ? 'Editar producto' : 'Nuevo producto'} wide>
      <form onSubmit={onSubmit} className="space-y-4" noValidate>
        {mutation.error ? (
          <ErrorBanner
            message={mutation.error instanceof ApiError ? mutation.error.message : 'No se pudo guardar el producto.'}
          />
        ) : null}
        <FormRow>
          <Field label="Nombre" htmlFor="catalog-name" error={errors.name?.message}>
            <Input id="catalog-name" {...register('name')} />
          </Field>
          <Field label="SKU" htmlFor="catalog-sku" error={errors.sku?.message}>
            <Input id="catalog-sku" {...register('sku')} />
          </Field>
        </FormRow>
        <Field label="Categoría o subcategoría" htmlFor="catalog-category" error={errors.category?.message}>
          <Select id="catalog-category" {...register('category')}>
            <option value="">Sin categoría</option>
            {(categories.data?.results ?? []).map((item) => <option key={item.id} value={item.id}>{item.parent_name ? `${item.parent_name} / ` : ''}{item.name}</option>)}
          </Select>
        </Field>
        <FormRow>
          <Field label="Marca" htmlFor="catalog-brand" error={errors.brand?.message}>
            <Input id="catalog-brand" {...register('brand')} />
          </Field>
          <Field label="Código de barras" htmlFor="catalog-barcode" error={errors.barcode?.message}>
            <Input id="catalog-barcode" {...register('barcode')} />
          </Field>
        </FormRow>
        <FormRow>
          <Field label="Precio" htmlFor="catalog-price" error={errors.price?.message} hint="IVA incluido.">
            <Input id="catalog-price" inputMode="decimal" {...register('price')} />
          </Field>
          <Field label="Costo" htmlFor="catalog-cost" error={errors.cost?.message}>
            <Input id="catalog-cost" inputMode="decimal" {...register('cost')} />
          </Field>
          <Field label="IVA (%)" htmlFor="catalog-tax" error={errors.tax_rate?.message}>
            <Input id="catalog-tax" inputMode="decimal" {...register('tax_rate')} />
          </Field>
        </FormRow>
        <FormRow>
          <Field label="Stock mínimo" htmlFor="catalog-min" error={errors.min_stock?.message}>
            <Input id="catalog-min" inputMode="decimal" {...register('min_stock')} />
          </Field>
          <Field label="Stock máximo" htmlFor="catalog-max" error={errors.max_stock?.message}>
            <Input id="catalog-max" inputMode="decimal" {...register('max_stock')} />
          </Field>
          <Field label="Punto de reorden" htmlFor="catalog-reorder" error={errors.reorder_point?.message}>
            <Input id="catalog-reorder" inputMode="decimal" {...register('reorder_point')} />
          </Field>
        </FormRow>
        <label className="flex items-center gap-2 text-sm text-ink">
          <input type="checkbox" className="h-4 w-4 accent-brand" {...register('active')} />
          Producto activo
        </label>
        <div className="flex justify-end gap-2 pt-2">
          <Button type="button" variant="secondary" onClick={() => onOpenChange(false)}>
            Cancelar
          </Button>
          <Button type="submit" loading={mutation.isPending} loadingLabel="Guardando…">
            Guardar producto
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

function VariantDialog({
  open, product, onOpenChange,
}: {
  open: boolean;
  product: InventoryProduct | null;
  onOpenChange: (open: boolean) => void;
}) {
  const { company } = useAuth();
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState<ProductVariant | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [formError, setFormError] = useState('');
  const [values, setValues] = useState<VariantFormValues>({
    name: '', sku: '', attributes: '', price: '', cost: '', active: true,
  });
  const variants = useQuery({
    queryKey: queryKeys.inventoryVariants(company?.id ?? '', product?.id ?? ''),
    queryFn: () => inventoryApi.listVariants(product!.id),
    enabled: Boolean(company && product),
  });
  const save = useMutation({
    mutationFn: (input: VariantInput) =>
      editing
        ? inventoryApi.updateVariant(product!.id, editing.id, input)
        : inventoryApi.createVariant(product!.id, input),
    onSuccess: () => {
      if (company && product) {
        void queryClient.invalidateQueries({
          queryKey: queryKeys.inventoryVariants(company.id, product.id),
        });
      }
      setFormOpen(false);
      setEditing(null);
    },
    onError: (error) => {
      setFormError(error instanceof ApiError ? error.message : 'No se pudo guardar la variante.');
    },
  });

  const deactivate = useMutation({
    mutationFn: (variantId: string) => inventoryApi.deleteVariant(product!.id, variantId),
    onSuccess: () => {
      if (company && product) {
        void queryClient.invalidateQueries({
          queryKey: queryKeys.inventoryVariants(company.id, product.id),
        });
      }
    },
  });

  function openForm(variant: ProductVariant | null) {
    setEditing(variant);
    setFormError('');
    save.reset();
    setValues({
      name: variant?.name ?? '',
      sku: variant?.sku ?? '',
      attributes: Object.entries(variant?.attributes ?? {}).map(([key, value]) => `${key}=${value}`).join(', '),
      price: variant?.price ?? '',
      cost: variant?.cost ?? '',
      active: variant?.active ?? true,
    });
    setFormOpen(true);
  }

  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title={`Variantes de ${product?.name ?? ''}`}
      description="Cada variante maneja su propio SKU, precio y saldo de stock."
      wide
    >
      <div className="mb-3 flex justify-end">
        <Button onClick={() => openForm(null)}>Nueva variante</Button>
      </div>
      {variants.isError ? (
        <ErrorBanner message="No se pudieron cargar las variantes." onRetry={() => void variants.refetch()} />
      ) : variants.isLoading ? (
        <Skeleton rows={3} />
      ) : (variants.data ?? []).length === 0 ? (
        <EmptyState title="Sin variantes" description="Agrega la primera variante para vender por color o talla." />
      ) : (
        <table className="w-full text-left text-sm">
          <thead className="border-b border-line text-xs uppercase tracking-wide text-muted">
            <tr>
              <th scope="col" className="p-2">Variante</th>
              <th scope="col" className="p-2">SKU</th>
              <th scope="col" className="p-2">Precio</th>
              <th scope="col" className="p-2">Estado</th>
              <th scope="col" className="p-2">Acciones</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {(variants.data ?? []).map((item) => (
              <tr key={item.id}>
                <td className="p-2">{item.name}</td>
                <td className="p-2">{item.sku}</td>
                <td className="p-2">{formatMoney(item.effective_price)}</td>
                <td className="p-2">{item.active ? 'Activa' : 'Inactiva'}</td>
                <td className="p-2">
                  <div className="flex gap-2">
                    <Button variant="secondary" onClick={() => openForm(item)}>Editar</Button>
                    <Button variant="danger" onClick={() => deactivate.mutate(item.id)}>
                      Desactivar
                    </Button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <Dialog
        open={formOpen}
        onOpenChange={setFormOpen}
        title={editing ? 'Editar variante' : 'Nueva variante'}
      >
        <form
          className="space-y-3"
          noValidate
          onSubmit={(event) => {
            event.preventDefault();
            save.mutate({
              name: values.name,
              sku: values.sku,
              attributes: parseAttributes(values.attributes),
              barcode: '',
              price: values.price || null,
              cost: values.cost || null,
              active: values.active,
            });
          }}
        >
          {formError ? <ErrorBanner message={formError} /> : null}
          <Field label="Nombre de la variante" htmlFor="variant-name">
            <Input
              id="variant-name"
              value={values.name}
              onChange={(event) => setValues({ ...values, name: event.target.value })}
            />
          </Field>
          <Field label="SKU de la variante" htmlFor="variant-sku">
            <Input
              id="variant-sku"
              value={values.sku}
              onChange={(event) => setValues({ ...values, sku: event.target.value })}
            />
          </Field>
          <Field label="Atributos" htmlFor="variant-attributes" hint="Formato clave=valor separado por comas.">
            <Input
              id="variant-attributes"
              value={values.attributes}
              onChange={(event) => setValues({ ...values, attributes: event.target.value })}
            />
          </Field>
          <FormRow>
            <Field label="Precio de la variante" htmlFor="variant-price">
              <Input
                id="variant-price"
                inputMode="decimal"
                value={values.price}
                onChange={(event) => setValues({ ...values, price: event.target.value })}
              />
            </Field>
            <Field label="Costo de la variante" htmlFor="variant-cost">
              <Input
                id="variant-cost"
                inputMode="decimal"
                value={values.cost}
                onChange={(event) => setValues({ ...values, cost: event.target.value })}
              />
            </Field>
          </FormRow>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={() => setFormOpen(false)}>
              Cancelar
            </Button>
            <Button type="submit" loading={save.isPending} loadingLabel="Guardando…">
              Guardar variante
            </Button>
          </div>
        </form>
      </Dialog>
    </Dialog>
  );
}

export function InventoryCatalogTab() {
  const { company, can } = useAuth();
  const canWrite = can('inventory.write');
  const queryClient = useQueryClient();
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(1);
  const [productFormOpen, setProductFormOpen] = useState(false);
  const [editing, setEditing] = useState<InventoryProduct | null>(null);
  const [variantProduct, setVariantProduct] = useState<InventoryProduct | null>(null);
  const [categoryDialogOpen, setCategoryDialogOpen] = useState(false);
  const debouncedSearch = useDebouncedValue(search, 300);
  const query = useQuery({
    queryKey: queryKeys.inventoryProducts(company?.id ?? '', {
      search: debouncedSearch || undefined, kind: 'stock', active: true, page,
    }),
    queryFn: () => inventoryApi.listProducts({
      search: debouncedSearch || undefined, kind: 'stock', active: true, page,
    }),
    enabled: Boolean(company),
  });
  const products = query.data?.results ?? [];

  function queryClientInvalidate(companyId: string) {
    void queryClient.invalidateQueries({
      queryKey: queryKeys.inventoryProducts(companyId, {
        search: debouncedSearch || undefined, kind: 'stock', active: true, page,
      }),
    });
  }

  return (
    <div>
      <div className="mb-4 flex flex-wrap items-end justify-between gap-2">
        <Field label="Buscar producto" htmlFor="catalog-search" className="min-w-[240px]">
          <Input
            id="catalog-search"
            value={search}
            placeholder="Nombre, SKU o código de barras"
            onChange={(event) => {
              setSearch(event.target.value);
              setPage(1);
            }}
          />
        </Field>
        {canWrite ? (
          <div className="flex gap-2"><Button variant="secondary" onClick={() => setCategoryDialogOpen(true)}>Categorías</Button><Button onClick={() => { setEditing(null); setProductFormOpen(true); }}>Nuevo producto</Button></div>
        ) : null}
      </div>

      {query.isError ? (
        <ErrorBanner message="No se pudo cargar el catálogo." onRetry={() => void query.refetch()} />
      ) : query.isLoading ? (
        <Skeleton rows={5} />
      ) : products.length === 0 ? (
        <EmptyState title="Sin productos" description="Crea el primer insumo para controlar su stock." />
      ) : (
        <>
          <div className="overflow-x-auto rounded-lg border border-line bg-panel">
            <table className="w-full min-w-[820px] text-left text-sm">
              <thead className="border-b border-line text-xs uppercase tracking-wide text-muted">
                <tr>
                  <th scope="col" className="p-3">Producto</th>
                  <th scope="col" className="p-3">Marca</th>
                  <th scope="col" className="p-3">Categoría</th>
                  <th scope="col" className="p-3">Precio</th>
                  <th scope="col" className="p-3">IVA</th>
                  <th scope="col" className="p-3">Mín / Máx</th>
                  <th scope="col" className="p-3">Estado</th>
                  <th scope="col" className="p-3">Acciones</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {products.map((item) => (
                  <tr key={item.id}>
                    <td className="p-3">
                      <p className="font-medium text-ink">{item.name}</p>
                      <p className="text-xs text-muted">{item.sku}</p>
                    </td>
                    <td className="p-3 text-ink">{item.brand || '—'}</td>
                    <td className="p-3 text-ink">{item.category_path || '—'}</td>
                    <td className="p-3 text-ink">{formatMoney(item.price)}</td>
                    <td className="p-3 text-ink">{formatPercent(item.tax_rate)}</td>
                    <td className="p-3 text-ink">
                      {`${formatQuantity(item.min_stock ?? item.reorder_point)} / ${
                        item.max_stock ? formatQuantity(item.max_stock) : '—'
                      }`}
                    </td>
                    <td className="p-3 text-ink">{item.active ? 'Activo' : 'Inactivo'}</td>
                    <td className="p-3">
                      <div className="flex flex-wrap gap-2">
                        <Button
                          variant="secondary"
                          aria-label={`Variantes de ${item.name}`}
                          onClick={() => setVariantProduct(item)}
                        >
                          Variantes
                        </Button>
                        {canWrite ? (
                          <Button
                            variant="secondary"
                            onClick={() => { setEditing(item); setProductFormOpen(true); }}
                          >
                            Editar
                          </Button>
                        ) : null}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {query.data ? <Pagination page={page} count={query.data.count} onPage={setPage} /> : null}
        </>
      )}

      <ProductFormDialog
        open={productFormOpen}
        product={editing}
        onOpenChange={setProductFormOpen}
        onSaved={() => {
          if (company) {
            queryClientInvalidate(company.id);
          }
        }}
      />
      <CategoryManagementDialog open={categoryDialogOpen} onOpenChange={setCategoryDialogOpen} />
      <VariantDialog
        open={variantProduct !== null}
        product={variantProduct}
        onOpenChange={(next) => { if (!next) setVariantProduct(null); }}
      />
    </div>
  );
}
