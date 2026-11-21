"""Verificatorul de cifre al documentației (forma finală, F2): fiecare cifră din text, lângă fișierul ei.

Doar citește. Ia documentația (`docs/DOCUMENTATIE.md`) și README, tabelul legăturilor (`docs/rezultate/legaturi_cifre.csv`)
și excepțiile (`config/verificare_cifre.json`), apoi:
  1. împarte documentul pe secțiuni, după titluri (aceeași expresie ca verificatorul de trimiteri) și găsește fiecare cifră
     din text. Nu socotește cifre: blocurile de cod și textul dintre apostroafe inverse, adresele, notele de subsol (trimiterea
     și definiția), datele (zz.ll, zz.ll.aaaa, aaaa-ll-zz și intervalele „21–22.10”), orele, anii singuri (1900–2099),
     numerele de secțiune, de figură, de tabel, de notă și celelalte etichete din excepții („pagina 6”, „pașii 5–8”),
     codurile de commit, versiunile (orice număr cu punct care nu e o grupare veche la mii), numerotarea listelor,
     numerele lipite de litere (E15, TU-30, doc_1, 1M) și zilele scrise ca listă („2, 3, 4 și 5.11”: sunt date);
  2. citește cifrele în forma românească: virgula zecimală; spațiul ori spațiul îngust la mii (punctul vechi, „16.000”, se
     citește, dar e semnalat ca greșeală de formă); minusul U+2212 (cratima folosită ca minus se citește și se semnalează);
     „·10⁻⁸” și „10⁻⁸”; „≈”; intervalele „1,17–1,33”; procentele; duratele compuse („1 h 20 min 52 s”, „3 h 23 min”), ca o
     singură cifră, în secunde (pasul e unitatea ultimei bucăți scrise: 1 s, 60 s ori 3 600 s);
  3. pentru fiecare rând al tabelului legăturilor: găsește fraza după secțiune și după primele cuvinte (rândul din document nu
     se folosește), verifică dacă cifra e în frază, scoate valoarea din fișier și le compară după regula de rotunjire;
  4. scoate patru liste: nepotriviri; fișiere ori chei lipsă; fraze negăsite; cifre fără legătură, în afara excepțiilor
     (acoperirea). Pe lângă ele: rândurile nevalide ale tabelului, greșelile de formă, avertismentele și `posibil_rupte`
     (o grupă de cifre la capăt de rând urmată de trei cifre la început de rând: poate fi un număr rupt; nu se unește
     singur, îl privește un om, iar lista nu schimbă codul de ieșire).

Tabelul legăturilor (UTF-8, „;” ca despărțitor; un rând = o cifră într-un loc):
  id         L-0001…
  tu         rândul tabelului unic, dacă cifra e un rezultat (TU-30)
  document   DOCUMENTATIE.md ori README.md
  sectiune   titlul subsecțiunii, întocmai, fără „#”; cu „…” la capăt se potrivește după început
  incipit    6–10 cuvinte din fraza cifrei (ancora)
  cifra      cum e scrisă în text („−9,3%”, „≈336”, „1,17–1,33”)
  fisier     calea relativă (poate fi un tipar glob: fișierele se citesc împreună); gol la const:, calc: și test:
             acoladele se desfac ca la verificatorul de trimiteri: „numaratori_2026-11-0{1,2,3}.csv”,
             „zi_2026-10-2{1,2}_varf{,_x1_2}” (varianta goală e îngăduită); fiecare variantă trebuie să existe (ori,
             dacă e tipar, să prindă cel puțin un fișier), altfel rândul e „lipsă”
  extragere  json:<cheie.cu.puncte>         („*” ia toate elementele unei liste ori ale unui obiect; o cheie care are
                                             ea însăși puncte se scrie între paranteze drepte: json:optiuni.[a.b.c])
             csv:<filtru>/<coloana>/<agregare>
                filtrul: condiții despărțite prin virgulă: col=val, col=a..b (numeric, capete incluse), col=v1|v2,
                         col!=val, col~tipar (glob); gol ori „*” = toate rândurile
                coloana: o coloană numerică („*” la numar); la agregările pe perechi, <valoare>:<A>:<B>[:<benzi>]
                         (A față de B, perechile scenariu × seed; coloana strategiei e „model” ori „strategie”)
                Un nume scris între paranteze drepte se ia întocmai, cu „/”, „,”, „:”, „=”, „|” ori spații în el
                (model=[plan 12/14/12], pierdere_h:[plan 12/14/12]:FIX). Un nume de forma NUME=bandă:strategie,… care nu
                e o strategie din fișier e un program pe benzi, alcătuit cu `analiza.add_program`, ca la
                `--program` (pierdere_h:[REALIST=lejer:ppo_romana,moderat:ppo_romana_zn3,greu:ppo_romana_zn3]:FIX).
                Benzile: lipsă = cele implicite ale `analiza` (BENZI_IMPLICITE); [<text ca la --benzi>] (cu „;” în el,
                câmpul se pune între ghilimele, ca în orice CSV); [din:<fișier JSON>] = câmpul „benzi_analiza” al unei
                decizii (ca în `decizie.py`). Un scenariu a cărui bandă n-are strategie în program (ori care nu intră în
                nicio bandă) face rândul „lipsă”, ca în `decizie.py`.
             calc:<formula pe alte id>      (+ − * / ** și paranteze; L-0001 ia valoarea din fișier a acelui rând)
             const:<modul>.<NUME>[<index>]  (constanta se citește din sursă, fără import; indicele e un număr ori o
                                             cheie text între apostroafe: const:m.PRAGURI['retea_plina'], ori
                                             câteva la rând: const:m.T['a'][0])
             const:<modul>.<functie>(<param>)  valoarea implicită a parametrului unei funcții (ori a unei metode:
                                             const:<modul>.<Clasa>.<metoda>(<param>)), din arborele sintactic
             const:<modul>(--<optiune>)     valoarea default= a opțiunii din apelurile add_argument ale modulului
                                             (aceeași opțiune cu două valori diferite e rând nevalid)
             La const:, agregarea „abs” dă mărimea constantei (PRAG = -3.5 față de „3,5° sub orizont”); celelalte
             agregări nu schimbă valoarea.
             La toate formele const: valoarea se citește cu modulul ast, fără import și fără să ruleze nimic din proiect
             (un import ar rula codul modulului, cu efectele lui); o valoare care e numele unei constante a modulului
             (default=PRAG) se ia din constantă; orice altceva decât o literală e „lipsă”.
             test:<dosar ori fișier>        (numărul testelor, cu încărcătorul unittest)
             La json:, csv: și const: se poate adăuga la capăt un factor: „*100”.
  agregare   valoare, suma, medie, mediana, min-max, numar, max, min (o singură valoare: capătul de sus ori de jos),
             abs (valoarea absolută a unei singure valori: „cu 2,4% mai puțin” față de −2,4 în fișier),
             raport (doar la csv:, cu coloana <A>:<B>: suma lui A pe suma lui B, pe rândurile filtrate care au valoare
             la amândouă; cu factorul „*100”, partea în procente);
             numărările: numar_adevarate (câte valori sunt adevărate: la json: valorile trebuie să fie true/false, la
             csv: True/False ori „true”/„false”), distincte (câte valori diferite: texte, numere ori adevărat/fals; la
             csv:, celulele goale nu intră), lungime (doar la json:: câte elemente are lista ori obiectul de la capătul
             căii, adunate dacă „*” dă mai multe; o listă goală dă 0; la csv:, numărul rândurilor e „numar”, cu coloana
             „*”). Fără nicio valoare de numărat (o cheie cu listă goală la numar_adevarate ori distincte, un filtru fără
             rânduri), rândul e „lipsă”, nu 0: o cale ori un filtru greșit nu trebuie să dea un „0” care se potrivește;
             abs peste altă agregare: cu „abs” în coloana agregării și agregarea dorită în extragere, valoarea absolută
             a rezultatului („cu 5,7% mai puțin”: csv:<filtru>/<valoare>:<A>:<B>/rel_pe_perechi, agregarea abs); la
             calc:, abs(…) e îngăduit în formulă;
             pe perechi: rel_pe_perechi (media procentelor pe perechi),
             mm (media pe scenarii a raportului mediilor, ca `scor_mediu_procent`), tot (raportul sumelor),
             wilcoxon_nz (p Wilcoxon cu perechile egale scoase, ca în `decizie.py`),
             ttest_rel (p al testului t pe perechi, pe valorile absolute, ca în `analiza.compare`: `p_t`),
             mai_bun (k din „mai bun în k din n”: perechile în care A pierde strict mai puțin decât B; egalitățile nu
             intră), n_perechi (n: perechile în care amândouă au valoare); aceleași perechi ca la rel_pe_perechi;
             alegere = convenția fișierelor `_alegere.json` ale `romana.control.validare` (`relative_table`, apoi media
             pe scenarii: media pe seed-uri a fiecărui scenariu, diferența față de B, media pe scenarii), fără perechi,
             doar pentru strategiile din fișier (un program ori benzile sunt rând nevalid); aceeași coloană
             <valoare>:<A>:<B>. Pe strategii simple, fără rânduri repetate, dă același număr ca „mm”.
  rotunjire  exact · zecimale=N · aprox (egal la precizia ultimei cifre semnificative scrise: „≈600” = 550…650; la o
             durată compusă, la unitatea ultimei bucăți: „3 h 23 min” = ±30 s) ·
             interval (capetele, fiecare la precizia lui scrisă, ori „aprox” dacă intervalul are „≈”) ·
             marginile, alese de cel care scrie rândul: cel_mult (fișier ≤ text), cel_putin (≥), sub (<), peste (>);
             cu min-max din fișier, fiecare valoare (capătul de sus, ori cel de jos), cu o singură cifră în text
  stare      dovedit / retras / ipoteză / măsurat, fără comparație (ori gol)
  nota       ce nu încape în rest
Statisticile pe perechi și convenția alegerilor se calculează cu funcțiile proiectului (`romana.control.analiza.compare`,
`romana.control.decizie.compara`, `romana.control.validare.relative_table`), nu cu o a doua implementare.

Excepțiile (config/verificare_cifre.json): zonele obligatorii ale acoperirii, zonele scutite (fiecare cu motivul ei),
etichetele ale căror numere nu sunt cifre, regulile (cifre externe cu notă de subsol; măsurători locale) și excepțiile
declarate, fiecare cu cifra, locul și motivul ei. O excepție declarată care nu mai găsește nicio cifră ajunge la avertismente.

Două reguli ale verificatorului scot din numărătoarea „fără legătură” cifre care nu sunt rezultate (raportul le numără, pe
nume, la „exceptate_pe_reguli”; în excepții se opresc cu `"reguli": {"nume_de_program": {"activa": false}}`):
  nume de program (N/N/N)     trei întregi de 1–3 cifre legați prin „/”, fără nimic altceva („12/14/12”, „72/48/3”), care
                              sunt chiar numele unui program din fișierele publice de rezultate (coloana „model” ori
                              „strategie” a CSV-urilor din docs/rezultate, ca PLAN_12_14_12 ori plan 12/14/12); un șir de
                              două ori de patru numere, o fracție („19/40”, „≈1/3”) ori un N/N/N care nu e program nu intră;
  etichetă de variantă (×F)   „×0,8”, „×1,2”: „×” lipit de un număr cu zecimale care e factorul unei variante de scenariu
                              din aceleași fișiere (sufixul _x0_8, _x1_2 din coloana „scenariu”); „≈×3” ori „×1,86” nu intră.

A doua (ori a N-a) apariție a aceleiași cifre în același bloc („26 din 26”, „6 din 6”) se leagă fără nicio sintaxă:
cifra se caută de la începutul potrivirii incipitului spre capătul blocului, iar prima apariție întreagă e cea legată. De
aceea incipitul unei apariții repetate ÎNCEPE imediat după apariția precedentă („din 26 de lanțuri; 852” leagă al doilea
26), nu se încheie înaintea ei: un incipit care cuprinde prima apariție („căderi neprevăzute; 26 din”) leagă tot prima.
Incipitul poate trece și în blocul următor. Dacă primele lui cuvinte apar și mai devreme în secțiune, se leagă prima
potrivire al cărei bloc are cifra întreagă; atunci incipitul se lungește, de mână, până duce la fraza dorită. Proba pe
documentația din 21.11.2026: 950 din cele 962 de apariții repetate se leagă așa cu 3–10 cuvinte; celelalte 12 cer un
incipit mai lung (text repetat în secțiune).

Tabelul legăturilor poate fi împărțit în mai multe fișiere (de pildă pe capitole): `--legaturi` primește mai multe căi ori
tipare, citite împreună; un id care apare în două fișiere e rând nevalid.

Codul de ieșire: 0 = nicio nepotrivire, niciun fișier ori cheie lipsă, nicio frază negăsită, niciun rând nevalid și nicio
cifră fără legătură în zonele obligatorii (§ 1–§ 11, Anexa A și README); 1 = altfel; 2 = intrări care nu se pot citi
(documentul lipsă, antetul tabelului greșit, un tipar fără niciun tabel, excepții nevalide). Raportul JSON (implicit
outputs/verificare/, local) are toate listele, cu căi relative.

Exemple:
  python -m romana.verifica_cifre
  python -m romana.verifica_cifre --json outputs/verificare/verifica_cifre.json --arata 50
  python -m romana.verifica_cifre --legaturi docs/rezultate/legaturi_cifre.csv "docs/rezultate/legaturi_cap_*.csv"
"""
from __future__ import annotations

