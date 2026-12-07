"""HESAP → ÇİZİM KÖPRÜSÜ ( cizim/kopru.py ) ve birleşik programın çizim uçları.

Hesap programının kopyası hesap/ klasöründedir;  motoru ve uçları buradan
çağrılır ( kökler:  pyproject.toml — pytest )."""

import copy
import io
import json
import os
import unittest
import zipfile

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

import ezdxf

from uclar import cizim_uclari
from uclar import uygulama_uclari
from cizim import girdi
from tasarim import alanlar
from cizim import kopru
from cizim import makine_dairesi
from cizim import sabitler
from motor.uygulama import mukavemet_girdi
from motor.uygulama import uygulama_girdisi
from motor.uygulama import uygulama_hesabi
from hesap_girdi import ASANSOR, ASANSOR_MD, ORTAK, ORTAK_MD, SABITLER
from cizim import parca_kotlari
from testler import test_yerlesim_saglamligi
from testler.test_taslaklar import TASLAKLAR
from uclar import uygulama_istegi


def _veri(md=False, **ek):
    return {
        "asansorler": [dict(ASANSOR_MD if md else ASANSOR, siginma_tipi_dip="Yatarak", **ek)],
        "proje_geneli": dict(ORTAK_MD if md else ORTAK),
        "sabitler": dict(SABITLER),
    }


def _kur(veri, proje="ÖRNEK PROJE"):
    """Programın yolu:  formun isteği → hesap → köprü.  ( [ ( g, hata ) ], sonuç, girdiler )"""
    asansorler, ortak = uygulama_istegi.asansor_girdileri(veri)
    s = uygulama_hesabi.hesapla_coklu(asansorler, ortak)
    return cizim_uclari.girdiler(veri, asansorler, ortak, s if s.get("aktif") else None, proje), s, asansorler


def _tam(veri):
    """Köprünün gördüğü tamamlanmış girdi ( tek asansör )."""
    asansorler, ortak = uygulama_istegi.asansor_girdileri(veri)
    return uygulama_girdisi.tamamla({**uygulama_girdisi.varsayilanlar(), **ortak, **asansorler[0]})


class OrnekProjeler(unittest.TestCase):
    """Örnek projelerin çizim girdisi köprüden önce ELLE kuruluyordu
    ( ornekler/uret.py );  köprü aynı girdiyi vermeli — çizimler değişmesin."""

    def _elle(self, md):
        g = copy.deepcopy(girdi.ORNEK)
        g["proje"] = {
            "ad": "ÖRNEK PROJE",
            "asansor": "ASANSÖR 1",
            "olcek": 20,
            "grup_sirasi": None,
            "ayirma_kirisi": None,
        }
        g["dusey"].update(
            {
                "kabin_paten_arasi": 3300,
                "agirlik_paten_arasi": 3060,
                "beyan_hizi": 1.6,
                "durak_adedi": 11,
                "kat_yuksekligi": 2900,
                "son_kat": 5000,
                "kabin_tampon_baba": 306,
                "kabin_tampon_boyu": 618,
                "kabin_carpma_arasi": 96,
                "kabin_tampon_ezilme": 203,
                "agirlik_tampon_baba": 300,
                "agirlik_tampon_boyu": 618,
                "agirlik_carpma_arasi": 150,
                "agirlik_tampon_ezilme": 203,
                "kabin_konsol_arasi": 1500,
                "agirlik_konsol_arasi": 1500,
                #  Kat adları ( kopru._durak_adlari ):  ölçüyle girişte en alt durak
                #  ±0,00 — giriş katı, adlar 0 … 10
                "durak_adlari": [str(i) for i in range(11)],
                "giris_duragi": 1,
            }
        )
        g["kuyu_dibi"].update(
            {
                "siginma_tipi": "Yatarak",
                "regulator_kasnak_capi": 240,
                "regulator_halat_capi": 6,
                #  tek tamponda tamponlar arası boş ( 4 Eki )
                "kabin_tampon_arasi": None,
                "agirlik_tampon_arasi": None,
            }
        )
        g["kabin_ustu"]["siginma_tipi"] = "Çömelme"
        #  Makine dairesizde kirişlerin oturduğu yer ( "Makine yükünün yolu" — 14 Eki )
        g["makine"]["kiris"] = "ray"
        #  Makine dairesizde gövdenin kasnağa göre yanı ( 7 Ara )
        g["makine"]["govde_yonu"] = "Otomatik"
        if md:
            g["makine"].update(tip="Dişli", yeri="Makine dairesi", yan_yatak=140)
        else:
            del g["makine_dairesi"]
        return g

    def test_kopru_elle_kurulan_girdiyi_verir(self):
        for md in (False, True):
            ((g, hata),) = _kur(_veri(md))[0]
            self.assertEqual(hata, [])
            beklenen = self._elle(md)
            for g_ in (g, beklenen):
                g_["kuyu_dibi"].pop("kuvvetler", None)
                g_["makine"].pop("saptirma_kasnak_capi", None)
                #  Hesabın hükmü ( cizim/hesap_isareti.py ) — elle kurulan girdi hesapsız
                g_["proje"].pop("hesap_uygun_degil", None)
                #  Avan kipi ( cizim/avan_kipi.py ) — elle kurulan girdi kipsiz
                g_["proje"].pop("avan", None)
                g_["proje"].pop("avan_motor_gucu", None)
                g_["proje"].pop("avan_kisi", None)
            #  Hesabın Sabitler sekmesindeki kabin ölçüleri:  örnek referans
            #  projenin kabiniyle ( elle kurulan girdi de onu taşır )
            self.assertEqual(g.pop("_cizim_sabitleri"), beklenen.pop("_cizim_sabitleri"))
            #  Yalnız veri tablosunun yazdıkları ( kopru._veri — 13 Eki ):  girdiden
            veri = g.pop("veri")
            self.assertEqual(veri["yuk"], float(_veri(md)["asansorler"][0]["beyan_yuku"]))
            self.assertEqual(json.loads(json.dumps(g)), json.loads(json.dumps(beklenen)))

    def test_kuvvetler_hesabin_sonucundan(self):
        ((g, _h),) = _kur(_veri())[0]
        s = _kur(_veri())[1]
        k = g["kuyu_dibi"]["kuvvetler"]
        oz = s["asansorler"][0]["ozet"]
        for ad in ("FKR", "FAR", "Fkt", "Fat"):
            self.assertEqual(k[ad], oz[ad])
        self.assertEqual(
            set(k), {"FKR", "FAR", "Fkt", "Fat", "Fx_kabin", "Fy_kabin", "Fx_agirlik", "Fy_agirlik"}
        )

    def test_askinin_x_kacikligi_cizimden(self):
        #  Referans proje:  kasnaklar ağırlık ekseninin 200 önünde, ağırlık ekseni
        #  ray ekseninin 50 önünde → askı ray ekseninin 250 önünde.  Türetme
        #  hesap motorunun tamamla'sında:  hesap ve çizim aynı sayıyı görür.
        self.assertEqual(_tam(_veri())["aski_kaciklik_x"], -250.0)
        s = _kur(_veri())[1]
        self.assertEqual(s["asansorler"][0]["girdi"]["aski_kaciklik_x"], -250.0)
        #  Girilmişse girilen kullanılır;  anahtar hiç yoksa da çizimden
        self.assertEqual(_tam(_veri(aski_kaciklik_x=-100))["aski_kaciklik_x"], -100)
        v = _veri()
        del v["asansorler"][0]["aski_kaciklik_x"]
        self.assertEqual(_tam(v)["aski_kaciklik_x"], -250.0)
        #  1:1 askıda halatlar kabin şasesinin üst kirişinin ortasında biter:  kiriş
        #  ray ekseni üstünde, 0.  Arkadaki ağırlıkla 2:1 ( kabin üstü, çapraz ):
        #  askı kabin merkezinde — xs kabinin ( pano dahil ) derinlik ortası ile
        #  ray ekseni arası.
        self.assertEqual(_tam(_veri(aski_orani=1))["aski_kaciklik_x"], 0.0)
        a = _tam(_veri(agirlik_yeri="Arka", aski_duzeni="Kabin üstü"))
        g, _h = kopru.cizim_girdisi(a)
        S = sabitler.sabitler(g.get("_cizim_sabitleri"))
        kb = g["kabin"]
        self.assertAlmostEqual(
            a["aski_kaciklik_x"],
            kb["on_pay"] + (kb["derinlik"] + S["kabin_pano_arka"]) / 2.0 - g["kabin_ray"]["kapi_arasi"],
        )


