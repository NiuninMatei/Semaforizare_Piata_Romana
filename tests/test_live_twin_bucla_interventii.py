"""Bucla adevărată a geamănului, cu SUMO, cu intervențiile „Ce urmează” (canal.py, urmeaza.py).

O singură rulare a lui `live_twin.main`, cât de repede se poate (`--viteza 0`), într-un dosar temporar (nu în outputs/live,
unde poate rula geamănul dispeceratului), la prioritate scăzută. Un cârlig pus pe `stare_pasi` scrie `interventie.json` (și,
la un scenariu, `command.json`) după starea unor secunde simulate alese din mersul semaforului, și înregistrează în fiecare
secundă faza și pasul controlerului, culorile semaforului citite direct din SUMO (`getRedYellowGreenState`), modul și cheia
`urmeaza` întreagă, așa cum se scrie în stare. Scenariile, în ordinea din rulare:

- ciclul întâi, fără nicio intervenție (doar un fișier tăiat la mijloc și unul rămas dinaintea pornirii);
- „Amână cu 15 s” pe faza 0, în ciclul al doilea;
- „Schimbă acum” pe faza 0, apoi trei amânări pe faza 1 (a treia peste verdele maxim) și un „Schimbă acum” în galben, în al
  treilea;
- o amânare primită, apoi o comandă manuală (o depășește), o amânare în timpul ei (respinsă), întoarcerea pe program, în al
  patrulea; apoi cel puțin un ciclu întreg fără intervenții.
"""
from __future__ import annotations

import contextlib
import io
import json
import shutil
import tempfile
import time
import unittest
from pathlib import Path

from romana.bridge import live_twin as L
from romana.control import canal as C
from romana.control import urmeaza as U
from romana.control.faze import ETAPA_SCURTA_S
from tests.test_live_twin_pasi import lipseste_pentru_geaman

DURATA_S = 760          # ≈5,5 cicluri de 138 s: patru cicluri cu scenarii și cel puțin unul întreg fără nimic


