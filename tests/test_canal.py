"""Canalul intervențiilor „Ce urmează” (src/romana/control/canal.py), verificat pe controlerele reale, fără SUMO.

Hamul `bucla` rejoacă rândurile din bucla geamănului (live_twin.py): citirea comenzii dă modul secundei, canalul ia în
seamă intervenția din fișier, planul decide, semaforul face pasul de 1 s, iar starea se scrie după pas. Ceasul e fals:
decizia secundei t are ceasul `CEAS0 + t`, iar starea cu `timp_sim` t, tot `CEAS0 + t`. Adevărul e controlerul: fiecare
secundă afirmată aici e citită din urma lui.

Numele testelor poartă numerele din specificația feliei (T1–T15).

Rulare, din rădăcina depozitului:  set PYTHONPATH=src && python -m unittest tests.test_canal
"""
import copy
import json
import random
import unittest
from collections import Counter
from types import SimpleNamespace

from romana.bridge import live_twin as L
from romana.control import canal as C
from romana.control import pasi
from romana.control import urmeaza as U
from tests.test_pasi import ajuns, ruleaza
from tests.test_urmeaza import (PLAN_CYCLE, PLAN_OBSERVAT, PLAN_REFERINTA, copie, pe, semafor_corectat, semafor_vechi,
                                stari_la_intamplare, urma)

CEAS0 = 1_000_000.0                     # ceasul fals al calculatorului la decizia secundei 0
PLAN = ("program", "plan_observat")     # modul în care se primesc intervenții
FIX = ("fix", None)                     # planul de referință
MANUAL = ("manual", None)
GOALA = {"anunt": None, "primeste": False, "interventie": None, "respinsa": None}


def interv(tip: str, t: float, inainte_s: float = 0.4) -> dict:
    """Intervenția „de la secunda t”: scrisă de server cu `inainte_s` secunde înaintea deciziei acelei secunde."""
    return {"tip": tip, "timestamp": CEAS0 + t - inainte_s}


def durate_pentru(mod, sub):
    """Duratele planului fix al secundei, ca în buclă: `efectiv = sub or mod`; None când nu conduce un plan fix."""
    efectiv = sub or mod
    if efectiv in L.PLANURI_FIXE:
        return L.PLANURI_FIXE[efectiv]
    return PLAN_REFERINTA if efectiv == "fix" else None


def verifica_starea(st: dict, ctrl, t: int) -> None:
    """Ce trebuie să fie adevărat în orice stare scrisă."""
    assert json.loads(json.dumps(st, allow_nan=False)) == st, (t, st)
    assert tuple(st) == C.CHEI_STARE, (t, st)
    assert type(st["primeste"]) is bool, (t, st)
    a = st["anunt"]
    if a is not None and not st["primeste"]:
        assert (a["amanare"], a["schimbare"], a["daca_amana_s"], a["daca_schimba_s"]) == ("alt_mod", "alt_mod", None, None), (t, a)
    e = st["interventie"]
    if e is not None:
        assert tuple(e) == C.CHEI_ECOU and e["stare"] in (C.PRIMITA, C.APLICATA, C.DEPASITA), (t, e)
        assert e["citit_t"] < t and (e["mod_nou"] is not None) == (e["cod"] == C.MOD_SCHIMBAT), (t, e)
        if e["stare"] == C.PRIMITA:
            # cât e primită, anunțul spune aceeași secundă și aceeași fază ca ecoul
            assert st["primeste"] and a is not None, (t, st)
            assert (t + a["pana_la_verde_s"], a["verde_urmator"]) == (e["promis_t"], e["verde"]), (t, st)
            assert (e["cod"], e["aplicat_t"], e["aplicat_la"], e["fata_de_plan_s"]) == ("ok", None, None, None), (t, e)
        if e["stare"] == C.APLICATA:
            assert e["cod"] == "ok" and e["aplicat_t"] == e["promis_t"] and e["fata_de_plan_s"] == e["aplicat_t"] - e["plan_t"], (t, e)
            assert e["aplicat_la"] == CEAS0 + e["aplicat_t"], (t, e)
            if e["aplicat_t"] == t:              # în starea aplicării, semaforul e chiar pe verdele promis, abia sosit
                assert pe(ctrl, e["verde"], 0), (t, e, ctrl.current, ctrl.stage, ctrl.green_time)
        if e["stare"] in (C.PRIMITA, C.APLICATA):
            # ce număr spune pagina (T5): fără altă apăsare pe etapă, `mutat_s` e chiar depărtarea de plan, cea pe care o va
            # spune ecoul aplicat în `fata_de_plan_s`; după o înlocuire, depărtarea de plan e `promis_t − plan_t`
            if e["inlocuieste"] is None:
                assert e["promis_t"] - e["plan_t"] == e["mutat_s"], (t, e)
            if e["tip"] == "amana":              # o amânare mută verdele mai târziu, cu cel mult un pas (cu mai puțin, pe o etapă deja lungă)
                assert 0 < e["mutat_s"] <= U.PAS_AMANARE_S and e["promis_t"] - e["plan_t"] <= e["amanat_s"], (t, e)
    e = st["respinsa"]
    if e is not None:
        assert tuple(e) == C.CHEI_ECOU and e["stare"] == C.RESPINSA and e["cod"] != "ok", (t, e)
        assert (e["verde"], e["promis_t"], e["plan_t"], e["mutat_s"], e["inlocuieste"], e["aplicat_t"], e["aplicat_la"],
                e["fata_de_plan_s"], e["mod_nou"]) == (None,) * 9, (t, e)
        assert e["citit_t"] < t <= e["citit_t"] + C.ECOU_RESPINS_S, (t, e)


def bucla(secunde: int, fisier=None, mod=PLAN, faza=0, fabrica=semafor_corectat, start=None, canal=None, citeste=None,
          verifica: bool = True) -> SimpleNamespace:
    """Rândurile din bucla geamănului, fără SUMO, pe controlerul adevărat.

    `fisier`: {secunda: conținutul lui interventie.json de la decizia acelei secunde încolo} ori o funcție t → conținut;
    `citeste`, în locul lui: o funcție t → ce s-a citit (pentru fișiere adevărate). `mod`: perechea (mod, mod_program) ori o
    funcție t → pereche; `faza`: faza comenzii manuale ori o funcție t → fază. Întoarce stările scrise (`stari[timp_sim]`),
    urma semaforului pe secunde, ce a întors `inainte` și verzii noi (secunda stării, faza)."""
    ctrl = copie(start) if start is not None else fabrica()
    del ctrl.t.trafficlight.trimise[:]
    canal = canal if canal is not None else C.Canal(CEAS0 - 5)
    r = SimpleNamespace(ctrl=ctrl, canal=canal, stari={}, urme=[], intoarse=[], verzi=[])
    continut = None
    for t in range(secunde):
        if hasattr(ctrl, "via_scurta"):
            ctrl.via_scurta = False
        m, sub = mod(t) if callable(mod) else mod
        durate = durate_pentru(m, sub)
        if citeste is not None:
            citita = citeste(t)
        else:
            if callable(fisier):
                continut = fisier(t)
            elif fisier and t in fisier:
                continut = fisier[t]
            citita = continut
        intors = canal.inainte(citita, ctrl, durate, PLAN_CYCLE, m, sub, t, CEAS0 + t)
        r.intoarse.append(intors)
        if durate is not None:
            U.pas_plan(ctrl, durate, PLAN_CYCLE, *intors)
            canal.dupa_decizie(ctrl)
        elif m == "manual" and t % pasi.CADENTA_S == 0:
            f = faza(t) if callable(faza) else faza
            ctrl.request(PLAN_CYCLE[0] if f == PLAN_CYCLE[-1] == ctrl.current and ctrl.green_time >= ctrl.max_green else f)
        comutari = ctrl.switches
        ctrl.tick()
        st = canal.stare(L.stare_urmeaza(ctrl, durate, PLAN_CYCLE, *canal.interventii()), ctrl, t + 1, CEAS0 + t + 1)
        r.urme.append(urma(ctrl))
        if ctrl.switches > comutari and not getattr(ctrl, "scurta", False):
            r.verzi.append((t + 1, int(ctrl.current)))
        r.stari[t + 1] = st
        if verifica:
            verifica_starea(st, ctrl, t + 1)
    return r


def urma_planului(secunde: int, durate, fabrica=semafor_corectat, start=None) -> list:
    """Urma unui controler-pereche condus doar cu `pas_plan` simplu, ca înaintea canalului."""
    ctrl = copie(start) if start is not None else fabrica()
    del ctrl.t.trafficlight.trimise[:]
    urme = []
    for _ in range(secunde):
        if hasattr(ctrl, "via_scurta"):
            ctrl.via_scurta = False
        U.pas_plan(ctrl, durate, PLAN_CYCLE)
        ctrl.tick()
        urme.append(urma(ctrl))
    return urme


def stari_cu(r, loc: str, **campuri) -> list:
    """Secundele (`timp_sim`) stărilor în care ecoul din `loc` are câmpurile date."""
    return [t for t, st in sorted(r.stari.items())
            if st[loc] is not None and all(st[loc][k] == v for k, v in campuri.items())]


def ecouri(r) -> list:
    """Toate stările cu vreun ecou: (timp_sim, locul)."""
    return [(t, loc) for t, st in sorted(r.stari.items()) for loc in ("interventie", "respinsa") if st[loc] is not None]


