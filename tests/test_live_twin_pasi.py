"""Starea geamănului pentru dispecerat (live_twin.py): pașii schimbării de fază și ecoul comenzii citite, fără SUMO; apoi bucla
adevărată, cu SUMO, într-un dosar temporar (sare peste, dacă SUMO sau rutele candidate lipsesc). Ziua redată (`--trafic zi`):
cererea fiecărei secunde (`cererea_secundei`) și opțiunile, fără SUMO, apoi bucla adevărată pe tabelul zilei, cu reluarea la
capătul ferestrei (`TestBuclaRedare`).

Rulare:  set PYTHONPATH=src && python -m unittest tests.test_live_twin_pasi
"""
import contextlib
import importlib.util
import inspect
import io
import json
import random
import shutil
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from romana.bridge import cerere_zi as Z
from romana.bridge import live_twin as L
from romana.common import load_json
from romana.control import pasi
from romana.control.faze import SemaforCuPietoni, info_v2


class _Semafor:
    def setRedYellowGreenState(self, _id, s):
        self.stare = s

    def getControlledLanes(self, _id):
        return []

    def getControlledLinks(self, _id):
        return []


class _Traci:
    def __init__(self):
        self.trafficlight = _Semafor()


def semafor() -> SemaforCuPietoni:
    info = info_v2()
    return SemaforCuPietoni(_Traci(), "romana", info["green_states"], info["phase_names"], info["pietoni"])