class CizimdenTuretilen(unittest.TestCase):
    def test_kasnaklar_ve_kaide_bosken_cizimden(self):
        v = _veri(saptirma_kasnak_capi=None, saptirma_kasnak_min_capi=None, kabin_tampon_baba=None)
        a = _tam(v)
        #  ( 240 + 240 + 400 ) / 3;  en küçüğü 240;  1.500 − 618 − 96 − 480
        self.assertEqual(a["saptirma_kasnak_capi"], 293.3)
        self.assertEqual(a["saptirma_kasnak_min_capi"], 240)
        self.assertEqual(a["kabin_tampon_baba"], 306)
        ((g, hata),) = _kur(v)[0]
        self.assertEqual(hata, [])

    def test_d2_ds_formdan_okunmaz(self):
        #  Saptırma kasnaklarının çapları formda sorulmaz ( tasarım şeması:
        #  kaynağı çizim ):  eski bir proje dosyasında yazılı olsa da okunmaz,
        #  değer çizilen kasnaklardan gelir ve çizim durmaz.
        v = _veri(saptirma_kasnak_capi=294, saptirma_kasnak_min_capi=200)
        self.assertEqual((_tam(v)["saptirma_kasnak_capi"], _tam(v)["saptirma_kasnak_min_capi"]), (293.3, 240))
        ((g, hata),) = _kur(v)[0]
        self.assertEqual(hata, [])

    def test_mrl_halat_sapmasinda_ofis_kabulu_180(self):
        """2 Ara ( kullanıcı:  "makine dairesiz düzende 180 giriyoruz hep" ):  ağırlık tarafındaki
        iniş eğikse ( HALAT SAPMASI ) çizimin tek açısı yok ( sarim_acisi None ).  α boşsa 180°
        ve kaynağı KURAL ( ofis kabulü );  çizimle uyuşmazlık sayılmaz, tahrik bölümü HESAP
        EKSİK kalmaz.  Girilen açı olduğu gibi kalır.  5 Ara'dan beri eğik iniş:  geniş kuyuda
        ağırlığın yeri ELLE girilmiş ( duvara yaslı, kuralın 127,5'i — kabin üstü askı yandaki
        ağırlıkla reddedilir );  yeri boşsa ağırlık halatın altına kayar, açı çizimden 180°."""
        with open(os.path.join(KOK, "on-yuz", "src", "lib", "taslaklar.json"), encoding="utf-8") as f:
            t = next(x for x in json.load(f) if x["kimlik"] == "630")

        def taslak(**ek):
            return {
                "asansorler": [dict(t["asansor"], **ek)],
                "proje_geneli": dict(t["proje_geneli"]),
                "sabitler": {},
            }

        v = taslak(kuyu_genisligi="2450", agirlik_ray_duvar="127.5")
        A = _tam(v)
        A["sarilma_acisi"] = None
        d = kopru.cizimden(A)
        self.assertEqual(d["sarilma_acisi"], kopru.MRL_SARIM_KABULU)
        self.assertEqual(d[kopru.KABUL_ISARETI], {"sarilma_acisi": kopru.MRL_SARIM_KABUL_METNI})
        h = uygulama_hesabi.hesapla_coklu(*uygulama_istegi.asansor_girdileri(copy.deepcopy(v)))
        adim = next(
            x for b in h["asansorler"][0]["bolumler"] for x in b.get("adimlar", []) if x.get("sembol") == "α"
        )
        self.assertEqual((adim["deger"], adim["kaynak"]), (180.0, "KURAL  ·  " + kopru.MRL_SARIM_KABUL_METNI))
        #  Kabin altı askıda iki iniş düşey:  ölçülen 180° ( işaretsiz kalır ) — taslağın kuyusunda
        #  da, ağırlığın yeri boşken geniş kuyuda da ( ağırlık halatın altına kayar )
        for ek in ({"aski_duzeni": "Kabin altı"}, {"kuyu_genisligi": "2450"}):
            with self.subTest(**ek):
                A2 = _tam(taslak(**ek))
                A2["sarilma_acisi"] = None
                d2 = kopru.cizimden(A2)
                self.assertEqual(d2.get("sarilma_acisi"), 180.0)
                self.assertNotIn(kopru.KABUL_ISARETI, d2)

    def test_motora_dogrudan_verilen_d2(self):
        #  Formu atlayan çağrıda ( motor doğrudan ) D2 çizimin en küçük kasnağından
        #  da küçükse Ds türetilmez:  hesap Ds'yi "D2'den büyük" diye reddetmesin.
        A = _tam(_veri())
        A.update(saptirma_kasnak_capi=200, saptirma_kasnak_min_capi=None)
        self.assertNotIn("saptirma_kasnak_min_capi", kopru.cizimden(A))

    def test_bos_alan_iletisi_formun_adiyla(self):
        #  Boş bırakılan alan "( None )" ya da çizim modülünün iç adıyla
        #  ( agirlik.yeri ) değil, formdaki adıyla söylenir.
        for k, beklenen in (
            ("kabin_genisligi", "Kabin genişliği:  girilmemiş."),
            ("agirlik_yeri", "Karşı ağırlık yeri:  seçilmemiş"),
            ("halat_adedi", "Askı halatı adedi:  girilmemiş."),
            ("yan_yatak", "F  ( yan yatak"),
        ):
            ((g, hata),) = _kur(_veri(**{k: None}))[0]
            self.assertTrue(any(h.startswith(beklenen) for h in hata), (k, hata))
            self.assertFalse(any("None" in h for h in hata), (k, hata))

    def test_varsayilan_formda_turetilenler_bos_acilir(self):
        v = uygulama_uclari.uygulama_alanlari()
        alan = {f["anahtar"]: f for gr in v["gruplar"] for f in gr["alanlar"]}
        self.assertEqual(sorted(v["cizimden"]), sorted(kopru.CIZIMDEN))
        #  Kasnak çapları ve kaide formda sorulmaz;  askı kaçıklığı ve sarılma
        #  açısı sorulur ( boşsa çizimden )
        self.assertEqual(
            sorted(set(kopru.CIZIMDEN) - set(alan)),
            ["kabin_tampon_baba", "saptirma_kasnak_capi", "saptirma_kasnak_min_capi"],
        )
        for a in set(kopru.CIZIMDEN) & set(alan) - set(kopru.KURTARMA_ALANLARI):
            self.assertIsNone(alan[a]["varsayilan"], a)
            self.assertIn("boşsa çizimden", alan[a]["etiket"])
            self.assertEqual(alan[a]["etiket"].count("boşsa"), 1, alan[a]["etiket"])
        #  Yerleşim kurtarmasının alanları ( 23 Kas ) varsayılanlıdır:  boşsa 0 ( kabin /
        #  kapı ortada ), yalnız yerleşim çakışınca çizimden — kural ⓘ metninde
        for a in kopru.KURTARMA_ALANLARI:
            self.assertEqual(alan[a]["varsayilan"], 0, a)
            self.assertIn("çizimden", alan[a]["bilgi"], a)
        #  Çizim alanlarının hepsi formda, makine dairesininkiler proje geneli
        for a in kopru.ALAN:
            self.assertIn(a, alan)
        for a in kopru.PROJE_GENELI:
            self.assertIn(a, v["proje_geneli"])
        self.assertTrue(set(kopru.YALNIZ_DAIRELI) <= set(v["yerlesime_gore_gizli"]["mrl"]))
        self.assertTrue(set(kopru.YALNIZ_MRL) <= set(v["yerlesime_gore_gizli"]["daireli"]))