def sir(a: int, b: int) -> list:
    return list(range(a, b + 1))


NEVALIDE = [None, [1, 2], 7, "amana", {}, {"timestamp": CEAS0 + 0.6}, {"tip": "amana"},
            {"tip": "amana", "timestamp": CEAS0 + 0.6, "mod": "manual"}, {"tip": "Amana", "timestamp": CEAS0 + 0.6},
            {"tip": "renunt", "timestamp": CEAS0 + 0.6}, {"tip": ["amana"], "timestamp": CEAS0 + 0.6},
            {"tip": "amana", "timestamp": 1000001}, {"tip": "amana", "timestamp": "1000000.6"}, {"tip": "amana", "timestamp": True},
            {"tip": "amana", "timestamp": None}, {"tip": "amana", "timestamp": float("nan")}, {"tip": "amana", "timestamp": float("inf")},
            {"tip": "amana", "timestamp": -5.0}, {"tip": "amana", "timestamp": 0.0}, {"tip": "amana", "timestamp": 10 ** 400}]


class TestT01MartorulUrmei(unittest.TestCase):
    """T1 (H6): fără nicio intervenție primită, urma semaforului e cea a lui `pas_plan` simplu, secundă cu secundă."""

    SECUNDE, STARI, SECUNDE_STARE = 3000, 10, 300

    def planuri(self) -> list:
        """(modul buclei, duratele): cele șase planuri din `L.PLANURI_FIXE` și cel de referință."""
        self.assertEqual(len(L.PLANURI_FIXE), 6)
        return [*((("program", nume), durate) for nume, durate in L.PLANURI_FIXE.items()), (FIX, PLAN_REFERINTA)]

    def test_t01_fara_fisier_urma_e_a_planului_simplu(self):
        secunde = 0
        for fabrica, samanta in ((semafor_corectat, 31), (semafor_vechi, 32)):
            stari = stari_la_intamplare(fabrica, self.STARI, samanta)
            self.assertEqual(len(stari), self.STARI)
            for mod, durate in self.planuri():
                self.assertEqual(durate_pentru(*mod), durate)
                for start, n in [(fabrica(), self.SECUNDE), *((s, self.SECUNDE_STARE) for s in stari)]:
                    r = bucla(n, mod=mod, start=start)
                    self.assertEqual(r.urme, urma_planului(n, durate, start=start), (fabrica.__name__, mod))
                    self.assertEqual(set(r.intoarse), {(0, False)})
                    self.assertEqual(ecouri(r), [])
                    # se primesc intervenții doar sub „Planul observat”; anunțul e publicat sub orice plan fix
                    self.assertEqual({st["primeste"] for st in r.stari.values()}, {mod == PLAN})
                    self.assertTrue(all(st["anunt"] is not None for st in r.stari.values()))
                    secunde += n
        self.assertEqual(secunde, 84000)

    def test_t01_continuturi_care_nu_sunt_interventii(self):
        # (a) câte unul pe secundă, de la t = 1: niciun ecou, urma ca fără fișier
        self.assertEqual(len(NEVALIDE), 20)
        continut = {t + 1: x for t, x in enumerate(NEVALIDE[1:])}          # None e chiar „fără fișier”
        self.assertEqual(len(continut), 19)
        r = bucla(300, continut)
        self.assertEqual(r.urme, urma_planului(300, PLAN_OBSERVAT))
        self.assertEqual((ecouri(r), set(r.intoarse)), ([], {(0, False)}))

    def test_t01_una_dinaintea_pornirii_si_una_prea_veche(self):
        # (b) scrisă cu 6 s înaintea deciziei 0, deci cu 1 s înaintea pornirii canalului: nimic, niciun ecou
        r = bucla(300, {0: {"tip": "amana", "timestamp": CEAS0 - 6.0}})
        self.assertEqual(r.urme, urma_planului(300, PLAN_OBSERVAT))
        self.assertEqual((ecouri(r), set(r.intoarse)), ([], {(0, False)}))
        # (c) citită la 10,5 s după ce a fost scrisă: respinsă, fără urme pe semafor
        r = bucla(300, {30: {"tip": "amana", "timestamp": CEAS0 + 19.5}})
        self.assertEqual(r.urme, urma_planului(300, PLAN_OBSERVAT))
        self.assertEqual(set(r.intoarse), {(0, False)})
        self.assertEqual({loc for _, loc in ecouri(r)}, {"respinsa"})

    def test_t01_respinse_dupa_regula_si_sub_planul_de_referinta(self):
        # (d) respinse de regula semaforului: schimbarea pornită, „oricum”, etapa scurtă
        for fisier in ({67: interv("amana", 67)}, {63: interv("schimba", 63)}, {133: interv("amana", 133)}):
            r = bucla(300, fisier)
            self.assertEqual(r.urme, urma_planului(300, PLAN_OBSERVAT), fisier)
            self.assertEqual(set(r.intoarse), {(0, False)})
            self.assertEqual({loc for _, loc in ecouri(r)}, {"respinsa"})
        # (e) sub planul de referință nu se primește nimic
        r = bucla(300, {10: interv("amana", 10), 40: interv("schimba", 40)}, mod=FIX)
        self.assertEqual(r.urme, urma_planului(300, PLAN_REFERINTA))
        self.assertEqual(set(r.intoarse), {(0, False)})
        self.assertEqual({r.stari[t]["respinsa"]["cod"] for t, _ in ecouri(r)}, {"alt_mod"})


class TestT02Validitatea(unittest.TestCase):
    """T2: ce e o intervenție validă; nimic nu aruncă."""

    def test_t02_bune_si_nevalide(self):
        for tip in C.TIPURI:
            self.assertIs(C.interventie_valida({"tip": tip, "timestamp": CEAS0 + 0.6}), True)
        self.assertEqual(C.TIPURI, ("amana", "schimba"))
        self.assertEqual(len(NEVALIDE), 20)
        for x in NEVALIDE:
            self.assertIs(C.interventie_valida(x), False, x)

        class Ciudat(dict):                       # un obiect care seamănă cu un dicționar, dar nu e unul adevărat
            def __eq__(self, _):
                raise RuntimeError("stricat")

        self.assertIs(C.interventie_valida(Ciudat(tip="amana", timestamp=5.0)), False)


def mod_pe_secunde(*bucati):
    """(până la ce secundă, fără ea; modul) ..., apoi modul rămas: modul buclei ca funcție de secundă."""
    def f(t):
        for limita, m in bucati[:-1]:
            if t < limita:
                return m
        return bucati[-1]
    return f


def ecou(r, t: int, loc: str = "interventie") -> dict:
    e = r.stari[t][loc]
    assert e is not None, (t, loc, r.stari[t])
    return e


def campuri(e: dict, *chei) -> tuple:
    return tuple(e[k] for k in chei)


class TestT03TineVerdele(unittest.TestCase):
    """T3: „Ține verdele încă 15 s” la secunda 20, urmărit până la verdele Daciei."""

    def test_t03_amanarea_de_la_secunda_20(self):
        r = bucla(140, {20: interv("amana", 20)})
        self.assertEqual(r.stari[1], {"anunt": {"verde_urmator": 1, "pana_la_pornire_s": 66, "pana_la_verde_s": 76, "amanat_s": 0,
                                                "devreme": False, "amanare": "ok", "schimbare": "ok", "daca_amana_s": 91, "daca_schimba_s": 45},
                                      "primeste": True, "interventie": None, "respinsa": None})
        self.assertIsNone(r.stari[20]["interventie"])                  # ecoul apare abia în starea de după decizie
        self.assertEqual(r.stari[21], {
            "anunt": {"verde_urmator": 1, "pana_la_pornire_s": 61, "pana_la_verde_s": 71, "amanat_s": 15, "devreme": False,
                      "amanare": "verde_maxim", "schimbare": "ok", "daca_amana_s": None, "daca_schimba_s": 25},
            "primeste": True,
            "interventie": {"timestamp": 1000019.6, "tip": "amana", "stare": "primita", "cod": "ok", "citit_la": 1000020.0,
                            "citit_t": 20, "verde": 1, "promis_t": 92, "plan_t": 77, "mutat_s": 15, "amanat_s": 15,
                            "inlocuieste": None, "aplicat_t": None, "aplicat_la": None, "fata_de_plan_s": None, "mod_nou": None},
            "respinsa": None})
        self.assertEqual(stari_cu(r, "interventie", stare="primita"), sir(21, 91))
        self.assertEqual(len(sir(21, 91)), 71)
        self.assertEqual(stari_cu(r, "interventie", stare="aplicata"), sir(92, 121))
        self.assertEqual(ecou(r, 92), {**r.stari[21]["interventie"], "stare": "aplicata", "aplicat_t": 92, "aplicat_la": 1000092.0, "fata_de_plan_s": 15})
        self.assertEqual(ecou(r, 121), ecou(r, 92))                    # odată aplicat, ecoul nu se mai schimbă
        self.assertIsNone(r.stari[122]["interventie"])
        self.assertEqual(stari_cu(r, "respinsa"), [])
        # pe semafor: verdele Daciei a venit la 92, nu la 77, iar verdele fazei 0 a ținut 87 s (72 + 15), până la galben
        self.assertEqual(r.verzi, [(92, 1)])
        self.assertEqual(bucla(140).verzi, [(77, 1), (138, 0)])
        k = bucla(86, {20: interv("amana", 20)}).ctrl
        self.assertEqual((k.stage, k.current, k.green_time), ("green", 0, 86))
        k = bucla(87, {20: interv("amana", 20)}).ctrl                # galbenul apare în starea 87 (fără amânare, în starea 72)
        self.assertEqual((k.stage, k.current, k.green_time), ("yellow", 0, 87))
        k = bucla(72).ctrl
        self.assertEqual((k.stage, k.current, k.green_time), ("yellow", 0, 72))
        # ce a primit planul: amânarea, de la decizia 20 până la decizia care pornește schimbarea (degajarea pietonilor)
        self.assertEqual([i for i, x in enumerate(r.intoarse) if x == (15, False)], sir(20, 81))
        self.assertEqual(set(r.intoarse), {(0, False), (15, False)})


