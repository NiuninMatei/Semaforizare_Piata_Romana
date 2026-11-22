"""Cum își publică geamănul starea (live_twin.scrie_stare): `sim_tmp.json`, apoi înlocuirea lui `sim_state.json`, reîncercată
cât serverul citește chiar atunci fișierul. Fără SUMO: doar funcția, într-un dosar temporar, cu `_inlocuieste` și `_doarme`
înlocuite, ca la server (tests/test_server_interventie.py, T24).

Rulare, din rădăcina depozitului:  set PYTHONPATH=src && python -m unittest tests.test_live_twin_stare
"""
import inspect
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path

from romana.bridge import live_twin as L


class CuDosar(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.d, True)
        self.stare = self.d / "sim_state.json"

    def in_dosar(self) -> list:
        return sorted(p.name for p in self.d.iterdir())

    def citeste(self, cale: Path):
        return json.loads(cale.read_text(encoding="utf-8"))


class TestReincercarile(CuDosar):
    """Pe Windows, înlocuirea eșuează cât serverul citește `sim_state.json`: se reîncearcă de un număr mărginit de ori."""

    def inlocuire(self, esecuri: int):
        """Înlocuiește `L._inlocuieste` cu una care eșuează de `esecuri` ori, apoi merge; numără încercările și pauzele."""
        incercari, pauze = [], []

        def inlocuieste(sursa, tinta):
            incercari.append((Path(sursa).name, Path(tinta).name))
            if len(incercari) <= esecuri:
                raise PermissionError(13, "fișierul e citit chiar acum de server")
            os.replace(sursa, tinta)

        self.addCleanup(setattr, L, "_inlocuieste", L._inlocuieste)
        self.addCleanup(setattr, L, "_doarme", L._doarme)
        L._inlocuieste, L._doarme = inlocuieste, pauze.append
        return incercari, pauze

    def test_doua_esecuri_apoi_reuseste(self):
        incercari, pauze = self.inlocuire(2)
        stare = {"timp_sim": 7, "sursa": "profil de referință (camera indisponibilă)", "faze": ["N–S", "E–V"]}
        self.assertIs(L.scrie_stare(self.d, stare), True)
        self.assertEqual(incercari, [("sim_tmp.json", "sim_state.json")] * 3)
        self.assertEqual(pauze, [0.01, 0.01])
        self.assertEqual(self.citeste(self.stare), stare)
        self.assertEqual(self.in_dosar(), ["sim_state.json"])

    def test_caderi_continue_nu_arunca_si_lasa_temporarul(self):
        self.assertIs(L.scrie_stare(self.d, {"timp_sim": 1}), True)                   # starea de dinainte, scrisă fără piedici
        inainte = self.stare.read_bytes()
        incercari, pauze = self.inlocuire(10 ** 6)
        self.assertIs(L.scrie_stare(self.d, {"timp_sim": 2}), False)
        self.assertEqual((len(incercari), pauze), (3, [0.01] * 2))
        self.assertEqual((L.SCRIERE_INCERCARI, L.SCRIERE_PAUZA_S), (3, 0.01))
        # starea de dinainte e întreagă, iar `sim_tmp.json` rămâne, cu starea nouă, pentru secunda următoare
        self.assertEqual(self.stare.read_bytes(), inainte)
        self.assertEqual(self.citeste(self.d / "sim_tmp.json"), {"timp_sim": 2})
        self.assertEqual(self.in_dosar(), ["sim_state.json", "sim_tmp.json"])
        L._inlocuieste = os.replace                                                    # secunda următoare reușește
        self.assertIs(L.scrie_stare(self.d, {"timp_sim": 3}), True)
        self.assertEqual(self.citeste(self.stare), {"timp_sim": 3})
        self.assertEqual(self.in_dosar(), ["sim_state.json"])
        self.assertEqual(len(pauze), 2)                                                # fără pauze când merge din prima

    def test_alte_caderi_nu_arunca(self):
        self.assertIs(L.scrie_stare(self.d / "lipsa", {"timp_sim": 1}), False)        # dosarul lipsește
        self.assertIs(L.scrie_stare(self.d, {"timp_sim": object()}), False)           # ce nu se poate scrie ca JSON
        self.assertEqual(self.in_dosar(), [])

    def test_testele_nu_ating_os_si_time(self):
        self.assertIs(L._inlocuieste, os.replace)
        self.assertIs(L._doarme, time.sleep)
        self.assertIs(L.os.replace, os.replace)

    def test_bucla_scrie_starea_prin_functie(self):
        # bucla adevărată cere SUMO (TestBucla, în tests/test_live_twin_pasi.py); aici, doar că starea trece prin `scrie_stare`
        sursa = inspect.getsource(L.main)
        self.assertEqual(sursa.count("scrie_stare(LIVE, state)"), 1)
        self.assertNotIn("sim_tmp.json", sursa)
        self.assertNotIn(".replace(", sursa)
        self.assertLess(sursa.index("canal.stare("), sursa.index("scrie_stare(LIVE, state)"))


@unittest.skipUnless(sys.platform == "win32", "doar pe Windows un fișier deschis nu se poate înlocui")
class TestFisierTinutDeschis(CuDosar):
    """Cu `os.replace` adevărat, `sim_state.json` ținut deschis de server nu se poate înlocui; după închidere, da."""

    def test_fisier_tinut_deschis_pe_durata_scrierii(self):
        self.assertIs(L.scrie_stare(self.d, {"timp_sim": 1}), True)
        inainte = self.stare.read_bytes()
        t0 = time.perf_counter()
        with open(self.stare, "rb") as tinut:
            self.assertIs(L.scrie_stare(self.d, {"timp_sim": 2}), False)
            self.assertEqual(tinut.read(), inainte)                                    # cine îl ține vede starea veche, întreagă
        self.assertLess(time.perf_counter() - t0, 2.0)                                 # reîncercări mărginite (≈0,02 s de pauze)
        self.assertEqual(self.stare.read_bytes(), inainte)
        self.assertEqual(self.in_dosar(), ["sim_state.json", "sim_tmp.json"])
        self.assertIs(L.scrie_stare(self.d, {"timp_sim": 3}), True)
        self.assertEqual(self.citeste(self.stare), {"timp_sim": 3})
        self.assertEqual(self.in_dosar(), ["sim_state.json"])


if __name__ == "__main__":
    unittest.main()
