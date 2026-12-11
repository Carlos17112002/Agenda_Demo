import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { describe, expect, test, vi } from 'vitest';

import { AuthContext } from '../auth/AuthProvider';
import { ConsentProvider } from '../consent/ConsentProvider';
import { writeConsent } from '../consent/consentStore';
import { server } from '../test/server';
import { ThemeProvider } from '../theme/ThemeProvider';
import { makeAuthValue, makeBootstrap, makeCompany } from '../test/factories';
import { AppLayout } from './AppLayout';

function renderLayout(auth = makeAuthValue()) {
  writeConsent(true);
  server.use(
    http.get('*/api/v1/services/', () =>
      HttpResponse.json({ count: 0, next: null, previous: null, results: [] }),
    ),
    http.get('*/api/v1/workers/', () =>
      HttpResponse.json({ count: 0, next: null, previous: null, results: [] }),
    ),
  );
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <AuthContext.Provider value={auth}>
      <QueryClientProvider client={queryClient}>
        <ConsentProvider>
          <ThemeProvider companyMode="light">
            <MemoryRouter initialEntries={['/agenda']}>
              <Routes>
                <Route element={<AppLayout />}>
                  <Route path="/agenda" element={<p>Contenido de agenda</p>} />
                </Route>
              </Routes>
            </MemoryRouter>
          </ThemeProvider>
        </ConsentProvider>
      </QueryClientProvider>
    </AuthContext.Provider>,
  );
  return { auth, queryClient };
}

describe('AppLayout', () => {
  test('muestra la guía de puesta en marcha al propietario en su inicio', async () => {
    renderLayout();

    expect(await screen.findByText('Completa la configuración inicial')).toBeInTheDocument();
    expect(await screen.findByText('Añade un servicio')).toBeInTheDocument();
  });

  test('muestra solo las secciones permitidas y el usuario', () => {
    renderLayout(makeAuthValue({ can: (permission) => permission !== 'reports.read' }));
    expect(screen.getByRole('link', { name: 'Agenda' })).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Resumen' })).not.toBeInTheDocument();
    expect(screen.getByText('owner@agenda.app')).toBeInTheDocument();
    expect(screen.getByText('Contenido de agenda')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Cambiar contraseña' })).toHaveAttribute(
      'href',
      '/cambiar-clave',
    );
    expect(screen.getByRole('button', { name: 'Descargar app' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Facturación' })).toHaveAttribute(
      'href',
      '/facturacion',
    );
  });

  test('muestra aviso de pago pendiente', () => {
    const bootstrap = makeBootstrap({
      billing: {
        ...makeBootstrap().billing,
        requires_payment_method: false,
        subscription_status: 'past_due',
        card_last4: '4242',
      },
    });
    renderLayout(makeAuthValue({ bootstrap }));
    expect(screen.getByText(/pago pendiente/i)).toBeInTheDocument();
  });

  test('abre el selector de plataforma con Android disponible e iOS próximo', async () => {
    renderLayout();

    await userEvent.click(screen.getByRole('button', { name: 'Descargar app' }));

    expect(screen.getByRole('dialog', { name: 'Descarga la app de AGENDA' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Android Descargar APK/ })).toHaveAttribute(
      'href',
      'https://github.com/Carlos17112002/Agenda_Demo/releases/latest/download/agenda-1.0.0.apk',
    );
    expect(screen.getByText('Próximamente en App Store')).toBeInTheDocument();
  });

  test('permite cambiar de empresa', async () => {
    const selectCompany = vi.fn().mockResolvedValue(undefined);
    const auth = makeAuthValue({
      companies: [
        makeCompany({ id: 'company-a', display_name: 'Estudio Aurora' }),
        makeCompany({ id: 'company-b', display_name: 'Marca Demo Visual' }),
      ],
      selectCompany,
    });
    renderLayout(auth);

    await userEvent.selectOptions(screen.getByLabelText('Empresa'), 'company-b');

    expect(selectCompany).toHaveBeenCalledWith(expect.objectContaining({ id: 'company-b' }));
  });

  test('alterna el tema y cierra la sesión', async () => {
    const logout = vi.fn().mockResolvedValue(undefined);
    renderLayout(makeAuthValue({ logout }));

    await userEvent.click(screen.getByRole('button', { name: 'Tema oscuro' }));
    expect(localStorage.getItem('agenda.web.theme')).toBe('dark');

    await userEvent.click(screen.getByRole('button', { name: 'Salir' }));
    expect(logout).toHaveBeenCalledTimes(1);
  });

  test('el botón actualizar recarga bootstrap e invalida consultas', async () => {
    const refreshBootstrap = vi.fn().mockResolvedValue(undefined);
    const { queryClient } = renderLayout(makeAuthValue({ refreshBootstrap }));
    const invalidate = vi.spyOn(queryClient, 'invalidateQueries');

    await userEvent.click(screen.getByRole('button', { name: 'Actualizar' }));

    expect(refreshBootstrap).toHaveBeenCalledTimes(1);
    expect(invalidate).toHaveBeenCalled();
  });
});
