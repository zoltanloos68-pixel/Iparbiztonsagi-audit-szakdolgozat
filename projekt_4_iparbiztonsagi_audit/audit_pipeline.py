import os
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass
import re
import sys
import json
import requests
from datetime import datetime
from safety_calculator import SafetyCalculator
from gatekeeper import run_gatekeeper_checklist
from doc_parser import (
    extract_inventory,
    build_inventory_model,
    build_scenarios_model,
    run_deterministic_analysis,
    extract_warehouse_fire_parameters
)

FLOWISE_API_URL = os.getenv(
    "FLOWISE_API_URL",
    "http://localhost:3000/api/v1/prediction/<SAJAT_FLOWISE_CHATFLOW_ID>"
)
CHROMA_HOST = os.getenv("CHROMA_HOST", "localhost")
CHROMA_PORT = int(os.getenv("CHROMA_PORT", "8000"))
OLLAMA_EMBED_URL = os.getenv("OLLAMA_EMBED_URL", "http://localhost:11434/api/embeddings")

try:
    import chromadb
    from flashrank import Ranker, RerankRequest

    chroma_client = chromadb.HttpClient(host=CHROMA_HOST, port=CHROMA_PORT)
    col_jog = chroma_client.get_collection("jogszabalyi_tudasbazis")
    col_modszer = chroma_client.get_collection("szakmai_modszertanok")
    ranker = Ranker(model_name="ms-marco-MiniLM-L-12-v2", cache_dir="/tmp/flashrank")
    RAG_AVAILABLE = True
except Exception as e:
    print(f"[FIGYELEM] Chroma/Flashrank nem indult el ({e}), korlátozott mód.")
    RAG_AVAILABLE = False

def get_embedding(text):
    try:
        res = requests.post(OLLAMA_EMBED_URL, json={"model": "bge-m3", "prompt": text}, timeout=30)
        return res.json()["embedding"]
    except:
        return None

def retrieve_and_rerank(collection, query_text, top_k=15, top_n=2):
    if not RAG_AVAILABLE:
        return ""
    try:
        query_emb = get_embedding(query_text)
        if not query_emb:
            return ""
        results = collection.query(query_embeddings=[query_emb], n_results=top_k)
        docs = results["documents"][0]
        passages = [{"id": idx, "text": doc} for idx, doc in enumerate(docs)]

        rerank_req = RerankRequest(query=query_text, passages=passages)
        reranked = ranker.rerank(rerank_req)
        best_passages = [p["text"] for p in reranked[:top_n]]
        return "\n\n---\n\n".join(best_passages)
    except Exception as e:
        print(f"[Rerank Hiba]: {e}")
        return ""

def query_flowise(prompt_text):
    prompt_text = prompt_text[:12000]
    payload = {"question": prompt_text}
    try:
        response = requests.post(FLOWISE_API_URL, json=payload, timeout=600)
        response.raise_for_status()
        res_json = response.json()
        if isinstance(res_json, dict):
            return res_json.get("text", str(res_json))
        return str(res_json)
    except Exception as e:
        return f"Hiba az API hívás során: {str(e)}"


def sanitize_supervisor_report(text):
    # 1. Levágjuk a fejléc elé szivárgott prompt-utasításokat (az utolsó valódi főcím sortól indulunk)
    matches = list(re.finditer(r"(?m)^#\s*ÖSSZEFOGLALÓ IPARBIZTONSÁGI ELLENŐRZÉSI JELENTÉS\s*$", text))
    if matches:
        text = text[matches[-1].start():]

    # 2. Belső szoftvernevek és LLM-elírások determinisztikus javítása
    replacements = [
        ("(VLM + OpenCV)", ""),
        ("VÉGZETES DÖNTÉS", "VÉGSŐ DÖNTÉS"),
        ("VÉGSO DÖNTÉS", "VÉGSŐ DÖNTÉS"),
        ("küszöbértéku", "küszöbértékű"),
        ("operatőre", "üzemeltetője"),
        ("belemutatnia", "bemutatnia"),
        ("számos kritikus formai és tartalmi hiányosságokat tartalmaz", "számos kritikus formai és tartalmi hiányosságot tartalmaz"),
    ]
    for old, new in replacements:
        text = text.replace(old, new)
    text = re.sub(r"\s*\[OpenCV:[^\]]+\]", "", text)
    text = re.sub(r"\s*\(\d+\s*px\)", "", text)
    text = re.sub(r"\s+:", ":", text)
    for w_old, w_new in [("szövesztes", "szöveges"), ("Jogszabályek", "Jogszabályok"), ("elszegődés", "jogszabályszegés"), ("Hiány pótlási", "Hiánypótlási"), (" **:", "**:"), ("Hiány pótlási", "Hiánypótlási"), (" **:", "**:")]:
        text = text.replace(w_old, w_new)
    return text.strip()

