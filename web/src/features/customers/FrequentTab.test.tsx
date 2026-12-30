import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { beforeEach, describe, expect, test } from 'vitest';

import { AuthContext } from '../../auth/AuthProvider';
import { makeAuthValue } from '../../test/factories';
import { server } from '../../test/server';
import { CustomersPage } from './CustomersPage';

let requestedDays: (string | null)[];

beforeEach(() => {
  requestedDays = [];
  server.use(
    http.get('http://api.test/api/v1/customers/', () =>
      HttpResponse.json({ count: 0, next: null, previous: null, results: [] }),
    ),
    http.get('http://api.test/api/v1/customers/birthdays/', () =>
      HttpResponse.json({ count: 0, next: null, previous: null, results: [] }),
    ),
    http.get('http://api.test/api/v1/customers/win-back/', () =>
      HttpResponse.json({ count: 0, next: null, previous: null, results: [] }),
    ),
    http.get('http://api.test/api/v1/customers/frequent/', ({ request }) => {
      const days = new URL(request.url).searchParams.get('days');
      requestedDays.push(days);
      const results = days === '30' ? [] : [{
        id: 'customer-1',
        display_name: 'Ana Díaz',
        phone: '+56 9 1111 1111',
        visits: 5,
        last_booking_at: '2026-12-10T15:00:00Z',
        last_service_name: 'Corte',
      }];
      return HttpResponse.json({ count: results.length, next: null, previous: null, results });
    }),
  );
});

function renderPage() {
  render(
    <AuthContext.Provider value={makeAuthValue()}>
      <QueryClientProvider
        client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
      >
        <CustomersPage />
      </QueryClientProvider>
    </AuthContext.Provider>,
  );
}

describe('FrequentTab', () => {
  test('muestra las visitas y permite cambiar el período', async () => {
    renderPage();
    await userEvent.click(screen.getByRole('tab', { name: 'Frecuentes' }));
    expect(await screen.findByText('5 visitas')).toBeInTheDocument();
    expect(screen.getByText(/Última cita: 10 dic/)).toBeInTheDocument();

    await userEvent.selectOptions(screen.getByLabelText('Período'), '30');
    expect(await screen.findByText('Sin clientes frecuentes')).toBeInTheDocument();
    expect(requestedDays).toEqual(['90', '30']);
  });

  test('las flechas recorren las pestañas en ambos sentidos', async () => {
    renderPage();
    screen.getByRole('tab', { name: 'Directorio' }).focus();
    await userEvent.keyboard('{ArrowRight}');
    expect(screen.getByRole('tab', { name: 'Cumpleaños' })).toHaveFocus();
    await userEvent.keyboard('{ArrowLeft}{ArrowLeft}');
    expect(screen.getByRole('tab', { name: 'Por recuperar' })).toHaveAttribute('aria-selected', 'true');
  });
});
