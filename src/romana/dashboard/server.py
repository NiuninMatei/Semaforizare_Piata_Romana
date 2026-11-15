"""Dashboard-ul operatorului (Borna 5) – server web local Flask.

Afișează în timp real starea semaforului din geamănul digital SUMO, cozile, ce urmează și istoricul cozilor,
cu sursa traficului din setul de date închis (config/set_date.json), și permite schimbarea modului de control (AI / plan fix / Max-Pressure / manual) cu confirmare.

Rulare:  python -m romana.dashboard.server     → http://localhost:8050
"""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

from flask import Flask, abort, jsonify, request, send_file

from romana.common import CONFIG_DIR, OUTPUT_DIR
from romana.dashboard import senzor

LIVE = OUTPUT_DIR / "live"
# ce citește /api/senzor, pe lângă LIVE; variabile ale modulului, ca testele să le poată înlocui
LOGURI, NUMARATORI, LANTURI, FISE = senzor.LOGURI, senzor.NUMARATORI, senzor.LANTURI, senzor.FISE
STATIC = Path(__file__).parent / "static"
app = Flask(__name__, static_folder=str(STATIC), static_url_path="/static")
MODES = {"ai", "fix", "max_pressure", "manual", "program"}
SET_DATE_CHEI = ("sursa_trafic", "ultima_zi", "colectare_incheiata")      # doar acestea pleacă spre pagină; „nota” rămâne în fișier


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


def _read(name: str):
    """Un obiect JSON din outputs/live, cu vârsta fișierului; None dacă lipsește, nu se poate citi sau nu e un obiect."""
    p = LIVE / name
    try:
        d = json.loads(p.read_bytes())       # din octeți, json recunoaște singur UTF-8, UTF-8 cu BOM, UTF-16 și UTF-32
        if not isinstance(d, dict):          # o listă sau null în command.json ar fi dat HTTP 500
            return None
        d["_varsta_s"] = round(time.time() - p.stat().st_mtime, 1)
        return d
    except (OSError, ValueError):            # ValueError cuprinde și JSONDecodeError, și UnicodeDecodeError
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


@app.get("/api/senzor")
def starea_senzorului():
    """Starea senzorului, pentru panoul din pagină: doar citire, refăcută cel mult o dată la senzor.MEMORARE_S s, oricâte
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


@app.get("/api/frame.jpg")
def frame():
    p = LIVE / "frame.jpg"
    if not p.exists():
        abort(404)
    resp = send_file(p, mimetype="image/jpeg", max_age=0)
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.get("/api/video")
def video():
    """Flux MJPEG: fiecare cadru nou analizat de modulul de viziune este trimis imediat (~6 cadre/s)."""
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


@app.post("/api/command")
def command():
    body = request.get_json(force=True, silent=True) or {}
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


# Intervențiile „Ce urmează” („Ține verdele încă 15 s”, „Schimbă acum”): alt drum decât al comenzii, cu fișierele lui.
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
    """O intervenție „Ce urmează”: corpul e un obiect JSON cu exact cheia `tip`. Timestamp-ul, identitatea intervenției, îl
    pune serverul; după el își recunoaște pagina ecoul din `simulare.urmeaza`."""
    global _interventie_ultim_ts
    marime = request.content_length
    if marime is not None and marime > CERERE_INTERVENTIE_OCTETI_MAX:
        return jsonify({"eroare": "cerere prea mare"}), 413
    if len(request.get_data()) > CERERE_INTERVENTIE_OCTETI_MAX:       # și o cerere care nu-și spune mărimea
        return jsonify({"eroare": "cerere prea mare"}), 413
    body = request.get_json(force=True, silent=True)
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


def main() -> None:
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8050)
    args = ap.parse_args()
    print(f"Dashboard: http://localhost:{args.port}")
    app.run(host="127.0.0.1", port=args.port, debug=False, threaded=True)


if __name__ == "__main__":
    main()