class TestT04SchimbaAcum(unittest.TestCase):
    """T4: „Schimbă acum”, după verdele minim și înaintea lui."""

    def test_t04_dupa_verdele_minim(self):
        r = bucla(140, {40: interv("schimba", 40)})
        e = ecou(r, 41)
        self.assertEqual(campuri(e, "stare", "cod", "verde", "promis_t", "plan_t", "mutat_s", "amanat_s", "citit_t"),
                         ("primita", "ok", 1, 51, 77, -26, 0, 40))
        self.assertEqual(pasi.pas(bucla(41, {40: interv("schimba", 40)}).ctrl), "degajare")      # semaforul a pornit deja
        self.assertEqual((r.stari[41]["anunt"]["pana_la_pornire_s"], r.stari[41]["anunt"]["pana_la_verde_s"]), (0, 10))
        self.assertEqual(stari_cu(r, "interventie", stare="primita"), sir(41, 50))
        self.assertEqual(stari_cu(r, "interventie", stare="aplicata"), sir(51, 80))
        self.assertEqual(campuri(ecou(r, 51), "aplicat_t", "aplicat_la", "fata_de_plan_s"), (51, 1000051.0, -26))
        self.assertEqual(r.verzi[0], (51, 1))

    def test_t04_inaintea_verdelui_minim(self):
        r = bucla(140, {5: interv("schimba", 5)})
        self.assertEqual(campuri(ecou(r, 6), "stare", "verde", "promis_t", "plan_t", "mutat_s"), ("primita", 1, 46, 77, -31))
        a = r.stari[6]["anunt"]
        self.assertEqual((a["devreme"], a["pana_la_pornire_s"], a["pana_la_verde_s"], a["amanare"], a["schimbare"]),
                         (True, 30, 40, "schimbare_ceruta", "schimbare_ceruta"))
        self.assertEqual(pasi.pas(bucla(35, {5: interv("schimba", 5)}).ctrl), "verde")           # așteaptă verdele minim, 35 s
        self.assertEqual(pasi.pas(bucla(36, {5: interv("schimba", 5)}).ctrl), "degajare")
        self.assertEqual(stari_cu(r, "interventie", stare="primita"), sir(6, 45))
        self.assertEqual(stari_cu(r, "interventie", stare="aplicata"), sir(46, 75))
        self.assertEqual(ecou(r, 46)["fata_de_plan_s"], -31)
        self.assertEqual(r.verzi[0], (46, 1))


class TestT05DouaAmanari(unittest.TestCase):
    """T5: două amânări pe faza 1 (Dacia) și a treia, respinsă de plafonul de verde."""

    def test_t05_doua_amanari_si_a_treia_respinsa(self):
        prima, a_doua, a_treia = interv("amana", 90), interv("amana", 95), interv("amana", 100)
        r = bucla(300, {90: prima, 95: a_doua, 100: a_treia})
        self.assertEqual(campuri(ecou(r, 91), "timestamp", "verde", "promis_t", "plan_t", "mutat_s", "amanat_s", "inlocuieste"),
                         (prima["timestamp"], 0, 153, 138, 15, 15, None))
        self.assertEqual(stari_cu(r, "interventie", timestamp=prima["timestamp"]), sir(91, 95))
        self.assertEqual(campuri(ecou(r, 96), "timestamp", "stare", "verde", "promis_t", "plan_t", "mutat_s", "amanat_s", "inlocuieste"),
                         (a_doua["timestamp"], "primita", 0, 168, 138, 15, 30, prima["timestamp"]))
        self.assertEqual(stari_cu(r, "interventie", timestamp=a_doua["timestamp"], stare="primita"), sir(96, 167))
        # a treia e respinsă și nu atinge intervenția primită, aflată în curs
        self.assertEqual(stari_cu(r, "respinsa"), sir(101, 110))
        self.assertEqual(campuri(ecou(r, 101, "respinsa"), "timestamp", "tip", "stare", "cod", "citit_t", "amanat_s"),
                         (a_treia["timestamp"], "amana", "respinsa", "verde_maxim", 100, 30))
        for t in sir(101, 110):
            self.assertEqual(ecou(r, t), ecou(r, 96))
        self.assertEqual(stari_cu(r, "interventie", stare="aplicata"), sir(168, 197))
        self.assertEqual(campuri(ecou(r, 168), "aplicat_t", "fata_de_plan_s", "plan_t"), (168, 30, 138))
        self.assertEqual(r.verzi, [(77, 1), (168, 0), (245, 1)])      # verdele Daciei a ținut 78 s (48 + 30), sub plafonul de 90 s

    def test_t05_ce_numar_spune_pagina_la_a_doua_amanare(self):
        """La a doua amânare pe aceeași etapă (`inlocuieste` e pus), `mutat_s` e doar pasul ultimei apăsări: pagina spune
        „Amânat cu încă 15 s”. Depărtarea de plan e `promis_t − plan_t` (30 s), adică exact ce va spune ecoul aplicat
        („cu 30 s mai târziu decât în plan”)."""
        r = bucla(300, {90: interv("amana", 90), 95: interv("amana", 95)})
        prima, a_doua, aplicata = ecou(r, 91), ecou(r, 96), ecou(r, 168)
        self.assertEqual(campuri(prima, "mutat_s", "promis_t", "plan_t", "inlocuieste"), (15, 153, 138, None))
        self.assertEqual(campuri(a_doua, "mutat_s", "promis_t", "plan_t", "inlocuieste"), (15, 168, 138, prima["timestamp"]))
        self.assertEqual(a_doua["promis_t"] - a_doua["plan_t"], prima["mutat_s"] + a_doua["mutat_s"])
        self.assertEqual(campuri(aplicata, "stare", "fata_de_plan_s"), ("aplicata", a_doua["promis_t"] - a_doua["plan_t"]))
        self.assertEqual(aplicata["fata_de_plan_s"], 30)
        # la o singură amânare, `mutat_s` e chiar depărtarea de plan (T3: 15, aplicată cu 15 s mai târziu decât în plan)
        r = bucla(140, {20: interv("amana", 20)})
        self.assertEqual((ecou(r, 21)["mutat_s"], ecou(r, 92)["fata_de_plan_s"]), (15, 15))

    def test_t05_pe_o_etapa_deja_lunga_amanarea_muta_mai_putin(self):
        """`amanat_s` nu e numărul de spus. Comanda manuală ține faza 0 până la secunda 69; la 70 revine „Planul observat” și,
        în aceeași secundă, vine amânarea: în plan e de 15 s, dar verdele Daciei se mută doar cu 11 s (din starea 81 în 92).
        `mutat_s` și, la aplicare, `fata_de_plan_s` spun 11."""
        mod = mod_pe_secunde((70, MANUAL), PLAN)
        r = bucla(140, {70: interv("amana", 70)}, mod=mod, faza=0)
        self.assertEqual(campuri(ecou(r, 71), "stare", "promis_t", "plan_t", "mutat_s", "amanat_s", "inlocuieste"),
                         ("primita", 92, 81, 11, 15, None))
        self.assertEqual(campuri(ecou(r, 92), "stare", "aplicat_t", "fata_de_plan_s"), ("aplicata", 92, 11))
        self.assertEqual((r.verzi[0], bucla(140, mod=mod, faza=0).verzi[0]), ((92, 1), (81, 1)))


