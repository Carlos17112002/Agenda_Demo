import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';

import { ConsentProvider } from '../../consent/ConsentProvider';
import { writeConsent } from '../../consent/consentStore';
import { server } from '../../test/server';
import { SignupDialog } from './SignupDialog';

const plan = {
  id: 'p1', code: 'starter', name: 'Starter', description: 'Para empezar',
  price: '9990', currency: 'CLP', billing_period: 'monthly', trial_days: 14,
  features: {}, limits: {},
} as never;

function renderDialog() {
  writeConsent(true);
  return render(
    <ConsentProvider>
      <MemoryRouter>
        <SignupDialog plan={plan} onOpenChange={() => {}} />
      </MemoryRouter>
    </ConsentProvider>,
  );
}

describe('SignupDialog', () => {
  it('blocks submit until consent is checked', async () => {
    const user = userEvent.setup();
    renderDialog();
    await user.type(screen.getByLabelText('Nombre de la empresa'), 'Estudio Uno');
    await user.type(screen.getByLabelText('Correo'), 'uno@example.com');
    await user.type(screen.getByLabelText('Contraseña'), 'Strong-Horse-Battery-483!');
    await user.click(screen.getByRole('button', { name: 'Crear cuenta' }));

    expect(
      await screen.findByText('Debes aceptar los términos y la política de privacidad.'),
    ).toBeInTheDocument();
  });

  it('sends consent true when checked', async () => {
    const user = userEvent.setup();
    const received: Record<string, unknown>[] = [];
    server.use(
      http.post('*/api/v1/auth/register-company/', async ({ request }) => {
        received.push((await request.json()) as Record<string, unknown>);
        return HttpResponse.json(
          { email: 'uno@example.com', company_name: 'Estudio Uno' },
          { status: 201 },
        );
      }),
    );
    renderDialog();
    await user.type(screen.getByLabelText('Nombre de la empresa'), 'Estudio Uno');
    await user.type(screen.getByLabelText('Correo'), 'uno@example.com');
    await user.type(screen.getByLabelText('Contraseña'), 'Strong-Horse-Battery-483!');
    await user.click(screen.getByLabelText(/Acepto los términos de uso/));
    await user.click(screen.getByRole('button', { name: 'Crear cuenta' }));

    expect(await screen.findByText('Revisa tu correo')).toBeInTheDocument();
    expect(
      screen.getByText(/Crea tu primera sucursal, servicio y horario de atención/),
    ).toBeInTheDocument();
    expect(received[0]?.consent).toBe(true);
  });
});
