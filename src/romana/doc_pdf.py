"""Exportul documentației în PDF, cu pagini numerotate: docs/DOCUMENTATIE.md → docs/DOCUMENTATIE.pdf.

Markdown → HTML (pachetul `markdown`: tabele, note de subsol, cuprins), apoi tipărire cu Google Chrome fără
interfață; numerotarea paginilor vine din regulile CSS `@page`. Textul se citește ca pe GitHub: aceleași liste, aceleași
ancore, adresele web ca legături; numerele cu mii și „§” cu numărul lui nu se rup la capăt de rând. Formulele `$…$` se
desenează ca MathML (Chrome, cu fontul Cambria Math), iar diagrama Mermaid a arhitecturii, ca desen SVG făcut din sursa
ei. O formulă ori o diagramă pe care exportul nu știe s-o deseneze îl oprește, cu rândul sursei: niciodată LaTeX ori
Mermaid scris ca text în PDF.

Rulare:  python -m romana.doc_pdf [--sursa DOC.md] [--iesire DOC.pdf] [--baza DOSAR] [--doar-html PAGINA.html]
         (fără parametri: docs/DOCUMENTATIE.md → docs/DOCUMENTATIE.pdf)
"""
from __future__ import annotations

import argparse
import html
import os
import re
import subprocess
import tempfile
import unicodedata
from pathlib import Path

import markdown

from romana.common import ROOT

