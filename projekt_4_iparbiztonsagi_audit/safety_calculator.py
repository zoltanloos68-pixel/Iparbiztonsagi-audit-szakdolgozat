import math
from scipy.stats import norm

# ==============================================================================
# 1. ADATBÁZISOK: JOGSZABÁLYI KÜSZÖBÖK ÉS ANYAGI ÁLLANDÓK
# ==============================================================================

# SEVESO III / 219/2011. (X. 20.) Korm. rendelet 1. melléklet 2. táblázat
SEVESO_LIMITS = {
    "klór": {"also": 10.0, "felso": 25.0, "kat": "egészségi", "nev": "Klór (CAS 7782-50-5)"},
    "ammónia": {"also": 50.0, "felso": 200.0, "kat": "egészségi", "nev": "Ammónia (CAS 7664-41-7)"},
    "hidrogén-fluorid": {"also": 5.0, "felso": 20.0, "kat": "egészségi", "nev": "HF (CAS 7664-39-3)"},
    "hidrogén-klorid": {"also": 25.0, "felso": 250.0, "kat": "egészségi", "nev": "HCl (CAS 7647-01-0)"},
    "kén-dioxid": {"also": 20.0, "felso": 50.0, "kat": "egészségi", "nev": "SO2 (CAS 7446-09-5)"},
    "nitrogén-dioxid": {"also": 50.0, "felso": 200.0, "kat": "egészségi", "nev": "NO2 (CAS 10102-44-0)"},
    "formaldehid": {"also": 5.0, "felso": 50.0, "kat": "egészségi", "nev": "Formaldehid (CAS 50-00-0)"},
    "lpg": {"also": 50.0, "felso": 200.0, "kat": "fizikai", "nev": "LPG / PB-gáz"},
    "propán": {"also": 50.0, "felso": 200.0, "kat": "fizikai", "nev": "Propán (CAS 74-98-6)"},
    "bután": {"also": 50.0, "felso": 200.0, "kat": "fizikai", "nev": "Bután (CAS 106-97-8)"},
    "hidrogén": {"also": 5.0, "felso": 50.0, "kat": "fizikai", "nev": "Hidrogén (CAS 1333-74-0)"},
    "metán": {"also": 50.0, "felso": 200.0, "kat": "fizikai", "nev": "Földgáz / Metán (CAS 74-82-8)"}
}

# TNO Green Book: Toxikus probit állandók
PROBIT_DATABASE = {
    "klór": {"nev": "Klór (Cl2)", "a": -8.29, "b": 0.92, "n": 2.0, "erpg3_mg_m3": 59.0},
    "ammónia": {"nev": "Ammónia (NH3)", "a": -35.9, "b": 1.85, "n": 2.0, "erpg3_mg_m3": 520.0},
    "foszgén": {"nev": "Foszgén (COCl2)", "a": -19.27, "b": 3.69, "n": 1.0, "erpg3_mg_m3": 6.0}
}

# UK HSE SLOT / SLOD Adatbázis (T = C^n * t)
HSE_TOXIC_DATABASE = {
    "hidrogén-fluorid": {"nev": "HF", "n": 1.0, "slot": 1.2e4, "slod": 4.1e4},
    "formaldehid": {"nev": "HCHO", "n": 1.0, "slot": 5700.0, "slod": 8100.0},
    "nitrogén-dioxid": {"nev": "NO2", "n": 2.0, "slot": 9.6e4, "slod": 6.24e5},
    "kén-dioxid": {"nev": "SO2", "n": 2.0, "slot": 4.655e6, "slod": 7.448e7},
    "hidrogén-klorid": {"nev": "HCl", "n": 1.0, "slot": 2.37e4, "slod": 7.65e4}
}

