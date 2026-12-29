import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { useState } from 'react';
import { describe, expect, test } from 'vitest';

import type { Booking } from '../../api/agenda';
import { AuthContext } from '../../auth/AuthProvider';
import { makeAuthValue } from '../../test/factories';
import { server } from '../../test/server';
import { BookingDetailDialog } from './BookingDetailDialog';

const baseBooking: Booking = {
  id: 'booking-1',
  company: 'company-a',
  branch: 'branch-1',
  branch_name: 'Providencia',
  customer: 'customer-1',
  customer_name: 'Ana Díaz',
  customer_email: 'ana@example.com',
  service: 'service-1',
  service_name: 'Corte de cabello',
  worker: 'worker-1',
  worker_name: 'Paula Rojas',
  start_at: '2026-11-12T13:00:00Z',
  end_at: '2026-11-12T13:30:00Z',
  duration_minutes: 30,
  price: '12000.00',
  status: 'scheduled',
  status_display: 'Agendada',
  source: 'staff',
  source_display: 'Equipo',
  notes: '',
  public_code: 'ABCDEFGHIJ',
  canceled_at: null,
  canceled_reason: '',
  recurrence_series: null,
  recurrence_index: null,
  recurrence_count: null,
  recurrence_interval_weeks: null,
  customer_package: null,
  customer_package_name: null,
  created_at: '2026-11-11T12:00:00Z',
  updated_at: '2026-11-11T12:00:00Z',
};

function Harness({
  initial = baseBooking,
  canWrite = true,
}: {
  initial?: Booking;
  canWrite?: boolean;
}) {
  const [booking, setBooking] = useState<Booking | null>(initial);
  return (
    <BookingDetailDialog
      booking={booking}
      timezone="America/Santiago"
      canWrite={canWrite}
      onClose={() => setBooking(null)}
      onChanged={(updated) => setBooking(updated)}
    />
  );
}

function renderDetail(
  options: { initial?: Booking; canWrite?: boolean } = {},
  auth: Parameters<typeof makeAuthValue>[0] = {},
) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <AuthContext.Provider value={makeAuthValue(auth)}>
      <QueryClientProvider client={queryClient}>
        <Harness {...options} />
      </QueryClientProvider>
    </AuthContext.Provider>,
  );
}

