"""Canalul intervențiilor „Ce urmează”: drumul unei intervenții a omului („Ține verdele încă 15 s”, „Schimbă acum”) de la
fișierul scris de server până la semafor și înapoi la pagină, ca ecou.

Modul pur: nu citește și nu scrie fișiere, nu are ceas propriu și nu cheamă TraCI. Fișierul îl citește geamănul
(`live_twin.citeste_interventie`), iar ceasul calculatorului și secunda simulării vin ca argumente. Regula semaforului o
judecă `urmeaza.Interventii`, pe copii mute ale controlerului: canalul doar hotărăște ce intervenție e nouă, în ce mod se
primește și ce se spune paginii despre ea.

Folosirea, în fiecare secundă a buclei geamănului (t e `timp_sim` al ultimei stări scrise):

    amanat_s, devreme = canal.inainte(citita, ctrl, durate, plan_cycle, mod, sub, t, time.time())
    pas_plan(ctrl, durate, plan_cycle, amanat_s, devreme); canal.dupa_decizie(ctrl)      # doar sub un plan fix
    ... pasul de 1 s, t += 1 ...
    stare["urmeaza"] = canal.stare(anunt, ctrl, t, time.time())

Regulile, pe scurt:
- o intervenție e un obiect cu exact două chei, `tip` (din `TIPURI`) și `timestamp` (numărul cu virgulă pus de server,
  ceasul calculatorului); orice altceva e ca un fișier lipsă;
- se ia în seamă o singură dată pe `timestamp`; ce era în fișier dinaintea pornirii geamănului nu se aplică;
- una citită la mai mult de `VARSTA_MAX_S` secunde după `timestamp` e respinsă (`prea_veche`);
- se primesc doar cât conduce „Planul observat” (`PRIMESTE`); altfel sunt respinse (`alt_mod`), iar planul merge simplu;
- la orice schimbare de mod, intervențiile se șterg, iar cea primită, aflată în curs, e depășită (`mod_schimbat`);
- ecoul are două locuri: `interventie` (ultima primită, urmărită până la verde) și `respinsa` (ultima respinsă).

Nicio funcție de aici nu aruncă: bucla geamănului nu prinde excepțiile, deci una l-ar opri. La orice greșeală, canalul se
șterge (fără intervenții și fără ecouri) și planul merge simplu; pragul timestamp-urilor rămâne, ca aceeași intervenție
să nu fie judecată a doua oară.
"""
from __future__ import annotations

import json
import math

from romana.control.urmeaza import OK, Interventii, anunt_plan

TIPURI = ("amana", "schimba")               # „Ține verdele încă 15 s”, „Schimbă acum”
PRIMESTE = ("program", "plan_observat")     # (mod, mod_program) în care se primesc intervenții
VARSTA_MAX_S = 10                           # o intervenție mai veche de atât (ceasul calculatorului) nu se mai aplică
TOLERANTA_CEAS_S = 1.0                      # un timestamp cu cel mult atât înaintea ceasului geamănului se judecă normal
MARIME_MAX_OCTETI = 1024                    # interventie.json mai mare de atât nu se citește
ECOU_RESPINS_S, ECOU_APLICAT_S, ECOU_DEPASIT_S = 10, 30, 10      # în câte stări (secunde simulate) rămâne ecoul
PRIMITA, RESPINSA, APLICATA, DEPASITA = "primita", "respinsa", "aplicata", "depasita"
ALT_MOD, PREA_VECHE, MOD_SCHIMBAT, SECUNDA_RATATA, EROARE = "alt_mod", "prea_veche", "mod_schimbat", "secunda_ratata", "eroare"
CHEI_ECOU = ("timestamp", "tip", "stare", "cod", "citit_la", "citit_t", "verde", "promis_t", "plan_t", "mutat_s",
             "amanat_s", "inlocuieste", "aplicat_t", "aplicat_la", "fata_de_plan_s", "mod_nou")
CHEI_STARE = ("anunt", "primeste", "interventie", "respinsa")


def interventie_valida(d) -> bool:
    """Un obiect cu exact cheile `tip` și `timestamp`: tipul, un text din `TIPURI`; timestamp-ul, un număr cu virgulă
    (nu întreg, nu valoare de adevăr, nu text), finit și pozitiv. Nu aruncă pentru nicio valoare."""
    try:
        if type(d) is not dict or set(d) != {"tip", "timestamp"}:
            return False
        tip, ts = d["tip"], d["timestamp"]
        # tipul întâi: math.isfinite pe un întreg uriaș (10**400) ar arunca OverflowError
        return type(tip) is str and tip in TIPURI and type(ts) is float and math.isfinite(ts) and ts > 0
    except Exception:
        return False


