import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';

import type { CashSession } from '../../api/cash';
import { ApiError } from '../../api/client';
import { queryKeys } from '../../api/queryKeys';
import { cashApi } from '../../api/runtime';
import type { UUID } from '../../api/types';
import { useAuth } from '../../auth/AuthProvider';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { Dialog } from '../../components/ui/Dialog';
import { EmptyState } from '../../components/ui/EmptyState';
import { ErrorBanner } from '../../components/ui/ErrorBanner';
import { Field, Input, Select, Textarea } from '../../components/ui/Field';
import { PageHeader } from '../../components/ui/PageHeader';
import { Pagination } from '../../components/ui/Pagination';
import { Skeleton } from '../../components/ui/Skeleton';
import { formatDateTime } from '../../lib/dates';
import { formatMoney, parseAmount } from '../../lib/format';
import { CashExpenseList, CashExpensesDialog } from './CashExpenses';
import { OtherExpenses } from './OtherExpenses';

const DEFAULT_ZONE = 'America/Santiago';
const AMOUNT_ERROR = 'Ingresa el monto sin puntos de miles. Puede ser 0.';

type BranchOption = { id: UUID; name: string };

function messageOf(error: unknown, fallback: string): string {
  return error instanceof ApiError ? error.message : fallback;
}

function differenceLabel(difference: number): string {
  if (difference === 0) return 'Cuadra';
  return difference > 0
    ? `Sobran ${formatMoney(difference)}`
    : `Faltan ${formatMoney(-difference)}`;
}

function closedMessage(session: CashSession, counted: string): string {
  if (Number(session.closing_amount) !== Number(counted)) {
    return `La caja de ${session.branch_name} ya estaba cerrada, con ${formatMoney(session.closing_amount)} contados. Tu conteo no se guardó.`;
  }
  return `Caja de ${session.branch_name} cerrada. ${differenceLabel(Number(session.difference))}.`;
}

