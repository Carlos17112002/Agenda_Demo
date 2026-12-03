import type { ApiClient } from './client';
import type { Paginated, UUID } from './types';

export type TransferStatus =
  | 'draft' | 'requested' | 'approved' | 'dispatched' | 'received' | 'canceled';

export type TransferLine = {
  id: UUID;
  product: UUID;
  product_name: string;
  product_sku: string;
  variant: UUID | null;
  variant_name: string | null;
  quantity: string;
  received_quantity: string;
  unit_cost: string;
  serials: string[];
};

export type Transfer = {
  id: UUID;
  company: UUID;
  number: string;
  from_warehouse: UUID;
  from_warehouse_name: string;
  to_warehouse: UUID;
  to_warehouse_name: string;
  status: TransferStatus;
  status_display: string;
  requested_at: string | null;
  approved_at: string | null;
  dispatched_at: string | null;
  received_at: string | null;
  canceled_at: string | null;
  notes: string;
  lines: TransferLine[];
  created_by_email: string | null;
  created_at: string;
  updated_at: string;
};

export type TransferListParams = { page?: number; status?: TransferStatus; warehouse?: UUID };

export type TransferLineInput = {
  product: UUID;
  variant?: UUID | null;
  quantity: string;
  serials?: string[];
};

export type TransferInput = {
  from_warehouse: UUID;
  to_warehouse: UUID;
  notes?: string;
  lines: TransferLineInput[];
};

export type TransferReceiveLineInput = {
  line: UUID;
  received_quantity?: string;
  serials?: string[];
};

export function createTransfersApi(client: ApiClient) {
  const action = (id: UUID, name: string, body: unknown = {}) =>
    client.post<Transfer>(`/api/v1/inventory/transfers/${id}/${name}/`, body);
  return {
    list: (params: TransferListParams = {}) =>
      client.get<Paginated<Transfer>>('/api/v1/inventory/transfers/', { ...params }),
    get: (id: UUID) => client.get<Transfer>(`/api/v1/inventory/transfers/${id}/`),
    create: (payload: TransferInput) =>
      client.post<Transfer>('/api/v1/inventory/transfers/', payload),
    request: (id: UUID) => action(id, 'request'),
    approve: (id: UUID) => action(id, 'approve'),
    dispatch: (id: UUID) => action(id, 'dispatch'),
    receive: (id: UUID, payload: { lines?: TransferReceiveLineInput[]; reason?: string }) =>
      action(id, 'receive', payload),
    cancel: (id: UUID, reason: string) => action(id, 'cancel', { reason }),
  };
}
