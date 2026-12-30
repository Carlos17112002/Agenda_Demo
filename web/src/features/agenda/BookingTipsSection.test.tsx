import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { describe, expect, test } from 'vitest';

import type { Booking } from '../../api/agenda';
import { AuthContext } from '../../auth/AuthProvider';
import { makeAuthValue } from '../../test/factories';
import { server } from '../../test/server';
import { BookingTipsSection } from './BookingTipsSection';

const URL = 'http://api.test/api/v1/bookings/booking-1/tips/';

const booking = { id: 'booking-1', status: 'completed', worker_name: 'Ana Paz' } as Booking;

const tip = {
  id: 'tip-1', worker: 'worker-1', worker_name: 'Ana Paz', method: 'card',
  method_display: 'Tarjeta', amount: '2000.00', received_at: '2026-12-29T15:00:00Z',
  delivered: false,
};

function renderSection(
  changes: Partial<Booking> = {},
  permissions: string[] = ['sales.read', 'sales.write'],
) {
  const auth = makeAuthValue({
    can: (required) => permissions.includes(String(required)),
    hasFeature: () => true,
  });
  render(
    <AuthContext.Provider value={auth}>
      <QueryClientProvider
        client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
      >
        <BookingTipsSection booking={{ ...booking, ...changes }} />
      </QueryClientProvider>
    </AuthContext.Provider>,
  );
}

function respond(data: object[]) {
  let requests = 0;
  server.use(http.get(URL, () => {
    requests += 1;
    return HttpResponse.json(data);
  }));
  return () => requests;
}

describe('BookingTipsSection', () => {
  test('anota una propina para quien atiende', async () => {
    respond([]);
    let sent: unknown = null;
    server.use(http.post(URL, async ({ request }) => {
      sent = await request.json();
      return HttpResponse.json([tip], { status: 201 });
    }));
    renderSection();

    await userEvent.click(await screen.findByRole('button', { name: 'Agregar propina' }));
    expect(screen.getByText(/por entregar a Ana Paz/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Guardar propina' }));
    expect(screen.getByRole('alert')).toHaveTextContent('mayor que 0');
    expect(sent).toBeNull();

    await userEvent.type(screen.getByLabelText('Monto de la propina'), '2000');
    await userEvent.click(screen.getByRole('button', { name: 'Guardar propina' }));
    expect(await screen.findByText(/\$\s?2\.000 · Tarjeta · para Ana Paz/)).toBeInTheDocument();
    expect(sent).toEqual({ method: 'card', amount: '2000' });
    expect(screen.queryByLabelText('Monto de la propina')).not.toBeInTheDocument();
  });

  test('avisa que el efectivo no entra en la caja', async () => {
    respond([]);
    renderSection();
    await userEvent.click(await screen.findByRole('button', { name: 'Agregar propina' }));
    await userEvent.selectOptions(screen.getByLabelText('Cómo la dejó'), 'cash');
    expect(screen.getByText(/no se suma a la caja/)).toBeInTheDocument();
  });

  test('quita una propina', async () => {
    respond([tip]);
    server.use(http.post(`${URL}tip-1/undo/`, () => HttpResponse.json([])));
    renderSection();
    await userEvent.click(await screen.findByRole('button', { name: /Quitar propina de/ }));
    expect(await screen.findByText('Sin propina.')).toBeInTheDocument();
  });

  test('una propina entregada no se puede quitar', async () => {
    respond([{ ...tip, delivered: true }]);
    renderSection();
    expect(await screen.findByText(/para Ana Paz · entregada/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Quitar/ })).not.toBeInTheDocument();
  });

  test('explica por qué no se guardó', async () => {
    respond([]);
    server.use(http.post(URL, () => HttpResponse.json(
      { detail: 'Una reserva cancelada no admite propinas.' }, { status: 409 },
    )));
    renderSection();
    await userEvent.click(await screen.findByRole('button', { name: 'Agregar propina' }));
    await userEvent.type(screen.getByLabelText('Monto de la propina'), '2000');
    await userEvent.click(screen.getByRole('button', { name: 'Guardar propina' }));
    expect(await screen.findByText(/no admite propinas/)).toBeInTheDocument();
    expect(screen.getByLabelText('Monto de la propina')).toHaveValue('2000');
  });

  test('solo con lectura muestra las propinas sin poder cambiarlas', async () => {
    respond([tip]);
    renderSection({}, ['sales.read']);
    expect(await screen.findByText(/para Ana Paz/)).toBeInTheDocument();
    expect(screen.queryByRole('button')).not.toBeInTheDocument();
  });

  test('una reserva cancelada sin propinas no muestra la sección', async () => {
    const requests = respond([]);
    renderSection({ status: 'canceled' });
    await waitFor(() => expect(requests()).toBe(1));
    expect(screen.queryByText('Propina')).not.toBeInTheDocument();
  });

  test('sin permiso para ver ventas no consulta las propinas', () => {
    const requests = respond([tip]);
    renderSection({}, []);
    expect(screen.queryByText('Propina')).not.toBeInTheDocument();
    expect(requests()).toBe(0);
  });
});
