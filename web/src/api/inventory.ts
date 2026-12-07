import type { ApiClient } from './client';
import type { Paginated, UUID } from './types';

export type AssetStatus = 'available' | 'assigned' | 'maintenance' | 'retired';
export type ProductKind = 'stock' | 'asset';

export type InventoryCategory = {
  id: UUID;
  company: UUID;
  name: string;
  description: string;
  parent: UUID | null;
  parent_name: string | null;
  active: boolean;
};

export type InventoryProduct = {
  id: UUID;
  company: UUID;
  kind: ProductKind;
  kind_display: string;
  status: AssetStatus;
  status_display: string;
  sku: string;
  name: string;
  description: string;
  category: UUID | null;
  category_name: string | null;
  category_path: string;
  unit: string;
  unit_display: string;
  cost: string;
  price: string;
  reorder_point: string;
  brand: string;
  tax_rate: string;
  min_stock: string | null;
  max_stock: string | null;
  track_batches: boolean;
  track_serials: boolean;
  barcode: string;
  branch: UUID | null;
  branch_name: string | null;
  assigned_worker: UUID | null;
  assigned_worker_name: string;
  serial_number: string;
  internal_code: string;
  quantity: number;
  purchase_date: string | null;
  supplier: UUID | null;
  supplier_name: string | null;
  warranty_until: string | null;
  notes: string;
  photo_url: string;
  photo_content_type: string;
  photo_size: number;
  active: boolean;
  created_at: string;
  updated_at: string;
};

export type ProductInput = {
  name: string;
  sku: string;
  category: UUID | null;
  description: string;
  unit: string;
  cost: string;
  price: string;
  reorder_point: string;
  brand: string;
  tax_rate: string;
  min_stock: string | null;
  max_stock: string | null;
  track_batches: boolean;
  track_serials: boolean;
  barcode: string;
  active: boolean;
};

export type ProductVariant = {
  id: UUID;
  company: UUID;
  product: UUID;
  name: string;
  attributes: Record<string, string>;
  sku: string;
  barcode: string;
  price: string | null;
  cost: string | null;
  effective_price: string;
  effective_cost: string;
  active: boolean;
  created_at: string;
  updated_at: string;
};

export type VariantInput = {
  name: string;
  sku: string;
  attributes: Record<string, string>;
  barcode: string;
  price: string | null;
  cost: string | null;
  active: boolean;
};

export type InventoryWarehouse = {
  id: UUID;
  name: string;
  code: string;
  branch: UUID | null;
  active: boolean;
};

export type ServiceRecipeItem = {
  id: UUID;
  company: UUID;
  service: UUID;
  service_name: string;
  branch: UUID | null;
  branch_name: string | null;
  warehouse: UUID;
  warehouse_name: string;
  product: UUID;
  product_name: string;
  product_sku: string;
  unit: string;
  variant: UUID | null;
  variant_name: string | null;
  quantity: string;
};

export type ServiceRecipeInput = {
  service: UUID;
  branch: UUID | null;
  warehouse: UUID;
  product: UUID;
  variant: UUID | null;
  quantity: string;
};

export type InventoryRotationRow = {
  warehouse: UUID;
  warehouse_name: string;
  product: UUID;
  product_name: string;
  product_sku: string;
  variant: UUID | null;
  variant_name: string | null;
  unit: string;
  opening_quantity: string;
  current_quantity: string;
  average_quantity: string;
  consumed_quantity: string;
  daily_average: string;
  turnover_ratio: string | null;
  days_of_stock: string | null;
  current_value: string;
};

export type InventoryRotation = {
  date_from: string;
  date_to: string;
  days: number;
  totals_by_unit: { unit: string; consumed_quantity: string; average_quantity: string; turnover_ratio: string | null }[];
  results: InventoryRotationRow[];
};

export type InventoryRotationParams = {
  date_from?: string;
  date_to?: string;
  warehouse?: UUID;
};

export type InventoryRotationFormat = 'csv' | 'excel' | 'pdf';

export type InventoryStockRow = {
  id: UUID;
  warehouse: UUID;
  warehouse_name: string;
  product: UUID;
  product_name: string;
  product_sku: string;
  variant: UUID | null;
  variant_name: string | null;
  quantity: string;
  average_cost: string;
  value: string;
  reserved: string;
  available: string;
  min_stock: string;
  max_stock: string | null;
  low_stock: boolean;
};

export type ProductListParams = {
  search?: string;
  brand?: string;
  kind?: ProductKind;
  status?: AssetStatus;
  branch?: UUID;
  active?: boolean;
  has_variants?: boolean;
  low_stock?: boolean;
  page?: number;
};

