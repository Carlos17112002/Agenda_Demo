import type { ApiClient } from './client';
import type { Paginated, UUID } from './types';

export type AssetStatus = 'available' | 'assigned' | 'maintenance' | 'retired';
export type ProductKind = 'stock' | 'asset';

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
  listStock: (client: ApiClient, params: StockListParams = {}) =>
    client.get<Paginated<InventoryStockRow>>('/api/v1/inventory/stock/', { ...params }),
  listBatches: (client: ApiClient, params: BatchListParams = {}) =>
    client.get<Paginated<StockBatch>>('/api/v1/inventory/batches/', { ...params }),
  listSerials: (client: ApiClient, params: SerialListParams = {}) =>
    client.get<Paginated<StockSerial>>('/api/v1/inventory/serials/', { ...params }),
};

export function createInventoryApi(client: ApiClient) {
  return {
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
    listStock: (params: StockListParams = {}) => inventoryApi.listStock(client, params),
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
