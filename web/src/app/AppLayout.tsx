import { useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';

import { ApiError } from '../api/client';
import { useAuth } from '../auth/AuthProvider';
import { Button } from '../components/ui/Button';
import { Dialog } from '../components/ui/Dialog';
import { ErrorBanner } from '../components/ui/ErrorBanner';
import { useConsent } from '../consent/ConsentProvider';
import { GettingStartedGuide } from '../features/onboarding/GettingStartedGuide';
import { MOBILE_APP_URL, MOBILE_IOS_URL } from '../lib/mobileApp';
import { firstAllowedPath, NAV_ITEMS, visibleNav } from '../lib/permissions';
import { useOnlineStatus } from '../lib/useOnlineStatus';
import { useTheme } from '../theme/ThemeProvider';

const linkClass = ({ isActive }: { isActive: boolean }) =>
  `block whitespace-nowrap rounded-control px-3 py-2 text-sm transition ${
    isActive
      ? 'bg-brand-soft font-semibold text-ink shadow-[inset_2px_0_0_0_var(--brand-primary)]'
      : 'font-medium text-muted hover:bg-surface hover:text-ink'
  }`;

export function AppLayout() {
  const {
    company,
    companies,
    user,
    can,
    hasFeature,
    bootstrap,
    logout,
    selectCompany,
    refreshBootstrap,
  } = useAuth();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const location = useLocation();
  const online = useOnlineStatus();
  const { mode, toggleMode } = useTheme();
  const { openPreferences } = useConsent();
  const [refreshing, setRefreshing] = useState(false);
  const [switching, setSwitching] = useState(false);
  const [mobileDownloadOpen, setMobileDownloadOpen] = useState(false);
  const [layoutError, setLayoutError] = useState<string | null>(null);
  const isOwner = bootstrap?.membership.role === 'owner';
  const nav = visibleNav(can, hasFeature, NAV_ITEMS, isOwner);
  const homePath = firstAllowedPath(can, hasFeature, isOwner);

  async function reload() {
    setRefreshing(true);
    setLayoutError(null);
    try {
      await refreshBootstrap();
      await queryClient.invalidateQueries();
    } catch (error) {
      setLayoutError(error instanceof ApiError ? error.message : 'No se pudo actualizar el panel.');
    } finally {
      setRefreshing(false);
    }
  }

  async function switchCompany(companyId: string) {
    const target = companies.find((item) => item.id === companyId);
    if (!target) return;
    setSwitching(true);
    setLayoutError(null);
    try {
      await selectCompany(target);
      navigate('/agenda', { replace: true });
    } catch (error) {
      setLayoutError(
        error instanceof ApiError ? error.message : 'No se pudo cambiar de empresa.',
      );
    } finally {
      setSwitching(false);
    }
  }

  async function signOut() {
    await logout();
    navigate('/login', { replace: true });
  }

  return (
    <div className="app-shell min-h-screen md:flex">
      <aside className="flex flex-col border-b border-line/80 bg-panel/95 backdrop-blur md:sticky md:top-0 md:h-screen md:w-64 md:shrink-0 md:border-b-0 md:border-r">
        <div className="border-b border-line/70 px-5 py-5">
          <p className="flex items-center gap-2 text-[10px] font-bold uppercase tracking-[0.2em] text-muted">
            <span className="h-1 w-5 rounded-full bg-brand" aria-hidden="true" />
            AGENDA
          </p>
          <div className="mt-3 flex items-center gap-3">
            {company?.logo_url ? (
              <img
                src={company.logo_url}
                alt=""
                className="h-10 w-10 rounded-control border border-line object-contain p-1"
              />
            ) : (
              <span className="grid h-10 w-10 place-items-center rounded-control bg-brand text-base font-extrabold text-brand-fg">
                {(company?.display_name || company?.name || 'A').slice(0, 1)}
              </span>
            )}
            <p className="min-w-0 truncate text-base font-bold tracking-tight text-ink">
              {company?.display_name || company?.name}
            </p>
          </div>
        </div>
        <nav
          aria-label="Secciones"
          className="flex gap-1 overflow-x-auto p-3 md:flex-1 md:flex-col md:space-y-1 md:overflow-y-auto"
        >
          <p className="hidden px-3 pb-2 text-[10px] font-bold uppercase tracking-[0.18em] text-muted md:block">
            Secciones
          </p>
          {nav.map((item) => (
            <NavLink key={item.path} to={item.path} className={linkClass}>
              {item.label}
            </NavLink>
          ))}
        </nav>
        <div className="border-t border-line/70 p-3">
          <div className="flex items-center gap-2.5 rounded-control bg-surface/60 p-2.5">
            <span className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-brand-soft text-xs font-bold text-brand">
              {(user?.email || '?').slice(0, 1).toUpperCase()}
            </span>
            <div className="min-w-0 text-xs text-muted">
              <p className="truncate font-medium text-ink" title={user?.email}>
                {user?.email}
              </p>
              <p>{bootstrap?.membership.role_display}</p>
            </div>
          </div>
          <NavLink
            to="/cambiar-clave"
            className="mt-2 inline-block px-1 text-xs font-semibold text-brand hover:underline"
          >
            Cambiar contraseña
          </NavLink>
          {can('subscription.read') ? (
            <NavLink
              to="/facturacion"
              className="mt-1 block px-1 text-xs font-semibold text-brand hover:underline"
            >
              Facturación
            </NavLink>
          ) : null}
          <button
            type="button"
            onClick={() => setMobileDownloadOpen(true)}
            className="mt-1 block px-1 text-left text-xs font-semibold text-brand hover:underline"
          >
            Descargar app
          </button>
          <NavLink
            to="/legal/terminos"
            className="mt-1 block px-1 text-xs font-semibold text-brand hover:underline"
          >
            Términos y privacidad
          </NavLink>
          <button
            type="button"
            onClick={openPreferences}
            className="mt-1 block px-1 text-left text-xs font-semibold text-brand hover:underline"
          >
            Preferencias de cookies
          </button>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 border-b border-line/70 bg-panel/85 px-4 py-3 backdrop-blur-md">
          <div className="mx-auto flex w-full max-w-[1240px] flex-wrap items-center gap-3">
            <p className="font-bold tracking-tight text-ink md:hidden">AGENDA</p>
            {companies.length > 1 ? (
              <label
                htmlFor="company-switcher"
                className="flex items-center gap-2 text-[11px] font-bold uppercase tracking-[0.12em] text-muted"
              >
                Empresa
                <select
                  id="company-switcher"
                  value={company?.id ?? ''}
                  disabled={switching}
                  onChange={(event) => void switchCompany(event.target.value)}
                  className="rounded-control border border-line bg-panel px-2.5 py-1.5 text-sm font-medium text-ink transition focus:border-brand focus:outline-none focus:ring-2 focus:ring-brand/25"
                >
                  {companies.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.display_name || item.name}
                    </option>
                  ))}
                </select>
              </label>
            ) : null}
            <div className="ml-auto flex flex-wrap items-center gap-2">
              <Button
                variant="secondary"
                onClick={() => void reload()}
                loading={refreshing}
                loadingLabel="Actualizando…"
              >
                Actualizar
              </Button>
              <Button variant="ghost" onClick={toggleMode}>
                {mode === 'dark' ? 'Tema claro' : 'Tema oscuro'}
              </Button>
              <Button variant="ghost" onClick={() => void signOut()}>
                Salir
              </Button>
            </div>
          </div>

          {!online ? (
            <div className="mx-auto mt-3 w-full max-w-[1240px]">
              <ErrorBanner
                message="Sin conexión con el servidor."
                onRetry={() => void queryClient.refetchQueries({ type: 'active' })}
              />
            </div>
          ) : null}
          {layoutError ? (
            <div className="mx-auto mt-3 w-full max-w-[1240px]">
              <ErrorBanner message={layoutError} />
            </div>
          ) : null}
        </header>

        <main className="mx-auto w-full min-w-0 max-w-[1240px] flex-1 p-4 lg:p-8">
          {bootstrap?.billing?.subscription_status === 'past_due' ? (
            <div className="mb-4 border-b border-warning bg-warning-soft px-4 py-2 text-center text-sm text-warning">
              Tu suscripción tiene un pago pendiente. Tienes 7 días de gracia;{' '}
              <NavLink className="font-semibold underline" to="/facturacion">
                revisa tu método de pago
              </NavLink>
              .
            </div>
          ) : null}
          {company && bootstrap?.membership.role === 'owner' && location.pathname === homePath ? (
            <GettingStartedGuide
              companyId={company.id}
              company={company}
              branches={bootstrap.branches}
              access={{
                branches: hasFeature('branches') && can('branches.manage'),
                services: hasFeature('catalog') && can('catalog.write'),
                workforce: hasFeature('workforce') && can('workforce.write'),
                bookings: hasFeature('bookings') && can('bookings.read'),
              }}
            />
          ) : null}
          <Outlet />
        </main>
      </div>
      <Dialog
        open={mobileDownloadOpen}
        onOpenChange={setMobileDownloadOpen}
        title="Descarga la app de AGENDA"
        description="Elige la versión para tu dispositivo."
      >
        <div className="grid gap-3 sm:grid-cols-2">
          <a
            href={MOBILE_APP_URL}
            target="_blank"
            rel="noopener noreferrer"
            className="rounded-control border border-line bg-surface p-4 transition hover:border-brand hover:shadow-raised focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand"
          >
            <span className="block font-semibold text-ink">Android</span>
            <span className="mt-1 block text-sm text-muted">Descargar APK</span>
          </a>
          {MOBILE_IOS_URL ? (
            <a
              href={MOBILE_IOS_URL}
              target="_blank"
              rel="noopener noreferrer"
              className="rounded-control border border-line bg-surface p-4 transition hover:border-brand hover:shadow-raised focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand"
            >
              <span className="block font-semibold text-ink">iPhone y iPad</span>
              <span className="mt-1 block text-sm text-muted">Ver en App Store</span>
            </a>
          ) : (
            <div
              aria-disabled="true"
              className="rounded-control border border-line bg-surface/60 p-4"
            >
              <span className="block font-semibold text-ink">iPhone y iPad</span>
              <span className="mt-1 block text-sm text-muted">Próximamente en App Store</span>
            </div>
          )}
        </div>
      </Dialog>
    </div>
  );
}
