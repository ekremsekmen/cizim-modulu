"""AVAN SEÇİCİSİ ( uclar/avan_secici — 12 Kas, kullanıcı:  "avan projesine de çizim;  elde
yalnız mimari var, buraya en doğru asansör" ).  Sözleşmesi:

  · "uygun" dönen istek uygulamanın kendi uçlarından TEMİZ çıkar ( çizim sorunsuz;  hesabın
    düşen bölümü varsa yalnız seçicinin "acik_bolumler"de söylediği ÜRÜN bölümleri — avanı
    bağlayan bölümler hep uygun ) — seçicinin kendi sınamasına güvenilmez, ayrı yoldan sorulur.
  · Mimarın verdikleri ( kuyu, kotlar, yük, hız ) istekte AYNEN durur;  kabin kartınkidir ( standarda
    uyuyorsa — 24 Kas ), kartta yoksa paketinki.
  · Sığmayan kuyuda asansör dönmez:  ya mimardan istenecek ölçü ( o ölçüyle temiz ) ya da sebep.
"""

import asyncio
import contextlib
import copy
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from cizim import katlar, kopru
from uclar import avan_cizim_uclari, avan_secici, avan_uclari, care_uclari, cizim_uclari, uygulama_uclari
from yollar import KOK
from testler.yavas import yavas

PAKETLER = avan_secici.paketler()
KABIN = ("beyan_yuku", "kabin_genisligi", "kabin_derinligi", "kapi_genisligi")


def mimari(t, **degisen):
    """Taslağın kendi kuyusu ve kotları, mimarın vereceği biçimde."""
    a, pg = t["asansor"], t["proje_geneli"]
    m = {k: a[k] for k in ("beyan_yuku", "beyan_hizi", *avan_secici.MIMARI) if k in a}
    m["mk_yok"] = pg.get("mk_yok") == "true"
    m.update({k: pg[k] for k in avan_secici.MIMARI_GENEL if k in pg})
    m.update(degisen)
    return m


def kot(metin, ek_mm):
    mm, hata = katlar.kot_oku(metin)
    assert hata is None, hata
    return katlar.kot_metni(mm + ek_mm)


@contextlib.contextmanager
def yavas_saat(adim=30.0):
    """Yavaş, yüklü bilgisayar:  seçicinin her sınaması saati adim sn ilerletir."""
    saat = [0.0]
    asil = care_uclari.girdi_durumu

    def yavas(v, i):
        saat[0] += adim
        return asil(v, i)

    sahte = mock.Mock(time=lambda: saat[0], monotonic=lambda: saat[0])
    with mock.patch.object(care_uclari, "girdi_durumu", yavas), mock.patch.object(avan_secici, "time", sahte):
        yield saat


#  30 Kas:  1250-md / 1275-md 1:1 dişli ( taslaklar boş kabini ofis tablosundan alır ).  Kendi
#  kuyusunda önce denenen arkanın sığdığı paket ve yerleşim adaylarının sınama sayısı ( varsayılanı
#  makine daireli 1:1'de 2, öbürlerinde 1 ).
ARKA_SIGAN = {"1275-md": "Arka"}
KENDI_SINAMA = {"1250-md": 3, "1275-md": 1}