export function CashPage() {
  const { company, bootstrap, can } = useAuth();
  const companyId = company?.id ?? '';
  const canManage = can('cash.manage');
  const canSpend = can('expenses.read') || can('expenses.write');
  const queryClient = useQueryClient();
  const branches = bootstrap?.branches ?? [];
  const [branch, setBranch] = useState('');
  const [page, setPage] = useState(1);
  const [opening, setOpening] = useState<BranchOption | null>(null);
  const [closing, setClosing] = useState<CashSession | null>(null);
  const [spending, setSpending] = useState<CashSession | null>(null);
  const [selected, setSelected] = useState<CashSession | null>(null);
  const [message, setMessage] = useState('');

  const openQuery = useQuery({
    queryKey: queryKeys.openCashSessions(companyId),
    queryFn: () => cashApi.listOpen(),
    enabled: Boolean(company),
  });
  const history = useQuery({
    queryKey: queryKeys.cashHistory(companyId, { ...(branch ? { branch } : {}), page }),
    queryFn: () => cashApi.listClosed({ ...(branch ? { branch } : {}), page }),
    enabled: Boolean(company),
  });
  const openSessions = openQuery.data ?? [];
  const withoutCash = branches.filter(
    (item) => item.active && !openSessions.some((session) => session.branch === item.id),
  );

  const when = (value: string, branchId: UUID) =>
    formatDateTime(value, branches.find((item) => item.id === branchId)?.timezone ?? DEFAULT_ZONE);

  function refresh() {
    void queryClient.invalidateQueries({ queryKey: queryKeys.cashSessions(companyId) });
    void queryClient.invalidateQueries({ queryKey: ['cash-summary', companyId] });
  }

  return (
    <section>
      <PageHeader
        title="Caja"
        description="Abre la caja al empezar el día y ciérrala contando el efectivo. Los pagos en efectivo necesitan una caja abierta en la sucursal."
      />

      {message ? (
        <p role="status" className="mb-4 rounded-md bg-success-soft px-3 py-2 text-sm text-success">
          {message}
        </p>
      ) : null}

      {openQuery.isError ? (
        <ErrorBanner
          message="No se pudieron cargar las cajas abiertas."
          onRetry={() => void openQuery.refetch()}
        />
      ) : null}
      {openQuery.isPending ? <Skeleton rows={3} /> : null}
      {openQuery.isSuccess ? (
        <ul className="grid gap-4 md:grid-cols-2" aria-label="Cajas por sucursal">
          {openSessions.map((session) => (
            <li key={session.id} className="rounded-card border border-line bg-panel p-5">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <h2 className="font-bold text-ink">{session.branch_name}</h2>
                  <p className="text-xs text-muted">
                    {session.number} · Desde {when(session.opened_at, session.branch)}
                  </p>
                  {session.opened_by_email ? (
                    <p className="text-xs text-muted">Abrió {session.opened_by_email}</p>
                  ) : null}
                </div>
                <Badge tone="active">Abierta</Badge>
              </div>
              <CashBreakdown session={session} />
              {session.notes ? (
                <p className="mt-3 whitespace-pre-line text-sm text-muted">{session.notes}</p>
              ) : null}
              <div className="mt-4 flex flex-wrap gap-2">
                {canManage ? (
                  <Button
                    onClick={() => {
                      setMessage('');
                      setClosing(session);
                      // Other people may have charged since this page loaded.
                      void openQuery.refetch();
                    }}
                  >
                    Cerrar caja
                  </Button>
                ) : null}
                {canSpend ? (
                  <Button
                    variant="secondary"
                    onClick={() => {
                      setMessage('');
                      setSpending(session);
                    }}
                  >
                    Gastos
                  </Button>
                ) : null}
              </div>
            </li>
          ))}
          {withoutCash.map((item) => (
            <li key={item.id} className="rounded-card border border-line bg-panel p-5">
              <div className="flex items-start justify-between gap-3">
                <h2 className="font-bold text-ink">{item.name}</h2>
                <Badge tone="inactive">Sin caja abierta</Badge>
              </div>
              <p className="mt-2 text-sm text-muted">
                Mientras no haya una caja abierta, aquí no se pueden registrar pagos en efectivo.
              </p>
              {canManage ? (
                <Button
                  className="mt-4"
                  variant="secondary"
                  onClick={() => {
                    setMessage('');
                    setOpening(item);
                  }}
                >
                  Abrir caja
                </Button>
              ) : null}
            </li>
          ))}
        </ul>
      ) : null}

      {canSpend ? <OtherExpenses key={companyId} when={when} /> : null}

      <div className="mb-3 mt-8 flex flex-wrap items-end justify-between gap-3">
        <h2 className="text-lg font-bold text-ink">Cajas anteriores</h2>
        <Field label="Sucursal" htmlFor="cash-branch-filter">
          <Select
            id="cash-branch-filter"
            value={branch}
            onChange={(event) => {
              setBranch(event.target.value);
              setPage(1);
            }}
          >
            <option value="">Todas las sucursales</option>
            {branches.map((item) => (
              <option key={item.id} value={item.id}>{item.name}</option>
            ))}
          </Select>
        </Field>
      </div>
      {history.isError ? (
        <ErrorBanner
          message="No se pudieron cargar las cajas anteriores."
          onRetry={() => void history.refetch()}
        />
      ) : null}
      {history.isPending ? <Skeleton rows={4} /> : null}
      {history.isSuccess && history.data.results.length === 0 ? (
        <EmptyState title="Sin cajas cerradas" description="Aquí verás cada caja después de cerrarla." />
      ) : null}
      {history.data && history.data.results.length > 0 ? (
        <>
          <div className="overflow-x-auto rounded-card border border-line bg-panel">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-line text-xs uppercase text-muted">
                <tr>
                  <th scope="col" className="px-4 py-3">Cierre</th>
                  <th scope="col" className="px-4 py-3">Sucursal</th>
                  <th scope="col" className="px-4 py-3 text-right">Esperado</th>
                  <th scope="col" className="px-4 py-3 text-right">Contado</th>
                  <th scope="col" className="px-4 py-3">Diferencia</th>
                  <th scope="col" className="px-4 py-3">Detalle</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {history.data.results.map((session) => (
                  <tr key={session.id}>
                    <td className="px-4 py-3">
                      {session.closed_at ? when(session.closed_at, session.branch) : '—'}
                    </td>
                    <td className="px-4 py-3">{session.branch_name}</td>
                    <td className="px-4 py-3 text-right">{formatMoney(session.expected_cash)}</td>
                    <td className="px-4 py-3 text-right">{formatMoney(session.closing_amount)}</td>
                    <td className="px-4 py-3">
                      <Difference value={Number(session.difference)} />
                    </td>
                    <td className="px-4 py-3">
                      <Button variant="ghost" onClick={() => setSelected(session)}>Ver</Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pagination page={page} count={history.data.count} onPage={setPage} />
        </>
      ) : null}

      {opening ? (
        <OpenCashDialog
          branch={opening}
          onClose={() => setOpening(null)}
          onDone={() => {
            setMessage(`Caja de ${opening.name} abierta.`);
            setOpening(null);
          }}
          onSettled={refresh}
        />
      ) : null}
      {closing ? (
        <CloseCashDialog
          session={openSessions.find((item) => item.id === closing.id) ?? closing}
          onClose={() => setClosing(null)}
          onDone={(session, counted) => {
            setMessage(closedMessage(session, counted));
            setClosing(null);
            setPage(1);
          }}
          onSettled={refresh}
        />
      ) : null}
      {spending ? (
        <CashExpensesDialog
          session={openSessions.find((item) => item.id === spending.id) ?? spending}
          when={when}
          onClose={() => setSpending(null)}
        />
      ) : null}
      {selected ? (
        <Dialog
          open
          onOpenChange={(next) => {
            if (!next) setSelected(null);
          }}
          title={`Caja ${selected.number}`}
          description={selected.branch_name}
          footer={<Button variant="secondary" onClick={() => setSelected(null)}>Volver</Button>}
        >
          <p className="text-sm text-muted">
            Abierta {when(selected.opened_at, selected.branch)}
            {selected.opened_by_email ? ` por ${selected.opened_by_email}` : ''}
          </p>
          {selected.closed_at ? (
            <p className="text-sm text-muted">
              Cerrada {when(selected.closed_at, selected.branch)}
              {selected.closed_by_email ? ` por ${selected.closed_by_email}` : ''}
            </p>
          ) : null}
          <CashBreakdown session={selected} />
          <div className="mt-2 flex justify-between text-sm">
            <span className="text-muted">Efectivo contado</span>
            <span>{formatMoney(selected.closing_amount)}</span>
          </div>
          <div className="mt-2 flex justify-between text-sm">
            <span className="text-muted">Diferencia</span>
            <Difference value={Number(selected.difference)} />
          </div>
          {selected.notes ? <Note title="Nota de apertura" text={selected.notes} /> : null}
          {selected.closing_notes ? (
            <Note title="Nota de cierre" text={selected.closing_notes} />
          ) : null}
          {can('expenses.read') ? <CashExpenseList session={selected} when={when} /> : null}
        </Dialog>
      ) : null}
    </section>
  );
}

function Difference({ value }: { value: number }) {
  return (
    <span className={value === 0 ? 'text-success' : 'font-semibold text-danger'}>
      {differenceLabel(value)}
    </span>
  );
}

function Note({ title, text }: { title: string; text: string }) {
  return (
    <div className="mt-3 text-sm">
      <p className="font-semibold text-ink">{title}</p>
      <p className="whitespace-pre-line text-muted">{text}</p>
    </div>
  );
}

function CashBreakdown({ session }: { session: CashSession }) {
  const rows = [
    ['Monto inicial', formatMoney(session.opening_amount)],
    ['Ventas en efectivo', `+ ${formatMoney(session.cash_sales_total)}`],
    ['Gastos en efectivo', `− ${formatMoney(session.cash_expenses_total)}`],
  ];
  return (
    <dl className="mt-4 space-y-2 text-sm">
      {rows.map(([label, value]) => (
        <div key={label} className="flex justify-between gap-3">
          <dt className="text-muted">{label}</dt>
          <dd>{value}</dd>
        </div>
      ))}
      <div className="flex justify-between gap-3 border-t border-line pt-2 font-semibold text-ink">
        <dt>Efectivo esperado</dt>
        <dd>{formatMoney(session.expected_cash)}</dd>
      </div>
    </dl>
  );
}

function OpenCashDialog({
  branch,
  onClose,
  onDone,
  onSettled,
}: {
  branch: BranchOption;
  onClose: () => void;
  onDone: () => void;
  onSettled: () => void;
}) {
  const [amount, setAmount] = useState('');
  const [notes, setNotes] = useState('');
  const [error, setError] = useState('');
  const open = useMutation({ mutationFn: cashApi.open, onSuccess: onDone, onSettled });

  function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const opening = parseAmount(amount);
    setError(opening === null ? AMOUNT_ERROR : '');
    if (opening === null) return;
    open.mutate({ branch: branch.id, opening_amount: opening, notes: notes.trim() });
  }

  return (
    <Dialog
      open
      onOpenChange={(next) => {
        if (!next) onClose();
      }}
      title="Abrir caja"
      description={branch.name}
    >
      <form className="space-y-4" onSubmit={submit} noValidate>
        <Field
          label="Efectivo inicial"
          htmlFor="cash-opening"
          error={error}
          hint="Lo que hay en la caja antes de empezar a cobrar."
        >
          <Input
            id="cash-opening"
            inputMode="decimal"
            value={amount}
            onChange={(event) => setAmount(event.target.value)}
          />
        </Field>
        <Field label="Nota (opcional)" htmlFor="cash-notes">
          <Textarea
            id="cash-notes"
            maxLength={2000}
            value={notes}
            onChange={(event) => setNotes(event.target.value)}
          />
        </Field>
        {open.isError ? (
          <ErrorBanner message={messageOf(open.error, 'No se pudo abrir la caja.')} />
        ) : null}
        <div className="flex justify-end gap-2">
          <Button type="button" variant="secondary" onClick={onClose}>Volver</Button>
          <Button type="submit" loading={open.isPending} loadingLabel="Abriendo…">Abrir caja</Button>
        </div>
      </form>
    </Dialog>
  );
}

function CloseCashDialog({
  session,
  onClose,
  onDone,
  onSettled,
}: {
  session: CashSession;
  onClose: () => void;
  onDone: (session: CashSession, counted: string) => void;
  onSettled: () => void;
}) {
  const [amount, setAmount] = useState('');
  const [notes, setNotes] = useState('');
  const [error, setError] = useState('');
  const counted = parseAmount(amount);
  const close = useMutation({
    mutationFn: (value: string) =>
      cashApi.close(session.id, { closing_amount: value, closing_notes: notes.trim() }),
    onSuccess: onDone,
    onSettled,
  });

  function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(counted === null ? AMOUNT_ERROR : '');
    if (counted !== null) close.mutate(counted);
  }

  return (
    <Dialog
      open
      onOpenChange={(next) => {
        if (!next) onClose();
      }}
      title="Cerrar caja"
      description={`${session.branch_name} · ${session.number}`}
    >
      <CashBreakdown session={session} />
      <form className="mt-4 space-y-4" onSubmit={submit} noValidate>
        <Field
          label="Efectivo contado"
          htmlFor="cash-closing"
          error={error}
          hint="Cuenta todo el efectivo, incluido el monto inicial."
        >
          <Input
            id="cash-closing"
            inputMode="decimal"
            value={amount}
            onChange={(event) => setAmount(event.target.value)}
          />
        </Field>
        {counted !== null ? (
          <p className="text-sm" aria-live="polite">
            <Difference value={Number(counted) - Number(session.expected_cash)} />
          </p>
        ) : null}
        <Field label="Nota de cierre (opcional)" htmlFor="cash-closing-notes">
          <Textarea
            id="cash-closing-notes"
            maxLength={2000}
            value={notes}
            onChange={(event) => setNotes(event.target.value)}
          />
        </Field>
        <p className="text-xs text-muted">
          Una caja cerrada no se puede volver a abrir ni admite anular sus ventas en efectivo.
        </p>
        {close.isError ? (
          <ErrorBanner message={messageOf(close.error, 'No se pudo cerrar la caja.')} />
        ) : null}
        <div className="flex justify-end gap-2">
          <Button type="button" variant="secondary" onClick={onClose}>Volver</Button>
          <Button type="submit" loading={close.isPending} loadingLabel="Cerrando…">Cerrar caja</Button>
        </div>
      </form>
    </Dialog>
  );
}
