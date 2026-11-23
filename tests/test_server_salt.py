"""`POST /api/salt` (src/romana/dashboard/server.py): saltul la un sfert din „Detalii”, scris în `salt.json` și în jurnalul
`salturi.jsonl`, cu timestamp-ul pus de server, și citit de geamăn (`salt_redare.citeste_saltul`).

Doar clientul de test al lui Flask, cu `LIVE` într-un dosar temporar: niciun server pornit, niciun port.

Rulare:  set PYTHONPATH=src && python -m unittest tests.test_server_salt
"""
import json
import os
import shutil
import tempfile
import threading
import time
import unittest
from pathlib import Path

from romana.bridge import salt_redare as R
from romana.dashboard import server as S

NU_E_JSON = {"eroare": "cererea trebuie trimisă ca application/json"}
SFERT_NECUNOSCUT = {"eroare": "sfert necunoscut"}


class CuServer(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.d, True)
        self.addCleanup(setattr, S, "LIVE", S.LIVE)
        S.LIVE = self.d
        self.addCleanup(S._ultima_buna.clear)
        self.c = S.app.test_client()
        self.fisier, self.jurnal = self.d / "salt.json", self.d / "salturi.jsonl"

    def cere(self, inceput: str = "09:00", **k):
        return self.c.post("/api/salt", json={"inceput": inceput}, **k)

    def randuri(self) -> list:
        return [json.loads(x) for x in self.jurnal.read_text(encoding="utf-8").splitlines()] if self.jurnal.exists() else []

    def in_dosar(self) -> list:
        return sorted(p.name for p in self.d.iterdir())


class TestCereriBune(CuServer):
    def test_200_fisierul_si_jurnalul(self):
        inainte = time.time()
        r = self.cere("09:00")
        self.assertEqual(r.status_code, 200)
        a = r.get_json()
        self.assertEqual((set(a), a["ok"], a["inceput"], type(a["timestamp"])), ({"ok", "inceput", "timestamp"}, True, "09:00", float))
        self.assertTrue(inainte <= a["timestamp"] <= time.time() + 1)
        self.assertEqual(self.fisier.read_bytes(), json.dumps({"inceput": "09:00", "timestamp": a["timestamp"]}).encode("ascii"))
        b = self.cere("07:00").get_json()
        self.assertEqual(json.loads(self.fisier.read_bytes()), {"inceput": "07:00", "timestamp": b["timestamp"]})
        self.assertEqual(self.randuri(), [{"inceput": "09:00", "timestamp": a["timestamp"]}, {"inceput": "07:00", "timestamp": b["timestamp"]}])
        self.assertTrue(self.jurnal.read_bytes().endswith(b"}\n"))
        self.assertNotIn(b"\r\n", self.jurnal.read_bytes())
        self.assertEqual(self.in_dosar(), ["salt.json", "salturi.jsonl"])          # niciun fișier temporar rămas
        # fișierul serverului e primit de geamăn întocmai
        self.assertEqual(R.citeste_saltul(self.fisier), {"inceput": "07:00", "timestamp": b["timestamp"]})

    def test_toate_sferturile_zilei(self):
        for h in range(24):
            for m in ("00", "15", "30", "45"):
                self.assertEqual(self.cere(f"{h:02d}:{m}").status_code, 200, (h, m))
        self.assertEqual(self.cere("00:00").get_json()["inceput"], "00:00")
        self.assertEqual(len(self.randuri()), 97)

    def test_timestamp_crescator(self):
        marci = [self.cere(("09:00", "07:00")[i % 2]).get_json()["timestamp"] for i in range(100)]
        self.assertTrue(all(b > a for a, b in zip(marci, marci[1:])))               # strict crescătoare, și în aceeași clipă
        self.assertEqual([x["timestamp"] for x in self.randuri()], marci)
        # cu ceasul oprit (două cereri „în aceeași clipă”), a doua primește o miime în plus
        self.addCleanup(setattr, S, "time", S.time)

        class _Oprit:
            @staticmethod
            def time():
                return 1_764_999_000.0

        S.time = _Oprit
        self.addCleanup(setattr, S, "_salt_ultim_ts", S._salt_ultim_ts)
        S._salt_ultim_ts = 0.0
        x, y = self.cere().get_json()["timestamp"], self.cere().get_json()["timestamp"]
        self.assertEqual(x, 1_764_999_000.0)
        self.assertAlmostEqual(y, 1_764_999_000.001, places=6)
        self.assertGreater(y, x)

    def test_doar_ca_application_json(self):
        corp = b'{"inceput": "09:00"}'
        for tip in ("text/plain", "application/x-www-form-urlencoded", None):
            r = self.c.post("/api/salt", data=corp, content_type=tip)
            self.assertEqual((r.status_code, r.get_json()), (415, NU_E_JSON), tip)
        plin = corp + b" " * (S.CERERE_SALT_OCTETI_MAX - len(corp))                    # exact 1 024 de octeți
        r = self.c.post("/api/salt", data=plin, content_type="application/json; charset=utf-8")
        self.assertEqual((r.status_code, r.get_json()["inceput"]), (200, "09:00"))


