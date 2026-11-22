"""Cererea estimată a unei zile numărate de cameră, pe sferturi de oră, pentru geamănul dispeceratului (`live_twin --trafic zi`).

Tabelul zilei (docs/rezultate/cerere_zi_AAAA-LL-ZZ.json) se face din numărătorile publicate ale măsurii noi
(data/counts_cor/numaratori_AAAA-LL-ZZ.csv), cu aceeași estimare ca scenariile (`od_estimation.estimate`, cu
config/demand_v2.json): pe fiecare din cele 96 de sferturi, intrările pe brațe (cu factorii de corecție), matricea
origine–destinație, ponderile claselor și pietonii (factorii lor puși o singură dată, în estimare). Un sfert e lipsă,
cu motivul spus, dacă e atins de o excludere din config/redare_zi.json (de exemplu oprirea anunțată a colectării, din
fișa senzorului) ori din config/excluderi_cor.json, dacă nu apare în numărători, dacă intervalul lui din numărători e mai
scurt de 14,5 min ori dacă vine imediat după un astfel de sfert (repornirea: `recount` îi dă durata întreagă, deși are
date parțiale), regula lui `lant_zilnic.goluri_grila`. Tabelul e cererea estimată din numărători, nu traficul pieței;
simularea nu e validată față de cameră. Valorile alese, nu măsurate, sunt numite în cheia `metoda.ipoteze`.

Geamănul citește la pornire config/redare_zi.json și tabelul (`incarca`), iar în fiecare secundă ia sfertul ceasului
redării (`ceas_redarii`, `cerere_sfert`): ceasul pornește la ora calculatorului, dacă ea cade în fereastră (altfel la
începutul ei; `--ora-zilei` îl fixează), merge cu secundele simulate și, la capătul ferestrei, se reia de la început.
Modulul nu importă pandas decât la construirea tabelului, ca geamănul să nu-l încarce.

Rulare:  python -m romana.bridge.cerere_zi             (scrie tabelul zilei din config/redare_zi.json)
         python -m romana.bridge.cerere_zi --verifica  (îl reface și îl compară cu cel publicat; codul 1 la diferență)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

from romana.common import CONFIG_DIR, COUNTS_COR_DIR, ROOT, load_json

CALE_CONFIG = CONFIG_DIR / "redare_zi.json"
REZULTATE_DIR = ROOT / "docs" / "rezultate"
SFERT_S = 900
DURATA_MIN_S = 870                       # sub ea (14,5 min, lant_zilnic.SFERT_INTREG_MIN), sfertul e întrerupt, deci lipsă
SFERTURI_PE_ZI = 96
# cele șase brațe ale pieței, în ordinea din config/demand_v2.json (destinațiile matricei)
DESTINATII = ("magheru", "catargiu", "dacia_est", "dacia_vest", "mendeleev", "caderea_bastiliei")
CHEI_RANDURI = ["inceput", "sfarsit", "tip", "origine", "destinatie", "vehicul"]

DESCRIERE = ("Cererea zilei de {zi_ro} pe sferturi de oră, estimată din numărătorile publicate ale camerei (măsura nouă) cu "
             "od_estimation.estimate și config/demand_v2.json. O folosește geamănul dispeceratului (live_twin --trafic zi). "
             "E cererea estimată, nu traficul pieței; simularea nu e validată față de cameră.")
METODA = {
    "estimare": "od_estimation.estimate, pe sferturi de 15 min (echilibrare doar_intrari; factorii de corecție ai brațelor, "
                "zi/întuneric; viraje_numarate; cote_fixe); ponderile claselor, din intrările numărate, fără factori",
    "pietoni": "pietoni_h din estimare: numărul detectorului × factor_extrapolare_pietoni × factor_pietoni_masurati "
               "(o singură dată)",
    "fond": "fără traficul de fond (fond_fractiune nu se aplică), ca geamănul pe profil",
    "incetinite": "nefiltrate: jurnalul de traiectorii al zilei nu e publicat",
    "ipoteze": "Alese, nu măsurate: factor_extrapolare_pietoni (3,27) și factor_pietoni_masurati (0,25), deci pietoni_h numără "
               "agenți ai simulării, nu persoane; virajul Magheru → Căderea Bastiliei (× 1,94, TU-79); rândul Dacia est, afară "
               "de cota spre Lascăr Catargiu; distribuția a priori a destinațiilor (prior_destinatii, pondere_prior). Virajul "
               "Magheru → inel e în cerere sub cel din cameră, cel mai mult duminica.",
}
# banda înălțimii Soarelui pe care clipurile de referință ale factorilor n-o acoperă (od_estimation.py, lângă PRAG_INTUNERIC_GRADE)
SOARE_NEACOPERIT = (-7.4, 1.9)

_ORA = re.compile(r"^(\d\d):(\d\d)$")
_INTERVAL = re.compile(r"^(\d\d:\d\d)-(\d\d:\d\d)$")


class Redare(NamedTuple):
    """Ce citește geamănul la pornire: ziua, fereastra (secunde ale zilei; capătul nu intră) și tabelul zilei."""
    zi: str                              # "2026-11-08"
    fereastra: tuple[int, int]           # (început, capăt) în secunde ale zilei: (25200, 34200)
    tabel: dict                          # docs/rezultate/cerere_zi_….json


def minut(text: str) -> int:
    """„HH:MM” → minutul zilei; „24:00” = 1440. ValueError la alt format ori în afara 00:00–24:00."""
    m = _ORA.match(text) if isinstance(text, str) else None
    if not m:
        raise ValueError(f"ora {text!r}: formatul este HH:MM")
    h, mm = int(m.group(1)), int(m.group(2))
    if mm >= 60 or h > 24 or (h == 24 and mm):
        raise ValueError(f"ora {text!r}: în afara intervalului 00:00–24:00")
    return h * 60 + mm


def _hhmm(secunda: int) -> str:
    """Secunda zilei → „HH:MM” (86 400 → „24:00”)."""
    secunda = int(secunda)
    return f"{secunda // 3600:02d}:{secunda % 3600 // 60:02d}"


def _hhmmss(secunda: int) -> str:
    secunda = int(secunda)
    return f"{secunda // 3600:02d}:{secunda % 3600 // 60:02d}:{secunda % 60:02d}"


def amprenta(cale: Path) -> str:
    """Amprenta unui fișier de text, ca `scenarii_zi.amprenta_cerere`: nu depinde de terminațiile de rând (CRLF ori LF)."""
    return hashlib.sha256(Path(cale).read_text(encoding="utf-8").encode()).hexdigest()[:16]


def _cale_in_depozit(cale: Path) -> str:
    try:
        return Path(cale).resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return Path(cale).as_posix()


def sferturi_excluse(excluderi: dict[str, str]) -> dict[int, str]:
    """Excluderile „HH:MM-HH:MM” (pe grila de 15 min; capătul din dreapta nu intră) → {minutul de început al sfertului: motivul}."""
    out = {}
    for interval, motiv in (excluderi or {}).items():
        m = _INTERVAL.match(interval)
        if not m:
            raise ValueError(f"excluderea {interval!r}: formatul este HH:MM-HH:MM")
        a, b = minut(m.group(1)), minut(m.group(2))
        if a % 15 or b % 15 or b <= a:
            raise ValueError(f"excluderea {interval!r}: capetele trebuie să fie pe grila de 15 min, cu începutul înaintea sfârșitului")
        if not isinstance(motiv, str) or not motiv.strip():
            raise ValueError(f"excluderea {interval!r}: lipsește motivul")
        for k in range(a, b, 15):
            out[k] = motiv
    return out


def construieste(zi: str, cfg: dict, excluderi: dict[str, str]) -> dict:
    """Tabelul zilei, din data/counts_cor/numaratori_<zi>.csv, cu `od_estimation.estimate(df, cfg)` (pandas se importă aici).
    Ora dublată ori rândurile dublate opresc construirea (SystemExit), ca `build_demand.fara_ora_dublata`."""
    import pandas as pd

    from romana.bridge.od_estimation import estimate

    cale = COUNTS_COR_DIR / f"numaratori_{zi}.csv"
    if not cale.exists():
        raise SystemExit(f"cerere_zi: lipsesc numărătorile {_cale_in_depozit(cale)}")
    df = pd.read_csv(cale, parse_dates=["inceput", "sfarsit"])
    if (df["sfarsit"] <= df["inceput"]).any() or df.duplicated(CHEI_RANDURI).any():
        raise SystemExit(f"cerere_zi: {cale.name}: ora dublată de la schimbarea orei ori rânduri dublate; tabelul nu se face")
    if (df["inceput"].dt.normalize() != pd.Timestamp(zi)).any():
        raise SystemExit(f"cerere_zi: {cale.name}: rânduri din altă zi decât {zi}")
    if (df["inceput"] != df["inceput"].dt.floor("15min")).any() or df.groupby("inceput")["sfarsit"].nunique().max() > 1:
        raise SystemExit(f"cerere_zi: {cale.name}: intervalele nu sunt pe grila de 15 min")
    arme = list(cfg["brate"])
    origini = [a for a in arme if cfg["brate"][a]["intrare"]]
    if tuple(arme) != DESTINATII:
        raise SystemExit(f"cerere_zi: brațele din cerere ({', '.join(arme)}) nu sunt cele ale pieței")
    # excluderile zilei din config/excluderi_cor.json (ale măsurii noi, citite și de scenarii) se adaugă celor date
    from romana.bridge import scenarii_zi
    excluderi = {**{x: f"excludere a măsurii noi pentru {zi} (config/excluderi_cor.json)" for x in scenarii_zi.excluderi_cor(zi)},
                 **(excluderi or {})}
    excluse = sferturi_excluse(excluderi)
    estimate_pe_sfert = {}
    for rec in estimate(df, cfg):
        if rec["origini"] != origini or rec["destinatii"] != arme:
            raise SystemExit("cerere_zi: estimarea a întors alte brațe decât cererea")
        t = pd.Timestamp(rec["inceput"])
        estimate_pe_sfert[t.hour * 60 + t.minute] = rec
    # un sfert e întrerupt dacă lipsește din numărători ori dacă intervalul lui e mai scurt de DURATA_MIN_S; primul sfert de după
    # unul întrerupt e și el lipsă (repornirea are date parțiale, deși are durata întreagă în numărători)
    intrerupt = [estimate_pe_sfert.get(15 * k) is None or estimate_pe_sfert[15 * k]["durata_s"] < DURATA_MIN_S
                 for k in range(SFERTURI_PE_ZI)]
    from romana.bridge.od_estimation import inaltime_soare
    extrapolate = []
    sferturi = []
    for k in range(SFERTURI_PE_ZI):
        m0 = 15 * k
        rec = estimate_pe_sfert.get(m0)
        s = {"inceput": _hhmm(m0 * 60), "sfarsit": _hhmm((m0 + 15) * 60)}
        if rec is not None:
            s["durata_s"] = int(rec["durata_s"])
        if m0 in excluse:
            motiv = excluse[m0]
        elif rec is None:
            motiv = "fără numărători"
        elif rec["durata_s"] < DURATA_MIN_S:
            motiv = f"interval scurt în numărători: {int(rec['durata_s'])} s din {SFERT_S}"
        elif k > 0 and intrerupt[k - 1]:
            motiv = "primul sfert după o întrerupere (repornirea are date parțiale)"
        else:
            motiv = None
        if motiv is None:
            s["intrari_veh_h"] = {o: float(v) for o, v in rec["intrari_veh_h"].items()}
            s["od_veh_h"] = [[float(v) for v in rand] for rand in rec["od_veh_h"]]
            s["pondere_clase"] = {c: float(v) for c, v in rec["pondere_clase"].items()}
            s["pietoni_h"] = float(rec["pietoni_h"])
            if SOARE_NEACOPERIT[0] < inaltime_soare(pd.Timestamp(rec["inceput"]).to_pydatetime()) < SOARE_NEACOPERIT[1]:
                extrapolate.append(s["inceput"])
        s["lipsa"] = motiv
        sferturi.append(s)
    metoda = {**METODA, "factori_extrapolati": (
        "Sferturile cu Soarele între −7,4° și +1,9° la început, bandă pe care clipurile de referință n-o acoperă, deci cu factorii "
        f"brațelor extrapolați: {', '.join(extrapolate) or 'niciunul'}")}
    a, l, z = zi.split("-")
    return {
        "_descriere": DESCRIERE.format(zi_ro=f"{int(z)}.{int(l)}.{a}"),
        "zi": zi,
        "numaratori": _cale_in_depozit(cale),
        "numaratori_sha256": amprenta(cale),
        "cerere": "config/demand_v2.json",
        "cerere_sha256": amprenta(CONFIG_DIR / "demand_v2.json"),
        "metoda": metoda,
        "origini": origini,
        "destinatii": arme,
        "excluderi": dict(excluderi),
        "sferturi": sferturi,
    }


def incarca(cale: Path | None = None) -> Redare:
    """Citește config/redare_zi.json (ori `cale`) și tabelul zilei. ValueError cu motivul, dacă lipsesc ori nu se pot citi,
    dacă zilele diferă, dacă fereastra nu e pe grila de 15 min ori începutul nu e înaintea capătului, dacă tabelul n-are
    96 de sferturi."""
    cale = Path(cale) if cale is not None else CALE_CONFIG
    try:
        cfg = json.loads(cale.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ValueError(f"lipsește {_cale_in_depozit(cale)}") from None
    except (OSError, json.JSONDecodeError) as e:
        raise ValueError(f"{_cale_in_depozit(cale)} nu se poate citi ({e})") from None
    try:
        zi = cfg["zi"]
        a = minut(cfg["fereastra"]["inceput"]) * 60
        b = minut(cfg["fereastra"]["sfarsit"]) * 60
        cale_tabel = ROOT / cfg["tabel"]
    except (KeyError, TypeError) as e:
        raise ValueError(f"{_cale_in_depozit(cale)}: lipsește cheia {e}") from None
    if a % SFERT_S or b % SFERT_S:
        raise ValueError(f"{_cale_in_depozit(cale)}: fereastra nu e pe grila de 15 min")
    if a >= b:
        raise ValueError(f"{_cale_in_depozit(cale)}: începutul ferestrei nu e înaintea capătului")
    try:
        tabel = json.loads(cale_tabel.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ValueError(f"lipsește tabelul {_cale_in_depozit(cale_tabel)}") from None
    except (OSError, json.JSONDecodeError) as e:
        raise ValueError(f"tabelul {_cale_in_depozit(cale_tabel)} nu se poate citi ({e})") from None
    if not isinstance(tabel, dict) or tabel.get("zi") != zi:
        raise ValueError(f"tabelul {_cale_in_depozit(cale_tabel)} e al altei zile decât {zi}")
    if not isinstance(tabel.get("sferturi"), list) or len(tabel["sferturi"]) != SFERTURI_PE_ZI:
        raise ValueError(f"tabelul {_cale_in_depozit(cale_tabel)} nu are {SFERTURI_PE_ZI} de sferturi")
    return Redare(zi, (a, b), tabel)


def _sfertul(tabel: dict, k: int) -> dict:
    """Sfertul k (0–95) al tabelului, căutat după început, nu doar după poziție."""
    inceput = _hhmm(k * SFERT_S)
    sferturi = tabel["sferturi"]
    if k < len(sferturi) and sferturi[k].get("inceput") == inceput:
        return sferturi[k]
    for s in sferturi:
        if s.get("inceput") == inceput:
            return s
    raise KeyError(f"sfertul {inceput} lipsește din tabel")


def cerere_sfert(tabel: dict, minut: float) -> dict | None:
    """Cererea sfertului în care cade minutul zilei (float; 494,983 = 08:14:59 → „08:00”, 495 → „08:15”; 1440 → „00:00”,
    mod 1440). ValueError sub 0; None dacă sfertul e lipsă. Virajele sunt rândurile matricei împărțite la suma lor (o origine
    cu suma 0 lipsește), ieșirile sunt sumele pe coloane ale matricei (la 0,1), ponderile claselor sunt fără zerouri, iar
    pietonii sunt cei din tabel, fără niciun factor în plus."""
    if minut < 0:
        raise ValueError(f"minutul {minut}: sub 0")
    k = int(minut // 15) % SFERTURI_PE_ZI
    s = _sfertul(tabel, k)
    if s.get("lipsa"):
        return None
    origini, destinatii = tabel["origini"], tabel["destinatii"]
    od = s["od_veh_h"]
    viraje = {}
    for o, rand in zip(origini, od):
        z = sum(rand)
        if z > 0:
            viraje[o] = {d: v / z for d, v in zip(destinatii, rand)}
    iesiri = {d: round(sum(rand[j] for rand in od), 1) for j, d in enumerate(destinatii)}
    return {"inceput": s["inceput"], "sfarsit": s["sfarsit"],
            "intrari_veh_h": dict(s["intrari_veh_h"]),
            "viraje": viraje,
            "iesiri_veh_h": iesiri,
            "pondere_clase": {c: p for c, p in s["pondere_clase"].items() if p > 0},
            "pietoni_h": s["pietoni_h"]}


def ceas_redarii(t: int, pornire_s: int, fereastra: tuple[int, int]) -> int:
    """Secunda zilei redate la secunda simulată t: a + ((pornire_s − a) + t) mod (b − a); la capătul ferestrei, reluarea."""
    a, b = fereastra
    if b <= a:
        raise ValueError(f"fereastra {fereastra}: începutul nu e înaintea capătului")
    return int(a + ((int(pornire_s) - a) + int(t)) % (b - a))


def secunda_de_pornire(fereastra: tuple[int, int], ora_zilei: str | None, acum: datetime) -> int:
    """Secunda zilei de la care pornește redarea: `ora_zilei` („HH:MM”), dacă e dată (ValueError dacă nu e în [a, b));
    altfel ora lui `acum`, dacă e în [a, b); altfel începutul ferestrei."""
    a, b = fereastra
    if ora_zilei is not None:
        s = minut(ora_zilei) * 60
        if not a <= s < b:
            raise ValueError(f"ora {ora_zilei} e în afara ferestrei {_hhmm(a)}–{_hhmm(b)}")
        return s
    s = acum.hour * 3600 + acum.minute * 60 + acum.second
    return s if a <= s < b else a


def iesiri_din_viraje(intrari: dict[str, float], viraje: dict[str, dict[str, float]]) -> dict[str, float]:
    """Ieșirile (veh/h) din intrări și proporțiile de viraj: Σ_o intrari[o] · viraje[o][d], pe cele 6 destinații (și cu
    destinațiile fără nimic: 0)."""
    out = {d: 0.0 for d in DESTINATII}
    for o, lam in intrari.items():
        for d, p in (viraje.get(o) or {}).items():
            out[d] = out.get(d, 0.0) + float(lam) * p
    return out


def banda(tabel: dict, fereastra: tuple[int, int], profil_veh_h: float) -> dict:
    """Cheia `cerere.fereastra` a stării: capetele ferestrei, profilul de referință și, pe fiecare sfert al ferestrei, suma
    intrărilor (veh/h, rotunjită; None la sfert lipsă)."""
    a, b = fereastra
    sferturi = []
    for sec in range(a, b, SFERT_S):
        s = _sfertul(tabel, sec // SFERT_S % SFERTURI_PE_ZI)
        sferturi.append({"inceput": s["inceput"],
                         "veh_h": None if s.get("lipsa") else round(sum(s["intrari_veh_h"].values()))})
    return {"inceput": _hhmm(a), "sfarsit": _hhmm(b), "profil_veh_h": round(profil_veh_h), "sferturi": sferturi}


def stare_zi(redare: Redare, sfert: dict, secunda: int, banda_f: dict) -> dict:
    """Cheia `cerere` a stării geamănului, pe ziua redată: sfertul (`cerere_sfert`), ora redării și banda ferestrei."""
    return {"sursa": "zi", "motiv": None, "zi": redare.zi,
            "inceput": sfert["inceput"], "sfarsit": sfert["sfarsit"], "ora": _hhmmss(secunda),
            "intrari": {o: round(v) for o, v in sfert["intrari_veh_h"].items()},
            "iesiri": {d: round(v) for d, v in sfert["iesiri_veh_h"].items()},
            "pietoni_h": round(sfert["pietoni_h"]),
            "fereastra": banda_f}


def stare_profil(intrari: dict, viraje: dict, pietoni_h: float, motiv: str,
                 redare: Redare | None = None, secunda: int | None = None, banda_f: dict | None = None) -> dict:
    """Cheia `cerere` a stării, pe profilul de referință. Cu `redare` (un sfert lipsă ori o eroare la cererea zilei): ziua,
    sfertul și ora redării, plus banda ferestrei; cu `--trafic profil`: acestea sunt None."""
    if redare is not None and secunda is not None:
        q = int(secunda) // SFERT_S * SFERT_S
        zi, inceput, sfarsit, ora = redare.zi, _hhmm(q), _hhmm(q + SFERT_S), _hhmmss(secunda)
    else:
        zi = redare.zi if redare is not None else None
        inceput = sfarsit = ora = None
    return {"sursa": "profil", "motiv": motiv, "zi": zi,
            "inceput": inceput, "sfarsit": sfarsit, "ora": ora,
            "intrari": {o: round(float(v)) for o, v in intrari.items()},
            "iesiri": {d: round(v) for d, v in iesiri_din_viraje(intrari, viraje).items()},
            "pietoni_h": round(float(pietoni_h)),
            "fereastra": banda_f if redare is not None else None}


def _text_tabel(tabel: dict) -> str:
    return json.dumps(tabel, ensure_ascii=False, indent=1) + "\n"


def _diferente(nou: dict, vechi: dict) -> list[str]:
    out = [f"cheia {k}" for k in sorted(set(nou) | set(vechi)) if k != "sferturi" and nou.get(k) != vechi.get(k)]
    sn, sv = nou.get("sferturi") or [], vechi.get("sferturi") or []
    if len(sn) != len(sv):
        out.append(f"{len(sn)} de sferturi față de {len(sv)}")
    out += [f"sfertul {a.get('inceput')}" for a, b in zip(sn, sv) if a != b]
    return out


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--zi", default=None, help="AAAA-LL-ZZ (implicit: ziua din config/redare_zi.json)")
    ap.add_argument("--verifica", action="store_true",
                    help="reface tabelul și îl compară cu cel publicat (codul 1 la diferență), fără să scrie")
    args = ap.parse_args(argv)
    conf = json.loads(CALE_CONFIG.read_text(encoding="utf-8"))
    zi = args.zi or conf["zi"]
    if zi == conf["zi"]:
        cale, excluderi = ROOT / conf["tabel"], conf.get("excluderi", {})
    else:
        cale, excluderi = REZULTATE_DIR / f"cerere_zi_{zi}.json", {}
    tabel = construieste(zi, load_json("demand_v2.json"), excluderi)
    lipsa = [f"{s['inceput']} ({s['lipsa']})" for s in tabel["sferturi"] if s["lipsa"]]
    if args.verifica:
        if not cale.exists():
            print(f"[cerere_zi] lipsește tabelul publicat {_cale_in_depozit(cale)}")
            raise SystemExit(1)
        dif = _diferente(tabel, json.loads(cale.read_text(encoding="utf-8")))
        if dif:
            print(f"[cerere_zi] {_cale_in_depozit(cale)} diferă de tabelul refăcut: {', '.join(dif)}")
            raise SystemExit(1)
        print(f"[cerere_zi] {_cale_in_depozit(cale)} e același cu tabelul refăcut ({len(tabel['sferturi'])} de sferturi; "
              f"lipsă: {', '.join(lipsa) or 'niciunul'})")
        return
    cale.parent.mkdir(parents=True, exist_ok=True)
    with open(cale, "w", encoding="utf-8", newline="\n") as f:
        f.write(_text_tabel(tabel))
    print(f"[cerere_zi] scris {_cale_in_depozit(cale)}: {len(tabel['sferturi'])} de sferturi; lipsă: {', '.join(lipsa) or 'niciunul'}")


if __name__ == "__main__":
    main()