DOCS = ROOT / "docs"
CHROME = [Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
          Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
          Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")]
CHROME_MINIM = 109                      # de la această versiune, Chrome desenează MathML
CSS = """
@page { size: A4; margin: 18mm 16mm 20mm 16mm;
        @bottom-center { content: "Pagina " counter(page) " din " counter(pages); font: 9pt sans-serif; color: #555; } }
body { font: 10.5pt/1.45 "Segoe UI", Arial, sans-serif; color: #111; }
h1 { font-size: 20pt; margin-top: 0; } h2 { font-size: 15pt; border-bottom: 1px solid #999; padding-bottom: 2px;
     break-before: page; margin-top: 0; } h3 { font-size: 12pt; margin-top: 14pt; }
h2:first-of-type { break-before: auto; }
table { border-collapse: collapse; margin: 6pt 0; font-size: 9pt; width: 100%; break-inside: auto; }
th, td { border: 1px solid #bbb; padding: 3px 5px; vertical-align: top; } th { background: #eee; }
tr { break-inside: avoid; }
code { font-family: Consolas, monospace; font-size: 9pt; background: #f3f3f3; padding: 0 2px; }
pre { background: #f3f3f3; padding: 6px; font-size: 8.5pt; white-space: pre-wrap; }
img { max-width: 100%; } blockquote { color: #333; border-left: 3px solid #ccc; margin-left: 0; padding-left: 8px; }
.footnote { font-size: 8.5pt; }
h3, h4 { break-after: avoid; page-break-after: avoid; }
math { font-family: "Cambria Math", math; }
figure.diagrama { margin: 8pt 0; break-inside: avoid; } figure.diagrama svg { width: 100%; height: auto; }
:is(ul, ol):has(> li > p) > li:not(:has(> p)) { margin: 1em 0; }
p:has(+ table), p:has(+ ul), p:has(+ ol) { break-after: avoid; }
code.scurt { white-space: nowrap; }
"""
# Ultimele trei reguli: o listă cu elemente despărțite de rânduri goale are toate elementele la fel de depărtate, ca pe
# GitHub; rândul care anunță un tabel ori o listă nu rămâne singur la capăt de pagină; un cod scurt cu cratimă
# (`coduri_scurte`) nu se rupe pe două rânduri.


def ancora(text: str, sep: str) -> str:
    """Ancora unui titlu, ca pe GitHub, unde merg legăturile documentației: litere mici, cu diacriticele păstrate,
    fără semnele de punctuație (rămân literele, cifrele, cratima și liniuța de subliniere), cu fiecare spațiu făcut
    cratimă, fără strângerea cratimelor."""
    return "".join(sep if c == " " else c for c in text.strip().lower()
                   if c in " -_" or unicodedata.category(c)[0] in "LNM")


_ELEMENT = re.compile(r" {0,3}(?:[-*+]|\d{1,9}[.)]) {1,4}(?=\S)")      # marcajul unui element de listă
_GARD = re.compile(r" {0,3}(```|~~~)")                                     # începutul unui bloc de cod îngrădit
_ETICHETA = re.compile(r"(<[^>]*>)")
_NUMAR = re.compile(r"(?<=\d) (?=\d{3}(?!\d))")                            # spațiul dintre grupele de cifre
_PARAGRAF = re.compile(r"(§§?) (?=\d)")                                    # „§” ori „§§” urmat de număr
_SEMN_INTRE_CIFRE = re.compile(r"(?<=\d) (?=[+−×=] \d)")         # „12 + 14”, „3 × 5 = 15”
_COD_SCURT = re.compile(r"<code>([^<\s]{1,20})</code>")                    # cod scurt, fără spații
_ADRESA = re.compile(r"https?://(?:[^\s<>\"&]|&amp;)+")                    # o adresă web; „&” doar ca „&amp;”
_SEMNE_FINALE = ".,;:!?\"'„”“«»‘’"


def liste_ca_github(text: str) -> str:
    """Listele, citite ca pe GitHub (CommonMark), pentru biblioteca `markdown`, care cere 4 spații de indentare.

    Conținutul unui element de listă stă la coloana de după marcaj (2 pentru „- ”). GitHub ține în element blocurile
    de după un rând gol indentate cel puțin până la acea coloană; biblioteca le ține doar de la 4 spații, iar altfel
    le scoate din listă și lipește de ultimul lor rând elementul care urmează. Aici se mută la dreapta, cu cât lipsește
    până la 4, doar aceste blocuri de continuare (paragrafe și tabele indentate cu mai puțin de 4 spații) și se pune un
    rând gol între un bloc mutat și elementul care îl urmează direct. Blocurile de cod îngrădite, notele de subsol,
    HTML-ul brut, blocurile indentate deja cu 4 spații și restul textului rămân neatinse."""
    rez, col, mut, gol, gard = [], None, 0, True, ""
    for rand in text.split("\n"):
        if gard:                                               # înăuntrul unui bloc de cod îngrădit
            gard = "" if rand.lstrip().startswith(gard) else gard
            rez.append(rand)
            continue
        indent = len(rand) - len(rand.lstrip(" "))
        element, cod = _ELEMENT.match(rand), _GARD.match(rand)
        if cod:
            gard, col, mut = cod.group(1), None, 0
        elif not rand.strip():
            mut = 0
        elif element and (col is None or indent < col):        # un element nou al listei de la margine
            if mut:
                rez.append("")
            col, mut = element.end(), 0
        elif gol and col is not None:                          # primul rând al unui bloc, după un rând gol
            if col <= indent < 4 and not rand.lstrip().startswith(("<", "[^")):
                mut = 4 - col
            elif indent < col:
                col = None
        rez.append(" " * mut + rand if mut else rand)
        gol = not rand.strip()
    return "\n".join(rez)


def adresa(text: str) -> str:
    """Capătul unei adrese web scrise ca text, ca pe GitHub: semnele de punctuație și ghilimelele de la sfârșit nu
    intră în adresă, iar o paranteză închisă de la sfârșit intră doar dacă adresa are și perechea ei deschisă."""
    while text and (text[-1] in _SEMNE_FINALE or text[-1] == ")" and text.count(")") > text.count("(")):
        text = text[:-1]
    return text


def text_fara_ruperi(text: str) -> str:
    """Un nod de text al HTML-ului, fără adresele web din el: spațiul dintre grupele de cifre ale unui număr
    („10 641”), cel de după „§” și cel dinaintea unui „+ − × =” aflat între cifre („12 + 14”: rândul nu începe cu
    „+ 14”) devin spații care nu se rup."""
    return _SEMN_INTRE_CIFRE.sub("&nbsp;", _PARAGRAF.sub(r"\1&nbsp;", _NUMAR.sub("&nbsp;", text)))


def coduri_scurte(html: str) -> str:
    """Codul din rând scurt (cel mult 20 de semne, fără spații) care are o cratimă primește clasa `scurt`, ca să nu
    se rupă la cratimă pe două rânduri („--versiune”)."""
    return _COD_SCURT.sub(lambda m: f'<code class="scurt">{m.group(1)}</code>' if "-" in m.group(1) else m.group(0),
                          html)


def nod_de_text(text: str, cu_legaturi: bool) -> str:
    """Un nod de text al HTML-ului: adresele web scrise ca text devin legături cu textul neschimbat (dacă nodul nu e
    deja într-o legătură), iar restul textului trece prin `text_fara_ruperi`."""
    bucati, poz = [], 0
    for m in _ADRESA.finditer(text) if cu_legaturi else ():
        url = adresa(m.group())
        if url.endswith("://"):                                # doar începutul unei adrese, fără nimic după
            continue
        bucati += [text_fara_ruperi(text[poz:m.start()]), f'<a href="{url}">{url}</a>']
        poz = m.start() + len(url)
    return "".join(bucati) + text_fara_ruperi(text[poz:])


def html_ca_github(html: str) -> str:
    """Trecerea prin nodurile de text ale HTML-ului: împarte HTML-ul în etichete și text, sare peste tot ce stă în
    `pre` și în `code`, lasă etichetele și atributele neatinse și dă fiecare nod de text lui `nod_de_text`."""
    bucati, adanc = _ETICHETA.split(html), {"pre": 0, "code": 0, "a": 0}
    for i, bucata in enumerate(bucati):
        if i % 2:                                              # o etichetă
            m = re.match(r"<(/?)(pre|code|a)\b", bucata)
            if m:
                adanc[m.group(2)] += -1 if m.group(1) else 1
        elif bucata and not adanc["pre"] and not adanc["code"]:
            bucati[i] = nod_de_text(bucata, cu_legaturi=not adanc["a"])
    return "".join(bucati)


# ------------------------------------------------------------------ formulele: LaTeX → MathML

class SursaNecunoscuta(ValueError):
    """O formulă ori o diagramă pe care exportul nu știe s-o deseneze; oprește exportul."""


# Semnele-loc, din zona Unicode privată, puse în locul formulelor și al diagramelor cât trece textul prin Markdown:
# formula k devine „\ue000k\ue001”, diagrama k devine „\ue002k\ue003”.
_F0, _F1, _D0, _D1 = "\ue000", "\ue001", "\ue002", "\ue003"
_PRIVAT = re.compile(r"[\ue000-\ue003]")
_SEMN = re.compile(r"([\ue000\ue002])(\d+)([\ue001\ue003])")
_COD_RAND = re.compile(r"(?<!`)(`+)(?!`).+?(?<!`)\1(?!`)")                # codul din rând, ca în CommonMark
# O formulă, ca pe GitHub: „$” fără „\” ori „$” înainte, fără spațiu după „$”-ul de deschidere și înaintea celui de
# închidere, iar după „$”-ul de închidere nu urmează o cifră ori alt „$”.
_FORMULA = re.compile(r"(?<![\\$])\$(?=[^\s$])([^$\n]*?[^\s$])\$(?![\d$])")
_JETON = re.compile(r"\\text\{[^{}]*\}|\\[A-Za-z]+|\\.|[0-9]+(?:\{,\}[0-9]+)*|\s+|.")
_MINUS = "\u2212"
_OPERATORI = {"+": "+", "-": _MINUS, "=": "=", ",": ","}
_PARANTEZE = "()"
_INAINTEA_UNARULUI = ("<mo>=</mo>", '<mo stretchy="false">(</mo>')     # după ele, „-” e semnul unui număr


class _Formula:
    """Cititorul unei formule: jetoanele ei și locul la care a ajuns."""

    def __init__(self, latex: str):
        self.latex, self.i = latex, 0
        self.jetoane = [j for j in _JETON.findall(latex) if not j.isspace()]

    def gresit(self, ce: str):
        raise SursaNecunoscuta(f"{ce} în formula „{self.latex}”")

    def urm(self) -> str | None:
        return self.jetoane[self.i] if self.i < len(self.jetoane) else None

    def ia(self) -> str:
        j = self.urm()
        if j is None:
            self.gresit("formula se încheie prea devreme")
        self.i += 1
        return j

    def grup(self) -> str:
        """„{…}”: conținutul, ca un singur nod MathML."""
        if self.ia() != "{":
            self.gresit("lipsește „{”")
        noduri = self.sir(capat="}")
        self.ia()
        return _rand(noduri)

    def argument(self) -> str:
        """Argumentul lui „_” ori al lui „\\frac”: un grup ori un singur atom."""
        return self.grup() if self.urm() == "{" else self.atom(fara_indici=True)

    def sir(self, capat: str | None = None) -> list[str]:
        noduri = []
        while self.urm() not in (None, capat, "\\right"):
            nod = self.atom()
            if nod == f"<mo>{_MINUS}</mo>" and (not noduri or noduri[-1] in _INAINTEA_UNARULUI):
                nod = f'<mo form="prefix">{_MINUS}</mo>'           # minusul unar: „= −x”, lipit, ca în LaTeX
            noduri.append(nod)
        if capat and self.urm() != capat:
            self.gresit(f"lipsește „{capat}”")
        return noduri

    def atom(self, fara_indici: bool = False) -> str:
        j = self.ia()
        if j == "{":
            self.i -= 1
            baza = self.grup()
        elif re.fullmatch(r"[A-Za-z]", j):
            baza = f"<mi>{j}</mi>"
        elif j[0].isdigit():
            baza = f"<mn>{j.replace('{,}', ',')}</mn>"
        elif j in _OPERATORI:
            baza = f"<mo>{_OPERATORI[j]}</mo>"
        elif j in _PARANTEZE:
            baza = f'<mo stretchy="false">{j}</mo>'
        elif j == "\\frac":
            baza = f"<mfrac>{self.argument()}{self.argument()}</mfrac>"
        elif j == "\\sum":
            baza = '<mo movablelimits="true" lspace="0">\u2211</mo>'
        elif j == "\\ell":
            baza = "<mi>\u2113</mi>"
        elif j == "\\cdot":
            baza = "<mo>\u22c5</mo>"
        elif j.startswith("\\text{"):
            baza = f"<mtext>{html.escape(j[6:-1], quote=False)}</mtext>"
        elif j == "\\text":
            self.gresit("\\text{…} se scrie aici doar cu text fără acolade")
        elif j == "\\left":
            st = self.ia()
            if st not in _PARANTEZE:
                self.gresit(f"„\\left{st}” nu e știut")
            noduri = self.sir()
            if self.ia() != "\\right":
                self.gresit("lipsește \\right")
            dr = self.ia()
            if dr not in _PARANTEZE:
                self.gresit(f"„\\right{dr}” nu e știut")
            baza = (f'<mrow><mo fence="true" stretchy="true">{st}</mo>{_rand(noduri)}'
                    f'<mo fence="true" stretchy="true">{dr}</mo></mrow>')
        elif j.startswith("\\"):
            self.gresit(f"comanda {j} nu e știută")
        else:
            self.gresit(f"semnul „{j}” nu e știut")
        if fara_indici:
            return baza
        if self.urm() == "_":
            self.ia()
            jos = self.argument()
            return f"<munder>{baza}{jos}</munder>" if "movablelimits" in baza else f"<msub>{baza}{jos}</msub>"
        return baza


def _rand(noduri: list[str]) -> str:
    return noduri[0] if len(noduri) == 1 else f"<mrow>{''.join(noduri)}</mrow>"


def latex_mathml(latex: str) -> str:
    """O formulă din submulțimea LaTeX a documentației (literele, cifrele, „+ - = , ( )”, indicii „_”, `\\frac`,
    `\\sum`, `\\ell`, `\\cdot`, `\\text{…}`, `\\left( … \\right)`) → elementul MathML `<math>`, desenat de Chrome.
    Orice altceva (alte comenzi, exponenți, alte semne) → `SursaNecunoscuta`."""
    c = _Formula(latex)
    noduri = c.sir()
    if c.urm() is not None:
        c.gresit(f"„{c.urm()}” nu are pereche")
    if not noduri:
        c.gresit("formula e goală")
    return f'<math display="inline">{_rand(noduri)}</math>'


def semne_loc(text: str) -> tuple[str, list[tuple[str, int]], list[tuple[str, int]]]:
    """Formulele `$…$` (în afara codului) și blocurile ```` ```mermaid ```` devin semne-loc, ca Markdown-ul și
    `html_ca_github` să nu le atingă; „\\$” din afara codului devine „&#36;” (dolarul scris ca atare, ca pe GitHub).
    Întoarce textul și listele cu formulele și cu diagramele scoase, fiecare cu rândul ei în sursă. Blocul Mermaid
    devine un singur rând, cu indentarea gardului lui. Un bloc ```` ```math ```` oprește exportul."""
    m = _PRIVAT.search(text)
    if m:
        raise SursaNecunoscuta(f"sursa are deja un semn din zona Unicode privată U+E000–U+E003 "
                               f"(rândul {text.count(chr(10), 0, m.start()) + 1})")
    formule, diagrame, rez, gard, bloc = [], [], [], "", None
    for n, rand in enumerate(text.split("\n"), 1):
        if bloc is not None:                                   # înăuntrul unui bloc Mermaid
            if rand.strip() == "```":
                diagrame.append(("\n".join(bloc), inceput))
                rez.append(f"{indent}{_D0}{len(diagrame) - 1}{_D1}")
                bloc = None
            else:
                bloc.append(rand)
            continue
        if gard:                                               # înăuntrul unui alt bloc de cod îngrădit
            gard = "" if rand.lstrip().startswith(gard) else gard
            rez.append(rand)
            continue
        cod = _GARD.match(rand)
        if cod and rand.strip() == "```mermaid":
            bloc, inceput, indent = [], n, rand[:len(rand) - len(rand.lstrip(" "))]
            continue
        if cod and rand.strip().startswith(("```math", "~~~math")):
            raise SursaNecunoscuta(f"blocul ```math nu e știut (rândul {n})")
        if cod:
            gard = cod.group(1)
            rez.append(rand)
            continue

        def formula(f: re.Match) -> str:
            formule.append((f.group(1), n))
            return f"{_F0}{len(formule) - 1}{_F1}"

        bucati, poz = [], 0
        for c in _COD_RAND.finditer(rand):
            bucati += [_FORMULA.sub(formula, rand[poz:c.start()].replace("\\$", "&#36;")), c.group()]
            poz = c.end()
        rez.append("".join(bucati) + _FORMULA.sub(formula, rand[poz:].replace("\\$", "&#36;")))
    if bloc is not None:
        raise SursaNecunoscuta(f"blocul Mermaid de la rândul {inceput} nu se închide")
    return "\n".join(rez), formule, diagrame


def pune_la_loc(html_: str, formule: list[tuple[str, int]], diagrame: list[tuple[str, int]]) -> str:
    """Semnele-loc, înlocuite: fiecare trebuie găsit exact o dată, într-un nod de text. Formula devine `<math>`; în
    `code` ori `pre` (cod pe care GitHub îl arată ca text) se pune la loc textul ei, „$…$”. Diagrama trebuie să fie
    singură în paragraful ei și devine `<figure class="diagrama">` cu desenul SVG. Un semn într-o etichetă ori într-un
    atribut (o adresă, un text alternativ) oprește exportul."""
    bucati, adanc = _ETICHETA.split(html_), {"pre": 0, "code": 0}
    gasite = {(_F0, k): 0 for k in range(len(formule))} | {(_D0, k): 0 for k in range(len(diagrame))}

    def cine(m: re.Match) -> str:
        k = int(m.group(2))
        if m.group(1) == _F0 and k < len(formule):
            return f"formula „{formule[k][0]}” (rândul {formule[k][1]})"
        if m.group(1) == _D0 and k < len(diagrame):
            return f"diagrama de la rândul {diagrame[k][1]}"
        return "un semn-loc necunoscut"

    for i, bucata in enumerate(bucati):
        if not bucata:
            continue
        if i % 2:                                              # o etichetă
            m = _SEMN.search(bucata)
            if m or _PRIVAT.search(bucata):
                raise SursaNecunoscuta(f"{cine(m) if m else 'un semn-loc'} a ajuns într-o etichetă HTML "
                                       "(o adresă ori un atribut)")
            m = re.match(r"<(/?)(pre|code)\b", bucata)
            if m:
                adanc[m.group(2)] += -1 if m.group(1) else 1
            continue
        if not _PRIVAT.search(bucata):
            continue
        in_cod = adanc["pre"] or adanc["code"]
        for m in _SEMN.finditer(bucata):
            cheie = (m.group(1), int(m.group(2)))
            if cheie not in gasite or {_F0: _F1, _D0: _D1}[m.group(1)] != m.group(3):
                raise SursaNecunoscuta(f"{cine(m)}: semn-loc rupt")
            gasite[cheie] += 1
        if any(m.group(1) == _D0 for m in _SEMN.finditer(bucata)):
            m = _SEMN.fullmatch(bucata)
            if in_cod or not m or i + 1 >= len(bucati) or bucati[i - 1] != "<p>" or bucati[i + 1] != "</p>":
                raise SursaNecunoscuta(f"{cine(_SEMN.search(bucata))} trebuie să stea singură, între rânduri goale")
            sursa, n = diagrame[int(m.group(2))]
            bucati[i - 1] = bucati[i + 1] = ""
            bucati[i] = f'<figure class="diagrama">{diagrama(sursa, n)}</figure>'
            continue

        def formula(m: re.Match) -> str:
            latex, n = formule[int(m.group(2))]
            if in_cod:
                return html.escape(f"${latex}$", quote=False)
            try:
                return latex_mathml(latex)
            except SursaNecunoscuta as e:
                raise SursaNecunoscuta(f"{e} (rândul {n})") from None

        bucati[i] = _SEMN.sub(formula, bucata)
        if _PRIVAT.search(bucati[i]):
            raise SursaNecunoscuta("un semn-loc rupt a rămas în text")
    for (fel, k), cate in gasite.items():
        if cate != 1:
            ce = f"formula „{formule[k][0]}” (rândul {formule[k][1]})" if fel == _F0 else \
                f"diagrama de la rândul {diagrame[k][1]}"
            raise SursaNecunoscuta(f"{ce} apare de {cate} ori după Markdown, în loc de o dată")
    return "".join(bucati)


def latex_ramas(html_: str) -> list[str]:
    """Controlul de la capăt: bucățile de text cu „\\” ori „$” din afara `code`, `pre`, `math` și `svg` (formule
    nedesenate), plus blocurile de cod `language-math` ori `language-mermaid` rămase. Textul se citește brut, cu
    entitățile nedesfăcute, deci „&#36;” (dolarul scris ca atare) trece. Gol = bine."""
    gasite, adanc = [], {"pre": 0, "code": 0, "math": 0, "svg": 0}
    for i, bucata in enumerate(_ETICHETA.split(html_)):
        if i % 2:
            if re.search(r'class="[^"]*\blanguage-(?:math|mermaid)\b', bucata):
                gasite.append(bucata)
            m = re.match(r"<(/?)(pre|code|math|svg)\b", bucata)
            if m and not bucata.endswith("/>"):
                adanc[m.group(2)] += -1 if m.group(1) else 1
        elif not any(adanc.values()):
            m = re.search(r"[\\$]", bucata)
            if m:
                gasite.append(bucata[max(0, m.start() - 40):m.start() + 40])
    return gasite


def _rand_sursei(text: str, bucata: str) -> str:
    """Rândul sursei în care stă o bucată găsită de `latex_ramas` (căutat după textul din jurul semnului)."""
    m = re.search(r"[\\$]", bucata)
    miez = html.unescape(re.sub(r"<[^>]*>", "", bucata[max(0, m.start() - 8):m.start() + 8] if m else bucata))
    for n, rand in enumerate(text.split("\n"), 1):
        if miez.strip() and miez.strip() in rand:
            return str(n)
    return "?"


# ------------------------------------------------------------------ diagrama: Mermaid → SVG

_SUBGRAF = re.compile(r'subgraph (\w+)\["([^"]+)"\]')
_NOD = re.compile(r'(\w+)(?:\[\("([^"]+)"\)\]|\["([^"]+)"\])?')
_SAGEATA = re.compile(r"\s*(<-->|-->)(?:\|([^|]+)\|)?\s*")
_BR = re.compile(r"<br\s*/?>")
_HTML_ORI_ENTITATE = re.compile(r"[<>&]|#\w*;")


def _eticheta(text: str, cu_br: bool) -> str:
    if _HTML_ORI_ENTITATE.search(_BR.sub("", text) if cu_br else text):
        raise SursaNecunoscuta(f"eticheta „{text}” are HTML ori entități, pe care exportul nu le desenează")
    return text


def mermaid(text: str) -> dict:
    """Diagrama Mermaid, submulțimea `flowchart` folosită în documentație: direcția, subgrafurile
    (`subgraph ID["…"]` … `end`), nodurile (`ID["…"]`, cilindrii `ID[("…")]`, cu rânduri despărțite de `<br/>`) și
    muchiile (`-->`, `<-->`, cu ori fără `|eticheta|`, cu `&` și în lanț). Rândurile goale și comentariile `%%` se sar.
    Orice alt rând, un nod fără etichetă, un nod în două subgrafuri ori HTML în etichete → `SursaNecunoscuta`.
    Întoarce {"directie", "noduri": {id: {"eticheta", "forma", "subgraf"}}, "subgrafuri": {id: {"eticheta", "noduri"}},
    "muchii": [{"de", "la", "eticheta", "dubla"}]}."""
    rez = {"directie": None, "noduri": {}, "subgrafuri": {}, "muchii": []}
    folosite, sub = [], None

    def nod(bucata: str) -> str:
        m = _NOD.fullmatch(bucata.strip())
        if not m:
            raise SursaNecunoscuta(f"rândul Mermaid „{bucata.strip()}” nu e știut")
        id_, cilindru, dreptunghi = m.groups()
        eticheta = cilindru if cilindru is not None else dreptunghi
        if eticheta is not None:
            vechi = rez["noduri"].get(id_)
            forma = "cilindru" if cilindru is not None else "dreptunghi"
            if vechi and (vechi["eticheta"], vechi["forma"]) != (eticheta, forma):
                raise SursaNecunoscuta(f"nodul {id_} are două etichete")
            rez["noduri"][id_] = {"eticheta": _eticheta(eticheta, cu_br=True), "forma": forma, "subgraf": None}
        if sub:
            for sid, s in rez["subgrafuri"].items():
                if sid != sub and id_ in s["noduri"]:
                    raise SursaNecunoscuta(f"nodul {id_} e în două subgrafuri ({sid} și {sub})")
            if id_ not in rez["subgrafuri"][sub]["noduri"]:
                rez["subgrafuri"][sub]["noduri"].append(id_)
        folosite.append(id_)
        return id_

    for rand in text.split("\n"):
        r = rand.strip()
        if not r or r.startswith("%%"):
            continue
        if rez["directie"] is None:
            m = re.fullmatch(r"flowchart (LR|RL|TB|TD|BT)", r)
            if not m:
                raise SursaNecunoscuta(f"diagrama „{r}” nu e știută (doar „flowchart”)")
            rez["directie"] = m.group(1)
            continue
        m = _SUBGRAF.fullmatch(r)
        if m:
            if sub or m.group(1) in rez["subgrafuri"]:
                raise SursaNecunoscuta(f"subgraful {m.group(1)} e în alt subgraf ori e scris de două ori")
            sub = m.group(1)
            rez["subgrafuri"][sub] = {"eticheta": _eticheta(m.group(2), cu_br=False), "noduri": []}
        elif r == "end":
            if not sub:
                raise SursaNecunoscuta("„end” fără subgraf")
            sub = None
        else:
            bucati = _SAGEATA.split(r)
            stanga = [nod(x) for x in bucati[0].split("&")]
            for k in range(1, len(bucati), 3):
                sageata, eticheta = bucati[k], bucati[k + 1]
                dreapta = [nod(x) for x in bucati[k + 2].split("&")]
                for a in stanga:
                    for b in dreapta:
                        rez["muchii"].append({"de": a, "la": b, "dubla": sageata == "<-->",
                                              "eticheta": None if eticheta is None else _eticheta(eticheta, False)})
                stanga = dreapta
    if rez["directie"] is None:
        raise SursaNecunoscuta("diagrama Mermaid e goală")
    if sub:
        raise SursaNecunoscuta(f"subgraful {sub} nu se închide cu „end”")
    for id_ in folosite:
        if id_ not in rez["noduri"]:
            raise SursaNecunoscuta(f"nodul {id_} e folosit fără etichetă")
    for sid, s in rez["subgrafuri"].items():
        if not s["noduri"] or sid in rez["noduri"]:
            raise SursaNecunoscuta(f"subgraful {sid} n-are noduri ori are numele unui nod")
        for n in s["noduri"]:
            rez["noduri"][n]["subgraf"] = sid
    perechi = [(m["de"], m["la"]) for m in rez["muchii"]]
    if len(set(perechi)) != len(perechi):
        raise SursaNecunoscuta("două muchii leagă aceleași noduri, în același sens")
    return rez


# Așezarea diagramei arhitecturii (§ 3 al documentației) pe o pagină A4, în unitățile desenului (lățimea textului
# paginii ≈ 673 px CSS): cutia fiecărui nod (x, y, lățime, înălțime) și drumul fiecărei muchii, din segmente orizontale
# ori verticale, de la marginea nodului de plecare la marginea celui de sosire. Pe GitHub, Mermaid o așază pe un singur
# rând, de la stânga la dreapta, lată și micșorată; aici, pe două rânduri (sus: camera, marginea, rețeaua; jos:
# serviciile și aplicația), ca să se citească pe A4. Cuvintele vin doar din sursa Mermaid; aici e doar locul lor.
# „rupte” spune unde se rupe pe rânduri eticheta lungă a unei muchii (rândurile, puse la loc cu spații, refac eticheta).
ASEZARE = {
    "directie": "LR", "latime": 680, "inaltime": 376,
    "noduri": {"CAM": (12, 40, 140, 44), "YOLO": (192, 40, 120, 44), "OD": (336, 40, 110, 44),
               "MQTT": (496, 36, 150, 44), "JSON": (496, 92, 150, 38),
               "EST": (12, 210, 150, 44), "SUMO": (186, 210, 130, 44),
               "UI": (466, 210, 200, 34), "RL": (466, 300, 200, 54)},
    "muchii": {("CAM", "YOLO"): [(152, 62), (192, 62)], ("YOLO", "OD"): [(312, 62), (336, 62)],
               ("OD", "MQTT"): [(446, 58), (496, 58)], ("OD", "JSON"): [(446, 74), (470, 74), (470, 111), (496, 111)],
               ("JSON", "EST"): [(530, 130), (530, 160), (87, 160), (87, 210)],
               ("JSON", "SUMO"): [(530, 130), (530, 160), (251, 160), (251, 210)],
               ("JSON", "UI"): [(610, 130), (610, 210)], ("EST", "SUMO"): [(162, 232), (186, 232)],
               ("SUMO", "RL"): [(251, 254), (251, 327), (466, 327)], ("SUMO", "UI"): [(316, 227), (466, 227)],
               ("UI", "RL"): [(566, 244), (566, 300)]},
    "rupte": {("SUMO", "UI"): ["starea simulării și", "ce verde urmează"]},
}

# Lățimile literelor în fontul Segoe UI, al diagramei (avansul glifelor, în miimi de em), citite cu fontTools din
# segoeui.ttf, versiunea 5.72 (Windows 11), pentru literele etichetelor: ASCII, diacriticele românești, „×”, „–”, „…”.
_LATIMI_SEGOE = {c: w for w, litere in (
    (217, ",.:;"), (230, "'"), (239, "|"), (242, "ijlî"), (266, "IÎ"), (268, "`"), (274, " "), (284, "!"),
    (302, "()[]{}"), (313, "f"), (339, "tț"), (348, "r"), (357, "J"), (379, "\\"), (390, "/"), (392, '"'),
    (400, "-"), (415, "_"), (417, "*"), (424, "sș"), (448, "?"), (452, "z"), (459, "x"), (462, "c"), (471, "L"),
    (479, "v"), (484, "y"), (488, "F"), (497, "k"), (500, "–"), (506, "E"), (509, "aăâ"), (523, "e"),
    (524, "TȚ"), (531, "SȘ"), (539, "$0123456789"), (553, "Y"), (560, "P"), (566, "hnu"), (570, "Z"),
    (573, "B"), (580, "K"), (586, "o"), (588, "bp"), (589, "dgq"), (590, "X"), (591, "#"), (598, "R"),
    (619, "C"), (621, "V"), (645, "AĂÂ"), (684, "+<=>^~×"), (686, "G"), (687, "U"), (701, "D"), (710, "H"),
    (723, "w"), (733, "…"), (748, "N"), (754, "OQ"), (800, "&"), (818, "%"), (861, "m"), (898, "M"), (934, "W"),
    (955, "@")) for c in litere}
_MARIME = 11            # mărimea textului diagramei, în unitățile desenului
_RAND = 14              # înălțimea unui rând de text
_LOC = 4                # loc liber, cel puțin, de fiecare parte a unui text, în cutia ori în cadrul lui
_CADRU = (10, 28, 10, 10)   # cât trece cadrul unui subgraf de nodurile lui: stânga, sus (cu titlul), dreapta, jos


def latime_text(text: str) -> float:
    """Lățimea unui rând de text al diagramei, în unitățile desenului, după lățimile literelor din Segoe UI."""
    lipsa = sorted(set(text) - set(_LATIMI_SEGOE))
    if lipsa:
        raise SursaNecunoscuta(f"literele „{''.join(lipsa)}” din „{text}” nu au lățime în tabelul diagramei")
    return sum(_LATIMI_SEGOE[c] for c in text) * _MARIME / 1000


def _cadru(d: dict, a: dict, sid: str) -> tuple[float, float, float, float]:
    """Cadrul unui subgraf (x0, y0, x1, y1), în jurul cutiilor nodurilor lui."""
    cutii = [a["noduri"][n] for n in d["subgrafuri"][sid]["noduri"]]
    return (min(c[0] for c in cutii) - _CADRU[0], min(c[1] for c in cutii) - _CADRU[1],
            max(c[0] + c[2] for c in cutii) + _CADRU[2], max(c[1] + c[3] for c in cutii) + _CADRU[3])


def _randuri_muchiei(m: dict, a: dict) -> list[str]:
    randuri = a["rupte"].get((m["de"], m["la"]), [m["eticheta"]])
    if " ".join(randuri) != m["eticheta"]:
        raise SursaNecunoscuta(f"ruperea etichetei muchiei {m['de']} → {m['la']} nu reface „{m['eticheta']}”")
    return randuri


def _caseta_muchiei(drum: list, randuri: list[str]) -> tuple[float, float, float, float]:
    """Caseta etichetei unei muchii (x, y, lățime, înălțime), pe mijlocul celui mai lung segment al drumului."""
    seg = max(zip(drum, drum[1:]), key=lambda s: abs(s[0][0] - s[1][0]) + abs(s[0][1] - s[1][1]))
    cx, cy = (seg[0][0] + seg[1][0]) / 2, (seg[0][1] + seg[1][1]) / 2
    w, h = max(latime_text(r) for r in randuri) + 2 * _LOC, _RAND * len(randuri) + 2
    return cx - w / 2, cy - h / 2, w, h


def _pe_margine(p: tuple, c: tuple) -> bool:
    (px, py), (x, y, w, h), e = p, c, 0.5
    pe_x = min(abs(px - x), abs(px - x - w)) <= e and y - e <= py <= y + h + e
    pe_y = min(abs(py - y), abs(py - y - h)) <= e and x - e <= px <= x + w + e
    return pe_x or pe_y


def _taie(seg: tuple, c: tuple) -> bool:
    """Un segment orizontal ori vertical trece prin interiorul cutiei c."""
    ((x1, y1), (x2, y2)), (x, y, w, h) = seg, c
    if x1 == x2:
        return x < x1 < x + w and max(y1, y2) > y and min(y1, y2) < y + h
    return y < y1 < y + h and max(x1, x2) > x and min(x1, x2) < x + w


def _se_suprapun(a: tuple, b: tuple) -> bool:
    """Două cutii (x, y, lățime, înălțime) au interior comun."""
    return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]