class Tutarlilik(unittest.TestCase):
    """Aynı fiziksel büyüklük hesapta ve çizimde ayrı modelleniyorsa ikisi eşit
    olmalı;  uyuşmazsa çizim durur ve doğru değeri söyler."""

    def _hata(self, **ek):
        ((g, hata),) = _kur(_veri(**ek))[0]
        return hata

    def test_sarilma_acisi(self):
        hata = self._hata(sarilma_acisi=170)
        self.assertTrue(any("α = 180°" in h and "170°" in h and "boş bırakın" in h for h in hata), hata)
        #  Boşsa çizimden:  halat geometrisi ( iki iniş düşey → 180° );  tahrik
        #  kontrolleri hesaplanır, çizim kurulur.
        v = _veri(sarilma_acisi=None)
        self.assertEqual(_tam(v)["sarilma_acisi"], 180.0)
        ((g, hata),), s, _a = _kur(v)
        self.assertEqual(hata, [])
        self.assertFalse(any("α" in x for x in s["asansorler"][0]["ozet"].get("eksik_hesap") or []))

    def test_egik_iniste_alfa_turetilmez(self):
        #  Makine dairesizde ağırlık tarafındaki iniş kasnağın düzleminde eğikse
        #  ( HALAT SAPMASI ) açı ağırlığın konumuyla değişir:  çizim tek bir sayı
        #  söylemez ( eskiden "180° girin" diyordu ), girilen açıya itiraz etmez.
        #  Boşsa hesap ofis kabulü 180°'yi alır ( 2 Ara — kullanıcı:  "makine dairesiz
        #  düzende 180 giriyoruz hep" );  çizimden ölçülmüş sayılmaz.
        from cizim import kuyu_ustu

        #  Eğik iniş ( 5 Ara ):  kuyu 200 geniş, ağırlığın yeri elle kuralın 130'unda ( duvara
        #  yaslı ) — boşken ağırlık halatın altına kayardı ( kopru._yan_agirligi_halatin_altina )
        ek = dict(kuyu_genisligi=2300, agirlik_ray_duvar=130)
        ((g, hata),) = _kur(_veri(**ek))[0]
        self.assertEqual(hata, [])
        self.assertGreater(abs(kuyu_ustu.yerlesim(g)["sapma"][0]), 0.5)
        self.assertIsNone(kopru.sarim_acisi(g))
        self.assertEqual(_tam(_veri(sarilma_acisi=None, **ek))["sarilma_acisi"], kopru.MRL_SARIM_KABULU)
        self.assertFalse(any("α =" in h for h in self._hata(sarilma_acisi=176, **ek)))

    def test_cift_sarim_cizilmez_alfa_turetilmez(self):
        #  Çizim tek sarım çizer:  çift sarımda α çizimden bulunamaz ( sayı
        #  uydurulmaz ) ve çizim bunu söyler — eskiden "hesaba 180° girin"
        #  diyordu, hesap da çift sarımda 180°'yi reddediyordu.
        cs = "Yarım Daire Kanal (Çift Sarım)"
        v = _veri(kanal_sekli=cs, sarilma_acisi=None)
        self.assertIsNone(_tam(v)["sarilma_acisi"])
        for alfa in (None, 330):
            hata = self._hata(kanal_sekli=cs, sarilma_acisi=alfa)
            self.assertTrue(any("Çift sarımlı kanal" in h for h in hata), hata)
            self.assertFalse(any("girin" in h and "180" in h for h in hata), hata)

    def test_saptirma_kasnaklari(self):
        #  Formdan gelmez;  motora doğrudan verilmişse çizimle karşılaştırılır.
        self.assertEqual(self._hata(saptirma_kasnak_capi=240, saptirma_kasnak_min_capi=200), [])
        ((g, _h),) = _kur(_veri())[0]
        A = _tam(_veri())
        self.assertTrue(
            any("ortalaması 293,3" in h for h in kopru.tutarlilik(g, dict(A, saptirma_kasnak_capi=240)))
        )
        self.assertTrue(
            any(
                "en küçük kasnak 240" in h for h in kopru.tutarlilik(g, dict(A, saptirma_kasnak_min_capi=200))
            )
        )

    def test_makine_kirisi(self):
        #  Kirişin açıklığı girdi değildir ( çizimden:  raylara oturan kirişte DBGW ):
        #  formdan gelmez, eski projede yazılı olsa da okunmaz.
        self.assertEqual(self._hata(yan_yatak_boyu=900), [])
        #  Yandaki ağırlıkta bina yapısına ( duvardan duvara ) oturan kiriş de
        #  çizilir ( 14 Eki;  karar 3'te çizim duruyordu ).
        self.assertEqual(self._hata(makine_raya_biniyor="Bina yapısına"), [])

    def test_kuyu_dibi_zinciri(self):
        #  Kaide formdan gelmez ( zincirden );  motora doğrudan verilmişse zincir denetlenir.
        self.assertEqual(self._hata(kabin_tampon_baba=400), [])
        _g, hata = kopru.cizim_girdisi(dict(_tam(_veri()), kabin_tampon_baba=400))
        self.assertTrue(any("zinciri kapanmıyor" in h and "306" in h for h in hata), hata)

    def test_cizilemeyen_kaciklik_soylenir(self):
        #  yc · ys formda sorulmaz ( çizim kabini iki rayın, askıyı kabinin
        #  ortasına koyar );  eski dosyada yazılı olsa da okunmaz.  Motora
        #  doğrudan verilmişse çizim söyler.
        self.assertEqual(self._hata(kabin_kaciklik=40, aski_kaciklik_y=40), [])
        A = _tam(_veri())
        self.assertTrue(any("( yc )" in h for h in kopru.cizim_girdisi(dict(A, kabin_kaciklik=40))[1]))
        self.assertTrue(any("( ys )" in h for h in kopru.cizim_girdisi(dict(A, aski_kaciklik_y=40))[1]))

    def test_regulator_halat_cizgisinin_obur_yaninda(self):
        #  Halat çizgisi ray ekseninin arkasındaysa regülatör öne geçer
        A = _tam(_veri(aski_kaciklik_x=120, regulator_kaciklik=None))
        g, hata = kopru.cizim_girdisi(A)
        self.assertEqual(hata, [])
        self.assertEqual(g["kuyu_dibi"]["regulator_kaciklik"], -280.0)
        A = _tam(_veri(regulator_kaciklik=None))
        self.assertEqual(kopru.cizim_girdisi(A)[0]["kuyu_dibi"]["regulator_kaciklik"], 280.0)

    def test_regulator_karsida_sigmazsa_obur_yanda(self):
        """ "Karşı ağırlığın karşısı" tercihtir:  yandaki ağırlıkta da gergi karşıda
        sığmıyorsa öbür kabin rayına geçer ( 28 Eki:  küçük kuyuda karşıdaki gergi
        ağırlığı kuyudan taşırıyordu, öbür yanda sığdığı hâlde ret ).  Yan
        seçilmişse yerinde kalır, çizim sorunu söyler."""
        from cizim import kuyu_dibi
        from testler.altin_cizim import _standart

        for yer, obur in (("Sağ", "Sol"), ("Sol", "Sağ")):
            with self.subTest(yer=yer):
                A = _tam(_standart(320, yer))
                g = kopru.cizim_girdisi(A)[0]
                self.assertEqual(g["kuyu_dibi"]["regulator_yan"], yer)
                self.assertEqual([h for h in kuyu_dibi.yerlesim(g)["hata"] if "egülatör" in h], [])
                v = _standart(320, yer)
                v["asansorler"][0]["regulator_yani"] = obur
                g = kopru.cizim_girdisi(_tam(v))[0]
                self.assertEqual(g["kuyu_dibi"]["regulator_yan"], obur)
                self.assertTrue([h for h in kuyu_dibi.yerlesim(g)["hata"] if "egülatör" in h])


