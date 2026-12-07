import type { ApiClient } from './client';
import type { BillingSnapshot } from './types';

export function createBillingApi(client: ApiClient) {
  return {
    snapshot: () => client.get<BillingSnapshot>('/api/v1/billing/payment-method/'),
    checkout: () =>
      client.post<{ checkout_url: string; reference: string }>(
        '/api/v1/billing/payment-method/checkout/',
      ),
    refresh: () =>
      client.post<BillingSnapshot>('/api/v1/billing/payment-method/refresh/'),
    cancel: () =>
      client.post<BillingSnapshot>('/api/v1/billing/payment-method/cancel/'),
    changePlan: (plan: string) =>
      client.post<unknown>('/api/v1/subscription/change-plan/', { plan }),
  };
}
