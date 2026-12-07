import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { describe, expect, test } from 'vitest';

import { AuthContext } from '../../auth/AuthProvider';
import { makeAuthValue } from '../../test/factories';
import { server } from '../../test/server';
import { BranchClosuresSection } from './BranchClosuresSection';

function renderSection() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <AuthContext.Provider value={makeAuthValue()}>
      <QueryClientProvider client={queryClient}><BranchClosuresSection /></QueryClientProvider>
    </AuthContext.Provider>,
  );
}

describe('BranchClosuresSection', () => {
  test('registra un cierre local de sucursal y actualiza la lista', async () => {
    const createdPayloads: unknown[] = [];
    let created = false;
    server.use(
      http.get('http://api.test/api/v1/branch-closures/', () => HttpResponse.json({
        count: created ? 1 : 0,
        next: null,
        previous: null,
        results: created ? [{
          id: 'closure-1', branch: 'branch-1', starts_at: '2026-12-25T03:00:00Z',
          ends_at: '2026-12-26T03:00:00Z', reason: 'Navidad',
        }] : [],
      })),
      http.post('http://api.test/api/v1/branch-closures/', async ({ request }) => {
        createdPayloads.push(await request.json());
        created = true;
        return HttpResponse.json({ id: 'closure-1' }, { status: 201 });
      }),
    );
    renderSection();

    await userEvent.click(await screen.findByRole('button', { name: 'Nuevo cierre' }));
    const dialog = await screen.findByRole('dialog');
    await userEvent.type(within(dialog).getByLabelText('Motivo'), 'Navidad');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Guardar cierre' }));

    expect(await screen.findByText(/Navidad/)).toBeInTheDocument();
    await waitFor(() => expect(createdPayloads).toHaveLength(1));
    expect(createdPayloads[0]).toMatchObject({ branch: 'branch-1', reason: 'Navidad' });
    expect(createdPayloads[0]).toHaveProperty('starts_at');
    expect(createdPayloads[0]).toHaveProperty('ends_at');
  });
});
