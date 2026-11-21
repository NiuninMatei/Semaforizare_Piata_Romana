"""Opțiunea „--doar-candidate” a lui romana.bridge.build_demand: scrie rutele candidate de care are nevoie geamănul (live_twin.py) și
care lipsesc, cu aceleași apeluri, în aceeași ordine, ca geamănul la pornire, fără niciun scenariu. Testele sunt ușoare: generatorii
sunt înlocuiți, dosarul cererii și cel al scenariilor sunt mutate într-un dosar temporar, iar orice subproces oprește testul.

Rulare:  set PYTHONPATH=src && python -m unittest tests.test_build_demand_candidate
"""
import contextlib
import importlib.util
import inspect
import io
import itertools
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import romana.common
from romana.bridge import build_demand as B
from romana.bridge import live_twin as L
from romana.common import load_json
from tests.test_live_twin_pasi import lipseste_pentru_geaman

COMANDA = "python -m romana.bridge.build_demand --cerere demand_v2.json --doar-candidate"
V2 = ["candidate.rou.xml", "candidate_brate.rou.xml", "candidate_bicycle.rou.xml", "candidate_pietoni.rou.xml"]
V1 = ["candidate.rou.xml", "candidate_bicycle.rou.xml", "candidate_pietoni.rou.xml"]
RUTA = '<routes><vehicle id="c0" depart="0"><route edges="x y"/></vehicle></routes>'
PIETON = '<routes><person id="p0" depart="0"><walk edges="a b"/></person></routes>'
GENERATORI = ("write_vtypes", "build_candidates", "build_candidates_brate", "pedestrian_pool")


class _Oprit(Exception):
    """Oprește drumul vechi al lui main după primii pași (aici nu se construiește niciun scenariu)."""


class _DosarTemporar(unittest.TestCase):
    """Dosarul cererii (DEMAND_DIR, cu CANDIDATES și VTYPES, și în live_twin) și dosarul scenariilor, într-un dosar temporar; subprocesele
    și pașii unui scenariu, înlocuiți cu funcții care opresc testul dacă sunt chemate."""

    INTERZISE = ("run", "sumo_tools", "sumo_binary", "write_sumocfg", "reference_profile", "estimate", "load_counts", "save_json",
                 "write_turn_file", "background", "pedestrians", "pedestrians_treceri", "adauga_notificare_osm")

    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.d, True)
        self.dem = self.d / "demand"
        self.dem.mkdir()
        self.scen = self.d / "scenarios"
        self.v2, self.v1 = load_json("demand_v2.json"), load_json("demand.json")
        self.inlocuieste(B, DEMAND_DIR=self.dem, CANDIDATES=self.dem / "candidate.rou.xml", VTYPES=self.dem / "vtypes.add.xml",
                         SCEN_DIR=self.scen)
        self.inlocuieste(L, DEMAND_DIR=self.dem)
        self.interzise = {n: mock.Mock(side_effect=AssertionError(f"{n} nu trebuia chemată")) for n in self.INTERZISE}
        self.inlocuieste(B, **self.interzise)

    def inlocuieste(self, modul, **valori):
        for nume, valoare in valori.items():
            self.assertTrue(hasattr(modul, nume), nume)
            p = mock.patch.object(modul, nume, valoare)
            p.start()
            self.addCleanup(p.stop)

    def pune(self, *nume):
        for n in nume:
            (self.dem / n).write_text(PIETON if "pietoni" in n else RUTA, encoding="utf-8")


class TestListaFisierelor(_DosarTemporar):
    def test_numele_pentru_cele_doua_cereri(self):
        self.assertEqual([p.name for p in B.fisiere_candidate(self.v2)], V2)
        self.assertEqual([p.name for p in B.fisiere_candidate(self.v1)], V1)
        self.assertEqual({p.parent for p in B.fisiere_candidate(self.v2)}, {self.dem})
        self.assertEqual(self.v2["rute_pe_brate"]["fisier"], "candidate_brate.rou.xml")    # cererea de azi a geamănului corectat

    def test_lista_e_chiar_a_generatorilor(self):
        # cu fiecare fișier din listă pus la locul lui, generatorii adevărați nu mai generează nimic (altfel ar chema
        # sumo_tools, sumo_binary ori run, care opresc testul): deci lista numește fișierele pe care le caută ei
        self.pune(*V2)
        B.build_candidates(self.v2, vclass="passenger")
        B.build_candidates(self.v2, vclass="bicycle")
        B.build_candidates_brate(self.v2, self.dem / self.v2["rute_pe_brate"]["fisier"])
        self.assertEqual(B.pedestrian_pool(self.v2), ["a b"])
        for n in self.INTERZISE:
            self.interzise[n].assert_not_called()
        (self.dem / "candidate_pietoni.rou.xml").unlink()
        with self.assertRaises(AssertionError), contextlib.redirect_stdout(io.StringIO()):   # fără el, pedestrian_pool ar genera
            B.pedestrian_pool(self.v2)


