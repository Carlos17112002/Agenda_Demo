import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { beforeEach, describe, expect, test } from 'vitest';

import { AuthContext } from '../../auth/AuthProvider';
import { makeAuthValue } from '../../test/factories';
import { server } from '../../test/server';
import { CustomerNotes } from './CustomerNotes';

const URL = 'http://api.test/api/v1/customers/customer-1/';

let customer: { id: string; notes: string; tags: string[] };
let requests: number;

beforeEach(() => {
  customer = { id: 'customer-1', notes: 'Prefiere la mañana', tags: ['Frecuente'] };
  requests = 0;
  server.use(
    http.get(URL, () => {
      requests += 1;
      return HttpResponse.json(customer);
    }),
    http.get(`${URL}history/`, () => {
      requests += 1;
      return HttpResponse.json({
        events: [],
        count: 0,
        booking_summary: { visits: 5, no_shows: 1, canceled: 2, last_visit_at: '2026-12-01T15:00:00Z' },
      });
    }),
  );
});

function renderNotes(permissions = ['customers.read', 'customers.write']) {
  return render(
    <AuthContext.Provider
      value={makeAuthValue({ can: (required) => permissions.includes(String(required)) })}
    >
      <QueryClientProvider
        client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
      >
        <CustomerNotes customerId="customer-1" />
      </QueryClientProvider>
    </AuthContext.Provider>,
  );
}

describe('CustomerNotes', () => {
  test('muestra la nota y las etiquetas, y guarda solo la nota', async () => {
    const user = userEvent.setup();
    let body: unknown;
    server.use(
      http.patch(URL, async ({ request }) => {
        body = await request.json();
        customer = { ...customer, ...(body as { notes: string }) };
        return HttpResponse.json(customer);
      }),
    );
    renderNotes();
    expect(await screen.findByText('Prefiere la mañana')).toBeInTheDocument();
    expect(screen.getByText('Frecuente')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Editar nota' }));
    const field = screen.getByLabelText('Nota interna del cliente');
    await user.clear(field);
    await user.type(field, ' Toma té ');
    await user.click(screen.getByRole('button', { name: 'Guardar nota' }));

    expect(await screen.findByText('Toma té')).toBeInTheDocument();
    expect(body).toEqual({ notes: 'Toma té' });
    expect(screen.queryByLabelText('Nota interna del cliente')).not.toBeInTheDocument();
  });

  test('resume visitas, ausencias y cancelaciones', async () => {
    renderNotes();
    expect(await screen.findByText('5 visitas')).toBeInTheDocument();
    expect(screen.getByText('1 ausencia')).toBeInTheDocument();
    expect(screen.getByText('2 cancelaciones')).toBeInTheDocument();
  });

  test('si el resumen falla, la nota se ve igual', async () => {
    server.use(http.get(`${URL}history/`, () => HttpResponse.json({}, { status: 500 })));
    renderNotes();
    expect(await screen.findByText('Prefiere la mañana')).toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  test('si falla al guardar conserva lo escrito', async () => {
    const user = userEvent.setup();
    customer.notes = '';
    server.use(http.patch(URL, () => HttpResponse.json({ detail: 'Sin conexión' }, { status: 500 })));
    renderNotes();
    await user.click(await screen.findByRole('button', { name: 'Agregar nota' }));
    await user.type(screen.getByLabelText('Nota interna del cliente'), 'Llega tarde');
    await user.click(screen.getByRole('button', { name: 'Guardar nota' }));
    expect(await screen.findByRole('alert')).toBeInTheDocument();
    expect(screen.getByLabelText('Nota interna del cliente')).toHaveValue('Llega tarde');
  });

  test('quien solo consulta no puede editarla', async () => {
    renderNotes(['customers.read']);
    expect(await screen.findByText('Prefiere la mañana')).toBeInTheDocument();
    expect(screen.queryByRole('button')).not.toBeInTheDocument();
  });

  test('sin permiso de clientes no aparece ni consulta', () => {
    const { container } = renderNotes(['bookings.own.read']);
    expect(container).toBeEmptyDOMElement();
    expect(requests).toBe(0);
  });
});
