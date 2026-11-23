"""`GET /api/state` și paza drumurilor care scriu (src/romana/dashboard/server.py).

- O citire lovită a unui fișier din outputs/live (ținut ori înlocuit chiar atunci, ori pe jumătate scris) se reface de cel
  mult trei ori, la 10 ms; pentru `sim_state.json`, după căderi se dă ultima stare bună, cel mult 2 s. Un fișier lipsă dă
  `null` pe loc.
- `POST /api/command` și `POST /api/interventie` primesc doar JSON (altfel 415) și doar de la paginile serverului (un
  `Origin` străin dă 403); un refuz nu scrie nimic, iar o comandă al cărei corp JSON nu e obiect dă 400.
- TN-01: serverul are doar rutele de care e nevoie; `/api/frame.jpg` a ieșit, `/api/salt` (saltul la un sfert) a intrat.

Doar clientul de test al lui Flask, cu `LIVE` într-un dosar temporar: niciun server pornit, niciun port.

Rulare, din rădăcina depozitului:  set PYTHONPATH=src && python -m unittest tests.test_server_stare
"""
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from romana.dashboard import server as S

NU_E_JSON = {"eroare": "cererea trebuie trimisă ca application/json"}      # răspunsul 415
DIN_ALTA_PAGINA = {"eroare": "cerere din altă pagină"}                       # răspunsul 403


class _Ceas:
    """Ține locul modulului `time` în server: ceasul calculatorului, mutat de test."""

    def __init__(self, acum: float):
        self.acum = acum

    def time(self) -> float:
        return self.acum


class CuStare(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.d, True)
        self.addCleanup(setattr, S, "LIVE", S.LIVE)
        S.LIVE = self.d
        self.addCleanup(S._ultima_buna.clear)          # ultima stare bună e a modulului: niciun test n-o lasă altuia
        S._ultima_buna.clear()
        self.pauze = []
        self.addCleanup(setattr, S, "_doarme", S._doarme)
        S._doarme = self.pauze.append
        self.c = S.app.test_client()
        self.stare = self.d / "sim_state.json"

    def scrie(self, obiect: dict, nume: str = "sim_state.json") -> None:
        (self.d / nume).write_text(json.dumps(obiect), encoding="utf-8")

    def citeste(self, cheie: str = "simulare"):
        """Cheia `cheie` din `GET /api/state`, care răspunde mereu cu 200."""
        r = self.c.get("/api/state")
        self.assertEqual(r.status_code, 200)
        return r.get_json()[cheie]

    def loveste(self, caderi: int, octeti_rai: bool = False, nume: str = "sim_state.json") -> list:
        """Înlocuiește `S._citeste_octeti`: citirile fișierului `nume` cad de `caderi` ori (PermissionError, ca la un fișier
        ținut ori înlocuit chiar atunci, ori octeți pe jumătate scriși), apoi merg; celelalte fișiere se citesc ca de obicei.
        Întoarce lista în care se numără citirile lui `nume`."""
        citiri = []

        def citeste_octeti(p):
            p = Path(p)
            if p.name == nume:
                citiri.append(p.name)
                if len(citiri) <= caderi:
                    if octeti_rai:
                        return b'{"timp_sim": 4'
                    raise PermissionError(13, "fișierul e ținut deschis")
            return p.read_bytes()

        self.addCleanup(setattr, S, "_citeste_octeti", S._citeste_octeti)
        S._citeste_octeti = citeste_octeti
        return citiri

    def in_dosar(self) -> list:
        return sorted(p.name for p in self.d.iterdir())


def fara_varsta(d: dict) -> dict:
    return {k: v for k, v in d.items() if k != "_varsta_s"}


