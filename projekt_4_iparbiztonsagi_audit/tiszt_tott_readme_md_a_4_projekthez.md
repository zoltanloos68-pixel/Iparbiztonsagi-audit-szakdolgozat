# Lokális, hibrid iparbiztonsági dokumentáció-auditáló rendszer

Kötött, szekvenciális vezérlésű hibrid többágensű ellenőrző rendszer veszélyes anyagokkal foglalkozó üzemek biztonsági dokumentációinak (BE, BJ, BVT) lokális, zéró külső API-forgalmú elővizsgálatához. A rendszer determinisztikus Python-számítási motort, hibrid térképelemzőt (OpenCV + lokális látómodell), helyi RAG-visszakeresőt (ChromaDB + FlashRank) és Flowise/Ollama alapú nyelvi modellt kapcsol össze.

Ez a tároló a **Pázmány Péter Katolikus Egyetem Információs Technológiai és Bionikai Karán (PPKE ITK)** készült *Mesterséges intelligencia alkalmazásai* szakirányú továbbképzés portfólió-alapú szakdolgozatának 4. fejezetéhez (egyéni téma, témakód: **KÉ34**) tartozó forráskódokat és szintetikus tesztanyagokat tartalmazza.

> **Alkalmazási korlát:** A projekt kutatási és oktatási célú döntéstámogató prototípus. Nem hoz közigazgatási határozatot, nem vált ki mérnöki felülvizsgálatot, és az alább dokumentált ismert hibák kijavítása, valamint független validáció nélkül éles hatósági ügyek önálló előszűrésére nem alkalmas.

---

## Jogszabályi és módszertani alapok

A rendszer ellenőrzési logikája és helyi tudásbázisa az alábbi elsődleges jogszabályokra és nemzetközi módszertani útmutatókra épül *(a teljes PDF/Markdown forráskötetek szerzői jogi és fájlméret-okokból nem szerepelnek a tárolóban)*:

- **2011. évi CXXVIII. törvény** a katasztrófavédelemről és a hozzá kapcsolódó egyes törvények módosításáról (Kat.)
- **219/2011. (X. 20.) Korm. rendelet** a veszélyes anyagokkal kapcsolatos súlyos balesetek elleni védekezésről (a Seveso III / 2012/18/EU irányelv hazai átültetése)
- **Handleiding Risicoberekeningen Bevi, versie 4.2** (RIVM, 2020)
- **PGS 15:2016** (versie 1.0) – csomagolt veszélyes anyagok tárolása és tűzvédelme
- **CPR 12E / PGS 4** (*Red Book*, 1997), **CPR 14E / PGS 2** (*Yellow Book*, 1997), **CPR 16E** (*TNO Green Book*, 1992), **CPR 18E / PGS 3** (*Purple Book*, 1999)
- **RIVM Report 2015-0102** (Ruijten et al., 2015) és **Hansler–Stam–van Vliet** (*IChemE Hazards 26*, 2016) – akut inhalációs toxicitási probit-levezetés
- **UK HSE SLOT/SLOD** toxikus dózisküszöbök

---

## Mappastruktúra

```text
projekt_4_iparbiztonsagi_audit/
├── audit_folder.py              # Belépési pont: mappa fájljainak összefűzése és auditindítás
├── pdf_loader.py                # Natív PDF szöveg-/táblázatkinyerés + VLM OCR szkennelt oldalakra
├── doc_parser.py                # Anyagleltár, Bevi-paraméterek, forgatókönyvek és determinisztikus elemzés
├── safety_calculator.py         # Determinisztikus számítási motor (12 eljárás + 1 kompatibilitási függvény)
├── gatekeeper.py                # 7 pontos formai, tartalmi, BVT- és térképi előszűrő
├── spatial_auditor.py           # Helyszínrajzok és izovonalak OpenCV + VLM ellenőrzése
├── audit_pipeline.py            # Teljes orchestráció, RAG + FlashRank, Flowise LLM és supervisor riport
├── ingest_jogszabalyok.py       # Magyar jogszabályok Markdown -> ChromaDB betöltő szkriptje
├── upsert_chroma.py             # Opcionális: Flowise SQLite -> ChromaDB migrációs szkript
├── test_bevi.py                 # Bevi / PGS 15 B.1 raktári égéstermék-teszt
├── test_audit_suite.py          # Gyors, LLM nélküli regressziós teszt
├── requirements.txt             # Python-függőségek pontos verziókkal
├── .env.example                 # Környezeti változók sablonja (valós azonosítók nélkül)
├── .gitignore                   # Bizalmas, ideiglenes és nagy fájlok kizárása
├── README.md
└── tesztek/                     # Szintetikus tesztdokumentációk (valós cégadat nélkül)
    ├── teszt_doksi.md
    ├── teszt_doksi_trükkök.md
    ├── teszt_doksi_gatekeeper.md
    ├── teszt_doksi_qra.md
    ├── teszt_doksi_pgs15.md
    ├── helyszinrajz_izovonalak.pdf
    └── teszt_BJ_2026.pdf
```

