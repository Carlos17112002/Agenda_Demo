import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';

import type { Booking } from '../../api/agenda';
import { ApiError } from '../../api/client';
import { queryKeys } from '../../api/queryKeys';
import { agendaApi } from '../../api/runtime';
import { useAuth } from '../../auth/AuthProvider';
import { Button } from '../../components/ui/Button';
import { ErrorBanner } from '../../components/ui/ErrorBanner';
import { Field, Select } from '../../components/ui/Field';
import { formatDateISO } from '../../lib/dates';
import { packageOptionLabel } from '../../lib/packages';

/** Shows the plan that covers a booking and lets staff use a session or give it back. */
export function BookingPackageSection({
  booking,
  timezone,
  canWrite,
  onChanged,
}: {
  booking: Booking;
  timezone: string;
  canWrite: boolean;
  onChanged: (booking: Booking) => void;
}) {
  const { company, hasFeature } = useAuth();
  const companyId = company?.id ?? '';
  const queryClient = useQueryClient();
  const [selected, setSelected] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const params = {
    customer: booking.customer,
    service: booking.service,
    date: formatDateISO(booking.start_at, timezone),
  };
  const canChange = canWrite && booking.status !== 'canceled';
  const optionsQuery = useQuery({
    queryKey: queryKeys.packageOptions(companyId, params),
    queryFn: () => agendaApi.packageOptions(params),
    enabled: Boolean(companyId) && canChange && !booking.customer_package && hasFeature('sales'),
  });
  const options = optionsQuery.data ?? [];

  async function change(customerPackage: string | null) {
    setBusy(true);
    setError('');
    try {
      const updated = await agendaApi.setBookingPackage(booking.id, customerPackage);
      void queryClient.invalidateQueries({ queryKey: ['bookings', companyId] });
      void queryClient.invalidateQueries({ queryKey: ['package-options', companyId] });
      void queryClient.invalidateQueries({ queryKey: ['customer-packages', companyId] });
      onChanged(updated);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : 'No se pudo cambiar el plan de la cita.');
    } finally {
      setBusy(false);
    }
  }

  if (!booking.customer_package && options.length === 0) return null;

  return (
    <section
      aria-label="Plan de sesiones"
      className="mt-4 rounded-lg border border-line bg-surface p-3"
    >
      {error ? <ErrorBanner message={error} /> : null}
      {booking.customer_package ? (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-sm text-ink">
            {booking.status === 'canceled'
              ? `La sesión volvió al plan «${booking.customer_package_name}».`
              : `Usa 1 sesión del plan «${booking.customer_package_name}».`}
          </p>
          {canChange ? (
            <Button variant="secondary" loading={busy} onClick={() => void change(null)}>
              Devolver sesión
            </Button>
          ) : null}
        </div>
      ) : (
        <div className="flex flex-wrap items-end gap-2">
          <Field
            label="Este cliente tiene un plan"
            htmlFor="booking-detail-package"
            className="min-w-64 flex-1"
          >
            <Select
              id="booking-detail-package"
              value={selected || options[0]?.id}
              onChange={(event) => setSelected(event.target.value)}
            >
              {options.map((option) => (
                <option key={option.id} value={option.id}>
                  {packageOptionLabel(option)}
                </option>
              ))}
            </Select>
          </Field>
          <Button
            loading={busy}
            onClick={() => {
              const chosen = options.find((option) => option.id === selected) ?? options[0];
              if (chosen) void change(chosen.id);
            }}
          >
            Usar una sesión
          </Button>
        </div>
      )}
    </section>
  );
}
