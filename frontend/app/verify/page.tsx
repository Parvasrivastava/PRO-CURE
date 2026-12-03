"use client";

import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { ErrorNote, PageTitle, PortalBadge, RequireAuth, SeverityPill } from "@/components/ui";
import { usePrefs } from "@/components/Providers";
import { api, ApiError, inr, type Application, type ResolveResult, type RuleDoc, type SupportedFormat, type Tender } from "@/lib/api";

const PAN_RE = /^[A-Z]{5}[0-9]{4}[A-Z]$/;
const GSTIN_RE = /^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$/;

const EMPTY = {
  company_name: "", pan: "", gstin: "", udyam_no: "", is_startup: false, declared_local_content_pct: "",
  signatory_name: "", directors: "", quoted_price: "", emd_instrument_no: "", bidder_ip: "", device_fingerprint: "",
};
type Form = typeof EMPTY;

interface DocState {
  present: boolean;
  signed: boolean;
  file?: File;
}

interface Preset {
  label: string;
  hint: string;
  bidId: string;
  form: Partial<Form>;
  unsigned?: string;
}

const PRESETS: Preset[] = [
  {
    label: "Clean MSE", hint: "All checks pass", bidId: "GEM/2026/B/7408870",
    form: { company_name: "Deccan Secure Tech", pan: "AAKCD5521T", gstin: "06AAKCD5521T1Z4", udyam_no: "UDYAM-HR-02-0044321",
      declared_local_content_pct: "71", signatory_name: "Pooja Reddy", directors: "Pooja Reddy, Imran Khan",
      quoted_price: "5420000", emd_instrument_no: "EMD/PNB/2026/551200", bidder_ip: "117.200.14.9", device_fingerprint: "fp-deccan-01" },
  },
  {
    label: "Startup", hint: "DPIIT startup, relaxation eligible", bidId: "GEM/2026/B/7408870",
    form: { company_name: "Kriti Furnishings Pvt Ltd", pan: "AAJCK7310N", gstin: "29AAJCK7310N1Z2", is_startup: true,
      declared_local_content_pct: "80", signatory_name: "Kriti Sharma", directors: "Kriti Sharma",
      quoted_price: "2980000", emd_instrument_no: "EMD/HDFC/2026/880014", bidder_ip: "106.51.77.3", device_fingerprint: "fp-kriti-01" },
  },
  {
    label: "MII shortfall", hint: "Local content below minimum (MAJOR)", bidId: "CPCL/PUR/2026/0912",
    form: { company_name: "Eastern Pipe Fittings", pan: "AAFCE2290B", gstin: "19AAFCE2290B1Z7",
      declared_local_content_pct: "38", signatory_name: "Arup Sen", directors: "Arup Sen, Mitali Das",
      quoted_price: "15900000", emd_instrument_no: "EMD/UCO/2026/330091", bidder_ip: "103.87.140.22", device_fingerprint: "fp-eastern-01" },
  },
  {
    label: "Missing signature", hint: "Unsigned balance sheet (CURABLE)", bidId: "2026_MoPNG_331701_1",
    form: { company_name: "Tirupati Fire Safety Co", pan: "AAHFT6645E", gstin: "33AAHFT6645E1Z9",
      declared_local_content_pct: "63", signatory_name: "V. Prasad", directors: "V. Prasad, Kavya Menon",
      quoted_price: "8900000", emd_instrument_no: "EMD/IOB/2026/412870", bidder_ip: "157.49.3.118", device_fingerprint: "fp-tirupati-01" },
    unsigned: "Audited Balance Sheet",
  },
  {
    label: "Linked to cartel", hint: "Same IP + director as the cartel; run a scan after", bidId: "CPCL/PUR/2026/0912",
    form: { company_name: "Shubh Labh Vision Pvt Ltd", pan: "AAPCS3318G", gstin: "06AAPCS3318G1Z3",
      declared_local_content_pct: "60", signatory_name: "Rakesh Verma", directors: "Rakesh Verma, Sunil Bhatia",
      quoted_price: "5300000", emd_instrument_no: "EMD/SBI/2026/104524", bidder_ip: "103.21.58.77", device_fingerprint: "fp-7f3a9c21e0" },
  },
];

