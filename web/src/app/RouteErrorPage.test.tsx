import { render, screen } from '@testing-library/react';
import { createMemoryRouter, RouterProvider } from 'react-router-dom';
import { describe, expect, test } from 'vitest';

import { AuthContext } from '../auth/AuthProvider';
import { makeAuthValue } from '../test/factories';
import { routeObjects } from './router';
import { RouteErrorPage } from './RouteErrorPage';

function renderFailure(status: number, detail?: string) {
  const router = createMemoryRouter(
    [
      {
        path: '/',
        element: <p>Contenido normal</p>,
        errorElement: <RouteErrorPage />,
        children: [
          {
            path: 'fallo',
            loader: () => {
              throw new Response(
                detail ? JSON.stringify({ detail }) : null,
                { status, headers: detail ? { 'Content-Type': 'application/json' } : undefined },
              );
            },
            element: <p>Contenido cargado</p>,
          },
        ],
      },
    ],
    { initialEntries: ['/fallo'] },
  );
  return render(
    <AuthContext.Provider value={makeAuthValue()}>
      <RouterProvider router={router} />
    </AuthContext.Provider>,
  );
}

describe('RouteErrorPage', () => {
  test('muestra una página de error 404 con marca y salida al panel', async () => {
    const router = createMemoryRouter(routeObjects, { initialEntries: ['/ruta-inexistente'] });
    render(
      <AuthContext.Provider value={makeAuthValue()}>
        <RouterProvider router={router} />
      </AuthContext.Provider>,
    );

    expect(await screen.findByText('404 · Página no encontrada')).toBeInTheDocument();
    expect(screen.getByText('Estudio Aurora')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Volver al panel' })).toHaveAttribute('href', '/');
  });

  test('muestra el detalle de pago en el diseño de error 402', async () => {
    renderFailure(402, 'Registra una tarjeta para seguir usando la agenda.');

    expect(await screen.findByText('402 · Pago requerido')).toBeInTheDocument();
    expect(screen.getByText('Registra una tarjeta para seguir usando la agenda.'))
      .toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Revisar facturación' }))
      .toHaveAttribute('href', '/facturacion');
  });

  test('ofrece reintentar ante un error 500 sin exponer detalles del servidor', async () => {
    renderFailure(500, 'traceback interno');

    expect(await screen.findByText('500 · Error inesperado')).toBeInTheDocument();
    expect(screen.queryByText('traceback interno')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Intentar de nuevo' })).toBeInTheDocument();
  });
});
