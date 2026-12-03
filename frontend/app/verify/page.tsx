"use client";

import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { ErrorNote, PageTitle, PortalBadge, RequireAuth } from "@/components/ui";
import { usePrefs } from "@/components/Providers";
import { api, inr, sha256Hex, type Application, type Portal, type Tender } from "@/lib/api";

const REQUIRED_DOCS = ["PAN Card", "GST Certificate", "Audited Balance Sheet", "MII Declaration"] as const;
type DocName = (typeof REQUIRED_DOCS)[number];
interface DocState {
  present: boolean;
  signed: boolean;
  sha?: string;
  file?: File;
}

const PAN_RE = /^[A-Z]{5}[0-9]{4}[A-Z]$/;
const GSTIN_RE = /^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$/;

interface Form {
  portal: string;
  tender_id: number | "";
  company_name: string;
  pan: string;
  gstin: string;
  udyam_no: string;
  is_startup: boolean;
  declared_local_content_pct: string;
  signatory_name: string;
  directors: string;
  quoted_price: string;
  emd_instrument_no: string;
  bidder_ip: string;
  device_fingerprint: string;
}

const EMPTY: Form = {
  portal: "", tender_id: "", company_name: "", pan: "", gstin: "", udyam_no: "", is_startup: false,
  declared_local_content_pct: "", signatory_name: "", directors: "", quoted_price: "", emd_instrument_no: "",
  bidder_ip: "", device_fingerprint: "",
};

interface Preset {
  label: string;
  hint: string;
  tenderNo: string;
  form: Partial<Form>;
  unsigned?: DocName;
}

const PRESETS: Preset[] = [
  {
    label: "Clean MSE", hint: "All checks pass", tenderNo: "HRY/PWD/2026/1150",
    form: { company_name: "Deccan Secure Tech", pan: "AAKCD5521T", gstin: "06AAKCD5521T1Z4", udyam_no: "UDYAM-HR-02-0044321",
      declared_local_content_pct: "71", signatory_name: "Pooja Reddy", directors: "Pooja Reddy, Imran Khan",
      quoted_price: "5420000", emd_instrument_no: "EMD/PNB/2026/551200", bidder_ip: "117.200.14.9", device_fingerprint: "fp-deccan-01" },
  },
  {
    label: "Startup", hint: "DPIIT startup, relaxation eligible", tenderNo: "GEM/2026/B/7408870",
    form: { company_name: "Kriti Furnishings Pvt Ltd", pan: "AAJCK7310N", gstin: "29AAJCK7310N1Z2", is_startup: true,
      declared_local_content_pct: "80", signatory_name: "Kriti Sharma", directors: "Kriti Sharma",
      quoted_price: "2980000", emd_instrument_no: "EMD/HDFC/2026/880014", bidder_ip: "106.51.77.3", device_fingerprint: "fp-kriti-01" },
  },
  {
    label: "MII shortfall", hint: "Local content below minimum (MAJOR)", tenderNo: "CPCL/PUR/2026/0912",
    form: { company_name: "Eastern Pipe Fittings", pan: "AAFCE2290B", gstin: "19AAFCE2290B1Z7",
      declared_local_content_pct: "38", signatory_name: "Arup Sen", directors: "Arup Sen, Mitali Das",
      quoted_price: "15900000", emd_instrument_no: "EMD/UCO/2026/330091", bidder_ip: "103.87.140.22", device_fingerprint: "fp-eastern-01" },
  },
  {
    label: "Missing signature", hint: "Unsigned balance sheet (CURABLE)", tenderNo: "CPPP/MoPNG/2026/3317",
    form: { company_name: "Tirupati Fire Safety Co", pan: "AAHFT6645E", gstin: "33AAHFT6645E1Z9",
      declared_local_content_pct: "63", signatory_name: "V. Prasad", directors: "V. Prasad, Kavya Menon",
      quoted_price: "8900000", emd_instrument_no: "EMD/IOB/2026/412870", bidder_ip: "157.49.3.118", device_fingerprint: "fp-tirupati-01" },
    unsigned: "Audited Balance Sheet",
  },
  {
    label: "Linked to cartel", hint: "Same IP + director as the cartel; run a scan after", tenderNo: "HRY/PWD/2026/1150",
    form: { company_name: "Shubh Labh Vision Pvt Ltd", pan: "AAPCS3318G", gstin: "06AAPCS3318G1Z3",
      declared_local_content_pct: "60", signatory_name: "Rakesh Verma", directors: "Rakesh Verma, Sunil Bhatia",
      quoted_price: "5300000", emd_instrument_no: "EMD/SBI/2026/104524", bidder_ip: "103.21.58.77", device_fingerprint: "fp-7f3a9c21e0" },
  },
];

