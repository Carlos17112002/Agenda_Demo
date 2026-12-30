import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { expect, test } from 'vitest';

import { AuthContext } from '../../auth/AuthProvider';
import { todayInZone } from '../../lib/dates';
import { makeAuthValue } from '../../test/factories';
import { server } from '../../test/server';
import { TipsSummary } from './TipsSummary';

const totals = { count: 2, total: '3000.00', cash: '1000.00', to_deliver: '2000.00' };

test('separa el efectivo de lo que falta entregar y cambia el período', async () => {
  const today = todayInZone('America/Santiago');
  const ranges: (string | null)[][] = [];
  server.use(http.get('http://api.test/api/v1/reports/tips-summary/', ({ request }) => {
    const params = new URL(request.url).searchParams;
    ranges.push([params.get('date_from'), params.get('date_to')]);
    const rows = ranges.length > 1 ? [] : [{ worker: 'w1', worker_name: 'Ana Paz', ...totals }];
    return HttpResponse.json({ totals, by_worker: rows });
  }));
  render(
    <AuthContext.Provider value={makeAuthValue()}>
      <QueryClientProvider
        client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
      >
        <TipsSummary />
      </QueryClientProvider>
    </AuthContext.Provider>,
  );

  const row = (await screen.findByText('Ana Paz')).closest('tr')!;
  expect(within(row).getAllByRole('cell').map((cell) => cell.textContent?.replace(/\s/g, '')))
    .toEqual(['AnaPaz', '$1.000', '$2.000', '$3.000']);
  expect(ranges[0]?.[0]).toBe(`${today.slice(0, 7)}-01`);

  await userEvent.selectOptions(screen.getByLabelText('Período de propinas'), 'today');
  expect(await screen.findByText('Sin propinas')).toBeInTheDocument();
  expect(ranges[1]).toEqual([today, today]);
});
