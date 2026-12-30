import type { ApiClient } from './client';
import type { ISODate, ISODateTime, Paginated, UUID } from './types';

export type BookingStatus = 'scheduled' | 'confirmed' | 'completed' | 'canceled' | 'no_show';

export type Booking = {
  id: UUID;
  company: UUID;
  branch: UUID;
  branch_name: string;
  customer: UUID;
  customer_name: string;
  customer_email: string;
  /** Missing while an older API is still running. */
  customer_phone?: string;
  service: UUID;
  service_name: string;
  worker: UUID;
  worker_name: string;
  start_at: ISODateTime;
  end_at: ISODateTime;
  duration_minutes: number;
  price: string;
  status: BookingStatus;
  status_display: string;
  source: string;
  source_display: string;
  notes: string;
  public_code: string;
  canceled_at: ISODateTime | null;
  canceled_reason: string;
  recurrence_series: UUID | null;
  recurrence_index: number | null;
  recurrence_count: number | null;
  recurrence_interval_weeks: number | null;
  customer_package: UUID | null;
  customer_package_name: string | null;
  created_at: ISODateTime;
  updated_at: ISODateTime;
};

export type BookingListParams = {
  branch?: UUID;
  worker?: UUID;
  service?: UUID;
  customer?: UUID;
  status?: BookingStatus;
  date?: ISODate;
  date_from?: ISODate;
  date_to?: ISODate;
  page?: number;
  ordering?: string;
};

export type BookingCreateInput = {
  branch: UUID;
  customer: UUID;
  service: UUID;
  worker: UUID;
  start_at: ISODateTime;
  notes?: string;
  customer_package?: UUID;
};

export type RecurringBookingCreateInput = BookingCreateInput & {
  interval_weeks: number;
  occurrence_count: number;
};

export type BookingSeriesResult = {
  id: UUID;
  status: 'active' | 'canceled';
  interval_weeks: number;
  occurrence_count: number;
  bookings: Booking[];
};

export type CancelBookingSeriesResult = {
  canceled_count: number;
  bookings: Booking[];
};

/** Plan of a customer that can cover a booking. */
export type PackageOption = {
  id: UUID;
  name: string;
  session_count: number;
  sessions_remaining: number;
  expires_on: ISODate | null;
};

export type PaymentMethod = 'cash' | 'card' | 'transfer' | 'other';

export type BookingPayment = {
  id: UUID;
  method: PaymentMethod;
  method_display: string;
  amount: string;
  reference: string;
  created_at: ISODateTime;
};

/** What the customer paid for a booking and what is still owed. */
export type BookingPayments = {
  sale_number: string | null;
  /** The business kept the deposit of a booking that did not happen. */
  kept: boolean;
  total: string;
  paid: string;
  balance: string;
  payments: BookingPayment[];
};

export type BookingPaymentInput = {
  method: PaymentMethod;
  amount: string;
  reference?: string;
};

export type BookingTip = {
  id: UUID;
  worker: UUID;
  worker_name: string;
  method: PaymentMethod;
  method_display: string;
  amount: string;
  received_at: ISODateTime;
  /** Already handed over to the worker by the business. */
  delivered: boolean;
};

export type PackageOptionParams = {
  customer: UUID;
  service: UUID;
  date: ISODate;
};

export type AvailabilityParams = {
  branch: UUID;
  service: UUID;
  worker: UUID;
  date: ISODate;
};

export type AvailabilitySlot = {
  start_at: ISODateTime;
  end_at: ISODateTime;
  label: string;
};

export type Availability = {
  date: ISODate;
  timezone: string;
  slots: AvailabilitySlot[];
};

export type RescheduleInput = {
  start_at: ISODateTime;
  worker?: UUID;
  reason?: string;
};

export type BookingAction = 'confirm' | 'cancel' | 'complete' | 'no-show';
export type BookingSurveyLink = {
  token: UUID;
  url: string;
  expires_at: ISODateTime;
  submitted: boolean;
  rating: number | null;
  comment: string;
};

export function createAgendaApi(client: ApiClient) {
  return {
    listBookings: (params: BookingListParams = {}) =>
      client.get<Paginated<Booking>>('/api/v1/bookings/', { ...params }),

    availability: (params: AvailabilityParams) =>
      client.get<Availability>('/api/v1/bookings/availability/', { ...params }),

    createBooking: (input: BookingCreateInput) =>
      client.post<Booking>('/api/v1/bookings/', input),

    createRecurringBooking: (input: RecurringBookingCreateInput) =>
      client.post<BookingSeriesResult>('/api/v1/bookings/recurring/', input),

    cancelBookingSeries: (id: UUID, reason = '') =>
      client.post<CancelBookingSeriesResult>(
        `/api/v1/bookings/${id}/cancel-series/`, reason ? { reason } : {},
      ),

    rescheduleBooking: (id: UUID, input: RescheduleInput) =>
      client.post<Booking>(`/api/v1/bookings/${id}/reschedule/`, input),

    transitionBooking: (id: UUID, action: BookingAction, reason = '') =>
      client.post<Booking>(`/api/v1/bookings/${id}/${action}/`, reason ? { reason } : {}),

    bookingSurvey: (id: UUID) =>
      client.get<BookingSurveyLink>(`/api/v1/bookings/${id}/survey/`),

    packageOptions: (params: PackageOptionParams) =>
      client.get<PackageOption[]>('/api/v1/bookings/package-options/', { ...params }),

    setBookingPackage: (id: UUID, customerPackage: UUID | null) =>
      client.post<Booking>(`/api/v1/bookings/${id}/package/`, {
        customer_package: customerPackage,
      }),

    bookingPayments: (id: UUID) =>
      client.get<BookingPayments>(`/api/v1/bookings/${id}/payments/`),

    recordBookingPayment: (id: UUID, input: BookingPaymentInput) =>
      client.post<BookingPayments>(`/api/v1/bookings/${id}/payments/`, input),

    undoBookingPayment: (id: UUID, paymentId: UUID) =>
      client.post<BookingPayments>(`/api/v1/bookings/${id}/payments/${paymentId}/undo/`, {}),

    keepBookingDeposit: (id: UUID) =>
      client.post<BookingPayments>(`/api/v1/bookings/${id}/payments/keep/`, {}),

    bookingTips: (id: UUID) => client.get<BookingTip[]>(`/api/v1/bookings/${id}/tips/`),

    recordBookingTip: (id: UUID, input: { method: PaymentMethod; amount: string }) =>
      client.post<BookingTip[]>(`/api/v1/bookings/${id}/tips/`, input),

    undoBookingTip: (id: UUID, tipId: UUID) =>
      client.post<BookingTip[]>(`/api/v1/bookings/${id}/tips/${tipId}/undo/`, {}),

    updateNotes: (id: UUID, notes: string) =>
      client.patch<Booking>(`/api/v1/bookings/${id}/`, { notes }),
  };
}

export type AgendaApi = ReturnType<typeof createAgendaApi>;
