"""Geamănul digital în timp real: SUMO pe cererea unei zile numărate de cameră, cu semaforul pieței pe „Planul observat” (72/48/3).

Procesul injectează în fiecare secundă, în SUMO, vehicule pe brațele Pieței Romane (proces Poisson, rute realiste din setul
candidat; bicicliștii pe rute permise bicicletelor), plus pietoni pe traseele care trec prin piață. Implicit (`--trafic zi`),
cererea e cea estimată din numărătorile publicate ale camerei pentru ziua din config/redare_zi.json (tabelul zilei,
cerere_zi.py), sfert cu sfert: intrările pe brațe, virajele din matricea origine–destinație, ponderile claselor și pietonii
sfertului (factorii pietonilor sunt puși o singură dată, în tabel). Ceasul redării pornește la ora calculatorului, dacă ea
cade în fereastra din config (altfel la începutul ei; `--ora-zilei HH:MM` îl fixează), merge cu secundele simulate și, la
capătul ferestrei, se reia de la începutul ei. E cererea estimată din numărători, nu traficul pieței; simularea nu e
validată față de cameră. Profilul de referință (`profil_referinta` din cerere, o ipoteză) rămâne rezerva: la un sfert lipsă
din tabel și la orice greșeală a redării (spuse în stare, fără oprirea buclei), iar `--trafic profil` e ieșirea de urgență.
Cererea folosită pleacă la dispecerat în cheia `cerere` a stării. Din „Detalii”, un clic pe bara unui sfert al ferestrei
mută ceasul redării la începutul acelui sfert (saltul la un sfert: /api/salt → outputs/live/salt.json, salt_redare.py),
cu ecoul în cheia `salt` a stării; `--fara-salt` îl oprește, iar cererea zilei merge mai departe, sfert cu sfert.

Colectarea de la cameră s-a încheiat pe 15.11.2026. Citirea stării camerei vii (outputs/live/state.json – debite pe brațe,
viraje observate, pietoni pe treceri) a rămas în cod, ca istoric, doar cu `--trafic profil`: o stare mai nouă de 60 s s-ar
folosi, cu aceleași debite și aceleași proporții de viraj (pietonii: debitul de pe trecerile vizibile ×
factor_extrapolare_pietoni), iar ultimele debite bune s-ar păstra până la 20 de minute, înainte de întoarcerea pe profilul
de referință.

Semaforul pieței e condus implicit de „Planul observat” (planul fix 72/48/3, dedus din cameră la vârful zilei de luni, 26.10,
§ 6.5), programul în vigoare; din dispecerat se poate cere și comanda manuală. Agentul RL, planul fix de referință
(N–S / E–V / pietoni) și Max-Pressure sunt retrase, istoric: le mai pot cere doar paginile istorice ale dispeceratului.

Starea publicată arată și pașii unei schimbări de fază (src/romana/control/pasi.py): verdele, degajarea pietonilor, galbenul
și roșul, cu secundele rămase, ținta și, pentru fiecare fază, în câte secunde simulate ar ajunge verdele ei. Cu ele și cu
`comanda_citita_ts`, dispeceratul urmărește o comandă pas cu pas, până la verdele cerut. Starea se scrie în fiecare secundă
în outputs/live/sim_state.json (`scrie_stare`).

Rulare:  python -m romana.bridge.live_twin [--gui] [--trafic zi|profil] [--ora-zilei HH:MM] [--fara-salt]
(`--model`, implicit models/ppo_romana.zip, e agentul retras, istoric: conduce semaforul doar la o comandă „ai”.)
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import time
import xml.etree.ElementTree as ET
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from romana.bridge.cerere_zi import banda, ceas_redarii, cerere_sfert, incarca, minut, secunda_de_pornire, stare_profil, stare_zi
from romana.bridge.salt_redare import SaltRedare, citeste_saltul
from romana.common import DEMAND_DIR, MODELS_DIR, NET_DIR, OUTPUT_DIR, load_json
from romana.control.canal import MARIME_MAX_OCTETI, Canal
from romana.control.faze import controler, faze_romana
from romana.control.pasi import CADENTA_S, pasi_semafor
from romana.control.signals import SignalController
from romana.control.urmeaza import anunt_plan, pas_plan

LIVE = OUTPUT_DIR / "live"
SUBPASI = 5          # pași de simulare pe secundă (0,2 s): mișcare fluentă în SUMO-GUI
# programul pe cazuri de trafic (docs/DOCUMENTATIE.md, Anexa B.9; doar la variantele retrase de mai jos): cazul se alege după
# debitul echilibrat măsurat de cameră (media dintre intrări și ieșiri, veh/h): lejer sub PRAG_LEJER, intens peste PRAG_GREU,
# mediu între ele.
# Pragurile vin din ziua de validare, luni, 26.10, înregistrată continuu (cele vechi, 1 300 / 2 000, veneau din zilele
# subnumărate 21–22.10, iar cu debitele de acum ar fi pus aproape toată ziua la „intens”)
PRAG_LEJER, PRAG_GREU = 2400, 4100
# varianta programului: geamănul rulează "plan_observat", programul în vigoare (niciun plan nou nu e dovedit mai bun,
# § 9.2). Celelalte variante sunt retrase, istoric: rămân doar pentru legătura cu decizie.py (VARIANTA_LIVE) și cu
# testele; nu le alege nicio opțiune, nicio comandă și niciun fișier, ci doar o schimbare a lui VARIANTA_PROGRAM în sursă.
#   "plan_observat" – în vigoare: planul observat, 72/48/3, dedus din cameră la vârful zilei de luni, 26.10 (§ 6.5), în
#                     geamănul corectat;
#   "plan_scurt"   – retrasă, istoric: planul fix 12/14/12, cel mai bun plan unic din grila pe geamănul calibrat; câștigătorul
#                    testului pe miercuri 28.10 (Anexa B.10): egal cu "tod_debit" și cu E13 – rezultat retras pe 2.11, fiindcă
#                    geamănul avea teleportări în masă (§ 6.5);
#   "realist"      – retrasă, istoric: agentul oficial la trafic lejer, E3 la mediu și intens (în vigoare până pe 29.10, Anexa B.4);
#   "e13"          – retrasă, istoric: agentul E13 singur (oficialul reantrenat pe cererea calibrată, Anexa B.5);
#   "tod_debit"    – retrasă, istoric: planuri fixe pe cazuri: 16/10/12 la trafic lejer și mediu, 12/14/12 la trafic intens;
#   "marginea_sus" – retrasă, istoric: participanți disciplinați: E9 / E3 / planul 46/48/12 (Anexa B.2);
#   "plan_60_40", "plan_45_30" – retrase, istoric: planurile 60/40/3 și 45/30/3, candidați pe zilele noi, în geamănul
#                    corectat, fără câștig dovedit (§ 9.2);
#   "e15"          – retrasă, istoric: agentul E15, antrenat pe geamănul înghețat (Anexa B.5, § 9.2).
# Un nume din afara listei oprește geamănul la pornire, ca să nu ruleze pe tăcute alt program. Pe ecranul dispeceratului
# apare tot „Planul observat”; ce rulează de fapt nu se mai scrie pe ecran (doar anunțul pentru cititorul de ecran, la o
# schimbare), iar „Ce urmează” se arată doar pe `plan_observat`.
VARIANTA_PROGRAM = "plan_observat"
VARIANTE_PROGRAM = ("realist", "e13", "plan_scurt", "plan_observat", "plan_60_40", "plan_45_30", "e15", "tod_debit", "marginea_sus")
PLAN_LUNG = (46, 48, 12)
PLAN_SCURT = (12, 14, 12)
PLAN_MEDIU = (16, 10, 12)
PLAN_OBSERVAT = (72, 48, 3)
PLAN_60_40, PLAN_45_30 = (60, 40, 3), (45, 30, 3)
PLANURI_FIXE = {"plan_lung": PLAN_LUNG, "plan_scurt": PLAN_SCURT, "plan_mediu": PLAN_MEDIU, "plan_observat": PLAN_OBSERVAT,
                "plan_60_40": PLAN_60_40, "plan_45_30": PLAN_45_30}   # verde N–S, E–V, pietoni (s)
MODEL_PRANZ = MODELS_DIR / "ppo_romana_zn3.zip"   # agentul E3, cel mai bun la trafic moderat (prânz)
MODEL_LEJER = MODELS_DIR / "ppo_romana_lejer.zip"  # agentul E9, specialistul de trafic lejer (Anexa B.2)
MODEL_E13 = MODELS_DIR / "ppo_romana_cal.zip"     # agentul E13, oficialul reantrenat pe cererea calibrată (Anexa B.5)
MODEL_E15 = MODELS_DIR / "ppo_e15.zip"            # agentul E15, antrenat pe geamănul înghețat (§ 9.2)


def load_route_pool(cfg: dict, vclass: str = "passenger") -> dict[tuple[str, str], list[list[str]]]:
    from romana.bridge.build_demand import build_candidates, build_candidates_brate, candidates_file, write_vtypes

    arms = cfg["brate"]
    cand = candidates_file(vclass)
    if not cand.exists():   # fișier regenerabil, nu e în Git
        write_vtypes()
        build_candidates(cfg, vclass=vclass)
    if cfg.get("rute_pe_brate") and vclass == "passenger":    # geamănul corectat: rutele pornesc de pe bulevardul brațului (§ 6.5)
        cand = DEMAND_DIR / cfg["rute_pe_brate"]["fisier"]
        build_candidates_brate(cfg, cand)
    pool = defaultdict(list)
    for _, el in ET.iterparse(cand):
        if el.tag != "route":
            continue
        edges = el.get("edges").split()
        for o, oi in arms.items():
            if not oi["intrare"] or oi["intrare"] not in edges:
                continue
            i = edges.index(oi["intrare"])
            for d, di in arms.items():
                if di["iesire"] in edges[i:]:
                    pool[(o, d)].append(edges)
    return pool


def read_json(path: Path, max_age: float | None = None):
    try:
        if max_age is not None and time.time() - path.stat().st_mtime > max_age:
            return None
        # din octeți, json recunoaște singur UTF-8, UTF-8 cu BOM, UTF-16 și UTF-32 (un fișier salvat de mână, din Notepad)
        return json.loads(path.read_bytes())
    except (OSError, ValueError):      # ValueError cuprinde și JSONDecodeError, și UnicodeDecodeError
        return None


MODURI_COMENZII = ("ai", "fix", "max_pressure", "manual", "program")   # modurile din dispecerat (server.MODES)
FAZE_MANUALE = 5       # ca server.FAZE_MANUALE: etapa scurtă, a șasea afișată, nu se cere


def comanda_valida(cmd) -> bool:
    """O comandă pe care geamănul o poate aplica: un mod cunoscut, iar la cel manual o fază din listă, dacă e dată
    (fără fază, comanda manuală ține faza de acum)."""
    if not isinstance(cmd, dict) or cmd.get("mod") not in MODURI_COMENZII:
        return False
    if cmd["mod"] == "manual" and "faza" in cmd:
        f = cmd["faza"]
        return isinstance(f, int) and not isinstance(f, bool) and 0 <= f < FAZE_MANUALE
    return True


def citeste_comanda(cale: Path, anterioara: dict | None = None) -> dict:
    """Comanda din dispecerat; fără fișier, programul. Un fișier care există, dar nu se poate citi chiar acum (serverul îl
    rescrie în acel moment) sau nu conține o comandă pe care geamănul o poate aplica (un mod necunoscut, o fază manuală din
    afara listei, un fișier scris greșit de mână), lasă comanda de dinainte, iar la prima citire, programul: altfel geamănul
    ar trece o secundă pe program, iar planul fix ar putea porni singur o schimbare de fază, pe care n-a cerut-o nimeni."""
    cmd = read_json(cale)
    if not comanda_valida(cmd):
        return anterioara if anterioara is not None and cale.exists() else {"mod": "program"}
    return cmd


def citeste_interventie(cale: Path):
    """Ce e acum în `interventie.json`, fișierul în care serverul scrie intervențiile „Ce urmează”: obiectul JSON citit ori
    None. Validitatea o judecă `canal.interventie_valida`. Se citesc cel mult `MARIME_MAX_OCTETI` + 1 octeți; un fișier mai
    mare nu e al serverului și nu se ia în seamă. Nu aruncă, nu așteaptă și nu reîncearcă: un fișier lipsă, gol, pe jumătate
    scris ori ținut de server chiar în acea clipă dă None, iar secunda următoare îl citește din nou."""
    try:
        with open(cale, "rb") as f:
            date = f.read(MARIME_MAX_OCTETI + 1)
        if len(date) > MARIME_MAX_OCTETI:
            return None
        return json.loads(date)      # din octeți: UTF-8, UTF-8 cu BOM, UTF-16 și UTF-32, ca la comandă
    except Exception:                # bucla geamănului nu prinde excepțiile: una de aici l-ar opri
        return None


def stare_pasi(ctrl, timp_sim: int, cmd: dict) -> dict:
    """Câmpurile pentru dispecerat: pașii schimbării de fază (pasi.py, cu `faza_tinta` corectă și în degajarea pietonilor) și
    ecoul comenzii citite, după care pagina își recunoaște comanda (`timestamp`-ul scris de server)."""
    return {**pasi_semafor(ctrl, timp_sim, CADENTA_S), "comanda_citita_ts": cmd.get("timestamp")}


def stare_urmeaza(ctrl, durate, plan_cycle, amanat_s=0, devreme=False) -> dict | None:
    """Câmpul `urmeaza` al stării: cât conduce un plan fix, care stradă primește verde și în câte secunde (urmeaza.py);
    None când nu conduce un plan fix (`durate` None). Nu aruncă: bucla geamănului nu prinde excepțiile, deci una de aici l-ar opri."""
    if durate is None:
        return None
    try:
        return anunt_plan(ctrl, durate, plan_cycle, amanat_s, devreme)
    except Exception:
        return None


ISTORIC_S, ISTORIC_PAS_S = 600, 5   # istoricul cozii totale: cât acoperă (s) și la câte secunde pleacă un punct


def istoric_coada(hist: list, t: int, coada: int) -> tuple[list, list]:
    """Istoricul cozii totale după secunda t (un punct pe secundă): cel păstrat, de cel mult ISTORIC_S + 1 puncte (de la
    t − ISTORIC_S la t), și cel trimis dispeceratului (`istoric_coada`), un punct la ISTORIC_PAS_S secunde, numărate
    înapoi de la t. Ultimul punct trimis e deci mereu cel de acum (`coada_total`), iar cu istoricul plin graficul din
    „Detalii” acoperă zece minute întregi."""
    hist = [*hist[-ISTORIC_S:], [t, coada]]
    return hist, hist[::-ISTORIC_PAS_S][::-1]


def turning_ratios(cfg: dict, observed: dict[str, int]) -> dict[str, dict[str, float]]:
    """Proporții de viraj: virajele observate de cameră + distribuția a priori ca regularizare."""
    w = cfg.get("pondere_prior", 2.0)
    out = {}
    for o, prior in cfg["prior_destinatii"].items():
        tot = sum(prior.values())
        s = {d: observed.get(f"{o}>{d}", 0) + w * p / tot for d, p in prior.items()}
        z = sum(s.values())
        out[o] = {d: v / z for d, v in s.items()}
    # cotele care în scenarii nu vin din proporții (§ 4.3); în timp real nu există traiectorii numărate pe viraj, deci și virajul de pe Magheru are o cotă declarată
    cote = dict(cfg.get("cote_fixe") or {})
    for o, f in (cfg.get("cote_timp_real") or {}).items():
        cote[o] = {**cote.get(o, {}), **f}
    for o, fixe in cote.items():
        if o in out:
            rest = sum(v for d, v in out[o].items() if d not in fixe) or 1.0
            out[o] = {**{d: (1 - sum(fixe.values())) * v / rest for d, v in out[o].items() if d not in fixe}, **fixe}
    return out


def ia_lacatul(dosar: Path = LIVE):
    """Un singur geamăn la un moment dat: doi, porniți din două lansări, ar scrie amândoi în `outputs/live/sim_state.json`.
    Blocarea dispare odată cu procesul, oricum s-ar încheia acesta (ca `paznic.ia_lacatul`). Întoarce fișierul blocat (de ținut
    deschis) sau None dacă îl ține deja alt geamăn."""
    import msvcrt
    dosar.mkdir(parents=True, exist_ok=True)
    fh = open(dosar / "geaman.lock", "a+b")
    try:
        fh.seek(0)
        msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        fh.close()
        return None
    return fh


SCRIERE_INCERCARI, SCRIERE_PAUZA_S = 3, 0.01
_inlocuieste, _doarme = os.replace, time.sleep     # ca în server.py: testele le pot înlocui fără să atingă `os` și `time`


def scrie_stare(dosar: Path, stare: dict) -> bool:
    """Scrie starea pentru dispecerat în `sim_state.json` din `dosar`, prin `sim_tmp.json`, înlocuit dintr-o mișcare: serverul
    vede ori starea veche, ori pe cea nouă, niciodată una pe jumătate scrisă. Pe Windows, înlocuirea eșuează cât timp serverul
    citește chiar atunci fișierul: se încearcă de cel mult `SCRIERE_INCERCARI` ori, cu `SCRIERE_PAUZA_S` între încercări
    (pauza intră în secunda reală, nu în cea simulată). Întoarce False dacă nu s-a putut: `sim_state.json` rămâne cel de
    dinainte, iar `sim_tmp.json` rămâne și se rescrie la secunda următoare. Nu aruncă: bucla geamănului nu prinde excepțiile,
    deci una de aici l-ar opri."""
    tmp = dosar / "sim_tmp.json"
    try:
        tmp.write_text(json.dumps(stare, ensure_ascii=False), encoding="utf-8")
        for incercare in range(SCRIERE_INCERCARI):
            try:
                _inlocuieste(tmp, dosar / "sim_state.json")
                return True
            except OSError:
                if incercare + 1 < SCRIERE_INCERCARI:
                    _doarme(SCRIERE_PAUZA_S)
    except Exception:
        pass
    return False


_acum = datetime.now        # ca _inlocuieste și _doarme: testele pot fixa ora calculatorului de la care pornește redarea


def _ora(secunda: int) -> str:
    """Secunda zilei → „HH:MM”."""
    return f"{secunda // 3600:02d}:{secunda % 3600 // 60:02d}"


def _numar_bun(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v >= 0


def cererea_secundei(redare, t: int, pornire_s: int, banda_f: dict | None, ref: dict,
                     cfg: dict) -> tuple[dict, dict, dict, float, float, str, dict | None]:
    """(rates, ratios, shares, ped_rate, debit, src, cerere_st) pentru secunda simulată t, pe ziua redată: sfertul în care
    cade ceasul redării (`ceas_redarii`, `cerere_sfert`), cu intrările, virajele și ponderile claselor lui, iar pietonii
    cum sunt în tabel, fără niciun factor în plus. La un sfert lipsă ori la orice greșeală a redării (un tabel stricat,
    cifre care nu se pot injecta), profilul de referință, cu motivul („sfert lipsă” ori „eroare la cererea zilei”) în
    `cerere_st` (cheia `cerere` a stării). Nu aruncă: bucla geamănului nu prinde excepțiile, deci una de aici l-ar opri."""
    secunda, motiv, eroare = None, "eroare la cererea zilei", ""
    try:
        secunda = ceas_redarii(t, pornire_s, redare.fereastra)
        sfert = cerere_sfert(redare.tabel, secunda / 60)
        if sfert is None:
            motiv = "sfert lipsă"
        else:
            rates = {o: float(v) for o, v in sfert["intrari_veh_h"].items()}
            ratios = sfert["viraje"]
            shares = dict(sfert["pondere_clase"])
            ped_rate = float(sfert["pietoni_h"])
            # ce ar opri bucla la injectare: o clasă fără tip de vehicul în SUMO (aceleași clase ca profilul), ponderi ori
            # proporții care nu sunt numere pozitive, un debit negativ ori NaN (cu NaN, Poisson ar injecta în fiecare secundă)
            if not (shares and set(shares) <= set(ref["pondere_clase"]) and all(_numar_bun(p) and p > 0 for p in shares.values())
                    and all(_numar_bun(v) for v in (*rates.values(), ped_rate))
                    and all(rand and all(_numar_bun(p) for p in rand.values()) and sum(rand.values()) > 0 for rand in ratios.values())):
                raise ValueError(f"sfertul {sfert['inceput']}: cifre care nu se pot injecta")
            src = f"cererea zilei {redare.zi}, sfertul {sfert['inceput']}–{sfert['sfarsit']}"
            return rates, ratios, shares, ped_rate, sum(rates.values()), src, stare_zi(redare, sfert, secunda, banda_f)
    except Exception as e:
        eroare = f"{type(e).__name__}: {e}"[:160]
    # profilul de referință, ca rezervă a redării (aceleași cifre ca la --trafic profil, folosite din 15.11)
    rates = {k: float(v) for k, v in ref["intrari_veh_h"].items()}
    ratios = turning_ratios(cfg, {})
    shares = {k: v for k, v in ref["pondere_clase"].items() if v > 0}
    ped_rate = float(ref.get("pietoni_h", 0))
    zi = getattr(redare, "zi", None)
    # motivul erorii intră în `src`, deci în jurnalul geamănului, o dată la fiecare schimbare (last_src); în stare rămâne doar „motiv”
    src = f"profil de referință (sfert lipsă în {zi})" if motiv == "sfert lipsă" else f"profil de referință (eroare la cererea zilei {zi}: {eroare})"
    try:
        cerere_st = stare_profil(rates, ratios, ped_rate, motiv, redare, secunda, banda_f)
    except Exception:
        try:
            cerere_st = stare_profil(rates, ratios, ped_rate, motiv)
        except Exception:
            cerere_st = None
    return rates, ratios, shares, ped_rate, sum(rates.values()), src, cerere_st


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gui", action="store_true", help="deschide sumo-gui")
    ap.add_argument("--model", default=str(MODELS_DIR / "ppo_romana.zip"))
    ap.add_argument("--viteza", type=float, default=1.0, help="1 = timp real; 0 = cât de repede se poate")
    ap.add_argument("--durata", type=int, default=0, help="secunde simulate până la oprire (0 = continuu)")
    ap.add_argument("--geaman-vechi", action="store_true", help="rețeaua, tipurile și rutele de dinainte de 2.11 (§ 6.5), doar pentru comparație")
    ap.add_argument("--trafic", choices=("zi", "profil"), default="zi",
                    help="zi = cererea estimată din numărătorile camerei pentru ziua din config/redare_zi.json, sfert cu sfert; "
                         "profil = profilul de referință (ipoteză), ieșirea de urgență")
    ap.add_argument("--ora-zilei", default=None, metavar="HH:MM", help="doar cu --trafic zi: ora din fereastră de la care pornește redarea")
    ap.add_argument("--fara-salt", action="store_true",
                    help="fără saltul la un sfert din „Detalii” (/api/salt); cererea zilei merge mai departe, sfert cu sfert")
    args = ap.parse_args(argv)
    if VARIANTA_PROGRAM not in VARIANTE_PROGRAM:
        raise SystemExit(f"VARIANTA_PROGRAM necunoscută: {VARIANTA_PROGRAM!r}; variantele: {', '.join(VARIANTE_PROGRAM)}")
    if args.geaman_vechi and VARIANTA_PROGRAM in ("plan_60_40", "plan_45_30", "e15"):
        raise SystemExit(f"Varianta {VARIANTA_PROGRAM} există doar pe geamănul corectat, nu cu --geaman-vechi.")
    if VARIANTA_PROGRAM == "e15" and not Path(MODEL_E15).exists():
        raise SystemExit(f"Varianta e15 cere {MODEL_E15}, care lipsește.")
    # sursa cererii, verificată înaintea lacătului și a lui SUMO: o opțiune greșită nu pornește nimic și nu trece pe tăcute pe profil
    redare, pornire_s, banda_f = None, 0, None
    if args.trafic == "profil":
        if args.ora_zilei is not None:
            raise SystemExit("--ora-zilei merge doar cu --trafic zi.")
        print("[geamăn digital] cererea: profilul de referință (--trafic profil)", flush=True)
    else:
        if args.geaman_vechi:
            raise SystemExit("--trafic zi merge doar pe geamănul corectat; cu --geaman-vechi, dați --trafic profil.")
        try:
            redare = incarca()
        except ValueError as e:
            raise SystemExit(f"--trafic zi: {e}; pentru profilul de referință, dați --trafic profil.") from None
        a, b = redare.fereastra
        try:
            if args.ora_zilei is not None:
                minut(args.ora_zilei)
        except ValueError:
            raise SystemExit(f"--ora-zilei {args.ora_zilei}: formatul este HH:MM.") from None
        try:
            pornire_s = secunda_de_pornire(redare.fereastra, args.ora_zilei, _acum())
        except ValueError:
            raise SystemExit(f"--ora-zilei {args.ora_zilei}: în afara ferestrei {_ora(a)}–{_ora(b)} din config/redare_zi.json.") from None
        # banda ferestrei pentru dispecerat (cheia cerere.fereastra): suma intrărilor pe fiecare sfert, cu profilul de referință
        # alături (redarea merge doar pe geamănul corectat, deci cu config/demand_v2.json)
        try:
            banda_f = banda(redare.tabel, redare.fereastra, sum(load_json("demand_v2.json")["profil_referinta"]["intrari_veh_h"].values()))
        except Exception as e:
            raise SystemExit(f"--trafic zi: tabelul zilei nu se poate citi pe fereastră ({type(e).__name__}: {e}); pentru profilul de "
                             "referință, dați --trafic profil.") from None
        print(f"[geamăn digital] cererea: numărătorile camerei din {redare.zi}, fereastra {_ora(a)}–{_ora(b)}, de la "
              f"{pornire_s // 3600:02d}:{pornire_s % 3600 // 60:02d}:{pornire_s % 60:02d}, reluată la capăt", flush=True)
    lacat = ia_lacatul()     # ținut deschis până la ieșire
    if lacat is None:
        print(f"[geamăn digital] alt geamăn rulează deja (blocat: {LIVE / 'geaman.lock'}); ies, ca să nu scrie doi în aceeași stare.", flush=True)
        raise SystemExit(3)

    from romana.common import sumo_binary, sumo_home

    sumo_home()
    import traci  # TraCI clasic: permite și sumo-gui

    cfg = load_json("demand.json" if args.geaman_vechi else "demand_v2.json")
    pools = {"passenger": load_route_pool(cfg), "bicycle": load_route_pool(cfg, "bicycle")}
    from romana.bridge.build_demand import pedestrian_pool

    ped_pool = pedestrian_pool(cfg)
    ref = cfg["profil_referinta"]
    shares = {k: v for k, v in ref["pondere_clase"].items() if v > 0}
    # cu --trafic profil, cheia `cerere` are aceleași cifre în fiecare secundă: se face o singură dată, înaintea buclei
    cerere_profil = (stare_profil({k: float(v) for k, v in ref["intrari_veh_h"].items()}, turning_ratios(cfg, {}),
                                  float(ref.get("pietoni_h", 0)), "--trafic profil") if redare is None else None)
    retea = NET_DIR / cfg.get("retea", "romana.net.xml")
    tipuri = DEMAND_DIR / cfg.get("tipuri_vehicule", "vtypes.add.xml")
    actuated = NET_DIR / ("tls_actuated.add.xml" if args.geaman_vechi else "tls_actuated_v2.add.xml")
    optiuni = [x for k, v in cfg.get("optiuni_sumo", {}).items() for x in (f"--{k}", str(v))]
    traci.start([sumo_binary("sumo-gui" if args.gui else "sumo"), "-n", str(retea),
                 "--additional-files", f"{tipuri},{actuated}",
                 "--no-step-log", "--no-warnings", "--time-to-teleport", "300", "--begin", "0",
                 "--step-length", str(1 / SUBPASI), "--delay", "0", *optiuni,
                 "--gui-settings-file", str(NET_DIR / "view.xml"), "--start", "--quit-on-end"]
                if args.gui else
                [sumo_binary("sumo"), "-n", str(retea),
                 "--additional-files", f"{tipuri},{actuated}",
                 "--no-step-log", "--no-warnings", "--time-to-teleport", "300", "--step-length", str(1 / SUBPASI), *optiuni])
    # pe geamănul corectat, fiecare pieton traversează o singură dată, pe un braț (§ 9.2)
    treceri = cfg.get("pietoni_pe_treceri")
    trasee_treceri: dict[tuple[str, str], list[str]] = {}
    if treceri:
        f_pietoni = cfg.get("factor_extrapolare_pietoni", 1.0)
        brate_treceri = ["dacia_est", *[b for b in treceri if b != "dacia_est"]]
        ponderi_treceri = [1 / f_pietoni] + [(f_pietoni - 1) / f_pietoni / (len(treceri) - 1)] * (len(treceri) - 1)
    for tid in traci.trafficlight.getIDList():
        traci.trafficlight.setProgram(tid, "0")
    if args.gui:   # vederea pornește centrată pe Piața Romană (centrul benzilor controlate de semafor)
        pts = [p for ln in set(traci.trafficlight.getControlledLanes("romana")) for p in traci.lane.getShape(ln)]
        traci.gui.setOffset("View #0", sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))
        traci.gui.setZoom("View #0", 700)

    greens, names = faze_romana(traci)
    ctrl = controler(traci, "romana", greens, names)
    from romana.control.controllers import RLPolicy

    rl = None
    if Path(args.model).exists():
        rl = RLPolicy(Path(args.model))
        rl.reset(traci)
        rl.ctrls = [ctrl]           # aceeași instanță de controler pentru toate modurile
    rl_pranz = rl_lejer = rl_e13 = None   # componentele programului pe cazuri de trafic (Anexa B.2, Anexa B.9)
    if Path(MODEL_PRANZ).exists():
        rl_pranz = RLPolicy(Path(MODEL_PRANZ))
        rl_pranz.reset(traci)
        rl_pranz.ctrls = [ctrl]
    if Path(MODEL_LEJER).exists():
        rl_lejer = RLPolicy(Path(MODEL_LEJER))
        rl_lejer.reset(traci)
        rl_lejer.ctrls = [ctrl]
    if Path(MODEL_E13).exists():
        rl_e13 = RLPolicy(Path(MODEL_E13))
        rl_e13.reset(traci)
        rl_e13.ctrls = [ctrl]
    rl_e15 = None                                  # E15 se încarcă doar când e chiar varianta programului
    if VARIANTA_PROGRAM == "e15":
        rl_e15 = RLPolicy(Path(MODEL_E15))
        rl_e15.reset(traci)
        rl_e15.ctrls = [ctrl]
    from romana.control.controllers import fixed_phase_indices

    plan_cycle = fixed_phase_indices()            # planul fix de referință: N–S, E–V, pietoni
    plan_green = {i: load_json("network.json")["romana_faze"][i]["durata_fixa"] for i in plan_cycle}
    info = json.loads((NET_DIR / ("network_info.json" if args.geaman_vechi else "network_info_v2.json")).read_text(encoding="utf-8"))
    route_ids: dict[tuple, list[str]] = {}
    n_veh, n_ped, t, last_src = 0, 0, 0, ""
    n_fara_ruta = 0                 # vehiculele cerute pentru care setul candidat n-are nicio rută (o-d), sărite
    cmd = None
    canal = Canal(time.time())      # intervențiile „Ce urmează” (canal.py): ce era în interventie.json dinaintea pornirii nu se aplică
    salt = SaltRedare(time.time(), redare is not None and not args.fara_salt)   # saltul la un sfert (salt_redare.py), doar pe ziua redată
    good_cam, good_t = None, 0.0
    hist = []
    LIVE.mkdir(parents=True, exist_ok=True)
    print(f"[geamăn digital] pornit; programul în vigoare: {VARIANTA_PROGRAM}; din dispecerat se poate cere și "
          "comanda manuală (modurile ai / fix / max_pressure sunt retrase, istoric)")
    try:
        while not args.durata or t < args.durata:
            t0 = time.time()
            # camera vie (istoric) se citește doar cu --trafic profil; în redare, cererea vine din tabelul zilei
            cam = read_json(LIVE / "state.json", max_age=60) if redare is None else None
            # fără o comandă din dispecerat, geamănul rulează programul în vigoare (VARIANTA_PROGRAM, „plan_observat”)
            cmd = citeste_comanda(LIVE / "command.json", cmd)
            if cam and cam.get("intrari_veh_h") and cam.get("secunde_interval", 0) >= 60:
                good_cam, good_t = cam, time.time()
            elif good_cam and time.time() - good_t < 1200:
                # primul minut al unui interval nou de 15 min (debite încă nesigure) sau o citire eșuată:
                # păstrăm ultimele debite bune ale camerei în loc să revenim la profilul de referință
                cam = good_cam
            # saltul la un sfert, citit în fiecare secundă înaintea cererii ei: chiar secunda aceasta are sfertul ales (salt_redare.py)
            pornire_s = salt.inainte(citeste_saltul(LIVE / "salt.json"), redare, t, pornire_s, time.time())
            if redare is not None:
                # ziua redată: sfertul ceasului redării; la sfert lipsă ori la o greșeală, profilul, spus în cerere_st
                rates, ratios, shares, ped_rate, debit, src, cerere_st = cererea_secundei(redare, t, pornire_s, banda_f, ref, cfg)
            elif cam and cam.get("intrari_veh_h") and (cam is good_cam):
                rates = {k: float(v) for k, v in cam["intrari_veh_h"].items()}
                obs_turns = cam.get("total_viraje", {})
                ped_rate = sum(cam.get("pietoni_h", {}).values()) * cfg.get("factor_extrapolare_pietoni", 1.0) * cfg.get("factor_pietoni_masurati", 1.0)
                # debitul prin piață ca în scenarii (§ 5.1): media dintre intrările (subnumărate) și ieșirile
                # (supranumărate) măsurate; pe el se aleg benzile programului pe tipuri de trafic
                debit = (sum(rates.values()) + sum(float(v) for v in cam.get("iesiri_veh_h", {}).values())) / 2
                src = "camera live"
                cerere_st = None
            else:
                rates = {k: float(v) for k, v in ref["intrari_veh_h"].items()}
                debit = sum(rates.values())
                obs_turns = {}
                ped_rate = float(ref.get("pietoni_h", 0))
                src = "profil de referință (camera indisponibilă)"
                cerere_st = cerere_profil
            if src != last_src:
                print(f"[geamăn digital] sursa cererii: {src}")
                last_src = src
            if redare is None:          # în redare, virajele vin din tabelul zilei
                ratios = turning_ratios(cfg, obs_turns)
            # --- injectare vehicule (Poisson), pe tipuri după ponderile claselor (ale sfertului redat ori ale profilului) ---
            for o, lam in rates.items():
                if o not in ratios or random.random() >= lam / 3600.0:
                    continue
                d = random.choices(list(ratios[o]), weights=list(ratios[o].values()))[0]
                vt = random.choices(list(shares), weights=list(shares.values()))[0]
                vclass = "bicycle" if vt == "bicycle" else "passenger"
                routes = pools[vclass].get((o, d))
                if not routes:
                    n_fara_ruta += 1
                    continue
                key = (vclass, o, d)
                if key not in route_ids:
                    route_ids[key] = []
                    for k, edges in enumerate(routes[:20]):
                        rid = f"r_{vclass}_{o}_{d}_{k}"
                        traci.route.add(rid, edges)
                        route_ids[key].append(rid)
                traci.vehicle.add(f"live_{n_veh}", random.choice(route_ids[key]), typeID=vt, departLane="best")
                n_veh += 1
            # --- injectare pietoni (Poisson) pe traseele care trec prin piață ---
            if ped_pool and random.random() < ped_rate / 3600.0:
                if treceri:
                    de_la, pana_la = treceri[random.choices(brate_treceri, ponderi_treceri)[0]]
                    if random.random() < 0.5:
                        de_la, pana_la = pana_la, de_la
                    if (de_la, pana_la) not in trasee_treceri:
                        trasee_treceri[(de_la, pana_la)] = list(traci.simulation.findIntermodalRoute(de_la, pana_la)[0].edges)
                    edges = trasee_treceri[(de_la, pana_la)]
                else:
                    edges = random.choice(ped_pool).split()
                pid = f"pieton_live_{n_ped}"
                try:
                    traci.person.add(pid, edges[0], 0.0, typeID="pieton")
                    traci.person.appendWalkingStage(pid, edges, traci.lane.getLength(f"{edges[-1]}_0") / 2)
                    n_ped += 1
                except traci.exceptions.TraCIException as e:   # traseu invalid: se sare peste
                    print(f"[geamăn digital] pieton omis: {e}")
                    if pid in traci.person.getIDList():
                        traci.person.remove(pid)
                    n_ped += 1
            # --- control semafor ---
            mode = cmd.get("mod", "ai")
            sub = None
            if mode == "program":
                # programul în vigoare (VARIANTA_PROGRAM); cazurile de trafic după debit (Anexa B.9) țin doar de variantele retrase
                tot = debit
                if VARIANTA_PROGRAM == "realist":
                    # participanți reali, indisciplinați (Anexa B.4): agentul oficial la trafic lejer, E3 la mediu și intens
                    sub = (("ai" if rl is not None else "fix") if tot < PRAG_LEJER else
                           "ai_pranz" if rl_pranz is not None else "fix")
                elif VARIANTA_PROGRAM == "e13":
                    sub = "ai_e13" if rl_e13 is not None else ("ai" if rl is not None else "fix")
                elif VARIANTA_PROGRAM == "plan_scurt":
                    sub = "plan_scurt"
                elif VARIANTA_PROGRAM in ("plan_observat", "plan_60_40", "plan_45_30"):
                    sub = VARIANTA_PROGRAM
                elif VARIANTA_PROGRAM == "e15":
                    sub = "ai_e15"
                elif VARIANTA_PROGRAM == "tod_debit":
                    sub = "plan_mediu" if tot <= PRAG_GREU else "plan_scurt"
                else:   # "marginea_sus" (alt nume oprește geamănul la pornire): participanți disciplinați, cererea = media intrări/ieșiri (Anexa B.2)
                    sub = (("ai_lejer" if rl_lejer is not None else "ai" if rl is not None else "fix") if tot < PRAG_LEJER else
                           ("ai_pranz" if rl_pranz is not None else "fix") if tot < PRAG_GREU else "plan_lung")
            efectiv = sub or mode
            if hasattr(ctrl, "via_scurta"):       # controlerul e comun tuturor modurilor: doar un agent pe două etape trece singur prin etapa scurtă
                agent = {"ai": rl, "ai_pranz": rl_pranz, "ai_lejer": rl_lejer, "ai_e13": rl_e13, "ai_e15": rl_e15}.get(efectiv)
                ctrl.via_scurta = agent is not None and agent.romana_phases == [0, 1]
            durate_plan = None
            if efectiv in PLANURI_FIXE or efectiv == "fix":
                # planurile fixe se urmăresc în fiecare secundă, ca duratele să nu se rotunjească în sus (o verificare la 5 s ar fi făcut din 12 s, 15 s).
                # Pe geamănul corectat, programul pietonilor lungește planul de referință: 36 s devin 41 s pe Magheru–Catargiu, 12 s devin 16 s la pietoni, iar ciclul are 100 s (tests/test_urmeaza.py)
                durate_plan = PLANURI_FIXE.get(efectiv) or tuple(plan_green[i] for i in plan_cycle)
            # intervențiile „Ce urmează”: citite în fiecare secundă, judecate după comandă; în afara „Planului observat” sunt respinse (canal.py)
            amanat_s, devreme = canal.inainte(citeste_interventie(LIVE / "interventie.json"), ctrl, durate_plan, plan_cycle, mode, sub, t, time.time())
            if durate_plan is not None:
                pas_plan(ctrl, durate_plan, plan_cycle, amanat_s, devreme)
                canal.dupa_decizie(ctrl)
            elif t % CADENTA_S == 0:
                if efectiv == "ai" and rl is not None:
                    rl.act(traci, t)
                elif efectiv == "ai_pranz":
                    rl_pranz.act(traci, t)
                elif efectiv == "ai_lejer":
                    rl_lejer.act(traci, t)
                elif efectiv == "ai_e13":
                    rl_e13.act(traci, t)
                elif efectiv == "ai_e15":
                    rl_e15.act(traci, t)
                elif efectiv == "max_pressure" and ctrl.can_switch():
                    p = ctrl.phase_pressure()              # doar fazele planului real (vezi MaxPressure)
                    ctrl.request(max(plan_cycle, key=lambda i: p[i]))
                elif efectiv == "manual":
                    # după verdele maxim, controlerul trece la faza cu numărul următor; din faza de pietoni, aceea ar fi o fază „fără dozare” (§ 6.3)
                    faza = int(cmd.get("faza", ctrl.current))
                    if not 0 <= faza < ctrl.n:         # o comandă în afara listei nu oprește simularea și nu lasă semaforul pe etapa scurtă, cu toate brațele pe roșu
                        faza = 0
                    ctrl.request(plan_cycle[0] if faza == plan_cycle[-1] == ctrl.current and ctrl.green_time >= ctrl.max_green else faza)
            # o secundă de simulare în SUBPASI pași mici, întinși pe secunda reală: mișcarea apare fluentă,
            # iar controlerul (verde minim, galben, roșu de degajare) rămâne pe secunde întregi
            for k in range(SUBPASI):
                traci.simulationStep()
                if args.viteza > 0:
                    time.sleep(max(0.0, t0 + (k + 1) / (SUBPASI * args.viteza) - time.time()))
            ctrl.tick()
            t += 1
            # --- stare pentru dashboard ---
            if True:
                arms_q, seen = defaultdict(int), set()
                for i, ln in enumerate(traci.trafficlight.getControlledLanes("romana")):
                    g = info["link_group"][i] or ""
                    if g.startswith("intrare_") and ln not in seen:   # o bandă controlează mai multe legături
                        seen.add(ln)
                        arms_q[g[len("intrare_"):]] += traci.lane.getLastStepHaltingNumber(ln)
                arms_q["pietoni"] = sum(ctrl.ped_waiting())
                q_tot = sum(traci.lane.getLastStepHaltingNumber(ln) for ln in ctrl.in_lanes)
                hist, ist_trimis = istoric_coada(hist, t, q_tot)   # ultimul punct trimis e cel de acum, la t
                state = {"timestamp": time.time(), "timp_sim": t, "mod": mode, "mod_program": sub, "sursa": src,
                         "faza": ctrl.faza_afisata() if hasattr(ctrl, "faza_afisata") else ctrl.current, "faza_nume": ctrl.nume_scurta if getattr(ctrl, "scurta", False) else ctrl.names[ctrl.current], "etapa": ctrl.stage,
                         **stare_pasi(ctrl, t, cmd),       # pas, faza_tinta, pana_la_faza_s și celelalte (pasi.py), plus comanda_citita_ts
                         "urmeaza": canal.stare(stare_urmeaza(ctrl, durate_plan, plan_cycle, *canal.interventii()), ctrl, t, time.time()),     # anunțul „Ce urmează”, cu ecoul intervențiilor (canal.py)
                         "varsta_debite_s": round(time.time() - good_t) if good_cam else None,
                         "verde_s": ctrl.green_time, "faze": [*ctrl.names, *([ctrl.nume_scurta] if hasattr(ctrl, "nume_scurta") else [])], "model_ai": bool(rl), "pietoni_verde": ctrl.pietoni_verde() if hasattr(ctrl, "pietoni_verde") else ctrl.current == 2,
                         "coada_brate": dict(arms_q), "coada_total": q_tot,
                         "vehicule_in_retea": traci.vehicle.getIDCount(), "vehicule_injectate": n_veh,
                         "pietoni_in_retea": traci.person.getIDCount(), "pietoni_injectati": n_ped,
                         "debite_folosite": rates, "debit_echilibrat_veh_h": round(debit), "pietoni_h_folositi": round(ped_rate),
                         "cerere": cerere_st, "vehicule_fara_ruta": n_fara_ruta,     # cererea secundei de dinainte (cerere_zi.py), pentru „Detalii”
                         "salt": salt.stare(t),       # dacă se primește saltul la un sfert și ecoul ultimului (salt_redare.py)
                         "istoric_coada": ist_trimis}
                scrie_stare(LIVE, state)       # cu reîncercări, cât serverul citește fișierul; nu aruncă
    except (KeyboardInterrupt, traci.exceptions.FatalTraCIError):
        pass
    finally:
        try:
            traci.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