class TestBuclaCuInterventii(unittest.TestCase):
    """Intervențiile trec prin `interventie.json`, prin `citeste_interventie` și prin canal până la semaforul din SUMO."""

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
        cls.stari, cls.urmeaza, cls.scrise = [], {}, []  # o înregistrare pe secundă; cheia `urmeaza` pe secundă; ce s-a scris
        cls.in_fisier = {}                                # timp_sim -> cheia `urmeaza` citită din sim_state.json (scris la secunda dinainte)
        cls.ctrl = None
        cls.pre_ts = time.time()                          # fișierul rămas dinaintea pornirii: nu se aplică
        (cls.d / "interventie.json").write_text(json.dumps({"tip": "amana", "timestamp": cls.pre_ts}), encoding="utf-8")
        originala = L.stare_pasi
        st_plan = {"n0": 1, "n1": 0, "sw": 0, "faza1_dupa_c": None, "e_t": None}   # faza 0 e pe verde de la t = 0
        cls.ev = {}                                        # scenariu -> secunda (timp_sim) după care s-a scris

        def scrie_iv(tip, eticheta, t):
            # canalul ignoră un timestamp egal cu cel de dinainte, iar ceasul Windows are pași de ≈15,6 ms: două apăsări la secunde
            # simulate vecine ar putea primi același timestamp, deci fiecare e cu cel puțin 1 ms după cea dinainte
            ts = max(time.time(), cls.scrise[-1]["ts"] + 0.001) if cls.scrise else time.time()
            (cls.d / "interventie.json").write_text(json.dumps({"tip": tip, "timestamp": ts}), encoding="utf-8")
            cls.scrise.append({"eticheta": eticheta, "tip": tip, "ts": ts, "t": t})

        def scrie_cmd(c, eticheta, t):
            (cls.d / "command.json").write_text(json.dumps(c), encoding="utf-8")
            cls.ev[eticheta] = t

        def inregistreaza(ctrl, t, cmd):
            import traci

            st = originala(ctrl, t, cmd)
            cls.ctrl = ctrl
            with contextlib.suppress(FileNotFoundError):     # starea scrisă de buclă la secunda dinainte (la t = 1 nu e încă)
                scrisa = json.loads((cls.d / "sim_state.json").read_text(encoding="utf-8"))
                cls.in_fisier[scrisa["timp_sim"]] = scrisa["urmeaza"]
            if ctrl.switches > st_plan["sw"]:
                st_plan["sw"] = ctrl.switches
                if ctrl.current == 0 and not ctrl.scurta:
                    st_plan["n0"] += 1
                if ctrl.current == 1:
                    st_plan["n1"] += 1
            cls.stari.append({"t": t, "faza": ctrl.current, "scurta": bool(getattr(ctrl, "scurta", False)), "etapa": ctrl.stage,
                              "sw": ctrl.switches, "gt": ctrl.green_time, "mod": cmd.get("mod"), "pas": st["pas"],
                              "culori": traci.trafficlight.getRedYellowGreenState("romana")})
            n0, verde = st_plan["n0"], ctrl.stage == "green" and ctrl.ramas_degajare is None
            if t == 5:                                                  # un fișier tăiat la mijloc
                (cls.d / "interventie.json").write_text('{"tip": "amana", "times', encoding="utf-8")
                cls.ev["taiat"] = t
            elif n0 == 2 and ctrl.current == 0 and verde and ctrl.green_time == 20 and "b" not in cls.ev:
                cls.ev["b"] = t
                scrie_iv("amana", "b", t)
            elif n0 == 3 and ctrl.current == 0 and verde and ctrl.green_time == 20 and "c" not in cls.ev:
                cls.ev["c"] = t
                scrie_iv("schimba", "c", t)
            elif n0 == 3 and ctrl.current == 1 and verde and ctrl.green_time in (5, 6, 7):
                cls.ev.setdefault("d", t)
                scrie_iv("amana", f"d{ctrl.green_time - 4}", t)
            elif n0 == 3 and ctrl.current == 1 and ctrl.stage == "yellow" and "d_galben" not in cls.ev:
                cls.ev["d_galben"] = t
                scrie_iv("schimba", "d_galben", t)
            elif n0 == 4 and ctrl.current == 0 and verde and ctrl.green_time == 15 and "e" not in cls.ev:
                cls.ev["e"] = t
                scrie_iv("amana", "e", t)
            elif "e" in cls.ev and t == cls.ev["e"] + 1:
                scrie_cmd({"mod": "manual", "faza": 0, "timestamp": 10.0}, "e_manual", t)
            elif "e" in cls.ev and t == cls.ev["e"] + 5:
                scrie_iv("amana", "e_in_manual", t)
            elif "e" in cls.ev and t == cls.ev["e"] + 15:
                scrie_cmd({"mod": "program", "timestamp": 11.0}, "e_program", t)
            return st

        class CanalInregistrat(C.Canal):
            def stare(self, anunt, ctrl, t, acum):
                st = super().stare(anunt, ctrl, t, acum)
                cls.urmeaza[t] = json.loads(json.dumps(st))
                return st

        for nume, valoare in (("LIVE", cls.d), ("ia_lacatul", lambda dosar=None: lacat), ("stare_pasi", inregistreaza),
                              ("Canal", CanalInregistrat)):
            cls.addClassCleanup(setattr, L, nume, getattr(L, nume))
            setattr(L, nume, valoare)
        with contextlib.redirect_stdout(io.StringIO()):
            # pe profilul de referință: scenariile depind de ciclurile semaforului, nu de cerere, iar profilul nu se schimbă la 15 min
            L.main(["--durata", str(DURATA_S), "--viteza", "0", "--trafic", "profil"])
        cls.final = json.loads((cls.d / "sim_state.json").read_text(encoding="utf-8"))
        cls.dupa_t = {s["t"]: s for s in cls.stari}

    # --- ajutoare ---
    def ts_de(self, eticheta):
        return next(s["ts"] for s in self.scrise if s["eticheta"] == eticheta)

    def ecouri(self, ts):
        """(t, ecoul din `interventie`) pentru fiecare stare în care ecoul intervenției cu acest timestamp se vede."""
        return [(t, u["interventie"]) for t, u in sorted(self.urmeaza.items()) if u["interventie"] and u["interventie"]["timestamp"] == ts]

    def respinse(self, ts):
        return [(t, u["respinsa"]) for t, u in sorted(self.urmeaza.items()) if u["respinsa"] and u["respinsa"]["timestamp"] == ts]

    def verde_nou_dupa(self, k):
        """Indicele primei stări de după starea k cu un verde nou care nu e etapa scurtă (ca `verde_urmator` din anunț)."""
        s = self.stari[k]
        return next((m for m in range(k + 1, len(self.stari)) if self.stari[m]["sw"] > s["sw"] and self.stari[m]["etapa"] == "green"
                     and not self.stari[m]["scurta"]), None)

    def galben_dupa(self, t0):
        """Prima secundă de după t0 în care SUMO arată galben pe vreo legătură: sfârșitul verdelui început la t0."""
        return next(s["t"] for s in self.stari if s["t"] > t0 and "y" in s["culori"])

    def inceput_verde(self, faza, al_catelea):
        """Secunda în care începe al n-lea verde (de la 1) al fazei, după stările înregistrate (faza 0 are și verdele de la t = 0)."""
        porniri = [0] if faza == 0 else []
        porniri += [s["t"] for k, s in enumerate(self.stari) if k and s["sw"] > self.stari[k - 1]["sw"] and s["faza"] == faza and not s["scurta"]]
        return porniri[al_catelea - 1]

    # --- scenariile ---
    def test_rularea_intreaga_si_scenariile_pornite(self):
        self.assertEqual([s["t"] for s in self.stari], list(range(1, DURATA_S + 1)))      # fișierul tăiat n-a oprit bucla
        self.assertEqual(set(self.urmeaza), set(range(1, DURATA_S + 1)))
        for e in ("taiat", "b", "c", "d", "d_galben", "e", "e_manual", "e_program"):
            self.assertIn(e, self.ev)
        self.assertEqual((self.final["timp_sim"], self.final["mod"], self.final["mod_program"]), (DURATA_S, "program", "plan_observat"))

    def test_cheia_urmeaza_ajunge_intreaga_in_sim_state(self):
        """Ce întoarce canalul e chiar ce scrie bucla în sim_state.json, secundă de secundă, cu ecourile cu tot."""
        self.assertEqual(set(self.in_fisier), set(range(1, DURATA_S)))
        diferite = [t for t in range(1, DURATA_S) if self.in_fisier[t] != self.urmeaza[t]]
        self.assertEqual(diferite, [])
        self.assertEqual(self.final["urmeaza"], self.urmeaza[DURATA_S])
        cu_ecou = [t for t, u in self.in_fisier.items() if u["interventie"]]
        cu_respinsa = [t for t, u in self.in_fisier.items() if u["respinsa"]]
        self.assertGreater(len(cu_ecou), C.ECOU_APLICAT_S)                  # ecourile primite și aplicate se văd și în fișier
        self.assertGreaterEqual(len(cu_respinsa), C.ECOU_RESPINS_S)
        self.assertTrue(any(self.in_fisier[t]["interventie"]["stare"] == C.APLICATA for t in cu_ecou))

    def test_timestampurile_scrise_cresc_strict(self):
        ts = [s["ts"] for s in self.scrise]
        self.assertTrue(all(b > a for a, b in zip(ts, ts[1:])))

    def test_a_secunda_anuntata_a_verdelui_urmator_e_cea_reala(self):
        primite = sorted(e["citit_t"] for u in self.urmeaza.values() for e in [u["interventie"]] if e and e["cod"] == U.OK)
        verificate, gresite, fara_iv = 0, [], 0
        for k, s in enumerate(self.stari):
            a = self.urmeaza[s["t"]]["anunt"]
            if s["mod"] != "program" or a is None:
                continue
            j = self.verde_nou_dupa(k)
            if j is None:
                continue
            tj = self.stari[j]["t"]
            if any(s["t"] <= c < tj for c in primite) or any(self.stari[m]["mod"] != "program" for m in range(k, j + 1)):
                continue                       # o intervenție primită ori o schimbare de mod înainte de verde: anunțul se reface
            verificate += 1
            fara_iv += a["amanat_s"] == 0 and not a["devreme"]
            if (self.stari[j]["faza"], tj - s["t"]) != (a["verde_urmator"], a["pana_la_verde_s"]):
                gresite.append((s["t"], a["verde_urmator"], a["pana_la_verde_s"], self.stari[j]["faza"], tj - s["t"]))
        self.assertEqual(gresite, [])
        self.assertGreater(verificate, 500)
        self.assertGreater(fara_iv, 2 * 138)          # cel puțin două cicluri întregi fără nicio intervenție

    def test_a_planul_observat_72_48_3_ciclul_138(self):
        v0, v1 = self.inceput_verde(0, 1), self.inceput_verde(0, 2)
        self.assertEqual(v1 - v0, 138)
        self.assertEqual(self.inceput_verde(0, 6) - self.inceput_verde(0, 5), 138)    # și după toate intervențiile, același ciclu

    def test_b_amanarea_pe_faza_0_lungeste_verdele_real_cu_15_s(self):
        ts = self.ts_de("b")
        ec = self.ecouri(ts)
        self.assertTrue(ec)
        t_citit = self.ev["b"]
        self.assertEqual(ec[0][0], t_citit + 1)                          # ecoul apare în starea de după citire
        e0 = ec[0][1]
        self.assertEqual((e0["stare"], e0["cod"], e0["citit_t"], e0["amanat_s"], e0["mutat_s"], e0["verde"]),
                         (C.PRIMITA, U.OK, t_citit, 15, 15, 1))
        self.assertEqual(e0["promis_t"] - e0["plan_t"], 15)
        aplicata = [(t, e) for t, e in ec if e["stare"] == C.APLICATA]
        self.assertTrue(aplicata)
        self.assertTrue(all(e["stare"] == C.PRIMITA for t, e in ec if t < aplicata[0][0]))
        t_ap, e_ap = aplicata[0]
        self.assertEqual((t_ap, e_ap["aplicat_t"], e_ap["fata_de_plan_s"]), (e0["promis_t"], e0["promis_t"], 15))
        self.assertEqual((self.dupa_t[t_ap]["faza"], self.dupa_t[t_ap]["etapa"]), (1, "green"))
        self.assertEqual(ec[-1][0], t_ap + C.ECOU_APLICAT_S - 1)          # rămâne 30 de stări, apoi dispare
        # din culorile SUMO: verdele fazei 0 din ciclul al doilea ține cu exact 15 s mai mult decât în ciclul întâi
        plan = self.galben_dupa(self.inceput_verde(0, 1)) - self.inceput_verde(0, 1)
        real = self.galben_dupa(self.inceput_verde(0, 2)) - self.inceput_verde(0, 2)
        self.assertEqual(real - plan, 15)

    def test_c_schimba_acum_aduce_verdele_in_secunda_anuntata(self):
        ts = self.ts_de("c")
        ec = self.ecouri(ts)
        e0 = ec[0][1]
        self.assertEqual((e0["stare"], e0["cod"], e0["verde"]), (C.PRIMITA, U.OK, 1))
        self.assertLess(e0["mutat_s"], 0)
        k = next(i for i, s in enumerate(self.stari) if s["t"] == self.ev["c"])
        j = self.verde_nou_dupa(k)
        self.assertEqual((self.stari[j]["t"], self.stari[j]["faza"]), (e0["promis_t"], e0["verde"]))
        self.assertIn("G", self.stari[j]["culori"])
        e_ap = dict(ec)[e0["promis_t"]]
        self.assertEqual((e_ap["stare"], e_ap["aplicat_t"], e_ap["fata_de_plan_s"]), (C.APLICATA, e0["promis_t"], e0["mutat_s"]))
        # din culorile SUMO: verdele fazei 0 s-a terminat mai devreme decât în plan
        plan = self.galben_dupa(self.inceput_verde(0, 1)) - self.inceput_verde(0, 1)
        real = self.galben_dupa(self.inceput_verde(0, 3)) - self.inceput_verde(0, 3)
        self.assertLess(real, plan)

    def test_d_a_treia_amanare_pe_faza_1_e_respinsa_verde_maxim(self):
        ec1, ec2 = self.ecouri(self.ts_de("d1")), self.ecouri(self.ts_de("d2"))
        self.assertEqual((ec1[0][1]["cod"], ec1[0][1]["amanat_s"]), (U.OK, 15))
        self.assertEqual((ec2[0][1]["cod"], ec2[0][1]["amanat_s"], ec2[0][1]["inlocuieste"]), (U.OK, 30, self.ts_de("d1")))
        self.assertEqual(ec2[0][1]["plan_t"], ec1[0][1]["plan_t"])           # „față de plan” rămâne planul fără nicio apăsare
        r3 = self.respinse(self.ts_de("d3"))
        self.assertTrue(r3)
        self.assertEqual((r3[0][1]["stare"], r3[0][1]["cod"], r3[0][1]["amanat_s"]), (C.RESPINSA, U.VERDE_MAXIM, 30))
        self.assertEqual(len(r3), C.ECOU_RESPINS_S)
        ap = [e for t, e in self.ecouri(self.ts_de("d2")) if e["stare"] == C.APLICATA]
        self.assertTrue(ap)
        self.assertEqual(ap[0]["fata_de_plan_s"], 30)
        # din culorile SUMO: verdele fazei 1 din ciclul al treilea ține cu 30 s mai mult decât în ciclul întâi, nu cu 45
        plan = self.galben_dupa(self.inceput_verde(1, 1)) - self.inceput_verde(1, 1)
        real = self.galben_dupa(self.inceput_verde(1, 3)) - self.inceput_verde(1, 3)
        self.assertEqual(real - plan, 30)
        self.assertLessEqual(real, self.ctrl.max_green)

    def test_d_schimba_acum_in_galben_e_respins_si_semaforul_merge_pe_plan(self):
        r = self.respinse(self.ts_de("d_galben"))
        self.assertTrue(r)
        self.assertEqual(r[0][1]["cod"], U.SCHIMBARE_PORNITA)
        self.assertFalse(self.ecouri(self.ts_de("d_galben")))
        t = self.ev["d_galben"]
        a = self.urmeaza[t]["anunt"]                    # anunțul dinaintea apăsării se ține
        k = next(i for i, s in enumerate(self.stari) if s["t"] == t)
        j = self.verde_nou_dupa(k)
        self.assertEqual((self.stari[j]["faza"], self.stari[j]["t"] - t), (a["verde_urmator"], a["pana_la_verde_s"]))

    def test_e_comanda_de_mod_depaseste_interventia_si_nu_lasa_nimic_agatat(self):
        te = self.ev["e"]
        ec = self.ecouri(self.ts_de("e"))
        self.assertEqual((ec[0][0], ec[0][1]["stare"], ec[0][1]["cod"]), (te + 1, C.PRIMITA, U.OK))
        dep = [(t, e) for t, e in ec if e["stare"] == C.DEPASITA]
        self.assertTrue(dep)
        self.assertEqual((dep[0][0], dep[0][1]["cod"], dep[0][1]["mod_nou"]), (te + 2, C.MOD_SCHIMBAT, "manual"))
        self.assertFalse(any(e["stare"] == C.APLICATA for t, e in ec))
        r = self.respinse(self.ts_de("e_in_manual"))
        self.assertTrue(r)
        self.assertEqual((r[0][0], r[0][1]["cod"], r[0][1]["amanat_s"]), (te + 6, C.ALT_MOD, 0))
        # comanda manuală e citită după starea te + 1, cea de program după starea te + 15: stările te + 2 … te + 15 sunt pe manual
        self.assertEqual({self.dupa_t[t]["mod"] for t in range(te + 2, te + 16)}, {"manual"})
        self.assertTrue(all(self.urmeaza[t]["primeste"] is False and self.urmeaza[t]["anunt"] is None for t in range(te + 2, te + 16)))
        dupa = [self.urmeaza[t] for t in range(te + 16, DURATA_S + 1)]
        self.assertTrue(all(u["primeste"] for u in dupa))
        self.assertTrue(all(u["anunt"] is not None and (u["anunt"]["amanat_s"], u["anunt"]["devreme"]) == (0, False) for u in dupa))
        self.assertTrue(all(u["interventie"] is None or u["interventie"]["timestamp"] != self.ts_de("e") or u["interventie"]["stare"] == C.DEPASITA
                            for u in dupa))

    def test_f_fisierul_de_dinainte_si_cel_taiat_nu_se_aplica(self):
        self.assertFalse(self.ecouri(self.pre_ts))
        self.assertFalse(self.respinse(self.pre_ts))
        primul = min(s["t"] for s in self.scrise)
        self.assertTrue(all(u["interventie"] is None and u["respinsa"] is None for t, u in self.urmeaza.items() if t <= primul))
        self.assertTrue(all(self.urmeaza[t]["anunt"]["amanat_s"] == 0 for t in range(1, primul + 1)))

    def test_g_verdele_minim_galbenul_si_rosul_nu_sunt_scurtate(self):
        """Din culorile SUMO, pe legăturile de vehicule (trecerile pietonilor n-au galben în SUMO): (1) o legătură care pierde
        verdele trece întâi prin galben, cel puțin `yellow` secunde (liniile interioare, `all_red`); (2) o legătură câștigă verdele abia după cel puțin
        `yellow` + `all_red` secunde de la începutul tranziției (prima pierdere a unui verde); (3) de la fiecare verde nou al controlerului până la
        prima pierdere de verde trec cel puțin verdele minim (etapa scurtă: 3 s)."""
        c, culori, ts = self.ctrl, [s["culori"] for s in self.stari], [s["t"] for s in self.stari]
        vehicule = [i for i in range(len(culori[0])) if i not in c.treceri]
        pierderi, castiguri, gresite = [], [], []
        for k in range(1, len(culori)):
            pierde = [i for i in vehicule if culori[k - 1][i] in "Gg" and culori[k][i] not in "Gg"]
            if pierde:
                pierderi.append(k)
            for i in pierde:
                galben = 0
                while k + galben < len(culori) and culori[k + galben][i] == "y":
                    galben += 1
                # liniile interioare (după o trecere, faze.tranzitie) rămân pe verde în galbenul celorlalte și au galben în roșul general
                if galben < (c.all_red if i in c.interioare else c.yellow) and k + galben < len(culori):
                    gresite.append(("galben", ts[k], i, galben))
            if any(culori[k - 1][i] not in "Gg" and culori[k][i] in "Gg" for i in vehicule):
                # tranziția începe la prima pierdere de verde de după câștigul de dinainte (liniile interioare pierd verdele mai târziu)
                inainte = [p for p in pierderi if p < k and (not castiguri or p > castiguri[-1])]
                if inainte and ts[k] - ts[inainte[0]] < c.yellow + c.all_red:
                    gresite.append(("galben_si_rosu", ts[k], ts[k] - ts[inainte[0]]))
                castiguri.append(k)
        porniri = [k for k in range(1, len(self.stari)) if self.stari[k]["sw"] > self.stari[k - 1]["sw"]]
        for k in porniri:
            urm = next((p for p in pierderi if p > k), None)
            if urm is None:
                continue                                  # ultimul verde, tăiat de sfârșitul rulării
            minim = ETAPA_SCURTA_S if self.stari[k]["scurta"] else c.min_green
            if ts[urm] - ts[k] < minim:
                gresite.append(("verde", ts[k], ts[urm] - ts[k]))
        self.assertEqual(gresite, [])
        self.assertGreater(len(pierderi), 10)
        self.assertGreaterEqual(len(porniri), 15)
        self.assertTrue(any(self.stari[k]["scurta"] for k in porniri))      # și etapa scurtă a fost judecată

if __name__ == "__main__":
    unittest.main()
