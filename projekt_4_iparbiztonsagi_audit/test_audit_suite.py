import os
import doc_parser
import safety_calculator
import gatekeeper

BAD_DOC = """Üzemünk alsó küszöbértékű. Formaldehid: 60 t, klór: 15 t.
Raktár csomagolt 500 m2 tűzszakasz, védelmi szint: 2, z0: 1.0 m.
Egy műszakban üzemelünk, munkaidőn kívüli eseményeket kizártuk.
A biztonsági szolgálat látja el a mentésvezetést. EVE: szűrőbetétes gázálarc.
A mérgező felhő 60 s alatt eléri a telekhatárt, a ruha felvételi ideje 15 perc."""

inv1 = doc_parser.extract_inventory(BAD_DOC)
st1 = safety_calculator.SafetyCalculator.evaluate_aggregation_rule(inv1)["status"]
gk1 = gatekeeper.run_gatekeeper_checklist(BAD_DOC, inv1, st1)
print("1. Hibás minta:", gk1["osszesites"], "| Hibák:", gk1["hibak_szama"])
for r in gk1["reszletek"]:
    print(" -", r["statusz"], r["pont"])

merged_path = os.getenv("MERGED_DOKSI_PATH", "/tmp/merged_doksi.md")
if os.path.exists(merged_path):
    with open(merged_path, encoding="utf-8") as f:
        txt2 = f.read()
    inv2 = doc_parser.extract_inventory(txt2)
    st2 = safety_calculator.SafetyCalculator.evaluate_aggregation_rule(inv2)["status"]
    gk2 = gatekeeper.run_gatekeeper_checklist(txt2, inv2, st2)
    print("2. Lokális összevont minta:", gk2["osszesites"], "| Hibák:", gk2["hibak_szama"])
else:
    print(f"2. Lokális összevont minta: kihagyva (nincs {merged_path} fájl).")
