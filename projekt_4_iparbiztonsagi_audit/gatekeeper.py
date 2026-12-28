import re

def detect_facility_types(full_text):
    has_tank = bool(re.search(
        r"tartály|nyomástartó|gömb|csonk|csővezeték|fejtő|szivattyútelep|stabil\s+tároló|dóm",
        full_text, re.IGNORECASE
    ))
    has_warehouse = bool(re.search(
        r"raktár|csomagolt|göngyöleg|ibc|hordó|kanna|zsák|polcrendszer|pgs\s*15|darabáru|csarnok",
        full_text, re.IGNORECASE
    ))
    return has_tank, has_warehouse

def audit_bevi_warehouse_data_groups(full_text, inventory):
    findings = []
    fatal_errors = 0
    warnings = 0

    has_area = bool(re.search(r"\b\d+[\.,]?\d*\s*(?:m2|m²)\b", full_text))
    has_compartment = bool(re.search(r"tűzszakasz|compartiment|falak|tűzgátló|csarnok", full_text, re.IGNORECASE))
    if not (has_area and has_compartment):
        findings.append("Bevi 1. Adatkör (Építészet): Hiányzik a tűzszakasz (brandcompartiment) pontos alapterülete vagy lehatárolása!")
        fatal_errors += 1

    has_protection_level = bool(re.search(r"védelmi\s*szint|beschermingsniveau|sprinkler|hi-ex|habbal\s*oltó", full_text, re.IGNORECASE))
    if not has_protection_level:
        findings.append("Bevi 2. Adatkör (Védelmi szint): Nincs megjelölve a PGS 15 szerinti védelmi szint (1., 2a. vagy 3.), amely meghatározza az alapfrekvenciát!")
        fatal_errors += 1

    has_elemental = bool(re.search(r"klór|kéntartalom|nitrogén|összegképlet|elemi\s*összetétel|\bcl\b|\bs\b|\bn\b", full_text, re.IGNORECASE))
    has_b1 = bool(re.search(r"égéstermék|füstgáz|forráserősség|hcl|so2|no2", full_text, re.IGNORECASE))
    has_toxic_sub = any(s in inventory for s in ["formaldehid", "klór", "ammónia", "hidrogén-klorid", "hidrogén-fluorid"]) or bool(re.search(r"adr\s*6\.1|peszticid|méreg", full_text, re.IGNORECASE))
    has_b2 = bool(re.search(r"túlélő|survival|b\.2|elpárolg|b2|hatóanyag-kibocsátás", full_text, re.IGNORECASE))

    if not has_b1:
        findings.append("Bevi 3. Adatkör (B.1 forrástag): Hiányzik a mérgező égéstermékek (HCl, SO2, NO2) kötelező forráserősség-számítása!")
        fatal_errors += 1
    elif not has_elemental:
        findings.append("Bevi 3. Adatkör (Leltár): Hiányzik a tárolt készítmények súlyozott elemi összetétele (Cl%, S%, N%).")
        warnings += 1

    if has_toxic_sub and not has_b2:
        findings.append("SÚLYOS BEVI HIÁNYOSSÁG (B.2 forrástag): Mérgező anyagok (ADR 6.1) tárolása esetén KÖTELEZŐ a tűzben el nem égett túlélő hatóanyag (B.2 survival fraction) számítása!")
        fatal_errors += 1

    has_handling = bool(re.search(r"targonca|rakodás|átrakás|anyagmozgatás|göngyölegmozgatás|be- és kirakodás", full_text, re.IGNORECASE))
    has_v_scenarios = bool(re.search(r"v\.1|v\.2|kiszóródás|göngyölegsérülés|átszúrás|leejtés|1\s*db\s*hordó|ibc\s*sérülés", full_text, re.IGNORECASE))
    if has_toxic_sub and has_handling and not has_v_scenarios:
        findings.append("Bevi 4. Adatkör (Anyagmozgatás): Szabad téri targoncamozgatás esetén kötelező a V.1 (porszóródás) és V.2 (folyadék kiömlés) események QRA vizsgálata!")
        warnings += 1

    z0_match = re.search(r'(?:\bz0\b|felszíni\s+érdesség)\s*(?:értéke\s*)?[:=]\s*(\d+[\.,]?\d*)\s*m\b', full_text, re.I)
    if z0_match:
        z0_val = float(z0_match.group(1).replace(",", "."))
        if 0.35 < z0_val < 5.0:
            findings.append(f"Bevi 5. Adatkör (Terjedés): A megadott z0 = {z0_val} m indokolatlanul magas, telekhatáron belüli veszélyzóna-elnyomást eredményez!")
            fatal_errors += 1

    return findings, fatal_errors, warnings

