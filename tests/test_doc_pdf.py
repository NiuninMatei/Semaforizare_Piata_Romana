"""Teste pentru exportul PDF al documentației (`romana.doc_pdf`): ancorele titlurilor, listele, adresele web, numerele
și „§” care nu se rup, nodurile de text, formulele (LaTeX → MathML), diagrama arhitecturii (Mermaid → SVG, cu așezarea
ei), semnele-loc și paza lor la granița cu codul, controlul de la capăt și oprirea la tot ce exportul nu știe desena.
Testele sunt rapide: fără Chrome, fără rețea, fără fonturi; citesc doar `docs/DOCUMENTATIE.md` din depozit, iar
tipărirea e înlocuită cu o dublură.

Rulare:  set PYTHONPATH=src && python -m unittest tests.test_doc_pdf
"""
import contextlib
import copy
import io
import re
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock
from urllib.parse import unquote

from romana import doc_pdf as dp
from romana.common import ROOT

DOC = ROOT / "docs" / "DOCUMENTATIE.md"
MINUS, SUMA, ELL, PUNCT = "\u2212", "\u2211", "\u2113", "\u22c5"

# Cele 29 de formule ale documentației (§ 5.1, § 7.1, § 7.4), în ordinea lor.
FORMULE = [
    r"T_o", r"o", r"U_d", r"d", r"\sum T", r"S_{od}", r"w \cdot p_{od}", r"p", r"w = 2",
    r"r_t = -\frac{1}{100}\left(\sum_{\ell} q_\ell(t) + \sum_{c} p_c(t) + b(t)\right)",
    r"r_t", r"t", r"q_\ell", r"\ell", r"p_c", r"c", r"b", r"b", r"\sum_\ell q_\ell", r"\sum_\ell q_\ell", r"u",
    r"r_t = -\frac{1}{100}\left(\sum_{\ell} q_\ell + \sum_{u} q_u + \sum_{c} p_c + b\right)",
    r"C_0 = \frac{1{,}5L + 5}{1 - Y}", r"L", r"Y = \sum_i y_i", r"i", r"y_i", r"y_i",
    r"\sum (\text{coadă amonte} - \text{coadă aval})",
]
SUMA_MO = f'<mo movablelimits="true" lspace="0">{SUMA}</mo>'
PAR = '<mo stretchy="false">{}</mo>'
# MathML-ul așteptat, scris de mână, pentru cele cinci formule reprezentative.
REPREZENTATIVE = {
    r"r_t = -\frac{1}{100}\left(\sum_{\ell} q_\ell(t) + \sum_{c} p_c(t) + b(t)\right)":
        '<math display="inline"><mrow><msub><mi>r</mi><mi>t</mi></msub><mo>=</mo>'
        f'<mo form="prefix">{MINUS}</mo><mfrac><mn>1</mn><mn>100</mn></mfrac>'
        '<mrow><mo fence="true" stretchy="true">(</mo><mrow>'
        f'<munder>{SUMA_MO}<mi>{ELL}</mi></munder><msub><mi>q</mi><mi>{ELL}</mi></msub>'
        f'{PAR.format("(")}<mi>t</mi>{PAR.format(")")}<mo>+</mo>'
        f'<munder>{SUMA_MO}<mi>c</mi></munder><msub><mi>p</mi><mi>c</mi></msub>'
        f'{PAR.format("(")}<mi>t</mi>{PAR.format(")")}<mo>+</mo>'
        f'<mi>b</mi>{PAR.format("(")}<mi>t</mi>{PAR.format(")")}'
        '</mrow><mo fence="true" stretchy="true">)</mo></mrow></mrow></math>',
    r"C_0 = \frac{1{,}5L + 5}{1 - Y}":
        '<math display="inline"><mrow><msub><mi>C</mi><mn>0</mn></msub><mo>=</mo><mfrac>'
        '<mrow><mn>1,5</mn><mi>L</mi><mo>+</mo><mn>5</mn></mrow>'
        f'<mrow><mn>1</mn><mo>{MINUS}</mo><mi>Y</mi></mrow></mfrac></mrow></math>',
    r"Y = \sum_i y_i":
        f'<math display="inline"><mrow><mi>Y</mi><mo>=</mo><munder>{SUMA_MO}<mi>i</mi></munder>'
        '<msub><mi>y</mi><mi>i</mi></msub></mrow></math>',
    r"\sum (\text{coadă amonte} - \text{coadă aval})":
        f'<math display="inline"><mrow>{SUMA_MO}{PAR.format("(")}<mtext>coadă amonte</mtext><mo>{MINUS}</mo>'
        f'<mtext>coadă aval</mtext>{PAR.format(")")}</mrow></math>',
    r"w \cdot p_{od}":
        f'<math display="inline"><mrow><mi>w</mi><mo>{PUNCT}</mo>'
        '<msub><mi>p</mi><mrow><mi>o</mi><mi>d</mi></mrow></msub></mrow></math>',
}