import argparse
import ast
import bisect
import csv
import fnmatch
import glob
import json
import math
import operator
import re
import sys
import unittest
from dataclasses import dataclass, field
from pathlib import Path

RADACINA = Path(__file__).resolve().parents[2]
DOC_IMPLICIT = "docs/DOCUMENTATIE.md"
README_IMPLICIT = "README.md"
LEGATURI_IMPLICIT = "docs/rezultate/legaturi_cifre.csv"
EXCEPTII_IMPLICIT = "config/verificare_cifre.json"
JSON_IMPLICIT = "outputs/verificare/verifica_cifre.json"

COLOANE = ["id", "tu", "document", "sectiune", "incipit", "cifra", "fisier", "extragere", "agregare", "rotunjire",
           "stare", "nota"]
NUMARARI = {"numar_adevarate", "distincte", "lungime"}
AGREGARI = {"valoare", "suma", "medie", "mediana", "min-max", "numar", "max", "min", "abs", "raport"} | NUMARARI
PERECHI = {"rel_pe_perechi", "mm", "tot", "wilcoxon_nz", "ttest_rel", "mai_bun", "n_perechi"}
DIN_COMPARE = {"rel_pe_perechi": "diferenta_medie_pct", "ttest_rel": "p_t", "mai_bun": "mai_bun", "n_perechi": "n"}
REGULA_PROGRAM = "nume de program (N/N/N)"
REGULA_VARIANTA = "etichetă de variantă (×F)"
PROGRAM_IN_NUME = re.compile(r"(?<!\d)(?<!\d[/_])(\d{1,3})([/_])(\d{1,3})\2(\d{1,3})(?!\d)(?![/_]\d)")
VARIANTA_IN_SCENARIU = re.compile(r"_x(\d+)_(\d+)(?!\d)")
ALEGERE = "alegere"                    # convenția alegerilor (`validare.relative_table`): două strategii, fără perechi
DOUA_STRATEGII = PERECHI | {ALEGERE}   # agregările cu coloana <valoare>:<A>:<B>
ACOLADA = re.compile(r"\{([^{}]*,[^{}]*)\}")
STARI = {"", "dovedit", "retras", "ipoteză", "măsurat, fără comparație"}
ID_RAND = re.compile(r"^L-\d{4}$")
TU_RAND = re.compile(r"^(TU-\d{2,3})?$")
MARGINI = {"cel_mult": "cel mult", "cel_putin": "cel puțin", "sub": "sub", "peste": "peste"}

TITLU = re.compile(r"^(#{1,6})\s+(?:(\d+(?:\.\d+)*)\.?\s|Anexa\s+([A-Z]))")
TITLU_ORICE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")

SP = r"[ \u00a0\u2009\u202f]"                     # spațiul obișnuit, cel care nu se rupe și cele înguste, la mii
SUP = "⁰¹²³⁴⁵⁶⁷⁸⁹"
SUP_CIFRE = {c: str(i) for i, c in enumerate(SUP)}
NUM = rf"\d{{1,3}}(?:{SP}\d{{3}})+(?!\d)(?:,\d+)?|\d+(?:,\d+)?"
CIFRA = re.compile(rf"""
    (?P<aprox>[≈~][ ]?)?
    (?P<sa>[−+-])?
    (?P<a>{NUM})
    (?:(?P<pa>[⁻⁺]?[{SUP}]+)|[ ]?[·×⋅][ ]?10(?P<ea>[⁻⁺]?[{SUP}]+))?
    (?:
        (?P<pct_a>[ ]?%)?
        (?P<liniuta>[–—-])
        (?P<sb>[−+])?
        (?P<b>{NUM})
        (?:[ ]?[·×⋅][ ]?10(?P<eb>[⁻⁺]?[{SUP}]+))?
    )?
    (?P<pct>[ ]?%)?
""", re.X)

UNITATI = {"h": 3600.0, "min": 60.0, "s": 1.0}
_BUCATA_DURATA = rf"\d+(?:,\d+)?{SP}?(?:h|min|s)(?!\w)"
DURATA = re.compile(rf"(?:[≈~][ ]?)?(?<![\d,.–—])(?<!\d{SP}){_BUCATA_DURATA}(?:{SP}+{_BUCATA_DURATA})+")
BUCATA_DURATA = re.compile(rf"(\d+(?:,\d+)?){SP}?(h|min|s)")
_ZI = r"\d{1,2}(?:[–-]\d{1,2})?"
LISTA_ZILE = re.compile(rf"(?<![\w.,:-])(?:{_ZI},\s+)*{_ZI}\s+(?:și|ori|sau)\s+{_ZI}\.\d{{1,2}}(?:\.\d{{4}})?(?![\d])")
ISO = re.compile(r"(?<!\d)\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?)?(?!\d)")
INTERVAL_DATE = re.compile(r"(?<![\d.,])\d{1,2}[–-]\d{1,2}\.\d{1,2}(?:\.\d{4})?(?![\d])")
PUNCT_MII = re.compile(r"(?<![\d.,])(?:[≈~][ ]?)?\d{1,3}(?:\.\d{3})+(?![\d.])")
CU_PUNCT = re.compile(r"(?<![\d,])\d+(?:\.\d+)+(?![\d])")
ORA = re.compile(r"(?<![\d:])\d{1,2}:\d{2}(?::\d{2})?(?![\d])")
PARAGRAF = re.compile(r"§§?\s*\d+(?:\.\d+)*(?:\s*[–-]\s*(?:§\s*)?\d+(?:\.\d+)*)?")
COMMIT = re.compile(r"(?<![\w])(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{7,40}(?![\w])")
COD_IN_RAND = re.compile(r"`[^`\n]*`")
COMENTARIU = re.compile(r"<!--.*?-->", re.S)
ETICHETA_HTML = re.compile(r"<[A-Za-z/][^>\n]*>")
TINTA_LEGATURA = re.compile(r"\]\([^)\n]*\)")
ADRESA = re.compile(r"(?:https?://|www\.)[^\s)>\]]+")
ANCORA = re.compile(r"\{#[^}\n]*\}")
NOTA_FOLOSITA = re.compile(r"\[\^[^\]\n]+\]")
NOTA_DEFINITA = re.compile(r"^\[\^[^\]\n]+\]:")
LISTA_NUMEROTATA = re.compile(r"^(\s*)(\d+)([.)])(?=\s)")
INCEPUT_LISTA = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s")
SFARSIT_PROPOZITIE = re.compile(r"(?<=[.!?…])(?:\[\^[^\]\n]+\])*[\"”»)]*\s+(?=[A-ZĂÂÎȘȚŞŢ„*(])")


class EroareIntrare(Exception):
    """Intrări care nu se pot citi deloc (codul 2)."""


class Lipsa(Exception):
    """Un fișier, o cheie, o coloană ori un rând de calcul care lipsește (lista „lipsă”)."""


class Nevalid(Exception):
    """Un rând al tabelului scris greșit (lista „rânduri nevalide”)."""


# ---------------------------------------------------------------------------------------------------------------------
# Citirea cifrelor


@dataclass
class Cifra:
    start: int
    end: int
    text: str
    a: float
    b: float | None = None             # al doilea capăt, la un interval
    aprox: bool = False
    procent: bool = False
    pas_a: float = 1.0                 # pasul ultimei cifre scrise, pe fiecare capăt
    pas_b: float = 1.0
    pas_semnificativ_a: float = 1.0    # pasul ultimei cifre semnificative (zerourile de la capătul întregilor nu intră)
    pas_semnificativ_b: float = 1.0
    forma: list = field(default_factory=list)

    @property
    def interval(self) -> bool:
        return self.b is not None


def _exponent(text: str | None) -> int:
    if not text:
        return 0
    semn = -1 if text[0] == "⁻" else 1
    cifre = "".join(SUP_CIFRE[c] for c in text if c in SUP_CIFRE)
    return semn * int(cifre)


def _numar(text: str) -> tuple[float, float, float]:
    """„1 234,50” → (1234.5, pasul ultimei cifre scrise, pasul ultimei cifre semnificative)."""
    curat = re.sub(SP, "", text)
    intreg, _, zec = curat.partition(",")
    valoare = float(intreg + ("." + zec if zec else ""))
    if zec:
        pas = 10.0 ** -len(zec)
        return valoare, pas, pas
    zerouri = len(intreg) - len(intreg.rstrip("0"))
    if zerouri == len(intreg):
        zerouri = 0
    return valoare, 1.0, 10.0 ** zerouri


def _din_potrivire(m: re.Match, baza: int = 0) -> Cifra:
    forma = []
    a, pas_a, sem_a = _numar(m.group("a"))
    if m.group("pa"):
        a = a ** _exponent(m.group("pa"))
        pas_a = sem_a = abs(a)
    elif m.group("ea"):
        f = 10.0 ** _exponent(m.group("ea"))
        a, pas_a, sem_a = a * f, pas_a * f, sem_a * f
    semn = m.group("sa")
    if semn in ("−", "-"):
        a = -a
        if semn == "-":
            forma.append("minus scris cu cratimă, nu cu U+2212")
    b = None
    pas_b = sem_b = 1.0
    if m.group("b"):
        b, pas_b, sem_b = _numar(m.group("b"))
        if m.group("eb"):
            f = 10.0 ** _exponent(m.group("eb"))
            b, pas_b, sem_b = b * f, pas_b * f, sem_b * f
        if m.group("sb") == "−":
            b = -b
        if m.group("liniuta") == "-":
            forma.append("interval scris cu cratimă, nu cu linia de pauză „–”")
    intreg = re.sub(SP, "", m.group("a")).partition(",")[0]
    if len(intreg) >= 5 and not re.search(SP, m.group("a")):
        forma.append("fără spațiu la mii")
    return Cifra(baza + m.start(), baza + m.end(), m.group(0).strip(), a, b, bool(m.group("aprox")),
                 bool(m.group("pct") or m.group("pct_a")), pas_a, pas_b, sem_a, sem_b, forma)


def _punct_la_mii(bucata: str, start: int) -> Cifra:
    """„16.000” ori „≈1.024”: gruparea veche cu punct la mii, citită ca 16 000 (cu „≈”, dacă îl are) și semnalată."""
    valoare, pas, pas_sem = _numar(re.sub(r"\D", "", bucata))
    return Cifra(start, start + len(bucata), bucata.strip(), valoare, aprox=bucata[0] in "≈~", pas_a=pas,
                 pas_semnificativ_a=pas_sem, forma=["punct la mii (forma veche)"])


def _e_an(m: re.Match) -> bool:
    if m.group("aprox") or m.group("sa") or m.group("pa") or m.group("ea") or m.group("pct") or m.group("pct_a"):
        return False
    if re.match(r"\s+(?:de|px)\b", m.string[m.end():m.end() + 5]):
        return False                    # „2000 de pași”, „1920 px”: o cantitate, nu un an
    capete = [m.group("a")] + ([m.group("b")] if m.group("b") else [])
    return all(re.fullmatch(r"\d{4}", c) and 1900 <= int(c) <= 2099 for c in capete)


