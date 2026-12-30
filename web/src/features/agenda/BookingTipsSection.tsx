import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';

import type { Booking, BookingTip, PaymentMethod } from '../../api/agenda';
import { ApiError } from '../../api/client';
import { queryKeys } from '../../api/queryKeys';
import { agendaApi } from '../../api/runtime';
import { useAuth } from '../../auth/AuthProvider';
import { Button } from '../../components/ui/Button';
import { ErrorBanner } from '../../components/ui/ErrorBanner';
import { Field, Input, Select } from '../../components/ui/Field';
import { formatMoney, parseAmount } from '../../lib/format';
import { PAYMENT_METHODS } from './paymentMethods';

/** Tips for the worker of a booking; they never count as sales or drawer cash. */
export function BookingTipsSection({ booking }: { booking: Booking }) {
  const { company, can, hasFeature } = useAuth();
  const companyId = company?.id ?? '';
  const queryClient = useQueryClient();
  const [adding, setAdding] = useState(false);
  const canWrite = can('sales.write');
  const queryKey = queryKeys.bookingTips(companyId, booking.id);
  const query = useQuery({
    queryKey,
    queryFn: () => agendaApi.bookingTips(booking.id),
    enabled: Boolean(companyId) && hasFeature('sales') && can('sales.read'),
  });

  function onSaved(data: BookingTip[]) {
    setAdding(false);
    queryClient.setQueryData(queryKey, data);
    void queryClient.invalidateQueries({ queryKey: ['tips-summary', companyId] });
  }

  const undo = useMutation({
    mutationFn: (tipId: string) => agendaApi.undoBookingTip(booking.id, tipId),
    onSuccess: onSaved,
  });

  if (query.isError) {
    return (
      <div className="mt-4">
        <ErrorBanner
          message="No se pudieron cargar las propinas de la reserva."
          onRetry={() => void query.refetch()}
        />
      </div>
    );
  }
  if (!query.data) return null;
  const tips = query.data;
  const canAdd = canWrite && !['canceled', 'no_show'].includes(booking.status);
  if (tips.length === 0 && !canAdd) return null;

  return (
    <section aria-label="Propina" className="mt-4 rounded-lg border border-line bg-surface p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-ink">Propina</h3>
          {tips.length === 0 ? <p className="text-sm text-muted">Sin propina.</p> : null}
        </div>
        {canAdd && !adding ? (
          <Button variant="secondary" onClick={() => setAdding(true)}>Agregar propina</Button>
        ) : null}
      </div>
      {undo.isError ? (
        <ErrorBanner
          message={undo.error instanceof ApiError ? undo.error.message : 'No se pudo quitar la propina.'}
        />
      ) : null}
      {tips.length > 0 ? (
        <ul className="mt-1 divide-y divide-line">
          {tips.map((tip) => (
            <li key={tip.id} className="flex flex-wrap items-center justify-between gap-2 py-1 text-sm">
              <span className="text-ink">
                {formatMoney(tip.amount)} · {tip.method_display} · para {tip.worker_name}
                {tip.delivered ? ' · entregada' : ''}
              </span>
              {canWrite && !tip.delivered ? (
                <Button
                  variant="ghost"
                  disabled={undo.isPending}
                  aria-label={`Quitar propina de ${formatMoney(tip.amount)}`}
                  onClick={() => undo.mutate(tip.id)}
                >
                  Quitar
                </Button>
              ) : null}
            </li>
          ))}
        </ul>
      ) : null}
      {adding && canAdd ? (
        <TipForm booking={booking} onCancel={() => setAdding(false)} onSaved={onSaved} />
      ) : null}
    </section>
  );
}

function TipForm({
  booking,
  onCancel,
  onSaved,
}: {
  booking: Booking;
  onCancel: () => void;
  onSaved: (data: BookingTip[]) => void;
}) {
  const [amount, setAmount] = useState('');
  const [method, setMethod] = useState<PaymentMethod>('card');
  const [amountError, setAmountError] = useState('');
  const save = useMutation({
    mutationFn: (value: string) =>
      agendaApi.recordBookingTip(booking.id, { method, amount: value }),
    onSuccess: onSaved,
  });

  return (
    <form
      noValidate
      className="mt-3 space-y-3 border-t border-line pt-3"
      onSubmit={(event) => {
        event.preventDefault();
        const value = parseAmount(amount);
        if (value === null || Number(value) <= 0) {
          setAmountError('Ingresa un monto mayor que 0, sin puntos de miles.');
          return;
        }
        setAmountError('');
        save.mutate(value);
      }}
    >
      {save.isError ? (
        <ErrorBanner
          message={save.error instanceof ApiError ? save.error.message : 'No se pudo guardar la propina.'}
        />
      ) : null}
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Monto de la propina" htmlFor="booking-tip-amount" error={amountError}>
          <Input
            id="booking-tip-amount"
            inputMode="decimal"
            autoComplete="off"
            value={amount}
            onChange={(event) => setAmount(event.target.value)}
          />
        </Field>
        <Field label="Cómo la dejó" htmlFor="booking-tip-method">
          <Select
            id="booking-tip-method"
            value={method}
            onChange={(event) => setMethod(event.target.value as PaymentMethod)}
          >
            {PAYMENT_METHODS.map((item) => (
              <option key={item.value} value={item.value}>{item.label}</option>
            ))}
          </Select>
        </Field>
      </div>
      <p className="text-xs text-muted">
        {method === 'cash'
          ? `Entrégala a ${booking.worker_name} en el momento: no se suma a la caja.`
          : `Quedará por entregar a ${booking.worker_name} en Comisiones. No cuenta como venta.`}
      </p>
      <div className="flex flex-wrap gap-2">
        <Button type="submit" loading={save.isPending}>Guardar propina</Button>
        <Button type="button" variant="ghost" disabled={save.isPending} onClick={onCancel}>
          Cancelar
        </Button>
      </div>
    </form>
  );
}
