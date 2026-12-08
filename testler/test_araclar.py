"""GELİŞTİRME ARAÇLARI ( araclar/ ) — taramanın hüküm karşılaştırması bir
değişikliği kaçırırsa tarama boşuna "geçti" der."""

import copy
import math
import os
import unittest

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

from unittest import mock

from araclar import avan_tarama
from araclar import care_tarama
from araclar import fiziksel
from araclar import karne
from araclar import kesisme
from araclar import tarama
from cizim import cizimler
from cizim import eleman
from cizim import girdi
from cizim import kuyu_dibi
from cizim import kuyu_kesiti
from cizim import pafta
from cizim import standart
from testler import test_yerlesim_saglamligi
from uclar import avan_secici
from uclar import care_uclari

KAYIT = {"ana": {"A": {"durum": "çizildi", "sebep": ""}, "B": {"durum": "ret", "sebep": "X sığmıyor"}}}


class Karsilastirma(unittest.TestCase):
    def test_ayni_hukum_fark_yok(self):
        sonuc = [
            {"ad": "A", "durum": "çizildi", "sorun": []},
            {"ad": "B", "durum": "ret", "hata": ["X sığmıyor", "Y de"]},
        ]
        self.assertEqual(tarama.karsilastir("ana", sonuc, KAYIT), [])

    def test_tek_kuyuda_zincirler_asansor_asansor(self):
        """Tek kuyunun ortak çiziminde iki asansörün aynı kottaki sıraları ayrı zincirdir
        ( ölçünün "asansor" işareti );  işaretsiz çizimde geometri.zincirler ile aynı."""

        def olcu(a, b, n=None):
            el = {"tip": "olcu", "yon": "yatay", "kot": 100.0, "a": (a, 0), "b": (b, 0), "uzunluk": b - a}
            return el if n is None else dict(el, asansor=n)

        kapanir = lambda e: all(abs(z["toplam"] - (z["son"] - z["bas"])) < 0.5 for z in tarama._zincirler(e))
        #  İki asansörün sıraları arasında ayırma kirişi kadar boşluk:  ikisi de kapanır
        self.assertTrue(
            kapanir([olcu(0, 1000, 0), olcu(1000, 2000, 0), olcu(2140, 3000, 1), olcu(3000, 4100, 1)])
        )
        #  Aynı asansörün zincirinde eksik aralık yakalanır
        self.assertFalse(kapanir([olcu(0, 1000, 0), olcu(1500, 2000, 0), olcu(2140, 4100, 1)]))
        #  İşaretsiz ( tek asansörlü ) çizimde eskisi gibi tek zincir
        self.assertFalse(kapanir([olcu(0, 1000), olcu(2140, 3000)]))

    def test_tek_kuyu_grubu_tam_boy_perdeli_duzeni_tarar(self):
        """Tek kuyu grubu ağırlığı ortada kalan ( tam boy perdeli — m.5.2.5.5.2.2 ) düzenleri
        de tarar ve kayıtta çizilmiş görünürler:  11 Kas'a kadar ret sebebiydi."""
        import json

        adlar = {ad for ad, _v in tarama.duzenler("tek_kuyu")}
        with open(tarama.HUKUMLER, encoding="utf-8") as f:
            kayit = json.load(f)["tek_kuyu"]
        for ad in ("taslak 1000 + 1250", "taslak 1275 + 1250"):
            self.assertIn(ad, adlar)
            self.assertEqual(kayit[ad]["durum"], "çizildi", ad)
        self.assertGreaterEqual(sum(v["durum"] == "çizildi" for v in kayit.values()), 30)

    def test_hukum_ve_sebep_degisimi(self):
        sonuc = [
            {"ad": "A", "durum": "ret", "hata": ["Z yok"]},
            {"ad": "B", "durum": "ret", "hata": ["W yok"]},
        ]
        f = tarama.karsilastir("ana", sonuc, KAYIT)
        self.assertEqual(
            f, ["A:  çizildi → ret  ( Z yok )", "B:  ret → ret  ( W yok )  ·  önceki sebep:  X sığmıyor"]
        )

    def test_sorun_cokme_ve_eksik_duzen(self):
        sonuc = [
            {"ad": "A", "durum": "çizildi", "sorun": ["kuyu_plani: NaN kabin"]},
            {"ad": "C", "durum": "çöktü", "ayrinti": "KeyError"},
        ]
        f = tarama.karsilastir("ana", sonuc, KAYIT)
        self.assertIn("düzen artık taranmıyor:  B", f)
        self.assertIn("yeni düzen ( kayıtta yok ):  C  →  çöktü", f)
        self.assertIn("SORUN  A:  kuyu_plani: NaN kabin", f)
        self.assertIn("ÇÖKTÜ  C:  KeyError", f)

    def test_kayit_butun_gruplari_kapsar(self):
        import json

        with open(tarama.HUKUMLER, encoding="utf-8") as f:
            kayit = json.load(f)
        self.assertEqual(sorted(kayit), sorted(tarama.GRUPLAR))
        self.assertEqual(
            {g: len(v) for g, v in kayit.items()},
            {g: sum(1 for _ in tarama.duzenler(g)) for g in tarama.GRUPLAR},
        )

    def test_karne_kotulesmesi_de_iyilesmesi_de_durdurur(self):
        #  Cırcır ( araclar/karne ):  sayı artarsa kötüleşme, azalırsa kayıt
        #  yenilenmeli — ikisi de taramayı başarısız yapar
        kayit = {"ana": {"A": {"kuyu_plani": {"maske_kenar_siliyor": 2}}}}
        sonuc = [
            {"ad": "A", "durum": "çizildi", "sorun": [], "karne": {"kuyu_plani": {"maske_kenar_siliyor": 3}}},
            {"ad": "B", "durum": "çizildi", "sorun": [], "karne": {}},
        ]
        f = tarama.karne_farklari("ana", sonuc, kayit)
        self.assertEqual(len(f), 1)
        self.assertTrue(f[0].startswith("KARNE KÖTÜLEŞTİ  A · kuyu_plani"), f)
        sonuc[0]["karne"] = {"kuyu_plani": {"maske_kenar_siliyor": 1}}
        f = tarama.karne_farklari("ana", sonuc, kayit)
        self.assertTrue(f and f[0].startswith("KARNE İYİLEŞTİ  A · kuyu_plani"), f)
        sonuc[0]["karne"] = {"kuyu_plani": {"maske_kenar_siliyor": 2}}
        self.assertEqual(tarama.karne_farklari("ana", sonuc, kayit), [])

    def test_karne_kaydi_taranan_duzenlerden(self):
        kayit = karne.oku(karne.TARAMA_KAYDI)
        self.assertEqual(sorted(kayit), sorted(tarama.GRUPLAR))
        for g, duzenler in kayit.items():
            with self.subTest(grup=g):
                self.assertLessEqual(set(duzenler), {ad for ad, _ in tarama.duzenler(g)})
                for cizimler_ in duzenler.values():
                    for sayilar in cizimler_.values():
                        self.assertLessEqual(set(sayilar), set(karne.KURALLAR) | set(karne.TARAMA_KURALLARI))


