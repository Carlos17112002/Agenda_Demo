import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { beforeEach, describe, expect, test } from 'vitest';

import type { WinBackCustomer } from '../../api/customers';
import { AuthContext } from '../../auth/AuthProvider';
import { makeAuthValue } from '../../test/factories';
import { server } from '../../test/server';
import { CustomersPage } from './CustomersPage';

const ana: WinBackCustomer = {
  id: 'customer-1',
  first_name: 'Ana',
  display_name: 'Ana Díaz',
  phone: '+56 9 1111 1111',
  last_booking_at: '2026-09-10T15:00:00Z',
  last_service_name: 'Corte',
  win_back_contacted_at: null,
};

let requestedDays: (string | null)[] = [];
let contacted: string | null = null;

beforeEach(() => {
  requestedDays = [];
  contacted = null;
  server.use(
    http.get('http://api.test/api/v1/customers/', () =>
      HttpResponse.json({ count: 0, next: null, previous: null, results: [] }),
    ),
    http.get('http://api.test/api/v1/customers/win-back/', ({ request }) => {
      requestedDays.push(new URL(request.url).searchParams.get('days'));
      const results = [
        { ...ana, win_back_contacted_at: contacted },
        { ...ana, id: 'customer-2', display_name: 'Beto Soto', phone: '' },
      ];
      return HttpResponse.json({ count: 2, next: null, previous: null, results });
    }),
    http.post('http://api.test/api/v1/customers/customer-1/win-back-contact/', () => {
      contacted = '2026-12-05T15:00:00Z';
      return HttpResponse.json({ win_back_contacted_at: contacted });
    }),
  );
});

function renderPage(auth: Parameters<typeof makeAuthValue>[0] = {}) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <AuthContext.Provider value={makeAuthValue(auth)}>
      <QueryClientProvider client={queryClient}>
        <CustomersPage />
      </QueryClientProvider>
    </AuthContext.Provider>,
  );
}

const linkName = 'Escribir a Ana Díaz por WhatsApp';

describe('WinBackTab', () => {
  test('prepara el mensaje y anota que se abrió WhatsApp', async () => {
    renderPage();
    await userEvent.click(screen.getByRole('tab', { name: 'Por recuperar' }));

    const link = await screen.findByRole('link', { name: linkName });
    const url = new URL(link.getAttribute('href')!);
    expect(url.pathname).toBe('/56911111111');
    expect(url.searchParams.get('text')).toMatch(
      /^Hola Ana, te extrañamos en Estudio Aurora\..*\/b\/estudio-aurora\/$/,
    );
    expect(screen.getByText('Sin teléfono válido')).toBeInTheDocument();
    expect(contacted).toBeNull();

    link.addEventListener('click', (event) => event.preventDefault());
    await userEvent.click(link);
    expect(await screen.findByText(/WhatsApp abierto el/)).toBeInTheDocument();
  });

  test('permite cambiar el período y el mensaje', async () => {
    renderPage();
    await userEvent.click(screen.getByRole('tab', { name: 'Por recuperar' }));
    await screen.findByRole('link', { name: linkName });

    fireEvent.change(screen.getByLabelText(/Mensaje/), { target: { value: '¿Vuelves, {nombre}?' } });
    const link = screen.getByRole('link', { name: linkName });
    expect(new URL(link.getAttribute('href')!).searchParams.get('text')).toBe('¿Vuelves, Ana?');

    await userEvent.selectOptions(screen.getByLabelText('Sin venir hace más de'), '90');
    await waitFor(() => expect(requestedDays).toEqual(['60', '90']));
  });

  test('sin permiso para escribir clientes no intenta anotarlo', async () => {
    renderPage({ can: (permission) => permission !== 'customers.write' });
    await userEvent.click(screen.getByRole('tab', { name: 'Por recuperar' }));
    const link = await screen.findByRole('link', { name: linkName });
    link.addEventListener('click', (event) => event.preventDefault());
    await userEvent.click(link);
    expect(contacted).toBeNull();
  });

  test('sin acceso a reservas no muestra la pestaña', async () => {
    renderPage({ can: (permission) => permission !== 'bookings.read' });
    expect(await screen.findByLabelText('Buscar')).toBeInTheDocument();
    expect(screen.getAllByRole('tab').map((tab) => tab.textContent)).toEqual([
      'Directorio', 'Cumpleaños',
    ]);
  });
});
