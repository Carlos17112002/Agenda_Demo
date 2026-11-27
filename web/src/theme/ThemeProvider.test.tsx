import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, test } from 'vitest';

import { ConsentProvider } from '../consent/ConsentProvider';
import { writeConsent } from '../consent/consentStore';
import { ThemeProvider, useTheme } from './ThemeProvider';

function Probe() {
  const { mode, toggleMode } = useTheme();
  return <button onClick={toggleMode}>{mode}</button>;
}

function renderWithConsent(companyMode: 'light' | 'dark') {
  return render(
    <ConsentProvider>
      <ThemeProvider companyMode={companyMode}>
        <Probe />
      </ThemeProvider>
    </ConsentProvider>,
  );
}

beforeEach(() => {
  localStorage.clear();
  sessionStorage.clear();
  writeConsent(true);
});

describe('ThemeProvider', () => {
  test('usa el tema de la empresa cuando no hay preferencia', () => {
    renderWithConsent('dark');
    expect(screen.getByRole('button', { name: 'dark' })).toBeInTheDocument();
    expect(document.documentElement.dataset.theme).toBe('dark');
    expect(document.documentElement).toHaveClass('dark');
  });

  test('la preferencia guardada manda sobre el tema de la empresa', () => {
    sessionStorage.setItem('agenda.web.theme', 'light');
    renderWithConsent('dark');
    expect(screen.getByRole('button', { name: 'light' })).toBeInTheDocument();
    expect(document.documentElement.dataset.theme).toBe('light');
  });

  test('alternar el tema persiste la preferencia', async () => {
    renderWithConsent('light');
    await userEvent.click(screen.getByRole('button', { name: 'light' }));
    expect(screen.getByRole('button', { name: 'dark' })).toBeInTheDocument();
    expect(sessionStorage.getItem('agenda.web.theme')).toBe('dark');
  });

  test('sin consentimiento de preferencias se usa el tema de la empresa', () => {
    writeConsent(false);
    sessionStorage.setItem('agenda.web.theme', 'light');
    renderWithConsent('dark');
    expect(screen.getByRole('button', { name: 'dark' })).toBeInTheDocument();
    expect(document.documentElement.dataset.theme).toBe('dark');
  });
});
