"""„Ce urmează”, cât conduce un plan fix: care stradă primește verde și în câte secunde, și ce ar schimba cele două
intervenții plănuite pentru borna M4, „Ține verdele încă 15 s” și „Schimbă acum”.

Modul pur: nu cheamă TraCI, nu citește și nu scrie fișiere. Secundele sunt secunde simulate, iar decizia planului se ia
înaintea pasului de 1 s, ca în live_twin (convenția din pasi.py): starea geamănului se scrie după pas, deci „peste N
secunde” înseamnă „în starea scrisă peste N pași”.

Anunțul nu se calculează cu o formulă: planul se rejoacă, secundă cu secundă, pe o copie mută a controlerului adevărat
(`pas_plan`, apoi `tick()`), până apare verdele următor. Așa, secunda anunțată e cea pe care o va da controlerul, cu verdele
lui minim, cu degajarea pietonilor, cu galbenul și cu roșul.

Intervențiile mută doar momentul unei schimbări din plan, pe etapa de acum: „Ține verdele” o amână cu `PAS_AMANARE_S`
secunde, „Schimbă acum” o cere în fiecare secundă, iar controlerul o primește când îi permite verdele minim. Ultima
intervenție primită ține locul celei de dinainte. Când schimbarea a pornit, intervențiile se șterg, iar etapa următoare are
iar durata planului. Plafonul de verde se ține aici, în `poate_amana`: pe drumul planului, controlerul nu aplică verdele
maxim (îl aplică doar când i se cere faza care e deja pe verde).
"""
from __future__ import annotations

import copy

from romana.control.pasi import pe_verde

PAS_AMANARE_S = 15       # „Ține verdele încă 15 s”: cu atât se amână, la o apăsare, schimbarea etapei de acum
PRAG_ORICUM_S = 5        # „Schimbă acum” nu are rost când planul pornește singur schimbarea în cel mult atâtea secunde
LIMITA_REDARE_S = 400    # cât se rejoacă planul pe copia mută, cel mult; fără verde nou până atunci, nu se anunță nimic

# codurile întoarse de `poate_amana` și de `poate_schimba`
OK = "ok"
SCHIMBARE_PORNITA = "schimbare_pornita"      # semaforul nu mai e pe verde curat: degajarea, galbenul ori roșul au pornit
ETAPA_SCURTA = "etapa_scurta"                # golirea centrului ține 3 s și nu se mută
IN_AFARA_PLANULUI = "in_afara_planului"      # faza de acum nu e a planului (rămasă dintr-o comandă manuală)
VERDE_MAXIM = "verde_maxim"                  # doar la amânare: etapa ar trece de verdele maxim al controlerului
ORICUM = "oricum"                            # doar la „Schimbă acum”: planul pornește oricum schimbarea în câteva secunde


def pas_plan(ctrl, durate, plan_cycle, amanat_s=0, devreme=False) -> None:
    """Decizia de o secundă a unui plan fix: rândurile din bucla geamănului (live_twin.py), mutate aici întocmai.

    `durate` sunt secundele de verde ale celor trei etape, iar `plan_cycle`, fazele lor. Cu valorile implicite, urma
    semaforului e cea de dinainte de mutare. `amanat_s` mută pragul etapei de acum mai târziu; cu `devreme`, în afara etapei
    scurte, pragul e 0: planul cere schimbarea în fiecare secundă, iar controlerul o primește când îi permite `can_switch()`."""
    # pe geamănul corectat, o a treia etapă scurtă e fără pietoni, iar degajarea lor face parte din verde (§ 6.5)
    scurta = hasattr(ctrl, "stare_scurta") and durate[2] < ctrl.min_green
    if ctrl.current not in plan_cycle:
        ctrl.request(plan_cycle[0])
    else:
        k = plan_cycle.index(ctrl.current)
        urm = plan_cycle[(k + 1) % len(plan_cycle)]
        spre = scurta and urm == plan_cycle[2]
        # degajarea pietonilor face parte din verde doar când etapa următoare chiar închide o trecere verde
        inchide = hasattr(ctrl, "treceri") and not ctrl.scurta and any(ctrl.afisata[i] in "Gg" and ctrl._inceput(urm, spre)[i] not in "Gg" for i in ctrl.treceri)
        prag = durate[k] + amanat_s - (ctrl.degajare if inchide else 0)
        if devreme and not getattr(ctrl, "scurta", False):
            prag = 0
        if ctrl.green_time >= prag:
            ctrl.request(urm, scurta=True) if spre else ctrl.request(urm)