def _beton(x, y, g, d):
    return eleman.dikdortgen("TARAMA", x, y, g, d, tip="tarama")


def _ornek():
    return {k: (dict(v) if isinstance(v, dict) else v) for k, v in girdi.ORNEK.items()}


class Kesisme(unittest.TestCase):
    """araclar/kesisme.py:  biçimi olan parçada çizilen biçimdir, dikdörtgen yalnız
    mantık zarfı ( svg._bicim zarfı çizmez ) — 21 Eki:  ağırlık konsolunun
    görünmeyen zarfı perde yazısına "binen" sayılıyordu ( 4815-6 DBGW 1315,
    63444-2 kuyu 2455 )."""

    def _yazi(self):
        return eleman.yazi(138.25, 651.25, "AĞIRLIK PERDESİ", 70.0, aci=90)

    def test_bicimli_parcada_zarf_kenari_sayilmaz(self):
        plaka = eleman.dikdortgen("KONSOL", 0, 282, 160, 100, ad="plaka")
        plaka["bicim"] = [{"noktalar": [(0, 292), (40, 292), (40, 1788), (0, 1788)]}]
        self.assertEqual(kesisme.kesismeler([plaka, self._yazi()]), [])
        #  Biçimsiz aynı dikdörtgen çizilir:  kenarı yazıdan geçer
        dz = eleman.dikdortgen("KONSOL", 0, 282, 160, 100, ad="plaka")
        self.assertEqual([x[2:] for x in kesisme.kesismeler([dz, self._yazi()])], [("KONSOL", "plaka")] * 2)

    def test_duvar_ici_kenar_payiyla(self):
        """Duvara 1 mm giren yazı kutusu ( kâğıtta 0,05 mm ) duvarın içinde sayılmaz
        — kenar denetimiyle aynı pay ( 2·k );  gerçekten içindeki sayılır."""
        duvar = eleman.dikdortgen("TARAMA", -150, 0, 150, 1850, tip="tarama")
        yazi = eleman.yazi(328, 1698, "HALAT BAĞLANTISI", 70.0)
        kb = kesisme.yazi_kutusu(yazi)
        self.assertLess(kb[1], 0.0)  # kutu duvara giriyor ( −1 )
        self.assertEqual(kesisme.kesismeler([duvar, yazi]), [])
        yazi["x"] -= 100
        self.assertIn("TARAMA-İÇİ", [x[2] for x in kesisme.kesismeler([duvar, yazi])])

    def test_bicimin_kenari_sayilir(self):
        kol = eleman.dikdortgen("KONSOL", 160, 2000, 100, 30, ad="kol")
        kol["bicim"] = [{"noktalar": [(0, 600), (283, 600), (283, 640), (0, 640)]}]
        f = kesisme.kesismeler([kol, self._yazi()])
        self.assertTrue(f and all(x[2:] == ("KONSOL", "kol") for x in f), f)


