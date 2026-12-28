import re
from datetime import datetime
from safety_calculator import SafetyCalculator, SEVESO_LIMITS, HSE_TOXIC_DATABASE

CAT_DEFS = {
    "H1": ("H1", "egészségi", 5, 20), "H2": ("H2", "egészségi", 50, 200),
    "H3": ("H3", "egészségi", 50, 200), "P2": ("P2", "fizikai", 10, 50),
    "P5A": ("P5a", "fizikai", 10, 50), "P5B": ("P5b", "fizikai", 50, 200),
    "P5C": ("P5c", "fizikai", 5000, 50000), "P6A": ("P6a", "fizikai", 10, 50),
    "P6B": ("P6b", "fizikai", 50, 200), "P8": ("P8", "fizikai", 50, 200),
    "E1": ("E1", "környezeti", 100, 200), "E2": ("E2", "környezeti", 200, 500),
    "O1": ("O1", "fizikai", 100, 500), "O2": ("O2", "fizikai", 50, 200),
}

def parse_scientific_number(val_str):
    if not val_str: return 0.0
    s = str(val_str).strip().replace(",", ".")
    s = re.sub(r'(\d+[\.]?\d*)\s*(?:x|\*)\s*10\^?([+-]?\d+)', r'\1e\2', s, flags=re.I)
    s = re.sub(r'(?<!\d)10\^([+-]?\d+)', r'1e\1', s)
    try: return float(s)
    except: return 0.0

def extract_inventory(text):
    inv, seen = {}, set()
    keys = {"formaldehid": ["formaldehid"], "kén-dioxid": ["kén-dioxid", "so2"], "hidrogén-klorid": ["hidrogén-klorid", "sósav", "hcl"], "klór": ["klór"], "ammónia": ["ammónia"]}
    for sk, sd in SEVESO_LIMITS.items():
        keys.setdefault(sk, [sk.lower()] + ([sd["nev"].lower()] if isinstance(sd, dict) and sd.get("nev") else []))
    for line in text.splitlines():
        cl = re.sub(r"\([^()]*\)", "", line.lower())
        m = re.search(r"([0-9]+(?:[.,][0-9]+)?)\s*(?:t|tonna)\b", cl)
        if m:
            v = float(m.group(1).replace(",", "."))
            for k, al in keys.items():
                if any(a in cl for a in al): inv[k] = v
        if line.count("|") < 6: continue
        cells = [c.strip() for c in line.split("|") if c.strip()]
        for i, cell in enumerate(cells[:-1]):
            cm = re.match(r"^(H[123]|P[1-8][ABC]?|E[12]|O[123])\b", cell.upper())
            if cm:
                cat, kg_s = cm.group(1), re.sub(r"[^\d]", "", cells[i+1])
                ton_s = re.sub(r"[^\d]", "", cells[i+2]) if i+2 < len(cells) else ""
                r_hi = int(re.sub(r"[^\d]", "", cells[i+6]) or 0) if i+6 < len(cells) else 0
                if r_hi >= 1 and ton_s and float(kg_s or 0)/1000 < CAT_DEFS[cat][3]: kg_s = str(int(ton_s)*1000)
                if kg_s and cat in CAT_DEFS and float(kg_s) > 0:
                    key = (cells[0], cells[1] if i >= 2 else "", cat, float(kg_s))
                    if key not in seen:
                        seen.add(key); sk = f"kat_{cat.lower()}"
                        n, g, a, f = CAT_DEFS[cat]
                        SEVESO_LIMITS[sk] = {"nev": n, "kat": g, "also": a, "felso": f}
                        inv[sk] = round(inv.get(sk, 0.0) + float(kg_s)/1000.0, 4)
                break
        if len(cells) >= 10 and not any(re.match(r"^(H[123]|P[1-8][ABC]?|E[12]|O[123])\b", c.upper()) for c in cells):
            for i in range(3, len(cells)-3):
                kg, al, fe = [re.sub(r"[^\d]", "", cells[j]) for j in (i, i+2, i+3)]
                if re.search(r"[a-zA-ZáéíóöőúüűÁÉÍÓÖŐÚÜŰ]{3,}", cells[1]) and len(cells[0]) <= 8 and not re.search(r"formalin|silres", cells[1], re.I) and kg and al and fe and 5 <= int(al) < int(fe) <= 50000 and float(kg) > 0:
                    key = (cells[0], cells[1], "P2R", float(kg))
                    if key not in seen:
                        seen.add(key); sk = "nev_" + re.sub(r"\W+", "_", cells[1].lower())[:24]
                        grp = "környezeti" if re.search(r"400|41[01]", line) else ("egészségi" if re.search(r"3[0137][01]", line) else "fizikai")
                        SEVESO_LIMITS[sk] = {"nev": cells[1], "kat": grp, "also": float(al), "felso": float(fe)}
                        inv[sk] = round(inv.get(sk, 0.0) + float(kg)/1000.0, 4)
                    break
    return inv

