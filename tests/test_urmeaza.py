"""„Ce urmează” (src/romana/control/urmeaza.py), verificat pe controlerele reale, fără SUMO.

Adevărul e controlerul: fiecare valoare afirmată aici e citită din urma lui (`SemaforCuPietoni`, din faze.py, și
`SignalController`, din signals.py), condus secundă cu secundă ca în live_twin: decizia planului, apoi pasul de 1 s.

Rulare, din rădăcina depozitului:  set PYTHONPATH=src && python -m unittest tests.test_urmeaza
"""
import bisect
import copy
import functools
import json
import random
import unittest
from collections import Counter

from romana.bridge import live_twin as L
from romana.common import load_json
from romana.control import pasi
from romana.control import urmeaza as U
from romana.control.controllers import fixed_phase_indices
from romana.control.faze import SemaforCuPietoni, info_v2
from romana.control.signals import SignalController
from tests.test_pasi import ajuns, plimbare, ruleaza

PLAN_CYCLE = [0, 1, 2]              # ca `fixed_phase_indices()`: N–S, E–V, a treia etapă
PLAN_REFERINTA = (36, 28, 12)       # duratele planului de referință din config/network.json (`durata_fixa`)
PLAN_OBSERVAT = L.PLAN_OBSERVAT     # 72/48/3
# Găsit în urma controlerului real (TestDurate): pe geamănul corectat, planul de referință 36/28/12 dă 41 s de verde pe axa
# Magheru–Catargiu (planul cere schimbarea la 30 s, controlerul o primește la 35 s, după verdele pietonilor, apoi vin 6 s de
# degajare), 28 s pe Dacia și 16 s pe etapa pietonilor (10 s de verde minim și 6 s de degajare), cu ciclul de 100 s.
REFERINTA_PE_GEAMANUL_CORECTAT = {"verde_s": (41, 28, 16), "ciclu_s": 100}
CHEI_ANUNT = {"verde_urmator", "pana_la_pornire_s", "pana_la_verde_s", "amanat_s", "devreme", "amanare", "schimbare",
              "daca_amana_s", "daca_schimba_s"}


class SemaforMartor:
    """TraCI fals care ține minte fiecare stare primită, în ordine."""

    def __init__(self):
        self.trimise = []

    def setRedYellowGreenState(self, _id, s):
        self.trimise.append(s)

    def getControlledLanes(self, _id):
        return []

    def getControlledLinks(self, _id):
        return []


class TraciMartor:
    def __init__(self):
        self.trafficlight = SemaforMartor()


def semafor_corectat() -> SemaforCuPietoni:
    info = info_v2()
    return SemaforCuPietoni(TraciMartor(), "romana", info["green_states"], info["phase_names"], info["pietoni"])


def semafor_vechi() -> SignalController:
    info = info_v2()
    return SignalController(TraciMartor(), "romana", info["green_states"], info["phase_names"])


def copie(ctrl):
    """Același controler, din aceeași stare, cu TraCI-ul lui fals (cu lista de stări goală)."""
    c = copy.copy(ctrl)
    c.t = TraciMartor()
    return c


def fara_agent(ctrl) -> None:
    """Ca live_twin la r. 366–368: sub un plan fix, semaforul nu trece singur prin etapa scurtă."""
    if hasattr(ctrl, "via_scurta"):
        ctrl.via_scurta = False


def bloc_vechi(ctrl, efectiv, plan_green, plan_cycle, PLANURI_FIXE):
    """Rândurile 372–384 din src/romana/bridge/live_twin.py de la commitul 5913720, copiate întocmai: doar indentarea e alta,
    iar ce era în jurul lor (`ctrl`, `efectiv`, `plan_green`, `plan_cycle`, `PLANURI_FIXE`) vine ca argument."""
    durate = PLANURI_FIXE.get(efectiv) or tuple(plan_green[i] for i in plan_cycle)
    # pe geamănul corectat, o a treia etapă scurtă e fără pietoni, iar degajarea lor face parte din verde (§ 6.5)
    scurta = hasattr(ctrl, "stare_scurta") and durate[2] < ctrl.min_green
    if ctrl.current not in plan_cycle:
        ctrl.request(plan_cycle[0])
    else:
        k = plan_cycle.index(ctrl.current)
        urm = plan_cycle[(k + 1) % len(plan_cycle)]
        spre = scurta and urm == plan_cycle[2]
        # degajarea pietonilor face parte din verde doar când etapa următoare chiar închide o trecere verde
        inchide = hasattr(ctrl, "treceri") and not ctrl.scurta and any(ctrl.afisata[i] in "Gg" and ctrl._inceput(urm, spre)[i] not in "Gg" for i in ctrl.treceri)
        if ctrl.green_time >= durate[k] - (ctrl.degajare if inchide else 0):
            ctrl.request(urm, scurta=True) if spre else ctrl.request(urm)


def urma(c) -> tuple:
    """Ce se vede din controler după o secundă: stările trimise TraCI-ului fals în acea secundă și câmpurile lui."""
    trimise = tuple(c.t.trafficlight.trimise)
    del c.t.trafficlight.trimise[:]
    return (trimise, c.stage, c.stage_time, c.green_time, c.current, c.target, c.switches,
            getattr(c, "scurta", None), getattr(c, "spre_scurta", None), getattr(c, "ramas_degajare", None), getattr(c, "afisata", None))


def fel(c) -> str:
    """Felul stării, pentru a ști că stările de pornire ale martorului sunt variate."""
    if getattr(c, "ramas_degajare", None) is not None:
        return "degajare"
    if c.stage != "green":
        return c.stage
    return "scurta" if getattr(c, "scurta", False) else f"verde_{c.current}"


def stari_la_intamplare(fabrica, cate: int, samanta: int) -> list:
    """Stări ale controlerului ajunse cu plimbarea din tests/test_pasi.py (comenzi manuale, planuri, agent pe două etape)."""
    rnd = random.Random(samanta)
    ctrl, stari, urmatoarea = fabrica(), [], rnd.randint(20, 90)
    for t in plimbare(ctrl, 200 * cate, samanta):
        if t >= urmatoarea:
            stari.append(copie(ctrl))
            urmatoarea = t + rnd.randint(1, 90)
            if len(stari) == cate:
                break
    return stari


class TestMartor(unittest.TestCase):
    """Mutarea blocului planului fix din live_twin în `pas_plan` nu schimbă nimic: aceeași urmă, secundă cu secundă."""

    SECUNDE = 3000
    STARI = 50

    def planuri(self) -> list:
        """(numele modului din live_twin, duratele): cele șase planuri din `L.PLANURI_FIXE` și planul de referință („fix”)."""
        plan_green = {i: load_json("network.json")["romana_faze"][i]["durata_fixa"] for i in fixed_phase_indices()}
        self.assertEqual(tuple(plan_green[i] for i in PLAN_CYCLE), PLAN_REFERINTA)
        self.plan_green = plan_green
        self.assertEqual(len(L.PLANURI_FIXE), 6)
        return [*L.PLANURI_FIXE.items(), ("fix", PLAN_REFERINTA)]

    def aceeasi_urma(self, start, efectiv: str, durate: tuple, eticheta) -> None:
        vechi, nou = copie(start), copie(start)
        fara_agent(vechi)
        fara_agent(nou)
        for s in range(self.SECUNDE):
            bloc_vechi(vechi, efectiv, self.plan_green, PLAN_CYCLE, L.PLANURI_FIXE)
            U.pas_plan(nou, durate, PLAN_CYCLE)
            vechi.tick()
            nou.tick()
            a, b = urma(vechi), urma(nou)
            if a != b:
                self.fail(f"urma diferă la secunda {s + 1} ({eticheta}):\n  blocul vechi: {a}\n  pas_plan:     {b}")

    def verifica(self, fabrica, samanta: int, feluri_cerute: tuple) -> None:
        stari = stari_la_intamplare(fabrica, self.STARI, samanta)
        self.assertEqual(len(stari), self.STARI)
        feluri = {fel(c) for c in stari}
        for f in feluri_cerute:          # și din afara planului: fazele 3 și 4, faza de pietoni, schimbări în curs
            self.assertIn(f, feluri)
        for efectiv, durate in self.planuri():
            self.aceeasi_urma(fabrica(), efectiv, durate, (efectiv, "pornire"))
            for i, start in enumerate(stari):
                self.aceeasi_urma(start, efectiv, durate, (efectiv, i, fel(start)))

    def test_plan_cycle_e_cel_din_configuratie(self):
        self.assertEqual(fixed_phase_indices(), PLAN_CYCLE)

    def test_semaforul_corectat(self):
        self.verifica(semafor_corectat, 21, ("verde_0", "verde_1", "verde_2", "verde_3", "verde_4", "scurta", "degajare", "yellow", "red"))

    def test_semaforul_vechi(self):
        self.verifica(semafor_vechi, 22, ("verde_0", "verde_1", "verde_2", "verde_3", "verde_4", "yellow", "red"))


# ---------------------------------------------------------------- ajutoare pentru restul testelor
def eticheta(c):
    """Etapa de acum: faza ori „scurta”."""
    return "scurta" if getattr(c, "scurta", False) else c.current


