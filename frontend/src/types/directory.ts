export type AvailabilityFilter = "all" | "found" | "none";

export type SortField =
  | "business_name"
  | "location"
  | "category"
  | "website_availability"
  | "last_verified_date"
  | "rating"
  | "reviews";

export type SortOrder = "asc" | "desc";

export interface DirectoryFilters {
  q: string;
  category: string;
  state: string;
  city: string;
  locality: string;
  pin_code: string;
  website: AvailabilityFilter;
  phone: AvailabilityFilter;
  whatsapp: AvailabilityFilter;
  verified_only: boolean;
  exclude_odbl: boolean;
  sort_by: SortField;
  sort_order: SortOrder;
  page: number;
  page_size: number;
}

export interface SourceRef {
  source_name: string;
  source_record_id: string;
  source_url?: string | null;
  license_name?: string | null;
  checked_at?: string | null;
}

export interface Business {
  id: number;
  business_name: string;
  category: string;
  sub_category: string | null;
  complete_address: string | null;
  locality: string | null;
  city: string;
  state: string;
  pin_code: string | null;
  country: string;
  latitude: number | null;
  longitude: number | null;
  phone_e164: string | null;
  phone_source: string | null;
  phone_source_url: string | null;
  phone_last_checked_at: string | null;
  whatsapp_e164: string | null;
  whatsapp_source: string | null;
  whatsapp_source_url: string | null;
  whatsapp_last_checked_at: string | null;
  email: string | null;
  email_source: string | null;
  email_source_url: string | null;
  email_last_checked_at: string | null;
  website_url: string | null;
  website_domain: string | null;
  website_source: string | null;
  website_source_url: string | null;
  website_last_checked_at: string | null;
  primary_source: string;
  source_license: string;
  attribution_text: string;
  contains_osm_odbl: boolean;
  source_refs: SourceRef[];
  google_place_id: string | null;
  is_contact_verified: boolean;
  last_verified_at: string | null;
  licensed_rating: number | null;
  licensed_review_count: number | null;
  licensed_rating_source: string | null;
  updated_at: string;
}

export interface BusinessListResponse {
  total: number;
  page: number;
  page_size: number;
  suppressed_excluded_count: number;
  items: Business[];
}

export interface DirectoryMeta {
  total_businesses: number;
  with_phone: number;
  with_website: number;
  with_whatsapp: number;
  verified_count: number;
  states: string[];
  all_indian_states: string[];
  cities: string[];
  categories: string[];
  localities: Array<{ name: string; count: number }>;
}

export interface OnDemandIngestRequest {
  state?: string;
  city?: string;
  locality?: string;
  categories?: string[];
  limit?: number;
}

export interface OnDemandIngestResponse {
  location_label: string;
  state: string | null;
  city: string | null;
  locality: string | null;
  source_mode: string;
  raw_fetched: number;
  added_count: number;
  duplicates_merged: number;
  suppressed_excluded: number;
  total_in_region: number;
  by_category: Record<string, number>;
  errors: string[];
}

export interface FilterChip {
  key: string;
  label: string;
}

export interface NLFilterResponse {
  query: string;
  engine: "gemini" | "deterministic_fallback";
  filters: {
    q: string | null;
    category: string | null;
    state: string | null;
    city: string | null;
    locality: string | null;
    pin_code: string | null;
    website: AvailabilityFilter;
    phone: AvailabilityFilter;
    whatsapp: AvailabilityFilter;
    verified_only: boolean;
    exclude_odbl: boolean;
    sort_by: SortField | null;
    sort_order: SortOrder | null;
  };
  applied_chips: FilterChip[];
  warning: string | NoneOrString;
}

type NoneOrString = string | null;

export interface ExportLog {
  id: number;
  workspace_id?: number | null;
  export_format: "xlsx" | "csv";
  requested_by: string;
  filters_applied: Record<string, unknown>;
  sort_by: string | null;
  sort_order: string | null;
  row_count: number;
  suppressed_excluded_count: number;
  included_sources: string[];
  file_sha256: string;
  file_size_bytes: number;
  created_at: string;
}

export interface CreditLedgerEntry {
  id: number;
  delta: number;
  balance_after: number;
  entry_type: string;
  description: string;
  export_log_id: number | null;
  billing_period: string | null;
  created_at: string;
}

export interface WorkspaceMe {
  id: number;
  slug: string;
  name: string;
  plan_tier: string;
  monthly_credit_allowance: number;
  credits_remaining: number;
  billing_period: string;
  auth_mode: string;
  user_id: string;
  role: string;
  recent_ledger: CreditLedgerEntry[];
}

export interface RemovalRequestPayload {
  business_id?: number;
  business_name?: string;
  city?: string;
  phone?: string;
  website?: string;
  email?: string;
  requester_name?: string;
  requester_email?: string;
  requester_role?: string;
  reason: string;
}

export interface RemovalRequestResponse {
  id: number;
  business_id: number | null;
  business_name: string | null;
  city: string | null;
  status: string;
  suppressed_businesses_count: number;
  created_at: string;
}