def extract_comprehensive_bevi_parameters(text, fallback_area=None):
    am = re.search(r'(\d+[\.,]?\d*)\s*(?:m2|m²)[^\.\;\n]*(?:raktár|égési|csarnok|alapterület|tűzszakasz)', text, re.I) or re.search(r'(?:alapterület|égési felület|tűzszakasz alapterülete)[^\d]{0,20}(\d+[\.,]?\d*)\s*(?:m2|m²)', text, re.I)
    fa = float(am.group(1).replace(",", ".")) if am else fallback_area
    pm = re.search(r'(?:védelmi szint|beschermingsniveau)[^\d]{0,10}([123])', text, re.I)
    pl = int(pm.group(1)) if pm else 2
    a3 = re.search(r'(?:adr\s*3|tűzveszélyes folyadék)[^\d%]{0,15}(\d+[\.,]?\d*)\s*%', text, re.I)
    a6 = re.search(r'(?:adr\s*6\.1|mérgező anyag|növényvédő)[^\d%]{0,15}(\d+[\.,]?\d*)\s*%', text, re.I)
    f6 = (float(a6.group(1).replace(",", "."))/100.0) if a6 else (0.20 if re.search(r'peszticid|növényvédő|formaldehid|kén-dioxid|hidrogén-klorid', text, re.I) else 0.0)
    ac = re.search(r'(?:hatóanyag|aktív tartalom)[^\d%]{0,15}(\d+[\.,]?\d*)\s*%', text, re.I)
    hh = bool(re.search(r'magasraktár|polcrendszer|>1\.8\s*m|1\.8\s*m\s*felett', text, re.I)) and not bool(re.search(r'kizárólag\s*talajon|<=1\.8\s*m', text, re.I))
    ef = {el: float(m.group(1).replace(",", "."))/100.0 for el, pat in [("cl", r"klór|\bcl\b"), ("s", r"kén|\bs\b"), ("n", r"nitrogén|\bn\b"), ("f", r"fluor|\bf\b")] if (m := re.search(rf"(?:{pat})[^\d%]{{0,15}}(\d+[\.,]?\d*)\s*%", text, re.I))}
    hm = re.search(r'(\d+)\s*(?:egység/év|mozgatott egység|hordó/év|ibc/év)', text, re.I)
    rd = {}
    if (bm := re.search(r'(\d+[\.,]?\d*)\s*(?:kg\s*/\s*\(?\s*m[2²]\s*\*?\s*s\s*\)?)', text, re.I)): rd["burning_rate_kg_m2_s"] = float(bm.group(1).replace(",", "."))
    for gk, pat in [("hcl", r"hcl|hidrogén-klorid"), ("so2", r"so2|kén-dioxid"), ("no2", r"no2"), ("hf", r"hf")]:
        if (gm := re.search(rf"(?:{pat})[^\d]{{0,25}}(\d+[\.,]?\d*)\s*(kg/s|g/s)", text, re.I)): rd[f"{gk}_kg_s"] = float(gm.group(1).replace(",", ".")) / (1000.0 if gm.group(2).lower()=="g/s" else 1.0)
    return {"fire_area": fa, "protection_level": pl, "adr3_fraction": (float(a3.group(1).replace(",", "."))/100.0) if a3 else 0.0, "adr61_fraction": f6, "active_fraction": (float(ac.group(1).replace(",", "."))/100.0) if ac else 0.50, "height_high": hh, "elem_fractions": ef, "handling_units": int(hm.group(1)) if hm else (500 if f6 > 0 else 0), "reported_dict": rd}

def extract_warehouse_fire_parameters(text, fallback_area=None):
    p = extract_comprehensive_bevi_parameters(text, fallback_area=fallback_area)
    return p["fire_area"], p["reported_dict"].get("burning_rate_kg_m2_s", 0.025), p["elem_fractions"], p["reported_dict"]