class TestComanda(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.f = self.d / "command.json"
        self.addCleanup(shutil.rmtree, self.d, True)

    def test_fara_fisier_ruleaza_programul(self):
        self.assertEqual(L.citeste_comanda(self.f), {"mod": "program"})
        self.assertEqual(L.citeste_comanda(self.f, {"mod": "manual", "faza": 1}), {"mod": "program"})

    def test_comanda_scrisa_de_server(self):
        cmd = {"mod": "manual", "faza": 1, "timestamp": 1762612345.125}
        self.f.write_text(json.dumps(cmd), encoding="utf-8")
        self.assertEqual(L.citeste_comanda(self.f, {"mod": "fix"}), cmd)

    def test_fisierul_rescris_chiar_acum_lasa_comanda_de_dinainte(self):
        # serverul scrie fișierul fără înlocuire atomică: o citire în acel moment vede un text tăiat
        self.f.write_text('{"mod": "man', encoding="utf-8")
        inainte = {"mod": "manual", "faza": 1, "timestamp": 10.0}
        self.assertIs(L.citeste_comanda(self.f, inainte), inainte)
        self.assertEqual(L.citeste_comanda(self.f), {"mod": "program"})      # la prima citire nu e nicio comandă de păstrat
        self.f.write_text("[1, 2]", encoding="utf-8")                          # niciun JSON care nu e un obiect (aici, o listă) nu schimbă comanda
        self.assertIs(L.citeste_comanda(self.f, inainte), inainte)

    def test_o_comanda_pe_care_geamanul_n_o_poate_aplica_lasa_comanda_de_dinainte(self):
        # în ziua prezentării, fișierul se poate scrie și de mână: o greșeală nu schimbă modul și nu oprește geamănul
        inainte = {"mod": "manual", "faza": 1, "timestamp": 10.0}
        for gresita in ({}, {"faza": 1}, {"mod": "Manual"}, {"mod": "altceva"}, {"mod": ["manual"]}, {"mod": "manual", "faza": 5},
                        {"mod": "manual", "faza": -1}, {"mod": "manual", "faza": "1"}, {"mod": "manual", "faza": 1.0},
                        {"mod": "manual", "faza": True}, {"mod": "manual", "faza": None}):
            with self.subTest(gresita=gresita):
                self.f.write_text(json.dumps(gresita), encoding="utf-8")
                self.assertIs(L.citeste_comanda(self.f, inainte), inainte)
                self.assertEqual(L.citeste_comanda(self.f), {"mod": "program"})      # la prima citire, programul

    def test_comenzile_pe_care_geamanul_le_aplica(self):
        bune = [{"mod": m, "timestamp": 1.0} for m in L.MODURI_COMENZII]
        bune += [{"mod": "manual"}, {"mod": "manual", "faza": 0}, {"mod": "manual", "faza": 4}, {"mod": "fix", "faza": 9}]   # fără fază, faza de acum; faza contează doar la manual
        for buna in bune:
            with self.subTest(buna=buna):
                self.f.write_text(json.dumps(buna), encoding="utf-8")
                self.assertEqual(L.citeste_comanda(self.f, {"mod": "ai"}), buna)

    def test_fisierul_salvat_de_mana_in_alta_codificare(self):
        cmd = {"mod": "manual", "faza": 2, "timestamp": 5.0}
        for cod in ("utf-8-sig", "utf-16", "utf-16-le", "utf-32"):            # Notepad: UTF-8 cu BOM sau „Unicode”, adică UTF-16
            with self.subTest(cod=cod):
                self.f.write_bytes(json.dumps(cmd).encode(cod))
                self.assertEqual(L.citeste_comanda(self.f, {"mod": "ai"}), cmd)
        inainte = {"mod": "fix"}
        self.f.write_bytes('{"mod": "manual", "nota": "ă"}'.encode("cp1250"))   # nici UTF-8, nici altă codificare Unicode: ca un fișier tăiat
        self.assertIs(L.citeste_comanda(self.f, inainte), inainte)


class TestStarea(unittest.TestCase):
    def test_in_degajare_tinta_e_faza_urmatoare_si_comanda_are_ecou(self):
        c = semafor()
        for t in range(400):                       # E–V, până se poate schimba
            if t % pasi.CADENTA_S == 0:
                c.request(1)
            c.tick()
            if c.stage == "green" and c.current == 1 and c.can_switch():
                break
        c.request(0)                               # spre N–S: trecerile de pe Dacia se închid, deci întâi degajarea pietonilor
        self.assertTrue(pasi.in_degajare(c))
        st = L.stare_pasi(c, t + 1, {"mod": "manual", "faza": 0, "timestamp": 42.5})
        self.assertEqual(c.current, 1)
        self.assertEqual(st["pas"], "degajare")
        self.assertEqual(st["faza_tinta"], 0)       # formula veche din live_twin dădea aici 1, faza care se încheie
        self.assertEqual(st["pana_la_tinta_s"], 6 + 3 + 2)
        self.assertEqual(st["comanda_citita_ts"], 42.5)
        self.assertEqual(st["cadenta_s"], L.CADENTA_S)
        self.assertEqual(len(st["pana_la_faza_s"]), 5)
        json.dumps(st)                              # starea se scrie în sim_state.json

    def test_fara_timestamp_ecoul_e_gol(self):
        st = L.stare_pasi(semafor(), 0, {"mod": "program"})
        self.assertIsNone(st["comanda_citita_ts"])
        self.assertEqual((st["pas"], st["faza_tinta"]), ("verde", 0))


def istoricul_dupa(secunde: int) -> tuple[list, list]:
    """Istoricul păstrat și cel trimis după primele `secunde` secunde de mers, ca în bucla geamănului (t de la 1,
    coada = 2t)."""
    hist, trimis = [], []
    for t in range(1, secunde + 1):
        hist, trimis = L.istoric_coada(hist, t, 2 * t)
    return hist, trimis


class TestIstoricul(unittest.TestCase):
    """Istoricul cozii totale trimis dispeceratului (`istoric_coada`): pagina ia „acum” de la ultimul punct și scrie
    „în ultimele …” de la primul până la el (index.html, `grafic`), deci ultimul punct trebuie să fie cel de acum, iar
    cu istoricul plin punctele acoperă zece minute întregi."""

    def test_plin_are_zece_minute_intregi(self):
        for secunde in (601, 602, 1800, 1803):
            _, trimis = istoricul_dupa(secunde)
            self.assertEqual(len(trimis), 121, secunde)
            self.assertEqual(trimis[-1], [secunde, 2 * secunde])     # „Acum: …” = coada_total a aceleiași stări
            self.assertEqual(trimis[0][0], secunde - 600)            # „în ultimele 10 min”, nu „9 min 55 s”
            self.assertEqual({b[0] - a[0] for a, b in zip(trimis, trimis[1:])}, {5})

    def test_neincheiat_se_incheie_tot_la_acum(self):
        hist = []
        for t in range(1, 601):
            hist, trimis = L.istoric_coada(hist, t, 2 * t)
            self.assertEqual(trimis[-1], [t, 2 * t], t)
            primul = (t - 1) % 5 + 1                                  # cel mai vechi punct care cade pe pasul de 5 s
            self.assertEqual([p[0] for p in trimis], list(range(primul, t + 1, 5)), t)

    def test_memoria_are_cel_mult_601_puncte(self):
        for secunde in (1, 300, 600, 601, 602, 2000):
            hist, _ = istoricul_dupa(secunde)
            self.assertEqual(len(hist), min(secunde, 601), secunde)
            self.assertEqual((hist[0][0], hist[-1][0]), (max(1, secunde - 600), secunde), secunde)
        hist, _ = L.istoric_coada([[k, 0] for k in range(700)], 700, 3)    # unul nou intră, cei mai vechi ies
        self.assertEqual((len(hist), hist[0], hist[-1]), (601, [100, 0], [700, 3]))

    def test_bucla_trimite_istoricul_functiei(self):
        sursa = inspect.getsource(L.main)
        self.assertEqual(sursa.count("hist, ist_trimis = istoric_coada(hist, t, q_tot)"), 1)
        self.assertEqual(sursa.count('"istoric_coada": ist_trimis}'), 1)
        self.assertNotIn("hist[::5]", sursa)


def lipseste_pentru_geaman() -> str | None:
    """Ce lipsește ca geamănul să pornească fără să genereze nimic în depozit: SUMO, TraCI sau rutele candidate (nu sunt în Git;
    lista lor vine din build_demand.fisiere_candidate)."""
    from romana.bridge.build_demand import fisiere_candidate
    from romana.common import load_json, sumo_binary

    try:
        sumo_binary("sumo")
    except SystemExit:
        return "SUMO nu e instalat aici"
    if importlib.util.find_spec("traci") is None:
        return "lipsește pachetul traci"
    lipsa = [p.name for p in fisiere_candidate(load_json("demand_v2.json")) if not p.exists()]
    return (f"lipsesc rutele candidate ({', '.join(lipsa)}); se generează cu "
            "python -m romana.bridge.build_demand --cerere demand_v2.json --doar-candidate") if lipsa else None


class TestBucla(unittest.TestCase):
    """Bucla adevărată a geamănului, cu SUMO, 250 s simulate cât de repede se poate, într-un dosar temporar (nu în outputs/live, unde
    poate rula geamănul dispeceratului): comenzile trec prin command.json și prin citeste_comanda, o dată cu fișierul tăiat la mijloc,
    iar secunda prezisă a verdelui cerut (pana_la_faza_s) se compară cu secunda reală."""

    # ce se scrie în command.json după starea cu acest timp_sim (bucla îl citește la pasul următor); la 40, un text tăiat la mijloc
    PLAN = {2: {"mod": "manual", "faza": 1, "timestamp": 1.0}, 40: '{"mod": "man', 41: {"mod": "manual", "faza": 1, "timestamp": 1.0},
            100: {"mod": "manual", "faza": 0, "timestamp": 2.0}, 170: {"mod": "manual", "faza": 2, "timestamp": 3.0}}
    FAZA = {1.0: 1, 2.0: 0, 3.0: 2}            # faza cerută de fiecare comandă, după timestamp

    @classmethod
    def setUpClass(cls):
        motiv = lipseste_pentru_geaman()
        if motiv:
            raise unittest.SkipTest(motiv)
        cls.d = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.d, True)
        try:                                   # calcul greu: la prioritate scăzută, ca să nu încurce colectarea camerei (SUMO o moștenește)
            import psutil

            proces = psutil.Process()
            cls.addClassCleanup(proces.nice, proces.nice())
            proces.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
        except (ImportError, AttributeError):
            pass
        lacat = open(cls.d / "geaman.lock", "a+b")       # lacătul adevărat e în outputs/live; aici, unul în dosarul temporar
        cls.addClassCleanup(lacat.close)
        originala, cls.stari = L.stare_pasi, []

        def inregistreaza(ctrl, t, cmd):
            st = originala(ctrl, t, cmd)
            faza = ctrl.faza_afisata() if hasattr(ctrl, "faza_afisata") else ctrl.current
            cls.stari.append({"t": t, "faza": faza, "mod": cmd.get("mod"), **{k: st[k] for k in ("pas", "pana_la_faza_s", "comanda_citita_ts")}})
            if t in cls.PLAN:
                c = cls.PLAN[t]
                (cls.d / "command.json").write_text(c if isinstance(c, str) else json.dumps(c), encoding="utf-8")
            return st

        for nume, valoare in (("LIVE", cls.d), ("ia_lacatul", lambda dosar=None: lacat), ("stare_pasi", inregistreaza)):
            cls.addClassCleanup(setattr, L, nume, getattr(L, nume))
            setattr(L, nume, valoare)
        with contextlib.redirect_stdout(io.StringIO()):
            L.main(["--durata", "250", "--viteza", "0", "--trafic", "profil"])     # comenzile nu depind de cerere: profilul, fix
        cls.final = json.loads((cls.d / "sim_state.json").read_text(encoding="utf-8"))

    def test_fisierul_taiat_lasa_comanda_de_dinainte(self):
        self.assertEqual([s["t"] for s in self.stari], list(range(1, 251)))
        rupt = next(s for s in self.stari if s["t"] == 41)       # starea pasului care a citit textul tăiat
        self.assertEqual((rupt["mod"], rupt["comanda_citita_ts"]), ("manual", 1.0))

    def test_secunda_prezisa_a_verdelui_cerut_e_cea_reala(self):
        verificate, gresite = 0, []
        for k, s in enumerate(self.stari):
            f = self.FAZA.get(s["comanda_citita_ts"])
            if f is None:
                continue
            j = next((m for m in range(k, len(self.stari)) if self.stari[m]["faza"] == f and self.stari[m]["pas"] == "verde"), None)
            if j is None or any(self.stari[m]["comanda_citita_ts"] != s["comanda_citita_ts"] for m in range(k, j + 1)):
                continue                                          # comanda s-a schimbat înainte de verdele cerut
            verificate += 1
            if self.stari[j]["t"] - s["t"] != s["pana_la_faza_s"][f]:
                gresite.append((s["t"], f, s["pana_la_faza_s"][f], self.stari[j]["t"] - s["t"]))
        self.assertEqual(gresite, [])
        self.assertGreater(verificate, 200)                       # toate cele trei comenzi, pe aproape toată durata

    def test_starea_scrisa_are_pasii_si_ecoul(self):
        st = self.final
        self.assertEqual((st["timp_sim"], st["mod"]), (250, "manual"))
        self.assertIn(st["pas"], ("verde", "degajare", "galben", "rosu"))
        self.assertEqual(len(st["pana_la_faza_s"]), 5)
        self.assertEqual(st["comanda_citita_ts"], 3.0)

    def test_istoricul_scris_se_incheie_la_acum(self):
        ist = self.final["istoric_coada"]
        self.assertEqual(ist[-1], [250, self.final["coada_total"]])          # ultimul punct e starea de acum
        self.assertEqual([p[0] for p in ist], list(range(5, 251, 5)))       # 250 s de mers: de la 5 la 250, la 5 s

    def test_cu_trafic_profil_cererea_e_profilul(self):
        c, ref = self.final["cerere"], load_json("demand_v2.json")["profil_referinta"]
        self.assertEqual((c["sursa"], c["motiv"], c["zi"], c["inceput"], c["sfarsit"], c["ora"], c["fereastra"]),
                         ("profil", "--trafic profil", None, None, None, None, None))
        self.assertEqual(c["intrari"], ref["intrari_veh_h"])
        self.assertEqual(c["pietoni_h"], ref["pietoni_h"])
        self.assertEqual(self.final["sursa"], "profil de referință (camera indisponibilă)")
        self.assertEqual(self.final["debite_folosite"], {o: float(v) for o, v in ref["intrari_veh_h"].items()})
        self.assertIsInstance(self.final["vehicule_fara_ruta"], int)


