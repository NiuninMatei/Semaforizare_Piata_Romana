"""Saltul la un sfert (src/romana/bridge/salt_redare.py), fără SUMO: ceasul redării după salt, ce se aplică și ce se
respinge, cu ce motiv, fișierele stricate și ecoul. Pe tabelul publicat, cererea secundei de după salt e chiar a sfertului
ales (`live_twin.cererea_secundei`).

Rulare:  set PYTHONPATH=src && python -m unittest tests.test_salt_redare
"""
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from romana.bridge import cerere_zi as Z
from romana.bridge import live_twin as L
from romana.bridge import salt_redare as R
from romana.common import load_json
from tests.test_live_twin_pasi import FEREASTRA, ZI, tabel_mic

CEAS0 = 1_764_999_000.0             # ceasul calculatorului la pornirea geamănului (fals)
SFERTURI = [f"{h:02d}:{m:02d}" for h in (7, 8, 9) for m in (0, 15, 30, 45)][:10]     # 07:00 … 09:15: fereastra 07:00–09:30


def salt(inceput: str, dupa_s: float = 1.0) -> dict:
    """Un salt cum îl scrie serverul, cu `dupa_s` secunde după pornirea geamănului."""
    return {"inceput": inceput, "timestamp": CEAS0 + dupa_s}


class CuRedare(unittest.TestCase):
    def setUp(self):
        self.redare = Z.Redare(ZI, FEREASTRA, tabel_mic())          # doar 08:00 și 08:15 au numărători
        self.s = R.SaltRedare(CEAS0, True)

    def ceas(self, t: int, pornire: int) -> int:
        return Z.ceas_redarii(t, pornire, FEREASTRA)

    def ecou(self, t: int):
        return self.s.stare(t)["ecou"]


class TestPornirea(unittest.TestCase):
    def test_pornire_pentru_pe_toata_fereastra(self):
        self.assertEqual(len(SFERTURI), 10)
        for inceput in SFERTURI:
            s = R.secunda_sfertului(inceput)
            for t in (0, 1, 4_799, 9_000, 10 ** 7):
                with self.subTest(inceput=inceput, t=t):
                    p = R.pornire_pentru(s, t, FEREASTRA)
                    self.assertIsInstance(p, int)
                    self.assertEqual(Z.ceas_redarii(t, p, FEREASTRA), s)
                    self.assertEqual(Z.ceas_redarii(t + 1, p, FEREASTRA), s + 1)          # apoi ceasul merge mai departe
                    self.assertTrue(FEREASTRA[0] <= p < FEREASTRA[1])
        with self.assertRaises(ValueError):
            R.pornire_pentru(25_200, 0, (100, 100))

    def test_secunda_sfertului(self):
        self.assertEqual([R.secunda_sfertului(x) for x in ("00:00", "07:00", "09:15", "23:45")], [0, 25_200, 33_300, 85_500])
        for rau in ("09:07", "9:00", "24:00", "07:60", "07:75", "08:00\n", " 08:00", "08:00:00", "", "٠٨:٠٠", None, 800, ["08:00"]):
            self.assertIsNone(R.secunda_sfertului(rau), rau)

    def test_constantele(self):
        self.assertEqual((R.MARIME_MAX_OCTETI, R.VARSTA_MAX_S, R.TOLERANTA_CEAS_S, R.ECOU_APLICAT_S, R.ECOU_RESPINS_S),
                         (1024, 6, 1.0, 30, 10))
        self.assertEqual(R.MOTIVE, ("fereastra", "lipsa", "profil", "oprit", "prea_veche", "ceas"))
        self.assertEqual(R.CHEI_ECOU, ("timestamp", "inceput", "stare", "motiv", "t", "citit_la"))


