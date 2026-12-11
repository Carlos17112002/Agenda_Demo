import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { describe, expect, test } from 'vitest';

import { AuthContext } from '../../auth/AuthProvider';
import { makeAuthValue } from '../../test/factories';
import { server } from '../../test/server';
import { BulkImportPage } from './BulkImportPage';

function renderPage() {
  render(
    <AuthContext.Provider value={makeAuthValue()}>
      <BulkImportPage />
    </AuthContext.Provider>,
  );
}

describe('BulkImportPage', () => {
  test('previsualiza y solo importa al confirmar', async () => {
    let previewCount = 0;
    let importCount = 0;
    server.use(
      http.post('http://api.test/api/v1/imports/customers/', ({ request }) => {
        if (new URL(request.url).searchParams.get('preview') === 'true') {
          previewCount += 1;
          return HttpResponse.json({
            valid: true,
            resource: 'customers',
            row_count: 1,
            created: 0,
            preview: [{ row: 2, values: { first_name: 'María', email: 'maria@example.com' } }],
            errors: [],
          });
        }
        importCount += 1;
        return HttpResponse.json({
          valid: true,
          resource: 'customers',
          row_count: 1,
          created: 1,
          errors: [],
        }, { status: 201 });
      }),
    );
    renderPage();

    const file = new File(['first_name,email\nMaría,maria@example.com'], 'clientes.csv', {
      type: 'text/csv',
    });
    await userEvent.upload(screen.getByLabelText('Archivo CSV o Excel'), file);
    const confirmButton = screen.getByRole('button', { name: 'Confirmar importación' });
    expect(confirmButton).toBeDisabled();

    await userEvent.click(screen.getByRole('button', { name: 'Revisar archivo' }));

    expect(await screen.findByText(/Fila/)).toBeInTheDocument();
    expect(await screen.findByText(/first_name: María/)).toBeInTheDocument();
    expect(previewCount).toBe(1);
    expect(importCount).toBe(0);
    expect(confirmButton).toBeEnabled();

    await userEvent.click(confirmButton);

    await waitFor(() => expect(importCount).toBe(1));
    expect(await screen.findByText(/Se importó 1 registro/)).toBeInTheDocument();
  });

  test('no permite confirmar una previsualización inválida', async () => {
    server.use(
      http.post('http://api.test/api/v1/imports/customers/', () =>
        HttpResponse.json({
          valid: false,
          row_count: 1,
          created: 0,
          errors: [{ row: 2, messages: ['El correo no es válido.'] }],
        }),
      ),
    );
    renderPage();

    await userEvent.upload(
      screen.getByLabelText('Archivo CSV o Excel'),
      new File(['first_name,email\nAna,mal-correo'], 'clientes.csv', { type: 'text/csv' }),
    );
    await userEvent.click(screen.getByRole('button', { name: 'Revisar archivo' }));

    expect(await screen.findByText(/El correo no es válido/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Confirmar importación' })).toBeDisabled();
  });
});
