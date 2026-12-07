import type { ApiClient } from './client';
import type { UUID } from './types';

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
  };
}

export type SalesApi = ReturnType<typeof createSalesApi>;