function Hint({ ok, text }: { ok: boolean | null; text: string }) {
  if (ok === null) return null;
  return <p className={`mt-1 text-xs ${ok ? "text-green-700 dark:text-green-400" : "text-red-600"}`}>{ok ? "✓" : "✗"} {text}</p>;
}

/** Placeholder reference hash for a document recorded without a file (demo presets). */
async function referenceHash(text: string): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return Array.from(new Uint8Array(digest)).map((b) => b.toString(16).padStart(2, "0")).join("");
}

function Rules({ r }: { r: ResolveResult }) {
  const p = r.rules;
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <PortalBadge code={r.portal.code} />
        <div>
          <div className="font-bold">Portal detected: {r.portal.name}</div>
          <div className="text-xs text-slate-500">{r.portal.operator}</div>
        </div>
      </div>
      {r.tender?.your_agency && (
        <div className="rounded-lg bg-slate-100 p-3 text-sm dark:bg-slate-800">
          <b>{r.tender.title}</b>
          <div className="text-xs text-slate-500">
            {r.tender.tender_no} · estimated {inr(r.tender.estimated_value)} · closes {r.tender.closing_date} · {r.tender.agency}
          </div>
        </div>
      )}
      <div className="grid gap-4 md:grid-cols-2">
        <div>
          <div className="label">Required documents</div>
          <ul className="space-y-1 text-sm">
            {p.required_documents.map((d) => (
              <li key={d.name}>• {d.name}{d.must_sign && <span className="ml-1 text-xs text-saffron">(must be signed)</span>}</li>
            ))}
            {p.conditional_documents.map((d) => (
              <li key={d.name}>• {d.name} <span className="text-xs text-slate-500">(above threshold)</span></li>
            ))}
          </ul>
          <div className="label mt-3">Minimum local content (portal floor)</div>
          <div className="text-sm font-bold">{p.min_local_content_pct}%</div>
          <div className="label mt-3">EMD</div>
          <div className="text-sm">{p.emd.range_pct[0]}–{p.emd.range_pct[1]}% of estimated value; MSEs and startups exempt</div>
        </div>
        <div>
          <div className="label">Portal-specific checks</div>
          <ul className="space-y-2 text-sm">
            {p.extra_checks.map((c) => (
              <li key={c.type} className="flex flex-wrap items-center gap-2"><SeverityPill severity={c.severity} /> {c.title}</li>
            ))}
          </ul>
          <div className="label mt-3">Relaxations</div>
          <ul className="space-y-1 text-xs text-slate-600 dark:text-slate-400">
            {[...p.relaxations.mse, ...p.relaxations.startup].map((x, i) => <li key={i}>• {x}</li>)}
          </ul>
          <div className="label mt-3">Sources cited</div>
          <div className="text-xs text-slate-500">{p.sources.join(" · ")}</div>
        </div>
      </div>
    </div>
  );
}

