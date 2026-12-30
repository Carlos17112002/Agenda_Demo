import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { describe, expect, test } from 'vitest';

import type { Booking } from '../../api/agenda';
import { AuthContext } from '../../auth/AuthProvider';
import { makeAuthValue } from '../../test/factories';
import { server } from '../../test/server';
import { BookingPaymentsSection } from './BookingPaymentsSection';

const URL = 'http://api.test/api/v1/bookings/booking-1/payments/';

const booking = {
  id: 'booking-1', price: '15000.00', status: 'scheduled', customer_package: null,
} as Booking;

const deposit = {
  id: 'payment-1', method: 'transfer', method_display: 'Transferencia', amount: '5000.00',
  reference: 'Banco 123', created_at: '2026-11-11T12:00:00Z',
};

const unpaid = {
  sale_number: null, kept: false, total: '15000.00', paid: '0.00', balance: '15000.00', payments: [],
};
const withDeposit = {
  sale_number: 'VTA-1', kept: false, total: '15000.00', paid: '5000.00', balance: '10000.00',
  payments: [deposit],
};

function allowAll(permissions: string[] = ['sales.read', 'sales.write'], sales = true) {
  return makeAuthValue({
    can: (required) => permissions.includes(String(required)),
    hasFeature: () => sales,
  });
}

function renderSection(changes: Partial<Booking> = {}, auth = allowAll()) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <AuthContext.Provider value={auth}>
      <QueryClientProvider client={queryClient}>
        <BookingPaymentsSection booking={{ ...booking, ...changes }} timezone="America/Santiago" />
      </QueryClientProvider>
    </AuthContext.Provider>,
  );
}

function respond(data: object) {
  server.use(http.get(URL, () => HttpResponse.json(data)));
}