describe('BookingDetailDialog', () => {
  test('confirma la reserva y refleja el nuevo estado', async () => {
    server.use(
      http.post('http://api.test/api/v1/bookings/booking-1/confirm/', () =>
        HttpResponse.json({ ...baseBooking, status: 'confirmed', status_display: 'Confirmada' }),
      ),
    );
    renderDetail();

    await userEvent.click(screen.getByRole('button', { name: 'Confirmar' }));

    expect(await screen.findByText('Confirmada')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Confirmar' })).not.toBeInTheDocument();
  });

  test('muestra el conflicto al reprogramar', async () => {
    server.use(
      http.get('http://api.test/api/v1/workers/', () =>
        HttpResponse.json({
          count: 1,
          next: null,
          previous: null,
          results: [
            {
              id: 'worker-1',
              company: 'company-a',
              membership: null,
              first_name: 'Paula',
              last_name: 'Rojas',
              display_name: 'Paula Rojas',
              email: '',
              phone: '',
              job_title: 'Estilista',
              color: '#10b981',
              branches: ['branch-1'],
              active: true,
              created_at: '2026-11-11T12:00:00Z',
              updated_at: '2026-11-11T12:00:00Z',
            },
          ],
        }),
      ),
      http.get('http://api.test/api/v1/bookings/availability/', () =>
        HttpResponse.json({
          date: '2026-11-12',
          timezone: 'America/Santiago',
          slots: [
            { start_at: '2026-11-12T13:30:00Z', end_at: '2026-11-12T14:00:00Z', label: '10:30' },
          ],
        }),
      ),
      http.post('http://api.test/api/v1/bookings/booking-1/reschedule/', () =>
        HttpResponse.json(
          { detail: 'El horario seleccionado ya no está disponible.' },
          { status: 409 },
        ),
      ),
    );
    renderDetail();

    await userEvent.click(screen.getByRole('button', { name: 'Reprogramar' }));
    await userEvent.click(await screen.findByRole('button', { name: '10:30' }));
    await userEvent.click(screen.getByRole('button', { name: 'Reprogramar reserva' }));

    expect(
      await screen.findByText('El horario seleccionado ya no está disponible.'),
    ).toBeInTheDocument();
  });

  test('guarda las notas con PATCH', async () => {
    let body: unknown;
    server.use(
      http.patch('http://api.test/api/v1/bookings/booking-1/', async ({ request }) => {
        body = await request.json();
        return HttpResponse.json({ ...baseBooking, notes: 'Llegó antes' });
      }),
    );
    renderDetail();

    await userEvent.type(screen.getByLabelText('Notas de la reserva'), 'Llegó antes');
    await userEvent.click(screen.getByRole('button', { name: 'Guardar notas' }));

    await waitFor(() => expect(body).toEqual({ notes: 'Llegó antes' }));
  });

  test('cancela esta cita y las próximas de su serie', async () => {
    const recurringBooking: Booking = {
      ...baseBooking,
      recurrence_series: 'series-1',
      recurrence_index: 2,
      recurrence_count: 4,
      recurrence_interval_weeks: 1,
      customer_package: null,
      customer_package_name: null,
    };
    let body: unknown;
    server.use(
      http.post('http://api.test/api/v1/bookings/booking-1/cancel-series/', async ({ request }) => {
        body = await request.json();
        return HttpResponse.json({
          canceled_count: 3,
          bookings: [{ ...recurringBooking, status: 'canceled', status_display: 'Cancelada' }],
        });
      }),
    );
    renderDetail({ initial: recurringBooking });

    expect(screen.getByText(/Cita 2 de 4/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Cancelar esta y las próximas' }));
    await userEvent.type(screen.getByLabelText('Motivo de cancelación', { selector: 'input' }), 'Cliente reorganizó sus citas');
    await userEvent.click(screen.getByRole('button', { name: 'Confirmar cancelación de la serie' }));

    await waitFor(() => expect(body).toEqual({ reason: 'Cliente reorganizó sus citas' }));
    expect(await screen.findByText('Cancelada')).toBeInTheDocument();
  });

  test('sin permiso de escritura no muestra acciones', () => {
    renderDetail({ canWrite: false });
    expect(screen.queryByRole('button', { name: 'Confirmar' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Reprogramar' })).not.toBeInTheDocument();
  });

  test('devuelve el foco al disparador al cerrar', async () => {
    function FocusHarness() {
      const [booking, setBooking] = useState<Booking | null>(null);
      return (
        <>
          <button type="button" onClick={() => setBooking(baseBooking)}>
            Abrir detalle
          </button>
          <BookingDetailDialog
            booking={booking}
            timezone="America/Santiago"
            canWrite
            onClose={() => setBooking(null)}
            onChanged={setBooking}
          />
        </>
      );
    }
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <AuthContext.Provider value={makeAuthValue()}>
        <QueryClientProvider client={queryClient}>
          <FocusHarness />
        </QueryClientProvider>
      </AuthContext.Provider>,
    );

    const trigger = screen.getByRole('button', { name: 'Abrir detalle' });
    await userEvent.click(trigger);
    expect(screen.getByRole('dialog')).toBeInTheDocument();

    await userEvent.keyboard('{Escape}');

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(trigger).toHaveFocus();
  });

  test('copia el enlace para que el cliente confirme una cita futura', async () => {
    const user = userEvent.setup();
    const future = new Date(Date.now() + 86_400_000).toISOString();
    renderDetail({ initial: { ...baseBooking, start_at: future } });

    await user.click(screen.getByRole('button', { name: 'Copiar enlace para confirmar' }));

    expect(await screen.findByText(/Enlace copiado/)).toBeInTheDocument();
    const copied = await navigator.clipboard.readText();
    expect(new URL(copied).pathname).toBe('/b/estudio-aurora/reserva/ABCDEFGHIJ/');
    expect(new URL(copied).search).toBe('?confirmar=1');
  });

  test('usa una sesión del plan y permite devolverla', async () => {
    const sent: unknown[] = [];
    server.use(
      http.get('http://api.test/api/v1/bookings/package-options/', () =>
        HttpResponse.json([
          { id: 'plan-a', name: 'Pack corte', session_count: 3, sessions_remaining: 1, expires_on: null },
        ]),
      ),
      http.post('http://api.test/api/v1/bookings/booking-1/package/', async ({ request }) => {
        const body = (await request.json()) as { customer_package: string | null };
        sent.push(body.customer_package);
        return HttpResponse.json({
          ...baseBooking,
          customer_package: body.customer_package,
          customer_package_name: body.customer_package ? 'Pack corte' : null,
        });
      }),
    );
    renderDetail({}, { hasFeature: () => true });

    expect(await screen.findByText('Pack corte · queda 1 de 3')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Usar una sesión' }));
    expect(await screen.findByText('Usa 1 sesión del plan «Pack corte».')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Devolver sesión' }));

    expect(await screen.findByRole('button', { name: 'Usar una sesión' })).toBeInTheDocument();
    expect(sent).toEqual(['plan-a', null]);
  });

  test('una cita cancelada informa que la sesión volvió al plan', () => {
    renderDetail({
      initial: {
        ...baseBooking,
        status: 'canceled',
        customer_package: 'plan-a',
        customer_package_name: 'Pack corte',
      },
    });
    expect(screen.getByText('La sesión volvió al plan «Pack corte».')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Devolver sesión' })).toBeNull();
  });

  test('no ofrece el enlace si la cita ya pasó', () => {
    renderDetail({ initial: { ...baseBooking, start_at: '2020-01-01T12:00:00Z' } });
    expect(screen.queryByRole('button', { name: 'Copiar enlace para confirmar' })).toBeNull();
  });

  test('ofrece avisar por WhatsApp solo en citas próximas', async () => {
    const start = new Date(Date.now() + 86_400_000).toISOString();
    const initial = { ...baseBooking, start_at: start, customer_phone: '9 1234 5678' };
    renderDetail({ initial });

    const link = await screen.findByRole('link', { name: 'Avisar por WhatsApp' });
    const url = new URL(link.getAttribute('href')!);
    expect(url.pathname).toBe('/56912345678');
    expect(url.searchParams.get('text')).toContain('Corte de cabello');
    expect(url.searchParams.get('text')).toContain('/reserva/ABCDEFGHIJ/?confirmar=1');
  });

  test('no ofrece WhatsApp en citas pasadas', () => {
    renderDetail({
      initial: { ...baseBooking, start_at: '2020-01-01T13:00:00Z', customer_phone: '912345678' },
    });
    expect(screen.queryByRole('link', { name: 'Avisar por WhatsApp' })).not.toBeInTheDocument();
  });

  test('explica qué falta si el teléfono no sirve', () => {
    renderDetail({
      initial: { ...baseBooking, start_at: new Date(Date.now() + 86_400_000).toISOString() },
    });
    expect(screen.queryByRole('link', { name: 'Avisar por WhatsApp' })).not.toBeInTheDocument();
    expect(screen.getByText(/agrega un teléfono válido/)).toBeInTheDocument();
  });
});
