import type { ApiClient } from './client';
import type { Paginated, UUID } from './types';

export type PurchaseStatus =
  | 'draft' | 'ordered' | 'partially_received' | 'received' | 'canceled';
export type PaymentStatus = 'pending' | 'partial' | 'paid' | 'credit';

export type SupplierOption = { id: UUID; name: string; active: boolean };

export type SupplierPayment = {
  id: UUID;
  purchase: UUID;
  amount: string;
  method: string;
  method_display: string;
  paid_at: string;
  reference: string;
  actor_email: string | null;
  created_at: string;
};

export type PurchaseLine = {
  id: UUID;
  product: UUID;
  product_name: string;
  product_sku: string;
  variant: UUID | null;
  variant_name: string | null;
  quantity: string;
  received_quantity: string;
  pending_quantity: string;
  returned_quantity: string;
  returnable_quantity: string;
  return_batches: { id: UUID; lot_code: string; returnable_quantity: string }[];
  return_serials: string[];
  unit_cost: string;
  lot_code: string;
  expires_on: string | null;
  subtotal: string;
  track_batches: boolean;
  track_serials: boolean;
};

export type PurchaseOrder = {
  id: UUID;
  company: UUID;
  number: string;
  supplier: UUID;
  supplier_name: string;
  warehouse: UUID;
  warehouse_name: string;
  status: PurchaseStatus;
  status_display: string;
  expected_at: string | null;
  due_date: string | null;
  ordered_at: string | null;
  received_at: string | null;
  canceled_at: string | null;
  notes: string;
  lines: PurchaseLine[];
  total: string;
  paid_amount: string;
  balance_due: string;
  supplier_credit: string;
  payment_status: PaymentStatus;
  payment_status_display: string;
  payments: SupplierPayment[];
  supplier_returns: SupplierReturn[];
  created_by_email: string | null;
  created_at: string;
  updated_at: string;
};

export type PurchaseListParams = {
  page?: number;
  status?: PurchaseStatus;
  payment_status?: PaymentStatus;
  supplier?: UUID;
  warehouse?: UUID;
  branch?: UUID;
};

export type PurchaseLineInput = {
  product: UUID;
  variant?: UUID | null;
  quantity: string;
  unit_cost?: string;
  lot_code?: string;
  expires_on?: string | null;
};

export type PurchaseInput = {
  supplier: UUID;
  warehouse: UUID;
  expected_at?: string | null;
  due_date?: string | null;
  notes?: string;
  lines: PurchaseLineInput[];
};

export type ReceiptLineInput = {
  line: UUID;
  quantity: string;
  lot_code?: string;
  expires_on?: string | null;
  serials?: string[];
};

export type PaymentInput = {
  amount: string;
  method: string;
  paid_at?: string;
  reference?: string;
};

export type SupplierReturnLine = {
  id: UUID;
  purchase_line: UUID;
  product_name: string;
  quantity: string;
  batch: UUID | null;
  batch_code: string | null;
};

export type SupplierReturn = {
  id: UUID;
  purchase: UUID;
  reason: string;
  created_by_email: string | null;
  created_at: string;
  lines: SupplierReturnLine[];
};

export type SupplierReturnInput = {
  reason: string;
  lines: { purchase_line: UUID; quantity: string; batch?: UUID | null; serials?: string[] }[];
};

export function createPurchasesApi(client: ApiClient) {
  return {
    list: (params: PurchaseListParams = {}) =>
      client.get<Paginated<PurchaseOrder>>('/api/v1/purchases/', { ...params }),
    get: (id: UUID) => client.get<PurchaseOrder>(`/api/v1/purchases/${id}/`),
    create: (payload: PurchaseInput) =>
      client.post<PurchaseOrder>('/api/v1/purchases/', payload),
    submit: (id: UUID) =>
      client.post<PurchaseOrder>(`/api/v1/purchases/${id}/submit/`, {}),
    receive: (id: UUID, payload: { lines?: ReceiptLineInput[]; note?: string }) =>
      client.post<PurchaseOrder>(`/api/v1/purchases/${id}/receive/`, payload),
    returnGoods: (id: UUID, payload: SupplierReturnInput) =>
      client.post<PurchaseOrder>(`/api/v1/purchases/${id}/returns/`, payload),
    pay: (id: UUID, payload: PaymentInput) =>
      client.post<SupplierPayment>(`/api/v1/purchases/${id}/payments/`, payload),
    cancel: (id: UUID, reason: string) =>
      client.post<PurchaseOrder>(`/api/v1/purchases/${id}/cancel/`, { reason }),
    listSuppliers: () =>
      client.get<Paginated<SupplierOption>>('/api/v1/inventory/suppliers/', { page_size: 100 }),
  };
}