def _e_identificator_lung(m: re.Match) -> bool:
    """Un întreg de cel puțin 7 cifre, fără spațiu la mii și fără nimic în jur, e un identificator (numărul unei căi din
    OSM, al unei muchii din rețea), nu o cifră: o cantitate de această mărime se scrie cu spațiu la mii."""
    if m.group("aprox") or m.group("sa") or m.group("pa") or m.group("ea") or m.group("pct") or m.group("b"):
        return False
    return bool(re.fullmatch(r"\d{7,}", m.group("a")))


def _lipit_stanga(text: str, i: int) -> bool:
    if i <= 0:
        return False
    c = text[i - 1]
    return c.isalpha() or c.isdigit() or c in "_.,#§&"


def _lipit_dreapta(text: str, i: int) -> bool:
    if i >= len(text):
        return False
    c = text[i]
    return c.isalpha() or c == "_" or (c.isdigit())


def _durata(m: re.Match, baza: int = 0) -> Cifra | None:
    """„1 h 20 min 52 s” → o singură cifră, în secunde (4 852). Bucățile trebuie să fie în ordinea h, min, s, fiecare cel
    mult o dată; pasul e unitatea ultimei bucăți (și zecimalele ei, dacă are). Altfel nu e o durată compusă (None)."""
    bucata = m.group(0)
    parti = BUCATA_DURATA.findall(bucata)
    multipli = [UNITATI[u] for _, u in parti]
    if len(parti) < 2 or any(x <= y for x, y in zip(multipli, multipli[1:])):
        return None
    secunde = sum(float(v.replace(",", ".")) * UNITATI[u] for v, u in parti)
    v, u = parti[-1]
    pas = UNITATI[u] * (10.0 ** -len(v.partition(",")[2]))
    return Cifra(baza + m.start(), baza + m.end(), bucata.strip(), secunde, aprox=bucata[0] in "≈~", pas_a=pas,
                 pas_semnificativ_a=pas)


def _potriviri(text: str):
    """Ca `CIFRA.finditer`, cu o deosebire: o potrivire lipită la stânga de o literă ori de o cifră („p10 123,6” din
    „p10 123,6–125,5 s”, „E15 300 000”) a cărei primă bucată e urmată de un spațiu de mii se oprește la acea bucată (ea e
    identificatorul, iar apelantul o lasă deoparte); căutarea se reia după spațiu, deci cifra de după el se citește."""
    poz = 0
    while True:
        m = CIFRA.search(text, poz)
        if m is None:
            return
        yield m
        spatiu = re.search(SP, m.group("a")) if m.group("a") else None
        if spatiu and _lipit_stanga(text, m.start()):
            poz = m.start("a") + spatiu.end()
        else:
            poz = max(m.end(), poz + 1)


def citeste_cifre(text: str, baza: int = 0) -> list[Cifra]:
    """Cifrele dintr-un text deja curățat (fără mascare): citirea în forma românească."""
    out = []
    for m in DURATA.finditer(text):
        if _lipit_stanga(text, m.start()) or _lipit_dreapta(text, m.end()):
            continue
        c = _durata(m, baza)
        if c is not None:
            out.append(c)
            text = _goleste(text, m.start(), m.end())
    for m in _potriviri(text):
        if not m.group("a"):
            continue
        if _lipit_stanga(text, m.start()) or _lipit_dreapta(text, m.end()):
            continue
        if _e_an(m):
            continue
        out.append(_din_potrivire(m, baza))
    out.sort(key=lambda c: c.start)
    return out


def citeste_o_cifra(text: str) -> Cifra:
    """Cifra din coloana „cifra” a tabelului: exact una."""
    if PUNCT_MII.fullmatch(text.strip()):
        return _punct_la_mii(text.strip(), 0)
    c = citeste_cifre(text)
    if len(c) != 1:
        raise Nevalid(f"cifra „{text}” nu se citește ca o singură cifră ({len(c)})")
    return c[0]


# ---------------------------------------------------------------------------------------------------------------------
# Documentul: mascarea, secțiunile, blocurile


def _goleste(text: str, start: int, end: int) -> str:
    bucata = "".join("\n" if ch == "\n" else " " for ch in text[start:end])
    return text[:start] + bucata + text[end:]


def _goleste_re(text: str, tipar: re.Pattern) -> str:
    return tipar.sub(lambda m: "".join("\n" if ch == "\n" else " " for ch in m.group(0)), text)


@dataclass
class Document:
    nume: str                  # DOCUMENTATIE.md ori README.md
    text: str
    linii: list
    inceputuri: list           # deplasamentul fiecărui rând
    titluri: list              # (rând, nivel, text) pentru toate titlurile
    zona_randului: list        # „1”…„14”, „Anexa A”, „început”, „README”
    sectiunea_randului: list   # textul ultimului titlu numerotat (ori „început”)
    bloc_randului: list        # numărul blocului fiecărui rând (None pe rândurile goale)
    cifre: list
    forma: list
    exclus: dict
    capete: set = field(default_factory=set)   # (început, sfârșit) al fiecărei cifre socotite
    posibil_rupte: list = field(default_factory=list)   # o grupă la capăt de rând + trei cifre la începutul următorului

    @property
    def numar_randuri(self) -> int:
        """Rândurile documentului: bucata goală de după ultimul rând nou nu se numără."""
        return len(self.linii) - (1 if self.text.endswith("\n") else 0)

    def rand(self, poz: int) -> int:
        return bisect.bisect_right(self.inceputuri, poz) - 1

    def bloc(self, poz: int) -> tuple[int, int]:
        """Blocul (paragraful, rândul de tabel ori elementul de listă) care cuprinde poziția: [început, sfârșit)."""
        r = self.rand(poz)
        b = self.bloc_randului[r]
        if b is None:
            return poz, poz
        s = r
        while s > 0 and self.bloc_randului[s - 1] == b:
            s -= 1
        e = r
        while e + 1 < len(self.linii) and self.bloc_randului[e + 1] == b:
            e += 1
        return self.inceputuri[s], self.inceputuri[e] + len(self.linii[e])

    def propozitia(self, poz: int) -> tuple[int, int]:
        s, e = self.bloc(poz)
        bucata = self.text[s:e]
        inc, sf = 0, len(bucata)
        for m in SFARSIT_PROPOZITIE.finditer(bucata):
            if m.end() <= poz - s:
                inc = m.end()
            elif m.start() >= poz - s:
                sf = m.start()
                break
        return s + inc, s + sf


def _blocuri(linii: list) -> list:
    """Numărul blocului fiecărui rând: un paragraf, un element de listă (cu rândurile lui de continuare), un rând de
    tabel ori un titlu; None pe rândurile goale."""
    out, b, deschis = [], 0, False
    for linie in linii:
        if not linie.strip():
            out.append(None)
            deschis = False
            continue
        singur = linie.lstrip().startswith(("|", "#"))
        if singur or not deschis or INCEPUT_LISTA.match(linie):
            b += 1
        out.append(b)
        deschis = not singur
    return out


def incarca_document(nume: str, text: str, etichete: list) -> Document:
    text = text.replace("\r\n", "\n")
    linii = text.split("\n")
    inceputuri, p = [], 0
    for linie in linii:
        inceputuri.append(p)
        p += len(linie) + 1

    titluri, zone, sectiuni = [], [], []
    zona = "README" if nume == "README.md" else "început"
    sectiune = "început"
    in_cod = False
    for i, linie in enumerate(linii):
        if linie.lstrip().startswith(("```", "~~~")):
            in_cod = not in_cod
        elif not in_cod:
            mt = TITLU_ORICE.match(linie)
            if mt:
                titluri.append((i, len(mt.group(1)), mt.group(2).strip()))
                mn = TITLU.match(linie)
                if mn and nume != "README.md":
                    zona = mn.group(2).split(".")[0] if mn.group(2) else "Anexa " + mn.group(3)
                    sectiune = mt.group(2).strip()
        zone.append(zona)
        sectiuni.append(sectiune)

    exclus = {}

    def numara(cat, n=1):
        exclus[cat] = exclus.get(cat, 0) + n

    m = list(text)
    # blocurile de cod îngrădite
    in_cod = False
    for i, linie in enumerate(linii):
        if linie.lstrip().startswith(("```", "~~~")):
            in_cod = not in_cod
            ascuns = True
        else:
            ascuns = in_cod
        if ascuns:
            for k in range(inceputuri[i], inceputuri[i] + len(linie)):
                m[k] = " "
    t = "".join(m)
    # definițiile notelor de subsol (cu rândurile lor de continuare)
    i = 0
    while i < len(linii):
        if NOTA_DEFINITA.match(linii[i]):
            j = i
            while j + 1 < len(linii) and linii[j + 1].startswith((" ", "\t")) and linii[j + 1].strip():
                j += 1
            t = _goleste(t, inceputuri[i], inceputuri[j] + len(linii[j]))
            numara("nota de subsol (definiția)")
            i = j + 1
        else:
            i += 1
    for tipar in (COMENTARIU, COD_IN_RAND, TINTA_LEGATURA, ADRESA, ANCORA, NOTA_FOLOSITA, ETICHETA_HTML):
        t = _goleste_re(t, tipar)
    # numerele titlurilor și numerotarea listelor
    for i, linie in enumerate(linii):
        mn = TITLU.match(t[inceputuri[i]:inceputuri[i] + len(linie)])
        if mn and mn.group(2):
            t = _goleste(t, inceputuri[i] + mn.start(2), inceputuri[i] + mn.end(2))
        ml = LISTA_NUMEROTATA.match(t[inceputuri[i]:inceputuri[i] + len(linie)])
        if ml:
            t = _goleste(t, inceputuri[i] + ml.start(2), inceputuri[i] + ml.end(3))
    forma = []
    cifre = []
    # zilele scrise ca listă („2, 3, 4 și 5.11”, „21, 22 și 25–29.10”): date, dacă zilele sunt 1–31 și luna 1–12
    liste_zile = [0]

    def zile(mz: re.Match) -> str:
        corp = re.fullmatch(r"(.*?)\.(\d{1,2})(?:\.\d{4})?", mz.group(0), re.S)
        if not (corp and 1 <= int(corp.group(2)) <= 12
                and all(1 <= int(z) <= 31 for z in re.findall(r"\d+", corp.group(1)))):
            return mz.group(0)
        liste_zile[0] += 1
        return "".join("\n" if ch == "\n" else " " for ch in mz.group(0))

    t = LISTA_ZILE.sub(zile, t)
    if liste_zile[0]:
        numara("dată (listă de zile)", liste_zile[0])
    for tipar, cat in ((ISO, "dată"), (INTERVAL_DATE, "dată")):
        numara(cat, len(tipar.findall(t)))
        t = _goleste_re(t, tipar)
    # gruparea veche cu punct la mii: se citește, cu semnalare
    for mv in PUNCT_MII.finditer(t):
        bucata = mv.group(0)
        if _lipit_stanga(t, mv.start()) or _lipit_dreapta(t, mv.end()):
            continue
        cifre.append(_punct_la_mii(bucata, mv.start()))
        forma.append({"rand": bisect.bisect_right(inceputuri, mv.start()), "text": bucata,
                      "problema": "punct la mii (forma veche)"})
    for c in cifre:
        t = _goleste(t, c.start, c.end)
    numara("dată, versiune ori număr de secțiune cu punct", len(CU_PUNCT.findall(t)))
    t = _goleste_re(t, CU_PUNCT)
    numara("oră", len(ORA.findall(t)))
    t = _goleste_re(t, ORA)
    numara("trimitere la secțiune", len(PARAGRAF.findall(t)))
    t = _goleste_re(t, PARAGRAF)
    if etichete:
        alt = "|".join(re.escape(e) for e in sorted(etichete, key=len, reverse=True))
        et = re.compile(rf"(?<![\w])(?:{alt})\s+(?:nr\.\s*)?\d+(?:\.\d+)*(?:\s*[–-]\s*\d+(?:\.\d+)*)?(?!\d|,\d)",
                        re.IGNORECASE)
        numara("etichetă (figură, tabel, pagină…)", len(et.findall(t)))
        t = _goleste_re(t, et)
    numara("cod de commit", len(COMMIT.findall(t)))
    t = _goleste_re(t, COMMIT)

    # duratele compuse: o singură cifră, în secunde
    for md in DURATA.finditer(t):
        if _lipit_stanga(t, md.start()) or _lipit_dreapta(t, md.end()):
            continue
        c = _durata(md)
        if c is None:
            continue
        c.text = text[c.start:c.end].strip()
        cifre.append(c)
        t = _goleste(t, md.start(), md.end())

    for mc in _potriviri(t):
        if not mc.group("a"):
            continue
        if _lipit_stanga(t, mc.start()) or _lipit_dreapta(t, mc.end()):
            numara("număr lipit de litere (identificator)")
            continue
        if _e_an(mc):
            numara("an")
            continue
        if _e_identificator_lung(mc):
            numara("identificator lung (OSM, muchie, amprentă)")
            continue
        c = _din_potrivire(mc)
        c.text = text[c.start:c.end].strip()
        cifre.append(c)
        for f in c.forma:
            forma.append({"rand": bisect.bisect_right(inceputuri, c.start), "text": c.text, "problema": f})
    cifre.sort(key=lambda c: c.start)
    forma.sort(key=lambda f: f["rand"])
    doc = Document(nume, text, linii, inceputuri, titluri, zone, sectiuni, _blocuri(linii), cifre, forma, exclus,
                   {(c.start, c.end) for c in cifre})
    doc.posibil_rupte = _posibil_rupte(doc, t)
    return doc