class TestT06AmanareApoiSchimbare(unittest.TestCase):
    """T6: „Schimbă acum” după o amânare o înlocuiește; „față de plan” rămâne planul fără nicio apăsare."""

    def test_t06_schimba_acum_dupa_o_amanare(self):
        prima, a_doua = interv("amana", 20), interv("schimba", 45)
        r = bucla(140, {20: prima, 45: a_doua})
        self.assertEqual(stari_cu(r, "interventie", timestamp=prima["timestamp"]), sir(21, 45))
        self.assertEqual(campuri(ecou(r, 46), "timestamp", "stare", "verde", "promis_t", "plan_t", "mutat_s", "amanat_s", "inlocuieste"),
                         (a_doua["timestamp"], "primita", 1, 56, 77, -36, 0, prima["timestamp"]))
        self.assertEqual(r.stari[46]["anunt"]["amanat_s"], 0)
        self.assertEqual(stari_cu(r, "interventie", stare="aplicata"), sir(56, 85))
        self.assertEqual(campuri(ecou(r, 56), "aplicat_t", "fata_de_plan_s"), (56, -21))
        self.assertEqual(r.verzi[0], (56, 1))

    def test_t06_verdele_vine_exact_la_secunda_din_plan(self):
        # (b), din obiecția S3: amânarea de la 20, apoi „Schimbă acum” la ultima decizie a planului simplu: diferența față de plan e 0
        prima, a_doua = interv("amana", 20), interv("schimba", 66)
        r = bucla(140, {20: prima, 66: a_doua})
        self.assertEqual(stari_cu(r, "interventie", timestamp=prima["timestamp"]), sir(21, 66))
        self.assertEqual(campuri(ecou(r, 67), "timestamp", "stare", "verde", "promis_t", "plan_t", "mutat_s", "amanat_s", "inlocuieste"),
                         (a_doua["timestamp"], "primita", 1, 77, 77, -15, 0, prima["timestamp"]))
        self.assertEqual(stari_cu(r, "interventie", stare="aplicata"), sir(77, 106))
        self.assertEqual(campuri(ecou(r, 77), "aplicat_t", "fata_de_plan_s"), (77, 0))
        self.assertEqual(r.urme, urma_planului(140, PLAN_OBSERVAT))    # două intervenții, iar urma e cea a planului simplu


class TestT07Respingerile(unittest.TestCase):
    """T7: respingerile, fiecare cu motivul ei; niciuna nu lasă urme pe semafor ori în intervențiile în vigoare."""

    def respinsa(self, fisier: dict, cod: str, stari: list, secunde: int = 160) -> None:
        (t, iv), = fisier.items()
        r = bucla(secunde, fisier)
        self.assertEqual(stari_cu(r, "respinsa"), stari)
        self.assertEqual(stari, sir(t + 1, t + 10))
        self.assertEqual(ecou(r, t + 1, "respinsa"),
                         {"timestamp": iv["timestamp"], "tip": iv["tip"], "stare": "respinsa", "cod": cod, "citit_la": CEAS0 + t, "citit_t": t,
                          "verde": None, "promis_t": None, "plan_t": None, "mutat_s": None, "amanat_s": 0, "inlocuieste": None,
                          "aplicat_t": None, "aplicat_la": None, "fata_de_plan_s": None, "mod_nou": None})
        self.assertEqual(stari_cu(r, "interventie"), [])
        self.assertEqual(set(r.intoarse), {(0, False)})
        self.assertEqual(r.urme, urma_planului(secunde, PLAN_OBSERVAT))

    def test_t07_schimbarea_pornise_deja(self):
        self.respinsa({67: interv("amana", 67)}, "schimbare_pornita", sir(68, 77))
        self.respinsa({67: interv("schimba", 67)}, "schimbare_pornita", sir(68, 77))

    def test_t07_planul_porneste_oricum(self):
        self.respinsa({63: interv("schimba", 63)}, "oricum", sir(64, 73))

    def test_t07_in_etapa_scurta(self):
        self.respinsa({133: interv("amana", 133)}, "etapa_scurta", sir(134, 143))

    def test_t07_plafonul_de_verde(self):
        prima, a_doua = interv("amana", 20), interv("amana", 25)
        r = bucla(160, {20: prima, 25: a_doua})
        self.assertEqual(stari_cu(r, "respinsa"), sir(26, 35))
        self.assertEqual(campuri(ecou(r, 26, "respinsa"), "timestamp", "cod", "amanat_s"), (a_doua["timestamp"], "verde_maxim", 15))
        self.assertEqual(stari_cu(r, "interventie", timestamp=prima["timestamp"], stare="primita"), sir(21, 91))
        self.assertEqual(stari_cu(r, "interventie", timestamp=prima["timestamp"], stare="aplicata"), sir(92, 121))
        doar_prima = bucla(160, {20: prima})
        self.assertEqual((r.urme, r.intoarse), (doar_prima.urme, doar_prima.intoarse))           # respinsa n-a schimbat nimic

    def test_t07_dupa_schimba_acum_nu_se_mai_primeste_nimic(self):
        prima, a_doua, a_treia = interv("schimba", 5), interv("amana", 10), interv("schimba", 12)
        r = bucla(160, {5: prima, 10: a_doua, 12: a_treia})
        self.assertEqual(stari_cu(r, "respinsa", timestamp=a_doua["timestamp"], cod="schimbare_ceruta"), sir(11, 12))   # înlocuită de a treia
        self.assertEqual(stari_cu(r, "respinsa", timestamp=a_treia["timestamp"], cod="schimbare_ceruta"), sir(13, 22))
        self.assertEqual(stari_cu(r, "respinsa"), sir(11, 22))
        self.assertEqual(stari_cu(r, "interventie", timestamp=prima["timestamp"], stare="primita"), sir(6, 45))
        self.assertEqual(campuri(ecou(r, 46), "stare", "aplicat_t"), ("aplicata", 46))
        doar_prima = bucla(160, {5: prima})
        self.assertEqual((r.urme, r.intoarse), (doar_prima.urme, doar_prima.intoarse))

    def test_t07_in_afara_planului(self):
        # faza de pietoni adevărată (starea din tests/test_urmeaza.py, H3) și fazele 3 și 4, rămase dintr-o comandă manuală
        for faza in (2, 3, 4):
            for tip in C.TIPURI:
                c = semafor_corectat()
                ruleaza(c, 0, faza, lambda k: ajuns(k, faza))
                c.via_scurta = False
                self.assertTrue(pe(c, faza))
                self.assertFalse(c.scurta)
                del c.t.trafficlight.trimise[:]
                canal = C.Canal(CEAS0 - 5)
                iv = interv(tip, 50)
                self.assertEqual(canal.inainte(iv, c, PLAN_OBSERVAT, PLAN_CYCLE, *PLAN, 50, CEAS0 + 50), (0, False))
                self.assertEqual(canal.interventii(), (0, False))
                st = canal.stare(L.stare_urmeaza(c, PLAN_OBSERVAT, PLAN_CYCLE), c, 51, CEAS0 + 51)
                self.assertEqual(campuri(st["respinsa"], "timestamp", "cod", "citit_t"), (iv["timestamp"], "in_afara_planului", 50))
                self.assertEqual((st["interventie"], st["primeste"]), (None, True))
                self.assertEqual((st["anunt"]["amanare"], st["anunt"]["schimbare"], st["anunt"]["verde_urmator"]), ("in_afara_planului",) * 2 + (0,))
                self.assertEqual(c.t.trafficlight.trimise, [])


class TestT08UltimaDecizie(unittest.TestCase):
    """T8: marginea dintre „primită” și „prea târziu”."""

    def test_t08_ultima_decizie_dinaintea_schimbarii(self):
        r = bucla(160, {66: interv("amana", 66)})                      # decizia 66 ar fi pornit schimbarea
        self.assertEqual(campuri(ecou(r, 67), "stare", "promis_t", "plan_t", "mutat_s"), ("primita", 92, 77, 15))
        self.assertEqual(stari_cu(r, "interventie", stare="primita"), sir(67, 91))
        self.assertEqual(r.verzi[0], (92, 1))
        r = bucla(160, {67: interv("amana", 67)})                      # o secundă mai târziu, degajarea a pornit
        self.assertEqual(ecou(r, 68, "respinsa")["cod"], "schimbare_pornita")
        self.assertEqual(r.verzi[0], (77, 1))