class TestCitireaLovita(CuStare):
    """O citire lovită se încearcă de cel mult trei ori, cu 10 ms între încercări; un fișier lipsă nu se reîncearcă."""

    def test_doua_caderi_apoi_reusita_dau_obiectul(self):
        self.scrie({"timp_sim": 7})
        for octeti_rai in (False, True):
            with self.subTest(octeti_rai=octeti_rai):
                del self.pauze[:]
                S._ultima_buna.clear()                 # fără ultima stare bună: obiectul vine chiar din a treia citire
                citiri = self.loveste(2, octeti_rai)
                sim = self.citeste()
                self.assertEqual(fara_varsta(sim), {"timp_sim": 7})
                self.assertIsInstance(sim["_varsta_s"], (int, float))
                self.assertEqual((len(citiri), self.pauze), (3, [0.01, 0.01]))

    def test_trei_caderi_fara_stare_buna_dau_null(self):
        self.scrie({"timp_sim": 7})
        citiri = self.loveste(3)
        self.assertIsNone(self.citeste())
        self.assertEqual((len(citiri), self.pauze), (3, [0.01, 0.01]))
        self.assertEqual((S.CITIRE_INCERCARI, S.CITIRE_PAUZA_S, S.TINUTA_MAX_S), (3, 0.01, 2.0))
        self.assertEqual(self.citeste()["timp_sim"], 7)                    # cererea următoare citește din nou fișierul
        self.assertEqual(len(citiri), 4)

    def test_fisier_lipsa_da_null_pe_loc(self):
        self.scrie({"timp_sim": 7})
        self.assertEqual(self.citeste()["timp_sim"], 7)
        self.stare.unlink()
        self.assertIsNone(self.citeste())                                  # nici starea bună de acum o clipă
        self.assertEqual(self.pauze, [])                 # fără reîncercare (lipsesc și state.json, command.json)
        # fișierul revine, dar se citește lovit: odată cu lipsa, ultima stare bună s-a uitat
        self.scrie({"timp_sim": 9})
        self.loveste(10 ** 6)
        self.assertIsNone(self.citeste())
        self.assertEqual(self.pauze, [0.01, 0.01])

    def test_doar_starea_simularii_tine_ultima_citire(self):
        self.scrie({"mod": "program", "timestamp": 5.0}, "command.json")
        self.assertEqual(self.citeste("comanda")["mod"], "program")
        citiri = self.loveste(10 ** 6, nume="command.json")
        self.assertIsNone(self.citeste("comanda"))
        self.assertEqual((len(citiri), self.pauze), (3, [0.01, 0.01]))
        self.assertEqual(S.TINUTE, ("sim_state.json",))

    def test_fisier_care_nu_e_obiect_uita_starea_buna(self):
        self.scrie({"timp_sim": 7})
        self.assertEqual(self.citeste()["timp_sim"], 7)
        self.stare.write_text("[1]", encoding="utf-8")
        self.assertIsNone(self.citeste())                                  # citit bine, dar nu e un obiect
        # citirea următoare e lovită: fișierul s-a văzut stricat, deci starea bună de dinainte nu-l mai acoperă
        self.loveste(10 ** 6)
        self.assertIsNone(self.citeste())
        self.assertEqual(self.pauze, [0.01, 0.01])

    def test_testele_nu_ating_pathlib(self):
        self.assertIs(S._citeste_octeti, Path.read_bytes)


class TestUltimaStareBuna(CuStare):
    """Căderi continue la citirea lui `sim_state.json`: sub 2 s de la ultima citire bună se dă starea ei, cu vârsta socotită
    din mtime-ul ei, care crește; de la 2 s încolo (ori cu ceasul dat înapoi), `null`."""

    T0 = 1_900_000_000.0

    def test_caderi_continue(self):
        ceas = _Ceas(self.T0 + 5)
        self.addCleanup(setattr, S, "time", S.time)
        S.time = ceas
        self.scrie({"timp_sim": 7})
        os.utime(self.stare, (self.T0, self.T0))
        self.assertEqual(self.citeste(), {"timp_sim": 7, "_varsta_s": 5.0})
        citiri = self.loveste(10 ** 6)
        varste = []
        for dupa in (0.5, 1.0, 1.9):
            ceas.acum = self.T0 + 5 + dupa
            sim = self.citeste()
            self.assertEqual(fara_varsta(sim), {"timp_sim": 7}, dupa)
            varste.append(sim["_varsta_s"])
        self.assertEqual(varste, [5.5, 6.0, 6.9])
        self.assertEqual((len(citiri), len(self.pauze)), (9, 6))
        ceas.acum = self.T0 + 7.5                                          # 2,5 s de la ultima citire bună
        self.assertIsNone(self.citeste())
        ceas.acum = self.T0 + 4                                            # ceasul dat înapoi
        self.assertIsNone(self.citeste())


