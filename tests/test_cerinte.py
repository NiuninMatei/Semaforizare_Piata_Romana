"""Teste pentru cerințe (TN-02): fiecare modul terț importat în src/ are rândul lui în requirements.txt, iar `sumo_rl` nu e
importat nicăieri, deci nici cerut.

Importurile se citesc prin `ast`, din toate fișierele .py din src/ (pentru `sumo_rl`, și din tests/ și scripts/), cu tot cu
cele făcute doar în funcții (de pildă `sumolib` în `build_demand.pedestrian_pool`). Biblioteca standard se recunoaște după
`sys.stdlib_module_names`. Nimic nu se importă și nimic nu se instalează. Lansatorul demonstrației și instalarea
(scripts/*.bat) se citesc doar ca text.

Rulare:  set PYTHONPATH=src && python -m unittest tests.test_cerinte
"""
import ast
import re
import sys
import tempfile
import unittest
from pathlib import Path

from romana.common import ROOT

SRC = ROOT / "src"
CERINTE = ROOT / "requirements.txt"
STANDARD = set(sys.stdlib_module_names) | {"__future__"}
PROPRII = {"romana"}
# modulul importat → pachetul din cerințe, unde numele diferă
PACHETE = {"cv2": "opencv-python", "paho": "paho-mqtt", "sumo": "eclipse-sumo"}
# instalate separat, nu din requirements.txt (NOTICE, § 5): `anthropic`, doar pentru loturile de adnotare și de evaluare
SEPARAT = {"anthropic"}


def normalizat(nume: str) -> str:
    """Numele unui pachet, ca la pip: litere mici, iar „_”, „.” și „-” la rând devin o singură cratimă."""
    return re.sub(r"[-_.]+", "-", nume).lower()


def pachete_cerute(text: str) -> set[str]:
    """Numele pachetelor din textul unui requirements.txt, fără versiuni și fără comentarii."""
    cerute = set()
    for rand in text.splitlines():
        rand = rand.split("#", 1)[0].strip()
        if not rand or rand.startswith("-"):
            continue
        m = re.match(r"[A-Za-z0-9][A-Za-z0-9._-]*", rand)
        if m:
            cerute.add(normalizat(m.group(0)))
    return cerute


def module_importate(radacina: Path) -> dict[str, set[str]]:
    """Numele de sus ale modulelor importate absolut în fișierele .py de sub `radacina`, oriunde în fișier, cu fișierele
    (căi relative la `radacina`) care le importă. Importurile relative (`from . import x`) sunt ale pachetului însuși."""
    gasite: dict[str, set[str]] = {}
    for cale in sorted(radacina.rglob("*.py")):
        arbore = ast.parse(cale.read_bytes(), filename=str(cale))
        for nod in ast.walk(arbore):
            if isinstance(nod, ast.Import):
                nume = [a.name for a in nod.names]
            elif isinstance(nod, ast.ImportFrom) and nod.level == 0 and nod.module:
                nume = [nod.module]
            else:
                continue
            for n in nume:
                gasite.setdefault(n.split(".")[0], set()).add(cale.relative_to(radacina).as_posix())
    return gasite


class TestCititorii(unittest.TestCase):
    """Cele două cititoare, pe fișiere scrise anume într-un dosar temporar."""

    def test_importurile_absolute_de_oriunde_fara_cele_relative(self):
        with tempfile.TemporaryDirectory() as d:
            pachet = Path(d) / "pachet"
            pachet.mkdir()
            (pachet / "__init__.py").write_text("", encoding="utf-8")
            (pachet / "a.py").write_text(
                "from __future__ import annotations\nimport os, numpy.linalg as la\nfrom cv2 import imread\n"
                "from . import b\nfrom .b import c\n\n\ndef f():\n    import paho.mqtt.client as mqtt\n    return mqtt\n",
                encoding="utf-8")
            (pachet / "b.py").write_text("# comentariu: ăîâșț\nc = 1\nimport numpy\n", encoding="utf-8")
            gasite = module_importate(Path(d))
        self.assertEqual(set(gasite), {"__future__", "os", "numpy", "cv2", "paho"})
        self.assertEqual(gasite["numpy"], {"pachet/a.py", "pachet/b.py"})
        self.assertEqual(gasite["paho"], {"pachet/a.py"})

    def test_cerintele_fara_versiuni_si_fara_comentarii(self):
        text = ("# Mediu testat: Python 3.12\nnumpy>=1.26\nopencv-python>=4.9          # citire (Apache-2.0)\n\n"
                "Stable_Baselines3>=2.3\neclipse-sumo==1.28.0\n-r alte.txt\n")
        self.assertEqual(pachete_cerute(text), {"numpy", "opencv-python", "stable-baselines3", "eclipse-sumo"})

    def test_numele_normalizat(self):
        self.assertEqual(normalizat("stable_baselines3"), "stable-baselines3")
        self.assertEqual(normalizat("Paho.MQTT"), "paho-mqtt")


