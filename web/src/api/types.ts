export type UUID = string;
export type ISODate = string;
export type ISODateTime = string;
export type ThemeMode = 'light' | 'dark';

export type User = {
  id: UUID;
  email: string;
  first_name: string;
  last_name: string;
  is_saas_admin: boolean;
  is_superuser?: boolean;
  must_change_password?: boolean;
};

export type CompanySummary = {
  id: UUID;
  name: string;
  display_name: string;
  slug: string;
  logo_url: string;
  primary_color: string;
  secondary_color: string;
  dark_primary_color: string;
  dark_secondary_color: string;
  theme_mode: ThemeMode;
  booking_url: string;
  status: string;
};

export type Branch = {
  id: UUID;
  company: UUID;
  name: string;
  code: string;
  address: string;
  timezone: string;
  active: boolean;
};

export type BranchRef = { id: UUID; name: string };

export type Membership = {
  id: UUID;
  role: string;
  role_display: string;
  default_branch: BranchRef | null;
};

export type BootstrapCompany = CompanySummary & {
  legal_name?: string;
  tax_identifier?: string;
};

export type BillingAddonCheckout = {
  id: UUID;
  addon: 'branches' | 'workers';
  status: 'pending' | 'paid' | 'failed' | 'cancelled';
  quantity: number;
  prorated_amount: string;
  currency: string;
  created_at: ISODateTime;
};

export type BillingAddonsResponse = {
  addons: BillingAddon[];
  pending_checkouts: BillingAddonCheckout[];
};

export type BillingSnapshot = {
  requires_payment_method: boolean;
  exempt: boolean;
  plan_limits: {
    code: 'branches' | 'workers';
    label: string;
    base_limit: number | null;
    addon_quantity: number;
    limit: number | null;
    used: number;
    remaining: number | null;
    at_limit: boolean;
  }[];
  plan: {
    code: string;
    name: string;
    price: string;
    currency: string;
    billing_period: string;
  } | null;
  subscription_status: string | null;
  trial_ends_at: ISODateTime | null;
  next_charge_at: ISODateTime | null;
  card_last4: string | null;
  card_brand: string | null;
  payment_method_status: string | null;
  pending_payment_method: boolean;
  days_remaining: number | null;
  recurring_total: string | null;
  addons: BillingAddonsResponse['addons'];
  pending_addon_checkouts: BillingAddonsResponse['pending_checkouts'];
};

export type BillingAddon = {
  code: 'branches' | 'workers';
  name: string;
  quantity: number;
  cancel_at_renewal_quantity: number;
  monthly_price: string;
  unit_price_for_new_purchase: string;
  currency: string;
  active: boolean;
};

export type BillingInvoice = {
  id: UUID;
  number: string;
  description: string;
  total: string;
  currency: string;
  status: string;
  issued_at: ISODateTime;
  items: {
    description: string;
    quantity: number;
    unit_amount: string;
    total: string;
  }[];
};

export type Bootstrap = {
  api_version: string;
  server_time: string;
  user: User;
  company: BootstrapCompany;
  membership: Membership;
  worker: { id: UUID; name: string } | null;
  companies: CompanySummary[];
  permissions: string[];
  features: Record<string, boolean>;
  modules: Record<string, boolean>;
  billing_state: string;
  billing: BillingSnapshot;
  branches: Branch[];
  permission_catalog: string[];
  role_defaults: Record<string, string[]>;
};

export type Paginated<T> = {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
};

export type LoginResponse = {
  access: string;
  refresh: string;
  user: User;
};

export type RefreshResponse = {
  access: string;
  refresh?: string;
};

export type SaasSubscription = {
  id: UUID;
  plan: string;
  status: string;
  effective_status: string;
  usable: boolean;
  current_period_end: ISODateTime | null;
  trial_ends_at: ISODateTime | null;
};

export type SaasCompany = {
  id: UUID;
  name: string;
  slug: string;
  legal_name: string;
  tax_identifier: string;
  status: string;
  created_at: ISODateTime;
  updated_at: ISODateTime;
  subscription: SaasSubscription | null;
  billing_exempt: boolean;
  billing_exempt_reason: string;
  payment_method: {
    status: string;
    card_brand: string;
    card_last4: string;
    next_payment_at: ISODateTime | null;
  } | null;
};

export type SaasPlanFeature = {
  code: string;
  enabled: boolean;
  limit_value: number | null;
};

export type SaasPlan = {
  id: UUID;
  code: string;
  name: string;
  description: string;
  price: string;
  currency: string;
  billing_period: 'monthly' | 'yearly';
  trial_days: number;
  active: boolean;
  is_default: boolean;
  sort_order: number;
  features: SaasPlanFeature[];
};

export type SaasPlanFeatureInput = {
  code: string;
  enabled: boolean;
  limit_value?: number | null;
};

export type SaasPlanInput = {
  code: string;
  name: string;
  description: string;
  price: string;
  currency: string;
  billing_period: 'monthly' | 'yearly';
  trial_days: number;
  active: boolean;
  is_default: boolean;
  features: SaasPlanFeatureInput[];
};

export type SaasCompanyCreateInput = {
  company_name: string;
  slug: string;
  email: string;
  first_name?: string;
  password?: string;
  plan?: string;
  trial_days?: number;
  consent?: boolean;
};

export type SaasCompanyCreateResult = {
  company_id: UUID;
  company_name: string;
  slug: string;
  owner_id: UUID;
  owner_email: string;
  owner_name: string;
  temporary_password: string;
  booking_url: string;
  subscription: SaasSubscription | null;
  detail: string;
};

export type PasswordChangeResponse = {
  access: string;
  refresh: string;
  must_change_password: boolean;
};

export type TenantContextResponse = {
  id: string;
  company: UUID;
  company_name: string;
  expires_at: string;
};

export type PublicPlanFeature = {
  code: string;
  enabled: boolean;
  limit_value: number | null;
};

export type PublicPlan = {
  id: UUID;
  code: string;
  name: string;
  description: string;
  price: string;
  currency: string;
  billing_period: 'monthly' | 'yearly';
  trial_days: number;
  is_default: boolean;
  features: PublicPlanFeature[];
};

export type RegisterCompanyInput = {
  company_name: string;
  email: string;
  password: string;
  first_name?: string;
  plan: string;
  consent?: boolean;
};

export type PublicLegal = {
  legal_name: string;
  tax_id: string;
  address: string;
  contact_email: string;
  phone: string;
  terms_version: string;
  privacy_version: string;
  cookie_version: string;
  effective_date: string;
  updated_at: string | null;
  complete: boolean;
};

export type SaasLegalProfile = {
  legal_name: string;
  tax_id: string;
  address: string;
  contact_email: string;
  phone: string;
  updated_at: string | null;
};

export type LegalAcceptanceStatus = {
  accepted: boolean;
  terms_version: string;
  privacy_version: string;
  accepted_at: string | null;
  links: { terms: string; privacy: string; cookies: string; refunds: string };
};

export type RegisterCompanyResponse = {
  company_id: UUID;
  company_name: string;
  email: string;
  detail: string;
};

export type VerifyEmailResponse = {
  access: string;
  refresh: string;
  user: User;
};