def build_inventory_model(full_text, doc_name="dokumentum.md"):
    raw = extract_inventory(full_text)
    ev = SafetyCalculator.evaluate_aggregation_rule(raw) if raw else None
    subs = [{"azonosito_nev": SEVESO_LIMITS.get(k, {}).get("nev", k), "anyag_kulcs": k, "mennyiseg_t": q, "kategoria": SEVESO_LIMITS.get(k, {}).get("kat", "fizikai"), "also_kuszobertek_t": SEVESO_LIMITS.get(k, {}).get("also"), "felso_kuszobertek_t": SEVESO_LIMITS.get(k, {}).get("felso")} for k, q in raw.items()]
    return {"dokumentum": doc_name, "letrehozva": datetime.now().isoformat(), "anyagok": subs, "osszegzes_szabaly": ev["osszegzesek"] if ev else {}, "reszletes_leiras": ev["reszletek"] if ev else [], "szamitott_besorolas": ev["status"] if ev else "HATÁLYON KÍVÜLI", "seveso_kotelezett": bool(ev and ev["status"] != "HATÁLYON KÍVÜLI")}

def _parse_freq(text):
    m = re.search(r"(\d+[\.,]?\d*)\s*(?:[eE]|[x×\*]\s*10\s*\^?)\s*([\-−]?\d+)", text)
    if not m: return None
    val = float(m.group(1).replace(",", ".")) * (10 ** int(m.group(2).replace("−", "-")))
    return val if 1e-12 <= val <= 1.0 else None

def build_scenarios_model(full_content, inventory_model=None, doc_name=""):
    sc, seen = [], set()
    for ln in full_content.splitlines():
        fv = _parse_freq(ln)
        if not fv or ln.lstrip().startswith(("", "•", "-")) or re.search(r"elfogadható|kritérium|határérték|alapfrekvencia", ln, re.I): continue
        if not re.search(r"tűz|robban|kifoly|kiöml|törés|szivárg|loc|b\.[12]|v\.[12]|felhő", ln, re.I): continue
        cs = [c.strip() for c in ln.split("|") if c.strip()]
        nm = (cs[0] if cs else ln.strip())[:70]
        ds = [float(x.replace(",", ".")) for x in re.findall(r"\b(\d{1,4}[\.,]?\d*)\s*m\b", ln) if 5 <= float(x.replace(",", ".")) <= 5000]
        if len(re.sub(r"[^a-zA-Z0-9áéíóöőúüűÁÉÍÓÖŐÚÜŰ]", "", nm)) >= 3 and (nm[:15], round(fv, 10)) not in seen:
            seen.add((nm[:25], round(fv, 10)))
            sc.append({"tipus": ("Raktártűz (B.1/B.2)" if re.search(r"raktártűz|b\.[12]", ln, re.I) else ("Anyagmozgatás (V.1/V.2)" if re.search(r"targonca|rakodás|v\.[12]", ln, re.I) else ("Robbanás/túlnyomás" if re.search(r"robban|bleve|vce", ln, re.I) else "Kiömlés/LOC"))), "megnevezes": nm, "gyakorisag_1_ev": fv, "hatotavolsag_m": max(ds) if ds else None, "kontextus": re.sub(r"\s+", " ", ln).strip()[:150]})
    return {"dokumentum": doc_name, "osszes_forgatokonyv": len(sc), "kumulativ_gyakorisag_1_ev": round(sum(x["gyakorisag_1_ev"] for x in sc), 9), "forgatokonyvek": sc}

