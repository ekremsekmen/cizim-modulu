# -*- coding: utf-8 -*-
"""GECE TARAMASI ( araclar/gece — 28 Kas, plan cikti/devir/GECE_TARAMASI_PLANI.md ).

Gecenin kendisi GitHub'da koşar ( .github/workflows/gece.yml );  burada:
  · üretim belirlenimli:  aynı tohum aynı düzenler, bir düzen ötekilerden bağımsız yeniden kurulur;
  · DENETÇİLER BOŞUNA GEÇMEZ:  her değişmeze yapay bir bozulma sokulur, gecenin onu bulduğu sınanır
    ( yoksa gece "temiz" der ama hiçbir şeye bakmıyordur );
  · bilinen bulgu düşürmez, yenisi düşürür;
  · KALICI REGRESYON LİSTESİ ( testler/gece_bulgulari.json ):  gecenin bulup düzeltilen her düzeni burada
    her PR'da yeniden denetlenir — bulunan hata geri gelemez.
"""

import contextlib
import copy
import io
import json
import os
import tempfile
import time
import unittest
from unittest import mock

from fastapi.responses import JSONResponse

from araclar import avan_tarama
from araclar import gece
from araclar import tarama
from tasarim import alanlar
from testler import test_yerlesim_saglamligi
from uclar import cizim_uclari
from uclar import uygulama_uclari
from testler.yavas import yavas

TOHUM = 20261128


def _cizim(kimlik="A/0", **degisen):
    v = test_yerlesim_saglamligi.standart_istek(1000, True, "Sağ")
    v["asansorler"][0].update(degisen)
    return {"kimlik": kimlik, "tur": "cizim", "veri": v, "tanim": "deneme", "degisen": list(degisen.items())}


def _yanit(**d):
    return JSONResponse(d)


def _hesap(genel="UYGUN DEĞİL"):
    return _yanit(aktif=True, asansorler=[{"aktif": True, "ozet": {"genel_sonuc": genel}}])


def _kurallar(bulgu):
    return sorted({k for k, _ in bulgu})


class Uretim(unittest.TestCase):
    def test_ayni_tohum_ayni_duzenler(self):
        a = gece.uret(TOHUM, {"A": 6, "C": 4, "B": 3})
        self.assertEqual(
            json.dumps(a, sort_keys=True, default=str),
            json.dumps(gece.uret(TOHUM, {"A": 6, "C": 4, "B": 3}), sort_keys=True, default=str),
        )
        self.assertNotEqual(
            json.dumps(a, default=str),
            json.dumps(gece.uret(TOHUM + 1, {"A": 6, "C": 4, "B": 3}), default=str),
        )
        #  Bir düzen ötekilerin sayısından bağımsız:  --duzen ile aynen kurulur
        self.assertEqual(gece.duzen(TOHUM, "A/5"), next(d for d in a if d["kimlik"] == "A/5"))
        self.assertEqual(gece.duzen(TOHUM, "B/2"), next(d for d in a if d["kimlik"] == "B/2"))
        self.assertEqual([d["kimlik"] for d in a][:3], ["A/0", "A/1", "A/2"])

    def test_katman_a_olagan_araliginda(self):
        """A yalnız olağan aralıkta oynatır;  seçim o yerleşimde geçerli seçenekten."""
        for d in gece.uret(TOHUM, {"A": 40}):
            for k, x in d["degisen"]:
                if k in alanlar.OLAGAN:
                    alt, ust = alanlar.OLAGAN[k]
                    self.assertTrue(alt <= x <= ust, (d["kimlik"], k, x))


