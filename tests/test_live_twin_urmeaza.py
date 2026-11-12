"""Câmpul `urmeaza` din starea geamănului (live_twin.py): anunțul „Ce urmează”, cât conduce un plan fix. Fără SUMO.

Rulare, din rădăcina depozitului:  set PYTHONPATH=src && python -m unittest tests.test_live_twin_urmeaza
"""
import inspect
import json
import unittest

from romana.bridge import live_twin as L
from romana.common import load_json
from romana.control import pasi
from romana.control.controllers import fixed_phase_indices
from romana.control import urmeaza as U
from romana.control.faze import SemaforCuPietoni, info_v2

PLAN_CYCLE = [0, 1, 2]


class _Semafor:
    def __init__(self):
        self.trimise = []

    def setRedYellowGreenState(self, _id, s):
        self.trimise.append(s)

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


class TestStareaUrmeaza(unittest.TestCase):
    def test_fara_plan_fix_nu_se_anunta_nimic(self):
        # agentul, Max-Pressure și comanda manuală nu au un plan de rejucat: bucla lasă `durate_plan` pe None
        self.assertIsNone(L.stare_urmeaza(semafor(), None, PLAN_CYCLE))

    def test_pe_un_plan_e_anuntul_din_urmeaza(self):
        c = semafor()
        scrise, sosiri = [], []
        for t in range(300):                       # două tururi ale planului observat, ca în buclă: decizia, pasul, starea
            comutari = c.switches
            L.pas_plan(c, L.PLAN_OBSERVAT, PLAN_CYCLE)
            c.tick()
            if c.switches > comutari and not c.scurta:
                sosiri.append((t, c.current))      # un verde nou care nu e etapa scurtă
            st = L.stare_urmeaza(c, L.PLAN_OBSERVAT, PLAN_CYCLE)
            self.assertEqual(st, U.anunt_plan(c, L.PLAN_OBSERVAT, PLAN_CYCLE))
            self.assertIsNotNone(st)
            self.assertEqual(json.loads(json.dumps(st, ensure_ascii=False)), st)       # starea se scrie în sim_state.json
            scrise.append(st)
        self.assertGreater(c.switches, 5)
        # ce scrie geamănul e adevărat: verdele anunțat în starea de după pasul t e al fazei care chiar vine, peste atâția pași
        self.assertEqual(sosiri, [(76, 1), (137, 0), (214, 1), (275, 0)])              # ciclul de 138 s
        verificate = 0
        for t, st in enumerate(scrise):
            urmatoarea = next(((u, faza) for u, faza in sosiri if u > t), None)
            if urmatoarea is not None:
                self.assertEqual((st["verde_urmator"], st["pana_la_verde_s"]), (urmatoarea[1], urmatoarea[0] - t), t)
                verificate += 1
        self.assertEqual(verificate, 275)

    def test_la_pornire_planul_observat_anunta_dacia_in_77_s(self):
        st = L.stare_urmeaza(semafor(), L.PLANURI_FIXE["plan_observat"], PLAN_CYCLE)
        self.assertEqual(st, {"verde_urmator": 1, "pana_la_pornire_s": 67, "pana_la_verde_s": 77, "amanat_s": 0, "devreme": False,
                              "amanare": "ok", "schimbare": "ok", "daca_amana_s": 92, "daca_schimba_s": 46})

    def test_toate_planurile_buclei_trec_de_verificarea_datelor(self):
        # anunțul își verifică datele la intrare (trei durate și trei faze, numere întregi): duratele și fazele pe care le dă bucla trec
        plan_cycle = fixed_phase_indices()                                            # cum îl ia bucla (live_twin.py, r. 274–275)
        plan_green = {i: load_json("network.json")["romana_faze"][i]["durata_fixa"] for i in plan_cycle}
        planuri = [*L.PLANURI_FIXE.values(), tuple(plan_green[i] for i in plan_cycle)]
        self.assertEqual(len(planuri), 7)
        for durate in planuri:
            st = L.stare_urmeaza(semafor(), durate, plan_cycle)
            self.assertIsNotNone(st, durate)
            self.assertEqual(st["verde_urmator"], 1, durate)

    def test_interventiile_ajung_la_anunt(self):
        c = semafor()
        self.assertEqual(L.stare_urmeaza(c, L.PLAN_OBSERVAT, PLAN_CYCLE, 15), U.anunt_plan(c, L.PLAN_OBSERVAT, PLAN_CYCLE, 15, False))
        self.assertEqual(L.stare_urmeaza(c, L.PLAN_OBSERVAT, PLAN_CYCLE, devreme=True)["pana_la_verde_s"], 46)

    def test_o_exceptie_a_anuntului_nu_iese_din_stare(self):
        def arunca(*_a, **_k):
            raise RuntimeError("anunț stricat")

        self.addCleanup(setattr, L, "anunt_plan", L.anunt_plan)
        L.anunt_plan = arunca
        self.assertIsNone(L.stare_urmeaza(semafor(), L.PLAN_OBSERVAT, PLAN_CYCLE))     # bucla geamănului nu prinde excepțiile
        self.assertIsNone(L.stare_urmeaza(semafor(), None, PLAN_CYCLE))

    def test_date_gresite_dau_none(self):
        self.assertIsNone(L.stare_urmeaza(semafor(), (72, 48), PLAN_CYCLE))
        self.assertIsNone(L.stare_urmeaza(object(), L.PLAN_OBSERVAT, PLAN_CYCLE))

    def test_starea_nu_atinge_semaforul(self):
        c = semafor()
        del c.t.trafficlight.trimise[:]
        inainte = dict(vars(c))
        L.stare_urmeaza(c, L.PLAN_OBSERVAT, PLAN_CYCLE)
        self.assertEqual((vars(c), c.t.trafficlight.trimise), (inainte, []))
        self.assertEqual(L.stare_pasi(c, 0, {"mod": "program"})["pas"], "verde")       # câmpurile pașilor rămân cum erau

    def test_bucla_foloseste_pas_plan_si_scrie_cheia(self):
        # bucla adevărată cere SUMO (TestBucla, în tests/test_live_twin_pasi.py); aici, doar că legăturile sunt cele așteptate
        self.assertIs(L.pas_plan, U.pas_plan)
        sursa = inspect.getsource(L.main)
        # din felia a doua, planul primește și intervențiile „Ce urmează”, iar cheia poartă și ecoul lor (canal.py)
        self.assertIn("pas_plan(ctrl, durate_plan, plan_cycle, amanat_s, devreme)", sursa)
        self.assertIn('"urmeaza": canal.stare(stare_urmeaza(ctrl, durate_plan, plan_cycle, *canal.interventii()), ctrl, t, time.time())', sursa)
        self.assertEqual(sursa.count("durate_plan = None"), 1)
        self.assertEqual(pasi.CADENTA_S, L.CADENTA_S)


if __name__ == "__main__":
    unittest.main()