class Fiziksel(unittest.TestCase):
    """araclar/fiziksel.py:  her kural bir hatalı, bir doğru düzenle ( 17 Eki —
    PR #26'nın üç hatası bu kurallarla bulundu )."""

    def test_r1_beton_parcaya_giriyor(self):
        duvar = _beton(1000, 0, 200, 2000)
        icinde = eleman.dikdortgen("KONSOL", 980, 500, 150, 150, ad="makine_sasesi")
        yaninda = eleman.dikdortgen("KONSOL", 840, 500, 150, 150, ad="makine_sasesi")
        f = fiziksel.sorunlar({}, "makine_dairesi", [duvar, icinde])
        self.assertEqual(len(f), 1)
        self.assertIn("R1 beton parçaya giriyor  makine_sasesi", f[0])
        self.assertEqual(fiziksel.sorunlar({}, "makine_dairesi", [duvar, yaninda]), [])

    def test_r1_bicime_bakar(self):
        """Biçimi olan parçada zarfa değil biçime bakılır:  zarfı duvara
        değen ama biçimi değmeyen parça sorun değildir."""
        duvar = _beton(1000, 0, 200, 2000)
        el = eleman.dikdortgen("KONSOL", 900, 500, 150, 150, ad="konsol")
        el["bicim"] = [{"noktalar": [(900, 500), (990, 500), (990, 650), (900, 650)]}]
        self.assertEqual(fiziksel.sorunlar({}, "makine_dairesi", [duvar, el]), [])

    def test_r2_kuyu_boslugunda_beton(self):
        g = _ornek()
        tavan = kuyu_kesiti.yerlesim(g)["M"]["tavan"]
        D = g["kuyu"]["derinlik"]
        e = [_beton(-150, -1500, D + 300, 150), _beton(D, -1500, 150, tavan + 1650)]
        self.assertEqual(fiziksel.sorunlar(g, "kuyu_kesiti_yan", e), [])
        #  Kuyunun içine inen duvar ( oda duvarı hatası, PR #26 )
        e.append(_beton(D - 300, tavan - 1200, 200, 1200))
        f = fiziksel.sorunlar(g, "kuyu_kesiti_yan", e)
        self.assertTrue(any("R2 kuyu boşluğunda beton" in m for m in f), f)

    def test_r3_duvarin_alti_bosta_lento_haric(self):
        g = _ornek()
        taban = _beton(-150, -1500, 2500, 150)
        havada = _beton(-150, 3000, 150, 2000)
        f = fiziksel.sorunlar(g, "kuyu_kesiti_yan", [taban, havada])
        self.assertTrue(any("R3 duvarın altı boşta" in m for m in f), f)
        #  Altında kapı varsa lentodur
        kapi = eleman.dikdortgen("KAPI", -150, 0, 150, 2300)
        self.assertEqual(fiziksel.sorunlar(g, "kuyu_kesiti_yan", [taban, havada, kapi]), [])

    def test_r3_dar_doseme_duvar_sayilmaz(self):
        """Kuyunun arkasından 195 mm taşan, 250 kalın oda döşemesi:  dar da olsa
        döşemedir ( 21 Eki bulanık tarama — 63444-2, kuyu derinliği 2455 ).  Aynı
        ölçüde adsız düşey beton ise duvardır, altı boştaysa sorun."""
        g = _ornek()
        taban = _beton(-150, -1500, 2500, 150)
        doseme = _beton(2705, 6000, 195, 250)
        ad = eleman.ad(eleman.dikdortgen("KUYU-DUVAR", 2705, 6000, 195, 250), "oda_dosemesi")
        self.assertEqual(fiziksel.sorunlar(g, "kuyu_kesiti_yan", [taban, doseme, ad]), [])
        f = fiziksel.sorunlar(g, "kuyu_kesiti_yan", [taban, doseme])
        self.assertTrue(any("R3 duvarın altı boşta" in m for m in f), f)

    def test_r4_kuyu_planinda_binis(self):
        kabin = eleman.dikdortgen("KABIN", 500, 300, 1000, 1200, ad="kabin")
        agirlik = eleman.dikdortgen("AGIRLIK", 1450, 400, 150, 800, ad="agirlik")
        f = fiziksel.sorunlar({}, "kuyu_plani", [kabin, agirlik])
        self.assertEqual(len(f), 1)
        self.assertIn("R4 kabin / agirlik biniyor", f[0])
        agirlik["x"] = 1550
        self.assertEqual(fiziksel.sorunlar({}, "kuyu_plani", [kabin, agirlik]), [])

    def test_ornek_projeler_temiz(self):
        """Programın örnek projeleri ( makine dairesiz ve daireli ) bütün
        çizimlerinde fiziksel olarak tutarlıdır."""
        for md in (False, True):
            with self.subTest(makine_dairesi=md):
                g = _ornek()
                if md:
                    g["makine"] = dict(g["makine"], yeri="Makine dairesi")
                for c in pafta.SIRA_MD if md else pafta.SIRA_MRL:
                    e = cizimler.CIZIMLER[c][1](g)
                    self.assertEqual(fiziksel.sorunlar(g, c, e), [], c)


