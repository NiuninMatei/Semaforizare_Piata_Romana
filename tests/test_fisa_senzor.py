"""Teste pentru fișa senzorului (`romana.vision.fisa_senzor`, § 4.6): jurnale sintetice mici, scrise într-un dosar temporar
cu aceleași funcții ca în colectare (rândul de minut și evenimentele vegherii, golurile paznicului, numărătorile), plus o
probă opțională pe jurnalele reale, la tăietura inventarului pentru M2, la cea din 14.11 și la încheierea colectării (se
sare dacă jurnalele lipsesc). Jurnalele reale se iau din depozit ori, cu variabila ROMANA_JURNALE, din rădăcina altei copii
a lui (cea care a colectat), ca proba să ruleze și din copia de lucru.

Rulare:  set PYTHONPATH=src && python -m unittest tests.test_fisa_senzor
"""
import contextlib
import copy
import csv
import hashlib
import io
import json
import math
import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from romana import lant_zilnic
from romana.common import ROOT
from romana.vision import fisa_senzor as fs
from romana.vision import veghe
from romana.vision.od_counter import write_csv
from romana.vision.paznic import scrie_repornire
from romana.vision.veghe import CSV_CAP, _eveniment

# Numele programului colectării, din bucăți: paznicul ia drept o colectare posibilă orice proces care îl pomenește întreg.
PROG = "run" + "_vision"


def Z(zi: int, h: int, m: int = 0, s: int = 0) -> float:
    """O oră din iunie 2026 (fără schimbare de oră în preajmă), ca marcaj de timp local."""
    return datetime(2026, 6, zi, h, m, s).timestamp()


START = Z(10, 8, 0, 30)          # pornirea manuală a colectării (viziune_2026-06-10.log)
CUT = Z(12, 5, 0, 30)
G1 = (Z(10, 12, 0, 20), Z(10, 12, 10, 40))     # oprire anunțată
G2 = (Z(11, 3, 0, 10), Z(11, 3, 3, 30))        # cădere neprevăzută
NASTERI = {"viziune_2026-06-01.log": Z(1, 10),                 # o colectare mai veche, încheiată
           "viziune_2026-06-10.log": START,
           "viziune_2026-06-10_121008.log": Z(10, 12, 10, 8),  # pornită de paznic (numită în nota pornirii)
           "viziune_2026-06-11_030213.log": Z(11, 3, 2, 13)}   # pornită de paznic, nenumită: în golul G2
# pauzele, pe rândul în care le scrie veghea: (începutul, durata)
EVENIMENTE = {Z(10, 9, 31): [(Z(10, 9, 30, 5), 25)],
              Z(10, 10, 16): [(Z(10, 10, 14, 50), 40), (Z(10, 10, 15, 30), 35)],   # lipite: un cadru la 10:15:30
              Z(10, 12, 12): [(Z(10, 12, 0, 15), 20)],                              # atinge golul G1: nu se numără
              Z(10, 14, 3): [(Z(10, 14, 0, 50), 75)],                               # acoperă minutul 14:01
              Z(11, 0, 0): [(Z(10, 23, 59, 50), 20)],                               # începută înainte de miezul nopții
              Z(12, 5, 1): [(Z(12, 5, 0, 20), 30)],                                 # peste tăietură: 10 s înaintea ei
              Z(12, 5, 2): [(Z(12, 5, 1, 10), 12)]}                                 # după tăietură
VECHI = {Z(10, 14, 1): 12.0, Z(10, 14, 2): 70.0}    # rânduri scrise în timpul pauzei lungi: starea veche, fps-ul vechi


def contor(t: float) -> int:
    """Contorul de reconectări al colectării la minutul t: fiecare rulare îl ia de la 0."""
    if t < G1[0]:
        return 0 if t < Z(10, 9, 31) else 1 if t == Z(10, 9, 31) else 3 if t < Z(10, 11) else 4
    if t < G2[0]:
        return 0 if t < Z(10, 18) else 2
    return 1


def minute_veghe() -> list[float]:
    """Minutele cu rând: veghea se oprește odată cu colectarea și sare un minut (alunecarea buclei la 16:30)."""
    out, t = [], Z(10, 8, 2)
    while t <= Z(12, 5, 3):
        if not (Z(10, 12) <= t <= Z(10, 12, 11) or Z(11, 3) <= t <= Z(11, 3, 4) or t == Z(10, 16, 30)):
            out.append(t)
        t += 60
    return out