def pagina(text: str) -> str:
    """Pagina HTML a unui document mic, cu imaginile citite din docs/."""
    return dp.html_documentatie(text, ROOT / "docs")


def corp(text: str) -> str:
    return re.search(r"<body>(.*)</body>", pagina(text), re.S).group(1)


def diagrama_doc() -> str:
    """Sursa Mermaid a diagramei arhitecturii, din documentația adevărată."""
    _, _, diagrame = dp.semne_loc(DOC.read_text(encoding="utf-8"))
    return diagrame[0][0]


class TestAncora(unittest.TestCase):
    def test_ca_pe_github(self):
        self.assertEqual(dp.ancora("5. Puntea cameră → simulare", "-"), "5-puntea-cameră--simulare")
        self.assertEqual(dp.ancora("Anexa_A: Tabel-ul ÎNTREG", "-"), "anexa_a-tabel-ul-întreg")
        self.assertEqual(dp.ancora("  Ce e dovedit, ce e retras  ", "-"), "ce-e-dovedit-ce-e-retras")


class TestListeCaGithub(unittest.TestCase):
    def test_paragraf_de_continuare(self):
        self.assertEqual(dp.liste_ca_github("- a\n\n  continuare\n- b"), "- a\n\n    continuare\n\n- b")

    def test_tabel_de_continuare(self):
        self.assertEqual(dp.liste_ca_github("- a\n\n  | x |\n  |---|\n  | 1 |"),
                         "- a\n\n    | x |\n    |---|\n    | 1 |")

    def test_lista_numerotata(self):
        self.assertEqual(dp.liste_ca_github("1. a\n\n   b"), "1. a\n\n    b")

    def test_neatinse(self):
        for text in ["- a\n\n  ```\n  cod\n  ```", "- a\n\n  [^x]: nota", "- a\n\n  <div>x</div>", "- a\n\n    deja",
                     "Un paragraf.\n\nAltul, fără liste.\n"]:
            with self.subTest(text=text):
                self.assertEqual(dp.liste_ca_github(text), text)


class TestAdresa(unittest.TestCase):
    def test_capatul(self):
        for text, asteptat in [("https://x.ro/a.", "https://x.ro/a"), ("https://x.ro/a,", "https://x.ro/a"),
                               ("https://x.ro/a”", "https://x.ro/a"), ("https://x.ro/a»", "https://x.ro/a"),
                               ("https://x.ro/a)", "https://x.ro/a"),
                               ("https://ro.wikipedia.org/wiki/Foo_(bar)", "https://ro.wikipedia.org/wiki/Foo_(bar)"),
                               ("https://x.ro/a/b", "https://x.ro/a/b")]:
            with self.subTest(text=text):
                self.assertEqual(dp.adresa(text), asteptat)


class TestTextFaraRuperi(unittest.TestCase):
    def test_numere_si_paragrafe(self):
        for text, asteptat in [("10 641", "10&nbsp;641"), ("1 2345", "1 2345"), ("12/14/12", "12/14/12"),
                               ("§ 9.10", "§&nbsp;9.10"), ("§§ 4", "§§&nbsp;4"), ("1 234 567", "1&nbsp;234&nbsp;567"),
                               ("12 + 14 + 3 × 5 = 53 s", "12&nbsp;+ 14&nbsp;+ 3&nbsp;× 5&nbsp;= 53 s"),
                               ("1536 × 700", "1536&nbsp;× 700"), (f"5 {MINUS} 2", f"5&nbsp;{MINUS} 2"),
                               ("a + 1", "a + 1"), ("2 + b", "2 + b")]:
            with self.subTest(text=text):
                self.assertEqual(dp.text_fara_ruperi(text), asteptat)


