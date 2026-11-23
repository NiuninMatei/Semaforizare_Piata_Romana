"""Stările de captură ale prezentării (capturi.PREZENTARE) poartă pașii controlerului real al semaforului.

Dacă duratele semaforului se schimbă (verdele minim, degajarea, galbenul, cadența), capturile ar arăta secunde care nu mai sunt
adevărate. Testul rejoacă aceeași comandă pe controler, în ordinea buclei din live_twin, și caută valorile lui în codul stărilor.

Tot aici, drumul --prezentare: ceasul fixat al paginii și scara capturii; pașii demonstrației (capturi.DEMONSTRATIE, lista unică
capturi.PASI_DEMONSTRATIE), înlănțuiți ca pe viu: saltul la un sfert (M5), apoi stările lui „Amână”, „Schimbă acum” și ale comenzii manuale
din Dacia, legate de controlerul real și de bucla geamănului.
Stările evaluării din § 12.3 (STARI, ECRANE) trebuie să rămână cum au fost.
"""
import contextlib
import hashlib
import io
import json
import math
import re
import shutil
import struct
import tempfile
import time
import types
import unittest
from collections import Counter
from datetime import datetime
from pathlib import Path
from unittest import mock

from romana.bridge import cerere_zi as CZ
from romana.bridge import live_twin as L
from romana.control import canal as C
from romana.control import pasi
from romana.dashboard import capturi
from test_canal import CEAS0, PLAN_CYCLE, PLAN_REFERINTA, bucla, interv
from test_canal import semafor_corectat as semafor_martor        # cu TraCI-ul fals care ține minte stările (tests/test_urmeaza.py)
from test_live_twin_canal import _scrie_json, randurile_buclei
from test_pasi import manual, semafor_corectat

CEAS = datetime(2026, 6, 10, 8, 30).timestamp()        # miercuri, 10.06.2026, 08:30:00, ora locală
CEAS_TEXT = "2026-06-10 08:30:00"


def sursa(versiune: str = "curent") -> str:
    return capturi.VERSIUNI[versiune].read_text(encoding="utf-8")


def rejucare() -> dict:
    """Bd. Dacia (faza 1), cerut în comandă manuală la 1 s după ce Magheru–Catargiu a primit verde (la 501): pașii, pe secunde."""
    c = manual(semafor_corectat())
    t = 501
    stari = {t: (pasi.pasi_semafor(c, t), c.current)}
    for _ in range(56):
        if t % pasi.CADENTA_S == 0 and t >= 503:      # comanda e citită la 503; cererea ajunge la controler la cadența lui
            c.request(1)
        c.tick()
        t += 1
        stari[t] = (pasi.pasi_semafor(c, t), c.current)
    return stari


def lista(p: dict) -> str:
    return "pana_la_faza_s:[" + ",".join(str(x) for x in p["pana_la_faza_s"]) + "]"


