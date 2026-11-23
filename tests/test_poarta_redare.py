"""Teste pentru fișierul publicat al porților cererii zilei (docs/rezultate/poarta_redare_2026-11-08.json): poarta redării, care a
dat capătul ferestrei din config/redare_zi.json, și porțile saltului la un sfert din „Detalii”. Măsurătorile pe secundă nu sunt
publicate, deci testele rejudecă verdictele din cifrele pe sferturi (ori pe bucăți de 900 s) din fișier, cu pragurile scrise
înaintea rulărilor: fiecare verdict trebuie să iasă la fel. Fără SUMO și fără Chrome.

Rulare:  set PYTHONPATH=src && python -m unittest tests.test_poarta_redare
"""
import json
import math
import re
import unittest

from romana.bridge import cerere_zi as cz
from romana.common import ROOT, load_json

PUBLICAT = ROOT / "docs" / "rezultate" / "poarta_redare_2026-11-08.json"
CONFIG = "redare_zi.json"

# pragurile absolute, scrise înaintea rulărilor (aceleași pentru poarta redării și pentru porțile saltului, plus Vf și întoarcerea)
TP_MAX, NF_MAX, QM_MAX, VF_MAX = 3, 20, 100, 541
INTOARCERE_QM_MAX, INTOARCERE_VF_RAPORT = 40, 1.2
LIMITA_FERESTREI = "08:30"            # o fereastră care s-ar încheia înainte de 08:30 face poarta să pice


def b2(i: float, e: float) -> bool:
    return abs(i - e) <= 4 * math.sqrt(e) + 2