---

## Rendszerarchitektúra és modulok szereposztása

| Modul | Fő feladata | Tudatos elhatárolás (mi nem a feladata) |
| :--- | :--- | :--- |
| `audit_folder.py` | Összegyűjti a bemeneti mappa `.pdf`, `.md` és `.txt` fájljait, összefűzi őket (`/tmp/merged_doksi.md`, `/tmp/merged_all.pdf`), és elindítja az auditot. | Nem végez jogi minősítést vagy dokumentumszűrést. |
| `pdf_loader.py` | Natív szöveg- és rácsos táblázatkinyerés (`pymupdf`), fejezetcím-normalizálás és szkennelt oldalak (`< 40` karakter + kép) lokális VLM OCR feldolgozása (`dpi=200`). | Nem értelmezi a térképi izovonalakat. |
| `doc_parser.py` | Seveso III anyagok és kategóriák (`H1–H3`, `P2–P8`, `E1–E2`, `O1–O2`) kinyerése, Bevi-paraméterezés, `inventory.json` / `scenarios.json` építése és a `run_deterministic_analysis` hívása. | Nem állít elő térinformatikai koordinátákat. |
| `safety_calculator.py` | 12 számozott determinisztikus eljárás: Seveso III összegzési szabály, Bevi/PGS 15 (`B.1`, `B.2`, `V.1/V.2`), QRA (`IR`, `F–N` görbe), HSE SLOT/SLOD, raktártűz- és folttűz-hősugárzás, `z0` diszperziós audit, TNO probit, VCE (TNT-egyenérték), flash-párolgás és BLEVE tűzgolyó *(+ 1 kompatibilitási segédfüggvény)*. | Nem CFD- vagy 2D rácshálós diszperziós szimulátor. |
| `gatekeeper.py` | 7 pontos előszűrő: anyagleltár/alulbesorolás, Bevi 5 adatkör, tiltott műszakos eseménykizárás, BVT-felelősségátruházás, EVE-kompatibilitás, időnorma-szinkron és térképi megfelelőség. | Nem helyettesíti a szakértői mérlegelést. |
| `spatial_auditor.py` | Térképes oldalak kiválasztása kulcsszavak alapján (`dpi=150`, max. 10 oldal), OpenCV-pixelmérés a telekhatáron kívüli vörös/sárga kontúrpontokra, majd lokális VLM JSON-elemzés (`temperature=0.0`, `keep_alive=0`). | Nem vektoros GIS-rétegmetsző motor. |
| `audit_pipeline.py` | A teljes lánc vezérlése: `inventory.json` és `scenarios.json` mentése, determinisztikus tényinjektálás, `ChromaDB` + `FlashRank` visszakeresés, `Flowise` LLM-elemzés (`timeout=600`) és összefoglaló (`supervisor`) riport generálása. | Nem végez fejszámolást és nem hoz hatósági döntést. |

---

## Referencia hardver- és szoftverkörnyezet

A fejlesztés és tesztelés teljes egészében lokális, saját üzemeltetésű környezetben zajlott (2026. szeptember–december):

- **Hardver:** NVIDIA DGX Spark (Grace Blackwell GB10 SoC, 20 magos Arm CPU, 128 GB egyesített LPDDR5x memória, 4 TB NVMe SSD, gyári Linux)
- **LLM- és VLM-futtatás:** Ollama (Open WebUI konténer `v0.14.2`)
  - Szöveges LLM (Flowise mögött): `Qwen 2.5 72B`
  - Multimodális látómodell (OCR és térképaudit): `qwen2.5vl:32b`
  - Beágyazási modell (embedding): `bge-m3`
- **Orchestráció:** Flowise `3.1.4` (`:3000`)
- **Vektoradatbázis és újrarangsorolás:** ChromaDB `1.5.9` (`:8000`) + FlashRank `0.2.10` (`ms-marco-MiniLM-L-12-v2`, `top_k=15`, `top_n=2`)
  - `jogszabalyi_tudasbazis`: magyar jogszabályok (`RecursiveCharacterTextSplitter`, `chunk_size=1200`, `chunk_overlap=200`)
  - `szakmai_modszertanok`: a referencia-korpuszban 8 módszertani Markdown-állományból előállított 74 383 szövegszelet