class TestCereriDinAltaParte(CuStare):
    """`/api/command` și `/api/interventie`: doar JSON (altfel 415) și doar de la paginile serverului (altfel 403); o
    comandă care nu e obiect JSON dă 400."""

    CERERI = (("/api/command", {"mod": "program"}), ("/api/interventie", {"tip": "amana"}))

    def test_origin_strain_da_403_si_nu_scrie(self):
        for adresa, corp in self.CERERI:
            for origine in ("http://exemplu.ro", "null", "http://127.0.0.1:9999", "https://127.0.0.1:8050",
                            "http://localhost.exemplu.ro:8050", "http://127.0.0.1"):
                r = self.c.post(adresa, json=corp, headers={"Origin": origine})
                self.assertEqual((r.status_code, r.get_json()), (403, DIN_ALTA_PAGINA), (adresa, origine))
        self.assertEqual(self.in_dosar(), [])

    def test_origin_local_ori_lipsa_da_200(self):
        for antete in ({}, {"Origin": "http://127.0.0.1:8050"}, {"Origin": "http://localhost:8050"}):
            for adresa, corp in self.CERERI:
                r = self.c.post(adresa, json=corp, headers=antete)
                self.assertEqual(r.status_code, 200, (adresa, antete))
        self.assertEqual(self.in_dosar(), ["comenzi.jsonl", "command.json", "interventie.json", "interventii.jsonl"])
        for jurnal in ("comenzi.jsonl", "interventii.jsonl"):
            self.assertEqual(len((self.d / jurnal).read_text(encoding="utf-8").splitlines()), 3, jurnal)

    def test_portul_dat_la_pornire(self):
        self.addCleanup(setattr, S, "PORT", S.PORT)
        self.assertEqual(S.PORT, 8050)
        S.PORT = 9000                                                      # ca după `--port 9000`
        r = self.c.post("/api/command", json={"mod": "program"}, headers={"Origin": "http://127.0.0.1:8050"})
        self.assertEqual(r.status_code, 403)
        r = self.c.post("/api/command", json={"mod": "program"}, headers={"Origin": "http://localhost:9000"})
        self.assertEqual(r.status_code, 200)

    def test_comanda_doar_ca_json(self):
        for tip_continut in ("text/plain", "application/x-www-form-urlencoded", None):
            r = self.c.post("/api/command", data='{"mod": "program"}', content_type=tip_continut)
            self.assertEqual((r.status_code, r.get_json()), (415, NU_E_JSON), tip_continut)
        self.assertEqual(self.in_dosar(), [])
        r = self.c.post("/api/command", data="nu e json", content_type="application/json")
        self.assertEqual((r.status_code, r.get_json()), (400, {"eroare": "mod necunoscut"}))
        self.assertEqual(self.in_dosar(), [])
        r = self.c.post("/api/command", data='{"mod": "program"}', content_type="application/json; charset=utf-8")
        self.assertEqual((r.status_code, r.get_json()["mod"]), (200, "program"))

    def test_comanda_care_nu_e_obiect_da_400(self):
        # un corp JSON bun, dar care nu e obiect, e o comandă necunoscută (400), nu o eroare a serverului (500)
        for corp in (b"[1]", b'["program"]', b'"program"', b"7", b"null", b"[]"):
            r = self.c.post("/api/command", data=corp, content_type="application/json")
            self.assertEqual((r.status_code, r.get_json()), (400, {"eroare": "mod necunoscut"}), corp)
        self.assertEqual(self.in_dosar(), [])


class TestTN01Rutele(CuStare):
    """TN-01: serverul are doar rutele de care e nevoie: `/api/frame.jpg` a ieșit, `/api/senzor` a rămas (hotărârea
    din 22.11), iar `/api/salt` a intrat (saltul la un sfert din „Detalii”, borna M5)."""

    def test_tn01_regulile_serverului(self):
        reguli = sorted(r.rule for r in S.app.url_map.iter_rules())
        self.assertEqual(reguli, sorted(["/", "/api/state", "/api/video", "/api/command", "/api/interventie", "/api/salt",
                                         "/api/senzor", "/static/<path:filename>"]))

    def test_tn01_cadrul_nu_mai_are_ruta(self):
        (self.d / "frame.jpg").write_bytes(b"\xff\xd8\xff\xd9")
        self.assertEqual(self.c.get("/api/frame.jpg").status_code, 404)
        self.assertFalse(hasattr(S, "frame"))


if __name__ == "__main__":
    unittest.main()
