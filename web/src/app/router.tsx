import { createBrowserRouter, Outlet, type RouteObject } from 'react-router-dom';

import { CompanyChooserPage } from '../features/companies/CompanyChooserPage';
import { LoginPage } from '../features/auth/LoginPage';
import { ChangePasswordPage } from '../features/auth/ChangePasswordPage';
import { ForgotPasswordPage } from '../features/auth/ForgotPasswordPage';
import { ResetPasswordPage } from '../features/auth/ResetPasswordPage';
import { AgendaPage } from '../features/agenda/AgendaPage';
import { BillingPage } from '../features/billing/BillingPage';
import { BrandingPage } from '../features/branding/BrandingPage';
import { SucursalesPage } from '../features/branches/SucursalesPage';
import { CustomersPage } from '../features/customers/CustomersPage';
import { InventoryPage } from '../features/inventory/InventoryPage';
import { BulkImportPage } from '../features/imports/BulkImportPage';
import { MembersPage } from '../features/members/MembersPage';
import { ServicesPage } from '../features/services/ServicesPage';
import { SummaryPage } from '../features/summary/SummaryPage';
import { CommissionsPage } from '../features/sales/CommissionsPage';
import { CashPage } from '../features/sales/CashPage';
import { ServiceConsentsPage } from '../features/legal/ServiceConsentsPage';
import { SalesPage } from '../features/sales/SalesPage';
import { TeamPage } from '../features/team/TeamPage';
import { AppLayout } from './AppLayout';
import { LegalDocumentPage } from '../features/legal/LegalDocumentPage';
import { PublicPricingPage } from '../features/public/PublicPricingPage';
import { VerifyEmailPage } from '../features/public/VerifyEmailPage';
import { BookingSurveyPage } from '../features/public/BookingSurveyPage';
import { SaasAdminLayout } from '../features/saas/SaasAdminLayout';
import { SaasCompaniesPage } from '../features/saas/SaasCompaniesPage';
import { SaasLegalPage } from '../features/saas/SaasLegalPage';
import { SaasPlansPage } from '../features/saas/SaasPlansPage';
import {
  AccessDeniedPage,
  ForcePasswordChange,
  NotFoundPage,
  RequireAuthenticated,
  RequireOwner,
  RequirePaymentMethod,
  RequirePermission,
  RequireReady,
  RequireSaasAdmin,
} from './guards';
import { HomeRedirect } from './HomeRedirect';
import { RouteErrorPage } from './RouteErrorPage';

export const routeObjects: RouteObject[] = [
  { path: '/precios', element: <PublicPricingPage /> },
  { path: '/legal/terminos', element: <LegalDocumentPage kind="terminos" /> },
  { path: '/legal/privacidad', element: <LegalDocumentPage kind="privacidad" /> },
  { path: '/legal/cookies', element: <LegalDocumentPage kind="cookies" /> },
  { path: '/legal/reembolsos', element: <LegalDocumentPage kind="reembolsos" /> },
  { path: '/verificar', element: <VerifyEmailPage /> },
  { path: '/encuesta/:token', element: <BookingSurveyPage /> },
  { path: '/login', element: <LoginPage /> },
  { path: '/recuperar', element: <ForgotPasswordPage /> },
  { path: '/restablecer', element: <ResetPasswordPage /> },
  {
    path: '/empresa',
    element: (
      <RequireAuthenticated>
        <CompanyChooserPage />
      </RequireAuthenticated>
    ),
  },
  {
    path: '/saas',
    element: (
      <RequireSaasAdmin>
        <SaasAdminLayout />
      </RequireSaasAdmin>
    ),
    children: [
      { index: true, element: <SaasCompaniesPage /> },
      { path: 'planes', element: <SaasPlansPage /> },
      { path: 'legal', element: <SaasLegalPage /> },
    ],
  },
  {
    path: '/cambiar-clave',
    element: (
      <RequireAuthenticated>
        <RequireReady>
          <ChangePasswordPage />
        </RequireReady>
      </RequireAuthenticated>
    ),
  },
  {
    path: '/facturacion',
    element: (
      <RequireAuthenticated>
        <RequireReady>
          <ForcePasswordChange>
            <BillingPage />
          </ForcePasswordChange>
        </RequireReady>
      </RequireAuthenticated>
    ),
  },
  {
    path: '/',
    element: (
      <RequireAuthenticated>
        <RequireReady>
          <ForcePasswordChange>
            <RequirePaymentMethod>
              <AppLayout />
            </RequirePaymentMethod>
          </ForcePasswordChange>
        </RequireReady>
      </RequireAuthenticated>
    ),
    children: [
      { index: true, element: <HomeRedirect /> },
      {
        path: 'agenda',
        element: (
          <RequirePermission permission="bookings.read">
            <AgendaPage />
          </RequirePermission>
        ),
      },
      {
        path: 'clientes',
        element: (
          <RequirePermission permission="customers.read">
            <CustomersPage />
          </RequirePermission>
        ),
      },
      {
        path: 'servicios',
        element: (
          <RequirePermission permission="catalog.read">
            <ServicesPage />
          </RequirePermission>
        ),
      },
      {
        path: 'equipo',
        element: (
          <RequirePermission permission="workforce.read">
            <TeamPage />
          </RequirePermission>
        ),
      },
      {
        path: 'inventario',
        element: (
          <RequirePermission permission="inventory.read">
            <InventoryPage />
          </RequirePermission>
        ),
      },
      {
        path: 'importar',
        element: (
          <RequirePermission permission="imports.write">
            <BulkImportPage />
          </RequirePermission>
        ),
      },
      {
        path: 'sucursales',
        element: (
          <RequireOwner>
            <RequirePermission permission="branches.read">
              <SucursalesPage />
            </RequirePermission>
          </RequireOwner>
        ),
      },
      {
        path: 'resumen',
        element: (
          <RequirePermission permission="reports.read">
            <SummaryPage />
          </RequirePermission>
        ),
      },
      {
        path: 'comisiones',
        element: (
          <RequirePermission permission="commissions.read">
            <CommissionsPage />
          </RequirePermission>
        ),
      },
      {
        path: 'ventas',
        element: (
          <RequirePermission permission="sales.read">
            <SalesPage />
          </RequirePermission>
        ),
      },
      {
        path: 'caja',
        element: (
          <RequirePermission permission="cash.read">
            <CashPage />
          </RequirePermission>
        ),
      },
      {
        path: 'consentimientos',
        element: (
          <RequirePermission permission="customers.read">
            <ServiceConsentsPage />
          </RequirePermission>
        ),
      },
      {
        path: 'usuarios',
        element: (
          <RequirePermission permission="company.manage">
            <MembersPage />
          </RequirePermission>
        ),
      },
      {
        path: 'marca',
        element: (
          <RequirePermission permission="company.manage">
            <BrandingPage />
          </RequirePermission>
        ),
      },
      { path: 'sin-acceso', element: <AccessDeniedPage /> },
    ],
  },
  { path: '*', element: <NotFoundPage /> },
];

export const router = createBrowserRouter([
  {
    path: '/',
    element: <Outlet />,
    errorElement: <RouteErrorPage />,
    children: routeObjects,
  },
]);