def pe(c, faza: int, verde_s: int | None = None) -> bool:
    """Verde curat pe faza `faza` (nu etapa scurtă), eventual cu exact `verde_s` secunde de verde."""
    return pasi.pe_verde(c) and c.current == faza and not getattr(c, "scurta", False) and verde_s in (None, c.green_time)


def secunda(ctrl, durate, iv=None) -> None:
    """O secundă sub plan, ca în live_twin: decizia, ștergerea intervențiilor odată pornită schimbarea, pasul de 1 s."""
    if iv is None:
        U.pas_plan(ctrl, durate, PLAN_CYCLE)
    else:
        U.pas_plan(ctrl, durate, PLAN_CYCLE, iv.amanat_s, iv.devreme)
        iv.dupa_decizie(ctrl)
    ctrl.tick()


def pana_la(ctrl, durate, conditie, iv=None, limita: int = 1000) -> int:
    """Conduce planul până când `conditie(ctrl)` e adevărată; întoarce secundele trecute."""
    for s in range(limita):
        if conditie(ctrl):
            return s
        secunda(ctrl, durate, iv)
    raise AssertionError("starea cerută n-a apărut")


def verzi(ctrl, durate, secunde: int, iv=None) -> list:
    """Etapele încheiate în `secunde`: (faza ori „scurta”, secundele de verde ale vehiculelor, până la galben)."""
    out = []
    for _ in range(secunde):
        inainte = ctrl.stage
        if iv is None:
            U.pas_plan(ctrl, durate, PLAN_CYCLE)
        else:
            U.pas_plan(ctrl, durate, PLAN_CYCLE, iv.amanat_s, iv.devreme)
            iv.dupa_decizie(ctrl)
        if inainte == "green" and ctrl.stage == "yellow":
            out.append((eticheta(ctrl), ctrl.green_time))
        inainte = ctrl.stage
        ctrl.tick()
        if inainte == "green" and ctrl.stage == "yellow":
            out.append((eticheta(ctrl), ctrl.green_time))
    return out


def ciclu(fabrica, durate, secunde: int = 1500) -> int:
    """Secundele dintre două sosiri ale verdelui pe faza 0, aceleași la fiecare tur."""
    c, sosiri = fabrica(), []
    fara_agent(c)
    for t in range(secunde):
        secunda(c, durate)
        if pe(c, 0, 0):
            sosiri.append(t + 1)
    tururi = {b - a for a, b in zip(sosiri, sosiri[1:])}
    assert len(tururi) == 1 and len(sosiri) > 3, (durate, sosiri)
    return tururi.pop()


@functools.lru_cache(maxsize=None)
def mers(fabrica, durate: tuple, secunde: int, samanta: int, p: float = 0.012) -> dict:
    """Planul `durate` pe controlerul adevărat, cu apăsări la întâmplare pe „Ține verdele” și pe „Schimbă acum”.

    Pentru fiecare secundă t (starea de după pasul t, cea pe care ar scrie-o geamănul): anunțul și dacă semaforul e pe
    verde curat. Omul apasă între starea scrisă și decizia următoare. `sosiri` sunt secundele la care a venit un verde nou
    care nu e etapa scurtă, cu faza lui; `aplicate`, intervențiile primite (secunda și felul)."""
    rnd = random.Random(samanta)
    ctrl, iv = fabrica(), U.Interventii()
    fara_agent(ctrl)
    del ctrl.t.trafficlight.trimise[:]
    anunturi, curat, sosiri, faze, aplicate, coduri = [], [], [], [], [], []
    for t in range(secunde):
        a = U.anunt_plan(ctrl, durate, PLAN_CYCLE, iv.amanat_s, iv.devreme)
        anunturi.append(a)
        curat.append(pasi.pe_verde(ctrl))
        x = rnd.random()
        if x < p:
            fel = "tine" if x < p / 2 else "schimba"
            cod = iv.tine(ctrl, durate, PLAN_CYCLE) if fel == "tine" else iv.schimba(ctrl, durate, PLAN_CYCLE)
            coduri.append((t, fel, cod))
            if cod == U.OK:
                aplicate.append((t, fel))
        comutari = ctrl.switches
        U.pas_plan(ctrl, durate, PLAN_CYCLE, iv.amanat_s, iv.devreme)
        iv.dupa_decizie(ctrl)
        ctrl.tick()
        if ctrl.switches > comutari and not getattr(ctrl, "scurta", False):
            sosiri.append(t + 1)
            faze.append(ctrl.current)
    return {"anunturi": anunturi, "curat": curat, "sosiri": sosiri, "faze": faze, "aplicate": aplicate, "coduri": coduri}


class TestDurate(unittest.TestCase):
    """Duratele planurilor, citite din urma controlerului (verdele vehiculelor, până la galben, și ciclul)."""

    def tur(self, fabrica, durate) -> list:
        c = fabrica()
        fara_agent(c)
        v = verzi(c, durate, 1500)
        self.assertEqual(v[:3], v[3:6])                    # fiecare tur e la fel
        self.assertEqual(v[:3], v[6:9])
        return v[:3]

    def test_planul_observat(self):
        self.assertEqual(self.tur(semafor_corectat, PLAN_OBSERVAT), [(0, 72), (1, 48), ("scurta", 3)])
        self.assertEqual(ciclu(semafor_corectat, PLAN_OBSERVAT), 138)          # 72 + 48 + 3 și trei tranziții de 5 s

    def test_candidatii_60_40_si_45_30(self):
        self.assertEqual(self.tur(semafor_corectat, L.PLAN_60_40), [(0, 60), (1, 40), ("scurta", 3)])
        self.assertEqual(ciclu(semafor_corectat, L.PLAN_60_40), 118)
        self.assertEqual(self.tur(semafor_corectat, L.PLAN_45_30), [(0, 45), (1, 30), ("scurta", 3)])
        self.assertEqual(ciclu(semafor_corectat, L.PLAN_45_30), 93)

    def test_planul_de_referinta_pe_geamanul_corectat(self):
        gasit = self.tur(semafor_corectat, PLAN_REFERINTA)
        self.assertEqual(gasit, [(0, 41), (1, 28), (2, 16)])                   # nu 36, 28 și 12: verdele minim și degajarea lungesc două etape
        self.assertEqual(tuple(v for _, v in gasit), REFERINTA_PE_GEAMANUL_CORECTAT["verde_s"])
        self.assertEqual(ciclu(semafor_corectat, PLAN_REFERINTA), REFERINTA_PE_GEAMANUL_CORECTAT["ciclu_s"])

    def test_pe_controlerul_vechi(self):
        # fără programul pietonilor, planul de referință are chiar duratele din configurație, cu ciclul de 91 s
        self.assertEqual(self.tur(semafor_vechi, PLAN_REFERINTA), [(0, 36), (1, 28), (2, 12)])
        self.assertEqual(ciclu(semafor_vechi, PLAN_REFERINTA), 91)
        # iar a treia etapă a planului observat ține cât verdele minim, fiindcă acolo nu există etapa scurtă
        self.assertEqual(self.tur(semafor_vechi, PLAN_OBSERVAT), [(0, 72), (1, 48), (2, 10)])
        self.assertEqual(ciclu(semafor_vechi, PLAN_OBSERVAT), 145)


