"""Teste pentru verificatorul de cifre (`romana.verifica_cifre`, TN-11a): fiecare test lucrează pe un document Markdown
mic și pe fișiere CSV/JSON scrise anume, în dosare temporare. La sfârșit, tabelul legăturilor și excepțiile din depozit
sunt citite (doar citite) și verificate pe documentația de acum.

Rulare:  set PYTHONPATH=src && python -m unittest tests.test_verifica_cifre
"""
import contextlib
import io
import json
import re
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from romana import verifica_cifre as vc

EXCEPTII = {
    "acoperire_obligatorie": [str(i) for i in range(1, 12)] + ["Anexa A", "README"],
    "zone_scutite": [{"zona": "12", "motiv": "jurnalul povestește"}],
    "etichete": ["figura", "pagina", "pașii"],
    "reguli": {
        "cifre_externe": {"activa": True},
        "masuratori_locale": {"formula": "din jurnalul local, nepublicat", "zone": ["12"],
                              "motiv_in_afara": "H-14"},
    },
    "exceptii": [],
}

DOC = """# Documentația de probă

## 1. Context

Text fără cifre.

## 4. Măsurători

### 4.1 Rata

Rata medie a fost de {cifra} în ziua de probă.

## 12. Jurnalul

Totul a mers.
"""

SECT = "4.1 Rata"


def rand(rid, cifra, fisier, extragere, agregare="valoare", rotunjire="exact", incipit="Rata medie a fost de",
         sectiune=SECT, document="DOCUMENTATIE.md"):
    return ";".join([rid, "", document, sectiune, incipit, cifra, fisier, extragere, agregare, rotunjire, "", ""])


def scrie(dosar, doc, randuri, fisiere=None, readme="# Proiect\n\nFără cifre aici.\n", exceptii=None):
    r = Path(dosar)
    (r / "docs" / "rezultate").mkdir(parents=True, exist_ok=True)
    (r / "config").mkdir(parents=True, exist_ok=True)
    (r / "docs" / "DOCUMENTATIE.md").write_text(doc, encoding="utf-8")
    if readme is not None:
        (r / "README.md").write_text(readme, encoding="utf-8")
    (r / "docs" / "rezultate" / "legaturi_cifre.csv").write_text(
        "\n".join([";".join(vc.COLOANE)] + list(randuri)) + "\n", encoding="utf-8")
    (r / "config" / "verificare_cifre.json").write_text(json.dumps(exceptii or EXCEPTII, ensure_ascii=False),
                                                        encoding="utf-8")
    for cale, continut in (fisiere or {}).items():
        p = r / cale
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(continut if isinstance(continut, str) else json.dumps(continut), encoding="utf-8")
    return r