# ---------------------------------------------------------------- ziua redată (--trafic zi): cererea secundei, opțiunile, bucla

ZI = "2026-11-08"
FEREASTRA = (7 * 3600, 9 * 3600 + 30 * 60)       # 07:00–09:30, ca în config/redare_zi.json până la poartă


def tabel_mic() -> dict:
    """Un tabel al zilei în memorie, cu forma celui publicat: 96 de sferturi, doar 08:00 și 08:15 cu cifre (08:00 are și o
    clasă cu pondere 0, Dacia vest fără nicio destinație), celelalte lipsă."""
    sferturi = [{"inceput": f"{k // 4:02d}:{k % 4 * 15:02d}", "sfarsit": f"{(k + 1) // 4:02d}:{(k + 1) % 4 * 15:02d}",
                 "lipsa": "fără numărători"} for k in range(96)]
    sferturi[32] = {"inceput": "08:00", "sfarsit": "08:15", "durata_s": 900,
                    "intrari_veh_h": {"magheru": 600.0, "catargiu": 300.0, "dacia_est": 120.0, "dacia_vest": 0.0},
                    "od_veh_h": [[0.0, 450.0, 150.0, 0.0, 0.0, 0.0], [240.0, 0.0, 0.0, 60.0, 0.0, 0.0],
                                 [30.0, 30.0, 0.0, 60.0, 0.0, 0.0], [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]],
                    "pondere_clase": {"passenger": 0.9, "bus": 0.1, "motorcycle": 0.0}, "pietoni_h": 117.7, "lipsa": None}
    sferturi[33] = {"inceput": "08:15", "sfarsit": "08:30", "durata_s": 900,
                    "intrari_veh_h": {"magheru": 360.0, "catargiu": 360.0, "dacia_est": 36.0, "dacia_vest": 36.0},
                    "od_veh_h": [[0.0, 360.0, 0.0, 0.0, 0.0, 0.0], [360.0, 0.0, 0.0, 0.0, 0.0, 0.0],
                                 [0.0, 0.0, 0.0, 36.0, 0.0, 0.0], [0.0, 0.0, 36.0, 0.0, 0.0, 0.0]],
                    "pondere_clase": {"passenger": 1.0}, "pietoni_h": 50.0, "lipsa": None}
    return {"zi": ZI, "origini": ["magheru", "catargiu", "dacia_est", "dacia_vest"],
            "destinatii": ["magheru", "catargiu", "dacia_est", "dacia_vest", "mendeleev", "caderea_bastiliei"], "sferturi": sferturi}


