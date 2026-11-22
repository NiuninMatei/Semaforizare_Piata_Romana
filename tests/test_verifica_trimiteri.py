"""Teste pentru verificatorul de trimiteri (`romana.verifica_trimiteri`, condiția F3 a formei finale): documente mici,
scrise anume într-un dosar temporar, cu un depozit de probă care răspunde din memorie la întrebările puse lui git (ce
fișiere sunt urmărite, ce commit-uri există și care sunt strămoși ai ramurii de referință). Un test folosește un depozit
git adevărat, temporar (se sare dacă git lipsește), iar ultimul rulează verificatorul pe documentația adevărată, doar ca
să arate că o citește întreagă, fără să ceară vreun rezultat anume.

Rulare:  set PYTHONPATH=src && python -m unittest tests.test_verifica_trimiteri
"""
import contextlib
import io
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from romana import verifica_trimiteri as vt
from romana.common import ROOT

CONFIG = {
    "locale": [{"prefix": "outputs/", "motiv": "local"}],
    "externe": [{"nume": "routeSampler.py", "motiv": "unealtă SUMO"}],
    "exceptii": [{"cale": "docs/prezentari/Prezentare_M9.pdf", "fel": "după bornă", "motiv": "se publică după bornă"},
                 {"cale": "docs/prezentari/Nefolosita.pdf", "fel": "după bornă", "motiv": "nu e citată"}],
    "strat": {"cuvinte": ["Corectur", "Completare", "retras", "inițial"], "grele": ["Corectur", "Completare"],
              "scutite": ["12", "Anexa B"], "retras_ingaduit_titluri": ["Ce e dovedit"],
              "retras_ingaduit_trimiteri": ["tabelul unic", "Ce e dovedit, ce e retras, ce e ipoteză"]},
}

SCHELET = """# Proba – documentația

## Cuprins

- [1. Context și motivație](#1-context-și-motivație)

## 1. Context și motivație

### 1.1 Sursa video (camera, 2.11.2026)

*Figura 1.1 – camera.*

## 4. Viziune

{patru}

## 9. Rezultate

### 9.0 Ce e dovedit și ce e ipoteză

{noua}

## 12. Jurnalul

{doisprezece}

### 12.2 Observațiile

| # | Observația | Ce s-a făcut |
|---|---|---|
| O1 | ceva | altceva |
| P1–P3 | ceva | altceva |
| C1 | ceva | altceva |

## Anexa A. Fișierele

Nimic.
"""


class DepozitDeProba(vt.Depozit):
    """Răspunde din memorie: fișierele urmărite sunt cele din dosar, commit-urile sunt cele date."""

    def __init__(self, radacina, commituri=None, obiecte=()):
        super().__init__(radacina)
        self.commituri = dict(commituri or {})  # cod -> True dacă e strămoș al ramurii de referință
        self.obiecte = set(obiecte)

    def fisiere(self):
        return {p.relative_to(self.radacina).as_posix() for p in self.radacina.rglob("*") if p.is_file()}

    def tip(self, cod):
        return "commit" if cod in self.commituri else ""

    def e_stramos(self, cod, ref):
        return ref == "HEAD" or self.commituri.get(cod, False)

    def exista_obiect(self, spec):
        return spec in self.obiecte

    def ref_exista(self, ref):
        return True


def scrie(rad: Path, cale: str, text: str = "x\n") -> None:
    p = rad / cale
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def rupte(r: dict) -> list[tuple[str, str]]:
    return [(p["fel"], p["trimitere"]) for k in ("documentatie", "readme") if k in r for p in r[k]["probleme"]]