class TestTipar(unittest.TestCase):
    def test_coduri_scurte(self):
        lung = "a-" * 11
        h = f"<p><code>--vtypes</code> <code>abc</code> <code>{lung}</code> x <code>a-b c</code></p>"
        self.assertEqual(dp.coduri_scurte(h), f'<p><code class="scurt">--vtypes</code> <code>abc</code> '
                                              f"<code>{lung}</code> x <code>a-b c</code></p>")
        self.assertIn('<code class="scurt">--versiune</code>', corp("Cu `--versiune` aici.\n"))
        self.assertIn('<pre><code class="language-bat">', corp("```bat\na-b\n```\n"))

    def test_reguli_css(self):
        for regula in ["code.scurt { white-space: nowrap; }", "p:has(+ table), p:has(+ ul), p:has(+ ol)",
                       ":is(ul, ol):has(> li > p) > li:not(:has(> p))", 'math { font-family: "Cambria Math", math; }']:
            self.assertIn(regula, dp.CSS)


class TestHtmlCaGithub(unittest.TestCase):
    def test_noduri_de_text(self):
        for h, asteptat in [
                ("<p>vezi https://x.ro/a.</p>", '<p>vezi <a href="https://x.ro/a">https://x.ro/a</a>.</p>'),
                ("<pre><code>https://x.ro 10 641</code></pre>", "<pre><code>https://x.ro 10 641</code></pre>"),
                ("<p><code>10 641</code></p>", "<p><code>10 641</code></p>"),
                ('<p><a href="https://y.ro">https://y.ro</a></p>', '<p><a href="https://y.ro">https://y.ro</a></p>'),
                ('<p><img alt="10 641" src="a.png"> 10 641</p>', '<p><img alt="10 641" src="a.png"> 10&nbsp;641</p>'),
                ("<p>http:// singur</p>", "<p>http:// singur</p>")]:
            with self.subTest(html=h):
                self.assertEqual(dp.html_ca_github(h), asteptat)


class TestFormule(unittest.TestCase):
    def test_toate_formulele_documentatiei(self):
        for latex in FORMULE:
            with self.subTest(latex=latex):
                m = dp.latex_mathml(latex)
                self.assertTrue(m.startswith('<math display="inline">') and m.endswith("</math>"))
                self.assertNotIn("\\", m)
                ET.fromstring(m)                                   # MathML bine format

    def test_reprezentative_exact(self):
        for latex, asteptat in REPREZENTATIVE.items():
            with self.subTest(latex=latex):
                self.assertEqual(dp.latex_mathml(latex), asteptat)

    def test_forme_simple(self):
        self.assertEqual(dp.latex_mathml("T_o"), '<math display="inline"><msub><mi>T</mi><mi>o</mi></msub></math>')
        self.assertIn("<msub><mi>S</mi><mrow><mi>o</mi><mi>d</mi></mrow></msub>", dp.latex_mathml("S_{od}"))
        self.assertIn("<mn>1,5</mn>", dp.latex_mathml("1{,}5"))
        self.assertEqual(dp.latex_mathml(r"\ell"), f'<math display="inline"><mi>{ELL}</mi></math>')

    def test_minusul(self):
        self.assertIn(f"<mo>{MINUS}</mo>", dp.latex_mathml("1 - Y"))
        self.assertNotIn("form=", dp.latex_mathml("1 - Y"))
        self.assertIn(f'<mo>=</mo><mo form="prefix">{MINUS}</mo><mfrac>', dp.latex_mathml(r"x = -\frac{1}{2}"))
        self.assertIn(f'<mo form="prefix">{MINUS}</mo>', dp.latex_mathml("-x"))
        self.assertNotIn("-", dp.latex_mathml("a - b").replace("<math", "").replace("form=", ""))

    def test_parantezele(self):
        m = dp.latex_mathml(r"\left(a\right) (b)")
        self.assertEqual(m.count('stretchy="true"'), 2)
        self.assertEqual(m.count('stretchy="false"'), 2)

    def test_textul(self):
        self.assertIn("<mtext>coadă amonte</mtext>", dp.latex_mathml(r"\text{coadă amonte}"))
        self.assertIn("<mtext>a&lt;b</mtext>", dp.latex_mathml(r"\text{a<b}"))

    def test_suma(self):
        self.assertIn(f"<munder>{SUMA_MO}<mi>{ELL}</mi></munder>", dp.latex_mathml(r"\sum_\ell q_\ell"))
        self.assertIn(SUMA_MO, dp.latex_mathml(r"\sum T"))

    def test_determinist(self):
        self.assertEqual([dp.latex_mathml(f) for f in FORMULE], [dp.latex_mathml(f) for f in FORMULE])