class TestSecundaAnuntata(unittest.TestCase):
    """Secunda anunțată e secunda reală: anunțul fiecărei secunde, față de ce a făcut apoi controlerul adevărat."""

    def verifica(self, fabrica, durate, secunde: int, samanta: int, minim: int) -> None:
        m = mers(fabrica, durate, secunde, samanta)
        sosiri, faze, curat = m["sosiri"], m["faze"], m["curat"]
        cand = [t for t, _ in m["aplicate"]]
        # prima secundă de după t la care semaforul nu mai e pe verde curat
        urmatoarea_pornire, u = [None] * secunde, None
        for t in range(secunde - 1, -1, -1):
            urmatoarea_pornire[t] = u
            if not curat[t]:
                u = t
        verificate, gresite, faze_anuntate = 0, [], set()
        for t, a in enumerate(m["anunturi"]):
            self.assertIsNotNone(a, t)
            j = bisect.bisect_right(sosiri, t)
            if j == len(sosiri):
                continue                                              # verdele vine după sfârșitul plimbării
            i = bisect.bisect_left(cand, t)
            if i < len(cand) and cand[i] < t + a["pana_la_verde_s"]:
                continue                                              # o intervenție a venit înaintea verdelui anunțat
            verificate += 1
            faze_anuntate.add(a["verde_urmator"])
            real = (faze[j], sosiri[j] - t, (urmatoarea_pornire[t] - t) if curat[t] else 0)
            if (a["verde_urmator"], a["pana_la_verde_s"], a["pana_la_pornire_s"]) != real:
                gresite.append((t, a, real))
        self.assertEqual(gresite[:5], [])                             # diferența admisă: 0
        self.assertGreaterEqual(verificate, minim)
        self.assertEqual(faze_anuntate, {0, 1} if durate[2] < 10 and fabrica is semafor_corectat else {0, 1, 2})
        self.assertGreater(len(m["aplicate"]), 20)                    # cu intervenții de ambele feluri pe drum
        self.assertEqual({f for _, f in m["aplicate"]}, {"tine", "schimba"})

    def test_planul_observat(self):
        self.verifica(semafor_corectat, PLAN_OBSERVAT, 9000, 31, 4000)

    def test_planul_60_40(self):
        self.verifica(semafor_corectat, L.PLAN_60_40, 9000, 32, 4000)

    def test_planul_45_30(self):
        self.verifica(semafor_corectat, L.PLAN_45_30, 9000, 33, 4000)

    def test_planul_de_referinta(self):
        self.verifica(semafor_corectat, PLAN_REFERINTA, 5000, 34, 2000)

    def test_controlerul_vechi(self):
        self.verifica(semafor_vechi, PLAN_OBSERVAT, 5000, 35, 2000)

    def test_ce_promite_o_interventie_se_intampla(self):
        """`daca_amana_s` și `daca_schimba_s` din anunțul secundei în care omul apasă sunt secundele adevărate până la verde."""
        # pe planul de referință, „Schimbă acum” e primit doar pe faza 1 (pe celelalte două n-ar avea efect): acolo, apăsări mai dese
        for fabrica, durate, secunde, samanta, p in ((semafor_corectat, PLAN_OBSERVAT, 9000, 31, 0.012), (semafor_corectat, L.PLAN_60_40, 9000, 32, 0.012),
                                                     (semafor_corectat, L.PLAN_45_30, 9000, 33, 0.012), (semafor_corectat, PLAN_REFERINTA, 5000, 34, 0.05),
                                                     (semafor_vechi, PLAN_OBSERVAT, 5000, 35, 0.012)):
            m = mers(fabrica, durate, secunde, samanta, p)
            sosiri, cand = m["sosiri"], [t for t, _ in m["aplicate"]]
            verificate = Counter()
            for n, (t, fel) in enumerate(m["aplicate"]):
                promis = m["anunturi"][t]["daca_amana_s" if fel == "tine" else "daca_schimba_s"]
                self.assertIsNotNone(promis, (t, fel))
                j = bisect.bisect_right(sosiri, t)
                if j == len(sosiri) or (n + 1 < len(cand) and cand[n + 1] < t + promis):
                    continue
                self.assertEqual(sosiri[j] - t, promis, (durate, t, fel, m["anunturi"][t]))
                verificate[fel] += 1
            self.assertGreater(verificate["tine"], 5, durate)
            self.assertGreater(verificate["schimba"], 5, durate)
            # codul primit la apăsare e cel din anunțul aceleiași secunde
            for t, fel, cod in m["coduri"]:
                self.assertEqual(cod, m["anunturi"][t]["amanare" if fel == "tine" else "schimbare"], (t, fel))

    def test_numaratoarea(self):
        """Între două intervenții, `pana_la_verde_s` scade cu exact 1 pe secundă, iar `verde_urmator` rămâne până vine verdele."""
        for fabrica, durate, secunde, samanta in ((semafor_corectat, PLAN_OBSERVAT, 9000, 31), (semafor_corectat, PLAN_REFERINTA, 5000, 34),
                                                  (semafor_vechi, PLAN_OBSERVAT, 5000, 35)):
            m = mers(fabrica, durate, secunde, samanta)
            an, sosiri, cand = m["anunturi"], set(m["sosiri"]), {t for t, _ in m["aplicate"]}
            verificate = 0
            for t in range(secunde - 1):
                if t in cand:
                    continue                                          # intervenția din secunda t mută anunțul următor
                verificate += 1
                if t + 1 in sosiri:
                    self.assertEqual(an[t]["pana_la_verde_s"], 1, t)  # verdele anunțat a venit: anunțul următor e despre alt verde
                else:
                    self.assertEqual((an[t + 1]["pana_la_verde_s"], an[t + 1]["verde_urmator"]),
                                     (an[t]["pana_la_verde_s"] - 1, an[t]["verde_urmator"]), t)
            self.assertGreater(verificate, secunde - 200)

    def test_o_interventie_primita_are_efect(self):
        """În fiecare anunț: codul e „ok” exact când secunda intervenției e spusă; „Ține verdele” mută verdele mai târziu (pe
        planurile cu etapă scurtă, cu exact 15 s), „Schimbă acum” îl aduce mai devreme; după „Schimbă acum”, nimic altceva."""
        for fabrica, durate, secunde, samanta, exact in ((semafor_corectat, PLAN_OBSERVAT, 9000, 31, {15}), (semafor_corectat, L.PLAN_60_40, 9000, 32, {15}),
                                                         (semafor_corectat, L.PLAN_45_30, 9000, 33, {15}), (semafor_corectat, PLAN_REFERINTA, 5000, 34, {10, 11, 15}),
                                                         (semafor_vechi, PLAN_OBSERVAT, 5000, 35, {8, 15})):
            m = mers(fabrica, durate, secunde, samanta)
            mutari, coduri, cu_devreme = set(), Counter(), 0
            for t, a in enumerate(m["anunturi"]):
                self.assertEqual(a["amanare"] == "ok", a["daca_amana_s"] is not None, (durate, t, a))
                self.assertEqual(a["schimbare"] == "ok", a["daca_schimba_s"] is not None, (durate, t, a))
                coduri.update((("tine", a["amanare"]), ("schimba", a["schimbare"])))
                if a["amanare"] == "ok":
                    mutari.add(a["daca_amana_s"] - a["pana_la_verde_s"])
                if a["schimbare"] == "ok":
                    self.assertLess(a["daca_schimba_s"], a["pana_la_verde_s"], (durate, t, a))
                if a["devreme"]:
                    cu_devreme += 1
                    self.assertEqual((a["amanat_s"], a["amanare"], a["schimbare"]), (0, "schimbare_ceruta", "schimbare_ceruta"), (durate, t))
                else:
                    self.assertNotIn("schimbare_ceruta", (a["amanare"], a["schimbare"]), (durate, t))
            # cu câte secunde mută „Ține verdele” verdele anunțat: 15 pe planurile cu etapă scurtă; pe planul de referință, 10 pe faza 0 și
            # 11 pe faza pietonilor, iar pe controlerul vechi, 8 pe faza a treia (controlerul ține oricum etapa mai mult decât planul)
            self.assertEqual(mutari, exact, durate)
            self.assertGreater(coduri[("tine", "ok")], 1000, durate)
            self.assertGreater(coduri[("schimba", "ok")], 1000, durate)
            if durate[2] < 10 and fabrica is semafor_corectat:
                self.assertGreater(cu_devreme, 100, durate)
                self.assertEqual(coduri[("tine", "fara_efect")] + coduri[("schimba", "fara_efect")], 0, durate)
            else:
                self.assertGreater(coduri[("schimba", "fara_efect")], 100, durate)      # faza 0 și faza pietonilor, respectiv faza a treia