class TestT09RegulileTimpului(unittest.TestCase):
    """T9: o singură aplicare pe timestamp, intervențiile dinaintea pornirii, vârsta de 10 s și cele din viitor."""

    def primita(self, r, timestamp: float, citit_t: int) -> None:
        self.assertEqual(campuri(ecou(r, citit_t + 1), "timestamp", "stare", "citit_t", "promis_t"), (timestamp, "primita", citit_t, 92))
        self.assertEqual(r.verzi[0], (92, 1))

    def test_t09_o_singura_aplicare(self):
        r = bucla(130, {20: interv("amana", 20)})                      # același fișier, recitit încă 109 secunde
        self.assertEqual({st["anunt"]["amanat_s"] for st in r.stari.values()}, {0, 15})
        self.assertEqual(r.verzi, [(92, 1)])
        self.assertEqual(len({e["timestamp"] for st in r.stari.values() for e in (st["interventie"], st["respinsa"]) if e}), 1)
        # un timestamp mai vechi decât ultimul luat în seamă nu se aplică și nu are ecou
        cu_veche = bucla(130, {20: interv("amana", 20), 25: {"tip": "amana", "timestamp": CEAS0 + 18.6}})
        self.assertEqual((cu_veche.stari, cu_veche.urme), (r.stari, r.urme))

    def test_t09_scrisa_inaintea_pornirii(self):
        # canalul a pornit la CEAS0 − 5: ce are timestamp-ul de până atunci era în fișier la pornirea geamănului
        r = bucla(130, {0: {"tip": "amana", "timestamp": CEAS0 - 6.0}})
        self.assertEqual((ecouri(r), set(r.intoarse), r.verzi), ([], {(0, False)}, [(77, 1)]))
        r = bucla(130, {0: {"tip": "amana", "timestamp": CEAS0 - 5.0}})                # chiar la ceasul pornirii: tot de dinainte
        self.assertEqual((ecouri(r), r.verzi), ([], [(77, 1)]))
        r = bucla(130, {0: {"tip": "amana", "timestamp": CEAS0 - 4.0}})                # după pornire, citită la 4 s: primită
        self.primita(r, CEAS0 - 4.0, 0)

    def test_t09_varsta_de_10_secunde(self):
        r = bucla(130, {30: {"tip": "amana", "timestamp": CEAS0 + 20.0}})              # exact 10,0 s la citire
        self.primita(r, CEAS0 + 20.0, 30)
        r = bucla(130, {30: {"tip": "amana", "timestamp": CEAS0 + 19.5}})              # 10,5 s
        self.assertEqual(stari_cu(r, "respinsa", cod="prea_veche", timestamp=CEAS0 + 19.5), sir(31, 40))
        self.assertEqual((stari_cu(r, "interventie"), set(r.intoarse), r.verzi), ([], {(0, False)}, [(77, 1)]))
        self.assertEqual(C.VARSTA_MAX_S, 10)

    def test_t09_din_viitor(self):
        for inainte_s in (0.5, 1.0):                                    # cu cel mult 1,0 s înaintea ceasului geamănului: judecată normal
            r = bucla(130, {20: {"tip": "amana", "timestamp": CEAS0 + 20 + inainte_s}})
            self.primita(r, CEAS0 + 20 + inainte_s, 20)
        r = bucla(130, {20: {"tip": "amana", "timestamp": CEAS0 + 21.5}})              # cu 1,5 s: niciodată, nici când ceasul o ajunge
        self.assertEqual((ecouri(r), set(r.intoarse), r.verzi), ([], {(0, False)}, [(77, 1)]))
        self.assertEqual(r.canal.sarit_ts, CEAS0 + 21.5)
        buna = interv("amana", 40)                                      # pragul nu s-a stricat: una bună, de după, e primită
        r = bucla(130, {20: {"tip": "amana", "timestamp": CEAS0 + 21.5}, 40: buna})
        self.primita(r, buna["timestamp"], 40)
        self.assertEqual(C.TOLERANTA_CEAS_S, 1.0)

    def test_t09_ceasul_pornirii_care_nu_e_numar_inchide_canalul(self):
        for pornit_la in (None, "ieri", float("nan"), float("inf"), [1]):
            r = bucla(60, {10: interv("amana", 10)}, canal=C.Canal(pornit_la))
            self.assertEqual((ecouri(r), set(r.intoarse)), ([], {(0, False)}), pornit_la)


class TestT10DoarPlanulObservat(unittest.TestCase):
    """T10 (H1): intervențiile se primesc doar cât conduce „Planul observat”."""

    def test_t10_in_alt_mod_interventia_e_respinsa(self):
        iv = interv("amana", 10)
        for mod, cu_anunt in ((FIX, True), (MANUAL, False), (("ai", None), False), (("max_pressure", None), False),
                              (("program", "plan_60_40"), True), (("program", "ai_e15"), False)):
            r = bucla(60, {10: iv}, mod=mod)
            self.assertEqual(stari_cu(r, "respinsa"), sir(11, 20), mod)
            self.assertEqual(campuri(ecou(r, 11, "respinsa"), "timestamp", "tip", "stare", "cod", "citit_t", "amanat_s"),
                             (iv["timestamp"], "amana", "respinsa", "alt_mod", 10, 0), mod)
            self.assertEqual(stari_cu(r, "interventie"), [], mod)
            self.assertEqual({st["primeste"] for st in r.stari.values()}, {False}, mod)
            self.assertEqual(set(r.intoarse), {(0, False)}, mod)
            self.assertEqual(r.canal.interventii(), (0, False), mod)
            self.assertEqual({st["anunt"] is not None for st in r.stari.values()}, {cu_anunt}, mod)
            fara = bucla(60, mod=mod)                                   # semaforul merge exact ca fără intervenție
            self.assertEqual(r.urme, fara.urme, mod)
        # sub un plan fix, anunțul rămâne publicat, dar spune că aici nu se primește nimic
        a = bucla(60, {10: iv}, mod=FIX).stari[11]["anunt"]
        self.assertEqual(a, {"verde_urmator": 1, "pana_la_pornire_s": 25, "pana_la_verde_s": 35, "amanat_s": 0, "devreme": False,
                             "amanare": "alt_mod", "schimbare": "alt_mod", "daca_amana_s": None, "daca_schimba_s": None})
        self.assertEqual(C.PRIMESTE, ("program", "plan_observat"))

    def test_t10_anuntul_primit_nu_se_schimba_pe_loc(self):
        c = semafor_corectat()
        canal = C.Canal(CEAS0 - 5)
        canal.inainte(None, c, PLAN_REFERINTA, PLAN_CYCLE, "fix", None, 0, CEAS0)
        a = L.stare_urmeaza(c, PLAN_REFERINTA, PLAN_CYCLE)
        copia = dict(a)
        st = canal.stare(a, c, 1, CEAS0 + 1)
        self.assertEqual(a, copia)
        self.assertEqual((a["amanare"], st["anunt"]["amanare"]), ("ok", "alt_mod"))
        self.assertIsNot(st["anunt"], a)


class TestT11SchimbareaDeMod(unittest.TestCase):
    """T11 (H2): la orice schimbare de mod, intervențiile se șterg, iar cea primită, aflată în curs, e depășită."""

    def test_t11a_amanarea_cade_la_trecerea_prin_comanda_manuala(self):
        iv = interv("amana", 20)
        r = bucla(140, {20: iv}, mod=mod_pe_secunde((30, PLAN), (35, MANUAL), PLAN), faza=0)
        self.assertEqual(stari_cu(r, "interventie", stare="primita"), sir(21, 30))
        self.assertEqual(stari_cu(r, "interventie", stare="depasita", cod="mod_schimbat", mod_nou="manual"), sir(31, 40))
        self.assertEqual(stari_cu(r, "interventie"), sir(21, 40))
        self.assertEqual(campuri(ecou(r, 31), "timestamp", "promis_t", "plan_t", "aplicat_t", "fata_de_plan_s"), (iv["timestamp"], 92, 77, None, None))
        self.assertEqual((r.stari[33]["anunt"], r.stari[33]["primeste"]), (None, False))
        a = r.stari[36]["anunt"]                                        # înapoi pe plan: fără amânare, iar butoanele sunt iar libere
        self.assertEqual((a["amanat_s"], a["pana_la_verde_s"], a["amanare"], r.stari[36]["primeste"]), (0, 41, "ok", True))
        self.assertEqual(r.intoarse[29:36], [(15, False)] + [(0, False)] * 6)
        self.assertEqual(r.verzi, [(77, 1), (138, 0)])                 # verdele Daciei vine după plan, la 77, nu la 92
        self.assertEqual(r.urme, urma_planului(140, PLAN_OBSERVAT))    # comanda manuală a ținut faza 0, deci urma e a planului simplu

    def test_t11b_schimba_acum_cade_la_trecerea_prin_planul_de_referinta(self):
        r = bucla(140, {5: interv("schimba", 5)}, mod=mod_pe_secunde((10, PLAN), (12, FIX), PLAN))
        self.assertEqual(stari_cu(r, "interventie", stare="primita"), sir(6, 10))
        self.assertEqual(stari_cu(r, "interventie", stare="depasita", cod="mod_schimbat", mod_nou="fix"), sir(11, 20))
        self.assertEqual(stari_cu(r, "interventie"), sir(6, 20))
        a = r.stari[13]["anunt"]
        self.assertEqual((a["devreme"], a["pana_la_verde_s"], a["schimbare"]), (False, 64, "ok"))
        self.assertEqual(r.intoarse[5:13], [(0, True)] * 5 + [(0, False)] * 3)
        self.assertEqual(r.verzi, [(77, 1), (138, 0)])

    def test_t11c_modul_se_schimba_dupa_ce_schimbarea_de_faza_a_pornit(self):
        r = bucla(140, {40: interv("schimba", 40)}, mod=mod_pe_secunde((48, PLAN), MANUAL), faza=1)
        self.assertEqual(stari_cu(r, "interventie", stare="primita"), sir(41, 48))
        self.assertEqual(stari_cu(r, "interventie", stare="depasita", cod="mod_schimbat", mod_nou="manual"), sir(49, 58))
        self.assertEqual(stari_cu(r, "interventie", stare="aplicata"), [])       # deși verdele vine la secunda promisă
        self.assertEqual(r.verzi[0], (51, 1))
        self.assertIsNone(ecou(r, 51)["aplicat_t"])

    def test_t11d_o_interventie_aplicata_ramane_aplicata(self):
        r = bucla(140, {40: interv("schimba", 40)}, mod=mod_pe_secunde((60, PLAN), MANUAL), faza=1)
        self.assertEqual(stari_cu(r, "interventie", stare="aplicata"), sir(51, 80))
        self.assertEqual(stari_cu(r, "interventie", stare="depasita"), [])
        self.assertEqual(ecou(r, 80), ecou(r, 51))
        self.assertEqual({r.stari[t]["primeste"] for t in sir(61, 80)}, {False})

    def test_t11_interventiile_se_sterg_si_fara_ecou_de_urmarit(self):
        # canalul golit de mână de ecou, dar cu amânarea în vigoare: schimbarea de mod tot o șterge
        r = bucla(25, {20: interv("amana", 20)})
        self.assertEqual(r.canal.interventii(), (15, False))
        r.canal._interventie = None
        self.assertEqual(r.canal.inainte(None, r.ctrl, None, PLAN_CYCLE, "manual", None, 25, CEAS0 + 25), (0, False))
        self.assertEqual(r.canal.inainte(None, r.ctrl, PLAN_OBSERVAT, PLAN_CYCLE, *PLAN, 26, CEAS0 + 26), (0, False))
        self.assertEqual((r.canal.iv.amanat_s, r.canal.iv.devreme), (0, False))