def run_deterministic_analysis(section_text, current_inventory, global_warehouse_area=None):
    calc_results = []

    if current_inventory:
        inv_eval = SafetyCalculator.evaluate_aggregation_rule(current_inventory)
        calc_results.append(f"**Számított valós telephelyi státusz:** {inv_eval['status']}")
        for detail in inv_eval["reszletek"]:
            calc_results.append(f"  * {detail}")

    bevi_p = extract_comprehensive_bevi_parameters(section_text, fallback_area=global_warehouse_area)
    if bevi_p["fire_area"] and (bevi_p["elem_fractions"] or bevi_p["adr61_fraction"] > 0 or bevi_p["reported_dict"]):
        bevi_calc = SafetyCalculator.calculate_bevi_warehouse_comprehensive(
            fire_area_m2=bevi_p["fire_area"],
            elemental_fractions=bevi_p["elem_fractions"],
            adr3_fraction=bevi_p["adr3_fraction"],
            adr61_vg1_vg2_fraction=bevi_p["adr61_fraction"],
            active_ingredient_fraction=bevi_p["active_fraction"],
            storage_height_above_18m=bevi_p["height_high"],
            protection_level=bevi_p["protection_level"],
            annual_handling_units_61=bevi_p["handling_units"],
            reported_data=bevi_p["reported_dict"]
        )
        if "hiba" not in bevi_calc:
            calc_results.append(
                f"\n**Bevi / PGS 15 Kiterjesztett Raktártűz és Anyagmozgatás Audit:**\n"
                f"  * Égési alapterület: {bevi_calc['vizsgalt_felulet_m2']} m² | Védelmi szint: {bevi_p['protection_level']} | Elvárt égési sebesség (ADR 3 miatt): {bevi_calc['elvart_egesi_sebesseg_kg_m2_s']} kg/(m²s)\n"
                f"  * Teljes égési tömegáram: {bevi_calc['osszes_egesi_tomegáram_kg_s']} kg/s | Kötelező Bevi tűzfrekvencia: {bevi_calc['tuz_alapfrekvencia_ev']:.2e} /év\n"
                f"  * Számított B.1 sztöchiometrikus forráserősségek:"
            )
            for g_k, g_v in bevi_calc["szamitott_forrastermek"].items():
                calc_results.append(f"    - {g_v['megnevezes']}: {g_v['forraserosseg_kg_s']} kg/s ({g_v['forraserosseg_g_s']} g/s)")

            b2 = bevi_calc["b2_tulelo_forras"]
            calc_results.append(
                f"  * Számított B.2 túlélő mérgező forrástag (ADR 6.1, sf = {int(b2['tulelesi_hanyad_sf']*100)}%):\n"
                f"    - Kiszabaduló tiszta hatóanyag: {b2['b2_forraserosseg_kg_s']} kg/s ({b2['b2_forraserosseg_g_s']} g/s)\n"
                f"  * Szabad téri anyagmozgatási események (V.1 és V.2, {bevi_p['handling_units']} egység/év):\n"
                f"    - V.1 porszóródás: {bevi_calc['mozgatasi_frekvenciak_ev']['v1_por']}/év | V.2a folyadék kiömlés (1 edény): {bevi_calc['mozgatasi_frekvenciak_ev']['v2a_1edény']}/év\n"
                f"  * HATÓSÁGI FELÜLVIZSGÁLATI DÖNTÉSEK ÉS CÁFOLATOK:"
            )
            for a_f in bevi_calc["audit_megallapitasok"]:
                calc_results.append(f"    - {a_f}")

    z0_match = re.search(r'(?:z0|felszíni érdesség)[^\d]*(\d+[\.,]?\d*)\s*m', section_text, re.IGNORECASE)
    if z0_match:
        z0_val = float(z0_match.group(1).replace(",", "."))
        disp_audit = SafetyCalculator.audit_dispersion_parameters(z0_val)
        calc_results.append("\n**Diszperziós Modellezési Paraméterek (z0) Auditja:**")
        for find in disp_audit["vizsgalat_eredmenye"]:
            calc_results.append(f"  * {find}")

    lines = section_text.split("\n")
    parsed_scenarios = []
    for line in lines:
        sc_m = re.search(r"(LOC[-\s]?\w+|forgatókönyv\s*\d+|esemény\s*\d+)", line, re.IGNORECASE)
        freq_m = re.search(r"(?:\bfrekvencia\b|\bgyakoriság\b|\b[Ff]\b)[^\d]*?(\d+[\.,]?\d*(?:[eE][+-]?\d+|\s*(?:x|\*)\s*10\^?[-]?\d+)?)", line, re.IGNORECASE)
        fatal_m = re.search(r"(?:\bletalitás\b|\bhalálozás\b|\b[Pp]\b)[^\d]*?(\d+[\.,]?\d*)\s*(%?)", line, re.IGNORECASE)
        is_fn_line = bool(re.search(r"\bN\s*[:=]|\báldozat\b", line, re.IGNORECASE))

        if sc_m and freq_m and fatal_m and not is_fn_line:
            sc_name = sc_m.group(1).strip()
            f_val = parse_scientific_number(freq_m.group(1))
            p_val = float(fatal_m.group(1).replace(",", "."))
            if fatal_m.group(2) == "%" or p_val > 1.0: p_val = p_val / 100.0
            if f_val > 0:
                parsed_scenarios.append({"nev": sc_name, "frekvencia_ev": f_val, "letalitas_P": p_val})

    if parsed_scenarios:
        ir_eval = SafetyCalculator.evaluate_individual_risk(parsed_scenarios, location_label="Telekhatár / Lakóövezet")
        if "hiba" not in ir_eval:
            calc_results.append(
                f"\n**QRA Egyéni Kockázat (IR) Numerikus Vizsgálat (7. melléklet 1.1):**\n"
                f"  * Számított összesített IR: {ir_eval['osszesitett_egyeni_kockazat']} esemény/év\n"
                f"  * Minősítés: {ir_eval['minosites']}"
            )

    return "\n".join(calc_results)