class TestCerereaSecundei(unittest.TestCase):
    """`cererea_secundei`: ce primește bucla în fiecare secundă a redării, fără SUMO, pe un tabel mic din memorie."""

    @classmethod
    def setUpClass(cls):
        cls.cfg = load_json("demand_v2.json")
        cls.ref = cls.cfg["profil_referinta"]

    def setUp(self):
        self.redare = Z.Redare(ZI, FEREASTRA, tabel_mic())
        self.banda = Z.banda(self.redare.tabel, FEREASTRA, sum(self.ref["intrari_veh_h"].values()))

    def cere(self, t: int, pornire: str = "08:10"):
        return L.cererea_secundei(self.redare, t, Z.minut(pornire) * 60, self.banda, self.ref, self.cfg)

    def este_profilul(self, rez, motiv: str, inceput: str | None):
        rates, ratios, shares, ped_rate, debit, src, c = rez
        self.assertEqual(rates, {o: float(v) for o, v in self.ref["intrari_veh_h"].items()})
        self.assertEqual(ratios, L.turning_ratios(self.cfg, {}))
        self.assertEqual(shares, {k: v for k, v in self.ref["pondere_clase"].items() if v > 0})
        self.assertEqual((ped_rate, debit), (float(self.ref["pietoni_h"]), float(sum(self.ref["intrari_veh_h"].values()))))
        self.assertEqual((c["sursa"], c["motiv"], c["zi"], c["inceput"]), ("profil", motiv, ZI, inceput))
        self.assertEqual(c["fereastra"], self.banda)
        self.assertEqual(c["intrari"], self.ref["intrari_veh_h"])
        json.dumps(c)
        return src

    def test_sfertul_cu_date(self):
        rates, ratios, shares, ped_rate, debit, src, c = self.cere(0)
        s = self.redare.tabel["sferturi"][32]
        self.assertEqual(rates, s["intrari_veh_h"])
        self.assertEqual(ratios["magheru"], {"magheru": 0.0, "catargiu": 0.75, "dacia_est": 0.25, "dacia_vest": 0.0,
                                             "mendeleev": 0.0, "caderea_bastiliei": 0.0})
        for o, rand in ratios.items():
            self.assertAlmostEqual(sum(rand.values()), 1.0, places=9, msg=o)
        self.assertNotIn("dacia_vest", ratios)                   # nicio destinație: lipsește, iar intrarea ei e 0
        self.assertEqual(shares, {"passenger": 0.9, "bus": 0.1})  # fără clasa cu pondere 0
        self.assertEqual(ped_rate, 117.7)                         # cum e în tabel, nu × factorii pietonilor (0,8175)
        self.assertEqual(debit, 1020.0)
        self.assertEqual(src, "cererea zilei 2026-11-08, sfertul 08:00–08:15")
        self.assertEqual((c["sursa"], c["motiv"], c["zi"], c["inceput"], c["sfarsit"], c["ora"]),
                         ("zi", None, ZI, "08:00", "08:15", "08:10:00"))
        self.assertEqual(c["intrari"], {"magheru": 600, "catargiu": 300, "dacia_est": 120, "dacia_vest": 0})
        self.assertEqual(c["iesiri"], {"magheru": 270, "catargiu": 480, "dacia_est": 150, "dacia_vest": 120,
                                       "mendeleev": 0, "caderea_bastiliei": 0})
        self.assertEqual((c["pietoni_h"], c["fereastra"]), (118, self.banda))
        json.dumps(c)

    def test_marginea_sfertului(self):
        # pornire 08:10: secunda simulată 299 e 08:14:59, încă sfertul 08:00; 300 e 08:15:00, sfertul următor
        self.assertEqual(self.cere(299)[5], "cererea zilei 2026-11-08, sfertul 08:00–08:15")
        self.assertEqual(self.cere(299)[6]["ora"], "08:14:59")
        rates, _, shares, ped_rate, _, src, c = self.cere(300)
        self.assertEqual((src, c["ora"], shares, ped_rate), ("cererea zilei 2026-11-08, sfertul 08:15–08:30", "08:15:00", {"passenger": 1.0}, 50.0))
        self.assertEqual(rates, self.redare.tabel["sferturi"][33]["intrari_veh_h"])

    def test_sfertul_lipsa_trece_pe_profil(self):
        src = self.este_profilul(self.cere(1200), "sfert lipsă", "08:30")      # 08:10 + 20 min: sfertul 08:30, lipsă
        self.assertEqual(src, "profil de referință (sfert lipsă în 2026-11-08)")
        _, _, _, _, _, _, c = self.cere(1200)
        self.assertEqual((c["sfarsit"], c["ora"]), ("08:45", "08:30:00"))

    def test_reluarea_la_capatul_ferestrei(self):
        # pornire 09:25: după 300 s ceasul se întoarce la 07:00 (lipsă în tabelul mic, deci profilul, cu sfertul 07:00)
        self.assertEqual(self.este_profilul(self.cere(299, "09:25"), "sfert lipsă", "09:15"), "profil de referință (sfert lipsă în 2026-11-08)")
        self.assertEqual(self.cere(300, "09:25")[6]["ora"], "07:00:00")
        self.assertEqual(self.cere(3900, "07:00")[6]["inceput"], "08:00")          # 07:00 + 65 min
        self.assertEqual(self.cere(3900 + 9000, "07:00")[6]["inceput"], "08:00")   # aceeași oră, o fereastră mai târziu

    def test_tabelul_stricat_trece_pe_profil_fara_exceptie(self):
        def strica(fa):
            r = Z.Redare(ZI, FEREASTRA, tabel_mic())
            fa(r.tabel["sferturi"][32])
            return L.cererea_secundei(r, 0, Z.minut("08:10") * 60, self.banda, self.ref, self.cfg)

        stricari = {"fără matrice": lambda s: s.pop("od_veh_h"),
                    "fără ponderi": lambda s: s.pop("pondere_clase"),
                    "o clasă fără tip în SUMO": lambda s: s["pondere_clase"].update(tramvai=0.1),
                    "toate ponderile 0": lambda s: s.update(pondere_clase={"passenger": 0.0}),
                    "un debit NaN": lambda s: s["intrari_veh_h"].update(magheru=float("nan")),
                    "un debit negativ": lambda s: s["intrari_veh_h"].update(catargiu=-5.0),
                    "pietoni text": lambda s: s.update(pietoni_h="mulți"),
                    "o proporție negativă": lambda s: s["od_veh_h"][0].__setitem__(1, -100.0),
                    "rând scurt": lambda s: s["od_veh_h"].__setitem__(0, [1.0])}
        for nume, fa in stricari.items():
            with self.subTest(nume):
                rez = strica(fa)
                src = self.este_profilul(rez, "eroare la cererea zilei", "08:00")
                # motivul erorii, în `src` (deci în jurnal, o dată la schimbare): numele excepției și textul ei
                self.assertTrue(src.startswith("profil de referință (eroare la cererea zilei 2026-11-08: "), src)
                self.assertRegex(src, r": [A-Za-z]+(Error|Exception): .+\)$")
        # nici o redare fără tabel ori fără fereastră nu aruncă: profilul, fără sfert
        for redare in (Z.Redare(ZI, FEREASTRA, {}), Z.Redare(ZI, (0, 0), tabel_mic()), None):
            with self.subTest(redare=redare and redare.fereastra):
                rates, _, _, _, _, src, c = L.cererea_secundei(redare, 0, 29400, self.banda, self.ref, self.cfg)
                self.assertEqual(rates, {o: float(v) for o, v in self.ref["intrari_veh_h"].items()})
                self.assertEqual((c["sursa"], c["motiv"]), ("profil", "eroare la cererea zilei"))
                self.assertIn("eroare la cererea zilei", src)

    def test_cererea_e_cea_a_tabelului_publicat(self):
        # pe tabelul adevărat: ce primește bucla e chiar sfertul din tabel (cerere_sfert), cu ceasul ferestrei din config
        redare = Z.incarca()
        b = Z.banda(redare.tabel, redare.fereastra, sum(self.ref["intrari_veh_h"].values()))
        a, capat = redare.fereastra
        for t in range(0, capat - a, 450):
            with self.subTest(t=t):
                rates, ratios, shares, ped_rate, debit, src, c = L.cererea_secundei(redare, t, a, b, self.ref, self.cfg)
                s = Z.cerere_sfert(redare.tabel, (a + t) / 60)
                self.assertIsNotNone(s)                                  # pe 8.11, fereastra n-are sferturi lipsă
                self.assertEqual((rates, ratios, shares, ped_rate), (s["intrari_veh_h"], s["viraje"], s["pondere_clase"], s["pietoni_h"]))
                self.assertEqual((c["sursa"], c["inceput"], debit), ("zi", s["inceput"], sum(s["intrari_veh_h"].values())))
                self.assertLessEqual(set(shares), set(self.ref["pondere_clase"]))