class TestT12ComandaSiInterventia(unittest.TestCase):
    """T12: comanda de la M3 și o intervenție în aceeași secundă: întâietate are comanda, care dă modul secundei."""

    def test_t12_intoarcerea_la_plan_si_interventia(self):
        # comanda manuală cu faza 0 până la secunda 29 (semaforul rămâne pe faza 0), „Planul observat” de la 30
        iv = interv("amana", 30)
        r = bucla(140, {30: iv}, mod=mod_pe_secunde((30, MANUAL), PLAN), faza=0)
        self.assertEqual(campuri(ecou(r, 31), "timestamp", "stare", "citit_t", "promis_t", "plan_t"), (iv["timestamp"], "primita", 30, 92, 77))
        self.assertEqual(stari_cu(r, "interventie", stare="aplicata"), sir(92, 121))
        self.assertEqual({r.stari[t]["primeste"] for t in sir(1, 30)}, {False})
        self.assertEqual(r.verzi, [(92, 1)])

    def test_t12_comanda_manuala_si_interventia(self):
        iv = interv("amana", 30)
        r = bucla(140, {30: iv}, mod=mod_pe_secunde((30, PLAN), MANUAL), faza=0)
        self.assertEqual(stari_cu(r, "respinsa", cod="alt_mod", timestamp=iv["timestamp"]), sir(31, 40))
        self.assertEqual((stari_cu(r, "interventie"), set(r.intoarse)), ([], {(0, False)}))
        fara = bucla(140, mod=mod_pe_secunde((30, PLAN), MANUAL), faza=0)
        self.assertEqual(r.urme, fara.urme)


class TestT13DouaLocuri(unittest.TestCase):
    """T13: cele două locuri de ecou nu se calcă, iar duratele sunt cele din constante."""

    def test_t13_o_respingere_nu_atinge_primita_si_invers(self):
        prima, respinsa = interv("amana", 20), interv("amana", 25)
        r = bucla(140, {20: prima, 25: respinsa})
        for t in sir(26, 35):
            self.assertEqual((ecou(r, t)["timestamp"], ecou(r, t, "respinsa")["timestamp"]), (prima["timestamp"], respinsa["timestamp"]))
        # iar o primită nouă nu șterge respingerea aflată încă în stare
        veche, primita = {"tip": "amana", "timestamp": CEAS0 + 2.5}, interv("amana", 18)
        r = bucla(60, {13: veche, 18: primita})                        # prea veche la 13 (10,5 s), apoi una bună la 18
        self.assertEqual(stari_cu(r, "respinsa", cod="prea_veche", timestamp=veche["timestamp"]), sir(14, 23))
        self.assertEqual(stari_cu(r, "interventie", stare="primita", timestamp=primita["timestamp"]), sir(19, 60))

    def test_t13_o_primita_noua_inlocuieste_ecoul_aplicat(self):
        prima, a_doua = interv("amana", 20), interv("amana", 100)
        r = bucla(260, {20: prima, 100: a_doua})
        self.assertEqual(stari_cu(r, "interventie", timestamp=prima["timestamp"], stare="aplicata"), sir(92, 100))     # tăiat de cea nouă
        self.assertEqual(campuri(ecou(r, 101), "timestamp", "stare", "verde", "promis_t", "plan_t", "inlocuieste"),
                         (a_doua["timestamp"], "primita", 0, 168, 153, None))     # nu „înlocuiește” nimic: cea veche era deja aplicată
        self.assertEqual(stari_cu(r, "interventie", timestamp=a_doua["timestamp"], stare="aplicata"), sir(168, 197))
        self.assertEqual(ecou(r, 168)["fata_de_plan_s"], 15)

    def test_t13_fiecare_interventie_apare_in_starea_urmatoare_si_duratele(self):
        fisier = {20: interv("amana", 20), 25: interv("amana", 25), 205: interv("schimba", 205), 300: interv("schimba", 300)}
        r = bucla(420, fisier)
        for t, iv in fisier.items():
            gasite = [loc for loc in ("interventie", "respinsa") if r.stari[t + 1][loc] is not None and r.stari[t + 1][loc]["timestamp"] == iv["timestamp"]]
            self.assertEqual(len(gasite), 1, t)
            self.assertEqual(r.stari[t + 1][gasite[0]]["citit_t"], t)
            for loc in ("interventie", "respinsa"):                    # iar în starea dinaintea deciziei încă nu e
                self.assertFalse(r.stari[t][loc] is not None and r.stari[t][loc]["timestamp"] == iv["timestamp"])
        self.assertEqual((C.ECOU_RESPINS_S, C.ECOU_APLICAT_S, C.ECOU_DEPASIT_S), (10, 30, 10))
        self.assertEqual(len(stari_cu(r, "respinsa", timestamp=fisier[25]["timestamp"])), C.ECOU_RESPINS_S)
        self.assertEqual(len(stari_cu(r, "interventie", timestamp=fisier[20]["timestamp"], stare="aplicata")), C.ECOU_APLICAT_S)
        depasita = bucla(140, {20: interv("amana", 20)}, mod=mod_pe_secunde((30, PLAN), MANUAL))
        self.assertEqual(len(stari_cu(depasita, "interventie", stare="depasita")), C.ECOU_DEPASIT_S)

    def test_t13_duratele_se_numara_in_secunde_simulate(self):
        # hotărârea de la obiecția S7: ecoul expiră după `timp_sim`, nu după ceas (aceeași durată la orice viteză a simulării)
        c = semafor_corectat()
        canal = C.Canal(CEAS0 - 5)
        canal.inainte({"tip": "amana", "timestamp": CEAS0 + 4.0}, c, PLAN_OBSERVAT, PLAN_CYCLE, *PLAN, 0, CEAS0 + 30)          # prea veche
        vazut = [t for t in range(1, 15) if canal.stare(None, c, t, CEAS0 + 30 + t / 100)["respinsa"] is not None]
        self.assertEqual(vazut, sir(1, 10))


class _CtrlCuIntrerupere:
    @property
    def stage(self):
        raise KeyboardInterrupt