def _posibil_rupte(doc: Document, t: str) -> list:
    """Un întreg care se încheie cu o grupă de 1–3 cifre la capătul unui rând, urmat de o cifră care începe cu exact trei
    cifre la începutul rândului următor („20⏎579”): poate fi un număr rupt. Nu se unește; se dă unui om de privit."""
    dupa_sfarsit = {c.end: c for c in doc.cifre}
    dupa_inceput = {c.start: c for c in doc.cifre}
    out = []
    for i in range(len(doc.linii) - 1):
        rand = t[doc.inceputuri[i]:doc.inceputuri[i] + len(doc.linii[i])]
        urm = t[doc.inceputuri[i + 1]:doc.inceputuri[i + 1] + len(doc.linii[i + 1])]
        c1 = dupa_sfarsit.get(doc.inceputuri[i] + len(rand.rstrip()))
        c2 = dupa_inceput.get(doc.inceputuri[i + 1] + re.match(r"[ \t>]*", urm).end())   # și în citate („> ”)
        if c1 is None or c2 is None or c1.b is not None:
            continue
        if not re.search(r"(?<![\d,])\d{1,3}$", c1.text) or not re.match(r"\d{3}(?!\d)", c2.text):
            continue
        context = re.sub(r"\s+", " ", doc.linii[i][-60:] + " ⏎ " + doc.linii[i + 1][:60]).strip()
        out.append({"rand": i + 1, "zona": doc.zona_randului[i], "text": f"{c1.text} | {c2.text}", "context": context})
    return out


# ---------------------------------------------------------------------------------------------------------------------
# Găsirea frazei


def _numar_titlu(t: str) -> str | None:
    m = re.match(r"^(\d+(?:\.\d+)*|Anexa\s+[A-Z])\b", t)
    return m.group(1) if m else None


def regiunea(doc: Document, sectiune: str) -> tuple[int, int, str | None]:
    """[început, sfârșit) al subsecțiunii cu titlul dat și un avertisment, dacă s-a găsit doar după număr ori deloc."""
    sectiune = sectiune.strip()
    prefix = sectiune[:-1].rstrip() if sectiune.endswith("…") else (sectiune[:-3].rstrip() if sectiune.endswith("...") else None)
    gasit, avert = None, None
    for k, (r, niv, t) in enumerate(doc.titluri):
        if t == sectiune or (prefix is not None and t.startswith(prefix)):
            gasit = k
            break
    if gasit is None and _numar_titlu(sectiune):
        for k, (r, niv, t) in enumerate(doc.titluri):
            if _numar_titlu(t) == _numar_titlu(sectiune):
                gasit, avert = k, f"titlul secțiunii s-a schimbat: „{t}”"
                break
    if gasit is None:
        return 0, len(doc.text), "secțiunea negăsită; fraza s-a căutat în tot documentul"
    r, niv, _ = doc.titluri[gasit]
    sf = len(doc.text)
    for r2, niv2, _ in doc.titluri[gasit + 1:]:
        if niv2 <= niv:
            sf = doc.inceputuri[r2]
            break
    return doc.inceputuri[r], sf, avert


def tipar_incipit(incipit: str) -> re.Pattern:
    cuvinte = incipit.split()
    if not cuvinte:
        raise Nevalid("incipitul e gol")
    return re.compile(r"[\s*_]+".join(re.escape(c) for c in cuvinte))


def tipar_cifra(cifra: str) -> re.Pattern:
    bucati = []
    for ch in cifra.strip():
        if re.fullmatch(SP, ch):
            bucati.append(SP)
        elif ch in "−-":
            bucati.append("[−-]")
        elif ch in "–—":
            bucati.append("[–—-]")
        else:
            bucati.append(re.escape(ch))
    return re.compile(r"(?<![\d,.])" + "".join(bucati) + rf"(?!\d|,\d|{SP}\d{{3}}(?!\d))")


def gaseste_fraza(doc: Document, sectiune: str, incipit: str, cifra: str):
    """(start, end) al cifrei în frază, plus avertismentul; ori (None, motiv)."""
    ti, tc = tipar_incipit(incipit), tipar_cifra(cifra)
    s, e, avert = regiunea(doc, sectiune)
    vazut, bucata = False, False
    for zona, (zs, ze) in (("secțiune", (s, e)), ("document", (0, len(doc.text)))):
        for mi in ti.finditer(doc.text, zs, ze):
            vazut = True
            _, sf_bloc = doc.bloc(mi.start())
            for mc in tc.finditer(doc.text, mi.start(), max(sf_bloc, mi.end())):
                if (mc.start(), mc.end()) not in doc.capete:
                    bucata = True       # „579” din „20 579”, „7,0%” din „−7,0%”, „336” din „≈336”, un capăt de interval
                    continue
                if not s <= mc.start() < e:
                    avert = "fraza s-a găsit în afara secțiunii date"
                return (mc.start(), mc.end()), avert
        if (s, e) == (0, len(doc.text)):
            break
    if bucata:
        return None, ("cifra nu e întreagă în frază: se potrivește doar cu o bucată de text (o parte dintr-o cifră, "
                      "fără semnul, „≈” ori mia ei, un capăt de interval) ori cu un număr care nu e cifră")
    return None, ("cifra nu mai e în frază" if vazut else "primele cuvinte nu se mai găsesc")


# ---------------------------------------------------------------------------------------------------------------------
# Extragerea valorilor din fișiere


def _factor(spec: str) -> tuple[str, float]:
    m = re.search(r"\*(\d+(?:\.\d+)?)$", spec)
    if m and not spec.startswith("calc:"):
        return spec[:m.start()], float(m.group(1))
    return spec, 1.0


def _imparte(text: str, sep: str) -> list[str]:
    """Împarte după `sep`, dar nu înăuntrul parantezelor drepte (un nume scris „[…]” se ia întocmai)."""
    parti, bucata, adanc = [], [], 0
    for ch in text:
        if ch == "[":
            adanc += 1
        elif ch == "]" and adanc:
            adanc -= 1
        if ch == sep and adanc == 0:
            parti.append("".join(bucata))
            bucata = []
        else:
            bucata.append(ch)
    if adanc:
        raise Nevalid(f"o paranteză dreaptă „[” nu se închide în „{text}”")
    parti.append("".join(bucata))
    return parti


def _literal(parte: str) -> tuple[str, bool]:
    """„[nume]” → („nume”, True): numele se ia întocmai; altfel (partea, False)."""
    p = parte.strip()
    if p.startswith("["):
        adanc = 0
        for i, ch in enumerate(p):
            if ch == "[":
                adanc += 1
            elif ch == "]":
                adanc -= 1
                if adanc == 0:
                    if i == len(p) - 1:
                        return p[1:-1], True
                    break
    return p, False


def _cale_relativa(cale: str) -> None:
    if cale and (cale.startswith(("/", "\\")) or ":" in cale or ".." in re.split(r"[/\\]", cale)):
        raise Nevalid(f"calea „{cale}” trebuie să fie relativă, în depozit")


def desface_acolade(cale: str) -> list[str]:
    """„a_{1,2}_{x,}.csv” → a_1_x.csv, a_1_.csv, a_2_x.csv, a_2_.csv (ca la verificatorul de trimiteri: o acoladă cu cel
    puțin o virgulă, variantele fără spațiile de la capete; o acoladă fără virgulă rămâne în cale). Fără repetări."""
    m = ACOLADA.search(cale)
    if not m:
        return [cale]
    out = []
    for x in m.group(1).split(","):
        for v in desface_acolade(cale[:m.start()] + x.strip() + cale[m.end():]):
            if v not in out:
                out.append(v)
    return out


def _fisiere(radacina: Path, fisier: str) -> list[Path]:
    if not fisier:
        raise Nevalid("lipsește fișierul")
    variante = desface_acolade(fisier)
    din = f" (din {fisier})" if len(variante) > 1 else ""
    toate = []
    for v in variante:
        _cale_relativa(v)
        if any(ch in v for ch in "*?["):
            gasite = sorted(Path(p) for p in glob.glob(str(radacina / v)))
            if not gasite:
                raise Lipsa(f"niciun fișier nu se potrivește cu {v}{din}")
        else:
            gasite = [radacina / v]
            if not gasite[0].is_file():
                raise Lipsa(f"fișierul {v} lipsește{din}")
        for g in gasite:
            if g not in toate:
                toate.append(g)
    return toate


def _agrega(valori, agregare: str):
    if agregare == "abs":
        return abs(_agrega(valori, "valoare"))
    if agregare == "valoare":
        if isinstance(valori, (list, tuple)):
            if len(valori) == 1:
                return float(valori[0])
            raise Nevalid(f"„valoare” cere o singură valoare, nu {len(valori)}")
        return float(valori)
    v = [float(x) for x in (valori if isinstance(valori, (list, tuple)) else [valori])]
    if agregare == "numar":
        return float(len(v))
    if not v:
        raise Lipsa("nicio valoare de agregat")
    if agregare == "suma":
        return float(sum(v))
    if agregare == "medie":
        return float(sum(v) / len(v))
    if agregare == "mediana":
        s = sorted(v)
        n = len(s)
        return float(s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2)
    if agregare == "min-max":
        return (min(v), max(v))
    if agregare == "max":
        return float(max(v))
    if agregare == "min":
        return float(min(v))
    raise Nevalid(f"agregarea „{agregare}” nu se aplică aici")


def _json_noduri(radacina: Path, rand: dict, cale: str) -> list:
    """Valorile de la capătul căii, din toate fișierele, așa cum sunt (o listă rămâne listă, un text rămâne text)."""
    noduri = []
    for p in _fisiere(radacina, rand["fisier"]):
        try:
            obiect = json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError as ex:
            raise Lipsa(f"{rand['fisier']} nu e JSON valid: {ex}") from None
        curente = [obiect]
        for bucata in [c for c in _imparte(cale, ".") if c != ""]:
            cheie, literal = _literal(bucata)
            urm = []
            for o in curente:
                if cheie == "*" and not literal:
                    if isinstance(o, dict):
                        urm.extend(o.values())
                    elif isinstance(o, list):
                        urm.extend(o)
                    else:
                        raise Lipsa(f"cheia „{cale}”: „*” pe o valoare simplă")
                elif isinstance(o, dict):
                    if cheie not in o:
                        raise Lipsa(f"cheia „{cale}” lipsește din {rand['fisier']} (lipsește „{cheie}”)")
                    urm.append(o[cheie])
                elif isinstance(o, list) and re.fullmatch(r"-?\d+", cheie):
                    k = int(cheie)
                    if not -len(o) <= k < len(o):
                        raise Lipsa(f"cheia „{cale}” lipsește din {rand['fisier']} (indicele {k})")
                    urm.append(o[k])
                else:
                    raise Lipsa(f"cheia „{cale}” lipsește din {rand['fisier']} (lipsește „{cheie}”)")
            curente = urm
        noduri.extend(curente)
    return noduri