describe('BookingPaymentsSection', () => {
  test('registra un abono y muestra lo que falta', async () => {
    respond(unpaid);
    let sent: unknown = null;
    server.use(http.post(URL, async ({ request }) => {
      sent = await request.json();
      return HttpResponse.json(withDeposit, { status: 201 });
    }));
    renderSection();

    expect(await screen.findByText(/Sin pagos · Falta \$\s?15\.000/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Registrar abono' }));
    await userEvent.type(screen.getByLabelText('Monto recibido'), '5000');
    await userEvent.type(screen.getByLabelText('Referencia (opcional)'), 'Banco 123');
    await userEvent.click(screen.getByRole('button', { name: 'Guardar pago' }));

    expect(await screen.findByText(/Abonado \$\s?5\.000 · Falta \$\s?10\.000/)).toBeInTheDocument();
    expect(sent).toEqual({ method: 'transfer', amount: '5000', reference: 'Banco 123' });
    expect(screen.queryByLabelText('Monto recibido')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Registrar pago' })).toBeInTheDocument();
  });

  test('completa el monto que falta sin guardar y no deja pasarse', async () => {
    respond(withDeposit);
    let posts = 0;
    server.use(http.post(URL, () => {
      posts += 1;
      return HttpResponse.json(withDeposit);
    }));
    renderSection();

    await userEvent.click(await screen.findByRole('button', { name: 'Registrar pago' }));
    await userEvent.click(screen.getByRole('button', { name: /Usar lo que falta/ }));
    expect(screen.getByLabelText('Monto recibido')).toHaveValue('10000');

    await userEvent.clear(screen.getByLabelText('Monto recibido'));
    await userEvent.click(screen.getByRole('button', { name: 'Guardar pago' }));
    expect(screen.getByRole('alert')).toHaveTextContent('mayor que 0');
    await userEvent.type(screen.getByLabelText('Monto recibido'), '10001');
    await userEvent.click(screen.getByRole('button', { name: 'Guardar pago' }));
    expect(screen.getByRole('alert')).toHaveTextContent('Falta por pagar');

    await userEvent.click(screen.getByRole('button', { name: 'Cancelar' }));
    expect(screen.queryByLabelText('Monto recibido')).not.toBeInTheDocument();
    expect(posts).toBe(0);
  });

  test('explica por qué no se guardó', async () => {
    respond(unpaid);
    server.use(http.post(URL, () => HttpResponse.json(
      { detail: 'No hay una caja abierta en la sucursal.' }, { status: 409 },
    )));
    renderSection();

    await userEvent.click(await screen.findByRole('button', { name: 'Registrar abono' }));
    await userEvent.type(screen.getByLabelText('Monto recibido'), '5000');
    await userEvent.selectOptions(screen.getByLabelText('Medio de pago'), 'cash');
    await userEvent.click(screen.getByRole('button', { name: 'Guardar pago' }));

    expect(await screen.findByText(/No hay una caja abierta/)).toBeInTheDocument();
    expect(screen.getByLabelText('Monto recibido')).toHaveValue('5000');
  });

  test('quita un pago solo después de confirmar', async () => {
    respond(withDeposit);
    let undone = 0;
    server.use(http.post(`${URL}payment-1/undo/`, () => {
      undone += 1;
      return HttpResponse.json(unpaid);
    }));
    renderSection();

    await userEvent.click(await screen.findByRole('button', { name: /Quitar pago de/ }));
    expect(undone).toBe(0);
    await userEvent.click(screen.getByRole('button', { name: 'Sí, quitar' }));
    expect(await screen.findByText(/Sin pagos/)).toBeInTheDocument();
    expect(undone).toBe(1);
  });

  test('una reserva pagada no pide más dinero', async () => {
    respond({ ...withDeposit, paid: '15000.00', balance: '0.00' });
    renderSection();
    expect(await screen.findByText(/Pagada: \$\s?15\.000/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Registrar/ })).not.toBeInTheDocument();
  });

  test('una reserva cancelada con abono avisa y solo permite quitarlo', async () => {
    respond(withDeposit);
    renderSection({ status: 'canceled' });
    expect(await screen.findByText(/se canceló con dinero recibido/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Registrar/ })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Quitar pago de/ })).toBeInTheDocument();
  });

  test('conserva el abono de quien no asistió, solo después de confirmar', async () => {
    respond(withDeposit);
    let kept = 0;
    server.use(http.post(`${URL}keep/`, () => {
      kept += 1;
      return HttpResponse.json({ ...withDeposit, kept: true, total: '5000.00', balance: '0.00' });
    }));
    renderSection({ status: 'no_show' });

    await userEvent.click(await screen.findByRole('button', { name: 'Conservar abono' }));
    expect(kept).toBe(0);
    await userEvent.click(screen.getByRole('button', { name: 'Sí, conservar' }));
    expect(await screen.findByText(/Abono conservado: \$\s?5\.000/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Conservar|Registrar/ })).not.toBeInTheDocument();
    expect(kept).toBe(1);
  });

  test('no ofrece conservar el abono de una reserva vigente', async () => {
    respond(withDeposit);
    renderSection();
    expect(await screen.findByText(/Falta/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Conservar abono' })).not.toBeInTheDocument();
  });

  test('sin permiso para vender solo se consulta', async () => {
    respond(withDeposit);
    renderSection({}, allowAll(['sales.read']));
    expect(await screen.findByText(/Falta \$\s?10\.000/)).toBeInTheDocument();
    expect(screen.queryByRole('button')).not.toBeInTheDocument();
  });

  test.each([
    ['sin permiso para ver ventas', {}, allowAll([])],
    ['si el plan no incluye ventas', {}, allowAll(undefined, false)],
    ['si la reserva no tiene precio', { price: '0.00' }, allowAll()],
  ])('no aparece ni consulta %s', async (_name, changes, auth) => {
    let calls = 0;
    server.use(http.get(URL, () => {
      calls += 1;
      return HttpResponse.json(unpaid);
    }));
    renderSection(changes, auth);
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(calls).toBe(0);
    expect(screen.queryByLabelText('Pagos')).not.toBeInTheDocument();
  });

  test('no aparece si un plan cubre la reserva', async () => {
    let calls = 0;
    server.use(http.get(URL, () => {
      calls += 1;
      return HttpResponse.json(unpaid);
    }));
    renderSection({ customer_package: 'package-1' });
    await waitFor(() => expect(calls).toBe(1));
    expect(screen.queryByLabelText('Pagos')).not.toBeInTheDocument();
  });
});