class Bolum11CizimdenOlculur(unittest.TestCase):
    """Hesabın bölüm 11'i ( sığınma alanları ve açıklıklar ) açıklıkları kuyunun
    çiziminden okur:  paftadaki tablo ile kesitteki ölçü aynı sayıdır."""

    def test_hesabin_acikliklari_cizimin_olculeri(self):
        from cizim import dusey

        for md in (False, True):
            ((g, hata),), s, _a = _kur(_veri(md))
            self.assertEqual(hata, [])
            ara = s["asansorler"][0]["ara"]
            Y = dusey.yerlesim(g)
            for ad, anahtar in (
                ("siginma", "kabin_ustu_tavan"),
                ("paten", "paten_tavan"),
                ("ray", "ust_paten_ray"),
                ("agirlik_ray", "agirlik_paten_ray"),
            ):
                self.assertAlmostEqual(ara[f"siginma.{anahtar}"], Y["ust_aciklik"][ad][0], places=6)
            for ad, anahtar in (
                ("siginma", "dip_siginma"),
                ("en_alt", "kuyu_tabani_kabin"),
                ("etek", "etek"),
                ("sase", "ray_kabin_alt"),
            ):
                self.assertAlmostEqual(ara[f"siginma.{anahtar}"], Y["dip_aciklik"][ad][0], places=6)
            self.assertAlmostEqual(ara["siginma.revizyon_tavan"], Y["ust_aciklik"]["revizyon"][0], places=6)
            if "regulator" in Y["dip_aciklik"]:
                self.assertAlmostEqual(
                    ara["siginma.regulator_kabin"], Y["dip_aciklik"]["regulator"][0], places=6
                )

    def test_revizyon_kutusu_cizimde_de_denetlenir(self):
        #  0,50 m ( m.5.2.5.7.2 a ) eskiden yalnız hesapta denetleniyordu:  bölüm
        #  11 "uygun değil" derken çizim aynı kuyuyu sorunsuz çiziyordu ( 21 Eki )
        v = _veri()
        v["sabitler"]["revizyon_payi"] = 2500
        ((g, hata),), s, _a = _kur(v)
        self.assertIsNone(g)
        self.assertEqual(len(hata), 1, hata)
        self.assertTrue(hata[0].startswith("Revizyon kutusu – tavan parçası:"), hata)
        ara = s["asansorler"][0]["ara"]
        self.assertAlmostEqual(ara["siginma.revizyon_tavan"] - 500, hata[0].fark, places=6)

    def test_sabitler_sekmesindeki_kabin_olcusu_ikisine_birden_girer(self):
        #  Şase altı 480 → 500:  kaide çizimden 20 kısalır, kuyu dibi açıklıkları
        #  hesapta ve çizimde aynı kadar değişir
        v = _veri(kabin_tampon_baba=None)
        v["sabitler"]["sase_alt_derinlik"] = 500
        ((g, hata),), s, _a = _kur(v)
        self.assertEqual(hata, [])
        self.assertEqual(g["_cizim_sabitleri"]["sase_alt_derinlik"], 500.0)
        self.assertEqual(s["asansorler"][0]["girdi"]["kabin_tampon_baba"], 286)
        ((g0, _h),), s0, _a = _kur(_veri())
        a0, a1 = s0["asansorler"][0]["ara"], s["asansorler"][0]["ara"]
        self.assertAlmostEqual(a1["siginma.ray_kabin_alt"], a0["siginma.ray_kabin_alt"] - 20, places=6)

    def test_turetilen_deger_girdiyi_izler(self):
        #  Varsayılanlar türetilen değeri TAŞIMAZ:  kuyu dibi değişince kaide de değişir
        from motor.uygulama import mukavemet

        #  ( yerleşim kurtarmasının çizim alanları varsayılanlarda hiç yoktur — yokken de boş )
        for k in kopru.CIZIMDEN:
            self.assertIsNone(uygulama_girdisi.varsayilanlar().get(k), k)
        a = mukavemet.hesapla({"kuyu_dibi": 1700})["girdi"]["kabin_tampon_baba"]
        b = mukavemet.hesapla({"kuyu_dibi": 1800})["girdi"]["kabin_tampon_baba"]
        self.assertEqual(b - a, 100)

    def test_cizilemeyen_duzende_hesap_eksik_der(self):
        #  Makine dairesiz 1:1 ve arkadaki ağırlıkla KABİN ALTI 2:1 çizilmez
        #  ( gerçek projelerde yok;  arkadakinde kasnaklar kabin üstünde,
        #  çapraz ):  bölüm 11 HESAP EKSİK der, sebebini yazar
        for ek, metin in (
            ({"aski_orani": 1}, "1:1 askı çizilmez"),
            #  Kuyu ağırlığa yer açacak kadar derin ( 1.850'de kabin
            #  ile ağırlık arasında açıklık kalmıyor:  geometri
            #  kurulamaz, hesap durur — 4 Eki )
            (
                {"agirlik_yeri": "Arka", "aski_duzeni": "Kabin altı", "kuyu_derinligi": 2550},
                "kabin üstünde çizilir",
            ),
        ):
            ((g, hata),), s, _a = _kur(_veri(**ek))
            b = next(b for b in s["asansorler"][0]["bolumler"] if b["kimlik"] == "siginma_alanlari")
            self.assertTrue(b["eksik_hesap"].startswith("HESAP EKSİK — kuyunun çizimi kurulamadı"), ek)
            self.assertIn(metin, b["eksik_hesap"])


