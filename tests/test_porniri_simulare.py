"""Teste pentru pornirile implicite ale simulării vizuale (`run_gui`), ale comparației (`demo`) și ale antrenării
(`train`): scenariul `cor_`, planul observat, agentul retras doar la cerere (fără SUMO, fără Stable-Baselines3).

Rulare:  set PYTHONPATH=src && python -m unittest discover -s tests
"""
import contextlib
import io
import sys
import unittest
from pathlib import Path
from unittest import mock

from romana.control import demo, run_gui, train
from romana.control.controllers import FixedWebster

SCENARIU = "cor_zi_2026-10-26_varf.sumocfg"


class ExecutorFals:
    """Ține locul lui `ProcessPoolExecutor` din `demo`: nu pornește nicio simulare, ține sarcinile și dă rezultate
    sintetice (aceleași valori pentru toate strategiile)."""

    sarcini = []

    def __init__(self, max_workers=None):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def map(self, f, tasks):
        ExecutorFals.sarcini = list(tasks)
        return [{"strategie": s, **{k: 1.0 + i for i, (k, _, _) in enumerate(demo.COLOANE)}}
                for _, s, _, _ in ExecutorFals.sarcini]


def comparatie(argv: list[str]) -> str:
    """Rulează `demo.main` cu executorul fals și întoarce ce s-a afișat."""
    out = io.StringIO()
    with mock.patch.object(demo, "ProcessPoolExecutor", ExecutorFals), contextlib.redirect_stdout(out):
        demo.main(argv)
    return out.getvalue()


class TestSimulareaVizuala(unittest.TestCase):
    def test_implicit_scenariul_cor_si_planul_observat(self):
        args = run_gui.parser().parse_args([])
        self.assertEqual(Path(args.scenariu).name, SCENARIU)
        self.assertTrue(Path(args.scenariu).exists())
        self.assertEqual(args.strategie, "plan_observat")

    def test_agentul_ramane_de_ales_cu_retras_in_ajutor(self):
        self.assertEqual(run_gui.parser().parse_args(["--strategie", "rl_ppo"]).strategie, "rl_ppo")
        self.assertIn("retras", run_gui.parser().format_help())

    def test_planul_observat_e_planul_fix_72_48_3(self):
        ctrl = run_gui.construieste_controler("plan_observat", Path(SCENARIU))
        self.assertIsInstance(ctrl, FixedWebster)
        self.assertEqual(ctrl.plan, {"verde_s": [72.0, 48.0, 3.0]})
        self.assertEqual(ctrl.name, "plan_observat")                    # ca în `demo._run`, nu „fix_webster”


class TestComparatia(unittest.TestCase):
    def test_strategii_are_agentul_doar_cu_cu_agent(self):
        self.assertNotIn("rl_ppo", demo.STRATEGII)
        implicit = demo.strategii(demo.parser().parse_args([]).cu_agent)
        self.assertEqual(list(implicit), ["fix_referinta", "plan_observat", "max_pressure"])
        cu_agent = demo.strategii(demo.parser().parse_args(["--cu-agent"]).cu_agent)
        self.assertEqual(list(cu_agent), ["fix_referinta", "plan_observat", "max_pressure", "rl_ppo"])
        self.assertIn("retras", cu_agent["rl_ppo"])

    def test_scenariul_implicit_ramane_cor(self):
        self.assertEqual(Path(demo.parser().parse_args([]).scenariu).name, SCENARIU)

    def test_comparatia_implicita_nu_ruleaza_agentul(self):
        text = comparatie(["--seeds", "2"])
        self.assertEqual(len(ExecutorFals.sarcini), 6)                  # 3 strategii × 2 seed-uri
        self.assertEqual({s for _, s, _, _ in ExecutorFals.sarcini}, {"fix_referinta", "plan_observat", "max_pressure"})
        self.assertIn("Planul de referință față de planul observat", text)
        self.assertNotIn("Agent", text)

    def test_cu_agent_ruleaza_si_agentul_retras(self):
        text = comparatie(["--seeds", "2", "--cu-agent"])
        self.assertEqual(len(ExecutorFals.sarcini), 8)                  # 4 strategii × 2 seed-uri
        self.assertIn("rl_ppo", {s for _, s, _, _ in ExecutorFals.sarcini})
        self.assertIn("Agentul IA (retras) față de planul observat", text)


class TestAntrenarea(unittest.TestCase):
    def test_fara_scenarii_se_opreste_inainte_de_stable_baselines3(self):
        # cu `None` în sys.modules, orice import al lui stable_baselines3 ar da ImportError, nu SystemExit
        for argv in ([], ["--scenarii"]):
            err = io.StringIO()
            with self.subTest(argv=argv), mock.patch.dict(sys.modules, {"stable_baselines3": None}), \
                    contextlib.redirect_stderr(err):
                with self.assertRaises(SystemExit) as cm:
                    train.main(argv)
                self.assertEqual(cm.exception.code, 2)
                self.assertIn("lipsește --scenarii", err.getvalue())


if __name__ == "__main__":
    unittest.main()