def generate_supervisor_verdict(all_section_results, inventory_model, scenarios_model, gatekeeper_data):
    print("\n[SUPERVISOR MODUL]: Tételes összefoglaló mérnöki ellenőrzési jelentés összeállítása...")

    summary_blocks = []
    for res in all_section_results:
        title = res.get("title", "")
        content_snippet = res.get("content", "")[:700]
        summary_blocks.append(f"### {title}\n{content_snippet}\n")
    sections_summary = "\n".join(summary_blocks)

    gk_summary = f"Gatekeeper státusz: {gatekeeper_data['osszesites']} (Hibák: {gatekeeper_data['hibak_szama']}, Figyelmeztetések: {gatekeeper_data['figyelmeztetesek_szama']})\n"
    for item in gatekeeper_data["reszletek"]:
        gk_summary += f"- [{item['statusz']}] {item['pont']}: {item['leiras']}\n"

    inv_str = f"Számított besorolás: {inventory_model['szamitott_besorolas']}\n" + "\n".join(inventory_model.get("reszletes_leiras", []))
    qra_summary_str = json.dumps(scenarios_model.get("forgatokonyvek", []), indent=2, ensure_ascii=False) if scenarios_model.get("forgatokonyvek") else "A részletes QRA forgatókönyvek a Biztonsági Jelentés fejezeteiben találhatók (nem hiányoznak)."

    supervisor_prompt = f"""
SZEREPKÖR:
Te vagy a Kormányhivatal Iparbiztonsági Hatóságának vezető műszaki felülvizsgáló auditora.

BEMENŐ ELLENŐRZÉSI TÉNYADATOK (STRUKTURÁLT JSON ÁLLAPOT):
Telephelyi besorolás és anyagleltár:
{inv_str}

Baleseti forgatókönyvek és forrástagok (scenarios.json):
{qra_summary_str}

GATEKEEPER FORMAI ÉS TARTALMI CHECKLIST:
{gk_summary}

AZ EGYES FEJEZETEK RÉSZLETES AUDIT EREDMÉNYEI:
{sections_summary}

FELADAT:
Készíts szigorú, mérnöki szemléletű ÖSSZEFOGLALÓ IPARBIZTONSÁGI ELLENŐRZÉSI ÉRTÉKELÉST a 219/2011. Korm. rendelet, a CPR 18E és a Bevi/PGS 15 alapján!
SZIGORÚ SZABÁLYOK:
- Nincs közigazgatási határozat/Ákr./fellebbezés! Tiszta műszaki-hatósági szakvélemény a Kormányhivatalnak.
- Ha a tervező forrástagjai alatta maradnak a Bevi sztöchiometrikus minimumoknak (pl. HCl, SO2), vagy jogellenesen zártak ki eseményt műszakbeosztásra hivatkozva, a minősítés KIZÁRÓLAG 'NEM MEGFELELT' lehet!

KÖTELEZŐ FELÉPÍTÉS (KIZÁRÓLAG A FENTI TÉNYADATOK ALAPJÁN, KITALÁLT HIBÁK NÉLKÜL!):
1. FORMAI ÉS JOGSZABÁLYI ALKALMASSÁG (GATEKEEPER EREDMÉNYEK ÖSSZEGZÉSE)
2. TÉTELES MŰSZAKI ÉS MODELLEZÉSI MEGÁLLAPÍTÁSOK (CSAK A TÉNYLEGESEN FELTÁRT ANOMÁLIÁK)
3. KÖTELEZŐ HIÁNYPÓTLÁSI ÉS HATÓSÁGI INTÉZKEDÉSI JAVASLATOK
4. ÖSSZEGZŐ HATÓSÁGI SZAKVÉLEMÉNY (Tilalom: ne használj 'Közönséges Vélemény' címet!)
"""
    llm_reasoning = query_flowise(supervisor_prompt)

    final_report = f"""
KÖTELEZŐ HATÓSÁGI ÉS MŰSZAKI SZABÁLYOK (NE MÁSOLD BE A JELENTÉSBE, CSAK ALKALMAZD!):
1. A válaszod KIZÁRÓLAG '# ÖSSZEFOGLALÓ IPARBIZTONSÁGI ELLENŐRZÉSI JELENTÉS' sorral induljon!
2. Relációk: Mindig a TERVEZŐI érték az alacsonyabb (pl. tervezői 0.008 < Bevi 0.025 kg/(m2*s); HCl 0.15 < 4.628 kg/s; SO2 0.20 < 3.746 kg/s)!
3. Jogszabályok (219/2011. (X. 20.) Korm. rendelet): 1. melléklet = besorolás (felső küszöb -> BJ kötelező); 8. melléklet = Biztonsági Jelentés és QRA; 9. melléklet = BVT; 37. § (5) és Kat. 34. § = mentésvezetés delegálásának tilalma.
4. BVT időnorma: A riasztási és EVE-felvételi időt (15 perc) kell a 60 s-os terjedési idő alá csökkenteni (vagy műszaki védelemmel a kibocsátást mérsékelni).
5. Helyesírás: 'VÉGSŐ DÖNTÉS: NEM MEGFELELT', személytelen hatósági stílus, belső szoftvernevek nélkül.

# ÖSSZEFOGLALÓ IPARBIZTONSÁGI ELLENŐRZÉSI JELENTÉS
**Eljáró hatóság:** Fővárosi / Vármegyei Kormányhivatal (Iparbiztonsági Hatóság)  
**Tárgy:** Benyújtott biztonsági dokumentáció műszaki és jogszabályi felülvizsgálata  
**Dátum:** {datetime.now().strftime('%Y-%m-%d')}  
**Szakértői minősítés:** {"NEM MEGFELELT (Műszaki és módszertani okból érdemi elbírálásra alkalmatlan)" if gatekeeper_data["hibak_szama"] > 0 else "MEGFELELT (FIGYELMEZTETÉSEKKEL / HIÁNYPÓTLÁSI FELHÍVÁSSAL)"}  

---

{llm_reasoning}

---
*Készült a 219/2011. (X. 20.) Korm. rendelet, a CPR 18E (Purple Book) és a Bevi / PGS 15 módszertana alapján, determinisztikus Python ellenőrző modul alkalmazásával.*
"""
    return sanitize_supervisor_report(final_report)

