"""Saltul la un sfert: drumul unui clic pe bara unui sfert din „Detalii” de la fișierul scris de server până la ceasul
redării geamănului și înapoi la pagină, ca ecou.

Pagina trimite `POST /api/salt` cu începutul sfertului („HH:MM”); serverul validează forma și scrie
`outputs/live/salt.json` (`inceput`, plus `timestamp`, ceasul calculatorului, pus de el). Geamănul (`live_twin --trafic zi`)
citește fișierul în fiecare secundă (`citeste_saltul`), înaintea cererii secundei, iar `SaltRedare.inainte` mută ceasul
redării la începutul sfertului cerut (`pornire_pentru`): chiar secunda aceea are cererea sfertului ales, după care redarea
merge mai departe și se reia la capătul ferestrei, ca înainte. Se schimbă doar sfertul din care se ia cererea: pasul
simulării, injectarea, semaforul și intervențiile nu se ating, iar vehiculele deja intrate își continuă drumul.

Modul pur: nu scrie fișiere, nu are ceas propriu și nu cheamă TraCI; ceasul calculatorului și secunda simulării vin ca
argumente. Regulile, pe scurt:
- un salt e un obiect cu exact două chei, `inceput` (text) și `timestamp` (număr cu virgulă, finit și pozitiv); orice
  altceva e ca un fișier lipsă;
- se ia în seamă o singură dată pe `timestamp`; ce era în fișier dinaintea pornirii geamănului nu se aplică;
- un `timestamp` aflat cu mai mult de `TOLERANTA_CEAS_S` înaintea ceasului geamănului e respins (`ceas`) și nu se aplică
  nici mai târziu; unul citit la mai mult de `VARSTA_MAX_S` după el e respins (`prea_veche`);
- se primește doar pe ziua redată (`profil` altfel), fără `--fara-salt` (`oprit`), pentru un început de sfert de pe grila de
  15 min aflat în fereastră (`fereastra`, verificat și aici, nu doar de server) și cu numărători în tabel (`lipsa`);
- ecoul (ultimul salt judecat) apare în stările de după citire: `ECOU_APLICAT_S` stări pentru unul aplicat,
  `ECOU_RESPINS_S` pentru unul respins.

Nicio funcție de aici nu aruncă spre buclă: bucla geamănului nu prinde excepțiile, deci una l-ar opri.
"""
from __future__ import annotations

import json
import math
import re

from romana.bridge.cerere_zi import cerere_sfert

MARIME_MAX_OCTETI = 1024                     # salt.json mai mare de atât nu e al serverului și nu se citește
VARSTA_MAX_S = 6                             # un salt citit la mai mult de atât după `timestamp` nu se mai aplică
TOLERANTA_CEAS_S = 1.0                       # un timestamp cu cel mult atât înaintea ceasului geamănului se judecă normal
ECOU_APLICAT_S, ECOU_RESPINS_S = 30, 10      # în câte stări (secunde simulate) rămâne ecoul
APLICAT, RESPINS = "aplicat", "respins"
MOTIVE = ("fereastra", "lipsa", "profil", "oprit", "prea_veche", "ceas")
CHEI_ECOU = ("timestamp", "inceput", "stare", "motiv", "t", "citit_la")

_SFERT = re.compile(r"([0-9]{2}):([0-9]{2})")      # cu fullmatch: fără rând nou la capăt, doar cifre ASCII


def secunda_sfertului(inceput) -> int | None:
    """„HH:MM” de pe grila de 15 min (00, 15, 30, 45; ora sub 24) → secunda zilei; altfel None. Nu aruncă."""
    m = _SFERT.fullmatch(inceput) if type(inceput) is str else None
    if m is None:
        return None
    h, mm = int(m.group(1)), int(m.group(2))
    if h >= 24 or mm % 15 or mm >= 60:
        return None
    return h * 3600 + mm * 60


def saltul_valid(d) -> bool:
    """Un obiect cu exact cheile `inceput` și `timestamp`: începutul, un text; timestamp-ul, un număr cu virgulă (nu întreg,
    nu valoare de adevăr, nu text), finit și pozitiv. Forma începutului o judecă `SaltRedare.inainte`. Nu aruncă."""
    try:
        if type(d) is not dict or set(d) != {"inceput", "timestamp"}:
            return False
        ts = d["timestamp"]
        return type(d["inceput"]) is str and type(ts) is float and math.isfinite(ts) and ts > 0
    except Exception:
        return False


def citeste_saltul(cale) -> dict | None:
    """Ce e acum în `salt.json`: saltul, dacă are forma bună (`saltul_valid`), altfel None. Se citesc cel mult
    `MARIME_MAX_OCTETI` + 1 octeți; un fișier mai mare, unul care nu e UTF-8, un JSON stricat, un fișier lipsă ori un dosar
    dau None. Nu aruncă, nu așteaptă și nu reîncearcă: un fișier pe jumătate scris dă None, iar secunda următoare îl citește
    din nou."""
    try:
        with open(cale, "rb") as f:
            date = f.read(MARIME_MAX_OCTETI + 1)
        if len(date) > MARIME_MAX_OCTETI:
            return None
        d = json.loads(date.decode("utf-8"))      # serverul scrie UTF-8; UTF-16 ori alt text dă None
        return d if saltul_valid(d) else None
    except Exception:
        return None


