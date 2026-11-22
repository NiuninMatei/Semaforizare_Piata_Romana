"""Teste pentru pazele pe scriere ale renumărării (`romana.vision.recount`) și ale calibrării zonelor
(`romana.vision.calibrate_zones`): numărătorile și zonele publicate nu se rescriu din greșeală (dosare temporare, fără
cameră și fără jurnale reale; renumărarea însăși e înlocuită).

Rulare:  set PYTHONPATH=src && python -m unittest discover -s tests
"""
import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from romana.vision import calibrate_zones, recount

ZI = "2026-10-30"
JURNAL = f"traiectorii_{ZI}.jsonl.gz"


class TestJurnalPublicat(unittest.TestCase):
    """TN-06: din jurnalul publicat (doar vehicule) nu se scrie peste data/counts_cor, ca peste data/counts. Dosarele lui
    `recount` sunt mutate într-un dosar temporar, iar funcția `recount` e înlocuită."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.brute, self.pub = self.d / "data" / "trajectories_brute", self.d / "data" / "trajectories"
        self.counts, self.cor = self.d / "data" / "counts", self.d / "data" / "counts_cor"
        for x in (self.brute, self.pub, self.counts, self.cor):
            x.mkdir(parents=True)
        self.camera = self.d / "camera_v2.json"
        self.camera.write_text(json.dumps({"interval_s": 900}), encoding="utf-8")
        self.renumara = mock.Mock(return_value=[])
        for nume, val in (("TRAJ_RAW_DIR", self.brute), ("TRAJ_DIR", self.pub), ("COUNTS_DIR", self.counts),
                          ("COUNTS_COR_DIR", self.cor), ("recount", self.renumara),
                          ("load_zones", mock.Mock(return_value=[]))):
            p = mock.patch.object(recount, nume, val)
            p.start()
            self.addCleanup(p.stop)

    def main(self, out: str) -> str:
        """Comanda pasului „recount” din `lant_cor`, cu zonele și dosarele temporare; întoarce ce s-a afișat."""
        ecran = io.StringIO()
        with contextlib.redirect_stdout(ecran):
            recount.main(["--zi", ZI, "--camera", str(self.camera), "--pe-persoane", "--out", out])
        return ecran.getvalue()

    def test_jurnalul_publicat_nu_scrie_peste_counts_cor(self):
        (self.pub / JURNAL).write_bytes(b"")
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.d)                    # „data/counts_cor”, ca în comanda din ghid, dar în dosarul temporar
        for out in (str(self.cor), "data/counts_cor"):
            with self.subTest(out=out):
                with self.assertRaises(SystemExit) as e:
                    self.main(out)
                self.assertIn("nu conține pietonii", str(e.exception.code))
                self.assertIn("data/counts_cor", str(e.exception.code))
        self.renumara.assert_not_called()
        self.assertEqual(list(self.cor.iterdir()), [])

    def test_alt_dosar_ori_jurnalul_local_merg(self):
        (self.pub / JURNAL).write_bytes(b"")
        self.assertIn("[OK] 0 intervale", self.main(str(self.d / "alt")))
        self.assertEqual(self.renumara.call_args.args[0], [self.pub / JURNAL])
        (self.brute / JURNAL).write_bytes(b"")      # jurnalul local are întâietate (comanda pasului „recount” din `lant_cor`)
        self.assertIn("[OK] 0 intervale", self.main(str(self.cor)))
        self.assertEqual(self.renumara.call_args.args[0], [self.brute / JURNAL])
        self.assertEqual(self.renumara.call_args.args[3], self.cor)


class TestCalibrareZone(unittest.TestCase):
    """critic-008: zonele noi nu se mai scriu implicit peste config/camera.json; fără --out, eroare de argument. Nici
    configurația, nici camera nu se ating: `load_json` și `save_json` sunt înlocuite, iar sursa e un fișier care nu există."""

    def ruleaza(self, *argv) -> tuple[SystemExit, str, mock.Mock]:
        err = io.StringIO()
        with mock.patch.object(calibrate_zones, "load_json", return_value={"stream_url": "nefolosit.jpg", "zones": []}), \
                mock.patch.object(calibrate_zones, "save_json") as salveaza, contextlib.redirect_stderr(err):
            with self.assertRaises(SystemExit) as e:
                calibrate_zones.main(["--source", "nu_exista.jpg", *argv])
        return e.exception, err.getvalue(), salveaza

    def test_fara_out_e_eroare_de_argument(self):
        e, err, salveaza = self.ruleaza()
        self.assertEqual(e.code, 2)
        self.assertIn("--out", err)
        salveaza.assert_not_called()

    def test_cu_out_trece_de_argumente(self):
        e, _, salveaza = self.ruleaza("--out", "nefolosit.json")
        self.assertIn("cadru", str(e.code))         # se oprește abia la cadrul care lipsește
        salveaza.assert_not_called()


if __name__ == "__main__":
    unittest.main()