class TestInterventii(unittest.TestCase):
    """Cele două intervenții pe planul observat, 72/48/3, pe semaforul corectat."""

    D = PLAN_OBSERVAT

    def la(self, faza: int, verde_s: int, durate: tuple | None = None):
        """Semaforul adevărat, sub plan, pe verdele curat al fazei `faza`, cu `verde_s` secunde de verde."""
        c = semafor_corectat()
        fara_agent(c)
        pana_la(c, durate or self.D, lambda k: pe(k, faza, verde_s))
        return c, U.Interventii()

    def anunt(self, c, iv=None, durate: tuple | None = None) -> dict:
        iv = iv or U.Interventii()
        a = U.anunt_plan(c, durate or self.D, PLAN_CYCLE, iv.amanat_s, iv.devreme)
        self.assertIsNotNone(a)
        return a

    def test_schimba_acum_dupa_verdele_minim(self):
        for verde_s in (35, 40, 60):                                 # 35 s e verdele minim pe axa Magheru–Catargiu
            c, iv = self.la(0, verde_s)
            a = self.anunt(c)
            self.assertEqual((a["verde_urmator"], a["schimbare"], a["daca_schimba_s"]), (1, "ok", 11))     # 6 s de degajare, 3 de galben, 2 de roșu
            self.assertEqual(a["pana_la_verde_s"], 66 - verde_s + 11)                                      # după plan
            self.assertEqual(iv.schimba(c, self.D, PLAN_CYCLE), "ok")
            self.assertEqual(self.anunt(c, iv)["pana_la_verde_s"], 11)
            self.assertEqual(pana_la(c, self.D, lambda k: pe(k, 1), iv), 11)                               # verdele Daciei, numărat pe controler
        for verde_s in (10, 20, 36):                                 # 10 s e verdele minim pe Dacia
            c, iv = self.la(1, verde_s)
            a = self.anunt(c)
            self.assertEqual((a["verde_urmator"], a["schimbare"], a["daca_schimba_s"]), (0, "ok", 19))     # 11 s, etapa scurtă de 3 s, 3 + 2 s
            self.assertEqual(iv.schimba(c, self.D, PLAN_CYCLE), "ok")
            prin_scurta, s = False, 0
            while not pe(c, 0):
                secunda(c, self.D, iv)
                prin_scurta |= c.scurta
                s += 1
            self.assertEqual((s, prin_scurta), (19, True))

    def test_schimba_acum_apasat_devreme_porneste_la_verdele_minim(self):
        for faza, verde_s, minim in ((0, 0, 35), (0, 5, 35), (0, 29, 35), (1, 0, 10), (1, 2, 10)):
            c, iv = self.la(faza, verde_s)
            self.assertEqual(pasi.verde_min_s(c, faza), minim)
            a = self.anunt(c)
            self.assertEqual(iv.schimba(c, self.D, PLAN_CYCLE), "ok")
            self.assertTrue(iv.devreme)
            pasi_pana_la_verde = 0
            while pasi.pe_verde(c):
                vazut = c.green_time                                  # verdele pe care îl vede decizia
                U.pas_plan(c, self.D, PLAN_CYCLE, iv.amanat_s, iv.devreme)
                iv.dupa_decizie(c)
                if pasi.pe_verde(c):
                    c.tick()
                    pasi_pana_la_verde += 1
            self.assertEqual(vazut, minim)                           # schimbarea a pornit exact la verdele minim
            self.assertFalse(iv.devreme)                             # și intervenția s-a șters
            urm = 1 if faza == 0 else 0
            pasi_pana_la_verde += pana_la(c, self.D, lambda k: pe(k, urm), iv)
            self.assertEqual(pasi_pana_la_verde, a["daca_schimba_s"])
            self.assertEqual(a["daca_schimba_s"], minim - verde_s + (11 if faza == 0 else 19))

    def test_tine_verdele_muta_anuntul_cu_15_s(self):
        for faza, verde_s, plan_s in ((0, 0, 72), (0, 20, 72), (0, 65, 72), (1, 5, 48), (1, 41, 48)):
            c, iv = self.la(faza, verde_s)
            a0 = self.anunt(c)
            self.assertEqual((a0["amanare"], a0["daca_amana_s"]), ("ok", a0["pana_la_verde_s"] + 15))
            self.assertEqual(iv.tine(c, self.D, PLAN_CYCLE), "ok")
            self.assertEqual((iv.amanat_s, iv.devreme), (15, False))
            a1 = self.anunt(c, iv)
            self.assertEqual((a1["pana_la_verde_s"], a1["verde_urmator"], a1["amanat_s"]), (a0["pana_la_verde_s"] + 15, a0["verde_urmator"], 15))
            self.assertEqual(a1["pana_la_pornire_s"], a0["pana_la_pornire_s"] + 15)
            c2 = copie(c)                                             # același semafor, fără intervenție
            fara_interventie = pana_la(c2, self.D, lambda k: pe(k, a0["verde_urmator"]))
            v = verzi(copie(c), self.D, 150, copy.copy(iv))
            cu_interventie = pana_la(c, self.D, lambda k: pe(k, a0["verde_urmator"]), iv)
            self.assertEqual((fara_interventie, cu_interventie), (a0["pana_la_verde_s"], a0["pana_la_verde_s"] + 15))   # verdele adevărat vine cu 15 s mai târziu
            self.assertEqual(v[0], (faza, plan_s + 15))               # 87 s de verde pe faza 0, 63 s pe faza 1

    def test_plafonul_o_amanare_pe_faza_0_si_doua_pe_faza_1(self):
        c, iv = self.la(0, 10)
        self.assertEqual([iv.tine(c, self.D, PLAN_CYCLE) for _ in range(3)], ["ok", "verde_maxim", "verde_maxim"])
        self.assertEqual(iv.amanat_s, 15)
        a = self.anunt(c, iv)
        self.assertEqual((a["amanare"], a["daca_amana_s"]), ("verde_maxim", None))
        self.assertEqual(verzi(c, self.D, 300, iv)[:4], [(0, 87), (1, 48), ("scurta", 3), (0, 72)])        # 87 ≤ 90; apoi iar duratele planului
        c, iv = self.la(1, 10)
        self.assertEqual([iv.tine(c, self.D, PLAN_CYCLE) for _ in range(4)], ["ok", "ok", "verde_maxim", "verde_maxim"])
        self.assertEqual(iv.amanat_s, 30)
        self.assertEqual(self.anunt(c, iv)["amanare"], "verde_maxim")
        self.assertEqual(verzi(c, self.D, 300, iv)[:4], [(1, 78), ("scurta", 3), (0, 72), (1, 48)])        # 78 ≤ 90
        self.assertEqual(c.max_green, 90)

    def test_respinse_dupa_ce_schimbarea_a_pornit_si_in_etapa_scurta(self):
        c, iv = self.la(0, 60)
        vazute = Counter()
        for _ in range(140):                                         # un tur întreg
            secunda(c, self.D)
            a = self.anunt(c)
            if pasi.pe_verde(c) and not c.scurta:
                self.assertNotIn(a["amanare"], ("schimbare_pornita", "etapa_scurta"))
                continue
            asteptat = "etapa_scurta" if pasi.pe_verde(c) else "schimbare_pornita"
            vazute[(asteptat, pasi.pas(c))] += 1
            self.assertEqual((a["amanare"], a["schimbare"], a["daca_amana_s"], a["daca_schimba_s"]), (asteptat, asteptat, None, None))
            self.assertEqual((iv.tine(c, self.D, PLAN_CYCLE), iv.schimba(c, self.D, PLAN_CYCLE)), (asteptat, asteptat))
            self.assertEqual((iv.amanat_s, iv.devreme), (0, False))   # o intervenție respinsă nu lasă nimic în urmă
            if asteptat == "schimbare_pornita":
                self.assertEqual(a["pana_la_pornire_s"], 0)
        # stările scrise într-un tur de 138 s: două degajări (câte 5 stări din cele 6 s, prima secundă trece până la scriere), galbenul
        # (3 + 3 stări după degajare și 2 după etapa scurtă, unde pornește chiar la decizie), roșul (3 × 2) și etapa scurtă (verde 0–3)
        self.assertEqual(vazute, {("schimbare_pornita", "degajare"): 10, ("schimbare_pornita", "galben"): 8, ("schimbare_pornita", "rosu"): 6,
                                  ("etapa_scurta", "verde"): 4})

    def test_schimba_acum_e_respinsa_cand_planul_porneste_oricum(self):
        for faza, prag in ((0, 66), (1, 42)):                         # planul cere schimbarea la 72 − 6 și la 48 − 6 secunde de verde
            for verde_s in range(prag - 9, prag + 1):
                c, iv = self.la(faza, verde_s)
                a = self.anunt(c)
                self.assertEqual(a["pana_la_pornire_s"], prag - verde_s + 1)
                oricum = a["pana_la_pornire_s"] <= U.PRAG_ORICUM_S
                self.assertEqual(oricum, verde_s >= prag - 4)
                self.assertEqual((a["schimbare"], a["daca_schimba_s"] is None), ("oricum" if oricum else "ok", oricum))
                self.assertEqual(iv.schimba(c, self.D, PLAN_CYCLE), a["schimbare"])
                self.assertEqual(iv.devreme, not oricum)
                self.assertEqual(a["amanare"], "ok")                  # „Ține verdele” rămâne până în ultima secundă
        self.assertEqual(U.PRAG_ORICUM_S, 5)

    def test_dupa_schimbare_etapa_urmatoare_are_durata_planului(self):
        c, iv = self.la(0, 40)
        self.assertEqual(iv.schimba(c, self.D, PLAN_CYCLE), "ok")
        self.assertEqual(verzi(c, self.D, 300, iv)[:4], [(0, 46), (1, 48), ("scurta", 3), (0, 72)])        # 40 s + 6 s de degajare
        self.assertEqual((iv.amanat_s, iv.devreme), (0, False))
        c, iv = self.la(1, 20)
        self.assertEqual(iv.schimba(c, self.D, PLAN_CYCLE), "ok")
        self.assertEqual(verzi(c, self.D, 300, iv)[:4], [(1, 26), ("scurta", 3), (0, 72), (1, 48)])
        self.assertEqual((iv.amanat_s, iv.devreme), (0, False))

    def test_dupa_schimba_acum_nu_se_mai_primeste_nimic(self):
        """Cât „Schimbă acum” așteaptă verdele minim, „Ține verdele” nu-l poate anula (ar muta verdele cu 46–47 s, nu cu 15), iar un
        al doilea „Schimbă acum” n-ar schimba nimic: amândouă sunt respinse cu „schimbare_ceruta”."""
        for faza, verde_s, minim, drum in ((0, 20, 35, 11), (0, 0, 35, 11), (1, 3, 10, 19)):
            c, iv = self.la(faza, verde_s)
            a0 = self.anunt(c)
            self.assertEqual(iv.schimba(c, self.D, PLAN_CYCLE), "ok")
            a1 = self.anunt(c, iv)
            self.assertEqual((a1["pana_la_verde_s"], a1["pana_la_verde_s"]), (minim - verde_s + drum, a0["daca_schimba_s"]))
            self.assertEqual((a1["devreme"], a1["amanare"], a1["schimbare"], a1["daca_amana_s"], a1["daca_schimba_s"]),
                             (True, "schimbare_ceruta", "schimbare_ceruta", None, None))
            self.assertEqual((iv.tine(c, self.D, PLAN_CYCLE), iv.schimba(c, self.D, PLAN_CYCLE)), ("schimbare_ceruta", "schimbare_ceruta"))
            self.assertEqual((iv.amanat_s, iv.devreme), (0, True))    # apăsările respinse nu lasă nimic în urmă
            self.assertEqual(self.anunt(c, iv), a1)
            urm = a0["verde_urmator"]
            self.assertEqual(pana_la(c, self.D, lambda k: pe(k, urm), iv), a1["pana_la_verde_s"])       # verdele vine când s-a promis
            self.assertEqual((iv.amanat_s, iv.devreme), (0, False))
            a2 = self.anunt(c, iv)                                    # pe etapa următoare, intervențiile se primesc din nou
            self.assertEqual((a2["amanare"], a2["schimbare"], a2["daca_amana_s"]), ("ok", "ok", a2["pana_la_verde_s"] + 15))

    def test_schimba_acum_sterge_amanarile(self):
        c, iv = self.la(0, 10)
        self.assertEqual(iv.tine(c, self.D, PLAN_CYCLE), "ok")
        a = self.anunt(c, iv)
        self.assertEqual((a["pana_la_verde_s"], a["daca_schimba_s"]), (81 - 10 + 11, 35 - 10 + 11))
        self.assertEqual(iv.schimba(c, self.D, PLAN_CYCLE), "ok")    # amânarea cade
        self.assertEqual((iv.amanat_s, iv.devreme), (0, True))
        self.assertEqual(self.anunt(c, iv)["pana_la_verde_s"], 35 - 10 + 11)
        self.assertEqual(verzi(c, self.D, 100, iv)[0], (0, 41))      # 35 s de verde minim și 6 s de degajare

    def fara_efect(self, c, durate: tuple, urm: int, amanat_s: int, devreme: bool) -> None:
        """Dovada că intervenția chiar n-ar muta nimic: pusă cu de-a sila, verdele fazei `urm` vine în aceeași secundă ca fără ea."""
        fortat = U.Interventii()
        fortat.amanat_s, fortat.devreme = amanat_s, devreme
        self.assertEqual(pana_la(copie(c), durate, lambda k: pe(k, urm), fortat), pana_la(copie(c), durate, lambda k: pe(k, urm)))

    def test_schimba_acum_fara_efect_pe_planul_de_referinta(self):
        """Pe fazele 0 și 2 ale planului de referință, planul cere schimbarea înaintea verdelui minim, deci „Schimbă acum” n-are
        ce grăbi: e respins cu „fara_efect”, nu primit degeaba. Pe faza 1 are efect."""
        D = PLAN_REFERINTA
        for faza, urm, minim in ((0, 1, 35), (2, 0, 10)):             # planul cere la 36 − 6 și la 12 − 6 secunde de verde; controlerul primește la 35 și la 10
            self.assertEqual(pasi.verde_min_s(semafor_corectat(), faza), minim)
            for verde_s in range(minim + 1):
                c, iv = self.la(faza, verde_s, D)
                a = self.anunt(c, durate=D)
                asteptat = "fara_efect" if verde_s <= minim - U.PRAG_ORICUM_S else "oricum"      # în ultimele 5 decizii, planul pornește oricum
                self.assertEqual((a["verde_urmator"], a["schimbare"], a["daca_schimba_s"]), (urm, asteptat, None), (faza, verde_s))
                self.assertEqual(iv.schimba(c, D, PLAN_CYCLE), asteptat)
                self.assertEqual((iv.amanat_s, iv.devreme), (0, False))
                self.fara_efect(c, D, urm, 0, True)
        for verde_s in (0, 12, 23):
            c, iv = self.la(1, verde_s, D)
            a = self.anunt(c, durate=D)
            self.assertEqual((a["schimbare"], a["daca_schimba_s"]), ("ok", max(10 - verde_s, 0) + 5))        # spre faza pietonilor nu se închide nicio trecere: galben și roșu
            self.assertLess(a["daca_schimba_s"], a["pana_la_verde_s"])

    def test_tine_verdele_fara_efect_cand_controlerul_tine_oricum_etapa(self):
        """Pe faza 0 a planului 12/14/12, controlerul ține oricum 41 s de verde: o amânare de 15 s a planului n-ar muta nimic."""
        D = L.PLANURI_FIXE["plan_scurt"]
        self.assertEqual(D, (12, 14, 12))
        for verde_s in (0, 20, 35):
            c, iv = self.la(0, verde_s, D)
            a = self.anunt(c, durate=D)
            self.assertEqual((a["amanare"], a["daca_amana_s"], a["pana_la_verde_s"]), ("fara_efect", None, 35 - verde_s + 11))
            self.assertEqual(iv.tine(c, D, PLAN_CYCLE), "fara_efect")
            self.assertEqual((iv.amanat_s, iv.devreme), (0, False))
            self.fara_efect(c, D, 1, 15, False)
        c, iv = self.la(1, 5, D)                                     # pe faza 1, unde verdele minim e de 10 s, amânarea se vede întreagă
        a = self.anunt(c, durate=D)
        self.assertEqual((a["amanare"], a["daca_amana_s"]), ("ok", a["pana_la_verde_s"] + 15))

    def test_plafonul_tine_seama_si_de_verdele_de_acum(self):
        """O etapă poate fi deja mai lungă decât planul când planul preia comanda (până atunci a condus un mod care n-a cerut nimic).
        „Ține verdele” e primit doar cât mai are ce muta și cât verdele de acum, cu încă 15 s, nu trece de cele 90 s."""
        c, _ = self.la(1, 30)
        gasit = {}
        while c.green_time <= 100:                                   # nimeni nu cere nimic: verdele fazei 1 doar crește
            a = self.anunt(c)
            self.assertEqual(a["amanare"] == "ok", a["daca_amana_s"] is not None)
            gasit[c.green_time] = (a["amanare"], a["daca_amana_s"] - a["pana_la_verde_s"] if a["amanare"] == "ok" else None)
            iv = U.Interventii()
            self.assertEqual(iv.tine(c, self.D, PLAN_CYCLE), a["amanare"])
            self.assertEqual(iv.amanat_s, 15 if a["amanare"] == "ok" else 0)
            if a["amanare"] == "ok":                                 # ce promite e adevărat și aici
                self.assertEqual(pana_la(copie(c), self.D, lambda k: pe(k, 0), iv), a["daca_amana_s"])
            else:                                                    # iar respinsă, n-ar fi mutat nimic
                self.fara_efect(c, self.D, 0, 15, False)
            c.tick()
        asteptat = {g: ("ok", 15) for g in range(30, 43)}                         # planul cere schimbarea la 42 s de verde
        asteptat.update({g: ("ok", 57 - g) for g in range(43, 57)})               # cu amânarea ar cere-o la 57 s: mută cu ce a mai rămas
        asteptat.update({g: ("fara_efect", None) for g in range(57, 76)})
        asteptat.update({g: ("verde_maxim", None) for g in range(76, 101)})       # 76 + 15 > 90
        self.assertEqual(gasit, asteptat)
        self.assertEqual(c.max_green, 90)


