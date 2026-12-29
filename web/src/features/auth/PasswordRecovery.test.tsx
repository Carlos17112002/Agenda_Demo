import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { describe, expect, test, vi } from 'vitest';

import { AuthContext } from '../../auth/AuthProvider';
import { makeAuthValue } from '../../test/factories';
import { server } from '../../test/server';
import { ForgotPasswordPage } from './ForgotPasswordPage';
import { ResetPasswordPage } from './ResetPasswordPage';

const CONFIRM_URL = 'http://api.test/api/v1/auth/password-reset/confirm/';
const PASSWORD = 'Caballo-Firme-284!';

function renderAt(path: string, auth = makeAuthValue({ status: 'anonymous' })) {
  render(
    <AuthContext.Provider value={auth}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/recuperar" element={<ForgotPasswordPage />} />
          <Route path="/restablecer" element={<ResetPasswordPage />} />
        </Routes>
      </MemoryRouter>
    </AuthContext.Provider>,
  );
  return auth;
}

async function submitPassword(repeat = PASSWORD) {
  await userEvent.type(screen.getByLabelText('Nueva contraseña'), PASSWORD);
  await userEvent.type(screen.getByLabelText('Repetir contraseña'), repeat);
  await userEvent.click(screen.getByRole('button', { name: 'Guardar contraseña' }));
}

describe('ForgotPasswordPage', () => {
  test('envía el correo y no afirma que la cuenta exista', async () => {
    const received = vi.fn();
    server.use(
      http.post('http://api.test/api/v1/auth/password-reset/', async ({ request }) => {
        received(await request.json());
        return HttpResponse.json({ detail: 'ok' });
      }),
    );
    renderAt('/recuperar');
    await userEvent.type(screen.getByLabelText('Correo'), 'ana@example.com');
    await userEvent.click(screen.getByRole('button', { name: 'Enviar enlace' }));

    expect(await screen.findByRole('status')).toHaveTextContent('Si ana@example.com tiene una cuenta');
    expect(received).toHaveBeenCalledWith({ email: 'ana@example.com' });
  });

  test('muestra el error del servidor y deja reintentar', async () => {
    server.use(
      http.post('http://api.test/api/v1/auth/password-reset/', () =>
        HttpResponse.json({ detail: 'La recuperación está deshabilitada.' }, { status: 503 }),
      ),
    );
    renderAt('/recuperar');
    await userEvent.type(screen.getByLabelText('Correo'), 'ana@example.com');
    await userEvent.click(screen.getByRole('button', { name: 'Enviar enlace' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('La recuperación está deshabilitada.');
    expect(screen.getByRole('button', { name: 'Enviar enlace' })).toBeEnabled();
  });
});

describe('ResetPasswordPage', () => {
  test('guarda la contraseña con el token del enlace y cierra la sesión guardada', async () => {
    const received = vi.fn();
    server.use(
      http.post(CONFIRM_URL, async ({ request }) => {
        received(await request.json());
        return HttpResponse.json({ detail: 'ok' });
      }),
    );
    const auth = renderAt('/restablecer#token=abc%3Adef', makeAuthValue({ status: 'ready' }));
    await submitPassword();

    expect(await screen.findByText('Contraseña actualizada')).toBeInTheDocument();
    expect(received).toHaveBeenCalledWith({ token: 'abc:def', new_password: PASSWORD });
    expect(auth.logout).toHaveBeenCalled();
  });

  test('no envía si las contraseñas no coinciden', async () => {
    renderAt('/restablecer#token=abc');
    await submitPassword('Otra-Distinta-284!');
    expect(await screen.findByText('Las contraseñas no coinciden.')).toBeInTheDocument();
  });

  test('una contraseña rechazada se puede corregir', async () => {
    server.use(
      http.post(CONFIRM_URL, () =>
        HttpResponse.json(
          { non_field_errors: ['Esta contraseña es demasiado común.'] },
          { status: 400 },
        ),
      ),
    );
    renderAt('/restablecer#token=abc');
    await submitPassword();
    expect(await screen.findByRole('alert')).toHaveTextContent('Esta contraseña es demasiado común.');
    expect(screen.getByLabelText('Nueva contraseña')).toBeInTheDocument();
  });

  test('un enlace vencido ofrece pedir otro', async () => {
    server.use(
      http.post(CONFIRM_URL, () =>
        HttpResponse.json({ token: ['El enlace no es válido o venció.'] }, { status: 400 }),
      ),
    );
    renderAt('/restablecer#token=vencido');
    await submitPassword();
    expect(await screen.findByRole('link', { name: 'Pedir un enlace nuevo' })).toHaveAttribute(
      'href',
      '/recuperar',
    );
  });

  test('sin token no muestra el formulario', () => {
    renderAt('/restablecer');
    expect(screen.getByRole('alert')).toHaveTextContent('El enlace está incompleto.');
    expect(screen.queryByLabelText('Nueva contraseña')).not.toBeInTheDocument();
  });
});
