"""Saltul la un sfert în bucla geamănului (live_twin.py): rândurile buclei și opțiunea `--fara-salt`, fără SUMO; apoi
bucla adevărată, cu SUMO, pe ziua redată, într-un dosar temporar (sare peste, ca `TestBucla`, dacă SUMO ori rutele
candidate lipsesc): salturile se scriu în `salt.json` după stări date, iar starea următoare are chiar sfertul cerut.

Rulare:  set PYTHONPATH=src && python -m unittest tests.test_live_twin_salt
"""
import contextlib
import inspect
import io
import json
import os
import random
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from romana.bridge import cerere_zi as Z
from romana.bridge import live_twin as L
from romana.bridge import salt_redare as R
from tests.test_live_twin_pasi import ZI, lipseste_pentru_geaman


class _Oprit(Exception):
    """Ridicată în locul lacătului: opțiunile au trecut de verificare, iar SUMO nu pornește."""


class TestRandurileBuclei(unittest.TestCase):
    def test_ordinea_in_bucla(self):
        sursa = inspect.getsource(L.main)
        for bucata in ("SaltRedare(", "salt.inainte(", '"salt": salt.stare(t)', 'citeste_saltul(LIVE / "salt.json")'):
            self.assertEqual(sursa.count(bucata), 1, bucata)
        self.assertEqual(sursa.count("    salt = SaltRedare(time.time(), redare is not None and not args.fara_salt)"), 1)
        self.assertEqual(sursa.count('            pornire_s = salt.inainte(citeste_saltul(LIVE / "salt.json"), redare, t, pornire_s, time.time())\n'
                                     "            if redare is not None:\n"), 1)
        # saltul se face lângă canal, înaintea buclei; în buclă, saltul e judecat înaintea cererii secundei, iar starea se scrie după
        ordine = ["canal = Canal(time.time())", "salt = SaltRedare(", "    try:\n        while", "salt.inainte(", "cererea_secundei(",
                  "t += 1", '"salt": salt.stare(t)', "scrie_stare(LIVE, state)"]
        pozitii = [sursa.index(x) for x in ordine]
        self.assertEqual(pozitii, sorted(pozitii))
        self.assertLess(sursa.index('"cerere": cerere_st'), sursa.index('"salt": salt.stare(t)'))
        modul = inspect.getsource(L)
        self.assertIn("from romana.bridge.salt_redare import SaltRedare, citeste_saltul\n", modul)
        self.assertIs(L.SaltRedare, R.SaltRedare)
        self.assertIs(L.citeste_saltul, R.citeste_saltul)
        self.assertIn("[--fara-salt]", L.__doc__)

    def test_optiunea_fara_salt(self):
        for argv in (["--fara-salt"], ["--fara-salt", "--ora-zilei", "08:00"], ["--trafic", "profil", "--fara-salt"]):
            with mock.patch.object(L, "ia_lacatul", side_effect=_Oprit) as lacat, contextlib.redirect_stdout(io.StringIO()):
                with self.assertRaises(_Oprit):
                    L.main(argv)
            self.assertTrue(lacat.called, argv)
        ajutor = io.StringIO()
        with contextlib.redirect_stdout(ajutor), self.assertRaises(SystemExit):
            L.main(["--help"])
        self.assertIn("--fara-salt", ajutor.getvalue())
        self.assertIn("fără saltul la un sfert", " ".join(ajutor.getvalue().split()))


class _CuBucla(unittest.TestCase):
    """Bucla adevărată pe ziua redată, `--viteza 0`, `--ora-zilei 08:00`, sămânța 20261108, într-un dosar temporar. După
    starea cu `timp_sim` T din SALTURI, învelișul lui `scrie_stare` scrie `salt.json` (ca serverul, dintr-o mișcare), deci
    bucla îl citește în iterația cu t = T, iar prima stare cu sfertul nou e T + 1."""

    DURATA, SALTURI, ARGV = 0, {}, ()

    @classmethod
    def setUpClass(cls):
        motiv = lipseste_pentru_geaman()
        if motiv:
            raise unittest.SkipTest(motiv)
        cls.redare = Z.incarca()
        cls.d = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.d, True)
        try:                                   # calcul greu: la prioritate scăzută (SUMO o moștenește)
            import psutil

            proces = psutil.Process()
            cls.addClassCleanup(proces.nice, proces.nice())
            proces.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
        except (ImportError, AttributeError):
            pass
        lacat = open(cls.d / "geaman.lock", "a+b")
        cls.addClassCleanup(lacat.close)
        originala, cls.stari, ultim = L.scrie_stare, [], [0.0]

        def inregistreaza(dosar, stare):
            cls.stari.append({k: json.loads(json.dumps(stare[k], ensure_ascii=False)) for k in
                              ("timp_sim", "cerere", "salt", "debite_folosite", "vehicule_injectate", "vehicule_fara_ruta")})
            rez = originala(dosar, stare)
            if stare["timp_sim"] in cls.SALTURI:
                ultim[0] = ts = max(time.time(), ultim[0] + 0.001)
                tmp = cls.d / "salt.json.tmp"
                tmp.write_text(json.dumps({"inceput": cls.SALTURI[stare["timp_sim"]], "timestamp": ts}), encoding="utf-8")
                os.replace(tmp, cls.d / "salt.json")
            return rez

        for nume, valoare in (("LIVE", cls.d), ("ia_lacatul", lambda dosar=None: lacat), ("scrie_stare", inregistreaza)):
            cls.addClassCleanup(setattr, L, nume, getattr(L, nume))
            setattr(L, nume, valoare)
        stare_aleatoare = random.getstate()
        cls.addClassCleanup(random.setstate, stare_aleatoare)
        random.seed(20261108)
        with contextlib.redirect_stdout(io.StringIO()):
            L.main(["--durata", str(cls.DURATA), "--viteza", "0", "--trafic", "zi", "--ora-zilei", "08:00", *cls.ARGV])
        cls.dupa = {s["timp_sim"]: s for s in cls.stari}

    @staticmethod
    def hhmmss(sec: int) -> str:
        return f"{sec // 3600:02d}:{sec % 3600 // 60:02d}:{sec % 60:02d}"


