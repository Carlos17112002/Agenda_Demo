import type { ApiClient } from './client';
import type { UUID } from './types';

export type ServiceConsentTemplate = {
  id: UUID;
  service: UUID;
  name: string;
  version: string;
  content: string;
  active: boolean;
  created_at: string;
  updated_at: string;
};

export type ServiceConsentTemplateInput = Omit<
  ServiceConsentTemplate,
  'id' | 'created_at' | 'updated_at'
>;

export type ServiceConsentAcceptance = {
  id: UUID;
  template: UUID;
  booking: UUID;
  customer: UUID;
  customer_name: string;
  service_name: string;
  version: string;
  content_snapshot: string;
  accepted_at: string;
  ip_address: string | null;
};

export function createConsentsApi(client: ApiClient) {
  return {
    templates: (service?: UUID) =>
      client.get<{ results: ServiceConsentTemplate[] }>('/api/v1/service-consent-templates/', {
        page_size: 100, ...(service ? { service } : {}),
      }),
    createTemplate: (input: ServiceConsentTemplateInput) =>
      client.post<ServiceConsentTemplate>('/api/v1/service-consent-templates/', input),
    updateTemplate: (id: UUID, input: Partial<ServiceConsentTemplateInput>) =>
      client.patch<ServiceConsentTemplate>(`/api/v1/service-consent-templates/${id}/`, input),
    acceptances: () =>
      client.get<{ results: ServiceConsentAcceptance[] }>(
        '/api/v1/service-consent-acceptances/', { page_size: 100 },
      ),
  };
}