class TestAplicarea(CuRedare):
    def test_aplicat_muta_ceasul_si_lasa_ecou(self):
        p0 = Z.minut("07:30") * 60
        p = self.s.inainte(salt("08:15"), self.redare, 100, p0, CEAS0 + 1.5)
        self.assertNotEqual(p, p0)
        self.assertEqual(self.ceas(100, p), Z.minut("08:15") * 60)
        self.assertEqual(self.ecou(101), {"timestamp": CEAS0 + 1.0, "inceput": "08:15", "stare": "aplicat", "motiv": None,
                                          "t": 100, "citit_la": CEAS0 + 1.5})
        self.assertEqual(tuple(self.ecou(101)), R.CHEI_ECOU)

    def test_acelasi_fisier_de_60_de_ori(self):
        # bucla citește fișierul în fiecare secundă: se aplică o singură dată, iar ceasul merge apoi mai departe
        p, cit = Z.minut("07:00") * 60, salt("08:00")
        aplicate = []
        for k in range(60):
            nou = self.s.inainte(cit, self.redare, 200 + k, p, CEAS0 + 1.2 + k * 0.01)
            if nou != p:
                aplicate.append(200 + k)
            p = nou
            self.assertEqual(self.ceas(200 + k, p), Z.minut("08:00") * 60 + k, k)
        self.assertEqual(aplicate, [200])
        self.assertEqual(self.ecou(230)["t"], 200)

    def test_fisierul_dinaintea_pornirii_nu_se_aplica(self):
        p0 = Z.minut("07:00") * 60
        for ts in (CEAS0 - 0.5, CEAS0):                  # scris înaintea pornirii (ori chiar atunci): era acolo la pornire
            cit = {"inceput": "08:00", "timestamp": ts}
            self.assertEqual(self.s.inainte(cit, self.redare, 5, p0, CEAS0 + 0.6), p0)
        self.assertIsNone(self.ecou(6))
        self.assertEqual(self.s.stare(6), {"permis": True, "ecou": None})

    def test_timestamp_mai_mic_decat_ultimul_nu_se_aplica(self):
        p0 = Z.minut("07:00") * 60
        p = self.s.inainte(salt("08:00", 5.0), self.redare, 10, p0, CEAS0 + 5.2)
        self.assertEqual(self.s.inainte(salt("08:15", 4.9), self.redare, 11, p, CEAS0 + 5.3), p)
        self.assertEqual(self.s.inainte(salt("08:15", 5.0), self.redare, 12, p, CEAS0 + 5.4), p)
        self.assertEqual(self.ecou(13)["inceput"], "08:00")
        p2 = self.s.inainte(salt("08:15", 5.001), self.redare, 13, p, CEAS0 + 5.5)       # unul nou, chiar cu o miime mai târziu
        self.assertEqual(self.ceas(13, p2), Z.minut("08:15") * 60)

    def test_pe_tabelul_publicat_secunda_are_sfertul_ales(self):
        redare = Z.incarca()
        cfg = load_json("demand_v2.json")
        ref = cfg["profil_referinta"]
        b = Z.banda(redare.tabel, redare.fereastra, sum(ref["intrari_veh_h"].values()))
        a, capat = redare.fereastra
        s, p = R.SaltRedare(CEAS0, True), a
        for k, sec in enumerate(range(a, capat, Z.SFERT_S)):
            inceput = f"{sec // 3600:02d}:{sec % 3600 // 60:02d}"
            t = 37 + 61 * k
            with self.subTest(inceput=inceput):
                p = s.inainte(salt(inceput, 1.0 + k), redare, t, p, CEAS0 + 1.5 + k)
                self.assertEqual(s.stare(t + 1)["ecou"]["stare"], "aplicat")
                rates, *_, c = L.cererea_secundei(redare, t, p, b, ref, cfg)
                self.assertEqual((c["sursa"], c["inceput"], c["ora"]), ("zi", inceput, f"{inceput}:00"))
                self.assertEqual(rates, Z.cerere_sfert(redare.tabel, sec / 60)["intrari_veh_h"])
                self.assertEqual(L.cererea_secundei(redare, t + 1, p, b, ref, cfg)[6]["ora"], f"{inceput}:01")


