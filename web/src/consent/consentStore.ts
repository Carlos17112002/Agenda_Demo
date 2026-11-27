// Claves opcionales registradas: 'agenda.web.theme'. Al agregar otra clave
// opcional, incluirla aquí y en clearOptionalData().
export const CONSENT_KEY = 'agenda.consent.v1';
export const CONSENT_VERSION = '1.0';
export const THEME_KEY = 'agenda.web.theme';

export type ConsentRecord = {
  version: string;
  preferences: { necessary: true; preferences: boolean };
  updated_at: string;
};

function isValid(value: unknown): value is ConsentRecord {
  if (typeof value !== 'object' || value === null) return false;
  const record = value as Record<string, unknown>;
  const preferences = record.preferences as Record<string, unknown> | undefined;
  return (
    record.version === CONSENT_VERSION &&
    typeof record.updated_at === 'string' &&
    typeof preferences === 'object' &&
    preferences !== null &&
    preferences.necessary === true &&
    typeof preferences.preferences === 'boolean'
  );
}

export function readConsent(): ConsentRecord | null {
  const raw = localStorage.getItem(CONSENT_KEY);
  if (!raw) return null;
  try {
    const parsed: unknown = JSON.parse(raw);
    return isValid(parsed) ? parsed : null;
  } catch {
    return null;
  }
}

export function writeConsent(preferences: boolean): ConsentRecord {
  const record: ConsentRecord = {
    version: CONSENT_VERSION,
    preferences: { necessary: true, preferences },
    updated_at: new Date().toISOString(),
  };
  localStorage.setItem(CONSENT_KEY, JSON.stringify(record));
  return record;
}

export function preferencesAllowed(): boolean {
  return readConsent()?.preferences.preferences === true;
}

export function clearOptionalData(): void {
  sessionStorage.removeItem(THEME_KEY);
}
