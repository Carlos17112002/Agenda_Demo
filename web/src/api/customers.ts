import type { ApiClient } from './client';
import type { ISODateTime, Paginated, UUID } from './types';

export type Customer = {
  id: UUID;
  company: UUID;
  first_name: string;
  last_name: string;
  display_name: string;
  email: string;
  phone: string;
  document_id: string;
  birth_date?: string | null;
  address?: string;
  tags?: string[];
  preferred_worker?: UUID | null;
  preferred_worker_name?: string;
  notes: string;
  active: boolean;
  created_at: ISODateTime;
  updated_at: ISODateTime;
};

export type CustomerInput = {
  first_name: string;
  last_name?: string;
  email?: string;
  phone?: string;
  document_id?: string;
  birth_date?: string | null;
  address?: string;
  tags?: string[];
  preferred_worker?: UUID | null;
  notes?: string;
  active?: boolean;
};

export type CustomerMedicalRecord = {
  id: UUID | null;
  allergies: string;
  relevant_history: string;
  notes: string;
  consented: boolean;
  consent_version: string;
  consented_at: ISODateTime | null;
  updated_at: ISODateTime | null;
};

export type CustomerMedicalRecordInput = {
  allergies?: string;
  relevant_history?: string;
  notes?: string;
  consent_given: boolean;
};

export type CustomerHistoryEvent = {
  id: UUID;
  kind: 'booking' | 'sale';
  occurred_at: ISODateTime;
  title: string;
  branch: UUID;
  branch_name: string;
  status: string;
  status_display: string;
  detail: string;
  amount: string;
};

/** Totals of every visible booking; past bookings left open count as visits. */
export type CustomerBookingSummary = {
  visits: number;
  no_shows: number;
  canceled: number;
  last_visit_at: ISODateTime | null;
};

export type CustomerHistory = {
  events: CustomerHistoryEvent[];
  count: number;
  /** Null when the member cannot read bookings. */
  booking_summary?: CustomerBookingSummary | null;
};

/** Customer who used to book and has not returned. */
export type WinBackCustomer = {
  id: UUID;
  first_name: string;
  display_name: string;
  phone: string;
  last_booking_at: ISODateTime;
  last_service_name: string;
  win_back_contacted_at: ISODateTime | null;
};

/** Customer with a birthday soon; the year of birth is never sent. */
export type BirthdayCustomer = {
  id: UUID;
  first_name: string;
  display_name: string;
  phone: string;
  /** Day of the next birthday, YYYY-MM-DD. */
  birthday: string;
  greeted_at: ISODateTime | null;
};

/** Customer with several visits in the period. */
export type FrequentCustomer = {
  id: UUID;
  display_name: string;
  phone: string;
  visits: number;
  last_booking_at: ISODateTime;
  last_service_name: string;
};

export type BirthdayParams = { days: number; page?: number };

export type FrequentParams = { days: number; page?: number };

export type WinBackParams = { days: number; page?: number };

export type CustomerListParams = {
  search?: string;
  tag?: string;
  active?: boolean;
  page?: number;
  ordering?: string;
};

export function createCustomersApi(client: ApiClient) {
  return {
    list: (params: CustomerListParams = {}) =>
      client.get<Paginated<Customer>>('/api/v1/customers/', { ...params }),

    get: (id: UUID) => client.get<Customer>(`/api/v1/customers/${id}/`),

    frequent: (params: FrequentParams) =>
      client.get<Paginated<FrequentCustomer>>('/api/v1/customers/frequent/', { ...params }),

    birthdays: (params: BirthdayParams) =>
      client.get<Paginated<BirthdayCustomer>>('/api/v1/customers/birthdays/', { ...params }),

    markBirthdayGreeting: (id: UUID) =>
      client.post<{ greeted_at: ISODateTime }>(`/api/v1/customers/${id}/birthday-greeting/`, {}),

    winBack: (params: WinBackParams) =>
      client.get<Paginated<WinBackCustomer>>('/api/v1/customers/win-back/', { ...params }),

    markWinBackContact: (id: UUID) =>
      client.post<{ win_back_contacted_at: ISODateTime }>(
        `/api/v1/customers/${id}/win-back-contact/`,
        {},
      ),

    create: (input: CustomerInput) =>
      client.post<Customer>('/api/v1/customers/', input),

    update: (id: UUID, input: Partial<CustomerInput>) =>
      client.patch<Customer>(`/api/v1/customers/${id}/`, input),

    history: (id: UUID) =>
      client.get<CustomerHistory>(
        `/api/v1/customers/${id}/history/`,
      ),

    medicalRecord: (id: UUID) =>
      client.get<CustomerMedicalRecord>(`/api/v1/customers/${id}/medical-record/`),

    saveMedicalRecord: (id: UUID, input: CustomerMedicalRecordInput) =>
      client.put<CustomerMedicalRecord>(`/api/v1/customers/${id}/medical-record/`, input),

    setActive: (id: UUID, active: boolean) =>
      client.patch<Customer>(`/api/v1/customers/${id}/`, { active }),
  };
}

export type CustomersApi = ReturnType<typeof createCustomersApi>;
