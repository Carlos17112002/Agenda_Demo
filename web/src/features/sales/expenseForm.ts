import { useQueryClient } from '@tanstack/react-query';

import { ApiError } from '../../api/client';
import { queryKeys } from '../../api/queryKeys';
import { useAuth } from '../../auth/AuthProvider';
import { parseAmount } from '../../lib/format';

export type ExpenseForm = {
  category: string;
  amount: string;
  description: string;
  reference: string;
};

export type ExpenseFormErrors = { category?: string; amount?: string };

export const EMPTY_EXPENSE: ExpenseForm = {
  category: '',
  amount: '',
  description: '',
  reference: '',
};

/** Clean values ready for the API, or the message of each wrong field. */
export function readExpense(
  form: ExpenseForm,
): { values: ExpenseForm; errors: null } | { values: null; errors: ExpenseFormErrors } {
  const amount = parseAmount(form.amount);
  const category = form.category.trim();
  if (amount === null || Number(amount) <= 0 || !category) {
    return {
      values: null,
      errors: {
        ...(category ? {} : { category: 'Escribe en qué se gastó.' }),
        ...(amount !== null && Number(amount) > 0
          ? {}
          : { amount: 'Ingresa un monto mayor que 0, sin puntos de miles.' }),
      },
    };
  }
  return {
    values: {
      category,
      amount,
      description: form.description.trim(),
      reference: form.reference.trim(),
    },
    errors: null,
  };
}

export function expenseErrorMessage(error: unknown, fallback: string): string {
  return error instanceof ApiError ? error.message : fallback;
}

export function useRefreshExpenses() {
  const { company } = useAuth();
  const queryClient = useQueryClient();
  const companyId = company?.id ?? '';
  return () => {
    // Expenses hang from this key, so their lists and the expected cash refresh together.
    void queryClient.invalidateQueries({ queryKey: queryKeys.cashSessions(companyId) });
    void queryClient.invalidateQueries({ queryKey: ['cash-summary', companyId] });
  };
}