class _SemaforMut:
    def setRedYellowGreenState(self, *_a, **_k) -> None:
        return None


class _TraciMut:
    """Ține locul TraCI-ului pe copia controlerului: primește stările semaforului și nu face nimic cu ele."""

    def __init__(self):
        self.trafficlight = _SemaforMut()


def copie_muta(ctrl):
    """Copia controlerului, cu TraCI-ul înlocuit de unul mut: nicio cerere a copiei nu ajunge la SUMO, iar controlerul
    adevărat nu se schimbă (câmpurile lui care se schimbă în timp sunt numere, texte și valori de adevăr)."""
    c = copy.copy(ctrl)
    c.t = _TraciMut()
    return c


def _dupa_amanare(amanat_s, devreme) -> tuple:
    """Intervențiile de după o apăsare pe „Ține verdele”: încă `PAS_AMANARE_S` secunde; un „Schimbă acum” de dinainte cade."""
    return amanat_s + PAS_AMANARE_S, False


def _dupa_schimbare(amanat_s, devreme) -> tuple:
    """Intervențiile de după o apăsare pe „Schimbă acum”: amânările de dinainte cad."""
    return 0, True


def _porneste_singur(ctrl, durate, plan_cycle, amanat_s, devreme) -> bool:
    """Planul, cu intervențiile de acum, pornește schimbarea în cel mult `PRAG_ORICUM_S` decizii?"""
    c = copie_muta(ctrl)
    if hasattr(c, "via_scurta"):
        c.via_scurta = False
    for _ in range(PRAG_ORICUM_S):
        pas_plan(c, durate, plan_cycle, amanat_s, devreme)
        if not pe_verde(c):
            return True
        c.tick()
    return False


def _in_plan(ctrl, plan_cycle) -> str:
    """Partea comună a celor două verificări: `OK` doar pe verdele curat al unei etape din plan care nu e etapa scurtă."""
    if not pe_verde(ctrl):
        return SCHIMBARE_PORNITA
    if getattr(ctrl, "scurta", False):
        return ETAPA_SCURTA
    if ctrl.current not in plan_cycle:
        return IN_AFARA_PLANULUI
    return OK


def poate_amana(ctrl, durate, plan_cycle, amanat_s=0) -> str:
    """„Ține verdele încă 15 s” se poate aplica acum? Întoarce `OK` ori codul motivului.

    Plafonul: durata din plan a etapei, cu amânările de până acum și cu cea cerută, nu trece de `ctrl.max_green`."""
    cod = _in_plan(ctrl, plan_cycle)
    if cod != OK:
        return cod
    if durate[plan_cycle.index(ctrl.current)] + amanat_s + PAS_AMANARE_S > ctrl.max_green:
        return VERDE_MAXIM
    return OK


def poate_schimba(ctrl, durate, plan_cycle, amanat_s=0, devreme=False) -> str:
    """„Schimbă acum” se poate aplica acum? Întoarce `OK` ori codul motivului."""
    cod = _in_plan(ctrl, plan_cycle)
    if cod != OK:
        return cod
    if _porneste_singur(ctrl, durate, plan_cycle, amanat_s, devreme):
        return ORICUM
    return OK


def _reda(ctrl, durate, plan_cycle, amanat_s, devreme):
    """Rejoacă planul pe o copie mută, până la primul verde nou care nu e etapa scurtă.

    Întoarce (faza acelui verde, a câta decizie pornește schimbarea etapei de acum, după câți pași vine verdele) ori None,
    dacă verdele nu apare în `LIMITA_REDARE_S` secunde. Intervențiile țin doar până pornește schimbarea etapei de acum."""
    c = copie_muta(ctrl)
    if hasattr(c, "via_scurta"):
        c.via_scurta = False          # ca în live_twin: sub un plan fix, semaforul nu trece singur prin etapa scurtă
    comutari = c.switches
    pornire = None if pe_verde(c) else 0
    for s in range(1, LIMITA_REDARE_S + 1):
        pas_plan(c, durate, plan_cycle, amanat_s, devreme)
        if not pe_verde(c):
            amanat_s, devreme = 0, False
            if pornire is None:
                pornire = s
        c.tick()
        if c.switches > comutari and c.stage == "green" and not getattr(c, "scurta", False):
            return (int(c.current), pornire, s) if pornire is not None else None
    return None


