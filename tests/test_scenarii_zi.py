"""Teste pentru alegerea ferestrelor din `romana.bridge.scenarii_zi`: golurile din date, intervalele excluse și refuzul
pe zilele înghețate (date sintetice, dosare temporare, fără SUMO).

Rulare:  set PYTHONPATH=src && python -m unittest discover -s tests
"""
import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pandas as pd

from romana.bridge import scenarii_zi
from romana.bridge.scenarii_zi import alege_ferestre, exclude, hourly_profile, intervale_date

ZI = "2026-10-29"


def t(hhmm: str) -> pd.Timestamp:
    return pd.Timestamp(f"{ZI} {hhmm}")


def numaratori(debit: dict[str, int], lipsa: tuple[str, ...] = ()) -> pd.DataFrame:
    """Numărătorile pe 15 min între 06:00 și 20:00 (intrări = ieșiri = debit / 4 vehicule; implicit 2 000 veh/h),
    fără intervalele din `lipsa`."""
    rows = []
    for s in pd.date_range(t("06:00"), t("20:00"), freq="15min", inclusive="left"):
        if f"{s:%H:%M}" in lipsa:
            continue
        n = debit.get(f"{s:%H:%M}", 2000) // 4
        for tip in ("intrare", "iesire"):
            rows.append({"inceput": s, "sfarsit": s + pd.Timedelta(minutes=15), "tip": tip, "numar": n})
    return pd.DataFrame(rows)


def atinge(fereastra, intervale) -> bool:
    a, b = fereastra
    return any(a <= x < b for x in intervale)


class TestGoluri(unittest.TestCase):
    def test_fereastra_glisanta_nu_sare_golul(self):
        # vârfuri de o parte și de alta a unui gol de o oră: fără grila completă, fereastra 08:30 + 08:45 + 10:00 +
        # 10:15 ar ieși vârful zilei (4 500 veh/h), deși nu e o oră reală
        df = numaratori({"08:30": 5000, "08:45": 5000, "10:00": 4000, "10:15": 4000},
                        lipsa=("09:00", "09:15", "09:30", "09:45"))
        f = alege_ferestre(hourly_profile(df), ZI)
        self.assertEqual(f["varf"], (t("08:00"), t("09:00")))
        gol = [t(x) for x in ("09:00", "09:15", "09:30", "09:45")]
        self.assertFalse(any(atinge(w, gol) for w in f.values()))

    def test_fereastra_fixa_cu_un_sfert_lipsa_iese(self):
        varf = {f"{h}:{m}": 5000 for h in ("15",) for m in ("00", "15", "30", "45")}
        self.assertIn("dimineata", alege_ferestre(hourly_profile(numaratori(varf)), ZI))
        self.assertNotIn("dimineata", alege_ferestre(hourly_profile(numaratori(varf, lipsa=("08:00",))), ZI))

    def test_ziua_fara_goluri_nu_se_schimba(self):
        # fără goluri, grila completă nu adaugă niciun interval
        prof = hourly_profile(numaratori({}))
        self.assertEqual(len(prof), 56)
        self.assertFalse(prof["echilibrat_veh_h"].isna().any())


class TestExcludere(unittest.TestCase):
    def test_specificatia(self):
        self.assertEqual(intervale_date(ZI, ["08:30-09:30"]), {t("08:30"), t("08:45"), t("09:00"), t("09:15")})
        self.assertEqual(intervale_date(ZI, [" 8:30 - 9:00 "]), {t("08:30"), t("08:45")})
        self.assertEqual(intervale_date(ZI, ["23:45-24:00"]), {t("23:45")})
        self.assertEqual(intervale_date(ZI, None), set())
        for gresit in ("08:10-09:00", "09:00-08:30", "08:30-08:30", "08:30:30-09:00", "08:30", "8.30-9.30",
                       "23:45-24:15"):
            with self.assertRaises(SystemExit, msg=gresit):
                intervale_date(ZI, [gresit])

    def test_nicio_ora_completa_da_un_mesaj_clar(self):
        prof = hourly_profile(numaratori({}))
        with self.assertRaises(SystemExit):
            alege_ferestre(exclude(prof, intervale_date(ZI, ["06:00-20:00"])), ZI)

    def test_varful_ocoleste_intervalele_excluse(self):
        df = numaratori({"08:30": 6000, "08:45": 6000, "09:00": 6000, "09:15": 6000, "15:00": 4000, "15:15": 4000,
                         "15:30": 4000, "15:45": 4000})
        excl = intervale_date(ZI, ["08:30-09:30"])
        f = alege_ferestre(exclude(hourly_profile(df), excl), ZI)
        self.assertEqual(f["varf"], (t("15:00"), t("16:00")))
        self.assertFalse(any(atinge(w, excl) for w in f.values()))
        self.assertIn("dimineata", f)          # 07:30–08:30 nu atinge intervalele excluse