class _Oprit(Exception):
    """Ridicată în locul lacătului: opțiunile au trecut de verificare, iar SUMO nu pornește."""


class TestOptiunile(unittest.TestCase):
    """Opțiunile `--trafic` și `--ora-zilei`, fără SUMO: verificarea lor e înaintea lacătului și a lui SUMO, deci un lacăt
    care aruncă arată că au trecut, iar o greșeală oprește geamănul înainte de el, fără să treacă pe tăcute pe profil."""

    def porneste(self, *argv, acum=None):
        iesire = io.StringIO()
        cu = [mock.patch.object(L, "ia_lacatul", side_effect=_Oprit)]
        if acum is not None:
            cu.append(mock.patch.object(L, "_acum", lambda: acum))
        with contextlib.ExitStack() as stiva:
            lacat = [stiva.enter_context(c) for c in cu][0]
            stiva.enter_context(contextlib.redirect_stdout(iesire))
            try:
                L.main(list(argv))
                ajuns = False
            except _Oprit:
                ajuns = True
        return ajuns, lacat.called, iesire.getvalue()

    def gresit(self, *argv) -> str:
        with mock.patch.object(L, "ia_lacatul", side_effect=_Oprit) as lacat, contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as e:
                L.main(list(argv))
        self.assertFalse(lacat.called, argv)
        return str(e.exception.code)

    def test_implicit_ziua_redata(self):
        ajuns, _, text = self.porneste(acum=datetime(2026, 12, 6, 8, 10, 23))
        self.assertTrue(ajuns)
        a, b = Z.incarca().fereastra
        self.assertIn(f"[geamăn digital] cererea: numărătorile camerei din {ZI}, fereastra 07:00–{b // 3600:02d}:{b % 3600 // 60:02d}, "
                      "de la 08:10:23, reluată la capăt", text)              # 29 423 s: ora calculatorului, în fereastră
        self.assertEqual(Z.secunda_de_pornire((a, b), None, datetime(2026, 12, 6, 8, 10, 23)), 29423)

    def test_ora_din_afara_ferestrei_porneste_de_la_inceput(self):
        ajuns, _, text = self.porneste(acum=datetime(2026, 12, 6, 12, 0, 0))
        self.assertTrue(ajuns)
        self.assertIn("de la 07:00:00, reluată la capăt", text)

    def test_ora_zilei_fixeaza_pornirea(self):
        ajuns, _, text = self.porneste("--ora-zilei", "08:00", acum=datetime(2026, 12, 6, 12, 0, 0))
        self.assertTrue(ajuns)
        self.assertIn("de la 08:00:00, reluată la capăt", text)

    def test_trafic_profil(self):
        ajuns, _, text = self.porneste("--trafic", "profil")
        self.assertTrue(ajuns)
        self.assertIn("[geamăn digital] cererea: profilul de referință (--trafic profil)", text)

    def test_greselile_opresc_inainte_de_lacat(self):
        self.assertIn("în afara ferestrei", self.gresit("--ora-zilei", "10:00"))
        self.assertIn("în afara ferestrei", self.gresit("--ora-zilei", "06:59"))
        self.assertIn("formatul este HH:MM", self.gresit("--ora-zilei", "7:00"))
        self.assertIn("formatul este HH:MM", self.gresit("--ora-zilei", "25:00"))
        self.assertEqual(self.gresit("--ora-zilei", "08:00", "--trafic", "profil"), "--ora-zilei merge doar cu --trafic zi.")
        self.assertIn("--trafic profil", self.gresit("--geaman-vechi"))
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(self.gresit("--trafic", "camera"), "2")             # argparse: doar zi ori profil

    def test_configul_lipsa_cere_trafic_profil(self):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, True)
        with mock.patch.object(Z, "CALE_CONFIG", d / "redare_zi.json"):
            mesaj = self.gresit()
        self.assertIn("--trafic zi: lipsește", mesaj)
        self.assertTrue(mesaj.endswith("pentru profilul de referință, dați --trafic profil."), mesaj)
        # un config cu altă zi decât tabelul: tot înainte de lacăt
        conf = json.loads(Z.CALE_CONFIG.read_text(encoding="utf-8"))
        (d / "alta_zi.json").write_text(json.dumps({**conf, "zi": "2026-11-09"}), encoding="utf-8")
        with mock.patch.object(Z, "CALE_CONFIG", d / "alta_zi.json"):
            self.assertIn("altei zile", self.gresit())

    def test_tabelul_stricat_pe_fereastra_opreste_inainte_de_lacat(self):
        # un tabel care trece de incarca() (ziua bună, 96 de sferturi), dar al cărui sfert din fereastră n-are intrările:
        # banda nu se poate face, deci geamănul se oprește înaintea lacătului, cu mesaj, nu cu o urmă de stivă după el
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, True)
        conf = json.loads(Z.CALE_CONFIG.read_text(encoding="utf-8"))
        tabel = Z.incarca().tabel
        a = Z.incarca().fereastra[0]
        tabel["sferturi"][a // 900 + 1].pop("intrari_veh_h")
        (d / "tabel.json").write_text(json.dumps(tabel, ensure_ascii=False), encoding="utf-8")
        (d / "conf.json").write_text(json.dumps({**conf, "tabel": str(d / "tabel.json")}, ensure_ascii=False), encoding="utf-8")
        with mock.patch.object(Z, "CALE_CONFIG", d / "conf.json"):
            mesaj = self.gresit()
        self.assertIn("--trafic zi: tabelul zilei nu se poate citi pe fereastră (KeyError", mesaj)
        self.assertTrue(mesaj.endswith("dați --trafic profil."), mesaj)


class TestSursaBuclei(unittest.TestCase):
    def test_bucla_trimite_cererea(self):
        sursa = inspect.getsource(L.main)
        self.assertEqual(sursa.count('"cerere": cerere_st'), 1)
        self.assertLess(sursa.index('"cerere": cerere_st'), sursa.index('"istoric_coada": ist_trimis}'))
        self.assertEqual(sursa.count("cererea_secundei("), 1)
        self.assertEqual(sursa.count("n_fara_ruta += 1"), 1)
        # proporțiile de viraj ale profilului (ori ale camerei vii) se fac doar fără redare; în redare vin din tabel
        self.assertEqual(sursa.count("ratios = turning_ratios(cfg, obs_turns)"), 1)
        self.assertIn("if redare is None:          # în redare, virajele vin din tabelul zilei\n"
                      "                ratios = turning_ratios(cfg, obs_turns)", sursa)
        self.assertNotIn(".replace(", sursa)
        # verificarea opțiunilor e înaintea lacătului, iar lacătul înaintea lui SUMO
        self.assertLess(sursa.index("redare = incarca()"), sursa.index("lacat = ia_lacatul()"))
        self.assertLess(sursa.index("lacat = ia_lacatul()"), sursa.index("traci.start("))
        # în redare, camera vie nu se citește
        self.assertIn('cam = read_json(LIVE / "state.json", max_age=60) if redare is None else None', sursa)

    def test_modulul_nu_incarca_pandas(self):
        import subprocess
        import sys

        cod = "import sys, romana.bridge.live_twin; print('pandas' in sys.modules)"
        r = subprocess.run([sys.executable, "-c", cod], capture_output=True, text=True, cwd=Path(L.__file__).parents[3],
                           env={**__import__("os").environ, "PYTHONPATH": str(Path(L.__file__).parents[2])})
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "False"), r.stderr)