def asezare_potrivita(d: dict, a: dict) -> list[str]:
    """Nepotrivirile dintre diagrama citită de `mermaid` și așezarea `a` (gol = bine): direcția; noduri ori muchii
    fără așezare ori în plus; ruperi care nu refac eticheta; geometria: cutiile în desen, textul în cutii (după lățimile
    Segoe UI), drumurile din segmente orizontale ori verticale, de la marginea nodului de plecare la marginea celui de
    sosire, fără să treacă prin vreun nod; casetele etichetelor fără noduri sub ele și fără să taie un cadru; cadrele
    subgrafurilor în desen, nesuprapuse, fără noduri străine și cu titlul încăpând."""
    pr = []
    if a.get("directie") != d["directie"]:
        pr.append(f"direcția diagramei e {d['directie']}, a așezării {a.get('directie')}")
    noduri, muchii = set(d["noduri"]), {(m["de"], m["la"]) for m in d["muchii"]}
    pr += [f"nodul {n} n-are așezare" for n in sorted(noduri - set(a["noduri"]))]
    pr += [f"nodul {n} din așezare nu e în diagramă" for n in sorted(set(a["noduri"]) - noduri)]
    pr += [f"muchia {x} → {y} n-are drum" for x, y in sorted(muchii - set(a["muchii"]))]
    pr += [f"muchia {x} → {y} din așezare nu e în diagramă" for x, y in sorted(set(a["muchii"]) - muchii)]
    cu_eticheta = {(m["de"], m["la"]): m["eticheta"] for m in d["muchii"] if m["eticheta"]}
    for k, randuri in a["rupte"].items():
        if " ".join(randuri) != cu_eticheta.get(k):
            pr.append(f"ruperea etichetei muchiei {k[0]} → {k[1]} nu reface eticheta din diagramă")
    if pr:
        return pr
    L, H = a["latime"], a["inaltime"]
    cutii = a["noduri"]
    for n, (x, y, w, h) in cutii.items():
        if x < 0 or y < 0 or x + w > L or y + h > H:
            pr.append(f"nodul {n} iese din desen")
        randuri = _BR.split(d["noduri"][n]["eticheta"])
        if max(latime_text(r) for r in randuri) + 2 * _LOC > w or _RAND * len(randuri) + _LOC > h:
            pr.append(f"textul nodului {n} nu încape în cutia lui")
    for m in d["muchii"]:
        drum = a["muchii"][(m["de"], m["la"])]
        segmente = list(zip(drum, drum[1:]))
        if not segmente or any(p[0] != q[0] and p[1] != q[1] for p, q in segmente):
            pr.append(f"drumul muchiei {m['de']} → {m['la']} nu e din segmente orizontale ori verticale")
            continue
        if not _pe_margine(drum[0], cutii[m["de"]]) or not _pe_margine(drum[-1], cutii[m["la"]]):
            pr.append(f"drumul muchiei {m['de']} → {m['la']} nu pleacă ori nu sosește pe marginea nodurilor ei")
        pr += [f"muchia {m['de']} → {m['la']} trece prin nodul {n}" for n, c in cutii.items()
               if any(_taie(s, c) for s in segmente)]
        if m["eticheta"]:
            caseta = _caseta_muchiei(drum, _randuri_muchiei(m, a))
            pr += [f"eticheta muchiei {m['de']} → {m['la']} acoperă nodul {n}" for n, c in cutii.items()
                   if _se_suprapun(caseta, c)]
            for sid in d["subgrafuri"]:
                x0, y0, x1, y1 = _cadru(d, a, sid)
                inauntru = x0 <= caseta[0] and caseta[0] + caseta[2] <= x1 and y0 <= caseta[1] and \
                    caseta[1] + caseta[3] <= y1
                if _se_suprapun(caseta, (x0, y0, x1 - x0, y1 - y0)) and not inauntru:
                    pr.append(f"eticheta muchiei {m['de']} → {m['la']} taie cadrul subgrafului {sid}")
    cadre = {sid: _cadru(d, a, sid) for sid in d["subgrafuri"]}
    for sid, (x0, y0, x1, y1) in cadre.items():
        if x0 < 0 or y0 < 0 or x1 > L or y1 > H:
            pr.append(f"cadrul subgrafului {sid} iese din desen")
        if latime_text(d["subgrafuri"][sid]["eticheta"]) + 2 * _LOC > x1 - x0:
            pr.append(f"titlul subgrafului {sid} nu încape în cadrul lui")
        pr += [f"nodul {n} intră în cadrul subgrafului {sid}" for n, c in cutii.items()
               if d["noduri"][n]["subgraf"] != sid and _se_suprapun(c, (x0, y0, x1 - x0, y1 - y0))]
    ids = sorted(cadre)
    for i, s1 in enumerate(ids):
        for s2 in ids[i + 1:]:
            (a0, b0, a1, b1), (c0, e0, c1, e1) = cadre[s1], cadre[s2]
            if _se_suprapun((a0, b0, a1 - a0, b1 - b0), (c0, e0, c1 - c0, e1 - e0)):
                pr.append(f"cadrele subgrafurilor {s1} și {s2} se suprapun")
    return pr


