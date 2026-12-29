import type { ApiClient } from './client';
import type {
  Paginated, PublicLegal, PublicPlan, RegisterCompanyInput, RegisterCompanyResponse,
  VerifyEmailResponse,
} from './types';

export function createPublicAccountsApi(client: ApiClient) {
  return {
    plans: () => client.request<Paginated<PublicPlan>>('/api/v1/plans/', { auth: false }),
    legal: () => client.request<PublicLegal>('/api/v1/public/legal/', { auth: false }),
    registerCompany: (input: RegisterCompanyInput) =>
      client.request<RegisterCompanyResponse>('/api/v1/auth/register-company/', {
        method: 'POST', body: input, auth: false,
      }),
    verifyEmail: (token: string) =>
      client.request<VerifyEmailResponse>('/api/v1/auth/verify-email/', {
        method: 'POST', body: { token }, auth: false,
      }),
    requestPasswordReset: (email: string) =>
      client.request<{ detail: string }>('/api/v1/auth/password-reset/', {
        method: 'POST', body: { email }, auth: false,
      }),
    confirmPasswordReset: (token: string, newPassword: string) =>
      client.request<{ detail: string }>('/api/v1/auth/password-reset/confirm/', {
        method: 'POST', body: { token, new_password: newPassword }, auth: false,
      }),
    resendVerification: (email: string) =>
      client.request<{ detail: string }>('/api/v1/auth/resend-verification/', {
        method: 'POST', body: { email }, auth: false,
      }),
  };
}