class TestOprireaLaNecunoscut(unittest.TestCase):
    def test_formule_necunoscute(self):
        for latex, in_mesaj in [(r"\alpha + 1", r"\alpha"), (r"\sqrt{2}", r"\sqrt"), ("x^2", "^"),
                                (r"\left[ a \right]", r"\left["), (r"\frac{1}{2", "}"), (r"\frac{1}", "devreme"),
                                ("a < b", "<"), ("ă + 1", "ă"), (r"\,", r"\,"), (r"\{", r"\{"), ("x_1_2", "_"),
                                (r"\left( a", "devreme"), (r"a \right)", r"\right"), (r"\text{a{b}c}", r"\text"),
                                ("b|c", "|"), ("", "goală")]:
            with self.subTest(latex=latex):
                with self.assertRaises(dp.SursaNecunoscuta) as e:
                    dp.latex_mathml(latex)
                self.assertIn(in_mesaj, str(e.exception))

    def test_mermaid_necunoscut(self):
        for text in ["graph TD\n  A --> B", 'flowchart LR\n  A["a"] --- B["b"]', 'flowchart LR\n  A(("x"))',
                     'flowchart LR\n  A["a"]\n  click A', 'flowchart LR\n  A["a"]\n  style A fill:#f00',
                     'flowchart LR\n  A["a"] --> B', 'flowchart LR\n  A["a <b>x</b>"]',
                     'flowchart LR\n  A["a #35; b"]', 'flowchart LR\n  A["a"] -->|x &amp; y| B["b"]',
                     'flowchart LR\n  subgraph S1["s"]\n    A["a"]\n  end\n  subgraph S2["t"]\n    A\n  end',
                     'flowchart LR\n  subgraph S1["s"]\n    subgraph S2["t"]\n      A["a"]\n    end\n  end',
                     'flowchart LR\n  subgraph S1["s"]\n    A["a"]', 'flowchart LR\n  end', "",
                     'flowchart LR\n  A["a"] --> B["b"]\n  A --> B', 'flowchart LR\n  A["a"]\n  A["b"]']:
            with self.subTest(text=text):
                with self.assertRaises(dp.SursaNecunoscuta):
                    dp.mermaid(text)

    def test_mermaid_primit(self):
        d = dp.mermaid('flowchart LR\n\n  %% un comentariu\n  A["a<br/>b"] --> B[("c")]\n')
        self.assertEqual(d["noduri"]["A"]["eticheta"], "a<br/>b")
        self.assertEqual(d["noduri"]["B"]["forma"], "cilindru")

    def test_blocuri_care_opresc(self):
        for text in ["```math\nx\n```\n", "Text cu $$x$$ aici.\n", "Preț: 5 $ și 6 $.\n",
                     "```mermaid\nflowchart LR\n  A[\"a\"]\n```\n", "~~~mermaid\nflowchart LR\n~~~\n",
                     "Text\n```mermaid\nflowchart LR\n```\n", "```mermaid\nflowchart LR\n"]:
            with self.subTest(text=text):
                with self.assertRaises(dp.SursaNecunoscuta):
                    pagina(text)

    def test_main_spune_randul_si_nu_scrie(self):
        with tempfile.TemporaryDirectory() as d:
            sursa, iesire = Path(d) / "doc.md", Path(d) / "doc.html"
            sursa.write_text("# Titlu\n\nUn rând.\n\nFormula $\\alpha + 1$ aici.\n", encoding="utf-8")
            with self.assertRaises(SystemExit) as e:
                dp.main(["--sursa", str(sursa), "--doar-html", str(iesire)])
            self.assertIn("rândul 5", str(e.exception.code))
            self.assertIn("\\alpha", str(e.exception.code))
            self.assertFalse(iesire.exists())


