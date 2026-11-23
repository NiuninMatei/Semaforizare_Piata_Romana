"""Dispeceratul: serverul web local (Flask).

Servește pagina dispeceratului, care arată în timp real starea semaforului din geamănul digital SUMO, cozile, ce urmează și
istoricul cozilor, cu sursa traficului din setul de date închis (config/set_date.json). Primește comenzile ecranului,
„Planul observat” (modul `program`) și comanda manuală (trecerile de la un mod la altul și fazele cu risc se confirmă întâi
în pagină), intervențiile (amână, schimbă) și saltul la un sfert al ferestrei redate (din „Detalii”). Modurile `ai`, `fix`
și `max_pressure` le primește încă, fiindcă le trimit paginile istorice static/m1 și static/m2.

Rulare:  python -m romana.dashboard.server     → http://localhost:8050
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path

from flask import Flask, jsonify, request, send_file

from romana.common import CONFIG_DIR, OUTPUT_DIR
from romana.dashboard import senzor

LIVE = OUTPUT_DIR / "live"
# ce citește /api/senzor, pe lângă LIVE; variabile ale modulului, ca testele să le poată înlocui
LOGURI, NUMARATORI, LANTURI, FISE = senzor.LOGURI, senzor.NUMARATORI, senzor.LANTURI, senzor.FISE
STATIC = Path(__file__).parent / "static"
app = Flask(__name__, static_folder=str(STATIC), static_url_path="/static")
MODES = {"ai", "fix", "max_pressure", "manual", "program"}
SET_DATE_CHEI = ("sursa_trafic", "ultima_zi", "colectare_incheiata")      # doar acestea pleacă spre pagină; „nota” rămâne în fișier
PORT = 8050      # portul serverului (`main` îl ia din --port): un `Origin` de alt loc ori de alt port e refuzat (403)


def _set_date(cale: Path = CONFIG_DIR / "set_date.json") -> dict | None:
    """Setul de date închis (config/set_date.json), citit o singură dată, la pornirea serverului: doar câmpurile din SET_DATE_CHEI,
    texte de cel mult 120 de caractere. None dacă fișierul lipsește, nu se poate citi ori nu are niciun câmp bun."""
    try:
        d = json.loads(cale.read_bytes())    # din octeți, ca la _read: UTF-8, cu ori fără BOM, și UTF-16
    except (OSError, ValueError):
        return None
    if not isinstance(d, dict):
        return None
    out = {k: d[k] for k in SET_DATE_CHEI if isinstance(d.get(k), str) and 0 < len(d[k]) <= 120}
    return out or None


SET_DATE = _set_date()


CITIRE_INCERCARI, CITIRE_PAUZA_S = 3, 0.01
TINUTE = ("sim_state.json",)      # starea simulării: după o citire lovită se dă ultima citire bună, dacă e destul de nouă
TINUTA_MAX_S = 2.0
_ultima_buna: dict[Path, tuple[dict, float, float]] = {}     # calea → (obiectul, mtime-ul fișierului, clipa citirii)
_citeste_octeti = Path.read_bytes     # nume al modulului, ca testele să poată simula o citire lovită


def _read(name: str):
    """Un obiect JSON din outputs/live, cu vârsta fișierului; None dacă lipsește, nu se poate citi sau nu e un obiect.

    O citire lovită (PermissionError: fișierul e ținut ori înlocuit chiar atunci; ValueError: e gol ori pe jumătate scris)
    se încearcă de cel mult CITIRE_INCERCARI ori, cu CITIRE_PAUZA_S între încercări (prin `_doarme`, de la scrierea
    intervențiilor); un fișier lipsă dă None pe loc, fără reîncercare. Pentru fișierele din TINUTE, după încercările lovite
    se dă ultima citire bună, cât timp n-au trecut TINUTA_MAX_S de la ea, cu vârsta socotită din mtime-ul ei;
    un fișier lipsă ori unul care nu e obiect o uită."""
    p = LIVE / name
    for incercare in range(CITIRE_INCERCARI):
        try:
            d = json.loads(_citeste_octeti(p))       # din octeți, json recunoaște singur UTF-8, UTF-8 cu BOM, UTF-16 și UTF-32
            mtime = p.stat().st_mtime
        except FileNotFoundError:
            _ultima_buna.pop(p, None)                # fișierul lipsă nu se acoperă cu o stare de dinainte
            return None
        except (PermissionError, ValueError):        # ValueError cuprinde și JSONDecodeError, și UnicodeDecodeError
            if incercare + 1 < CITIRE_INCERCARI:
                _doarme(CITIRE_PAUZA_S)
            continue
        except OSError:
            return None
        if not isinstance(d, dict):                  # o listă sau null în command.json ar fi dat HTTP 500
            _ultima_buna.pop(p, None)                # nici fișierul văzut stricat nu se acoperă cu o stare de dinainte
            return None
        acum = time.time()
        if name in TINUTE:
            _ultima_buna[p] = (d, mtime, acum)
        return {**d, "_varsta_s": round(acum - mtime, 1)}
    ultima = _ultima_buna.get(p)
    if ultima is not None:
        d, mtime, citita_la = ultima
        acum = time.time()
        if 0 <= acum - citita_la < TINUTA_MAX_S:     # și după un ceas dat înapoi
            return {**d, "_varsta_s": round(acum - mtime, 1)}
    return None


@app.get("/")
def index():
    return send_file(STATIC / "index.html")


def _ultimele_comenzi(n: int = 5) -> list[dict]:
    """Ultimele comenzi din jurnal, cea mai nouă la urmă; o linie stricată se sare."""
    p = LIVE / "comenzi.jsonl"
    try:
        linii = p.read_text(encoding="utf-8").splitlines()[-n:]
    except OSError:
        return []
    out = []
    for linie in linii:
        try:
            out.append(json.loads(linie))
        except json.JSONDecodeError:
            pass
    return out


@app.get("/api/state")
def state():
    return jsonify({"camera": _read("state.json"), "simulare": _read("sim_state.json"),
                    "comanda": _read("command.json"), "comenzi": _ultimele_comenzi(), "set_date": SET_DATE,
                    "ora_server": time.time()})


_senzor_lacat = threading.Lock()       # Flask servește cererile în fire paralele: starea se calculează o singură dată
_senzor_memorat: dict | None = None


# panoul „Starea senzorului” de la borna M3 a ieșit de pe ecran la M4, iar nicio pagină servită azi nu mai cere ruta;
# ea rămâne pentru testele senzorului (tests/test_senzor.py)
@app.get("/api/senzor")
def starea_senzorului():
    """Starea senzorului, cum o citea panoul de la M3: doar citire, refăcută cel mult o dată la senzor.MEMORARE_S s, oricâte
    pagini o cer; între timp se dă aceeași, doar cu `ora_server` de acum. Mereu HTTP 200: o verigă care nu se poate citi
    are starea „necunoscut”."""
    global _senzor_memorat
    with _senzor_lacat:
        acum = time.time()
        m = _senzor_memorat
        if m is None or not 0 <= acum - m["calculat_la"] < senzor.MEMORARE_S:     # și după un ceas dat înapoi
            m = _senzor_memorat = senzor.stare_senzor(acum, live=LIVE, loguri=LOGURI, numaratori=NUMARATORI,
                                                      lanturi=LANTURI, fise=FISE)
    return jsonify({**m, "ora_server": time.time()})


# doar pentru static/m1 și static/m2, paginile istorice păstrate neschimbate; colectarea s-a încheiat pe 15.11.2026,
# deci fluxul dă cel mult ultimul cadru rămas în outputs/live
@app.get("/api/video")
def video():
    """Flux MJPEG al paginilor istorice: fiecare cadru nou din outputs/live/frame.jpg pleacă imediat (fișierul se verifică la 40 ms)."""
    def gen():
        p, last = LIVE / "frame.jpg", 0.0
        while True:
            try:
                m = p.stat().st_mtime
                if m != last:
                    data = p.read_bytes()
                    last = m
                    yield b"--cadru\r\nContent-Type: image/jpeg\r\n\r\n" + data + b"\r\n"
            except OSError:          # fișierul tocmai este înlocuit: încercăm din nou
                pass
            time.sleep(0.04)
    resp = app.response_class(gen(), mimetype="multipart/x-mixed-replace; boundary=cadru")
    resp.headers["Cache-Control"] = "no-store"
    return resp


FAZE_MANUALE = 5       # etapa scurtă, a șasea afișată, nu se cere: ea vine singură din plan


def _cerere_refuzata():
    """Paza celor trei drumuri care scriu (comanda, intervenția și saltul). Un `Origin` dat, altul decât `http://127.0.0.1:PORT` ori
    `http://localhost:PORT`, dă 403: o pagină din alt loc, deschisă în același browser, nu scrie în numele dispeceratului.
    Un corp trimis altfel decât ca application/json dă 415: paginile trimit doar JSON, iar o cerere simplă din alt loc
    (text/plain, formular) nu-l poate trimite fără o întrebare prealabilă, la care serverul nu dă voie. Întoarce
    răspunsul de refuz ori None, dacă cererea poate merge mai departe; nu scrie nimic."""
    origine = request.headers.get("Origin")
    if origine is not None and origine not in (f"http://127.0.0.1:{PORT}", f"http://localhost:{PORT}"):
        return jsonify({"eroare": "cerere din altă pagină"}), 403
    if request.mimetype != "application/json":
        return jsonify({"eroare": "cererea trebuie trimisă ca application/json"}), 415
    return None


@app.post("/api/command")
def command():
    refuz = _cerere_refuzata()
    if refuz is not None:
        return refuz
    body = request.get_json(silent=True)
    if not isinstance(body, dict):           # un corp JSON care nu e obiect ([1], "program", 7) ar fi dat HTTP 500
        body = {}
    mode = body.get("mod")
    if mode not in MODES:
        return jsonify({"eroare": "mod necunoscut"}), 400
    cmd = {"mod": mode, "timestamp": time.time()}
    if mode == "manual":
        try:
            cmd["faza"] = int(body.get("faza", 0))
        except (TypeError, ValueError):
            return jsonify({"eroare": "fază invalidă"}), 400
        if not 0 <= cmd["faza"] < FAZE_MANUALE:
            return jsonify({"eroare": "fază invalidă"}), 400
    LIVE.mkdir(parents=True, exist_ok=True)
    (LIVE / "command.json").write_text(json.dumps(cmd), encoding="utf-8")
    with open(LIVE / "comenzi.jsonl", "a", encoding="utf-8") as f:      # istoricul, ca să poată fi citit și după o reîncărcare a paginii
        f.write(json.dumps(cmd) + "\n")
    return jsonify({"ok": True, **cmd})


# Intervențiile „Ce urmează” („Amână cu 15 s”, „Schimbă acum”): alt drum decât al comenzii, cu fișierele lui.
# Serverul doar validează cererea și o scrie; regula semaforului și modul le judecă geamănul (romana/control/canal.py).
TIPURI_INTERVENTIE = ("amana", "schimba")     # ca romana.control.canal.TIPURI (un test le ține la fel, ca la MODES și MODURI_COMENZII)
CERERE_INTERVENTIE_OCTETI_MAX = 1024
SCRIERE_INCERCARI, SCRIERE_PAUZA_S = 5, 0.02
_interventie_lacat = threading.Lock()         # Flask servește cererile în fire paralele: o scriere o dată, cu timestamp-uri strict crescătoare
_interventie_ultim_ts = 0.0
_inlocuieste, _doarme = os.replace, time.sleep     # nume ale modulului, ca testele să le poată înlocui fără să atingă `os` și `time`


def _scrie_atomic(cale: Path, text: str) -> bool:
    """Scrie `text` în `cale` printr-un fișier temporar din același dosar, înlocuit dintr-o mișcare: cine citește vede ori
    fișierul vechi, ori pe cel nou, niciodată unul pe jumătate scris. Pe Windows, înlocuirea eșuează cât timp geamănul ține
    fișierul deschis: se reîncearcă de cel mult `SCRIERE_INCERCARI` ori, cu `SCRIERE_PAUZA_S` între încercări. Întoarce False
    dacă nu s-a putut (fișierul vechi rămâne întreg, iar temporarul e șters); nu aruncă OSError."""
    tmp = cale.with_name(cale.name + ".tmp")
    try:
        cale.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(text, encoding="utf-8")
        for incercare in range(SCRIERE_INCERCARI):
            try:
                _inlocuieste(tmp, cale)
                return True
            except OSError:
                if incercare + 1 < SCRIERE_INCERCARI:
                    _doarme(SCRIERE_PAUZA_S)
    except OSError:
        pass
    try:
        tmp.unlink()
    except OSError:
        pass
    return False


@app.post("/api/interventie")
def interventie():
    """O intervenție „Ce urmează”: corpul e un obiect JSON cu exact cheia `tip`, trimis ca application/json. Timestamp-ul,
    identitatea intervenției, îl pune serverul; după el își recunoaște pagina ecoul din `simulare.urmeaza`."""
    global _interventie_ultim_ts
    refuz = _cerere_refuzata()
    if refuz is not None:
        return refuz
    marime = request.content_length
    if marime is not None and marime > CERERE_INTERVENTIE_OCTETI_MAX:
        return jsonify({"eroare": "cerere prea mare"}), 413
    if len(request.get_data()) > CERERE_INTERVENTIE_OCTETI_MAX:       # și o cerere care nu-și spune mărimea
        return jsonify({"eroare": "cerere prea mare"}), 413
    body = request.get_json(silent=True)
    if type(body) is not dict or set(body) != {"tip"} or type(body["tip"]) is not str or body["tip"] not in TIPURI_INTERVENTIE:
        return jsonify({"eroare": "intervenție necunoscută"}), 400
    with _interventie_lacat:
        ts = time.time()
        if ts <= _interventie_ultim_ts:           # două cereri nu pot avea aceeași identitate
            ts = _interventie_ultim_ts + 0.001
        iv = {"tip": body["tip"], "timestamp": ts}
        text = json.dumps(iv)
        if not _scrie_atomic(LIVE / "interventie.json", text):
            return jsonify({"eroare": "intervenția nu s-a putut scrie"}), 503
        _interventie_ultim_ts = ts
        try:      # jurnalul spune ce s-a cerut, nu ce a răspuns geamănul; dacă nu se poate scrie, intervenția e oricum pe drum
            with open(LIVE / "interventii.jsonl", "a", encoding="utf-8", newline="\n") as f:
                f.write(text + "\n")
        except OSError:
            pass
    return jsonify({"ok": True, **iv})


# Saltul la un sfert („Detalii”: un clic pe bara unui sfert al ferestrei): alt drum decât comanda și intervenția, cu
# fișierele lui. Serverul validează doar forma (un început de sfert, pe grila de 15 min) și o scrie; fereastra, ziua
# redată și `--fara-salt` le judecă geamănul (romana/bridge/salt_redare.py).
CERERE_SALT_OCTETI_MAX = 1024
_salt_lacat = threading.Lock()                # o scriere o dată, cu timestamp-uri strict crescătoare
_salt_ultim_ts = 0.0
_SFERT = re.compile(r"([0-9]{2}):([0-9]{2})")   # cu fullmatch: doar cifre ASCII, fără rând nou la capăt


def _sfert_bun(body) -> bool:
    """Un obiect JSON cu exact cheia `inceput`: un text „HH:MM”, cu ora sub 24 și minutul 00, 15, 30 ori 45."""
    if type(body) is not dict or set(body) != {"inceput"} or type(body["inceput"]) is not str:
        return False
    m = _SFERT.fullmatch(body["inceput"])
    return m is not None and int(m.group(1)) < 24 and m.group(2) in ("00", "15", "30", "45")


@app.post("/api/salt")
def salt():
    """Saltul la un sfert: corpul e un obiect JSON cu exact cheia `inceput` („HH:MM”, un început de sfert), trimis ca
    application/json. Timestamp-ul, identitatea saltului, îl pune serverul; după el își recunoaște pagina ecoul din
    `simulare.salt`. Fereastra n-o judecă serverul: un sfert din afara ei îl respinge geamănul, cu ecou."""
    global _salt_ultim_ts
    refuz = _cerere_refuzata()
    if refuz is not None:
        return refuz
    marime = request.content_length
    if marime is not None and marime > CERERE_SALT_OCTETI_MAX:
        return jsonify({"eroare": "cerere prea mare"}), 413
    if len(request.get_data()) > CERERE_SALT_OCTETI_MAX:       # și o cerere care nu-și spune mărimea
        return jsonify({"eroare": "cerere prea mare"}), 413
    body = request.get_json(silent=True)
    if not _sfert_bun(body):
        return jsonify({"eroare": "sfert necunoscut"}), 400
    with _salt_lacat:
        ts = time.time()
        if ts <= _salt_ultim_ts:                  # două cereri nu pot avea aceeași identitate
            ts = _salt_ultim_ts + 0.001
        s = {"inceput": body["inceput"], "timestamp": ts}
        text = json.dumps(s)
        if not _scrie_atomic(LIVE / "salt.json", text):
            return jsonify({"eroare": "saltul nu s-a putut scrie"}), 503
        _salt_ultim_ts = ts
        try:      # jurnalul spune ce s-a cerut, nu ce a răspuns geamănul; dacă nu se poate scrie, saltul e oricum pe drum
            with open(LIVE / "salturi.jsonl", "a", encoding="utf-8", newline="\n") as f:
                f.write(text + "\n")
        except OSError:
            pass
    return jsonify({"ok": True, **s})


def main() -> None:
    global PORT
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=PORT)
    args = ap.parse_args()
    PORT = args.port                     # paza cererilor primește doar paginile de pe acest port
    print(f"Dashboard: http://localhost:{args.port}")
    app.run(host="127.0.0.1", port=args.port, debug=False, threaded=True)


if __name__ == "__main__":
    main()
