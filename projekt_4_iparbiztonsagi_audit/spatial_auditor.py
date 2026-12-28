import os, gc, base64, json, requests
import cv2, pymupdf, numpy as np

VLM_ENDPOINT = os.getenv("VLM_ENDPOINT", "http://localhost:11434/v1/chat/completions")
VLM_MODEL = os.getenv("VLM_MODEL", "qwen2.5vl:32b")

def extract_map_pages(pdf_path, dpi=150):
    doc = pymupdf.open(pdf_path)
    pages = []
    kw = ["izovonal", "lépték", "10^-5", "10^-6", "erpg", "helyszínrajz", "kockázati kontúr"]
    for i, page in enumerate(doc):
        txt = page.get_text("text").lower()
        if not any(k in txt for k in kw):
            continue
        large_imgs = [im for im in page.get_images(full=True) if im[2] > 500 and im[3] > 400]
        if len(page.get_drawings()) < 3 and not large_imgs:
            continue
        out_png = f"/tmp/audit_map_p{i+1}.png"
        pix = page.get_pixmap(dpi=dpi)
        pix.save(out_png)
        del pix
        pages.append({"page": i + 1, "path": out_png, "low_res": any(im[2] < 600 for im in large_imgs)})
    doc.close(); gc.collect()
    return pages[:10]

def analyze_opencv_geometry(image_path):
    img = cv2.imread(image_path)
    if img is None: return {}
    h, w = img.shape[:2]
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    dark = cv2.inRange(hsv, np.array([0, 0, 0]), np.array([180, 60, 70]))
    dark[int(h * 0.85):, :] = 0
    cnts, _ = cv2.findContours(cv2.dilate(dark, np.ones((15, 15), np.uint8)), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    site_mask = np.zeros((h, w), dtype=np.uint8)
    rects = [cv2.boundingRect(c) for c in cnts if cv2.contourArea(c) > 0.08 * h * w]
    if rects:
        bx, by, bw, bh = max(rects, key=lambda r: r[2] * r[3])
        cv2.rectangle(site_mask, (max(0, bx - 10), max(0, by - 10)), (min(w, bx + bw + 10), min(h, by + bh + 10)), 255, -1)
    outside = cv2.bitwise_not(site_mask) if rects else None
    red_m = cv2.inRange(hsv, np.array([0, 120, 70]), np.array([10, 255, 255])) | cv2.inRange(hsv, np.array([170, 120, 70]), np.array([180, 255, 255]))
    yel_m = cv2.inRange(hsv, np.array([15, 100, 100]), np.array([35, 255, 255]))
    red_m[int(h * 0.85):, :] = 0; yel_m[int(h * 0.85):, :] = 0
    res = {"site_detected": bool(rects), "red_outside_px": int(cv2.countNonZero(cv2.bitwise_and(red_m, outside))) if outside is not None else 0, "yel_outside_px": int(cv2.countNonZero(cv2.bitwise_and(yel_m, outside))) if outside is not None else 0}
    del img, hsv, dark, site_mask; gc.collect()
    return res

def query_vlm_map(image_path, claims, cv_g):
    with open(image_path, "rb") as f: b64 = base64.b64encode(f.read()).decode("utf-8")
    fact = "Elemezd a jelmagyarázatot, a telekhatárt és a 10^-5, illetve 10^-6/év kockázati izovonalak helyzetét."
    schema = '{"olvashato_jelmagyarazat": bool, "ir_10_5_telekhataron_kivul": bool, "ir_10_6_lakoteruletet_erint": bool, "szoveg_terkep_ellentmondas": bool, "indoklas": "string"}'
    prompt = f"Iparbiztonsági térképelemző vagy. {fact} Állítás: {claims[:400]}. Csak JSON: {schema}"
    r = requests.post(VLM_ENDPOINT, json={"model": VLM_MODEL, "temperature": 0.0, "keep_alive": 0, "response_format": {"type": "json_object"}, "messages": [{"role": "user", "content": [{"type": "text", "text": prompt}, {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}}]}]}, timeout=180)
    r.raise_for_status()
    return json.loads(r.json()["choices"][0]["message"]["content"])

def audit_pdf_site_plans(pdf_path, claims="A kockázati izovonalak nem lépik át a telekhatárt."):
    pages = extract_map_pages(pdf_path)
    print(f"[TÉRKÉPAUDIT] Azonosított térképes oldalak: {[p['page'] for p in pages]}")
    findings, fatal, warn = [], 0, 0
    if not pages: return ["Helyszínrajz: A PDF nem tartalmazott kulcsszóval azonosítható kockázati izovonal-térképet."], 0, 1
    for p in pages:
        if p["low_res"]: findings.append(f"Oldal {p['page']}: ELUTASÍTVA – Alacsony felbontású térkép."); fatal += 1
        cv_g = analyze_opencv_geometry(p["path"])
        try:
            v = query_vlm_map(p["path"], claims, cv_g)
            y_out = cv_g.get("yel_outside_px", 0) > 500; r_out = cv_g.get("red_outside_px", 0) > 2500 and y_out
            if not v.get("olvashato_jelmagyarazat", False): findings.append(f"Oldal {p['page']}: FIGYELMEZTETÉS – Bizonytalan jelmagyarázat/lépték."); warn += 1
            if v.get("ir_10_5_telekhataron_kivul", False) or r_out: findings.append(f"Oldal {p['page']}: ELUTASÍTVA – A 10^-5/év izovonal átlépi a telekhatárt!"); fatal += 1
            if v.get("ir_10_6_lakoteruletet_erint", False): findings.append(f"Oldal {p['page']}: ELUTASÍTVA – A 10^-6/év kontúr lakóterületet/védendő objektumot érint!"); fatal += 1
            if ((r_out or y_out) and "nem lép" in claims.lower()): findings.append(f"Oldal {p['page']}: ELUTASÍTVA – Szöveg–térkép ellentmondás: {v.get('indoklas','')}"); fatal += 1
        except Exception as e: findings.append(f"Oldal {p['page']}: FIGYELMEZTETÉS – VLM hiba ({e})."); warn += 1
    return findings, fatal, warn
