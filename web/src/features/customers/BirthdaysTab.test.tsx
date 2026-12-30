import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { beforeEach, describe, expect, test } from 'vitest';

import { AuthContext } from '../../auth/AuthProvider';
import { todayInZone } from '../../lib/dates';
import { makeAuthValue } from '../../test/factories';
import { server } from '../../test/server';
import { BirthdaysTab } from './BirthdaysTab';

const linkName = 'Saludar a Ana Díaz por WhatsApp';
let requestedDays: (string | null)[];
let greeted: string | null;

beforeEach(() => {
  requestedDays = [];
  greeted = null;
  server.use(
    http.get('http://api.test/api/v1/customers/birthdays/', ({ request }) => {
      const days = new URL(request.url).searchParams.get('days');
      requestedDays.push(days);
      const results = days === '0' ? [] : [
        {
          id: 'customer-1', first_name: 'Ana', display_name: 'Ana Díaz', phone: '+56 9 1111 1111',
          birthday: todayInZone('America/Santiago'), greeted_at: greeted,
        },
        {
          id: 'customer-2', first_name: 'Luis', display_name: 'Luis Soto', phone: '',
          birthday: '2030-01-02', greeted_at: null,
        },
      ];
      return HttpResponse.json({ count: results.length, next: null, previous: null, results });
    }),
    http.post('http://api.test/api/v1/customers/customer-1/birthday-greeting/', () => {
      greeted = '2026-12-29T15:00:00Z';
      return HttpResponse.json({ greeted_at: greeted });
    }),
  );
});

function renderTab(auth: Parameters<typeof makeAuthValue>[0] = {}) {
  render(
    <AuthContext.Provider value={makeAuthValue(auth)}>
      <QueryClientProvider
        client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
      >
        <BirthdaysTab />
      </QueryClientProvider>
    </AuthContext.Provider>,
  );
}

async function openGreeting() {
  const link = await screen.findByRole('link', { name: linkName });
  link.addEventListener('click', (event) => event.preventDefault());
  await userEvent.click(link);
}

describe('BirthdaysTab', () => {
  test('muestra el día y prepara el saludo', async () => {
    renderTab();
    const link = await screen.findByRole('link', { name: linkName });
    const url = new URL(link.getAttribute('href')!);
    expect(url.pathname).toBe('/56911111111');
    expect(url.searchParams.get('text')).toMatch(/^¡Feliz cumpleaños, Ana!.*Estudio Aurora\.$/);
    expect(screen.getAllByText('Hoy').length).toBe(2);
    expect(screen.getByText('miércoles, 2 de enero')).toBeInTheDocument();
    expect(screen.getByText('Sin teléfono válido')).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText('Saludo'), { target: { value: 'Hola {nombre}' } });
    expect(new URL(screen.getByRole('link', { name: linkName }).getAttribute('href')!)
      .searchParams.get('text')).toBe('Hola Ana');
  });

  test('anota que se abrió el saludo', async () => {
    renderTab();
    await openGreeting();
    expect(await screen.findByText('Ya se abrió el saludo por WhatsApp')).toBeInTheDocument();
  });

  test('sin permiso para escribir clientes no intenta anotarlo', async () => {
    renderTab({ can: (permission) => permission !== 'customers.write' });
    await openGreeting();
    expect(greeted).toBeNull();
  });

  test('permite cambiar el período', async () => {
    renderTab();
    await screen.findByRole('link', { name: linkName });
    await userEvent.selectOptions(screen.getByLabelText('Cumpleaños'), '0');
    expect(await screen.findByText('Sin cumpleaños')).toBeInTheDocument();
    await waitFor(() => expect(requestedDays).toEqual(['7', '0']));
  });
});