class TestZileInghetate(unittest.TestCase):
    """TN-05: scenariile măsurii vechi din 28 și 29.10 sunt publicate, deci `main` le refuză înainte de orice citire ori
    scriere. Numărătorile și cererea stau în dosare temporare, iar `build_demand.main` e înlocuit (fără SUMO)."""

    VARF = {f"15:{m}": 5000 for m in ("00", "15", "30", "45")}

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        self.counts, self.dem = d / "counts", d / "demand"
        self.counts.mkdir()
        self.dem.mkdir()
        self.build = mock.Mock()
        self.citeste = mock.Mock(wraps=pd.read_csv)
        for obiect, nume, val in ((scenarii_zi, "COUNTS_DIR", self.counts), (scenarii_zi, "COUNTS_COR_DIR", self.counts),
                                  (scenarii_zi, "DEMAND_DIR", self.dem), (scenarii_zi, "EXCLUDERI_COR", d / "nu_exista.json"),
                                  (scenarii_zi, "intervale_incetinite", mock.Mock(return_value=set())),
                                  (scenarii_zi.build_demand, "main", self.build), (scenarii_zi.pd, "read_csv", self.citeste)):
            p = mock.patch.object(obiect, nume, val)
            p.start()
            self.addCleanup(p.stop)

    def scrie(self, zi: str) -> None:
        """Numărătorile din `numaratori`, mutate pe ziua dată, cu toate coloanele CSV-ului real."""
        df = numaratori(self.VARF)
        for c in ("inceput", "sfarsit"):
            df[c] = df[c] + (pd.Timestamp(zi) - pd.Timestamp(ZI))
        df["origine"], df["destinatie"], df["vehicul"] = "magheru", "dacia", "passenger"
        df.to_csv(self.counts / f"numaratori_{zi}.csv", index=False)

    def test_refuz_pe_28_si_29_fara_nimic_citit_ori_scris(self):
        self.assertEqual(scenarii_zi.ZILE_INGHETATE, ("2026-10-28", "2026-10-29"))
        for zi in scenarii_zi.ZILE_INGHETATE:
            self.scrie(zi)
            # a doua: comanda lanțului din 30.10 (`test_lant_zilnic`, LANT_30_10)
            for extra in ([], ["--exclude", "08:30-09:00"], ["--masura", "veche", "--fara-incetinite"]):
                with self.subTest(zi=zi, extra=extra):
                    with self.assertRaises(SystemExit) as e:
                        scenarii_zi.main(["--zi", zi, *extra])
                    self.assertIn(f"zi_{zi}_*", str(e.exception.code))
        self.citeste.assert_not_called()
        self.build.assert_not_called()
        self.assertEqual(list(self.dem.iterdir()), [])

    def test_doar_analiza_masura_noua_si_alte_zile_merg(self):
        for zi, extra in (("2026-10-28", ["--doar-analiza"]), ("2026-10-29", ["--masura", "cor", "--doar-analiza"])):
            self.scrie(zi)
            with self.subTest(zi=zi, extra=extra), contextlib.redirect_stdout(io.StringIO()):
                scenarii_zi.main(["--zi", zi, *extra])
        self.build.assert_not_called()
        self.assertEqual(list(self.dem.iterdir()), [])
        self.scrie("2026-10-30")
        with contextlib.redirect_stdout(io.StringIO()):
            scenarii_zi.main(["--zi", "2026-10-30"])
        self.assertEqual(self.build.call_count, 7)     # vârf, liniștit, trei ferestre fixe, vârf ×1,2, liniștit ×0,8
        self.assertTrue((self.dem / "zi_2026-10-30_rezumat.json").exists())


if __name__ == "__main__":
    unittest.main()