def _json(radacina: Path, rand: dict, cale: str):
    valori = []
    for v in _json_noduri(radacina, rand, cale):
        if isinstance(v, list):
            valori.extend(v)
        else:
            valori.append(v)
    for v in valori:
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise Lipsa(f"cheia „{cale}” din {rand['fisier']} nu e un număr: {v!r}")
    return valori


def _cheie_distincta(v):
    if isinstance(v, bool):
        return ("adevărat/fals", v)
    if isinstance(v, (int, float)):
        return ("număr", float(v))
    if isinstance(v, str) or v is None:
        return ("text", v)
    return ("json", json.dumps(v, sort_keys=True, ensure_ascii=False))


def _numara(noduri: list, agregare: str, sursa: str) -> float:
    """Numărările la json:: lungime pe nodurile întregi; numar_adevarate și distincte pe valorile lor (listele desfăcute)."""
    if agregare == "lungime":
        if not noduri:
            raise Lipsa(f"{sursa}: nicio listă de măsurat")
        for v in noduri:
            if not isinstance(v, (list, dict)):
                raise Lipsa(f"{sursa}: „lungime” cere o listă ori un obiect, nu {v!r}")
        return float(sum(len(v) for v in noduri))
    plate = []
    for v in noduri:
        plate.extend(v if isinstance(v, list) else [v])
    if not plate:
        raise Lipsa(f"{sursa}: nicio valoare de numărat")
    if agregare == "numar_adevarate":
        for v in plate:
            if not isinstance(v, bool):
                raise Lipsa(f"{sursa}: „numar_adevarate” cere valori adevărat/fals, nu {v!r}")
        return float(sum(plate))
    if agregare == "distincte":
        return float(len({_cheie_distincta(v) for v in plate}))
    raise Nevalid(f"agregarea „{agregare}” nu e o numărare")


def _filtreaza(df, filtru: str):
    import pandas as pd

    if filtru.strip() in ("", "*"):
        return df
    masca = pd.Series(True, index=df.index)
    for cond in _imparte(filtru, ","):
        cond = cond.strip()
        m = re.fullmatch(r"([^=!~]+?)\s*(!=|=|~)\s*(.*)", cond, re.S)
        if not m:
            raise Nevalid(f"condiția „{cond}” nu se înțelege")
        col, op, val = m.group(1).strip(), m.group(2), m.group(3).strip()
        if col not in df.columns:
            raise Lipsa(f"coloana „{col}” lipsește")
        s = df[col]
        text = s.astype(str).where(s.notna(), "")       # o celulă goală e „”, la orice versiune de pandas
        nume, literal = _literal(val)
        if op == "~":
            masca &= text.map(lambda x: fnmatch.fnmatchcase(x, val)).astype(bool)
        elif op == "=" and not literal and re.fullmatch(r"-?\d+(?:\.\d+)?\.\.-?\d+(?:\.\d+)?", val):
            lo, hi = (float(x) for x in val.split(".."))
            num = pd.to_numeric(s, errors="coerce")
            masca &= (num >= lo) & (num <= hi)
        else:
            variante = {nume} if literal else set(val.split("|"))
            potrivit = text.isin(variante).astype(bool)
            num = pd.to_numeric(s, errors="coerce")
            for v in variante:
                try:
                    potrivit |= num == float(v)
                except ValueError:
                    pass
            masca &= potrivit if op == "=" else ~potrivit
    return df[masca]


def _e_program(nume: str) -> bool:
    """„NUME=bandă:strategie,…” (forma lui `--program` din `analiza` și `decizie`)."""
    return "=" in nume and ":" in nume.partition("=")[2]


def _benzi(radacina: Path, text: str) -> list:
    """Benzile unui program: textul de la `--benzi` ori, cu „din:<fișier JSON>”, câmpul „benzi_analiza” al unei decizii."""
    from romana.control.analiza import parse_bands

    text = text.strip()
    if text.startswith("din:"):
        cale = text[4:].strip()
        _cale_relativa(cale)
        p = radacina / cale
        if not p.is_file():
            raise Lipsa(f"fișierul benzilor {cale} lipsește")
        try:
            obiect = json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError as ex:
            raise Lipsa(f"{cale} nu e JSON valid: {ex}") from None
        if not isinstance(obiect, dict) or not isinstance(obiect.get("benzi_analiza"), str):
            raise Lipsa(f"{cale} nu are câmpul „benzi_analiza”")
        text = obiect["benzi_analiza"]
    benzi = parse_bands(text)
    if not benzi:
        raise Nevalid("benzile programului sunt goale")
    return benzi


def perechi(df, valoare: str, a: str, b: str, benzi=None):
    """Seriile perechilor (scenariu × seed) pentru A și B, cu tabelul proiectului (`analiza.pivot`). Un nume care nu e o
    strategie din fișier, dar are forma „NUME=bandă:strategie,…”, e un program pe benzi (`analiza.add_program`), cu
    benzile date ori, fără ele, cu cele implicite ale `analiza`."""
    from romana.control.analiza import BENZI_IMPLICITE, add_program, band_of, parse_bands, parse_program, pivot

    model = "model" if "model" in df.columns else ("strategie" if "strategie" in df.columns else None)
    for col in (model, "scenariu", "seed", valoare):
        if col is None or col not in df.columns:
            raise Lipsa(f"coloana „{col or 'model/strategie'}” lipsește")
    d = df[[model, "scenariu", "seed", valoare]].set_axis(["model", "scenariu", "seed", "valoare"], axis=1)
    d = d.drop_duplicates(["model", "scenariu", "seed"], keep="last")
    p = pivot(d)
    for s in (a, b):
        if s in p.columns:
            continue
        if not _e_program(s):
            raise Lipsa(f"strategia „{s}” lipsește")
        nume, comp = parse_program(s)
        lipsesc = [x for x in comp.values() if x not in p.columns]
        if lipsesc:
            raise Lipsa(f"programul „{nume}”: lipsesc strategiile {', '.join(lipsesc)}")
        bz = benzi if benzi is not None else parse_bands(BENZI_IMPLICITE)
        # ca în `decizie.py`: fiecare scenariu trebuie să aibă o strategie în program; altfel perechile lui ar ieși în
        # tăcere din socoteală (o bandă uitată ori scrisă greșit)
        fara = {}
        for sc in p.index.get_level_values("scenariu").unique():
            fara.setdefault(band_of(sc, bz), []).append(sc)
        fara = {bd: scs for bd, scs in fara.items() if bd not in comp}
        if fara:
            ce = "; ".join((f"banda „{bd}” n-are strategie" if bd is not None else "nicio bandă nu-i cuprinde")
                           + f" ({', '.join(sorted(scs)[:3])}{', …' if len(scs) > 3 else ''})"
                           for bd, scs in sorted(fara.items(), key=lambda x: str(x[0])))
            raise Lipsa(f"programul „{nume}”: {ce}")
        p = add_program(p, s, comp, bz)
        if not p[s].notna().any():
            raise Lipsa(f"programul „{nume}” nu are nicio valoare: benzile nu se potrivesc cu scenariile")
    return p[a], p[b], d


def alegere(df, valoare: str, a: str, b: str, benzi=None) -> float:
    """Convenția alegerilor: scorul lui A față de B ca în fișierele `_alegere.json` ale `romana.control.validare`
    (`relative_table`, apoi media pe scenarii, ca în `validare.choice`). Fiecare strategie intră cu toate seed-urile ei
    (fără perechi; un rând repetat intră în medie); scenariile fără valoare la A ori la B nu intră. Doar strategiile din
    fișier: un program pe benzi n-are convenția alegerilor (pentru el: „mm” ori „rel_pe_perechi”)."""
    import pandas as pd

    from romana.control.validare import relative_table

    if benzi is not None:
        raise Nevalid("„alegere” nu primește benzi: e pentru strategiile din fișier")
    model = "model" if "model" in df.columns else ("strategie" if "strategie" in df.columns else None)
    for col in (model, "scenariu", valoare):
        if col is None or col not in df.columns:
            raise Lipsa(f"coloana „{col or 'model/strategie'}” lipsește")
    nume = set(df[model].astype(str))
    for s in (a, b):
        if s not in nume:
            if _e_program(s):
                raise Nevalid(f"„alegere” nu se aplică programului „{s}”: convenția alegerilor e doar pentru "
                              "strategiile din fișier (pentru programe: mm ori rel_pe_perechi)")
            raise Lipsa(f"strategia „{s}” lipsește")
    lung = df[df[model].astype(str).isin([a, b])][[model, "scenariu", valoare]]
    lung = lung.set_axis(["model", "scenariu", "pierdere_h"], axis=1).assign(model=lambda x: x["model"].astype(str))
    lung["pierdere_h"] = pd.to_numeric(lung["pierdere_h"], errors="coerce")
    v = float(relative_table(lung, ref=b).loc[a].mean())
    if not math.isfinite(v):
        raise Lipsa(f"„{a}” și „{b}” n-au niciun scenariu cu valori la amândouă")
    return v


def agregare_pe_perechi(df, valoare: str, a: str, b: str, agregare: str, benzi=None) -> float:
    if agregare == ALEGERE:
        return alegere(df, valoare, a, b, benzi)
    sa, sb, d = perechi(df, valoare, a, b, benzi)
    if agregare in DIN_COMPARE:
        # statisticile pe perechi chiar din `analiza.compare`, cu care s-au scris cifrele capitolului 9: aceleași perechi
        # (amândouă cu valoare), „mai bun” = pierdere strict mai mică (o egalitate nu e „mai bun”), p_t = ttest_rel pe ore
        from romana.control.analiza import compare

        r = compare(sa, sb)
        if not r.get("n"):
            raise Lipsa("nicio pereche")
        v = float(r[DIN_COMPARE[agregare]])
        if not math.isfinite(v):
            raise Lipsa(f"„{agregare}” nu are valoare pe {r['n']} perechi (testul t cere cel puțin două)")
        return v
    if agregare == "wilcoxon_nz":
        from romana.control.decizie import compara

        return float(compara(sa, sb)["p_wilcoxon"])
    if agregare == "mm":
        import pandas as pd

        from romana.control.validare import relative_table

        if {a, b} <= set(d["model"]):
            lung = d[d["model"].isin([a, b])]
        else:                                   # un program: rândurile lui vin din tabelul perechilor
            lung = pd.concat([s.dropna().rename("valoare").reset_index().assign(model=n) for n, s in ((a, sa), (b, sb))],
                             ignore_index=True)
        t = relative_table(lung.rename(columns={"valoare": "pierdere_h"}), ref=b)
        return float(t.loc[a].mean())
    if agregare == "tot":
        m = sa.notna() & sb.notna()
        if not m.any():
            raise Lipsa("nicio pereche")
        return float((sa[m].sum() - sb[m].sum()) / sb[m].sum() * 100)
    raise Nevalid(f"agregarea „{agregare}” nu e pe perechi")