class TestStarilePrezentarii(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stari = rejucare()

    def test_starea_de_baza(self):
        """__SIM_PASI: timp_sim 500, după 9 s de verde pe Magheru–Catargiu, în „Planul observat”."""
        c = semafor_corectat()
        for _ in range(9):
            c.tick()
        p = pasi.pasi_semafor(c, 500)
        d = p["durate_s"]
        self.assertEqual((c.current, p["pas"], p["pas_ramas_s"], p["faza_tinta"], p["pana_la_tinta_s"]), (0, "verde", None, 0, 0))
        self.assertIn(f"verde_min_s:{p['verde_min_s']},verde_max_s:{p['verde_max_s']},cadenta_s:{p['cadenta_s']},", capturi.SIMULARI)
        self.assertIn(f"citire_peste_s:{p['citire_peste_s']},{lista(p)},durate_s:{{galben:{d['galben']},rosu:{d['rosu']},degajare:{d['degajare']}}}",
                      capturi.SIMULARI)

    def test_verdele_cerut_vine_la_551(self):
        prima = min(t for t, (p, faza) in self.stari.items() if faza == 1 and p["pas"] == "verde")
        self.assertEqual(prima, 551)                  # la 48 s de la citirea comenzii (503), cât anunță banda în captură

    def test_inainte_de_cerere(self):
        for t, verde in ((502, 1), (503, 2)):
            p, faza = self.stari[t]
            self.assertEqual((faza, p["pas"], p["faza_tinta"], p["verde_min_s"]), (0, "verde", 0, 35))    # rămân valorile din __SIM_PASI
            self.assertIn(f"timp_sim:{t},verde_s:{verde},citire_peste_s:{p['citire_peste_s']},{lista(p)}", capturi.PASI_M3)

    def test_degajare_si_galben(self):
        for t, verde, bucata in ((541, 40, capturi.DEGAJARE), (546, 45, capturi.GALBEN)):
            p, faza = self.stari[t]
            self.assertEqual(faza, 0)
            self.assertIn(f'timp_sim:{t},verde_s:{verde},pas:"{p["pas"]}",pas_ramas_s:{p["pas_ramas_s"]},faza_tinta:{p["faza_tinta"]},'
                          f'pana_la_tinta_s:{p["pana_la_tinta_s"]},verde_min_s:{p["verde_min_s"]},citire_peste_s:{p["citire_peste_s"]},{lista(p)}', bucata)

    def test_aplicat(self):
        for t, verde in ((551, 0), (552, 1)):
            p, faza = self.stari[t]
            self.assertEqual((faza, p["pas"], p["pas_ramas_s"], p["pana_la_tinta_s"]), (1, "verde", None, 0))
            self.assertIn(f"timp_sim:{t},faza:1,faza_nume:__FAZE[1],verde_s:{verde},faza_tinta:{p['faza_tinta']},verde_min_s:{p['verde_min_s']},"
                          f"citire_peste_s:{p['citire_peste_s']},{lista(p)}", capturi.APLICAT)

    def test_starile_se_inlantuie(self):
        """Fiecare stare a comenzii le cuprinde pe cele dinaintea ei, iar toate pornesc de la ecranul de acum, fără nicio comandă."""
        nume = ["ecran", "comanda_citita", "comanda_degajare", "comanda_galben", "comanda_aplicata"]
        self.assertEqual(list(capturi.PREZENTARE), nume)
        self.assertEqual(capturi.PREZENTARE["ecran"], "")
        for inainte, dupa in zip(nume, nume[1:]):
            self.assertTrue(capturi.PREZENTARE[dupa].startswith(capturi.PREZENTARE[inainte]))
            self.assertGreater(len(capturi.PREZENTARE[dupa]), len(capturi.PREZENTARE[inainte]))
        for cod in capturi.PREZENTARE.values():                            # nimic din starea senzorului, ieșită din pagină
            self.assertNotIn("senzor", cod.lower())

    def test_mutarea_rescrie_istoricul(self):
        """După fiecare mutare a clipei comenzii, „Ultimele comenzi” se scrie din nou: altfel ar rămâne ora de dinaintea mutării.
        Purtarea din pagină o vede doar testul din Chrome, care se sare unde Chrome lipsește; aici, măcar codul."""
        self.assertIn("if(i){ i.la-=d; notaIstoric() }", capturi.PASI_M3)
        self.assertEqual(capturi.PASI_M3.count("const __muta="), 1)
        mutari = 0
        for nume, cod in capturi.PREZENTARE.items():
            if "__muta(" in cod:
                mutari += 1
                self.assertIn("notaIstoric()", cod, nume)
        self.assertEqual(mutari, 4)                                            # toate stările comenzii; ecranul de dinaintea ei n-are nicio comandă
        for versiune in ("curent", "m2"):                                      # funcția paginii, cu acest nume, în amândouă versiunile
            self.assertIn("function notaIstoric(stare){", sursa(versiune))


class Temporar(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.d, True)


class TestCeasulFixat(unittest.TestCase):
    def test_doar_cu_ceasul_dat(self):
        """Fără ceas, pagina e cea de până acum (stările evaluării); cu el, are în plus doar scriptul ceasului, înaintea simulărilor, iar
        cererea (`__CERERE`) e cea a sfertului ceasului, nu a ceasului calculatorului (M5)."""
        script = capturi.CEAS_FIX.replace("%CEAS%", str(round(CEAS * 1000)))
        fara_cerere = lambda p: re.sub(r"const __CERERE=[^\n]*\n", "const __CERERE=…\n", p, count=1)
        for versiune in capturi.VERSIUNI:
            s = sursa(versiune)
            fara, cu = capturi.pagina(s, 'cere("fix");'), capturi.pagina(s, 'cere("fix");', CEAS)
            self.assertNotIn("window.Date=", fara)
            self.assertEqual(cu.count(script), 1)
            self.assertEqual(fara_cerere(cu.replace(script, "")), fara_cerere(fara))
            self.assertEqual(cererea_paginii(cu), capturi.cerere_capturii(CEAS))
            self.assertLess(cu.index(script), cu.index("window.__netOK"))       # înaintea oricărui Date.now() al paginii
            self.assertLess(cu.index(script), cu.index("DESCHIS_LA=Date.now()") if "DESCHIS_LA" in cu else len(cu))

    def test_clipa_in_milisecunde_intregi(self):
        self.assertIn(f"const __T0={int(CEAS) * 1000},", capturi.pagina(sursa(), "", CEAS))
        self.assertIn("F.now=()=>__T0;", capturi.CEAS_FIX)
        self.assertIn("return a.length?new __D(...a):new __D(__T0)", capturi.CEAS_FIX)     # doar new Date() fără argumente e schimbat

    def test_ceasul_e_o_functie_nu_o_clasa(self):
        """O clasă chemată fără new, ca Date(), ar arunca TypeError și ar opri scriptul stării; funcția dă textul clipei fixate."""
        self.assertNotIn("class", capturi.CEAS_FIX)
        self.assertIn("if(!new.target) return new __D(__T0).toString();", capturi.CEAS_FIX)
        for urma in ("F.prototype=__D.prototype;", "F.parse=__D.parse;", "F.UTC=__D.UTC;", "window.Date=F;"):
            self.assertIn(urma, capturi.CEAS_FIX)

    def test_ceasul_dat_se_citeste_si_se_scrie_la_fel(self):
        self.assertEqual(capturi.citeste_ceasul(CEAS_TEXT), CEAS)
        self.assertEqual(datetime.fromtimestamp(CEAS).strftime(capturi.FORMAT_CEAS), CEAS_TEXT)
        for stricat in ("", "08:30:00", "2026-06-10", "2026-13-10 08:30:00", "10.06.2026 08:30:00"):
            with self.assertRaises(SystemExit) as e:
                capturi.citeste_ceasul(stricat)
            self.assertIn("AAAA-LL-ZZ HH:MM:SS", str(e.exception))


class TestScara(Temporar):
    def comenzi(self, **optiuni) -> list[list[str]]:
        """Comenzile cu care randeaza ar porni Chrome (aici nu pornește nimic)."""
        date = []
        with mock.patch.object(capturi.subprocess, "run", lambda cmd, **k: date.append(cmd) or types.SimpleNamespace(stdout=b"")):
            self.assertFalse(capturi.randeaza(sursa(), "", self.d / "x.png", **optiuni))
        self.assertEqual(list(self.d.iterdir()), [])                           # pagina temporară e ștearsă
        return date

    def test_implicit_comanda_e_cea_veche(self):
        (cmd,) = self.comenzi()
        self.assertFalse([x for x in cmd if "device-scale-factor" in x])
        self.assertIn("--window-size=1366,1500", cmd)

    def test_scara_ajunge_la_chrome_in_amandoua_trecerile(self):
        for scara in (2, 3):
            captura, text = self.comenzi(scara=scara, text=self.d / "x.txt", ceas=CEAS)
            for cmd in (captura, text):
                self.assertIn(f"--force-device-scale-factor={scara}", cmd)
                self.assertIn("--window-size=1366,1500", cmd)                  # același așezat al paginii
            self.assertTrue(captura[-2].startswith("--screenshot="))
            self.assertEqual(text[-2], "--dump-dom")
            self.assertEqual(captura[-1], text[-1])                            # aceeași pagină, cu același ceas, în amândouă

    def test_fara_retea(self):
        """Fiecare comandă Chrome a capturilor și a testelor paginii pornește fără proxy și cu orice nume de gazdă nerezolvat: nicio cerere a
        paginii nu pleacă din calculator. Steagurile se numără față de comenzi (câte un "--headless=new" pe comandă), în ambele fișiere."""
        steaguri = ("--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND")
        for fisier, minim in ((Path(capturi.__file__), 1), (Path(__file__).resolve().parent / "test_dispecerat.py", 2)):
            text = fisier.read_text(encoding="utf-8")
            comenzi = text.count('"--headless=new"')
            self.assertGreaterEqual(comenzi, minim, fisier.name)
            for s in steaguri:
                self.assertEqual(text.count(f'"{s}"'), comenzi, (fisier.name, s))     # fiecare, ca un singur argument
        for cmd in self.comenzi(text=self.d / "x.txt", ceas=CEAS):                    # și chiar în comenzile lui randeaza, în amândouă trecerile
            for s in steaguri:
                self.assertEqual(cmd.count(s), 1, (s, cmd))

    def test_textul_nu_are_randuri_dublate(self):
        """Pe Windows, ieșirea lui Chrome are CR LF, iar scrierea ar mai pune un CR: cine citește pe rânduri ar vedea un rând gol după fiecare."""
        CR, LF = chr(13), chr(10)
        for sfarsit in (CR + LF, LF):
            dom = f'<html><pre id="__text" hidden="">Dispecerat{sfarsit}08:30:00{sfarsit}{sfarsit}a &lt; b{sfarsit}</pre></html>'.encode("utf-8")
            with mock.patch.object(capturi.subprocess, "run", lambda cmd, **k: types.SimpleNamespace(stdout=dom)):
                capturi.randeaza(sursa(), "", self.d / "x.png", text=self.d / "x.txt")
            self.assertNotIn((CR + CR).encode(), (self.d / "x.txt").read_bytes())
            self.assertEqual((self.d / "x.txt").read_text(encoding="utf-8"), LF.join(["Dispecerat", "08:30:00", "", "a < b", ""]))


class TestMain(Temporar):
    """main, fără Chrome: `randeaza` e înlocuită cu una care doar ține minte cu ce a fost chemată."""

    def ruleaza(self, *argumente) -> tuple[list, dict, str]:
        chemari = []
        erori = io.StringIO()
        with mock.patch.object(capturi, "randeaza", lambda *a, **k: chemari.append((a, k)) or False), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(erori):
            capturi.main([*argumente, "--out", str(self.d / "out")])
        return chemari, json.loads((self.d / "out" / "stari.json").read_text(encoding="utf-8")), erori.getvalue()

    def test_starile_evaluarii_raman_cum_au_fost(self):
        chemari, rezumat, _ = self.ruleaza("--versiune", "curent")
        asteptate = [(n, 1366, cod, 1500) for n, cod in capturi.STARI.items()] + \
                    [(n, w, capturi.STARI[s], 2400 if w < 500 else 1800) for n, (w, s) in capturi.ECRANE.items()]
        self.assertEqual([(a[2].stem, a[3], a[1], a[4]) for a, _ in chemari], asteptate)
        self.assertEqual([k for _, k in chemari], [{}] * len(asteptate))       # fără text, fără ceas, fără scară
        self.assertEqual(set(rezumat), {"versiune", "stari"})
        self.assertNotIn("senzor", capturi.STARI)                              # starea „senzor” a ieșit odată cu panoul

    # amprenta stărilor din afara demonstrației: o schimbare a pașilor demonstrației nu le atinge. Scrisă din nou la M5, cu bună știință:
    # SIMULARI are acum cererea geamănului de acum (const __CERERE, cheia `cerere` a lui __SIM_PASI); apoi, la saltul la un sfert, ruta
    # /api/salt, cererea sfertului ales (const __SALTC) și cheia `salt` a lui __SIM_PASI; __SIM, STARI și restul, neschimbate
    AMPRENTA_ALTE_STARI = "f509e1a172c4c345791fa7edb3976a30feca50f446039c3589d646c81eb4ea16"

    def test_celelalte_stari_raman_aceleasi(self):
        """Stările evaluării (STARI, ECRANE), ale prezentării (PREZENTARE), simularea paginii (SIMULARI, cu __SIM),
        figura și ceasul fixat au aceeași amprentă ca înainte: doar pașii demonstrației (DEMONSTRATIE) se schimbă.
        Dacă una dintre ele se schimbă cu bună știință, amprenta se scrie din nou, odată cu schimbarea."""
        d = {"SIMULARI": capturi.SIMULARI, "STARI": capturi.STARI, "ECRANE": [list(v) for v in capturi.ECRANE.items()],
             "PREZENTARE": capturi.PREZENTARE, "FIGURA": capturi.FIGURA, "CEAS_FIX": capturi.CEAS_FIX,
             "FARA_FOCUS": capturi.FARA_FOCUS, "TEXT_VIZIBIL": capturi.TEXT_VIZIBIL}
        text = json.dumps(d, ensure_ascii=False, sort_keys=True).encode("utf-8")
        self.assertEqual(hashlib.sha256(text).hexdigest(), self.AMPRENTA_ALTE_STARI)
        vechi = "istoric_coada:Array.from({length:40},(_,i)=>[i*5,10+Math.round(8*Math.sin(i/4))])"   # __SIM
        self.assertIn(vechi, capturi.SIMULARI)

    def test_fara_versiune_pagina_de_acum(self):
        """(P-015) Fără --versiune, capturile sunt ale paginii de acum („curent”), nu ale celei de la M1; --demonstratie
        merge și fără ea."""
        chemari, rezumat, _ = self.ruleaza()
        self.assertEqual(rezumat["versiune"], "curent")
        self.assertEqual({a[0] for a, _ in chemari}, {sursa("curent")})        # sursa dată lui randeaza: pagina de acum
        chemari, rezumat, erori = self.ruleaza("--demonstratie", "--ceas", CEAS_TEXT)
        self.assertEqual((rezumat["versiune"], [a[2].stem for a, _ in chemari]), ("curent", list(capturi.DEMONSTRATIE)))
        self.assertEqual(erori, "")

    def test_ceasul_si_scara_doar_cu_prezentarea(self):
        for optiuni in (("--ceas", CEAS_TEXT), ("--scara", "2")):
            with self.assertRaises(SystemExit) as e:
                self.ruleaza("--versiune", "curent", *optiuni)
            self.assertIn("doar cu --prezentare", str(e.exception))
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            self.ruleaza("--versiune", "curent", "--prezentare", "--scara", "4")

    def test_prezentarea_cu_ceasul_dat(self):
        chemari, rezumat, erori = self.ruleaza("--versiune", "curent", "--prezentare", "--scara", "2", "--ceas", CEAS_TEXT)
        self.assertEqual([a[2].stem for a, _ in chemari], list(capturi.PREZENTARE))
        for (a, k), cod in zip(chemari, capturi.PREZENTARE.values()):
            self.assertEqual(k, {"text": self.d / "out" / f"{a[2].stem}.txt", "ceas": CEAS, "scara": 2, "fara_focus": True})
            self.assertEqual(a[1], cod)                                        # codul stării, așa cum e
        self.assertEqual(rezumat, {"versiune": "curent", "stari": ", ".join(capturi.PREZENTARE), "ceas": CEAS_TEXT, "scara": 2})
        self.assertEqual(erori, "")

    def test_prezentarea_cu_ceasul_pornirii(self):
        inainte = time.time()
        chemari, rezumat, erori = self.ruleaza("--versiune", "curent", "--prezentare")
        ceasuri = {k["ceas"] for _, k in chemari}
        self.assertEqual(len(ceasuri), 1)                                      # același pentru toate stările
        (ceas,) = ceasuri
        self.assertEqual(ceas, int(ceas))                                      # la secundă
        self.assertTrue(int(inainte) <= ceas <= time.time())
        self.assertEqual((rezumat["ceas"], rezumat["scara"]), (datetime.fromtimestamp(ceas).strftime(capturi.FORMAT_CEAS), 1))
        self.assertEqual(capturi.citeste_ceasul(rezumat["ceas"]), ceas)        # a doua versiune poate fi rulată cu el
        self.assertEqual({k["scara"] for _, k in chemari}, {1})
        self.assertEqual(erori, "")

    def test_pagina_de_la_m2_are_acelasi_ceas(self):
        chemari, rezumat, erori = self.ruleaza("--versiune", "m2", "--prezentare", "--ceas", CEAS_TEXT)
        self.assertEqual({k["ceas"] for _, k in chemari}, {CEAS})
        self.assertEqual({k["fara_focus"] for _, k in chemari}, {False})       # pagina veche, fotografiată ca până acum
        self.assertEqual([a[1] for a, _ in chemari], list(capturi.PREZENTARE.values()))
        self.assertEqual((rezumat["ceas"], erori), (CEAS_TEXT, ""))


class TestEvaluareVersiune(unittest.TestCase):
    def test_versiunea_e_obligatorie(self):
        """(P-015) La evaluare, --versiune se dă mereu: fără ea, argparse oprește comanda înaintea oricărei cereri."""
        from romana.dashboard import evaluare
        erori = io.StringIO()
        with mock.patch.object(evaluare.sys, "stdout", io.TextIOWrapper(io.BytesIO(), encoding="utf-8")), \
                contextlib.redirect_stderr(erori), self.assertRaises(SystemExit) as e:
            evaluare.main(["trimite"])
        self.assertEqual(e.exception.code, 2)
        self.assertIn("--versiune", erori.getvalue())


class TestPaginaArhiva(unittest.TestCase):
    def test_imaginea_din_fisier(self):
        """Pagina de acum arată fotografia de arhivă de la /static/…; într-o captură (pagină file://), adresa ar duce la rădăcina discului,
        deci capturi.pagina o înlocuiește cu fișierul local. Paginile M1 și M2 au în continuare fluxul înlocuit de fotografie."""
        uri = capturi.ARHIVA.as_uri()
        self.assertTrue(uri.startswith("file:///"), uri)
        self.assertTrue(uri.endswith("/static/imagini/camera_arhiva.jpg"), uri)
        self.assertTrue(capturi.ARHIVA.is_file())
        p = capturi.pagina(sursa(), "")
        self.assertEqual(p.count(f'src="{uri}"'), 1)
        self.assertNotIn('src="/static/imagini/', p)
        for versiune in ("m1", "m2"):
            v = capturi.pagina(sursa(versiune), "")
            self.assertNotIn('"/api/video"', v)
            self.assertNotIn("camera_arhiva", v)


class TestFaraFocusSursa(unittest.TestCase):
    """Fără Chrome: scoaterea focusului (FARA_FOCUS) stă în scriptul de încheiere al paginii capturate, după starea pregătită și după cele
    300 ms de așezare, o singură dată, și doar cu `fara_focus`; fără el, pagina e cea de până acum, pe toate versiunile. Confirmarea
    (#confirm) își păstrează focusul: chenarul ei e pe :focus, deci omul îl vede și după un clic de maus."""

    def test_doar_cu_fara_focus(self):
        self.assertEqual(capturi.FARA_FOCUS, 'document.activeElement&&document.activeElement.id!=="confirm"&&document.activeElement.blur(); ')
        for versiune in capturi.VERSIUNI:
            s = sursa(versiune)
            fara, cu = capturi.pagina(s, "__STAREA_DE_PROBA;", CEAS), capturi.pagina(s, "__STAREA_DE_PROBA;", CEAS, fara_focus=True)
            self.assertNotIn(".blur()", fara)
            self.assertEqual(cu.count(capturi.FARA_FOCUS), 1)
            self.assertEqual(cu.replace(capturi.FARA_FOCUS, ""), fara)
            final = cu[cu.rindex("<script>(async()=>{ "):]
            self.assertLess(final.index("__STAREA_DE_PROBA;"), final.index("setTimeout(r,300)"))
            self.assertLess(final.index("setTimeout(r,300)"), final.index(capturi.FARA_FOCUS))
            self.assertLess(final.index(capturi.FARA_FOCUS), final.index('document.title="gata"'))

    def test_pagina_nu_asculta_pierderea_focusului(self):
        """Scoaterea focusului e sigură cât pagina nu reacționează la ea: niciun ascultător de pierdere a focusului și nicio regulă care
        depinde de el, în afara chenarelor (:focus, :focus-visible)."""
        s = sursa()
        for interzis in ("focusout", "focusin", "onblur", '"blur"', ":focus-within"):
            self.assertNotIn(interzis, s)


@unittest.skipUnless(Path(capturi.CHROME).exists(), "Chrome nu e instalat aici")
class TestFaraChenarInCapturi(Temporar):
    """În clipa fotografiei (la capătul bugetului de timp al lui Chrome, când se face și captura), focusul e ca după un clic de maus: în pașii
    cu confirmarea deschisă (4 și 6), confirmarea e în focus și e singurul element cu chenar (`.confirm:focus`, ca pe viu); în ceilalți pași
    și pe figura 8.1, niciun element nu e în focus și niciunul nu are chenar (`outline`). Martorul: fără `fara_focus`, pașii 5 și 7 au
    focusul pe rândul rezultatului și pe „Arată”, cu chenar, iar textul pașilor rămâne același cu și fără scoaterea focusului."""
    # o dată la 100 ms, în pagină: elementul în focus, câte elemente sunt :focus și :focus-visible, cele care au chenar (orice `outline`)
    PROBA = (' setInterval(()=>{ const a=document.activeElement, c=[...document.querySelectorAll("body *")].filter(e=>{ const s=getComputedStyle(e); '
             'return s.outlineStyle!="none"&&parseFloat(s.outlineWidth)>0&&e.getClientRects().length>0 }).map(e=>e.id||e.tagName); '
             'let p=document.getElementById("__focus"); if(!p){ p=document.createElement("p"); p.id="__focus"; document.body.append(p) } '
             'p.textContent="__focus "+JSON.stringify({activ:a&&a!==document.body?(a.id||a.tagName):null,focus:document.querySelectorAll(":focus").length,'
             'vizibil:document.querySelectorAll(":focus-visible").length,contur:c})+" __sfarsit" },100); ')
    RE = re.compile(r"__focus ([{].*?[}]) __sfarsit")

    def masura(self, nume: str, cod: str, fara_focus: bool) -> tuple[dict, str]:
        png, text = self.d / f"{nume}_{int(fara_focus)}.png", self.d / f"{nume}_{int(fara_focus)}.txt"
        self.assertTrue(capturi.randeaza(sursa(), cod + self.PROBA, png, 1536, 730, text=text, ceas=CEAS, fara_focus=fara_focus))
        t = text.read_text(encoding="utf-8")
        gasit = self.RE.findall(t)
        self.assertEqual(len(gasit), 1, (nume, t[-300:]))
        return json.loads(gasit[0]), self.RE.sub("", t)

    # pașii cu confirmarea deschisă: ea păstrează focusul și chenarul
    CU_CONFIRMARE = ("m4_4_manual_confirmare", "m4_6_revenire")

    def test_chenar_doar_pe_confirmare_in_clipa_fotografiei(self):
        stari = dict(capturi.DEMONSTRATIE, figura=capturi.DEMO_BAZA + capturi.FIGURA)
        texte = {}
        for nume, cod in stari.items():
            with self.subTest(stare=nume):
                m, texte[nume] = self.masura(nume, cod, True)
                if nume in self.CU_CONFIRMARE:
                    self.assertEqual((m["activ"], m["focus"], m["contur"]), ("confirm", 1, ["confirm"]), m)
                else:
                    self.assertEqual(m, {"activ": None, "focus": 0, "vizibil": 0, "contur": []})
        martor = {"m4_5_manual_directie": "rezultat", "m4_7_camera_ascunsa": "cam-comuta"}
        for nume, tinta in martor.items():
            with self.subTest(martor=nume):
                m, t = self.masura(nume, stari[nume], False)
                self.assertEqual((m["activ"], m["focus"], m["vizibil"], m["contur"]), (tinta, 1, 1, [tinta]))
                self.assertEqual(t, texte[nume])                                # aceeași stare, același text, cu și fără focus


class TestFigura(Temporar):
    """Figura 8.1 (pagina de acum, docs/imagini/dispecerat_m5.jpg), fără fotografia camerei; pe M1 și M2, figura de până acum."""
    # ramura pentru M1 și M2, șirul de la c4fb3c2
    VECHI = ('r.style.cssText+=";background:#d9dcd8;display:flex;align-items:center;justify-content:center;min-height:300px"; '
             'r.insertAdjacentHTML("afterbegin",\'<span style="position:absolute;color:#4a5560">imaginea camerei: nu apare în figură</span>\');')

    def test_figura_pe_pagina_noua(self):
        f = capturi.FIGURA
        self.assertTrue(f.startswith('const c=document.getElementById("cadru"); if(c){ c.style.visibility="hidden"; const r=c.parentElement; '))
        inceput = f.index('if(r.classList.contains("cam-vedere"))')
        sfarsit = f.index(" else { ", inceput)
        noua = f[inceput:sfarsit]
        self.assertNotIn("min-height", noua)                                   # locul camerei își păstrează mărimea și așezarea
        self.assertNotIn("r.style", noua)
        self.assertIn('<span style="position:absolute;inset:0;display:flex;align-items:center;justify-content:center;background:#d9dcd8;'
                      'color:#4a5560">imaginea camerei: nu apare în figură</span>', noua)
        self.assertIn(self.VECHI, f[sfarsit:])                                 # M1 și M2, ca până acum
        self.assertEqual(f.count("imaginea camerei: nu apare în figură"), 2)

    def figura(self, *argumente) -> list:
        chemari = []
        with mock.patch.object(capturi, "randeaza", lambda *a, **k: chemari.append((a, k)) or False), \
                contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as e:
            capturi.main([*argumente, "--figura", str(self.d / "f.jpg"), "--out", str(self.d / "out")])
        self.assertIn("Captura figurii n-a reușit", str(e.exception))
        return chemari

    def test_figura_din_main(self):
        """Pe pagina de acum: starea m4_1_pornire + FIGURA, la 1536 × 730, cu ceasul dat ori cu clipa pornirii; pe M2, ramura de până acum."""
        ((a, k),) = self.figura("--versiune", "curent", "--ceas", CEAS_TEXT)
        self.assertEqual((a[1], a[2].name, a[3], a[4], k), (capturi.DEMO_BAZA + capturi.FIGURA, "figura.png", 1536, 730,
                                                            {"ceas": CEAS, "fara_focus": True}))
        inainte = time.time()
        ((a, k),) = self.figura("--versiune", "curent")
        self.assertEqual(k["ceas"], int(k["ceas"]))
        self.assertTrue(int(inainte) <= k["ceas"] <= time.time())
        ((a, k),) = self.figura("--versiune", "m2")
        self.assertEqual((a[1], a[3], a[4], k), (capturi.FIGURA, 1366, 1500, {}))
        with self.assertRaises(SystemExit) as e:                               # pe M1 și M2, figura rămâne fără ceas
            capturi.main(["--versiune", "m2", "--figura", str(self.d / "f.jpg"), "--ceas", CEAS_TEXT, "--out", str(self.d / "out")])
        self.assertIn("doar cu --prezentare", str(e.exception))


class TestDemonstratie(Temporar):
    """--demonstratie, fără Chrome: pașii demonstrației de la M4 (DEMONSTRATIE), câte o stare pe pas, la 1536 × 730, pe ecranul de
    acum: camera în starea „arhivă”, în afară de pasul 7 (ascunsă); niciun pas nu deschide playerul camerei.
    Pașii 2–6 se înlănțuie ca pe viu: fiecare pornește din cel dinainte."""
    NUME = ["m4_1_pornire", "m5_2_detalii", "m5_2_salt", "m4_2_amana", "m4_3_schimba", "m4_4_manual_confirmare", "m4_5_manual_directie",
            "m4_6_revenire", "m4_7_camera_ascunsa", "m4_8_detalii"]
    # lista unică a pașilor (prezentarea, P8): numărul, eticheta, capturile
    PASI = [(1, "Prima vedere", ("m4_1_pornire",)), (2, "Cererea unui sfert", ("m5_2_detalii", "m5_2_salt")),
            (3, "„Amână cu 15 s”", ("m4_2_amana",)), (4, "„Schimbă acum”", ("m4_3_schimba",)),
            (5, "„Comandă manuală”, cu confirmare", ("m4_4_manual_confirmare",)),
            (6, "O direcție aleasă", ("m4_5_manual_directie",)), (7, "Revenirea la „Planul observat”", ("m4_6_revenire",))]
    ruleaza = TestMain.ruleaza

    def test_starile_demonstratiei(self):
        self.assertEqual(list(capturi.DEMONSTRATIE), self.NUME)
        for nume, cod in capturi.DEMONSTRATIE.items():
            self.assertTrue(cod.startswith(capturi.DEMO_BAZA), nume)          # toate pornesc de la aceeași stare de bază
            self.assertNotIn("senzor", cod.lower(), nume)                     # nimic din starea senzorului, ieșită din pagină

    def test_cate_o_captura_pe_pas_cu_textul_ei(self):
        chemari, rezumat, erori = self.ruleaza("--versiune", "curent", "--demonstratie", "--ceas", CEAS_TEXT)
        self.assertEqual([a[2].stem for a, _ in chemari], self.NUME)
        for (a, k), (nume, cod) in zip(chemari, capturi.DEMONSTRATIE.items()):
            self.assertEqual((a[3], a[4]), (1536, 730))
            # codul stării, așa cum e; în pașii saltului, și măsurarea cutiilor din „Detalii” (CUTII_JS), pentru lupe
            self.assertEqual(a[1], cod + (capturi.CUTII_JS if nume in ("m5_2_detalii", "m5_2_salt") else ""))
            self.assertEqual(k, {"text": self.d / "out" / f"{a[2].stem}.txt", "ceas": CEAS, "scara": 1, "fara_focus": True})
        self.assertEqual(set(rezumat), {"versiune", "stari", "ceas", "scara", "pasi", "cutii"})
        pasi_ = [{"pas": n, "eticheta": e, "stari": list(s)} for n, e, s in self.PASI]
        self.assertEqual(rezumat, {"versiune": "curent", "stari": ", ".join(self.NUME), "ceas": CEAS_TEXT, "scara": 1, "pasi": pasi_,
                                   "cutii": {}})                                # randeaza, înlocuită: nicio cutie măsurată
        self.assertEqual(erori, "")

    def test_doar_cu_pagina_de_acum_si_fara_prezentare(self):
        for optiuni in (("--versiune", "m2", "--demonstratie"), ("--versiune", "m1", "--demonstratie"),   # fără ea: „curent”
                        ("--versiune", "curent", "--prezentare", "--demonstratie")):
            with self.assertRaises(SystemExit) as e:
                self.ruleaza(*optiuni)
            self.assertIn("--demonstratie", str(e.exception))

    def test_simularea_raspunde_si_la_interventie(self):
        self.assertIn('includes("/api/interventie")', capturi.SIMULARI)
        # și la salt, ca serverul: răspunsul 200 poartă `timestamp`-ul (crescător), după care pagina își recunoaște ecoul
        i = capturi.SIMULARI.index('includes("/api/salt")')
        ramura = capturi.SIMULARI[i:capturi.SIMULARI.index("}; }", i)]
        self.assertIn("window.__ultimTs=Math.max(Date.now()/1000,window.__ultimTs+0.001)", ramura)
        self.assertIn("({ok:true,inceput:corp.inceput,timestamp:window.__ultimTs})", ramura)
        self.assertIn("salt:{permis:true,ecou:null}", capturi.SIMULARI)        # geamănul de acum, pe --trafic zi, fără --fara-salt

    def test_ordinea_pasilor(self):
        """(M22, E6) Lista unică a pașilor: numerele 1–7, etichetele, capturile în ordinea din DEMONSTRATIE; capturile auxiliare (camera
        ascunsă, „Detalii” din starea de bază) rămân în afara ei. Saltul (pasul 2) vine înaintea intervențiilor: pașii 3–7 pornesc din el,
        cu „Detalii” închise după el."""
        self.assertEqual([(n, e, tuple(s)) for n, e, s in capturi.PASI_DEMONSTRATIE], self.PASI)
        in_lista = [s for _, _, l in capturi.PASI_DEMONSTRATIE for s in l]
        self.assertEqual(in_lista, [n for n in capturi.DEMONSTRATIE if n not in ("m4_7_camera_ascunsa", "m4_8_detalii")])
        self.assertEqual(list(capturi.DEMONSTRATIE)[-2:], ["m4_7_camera_ascunsa", "m4_8_detalii"])
        salt = capturi.DEMO_BAZA + capturi.SALT_CLIC + capturi.DETALII
        for nume in ("m4_2_amana", "m4_3_schimba", "m4_4_manual_confirmare", "m4_5_manual_directie", "m4_6_revenire"):
            cod = capturi.DEMONSTRATIE[nume]
            self.assertTrue(cod.startswith(salt), nume)
            self.assertLess(cod.index("#banda-sferturi"), cod.index('$("cu-amana").click();'), nume)
        for nume in ("m4_1_pornire", "m4_7_camera_ascunsa", "m4_8_detalii", "m5_2_detalii"):
            self.assertNotIn("#banda-sferturi", capturi.DEMONSTRATIE[nume], nume)       # fără salt: sfertul ceasului

    def test_amana_si_schimba_arata_efectul(self):
        """m4_2 și m4_3 nu se opresc după clic: urmează stările geamănului de după citirea intervenției (EFECT), în
        ordine. m4_3 e m4_2 întreg, apoi clicul pe „Schimbă acum”, pe ultima stare a amânării (SCHIMBA_T), și stările
        lui."""
        inainte = len(capturi.DEMO_BAZA + capturi.SALT_CLIC + capturi.DETALII)     # pașii 3–7 pornesc din saltul pasului 2
        amana = capturi.DEMONSTRATIE["m4_2_amana"][inainte:]
        self.assertEqual(amana, capturi.efect("amana"))
        schimba = capturi.DEMONSTRATIE["m4_3_schimba"][inainte:]
        self.assertEqual(schimba, capturi.efect("schimba"))
        self.assertTrue(schimba.startswith(amana))                             # pasul 3 pornește din pasul 2
        # clicul pe „Amână”, pe starea de la EFECT_T
        self.assertLess(amana.index('"timp_sim":588'), amana.index('$("cu-amana").click();'))
        for tip, cod, ceas in (("amana", amana, "__C("), ("schimba", schimba[len(amana):], "__CI(")):
            clic = cod.index(f'$("cu-{tip}").click();')
            self.assertEqual(cod.count(f'$("cu-{tip}").click();'), 1, tip)
            dupa = cod[clic:]
            # fiecare stare de după e citită de pagină
            self.assertEqual(dupa.count("await actualizeaza();"), len(capturi.EFECT[tip]), tip)
            self.assertEqual(dupa.count(ceas), len(capturi.EFECT[tip]), tip)
            pozitii = [dupa.index(f'"timp_sim":{s["timp_sim"]},') for s, _ in capturi.EFECT[tip]]
            self.assertEqual(pozitii, sorted(pozitii), tip)
            self.assertTrue(cod.endswith("await new Promise(r=>setTimeout(r,1100)); "), tip)
        self.assertNotIn('$("cu-schimba").click', amana)
        # clicul pe „Schimbă acum” vine pe ultima stare a amânării
        self.assertEqual(capturi.EFECT["amana"][-1][0]["timp_sim"], capturi.SCHIMBA_T)
        # pe pagină, ultima stare dinaintea clicului pe „Schimbă acum” e cea de la SCHIMBA_T
        ultima = schimba[:len(amana)].rindex("__st(null,__E(")
        self.assertTrue(schimba[ultima:].startswith(f'__st(null,__E({{"timp_sim":{capturi.SCHIMBA_T},'))
        self.assertIn(capturi.SCHIMBA_JS, schimba[len(amana):schimba.index('$("cu-schimba").click();')])
        # ecoul poartă timestamp-ul din răspunsul la clic: altfel pagina nu-și recunoaște intervenția; „Schimbă acum”,
        # și pe cel al amânării înlocuite (`inlocuieste`), luat înaintea clicului
        self.assertIn("timestamp:__ultimTs", capturi.EFECT_JS)
        self.assertIn('v[k].stare=="aplicata"?{aplicat_la:__ultimTs+(v[k].aplicat_t-v[k].citit_t)}:{}', capturi.EFECT_JS)
        self.assertTrue(capturi.SCHIMBA_JS.startswith("const __tsA=__ultimTs; "))
        self.assertIn("v.interventie.inlocuieste=__tsA", capturi.SCHIMBA_JS)
        with self.assertRaises(ValueError):
            capturi.efect("manual")

    def test_pasii_cu_clic(self):
        """Ce apasă fiecare pas: „Detalii”, apoi clicul pe bara sfertului ales (pasul 2); pașii 3–7 pornesc din salt, cu „Detalii”
        închise, și fiecare din cel dinainte, ca pe viu („Schimbă acum” după „Amână”, „Comandă manuală” pe verdele Daciei adus de
        „Schimbă acum”, apoi „Da” și direcția, apoi „Revino…”); camera ascunsă și „Detalii”, din starea de bază."""
        d, baza = capturi.DEMONSTRATIE, capturi.DEMO_BAZA
        salt = baza + capturi.SALT_CLIC + capturi.DETALII
        self.assertEqual(d["m4_1_pornire"], baza)
        self.assertEqual(d["m5_2_detalii"], baza + '$("b-detalii").click(); ')
        self.assertEqual(d["m5_2_salt"], baza + capturi.SALT_CLIC + capturi.SALT_ECOU)
        self.assertTrue(capturi.SALT_CLIC.startswith('$("b-detalii").click(); '))
        self.assertIn('document.querySelector(`#banda-sferturi [data-inceput="${__SALTC.inceput}"]`).click();', capturi.SALT_CLIC)
        self.assertTrue(capturi.SALT_CLIC.endswith("window.__saltTs=__ultimTs; "))   # timestamp-ul răspunsului, după care pagina ia ecoul
        self.assertEqual(d["m4_2_amana"], salt + capturi.efect("amana"))
        self.assertEqual(d["m4_3_schimba"], salt + capturi.efect("schimba"))
        self.assertTrue(d["m4_3_schimba"].startswith(d["m4_2_amana"]))
        self.assertEqual(d["m4_4_manual_confirmare"], d["m4_3_schimba"] + '$("b-alege").click(); ')
        self.assertEqual(d["m4_5_manual_directie"], d["m4_4_manual_confirmare"] + capturi.comanda_manuala())
        self.assertEqual(d["m4_6_revenire"], d["m4_5_manual_directie"] + '$("revino").click(); ')
        self.assertEqual(d["m4_7_camera_ascunsa"][len(baza):], '$("cam-ascunde").click(); ')
        self.assertEqual(d["m4_8_detalii"][len(baza):], '$("b-detalii").click(); ')
        for cod in d.values():                                               # nimic din lista de moduri și din <details>, ieșite din pagină
            self.assertNotIn("data-mod", cod)
            self.assertNotIn(".open=", cod)

    def test_numele_nu_se_ciocnesc(self):
        """Fiecare pas e un singur script: un nume declarat de două ori (DEMO_BAZA, EFECT_JS, MANUAL_JS, PASI_M3) ar fi o eroare de sintaxă,
        iar pasul n-ar mai pregăti nimic."""
        declarat = re.compile("(?:const|let) (__[A-Za-z0-9_]+)=")              # în codul stărilor: „const __X=”, fără alt spațiu
        for nume, cod in capturi.DEMONSTRATIE.items():
            dubluri = {k: n for k, n in Counter(declarat.findall(cod)).items() if n > 1}
            self.assertEqual(dubluri, {}, nume)
        for nume in ("__ecouS", "__M", "__tsP", "__tsD"):                   # numele comenzii manuale, o singură dată, doar în pașii 5 și 6
            for pas, cod in capturi.DEMONSTRATIE.items():
                self.assertEqual(cod.count(f"const {nume}="), 1 if pas in ("m4_5_manual_directie", "m4_6_revenire") else 0, (pas, nume))
        dupa_schimba = ("m4_3_schimba", "m4_4_manual_confirmare", "m4_5_manual_directie", "m4_6_revenire")
        for nume in ("__tsA", "__CI"):                  # „Schimbă acum” după amânare: o dată, în pașii 3–6
            for pas, cod in capturi.DEMONSTRATIE.items():
                n = 1 if pas in dupa_schimba else 0
                self.assertEqual(cod.count(f"const {nume}="), n, (pas, nume))
        self.assertNotIn("__muta", capturi.DEMONSTRATIE["m4_6_revenire"])     # pasul 6 nu mai pornește din comanda prezentării (PASI_M3)

    def test_niciun_pas_nu_deschide_camera(self):
        """Playerul camerei nu se fotografiază niciodată: niciun pas nu atinge „În direct” ori un iframe, iar pagina capturii dă playerului
        about:blank, pus înaintea oricărui cod de stare (și după adresa adevărată, declarată de pagină)."""
        for nume, cod in capturi.DEMONSTRATIE.items():
            for interzis in ("cam-comuta", "CAM_ADRESA", ".cam-bara", "iframe"):
                self.assertNotIn(interzis, cod, (nume, interzis))
        p = capturi.pagina(sursa(), "__STAREA_DE_PROBA;")
        self.assertEqual(p.count('CAM_ADRESA="about:blank"'), 1)
        final = p[p.rindex("<script>(async()=>{ "):]
        self.assertTrue(final.startswith('<script>(async()=>{ CAM_ADRESA="about:blank"; await document.fonts.ready;'), final[:120])
        self.assertLess(p.index("let CAM_ADRESA="), p.index('CAM_ADRESA="about:blank"'))
        self.assertLess(p.index('CAM_ADRESA="about:blank"'), p.index("__STAREA_DE_PROBA;"))
        for versiune in ("m1", "m2"):                                         # paginile vechi n-au playerul: scriptul de stare rămâne cum era
            self.assertNotIn("CAM_ADRESA", capturi.pagina(sursa(versiune), ""))

    def test_pasul_5_e_comanda_manuala_din_dacia(self):
        """Pasul 5, după confirmarea pasului 4: „Da”, starea de după citirea preluării, clicul pe direcția 0 („Verde pe Magheru și Lascăr
        Catargiu”, cea fără „● acum”), apoi stările geamănului până la verde (MANUAL, verificate pe bucla adevărată în
        TestComandaManualaDinDacia)."""
        cod = capturi.comanda_manuala()
        self.assertTrue(cod.startswith(capturi.MANUAL_JS + '$("da").click();'))
        self.assertEqual(cod.count(capturi.DIRECTIE_CLIC), 1)
        self.assertEqual(capturi.DIRECTIE_FAZA, 0)                             # „Verde pe Magheru și Lascăr Catargiu”
        self.assertIn('b.dataset.faza=="0"', capturi.DIRECTIE_CLIC)
        self.assertEqual(cod.count(".click();"), 2)                            # doar „Da” și direcția
        da, clic = cod.index('$("da").click();'), cod.index(capturi.DIRECTIE_CLIC)
        inainte, dupa = cod[da:clic], cod[clic:]
        for bucata, grup, ts in ((inainte, "preluare", "__tsP"), (dupa, "directie", "__tsD")):
            n = len(capturi.MANUAL[grup])
            self.assertEqual(bucata.count("await actualizeaza();"), n, grup)   # fiecare stare de după clic e citită de pagină
            self.assertEqual(bucata.count(f",{ts})); await actualizeaza(); "), n, grup)   # cu ecoul comenzii date chiar de acest clic
            self.assertLess(bucata.index(f"const {ts}=__ultimTs;"), bucata.index("__st(null,__M("), grup)
        pozitii = [cod.index(f'"timp_sim":{s["timp_sim"]},') for g in ("preluare", "directie") for s, _ in capturi.MANUAL[g]]
        self.assertEqual(pozitii, sorted(pozitii))
        self.assertIn('mod:"manual",mod_program:null,comanda_citita_ts:ts', capturi.MANUAL_JS)
        self.assertIn("window.__stare.simulare.urmeaza.interventie", capturi.MANUAL_JS)   # ecoul lui „Schimbă acum”, din ultima stare arătată


class TestSaltInDemonstratie(unittest.TestCase):
    """Fără Chrome: sfertul saltului din demonstrație (H*) și cererea lui. H* e cheia `sfert_demonstratie` din config/redare_zi.json, dacă
    e, altfel sfertul ferestrei cu cererea cea mai mare; pe 8.11.2026 coincid: „09:00”, 2 521 vehicule/oră. Cererea saltului e a lui H*, de
    la începutul lui; în stările de după salt (timp_sim ≥ 589), __D o dă paginii cu `ora` = H* + (timp_sim − 589) s, cu ecoul aplicat
    în stările 589…618 (salt_redare.ECOU_APLICAT_S), ca geamănul."""

    def test_sfertul_cel_mai_incarcat(self):
        redare, banda_f = capturi._redare_si_banda()
        cu = [q for q in banda_f["sferturi"] if q["veh_h"] is not None]
        maxim = max(cu, key=lambda q: q["veh_h"])
        self.assertEqual((maxim["inceput"], maxim["veh_h"]), ("09:00", 2521))
        self.assertEqual(capturi.sfert_demonstratie(), "09:00")

    def test_cheia_din_config(self):
        cfg = L.load_json("redare_zi.json")
        with mock.patch.object(capturi, "load_json", lambda n: dict(cfg, sfert_demonstratie="08:45") if n == "redare_zi.json" else L.load_json(n)):
            self.assertEqual(capturi.sfert_demonstratie(), "08:45")
        for rau in ("10:00", "9:00", "06:45"):
            with mock.patch.object(capturi, "load_json", lambda n, r=rau: dict(cfg, sfert_demonstratie=r) if n == "redare_zi.json" else L.load_json(n)):
                with self.assertRaises(ValueError):
                    capturi.sfert_demonstratie()

    def test_cererea_saltului(self):
        c = capturi.cerere_saltului(CEAS_M5)
        self.assertEqual((c["sursa"], c["zi"], c["inceput"], c["sfarsit"], c["ora"]), ("zi", "2026-11-08", "09:00", "09:15", "09:00:00"))
        self.assertAlmostEqual(sum(c["intrari"].values()), 2521, delta=2)        # fiecare intrare, rotunjită pe rând
        self.assertEqual(c["fereastra"], capturi.cerere_capturii(CEAS_M5)["fereastra"])
        # cu ceasul chiar în sfertul ales, saltul merge la primul sfert al ferestrei (ținta sfertului de acum e dezactivată)
        self.assertEqual(capturi.cerere_saltului(datetime(2026, 12, 6, 9, 5).timestamp())["inceput"], FER[:5])

    def test_sfertul_gresit_opreste_doar_pasii_saltului(self):
        cfg = L.load_json("redare_zi.json")
        with mock.patch.object(capturi, "load_json", lambda n: dict(cfg, sfert_demonstratie="10:00") if n == "redare_zi.json" else L.load_json(n)):
            p = capturi.pagina(sursa(), capturi.DEMONSTRATIE["m4_1_pornire"], CEAS_M5)          # figura și celelalte stări merg
        self.assertIn("const __SALTC=null;", p)
        self.assertIn('if(!__SALTC) throw new Error(', capturi.SALT_CLIC)

    def test_saltul_care_nu_pleaca_opreste_pasul(self):
        # clicul trebuie să fi trimis exact o cerere nouă, cu sfertul ales, înainte ca __D să dea pașilor de după cererea lui
        s = capturi.SALT_CLIC
        self.assertIn("const n=__posts.length; ", s)
        self.assertIn('if(__posts.length!==n+1||__posts[n].inceput!==__SALTC.inceput) throw new Error("capturi: saltul nu a plecat")', s)
        self.assertLess(s.index("throw new Error(\"capturi: saltul nu a plecat\")"), s.index("window.__saltTs=__ultimTs"))

    def test_cererea_saltului_in_pagina(self):
        p = capturi.pagina(sursa(), capturi.DEMONSTRATIE["m5_2_salt"], CEAS_M5)
        (text,) = re.findall(r"const __SALTC=(\{.*?\});\n", p)
        self.assertEqual(json.loads(text.replace("<\\/", "</")), capturi.cerere_saltului(CEAS_M5))
        self.assertNotIn("%SALTC%", p)

    def test_D_dupa_salt(self):
        """__D: cererea saltului doar după clic (window.__saltTs) și doar pentru timp_sim > EFECT_T; ora, de la începutul sfertului, cu
        secundele de după 589; ecoul aplicat, citit la EFECT_T, în stările până la EFECT_T + ECOU_APLICAT_S."""
        from romana.bridge import salt_redare as SR
        d = capturi.DEMO_BAZA
        self.assertIn(f"if(window.__saltTs!=null&&s.timp_sim>{capturi.EFECT_T}){{ s.cerere=JSON.parse(JSON.stringify(__SALTC)); "
                      f"s.cerere.ora=__hms(__SALTC.ora,s.timp_sim-{capturi.EFECT_T + 1}); ", d)
        self.assertIn(f"ecou:s.timp_sim-{capturi.EFECT_T}<={SR.ECOU_APLICAT_S}?{{timestamp:window.__saltTs,inceput:__SALTC.inceput,"
                      f'stare:"aplicat",motiv:null,t:{capturi.EFECT_T},citit_la:window.__saltTs}}:null', d)
        self.assertEqual(capturi.SALT_ECOU_S, SR.ECOU_APLICAT_S)
        self.assertTrue(set(SR.CHEI_ECOU) <= {"timestamp", "inceput", "stare", "motiv", "t", "citit_la"})
        self.assertIn('"timp_sim":589', capturi.SALT_ECOU)
        self.assertIn('s.sursa=`cererea zilei ${__SALTC.zi}, sfertul ${__SALTC.inceput}–${__SALTC.sfarsit}`', d)


def rotunjeste_js(x: float) -> int:
    """Math.round din JavaScript: jumătățile se rotunjesc în sus (spre +∞), nu la par, ca round() din Python."""
    return math.floor(x + 0.5)


class TestDemonstratiaSePotriveste(unittest.TestCase):
    """Fără Chrome: numerele stărilor fixate ale demonstrației nu se contrazic, în niciun pas și de la un pas la altul. Totalul cozilor e
    suma celor patru brațe, iar istoricul cozii, ca în geamăn (live_twin), ține același total în timp: ultimul punct, la timp_sim, e
    totalul de acum, între cel mai mic și cel mai mare punct. Orele de pe ecran („Aplicat la …”, „Ultimele comenzi”) nu scad de la un pas
    la altul: ceasul paginii merge odată cu secundele simulate de la EFECT_T. Valorile se citesc din codul stărilor, nu se scriu din nou."""
    RE_ISTORIC = re.compile(r"s\.istoric_coada=Array\.from\(\{length:(\d+)\},\(_,i\)=>\[s\.timp_sim-(\d+)\+i\*(\d+),"
                            r"s\.coada_total\+Math\.round\((\d+)\*Math\.sin\(\(i-(\d+)\)/(\d+)\)\)\]\);")

    def coada(self) -> tuple[dict, int]:
        g = re.search(r"coada_brate:\{([^}]*)\},coada_total:(\d+)", capturi.SIMULARI)
        brate = {k: int(v) for k, v in (p.split(":") for p in g.group(1).split(","))}
        return brate, int(g.group(2))

    def secundele_starilor(self) -> list[int]:
        """timp_sim al fiecărei stări date paginii în pașii demonstrației: baza, „Amână”, „Schimbă acum”, comanda manuală."""
        t = [capturi._BAZA["timp_sim"], capturi.EFECT["inainte"][0]["timp_sim"]]
        t += [s["timp_sim"] for tip in ("amana", "schimba") for s, _ in capturi.EFECT[tip]]
        t += [s["timp_sim"] for g in ("preluare", "directie") for s, _ in capturi.MANUAL[g]]
        return t

    def test_totalul_e_suma_bratelor(self):
        brate, total = self.coada()
        self.assertEqual(sum(brate[b] for b in ("magheru", "catargiu", "dacia_est", "dacia_vest")), total)
        for sim, _ in [capturi.EFECT["inainte"], *capturi.EFECT["amana"], *capturi.EFECT["schimba"], *capturi.MANUAL["preluare"],
                       *capturi.MANUAL["directie"]]:           # nicio stare a pașilor nu-și pune alte cozi peste cele din __SIM
            self.assertFalse({"coada_brate", "coada_total", "istoric_coada"} & set(sim), sim["timp_sim"])
        self.assertFalse({"coada_brate", "coada_total", "istoric_coada"} & set(capturi._BAZA))

    def test_istoricul_se_incheie_cu_totalul(self):
        g = self.RE_ISTORIC.search(capturi.DEMO_BAZA)
        self.assertIsNotNone(g, "istoricul cozii nu mai e făcut în __D din DEMO_BAZA")
        n, inapoi, pas, ampl, centru, imp = map(int, g.groups())
        self.assertEqual(inapoi, (n - 1) * pas)                  # ultimul punct cade chiar la timp_sim
        _, total = self.coada()
        for t in self.secundele_starilor():
            ist = [[t - inapoi + i * pas, total + rotunjeste_js(ampl * math.sin((i - centru) / imp))] for i in range(n)]
            v = [q for _, q in ist]
            self.assertEqual(ist[-1], [t, total], t)              # „Acum: …” = totalul cozilor din „Semaforul, în cifre”
            self.assertLessEqual(min(v), total, t)
            self.assertGreaterEqual(max(v), total, t)
            self.assertGreater(len(set(v)), 5, t)                 # o curbă, nu o linie dreaptă
            self.assertTrue(all(q >= 0 for q in v), t)
            self.assertLessEqual(t - ist[0][0], 600, t)            # toate punctele intră în „ultimele 10 minute” ale graficului
        self.assertEqual((min(v), max(v)), (33, 49))               # cifrele din pasul 8 (TestEfectulInChrome.test_detalii_cu_cozile_potrivite)

    def test_istoricul_are_zece_minute(self):
        """Graficul din „Detalii” arată 600 s (index.html, `grafic`), iar rândul de sub el spune durata de la primul
        punct la ultimul: istoricul are puncte pe toată lățimea, la 5 s, deci „în ultimele 10 min”, nu „în ultimele
        3 min 15 s”. Pe viu, cu istoricul plin, geamănul trimite aceleași clipe (live_twin.istoric_coada;
        test_istoricul_e_cel_al_geamanului)."""
        n, inapoi, pas, ampl, centru, imp = map(int, self.RE_ISTORIC.search(capturi.DEMO_BAZA).groups())
        self.assertEqual((n, pas, inapoi, centru), (121, 5, 600, 120))
        self.assertEqual((ampl, imp), (8, 4))                      # aceeași curbă ca înainte, doar mai lungă
        pagina = sursa()
        self.assertIn("acum=ist[ist.length-1][0], vedere=ist.filter(p=>acum-p[0]<=600)", pagina)
        self.assertIn("în ultimele ${durata(Math.min(600,acum-vedere[0][0]))}", pagina)
        _, total = self.coada()
        t = capturi.EFECT_T
        ist = [[t - inapoi + i * pas, total + rotunjeste_js(ampl * math.sin((i - centru) / imp))] for i in range(n)]
        vedere = [p for p in ist if ist[-1][0] - p[0] <= 600]
        self.assertEqual(vedere, ist)                              # niciun punct nu iese din grafic
        self.assertEqual(ist[-1][0] - vedere[0][0], 600)           # durata(600) = „10 min”
        v = [q for _, q in ist]
        self.assertEqual((v[-1], min(v), max(v)), (41, 33, 49))

    def test_istoricul_e_cel_al_geamanului(self):
        """Clipele istoricului din captură sunt cele pe care geamănul le trimite cu istoricul plin, la aceeași secundă
        simulată (live_twin.istoric_coada, după cel puțin zece minute de mers, cu un punct pe secundă), iar ultimul
        punct trimis de geamăn e coada_total a acelei secunde, ca în captură."""
        n, inapoi, pas, ampl, centru, imp = map(int, self.RE_ISTORIC.search(capturi.DEMO_BAZA).groups())
        _, total = self.coada()
        for t in self.secundele_starilor():
            hist = [[s, 0] for s in range(t - 1000, t)]
            _, trimis = L.istoric_coada(hist, t, total)
            self.assertEqual([p[0] for p in trimis], [t - inapoi + i * pas for i in range(n)], t)
            self.assertEqual(trimis[-1], [t, total], t)

    def test_pasul_3_porneste_din_amanare(self):
        """„Schimbă acum” vine după amânarea din pasul 2, pe ultima ei stare, și e citit la decizia acelei secunde
        (SCHIMBA_T); verdele Daciei vine după degajare, galben și roșu (6 + 3 + 2 s). Pagina compune rândul
        „Aplicat” din `fata_de_plan_s`, depărtarea față de verdele planului fără intervenții (cel anunțat în pasul 1,
        „peste ≈41 s”), iar rândul „Se aplică”, din `mutat_s`, depărtarea față de verdele amânat (pasul 2, „peste
        ≈55 s”)."""
        s0, u0 = capturi.EFECT["inainte"]
        sa, ua = capturi.EFECT["amana"][-1]
        self.assertEqual(sa["timp_sim"], capturi.SCHIMBA_T)
        self.assertEqual(capturi.SCHIMBA_T, capturi.EFECT_T + 1)
        plan = s0["timp_sim"] + u0["anunt"]["pana_la_verde_s"]                   # 588 + 41 = 629
        amanat = sa["timp_sim"] + ua["anunt"]["pana_la_verde_s"]                 # 589 + 55 = 644
        self.assertEqual((plan, amanat, ua["interventie"]["promis_t"]), (629, 644, 644))
        d = sa["durate_s"]
        for s, u in capturi.EFECT["schimba"]:
            e = u["interventie"]
            self.assertEqual((e["tip"], e["citit_t"], e["plan_t"]), ("schimba", capturi.SCHIMBA_T, plan), s["timp_sim"])
            self.assertEqual(e["promis_t"], capturi.SCHIMBA_T + d["degajare"] + d["galben"] + d["rosu"], s["timp_sim"])
            self.assertEqual(e["mutat_s"], e["promis_t"] - amanat, s["timp_sim"])   # „Se aplică”: cu 44 s mai devreme
            self.assertIsNone(e["inlocuieste"], s["timp_sim"])                   # ceasul amânării îl pune pagina (__CI)
        e = capturi.EFECT["schimba"][-1][1]["interventie"]
        self.assertEqual((e["stare"], e["aplicat_t"]), ("aplicata", e["promis_t"]))
        self.assertEqual(e["fata_de_plan_s"], e["aplicat_t"] - plan)            # „Aplicat”: cu 29 s mai devreme
        self.assertEqual((-e["fata_de_plan_s"], -e["mutat_s"]), (29, 44))
        # starea de pe care pornește comanda manuală e ultima a pasului 3, cu 1 s de verde pe Dacia
        sf = capturi.EFECT["schimba"][-1][0]
        self.assertEqual((sf["timp_sim"], sf["faza"], sf["verde_s"]), (capturi.MANUAL_T, 1, 1))
        self.assertEqual(capturi.DIRECTIE_T, capturi.MANUAL_T + 1)

    def test_toate_starile_trec_prin_D(self):
        """Fiecare stare dată paginii în pașii demonstrației trece prin __D (direct ori prin __E și __M), unde se pun istoricul și ceasul."""
        self.assertIn("return __D(", capturi.MANUAL_JS)
        self.assertIn("const __E=(s,u)=>__D(", capturi.EFECT_JS)
        for nume, cod in capturi.DEMONSTRATIE.items():
            dupa = re.findall(r"__st\(null,(__[A-Z]\()", cod)
            self.assertTrue(dupa, nume)
            self.assertEqual(set(dupa) - {"__D(", "__E(", "__M("}, set(), nume)
            self.assertEqual(cod.count("__st("), len(dupa), nume)

    def test_baza_e_starea_de_la_efect_t(self):
        """Starea de bază (pașii 1, 7, 8 și pornirea pașilor 2–6) e starea de la EFECT_T, cea verificată pe controlerul real: anunțul
        „peste ≈41 s” și verdele de 36 s sunt ale aceleiași clipe."""
        sim, urm = capturi.EFECT["inainte"]
        self.assertEqual({k: sim[k] for k in capturi._BAZA}, capturi._BAZA)
        self.assertIn(f'__st(null,__D({json.dumps(capturi._BAZA, separators=(",", ":"))},__U(1,41)));', capturi.DEMO_BAZA)
        rest = {k: v for k, v in sim.items() if k not in capturi._BAZA}      # restul vine din __SIM_PASI, neschimbat
        self.assertIn(f'faza:{rest["faza"]},faza_nume:__FAZE[0],etapa:"{rest["etapa"]}"', capturi.SIMULARI)
        self.assertIn(f'pas:"{rest["pas"]}",pas_ramas_s:null,faza_tinta:{rest["faza_tinta"]},pana_la_tinta_s:{rest["pana_la_tinta_s"]},'
                      f'verde_min_s:{rest["verde_min_s"]},verde_max_s:{rest["verde_max_s"]},cadenta_s:{rest["cadenta_s"]},', capturi.SIMULARI)
        self.assertIsNone(rest["pas_ramas_s"])
        k, sec = 1, 41                                            # __U(1,41), după formula din DEMO_BAZA
        self.assertEqual(urm["anunt"], {"verde_urmator": k, "pana_la_pornire_s": max(1, sec - 10), "pana_la_verde_s": sec, "amanat_s": 0,
                                        "devreme": False, "amanare": "ok", "schimbare": "ok", "daca_amana_s": sec + 15,
                                        "daca_schimba_s": max(1, sec - 30)})

    def test_orele_nu_scad(self):
        """Orele pe care le scrie pagina, cu ceasul dat C: „Aplicat la” lui „Schimbă acum” (pașii 3–4) = ora clicului
        (pe ultima stare a amânării, SCHIMBA_T, deci C + 1 s) plus secundele simulate până la aplicare; în pasul 5,
        „Da” la starea de la MANUAL_T, direcția pe starea de după preluare, iar „Aplicat la” direcției, la primul verde
        cerut. Nu scad de la un pas la altul și încap într-o demonstrație de ≈4 minute."""
        self.assertIn(f"Date.now=()=>__N0()+(s.timp_sim-{capturi.EFECT_T})*1000;", capturi.DEMO_BAZA)
        self.assertIn("const __N0=Date.now;", capturi.DEMO_BAZA)
        ora = lambda t: CEAS + (t - capturi.EFECT_T)              # ceasul paginii la starea cu timp_sim t
        self.assertEqual(capturi.EFECT["inainte"][0]["timp_sim"], capturi.EFECT_T)     # clicul pasului 2, la ceasul dat
        e = capturi.EFECT["schimba"][-1][1]["interventie"]
        clic = ora(capturi.EFECT["amana"][-1][0]["timp_sim"])     # „Schimbă acum”, pe ultima stare a amânării
        self.assertEqual(e["citit_t"], capturi.EFECT["amana"][-1][0]["timp_sim"])
        schimba = clic + (e["aplicat_t"] - e["citit_t"])     # EFECT_JS: aplicat_la = __ultimTs + (aplicat_t − citit_t)
        self.assertEqual(schimba, ora(e["aplicat_t"]))                                     # aceeași oră ca ceasul paginii la aplicare
        preluare = ora(capturi.EFECT["schimba"][-1][0]["timp_sim"])                       # „Da”, pe ultima stare a pasului 3
        directie_clic = ora(capturi.MANUAL["preluare"][-1][0]["timp_sim"])
        verde = next(s["timp_sim"] for s, _ in capturi.MANUAL["directie"] if s["faza"] == capturi.DIRECTIE_FAZA and s["pas"] == "verde")
        directie = ora(verde)
        pasi_ore = {"m4_3_schimba": [schimba], "m4_4_manual_confirmare": [schimba], "m4_5_manual_directie": [preluare, directie_clic, directie],
                    "m4_6_revenire": [preluare, directie_clic, directie]}
        pe_pasi = [pasi_ore[n] for n in capturi.DEMONSTRATIE if n in pasi_ore]       # în ordinea pașilor
        for ore in pe_pasi:
            self.assertEqual(ore, sorted(ore))                                             # în pas: clicurile, apoi aplicarea
        for inainte, dupa in zip(pe_pasi, pe_pasi[1:]):
            self.assertLessEqual(max(inainte), max(dupa))                                  # de la un pas la altul, ora cea mai nouă nu scade
            self.assertLessEqual(max(inainte), min(dupa) if dupa != inainte else max(dupa))
        self.assertLessEqual(schimba, preluare)
        self.assertLessEqual(max(map(max, pe_pasi)) - CEAS, 240)
        ore = (clic, schimba, preluare, directie_clic, directie)
        self.assertEqual([datetime.fromtimestamp(o).strftime("%H:%M:%S") for o in ore],
                         ["08:30:01", "08:30:12", "08:30:13", "08:30:14", "08:30:33"])     # TestEfectulInChrome
        timpi = self.secundele_starilor()
        self.assertTrue(all(t >= capturi.EFECT_T for t in timpi))   # nicio stare nu duce ceasul înaintea orei date


# ceasul de la care capturile prezentării M5 se fac de obicei (fa_capturi.py): sfertul 08:00–08:15 al zilei redate, a cincea bară a benzii
CEAS_M5 = datetime(2026, 12, 6, 8, 10).timestamp()
RE_CERERE = re.compile(r"const __CERERE=(\{.*?\});\n")
# fereastra redării, din config/redare_zi.json (capătul îl pune poarta): textele așteptate se compun din ea
_A, _B = CZ.incarca().fereastra
FER = f"{CZ._hhmm(_A)}–{CZ._hhmm(_B)}"


def numarul_paginii(v: int) -> str:
    """Tiparul unui număr întreg cum îl scrie pagina (ro-RO, cu punctul miilor), neprins în alt număr."""
    return rf"(?<![\d.]){re.escape(f'{v:,}'.replace(',', '.'))}(?![\d.])"


def cererea_paginii(p: str) -> dict:
    """Cheia `cerere` scrisă de `pagina()` în simulările paginii (const __CERERE=…;)."""
    (text,) = RE_CERERE.findall(p)
    return json.loads(text.replace("<\\/", "</"))


def cererea_geamanului(ceas: float) -> dict:
    """Cheia `cerere` pe care o trimite geamănul în prima lui stare (t = 0), pornit fără --ora-zilei la `ceas`: aceleași funcții
    (live_twin.cererea_secundei, cu ora de pornire din cerere_zi.secunda_de_pornire), aceleași fișiere."""
    redare = CZ.incarca()
    cfg = L.load_json("demand_v2.json")
    ref = cfg["profil_referinta"]
    banda_f = CZ.banda(redare.tabel, redare.fereastra, sum(ref["intrari_veh_h"].values()))
    pornire = CZ.secunda_de_pornire(redare.fereastra, None, datetime.fromtimestamp(ceas))
    return L.cererea_secundei(redare, 0, pornire, banda_f, ref, cfg)[-1]


class TestCerereaInDemonstratie(Temporar):
    """Fără Chrome: geamănul de acum (__SIM_PASI) poartă cheia `cerere`, sfertul zilei redate în care cade ceasul capturii, socotit ca
    în geamăn (`cerere_capturii`); __SIM, geamănul mai vechi, rămâne fără ea. Opțiunea --camera s-a retras."""
    ruleaza = TestMain.ruleaza

    def test_fiecare_pas_are_cererea_ceasului(self):
        for nume, cod in capturi.DEMONSTRATIE.items():
            c = cererea_paginii(capturi.pagina(sursa(), cod, CEAS_M5))
            self.assertEqual((c["sursa"], c["zi"], c["inceput"], c["sfarsit"], c["ora"]), ("zi", "2026-11-08", "08:00", "08:15", "08:10:00"), nume)
            self.assertNotIn("__CAMV", cod, nume)
            self.assertNotIn("areTrafic", cod, nume)                          # tabelul camerei nu se mai golește: nu mai e
        self.assertEqual(cererea_paginii(capturi.pagina(sursa(), capturi.DEMO_BAZA, CEAS))["inceput"], "08:30")   # CEAS: 08:30

    def test_sfertul_dupa_ceas(self):
        """Ora ceasului, dacă e în fereastra redării din config (07:00–09:30 înaintea porții; capătul nu intră); altfel, începutul
        ferestrei, ca geamănul fără --ora-zilei."""
        ultima, capat = divmod(_B - 1, 3600), divmod(_B, 3600)
        for ora, sfert in (((6, 30, 0), "07:00"), ((7, 0, 0), "07:00"), ((8, 14, 59), "08:00"), ((8, 15, 0), "08:15"),
                           ((ultima[0], ultima[1] // 60, ultima[1] % 60), CZ._hhmm(_B - 900)),
                           ((capat[0], capat[1] // 60, 0), "07:00"), ((23, 0, 0), "07:00")):
            ceas = datetime(2026, 12, 6, *ora).timestamp()
            c = capturi.cerere_capturii(ceas)
            self.assertEqual((c["sursa"], c["motiv"], c["inceput"]), ("zi", None, sfert), ora)
            self.assertEqual(c, cererea_geamanului(ceas), ora)                  # aceeași cheie pe care o trimite geamănul
            self.assertEqual(json.loads(json.dumps(c)), c)

    def test_banda_si_cifrele_sfertului(self):
        c = capturi.cerere_capturii(CEAS_M5)
        tabel = CZ.incarca().tabel
        (sfert,) = [s for s in tabel["sferturi"] if s["inceput"] == "08:00"]
        self.assertEqual(c["intrari"], {o: round(v) for o, v in sfert["intrari_veh_h"].items()})
        self.assertEqual(c["pietoni_h"], round(sfert["pietoni_h"]))
        f = c["fereastra"]
        self.assertEqual((f["inceput"], f["sfarsit"], f["profil_veh_h"], len(f["sferturi"])),
                         (CZ._hhmm(_A), CZ._hhmm(_B), 2060, (_B - _A) // 900))
        self.assertEqual([q["inceput"] for q in f["sferturi"]].index("08:00"), 4)       # a cincea bară
        self.assertTrue(all(isinstance(q["veh_h"], int) for q in f["sferturi"]))

    def test_sfertul_lipsa_da_profilul(self):
        """La un sfert lipsă (în fereastra de acum nu e niciunul), profilul de referință, cu motivul și cu ziua redării, ca geamănul."""
        with mock.patch.object(capturi.CZ, "cerere_sfert", lambda *a: None):
            c = capturi.cerere_capturii(CEAS_M5)
        ref = L.load_json("demand_v2.json")["profil_referinta"]
        self.assertEqual((c["sursa"], c["motiv"], c["zi"], c["inceput"], c["sfarsit"]), ("profil", "sfert lipsă", "2026-11-08", "08:00", "08:15"))
        self.assertEqual(c["intrari"], {k: round(v) for k, v in ref["intrari_veh_h"].items()})
        self.assertEqual(len(c["fereastra"]["sferturi"]), (_B - _A) // 900)

    def test_fara_ceas_cererea_e_fixa(self):
        """Fără ceas, cererea capturii e cea de la ORA_FARA_CEAS (08:10, ca la prezentare), nu a ceasului calculatorului: aceeași
        pagină dimineața și seara."""
        self.assertEqual(capturi.ORA_FARA_CEAS, (8, 10))
        self.assertEqual(capturi.cerere_capturii(), capturi.cerere_capturii(CEAS_M5))
        with mock.patch.object(capturi.time, "time", lambda: datetime(2026, 12, 6, 9, 0).timestamp()):
            self.assertEqual(cererea_paginii(capturi.pagina(sursa(), ""))["inceput"], "08:00")

    def test_geamanul_vechi_ramane_fara_cerere(self):
        sim = re.search(r"const __SIM=\{.*?\};", capturi.SIMULARI, re.S).group(0)
        self.assertNotIn("cerere", sim)
        pasi_ = re.search(r"const __SIM_PASI=.*?\);", capturi.SIMULARI, re.S).group(0)
        self.assertIn("cerere:JSON.parse(JSON.stringify(__CERERE))", pasi_)
        self.assertIn("%CERERE%", capturi.SIMULARI)                           # pusă de pagina(), ca %FAZE%
        self.assertNotIn("%CERERE%", capturi.pagina(sursa(), "", CEAS))

    def test_sursa_starilor_din_cerere(self):
        """`sursa` stărilor demonstrației (__D) se scrie din aceeași cerere, ca în live_twin.cererea_secundei."""
        self.assertIn("{sursa:__SURSA}", capturi.DEMO_BAZA)
        self.assertNotIn("camera indisponibilă", capturi.DEMO_BAZA)
        self.assertIn("`cererea zilei ${__CERERE.zi}, sfertul ${__CERERE.inceput}–${__CERERE.sfarsit}`", capturi.DEMO_BAZA)

    def test_fara_sfarsit_de_script_in_cerere(self):
        with mock.patch.object(capturi, "cerere_capturii", lambda ceas=None: {"sursa": "zi", "nota": "</script><b>x</b>"}):
            p = capturi.pagina(sursa(), "", CEAS)
        self.assertIn('const __CERERE={"sursa":"zi","nota":"<\\/script><b>x<\\/b>"};', p)

    def test_camera_s_a_retras(self):
        f = self.d / "state.json"
        f.write_text("{}", encoding="utf-8")
        for optiuni in (("--demonstratie", "--ceas", CEAS_TEXT), (), ("--prezentare",), ("--figura", str(self.d / "f.jpg"))):
            with self.assertRaises(SystemExit) as e:
                self.ruleaza(*optiuni, "--camera", str(f))
            self.assertIn("--camera s-a retras", str(e.exception))
        self.assertFalse((self.d / "out").exists())                          # refuzată înaintea oricărei capturi
        for nume in ("starea_camerei", "CAMERA_JS", "DEMO_GOLESTE", "demonstratie"):
            self.assertFalse(hasattr(capturi, nume), nume)


# ceasul calculatorului din ecou: în capturi.EFECT e None, îl pune pagina simulată (EFECT_JS; `inlocuieste`, SCHIMBA_JS)
CEAS_ECOU = ("timestamp", "citit_la", "aplicat_la", "inlocuieste")
# interventie.json, cum îl scrie serverul la pașii 2 și 3: „Amână” pe starea de la EFECT_T, apoi „Schimbă acum” pe
# ultima stare a amânării (SCHIMBA_T), fiecare înaintea deciziei acelei secunde
FISIER = {"amana": {capturi.EFECT_T: interv("amana", capturi.EFECT_T)},
          "schimba": {capturi.EFECT_T: interv("amana", capturi.EFECT_T),
                      capturi.SCHIMBA_T: interv("schimba", capturi.SCHIMBA_T)}}


class TestEfectulInterventiilor(unittest.TestCase):
    """Stările din capturi.EFECT sunt cele pe care geamănul le scrie: bucla lui (hamul `bucla` din tests/test_canal.py, cu
    canal.py, urmeaza.py și controlerul real, pe „Planul observat”), cu „Amână” ajuns înaintea deciziei secundei
    EFECT_T, iar „Schimbă acum” (pasul 3, după amânare), înaintea deciziei secundei SCHIMBA_T.
    Fiecare câmp se compară; o valoare aleasă de mână, care nu iese din calcul, face testul să cadă."""

    def real(self, tip, t: int):
        r = bucla(t, fisier=None if tip is None else FISIER[tip])
        c = r.ctrl
        self.assertFalse(getattr(c, "scurta", False))
        self.assertEqual(capturi.fazele()[c.faza_afisata()], c.names[c.current])        # faza_nume (__FAZE), ca în geamăn
        sim = {"timp_sim": t, "faza": c.faza_afisata(), "etapa": c.stage, "verde_s": c.green_time, **pasi.pasi_semafor(c, t)}
        return sim, r.stari[t]

    def compara(self, a_mea, sim, urm, eticheta):
        s, u = a_mea
        self.assertEqual(s, sim, eticheta)
        self.assertEqual(set(u), set(C.CHEI_STARE), eticheta)
        self.assertIsNone(u["respinsa"], eticheta)
        self.assertIsNone(urm["respinsa"], eticheta)
        self.assertEqual((u["anunt"], u["primeste"]), (urm["anunt"], urm["primeste"]), eticheta)
        e, er = u["interventie"], urm["interventie"]
        if er is None:
            self.assertIsNone(e, eticheta)
            return
        self.assertEqual(set(e), set(C.CHEI_ECOU), eticheta)
        for k in CEAS_ECOU:
            self.assertIsNone(e[k], (eticheta, k))
        self.assertEqual({k: v for k, v in e.items() if k not in CEAS_ECOU}, {k: v for k, v in er.items() if k not in CEAS_ECOU}, eticheta)
        self.assertEqual(er["aplicat_la"] is not None, er["stare"] == C.APLICATA, eticheta)     # EFECT_JS pune `aplicat_la` doar atunci

    def test_starea_de_dinainte(self):
        sim, urm = self.real(None, capturi.EFECT_T)
        self.compara(capturi.EFECT["inainte"], sim, urm, "inainte")
        for tip in ("amana", "schimba"):                       # intervenția se citește abia la decizia secundei EFECT_T, după starea arătată
            self.assertEqual(self.real(tip, capturi.EFECT_T), (sim, urm))
        a = urm["anunt"]
        self.assertEqual((a["amanare"], a["schimbare"]), ("ok", "ok"))      # amândouă butoanele se văd la clic

    def test_schimba_vine_pe_starea_amanarii(self):
        """„Schimbă acum” se apasă pe ultima stare a pasului 2, cu „Schimbă acum” încă pe ecran: geamănul o scrie la fel
        ca fără el (se citește abia la decizia secundei SCHIMBA_T), iar butonul se poate folosi."""
        sa, ua = capturi.EFECT["amana"][-1]
        self.assertEqual(sa["timp_sim"], capturi.SCHIMBA_T)
        sim, urm = self.real("schimba", capturi.SCHIMBA_T)
        self.assertEqual((sim, urm), self.real("amana", capturi.SCHIMBA_T))
        self.compara((sa, ua), sim, urm, "amana la SCHIMBA_T")
        a = urm["anunt"]
        self.assertEqual(a["schimbare"], "ok")
        self.assertIsNotNone(a["daca_schimba_s"])

    def test_starile_de_dupa(self):
        for tip, citit in (("amana", capturi.EFECT_T), ("schimba", capturi.SCHIMBA_T)):
            self.assertTrue(capturi.EFECT[tip])
            for k, pereche in enumerate(capturi.EFECT[tip]):
                t = pereche[0]["timp_sim"]
                sim, urm = self.real(tip, t)
                self.compara(pereche, sim, urm, (tip, t))
                e = urm["interventie"]
                self.assertEqual((e["tip"], e["citit_t"]), (tip, citit), (tip, t))
                # „Schimbă acum” înlocuiește amânarea primită: în ecou, timestamp-ul ei (pe pagină îl pune SCHIMBA_JS)
                inlocuita = FISIER["amana"][capturi.EFECT_T]["timestamp"] if tip == "schimba" else None
                self.assertEqual(e["inlocuieste"], inlocuita, (tip, t))
            self.assertEqual(capturi.EFECT[tip][0][0]["timp_sim"], citit + 1)   # prima stare scrisă după citire

    def test_efectul_care_se_vede(self):
        """Ce trebuie să arate cele două capturi: amânarea mută verdele cu 15 s, iar a doua nu se mai poate; „Schimbă
        acum” se încheie aplicat, cu 29 s mai devreme decât verdele planului (629 → 600)."""
        a0 = capturi.EFECT["inainte"][1]["anunt"]
        s, u = capturi.EFECT["amana"][-1]
        self.assertEqual((u["interventie"]["stare"], u["interventie"]["mutat_s"]), ("primita", 15))
        self.assertEqual(u["anunt"]["pana_la_verde_s"], a0["pana_la_verde_s"] + 15 - (s["timp_sim"] - capturi.EFECT_T))
        self.assertEqual(u["anunt"]["amanare"], "verde_maxim")
        s, u = capturi.EFECT["schimba"][-1]
        e = u["interventie"]
        self.assertEqual((e["stare"], e["aplicat_t"], e["fata_de_plan_s"]), ("aplicata", e["promis_t"], -29))
        self.assertEqual((s["faza"], s["pas"]), (e["verde"], "verde"))
        self.assertGreater(s["verde_s"], 0)


# m4_5: comanda manuală din Dacia, pe rândurile adevărate ale buclei geamănului. Serverul scrie command.json la clic (cu `timestamp`, ceasul
# calculatorului); aici, cu 0,3 s înaintea deciziei care îl citește.
TS_PRELUARE = CEAS0 + capturi.MANUAL_T - 0.3          # „Da” la preluare: comanda manuală cu faza arătată în confirmare
TS_DIRECTIE = CEAS0 + capturi.DIRECTIE_T - 0.3        # clicul pe „Verde pe Magheru și Lascăr Catargiu”
SECUNDE_MANUAL = 640                                  # și după ieșirea din stare a ecoului lui „Schimbă acum”
FARA_SIM = ("mod", "mod_program", "faza_nume", "comanda_citita_ts", "urmeaza")


def bucla_cu_comenzi(dosar: Path, secunde: int, comenzi: dict, interventii: dict) -> dict:
    """Rândurile adevărate ale buclei geamănului (live_twin.main, scoase și rulate cu `exec`, ca `bucla_adevarata` din
    tests/test_live_twin_canal.py, T29), pe controlerul real: comanda se citește din `command.json`, intervenția din `interventie.json`,
    scrise în `dosar` la secundele date. Întoarce, pe `timp_sim`, starea scrisă: câmpurile pe care pagina le citește în capturi (modul,
    faza, etapa, verdele, pașii din pasi.py și `comanda_citita_ts`, prin `live_twin.stare_pasi`) și cheia `urmeaza`. Ceasul e cel fals al
    hamului: decizia secundei t și starea cu `timp_sim` t au `CEAS0 + t`."""
    cod = {k: compile(v, f"<live_twin.main: {k}>", "eval" if k == "stare" else "exec") for k, v in randurile_buclei().items()}
    ceas = types.SimpleNamespace(acum=CEAS0 - 5)
    ceas.time = lambda: ceas.acum
    ctrl = semafor_martor()
    ns = dict(vars(L))
    ns.update(LIVE=dosar, time=ceas, traci=None, ctrl=ctrl, cmd=None, debit=3000.0, rl=None, rl_pranz=None, rl_lejer=None,
              rl_e13=None, rl_e15=None, plan_cycle=list(PLAN_CYCLE), plan_green=dict(zip(PLAN_CYCLE, PLAN_REFERINTA)), t=0)
    exec(cod["canal"], ns)                       # canal = Canal(time.time()), la ceasul CEAS0 − 5
    stari = {}
    for t in range(secunde):
        if t in comenzi:
            _scrie_json(dosar / "command.json", comenzi[t])
        if t in interventii:
            _scrie_json(dosar / "interventie.json", interventii[t])
        ceas.acum = CEAS0 + t
        exec(cod["comanda"], ns)
        exec(cod["decizie"], ns)
        ctrl.tick()
        ns["t"] += 1
        ceas.acum = CEAS0 + t + 1
        stari[t + 1] = {"timp_sim": t + 1, "mod": ns["mode"], "mod_program": ns["sub"], "faza": ctrl.faza_afisata(),
                        "faza_nume": ctrl.nume_scurta if ctrl.scurta else ctrl.names[ctrl.current], "etapa": ctrl.stage,
                        "verde_s": ctrl.green_time, **L.stare_pasi(ctrl, t + 1, ns["cmd"]), "urmeaza": eval(cod["stare"], ns)}
    return stari


class TestComandaManualaDinDacia(unittest.TestCase):
    """Stările din capturi.MANUAL (m4_5) sunt cele pe care geamănul le scrie când, după „Amână” de la EFECT_T și
    „Schimbă acum” de la SCHIMBA_T, „Da” la preluare scrie în command.json comanda manuală cu faza arătată în
    confirmare (Dacia), citită la decizia MANUAL_T, iar clicul pe „Verde pe Magheru și
    Lascăr Catargiu” scrie comanda manuală cu faza 0, citită la decizia DIRECTIE_T. Adevărul sunt rândurile buclei, rulate pe controlerul
    real. Fiecare câmp se compară, cu eticheta stării: o valoare scrisă din citirea codului, care nu iese din calcul, face testul să cadă și
    se vede care e."""

    @classmethod
    def setUpClass(cls):
        d = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, d, True)
        # aceleași comenzi pe care le trimite pagina la pasul 5 (TestDemonstratiaM4.test_pasii_se_inlantuie): la preluare, faza arătată în
        # confirmare (`fazaDePreluat` = `faza_tinta` a stării de la MANUAL_T, Dacia), apoi direcția (DIRECTIE_FAZA)
        comenzi = {capturi.MANUAL_T: {"mod": "manual", "faza": capturi.EFECT["schimba"][-1][0]["faza_tinta"], "timestamp": TS_PRELUARE},
                   capturi.DIRECTIE_T: {"mod": "manual", "faza": capturi.DIRECTIE_FAZA, "timestamp": TS_DIRECTIE}}
        cls.stari = bucla_cu_comenzi(d, SECUNDE_MANUAL, comenzi, FISIER["schimba"])

    def sim(self, t: int) -> dict:
        return {k: v for k, v in self.stari[t].items() if k not in FARA_SIM}

    def test_starea_de_la_care_porneste(self):
        """Pasul 5 pornește din ultima stare a pasului 3 (EFECT["schimba"], la MANUAL_T): bucla adevărată o scrie la
        fel ca hamul `bucla` (TestEfectulInterventiilor), pe „Planul observat”; confirmarea preluării spune atunci
        „Rămâne faza de acum”, adică Dacia."""
        s, u = capturi.EFECT["schimba"][-1]
        self.assertEqual(s["timp_sim"], capturi.MANUAL_T)
        self.assertEqual(self.sim(capturi.MANUAL_T), s)
        r = self.stari[capturi.MANUAL_T]
        self.assertEqual((r["mod"], r["mod_program"], r["comanda_citita_ts"]), ("program", "plan_observat", None))
        self.assertEqual((r["urmeaza"]["anunt"], r["urmeaza"]["primeste"], r["urmeaza"]["respinsa"]), (u["anunt"], u["primeste"], None))
        e = r["urmeaza"]["interventie"]
        self.assertEqual({k: v for k, v in e.items() if k not in CEAS_ECOU}, {k: v for k, v in u["interventie"].items() if k not in CEAS_ECOU})
        self.assertEqual((s["pas"], s["faza"], s["faza_tinta"]), ("verde", 1, 1))
        self.assertEqual(capturi.DIRECTIE_T, capturi.MANUAL_T + 1)              # direcția, apăsată pe prima stare de după preluare

    def test_starile_comenzii_manuale(self):
        ecou = self.stari[capturi.MANUAL_T]["urmeaza"]["interventie"]
        for grup, ts, citita in (("preluare", TS_PRELUARE, capturi.MANUAL_T), ("directie", TS_DIRECTIE, capturi.DIRECTIE_T)):
            self.assertTrue(capturi.MANUAL[grup], grup)
            self.assertEqual(capturi.MANUAL[grup][0][0]["timp_sim"], citita + 1, grup)          # prima stare scrisă după citire
            for s, u in capturi.MANUAL[grup]:
                t = s["timp_sim"]
                r = self.stari[t]
                self.assertEqual(s, self.sim(t), (grup, t))
                self.assertEqual((r["mod"], r["mod_program"], r["comanda_citita_ts"]), ("manual", None, ts), (grup, t))
                self.assertEqual(capturi.fazele()[s["faza"]], r["faza_nume"], (grup, t))       # faza_nume (__FAZE), ca în geamăn
                self.assertEqual(set(u), set(C.CHEI_STARE), (grup, t))
                for k in ("anunt", "primeste", "respinsa"):
                    self.assertEqual(u[k], r["urmeaza"][k], (grup, t, k))
                # ecoul lui „Schimbă acum”: același cu cel din ultima stare a pasului 3, cu ceas cu tot (MANUAL_JS îl copiază de acolo)
                self.assertEqual(u["interventie"], capturi.EFECT["schimba"][-1][1]["interventie"], (grup, t))
                self.assertEqual(r["urmeaza"]["interventie"], ecou, (grup, t))

    def test_ce_se_vede(self):
        """Ce spune pagina din aceste stări: preluarea e aplicată din prima stare (Dacia pe verde, în comandă manuală); direcția cerută e alta
        decât faza de acum (deci nu „… e deja activă.”), iar verdele ei vine la penultima stare, primul verde pe Magheru și Lascăr Catargiu
        de după citire, la secunda anunțată din prima stare de după citire; ultima stare are 1 s de verde."""
        ((s0, _),) = capturi.MANUAL["preluare"]
        self.assertEqual((s0["faza"], s0["pas"]), (1, "verde"))
        directie = [s for s, _ in capturi.MANUAL["directie"]]
        self.assertEqual([s["pas"] for s in directie], ["verde", "degajare", "galben", "verde", "verde"])
        self.assertEqual([s["faza"] for s in directie], [1, 1, 1, 0, 0])
        verzi = [t for t in range(capturi.DIRECTIE_T + 1, SECUNDE_MANUAL + 1) if self.stari[t]["faza"] == 0 and self.stari[t]["pas"] == "verde"]
        self.assertEqual(verzi[0], directie[-2]["timp_sim"])                  # „Aplicat la …: Verde pe Magheru și Lascăr Catargiu.”
        self.assertEqual((directie[-1]["timp_sim"], directie[-1]["verde_s"]), (verzi[0] + 1, 1))
        self.assertEqual(directie[0]["timp_sim"] + directie[0]["pana_la_faza_s"][0], verzi[0])
        # până la ultima stare a capturii, ecoul lui „Schimbă acum” e încă în stare (iese la aplicat_t + ECOU_APLICAT_S)
        iese = capturi.EFECT["schimba"][-1][1]["interventie"]["aplicat_t"] + C.ECOU_APLICAT_S
        self.assertLess(directie[-1]["timp_sim"], iese)
        self.assertIsNotNone(self.stari[iese - 1]["urmeaza"]["interventie"])
        self.assertIsNone(self.stari[iese]["urmeaza"]["interventie"])


def marime_png(f: Path) -> tuple[int, int]:
    return struct.unpack(">II", f.read_bytes()[16:24])


@unittest.skipUnless(Path(capturi.CHROME).exists(), "Chrome nu e instalat aici")
class TestInChrome(Temporar):
    """Starea „aplicată”, o dată pe fiecare versiune a paginii, la scara 2 și cu ceasul fixat: imaginea și textul ei."""
    # la sfârșitul stării, ceasul paginii, scris în pagină: Date() fără new, new Date() fără argumente și cu ele, Date.now()
    PROBA_CEAS = (' document.body.append(" __ceas "+[typeof Date(), Date()===new Date().toString(), new Date().getTime(), new Date(5).getTime(), '
                  'Date.now(), new Date() instanceof Date, Date.UTC(1970,0,1), Date.parse("1970-01-01T00:00:01Z")].join(" ")); ')
    # pe pagina de acum, „Ultimele comenzi” stă în „Detalii”, închis, deci nu intră în textul vizibil: rândurile listei, scrise în pagină
    PROBA_ISTORIC = (' document.body.append(" __istoric "+[...document.querySelectorAll("#istoric-lista li")].map(l=>l.textContent).join(" | ")'
                     '+" "); ')

    def captura(self, versiune: str) -> tuple[tuple[int, int], str]:
        png, text = self.d / f"{versiune}.png", self.d / f"{versiune}.txt"
        cod = capturi.PREZENTARE["comanda_aplicata"] + (self.PROBA_ISTORIC if versiune == "curent" else "") + self.PROBA_CEAS
        self.assertTrue(capturi.randeaza(sursa(versiune), cod, png, 1366, 700, text=text, ceas=CEAS, scara=2))
        self.assertNotIn(bytes([13, 13]), text.read_bytes())                   # fără rânduri dublate
        return marime_png(png), text.read_text(encoding="utf-8")

    def test_ceasul_si_scara(self):
        marime, acum = self.captura("curent")
        self.assertEqual(marime, (2732, 1400))                                 # de două ori 1366×700
        self.assertIn("Aplicat la 08:30:00: Verde pe Bd. Dacia, est și vest.", acum)     # ora din bandă, a ceasului fixat
        self.assertIn("__istoric ", acum)
        istoric = acum.split("__istoric ", 1)[1].split("__ceas", 1)[0]
        self.assertIn("08:29:11 · Verde pe Bd. Dacia, est și vest: aplicată", istoric)  # comanda, cu 49 s înaintea ceasului, rescrisă după mutare
        self.assertNotIn("08:29:11 · Verde pe Bd. Dacia, est și vest", acum.split("__istoric ", 1)[0])  # „Detalii”, închis la pornire
        self.assertNotIn(chr(10) + "08:30:00" + chr(10), acum)                # pagina de acum n-are ceasul din antet
        marime, inainte = self.captura("m2")
        self.assertEqual(marime, (2732, 1400))
        self.assertIn("08:29:11 · Verde pe Bd. Dacia, est și vest: neaplicată", inainte)  # pagina de la M2 renunță după 30 s
        self.assertNotIn("Aplicat la", inainte)
        self.assertIn(chr(10) + "08:30:00" + chr(10), inainte)                # ceasul din antet, la M2
        ms = int(CEAS) * 1000
        for text in (acum, inainte):
            self.assertIn(f"__ceas string true {ms} 5 {ms} true 0 1000", text) # Date() fără new nu oprește scriptul stării


@unittest.skipUnless(Path(capturi.CHROME).exists(), "Chrome nu e instalat aici")
class TestEfectulInChrome(Temporar):
    """m4_2–m4_6, la 1536 × 730, cu ceasul fixat: textul scris de pagină după starea de după aplicare, nu „Cerere primită”."""
    def text(self, nume: str) -> str:
        png, text = self.d / f"{nume}.png", self.d / f"{nume}.txt"
        self.assertTrue(capturi.randeaza(sursa(), capturi.DEMONSTRATIE[nume], png, 1536, 730, text=text, ceas=CEAS))
        self.assertEqual(marime_png(png), (1536, 730))
        return text.read_text(encoding="utf-8")

    def comun(self, t: str) -> None:
        for vechi in ("Cerere primită", "Așteptăm simularea", "Se trimite", "nu s-a putut", "n-a citit", "Nu știm"):
            self.assertNotIn(vechi, t)

    def test_amana(self):
        t = self.text("m4_2_amana")
        self.comun(t)
        self.assertIn("Se aplică „Amână”: verdele următor vine cu 15\u00a0s mai târziu.", t)
        self.assertIn("peste ≈55\u00a0s.", t)                                # anunțul mutat: 41 s, apoi 15 s mai târziu, cu 1 s trecută
        self.assertNotIn("peste ≈41\u00a0s", t)
        self.assertIn("Nu se mai poate amâna", t)                            # în locul butonului folosit
        self.assertNotIn("Amână cu", t)
        self.assertIn("Schimbă acum", t)
        # pașii 3–7 pornesc din saltul pasului 2: subsolul spune sfertul ales (09:00), nu pe cel al ceasului (08:30)
        self.assertIn("Trafic: după numărătorile camerei, 8.11.2026, 09:00–09:15.", t)
        self.assertNotIn("08:30–08:45", t)

    def test_schimba(self):
        t = self.text("m4_3_schimba")
        self.comun(t)
        # ora clicului pe „Schimbă acum” (ceasul fixat + 1 s, pe starea amânării) + 11 s simulate, la viteza 1;
        # 29 s față de verdele planului (629), nu față de cel amânat
        self.assertIn("Aplicat la 08:30:12: „Schimbă acum”, cu 29\u00a0s mai devreme decât în plan.", t)
        self.assertNotIn("08:30:11", t)
        self.assertNotIn("Se aplică", t)
        self.assertIn("peste ≈60\u00a0s.", t)                                # anunțul de după: verdele următor, al Magheru–Catargiu
        self.assertIn("Amână cu 15\u00a0s", t)

    def test_manual_confirmare(self):
        """Din pasul 3: confirmarea preluării, pe verdele Daciei, iar rândul „Aplicat la …” al lui „Schimbă acum” rămâne."""
        t = self.text("m4_4_manual_confirmare")
        self.comun(t)
        self.assertIn("Preluați comanda manuală de la „Planul observat”? Rămâne faza de acum, până alegeți alta.", t)
        self.assertIn("Aplicat la 08:30:12: „Schimbă acum”", t)

    def test_manual_directie(self):
        """Din pasul 4: „Da”, apoi direcția fără „● acum”: verdele pe Magheru și Lascăr Catargiu, aplicat la ceasul fixat plus secundele
        simulate de la EFECT_T (588 → 621: 33 s), nu „… e deja activă.”; în panou, drumul înapoi la „Planul observat”."""
        t = self.text("m4_5_manual_directie")
        self.comun(t)
        self.assertIn("Aplicat la 08:30:33: Verde pe Magheru și Lascăr Catargiu.", t)
        for nu in ("e deja activă", "Verde pe Bd. Dacia, est și vest.", "Conducerea a trecut"):
            self.assertNotIn(nu, t)
        self.assertIn("Revino la „Planul observat”", t)

    def test_revenire(self):
        """Din pasul 5: confirmarea predării, sub rândul „Aplicat la …” al direcției; comanda a fost dată de aici, deci nu „Conducerea a trecut”."""
        t = self.text("m4_6_revenire")
        self.comun(t)
        self.assertIn("Predați conducerea de la „Comandă manuală” către „Planul observat”", t)
        self.assertIn("Aplicat la 08:30:33: Verde pe Magheru și Lascăr Catargiu.", t)
        self.assertNotIn("Conducerea a trecut", t)

    def test_detalii_cu_cozile_potrivite(self):
        """Pasul 8: „Acum: …” e chiar totalul cozilor din „Semaforul, în cifre” (suma celor patru brațe), între cel mai puțin și cel mai
        mult; verdele de acum e cel al stării de la EFECT_T, din care vine anunțul „peste ≈41 s”."""
        t = self.text("m4_8_detalii")
        self.comun(t)
        self.assertIn("Acum: 41 de vehicule oprite în total, pe toate străzile; cel mai mult: 49, cel mai puțin: 33, "
                      "în ultimele 10\u00a0min. Pentru fiecare stradă, vedeți schema.", t)    # zece minute
        self.assertNotIn("3\u00a0min 15\u00a0s", t)
        self.assertIn("Vehicule oprite la semafor: Lascăr Catargiu 12 · Dacia est 5 · Magheru 3 · Dacia vest 21;", t)
        self.assertIn("Cea mai lungă coadă: Dacia vest (21).", t)
        self.assertIn("e verde de 36\u00a0s", t)
        self.assertIn("peste ≈41\u00a0s.", t)
        self.assertNotIn("Acum: 7 vehicule", t)


@unittest.skipUnless(Path(capturi.CHROME).exists(), "Chrome nu e instalat aici")
class TestCerereaInChrome(Temporar):
    """La 1536 × 730, cu ceasul prezentării M5 (CEAS_M5, 08:10): subsolul spune sfertul zilei redate, iar „Detalii” (pasul 8) arată
    cererea folosită în simulare, cu cifrele tabelului publicat și banda sferturilor, cu „acum” pe a cincea bară."""
    # banda e SVG: starea ei se scrie în pagină (ascunsă, barele, bara de acum, etichetele, aria-label)
    PROBA_BANDA = (' { const b=document.getElementById("banda-cerere"), r=[...b.querySelectorAll("rect")]; '
                   'document.body.append(" __banda "+[b.hasAttribute("hidden"), r.length, r.findIndex(x=>x.getAttribute("fill")=="#1d5fa8"), '
                   '[...b.querySelectorAll("text")].map(x=>x.textContent).join("|"), b.getAttribute("aria-label")].join(" ; ")+" __gata "); } ')

    def text(self, cod: str, nume: str) -> str:
        png, text = self.d / f"{nume}.png", self.d / f"{nume}.txt"
        self.assertTrue(capturi.randeaza(sursa(), cod, png, 1536, 730, text=text, ceas=CEAS_M5, fara_focus=True))
        self.assertEqual(marime_png(png), (1536, 730))
        return text.read_text(encoding="utf-8")

    def test_detalii_cu_cererea_zilei(self):
        t = self.text(capturi.DEMONSTRATIE["m4_8_detalii"] + self.PROBA_BANDA, "detalii")
        self.assertIn("Trafic din numărătorile camerei, folosit în simulare", t)
        self.assertIn("Sfertul 08:00–08:15 din 8.11.2026, cu factorii de corecție. Simularea nu e validată față de cameră.", t)
        self.assertIn("Trafic: după numărătorile camerei, 8.11.2026, 08:00–08:15.", t)
        c = capturi.cerere_capturii(CEAS_M5)
        for numar in (c["intrari"]["magheru"], c["intrari"]["catargiu"], c["iesiri"]["catargiu"], c["pietoni_h"]):   # din tabelul publicat
            self.assertRegex(t, numarul_paginii(numar))
        self.assertIn("Pietoni în simulare", t)
        self.assertIn("pe toate trecerile", t)
        for nu in ("Nu sunt date ale simulării", "Colectarea s-a încheiat", "Ultimele valori", "Trafic măsurat de cameră", "nefolosit"):
            self.assertNotIn(nu, t)
        banda = t.split("__banda ", 1)[1].split(" __gata", 1)[0].split(" ; ")
        self.assertEqual(banda[:4], ["false", str((_B - _A) // 900), "4", f"{FER}|acum|profilul"])
        self.assertRegex(banda[4], rf"^Cererea pe sferturi de oră, {FER}: acum 08:00–08:15, 1\.?482 vehicule/oră; "
                                   r"profilul de referință: 2\.?060\.$")

    def test_prima_vedere_cu_subsolul_sfertului(self):
        """Fără „Detalii” deschise, cererea se vede doar în subsol: un singur text despre sursa traficului."""
        t = self.text(capturi.DEMONSTRATIE["m4_1_pornire"], "pornire")
        self.assertEqual(t.count("Trafic: după numărătorile camerei, 8.11.2026, 08:00–08:15."), 1)
        for nu in ("Trafic din numărătorile camerei", "profil de referință (", "Sfertul 08:00"):
            self.assertNotIn(nu, t)


@unittest.skipUnless(Path(capturi.CHROME).exists(), "Chrome nu e instalat aici")
class TestSaltInChrome(Temporar):
    """La 1536 × 730, cu ceasul prezentării M5 (CEAS_M5, 08:10): pasul 2 („Detalii” cu țintele și îndemnul, apoi ecoul saltului la 09:00),
    pașii 3–7 pe cererea sfertului 09:00 (subsolul lui), capturile auxiliare pe sfertul ceasului; două rulări ale lui --demonstratie, pe
    pașii 1 și 2, dau aceleași texte și același stari.json, cu cutiile din „Detalii”."""
    PROBA_BANDA = TestCerereaInChrome.PROBA_BANDA

    def text(self, cod: str, nume: str) -> str:
        png, text = self.d / f"{nume}.png", self.d / f"{nume}.txt"
        self.assertTrue(capturi.randeaza(sursa(), cod, png, 1536, 730, text=text, ceas=CEAS_M5, fara_focus=True))
        return text.read_text(encoding="utf-8")

    def test_pasul_2(self):
        t = self.text(capturi.DEMONSTRATIE["m5_2_detalii"] + self.PROBA_BANDA, "detalii")
        self.assertIn("Clic pe bara unui sfert: simularea primește cererea lui.", t)
        self.assertIn("Trafic: după numărătorile camerei, 8.11.2026, 08:00–08:15.", t)
        self.assertEqual(t.split("__banda ", 1)[1].split(" ; ")[2], "4")              # „acum” pe 08:00
        s = self.text(capturi.DEMONSTRATIE["m5_2_salt"] + self.PROBA_BANDA, "salt")
        self.assertIn("Aplicat la 08:10:00: cererea sfertului 09:00–09:15.", s)
        self.assertIn("Sfertul 09:00–09:15 din 8.11.2026, cu factorii de corecție.", s)
        self.assertIn("Trafic: după numărătorile camerei, 8.11.2026, 09:00–09:15.", s)
        self.assertEqual(s.split("__banda ", 1)[1].split(" ; ")[2], "8")              # „acum” pe 09:00
        c = capturi.cerere_saltului(CEAS_M5)
        for numar in (c["intrari"]["magheru"], c["iesiri"]["catargiu"], c["pietoni_h"]):
            self.assertRegex(s, numarul_paginii(numar))
        for nu in ("Se aplică cererea", "Nu s-a aplicat", "nu a răspuns", "traficul real", "reproduce", "prognoz"):
            self.assertNotIn(nu, s)

    def test_pasii_de_dupa_salt(self):
        t = self.text(capturi.DEMONSTRATIE["m4_3_schimba"], "schimba")
        self.assertIn("Trafic: după numărătorile camerei, 8.11.2026, 09:00–09:15.", t)
        self.assertIn("Aplicat la 08:10:12: „Schimbă acum”, cu 29\u00a0s mai devreme decât în plan.", t)
        a = self.text(capturi.DEMONSTRATIE["m4_8_detalii"], "auxiliar")
        self.assertIn("Trafic: după numărătorile camerei, 8.11.2026, 08:00–08:15.", a)

    PROBA_GEOMETRIE = (' { const b=document.getElementById("banda-cerere"), T=[...b.querySelectorAll("text")], A=T.find(x=>x.textContent=="acum"), '
                       'F=T.find(x=>x.textContent.includes("–")), q=A.getBBox(), f=F.getBoundingClientRect(), '
                       'S=[...document.querySelectorAll("#banda-sferturi .sfert")].map(x=>x.getBoundingClientRect().bottom); '
                       'document.body.append(" __geom "+JSON.stringify({linia:+b.querySelector("line").getAttribute("y1"),acum:[q.y,q.height],'
                       'tinte_jos:Math.max(...S),fereastra:[f.top,f.bottom],'
                       'ivl:[...document.querySelectorAll("#deb-nota .ivl")].map(x=>x.getClientRects().length)})+" __gata "); } ')

    def test_geometria_benzii_si_a_notei(self):
        """Pe datele publicate (bara de acum, 08:00, sub linia profilului; apoi 09:00, deasupra ei), la 1536 × 700 și × 730: linia punctată a
        profilului nu trece prin eticheta „acum”; țintele nu acoperă eticheta ferestrei, de sub bare; intervalul din „Aplicat la …” stă pe
        un singur rând."""
        for h in (700, 730):
            for nume in ("m5_2_detalii", "m5_2_salt"):
                with self.subTest(h=h, stare=nume):
                    png, text = self.d / f"geom_{nume}_{h}.png", self.d / f"geom_{nume}_{h}.txt"
                    self.assertTrue(capturi.randeaza(sursa(), capturi.DEMONSTRATIE[nume] + self.PROBA_GEOMETRIE, png, 1536, h, text=text,
                                                     ceas=CEAS_M5, fara_focus=True))
                    g = json.loads(text.read_text(encoding="utf-8").split("__geom ", 1)[1].split(" __gata", 1)[0])
                    y, hh = g["acum"]
                    self.assertFalse(y <= g["linia"] <= y + hh, g)
                    self.assertLessEqual(g["tinte_jos"], (g["fereastra"][0] + g["fereastra"][1]) / 2, g)
                    self.assertEqual(g["ivl"], [1] if nume == "m5_2_salt" else [], g)

    def test_doua_rulari_la_fel(self):
        pasi_12 = {n: capturi.DEMONSTRATIE[n] for n in ("m4_1_pornire", "m5_2_detalii", "m5_2_salt")}
        iesiri = []
        for k in (1, 2):
            out = self.d / f"rulare{k}"
            with mock.patch.object(capturi, "DEMONSTRATIE", pasi_12), contextlib.redirect_stdout(io.StringIO()):
                capturi.main(["--demonstratie", "--ceas", "2026-12-06 08:10:00", "--out", str(out)])
            iesiri.append(out)
        a, b = iesiri
        for f in ("stari.json", "m4_1_pornire.txt", "m5_2_detalii.txt", "m5_2_salt.txt"):
            self.assertEqual((a / f).read_bytes(), (b / f).read_bytes(), f)
        self.assertEqual(sorted(x.name for x in a.iterdir()), sorted(x.name for x in b.iterdir()))
        self.assertFalse(list(a.glob("*.cutii.json")))                           # fișierele de lucru ale cutiilor nu rămân
        r = json.loads((a / "stari.json").read_text(encoding="utf-8"))
        self.assertEqual(set(r["cutii"]), {"m5_2_detalii", "m5_2_salt"})
        for nume, cutii in r["cutii"].items():
            self.assertEqual(set(cutii), set(capturi.CUTII), nume)
            loc, deb = cutii["#banda-loc"], cutii["#p-deb"]
            self.assertGreaterEqual(loc[2], 250, nume)                             # zece ținte de cel puțin 25 px
            self.assertTrue(deb[0] <= loc[0] and loc[0] + loc[2] <= deb[0] + deb[2] and deb[1] <= loc[1], (nume, cutii))
            self.assertLessEqual(deb[1] + deb[3], 730, nume)
        self.assertEqual(r["pasi"][1], {"pas": 2, "eticheta": "Cererea unui sfert", "stari": ["m5_2_detalii", "m5_2_salt"]})

if __name__ == "__main__":
    unittest.main()