function Wizard() {
  const { t } = usePrefs();
  const router = useRouter();
  const [step, setStep] = useState(0);
  const [bidId, setBidId] = useState("");
  const [resolved, setResolved] = useState<ResolveResult | null>(null);
  const [formats, setFormats] = useState<SupportedFormat[]>([]);
  const [tenders, setTenders] = useState<Tender[]>([]);
  const [form, setForm] = useState<Form>(EMPTY);
  const [docs, setDocs] = useState<Record<string, DocState>>({});
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  useEffect(() => {
    api<Tender[]>("/tenders").then(setTenders).catch(() => {});
  }, []);

  const set = <K extends keyof Form>(k: K, v: Form[K]) => setForm((f) => ({ ...f, [k]: v }));
  const tender = resolved?.tender?.your_agency ? resolved.tender : null;
  const wanted: RuleDoc[] = resolved ? [...resolved.rules.required_documents, ...resolved.rules.conditional_documents] : [];
  const minimum = resolved ? Math.max(resolved.rules.min_local_content_pct, tender?.min_local_content_pct ?? 0) : 0;
  const doc = (name: string): DocState => docs[name] ?? { present: false, signed: true };
  const setDoc = (name: string, patch: Partial<DocState>) =>
    setDocs((d) => ({ ...d, [name]: { ...(d[name] ?? { present: false, signed: true }), ...patch } }));

  async function resolve(id: string): Promise<ResolveResult | null> {
    setError(null);
    setFormats([]);
    setResolved(null);
    if (!id.trim()) return null;
    try {
      const r = await api<ResolveResult>("/bids/resolve", { method: "POST", body: JSON.stringify({ bid_id: id }) });
      setResolved(r);
      setDocs({});
      return r;
    } catch (err) {
      setError((err as Error).message);
      if (err instanceof ApiError && err.status === 422) {
        setFormats((err.detail as { supported_formats?: SupportedFormat[] }).supported_formats ?? []);
      }
      return null;
    }
  }

  async function applyPreset(p: Preset) {
    setBidId(p.bidId);
    const r = await resolve(p.bidId);
    if (!r) return;
    setForm({ ...EMPTY, ...p.form });
    const next: Record<string, DocState> = {};
    for (const d of [...r.rules.required_documents, ...r.rules.conditional_documents]) {
      next[d.name] = { present: true, signed: d.name !== p.unsigned };
    }
    setDocs(next);
    setStep(1);
  }

  const pan = form.pan.toUpperCase();
  const gstin = form.gstin.toUpperCase();
  const hints = useMemo(() => ({
    pan: pan ? PAN_RE.test(pan) : null,
    gstin: gstin ? GSTIN_RE.test(gstin) && gstin.slice(2, 12) === pan : null,
    mii: form.declared_local_content_pct ? Number(form.declared_local_content_pct) >= minimum : null,
  }), [pan, gstin, form.declared_local_content_pct, minimum]);

  async function submit() {
    if (!tender?.id) return;
    setError(null);
    try {
      setBusy("Running checks…");
      // Documents with a file are uploaded (and encrypted) after the bid is created.
      const references = await Promise.all(
        wanted.filter((d) => doc(d.name).present && !doc(d.name).file).map(async (d) => ({
          name: d.name, signed: doc(d.name).signed, sha256: await referenceHash(`${form.company_name}:${d.name}`),
          digilocker_uri: `in.gov.digilocker/${d.name.split(" ")[0].toUpperCase()}`,
        })),
      );
      const created = await api<Application>("/compliance/verify", {
        method: "POST",
        body: JSON.stringify({
          tender_id: tender.id,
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
          submitted_documents: references,
        }),
      });
      const failed: string[] = [];
      for (const d of wanted) {
        const s = doc(d.name);
        if (!s.file) continue;
        setBusy(`Encrypting and reading ${d.name}…`);
        const fd = new FormData();
        fd.append("file", s.file);
        fd.append("name", d.name);
        fd.append("signed", String(s.signed));
        try {
          await api(`/compliance/applications/${created.id}/documents`, { method: "POST", body: fd });
        } catch (err) {
          failed.push(`${d.name}: ${(err as Error).message}`);
        }
      }
      if (failed.length) window.alert(`The bid was saved, but some uploads failed:\n${failed.join("\n")}`);
      router.push(`/dashboard/${created.id}`);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(null);
    }
  }

  const steps = [t("step_portal"), "Portal rules", t("step_company"), t("step_documents")];
  // step 0 = bid ID, 1 = rules, 2 = company, 3 = documents + submit
  const canNext = step === 0 ? !!resolved : step === 1 ? !!tender : step === 2 ? form.company_name.trim().length > 1 : true;

  return (
    <div>
      <PageTitle title={t("nav_verify")} sub="Enter the bid ID. The portal and its rule pack are detected automatically; every evaluation is written to the audit chain." />

      <div className="card mb-6">
        <div className="label">{t("presets")}</div>
        <div className="flex flex-wrap gap-2">
          {PRESETS.map((p) => (
            <button key={p.label} className="btn-ghost py-1 text-xs" title={p.hint} onClick={() => applyPreset(p)}>{p.label}</button>
          ))}
        </div>
      </div>

      <ol className="mb-6 flex flex-wrap gap-2">
        {steps.map((s, i) => (
          <li key={s} className={`flex-1 rounded-lg px-3 py-2 text-sm font-semibold ${i === step ? "bg-brand-600 text-white" : i < step ? "bg-brand-100 text-brand-900" : "bg-slate-200 text-slate-600 dark:bg-slate-800 dark:text-slate-400"}`}>
            {i + 1}. {s}
          </li>
        ))}
      </ol>

      <div className="card space-y-4">
        {step === 0 && (
          <>
            <form
              onSubmit={async (e) => {
                e.preventDefault();
                if (await resolve(bidId)) setStep(1);
              }}
            >
              <label className="label" htmlFor="bid-id">Bid ID</label>
              <div className="flex gap-2">
                <input id="bid-id" className="input font-mono" value={bidId} onChange={(e) => { setBidId(e.target.value); setResolved(null); }} placeholder="e.g. GEM/2026/B/7401122" />
                <button className="btn-primary shrink-0">Detect portal</button>
              </div>
            </form>
            <ErrorNote error={error} />
            {formats.length > 0 && (
              <ul className="space-y-1 text-sm">
                {formats.map((f) => (
                  <li key={f.code} className="flex flex-wrap items-center gap-2"><PortalBadge code={f.code} /> <span className="font-mono text-xs">{f.example}</span> <span className="text-slate-500">{f.name}</span></li>
                ))}
              </ul>
            )}
            {tenders.length > 0 && (
              <div>
                <div className="label">Open tenders of your agency</div>
                <div className="flex flex-wrap gap-2">
                  {tenders.map((x) => (
                    <button key={x.id} className="btn-ghost py-1 text-xs" onClick={async () => { setBidId(x.tender_no); if (await resolve(x.tender_no)) setStep(1); }}>
                      <PortalBadge code={x.portal_code} /> <span className="font-mono">{x.tender_no}</span>
                    </button>
                  ))}
                </div>
              </div>
            )}
          </>
        )}

        {step === 1 && resolved && (
          <>
            <Rules r={resolved} />
            {!tender && (
              <ErrorNote error={resolved.tender ? `This tender belongs to ${resolved.tender.agency}. You can only evaluate your own agency's bids.` : "No tender with this bid ID is registered for your agency."} />
            )}
          </>
        )}

        {step === 2 && (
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
              <Hint ok={hints.mii} text={hints.mii ? `Meets the ${minimum}% minimum` : `Below the ${minimum}% minimum`} />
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
              <label className="label">Bidder device fingerprint (from the portal)</label>
              <input className="input font-mono text-xs" value={form.device_fingerprint} onChange={(e) => set("device_fingerprint", e.target.value)} />
            </div>
          </div>
        )}

        {step === 3 && (
          <div className="space-y-3">
            {wanted.map((d) => {
              const s = doc(d.name);
              return (
                <div key={d.name} className="flex flex-wrap items-center gap-3 rounded-lg border border-slate-200 p-3 dark:border-slate-700">
                  <span className="w-56 font-medium">{d.name}</span>
                  <input type="file" accept="application/pdf" aria-label={`${d.name} PDF`} className="text-xs" onChange={(e) => { const f = e.target.files?.[0]; setDoc(d.name, { file: f, present: !!f || s.present }); }} />
                  <label className="flex items-center gap-1 text-xs">
                    <input type="checkbox" checked={s.present} onChange={(e) => setDoc(d.name, { present: e.target.checked, file: e.target.checked ? s.file : undefined })} />
                    Received
                  </label>
                  <label className="flex items-center gap-1 text-xs">
                    <input type="checkbox" checked={s.signed} onChange={(e) => setDoc(d.name, { signed: e.target.checked })} />
                    Declared signed
                  </label>
                  <span className="text-[11px] text-slate-500">{s.file ? "PDF: will be encrypted and read by AI" : s.present ? "reference only (no file)" : "missing"}</span>
                </div>
              );
            })}
            <p className="text-xs text-slate-500">PDFs are encrypted with AES-256-GCM before they are stored. Sample files for the demo are in the samples folder.</p>
            <ErrorNote error={error} />
          </div>
        )}

        <div className="flex justify-between pt-2">
          <button className="btn-ghost" disabled={step === 0 || !!busy} onClick={() => setStep(step - 1)}>{t("back")}</button>
          {step < 3 ? (
            <button className="btn-primary" disabled={!canNext} onClick={() => setStep(step + 1)}>{t("next")}</button>
          ) : (
            <button className="btn-primary" disabled={!!busy || !tender} onClick={submit}>{busy ?? t("submit")}</button>
          )}
        </div>
      </div>
    </div>
  );
}

export default function VerifyPage() {
  return (
    <RequireAuth roles={["Procurement Officer"]}>
      <Wizard />
    </RequireAuth>
  );
}