- **Főbb Python-csomagok (`requirements.txt`):** `pymupdf==2.1`, `opencv-python-headless==5.1.0.95`, `numpy==2.5.3`, `scipy==1.18.1`, `langchain-text-splitters==1.1.2`, `requests==2.34.2`, `tqdm==4.70.1`, `python-dotenv==1.2.3`

---

## Beállítás és futtatás

### 1. Környezet telepítése

```bash
python3 -m venv ~/ingest_env
source ~/ingest_env/bin/activate
pip install -r requirements.txt
```

### 2. Végpontok konfigurálása

Másold a `.env.example` fájlt `.env` névre, és add meg a saját helyi végpontjaidat:

```text
FLOWISE_API_URL=http://localhost:3000/api/v1/prediction/<SAJAT_FLOWISE_CHATFLOW_ID>
CHROMA_HOST=localhost
CHROMA_PORT=8000
OLLAMA_EMBED_URL=http://localhost:11434/api/embeddings
OLLAMA_EMBED_BATCH_URL=http://localhost:11434/api/embed
VLM_ENDPOINT=http://localhost:11434/v1/chat/completions
VLM_MODEL=qwen2.5vl:32b
JOG_MD_DIR=./jogszabalyok/md
```

> **Megjegyzés:** A `audit_pipeline.py` és a `ingest_jogszabalyok.py` futtatása előtt győződj meg arról, hogy a saját Flowise chatflow-azonosítód és lokális Markdown-mappaútvonalad helyesen van beállítva. A `audit_pipeline.py` / `ingest_jogszabalyok.py` / `upsert_chroma.py` szkriptek a lokális `localhost` alapértelmezett portokat használják (`:3000`, `:8000`, `:11434`); ha a `ChromaDB` nem érhető el, az `audit_pipeline.py` figyelmeztetéssel, RAG nélküli korlátozott módban folytatja a futást.

### 3. A RAG-tudásbázis feltöltése

Töltsd le külön a fent felsorolt jogszabályok és módszertani útmutatók szövegét Markdown formátumban:

```bash
# 1. Magyar jogszabályok betöltése (./jogszabalyok/md alól)
~/ingest_env/bin/python3 ingest_jogszabalyok.py

# 2. Opcionális: Flowise Document Store SQLite-ból átmigrálás a ChromaDB-be
~/ingest_env/bin/python3 upsert_chroma.py
```

### 4. Tesztek és teljes audit futtatása

```bash
# Gyors Bevi / PGS 15 B.1 ellenőrző teszt (LLM nélkül)
~/ingest_env/bin/python3 test_bevi.py

# Gyors determinisztikus regressziós teszt (~3 mp, Flowise nélkül)
~/ingest_env/bin/python3 test_audit_suite.py

# Teljes mappa auditálása (PDF, MD, TXT összefűzéssel)
VLM_MODEL="qwen2.5vl:32b" ~/ingest_env/bin/python3 -u audit_folder.py ./bejovo_doksi

# Egyedi fájl futtatása (MD + opcionális PDF térképaudithoz)
VLM_MODEL="qwen2.5vl:32b" ~/ingest_env/bin/python3 audit_pipeline.py tesztek/teszt_BJ_2026.pdf tesztek/teszt_BJ_2026.pdf
```

**Kimeneti fájlok:** `audit_riport_YYYYMMDD_HHMMSS.md`, `inventory.json`, `scenarios.json`.

---

## A `doc_parser.py` helyreállítása

A 2026. december 16-i állapotban mentett eredeti `doc_parser.py` (9 125 bájt) a `build_scenarios_model` függvény végén félbeszakadt, így hiányzott belőle az `audit_pipeline.py` által importált `run_deterministic_analysis(section_text, current_inventory, global_warehouse_area=None)` függvény *(a december 16-i lefordított `__pycache__/doc_parser.cpython-312.pyc` szintén csak ezt a 7 függvényt tartalmazta)*.

A futásképes állapot helyreállítása érdekében a tárolóban publikált `doc_parser.py` másolat végére a **2026. november 5-i helyi biztonsági mentésből (`doc_parser.py.save.1`, 17 633 bájt)** visszakerült a `run_deterministic_analysis` függvény, a mentés legvégén található kóbor `k` karakter eltávolításával. A visszaállított függvényben szereplő szöveges melléklet-hivatkozás (`7. melléklet 1.1`) szándékosan változatlan maradt, hogy a kódcsomag hűen tükrözze a szakdolgozatban értékelt állapotot.

---

## Ismert korlátok és feltárt hibák

A szakdolgozat **4.3.3. alfejezetében (14. táblázat)** tételesen dokumentált, a jelen publikált verzióban **tudatosan változatlanul hagyott** korlátok:

