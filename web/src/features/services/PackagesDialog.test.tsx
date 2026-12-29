import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { describe, expect, test } from 'vitest';

import { AuthContext } from '../../auth/AuthProvider';
import { makeAuthValue } from '../../test/factories';
import { server } from '../../test/server';
import { PackagesDialog } from './PackagesDialog';

const laser = {
  id: 'plan-1',
  company: 'company-a',
  name: 'Pack láser',
  description: '',
  session_count: 10,
  price: '150000.00',
  validity_days: null,
  services: ['service-1', 'service-old'],
  service_names: ['Láser', 'Depilación antigua'],
  active: true,
  created_at: '2026-11-01T12:00:00Z',
  updated_at: '2026-11-01T12:00:00Z',
};

const page = (results: unknown[]) =>
  HttpResponse.json({ count: results.length, next: null, previous: null, results });

function renderDialog(plans: () => unknown[], canWrite = true) {
  server.use(
    http.get('http://api.test/api/v1/session-packages/', () => page(plans())),
    http.get('http://api.test/api/v1/services/', () => page([{ id: 'service-1', name: 'Láser' }])),
  );
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <AuthContext.Provider value={makeAuthValue()}>
      <QueryClientProvider client={queryClient}>
        <PackagesDialog open canWrite={canWrite} onOpenChange={() => {}} />
      </QueryClientProvider>
    </AuthContext.Provider>,
  );
}

describe('PackagesDialog', () => {
  test('valida y crea un plan', async () => {
    let plans: unknown[] = [];
    let body: unknown;
    server.use(
      http.post('http://api.test/api/v1/session-packages/', async ({ request }) => {
        body = await request.json();
        plans = [laser];
        return HttpResponse.json(laser, { status: 201 });
      }),
    );
    renderDialog(() => plans);

    expect(await screen.findByText('Todavía no hay planes.')).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText('Nombre del plan'), 'Pack láser');
    await userEvent.type(screen.getByLabelText('Precio total'), '150.000');
    await userEvent.click(screen.getByRole('button', { name: 'Agregar plan' }));
    expect(screen.getByText(/sin puntos de miles/)).toBeInTheDocument();

    await userEvent.clear(screen.getByLabelText('Precio total'));
    await userEvent.type(screen.getByLabelText('Precio total'), '150000');
    await userEvent.click(screen.getByRole('button', { name: 'Agregar plan' }));
    expect(screen.getByText('Marca al menos un servicio.')).toBeInTheDocument();

    await userEvent.click(await screen.findByLabelText('Láser'));
    await userEvent.click(screen.getByRole('button', { name: 'Agregar plan' }));

    expect(await screen.findByRole('row', { name: /Pack láser/ })).toBeInTheDocument();
    expect(body).toEqual({
      name: 'Pack láser',
      session_count: 10,
      price: '150000',
      validity_days: null,
      services: ['service-1'],
      active: true,
    });
  });

  test('al editar conserva los servicios que ya no están activos', async () => {
    let body: unknown;
    server.use(
      http.patch('http://api.test/api/v1/session-packages/plan-1/', async ({ request }) => {
        body = await request.json();
        return HttpResponse.json(laser);
      }),
    );
    renderDialog(() => [laser]);

    await userEvent.click(await screen.findByRole('button', { name: 'Editar' }));
    expect(await screen.findByLabelText('Depilación antigua (inactivo)')).toBeChecked();
    await userEvent.type(screen.getByLabelText('Vigencia en días'), '90');
    await userEvent.click(screen.getByRole('button', { name: 'Guardar cambios' }));

    await screen.findByRole('button', { name: 'Agregar plan' });
    expect(body).toMatchObject({
      validity_days: 90,
      price: '150000',
      services: ['service-1', 'service-old'],
    });
  });

  test('sin permiso de edición solo muestra la lista', async () => {
    renderDialog(() => [laser], false);
    expect(await screen.findByText('No vence')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Editar' })).not.toBeInTheDocument();
    expect(screen.queryByLabelText('Nombre del plan')).not.toBeInTheDocument();
  });
});