class YeniDuzenler(unittest.TestCase):
    """Kabin üstü 2:1, makine dairesinde 1:1 ( ağırlık yanda ve arkada ).  Örnek
    projenin kendi asansörü, askı düzeni değişerek;  α, D2, Ds boş — çizimden
    gelir ve hesaba o girer."""

    def _kur(self, md, **ek):
        return self._kur_istek(_veri(md, **ek))

    def _kur_istek(self, v):
        for k in (
            "saptirma_kasnak_capi",
            "saptirma_kasnak_min_capi",
            "kabin_kasnak_arasi",
            "regulator_kaciklik",
            "sarilma_acisi",
        ):
            v["asansorler"][0][k] = None
        ((g, hata),), s, _a = _kur(v)
        if g is not None:
            #  hesabın α'sı çizimdeki sarım açısıdır;  makine dairesizde iniş eğikse ( çizimin
            #  tek açısı yok ) ofis kabulü 180° ( 2 Ara )
            beklenen = kopru.sarim_acisi(g)
            beklenen = kopru.MRL_SARIM_KABULU if beklenen is None and kopru.halat_sapmali(g) else beklenen
            self.assertAlmostEqual(_tam(v)["sarilma_acisi"], beklenen, delta=0.05)
        return g, hata, s

    def _bolum11(self, s):
        return next(b for b in s["asansorler"][0]["bolumler"] if b["kimlik"] == "siginma_alanlari")

    def test_kabin_ustu_kasnaklari_kirisin_onunde(self):
        #  Örnek projede askı noktası çizimden ray ekseninin 250 önünde ( xs ):
        #  kabin üstü askıda kasnaklar ve aralarındaki halat ( tavanın ~400
        #  üstünde ) şasenin üst kirişinin önünden ayrı bir bant olarak geçer;
        #  operatörle bant arası 461 < 500:  çömelme alanına yer yok ( 10 Eki'ye
        #  dek halat ve kabin üstü askıda kiriş engel sayılmıyordu ).
        g, hata, s = self._kur(False, aski_duzeni="Kabin üstü")
        self.assertIsNone(g)
        self.assertTrue(any("sığınma alanına" in h and "aralarındaki halat" in h for h in hata), hata)

    def test_kabin_ustu_2_1(self):
        #  Yandaki ağırlıkla kabin üstü askı makine dairesinde ( 5 Ara — makine dairesizde
        #  reddedilir;  örneğin makine dairelisinde makine halat bağlantılarına biner ):
        #  altının "800 Sağ kabin üstü MD" düzeni
        g, hata, s = self._kur_istek(
            test_yerlesim_saglamligi.standart_istek(
                800, False, "Sağ", aski_duzeni="Kabin üstü", son_kat_yuksekligi=5000
            )
        )
        self.assertEqual(hata, [])
        from cizim import dusey

        Y = dusey.yerlesim(g)
        #  Kasnaklar şasenin üst kirişinin üstünde:  alt uçları 30 mm yukarıda
        kt = parca_kotlari.kabin_kotlari(g["dusey"], Y["S"], 0.0, g["aski"])
        self.assertAlmostEqual(kt["kasnak_merkez"] - g["aski"]["kasnak_capi"] / 2.0, kt["sase_ust"] + 30.0)
        self.assertIn("kasnak", Y["ust_aciklik"])
        self.assertEqual(Y["kasnaklar"], [])  # kuyu dibinde kabin kasnağı yok
        b = self._bolum11(s)
        self.assertIn("siginma.kasnak_tavan", s["asansorler"][0]["ara"])
        self.assertIsNone(b.get("eksik_hesap"))

    def test_makine_dairesinde_1_1_agirlik_yanda(self):
        g, hata, s = self._kur(True, aski_orani=1)
        self.assertEqual(hata, [])
        from cizim import makine_dairesi

        Y = makine_dairesi.yerlesim(g)
        #  Kabin halatı kabin ekseninde, ağırlık halatı ağırlık ekseninde;  aralık
        #  tahrik kasnağından büyük:  saptırma kasnağı çizilir, D2 · Ds ondan gelir
        ((hx, hy),) = Y["M"]["halatlar"]
        self.assertAlmostEqual(hx, g["kuyu"]["genislik"] / 2.0 + g["kabin"]["kaciklik_y"])
        self.assertAlmostEqual(hy, g["kabin_ray"]["kapi_arasi"])
        self.assertTrue(Y["saptirma"])
        gi = s["asansorler"][0]["girdi"]
        self.assertEqual(gi["saptirma_kasnak_capi"], Y["saptirma"]["D"])
        self.assertEqual(gi["aski_kaciklik_x"], 0.0)
        self.assertIsNone(Y["M"]["kabin_baglanti"])  # tepede bağlantı yok
        self.assertEqual([a for a, _ in Y["delikler"]], ["KABİN", "AĞIRLIK", "REGÜLATÖR", "REGÜLATÖR"])
        self.assertIn("siginma.baglanti_tavan", s["asansorler"][0]["ara"])

    def test_makine_dairesinde_1_1_agirlik_arkada(self):
        #  Ofisin 12744-3'ü gibi:  kuyu arkadaki ağırlığa göre derin, kabin ortada,
        #  kaide makineyle saptırmayı taşıyacak boyda
        g, hata, s = self._kur(
            True, aski_orani=1, agirlik_yeri="Arka", kuyu_derinligi=2250, kabin_yana_kaciklik=0
        )
        self.assertEqual(hata, [])
        from cizim import makine_dairesi, kuyu_kesiti

        Y = makine_dairesi.yerlesim(g)
        d = Y["duzlem"]
        self.assertEqual((d.yon, d.eksen), ("y", "x"))  # halat düzlemi derinlik boyunca
        kasnak = next(p for p in Y["M"]["makine"] if p["parca"] == "kasnak")
        self.assertEqual(kasnak["eksen"], "x")
        ks = Y["M"]["kasnak"]
        self.assertAlmostEqual(ks[3] - ks[1], g["makine"]["tahrik_kasnak_capi"])
        #  A-A kesiti halat düzleminin içinden geçer:  halatlar orada çizilir
        e = kuyu_kesiti.yan_kesit(g)
        self.assertTrue([el for el in e if el.get("ad") == "aski_halati"])
        self.assertTrue([el for el in e if el.get("ad") == "sarim_acisi"])
        self.assertIsNone(self._bolum11(s).get("eksik_hesap"))

    def test_makine_dairesinde_1_1_arka_agirlik_kabine_gore_konur(self):
        """15 Kas:  ağırlık rayı – duvar boşsa arkadaki ağırlık duvara değil kabine
        göre konur ( girdi.KABIN_AGIRLIK_ARALIGI ) — sarım açısı kuyu derinliğinden
        bağımsız kalır.  5 Ara:  açı orada 150°'nin altındaysa ağırlık 5 mm'lik
        ızgarada kabine yaklaşır, açının tuttuğu ilk yerde durur ( örnek ø 240:
        130'da 149,9°, 125'te 150,2° ).  Girilen ölçüye dokunulmaz;  sığ kuyuda
        ( aralık zaten küçük ) ağırlık eski kuraldan duvara yakın olmaz."""

        def olc(**ek):
            g, hata, _ = self._kur(True, aski_orani=1, agirlik_yeri="Arka", kabin_yana_kaciklik=0, **ek)
            self.assertEqual(hata, [])
            K = girdi.kabin_ve_agirlik_kutulari(g, sabitler.sabitler(g.get("_cizim_sabitleri")))
            return K["agirlik"][1] - K["kabin"][3], g["agirlik"]["ray_duvar"], kopru.sarim_acisi(g)

        adim = kopru.ARKA_AGIRLIK_ADIMI
        a1, rd1, alfa1 = olc(kuyu_derinligi=2250)
        a2, rd2, alfa2 = olc(kuyu_derinligi=2450)
        #  Gerektiği kadar:  açı tutar;  bir adım geride ( girilen ölçüyle ) tutmaz
        self.assertLess(a1, girdi.KABIN_AGIRLIK_ARALIGI)
        self.assertAlmostEqual(a1, round(a1 / adim) * adim, places=1)
        self.assertGreaterEqual(alfa1, kopru.SARIM_ACISI_EN_AZ)
        _a, _rd, alfa_geri = olc(kuyu_derinligi=2250, agirlik_ray_duvar=rd1 - adim)
        self.assertLess(alfa_geri, kopru.SARIM_ACISI_EN_AZ)
        self.assertAlmostEqual(a2, a1, places=1)
        self.assertAlmostEqual(rd2 - rd1, 200.0, places=1)  # kuyu derinleşir, ağırlık kabinle kalır
        self.assertAlmostEqual(alfa1, alfa2, places=1)
        #  Girilen ölçü aynen ( ağırlık duvarda, kabinden uzak )
        a3, rd3, alfa3 = olc(kuyu_derinligi=2450, agirlik_ray_duvar=rd1 - 50)
        self.assertEqual(rd3, rd1 - 50)
        self.assertGreater(a3, girdi.KABIN_AGIRLIK_ARALIGI)
        self.assertLess(alfa3, alfa2)

    def test_tahrik_kasnagi_kuyu_arasindan_kucukse_saptirma_gerekmez(self):
        #  Yan ağırlıkta aralık kasnaktan küçükse saptırma kasnağıyla çözülmez
        g, hata, s = self._kur(True, aski_orani=1, tahrik_kasnak_capi=1400)
        self.assertTrue(any("saptırma" in h for h in hata), hata)