@mock.patch.object(uygulama_uclari, "api_uygulama_coklu", return_value=_hesap())
class DenetcilerBosunaGecmez(unittest.TestCase):
    """Her değişmez:  yapay bozulma → bulgu;  bozulma yoksa bulgu yok."""

    def setUp(self):
        gece.kur_yakalayicilar()
        gece._yakalananlari_al()

    def test_d1_cokme(self, _h):
        with mock.patch.object(cizim_uclari, "api_cizimler", side_effect=RuntimeError("bozuk")):
            self.assertEqual(_kurallar(gece.denetle_cizim(_cizim())[0]), ["D1"])

    def test_d2_yutulan_hata(self, _h):
        def yutar(_g):
            try:
                {}["yok"]
            except KeyError:
                pass
            return []

        with (
            mock.patch.object(cizim_uclari, "api_cizimler", return_value=_yanit(aktif=True, cizimler=[])),
            mock.patch.object(tarama, "denetle", side_effect=yutar),
        ):
            self.assertEqual(_kurallar(gece.denetle_cizim(_cizim())[0]), ["D2"])

    def test_d3_sizinti_ama_girilen_degil(self, _h):
        y = _yanit(aktif=False, hata=["Kuyu genişliği None mm"], cizimler=[])
        with (
            mock.patch.object(cizim_uclari, "api_cizimler", return_value=y),
            mock.patch.object(tarama, "merdiven_sebep_mi", return_value=[]),
        ):
            self.assertIn("D3", _kurallar(gece.denetle_cizim(_cizim())[0]))
        #  Kullanıcının yazdığı "inf"i geri söylemek sızıntı değil
        y = _yanit(aktif=False, hata=["Kuyu genişliği = inf  ( sayı değil )"])
        with mock.patch.object(cizim_uclari, "api_cizimler", return_value=y):
            self.assertEqual(gece.denetle_cizim(_cizim("C/0", kuyu_genisligi="inf"))[0], [])

    def test_d4_cizim_tutarsiz(self, _h):
        with (
            mock.patch.object(cizim_uclari, "api_cizimler", return_value=_yanit(aktif=True, cizimler=[])),
            mock.patch.object(tarama, "denetle", return_value=["kuyu_plani: zincir kapanmıyor"]),
        ):
            self.assertEqual(_kurallar(gece.denetle_cizim(_cizim())[0]), ["D4"])

    def test_d5_hesap_cizimle_celisir(self, h):
        h.return_value = _hesap("UYGUNDUR")
        y = _yanit(aktif=False, hata=["X sığmıyor"], cizimler=[])
        with (
            mock.patch.object(cizim_uclari, "api_cizimler", return_value=y),
            mock.patch.object(tarama, "merdiven_sebep_mi", return_value=[]),
        ):
            self.assertEqual(_kurallar(gece.denetle_cizim(_cizim())[0]), ["D5"])

    def test_d6_merdiven(self, _h):
        y = _yanit(aktif=False, hata=["X sığmıyor"], cizimler=[])
        with (
            mock.patch.object(cizim_uclari, "api_cizimler", return_value=y),
            mock.patch.object(tarama, "merdiven_sebep_mi", return_value=["M-G1:  merdiven retin sebebi"]),
        ):
            self.assertEqual(_kurallar(gece.denetle_cizim(_cizim())[0]), ["D6"])

    def test_d7_olagan_disi_reddedilmez(self, _h):
        y = _yanit(aktif=True, cizimler=[])
        red = ["Kuyu duvarı kalınlığı:  olağan dışı"]
        with (
            mock.patch.object(cizim_uclari, "api_cizimler", return_value=y),
            mock.patch.object(tarama, "denetle", return_value=[]),
            mock.patch.object(gece, "_kapi_reddi", return_value=red),
        ):
            self.assertEqual(
                _kurallar(gece.denetle_cizim(_cizim("C/0", kuyu_duvar_kalinligi=3000))[0]), ["D7"]
            )
        #  Gerçek uçlar ( sahtesiz ):  olağan dışı kabin ağırlığı ( 4.000 kg;  olağan 140 – 3.500 — çizimi
        #  değiştirmez ) ve olağan dışı duvar ( 1.000 mm;  olağan üst 750 ) geçer ve tutarlı;  tavanı aşan
        #  duvar ( 30.000 mm ) kapıda reddedilir
        self.assertEqual(gece.denetle_cizim(_cizim("C/0", kabin_agirligi=4000))[0], [])
        self.assertEqual(gece.denetle_cizim(_cizim("C/2", kuyu_duvar_kalinligi=1000))[0], [])
        self.assertEqual(gece.denetle_cizim(_cizim("C/1", kuyu_duvar_kalinligi=30000))[0], [])

    def test_d7_okunmayan_alan_bulgu_degil(self, _h):
        """Ölçüyle girişte kot kutuları okunmaz ( gorunum.kip_disi ):  tavanı aşan kotu kapının
        geçirmesi doğru ( 4 Ara gece C/65, C/193, C/223, C/275 ).  Kotla girişte aynı değer okunur
        ve reddedilir;  kapı geçirseydi D7 yine bulurdu ( denetçi körleşmez )."""
        olcuyle = _cizim("C/0", kuyu_dibi_kotu=5001)["veri"]
        self.assertEqual(gece._d7(olcuyle, [("kuyu_dibi_kotu", 5001)]), [])
        kotla = _cizim("C/0", durak_kotlari="-3,00; ±0,00; +3,20; +6,40", kuyu_dibi_kotu=5001)["veri"]
        self.assertTrue(gece._kapi_reddi(kotla))
        with mock.patch.object(gece, "_kapi_reddi", return_value=None):
            self.assertEqual(_kurallar(gece._d7(kotla, [("kuyu_dibi_kotu", 5001)])), ["D7"])

    def test_g_secicinin_guvencesi(self, _h):
        r = {
            "ihlal": ['G1:  istenen ölçüyle seçici yine "gereken" diyor'],
            "hukum": {"durum": "gereken"},
            "guvence": [],
        }
        with mock.patch.object(avan_tarama, "dene", return_value=r):
            b, bilgi = gece.denetle_avan({"kimlik": "B/0", "tur": "avan", "veri": [800, True, {}]})
        self.assertEqual(_kurallar(b), ["G"])
        self.assertEqual(bilgi["durum"], "gereken")