class CuDosar(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dosar = self._tmp.name

    def tearDown(self):
        self._tmp.cleanup()

    def verifica_una(self, cifra_text, valoare_json, rotunjire="exact", cifra_tabel=None):
        r = scrie(self.dosar, DOC.format(cifra=cifra_text),
                  [rand("L-0001", cifra_tabel or cifra_text, "docs/rezultate/r.json", "json:v", rotunjire=rotunjire)],
                  {"docs/rezultate/r.json": {"v": valoare_json}})
        return vc.verifica(r)


class TestPotrivire(CuDosar):
    """1. O cifră care se potrivește trece; schimbată cu o unitate pe ultima zecimală, cade."""

    def test_zecimale(self):
        r = self.verifica_una("9,3%", 9.27, "zecimale=1")
        self.assertEqual(r["nepotriviri"], [])
        self.assertEqual(len(r["bune"]), 1)
        r = self.verifica_una("9,4%", 9.27, "zecimale=1")
        self.assertEqual(len(r["nepotriviri"]), 1)
        self.assertEqual(r["cod_iesire"], 1)

    def test_exact(self):
        r = self.verifica_una("1 270", 1270)
        self.assertEqual(r["nepotriviri"], [])
        self.assertEqual(r["cod_iesire"], 0)
        r = self.verifica_una("1 271", 1270)
        self.assertEqual(len(r["nepotriviri"]), 1)

    def test_zecimale_pe_ultima_cifra(self):
        self.assertEqual(self.verifica_una("0,49", 0.4912, "zecimale=2")["nepotriviri"], [])
        self.assertEqual(len(self.verifica_una("0,50", 0.4912, "zecimale=2")["nepotriviri"]), 1)


class TestAproximativ(CuDosar):
    """2. Regula „≈”: egal la precizia ultimei cifre semnificative scrise."""

    def test_cazul_doc_5_C_049(self):
        self.assertFalse(vc.compara_cifra(vc.citeste_o_cifra("≈590"), 597.0, "aprox")[0])
        self.assertTrue(vc.compara_cifra(vc.citeste_o_cifra("≈600"), 597.0, "aprox")[0])

    def test_mii(self):
        self.assertTrue(vc.compara_cifra(vc.citeste_o_cifra("≈1 300"), 1296.0, "aprox")[0])
        self.assertFalse(vc.compara_cifra(vc.citeste_o_cifra("≈1 310"), 1296.0, "aprox")[0])

    def test_in_document(self):
        self.assertEqual(len(self.verifica_una("≈590", 597, "aprox")["nepotriviri"]), 1)
        self.assertEqual(self.verifica_una("≈600", 597, "aprox")["nepotriviri"], [])


class TestIntervalSiMinus(CuDosar):
    """3. Intervalele („1,17–1,26” față de date care dau 1,33 cad) și minusul U+2212 față de „-”."""

    def _interval(self, cifra):
        csv_text = "zi,raport\n26,1.17\n27,1.25\n28,1.33\n"
        r = scrie(self.dosar, DOC.format(cifra=cifra),
                  [rand("L-0001", cifra, "docs/rezultate/f.csv", "csv:*/raport/min-max", "min-max", "interval")],
                  {"docs/rezultate/f.csv": csv_text})
        return vc.verifica(r)

    def test_interval_doc_1_C_101(self):
        r = self._interval("1,17–1,26")
        self.assertEqual(len(r["nepotriviri"]), 1)
        self.assertIn("1.33", r["nepotriviri"][0]["problema"])
        self.assertEqual(self._interval("1,17–1,33")["nepotriviri"], [])

    def test_minus(self):
        c = vc.citeste_o_cifra("−9,3%")
        self.assertAlmostEqual(c.a, -9.3)
        self.assertTrue(c.procent)
        self.assertEqual(c.forma, [])
        c = vc.citeste_o_cifra("-9,3%")
        self.assertAlmostEqual(c.a, -9.3)
        self.assertTrue(any("cratimă" in f for f in c.forma))

    def test_minus_in_document(self):
        self.assertEqual(self.verifica_una("−9,3%", -9.27, "zecimale=1")["nepotriviri"], [])
        self.assertEqual(len(self.verifica_una("−9,3%", 9.27, "zecimale=1")["nepotriviri"]), 1)

    def test_cratima_semnalata_in_document(self):
        r = self.verifica_una("-9,3%", -9.27, "zecimale=1", cifra_tabel="−9,3%")
        self.assertEqual(r["nepotriviri"], [])
        self.assertTrue(any("cratimă" in f["problema"] for f in r["forma"]))


class TestExponent(CuDosar):
    """4. „·10⁻⁸” și „4·10⁻¹⁰” se citesc corect."""

    def test_citire(self):
        self.assertAlmostEqual(vc.citeste_o_cifra("3·10⁻⁸").a, 3e-8, delta=1e-20)
        self.assertAlmostEqual(vc.citeste_o_cifra("4·10⁻¹⁰").a, 4e-10, delta=1e-22)
        self.assertAlmostEqual(vc.citeste_o_cifra("10⁻⁸").a, 1e-8, delta=1e-20)
        self.assertAlmostEqual(vc.citeste_o_cifra("6×10⁸").a, 6e8)

    def test_in_document(self):
        d = vc.incarca_document("DOCUMENTATIE.md", "## 4. A\n\nCu p = 4·10⁻¹⁰ și cu 2,5·10⁻⁸.\n", [])
        self.assertEqual([round(c.a / 1e-10, 6) for c in d.cifre], [4.0, 250.0])
        self.assertEqual(self.verifica_una("4·10⁻¹⁰", 4.2e-10, "aprox")["nepotriviri"], [])
        self.assertEqual(len(self.verifica_una("4·10⁻¹⁰", 4.6e-10, "aprox")["nepotriviri"]), 1)


class TestLipsa(CuDosar):
    """5. Un fișier ori o cheie JSON lipsă dă o eroare numită, nu o excepție."""

    def test_fisier_lipsa(self):
        r = scrie(self.dosar, DOC.format(cifra="12"), [rand("L-0001", "12", "docs/rezultate/nu_e.json", "json:v")])
        rez = vc.verifica(r)
        self.assertEqual(len(rez["lipsa"]), 1)
        self.assertIn("nu_e.json", rez["lipsa"][0]["problema"])
        self.assertEqual(rez["cod_iesire"], 1)

    def test_cheie_lipsa(self):
        r = scrie(self.dosar, DOC.format(cifra="12"), [rand("L-0001", "12", "docs/rezultate/r.json", "json:a.b")],
                  {"docs/rezultate/r.json": {"a": {"c": 12}}})
        rez = vc.verifica(r)
        self.assertEqual(len(rez["lipsa"]), 1)
        self.assertIn("a.b", rez["lipsa"][0]["problema"])

    def test_coloana_si_constanta_lipsa(self):
        r = scrie(self.dosar, DOC.format(cifra="12"),
                  [rand("L-0001", "12", "docs/rezultate/f.csv", "csv:*/nu_e/suma", "suma"),
                   rand("L-0002", "12", "", "const:pachet.mod.NU_E")],
                  {"docs/rezultate/f.csv": "a\n12\n", "src/pachet/mod.py": "ALTA = 12\n"})
        rez = vc.verifica(r)
        self.assertEqual(sorted(x["id"] for x in rez["lipsa"]), ["L-0001", "L-0002"])


class TestFraza(CuDosar):
    """6. O frază mutată cu 50 de rânduri e găsită după primele cuvinte; primele cuvinte schimbate ajung la „fraze negăsite”."""

    def test_mutata(self):
        umplutura = "".join(f"Rând de umplutură, fără numere, al {'a' * (k % 5 + 1)}-lea.\n" for k in range(50))
        doc = DOC.format(cifra="12").replace("Rata medie", umplutura + "\nRata medie")
        self.assertEqual(doc.count("\n") - DOC.count("\n"), 51)
        r = scrie(self.dosar, doc, [rand("L-0001", "12", "docs/rezultate/r.json", "json:v")],
                  {"docs/rezultate/r.json": {"v": 12}})
        rez = vc.verifica(r)
        self.assertEqual(rez["fraze_negasite"], [])
        self.assertEqual(len(rez["bune"]), 1)
        self.assertEqual(rez["fara_legatura"], [])

    def test_primele_cuvinte_schimbate(self):
        doc = DOC.format(cifra="12").replace("Rata medie a fost", "Media ratei a fost")
        r = scrie(self.dosar, doc, [rand("L-0001", "12", "docs/rezultate/r.json", "json:v")],
                  {"docs/rezultate/r.json": {"v": 12}})
        rez = vc.verifica(r)
        self.assertEqual(len(rez["fraze_negasite"]), 1)
        self.assertIn("primele cuvinte", rez["fraze_negasite"][0]["problema"])

    def test_cifra_scoasa_din_fraza(self):
        r = scrie(self.dosar, DOC.format(cifra="13"), [rand("L-0001", "12", "docs/rezultate/r.json", "json:v")],
                  {"docs/rezultate/r.json": {"v": 12}})
        rez = vc.verifica(r)
        self.assertEqual(rez["fraze_negasite"][0]["problema"], "cifra nu mai e în frază")

    def test_titlu_schimbat_avertizeaza(self):
        doc = DOC.format(cifra="12").replace("### 4.1 Rata", "### 4.1 Rata medie, pe zile")
        r = scrie(self.dosar, doc, [rand("L-0001", "12", "docs/rezultate/r.json", "json:v")],
                  {"docs/rezultate/r.json": {"v": 12}})
        rez = vc.verifica(r)
        self.assertEqual(rez["fraze_negasite"], [])
        self.assertTrue(any("titlul" in a["problema"] for a in rez["avertismente"]))


class TestAcoperire(CuDosar):
    """7. O cifră fără legătură în § 4 e raportată; aceeași cifră în § 12 nu e raportată."""

    def test_par_4_si_par_12(self):
        doc = DOC.format(cifra="text").replace("Totul a mers.", "Au trecut 42 de vehicule.")
        rez = vc.verifica(scrie(self.dosar, doc, []))
        self.assertEqual(rez["fara_legatura"], [])
        self.assertEqual(rez["acoperire"]["DOCUMENTATIE.md › 12"]["exceptate"], 1)
        doc = DOC.format(cifra="text").replace("în ziua de probă.", "în ziua de probă. Au trecut 42 de vehicule.")
        rez = vc.verifica(scrie(self.dosar, doc, []))
        self.assertEqual([(x["zona"], x["cifra"]) for x in rez["fara_legatura"]], [("4", "42")])
        self.assertEqual(rez["cod_iesire"], 1)

    def test_ce_nu_e_cifra(self):
        text = ("1. Pasul întâi: pe 26.10.2026, la 09:08:47, în 2026 (§ 4.6, figura 8.2, pagina 6, pașii 5–8), "
                "cu `cod 123`, la https://exemplu.ro/123, commit-ul c4fb3c2, agentul E15, rândul TU-30, "
                "SUMO 1.28, pe 21–22.10 și 2026-11-15, pe calea 1104820827.[^n]\n\n[^n]: Sursa 2025, p. 17.\n")
        d = vc.incarca_document("DOCUMENTATIE.md", "## 4. A\n\n" + text, EXCEPTII["etichete"])
        self.assertEqual([c.text for c in d.cifre], [])

    def test_cifra_externa_cu_nota(self):
        doc = DOC.format(cifra="text").replace("Text fără cifre.", "Orașul pierde 37% din timp în trafic[^t].\n\n"
                                               "[^t]: Un indice public, 2025.")
        rez = vc.verifica(scrie(self.dosar, doc, []))
        self.assertEqual(rez["fara_legatura"], [])
        self.assertEqual(rez["acoperire"]["DOCUMENTATIE.md › 1"]["exceptate"], 1)

    def test_exceptie_declarata(self):
        ex = dict(EXCEPTII, exceptii=[{"id": "X-01", "document": "DOCUMENTATIE.md", "sectiune": SECT,
                                       "cifra": "21 382", "motiv": "H-8"},
                                      {"id": "X-02", "document": "DOCUMENTATIE.md", "sectiune": SECT,
                                       "cifra": "999", "motiv": "veche"}])
        rez = vc.verifica(scrie(self.dosar, DOC.format(cifra="21 382"), [], exceptii=ex))
        self.assertEqual(rez["fara_legatura"], [])
        self.assertEqual([a["id"] for a in rez["avertismente"]], ["X-02"])

    def test_masuratoare_locala_in_afara_jurnalului(self):
        doc = DOC.format(cifra="17, din jurnalul local, nepublicat,")
        rez = vc.verifica(scrie(self.dosar, doc, []))
        self.assertEqual(len(rez["fara_legatura"]), 1)
        self.assertEqual(rez["fara_legatura"][0]["nota"], "H-14")

    def test_punct_la_mii(self):
        d = vc.incarca_document("DOCUMENTATIE.md", "## 4. A\n\nDin ≈16.000 de fragmente.\n", [])
        self.assertEqual([c.a for c in d.cifre], [16000.0])
        self.assertEqual(d.forma[0]["problema"], "punct la mii (forma veche)")


PERECHI_CSV = ("model,scenariu,seed,pierdere_h\n"
               "B,S1,1,100\nA,S1,1,90\nB,S1,2,200\nA,S1,2,220\n"
               "B,S2,1,50\nA,S2,1,40\nB,S2,2,50\nA,S2,2,45\n")


class TestPerechi(CuDosar):
    """8. rel_pe_perechi, mm și tot dau, pe același fișier mic, trei valori diferite, cunoscute dinainte."""

    def test_trei_valori(self):
        df = pd.read_csv(io.StringIO(PERECHI_CSV))
        rel = vc.agregare_pe_perechi(df, "pierdere_h", "A", "B", "rel_pe_perechi")
        mm = vc.agregare_pe_perechi(df, "pierdere_h", "A", "B", "mm")
        tot = vc.agregare_pe_perechi(df, "pierdere_h", "A", "B", "tot")
        self.assertAlmostEqual(rel, -7.5)                          # media lui −10, +10, −20, −10
        self.assertAlmostEqual(mm, (155 / 150 - 1 + 42.5 / 50 - 1) / 2 * 100)   # +3,33 și −15 → −5,83
        self.assertAlmostEqual(tot, -1.25)                         # 395 față de 400
        self.assertEqual(len({round(rel, 6), round(mm, 6), round(tot, 6)}), 3)

    def test_in_tabel(self):
        doc = DOC.format(cifra="−7,5%, −5,83% ori −1,25%")
        randuri = [rand("L-0001", "−7,5%", "docs/rezultate/p.csv", "csv:*/pierdere_h:A:B/rel_pe_perechi",
                        "rel_pe_perechi", "zecimale=1"),
                   rand("L-0002", "−5,83%", "docs/rezultate/p.csv", "csv:*/pierdere_h:A:B/mm", "mm", "zecimale=2"),
                   rand("L-0003", "−1,25%", "docs/rezultate/p.csv", "csv:seed=1..2/pierdere_h:A:B/tot", "tot",
                        "zecimale=2")]
        rez = vc.verifica(scrie(self.dosar, doc, randuri, {"docs/rezultate/p.csv": PERECHI_CSV}))
        self.assertEqual((rez["nepotriviri"], rez["lipsa"], rez["randuri_nevalide"]), ([], [], []))
        self.assertEqual(len(rez["bune"]), 3)
        self.assertEqual(rez["cod_iesire"], 0)


class TestWilcoxon(unittest.TestCase):
    """9. wilcoxon_nz dă aceeași valoare ca funcția din decizie.py, pe un set cu perechi egale."""

    def test_cu_perechi_egale(self):
        from romana.control.analiza import compare
        from romana.control.decizie import compara

        a = [10, 12, 9, 15, 14, 11, 13, 10, 20, 18]
        b = [10, 12, 9, 13, 15, 9, 10, 8, 16, 15]           # trei perechi egale
        df = pd.DataFrame([("A", "S", i, x) for i, x in enumerate(a)] + [("B", "S", i, x) for i, x in enumerate(b)],
                          columns=["model", "scenariu", "seed", "pierdere_h"])
        p = vc.agregare_pe_perechi(df, "pierdere_h", "A", "B", "wilcoxon_nz")
        sa, sb, _ = vc.perechi(df, "pierdere_h", "A", "B")
        self.assertEqual(p, compara(sa, sb)["p_wilcoxon"])
        self.assertEqual(p, compare(sa, sb)["p_wilcoxon"])
        self.assertEqual(int((sa != sb).sum()), 7)


class TestNumarulTestelor(CuDosar):
    """10. test: numără testele unui dosar de probă cu unittest.TestLoader."""

    PROBA = ("import unittest\n\n\nclass X(unittest.TestCase):\n    def test_a(self):\n        pass\n\n"
             "    def test_b(self):\n        pass\n\n    def ajutor(self):\n        pass\n\n\n"
             "class Y(unittest.TestCase):\n    def test_c(self):\n        pass\n")

    def test_dosar_de_proba(self):
        r = scrie(self.dosar, DOC.format(cifra="4 teste"),
                  [rand("L-0001", "4", "", "test:proba_teste", "numar")],
                  {"proba_teste/test_unu.py": self.PROBA,
                   "proba_teste/test_doi.py": "import unittest\n\n\nclass Z(unittest.TestCase):\n"
                                              "    def test_d(self):\n        pass\n",
                   "proba_teste/ajutor.py": "X = 1\n"})
        self.assertEqual(vc.numara_teste(r, "proba_teste"), 4)
        self.assertEqual(vc.numara_teste(r, "proba_teste/test_unu.py"), 3)
        rez = vc.verifica(r)
        self.assertEqual((rez["nepotriviri"], rez["lipsa"]), ([], []))
        self.assertEqual(len(rez["bune"]), 1)

    def test_modul_care_nu_se_incarca(self):
        r = scrie(self.dosar, DOC.format(cifra="1"), [],
                  {"proba_rea/test_rau.py": "import modul_care_nu_exista_nicaieri\n"})
        with self.assertRaises(vc.Lipsa):
            vc.numara_teste(r, "proba_rea")


class TestCodulDeIesire(CuDosar):
    """11. Codul de ieșire: 0 pe documentul curat, 1 pe documentul cu o nepotrivire, 2 fără document."""

    def _main(self, r, *extra):
        iesire = io.StringIO()
        with contextlib.redirect_stdout(iesire), contextlib.redirect_stderr(io.StringIO()):
            cod = vc.main(["--radacina", str(r), "--json", "raport/v.json", *extra])
        return cod, iesire.getvalue()

    def test_curat_si_cu_nepotrivire(self):
        r = scrie(self.dosar, DOC.format(cifra="9,3%"),
                  [rand("L-0001", "9,3%", "docs/rezultate/r.json", "json:v", rotunjire="zecimale=1")],
                  {"docs/rezultate/r.json": {"v": 9.27}})
        cod, text = self._main(r)
        self.assertEqual(cod, 0, text)
        raport = json.loads((r / "raport" / "v.json").read_text(encoding="utf-8"))
        self.assertEqual(raport["cod_iesire"], 0)
        self.assertNotIn(str(r), (r / "raport" / "v.json").read_text(encoding="utf-8"))
        (r / "docs" / "rezultate" / "r.json").write_text(json.dumps({"v": 9.41}), encoding="utf-8")
        cod, text = self._main(r)
        self.assertEqual(cod, 1)
        self.assertIn("Nepotriviri: 1", text)

    def test_fara_document(self):
        r = scrie(self.dosar, DOC.format(cifra="1"), [])
        (r / "docs" / "DOCUMENTATIE.md").unlink()
        self.assertEqual(self._main(r)[0], 2)

    def test_antet_gresit(self):
        r = scrie(self.dosar, DOC.format(cifra="1"), [])
        (r / "docs" / "rezultate" / "legaturi_cifre.csv").write_text("id;cifra\n", encoding="utf-8")
        self.assertEqual(self._main(r)[0], 2)

    def test_rand_nevalid(self):
        r = scrie(self.dosar, DOC.format(cifra="12"),
                  [rand("L-1", "12", "docs/rezultate/r.json", "json:v"),
                   rand("L-0002", "12", "docs/rezultate/r.json", "json:v", rotunjire="cam asa")],
                  {"docs/rezultate/r.json": {"v": 12}})
        rez = vc.verifica(r)
        self.assertEqual(sorted(x["id"] for x in rez["randuri_nevalide"]), ["L-0002", "L-1"])
        self.assertEqual(rez["cod_iesire"], 1)


class TestCalcSiConst(CuDosar):
    """calc: pe alte rânduri și const: citit din sursă, fără import."""

    def test_calc_si_const(self):
        doc = DOC.format(cifra="98,8%, adică 19 926 din 20 163, cu pragul 3,5")
        randuri = [rand("L-0001", "19 926", "docs/rezultate/f.json", "json:m.cu"),
                   rand("L-0002", "20 163", "docs/rezultate/f.json", "json:m.toate"),
                   rand("L-0003", "98,8%", "", "calc:L-0001/L-0002*100", rotunjire="zecimale=1"),
                   rand("L-0004", "3,5", "", "const:pachet.mod.PRAG")]
        rez = vc.verifica(scrie(self.dosar, doc, randuri,
                                {"docs/rezultate/f.json": {"m": {"cu": 19926, "toate": 20163}},
                                 "src/pachet/mod.py": "import nu_se_importa\nPRAG = 3.5   # cadre/s\n"}))
        self.assertEqual((rez["nepotriviri"], rez["lipsa"], rez["randuri_nevalide"]), ([], [], []))
        self.assertEqual(len(rez["bune"]), 4)
        self.assertEqual(rez["fara_legatura"], [])


class TestCifraIntreaga(CuDosar):
    """Un rând se leagă doar de o cifră întreagă din text, nu de o bucată din ea (fără semn, fără „≈”, fără mie, un capăt
    de interval); „zecimale=N” cere N zecimale scrise; „aprox” fără „≈” nu iartă zerourile de la capăt; căile, relative."""

    TEXT = "de la 20 579 la 21 382, cu −7,0%, cu ≈336 și cu 1,17–1,33"

    def _una(self, cifra, valoare, rotunjire="exact"):
        r = scrie(self.dosar, DOC.format(cifra=self.TEXT),
                  [rand("L-0001", cifra, "docs/rezultate/r.json", "json:v", rotunjire=rotunjire)],
                  {"docs/rezultate/r.json": {"v": valoare}})
        return vc.verifica(r)

    def test_bucatile_nu_se_leaga(self):
        for cifra, valoare in (("579", 579), ("7,0%", 7.0), ("336", 336), ("1,17", 1.17)):
            rez = self._una(cifra, valoare)
            self.assertEqual(rez["bune"], [], cifra)
            self.assertEqual(len(rez["fraze_negasite"]), 1, cifra)
            self.assertIn("nu e întreagă", rez["fraze_negasite"][0]["problema"])
            self.assertEqual(rez["cod_iesire"], 1)

    def test_cifrele_intregi_se_leaga(self):
        for cifra, valoare, rot in (("20 579", 20579, "exact"), ("−7,0%", -7.01, "zecimale=1"),
                                    ("≈336", 336.07, "aprox")):
            rez = self._una(cifra, valoare, rot)
            self.assertEqual((len(rez["bune"]), rez["fraze_negasite"], rez["nepotriviri"]), (1, [], []), cifra)

    def test_zecimale_cer_forma_scrisa(self):
        c = vc.citeste_o_cifra("98,8%")
        self.assertFalse(vc.compara_cifra(c, 98.4, "zecimale=0")[0])
        self.assertTrue(vc.compara_cifra(c, 98.82, "zecimale=1")[0])
        self.assertFalse(vc.compara_cifra(c, 98.82, "zecimale=2")[0])

    def test_aprox_fara_tilda(self):
        self.assertFalse(vc.compara_cifra(vc.citeste_o_cifra("600"), 597.0, "aprox")[0])
        self.assertTrue(vc.compara_cifra(vc.citeste_o_cifra("≈600"), 597.0, "aprox")[0])
        self.assertTrue(vc.compara_cifra(vc.citeste_o_cifra("4·10⁻¹⁰"), 4.2e-10, "aprox")[0])

    def test_punct_la_mii_cu_tilda(self):
        c = vc.citeste_o_cifra("≈1.024")
        self.assertEqual((c.a, c.aprox), (1024.0, True))
        self.assertIn("punct la mii (forma veche)", c.forma)
        d = vc.incarca_document("DOCUMENTATIE.md", "## 7. A\n\n| Tranziții | ≈1.024 |\n", [])
        self.assertEqual([(x.text, x.a, x.aprox) for x in d.cifre], [("≈1.024", 1024.0, True)])

    def test_cantitate_cat_un_an(self):
        d = vc.incarca_document("DOCUMENTATIE.md", "## 7. A\n\nCu 2000 de pași, pe un ecran de 1920 px, în 2026.\n", [])
        self.assertEqual([x.a for x in d.cifre], [2000.0, 1920.0])

    def test_cai_doar_relative(self):
        r = scrie(self.dosar, DOC.format(cifra="12"),
                  [rand("L-0001", "12", "/r.json", "json:v"),
                   rand("L-0002", "12", "../r.json", "json:v"),
                   rand("L-0003", "12", "", "test:/teste", "numar")])
        rez = vc.verifica(r)
        self.assertEqual(sorted(x["id"] for x in rez["randuri_nevalide"]), ["L-0001", "L-0002", "L-0003"])
        self.assertTrue(all("relativă" in x["problema"] for x in rez["randuri_nevalide"]))


class TestDurateCompuse(CuDosar):
    """Valul 2a, 3.1: o durată compusă e o singură cifră, în secunde; „aprox” judecă după ultima unitate scrisă."""

    def test_citire(self):
        for text, secunde, pas in (("1 h 20 min 52 s", 4852, 1), ("52 min 33 s", 3153, 1), ("3 h 23 min", 12180, 60),
                                   ("8 min 47 s", 527, 1)):
            c = vc.citeste_o_cifra(text)
            self.assertEqual((c.a, c.pas_a, c.pas_semnificativ_a, c.aprox, c.forma), (secunde, pas, pas, False, []), text)
        c = vc.citeste_o_cifra("≈6 h 40 min")
        self.assertEqual((c.a, c.aprox, c.pas_a), (24000, True, 60))

    def test_in_document(self):
        d = vc.incarca_document("DOCUMENTATIE.md", "## 4. A\n\nAu ținut 1 h 20 min 52 s; cea mai lungă, 52 min 33 s, iar "
                                "SUMO a mers 3 h 23 min, cu 942 de citiri.\n", [])
        self.assertEqual([(c.text, c.a) for c in d.cifre],
                         [("1 h 20 min 52 s", 4852), ("52 min 33 s", 3153), ("3 h 23 min", 12180), ("942", 942)])

    def test_nu_e_durata_compusa(self):
        d = vc.incarca_document("DOCUMENTATIE.md", "## 4. A\n\nDupă 52 s 3 min, apoi 20 min și 5 minute.\n", [])
        self.assertEqual([c.a for c in d.cifre], [52, 3, 20, 5])

    def test_in_tabel(self):
        self.assertEqual(len(self.verifica_una("8 min 47 s", 527)["bune"]), 1)
        self.assertEqual(len(self.verifica_una("8 min 47 s", 528)["nepotriviri"]), 1)
        rez = self.verifica_una("8 min 47 s", 47, cifra_tabel="47 s")
        self.assertEqual(rez["bune"], [])
        self.assertIn("nu e întreagă", rez["fraze_negasite"][0]["problema"])

    def test_aprox_dupa_ultima_unitate(self):
        c = vc.citeste_o_cifra("3 h 23 min")
        self.assertTrue(vc.compara_cifra(c, 12180 + 29, "aprox")[0])
        self.assertFalse(vc.compara_cifra(c, 12180 + 31, "aprox")[0])
        self.assertTrue(vc.compara_cifra(c, 12180, "exact")[0])
        self.assertFalse(vc.compara_cifra(c, 12181, "exact")[0])
        self.assertFalse(vc.compara_cifra(vc.citeste_o_cifra("8 min 47 s"), 527.6, "aprox")[0])

    def test_nu_sunt_durate(self):
        """Verificarea valului 2a: grupa de mii a unui număr („1 234 h”) și capătul unui interval („1–2 h”) nu încep o
        durată compusă; orele de ceas și intervalele de ore rămân cum erau."""
        for fraza, cifre in (("De la 1 234 h 5 min.", [1234, 5]), ("Fereastra 1–2 h 30 min.", [(1, 2), 30]),
                             ("La 08:10 și 08:10:40, apoi 2 h.", [2]), ("Pe ore, 07–19.", [(7, 19)])):
            d = vc.incarca_document("DOCUMENTATIE.md", "## 4. A\n\n" + fraza + "\n", [])
            self.assertEqual([(c.a, c.b) if c.b is not None else c.a for c in d.cifre], cifre, fraza)

    def test_duratele_documentului(self):
        d = vc.incarca_document("DOCUMENTATIE.md", (vc.RADACINA / vc.DOC_IMPLICIT).read_text(encoding="utf-8"), [])
        durate = {c.text: c.a for c in d.cifre if re.search(r"\d\s?(?:h|min)(?!\w)", c.text)}
        for text, secunde in (("1 h 20 min 52 s", 4852), ("52 min 33 s", 3153), ("3 h 23 min", 12180),
                              ("8 min 47 s", 527)):
            self.assertEqual(durate.get(text), secunde, text)


class TestMargini(CuDosar):
    """Valul 2a, 3.2: „cel_mult” (fișier ≤ text), „cel_putin” (≥), „sub” (<) și „peste” (>)."""

    def test_reguli(self):
        for cifra, regula, bune, rele in (("597", "cel_mult", (597, 590), (597.5, 598)),
                                          ("28", "cel_putin", (28, 30), (27.9,)),
                                          ("0,05", "sub", (0.049,), (0.05, 0.051)),
                                          ("90%", "peste", (90.1,), (90, 89))):
            for v in bune:
                self.assertTrue(vc.compara_cifra(vc.citeste_o_cifra(cifra), v, regula)[0], (cifra, regula, v))
            for v in rele:
                self.assertFalse(vc.compara_cifra(vc.citeste_o_cifra(cifra), v, regula)[0], (cifra, regula, v))

    def test_durata_cu_margine(self):
        c = vc.citeste_o_cifra("1 h 20 min 52 s")
        self.assertTrue(vc.compara_cifra(c, 4852, "cel_mult")[0])
        self.assertFalse(vc.compara_cifra(c, 4853, "cel_mult")[0])

    def test_interval_nu_are_margine(self):
        trece, de_ce = vc.compara_cifra(vc.citeste_o_cifra("1,17–1,33"), (1.2, 1.3), "cel_mult")
        self.assertFalse(trece)
        self.assertIn("o singură valoare", de_ce)

    def test_min_max_din_fisier(self):
        """Verificarea valului 2a: „cel mult 2,9%” e maximul unei serii, „cel puțin 115 s” e minimul ei. Perechea din
        fișier (min-max) se judecă pe fiecare valoare: capătul de sus la „cel_mult” și „sub”, cel de jos la celelalte."""
        for cifra, pereche, regula, trece in (("2,9%", (0.0, 2.9), "cel_mult", True), ("2,9%", (0.0, 3.0), "cel_mult", False),
                                              ("3", (0.0, 2.9), "sub", True), ("2,9", (0.0, 2.9), "sub", False),
                                              ("115", (124.9, 130.2), "cel_putin", True),
                                              ("125", (124.9, 130.2), "cel_putin", False),
                                              ("124", (124.9, 130.2), "peste", True), ("124,9", (124.9, 130.2), "peste", False)):
            rez, de_ce = vc.compara_cifra(vc.citeste_o_cifra(cifra), pereche, regula)
            self.assertEqual(rez, trece, (cifra, pereche, regula, de_ce))
            if not trece:
                self.assertIn("min-max", de_ce)

    def test_min_max_pe_fisiere_adevarate(self):
        """Pe fișierele publicate: § 4.6, „Pozițiile identice ajung la cel mult 2,9%” (29.10, maximul pe minute din
        `veghe_reluare.csv`), și § 6.5, „ciclul are cel puțin 115 s” (percentila 10 a fiecărei zile din 2–6.11)."""
        rand_ = {"fisier": "docs/rezultate/veghe_reluare.csv", "agregare": "min-max"}
        v = vc._csv(vc.RADACINA, rand_, "zi=2026-10-29/identice_pct/min-max")
        self.assertTrue(vc.compara_cifra(vc.citeste_o_cifra("2,9%"), v, "cel_mult")[0])
        self.assertFalse(vc.compara_cifra(vc.citeste_o_cifra("2,8%"), v, "cel_mult")[0])
        rand_ = {"fisier": "docs/rezultate/program_real_verdict_2026-11-0[2-6]*.json", "agregare": "min-max"}
        v = vc._agrega(vc._json(vc.RADACINA, rand_, "zile.*.p10"), "min-max")
        self.assertTrue(vc.compara_cifra(vc.citeste_o_cifra("115"), v, "cel_putin")[0])
        self.assertFalse(vc.compara_cifra(vc.citeste_o_cifra("125"), v, "cel_putin")[0])

    def test_in_tabel(self):
        self.assertEqual(len(self.verifica_una("597", 590, "cel_mult")["bune"]), 1)
        rez = self.verifica_una("597", 600, "cel_mult")
        self.assertEqual(len(rez["nepotriviri"]), 1)
        self.assertIn("cel mult", rez["nepotriviri"][0]["problema"])
        rez = self.verifica_una("597", 590, "cel mult")
        self.assertEqual([x["id"] for x in rez["randuri_nevalide"]], ["L-0001"])


CSV_NUME = ("model,scenariu,seed,pierdere_h\n"
            "FIX,zi_linistit,1,100\nplan 12/14/12,zi_linistit,1,90\nA,zi_linistit,1,80\n"
            "FIX,zi_pranz,1,200\nplan 12/14/12,zi_pranz,1,190\nA,zi_pranz,1,210\n"
            "FIX,zi_varf,1,400\nplan 12/14/12,zi_varf,1,300\nA,zi_varf,1,500\n")
PROGRAM = "P=lejer:A,moderat:FIX,greu:plan 12/14/12"


class TestNumeCompuse(CuDosar):
    """Valul 2a, 3.3: în extragerea pe perechi, un nume între paranteze drepte se ia întocmai (cu „/”, „,”, „=”, „:” ori
    spații); un program pe benzi („NUME=bandă:strategie,…”) se alcătuiește cu `analiza.add_program`."""

    def _v(self, spec, agregare="rel_pe_perechi"):
        r = scrie(self.dosar, DOC.format(cifra="1"), [], {"docs/rezultate/n.csv": CSV_NUME})
        return vc._csv(r, {"fisier": "docs/rezultate/n.csv", "agregare": agregare}, spec)

    def test_nume_cu_slash_si_spatiu(self):
        self.assertAlmostEqual(self._v("*/pierdere_h:[plan 12/14/12]:FIX/rel_pe_perechi"), (-10 - 5 - 25) / 3)
        with self.assertRaises(vc.Nevalid):
            self._v("*/pierdere_h:plan 12/14/12:FIX/rel_pe_perechi")

    def test_program_si_benzile(self):
        # benzile implicite: liniștit → lejer (A), prânz → moderat (FIX), vârf → greu (plan 12/14/12)
        self.assertAlmostEqual(self._v(f"*/pierdere_h:[{PROGRAM}]:FIX/rel_pe_perechi"), (-20 + 0 - 25) / 3)
        self.assertAlmostEqual(self._v(f"*/pierdere_h:[{PROGRAM}]:FIX/mm", "mm"), (-20 + 0 - 25) / 3)
        # benzile date: și prânzul e lejer
        self.assertAlmostEqual(self._v(f"*/pierdere_h:[{PROGRAM}]:FIX:[lejer=*linistit*,*pranz*;greu]/rel_pe_perechi"),
                               (-20 + 5 - 25) / 3)
        with self.assertRaises(vc.Lipsa):
            self._v("*/pierdere_h:[Q=lejer:NU_E,moderat:A,greu:A]:FIX/rel_pe_perechi")
        with self.assertRaises(vc.Lipsa):
            self._v(f"*/pierdere_h:[{PROGRAM}]:FIX:[din:docs/rezultate/nu_e.json]/rel_pe_perechi")
        with self.assertRaises(vc.Nevalid):
            self._v(f"*/pierdere_h:[{PROGRAM}]:FIX:[din:../nu_e.json]/rel_pe_perechi")

    def test_prin_tabel(self):
        extragere = f'"csv:*/pierdere_h:[{PROGRAM}]:FIX:[lejer=*linistit*,*pranz*;greu]/rel_pe_perechi"'
        r = scrie(self.dosar, DOC.format(cifra="−13,3%"),
                  [rand("L-0001", "−13,3%", "docs/rezultate/n.csv", extragere, "rel_pe_perechi", "zecimale=1")],
                  {"docs/rezultate/n.csv": CSV_NUME})
        rez = vc.verifica(r)
        self.assertEqual((rez["nepotriviri"], rez["lipsa"], rez["randuri_nevalide"]), ([], [], []))
        self.assertEqual(len(rez["bune"]), 1)


class TestProgrameAdevarate(unittest.TestCase):
    """3.3, pe numele adevărate din `docs/rezultate`: programul realist din Anexa B.8 și decizia din 28.10, cu benzile ei."""

    REALIST = "REALIST=lejer:ppo_romana,moderat:ppo_romana_zn3,greu:ppo_romana_zn3"
    TOD = "TOD_DEBIT=lejer:PLAN_16_10_12,moderat:PLAN_16_10_12,greu:PLAN_12_14_12"
    DECIZIE = "docs/rezultate/decizie_2026-10-28.json"

    def _v(self, fisier, spec, agregare):
        return vc._csv(vc.RADACINA, {"fisier": fisier, "agregare": agregare}, spec)

    def test_programul_realist(self):
        from romana.control.analiza import BENZI_IMPLICITE, add_program, compare, load_results, parse_bands, \
            parse_program, pivot

        f = "docs/rezultate/calibrat_indisciplinat.csv"
        p = pivot(load_results([vc.RADACINA / f]))
        nume, comp = parse_program(self.REALIST)
        p = add_program(p, nume, comp, parse_bands(BENZI_IMPLICITE))
        v = self._v(f, f"*/pierdere_h:[{self.REALIST}]:FIX/rel_pe_perechi", "rel_pe_perechi")
        self.assertEqual(v, compare(p["REALIST"], p["FIX"])["diferenta_medie_pct"])
        self.assertEqual(round(v, 1), -6.2)
        self.assertEqual(round(self._v(f, f"*/pierdere_h:[{self.REALIST}]:ACTUATED/rel_pe_perechi", "rel_pe_perechi"),
                               1), -11.7)

    def test_decizia_cu_benzile_ei(self):
        d = json.loads((vc.RADACINA / self.DECIZIE).read_text(encoding="utf-8"))
        cu = f"*/pierdere_h:[{self.TOD}]:PLAN_12_14_12:[din:{self.DECIZIE}]/wilcoxon_nz"
        fara = f"*/pierdere_h:[{self.TOD}]:PLAN_12_14_12/wilcoxon_nz"
        self.assertEqual(self._v("docs/rezultate/test_28_*.csv", cu, "wilcoxon_nz"), d["primii_doi"]["p_wilcoxon"])
        self.assertNotAlmostEqual(self._v("docs/rezultate/test_28_*.csv", fara, "wilcoxon_nz"),
                                  d["primii_doi"]["p_wilcoxon"], places=3)


class TestCheiCuPunct(CuDosar):
    """Valul 2a, 3.4: o cheie JSON cu punct în nume se scrie între paranteze drepte: `json:a.[b.c].d`."""

    def _r(self):
        return scrie(self.dosar, DOC.format(cifra="60"), [],
                     {"docs/rezultate/o.json": {"opt": {"a.b.c": 60, "a": {"b": {"c": 5}}}}})

    def test_scapare(self):
        r = self._r()
        rand_ = {"fisier": "docs/rezultate/o.json", "agregare": "valoare"}
        self.assertEqual(vc._json(r, rand_, "opt.[a.b.c]"), [60])
        self.assertEqual(vc._json(r, rand_, "opt.a.b.c"), [5])
        with self.assertRaises(vc.Lipsa):
            vc._json(r, rand_, "opt.[a.b.x]")
        with self.assertRaises(vc.Nevalid):
            vc._json(r, rand_, "opt.[a.b.c")

    def test_in_tabel(self):
        for extragere, bune in (("json:opt.[a.b.c]", 1), ("json:opt.a.b.c", 0)):
            r = self._r()
            (r / "docs" / "rezultate" / "legaturi_cifre.csv").write_text(
                "\n".join([";".join(vc.COLOANE), rand("L-0001", "60", "docs/rezultate/o.json", extragere)]) + "\n",
                encoding="utf-8")
            rez = vc.verifica(r)
            self.assertEqual((len(rez["bune"]), len(rez["nepotriviri"])), (bune, 1 - bune), extragere)

    def test_cheia_adevarata(self):
        rand_ = {"fisier": "config/demand_v2.json", "agregare": "valoare"}
        self.assertEqual(vc._json(vc.RADACINA, rand_, "optiuni_sumo.[pedestrian.striping.jamtime.crossing]"), [5])
        with self.assertRaises(vc.Lipsa):
            vc._json(vc.RADACINA, rand_, "optiuni_sumo.pedestrian.striping.jamtime")


class TestListeDeZile(unittest.TestCase):
    """Valul 2a, 3.5: zilele scrise ca listă („2, 3, 4 și 5.11”) sunt date, nu cifre."""

    def test_sunt_date(self):
        d = vc.incarca_document("DOCUMENTATIE.md", "## 4. A\n\nPe 2, 3, 4 și 5.11, din 21, 22 și 25–29.10 și din 1 și "
                                "2.11.2026: 7 mașini.\n", [])
        self.assertEqual([c.a for c in d.cifre], [7])
        self.assertEqual(d.exclus.get("dată (listă de zile)"), 3)

    def test_nu_pornesc_din_ora_ori_din_data_iso(self):
        """Verificarea valului 2a: „08:10, 12 și 15.11” nu lasă „08” drept cifră; o dată ISO nu e început de listă."""
        d = vc.incarca_document("DOCUMENTATIE.md", "## 4. A\n\nLa 08:10, 12 și 15.11 a mers; fișierul 2026-10-28 și "
                                "29.10; 3 mașini.\n", [])
        self.assertEqual([c.a for c in d.cifre], [3])
        self.assertEqual(d.exclus.get("oră"), 1)
        self.assertEqual(d.exclus.get("dată (listă de zile)"), 1)

    def test_nu_sunt_date(self):
        d = vc.incarca_document("DOCUMENTATIE.md", "## 4. A\n\nCu 3, 4 și 5 mașini; raportul 2 și 3.14; versiunea 3, "
                                "19.11.2007.\n", ["versiunea"])
        self.assertEqual([c.a for c in d.cifre], [3, 4, 5, 2])
        self.assertNotIn("dată (listă de zile)", d.exclus)


class TestPosibilRupte(CuDosar):
    """Valul 2a, 3.6: o grupă de cifre la capăt de rând urmată de trei cifre la început de rând nu se unește: intră în
    lista `posibil_rupte`, fără să schimbe codul de ieșire."""

    def test_lista(self):
        d = vc.incarca_document("DOCUMENTATIE.md", "## 4. A\n\nAu trecut 20\n579 de pietoni, apoi 31\n12 biciclete, "
                                "20 579 de mașini, în 2026\n123 de ore.\n", [])
        self.assertEqual([c.a for c in d.cifre], [20, 579, 31, 12, 20579, 123])
        self.assertEqual([(x["rand"], x["text"]) for x in d.posibil_rupte], [(3, "20 | 579")])

    def test_in_citat_si_in_lista(self):
        """Verificarea valului 2a: un număr rupt într-un citat („> ”) ori în continuarea unui element de listă intră și
        el în listă; numerele adevărate ale documentației (86 691 h, 28 461 h, 1 967 s), rupte așa, sunt prinse."""
        text = ("## 4. A\n\n> Au fost 86\n> 691 h la marginea de jos.\n\n- Pierderea a fost de 28\n  461 h în geamăn.\n\n"
                "Pauzele au avut 1\n967 s în total.\n")
        d = vc.incarca_document("DOCUMENTATIE.md", text, [])
        self.assertEqual([x["text"] for x in d.posibil_rupte], ["86 | 691", "28 | 461", "1 | 967"])
        d = vc.incarca_document("DOCUMENTATIE.md", "## 4. A\n\n> Au fost 86 691 h.\n> 120 de ore, apoi 2,5\n> 579.\n", [])
        self.assertEqual(d.posibil_rupte, [])

    def test_nu_schimba_codul(self):
        doc = DOC.format(cifra="text").replace("Totul a mers.", "Au trecut 20\n579 de pietoni.")
        rez = vc.verifica(scrie(self.dosar, doc, []))
        self.assertEqual(rez["cod_iesire"], 0)
        self.assertEqual([(x["document"], x["text"]) for x in rez["posibil_rupte"]], [("DOCUMENTATIE.md", "20 | 579")])


class TestNumarulDeRanduri(CuDosar):
    """Valul 2a, 3.7: bucata goală de după ultimul rând nou nu se numără."""

    def test_fara_bucata_goala(self):
        for doc, readme in ((DOC.format(cifra="12"), "# P\n\nUn rând.\n"),
                            (DOC.format(cifra="12").rstrip("\n"), "# P\n\nUn rând.")):
            rez = vc.verifica(scrie(self.dosar, doc, [], readme=readme))
            self.assertEqual(rez["documente"]["DOCUMENTATIE.md"]["randuri"], DOC.count("\n"))
            self.assertEqual(rez["documente"]["README.md"]["randuri"], 3)


class TestMaiMulteTabele(CuDosar):
    """Valul 2a, 3.8: `--legaturi` primește mai multe fișiere ori un tipar; un id repetat între fișiere e rând nevalid."""

    def _doi(self, randuri2):
        doc = DOC.format(cifra="98,8%, adică 19 926 din 20 163")
        r = scrie(self.dosar, doc, [rand("L-0001", "19 926", "docs/rezultate/f.json", "json:m.cu"),
                                    rand("L-0002", "20 163", "docs/rezultate/f.json", "json:m.toate")],
                  {"docs/rezultate/f.json": {"m": {"cu": 19926, "toate": 20163}}})
        (r / "docs" / "rezultate" / "legaturi_04.csv").write_text(
            "\n".join([";".join(vc.COLOANE)] + randuri2) + "\n", encoding="utf-8")
        return r

    def _main(self, r, *extra):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return vc.main(["--radacina", str(r), "--json", "raport/v.json", *extra])

    def test_doua_fisiere_si_tipar(self):
        r = self._doi([rand("L-0003", "98,8%", "", "calc:L-0001/L-0002*100", rotunjire="zecimale=1")])
        for legaturi in (["docs/rezultate/legaturi_cifre.csv", "docs/rezultate/legaturi_04.csv"],
                         ["docs/rezultate/legaturi_*.csv"]):
            rez = vc.verifica(r, legaturi=legaturi)
            self.assertEqual((rez["randuri_nevalide"], rez["nepotriviri"], rez["lipsa"]), ([], [], []), legaturi)
            self.assertEqual((rez["legaturi"]["randuri"], rez["legaturi"]["bune"], rez["cod_iesire"]), (3, 3, 0))
            self.assertEqual(sorted(rez["legaturi"]["fisiere"]),
                             ["docs/rezultate/legaturi_04.csv", "docs/rezultate/legaturi_cifre.csv"])
        self.assertEqual(self._main(r, "--legaturi", "docs/rezultate/legaturi_cifre.csv",
                                    "docs/rezultate/legaturi_04.csv"), 0)
        self.assertEqual(self._main(r, "--legaturi", "docs/rezultate/legaturi_*.csv"), 0)
        self.assertEqual(self._main(r, "--legaturi", "docs/rezultate/nu_e_*.csv"), 2)
        self.assertEqual(self._main(r), 1)          # implicit, doar primul fișier: 98,8% rămâne fără legătură

    def test_id_dublat_intre_fisiere(self):
        r = self._doi([rand("L-0002", "20 163", "docs/rezultate/f.json", "json:m.toate")])
        rez = vc.verifica(r, legaturi=["docs/rezultate/legaturi_cifre.csv", "docs/rezultate/legaturi_04.csv"])
        self.assertEqual(len(rez["randuri_nevalide"]), 1)
        x = rez["randuri_nevalide"][0]
        self.assertEqual((x["id"], x["tabel"]), ("L-0002", "docs/rezultate/legaturi_04.csv"))
        self.assertIn("id dublat", x["problema"])
        self.assertIn("legaturi_cifre.csv", x["problema"])
        self.assertEqual(rez["cod_iesire"], 1)


class TestRamanCumSunt(CuDosar):
    """Valul 2a, 3.9: „începutul” se numără, dar nu schimbă codul de ieșire (regula rămâne până la F2)."""

    def test_inceputul(self):
        doc = DOC.format(cifra="text").replace("# Documentația de probă\n", "# Documentația de probă\n\nAre 14 capitole.\n")
        rez = vc.verifica(scrie(self.dosar, doc, []))
        self.assertEqual(rez["acoperire"]["DOCUMENTATIE.md › început"]["fara_legatura"], 1)
        self.assertEqual((rez["fara_legatura"], rez["cod_iesire"]), ([], 0))


class TestAcoladeInFisier(CuDosar):
    """Partea 2b, 7.1.1: acoladele din coloana `fisier` („numaratori_2026-11-0{1,2,3}.csv”) se desfac ca la verificatorul
    de trimiteri: fiecare variantă trebuie să existe (ori, dacă e tipar, să prindă ceva); o variantă lipsă e „lipsă”."""

    def test_desfacerea(self):
        self.assertEqual(vc.desface_acolade("a_{1,2}_{x,}.csv"), ["a_1_x.csv", "a_1_.csv", "a_2_x.csv", "a_2_.csv"])
        self.assertEqual(vc.desface_acolade("a_{1}.csv"), ["a_{1}.csv"])        # fără virgulă, acolada rămâne
        self.assertEqual(vc.desface_acolade("a_{1, 1}.csv"), ["a_1.csv"])
        self.assertEqual(vc.desface_acolade("a.csv"), ["a.csv"])

    def _r(self, fisier, cifra="5"):
        return vc.verifica(scrie(self.dosar, DOC.format(cifra=cifra),
                                 [rand("L-0001", cifra, fisier, "json:v", "suma")],
                                 {"docs/rezultate/f_1.json": {"v": 2}, "docs/rezultate/f_2.json": {"v": 3},
                                  "docs/rezultate/g_1.json": {"v": 10}}))

    def test_bun(self):
        for fisier, cifra in (("docs/rezultate/f_{1,2}.json", "5"), ("docs/rezultate/{f,g}_1.json", "12"),
                              ("docs/rezultate/{f_*,g_1}.json", "15")):
            rez = self._r(fisier, cifra)
            self.assertEqual((len(rez["bune"]), rez["lipsa"], rez["randuri_nevalide"]), (1, [], []), fisier)

    def test_rupt(self):
        rez = self._r("docs/rezultate/f_{1,3}.json")
        self.assertEqual(rez["bune"], [])
        self.assertEqual(len(rez["lipsa"]), 1)
        self.assertIn("f_3.json", rez["lipsa"][0]["problema"])
        self.assertEqual(rez["cod_iesire"], 1)
        rez = self._r("docs/rezultate/{f,h}_*.json")
        self.assertIn("niciun fișier", rez["lipsa"][0]["problema"])
        self.assertIn("h_*.json", rez["lipsa"][0]["problema"])

    def test_varianta_iesita_din_depozit(self):
        rez = self._r("docs/{..,rezultate}/f_1.json")
        self.assertEqual([x["id"] for x in rez["randuri_nevalide"]], ["L-0001"])
        self.assertIn("relativă", rez["randuri_nevalide"][0]["problema"])

    def test_fisierele_adevarate(self):
        """Rândul L-0010 din tabelul depozitului (284 247 de intrări pe 1–5.11), scris cu acolade în locul clasei de
        caractere: aceeași valoare; o zi care nu există („2026-11-00”) e „lipsă”."""
        rand_ = {"fisier": "data/counts/numaratori_2026-11-0{1,2,3,4,5}.csv", "agregare": "suma"}
        self.assertEqual(vc._csv(vc.RADACINA, rand_, "tip=intrare/numar/suma"), 284247)
        rand_glob = dict(rand_, fisier="data/counts/numaratori_2026-11-0[1-5].csv")
        self.assertEqual(vc._csv(vc.RADACINA, rand_glob, "tip=intrare/numar/suma"), 284247)
        with self.assertRaises(vc.Lipsa):
            vc._csv(vc.RADACINA, dict(rand_, fisier="data/counts/numaratori_2026-11-0{0,1}.csv"),
                    "tip=intrare/numar/suma")


class TestBandaFaraStrategie(CuDosar):
    """Partea 2b, 7.1.2: un program cu o bandă fără strategie (ori un scenariu care nu intră în nicio bandă) dă „lipsă”,
    ca `decizie.py`, în loc să-și scoată în tăcere perechile acelei benzi."""

    def _v(self, spec, agregare="rel_pe_perechi"):
        r = scrie(self.dosar, DOC.format(cifra="1"), [], {"docs/rezultate/n.csv": CSV_NUME})
        return vc._csv(r, {"fisier": "docs/rezultate/n.csv", "agregare": agregare}, spec)

    def test_banda_fara_strategie(self):
        for agr in ("rel_pe_perechi", "mm", "tot", "wilcoxon_nz"):
            with self.assertRaises(vc.Lipsa) as cm:
                self._v(f"*/pierdere_h:[Q=lejer:A,moderat:FIX]:FIX/{agr}", agr)
            self.assertIn("greu", str(cm.exception))
            self.assertIn("zi_varf", str(cm.exception))

    def test_scenariu_fara_banda(self):
        with self.assertRaises(vc.Lipsa) as cm:
            self._v("*/pierdere_h:[Q=lejer:A,moderat:FIX]:FIX:[lejer=*linistit*;moderat=*pranz*]/rel_pe_perechi")
        self.assertIn("nicio bandă", str(cm.exception))

    def test_toate_benzile_au_strategie(self):
        # vârful intră aici în banda „moderat”: toate scenariile au strategie, deci programul se socotește
        self.assertAlmostEqual(
            self._v("*/pierdere_h:[Q=lejer:A,moderat:FIX]:FIX:[lejer=*linistit*;moderat=*pranz*,*varf*]/rel_pe_perechi"),
            (-20 + 0 + 0) / 3)

    def test_in_tabel(self):
        r = scrie(self.dosar, DOC.format(cifra="−6,7%"),
                  [rand("L-0001", "−6,7%", "docs/rezultate/n.csv", "csv:*/pierdere_h:[Q=lejer:A,moderat:FIX]:FIX/rel_pe_perechi",
                        "rel_pe_perechi", "zecimale=1")],
                  {"docs/rezultate/n.csv": CSV_NUME})
        rez = vc.verifica(r)
        self.assertEqual((rez["bune"], rez["nepotriviri"]), ([], []))
        self.assertEqual(len(rez["lipsa"]), 1)
        self.assertIn("n-are strategie", rez["lipsa"][0]["problema"])

    def test_programul_realist_fara_greu(self):
        f = "docs/rezultate/calibrat_indisciplinat.csv"
        with self.assertRaises(vc.Lipsa):
            vc._csv(vc.RADACINA, {"fisier": f, "agregare": "rel_pe_perechi"},
                    "*/pierdere_h:[REALIST=lejer:ppo_romana,moderat:ppo_romana_zn3]:FIX/rel_pe_perechi")


CSV_ALEGERE = ("model,scenariu,seed,pierdere_h\n"
               "B,S1,1,100\nB,S1,2,200\nA,S1,1,90\nA,S1,2,220\nA,S1,3,250\n"
               "B,S2,1,50\nA,S2,1,40\nC,S2,1,1\n")


class TestConventiaAlegerilor(CuDosar):
    """Partea 2b, 7.1.3: agregarea `alegere` e convenția fișierelor `_alegere.json` (`validare.relative_table`, apoi media
    pe scenarii): media pe seed-uri a fiecărui scenariu, diferența procentuală față de B, media pe scenarii. Fără perechi
    și doar pentru strategiile din fișier."""

    def _df(self, text=CSV_ALEGERE):
        return pd.read_csv(io.StringIO(text))

    def test_valoarea_de_mana(self):
        df = self._df()
        alegere = vc.agregare_pe_perechi(df, "pierdere_h", "A", "B", "alegere")
        # S1: media lui A (90, 220, 250) = 186,67 față de 150 → +24,44%; S2: 40 față de 50 → −20%; media: +2,22%
        self.assertAlmostEqual(alegere, ((560 / 3) / 150 * 100 - 100 + (-20)) / 2)
        # pe perechi, seed-ul 3 (fără pereche) iese: −10, +10, −20 → −6,67%
        self.assertAlmostEqual(vc.agregare_pe_perechi(df, "pierdere_h", "A", "B", "rel_pe_perechi"), -20 / 3)
        # cu strategii simple și fără rânduri repetate, „mm” dă același număr
        self.assertAlmostEqual(vc.agregare_pe_perechi(df, "pierdere_h", "A", "B", "mm"), alegere)

    def test_randuri_repetate_ca_validare(self):
        """Un rând repetat (același model, scenariu, seed) intră în medie, ca în `relative_table`; „mm” îl păstrează
        doar pe ultimul (ca `analiza`)."""
        df = self._df(CSV_ALEGERE + "A,S2,1,60\n")
        self.assertAlmostEqual(vc.agregare_pe_perechi(df, "pierdere_h", "A", "B", "alegere"),
                               ((560 / 3) / 150 * 100 - 100 + 0) / 2)
        self.assertAlmostEqual(vc.agregare_pe_perechi(df, "pierdere_h", "A", "B", "mm"),
                               ((560 / 3) / 150 * 100 - 100 + 20) / 2)

    def test_cazurile_rele(self):
        df = self._df()
        with self.assertRaises(vc.Lipsa):
            vc.agregare_pe_perechi(df, "pierdere_h", "NU_E", "B", "alegere")
        with self.assertRaises(vc.Nevalid):              # un program n-are convenția alegerilor
            vc.agregare_pe_perechi(df, "pierdere_h", "P=lejer:A,moderat:A,greu:A", "B", "alegere")
        with self.assertRaises(vc.Nevalid):              # nici benzi
            vc.agregare_pe_perechi(df, "pierdere_h", "A", "B", "alegere", benzi=[("greu", [])])
        with self.assertRaises(vc.Lipsa):                # C și B n-au niciun scenariu comun cu valori la amândouă
            vc.agregare_pe_perechi(self._df(CSV_ALEGERE.replace("B,S2,1,50\n", "")), "pierdere_h", "C", "B", "alegere")

    def test_in_tabel(self):
        doc = DOC.format(cifra="+2,2%, ori −6,7% pe perechi")
        r = scrie(self.dosar, doc,
                  [rand("L-0001", "+2,2%", "docs/rezultate/a.csv", "csv:*/pierdere_h:A:B/alegere", "alegere", "zecimale=1"),
                   rand("L-0002", "−6,7%", "docs/rezultate/a.csv", "csv:*/pierdere_h:A:B/rel_pe_perechi", "rel_pe_perechi",
                        "zecimale=1"),
                   rand("L-0003", "−6,7%", "docs/rezultate/a.csv", "csv:*/pierdere_h:A:B/alegere", "alegere",
                        "zecimale=1")],
                  {"docs/rezultate/a.csv": CSV_ALEGERE})
        rez = vc.verifica(r)
        self.assertEqual(sorted(x["id"] for x in rez["bune"]), ["L-0001", "L-0002"])
        self.assertEqual([x["id"] for x in rez["nepotriviri"]], ["L-0003"])
        self.assertEqual(rez["randuri_nevalide"], [])

    def test_fisierele_de_alegere_publicate(self):
        """Pe fiecare `docs/rezultate/*_alegere.json` cu CSV-ul lui: scorul fiecărei strategii (`scor_mediu_procent`,
        cu două zecimale) iese întocmai, pe scenariile și pe seed-urile scrise în fișierul de alegere, față de planul
        fix (`validare.REFERINTA`)."""
        from romana.control.validare import REFERINTA

        socotite = 0
        for j in sorted((vc.RADACINA / "docs" / "rezultate").glob("*_alegere.json")):
            c = j.with_name(j.name.replace("_alegere.json", ".csv"))
            if not c.is_file():
                continue
            d = json.loads(j.read_text(encoding="utf-8"))
            filtru = ",".join(x for x in (
                "scenariu=" + "|".join(d["scenarii"]) if d.get("scenarii") else "",
                "seed=" + "|".join(str(s) for s in d["seeduri_validare"]) if d.get("seeduri_validare") else "") if x)
            rand_ = {"fisier": c.relative_to(vc.RADACINA).as_posix(), "agregare": "alegere"}
            for model, scor in d["scor_mediu_procent"].items():
                v = vc._csv(vc.RADACINA, rand_, f"{filtru or '*'}/pierdere_h:{model}:{REFERINTA}/alegere")
                self.assertEqual(round(v, 2), scor, (j.name, model))
                socotite += 1
        self.assertGreaterEqual(socotite, 40)

    CIFRE_9_5 = (("cand_romana_cal3_100k", "−5,9%", "−6,3%"), ("ppo_romana_zn3", "−2,3%", "−3,0%"),
                 ("ppo_romana_cal3", "+1,7%", "+1,1%"), ("ppo_romana_cal", "−9,3%", "−9,6%"),
                 ("ppo_romana", "−10,1%", "−10,5%"))

    def test_cifrele_din_9_5(self):
        """Anexa B.5, rândul E12–E13: aceleași cinci strategii din `validare_calibrat.csv`, întâi „cu medii pe perechi”
        (−5,9 / −2,3 / +1,7 / −9,3 / −10,1%), apoi „cu media pe scenarii, convenția din validare_calibrat_alegere.json”
        (−6,3 / −3,0 / +1,1 / −9,6 / −10,5%): prima serie iese cu `rel_pe_perechi`, a doua cu `alegere`, nu invers."""
        rand_ = {"fisier": "docs/rezultate/validare_calibrat.csv"}
        for model, pe_perechi, alegere in self.CIFRE_9_5:
            for agr, cifra, alta in (("rel_pe_perechi", pe_perechi, alegere), ("alegere", alegere, pe_perechi)):
                v = vc._csv(vc.RADACINA, dict(rand_, agregare=agr), f"*/pierdere_h:{model}:FIX/{agr}")
                self.assertTrue(vc.compara_cifra(vc.citeste_o_cifra(cifra), v, "zecimale=1")[0], (model, agr, v))
                self.assertFalse(vc.compara_cifra(vc.citeste_o_cifra(alta), v, "zecimale=1")[0], (model, agr, v))

    def test_randurile_pe_documentul_depozitului(self):
        """Cele cinci cifre ale convenției, scrise ca rânduri ale tabelului, pe documentația de acum: toate bune."""
        sect = "B.5 Drumul până la rezultat: ce nu a mers"
        randuri = [rand(f"L-000{k}", alegere, "docs/rezultate/validare_calibrat.csv",
                        f"csv:*/pierdere_h:{model}:FIX/alegere", "alegere", "zecimale=1",
                        incipit="Cu media pe scenarii, convenția din", sectiune=sect)
                   for k, (model, _, alegere) in enumerate(self.CIFRE_9_5, 1)]
        tabel = Path(self.dosar) / "legaturi_proba.csv"
        tabel.write_text("\n".join([";".join(vc.COLOANE)] + randuri) + "\n", encoding="utf-8")
        rez = vc.verifica(vc.RADACINA, legaturi=[str(tabel)])
        self.assertEqual((rez["nepotriviri"], rez["lipsa"], rez["fraze_negasite"], rez["randuri_nevalide"]),
                         ([], [], [], []))
        self.assertEqual(len(rez["bune"]), 5)


PERECHI_K_CSV = ("model,scenariu,seed,pierdere_h\n"
                 "B,S1,1,100\nA,S1,1,90\nB,S1,2,200\nA,S1,2,200\nB,S1,3,80\n"
                 "B,S2,1,50\nA,S2,1,60\nB,S2,2,50\nA,S2,2,45\nA,S2,3,10\n")
# perechile: (S1, 1) A mai bun; (S1, 2) egalitate; (S2, 1) A mai slab; (S2, 2) A mai bun; (S1, 3) fără A și (S2, 3) fără B
A_K, B_K = [90, 200, 60, 45], [100, 200, 50, 50]


class TestMaiBunSiTestulT(CuDosar):
    """F2, felurile 1 și 2: „mai bun în k din n” (mai_bun, n_perechi) și p-ul testului t pe perechi (ttest_rel), chiar din
    `analiza.compare`: egalitățile nu sunt „mai bun”, perechile cu o valoare lipsă nu intră nicăieri."""

    def _df(self, text=PERECHI_K_CSV):
        return pd.read_csv(io.StringIO(text))

    def test_valori_de_mana(self):
        from scipy import stats

        from romana.control.analiza import compare

        df = self._df()
        self.assertEqual(vc.agregare_pe_perechi(df, "pierdere_h", "A", "B", "mai_bun"), 2.0)
        self.assertEqual(vc.agregare_pe_perechi(df, "pierdere_h", "A", "B", "n_perechi"), 4.0)
        self.assertEqual(vc.agregare_pe_perechi(df, "pierdere_h", "B", "A", "mai_bun"), 1.0)   # (S2, 1)
        p = vc.agregare_pe_perechi(df, "pierdere_h", "A", "B", "ttest_rel")
        self.assertAlmostEqual(p, float(stats.ttest_rel(A_K, B_K).pvalue), places=12)
        sa, sb, _ = vc.perechi(df, "pierdere_h", "A", "B")
        self.assertEqual(p, compare(sa, sb)["p_t"])
        self.assertNotAlmostEqual(p, vc.agregare_pe_perechi(df, "pierdere_h", "A", "B", "wilcoxon_nz"), places=3)

    def test_fisierul_mic_al_perechilor(self):
        df = pd.read_csv(io.StringIO(PERECHI_CSV))
        self.assertEqual(vc.agregare_pe_perechi(df, "pierdere_h", "A", "B", "mai_bun"), 3.0)    # 220 > 200 nu
        self.assertEqual(vc.agregare_pe_perechi(df, "pierdere_h", "A", "B", "n_perechi"), 4.0)

    def test_margini(self):
        egale = "model,scenariu,seed,pierdere_h\nA,S,1,5\nB,S,1,5\nA,S,2,7\nB,S,2,7\n"
        df = self._df(egale)
        self.assertEqual(vc.agregare_pe_perechi(df, "pierdere_h", "A", "B", "mai_bun"), 0.0)
        self.assertEqual(vc.agregare_pe_perechi(df, "pierdere_h", "A", "B", "ttest_rel"), 1.0)   # convenția proiectului
        una = self._df("model,scenariu,seed,pierdere_h\nA,S,1,4\nB,S,1,5\n")
        self.assertEqual(vc.agregare_pe_perechi(una, "pierdere_h", "A", "B", "mai_bun"), 1.0)
        with self.assertRaises(vc.Lipsa):                    # testul t cere cel puțin două perechi
            vc.agregare_pe_perechi(una, "pierdere_h", "A", "B", "ttest_rel")
        fara = self._df("model,scenariu,seed,pierdere_h\nA,S,1,4\nB,S,2,5\n")
        for agr in ("mai_bun", "n_perechi", "ttest_rel"):
            with self.assertRaises(vc.Lipsa):
                vc.agregare_pe_perechi(fara, "pierdere_h", "A", "B", agr)

    def _in_tabel(self, text, k, n, p):
        from scipy import stats

        p_fisier = float(stats.ttest_rel(A_K, B_K).pvalue)
        doc = DOC.format(cifra=text.format(p=f"{p_fisier:.2f}".replace(".", ",") if p is None else p))
        randuri = [rand("L-0001", k, "docs/rezultate/k.csv", "csv:*/pierdere_h:A:B/mai_bun", "mai_bun"),
                   rand("L-0002", n, "docs/rezultate/k.csv", "csv:*/pierdere_h:A:B/n_perechi", "n_perechi"),
                   rand("L-0003", p or f"{p_fisier:.2f}".replace(".", ","), "docs/rezultate/k.csv",
                        "csv:*/pierdere_h:A:B/ttest_rel", "ttest_rel", "zecimale=2")]
        return vc.verifica(scrie(self.dosar, doc, randuri, {"docs/rezultate/k.csv": PERECHI_K_CSV}))

    def test_in_tabel(self):
        rez = self._in_tabel("A, mai bun în 2 din 4 perechi (p = {p})", "2", "4", None)
        self.assertEqual((rez["nepotriviri"], rez["lipsa"], rez["randuri_nevalide"]), ([], [], []))
        self.assertEqual(len(rez["bune"]), 3)
        self.assertEqual(rez["cod_iesire"], 0)

    def test_cifre_gresite_cad(self):
        rez = self._in_tabel("A, mai bun în 3 din 5 perechi (p = 0,01)", "3", "5", "0,01")
        self.assertEqual(sorted(x["id"] for x in rez["nepotriviri"]), ["L-0001", "L-0002", "L-0003"])

    def test_cer_doua_strategii(self):
        r = scrie(self.dosar, DOC.format(cifra="2"),
                  [rand("L-0001", "2", "docs/rezultate/k.csv", "csv:*/pierdere_h/mai_bun", "mai_bun")],
                  {"docs/rezultate/k.csv": PERECHI_K_CSV})
        self.assertEqual([x["id"] for x in vc.verifica(r)["randuri_nevalide"]], ["L-0001"])


class TestMaiBunPeFisierulAdevarat(unittest.TestCase):
    """Felurile 1 și 2 pe TU-45 (Anexa B.2): „p = 0,0003 la testul t … mai bun în 79 din 100 de simulări”."""

    SPEC = ("scenariu~*2026-10-2[12]*/pierdere_totala_h:[SUS=lejer:rl_ppo_romana_lejer,moderat:rl_ppo_romana_zn3,"
            "greu:plan_46_48_12]:fix_referinta/")

    def _v(self, agr):
        return vc._csv(vc.RADACINA, {"fisier": "docs/rezultate/rezultate_brute_marginea_de_sus.csv", "agregare": agr},
                       self.SPEC + agr)

    def test_tu_45(self):
        self.assertEqual(self._v("mai_bun"), 79.0)
        self.assertEqual(self._v("n_perechi"), 100.0)
        self.assertEqual(round(self._v("ttest_rel"), 4), 0.0003)
        self.assertEqual(round(self._v("rel_pe_perechi"), 1), -6.9)


class TestFiltrulCuCeluleGoale(CuDosar):
    """Defectul din valul 2b: pe o coloană cu celule goale, filtrul glob arunca TypeError (pandas 3 păstrează NaN după
    astype(str)); acum o celulă goală e text gol, la „~”, „=” și „!=”."""

    CSV = "a,detaliu,v\n1,,5\n2,xy,6\n3,,7\n4,xz,8\n"

    def _v(self, filtru):
        r = scrie(self.dosar, DOC.format(cifra="1"), [], {"docs/rezultate/g.csv": self.CSV})
        return vc._csv(r, {"fisier": "docs/rezultate/g.csv", "agregare": "suma"}, f"{filtru}/v/suma")

    def test_filtrele(self):
        self.assertEqual(self._v("detaliu~x*"), 14.0)
        self.assertEqual(self._v("detaliu~xy"), 6.0)
        self.assertEqual(self._v("detaliu="), 12.0)          # celulele goale
        self.assertEqual(self._v("detaliu!=xy"), 20.0)
        self.assertEqual(self._v("detaliu~*"), 26.0)
        with self.assertRaises(vc.Lipsa):
            self._v("detaliu~q*")                             # niciun rând: „suma” n-are ce aduna

    def test_in_tabel(self):
        for cifra, bune in (("14", 1), ("15", 0)):
            r = scrie(self.dosar, DOC.format(cifra=cifra),
                      [rand("L-0001", cifra, "docs/rezultate/g.csv", "csv:detaliu~x*/v/suma", "suma")],
                      {"docs/rezultate/g.csv": self.CSV})
            rez = vc.verifica(r)
            self.assertEqual((len(rez["bune"]), len(rez["nepotriviri"]), rez["lipsa"]), (bune, 1 - bune, []))


class TestGrupaLipitaDeLitera(CuDosar):
    """Defectul TU-02: „p10 123,6–125,5 s” se citea ca grupa de mii „10 123,6” lipită de „p” și se lăsa deoparte întreagă;
    acum doar „10” e identificatorul, iar intervalul de după spațiu e cifră."""

    def _cifre(self, text):
        return vc.incarca_document("DOCUMENTATIE.md", "## 4. A\n\n" + text + "\n", [])

    def test_tu_02(self):
        d = self._cifre("Percentilele: p10 123,6–125,5 s și p90 147,0–149,4 s.")
        self.assertEqual([c.text for c in d.cifre], ["123,6–125,5", "147,0–149,4"])
        self.assertEqual(d.exclus["număr lipit de litere (identificator)"], 2)
        self.assertEqual([c.text for c in vc.citeste_cifre("p10 123,6–125,5 s")], ["123,6–125,5"])

    def test_ce_ramane_la_fel(self):
        self.assertEqual([c.text for c in self._cifre("Agentul E15 a făcut 300 000 de pași.").cifre], ["300 000"])
        self.assertEqual([c.text for c in self._cifre("Agentul E15 300 000 de pași.").cifre], ["300 000"])
        self.assertEqual([c.a for c in self._cifre("Au trecut 20 579 de pietoni.").cifre], [20579.0])
        self.assertEqual([c.text for c in self._cifre("Rândurile TU-30, E15 și p90, fără alte numere.").cifre], [])
        self.assertEqual([c.text for c in self._cifre("Codul x12 34 nu e grupă de mii.").cifre], ["34"])

    def test_in_tabel(self):
        csv_text = "ora,ciclu\n6,123.6\n7,125.5\n"
        for cifra, bune in (("123,6–125,5", 1), ("123,6–125,9", 0)):
            doc = DOC.format(cifra=f"p10 {cifra} s")
            r = scrie(self.dosar, doc, [rand("L-0001", cifra, "docs/rezultate/c.csv", "csv:*/ciclu/min-max", "min-max",
                                             "interval")], {"docs/rezultate/c.csv": csv_text})
            rez = vc.verifica(r)
            self.assertEqual((len(rez["bune"]), len(rez["nepotriviri"]), rez["fraze_negasite"]), (bune, 1 - bune, []))


PROGRAME_CSV = ("model,scenariu,seed,pierdere_h\nPLAN_12_14_12,zi_varf,1,10\nplan 46/48/12,zi_varf_x1_2,1,11\n"
                "PLAN_72_48_3,zi_linistit_x0_8,1,12\n")
DOC_PROGRAME = """# Proba

## 4. Măsurători

### 4.1 Planuri

Planul 12/14/12 s și planul 46/48/12, la vârful ×1,2 și la liniștitul ×0,8, au dat 7 rezultate, iar 72/48/3 rămâne.
Rândul TU-06 spune 41/28/16 s, fracția 19/40 și ≈1/3 rămân, la fel 12/14/12/5, 12/14 și ×1,86, ≈×1,2 ori 12/14/12,5.
"""


class TestNumeDeProgram(CuDosar):
    """F2, felul 12: bucățile numelor de program (N/N/N, doar programele din fișierele de rezultate) și etichetele de
    variantă (×0,8, ×1,2, doar factorii scenariilor) nu sunt rezultate: ies din „fără legătură” sub regula lor."""

    def _rez(self, fisiere=None, exceptii=None):
        return vc.verifica(scrie(self.dosar, DOC_PROGRAME, [], {"docs/rezultate/p.csv": PROGRAME_CSV}
                                 if fisiere is None else fisiere, exceptii=exceptii))

    def test_regula(self):
        rez = self._rez()
        self.assertEqual(rez["exceptate_pe_reguli"], {vc.REGULA_PROGRAM: 9, vc.REGULA_VARIANTA: 2})
        self.assertEqual([x["cifra"] for x in rez["fara_legatura"]],
                         ["7", "41", "28", "16", "19", "40", "≈1", "3", "12", "14", "12", "5", "12", "14", "1,86",
                          "1,2", "12", "14", "12,5"])
        self.assertEqual(rez["acoperire"]["DOCUMENTATIE.md › 4"]["exceptate"], 11)

    def test_doar_programele_din_fisiere(self):
        rez = self._rez({"docs/rezultate/p.csv": "model,scenariu,seed,pierdere_h\nPLAN_12_14_12,zi_varf,1,10\n"})
        self.assertEqual(rez["exceptate_pe_reguli"], {vc.REGULA_PROGRAM: 3, vc.REGULA_VARIANTA: 0})
        self.assertIn("46", [x["cifra"] for x in rez["fara_legatura"]])
        rez = self._rez({"docs/rezultate/p.csv": "model,scenariu,seed,pierdere_h\nFIX,zi_varf,1,10\n"})   # fără programe
        self.assertEqual(sum(rez["exceptate_pe_reguli"].values()), 0)

    def test_regula_se_poate_opri(self):
        ex = json.loads(json.dumps(EXCEPTII))
        ex["reguli"]["nume_de_program"] = {"activa": False}
        rez = self._rez(exceptii=ex)
        self.assertEqual(sum(rez["exceptate_pe_reguli"].values()), 0)
        self.assertEqual(len(rez["fara_legatura"]), 19 + 11)

    def test_numele_din_fisiere(self):
        r = scrie(self.dosar, DOC_PROGRAME, [], {"docs/rezultate/p.csv": PROGRAME_CSV,
                                                 "docs/rezultate/sub/q.csv": "strategie,scenariu\nPLAN_1_2_3,a_x1_25\n",
                                                 "docs/rezultate/r.csv": "model\nPLAN_2026_10_21\nzi_12_14_12_5\n"})
        programe, variante = vc.programe_cunoscute(r)
        self.assertEqual(programe, {(12, 14, 12), (46, 48, 12), (72, 48, 3), (1, 2, 3)})
        self.assertEqual(variante, {0.8, 1.2, 1.25})


class TestMaxMinAbs(CuDosar):
    """F2, felul 5: max și min ca o singură valoare, abs pe o singură valoare (semnul spus în cuvinte)."""

    CSV = "zi,v\n1,3.5\n2,9.27\n3,-5\n"

    def _v(self, spec, agregare):
        r = scrie(self.dosar, DOC.format(cifra="1"), [], {"docs/rezultate/m.csv": self.CSV,
                                                          "docs/rezultate/j.json": {"x": -2.44, "l": [1, -7]}})
        if spec.startswith("json:"):
            return vc._agrega(vc._json(r, {"fisier": "docs/rezultate/j.json"}, spec[5:]), agregare)
        return vc._csv(r, {"fisier": "docs/rezultate/m.csv", "agregare": agregare}, spec)

    def test_valori(self):
        self.assertEqual(self._v("*/v/max", "max"), 9.27)
        self.assertEqual(self._v("*/v/min", "min"), -5.0)
        self.assertEqual(self._v("zi=3/v/abs", "abs"), 5.0)
        self.assertEqual(self._v("json:x", "abs"), 2.44)
        self.assertEqual(self._v("json:l", "max"), 1.0)
        with self.assertRaises(vc.Lipsa):              # abs cere un singur rând, ca „valoare”
            self._v("*/v/abs", "abs")
        with self.assertRaises(vc.Nevalid):            # și o singură valoare din JSON
            self._v("json:l", "abs")
        with self.assertRaises(vc.Lipsa):
            self._v("zi=9/v/max", "max")

    def test_in_tabel(self):
        for text, cifra, extragere, agregare, rotunjire, bune in (
                ("cu 2,4% mai puțin", "2,4%", "json:x", "abs", "zecimale=1", 1),
                ("cu −2,4% mai puțin", "−2,4%", "json:x", "abs", "zecimale=1", 0),     # semnul nu se mai potrivește
                ("cel mult 9,3", "9,3", "csv:*/v/max", "max", "zecimale=1", 1),
                ("cel mult 9,2", "9,2", "csv:*/v/max", "max", "zecimale=1", 0),
                ("cel puțin −5", "−5", "csv:*/v/min", "min", "exact", 1),
                ("cel puțin −4", "−4", "csv:*/v/min", "min", "exact", 0)):
            fisier = "docs/rezultate/j.json" if extragere.startswith("json:") else "docs/rezultate/m.csv"
            r = scrie(self.dosar, DOC.format(cifra=text), [rand("L-0001", cifra, fisier, extragere, agregare, rotunjire)],
                      {"docs/rezultate/m.csv": self.CSV, "docs/rezultate/j.json": {"x": -2.44, "l": [1, -7]}})
            rez = vc.verifica(r)
            self.assertEqual((len(rez["bune"]), len(rez["nepotriviri"]), rez["lipsa"], rez["randuri_nevalide"]),
                             (bune, 1 - bune, [], []), text)


class TestRaport(CuDosar):
    """F2, felul 3: raport = suma unei coloane pe suma alteia, pe aceleași rânduri filtrate (cu valori la amândouă)."""

    CSV = "tip,pietoni,total\na,10,40\nb,5,60\nc,,20\nd,0,0\n"

    def _v(self, spec):
        r = scrie(self.dosar, DOC.format(cifra="1"), [], {"docs/rezultate/r.csv": self.CSV})
        return vc._csv(r, {"fisier": "docs/rezultate/r.csv", "agregare": "raport"}, spec)

    def test_valori(self):
        self.assertAlmostEqual(self._v("*/pietoni:total/raport"), 15 / 100)     # rândul c n-are pietoni: nu intră
        self.assertAlmostEqual(self._v("tip=a/pietoni:total/raport"), 0.25)
        self.assertAlmostEqual(self._v("tip=a|b/total:pietoni/raport"), 100 / 15)
        with self.assertRaises(vc.Lipsa):
            self._v("tip=d/pietoni:total/raport")       # împărțire la zero
        with self.assertRaises(vc.Lipsa):
            self._v("tip=c/pietoni:total/raport")       # niciun rând cu amândouă
        with self.assertRaises(vc.Lipsa):
            self._v("*/pietoni:nu_e/raport")
        with self.assertRaises(vc.Nevalid):
            self._v("*/pietoni/raport")

    def test_in_tabel(self):
        for cifra, bune in (("15%", 1), ("16%", 0)):
            r = scrie(self.dosar, DOC.format(cifra=cifra),
                      [rand("L-0001", cifra, "docs/rezultate/r.csv", "csv:*/pietoni:total/raport*100", "raport")],
                      {"docs/rezultate/r.csv": self.CSV})
            rez = vc.verifica(r)
            self.assertEqual((len(rez["bune"]), len(rez["nepotriviri"]), rez["lipsa"], rez["randuri_nevalide"]),
                             (bune, 1 - bune, [], []))
        r = scrie(self.dosar, DOC.format(cifra="15%"),
                  [rand("L-0001", "15%", "docs/rezultate/r.j", "json:x", "raport")], {"docs/rezultate/r.j": {"x": 1}})
        self.assertEqual([x["id"] for x in vc.verifica(r)["randuri_nevalide"]], ["L-0001"])   # raport doar la csv:


DOC_REPETATE = """# Documentația de probă

## 4. Măsurători

### 4.1 Rata

Fișa: 26 din 26 de lanțuri au trecut, 6/6 opriri anunțate
și 5 din 5 din 5 zile bune.

Alt paragraf: 27 de lanțuri.
"""


class TestAparitiaRepetata(CuDosar):
    """F2, felul 6: a doua ori a N-a apariție a aceleiași cifre într-un bloc se leagă fără sintaxă nouă: incipitul
    începe imediat după apariția precedentă (cifra se caută de la începutul incipitului spre capătul blocului)."""

    VALORI = {"docs/rezultate/r.json": {"l": 26, "o": 6, "z": 5, "a": 27, "gresit": 25}}

    def _rez(self, randuri):
        return vc.verifica(scrie(self.dosar, DOC_REPETATE, randuri, self.VALORI))

    def _fara(self, rez):
        return sorted((x["rand"], x["cifra"]) for x in rez["fara_legatura"])

    def test_toate_aparitiile_legate(self):
        f = "docs/rezultate/r.json"
        rez = self._rez([rand("L-0001", "26", f, "json:l", incipit="Fișa: 26 din"),
                         rand("L-0002", "26", f, "json:l", incipit="din 26 de lanțuri"),
                         rand("L-0003", "6", f, "json:o", incipit="lanțuri au trecut, 6/6"),
                         rand("L-0004", "6", f, "json:o", incipit="/6 opriri anunțate"),         # lipit prin „/”
                         rand("L-0005", "5", f, "json:z", incipit="și 5 din"),                   # alt rând, același bloc
                         rand("L-0006", "5", f, "json:z", incipit="din 5 din 5 zile"),           # a doua
                         rand("L-0007", "5", f, "json:z", incipit="din 5 zile bune."),           # a treia
                         rand("L-0008", "27", f, "json:a", incipit="Alt paragraf: 27 de")])
        self.assertEqual((rez["nepotriviri"], rez["lipsa"], rez["fraze_negasite"], rez["randuri_nevalide"]),
                         ([], [], [], []))
        self.assertEqual(len(rez["bune"]), 8)
        self.assertEqual(self._fara(rez), [])

    def test_incipitul_care_cuprinde_prima_aparitie_leaga_tot_prima(self):
        f = "docs/rezultate/r.json"
        rez = self._rez([rand("L-0001", "26", f, "json:l", incipit="Fișa: 26 din"),
                         rand("L-0002", "26", f, "json:l", incipit="Fișa: 26 din 26 de")])
        self.assertEqual(len(rez["bune"]), 2)
        self.assertEqual(self._fara(rez)[0], (7, "26"))                 # al doilea 26 rămâne fără legătură
        self.assertEqual([c for _, c in self._fara(rez)], ["26", "6", "6", "5", "5", "5", "27"])

    def test_pozitia_gasita(self):
        d = vc.incarca_document("DOCUMENTATIE.md", DOC_REPETATE, [])
        prima = DOC_REPETATE.index("26 din 26")
        a_doua = prima + len("26 din ")
        self.assertEqual(vc.gaseste_fraza(d, "4.1 Rata", "din 26 de lanțuri", "26")[0], (a_doua, a_doua + 2))
        self.assertEqual(vc.gaseste_fraza(d, "4.1 Rata", "trecut, 26 din", "26"), (None, "primele cuvinte nu se mai găsesc"))
        self.assertEqual(vc.gaseste_fraza(d, "4.1 Rata", "Fișa: 26 din", "26")[0], (prima, prima + 2))
        z = DOC_REPETATE.index("5 din 5 din 5")
        self.assertEqual(vc.gaseste_fraza(d, "4.1 Rata", "din 5 zile bune.", "5")[0], (z + 12, z + 13))

    def test_cifra_gresita_cade_si_alt_paragraf_nu_se_atinge(self):
        f = "docs/rezultate/r.json"
        rez = self._rez([rand("L-0001", "26", f, "json:gresit", incipit="din 26 de lanțuri")])
        self.assertEqual([x["id"] for x in rez["nepotriviri"]], ["L-0001"])
        rez = self._rez([rand("L-0001", "27", f, "json:a", incipit="Fișa: 26 din")])   # 27 e în blocul următor
        self.assertEqual([x["id"] for x in rez["fraze_negasite"]], ["L-0001"])
        self.assertEqual(rez["bune"], [])


class TestNumarari(CuDosar):
    """F2, felul 4: numar_adevarate, lungime, distincte (la json:; numar_adevarate și distincte și la csv:)."""

    JSON = {"scenarii": {"a": {"trece": True}, "b": {"trece": False}, "c": {"trece": True}},
            "locuri": ["#a", "#b", "#c"], "goala": [], "texte": ["x", "y", "x"], "amestec": [1, 1.0, "1", True],
            "numere": [1, 0], "pe_ecran": {"u": {"locuri": ["#a"]}, "v": {"locuri": ["#a", "#b"]}}}
    CSV = "zi,trece,tip\n1,True,a\n2,False,b\n3,True,a\n4,,c\n"

    def _j(self, cale, agregare):
        r = scrie(self.dosar, DOC.format(cifra="1"), [], {"docs/rezultate/n.json": self.JSON})
        return vc._numara(vc._json_noduri(r, {"fisier": "docs/rezultate/n.json"}, cale), agregare, cale)

    def _c(self, spec, agregare):
        r = scrie(self.dosar, DOC.format(cifra="1"), [], {"docs/rezultate/n.csv": self.CSV})
        return vc._csv(r, {"fisier": "docs/rezultate/n.csv", "agregare": agregare}, spec)

    def test_json(self):
        self.assertEqual(self._j("scenarii.*.trece", "numar_adevarate"), 2.0)
        self.assertEqual(self._j("locuri", "lungime"), 3.0)
        self.assertEqual(self._j("goala", "lungime"), 0.0)           # lista există și e goală
        self.assertEqual(self._j("scenarii", "lungime"), 3.0)        # un obiect: numărul cheilor
        self.assertEqual(self._j("pe_ecran.*.locuri", "lungime"), 3.0)
        self.assertEqual(self._j("texte", "distincte"), 2.0)
        self.assertEqual(self._j("amestec", "distincte"), 3.0)       # 1 și 1,0 sunt aceeași valoare; „1” și true nu
        for cale, agregare in (("numere", "numar_adevarate"),       # 1 și 0 nu sunt adevărat/fals
                               ("goala", "numar_adevarate"), ("goala", "distincte"),
                               ("texte.0", "lungime"), ("nu_e", "lungime"), ("scenarii.*.nu_e", "numar_adevarate")):
            with self.assertRaises(vc.Lipsa, msg=(cale, agregare)):
                self._j(cale, agregare)

    def test_csv(self):
        self.assertEqual(self._c("*/trece/numar_adevarate", "numar_adevarate"), 2.0)
        self.assertEqual(self._c("zi=2..4/trece/numar_adevarate", "numar_adevarate"), 1.0)   # celula goală nu intră
        self.assertEqual(self._c("*/tip/distincte", "distincte"), 3.0)
        self.assertEqual(self._c("zi=1..3/tip/distincte", "distincte"), 2.0)
        self.assertEqual(self._c("*/zi/distincte", "distincte"), 4.0)
        for spec, agregare, eroare in (("zi=4/trece/numar_adevarate", "numar_adevarate", vc.Lipsa),   # doar celula goală
                                       ("zi=9/tip/distincte", "distincte", vc.Lipsa),                 # filtru fără rânduri
                                       ("*/tip/numar_adevarate", "numar_adevarate", vc.Lipsa),        # tip greșit
                                       ("*/nu_e/distincte", "distincte", vc.Lipsa),
                                       ("*/tip/lungime", "lungime", vc.Nevalid)):
            with self.assertRaises(eroare, msg=spec):
                self._c(spec, agregare)

    def test_in_tabel(self):
        for text, cifra, fisier, extragere, agregare, bune in (
                ("2 din 3 ore", "2", "n.json", "json:scenarii.*.trece", "numar_adevarate", 1),
                ("3 din 3 ore", "3", "n.json", "json:scenarii.*.trece", "numar_adevarate", 0),
                ("3 locuri", "3", "n.json", "json:locuri", "lungime", 1),
                ("4 locuri", "4", "n.json", "json:locuri", "lungime", 0),
                ("2 texte", "2", "n.json", "json:texte", "distincte", 1),
                ("3 texte", "3", "n.json", "json:texte", "distincte", 0),
                ("2 zile", "2", "n.csv", "csv:*/trece/numar_adevarate", "numar_adevarate", 1),
                ("1 zi", "1", "n.csv", "csv:*/trece/numar_adevarate", "numar_adevarate", 0)):
            r = scrie(self.dosar, DOC.format(cifra=text),
                      [rand("L-0001", cifra, "docs/rezultate/" + fisier, extragere, agregare)],
                      {"docs/rezultate/n.json": self.JSON, "docs/rezultate/n.csv": self.CSV})
            rez = vc.verifica(r)
            self.assertEqual((len(rez["bune"]), len(rez["nepotriviri"]), rez["lipsa"], rez["randuri_nevalide"]),
                             (bune, 1 - bune, [], []), text)
        r = scrie(self.dosar, DOC.format(cifra="0 ore"),
                  [rand("L-0001", "0", "docs/rezultate/n.json", "json:goala", "numar_adevarate")],
                  {"docs/rezultate/n.json": self.JSON})
        self.assertEqual([x["id"] for x in vc.verifica(r)["lipsa"]], ["L-0001"])   # o listă goală nu dă „0”


MODUL_CONST = """import argparse
from pathlib import Path

Path(__file__).with_suffix(".rulat").write_text("modulul a rulat")   # n-are voie să se întâmple la verificare

DURATA = 90
PRAGURI = {"retea_plina": 600, "coada_mare": 150, "text": "x"}
LISTA = [{"a": 1.8}]


def porneste(x, pas=3.5, *, limita=-2, fara=None, prag=DURATA):
    pass


class Unealta:
    def ruleaza(self, procese=8):
        pass


def main():
    p = argparse.ArgumentParser()
    q = argparse.ArgumentParser()
    p.add_argument("--durata", type=float, default=0)
    p.add_argument("-p", "--plafon", default=DURATA)
    p.add_argument("--fara")
    p.add_argument("--dublu", default=1)
    q.add_argument("--dublu", default=2)
    p.add_argument("--la-fel", default=5)
    q.add_argument("--la-fel", default=5)
    p.add_argument("--calculat", default=DURATA * 2)
"""


class TestConstExtinse(CuDosar):
    """F2, felul 7: const: pe chei text, pe valorile implicite ale parametrilor și pe add_argument(default=…), din arborele
    sintactic: modulul nu se importă (ar rula codul lui de la nivelul modulului)."""

    def _v(self, spec):
        r = scrie(self.dosar, DOC.format(cifra="1"), [], {"src/pachet/mod.py": MODUL_CONST})
        try:
            return vc._const(r, spec)
        finally:
            self.assertFalse((r / "src" / "pachet" / "mod.rulat").exists(), spec)

    def test_valori(self):
        for spec, asteptat in (("pachet.mod.DURATA", 90), ("pachet.mod.PRAGURI['retea_plina']", 600),
                               ('pachet.mod.PRAGURI["coada_mare"]', 150), ("pachet.mod.LISTA[0]['a']", 1.8),
                               ("pachet.mod.porneste(pas)", 3.5), ("pachet.mod.porneste(limita)", -2),
                               ("pachet.mod.porneste(prag)", 90), ("pachet.mod.Unealta.ruleaza(procese)", 8),
                               ("pachet.mod(--durata)", 0), ("pachet.mod(--plafon)", 90), ("pachet.mod(-p)", 90),
                               ("pachet.mod(--la-fel)", 5)):
            self.assertEqual(self._v(spec), asteptat, spec)

    def test_margini(self):
        for spec, eroare in (("pachet.mod.PRAGURI['nu_e']", vc.Lipsa), ("pachet.mod.PRAGURI['text']", vc.Lipsa),
                             ("pachet.mod.PRAGURI[0]", vc.Lipsa), ("pachet.mod.porneste(x)", vc.Lipsa),
                             ("pachet.mod.porneste(nu_e)", vc.Lipsa), ("pachet.mod.porneste(fara)", vc.Lipsa),
                             ("pachet.mod.nu_e(pas)", vc.Lipsa), ("pachet.mod.Unealta.nu_e(procese)", vc.Lipsa),
                             ("pachet.nu_e.porneste(pas)", vc.Lipsa), ("pachet.mod(--fara)", vc.Lipsa),
                             ("pachet.mod(--nu-e)", vc.Lipsa), ("pachet.mod(--calculat)", vc.Lipsa),
                             ("pachet.mod(--dublu)", vc.Nevalid), ("pachet.mod.PRAGURI[retea_plina]", vc.Nevalid),
                             ("pachet.mod.porneste(pas=1)", vc.Nevalid), ("pachet.mod(--)", vc.Nevalid),
                             ("PRAG", vc.Nevalid)):
            with self.assertRaises(eroare, msg=spec):
                self._v(spec)

    def test_in_tabel(self):
        for text, cifra, extragere, bune in (("pragul de 600 de vehicule", "600", "const:pachet.mod.PRAGURI['retea_plina']", 1),
                                             ("pragul de 601 vehicule", "601", "const:pachet.mod.PRAGURI['retea_plina']", 0),
                                             ("pasul de 3,5 s", "3,5", "const:pachet.mod.porneste(pas)", 1),
                                             ("pasul de 3,6 s", "3,6", "const:pachet.mod.porneste(pas)", 0),
                                             ("plafonul de 90 s", "90", "const:pachet.mod(--plafon)", 1),
                                             ("plafonul de 91 s", "91", "const:pachet.mod(--plafon)", 0)):
            r = scrie(self.dosar, DOC.format(cifra=text), [rand("L-0001", cifra, "", extragere)],
                      {"src/pachet/mod.py": MODUL_CONST})
            rez = vc.verifica(r)
            self.assertEqual((len(rez["bune"]), len(rez["nepotriviri"]), rez["lipsa"], rez["randuri_nevalide"]),
                             (bune, 1 - bune, [], []), text)
            self.assertFalse((r / "src" / "pachet" / "mod.rulat").exists())

    def test_abs_pe_constanta(self):
        for text, cifra, agregare, bune in (("la 2° sub orizont", "2", "abs", 1), ("la 2° sub orizont", "2", "valoare", 0),
                                            ("la 3° sub orizont", "3", "abs", 0)):
            r = scrie(self.dosar, DOC.format(cifra=text),
                      [rand("L-0001", cifra, "", "const:pachet.mod.porneste(limita)", agregare)],
                      {"src/pachet/mod.py": MODUL_CONST})
            rez = vc.verifica(r)
            self.assertEqual((len(rez["bune"]), len(rez["nepotriviri"]), rez["lipsa"], rez["randuri_nevalide"]),
                             (bune, 1 - bune, [], []), (text, agregare))


class TestAbsPeAgregari(CuDosar):
    """F2, felul 5 (rest): abs peste o agregare pe perechi (agregarea abs, agregarea dorită în extragere) și abs(…) în calc:."""

    CSV = "model,scenariu,seed,pierdere_h\nA,S1,1,90\nB,S1,1,100\nA,S1,2,95\nB,S1,2,100\n"   # −10% și −5%

    def test_valori(self):
        r = scrie(self.dosar, DOC.format(cifra="1"), [], {"docs/rezultate/p.csv": self.CSV})
        df = pd.read_csv(io.StringIO(self.CSV))
        rel = vc.agregare_pe_perechi(df, "pierdere_h", "A", "B", "rel_pe_perechi")
        self.assertAlmostEqual(rel, -7.5)
        v = vc._csv(r, {"fisier": "docs/rezultate/p.csv", "agregare": "abs"}, "*/pierdere_h:A:B/rel_pe_perechi")
        self.assertAlmostEqual(v, -rel)
        self.assertEqual(vc._csv(r, {"fisier": "docs/rezultate/p.csv", "agregare": "abs"}, "*/pierdere_h/min"), 90.0)
        with self.assertRaises(vc.Nevalid):                 # un interval n-are valoare absolută
            vc._csv(r, {"fisier": "docs/rezultate/p.csv", "agregare": "abs"}, "*/pierdere_h/min-max")
        with self.assertRaises(vc.Nevalid):                 # altă nepotrivire a agregărilor rămâne nevalidă
            vc._csv(r, {"fisier": "docs/rezultate/p.csv", "agregare": "suma"}, "*/pierdere_h/medie")
        self.assertEqual(vc._calc("abs(L-0001)*2", lambda _: -2.5), 5.0)
        self.assertEqual(vc._calc("abs(L-0001-L-0002)", lambda rid: {"L-0001": 1.0, "L-0002": 4.0}[rid]), 3.0)
        for formula in ("abs(L-0001, L-0002)", "max(L-0001)", "abs(x=L-0001)"):
            with self.assertRaises(vc.Nevalid, msg=formula):
                vc._calc(formula, lambda _: 1.0)

    def test_in_tabel(self):
        df = pd.read_csv(io.StringIO(self.CSV))
        rel = abs(vc.agregare_pe_perechi(df, "pierdere_h", "A", "B", "rel_pe_perechi"))
        bun = f"{rel:.1f}".replace(".", ",") + "%"
        rau = f"{rel + 0.2:.1f}".replace(".", ",") + "%"
        for text, cifra, extragere, agregare, bune in (
                (f"cu {bun} mai puțin", bun, "csv:*/pierdere_h:A:B/rel_pe_perechi", "abs", 1),
                (f"cu {rau} mai puțin", rau, "csv:*/pierdere_h:A:B/rel_pe_perechi", "abs", 0),
                (f"cu −{bun} mai puțin", "−" + bun, "csv:*/pierdere_h:A:B/rel_pe_perechi", "abs", 0)):
            r = scrie(self.dosar, DOC.format(cifra=text),
                      [rand("L-0001", cifra, "docs/rezultate/p.csv", extragere, agregare, "zecimale=1")],
                      {"docs/rezultate/p.csv": self.CSV})
            rez = vc.verifica(r)
            self.assertEqual((len(rez["bune"]), len(rez["nepotriviri"]), rez["lipsa"], rez["randuri_nevalide"]),
                             (bune, 1 - bune, [], []), text)


class TestTabelulDepozitului(unittest.TestCase):
    """Tabelul legăturilor și excepțiile din depozit: se citesc, rândurile sunt valide și trec pe documentația de acum."""

    @classmethod
    def setUpClass(cls):
        cls.rez = vc.verifica(vc.RADACINA)

    def test_randurile_trec(self):
        r = self.rez
        self.assertEqual((r["nepotriviri"], r["lipsa"], r["fraze_negasite"], r["randuri_nevalide"]), ([], [], [], []))
        self.assertEqual(r["legaturi"]["bune"], r["legaturi"]["randuri"])

    def test_exceptia_h8(self):
        ex = json.loads((vc.RADACINA / vc.EXCEPTII_IMPLICIT).read_text(encoding="utf-8"))
        self.assertTrue(all(e["motiv"].strip() for e in ex["exceptii"]))
        self.assertTrue(all(z["motiv"].strip() for z in ex["zone_scutite"]))
        self.assertIn("21 382", [e["cifra"] for e in ex["exceptii"]])
        self.assertNotIn("21 382", [x["cifra"] for x in self.rez["fara_legatura"]])
        self.assertFalse([a for a in self.rez["avertismente"] if a.get("id", "").startswith("X-")])

    def test_regula_numelor_de_program(self):
        # TU-06 (41/28/16 s) nu e numele unui program din fișiere: rămâne de legat (felul 7); TU-02 se citește acum:
        # cifra lui e ori fără legătură, ori legată și bună (rândurile L-3929, L-3930)
        r = self.rez
        self.assertGreater(r["exceptate_pe_reguli"][vc.REGULA_PROGRAM], 0)
        self.assertGreater(r["exceptate_pe_reguli"][vc.REGULA_VARIANTA], 0)
        tu = [x for x in r["fara_legatura"] if "TU-06" in x["context"]]
        self.assertEqual([x["cifra"] for x in tu][:3], ["41", "28", "16"])
        self.assertTrue(any(x["cifra"] == "123,6–125,5" and "TU-02" in x["context"] for x in r["fara_legatura"])
                        or any(x["cifra"] == "123,6–125,5" for x in r["bune"]))


if __name__ == "__main__":
    unittest.main()
