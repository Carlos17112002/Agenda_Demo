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

/** Expense paid with the cash of a drawer. */
export type CashExpense = {
  id: UUID;
  number: string;
  branch: UUID;
  cash_session: UUID | null;
  category: string;
  description: string;
  amount: string;
  reference: string;
  incurred_at: ISODateTime;
  status: 'active' | 'canceled';
  created_by_email: string | null;
};

export type CashExpenseInput = {
  branch: UUID;
  cash_session: UUID;
  method: 'cash';
  category: string;
  amount: string;
  description?: string;
  reference?: string;
};

export type OpenCashInput = { branch: UUID; opening_amount: string; notes?: string };
export type CloseCashInput = { closing_amount: string; closing_notes?: string };
export type CashHistoryParams = { branch?: UUID; page: number };

export function createCashApi(client: ApiClient) {
  async function all<T>(path: string, params: Record<string, string>) {
    const results: T[] = [];
    for (let page = 1; ; page += 1) {
      const data = await client.get<Paginated<T>>(path, { ...params, page });
      results.push(...data.results);
      if (!data.next) return results;
    }
  }

  return {
    /** At most one per branch. */
    listOpen: () => all<CashSession>('/api/v1/cash-sessions/', { status: 'open' }),

    listClosed: (params: CashHistoryParams) =>
      client.get<Paginated<CashSession>>('/api/v1/cash-sessions/', { ...params, status: 'closed' }),

    open: (input: OpenCashInput) => client.post<CashSession>('/api/v1/cash-sessions/', input),

    close: (id: UUID, input: CloseCashInput) =>
      client.post<CashSession>(`/api/v1/cash-sessions/${id}/close/`, input),

    listExpenses: (session: UUID) =>
      all<CashExpense>('/api/v1/expenses/', { cash_session: session, method: 'cash' }),

    createExpense: (input: CashExpenseInput) => client.post<CashExpense>('/api/v1/expenses/', input),

    cancelExpense: (id: UUID) => client.post<CashExpense>(`/api/v1/expenses/${id}/cancel/`, {}),
  };
}

export type CashApi = ReturnType<typeof createCashApi>;