def _taslak(kimlik, **ek):
    """Taslak proje ( on-yuz/src/lib/taslaklar.json ), alanları değişerek."""
    t = next(t for t in TASLAKLAR if t["kimlik"] == kimlik)
    return {
        "asansorler": [{**t["asansor"], **ek}],
        "proje_geneli": dict(t["proje_geneli"]),
        "sabitler": {},
        "asansor": 0,
    }


class ArkaMakineDairesi(unittest.TestCase):
    """MAKİNE DAİRELİ 1:1, AĞIRLIK ARKADA ( 5 Ara, kullanıcı ) — büyüyen kuyu küçükte
    kurulan düzeni bozmaz ( "fazla yer zarar vermez" ).  Taslakların kendisiyle:
      · tahrik:  kabine 130 mm'deki ağırlıkla 800-md'de α 146,7°, tahrik yeteneği
        147,95° ister — ağırlık açının 150°'yi tuttuğu ilk yere yaklaşır
        ( kopru._arka_agirligi_aciya_gore_yaklastir );
      · makine kirişi:  motor kuyunun ortasına göre yönlenip saptırmalı 1:1'de kaide
        uzun eksende halatlara ortalanınca hesabın L'si derinlikle sıçrıyordu
        ( 1.852,5 → 2.115 → 1.482,5;  800-md 2.050 – 2.100'de UYGUN DEĞİL ) — motor
        ağırlık tarafında, kaidesiyle tabliyeye sığıyorsa ( kuyu_ustu._arka_motor_yonu ),
        kaide uzun eksende ortalanmaz ( makine_dairesi._KaideAramasi )."""

    def _hesap(self, kimlik, **ek):
        ((g, hata),), s, _a = _kur(_taslak(kimlik, **ek))
        self.assertEqual(hata, [], (kimlik, ek))
        A = s["asansorler"][0]
        K = girdi.kabin_ve_agirlik_kutulari(g, sabitler.sabitler(g.get("_cizim_sabitleri")))
        return (
            g,
            {b["kimlik"]: b["sonuc"] for b in A["bolumler"]},
            A["girdi"],
            K["agirlik"][1] - K["kabin"][3],
        )

    def test_aci_alt_siniri_hesabinki(self):
        self.assertEqual(kopru.SARIM_ACISI_EN_AZ, mukavemet_girdi.ALFA_EN_AZ)

    def test_agirlik_tahrik_icin_kabine_yaklasir(self):
        for D in (2000, 2050, 2250, 2450):
            with self.subTest(D=D):
                g, b, _gi, aralik = self._hesap("800-md", agirlik_yeri="Arka", kuyu_derinligi=str(D))
                self.assertAlmostEqual(aralik, 55.0, places=1)
                self.assertGreaterEqual(kopru.sarim_acisi(g), kopru.SARIM_ACISI_EN_AZ)
                self.assertTrue(b["tahrik_yetenegi"]["uygun"], b["tahrik_yetenegi"]["metin"])

    def test_aci_tutmuyorsa_kabinle_50_mm(self):
        #  Ofisin 1022 kasnağı ( ø 480 ):  150° hiçbir yerde tutmaz;  ağırlık en yakın
        #  yere ( m.5.2.5.5.1 h ) gelir, 149,3° ile tahrik uygun ( 130'da değildi )
        g, b, _gi, aralik = self._hesap(
            "800-md", agirlik_yeri="Arka", kuyu_derinligi="2250", tahrik_kasnak_capi="480"
        )
        self.assertAlmostEqual(aralik, girdi.KABIN_AGIRLIK_ACIKLIGI, places=1)
        self.assertLess(kopru.sarim_acisi(g), kopru.SARIM_ACISI_EN_AZ)
        self.assertTrue(b["tahrik_yetenegi"]["uygun"], b["tahrik_yetenegi"]["metin"])

    def test_girilen_agirlik_yerine_dokunulmaz(self):
        g, b, _gi, aralik = self._hesap(
            "800-md", agirlik_yeri="Arka", kuyu_derinligi="2250", agirlik_ray_duvar="352,5"
        )
        self.assertEqual(g["agirlik"]["ray_duvar"], 352.5)
        self.assertAlmostEqual(aralik, girdi.KABIN_AGIRLIK_ARALIGI, places=1)
        self.assertFalse(b["tahrik_yetenegi"]["uygun"])

    def test_makine_kirisi_derinlikle_bozulmaz(self):
        for kimlik in ("630-md", "800-md"):
            onceki = None
            for D in (1950, 2000, 2050, 2100, 2150, 2250, 2450):
                with self.subTest(kimlik=kimlik, D=D):
                    g, b, gi, _aralik = self._hesap(kimlik, agirlik_yeri="Arka", kuyu_derinligi=str(D))
                    self.assertTrue(b["makine_konstruksiyonu"]["uygun"], b["makine_konstruksiyonu"]["metin"])
                    #  Motor ağırlık tarafında ( saptırma kasnağının üstünde )
                    M = makine_dairesi.yerlesim(g)["M"]
                    self.assertEqual(M["m_yon"], M["y_"])
                    if onceki is not None:
                        self.assertLessEqual(gi["yan_yatak_boyu"], onceki + 1e-6)
                    onceki = gi["yan_yatak_boyu"]

    def test_motor_kaidesiyle_tabliyeye_sigmazsa_ortaya_doner(self):
        #  6 Ara avan taraması:  1275-md derin kabinde ( 2.100 ) kuyu 2.600'de ağırlık
        #  tarafındaki motor tabliyeden 20 mm taşıyordu — kaide kurulamadı, seçici arkayı
        #  bırakıp ağırlığı yana aldı.  2.620'de motor tabliyeye sığar ( 2.770 ) ama
        #  kaidenin ayak plakası 15 mm taşar;  2.635'te tam sığar.  Sığmıyorsa eski kural:
        #  kuyunun ortasına doğru ( main'deki gibi L 1.805 ).
        ek = {"agirlik_yeri": "Arka", "kabin_yana_kaciklik": "0", "agirlik_derinligi": "110"}
        for D, agirliga in ((2600, False), (2620, False), (2635, True), (2700, True)):
            with self.subTest(D=D):
                g, b, _gi, _aralik = self._hesap("1275-md", kuyu_derinligi=str(D), **ek)
                Y = makine_dairesi.yerlesim(g)
                self.assertEqual(Y["hata"], [])
                self.assertEqual(Y["M"]["m_yon"] == Y["M"]["y_"], agirliga)
                for kimlik in ("makine_konstruksiyonu", "tahrik_yetenegi"):
                    self.assertTrue(b[kimlik]["uygun"], b[kimlik]["metin"])

    def test_yandaki_agirlikta_kaide_genislikle_uzamaz(self):
        #  630-md ( ağırlık sağda ):  kuyu 2.150'de kaide halatlara ortalanıp L 1.732,5
        #  → 1.920 uzuyordu ( UYGUN DEĞİL );  2:1'de kural aynen ( test_cizim )
        boylar = []
        for G in (2100, 2150, 2250, 2450):
            with self.subTest(G=G):
                _g, b, gi, _aralik = self._hesap("630-md", kuyu_genisligi=str(G))
                self.assertTrue(b["makine_konstruksiyonu"]["uygun"], b["makine_konstruksiyonu"]["metin"])
                boylar.append(round(gi["yan_yatak_boyu"], 1))
        self.assertEqual(len(set(boylar)), 1, boylar)


