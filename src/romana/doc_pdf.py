"""Exportul documentației în PDF, cu pagini numerotate: docs/DOCUMENTATIE.md → docs/DOCUMENTATIE.pdf.

Markdown → HTML (pachetul `markdown`: tabele, note de subsol, cuprins), apoi tipărire cu Google Chrome fără
interfață; numerotarea paginilor vine din regulile CSS `@page`. Textul se citește ca pe GitHub: aceleași liste, aceleași
ancore, adresele web ca legături; numerele cu mii și „§” cu numărul lui nu se rup la capăt de rând.

Rulare:  python -m romana.doc_pdf
"""
from __future__ import annotations

import re
import subprocess
import unicodedata
from pathlib import Path

import markdown

from romana.common import ROOT

DOCS = ROOT / "docs"
CHROME = [Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
          Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
          Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")]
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
"""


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
    („10 641”) și cel de după „§” devin spații care nu se rup."""
    return _PARAGRAF.sub(r"\1&nbsp;", _NUMAR.sub("&nbsp;", text))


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


def main() -> None:
    text = (DOCS / "DOCUMENTATIE.md").read_text(encoding="utf-8")
    text = re.sub(r"\$([^$\n]+)\$", r"<i>\1</i>", text)            # formulele inline: italic simplu
    text = liste_ca_github(text)
    body = markdown.markdown(text, extensions=["tables", "footnotes", "toc", "fenced_code", "sane_lists"],
                             extension_configs={"toc": {"slugify": ancora}})
    body = html_ca_github(body)
    html = (f'<!doctype html><html lang="ro"><head><meta charset="utf-8"><title>Semaforizare Piața Romană – '
            f"documentația proiectului</title><style>{CSS}</style></head><body>{body}</body></html>")
    tmp = DOCS / "_documentatie_tmp.html"
    tmp.write_text(html, encoding="utf-8")
    chrome = next((c for c in CHROME if c.exists()), None)
    if chrome is None:
        raise SystemExit("Nu am găsit Chrome sau Edge pentru tipărirea în PDF.")
    out = DOCS / "DOCUMENTATIE.pdf"
    subprocess.run([str(chrome), "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                    f"--print-to-pdf={out}", tmp.resolve().as_uri()], check=True, timeout=180)
    tmp.unlink(missing_ok=True)
    print(f"[OK] {out}")


if __name__ == "__main__":
    main()