class Rapor(unittest.TestCase):
    def test_bilinen_dusurmez_yenisi_dusurur(self):
        sonuclar = [
            {
                "kimlik": "A/0",
                "durum": "ret",
                "bulgu": [("D5", "çizim reddediyor ( X ) ama hesap:  UYGUNDUR")],
                "sure": 1.0,
            },
            {"kimlik": "A/1", "durum": "çizildi", "bulgu": [("D4", "kuyu_plani: zincir")], "sure": 2.0},
        ]
        bilinen = [{"kural": "D5", "icerir": "( X )", "aciklama": "deneme"}]
        metin, yeni = gece.ozet(TOHUM, sonuclar, bilinen)
        self.assertEqual(yeni, 1)
        self.assertIn("--duzen A/1", metin)
        self.assertIn("Bilinen ( açık )", metin)

    def test_sure_butcesi_bitenleri_raporlar(self):
        """12 Ara:  CI işi süre sınırında kesilince parçanın hiçbir sonucu raporlanmıyordu.  Bütçe dolunca
        bitenler raporlanır, bakılamayanlar ayrı ( bulgu değil — iş düşmez )."""
        with (
            tempfile.TemporaryDirectory() as k,
            mock.patch.object(gece, "CIKTI", k),
            mock.patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": ""}),
            contextlib.redirect_stdout(io.StringIO()) as cikti,
        ):
            t0 = time.monotonic()
            kod = gece.tara(TOHUM, {"A": 0, "C": 0, "B": 3}, isci=1, butce=0.002)
            self.assertLess(time.monotonic() - t0, 60)
            with open(os.path.join(k, str(TOHUM), "parca1.md"), encoding="utf-8") as f:
                metin = f.read()
        self.assertEqual(kod, 0)
        self.assertIn("SÜRE BÜTÇESİ DOLDU", cikti.getvalue())
        self.assertIn("Süre bütçesi doldu:  3 düzene bakılamadı", metin)
        self.assertIn("`B/2`  başlamadı", metin)

    def test_yarim_kalanlar_raporda(self):
        metin, yeni = gece.ozet(
            TOHUM,
            [{"kimlik": "B/0", "durum": "uygun", "bulgu": [], "sure": 3.0}],
            [],
            [("B/1", 1500.0), ("B/2", None)],
        )
        self.assertEqual(yeni, 0)
        self.assertIn("- `B/1`  25 dk sürüyordu", metin)
        self.assertIn("- `B/2`  başlamadı", metin)


class Regresyon(unittest.TestCase):
    @yavas("2,5 dk")
    def test_kalici_liste_temiz(self):
        """Gecenin bulup düzeltilen düzenleri ( testler/gece_bulgulari.json ) bugün bulgu vermez."""
        kotu = [(k, b) for k, b in gece.regresyon() if b]
        self.assertEqual(kotu, [], kotu)

    def test_liste_bicimi(self):
        for d in gece._oku(gece.BULGULAR) + [copy.deepcopy(gece.duzen(TOHUM, "A/0"))]:
            self.assertEqual(set(d) >= {"kimlik", "tur", "veri", "tanim"}, True, d.keys())
        for b in gece._oku(gece.BILINEN):
            self.assertEqual(set(b), {"kural", "icerir", "aciklama"}, b)


if __name__ == "__main__":
    unittest.main()