def _csv(radacina: Path, rand: dict, spec: str):
    import pandas as pd

    parti = _imparte(spec, "/")
    if len(parti) == 2:
        filtru, coloana, agr = parti[0], parti[1], rand["agregare"] or "valoare"
    elif len(parti) == 3:
        filtru, coloana, agr = parti
        if rand["agregare"] == "abs" and agr != "abs":
            v = _csv(radacina, {**rand, "agregare": agr}, spec)
            if isinstance(v, tuple):
                raise Nevalid("„abs” nu se aplică unui interval (min-max)")
            return abs(v)
        if rand["agregare"] and agr != rand["agregare"]:
            raise Nevalid(f"agregarea din extragere („{agr}”) nu e cea din coloană („{rand['agregare']}”)")
    else:
        raise Nevalid("csv: cere <filtru>/<coloana>/<agregare>")
    cadre = []
    for p in _fisiere(radacina, rand["fisier"]):
        try:
            cadre.append(pd.read_csv(p))
        except Exception as ex:                       # noqa: BLE001 – orice fișier stricat devine „lipsă”, numit
            raise Lipsa(f"{rand['fisier']} nu se poate citi ca CSV: {ex}") from None
    df = _filtreaza(pd.concat(cadre, ignore_index=True), filtru)
    if agr in DOUA_STRATEGII:
        bucati = [_literal(x)[0] for x in _imparte(coloana, ":")]
        if len(bucati) not in (3, 4):
            raise Nevalid("agregările pe perechi și „alegere” cer coloana <valoare>:<A>:<B>[:<benzi>]")
        benzi = _benzi(radacina, bucati[3]) if len(bucati) == 4 else None
        return agregare_pe_perechi(df, *bucati[:3], agr, benzi=benzi)
    if agr == "raport":
        bucati = [_literal(x)[0] for x in _imparte(coloana, ":")]
        if len(bucati) != 2:
            raise Nevalid("„raport” cere coloana <A>:<B> (suma lui A pe suma lui B)")
        for c in bucati:
            if c not in df.columns:
                raise Lipsa(f"coloana „{c}” lipsește din {rand['fisier']}")
        sus, jos = (pd.to_numeric(df[c], errors="coerce") for c in bucati)
        m = sus.notna() & jos.notna()
        if not m.any():
            raise Lipsa(f"filtrul „{filtru}” nu lasă niciun rând cu valori la {bucati[0]} și {bucati[1]}")
        if float(jos[m].sum()) == 0:
            raise Lipsa(f"„raport”: suma lui {bucati[1]} e zero")
        return float(sus[m].sum()) / float(jos[m].sum())
    coloana = _literal(coloana)[0]
    if agr in NUMARARI:
        if agr == "lungime":
            raise Nevalid("„lungime” e doar la json:; la csv:, numărul rândurilor e „numar”, cu coloana „*”")
        if coloana not in df.columns:
            raise Lipsa(f"coloana „{coloana}” lipsește din {rand['fisier']}")
        serie = df[coloana].dropna()
        if not len(serie):
            raise Lipsa(f"filtrul „{filtru}” nu lasă nicio valoare în coloana „{coloana}”")
        if agr == "distincte":
            if pd.api.types.is_numeric_dtype(serie) and not pd.api.types.is_bool_dtype(serie):
                return float(serie.astype(float).nunique())
            return float(serie.astype(str).str.strip().nunique())
        adevar = {"true": True, "false": False}
        valori = []
        for x in serie:
            if isinstance(x, bool) or type(x).__name__ == "bool_":
                valori.append(bool(x))
            elif isinstance(x, str) and x.strip().lower() in adevar:
                valori.append(adevar[x.strip().lower()])
            else:
                raise Lipsa(f"„numar_adevarate” cere în coloana „{coloana}” valori True/False, nu {x!r}")
        return float(sum(valori))
    if agr == "numar" and coloana in ("*", ""):
        return float(len(df))
    if coloana not in df.columns:
        raise Lipsa(f"coloana „{coloana}” lipsește din {rand['fisier']}")
    serie = pd.to_numeric(df[coloana], errors="coerce").dropna()
    if agr in ("valoare", "abs") and len(serie) != 1:
        raise Lipsa(f"filtrul „{filtru}” dă {len(serie)} rânduri, nu unul")
    return _agrega(list(serie), agr)


_LIPSESTE = object()
_INDICE = re.compile(r"\[(-?\d+|'[^'\]]*'|\"[^\"\]]*\")\]")


def _sursa_modulului(radacina: Path, modul: str) -> Path | None:
    cale = radacina / "src" / Path(*modul.split("."))
    for sursa in (cale.with_suffix(".py"), cale / "__init__.py"):
        if sursa.is_file():
            return sursa
    return None


def _arbore(radacina: Path, modul: str):
    sursa = _sursa_modulului(radacina, modul)
    if sursa is None:
        raise Lipsa(f"modulul {modul} lipsește")
    return ast.parse(sursa.read_text(encoding="utf-8"))


def _constanta(corp: list, nume: str):
    """Ultima atribuire de la nivelul corpului (modulul ori clasa) a numelui; nodul valorii ori _LIPSESTE."""
    gasit = _LIPSESTE
    for nod in corp:
        tinte = nod.targets if isinstance(nod, ast.Assign) else ([nod.target] if isinstance(nod, ast.AnnAssign) else [])
        if any(isinstance(t, ast.Name) and t.id == nume for t in tinte) and nod.value is not None:
            gasit = nod.value
    return gasit


def _literala(nod, arbore, unde: str):
    """Valoarea unui nod: o literală (ast.literal_eval) ori numele unei constante literale a modulului. Nu rulează nimic."""
    if isinstance(nod, ast.Name):
        tinta = _constanta(arbore.body, nod.id)
        if tinta is _LIPSESTE or isinstance(tinta, ast.Name):
            raise Lipsa(f"{unde}: „{nod.id}” nu e o constantă literală a modulului")
        nod = tinta
    try:
        return ast.literal_eval(nod)
    except ValueError:
        raise Lipsa(f"{unde} nu e o constantă literală") from None


def _implicit_parametru(corp: list, functie: str, param: str, unde: str):
    noduri = [n for n in corp if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == functie]
    if not noduri:
        return _LIPSESTE
    a = noduri[-1].args
    pozitionale = a.posonlyargs + a.args
    perechi = list(zip(pozitionale[len(pozitionale) - len(a.defaults):], a.defaults))
    perechi += [(x, d) for x, d in zip(a.kwonlyargs, a.kw_defaults) if d is not None]
    for arg, implicit in perechi:
        if arg.arg == param:
            return implicit
    if any(x.arg == param for x in pozitionale + a.kwonlyargs):
        raise Lipsa(f"{unde}: parametrul „{param}” n-are valoare implicită")
    raise Lipsa(f"{unde}: parametrul „{param}” lipsește")


def _implicit_argparse(arbore, optiune: str, unde: str):
    gasite = []
    for nod in ast.walk(arbore):
        if not (isinstance(nod, ast.Call) and isinstance(nod.func, ast.Attribute) and nod.func.attr == "add_argument"):
            continue
        if optiune not in [x.value for x in nod.args if isinstance(x, ast.Constant) and isinstance(x.value, str)]:
            continue
        implicit = [k.value for k in nod.keywords if k.arg == "default"]
        if not implicit:
            raise Lipsa(f"{unde}: add_argument(„{optiune}”) n-are default= scris")
        gasite.append(_literala(implicit[0], arbore, unde))
    if not gasite:
        raise Lipsa(f"{unde}: niciun add_argument(„{optiune}”)")
    if len({repr(g) for g in gasite}) > 1:
        raise Nevalid(f"{unde}: opțiunea apare în mai multe add_argument, cu valori diferite: {gasite}")
    return gasite[0]


def _const(radacina: Path, spec: str):
    m = re.fullmatch(r"([\w.]+?)(?:\(([^()]*)\))?((?:\[(?:-?\d+|'[^'\]]*'|\"[^\"\]]*\")\])*)", spec)
    if not m:
        raise Nevalid(f"const: „{spec}” nu are forma <modul>.<NUME>, <modul>.<functie>(<param>) ori <modul>(--<optiune>)")
    cale, param, indici = m.group(1), m.group(2), m.group(3)
    parti = cale.split(".")
    if any(not re.fullmatch(r"[A-Za-z_]\w*", p) for p in parti):
        raise Nevalid(f"const: „{spec}”: calea „{cale}” nu e un nume de modul cu puncte")
    if param is not None and param.startswith("-"):
        if not re.fullmatch(r"-{1,2}[A-Za-z0-9][\w-]*", param):
            raise Nevalid(f"const: „{spec}”: opțiunea „{param}” nu e un nume de opțiune")
        arbore = _arbore(radacina, cale)
        valoare = _implicit_argparse(arbore, param, f"{cale}({param})")
    elif param is not None:
        if len(parti) < 2 or not re.fullmatch(r"[A-Za-z_]\w*", param):
            raise Nevalid(f"const: „{spec}” nu are forma <modul>.<functie>(<param>)")
        unde = f"{cale}({param})"
        nod = _LIPSESTE
        if _sursa_modulului(radacina, ".".join(parti[:-1])) is not None:
            arbore = _arbore(radacina, ".".join(parti[:-1]))
            nod = _implicit_parametru(arbore.body, parti[-1], param, unde)
        if nod is _LIPSESTE and len(parti) >= 3 and _sursa_modulului(radacina, ".".join(parti[:-2])) is not None:
            arbore = _arbore(radacina, ".".join(parti[:-2]))
            clase = [n for n in arbore.body if isinstance(n, ast.ClassDef) and n.name == parti[-2]]
            if clase:
                nod = _implicit_parametru(clase[-1].body, parti[-1], param, unde)
        if nod is _LIPSESTE:
            if _sursa_modulului(radacina, ".".join(parti[:-1])) is None and (
                    len(parti) < 3 or _sursa_modulului(radacina, ".".join(parti[:-2])) is None):
                raise Lipsa(f"modulul lui {cale} lipsește")
            raise Lipsa(f"funcția {cale} lipsește")
        valoare = _literala(nod, arbore, unde)
    else:
        if len(parti) < 2:
            raise Nevalid(f"const: „{spec}” nu are forma <modul>.<NUME>")
        modul, nume = ".".join(parti[:-1]), parti[-1]
        arbore = _arbore(radacina, modul)
        nod = _constanta(arbore.body, nume)
        if nod is _LIPSESTE:
            raise Lipsa(f"constanta {nume} lipsește din {modul}")
        try:
            valoare = ast.literal_eval(nod)
        except ValueError:
            raise Lipsa(f"{modul}.{nume} nu e o constantă literală") from None
    for idx in _INDICE.findall(indici):
        cheie = idx[1:-1] if idx[0] in "'\"" else int(idx)
        try:
            valoare = valoare[cheie]
        except (IndexError, TypeError, KeyError):
            raise Lipsa(f"indicele [{idx}] lipsește din {cale}") from None
    if isinstance(valoare, bool) or not isinstance(valoare, (int, float)):
        raise Lipsa(f"{cale} nu e un număr")
    return valoare


def numara_teste(radacina: Path, tinta: str) -> int:
    """Numărul testelor dintr-un dosar ori dintr-un fișier, cu încărcătorul unittest (nu cu grep)."""
    p = radacina / tinta
    if not p.exists():
        raise Lipsa(f"{tinta} lipsește")
    dosar, tipar = (p, "test*.py") if p.is_dir() else (p.parent, p.name)
    adaugate = [str(dosar), str(radacina / "src")]
    vechi = list(sys.path)
    sys.path[:0] = [a for a in adaugate if a not in sys.path]
    try:
        suita = unittest.TestLoader().discover(str(dosar), pattern=tipar, top_level_dir=str(dosar))
    finally:
        sys.path[:] = vechi

    def frunze(s):
        for t in s:
            if isinstance(t, unittest.TestSuite):
                yield from frunze(t)
            else:
                yield t

    cazuri = list(frunze(suita))
    picate = [t.id() for t in cazuri if type(t).__name__ == "_FailedTest"]
    if picate:
        raise Lipsa(f"modulele de test nu se încarcă: {', '.join(picate)}")
    return len(cazuri)


_OPERATII = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
             ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos}