class TestOperator(unittest.TestCase):
    """Un operator care apasă la întâmplare pe „Ține verdele” și pe „Schimbă acum” nu poate scoate semaforul din regulile lui."""

    D = PLAN_OBSERVAT
    ORDINE = {0: 1, 1: "scurta", "scurta": 0}             # ordinea etapelor planului
    DEGAJARE_S, GALBEN_S, ROSU_S = 6, 3, 2

    def plimba(self, samanta: int, secunde: int = 20000, p: float = 0.04, durate: tuple | None = None, ordine: dict | None = None) -> dict:
        rnd = random.Random(samanta)
        durate, ordine = durate or self.D, ordine or self.ORDINE
        c, iv = semafor_corectat(), U.Interventii()
        fara_agent(c)
        sem = c.t.trafficlight
        del sem.trimise[:]
        vehicule = min(c.treceri)                          # legăturile de vehicule stau înaintea trecerilor
        incalcari, etape, apasari = [], [], Counter()
        r = {"afisata": c.afisata, "etapa": eticheta(c), "sosit": 0, "inchis": None, "pornit": None, "galben": None, "rosu": None}

        def vede(ceas: int, inainte: str) -> None:
            """Ce a trimis controlerul în ultima decizie ori în ultimul pas, judecat doar din stările trimise și din etapa lui."""
            trimise = list(sem.trimise)
            del sem.trimise[:]
            if len(trimise) > 1 or (not trimise and c.stage != inainte):
                incalcari.append((ceas, "stări trimise", len(trimise), inainte, c.stage))
            for stare in trimise:
                inchide = any(r["afisata"][i] in "Gg" and stare[i] not in "Gg" for i in c.treceri)
                if (inainte, c.stage) == ("green", "green"):           # se deschide fereastra pietonilor ori începe degajarea lor
                    if stare[:vehicule] != r["afisata"][:vehicule]:
                        incalcari.append((ceas, "vehiculele s-au schimbat fără galben"))
                    if inchide:
                        if r["inchis"] is not None:
                            incalcari.append((ceas, "a doua închidere în același verde"))
                        r["inchis"] = ceas
                        r["pornit"] = ceas
                elif (inainte, c.stage) == ("green", "yellow"):
                    if inchide:
                        incalcari.append((ceas, "trecere verde închisă odată cu galbenul, fără degajare"))
                    if r["inchis"] is not None and ceas - r["inchis"] != self.DEGAJARE_S:
                        incalcari.append((ceas, "degajare", ceas - r["inchis"]))
                    if r["pornit"] is None:
                        r["pornit"] = ceas
                    r["galben"] = ceas
                    faza, scurta = c.current, c.scurta                 # etapa care se încheie
                    etape.append((r["etapa"], ceas - r["sosit"], r["pornit"] - r["sosit"]))
                    if r["pornit"] - r["sosit"] < pasi.verde_min_s(c, faza, scurta):
                        incalcari.append((ceas, "sub verdele minim", r["etapa"], r["pornit"] - r["sosit"]))
                    if ceas - r["sosit"] > c.max_green:
                        incalcari.append((ceas, "peste verdele maxim", r["etapa"], ceas - r["sosit"]))
                elif (inainte, c.stage) == ("yellow", "red"):
                    if inchide or ceas - r["galben"] != self.GALBEN_S:
                        incalcari.append((ceas, "galben", ceas - r["galben"], inchide))
                    r["rosu"] = ceas
                elif (inainte, c.stage) == ("red", "green"):
                    if inchide or ceas - r["rosu"] != self.ROSU_S:
                        incalcari.append((ceas, "roșu", ceas - r["rosu"], inchide))
                    if eticheta(c) != ordine[r["etapa"]]:
                        incalcari.append((ceas, "ordinea etapelor", r["etapa"], eticheta(c)))
                    r.update(etapa=eticheta(c), sosit=ceas, inchis=None, pornit=None)
                else:
                    incalcari.append((ceas, "trecere neașteptată", inainte, c.stage))
                r["afisata"] = stare

        for t in range(secunde):
            x = rnd.random()
            if x < p:
                fel = "tine" if x < p / 2 else "schimba"
                apasari[(fel, iv.tine(c, durate, PLAN_CYCLE) if fel == "tine" else iv.schimba(c, durate, PLAN_CYCLE))] += 1
            inainte = c.stage
            U.pas_plan(c, durate, PLAN_CYCLE, iv.amanat_s, iv.devreme)
            iv.dupa_decizie(c)
            vede(t, inainte)
            inainte = c.stage
            c.tick()
            vede(t + 1, inainte)
        return {"incalcari": incalcari, "etape": etape, "apasari": apasari}

    def test_zero_incalcari_pe_cinci_seminte(self):
        coduri, verzi_pe_etapa = Counter(), {0: set(), 1: set(), "scurta": set()}
        for samanta in (41, 42, 43, 44, 45):
            r = self.plimba(samanta)
            self.assertEqual(r["incalcari"][:5], [], samanta)
            self.assertGreater(len(r["etape"]), 400)
            self.assertGreater(r["apasari"][("tine", "ok")], 50, samanta)
            self.assertGreater(r["apasari"][("schimba", "ok")], 50, samanta)
            coduri.update(r["apasari"])
            for etapa, verde, _ in r["etape"]:
                verzi_pe_etapa[etapa].add(verde)
        # toate felurile de răspuns au apărut
        self.assertEqual(set(coduri), {("tine", "ok"), ("tine", "verde_maxim"), ("tine", "schimbare_pornita"), ("tine", "etapa_scurta"),
                                       ("tine", "schimbare_ceruta"), ("schimba", "schimbare_ceruta"),
                                       ("schimba", "ok"), ("schimba", "oricum"), ("schimba", "schimbare_pornita"), ("schimba", "etapa_scurta")})
        # marginile găsite: cel mai scurt verde e verdele minim cu degajarea (35 + 6 și 10 + 6), cel mai lung, planul cu amânările primite
        self.assertEqual((min(verzi_pe_etapa[0]), max(verzi_pe_etapa[0])), (41, 87))
        self.assertEqual((min(verzi_pe_etapa[1]), max(verzi_pe_etapa[1])), (16, 78))
        self.assertEqual(verzi_pe_etapa["scurta"], {3})

    def test_zero_incalcari_si_pe_celelalte_planuri(self):
        """Candidații 60/40/3 și 45/30/3 și planul de referință (a treia etapă e faza pietonilor): aceleași reguli, zero încălcări."""
        pietoni = {0: 1, 1: 2, 2: 0}
        for durate, ordine, margini in ((L.PLAN_60_40, None, {0: (41, 90), 1: (16, 85), "scurta": (3, 3)}),
                                        (L.PLAN_45_30, None, {0: (41, 90), 1: (16, 90), "scurta": (3, 3)}),
                                        (PLAN_REFERINTA, pietoni, {0: (41, 81), 1: (10, 88), 2: (16, 57)})):
            r = self.plimba(46, durate=durate, ordine=ordine)
            self.assertEqual(r["incalcari"][:5], [], durate)
            self.assertGreater(r["apasari"][("tine", "ok")], 50, durate)
            self.assertGreater(r["apasari"][("schimba", "ok")], 50, durate)
            gasit = {}
            for etapa, verde, _ in r["etape"]:
                gasit.setdefault(etapa, set()).add(verde)
            # marginile găsite în această plimbare; niciun verde peste cele 90 s ale controlerului
            self.assertEqual({e: (min(v), max(v)) for e, v in gasit.items()}, margini, durate)

    def test_martorul_prinde_o_incalcare(self):
        """Proba probei: dacă plafonul ar lipsi, verdele ar trece de 90 s, iar numărătoarea de mai sus l-ar vedea."""
        original = U.poate_amana
        U.poate_amana = lambda ctrl, durate, plan_cycle, amanat_s=0, devreme=False: U._in_plan(ctrl, plan_cycle)
        self.addCleanup(setattr, U, "poate_amana", original)
        r = self.plimba(41, secunde=6000)
        self.assertTrue(any(i[1] == "peste verdele maxim" for i in r["incalcari"]))


