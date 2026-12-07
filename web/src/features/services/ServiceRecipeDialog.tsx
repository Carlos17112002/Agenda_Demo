import { useEffect, useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import type { Service } from '../../api/services';
import type { InventoryProduct, ProductVariant, ServiceRecipeItem, ServiceRecipeInput } from '../../api/inventory';
import { inventoryApi } from '../../api/runtime';
import { useAuth } from '../../auth/AuthProvider';
import { Button } from '../../components/ui/Button';
import { Dialog } from '../../components/ui/Dialog';
import { ErrorBanner } from '../../components/ui/ErrorBanner';
import { Field, Input, Select } from '../../components/ui/Field';

type Props = { service: Service; open: boolean; onOpenChange: (open: boolean) => void };

export function ServiceRecipeDialog({ service, open, onOpenChange }: Props) {
  const { company, bootstrap } = useAuth();
  const queryClient = useQueryClient();
  const [branch, setBranch] = useState('');
  const [warehouse, setWarehouse] = useState('');
  const [product, setProduct] = useState('');
  const [variant, setVariant] = useState('');
  const [quantity, setQuantity] = useState('1');
  const [editing, setEditing] = useState<ServiceRecipeItem | null>(null);
  const [error, setError] = useState('');
  const recipeKey = ['service-recipes', company?.id ?? '', service.id] as const;

  useEffect(() => {
    if (!open) return;
    setBranch(''); setWarehouse(''); setProduct(''); setVariant(''); setQuantity('1'); setEditing(null); setError('');
  }, [open, service.id]);

  const recipes = useQuery({ queryKey: recipeKey, queryFn: () => inventoryApi.listServiceRecipes(service.id), enabled: open && Boolean(company) });
  const warehouses = useQuery({ queryKey: ['inventory', company?.id ?? '', 'warehouses'], queryFn: () => inventoryApi.listWarehouses(), enabled: open && Boolean(company) });
  const products = useQuery({ queryKey: ['inventory', company?.id ?? '', 'recipe-products'], queryFn: () => inventoryApi.listProducts({ active: true }), enabled: open && Boolean(company) });
  const selectedProduct = products.data?.results.find((item) => item.id === product);
  const variants = useQuery({ queryKey: ['inventory', company?.id ?? '', 'variants', product], queryFn: () => inventoryApi.listVariants(product), enabled: open && Boolean(product) });

  const branchOptions = useMemo(() => {
    const active = (bootstrap?.branches ?? []).filter((item) => item.active);
    return service.branches.length > 0 ? active.filter((item) => service.branches.includes(item.id)) : active;
  }, [bootstrap?.branches, service.branches]);
  const warehouseOptions = (warehouses.data?.results ?? []).filter((item) => item.branch === null || item.branch === (branch || null));
  const productOptions = (products.data?.results ?? []).filter((item: InventoryProduct) => item.kind === 'stock' && !item.track_serials);

  const invalidate = () => { void queryClient.invalidateQueries({ queryKey: recipeKey }); };
  const save = useMutation({
    mutationFn: (input: ServiceRecipeInput) => editing
      ? inventoryApi.updateServiceRecipe(editing.id, input)
      : inventoryApi.createServiceRecipe(input),
    onSuccess: () => { invalidate(); setEditing(null); setProduct(''); setVariant(''); setQuantity('1'); setError(''); },
    onError: (cause) => setError(cause instanceof Error ? cause.message : 'No se pudo guardar el insumo.'),
  });
  const remove = useMutation({ mutationFn: inventoryApi.deleteServiceRecipe, onSuccess: invalidate, onError: (cause) => setError(cause instanceof Error ? cause.message : 'No se pudo quitar el insumo.') });

  function startEdit(item: ServiceRecipeItem) {
    setEditing(item); setBranch(item.branch ?? ''); setWarehouse(item.warehouse); setProduct(item.product);
    setVariant(item.variant ?? ''); setQuantity(item.quantity); setError('');
  }
  function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setError('');
    if (!warehouse || !product || Number(quantity) <= 0) { setError('Completa bodega, insumo y una cantidad mayor que cero.'); return; }
    save.mutate({ service: service.id, branch: branch || null, warehouse, product, variant: variant || null, quantity });
  }

  return <Dialog open={open} onOpenChange={onOpenChange} title={`Insumos · ${service.name}`} description="La receta queda capturada al crear la cita y se descuenta del inventario al marcarla como completada." wide>
    {error ? <div className="mb-3"><ErrorBanner message={error} /></div> : null}
    <form className="grid gap-3 rounded-lg border border-line p-4 md:grid-cols-2" onSubmit={submit}>
      <Field label="Sucursal" htmlFor="recipe-branch"><Select id="recipe-branch" required={service.branches.length > 0} value={branch} onChange={(e) => { setBranch(e.target.value); setWarehouse(''); }}>
        {service.branches.length === 0 ? <option value="">Todas (receta general)</option> : null}
        {service.branches.length > 0 ? <option value="">Selecciona sucursal</option> : null}
        {branchOptions.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
      </Select></Field>
      <Field label="Bodega" htmlFor="recipe-warehouse"><Select id="recipe-warehouse" required value={warehouse} onChange={(e) => setWarehouse(e.target.value)}><option value="">Selecciona bodega</option>{warehouseOptions.map((item) => <option key={item.id} value={item.id}>{item.name}{item.branch ? ` · ${item.branch}` : ' · General'}</option>)}</Select></Field>
      <Field label="Insumo" htmlFor="recipe-product"><Select id="recipe-product" required value={product} onChange={(e) => { setProduct(e.target.value); setVariant(''); }}><option value="">Selecciona insumo</option>{productOptions.map((item) => <option key={item.id} value={item.id}>{item.sku} · {item.name}</option>)}</Select></Field>
      {selectedProduct && (variants.data?.length ?? 0) > 0 ? <Field label="Variante (opcional)" htmlFor="recipe-variant"><Select id="recipe-variant" value={variant} onChange={(e) => setVariant(e.target.value)}><option value="">Producto general</option>{(variants.data as ProductVariant[]).filter((item) => item.active).map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</Select></Field> : null}
      <Field label={`Cantidad${selectedProduct ? ` (${selectedProduct.unit_display})` : ''}`} htmlFor="recipe-quantity"><Input id="recipe-quantity" type="number" min="0.001" step="0.001" required value={quantity} onChange={(e) => setQuantity(e.target.value)} /></Field>
      <div className="flex items-end gap-2"><Button type="submit" loading={save.isPending}>{editing ? 'Guardar cambio' : 'Agregar insumo'}</Button>{editing ? <Button type="button" variant="secondary" onClick={() => { setEditing(null); setProduct(''); setVariant(''); setQuantity('1'); }}>Cancelar edición</Button> : null}</div>
    </form>
    {recipes.isError ? <div className="mt-3"><ErrorBanner message="No se pudo cargar la receta." onRetry={() => void recipes.refetch()} /></div> : null}
    <div className="mt-4 overflow-x-auto"><table className="w-full text-left text-sm"><thead><tr className="border-b border-line text-muted"><th className="py-2">Insumo</th><th>Sucursal</th><th>Bodega</th><th>Cantidad</th><th /></tr></thead><tbody className="divide-y divide-line">{(recipes.data?.results ?? []).map((item) => <tr key={item.id}><td className="py-2">{item.product_sku} · {item.product_name}{item.variant_name ? ` · ${item.variant_name}` : ''}</td><td>{item.branch_name ?? 'General'}</td><td>{item.warehouse_name}</td><td>{item.quantity} {item.unit}</td><td className="text-right"><Button variant="ghost" onClick={() => startEdit(item)}>Editar</Button><Button variant="ghost" onClick={() => remove.mutate(item.id)} loading={remove.isPending}>Quitar</Button></td></tr>)}</tbody></table>
    {(recipes.data?.results.length ?? 0) === 0 && !recipes.isPending ? <p className="py-5 text-center text-sm text-muted">Este servicio no tiene insumos configurados.</p> : null}</div>
    <p className="mt-3 text-xs text-muted">Un consumo sin stock suficiente impide completar la cita. Los productos con series individuales no admiten descuento automático.</p>
  </Dialog>;
}
