import {
  createContext, useCallback, useContext, useMemo, useState, type ReactNode,
} from 'react';

import { CookieBanner } from './CookieBanner';
import { CookiePreferencesDialog } from './CookiePreferencesDialog';
import {
  clearOptionalData, readConsent, writeConsent, type ConsentRecord,
} from './consentStore';

type ConsentContextValue = {
  consent: ConsentRecord | null;
  preferencesAllowed: boolean;
  bannerOpen: boolean;
  preferencesOpen: boolean;
  acceptAll(): void;
  rejectOptional(): void;
  savePreferences(preferences: boolean): void;
  openPreferences(): void;
  closePreferences(): void;
};

const ConsentContext = createContext<ConsentContextValue | null>(null);

export function ConsentProvider({ children }: { children: ReactNode }) {
  const [consent, setConsent] = useState<ConsentRecord | null>(readConsent);
  const [bannerOpen, setBannerOpen] = useState(() => readConsent() === null);
  const [preferencesOpen, setPreferencesOpen] = useState(false);

  const apply = useCallback((preferences: boolean) => {
    if (!preferences) clearOptionalData();
    const record = writeConsent(preferences);
    setConsent(record);
    setBannerOpen(false);
    setPreferencesOpen(false);
  }, []);

  const value = useMemo<ConsentContextValue>(() => ({
    consent,
    preferencesAllowed: consent?.preferences.preferences === true,
    bannerOpen,
    preferencesOpen,
    acceptAll: () => apply(true),
    rejectOptional: () => apply(false),
    savePreferences: apply,
    openPreferences: () => setPreferencesOpen(true),
    closePreferences: () => setPreferencesOpen(false),
  }), [apply, bannerOpen, consent, preferencesOpen]);

  return (
    <ConsentContext.Provider value={value}>
      {children}
      {bannerOpen ? (
        <CookieBanner
          onAcceptAll={value.acceptAll}
          onRejectOptional={value.rejectOptional}
          onOpenPreferences={value.openPreferences}
        />
      ) : null}
      <CookiePreferencesDialog />
    </ConsentContext.Provider>
  );
}

export function useConsent(): ConsentContextValue {
  const value = useContext(ConsentContext);
  if (!value) throw new Error('useConsent debe usarse dentro de ConsentProvider.');
  return value;
}
