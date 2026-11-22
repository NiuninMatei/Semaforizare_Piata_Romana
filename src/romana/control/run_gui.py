"""Rulează un scenariu calibrat în SUMO-GUI cu strategia aleasă la semaforul Pieței Romane.

Exemple:
  python -m romana.control.run_gui                                   # planul observat, vârful din 26.10
  python -m romana.control.run_gui --strategie max_pressure
  python -m romana.control.run_gui --scenariu sumo/scenarios/cor_zi_2026-10-26_varf.sumocfg

Agenții PPO (`rl_ppo`, `rl_ppo_coridor`) sunt retrași (§ 9.11): rămân de ales doar ca istoric.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path

from romana.common import DEMAND_DIR, MODELS_DIR, ROOT

STRATEGII = ["plan_observat", "rl_ppo", "rl_ppo_coridor", "fix_referinta", "fix_webster", "actuated", "max_pressure"]


def parser() -> argparse.ArgumentParser:
    """Argumentele simulării vizuale (fără SUMO, ca să poată fi citite și în teste)."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scenariu", default=str(ROOT / "sumo" / "scenarios" / "cor_zi_2026-10-26_varf.sumocfg"))
    ap.add_argument("--strategie", default="plan_observat", choices=STRATEGII,
                    help="implicit plan_observat (72/48/3, planul în vigoare); rl_ppo și rl_ppo_coridor: fiecare e un "
                         "agent retras (§ 9.11), doar ca istoric")
    return ap


def construieste_controler(strategie: str, sc: Path):
    """Controlerul semaforului pieței pentru strategia aleasă (fără SUMO: simularea pornește abia după)."""
    from romana.control import controllers as C

    if strategie == "plan_observat":
        from romana.control.demo import PLAN_OBSERVAT

        ctrl = C.FixedWebster.__new__(C.FixedWebster)       # plan fix dat prin duratele de verde, ca în `demo`
        ctrl.plan = {"verde_s": PLAN_OBSERVAT}
        ctrl.name = "plan_observat"                          # altfel ar rămâne numele moștenit de la clasă, „fix_webster”
        return ctrl
    if strategie == "fix_referinta":
        return C.FixedReference()
    if strategie == "fix_webster":
        return C.FixedWebster(DEMAND_DIR / sc.stem / "od_estimat.json")
    if strategie == "actuated":
        return C.Actuated()
    if strategie == "max_pressure":
        return C.MaxPressure()
    name = "coridor" if strategie == "rl_ppo_coridor" else "romana"      # agenți retrași (§ 9.11)
    from romana.control.train import NEIGHBORS

    return C.RLPolicy(MODELS_DIR / f"ppo_{name}.zip", controlled=["romana"] + (NEIGHBORS if name == "coridor" else []))


def main(argv=None) -> None:
    args = parser().parse_args(argv)
    os.environ["ROMANA_USE_TRACI"] = "1"          # sumo-gui necesită TraCI clasic, nu libsumo
    from romana.control.env import start_sumo, traci

    sc = Path(args.scenariu)
    ctrl = construieste_controler(args.strategie, sc)
    start_sumo(sc, seed=1, gui=True)
    ctrl.reset(traci)
    t = 0
    try:
        while traci.simulation.getMinExpectedNumber() > 0:
            if t % 5 == 0:
                ctrl.act(traci, t)
            traci.simulationStep()
            if hasattr(ctrl, "tick"):
                ctrl.tick()
            t += 1
    except traci.exceptions.FatalTraCIError:
        pass
    finally:
        try:
            traci.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
