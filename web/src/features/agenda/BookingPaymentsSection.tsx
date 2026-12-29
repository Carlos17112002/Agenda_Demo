import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';

import type { Booking, BookingPayment, BookingPayments, PaymentMethod } from '../../api/agenda';
import { ApiError } from '../../api/client';
import { queryKeys } from '../../api/queryKeys';
import { agendaApi } from '../../api/runtime';
import { useAuth } from '../../auth/AuthProvider';
import { Button } from '../../components/ui/Button';
import { ErrorBanner } from '../../components/ui/ErrorBanner';
import { Field, Input, Select } from '../../components/ui/Field';
import { formatDateTime } from '../../lib/dates';
import { formatMoney, parseAmount } from '../../lib/format';

const METHODS: { value: PaymentMethod; label: string }[] = [
  { value: 'transfer', label: 'Transferencia' },
  { value: 'cash', label: 'Efectivo' },
  { value: 'card', label: 'Tarjeta' },
  { value: 'other', label: 'Otro' },
];

function messageOf(error: unknown, fallback: string): string {
  return error instanceof ApiError ? error.message : fallback;
}

/** Deposits and payments of a booking, with what is still owed. */
export function BookingPaymentsSection({ booking, timezone }: { booking: Booking; timezone: string }) {
  const { company, can, hasFeature } = useAuth();
  const companyId = company?.id ?? '';
  const queryClient = useQueryClient();
  const [adding, setAdding] = useState(false);
  const canWrite = can('sales.write');
  const queryKey = queryKeys.bookingPayments(companyId, booking.id);
  const query = useQuery({
    queryKey,
    queryFn: () => agendaApi.bookingPayments(booking.id),
    enabled:
      Boolean(companyId) && hasFeature('sales') && can('sales.read') && Number(booking.price) > 0,
  });

  function onSaved(data: BookingPayments) {
    queryClient.setQueryData(queryKey, data);
    for (const name of [
      'sales', 'cash-sessions', 'cash-summary', 'sales-summary', 'customer-history',
    ]) {
      void queryClient.invalidateQueries({ queryKey: [name, companyId] });
    }
  }

  if (query.isError) {
    return (
      <div className="mt-4">
        <ErrorBanner
          message="No se pudieron cargar los pagos de la reserva."
          onRetry={() => void query.refetch()}
        />
      </div>
    );
  }
  if (!query.data) return null;
  const { payments, paid, balance, kept } = query.data;
  const canceled = booking.status === 'canceled';
  const hasPayments = payments.length > 0;
  // Nothing to charge: a plan covers it, or it was canceled without money in between.
  if (!hasPayments && (canceled || booking.customer_package)) return null;
  const settled = Number(balance) <= 0;

  return (
    <section aria-label="Pagos" className="mt-4 rounded-lg border border-line bg-surface p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-ink">Pagos</h3>
          <p className="text-sm text-ink">
            {kept
              ? `Abono conservado: ${formatMoney(paid)}`
              : settled
                ? `Pagada: ${formatMoney(paid)}`
                : canceled
                  ? `Abonado ${formatMoney(paid)}`
                  : hasPayments
                    ? `Abonado ${formatMoney(paid)} · Falta ${formatMoney(balance)}`
                    : `Sin pagos · Falta ${formatMoney(balance)}`}
          </p>
        </div>
        {canWrite && !canceled && !settled && !booking.customer_package && !adding ? (
          <Button variant="secondary" onClick={() => setAdding(true)}>
            {hasPayments ? 'Registrar pago' : 'Registrar abono'}
          </Button>
        ) : null}
      </div>

      {canceled && hasPayments && !kept ? (
        <p className="mt-2 text-sm text-muted">
          La reserva se canceló con dinero recibido. Si lo devuelves al cliente, quita el pago aquí.
        </p>
      ) : null}
      {canWrite && hasPayments && !settled && (canceled || booking.status === 'no_show') ? (
        <KeepDeposit bookingId={booking.id} amount={formatMoney(paid)} onKept={onSaved} />
      ) : null}

      {hasPayments ? (
        <ul className="mt-2 divide-y divide-line">
          {payments.map((payment) => (
            <PaymentItem
              key={payment.id}
              bookingId={booking.id}
              payment={payment}
              timezone={timezone}
              canUndo={canWrite}
              onUndone={onSaved}
            />
          ))}
        </ul>
      ) : null}

      {adding && !settled ? (
        <PaymentForm
          bookingId={booking.id}
          balance={balance}
          onCancel={() => setAdding(false)}
          onSaved={(data) => {
            setAdding(false);
            onSaved(data);
          }}
        />
      ) : null}
    </section>
  );
}

