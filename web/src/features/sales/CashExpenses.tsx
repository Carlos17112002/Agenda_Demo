import { useMutation, useQuery } from '@tanstack/react-query';
import { useState } from 'react';

import type { CashSession, Expense } from '../../api/cash';
import { queryKeys } from '../../api/queryKeys';
import { cashApi } from '../../api/runtime';
import type { UUID } from '../../api/types';
import { useAuth } from '../../auth/AuthProvider';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { Dialog } from '../../components/ui/Dialog';
import { ErrorBanner } from '../../components/ui/ErrorBanner';
import { Field, Input } from '../../components/ui/Field';
import { Skeleton } from '../../components/ui/Skeleton';
import { formatMoney } from '../../lib/format';
import {
  EMPTY_EXPENSE, expenseErrorMessage, readExpense, useRefreshExpenses,
  type ExpenseForm, type ExpenseFormErrors,
} from './expenseForm';

const CATEGORIES = ['Insumos', 'Aseo', 'Transporte', 'Alimentación', 'Mantención', 'Otros'];

export type When = (value: string, branch: UUID) => string;

/** What was bought, for how much and with which document. */
export function ExpenseFields({
  form,
  errors,
  onChange,
}: {
  form: ExpenseForm;
  errors: ExpenseFormErrors;
  onChange: (form: ExpenseForm) => void;
}) {
  return (
    <>
      <Field label="Categoría" htmlFor="expense-category" error={errors.category}>
        <Input
          id="expense-category"
          list="expense-categories"
          maxLength={120}
          value={form.category}
          onChange={(event) => onChange({ ...form, category: event.target.value })}
        />
        <datalist id="expense-categories">
          {CATEGORIES.map((category) => <option key={category} value={category} />)}
        </datalist>
      </Field>
      <Field label="Monto" htmlFor="expense-amount" error={errors.amount}>
        <Input
          id="expense-amount"
          inputMode="decimal"
          value={form.amount}
          onChange={(event) => onChange({ ...form, amount: event.target.value })}
        />
      </Field>
      <Field label="Descripción (opcional)" htmlFor="expense-description">
        <Input
          id="expense-description"
          maxLength={2000}
          value={form.description}
          onChange={(event) => onChange({ ...form, description: event.target.value })}
        />
      </Field>
      <Field label="Boleta o factura (opcional)" htmlFor="expense-reference">
        <Input
          id="expense-reference"
          maxLength={120}
          value={form.reference}
          onChange={(event) => onChange({ ...form, reference: event.target.value })}
        />
      </Field>
    </>
  );
}

/** Rows with their cancel confirmation, shared by every kind of expense. */
export function ExpenseItems({
  expenses,
  when,
  canCancel,
  cancelNote,
  onCancel,
  showOrigin = false,
}: {
  expenses: Expense[];
  when: When;
  canCancel: boolean;
  cancelNote: (amount: string) => string;
  onCancel?: () => void;
  showOrigin?: boolean;
}) {
  const refresh = useRefreshExpenses();
  const [canceling, setCanceling] = useState<UUID | null>(null);
  const cancel = useMutation({
    mutationFn: cashApi.cancelExpense,
    onSettled: () => {
      setCanceling(null);
      refresh();
    },
  });

  return (
    <>
      {cancel.isError ? (
        <ErrorBanner message={expenseErrorMessage(cancel.error, 'No se pudo anular el gasto.')} />
      ) : null}
      <ul className="divide-y divide-line">
        {expenses.map((expense) => (
          <li key={expense.id} className="py-3 text-sm">
            <div className="flex items-start justify-between gap-3">
              <div>
                <p className="font-medium text-ink">{expense.category}</p>
                {expense.description ? <p className="text-muted">{expense.description}</p> : null}
                <p className="text-xs text-muted">
                  {when(expense.incurred_at, expense.branch)}
                  {showOrigin ? ` · ${expense.branch_name} · ${expense.method_display}` : ''}
                  {expense.reference ? ` · ${expense.reference}` : ''}
                  {expense.created_by_email ? ` · ${expense.created_by_email}` : ''}
                </p>
              </div>
              <div className="flex shrink-0 items-center gap-2">
                <span className={expense.status === 'canceled' ? 'text-muted line-through' : 'font-semibold'}>
                  {formatMoney(expense.amount)}
                </span>
                {expense.status === 'canceled' ? <Badge tone="canceled">Anulado</Badge> : null}
                {canCancel && expense.status === 'active' ? (
                  <Button
                    type="button"
                    variant="ghost"
                    aria-label={`Anular gasto ${expense.category}`}
                    onClick={() => setCanceling(expense.id)}
                  >
                    Anular
                  </Button>
                ) : null}
              </div>
            </div>
            {canceling === expense.id ? (
              <div className="mt-2 rounded-md border border-danger/40 bg-danger-soft/40 p-3">
                <p className="text-ink">
                  {cancelNote(formatMoney(expense.amount))}
                </p>
                <div className="mt-2 flex gap-2">
                  <Button
                    type="button"
                    variant="danger"
                    loading={cancel.isPending}
                    onClick={() => {
                      onCancel?.();
                      cancel.mutate(expense.id);
                    }}
                  >
                    Confirmar anulación
                  </Button>
                  <Button type="button" variant="secondary" onClick={() => setCanceling(null)}>
                    Volver
                  </Button>
                </div>
              </div>
            ) : null}
          </li>
        ))}
      </ul>
    </>
  );
}