class TestDoarCandidate(_DosarTemporar):
    def setUp(self):
        super().setUp()
        self.jurnal = []
        efecte = {"write_vtypes": self.vtypes, "build_candidates": self.candidate, "build_candidates_brate": self.brate,
                  "pedestrian_pool": self.pietoni}
        self.adevarate = {n: getattr(B, n) for n in GENERATORI}
        self.inlocuieste(B, **{n: self.inregistrat(n, self.adevarate[n], efecte[n]) for n in GENERATORI})

    # generatorii înlocuiți: scriu un fișier doar când cel adevărat l-ar scrie (lipsă ori forțat), iar apelul se notează
    # cu argumentele legate de semnătura funcției adevărate (aceleași valori, oricum ar fi date: pe poziție ori pe nume)
    def inregistrat(self, nume, adevarata, efect):
        semnatura = inspect.signature(adevarata)

        def f(*a, **k):
            legate = semnatura.bind(*a, **k)
            legate.apply_defaults()
            argumente = dict(legate.arguments)
            if "cfg" in argumente:
                self.assertIs(argumente.pop("cfg"), self.cfg)
            self.jurnal.append((nume, argumente))
            return efect(**argumente)
        return f

    def vtypes(self):
        B.VTYPES.write_text("<additional/>", encoding="utf-8")

    def candidate(self, force, vclass):
        if force or not B.candidates_file(vclass).exists():
            B.candidates_file(vclass).write_text(RUTA, encoding="utf-8")

    def brate(self, target, force):
        if force or not target.exists():
            target.write_text(RUTA, encoding="utf-8")

    def pietoni(self):
        p = self.dem / "candidate_pietoni.rou.xml"
        if not p.exists():
            p.write_text(PIETON, encoding="utf-8")
        return ["a b"]

    def ruleaza(self, *argumente):
        iesire = io.StringIO()
        with contextlib.redirect_stdout(iesire), contextlib.redirect_stderr(io.StringIO()), \
                mock.patch.object(B, "load_json", side_effect=lambda nume: self.cfg):
            B.main(list(argumente))
        return iesire.getvalue().splitlines()

    def ca_geamanul(self):
        """Ce cheamă geamănul la pornire (live_twin.main): load_route_pool pentru autoturisme și pentru biciclete, apoi pedestrian_pool."""
        L.load_route_pool(self.cfg)
        L.load_route_pool(self.cfg, "bicycle")
        B.pedestrian_pool(self.cfg)

    def stare(self):
        return sorted(p.name for p in self.dem.iterdir())

    def test_ca_geamanul_urmeaza_live_twin(self):
        # ordinea din ca_geamanul e scrisă de mână; dacă live_twin.main și-ar schimba pornirea, acest test cade
        sursa = inspect.getsource(L.main)
        self.assertEqual(sursa.count("load_route_pool("), 2)
        self.assertEqual(sursa.count("pedestrian_pool(cfg)"), 1)
        locuri = [sursa.find(x) for x in ("load_route_pool(cfg)", 'load_route_pool(cfg, "bicycle")', "pedestrian_pool(cfg)")]
        self.assertNotIn(-1, locuri)
        self.assertEqual(locuri, sorted(locuri))

    def test_toate_lipsa_ordinea_geamanului(self):
        self.cfg = self.v2
        linii = self.ruleaza("--cerere", "demand_v2.json", "--doar-candidate")
        brate = self.dem / "candidate_brate.rou.xml"
        self.assertEqual(self.jurnal, [
            ("write_vtypes", {}), ("build_candidates", {"force": False, "vclass": "passenger"}),
            ("build_candidates_brate", {"target": brate, "force": False}),
            ("write_vtypes", {}), ("build_candidates", {"force": False, "vclass": "bicycle"}),
            ("pedestrian_pool", {})])
        self.assertEqual(linii, [f"[candidate] {n}: scris acum" for n in V2] + [
            "[OK] 4 fișiere candidate pentru geamăn (demand_v2.json): 4 scrise acum, 0 existau deja; niciun scenariu scris"])

    def test_aceleasi_apeluri_ca_geamanul_din_orice_stare(self):
        # pentru fiecare cerere și pentru fiecare submulțime de fișiere deja scrise, opțiunea cheamă exact ce ar chema geamănul
        for cfg, nume, cerere in ((self.v2, V2, "demand_v2.json"), (self.v1, V1, "demand.json")):
            self.cfg = cfg
            for k in range(len(nume) + 1):
                for existau in itertools.combinations(nume, k):
                    with self.subTest(cerere=len(nume), existau=existau):
                        shutil.rmtree(self.dem)
                        self.dem.mkdir()
                        self.pune(*existau)
                        self.jurnal.clear()
                        self.ca_geamanul()
                        geaman, dupa_geaman = list(self.jurnal), self.stare()
                        shutil.rmtree(self.dem)
                        self.dem.mkdir()
                        self.pune(*existau)
                        self.jurnal.clear()
                        linii = self.ruleaza("--cerere", cerere, "--doar-candidate")
                        self.assertEqual(self.jurnal, geaman)
                        self.assertEqual(self.stare(), dupa_geaman)
                        self.assertEqual(linii[:-1], [f"[candidate] {n}: {'exista deja' if n in existau else 'scris acum'}"
                                                      for n in nume])

    def test_un_singur_fisier_lipsa(self):
        self.cfg = self.v2
        self.pune("candidate.rou.xml", "candidate_brate.rou.xml", "candidate_pietoni.rou.xml")
        linii = self.ruleaza("--cerere", "demand_v2.json", "--doar-candidate")
        self.assertEqual([n for n, a in self.jurnal], ["build_candidates_brate", "write_vtypes", "build_candidates", "pedestrian_pool"])
        self.assertEqual(self.jurnal[2], ("build_candidates", {"force": False, "vclass": "bicycle"}))
        self.assertIn("[candidate] candidate_bicycle.rou.xml: scris acum", linii)
        self.assertEqual(sum(l.endswith("exista deja") for l in linii), 3)
        self.assertEqual(linii[-1], "[OK] 4 fișiere candidate pentru geamăn (demand_v2.json): 1 scrise acum, 3 existau deja; "
                                    "niciun scenariu scris")

    def test_nu_scrie_niciun_scenariu_si_merge_fara_nume(self):
        self.cfg = self.v2
        self.ruleaza("--cerere", "demand_v2.json", "--doar-candidate", "--profil", "referinta")
        self.assertEqual(self.stare(), sorted([*V2, "vtypes.add.xml"]))          # niciun dosar sumo/demand/<nume>
        self.assertFalse(any(p.is_dir() for p in self.dem.iterdir()))
        self.assertFalse(self.scen.exists())                                      # niciun .sumocfg
        for n in self.INTERZISE:
            self.interzise[n].assert_not_called()

    def test_cu_nume_tot_nu_scrie_scenariul(self):
        self.cfg = self.v2
        self.ruleaza("--cerere", "demand_v2.json", "--nume", "proba", "--doar-candidate")
        self.assertFalse((self.dem / "proba").exists())
        self.assertFalse(self.scen.exists())

    def test_regenerarea_are_intelesul_de_azi(self):
        # ca în drumul vechi: --regenerare-candidate regenerează rutele autoturismelor și pe cele pe brațe, nu și restul
        self.cfg = self.v2
        self.pune(*V2)
        linii = self.ruleaza("--cerere", "demand_v2.json", "--doar-candidate", "--regenerare-candidate")
        self.assertEqual(self.jurnal, [
            ("write_vtypes", {}), ("build_candidates", {"force": True, "vclass": "passenger"}),
            ("build_candidates_brate", {"target": self.dem / "candidate_brate.rou.xml", "force": True}),
            ("pedestrian_pool", {})])
        self.assertEqual(linii[:-1], ["[candidate] candidate.rou.xml: scris acum", "[candidate] candidate_brate.rou.xml: scris acum",
                                      "[candidate] candidate_bicycle.rou.xml: exista deja",
                                      "[candidate] candidate_pietoni.rou.xml: exista deja"])

    def test_fisier_nescris_de_generator_e_eroare(self):
        self.cfg = self.v2
        self.inlocuieste(B, pedestrian_pool=self.inregistrat("pedestrian_pool", self.adevarate["pedestrian_pool"], lambda: []))
        with self.assertRaises(SystemExit) as e:
            self.ruleaza("--cerere", "demand_v2.json", "--doar-candidate")
        self.assertIn("candidate_pietoni.rou.xml", str(e.exception.code))

    def test_fara_optiune_si_fara_nume_iese_cu_codul_2(self):
        self.cfg = self.v2
        for argumente in ([], ["--cerere", "demand_v2.json"], ["--cerere", "demand_v2.json", "--regenerare-candidate"]):
            with self.subTest(argumente=argumente):
                eroare = io.StringIO()
                with self.assertRaises(SystemExit) as e, contextlib.redirect_stderr(eroare):
                    B.main(argumente)
                self.assertEqual(e.exception.code, 2)
                self.assertIn("--nume", eroare.getvalue())
                self.assertEqual(self.jurnal, [])

    def test_drumul_vechi_incepe_la_fel(self):
        # fără opțiune: tipurile de vehicule, rutele autoturismelor, apoi profilul cererii (aici, oprit), ca înainte
        self.cfg = self.v2
        for regenerare in (False, True):
            with self.subTest(regenerare=regenerare):
                self.jurnal.clear()
                with mock.patch.object(B, "reference_profile", side_effect=_Oprit) as profil, self.assertRaises(_Oprit):
                    self.ruleaza("--cerere", "demand_v2.json", "--profil", "referinta", "--nume", "proba",
                                 *(["--regenerare-candidate"] if regenerare else []))
                profil.assert_called_once_with(self.cfg)
                self.assertEqual(self.jurnal, [("write_vtypes", {}), ("build_candidates", {"force": regenerare, "vclass": "passenger"})])

    def test_ajutorul_numeste_optiunea(self):
        iesire = io.StringIO()
        with self.assertRaises(SystemExit) as e, contextlib.redirect_stdout(iesire):
            B.main(["--help"])
        self.assertEqual(e.exception.code, 0)
        text = " ".join(iesire.getvalue().split())
        self.assertIn("--doar-candidate", text)
        self.assertIn("--doar-candidate scrie doar rutele candidate de care are nevoie geamănul", text)    # textul opțiunii
        self.assertIn("fără niciun scenariu; „--nume” nu mai e cerut", text)


