import type { ApiClient } from './client';
import type {
  Paginated,
  SaasCompany,
  SaasCompanyCreateInput,
  SaasCompanyCreateResult,
  SaasLegalProfile,
  SaasPlan,
  SaasPlanInput,
} from './types';

export function createSaasApi(client: ApiClient) {
  return {
    companies: () => client.get<Paginated<SaasCompany>>('/api/v1/saas/companies/', { page_size: 50 }),
    plans: () => client.get<Paginated<SaasPlan>>('/api/v1/saas/plans/', { page_size: 100 }),
    createCompany: (input: SaasCompanyCreateInput) =>
      client.post<SaasCompanyCreateResult>('/api/v1/saas/companies/', input),
    getLegal: () => client.get<SaasLegalProfile>('/api/v1/saas/legal/'),
    updateLegal: (input: Partial<SaasLegalProfile>) =>
      client.patch<SaasLegalProfile>('/api/v1/saas/legal/', input),
    createPlan: (input: SaasPlanInput) =>
      client.post<SaasPlan>('/api/v1/saas/plans/', input),
    updatePlan: (id: string, input: SaasPlanInput) =>
      client.patch<SaasPlan>(`/api/v1/saas/plans/${id}/`, input),
    changeStatus: (id: string, status: 'active' | 'suspended') =>
      client.post<SaasCompany>(`/api/v1/saas/companies/${id}/change-status/`, { status }),
    changePlan: (subscriptionId: string, planId: string) =>
      client.post<unknown>(`/api/v1/saas/subscriptions/${subscriptionId}/change-plan/`, {
        plan: planId,
      }),
    updateBilling: (
      id: string,
      input: { billing_exempt: boolean; billing_exempt_reason?: string },
    ) => client.patch<SaasCompany>(`/api/v1/saas/companies/${id}/billing/`, input),
  };
}
