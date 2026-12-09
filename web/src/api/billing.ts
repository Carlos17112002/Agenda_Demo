import type { ApiClient } from './client';
import type {
  BillingAddonsResponse, BillingInvoice, BillingSnapshot, Paginated,
} from './types';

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
    addons: () => client.get<BillingAddonsResponse>('/api/v1/billing/add-ons/'),
    purchaseAddon: (addon: 'branches' | 'workers', quantity: number) =>
      client.post<{
        checkout_id: string;
        checkout_url: string;
        addon: string;
        quantity: number;
        prorated_amount: string;
        recurring_addition: string;
        currency: string;
        period_end: string;
      }>('/api/v1/billing/add-ons/purchase/', { addon, quantity }),
    cancelAddon: (addon: 'branches' | 'workers', quantity: number) =>
      client.post<unknown>('/api/v1/billing/add-ons/cancel/', { addon, quantity }),
    invoices: () => client.get<Paginated<BillingInvoice>>('/api/v1/subscription/invoices/'),
    downloadInvoice: (invoiceId: string) =>
      client.download(`/api/v1/subscription/invoices/${invoiceId}/pdf/`),
  };
}
