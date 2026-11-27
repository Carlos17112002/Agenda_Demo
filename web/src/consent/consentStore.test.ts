import { beforeEach, describe, expect, it } from 'vitest';

import {
  CONSENT_KEY, clearOptionalData, preferencesAllowed, readConsent, writeConsent,
} from './consentStore';

beforeEach(() => {
  localStorage.clear();
  sessionStorage.clear();
});

describe('consentStore', () => {
  it('returns null when there is no valid record', () => {
    expect(readConsent()).toBeNull();
    expect(preferencesAllowed()).toBe(false);
    localStorage.setItem(CONSENT_KEY, JSON.stringify({ version: '0.9' }));
    expect(readConsent()).toBeNull();
  });

  it('stores the decision with version and timestamp', () => {
    const record = writeConsent(true);
    expect(record.version).toBe('1.0');
    expect(record.preferences.preferences).toBe(true);
    expect(readConsent()?.preferences.preferences).toBe(true);
    expect(preferencesAllowed()).toBe(true);
  });

  it('clears optional data when preferences are revoked', () => {
    sessionStorage.setItem('agenda.web.theme', 'dark');
    clearOptionalData();
    expect(sessionStorage.getItem('agenda.web.theme')).toBeNull();
  });
});
