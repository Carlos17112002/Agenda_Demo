import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { describe, expect, test } from 'vitest';

import type { CashSession } from '../../api/cash';
import { AuthContext } from '../../auth/AuthProvider';
import { makeAuthValue } from '../../test/factories';
import { server } from '../../test/server';
import { CashPage } from './CashPage';

const URL = 'http://api.test/api/v1/cash-sessions/';
const MANAGER = ['cash.read', 'cash.manage'];

const open: CashSession = {
  id: 'cash-1',
  number: 'CAJA-1',
  branch: 'branch-1',
  branch_name: 'Providencia',
  status: 'open',
  status_display: 'Abierta',
  opening_amount: '20000.00',
  cash_sales_total: '15000.00',
  cash_expenses_total: '5000.00',
  expected_cash: '30000.00',
  closing_amount: null,
  expected_amount: null,
  difference: null,
  opened_at: '2026-12-29T12:00:00Z',
  closed_at: null,
  notes: '',
  closing_notes: '',
  opened_by_email: 'ana@example.com',
  closed_by_email: null,
};

const closed: CashSession = {
  ...open,
  status: 'closed',
  status_display: 'Cerrada',
  closing_amount: '29000.00',
  expected_amount: '30000.00',
  difference: '-1000.00',
  closed_at: '2026-12-29T22:00:00Z',
  closing_notes: 'Falta un billete',
  closed_by_email: 'ana@example.com',
};

function renderPage(sessions: () => CashSession[], permissions = MANAGER) {
  server.use(
    http.get(URL, ({ request }) => {
      const status = new globalThis.URL(request.url).searchParams.get('status');
      const results = sessions().filter((item) => item.status === status);
      return HttpResponse.json({ count: results.length, next: null, previous: null, results });
    }),
  );
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <AuthContext.Provider
      value={makeAuthValue({ can: (required) => permissions.includes(String(required)) })}
    >
      <QueryClientProvider client={queryClient}>
        <CashPage />
      </QueryClientProvider>
    </AuthContext.Provider>,
  );
}

describe('CashPage', () => {
  test('abre la caja de una sucursal', async () => {
    const user = userEvent.setup();
    let sessions: CashSession[] = [];
    let body: unknown;
    server.use(
      http.post(URL, async ({ request }) => {
        body = await request.json();
        sessions = [open];
        return HttpResponse.json(open, { status: 201 });
      }),
    );
    renderPage(() => sessions);

    await user.click(await screen.findByRole('button', { name: 'Abrir caja' }));
    const dialog = screen.getByRole('dialog');
    await user.type(within(dialog).getByLabelText('Efectivo inicial'), '20.000');
    await user.click(within(dialog).getByRole('button', { name: 'Abrir caja' }));
    expect(within(dialog).getByRole('alert')).toHaveTextContent('sin puntos de miles');
    expect(body).toBeUndefined();

    await user.clear(within(dialog).getByLabelText('Efectivo inicial'));
    await user.type(within(dialog).getByLabelText('Efectivo inicial'), '20000');
    await user.click(within(dialog).getByRole('button', { name: 'Abrir caja' }));

    expect(await screen.findByText('Caja de Providencia abierta.')).toBeInTheDocument();
    expect(body).toEqual({ branch: 'branch-1', opening_amount: '20000', notes: '' });
    expect(await screen.findByText('$ 30.000')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Abrir caja' })).not.toBeInTheDocument();
  });

  test('cierra la caja mostrando la diferencia', async () => {
    const user = userEvent.setup();
    let sessions = [open];
    let body: unknown;
    server.use(
      http.post(`${URL}cash-1/close/`, async ({ request }) => {
        body = await request.json();
        sessions = [closed];
        return HttpResponse.json(closed);
      }),
    );
    renderPage(() => sessions);

    await user.click(await screen.findByRole('button', { name: 'Cerrar caja' }));
    let dialog = screen.getByRole('dialog');
    await user.type(within(dialog).getByLabelText('Efectivo contado'), '29000');
    expect(within(dialog).getByText('Faltan $ 1.000')).toBeInTheDocument();
    await user.click(within(dialog).getByRole('button', { name: 'Volver' }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(body).toBeUndefined();

    await user.click(screen.getByRole('button', { name: 'Cerrar caja' }));
    dialog = screen.getByRole('dialog');
    await user.type(within(dialog).getByLabelText('Efectivo contado'), '29000');
    await user.type(within(dialog).getByLabelText('Nota de cierre (opcional)'), 'Falta un billete');
    await user.click(within(dialog).getByRole('button', { name: 'Cerrar caja' }));

    expect(await screen.findByText('Caja de Providencia cerrada. Faltan $ 1.000.')).toBeInTheDocument();
    expect(body).toEqual({ closing_amount: '29000', closing_notes: 'Falta un billete' });

    await user.click(await screen.findByRole('button', { name: 'Ver' }));
    expect(within(screen.getByRole('dialog')).getByText('Falta un billete')).toBeInTheDocument();
  });

  test('avisa si otra persona ya la había cerrado con otro monto', async () => {
    const user = userEvent.setup();
    server.use(http.post(`${URL}cash-1/close/`, () => HttpResponse.json(closed)));
    renderPage(() => [open]);

    await user.click(await screen.findByRole('button', { name: 'Cerrar caja' }));
    const dialog = screen.getByRole('dialog');
    await user.type(within(dialog).getByLabelText('Efectivo contado'), '30000');
    expect(within(dialog).getByText('Cuadra')).toBeInTheDocument();
    await user.click(within(dialog).getByRole('button', { name: 'Cerrar caja' }));
    expect(await screen.findByText(/ya estaba cerrada, con \$ 29\.000 contados/)).toBeInTheDocument();
  });

  test('muestra el error de la API al abrir', async () => {
    const user = userEvent.setup();
    server.use(
      http.post(URL, () =>
        HttpResponse.json({ detail: 'Ya existe una caja abierta para esta sucursal.' }, { status: 409 })),
    );
    renderPage(() => []);
    await user.click(await screen.findByRole('button', { name: 'Abrir caja' }));
    const dialog = screen.getByRole('dialog');
    await user.type(within(dialog).getByLabelText('Efectivo inicial'), '0');
    await user.click(within(dialog).getByRole('button', { name: 'Abrir caja' }));
    expect(await within(dialog).findByText(/Ya existe una caja abierta/)).toBeInTheDocument();
  });

  test('quien solo puede ver la caja no la abre ni la cierra', async () => {
    renderPage(() => [open, { ...closed, id: 'cash-0' }], ['cash.read']);
    expect(await screen.findByText('Abierta')).toBeInTheDocument();
    expect(await screen.findByRole('button', { name: 'Ver' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /(Abrir|Cerrar) caja/ })).not.toBeInTheDocument();
  });
});
