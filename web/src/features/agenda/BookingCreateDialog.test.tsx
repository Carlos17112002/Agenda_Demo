import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { describe, expect, test, vi } from 'vitest';

import { AuthContext } from '../../auth/AuthProvider';
import { makeAuthValue } from '../../test/factories';
import { server } from '../../test/server';
import { BookingCreateDialog } from './BookingCreateDialog';
import type { CalendarSlot } from './agendaLayout';

const bookingFixture = {
  id: 'booking-9',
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

const baseHandlers = [
  http.get('http://api.test/api/v1/services/', () =>
    HttpResponse.json({
      count: 1,
      next: null,
      previous: null,
      results: [
        {
          id: 'service-1',
          company: 'company-a',
          name: 'Corte de cabello',
          description: '',
          duration_minutes: 30,
          price: '12000.00',
          buffer_before_minutes: 0,
          buffer_after_minutes: 0,
          branches: ['branch-1'],
          active: true,
          created_at: '2026-11-11T12:00:00Z',
          updated_at: '2026-11-11T12:00:00Z',
        },
      ],
    }),
  ),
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
  http.get('http://api.test/api/v1/customers/', () =>
    HttpResponse.json({
      count: 1,
      next: null,
      previous: null,
      results: [
        {
          id: 'customer-1',
          company: 'company-a',
          first_name: 'Ana',
          last_name: 'Díaz',
          display_name: 'Ana Díaz',
          email: 'ana@example.com',
          phone: '',
          document_id: '',
          notes: '',
          active: true,
          created_at: '2026-11-11T12:00:00Z',
          updated_at: '2026-11-11T12:00:00Z',
        },
      ],
    }),
  ),
  http.get('http://api.test/api/v1/customers/customer-1/', () =>
    HttpResponse.json({
      id: 'customer-1',
      display_name: 'Ana Díaz',
      notes: 'Prefiere la mañana',
      tags: [],
    }),
  ),
  http.get('http://api.test/api/v1/customers/customer-1/history/', () =>
    HttpResponse.json({
      events: [],
      count: 0,
      booking_summary: { visits: 4, no_shows: 3, canceled: 0, last_visit_at: null },
    }),
  ),
  http.get('http://api.test/api/v1/bookings/availability/', () =>
    HttpResponse.json({
      date: '2026-11-12',
      timezone: 'America/Santiago',
      slots: [
        { start_at: '2026-11-12T13:00:00Z', end_at: '2026-11-12T13:30:00Z', label: '10:00' },
        { start_at: '2026-11-12T13:30:00Z', end_at: '2026-11-12T14:00:00Z', label: '10:30' },
      ],
    }),
  ),
];

function renderDialog(
  open = true,
  initialSlot: CalendarSlot | null = null,
  auth: Parameters<typeof makeAuthValue>[0] = {},
) {
  const onCreated = vi.fn();
  const onOpenChange = vi.fn();
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <AuthContext.Provider value={makeAuthValue(auth)}>
      <QueryClientProvider client={queryClient}>
        <BookingCreateDialog
          open={open}
          onOpenChange={onOpenChange}
          defaultBranchId="branch-1"
          defaultDate="2026-11-12"
          initialSlot={initialSlot}
          onCreated={onCreated}
        />
      </QueryClientProvider>
    </AuthContext.Provider>,
  );
  return { onCreated, onOpenChange, queryClient };
}

async function chooseServiceWorkerAndSlot() {
  await screen.findByRole('option', { name: 'Corte de cabello · 30 min' });
  await userEvent.selectOptions(screen.getByLabelText('Servicio'), 'service-1');
  await screen.findByRole('option', { name: 'Paula Rojas' });
  await userEvent.selectOptions(screen.getByLabelText('Trabajador'), 'worker-1');
  await userEvent.click(await screen.findByRole('button', { name: '10:00' }));
}