class Baza(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.rad = Path(self._tmp.name)
        self.commituri = {}
        self.obiecte = set()

    def tearDown(self):
        self._tmp.cleanup()

    def doc(self, patru="Nimic.", noua="Nimic.", doisprezece="Nimic.", readme=None):
        scrie(self.rad, "docs/DOCUMENTATIE.md", SCHELET.format(patru=patru, noua=noua, doisprezece=doisprezece))
        if readme is not None:
            scrie(self.rad, "README.md", readme)

    def verifica(self, config=None):
        dep = DepozitDeProba(self.rad, self.commituri, self.obiecte)
        return vt.Verificator(self.rad, depozit=dep, config=CONFIG if config is None else config).ruleaza()


class TestSectiuniSiNote(Baza):
    """TN-11b, 1: un „§ 7.9” care nu există, o notă folosită și nedefinită, una definită și nefolosită."""

    def test_sectiune_lipsa_si_notele(self):
        self.doc(patru="Vezi § 1.1 și § 7.9; intervalul § 1.1–1.2; după AGPL § 13 și ODbL 1.0 § 4.2 nu e trimitere; "
                       "(§ 1.1, 2.11) are o dată, nu o secțiune; lista § 1.1 și 1.3.[^a] Apoi[^b].\n\n"
                       "[^a]: definită și folosită.\n[^c]: definită, nefolosită.\n[^d]: o dată.\n[^d]: de două ori.\n")
        r = self.verifica()
        lipsa = sorted(p["tinta"] for p in r["documentatie"]["paragrafe_lipsa"])
        self.assertEqual(lipsa, ["1.2", "1.3", "7.9"])
        self.assertNotIn("2.11", lipsa)
        self.assertNotIn("13", lipsa)
        self.assertNotIn("4.2", lipsa)
        x = rupte(r)
        self.assertIn(("notă nedefinită", "b"), x)
        self.assertIn(("notă nefolosită", "c"), x)
        self.assertIn(("notă nefolosită", "d"), x)
        self.assertIn(("notă definită de două ori", "d"), x)
        self.assertNotIn(("notă nedefinită", "a"), x)
        self.assertNotIn(("notă nefolosită", "a"), x)

    def test_licenta_nu_ascunde_trimiterea_din_celula_vecina(self):
        self.doc(patru="| OSM | sub licența ODbL. | § 7.8 |\n| art. | de exemplu art. 14 GDPR. | § 7.7, § 1.1 |\n"
                       "| x | după ODbL 1.0 § 4.2 | § 1.1 |\n")
        lipsa = sorted(p["tinta"] for p in self.verifica()["documentatie"]["paragrafe_lipsa"])
        self.assertEqual(lipsa, ["7.7", "7.8"])

    def test_capitole_anexe_figuri_randuri_12_2(self):
        self.doc(patru="Capitolul 4 și capitolul 8; Anexa A și Anexa C; figura 1.1 și figurile 1.1 și 4.2. "
                       "În § 12.2, rândurile O1, P1–P3, P4 și C2.")
        x = rupte(self.verifica())
        self.assertIn(("capitol", "8"), x)
        self.assertNotIn(("capitol", "4"), x)
        self.assertIn(("anexă", "Anexa C"), x)
        self.assertNotIn(("anexă", "Anexa A"), x)
        self.assertIn(("figură", "4.2"), x)
        self.assertNotIn(("figură", "1.1"), x)
        self.assertEqual(sorted(t for f, t in x if f == "rând § 12.2"), ["C2", "P4"])
        self.assertEqual(self.verifica()["documentatie"]["figuri_fara_legenda"], ["4.2"])

    def test_cod_in_text_nu_e_trimitere(self):
        self.doc(patru="Codul `§ 7.9` și blocul de mai jos nu sunt trimiteri.\n\n```\n§ 8.8 și `docs/lipsa.csv`\n```\n")
        self.assertEqual(rupte(self.verifica()), [])


class TestSubsectiuniAleAnexelor(Baza):
    """„Anexa B.9”, cu intervale și liste, cere și titlul „### B.9 …”, nu doar anexa; textul de sub el rămâne scutit."""

    def test_anexa_b_cu_subsectiuni(self):
        scrie(self.rad, "docs/DOCUMENTATIE.md", SCHELET.format(
            patru="În Anexa B.9 și în Anexa B.8; lista Anexa B.9 și B.10; intervalul Anexa B.9–B.11; textul Anexei B.9 "
                  "și Anexa A. [t](#b9-testul) [u](#b8-lipsa)", noua="Nimic.", doisprezece="Nimic.")
            + "\n## Anexa B. Istoricul evaluărilor\n\n### B.9 Testul\n\n**Corectură din 3.11.** Ca istoric.\n\n"
              "### B.10 Confirmarea\n\nNimic.\n")
        r = self.verifica()
        x = rupte(r)
        self.assertEqual(sorted(t for f, t in x if f == "anexă"), ["Anexa B.11", "Anexa B.8"])
        self.assertIn(("ancoră", "#b8-lipsa"), x)
        self.assertNotIn(("ancoră", "#b9-testul"), x)
        self.assertEqual((r["documentatie"]["strat_randuri"], r["documentatie"]["strat_randuri_scutite"]), (0, 1))


class TestCitateleNumerotariiVechi(Baza):
    """În secțiunea numită la `citate_vechi`, „§ 9.9” scris între ghilimele e citatul unei numerotări vechi,
    nu o trimitere ruptă; fără ghilimele ori în altă secțiune rămâne rupt, iar un citat fără folos se raportează."""

    def test_citatul_doar_intre_ghilimele_si_doar_in_locul_lui(self):
        scrie(self.rad, "docs/DOCUMENTATIE.md", SCHELET.format(
            patru="Și aici „§ 9.9” e o trimitere ruptă.", noua="Nimic.", doisprezece="Nimic.")
            + "\n## Anexa B. Istoricul evaluărilor\n\nAtunci „§ 9.9” se citește „Anexa B.9”, iar § 9.9 "
              "fără ghilimele e o trimitere.\n\n### B.9 Testul\n\nNimic.\n")
        cfg = {**CONFIG, "citate_vechi": [{"loc": "Anexa B", "trimitere": "§ 9.9", "motiv": "citat"},
                                          {"loc": "Anexa B", "trimitere": "§ 9.11", "motiv": "nu mai e citat"}]}
        r = self.verifica(cfg)
        self.assertEqual([(p["loc"], p["tinta"]) for p in r["documentatie"]["paragrafe_lipsa"]],
                         [("4", "9.9"), ("Anexa B", "9.9")])
        self.assertEqual((r["citate_vechi"], r["citate_de_prisos"]), (1, ["Anexa B | § 9.11"]))
        self.assertEqual(rupte(self.verifica()), [("secțiune", "§ 9.9")] * 3)


class TestCai(Baza):
    """TN-11b, 2: un fișier lipsă, apoi aceeași cale marcată ca locală; în plus, numele scurte și tiparele."""

    def setUp(self):
        super().setUp()
        scrie(self.rad, "docs/rezultate/ok.csv")
        scrie(self.rad, "docs/rezultate/zi_2026-10-21.csv")
        scrie(self.rad, "src/romana/bridge/live_twin.py")
        scrie(self.rad, "docs/rezultate/validare_alegere.json")

    def test_lipsa_apoi_locala(self):
        self.doc(patru="Fișierul `docs/rezultate/lipsa.csv` lipsește.")
        self.assertEqual(rupte(self.verifica()), [("cale", "docs/rezultate/lipsa.csv")])
        self.doc(patru="Fișierul `outputs/rezultate/lipsa.csv` e local.")
        r = self.verifica()
        self.assertEqual(rupte(r), [])
        self.assertEqual(r["documentatie"]["cai_pe_stare"], {"local": 1})

    def test_nume_scurte_tipare_si_sfarsituri(self):
        self.doc(patru="Bune: `docs/rezultate/ok.csv`, `ok.csv`, `rezultate/ok.csv`, `live_twin.py`, `bridge/live_twin.py`, "
                       "`zi_<zi>.csv`, `docs/rezultate/zi_AAAA-LL-ZZ.csv`, `docs/rezultate/zi_*.csv`, "
                       "cu terminația `_alegere.json`, dosarul `docs/rezultate/`. Rupte: `nu_e.csv`, `zz_<zi>.csv`.")
        r = self.verifica()
        self.assertEqual(sorted(rupte(r)), [("cale", "nu_e.csv"), ("cale", "zz_<zi>.csv")])
        stari = {c["cale"]: c["stare"] for c in r["documentatie"]["cai_lipsa"]}
        self.assertEqual(stari["zz_<zi>.csv"], "tipar fără potrivire")

    def test_argumentele_unei_comenzi_nu_se_cer_in_depozit(self):
        scrie(self.rad, "src/romana/demo.py", "import argparse\np = argparse.ArgumentParser()\np.add_argument('--out')\n")
        self.doc(patru="Comanda `python -m romana.demo tinte.json --out docs/rezultate/lipsa.csv` scrie un fișier.")
        r = self.verifica()
        self.assertEqual(rupte(r), [("cale", "docs/rezultate/lipsa.csv")])
        n = r["documentatie"]["numarate"]
        self.assertEqual(n["argumente necontrolate"], 1)
        self.assertEqual(r["trimiteri_total"], sum(v for a, v in n.items() if a != "argumente necontrolate"))

    def test_acoladele(self):
        scrie(self.rad, "docs/rezultate/d_20.json")
        scrie(self.rad, "docs/rezultate/d_40.json")
        self.doc(patru="Fișierele `d_{20,40}.json` există; din `d_{20,40,70}.json` unul lipsește.")
        r = self.verifica()
        self.assertEqual(rupte(r), [("cale", "d_{20,40,70}.json")])
        self.assertEqual(r["documentatie"]["cai_pe_stare"], {"da (tipar)": 1, "nu": 1})

    def test_prescurtarea_extensiei(self):
        scrie(self.rad, "models/m.zip")
        scrie(self.rad, "models/m.npz")
        self.doc(patru="Modelul `models/m.zip`, `.npz` și `.json`. Scenariile, fișiere `.sumocfg`.")
        r = self.verifica()
        self.assertEqual(rupte(r), [("cale", "models/m.json")])
        self.assertEqual([c["cale"] for c in r["documentatie"]["cai_lipsa"]], ["models/m.json"])

    def test_cale_dintr_un_commit(self):
        self.obiecte = {"abc1234:config/camera.json"}
        self.commituri = {"abc1234": True}
        self.doc(patru="Fișierul `abc1234:config/camera.json` și `abc1234:config/lipsa.json`.")
        self.assertEqual(rupte(self.verifica()), [("cale", "abc1234:config/lipsa.json")])


class TestLegaturiSiAncore(Baza):
    """TN-11b, 3: o ancoră `#…` greșită în README."""

    def test_ancora_gresita_in_readme(self):
        self.doc(readme="# Proba\n\n- [bun](docs/DOCUMENTATIE.md#11-sursa-video-camera-2112026)\n"
                        "- [greșit](docs/DOCUMENTATIE.md#gresit)\n- [lipsă](docs/LIPSA.md)\n- [sus](#proba)\n"
                        "- [afară](https://example.org/x)\n")
        x = rupte(self.verifica())
        self.assertEqual(sorted(x), [("ancoră", "docs/DOCUMENTATIE.md#gresit"), ("legătură", "docs/LIPSA.md")])

    def test_cuprinsul_si_imaginile_documentului(self):
        scrie(self.rad, "docs/imagini/a.jpg")
        self.doc(patru="![a](imagini/a.jpg) ![b](imagini/b.jpg) [x](#4-viziune) [y](#5-lipsa) [z](rezultate/)")
        x = rupte(self.verifica())
        self.assertEqual(sorted(x), [("ancoră", "#5-lipsa"), ("imagine", "imagini/b.jpg"), ("legătură", "rezultate/")])

    def test_slug_github(self):
        self.assertEqual(vt.slug_github("6.5 Geamănul corectat: coliziunile ascunse și programul real (2.11.2026)"),
                         "65-geamănul-corectat-coliziunile-ascunse-și-programul-real-2112026")
        self.assertEqual(vt.slug_github("Anexa A. Fișierele de rezultate (`docs/rezultate/`)"),
                         "anexa-a-fișierele-de-rezultate-docsrezultate")
        self.assertEqual(vt.ancore_fisier(["## A", "## A"]), {"a", "a-1"})


class TestCommituri(Baza):
    """TN-11b, 4: un cod de commit care nu e strămoș al ramurii de referință."""

    def test_depozit_de_proba(self):
        self.commituri = {"aaaaaaa": True, "bbbbbbb": False}
        self.doc(patru="Codurile `aaaaaaa`, `bbbbbbb` și `ccccccc`; `1234567` e un număr, nu un cod.")
        r = self.verifica()
        self.assertEqual(sorted(rupte(r)), [("commit lipsă", "ccccccc"), ("commit în afara ref", "bbbbbbb")])
        com = r["documentatie"]["commituri"]
        self.assertEqual(set(com), {"aaaaaaa", "bbbbbbb", "ccccccc"})
        self.assertEqual((com["bbbbbbb"]["exista"], com["bbbbbbb"]["in_main"], com["bbbbbbb"]["in_HEAD"]),
                         (True, False, True))

    def test_commit_in_comanda_git_si_in_cod_cale(self):
        scrie(self.rad, "config/a.json")
        self.commituri = {"aaaaaaa": True, "bbbbbbb": False}
        # din valul 2, § 2.3: calea din `git checkout <cod> -- <cale>` se caută în acel commit
        self.obiecte = {"aaaaaaa:config/a.json", "bbbbbbb:config/a.json"}
        self.doc(patru="Aduse cu `git checkout aaaaaaa -- config/a.json`, cu `git checkout ccccccc -- config/a.json` "
                       "și cu `git show bbbbbbb:config/a.json`; `python x.py deadbee` nu e o comandă git.")
        r = self.verifica()
        self.assertEqual(sorted(rupte(r)), [("commit lipsă", "ccccccc"), ("commit în afara ref", "bbbbbbb")])
        self.assertEqual(set(r["documentatie"]["commituri"]), {"aaaaaaa", "bbbbbbb", "ccccccc"})

    @unittest.skipUnless(shutil.which("git"), "git lipsește")
    def test_depozit_git_adevarat(self):
        def git(*a):
            return subprocess.run(["git", "-C", str(self.rad), "-c", "user.name=Proba",
                                   "-c", "user.email=proba@example.invalid", "-c", "commit.gpgsign=false", *a],
                                  capture_output=True, text=True, check=True).stdout.strip()

        subprocess.run(["git", "-c", "init.defaultBranch=main", "init", "-q", str(self.rad)], check=True,
                       capture_output=True)
        scrie(self.rad, "a.txt", "a\n")
        git("add", "a.txt")
        git("commit", "-q", "-m", "primul")
        primul = git("rev-parse", "HEAD")
        git("checkout", "-q", "-b", "ramura")
        scrie(self.rad, "b.txt", "b\n")
        git("add", "b.txt")
        git("commit", "-q", "-m", "al doilea")
        al_doilea = git("rev-parse", "HEAD")
        self.doc(patru=f"Codurile `{primul}` și `{al_doilea}`.")
        git("add", "docs/DOCUMENTATIE.md")
        git("commit", "-q", "-m", "documentul")
        cfg = dict(CONFIG)
        r = vt.Verificator(self.rad, config=cfg, ref="main").ruleaza()
        self.assertEqual(rupte(r), [("commit în afara ref", al_doilea)])
        r = vt.Verificator(self.rad, config=cfg, ref="ramura").ruleaza()
        self.assertEqual(rupte(r), [])
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            cod = vt.main(["--radacina", str(self.rad), "--ref", "nu-exista", "--json", str(self.rad / "r.json")])
        self.assertEqual(cod, 2)
        self.assertIn("nu-exista", err.getvalue())
        self.assertFalse((self.rad / "r.json").exists())


class TestStraturi(Baza):
    """TN-11b, 5 și critic-014: „Corectură” în § 4 se numără, în § 12 nu."""

    def test_corectura_in_4_numarata_in_12_nu(self):
        self.doc(patru="**Corectură din 3.11.** Altfel.", doisprezece="> **Corectură din 3.11.** În jurnal.")
        r = self.verifica()
        d = r["documentatie"]
        self.assertEqual(d["strat_randuri"], 1)
        self.assertEqual(d["strat_grele_randuri"], 1)
        self.assertEqual(d["strat_randuri_scutite"], 1)
        self.assertEqual(d["strat_pe_sectiune"], {"4": 1})
        self.assertFalse(r["strat_tinta"]["atinsa"])

    def test_retras_ingaduit_doar_in_tabelul_unic(self):
        self.doc(patru="Rezultatul a fost retras.", noua="| E15 | retras | geamănul vechi |")
        r = self.verifica()
        self.assertEqual(r["documentatie"]["strat_randuri"], 2)
        self.assertEqual(r["strat_tinta"]["retras_in_afara_locurilor_ingaduite"], 1)
        self.doc(noua="| E15 | retras | geamănul vechi |")
        r = self.verifica()
        self.assertEqual(r["strat_tinta"], {"grele_in_afara_scutirilor": 0, "retras_in_afara_locurilor_ingaduite": 0,
                                            "atinsa": True})

    def test_tabelul_unic_sub_un_titlu_fara_numar(self):
        self.doc(patru="### Ce e dovedit, ce e retras\n\n| TU-01 | retras |\n\n### 4.1 Altceva\n\nA fost retras.")
        r = self.verifica()
        self.assertEqual(r["documentatie"]["strat_randuri"], 3)
        self.assertEqual(r["strat_tinta"]["retras_in_afara_locurilor_ingaduite"], 1)
        self.assertEqual({s["r"] for s in r["documentatie"]["strat"] if not s["retras_ingaduit"]},
                         {next(i for i, x in enumerate(
                             (self.rad / "docs/DOCUMENTATIE.md").read_text(encoding="utf-8").splitlines(), 1)
                             if x == "A fost retras.")})


class TestMarciDeCaseta(Baza):
    """Un cuvânt greu se numără doar ca marcă de casetă (lipit de „*”, „**” ori de ghilimele), nu ca subșir."""

    def grele(self, patru):
        self.doc(patru=patru)
        return self.verifica()["documentatie"]["strat_grele_randuri"]

    def test_marca_adevarata_ramane_grea(self):
        self.assertEqual(self.grele("**Corectură din 3.11.** Altfel."), 1)
        self.assertEqual(self.grele("> **Completare din 4.11.** Altfel."), 1)
        self.assertEqual(self.grele("*Corecturile din 28.10.* Zonele s-au schimbat."), 1)
        self.assertEqual(self.grele("A stat aici o casetă „Corectură importantă, 2.11.2026”."), 1)

    def test_cuvantul_in_fraza_nu_mai_e_greu(self):
        self.assertEqual(self.grele("| Factorul de corectură | 0,98 | cât contează |"), 0)
        self.assertEqual(self.grele("Autorul a făcut două corecturi.\nCorectura schimbă doar pietonii."), 0)
        self.assertEqual(self.grele("Completarea listei a durat o zi."), 0)
        self.assertEqual(self.grele("O *corectură* scrisă în cursivă, cu literă mică."), 0)

    def test_marca_din_jurnal_ramane_scutita(self):
        self.doc(doisprezece="> **Corectură din 2.11.2026.** Istoric.\n\nPrima corectură a fost greșită.")
        d = self.verifica()["documentatie"]
        self.assertEqual((d["strat_grele_randuri"], d["strat_randuri_scutite"]), (0, 1))  # doar marca


class TestRetrasCuTrimitere(Baza):
    """„retras” e îngăduit în afara tabelului unic doar într-o bucată (paragraf, rând de tabel, element de listă) care
    citează un rând din tabel cu starea „retras” ori care numește tabelul; un titlu, împreună cu prima bucată de sub
    el."""

    TABEL = ("| TU | Ce spune | Starea |\n|---|---|---|\n| TU-30 | Testul din 28–29.10 | retras |\n"
             "| TU-07 | Planul nu duce vârful | dovedit |")

    def judeca(self, patru):
        self.doc(patru=patru, noua=self.TABEL)
        r = self.verifica()
        randuri = (self.rad / "docs/DOCUMENTATIE.md").read_text(encoding="utf-8").splitlines()
        sectiune_4 = randuri.index("## 4. Viziune")
        return {randuri[s["r"] - 1]: s.get("temei", "") for s in r["documentatie"]["strat"]
                if s["cuvant"] == "retras" and s["r"] > sectiune_4
                and randuri[s["r"] - 1] not in self.TABEL.splitlines()}, r

    def test_paragraf_cu_cod_tu_care_exista(self):
        rez, r = self.judeca("Testul a fost retras\npe 2.11 (TU-30).")
        self.assertEqual(rez, {"Testul a fost retras": "TU-30"})
        self.assertTrue(r["strat_tinta"]["atinsa"])

    def test_cod_tu_care_nu_e_in_tabel(self):
        rez, r = self.judeca("Testul a fost retras (TU-77).")
        self.assertEqual(rez, {"Testul a fost retras (TU-77).": ""})
        self.assertEqual(r["strat_tinta"]["retras_in_afara_locurilor_ingaduite"], 1)

    def test_fara_nicio_trimitere(self):
        rez, r = self.judeca("Testul a fost retras pe 2.11.")
        self.assertEqual(rez, {"Testul a fost retras pe 2.11.": ""})
        self.assertFalse(r["strat_tinta"]["atinsa"])

    def test_paragraf_care_numeste_tabelul(self):
        rez, _ = self.judeca("Testul a fost retras; starea lui\ne în Tabelul unic.")
        self.assertEqual(rez, {"Testul a fost retras; starea lui": "tabelul unic"})

    def test_paragraf_care_citeaza_titlul_tabelului(self):
        rez, _ = self.judeca("Testul a fost retras; vezi „Ce e dovedit, ce e retras, ce e ipoteză”.")
        self.assertEqual(rez, {"Testul a fost retras; vezi „Ce e dovedit, ce e retras, ce e ipoteză”.":
                               "ce e dovedit, ce e retras, ce e ipoteză"})

    def test_cod_tu_al_unui_rand_cu_alta_stare(self):
        rez, r = self.judeca("Testul a fost retras (TU-07).")
        self.assertEqual(rez, {"Testul a fost retras (TU-07).": ""})
        self.assertEqual(r["strat_tinta"]["retras_in_afara_locurilor_ingaduite"], 1)
        rez, _ = self.judeca("Testul a fost retras (TU-07, TU-30).")
        self.assertEqual(rez, {"Testul a fost retras (TU-07, TU-30).": "TU-30"})
        rez, _ = self.judeca("Testul a fost retras (TU-07); starea lui e în tabelul unic.")
        self.assertEqual(rez, {"Testul a fost retras (TU-07); starea lui e în tabelul unic.": "tabelul unic"})

    def test_titlul_cu_prima_bucata_care_trimite(self):
        rez, r = self.judeca("### 4.1 Testul retras\n\nA fost scos din uz pe 2.11\n(TU-30, § 9).")
        self.assertEqual(rez, {"### 4.1 Testul retras": "TU-30"})
        self.assertTrue(r["strat_tinta"]["atinsa"])
        rez, _ = self.judeca("### 4.1 Testul retras\n- Scos din uz (TU-30).\n- Altul.")
        self.assertEqual(rez, {"### 4.1 Testul retras": "TU-30"})
        rez, _ = self.judeca("### 4.1 Testul retras\n\n| R1 | scos din uz, vezi tabelul unic |")
        self.assertEqual(rez, {"### 4.1 Testul retras": "tabelul unic"})

    def test_titlul_fara_trimitere_in_prima_bucata(self):
        rez, r = self.judeca("### 4.1 Testul retras\n\nPrima bucată, fără trimitere.\n\nA doua, în TU-30.")
        self.assertEqual(rez, {"### 4.1 Testul retras": ""})
        self.assertFalse(r["strat_tinta"]["atinsa"])
        rez, _ = self.judeca("### 4.1 Testul retras\n- Scos din uz.\n- Altul (TU-30).")
        self.assertEqual(rez, {"### 4.1 Testul retras": ""})
        rez, _ = self.judeca("### 4.1 Testul retras\n\n#### 4.1.1 Altul\n\nScos din uz (TU-30).")
        self.assertEqual(rez, {"### 4.1 Testul retras": ""})
        rez, _ = self.judeca("### 4.1 Testul retras\n\n#### 4.1.1 Altul (TU-30)\n\nScos din uz.")
        self.assertEqual(rez, {"### 4.1 Testul retras": ""})  # subtitlul nu e prima bucată
        rez, _ = self.judeca("### 4.1 Testul retras\n\nScos din uz (TU-07).")
        self.assertEqual(rez, {"### 4.1 Testul retras": ""})

    def test_prima_bucata_nu_ia_trimiterea_titlului(self):
        rez, _ = self.judeca("### 4.1 Testul din TU-30\n\nA fost retras pe 2.11.")
        self.assertEqual(rez, {"A fost retras pe 2.11.": ""})

    def test_readme_foloseste_codurile_tabelului_din_documentatie(self):
        self.doc(noua=self.TABEL, readme="# Proba\n\nAgentul, retras (TU-30).\n")
        strat = self.verifica()["readme"]["strat"]
        self.assertEqual([(s["cuvant"], s.get("temei", "")) for s in strat], [("retras", "TU-30")])

    def test_paragraful_vecin_nu_ajunge(self):
        rez, _ = self.judeca("Testul a fost retras.\n\nAltul e în TU-30.")
        self.assertEqual(rez, {"Testul a fost retras.": ""})

    def test_randul_de_tabel_se_judeca_singur(self):
        rez, _ = self.judeca("| R1 | testul a fost retras |\n| R2 | altul (TU-30) |\n| R3 | retras (TU-30) |")
        self.assertEqual(rez, {"| R1 | testul a fost retras |": "", "| R3 | retras (TU-30) |": "TU-30"})

    def test_elementul_de_lista_se_judeca_singur(self):
        rez, _ = self.judeca("- Testul a fost retras.\n- Altul (TU-30).\n- Și acesta, retras\n  pe 2.11 (TU-30).")
        self.assertEqual(rez, {"- Testul a fost retras.": "", "- Și acesta, retras": "TU-30"})

    def test_bucata_unui_rand(self):
        randuri = ["Început", "de paragraf", "", "- element", "  continuat", "- altul", "| a | b |", "> citat", "> dus"]
        self.assertEqual(vt.bucata(randuri, 1), "Început\nde paragraf")
        self.assertEqual(vt.bucata(randuri, 4), "- element\n  continuat")
        self.assertEqual(vt.bucata(randuri, 5), "- altul")
        self.assertEqual(vt.bucata(randuri, 6), "| a | b |")
        self.assertEqual(vt.bucata(randuri, 8), "> citat\n> dus")
        citat = ["> - element", ">   continuat", "> - altul"]
        self.assertEqual(vt.bucata(citat, 1), "> - element\n>   continuat")

    def test_bucata_cu_titlul(self):
        randuri = ["### Titlul", "", "", "Primul", "paragraf", "", "Al doilea"]
        self.assertEqual(vt.bucata_cu_titlul(randuri, 0), "### Titlul\nPrimul\nparagraf")
        self.assertEqual(vt.bucata_cu_titlul(randuri, 4), "Primul\nparagraf")
        self.assertEqual(vt.bucata_cu_titlul(["### T", "| a | b |", "| c | d |"], 0), "### T\n| a | b |")
        self.assertEqual(vt.bucata_cu_titlul(["### T", "", "#### U", "text"], 0), "### T")
        self.assertEqual(vt.bucata_cu_titlul(["### T", "", "```", "cod TU-30", "```"], 0), "### T")
        self.assertEqual(vt.bucata_cu_titlul(["### T", ""], 0), "### T")

    def test_coduri_retrase(self):
        randuri = ["| TU | Ce spune | Cifra | Starea | Pe ce |", "|---|---|---|---|---|",
                   "| TU-01 | ciclul | ≈125–155 s | dovedit | camera, retras din altă parte |",
                   "| TU-02 | testul `a \\| b` | 3% | retras | geamănul |",
                   "| TU-03 | două stări | 1 | dovedit / retras | testele |",
                   "| TU-04 | ipoteza | – | ipoteză | – |", "",
                   "| TU-05 | fără cap de tabel | 1 | retras | – |", "",
                   "| TU | Ce spune | Pe ce |", "|---|---|---|", "| TU-06 | fără coloana stării | retras |"]
        self.assertEqual(vt.coduri_retrase(randuri), {"TU-02", "TU-03"})


class TestOptiuniSiModule(Baza):
    """TN-11b, 6: o opțiune `--x` care nu e în `argparse`."""

    def setUp(self):
        super().setUp()
        scrie(self.rad, "src/romana/__init__.py", "")
        scrie(self.rad, "src/romana/demo.py",
              "import argparse\n\ndef ruleaza():\n    pass\n\np = argparse.ArgumentParser()\n"
              "p.add_argument('--zi')\np.add_argument(\"--publica\", action='store_true')\n")
        scrie(self.rad, "src/romana/pachet/__init__.py", "")
        scrie(self.rad, "src/romana/pachet/__main__.py", "import argparse\nargparse.ArgumentParser().add_argument('--tot')\n")

    def test_optiune_lipsa(self):
        self.doc(patru="Comanda `python -m romana.demo --zi 2026-10-21 --nu-exista`, apoi `romana.demo` cu `--publica` "
                       "ori `--pub`; pachetul `python -m romana.pachet --tot`.")
        r = self.verifica()
        self.assertEqual(rupte(r), [("opțiune", "--nu-exista")])
        self.assertEqual(r["documentatie"]["numarate"]["opțiuni"], 5)

    def test_modul_si_atribut_lipsa(self):
        self.doc(patru="Modulele `romana.demo`, `romana.demo.ruleaza`, `romana.demo.lipseste`, `romana.lipsa`; "
                       "fișierul `romana.net.xml` nu e modul.")
        x = rupte(self.verifica())
        self.assertIn(("modul", "romana.lipsa"), x)
        self.assertIn(("atribut", "romana.demo.lipseste"), x)
        self.assertNotIn(("atribut", "romana.demo.ruleaza"), x)
        self.assertFalse(any(t == "romana.net.xml" for f, t in x if f == "modul"))

    def test_optiunile_altei_comenzi_nu_sunt_ale_modulului(self):
        self.doc(patru="Întâi `romana.demo`, apoi `scripts/altul.bat --orice`.")
        scrie(self.rad, "scripts/altul.bat")
        self.assertEqual(rupte(self.verifica()), [])


class TestExceptii(Baza):
    """TN-11b, 7: cele trei feluri de excepții (din listă, locale, din afară)."""

    def test_trei_feluri(self):
        self.doc(patru="Prezentarea `docs/prezentari/Prezentare_M9.pdf`, adică `Prezentare_M9.pdf`; jurnalul "
                       "`outputs/logs/x.csv`; unealta `routeSampler.py`; lipsă `docs/prezentari/Prezentare_M8.pdf`.")
        r = self.verifica()
        stari = {c["cale"]: c["stare"] for c in [*r["documentatie"]["cai_lipsa"]]}
        self.assertEqual(rupte(r), [("cale", "docs/prezentari/Prezentare_M8.pdf")])
        self.assertEqual(stari, {"docs/prezentari/Prezentare_M8.pdf": "nu"})
        self.assertEqual(r["documentatie"]["cai_pe_stare"], {"excepție": 2, "local": 1, "extern": 1, "nu": 1})
        self.assertEqual(r["exceptii_de_prisos"], ["docs/prezentari/Nefolosita.pdf"])

    def test_exceptia_nu_ascunde_fisierul_care_exista(self):
        scrie(self.rad, "docs/prezentari/Prezentare_M9.pdf")
        self.doc(patru="Prezentarea `docs/prezentari/Prezentare_M9.pdf`.")
        r = self.verifica()
        self.assertEqual(r["documentatie"]["cai_pe_stare"], {"da": 1})
        self.assertIn("docs/prezentari/Prezentare_M9.pdf", r["exceptii_de_prisos"])


class TestComanda(Baza):
    """Codul de ieșire și raportul JSON, prin `main`, cu depozitul de probă."""

    def ruleaza_main(self, *arg):
        iesire = self.rad / "raport" / "trimiteri.json"
        cfg = self.rad / "cfg.json"
        cfg.write_text(json.dumps(CONFIG, ensure_ascii=False), encoding="utf-8")
        buf = io.StringIO()
        with mock.patch.object(vt, "Depozit", DepozitDeProba), contextlib.redirect_stdout(buf):
            cod = vt.main(["--radacina", str(self.rad), "--config", str(cfg), "--json", str(iesire), *arg])
        return cod, json.loads(iesire.read_text(encoding="utf-8")), buf.getvalue()

    def test_cod_0_pe_documentul_curat_si_1_cu_o_trimitere_rupta(self):
        self.doc(patru="Vezi § 1.1.")
        cod, raport, text = self.ruleaza_main()
        self.assertEqual(cod, 0)
        self.assertEqual(raport["cod_iesire"], 0)
        for cheie in ("strat_pe_sectiune", "paragrafe_lipsa", "commituri", "cai_lipsa", "figuri_fara_legenda",
                      "note_definite_de_doua_ori", "strat_randuri_toate"):
            self.assertIn(cheie, raport["documentatie"])
        self.assertIn("Codul de ieșire: 0", text)
        self.doc(patru="Vezi § 7.9.")
        cod, raport, text = self.ruleaza_main()
        self.assertEqual(cod, 1)
        self.assertEqual(raport["rupte_pe_fel"], {"secțiune": 1})
        self.assertIn("(§ 4) | secțiune | § 7.9", text)

    def test_cere_strat(self):
        self.doc(patru="**Corectură.** Altfel.")
        self.assertEqual(self.ruleaza_main()[0], 0)
        self.assertEqual(self.ruleaza_main("--cere-strat")[0], 1)

    def test_eroare_de_folosire(self):
        self.doc()
        err = io.StringIO()
        with mock.patch.object(vt.Depozit, "fisiere", side_effect=RuntimeError("nu e depozit")), \
                contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            cod = vt.main(["--radacina", str(self.rad), "--json", str(self.rad / "r.json")])
        self.assertEqual(cod, 2)
        self.assertIn("nu e depozit", err.getvalue())


def rand_cu(rad: Path, inceput: str) -> int:
    """Numărul rândului din documentul de probă care începe cu textul dat."""
    return next(i for i, x in enumerate((rad / "docs/DOCUMENTATIE.md").read_text(encoding="utf-8").splitlines(), 1)
                if x.startswith(inceput))


class TestBlocuriIngradite(Baza):
    """Valul 2, § 2.2: comenzile din blocurile îngrădite se verifică la fel ca codul dintre apostroafe inverse; ieșirile,
    blocurile fără comenzi și locurile cu <…> nu se judecă; totul se numără despărțit."""

    def setUp(self):
        super().setUp()
        scrie(self.rad, "src/romana/__init__.py", "")
        scrie(self.rad, "src/romana/demo.py", "import argparse\np = argparse.ArgumentParser()\np.add_argument('--zi')\n"
                                              "p.add_argument('--out')\n")
        scrie(self.rad, "scripts/0_instalare.bat")
        scrie(self.rad, "docs/rezultate/ok.csv")

    def test_comenzi_cmd_bune_si_rupte(self):
        bs = chr(92)
        self.doc(patru="\n".join([
            "```bat",
            "git clone https://example.org/proba.git",
            "cd proba",
            "scripts" + bs + "0_instalare.bat",
            "scripts" + bs + "lipsa.bat",
            ".venv" + bs + "Scripts" + bs + "python -m romana.demo --zi 2026-10-21 --nu-exista",
            "python -m romana.lipsa",
            "REM un comentariu cu scripts" + bs + "altul.bat",
            "Instalare terminata.",
            "```"]))
        r = self.verifica()
        self.assertEqual(sorted(rupte(r)), [("cale", "scripts/lipsa.bat"), ("modul", "romana.lipsa"),
                                            ("opțiune", "--nu-exista")])
        d = r["documentatie"]
        self.assertTrue(all(p.get("bloc") for p in d["probleme"]))
        b = d["blocuri"]
        self.assertEqual((b["blocuri"], b["rânduri"], b["comenzi"], b["rânduri care nu sunt comenzi"], b["rupte"]),
                         (1, 8, 6, 2, 3))
        self.assertEqual(b["numarate"], {"căi": 2, "module": 2, "opțiuni": 2})
        self.assertNotIn("căi", d["numarate"])  # numărate despărțit de codul din text
        self.assertEqual((r["trimiteri_din_blocuri"], r["rupte_din_blocuri"]), (6, 3))
        self.assertEqual(r["trimiteri_total"], sum(d["numarate"].values()) + 6)

    def test_powershell_prompt_continuari_si_redirectari(self):
        bs = chr(92)
        self.doc(patru="\n".join([
            "```powershell",
            "PS C:" + bs + 'proba> $env:PYTHONPATH="src"',
            "PS C:" + bs + "proba> python -m romana.demo --zi 1 `",
            "    --gresita-ps",
            "```",
            "",
            "```cmd",
            "python -m romana.demo ^",
            "  --out docs" + bs + "rezultate" + bs + "ok.csv ^",
            "  --gresita-cmd",
            "set PYTHONPATH=src && python -m romana.demo --zi 1 > outputs" + bs + "lipsa" + bs + "jurnal.txt 2>&1",
            "```"]))
        r = self.verifica()
        self.assertEqual(sorted(rupte(r)), [("opțiune", "--gresita-cmd"), ("opțiune", "--gresita-ps")])
        rr = {p["trimitere"]: p["r"] for p in r["documentatie"]["probleme"]}
        self.assertEqual(rr["--gresita-ps"], rand_cu(self.rad, "PS C:" + bs + "proba> python"))  # începutul comenzii
        self.assertEqual(rr["--gresita-cmd"], rand_cu(self.rad, "python -m romana.demo ^"))
        b = r["documentatie"]["blocuri"]
        self.assertEqual((b["blocuri"], b["comenzi"], b["rânduri continuate"]), (2, 4, 3))
        self.assertEqual(b["numarate"], {"module": 3, "opțiuni": 5, "căi": 1})  # ținta redirectării nu se cere

    def test_iesirile_dintr_o_sesiune_cu_prompt(self):
        # verificarea valului 2: într-un bloc cu prompt, rândurile fără prompt sunt ieșiri și nu se judecă (§ 2.2);
        # un bloc fără niciun prompt își judecă în continuare comenzile
        bs = chr(92)
        self.doc(patru="\n".join([
            "```powershell",
            "PS C:" + bs + "proba> python -m romana.demo --zi 1",
            "tests" + bs + "test_lipsa.py ....                 [100%]",
            "Python 3.12.7",
            "PS C:" + bs + "proba> scripts" + bs + "lipsa.bat",
            "```",
            "",
            "```bat",
            "scripts" + bs + "lipsa2.bat",
            "```"]))
        r = self.verifica()
        self.assertEqual(sorted(rupte(r)), [("cale", "scripts/lipsa.bat"), ("cale", "scripts/lipsa2.bat")])
        b = r["documentatie"]["blocuri"]
        self.assertEqual((b["comenzi"], b["rânduri care nu sunt comenzi"]), (3, 2))
        self.assertEqual(b["numarate"], {"module": 1, "opțiuni": 1, "căi": 2})

    def test_locurile_cu_semne_si_blocurile_fara_comenzi(self):
        bs = chr(92)
        self.doc(patru="\n".join([
            "```",
            "python -m romana.<modul> --<optiune>",
            "scripts" + bs + "<nume>.bat --zi <zi>",
            "python -m romana.demo --out <fisier.csv>",
            "docs/lipsa.csv",
            "```",
            "",
            "```mermaid",
            "flowchart LR",
            '  A["python -m romana.lipsa"] --> B["docs/lipsa.csv"]',
            "```",
            "",
            "```text",
            "python -m romana.lipsa --nimic",
            "```"]))
        r = self.verifica()
        self.assertEqual(rupte(r), [])
        b = r["documentatie"]["blocuri"]
        self.assertEqual((b["blocuri"], b["blocuri fără comenzi"], b["comenzi"], b["locuri cu <…>"]), (3, 2, 3, 5))
        self.assertEqual(b["rânduri care nu sunt comenzi"], 4)  # ieșirea „docs/lipsa.csv” și cele trei rânduri din blocurile fără comenzi
        self.assertEqual(b["numarate"], {"module": 1, "opțiuni": 1})

    def test_codul_de_iesire(self):
        self.doc(patru="```bat\nscripts" + chr(92) + "lipsa.bat\n```")
        cod, raport, text = TestComanda.ruleaza_main(self)
        self.assertEqual(cod, 1)
        self.assertEqual(raport["rupte_pe_fel"], {"cale": 1})
        self.assertIn("în blocul îngrădit", text)
        self.assertIn("blocuri îngrădite: 1", text)
        self.doc(patru="```bat\nscripts" + chr(92) + "0_instalare.bat\n```")
        self.assertEqual(TestComanda.ruleaza_main(self)[0], 0)


class TestCaleaDinCommitulComenzii(Baza):
    """Valul 2, § 2.3: calea din `git checkout <cod> -- <cale>` și din `git show <cod>:<cale>` se caută în acel commit."""

    def test_checkout_si_show(self):
        scrie(self.rad, "config/a.json")
        self.commituri = {"aaaaaaa": True}
        self.obiecte = {"aaaaaaa:config/vechi.json", "aaaaaaa:sumo/demand"}
        self.doc(patru="Bune: `git checkout aaaaaaa -- config/vechi.json sumo/demand/`, `git show aaaaaaa:config/vechi.json`, "
                       "`git checkout HEAD -- config/a.json`, `git checkout -- config/a.json`. Rupte: "
                       "`git checkout aaaaaaa -- config/a.json`, `git show aaaaaaa:config/a.json`. Nejudecată: "
                       "`git checkout ccccccc -- config/vechi.json`.\n\n"
                       "```bat\ngit checkout aaaaaaa -- config/vechi.json\ngit checkout aaaaaaa -- config/lipsa.json\n```")
        r = self.verifica()
        self.assertEqual(sorted(rupte(r)), [("cale", "aaaaaaa:config/a.json"), ("cale", "config/a.json"),
                                            ("cale", "config/lipsa.json"), ("commit lipsă", "ccccccc")])
        p = {x["trimitere"]: x for x in r["documentatie"]["probleme"]}
        self.assertEqual(p["config/a.json"]["commit"], "aaaaaaa")
        self.assertTrue(p["config/lipsa.json"]["bloc"])
        d = r["documentatie"]
        self.assertEqual(d["cai_pe_stare"], {"da (în commit)": 4, "da": 2, "nu": 3, "necontrolată (commit lipsă)": 1})
        self.assertNotIn("config/vechi.json", [c["cale"] for c in d["cai_lipsa"]])


class TestNumeAmbigue(Baza):
    """Valul 2, § 2.4: un nume scurt care se potrivește cu mai multe fișiere intră în `ambigue`, fără alt cod de ieșire."""

    ruleaza_main = TestComanda.ruleaza_main

    def test_ambigue_fara_cod_de_iesire(self):
        scrie(self.rad, "docs/rezultate/x.json")
        scrie(self.rad, "config/x.json")
        scrie(self.rad, "docs/rezultate/unic.json")
        self.doc(patru="Numele `x.json`, `rezultate/x.json` și `unic.json`.")
        cod, raport, text = self.ruleaza_main()
        self.assertEqual(cod, 0)
        amb = raport["documentatie"]["ambigue"]
        self.assertEqual([(a["cale"], a["potriviri"]) for a in amb], [("x.json", ["config/x.json", "docs/rezultate/x.json"])])
        self.assertEqual(raport["ambigue_total"], 1)
        self.assertIn("x.json | potriviri: config/x.json, docs/rezultate/x.json", text)


class TestLegaturiMdSiLegende(Baza):
    """Valul 2, § 2.5: cheile `legaturi_md` și `legende` ale criticii, în JSON."""

    def test_cheile(self):
        scrie(self.rad, "docs/imagini/a.jpg")
        self.doc(patru="![a](imagini/a.jpg) [b](rezultate/lipsa.csv) [c](#4-viziune) [d](#5-lipsa) [e](https://example.org)")
        d = self.verifica()["documentatie"]
        self.assertEqual([(x["fel"], x["tinta"], x["stare"]) for x in d["legaturi_md"]],
                         [("legătură", "#1-context-și-motivație", "da"), ("imagine", "imagini/a.jpg", "da"),
                          ("legătură", "rezultate/lipsa.csv", "nu"), ("legătură", "#4-viziune", "da"),
                          ("legătură", "#5-lipsa", "ancoră lipsă")])
        self.assertEqual(d["legende"], {"1.1": rand_cu(self.rad, "*Figura 1.1")})


@unittest.skipUnless((ROOT / "config" / "verificare_trimiteri.json").exists(), "fără configurare")
class TestConfigurareaAdevarata(unittest.TestCase):
    """O cale ruptă nu se ascunde cu o excepție: se îndreaptă în text ori primește un loc local, cu motiv; singurele excepții
    sunt cele „după bornă”; cele trei nume din afară rămân; fiecare intrare are motivul ei."""

    def test_exceptiile(self):
        cfg = vt.citeste_config(ROOT / "config" / "verificare_trimiteri.json")
        for grup in ("locale", "externe", "exceptii"):
            for e in cfg[grup]:
                self.assertTrue(e.get("motiv"), e)
        self.assertLessEqual({"byte_tracker.py", "bytetrack.yaml", "robots.txt"}, {e["nume"] for e in cfg["externe"]})
        self.assertLessEqual({e["fel"] for e in cfg["exceptii"]}, {"după bornă"})
        for e in cfg.get("citate_vechi", []):
            self.assertTrue(e.get("motiv") and e.get("loc"), e)
            self.assertRegex(e["trimitere"], r"^§ \d+(?:\.\d+)*$")


@unittest.skipUnless((ROOT / "docs" / "DOCUMENTATIE.md").exists() and shutil.which("git"), "fără documentație ori fără git")
class TestDocumentulAdevaratValul2(unittest.TestCase):
    """Pe documentația adevărată: blocurile îngrădite se citesc, iar cheile noi apar; fără un rezultat anume."""

    def test_cheile_noi(self):
        r = vt.Verificator(ROOT).ruleaza()
        d = r["documentatie"]
        self.assertGreaterEqual(d["blocuri"]["blocuri"], 1)
        for cheie in ("ambigue", "legaturi_md", "legende"):
            self.assertIn(cheie, d)
        self.assertEqual(r["trimiteri_total"], sum(v for k in ("documentatie", "readme") for a, v in
                                                   [*r[k]["numarate"].items(), *r[k]["blocuri"]["numarate"].items()]
                                                   if a != "argumente necontrolate"))


@unittest.skipUnless((ROOT / "docs" / "DOCUMENTATIE.md").exists() and shutil.which("git"), "fără documentație ori fără git")
class TestDocumentulAdevarat(unittest.TestCase):
    """Verificatorul citește documentația adevărată întreagă; testul nu cere ca ea să fie fără trimiteri rupte."""

    def test_citeste_tot(self):
        r = vt.Verificator(ROOT).ruleaza()
        d = r["documentatie"]
        self.assertGreater(d["numarate"]["secțiuni"], 1000)
        self.assertGreater(d["cai_total"], 500)
        self.assertEqual(d["note_nedefinite"], [])
        self.assertIn("readme", r)
        self.assertEqual(r["rupte_total"], sum(r["rupte_pe_fel"].values()))


if __name__ == "__main__":
    unittest.main()