export type StockListParams = {
  search?: string;
  warehouse?: UUID;
  product?: UUID;
  below_reorder?: boolean;
  positive?: boolean;
  page?: number;
};

export type ManualMovementKind = 'entry' | 'exit' | 'internal_consumption' | 'loss' | 'expired' | 'damaged';
export type ManualMovementInput = {
  warehouse: UUID;
  product: UUID;
  kind: ManualMovementKind;
  quantity: string;
  note?: string;
  unit_cost?: string;
};
export type InventoryMovement = {
  id: UUID;
  product: UUID;
  warehouse: UUID;
  kind: ManualMovementKind;
  direction: 'in' | 'out';
  quantity: string;
  note: string;
};

export type BatchExpiryStatus = 'ok' | 'expiring' | 'expired';

export type StockBatch = {
  id: UUID;
  warehouse: UUID;
  warehouse_name: string;
  product: UUID;
  product_name: string;
  product_sku: string;
  variant: UUID | null;
  variant_name: string | null;
  lot_code: string;
  expires_on: string | null;
  quantity: string;
  unit_cost: string;
  active: boolean;
  expiry_status: BatchExpiryStatus;
  created_at: string;
  updated_at: string;
};

export type StockSerialStatus = 'in_stock' | 'sold' | 'returned' | 'scrapped';

export type StockSerial = {
  id: UUID;
  warehouse: UUID;
  warehouse_name: string;
  product: UUID;
  product_name: string;
  product_sku: string;
  variant: UUID | null;
  variant_name: string | null;
  batch: UUID | null;
  lot_code: string | null;
  serial: string;
  status: StockSerialStatus;
  status_display: string;
  sale: UUID | null;
  sale_number: string | null;
  created_at: string;
  updated_at: string;
};

export type BatchListParams = {
  product?: UUID;
  warehouse?: UUID;
  q?: string;
  expiring?: number;
  expired?: boolean;
  positive?: boolean;
  page?: number;
};

export type SerialListParams = {
  q?: string;
  status?: StockSerialStatus;
  warehouse?: UUID;
  product?: UUID;
  page?: number;
};

export type InventoryDocument = {
  id: UUID;
  company: UUID;
  client_id: UUID | null;
  name: string;
  original_name: string;
  content_type: string;
  size: number;
  product: UUID | null;
  product_name: string | null;
  product_sku: string | null;
  uploaded_by_email: string | null;
  download_url: string;
  created_at: string;
  updated_at: string;
};

export type AssetListParams = {
  search?: string;
  branch?: UUID;
  status?: AssetStatus;
  active?: boolean;
  page?: number;
};

export type DocumentListParams = {
  search?: string;
  linked?: boolean;
  product?: UUID;
  page?: number;
};

export const inventoryApi = {
  listCategories: (client: ApiClient) =>
    client.get<Paginated<InventoryCategory>>('/api/v1/inventory/categories/', { page_size: 100, active: true }),
  createCategory: (client: ApiClient, input: Pick<InventoryCategory, 'name' | 'description' | 'parent'>) =>
    client.post<InventoryCategory>('/api/v1/inventory/categories/', input),
  listProducts: (client: ApiClient, params: ProductListParams = {}) =>
    client.get<Paginated<InventoryProduct>>('/api/v1/inventory/products/', {
      kind: 'stock',
      ...params,
    }),
  createProduct: (client: ApiClient, input: ProductInput) =>
    client.post<InventoryProduct>('/api/v1/inventory/products/', input),
  updateProduct: (client: ApiClient, id: UUID, input: Partial<ProductInput>) =>
    client.patch<InventoryProduct>(`/api/v1/inventory/products/${id}/`, input),
  listVariants: (client: ApiClient, productId: UUID) =>
    client.get<ProductVariant[]>(`/api/v1/inventory/products/${productId}/variants/`),
  createVariant: (client: ApiClient, productId: UUID, input: VariantInput) =>
    client.post<ProductVariant>(`/api/v1/inventory/products/${productId}/variants/`, input),
  updateVariant: (client: ApiClient, productId: UUID, variantId: UUID, input: Partial<VariantInput>) =>
    client.patch<ProductVariant>(
      `/api/v1/inventory/products/${productId}/variants/${variantId}/`,
      input,
    ),
  deleteVariant: (client: ApiClient, productId: UUID, variantId: UUID) =>
    client.delete(`/api/v1/inventory/products/${productId}/variants/${variantId}/`),
  listWarehouses: (client: ApiClient) =>
    client.get<Paginated<InventoryWarehouse>>('/api/v1/inventory/warehouses/', {
      active: true,
    }),
  listServiceRecipes: (client: ApiClient, service: UUID) =>
    client.get<Paginated<ServiceRecipeItem>>('/api/v1/inventory/service-recipes/', {
      service,
      page_size: 100,
    }),
  createServiceRecipe: (client: ApiClient, input: ServiceRecipeInput) =>
    client.post<ServiceRecipeItem>('/api/v1/inventory/service-recipes/', input),
  updateServiceRecipe: (client: ApiClient, id: UUID, input: Partial<ServiceRecipeInput>) =>
    client.patch<ServiceRecipeItem>(`/api/v1/inventory/service-recipes/${id}/`, input),
  deleteServiceRecipe: (client: ApiClient, id: UUID) =>
    client.delete<void>(`/api/v1/inventory/service-recipes/${id}/`),
  listStock: (client: ApiClient, params: StockListParams = {}) =>
    client.get<Paginated<InventoryStockRow>>('/api/v1/inventory/stock/', { ...params }),
  createMovement: (client: ApiClient, input: ManualMovementInput) =>
    client.post<InventoryMovement>('/api/v1/inventory/movements/', input),
  getRotation: (client: ApiClient, params: InventoryRotationParams) =>
    client.get<InventoryRotation>('/api/v1/inventory/stock/rotation/', { ...params }),
  exportRotation: (client: ApiClient, params: InventoryRotationParams, fmt: InventoryRotationFormat = 'csv') =>
    client.download('/api/v1/inventory/stock/rotation/', { ...params, fmt }),
  listBatches: (client: ApiClient, params: BatchListParams = {}) =>
    client.get<Paginated<StockBatch>>('/api/v1/inventory/batches/', { ...params }),
  listSerials: (client: ApiClient, params: SerialListParams = {}) =>
    client.get<Paginated<StockSerial>>('/api/v1/inventory/serials/', { ...params }),
};