class TestT14NuArunca(unittest.TestCase):
    """T14: nimic din canal nu aruncă și nimic din el nu atinge semaforul; la o greșeală, canalul se șterge și planul merge simplu."""

    def test_t14_greseala_in_judecare_are_ecou_si_nu_se_rejudeca(self):
        # (i), din obiecția S1: secunda și ceasul sunt bune, dar controlerul nu e unul (judecarea aruncă)
        canal = C.Canal(CEAS0 - 5)
        iv = interv("amana", 5)
        stricat = object()
        self.assertEqual(canal.inainte(iv, stricat, PLAN_OBSERVAT, PLAN_CYCLE, *PLAN, 5, CEAS0 + 5), (0, False))
        self.assertEqual(canal.interventii(), (0, False))
        st = canal.stare(None, stricat, 6, CEAS0 + 6)
        self.assertEqual(st, {"anunt": None, "primeste": False, "interventie": None,
                              "respinsa": {"timestamp": iv["timestamp"], "tip": "amana", "stare": "respinsa", "cod": "eroare",
                                           "citit_la": CEAS0 + 5, "citit_t": 5, "verde": None, "promis_t": None, "plan_t": None,
                                           "mutat_s": None, "amanat_s": 0, "inlocuieste": None, "aplicat_t": None, "aplicat_la": None,
                                           "fata_de_plan_s": None, "mod_nou": None}})
        self.assertEqual(canal.ultim_ts, iv["timestamp"])              # pragul a rămas mutat: aceeași intervenție nu se judecă iar
        vazute = []
        for t in range(6, 26):                                         # încă 20 de secunde cu același fișier, pe un controler bun
            c = semafor_corectat()
            self.assertEqual(canal.inainte(iv, c, PLAN_OBSERVAT, PLAN_CYCLE, *PLAN, t, CEAS0 + t), (0, False))
            self.assertEqual(canal.interventii(), (0, False))
            st = canal.stare(L.stare_urmeaza(c, PLAN_OBSERVAT, PLAN_CYCLE), c, t + 1, CEAS0 + t + 1)
            self.assertIsNone(st["interventie"])
            self.assertEqual((st["primeste"], st["anunt"]["amanat_s"], st["anunt"]["devreme"]), (True, 0, False))
            if st["respinsa"] is not None:
                self.assertEqual(campuri(st["respinsa"], "cod", "citit_t"), ("eroare", 5))     # doar ecoul vechi, niciunul nou
                vazute.append(t + 1)
        self.assertEqual(vazute, sir(7, 15))                           # ecoul greșelii ține tot 10 stări: 6–15

    def test_t14_greseala_sterge_si_interventia_in_curs(self):
        r = bucla(25, {20: interv("amana", 20)})
        self.assertEqual(r.canal.interventii(), (15, False))
        a_doua = interv("schimba", 25)
        self.assertEqual(r.canal.inainte(a_doua, object(), PLAN_OBSERVAT, PLAN_CYCLE, *PLAN, 25, CEAS0 + 25), (0, False))
        self.assertEqual((r.canal.iv.amanat_s, r.canal.iv.devreme, r.canal.interventii()), (0, False, (0, False)))
        st = r.canal.stare(L.stare_urmeaza(r.ctrl, PLAN_OBSERVAT, PLAN_CYCLE), r.ctrl, 26, CEAS0 + 26)
        self.assertEqual((st["interventie"], st["respinsa"]["cod"], st["respinsa"]["timestamp"]), (None, "eroare", a_doua["timestamp"]))
        # secunda următoare, pe controlerul bun: planul merge simplu, iar butoanele sunt iar libere
        self.assertEqual(r.canal.inainte(a_doua, r.ctrl, PLAN_OBSERVAT, PLAN_CYCLE, *PLAN, 26, CEAS0 + 26), (0, False))
        st = r.canal.stare(L.stare_urmeaza(r.ctrl, PLAN_OBSERVAT, PLAN_CYCLE), r.ctrl, 27, CEAS0 + 27)
        self.assertEqual((st["primeste"], st["anunt"]["amanat_s"], st["anunt"]["amanare"]), (True, 0, "ok"))

    def test_t14_argumente_stricate(self):
        # (ii): secunda, ceasul, duratele ori controlerul nu sunt ce trebuie: nicio excepție, planul merge simplu
        bune = [interv("amana", 5), interv("schimba", 5)]
        c = semafor_corectat()
        variante = [dict(ctrl=object(), durate="xx", plan_cycle=None, t="a", acum=None),
                    dict(ctrl=None, durate=PLAN_OBSERVAT, plan_cycle=PLAN_CYCLE, t=5, acum=None),
                    dict(ctrl=c, durate=PLAN_OBSERVAT, plan_cycle=PLAN_CYCLE, t="a", acum=CEAS0 + 5),
                    dict(ctrl=c, durate=PLAN_OBSERVAT, plan_cycle=PLAN_CYCLE, t=None, acum=CEAS0 + 5),
                    dict(ctrl=c, durate="xx", plan_cycle=PLAN_CYCLE, t=5, acum=CEAS0 + 5),
                    dict(ctrl=c, durate=PLAN_OBSERVAT, plan_cycle=None, t=5, acum=CEAS0 + 5),
                    dict(ctrl=c, durate=PLAN_OBSERVAT, plan_cycle=PLAN_CYCLE, t=5, acum="acum"),
                    dict(ctrl=c, durate=PLAN_OBSERVAT, plan_cycle=PLAN_CYCLE, t=5, acum=float("nan")),
                    dict(ctrl=c, durate=PLAN_OBSERVAT, plan_cycle=PLAN_CYCLE, t=5, acum=float("inf")),
                    dict(ctrl=c, durate=(72, 48), plan_cycle=PLAN_CYCLE, t=5, acum=CEAS0 + 5),
                    dict(ctrl=c, durate=PLAN_OBSERVAT, plan_cycle=PLAN_CYCLE, t=True, acum=CEAS0 + 5)]
        incercate = 0
        for v in variante:
            for citita in [*bune, *NEVALIDE]:
                for mod, sub in (PLAN, MANUAL, (None, None), ([1], {2: 3})):
                    canal = C.Canal(CEAS0 - 5)
                    intors = canal.inainte(citita, v["ctrl"], v["durate"], v["plan_cycle"], mod, sub, v["t"], v["acum"])
                    self.assertEqual(intors, (0, False), (v, citita, mod))
                    self.assertIsNone(canal.dupa_decizie(v["ctrl"]))
                    self.assertEqual(canal.interventii(), (0, False))
                    for anunt in (None, 7, "anunț", {"verde_urmator": object()}, {"pana_la_verde_s": float("nan")}):
                        st = canal.stare(anunt, v["ctrl"], v["t"], v["acum"])
                        self.assertEqual(tuple(st), C.CHEI_STARE)
                        json.dumps(st, allow_nan=False)
                        self.assertIsNone(st["interventie"])
                        if anunt is not None:
                            self.assertEqual(st, GOALA, (v, anunt))
                    self.assertEqual(canal.interventii(), (0, False))
                    incercate += 1
        self.assertEqual(incercate, 11 * 22 * 4)
        self.assertEqual({k: v for k, v in vars(c).items() if k != "t"}, {k: v for k, v in vars(semafor_corectat()).items() if k != "t"})
        # cu secunda ori cu ceasul stricate, ecoul greșelii nu se poate face: nu există, iar canalul tot nu aruncă
        canal = C.Canal(CEAS0 - 5)
        self.assertEqual(canal.inainte(bune[0], object(), "xx", None, *PLAN, "a", None), (0, False))
        self.assertEqual(canal.stare(7, object(), "a", None), GOALA)
        canal = C.Canal(CEAS0 - 5)
        self.assertEqual(canal.inainte(bune[0], object(), PLAN_OBSERVAT, PLAN_CYCLE, *PLAN, "a", CEAS0 + 5), (0, False))
        self.assertEqual((canal._respinsa, canal._interventie, canal.ultim_ts), (None, None, bune[0]["timestamp"]))
        self.assertEqual(canal.stare(None, object(), 6, CEAS0 + 6), GOALA)

    def test_t14_greseala_in_stare_sterge_canalul(self):
        r = bucla(25, {20: interv("amana", 20)})
        self.assertEqual(r.canal.interventii(), (15, False))
        self.assertEqual(r.canal.stare(L.stare_urmeaza(r.ctrl, PLAN_OBSERVAT, PLAN_CYCLE), object(), 26, CEAS0 + 26), GOALA)   # controlerul nu e unul
        self.assertEqual((r.canal.interventii(), r.canal._interventie), ((0, False), None))
        r = bucla(25, {20: interv("amana", 20)})
        self.assertEqual(r.canal.stare(7, r.ctrl, 26, CEAS0 + 26), GOALA)                    # anunțul nu e un obiect
        self.assertEqual(r.canal.interventii(), (0, False))
        r = bucla(25, {20: interv("amana", 20)})
        r.canal.dupa_decizie(object())
        self.assertEqual(r.canal.interventii(), (0, False))

    def test_t14_intreruperea_de_la_tastatura_trece_mai_departe(self):
        canal = C.Canal(CEAS0 - 5)
        with self.assertRaises(KeyboardInterrupt):                     # bucla geamănului o prinde: așa se oprește curat
            canal.dupa_decizie(_CtrlCuIntrerupere())

    def test_t14_canalul_nu_atinge_semaforul(self):
        # 300 s cu intervenții primite și respinse: `inainte`, `dupa_decizie`, `interventii` și `stare` nu schimbă controlerul și nu trimit nimic
        fisier = {20: interv("amana", 20), 25: interv("amana", 25), 100: interv("schimba", 100), 150: interv("schimba", 150),
                  205: interv("amana", 205), 230: interv("schimba", 230)}
        c = semafor_corectat()
        del c.t.trafficlight.trimise[:]
        canal, continut, coduri = C.Canal(CEAS0 - 5), None, []

        def neatins(f, *a):
            inainte, traci = copy.deepcopy({k: v for k, v in vars(c).items() if k != "t"}), c.t
            rezultat = f(*a)
            self.assertEqual({k: v for k, v in vars(c).items() if k != "t"}, inainte)
            self.assertIs(c.t, traci)
            self.assertEqual(c.t.trafficlight.trimise, [])
            return rezultat

        for t in range(300):
            c.via_scurta = False
            continut = fisier.get(t, continut)
            intors = neatins(canal.inainte, continut, c, PLAN_OBSERVAT, PLAN_CYCLE, *PLAN, t, CEAS0 + t)
            U.pas_plan(c, PLAN_OBSERVAT, PLAN_CYCLE, *intors)
            del c.t.trafficlight.trimise[:]
            neatins(canal.dupa_decizie, c)
            c.tick()
            del c.t.trafficlight.trimise[:]
            anunt = L.stare_urmeaza(c, PLAN_OBSERVAT, PLAN_CYCLE, *neatins(canal.interventii))
            st = neatins(canal.stare, anunt, c, t + 1, CEAS0 + t + 1)
            for loc in ("interventie", "respinsa"):
                if st[loc] is not None and st[loc]["citit_t"] == t:
                    coduri.append((t, st[loc]["tip"], st[loc]["cod"]))
        self.assertEqual(coduri, self.CODURI)
        self.assertGreater(c.switches, 5)

    # găsite pe controlerul real: două amânări și două „Schimbă acum” primite, o amânare peste plafon, una după pornirea schimbării
    CODURI = [(20, "amana", "ok"), (25, "amana", "verde_maxim"), (100, "schimba", "ok"), (150, "schimba", "ok"), (205, "amana", "ok"),
              (230, "schimba", "schimbare_pornita")]


