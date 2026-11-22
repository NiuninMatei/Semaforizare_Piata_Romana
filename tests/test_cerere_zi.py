"""Teste pentru tabelul cererii zilei redate în geamăn (`romana.bridge.cerere_zi`): tabelul publicat al zilei de 8.11.2026
e chiar estimarea existentă (`od_estimation.estimate` cu config/demand_v2.json), sferturile lipsă au motivul lor, construirea
e deterministă, amprentele nu depind de terminațiile de rând, iar funcțiile pure ale geamănului (sfertul unui minut, ceasul
redării, ora de pornire, banda și cheia `cerere` a stării) își țin marginile. Fără SUMO; pandas doar unde se reface estimarea.

Rulare:  set PYTHONPATH=src && python -m unittest tests.test_cerere_zi
"""
import contextlib
import copy
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from romana.bridge import cerere_zi as cz
from romana.common import CONFIG_DIR, COUNTS_COR_DIR, ROOT, load_json

ZI = "2026-11-08"
CSV = COUNTS_COR_DIR / f"numaratori_{ZI}.csv"
PUBLICAT = ROOT / "docs" / "rezultate" / f"cerere_zi_{ZI}.json"
FISA = ROOT / "docs" / "rezultate" / "fisa_senzor_2026-11-14_0000.json"
CLASE = {"passenger", "bus", "truck", "motorcycle", "bicycle"}
CHEI_CERERE = ["sursa", "motiv", "zi", "inceput", "sfarsit", "ora", "intrari", "iesiri", "pietoni_h", "fereastra"]

_cache: dict = {}


def tabel_publicat() -> dict:
    if "publicat" not in _cache:
        _cache["publicat"] = json.loads(PUBLICAT.read_text(encoding="utf-8"))
    return _cache["publicat"]


def config_redare() -> dict:
    return json.loads(cz.CALE_CONFIG.read_text(encoding="utf-8"))


def numaratori():
    import pandas as pd
    return pd.read_csv(CSV, parse_dates=["inceput", "sfarsit"])


def estimarea() -> list[dict]:
    """`estimate` pe 8.11, refăcut aici, independent de modul."""
    if "estimare" not in _cache:
        from romana.bridge.od_estimation import estimate
        _cache["estimare"] = estimate(numaratori(), load_json("demand_v2.json"))
    return _cache["estimare"]


def tabel_refacut() -> dict:
    if "refacut" not in _cache:
        _cache["refacut"] = cz.construieste(ZI, load_json("demand_v2.json"), config_redare()["excluderi"])
    return _cache["refacut"]


def sfert(tabel: dict, inceput: str) -> dict:
    return next(s for s in tabel["sferturi"] if s["inceput"] == inceput)


def secunde(hhmmss: str) -> int:
    h, m, *s = (int(x) for x in hhmmss.split(":"))
    return h * 3600 + m * 60 + (s[0] if s else 0)


def tabel_mic() -> dict:
    """Un tabel de 96 de sferturi, doar cu 08:00 și 08:15 cu date (restul lipsă), pentru funcțiile pure."""
    sferturi = []
    for k in range(96):
        inc, sf = f"{k * 15 // 60:02d}:{k * 15 % 60:02d}", f"{(k + 1) * 15 // 60:02d}:{(k + 1) * 15 % 60:02d}"
        sferturi.append({"inceput": inc, "sfarsit": sf, "lipsa": "fără numărători"})
    for k, f in ((32, 1.0), (33, 2.0)):
        sferturi[k] = {"inceput": sferturi[k]["inceput"], "sfarsit": sferturi[k]["sfarsit"], "durata_s": 900,
                       "intrari_veh_h": {"magheru": 600.0 * f, "catargiu": 300.0 * f, "dacia_est": 100.0 * f, "dacia_vest": 0.0},
                       "od_veh_h": [[0.0, 300.0 * f, 100.0 * f, 100.0 * f, 50.0 * f, 50.0 * f],
                                    [150.0 * f, 0.0, 75.0 * f, 75.0 * f, 0.0, 0.0],
                                    [50.0 * f, 50.0 * f, 0.0, 0.0, 0.0, 0.0],
                                    [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]],
                       "pondere_clase": {"passenger": 0.9, "bus": 0.1, "bicycle": 0.0},
                       "pietoni_h": 120.0 * f, "lipsa": None}
    return {"zi": ZI, "origini": ["magheru", "catargiu", "dacia_est", "dacia_vest"], "destinatii": list(cz.DESTINATII),
            "sferturi": sferturi}


