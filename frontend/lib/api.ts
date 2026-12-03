export type Risk = "LOW" | "MEDIUM" | "HIGH";
export type Severity = "CURABLE" | "MAJOR" | "CRITICAL";

export interface User {
  id: number;
  name: string;
  email: string;
  role: "Procurement Officer" | "Bidder" | "Portal Admin";
  organization?: string | null;
  created_at: string;
}

export interface Portal {
  id: number;
  code: string;
  name: string;
  operator: string;
}

export interface Tender {
  id: number;
  portal_code: string;
  tender_no: string;
  title: string;
  category: string;
  min_local_content_pct: number;
  estimated_value: number;
  closing_date: string;
}

export interface Doc {
  name: string;
  sha256: string;
  digilocker_uri?: string | null;
  signed: boolean;
  size?: number;
  filename?: string;
}

export interface Check {
  key: string;
  name: string;
  authority: string;
  status: "pass" | "warn" | "fail";
  severity: Severity | null;
  deduction: number;
  message: string;
}

export interface Finding {
  id: number;
  application_id: number;
  cluster_id: number | null;
  source: "compliance" | "collusion";
  type: string;
  severity: Severity;
  title: string;
  evidence: Record<string, unknown>;
}

export interface Application {
  id: number;
  tender_id: number;
  portal_code: string;
  company_name: string;
  pan: string;
  gstin: string;
  udyam_no: string | null;
  is_startup: boolean;
  declared_local_content_pct: number | null;
  signatory_name: string | null;
  directors: string[];
  bidder_ip: string | null;
  device_fingerprint: string | null;
  emd_instrument_no: string | null;
  quoted_price: number | null;
  submitted_documents: Doc[];
  score: number;
  risk: Risk;
  recommendation: string;
  status: string;
  verdict_remarks: string | null;
  created_at: string;
  tender_no?: string;
  tender_title?: string;
  in_cluster?: boolean;
  checks?: Check[];
}

export interface ClusterCompany {
  key: string;
  company_name: string;
  pan: string;
  portals: string[];
  application_ids: number[];
}

export interface ClusterEdge {
  type: string;
  a: string | null;
  b: string | null;
  evidence: Record<string, unknown>;
}

export interface Cluster {
  id: number;
  label: string;
  portals: string[];
  application_ids: number[];
  companies: ClusterCompany[];
  signals: { type: string; label: string; count: number }[];
  edges: ClusterEdge[];
  created_at: string;
}

export interface ApplicationDetail extends Application {
  tender: Tender;
  findings: Finding[];
  clusters: Cluster[];
  checks: Check[];
}

export interface AuditEntry {
  id: number;
  action: string;
  actor: string;
  payload: Record<string, unknown>;
  prev_hash: string;
  record_hash: string;
  created_at: string;
}

export interface HubStats {
  portals: (Portal & {
    applications: number;
    tenders: number;
    flagged: number;
    risk: Record<Risk, number>;
  })[];
  totals: { applications: number; high_risk: number; clusters: number; clarifications: number; avg_score: number };
  last_scan: null | {
    at: string;
    applications_scanned: number;
    clusters: number;
    flagged_applications: number;
    portals_involved: string[];
  };
}

export interface Notification {
  id: number;
  title: string;
  body: string;
  is_read: boolean;
  created_at: string;
}

const TOKEN_KEY = "gem_token";

export function getToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setToken(token: string | null) {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token);
    else localStorage.removeItem(TOKEN_KEY);
  } catch {
    /* storage unavailable */
  }
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  const token = getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (init.body && !(init.body instanceof FormData)) headers.set("Content-Type", "application/json");
  const res = await fetch(`/api/v1${path}`, { ...init, headers });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      /* not json */
    }
    throw new ApiError(res.status, detail);
  }
  return res.json() as Promise<T>;
}

export const inr = (n: number | null | undefined) =>
  n == null ? "—" : new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(n);

export async function sha256Hex(buf: ArrayBuffer): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", buf);
  return Array.from(new Uint8Array(digest))
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");
}