class TestLacatul(CuServer):
    def test_doua_fire_dau_timestamp_uri_distincte(self):
        # două pagini care trimit deodată: fără lacăt, două cereri ar putea lua același timestamp (aceeași identitate a
        # ecoului) ori ar lăsa în salt.json alt salt decât ultimul din jurnal. Ceasul oprit și o scriere lentă o arată sigur.
        class _Oprit:
            sleep = staticmethod(time.sleep)

            @staticmethod
            def time():
                return 1_764_999_000.0

        self.addCleanup(setattr, S, "time", S.time)
        self.addCleanup(setattr, S, "_salt_ultim_ts", S._salt_ultim_ts)
        self.addCleanup(setattr, S, "_scrie_atomic", S._scrie_atomic)
        originala = S._scrie_atomic

        def lenta(cale, text):
            time.sleep(0.002)
            return originala(cale, text)

        S.time, S._salt_ultim_ts, S._scrie_atomic = _Oprit, 0.0, lenta
        marci = [[], []]

        def fir(i):
            c = S.app.test_client()
            for _ in range(50):
                marci[i].append(c.post("/api/salt", json={"inceput": ("09:00", "07:00")[i]}).get_json()["timestamp"])

        fire = [threading.Thread(target=fir, args=(i,)) for i in range(2)]
        for f in fire:
            f.start()
        for f in fire:
            f.join(60)
        toate = marci[0] + marci[1]
        self.assertEqual((len(toate), len(set(toate))), (100, 100))
        jurnal = [x["timestamp"] for x in self.randuri()]
        self.assertEqual(jurnal, sorted(toate))                     # jurnalul, în ordinea timestamp-urilor
        self.assertEqual(json.loads(self.fisier.read_bytes()), self.randuri()[-1])      # salt.json = ultimul rând al jurnalului