function browserFingerprint(): string {
  const raw = [navigator.userAgent, navigator.language, screen.width, screen.height, new Date().getTimezoneOffset()].join("|");
  let h = 0;
  for (let i = 0; i < raw.length; i++) h = (h * 31 + raw.charCodeAt(i)) >>> 0;
  return `fp-${h.toString(16)}`;
}

function Hint({ ok, text }: { ok: boolean | null; text: string }) {
  if (ok === null) return null;
  return <p className={`mt-1 text-xs ${ok ? "text-green-700 dark:text-green-400" : "text-red-600"}`}>{ok ? "✓" : "✗"} {text}</p>;
}

function Wizard() {
  const { t } = usePrefs();
  const router = useRouter();
  const [step, setStep] = useState(0);
  const [portals, setPortals] = useState<Portal[]>([]);
  const [tenders, setTenders] = useState<Tender[]>([]);
  const [form, setForm] = useState<Form>(EMPTY);
  const [docs, setDocs] = useState<Record<DocName, DocState>>(
    () => Object.fromEntries(REQUIRED_DOCS.map((d) => [d, { present: false, signed: true }])) as Record<DocName, DocState>,
  );
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api<Portal[]>("/portals").then(setPortals).catch(() => {});
    api<Tender[]>("/tenders").then(setTenders).catch(() => {});
    setForm((f) => ({ ...f, device_fingerprint: browserFingerprint() }));
  }, []);

  const tender = tenders.find((x) => x.id === form.tender_id);
  const set = <K extends keyof Form>(k: K, v: Form[K]) => setForm((f) => ({ ...f, [k]: v }));

  async function applyPreset(p: Preset) {
    const tn = tenders.find((x) => x.tender_no === p.tenderNo);
    setForm({ ...EMPTY, ...p.form, portal: tn?.portal_code ?? "", tender_id: tn?.id ?? "" });
    const next = {} as Record<DocName, DocState>;
    for (const d of REQUIRED_DOCS) {
      const sha = await sha256Hex(new TextEncoder().encode(`${p.form.company_name}:${d}`).buffer as ArrayBuffer);
      next[d] = { present: true, signed: d !== p.unsigned, sha };
    }
    setDocs(next);
  }

  const pan = form.pan.toUpperCase();
  const gstin = form.gstin.toUpperCase();
  const hints = useMemo(() => ({
    pan: pan ? PAN_RE.test(pan) : null,
    gstin: gstin ? GSTIN_RE.test(gstin) && gstin.slice(2, 12) === pan : null,
    mii: form.declared_local_content_pct && tender ? Number(form.declared_local_content_pct) >= tender.min_local_content_pct : null,
  }), [pan, gstin, form.declared_local_content_pct, tender]);

  async function onFile(name: DocName, file: File | undefined) {
    if (!file) return;
    const sha = await sha256Hex(await file.arrayBuffer());
    setDocs((d) => ({ ...d, [name]: { ...d[name], present: true, sha, file } }));
  }

  async function submit() {
    setBusy(true);
    setError(null);
    try {
      const body = {
        tender_id: form.tender_id,
        portal_code: form.portal,
        company_name: form.company_name,
        pan, gstin,
        udyam_no: form.udyam_no || null,
        is_startup: form.is_startup,
        declared_local_content_pct: form.declared_local_content_pct ? Number(form.declared_local_content_pct) : null,
        signatory_name: form.signatory_name,
        directors: form.directors.split(",").map((s) => s.trim()).filter(Boolean),
        quoted_price: form.quoted_price ? Number(form.quoted_price) : null,
        emd_instrument_no: form.emd_instrument_no || null,
        bidder_ip: form.bidder_ip || null,
        device_fingerprint: form.device_fingerprint || null,
        submitted_documents: REQUIRED_DOCS.filter((d) => docs[d].present && docs[d].sha).map((d) => ({
          name: d, sha256: docs[d].sha!, signed: docs[d].signed, digilocker_uri: `in.gov.digilocker/${d.split(" ")[0].toUpperCase()}`,
        })),
      };
      const created = await api<Application>("/compliance/verify", { method: "POST", body: JSON.stringify(body) });
      for (const d of REQUIRED_DOCS) {
        const f = docs[d].file;
        if (!f) continue;
        const fd = new FormData();
        fd.append("file", f);
        fd.append("name", d);
        fd.append("signed", String(docs[d].signed));
        await api(`/compliance/applications/${created.id}/documents`, { method: "POST", body: fd });
      }
      router.push(`/dashboard/${created.id}`);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const steps = [t("step_portal"), t("step_company"), t("step_documents")];
  const canNext = step === 0 ? !!form.tender_id : step === 1 ? form.company_name.length > 1 : true;

  return (
    <div>
      <PageTitle title={t("nav_verify")} sub="Submit a bid to the shared compliance hub. Every evaluation is written to the audit chain." />

      <div className="card mb-6">
        <div className="label">{t("presets")}</div>
        <div className="flex flex-wrap gap-2">
          {PRESETS.map((p) => (
            <button key={p.label} className="btn-ghost py-1 text-xs" title={p.hint} onClick={() => applyPreset(p)}>
              {p.label}
            </button>
          ))}
        </div>
      </div>

      <ol className="mb-6 flex gap-2">
        {steps.map((s, i) => (
          <li key={s} className={`flex-1 rounded-lg px-3 py-2 text-sm font-semibold ${i === step ? "bg-brand-600 text-white" : i < step ? "bg-brand-100 text-brand-900" : "bg-slate-200 text-slate-600 dark:bg-slate-800 dark:text-slate-400"}`}>
            {i + 1}. {s}
          </li>
        ))}
      </ol>

      <div className="card space-y-4">
        {step === 0 && (
          <>
            <div>
              <label className="label">{t("portal")}</label>
              <div className="flex flex-wrap gap-2">
                {portals.map((p) => (
                  <button key={p.code} onClick={() => setForm((f) => ({ ...f, portal: p.code, tender_id: "" }))}
                    className={`rounded-lg border px-3 py-2 text-left text-sm ${form.portal === p.code ? "border-brand-600 ring-2 ring-brand-100" : "border-slate-300 dark:border-slate-600"}`}>
                    <PortalBadge code={p.code} /> <span className="ml-1 font-medium">{p.name}</span>
                  </button>
                ))}
              </div>
            </div>
            {form.portal && (
              <div>
                <label className="label">{t("tender")}</label>
                <select className="input" value={form.tender_id} onChange={(e) => set("tender_id", Number(e.target.value))}>
                  <option value="">—</option>
                  {tenders.filter((x) => x.portal_code === form.portal).map((x) => (
                    <option key={x.id} value={x.id}>{x.tender_no}: {x.title} (min local content {x.min_local_content_pct}%)</option>
                  ))}
                </select>
                {tender && <p className="mt-2 text-xs text-slate-500">Estimated value {inr(tender.estimated_value)} · closes {tender.closing_date}</p>}
              </div>
            )}
          </>
        )}

        {step === 1 && (
          <div className="grid gap-4 md:grid-cols-2">
            <div className="md:col-span-2">
              <label className="label">{t("company")}</label>
              <input className="input" value={form.company_name} onChange={(e) => set("company_name", e.target.value)} />
            </div>
            <div>
              <label className="label">PAN</label>
              <input className="input uppercase" value={form.pan} onChange={(e) => set("pan", e.target.value)} maxLength={10} />
              <Hint ok={hints.pan} text={hints.pan ? "Valid PAN format" : "Format: 5 letters, 4 digits, 1 letter"} />
            </div>
            <div>
              <label className="label">GSTIN</label>
              <input className="input uppercase" value={form.gstin} onChange={(e) => set("gstin", e.target.value)} maxLength={15} />
              <Hint ok={hints.gstin} text={hints.gstin ? "Valid and linked to the PAN" : "Must be 15 characters and contain the PAN"} />
            </div>
            <div>
              <label className="label">Udyam no. (optional)</label>
              <input className="input uppercase" value={form.udyam_no} onChange={(e) => set("udyam_no", e.target.value)} placeholder="UDYAM-XX-00-0000000" />
            </div>
            <div className="flex items-end gap-2 pb-2">
              <input id="startup" type="checkbox" checked={form.is_startup} onChange={(e) => set("is_startup", e.target.checked)} />
              <label htmlFor="startup" className="text-sm">DPIIT-recognised startup</label>
            </div>
            <div>
              <label className="label">Declared local content (%)</label>
              <input className="input" type="number" min={0} max={100} value={form.declared_local_content_pct} onChange={(e) => set("declared_local_content_pct", e.target.value)} />
              <Hint ok={hints.mii} text={hints.mii ? `Meets the ${tender?.min_local_content_pct}% minimum` : `Below the ${tender?.min_local_content_pct}% minimum`} />
            </div>
            <div>
              <label className="label">Quoted price (₹)</label>
              <input className="input" type="number" value={form.quoted_price} onChange={(e) => set("quoted_price", e.target.value)} />
            </div>
            <div>
              <label className="label">MII signatory</label>
              <input className="input" value={form.signatory_name} onChange={(e) => set("signatory_name", e.target.value)} />
            </div>
            <div>
              <label className="label">Directors (MCA21, comma-separated)</label>
              <input className="input" value={form.directors} onChange={(e) => set("directors", e.target.value)} />
            </div>
            <div>
              <label className="label">EMD instrument no.</label>
              <input className="input" value={form.emd_instrument_no} onChange={(e) => set("emd_instrument_no", e.target.value)} placeholder="EMD/SBI/2026/000000" />
            </div>
            <div>
              <label className="label">Bidder IP (captured by portal)</label>
              <input className="input" value={form.bidder_ip} onChange={(e) => set("bidder_ip", e.target.value)} />
            </div>
            <div className="md:col-span-2">
              <label className="label">Device fingerprint</label>
              <input className="input font-mono text-xs" value={form.device_fingerprint} onChange={(e) => set("device_fingerprint", e.target.value)} />
            </div>
          </div>
        )}

        {step === 2 && (
          <div className="space-y-3">
            {REQUIRED_DOCS.map((d) => (
              <div key={d} className="flex flex-wrap items-center gap-3 rounded-lg border border-slate-200 p-3 dark:border-slate-700">
                <span className="w-48 font-medium">{d}</span>
                <input type="file" accept="application/pdf" className="text-xs" onChange={(e) => onFile(d, e.target.files?.[0])} />
                <label className="flex items-center gap-1 text-xs">
                  <input type="checkbox" checked={docs[d].signed} onChange={(e) => setDocs((s) => ({ ...s, [d]: { ...s[d], signed: e.target.checked } }))} />
                  Signed
                </label>
                <span className="font-mono text-[11px] text-slate-500">
                  {docs[d].sha ? `sha256 ${docs[d].sha!.slice(0, 16)}…` : "missing"}
                </span>
              </div>
            ))}
            <p className="text-xs text-slate-500">Files are hashed in your browser for preview, then uploaded and re-hashed by the server.</p>
            <ErrorNote error={error} />
          </div>
        )}

        <div className="flex justify-between pt-2">
          <button className="btn-ghost" disabled={step === 0} onClick={() => setStep(step - 1)}>{t("back")}</button>
          {step < 2 ? (
            <button className="btn-primary" disabled={!canNext} onClick={() => setStep(step + 1)}>{t("next")}</button>
          ) : (
            <button className="btn-primary" disabled={busy} onClick={submit}>{busy ? "…" : t("submit")}</button>
          )}
        </div>
      </div>
    </div>
  );
}

export default function VerifyPage() {
  return (
    <RequireAuth>
      <Wizard />
    </RequireAuth>
  );
}
