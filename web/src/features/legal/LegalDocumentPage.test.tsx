import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import { http, HttpResponse } from 'msw';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { describe, expect, it } from 'vitest';

import { ConsentProvider } from '../../consent/ConsentProvider';
import { writeConsent } from '../../consent/consentStore';
import { server } from '../../test/server';
import { LegalDocumentPage } from './LegalDocumentPage';

const payload = {
  legal_name: 'AGENDA SpA',
  tax_id: '76.123.456-7',
  address: 'Av. Siempre Viva 742',
  contact_email: 'legal@agenda.cl',
  phone: '+56 9 1111 2222',
  terms_version: '1.0',
  privacy_version: '1.0',
  cookie_version: '1.0',
  effective_date: '2026-11-27',
  updated_at: null,
  complete: true,
};

function renderPage(kind: 'terminos' | 'privacidad' = 'terminos') {
  writeConsent(true);
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <ConsentProvider>
        <MemoryRouter initialEntries={[`/legal/${kind}`]}>
          <Routes>
            <Route path="/legal/:kind" element={<LegalDocumentPage kind={kind} />} />
          </Routes>
        </MemoryRouter>
      </ConsentProvider>
    </QueryClientProvider>,
  );
}

describe('LegalDocumentPage', () => {
  it('renders identity, version and terms sections', async () => {
    server.use(http.get('*/api/v1/public/legal/', () => HttpResponse.json(payload)));
    renderPage('terminos');
    expect(await screen.findByText('AGENDA SpA')).toBeInTheDocument();
    expect(screen.getByText(/Versión 1\.0/)).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Uso aceptable' })).toBeInTheDocument();
  });

  it('keeps the document readable if identity fails', async () => {
    server.use(
      http.get('*/api/v1/public/legal/', () => HttpResponse.json({}, { status: 500 })),
    );
    renderPage('privacidad');
    expect(
      await screen.findByText('No pudimos cargar los datos del responsable.'),
    ).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Datos que tratamos' })).toBeInTheDocument();
  });
});
