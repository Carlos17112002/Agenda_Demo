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

export type NonCashMethod = 'card' | 'transfer' | 'other';

export type Expense = {
  id: UUID;
  number: string;
  branch: UUID;
  branch_name: string;
  cash_session: UUID | null;
  method_display: string;
  category: string;
  description: string;
  amount: string;
  reference: string;
  incurred_at: ISODateTime;
  status: 'active' | 'canceled';
  created_by_email: string | null;
};

export type ExpenseInput = {
  branch: UUID;
  category: string;
  amount: string;
  description?: string;
  reference?: string;
  /** The server uses the current time when it is missing. */
  incurred_at?: ISODateTime;
} & (
  | { method: 'cash'; cash_session: UUID }
  | { method: NonCashMethod }
);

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
      all<Expense>('/api/v1/expenses/', { cash_session: session, method: 'cash' }),

    listOtherExpenses: (page: number) =>
      client.get<Paginated<Expense>>('/api/v1/expenses/', { exclude_method: 'cash', page }),

    createExpense: (input: ExpenseInput) => client.post<Expense>('/api/v1/expenses/', input),

    cancelExpense: (id: UUID) => client.post<Expense>(`/api/v1/expenses/${id}/cancel/`, {}),
  };
}

export type CashApi = ReturnType<typeof createCashApi>;
