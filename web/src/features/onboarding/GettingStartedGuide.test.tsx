import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import { http, HttpResponse } from 'msw';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, test } from 'vitest';

import type { Branch, CompanySummary } from '../../api/types';
import { makeCompany } from '../../test/factories';
import { server } from '../../test/server';
import { GettingStartedGuide } from './GettingStartedGuide';

const access = { branches: true, services: true, workforce: true, bookings: true };

function renderGuide({
  branches = [],
  company = makeCompany(),
}: {
  branches?: Branch[];
  company?: CompanySummary;
} = {}) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <GettingStartedGuide
          companyId={company.id}
          company={company}
          branches={branches}
          access={access}
        />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

function emptyList() {
  return HttpResponse.json({ count: 0, next: null, previous: null, results: [] });
}

describe('GettingStartedGuide', () => {
  test('shows ordered setup actions for a new service business', async () => {
    server.use(
      http.get('*/api/v1/services/', emptyList),
      http.get('*/api/v1/workers/', emptyList),
    );
    renderGuide();

    expect(await screen.findByText('Completa la configuración inicial')).toBeInTheDocument();
    expect(await screen.findByRole('progressbar')).toHaveAttribute('aria-valuenow', '0');
    expect(screen.getAllByRole('link', { name: 'Configurar →' })[0]).toHaveAttribute(
      'href',
      '/sucursales',
    );
    expect(screen.getByText('Añade un servicio')).toBeInTheDocument();
    expect(screen.getByText('Configura equipo y horarios')).toBeInTheDocument();
  });

  test('offers the public booking link once the branch, service and schedule are ready', async () => {
    server.use(
      http.get('*/api/v1/services/', () =>
        HttpResponse.json({ count: 1, next: null, previous: null, results: [{ id: 'service-1' }] }),
      ),
      http.get('*/api/v1/workers/', () =>
        HttpResponse.json({
          count: 1,
          next: null,
          previous: null,
          results: [{ id: 'worker-1' }],
        }),
      ),
      http.get('*/api/v1/working-hours/', () =>
        HttpResponse.json({ count: 1, next: null, previous: null, results: [{ id: 'hours-1' }] }),
      ),
    );
    renderGuide({
      branches: [{
        id: 'branch-1',
        company: 'company-a',
        name: 'Centro',
        code: 'CENTRO',
        address: '',
        timezone: 'America/Santiago',
        active: true,
      }],
    });

    expect(
      await screen.findByText('Tu empresa está lista para recibir reservas'),
    ).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Probar enlace de reservas' })).toHaveAttribute(
      'href',
      '/b/estudio-aurora/',
    );
    expect(screen.getByRole('link', { name: 'Abrir agenda' })).toHaveAttribute('href', '/agenda');
  });
});
