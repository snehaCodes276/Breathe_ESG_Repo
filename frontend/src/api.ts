export type LoginResponse = {
  access: string;
  refresh: string;
};

export type TenantMe = {
  id: number;
  name: string;
  role: string;
};

// Empty = same origin on Render. Local Vite dev uses Django on :8000.
const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ?? (import.meta.env.DEV ? "http://localhost:8000" : "");

function authHeaders() {
  const access = localStorage.getItem("access_token");
  if (!access) return {};
  return {
    Authorization: `Bearer ${access}`,
  };
}

async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: {
      Accept: "application/json",
      ...(init?.headers || {}),
      ...authHeaders(),
    },
  });

  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(text || `Request failed: ${res.status}`);
  }
  return (await res.json()) as T;
}

export async function login(username: string, password: string): Promise<LoginResponse> {
  const res = await fetch(`${API_BASE_URL}/api/auth/login/`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    body: JSON.stringify({ username, password }),
  });
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(text || `Login failed: ${res.status}`);
  }
  return (await res.json()) as LoginResponse;
}

export async function getMyTenants(): Promise<TenantMe[]> {
  return api<TenantMe[]>("/api/tenants/me/");
}

export type IngestResponse = {
  batch: {
    id: number;
    source_type: string;
    status: string;
    stats: any;
  };
};

export async function ingest(
  sourceType: "sap" | "utility" | "travel",
  tenantId: number,
  file: File,
): Promise<IngestResponse> {
  const form = new FormData();
  form.append("tenant_id", String(tenantId));
  form.append("source_label", file.name);
  form.append("file", file);

  const path =
    sourceType === "sap"
      ? "/api/ingestion/ingest/sap/"
      : sourceType === "utility"
        ? "/api/ingestion/ingest/utility/"
        : "/api/ingestion/ingest/travel/";

  const res = await fetch(`${API_BASE_URL}${path}`, {
    method: "POST",
    headers: { ...authHeaders() },
    body: form,
  });
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(text || `Ingest failed: ${res.status}`);
  }
  return (await res.json()) as IngestResponse;
}

export type ReviewRow = {
  id: number;
  source_type: string;
  source_row_key: string;
  canonical_activity_type: string;
  scope: string;
  activity_description: string;
  activity_value: string | number | null;
  activity_unit: string;
  emissions_kgco2e: string | number | null;
  parse_status: string;
  parse_errors: any[];
  suspicion_reasons: string[];
  review_state: string;
  locked: boolean;
  locked_at: string | null;
  reviewed_at: string | null;
  notes: string;
};

export type ReviewResponse = { rows: ReviewRow[] };

export async function listReviewRows(batchId: number, reviewState: string): Promise<ReviewResponse> {
  const q = new URLSearchParams();
  if (reviewState) q.set("review_state", reviewState);
  return api<ReviewResponse>(`/api/review/batches/${batchId}/rows/?${q.toString()}`);
}

export async function approveRow(
  rowId: number,
  payload: { notes?: string; override_activity_value?: string | number | null; override_activity_unit?: string },
): Promise<{ detail: string }> {
  return api(`/api/review/rows/${rowId}/approve/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function rejectRow(rowId: number, payload: { notes?: string }): Promise<{ detail: string }> {
  return api(`/api/review/rows/${rowId}/reject/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