class TestBuclaRedare(unittest.TestCase):
    """Bucla adevărată a geamănului pe ziua redată (`--trafic zi`), cu SUMO, 600 s simulate cât de repede se poate, într-un
    dosar temporar: pornește cu 5 min înaintea capătului ferestrei din config/redare_zi.json, deci primele 300 de stări au
    ultimul sfert al ferestrei, iar de la a 301-a ceasul se reia de la începutul ei. Cererea fiecărei stări e cea a
    secundei de dinainte (cheia `cerere`), cu aceleași intrări ca tabelul publicat."""

    @classmethod
    def setUpClass(cls):
        motiv = lipseste_pentru_geaman()
        if motiv:
            raise unittest.SkipTest(motiv)
        cls.redare = Z.incarca()
        cls.a, cls.b = cls.redare.fereastra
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
        originala, cls.stari = L.scrie_stare, []

        def inregistreaza(dosar, stare):
            cls.stari.append({k: json.loads(json.dumps(stare[k], ensure_ascii=False)) for k in
                              ("timp_sim", "sursa", "cerere", "debite_folosite", "vehicule_injectate", "vehicule_fara_ruta",
                               "pietoni_h_folositi", "debit_echilibrat_veh_h")})
            return originala(dosar, stare)

        for nume, valoare in (("LIVE", cls.d), ("ia_lacatul", lambda dosar=None: lacat), ("scrie_stare", inregistreaza)):
            cls.addClassCleanup(setattr, L, nume, getattr(L, nume))
            setattr(L, nume, valoare)
        # alegerile buclei (random.choices): populația, ponderile și câte stări erau scrise; aceleași numere aleatoare, deci
        # aceeași rulare: se vede cu ce viraje și cu ce ponderi ale claselor alege bucla fiecare vehicul
        originala_alege, cls.alegeri = random.choices, []

        def alege(populatie, weights=None, *a, **k):
            cls.alegeri.append((list(populatie), None if weights is None else list(weights), len(cls.stari)))
            return originala_alege(populatie, weights, *a, **k)

        cls.addClassCleanup(setattr, random, "choices", originala_alege)
        random.choices = alege
        cls.pornire = cls.b - 300
        ora = f"{cls.pornire // 3600:02d}:{cls.pornire % 3600 // 60:02d}"
        stare_aleatoare = random.getstate()
        cls.addClassCleanup(random.setstate, stare_aleatoare)
        random.seed(20261108)
        cls.iesire = io.StringIO()
        with contextlib.redirect_stdout(cls.iesire):
            L.main(["--durata", "600", "--viteza", "0", "--trafic", "zi", "--ora-zilei", ora])
        cls.final = json.loads((cls.d / "sim_state.json").read_text(encoding="utf-8"))
        cls.ultimul = Z._sfertul(cls.redare.tabel, (cls.b - 900) // 900)
        cls.primul = Z._sfertul(cls.redare.tabel, cls.a // 900)

    def sfertul(self, k: int) -> dict:
        """Sfertul tabelului pentru starea cu timp_sim k (cererea secundei k − 1)."""
        return self.ultimul if k <= 300 else self.primul

    def test_sferturile_si_reluarea(self):
        self.assertEqual([s["timp_sim"] for s in self.stari], list(range(1, 601)))
        for s in self.stari:
            k, c, q = s["timp_sim"], s["cerere"], self.sfertul(s["timp_sim"])
            self.assertEqual((c["sursa"], c["motiv"], c["zi"], c["inceput"], c["sfarsit"]), ("zi", None, ZI, q["inceput"], q["sfarsit"]), k)
            self.assertEqual(s["sursa"], f"cererea zilei {ZI}, sfertul {q['inceput']}–{q['sfarsit']}", k)
            self.assertEqual(s["debite_folosite"], q["intrari_veh_h"], k)
            self.assertEqual(s["pietoni_h_folositi"], round(q["pietoni_h"]), k)
        ora = [s["cerere"]["ora"] for s in self.stari]
        self.assertEqual(ora[0], f"{self.pornire // 3600:02d}:{self.pornire % 3600 // 60:02d}:00")
        self.assertEqual(ora[299][-2:], "59")                          # 5 min mai târziu, ultima secundă a ferestrei
        self.assertEqual(ora[300], f"{self.a // 3600:02d}:{self.a % 3600 // 60:02d}:00")   # reluarea, la începutul ferestrei
        self.assertIn(f"[geamăn digital] sursa cererii: cererea zilei {ZI}, sfertul {self.primul['inceput']}", self.iesire.getvalue())

    def test_vehiculele_injectate_in_banda_poisson(self):
        asteptate = sum(sum(s["debite_folosite"].values()) for s in self.stari) / 3600
        injectate = self.final["vehicule_injectate"] + self.final["vehicule_fara_ruta"]
        self.assertLessEqual(abs(injectate - asteptate), 4 * asteptate ** 0.5, (injectate, asteptate))
        self.assertGreater(self.final["vehicule_injectate"], 0)

    def test_virajele_si_clasele_sunt_ale_tabelului(self):
        """Fiecare vehicul cerut își alege destinația după virajele sfertului redat (un rând al matricei din tabel, nu proporțiile
        profilului) și clasa după ponderile claselor sfertului (fără clasele cu pondere 0); sfertul e cel al stării care urmează."""
        clase = set(load_json("demand_v2.json")["profil_referinta"]["pondere_clase"])
        dest = [x for x in self.alegeri if len(x[0]) == 6 and set(x[0]) == set(Z.DESTINATII)]
        tipuri = [x for x in self.alegeri if x[0] and set(x[0]) <= clase]
        self.assertGreater(len(dest), 100)
        self.assertEqual(len(dest), len(tipuri))              # o destinație și o clasă pe fiecare vehicul cerut
        for populatie, ponderi, n in dest:
            q = self.sfertul(n + 1)
            viraje = Z.cerere_sfert(self.redare.tabel, Z.minut(q["inceput"]))["viraje"]
            self.assertIn(dict(zip(populatie, ponderi)), list(viraje.values()), (n, q["inceput"]))
        for populatie, ponderi, n in tipuri:
            q = self.sfertul(n + 1)
            self.assertEqual(dict(zip(populatie, ponderi)), Z.cerere_sfert(self.redare.tabel, Z.minut(q["inceput"]))["pondere_clase"], n)
            self.assertTrue(all(p > 0 for p in ponderi), n)

    def test_fereastra_in_stare(self):
        f = self.final["cerere"]["fereastra"]
        n = (self.b - self.a) // 900
        self.assertEqual(len(f["sferturi"]), n)
        self.assertEqual((f["profil_veh_h"], f["sferturi"][0]["inceput"]), (2060, self.primul["inceput"]))
        self.assertEqual(f["sferturi"][-1]["veh_h"], round(sum(self.ultimul["intrari_veh_h"].values())))
        self.assertEqual(json.loads(json.dumps(self.final, ensure_ascii=False)), self.final)


if __name__ == "__main__":
    unittest.main()
