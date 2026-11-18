"""Teste pentru verificatorul de cifre (`romana.verifica_cifre`, TN-11a): fiecare test lucrează pe un document Markdown
mic și pe fișiere CSV/JSON scrise anume, în dosare temporare. La sfârșit, tabelul legăturilor și excepțiile din depozit
sunt citite (doar citite) și verificate pe documentația de acum.

Rulare:  set PYTHONPATH=src && python -m unittest tests.test_verifica_cifre
"""
import contextlib
import io
import json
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


if __name__ == "__main__":
    unittest.main()
