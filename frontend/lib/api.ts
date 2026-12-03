export type Risk = "LOW" | "MEDIUM" | "HIGH";
export type Severity = "INFO" | "CURABLE" | "MAJOR" | "CRITICAL";
export type Role = "Super Admin" | "Procurement Officer" | "Auditor";

export interface Agency {
  id: number;
  name: string;
  type: string;
  portal_codes: string[];
}

export interface User {
  id: number;
  name: string;
  email: string;
  role: Role;
  organization?: string | null;
  agency_id: number;
  agency: Agency | null;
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
  document_id?: number;
  rejected?: boolean;
}

export interface AiField {
  value: string | number | boolean | null;
  confidence: number;
}

export interface VaultDocument {
  id: number;
  application_id: number;
  name: string;
  doc_type: string;
  filename: string;
  size: number;
  sha256: string;
  declared_signed: boolean;
  ai_fields: { mode: "gemini" | "mock"; model: string; fields: Record<string, AiField>; error?: string | null } | null;
  ai_mode: string | null;
  status: "active" | "superseded" | "rejected";
  uploaded_by: string;
  created_at: string;
}

export interface RuleDoc {
  name: string;
  doc_type: string;
  must_sign: boolean;
}

export interface RulePack {
  code: string;
  name: string;
  sources: string[];
  required_documents: RuleDoc[];
  conditional_documents: RuleDoc[];
  min_local_content_pct: number;
  emd: { required: boolean; range_pct: [number, number]; note?: string };
  relaxations: { mse: string[]; startup: string[] };
  extra_checks: { type: string; severity: Severity; title: string; source?: string; threshold_inr?: number }[];
}

export interface ResolveResult {
  bid_id: string;
  portal: { code: string; name: string; operator: string; pattern: string; example: string };
  rules: RulePack;
  tender: (Partial<Tender> & { your_agency: boolean; agency: string | null }) | null;
}

export interface SupportedFormat {
  code: string;
  name: string;
  pattern: string;
  example: string;
}

export interface AiStatus {
  mode: "gemini" | "mock";
  model: string;
  backend: string;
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
  source: "compliance" | "collusion" | "ai";
  type: string;
  severity: Severity;
  title: string;
  evidence: Record<string, unknown>;
  review_status: "open" | "accepted" | "overridden" | "rejected";
  reviewed_by: string | null;
  review_remarks: string | null;
  reviewed_at: string | null;
  confidence: number | null;
  document_id: number | null;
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
  portals: string[];
  application_ids: number[];
  restricted?: boolean;
  restricted_applications?: number;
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
  restricted_applications: number;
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
  documents: VaultDocument[];
  rules: RulePack | null;
  agency: string | null;
}

export interface ReviewItem extends Application {
  reasons: string[];
  open_findings: number;
  total_findings: number;
}

export interface AuditEntry {
  id: number;
  entity_type: string;
  entity_id: string;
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
  totals: { applications: number; high_risk: number; clusters: number; clarifications: number; avg_score: number; review: number | null };
  ai: AiStatus;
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
  constructor(public status: number, message: string, public detail?: unknown) {
    super(message);
  }
}

/** Fired when the server says the session is gone, so the UI can return to the login screen. */
export const UNAUTHORIZED_EVENT = "gem:unauthorized";

export async function apiFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  const token = getToken();
  if (token && !headers.has("Authorization")) headers.set("Authorization", `Bearer ${token}`);
  if (init.body && !(init.body instanceof FormData)) headers.set("Content-Type", "application/json");
  const res = await fetch(`/api/v1${path}`, { ...init, headers });
  if (!res.ok) {
    let detail: unknown = res.statusText;
    try {
      detail = (await res.json()).detail;
    } catch {
      /* not json */
    }
    const message =
      typeof detail === "string"
        ? detail
        : ((detail as { message?: string } | null)?.message ?? JSON.stringify(detail));
    if (res.status === 401 && token && !path.startsWith("/auth/login") && !path.startsWith("/auth/first-login")) {
      setToken(null);
      window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
    }
    throw new ApiError(res.status, message, detail);
  }
  return res;
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  return (await apiFetch(path, init)).json() as Promise<T>;
}

export const inr = (n: number | null | undefined) =>
  n == null ? "—" : new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(n);

export async function sha256Hex(buf: ArrayBuffer): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", buf);
  return Array.from(new Uint8Array(digest))
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");
}
