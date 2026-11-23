"""Teste pentru fișierul publicat al anduranței demonstrației (docs/rezultate/andurare_redare_2026-11-08.json): geamănul
dispeceratului, trei ore în timp real, pe cererea estimată din numărătorile camerei pentru 8.11.2026, cu trei salturi la un
sfert. Măsurătorile pe secundă nu sunt publicate, deci testele rejudecă din cifrele fișierului (bucățile de 900 s, salturile,
reluările, golurile, rămânerea în urmă) cu pragurile scrise înaintea rulării: verdictul trebuie să iasă la fel. Fără SUMO și
fără Chrome.

Rulare:  set PYTHONPATH=src && python -m unittest tests.test_andurare_redare
"""
import json
import re
import unittest

from romana.common import ROOT, load_json

PUBLICAT = ROOT / "docs" / "rezultate" / "andurare_redare_2026-11-08.json"
CONFIG = "redare_zi.json"

# pragurile, scrise înaintea rulării (aceleași Tp / Nf / Qm / Vf ca la porțile saltului)
TP_MAX, NF_MAX, QM_MAX, VF_MAX = 3, 20, 100, 541
DURATA, BUCATA = 10800, 900
GOL_MAX_S = 2.0                         # 1/viteză + 1 s, la viteza 1
INTARZIERE_COTA = 0.02                  # 2 % din 10 799 s la capăt; 2 % din 900 s (18 s) pe bucată
TOLERANTA_SALT = 3                      # saltul de după starea T se aplică în iterația T … T + 3
SALTURI = [(600, "09:00"), (3600, "09:00"), (7200, "07:00")]
RELUARI = [2401, 5401]                  # regula: cele două reluări firești, din planul salturilor
REGULA_SHA256 = "0ad4d77229dc82f040f087fd58dcd7437bd688d9ed7ec542f4d0b2d5ebb6a741"   # amprenta regulii, de dinaintea rulării
VERDICTE = ("TRECUTĂ", "PICATĂ")        # „NEÎNCHEIATĂ” nu se publică
CRITERII = ("fara_oprire", "masuratori_intregi", "cererea_zilei", "planul_observat", "salturi", "ceasul_redarii",
            "reluari", "praguri_bucati", "goluri", "intarziere")


def secunde(hhmm: str) -> int:
    h, m = hhmm.split(":")[:2]
    return int(h) * 3600 + int(m) * 60