def _n(x: float) -> str:
    return f"{x:g}"


def _sens(p: tuple, q: tuple) -> tuple[int, int]:
    """Sensul segmentului p → q, pe fiecare axă: −1, 0 ori 1."""
    return (q[0] > p[0]) - (q[0] < p[0]), (q[1] > p[1]) - (q[1] < p[1])


def _ramificatie(d1: list, d2: list):
    """Punctul în care se despart două drumuri care pleacă din același loc (None, dacă pleacă din locuri diferite ori
    se despart chiar de la plecare). Pe porțiunea comună, săgețile se desenează una peste alta: fără un punct, nu se
    vede unde se despart. Un segment care merge mai departe în aceeași direcție cu al celuilalt drum e tot porțiune
    comună, până la capătul celui mai scurt dintre ele."""
    d1, d2, k = list(d1), list(d2), 0
    if d1[0] != d2[0]:
        return None
    while True:
        while k + 1 < len(d1) and k + 1 < len(d2) and d1[k + 1] == d2[k + 1]:
            k += 1
        if k + 1 >= len(d1) or k + 1 >= len(d2):
            break
        p, a, b = d1[k], d1[k + 1], d2[k + 1]
        if _sens(p, a) != _sens(p, b):
            break
        if abs(a[0] - p[0]) + abs(a[1] - p[1]) < abs(b[0] - p[0]) + abs(b[1] - p[1]):
            d2.insert(k + 1, a)
        else:
            d1.insert(k + 1, b)
    return None if k == 0 else d1[k]