function KeepDeposit({
  bookingId,
  amount,
  onKept,
}: {
  bookingId: string;
  amount: string;
  onKept: (data: BookingPayments) => void;
}) {
  const [confirming, setConfirming] = useState(false);
  const keep = useMutation({
    mutationFn: () => agendaApi.keepBookingDeposit(bookingId),
    onSuccess: onKept,
  });

  return (
    <div className="mt-2 text-sm">
      {keep.isError ? (
        <ErrorBanner message={messageOf(keep.error, 'No se pudo conservar el abono.')} />
      ) : null}
      {confirming ? (
        <div className="flex flex-wrap items-center gap-2">
          <p className="text-ink">
            {`¿Quedarte con el abono? ${amount} contarán como venta y no quedará saldo por cobrar.`}
          </p>
          <Button loading={keep.isPending} onClick={() => keep.mutate()}>Sí, conservar</Button>
          <Button variant="ghost" disabled={keep.isPending} onClick={() => setConfirming(false)}>
            No
          </Button>
        </div>
      ) : (
        <Button variant="secondary" onClick={() => setConfirming(true)}>Conservar abono</Button>
      )}
    </div>
  );
}

function PaymentItem({
  bookingId,
  payment,
  timezone,
  canUndo,
  onUndone,
}: {
  bookingId: string;
  payment: BookingPayment;
  timezone: string;
  canUndo: boolean;
  onUndone: (data: BookingPayments) => void;
}) {
  const [confirming, setConfirming] = useState(false);
  const undo = useMutation({
    mutationFn: () => agendaApi.undoBookingPayment(bookingId, payment.id),
    onSuccess: onUndone,
  });
  const amount = formatMoney(payment.amount);

  return (
    <li className="py-2 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="min-w-0">
          <p className="font-medium text-ink">
            {amount} · {payment.method_display}
          </p>
          <p className="break-words text-xs text-muted">
            {formatDateTime(payment.created_at, timezone)}
            {payment.reference ? ` · ${payment.reference}` : ''}
          </p>
        </div>
        {canUndo && !confirming ? (
          <Button variant="ghost" aria-label={`Quitar pago de ${amount}`} onClick={() => setConfirming(true)}>
            Quitar
          </Button>
        ) : null}
      </div>
      {undo.isError ? (
        <ErrorBanner message={messageOf(undo.error, 'No se pudo quitar el pago.')} />
      ) : null}
      {confirming ? (
        <div className="mt-2 flex flex-wrap items-center gap-2">
          <p className="text-ink">{`¿Quitar este pago? ${amount} dejarán de contarse como recibidos.`}</p>
          <Button variant="danger" loading={undo.isPending} onClick={() => undo.mutate()}>
            Sí, quitar
          </Button>
          <Button variant="ghost" disabled={undo.isPending} onClick={() => setConfirming(false)}>
            No
          </Button>
        </div>
      ) : null}
    </li>
  );
}

function PaymentForm({
  bookingId,
  balance,
  onCancel,
  onSaved,
}: {
  bookingId: string;
  balance: string;
  onCancel: () => void;
  onSaved: (data: BookingPayments) => void;
}) {
  const [amount, setAmount] = useState('');
  const [method, setMethod] = useState<PaymentMethod>('transfer');
  const [reference, setReference] = useState('');
  const [amountError, setAmountError] = useState('');
  const save = useMutation({
    mutationFn: (value: string) =>
      agendaApi.recordBookingPayment(bookingId, {
        method,
        amount: value,
        ...(reference.trim() ? { reference: reference.trim() } : {}),
      }),
    onSuccess: onSaved,
  });

  function submit() {
    const value = parseAmount(amount);
    if (value === null || Number(value) <= 0) {
      setAmountError('Ingresa un monto mayor que 0, sin puntos de miles.');
      return;
    }
    if (Number(value) > Number(balance)) {
      setAmountError(`Falta por pagar ${formatMoney(balance)}; no puedes registrar más que eso.`);
      return;
    }
    setAmountError('');
    save.mutate(value);
  }

  return (
    <form
      noValidate
      className="mt-3 space-y-3 border-t border-line pt-3"
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
    >
      {save.isError ? (
        <ErrorBanner message={messageOf(save.error, 'No se pudo registrar el pago.')} />
      ) : null}
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Monto recibido" htmlFor="booking-payment-amount" error={amountError}>
          <Input
            id="booking-payment-amount"
            inputMode="decimal"
            autoComplete="off"
            value={amount}
            onChange={(event) => setAmount(event.target.value)}
          />
        </Field>
        <Field label="Medio de pago" htmlFor="booking-payment-method">
          <Select
            id="booking-payment-method"
            value={method}
            onChange={(event) => setMethod(event.target.value as PaymentMethod)}
          >
            {METHODS.map((item) => (
              <option key={item.value} value={item.value}>{item.label}</option>
            ))}
          </Select>
        </Field>
      </div>
      <Field label="Referencia (opcional)" htmlFor="booking-payment-reference">
        <Input
          id="booking-payment-reference"
          maxLength={120}
          placeholder="N.º de transferencia o comprobante"
          value={reference}
          onChange={(event) => setReference(event.target.value)}
        />
      </Field>
      {method === 'cash' ? (
        <p className="text-xs text-muted">Se suma al efectivo de la caja abierta de la sucursal.</p>
      ) : null}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" loading={save.isPending}>Guardar pago</Button>
        <Button
          type="button"
          variant="secondary"
          onClick={() => {
            setAmountError('');
            setAmount(String(Number(balance)));
          }}
        >
          {`Usar lo que falta (${formatMoney(balance)})`}
        </Button>
        <Button type="button" variant="ghost" disabled={save.isPending} onClick={onCancel}>
          Cancelar
        </Button>
      </div>
    </form>
  );
}
