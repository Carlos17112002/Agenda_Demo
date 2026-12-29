import type { ApiClient } from './client';
import type { ISODate, ISODateTime, Paginated, UUID } from './types';

/** Plan on offer: a number of prepaid sessions of some services. */
export type SessionPackage = {
  id: UUID;
  company: UUID;
  name: string;
  description: string;
  session_count: number;
  price: string;
  validity_days: number | null;
  services: UUID[];
  service_names: string[];
  active: boolean;
  created_at: ISODateTime;
  updated_at: ISODateTime;
};

export type SessionPackageInput = {
  name: string;
  session_count: number;
  price: string;
  validity_days: number | null;
  services: UUID[];
  active: boolean;
};

/** Plan bought by a customer, with its balance of sessions. */
export type CustomerPackage = {
  id: UUID;
  customer: UUID;
  customer_name: string;
  package: UUID;
  name: string;
  branch: UUID;
  branch_name: string;
  services: UUID[];
  service_names: string[];
  session_count: number;
  sessions_used: number;
  sessions_remaining: number;
  session_value: string;
  price: string;
  expires_on: ISODate | null;
  expired: boolean;
  status: 'active' | 'canceled';
  status_display: string;
  sale: UUID;
  sale_number: string;
  created_at: ISODateTime;
};

export type PaymentMethod = 'cash' | 'card' | 'transfer' | 'other';

export type SellPackageInput = {
  branch: UUID;
  customer: UUID;
  package: UUID;
  method: PaymentMethod;
  reference?: string;
};

export function createPackagesApi(client: ApiClient) {
  async function all<T>(path: string, params: Record<string, string | boolean | undefined>) {
    const results: T[] = [];
    for (let page = 1; ; page += 1) {
      const data = await client.get<Paginated<T>>(path, { ...params, page });
      results.push(...data.results);
      if (!data.next) return results;
    }
  }

  return {
    listAll: (params: { active?: boolean } = {}) =>
      all<SessionPackage>('/api/v1/session-packages/', { ...params, ordering: 'name' }),

    create: (input: SessionPackageInput) =>
      client.post<SessionPackage>('/api/v1/session-packages/', input),

    update: (id: UUID, input: Partial<SessionPackageInput>) =>
      client.patch<SessionPackage>(`/api/v1/session-packages/${id}/`, input),

    listForCustomer: (customer: UUID) =>
      all<CustomerPackage>('/api/v1/customer-packages/', { customer }),

    sell: (input: SellPackageInput) =>
      client.post<CustomerPackage>('/api/v1/customer-packages/', input),

    cancelPurchase: (id: UUID, reason = '') =>
      client.post<CustomerPackage>(
        `/api/v1/customer-packages/${id}/cancel/`, reason ? { reason } : {},
      ),
  };
}

export type PackagesApi = ReturnType<typeof createPackagesApi>;