def ramificatii(d: dict, a: dict) -> list[tuple]:
    """Punctele de ramificație ale desenului: pentru fiecare două muchii care pleacă din același nod, din același loc,
    punctul în care drumurile lor se despart (fiecare punct o dată, în ordinea muchiilor)."""
    gasite = []
    for i, m1 in enumerate(d["muchii"]):
        for m2 in d["muchii"][i + 1:]:
            if m1["de"] == m2["de"]:
                p = _ramificatie(a["muchii"][(m1["de"], m1["la"])], a["muchii"][(m2["de"], m2["la"])])
                if p is not None and p not in gasite:
                    gasite.append(p)
    return gasite


def diagrama_svg(d: dict, a: dict) -> str:
    """Diagrama citită de `mermaid`, desenată după așezarea `a`, ca SVG pus direct în HTML (text vectorial), cu
    culorile temei implicite Mermaid. Așezarea trebuie să se potrivească (`asezare_potrivita`)."""
    pr = asezare_potrivita(d, a)
    if pr:
        raise SursaNecunoscuta("diagrama nu se potrivește cu așezarea ei: " + "; ".join(pr))
    e = html.escape
    p = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {a["latime"]} {a["inaltime"]}" '
         f'width="{a["latime"]}" font-family="Segoe UI, Arial, sans-serif" font-size="{_MARIME}" role="img">',
         '<defs><marker id="diagrama-varf" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
         'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#333"/></marker></defs>']
    for sid, s in d["subgrafuri"].items():
        x0, y0, x1, y1 = _cadru(d, a, sid)
        p.append(f'<g class="subgraf" data-id="{sid}"><rect x="{_n(x0)}" y="{_n(y0)}" width="{_n(x1 - x0)}" '
                 f'height="{_n(y1 - y0)}" fill="#ffffde" stroke="#aaaa33"/><text x="{_n((x0 + x1) / 2)}" '
                 f'y="{_n(y0 + 13)}" text-anchor="middle">{e(s["eticheta"])}</text></g>')
    for m in d["muchii"]:
        drum = a["muchii"][(m["de"], m["la"])]
        inc = ' marker-start="url(#diagrama-varf)"' if m["dubla"] else ""
        p.append(f'<g class="muchie" data-de="{m["de"]}" data-la="{m["la"]}"><polyline points="'
                 f'{" ".join(f"{_n(x)},{_n(y)}" for x, y in drum)}" fill="none" stroke="#333" stroke-width="1.2"'
                 f'{inc} marker-end="url(#diagrama-varf)"/>')
        if m["eticheta"]:
            randuri = _randuri_muchiei(m, a)
            x, y, w, h = _caseta_muchiei(drum, randuri)
            p.append(f'<rect x="{_n(x)}" y="{_n(y)}" width="{_n(w)}" height="{_n(h)}" fill="#e8e8e8"/>')
            p += [f'<text x="{_n(x + w / 2)}" y="{_n(y + 11 + _RAND * k)}" text-anchor="middle">{e(r)}</text>'
                  for k, r in enumerate(randuri)]
        p.append("</g>")
    p += [f'<circle class="ramificatie" cx="{_n(x)}" cy="{_n(y)}" r="3" fill="#333"/>' for x, y in ramificatii(d, a)]
    for nid, n in d["noduri"].items():
        x, y, w, h = a["noduri"][nid]
        randuri = _BR.split(n["eticheta"])
        if n["forma"] == "cilindru":
            r = 5
            forma = (f'<path d="M{x},{y + r} a{_n(w / 2)},{r} 0 0 0 {w},0 a{_n(w / 2)},{r} 0 0 0 {-w},0 v{h - 2 * r} '
                     f'a{_n(w / 2)},{r} 0 0 0 {w},0 v{-(h - 2 * r)}" fill="#ECECFF" stroke="#9370DB"/>')
            y_text = y + r + (h - r) / 2 - 7 * (len(randuri) - 1) + 4
        else:
            forma = f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="#ECECFF" stroke="#9370DB"/>'
            y_text = y + h / 2 - 7 * (len(randuri) - 1) + 4
        texte = "".join(f'<text x="{_n(x + w / 2)}" y="{_n(y_text + _RAND * k)}" text-anchor="middle">{e(r)}</text>'
                        for k, r in enumerate(randuri))
        p.append(f'<g class="nod" data-id="{nid}">{forma}{texte}</g>')
    p.append("</svg>")
    return "\n".join(p)