def _ecou(citita: dict, stare: str, cod: str, t, acum, amanat_s: int, expira_t) -> dict:
    """Ecoul unei intervenții, cu toate cheile; aruncă dacă secunda simulării ori ceasul nu sunt numere bune."""
    if type(t) is not int or type(acum) not in (int, float) or not math.isfinite(acum) or type(cod) is not str:
        raise TypeError("secunda simulării, ceasul ori codul nu se pot scrie în ecou")
    return {"timestamp": citita["timestamp"], "tip": citita["tip"], "stare": stare, "cod": cod, "citit_la": float(acum),
            "citit_t": t, "verde": None, "promis_t": None, "plan_t": None, "mutat_s": None, "amanat_s": amanat_s,
            "inlocuieste": None, "aplicat_t": None, "aplicat_la": None, "fata_de_plan_s": None, "mod_nou": None,
            "_expira_t": expira_t, "_comutari": None}


class Canal:
    """Starea canalului, pe durata unei rulări a geamănului. `pornit_la` e ceasul calculatorului la pornire: o intervenție
    cu timestamp-ul de până atunci era în fișier dinaintea pornirii și nu se aplică."""

    def __init__(self, pornit_la: float):
        self.iv = Interventii()
        # pragul sub care nu se mai ia nimic în seamă; un ceas de pornire care nu e număr închide canalul (nimic nu se primește)
        bun = type(pornit_la) in (int, float) and math.isfinite(pornit_la)
        self.ultim_ts = float(pornit_la) if bun else math.inf
        self.sarit_ts = None             # timestamp-ul din viitor văzut ultima dată: nu se aplică nici mai târziu
        self.mod = None                  # perechea (mod, mod_program) a secundei dinainte
        self.primeste = False            # conduce „Planul observat”
        self._interventie = None         # ecoul ultimei intervenții primite
        self._respinsa = None            # ecoul ultimei intervenții respinse

    def _sterge(self) -> None:
        """După o greșeală: fără intervenții și fără ecouri, planul merge simplu. Pragul timestamp-urilor și modul rămân:
        intervenția care a dus aici nu se judecă a doua oară."""
        self.iv = Interventii()
        self.primeste = False
        self._interventie = self._respinsa = None

    def interventii(self) -> tuple:
        """(amânarea în vigoare, „Schimbă acum” primit), de dat lui `pas_plan` și anunțului."""
        try:
            if self.primeste:
                return self.iv.amanat_s, self.iv.devreme
        except Exception:
            self._sterge()
        return 0, False

    def inainte(self, citita, ctrl, durate, plan_cycle, mod, sub, t, acum) -> tuple:
        """Înaintea deciziei planului: ia în seamă schimbarea de mod, apoi intervenția citită din fișier, dacă e una nouă.

        `citita` e ce s-a citit din `interventie.json` (orice obiect ori None), `mod` și `sub` sunt modul și `mod_program`
        ale secundei, `durate`, duratele planului fix (None în afara lui), `t`, `timp_sim` al ultimei stări scrise, iar `acum`,
        ceasul calculatorului. Întoarce (amanat_s, devreme) pentru `pas_plan`: (0, False) ori de câte ori nu conduce
        „Planul observat”."""
        noua = None
        try:
            # 1. schimbarea de mod șterge intervențiile, iar cea primită, aflată în curs, e depășită
            pereche = (mod, sub)
            if self.mod is not None and pereche != self.mod:
                self.iv = Interventii()
                e = self._interventie
                if e is not None and e["stare"] == PRIMITA:
                    e.update(stare=DEPASITA, cod=MOD_SCHIMBAT, mod_nou=mod if type(mod) is str else None,
                             _expira_t=t + 1 + ECOU_DEPASIT_S)
            self.mod = pereche
            self.primeste = pereche == PRIMESTE and durate is not None
            # 2. intervenția din fișier, dacă e nouă
            if interventie_valida(citita):
                ts = citita["timestamp"]
                if ts <= self.ultim_ts or ts == self.sarit_ts:
                    pass                             # luată deja în seamă, ori era acolo la pornire, ori din viitor și văzută
                elif ts > acum + TOLERANTA_CEAS_S:
                    self.sarit_ts = ts               # din viitor: nici acum, nici mai târziu; pragul rămâne
                else:
                    self.ultim_ts = ts               # înaintea judecării: una care ar strica judecarea nu se rejudecă
                    noua = citita
                    self._judeca(noua, ctrl, durate, plan_cycle, t, acum)
            return self.interventii()
        except Exception:
            self._sterge()
            if noua is not None:
                try:                                 # ecoul greșelii, dacă se poate face; altfel, niciun ecou
                    self._respinsa = _ecou(noua, RESPINSA, EROARE, t, acum, 0, t + 1 + ECOU_RESPINS_S)
                except Exception:
                    self._respinsa = None
            return 0, False

    def _judeca(self, citita: dict, ctrl, durate, plan_cycle, t, acum) -> None:
        """O intervenție nouă: prea veche, în alt mod, respinsă de regula semaforului ori primită."""
        iv = self.iv
        if acum - citita["timestamp"] > VARSTA_MAX_S:
            cod = PREA_VECHE
        elif not self.primeste:
            cod = ALT_MOD
        else:
            a0 = anunt_plan(ctrl, durate, plan_cycle, iv.amanat_s, iv.devreme)             # anunțul dinaintea ei
            cod = iv.tine(ctrl, durate, plan_cycle) if citita["tip"] == "amana" else iv.schimba(ctrl, durate, plan_cycle)
        if cod != OK:
            self._respinsa = _ecou(citita, RESPINSA, cod, t, acum, iv.amanat_s if self.primeste else 0, t + 1 + ECOU_RESPINS_S)
            return
        a1 = anunt_plan(ctrl, durate, plan_cycle, iv.amanat_s, iv.devreme)                 # anunțul de după
        e = _ecou(citita, PRIMITA, OK, t, acum, iv.amanat_s, None)
        e.update(verde=a1["verde_urmator"], promis_t=t + a1["pana_la_verde_s"], plan_t=t + a0["pana_la_verde_s"],
                 mutat_s=a1["pana_la_verde_s"] - a0["pana_la_verde_s"], _comutari=ctrl.switches)
        veche = self._interventie
        if veche is not None and veche["stare"] == PRIMITA:      # pe aceeași etapă: „față de plan” rămâne planul fără nicio apăsare
            e.update(inlocuieste=veche["timestamp"], plan_t=veche["plan_t"])
        self._interventie = e

    def dupa_decizie(self, ctrl) -> None:
        """După decizia planului: odată pornită schimbarea, intervențiile se șterg (ecoul celei primite rămâne până la verde)."""
        try:
            self.iv.dupa_decizie(ctrl)
        except Exception:
            self._sterge()

    def stare(self, anunt, ctrl, t, acum) -> dict:
        """Cheia `urmeaza` a stării care se scrie după pas (`t` e `timp_sim` al ei): anunțul, dacă se primesc intervenții
        și cele două ecouri. Tot aici se vede sosirea verdelui promis și se scot ecourile expirate."""
        try:
            if anunt is not None and type(anunt) is not dict:
                raise TypeError("anunțul nu e un obiect")
            e = self._interventie
            if e is not None and e["stare"] == PRIMITA:
                sosit = ctrl.switches > e["_comutari"] and ctrl.stage == "green" and not getattr(ctrl, "scurta", False)
                if sosit and t == e["promis_t"] and ctrl.current == e["verde"]:
                    if type(acum) not in (int, float) or not math.isfinite(acum):
                        raise TypeError("ceasul nu se poate scrie în ecou")
                    e.update(stare=APLICATA, aplicat_t=t, aplicat_la=float(acum), fata_de_plan_s=t - e["plan_t"],
                             _expira_t=t + ECOU_APLICAT_S)
                elif sosit or t >= e["promis_t"]:        # plasă: verdele n-a venit la secunda promisă ori a venit altul
                    e.update(stare=DEPASITA, cod=SECUNDA_RATATA, _expira_t=t + ECOU_DEPASIT_S)
            if self._interventie is not None and self._interventie["_expira_t"] is not None and t >= self._interventie["_expira_t"]:
                self._interventie = None
            if self._respinsa is not None and t >= self._respinsa["_expira_t"]:
                self._respinsa = None
            if anunt is not None and not self.primeste:      # anunțul rămâne, dar spune că aici nu se primește nimic
                anunt = {**anunt, "amanare": ALT_MOD, "schimbare": ALT_MOD, "daca_amana_s": None, "daca_schimba_s": None}
            st = {"anunt": anunt, "primeste": self.primeste,
                  "interventie": None if self._interventie is None else {k: self._interventie[k] for k in CHEI_ECOU},
                  "respinsa": None if self._respinsa is None else {k: self._respinsa[k] for k in CHEI_ECOU}}
            json.dumps(st, allow_nan=False)                  # starea se scrie în sim_state.json: ce nu se poate scrie nu iese de aici
            return st
        except Exception:
            self._sterge()
            return {"anunt": None, "primeste": False, "interventie": None, "respinsa": None}
