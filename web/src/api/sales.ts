import type { ApiClient } from './client';
import type { UUID } from './types';
import type { ISODateTime } from './types';

export type CommissionRate = {
  id: UUID;
  worker: UUID;
  worker_name: string;
  service: UUID;
  service_name: string;
  percentage: string;
  active: boolean;
};

export type BookingCommission = {
  id: UUID;
  booking: UUID;
  booking_code: string;
  worker: UUID;
  worker_name: string;
  service: UUID;
  service_name: string;
  branch: UUID;
  branch_name: string;
  percentage: string;
  base_amount: string;
  amount: string;
  reversed_amount: string;
  accrued_at: ISODateTime;
};

export type CommissionRateInput = {
  worker: UUID;
  service: UUID;
  percentage: string;
  active?: boolean;
};

export type SaleRecord = {
  id: UUID;
  number: string;
  branch: UUID;
  branch_name: string;
  customer_name: string | null;
  status: 'draft' | 'completed' | 'canceled';
  status_display: string;
  total: string;
  paid_total: string;
  balance: string;
  completed_at: ISODateTime | null;
  created_at: ISODateTime;
  lines: {
    id: UUID;
    description: string;
    kind: 'product' | 'service' | 'package';
    quantity: string;
    unit_price: string;
    line_total: string;
  }[];
};

export type SaleReturnLineInput = {
  sale_line: UUID;
  quantity: string;
  batch?: UUID | null;
  serials?: string[];
};

export type SaleReturnInput = {
  reason: string;
  lines: SaleReturnLineInput[];
};

export type SaleReturnLine = {
  id: UUID;
  sale_line: UUID;
  product_name: string;
  quantity: string;
  batch: UUID | null;
  batch_code: string | null;
  serials: string[];
};

export type SaleReturn = {
  id: UUID;
  sale: UUID;
  reason: string;
  created_by_email: string | null;
  created_at: string;
  lines: SaleReturnLine[];
};

export const salesApi = {
  createReturn: (client: ApiClient, saleId: UUID, input: SaleReturnInput) =>
    client.post<SaleReturn>(`/api/v1/sales/${saleId}/returns/`, input),
};

export function createSalesApi(client: ApiClient) {
  return {
    createReturn: (saleId: UUID, input: SaleReturnInput) => salesApi.createReturn(client, saleId, input),
    listSales: (params: {
      branch?: UUID; status?: SaleRecord['status']; date_from?: string; date_to?: string; page?: number;
    } = {}) =>
      client.get<{ results: SaleRecord[]; count: number }>('/api/v1/sales/', params),
    listCommissionRates: () =>
      client.get<{ results: CommissionRate[] }>('/api/v1/commission-rates/', { page_size: 100 }),
    createCommissionRate: (input: CommissionRateInput) =>
      client.post<CommissionRate>('/api/v1/commission-rates/', input),
    updateCommissionRate: (id: UUID, input: Partial<CommissionRateInput>) =>
      client.patch<CommissionRate>(`/api/v1/commission-rates/${id}/`, input),
    listCommissions: (params: { branch?: UUID; date_from?: string; date_to?: string } = {}) =>
      client.get<{ results: BookingCommission[] }>('/api/v1/commissions/', {
        ...params, page_size: 100,
      }),
    reverseCommission: (id: UUID, reason: string, amount?: string) =>
      client.post(`/api/v1/commissions/${id}/reverse/`, {
        reason, ...(amount ? { amount } : {}),
      }),
  };
}

export type SalesApi = ReturnType<typeof createSalesApi>;