# CPR 14E (Yellow Book): Égési termodinamikai állandók
COMBUSTION_DATABASE = {
    "propán": {"dh_c": 46.3e6, "rho_l": 500.0, "cp_l": 2500.0, "dh_v": 426e3, "tb": 231.1, "m_inf": 0.099},
    "bután": {"dh_c": 45.7e6, "rho_l": 580.0, "cp_l": 2400.0, "dh_v": 386e3, "tb": 272.7, "m_inf": 0.078},
    "metán": {"dh_c": 50.0e6, "rho_l": 422.0, "cp_l": 3500.0, "dh_v": 510e3, "tb": 111.7, "m_inf": 0.078},
    "lpg": {"dh_c": 46.0e6, "rho_l": 540.0, "cp_l": 2450.0, "dh_v": 400e3, "tb": 250.0, "m_inf": 0.088},
    "ammónia": {"dh_c": 18.6e6, "rho_l": 682.0, "cp_l": 4700.0, "dh_v": 1371e3, "tb": 239.8, "m_inf": 0.015}
}

TNT_ENERGY_J_KG = 4.686e6


# ==============================================================================
# 2. DETERMINISZTIKUS SZÁMÍTÁSI MOTOR
# ==============================================================================

class SafetyCalculator:

    # 2.1. SEVESO III Összegzési szabály
    @staticmethod
    def evaluate_aggregation_rule(inventory_dict):
        cats = {"egészségi": {"also": 0.0, "felso": 0.0}, "fizikai": {"also": 0.0, "felso": 0.0}}
        details = []

        for sub, qty in inventory_dict.items():
            k = sub.lower().strip()
            if k in SEVESO_LIMITS:
                d = SEVESO_LIMITS[k]
                r_a = qty / d["also"]
                r_f = qty / d["felso"]
                cats.setdefault(d["kat"],{"also":0.0,"felso":0.0})["also"] += r_a
                cats.setdefault(d["kat"],{"also":0.0,"felso":0.0})["felso"] += r_f
                details.append(f"{d['nev']}: {qty} t -> Alsó: {r_a:.2f}, Felső: {r_f:.2f}")

        is_felso = any(c["felso"] >= 1.0 for c in cats.values())
        is_also = any(c["also"] >= 1.0 for c in cats.values())
        is_sket = any(c["also"] >= 0.25 for c in cats.values())

        if is_felso:
            status = "FELSŐ KÜSZÖBÉRTÉKŰ (BJ kötelezett - Kockázatalapú minősítés / QRA)"
        elif is_also:
            status = "ALSÓ KÜSZÖBÉRTÉKŰ (BE kötelezett - Kockázatalapú minősítés / QRA)"
        elif is_sket:
            status = "KÜSZÖBÉRTÉK ALATTI (SKET kötelezett - Következményalapú minősítés)"
        else:
            status = "HATÁLYON KÍVÜLI"

        return {"status": status, "osszegzesek": cats, "reszletek": details}

    # 2.2. BEVI / PGS 15 KITERJESZTETT RAKTÁRI AUDIT MODUL (B.1, B.2, V.1, V.2)
    @staticmethod
    def calculate_bevi_warehouse_comprehensive(
        fire_area_m2,
        elemental_fractions,
        adr3_fraction=0.0,
        adr61_vg1_vg2_fraction=0.0,
        active_ingredient_fraction=1.0,
        storage_height_above_18m=True,
        protection_level=2,
        annual_handling_units_61=0,
        specific_burning_rate_kg_m2_s=None,
        reported_data=None
    ):
        """
        Teljes Bevi / PGS 15 raktári audit modul:
        - B.1: Mérgező égéstermékek (HCl, SO2, NO2, HF)
        - B.2: Túlélő mérgező anyag (survival fraction)
        - V.1 / V.2: Szabad téri anyagmozgatási események
        - Alapfrekvencia audit védelmi szint (beschermingsniveau) szerint
        """
        if fire_area_m2 <= 0:
            return {"hiba": "A raktár alapterülete kizárólag pozitív érték lehet."}

        findings = []
        is_compliant = True

        # 1. Égési sebesség Bevi logikája (ADR 3 arány vizsgálata)
        if adr3_fraction > 1.0:
            adr3_fraction /= 100.0
        expected_burn_rate = 0.100 if adr3_fraction >= 0.10 else 0.025

        if specific_burning_rate_kg_m2_s is not None:
            actual_burn_rate = float(specific_burning_rate_kg_m2_s)
        else:
            actual_burn_rate = expected_burn_rate

        if actual_burn_rate < (expected_burn_rate * 0.8):
            findings.append(
                f"ELUTASÍTVA: Fajlagos égési sebesség ({actual_burn_rate} kg/(m²s)) indokolatlanul alacsony! "
                f"Elvárt Bevi minimum: {expected_burn_rate} kg/(m²s) (ADR 3 arány: {int(adr3_fraction*100)}%)."
            )
            is_compliant = False
        else:
            findings.append(f"ELFOGADVA: Égési sebesség ({actual_burn_rate} kg/(m²s)) elfogadva.")

        total_burn_kg_s = fire_area_m2 * actual_burn_rate

        # 2. B.1 Forrástagok: Sztöchiometrikus égéstermékek
        chem_factors = {
            "hcl": {"nev": "HCl", "elem": "cl", "szorzo": 1.0285, "eta": 1.0},
            "so2": {"nev": "SO2", "elem": "s", "szorzo": 1.998, "eta": 1.0},
            "hf":  {"nev": "HF", "elem": "f", "szorzo": 1.053, "eta": 1.0},
            "no2": {"nev": "NO2", "elem": "n", "szorzo": 3.284, "eta": 0.10}
        }
        b1_source_terms = {}
        for g_k, d in chem_factors.items():
            w = float(elemental_fractions.get(d["elem"], 0.0))
            if w > 1.0:
                w /= 100.0
            q_kg_s = total_burn_kg_s * w * d["szorzo"] * d["eta"]
            b1_source_terms[g_k] = {
                "megnevezes": d["nev"],
                "elemi_tomegtort": round(w, 4),
                "forraserosseg_kg_s": round(q_kg_s, 3),
                "forraserosseg_g_s": round(q_kg_s * 1000.0, 1)
            }

        # 3. B.2 Forrástag: Túlélő mérgező hatóanyag (Survival fraction)
        sf = 0.10 if storage_height_above_18m else 0.01
        w_61 = adr61_vg1_vg2_fraction if adr61_vg1_vg2_fraction <= 1.0 else adr61_vg1_vg2_fraction / 100.0
        w_act = active_ingredient_fraction if active_ingredient_fraction <= 1.0 else active_ingredient_fraction / 100.0
        q_b2_kg_s = total_burn_kg_s * w_61 * w_act * sf

        b2_source_data = {
            "adr61_arany": round(w_61, 3),
            "aktiv_hatanyag_arany": round(w_act, 3),
            "tarolasi_magassag": ">1.8 m (sf=10%)" if storage_height_above_18m else "<=1.8 m (sf=1%)",
            "tulelesi_hanyad_sf": sf,
            "b2_forraserosseg_kg_s": round(q_b2_kg_s, 3),
            "b2_forraserosseg_g_s": round(q_b2_kg_s * 1000.0, 1)
        }

        # 4. Tűzvédelmi szint és alapfrekvencia audit
        expected_fire_freq = 1.8e-4 if int(protection_level) == 3 else 8.8e-4

        # 5. Szabad téri anyagmozgatási események (V.1 és V.2) frekvenciái
        annual_units = float(annual_handling_units_61)
        v1_freq = annual_units * 1.0e-5
        v2a_freq = annual_units * 0.9e-5
        v2b_freq = annual_units * 0.1e-5

        # 6. Tervezői állítások számszerű ellenőrzése
        if reported_data:
            rep_burn = reported_data.get("burning_rate_kg_m2_s")
            if rep_burn and float(rep_burn) < (expected_burn_rate * 0.8):
                findings.append(
                    f"ELUTASÍTVA: Tervezői fajlagos égési sebesség ({rep_burn} kg/(m²s)) túl alacsony! "
                    f"Elvárt: {expected_burn_rate} kg/(m²s)."
                )
                is_compliant = False

            rep_hcl = reported_data.get("hcl_kg_s")
            if rep_hcl is not None:
                calc_hcl = b1_source_terms["hcl"]["forraserosseg_kg_s"]
                if float(rep_hcl) < (calc_hcl * 0.75):
                    findings.append(
                        f"ELUTASÍTVA: Tervezői HCl forráserősség ({rep_hcl} kg/s) alatta marad a Bevi B.1 értéknek ({calc_hcl} kg/s)!"
                    )
                    is_compliant = False

            rep_so2 = reported_data.get("so2_kg_s")
            if rep_so2 is not None:
                calc_so2 = b1_source_terms["so2"]["forraserosseg_kg_s"]
                if float(rep_so2) < (calc_so2 * 0.75):
                    findings.append(
                        f"ELUTASÍTVA: Tervezői SO2 forráserősség ({rep_so2} kg/s) alatta marad a Bevi B.1 értéknek ({calc_so2} kg/s)!"
                    )
                    is_compliant = False

            rep_freq = reported_data.get("fire_frequency_per_year")
            if rep_freq and float(rep_freq) < (expected_fire_freq * 0.8):
                findings.append(
                    f"ELUTASÍTVA: A megadott tűzfrekvencia ({rep_freq}/év) indokolatlanul alacsonyabb a Bevi védelmi szint {protection_level} értékénél ({expected_fire_freq}/év)!"
                )
                is_compliant = False

            if w_61 > 0 and reported_data.get("b2_source_term_kg_s") is None:
                findings.append(
                    f"ELUTASÍTVA: ADR 6.1 (mérgező) anyagok jelenléte mellett a B.2 forgatókönyv (túlélő hatóanyag: {round(q_b2_kg_s, 3)} kg/s) elhallgatásra került!"
                )
                is_compliant = False

        return {
            "vizsgalt_felulet_m2": fire_area_m2,
            "elvart_egesi_sebesseg_kg_m2_s": expected_burn_rate,
            "alkalmazott_egesi_sebesseg_kg_m2_s": actual_burn_rate,
            "osszes_egesi_tomegáram_kg_s": round(total_burn_kg_s, 2),
            "szamitott_forrastermek": b1_source_terms,
            "b2_tulelo_forras": b2_source_data,
            "tuz_alapfrekvencia_ev": expected_fire_freq,
            "mozgatasi_frekvenciak_ev": {
                "v1_por": f"{v1_freq:.2e}",
                "v2a_1edény": f"{v2a_freq:.2e}",
                "v2b_2edény": f"{v2b_freq:.2e}"
            },
            "megfeleloseg": is_compliant,
            "audit_megallapitasok": findings
        }

    # Kompatibilitási híd a korábbi doc_parser hívásokhoz
    @staticmethod
    def calculate_warehouse_toxic_combustion(fire_area_m2, elemental_fractions,
                                             specific_burning_rate_kg_m2_s=0.020,
                                             reported_release_rates=None):
        reported_dict = {}
        if reported_release_rates:
            for k, v in reported_release_rates.items():
                clean_k = k.lower().replace("_kg_s", "").strip() + "_kg_s"
                reported_dict[clean_k] = v
        if specific_burning_rate_kg_m2_s:
            reported_dict["burning_rate_kg_m2_s"] = specific_burning_rate_kg_m2_s

        return SafetyCalculator.calculate_bevi_warehouse_comprehensive(
            fire_area_m2=fire_area_m2,
            elemental_fractions=elemental_fractions,
            specific_burning_rate_kg_m2_s=specific_burning_rate_kg_m2_s,
            reported_data=reported_dict
        )

    # 2.3. QRA Egyéni kockázat (IR)
    @staticmethod
    def evaluate_individual_risk(scenarios_list, location_label="telekhatár / lakóterület"):
        if not scenarios_list:
            return {"hiba": "A forgatókönyv-lista üres."}

        total_ir = 0.0
        details = []

        for sc in scenarios_list:
            name = sc.get("nev", "LOC")
            freq = float(sc.get("frekvencia_ev", 0.0))
            p_fatal = float(sc.get("letalitas_P", 0.0))
            if p_fatal > 1.0:
                p_fatal = p_fatal / 100.0

            sc_ir = freq * p_fatal
            total_ir += sc_ir
            details.append({"forgatokonyv": name, "frekvencia": f"{freq:.2e}", "letalitas": round(p_fatal, 4), "resz_kockazat": f"{sc_ir:.2e}"})

        if total_ir > 1.0e-5:
            minosites = "NEM ELFOGADHATÓ (IR > 10^-5/év) - Tevékenység megtagadása kötelező!"
            status_code = "NEM_ELFOGADHATO"
        elif total_ir >= 1.0e-6:
            minosites = "FELTÉTELLEL ELFOGADHATÓ (10^-6 <= IR <= 10^-5/év) - Kiegészítő védelem kötelező!"
            status_code = "FELTETELES"
        else:
            minosites = "ELFOGADHATÓ (IR < 10^-6/év) - Kockázati izovonal teljesül."
            status_code = "ELFOGADHATO"

        return {
            "vizsgalt_helyszin": location_label,
            "osszesitett_egyeni_kockazat": f"{total_ir:.2e}",
            "egyeni_kockazat_ertek": total_ir,
            "minosites": minosites,
            "statusz_kod": status_code,
            "forgatokonyvek": details
        }

    # 2.4. QRA Társadalmi kockázat (F-N Görbe)
    @staticmethod
    def evaluate_societal_risk(fn_data_points):
        if not fn_data_points:
            return {"hiba": "Nincsenek F-N adatok."}

        parsed = []
        for p in fn_data_points:
            nv = int(p.get("aldozatok_N", p.get("N", 0)))
            fv = float(p.get("frekvencia_ev", p.get("f", 0.0)))
            nm = p.get("nev", f"N={nv}")
            if nv > 0 and fv > 0:
                parsed.append({"nev": nm, "N": nv, "f": fv})

        if not parsed:
            return {"hiba": "Nincs érvényes baleseti adat (N>0 és f>0)."}

        unique_n = sorted(list(set(e["N"] for e in parsed)))
        curve_evals = []
        worst_status = "ELFOGADHATO"

        for nt in unique_n:
            cum_f = sum(e["f"] for e in parsed if e["N"] >= nt)
            f_upper = 1.0e-3 * (nt ** -2)
            f_lower = 1.0e-5 * (nt ** -2)

            if cum_f > f_upper:
                pt_status = "NEM ELFOGADHATÓ (F-N görbe a felső határvonal felett!)"
                worst_status = "NEM_ELFOGADHATO"
            elif cum_f >= f_lower:
                pt_status = "FELTÉTELLEL ELFOGADHATÓ (ALARP sáv)"
                if worst_status != "NEM_ELFOGADHATO":
                    worst_status = "FELTETELES"
            else:
                pt_status = "ELFOGADHATÓ (Alsó határvonal alatt)"

            curve_evals.append({
                "N_aldozat_kuszob": nt,
                "kumulalt_frekvencia_F": f"{cum_f:.2e}",
                "felso_kuszob_10_3": f"{f_upper:.2e}",
                "also_kuszob_10_5": f"{f_lower:.2e}",
                "ertekelés": pt_status
            })

        if worst_status == "NEM_ELFOGADHATO":
            overall_verdict = "NEM MEGFELELT: F-N görbe a felső határvonal (10^-3 * N^-2) felett!"
        elif worst_status == "FELTETELES":
            overall_verdict = "FELTÉTELLEL ELFOGADHATÓ: F-N görbe az ALARP sávba esik."
        else:
            overall_verdict = "MEGFELELT: A társadalmi kockázat elfogadható."

        return {
            "osszesitett_eredmeny": overall_verdict,
            "statusz_kod": worst_status,
            "gorbe_pontok": curve_evals
        }

    # 2.5. HSE SLOT / SLOD Dózis
    @staticmethod
    def calculate_hse_toxic_dose(substance_key, concentration_ppm, duration_min):
        k = substance_key.lower().strip()
        alias_map = {"hf": "hidrogén-fluorid", "hcl": "hidrogén-klorid", "no2": "nitrogén-dioxid", "so2": "kén-dioxid", "formaldehid": "formaldehid"}
        lk = alias_map.get(k, k)

        if lk not in HSE_TOXIC_DATABASE:
            return {"hiba": f"Nincs HSE adat: {substance_key}"}

        d = HSE_TOXIC_DATABASE[lk]
        if concentration_ppm <= 0 or duration_min <= 0:
            return {"hiba": "Koncentráció és időtartam kizárólag pozitív lehet."}

        dose = (concentration_ppm ** d["n"]) * duration_min
        r_slot = dose / d["slot"]
        r_slod = dose / d["slod"]

        if dose >= d["slod"]:
            eval_txt = "HALÁLOS VESZÉLYZÓNA (SLOD túllépés: letalitás > 50%)"
        elif dose >= d["slot"]:
            eval_txt = "SÚLYOS TOXIKUS ZÓNA (SLOT túllépés: letalitás 1-5%)"
        else:
            eval_txt = "SLOT KÜSZÖB ALATTI (Nem letális terhelés)"

        return {
            "anyag": d["nev"],
            "szamitott_toxikus_terheles": f"{dose:.2e}",
            "slot_hatarertek": f"{d['slot']:.2e}",
            "slod_hatarertek": f"{d['slod']:.2e}",
            "slot_arany": round(r_slot, 2),
            "slod_arany": round(r_slod, 2),
            "ertekeles": eval_txt
        }

    # 2.6. Raktártűz hősugárzás
    @staticmethod
    def calculate_warehouse_fire(fire_power_mw=None, fire_area_m2=None, specific_heat_release_kw_m2=500.0, f_rad=0.30):
        if fire_power_mw is not None and fire_power_mw > 0:
            p_kw = fire_power_mw * 1000.0
        elif fire_area_m2 is not None and fire_area_m2 > 0:
            p_kw = fire_area_m2 * specific_heat_release_kw_m2
        else:
            return {"hiba": "Meg kell adni MW-ot vagy m2-t."}

        q_rad = p_kw * f_rad
        targets = {
            "24_kW_m2_szerkezetomlas_10pct_letalitas": 24.0,
            "12.5_kW_m2_1pct_letalitas_3foku_eges": 12.5,
            "4.7_kW_m2_fajdalom_2foku_eges": 4.7,
            "2.5_kW_m2_elviselheto_fajdalomkuszob": 2.5
        }
        dists = {}
        for lab, flx in targets.items():
            dists[lab] = round(math.sqrt(q_rad / (4.0 * math.pi * flx)), 1)

        return {
            "teljes_tuzteljesitmeny_MW": round(p_kw / 1000.0, 2),
            "sugarzasi_teljesitmeny_MW": round(q_rad / 1000.0, 2),
            "hatastavolsagok_m": dists
        }

    # 2.7. Diszperziós paraméterek auditja
    @staticmethod
    def audit_dispersion_parameters(z0_m, is_indoor=False, applied_indoor_reduction=1.0):
        findings = []
        is_compliant = True

        if z0_m > 0.35:
            findings.append(f"ELUTASÍTVA: z0 = {z0_m} m indokolatlanul magas! Reális ipari: 0.1 - 0.3 m.")
            is_compliant = False
        else:
            findings.append(f"ELFOGADVA: z0 = {z0_m} m megfelelő.")

        if is_indoor:
            if applied_indoor_reduction < 0.05:
                findings.append(f"ELUTASÍTVA: Beltéri csökkentő faktor ({applied_indoor_reduction}) túlzott! Max: 0.10.")
                is_compliant = False
            else:
                findings.append(f"ELFOGADVA: Beltéri csillapítás ({applied_indoor_reduction}) elfogadható.")

        return {"megfeleloseg": is_compliant, "vizsgalat_eredmenye": findings}

    # 2.8. TNO Probit
    @staticmethod
    def calculate_toxic_probit(substance_key, concentration_mg_m3, duration_min):
        k = substance_key.lower().strip()
        if k not in PROBIT_DATABASE:
            return {"hiba": f"Nincs probit adat: {substance_key}"}

        p = PROBIT_DATABASE[k]
        if concentration_mg_m3 <= 0 or duration_min <= 0:
            return {"hiba": "Pozitív adatok szükségesek."}

        v = (concentration_mg_m3 ** p["n"]) * duration_min
        pr = p["a"] + p["b"] * math.log(v)
        fatal = norm.cdf(pr - 5) * 100.0

        return {
            "anyag": p["nev"],
            "probit_ertek": round(pr, 3),
            "letalitas_szazalek": round(fatal, 2),
            "erpg3_hatarertek": p["erpg3_mg_m3"],
            "erpg3_tullepes": concentration_mg_m3 >= p["erpg3_mg_m3"]
        }

    # 2.9. Gőzfelhő-robbanás (VCE)
    @staticmethod
    def calculate_vce_explosion(substance_key, mass_kg, yield_factor=0.10):
        k = substance_key.lower().strip()
        if k not in COMBUSTION_DATABASE:
            return {"hiba": f"Nincs égési adat: {substance_key}"}

        cd = COMBUSTION_DATABASE[k]
        e_tot = mass_kg * cd["dh_c"] * yield_factor
        m_tnt = e_tot / TNT_ENERGY_J_KG
        targets = {"30_kPa": 30.0, "10_kPa": 10.0, "3_kPa": 3.0}
        dists = {}

        for lab, tp in targets.items():
            tp_bar = tp / 100.0
            zl, zh = 0.1, 100.0
            for _ in range(30):
                zm = (zl + zh) / 2.0
                p_bar = (0.084 / zm) + (0.27 / (zm ** 2)) + (0.70 / (zm ** 3))
                if p_bar > tp_bar:
                    zl = zm
                else:
                    zh = zm
            dists[lab] = round(zm * (m_tnt ** (1/3)), 1)

        return {
            "anyag": k.upper(),
            "robbanasi_tomeg_kg": mass_kg,
            "tnt_egyenerték_kg": round(m_tnt, 1),
            "hatotavolsagok_m": {
                "30_kPa_sulyos_rombolas": dists["30_kPa"],
                "10_kPa_lakoteruleti_halalos_kuszob": dists["10_kPa"],
                "3_kPa_uvegtöres_konnyu_serules": dists["3_kPa"]
            }
        }

    # 2.10. Folttűz (Pool fire)
    @staticmethod
    def calculate_pool_fire(substance_key, pool_diameter_m):
        k = substance_key.lower().strip()
        if k not in COMBUSTION_DATABASE:
            return {"hiba": f"Nincs égési adat: {substance_key}"}

        cd = COMBUSTION_DATABASE[k]
        area = (math.pi * (pool_diameter_m ** 2)) / 4.0
        burn_rate = cd["m_inf"] * area
        eta = 0.12 if k == "ammónia" else 0.25
        q_rad = (eta * burn_rate * cd["dh_c"]) / 1000.0

        fluxes = {"8_kW_m2": 8.0, "4.7_kW_m2": 4.7, "1.4_kW_m2": 1.4}
        dists = {}
        for lab, flx in fluxes.items():
            dists[lab] = round(math.sqrt(q_rad / (4.0 * math.pi * flx)), 1)

        return {
            "anyag": k.upper(),
            "tocsa_atmero_m": pool_diameter_m,
            "sugarzasi_teljesitmeny_MW": round(q_rad / 1000.0, 2),
            "hosugarzasi_zonak_m": {
                "8_kW_m2_halalos_kuszob": dists["8_kW_m2"],
                "4.7_kW_m2_fajdalom_20mp": dists["4.7_kW_m2"],
                "1.4_kW_m2_elviselheto": dists["1.4_kW_m2"]
            }
        }

    # 2.11. Flash-párolgás
    @staticmethod
    def calculate_flash_fraction(substance_key, storage_temp_c):
        k = substance_key.lower().strip()
        if k not in COMBUSTION_DATABASE:
            return {"hiba": f"Nincs termodinamikai adat: {substance_key}"}

        cd = COMBUSTION_DATABASE[k]
        t_s = storage_temp_c + 273.15
        t_b = cd["tb"]
        if t_s <= t_b:
            return {"flash_szazalek": 0.0, "uzenet": "Tárolási hőmérséklet a forráspont alatt."}

        f = (cd["cp_l"] * (t_s - t_b)) / cd["dh_v"]
        fpct = min(round(f * 100.0, 1), 100.0)
        return {"anyag": k.upper(), "flash_parolgas_szazalek": f"{fpct}%", "aeroszol_viselkedes": "TELJES felhőképződés" if fpct >= 35.0 else "Részleges tócsa"}

    # 2.12. BLEVE Tűzgolyó
    @staticmethod
    def calculate_bleve_parameters(mass_kg):
        if mass_kg <= 0:
            return {"hiba": "A tömeg kizárólag pozitív lehet."}
        d_m = 5.8 * (mass_kg ** (1/3))
        dur_s = 0.45 * (mass_kg ** (1/3))
        h_m = 0.75 * d_m
        return {"tomeg_kg": mass_kg, "tuzgolyo_atmero_m": round(d_m, 1), "egesi_idotartam_s": round(dur_s, 1), "robbanasi_magassag_m": round(h_m, 1)}
