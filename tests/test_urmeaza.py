"""„Ce urmează” (src/romana/control/urmeaza.py), verificat pe controlerele reale, fără SUMO.

Adevărul e controlerul: fiecare valoare afirmată aici e citită din urma lui (`SemaforCuPietoni`, din faze.py, și
`SignalController`, din signals.py), condus secundă cu secundă ca în live_twin: decizia planului, apoi pasul de 1 s.

Rulare, din rădăcina depozitului:  set PYTHONPATH=src && python -m unittest tests.test_urmeaza
"""
import copy
import random
import unittest

from romana.bridge import live_twin as L
from romana.common import load_json
from romana.control import urmeaza as U
from romana.control.controllers import fixed_phase_indices
from romana.control.faze import SemaforCuPietoni, info_v2
from romana.control.signals import SignalController
from tests.test_pasi import plimbare

PLAN_CYCLE = [0, 1, 2]              # ca `fixed_phase_indices()`: N–S, E–V, a treia etapă
PLAN_REFERINTA = (36, 28, 12)       # duratele planului de referință din config/network.json (`durata_fixa`)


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


if __name__ == "__main__":
    unittest.main()
