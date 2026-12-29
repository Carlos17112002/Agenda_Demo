import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { beforeEach, describe, expect, test } from 'vitest';

import type { Expense } from '../../api/cash';
import { AuthContext } from '../../auth/AuthProvider';
import { formatDateISO, shiftDate, todayInZone } from '../../lib/dates';
import { makeAuthValue } from '../../test/factories';
import { server } from '../../test/server';
import { CashPage } from './CashPage';

const API = 'http://api.test/api/v1';
const ZONE = 'America/Santiago';
const WRITER = ['cash.read', 'expenses.read', 'expenses.write'];

const rent: Expense = {
  id: 'expense-9',
  number: 'GTO-9',
  branch: 'branch-1',
  branch_name: 'Providencia',
  cash_session: null,
  method_display: 'Transferencia',
  category: 'Arriendo',
  description: '',
  amount: '300000.00',
  reference: 'TRX-9',
  incurred_at: '2026-12-01T15:00:00Z',
  status: 'active',
  created_by_email: null,
};

let expenses: Expense[];
let body: Record<string, unknown> | null;
let excluded: (string | null)[];

const page = (results: unknown[]) =>
  HttpResponse.json({ count: results.length, next: null, previous: null, results });

beforeEach(() => {
  expenses = [];
  body = null;
  excluded = [];
  server.use(
    http.get(`${API}/cash-sessions/`, () => page([])),
    http.get(`${API}/expenses/`, ({ request }) => {
      excluded.push(new URL(request.url).searchParams.get('exclude_method'));
      return page(expenses);
    }),
    http.post(`${API}/expenses/`, async ({ request }) => {
      body = (await request.json()) as Record<string, unknown>;
      expenses = [rent];
      return HttpResponse.json(rent, { status: 201 });
    }),
    http.post(`${API}/expenses/expense-9/cancel/`, () => {
      expenses = [{ ...rent, status: 'canceled' }];
      return HttpResponse.json(expenses[0]);
    }),
  );
});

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

async function openForm(user: ReturnType<typeof userEvent.setup>) {
  await user.click(await screen.findByRole('button', { name: 'Registrar otro gasto' }));
  return within(screen.getByRole('dialog'));
}

describe('otros gastos', () => {
  test('registra una transferencia sin caja abierta', async () => {
    const user = userEvent.setup();
    renderPage();
    expect(await screen.findByText('Sin otros gastos')).toBeInTheDocument();
    expect(excluded).toEqual(['cash']);

    const form = await openForm(user);
    await user.click(form.getByRole('button', { name: 'Registrar gasto' }));
    expect(form.getByText('Escribe en qué se gastó.')).toBeInTheDocument();
    expect(body).toBeNull();

    await user.type(form.getByLabelText('Categoría'), 'Arriendo');
    await user.type(form.getByLabelText('Monto'), '300000');
    await user.click(form.getByRole('button', { name: 'Registrar gasto' }));

    expect(await screen.findByText('Gasto registrado: Arriendo, $ 300.000.')).toBeInTheDocument();
    expect(body).toEqual({
      branch: 'branch-1',
      method: 'transfer',
      category: 'Arriendo',
      amount: '300000',
      description: '',
      reference: '',
    });
    expect(await screen.findByText(/Providencia · Transferencia · TRX-9/)).toBeInTheDocument();
  });

  test('guarda la fecha elegida y rechaza una futura', async () => {
    const user = userEvent.setup();
    const today = todayInZone(ZONE);
    renderPage();
    const form = await openForm(user);
    await user.selectOptions(form.getByLabelText('Medio de pago'), 'card');
    await user.type(form.getByLabelText('Categoría'), 'Insumos');
    await user.type(form.getByLabelText('Monto'), '5000');

    fireEvent.change(form.getByLabelText('Fecha'), { target: { value: shiftDate(today, 1) } });
    await user.click(form.getByRole('button', { name: 'Registrar gasto' }));
    expect(form.getByText('La fecha no puede ser futura.')).toBeInTheDocument();
    expect(body).toBeNull();

    const past = shiftDate(today, -3);
    fireEvent.change(form.getByLabelText('Fecha'), { target: { value: past } });
    await user.click(form.getByRole('button', { name: 'Registrar gasto' }));
    await screen.findByText(/Gasto registrado/);
    expect(body).toMatchObject({ method: 'card', amount: '5000' });
    expect(formatDateISO(String(body!.incurred_at), ZONE)).toBe(past);
  });

  test('anula un gasto después de confirmar', async () => {
    const user = userEvent.setup();
    expenses = [rent];
    renderPage();
    await user.click(await screen.findByRole('button', { name: 'Anular gasto Arriendo' }));
    expect(screen.getByText('$ 300.000 dejarán de contarse como gasto.')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Confirmar anulación' }));
    expect(await screen.findByText('Anulado')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Anular gasto/ })).not.toBeInTheDocument();
  });

  test('quien solo consulta no puede registrar ni anular', async () => {
    expenses = [rent];
    renderPage(['cash.read', 'expenses.read']);
    expect(await screen.findByText('Arriendo')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Registrar otro gasto' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Anular/ })).not.toBeInTheDocument();
  });

  test('sin permisos de gastos no aparece la sección', async () => {
    renderPage(['cash.read']);
    expect(await screen.findByText('Sin cajas cerradas')).toBeInTheDocument();
    expect(screen.queryByText('Otros gastos')).not.toBeInTheDocument();
    expect(excluded).toEqual([]);
  });
});