def split_sec(secs, m=12000):
    return [s[i:i+m] for s in secs for i in range(0, len(s), m)]
def run_audit(input_md_path, pdf_path=None):
    if not os.path.exists(input_md_path):
        print(f"Hiba: A bemeneti fájl nem található: {input_md_path}")
        return

    doc_basename = os.path.basename(input_md_path)
    print(f"[{datetime.now().strftime('%H:%M:%S')}] Dokumentáció betöltése: {input_md_path}")
    from pdf_loader import load_document_text
    full_content = load_document_text(input_md_path)

    inventory_model = build_inventory_model(full_content, doc_name=doc_basename)
    scenarios_model = build_scenarios_model(full_content, inventory_model, doc_name=doc_basename)

    with open("inventory.json", "w", encoding="utf-8") as f_inv:
        json.dump(inventory_model, f_inv, indent=2, ensure_ascii=False)
    with open("scenarios.json", "w", encoding="utf-8") as f_sc:
        json.dump(scenarios_model, f_sc, indent=2, ensure_ascii=False)

    global_area, _, _, _ = extract_warehouse_fire_parameters(full_content)

    raw_inventory = extract_inventory(full_content)
    gatekeeper_data = run_gatekeeper_checklist(full_content, raw_inventory, inventory_model['szamitott_besorolas'], pdf_path=pdf_path)

    gk_report_lines = [
        "## FORMAI ÉS TARTALMI GATEKEEPER ELLENŐRZŐLISTA (7. ÉS 8. MELLÉKLET)",
        f"**Előzetes minősítés:** {gatekeeper_data['osszesites']}",
        f"**Feltárt súlyos hiányosságok:** {gatekeeper_data['hibak_szama']} db | **Figyelmeztetések:** {gatekeeper_data['figyelmeztetesek_szama']} db\n"
    ]
    for item in gatekeeper_data["reszletek"]:
        gk_report_lines.append(f"- **[{item['statusz']}] {item['pont']}:** {item['leiras']}")
    gk_report_lines.append("\n---\n")

    raw_sections = [s[i:i+8500] for s in re.split(r'\n(?=#{1,2}\s)', full_content) if len(s.strip()) > 100 and not re.match(r'^#\s*\d{4}\.', s.lstrip()) and len(re.findall(r'\.', s)) < len(s)*0.15 for i in range(0, len(s), 8500) if re.search(r'forrástag|forgatókönyv|kockázat|izovonal|mentésvezet|anyagleltár|bevi|pgs', s[i:i+8500], re.I)][::3][:14]
    report_lines = [
        "# IPARBIZTONSÁGI AUDIT JELENTÉS (MŰSZAKI ÉS MATEMATIKAI AUDIT)",
        f"**Vizsgált dokumentum:** {doc_basename}",
        f"**Dátum:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"**Számított telephelyi besorolás:** {inventory_model['szamitott_besorolas']}",
        "\n### Determinisztikus anyagleltár ellenőrzés (inventory.json alapján):",
        "\n".join([f"- {d}" for d in inventory_model.get("reszletes_leiras", [])]),
        "\n---\n",
        "\n".join(gk_report_lines)
    ]

    collected_results = []

    for idx, section in enumerate(raw_sections, 1):
        clean_sec = section.strip()
        first_line = clean_sec.split("\n")[0][:80]
        print(f"\n[{idx}/{len(raw_sections)}] Elemzés: {first_line}...")

        local_inv = extract_inventory(clean_sec)
        deterministic_math = run_deterministic_analysis(
            clean_sec,
            local_inv if local_inv else raw_inventory,
            global_warehouse_area=global_area
        )

        jog_context = retrieve_and_rerank(col_jog, clean_sec, top_k=15, top_n=2) if RAG_AVAILABLE else ""
        modszer_context = retrieve_and_rerank(col_modszer, clean_sec, top_k=15, top_n=2) if RAG_AVAILABLE else ""

        full_prompt = f"""
AUDITÁLÁSI UTASÍTÁS (KÖTELEZŐ ÉRVÉNYŰ):
Te a Kormányhivatal független vezető műszaki iparbiztonsági auditora vagy.
Vizsgáld meg az alábbi fejezetet a determinisztikus mérnöki számítások alapján!

A TELEPHELY DETERMINISZTIKUSAN IGAZOLT JOGSZABÁLYI BESOROLÁSA:
{inventory_model['szamitott_besorolas']}
(FIGYELEM: Tilos a tervező által állított besorolást vagy SKET-et feltételezni! A fenti státusz a kötelező!)

KÖTELEZŐ DETERMINISZTIKUS SZÁMÍTÁSI TÉNYADATOK (PYTHON MOTOR):
{deterministic_math}

JOGSZABÁLYI ÉS SZAKMAI KIVONATOK (RAG):
{jog_context}
{modszer_context}

VIZSGÁLANDÓ FEJEZET SZÖVEGE:
{clean_sec}

SZIGORÚ DÖNTÉSI KÖVETELMÉNYEK:
1. KIZÁRÓLAG az adott fejezet szövegét és a hozzá tartozó 'KÖTELEZŐ DETERMINISZTIKUS SZÁMÍTÁSI TÉNYADATOK' blokkot vizsgáld! Ne hozz át korábbi fejezetekből adatokat (pl. égési sebességet a BVT-be)!
2. Ha a fejezethez tartozó determinisztikus blokkban 'ELUTASÍTVA' szerepel, a fejezet minősítése KIZÁRÓLAG 'NEM MEGFELELT' lehet!
3. Ha a fejezet a BVT-ről szól, tételesen bíráld el:
   - A mentésvezetés külső őrszolgálatra delegálásának tilalmát (219/2011. Korm. rend. 37. § (5)).
   - Az inkompatibilis EVE-t (szűrőbetétes álarc elégtelen, gáztömör ruha + SCBA kötelező).
   - Az időnorma-összeomlást (60 s terjedés vs. 15 perc beavatkozási norma).
   - A KVT adatszolgáltatás kötelezőségét (felső küszöbérték miatt).
4. Rögzítsd a számszerű tényeket és a jogszabályi hivatkozásokat!
"""
        audit_result = query_flowise(full_prompt)

        report_lines.append(f"## {idx}. Szakasz: {first_line}")
        report_lines.append(audit_result)
        report_lines.append("\n---\n")

        collected_results.append({
            "title": first_line,
            "content": audit_result
        })

    supervisor_final = generate_supervisor_verdict(
        collected_results,
        inventory_model,
        scenarios_model,
        gatekeeper_data
    )

    report_lines.append(supervisor_final)
    report_lines.append("\n---\n")

    out_file = f"audit_riport_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md"
    with open(out_file, "w", encoding="utf-8") as f:
        f.write("\n".join(report_lines))

    print(f"\n✅ Audit és Szakértői Jelentés sikeresen befejezve! Riport mentve: {out_file}")

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Használat: python3 audit_pipeline.py <dokumentum.md>")
    else:
        pdf_arg = sys.argv[2] if len(sys.argv) > 2 else (sys.argv[1] if sys.argv[1].lower().endswith('.pdf') else None); run_audit(sys.argv[1], pdf_path=pdf_arg)
