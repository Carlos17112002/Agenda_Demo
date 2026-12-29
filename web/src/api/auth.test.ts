import { http, HttpResponse } from 'msw';
import { describe, expect, test, vi } from 'vitest';

import { server } from '../test/server';
import { createAuthGateway } from './auth';
import { ApiClient } from './client';

// Mismo cableado que runtime.ts: el cliente renueva la sesión con el gateway.
function makeGateway() {
  const client = new ApiClient({
    baseUrl: 'http://api.test',
    getAccessToken: () => null,
    getTenantContextId: () => null,
  });
  const gateway = createAuthGateway(client);
  client.configureRefresh(async () => (await gateway.refresh('vencido')).access);
  return gateway;
}

describe('createAuthGateway', () => {
  test('una sesión guardada vencida falla de inmediato, sin esperarse a sí misma', async () => {
    const calls = vi.fn();
    server.use(
      http.post('http://api.test/api/v1/auth/token/refresh/', () => {
        calls();
        return HttpResponse.json({ detail: 'El token no es válido.' }, { status: 401 });
      }),
    );

    await expect(makeGateway().refresh('vencido')).rejects.toMatchObject({ status: 401 });
    expect(calls).toHaveBeenCalledTimes(1);
  }, 2000);

  test('una clave incorrecta muestra el mensaje del servidor y no renueva la sesión', async () => {
    const refresh = vi.fn();
    server.use(
      http.post('http://api.test/api/v1/auth/token/', () =>
        HttpResponse.json({ detail: 'Credenciales incorrectas.' }, { status: 401 }),
      ),
      http.post('http://api.test/api/v1/auth/token/refresh/', () => {
        refresh();
        return HttpResponse.json({ detail: 'El token no es válido.' }, { status: 401 });
      }),
    );

    await expect(makeGateway().login('ana@example.com', 'mala')).rejects.toMatchObject({
      status: 401,
      message: 'Credenciales incorrectas.',
    });
    expect(refresh).not.toHaveBeenCalled();
  }, 2000);
});