def _calc(formula: str, valoare_rand) -> float:
    nume = {}

    def inlocuieste(m):
        k = "_" + m.group(0).replace("-", "_")
        nume[k] = m.group(0)
        return k

    expr = re.sub(r"L-\d{4}", inlocuieste, formula.replace("−", "-").replace("×", "*").replace("·", "*").replace(",", "."))
    try:
        arbore = ast.parse(expr, mode="eval")
    except SyntaxError:
        raise Nevalid(f"formula „{formula}” nu se înțelege") from None

    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
            return float(n.value)
        if isinstance(n, ast.BinOp) and type(n.op) in _OPERATII:
            return _OPERATII[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in _OPERATII:
            return _OPERATII[type(n.op)](ev(n.operand))
        if (isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "abs" and len(n.args) == 1
                and not n.keywords):
            return abs(ev(n.args[0]))
        if isinstance(n, ast.Name) and n.id in nume:
            v = valoare_rand(nume[n.id])
            if isinstance(v, tuple):
                raise Nevalid(f"rândul {nume[n.id]} dă un interval, nu o valoare")
            return float(v)
        raise Nevalid(f"formula „{formula}” are o parte nepermisă")

    try:
        return ev(arbore)
    except ZeroDivisionError:
        raise Lipsa(f"formula „{formula}” împarte la zero") from None


class Extractor:
    """Valoarea din fișier a fiecărui rând, cu memorie (calc: poate cere alte rânduri)."""

    def __init__(self, radacina: Path, randuri: dict):
        self.radacina, self.randuri, self.memorie, self.in_lucru = radacina, randuri, {}, set()

    def valoare(self, rid: str):
        if rid in self.memorie:
            return self.memorie[rid]
        if rid not in self.randuri:
            raise Lipsa(f"rândul {rid} lipsește din tabel")
        if rid in self.in_lucru:
            raise Nevalid(f"calc: cerc închis prin {rid}")
        self.in_lucru.add(rid)
        try:
            v = self._extrage(self.randuri[rid])
        finally:
            self.in_lucru.discard(rid)
        self.memorie[rid] = v
        return v

    def _extrage(self, rand: dict):
        spec, factor = _factor(rand["extragere"].strip())
        tip, _, rest = spec.partition(":")
        agr = rand["agregare"] or "valoare"
        if tip == "json" and agr in NUMARARI:
            v = _numara(_json_noduri(self.radacina, rand, rest), agr, f"{rand['fisier']} › {rest}")
        elif tip == "json":
            v = _agrega(_json(self.radacina, rand, rest), agr)
        elif tip == "csv":
            v = _csv(self.radacina, rand, rest)
        elif tip == "const":
            v = float(_const(self.radacina, rest))
            if agr == "abs":
                v = abs(v)
        elif tip == "test":
            v = float(numara_teste(self.radacina, rest or rand["fisier"]))
        elif tip == "calc":
            v = _calc(rest, self.valoare)
        else:
            raise Nevalid(f"extragerea „{rand['extragere']}” nu începe cu json:, csv:, calc:, const: ori test:")
        if isinstance(v, tuple):
            return (v[0] * factor, v[1] * factor)
        return v * factor


# ---------------------------------------------------------------------------------------------------------------------
# Compararea


def _tol(pas: float, ref: float) -> float:
    return pas / 2 + _eps(ref)


def _eps(ref: float) -> float:
    """Abaterea de calcul îngăduită: relativă, ca să nu acopere cifrele foarte mici (4·10⁻¹⁰)."""
    return 1e-9 * abs(ref) + 1e-300


def compara_cifra(c: Cifra, valoare, rotunjire: str) -> tuple[bool, str]:
    """Cifra scrisă față de valoarea din fișier: (trece, explicația)."""
    rot = rotunjire.strip() or "exact"
    pereche = isinstance(valoare, tuple)
    if rot in MARGINI:
        if c.interval:
            return False, f"regula „{rot}” cere în text o singură valoare, nu un interval"
        # cu o pereche din fișier (min-max), marginea privește fiecare valoare: capătul de sus la „cel_mult” și „sub”,
        # capătul de jos la „cel_putin” și „peste”
        sus = rot in ("cel_mult", "sub")
        t = c.a
        f = float((max(valoare) if sus else min(valoare)) if pereche else valoare)
        trece = {"cel_mult": f <= t + _eps(t), "cel_putin": f >= t - _eps(t), "sub": f < t, "peste": f > t}[rot]
        capat = (" (capătul de sus al min-max)" if sus else " (capătul de jos al min-max)") if pereche else ""
        return (True, "") if trece else (False, f"în fișier {f:g}{capat}, nu {MARGINI[rot]} {t:g}, cât scrie în text")
    if rot == "interval" and not (c.interval and pereche):
        return False, "regula „interval” cere în text și în fișier câte două capete"
    if c.interval != pereche:
        return False, ("textul are un interval, fișierul o singură valoare" if c.interval
                       else "fișierul dă un interval, textul o singură valoare")
    scrise = [(c.a, c.pas_a, c.pas_semnificativ_a)] + ([(c.b, c.pas_b, c.pas_semnificativ_b)] if c.interval else [])
    din_fisier = list(valoare) if pereche else [valoare]
    for (t, pas, pas_sem), f in zip(scrise, din_fisier):
        if rot == "exact":
            tol = _eps(f)
        elif rot.startswith("zecimale="):
            try:
                n = int(rot.split("=", 1)[1])
            except ValueError:
                return False, f"regula „{rot}” nu se înțelege"
            if not any(ch in SUP for ch in c.text) and not math.isclose(pas, 10.0 ** -n, rel_tol=1e-9):
                return False, f"în text {t:g} are alt număr de zecimale decât cere regula „{rot}”"
            tol = _tol(10.0 ** -n, f)
        elif rot == "aprox":
            tol = _tol(pas_sem if c.aprox else pas, f)   # fără „≈”, zerourile de la capăt sunt cifre scrise
        elif rot == "interval":
            tol = _tol(pas_sem if c.aprox else pas, f)
        else:
            return False, f"regula „{rot}” nu se înțelege"
        if abs(t - f) > tol:
            return False, f"în text {t:g}, în fișier {f:g} (abaterea îngăduită {tol:g})"
    return True, ""


# ---------------------------------------------------------------------------------------------------------------------
# Tabelul, excepțiile și verificarea


def citeste_legaturi(cale: Path) -> list[dict]:
    if not cale.is_file():
        raise EroareIntrare(f"tabelul legăturilor lipsește: {cale.name}")
    with open(cale, encoding="utf-8-sig", newline="") as f:
        cititor = csv.reader(f, delimiter=";")
        antet = next(cititor, None)
        if antet != COLOANE:
            raise EroareIntrare(f"antetul tabelului legăturilor trebuie să fie: {';'.join(COLOANE)}")
        randuri = []
        for n, rand in enumerate(cititor, 2):
            if not any(x.strip() for x in rand):
                continue
            if len(rand) != len(COLOANE):
                randuri.append({"_linia": n, "_eroare": f"are {len(rand)} coloane, nu {len(COLOANE)}",
                                **dict(zip(COLOANE, rand + [""] * len(COLOANE)))})
                continue
            d = {k: v.strip() for k, v in zip(COLOANE, rand)}
            d["_linia"] = n
            randuri.append(d)
    return randuri


def valideaza_rand(r: dict, documente: dict) -> None:
    if r.get("_eroare"):
        raise Nevalid(r["_eroare"])
    if not ID_RAND.match(r["id"]):
        raise Nevalid("id-ul trebuie să fie L-NNNN")
    if not TU_RAND.match(r["tu"]):
        raise Nevalid("tu trebuie să fie gol ori TU-NN")
    if r["document"] not in ("DOCUMENTATIE.md", "README.md"):
        raise Nevalid("documentul trebuie să fie DOCUMENTATIE.md ori README.md")
    if r["document"] not in documente:
        raise Nevalid(f"documentul {r['document']} nu s-a citit")
    for k in ("sectiune", "incipit", "cifra", "extragere"):
        if not r[k]:
            raise Nevalid(f"lipsește „{k}”")
    if r["agregare"] and r["agregare"] not in AGREGARI | DOUA_STRATEGII:
        raise Nevalid(f"agregarea „{r['agregare']}” nu există")
    rot = r["rotunjire"] or "exact"
    if not (rot in ("exact", "aprox", "interval") or rot in MARGINI or re.fullmatch(r"zecimale=\d+", rot)):
        raise Nevalid(f"rotunjirea „{rot}” nu există")
    if r["stare"] not in STARI:
        raise Nevalid(f"starea „{r['stare']}” nu există")
    tip = r["extragere"].split(":", 1)[0]
    for cale in (*desface_acolade(r["fisier"]), r["extragere"].split(":", 1)[1] if tip == "test" else ""):
        _cale_relativa(cale)
    if tip in ("json", "csv") and not r["fisier"]:
        raise Nevalid("json: și csv: cer fișierul")
    if tip == "test" and (r["agregare"] or "valoare") not in ("valoare", "numar"):
        raise Nevalid("test: dă numărul testelor: agregarea e „numar” ori „valoare”")
    if len(r["incipit"].split()) < 3:
        raise Nevalid("incipitul are mai puțin de 3 cuvinte")


def citeste_exceptii(cale: Path) -> dict:
    if not cale.is_file():
        raise EroareIntrare(f"excepțiile lipsesc: {cale.name}")
    try:
        ex = json.loads(cale.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise EroareIntrare(f"excepțiile nu sunt JSON valid: {e}") from None
    for cheie in ("acoperire_obligatorie", "zone_scutite", "etichete", "reguli", "exceptii"):
        if cheie not in ex:
            raise EroareIntrare(f"excepțiilor le lipsește „{cheie}”")
    for z in ex["zone_scutite"]:
        if not z.get("zona") or not z.get("motiv"):
            raise EroareIntrare("fiecare zonă scutită are „zona” și „motiv”")
    for e in ex["exceptii"]:
        for k in ("id", "document", "cifra", "motiv"):
            if not e.get(k):
                raise EroareIntrare(f"excepția {e.get('id', '?')} nu are „{k}”")
    return ex


def programe_cunoscute(radacina: Path) -> tuple[set, set]:
    """Numele N/N/N ale programelor (din coloana „model” ori „strategie”) și factorii variantelor de scenariu (_x0_8 →
    0,8, din coloana „scenariu”) din CSV-urile publice de rezultate (docs/rezultate, cu subdosarele). Un fișier care nu se
    citește ca text UTF-8 e lăsat deoparte."""
    programe, variante = set(), set()
    for p in sorted((Path(radacina) / "docs" / "rezultate").glob("**/*.csv")):
        try:
            with open(p, encoding="utf-8-sig", newline="") as f:
                cititor = csv.reader(f)
                antet = next(cititor, [])
                la_nume = [i for i, x in enumerate(antet) if x in ("model", "strategie")]
                la_scenariu = [i for i, x in enumerate(antet) if x == "scenariu"]
                if not (la_nume or la_scenariu):
                    continue
                for rand in cititor:
                    for i in la_nume:
                        if i < len(rand):
                            for m in PROGRAM_IN_NUME.finditer(rand[i]):
                                programe.add((int(m.group(1)), int(m.group(3)), int(m.group(4))))
                    for i in la_scenariu:
                        if i < len(rand):
                            for m in VARIANTA_IN_SCENARIU.finditer(rand[i]):
                                variante.add(round(float(f"{m.group(1)}.{m.group(2)}"), 6))
        except (UnicodeDecodeError, csv.Error, OSError):
            continue
    return programe, variante


def nume_de_program(doc: Document, programe: set, variante: set) -> dict:
    """{începutul cifrei: regula} pentru bucățile numelor de program N/N/N și pentru etichetele de variantă ×F din
    document (vezi documentația modulului); restul cifrelor nu se ating."""
    t, cifre, out = doc.text, doc.cifre, {}

    def simplu(c):
        return not (c.aprox or c.procent or c.interval) and re.fullmatch(r"\d{1,3}", c.text) is not None

    i = 0
    while i < len(cifre):
        j = i
        while j + 1 < len(cifre) and t[cifre[j].end:cifre[j + 1].start] == "/":
            j += 1
        sir = cifre[i:j + 1]
        if (len(sir) == 3 and all(simplu(c) for c in sir)
                and not t[max(0, sir[0].start - 1):sir[0].start] == "/" and not t[sir[-1].end:sir[-1].end + 1] == "/"
                and tuple(int(c.text) for c in sir) in programe):
            for c in sir:
                out[c.start] = REGULA_PROGRAM
        i = j + 1
    for c in cifre:
        if (re.fullmatch(r"\d+,\d+", c.text) and not (c.aprox or c.procent or c.interval)
                and t[max(0, c.start - 1):c.start] == "×" and t[max(0, c.start - 2):c.start - 1] not in ("≈", "~")
                and round(c.a, 6) in variante):
            out[c.start] = REGULA_VARIANTA
    return out


def _zona_obligatorie(zona: str, ex: dict) -> bool:
    return zona in ex["acoperire_obligatorie"]


def _relativ(radacina: Path, p: Path) -> str:
    try:
        return p.resolve().relative_to(radacina.resolve()).as_posix()
    except ValueError:
        return p.name


def tabelele(radacina: Path, legaturi) -> list[Path]:
    """Fișierele tabelului legăturilor: o cale, mai multe ori tipare (glob), în ordinea dată, fiecare o singură dată."""
    intrari = [legaturi] if isinstance(legaturi, (str, Path)) else list(legaturi)
    cai = []
    for x in intrari:
        x = str(x)
        if any(ch in x for ch in "*?["):
            gasite = sorted(Path(p) for p in glob.glob(str(radacina / x)))
            if not gasite:
                raise EroareIntrare(f"niciun tabel al legăturilor nu se potrivește cu {x}")
        else:
            gasite = [radacina / x]
        for p in gasite:
            if p.resolve() not in [c.resolve() for c in cai]:
                cai.append(p)
    if not cai:
        raise EroareIntrare("niciun tabel al legăturilor")
    return cai


def verifica(radacina: Path, doc: str = DOC_IMPLICIT, readme: str | None = README_IMPLICIT,
             legaturi=LEGATURI_IMPLICIT, exceptii: str = EXCEPTII_IMPLICIT) -> dict:
    radacina = Path(radacina)
    ex = citeste_exceptii(radacina / exceptii)
    surse = {"DOCUMENTATIE.md": doc}
    if readme:
        surse["README.md"] = readme
    documente, avertismente = {}, []
    for nume, cale in surse.items():
        p = radacina / cale
        if not p.is_file():
            if nume == "DOCUMENTATIE.md":
                raise EroareIntrare(f"documentul lipsește: {cale}")
            avertismente.append({"problema": f"{cale} lipsește; nu intră în verificare"})
            continue
        documente[nume] = incarca_document(nume, p.read_text(encoding="utf-8"), ex.get("etichete", []))
    randuri, tabele = [], []
    for p in tabelele(radacina, legaturi):
        nume_tabel = _relativ(radacina, p)
        tabele.append(nume_tabel)
        for r in citeste_legaturi(p):
            r["_tabel"] = nume_tabel
            randuri.append(r)

    nevalide, nepotriviri, lipsa, negasite, bune = [], [], [], [], []
    acoperite = {n: {} for n in documente}            # documentul → {start cifră: id-ul rândului}
    vazute = {}                                       # id → tabelul în care a apărut întâi
    valide = {}
    for r in randuri:
        try:
            valideaza_rand(r, documente)
            if r["id"] in vazute:
                alt = vazute[r["id"]]
                raise Nevalid("id dublat" + ("" if alt == r["_tabel"] else f" (și în {alt})"))
            vazute[r["id"]] = r["_tabel"]
            valide[r["id"]] = r
        except Nevalid as e:
            nevalide.append({"id": r.get("id", ""), "tabel": r["_tabel"], "linia": r["_linia"], "problema": str(e)})
    extractor = Extractor(radacina, valide)

    for r in valide.values():
        loc = {"id": r["id"], "document": r["document"], "sectiune": r["sectiune"], "cifra": r["cifra"]}
        if len(tabele) > 1:
            loc["tabel"] = r["_tabel"]
        d = documente[r["document"]]
        try:
            c = citeste_o_cifra(r["cifra"])
        except Nevalid as e:
            nevalide.append({"id": r["id"], "tabel": r["_tabel"], "linia": r["_linia"], "problema": str(e)})
            continue
        gasit, nota = gaseste_fraza(d, r["sectiune"], r["incipit"], r["cifra"])
        if gasit is None:
            negasite.append({**loc, "incipit": r["incipit"], "problema": nota})
        else:
            if nota:
                avertismente.append({**loc, "problema": nota})
            s, e = gasit
            for cd in d.cifre:
                if cd.start < e and s < cd.end:
                    acoperite[r["document"]][cd.start] = r["id"]
            loc["rand"] = d.rand(s) + 1
        try:
            v = extractor.valoare(r["id"])
        except Lipsa as e2:
            lipsa.append({**loc, "fisier": r["fisier"], "extragere": r["extragere"], "problema": str(e2)})
            continue
        except Nevalid as e2:
            nevalide.append({"id": r["id"], "tabel": r["_tabel"], "linia": r["_linia"], "problema": str(e2)})
            continue
        trece, de_ce = compara_cifra(c, v, r["rotunjire"])
        valoare_json = list(v) if isinstance(v, tuple) else v
        if trece:
            if gasit is not None:
                bune.append({**loc, "din_fisier": valoare_json})
        else:
            nepotriviri.append({**loc, "fisier": r["fisier"], "extragere": r["extragere"], "din_fisier": valoare_json,
                                "rotunjire": r["rotunjire"] or "exact", "problema": de_ce})

    # excepțiile declarate
    exceptate = {n: {} for n in documente}
    for e in ex["exceptii"]:
        d = documente.get(e["document"])
        if d is None:
            continue
        s, sf, _ = regiunea(d, e["sectiune"]) if e.get("sectiune") else (0, len(d.text), None)
        tc = tipar_cifra(e["cifra"])
        ti = tipar_incipit(e["incipit"]) if e.get("incipit") else None
        prinse = 0
        for m in tc.finditer(d.text, s, sf):
            if ti is not None:
                bs, be = d.bloc(m.start())
                if not ti.search(d.text, bs, be):
                    continue
            if (m.start(), m.end()) in d.capete:
                exceptate[e["document"]][m.start()] = f"{e['id']}: {e['motiv']}"
                prinse += 1
        if not prinse:
            avertismente.append({"id": e["id"], "document": e["document"], "cifra": e["cifra"],
                                 "problema": "excepția declarată nu mai găsește nicio cifră"})

    scutite = {z["zona"]: z["motiv"] for z in ex["zone_scutite"]}
    reguli = ex["reguli"]
    pe_reguli = {REGULA_PROGRAM: 0, REGULA_VARIANTA: 0}
    if reguli.get("nume_de_program", {}).get("activa", True):
        programe, variante = programe_cunoscute(radacina)
        din_reguli = {n: nume_de_program(d, programe, variante) for n, d in documente.items()}
    else:
        din_reguli = {n: {} for n in documente}
    externe = reguli.get("cifre_externe", {}).get("activa", False)
    formula_locala = reguli.get("masuratori_locale", {}).get("formula")
    zone_locale = set(reguli.get("masuratori_locale", {}).get("zone", []))
    fara, acoperire = [], {}
    for nume, d in documente.items():
        for cd in d.cifre:
            r0 = d.rand(cd.start)
            zona = d.zona_randului[r0]
            z = acoperire.setdefault(f"{nume} › {zona}", {"cifre": 0, "legate": 0, "exceptate": 0, "fara_legatura": 0,
                                                          "obligatorie": _zona_obligatorie(zona, ex)})
            z["cifre"] += 1
            if cd.start in acoperite[nume]:
                z["legate"] += 1
                continue
            motiv = None
            if cd.start in exceptate[nume]:
                motiv = exceptate[nume][cd.start]
            elif cd.start in din_reguli[nume]:
                motiv = din_reguli[nume][cd.start]
                pe_reguli[motiv] += 1
            elif zona in scutite:
                motiv = f"zona scutită {zona}"
            elif externe and "[^" in d.text[slice(*d.propozitia(cd.start))]:
                motiv = "cifră externă, cu notă de subsol"
            if motiv:
                z["exceptate"] += 1
                continue
            z["fara_legatura"] += 1
            if _zona_obligatorie(zona, ex):
                bs, be = d.propozitia(cd.start)
                context = re.sub(r"\s+", " ", d.text[bs:be]).strip()
                intrare = {"document": nume, "rand": r0 + 1, "zona": zona, "sectiune": d.sectiunea_randului[r0],
                           "cifra": cd.text, "context": context[:240]}
                bloc = d.text[slice(*d.bloc(cd.start))]
                if formula_locala and formula_locala in bloc and zona not in zone_locale:
                    intrare["nota"] = reguli["masuratori_locale"].get("motiv_in_afara", "")
                fara.append(intrare)

    forma = [{"document": n, **f} for n, d in documente.items() for f in d.forma]
    posibil_rupte = [{"document": n, **x} for n, d in documente.items() for x in d.posibil_rupte]
    cod = 0 if not (nepotriviri or lipsa or negasite or nevalide or fara) else 1
    return {
        "versiune": 2,
        "documente": {n: {"randuri": d.numar_randuri, "cifre": len(d.cifre), "excluse": d.exclus}
                      for n, d in documente.items()},
        "legaturi": {"randuri": len(randuri), "bune": len(bune), "fisiere": tabele},
        "nepotriviri": nepotriviri,
        "lipsa": lipsa,
        "fraze_negasite": negasite,
        "randuri_nevalide": nevalide,
        "fara_legatura": fara,
        "acoperire": acoperire,
        "exceptate_pe_reguli": pe_reguli,
        "forma": forma,
        "posibil_rupte": posibil_rupte,
        "avertismente": avertismente,
        "bune": bune,
        "cod_iesire": cod,
    }


def rezumat(r: dict, arata: int = 20) -> str:
    out = []
    for n, d in r["documente"].items():
        out.append(f"{n}: {d['randuri']} de rânduri, {d['cifre']} de cifre socotite")
    fisiere = r["legaturi"].get("fisiere", [])
    out.append(f"Tabelul legăturilor: {r['legaturi']['randuri']} de rânduri, {r['legaturi']['bune']} bune"
               + (f", din {len(fisiere)} fișiere: {', '.join(fisiere)}" if len(fisiere) > 1 else ""))
    for cheie, titlu in (("nepotriviri", "Nepotriviri"), ("lipsa", "Fișiere ori chei lipsă"),
                         ("fraze_negasite", "Fraze negăsite"), ("randuri_nevalide", "Rânduri nevalide")):
        out.append(f"{titlu}: {len(r[cheie])}")
        for x in r[cheie][:arata]:
            out.append("  " + json.dumps(x, ensure_ascii=False))
    out.append("Acoperirea (cifre / legate / exceptate / fără legătură):")
    for zona, z in r["acoperire"].items():
        semn = "*" if z["obligatorie"] else " "
        out.append(f" {semn} {zona}: {z['cifre']} / {z['legate']} / {z['exceptate']} / {z['fara_legatura']}")
    out.append("  (* = zonă obligatorie: cifrele ei fără legătură fac codul de ieșire 1)")
    for regula, n in r.get("exceptate_pe_reguli", {}).items():
        out.append(f"Exceptate de regula „{regula}”: {n}")
    out.append(f"Cifre fără legătură în zonele obligatorii: {len(r['fara_legatura'])}")
    for x in r["fara_legatura"][:arata]:
        out.append(f"  {x['document']} r. {x['rand']} ({x['sectiune']}): {x['cifra']}")
    out.append(f"Greșeli de formă: {len(r['forma'])}")
    for x in r["forma"][:arata]:
        out.append(f"  {x['document']} r. {x['rand']}: {x['text']} – {x['problema']}")
    out.append(f"Posibil numere rupte pe două rânduri (de privit; nu schimbă codul): {len(r['posibil_rupte'])}")
    for x in r["posibil_rupte"][:arata]:
        out.append(f"  {x['document']} r. {x['rand']}: {x['text']} – {x['context']}")
    out.append(f"Avertismente: {len(r['avertismente'])}")
    for x in r["avertismente"][:arata]:
        out.append("  " + json.dumps(x, ensure_ascii=False))
    out.append(f"Codul de ieșire: {r['cod_iesire']}")
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m romana.verifica_cifre",
                                 description="Verifică cifrele documentației față de fișierele lor (doar citește).")
    ap.add_argument("--radacina", default=str(RADACINA), help="rădăcina depozitului (implicit: cea a pachetului)")
    ap.add_argument("--doc", default=DOC_IMPLICIT)
    ap.add_argument("--readme", default=README_IMPLICIT, help="README; „-” îl lasă deoparte")
    ap.add_argument("--legaturi", nargs="+", default=[LEGATURI_IMPLICIT],
                    help="unul ori mai multe tabele ori tipare (glob), citite împreună; id-urile sunt unice între ele")
    ap.add_argument("--exceptii", default=EXCEPTII_IMPLICIT)
    ap.add_argument("--json", default=JSON_IMPLICIT, help="raportul JSON (relativ la rădăcină ori absolut); „-” = fără")
    ap.add_argument("--arata", type=int, default=20, help="câte elemente din fiecare listă se scriu pe ecran")
    a = ap.parse_args(argv)
    radacina = Path(a.radacina)
    try:
        r = verifica(radacina, a.doc, None if a.readme == "-" else a.readme, a.legaturi, a.exceptii)
    except EroareIntrare as e:
        print(f"[verifica_cifre] {e}", file=sys.stderr)
        return 2
    print(rezumat(r, a.arata))
    if a.json != "-":
        iesire = Path(a.json)
        if not iesire.is_absolute():
            iesire = radacina / iesire
        iesire.parent.mkdir(parents=True, exist_ok=True)
        iesire.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    return r["cod_iesire"]


if __name__ == "__main__":
    sys.exit(main())
