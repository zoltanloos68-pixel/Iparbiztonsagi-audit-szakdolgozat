import os, sys, glob, pymupdf
from pdf_loader import load_document_text
import audit_pipeline

folder = os.path.expanduser(sys.argv[1])
files = sorted(
    f for f in glob.glob(os.path.join(folder, "*"))
    if os.path.isfile(f) and f.lower().endswith((".pdf", ".md", ".txt"))
)
if not files:
    raise SystemExit(f"Nincs feldolgozható fájl a mappában: {folder}")

merged_md, merged_pdf = "/tmp/merged_doksi.md", pymupdf.open()
parts = []
for f in files:
    print(f"[BEOLVASÁS] {os.path.basename(f)}")
    parts.append(f"\n\n<!-- FORRÁSFÁJL: {os.path.basename(f)} -->\n" + load_document_text(f))
    if f.lower().endswith(".pdf"):
        merged_pdf.insert_pdf(pymupdf.open(f))

with open(merged_md, "w", encoding="utf-8") as out:
    out.write("\n".join(parts))

pdf_target = None
if len(merged_pdf) > 0:
    pdf_target = "/tmp/merged_all.pdf"
    merged_pdf.save(pdf_target)

audit_pipeline.run_audit(merged_md, pdf_path=pdf_target)