class TestRespingerea(CuRedare):
    def respins(self, cit, redare=None, acum=None, salt_r=None, t=50) -> dict:
        s = salt_r or self.s
        p0 = Z.minut("07:00") * 60
        self.assertEqual(s.inainte(cit, self.redare if redare is None else redare, t, p0, CEAS0 + 1.5 if acum is None else acum), p0)
        e = s.stare(t + 1)["ecou"]
        self.assertEqual((e["stare"], e["t"]), ("respins", t))
        return e

    def test_capatul_ferestrei_respins(self):
        for k, inceput in enumerate(("09:30", "06:45", "00:00", "23:45")):
            self.assertEqual(self.respins(salt(inceput, 1.0 + k * 0.01))["motiv"], "fereastra", inceput)

    def test_grila_verificata_si_in_geaman(self):
        # un fișier care n-a trecut prin server: forma începutului se judecă și aici
        for k, inceput in enumerate(("09:07", "9:00", "24:00", "08:00\n", "08:00:00", "08:60", "", "٠٨:٠٠", "08:1")):
            self.assertEqual(self.respins(salt(inceput, 1.0 + k * 0.01))["motiv"], "fereastra", repr(inceput))

    def test_sfertul_lipsa_respins(self):
        self.assertEqual(self.respins(salt("07:00"))["motiv"], "lipsa")         # în tabelul mic, 07:00 n-are numărători

    def test_pe_profil_respins(self):
        p0 = 0
        self.assertEqual(self.s.inainte(salt("08:00"), None, 50, p0, CEAS0 + 1.5), p0)
        self.assertEqual(self.ecou(51)["motiv"], "profil")

    def test_fara_salt_respins(self):
        oprit = R.SaltRedare(CEAS0, False)
        self.assertEqual(self.respins(salt("08:00"), salt_r=oprit)["motiv"], "oprit")
        self.assertEqual(oprit.stare(51)["permis"], False)
        self.assertIs(R.SaltRedare(CEAS0, 1).permis, False)                     # doar True deschide saltul

    def test_prea_veche(self):
        self.assertEqual(self.respins(salt("08:00", 1.0), acum=CEAS0 + 7.5)["motiv"], "prea_veche")     # 6,5 s
        p = self.s.inainte(salt("08:00", 2.0), self.redare, 60, 0, CEAS0 + 7.9)                      # 5,9 s: se aplică
        self.assertEqual(self.ceas(60, p), Z.minut("08:00") * 60)
        p = self.s.inainte(salt("08:15", 3.0), self.redare, 61, 0, CEAS0 + 9.0)                      # exact 6 s: se aplică încă
        self.assertEqual(self.ceas(61, p), Z.minut("08:15") * 60)
        # un salt prea vechi pe profil: motivul e vârsta (judecată întâi), nu profilul
        pe_profil = R.SaltRedare(CEAS0, True)
        pe_profil.inainte(salt("08:00", 1.0), None, 50, 0, CEAS0 + 7.5)
        self.assertEqual(pe_profil.stare(51)["ecou"]["motiv"], "prea_veche")

    def test_timestamp_din_viitor_niciodata(self):
        cit = salt("08:00", 10.0)
        self.assertEqual(self.respins(cit, acum=CEAS0 + 8.0)["motiv"], "ceas")                         # cu 2 s înainte
        p0 = Z.minut("07:00") * 60
        for k, acum in enumerate((CEAS0 + 9.5, CEAS0 + 10.5, CEAS0 + 12.0)):                           # nici mai târziu
            self.assertEqual(self.s.inainte(cit, self.redare, 60 + k, p0, acum), p0)
        self.assertEqual(self.ecou(51)["motiv"], "ceas")
        # unul cu cel mult 1 s înainte se judecă normal
        p = self.s.inainte(salt("08:15", 10.9), self.redare, 70, p0, CEAS0 + 10.0)
        self.assertEqual(self.ceas(70, p), Z.minut("08:15") * 60)

    def test_greseala_nu_urca_spre_bucla(self):
        p0 = 25_200
        for redare, t, acum in ((Z.Redare(ZI, FEREASTRA, {}), 50, CEAS0 + 1.5), (self.redare, 50, float("nan")),
                                (self.redare, "50", CEAS0 + 1.5), (Z.Redare(ZI, (0, 0), tabel_mic()), 50, CEAS0 + 1.5)):
            s = R.SaltRedare(CEAS0, True)
            self.assertEqual(s.inainte(salt("08:00"), redare, t, p0, acum), p0)
        self.assertEqual(R.SaltRedare(float("nan"), True).inainte(salt("08:00"), self.redare, 5, p0, CEAS0 + 1.5), p0)


