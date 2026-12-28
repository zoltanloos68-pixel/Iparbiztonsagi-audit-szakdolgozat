import os, re, base64, requests
import pymupdf

VLM_ENDPOINT = os.getenv("VLM_ENDPOINT", "http://localhost:11434/v1/chat/completions")
VLM_MODEL = os.getenv("VLM_MODEL", "qwen2.5vl:32b")

def ocr_scanned_page(page):
    pix = page.get_pixmap(dpi=200)
    b64 = base64.b64encode(pix.tobytes("png")).decode("utf-8")
    payload = {
        "model": VLM_MODEL, "temperature": 0.0,
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": "Olvasd ki pontosan a dokumentumoldal teljes magyar nyelvű szövegét és táblázatait! Csak a kinyert szöveget add vissza."},
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}}
        ]}]
    }
    try:
        r = requests.post(VLM_ENDPOINT, json=payload, timeout=120)
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"]
    except Exception as e:
        return f"[FIGYELMEZTETÉS: Szkennelt oldal, VLM OCR sikertelen: {e}]"

def format_page_tables(page):
    out = []
    try:
        for t in page.find_tables():
            for row in t.extract():
                cells = [re.sub(r"\s+", " ", (c or "")).strip() for c in row]
                if any(cells):
                    out.append(" | ".join(cells))
    except Exception:
        pass
    return "\n".join(out)

def normalize_pdf_headings(text, toc):
    toc_titles = {t[1].strip() for t in toc if len(t) >= 2 and t[0] == 1}
    lines = []
    for line in text.splitlines():
        s = line.strip()
        is_ch = s in toc_titles or re.match(
            r"^(?:\d+\.?\s*Fejezet\b|\d+\.\s+[A-ZÁÉÍÓÖŐÚÜŰ][a-záéíóöőúüűA-ZÁÉÍÓÖŐÚÜŰ\s,\-\(\)]{4,60})$", s
        )
        if is_ch and not s.startswith("#"):
            s = f"# {s}"
        lines.append(s)
    return "\n".join(lines)

def load_document_text(file_path):
    if not file_path.lower().endswith(".pdf"):
        with open(file_path, "r", encoding="utf-8") as f:
            return f.read()
    doc = pymupdf.open(file_path)
    toc = doc.get_toc()
    pages_txt, scanned = [], []
    for idx, page in enumerate(doc):
        txt = page.get_text("text").strip()
        if len(txt) < 40 and page.get_images():
            scanned.append(idx + 1)
            txt = ocr_scanned_page(page)
        tbl = format_page_tables(page)
        combined = f"{txt}\n\n[TÁBLÁZATOS ADATOK - {idx+1}. OLDAL]\n{tbl}" if tbl else txt
        pages_txt.append(combined)
    if scanned:
        print(f"[PDF] Szkennelt oldalak észlelve (OCR futtatva): {scanned}")
    return normalize_pdf_headings("\n\n".join(pages_txt), toc)