class TestLipsestePentruGeaman(_DosarTemporar):
    """lipseste_pentru_geaman întreabă exact de fișierele din fisiere_candidate (SUMO și TraCI, date ca prezente)."""

    def setUp(self):
        super().setUp()
        self.inlocuieste(romana.common, sumo_binary=mock.Mock(return_value="sumo"))
        gaseste = importlib.util.find_spec
        self.inlocuieste(importlib.util, find_spec=lambda nume, *a, **k: object() if nume == "traci" else gaseste(nume, *a, **k))
        self.lista = B.fisiere_candidate(self.v2)

    def test_niciunul_lipsa(self):
        self.pune(*V2)
        self.assertEqual([p.name for p in self.lista], V2)
        self.assertIsNone(lipseste_pentru_geaman())

    def test_fiecare_lipsa_apare_in_mesaj_cu_comanda(self):
        for lipsa in self.lista:
            with self.subTest(lipsa=lipsa.name):
                self.pune(*V2)
                lipsa.unlink()
                mesaj = lipseste_pentru_geaman()
                self.assertIsNotNone(mesaj)
                self.assertIn(f"({lipsa.name})", mesaj)
                self.assertIn(COMANDA, mesaj)
                for alta in V2:
                    if alta != lipsa.name:
                        self.assertNotIn(alta, mesaj)

    def test_lista_vine_din_fisiere_candidate(self):
        # o listă scrisă din nou în test ar trece testele de mai sus dacă ar avea aceleași nume; aici lista se schimbă
        alta = [self.dem / "candidate.rou.xml", self.dem / "ruta_de_proba.rou.xml"]
        self.pune("candidate.rou.xml")
        self.inlocuieste(B, fisiere_candidate=mock.Mock(return_value=alta))
        mesaj = lipseste_pentru_geaman()
        self.assertIn("(ruta_de_proba.rou.xml)", mesaj)
        B.fisiere_candidate.assert_called_once_with(self.v2)

    def test_toate_lipsa(self):
        mesaj = lipseste_pentru_geaman()
        self.assertIn("(" + ", ".join(V2) + ")", mesaj)
        self.assertTrue(mesaj.endswith(COMANDA))


if __name__ == "__main__":
    unittest.main()