if __name__ == "__main__":
    unittest.main()


class DogrulukOlcumu(unittest.TestCase):
    """SEÇİCİ DOĞRULUK PLANI ( 27 Kas, Adım 1 ):  avan taramasının dar ekseni ve güvenceleri,
    çare taraması.  Ölçüm yanlışsa düzeltmelerin etkisi yanlış ölçülür."""

    def test_dar_eksen_senaryolari(self):
        liste = avan_tarama.dar_senaryolari()
        kimlikler = [k for k, _a, _m in liste]
        self.assertEqual(len(kimlikler), len(set(kimlikler)))
        #  10 hazır asansör × 8 kuyu + 5 makine daireli × 2 odalı + kullanıcının 4 vakası
        self.assertEqual(len(liste), 94)
        m = dict(next(m for k, _a, m in liste if k == "vaka|800|k900|s4050"))
        self.assertEqual((m["kuyu_genisligi"], m["kuyu_derinligi"], m["kapi_genisligi"]), (1800, 2700, 900))
        self.assertEqual(m["kuyu_tavani_kotu"], "+28,75")
        self.assertTrue(m["durak_kotlari"].startswith("-2,60; +0,70; +3,70"))
        self.assertTrue(m["durak_kotlari"].endswith("+24,70"))
        #  Temel eksen değişmedi ( kaydı ve CI işleri aynı )
        self.assertEqual(len(avan_tarama.senaryolar()), 581)

    def test_bir_adim_geri(self):
        """G2'nin geri adımı mimarınkine doğru;  arada bir adım yoksa ölçülmez."""
        self.assertEqual(avan_tarama._geri({"eski": "1800", "yeni": 1980.0}), 1970)
        self.assertEqual(avan_tarama._geri({"eski": "+28,75", "yeni": "+29,00"}), "+28,99")
        #  Kuyu dibi aşağı iner:  geri adım yukarı
        self.assertEqual(avan_tarama._geri({"eski": "-4,70", "yeni": "-4,95"}), "-4,94")
        self.assertIsNone(avan_tarama._geri({"eski": "1800", "yeni": 1805.0}))
        self.assertIsNone(avan_tarama._geri({"eski": "+28,75", "yeni": "+28,76"}))

    def test_guvenceler(self):
        """Sahte seçiciyle:  bir adım eksiği uygunsa G2;  büyütmede gereken G3, sığmaz G4."""
        m = {"kuyu_genisligi": 1800, "kuyu_derinligi": 2700}
        gereken = {
            "durum": "gereken",
            "gereken": [{"anahtar": "kuyu_genisligi", "eski": "1800", "yeni": 1980.0}],
        }
        uygun = {"durum": "uygun", "istek": {"asansorler": [{"agirlik_yeri": "Arka"}]}}
        with mock.patch.object(avan_secici, "sec", return_value=uygun) as sec:
            g = avan_tarama.guvenceler(m, gereken)
        self.assertEqual([x[0] for x in g], ["G2"])
        self.assertEqual(sec.call_args[0][0]["kuyu_genisligi"], 1970)
        with mock.patch.object(avan_secici, "sec", return_value={"durum": "gereken", "gereken": []}):
            self.assertEqual([x[0] for x in avan_tarama.guvenceler(m, uygun)], ["G3", "G3"])
        with mock.patch.object(avan_secici, "sec", return_value={"durum": "sigmaz", "nedenler": ["x"]}):
            self.assertEqual([x[0] for x in avan_tarama.guvenceler(m, uygun)], ["G4", "G4"])
        with mock.patch.object(avan_secici, "sec", return_value={"durum": "gereken", "gereken": []}):
            self.assertEqual(avan_tarama.guvenceler(m, gereken), [])

    def test_korkuluk_yerlesimi_alinca_g3k(self):
        """4 Ara gece ( B/125, B/155, B/202 ):  ağırlık arkada uygun;  kuyu derinleşince arka kenarda
        korkuluk gerekir, kabin üstü kasnağı onun yolunu keser — seçici yana geçer, genişlik ister.
        Kaybedilen yerleşimin gerçek engeli yalnız korkuluktansa G3K ( rapor );  başka engel ya da
        yerleşim aynı kaldıysa G3."""
        m = {"kuyu_genisligi": 2190, "kuyu_derinligi": 3370}
        uygun = {"durum": "uygun", "istek": {"asansorler": [{"agirlik_yeri": "Arka"}]}}
        kasnak = "Kabin üstü kasnağı arka kenardaki korkuluğun yolunu kesiyor — kasnak aralığını daraltın."
        aciklik = "Karşı ağırlık ile kabin arasında 50 mm açıklık yok ( TS EN 81-20 m.5.2.5.5.1 h )"

        def gereken(yerlesim, nedenler):
            return {
                "durum": "gereken",
                "gereken": [
                    {
                        "anahtar": "kuyu_genisligi",
                        "eski": "2190",
                        "yeni": 2450.0,
                        "sebep": "Bu kabin ve karşı ağırlığı daha küçük kuyuya sığmıyor.",
                    }
                ],
                "yerlesim": yerlesim,
                "denenen": [{"yerlesim": "ağırlık arkada", "nedenler": nedenler}],
            }

        for r2, beklenen in (
            (gereken("ağırlık yanda", [kasnak, "bölüm:siginma_alanlari"]), "G3K"),
            (gereken("ağırlık yanda", [kasnak, aciklik]), "G3"),
            (gereken("ağırlık yanda", ["bölüm:siginma_alanlari"]), "G3"),
            (gereken("ağırlık arkada", [kasnak]), "G3"),
        ):
            with self.subTest(r2["denenen"][0]["nedenler"], yerlesim=r2["yerlesim"]):
                with mock.patch.object(avan_secici, "sec", return_value=r2):
                    self.assertEqual([x[0] for x in avan_tarama.guvenceler(m, uygun)], [beklenen] * 2)

    def test_korkuluk_esigi_kacinilmazsa_g3k(self):
        """6 Ara gece ( B/73, B/42, B/83 ):  büyütmede yalnız revizyon kutusu – tavan sorunu çıkıyor
        ( korkuluk asılı parçadan içeri alınamaz ).  Fazla yer hangi yana verilse bir kenar korkuluk
        eşiğini geçiyorsa ( genişlikte iki yanın payı toplamı, derinlikte arkanınki BUYUTME'den az )
        G3K ( rapor );  pay yetiyorsa ya da sebep başka bir şeyse G3.  "Korkuluk" sebebi eskisi gibi
        paya bakılmadan G3K."""
        m = {"kuyu_genisligi": 1880, "kuyu_derinligi": 2400}
        uygun = {"durum": "uygun", "istek": {"asansorler": [{"agirlik_yeri": "Sağ"}]}}
        revizyon = "Revizyon kutusu – tavan parçası:  regülatör, 215 mm < 500 mm"
        korkuluk = "Korkuluk – tavan parçası:  kuyu tavanı, 105 mm < 300 mm"
        sigmiyor = "Bu kabin ve karşı ağırlığı daha küçük kuyuya sığmıyor."

        def gereken(*sebepler):
            return {
                "durum": "gereken",
                "gereken": [
                    {"anahtar": a, "eski": "0", "yeni": "1", "sebep": s}
                    for a, s in zip(("kuyu_tavani_kotu", "kuyu_derinligi"), sebepler)
                ],
            }

        for sebepler, paylar, beklenen in (
            #  Gecenin altı bulgusunun aralığında:  iki yan 40 + 25 < 100, arka 60 < 100
            ((revizyon,), {"Sol": 40.0, "Sağ": 25.0, "Arka": 60.0, "Ön": math.inf}, ["G3K", "G3K"]),
            #  Genişlikte pay yetiyor ( 70 + 40 ), derinlikte yetmiyor
            ((revizyon,), {"Sol": 70.0, "Sağ": 40.0, "Arka": 40.0}, ["G3", "G3K"]),
            #  1,10 m korkuluk ya da komşunun açık yanı:  eşik yok
            ((revizyon,), {"Sol": math.inf, "Sağ": 25.0, "Arka": math.inf}, ["G3", "G3"]),
            #  Sebep korkuluk değil ya da yalnız o değil
            ((sigmiyor,), {"Sol": 0.0, "Sağ": 0.0, "Arka": 0.0}, ["G3", "G3"]),
            ((revizyon, sigmiyor), {"Sol": 0.0, "Sağ": 0.0, "Arka": 0.0}, ["G3", "G3"]),
            #  Korkuluk sebebi ( 30 Kas kuralı ):  paya bakılmaz
            ((korkuluk,), {"Sol": 300.0, "Sağ": 300.0, "Arka": 300.0}, ["G3K", "G3K"]),
        ):
            with self.subTest(sebepler=[s[:20] for s in sebepler], paylar=paylar):
                with (
                    mock.patch.object(avan_secici, "sec", return_value=gereken(*sebepler)),
                    mock.patch.object(avan_tarama, "_korkuluk_paylari", return_value=paylar),
                ):
                    self.assertEqual([x[0] for x in avan_tarama.guvenceler(m, uygun)], beklenen)

    def test_kapi_dugmesi_uygun_yapiyorsa_g3d(self):
        """8 Ara gece B/89 ( kullanıcı:  "G3D + hızlı test" ):  büyük kuyu ölçü isteyince ekranın kapı
        tipi düğmesi de denenir ( avan_secici.KAPI_ARAMASI ), büyütülmüş kuyuyla.  "uygun" yapıyorsa
        G3D ( rapor;  metin bulunan tipi söyler );  bulamayan ya da yalnız daha az isteyen düğmede G3
        kalır.  Korkuluk ( G3K ) ve sığmaz ( G4 ) düğmeye gitmez."""
        m = {"kuyu_genisligi": 2500, "kuyu_derinligi": 3020}
        uygun = {"durum": "uygun", "istek": {"asansorler": [{"agirlik_yeri": "Sağ"}]}}
        paylar = {"Sol": 300.0, "Sağ": 300.0, "Arka": 300.0}

        def gereken(yeni, sebep="Bu kabin ve karşı ağırlığı daha küçük kuyuya sığmıyor."):
            return {
                "durum": "gereken",
                "gereken": [{"anahtar": "kuyu_derinligi", "eski": "3020", "yeni": yeni, "sebep": sebep}],
            }

        korkuluk = gereken(3060.0, "Korkuluk – tavan parçası:  kuyu tavanı, 105 mm < 300 mm")
        bulundu = {**uygun, "kapi_aramasi": "bulundu", "kapi_tipi_secimi": "Teleskopik Sağ"}
        azalan = {**gereken(3040.0), "kapi_aramasi": "bulundu", "kapi_tipi_secimi": "Teleskopik Sol"}
        for varsayilan, dugme, beklenen in (
            (gereken(3060.0), bulundu, "G3D"),
            (gereken(3060.0), {**gereken(3060.0), "kapi_aramasi": "yok"}, "G3"),
            #  Düğme daha az istiyor ama "uygun" değil:  güvence "uygun kalır"
            (gereken(3060.0), azalan, "G3"),
            (korkuluk, bulundu, "G3K"),
            ({"durum": "sigmaz", "nedenler": ["x"]}, bulundu, "G4"),
        ):
            with self.subTest(beklenen=beklenen, dugme=dugme.get("kapi_aramasi")):
                cagri = []

                def sec(x, varsayilan=varsayilan, dugme=dugme, cagri=cagri):
                    cagri.append(x)
                    return dugme if x.get(avan_secici.KAPI_ARAMASI) else varsayilan

                with (
                    mock.patch.object(avan_secici, "sec", side_effect=sec),
                    mock.patch.object(avan_tarama, "_korkuluk_paylari", return_value=paylar),
                ):
                    g = avan_tarama.guvenceler(m, uygun)
                self.assertEqual([x[0] for x in g], [beklenen] * 2)
                dugmeye = [
                    (x["kuyu_genisligi"], x["kuyu_derinligi"])
                    for x in cagri
                    if x.get(avan_secici.KAPI_ARAMASI)
                ]
                self.assertEqual(dugmeye, [(2600, 3020), (2500, 3120)] if beklenen in ("G3D", "G3") else [])
                if beklenen == "G3D":
                    self.assertIn("düğmeyle uygun:  Teleskopik Sağ", g[0][1])

    def test_korkuluk_paylari_gercek_paketle(self):
        """_korkuluk_paylari seçicinin isteğinden çizim girdisini kurar ( uygulama_istegi,
        cizim_uclari, kabin_ustu ):  paketin kendi kuyusunda her kenarın payı ya sınırsız ya da en
        çok 0,30 m'dir;  isteği değiştirmez."""
        t = avan_secici.paketler()[(630, True)]
        istek = avan_secici._istek(t, avan_tarama._paket_mimarisi(t))
        once = copy.deepcopy(istek)
        paylar = avan_tarama._korkuluk_paylari({"istek": istek})
        self.assertIsNotNone(paylar)
        self.assertTrue({"Sol", "Sağ", "Arka"} <= set(paylar), paylar)
        for yan, pay in paylar.items():
            self.assertTrue(pay == math.inf or pay <= standart.KORKULUK_BOSLUK, (yan, pay))
        self.assertEqual(istek, once)

    def test_buyutme_guvencesi_degismez(self):
        """G3 / G4 ( 27 Kas — planın Adım 6'sı ):  dar eksende bozulursa ihlal ( tarama BAŞARISIZ );
        G2 rapor kalır.  Temel eksende güvence ölçülmez."""
        self.assertEqual(avan_tarama.DEGISMEZ_GUVENCELER, ("G3", "G4"))
        t = avan_secici.paketler()[(630, True)]
        uygun = {"durum": "uygun", "istek": {"asansorler": [{"agirlik_yeri": "Sağ"}]}, "acik_bolumler": []}
        with (
            mock.patch.object(avan_secici, "sec", return_value=uygun),
            mock.patch.object(avan_tarama, "_ihlaller", return_value=[]),
            mock.patch.object(
                avan_tarama, "guvenceler", return_value=[("G2", "a"), ("G3", "b"), ("G4", "c")]
            ),
        ):
            dar = avan_tarama.dene(
                ("dar|630|x", (630, True), {"kuyu_genisligi": 1800, "kuyu_derinligi": 2000})
            )
            temel = avan_tarama.dene(
                ("kuyu|630|x", (630, True), {"kuyu_genisligi": 1800, "kuyu_derinligi": 2000})
            )
        self.assertEqual(dar["ihlal"], ["G3:  b", "G4:  c"])
        self.assertEqual(len(dar["guvence"]), 3)
        self.assertEqual((temel["ihlal"], temel["guvence"]), ([], []))
        self.assertIsNotNone(t)

    def test_care_taramasi_onerinin_guvencesi(self):
        """Çare taraması önerinin sözünü bağımsız denetler:  sorun kalırsa, yeni sorun çıkarsa,
        hesap durursa ihlal;  söylenen ortaya çıkan sorun ihlal değil."""
        once = ({"A": "A:  x", "B": "B:  y"}, True, set(), frozenset(), True)
        oneri = {"anahtar": "k", "yeni": 1, "yontem": "türev", "gider": ["A:  x"], "ortaya_cikan": ["C"]}
        care = {
            "careler": [{"metin": "A:  x", "oneriler": [oneri]}, {"metin": "B:  y", "oneriler": []}],
            "tamamlandi": True,
            "sinama": 3,
        }
        for sonra, beklenen in (
            (({"B": "B:  y", "C": "C:  z"}, True), []),
            (({"A": "A:  x", "B": "B:  y"}, True), ["gidereceği sorun kaldı"]),
            (({"B": "B:  y", "D": "D:  w"}, True), ["yeni sorun"]),
            (({"B": "B:  y"}, False), ["hesap durdu"]),
        ):
            with (
                self.subTest(sonra),
                mock.patch.object(
                    care_uclari,
                    "girdi_durumu",
                    side_effect=[once, sonra + (set(), frozenset(), True)],
                ),
                mock.patch.object(care_uclari, "coz", return_value=care),
                mock.patch.object(care_uclari, "girdi_yaz", return_value={}),
            ):
                r = care_tarama.dene(("x", {}))
            self.assertEqual([i.split(":  ", 1)[1].split(" [")[0] for i in r["ihlal"]], beklenen)
            self.assertEqual(r["caresiz"], ["B"])

    def test_care_taramasi_secim_ciftini_birlikte_yazar(self):
        """Seçim çifti ( #192:  siginma_tipi_dip + aski_duzeni ):  öneri "ek" kutularıyla birlikte
        yazılır, ön yüzün "Uygula"sı gibi.  Yalnız ilk kutu yazılınca çift yarım kalır, sorun
        kalır — 2–4 Ara gece taraması her gece "gidereceği sorun kaldı" diyordu ( A/551 @2026120322 )."""
        once = ({"A": "A:  x"}, True, set(), frozenset(), True)
        oneri = {
            "anahtar": "siginma_tipi_dip",
            "yeni": "Yatarak",
            "ek": [{"anahtar": "aski_duzeni", "yeni": "Kabin altı"}],
            "yontem": "seçim",
            "gider": ["A:  x"],
            "ortaya_cikan": [],
        }
        care = {"careler": [{"metin": "A:  x", "oneriler": [oneri]}], "tamamlandi": True, "sinama": 1}
        yazilan = []

        def yaz(veri, _i, anahtar, yeni):
            yazilan.append((anahtar, yeni))
            return {**veri, anahtar: yeni}

        def durum(veri, _i):
            if not veri:
                return once
            #  Sorun yalnız çiftin İKİ kutusu birlikte yazılınca gider
            kalan = {} if {"siginma_tipi_dip", "aski_duzeni"} <= set(veri) else {"A": "A:  x"}
            return (kalan, True, set(), frozenset(), True)

        with (
            mock.patch.object(care_uclari, "girdi_durumu", side_effect=durum),
            mock.patch.object(care_uclari, "coz", return_value=care),
            mock.patch.object(care_uclari, "girdi_yaz", side_effect=yaz),
        ):
            r = care_tarama.dene(("x", {}))
        self.assertEqual(r["ihlal"], [])
        self.assertEqual(yazilan, [("siginma_tipi_dip", "Yatarak"), ("aski_duzeni", "Kabin altı")])