/** Expenses paid with the cash of one drawer; only an open drawer allows changes. */
export function CashExpenseList({
  session,
  when,
  onCancel,
}: {
  session: CashSession;
  when: When;
  onCancel?: () => void;
}) {
  const { company, can } = useAuth();
  const query = useQuery({
    queryKey: queryKeys.cashExpenses(company?.id ?? '', session.id),
    queryFn: () => cashApi.listExpenses(session.id),
    enabled: Boolean(company),
  });
  const expenses = query.data ?? [];

  return (
    <div className="mt-4">
      <h3 className="text-sm font-semibold text-ink">Gastos de esta caja</h3>
      {query.isError ? (
        <ErrorBanner
          message="No se pudieron cargar los gastos."
          onRetry={() => void query.refetch()}
        />
      ) : null}
      {query.isPending ? <Skeleton rows={2} /> : null}
      {query.isSuccess && expenses.length === 0 ? (
        <p className="mt-2 text-sm text-muted">Sin gastos registrados.</p>
      ) : null}
      {expenses.length > 0 ? (
        <ExpenseItems
          expenses={expenses}
          when={when}
          canCancel={can('expenses.write') && session.status === 'open'}
          cancelNote={(amount) => `${amount} volverán a sumarse al efectivo esperado.`}
          onCancel={onCancel}
        />
      ) : null}
    </div>
  );
}

export function CashExpensesDialog({
  session,
  when,
  onClose,
}: {
  session: CashSession;
  when: When;
  onClose: () => void;
}) {
  const { can } = useAuth();
  const refresh = useRefreshExpenses();
  const [form, setForm] = useState(EMPTY_EXPENSE);
  const [errors, setErrors] = useState<ExpenseFormErrors>({});
  const [message, setMessage] = useState('');
  const create = useMutation({
    mutationFn: cashApi.createExpense,
    onSuccess: (expense) => {
      setForm(EMPTY_EXPENSE);
      setMessage(`Gasto registrado: ${expense.category}, ${formatMoney(expense.amount)}.`);
    },
    onSettled: refresh,
  });

  function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setMessage('');
    const { values, errors: next } = readExpense(form);
    setErrors(next ?? {});
    if (!values) return;
    create.mutate({
      branch: session.branch,
      cash_session: session.id,
      method: 'cash',
      ...values,
    });
  }

  return (
    <Dialog
      open
      onOpenChange={(next) => {
        if (!next) onClose();
      }}
      title="Gastos en efectivo"
      description={`${session.branch_name} · Efectivo esperado ${formatMoney(session.expected_cash)}`}
    >
      {message ? (
        <p role="status" className="mb-3 rounded-md bg-success-soft px-3 py-2 text-sm text-success">
          {message}
        </p>
      ) : null}
      {can('expenses.write') && session.status === 'open' ? (
        <form className="grid gap-3 sm:grid-cols-2" onSubmit={submit} noValidate>
          <ExpenseFields form={form} errors={errors} onChange={setForm} />
          {create.isError ? (
            <div className="sm:col-span-2">
              <ErrorBanner message={expenseErrorMessage(create.error, 'No se pudo registrar el gasto.')} />
            </div>
          ) : null}
          <div className="sm:col-span-2">
            <Button type="submit" loading={create.isPending} loadingLabel="Registrando…">
              Registrar gasto
            </Button>
          </div>
        </form>
      ) : null}
      {can('expenses.read') ? (
        <CashExpenseList session={session} when={when} onCancel={() => setMessage('')} />
      ) : null}
    </Dialog>
  );
}