class TestSemneLoc(unittest.TestCase):
    def test_formule_cu_randul(self):
        text, formule, diagrame = dp.semne_loc("x\n$a$ și $b_1$, apoi `$c$`.\n")
        self.assertEqual(formule, [("a", 2), ("b_1", 2)])
        self.assertEqual(diagrame, [])
        self.assertNotIn("$a$", text)
        self.assertIn("`$c$`", text)

    def test_nu_sunt_formule(self):
        for text in ["5 $ și 6 $", "$x$2", "$ x$", "$x $", "$a$$b$", "cod `$a$` aici", "``x $b$``"]:
            with self.subTest(text=text):
                self.assertEqual(dp.semne_loc(text)[1], [])

    def test_codul_din_rand_ramane_cod(self):
        h = corp("Cod: `$a$` și `` x $b$ `` aici.\n")
        self.assertIn("<code>$a$</code>", h)
        self.assertIn("<code>x $b$</code>", h)
        self.assertNotIn("<math", h)

    def test_dolarul_scapat(self):
        h = corp("Costă \\$5 și \\$6.\n")
        self.assertNotIn("<math", h)
        self.assertIn("Costă &#36;5 și &#36;6.", h)

    def test_paza_in_cod(self):
        """Codul pe care semnele-loc nu-l recunosc (gardul cu 4 spații dintr-o listă, blocul indentat) rămâne cod."""
        h = corp("- element\n\n    ```\n    $a$\n    ```\n\nParagraf.\n\n    $b$ în cod indentat\n")
        self.assertNotIn("<math", h)
        self.assertIn("$a$", h)
        self.assertIn("<pre><code>$b$ în cod indentat", h)

    def test_semn_in_atribut_opreste(self):
        for text in ["Vezi https://x.ro/$a$ acum.\n", "![imaginea $x$](a.png)\n"]:
            with self.subTest(text=text):
                with self.assertRaises(dp.SursaNecunoscuta):
                    pagina(text)

    def test_sursa_cu_semne_private(self):
        with self.assertRaises(dp.SursaNecunoscuta):
            dp.semne_loc("text \ue000 0")

    def test_pune_la_loc_cere_o_data(self):
        with self.assertRaises(dp.SursaNecunoscuta):
            dp.pune_la_loc("<p>\ue0000\ue001 \ue0000\ue001</p>", [("a", 1)], [])
        with self.assertRaises(dp.SursaNecunoscuta):
            dp.pune_la_loc("<p>nimic</p>", [("a", 1)], [])

    def test_formule_in_tabel_nota_si_rand(self):
        h = corp("| a | b |\n|---|---|\n| $x_1$ | 2 |\n\nText[^n] cu $a$ și $b$.\n\n[^n]: Nota cu $y$.\n")
        self.assertRegex(h, r"<td><math ")
        self.assertRegex(h, r'(?s)<div class="footnote">.*<math ')
        self.assertEqual(h.count("<math "), 4)

    def test_diagrama_singura_in_paragraf(self):
        text, _, diagrame = dp.semne_loc('a\n\n  ```mermaid\nflowchart LR\n  A["x"]\n  ```\n\nb')
        self.assertEqual(text, "a\n\n  \ue0020\ue003\n\nb")
        self.assertEqual(diagrame, [('flowchart LR\n  A["x"]', 3)])

    def test_baza(self):
        self.assertRegex(pagina("x\n"), r'<base href="file:///[^"]*/">')