def diagrama(sursa: str, rand: int) -> str:
    """Blocul Mermaid de la rândul `rand` → desenul SVG, după `ASEZARE`; orice nepotrivire oprește exportul."""
    try:
        return diagrama_svg(mermaid(sursa), ASEZARE)
    except SursaNecunoscuta as e:
        raise SursaNecunoscuta(f"{e} (diagrama de la rândul {rand})") from None


# ------------------------------------------------------------------ pagina și tipărirea

def html_documentatie(text: str, baza: Path) -> str:
    """Sursa Markdown → pagina HTML întreagă, gata de tipărit: listele, Markdown-ul, nodurile de text, apoi formulele
    și diagrama puse la loc și controlul de la capăt. Imaginile (căile relative) se citesc din `baza`, prin
    `<base href>`. Fără Chrome și fără fișiere; orice formulă ori diagramă nedesenată → `SursaNecunoscuta`."""
    cu_semne, formule, diagrame = semne_loc(text)
    body = markdown.markdown(liste_ca_github(cu_semne),
                             extensions=["tables", "footnotes", "toc", "fenced_code", "sane_lists"],
                             extension_configs={"toc": {"slugify": ancora}})
    body = coduri_scurte(pune_la_loc(html_ca_github(body), formule, diagrame))
    ramas = latex_ramas(body)
    if ramas:
        raise SursaNecunoscuta(f"a rămas nedesenat „{ramas[0]}” (rândul {_rand_sursei(text, ramas[0])}); "
                               f"{len(ramas)} locuri în total")
    relative = [h for h in re.findall(r'<a\b[^>]*\bhref="([^"]*)"', body)
                if not h.startswith(("#", "http://", "https://", "mailto:"))]
    if relative:
        raise SursaNecunoscuta(f"legătura relativă „{relative[0]}” ar duce în PDF la un fișier de pe calculator")
    return (f'<!doctype html><html lang="ro"><head><meta charset="utf-8"><base href="{baza.resolve().as_uri()}/">'
            f"<title>Semaforizare Piața Romană – documentația proiectului</title><style>{CSS}</style></head>"
            f"<body>{body}</body></html>")