class TestFisierul(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.d, True)
        self.cale = self.d / "salt.json"

    def scrie(self, continut) -> None:
        self.cale.write_bytes(continut if isinstance(continut, bytes) else json.dumps(continut).encode("utf-8"))

    def test_fisierul_serverului_se_citeste(self):
        bun = {"inceput": "09:00", "timestamp": CEAS0 + 0.25}
        self.scrie(bun)
        self.assertEqual(R.citeste_saltul(self.cale), bun)
        text = json.dumps(bun).encode("utf-8")
        self.scrie(text + b" " * (R.MARIME_MAX_OCTETI - len(text)))                      # exact 1 024 de octeți
        self.assertEqual(R.citeste_saltul(self.cale), bun)

    def test_fisiere_stricate_fara_exceptie(self):
        text = json.dumps({"inceput": "09:00", "timestamp": CEAS0}).encode("utf-8")
        rele = [text + b" " * (1025 - len(text)), '{"inceput": "09:00", "timestamp": 5.0}'.encode("utf-16"), b"", b"{",
                b"nu e json", b"[1, 2]", b"null", {"inceput": "09:00", "timestamp": CEAS0, "mod": "x"}, {"inceput": "09:00"},
                {"timestamp": CEAS0}, {"inceput": "09:00", "timestamp": True}, b'{"inceput": "09:00", "timestamp": NaN}',
                b'{"inceput": "09:00", "timestamp": 1e999}', {"inceput": "09:00", "timestamp": "1764999000.0"},
                {"inceput": "09:00", "timestamp": 1764999000}, {"inceput": "09:00", "timestamp": -1.0},
                {"inceput": 900, "timestamp": CEAS0}, {"inceput": None, "timestamp": CEAS0}, b"\xff\xfe\x00", b"\x00" * 50]
        for k, rau in enumerate(rele):
            with self.subTest(k=k):
                self.scrie(rau)
                self.assertIsNone(R.citeste_saltul(self.cale))
        self.cale.unlink()
        self.assertIsNone(R.citeste_saltul(self.cale))                                   # lipsă
        self.cale.mkdir()
        self.assertIsNone(R.citeste_saltul(self.cale))                                   # un dosar
        self.assertIsNone(R.citeste_saltul(None))
        s = R.SaltRedare(CEAS0, True)
        for rau in (None, [], "09:00", {"inceput": "09:00"}, {"inceput": "09:00", "timestamp": float("inf")}):
            self.assertEqual(s.inainte(rau, Z.Redare(ZI, FEREASTRA, tabel_mic()), 3, 25_200, CEAS0 + 1), 25_200)
        self.assertEqual(s.stare(4), {"permis": True, "ecou": None})


class TestEcoul(CuRedare):
    def test_ecoul_expira(self):
        self.s.inainte(salt("08:00"), self.redare, 100, 25_200, CEAS0 + 1.5)
        arata = [k for k in range(95, 140) if self.ecou(k) is not None]
        self.assertEqual(arata, list(range(101, 131)))                                   # 30 de stări: 101–130
        self.s.inainte(salt("09:30", 2.0), self.redare, 200, 25_200, CEAS0 + 2.5)
        arata = [k for k in range(195, 230) if self.ecou(k) is not None]
        self.assertEqual(arata, list(range(201, 211)))                                   # respins: 10 stări
        self.assertEqual(self.ecou(201)["motiv"], "fereastra")

    def test_respins_citit_de_60_de_ori(self):
        # un salt respins rămâne în fișier și bucla îl citește în fiecare secundă: e judecat o singură dată, cu motivul lui
        # (nu trece în „prea_veche” după 6 s), iar ecoul expiră după 10 stări
        for cit, s, motiv in ((salt("09:30", 1.0), self.s, "fereastra"), (salt("08:00", 1.0), R.SaltRedare(CEAS0, False), "oprit")):
            with self.subTest(motiv=motiv):
                for k in range(60):
                    self.assertEqual(s.inainte(cit, self.redare, 300 + k, 25_200, CEAS0 + 1.2 + k), 25_200)
                self.assertEqual((s.stare(301)["ecou"]["motiv"], s.stare(301)["ecou"]["t"]), (motiv, 300))
                self.assertEqual([k for k in range(295, 370) if s.stare(k)["ecou"] is not None], list(range(301, 311)))

    def test_ultimul_salt_inlocuieste_ecoul(self):
        p = self.s.inainte(salt("08:00", 1.0), self.redare, 10, 25_200, CEAS0 + 1.5)
        self.s.inainte(salt("06:00", 2.0), self.redare, 20, p, CEAS0 + 2.5)
        self.assertEqual((self.ecou(21)["inceput"], self.ecou(21)["stare"]), ("06:00", "respins"))

    def test_starea_se_scrie_cu_json(self):
        self.s.inainte(salt("08:00"), self.redare, 10, 25_200, CEAS0 + 1.5)
        st = self.s.stare(11)
        self.assertEqual(set(st), {"permis", "ecou"})
        self.assertEqual(json.loads(json.dumps(st, ensure_ascii=False)), st)
        st["ecou"]["t"] = 999                                                            # o copie: starea nu se poate strica din afară
        self.assertEqual(self.ecou(11)["t"], 10)
        self.assertEqual(json.dumps(R.SaltRedare(CEAS0, False).stare(1)), '{"permis": false, "ecou": null}')


if __name__ == "__main__":
    unittest.main()
