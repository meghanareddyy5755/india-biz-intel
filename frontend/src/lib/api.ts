import type {
  BusinessListResponse,
  DirectoryFilters,
  DirectoryMeta,
  ExportLog,
  NLFilterResponse,
  OnDemandIngestRequest,
  OnDemandIngestResponse,
  RemovalRequestPayload,
  RemovalRequestResponse,
  WorkspaceMe,
} from "@/types/directory";

export const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_URL ||
  process.env.NEXT_PUBLIC_API_BASE_URL ||
  "http://127.0.0.1:8000"
).replace(/\/$/, "");

let _tokenGetter: (() => Promise<string | null>) | null = null;

export function setAuthTokenGetter(getter: (() => Promise<string | null>) | null): void {
  _tokenGetter = getter;
}

async function buildAuthHeaders(extra?: Record<string, string>): Promise<Record<string, string>> {
  const headers: Record<string, string> = { ...(extra || {}) };
  if (_tokenGetter) {
    const token = await _tokenGetter();
    if (token) {
      headers.Authorization = `Bearer ${token}`;
    }
  }
  return headers;
}

export const DEFAULT_FILTERS: DirectoryFilters = {
  q: "",
  category: "",
  state: "",
  city: "",
  locality: "",
  pin_code: "",
  website: "all",
  phone: "all",
  whatsapp: "all",
  verified_only: false,
  exclude_odbl: false,
  sort_by: "business_name",
  sort_order: "asc",
  page: 1,
  page_size: 25,
};

export function buildFilterQueryString(
  filters: DirectoryFilters,
  options?: { includePagination?: boolean; pageSizeOverride?: number }
): string {
  const params = new URLSearchParams();
  if (filters.q.trim()) params.set("q", filters.q.trim());
  if (filters.category.trim()) params.set("category", filters.category.trim());
  if (filters.state.trim()) params.set("state", filters.state.trim());
  if (filters.city.trim()) params.set("city", filters.city.trim());
  if (filters.locality.trim()) params.set("locality", filters.locality.trim());
  if (filters.pin_code.trim()) params.set("pin_code", filters.pin_code.trim());
  if (filters.website !== "all") params.set("website", filters.website);
  if (filters.phone !== "all") params.set("phone", filters.phone);
  if (filters.whatsapp !== "all") params.set("whatsapp", filters.whatsapp);
  if (filters.verified_only) params.set("verified_only", "true");
  if (filters.exclude_odbl) params.set("exclude_odbl", "true");
  params.set("sort_by", filters.sort_by);
  params.set("sort_order", filters.sort_order);

  if (options?.includePagination) {
    params.set("page", String(filters.page));
    params.set("page_size", String(options.pageSizeOverride ?? filters.page_size));
  }
  return params.toString();
}

export async function fetchDirectoryMeta(): Promise<DirectoryMeta> {
  const res = await fetch(`${API_BASE_URL}/api/v1/businesses/meta`, {
    cache: "no-store",
  });
  if (!res.ok) {
    throw new Error(`Failed to load directory stats (HTTP ${res.status})`);
  }
  return res.json();
}

export async function fetchBusinesses(
  filters: DirectoryFilters,
  options?: { pageSizeOverride?: number }
): Promise<BusinessListResponse> {
  const qs = buildFilterQueryString(filters, {
    includePagination: true,
    pageSizeOverride: options?.pageSizeOverride,
  });
  const res = await fetch(`${API_BASE_URL}/api/v1/businesses?${qs}`, {
    cache: "no-store",
  });
  if (!res.ok) {
    const errText = await res.text();
    throw new Error(errText || `Search failed (HTTP ${res.status})`);
  }
  return res.json();
}

export async function translateNaturalLanguage(
  query: string
): Promise<NLFilterResponse> {
  const res = await fetch(`${API_BASE_URL}/api/v1/search/nl-filter`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query }),
  });
  if (!res.ok) {
    throw new Error(`AI filter translation failed (HTTP ${res.status})`);
  }
  return res.json();
}

export async function ingestLocationOnDemand(
  payload: OnDemandIngestRequest
): Promise<OnDemandIngestResponse> {
  const headers = await buildAuthHeaders({ "Content-Type": "application/json" });
  const res = await fetch(`${API_BASE_URL}/api/v1/ingest/location`, {
    method: "POST",
    headers,
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    let msg = `On-demand ingestion failed (HTTP ${res.status})`;
    try {
      const data = await res.json();
      if (data?.detail) {
        msg = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
      }
    } catch {
      // ignore parse error
    }
    throw new Error(msg);
  }
  return res.json();
}

export async function fetchWorkspaceMe(): Promise<WorkspaceMe> {
  const headers = await buildAuthHeaders();
  const res = await fetch(`${API_BASE_URL}/api/v1/workspaces/me`, {
    headers,
    cache: "no-store",
  });
  if (!res.ok) {
    throw new Error(`Failed to load workspace credits (HTTP ${res.status})`);
  }
  return res.json();
}

export async function downloadExportFile(
  format: "xlsx" | "csv",
  filters: DirectoryFilters
): Promise<{
  filename: string;
  rowCount: string;
  logId: string;
  creditsDeducted: string;
  creditsRemaining: string;
}> {
  const qs = buildFilterQueryString(filters, { includePagination: false });
  const headers = await buildAuthHeaders({ "X-Requested-By": "phase4-dashboard" });
  const res = await fetch(`${API_BASE_URL}/api/v1/exports/${format}?${qs}`, {
    headers,
  });
  if (!res.ok) {
    if (res.status === 402) {
      let msg = "Insufficient export credits for this export.";
      try {
        const data = await res.json();
        if (data?.detail?.message) msg = data.detail.message;
      } catch {
        // ignore parse error
      }
      throw new Error(msg);
    }
    throw new Error(`Export failed (HTTP ${res.status})`);
  }

  const blob = await res.blob();
  const disposition = res.headers.get("Content-Disposition") || "";
  const match = disposition.match(/filename="?([^"]+)"?/i);
  const filename = match?.[1] || `businesses_export.${format}`;

  const url = window.URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  window.URL.revokeObjectURL(url);

  return {
    filename,
    rowCount: res.headers.get("X-Export-Row-Count") || "0",
    logId: res.headers.get("X-Export-Log-Id") || "",
    creditsDeducted: res.headers.get("X-Credits-Deducted") || "0",
    creditsRemaining: res.headers.get("X-Credits-Remaining") || "",
  };
}

export async function fetchExportLogs(limit = 50): Promise<ExportLog[]> {
  const headers = await buildAuthHeaders();
  const res = await fetch(`${API_BASE_URL}/api/v1/exports/logs?limit=${limit}`, {
    headers,
    cache: "no-store",
  });
  if (!res.ok) {
    throw new Error(`Failed to fetch export logs (HTTP ${res.status})`);
  }
  return res.json();
}

export async function submitRemovalRequest(
  payload: RemovalRequestPayload
): Promise<RemovalRequestResponse> {
  const res = await fetch(`${API_BASE_URL}/api/v1/compliance/removal-requests`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    let message = `Request failed (HTTP ${res.status})`;
    try {
      const data = await res.json();
      if (data?.detail) {
        message =
          typeof data.detail === "string"
            ? data.detail
            : JSON.stringify(data.detail);
      }
    } catch {
      // ignore json parse error
    }
    throw new Error(message);
  }
  return res.json();
}