class TestTabelulPublicat(unittest.TestCase):
    def test_tabelul_publicat_e_estimarea(self):
        tabel = tabel_publicat()
        recs = {r["inceput"][11:16]: r for r in estimarea()}
        cu_date = [s for s in tabel["sferturi"] if not s["lipsa"]]
        self.assertGreater(len(cu_date), 80)
        for s in cu_date:
            with self.subTest(sfert=s["inceput"]):
                r = recs[s["inceput"]]
                self.assertEqual(s["intrari_veh_h"], r["intrari_veh_h"])
                self.assertEqual(s["od_veh_h"], r["od_veh_h"])
                self.assertEqual(s["pondere_clase"], r["pondere_clase"])
                self.assertEqual(s["pietoni_h"], r["pietoni_h"])
                self.assertEqual(s["durata_s"], r["durata_s"])
        self.assertEqual(tabel["origini"], estimarea()[0]["origini"])
        self.assertEqual(tabel["destinatii"], estimarea()[0]["destinatii"])
        self.assertEqual(tuple(tabel["destinatii"]), cz.DESTINATII)
        # fiecare sfert al estimării are locul lui în tabel: cu date ori lipsă, cu motivul
        self.assertEqual({s["inceput"] for s in tabel["sferturi"] if "durata_s" in s}, set(recs))

    def test_96_de_sferturi_pe_grila(self):
        sferturi = tabel_publicat()["sferturi"]
        self.assertEqual(len(sferturi), 96)
        for k, s in enumerate(sferturi):
            self.assertEqual(s["inceput"], f"{k * 15 // 60:02d}:{k * 15 % 60:02d}")
            self.assertEqual(s["sfarsit"], f"{(k + 1) * 15 // 60:02d}:{(k + 1) * 15 % 60:02d}")
        self.assertEqual(sferturi[0]["inceput"], "00:00")
        self.assertEqual(sferturi[-1]["inceput"], "23:45")
        self.assertEqual(sferturi[-1]["sfarsit"], "24:00")

    def test_sferturile_lipsa(self):
        tabel = tabel_publicat()
        motiv = config_redare()["excluderi"]["11:00-11:30"]
        lipsa = {s["inceput"]: s for s in tabel["sferturi"] if s["lipsa"]}
        self.assertEqual(set(lipsa), {"11:00", "11:15"})
        for s in lipsa.values():
            self.assertEqual(s["lipsa"], motiv)
            self.assertFalse({"intrari_veh_h", "od_veh_h", "pondere_clase", "pietoni_h"} & set(s))
        self.assertEqual(lipsa["11:00"]["durata_s"], 774)        # 11:00–11:12:54, oprirea anunțată
        self.assertIsNone(cz.cerere_sfert(tabel, 11 * 60 + 5))
        self.assertIsNone(cz.cerere_sfert(tabel, 11 * 60 + 29.99))
        self.assertIsNotNone(cz.cerere_sfert(tabel, 11 * 60 + 30))
        self.assertEqual(tabel["excluderi"], config_redare()["excluderi"])

    def test_sfert_fara_numaratori_ori_scurt(self):
        import pandas as pd
        df = numaratori()
        df = df[df["inceput"] != pd.Timestamp(f"{ZI} 03:00")].copy()
        scurt = df["inceput"] == pd.Timestamp(f"{ZI} 05:00")
        df.loc[scurt, "sfarsit"] = pd.Timestamp(f"{ZI} 05:10")
        df.loc[df["inceput"] == pd.Timestamp(f"{ZI} 06:00"), "sfarsit"] = pd.Timestamp(f"{ZI} 06:14")     # 840 s: sub 14,5 min
        dupa = "primul sfert după o întrerupere (repornirea are date parțiale)"
        with tempfile.TemporaryDirectory() as d:
            df.to_csv(Path(d) / CSV.name, index=False, date_format="%Y-%m-%d %H:%M:%S")
            with mock.patch.object(cz, "COUNTS_COR_DIR", Path(d)):
                tabel = cz.construieste(ZI, load_json("demand_v2.json"), {})
                lipsa = {s["inceput"]: s["lipsa"] for s in tabel["sferturi"] if s["lipsa"]}
                # fără excluderi date: sfertul absent, cele sub 14,5 min (și 11:00, 774 s, al opririi anunțate) și primul sfert
                # de după fiecare (11:15: repornirea, cu durata întreagă în numărători, deși are ≈77 s de date)
                self.assertEqual(lipsa, {"03:00": "fără numărători", "03:15": dupa,
                                         "05:00": "interval scurt în numărători: 600 s din 900", "05:15": dupa,
                                         "06:00": "interval scurt în numărători: 840 s din 900", "06:15": dupa,
                                         "11:00": "interval scurt în numărători: 774 s din 900", "11:15": dupa})
                self.assertNotIn("durata_s", sfert(tabel, "03:00"))
                self.assertEqual(sfert(tabel, "05:00")["durata_s"], 600)
                self.assertEqual(sfert(tabel, "11:15")["durata_s"], 900)
                self.assertIsNone(sfert(tabel, "11:30")["lipsa"])
                # rânduri dublate (ca la ora dublată de la schimbarea orei): construirea se oprește
                pd.concat([df, df.iloc[:1]]).to_csv(Path(d) / CSV.name, index=False, date_format="%Y-%m-%d %H:%M:%S")
                with self.assertRaises(SystemExit):
                    cz.construieste(ZI, load_json("demand_v2.json"), {})

    def test_regula_lantului_pe_alta_zi(self):
        """Pe 1.11, fără nicio excludere scrisă (nici config/excluderi_cor.json): colectarea pornește la 08:15 (759 s) și se
        oprește la 21:30 (846 s); lipsesc sferturile absente, cele scurte și primul sfert întreg de după fiecare gol (09:00,
        22:45), regula lui lant_zilnic.goluri_grila. Cu excluderile măsurii noi, citite singure, ele se adaugă, cu motivul lor."""
        from romana.bridge import scenarii_zi
        zi = "2026-11-01"
        if not (COUNTS_COR_DIR / f"numaratori_{zi}.csv").exists():
            self.skipTest(f"lipsesc numărătorile din {zi}")
        cfg = load_json("demand_v2.json")
        with mock.patch.object(scenarii_zi, "EXCLUDERI_COR", Path(tempfile.gettempdir()) / "nu_exista_excluderi_cor.json"):
            tabel = cz.construieste(zi, cfg, {})
        lipsa = {s["inceput"]: s["lipsa"] for s in tabel["sferturi"] if s["lipsa"]}
        dupa = "primul sfert după o întrerupere (repornirea are date parțiale)"
        self.assertEqual(lipsa["08:15"], "interval scurt în numărători: 759 s din 900")
        self.assertEqual(lipsa["21:30"], "interval scurt în numărători: 846 s din 900")
        self.assertEqual((lipsa["09:00"], lipsa["22:45"]), (dupa, dupa))
        self.assertEqual(lipsa["08:30"], "fără numărători")
        self.assertNotIn("09:15", lipsa)
        self.assertNotIn("23:00", lipsa)
        self.assertEqual(tabel["excluderi"], {})
        cu_cor = cz.construieste(zi, cfg, {})
        motiv = f"excludere a măsurii noi pentru {zi} (config/excluderi_cor.json)"
        self.assertEqual(cu_cor["excluderi"], {x: motiv for x in scenarii_zi.excluderi_cor(zi)})
        self.assertEqual(sfert(cu_cor, "09:00")["lipsa"], motiv)              # 08:00-09:15 din config/excluderi_cor.json
        self.assertIsNone(sfert(cu_cor, "09:15")["lipsa"])

    def test_opririle_din_fisa_acopera_doar_sferturi_lipsa(self):
        """Fiecare oprire a zilei din fișa senzorului cade doar pe sferturi lipsă: de la sfertul opririi până la sfertul repornirii."""
        tabel = tabel_publicat()
        opriri = [o for o in json.loads(FISA.read_text(encoding="utf-8"))["opriri"]["lista"] if o["oprire"].startswith(ZI)]
        self.assertTrue(opriri)
        for o in opriri:
            m0, m1 = secunde(o["oprire"][11:19]) // 900, secunde(o["repornire"][11:19]) // 900
            for k in range(m0, m1 + 1):
                with self.subTest(oprire=o["oprire"], sfert=k):
                    self.assertTrue(tabel["sferturi"][k]["lipsa"])

    def test_alta_zi_in_numaratori_opreste(self):
        import pandas as pd
        df = numaratori()
        df.loc[df.index[-1], ["inceput", "sfarsit"]] = [pd.Timestamp("2026-11-09 00:00"), pd.Timestamp("2026-11-09 00:15")]
        with tempfile.TemporaryDirectory() as d:
            df.to_csv(Path(d) / CSV.name, index=False, date_format="%Y-%m-%d %H:%M:%S")
            with mock.patch.object(cz, "COUNTS_COR_DIR", Path(d)), self.assertRaises(SystemExit) as e:
                cz.construieste(ZI, load_json("demand_v2.json"), {})
        self.assertIn("altă zi", str(e.exception.code))

    def test_ipotezele_numite(self):
        m = tabel_publicat()["metoda"]
        self.assertIn("agenți ai simulării, nu persoane", m["ipoteze"])
        self.assertIn("TU-79", m["ipoteze"])
        self.assertIn("duminica", m["ipoteze"])
        self.assertIn("fără factori", m["estimare"])
        # 07:00 și 07:15 (8.11): Soarele sub +1,9°, în banda pe care clipurile de referință n-o acoperă
        self.assertIn("07:00, 07:15", m["factori_extrapolati"])
        self.assertNotIn("07:30", m["factori_extrapolati"])

    def test_excluderile_pe_grila(self):
        self.assertEqual(set(cz.sferturi_excluse({"11:00-11:30": "x"})), {660, 675})
        self.assertEqual(set(cz.sferturi_excluse({"23:45-24:00": "x"})), {1425})
        for rau in ({"11:05-11:30": "x"}, {"11:30-11:00": "x"}, {"11:00-11:30": ""}, {"11:00_11:30": "x"}):
            with self.subTest(excluderi=rau), self.assertRaises(ValueError):
                cz.sferturi_excluse(rau)