def pornire_pentru(s: int, t: int, fereastra: tuple[int, int]) -> int:
    """Secunda de pornire a redării cu care ceasul redării (`cerere_zi.ceas_redarii`) arată secunda zilei `s` la secunda
    simulată `t`: a + ((s − a − t) mod (b − a)). ValueError dacă fereastra e goală."""
    a, b = fereastra
    if b <= a:
        raise ValueError(f"fereastra {fereastra}: începutul nu e înaintea capătului")
    return int(a + (int(s) - a - int(t)) % (b - a))


class SaltRedare:
    """Starea salturilor, pe durata unei rulări a geamănului. `pornit_la` e ceasul calculatorului la pornire: un salt cu
    timestamp-ul de până atunci era în fișier dinaintea pornirii și nu se aplică. `permis` e fals cu `--fara-salt` ori pe
    profil: atunci saltul se respinge, iar pagina nu arată țintele."""

    def __init__(self, pornit_la: float, permis: bool):
        bun = type(pornit_la) in (int, float) and math.isfinite(pornit_la)
        self.ultim_ts = float(pornit_la) if bun else math.inf     # pragul sub care (și la care) nu se mai ia nimic în seamă
        self.sarit_ts = None             # timestamp-ul din viitor văzut ultima dată: nu se aplică nici mai târziu
        self.permis = permis is True
        self._ecou = None                # ecoul ultimului salt judecat
        self._durata = 0                 # în câte stări rămâne

    def _judecat(self, citit: dict, stare: str, motiv, t, acum) -> None:
        if type(t) is not int or type(acum) not in (int, float) or not math.isfinite(acum):
            raise TypeError("secunda simulării ori ceasul nu se pot scrie în ecou")
        self._ecou = {"timestamp": citit["timestamp"], "inceput": citit["inceput"], "stare": stare, "motiv": motiv,
                      "t": t, "citit_la": float(acum)}
        self._durata = ECOU_APLICAT_S if stare == APLICAT else ECOU_RESPINS_S

    def inainte(self, citit, redare, t: int, pornire_s: int, acum: float) -> int:
        """Înaintea cererii secundei: dacă `citit` (ce s-a citit din `salt.json`, ori None) e un salt nou, îl judecă.
        `redare` e ziua redată (`cerere_zi.Redare`, ori None pe profil), `t` secunda simulată a cererii, `pornire_s`
        secunda de pornire a redării, iar `acum` ceasul calculatorului. Întoarce secunda de pornire nouă, la un salt aplicat,
        altfel pe cea primită."""
        try:
            if not saltul_valid(citit):
                return pornire_s
            ts = citit["timestamp"]
            if ts <= self.ultim_ts or ts == self.sarit_ts:
                return pornire_s             # judecat deja, ori era acolo la pornire, ori din viitor și văzut
            if ts > acum + TOLERANTA_CEAS_S:
                self.sarit_ts = ts           # din viitor: nici acum, nici mai târziu; pragul rămâne
                self._judecat(citit, RESPINS, "ceas", t, acum)
                return pornire_s
            self.ultim_ts = ts               # înaintea judecării: un salt care ar strica judecarea nu se rejudecă
            if acum - ts > VARSTA_MAX_S:
                motiv = "prea_veche"
            elif redare is None:
                motiv = "profil"
            elif not self.permis:
                motiv = "oprit"
            else:
                s = secunda_sfertului(citit["inceput"])
                a, b = redare.fereastra
                if s is None or not a <= s < b:
                    motiv = "fereastra"
                elif cerere_sfert(redare.tabel, s / 60) is None:
                    motiv = "lipsa"
                else:
                    nou = pornire_pentru(s, t, redare.fereastra)
                    self._judecat(citit, APLICAT, None, t, acum)
                    return nou
            self._judecat(citit, RESPINS, motiv, t, acum)
            return pornire_s
        except Exception:
            return pornire_s

    def stare(self, timp_sim: int) -> dict:
        """Cheia `salt` a stării cu `timp_sim`: {"permis", "ecou"}. Ecoul unui salt citit la secunda t apare în stările cu
        `timp_sim` de la t + 1 la t + `ECOU_APLICAT_S` (aplicat) ori t + `ECOU_RESPINS_S` (respins), apoi e None."""
        try:
            e = self._ecou
            arata = e is not None and e["t"] + 1 <= timp_sim <= e["t"] + self._durata
            return {"permis": self.permis, "ecou": dict(e) if arata else None}
        except Exception:
            return {"permis": self.permis, "ecou": None}
