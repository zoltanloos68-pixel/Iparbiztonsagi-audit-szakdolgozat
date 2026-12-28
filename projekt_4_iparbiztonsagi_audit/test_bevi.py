from safety_calculator import SafetyCalculator

elem_fractions = {"cl": 0.15, "s": 0.06, "n": 0.08, "f": 0.0}
reported = {"hcl_kg_s": 0.25, "so2_kg_s": 0.30}

res = SafetyCalculator.calculate_warehouse_toxic_combustion(
    fire_area_m2=1200.0,
    elemental_fractions=elem_fractions,
    specific_burning_rate_kg_m2_s=0.020,
    reported_release_rates=reported
)

print("=== BEVI / PGS 15 RAKTÁRI ÉGÉSTERMÉK FORRÁSTAG TESZT ===")
area = res["vizsgalt_felulet_m2"]
burn_flow = res["osszes_egesi_tomegáram_kg_s"]
print(f"Égési felület: {area} m2 | Égési tömegáram: {burn_flow} kg/s")

print("\nSzámított sztöchiometrikus Bevi forráserősségek:")
for g_k, val in res["szamitott_forrastermek"].items():
    nev = val["megnevezes"]
    kg_s = val["forraserosseg_kg_s"]
    g_s = val["forraserosseg_g_s"]
    print(f"  * {nev}: {kg_s} kg/s ({g_s} g/s)")

print("\nAudit megállapítások a tervezői állításokról:")
for f in res["audit_megallapitasok"]:
    print(f"  - {f}")
