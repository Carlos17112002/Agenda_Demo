import type { ReactNode } from 'react';
import { Navigate, useLocation } from 'react-router-dom';

import { useAuth } from '../auth/AuthProvider';
import { Skeleton } from '../components/ui/Skeleton';
import { StatusPage } from '../components/ui/StatusPage';
import { firstAllowedPath } from '../lib/permissions';

function FullPageLoading() {
  return (
    <main className="p-8">
      <Skeleton rows={6} />
    </main>
  );
}

export function RequireAuthenticated({ children }: { children: ReactNode }) {
  const { status } = useAuth();
  const location = useLocation();
  if (status === 'loading') return <FullPageLoading />;
  if (status === 'anonymous') {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  }
  if (status === 'saasAdmin') return <Navigate to="/saas" replace />;
  return <>{children}</>;
}

export function RequireReady({ children }: { children: ReactNode }) {
  const { status } = useAuth();
  if (status === 'choosingCompany') return <Navigate to="/empresa" replace />;
  if (status === 'saasAdmin') return <Navigate to="/saas" replace />;
  if (status !== 'ready') return <FullPageLoading />;
  return <>{children}</>;
}

export function RequireSaasAdmin({ children }: { children: ReactNode }) {
  const { status } = useAuth();
  if (status === 'loading') return <FullPageLoading />;
  if (status === 'anonymous') return <Navigate to="/login" replace />;
  if (status !== 'saasAdmin') return <Navigate to="/" replace />;
  return <>{children}</>;
}

export function ForcePasswordChange({ children }: { children: ReactNode }) {
  const { status, bootstrap } = useAuth();
  if (status === 'loading') return <FullPageLoading />;
  if (bootstrap?.user.must_change_password) return <Navigate to="/cambiar-clave" replace />;
  return <>{children}</>;
}

export function RequirePaymentMethod({ children }: { children: ReactNode }) {
  const { status, bootstrap } = useAuth();
  if (status === 'loading') return <FullPageLoading />;
  if (bootstrap?.billing?.requires_payment_method) {
    return <Navigate to="/facturacion" replace />;
  }
  return <>{children}</>;
}

export function RequirePermission({
  permission,
  children,
}: {
  permission: string;
  children: ReactNode;
}) {
  const { can } = useAuth();
  if (!can(permission)) return <Navigate to="/sin-acceso" replace />;
  return <>{children}</>;
}

export function RequireOwner({ children }: { children: ReactNode }) {
  const { status, bootstrap } = useAuth();
  if (status === 'loading') return <FullPageLoading />;
  if (bootstrap?.membership.role !== 'owner') return <Navigate to="/sin-acceso" replace />;
  return <>{children}</>;
}

export function AccessDeniedPage() {
  const { can, hasFeature } = useAuth();
  const target = firstAllowedPath(can, hasFeature);
  return (
    <StatusPage
      kind="forbidden"
      actionTo={target === '/sin-acceso' ? undefined : target}
      actionLabel="Ir a una sección disponible"
      showAction={target !== '/sin-acceso'}
    />
  );
}

export function NotFoundPage() {
  return <StatusPage kind="not-found" />;
}
