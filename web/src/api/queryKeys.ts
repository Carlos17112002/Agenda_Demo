import type { AvailabilityParams, BookingListParams, PackageOptionParams } from './agenda';
import type { CashHistoryParams } from './cash';
import type { BirthdayParams, CustomerListParams, FrequentParams, WinBackParams } from './customers';
import type {
  AssetListParams, BatchListParams, DocumentListParams, ProductListParams,
  SerialListParams, StockListParams,
} from './inventory';
import type { PurchaseListParams } from './purchases';
import type { ServiceListParams } from './services';
import type { TransferListParams } from './transfers';
import type { SummaryParams } from './summary';
import type { UUID } from './types';

const list = (name: string, companyId: UUID, params: object) => [name, companyId, params] as const;

export const queryKeys = {
  publicPlans: () => ['public-plans'] as const,
  publicLegal: () => ['public-legal'] as const,
  saasLegal: () => ['saas-legal'] as const,
  bookings: (companyId: UUID, params: BookingListParams) => list('bookings', companyId, params),
  bookingPayments: (companyId: UUID, bookingId: UUID) =>
    ['booking-payments', companyId, bookingId] as const,
  bookingTips: (companyId: UUID, bookingId: UUID) =>
    ['booking-tips', companyId, bookingId] as const,
  tipsSummary: (companyId: UUID, params: object) => list('tips-summary', companyId, params),
  availability: (companyId: UUID, params: AvailabilityParams) =>
    list('availability', companyId, params),
  customers: (companyId: UUID, params: CustomerListParams) => list('customers', companyId, params),
  frequentCustomers: (companyId: UUID, params: FrequentParams) =>
    list('frequent-customers', companyId, params),
  // Under "customers" so that editing a customer refreshes the list.
  birthdays: (companyId: UUID, params: BirthdayParams) =>
    ['customers', companyId, 'birthdays', params] as const,
  winBack: (companyId: UUID, params: WinBackParams) => list('win-back', companyId, params),
  customer: (companyId: UUID, customerId: UUID) =>
    ['customers', companyId, 'detail', customerId] as const,
  customerHistory: (companyId: UUID, customerId: UUID) =>
    ['customer-history', companyId, customerId] as const,
  customerMedicalRecord: (companyId: UUID, customerId: UUID) =>
    ['customer-medical-record', companyId, customerId] as const,
  services: (companyId: UUID, params: ServiceListParams) => list('services', companyId, params),
  resources: (companyId: UUID) => ['resources', companyId] as const,
  sessionPackages: (companyId: UUID) => ['session-packages', companyId] as const,
  customerPackages: (companyId: UUID, customerId: UUID) =>
    ['customer-packages', companyId, customerId] as const,
  packageOptions: (companyId: UUID, params: PackageOptionParams) =>
    list('package-options', companyId, params),
  workers: (companyId: UUID, params: object) => list('workers', companyId, params),
  workingHours: (companyId: UUID, workerId: UUID) =>
    ['working-hours', companyId, workerId] as const,
  branchWorkingHours: (companyId: UUID, branchId: UUID) =>
    ['branch-working-hours', companyId, branchId] as const,
  breaks: (companyId: UUID, workerId: UUID) => ['breaks', companyId, workerId] as const,
  timeOff: (companyId: UUID, workerId: UUID) => ['time-off', companyId, workerId] as const,
  blockedSlots: (companyId: UUID, workerId: UUID) =>
    ['blocked-slots', companyId, workerId] as const,
  branchClosures: (companyId: UUID) => ['branch-closures', companyId] as const,
  salesSummary: (companyId: UUID, params: SummaryParams) =>
    list('sales-summary', companyId, params),
  cashSummary: (companyId: UUID, params: SummaryParams) => list('cash-summary', companyId, params),
  cashSessions: (companyId: UUID) => ['cash-sessions', companyId] as const,
  openCashSessions: (companyId: UUID) => ['cash-sessions', companyId, 'open'] as const,
  cashHistory: (companyId: UUID, params: CashHistoryParams) =>
    ['cash-sessions', companyId, 'closed', params] as const,
  cashExpenses: (companyId: UUID, sessionId: UUID) =>
    ['cash-sessions', companyId, 'expenses', sessionId] as const,
  otherExpenses: (companyId: UUID, page: number) =>
    ['cash-sessions', companyId, 'other-expenses', page] as const,
  branding: (companyId: UUID) => ['branding', companyId] as const,
  branches: (companyId: UUID) => ['branches', companyId] as const,
  inventoryProducts: (companyId: UUID, params: ProductListParams | AssetListParams) =>
    list('inventory-products', companyId, params),
  inventoryCategories: (companyId: UUID) => ['inventory-categories', companyId] as const,
  inventoryDocuments: (companyId: UUID, params: DocumentListParams) =>
    list('inventory-documents', companyId, params),
  inventoryPhoto: (companyId: UUID, productId: UUID) =>
    ['inventory-photo', companyId, productId] as const,
  inventoryVariants: (companyId: UUID, productId: UUID) =>
    ['inventory-variants', companyId, productId] as const,
  inventoryWarehouses: (companyId: UUID) =>
    ['inventory-warehouses', companyId] as const,
  inventoryStock: (companyId: UUID, params: StockListParams) =>
    list('inventory-stock', companyId, params),
  inventoryBatches: (companyId: UUID, params: BatchListParams) =>
    list('inventory-batches', companyId, params),
  inventorySerials: (companyId: UUID, params: SerialListParams) =>
    list('inventory-serials', companyId, params),
  purchases: (companyId: UUID, params: PurchaseListParams) => list('purchases', companyId, params),
  transfers: (companyId: UUID, params: TransferListParams) => list('transfers', companyId, params),
  suppliers: (companyId: UUID) => ['suppliers', companyId] as const,
  members: (companyId: UUID, params: object) => list('members', companyId, params),
  memberGrants: (companyId: UUID, membershipId: UUID) =>
    ['member-grants', companyId, membershipId] as const,
  billing: (companyId: UUID) => ['billing', companyId] as const,
  billingAddons: (companyId: UUID) => ['billing-addons', companyId] as const,
  billingInvoices: (companyId: UUID) => ['billing-invoices', companyId] as const,
};