def minute(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def hhmm(minut: int) -> str:
    return f"{minut // 60:02d}:{minut % 60:02d}"


class TestPoartaRedare(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = PUBLICAT.read_text(encoding="utf-8")
        cls.d = json.loads(cls.text)
        cls.cfg = load_json(CONFIG)
        cls.p = cls.d["poarta_redarii"]
        cls.s = cls.d["portile_saltului"]

    # --- fișierul și legătura lui cu config/redare_zi.json

    def test_fisierul_se_citeste_si_are_lf(self):
        # În depozit fișierul stă cu LF; o copie de lucru de pe Windows îl poate avea cu CRLF (text=auto). Se judecă
        # forma din depozit: fără CR-ul pus de Git la scoatere, nu rămâne niciun CR.
        self.assertNotIn("\r", PUBLICAT.read_bytes().decode("utf-8").replace("\r\n", "\n"))
        self.assertEqual(set(self.d), {"_descriere", "zi", "tabel", "tabel_sha256", "fereastra", "rulari", "poarta_redarii",
                                       "portile_saltului", "masuratori_pe_secunda"})
        self.assertEqual(self.d["masuratori_pe_secunda"], "păstrate local, nepublicate")

    def test_ziua_tabelul_si_fereastra_sunt_ale_configului(self):
        self.assertEqual(self.d["zi"], self.cfg["zi"])
        self.assertEqual(self.d["tabel"], self.cfg["tabel"])
        self.assertEqual(self.d["tabel_sha256"], cz.amprenta(ROOT / self.cfg["tabel"]))
        self.assertEqual(self.d["fereastra"], self.cfg["fereastra"])
        self.assertEqual(self.p["fereastra"], self.cfg["fereastra"])

    def test_configul_trimite_la_fisier(self):
        self.assertIn("docs/rezultate/poarta_redare_2026-11-08.json", self.cfg["_fereastra"])
        self.assertEqual(self.cfg["sfert_demonstratie"], self.s["sfertul_demonstratiei"])

    def test_nicio_cale_locala(self):
        for urma in ("outputs/", "outputs\\", "C:", "c:/", "/Users/", "\\Users\\", "AppData", ".claude", "scratchpad"):
            self.assertNotIn(urma, self.text, urma)

    # --- poarta redării

    def test_rularea_pe_profil_nu_e_sanatoasa(self):
        sf = self.p["sferturi"]
        tp = sum(x["profil"]["Tp"] for x in sf)
        b1 = not any(x["profil"]["X"] for x in sf) and tp <= 10 and all(x["profil"]["Qm"] <= 100 for x in sf)
        self.assertFalse(b1)
        self.assertIs(self.p["B1"], b1)
        self.assertIs(self.p["profil"]["sanatoasa"], False)
        self.assertIn(f"{tp} de teleportări", self.p["profil"]["motiv"])
        self.assertGreaterEqual(int(re.search(r"până la (\d+) de vehicule", self.p["profil"]["motiv"]).group(1)),
                                max(x["profil"]["Nf"] for x in sf))      # maximul pe secundă, cel puțin cel de la capăt de sfert

    def test_praguri_absolute(self):
        self.assertEqual(self.p["praguri_absolute"], {"X": "niciunul", "Tp_max": TP_MAX, "Nf_max": NF_MAX, "Qm_max": QM_MAX})

    def test_sferturile_acopera_fereastra(self):
        a, b = minute(self.cfg["fereastra"]["inceput"]), minute(self.cfg["fereastra"]["sfarsit"])
        self.assertEqual([x["sfert"] for x in self.p["sferturi"]], [hhmm(m) for m in range(a, b, 15)])

    def test_fiecare_sfert_rejudecat(self):
        """Cu B1 căzut, pe redare se aplică doar pragurile absolute: R1 (X), R2 cu 3, R3 (Nf > 20), R4 cu 100; B2 pe amândouă."""
        for x in self.p["sferturi"]:
            with self.subTest(sfert=x["sfert"]):
                r = x["redare"]
                calcate = [n for n, rau in (("R1", r["X"]), ("R2", r["Tp"] > TP_MAX), ("R3", r["Nf"] > NF_MAX), ("R4", r["Qm"] > QM_MAX)) if rau]
                self.assertEqual(x["calcate"], calcate)
                for nume in ("redare", "profil"):
                    self.assertIs(x[nume]["B2"], b2(x[nume]["I"], x[nume]["E"]))
                    self.assertTrue(x[nume]["B2"])                          # altfel poarta ar fi NEÎNCHEIATĂ

    def test_fereastra_si_verdictul_rejudecate(self):
        sf = self.p["sferturi"]
        primul = next((x["sfert"] for x in sf if x["calcate"]), None)
        self.assertEqual(self.p["primul_sfert_calcat"], primul)
        capat = primul if primul is not None else hhmm(minute(sf[-1]["sfert"]) + 15)
        self.assertEqual(self.p["fereastra"], {"inceput": sf[0]["sfert"], "sfarsit": capat})
        self.assertEqual(self.p["verdict"], "TRECUTĂ" if minute(capat) >= minute(LIMITA_FERESTREI) else "PICATĂ")
        self.assertEqual(self.p["verdict"], "TRECUTĂ")

    # --- porțile saltului

    def bucata_trece(self, b: dict) -> bool:
        calcate = [n for n, rau in (("Tp", b["Tp"] > TP_MAX), ("Nf", b["Nf"] > NF_MAX), ("Qm", b["Qm"] > QM_MAX),
                                    ("Vf", b["Vf"] > VF_MAX), ("B2", not b2(b["I"], b["E"]))) if rau]
        self.assertEqual(b["calcate"], calcate)
        self.assertIs(b["trece"], not calcate)
        return not calcate

    def test_pragurile_saltului(self):
        p = self.s["praguri"]
        self.assertEqual((p["X"], p["Tp_max"], p["Nf_max"], p["Qm_max"], p["Vf_max"]), ("niciunul", TP_MAX, NF_MAX, QM_MAX, VF_MAX))
        self.assertEqual((p["intoarcere_Qm_max"], p["intoarcere_Vf_raport_max"]), (INTOARCERE_QM_MAX, INTOARCERE_VF_RAPORT))

    def test_ordinea_sferturilor_e_banda_ferestrei(self):
        redare = cz.incarca()
        ref = load_json("demand_v2.json")["profil_referinta"]
        banda = cz.banda(redare.tabel, redare.fereastra, sum(ref["intrari_veh_h"].values()))
        cu_numere = [q for q in banda["sferturi"] if q["veh_h"] is not None]
        self.assertEqual(self.s["ordinea_sferturilor"], sorted(cu_numere, key=lambda q: -q["veh_h"]))
        self.assertEqual(self.s["sfertul_cel_mai_incarcat"], self.s["ordinea_sferturilor"][0]["inceput"])

    def test_sarcina_tinuta_si_sfertul_demonstratiei(self):
        st = self.s["sarcina_tinuta"]
        ordinea = [q["inceput"] for q in self.s["ordinea_sferturilor"]]
        incercate = [x["sfert"] for x in st["incercate"]]
        self.assertEqual(incercate, ordinea[:len(incercate)])                 # în ordinea descrescătoare a cererii
        for x in st["incercate"]:
            with self.subTest(sfert=x["sfert"]):
                self.assertEqual([b["secunde"] for b in x["bucati"]], [[1, 900], [901, 1800], [1801, 2700], [2701, 3600]])
                trec = [self.bucata_trece(b) for b in x["bucati"]]
                self.assertIs(x["trece"], not x["X"] and all(trec) and x["stari_cu_alt_sfert"] == 0)
        self.assertEqual([x["trece"] for x in st["incercate"]], [False] * (len(incercate) - 1) + [True])   # nimic după primul care trece
        self.assertEqual(self.s["sfertul_demonstratiei"], incercate[-1])
        self.assertEqual(st["verdict"], "TRECE" if st["incercate"][0]["trece"] else "PICĂ")
        self.assertEqual([j["dupa_starea"] for j in st["salturi"]], [1, 900, 1800, 2700])

    def test_sfertul_demonstratiei_e_in_fereastra_cu_numere(self):
        h = self.cfg["sfert_demonstratie"]
        self.assertIn(h, [q["inceput"] for q in self.s["ordinea_sferturilor"]])
        a, b = minute(self.cfg["fereastra"]["inceput"]), minute(self.cfg["fereastra"]["sfarsit"])
        self.assertTrue(a <= minute(h) < b and minute(h) % 15 == 0)

    def test_tinerea_si_intoarcerea(self):
        x = self.s["tinere_si_intoarcere"]
        self.assertEqual(x["sfert"], self.s["sfertul_demonstratiei"])
        self.assertEqual([(j["dupa_starea"], j["inceput"]) for j in x["salturi"]],
                         [(1, x["sfert"]), (900, x["sfert"]), (1800, self.cfg["fereastra"]["inceput"])])
        trec = [self.bucata_trece(b) for b in x["bucati"]]
        self.assertEqual(len(trec), 4)
        i = x["intoarcere"]
        self.assertEqual((i["Qm_2701_3600"], i["Vf_1800"], i["Vf_3600"]), (x["bucati"][3]["Qm"], x["bucati"][1]["Vf"], x["bucati"][3]["Vf"]))
        self.assertIs(i["trece"], i["Qm_2701_3600"] <= INTOARCERE_QM_MAX and i["Vf_3600"] <= INTOARCERE_VF_RAPORT * i["Vf_1800"])
        trece = not x["X"] and all(trec) and i["trece"] and not x["salturi_rele"]
        self.assertEqual(x["verdict"], "TRECE" if trece else "PICĂ")

    def test_salturile_dese(self):
        x = self.s["salturi_dese"]
        self.assertEqual(x["sfert"], self.s["sfertul_demonstratiei"])
        f = self.cfg["fereastra"]
        valide = [j for j in x["salturi"] if "fisier" not in j and f["inceput"] <= j["inceput"] < f["sfarsit"]]
        self.assertEqual([j["dupa_starea"] for j in valide], [1 + 30 * k for k in range(30)])
        self.assertEqual({j["dupa_starea"] for j in x["salturi"] if "fisier" in j}, {450, 480})
        afara = [(j["dupa_starea"], j["inceput"]) for j in x["salturi"] if "fisier" not in j and j not in valide]
        self.assertEqual(afara, [(510, f["sfarsit"])])                                      # în afara ferestrei: respins
        trec = [self.bucata_trece(b) for b in x["bucati"]]
        self.assertEqual([b["secunde"] for b in x["bucati"]], [[1, 900]])
        self.assertEqual(x["verdict"], "TRECE" if not x["X"] and all(trec) and not x["salturi_rele"] else "PICĂ")

    def test_fara_comparatii_intre_redare_si_profil(self):
        """Textele spun sursa cererii și cifrele, fără vreo judecată între redare și profil ori vreun efect al saltului."""
        for urma in ("mai liniștit", "mai bun", "mai bună", "reproduce", "traficul real", "prognoz", "îmbunătăț", "reduce coada",
                     "scade coada"):
            self.assertNotIn(urma, self.text.lower(), urma)


if __name__ == "__main__":
    unittest.main()