class TestAndurareRedare(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = PUBLICAT.read_text(encoding="utf-8")
        cls.d = json.loads(cls.text)
        cls.cfg = load_json(CONFIG)
        cls.c = cls.d["criterii"]
        cls.trecuta = cls.d["verdict"] == "TRECUTĂ"

    # --- fișierul

    def test_fisierul_se_citeste_si_are_lf(self):
        # În depozit fișierul stă cu LF; o copie de lucru de pe Windows îl poate avea cu CRLF (text=auto). Se judecă
        # forma din depozit: fără CR-ul pus de Git la scoatere, nu rămâne niciun CR.
        self.assertNotIn("\r", PUBLICAT.read_bytes().decode("utf-8").replace("\r\n", "\n"))
        self.assertTrue(self.text.endswith("}\n"))
        self.assertEqual(set(self.d), {"_descriere", "zi", "tabel", "fereastra", "proba", "regula", "praguri", "verdict",
                                       "criterii_picate", "criterii", "mers_pe_bucati", "ceasul_redarii_la_5_minute",
                                       "citirile_starii", "limite", "masuratori_pe_secunda"})
        self.assertEqual(self.d["masuratori_pe_secunda"], "păstrate local, nepublicate")

    def test_ziua_tabelul_si_fereastra_sunt_ale_configului(self):
        self.assertEqual(self.d["zi"], self.cfg["zi"])
        self.assertEqual(self.d["tabel"], self.cfg["tabel"])
        self.assertEqual(self.d["fereastra"], self.cfg["fereastra"])

    def test_rularea_hotarata(self):
        p = self.d["proba"]
        self.assertIs(p["rulare_hotarata"], True)
        self.assertIn("--trafic zi --ora-zilei 07:00 --viteza 1 --durata 10800", p["comanda"])
        self.assertIn("20261108", p["comanda"])
        self.assertEqual([(j["dupa_starea"], j["sfert"]) for j in p["salturi_planificate"]], SALTURI)
        self.assertEqual(p["cod"]["ramura"], "m5-forma-finala")
        self.assertIs(p["cod"]["fara_schimbari_necomise"], True)
        self.assertRegex(p["data"], r"^\d{4}-\d{2}-\d{2}$")

    def test_commit_are_40_de_semne_hexazecimale(self):
        self.assertRegex(self.d["proba"]["cod"]["commit"], r"^[0-9a-f]{40}$")
        self.assertEqual(self.d["proba"]["regula_sha256"], REGULA_SHA256)

    def test_nicio_cale_locala(self):
        for urma in ("outputs/", "outputs\\", "C:", "c:/", ":/", "\\", "/Users/", "Users", "AppData", "Temp", ".claude",
                     "scratchpad", ".py", "pid", "python.exe"):
            self.assertNotIn(urma, self.text, urma)

    def test_fara_comparatii_si_fara_efectul_saltului(self):
        for urma in ("mai liniștit", "mai bun", "mai bună", "reproduce", "traficul real", "prognoz", "îmbunătăț", "reduce coada",
                     "scade coada"):
            self.assertNotIn(urma, self.text.lower(), urma)
        self.assertIn("simularea nu e validată față de cameră", self.text)

    def test_pragurile_sunt_cele_scrise_inainte(self):
        p = self.d["praguri"]
        self.assertEqual((p["bucata_s"], p["Tp_max"], p["Nf_max"], p["Qm_max"], p["Vf_max"]), (BUCATA, TP_MAX, NF_MAX, QM_MAX, VF_MAX))
        self.assertEqual((p["gol_peste_pas_s"], p["intarziere_cota"], p["toleranta_salt_stari"], p["intarziere_informativ_s"]),
                         (1.0, INTARZIERE_COTA, TOLERANTA_SALT, 60))

    # --- verdictul și criteriile

    def test_verdictul_e_admis_si_se_potriveste_cu_criteriile(self):
        self.assertIn(self.d["verdict"], VERDICTE)
        self.assertEqual(set(self.c), set(CRITERII))
        picate = [k for k in CRITERII if self.c[k]["trece"] is False]
        self.assertEqual(sorted(self.d["criterii_picate"]), sorted(picate))
        self.assertTrue(all(self.c[k]["trece"] in (True, False) for k in CRITERII))      # la viteza 1, toate se judecă
        self.assertEqual(self.trecuta, not picate)

    def test_criteriile_picate_sunt_numite(self):
        if self.trecuta:
            self.assertEqual(self.d["criterii_picate"], [])
        else:
            self.assertTrue(self.d["criterii_picate"])
            for k in self.d["criterii_picate"]:
                self.assertIn(k, CRITERII)
                self.assertIs(self.c[k]["trece"], False, k)

    def test_bucatile_rejudecate(self):
        b = self.d["mers_pe_bucati"]
        self.assertEqual([x["secunde"] for x in b], [[BUCATA * k + 1, BUCATA * (k + 1)] for k in range(DURATA // BUCATA)])
        for x in b:
            with self.subTest(bucata=x["secunde"]):
                if x.get("Tp") is None:                                        # bucată cu stări lipsă: doar la „PICATĂ”
                    self.assertFalse(self.trecuta)
                    continue
                calcate = [n for n, rau in (("Tp", x["Tp"] > TP_MAX), ("Nf", x["Nf"] > NF_MAX), ("Qm", x["Qm"] > QM_MAX),
                                            ("Vf", x["Vf"] > VF_MAX)) if rau]
                self.assertEqual(x["calcate"], calcate)
                self.assertIs(x["trece"], not calcate)
        self.assertIs(self.c["praguri_bucati"]["trece"], all(x["trece"] for x in b))

    def test_criteriile_fara_praguri_rejudecate(self):
        # „trece” al fiecărui criteriu iese din cifrele lui, în ambele sensuri: nici trecut fără temei, nici picat fără temei
        fo, mi = self.c["fara_oprire"], self.c["masuratori_intregi"]
        self.assertIs(fo["trece"], fo["cod_iesire_geaman"] == 0 and fo["exceptie"] is None and fo["ultima_stare"] == DURATA
                      and fo["oprit_de_capat"] is False)
        self.assertIs(mi["trece"], mi["stari_lipsa"] == 0 and not mi["erori_masurare"])
        for k in ("cererea_zilei", "planul_observat"):
            self.assertIs(self.c[k]["trece"], self.c[k]["stari_rele"] == 0, k)
        self.assertIs(self.c["ceasul_redarii"]["trece"], self.c["ceasul_redarii"]["stari_rele"] == 0 and mi["stari_lipsa"] == 0)

    def test_salturile(self):
        s = self.c["salturi"]
        self.assertEqual(s["planificate"], len(SALTURI))
        self.assertEqual(s["toleranta_stari"], TOLERANTA_SALT)
        self.assertEqual([(j["dupa_starea"], j["sfert"]) for j in s["salturi"]], SALTURI[:len(s["salturi"])])
        bune = []
        for j, (T, sfert) in zip(s["salturi"], SALTURI):
            ta = j["aplicat_la_iteratia"]
            bun = (j["scris"] is True and j["ecou"] == "aplicat" and isinstance(ta, int) and T <= ta <= T + TOLERANTA_SALT
                   and j["ora_redarii_pe_ea"] == f"{sfert}:00")
            bune.append(bun)
            with self.subTest(T=T):
                self.assertTrue(bun or j["rele"])                              # un salt rău are motivul scris
                if bun:
                    self.assertEqual(j["prima_stare_cu_sfertul"], ta + 1)
                    self.assertGreaterEqual(j["trimis_dupa_starea"], T)
        rejudecat = (s["scrise"] == len(SALTURI) == len(s["salturi"]) and s["ecouri_straine"] == 0 and all(bune)
                     and all(j["rele"] == [] for j in s["salturi"]))
        self.assertIs(s["trece"], rejudecat)

    def test_reluarile(self):
        r = self.c["reluari"]
        self.assertEqual(r["asteptate_la_stari"], RELUARI)
        rejudecat = (len(r["vazute_la_stari"]) == len(RELUARI)
                     and all(0 <= v - a <= TOLERANTA_SALT for v, a in zip(r["vazute_la_stari"], RELUARI)))
        self.assertIs(r["trece"], rejudecat)
        f = self.cfg["fereastra"]
        capat = secunde(f["sfarsit"]) - 1
        for inainte, dupa in r["ora_dinainte_si_de_dupa"]:
            self.assertEqual((inainte, dupa), (f"{capat // 3600:02d}:{capat % 3600 // 60:02d}:59", f"{f['inceput']}:00"))

    def test_golurile_si_ramanerea_in_urma(self):
        g, i = self.c["goluri"], self.c["intarziere"]
        self.assertEqual(g["prag_s"], GOL_MAX_S)
        self.assertIs(g["trece"], g["peste_prag"] == 0 and g["gol_max_s"] is not None and g["gol_max_s"] <= GOL_MAX_S)
        self.assertEqual(g["peste_prag"] == 0, not g["primele_peste_prag"])
        self.assertAlmostEqual(i["prag_la_capat_s"], round(INTARZIERE_COTA * (DURATA - 1), 1))
        self.assertAlmostEqual(i["prag_pe_bucata_s"], INTARZIERE_COTA * BUCATA)
        cresteri = [x.get("intarziere_crestere_s") for x in self.d["mers_pe_bucati"]]
        # pragul la capăt, nerotunjit (215,98 s), ca în unealtă; pe bucată, 18 s
        rejudecat = (i["la_capat_s"] is not None and i["la_capat_s"] <= INTARZIERE_COTA * (DURATA - 1)
                     and all(c is not None and c <= INTARZIERE_COTA * BUCATA for c in cresteri))
        self.assertIs(i["trece"], rejudecat)
        if all(c is not None for c in cresteri):
            self.assertAlmostEqual(i["crestere_max_pe_bucata_s"], max(cresteri))
        if i["la_capat_s"] is not None:
            self.assertIs(i["peste_60_s_informativ"], i["la_capat_s"] > 60)

    def test_fiecare_criteriu_judecat_tine_cand_e_trecuta(self):
        if not self.trecuta:
            self.skipTest("verdictul e „PICATĂ”: criteriile picate sunt numite în test_criteriile_picate_sunt_numite")
        for k in CRITERII:
            self.assertIs(self.c[k]["trece"], True, k)
        self.assertEqual(self.c["fara_oprire"]["ultima_stare"], DURATA)
        self.assertEqual(self.c["fara_oprire"]["cod_iesire_geaman"], 0)
        self.assertIsNone(self.c["fara_oprire"]["exceptie"])
        self.assertEqual(self.c["masuratori_intregi"]["stari_lipsa"], 0)
        for k in ("cererea_zilei", "planul_observat", "ceasul_redarii"):
            self.assertEqual(self.c[k]["stari_rele"], 0, k)
        self.assertEqual(sum(x["stari"] for x in self.d["mers_pe_bucati"]), DURATA)

    def test_ceasul_la_5_minute(self):
        ceas = self.d["ceasul_redarii_la_5_minute"]
        if self.trecuta:                                                   # toate stările există: câte una din 300 în 300
            self.assertEqual([c["stare"] for c in ceas], list(range(300, DURATA + 1, 300)))
        for c in ceas:
            self.assertRegex(c["ora_redarii"], r"^\d{2}:\d{2}:\d{2}$")
            self.assertTrue(secunde(self.cfg["fereastra"]["inceput"]) <= secunde(c["ora_redarii"][:5])
                            < secunde(self.cfg["fereastra"]["sfarsit"]))

    def test_limitele_sunt_spuse(self):
        limite = " ".join(self.d["limite"])
        for urma in ("Fără serverul dispeceratului", "fără Chrome", "prioritate scăzută", "O singură rulare",
                     "nu se leagă la secundă", "simularea nu e validată față de cameră"):
            self.assertIn(urma, limite, urma)
        self.assertTrue(re.search(r"efectul saltului asupra cozilor", limite))


if __name__ == "__main__":
    unittest.main()
