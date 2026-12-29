import type { ApiClient } from './client';
import type { ISODateTime, Paginated, UUID } from './types';

/** Cash drawer of a branch, from the opening float to the count at closing. */
export type CashSession = {
  id: UUID;
  number: string;
  branch: UUID;
  branch_name: string;
  status: 'open' | 'closed';
  status_display: string;
  opening_amount: string;
  cash_sales_total: string;
  cash_expenses_total: string;
  expected_cash: string;
  closing_amount: string | null;
  expected_amount: string | null;
  difference: string | null;
  opened_at: ISODateTime;
  closed_at: ISODateTime | null;
  notes: string;
  closing_notes: string;
  opened_by_email: string | null;
  closed_by_email: string | null;
};

export type OpenCashInput = { branch: UUID; opening_amount: string; notes?: string };
export type CloseCashInput = { closing_amount: string; closing_notes?: string };
export type CashHistoryParams = { branch?: UUID; page: number };

export function createCashApi(client: ApiClient) {
  return {
    /** At most one per branch. */
    async listOpen() {
      const results: CashSession[] = [];
      for (let page = 1; ; page += 1) {
        const data = await client.get<Paginated<CashSession>>('/api/v1/cash-sessions/', {
          status: 'open', page,
        });
        results.push(...data.results);
        if (!data.next) return results;
      }
    },

    listClosed: (params: CashHistoryParams) =>
      client.get<Paginated<CashSession>>('/api/v1/cash-sessions/', { ...params, status: 'closed' }),

    open: (input: OpenCashInput) => client.post<CashSession>('/api/v1/cash-sessions/', input),

    close: (id: UUID, input: CloseCashInput) =>
      client.post<CashSession>(`/api/v1/cash-sessions/${id}/close/`, input),
  };
}

export type CashApi = ReturnType<typeof createCashApi>;