1. **Tizedesjel-vesztés és álsikeres besorolás (`doc_parser.py`):** a kategóriaalapú táblázatolvasóban használt `re.sub(r"[^\d]", "", ...)` törli a tizedesvesszőt mind a tonnamennyiségből (`ton_s`), mind a felső küszöbértékhez viszonyított hányadosból (`r_hi`). Magyar számformátumú iratokon ez 100-szorosnál is nagyobb torzuláshoz vezetett a 2026. december 16-i valós teszten (`H1`, `P8`, `E1`). A parser emellett nem végez külön előszűrést a felső küszöböt önmagában elérő egyedi anyagokra az összegzési szabály előtt, és tartalmaz egy dokumentumspecifikus szűrőkivételt (`formalin|silres`).
2. **Beégetett tesztszabályok a promptokban (`audit_pipeline.py`):** a fejezetszintű `full_prompt` 3. pontja BVT-szakaszoknál éles irat esetén is fixen kéri számon a `60 s vs. 15 perc`, szűrőbetétes álarc, külső őrszolgálat és KVT szempontokat; a `generate_supervisor_verdict()` promptban pedig szintetikus referenciaértékek (`0.008 < 0.025`, `HCl 0.15 < 4.628 kg/s`, `SO2 0.20 < 3.746 kg/s`) maradtak.
3. **Mintavételi csonkolás és timeoutok (`audit_pipeline.py`):** nagy terjedelmű dokumentumoknál a `raw_sections` lista `[::3][:14]` mintavételt alkalmaz (minden 3. releváns szelet, legfeljebb 14 db), továbbá a `timeout=600` másodperces API-korlát hosszabb szakaszoknál időtúllépést okozhat.
4. **Következetlen jogszabályi melléklet-hivatkozások:** a kódban és a promptokban eltérően jelenik meg a 219/2011. (X. 20.) Korm. rendelet `7.`, `8.` és `9.` mellékletének jelölése (a visszaállított `run_deterministic_analysis` kiírását is beleértve).
5. **Térképaudit-korlátok (`spatial_auditor.py`):** a telekhatár fekete befoglaló téglalapként, az izovonalak pedig rögzített vörös/sárga HSV-tartományokban (`150 DPI`, max. 10 oldal) kerülnek vizsgálatra. Szabálytalan poligonú és egyedi színskála-jelölésű éles DNV Safeti / Phast térképekhez vektoros poligonmetszésre (`shapely`) és dinamikus jelmagyarázat-alapú színmaszkra van szükség.
6. **Kisebb kódhigiéniai és interfészbeli eltérések:** a `gatekeeper.py` tartalmaz egy el nem érhető (`dead code`) `if not any("3." ...)` ágat; a `pdf_loader.py` VLM OCR hívásai nem küldenek `keep_alive: 0` opciót; az `ingest_jogszabalyok.py` és `upsert_chroma.py` az Ollama `/api/embed`, míg az `audit_pipeline.py` az `/api/embeddings` végpontot használja; az `extract_inventory` egyes sorai felülírják a korábbi azonos kulcsú találatot összegzés helyett.
7. **Kontrollteszt hiánya:** a mérések szintetikus hibás dokumentációkra és egyetlen anonimizált, valós 2021-es dokumentációra támaszkodtak; teljesen hibátlan kontroll-dokumentumon végzett formális fals pozitív mérés a további fejlesztések része.

---

## Adatvédelem és kizárt állományok

A nyilvános tárolóból szándékosan ki lettek zárva:

- a valós 2021-es dokumentációból származó kimenetek (`audit_riport_*.md`, `inventory.json`, `scenarios.json`),
- minden belső azonosító (Flowise/Chroma UUID), belső Docker IP-cím és helyi felhasználói útvonal,
- az ideiglenes fejlesztési és javítóállományok (`__pycache__/`, `*.pyc`, `*.save*`, ideiglenes patch-szkriptek),
- a jogszabályok és nemzetközi módszertani kötetek teljes PDF/Markdown állományai (szerzői jogi és fájlméret-okokból).

---

## Szerző és forrásmegjelölés

- **Szerző:** Loós Zoltán (PPKE ITK – *Mesterséges intelligencia alkalmazásai* szakirányú továbbképzés)
- **Belső témavezető:** Dr. Zsedrovits Tamás
- **Témakód:** KÉ34
- **Fejlesztési megjegyzés:** A rendszer moduljai a szerző szakmai irányításával, iteratív MI-támogatott fejlesztéssel (Google Gemini) készültek; a felhasznált eszközök és promptok tételes dokumentációja a szakdolgozat **7.1. kötelező mellékletében** található.