class TestCereriGresite(CuServer):
    def test_403_din_alta_pagina(self):
        for origine in ("http://exemplu.ro", "null", "http://127.0.0.1:9999", "http://localhost.exemplu.ro:8050"):
            r = self.cere(headers={"Origin": origine})
            self.assertEqual((r.status_code, r.get_json()), (403, {"eroare": "cerere din altă pagină"}), origine)
        self.assertEqual(self.in_dosar(), [])
        for origine in ("http://127.0.0.1:8050", "http://localhost:8050"):
            self.assertEqual(self.cere(headers={"Origin": origine}).status_code, 200)

    def test_413_cerere_prea_mare(self):
        corp = b'{"inceput": "09:00"}'
        for mare in (corp + b" " * (1025 - len(corp)), json.dumps({"inceput": "09:00", "u": "a" * 5000}).encode()):
            r = self.c.post("/api/salt", data=mare, content_type="application/json")
            self.assertEqual((r.status_code, r.get_json()), (413, {"eroare": "cerere prea mare"}), len(mare))
        # și o cerere care nu-și spune mărimea (Content-Length gol): corpul se măsoară după citire
        fara_marime = {"wsgi.input_terminated": True, "CONTENT_LENGTH": ""}
        r = self.c.post("/api/salt", data=corp + b" " * 2000, content_type="application/json", environ_overrides=fara_marime)
        self.assertEqual((r.status_code, r.get_json()), (413, {"eroare": "cerere prea mare"}))
        r = self.c.post("/api/salt", data=corp, content_type="application/json", environ_overrides=fara_marime)
        self.assertEqual(r.status_code, 200)
        self.fisier.unlink()
        self.jurnal.unlink()
        for metoda in (self.c.get, self.c.put, self.c.delete):
            self.assertEqual(metoda("/api/salt").status_code, 405)
        self.assertEqual(self.in_dosar(), [])
        self.assertEqual(S.CERERE_SALT_OCTETI_MAX, 1024)

    def test_400_pe_sferturi_rele(self):
        rele = [b'{"inceput": "09:07"}', b'{"inceput": "9:00"}', b'{"inceput": "24:00"}', b'{"inceput": ""}',
                b'{"inceput": "09:00", "mod": "x"}', b'{"inceput": "09:00", "timestamp": 5.0}', b'{"inceput": 900}',
                b'{"inceput": ["09:00"]}', b'{"inceput": null}', b'{"inceput": "09:60"}', b'{"inceput": "09:00\\n"}',
                b'{"inceput": "09:00:00"}', b'{"inceput": "\\u0660\\u0669:00"}', b'{"Inceput": "09:00"}', b"{}", b"[]",
                b'["09:00"]', b'"09:00"', b"7", b"null", b"", b"nu e json"]
        for corp in rele:
            r = self.c.post("/api/salt", data=corp, content_type="application/json")
            self.assertEqual((r.status_code, r.get_json()), (400, SFERT_NECUNOSCUT), corp)
        self.assertEqual(self.in_dosar(), [])

    def test_503_cand_fisierul_nu_se_scrie(self):
        prima = self.cere("09:00").get_json()
        fisier, jurnal = self.fisier.read_bytes(), self.jurnal.read_bytes()
        self.addCleanup(setattr, S, "_inlocuieste", S._inlocuieste)
        self.addCleanup(setattr, S, "_doarme", S._doarme)

        def cade(sursa, tinta):
            raise PermissionError(13, "fișierul e ținut deschis")

        S._inlocuieste, S._doarme = cade, lambda s: None
        r = self.cere("07:00")
        self.assertEqual((r.status_code, r.get_json()), (503, {"eroare": "saltul nu s-a putut scrie"}))
        self.assertEqual((self.fisier.read_bytes(), self.jurnal.read_bytes()), (fisier, jurnal))     # fără rând de jurnal
        self.assertEqual(self.in_dosar(), ["salt.json", "salturi.jsonl"])                            # temporarul, șters
        S._inlocuieste = os.replace
        r = self.cere("07:00")
        self.assertEqual(r.status_code, 200)
        self.assertGreater(r.get_json()["timestamp"], prima["timestamp"])
        # un 503 nu mută pragul timestamp-urilor: cu ceasul oprit, cererea bună de după el primește chiar clipa ceasului
        self.addCleanup(setattr, S, "time", S.time)
        self.addCleanup(setattr, S, "_salt_ultim_ts", S._salt_ultim_ts)

        class _Oprit:
            sleep = staticmethod(time.sleep)

            @staticmethod
            def time():
                return 1_765_999_000.0

        S.time, S._salt_ultim_ts, S._inlocuieste = _Oprit, 0.0, cade
        self.assertEqual(self.cere("09:00").status_code, 503)
        S._inlocuieste = os.replace
        self.assertEqual(self.cere("09:00").get_json()["timestamp"], 1_765_999_000.0)

    def test_jurnalul_care_nu_se_poate_scrie_da_200(self):
        self.jurnal.mkdir()
        r = self.cere("08:30")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(json.loads(self.fisier.read_bytes()), {"inceput": "08:30", "timestamp": r.get_json()["timestamp"]})
        self.assertTrue(self.jurnal.is_dir())


class TestDrumul(CuServer):
    def test_starea_trimite_cheia_saltului_neschimbata(self):
        # /api/state trimite sim_state.json întreg: cheia `salt`, cu ecoul, ajunge la pagină neschimbată
        salt = R.SaltRedare(0.0, True).stare(1)
        (self.d / "sim_state.json").write_text(json.dumps({"timp_sim": 1, "salt": salt}), encoding="utf-8")
        st = self.c.get("/api/state").get_json()
        self.assertEqual(st["simulare"]["salt"], salt)
        self.assertEqual(set(st), {"camera", "simulare", "comanda", "comenzi", "set_date", "ora_server"})

    def test_ruta_e_una_singura_si_serverul_nu_importa_geamanul(self):
        import inspect

        sursa = inspect.getsource(S)
        self.assertEqual(sursa.count('@app.post("/api/salt")'), 1)
        self.assertNotIn("salt_redare", "\n".join(r for r in sursa.splitlines() if r.lstrip().startswith(("import ", "from "))))


if __name__ == "__main__":
    unittest.main()