class TestCuratenie(unittest.TestCase):
    """Anunțul doar citește: nu trimite nimic la SUMO, nu schimbă controlerul și nu aruncă."""

    def test_controlerul_adevarat_ramane_neatins(self):
        verificate, pietoni_adevarati, coduri = 0, 0, Counter()
        for fabrica, samanta in ((semafor_corectat, 51), (semafor_vechi, 52)):
            for c in [copie(fabrica()), *stari_la_intamplare(fabrica, 60, samanta)]:
                traci = c.t
                for durate in (PLAN_OBSERVAT, PLAN_REFERINTA):
                    for amanat_s, devreme in ((0, False), (15, False), (30, False), (0, True)):
                        inainte = copy.deepcopy({k: v for k, v in vars(c).items() if k != "t"})
                        a = U.anunt_plan(c, durate, PLAN_CYCLE, amanat_s, devreme)
                        self.assertEqual({k: v for k, v in vars(c).items() if k != "t"}, inainte)
                        self.assertIs(c.t, traci)
                        self.assertEqual(traci.trafficlight.trimise, [])
                        self.assertIsNotNone(a, (fel(c), durate, amanat_s, devreme))
                        self.assertEqual(set(a), CHEI_ANUNT)
                        self.assertEqual(json.loads(json.dumps(a)), a)
                        self.assertEqual((a["amanat_s"], a["devreme"]), (amanat_s, devreme))
                        for cheie in ("verde_urmator", "pana_la_pornire_s", "pana_la_verde_s"):
                            self.assertIs(type(a[cheie]), int)
                        # din orice stare: codul e „ok” exact când secunda intervenției e spusă, iar atunci intervenția chiar mută verdele
                        self.assertEqual(a["amanare"] == "ok", a["daca_amana_s"] is not None, (fel(c), durate, amanat_s, devreme, a))
                        self.assertEqual(a["schimbare"] == "ok", a["daca_schimba_s"] is not None, (fel(c), durate, amanat_s, devreme, a))
                        if a["amanare"] == "ok":
                            self.assertGreater(a["daca_amana_s"], a["pana_la_verde_s"])
                        if a["schimbare"] == "ok":
                            self.assertLess(a["daca_schimba_s"], a["pana_la_verde_s"])
                        # faza de pietoni adevărată sub un plan cu etapă scurtă nu e o etapă a planului (H3)
                        in_afara = (hasattr(c, "stare_scurta") and durate[2] < c.min_green and c.current == PLAN_CYCLE[2]
                                    and pasi.pe_verde(c) and not c.scurta)
                        if in_afara:
                            self.assertEqual((a["amanare"], a["schimbare"]), ("in_afara_planului", "in_afara_planului"))
                            pietoni_adevarati += 1
                        elif devreme and pasi.pe_verde(c) and not getattr(c, "scurta", False) and c.current in PLAN_CYCLE:
                            self.assertEqual((a["amanare"], a["schimbare"]), ("schimbare_ceruta", "schimbare_ceruta"))
                        coduri.update((("tine", a["amanare"]), ("schimba", a["schimbare"])))
                        verificate += 1
        self.assertEqual(verificate, 2 * 61 * 2 * 4)
        self.assertEqual(pietoni_adevarati, 40)                      # starea H3 apare între cele 976 de anunțuri
        self.assertLessEqual({"ok", "schimbare_pornita", "in_afara_planului", "schimbare_ceruta", "verde_maxim", "oricum", "fara_efect"},
                             {cod for _, cod in coduri})
        self.assertGreater(coduri[("tine", "fara_efect")], 0)        # și amânarea fără efect apare între stările la întâmplare
        self.assertGreater(coduri[("schimba", "fara_efect")], 0)

    def test_copia_muta_nu_ajunge_la_traci(self):
        c = semafor_corectat()
        del c.t.trafficlight.trimise[:]
        m = U.copie_muta(c)
        self.assertIsNot(m.t, c.t)
        for _ in range(300):
            U.pas_plan(m, PLAN_OBSERVAT, PLAN_CYCLE)
            m.tick()
        self.assertGreater(m.switches, 3)
        self.assertEqual((c.switches, c.green_time, c.t.trafficlight.trimise), (0, 0, []))

    def test_date_gresite_si_verde_care_nu_vine_dau_none(self):
        c = semafor_corectat()
        for durate in ((72, 48), (), None, "abc", ("x", 48, 3), 72):
            self.assertIsNone(U.anunt_plan(c, durate, PLAN_CYCLE), durate)
        # o durată greșită se vede la intrare, chiar dacă redarea n-ar ajunge la etapa ei
        self.assertIsNone(U.anunt_plan(c, (72, "x", 3), PLAN_CYCLE))
        self.assertIsNone(U.anunt_plan(object(), PLAN_OBSERVAT, PLAN_CYCLE))             # fără câmpurile controlerului
        self.assertIsNone(U.anunt_plan(None, PLAN_OBSERVAT, PLAN_CYCLE))
        self.assertIsNone(U.anunt_plan(c, PLAN_OBSERVAT, None))
        self.assertIsNone(U.anunt_plan(c, PLAN_OBSERVAT, PLAN_CYCLE, amanat_s="mult"))
        c.current = 3                                                                    # în afara planului, cu un plan fără faze
        self.assertIsNone(U.anunt_plan(c, PLAN_OBSERVAT, []))
        c = semafor_corectat()
        self.assertIsNone(U.anunt_plan(c, (10 ** 6, 48, 3), PLAN_CYCLE))                 # verdele nu apare în 400 s
        self.assertIsNone(U.anunt_plan(c, (U.LIMITA_REDARE_S, 48, 3), PLAN_CYCLE))
        self.assertIsNotNone(U.anunt_plan(c, (U.LIMITA_REDARE_S - 5, 48, 3), PLAN_CYCLE))   # iar la margine, vine în secunda 400
        self.assertEqual(U.LIMITA_REDARE_S, 400)

        class Stricat(SemaforCuPietoni):
            def request(self, *a, **k):
                raise RuntimeError("stricat")

        s = semafor_corectat()
        s.__class__ = Stricat
        self.assertIsNone(U.anunt_plan(s, PLAN_OBSERVAT, PLAN_CYCLE))                    # nici o excepție a controlerului nu iese din anunț

    def test_amanarea_care_trece_de_limita_redarii(self):
        # anunțul de bază există, dar după amânare verdele ar veni peste limita redării: nu se promite nimic, deci nici nu se primește
        c = semafor_vechi()
        c.max_green = 10 ** 4
        durate = (U.LIMITA_REDARE_S - 10, 48, 12)
        a = U.anunt_plan(c, durate, PLAN_CYCLE)
        self.assertEqual((a["pana_la_verde_s"], a["amanare"], a["daca_amana_s"]), (U.LIMITA_REDARE_S - 5, "prea_departe", None))
        self.assertEqual((a["schimbare"], a["daca_schimba_s"]), ("ok", 10 + 5))          # verdele minim, galbenul și roșul
        iv = U.Interventii()
        self.assertEqual(iv.tine(c, durate, PLAN_CYCLE), "prea_departe")
        self.assertEqual((iv.amanat_s, iv.devreme), (0, False))
        # fără niciun anunț de bază (verdele nu vine în limită), nicio intervenție nu se primește
        fara_anunt = (U.LIMITA_REDARE_S, 48, 12)
        self.assertIsNone(U.anunt_plan(c, fara_anunt, PLAN_CYCLE))
        self.assertEqual((iv.tine(c, fara_anunt, PLAN_CYCLE), iv.schimba(c, fara_anunt, PLAN_CYCLE)), ("prea_departe", "prea_departe"))
        self.assertEqual((iv.amanat_s, iv.devreme), (0, False))

    def test_datele_care_nu_sunt_bune_dau_none_pe_ambele_controlere(self):
        """Pe controlerul vechi, duratele prea scurte dădeau un anunț întreg (planul nu ajungea la durata lipsă), iar o amânare
        negativă ori cu virgulă era primită: datele se judecă la intrare, la fel pe ambele controlere."""
        for fabrica in (semafor_corectat, semafor_vechi):
            c = fabrica()
            trimise = list(c.t.trafficlight.trimise)
            bun = U.anunt_plan(c, PLAN_OBSERVAT, PLAN_CYCLE)
            self.assertEqual((bun["verde_urmator"], bun["pana_la_verde_s"]), (1, 77))
            self.assertEqual(U.anunt_plan(c, list(PLAN_OBSERVAT), tuple(PLAN_CYCLE)), bun)          # liste ori tupluri, la fel
            for durate in ((72,), (72, 48), (), (72, 48, 3, 5), (72.0, 48, 3), (72, 48, 3.5), (-1, 48, 3), (72, "x", 3), (72, None, 3),
                           (True, 48, 3), None, "abc", 72, {0: 72, 1: 48, 2: 3}):
                self.assertIsNone(U.anunt_plan(c, durate, PLAN_CYCLE), (fabrica.__name__, durate))
            for amanat_s in (-1000, -15, 7, 15.5, 15.0, "15", None, True):
                self.assertIsNone(U.anunt_plan(c, PLAN_OBSERVAT, PLAN_CYCLE, amanat_s), (fabrica.__name__, amanat_s))
            for devreme in (1, 0, "da", None):
                self.assertIsNone(U.anunt_plan(c, PLAN_OBSERVAT, PLAN_CYCLE, 0, devreme), (fabrica.__name__, devreme))
            for plan_cycle in ([0, 1], [0, 1, 2, 3], [], None, "012", [0, 1, "2"], [0, 1, -2], [0, 1, 2.0], [0, 1, 1], [0, 1, c.n], [5, 6, 7]):
                self.assertIsNone(U.anunt_plan(c, PLAN_OBSERVAT, plan_cycle), (fabrica.__name__, plan_cycle))
            # (15, cu „Schimbă acum” pus) e o stare la care `Interventii` nu ajunge, dar redarea ei e cea a lui `pas_plan`: amânarea nu mai contează
            a, b = U.anunt_plan(c, PLAN_OBSERVAT, PLAN_CYCLE, 15, True), U.anunt_plan(c, PLAN_OBSERVAT, PLAN_CYCLE, 0, True)
            self.assertEqual(a, {**b, "amanat_s": 15})
            self.assertEqual((a["devreme"], a["amanare"], a["schimbare"]), (True, "schimbare_ceruta", "schimbare_ceruta"))
            for amanat_s in (0, 15, 30, 45):                                                        # amânările bune sunt scrise întocmai
                a = U.anunt_plan(c, PLAN_OBSERVAT, PLAN_CYCLE, amanat_s)
                self.assertEqual((a["amanat_s"], type(a["amanat_s"]), a["pana_la_verde_s"]), (amanat_s, int, 77 + amanat_s))
            self.assertEqual((c.switches, c.green_time, c.stage, c.t.trafficlight.trimise), (0, 0, "green", trimise))   # controlerul, neatins

    def test_fazele_care_nu_sunt_ale_controlerului_nu_dau_anunt_nici_in_plina_schimbare(self):
        # cu o schimbare deja pornită, redarea ar găsi verdele țintei înainte să ceară vreo fază a planului: fazele se judecă la intrare
        c = semafor_corectat()
        fara_agent(c)
        pana_la(c, PLAN_OBSERVAT, lambda k: not pasi.pe_verde(k))
        self.assertEqual(U.anunt_plan(c, PLAN_OBSERVAT, PLAN_CYCLE)["verde_urmator"], 1)
        for plan_cycle in ([5, 6, 7], [0, 1, c.n], [0, 0, 1]):
            self.assertIsNone(U.anunt_plan(c, PLAN_OBSERVAT, plan_cycle), plan_cycle)
        self.assertEqual(c.n, 5)

    def test_starea_ramasa_din_modul_agentului(self):
        """`via_scurta`, rămas pus de agentul pe două etape, nu ajunge în redare: sub un plan fix, live_twin îl scoate înaintea deciziei,
        iar etapa scurtă ține cât cere planul, nu cele 3 s după care agentul trece singur mai departe."""
        c = semafor_corectat()
        c.via_scurta = True
        t = ruleaza(c, 0, 1, lambda k: pe(k, 1) and k.green_time >= 12)      # agentul cere Dacia...
        ruleaza(c, t, 0, lambda k: not pasi.pe_verde(k))                     # ...apoi axa Magheru–Catargiu: semaforul pornește spre etapa scurtă
        self.assertEqual((c.spre_scurta, c.via_scurta, pasi.pas(c), c.ramas_degajare), (True, True, "degajare", 5))
        a = U.anunt_plan(c, PLAN_REFERINTA, PLAN_CYCLE)
        self.assertTrue(c.via_scurta)                                        # anunțul nu atinge steagul controlerului adevărat
        sub_plan = copie(c)
        fara_agent(sub_plan)                                                 # ce face live_twin când trece pe un plan fix
        real = pana_la(sub_plan, PLAN_REFERINTA, lambda k: pe(k, 0))
        self.assertEqual((a["verde_urmator"], a["pana_la_verde_s"], a["pana_la_pornire_s"]), (0, real, 0))
        self.assertEqual(real, 5 + 3 + 2 + 12 + 3 + 2)                       # degajarea rămasă, galbenul, roșul, etapa scurtă ținută cele 12 s ale planului, 3 + 2
        self.assertEqual(pana_la(copie(c), PLAN_REFERINTA, lambda k: pe(k, 0)), 5 + 3 + 2 + 3 + 3 + 2)   # cu steagul rămas pus, etapa scurtă ar ține 3 s