describe('BookingCreateDialog', () => {
  test('crea la reserva con un cliente existente y un cupo disponible', async () => {
    let created: unknown;
    server.use(
      ...baseHandlers,
      http.post('http://api.test/api/v1/bookings/', async ({ request }) => {
        created = await request.json();
        return HttpResponse.json(bookingFixture, { status: 201 });
      }),
    );
    const { onCreated, onOpenChange } = renderDialog();

    await chooseServiceWorkerAndSlot();
    await screen.findByRole('option', { name: /Ana Díaz/ });
    await userEvent.selectOptions(screen.getByLabelText('Cliente'), 'customer-1');
    await userEvent.click(screen.getByRole('button', { name: 'Crear reserva' }));

    await waitFor(() =>
      expect(created).toMatchObject({
        branch: 'branch-1',
        service: 'service-1',
        worker: 'worker-1',
        customer: 'customer-1',
        start_at: '2026-11-12T13:00:00Z',
      }),
    );
    expect(onCreated).toHaveBeenCalledWith(expect.objectContaining({ id: 'booking-9' }), 1);
    expect(onOpenChange).toHaveBeenCalledWith(false);
  });

  test('al elegir un cliente muestra sus notas y ausencias, sin editarlas', async () => {
    server.use(...baseHandlers);
    renderDialog();
    await screen.findByRole('option', { name: /Ana Díaz/ });
    expect(screen.queryByText(/^Sobre/)).not.toBeInTheDocument();

    await userEvent.selectOptions(screen.getByLabelText('Cliente'), 'customer-1');
    expect(await screen.findByRole('heading', { name: 'Sobre Ana Díaz' })).toBeInTheDocument();
    expect(screen.getByText('Prefiere la mañana')).toBeInTheDocument();
    expect(await screen.findByText('3 ausencias')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Editar nota' })).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: 'Nuevo cliente' }));
    expect(screen.queryByText('Sobre Ana Díaz')).not.toBeInTheDocument();
  });

  test('el cliente elegido sigue visible al buscar otro nombre', async () => {
    const person = (id: string, name: string) => ({ id, display_name: name, email: '' });
    let searched = false;
    server.use(
      http.get('http://api.test/api/v1/customers/', ({ request }) => {
        const search = new URL(request.url).searchParams.get('search');
        if (search) searched = true;
        const results = search
          ? [person('customer-2', 'Beto Soto')]
          : [person('customer-1', 'Ana Díaz'), person('customer-2', 'Beto Soto')];
        return HttpResponse.json({ count: results.length, next: null, previous: null, results });
      }),
      ...baseHandlers.filter((handler) => handler.info.path !== 'http://api.test/api/v1/customers/'),
    );
    renderDialog();
    await screen.findByRole('option', { name: 'Ana Díaz' });
    await userEvent.selectOptions(screen.getByLabelText('Cliente'), 'customer-1');

    await userEvent.type(screen.getByLabelText('Buscar cliente'), 'Beto');
    await waitFor(() => expect(searched).toBe(true));
    await screen.findByRole('option', { name: 'Beto Soto' });
    expect(screen.getByLabelText('Cliente')).toHaveDisplayValue('Ana Díaz');

    await userEvent.selectOptions(screen.getByLabelText('Cliente'), 'customer-2');
    expect(screen.getByLabelText('Cliente')).toHaveDisplayValue('Beto Soto');
  });

  test('crea una serie con todas las citas solicitadas', async () => {
    let requestBody: unknown;
    const seriesBooking = {
      ...bookingFixture,
      recurrence_series: 'series-1',
      recurrence_index: 1,
      recurrence_count: 3,
      recurrence_interval_weeks: 2,
      customer_package: null,
      customer_package_name: null,
    };
    server.use(
      ...baseHandlers,
      http.post('http://api.test/api/v1/bookings/recurring/', async ({ request }) => {
        requestBody = await request.json();
        return HttpResponse.json({
          id: 'series-1', status: 'active', interval_weeks: 2,
          occurrence_count: 3, bookings: [seriesBooking, { ...seriesBooking, id: 'booking-10' }, { ...seriesBooking, id: 'booking-11' }],
        }, { status: 201 });
      }),
    );
    const { onCreated } = renderDialog();

    await chooseServiceWorkerAndSlot();
    await screen.findByRole('option', { name: /Ana Díaz/ });
    await userEvent.selectOptions(screen.getByLabelText('Cliente'), 'customer-1');
    await userEvent.selectOptions(screen.getByLabelText('Repetición'), '2');
    await userEvent.selectOptions(screen.getByLabelText('Cantidad de citas'), '3');
    await userEvent.click(screen.getByRole('button', { name: 'Crear 3 citas' }));

    await waitFor(() => expect(requestBody).toMatchObject({
      customer: 'customer-1', interval_weeks: 2, occurrence_count: 3,
      start_at: '2026-11-12T13:00:00Z',
    }));
    expect(onCreated).toHaveBeenCalledWith(expect.objectContaining({ recurrence_series: 'series-1' }), 3);
  });

  describe('con planes de sesiones', () => {
    const withSales = { hasFeature: () => true };
    const option = {
      id: 'plan-a',
      name: 'Pack corte',
      session_count: 10,
      sessions_remaining: 2,
      expires_on: '2027-01-31',
    };

    async function openWithPlan(onCreate: (body: unknown) => void) {
      server.use(
        ...baseHandlers,
        http.get('http://api.test/api/v1/bookings/package-options/', () =>
          HttpResponse.json([option]),
        ),
        http.post('http://api.test/api/v1/bookings/', async ({ request }) => {
          onCreate(await request.json());
          return HttpResponse.json(bookingFixture, { status: 201 });
        }),
      );
      renderDialog(true, null, withSales);
      await chooseServiceWorkerAndSlot();
      await screen.findByRole('option', { name: /Ana Díaz/ });
      await userEvent.selectOptions(screen.getByLabelText('Cliente'), 'customer-1');
      return screen.findByLabelText('Plan de sesiones');
    }

    test('propone el plan del cliente y lo usa en la cita', async () => {
      let created: unknown;
      const select = await openWithPlan((body) => (created = body));

      expect(select).toHaveValue('plan-a');
      expect(select).toHaveTextContent('Pack corte · quedan 2 de 10 · vence 31-01-2027');
      await userEvent.click(screen.getByRole('button', { name: 'Crear reserva' }));

      await waitFor(() => expect(created).toMatchObject({ customer_package: 'plan-a' }));
    });

    test('permite no usar el plan', async () => {
      let created: unknown;
      const select = await openWithPlan((body) => (created = body));

      await userEvent.selectOptions(select, 'No usar plan');
      await userEvent.click(screen.getByRole('button', { name: 'Crear reserva' }));

      await waitFor(() => expect(created).toMatchObject({ customer: 'customer-1' }));
      expect(created).not.toHaveProperty('customer_package');
    });

    test('avisa si la serie necesita más sesiones de las que quedan', async () => {
      const create = vi.fn();
      await openWithPlan(create);

      await userEvent.selectOptions(screen.getByLabelText('Repetición'), '1');
      await userEvent.selectOptions(screen.getByLabelText('Cantidad de citas'), '3');
      await userEvent.click(screen.getByRole('button', { name: 'Crear 3 citas' }));

      expect(await screen.findByText(/Al plan le quedan 2 sesiones/)).toBeInTheDocument();
      expect(create).not.toHaveBeenCalled();
    });
  });

  test('un 409 conserva el diálogo y muestra el mensaje del servidor', async () => {
    server.use(
      ...baseHandlers,
      http.post('http://api.test/api/v1/bookings/', () =>
        HttpResponse.json(
          { detail: 'El horario seleccionado ya no está disponible.' },
          { status: 409 },
        ),
      ),
    );
    const { onCreated, onOpenChange } = renderDialog();

    await chooseServiceWorkerAndSlot();
    await screen.findByRole('option', { name: /Ana Díaz/ });
    await userEvent.selectOptions(screen.getByLabelText('Cliente'), 'customer-1');
    await userEvent.click(screen.getByRole('button', { name: 'Crear reserva' }));

    expect(
      await screen.findByText('El horario seleccionado ya no está disponible.'),
    ).toBeInTheDocument();
    expect(screen.getByRole('dialog')).toBeInTheDocument();
    expect(onCreated).not.toHaveBeenCalled();
    expect(onOpenChange).not.toHaveBeenCalledWith(false);
  });

  test('crea un cliente nuevo antes de la reserva', async () => {
    const calls: string[] = [];
    let bookingBody: unknown;
    server.use(
      ...baseHandlers,
      http.post('http://api.test/api/v1/customers/', async ({ request }) => {
        calls.push('customer');
        const body = await request.json();
        return HttpResponse.json({ id: 'customer-new', ...(body as object) }, { status: 201 });
      }),
      http.post('http://api.test/api/v1/bookings/', async ({ request }) => {
        calls.push('booking');
        bookingBody = await request.json();
        return HttpResponse.json({ ...bookingFixture, customer: 'customer-new' }, { status: 201 });
      }),
    );
    renderDialog();

    await chooseServiceWorkerAndSlot();
    await userEvent.click(screen.getByRole('button', { name: 'Nuevo cliente' }));
    await userEvent.type(screen.getByLabelText('Nombre'), 'Carla');
    await userEvent.type(screen.getByLabelText('Correo del cliente'), 'carla@example.com');
    await userEvent.click(screen.getByRole('button', { name: 'Crear reserva' }));

    await waitFor(() => expect(calls).toEqual(['customer', 'booking']));
    expect(bookingBody).toMatchObject({ customer: 'customer-new' });
  });

  test('preselecciona el horario y el trabajador solicitados', async () => {
    server.use(...baseHandlers);
    renderDialog(true, { date: '2026-11-12', time: '10:30', workerId: 'worker-1' });

    await screen.findByRole('option', { name: 'Paula Rojas' });
    expect(screen.getByLabelText('Trabajador')).toHaveValue('worker-1');
    await userEvent.selectOptions(screen.getByLabelText('Servicio'), 'service-1');

    const slot = await screen.findByRole('button', { name: '10:30' });
    await waitFor(() => expect(slot).toHaveAttribute('aria-pressed', 'true'));
  });
});