class TestConstruirea(unittest.TestCase):
    def test_construirea_e_determinista_si_publicata(self):
        cfg = load_json("demand_v2.json")
        a = cz.construieste(ZI, cfg, config_redare()["excluderi"])
        b = tabel_refacut()
        self.assertEqual(cz._text_tabel(a), cz._text_tabel(b))
        self.assertEqual(a, tabel_publicat())
        self.assertEqual(json.loads(cz._text_tabel(a)), tabel_publicat())
        with contextlib.redirect_stdout(io.StringIO()):
            cz.main(["--verifica"])                      # codul 0: se întoarce fără SystemExit

    def test_verifica_prinde_o_cifra_schimbata_fara_sa_scrie(self):
        stricat = copy.deepcopy(tabel_publicat())
        s = sfert(stricat, "08:00")
        s["intrari_veh_h"]["magheru"] = s["intrari_veh_h"]["magheru"] + 0.1
        with tempfile.TemporaryDirectory() as d:
            cale_tabel = Path(d) / "cerere.json"
            cale_tabel.write_text(json.dumps(stricat, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            inainte = cale_tabel.read_bytes()
            conf = {**config_redare(), "tabel": str(cale_tabel)}
            cale_conf = Path(d) / "redare_zi.json"
            cale_conf.write_text(json.dumps(conf, ensure_ascii=False), encoding="utf-8")
            iesire = io.StringIO()
            with mock.patch.object(cz, "CALE_CONFIG", cale_conf), contextlib.redirect_stdout(iesire), \
                    self.assertRaises(SystemExit) as e:
                cz.main(["--verifica"])
            self.assertEqual(e.exception.code, 1)
            self.assertIn("sfertul 08:00", iesire.getvalue())
            self.assertEqual(cale_tabel.read_bytes(), inainte)
            # o cheie de deasupra sferturilor (amprenta numărătorilor), cu sferturile neatinse
            alt = copy.deepcopy(tabel_publicat())
            alt["numaratori_sha256"] = "0" * 16
            cale_tabel.write_text(json.dumps(alt, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            iesire = io.StringIO()
            with mock.patch.object(cz, "CALE_CONFIG", cale_conf), contextlib.redirect_stdout(iesire), \
                    self.assertRaises(SystemExit) as e:
                cz.main(["--verifica"])
            self.assertEqual(e.exception.code, 1)
            self.assertIn("cheia numaratori_sha256", iesire.getvalue())
            self.assertNotIn("sfertul", iesire.getvalue())

    def test_amprentele(self):
        from romana.bridge import scenarii_zi
        tabel = tabel_publicat()
        self.assertEqual(tabel["cerere"], "config/demand_v2.json")
        self.assertEqual(tabel["cerere_sha256"], scenarii_zi.amprenta_cerere())
        self.assertEqual(tabel["numaratori"], f"data/counts_cor/numaratori_{ZI}.csv")
        lf = CSV.read_bytes().replace(b"\r\n", b"\n")
        self.assertEqual(tabel["numaratori_sha256"], hashlib.sha256(lf).hexdigest()[:16])
        self.assertEqual(tabel["numaratori_sha256"], cz.amprenta(CSV))
        with tempfile.TemporaryDirectory() as d:
            for sursa in (CSV, CONFIG_DIR / "demand_v2.json"):
                text = sursa.read_bytes().replace(b"\r\n", b"\n")
                crlf, doar_lf = Path(d) / "crlf.txt", Path(d) / "lf.txt"
                crlf.write_bytes(text.replace(b"\n", b"\r\n"))
                doar_lf.write_bytes(text)
                self.assertEqual(cz.amprenta(crlf), cz.amprenta(doar_lf))
                self.assertEqual(cz.amprenta(crlf), cz.amprenta(sursa))


class TestCerereaSfertului(unittest.TestCase):
    def test_cerere_sfert_marginile(self):
        tabel = tabel_publicat()
        self.assertEqual(cz.cerere_sfert(tabel, secunde("08:14:59") / 60)["inceput"], "08:00")
        self.assertEqual(cz.cerere_sfert(tabel, secunde("08:15:00") / 60)["inceput"], "08:15")
        self.assertEqual(cz.cerere_sfert(tabel, 1440)["inceput"], "00:00")
        self.assertEqual(cz.cerere_sfert(tabel, 1439.99)["inceput"], "23:45")
        self.assertEqual(cz.cerere_sfert(tabel, 1440 + 8 * 60)["inceput"], "08:00")
        self.assertEqual(cz.cerere_sfert(tabel, 0)["inceput"], "00:00")
        self.assertEqual(cz.cerere_sfert(tabel, 495)["sfarsit"], "08:30")
        with self.assertRaises(ValueError):
            cz.cerere_sfert(tabel, -1)
        self.assertIsNone(cz.cerere_sfert(tabel, 11 * 60))
        self.assertIsNone(cz.cerere_sfert(tabel_mic(), 7 * 60))
        # intrările sunt cele din tabel, nu o copie schimbată
        s = cz.cerere_sfert(tabel, 8 * 60)
        self.assertEqual(s["intrari_veh_h"], sfert(tabel, "08:00")["intrari_veh_h"])

    def test_virajele_insumeaza_1(self):
        tabel = tabel_publicat()
        for s in tabel["sferturi"]:
            if s["lipsa"]:
                continue
            c = cz.cerere_sfert(tabel, cz.minut(s["inceput"]))
            for o, rand in c["viraje"].items():
                with self.subTest(sfert=s["inceput"], origine=o):
                    self.assertAlmostEqual(sum(rand.values()), 1.0, delta=1e-9)
                    self.assertEqual(list(rand), tabel["destinatii"])
                    self.assertTrue(all(p >= 0 for p in rand.values()))
        mic = cz.cerere_sfert(tabel_mic(), 8 * 60)
        self.assertNotIn("dacia_vest", mic["viraje"])                 # rândul ei e zero
        self.assertEqual(mic["intrari_veh_h"]["dacia_vest"], 0.0)
        self.assertEqual(mic["viraje"]["magheru"]["catargiu"], 0.5)

    def test_iesirile_sunt_sumele_coloanelor(self):
        tabel = tabel_publicat()
        for inc in ("07:00", "08:00", "09:15", "17:45"):
            s = sfert(tabel, inc)
            c = cz.cerere_sfert(tabel, cz.minut(inc))
            with self.subTest(sfert=inc):
                for j, d in enumerate(tabel["destinatii"]):
                    self.assertAlmostEqual(c["iesiri_veh_h"][d], sum(r[j] for r in s["od_veh_h"]), delta=0.05)
                din_viraje = cz.iesiri_din_viraje(c["intrari_veh_h"], c["viraje"])
                self.assertEqual(list(din_viraje), list(cz.DESTINATII))
                for d in tabel["destinatii"]:
                    self.assertAlmostEqual(din_viraje[d], c["iesiri_veh_h"][d], delta=0.2)
        self.assertEqual(cz.iesiri_din_viraje({"magheru": 100.0}, {"magheru": {"catargiu": 1.0}}),
                         {"magheru": 0.0, "catargiu": 100.0, "dacia_est": 0.0, "dacia_vest": 0.0, "mendeleev": 0.0,
                          "caderea_bastiliei": 0.0})

    def test_pietonii_o_singura_data(self):
        import pandas as pd
        cfg = load_json("demand_v2.json")
        self.assertEqual((cfg["factor_extrapolare_pietoni"], cfg["factor_pietoni_masurati"]), (3.27, 0.25))
        df = numaratori()
        for inc in ("08:00", "18:00"):
            sub = df[(df["inceput"] == pd.Timestamp(f"{ZI} {inc}")) & (df["tip"] == "pietoni")]
            asteptat = round(float(sub["numar"].sum()) * 3.27 * 0.25 / 0.25, 1)
            with self.subTest(sfert=inc):
                self.assertGreater(asteptat, 0)
                self.assertEqual(sfert(tabel_publicat(), inc)["pietoni_h"], asteptat)
                self.assertEqual(cz.cerere_sfert(tabel_publicat(), cz.minut(inc))["pietoni_h"], asteptat)
                stare = cz.stare_zi(cz.Redare(ZI, (25200, 34200), tabel_publicat()),
                                    cz.cerere_sfert(tabel_publicat(), cz.minut(inc)), cz.minut(inc) * 60, None)
                self.assertEqual(stare["pietoni_h"], round(asteptat))

    def test_ponderile_fara_zero_si_fara_pieton(self):
        tabel = tabel_publicat()
        for s in tabel["sferturi"]:
            if s["lipsa"]:
                continue
            p = cz.cerere_sfert(tabel, cz.minut(s["inceput"]))["pondere_clase"]
            with self.subTest(sfert=s["inceput"]):
                self.assertTrue(p)
                self.assertTrue(all(v > 0 for v in p.values()))
                self.assertLessEqual(set(p), CLASE)
                self.assertAlmostEqual(sum(p.values()), 1.0, delta=0.003)
        self.assertEqual(cz.cerere_sfert(tabel_mic(), 8 * 60)["pondere_clase"], {"passenger": 0.9, "bus": 0.1})


class TestCeasul(unittest.TestCase):
    F = (secunde("07:00"), secunde("09:30"))

    def test_ceasul_redarii(self):
        p = secunde("08:10")
        self.assertEqual(cz.ceas_redarii(0, p, self.F), secunde("08:10"))
        self.assertEqual(cz.ceas_redarii(299, p, self.F), secunde("08:14:59"))
        self.assertEqual(cz.ceas_redarii(300, p, self.F), secunde("08:15"))
        self.assertEqual(cz.ceas_redarii(4799, p, self.F), secunde("09:29:59"))
        self.assertEqual(cz.ceas_redarii(4800, p, self.F), secunde("07:00"))      # 09:30 → reluarea de la 07:00
        self.assertEqual(cz.ceas_redarii(4801, p, self.F), secunde("07:00:01"))
        self.assertEqual(cz.ceas_redarii(4800 + 9000 * 7, p, self.F), secunde("07:00"))
        self.assertEqual(cz.ceas_redarii(10 ** 6, p, self.F), secunde("07:00") + (secunde("01:10") + 10 ** 6) % 9000)
        self.assertEqual(cz.ceas_redarii(9000, secunde("07:00"), self.F), secunde("07:00"))
        self.assertEqual(cz.ceas_redarii(8999, secunde("07:00"), self.F), secunde("09:29:59"))
        for t in range(0, 30000, 97):
            self.assertTrue(self.F[0] <= cz.ceas_redarii(t, p, self.F) < self.F[1])
        with self.assertRaises(ValueError):
            cz.ceas_redarii(0, p, (self.F[1], self.F[0]))
        # sfertul de la marginea 08:14:59 / 08:15:00, prin ceas
        tabel = tabel_publicat()
        self.assertEqual(cz.cerere_sfert(tabel, cz.ceas_redarii(299, p, self.F) / 60)["inceput"], "08:00")
        self.assertEqual(cz.cerere_sfert(tabel, cz.ceas_redarii(300, p, self.F) / 60)["inceput"], "08:15")

    def test_secunda_de_pornire(self):
        zi = datetime(2026, 12, 6)
        self.assertEqual(cz.secunda_de_pornire(self.F, None, zi.replace(hour=8, minute=10, second=23)), 29423)
        self.assertEqual(cz.secunda_de_pornire(self.F, None, zi.replace(hour=6, minute=59)), 25200)
        self.assertEqual(cz.secunda_de_pornire(self.F, None, zi.replace(hour=9, minute=30)), 25200)   # capătul nu intră
        self.assertEqual(cz.secunda_de_pornire(self.F, None, zi.replace(hour=9, minute=29, second=59)), 34199)
        self.assertEqual(cz.secunda_de_pornire(self.F, None, zi.replace(hour=12)), 25200)
        self.assertEqual(cz.secunda_de_pornire(self.F, "08:00", zi.replace(hour=12)), 28800)
        self.assertEqual(cz.secunda_de_pornire(self.F, "07:00", zi.replace(hour=8)), 25200)
        for rau in ("09:30", "06:45", "7:00", "25:00", "08:00:00", "08:60", ""):
            with self.subTest(ora=rau), self.assertRaises(ValueError):
                cz.secunda_de_pornire(self.F, rau, zi)

    def test_minutul(self):
        self.assertEqual(cz.minut("00:00"), 0)
        self.assertEqual(cz.minut("08:15"), 495)
        self.assertEqual(cz.minut("24:00"), 1440)
        for rau in ("24:15", "7:00", "08:75", "ab:cd", None):
            with self.subTest(text=rau), self.assertRaises(ValueError):
                cz.minut(rau)


class TestConfigul(unittest.TestCase):
    def test_configul_redarii(self):
        conf = config_redare()
        redare = cz.incarca()
        self.assertEqual(conf["zi"], ZI)
        self.assertEqual(redare.zi, conf["zi"])
        self.assertEqual(redare.tabel["zi"], conf["zi"])
        self.assertEqual(ROOT / conf["tabel"], PUBLICAT)
        a, b = redare.fereastra
        self.assertEqual(conf["fereastra"]["inceput"], "07:00")
        self.assertEqual(a, secunde("07:00"))
        self.assertEqual(a % 900, 0)
        self.assertEqual(b % 900, 0)
        self.assertLess(a, b)
        self.assertLessEqual(b, secunde("09:30"))
        self.assertTrue(conf["excluderi"])
        for interval, motiv in conf["excluderi"].items():
            self.assertTrue(motiv.strip())
            self.assertTrue(cz.sferturi_excluse({interval: motiv}))
        # excluderea zilei se sprijină pe oprirea anunțată din fișa senzorului publicată
        opriri = json.loads(FISA.read_text(encoding="utf-8"))["opriri"]["lista"]
        o = next(x for x in opriri if x["oprire"].startswith(ZI))
        self.assertTrue(o["anuntata"])
        motiv = conf["excluderi"]["11:00-11:30"]
        self.assertIn(o["oprire"][11:], motiv)
        self.assertIn(o["repornire"][11:], motiv)
        self.assertIn("fisa_senzor_2026-11-14_0000.json", motiv)

    def test_incarca_refuza_cu_motiv(self):
        conf = config_redare()
        cazuri = {
            "lipsește": None,
            "altei zile": {**conf, "zi": "2026-11-09"},
            "grila de 15 min": {**conf, "fereastra": {"inceput": "07:00", "sfarsit": "09:20"}},
            "înaintea capătului": {**conf, "fereastra": {"inceput": "09:30", "sfarsit": "07:00"}},
            "lipsește tabelul": {**conf, "tabel": "docs/rezultate/nu_exista.json"},
            "cheia": {k: v for k, v in conf.items() if k != "fereastra"},
        }
        with tempfile.TemporaryDirectory() as d:
            for i, (asteptat, continut) in enumerate(cazuri.items()):
                cale = Path(d) / f"conf_{i}.json"
                if continut is not None:
                    cale.write_text(json.dumps(continut, ensure_ascii=False), encoding="utf-8")
                with self.subTest(caz=asteptat), self.assertRaises(ValueError) as e:
                    cz.incarca(cale)
                self.assertIn(asteptat, str(e.exception))
            scurt = copy.deepcopy(tabel_publicat())
            scurt["sferturi"] = scurt["sferturi"][:95]
            (Path(d) / "scurt.json").write_text(json.dumps(scurt), encoding="utf-8")
            cale = Path(d) / "scurt_conf.json"
            cale.write_text(json.dumps({**conf, "tabel": str(Path(d) / "scurt.json")}), encoding="utf-8")
            with self.assertRaises(ValueError) as e:
                cz.incarca(cale)
            self.assertIn("96", str(e.exception))
            # calea implicită se citește la chemare, deci se poate înlocui în teste
            with mock.patch.object(cz, "CALE_CONFIG", Path(d) / "nu_exista.json"), self.assertRaises(ValueError):
                cz.incarca()


class TestStarea(unittest.TestCase):
    def test_banda(self):
        redare = cz.incarca()
        b = cz.banda(redare.tabel, redare.fereastra, 2060.0)
        a, c = redare.fereastra
        self.assertEqual(list(b), ["inceput", "sfarsit", "profil_veh_h", "sferturi"])
        self.assertEqual((b["inceput"], b["sfarsit"]), (cz._hhmm(a), cz._hhmm(c)))
        self.assertEqual(len(b["sferturi"]), (c - a) // 900)
        self.assertEqual(b["profil_veh_h"], 2060)
        self.assertIsInstance(b["profil_veh_h"], int)
        self.assertEqual(b["profil_veh_h"], round(sum(load_json("demand_v2.json")["profil_referinta"]["intrari_veh_h"].values())))
        for x in b["sferturi"]:
            s = sfert(redare.tabel, x["inceput"])
            self.assertEqual(x["veh_h"], round(sum(s["intrari_veh_h"].values())))
            self.assertIsInstance(x["veh_h"], int)
        self.assertEqual(sfert_banda(b, "08:00"), 1482)
        # un sfert lipsă din fereastră: null
        lipsa = cz.banda(redare.tabel, (secunde("10:45"), secunde("11:45")), 2060)
        self.assertEqual([x["veh_h"] is None for x in lipsa["sferturi"]], [False, True, True, False])
        json.dumps(b)

    def test_starile(self):
        redare = cz.incarca()
        b = cz.banda(redare.tabel, redare.fereastra, 2060)
        s = cz.cerere_sfert(redare.tabel, 29423 / 60)
        zi = cz.stare_zi(redare, s, 29423, b)
        self.assertEqual(list(zi), CHEI_CERERE)
        self.assertEqual((zi["sursa"], zi["motiv"], zi["zi"]), ("zi", None, ZI))
        self.assertEqual((zi["inceput"], zi["sfarsit"], zi["ora"]), ("08:00", "08:15", "08:10:23"))
        self.assertEqual(zi["intrari"], {"magheru": 747, "catargiu": 594, "dacia_est": 95, "dacia_vest": 45})
        self.assertEqual(list(zi["iesiri"]), list(cz.DESTINATII))
        self.assertEqual(zi["iesiri"], {"magheru": 580, "catargiu": 684, "dacia_est": 127, "dacia_vest": 56, "mendeleev": 10,
                                        "caderea_bastiliei": 25})
        self.assertEqual(zi["pietoni_h"], 118)
        self.assertIs(zi["fereastra"], b)
        for v in (*zi["intrari"].values(), *zi["iesiri"].values(), zi["pietoni_h"]):
            self.assertIsInstance(v, int)
        ref = load_json("demand_v2.json")["profil_referinta"]
        viraje = {"magheru": {"catargiu": 0.5, "dacia_est": 0.5}, "catargiu": {"magheru": 1.0},
                  "dacia_est": {"magheru": 1.0}, "dacia_vest": {"magheru": 1.0}}
        pr = cz.stare_profil(ref["intrari_veh_h"], viraje, ref["pietoni_h"], "--trafic profil")
        self.assertEqual(list(pr), CHEI_CERERE)
        self.assertEqual((pr["sursa"], pr["motiv"]), ("profil", "--trafic profil"))
        self.assertEqual([pr[k] for k in ("zi", "inceput", "sfarsit", "ora", "fereastra")], [None] * 5)
        self.assertEqual(pr["intrari"], {"magheru": 720, "catargiu": 620, "dacia_est": 390, "dacia_vest": 330})
        self.assertEqual(pr["iesiri"]["magheru"], 620 + 390 + 330)
        self.assertEqual(pr["iesiri"]["catargiu"], 360)
        self.assertEqual(pr["iesiri"]["mendeleev"], 0)
        self.assertEqual(pr["pietoni_h"], 1200)
        rz = cz.stare_profil(ref["intrari_veh_h"], viraje, ref["pietoni_h"], "sfert lipsă", redare, secunde("11:05:07"), b)
        self.assertEqual(list(rz), CHEI_CERERE)
        self.assertEqual((rz["zi"], rz["inceput"], rz["sfarsit"], rz["ora"], rz["motiv"]),
                         (ZI, "11:00", "11:15", "11:05:07", "sfert lipsă"))
        self.assertIs(rz["fereastra"], b)
        for st in (zi, pr, rz):
            self.assertEqual(json.loads(json.dumps(st)), st)
            for v in (*st["intrari"].values(), *st["iesiri"].values(), st["pietoni_h"]):
                self.assertIsInstance(v, int)


def sfert_banda(b: dict, inceput: str):
    return next(x["veh_h"] for x in b["sferturi"] if x["inceput"] == inceput)


class TestFaraSchimbari(unittest.TestCase):
    def test_fara_pandas_la_rulare(self):
        env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
        r = subprocess.run([sys.executable, "-B", "-c",
                            "import sys, romana.bridge.cerere_zi as c; c.incarca(); print('pandas' in sys.modules)"],
                           cwd=str(ROOT), env=env, capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "False")

    def test_demand_v2_neschimbat(self):
        git = shutil.which("git")
        if not git or subprocess.run([git, "-C", str(ROOT), "rev-parse", "--git-dir"], capture_output=True).returncode:
            self.skipTest("fără git: amprenta lui demand_v2.json e verificată în test_amprentele")
        r = subprocess.run([git, "-C", str(ROOT), "diff", "--quiet", "HEAD", "--", "config/demand_v2.json"],
                           capture_output=True, timeout=60)
        self.assertEqual(r.returncode, 0, "config/demand_v2.json e schimbat față de commit")
        self.assertFalse({"redare", "redare_zi", "zi_redata"} & set(load_json("demand_v2.json")))


if __name__ == "__main__":
    unittest.main()