class TestInAfaraPlanului(unittest.TestCase):
    """Din fazele care nu sunt ale planului, rămase dintr-o comandă manuală, planul se întoarce la faza 0, iar anunțul o spune."""

    def drumul(self, c, durate) -> list:
        """Anunțul fiecărei secunde, până la verdele fazei 0, și secundele adevărate rămase până la el."""
        anunturi = []
        while not pe(c, 0):
            anunturi.append((U.anunt_plan(c, durate, PLAN_CYCLE), pasi.pe_verde(c), c.current))
            secunda(c, durate)
            self.assertLess(len(anunturi), 200)
        return [(a, curat, faza, len(anunturi) - i) for i, (a, curat, faza) in enumerate(anunturi)]

    def test_fazele_3_si_4(self):
        for fabrica in (semafor_corectat, semafor_vechi):
            for faza in (3, 4):
                for durate in (PLAN_OBSERVAT, PLAN_REFERINTA):
                    c = fabrica()
                    ruleaza(c, 0, faza, lambda k: ajuns(k, faza))            # comanda manuală, ca în tests/test_pasi.py
                    fara_agent(c)
                    drum = self.drumul(c, durate)
                    self.assertEqual(drum[0][3], pasi.verde_min_s(c, faza) + pasi.tranzitie_s(c, faza, False, 0))
                    for a, curat, f, ramas in drum:
                        self.assertEqual((a["verde_urmator"], a["pana_la_verde_s"]), (0, ramas))
                        cod = "in_afara_planului" if curat else "schimbare_pornita"
                        self.assertEqual((a["amanare"], a["schimbare"], a["daca_amana_s"], a["daca_schimba_s"]), (cod, cod, None, None))
                    iv = U.Interventii()
                    c = fabrica()
                    ruleaza(c, 0, faza, lambda k: ajuns(k, faza))
                    self.assertEqual((iv.tine(c, durate, PLAN_CYCLE), iv.schimba(c, durate, PLAN_CYCLE)), ("in_afara_planului",) * 2)
                    self.assertEqual((iv.amanat_s, iv.devreme), (0, False))

    def test_faza_de_pietoni_care_nu_e_etapa_scurta(self):
        # planul observat are a treia etapă scurtă; aici semaforul e pe faza de pietoni adevărată, cerută de om
        c = semafor_corectat()
        ruleaza(c, 0, 2, lambda k: ajuns(k, 2))
        fara_agent(c)
        self.assertFalse(c.scurta)
        drum = self.drumul(copie(c), PLAN_OBSERVAT)
        self.assertEqual(drum[0][3], 10 + 6 + 3 + 2)                         # verdele minim, degajarea, galbenul, roșul
        for a, curat, f, ramas in drum:
            self.assertEqual((a["verde_urmator"], a["pana_la_verde_s"]), (0, ramas))
            if curat and f == 2:                                             # cât ține faza de pietoni adevărată, nimic nu se primește
                self.assertEqual((a["amanare"], a["schimbare"], a["daca_amana_s"], a["daca_schimba_s"]), ("in_afara_planului",) * 2 + (None, None))
        # hotărârea de după prima felie (H3): sub un plan cu etapă scurtă, faza de pietoni adevărată nu e o etapă a planului
        # (a treia lui etapă e golirea centrului), deci aici nu se primește nicio intervenție, ca pe fazele 3 și 4
        a = U.anunt_plan(c, PLAN_OBSERVAT, PLAN_CYCLE)
        self.assertEqual((a["amanare"], a["schimbare"]), ("in_afara_planului", "in_afara_planului"))
        self.assertEqual((a["pana_la_verde_s"], a["daca_amana_s"], a["daca_schimba_s"]), (21, None, None))
        k, iv = copie(c), U.Interventii()
        self.assertEqual((iv.tine(k, PLAN_OBSERVAT, PLAN_CYCLE), iv.schimba(k, PLAN_OBSERVAT, PLAN_CYCLE)), ("in_afara_planului",) * 2)
        self.assertEqual((iv.amanat_s, iv.devreme), (0, False))
        self.assertEqual(pana_la(k, PLAN_OBSERVAT, lambda x: pe(x, 0), iv), 21)
        # de ce e o hotărâre, nu „fără efect”: cu amânarea pusă cu de-a sila, verdele fazei 0 ar veni în 23 s, nu în 21
        # (după litera regulilor vechi, „Ține verdele” se primea aici); „Schimbă acum” pus cu de-a sila n-ar muta nimic
        fortat = U.Interventii()
        fortat.amanat_s = U.PAS_AMANARE_S
        self.assertEqual(pana_la(copie(c), PLAN_OBSERVAT, lambda x: pe(x, 0), fortat), 23)
        fortat = U.Interventii()
        fortat.devreme = True
        self.assertEqual(pana_la(copie(c), PLAN_OBSERVAT, lambda x: pe(x, 0), fortat), a["pana_la_verde_s"])
        # aceeași stare sub planul de referință: acolo faza 2 chiar e etapa planului, deci regulile rămân cele de dinainte
        a = U.anunt_plan(c, PLAN_REFERINTA, PLAN_CYCLE)
        self.assertEqual((a["amanare"], a["schimbare"], a["pana_la_verde_s"], a["daca_amana_s"], a["daca_schimba_s"]), ("ok", "fara_efect", 21, 32, None))
        # iar controlerul vechi nu are etapă scurtă: pe faza 2, sub 72/48/3, tot ca înainte
        v = semafor_vechi()
        ruleaza(v, 0, 2, lambda k: ajuns(k, 2))
        a = U.anunt_plan(v, PLAN_OBSERVAT, PLAN_CYCLE)
        self.assertEqual((a["amanare"], a["schimbare"], a["pana_la_verde_s"], a["daca_amana_s"], a["daca_schimba_s"]), ("ok", "fara_efect", 15, 23, None))

    def test_o_schimbare_deja_pornita_spre_o_faza_din_afara_planului(self):
        # schimbarea pornită nu se mai oprește: verdele următor e al țintei ei, apoi planul se întoarce la faza 0
        c = semafor_corectat()
        ruleaza(c, 0, 3, lambda k: not pasi.pe_verde(k) and k.target == 3)
        fara_agent(c)
        a = U.anunt_plan(c, PLAN_OBSERVAT, PLAN_CYCLE)
        self.assertEqual((a["verde_urmator"], a["pana_la_pornire_s"], a["pana_la_verde_s"]), (3, 0, pasi.pana_la_tinta_s(c)))
        self.assertEqual(pana_la(c, PLAN_OBSERVAT, lambda k: pe(k, 3)), a["pana_la_verde_s"])


class TestCartonasul(unittest.TestCase):
    """Textul de pe ecran al planului de referință spune duratele pe care le ține controlerul, nu pe cele din configurație."""

    def test_textul_planului_de_referinta_e_cel_al_controlerului(self):
        from pathlib import Path
        html = (Path(__file__).resolve().parents[1] / "src" / "romana" / "dashboard" / "static" / "index.html").read_text(encoding="utf-8")
        a, b, c = REFERINTA_PE_GEAMANUL_CORECTAT["verde_s"]
        js = chr(92) + "u00a0"
        self.assertIn(f"verde {a}{js}s Magheru–Catargiu, {b}{js}s Dacia, {c}{js}s pietoni", html)          # textul din confirmare (MODURI.fix.text)
        self.assertIn(f"verde {a}&nbsp;s Magheru–Catargiu, {b}&nbsp;s Dacia, {c}&nbsp;s pietoni", html)   # cartonașul


if __name__ == "__main__":
    unittest.main()