def font_matematic() -> bool:
    """Fontul Cambria Math, care vine cu Windows, e în fonturile sistemului (în `cambria.ttc`)."""
    return (Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "cambria.ttc").exists()


def versiune_chrome(chrome: Path) -> int | None:
    """Versiunea mare a lui Chrome ori Edge, din numele dosarului de lângă program (de pildă „157.0.8103.79”)."""
    v = [int(p.name.split(".")[0]) for p in chrome.parent.iterdir()
         if p.is_dir() and re.fullmatch(r"\d+\.\d+\.\d+\.\d+", p.name)]
    return max(v) if v else None


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Exportul documentației în PDF.")
    p.add_argument("--sursa", type=Path, default=DOCS / "DOCUMENTATIE.md", help="documentul Markdown")
    p.add_argument("--iesire", type=Path, default=DOCS / "DOCUMENTATIE.pdf", help="PDF-ul scris")
    p.add_argument("--baza", type=Path, default=DOCS, help="dosarul față de care se citesc imaginile (imagini/…)")
    p.add_argument("--doar-html", type=Path, help="scrie doar pagina HTML, fără Chrome (pentru verificări)")
    a = p.parse_args(argv)
    text = a.sursa.read_text(encoding="utf-8")
    try:
        pagina = html_documentatie(text, a.baza)
    except SursaNecunoscuta as e:
        raise SystemExit(f"Exportul s-a oprit: {e}") from None
    if a.doar_html:
        a.doar_html.write_text(pagina, encoding="utf-8")
        print(f"[OK] {a.doar_html}")
        return
    chrome = next((c for c in CHROME if c.exists()), None)
    if chrome is None:
        raise SystemExit("Nu am găsit Chrome sau Edge pentru tipărirea în PDF.")
    if "<math " in pagina:
        if not font_matematic():
            raise SystemExit("Exportul s-a oprit: documentul are formule, iar fontul Cambria Math (cambria.ttc) "
                             "lipsește din fonturile sistemului.")
        versiune = versiune_chrome(chrome)
        if versiune is not None and versiune < CHROME_MINIM:
            raise SystemExit(f"Exportul s-a oprit: formulele cer Chrome {CHROME_MINIM} ori mai nou; găsit: {versiune}.")
    out = a.iesire.resolve()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as dosar:
        tmp = Path(dosar) / "documentatie.html"
        tmp.write_text(pagina, encoding="utf-8")
        subprocess.run([str(chrome), "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                        f"--print-to-pdf={out}", tmp.as_uri()], check=True, timeout=180)
    print(f"[OK] {out}")


if __name__ == "__main__":
    main()
