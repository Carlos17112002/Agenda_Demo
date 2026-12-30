import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { beforeEach, describe, expect, test } from 'vitest';

import { AuthContext } from '../../auth/AuthProvider';
import { todayInZone } from '../../lib/dates';
import { makeAuthValue } from '../../test/factories';
import { server } from '../../test/server';
import { TipsSummary } from './TipsSummary';

const today = todayInZone('America/Santiago');
const row = {
  worker: 'w1', worker_name: 'Ana Paz', count: 2,
  total: '3000.00', cash: '1000.00', delivered: '0.00', to_deliver: '2000.00',
};
const delivery = {
  id: 'd1', worker_name: 'Ana Paz', amount: '2000.00', delivered_at: '2026-12-29T15:00:00Z',
};

let ranges: (string | null)[][];
let summary: { by_worker: object[]; deliveries: object[] };

beforeEach(() => {
  ranges = [];
  summary = { by_worker: [row], deliveries: [] };
  server.use(http.get('http://api.test/api/v1/reports/tips-summary/', ({ request }) => {
    const params = new URL(request.url).searchParams;
    ranges.push([params.get('date_from'), params.get('date_to')]);
    return HttpResponse.json({ totals: row, ...summary });
  }));
});

function renderSummary(auth: Parameters<typeof makeAuthValue>[0] = {}) {
  render(
    <AuthContext.Provider value={makeAuthValue({ can: () => true, ...auth })}>
      <QueryClientProvider
        client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
      >
        <TipsSummary />
      </QueryClientProvider>
    </AuthContext.Provider>,
  );
}

const deliverButton = { name: 'Entregar propinas a Ana Paz' };

describe('TipsSummary', () => {
  test('separa los montos y cambia el período', async () => {
    renderSummary();
    const cells = within((await screen.findByText('Ana Paz')).closest('tr')!).getAllByRole('cell');
    expect(cells.map((cell) => cell.textContent?.replace(/\s/g, '')))
      .toEqual(['AnaPazTotal$3.000Efectivo$1.000·Entregado$0', '$1.000', '$0', '$2.000Entregar']);
    expect(ranges[0]?.[0]).toBe(`${today.slice(0, 7)}-01`);

    summary = { by_worker: [], deliveries: [] };
    await userEvent.selectOptions(screen.getByLabelText('Período de propinas'), 'today');
    expect(await screen.findByText('Sin propinas')).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText('Período de propinas'), 'all');
    await waitFor(() => expect(ranges.slice(1)).toEqual([[today, today], [null, null]]));
  });

  test('anota la entrega del período después de confirmar', async () => {
    let sent: Record<string, unknown> | null = null;
    server.use(http.post('http://api.test/api/v1/tips/deliveries/', async ({ request }) => {
      sent = await request.json() as Record<string, unknown>;
      summary = {
        by_worker: [{ ...row, delivered: '2000.00', to_deliver: '0.00' }], deliveries: [delivery],
      };
      return HttpResponse.json({ id: 'd1', amount: '2000.00' }, { status: 201 });
    }));
    renderSummary();
    await userEvent.click(await screen.findByRole('button', deliverButton));
    expect(screen.getByRole('dialog')).toHaveTextContent(/\$\s?2\.000 a Ana Paz/);
    expect(sent).toBeNull();
    await userEvent.click(screen.getByRole('button', { name: 'Marcar como entregadas' }));

    expect(await screen.findByText('Últimas entregas')).toBeInTheDocument();
    expect(sent).toMatchObject({
      worker: 'w1', amount: '2000.00', date_from: `${today.slice(0, 7)}-01`,
    });
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', deliverButton)).not.toBeInTheDocument();
  });

  test('si las propinas cambiaron, avisa y muestra el monto nuevo', async () => {
    server.use(http.post('http://api.test/api/v1/tips/deliveries/', () => {
      summary = { by_worker: [{ ...row, to_deliver: '2500.00' }], deliveries: [] };
      return HttpResponse.json({ detail: 'Las propinas cambiaron.' }, { status: 409 });
    }));
    renderSummary();
    await userEvent.click(await screen.findByRole('button', deliverButton));
    await userEvent.click(screen.getByRole('button', { name: 'Marcar como entregadas' }));
    expect(await screen.findByText('Las propinas cambiaron.')).toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole('dialog')).toHaveTextContent(/\$\s?2\.500 a Ana/));
  });

  test('deshace una entrega', async () => {
    summary = { by_worker: [{ ...row, to_deliver: '0.00' }], deliveries: [delivery] };
    server.use(http.post('http://api.test/api/v1/tips/deliveries/d1/undo/', () => {
      summary = { by_worker: [row], deliveries: [] };
      return new HttpResponse(null, { status: 204 });
    }));
    renderSummary();
    await userEvent.click(await screen.findByRole('button', { name: /Deshacer entrega/ }));
    expect(await screen.findByRole('button', deliverButton)).toBeInTheDocument();
    expect(screen.queryByText('Últimas entregas')).not.toBeInTheDocument();
  });

  test('solo con lectura no permite entregar ni deshacer', async () => {
    summary = { by_worker: [row], deliveries: [delivery] };
    renderSummary({ can: (permission) => permission !== 'commissions.manage' });
    expect(await screen.findByText('Últimas entregas')).toBeInTheDocument();
    expect(screen.queryByRole('button')).not.toBeInTheDocument();
  });
});
