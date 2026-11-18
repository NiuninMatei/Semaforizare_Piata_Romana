"""Verificatorul de trimiteri al documentației: ce numește textul există cu adevărat (condiția F3 a formei finale).

Citește `docs/DOCUMENTATIE.md` și `README.md` și caută, mecanic, fiecare trimitere:

  - „§ x.y”, cu intervale („§ 9.8–9.10”) și liste („§ 9.9 și 9.10”), „capitolul N”, „Anexa X”: există titlul;
  - „figura x.y”, „figurile x.y și x.z”: există legenda „*Figura x.y”;
  - rândurile tabelului din § 12.2 (O8, P1–P5, C1–C3), citate pe un rând care pomenește „§ 12.2”: există în tabel;
  - notele de subsol `[^nume]`: niciuna folosită fără definiție, definită fără folosire ori definită de două ori;
  - legăturile Markdown și imaginile: fișierul există în depozit, iar ancora `#…` se potrivește cu un titlu, după regula
    GitHub;
  - căile dintre apostroafe inverse: fișierul (ori dosarul) e urmărit de git, după cale, după tipar („<zi>”, „AAAA”, „*”)
    ori, pentru numele scurte, după numele de bază; o extensie singură („`.npz`”) se citește ca prescurtare a căii de dinainte;
  - modulele `romana.x.y`: există fișierul; opțiunile `--x` scrise lângă un modul există în codul lui (`add_argument`);
  - codurile de commit dintre apostroafe inverse (singure, în `cod:cale` ori într-o comandă `git …`): există și sunt
    strămoși ai ramurii de referință (implicit `main`; după publicare, `origin/main`).

Excepțiile cunoscute (căile locale, uneltele din afară, prescurtările, fișierele care apar abia după o bornă) stau, fiecare
cu motivul ei, în `config/verificare_trimiteri.json`. Tot de acolo vine măsura straturilor: rândurile cu cuvinte ca
„Corectură”, „Completare”, „retras”, numărate pe secțiuni, în afara jurnalului (§ 12) și a anexei de istoric.

Doar citește: documentul, README, fișierele de cod și git (`ls-files`, `cat-file`, `merge-base --is-ancestor`). Scrie un
singur raport JSON, implicit în `outputs/verificare/trimiteri.json` (dosar local, neurmărit), și un rezumat pe ecran.
Blocurile de cod îngrădite (```) nu se citesc.

Rulare:  python -m romana.verifica_trimiteri [--radacina DOSAR] [--ref main] [--config FIȘIER] [--json FIȘIER] [--cere-strat]
Ieșirea: 0 = nicio trimitere ruptă; 1 = cel puțin una ruptă (ori, cu --cere-strat, ținta straturilor neatinsă);
         2 = eroare de folosire (de pildă, dosarul nu e un depozit git ori ramura de referință nu există).
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import posixpath
import re
import subprocess
import sys
import unicodedata
from collections import Counter
from pathlib import Path
from urllib.parse import unquote

from romana.common import ROOT

TITLU = re.compile(r"^(#{1,6})\s+(?:(\d+(?:\.\d+)*)\.?\s|Anexa\s+([A-Z])\b)")
TITLU_ORICE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
GARD = re.compile(r"^\s*(```|~~~)")
COD_IN_RAND = re.compile(r"`([^`\n]+)`")
_CONT = (r"(?:\s*[–-]\s*(?:§\s*)?\d+(?:\.\d+)*"
         r"|\s*(?:,|și)\s*(?:§\s*\d+(?:\.\d+)*|\d+\.\d+(?:\.\d+)*))")
PARAGRAF = re.compile(r"§\s*(\d+(?:\.\d+)*)((?:" + _CONT + r")*)")
LICENTE = re.compile(r"(AGPL|LGPL|GPL|ODbL|CC[ -]BY|Legea|art\.|GDPR|RGPD|Regulamentul)[^§()|]{0,15}$")
CAPITOL = re.compile(r"\b(?:capitolul|capitolele|capitolului|cap\.)\s+(\d+)((?:\s*(?:,|și|–|-)\s*\d+)*)", re.I)
ANEXA = re.compile(r"\b[Aa]nex(?:a|ei)\s+([A-Z])\b")
FIGURA = re.compile(r"\b[Ff]igur(?:a|ii|ile|ilor)\s+(\d+\.\d+)((?:\s*(?:,|și|–|-)\s*\d+\.\d+)*)")
LEGENDA = re.compile(r"^\*Figura\s+(\d+\.\d+)")
RAND_12_2 = re.compile(r"\b([OPC])(\d{1,2})(?:\s*[–-]\s*[OPC]?(\d{1,2}))?\b")
CELULA_12_2 = re.compile(r"^\|\s*([OPC])(\d{1,2})(?:\s*[–-]\s*[OPC]?(\d{1,2}))?\s*\|")
NOTA_DEFINITA = re.compile(r"^\[\^([^\]]+)\]:")
NOTA_FOLOSITA = re.compile(r"\[\^([^\]]+)\](?!:)")
LEGATURA = re.compile(r"(!?)\[([^\]]*)\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
COMMIT = re.compile(r"[0-9a-f]{7,40}")
MODUL = re.compile(r"romana(?:\.[A-Za-z_]\w*)+")
OPTIUNE = re.compile(r"--[A-Za-z][\w-]*")
OPTIUNE_IN_COD = re.compile(r"[\"'](--[A-Za-z][\w-]*)[\"']")

RADACINI = ("src/", "docs/", "config/", "data/", "sumo/", "scripts/", "tests/", "models/", "legacy/", "LICENSES/",
            "outputs/", ".claude/", ".github/")
EXTENSII = ("py", "json", "jsonl", "csv", "md", "bat", "ps1", "sh", "xml", "jpg", "jpeg", "png", "svg", "pdf", "txt", "html",
            "js", "css", "zip", "npz", "gz", "sumocfg", "toml", "log", "woff2", "pt", "onnx", "yaml", "yml", "cfg", "ini")
_EXT_FINAL = re.compile(r"\.(" + "|".join(EXTENSII) + r")$", re.I)
TIPAR = re.compile(r"<[^>]*>|AAAA(?:-LL(?:-ZZ)?)?|…|\*|\?|\[[^\]]*\]")

# Felurile de trimiteri rupte, care dau codul de ieșire 1.
RUPTE = ("secțiune", "capitol", "anexă", "figură", "rând § 12.2", "notă nedefinită", "notă nefolosită",
         "notă definită de două ori", "legătură", "ancoră", "imagine", "cale", "modul", "atribut", "opțiune",
         "commit lipsă", "commit în afara ref")
STARI_BUNE = ("da", "da (tipar)", "da (după nume)", "da (în commit)", "local", "extern", "excepție")


# ------------------------------------------------------------------------------------------------ depozitul (git)

class Depozit:
    """Întrebările puse lui git; în teste se înlocuiește cu o clasă care răspunde din memorie."""

    def __init__(self, radacina: Path):
        self.radacina = Path(radacina)
        self._fisiere: set[str] | None = None
        self._tip: dict[str, str] = {}
        self._stramos: dict[tuple[str, str], bool] = {}

    def _git(self, *a: str) -> subprocess.CompletedProcess:
        return subprocess.run(["git", "-C", str(self.radacina), "-c", "core.quotepath=off", *a],
                              capture_output=True, text=True, encoding="utf-8")

    def fisiere(self) -> set[str]:
        if self._fisiere is None:
            r = self._git("ls-files", "-z")
            if r.returncode != 0:
                raise RuntimeError("git ls-files nu merge aici: " + (r.stderr.strip() or "fără mesaj"))
            self._fisiere = {p for p in r.stdout.split("\0") if p}
        return self._fisiere

    def tip(self, cod: str) -> str:
        if cod not in self._tip:
            r = self._git("cat-file", "-t", cod)
            self._tip[cod] = r.stdout.strip() if r.returncode == 0 else ""
        return self._tip[cod]

    def exista_obiect(self, spec: str) -> bool:
        """„cod:cale”: fișierul există în acel commit."""
        return self._git("cat-file", "-e", spec).returncode == 0

    def ref_exista(self, ref: str) -> bool:
        return self._git("rev-parse", "--verify", "--quiet", ref + "^{commit}").returncode == 0

    def e_stramos(self, cod: str, ref: str) -> bool:
        if (cod, ref) not in self._stramos:
            self._stramos[(cod, ref)] = self._git("merge-base", "--is-ancestor", cod, ref).returncode == 0
        return self._stramos[(cod, ref)]


# ------------------------------------------------------------------------------------------------ ajutoare de text

def slug_github(titlu: str) -> str:
    """Ancora pe care GitHub o dă unui titlu: litere mici, fără semne de punctuație, spațiile devin cratime."""
    t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", titlu)
    t = t.replace("`", "").replace("*", "").strip().lower()
    t = "".join(c for c in t if c in " -_" or unicodedata.category(c)[0] in "LNM")
    return t.replace(" ", "-")


def ancore_fisier(randuri: list[str]) -> set[str]:
    vazute: Counter = Counter()
    ancore = set()
    in_gard = False
    for r in randuri:
        if GARD.match(r):
            in_gard = not in_gard
            continue
        if in_gard:
            continue
        m = TITLU_ORICE.match(r)
        if not m:
            continue
        s = slug_github(m.group(2))
        ancore.add(s if vazute[s] == 0 else f"{s}-{vazute[s]}")
        vazute[s] += 1
    return ancore


def fara_cod(rand: str) -> str:
    return COD_IN_RAND.sub(lambda m: " " * len(m.group(0)), rand)


def numere_lista(cap: str, coada: str) -> list[str]:
    """„§ 9.8–9.10” → 9.8, 9.10; „§ 9.8–10” → 9.8, 9.10; „§ 9.9 și 9.10” → 9.9, 9.10."""
    tinte = [cap]
    for m in re.finditer(r"([–-]|,|și)\s*(?:§\s*)?(\d+(?:\.\d+)*)", coada or ""):
        sep, n = m.group(1), m.group(2)
        if sep in "–-" and "." in cap and "." not in n:
            n = cap.rsplit(".", 1)[0] + "." + n
        elif sep in (",", "și") and "." in n and "." in cap and n.split(".")[0] != cap.split(".")[0] \
                and not re.search(r"§\s*$", (coada or "")[:m.start(2)]):
            continue  # „(§ 6.5, 2.11)”: a doua cifră e o dată, nu o secțiune
        tinte.append(n)
    return tinte


def pare_cale(t: str) -> bool:
    if not t or " " in t or len(t) > 200 or not re.search(r"[A-Za-z0-9]", t):
        return False
    if t.startswith(("-", "romana.")) or "://" in t or "=" in t:
        return False
    if re.fullmatch(r"\.[A-Za-z0-9]+", t):
        return False  # o extensie singură se citește separat, ca prescurtare
    return bool(_EXT_FINAL.search(t)) or (t.endswith("/") and len(t) > 1) or t.startswith(RADACINI)


def curata_jeton(t: str) -> str:
    t = t.replace(chr(92), "/").strip("\"'()[],;")
    t = t.rstrip(".:") if not t.endswith("/.") else t
    while t.startswith("./"):
        t = t[2:]
    return t


# ------------------------------------------------------------------------------------------------ verificatorul

class Verificator:
    def __init__(self, radacina: Path, depozit: Depozit | None = None, config: dict | None = None, ref: str = "main"):
        self.radacina = Path(radacina)
        self.depozit = depozit or Depozit(self.radacina)
        self.config = config if config is not None else citeste_config(self.radacina / "config" / "verificare_trimiteri.json")
        self.ref = ref
        self.fisiere = self.depozit.fisiere()
        self.nume_baza: dict[str, list[str]] = {}
        self.dosare: set[str] = set()
        for f in self.fisiere:
            self.nume_baza.setdefault(f.rsplit("/", 1)[-1], []).append(f)
            parti = f.split("/")[:-1]
            for k in range(1, len(parti) + 1):
                self.dosare.add("/".join(parti[:k]))
        self.exceptii = {e["cale"]: e for e in self.config.get("exceptii", [])}
        self.exceptii_folosite: set[str] = set()
        self.locale = [x["prefix"] for x in self.config.get("locale", [])]
        self.externe = {x["nume"] for x in self.config.get("externe", [])}
        self.nu_commit = {x["cod"] for x in self.config.get("nu_sunt_commituri", [])}
        self._surse: dict[str, str | None] = {}

    # --- căile

    def stare_cale(self, cale: str, baza: str = "") -> str:
        c = cale
        if re.match(r"^([A-Za-z]:/|/|~|%)", c):
            return "extern"
        acolada = re.search(r"\{([^{}]*,[^{}]*)\}", c)
        if acolada:  # „decizie_persoane_{20,40,70}.json”: fiecare variantă trebuie să existe
            stari = [self.stare_cale(c[:acolada.start()] + x.strip() + c[acolada.end():], baza)
                     for x in acolada.group(1).split(",")]
            rele = [s for s in stari if s not in STARI_BUNE]
            return rele[0] if rele else "da (tipar)"
        candidati = [c]
        if baza and not c.startswith(RADACINI):
            candidati.insert(0, posixpath.normpath(posixpath.join(baza, c)))
        if not c.startswith(RADACINI):
            candidati += ["docs/" + c, "src/romana/" + c, "src/" + c]
        if c.startswith("_") and "/" not in c:
            c = "*" + c  # „cu terminația `_alegere.json`”: un sfârșit de nume
        if TIPAR.search(c):
            if self._tipar(c):
                return "da (tipar)"
            stare = "tipar fără potrivire"
        else:
            for x in candidati:
                x2 = x.rstrip("/")
                if x2 in self.fisiere or x2 in self.dosare:
                    return "da"
            if not c.startswith(RADACINI) and self._dupa_nume(c):
                return "da (după nume)"
            stare = "nu"
        exc = c if c in self.exceptii else next((e for e in self.exceptii if "/" not in c and
                                                 e.rsplit("/", 1)[-1] == c), None)
        if exc:
            self.exceptii_folosite.add(exc)
            return "excepție"
        if c.startswith(tuple(self.locale)):
            return "local"
        if c.rsplit("/", 1)[-1] in self.externe:
            return "extern"
        if stare == "nu" and (self.radacina / c).exists():
            return "neurmărit"
        return stare

    def _tipar(self, c: str) -> bool:
        t = TIPAR.sub("*", c)
        t = re.sub(r"\*+", "*", t)
        if c.startswith(RADACINI):
            tinte = [t, t.rstrip("/") + "/*"] if t.endswith("/") else [t]
            return any(fnmatch.fnmatchcase(f, x) for f in self.fisiere for x in tinte)
        if "/" in t.rstrip("/"):
            return any(fnmatch.fnmatchcase(f, "*" + t) or fnmatch.fnmatchcase(f, t) for f in self.fisiere)
        return any(fnmatch.fnmatchcase(b, t.rstrip("/")) for b in self.nume_baza) or \
            any(fnmatch.fnmatchcase(d.rsplit("/", 1)[-1], t.rstrip("/")) for d in self.dosare)

    def _dupa_nume(self, c: str) -> bool:
        c2 = c.rstrip("/")
        if "/" not in c2:
            return c2 in self.nume_baza or any(d == c2 or d.endswith("/" + c2) for d in self.dosare)
        return any(f.endswith("/" + c2) for f in self.fisiere) or any(d.endswith("/" + c2) for d in self.dosare)

    # --- modulele și opțiunile

    def sursa_modul(self, nume: str) -> tuple[str | None, str]:
        """Întoarce (calea modulului, restul numelui) pentru cel mai lung prefix care e modul ori pachet."""
        parti = nume.split(".")
        for k in range(len(parti), 1, -1):
            baza = "src/" + "/".join(parti[:k])
            if baza + ".py" in self.fisiere:
                return baza + ".py", ".".join(parti[k:])
            if baza + "/__init__.py" in self.fisiere:
                return baza + "/__init__.py", ".".join(parti[k:])
        return None, nume

    def text_modul(self, cale: str) -> str:
        if cale not in self._surse:
            fis = [cale]
            if cale.endswith("/__init__.py"):
                fis.append(cale[: -len("__init__.py")] + "__main__.py")
            buc = []
            for f in fis:
                p = self.radacina / f
                if p.exists():
                    buc.append(p.read_text(encoding="utf-8", errors="replace"))
            self._surse[cale] = "\n".join(buc)
        return self._surse[cale] or ""

    def optiune_exista(self, cale: str, opt: str) -> str:
        if opt in ("--help",):
            return "da"
        text = self.text_modul(cale)
        opts = set(OPTIUNE_IN_COD.findall(text))
        if opt in opts:
            return "da"
        if "allow_abbrev=False" not in text and len([o for o in opts if o.startswith(opt)]) == 1:
            return "da (prescurtare)"
        return "nu"

    # --- documentul

    def analizeaza(self, cale_rel: str, sectiuni: set[str], legende: set[str], randuri_12_2: set[str],
                   ancore: dict[str, set[str]], cu_note: bool = True) -> dict:
        randuri = (self.radacina / cale_rel).read_text(encoding="utf-8").splitlines()
        baza = posixpath.dirname(cale_rel)
        st = self.config.get("strat", {})
        cuvinte = st.get("cuvinte", [])
        grele = set(st.get("grele", []))
        scutite = st.get("scutite", [])
        retras_titluri = st.get("retras_ingaduit_titluri", [])
        numarate = Counter()
        probleme: list[dict] = []
        paragrafe_lipsa: list[dict] = []
        cai: list[dict] = []
        commituri: dict[str, dict] = {}
        strat: list[dict] = []
        strat_scutit = 0
        note_folosite: Counter = Counter()
        note_definite: dict[str, list[int]] = {}
        sectiune, titlu_sectiune = "început", ""
        in_gard = False

        def problema(r, fel, trimitere, **x):
            probleme.append({"fisier": cale_rel, "r": r, "loc": sectiune, "fel": fel, "trimitere": trimitere, **x})

        def verifica_commit(r, cod):
            numarate["commit-uri"] += 1
            info = commituri.setdefault(cod, {"randuri": [], "exista": None, "in_main": None, "in_HEAD": None})
            info["randuri"].append(r)
            if info["exista"] is None:
                info["exista"] = self.depozit.tip(cod) == "commit"
                info["in_main"] = info["exista"] and self.depozit.e_stramos(cod, self.ref)
                info["in_HEAD"] = info["exista"] and self.depozit.e_stramos(cod, "HEAD")
            if not info["exista"]:
                problema(r, "commit lipsă", cod)
            elif not info["in_main"]:
                problema(r, "commit în afara ref", cod, ref=self.ref)

        for i, rand in enumerate(randuri, 1):
            if GARD.match(rand):
                in_gard = not in_gard
                continue
            if in_gard:
                continue
            m = TITLU.match(rand)
            if m:
                sectiune = m.group(2) or ("Anexa " + m.group(3))
            if TITLU_ORICE.match(rand):
                titlu_sectiune = rand  # și titlurile fără număr („### Ce e dovedit, …”), pentru locurile îngăduite
            text = fara_cod(rand)
            # „§ x.y”
            for m in PARAGRAF.finditer(text):
                if LICENTE.search(text[max(0, m.start() - 40):m.start()]):
                    continue
                for t in numere_lista(m.group(1), m.group(2)):
                    numarate["secțiuni"] += 1
                    if t not in sectiuni:
                        paragrafe_lipsa.append({"r": i, "loc": sectiune, "tinta": t})
                        problema(i, "secțiune", "§ " + t)
            for m in CAPITOL.finditer(text):
                for n in re.findall(r"\d+", m.group(0)):
                    numarate["capitole"] += 1
                    if n not in sectiuni:
                        problema(i, "capitol", n)
            for m in ANEXA.finditer(text):
                numarate["anexe"] += 1
                if "Anexa " + m.group(1) not in sectiuni:
                    problema(i, "anexă", "Anexa " + m.group(1))
            for m in FIGURA.finditer(text):
                for f in [m.group(1)] + re.findall(r"\d+\.\d+", m.group(2) or ""):
                    numarate["figuri"] += 1
                    if f not in legende:
                        problema(i, "figură", f)
            if "§ 12.2" in text:
                for m in RAND_12_2.finditer(text):
                    a = int(m.group(2))
                    b = int(m.group(3)) if m.group(3) else a
                    for k in range(a, b + 1):
                        numarate["rânduri § 12.2"] += 1
                        if f"{m.group(1)}{k}" not in randuri_12_2:
                            problema(i, "rând § 12.2", f"{m.group(1)}{k}")
            # notele
            d = NOTA_DEFINITA.match(rand)
            if d:
                note_definite.setdefault(d.group(1), []).append(i)
            for m in NOTA_FOLOSITA.finditer(text):
                if d and m.start() == 0:
                    continue
                note_folosite[m.group(1)] += 1
            # legăturile și imaginile
            for m in LEGATURA.finditer(text):
                imagine, tinta = m.group(1) == "!", m.group(3)
                if re.match(r"^(https?:|mailto:)", tinta):
                    continue
                cale, _, ancora = tinta.partition("#")
                cale = unquote(cale)
                fel = "imagine" if imagine else "legătură"
                numarate["imagini" if imagine else "legături"] += 1
                if cale:
                    tinta_rel = posixpath.normpath(posixpath.join(baza, cale)) if baza else posixpath.normpath(cale)
                    if tinta_rel not in self.fisiere and tinta_rel not in self.dosare:
                        problema(i, fel, tinta, stare="neurmărit" if (self.radacina / tinta_rel).exists() else "nu")
                        continue
                else:
                    tinta_rel = cale_rel
                if ancora:
                    numarate["ancore"] += 1
                    if tinta_rel.endswith(".md"):
                        if tinta_rel not in ancore:
                            p = self.radacina / tinta_rel
                            ancore[tinta_rel] = ancore_fisier(p.read_text(encoding="utf-8").splitlines()) \
                                if p.exists() else set()
                        if unquote(ancora) not in ancore[tinta_rel]:
                            problema(i, "ancoră", tinta)
            # ce stă între apostroafe inverse: commit-uri, module, opțiuni, căi
            modul_rand = None
            ultima_cale = None
            for mc in COD_IN_RAND.finditer(rand):
                cod = mc.group(1).strip()
                if COMMIT.fullmatch(cod) and not cod.isdigit() and cod not in self.nu_commit:
                    verifica_commit(i, cod)
                    continue
                jetoane = cod.split()
                modul_aici = None
                incepe_cu_optiune = bool(jetoane) and curata_jeton(jetoane[0]).startswith("--")
                prim = curata_jeton(jetoane[0]) if jetoane else ""
                comanda = len(jetoane) > 1 and (prim in ("python", "python3", "py") or prim.endswith(
                    ("/python", "/python.exe", ".bat", ".py", ".ps1", ".sh")) or any(
                    MODUL.fullmatch(curata_jeton(x)) for x in jetoane))
                comanda_git = prim == "git"  # „git checkout 59d757e -- …”: codul din comandă e tot un commit citat
                for j, jet in enumerate(jetoane):
                    t = curata_jeton(jet)
                    if comanda_git and j > 0 and COMMIT.fullmatch(t) and not t.isdigit() and t not in self.nu_commit:
                        verifica_commit(i, t)
                        continue
                    obiect = re.fullmatch(r"([0-9a-f]{7,40}):(\S+)", t)
                    if obiect:
                        if obiect.group(1) not in self.nu_commit:
                            verifica_commit(i, obiect.group(1))  # și commit-ul din „cod:cale” e strămoș al ref
                        numarate["căi"] += 1
                        s = "da (în commit)" if self.depozit.exista_obiect(t) else "nu"
                        cai.append({"r": i, "loc": sectiune, "cale": t, "stare": s})
                        if s == "nu":
                            problema(i, "cale", t, stare=s)
                        continue
                    if MODUL.fullmatch(t) and not _EXT_FINAL.search(t):
                        numarate["module"] += 1
                        sursa, rest = self.sursa_modul(t)
                        if sursa is None:
                            problema(i, "modul", t)
                            modul_aici = None
                        else:
                            modul_aici = sursa
                            if rest and not re.search(r"(?m)^\s*(?:def|class)\s+" + re.escape(rest.split(".")[0]) +
                                                      r"\b|^" + re.escape(rest.split(".")[0]) + r"\s*(?::[^=\n]*)?=",
                                                      self.text_modul(sursa)):
                                problema(i, "atribut", t)
                        continue
                    cine = modul_aici or (modul_rand if incepe_cu_optiune else None)
                    if OPTIUNE.fullmatch(t.split("=")[0]) and cine:
                        opt = t.split("=")[0]
                        numarate["opțiuni"] += 1
                        if self.optiune_exista(cine, opt) == "nu":
                            problema(i, "opțiune", opt, modul=cine)
                        continue
                    if re.fullmatch(r"\.[A-Za-z0-9]+", t) and t[1:].lower() in EXTENSII:
                        # „`models/ppo_e15.zip`, `.npz` și `.json`”: extensia singură, legată de calea de dinainte
                        # doar prin virgulă ori conjuncție, numește fișierul-frate; altfel e doar un fel de fișier
                        legat = ultima_cale and len(jetoane) == 1 and re.fullmatch(
                            r"\s*(?:,|și|ori|sau|/)\s*", rand[ultima_cale[1]:mc.start()])
                        if legat and _EXT_FINAL.search(ultima_cale[0]):
                            cale = re.sub(r"\.[A-Za-z0-9]+$", t, ultima_cale[0])
                            numarate["căi"] += 1
                            s = self.stare_cale(cale, baza)
                            cai.append({"r": i, "loc": sectiune, "cale": cale, "stare": s, "prescurtare": t})
                            if s not in STARI_BUNE:
                                problema(i, "cale", cale, stare=s)
                            ultima_cale = (ultima_cale[0], mc.end())
                        continue
                    if pare_cale(t):
                        if comanda and j > 0 and "/" not in t.rstrip("/"):
                            numarate["argumente necontrolate"] += 1  # un nume dat unei comenzi: intrare ori ieșire a ei
                            continue
                        numarate["căi"] += 1
                        s = self.stare_cale(t, baza)
                        cai.append({"r": i, "loc": sectiune, "cale": t, "stare": s})
                        ultima_cale = (t, mc.end())
                        if s not in STARI_BUNE:
                            problema(i, "cale", t, stare=s)
                if modul_aici:
                    modul_rand = modul_aici
                elif not incepe_cu_optiune:
                    modul_rand = None  # opțiunile se leagă doar de modulul scris chiar lângă ele
            # straturile
            gasite = [w for w in cuvinte if w.lower() in rand.lower()]
            if gasite:
                scutit = any(sectiune == s or sectiune.startswith(s + ".") for s in scutite)
                if scutit:
                    strat_scutit += 1
                else:
                    ingaduit = any(x in titlu_sectiune for x in retras_titluri)
                    for w in gasite:
                        strat.append({"r": i, "loc": sectiune, "cuvant": w, "greu": w in grele,
                                      "retras_ingaduit": w == "retras" and ingaduit, "text": rand.strip()[:140]})
        rez = {
            "randuri": len(randuri),
            "numarate": dict(numarate),
            "paragrafe_total": numarate["secțiuni"],
            "paragrafe_lipsa": paragrafe_lipsa,
            "note_folosiri": sum(note_folosite.values()),
            "note_distincte_folosite": len(note_folosite),
            "note_definite": len(note_definite),
            "cai_total": len(cai),
            "cai_pe_stare": dict(Counter(c["stare"] for c in cai)),
            "cai_lipsa": [c for c in cai if c["stare"] not in STARI_BUNE],
            "commituri": commituri,
            "strat_randuri": len({s["r"] for s in strat}),
            "strat_randuri_toate": len({s["r"] for s in strat}) + strat_scutit,  # ca la critic: și cele scutite
            "figuri_fara_legenda": sorted({p["trimitere"] for p in probleme if p["fel"] == "figură"}),
            "strat_randuri_scutite": strat_scutit,
            "strat_grele_randuri": len({s["r"] for s in strat if s["greu"]}),
            "strat_retras_neingaduit_randuri": len({s["r"] for s in strat if s["cuvant"] == "retras"
                                                    and not s["retras_ingaduit"]}),
            "strat_pe_cuvant": dict(Counter(s["cuvant"] for s in strat)),
            "strat_pe_sectiune": dict(Counter(s["loc"] for s in strat)),
            "strat": strat,
            "probleme": probleme,
        }
        if cu_note:
            for n in sorted(set(note_folosite) - set(note_definite)):
                problema(None, "notă nedefinită", n)
            for n in sorted(set(note_definite) - set(note_folosite)):
                problema(None, "notă nefolosită", n, r_def=note_definite[n])
            for n, rr in sorted(note_definite.items()):
                if len(rr) > 1:
                    problema(None, "notă definită de două ori", n, r_def=rr)
            rez["note_nedefinite"] = sorted(set(note_folosite) - set(note_definite))
            rez["note_nefolosite"] = sorted(set(note_definite) - set(note_folosite))
            rez["note_definite_de_doua_ori"] = {n: rr for n, rr in sorted(note_definite.items()) if len(rr) > 1}
        return rez

    def ruleaza(self, doc: str = "docs/DOCUMENTATIE.md", readme: str = "README.md") -> dict:
        rd = (self.radacina / doc).read_text(encoding="utf-8").splitlines()
        sectiuni: set[str] = set()
        legende: set[str] = set()
        randuri_12_2: set[str] = set()
        in_gard = False
        sect = ""
        for r in rd:
            if GARD.match(r):
                in_gard = not in_gard
                continue
            if in_gard:
                continue
            m = TITLU.match(r)
            if m:
                sect = m.group(2) or ("Anexa " + m.group(3))
                sectiuni.add(sect)
            m = LEGENDA.match(r)
            if m:
                legende.add(m.group(1))
            m = CELULA_12_2.match(r)
            if m and sect == "12.2":
                a = int(m.group(2))
                b = int(m.group(3)) if m.group(3) else a
                randuri_12_2.update(f"{m.group(1)}{k}" for k in range(a, b + 1))
        ancore = {doc: ancore_fisier(rd)}
        iesire = {"ref": self.ref, "documentatie": self.analizeaza(doc, sectiuni, legende, randuri_12_2, ancore)}
        if (self.radacina / readme).exists():
            iesire["readme"] = self.analizeaza(readme, sectiuni, legende, randuri_12_2, ancore)
        probleme = [p for k in ("documentatie", "readme") if k in iesire for p in iesire[k]["probleme"]]
        iesire["rupte_pe_fel"] = dict(Counter(p["fel"] for p in probleme))
        iesire["rupte_total"] = len(probleme)
        iesire["trimiteri_total"] = sum(v for k in ("documentatie", "readme") if k in iesire
                                        for a, v in iesire[k]["numarate"].items() if a != "argumente necontrolate")
        iesire["exceptii_de_prisos"] = sorted(set(self.exceptii) - self.exceptii_folosite)
        d = iesire["documentatie"]
        iesire["strat_tinta"] = {
            "grele_in_afara_scutirilor": d["strat_grele_randuri"],
            "retras_in_afara_locurilor_ingaduite": d["strat_retras_neingaduit_randuri"],
            "atinsa": d["strat_grele_randuri"] == 0 and d["strat_retras_neingaduit_randuri"] == 0,
        }
        return iesire


def citeste_config(cale: Path) -> dict:
    if not cale.exists():
        return {}
    return json.loads(cale.read_text(encoding="utf-8"))


def rezumat_text(r: dict) -> str:
    linii = [f"Ramura de referință pentru commit-uri: {r['ref']}",
             f"Trimiteri verificate: {r['trimiteri_total']}; rupte: {r['rupte_total']}"]
    for k, nume in (("documentatie", "docs/DOCUMENTATIE.md"), ("readme", "README.md")):
        if k not in r:
            continue
        x = r[k]
        linii.append(f"{nume}: {x['randuri']} de rânduri; verificate pe feluri: "
                     + ", ".join(f"{a} {b}" for a, b in sorted(x["numarate"].items())))
        linii.append(f"  căi pe stări: " + ", ".join(f"{a} {b}" for a, b in sorted(x["cai_pe_stare"].items())))
        com = x["commituri"]
        linii.append(f"  commit-uri citate: {len(com)} distincte; lipsă {sum(1 for v in com.values() if not v['exista'])}; "
                     f"în afara ref {sum(1 for v in com.values() if v['exista'] and not v['in_main'])}")
        linii.append(f"  note: {x['note_folosiri']} folosiri, {x['note_distincte_folosite']} distincte, "
                     f"{x['note_definite']} definite")
        linii.append(f"  straturi: {x['strat_randuri']} rânduri în afara scutirilor (dintre care cu cuvinte grele "
                     f"{x['strat_grele_randuri']}; cu „retras” în afara locurilor îngăduite "
                     f"{x['strat_retras_neingaduit_randuri']}); {x['strat_randuri_scutite']} în secțiunile scutite")
        linii.append("    pe cuvinte: " + ", ".join(f"{a} {b}" for a, b in sorted(x["strat_pe_cuvant"].items())))
        linii.append("    pe secțiuni: " + ", ".join(f"{a} {b}" for a, b in sorted(x["strat_pe_sectiune"].items(),
                                                                                    key=lambda kv: -kv[1])))
    linii.append("Rupte pe feluri: " + (", ".join(f"{a} {b}" for a, b in sorted(r["rupte_pe_fel"].items())) or "niciuna"))
    if r["exceptii_de_prisos"]:
        linii.append("Excepții nefolosite (calea se găsește ori nu e citată): " + ", ".join(r["exceptii_de_prisos"]))
    t = r["strat_tinta"]
    linii.append(f"Ținta straturilor: {'atinsă' if t['atinsa'] else 'neatinsă'} (cuvinte grele în afara scutirilor: "
                 f"{t['grele_in_afara_scutirilor']} rânduri; „retras” în afara locurilor îngăduite: "
                 f"{t['retras_in_afara_locurilor_ingaduite']} rânduri)")
    linii.append("Trimiterile rupte:")
    for k in ("documentatie", "readme"):
        for p in r.get(k, {}).get("probleme", []):
            extra = "".join(f" | {a}: {b}" for a, b in p.items() if a not in ("fisier", "r", "loc", "fel", "trimitere"))
            loc = ("§ " + p["loc"]) if p["loc"][:1].isdigit() else p["loc"]
            linii.append(f"  {p['fisier']} r. {p['r'] if p['r'] is not None else '-'} ({loc}) | {p['fel']} | "
                         f"{p['trimitere']}{extra}")
    return "\n".join(linii)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Verifică trimiterile din docs/DOCUMENTATIE.md și din README.md.")
    ap.add_argument("--radacina", default=str(ROOT), help="rădăcina depozitului (implicit, cea a pachetului)")
    ap.add_argument("--ref", default="main", help="ramura ai cărei strămoși trebuie să fie commit-urile citate")
    ap.add_argument("--config", default=None, help="excepțiile (implicit config/verificare_trimiteri.json)")
    ap.add_argument("--json", default=None, help="raportul JSON (implicit outputs/verificare/trimiteri.json)")
    ap.add_argument("--cere-strat", action="store_true", help="ținta straturilor neatinsă dă și ea codul 1")
    a = ap.parse_args(argv)
    rad = Path(a.radacina)
    config = citeste_config(Path(a.config) if a.config else rad / "config" / "verificare_trimiteri.json")
    try:
        dep = Depozit(rad)
        dep.fisiere()  # întâi: e un depozit git?
        if not dep.ref_exista(a.ref):
            raise RuntimeError(f"ramura de referință „{a.ref}” nu există în depozit")
        r = Verificator(rad, depozit=dep, config=config, ref=a.ref).ruleaza()
    except (RuntimeError, FileNotFoundError) as e:
        print(f"eroare: {e}", file=sys.stderr)
        return 2
    cod = 1 if r["rupte_total"] or (a.cere_strat and not r["strat_tinta"]["atinsa"]) else 0
    r["cod_iesire"] = cod
    iesire = Path(a.json) if a.json else rad / "outputs" / "verificare" / "trimiteri.json"
    iesire.parent.mkdir(parents=True, exist_ok=True)
    iesire.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    print(rezumat_text(r))
    print(f"Codul de ieșire: {cod}")
    return cod


if __name__ == "__main__":
    sys.exit(main())