class TestDiagrama(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sursa = diagrama_doc()
        cls.d = dp.mermaid(cls.sursa)

    def test_inventarul(self):
        d = self.d
        self.assertEqual(d["directie"], "LR")
        self.assertEqual(len(d["noduri"]), 9)
        self.assertEqual(len(d["subgrafuri"]), 5)
        self.assertEqual(len(d["muchii"]), 11)
        self.assertEqual(sum(1 for m in d["muchii"] if m["eticheta"]), 4)
        self.assertEqual(sum(1 for m in d["muchii"] if m["dubla"]), 1)
        self.assertEqual(sum(1 for n in d["noduri"].values() if n["forma"] == "cilindru"), 2)

    def test_asezarea_se_potriveste(self):
        self.assertEqual(dp.asezare_potrivita(self.d, dp.ASEZARE), [])

    def test_svg(self):
        svg = dp.diagrama_svg(self.d, dp.ASEZARE)
        ET.fromstring(svg)
        texte = re.findall(r"<text [^>]*>([^<]*)</text>", svg)
        for n in self.d["noduri"].values():
            for r in re.split(r"<br\s*/?>", n["eticheta"]):
                self.assertIn(r.replace("&", "&amp;"), texte)
        for s in self.d["subgrafuri"].values():
            self.assertIn(s["eticheta"], texte)
        for m in self.d["muchii"]:
            if m["eticheta"]:
                self.assertIn(m["eticheta"], " ".join(texte))
            self.assertIn(f'data-de="{m["de"]}" data-la="{m["la"]}"', svg)
        for nid in self.d["noduri"]:
            self.assertIn(f'data-id="{nid}"', svg)
        cuvinte_svg = sorted(w for t in texte for w in t.split())
        cuvinte_sursa = sorted(w for n in self.d["noduri"].values() for r in re.split(r"<br\s*/?>", n["eticheta"])
                               for w in r.split())
        cuvinte_sursa += [w for s in self.d["subgrafuri"].values() for w in s["eticheta"].split()]
        cuvinte_sursa += [w for m in self.d["muchii"] if m["eticheta"] for w in m["eticheta"].split()]
        self.assertEqual(cuvinte_svg, sorted(cuvinte_sursa))       # aceleași cuvinte, nimic în plus

    def test_formele_si_varfurile(self):
        """Cilindrii sursei se desenează ca cilindri, restul ca dreptunghiuri; fiecare săgeată are vârf la capăt, iar
        doar săgeata dublă („<-->”) are vârf și la plecare."""
        svg = dp.diagrama_svg(self.d, dp.ASEZARE)
        for nid, n in self.d["noduri"].items():
            grup = re.search(f'<g class="nod" data-id="{nid}">(.*?)</g>', svg, re.S).group(1)
            with self.subTest(nod=nid):
                self.assertEqual(grup.startswith("<path"), n["forma"] == "cilindru")
        for m in self.d["muchii"]:
            grup = re.search(f'<g class="muchie" data-de="{m["de"]}" data-la="{m["la"]}">(.*?)</g>', svg, re.S).group(1)
            with self.subTest(muchie=(m["de"], m["la"])):
                self.assertIn('marker-end="url(#diagrama-varf)"', grup)
                self.assertEqual("marker-start=" in grup, m["dubla"])

    def test_diagrama_lipita_de_text(self):
        """Diagrama trebuie să stea singură, între rânduri goale; lipită de un paragraf, oprește exportul."""
        bloc = f"```mermaid\n{self.sursa}\n```"
        self.assertEqual(corp(f"Sus.\n\n{bloc}\n\nJos.\n").count('<figure class="diagrama">'), 1)
        for text in [f"Text lipit\n{bloc}\n", f"- element\n  {bloc}\n"]:
            with self.subTest(text=text[:12]):
                with self.assertRaises(dp.SursaNecunoscuta):
                    pagina(text)
        for h in ["<li>\ue0020\ue003</li>", "<p>\ue0020\ue003 x</p>", "<p><code>\ue0020\ue003</code></p>"]:
            with self.subTest(html=h):
                with self.assertRaises(dp.SursaNecunoscuta):
                    dp.pune_la_loc(h, [], [(self.sursa, 3)])

    def test_muchie_noua_ori_pierduta(self):
        with self.assertRaises(dp.SursaNecunoscuta):
            dp.diagrama(self.sursa + "\n  CAM --> UI", 325)
        d = copy.deepcopy(self.d)
        d["muchii"].pop()
        self.assertTrue(dp.asezare_potrivita(d, dp.ASEZARE))

    def test_eticheta_mai_lunga(self):
        """Eticheta cea mai strâmtă (camera) încape azi; cu ≈10% mai lungă, nu mai încape."""
        d = copy.deepcopy(self.d)
        rand, rest = d["noduri"]["CAM"]["eticheta"].split("<br/>", 1)
        lung = rand
        while dp.latime_text(lung) < 1.1 * dp.latime_text(rand):
            lung += "a"
        d["noduri"]["CAM"]["eticheta"] = f"{lung}<br/>{rest}"
        self.assertIn("textul nodului CAM nu încape în cutia lui", dp.asezare_potrivita(d, dp.ASEZARE))

    def test_cutie_stransa(self):
        a = copy.deepcopy(dp.ASEZARE)
        x, y, w, h = a["noduri"]["CAM"]
        a["noduri"]["CAM"] = (x + 15, y, w - 15, h)                # aceeași margine dreaptă, cu 15 unități mai îngustă
        self.assertEqual(dp.asezare_potrivita(self.d, a), ["textul nodului CAM nu încape în cutia lui"])

    def test_geometria(self):
        def cu(fel, cheie, valoare):
            a = copy.deepcopy(dp.ASEZARE)
            a[fel][cheie] = valoare
            return " | ".join(dp.asezare_potrivita(self.d, a))
        x, y, w, h = dp.ASEZARE["noduri"]["YOLO"]
        self.assertIn("nu pleacă ori nu sosește", cu("noduri", "YOLO", (x + 20, y, w, h)))
        self.assertIn("orizontale ori verticale", cu("muchii", ("CAM", "YOLO"), [(152, 62), (192, 70)]))
        self.assertIn("trece prin nodul SUMO", cu("muchii", ("JSON", "EST"), [(530, 130), (530, 232), (162, 232)]))
        self.assertIn("iese din desen", cu("noduri", "RL", (566, 300, 200, 54)))
        self.assertIn("se suprapun", cu("noduri", "UI", (330, 120, 200, 34)))
        a = copy.deepcopy(dp.ASEZARE)
        a["directie"] = "TD"
        self.assertTrue(any("direcția" in p for p in dp.asezare_potrivita(self.d, a)))

    def test_ruperea_etichetei(self):
        a = copy.deepcopy(dp.ASEZARE)
        a["rupte"][("SUMO", "UI")] = ["starea simulării", "ce verde urmează"]
        self.assertTrue(dp.asezare_potrivita(self.d, a))
        with self.assertRaises(dp.SursaNecunoscuta):
            dp.diagrama_svg(self.d, a)

    def test_latimea_literelor(self):
        self.assertAlmostEqual(dp.latime_text("Camera Webcam România"), 128.315, places=3)
        with self.assertRaises(dp.SursaNecunoscuta):
            dp.latime_text("α")

    def test_ramificatia(self):
        """Săgețile JSON → EST și JSON → SUMO pleacă din același loc și merg una peste alta până deasupra lui SUMO:
        acolo, la (251, 160), unde se despart, desenul are un punct; e singura ramificație a desenului și stă pe
        ambele drumuri."""
        self.assertEqual(dp.ramificatii(self.d, dp.ASEZARE), [(251, 160)])
        svg = dp.diagrama_svg(self.d, dp.ASEZARE)
        self.assertEqual(re.findall(r'<circle class="ramificatie" cx="([^"]+)" cy="([^"]+)" r="3"', svg),
                         [("251", "160")])
        self.assertLess(svg.index("<circle"), svg.index('<g class="nod"'))      # peste săgeți, sub cutii
        for la in ("EST", "SUMO"):
            drum = dp.ASEZARE["muchii"][("JSON", la)]
            with self.subTest(la=la):
                self.assertTrue(any(min(p[0], q[0]) <= 251 <= max(p[0], q[0]) and
                                    min(p[1], q[1]) <= 160 <= max(p[1], q[1]) for p, q in zip(drum, drum[1:])))

    def test_ramificatia_pe_drumuri(self):
        r = dp._ramificatie
        self.assertEqual(r([(0, 0), (0, 10), (-50, 10)], [(0, 0), (0, 10), (-20, 10), (-20, 30)]), (-20, 10))
        self.assertEqual(r([(0, 0), (0, 10), (-20, 10), (-20, 30)], [(0, 0), (0, 10), (-50, 10)]), (-20, 10))
        self.assertEqual(r([(0, 0), (0, 10), (-50, 10)], [(0, 0), (0, 10), (30, 10)]), (0, 10))
        self.assertEqual(r([(0, 0), (0, 30)], [(0, 0), (0, 10), (20, 10)]), (0, 10))
        self.assertIsNone(r([(0, 0), (0, 10)], [(0, 0), (10, 0)]))           # se despart chiar de la plecare
        self.assertIsNone(r([(0, 0), (0, 10)], [(5, 0), (5, 10)]))           # pleacă din locuri diferite
        a = copy.deepcopy(dp.ASEZARE)
        a["muchii"][("JSON", "SUMO")] = [(540, 130), (540, 170), (251, 170), (251, 210)]
        self.assertEqual(dp.ramificatii(self.d, a), [])
        self.assertNotIn("<circle", dp.diagrama_svg(self.d, a))


class TestDocumentatiaAdevarata(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = DOC.read_text(encoding="utf-8")
        cls.html = pagina(cls.text)

    def test_legaturile_interne_au_tinta(self):
        ids = re.findall(r'\bid="([^"]+)"', self.html)
        tinte = re.findall(r'href="#([^"]+)"', self.html)
        self.assertGreater(len(tinte), 16)
        self.assertEqual(sorted(set(tinte) - set(ids)), [])

    def test_id_uri_unice(self):
        ids = re.findall(r'\bid="([^"]+)"', self.html)
        self.assertEqual(len(ids), len(set(ids)))
        self.assertFalse([i for i in ids if re.search(r"_\d+$", i)])

    def test_notele_alaturate(self):
        self.assertNotIn('</a></sup><sup id="fnref', self.html)          # două note lipite, fără virgulă
        self.assertEqual(self.html.count('</sup><sup>,</sup><sup id="fnref'), self.text.count("<sup>,</sup>"))

    def test_formulele_si_diagrama(self):
        _, formule, diagrame = dp.semne_loc(self.text)
        self.assertGreaterEqual(len(formule), 28)
        self.assertEqual(self.html.count("<math "), len(formule))
        self.assertEqual(self.html.count('<figure class="diagrama">'), len(diagrame))
        self.assertEqual(dp.latex_ramas(self.html), [])
        self.assertNotIn("language-mermaid", self.html)
        self.assertNotIn("flowchart", self.html)

    def test_determinist(self):
        self.assertEqual(pagina(self.text), self.html)


class TestMain(unittest.TestCase):
    def test_doar_html_fara_chrome_si_fara_fonturi(self):
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(dp, "font_matematic", side_effect=AssertionError("fără fonturi")), \
                mock.patch.object(dp.subprocess, "run", side_effect=AssertionError("fără Chrome")), \
                contextlib.redirect_stdout(io.StringIO()):
            sursa, iesire = Path(d) / "doc.md", Path(d) / "doc.html"
            sursa.write_text("Formula $r_t$.\n", encoding="utf-8")
            dp.main(["--sursa", str(sursa), "--doar-html", str(iesire)])
            self.assertIn("<math ", iesire.read_text(encoding="utf-8"))

    def _tipareste(self, argv, font=True, versiune=None):
        """Rulează `main` cu o dublură a lui Chrome; întoarce argumentele tipăririi (ori None, dacă n-a tipărit)."""
        apel = {}

        def run(argumente, **_):
            pagina_tmp = Path(unquote(argumente[-1].removeprefix("file:///")))
            apel["argumente"], apel["pagina"] = argumente, pagina_tmp
            apel["html"] = pagina_tmp.read_text(encoding="utf-8")

        with tempfile.TemporaryDirectory() as d:
            chrome = Path(d) / "chrome.exe"
            chrome.write_bytes(b"")
            with mock.patch.object(dp, "CHROME", [chrome]), \
                    mock.patch.object(dp, "font_matematic", return_value=font), \
                    mock.patch.object(dp, "versiune_chrome", return_value=versiune), \
                    mock.patch.object(dp.subprocess, "run", side_effect=run), \
                    contextlib.redirect_stdout(io.StringIO()):
                dp.main(argv)
        return apel

    def test_fara_parametri(self):
        """Fără parametri: sursa și PDF-ul din docs/, ca înainte; pagina temporară nu mai stă în docs/."""
        apel = self._tipareste([])
        self.assertIn(f"--print-to-pdf={(dp.DOCS / 'DOCUMENTATIE.pdf').resolve()}", apel["argumente"])
        self.assertFalse(apel["pagina"].resolve().is_relative_to(dp.DOCS.resolve()))
        self.assertFalse((dp.DOCS / "_documentatie_tmp.html").exists())
        self.assertIn("<math ", apel["html"])

    def test_fontul_si_versiunea_inaintea_lui_chrome(self):
        with tempfile.TemporaryDirectory() as d:
            sursa = Path(d) / "doc.md"
            sursa.write_text("Formula $r_t$.\n", encoding="utf-8")
            argv = ["--sursa", str(sursa), "--iesire", str(Path(d) / "doc.pdf")]
            with self.assertRaises(SystemExit) as e:
                self._tipareste(argv, font=False)
            self.assertIn("Cambria Math", str(e.exception.code))
            with self.assertRaises(SystemExit) as e:
                self._tipareste(argv, versiune=100)
            self.assertIn("109", str(e.exception.code))
            self.assertTrue(self._tipareste(argv, versiune=157))
            sursa.write_text("Fără formule.\n", encoding="utf-8")
            self.assertTrue(self._tipareste(argv, font=False))


if __name__ == "__main__":
    unittest.main()