class TestT15OperatorulLaIntamplare(unittest.TestCase):
    """T15: un operator care apasă la întâmplare, prin canal."""

    SECUNDE, P = 20000, 0.04

    def apasari(self, samanta: int) -> dict:
        rnd, fisier = random.Random(samanta), {}
        for t in range(self.SECUNDE):
            x = rnd.random()
            if x < self.P:
                fisier[t] = interv("amana" if x < self.P / 2 else "schimba", t)
        return fisier

    def test_t15a_canalul_nu_adauga_nimic_peste_interventii(self):
        """Aceleași apăsări, date direct lui `U.Interventii` pe un controler-pereche: aceeași urmă și aceleași coduri."""
        numarate = []
        for samanta in (71, 72):
            fisier = self.apasari(samanta)
            r = bucla(self.SECUNDE, fisier)
            c, iv, coduri = semafor_corectat(), U.Interventii(), {}
            del c.t.trafficlight.trimise[:]
            for t in range(self.SECUNDE):
                c.via_scurta = False
                if t in fisier:
                    coduri[t] = iv.tine(c, PLAN_OBSERVAT, PLAN_CYCLE) if fisier[t]["tip"] == "amana" else iv.schimba(c, PLAN_OBSERVAT, PLAN_CYCLE)
                U.pas_plan(c, PLAN_OBSERVAT, PLAN_CYCLE, iv.amanat_s, iv.devreme)
                iv.dupa_decizie(c)
                c.tick()
                if urma(c) != r.urme[t]:
                    self.fail(f"urma diferă la secunda {t + 1} (sămânța {samanta})")
            primite = 0
            for t, x in fisier.items():
                st = r.stari[t + 1]
                if coduri[t] == "ok":
                    self.assertEqual(campuri(st["interventie"], "timestamp", "stare", "cod", "citit_t"), (x["timestamp"], "primita", "ok", t), (samanta, t))
                    primite += 1
                else:
                    self.assertEqual(campuri(st["respinsa"], "timestamp", "cod", "citit_t"), (x["timestamp"], coduri[t], t), (samanta, t))
            numarate.append((len(fisier), primite))
        self.assertEqual(numarate, [(752, 432), (813, 447)])

    def test_t15b_cu_schimbari_de_mod_nicio_secunda_ratata(self):
        """Cu schimbări de mod la întâmplare: zero `secunda_ratata`, zero `eroare`, iar fiecare intervenție are ecou în starea următoare."""
        moduri = (PLAN, PLAN, PLAN, MANUAL, FIX, ("max_pressure", None))
        capete, scrise, schimbari = Counter(), 0, 0
        for samanta in (61, 62, 63):
            fisier = self.apasari(samanta)
            rnd, mod, pe_secunde = random.Random(1000 + samanta), PLAN, []
            for t in range(self.SECUNDE):
                if rnd.random() < 0.004:
                    mod = rnd.choice(moduri)
                pe_secunde.append(mod)
            schimbari += sum(pe_secunde[t] != pe_secunde[t - 1] for t in range(1, self.SECUNDE))
            r = bucla(self.SECUNDE, fisier, mod=pe_secunde.__getitem__, faza=lambda t: (t // 37) % 5)
            for t in range(self.SECUNDE):
                st = r.stari[t + 1]
                self.assertEqual(st["primeste"], pe_secunde[t] == PLAN, (samanta, t))
                if not st["primeste"]:
                    self.assertEqual(r.intoarse[t], (0, False), (samanta, t))
                for loc in ("interventie", "respinsa"):
                    if st[loc] is not None:
                        self.assertNotIn(st[loc]["cod"], ("secunda_ratata", "eroare"), (samanta, t))
            for t, x in fisier.items():                                # fiecare intervenție scrisă are ecou în starea următoare
                st = r.stari[t + 1]
                gasite = [loc for loc in ("interventie", "respinsa") if st[loc] is not None and st[loc]["timestamp"] == x["timestamp"]]
                self.assertEqual(len(gasite), 1, (samanta, t))
                self.assertEqual(st[gasite[0]]["citit_t"], t)
                if gasite == ["respinsa"]:
                    capete[("respinsa", st["respinsa"]["cod"])] += 1
                else:                                                   # urmărită până la capăt: aplicată, depășită ori înlocuită cât era primită
                    ultima = st["interventie"]
                    for u in range(t + 2, min(t + 400, self.SECUNDE) + 1):
                        e = r.stari[u]["interventie"]
                        if e is None or e["timestamp"] != x["timestamp"]:
                            break
                        ultima = e
                    capete[(ultima["stare"], x["tip"])] += 1
            scrise += len(fisier)
        self.assertEqual(scrise, sum(capete.values()))
        aplicate = tuple(capete[("aplicata", tip)] for tip in C.TIPURI)
        depasite = sum(n for (stare, _), n in capete.items() if stare == "depasita")
        self.assertGreaterEqual(min(aplicate), 50, capete)
        self.assertGreaterEqual(depasite, 10, capete)
        self.assertGreaterEqual(capete[("respinsa", "alt_mod")], 100, capete)
        # numărătoarea acestei plimbări (semințele 61–63, cu modurile de mai sus), ca o schimbare a regulilor să se vadă
        self.assertEqual((scrise, schimbari, aplicate, depasite, capete[("respinsa", "alt_mod")]), self.NUMARATOARE, capete)

    # (intervenții scrise, schimbări de mod, aplicate: „amana” și „schimba”, depășite, respinse cu alt_mod)
    NUMARATOARE = (2374, 159, (78, 398), 32, 1021)


class TestT28PlasaSecundeiRatate(unittest.TestCase):
    """T28: plasa `secunda_ratata` (§ 4.7). Pe datele buclei nu se ajunge la ea (T15 cere zero cazuri), deci aici ecoul
    intervenției primite e mutat de mână, după judecare: secunda ori faza promisă nu mai sunt cele adevărate, iar canalul
    trebuie să spună „depășită”, nu „aplicată”. Semaforul nu află nimic: verdele Daciei vine tot în starea 92."""

    def cu_ecoul_mutat(self, secunde: int = 140, a_doua: dict | None = None, **mutat):
        canal, iv = C.Canal(CEAS0 - 5), interv("amana", 20)

        def citeste(t: int):
            if t == 21:                          # intervenția a fost judecată la decizia secundei 20: verdele fazei 1, promis în starea 92
                e = canal._interventie
                assert (e["stare"], e["promis_t"], e["verde"]) == ("primita", 92, 1), e
                e.update(mutat)
            if a_doua is not None and t >= 160:
                return a_doua
            return iv if t >= 20 else None

        # fără `verifica_starea`: ea cere tocmai ca ecoul primit să spună secunda și faza din anunț
        return bucla(secunde, citeste=citeste, canal=canal, verifica=False)

    def depasita(self, r, de_la: int, promis_t: int, verde: int) -> None:
        self.assertEqual(stari_cu(r, "interventie", stare="primita"), sir(21, de_la - 1))
        self.assertEqual(stari_cu(r, "interventie", stare="depasita", cod="secunda_ratata"), sir(de_la, de_la + C.ECOU_DEPASIT_S - 1))
        self.assertEqual(stari_cu(r, "interventie", stare="aplicata"), [])
        self.assertIsNone(r.stari[de_la + C.ECOU_DEPASIT_S]["interventie"])
        self.assertEqual(campuri(ecou(r, de_la), "tip", "promis_t", "verde", "plan_t", "aplicat_t", "aplicat_la", "fata_de_plan_s", "mod_nou"),
                         ("amana", promis_t, verde, 77, None, None, None, None))
        self.assertEqual(stari_cu(r, "respinsa"), [])
        self.assertEqual(r.verzi[0], (92, 1))                            # pe semafor, verdele a venit când l-a adus planul amânat

    def test_t28_verdele_vine_inaintea_secundei_promise(self):
        self.depasita(self.cu_ecoul_mutat(promis_t=97), 92, 97, 1)       # depășită în starea verdelui, nu „aplicată” cu 5 s mai devreme

    def test_t28_verdele_nu_vine_la_secunda_promisa(self):
        self.depasita(self.cu_ecoul_mutat(promis_t=87), 87, 87, 1)       # depășită chiar în starea promisă: verdele nu e acolo

    def test_t28_la_secunda_promisa_vine_alt_verde(self):
        self.depasita(self.cu_ecoul_mutat(verde=0), 92, 92, 0)

    def test_t28_plasa_nu_atinge_semaforul_iar_canalul_primeste_mai_departe(self):
        a_doua = interv("amana", 160)                               # pe verdele fazei 0, venit în starea 153
        r = self.cu_ecoul_mutat(290, a_doua, promis_t=97)
        fara_mutare = bucla(290, {20: interv("amana", 20), 160: a_doua})
        self.assertEqual((r.urme, r.intoarse, r.verzi), (fara_mutare.urme, fara_mutare.intoarse, fara_mutare.verzi))
        self.assertEqual(campuri(ecou(r, 161), "timestamp", "stare", "cod", "citit_t"), (a_doua["timestamp"], "primita", "ok", 160))
        self.assertEqual(r.stari[161], fara_mutare.stari[161])           # după plasă, starea e din nou cea a unei rulări curate
        self.assertEqual(stari_cu(r, "interventie", timestamp=a_doua["timestamp"], stare="aplicata"),
                         stari_cu(fara_mutare, "interventie", timestamp=a_doua["timestamp"], stare="aplicata"))
        self.assertEqual(len(stari_cu(r, "interventie", timestamp=a_doua["timestamp"], stare="aplicata")), C.ECOU_APLICAT_S)


if __name__ == "__main__":
    unittest.main()
