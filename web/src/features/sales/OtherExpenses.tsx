import { useMutation, useQuery } from '@tanstack/react-query';
import { useState } from 'react';

import type { NonCashMethod } from '../../api/cash';
import { queryKeys } from '../../api/queryKeys';
import { cashApi } from '../../api/runtime';
import { useAuth } from '../../auth/AuthProvider';
import { Button } from '../../components/ui/Button';
import { Dialog } from '../../components/ui/Dialog';
import { EmptyState } from '../../components/ui/EmptyState';
import { ErrorBanner } from '../../components/ui/ErrorBanner';
import { Field, Input, Select } from '../../components/ui/Field';
import { Pagination } from '../../components/ui/Pagination';
import { Skeleton } from '../../components/ui/Skeleton';
import { dateTimeLocalToISO, todayInZone } from '../../lib/dates';
import { formatMoney } from '../../lib/format';
import { ExpenseFields, ExpenseItems, type When } from './CashExpenses';
import {
  EMPTY_EXPENSE, expenseErrorMessage, readExpense, useRefreshExpenses,
  type ExpenseFormErrors,
} from './expenseForm';

const DEFAULT_ZONE = 'America/Santiago';

const METHODS: { value: NonCashMethod; label: string }[] = [
  { value: 'transfer', label: 'Transferencia' },
  { value: 'card', label: 'Tarjeta' },
  { value: 'other', label: 'Otro' },
];

/** Expenses that never touch a cash drawer. */
export function OtherExpenses({ when }: { when: When }) {
  const { company, can } = useAuth();
  const [page, setPage] = useState(1);
  const [adding, setAdding] = useState(false);
  const [message, setMessage] = useState('');
  const canRead = can('expenses.read');
  const canWrite = can('expenses.write');
  const query = useQuery({
    queryKey: queryKeys.otherExpenses(company?.id ?? '', page),
    queryFn: () => cashApi.listOtherExpenses(page),
    enabled: Boolean(company) && canRead,
  });
  const expenses = query.data?.results ?? [];

  return (
    <section className="mt-8" aria-labelledby="other-expenses-title">
      <div className="mb-3 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 id="other-expenses-title" className="text-lg font-bold text-ink">Otros gastos</h2>
          <p className="text-sm text-muted">
            Pagados con tarjeta, transferencia u otro medio. No cambian el efectivo de la caja.
          </p>
        </div>
        {canWrite ? (
          <Button
            variant="secondary"
            onClick={() => {
              setMessage('');
              setAdding(true);
            }}
          >
            Registrar otro gasto
          </Button>
        ) : null}
      </div>
      {message ? (
        <p role="status" className="mb-3 rounded-md bg-success-soft px-3 py-2 text-sm text-success">
          {message}
        </p>
      ) : null}
      {canRead ? (
        <>
          {query.isError ? (
            <ErrorBanner
              message="No se pudieron cargar los otros gastos."
              onRetry={() => void query.refetch()}
            />
          ) : null}
          {query.isPending ? <Skeleton rows={3} /> : null}
          {query.isSuccess && expenses.length === 0 ? (
            <EmptyState
              title="Sin otros gastos"
              description="Aquí verás los gastos que no se pagaron con efectivo de la caja."
            />
          ) : null}
          {expenses.length > 0 ? (
            <>
              <div className="rounded-card border border-line bg-panel px-4">
                <ExpenseItems
                  expenses={expenses}
                  when={when}
                  canCancel={canWrite}
                  cancelNote={(amount) => `${amount} dejarán de contarse como gasto.`}
                  onCancel={() => setMessage('')}
                  showOrigin
                />
              </div>
              <Pagination page={page} count={query.data?.count ?? 0} onPage={setPage} />
            </>
          ) : null}
        </>
      ) : null}
      {adding ? (
        <OtherExpenseDialog
          onClose={() => setAdding(false)}
          onDone={(text) => {
            setMessage(text);
            setAdding(false);
            setPage(1);
          }}
        />
      ) : null}
    </section>
  );
}

function OtherExpenseDialog({
  onClose,
  onDone,
}: {
  onClose: () => void;
  onDone: (message: string) => void;
}) {
  const { bootstrap } = useAuth();
  const refresh = useRefreshExpenses();
  const branches = (bootstrap?.branches ?? []).filter((item) => item.active);
  const zoneOf = (id: string) => branches.find((item) => item.id === id)?.timezone ?? DEFAULT_ZONE;
  const [branch, setBranch] = useState(() => {
    const preferred = bootstrap?.membership?.default_branch?.id;
    return (branches.find((item) => item.id === preferred) ?? branches[0])?.id ?? '';
  });
  const [method, setMethod] = useState<NonCashMethod>('transfer');
  const [date, setDate] = useState(() => todayInZone(zoneOf(branch)));
  const [form, setForm] = useState(EMPTY_EXPENSE);
  const [errors, setErrors] = useState<ExpenseFormErrors & { date?: string }>({});
  const today = todayInZone(zoneOf(branch));
  const create = useMutation({
    mutationFn: cashApi.createExpense,
    onSuccess: (expense) =>
      onDone(`Gasto registrado: ${expense.category}, ${formatMoney(expense.amount)}.`),
    onSettled: refresh,
  });

  function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const { values, errors: fieldErrors } = readExpense(form);
    const dateError = !date
      ? 'Elige la fecha del gasto.'
      : date > today
        ? 'La fecha no puede ser futura.'
        : '';
    setErrors({ ...fieldErrors, ...(dateError ? { date: dateError } : {}) });
    if (!values || dateError) return;
    create.mutate({
      branch,
      method,
      ...values,
      // Noon keeps a past expense inside its day; today's keeps the real time.
      ...(date === today
        ? {}
        : { incurred_at: dateTimeLocalToISO(`${date}T12:00`, zoneOf(branch)) }),
    });
  }

  return (
    <Dialog
      open
      onOpenChange={(next) => {
        if (!next) onClose();
      }}
      title="Registrar otro gasto"
      description="Para gastos en efectivo usa «Gastos» en la caja abierta."
    >
      <form className="grid gap-3 sm:grid-cols-2" onSubmit={submit} noValidate>
        <Field label="Sucursal" htmlFor="other-expense-branch">
          <Select
            id="other-expense-branch"
            value={branch}
            onChange={(event) => setBranch(event.target.value)}
          >
            {branches.map((item) => (
              <option key={item.id} value={item.id}>{item.name}</option>
            ))}
          </Select>
        </Field>
        <Field label="Medio de pago" htmlFor="other-expense-method">
          <Select
            id="other-expense-method"
            value={method}
            onChange={(event) => setMethod(event.target.value as NonCashMethod)}
          >
            {METHODS.map((item) => (
              <option key={item.value} value={item.value}>{item.label}</option>
            ))}
          </Select>
        </Field>
        <Field label="Fecha" htmlFor="other-expense-date" error={errors.date}>
          <Input
            id="other-expense-date"
            type="date"
            max={today}
            value={date}
            onChange={(event) => setDate(event.target.value)}
          />
        </Field>
        <ExpenseFields form={form} errors={errors} onChange={setForm} />
        {create.isError ? (
          <div className="sm:col-span-2">
            <ErrorBanner
              message={expenseErrorMessage(create.error, 'No se pudo registrar el gasto.')}
            />
          </div>
        ) : null}
        <div className="flex justify-end gap-2 sm:col-span-2">
          <Button type="button" variant="secondary" onClick={onClose}>Volver</Button>
          <Button
            type="submit"
            disabled={!branch}
            loading={create.isPending}
            loadingLabel="Registrando…"
          >
            Registrar gasto
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