class Uclar(unittest.TestCase):
    def test_onizleme_butun_cizimleri_verir(self):
        for md in (False, True):
            v = _veri(md)
            v["asansor"] = 0
            d = json.loads(cizim_uclari.api_cizimler(v).body)
            self.assertTrue(d["aktif"], d.get("hata"))
            self.assertTrue(d["hesap"])
            ad = [c["ad"] for c in d["cizimler"]]
            self.assertEqual(
                ad[-5:],
                ["delik_plani" if md else "kuyu_ustu", "kasnak_duzeni", "giris", "kapi_kesiti", "veriler"],
            )
            for c in d["cizimler"]:
                self.assertTrue(c["svg"].startswith("<svg"), c["ad"])

    def test_onizleme_hata_listesi(self):
        v = _veri(kuyu_derinligi=1200)
        d = json.loads(cizim_uclari.api_cizimler(v).body)
        self.assertFalse(d["aktif"])
        self.assertTrue(d["hata"])
        #  Aynı hata birçok çizimde tekrarlanır;  bir kez söylenir
        self.assertEqual(len(d["hata"]), len(set(d["hata"])))

    def _paket(self, veri):
        yanit = uygulama_uclari.indir_uygulama_dwg(veri)
        self.assertEqual(yanit.media_type, "application/zip", getattr(yanit, "body", b"")[:300])
        z = zipfile.ZipFile(io.BytesIO(yanit.body))
        ad = next(n for n in z.namelist() if n.endswith(".dxf"))
        return ezdxf.read(io.StringIO(z.read(ad).decode("utf-8", "ignore")))

    def test_paket_cizimleri_hesap_sayfalarinin_sagina_ekler(self):
        d = self._paket(_veri())
        bloklar = {b.name for b in d.blocks if b.name.startswith("CIZIM_")}
        self.assertEqual(
            bloklar,
            {
                "CIZIM_" + a.upper()
                for a in (
                    "kuyu_kesiti_yan",
                    "kuyu_kesiti_on",
                    "kuyu_plani",
                    "kabin_ustu",
                    "kuyu_dibi",
                    "kuyu_ustu",
                    "kasnak_duzeni",
                    "giris",
                    "kapi_kesiti",
                    "veriler",
                    #  elektrik projesi:  alt satırın başında ( cizim/elektrik )
                    "elektrik",
                )
            },
        )

    def test_cok_asansorlu_pakette_her_asansorun_cizimleri(self):
        v = _veri()
        ikinci = dict(v["asansorler"][0], asansor_adi="ASANSÖR 2")
        v["asansorler"].append(ikinci)
        d = self._paket(v)
        bloklar = {b.name for b in d.blocks if b.name.startswith("CIZIM_")}
        self.assertIn("CIZIM_KUYU_PLANI_1", bloklar)
        self.assertIn("CIZIM_KUYU_PLANI_2", bloklar)
        self.assertIn("CIZIM_ELEKTRIK_1", bloklar)
        self.assertIn("CIZIM_ELEKTRIK_2", bloklar)
        #  Şeritte asansörün adı:  hangi kuyunun çizimi olduğu okunur
        yazilar = {
            t.plain_text()
            for b in d.blocks
            if b.name.startswith("CIZIM_KUYU_PLANI_")
            for t in b.query("MTEXT")
        }
        self.assertTrue({"ASANSÖR 1", "ASANSÖR 2"} <= yazilar, yazilar)

    def test_cizimi_kurulamayan_paket_inmez(self):
        #  Kuyusu kabine yetmeyen proje:  hesap da durur ( 4 Eki ), paket inmez,
        #  sebep söylenir
        yanit = uygulama_uclari.indir_uygulama_dwg(_veri(kuyu_derinligi=1200))
        self.assertEqual(yanit.media_type, "application/json")
        d = json.loads(yanit.body)
        self.assertTrue(any("kuyu derinliğinden" in h for h in d["hata"]), d["hata"])
        #  Çok asansörlü projede hangi asansörün kuyusu olduğu yazılır:  hesabın
        #  listesinde adıyla, paketin iletisinde sırasıyla
        v = _veri()
        v["asansorler"].append(dict(v["asansorler"][0], asansor_adi="Servis", kuyu_derinligi=1200))
        asansorler, ortak = uygulama_istegi.asansor_girdileri(v)
        s = uygulama_hesabi.hesapla_coklu(asansorler, ortak)
        self.assertTrue(
            any(h.startswith("Servis:") and "kuyu derinliğinden" in h for h in s["hata"]), s["hata"]
        )
        d = json.loads(uygulama_uclari.indir_uygulama_dwg(v).body)
        self.assertIn("2. asansör — Kabin derinliği", d["hata"])
        #  Hesap kurulup çizim kurulamıyorsa ( çizimin henüz çizemediği düzen )
        #  paket yine inmez
        d = json.loads(uygulama_uclari.indir_uygulama_dwg(_veri(paten_tipi="Makaralı")).body)
        self.assertIn("ÇİZİMLER KURULAMADI", d["hata"])
        self.assertIn("1. asansör", d["hata"])