export function createInventoryApi(client: ApiClient) {
  return {
    listCategories: () => inventoryApi.listCategories(client),
    createCategory: (input: Pick<InventoryCategory, 'name' | 'description' | 'parent'>) =>
      inventoryApi.createCategory(client, input),
    listProducts: (params: ProductListParams = {}) =>
      inventoryApi.listProducts(client, params),
    createProduct: (input: ProductInput) => inventoryApi.createProduct(client, input),
    updateProduct: (id: UUID, input: Partial<ProductInput>) =>
      inventoryApi.updateProduct(client, id, input),
    listVariants: (productId: UUID) => inventoryApi.listVariants(client, productId),
    createVariant: (productId: UUID, input: VariantInput) =>
      inventoryApi.createVariant(client, productId, input),
    updateVariant: (productId: UUID, variantId: UUID, input: Partial<VariantInput>) =>
      inventoryApi.updateVariant(client, productId, variantId, input),
    deleteVariant: (productId: UUID, variantId: UUID) =>
      inventoryApi.deleteVariant(client, productId, variantId),
    listWarehouses: () => inventoryApi.listWarehouses(client),
    listServiceRecipes: (service: UUID) => inventoryApi.listServiceRecipes(client, service),
    createServiceRecipe: (input: ServiceRecipeInput) => inventoryApi.createServiceRecipe(client, input),
    updateServiceRecipe: (id: UUID, input: Partial<ServiceRecipeInput>) =>
      inventoryApi.updateServiceRecipe(client, id, input),
    deleteServiceRecipe: (id: UUID) => inventoryApi.deleteServiceRecipe(client, id),
    listStock: (params: StockListParams = {}) => inventoryApi.listStock(client, params),
    createMovement: (input: ManualMovementInput) => inventoryApi.createMovement(client, input),
    getRotation: (params: InventoryRotationParams) => inventoryApi.getRotation(client, params),
    exportRotation: (params: InventoryRotationParams, fmt?: InventoryRotationFormat) =>
      inventoryApi.exportRotation(client, params, fmt),
    listBatches: (params: BatchListParams = {}) => inventoryApi.listBatches(client, params),
    listSerials: (params: SerialListParams = {}) => inventoryApi.listSerials(client, params),
    listAssets: (params: AssetListParams = {}) =>
      client.get<Paginated<InventoryProduct>>('/api/v1/inventory/products/', {
        ...params,
        kind: 'asset',
      }),
    listDocuments: (params: DocumentListParams = {}) =>
      client.get<Paginated<InventoryDocument>>('/api/v1/inventory/documents/', { ...params }),
    downloadDocument: (file: Pick<InventoryDocument, 'download_url'>) =>
      client.download(file.download_url),
    productPhoto: (path: string) => client.download(path),
  };
}

export type InventoryApi = ReturnType<typeof createInventoryApi>;
