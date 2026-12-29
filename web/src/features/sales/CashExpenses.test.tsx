import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { beforeEach, describe, expect, test } from 'vitest';

import type { CashSession, Expense } from '../../api/cash';
import { AuthContext } from '../../auth/AuthProvider';
import { makeAuthValue } from '../../test/factories';
import { server } from '../../test/server';
import { CashPage } from './CashPage';

const API = 'http://api.test/api/v1';
const WRITER = ['cash.read', 'expenses.read', 'expenses.write'];

const expense: Expense = {
  id: 'expense-1',
  number: 'GTO-1',
  branch: 'branch-1',
  branch_name: 'Providencia',
  cash_session: 'cash-1',
  method_display: 'Efectivo',
  category: 'Insumos',
  description: 'Toallas',
  amount: '5000.00',
  reference: 'B-12',
  incurred_at: '2026-12-29T15:00:00Z',
  status: 'active',
  created_by_email: 'ana@example.com',
};

let status: CashSession['status'];
let expenses: Expense[];

function session(): CashSession {
  const spent = expenses
    .filter((item) => item.status === 'active')
    .reduce((total, item) => total + Number(item.amount), 0);
  const isOpen = status === 'open';
  return {
    id: 'cash-1',
    number: 'CAJA-1',
    branch: 'branch-1',
    branch_name: 'Providencia',
    status,
    status_display: '',
    opening_amount: '20000.00',
    cash_sales_total: '0.00',
    cash_expenses_total: String(spent),
    expected_cash: String(20000 - spent),
    closing_amount: isOpen ? null : '15000.00',
    expected_amount: isOpen ? null : '15000.00',
    difference: isOpen ? null : '0.00',
    opened_at: '2026-12-29T12:00:00Z',
    closed_at: isOpen ? null : '2026-12-29T22:00:00Z',
    notes: '',
    closing_notes: '',
    opened_by_email: null,
    closed_by_email: null,
  };
}

const page = (results: unknown[]) =>
  HttpResponse.json({ count: results.length, next: null, previous: null, results });

function renderPage(permissions = WRITER) {
  render(
    <AuthContext.Provider
      value={makeAuthValue({ can: (required) => permissions.includes(String(required)) })}
    >
      <QueryClientProvider
        client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
      >
        <CashPage />
      </QueryClientProvider>
    </AuthContext.Provider>,
  );
}

beforeEach(() => {
  status = 'open';
  expenses = [];
  server.use(
    http.get(`${API}/cash-sessions/`, ({ request }) =>
      page(new URL(request.url).searchParams.get('status') === status ? [session()] : [])),
    http.get(`${API}/expenses/`, ({ request }) =>
      page(new URL(request.url).searchParams.get('cash_session') === 'cash-1' ? expenses : [])),
  );
});

describe('gastos en efectivo', () => {
  test('registra un gasto y baja el efectivo esperado', async () => {
    const user = userEvent.setup();
    let body: unknown;
    server.use(
      http.post(`${API}/expenses/`, async ({ request }) => {
        body = await request.json();
        expenses = [expense];
        return HttpResponse.json(expense, { status: 201 });
      }),
    );
    renderPage();

    await user.click(await screen.findByRole('button', { name: 'Gastos' }));
    const dialog = screen.getByRole('dialog');
    expect(await within(dialog).findByText('Sin gastos registrados.')).toBeInTheDocument();
    await user.type(within(dialog).getByLabelText('Monto'), '0');
    await user.click(within(dialog).getByRole('button', { name: 'Registrar gasto' }));
    expect(within(dialog).getAllByRole('alert')).toHaveLength(2);
    expect(body).toBeUndefined();

    await user.type(within(dialog).getByLabelText('Categoría'), 'Insumos');
    await user.clear(within(dialog).getByLabelText('Monto'));
    await user.type(within(dialog).getByLabelText('Monto'), '5000');
    await user.type(within(dialog).getByLabelText('Descripción (opcional)'), 'Toallas');
    await user.click(within(dialog).getByRole('button', { name: 'Registrar gasto' }));

    expect(await within(dialog).findByText('Gasto registrado: Insumos, $ 5.000.')).toBeInTheDocument();
    expect(body).toEqual({
      branch: 'branch-1', cash_session: 'cash-1', method: 'cash',
      category: 'Insumos', amount: '5000', description: 'Toallas', reference: '',
    });
    expect(await within(dialog).findByText('Toallas')).toBeInTheDocument();
    expect(await within(dialog).findByText(/Efectivo esperado \$ 15\.000/)).toBeInTheDocument();
  });

  test('anula un gasto después de confirmar', async () => {
    const user = userEvent.setup();
    expenses = [expense];
    server.use(
      http.post(`${API}/expenses/expense-1/cancel/`, () => {
        expenses = [{ ...expense, status: 'canceled' }];
        return HttpResponse.json(expenses[0]);
      }),
    );
    renderPage();

    await user.click(await screen.findByRole('button', { name: 'Gastos' }));
    const dialog = screen.getByRole('dialog');
    await user.click(await within(dialog).findByRole('button', { name: 'Anular gasto Insumos' }));
    expect(expenses[0].status).toBe('active');
    await user.click(within(dialog).getByRole('button', { name: 'Confirmar anulación' }));

    expect(await within(dialog).findByText('Anulado')).toBeInTheDocument();
    expect(await within(dialog).findByText(/Efectivo esperado \$ 20\.000/)).toBeInTheDocument();
    expect(within(dialog).queryByRole('button', { name: /Anular gasto/ })).not.toBeInTheDocument();
  });

  test('una caja cerrada muestra sus gastos sin poder cambiarlos', async () => {
    const user = userEvent.setup();
    status = 'closed';
    expenses = [expense];
    renderPage();

    await user.click(await screen.findByRole('button', { name: 'Ver' }));
    const dialog = screen.getByRole('dialog');
    expect(await within(dialog).findByText('Toallas')).toBeInTheDocument();
    expect(within(dialog).queryByRole('button', { name: /Anular gasto/ })).not.toBeInTheDocument();
  });

  test('sin permisos de gastos no aparece el botón', async () => {
    renderPage(['cash.read', 'cash.manage']);
    expect(await screen.findByRole('button', { name: 'Cerrar caja' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Gastos' })).not.toBeInTheDocument();
  });
});
