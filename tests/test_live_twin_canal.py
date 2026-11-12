"""Canalul intervențiilor „Ce urmează”, legat în geamăn (live_twin.py): citirea lui `interventie.json` de pe disc și
rândurile buclei. Fără SUMO: bucla adevărată o ține `TestBucla` (tests/test_live_twin_pasi.py), aici se rejoacă rândurile
ei pe controlerul real, cu fișiere adevărate într-un dosar temporar (hamul din tests/test_canal.py).

Numele testelor poartă numerele din specificația feliei (T16–T20).

Rulare, din rădăcina depozitului:  set PYTHONPATH=src && python -m unittest tests.test_live_twin_canal
"""
import inspect
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from romana.bridge import live_twin as L
from romana.control import canal as C
from romana.control import urmeaza as U
from tests.test_canal import CEAS0, NEVALIDE, bucla, campuri, ecou, ecouri, interv, sir, stari_cu, urma_planului
from tests.test_urmeaza import PLAN_OBSERVAT

BUN = {"tip": "amana", "timestamp": 1794480000.1234567}


class _Spion:
    """Fișier deschis care ține minte câți octeți i s-au cerut și câți a dat."""

    def __init__(self, f, citiri: list):
        self.f, self.citiri = f, citiri

    def __enter__(self):
        return self

    def __exit__(self, *_a):
        self.f.close()

    def read(self, n=-1):
        date = self.f.read(n)
        self.citiri.append((n, len(date)))
        return date


class CuDosar(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.d, True)
        self.cale = self.d / "interventie.json"

    def scrie(self, continut) -> None:
        """Octeții dați, întocmai; orice altceva, ca JSON (cum scrie serverul)."""
        if self.cale.is_dir():
            self.cale.rmdir()
        self.cale.write_bytes(continut if isinstance(continut, bytes) else json.dumps(continut).encode("utf-8"))


class TestT16Citirea(CuDosar):
    """T16: `citeste_interventie` pe fișiere adevărate; nu aruncă pentru niciunul."""

    def test_t16_fisiere_care_nu_se_pot_citi(self):
        self.assertIsNone(L.citeste_interventie(self.cale))                        # lipsă
        self.cale.mkdir()
        self.assertIsNone(L.citeste_interventie(self.cale))                        # un dosar cu acest nume
        self.cale.rmdir()
        for octeti in (b"", b'{"tip": "ama', '{"tip": "amână", "timestamp": 5.0}'.encode("cp1250"), b"\xff\xfe\x00", b"nu e json"):
            self.scrie(octeti)
            self.assertIsNone(L.citeste_interventie(self.cale), octeti)
        for cale in (None, 7, self.d / "nu" / "exista" / "interventie.json"):      # nici o cale care nu e cale
            self.assertIsNone(L.citeste_interventie(cale))

    def test_t16_fisiere_bune_in_orice_codificare_unicode(self):
        self.scrie(BUN)
        self.assertEqual(self.cale.read_bytes(), b'{"tip": "amana", "timestamp": 1794480000.1234567}')
        self.assertEqual(L.citeste_interventie(self.cale), BUN)
        self.assertTrue(C.interventie_valida(L.citeste_interventie(self.cale)))
        text = json.dumps(BUN)
        for octeti in (b"\xef\xbb\xbf" + text.encode("utf-8"), text.encode("utf-16"), text.encode("utf-16-le"), text.encode("utf-32")):
            self.scrie(octeti)
            self.assertEqual(L.citeste_interventie(self.cale), BUN, octeti[:8])
        self.scrie(b"[1, 2]")                                                       # orice obiect JSON se întoarce: validitatea o judecă canalul
        self.assertEqual(L.citeste_interventie(self.cale), [1, 2])
        self.assertFalse(C.interventie_valida(L.citeste_interventie(self.cale)))
        self.scrie(b"7")
        self.assertEqual(L.citeste_interventie(self.cale), 7)

    def test_t16_marimea(self):
        text = json.dumps(BUN).encode("utf-8")
        self.assertEqual(C.MARIME_MAX_OCTETI, 1024)
        self.assertIs(L.MARIME_MAX_OCTETI, C.MARIME_MAX_OCTETI)
        self.scrie(text + b" " * (1024 - len(text)))                                # exact 1 024 de octeți: se citește
        self.assertEqual(self.cale.stat().st_size, 1024)
        self.assertEqual(L.citeste_interventie(self.cale), BUN)
        self.scrie(text + b" " * (1025 - len(text)))                                # 1 025: nu
        self.assertIsNone(L.citeste_interventie(self.cale))
        self.scrie(text + b" " * (5 * 1024 * 1024 - len(text)))                     # 5 MB: nu, și fără să fie citit întreg
        citiri = []
        L.open = lambda cale, mod: _Spion(open(cale, mod), citiri)
        self.addCleanup(delattr, L, "open")
        self.assertIsNone(L.citeste_interventie(self.cale))
        self.assertEqual(citiri, [(1025, 1025)])

    def test_t16_fisier_tinut_deschis_de_altcineva(self):
        self.scrie(BUN)
        with open(self.cale, "rb") as altcineva:
            altcineva.read(5)
            self.assertEqual(L.citeste_interventie(self.cale), BUN)
        with open(self.cale, "ab"):                                                 # și deschis pentru scriere (nimic scris încă)
            self.assertEqual(L.citeste_interventie(self.cale), BUN)


