import { localSessionStore } from '../auth/sessionStore';
import { createAgendaApi } from './agenda';
import { createAuthGateway } from './auth';
import { createBillingApi } from './billing';
import { createBranchesApi } from './branches';
import { createBrandingApi } from './branding';
import { createCashApi } from './cash';
import { ApiClient, ApiError } from './client';
import { createCustomersApi } from './customers';
import { createConsentsApi } from './consents';
import { createInventoryApi } from './inventory';
import { createImportsApi } from './imports';
import { createMembersApi } from './members';
import { createPackagesApi } from './packages';
import { createPublicAccountsApi } from './publicAccounts';
import { createPurchasesApi } from './purchases';
import { createResourcesApi } from './resources';
import { createSaasApi } from './saas';
import { createSalesApi } from './sales';
import { createServicesApi } from './services';
import { createSummaryApi } from './summary';
import { createTeamApi } from './team';
import { createTransfersApi } from './transfers';

export const sessionRuntime: {
  accessToken: string | null;
  tenantContextId: string | null;
} = {
  accessToken: null,
  tenantContextId: null,
};

export const apiClient = new ApiClient({
  baseUrl: import.meta.env.VITE_API_BASE_URL ?? 'http://127.0.0.1:8000',
  getAccessToken: () => sessionRuntime.accessToken,
  getTenantContextId: () => sessionRuntime.tenantContextId,
});

export const authGateway = createAuthGateway(apiClient);

apiClient.configureRefresh(async () => {
  const refresh = localSessionStore.readRefresh();
  if (!refresh) throw new ApiError(401, 'Sesión expirada.');
  const data = await authGateway.refresh(refresh);
  sessionRuntime.accessToken = data.access;
  if (data.refresh) localSessionStore.writeRefresh(data.refresh);
  return data.access;
});

apiClient.configureUnauthorized(() => {
  window.dispatchEvent(new Event('agenda:session-expired'));
});

export const agendaApi = createAgendaApi(apiClient);
export const billingApi = createBillingApi(apiClient);
export const customersApi = createCustomersApi(apiClient);
export const consentsApi = createConsentsApi(apiClient);
export const resourcesApi = createResourcesApi(apiClient);
export const cashApi = createCashApi(apiClient);
export const packagesApi = createPackagesApi(apiClient);
export const servicesApi = createServicesApi(apiClient);
export const teamApi = createTeamApi(apiClient);
export const summaryApi = createSummaryApi(apiClient);
export const brandingApi = createBrandingApi(apiClient);
export const branchesApi = createBranchesApi(apiClient);
export const inventoryApi = createInventoryApi(apiClient);
export const importsApi = createImportsApi(apiClient);
export const purchasesApi = createPurchasesApi(apiClient);
export const transfersApi = createTransfersApi(apiClient);
export const membersApi = createMembersApi(apiClient);
export const saasApi = createSaasApi(apiClient);
export const salesApi = createSalesApi(apiClient);
export const publicAccountsApi = createPublicAccountsApi(apiClient);