class MerdivenRetinSebebiDegil(unittest.TestCase):
    """M-G1 ( 27 Kas — cikti/devir/MERDIVEN_PLANI.md ):  çizim taraması reddedilen düzeni bir kez
    de kuyu dibi merdiveni hiç yokken çizer;  sorunlar farklıysa düzen sorunludur ( tarama
    BAŞARISIZ ).  Denetim boşuna "geçti" demesin."""

    def test_sorunlar_ayniysa_sessiz_farkliysa_sorun(self):
        for merdivensiz, sorunlu in ((["X sığmıyor"], False), ([], True), (["Y sığmıyor"], True)):

            def yanit(_v, merdivensiz=merdivensiz):
                #  Merdiven hiç yok:  kuyu dibinin merdiven yerleri boş
                self.assertEqual(kuyu_dibi.merdiven_adaylari(None, None, None, None, None), [])
                return {"aktif": not merdivensiz, "hata": merdivensiz}

            with (
                self.subTest(merdivensiz=merdivensiz),
                mock.patch.object(test_yerlesim_saglamligi, "cizim_yaniti", side_effect=yanit),
            ):
                r = tarama.merdiven_sebep_mi({}, ["X sığmıyor"])
            self.assertEqual(bool(r), sorunlu, r)
            if sorunlu:
                self.assertTrue(r[0].startswith("M-G1:  merdiven retin sebebi"), r)

    def test_reddedilen_duzende_denetlenir(self):
        """tarama.duzen:  ret + merdivensiz farklı → sorun;  karşılaştırma onu bildirir."""
        yanitlar = [{"aktif": False, "hata": ["X sığmıyor"]}, {"aktif": True}]
        with mock.patch.object(test_yerlesim_saglamligi, "cizim_yaniti", side_effect=yanitlar):
            r = tarama.duzen("A", {})
        self.assertEqual(r["durum"], "ret")
        self.assertTrue(r["sorun"][0].startswith("M-G1"), r)
        farklar = tarama.karsilastir("ana", [r], {"ana": {"A": {"durum": "ret", "sebep": "X sığmıyor"}}})
        self.assertEqual(len(farklar), 1)
        self.assertTrue(farklar[0].startswith("SORUN  A:  M-G1"), farklar)