class TestBuclaSalt(_CuBucla):
    """300 s: salt la „09:00” după starea 60 și la „07:30” după starea 180."""

    DURATA, SALTURI = 300, {60: "09:00", 180: "07:30"}

    @staticmethod
    def secunda(k: int) -> int:
        """Secunda zilei redate a stării k (cererea secundei k − 1)."""
        return 28_800 + k - 1 if k <= 60 else 32_400 + k - 61 if k <= 180 else 27_000 + k - 181

    def test_starea_urmatoare_are_sfertul(self):
        self.assertEqual([s["timp_sim"] for s in self.stari], list(range(1, 301)))
        self.assertEqual((self.dupa[60]["cerere"]["inceput"], self.dupa[60]["cerere"]["ora"]), ("08:00", "08:00:59"))
        self.assertEqual((self.dupa[61]["cerere"]["inceput"], self.dupa[61]["cerere"]["ora"]), ("09:00", "09:00:00"))
        self.assertEqual(self.dupa[62]["cerere"]["ora"], "09:00:01")
        self.assertEqual((self.dupa[181]["cerere"]["inceput"], self.dupa[181]["cerere"]["ora"]), ("07:30", "07:30:00"))
        for s in self.stari:
            k, c, sec = s["timp_sim"], s["cerere"], self.secunda(s["timp_sim"])
            q = Z.cerere_sfert(self.redare.tabel, sec / 60)
            self.assertEqual((c["sursa"], c["zi"], c["inceput"], c["ora"]), ("zi", ZI, q["inceput"], self.hhmmss(sec)), k)
            self.assertEqual(s["debite_folosite"], q["intrari_veh_h"], k)         # debitele sunt ale sfertului din tabel

    def test_injectia_in_banda_poisson(self):
        for a, b in ((1, 60), (61, 180), (181, 300)):
            e = sum(sum(self.dupa[k]["debite_folosite"].values()) for k in range(a, b + 1)) / 3600
            inainte = self.dupa[a - 1]["vehicule_injectate"] + self.dupa[a - 1]["vehicule_fara_ruta"] if a > 1 else 0
            i = self.dupa[b]["vehicule_injectate"] + self.dupa[b]["vehicule_fara_ruta"] - inainte
            self.assertLessEqual(abs(i - e), 4 * e ** 0.5 + 2, (a, b, i, e))

    def test_ecoul_aplicat(self):
        self.assertEqual({s["salt"]["permis"] for s in self.stari}, {True})
        ecouri = {k: self.dupa[k]["salt"]["ecou"] for k in self.dupa}
        self.assertEqual([k for k, e in ecouri.items() if e is not None], [*range(61, 91), *range(181, 211)])
        for k, inceput, t in ((61, "09:00", 60), (90, "09:00", 60), (181, "07:30", 180), (210, "07:30", 180)):
            e = ecouri[k]
            self.assertEqual(tuple(e), R.CHEI_ECOU)
            self.assertEqual((e["inceput"], e["stare"], e["motiv"], e["t"], type(e["timestamp"]), type(e["citit_la"])),
                             (inceput, "aplicat", None, t, float, float), k)
        self.assertGreater(ecouri[181]["timestamp"], ecouri[61]["timestamp"])


class TestBuclaFaraSalt(_CuBucla):
    """120 s cu `--fara-salt`: același salt, după starea 60, e respins, iar ceasul redării merge mai departe neschimbat."""

    DURATA, SALTURI, ARGV = 120, {60: "09:00"}, ("--fara-salt",)

    def test_fara_salt(self):
        self.assertEqual([s["timp_sim"] for s in self.stari], list(range(1, 121)))
        self.assertEqual({s["salt"]["permis"] for s in self.stari}, {False})
        for s in self.stari:
            self.assertEqual(s["cerere"]["ora"], self.hhmmss(28_800 + s["timp_sim"] - 1), s["timp_sim"])
        ecouri = {k: self.dupa[k]["salt"]["ecou"] for k in self.dupa}
        self.assertEqual([k for k, e in ecouri.items() if e is not None], list(range(61, 71)))
        self.assertEqual((ecouri[61]["stare"], ecouri[61]["motiv"], ecouri[61]["t"]), ("respins", "oprit", 60))


if __name__ == "__main__":
    unittest.main()