class AvanSecici(unittest.TestCase):
    def temiz(self, r):
        """Uygulamanın uçlarından:  çizim sorunsuz;  hesabın düşen bölümleri seçicinin
        söyledikleri ( acik_bolumler ), onlar da avanı bağlamayan ürün bölümleri."""
        v = r["istek"]
        h = json.loads(uygulama_uclari.api_uygulama_coklu(copy.deepcopy(v)).body)
        self.assertTrue(h["aktif"], h.get("hata"))
        dusen = sorted(
            b["kimlik"]
            for b in h["asansorler"][0]["bolumler"]
            if (b.get("sonuc") or {}).get("uygun") is False
        )
        self.assertEqual(dusen, r["acik_bolumler"])
        self.assertFalse(set(dusen) & avan_secici.AVAN_BOLUMLERI)
        if not dusen:
            self.assertEqual(h["proje_hukmu"]["durum"], "uygun", h["proje_hukmu"])
        c = json.loads(cizim_uclari.api_cizimler(copy.deepcopy(v)).body)
        self.assertTrue(c["aktif"], c.get("hata"))
        self.assertFalse(c.get("hata"))

    def mimari_aynen(self, m, v):
        a = {**v["proje_geneli"], **v["asansorler"][0]}
        for k in ("beyan_yuku", "beyan_hizi", *avan_secici.MIMARI, *avan_secici.MIMARI_GENEL):
            if k in m:
                self.assertEqual(a[k], avan_secici._metin(m[k]), k)

    def test_paketin_kendi_kuyusu(self):
        """Her yük, makine dairesiz ve daireli:  taslağın kuyusunda taslağın kendisi."""
        #  Açılışın taslakları ( yalnız avanın hazır asansörleri:  testler/test_avan_paketleri )
        taslaklar = [t for t in PAKETLER.values() if "acik_bolumler" not in t]
        self.assertEqual(len(taslaklar), 10)
        for t in taslaklar:
            with self.subTest(t["kimlik"]):
                m = mimari(t)
                r = avan_secici.sec(m)
                self.assertEqual(r["durum"], "uygun", r)
                self.assertEqual(r["paket"], t["kimlik"])
                self.assertEqual(r["acik_bolumler"], [])
                #  "uygun"da denenen yerleşim söylenmez ( yalnız "gereken" / "sigmaz" )
                self.assertNotIn("denenen", r)
                self.assertNotIn("yerlesim", r)
                self.mimari_aynen(m, r["istek"])
                a = r["istek"]["asansorler"][0]
                self.assertEqual({k: a[k] for k in KABIN}, {k: t["asansor"][k] for k in KABIN})
                #  Kendi kuyusunda ağırlık paketin yerinde ( yanda ):  arka sığmaz — 1275-md'nin kuyusu
                #  kabinden 600 derin, makine daireli 1:1'de önce denenen arka sığar ( 30 Kas )
                self.assertEqual(a["agirlik_yeri"], ARKA_SIGAN.get(t["kimlik"], t["asansor"]["agirlik_yeri"]))
                #  Kendi kuyusunda ürün araması yok — sınama sayısı yerleşim adaylarınınki:  makine daireli
                #  1:1'de önce arka denenir ( 13 Kas ), o da bir sınama;  1250-md'de yanın ilk adayı
                #  ( kabin ağırlığın yanına kaymış ) da sığmaz
                once_arka = avan_secici._once_arka(t, m)
                self.assertEqual(
                    once_arka, t["kimlik"] in ("630-md", "800-md", "1000-md", "1250-md", "1275-md")
                )
                self.assertEqual(r["sinama"], KENDI_SINAMA.get(t["kimlik"], 2 if once_arka else 1))

    def test_genis_kuyu(self):
        """12 Kas ölçümü:  paket 100 mm geniş kuyuda bile düşüyordu ( makine dairesizde halat
        sapması, korkuluk ).  Kabin ağırlığın yanına kayar, kabin büyümez."""
        for anahtar in ((630, True), (1000, True), (1275, True), (800, False), (1250, False)):
            t = PAKETLER[anahtar]
            with self.subTest(t["kimlik"]):
                gen = int(t["asansor"]["kuyu_genisligi"]) + 300
                ek = {"mk_genislik": int(t["proje_geneli"]["mk_genislik"]) + 300} if not anahtar[1] else {}
                #  Geniş kuyuda kabinin öbür yanı açılır ( > 0,30 m ):  korkuluk, kuyu üstü + 0,40
                m = mimari(
                    t, kuyu_genisligi=gen, kuyu_tavani_kotu=kot(t["asansor"]["kuyu_tavani_kotu"], 400), **ek
                )
                if not anahtar[1]:
                    m["md_zemini_kotu"] = kot(t["asansor"]["md_zemini_kotu"], 400)
                r = avan_secici.sec(m)
                self.assertEqual(r["durum"], "uygun", r)
                self.mimari_aynen(m, r["istek"])
                a = r["istek"]["asansorler"][0]
                self.assertEqual({k: a[k] for k in KABIN}, {k: t["asansor"][k] for k in KABIN})
                self.temiz(r)

    def test_kuyu_ustu_yetmiyorsa_mimardan_istenir(self):
        """Geniş kuyuda korkuluk gerekir, kuyu üstü yetmez:  asansör "uygun" dönmez;
        mimardan istenecek kuyu tavanı kotu döner ve o kotla temizdir.  Kuyu üstü taslağınkinden
        500 kısa ( 24 Kas:  korkuluğun dışındaki parçaya 0,10 m açıklık — taslağın kuyu üstü
        geniş kuyuda da artık yetiyor;  eskiden +19,38 istenirdi.  25 Kas:  küpeşte tavana asılı
        parçalardan da içeri alınınca 200 kısası da kurulur — 400 kısası kurulur, 500 kısası değil ).

        İSTENEN KOT EN KÜÇÜĞÜNE İNER ( 24 Kas ):  çare bulucunun türevi sorunu o an bağlayan parçaya
        göre fazla istiyordu ( +19,37 — +19,18 yetiyordu );  seçici kotu da ikili aramayla en küçük
        yeterli değere indirir.  400 kısası kurulduğu için istenen kot taslağınkinin en az 400
        altındadır."""
        t = PAKETLER[(630, True)]
        genis = int(t["asansor"]["kuyu_genisligi"]) + 300
        taslagin, _h = katlar.kot_oku(t["asansor"]["kuyu_tavani_kotu"])
        #  Önkoşul:  taslağın 400 kısası bu kuyuda yetiyor
        self.assertEqual(
            avan_secici.sec(
                mimari(t, kuyu_genisligi=genis, kuyu_tavani_kotu=kot(t["asansor"]["kuyu_tavani_kotu"], -400))
            )["durum"],
            "uygun",
        )
        for kisa in (500,):
            m = mimari(t, kuyu_genisligi=genis, kuyu_tavani_kotu=kot(t["asansor"]["kuyu_tavani_kotu"], -kisa))
            r = avan_secici.sec(m)
            self.assertEqual(r["durum"], "gereken", r)
            self.assertEqual([g["anahtar"] for g in r["gereken"]], ["kuyu_tavani_kotu"])
            (g,) = r["gereken"]
            self.assertEqual(g["eski"], m["kuyu_tavani_kotu"])
            eski, _h = katlar.kot_oku(g["eski"])
            yeni, hata = katlar.kot_oku(g["yeni"])
            self.assertIsNone(hata)
            self.assertGreater(yeni, eski)
            self.assertLessEqual(yeni, taslagin - 400, (kisa, g))
            self.assertTrue(g["sebep"])
            #  İstenen kotla seçici "uygun" der
            r2 = avan_secici.sec({**m, "kuyu_tavani_kotu": g["yeni"]})
            self.assertEqual(r2["durum"], "uygun", r2)
            self.temiz(r2)

    @yavas("2,5 dk")
    def test_kuyu_dibi_yetmiyorsa_en_kucugu_istenir(self):
        """Kuyu dibi kotu da küçültülür ( 24 Kas ):  taslağın kuyusunda kuyu dibi 800 sığ ( sığınma
        yüksekliği yetmez ) — çare bulucunun türevi kuyu dibini fazla derin istiyordu.  Küçültme
        aşağı doğrudur ( mimarınkinden önerilene ):  istenen kot mimarınkinden derin, çare
        bulucununkinden ( küçültmesiz seçim ) sığ, taslağınkinden derin değil;  onunla seçici "uygun" der."""
        t = PAKETLER[(630, True)]
        m = mimari(t, kuyu_dibi_kotu=kot(t["asansor"]["kuyu_dibi_kotu"], 800))

        def istenen(r):
            self.assertEqual(r["durum"], "gereken", r)
            self.assertEqual([g["anahtar"] for g in r["gereken"]], ["kuyu_dibi_kotu"])
            return katlar.kot_oku(r["gereken"][0]["yeni"])[0]

        with (
            mock.patch.object(avan_secici, "_kucult", lambda v, d, gereken, *_a, **_k: (v, d, gereken)),
            mock.patch.object(avan_secici, "_istegi_kucult", lambda *_a: None),
        ):
            ham = istenen(avan_secici.sec(m))
        r = avan_secici.sec(m)
        yeni = istenen(r)
        self.assertEqual(r["gereken"][0]["eski"], m["kuyu_dibi_kotu"])
        self.assertLess(yeni, katlar.kot_oku(m["kuyu_dibi_kotu"])[0])
        self.assertGreater(yeni, ham)
        self.assertGreaterEqual(yeni, katlar.kot_oku(t["asansor"]["kuyu_dibi_kotu"])[0])
        r2 = avan_secici.sec({**m, "kuyu_dibi_kotu": r["gereken"][0]["yeni"]})
        self.assertEqual(r2["durum"], "uygun", r2)
        self.temiz(r2)

    def test_hiz_degisince_urun_degisir(self):
        """1,6 m/s, 10 durak:  enerji biriktirmeli tampon olmaz ( m.5.8.1.5 ), motor büyür."""
        t = PAKETLER[(630, True)]
        n, h = 10, 2900
        son = (n - 1) * h
        m = mimari(
            t,
            beyan_hizi=1.6,
            durak_kotlari="; ".join(katlar.kot_metni(j * h) for j in range(n)),
            kuyu_dibi_kotu=katlar.kot_metni(-1800),
            kuyu_tavani_kotu=katlar.kot_metni(son + 4600),
        )
        r = avan_secici.sec(m)
        self.assertEqual(r["durum"], "uygun", r)
        self.assertIn("Hidrolik", r["secimler"]["tampon_tipi"])
        self.assertGreater(float(r["secimler"]["motor_gucu"]), float(t["asansor"]["motor_gucu"]))
        self.assertEqual(r["acik_bolumler"], [])
        self.temiz(r)

    def test_urun_bolumu_avani_engellemez(self):
        """Kullanıcı ( 12 Kas ):  "tahrikle alakalı bir işimiz yok ki, avan projesi bu".
        2500 kg'da ürün bölümleri ( askı halatları, kabin rayları ) hiçbir seçimle geçmiyor;  asansör yine
        çizilir, geçmeyen bölüm söylenir.  Avanı bağlayan bölüm ise hep engeldir.  ( Örnek 30 Kas'a dek
        1250 kg 1,6 m/s, 1 Ara'ya dek 1600 kg'dı:  boş kabin ofis tablosundan alınınca ikisinde de seçici
        her bölümü geçiriyor. )"""
        t = PAKETLER[(2500, True)]
        r = avan_secici.sec(mimari(t))
        self.assertEqual(r["durum"], "uygun", r)
        self.assertTrue(r["acik_bolumler"])
        self.assertLessEqual(set(r["acik_bolumler"]), set(t["acik_bolumler"]))
        self.temiz(r)

    def test_beyan_aynen_durur(self):
        """Avanın beyanı ( askı oranı, makine tipi ) verilmişse istekte aynen durur;  paketin
        ürünü ona göre aranır.  Beyanla kurulamayan, paketin askısıyla kurulabilen kuyuda
        asansör DÖNMEZ:  kartta değişecek değerler döner ( en az değişiklik, doğrulanmış )."""
        t = PAKETLER[(1275, False)]
        r = avan_secici.sec(mimari(t, aski_orani=1, makine_tipi="Dişlisiz"))
        self.assertEqual(r["durum"], "uygun", r)
        a = r["istek"]["asansorler"][0]
        self.assertEqual((a["aski_orani"], a["makine_tipi"]), ("1", "Dişlisiz"))
        self.temiz(r)
        #  Makine daireli 630 ( paket 1:1 dişli ):  2:1 dişlisiz beyanı da kurulur — ikinci
        #  yerleşim adayı askı kasnaklarını kabin üstüne alır ( 14 Kas;  13 Kas'ta kurulamıyordu )
        t = PAKETLER[(630, False)]
        r = avan_secici.sec(mimari(t, aski_orani=2, makine_tipi="Dişlisiz"))
        self.assertEqual(r["durum"], "uygun", r)
        a = r["istek"]["asansorler"][0]
        self.assertEqual(
            (a["aski_orani"], a["makine_tipi"], a["aski_duzeni"]), ("2", "Dişlisiz", "Kabin üstü")
        )
        self.temiz(r)
        #  Makine dairesizde 1:1 çizilmez ( programın kuralı ):  asansör DÖNMEZ, karta 2:1
        t = PAKETLER[(630, True)]
        m = mimari(t, aski_orani=1)
        r = avan_secici.sec(m)
        self.assertEqual(r["durum"], "beyan", r)
        self.assertNotIn("istek", r)
        self.assertEqual(
            [(b["anahtar"], b["eski"], b["yeni"]) for b in r["beyan"]], [("aski_orani", "1", "2")]
        )
        r = avan_secici.sec({**m, **{b["anahtar"]: b["yeni"] for b in r["beyan"]}})
        self.assertEqual(r["durum"], "uygun", r)
        self.temiz(r)

    def test_agirlik_sigmazsa_arkaya(self):
        """Kullanıcı ( 14 Kas ):  "önce yan, sığmazsa arka".  Paketin kuyusunda ağırlık yanda
        kalır ( test_paketin_kendi_kuyusu );  dar ve derin kuyuda yan yerleşim mimarın
        ölçüleriyle kurulamaz — ağırlık arkaya alınır, programın arka kurallarıyla ( 2:1 askı
        kabin üstünde, makine dairesizde makine bina yapısına oturur ).  Sonuç yine doğrulanmış."""
        t = PAKETLER[(630, True)]
        self.assertEqual(t["asansor"]["agirlik_yeri"], "Sağ")
        m = mimari(t, kuyu_genisligi=1650, kuyu_derinligi=2300)
        #  YAVAŞ BİLGİSAYARDA AYNI SONUÇ ( 16 Kas — bütçe sınama sayısıdır, saat değil ):  bu arama
        #  28 sınama, hızlı makinede ~22 sn.  Eski saat sınırında ( 24 sn ) yüklü CI makinesi 6.
        #  sınamada kesiyor, "sığmaz" diyordu ( PR #141 ).  Burada her sınama saati 30 sn ilerletir
        with yavas_saat():
            r = avan_secici.sec(m)
        self.assertEqual(r["durum"], "uygun", r)
        a = r["istek"]["asansorler"][0]
        self.assertEqual(
            (a["agirlik_yeri"], a["aski_duzeni"], a["makine_raya_biniyor"]),
            ("Arka", "Kabin üstü", "Bina yapısına"),
        )
        self.mimari_aynen(m, r["istek"])
        self.assertEqual({k: a[k] for k in KABIN}, {k: t["asansor"][k] for k in KABIN})
        self.temiz(r)
        #  Makine daireli 1:1:  askı kasnağı da makine kirişi de yok — yalnız ağırlığın yeri
        t = PAKETLER[(630, False)]
        r = avan_secici.sec(mimari(t, kuyu_genisligi=1700, kuyu_derinligi=2400))
        self.assertEqual(r["durum"], "uygun", r)
        a = r["istek"]["asansorler"][0]
        self.assertEqual(a["agirlik_yeri"], "Arka")
        self.assertNotIn("aski_duzeni", a)
        self.temiz(r)

    def test_agirlik_yerinin_sirasi(self):
        """Kullanıcı ( 13 Kas ):  "makine dairesiz 2:1 askılı asansörde ilk denenecek yanda ağırlık,
        makine daireli 1:1 askıda ilk denenecek arkada ağırlık".  İkisinin de sığdığı kuyuda
        ( paketinkinden 550 mm derin ) ilk denenen seçilir;  ikisi de doğrulanmıştır."""
        for anahtar, beklenen in (
            ((630, False), "Arka"),
            ((800, False), "Arka"),
            ((1000, False), "Arka"),
            ((630, True), "Sağ"),
            ((800, True), "Sağ"),
        ):
            t = PAKETLER[anahtar]
            with self.subTest(t["kimlik"]):
                m = mimari(t, kuyu_derinligi=int(t["asansor"]["kuyu_derinligi"]) + 550)
                r = avan_secici.sec(m)
                self.assertEqual(r["durum"], "uygun", r)
                self.assertEqual(r["istek"]["asansorler"][0]["agirlik_yeri"], beklenen)
                self.temiz(r)
        #  30 Kas:  1250 / 1275 makine daireli paketleri de 1:1 dişli — önce arka;  makine dairesiz 1:1:  önce yan
        for anahtar in ((1250, False), (1275, False)):
            self.assertTrue(avan_secici._once_arka(PAKETLER[anahtar], mimari(PAKETLER[anahtar])))
        t = PAKETLER[(630, True)]
        self.assertFalse(avan_secici._once_arka(t, mimari(t, aski_orani=1)))
        #  Makine daireli pakete avanın 2:1 beyanı:  önce yan
        t = PAKETLER[(630, False)]
        self.assertFalse(avan_secici._once_arka(t, mimari(t, aski_orani=2)))

    def test_kapi_beyani(self):
        """Trafik hesabının kapısı ( genişlik, tip ) beyandır:  istekte aynen durur;  çare
        kapının ailesini değiştirmez."""
        t = PAKETLER[(630, True)]
        self.assertEqual(
            (t["asansor"]["kapi_genisligi"], t["asansor"]["kat_kapisi_tipi"]), ("800", "Teleskopik Sol")
        )
        r = avan_secici.sec(mimari(t, kapi_genisligi=900, kat_kapisi_tipi="Otomatik Merkezi"))
        self.assertEqual(r["durum"], "uygun", r)
        a = r["istek"]["asansorler"][0]
        self.assertEqual((a["kapi_genisligi"], a["kat_kapisi_tipi"]), ("900", "Otomatik Merkezi"))
        self.temiz(r)
        self.assertEqual(
            [
                avan_secici.kapi_ailesi(x)
                for x in ("Teleskopik 3 Kanat Sağ", "Otomatik Merkezi 4 Kanat", "Manuel Sol")
            ],
            ["Teleskopik", "Otomatik Merkezi", "Manuel"],
        )

    def test_care_onerisinin_secicide_kullanilmasi(self):
        """Seçicinin çare önerisi süzgeci ( _kullanilir — çare bulucu da kutu başına teke inmeden
        önce sorar ):  elle açılan kapı hiç;  beyan edilen kapı tipi ( trafik hesabının ) aynen —
        aile içinde kanat sayısı ve açılış yönü de değişmez ( 6 Ara );  beyan yoksa kapı seçilir."""
        v = {"asansorler": [{"kat_kapisi_tipi": "Otomatik Merkezi"}], "proje_geneli": {}}

        def kullanilir(anahtar, yeni, kapi_kilidi=False, kilit=frozenset(), yalniz_yerlesim=False):
            bina = anahtar in care_uclari.BINA
            return avan_secici._kullanilir(anahtar, yeni, bina, v, kapi_kilidi, yalniz_yerlesim, kilit)

        self.assertTrue(kullanilir("kat_kapisi_tipi", "Otomatik Merkezi 4 Kanat"))
        self.assertTrue(kullanilir("kat_kapisi_tipi", "Teleskopik 3 Kanat Sol"))
        self.assertFalse(kullanilir("kat_kapisi_tipi", "Manuel Sağ"))
        for yeni in ("Otomatik Merkezi 4 Kanat", "Teleskopik Sol", "Manuel Sol"):
            with self.subTest(yeni):
                self.assertFalse(kullanilir("kat_kapisi_tipi", yeni, kapi_kilidi=True))
        #  Kapı kilidi öbür kutuları bağlamaz;  elle ayarlanan kutu ve yalnız yerleşimde bina ölçüsü bağlar
        self.assertTrue(kullanilir("kabin_yana_kaciklik", 30, kapi_kilidi=True))
        self.assertFalse(kullanilir("kabin_yana_kaciklik", 30, kilit=frozenset({"kabin_yana_kaciklik"})))
        self.assertFalse(kullanilir("kuyu_genisligi", 2000, yalniz_yerlesim=True))
        self.assertTrue(kullanilir("kuyu_genisligi", 2000))

    def test_arka_adayi_paketin_yan_ray_duvarini_almaz(self):
        """6 Ara ( gece B/29, B/182 ):  1250 kg paketlerinin ağırlık rayı – duvarı ( 165 ) yandaki
        ağırlığın yan duvarınadır.  Arka aday onu almaz ( boş — programın arka kuralı:  cizim/kopru );
        almıyordu:  ağırlık arka duvara çakılı kalıyor, derin kuyuda kabin halatının bağlantısı ön
        duvarın dışına düşüyordu.  Ölçüsü verilmemiş pakette kutu eklenmez."""
        for t in PAKETLER.values():
            if "acik_bolumler" in t:
                continue
            with self.subTest(t["kimlik"]):
                m = mimari(t)
                ek = avan_secici._arka_adayi(t, m)
                self.assertEqual(ek["agirlik_yeri"], "Arka")
                verilmis = t["asansor"].get("agirlik_ray_duvar") not in (None, "")
                self.assertEqual("agirlik_ray_duvar" in ek, verilmis, ek)
                a = avan_secici._istek(t, m, ek)["asansorler"][0]
                self.assertIn(a.get("agirlik_ray_duvar"), (None, ""))
        self.assertEqual(PAKETLER[(1250, True)]["asansor"]["agirlik_ray_duvar"], "165")

    def test_sigmayan_kuyu(self):
        """Kabinden dar kuyu:  asansör dönmez."""
        t = PAKETLER[(630, True)]
        r = avan_secici.sec(mimari(t, kuyu_genisligi=1200))
        self.assertIn(r["durum"], ("gereken", "sigmaz"), r)
        self.assertNotIn("istek", r if r["durum"] == "sigmaz" else {})
        if r["durum"] == "gereken":
            self.assertIn("kuyu_genisligi", [g["anahtar"] for g in r["gereken"]])
        else:
            self.assertTrue(r["nedenler"])

    def _kullanicinin_kuyusu(self, son_kat):
        """Kullanıcının kuyusu ( 24 – 27 Kas ):  800 kg makine dairesiz, 1350 × 1400 kabin, 900 kapı,
        kuyu 1800 × 2700, durak −2,60 … +24,70 ( 10 ), kuyu dibi −4,70;  son kat yüksekliği ( mm )."""
        t = PAKETLER[(800, True)]
        kotlar = "; ".join(["-2,60"] + [kot("+0,70", 3000 * i) for i in range(9)])
        return mimari(
            t,
            kuyu_genisligi=1800,
            kuyu_derinligi=2700,
            durak_kotlari=kotlar,
            kuyu_dibi_kotu="-4,70",
            kuyu_tavani_kotu=kot("+24,70", son_kat),
            kisi=10,
            kabin_genisligi=1350,
            kabin_derinligi=1400,
            kapi_genisligi=900,
        )

    def test_merdiven_kuyu_istetmez(self):
        """Kullanıcının sorusu ( 24 – 27 Kas ):  1350 × 1400 kabin, ağırlık arkada, 1800 × 2700
        kuyuya sığmalı — son kat 4300'de tek engel kuyu dibi merdiveniydi ( Ek F.5 b — kapının
        yanında 300 mm, merdiven 330 );  seçici önce 1980, sonra 1830 istiyordu.  Merdiven
        çizime engel değil ( 27 Kas, cikti/devir/MERDIVEN_PLANI.md ):  mimarın kuyusu yeter."""
        r = avan_secici.sec(self._kullanicinin_kuyusu(4300))
        self.assertEqual(r["durum"], "uygun", r)
        self.assertEqual(r["istek"]["asansorler"][0]["agirlik_yeri"], "Arka")

    def test_istek_secimin_kendisiyle_en_kucuge(self):
        """10 Ara ( kullanıcı:  "problemi kökten çözelim" ):  istenen her ölçü, öbürleri istenen
        değerinde dururken, seçimin ölçü istemeden kurulduğu ( _uygun_mu — sahte, hızlı ) en küçük
        değere iner;  bir adım eksiği kurulmaz.  Mimarın değerine inen ölçü istenmez;  kot da iner
        ( kuyu dibi aşağı ).  Ağırlık başka yere geçtiyse yerleşimin adı da."""

        def sahte(esikler, yeri="Sağ"):
            def uygun_mu(m, olculer, sina):
                o = {**m, **olculer}
                for k, e in esikler.items():
                    x = o[k]
                    if isinstance(x, str):
                        if katlar.kot_oku(x)[0] * (1 if k != "kuyu_dibi_kotu" else -1) < katlar.kot_oku(e)[
                            0
                        ] * (1 if k != "kuyu_dibi_kotu" else -1):
                            return None
                    elif x < e:
                        return None
                return {"istek": {"asansorler": [{"agirlik_yeri": yeri, **olculer}]}, "secimler": {}}

            return uygun_mu

        def g(k, eski, yeni):
            return {"anahtar": k, "eski": eski, "yeni": yeni}

        m = {
            "kuyu_genisligi": "1800",
            "kuyu_derinligi": "2400",
            "kuyu_dibi_kotu": "-1,40",
            "kuyu_tavani_kotu": "+28,75",
        }
        sina = mock.Mock(sayi=0)
        durumlar = [
            #  ( eşikler , istek , beklenen [ ( anahtar , yeni ) ] )
            ({"kuyu_genisligi": 1920}, [g("kuyu_genisligi", "1800", 1980.0)], [("kuyu_genisligi", 1920.0)]),
            ({"kuyu_genisligi": 1980}, [g("kuyu_genisligi", "1800", 1980.0)], [("kuyu_genisligi", 1980.0)]),
            ({"kuyu_genisligi": 1810}, [g("kuyu_genisligi", "1800", 2020.0)], [("kuyu_genisligi", 1810.0)]),
            #  İki ölçü:  genişlik mimarınkine iner, derinlik kalır
            (
                {"kuyu_genisligi": 1800, "kuyu_derinligi": 2500},
                [g("kuyu_genisligi", "1800", 1900.0), g("kuyu_derinligi", "2400", 2550.0)],
                [("kuyu_derinligi", 2500.0)],
            ),
            (
                {"kuyu_tavani_kotu": "+28,80"},
                [g("kuyu_tavani_kotu", "+28,75", "+28,87")],
                [("kuyu_tavani_kotu", "+28,80")],
            ),
            (
                {"kuyu_dibi_kotu": "-1,45"},
                [g("kuyu_dibi_kotu", "-1,40", "-1,60")],
                [("kuyu_dibi_kotu", "-1,45")],
            ),
        ]
        for esikler, istek, beklenen in durumlar:
            with self.subTest(esikler=esikler), mock.patch.object(avan_secici, "_uygun_mu", sahte(esikler)):
                al = {"gereken": copy.deepcopy(istek), "istek": None}
                avan_secici._istegi_kucult(m, al, sina)
                self.assertEqual([(x["anahtar"], x["yeni"]) for x in al["gereken"]], beklenen)
        with mock.patch.object(avan_secici, "_uygun_mu", sahte({"kuyu_derinligi": 2450}, yeri="Arka")):
            al = {"gereken": [g("kuyu_derinligi", "2400", 2520.0)]}
            avan_secici._istegi_kucult(m, al, sina)
        self.assertEqual((al["gereken"][0]["yeni"], al["_yerlesim"]), (2450.0, "ağırlık arkada"))

    def test_tutmayan_deger_iki_aramada_bir_kez_denenir(self):
        """11 Ara ( uçtan uca testin vakası, 630 kg MRL, kuyu tavanı +33,40:  istek CI'da 120 sn'yi
        aştı ):  tutmayan değerin altı aynı öbür ölçülerle bir daha denenmez — iki yerleşimin aramaları
        arasında da ( avan_secici._TUTMAYAN ).  Tutmayan seçim bütün uyarlamayı dener, pahalıdır.
        Sonuç aynıdır:  arama tekdüzeliği zaten varsayar."""
        denenen = []

        def uygun_mu(m, olculer, sina):
            x = olculer["kuyu_tavani_kotu"]
            denenen.append(x)
            if katlar.kot_oku(x)[0] < 33920:
                return None
            return {"istek": {"asansorler": [{"agirlik_yeri": "Sağ"}]}, "secimler": {}}

        m = {"kuyu_tavani_kotu": "+33,40"}
        sina = mock.Mock(sayi=0)

        def kucult(yeni):
            al = {"gereken": [{"anahtar": "kuyu_tavani_kotu", "eski": "+33,40", "yeni": yeni}]}
            avan_secici._istegi_kucult(m, al, sina)
            return al["gereken"][0]["yeni"]

        with mock.patch.object(avan_secici, "_uygun_mu", uygun_mu), avan_secici._uygun_onbellegi():
            self.assertEqual(kucult("+33,92"), "+33,92")
            self.assertEqual(denenen, ["+33,91"])
            denenen.clear()
            #  Öbür yerleşim daha yüksekten:  +33,91 ve altı denenmez, yine +33,92
            self.assertEqual(kucult("+34,03"), "+33,92")
            self.assertTrue(denenen and all(katlar.kot_oku(x)[0] > 33910 for x in denenen), denenen)
        #  Bağlam dışında ( testler ) bilgi tutulmaz:  aynı arama yine dener
        denenen.clear()
        with mock.patch.object(avan_secici, "_uygun_mu", uygun_mu):
            kucult("+34,03")
            kucult("+34,03")
        self.assertEqual(denenen.count("+33,87"), 2)

    def test_gereksiz_olcu_iki_denemede_atilir(self):
        """12 Ara ( gece B/146:  2500 kg MD, seçim 526 sn — kuyu genişliği +380 istenmiş, kuyu tavanı
        yükselince hiç gerekmiyordu;  arama 3370'ten 2990'a dokuz tam seçimle iniyordu ):  öbür ölçüler
        istenirken bir ölçü tepede tutuyorsa mimarın kendi değeri hemen denenir — tutarsa ölçü
        istenmez.  Sonuç tekdüze kâhinde aynı en küçük değerdir:  rastgele eşiklerle her ölçü kaba
        aramanın ( sırayla, öbürleri o anki değerinde — _istegi_kucult ) bulduğuna iner."""
        anahtarlar = ("kuyu_derinligi", "kuyu_genisligi", "mk_uzunluk")
        m = {"kuyu_genisligi": 1800, "kuyu_derinligi": 2400, "mk_uzunluk": 3000}
        sina = mock.Mock(sayi=0)

        def kahin(esik):
            #  Tekdüze:  ölçü büyüdükçe tutan tutmaya devam eder;  eşik öbür ölçülere bağlı ( toplam )
            def uygun_mu(m_, olculer, _sina):
                o = {**m_, **olculer}
                denenen.append(dict(olculer))
                if any(o[k] < esik[k] - (o[esik["bagli"]] - m[esik["bagli"]]) // 2 for k in anahtarlar):
                    return None
                return {"istek": {"asansorler": [{"agirlik_yeri": "Sağ"}]}, "secimler": {}}

            return uygun_mu

        def kaba(esik, istek):
            #  Her ölçü sırayla:  tepede tutmazsa kalır;  tutarsa tutan en küçük ( mimarınki → istenmez )
            olculer = {k: y for k, y in istek.items()}
            for k in anahtarlar:
                if k not in olculer:
                    continue
                n = (olculer[k] - m[k]) // avan_secici.KUCULTME_ADIMI
                #  Yalnız bu ölçü isteniyorsa mimarınki zaten "gereken"di:  denenmez
                ilk = 1 if len(olculer) == 1 else 0
                tut = [
                    j
                    for j in range(ilk, n)
                    if kahin(esik)(m, {**olculer, k: m[k] + j * avan_secici.KUCULTME_ADIMI}, sina)
                ]
                if n - 1 in tut:
                    olculer[k] = m[k] + min(tut) * avan_secici.KUCULTME_ADIMI
                    if olculer[k] == m[k]:
                        olculer.pop(k)
            return {k: float(v) for k, v in olculer.items()}

        rs = random.Random(12)
        for _ in range(300):
            istek = {k: m[k] + rs.randint(1, 40) * 10 for k in rs.sample(anahtarlar, rs.randint(1, 3))}
            esik = {k: m[k] + rs.choice([0, 0, rs.randint(0, 45) * 10]) for k in anahtarlar}
            esik["bagli"] = rs.choice(anahtarlar)
            denenen = []
            beklenen = kaba(esik, istek)
            denenen = []
            al = {"gereken": [{"anahtar": k, "eski": str(m[k]), "yeni": float(y)} for k, y in istek.items()]}
            with (
                self.subTest(istek=istek, esik=esik),
                mock.patch.object(avan_secici, "_uygun_mu", kahin(esik)),
            ):
                avan_secici._istegi_kucult(m, al, sina)
                bulunan = {g["anahtar"]: g["yeni"] for g in al["gereken"]}
                #  Kâhin hiç tutmadıysa istek olduğu gibi kalır ( kaba da öyle )
                self.assertEqual(bulunan, beklenen)
        #  Mimarın değeri tutan ölçü:  iki deneme ( tepe , mimarınki )
        denenen = []
        esik = {"kuyu_derinligi": 2600, "kuyu_genisligi": 1800, "mk_uzunluk": 3000, "bagli": "mk_uzunluk"}
        al = {
            "gereken": [
                {"anahtar": "kuyu_derinligi", "eski": "2400", "yeni": 2600.0},
                {"anahtar": "kuyu_genisligi", "eski": "1800", "yeni": 2180.0},
            ]
        }
        with mock.patch.object(avan_secici, "_uygun_mu", kahin(esik)):
            avan_secici._istegi_kucult(m, al, sina)
        self.assertEqual([(g["anahtar"], g["yeni"]) for g in al["gereken"]], [("kuyu_derinligi", 2600.0)])
        self.assertEqual(
            [o["kuyu_genisligi"] for o in denenen if o.get("kuyu_derinligi") == 2600][:2], [2170, 1800]
        )
        self.assertEqual(len([o for o in denenen if o.get("kuyu_derinligi") == 2600]), 2)

    @yavas("3 dk")
    def test_kullanilmayan_yerlesimin_sebebi(self):
        """27 Kas ( kullanıcı:  "merdivenin sığmama senaryosunu program açıkça söylüyor mu" ):
        kullanıcının kuyusu, son kat 4050.  Önce yan denenir ( 13 Kas ):  1980 genişlik ister.
        Ekran eskiden yalnız onu ve "kabin ve karşı ağırlığı sığmıyor"u söylüyordu;  arkadaki
        düzenin neden olmadığı görünmüyordu.  Şimdi sonuç yerleşimini, denenenin sebebini ve
        öbür yerleşimin isteğini ( seçenek ) taşır.  ( Son kat 4300'de 27 Kas'a dek arkanın
        sebebi kuyu dibi merdiveniydi — artık sorun değil:  test_merdiven_kuyu_istetmez. )"""
        m = self._kullanicinin_kuyusu(4050)
        r = avan_secici.sec(m)
        self.assertEqual(r["durum"], "gereken", r)
        #  Ağırlık arkada mimarın 1800'ü yeter, korkuluk – tavan parçası için kuyu tavanı yükselir
        #  ( sınırın altı da denenir — seçici doğruluk planı Adım 4 );  yan 2000 seçenek.  3 Ara:
        #  kabin rayının arkası ile duvar arası en az 60 — 1960'ta ray duvara 60'tan yakın kalıyordu;
        #  2020 = kabin 1350 + 670, kullanıcının "yan ağırlıkta kuyu = kabin + 67 cm" kuralıyla aynı
        #  ( paketin düzeni olduğu gibi ).  10 Ara:  istenen ölçü seçimin kendisiyle en küçüğe iner
        #  ( avan_secici._istegi_kucult ):  2000'de kabin rayları arası 1450, kapı kaçıklığı 80 ile kurulur.
        self.assertEqual(r["yerlesim"], "ağırlık arkada")
        self.assertEqual([(g["anahtar"], g["yeni"]) for g in r["gereken"]], [("kuyu_tavani_kotu", "+28,87")])
        self.assertEqual(
            [(x["yerlesim"], [(g["anahtar"], g["yeni"]) for g in x["gereken"]]) for x in r["secenek"]],
            [("ağırlık yanda", [("kuyu_genisligi", 2000.0)])],
        )
        self.assertEqual([x["yerlesim"] for x in r["denenen"]], ["ağırlık yanda"])
        self.assertNotIn("_mimarda", r)
        #  Seçilen arka mimarın kotunda kurulmuyor:  sebebi korkuluk ile tavan parçası ( merdiven değil )
        t2 = avan_secici.paketler()[(800, True)]
        v = avan_secici._istek(t2, m, avan_secici._arka_adayi(t2, m))
        nedenler = list(care_uclari.girdi_durumu(v, 0)[0].values())
        self.assertTrue(any(n.startswith("Korkuluk – tavan parçası") for n in nedenler), nedenler)
        self.assertFalse([n for n in nedenler if "merdiven" in n.lower()], nedenler)
        nedenler = r["denenen"][0]["nedenler"]
        #  Hesabın sorunu metniyle, çizimdeki ikinci kez yazılmaz ( test_hesabin_sorunu_metniyle )
        self.assertFalse([n for n in nedenler if "#" in n], nedenler)
        self.assertEqual(len(nedenler), len(set(nedenler)), nedenler)
        #  Uç bölüm kimliğini ekrandaki adına çevirir ( "nedenler"deki gibi )
        with mock.patch.object(avan_cizim_uclari, "secim", return_value=copy.deepcopy(r)):
            y = avan_cizim_uclari.avan_cizimler_sonucu({})
        self.assertEqual(y["denenen"][0]["nedenler"][0], nedenler[0])
        self.assertFalse(
            any(n.startswith("bölüm:") for x in y["denenen"] for n in x["nedenler"]), y["denenen"]
        )

    def test_hesabin_sorunu_metniyle(self):
        """27 Kas ( kullanıcı onayı:  "Önce düzelt, sonra PR" ):  sınamanın hesap sorunları
        metniyle gelir ( care_uclari.girdi_durumu — { kimlik:  metin } );  _nedenler hesabın
        sorununu çizimde aynısı yoksa METNİYLE yazar.  Eskiden kimliği yazıyordu ( sayılar "#",
        ilk iki noktadan sonrası yok ) ve hesap çoğu kez çizimin sebebiyle durduğu için aynı
        ileti ikinci kez çıkıyordu:  "Kabin rayı sol duvara # mm giriyor ( … ≥ # olmalı )"."""
        t = PAKETLER[(630, True)]
        v = avan_secici._istek(t, mimari(t, kuyu_genisligi=1600, kuyu_derinligi=1600))
        _cizim, aktif, hesap, _bolum, _olctu = care_uclari.girdi_durumu(v, 0)
        self.assertFalse(aktif)
        self.assertTrue(any("#" in k for k in hesap), hesap)  # sayılı ileti var
        self.assertEqual(set(hesap), {care_uclari.kimlik(x) for x in hesap.values()})
        self.assertFalse([x for x in hesap.values() if "#" in x], hesap)
        d = avan_secici._Sinayici()(v)
        nedenler = avan_secici._nedenler(d)
        self.assertTrue(nedenler)
        self.assertFalse([x for x in nedenler if "#" in x], nedenler)
        self.assertEqual(len(nedenler), len(set(nedenler)), nedenler)
        #  Çizimde olmayan hesap sorunu metniyle yazılır ( kimliği değil )
        d = {
            "cizim": {},
            "hesap": ["A # mm"],
            "hesap_metni": {"A # mm": "A 5 mm:  x"},
            "engel": ["kabin_alani"],
        }
        self.assertEqual(avan_secici._nedenler(d), ["A 5 mm:  x", "bölüm:kabin_alani"])

    def test_denenen_her_birlesimde(self):
        """Yerleşimlerin bütün sonuç birleşimleri ( _yerlesimler;  sahte yerlesim — hızlı ):  sonuç
        ilkinin "uygun"u → ikincisinin "uygun"u → ilkinin "gereken"i → ikincisinin "gereken"i → ilkinin
        "sığmaz"ı.  "uygun"da yerlesim / denenen yok;  öbürlerinde kullanılmayan yerleşim, mimarın
        ölçülerindeki sorunlarıyla."""

        def sahte(sonuclar):
            def yerlesim(adaylar, kucult=True):
                d = sonuclar[adaylar]
                if d == "uygun":
                    return "uygun", {"istek": adaylar}
                if d == "gereken":
                    g = {"anahtar": "kuyu_genisligi", "eski": "1800", "yeni": artis[adaylar] + 1800.0}
                    return "gereken", {"gereken": [g], "_mimarda": [f"{adaylar} sorunu"]}
                return "sigmaz", {"nedenler": [f"{adaylar} sorunu"]}

            return yerlesim

        #  İkisi de ölçü isterse eşit istekte sıradaki ilk ( K2 — c )
        artis = {"yan": 100.0, "arka": 100.0}
        sina = mock.Mock(kalan=0)
        sira = [("yanda", "yan"), ("arkada", "arka")]
        beklenen = {
            ("uygun", "uygun"): ("uygun", "yan", None),
            ("uygun", "gereken"): ("uygun", "yan", None),
            ("uygun", "sigmaz"): ("uygun", "yan", None),
            ("gereken", "uygun"): ("uygun", "arka", None),
            ("gereken", "gereken"): ("gereken", "yan", "arka"),
            ("gereken", "sigmaz"): ("gereken", "yan", "arka"),
            ("sigmaz", "uygun"): ("uygun", "arka", None),
            ("sigmaz", "gereken"): ("gereken", "arka", "yan"),
            ("sigmaz", "sigmaz"): ("sigmaz", "yan", "arka"),
        }
        ad = dict((x, a) for a, x in sira)
        for (yan, arka), (durum, kaynak, oteki) in beklenen.items():
            with self.subTest(yan=yan, arka=arka):
                d, al = avan_secici._yerlesimler(sira, sahte({"yan": yan, "arka": arka}), sina)
                self.assertEqual(d, durum)
                self.assertNotIn("_mimarda", al)
                if durum == "uygun":
                    self.assertEqual(al["istek"], kaynak)
                    self.assertNotIn("denenen", al)
                    self.assertNotIn("yerlesim", al)
                else:
                    self.assertEqual(al["yerlesim"], ad[kaynak])
                    self.assertEqual(
                        al["denenen"], [{"yerlesim": ad[oteki], "nedenler": [f"{oteki} sorunu"]}]
                    )
                    #  Öbürü de ölçü istiyorsa isteği seçenektir
                    oteki_durum = {"yan": yan, "arka": arka}[oteki]
                    self.assertEqual(
                        [x["yerlesim"] for x in al["secenek"]],
                        [ad[oteki]] if oteki_durum == "gereken" else [],
                    )
        #  K2 ( b ):  ikincinin isteği küçükse o seçilir, ilki seçenek olur
        artis = {"yan": 180.0, "arka": 30.0}
        d, al = avan_secici._yerlesimler(sira, sahte({"yan": "gereken", "arka": "gereken"}), sina)
        self.assertEqual(
            (d, al["yerlesim"], [x["yerlesim"] for x in al["secenek"]]), ("gereken", "arkada", ["yanda"])
        )
        #  K2 ( a ):  az ölçü isteyen önce — iki ölçünün toplamı küçük olsa da
        self.assertEqual(avan_secici._bedel([{"anahtar": "a", "eski": "1800", "yeni": 1980.0}]), (1, 180.0))
        self.assertLess(
            avan_secici._bedel([{"anahtar": "a", "eski": "1800", "yeni": 1980.0}]),
            avan_secici._bedel(
                [
                    {"anahtar": "a", "eski": "1800", "yeni": 1830.0},
                    {"anahtar": "kuyu_tavani_kotu", "eski": "+28,75", "yeni": "+28,88"},
                ]
            ),
        )
        #  Tek yerleşim ( paketin ağırlığı zaten arkada ):  denenen boş
        d, al = avan_secici._yerlesimler(sira[:1], sahte({"yan": "sigmaz"}), sina)
        self.assertEqual((d, al["yerlesim"], al["denenen"]), ("sigmaz", "yanda", []))

    def test_sigmayan_yerlesimin_gercek_engeli(self):
        """4 Ara ( gece B/155 ):  kullanılmayan yerleşim sığmıyorsa "denenen" seçicinin kendi
        adımlarından sonra kalan gerçek engeli söyler ( _engel ) — ilk adayın ham sorunları ( ray –
        duvar 6 mm, 50 mm açıklık, kanat cebi ) seçicinin çözdükleriydi, engel kasnak – korkuluktu.
        Sonucun kendisi "sığmaz"sa sebebi de gerçek engel ( 4 Ara — ekranın kırmızı kutusu, paketin
        notu );  engel yoksa ham sorunlar;  iç alan sonuca sızmaz."""
        sina = mock.Mock(kalan=0)
        sira = [("ağırlık yanda", "yan"), ("ağırlık arkada", "arka")]
        yan = ("gereken", {"gereken": [{"anahtar": "kuyu_genisligi", "eski": "2190", "yeni": 2450.0}]})

        def sahte(arka, yan=yan):
            def yerlesim(adaylar, kucult=True):
                return copy.deepcopy(yan if adaylar == "yan" else arka)

            return yerlesim

        arka = ("sigmaz", {"nedenler": ["ray – duvar 6 mm"], "_engel": ["kasnak – korkuluk"]})
        d, al = avan_secici._yerlesimler(sira, sahte(arka), sina)
        self.assertEqual(d, "gereken")
        self.assertEqual(al["denenen"], [{"yerlesim": "ağırlık arkada", "nedenler": ["kasnak – korkuluk"]}])
        self.assertNotIn("_engel", al)
        #  Engel yoksa ( kuyu büyütülmüş ya da arama bütçesi bitmiş ) ham sorunlar
        arka = ("sigmaz", {"nedenler": ["ray – duvar 6 mm"], "_engel": []})
        d, al = avan_secici._yerlesimler(sira, sahte(arka), sina)
        self.assertEqual(al["denenen"], [{"yerlesim": "ağırlık arkada", "nedenler": ["ray – duvar 6 mm"]}])
        #  İkisi de sığmazsa sonucun sebebi de kendi gerçek engeli, öbürününki "denenen"de
        yan_sigmaz = ("sigmaz", {"nedenler": ["yan ham"], "_engel": ["yan engel"]})
        arka = ("sigmaz", {"nedenler": ["arka ham"], "_engel": ["arka engel"]})
        d, al = avan_secici._yerlesimler(sira, sahte(arka, yan_sigmaz), sina)
        self.assertEqual((d, al["nedenler"]), ("sigmaz", ["yan engel"]))
        self.assertEqual(al["denenen"], [{"yerlesim": "ağırlık arkada", "nedenler": ["arka engel"]}])
        self.assertNotIn("_engel", al)
        #  Sonucun engeli yoksa onun ham sorunları
        yan_sigmaz = ("sigmaz", {"nedenler": ["yan ham"], "_engel": []})
        d, al = avan_secici._yerlesimler(sira, sahte(arka, yan_sigmaz), sina)
        self.assertEqual((d, al["nedenler"]), ("sigmaz", ["yan ham"]))
        #  Tek yerleşim ( öbürü yok ) sığmazsa da
        d, al = avan_secici._yerlesimler(
            sira[:1], sahte(arka, ("sigmaz", {"nedenler": ["h"], "_engel": ["e"]})), sina
        )
        self.assertEqual((d, al["nedenler"], al["denenen"]), ("sigmaz", ["e"], []))

    def test_yeniden_secimde_denenen_ilkinki(self):
        """İstenen ölçüyle yeniden seçim ( _tek_seferde ) yine ölçü isterse:  denenen ilk seçimdekidir
        ( mimarın ölçüleriyle — _nedenler ), sonucun yerleşimi denenenden ve seçenekten çıkar.
        Seçenek doğrulanmış sonuçtan pahalıysa doğrulanmaz.  İkinci yeniden seçim ( büyümüş istekle )
        "uygun":  istek doğrulandı."""
        ilk = {
            "durum": "gereken",
            "sinama": 1,
            "gereken": [{"anahtar": "kuyu_genisligi", "eski": "1800", "yeni": 1900.0}],
            "yerlesim": "ağırlık yanda",
            "denenen": [{"yerlesim": "ağırlık arkada", "nedenler": ["arka mimarda"]}],
            "secenek": [
                {
                    "yerlesim": "ağırlık arkada",
                    "gereken": [{"anahtar": "kuyu_derinligi", "eski": "2700", "yeni": 3500.0}],
                }
            ],
            "_nedenler": {"ağırlık yanda": ["yan mimarda"], "ağırlık arkada": ["arka mimarda"]},
        }
        for yerlesim, denenen, secenek in (
            ("ağırlık yanda", [("ağırlık arkada", ["arka mimarda"])], ["ağırlık arkada"]),
            ("ağırlık arkada", [("ağırlık yanda", ["yan mimarda"])], []),
        ):
            with self.subTest(yerlesim):
                ikinci = {
                    "durum": "gereken",
                    "sinama": 1,
                    "gereken": [{"anahtar": "kuyu_genisligi", "eski": "1900", "yeni": 1950.0}],
                    "yerlesim": yerlesim,
                    "denenen": [{"yerlesim": "başka", "nedenler": ["büyütülmüş ölçüde"]}],
                    "secenek": [{"yerlesim": "başka", "gereken": []}],
                }
                uygun = {"durum": "uygun", "sinama": 1, "istek": "i", "secimler": {}, "acik_bolumler": []}
                with mock.patch.object(
                    avan_secici, "_sec", side_effect=[copy.deepcopy(ikinci), uygun]
                ) as sec:
                    r = avan_secici._tek_seferde({}, copy.deepcopy(ilk), time.monotonic())
                self.assertEqual(r["durum"], "gereken")
                self.assertEqual(r["yerlesim"], yerlesim)
                self.assertEqual([(x["yerlesim"], x["nedenler"]) for x in r["denenen"]], denenen)
                self.assertEqual([x["yerlesim"] for x in r["secenek"]], secenek)
                self.assertEqual(r["gereken"][0]["eski"], "1800")
                self.assertEqual(r["gereken"][0]["yeni"], 1950.0)
                self.assertNotIn("_nedenler", r)
                #  Seçenek ( +800 ) sonuçtan ( +150 ) pahalı:  doğrulanmadı ( iki tur — ikincisi uygun )
                self.assertEqual(sec.call_count, 2)

    def test_dogrulanmayan_istek_soylenmez(self):
        """DOĞRULANMAYAN İSTEK SÖYLENMEZ ( 11 Ara — gece B/51, B/244 ):  istenen ölçülerle yeniden seçim
        "sığmaz" derse ya da AZAMI_YENIDEN turda yine ölçü isterse istek mimara söylenmez.  Doğrulanan
        seçenek ( pahalı da olsa ) sonuç olur;  o da doğrulanmazsa "sığmaz" — sebebi yeniden seçimin
        engeli.  Doğrulanamayan seçenek de söylenmez ( sahte seçim — hızlı )."""
        ilk = {
            "durum": "gereken",
            "sinama": 1,
            "paket": "630-md",
            "istek": "yan istek",
            "gereken": [{"anahtar": "kuyu_genisligi", "eski": "1590", "yeni": 2010.0}],
            "yerlesim": "ağırlık yanda",
            "secenek": [
                {
                    "yerlesim": "ağırlık arkada",
                    "gereken": [{"anahtar": "kuyu_derinligi", "eski": "1810", "yeni": 2400.0}],
                }
            ],
            "_nedenler": {"ağırlık yanda": ["yan mimarda"], "ağırlık arkada": ["arka mimarda"]},
        }
        m = {"kuyu_genisligi": 1590, "kuyu_derinligi": 1810}
        sigmaz = {"durum": "sigmaz", "sinama": 1, "nedenler": ["halat aralığı kasnak çapından küçük"]}

        def surunen(m2, taban=None):
            #  Her turda genişlik 380 mm daha ( halatın inişini düzeltmez )
            return {
                "durum": "gereken",
                "sinama": 1,
                "yerlesim": "ağırlık yanda",
                "gereken": [
                    {
                        "anahtar": "kuyu_genisligi",
                        "eski": str(m2["kuyu_genisligi"]),
                        "yeni": m2["kuyu_genisligi"] + 380.0,
                        "sebep": "Karşı ağırlık halatı kasnaktan inmeli",
                    }
                ],
            }

        def secim(yan, arka):
            def sec(m2, taban=None):
                self.assertEqual(taban, m)
                return copy.deepcopy(arka if m2["kuyu_derinligi"] != 1810 else yan(m2))

            return sec

        def uygun_arka(m2):
            return {
                "durum": "uygun",
                "sinama": 1,
                "istek": "arka istek",
                "secimler": {"s": 1},
                "acik_bolumler": [],
            }

        with self.subTest("yan sığmaz, arka doğrulanıyor"):
            with mock.patch.object(avan_secici, "_sec", side_effect=secim(lambda m2: sigmaz, uygun_arka({}))):
                r = avan_secici._tek_seferde(m, copy.deepcopy(ilk), time.monotonic())
            self.assertEqual(r["durum"], "gereken")
            self.assertEqual((r["yerlesim"], r["istek"]), ("ağırlık arkada", "arka istek"))
            self.assertEqual([(g["anahtar"], g["yeni"]) for g in r["gereken"]], [("kuyu_derinligi", 2400.0)])
            #  Doğrulanmayan yan isteği seçenek olarak da söylenmez
            self.assertEqual(r["secenek"], [])
            self.assertEqual(r["denenen"], [{"yerlesim": "ağırlık yanda", "nedenler": ["yan mimarda"]}])
        for ad, yan, sebep in (
            ("yan sığmaz", lambda m2: sigmaz, ["halat aralığı kasnak çapından küçük"]),
            ("yan her turda büyüyor", surunen, ["Karşı ağırlık halatı kasnaktan inmeli"]),
        ):
            with self.subTest(ad + ", arka da doğrulanmıyor"):
                with mock.patch.object(avan_secici, "_sec", side_effect=secim(yan, sigmaz)):
                    r = avan_secici._tek_seferde(m, copy.deepcopy(ilk), time.monotonic())
                self.assertEqual(r["durum"], "sigmaz")
                self.assertEqual(
                    (r["yerlesim"], r["nedenler"], r["paket"]), ("ağırlık yanda", sebep, "630-md")
                )
                for k in ("gereken", "istek", "secimler", "_nedenler"):
                    self.assertNotIn(k, r)
                self.assertEqual(r["secenek"], [])
                self.assertEqual(r["denenen"], [{"yerlesim": "ağırlık arkada", "nedenler": ["arka mimarda"]}])

    def test_secenek_dogrulaninca_ucuzsa_secilir(self):
        """630 kg 1600 × 1600 ( 27 Kas ):  arka ilk aramada tek ölçü ( derinlik +345 ) görünüp yanın iki
        ölçüsüne ( +210 ) yeğ tutuluyordu;  doğrulanınca genişlik de istedi ( +355 ).  Seçenek
        doğrulanır, doğrulanmış istekleri küçük olan sonuç olur ( sahte seçim — hızlı )."""
        ilk = {
            "durum": "gereken",
            "sinama": 1,
            "istek": "arka istek",
            "yerlesim": "ağırlık arkada",
            "gereken": [{"anahtar": "kuyu_derinligi", "eski": "1600", "yeni": 1945.0}],
            "secenek": [
                {
                    "yerlesim": "ağırlık yanda",
                    "gereken": [
                        {"anahtar": "kuyu_genisligi", "eski": "1600", "yeni": 1720.0},
                        {"anahtar": "kuyu_derinligi", "eski": "1600", "yeni": 1690.0},
                    ],
                }
            ],
            "_nedenler": {"ağırlık arkada": ["arka mimarda"], "ağırlık yanda": ["yan mimarda"]},
        }

        def sec(m2, taban=None):
            self.assertEqual(taban, {"kuyu_genisligi": 1600, "kuyu_derinligi": 1600})
            if m2["kuyu_derinligi"] == 1945 and m2["kuyu_genisligi"] == 1600:
                return {
                    "durum": "gereken",
                    "sinama": 1,
                    "yerlesim": "ağırlık arkada",
                    "istek": "arka istek",
                    "gereken": [{"anahtar": "kuyu_genisligi", "eski": "1600", "yeni": 1610.0}],
                }
            return {
                "durum": "uygun",
                "sinama": 1,
                "istek": f"istek {m2['kuyu_genisligi']}",
                "secimler": f"seçimler {m2['kuyu_genisligi']}",
                "acik_bolumler": [f"bölüm {m2['kuyu_genisligi']}"],
            }

        with mock.patch.object(avan_secici, "_sec", side_effect=sec):
            r = avan_secici._tek_seferde(
                {"kuyu_genisligi": 1600, "kuyu_derinligi": 1600}, copy.deepcopy(ilk), time.monotonic()
            )
        self.assertEqual(r["yerlesim"], "ağırlık yanda")
        self.assertEqual(
            [(g["anahtar"], g["yeni"]) for g in r["gereken"]],
            [("kuyu_genisligi", 1720.0), ("kuyu_derinligi", 1690.0)],
        )
        self.assertEqual(r["istek"], "istek 1720")
        #  Seçimleri ve açık bölümleri de isteğinki ( 30 Kas, gece B/169 )
        self.assertEqual((r["secimler"], r["acik_bolumler"]), ("seçimler 1720", ["bölüm 1720"]))
        self.assertEqual(
            [(x["yerlesim"], [(g["anahtar"], g["yeni"]) for g in x["gereken"]]) for x in r["secenek"]],
            [("ağırlık arkada", [("kuyu_derinligi", 1945.0), ("kuyu_genisligi", 1610.0)])],
        )
        self.assertEqual(
            [(x["yerlesim"], x["nedenler"]) for x in r["denenen"]], [("ağırlık arkada", ["arka mimarda"])]
        )

    @yavas("4 dk")
    def test_beyanla_olcu_isteniyorsa_kart_once(self):
        """K7 ( 27 Kas — kullanıcı:  "kartta 1:1 önce" ):  630 kg makine daireli pakette kartta 2:1;  2:1
        ancak kuyu genişleyince kuruluyor ( bina taraması 2430 buluyor ), paketin 1:1'i mimarın kuyusuna
        olduğu gibi sığıyor.  Sonuç "beyan" ( kartta 1:1 ), 2:1'in istediği seçenek ( kosul:  kartın
        askısı kalırsa ) — mimarın binası değişmeden çözüm önce."""
        t = PAKETLER[(630, False)]
        r = avan_secici.sec(mimari(t, aski_orani=2))
        self.assertEqual(r["durum"], "beyan", r)
        self.assertEqual([(b["anahtar"], b["yeni"]) for b in r["beyan"]], [("aski_orani", "1")])
        self.assertEqual(len(r["secenek"]), 1)
        x = r["secenek"][0]
        self.assertEqual(x["kosul"], [["aski_orani", "2"]])
        self.assertEqual([g["anahtar"] for g in x["gereken"]], ["kuyu_genisligi"])
        self.assertGreater(x["gereken"][0]["yeni"], int(t["asansor"]["kuyu_genisligi"]))
        #  Kartın 1:1'i mimarın kuyusunda olduğu gibi uygun
        self.assertEqual(avan_secici.sec(mimari(t, aski_orani=1))["durum"], "uygun")
        #  Kapı trafik hesabınındır:  ölçü isteniyorsa kapıyı daraltmak önerilmez ( ilk CI'da 16 kapı
        #  senaryosu "kuyu +" yerine "kapıyı 800'e düşürün" diyordu )
        r = avan_secici.sec(
            mimari(PAKETLER[(1000, True)], kat_kapisi_tipi="Otomatik Merkezi", kapi_genisligi=1000)
        )
        self.assertEqual(r["durum"], "gereken", r)
        self.assertEqual([g["anahtar"] for g in r["gereken"]], ["kuyu_genisligi"])

    @yavas("6,5 dk")
    def test_istenen_olcu_en_kucuk(self):
        """13 Kas denetimi:  630 kg 1600 × 1600 kuyuda genişlik 2110 isteniyordu;  asansör 1800'e
        sığıyor.  Paketin yerleşiminde ( ağırlık yanda ) istenen ölçü paketin kuyusundan büyük
        olamaz;  istenen ölçüyle seçici "uygun" der.  ( Kanıtlı en küçük değildir:  eşik aralığı
        gibi başka yerleşim ayarları birkaç cm daha kazandırabilir — o kuyu girilirse seçici yine
        "uygun" der. )

        27 Kas ( merdiven çizime engel değil — cikti/devir/MERDIVEN_PLANI.md ):  ağırlık arkada
        genişlik 1600 kalır, yalnız derinlik istenir — tek ölçü ( seçici doğruluk planı K2 a:  az
        ölçü isteyen önce ) seçilir, yan seçenek olur.  Eskiden arka genişliği de 1610'a
        çıkarıyordu ( aramada kuyu dibi merdiveni;  aynı arka isteği eski kodda da temiz ), iki
        ölçüde toplam artışı büyük kalıyor, yan seçiliyordu.  Arka paketin derinliğini aşabilir:
        ağırlık arkada kuyu derinleşir, genişlik kazanılır."""
        t = PAKETLER[(630, True)]
        m = mimari(t, kuyu_genisligi=1600, kuyu_derinligi=1600)
        r = avan_secici.sec(m)
        self.assertEqual(r["durum"], "gereken", r)
        self.assertEqual(r["yerlesim"], "ağırlık arkada")
        self.assertEqual([(g["anahtar"], g["eski"]) for g in r["gereken"]], [("kuyu_derinligi", "1600")])
        self.assertGreater(r["gereken"][0]["yeni"], 1600)
        self.assertTrue(r["gereken"][0]["sebep"])
        #  Paketin yerleşimi seçenek:  paketin kuyusundan büyük değil;  çare bulucunun topladığı
        #  2110'un çok altında ( kabin 1100 + ağırlık yanda )
        self.assertEqual([x["yerlesim"] for x in r["secenek"]], ["ağırlık yanda"])
        yeni = {g["anahtar"]: g for g in r["secenek"][0]["gereken"]}
        self.assertEqual(sorted(yeni), ["kuyu_derinligi", "kuyu_genisligi"])
        for k, g in yeni.items():
            self.assertEqual(g["eski"], "1600")
            self.assertGreater(g["yeni"], 1600)
            self.assertLessEqual(g["yeni"], int(t["asansor"][k]))
        self.assertLessEqual(yeni["kuyu_genisligi"]["yeni"], 1800)
        self.temiz(r)
        m2 = {**m, "kuyu_derinligi": int(r["gereken"][0]["yeni"])}
        r2 = avan_secici.sec(m2)
        self.assertEqual(r2["durum"], "uygun", r2)
        self.temiz(r2)

    def test_dar_kuyuda_once_yerlesim(self):
        """Paketinkinden dar kuyu kaçıklıklarla ( kabin, kapı ) sığıyorsa mimardan ölçü istenmez.
        9 Ara ( kullanıcı onayı ):  kuyu 1.690 → 1.740 — 1.690'da kabin arka duvara değiyordu
        ( kapı tarafı 270 + kabin 1.400 + arka pano 20 );  ağırlık yandayken kabinin arkasında
        en az 50 ( sabitler.kabin_arka_boslugu )."""
        t = PAKETLER[(630, True)]
        m = mimari(t, kuyu_genisligi=1800, kuyu_derinligi=1740)
        r = avan_secici.sec(m)
        self.assertEqual(r["durum"], "uygun", r)
        self.mimari_aynen(m, r["istek"])
        self.temiz(r)

    def test_paketin_tamponu_hiza_yetmezse(self):
        """1275 kg paketinin tampon stroku ( 180 mm ) 1,0 m/s içindir;  2 m/s'de "sığmaz"
        deniyordu.  Tampon programın kuralına bırakılır ( hıza göre ) — asansör kurulur."""
        t = PAKETLER[(1275, True)]
        self.assertEqual(t["asansor"]["kabin_tampon_ezilme"], "180")
        r = avan_secici.sec(mimari(t, beyan_hizi=2))
        self.assertIn(r["durum"], ("uygun", "gereken"), r)
        self.assertEqual(r["istek"]["asansorler"][0]["kabin_tampon_ezilme"], "")
        self.temiz(r)

    @yavas("4,5 dk")
    def test_kucuk_makine_dairesi(self):
        """Mimarın makine dairesi hazır asansörünkinden küçük ( 13 Kas ):  yetiyorsa asansör
        aynen kurulur;  yetmiyorsa "sığmaz" denmez — odanın ölçüsü mimardan istenir, o ölçüyle
        seçici "uygun" der.  İstenen oda hazır asansörünkinden büyük olamaz."""
        t = PAKETLER[(630, False)]
        pg = t["proje_geneli"]
        #  Biraz küçük oda yetiyor
        m = mimari(t, mk_uzunluk=3000, mk_genislik=2500)
        r = avan_secici.sec(m)
        self.assertEqual(r["durum"], "uygun", r)
        self.mimari_aynen(m, r["istek"])
        self.temiz(r)
        #  Kuyudan küçük oda yetmiyor
        m = mimari(t, mk_uzunluk=1000, mk_genislik=1000)
        r = avan_secici.sec(m)
        self.assertEqual(r["durum"], "gereken", r)
        yeni = {g["anahtar"]: g for g in r["gereken"]}
        self.assertEqual(sorted(yeni), ["mk_genislik", "mk_uzunluk"])
        for k, g in yeni.items():
            self.assertEqual(g["eski"], "1000")
            self.assertGreater(g["yeni"], 1000)
            self.assertLessEqual(g["yeni"], int(pg[k]))
            self.assertTrue(g["sebep"])
        self.temiz(r)
        r2 = avan_secici.sec({**m, **{k: int(g["yeni"]) for k, g in yeni.items()}})
        self.assertEqual(r2["durum"], "uygun", r2)
        self.temiz(r2)

    def test_verilmeyen_makine_dairesi_kuyuyla_buyur(self):
        """Tarama ( 14 Kas ):  630 ve 1000 kg makine dairelide paketinkinden 600 mm geniş kuyu
        "sığmaz" çıkıyordu — mimarın vermediği makine dairesi hazır asansörünkinde kalıyor,
        duvarı geniş kuyunun boşluğuna basıyordu.  Oda kuyuyla birlikte büyür."""
        for yuk in (630, 1000):
            t = PAKETLER[(yuk, False)]
            with self.subTest(t["kimlik"]):
                m = mimari(t, kuyu_genisligi=int(t["asansor"]["kuyu_genisligi"]) + 600)
                del m["mk_genislik"], m["mk_uzunluk"]
                r = avan_secici.sec(m)
                self.assertEqual(r["durum"], "uygun", r)
                pg = r["istek"]["proje_geneli"]
                self.assertEqual(int(pg["mk_genislik"]), int(t["proje_geneli"]["mk_genislik"]) + 600)
                self.assertEqual(pg["mk_uzunluk"], t["proje_geneli"]["mk_uzunluk"])
                self.temiz(r)
        #  Mimarın verdiği oda aynen kullanılır ( büyütülmez )
        t = PAKETLER[(630, False)]
        m = mimari(t, mk_genislik=3400, kuyu_genisligi=int(t["asansor"]["kuyu_genisligi"]) + 600)
        r = avan_secici.sec(m)
        self.assertEqual(r["durum"], "uygun", r)
        self.assertEqual(r["istek"]["proje_geneli"]["mk_genislik"], "3400")

    def test_istenen_olcu_tek_seferde_yeter(self):
        """Tarama ( 14 Kas ):  1250 kg makine dairelide trafiğin 900 mm kapısıyla "kuyu genişliği
        2020" isteniyor, 2020 girilince bu kez 2030 isteniyordu.  Mimara söylenen ölçüyle seçici
        "uygun" der.

        27 Kas:  o 2020'yi yalnız kuyu dibi merdiveni istetiyordu ( paketin kuyusunda tek sorun —
        eski kodla sınandı );  merdiven çizime engel değil ( cikti/devir/MERDIVEN_PLANI.md ),
        paketin kuyusu yeter.  Tek seferde yetme 150 mm dar kuyuda sınanır ( 1900 istenir ).

        10 Ara:  taslağın kat kapısı duvar boşluğunda ( kabin 60 mm önde ), ağırlık arkadaki
        yerleşim ucuzladı:  arkada derinlik 2.520 ( +120 ), yanda genişlik 1.980 ( +130 ) isteniyor,
        seçici arkayı seçiyordu.  Oysa yanda 1.920 yetiyordu:  küçültme paketin kuyusunda bulunan
        düzeni daraltıyor, her denemede en çok bir yerleşim adımı atıyordu ( 1.920'nin düzeni iki
        adım:  kabin rayları arası ve kapı kaçıklığı ).  İstenen genişlik artık taze seçimle de
        küçültülür ( avan_secici._istegi_kucult — kullanıcı:  "seçicinin fazla genişlik istemesini
        sen düzelt" ):  yanda 1.920 istenir, arka seçenekte;  bir adım eksiği kurulmaz."""
        t = PAKETLER[(1250, False)]
        m = mimari(t, kat_kapisi_tipi="Teleskopik Sol", kapi_genisligi=900)
        r = avan_secici.sec(m)
        self.assertEqual(r["durum"], "uygun", r)
        m = {**m, "kuyu_genisligi": int(t["asansor"]["kuyu_genisligi"]) - 150}
        r = avan_secici.sec(m)
        self.assertEqual(r["durum"], "gereken", r)
        self.assertEqual([g["anahtar"] for g in r["gereken"]], ["kuyu_genisligi"])
        self.assertEqual([[g["anahtar"] for g in s["gereken"]] for s in r["secenek"]], [["kuyu_derinligi"]])
        (g,) = r["gereken"]
        self.assertEqual(g["eski"], str(m["kuyu_genisligi"]))
        self.temiz(r)
        r2 = avan_secici.sec({**m, "kuyu_genisligi": int(g["yeni"])})
        self.assertEqual(r2["durum"], "uygun", r2)
        self.temiz(r2)
        #  Bir adım eksiği kurulmaz ( dar eksenin G2'si — araclar/avan_tarama )
        r3 = avan_secici.sec({**m, "kuyu_genisligi": int(g["yeni"]) - avan_secici.KUCULTME_ADIMI})
        self.assertNotEqual(r3["durum"], "uygun", r3)

    @yavas("2,5 dk")
    def test_kucultme_mimarin_olcusunu_de_dener(self):
        """28 Kas ( PR #176'nın dar taraması ):  1275 kg makine daireli, kuyu 500 mm dar — 1870
        isteniyor, 1870 girilince 1880 isteniyordu.  Küçültme mimarın değerini ( k = 0 ) "denendi"
        diye atlıyordu;  oysa _sec.yerlesim onu taze adayla denemişti, bulunan düzenle değil:  her
        seçim girilenin bir adım üstünü buluyor, doğrulama turları 10'ar mm sürünüyordu."""
        t = PAKETLER[(1275, False)]
        m = {**mimari(t), "kuyu_genisligi": int(t["asansor"]["kuyu_genisligi"]) - 500}
        m["kuyu_derinligi"] = int(t["asansor"]["kuyu_derinligi"]) + 500
        r = avan_secici.sec(m)
        self.assertEqual(r["durum"], "gereken", r)
        self.assertEqual([g["anahtar"] for g in r["gereken"]], ["kuyu_genisligi"])
        r2 = avan_secici.sec({**m, "kuyu_genisligi": int(r["gereken"][0]["yeni"])})
        self.assertEqual(r2["durum"], "uygun", r2)

    @yavas("1,5 dk")
    def test_kucultme_derinlikte_yerlesimle(self):
        """6 Ara ( gece B/172 ):  450 kg makine daireli, kuyu 2040 × 1560 ( paketinki 1950 × 1700 ).
        Uyarlama paketin derinliğinden başlıyor;  orada seçilen ağırlık rayı düzeni sığ kuyuda dışarı
        taşıyor, küçültme derinliği yerleşimsiz indirdiği için 1630'da kalıyordu.  Yalnız tavan
        gerekiyordu ( geniş kuyuda korkuluk 1,10 m ):  derinlik istenmez, istenen tavanla uygun.
        9 Ara ( kullanıcı onayı ):  kuyu 1.560 → 1.590 — ağırlık yandayken kabinin arkasında en az
        50 ( sabitler.kabin_arka_boslugu:  kapı tarafı 270 + kabin 1.250 + arka pano 20 + 50 );
        1.590 de paketinkinden sığ, eski hatanın 1.630'u yine yakalanır."""
        m = {
            "beyan_yuku": "450",
            "beyan_hizi": 1.0,
            "kuyu_genisligi": 2040,
            "kuyu_derinligi": 1590,
            "durak_kotlari": "±0,00; +4,30; +8,60; +12,90; +17,20; +21,50; +25,80",
            "kuyu_dibi_kotu": "-2,45",
            "kuyu_tavani_kotu": "+29,49",
            "mk_yok": False,
            "md_zemini_kotu": "+28,44",
            "kat_kapisi_tipi": "Otomatik Merkezi",
            "kapi_genisligi": 900,
        }
        r = avan_secici.sec(m)
        self.assertEqual(r["durum"], "gereken", r)
        self.assertEqual([g["anahtar"] for g in r["gereken"]], ["kuyu_tavani_kotu"], r["gereken"])
        self.temiz(r)
        r2 = avan_secici.sec({**m, "kuyu_tavani_kotu": r["gereken"][0]["yeni"]})
        self.assertEqual(r2["durum"], "uygun", r2)

    def test_paketinkinden_genis_kuyuda_once_yerlesim(self):
        """7 Ara ( gece B/127 ):  2000 kg MRL, kuyu 2420 × 3810 "uygun" ( ağırlık inceltilip ray – kapı
        arası büyütülerek );  100 mm geniş kuyu ( 2520 — paketinkinden geniş ) 2788 istiyordu:  önce
        yalnız yerleşimle deneme adımı yalnız paketinkinden dar kuyudaydı.  Fazla yer zarar vermez."""
        m = {
            "beyan_yuku": "2000",
            "beyan_hizi": 1.0,
            "kuyu_genisligi": 2520,
            "kuyu_derinligi": 3810,
            "durak_kotlari": "; ".join(["±0,00"] + [f"+{3 * i},00" for i in range(1, 18)]),
            "kuyu_dibi_kotu": "-2,54",
            "kuyu_tavani_kotu": "+55,61",
            "mk_yok": True,
            "kat_kapisi_tipi": "Otomatik Merkezi",
            "kapi_genisligi": 1100,
        }
        r = avan_secici.sec(m)
        self.assertEqual(r["durum"], "uygun", r)
        self.mimari_aynen(m, r["istek"])
        self.temiz(r)

    def test_elle_ayarlanan_olcu(self):
        """Kullanıcı ( 14 Kas ):  "ölçüye tıklayınca değiştirebilmem lazım — ray – kapı, karşı
        ağırlık – duvar".  Elle ayar ( m["ayar"] ) istekte AYNEN durur, sonuç yine doğrulanır;
        mimarinin, trafiğin ve kartın ölçüleri ayarla değişmez."""
        t = PAKETLER[(630, True)]
        m = mimari(t)
        r = avan_secici.sec({**m, "ayar": {"ray_kapi_arasi": 700}})
        self.assertEqual(r["durum"], "uygun", r)
        self.assertEqual(r["istek"]["asansorler"][0]["ray_kapi_arasi"], "700")
        self.mimari_aynen(m, r["istek"])
        self.temiz(r)
        #  Seçicinin kendi seçtiği kaçıklık da ayarlanır:  uyarlama onu değiştirmez
        r = avan_secici.sec({**m, "ayar": {"kabin_yana_kaciklik": "40"}})
        self.assertIn(r["durum"], ("uygun", "gereken"), r)
        self.assertEqual(r["istek"]["asansorler"][0]["kabin_yana_kaciklik"], "40")
        self.temiz(r)
        #  MAKİNE DAİRESİ KAPISI ( 17 Kas — avanda da sürüklenir, dört duvar arasında ):  proje geneli
        #  girdidir, isteğin proje_geneli'sine yazılır;  kalan proje geneli girdiler ayarlanamaz
        md = mimari(PAKETLER[(630, False)])
        kapisiz = avan_secici.sec(md)
        r = avan_secici.sec({**md, "ayar": {"md_kapi_konum": 900, "md_pano_duvar": "Sol"}})
        self.assertEqual(r["durum"], "uygun", r)
        self.assertEqual(r["istek"]["proje_geneli"]["md_kapi_konum"], "900")
        self.assertNotIn("md_kapi_konum", r["istek"]["asansorler"][0])
        self.assertNotEqual(r["istek"]["proje_geneli"].get("md_pano_duvar"), "Sol")
        self.assertNotIn("kapi_reddi", r)
        self.temiz(r)
        #  Başka duvara:  630-md odasında ( 2600 × 3800 ) yan duvarın arka ucu uygun
        r = avan_secici.sec({**md, "ayar": {"md_kapi_duvar": "Sağ", "md_kapi_konum": 2400}})
        self.assertEqual(r["durum"], "uygun", r)
        pg = r["istek"]["proje_geneli"]
        self.assertEqual((pg["md_kapi_duvar"], pg["md_kapi_konum"]), ("Sağ", "2400"))
        self.temiz(r)
        #  Kapı seçimi ETKİLEMEZ:  asansör kapısız seçilenle aynı ( yalnız kapının girdileri farklı )
        ayni = lambda x: {k: v for k, v in x.items() if not k.startswith("md_kapi_")}
        self.assertEqual(ayni(pg), ayni(kapisiz["istek"]["proje_geneli"]))
        self.assertEqual(r["istek"]["asansorler"], kapisiz["istek"]["asansorler"])
        #  UYGUN OLMAYAN YER:  çizim kaybolmaz — istek eski kapısıyla, sebep kapi_reddi'nde.
        #  Eskiden kapı aramaya giriyordu:  6 – 12 sn sonra ilgisiz gerekçeyle "sığmaz"
        for ayar, sebep in (
            ({"md_kapi_duvar": "Sağ", "md_kapi_konum": 900}, "tabliyenin kenarına denk geliyor"),
            ({"md_kapi_konum": 2400}, "duvarın dışına taşıyor"),
        ):
            with self.subTest(ayar=ayar):
                r = avan_secici.sec({**md, "ayar": ayar})
                self.assertEqual(r["durum"], "uygun", r)
                self.assertEqual(r["istek"], kapisiz["istek"])
                self.assertTrue(any(sebep in x for x in r["kapi_reddi"]), r["kapi_reddi"])
                self.assertLess(r["sure"], 5)
        #  İzinsiz ve tanınmayan alanlar atılır
        ayar = {"kuyu_genisligi": 9999, "kabin_genisligi": 900, "beyan_hizi": 2, "aski_orani": 1, "yok": 1}
        self.assertEqual(avan_secici.ayarlar({"ayar": ayar}), {})
        r = avan_secici.sec({**m, "ayar": ayar})
        self.assertEqual(r["durum"], "uygun", r)
        self.mimari_aynen(m, r["istek"])
        a = r["istek"]["asansorler"][0]
        self.assertEqual({k: a[k] for k in KABIN}, {k: t["asansor"][k] for k in KABIN})

    def test_eksik_ve_paketsiz(self):
        t = PAKETLER[(630, True)]
        m = mimari(t)
        del m["kuyu_derinligi"]
        self.assertEqual(
            avan_secici.sec(m), {"durum": "eksik", "eksik": ["kuyu_derinligi"], "sinama": 0, "sure": 0.0}
        )
        #  Makine dairesi varsa zemini de mimariden
        m = mimari(PAKETLER[(630, False)])
        del m["md_zemini_kotu"]
        self.assertEqual(avan_secici.sec(m)["eksik"], ["md_zemini_kotu"])
        #  Hazır asansörü olmayan yük ( 1125 kg — 15 kişi;  Tablo-7'de basılı değil )
        self.assertEqual(avan_secici.sec(mimari(t, beyan_yuku=1125))["durum"], "paket_yok")

    def test_kartin_kabini(self):
        """24 Kas ( kullanıcı:  "Evet, kullanılsın" ):  kartın kabini standarda uyuyorsa çizim onunla
        kurulur, seçici değiştirmez.  Paketinkinden 100 mm dar, alanı koruyan derin kabin 100 mm dar
        kuyuya sığar:  kabinin ağırlık yanındaki kenarı paketteki yerinde kalır ( kaçıklık 0 — kuyu
        ile kabin aynı kadar daraldı;  eskiden kabin yalnız kuyunun farkıyla kayardı ).  Boş kutu
        paketinkini alır."""
        t = PAKETLER[(800, True)]
        m = mimari(
            t, kuyu_genisligi=2200, kuyu_derinligi=2000, kabin_genisligi=1250, kabin_derinligi=1550, kisi=10
        )
        r = avan_secici.sec(m)
        self.assertEqual(r["durum"], "uygun", r)
        self.mimari_aynen(m, r["istek"])
        a = r["istek"]["asansorler"][0]
        self.assertEqual((a["kabin_genisligi"], a["kabin_derinligi"]), ("1250", "1550"))
        self.assertEqual(a["kabin_yana_kaciklik"], "0")
        self.temiz(r)
        #  Kartta yalnız genişlik:  derinlik paketinki
        self.assertEqual(
            avan_secici.kabin(t, {"kabin_genisligi": "1300", "kabin_derinligi": ""}),
            {"kabin_genisligi": 1300, "kabin_derinligi": 1400},
        )
        #  Paketin kabini ya da boş kart:  denetlenmez, paketinki ( 24 Kas'tan önceki gibi )
        for kabin in ({"kabin_genisligi": "1350", "kabin_derinligi": "1400"}, {"kabin_genisligi": 0}, {}):
            with self.subTest(kabin):
                self.assertEqual(
                    avan_secici.kabin_nedenleri(t, {"beyan_yuku": "800", "kisi": 10, **kabin}), []
                )
                self.assertEqual(
                    avan_secici.kabin(t, kabin), {"kabin_genisligi": 1350, "kabin_derinligi": 1400}
                )

    @yavas("2,5 dk")
    def test_kartin_dar_kabini_dar_kuyuda(self):
        """Kullanıcının kuyusu ( 24 Kas ):  800 kg, makine dairesiz, 1800 × 2700, son kat 4050.  Paketin
        1350 × 1400 kabiniyle genişlik isteniyordu;  kartın 1300 × 1400 kabiniyle de istenir, ama
        paketin kuyusunun kabin farkı kadar darı ( 2250 ) başlangıçtır ve istenen ölçü onun altındadır.
        İstenen ölçüyle çizim kartın kabiniyle temiz.

        3 Ara ( kabin rayının arkası ile duvar arası en az 60 ):  yan 1910 ( +110 ) yerine 1960 ( +160 )
        ister;  arkada kuyu tavanı +12 cm yeter ( korkuluk – makine şasesi ) — küçük istek seçilir
        ( _bedel ), yan seçenek olarak kalır."""
        t = PAKETLER[(800, True)]
        m = mimari(
            t,
            kuyu_genisligi=1800,
            kuyu_derinligi=2700,
            kuyu_tavani_kotu="+19,05",
            kabin_genisligi=1300,
            kabin_derinligi=1400,
            kisi=10,
        )
        r = avan_secici.sec(m)
        self.assertEqual(r["durum"], "gereken", r)
        self.assertEqual(r["yerlesim"], "ağırlık arkada")
        self.assertEqual([g["anahtar"] for g in r["gereken"]], ["kuyu_tavani_kotu"], r["gereken"])
        (yan,) = r["secenek"]
        self.assertEqual(yan["yerlesim"], "ağırlık yanda")
        self.assertEqual([g["anahtar"] for g in yan["gereken"]], ["kuyu_genisligi"], yan["gereken"])
        self.assertGreater(yan["gereken"][0]["yeni"], 1800)
        self.assertLess(yan["gereken"][0]["yeni"], 2250)
        a = r["istek"]["asansorler"][0]
        self.assertEqual((a["kabin_genisligi"], a["kabin_derinligi"]), ("1300", "1400"))
        self.temiz(r)

    def test_standarda_uymayan_kabin_aranmaz(self):
        """Kartın kabini standarda uymuyorsa seçici aramaz ( sınama 0 ):  "beyan" — kartta paketin
        kabini, sebebi TS EN 81-20'nin çizelgesiyle.  Büyük kabin Çizelge 6'yı aşar ( 800 kg en çok
        2,00 m² ):  uygulamanın hesabı da reddeder.  Küçük kabin trafiğin kişisini taşımaz ( Çizelge 8:
        10 kişi en az 1,73 m² ):  pafta kartın kişisini yazar.  Kişi verilmezse yalnız üst sınır
        ( Çizelge 8 uygulamada ret ölçütü değildir — kabine yazılacak kişiyi verir )."""
        t = PAKETLER[(800, True)]
        r = avan_secici.sec(mimari(t, kabin_genisligi=1500, kisi=10))
        self.assertEqual(
            (r["durum"], r["beyan_turu"], r["sinama"], r["paket"]), ("beyan", "kabin", 0, "800"), r
        )
        self.assertEqual(
            [(b["anahtar"], b["eski"], b["yeni"]) for b in r["beyan"]], [("kabin_genisligi", "1500", "1350")]
        )
        (neden,) = r["nedenler"]
        for parca in ("2,10 m²", "800 kg", "2,00 m²", "Çizelge 6"):
            self.assertIn(parca, neden)
        r = avan_secici.sec(mimari(t, kabin_genisligi=1200, kabin_derinligi=1400, kisi=10))
        self.assertEqual((r["durum"], r["beyan_turu"], r["sinama"]), ("beyan", "kabin", 0), r)
        self.assertEqual([b["anahtar"] for b in r["beyan"]], ["kabin_genisligi"])
        (neden,) = r["nedenler"]
        for parca in ("1,68 m²", "10 kişi", "1,73 m²", "Çizelge 8"):
            self.assertIn(parca, neden)
        self.assertEqual(
            avan_secici.kabin_nedenleri(
                t, {"beyan_yuku": 800, "kabin_genisligi": 1200, "kabin_derinligi": 1400}
            ),
            [],
        )
        #  Aramayan sonuç sunucunun paketinde de aranmaz
        self.assertFalse(avan_secici.aranacak_mi(mimari(t, kabin_genisligi=1500, kisi=10)))


class MakineDairesiYuksekligi(unittest.TestCase):
    """16 Kas ( kullanıcının A BLOK 800 KG projesi:  kesitte bakım kulesi 2,40 m, paftada 3500
    yazıyordu ):  avanda makine dairesinin iç yüksekliği de mimarın ( bina ölçüsü ).  Boşsa
    uygulamanın varsayılanı;  verilirse istekte aynen;  yetmiyorsa mimardan istenir.  Oda
    zemini tabliyenin üstünde ( kot farkı yok — kullanıcının projesi gibi )."""

    def setUp(self):
        self.t = PAKETLER[(630, False)]
        a = {**self.t["proje_geneli"], **self.t["asansor"]}
        doseme = kopru.tavan_dosemesi({k: float(v) for k, v in a.items() if k == "kuyu_duvar_kalinligi"})
        self.zemin = kot(self.t["asansor"]["kuyu_tavani_kotu"], doseme)

    def m(self, **ek):
        return mimari(self.t, md_zemini_kotu=self.zemin, **ek)

    def test_bossa_varsayilan_verilirse_aynen(self):
        r = avan_secici.sec(self.m())
        self.assertEqual(r["durum"], "uygun", r)
        self.assertNotIn("md_yukseklik", r["istek"]["proje_geneli"])
        r = avan_secici.sec(self.m(md_yukseklik=2400))
        self.assertEqual(r["durum"], "uygun", r)
        self.assertEqual(r["istek"]["proje_geneli"]["md_yukseklik"], "2400")
        AvanSecici.temiz(self, r)

    def test_alcak_oda_mimardan_istenir(self):
        """2000 mm oda:  "sığmaz" değil, yükseklik mimardan istenir;  küçük oda kuralı
        ( plan ölçüleri ) yüksekliğe bakmaz."""
        self.assertEqual(avan_secici._kucuk_oda(self.t, self.m(md_yukseklik=2000)), {})
        r = avan_secici.sec(self.m(md_yukseklik=2000))
        self.assertEqual(r["durum"], "gereken", r)
        g = {x["anahtar"]: x for x in r["gereken"]}
        self.assertEqual(set(g), {"md_yukseklik"})
        self.assertGreaterEqual(float(g["md_yukseklik"]["yeni"]), 2100)
        self.assertIn("temiz yüksekliği", g["md_yukseklik"]["sebep"])


class KorumaliSecici(unittest.TestCase):
    """16 Kas ( kullanıcı:  "süre sınırı koymasak daha doğru olmaz mı" — uygulamanın "düzeltme
    öner"i gibi ):  sunucuda ( avan_secici.korumali ) seçici güvenlik süresi, iptal ve önbellekle
    çalışır.  Süre ya da iptal aramayı keserse yanıt "tamamlanmadi" — "sığmaz" DEĞİL."""

    def setUp(self):
        avan_secici._ONBELLEK.clear()
        self.m = mimari(PAKETLER[(630, True)])

    def test_guvenlik_suresi_sigmaz_demez(self):
        with mock.patch.object(avan_secici, "GUVENLIK_SURESI", -1.0), avan_secici.korumali():
            r = avan_secici.sec(self.m)
        self.assertEqual((r["durum"], r["neden"]), ("tamamlanmadi", "sure"), r)
        self.assertIn("güvenlik süresinde bitmedi", r["hata"])
        #  Yarıda kalan saklanmaz:  sonraki istek aramayı yapar
        with avan_secici.korumali():
            self.assertEqual(avan_secici.sec(self.m)["durum"], "uygun")

    def test_sure_dolunca_dogrulanmis_istek(self):
        """11 Ara ( kullanıcı:  "süre dolunca elde olan doğru cevap verilsin" ):  doğrulanmış "gereken"
        bulunduktan sonra iyileştirmede ( kartın beyanı, ince ağırlık ) süre dolarsa o döner, yarim
        "sure" ile — saklanmaz.  Doğrulanmadan önce dolarsa ya da istek bırakıldıysa "tamamlanmadi"
        ( sahte seçim — hızlı )."""
        gereken = {
            "durum": "gereken",
            "sinama": 5,
            "gereken": [{"anahtar": "kuyu_derinligi", "eski": "3160", "yeni": 3340.0}],
            "istek": "istek",
        }

        def kes(neden):
            def f(*_a, **_k):
                raise avan_secici.Kesildi(neden)

            return f

        def sec(m, iyilestirme, tek=lambda m, r, t0: {**r, "dogrulandi": True}):
            with (
                mock.patch.object(avan_secici, "_sec", return_value=copy.deepcopy(gereken)),
                mock.patch.object(avan_secici, "_tek_seferde", side_effect=tek),
                mock.patch.object(avan_secici, "_beyanla", side_effect=iyilestirme),
                avan_secici.korumali(),
            ):
                return avan_secici.sec(m)

        for ad, m in (("kapısız", self.m), ("kapılı", {**self.m, "ayar": {"md_kapi_konum": 900}})):
            with self.subTest(ad):
                avan_secici._ONBELLEK.clear()
                r = sec(m, kes("sure"))
                self.assertEqual((r["durum"], r["yarim"], r["dogrulandi"]), ("gereken", "sure", True), r)
                self.assertEqual(r["gereken"], gereken["gereken"])
                self.assertEqual(len(avan_secici._ONBELLEK), 0)
        with self.subTest("doğrulanmadan önce"):
            r = sec(self.m, kes("sure"), tek=kes("sure"))
            self.assertEqual((r["durum"], r["neden"]), ("tamamlanmadi", "sure"), r)
        with self.subTest("istek bırakıldı"):
            r = sec(self.m, kes("iptal"))
            self.assertEqual((r["durum"], r["neden"]), ("tamamlanmadi", "iptal"), r)
        with self.subTest("bağlam dışında ( tarama ) tutulmaz"):
            self.assertIsNone(avan_secici._DOGRULANMIS.get())
        with self.subTest("tamamlanınca yarim yok, saklanır"):
            avan_secici._ONBELLEK.clear()
            r = sec(self.m, lambda m, r, t0: None)
            self.assertNotIn("yarim", r)
            self.assertEqual(len(avan_secici._ONBELLEK), 1)

    def test_sure_kucultmede_dolarsa_ara_istek(self):
        """12 Ara ( gece B/146, B/150, B/213:  seçim 300 – 380 sn, süre ölçü küçültülürken doluyordu —
        mimar her denemede "tamamlanmadı" görüyordu ):  küçültmenin "uygun" diyen denemesi doğrulanmış
        istektir ( mimar o ölçüleri girince seçim ölçü istemeden kurulur );  süre dolunca en küçüğü
        döner, yarim "sure" ile.  Mimarın değerine inen ölçü istenmez;  başka girdinin küçültmesi
        ( doğrulamanın yeniden seçimi ) ve tek seferde doğrulanmış sonuçtan sonrası tutulmaz
        ( sahte kâhin — hızlı )."""
        m = {**self.m, "kuyu_genisligi": 1500, "kuyu_derinligi": 1500, "kuyu_tavani_kotu": "+20,00"}
        gereken = [
            {"anahtar": "kuyu_derinligi", "etiket": "D", "eski": "1500", "yeni": 1700.0, "sebep": "s"},
            {"anahtar": "kuyu_genisligi", "etiket": "G", "eski": "1500", "yeni": 1600.0, "sebep": "s"},
            {"anahtar": "kuyu_tavani_kotu", "etiket": "T", "eski": "+20,00", "yeni": "+20,30", "sebep": "s"},
        ]
        esik = {"kuyu_derinligi": 1650, "kuyu_genisligi": 1500}

        def kahin(kes_sonra):
            sayi = [0]

            def uygun_mu(m_, olculer, _sina):
                sayi[0] += 1
                if sayi[0] > kes_sonra:
                    raise avan_secici.Kesildi("sure")
                o = {**m_, **olculer}
                if any(o[k] < e for k, e in esik.items()):
                    return None
                return {"durum": "uygun", "paket": "p", "istek": {"asansorler": [{"agirlik_yeri": "Arka"}]}}

            return uygun_mu

        def kucult(m_, kes_sonra, tutucu):
            sina = mock.Mock(sayi=7)
            token = avan_secici._DOGRULANMIS.set(tutucu)
            try:
                with (
                    mock.patch.object(avan_secici, "_uygun_mu", kahin(kes_sonra)),
                    self.assertRaises(avan_secici.Kesildi),
                ):
                    avan_secici._istegi_kucult(m_, {"gereken": copy.deepcopy(gereken)}, sina)
            finally:
                avan_secici._DOGRULANMIS.reset(token)
            return tutucu

        def istek(t):
            return [(g["anahtar"], g["yeni"]) for g in t.aday["gereken"]]

        with self.subTest("ilk tutan deneme"):
            t = kucult(m, 1, avan_secici._Dogrulanmis(m))
            self.assertEqual(
                istek(t),
                [("kuyu_derinligi", 1690.0), ("kuyu_genisligi", 1600.0), ("kuyu_tavani_kotu", "+20,30")],
            )
            self.assertEqual(
                (t.aday["durum"], t.aday["yerlesim"], t.aday["sinama"]), ("gereken", "ağırlık arkada", 7)
            )
            self.assertEqual(t.aday["gereken"][0]["eski"], "1500")
        with self.subTest("küçüldükçe en küçüğü;  mimarınkine inen istenmez"):
            #  derinlik:  1690 ✓ · 1500 ✗ · 1680 ✓ 1660 ✓ 1620 ✗ 1640 ✗ 1650 ✓;  genişlik:  1590 ✓ 1500 ✓
            t = kucult(m, 9, avan_secici._Dogrulanmis(m))
            self.assertEqual(istek(t), [("kuyu_derinligi", 1650.0), ("kuyu_tavani_kotu", "+20,30")])
        with self.subTest("başka girdinin küçültmesi tutulmaz"):
            t = kucult({**m, "kuyu_derinligi": 1700}, 3, avan_secici._Dogrulanmis(m))
            self.assertIsNone(t.aday)
        with self.subTest("doğrulanmış sonuçtan sonra tutulmaz"):
            t = avan_secici._Dogrulanmis(m)
            t.sonuc = {"durum": "gereken", "gereken": []}
            kucult(m, 3, t)
            self.assertIsNone(t.aday)
            self.assertIs(t.yarim(), t.sonuc)
        with self.subTest("bağlam dışında ( tarama ) tutulmaz"):
            self.assertIsNone(avan_secici._DOGRULANMIS.get())

        #  Sunucunun seçimi:  süre küçültmede dolunca ara istek döner, saklanmaz;  iptalde "tamamlanmadi"
        def sec(neden):
            def sec_(m_, **_k):
                with mock.patch.object(avan_secici, "_uygun_mu", kahin(4)):
                    try:
                        avan_secici._istegi_kucult(m_, {"gereken": copy.deepcopy(gereken)}, mock.Mock(sayi=7))
                    except avan_secici.Kesildi:
                        raise avan_secici.Kesildi(neden) from None

            avan_secici._ONBELLEK.clear()
            with mock.patch.object(avan_secici, "_sec", side_effect=sec_), avan_secici.korumali():
                return avan_secici.sec(m)

        r = sec("sure")
        self.assertEqual((r["durum"], r["yarim"]), ("gereken", "sure"), r)
        self.assertEqual(
            [g["anahtar"] for g in r["gereken"]], ["kuyu_derinligi", "kuyu_genisligi", "kuyu_tavani_kotu"]
        )
        self.assertEqual(r["gereken"][0]["yeni"], 1660.0)
        self.assertEqual(len(avan_secici._ONBELLEK), 0)
        self.assertEqual(sec("iptal")["durum"], "tamamlanmadi")

    def test_birakilan_istek_durur(self):
        """İptal sorgusu True dönünce arama durur — çare bulucunun içinde de ( _CareButcesi )."""
        sayi = [0]
        asil = care_uclari.girdi_durumu

        def say(v, i):
            sayi[0] += 1
            return asil(v, i)

        m = mimari(PAKETLER[(630, True)], kuyu_genisligi=1650, kuyu_derinligi=2300)  #  28 sınamalık
        with mock.patch.object(care_uclari, "girdi_durumu", say), avan_secici.korumali(lambda: sayi[0] >= 3):
            r = avan_secici.sec(m)
        self.assertEqual((r["durum"], r["neden"]), ("tamamlanmadi", "iptal"), r)
        #  En çok bir sınama geç:  çare bulucunun ilk ölçümü bütçeye bakmaz ( care_uclari.coz ).
        #  Eskiden çare bulucu iptali hiç görmüyordu:  27 sınama sürüyordu
        self.assertLessEqual(sayi[0], 4)

    def test_onbellek(self):
        """Bütçe deterministik:  aynı girdinin sonucu saklanır, ikinci istek sınamasız döner;
        dönen kopyadır ( değiştirmek saklananı bozmaz ).  Bağlam dışında ( testler, tarama )
        önbellek kullanılmaz."""
        with avan_secici.korumali():
            r1 = avan_secici.sec(self.m)
        self.assertEqual(r1["durum"], "uygun")
        r1["istek"]["asansorler"][0]["kuyu_genisligi"] = "bozuldu"
        with (
            mock.patch.object(care_uclari, "girdi_durumu", side_effect=AssertionError("sınama yapıldı")),
            avan_secici.korumali(),
        ):
            r2 = avan_secici.sec(self.m)
        self.assertEqual(r2["istek"]["asansorler"][0]["kuyu_genisligi"], self.m["kuyu_genisligi"])
        with mock.patch.object(care_uclari, "girdi_durumu", side_effect=AssertionError("sınama yapıldı")):
            with self.assertRaises(AssertionError):
                avan_secici.sec(self.m)

    def test_kapi_aramayi_yinelemez(self):
        """18 Kas ( yayın öncesi denetim ):  makine dairesi kapısı seçimi etkilemez ( _sec_ham ) —
        sunucuda kapısız seçim önbellekten gelir, kapı ona taşınır:  TEK sınama.  Eskiden önbellek
        yalnız kapılı anahtara bakıyordu, kapı her sürüklenişte arama baştan yapılıyordu ( 800 kg
        makine daireli örnek:  kapısız önbellekten 0,26 sn, her kapı yeri 9,7 sn ).  Sonuç korumasız
        seçiminkiyle aynıdır:  kapı taşınır ya da gerekçesiyle reddedilir."""
        md = mimari(PAKETLER[(630, False)])
        with avan_secici.korumali():
            self.assertEqual(avan_secici.sec(md)["durum"], "uygun")
        sayi = [0]
        asil = care_uclari.girdi_durumu

        def say(v, i):
            sayi[0] += 1
            return asil(v, i)

        hicbiri = mock.patch.object(care_uclari, "girdi_durumu", side_effect=AssertionError("sınama yapıldı"))
        #  Uygun yer ve tabliyenin kenarı ( kapi_reddi — test_elle_ayarlanan_olcu )
        for ayar in ({"md_kapi_konum": 900}, {"md_kapi_duvar": "Sağ", "md_kapi_konum": 900}):
            with self.subTest(ayar=ayar):
                m = {**md, "ayar": ayar}
                #  Paketin "henüz aranmadı" sorusu:  kapısız seçim hazırsa kapılı asansör aranmaz
                self.assertFalse(avan_secici.aranacak_mi(m))
                sayi[0] = 0
                with mock.patch.object(care_uclari, "girdi_durumu", say), avan_secici.korumali():
                    r = avan_secici.sec(m)
                self.assertEqual(sayi[0], 1)
                ham = avan_secici.sec(m)
                alanlar_ = ("durum", "istek", "kapi_reddi", "sinama")
                self.assertEqual({k: r.get(k) for k in alanlar_}, {k: ham.get(k) for k in alanlar_})
                #  Kapılı sonuç da saklanır:  aynı yer sınamasız
                with hicbiri, avan_secici.korumali():
                    self.assertEqual(avan_secici.sec(m)["istek"], r["istek"])
        #  Kapısız seçim yoksa paket arar;  yarıda kalan arama kapılı da saklanmaz
        avan_secici._ONBELLEK.clear()
        m = {**md, "ayar": {"md_kapi_konum": 950}}
        self.assertTrue(avan_secici.aranacak_mi(m))
        with mock.patch.object(avan_secici, "GUVENLIK_SURESI", -1.0), avan_secici.korumali():
            self.assertEqual(avan_secici.sec(m)["durum"], "tamamlanmadi")
        self.assertEqual(len(avan_secici._ONBELLEK), 0)

    def test_uc_baglanti_kapaninca_durur(self):
        """/api/avan/cizimler:  ekran isteği bırakınca ( bağlantı kapandı ) arama durur — eskiden
        sunucu bırakılan aramayı sonuna kadar sürdürüyordu ( 28 sınamalık kuyu ~20 sn )."""
        from testler.test_avan_cizim_ucu import govde, kart

        t = PAKETLER[(630, True)]["asansor"]
        g = govde(kart(t, kuyu_genisligi="1650", kuyu_derinligi="2300"))

        class Kapandi:
            headers = {}

            async def is_disconnected(self):
                return True

        t0 = time.monotonic()
        r = json.loads(asyncio.run(avan_cizim_uclari.api_avan_cizimler_ucu(Kapandi(), g)).body)
        self.assertEqual((r["durum"], r.get("neden")), ("tamamlanmadi", "iptal"), r)
        self.assertLess(time.monotonic() - t0, 5)


class DiskOnbellegi(unittest.TestCase):
    """17 Kas ( yayın öncesi denetim ):  sunucunun dört işçisi seçicinin sonucunu diskten paylaşır
    ( avan_secici._Onbellek ).  "Projeyi indir" Çizimler adımında bulunan asansörü başka işçide
    bulamayınca baştan arıyordu — kullanıcının 2 asansörlü projesinde 48 sn."""

    def setUp(self):
        self.kok = tempfile.mkdtemp(prefix="secici-disk-")
        self.ortam = mock.patch.dict(os.environ, {"AVAN_SECICI_ONBELLEK": self.kok})
        self.ortam.start()
        self.addCleanup(self.ortam.stop)
        self.addCleanup(shutil.rmtree, self.kok, True)
        self.m = mimari(PAKETLER[(630, True)])

    def onbellek(self):
        """Yeni bir işçinin önbelleği:  belleği boş, disk aynı."""
        return avan_secici._Onbellek()

    def sec(self, onbellek):
        with mock.patch.object(avan_secici, "_ONBELLEK", onbellek), avan_secici.korumali():
            return avan_secici.sec(copy.deepcopy(self.m))

    def test_baska_surec_diskten_okur(self):
        """Başka bir süreç ( işçi ) arar ve yazar;  bu süreç sınama yapmadan aynı sonucu alır."""
        betik = (
            "import sys, json\n"
            "sys.path[:0] = ['hesap', '.']\n"
            "from uclar import avan_secici\n"
            "m = json.loads(sys.argv[1])\n"
            "with avan_secici.korumali():\n"
            "    print(json.dumps(avan_secici.sec(m)['durum']))\n"
        )
        cikti = subprocess.run(
            [sys.executable, "-c", betik, json.dumps(self.m)],
            check=False,
            cwd=KOK,
            capture_output=True,
            text=True,
            timeout=600,
            env={**os.environ, "AVAN_SECICI_ONBELLEK": self.kok},
        )
        self.assertEqual(cikti.stdout.strip(), '"uygun"', cikti.stderr[-2000:])
        with mock.patch.object(care_uclari, "girdi_durumu", side_effect=AssertionError("sınama yapıldı")):
            r = self.sec(self.onbellek())
        self.assertEqual(r["durum"], "uygun")
        #  Diskten okunan, aramanın kendisiyle birebir ( önbelleksiz yeni arama )
        with mock.patch.dict(os.environ, {"AVAN_SECICI_ONBELLEK": "kapali"}):
            yeni = self.sec(self.onbellek())
        r.pop("sure"), yeni.pop("sure")
        self.assertEqual(r, yeni)

    def test_klasor_silinince_yeniden_kurulur(self):
        o = self.onbellek()
        self.sec(o)
        shutil.rmtree(self.kok)
        o.clear()  # hata vermez
        self.sec(o)
        self.assertTrue([x for x in os.listdir(o._disk()) if x.endswith(".json")])

    def test_program_degisince_eskisi_silinir(self):
        o = self.onbellek()
        with mock.patch.object(avan_secici, "_kod_imzasi", return_value="eski"):
            self.sec(o)
        self.assertTrue(os.listdir(os.path.join(self.kok, "eski")))
        with mock.patch.object(avan_secici, "_kod_imzasi", return_value="yeni"):
            yeni = self.onbellek()
            with mock.patch.object(care_uclari, "girdi_durumu", wraps=care_uclari.girdi_durumu) as s:
                self.assertEqual(self.sec(yeni)["durum"], "uygun")
            self.assertGreater(s.call_count, 0)  # eski programın sonucu kullanılmadı
        self.assertEqual(os.listdir(self.kok), ["yeni"])

    def test_bozuk_ve_yarim_dosya_yok_sayilir(self):
        o = self.onbellek()
        self.sec(o)
        k = o._disk()
        (ad,) = [x for x in os.listdir(k) if x.endswith(".json")]
        with open(os.path.join(k, ad), "w", encoding="utf-8") as f:
            f.write('{"anahtar": "yarım')
        with mock.patch.object(care_uclari, "girdi_durumu", wraps=care_uclari.girdi_durumu) as s:
            self.assertEqual(self.sec(self.onbellek())["durum"], "uygun")
        self.assertGreater(s.call_count, 0)
        #  Geçici dosya kalmaz ( atomik yazım )
        self.assertEqual([x for x in os.listdir(k) if x.endswith(".tmp")], [])

    def test_yarida_kalan_yazilmaz(self):
        o = self.onbellek()
        with mock.patch.object(avan_secici, "GUVENLIK_SURESI", -1.0):
            self.assertEqual(self.sec(o)["durum"], "tamamlanmadi")
        self.assertEqual([x for x in os.listdir(o._disk()) if x.endswith(".json")], [])

    def test_kapali_ve_guvensiz_klasor(self):
        with mock.patch.dict(os.environ, {"AVAN_SECICI_ONBELLEK": "kapali"}):
            o = self.onbellek()
            self.assertEqual(self.sec(o)["durum"], "uygun")
            self.assertIs(o._disk(), False)
        #  Herkesin yazabildiği klasör:  içine başkası sonuç koyabilir — kullanılmaz
        acik = tempfile.mkdtemp(prefix="secici-acik-")
        self.addCleanup(shutil.rmtree, acik, True)
        os.chmod(acik, 0o777)
        with (
            mock.patch.dict(os.environ, {"AVAN_SECICI_ONBELLEK": acik}),
            self.assertLogs(avan_secici.log, "WARNING"),
        ):
            self.assertIs(avan_secici._disk_klasoru(), False)

    def test_sinir(self):
        o = self.onbellek()
        with mock.patch.object(avan_secici, "DISK_ONBELLEK_AZAMI", 2):
            for i in range(4):
                o.koy(f"anahtar {i}", {"durum": "uygun", "i": i})
                time.sleep(0.01)
        dosyalar = [x for x in os.listdir(o._disk()) if x.endswith(".json")]
        self.assertEqual(len(dosyalar), 2)
        yeni = self.onbellek()
        self.assertEqual(yeni.al("anahtar 3"), {"durum": "uygun", "i": 3})
        self.assertIsNone(yeni.al("anahtar 0"))
        #  JSON'a birebir dönmeyen sonuç diske yazılmaz ( okunan farklı olurdu )
        o.koy("demet", {"durum": "uygun", "x": (1, 2)})
        self.assertIsNone(self.onbellek().al("demet"))


class KodImzasi(unittest.TestCase):
    """17 Kas denetimi:  disk önbelleğinin "program değişti mi" imzası taslak verisini ( kod
    klasörlerinin dışında — on-yuz/src/lib/taslaklar.json ), yazı tiplerini ve kütüphane
    sürümlerini kapsamıyordu;  ilk kullanımda hesaplanıyordu.  Yalnız taslak değişen bir
    güncellemeden sonra eski hazır asansörle bulunmuş sonuç kullanılırdı."""

    def agac(self):
        """Küçük bir program ağacı:  kod, yazı tipi ( imza klasörlerinde ), temel.py."""
        kok = tempfile.mkdtemp(prefix="imza-")
        self.addCleanup(shutil.rmtree, kok, True)
        for yol, icerik in (
            ("temel.py", b"x = 1"),
            ("cizim/kod.py", b"y = 2"),
            ("cizim/yazi/Yazi.ttf", b"yazi tipi 1"),
            ("cizim/yazi/OKU.txt", b"lisans"),
        ):
            os.makedirs(os.path.dirname(os.path.join(kok, yol)) or kok, exist_ok=True)
            with open(os.path.join(kok, yol), "wb") as f:
                f.write(icerik)
        return kok

    def test_taslak_verisi_imzada(self):
        """Taslakların dosyası kod klasörlerinin dışında:  bu sürecin yüklediği veri imzaya girer."""
        taslaklar = copy.deepcopy(avan_secici._TASLAKLAR)
        taslaklar[0]["asansor"]["kuyu_genisligi"] = "9999"
        self.assertNotEqual(
            avan_secici._imza_hesapla(),
            avan_secici._imza_hesapla(veri=[taslaklar, avan_secici._AVAN_PAKETLERI]),
        )
        self.assertNotIn(
            os.path.relpath(os.path.join(KOK, "on-yuz"), KOK).split(os.sep)[0], avan_secici._IMZA_KLASORLERI
        )

    def test_yazi_tipi_ve_kutuphane_imzada(self):
        kok = self.agac()
        ilk = avan_secici._imza_hesapla(kok=kok, veri=[])
        self.assertEqual(ilk, avan_secici._imza_hesapla(kok=kok, veri=[]))
        #  İmzanın türü olmayan dosya ( lisans metni ) imzayı değiştirmez
        with open(os.path.join(kok, "cizim", "yazi", "OKU.txt"), "wb") as f:
            f.write(b"lisans 2")
        self.assertEqual(ilk, avan_secici._imza_hesapla(kok=kok, veri=[]))
        with open(os.path.join(kok, "cizim", "yazi", "Yazi.ttf"), "wb") as f:
            f.write(b"yazi tipi 2")
        ikinci = avan_secici._imza_hesapla(kok=kok, veri=[])
        self.assertNotEqual(ilk, ikinci)
        with mock.patch("importlib.metadata.version", return_value="999.0"):
            self.assertNotEqual(ikinci, avan_secici._imza_hesapla(kok=kok, veri=[]))

    def test_programin_yazi_tipi_kapsanir(self):
        """Çizimin yazı ölçüsünün yazı tipi ( cizim/pdf — uslup.YAZI_DOSYASI ) imza klasörlerinde ve
        türlerinde:  taşınırsa ya da türü değişirse bu test kırılır."""
        from cizim import uslup

        yol = os.path.relpath(uslup.YAZI_DOSYASI, KOK)
        self.assertIn(yol.split(os.sep)[0], avan_secici._IMZA_KLASORLERI, yol)
        self.assertTrue(yol.endswith(avan_secici._IMZA_TURLERI), yol)

    def test_imza_acilista_hesaplanir(self):
        """İmza modül yüklenirken hesaplanır:  sonradan dosya okumaz ( güncelleme dosyaları yerinde
        değiştirirken eski işçi eski koduyla bulduğu sonucu yeni imzayla yazamasın )."""
        with mock.patch("builtins.open", side_effect=AssertionError("dosya okundu")):
            self.assertEqual(avan_secici._kod_imzasi(), avan_secici._KOD_IMZASI)


class PaketinAramasi(unittest.TestCase):
    """17 Kas:  "Projeyi indir" bırakılınca ( bağlantı kapandı ) paketin asansör araması durur."""

    def test_aranacaklar_arama_yapmaz(self):
        """Paketin "henüz aranmadı" sorusu ( /api/avan/aranacaklar ):  arama yapmadan, önbellekte
        sonucu olmayan asansörleri söyler;  mimarisi eksik olan aranmaz ( anında "eksik" )."""
        from testler.test_avan_cizim_ucu import govde, kart

        avan_secici._ONBELLEK.clear()
        t = PAKETLER[(630, True)]["asansor"]
        eksik = kart(t)
        del eksik["kuyu_dibi_kotu"]
        g = govde(kart(t))
        g["girdiler"]["asansorler"] = [kart(t), eksik]
        with mock.patch.object(care_uclari, "girdi_durumu", side_effect=AssertionError("arama yapıldı")):
            self.assertEqual(avan_cizim_uclari.api_avan_aranacaklar(g), {"aranacaklar": [0]})
        with avan_secici.korumali():
            from uclar import avan_cizimi

            okunan, _h = avan_uclari.avan_girdisi(g)
            self.assertEqual(avan_cizimi.secim(okunan, 0)["durum"], "uygun")
        with mock.patch.object(care_uclari, "girdi_durumu", side_effect=AssertionError("arama yapıldı")):
            self.assertEqual(avan_cizim_uclari.api_avan_aranacaklar(g), {"aranacaklar": []})

    def test_birakilan_paket_durur(self):
        from testler.test_avan_cizim_ucu import govde, kart

        avan_secici._ONBELLEK.clear()
        t = PAKETLER[(630, True)]["asansor"]
        #  ~28 sınamalık kuyu;  avan hesabı eksiksiz ( eksik avanla paket seçici koşmadan reddedilir )
        g = govde(
            kart(
                t,
                kuyu_genisligi="1650",
                kuyu_derinligi="2300",
                kabin_boyu="1400",
                kabin_genisligi="1100",
                eta="0,85",
            )
        )
        g["girdiler"]["ortak"].update(temel_a="20", temel_b="15")
        veri = {"girdiler": {"avan": g["girdiler"]}, "kapak": {"project_title": "Bırakılan"}}

        class Kapandi:
            headers = {}

            async def is_disconnected(self):
                return True

        t0 = time.monotonic()
        r = asyncio.run(avan_uclari.indir_proje_dwg_ucu(Kapandi(), veri))
        self.assertLess(time.monotonic() - t0, 15)
        self.assertIn("bırakıldı", json.loads(r.body)["hata"])
        self.assertEqual(len(avan_secici._ONBELLEK), 0)


if __name__ == "__main__":
    unittest.main()
