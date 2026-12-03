"""Synthetic demo PDFs (fictitious companies). Run  python samples.py  to write them to ../samples/."""
import os


def make_pdf(title: str, lines: list[str]) -> bytes:
    """A tiny, valid, single-page text PDF (standard library only)."""
    def esc(s: str) -> str:
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    ops = ["BT", "/F1 16 Tf", "56 780 Td", f"({esc(title)}) Tj", "/F1 11 Tf", "0 -34 Td"]
    for line in lines:
        ops += [f"({esc(line)}) Tj", "0 -20 Td"]
    ops.append("ET")
    stream = "\n".join(ops).encode("latin-1", "replace")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for i, obj in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (i, obj)
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % off for off in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    return bytes(out)


def balance_sheet(company: str, signer: str, signed: bool) -> bytes:
    sign = ([f"Authorised Signatory: {signer}", f"Digitally signed by {signer} on 2026-09-30"] if signed
            else ["This copy is UNSIGNED. No signature or stamp has been applied."])
    return make_pdf("AUDITED BALANCE SHEET (DEMO SAMPLE)", [
        f"Name of the Company: {company}", "Financial year ended 31 March 2026", "Total assets: Rs 4,82,15,000",
        "Total liabilities: Rs 4,82,15,000", "Turnover: Rs 9,14,40,000", "Issued by: R. Iyer and Associates, Chartered Accountants",
        "Date: 2026-09-30", *sign])


def mii_declaration(company: str, signer: str, local_pct: int) -> bytes:
    return make_pdf("MAKE IN INDIA LOCAL CONTENT DECLARATION (DEMO SAMPLE)", [
        f"Name of the Company: {company}", f"Local content: {local_pct}%", "Supplier class as per MII Order 2017",
        "Date: 2026-11-02", f"Issued by: {company}", f"Authorised Signatory: {signer}",
        f"Digitally signed by {signer} on 2026-11-02"])


def pan_card(company: str, pan: str) -> bytes:
    return make_pdf("PERMANENT ACCOUNT NUMBER CARD (DEMO SAMPLE, NOT A REAL PAN)", [
        f"Name of the Company: {company}", f"PAN: {pan}", "Date: 2015-04-18", "Issued by: Income Tax Department (sample)"])


def gst_certificate(company: str, gstin: str) -> bytes:
    return make_pdf("GST REGISTRATION CERTIFICATE (DEMO SAMPLE)", [
        f"Legal Name: {company}", f"GSTIN: {gstin}", "Date: 2018-07-01", "Issued by: Goods and Services Tax Network (sample)"])


ALL = {
    "kaveri_balance_sheet_signed.pdf": lambda: balance_sheet("Kaveri Engineering Works", "S. Raghavan", True),
    "kaveri_balance_sheet_unsigned.pdf": lambda: balance_sheet("Kaveri Engineering Works", "S. Raghavan", False),
    "deccan_pan_card.pdf": lambda: pan_card("Deccan Secure Tech", "AAKCD5521T"),
    "deccan_pan_card_wrong_number.pdf": lambda: pan_card("Deccan Secure Tech", "AAKCD9999T"),
    "deccan_gst_certificate.pdf": lambda: gst_certificate("Deccan Secure Tech", "06AAKCD5521T1Z4"),
    "orient_mii_declaration_35pct.pdf": lambda: mii_declaration("Orient Flow Controls Ltd", "Subhash Ghosh", 35),
}

if __name__ == "__main__":
    folder = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "samples")
    os.makedirs(folder, exist_ok=True)
    for name, build in ALL.items():
        with open(os.path.join(folder, name), "wb") as fh:
            fh.write(build())
    print(f"Wrote {len(ALL)} sample PDFs to {os.path.abspath(folder)}")