class TestCerinte(unittest.TestCase):
    """TN-02, pe depozitul adevărat: ce importă codul din src/ se instalează din requirements.txt."""

    @classmethod
    def setUpClass(cls):
        cls.importate = module_importate(SRC)
        cls.cerute = pachete_cerute(CERINTE.read_text(encoding="utf-8"))

    def test_fiecare_modul_tert_are_randul_lui(self):
        lipsa = {modul: sorted(fisiere) for modul, fisiere in sorted(self.importate.items())
                 if modul not in STANDARD | PROPRII | SEPARAT and normalizat(PACHETE.get(modul, modul)) not in self.cerute}
        self.assertEqual(lipsa, {}, "module terțe importate în src/, fără rând în requirements.txt")

    def test_sumo_rl_nu_e_importat_si_nu_e_cerut(self):
        self.assertNotIn("sumo_rl", self.importate, "src")
        for dosar in (ROOT / "tests", ROOT / "scripts"):
            self.assertNotIn("sumo_rl", module_importate(dosar), dosar.name)
        self.assertNotIn("sumo-rl", self.cerute)

    def test_pyproj_ramane_pentru_sumolib(self):
        """`pyproj` nu e importat direct, dar îl cere sumolib (`build_demand.pedestrian_pool`)."""
        self.assertNotIn("pyproj", self.importate)
        self.assertIn("pyproj", self.cerute)

    def test_citirea_vede_importurile_din_functii(self):
        """Martori, importuri făcute în funcții: `sumolib` în `build_demand.pedestrian_pool`, `sumo` în `common.sumo_home`,
        `anthropic` în `referinta_lot.client_api`."""
        self.assertIn("romana/bridge/build_demand.py", self.importate["sumolib"])
        self.assertIn("romana/common.py", self.importate["sumo"])
        self.assertIn("romana/vision/referinta_lot.py", self.importate["anthropic"])


class TestScripturi(unittest.TestCase):
    """Lansatorul și instalarea, citite ca text; nu se rulează nimic."""

    def test_lansatorul(self):
        text = (ROOT / "scripts" / "M4_demonstratie.bat").read_text(encoding="ascii")
        self.assertIn('start "" chrome --new-window --start-maximized ', text)
        self.assertNotIn("surse_m4", text)
        self.assertIn('if not "%LACAT%"=="3" if exist "%RAD%\\outputs\\live\\sim_state.json" del /q', text)
        self.assertEqual(text.count("& exit /b 4)"), 2)
        self.assertLess(text.index("where wt"), text.index("del /q"))
        self.assertLess(text.index("where curl"), text.index("del /q"))

    def test_lansatorul_sterge_saltul_ramas(self):
        """La pornire, ca `interventie.json`, se șterge și `salt.json`, oricum (nu doar fără geamăn): niciun salt la un sfert rămas de
        la o probă nu ajunge în demonstrație."""
        text = (ROOT / "scripts" / "M4_demonstratie.bat").read_text(encoding="ascii")
        rand = 'if exist "%RAD%\\outputs\\live\\salt.json" del /q "%RAD%\\outputs\\live\\salt.json"'
        randuri = [r.strip() for r in text.splitlines()]
        self.assertEqual(randuri.count(rand), 1)
        self.assertEqual(text.count("salt.json\" del /q"), 1)
        self.assertLess(text.index("where wt"), text.index(rand))
        self.assertLess(text.index("where curl"), text.index(rand))
        self.assertLess(text.index(rand), text.index('start "" chrome'))

    def test_lansatorul_cauta_intai_prezentarea_m5(self):
        """Fila 1 deschide `Prezentare_M5.pdf`, iar dacă lipsește, `Prezentare_M4.pdf`."""
        text = (ROOT / "scripts" / "M4_demonstratie.bat").read_text(encoding="ascii")
        m5 = 'set "PDF=%RAD%\\docs\\prezentari\\Prezentare_M5.pdf"'
        m4 = 'if not exist "%PDF%" set "PDF=%RAD%\\docs\\prezentari\\Prezentare_M4.pdf"'
        self.assertIn("Prezentare_M5.pdf", text)
        self.assertIn("Prezentare_M4.pdf", text)
        self.assertEqual(text.count(m5), 1)
        self.assertEqual(text.count(m4), 1)
        self.assertLess(text.index(m5), text.index(m4))
        self.assertLess(text.index(m4), text.index('set "PDF=%PDF:\\=/%"'))

    def test_instalarea(self):
        text = (ROOT / "scripts" / "0_instalare.bat").read_text(encoding="ascii")
        self.assertNotIn("python -m venv", text)
        self.assertLess(text.index("py -3.12"), text.index("py -3.13"))
        self.assertLess(text.index("py -3.13"), text.index("py -3.11"))
        self.assertEqual(text.count("if errorlevel 1 goto eroare"), 3)
        self.assertIn('set "PYV="\nexit /b 0', text)
        self.assertIn('set "PYV="\nexit /b 1', text)


if __name__ == "__main__":
    unittest.main()