class TestT17Legaturile(unittest.TestCase):
    """T17: rândurile buclei sunt cele din specificație. Bucla adevărată cere SUMO; aici se citește textul ei."""

    BLOC = '''
            # intervențiile „Ce urmează”: citite în fiecare secundă, judecate după comandă; în afara „Planului observat” sunt respinse (canal.py)
            amanat_s, devreme = canal.inainte(citeste_interventie(LIVE / "interventie.json"), ctrl, durate_plan, plan_cycle, mode, sub, t, time.time())
            if durate_plan is not None:
                pas_plan(ctrl, durate_plan, plan_cycle, amanat_s, devreme)
                canal.dupa_decizie(ctrl)
            elif t % CADENTA_S == 0:
'''

    def test_t17_randurile_buclei(self):
        self.assertIs(L.Canal, C.Canal)
        self.assertIs(L.pas_plan, U.pas_plan)
        sursa = inspect.getsource(L.main)
        randuri = ('    canal = Canal(time.time())      # intervențiile „Ce urmează” (canal.py): ce era în interventie.json dinaintea pornirii nu se aplică\n',
                   self.BLOC,
                   '                         "urmeaza": canal.stare(stare_urmeaza(ctrl, durate_plan, plan_cycle, *canal.interventii()), ctrl, t, time.time()),'
                   '     # anunțul „Ce urmează”, cu ecoul intervențiilor (canal.py)\n')
        for rand in randuri:
            self.assertEqual(sursa.count(rand), 1, rand)
        for bucata in ("Canal(", "canal.inainte(", "citeste_interventie(", "pas_plan(", "canal.dupa_decizie(", "canal.stare(", "canal.interventii(",
                       'citeste_comanda(LIVE / "command.json", cmd)', "durate_plan = None", "ctrl.tick()"):
            self.assertEqual(sursa.count(bucata), 1, bucata)
        self.assertNotIn("pas_plan(ctrl, durate_plan, plan_cycle)", sursa)          # apelul primei felii, fără intervenții
        # ordinea: canalul se face înaintea buclei; în buclă, comanda (care dă modul) e citită înaintea intervenției,
        # intervenția e judecată înaintea deciziei planului, iar starea se scrie după pas
        ordine = ["canal = Canal(time.time())", "while not args.durata or t < args.durata:", 'citeste_comanda(LIVE / "command.json", cmd)',
                  'mode = cmd.get("mod", "ai")', "durate_plan = None", "canal.inainte(", "pas_plan(", "canal.dupa_decizie(", "ctrl.tick()",
                  "t += 1", "canal.stare("]
        pozitii = [sursa.index(x) for x in ordine]
        self.assertEqual(pozitii, sorted(pozitii))
        self.assertLess(sursa.index("canal = Canal(time.time())"), sursa.index("    try:\n        while"))

    def test_t17_citirea_sta_langa_citirea_comenzii(self):
        modul = inspect.getsource(L)
        self.assertLess(modul.index("def citeste_comanda("), modul.index("def citeste_interventie("))
        self.assertLess(modul.index("def citeste_interventie("), modul.index("def stare_pasi("))
        self.assertIn("from romana.control.canal import MARIME_MAX_OCTETI, Canal\n", modul)
        # drumul comenzii de la M3 nu s-a atins: aceleași moduri și aceeași citire
        self.assertEqual(L.MODURI_COMENZII, ("ai", "fix", "max_pressure", "manual", "program"))
        self.assertEqual(L.citeste_comanda(Path(tempfile.gettempdir()) / "nu_exista_command.json"), {"mod": "program"})