class KabinKapisiKilidi(unittest.TestCase):
    """TS EN 81-20 m.5.2.5.3.1 c ( 29 Eki ):  mekanik kilitli kabin kapısında
    ( m.5.3.9.2 ) kuyunun iç yüzü ile kabin eşiği arasının 0,15 m sınırı kalkar.
    Seçenek yokken kapısı duvar boşluğundaki büyük kabinler ( 165 mm ) çare
    söylenmeden reddediliyordu."""

    @staticmethod
    def _istek(Q, **ek):
        from testler.test_yerlesim_saglamligi import standart_istek

        return standart_istek(Q, kapi_montaji="Duvar boşluğuna", **ek)

    def _yanit(self, Q, **ek):
        from testler.test_yerlesim_saglamligi import cizim_yaniti

        return cizim_yaniti(self._istek(Q, **ek))

    def test_kilitsiz_ret_careyi_soyler_kilitli_cizilir(self):
        for Q in (2000, 2500):
            with self.subTest(Q=Q):
                for kilit in (None, "Yok"):
                    ek = {} if kilit is None else {"kabin_kapisi_kilidi": kilit}
                    r = self._yanit(Q, **ek)
                    self.assertFalse(r.get("aktif"))
                    h = next(m for m in r["hata"] if m.startswith("Kuyu iç yüzü ile kabin eşiği"))
                    self.assertIn("kuyu içine alın", h)
                    self.assertIn("mekanik kilitli", h)
                self.assertTrue(self._yanit(Q, kabin_kapisi_kilidi="Mekanik kilitli").get("aktif"))

    def test_kilit_esik_arasini_serbest_birakmaz(self):
        #  m.5.3.4.1'in 35 mm'si kilitten bağımsız
        r = self._yanit(2000, kabin_kapisi_kilidi="Mekanik kilitli", esik_arasi=40)
        self.assertFalse(r.get("aktif"))
        self.assertTrue(any("m.5.3.4.1" in m for m in r["hata"]), r["hata"])

    def test_varsayilan_kilitsiz(self):
        a = alanlar.ALAN["kabin_kapisi_kilidi"]
        self.assertEqual(a.varsayilan, "Yok")
        self.assertEqual(tuple(a.secenekler), girdi.KABIN_KAPISI_KILITLERI)
        #  Anahtarı olmayan eski girdi kilitsiz sayılır
        self.assertFalse(girdi.kabin_kapisi_kilitli({"kapi": {"montaj": "Kuyu içine"}}))

    def test_duzeltme_oner_kilidi_de_sunar(self):
        from uclar import care_uclari

        r = care_uclari.coz(self._istek(2000), 0, None)
        c = next(c for c in r["careler"] if c["metin"].startswith("Kuyu iç yüzü ile kabin eşiği"))
        oneriler = {o["anahtar"]: o["yeni"] for o in c["oneriler"]}
        self.assertEqual(oneriler.get("kabin_kapisi_kilidi"), "Mekanik kilitli")
        self.assertEqual(oneriler.get("kapi_montaji"), "Kuyu içine")


if __name__ == "__main__":
    unittest.main()