def scrie_veghe(f: Path) -> None:
    playlist = {"citiri": [{"ultimul_segment_in_urma_s": 2.0}, {"ultimul_segment_in_urma_s": 7.5}], "avanseaza": True}
    with open(f, "w", newline="", encoding="utf-8") as fo:
        w = csv.writer(fo)
        w.writerow(CSV_CAP)
        for t in minute_veghe():
            r = dict.fromkeys(CSV_CAP, "")
            r.update(ora=datetime.fromtimestamp(t).strftime("%Y-%m-%d %H:%M"),
                     fps=9.9 if t in VECHI else (5.5 if int(t // 60) % 3 == 0 else 6.0),
                     varsta_stare_s=VECHI.get(t, 0.6), reconectari=contor(t), episoade_flux_30min=0, pauze_5min=0,
                     urmarite=40, pasi=60000, traiectorii=1900, in_miscare=900, oprite=200, fara_traiectorii_s=0,
                     evenimente="; ".join(_eveniment(e, playlist, "rețea: 700 kB/s înainte; CPU: 30%")
                                          for e in EVENIMENTE.get(t, [])))
            w.writerow([r[c] for c in CSV_CAP])


PAZNIC = {
    "paznic_2026-06-10.log": [
        "2026-06-10T08:01:00 paznic pornit, până la 2026-06-20T09:00:00: program -m romana.vision.x",
        "2026-06-10T08:01:00 în regulă: 2 procese, o colectare, starea are 0 s",
        "2026-06-10T11:59:50 oprire anunțată (fara_repornire): nu repornesc nimic",
        "2026-06-10T12:09:05 procesul nu se vede (verificarea 1 din 2): mai aștept",
        "2026-06-10T12:10:05 repornire, încercarea 1: procesul lipsește",
        f"2026-06-10T12:10:08 {PROG} pornit: lansatorul are PID 4321; jurnale viziune_2026-06-10_121008.log, "
        "viziune_2026-06-10_121008.err; ultima dovadă de viață 2026-06-10T12:00:20",
        "2026-06-10T12:11:08 jurnalul zilei crește: prima traiectorie nouă la 2026-06-10T12:10:40"],
    "paznic_2026-06-11.log": [
        "2026-06-11T02:40:00 oprire anunțată (fara_repornire): nu repornesc nimic",      # prea veche pentru G2
        "2026-06-11T03:01:10 procesul nu se vede (verificarea 1 din 2): mai aștept",
        "2026-06-11T03:02:10 repornire, încercarea 1: procesul lipsește (ultimele erori: x)",
        "Traceback (most recent call last):",                                             # rând fără oră: se sare
        "2026-06-11T03:04:10 jurnalul zilei crește: prima traiectorie nouă la 2026-06-11T03:03:30"]}


def stare_lant(zi: str, pornit: str, rezultat: str, pasi: dict) -> dict:
    return {"zi": zi, "pornit": pornit, "rezultat": rezultat,
            "pasi": {n: {"cod": c, "inceput": a, "sfarsit": b, "comanda": ["python", "-m", n]}
                     for n, (c, a, b) in pasi.items()}}


def interval(dosar: Path, a: float, b: float, intrari: dict, pietoni: int = 0) -> None:
    write_csv({"start": a, "end": b, "od": {}, "in": intrari, "out": {},
               "pietoni": {("magheru", "trecere_magheru"): pietoni} if pietoni else {}}, dosar)


def construieste(d: Path) -> dict:
    """Jurnalele scenariului, în dosarul d; întoarce dosarele pentru `fisa`."""
    loguri, lant, cor, num = d / "logs", d / "lant", d / "lant_cor", d / "counts"
    for x in (loguri, lant, cor, num):
        x.mkdir()
    scrie_veghe(loguri / "veghe_2026-06-10.csv")
    for g in (G1, G2):
        scrie_repornire(loguri, *g)
    for nume, randuri in PAZNIC.items():
        (loguri / nume).write_text("\n".join(randuri) + "\n", encoding="utf-8")
    for nume in NASTERI:
        (loguri / nume).write_text("", encoding="utf-8")
    # (dosarul, ziua, rezultatul, pașii: numele → (codul, începutul, sfârșitul)); lant_cor nu are ziua 2026-06-11. Zilele
    # 10 și 11.06 au renumărarea încheiată (pasul recount, cu codul 0); ziua de 12.06, a tăieturii, nu
    for dosar, zi, rezultat, pasi in (
            (lant, "2026-06-01", "gata", {"a": (0, "2026-06-02T00:15:00", "2026-06-02T01:00:00")}),   # de dinainte
            (lant, "2026-06-10", "gata", {"a": (0, "2026-06-11T00:15:00", "2026-06-11T00:40:00"),
                                          "recount": (0, "2026-06-11T00:40:00", "2026-06-11T00:50:00"),
                                          "b": (0, "2026-06-11T00:50:00", "2026-06-11T01:30:00")}),
            (lant, "2026-06-11", "cu_esecuri: b", {"a": (0, "2026-06-12T00:15:00", "2026-06-12T00:30:00"),
                                                   "recount": (0, "2026-06-12T00:30:00", "2026-06-12T00:40:00"),
                                                   "b": (1, "2026-06-12T00:40:00", "2026-06-12T02:00:00")}),
            (cor, "2026-06-10", "gata", {"a": (0, "2026-06-11T03:30:00", "2026-06-11T04:10:00")})):
        (dosar / zi).mkdir()
        continut = stare_lant(zi, min(a for _, a, _ in pasi.values()), rezultat, pasi)
        (dosar / zi / "stare.json").write_text(json.dumps(continut, ensure_ascii=False), encoding="utf-8")
    interval(num, Z(10, 7), Z(10, 7, 10), {("magheru", "passenger"): 5}, 3)          # proba de dinaintea începutului
    interval(num, Z(10, 8), Z(10, 8, 15), {("magheru", "passenger"): 100, ("dacia_est", "bus"): 5}, 7)
    interval(num, Z(10, 8, 15), Z(10, 8, 30), {("magheru", "passenger"): 120, ("dacia_vest", "truck"): 3,
                                                ("catargiu", "bicycle"): 1}, 10)
    interval(num, Z(10, 12), G1[0], {("magheru", "passenger"): 2})                    # sfertul tăiat de oprire
    interval(num, Z(10, 23, 45), Z(11, 0), {("dacia_est", "motorcycle"): 2})
    interval(num, Z(11, 0), Z(11, 0, 15), {("magheru", "passenger"): 30}, 1)
    interval(num, Z(12, 4, 45), Z(12, 5), {("magheru", "passenger"): 40})
    interval(num, Z(12, 5), Z(12, 5, 15), {("magheru", "passenger"): 50}, 4)          # se încheie după tăietură
    return {"loguri": loguri, "dosar_numaratori": num,
            "lanturi": {"lant": (lant, fs.LANTURI["lant"][1]), "lant_cor": (cor, fs.LANTURI["lant_cor"][1])}}


class TestScenariu(unittest.TestCase):
    """Două zile sintetice: o pornire manuală, o oprire anunțată, o cădere, pauze, reconectări, lanțuri și numărători."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.d = Path(cls.tmp.name)
        cls.dosare = construieste(cls.d)
        cls.f = fs.fisa(CUT, nastere=lambda p: NASTERI.get(p.name), **cls.dosare)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_inceputul_e_ultima_pornire_care_nu_e_o_repornire(self):
        self.assertEqual(self.f["inceput"], "2026-06-10T08:00:30")
        self.assertIn("viziune_2026-06-10.log", self.f["sursa_inceputului"])
        self.assertEqual(self.f["durata"]["ore"], round((CUT - START) / 3600, 2))

    def test_opririle_anuntate_si_caderile(self):
        o = self.f["opriri"]
        self.assertEqual((o["anuntate"], o["caderi_neprevazute"], o["durata_s"]), (1, 1, 620 + 200))
        self.assertEqual([x["anuntata"] for x in o["lista"]], [True, False])
        self.assertEqual(o["lista"][1]["motivul_repornirii"], "procesul lipsește (ultimele erori: x)")
        self.assertEqual(self.f["reporniri_paznic"]["numar"], 2)

    def test_pauzele(self):
        p = self.f["pauze"]
        self.assertEqual((p["numar"], p["durata_s"], p["cea_mai_lunga_s"]), (6, 25 + 40 + 35 + 75 + 20 + 10, 75))
        inceputuri = [x["inceput"] for x in p["lista"]]
        self.assertIn("2026-06-10T23:59:50", inceputuri)              # ziua de dinaintea rândului
        self.assertNotIn("2026-06-10T12:00:15", inceputuri)           # ține de oprirea G1
        self.assertNotIn("2026-06-12T05:01:10", inceputuri)           # după tăietură

    def test_minutele_fara_cadre(self):
        m = self.f["minute"]
        self.assertEqual(m["intregi"], math.floor(CUT / 60) - math.ceil(START / 60))
        # G1: 12:01–12:09; G2: 03:01–03:02; pauza lungă: 14:01; cele două pauze lipite au un cadru la 10:15:30
        self.assertEqual(m["fara_cadre"], 9 + 2 + 1)
        self.assertEqual(m["cu_cadre"], m["intregi"] - 12)
        self.assertAlmostEqual(self.f["timp"]["pondere_colectare_pornita"], round(1 - 820 / (CUT - START), 5))

    def test_cadrele_pe_secunda_doar_cu_starea_proaspata(self):
        c = self.f["cadre_pe_secunda"]
        in_fereastra = [t for t in minute_veghe() if t >= START and t + 60 <= CUT]
        self.assertEqual(self.f["veghe"]["randuri"], len(in_fereastra))
        self.assertEqual(c["randuri"], len(in_fereastra) - len(VECHI))
        self.assertEqual((c["mediana"], c["maxim"]), (6.0, 6.0))
        # niciun minut cu rată mică (rândurile scrise în pauza lungă au 9,9, cu starea veche): fără ele, la fel
        self.assertEqual(c["fara_rata_mica"], {"mediana": c["mediana"], "media": c["media"], "randuri": c["randuri"]})
        self.assertEqual(self.f["rata_mica"], {"prag_fps": fs.PRAG_FPS, "minute": 0, "pe_zile": {},
                                               "fara_citire": {"minute": 0, "alerte": 0}})
        self.assertEqual(self.f["vehicule"]["sferturi_rata_mica"], {"numar": 0, "vehicule": 0, "lista": []})
        self.assertIsNone(self.f["inchidere"])

    def test_reconectarile_pe_toate_rularile(self):
        r = self.f["reconectari"]
        # rularea 1: +1, +2 (un episod), +1; rularea 2: +2; rularea 3: +1 chiar de la primul rând (lângă golul G2)
        self.assertEqual((r["cresteri_contor"], r["episoade"], r["refacute_singure"]), (7, 4, 3))
        self.assertEqual([e["cresteri"] for e in r["lista"]], [3, 1, 2, 1])
        self.assertIn("| Reconectări la fluxul camerei | 4 episoade (7 creșteri ale contorului) |", fs.tabel_md(self.f))
        # de la 20 încolo, cu „de” (ca la fișa de închidere: 33 de episoade, 174 de creșteri)
        f = copy.deepcopy(self.f)
        f["reconectari"].update(episoade=33, cresteri_contor=174)
        self.assertIn("| Reconectări la fluxul camerei | 33 de episoade (174 de creșteri ale contorului) |", fs.tabel_md(f))
        self.assertIn("  reconectări la fluxul camerei  33 de episoade (174 de creșteri ale contorului)", fs.rezumat(f))

    def test_lanturile_de_noapte(self):
        lt = self.f["lanturi"]
        self.assertEqual((lt["lant"]["asteptate"], lt["lant"]["pe_stari"]), (2, {"incheiat": 1, "esuat": 1}))
        self.assertEqual((lt["lant_cor"]["asteptate"], lt["lant_cor"]["pe_stari"]), (2, {"incheiat": 1, "lipsa": 1}))
        self.assertEqual(lt["total"], {"asteptate": 4, "incheiate": 2})
        self.assertNotIn("2026-06-01", lt["lant"]["zile"])           # de dinaintea începutului colectării

    def test_vehiculele_pe_zile_si_pietonii(self):
        v = self.f["vehicule"]
        z10, z11, z12 = (v["pe_zile"][z] for z in ("2026-06-10", "2026-06-11", "2026-06-12"))
        self.assertEqual(z10["pe_clase"], {"passenger": 222, "bus": 5, "truck": 3, "motorcycle": 2, "bicycle": 1})
        self.assertEqual((z10["vehicule"], z10["pietoni"], z10["intervale"]), (233, 17, 4))
        self.assertEqual(z10["de_la"], "2026-06-10T08:00:30")
        self.assertEqual((z11["vehicule"], z11["pietoni"]), (30, 1))
        self.assertEqual((z12["vehicule"], z12["pietoni"]), (40, 0))
        self.assertEqual((v["total"], v["pietoni_total"]), (303, 18))

    def test_main_scrie_json_si_md(self):
        js, md, ecran = self.d / "iesiri" / "fisa.json", self.d / "iesiri" / "fisa.md", io.StringIO()
        with contextlib.redirect_stdout(ecran):
            cod = fs.main(["--pana-la", "2026-06-12 05:00:30", "--de-la", "2026-06-10 08:00:30",
                           "--loguri", str(self.dosare["loguri"]), "--lant", str(self.d / "lant"),
                           "--lant-cor", str(self.d / "lant_cor"), "--numaratori", str(self.d / "counts"),
                           "--out-json", str(js), "--out-md", str(md)])
        self.assertEqual(cod, 0)
        f = json.loads(js.read_text(encoding="utf-8"))
        for cheie in ("inceput", "minute", "timp", "cadre_pe_secunda", "rata_mica", "pauze", "reconectari", "opriri",
                      "lanturi", "vehicule", "inchidere"):
            self.assertEqual(f[cheie], self.f[cheie], cheie)
        self.assertIsNone(f["inchidere"])
        text = md.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# Fișa senzorului – până la 12.06.2026 05:00:30\n"))
        self.assertIn("| Minute cu cadre prelucrate | ", text)
        self.assertIn("| Cadre analizate pe secundă (mediana, fără minutele cu rată mică) | 6,00 (cu ele: 6,00) |", text)
        self.assertIn("| Minute cu rată mică a cadrelor (o citire pe minut, sub 3,5 pe secundă) | 0 |", text)
        self.assertIn("| mie. 10.06 | 233 | 222 | 5 | 3 | 2 | 1 | 17 |", text)
        self.assertIn("| Total | 303 | 292 | 5 | 3 | 2 | 1 | 18 |", text)
        self.assertNotIn("Încheierea colectării", text)
        self.assertNotIn("| Sfertul cu rată mică |", text)                 # niciun sfert: nici tabelul lor
        self.assertIn("Fișa senzorului: colectarea de la cameră, până la 12.06.2026 05:00:30", ecran.getvalue())

    def test_zilele_renumarate_si_setul_publicat(self):
        # 10 și 11.06 au pasul recount cu codul 0; 12.06 nu are lanț: numărătoarea din timpul colectării
        v = self.f["vehicule"]
        self.assertEqual({z: x["renumarata"] for z, x in v["pe_zile"].items()},
                         {"2026-06-10": True, "2026-06-11": True, "2026-06-12": False})
        self.assertEqual(v["set_publicat"], {"zile": 2, "vehicule": 263, "vehicule_fara_sferturi_rata_mica": 263,
                                             "pe_clase": {"passenger": 252, "bus": 5, "truck": 3, "motorcycle": 2,
                                                          "bicycle": 1}, "pietoni": 18})
        text = fs.tabel_md(self.f)
        self.assertIn("| vin. 12.06 ¹ | 40 | 40 | 0 | 0 | 0 | 0 | 0 |", text)
        self.assertIn("| Din care zilele renumărate (setul publicat) | 263 | 252 | 5 | 3 | 2 | 1 | 18 |", text)
        self.assertIn("\n¹ Ziua nerenumărată: numărătoarea făcută în timpul colectării", text)
        self.assertIn("(nerenumărată)", fs.rezumat(self.f))

    def test_fara_cai_absolute_in_fisa(self):
        # dosarele temporare nu sunt sub rădăcina depozitului: căile se scriu cu numele lor logic
        text = json.dumps(self.f, ensure_ascii=False)
        self.assertNotIn(str(self.d), text)
        self.assertNotIn(self.d.as_posix(), text)
        self.assertIsNone(fs.CALE_ABSOLUTA.search(text))
        self.assertTrue(all(x.startswith(("outputs/logs/", "outputs/lant/", "outputs/lant_cor/", "data/counts/"))
                            for x in self.f["fisiere_citite"]), self.f["fisiere_citite"])
        self.assertIn("outputs/logs/veghe_2026-06-10.csv", self.f["fisiere_citite"])
        self.assertEqual(self.f["fisiere_citite"][-3:], ["outputs/lant/<zi>/stare.json", "outputs/lant_cor/<zi>/stare.json",
                                                         "data/counts/numaratori_<zi>.csv"])

    def test_amprenta_numaratorilor(self):
        h = hashlib.sha256()
        for zi in ("2026-06-10", "2026-06-11", "2026-06-12"):
            f = self.d / "counts" / f"numaratori_{zi}.csv"
            h.update(f.name.encode("utf-8"))
            h.update(f.read_bytes())
        self.assertEqual(self.f["vehicule"]["amprenta_numaratori"], h.hexdigest()[:16])

    def test_main_fara_inceput_se_opreste(self):
        # datele de creare reale ale fișierelor de probă sunt de azi, după tăietură: începutul nu se poate afla
        ecran = io.StringIO()
        with contextlib.redirect_stderr(ecran):
            cod = fs.main(["--pana-la", "2026-06-12 05:00:30", "--loguri", str(self.dosare["loguri"])])
        self.assertEqual(cod, 2)
        self.assertIn("--de-la", ecran.getvalue())


class TestPiese(unittest.TestCase):
    def test_doua_evenimente_intr_un_rand(self):
        text = "; ".join(_eveniment(e, None, "rețea: 1 kB/s; CPU: 2%") for e in [(Z(10, 9, 0, 1), 11), (Z(10, 9, 0, 40), 13)])
        r = fs.RandVeghe(Z(10, 9, 1), 6.0, 0.5, 0, text)
        self.assertEqual(fs.pauze_din([r]), [(Z(10, 9, 0, 1), 11), (Z(10, 9, 0, 40), 13)])

    def test_aceeasi_pauza_in_doua_randuri_se_numara_o_data(self):
        e = _eveniment((Z(10, 9, 0, 1), 11), None)
        randuri = [fs.RandVeghe(Z(10, 9, 1), 6.0, 0.5, 0, e), fs.RandVeghe(Z(10, 9, 2), 6.0, 0.5, 0, e)]
        self.assertEqual(len(fs.pauze_din(randuri)), 1)

    def test_golul_peste_miezul_noptii_o_singura_data(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            a, b = Z(10, 23, 58), Z(11, 0, 2, 30)
            scrie_repornire(d, a, b - 20)                  # rândul scris la pornire...
            scrie_repornire(d, a, b, vechi=b - 20)         # ...primește ora primei traiectorii, în ambele fișiere
            (d / "reporniri_2026-06-12.csv").write_text("oprire,repornire\n2026-06-12T10:00:00,2026-06-12T09:00:00\n",
                                                        encoding="utf-8")       # repornirea înaintea opririi: se sare
            self.assertEqual(len(list(d.glob("reporniri_*.csv"))), 3)
            goluri = fs.citeste_goluri(d)
        self.assertEqual([(g.oprire, g.repornire) for g in goluri], [(a, b)])

    def test_taietura_la_miezul_noptii_fara_randul_zilei_care_incepe(self):
        # ca fișa de sâmbătă, cu tăietura 14.11, 00:00: ziua care abia începe n-are niciun interval încheiat până la tăietură,
        # deci nu apare cu un rând numai cu zerouri (fișa de la M2, cu tăietura 06.11, 00:00, avea „vin. 06.11”)
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            interval(d, Z(10, 23, 45), Z(11, 0), {("magheru", "passenger"): 7}, 2)    # în fișierul zilei de 10.06
            interval(d, Z(11, 0), Z(11, 0, 15), {("magheru", "passenger"): 9}, 1)     # se încheie după tăietură
            v = fs.numaratori(d, Z(10, 8), Z(11, 0))
            self.assertEqual(list(v["pe_zile"]), ["2026-06-10"])
            z10 = v["pe_zile"]["2026-06-10"]
            self.assertEqual((z10["vehicule"], z10["pietoni"], z10["intervale"]), (7, 2, 1))
            self.assertEqual((z10["pana_la"], fs.ore_zi(z10, "2026-06-10")), ("2026-06-11T00:00:00", "23:45–24:00"))
            self.assertEqual((v["total"], v["pietoni_total"]), (7, 2))
            # o secundă după miezul nopții, ziua nouă e în fereastră, fără niciun interval încheiat încă
            v = fs.numaratori(d, Z(10, 8), Z(11, 0, 0, 1))
            self.assertEqual(list(v["pe_zile"]), ["2026-06-10", "2026-06-11"])
            self.assertEqual((v["pe_zile"]["2026-06-11"]["intervale"], v["total"]), (0, 7))
            # la sfertul următor, intervalul de la miezul nopții intră în ziua lui
            v = fs.numaratori(d, Z(10, 8), Z(11, 0, 15))
            self.assertEqual((v["pe_zile"]["2026-06-11"]["vehicule"], v["pe_zile"]["2026-06-11"]["pietoni"]), (9, 1))
            self.assertEqual((v["total"], v["pietoni_total"]), (16, 3))
            # și o fereastră care începe fix la miezul nopții începe cu ziua aceea
            self.assertEqual(list(fs.numaratori(d, Z(11, 0), Z(11, 0, 15))["pe_zile"]), ["2026-06-11"])

    def test_anuntul_poate_veni_dupa_oprire(self):
        # ca pe 05.11: fara_repornire pus înaintea opririi, dar văzut de paznic la verificarea de minut, după ea
        g, vechi = fs.Gol(Z(10, 20, 7, 23), Z(10, 20, 22, 6)), fs.Gol(Z(11, 20), Z(11, 20, 5))
        fs.clasifica_goluri([g, vechi], fs.JurnalPaznic(anunturi=[Z(10, 20, 8, 13), Z(11, 19, 49)]))
        self.assertTrue(g.anuntat)
        self.assertFalse(vechi.anuntat)                    # anunțul are 11 min: nu mai privește golul

    def test_inceputul_sare_peste_reporniri(self):
        porniri = [(Z(1, 10), "a.log"), (Z(10, 8), "b.log"), (Z(10, 12, 10, 8), "c.log"), (Z(11, 3, 2, 13), "d.log")]
        goluri = [fs.Gol(*G1), fs.Gol(*G2)]
        self.assertEqual(fs.inceputul(porniri, goluri, {"c.log": 0.0}, CUT), (Z(10, 8), "b.log"))
        self.assertEqual(fs.inceputul(porniri, goluri, {}, CUT), (Z(10, 8), "b.log"))     # c.log stă și în golul G1
        self.assertEqual(fs.inceputul(porniri, [], {}, CUT), (Z(11, 3, 2, 13), "d.log"))  # fără goluri: o pornire nouă
        self.assertEqual(fs.inceputul(porniri, goluri, {}, Z(5, 0)), (Z(1, 10), "a.log"))
        self.assertIsNone(fs.inceputul(porniri, goluri, {}, Z(1, 9)))

    def test_reconectarile_de_la_mijlocul_rularii(self):
        randuri = [fs.RandVeghe(Z(10, 9, k), 6.0, 0.5, n, "") for k, n in enumerate([0, 2, 2, 3, 3, 0, 1])]
        porniri = [(Z(10, 9, 4, 30), "x.log")]             # rularea nouă: contorul o ia de la 0
        self.assertEqual(fs.reconectari(randuri, porniri, [], Z(10, 9), Z(10, 10)),
                         [(Z(10, 9, 1), 2), (Z(10, 9, 3), 1), (Z(10, 9, 6), 1)])
        # fereastra începe după a doua creștere: valoarea de dinainte e doar punctul de plecare
        self.assertEqual(fs.reconectari(randuri, porniri, [], Z(10, 9, 2), Z(10, 10)),
                         [(Z(10, 9, 3), 1), (Z(10, 9, 6), 1)])
        self.assertEqual(fs.episoade([(Z(10, 9, 1), 2), (Z(10, 9, 3), 1), (Z(10, 9, 6), 1)]),
                         [(Z(10, 9, 1), Z(10, 9, 3), 3), (Z(10, 9, 6), Z(10, 9, 6), 1)])

    def test_minutele_dintr_un_gol(self):
        minute = fs.minute_intregi(Z(10, 8, 0, 30), Z(10, 13))
        self.assertEqual(minute.start, int(Z(10, 8, 1) // 60))
        acoperite = fs.minute_in(*G1, minute)
        self.assertEqual((acoperite.start * 60, acoperite.stop * 60), (Z(10, 12, 1), Z(10, 12, 10)))
        self.assertEqual(len(fs.minute_in(Z(10, 9, 0, 10), Z(10, 9, 0, 59), minute)), 0)

    def test_starea_unui_lant_la_taietura(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "stare.json"
            f.write_text(json.dumps(stare_lant("z", "2026-06-11T00:15:00", "gata",
                                               {"a": (0, "2026-06-11T00:15:00", "2026-06-11T01:30:00")})), encoding="utf-8")
            self.assertEqual(fs.stare_lant(f, Z(11, 2))["stare"], "incheiat")
            self.assertEqual(fs.stare_lant(f, Z(11, 1))["stare"], "in_curs")
            self.assertEqual(fs.stare_lant(f, Z(11, 0))["stare"], "neinceput")
            f.write_text(json.dumps(stare_lant("z", "2026-06-11T00:15:00", "gata_fara_simulari",
                                               {"a": (0, "2026-06-11T00:15:00", "2026-06-11T01:30:00")})), encoding="utf-8")
            self.assertEqual(fs.stare_lant(f, Z(11, 2))["stare"], "incheiat")      # zilele sigilate
            f.write_text(json.dumps(stare_lant("z", "2026-06-11T00:15:00", "oprit: renumărarea a eșuat",
                                               {"a": (3, "2026-06-11T00:15:00", "2026-06-11T00:20:00")})), encoding="utf-8")
            self.assertEqual(fs.stare_lant(f, Z(11, 2))["stare"], "esuat")
            for stricat in ("{nu e JSON", "[1, 2]"):
                f.write_text(stricat, encoding="utf-8")
                self.assertEqual(fs.stare_lant(f, Z(11, 2))["stare"], "necitibil", stricat)
            self.assertEqual(fs.stare_lant(Path(d) / "lipsa.json", Z(11, 2))["stare"], "lipsa")

    def test_scrierea_numerelor(self):
        self.assertEqual((fs.nr(277271), fs.nr(98.804, 2), fs.pct(0.98804)), ("277 271", "98,80", "98,8%"))
        self.assertEqual(fs.durata_text(386444), "4 zile, 11 h 20 min")
        self.assertEqual(fs.durata_text(4730), "1 h 18 min 50 s")
        self.assertEqual(fs.durata_text(715), "11 min 55 s")
        self.assertEqual([fs._de(n) for n in (19, 20, 33, 101, 119, 174, 1000, 19763)],
                         ["", "de ", "de ", "", "", "de ", "de ", "de "])

    def test_textul_minutelor_fara_citire_spune_cate_alerte(self):
        rm = {"minute": 18, "fara_citire": {"minute": 8, "alerte": 2}}
        self.assertEqual(fs._rata_text(rm), "18; plus 8 fără citire, după 2 alerte „rata mică”")
        rm["fara_citire"]["alerte"] = 1
        self.assertEqual(fs._rata_text(rm), "18; plus 8 fără citire, după o alertă „rata mică”")
        self.assertEqual(fs._rata_text({"minute": 0, "fara_citire": {"minute": 0, "alerte": 1}}), "0")

    def test_timpul_cu_cadre_e_reuniunea(self):
        # două pauze care se calcă cu o secundă, din rotunjire (ca pe 10.11, la 00:25:45, de 22 s, și la 00:26:06): timpul
        # fără cadre le socotește o dată, pe când durata pauzelor rămâne suma lor
        with tempfile.TemporaryDirectory() as d:
            loguri = Path(d)
            randuri = {t: (0.5, "") for t in range(int(Z(10, 10)), int(Z(10, 11, 2)), 60)}
            randuri[Z(10, 10, 21)] = (0.5, "; ".join(_eveniment(e, None) for e in [(Z(10, 10, 20), 22),
                                                                                   (Z(10, 10, 20, 21), 15)]))
            randuri_veghe(loguri / "veghe_2026-06-10.csv", randuri)
            f = fs.fisa(Z(10, 11), de_la=Z(10, 10), loguri=loguri, lanturi={}, dosar_numaratori=loguri,
                        nastere=lambda p: None)
        self.assertEqual((f["pauze"]["numar"], f["pauze"]["durata_s"], f["timp"]["pauze_s"]), (2, 37, 37))
        self.assertEqual(f["timp"]["pondere_cu_cadre"], round(1 - 36 / 3600, 5))      # nu 1 - 37/3600
        self.assertEqual(f["minute"]["fara_cadre"], 0)


def scrie_alerta(dosar: Path, alerta: float, semne: list, ultimul_cadru: float | None = None) -> None:
    """O alertă a vegherii, cu câmpurile pe care le citește fișa (`ora`, `semne` și ora stării live)."""
    d = {"semne": semne, "ora": datetime.fromtimestamp(alerta).isoformat(timespec="seconds")}
    if ultimul_cadru is not None:
        d["stare_live"] = {"timestamp": ultimul_cadru, "fps": 4.8, "conectat": True}
    (dosar / f"veghe_alerta_{datetime.fromtimestamp(alerta):%Y-%m-%d_%H%M%S}.json").write_text(
        json.dumps(d, ensure_ascii=False), encoding="utf-8")


def randuri_veghe(f: Path, randuri: dict) -> None:
    """Un CSV al vegherii din {minutul: (vârsta stării, evenimentele)}."""
    with open(f, "w", newline="", encoding="utf-8") as fo:
        w = csv.writer(fo)
        w.writerow(CSV_CAP)
        for t, (varsta, ev) in sorted(randuri.items()):
            r = dict.fromkeys(CSV_CAP, "")
            r.update(ora=datetime.fromtimestamp(t).strftime("%Y-%m-%d %H:%M"), fps=6.0, varsta_stare_s=varsta,
                     reconectari=0, evenimente=ev)
            w.writerow([r[c] for c in CSV_CAP])


class TestCaderiSursei(unittest.TestCase):
    """Ca pe 9 și 10.11: fluxul lipsește, colectarea rămâne pornită, iar veghea se oprește cu alerta „fără cadre” și e
    pornită din nou abia după ce fluxul revine. Golul nu ajunge pauză, iar până la repornire veghea nu are rânduri."""

    T0, T1 = Z(20, 8), Z(20, 12)
    ULTIM = Z(20, 9, 10, 49) + 0.7          # ultimul cadru: ora stării live din alertă
    ALERTA = Z(20, 9, 13, 50)

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.loguri = Path(cls.tmp.name)
        lipsa = {*range(int(Z(20, 9, 14)), int(Z(20, 9, 30)), 60),       # veghea oprită de alertă, până la repornire
                 *range(int(Z(20, 10, 31)), int(Z(20, 10, 35)), 60)}     # oprită de o alertă „rata mică”: cu cadre
        randuri = {t: (0.5, "") for t in range(int(cls.T0), int(cls.T1 + 120), 60) if t not in lipsa}
        randuri.update({Z(20, 9, 12): (102.5, ""), Z(20, 9, 13): (162.7, ""),                             # golul în curs
                        Z(20, 8, 31): (0.5, _eveniment((Z(20, 8, 30, 5), 25), None)),
                        # o pauză încheiată chiar cu ultimul cadru dinaintea căderii: „09:10:31 fără cadre 19 s”, deci,
                        # din rotunjire, capătul ei trece cu 0,3 s de începutul căderii; rămâne pauză
                        Z(20, 9, 11): (42.4, _eveniment((Z(20, 9, 10, 31) + 0.3, 19.4), None))})
        randuri_veghe(cls.loguri / "veghe_2026-06-20.csv", randuri)
        scrie_alerta(cls.loguri, cls.ALERTA, ["fără cadre: niciun cadru prelucrat de 181 s"], cls.ULTIM)
        scrie_alerta(cls.loguri, Z(20, 10, 30, 30), ["rata mică: 3.4 cadre/s (mediana ultimelor 3 min)"], Z(20, 10, 30, 29))
        (cls.loguri / "veghe_alerta_2026-06-20_111111.json").write_text("{nu e JSON", encoding="utf-8")
        cls.f = fs.fisa(cls.T1, de_la=cls.T0, loguri=cls.loguri, lanturi={}, dosar_numaratori=cls.loguri,
                        nastere=lambda p: None)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_caderea_de_la_ultimul_cadru_pana_la_primul_rand_proaspat(self):
        c = self.f["caderi_sursa"]
        self.assertEqual(c["numar"], 1)
        x = c["lista"][0]
        self.assertEqual((x["inceput"], x["sfarsit"], x["alerte"], x["in_curs_la_taietura"]),
                         ("2026-06-20T09:10:49", "2026-06-20T09:30:00", ["2026-06-20T09:13:50"], False))
        self.assertEqual((x["durata_s"], c["durata_s"], self.f["timp"]["caderi_s"]), (1150, 1150, 1150))
        self.assertEqual(self.f["opriri"]["lista"], [])                  # colectarea a rămas pornită: nu e o oprire

    def test_minutele_caderii_sunt_fara_cadre_nu_fara_rand(self):
        m = self.f["minute"]
        self.assertEqual((m["intregi"], m["fara_cadre"], m["cu_cadre"]), (240, 19, 221))   # 09:11–09:29
        self.assertEqual(m["fara_rand_veghe"], 4)              # 10:31–10:34, după alerta „rata mică”: cu cadre
        # aceleași 4 minute sunt minute fără citire, după o alertă „rata mică”; niciun rând nu e sub prag
        self.assertEqual((self.f["rata_mica"]["minute"], self.f["rata_mica"]["fara_citire"]),
                         (0, {"minute": 4, "alerte": 1}))

    def test_pauzele_si_timpul_cu_cadre(self):
        p, t = self.f["pauze"], self.f["timp"]
        self.assertEqual((p["numar"], p["durata_s"]), (2, 44))
        self.assertIn({"inceput": "2026-06-20T09:10:31", "durata_s": 19}, p["lista"])
        # timpul fără cadre e reuniunea: cele 0,3 s comune pauzei și căderii se socotesc o dată
        self.assertEqual(t["pondere_cu_cadre"], round(1 - (44 + 1150) / (4 * 3600), 5))
        self.assertEqual(t["pondere_colectare_pornita"], 1.0)

    def test_pauza_aceluiasi_gol_da_sfarsitul_exact(self):
        # după alertă, o veghe pornită cu --fara merge în gol (rânduri cu starea veche); când revin cadrele, la 09:25:09,7,
        # notează pauza întregului gol, iar primul ei rând proaspăt e al minutului 09:25
        with tempfile.TemporaryDirectory() as d:
            loguri, ultim = Path(d), Z(22, 9, 10, 5) + 0.7
            randuri = {t: (0.5, "") for t in range(int(Z(22, 8)), int(Z(22, 9, 11)), 60)}
            randuri.update({Z(22, 9, 11): (54.3, ""), Z(22, 9, 12): (114.3, "")})
            randuri.update({t: (t + 20 - ultim, "") for t in range(int(Z(22, 9, 15)), int(Z(22, 9, 25)), 60)})
            randuri.update({t: (0.4, "") for t in range(int(Z(22, 9, 26)), int(Z(22, 10, 2)), 60)})
            randuri[Z(22, 9, 25)] = (0.3, _eveniment((ultim, 904.0), None))
            randuri_veghe(loguri / "veghe_2026-06-22.csv", randuri)
            scrie_alerta(loguri, Z(22, 9, 13, 6), ["fără cadre: niciun cadru prelucrat de 180 s"], ultim)
            caderi = fs.citeste_caderi(loguri, fs.citeste_veghe([loguri / "veghe_2026-06-22.csv"])[0])
            self.assertEqual([(c.inceput, c.sfarsit) for c in caderi], [(ultim, ultim + 904)])
            f = fs.fisa(Z(22, 10), de_la=Z(22, 8), loguri=loguri, lanturi={}, dosar_numaratori=loguri,
                        nastere=lambda p: None)
        x = f["caderi_sursa"]["lista"]
        self.assertEqual([(y["inceput"], y["sfarsit"], y["durata_s"], y["in_curs_la_taietura"]) for y in x],
                         [("2026-06-22T09:10:05", "2026-06-22T09:25:09", 904, False)])
        self.assertEqual(f["pauze"]["numar"], 0)                       # pauza golului ține de cădere
        self.assertEqual((f["minute"]["fara_cadre"], f["minute"]["fara_rand_veghe"]), (14, 0))   # 09:11–09:24

    def test_alerta_unei_colectari_blocate_tine_de_oprire(self):
        # colectarea se blochează (ultimul cadru la 03:00:00,4), veghea dă „fără cadre” la 03:03, paznicul o repornește
        # (prima traiectorie nouă la 03:07), iar veghea e pornită din nou la 03:12:10: golul e oprirea, nu o cădere a sursei;
        # tot așa dacă oprirea e scrisă la câteva secunde după ultimul cadru. Cu 10 s, căderea e a sursei, dar se
        # încheie cel târziu la repornire, fiindcă prima traiectorie nouă dovedește cadre
        ultim = Z(23, 3) + 0.4
        for dupa, numar, durata, fara in ((0, 0, 0, 7), (3, 0, 0, 6), (10, 1, 10, 6)):
            with self.subTest(oprirea_dupa_ultimul_cadru_s=dupa), tempfile.TemporaryDirectory() as d:
                loguri = Path(d)
                randuri = {t: (0.5, "") for t in range(int(Z(23, 2)), int(Z(23, 3)), 60)}
                randuri.update({Z(23, 3, 1): (60.0, ""), Z(23, 3, 2): (120.0, "")})
                randuri.update({t: (0.5, "") for t in range(int(Z(23, 3, 13)), int(Z(23, 4, 2)), 60)})
                randuri_veghe(loguri / "veghe_2026-06-23.csv", randuri)
                scrie_alerta(loguri, Z(23, 3, 3), ["fără cadre: niciun cadru prelucrat de 180 s"], ultim)
                scrie_repornire(loguri, ultim + dupa, Z(23, 3, 7))
                f = fs.fisa(Z(23, 4), de_la=Z(23, 2), loguri=loguri, lanturi={}, dosar_numaratori=loguri,
                            nastere=lambda p: None)
                c = f["caderi_sursa"]
                self.assertEqual((c["numar"], c["durata_s"]), (numar, durata))
                self.assertEqual(f["opriri"]["caderi_neprevazute"], 1)
                self.assertEqual(f["minute"]["fara_cadre"], fara)          # cu 0 s, 03:00–03:06: doar oprirea
                if numar:
                    self.assertEqual(c["lista"][0]["sfarsit"], "2026-06-23T03:07:00")

    def test_alerta_cu_proces_si_fara_cadre_in_oprirea_anuntata(self):
        # oprire anunțată 11:11:59 → 11:28:40; veghea, pornită la 11:20 cât colectarea era oprită, dă o alertă cu ambele
        # semne și e pornită din nou la 11:35:10
        with tempfile.TemporaryDirectory() as d:
            loguri, ultim = Path(d), Z(24, 11, 12) - 0.3
            randuri = {t: (0.5, "") for t in range(int(Z(24, 11)), int(Z(24, 11, 12)), 60)}
            randuri.update({t: (0.5, "") for t in range(int(Z(24, 11, 36)), int(Z(24, 12, 2)), 60)})
            randuri_veghe(loguri / "veghe_2026-06-24.csv", randuri)
            (loguri / "paznic_2026-06-24.log").write_text("2026-06-24T11:11:30 oprire anunțată\n", encoding="utf-8")
            scrie_repornire(loguri, ultim, Z(24, 11, 28, 40))
            scrie_alerta(loguri, Z(24, 11, 20, 1), [f"proces: {PROG} nu mai rulează",
                                                    "fără cadre: niciun cadru prelucrat de 481 s"], ultim)
            f = fs.fisa(Z(24, 12), de_la=Z(24, 11), loguri=loguri, lanturi={}, dosar_numaratori=loguri,
                        nastere=lambda p: None)
        self.assertEqual(f["caderi_sursa"], {"numar": 0, "durata_s": 0, "lista": []})
        self.assertEqual((f["opriri"]["anuntate"], f["minute"]["fara_cadre"]), (1, 16))      # 11:12–11:27

    def test_caderea_din_fereastra_toata_intr_o_oprire_nu_se_numara(self):
        # căderea începe înaintea ferestrei; partea ei din fereastră (până la repornire) stă toată în oprire
        with tempfile.TemporaryDirectory() as d:
            loguri = Path(d)
            randuri = {t: (0.5, "") for t in range(int(Z(25, 7, 40)), int(Z(25, 7, 50)), 60)}
            randuri.update({t: (0.5, "") for t in range(int(Z(25, 8, 40)), int(Z(25, 9, 2)), 60)})
            randuri_veghe(loguri / "veghe_2026-06-25.csv", randuri)
            scrie_alerta(loguri, Z(25, 7, 53), ["fără cadre: niciun cadru prelucrat de 180 s"], Z(25, 7, 50) + 0.5)
            scrie_repornire(loguri, Z(25, 7, 55), Z(25, 8, 30))
            f = fs.fisa(Z(25, 9), de_la=Z(25, 8), loguri=loguri, lanturi={}, dosar_numaratori=loguri,
                        nastere=lambda p: None)
        self.assertEqual(f["caderi_sursa"], {"numar": 0, "durata_s": 0, "lista": []})
        self.assertEqual((f["opriri"]["caderi_neprevazute"], f["opriri"]["durata_s"]), (1, 1800))

    def test_alertele_cu_ore_din_afara_calendarului_se_sar(self):
        semn = ["fără cadre: niciun cadru prelucrat de 181 s"]
        with tempfile.TemporaryDirectory() as d:
            loguri = Path(d)
            (loguri / "veghe_alerta_mare.json").write_text(json.dumps(
                {"ora": "2026-06-20T09:13:50", "semne": ["fără cadre: niciun cadru prelucrat de " + "9" * 400 + " s"]},
                ensure_ascii=False), encoding="utf-8")
            self.assertEqual(fs.citeste_caderi(loguri, []), [])
            for i, o in enumerate(("1900-01-01T00:00:00", "0001-01-01T00:00:00", "9999-12-31T23:59:59")):
                (loguri / f"veghe_alerta_an{i}.json").write_text(json.dumps({"ora": o, "semne": semn}, ensure_ascii=False),
                                                                encoding="utf-8")
            f = fs.fisa(Z(20, 12), de_la=Z(20, 8), loguri=loguri, lanturi={}, dosar_numaratori=loguri,
                        nastere=lambda p: None)
        self.assertEqual(f["caderi_sursa"]["numar"], 0)

    def test_alertele_de_alt_fel_sau_stricate_se_sar(self):
        caderi = fs.citeste_caderi(self.loguri, [])
        self.assertEqual([(c.inceput, c.sfarsit) for c in caderi], [(self.ULTIM, None)])   # fără rânduri: fără sfârșit

    def test_rezumatul_si_tabelul(self):
        self.assertIn("căderi ale sursei camerei      1, în total cel mult 19 min 10 s\n", fs.rezumat(self.f))
        self.assertIn("| Căderi ale sursei camerei (veghea oprită de „fără cadre”) | 1, în total cel mult 19 min 10 s |",
                      fs.tabel_md(self.f))
        self.assertTrue(any(Path(x).name == "veghe_alerta_2026-06-20_091350.json" for x in self.f["fisiere_citite"]))

    def test_caderea_in_curs_la_taietura_si_alertele_aceluiasi_gol(self):
        # veghea pornită din nou cât fluxul încă lipsește: rânduri cu starea veche, apoi o a doua alertă pentru același gol,
        # aici fără starea live (începutul vine din semn); niciun rând proaspăt până la tăietură
        with tempfile.TemporaryDirectory() as d:
            loguri, ultim = Path(d), Z(21, 9, 20, 30)
            randuri = {t: (0.5, "") for t in range(int(Z(21, 8)), int(Z(21, 9, 21)), 60)}
            randuri.update({Z(21, 9, 21): (30.0, ""), Z(21, 9, 22): (90.0, ""), Z(21, 9, 23): (150.0, ""),
                            Z(21, 9, 31): (630.0, ""), Z(21, 9, 32): (690.0, ""), Z(21, 9, 33): (750.0, "")})
            randuri_veghe(loguri / "veghe_2026-06-21.csv", randuri)
            scrie_alerta(loguri, Z(21, 9, 23, 30), ["fără cadre: niciun cadru prelucrat de 180 s"], ultim)
            scrie_alerta(loguri, Z(21, 9, 33, 40), ["fără cadre: niciun cadru prelucrat de 790 s", "rata mică: 0 cadre/s"])
            caderi = fs.citeste_caderi(loguri, fs.citeste_veghe([loguri / "veghe_2026-06-21.csv"])[0])
            self.assertEqual([(c.inceput, c.sfarsit, c.alerte) for c in caderi],
                             [(ultim, None, [Z(21, 9, 23, 30), Z(21, 9, 33, 40)])])
            f = fs.fisa(Z(21, 10), de_la=Z(21, 8), loguri=loguri, lanturi={}, dosar_numaratori=loguri,
                        nastere=lambda p: None)
        x = f["caderi_sursa"]["lista"]
        self.assertEqual([(y["inceput"], y["sfarsit"], y["durata_s"], y["in_curs_la_taietura"]) for y in x],
                         [("2026-06-21T09:20:30", "2026-06-21T10:00:00", 2370, True)])
        self.assertEqual((f["minute"]["fara_cadre"], f["minute"]["fara_rand_veghe"]), (39, 0))     # 09:21–09:59
        self.assertIn("1, în total cel mult 39 min 30 s (una în curs la tăietură)", fs.rezumat(f))
        # a doua alertă are și semnul „rata mică” (veghea n-o poate da, dar fișa o tolerează): minutele de după ea sunt ale
        # căderii, fără cadre, deci nu devin minute fără citire
        self.assertEqual(f["rata_mica"]["fara_citire"], {"minute": 0, "alerte": 1})

    def test_secundele_in_afara_opririlor(self):
        self.assertEqual(fs.secunde_in_afara([(0, 10), (5, 20), (30, 40)], [(8, 12), (11, 35)]), 8 + 5)
        self.assertEqual(fs.secunde_in_afara([], [(0, 1)]), 0)

    def test_o_fisa_dinaintea_caderilor_nu_le_socoteste(self):
        self.assertEqual(fs._caderi_text(None), "nesocotite în această fișă")
        self.assertEqual(fs._caderi_text({"numar": 0, "durata_s": 0, "lista": []}), "0")


def randuri_fps(f: Path, randuri: dict) -> None:
    """Un CSV al vegherii din {minutul: (fps, vârsta stării)}; fps "" lasă coloana goală."""
    with open(f, "w", newline="", encoding="utf-8") as fo:
        w = csv.writer(fo)
        w.writerow(CSV_CAP)
        for t, (fps, varsta) in sorted(randuri.items()):
            r = dict.fromkeys(CSV_CAP, "")
            r.update(ora=datetime.fromtimestamp(t).strftime("%Y-%m-%d %H:%M"), fps=fps, varsta_stare_s=varsta,
                     reconectari=0, evenimente="")
            w.writerow([r[c] for c in CSV_CAP])


def amprenta(dosar: Path) -> dict:
    """SHA-256 pentru fiecare fișier al numărătorilor dintr-un dosar."""
    return {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(Path(dosar).glob("numaratori_*.csv"))}


class TestRataMica(unittest.TestCase):
    """Minutele cu rată mică (o citire proaspătă pe minut, sub PRAG_FPS), minutele fără citire de după o alertă „rata mică”
    și sferturile numărătorilor care le cuprind, semnalate cu vehiculele lor."""

    T0, T1 = Z(26, 10), Z(26, 12, 0, 30)
    LIPSA = {Z(26, 11, 6), Z(26, 11, 7), Z(26, 11, 8),                       # după o alertă „pauze”: nu se socotesc
             *(Z(26, 11, k) for k in range(33, 39))}                         # după alerta „rata mică”: fără citire
    RANDURI = {Z(26, 9, 59): (2.0, 0.6),                                     # dinaintea începutului: nu se numără
               Z(26, 10, 21): (3.4, 0.6), Z(26, 10, 22): (3.0, 0.6),         # același sfert, 10:15
               Z(26, 10, 49): (3.4, 0.6),                                    # sfertul de la 10:45
               Z(26, 10, 55): (3.4, 2.5),         # starea nu e proaspătă: exact 2,5 s
               Z(26, 10, 56): (3.5, 0.6),         # chiar pragul: nu e sub el
               Z(26, 10, 57): (0, 0.6), Z(26, 10, 58): ("", 0.6),            # fără rată
               Z(26, 11, 32): (2.5, 0.6),         # ultimul rând dinaintea alertei „rata mică”
               Z(26, 12, 0): (2.0, 0.6)}          # minutul tăieturii, neîncheiat la ea
    SFERTURI = [100, 110, 120, 130, 140, 150, 160, 170]       # vehiculele sferturilor de la 10:00 până la 11:45

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.d = Path(cls.tmp.name)
        cls.loguri, cls.num = cls.d / "logs", cls.d / "counts"
        for x in (cls.loguri, cls.num):
            x.mkdir()
        randuri = {t: (6.0, 0.6) for t in range(int(Z(26, 9, 58)), int(Z(26, 12, 3)), 60) if t not in cls.LIPSA}
        randuri.update(cls.RANDURI)
        randuri_fps(cls.loguri / "veghe_2026-06-26.csv", randuri)
        scrie_alerta(cls.loguri, Z(26, 11, 5, 40), ["pauze: 10 pauze de peste 2.5 s între cadre în ultimele 5 min"])
        scrie_alerta(cls.loguri, Z(26, 11, 33, 12), ["rata mică: 2.3 cadre/s (mediana ultimelor 3 min)"])
        scrie_alerta(cls.loguri, Z(26, 9, 30), ["rata mică: 3.1 cadre/s (mediana ultimelor 3 min)"])    # dinaintea ferestrei
        for k, n in enumerate(cls.SFERTURI):
            interval(cls.num, Z(26, 10) + 900 * k, Z(26, 10) + 900 * (k + 1), {("magheru", "passenger"): n}, 7)
        interval(cls.num, Z(26, 12), Z(26, 12, 15), {("magheru", "passenger"): 999})      # se încheie după tăietură
        cls.inainte = amprenta(cls.num)
        cls.f = fs.fisa(cls.T1, de_la=cls.T0, loguri=cls.loguri, lanturi={}, dosar_numaratori=cls.num,
                        nastere=lambda p: None)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_minutul_cu_rata_mica_doar_cu_starea_proaspata(self):
        self.assertEqual(self.f["rata_mica"], {"prag_fps": 3.5, "minute": 4, "pe_zile": {"2026-06-26": 4},
                                               "fara_citire": {"minute": 6, "alerte": 1}})
        mici = fs.minute_rata_mica(fs.citeste_veghe([self.loguri / "veghe_2026-06-26.csv"])[0], set(),
                                   fs.minute_intregi(self.T0, self.T1))
        self.assertEqual([r.t for r in mici], [Z(26, 10, 21), Z(26, 10, 22), Z(26, 10, 49), Z(26, 11, 32)])
        # un minut fără cadre (o pauză, o cădere) nu e cu rată mică, oricare i-ar fi rândul
        self.assertEqual(len(fs.minute_rata_mica([mici[0]], {int(Z(26, 10, 21) // 60)}, fs.minute_intregi(self.T0, self.T1))),
                         0)

    def test_mediana_fara_minutele_cu_rata_mica(self):
        c = self.f["cadre_pe_secunda"]
        # 120 de minute, 9 fără rând, 3 fără o rată proaspătă (10:55, 10:57, 10:58): 108 rânduri, dintre care 4 sub prag
        self.assertEqual((c["randuri"], c["mediana"], c["minim"]), (108, 6.0, 2.5))
        self.assertEqual(c["fara_rata_mica"]["randuri"], 104)
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            randuri_fps(d / "veghe_2026-06-26.csv", {Z(26, 10, k): (x, 0.6) for k, x in enumerate([6, 6, 2, 2, 2])})
            f = fs.fisa(Z(26, 10, 5), de_la=Z(26, 10), loguri=d, lanturi={}, dosar_numaratori=d, nastere=lambda p: None)
        c = f["cadre_pe_secunda"]
        self.assertEqual((c["mediana"], c["randuri"], c["minim"]), (2.0, 5, 2.0))           # cheile vechi: cu ele
        self.assertEqual(c["fara_rata_mica"], {"mediana": 6.0, "media": 6.0, "randuri": 2})
        self.assertIn("| Cadre analizate pe secundă (mediana, fără minutele cu rată mică) | 6,00 (cu ele: 2,00) |",
                      fs.tabel_md(f))

    def test_minutele_fara_citire_dupa_o_alerta_rata_mica(self):
        m = self.f["minute"]
        self.assertEqual((m["fara_cadre"], m["fara_rand_veghe"]), (0, 9))       # și golul de după alerta „pauze”
        self.assertEqual(fs.citeste_alerte_rata(self.loguri), [Z(26, 9, 30), Z(26, 11, 33, 12)])
        randuri = [fs.RandVeghe(Z(26, 11, k), 6.0, 0.5, 0, "") for k in (30, 31, 32, 39, 40)]
        minute, alerta = fs.minute_intregi(Z(26, 11), Z(26, 12)), Z(26, 11, 33, 12)
        g = fs.minute_fara_citire(randuri, [alerta], set(), minute, Z(26, 12))
        self.assertEqual([(a, x, y, len(ms)) for a, x, y, ms in g], [(alerta, Z(26, 11, 33), Z(26, 11, 39), 6)])
        # minutele unei căderi (fără cadre) rămân ale ei
        fara = set(fs.minute_in(Z(26, 11, 33), Z(26, 11, 39), minute))
        self.assertEqual(fs.minute_fara_citire(randuri, [alerta], fara, minute, Z(26, 12))[0][3], [])
        # fără niciun rând după alertă: până la tăietură
        self.assertEqual(len(fs.minute_fara_citire(randuri[:3], [alerta], set(), minute, Z(26, 11, 45))[0][3]), 12)
        # două alerte ale aceluiași gol: minutele se iau o dată
        self.assertEqual(len(fs.minute_fara_citire(randuri, [alerta, Z(26, 11, 36)], set(), minute, Z(26, 12))), 1)

    def test_sferturile_cu_rata_mica(self):
        v = self.f["vehicule"]
        s = v["sferturi_rata_mica"]
        self.assertEqual(s["lista"], [
            {"zi": "2026-06-26", "ora": "10:15", "minute_rata_mica": 2, "minute_fara_citire": 0, "vehicule": 110},
            {"zi": "2026-06-26", "ora": "10:45", "minute_rata_mica": 1, "minute_fara_citire": 0, "vehicule": 130},
            {"zi": "2026-06-26", "ora": "11:30", "minute_rata_mica": 1, "minute_fara_citire": 6, "vehicule": 160}])
        self.assertEqual((s["numar"], s["vehicule"]), (3, 400))
        self.assertEqual((v["total"], v["total_fara_sferturi_rata_mica"]), (1080, 680))
        self.assertEqual(v["pe_zile"]["2026-06-26"]["vehicule_fara_sferturi_rata_mica"], 680)
        self.assertEqual((v["pietoni_total"], v["set_publicat"]), (56, None))   # fără lanțuri: renumărarea nu se știe
        self.assertIsNone(v["pe_zile"]["2026-06-26"]["renumarata"])
        text = fs.tabel_md(self.f)
        self.assertIn("| Sferturi de oră cu rată mică (semnalate) | 3, cu 400 de vehicule intrate; fără ele, 680 |", text)
        self.assertIn("| Minute cu rată mică a cadrelor (o citire pe minut, sub 3,5 pe secundă) | 4; plus 6 fără citire, "
                      "după o alertă „rata mică” |", text)
        self.assertIn("| vin. 26.06 11:30 | 1 | 6 | 160 |", text)
        self.assertIn("Sferturile cu rată mică sunt doar semnalate", text)
        self.assertNotIn("¹", text)
        self.assertIn("  sferturi cu rată mică          3, cu 400 de vehicule intrate; fără ele, 680", fs.rezumat(self.f))

    def test_un_interval_partial_si_marginile_sfertului(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            interval(d, Z(26, 10), Z(26, 10, 15), {("magheru", "passenger"): 10}, 3)
            interval(d, Z(26, 11), Z(26, 11, 7, 23), {("magheru", "passenger"): 5}, 2)      # tăiat de o oprire
            m = {int(Z(26, 9, 59) // 60): (1, 0), int(Z(26, 10, 15) // 60): (1, 0),        # doar marginile sfertului
                 int(Z(26, 11, 7) // 60): (0, 1)}                                           # [11:07, 11:08) îl atinge
            v = fs.numaratori(d, Z(26, 9), Z(26, 12), m)
        self.assertEqual(v["sferturi_rata_mica"]["lista"],
                         [{"zi": "2026-06-26", "ora": "11:00", "minute_rata_mica": 0, "minute_fara_citire": 1,
                           "vehicule": 5}])
        self.assertEqual(set(v["sferturi_rata_mica"]["lista"][0]),
                         {"zi", "ora", "minute_rata_mica", "minute_fara_citire", "vehicule"})        # fără pietoni
        self.assertEqual(v["total_fara_sferturi_rata_mica"], 10)

    def test_un_rand_fara_varsta_starii_se_socoteste_proaspat(self):
        randuri = [fs.RandVeghe(Z(26, 10, 1), 3.0, None, 0, ""), fs.RandVeghe(Z(26, 10, 2), 3.0, 2.5, 0, ""),
                   fs.RandVeghe(Z(26, 10, 3), 3.0, 0.4, 0, "")]
        mici = fs.minute_rata_mica(randuri, set(), fs.minute_intregi(Z(26, 10), Z(26, 11)))
        self.assertEqual([r.t for r in mici], [Z(26, 10, 1), Z(26, 10, 3)])

    def test_sfertul_de_la_miezul_noptii(self):
        # un minut cu rată mică la 23:59 cade în sfertul 23:45–24:00 al zilei lui; minutele fără citire de după o alertă
        # „rata mică” de la 23:59:40, care trec de miezul nopții (00:00–00:02), cad în sfertul de la 00:00 al zilei
        # următoare, din fișierul ei
        randuri = [fs.RandVeghe(Z(26, 23, 57), 6.0, 0.5, 0, ""), fs.RandVeghe(Z(26, 23, 58), 6.0, 0.5, 0, ""),
                   fs.RandVeghe(Z(26, 23, 59), 3.0, 0.5, 0, ""), fs.RandVeghe(Z(27, 0, 3), 6.0, 0.5, 0, "")]
        minute = fs.minute_intregi(Z(26, 23), Z(27, 1))
        mici = fs.minute_rata_mica(randuri, set(), minute)
        g = fs.minute_fara_citire(randuri, [Z(26, 23, 59, 40)], set(), minute, Z(27, 1))
        self.assertEqual([r.t for r in mici], [Z(26, 23, 59)])
        self.assertEqual([m * 60 for m in g[0][3]], [Z(27, 0), Z(27, 0, 1), Z(27, 0, 2)])
        scoase = {**{int(r.t // 60): (1, 0) for r in mici}, **{m: (0, 1) for m in g[0][3]}}
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            interval(d, Z(26, 23, 45), Z(27, 0), {("magheru", "passenger"): 30})
            interval(d, Z(27, 0), Z(27, 0, 15), {("magheru", "passenger"): 20})
            interval(d, Z(27, 0, 15), Z(27, 0, 30), {("magheru", "passenger"): 10})
            self.assertEqual(sorted(p.name for p in d.glob("numaratori_*.csv")),
                             ["numaratori_2026-06-26.csv", "numaratori_2026-06-27.csv"])
            v = fs.numaratori(d, Z(26, 20), Z(27, 1), scoase)
        self.assertEqual(v["sferturi_rata_mica"]["lista"], [
            {"zi": "2026-06-26", "ora": "23:45", "minute_rata_mica": 1, "minute_fara_citire": 0, "vehicule": 30},
            {"zi": "2026-06-27", "ora": "00:00", "minute_rata_mica": 0, "minute_fara_citire": 3, "vehicule": 20}])
        self.assertEqual((v["total"], v["total_fara_sferturi_rata_mica"]), (60, 10))

    def test_o_zi_fara_fisier_nu_e_nerenumarata(self):
        # o zi din fereastră fără numaratori_<zi>.csv n-are nicio numărătoare: nici renumărată, nici „nerenumărată”
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            loguri, num, lant = d / "logs", d / "counts", d / "lant"
            for x in (loguri, num, lant / "2026-06-26"):
                x.mkdir(parents=True)
            (lant / "2026-06-26" / "stare.json").write_text(json.dumps(stare_lant(
                "2026-06-26", "2026-06-27T00:15:00", "gata", {"recount": (0, "2026-06-27T00:15:00", "2026-06-27T00:17:00")})),
                encoding="utf-8")
            interval(num, Z(26, 10), Z(26, 10, 15), {("magheru", "passenger"): 10}, 3)
            f = fs.fisa(Z(27, 12), de_la=Z(26, 9), loguri=loguri, lanturi={"lant": (lant, fs.LANTURI["lant"][1])},
                        dosar_numaratori=num, nastere=lambda p: None)
        v = f["vehicule"]
        self.assertEqual({z: (x["fisier"], x["renumarata"]) for z, x in v["pe_zile"].items()},
                         {"2026-06-26": ("numaratori_2026-06-26.csv", True), "2026-06-27": (None, None)})
        self.assertEqual((v["set_publicat"]["zile"], v["set_publicat"]["vehicule"], v["total"]), (1, 10, 10))
        self.assertNotIn("¹", fs.tabel_md(f))
        self.assertNotIn("nerenumărată", fs.rezumat(f))

    def test_setul_de_numaratori_nu_se_schimba(self):
        js, md = self.d / "iesiri" / "f.json", self.d / "iesiri" / "f.md"
        with contextlib.redirect_stdout(io.StringIO()):
            cod = fs.main(["--pana-la", "2026-06-26 12:00:30", "--de-la", "2026-06-26 10:00", "--loguri", str(self.loguri),
                           "--numaratori", str(self.num), "--lant", str(self.d / "nu"), "--lant-cor", str(self.d / "nu2"),
                           "--out-json", str(js), "--out-md", str(md)])
        self.assertEqual(cod, 0)
        self.assertEqual(amprenta(self.num), self.inainte)
        self.assertEqual(sorted(p.name for p in self.num.iterdir()), sorted(self.inainte))
        self.assertEqual(json.loads(js.read_text(encoding="utf-8"))["vehicule"]["sferturi_rata_mica"]["numar"], 3)

    def test_constantele_ca_in_veghe_si_lant(self):
        self.assertEqual(fs.PRAG_FPS, veghe.PRAG_FPS)
        self.assertEqual(fs.STARE_PROASPATA, veghe.PAUZA)
        self.assertEqual(fs.SFERT_INTREG_MIN, lant_zilnic.SFERT_INTREG_MIN)
        self.assertEqual(fs.SFERT, 60 * lant_zilnic.SFERT)

    def test_zilele_renumarate(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            for zi, continut in (("2026-06-24", stare_lant("z", "2026-06-25T00:15:00", "gata",
                                                            {"recount": (0, "2026-06-25T00:15:00", "2026-06-25T00:17:00")})),
                                 ("2026-06-25", stare_lant("z", "2026-06-26T00:15:00", "oprit: renumărarea a eșuat",
                                                            {"recount": (1, "2026-06-26T00:15:00", "2026-06-26T00:16:00")})),
                                 ("2026-06-26", stare_lant("z", "2026-06-27T00:15:00", "gata",
                                                            {"a": (0, "2026-06-27T00:15:00", "2026-06-27T00:16:00")})),
                                 ("2026-06-27", "{nu e JSON")):
                (d / zi).mkdir()
                text = continut if isinstance(continut, str) else json.dumps(continut)
                (d / zi / "stare.json").write_text(text, encoding="utf-8")
            (d / "excluderi.json").write_text("{}", encoding="utf-8")
            self.assertEqual(fs.zile_renumarate(d), {"2026-06-24"})
            self.assertEqual(fs.zile_renumarate(d / "lipsa"), set())


class TestInchidere(unittest.TestCase):
    """Fișa de închidere: colectarea se oprește pe 27.06 la 09:08:47, cu nota paznicului la 09:08:44; ultimul interval al
    numărătorilor, de la 09:00:00, e închis la oprire. Ziua de 26.06 e renumărată, cea de 27.06 nu."""

    T = Z(27, 9, 8, 47)
    NASTERI = {"viziune_2026-06-26.log": Z(26, 23, 30)}

    def scena(self, d: Path, nota: str | None = "2026-06-27T09:08:44", randuri_dupa=(), paznic_in_plus=(),
              ziua_urmatoare=False) -> dict:
        loguri, num, lant = d / "logs", d / "counts", d / "lant"
        for x in (loguri, num, lant):
            x.mkdir()
        randuri = {t: (6.0, 0.6) for t in range(int(Z(26, 23, 31)), int(Z(27, 9, 8)), 60)}
        randuri.update({t: (6.0, 0.6) for t in randuri_dupa})
        randuri_fps(loguri / "veghe_2026-06-26.csv", randuri)
        paznic = [*([f"{nota} oprire anunțată (fara_repornire): nu repornesc nimic"] if nota else []), *paznic_in_plus]
        (loguri / "paznic_2026-06-27.log").write_text("\n".join(paznic) + "\n", encoding="utf-8")
        for nume in self.NASTERI:
            (loguri / nume).write_text("", encoding="utf-8")
        interval(num, Z(26, 23, 45), Z(27, 0), {("magheru", "passenger"): 40, ("dacia_est", "bus"): 2}, 5)
        interval(num, Z(27, 8, 45), Z(27, 9), {("magheru", "passenger"): 60}, 9)
        interval(num, Z(27, 9), self.T, {("magheru", "passenger"): 30, ("catargiu", "bicycle"): 1}, 4)
        if ziua_urmatoare:                  # o pornire mai târzie a camerei, de pildă la o demonstrație
            interval(num, Z(28, 10), Z(28, 10, 15), {("magheru", "passenger"): 80})
        (lant / "2026-06-26").mkdir()
        (lant / "2026-06-26" / "stare.json").write_text(json.dumps(stare_lant(
            "2026-06-26", "2026-06-27T00:15:00", "gata", {"recount": (0, "2026-06-27T00:15:00", "2026-06-27T00:17:00")})),
            encoding="utf-8")
        return {"loguri": loguri, "dosar_numaratori": num, "lanturi": {"lant": (lant, fs.LANTURI["lant"][1])}}

    def argumente(self, dosare: dict, *rest) -> list[str]:
        return ["--de-la", "2026-06-26 23:30", "--loguri", str(dosare["loguri"]), "--numaratori",
                str(dosare["dosar_numaratori"]), "--lant", str(dosare["lanturi"]["lant"][0]), "--lant-cor",
                str(dosare["loguri"] / "nu"), *rest]

    def main(self, argv) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            cod = fs.main(argv)
        return cod, out.getvalue(), err.getvalue()

    def test_inchiderea_afla_taietura_si_o_verifica(self):
        with tempfile.TemporaryDirectory() as d:
            dosare = self.scena(Path(d))
            f = fs.fisa(None, inchidere=True, nastere=lambda p: self.NASTERI.get(p.name), **dosare)
            self.assertEqual(fs.fisa(self.T, inchidere=True, nastere=lambda p: self.NASTERI.get(p.name), **dosare), f)
        self.assertEqual((f["taietura"], f["inceput"]), ("2026-06-27T09:08:47", "2026-06-26T23:30:00"))
        i = f["inchidere"]
        self.assertEqual({k: i[k] for k in ("ora", "anuntata", "nota_paznicului", "ultimul_rand_veghe")},
                         {"ora": "2026-06-27T09:08:47", "anuntata": True, "nota_paznicului": "2026-06-27T09:08:44",
                          "ultimul_rand_veghe": "2026-06-27T09:07:00"})
        self.assertEqual(i["ultimul_interval"], {"inceput": "2026-06-27T09:00:00", "sfarsit": "2026-06-27T09:08:47",
                                                 "durata_s": 527, "incomplet": True})
        self.assertEqual(i["sursa"], "sfârșitul ultimului interval al numărătorii din 27.06.2026, închis la oprire "
                                     "(fișier local, nepublicat: ziua nu e renumărată)")
        self.assertEqual((f["opriri"]["anuntate"], f["opriri"]["caderi_neprevazute"]), (0, 0))     # încheierea, separat
        v = f["vehicule"]
        self.assertEqual((v["pe_zile"]["2026-06-27"]["vehicule"], v["pe_zile"]["2026-06-27"]["intervale"]), (91, 2))
        self.assertEqual({z: x["renumarata"] for z, x in v["pe_zile"].items()}, {"2026-06-26": True, "2026-06-27": False})
        self.assertEqual((v["total"], v["set_publicat"]["vehicule"], v["set_publicat"]["zile"]), (133, 42, 1))

    def test_main_scrie_fisa_de_inchidere(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            dosare = self.scena(d)
            js, md = d / "iesiri" / "inchidere.json", d / "iesiri" / "inchidere.md"
            cod, ecran, _ = self.main(self.argumente(dosare, "--pana-la", "2026-06-27 09:08:47", "--inchidere",
                                                     "--out-json", str(js), "--out-md", str(md)))
            self.assertEqual(cod, 0)
            text, f = md.read_text(encoding="utf-8"), json.loads(js.read_text(encoding="utf-8"))
        self.assertTrue(text.startswith("# Fișa de închidere a senzorului: 26.06.2026 23:30:00 – 27.06.2026 09:08:47\n"))
        self.assertIn("| Încheierea colectării | 27.06.2026 09:08:47, oprire anunțată; ultimul interval al numărătorilor, "
                      "09:00–09:08:47 (8 min 47 s), închis la oprire, cu urmăririle în curs încheiate atunci |", text)
        self.assertIn("| Opriri anunțate / căderi neprevăzute | 0 / 0; plus încheierea colectării, anunțată |", text)
        self.assertIn("| sâm. 27.06 ¹ | 91 | 90 | 0 | 0 | 0 | 1 | 13 |", text)
        self.assertIn("| Din care zilele renumărate (setul publicat) | 42 | 40 | 2 | 0 | 0 | 0 | 5 |", text)
        self.assertNotIn("⊕", text)
        self.assertIn("Fișa de închidere a senzorului: colectarea de la cameră, încheiată la 27.06.2026 09:08:47", ecran)
        self.assertIn("  încheierea colectării          27.06.2026 09:08:47, oprire anunțată (nota paznicului: "
                      "09:08:44)", ecran)
        self.assertEqual(f["inchidere"]["ultimul_interval"]["durata_s"], 527)
        self.assertIsNone(fs.CALE_ABSOLUTA.search(json.dumps(f, ensure_ascii=False)))

    def test_o_taietura_care_nu_e_sfarsitul_ultimului_interval(self):
        with tempfile.TemporaryDirectory() as d:
            dosare = self.scena(Path(d))
            cod, _, err = self.main(self.argumente(dosare, "--pana-la", "2026-06-27 09:08", "--inchidere"))
        self.assertEqual(cod, 2)
        self.assertIn("nu e încheierea colectării", err)

    def test_o_pornire_de_mai_tarziu_nu_schimba_comanda_cu_taietura_scrisa(self):
        # o rulare a camerei în altă zi lasă un fișier mai nou al numărătorilor: comanda cu tăietura scrisă dă aceeași fișă,
        # iar fără ea tăietura ar fi alta, fără nota paznicului, deci fișa se oprește
        with tempfile.TemporaryDirectory() as d:
            dosare = self.scena(Path(d), ziua_urmatoare=True)
            f = fs.fisa(self.T, inchidere=True, nastere=lambda p: self.NASTERI.get(p.name), **dosare)
            self.assertEqual(f["taietura"], "2026-06-27T09:08:47")
            with self.assertRaisesRegex(ValueError, "nu e anunțată"):
                fs.fisa(None, inchidere=True, nastere=lambda p: self.NASTERI.get(p.name), **dosare)

    def test_golul_unei_porniri_de_mai_tarziu_nu_schimba_fisa(self):
        # o pornire a colectării peste două zile: paznicul scrie golul de la ultima dovadă de viață, 09:08:45, până la ea.
        # Golul e chiar încheierea, nu o oprire a ferestrei, deci fișa rămâne aceeași (doar lista fișierelor citite crește);
        # fără --inchidere, golul rămâne o oprire anunțată, tăiată la tăietură
        nastere = lambda p: self.NASTERI.get(p.name)      # noqa: E731
        with tempfile.TemporaryDirectory() as d:
            dosare = self.scena(Path(d))
            inainte = fs.fisa(self.T, inchidere=True, nastere=nastere, **dosare)
            scrie_repornire(dosare["loguri"], self.T - 2, Z(29, 10))
            self.assertEqual([(g.oprire, g.repornire) for g in fs.citeste_goluri(dosare["loguri"])], [(self.T - 2, Z(29, 10))])
            dupa = fs.fisa(self.T, inchidere=True, nastere=nastere, **dosare)
            fara = fs.fisa(self.T, nastere=nastere, **dosare)
        self.assertEqual({k: v for k, v in dupa.items() if k != "fisiere_citite"},
                         {k: v for k, v in inainte.items() if k != "fisiere_citite"})
        self.assertEqual((dupa["opriri"]["anuntate"], dupa["opriri"]["durata_s"]), (0, 0))
        self.assertIn("| Opriri anunțate / căderi neprevăzute | 0 / 0; plus încheierea colectării, anunțată |",
                      fs.tabel_md(dupa))
        self.assertEqual((fara["opriri"]["anuntate"], fara["opriri"]["durata_s"]), (1, 2))

    def test_fara_nota_paznicului_se_opreste(self):
        for nota, cod in ((None, 2), ("2026-06-27T08:58:00", 2), ("2026-06-27T09:18:30", 0)):
            with self.subTest(nota=nota), tempfile.TemporaryDirectory() as d:
                dosare = self.scena(Path(d), nota=nota)
                rezultat, _, err = self.main(self.argumente(dosare, "--pana-la", "2026-06-27 09:08:47", "--inchidere"))
                self.assertEqual(rezultat, cod, err)
                if cod:
                    self.assertIn("oprire anunțată", err)

    def test_dupa_inchidere_nimic_in_primele_10_minute(self):
        # un rând al vegherii la 09:12 (în primele 10 min) oprește fișa; unul la 09:20, nu: ce vine mai târziu nu contează
        for randuri, cod in (((Z(27, 9, 12),), 2), ((Z(27, 9, 20),), 0), ((Z(27, 9, 8),), 0)):
            with self.subTest(randuri=[datetime.fromtimestamp(t).strftime("%H:%M") for t in randuri]), \
                    tempfile.TemporaryDirectory() as d:
                dosare = self.scena(Path(d), randuri_dupa=randuri)
                rezultat, _, err = self.main(self.argumente(dosare, "--pana-la", "2026-06-27 09:08:47", "--inchidere"))
                self.assertEqual(rezultat, cod, err)
        with tempfile.TemporaryDirectory() as d:
            dosare = self.scena(Path(d))
            nasteri = {**self.NASTERI, "viziune_2026-06-27_091500.log": Z(27, 9, 15)}      # o rulare pornită la 09:15
            (dosare["loguri"] / "viziune_2026-06-27_091500.log").write_text("", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "a pornit din nou"):
                fs.fisa(self.T, inchidere=True, nastere=lambda p: nasteri.get(p.name), **dosare)
            scrie_repornire(dosare["loguri"], self.T, Z(27, 9, 14))                       # un gol încheiat la 09:14
            with self.assertRaisesRegex(ValueError, "a pornit din nou"):
                fs.fisa(self.T, inchidere=True, nastere=lambda p: self.NASTERI.get(p.name), **dosare)

    def test_main_refuza_o_fisa_cu_o_cale_absoluta(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            dosare = self.scena(d, paznic_in_plus=["2026-06-27T08:50:00 repornire, încercarea 1: procesul lipsește "
                                                   "(D:\\date\\viziune.err)"])
            js = d / "iesiri" / "inchidere.json"
            cod, ecran, err = self.main(self.argumente(dosare, "--pana-la", "2026-06-27 09:08:47", "--inchidere",
                                                       "--out-json", str(js)))
            self.assertEqual(cod, 2)
            self.assertIn("cale absolută", err)
            self.assertFalse(js.exists())
            self.assertEqual(ecran, "")


def _radacina_jurnale() -> Path:
    """Rădăcina cu jurnalele reale: a depozitului ori, cu ROMANA_JURNALE, a altei copii (cea care a colectat)."""
    return Path(os.environ["ROMANA_JURNALE"]) if os.environ.get("ROMANA_JURNALE") else ROOT


RADACINA_JURNALE = _radacina_jurnale()
DOSARE_REALE = {"loguri": RADACINA_JURNALE / "outputs" / "logs", "dosar_numaratori": RADACINA_JURNALE / "data" / "counts",
                "lanturi": {"lant": (RADACINA_JURNALE / "outputs" / "lant", fs.LANTURI["lant"][1]),
                            "lant_cor": (RADACINA_JURNALE / "outputs" / "lant_cor", fs.LANTURI["lant_cor"][1])}}


def _jurnale_reale() -> bool:
    """Jurnalele colectării de la 01.11, cu datele de creare păstrate (o copie a dosarului le-ar schimba)."""
    loguri = DOSARE_REALE["loguri"]
    pornire = loguri / "viziune_2026-11-01.log"
    if not all(f.exists() for f in (pornire, loguri / "veghe_2026-11-01.csv", loguri / "reporniri_2026-11-05.csv")):
        return False
    t = fs.data_crearii(pornire)
    return t is not None and datetime.fromtimestamp(t).strftime("%Y-%m-%d %H:%M:%S") == "2026-11-01 09:04:46"


@unittest.skipUnless(_jurnale_reale(), "jurnalele reale ale colectării lipsesc (sau datele lor de creare nu s-au păstrat)")
class TestJurnaleReale(unittest.TestCase):
    """Cifrele inventarului pentru M2 (outputs/prezentare/surse_m2/plan_v3/m2_inv_iot.md), la tăietura lui, ale fișei
    publicate din 14.11 și ale fișei de închidere. Doar citire."""

    def test_cifrele_inventarului_la_taietura(self):
        f = fs.fisa(fs.ora("2026-11-05 20:25:31"), **DOSARE_REALE)
        self.assertEqual((f["inceput"], f["durata"]["ore"]), ("2026-11-01T09:04:46", 107.35))
        self.assertEqual(round(100 * f["minute"]["pondere_cu_cadre"], 1), 98.8)
        self.assertEqual(round(100 * f["timp"]["pondere_colectare_pornita"], 1), 98.8)
        self.assertEqual(f["cadre_pe_secunda"]["mediana"], 5.98)
        self.assertEqual((f["pauze"]["numar"], f["pauze"]["durata_s"]), (30, 715))
        # inventarul a dat 14: contorul rulării a doua; prima rulare mai are o creștere (01.11, 18:41), deci 15, în 10 episoade
        self.assertEqual((f["reconectari"]["cresteri_contor"], f["reconectari"]["episoade"]), (15, 10))
        self.assertEqual((f["opriri"]["anuntate"], f["opriri"]["caderi_neprevazute"]), (2, 0))
        self.assertEqual(f["lanturi"]["total"], {"asteptate": 6, "incheiate": 6})
        self.assertEqual(f["caderi_sursa"]["numar"], 0)

    def test_caderile_sursei_din_9_si_10_11(self):
        # veghea s-a oprit cu „fără cadre” la 19:13:50 și la 00:29:27 și a fost pornită din nou la 19:29 și la 01:18
        f = fs.fisa(fs.ora("2026-11-10 10:00"), **DOSARE_REALE)
        self.assertEqual([(x["inceput"], x["sfarsit"], x["in_curs_la_taietura"]) for x in f["caderi_sursa"]["lista"]],
                         [("2026-11-09T19:10:49", "2026-11-09T19:30:00", False),
                          ("2026-11-10T00:26:26", "2026-11-10T01:19:00", False)])
        self.assertEqual(f["opriri"]["caderi_neprevazute"], 0)

    def test_fisa_din_14_11_ramane_aceeasi(self):
        # codul de acum, la tăietura fișei publicate din 14.11: fiecare cheie a ei are aceeași valoare, doar se adaugă câmpuri;
        # fișierele citite pot fi mai multe (jurnalele scrise după calculul ei: dosarul se citește întreg)
        publicata = ROOT / "docs" / "rezultate" / "fisa_senzor_2026-11-14_0000.json"
        if not publicata.exists():
            self.skipTest("fișa publicată din 14.11 lipsește")
        p = json.loads(publicata.read_text(encoding="utf-8"))
        f = fs.fisa(fs.ora("2026-11-14 00:00"), **DOSARE_REALE)

        def doar_cheile_vechi(nou, vechi):
            if isinstance(nou, dict) and isinstance(vechi, dict):
                return {k: doar_cheile_vechi(nou.get(k), v) for k, v in vechi.items()}
            return nou

        for cheie in p:
            if cheie != "fisiere_citite":
                self.assertEqual(doar_cheile_vechi(f[cheie], p[cheie]), p[cheie], cheie)
        self.assertLessEqual(set(p["fisiere_citite"]), set(f["fisiere_citite"]))
        r, v = f["rata_mica"], f["vehicule"]
        self.assertEqual((r["minute"], r["fara_citire"]), (9, {"minute": 2, "alerte": 1}))
        self.assertEqual((v["sferturi_rata_mica"]["numar"], v["sferturi_rata_mica"]["vehicule"]), (7, 6089))
        self.assertEqual((v["total"], v["set_publicat"]["vehicule"]), (785873, 785873))

    def test_fisa_de_inchidere(self):
        if not (DOSARE_REALE["dosar_numaratori"] / "numaratori_2026-11-15.csv").exists():
            self.skipTest("numărătoarea zilei de 15.11 (fișier local, nepublicat) lipsește")
        f = fs.fisa(fs.ora("2026-11-15 09:08:47"), inchidere=True, **DOSARE_REALE)
        i = f["inchidere"]
        self.assertEqual((f["taietura"], f["inceput"], i["nota_paznicului"], i["ultimul_rand_veghe"]),
                         ("2026-11-15T09:08:47", "2026-11-01T09:04:46", "2026-11-15T09:08:44", "2026-11-15T09:07:00"))
        self.assertEqual(i["ultimul_interval"], {"inceput": "2026-11-15T09:00:00", "sfarsit": "2026-11-15T09:08:47",
                                                 "durata_s": 527, "incomplet": True})
        self.assertEqual(f["rata_mica"], {"prag_fps": 3.5, "minute": 18,
                                          "pe_zile": {"2026-11-02": 2, "2026-11-03": 2, "2026-11-04": 1, "2026-11-08": 2,
                                                      "2026-11-10": 1, "2026-11-12": 1, "2026-11-14": 9},
                                          "fara_citire": {"minute": 8, "alerte": 2}})
        c = f["cadre_pe_secunda"]
        self.assertEqual((c["mediana"], c["media"], c["randuri"], c["minim"], c["maxim"]), (6.0, 5.92, 19763, 1.51, 7.46))
        self.assertEqual(c["fara_rata_mica"], {"mediana": 6.0, "media": 5.93, "randuri": 19745})
        v, s = f["vehicule"], f["vehicule"]["sferturi_rata_mica"]
        self.assertEqual((s["numar"], s["vehicule"], v["total"], v["total_fara_sferturi_rata_mica"]),
                         (12, 9575, 852121, 842546))
        self.assertEqual((v["set_publicat"]["vehicule"], v["set_publicat"]["vehicule_fara_sferturi_rata_mica"],
                          v["set_publicat"]["zile"]), (842070, 832495, 14))
        self.assertEqual({z for z, x in v["pe_zile"].items() if not x["renumarata"]}, {"2026-11-15"})
        self.assertEqual((v["pe_zile"]["2026-11-15"]["vehicule"], v["pietoni_total"]), (10051, 348414))
        self.assertEqual((f["minute"]["cu_cadre"], f["minute"]["intregi"], f["minute"]["fara_rand_veghe"]),
                         (19926, 20163, 105))
        self.assertEqual((f["opriri"]["anuntate"], f["opriri"]["caderi_neprevazute"], f["caderi_sursa"]["numar"]), (5, 0, 3))
        # timpul cu cadre, din reuniunea opririlor, pauzelor și căderilor (recalculul independent din 16.11: 0,98621)
        self.assertEqual(f["timp"]["pondere_cu_cadre"], 0.98621)
        self.assertEqual(f["lanturi"]["total"], {"asteptate": 26, "incheiate": 26})
        self.assertIsNone(fs.CALE_ABSOLUTA.search(json.dumps(f, ensure_ascii=False)))


if __name__ == "__main__":
    unittest.main()