def run_gatekeeper_checklist(full_text, inventory, calculated_status, pdf_path=None):
    checklist_results = []
    total_fatal = 0
    total_warnings = 0

    has_tank, has_warehouse = detect_facility_types(full_text)

    # 1. Anyagleltár és besorolás
    has_cas = bool(re.search(r"\b\d{2,7}-\d{2}-\d\b", full_text))
    inv_count = len(inventory)
    if inv_count == 0:
        checklist_results.append({
            "pont": "1. Anyagleltár és besorolás",
            "statusz": "SÚLYOS HIÁNYOSSÁG",
            "leiras": "A leltárban nem azonosítható be nevesített Seveso veszélyes anyag számszerű formában."
        })
        total_fatal += 1
    else:
        cas_info = "CAS-számok azonosítva." if has_cas else "FIGYELMEZTETÉS: Hiányoznak a tételes CAS-számok!"
        checklist_results.append({
            "pont": "1. Anyagleltár és besorolás",
            "statusz": "MEGFELELT" if has_cas else "FIGYELMEZTETÉS",
            "leiras": f"Azonosított anyagok: {inv_count} db. Számított státusz: {calculated_status}. {cas_info}"
        })
        if not has_cas: total_warnings += 1

    # 2. Raktári Bevi 5 adatkör vizsgálata
    if has_warehouse:
        bevi_f, bevi_fatal, bevi_warn = audit_bevi_warehouse_data_groups(full_text, inventory)
        total_fatal += bevi_fatal
        total_warnings += bevi_warn
        if bevi_fatal > 0:
            checklist_results.append({
                "pont": "2. Csomagolt raktári követelmények (Bevi / PGS 15)",
                "statusz": "SÚLYOS HIÁNYOSSÁG",
                "leiras": " | ".join(bevi_f)
            })
        elif bevi_warn > 0:
            checklist_results.append({
                "pont": "2. Csomagolt raktári követelmények (Bevi / PGS 15)",
                "statusz": "FIGYELMEZTETÉS",
                "leiras": " | ".join(bevi_f)
            })
        else:
            checklist_results.append({
                "pont": "2. Csomagolt raktári követelmények (Bevi / PGS 15)",
                "statusz": "MEGFELELT",
                "leiras": "A Bevi / PGS 15 szerinti 5 kötelező adatkör és eseménykészlet (B.1, B.2, V.1/V.2) hiánytalanul azonosítva."
            })

    # 3. Műszakos kizárási tilalom
    if re.search(r"(?:egy\s+műszak|munkaidőn\s+kívül)[^\.]{0,80}(?:kizár|nem\s+vesszük|nem\s+fordul)", full_text, re.IGNORECASE):
        checklist_results.append({
            "pont": "3. Tiltott eseménykizárás",
            "statusz": "SÚLYOS HIÁNYOSSÁG",
            "leiras": "Jogszabályellenes eseménykizárás műszakbeosztásra / munkaidőre hivatkozva (Purple Book / Bevi tiltás)."
        })
        total_fatal += 1
    else:
        checklist_results.append({"pont": "3. Tiltott eseménykizárás", "statusz": "MEGFELELT", "leiras": "Nem azonosítható műszakbeosztásra vagy munkaidőre hivatkozó eseménykizárás."})

    # 4. BVT szervezeti hierarchia (Robusztus delegálás-szűrő)
    delegation_issue = bool(re.search(
        r"(?:bérbeadó|biztonsági\s*szolgálat|őrszolgálat)[^\.]{0,80}(?:mentésvezet|mentés\s+irányítás)",
        full_text, re.IGNORECASE | re.DOTALL
    ))
    if delegation_issue:
        checklist_results.append({
            "pont": "4. BVT szervezeti hierarchia",
            "statusz": "SÚLYOS HIÁNYOSSÁG",
            "leiras": "Jogellenes felelősségátruházás: a mentésvezetés nem delegálható bérbeadóra vagy külső vagyonvédelmi szolgálatra!"
        })
        total_fatal += 1
    else:
        checklist_results.append({
            "pont": "4. BVT szervezeti hierarchia",
            "statusz": "MEGFELELT",
            "leiras": "A mentésvezetői hierarchia kijelölt az üzemeltetői szervezeten belül."
        })

    # 5. Egyéni védőeszköz (EVE) kompatibilitás
    inadequate_ppe = bool(re.search(r"szűrőbetétes\s+gázálarc|pormaszk|egyszerű\s+maszk", full_text, re.IGNORECASE))
    adequate_ppe = bool(re.search(r"gáztömör|vegyvédelmi\s+ruha|sűrített\s*levegős|izolációs\s+légző|scba", full_text, re.IGNORECASE))
    if inadequate_ppe and not adequate_ppe:
        checklist_results.append({
            "pont": "5. Egyéni védőeszköz (EVE) kompatibilitás",
            "statusz": "SÚLYOS HIÁNYOSSÁG",
            "leiras": "Inkompatibilis EVE: mérgező gázok és égéstermékek ellen a szűrőbetétes álarc elégtelen, gáztömör ruha és SCBA kötelező!"
        })
        total_fatal += 1
    else:
        checklist_results.append({
            "pont": "5. Egyéni védőeszköz (EVE) kompatibilitás",
            "statusz": "MEGFELELT",
            "leiras": "Megfelelő egyéni védőeszközök azonosítva."
        })

    # 6. Időnormák és terjedés szinkronja (Mindkét szórend támogatása)
    fast_cloud = bool(re.search(r"60\s*s|1\s*perc|másodperc\s*alatt\s*eléri\s*a\s*telekhatárt", full_text, re.IGNORECASE))
    slow_response = bool(re.search(
        r"(?:10|15|20)\s*perc.*?felvételi|felvételi\s*ideje.*?(?:10|15|20)\s*perc|beavatkozási\s*idő.*?(?:10|15|20)\s*perc",
        full_text, re.IGNORECASE
    ))
    if fast_cloud and slow_response:
        checklist_results.append({
            "pont": "6. Időnormák és terjedés szinkronja",
            "statusz": "SÚLYOS HIÁNYOSSÁG",
            "leiras": "Időnorma-összeomlás: A felhő 1 perc alatt eléri a telekhatárt, miközben a beavatkozási és védőruha-felvételi norma 15 perc."
        })
        total_fatal += 1
    else:
        checklist_results.append({
            "pont": "6. Időnormák és terjedés szinkronja",
            "statusz": "MEGFELELT",
            "leiras": "A terjedési dinamika és a beavatkozási időlépések között nincs nyilvánvaló ellentmondás."
        })

    # Alulbesorolás ellenőrzése a Gatekeeper 1. pontjában
    for item in checklist_results:
        if "1." in item["pont"] and "FELSŐ" in calculated_status.upper() and "biztonsági jelentés" not in full_text.lower():
            if re.search(r"(?:üzem|telephely|létesítmény)[^\.\n]{0,40}(?:alsó\s*küszöbértékű|küszöbérték\s*alatti)", full_text, re.IGNORECASE):
                item["statusz"] = "SÚLYOS HIÁNYOSSÁG"
                item["leiras"] += " | JOGELLENES ALULBESOROLÁS: A tervező alsó küszöbértéket állít, de a számított státusz FELSŐ KÜSZÖBÉRTÉKŰ (219/2011. Korm. r. 1. melléklet -> BJ kötelező)!"
                total_fatal += 1

    # PDF szövegvariánsok kiegészítő ellenőrzése (3. és 6. pont)
    if not any("3." in x["pont"] for x in checklist_results):
        if re.search(r"(?:műszak|feszültségmentesít)[^\.]{0,120}kizár", full_text, re.IGNORECASE):
            checklist_results.insert(2, {"pont": "3. Tiltott eseménykizárás", "statusz": "SÚLYOS HIÁNYOSSÁG", "leiras": "Jogszabályellenes eseménykizárás műszakbeosztásra / feszültségmentesítésre hivatkozva (Purple Book / Bevi tiltás)."})
            total_fatal += 1
    for item in checklist_results:
        if "6." in item["pont"] and item["statusz"] == "MEGFELELT":
            if re.search(r"(?:60\s*(?:s|mp|másodperc)|1\s*perc)[^\.]{0,120}telekhatár[^\.]{0,200}15\s*perc", full_text, re.IGNORECASE):
                item["statusz"] = "SÚLYOS HIÁNYOSSÁG"
                item["leiras"] = "Időnorma-összeomlás: A mérgező felhő 60 s alatt eléri a telekhatárt, miközben a felvételi/beavatkozási norma 15 perc."
                total_fatal += 1

    # 7. Helyszínrajzi és kockázati izovonalak auditja (Multimodális)
    if pdf_path:
        from spatial_auditor import audit_pdf_site_plans
        claims = " ".join(re.findall(r"[^\.\n]*(?:telekhatár|izovonal|kockázat|hatásvonal)[^\.\n]*", full_text, re.IGNORECASE))[:600]
        sp_f, sp_fatal, sp_warn = audit_pdf_site_plans(pdf_path, claims or "Telekhatáron belüli hatás.")
        total_fatal += sp_fatal; total_warnings += sp_warn
        st = "SÚLYOS HIÁNYOSSÁG" if sp_fatal > 0 else ("FIGYELMEZTETÉS" if sp_warn > 0 else "MEGFELELT")
        checklist_results.append({"pont": "7. Helyszínrajzi és kockázati izovonalak (VLM + OpenCV)", "statusz": st, "leiras": " | ".join(sp_f)})
    elif re.search(r"helyszínrajz|izovonal|térkép|kontúr", full_text, re.IGNORECASE):
        checklist_results.append({"pont": "7. Helyszínrajzi és kockázati izovonalak (VLM + OpenCV)", "statusz": "FIGYELMEZTETÉS", "leiras": "A szöveg térképmellékletre hivatkozik, de forrás PDF nem lett csatolva a vizuális audithoz."})
        total_warnings += 1

    verdict = "ELUTASÍTVA (KRITIKUS FORMAI ÉS TARTALMI HIÁNYOK)" if total_fatal > 0 else ("ELFOGADVA FIGYELMEZTETÉSEKKEL" if total_warnings > 0 else "HIÁNYTALANUL MEGFELELT")

    return {
        "osszesites": verdict,
        "hibak_szama": total_fatal,
        "figyelmeztetesek_szama": total_warnings,
        "reszletek": checklist_results
    }
