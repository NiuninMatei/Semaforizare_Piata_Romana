"""`POST /api/interventie` (src/romana/dashboard/server.py): serverul primește intervențiile „Ce urmează”, le validează
strict și le scrie atomic în `interventie.json`, cu un rând în `interventii.jsonl`. Regula semaforului n-o judecă el.

Doar clientul de test al lui Flask, cu `LIVE` într-un dosar temporar: niciun server pornit, niciun port.

Numele testelor poartă numerele din specificația feliei (T21–T27).

Rulare, din rădăcina depozitului:  set PYTHONPATH=src && python -m unittest tests.test_server_interventie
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
from romana.control import canal as C
from romana.dashboard import server as S
from tests.test_urmeaza import PLAN_CYCLE, PLAN_OBSERVAT, semafor_corectat


class CuServer(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.d, True)
        self.addCleanup(setattr, S, "LIVE", S.LIVE)
        S.LIVE = self.d
        self.c = S.app.test_client()
        self.fisier, self.jurnal = self.d / "interventie.json", self.d / "interventii.jsonl"

    def cere(self, tip: str = "amana"):
        return self.c.post("/api/interventie", json={"tip": tip})

    def randuri(self) -> list:
        return [json.loads(x) for x in self.jurnal.read_text(encoding="utf-8").splitlines()] if self.jurnal.exists() else []

    def in_dosar(self) -> list:
        return sorted(p.name for p in self.d.iterdir())


class TestT21CereriBune(CuServer):
    """T21: o cerere bună se scrie în fișier și în jurnal, cu timestamp-ul pus de server."""

    def test_t21_fisierul_jurnalul_si_raspunsul(self):
        inainte = time.time()
        r1 = self.cere("amana")
        self.assertEqual(r1.status_code, 200)
        a = r1.get_json()
        self.assertEqual((set(a), a["ok"], a["tip"], type(a["timestamp"])), ({"ok", "tip", "timestamp"}, True, "amana", float))
        self.assertTrue(inainte <= a["timestamp"] <= time.time() + 1)
        self.assertEqual(self.fisier.read_text(encoding="utf-8"), json.dumps({"tip": "amana", "timestamp": a["timestamp"]}))
        r2 = self.cere("schimba")
        self.assertEqual(r2.status_code, 200)
        b = r2.get_json()
        self.assertEqual(b, {"ok": True, "tip": "schimba", "timestamp": b["timestamp"]})
        # fișierul ține doar ultima intervenție, întocmai cum o citește geamănul; jurnalul le ține pe amândouă, în ordine
        self.assertEqual(self.fisier.read_bytes(), json.dumps({"tip": "schimba", "timestamp": b["timestamp"]}).encode("ascii"))
        self.assertEqual(self.randuri(), [{"tip": "amana", "timestamp": a["timestamp"]}, {"tip": "schimba", "timestamp": b["timestamp"]}])
        self.assertTrue(self.jurnal.read_bytes().endswith(b"}\n"))
        self.assertGreater(b["timestamp"], a["timestamp"])
        self.assertEqual(self.in_dosar(), ["interventie.json", "interventii.jsonl"])       # niciun fișier temporar rămas
        self.assertTrue(C.interventie_valida(json.loads(self.fisier.read_bytes())))

    def test_t21_o_suta_de_cereri_la_rand(self):
        raspunsuri = [self.cere(("amana", "schimba")[i % 2]).get_json() for i in range(100)]
        marci = [x["timestamp"] for x in raspunsuri]
        self.assertTrue(all(b > a for a, b in zip(marci, marci[1:])))                     # strict crescătoare: identități diferite
        self.assertEqual([x["timestamp"] for x in self.randuri()], marci)
        self.assertEqual(len(self.randuri()), 100)
        self.assertEqual(json.loads(self.fisier.read_bytes())["timestamp"], marci[-1])
        self.assertEqual(self.in_dosar(), ["interventie.json", "interventii.jsonl"])

    def test_t21_ceasul_dat_inapoi_nu_repeta_o_identitate(self):
        a = self.cere().get_json()["timestamp"]
        self.addCleanup(setattr, S, "_interventie_ultim_ts", S._interventie_ultim_ts)
        S._interventie_ultim_ts = a + 3600.0                                              # ca și cum ceasul ar fi fost dat înapoi cu o oră
        b = self.cere().get_json()["timestamp"]
        self.assertAlmostEqual(b, a + 3600.001, places=6)

    def test_t21_tipul_continutului_nu_conteaza(self):
        r = self.c.post("/api/interventie", data='{"tip": "amana"}', content_type="text/plain")
        self.assertEqual(r.status_code, 200)
        corp = b'{"tip": "schimba"}'
        r = self.c.post("/api/interventie", data=corp + b" " * (S.CERERE_INTERVENTIE_OCTETI_MAX - len(corp)))       # exact 1 024 de octeți
        self.assertEqual((r.status_code, r.get_json()["tip"]), (200, "schimba"))


class TestT22CereriGresite(CuServer):
    """T22: orice altceva decât un obiect cu exact cheia `tip`, cu o valoare din listă, e respins și nu scrie nimic."""

    GRESITE = [b"", b"nu e json", b"[]", b'"amana"', b"7", b"null", b"{}", b'{"tip": "altceva"}', b'{"tip": "Amana"}',
               b'{"tip": ["amana"]}', b'{"tip": 1}', b'{"tip": null}', b'{"fel": "amana"}',
               b'{"tip": "amana", "timestamp": 5.0}', b'{"tip": "amana", "mod": "manual"}']

    def test_t22_cereri_gresite(self):
        self.assertEqual(len(self.GRESITE), 15)
        for corp in self.GRESITE:
            for tip_continut in ("application/json", "text/plain"):
                r = self.c.post("/api/interventie", data=corp, content_type=tip_continut)
                self.assertEqual((r.status_code, r.get_json()), (400, {"eroare": "intervenție necunoscută"}), corp)
        self.assertEqual(self.in_dosar(), [])

    def test_t22_cerere_prea_mare_si_alte_metode(self):
        corp = b'{"tip": "amana"}'
        for mare in (corp + b" " * (1025 - len(corp)), json.dumps({"tip": "amana", "umplutura": "a" * 5000}).encode()):
            r = self.c.post("/api/interventie", data=mare, content_type="application/json")
            self.assertEqual((r.status_code, r.get_json()), (413, {"eroare": "cerere prea mare"}), len(mare))
        for metoda in (self.c.get, self.c.put, self.c.delete):
            self.assertEqual(metoda("/api/interventie").status_code, 405)
        self.assertEqual(self.in_dosar(), [])
        self.assertEqual(S.CERERE_INTERVENTIE_OCTETI_MAX, 1024)


class TestT23DrumulComenzii(CuServer):
    """T23: drumul comenzii de la M3 rămâne neatins, iar cele două drumuri nu-și ating fișierele."""

    def test_t23_interventia_nu_atinge_comanda(self):
        self.cere("amana")
        self.cere("schimba")
        self.assertEqual(self.in_dosar(), ["interventie.json", "interventii.jsonl"])       # nici command.json, nici comenzi.jsonl
        st = self.c.get("/api/state").get_json()
        self.assertEqual(set(st), {"camera", "simulare", "comanda", "comenzi", "ora_server"})
        self.assertEqual((st["comanda"], st["comenzi"]), (None, []))

    def test_t23_comanda_nu_atinge_interventia(self):
        self.cere("amana")
        fisier, jurnal, schimbat = self.fisier.read_bytes(), self.jurnal.read_bytes(), self.fisier.stat().st_mtime_ns
        r = self.c.post("/api/command", json={"mod": "manual", "faza": 1})
        self.assertEqual((r.status_code, r.get_json()["mod"], r.get_json()["faza"]), (200, "manual", 1))
        self.assertEqual(self.c.post("/api/command", json={"mod": "altceva"}).status_code, 400)
        self.assertEqual((self.fisier.read_bytes(), self.jurnal.read_bytes(), self.fisier.stat().st_mtime_ns), (fisier, jurnal, schimbat))
        self.assertEqual(json.loads((self.d / "command.json").read_text(encoding="utf-8"))["mod"], "manual")
        self.assertEqual(len((self.d / "comenzi.jsonl").read_text(encoding="utf-8").splitlines()), 1)
        self.assertEqual(self.in_dosar(), ["comenzi.jsonl", "command.json", "interventie.json", "interventii.jsonl"])
        st = self.c.get("/api/state").get_json()
        self.assertEqual(set(st), {"camera", "simulare", "comanda", "comenzi", "ora_server"})
        self.assertEqual(st["comanda"]["mod"], "manual")
        self.assertEqual((S.MODES, S.FAZE_MANUALE), ({"ai", "fix", "max_pressure", "manual", "program"}, 5))

    def test_t23_ecoul_ajunge_la_pagina_prin_starea_simularii(self):
        # /api/state trimite sim_state.json întreg: cheia `urmeaza`, cu ecoul, ajunge la pagină neschimbată
        urmeaza = C.Canal(0.0).stare(None, None, 1, 5.0)
        self.assertEqual(tuple(urmeaza), C.CHEI_STARE)
        (self.d / "sim_state.json").write_text(json.dumps({"timp_sim": 1, "urmeaza": urmeaza}), encoding="utf-8")
        self.assertEqual(self.c.get("/api/state").get_json()["simulare"]["urmeaza"], urmeaza)

    def test_t23_serverul_nu_incarca_modulul_canalului(self):
        sursa = inspect.getsource(S)
        importuri = [rand for rand in sursa.splitlines() if rand.lstrip().startswith(("import ", "from "))]
        self.assertFalse([rand for rand in importuri if "romana.control" in rand or "romana.bridge" in rand])     # ar trage după ele faze.py și signals.py
        self.assertEqual([rand for rand in importuri if "romana" in rand], ["from romana.common import OUTPUT_DIR", "from romana.dashboard import senzor"])
        self.assertEqual(sursa.count('@app.post("/api/command")'), 1)
        self.assertEqual(sursa.count('@app.post("/api/interventie")'), 1)


class TestT24Reincercarile(CuServer):
    """T24: pe Windows, înlocuirea fișierului poate eșua cât îl ține geamănul deschis: se reîncearcă de un număr mărginit de ori."""

    def inlocuire(self, esecuri: int):
        """Înlocuiește `S._inlocuieste` cu una care eșuează de `esecuri` ori, apoi merge; numără încercările și pauzele."""
        incercari, pauze = [], []

        def inlocuieste(sursa, tinta):
            incercari.append((Path(sursa).name, Path(tinta).name))
            if len(incercari) <= esecuri:
                raise PermissionError(13, "fișierul e ținut deschis")
            os.replace(sursa, tinta)

        self.addCleanup(setattr, S, "_inlocuieste", S._inlocuieste)
        self.addCleanup(setattr, S, "_doarme", S._doarme)
        S._inlocuieste, S._doarme = inlocuieste, pauze.append
        return incercari, pauze

    def test_t24_doua_esecuri_apoi_reuseste(self):
        incercari, pauze = self.inlocuire(2)
        r = self.cere("amana")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(incercari, [("interventie.json.tmp", "interventie.json")] * 3)
        self.assertEqual(pauze, [0.02, 0.02])
        self.assertEqual(json.loads(self.fisier.read_bytes()), {"tip": "amana", "timestamp": r.get_json()["timestamp"]})
        self.assertEqual(self.in_dosar(), ["interventie.json", "interventii.jsonl"])

    def test_t24_nu_reuseste_deloc(self):
        prima = self.cere("amana").get_json()
        fisier, jurnal = self.fisier.read_bytes(), self.jurnal.read_bytes()
        incercari, pauze = self.inlocuire(10 ** 6)
        r = self.cere("schimba")
        self.assertEqual((r.status_code, r.get_json()), (503, {"eroare": "intervenția nu s-a putut scrie"}))
        self.assertEqual((len(incercari), pauze), (5, [0.02] * 4))
        self.assertEqual((S.SCRIERE_INCERCARI, S.SCRIERE_PAUZA_S), (5, 0.02))
        # fișierul de dinainte e întreg, jurnalul n-are rând nou, iar temporarul nu a rămas
        self.assertEqual((self.fisier.read_bytes(), self.jurnal.read_bytes()), (fisier, jurnal))
        self.assertEqual(self.in_dosar(), ["interventie.json", "interventii.jsonl"])
        S._inlocuieste, S._doarme = os.replace, time.sleep                                 # cererea următoare merge
        r = self.cere("schimba")
        self.assertEqual(r.status_code, 200)
        self.assertGreater(r.get_json()["timestamp"], prima["timestamp"])
        self.assertEqual([x["tip"] for x in self.randuri()], ["amana", "schimba"])

    def test_t24_testele_nu_ating_os_si_time(self):
        self.assertIs(S._inlocuieste, os.replace)
        self.assertIs(S._doarme, time.sleep)
        self.assertIs(S.os.replace, os.replace)


@unittest.skipUnless(sys.platform == "win32", "doar pe Windows un fișier deschis nu se poate înlocui")
class TestT25FisierTinutDeschis(CuServer):
    """T25: cu `os.replace` adevărat, un fișier ținut deschis de altcineva nu se poate înlocui; după închidere, da."""

    def test_t25_fisier_tinut_deschis_pe_durata_cererii(self):
        prima = self.cere("amana").get_json()
        fisier, jurnal = self.fisier.read_bytes(), self.jurnal.read_bytes()
        t0 = time.perf_counter()
        with open(self.fisier, "rb") as tinut:
            r = self.cere("schimba")
            self.assertEqual(tinut.read(), fisier)                                         # cine îl ține vede fișierul vechi, întreg
        self.assertEqual((r.status_code, r.get_json()), (503, {"eroare": "intervenția nu s-a putut scrie"}))
        self.assertLess(time.perf_counter() - t0, 2.0)                                     # reîncercările sunt mărginite (≈0,08 s de pauze)
        self.assertEqual((self.fisier.read_bytes(), self.jurnal.read_bytes()), (fisier, jurnal))
        self.assertEqual(self.in_dosar(), ["interventie.json", "interventii.jsonl"])
        r = self.cere("schimba")
        self.assertEqual(r.status_code, 200)
        self.assertGreater(r.get_json()["timestamp"], prima["timestamp"])
        self.assertEqual(json.loads(self.fisier.read_bytes())["tip"], "schimba")


class TestT26JurnalulCazut(CuServer):
    """T26: jurnalul care nu se poate scrie nu strică răspunsul; dosarul care nu se poate face dă 503 (obiecția S5)."""

    def test_t26_jurnalul_e_un_dosar(self):
        self.jurnal.mkdir()
        r = self.cere("amana")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(json.loads(self.fisier.read_bytes()), {"tip": "amana", "timestamp": r.get_json()["timestamp"]})
        self.assertTrue(self.jurnal.is_dir())
        self.assertEqual(list(self.jurnal.iterdir()), [])

    def test_t26_dosarul_nu_se_poate_face(self):
        in_loc = self.d / "live_care_e_fisier"
        in_loc.write_bytes(b"nu sunt un dosar")
        S.LIVE = in_loc
        r = self.cere("amana")
        self.assertEqual((r.status_code, r.get_json()), (503, {"eroare": "intervenția nu s-a putut scrie"}))
        self.assertEqual(in_loc.read_bytes(), b"nu sunt un dosar")
        self.assertEqual(self.in_dosar(), ["live_care_e_fisier"])
        S.LIVE = self.d / "inca" / "nu" / "exista"                                          # iar un dosar care lipsește se face
        self.assertEqual(self.cere("amana").status_code, 200)
        self.assertTrue((S.LIVE / "interventie.json").is_file())


class TestT27DeLaServerLaGeaman(CuServer):
    """T27: ce scrie serverul e ce citește și primește geamănul."""

    def test_t27_constantele_celor_doua_capete(self):
        self.assertEqual(S.TIPURI_INTERVENTIE, C.TIPURI)
        self.assertEqual(S.CERERE_INTERVENTIE_OCTETI_MAX, C.MARIME_MAX_OCTETI)

    def test_t27_fisierul_serverului_e_primit_de_canal(self):
        for tip, asteptat in (("amana", (15, False)), ("schimba", (0, True))):
            canal = C.Canal(time.time() - 5)
            raspuns = self.cere(tip).get_json()
            citita = L.citeste_interventie(S.LIVE / "interventie.json")
            self.assertEqual(citita, {"tip": tip, "timestamp": raspuns["timestamp"]})
            self.assertTrue(C.interventie_valida(citita))
            c = semafor_corectat()
            self.assertEqual(canal.inainte(citita, c, PLAN_OBSERVAT, PLAN_CYCLE, *C.PRIMESTE, 0, time.time()), asteptat)
            st = canal.stare(L.stare_urmeaza(c, PLAN_OBSERVAT, PLAN_CYCLE, *canal.interventii()), c, 1, time.time())
            e = st["interventie"]
            self.assertEqual((e["timestamp"], e["tip"], e["stare"], e["cod"]), (raspuns["timestamp"], tip, "primita", "ok"))
            self.assertIsNone(st["respinsa"])
            # pagina își caută ecoul după timestamp-ul din răspunsul 200, trecut prin JSON
            self.assertEqual(json.loads(json.dumps(st))["interventie"]["timestamp"], raspuns["timestamp"])


if __name__ == "__main__":
    unittest.main()