class TestT18BuclaCuFisiere(CuDosar):
    """T18: rândurile buclei, cu fișiere scrise pe disc la secunde date și citite cu `citeste_interventie`."""

    def test_t18_fisiere_scrise_la_secunde_date(self):
        prima, a_doua = interv("amana", 20), {"tip": "schimba", "timestamp": CEAS0 + 99.6}
        de_scris = {20: prima, 100: b'{"tip": "schi', 101: a_doua}

        def citeste(t: int):
            if t in de_scris:
                self.scrie(de_scris[t])
            return L.citeste_interventie(self.cale)

        r = bucla(250, citeste=citeste)
        # prima, ca în T3: primită în stările 21–91, aplicată la 92, cu 15 s mai târziu decât în plan
        self.assertEqual(campuri(ecou(r, 21), "timestamp", "stare", "citit_t", "verde", "promis_t", "plan_t", "mutat_s"),
                         (prima["timestamp"], "primita", 20, 1, 92, 77, 15))
        self.assertEqual(stari_cu(r, "interventie", timestamp=prima["timestamp"], stare="primita"), sir(21, 91))
        self.assertEqual(campuri(ecou(r, 92), "stare", "aplicat_t", "fata_de_plan_s"), ("aplicata", 92, 15))
        # la secunda 100 fișierul e pe jumătate scris: nimic; la 101 e întreg și se citește atunci
        self.assertEqual(stari_cu(r, "interventie", timestamp=prima["timestamp"], stare="aplicata"), sir(92, 101))
        e = ecou(r, 102)
        self.assertEqual(campuri(e, "timestamp", "tip", "stare", "citit_t", "citit_la", "verde", "inlocuieste"),
                         (a_doua["timestamp"], "schimba", "primita", 101, CEAS0 + 101, 0, None))
        self.assertEqual(campuri(e, "promis_t", "plan_t", "mutat_s"), self.A_DOUA)
        # secunda promisă e cea reală: verdele fazei 0 chiar vine atunci
        self.assertIn((e["promis_t"], 0), r.verzi)
        self.assertEqual(stari_cu(r, "interventie", timestamp=a_doua["timestamp"], stare="aplicata"), sir(e["promis_t"], e["promis_t"] + 29))
        self.assertEqual(ecou(r, e["promis_t"])["fata_de_plan_s"], e["mutat_s"])
        self.assertEqual(stari_cu(r, "respinsa"), [])
        self.assertEqual(json.loads(json.dumps(r.stari[250], ensure_ascii=False)), r.stari[250])
        self.assertEqual(r.verzi, self.VERZI)

    A_DOUA = (121, 153, -32)        # găsit pe controlerul real: verdele fazei 0 vine la 121, cu 32 s mai devreme decât în plan (153)
    VERZI = [(92, 1), (121, 0), (198, 1)]


class TestT19FisiereStricate(CuDosar):
    """T19: orice ar fi în fișier în afara unei intervenții, bucla merge ca fără fișier."""

    def test_t19_alt_continut_in_fiecare_secunda(self):
        text = json.dumps(BUN).encode("utf-8")
        continuturi = [b"", b'{"tip": "ama', '{"tip": "amână", "timestamp": 5.0}'.encode("cp1250"), b"nu e json", "dosar", b"[1, 2]",
                       text + b" " * (1025 - len(text)), text + b" " * (5 * 1024 * 1024 - len(text)), "lipsa",
                       *(x for x in NEVALIDE if x is not None),
                       {"tip": "amana", "timestamp": CEAS0 - 6.0},                # bună, dar scrisă înaintea pornirii
                       b'{"tip": "amana", "timestamp": 1e999}', b'{"tip": "amana", "timestamp": NaN}', b"[" * 1024, b"\x00" * 100]
        self.assertGreaterEqual(len(continuturi), 30)

        def citeste(t: int):
            ce = continuturi[t % len(continuturi)]
            if ce in ("dosar", "lipsa"):
                if self.cale.is_dir():
                    self.cale.rmdir()
                self.cale.unlink(missing_ok=True)
                if ce == "dosar":
                    self.cale.mkdir()
            else:
                self.scrie(ce)
            return L.citeste_interventie(self.cale)

        r = bucla(60, citeste=citeste)
        self.assertEqual(ecouri(r), [])
        self.assertEqual(set(r.intoarse), {(0, False)})
        self.assertEqual(r.urme, urma_planului(60, PLAN_OBSERVAT))
        self.assertEqual({st["primeste"] for st in r.stari.values()}, {True})


class TestT20Repornirea(CuDosar):
    """T20: după repornirea geamănului, intervenția rămasă în fișier nu se aplică și nu are ecou."""

    def test_t20_canal_nou_pe_acelasi_fisier(self):
        veche = interv("amana", 20)
        self.scrie(veche)
        prima_rulare = bucla(140, citeste=lambda t: L.citeste_interventie(self.cale) if t >= 20 else None)
        self.assertEqual(ecou(prima_rulare, 92)["stare"], "aplicata")
        # geamănul repornește: semafor nou, canal nou, pornit după ce a fost scris fișierul, care e tot acolo
        r = bucla(60, citeste=lambda t: L.citeste_interventie(self.cale), canal=C.Canal(veche["timestamp"] + 0.1))
        self.assertEqual(L.citeste_interventie(self.cale), veche)
        self.assertEqual(ecouri(r), [])
        self.assertEqual(set(r.intoarse), {(0, False)})
        self.assertEqual({st["anunt"]["amanat_s"] for st in r.stari.values()}, {0})
        self.assertEqual(r.urme, urma_planului(60, PLAN_OBSERVAT))
        # iar una scrisă după repornire se primește
        noua = interv("amana", 30)

        def citeste(t: int):
            if t == 30:
                self.scrie(noua)
            return L.citeste_interventie(self.cale)

        r = bucla(60, citeste=citeste, canal=C.Canal(veche["timestamp"] + 0.1))
        self.assertEqual(stari_cu(r, "interventie", timestamp=noua["timestamp"], stare="primita"), sir(31, 60))
        self.assertEqual(stari_cu(r, "interventie", timestamp=veche["timestamp"]), [])


if __name__ == "__main__":
    unittest.main()
