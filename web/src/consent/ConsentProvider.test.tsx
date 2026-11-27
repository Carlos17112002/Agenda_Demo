import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it } from 'vitest';

import { ConsentProvider, useConsent } from './ConsentProvider';

function Probe() {
  const { preferencesAllowed, acceptAll, rejectOptional, openPreferences } = useConsent();
  return (
    <div>
      <p>prefs:{String(preferencesAllowed)}</p>
      <button onClick={acceptAll}>all</button>
      <button onClick={rejectOptional}>necessary</button>
      <button onClick={openPreferences}>open</button>
    </div>
  );
}

beforeEach(() => {
  localStorage.clear();
  sessionStorage.clear();
});

describe('ConsentProvider', () => {
  it('shows banner on first visit and accepts all', async () => {
    const user = userEvent.setup();
    render(<ConsentProvider><Probe /></ConsentProvider>);
    expect(screen.getByText('all')).toBeInTheDocument();
    expect(screen.getByText(/necesarias para tu sesión/)).toBeInTheDocument();

    await user.click(screen.getByText('all'));

    expect(screen.getByText('prefs:true')).toBeInTheDocument();
    expect(screen.queryByText(/necesarias para tu sesión/)).not.toBeInTheDocument();
  });

  it('rejects optional and can reopen preferences', async () => {
    const user = userEvent.setup();
    render(<ConsentProvider><Probe /></ConsentProvider>);
    await user.click(screen.getByText('necessary'));
    expect(screen.getByText('prefs:false')).toBeInTheDocument();
    await user.click(screen.getByText('open'));
    expect(screen.getByText('Preferencias de cookies')).toBeInTheDocument();
  });
});