def anunt_plan(ctrl, durate, plan_cycle, amanat_s=0, devreme=False) -> dict | None:
    """Anunțul „Ce urmează” pentru starea geamănului, dacă de acum încolo conduce planul `durate`.

    Câmpurile: `verde_urmator` (faza primului verde nou care nu e etapa scurtă), `pana_la_pornire_s` (a câta decizie de
    acum pornește schimbarea etapei de acum: 1 e chiar decizia următoare, iar starea scrisă după ea arată deja degajarea ori
    galbenul; 0 dacă schimbarea e deja în curs), `pana_la_verde_s` (după câți pași de 1 s apare acel verde), `amanat_s` și
    `devreme` (intervențiile primite), `amanare` și `schimbare` (codurile lui `poate_amana` și `poate_schimba`),
    `daca_amana_s` și `daca_schimba_s` (secundele până la același verde dacă intervenția s-ar aplica acum; None când nu e
    disponibilă).

    Nu aruncă: pentru date care nu sunt bune ori când verdele nu apare în `LIMITA_REDARE_S` secunde, întoarce None."""
    try:
        baza = _reda(ctrl, durate, plan_cycle, amanat_s, devreme)
        if baza is None:
            return None
        faza, pornire, verde = baza
        amanare = poate_amana(ctrl, durate, plan_cycle, amanat_s)
        schimbare = poate_schimba(ctrl, durate, plan_cycle, amanat_s, devreme)
        daca_amana = daca_schimba = None
        if amanare == OK:
            r = _reda(ctrl, durate, plan_cycle, *_dupa_amanare(amanat_s, devreme))
            daca_amana = r[2] if r else None
        if schimbare == OK:
            r = _reda(ctrl, durate, plan_cycle, *_dupa_schimbare(amanat_s, devreme))
            daca_schimba = r[2] if r else None
        return {"verde_urmator": faza, "pana_la_pornire_s": pornire, "pana_la_verde_s": verde,
                "amanat_s": int(amanat_s), "devreme": bool(devreme), "amanare": amanare, "schimbare": schimbare,
                "daca_amana_s": daca_amana, "daca_schimba_s": daca_schimba}
    except Exception:     # anunțul e doar o informație: o greșeală aici nu are voie să oprească bucla geamănului
        return None


class Interventii:
    """Intervențiile omului pe etapa de acum a planului: câte secunde e amânată schimbarea ei și dacă a fost cerută devreme.

    Folosirea, în fiecare secundă: `pas_plan(ctrl, durate, plan_cycle, iv.amanat_s, iv.devreme)`, apoi `iv.dupa_decizie(ctrl)`."""

    def __init__(self):
        self.amanat_s, self.devreme = 0, False

    def tine(self, ctrl, durate, plan_cycle) -> str:
        """„Ține verdele încă 15 s”: aplică intervenția, dacă se poate, și întoarce codul."""
        cod = poate_amana(ctrl, durate, plan_cycle, self.amanat_s)
        if cod == OK:
            self.amanat_s, self.devreme = _dupa_amanare(self.amanat_s, self.devreme)
        return cod

    def schimba(self, ctrl, durate, plan_cycle) -> str:
        """„Schimbă acum”: aplică intervenția, dacă se poate, și întoarce codul."""
        cod = poate_schimba(ctrl, durate, plan_cycle, self.amanat_s, self.devreme)
        if cod == OK:
            self.amanat_s, self.devreme = _dupa_schimbare(self.amanat_s, self.devreme)
        return cod

    def dupa_decizie(self, ctrl) -> None:
        """După decizia planului: odată pornită schimbarea, intervențiile se șterg (etapa următoare are durata planului)."""
        if not pe_verde(ctrl):
            self.amanat_s, self.devreme = 0, False
