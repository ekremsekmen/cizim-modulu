"""ÇARE BULUCU ( uclar/care_uclari.py ) — sorunun sayılı, doğrulanmış çaresi.

Değişmezler:
  1.  Gösterilen her çare BAĞIMSIZ olarak yeniden sınanır:  uygulanınca
      sorunu giderir, yeni sorun doğurmaz, hesabı kötüleştirmez ( hesap
      durmaz, "uygun değil" bölüm artmaz ).  Çözücü tahminle öneri vermez.
      "Yeni" sayılmayan tek şey:  bugün de var olan ama denetim ilk hatada
      durduğu için gizli kalan sorun ( cizim_uclari.genis_sorunlar ) — o
      öneride ortaya_cikan olarak söylenir.
  2.  Sorunun açığı ( sorun.Sorun.fark ) sorun varken ≤ 0 — türevin yönü
      buna dayanır.
  3.  Kullanıcının örnekleri ( 19 Eki ölçümü, örnek proje ):  kuyu 2400 →
      kuyu genişliğinin sınırı 2350 ( son değişiklik — türevin göremediği
      korkuluk sıçraması:  sağdaki korkuluk 1,10 m olur, regülatör küpeştenin
      9 mm yanında — m.5.4.7.4 d;  24 Kas'a dek kuyu 2300'de soldaki şase
      düşey ölçülüp reddediliyordu, sınır 2230 ve son kat 4515 );  kuyu dibi 1300 →
      kuyu dibi 1415 dört sorunu birden giderir;  kuyu dibi 1000 ( girdi
      çizime çevrilemiyor ) → kuyu dibi 1415.
"""

import copy
import json
import os
import unittest
from unittest import mock

from cizim import katlar
from cizim import sorun
from cizim import standart
from testler import test_grup
from testler import test_yerlesim_saglamligi
from uclar import avan_secici
from uclar import care_uclari
from uclar import cizim_uclari
from uclar import uygulama_istegi
from hesap_girdi import ASANSOR, ASANSOR_MD, ORTAK, ORTAK_MD, SABITLER

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

#  Örnek proje ( on-yuz/src/lib/ornek.ts — gerçekte var olan asansör )
ORNEK = dict(
    beyan_yuku="1275",
    beyan_hizi="1.6",
    agirlik_yeri="Sol",
    kuyu_genisligi="2200",
    kuyu_derinligi="2700",
    durak_adedi="15",
    seyir_mesafesi="42",
    son_kat_yuksekligi="4250",
    kuyu_dibi="1750",
    kabin_genisligi="1260",
    kabin_derinligi="2100",
    kapi_genisligi="1100",
    kabin_yana_kaciklik="30",
    kabin_ic_yuksekligi="2100",
    kabin_agirligi="",
    ray_kapi_arasi="1370",
    kabin_konsol_arasi="1800",
    agirlik_konsol_arasi="1800",
    kabin_ray_arasi="1550",
    agirlik_derinligi="100",
    agirlik_malzemesi="Pik Döküm",
    agirlik_ray_arasi="1100",
    halat_capi="8",
    kabin_kasnak_capi="320",
    kanal_isleme="Sertleştirilmiş",
    denge_zinciri="Var",
    motor_gucu="12,5",
    tahrik_kasnak_capi="320",
    tampon_tipi="Hidrolik  ( enerji yutmalı )",
    kabin_tampon_boyu="630",
    kabin_tampon_ezilme="180",
    agirlik_tampon_ezilme="180",
)

#  ( taban , değişen alan , değer ) — her biri bir sorun sınıfı
VAKALAR = (
    #  Korkuluk sıçraması ( test_korkuluk_sicramasi )
    ("ornek_alcak", "kuyu_genisligi", "2400"),
    ("ornek", "kuyu_dibi", "1300"),
    #  Makine kuyudan taşar:  kasnaklar arası girilmiş ( boşsa program daraltır, 9 Ara )
    ("ornek_aralikli", "kuyu_genisligi", "2100"),
    ("ornek", "kuyu_dibi", "1000"),
    ("mrl", "kabin_yana_kaciklik", "0"),
    #  Kanat cebi kuyuya sığmaz ( 1.200'ü 23 Kas'tan beri yerleşim kurtarması kurar:
    #  kapı kaçıklığı boş — cizim/kopru )
    ("mrl", "kapi_genisligi", "1300"),
    ("mrl", "durak_adedi", "30"),
    ("md", "son_kat_yuksekligi", "3200"),
    #  Ağırlık arkada, askı bilerek kabin altında ( girilmemişse arkanın seçimi gelir —
    #  uygulama_istegi.ARKA_VARSAYILANLARI, 29 Kas ):  çaresi seçim
    ("ornek_altta", "agirlik_yeri", "Arka"),
    #  Makine dairesizde 1:1 çizilmez — çaresi askı oranı ( 1 Kas )
    ("mrl", "aski_orani", "1"),
    #  Sığ kuyu dibi, makine daireli 2:1:  yatarak sığınma + kabin üstü askı ANCAK BİRLİKTE
    #  ( seçim çifti, 2 Ara )
    ("md630", "kuyu_dibi", "1200"),
    #  Sığ kuyu dibi, makine dairesiz:  yandaki ağırlıkla kabin üstü askı reddedilir ( 5 Ara ) —
    #  çift yok, çare kuyuyu derinleştirir
    ("taslak630", "kuyu_dibi_kotu", "-1,20"),
    #  Makine dairesizde yandaki ağırlıkla kabin üstü askı:  çaresi seçim ( 5 Ara )
    ("taslak630", "aski_duzeni", "Kabin üstü"),
)

#  GECE B/72 ( tohum 2026120911 ):  seçicinin 1.000 kg makine daireli paketi 1.990 × 2.560 kuyuda,
#  11 durak, 2 m/s — paketin paten arasıyla ( 3.700;  seçici 2.990'a kısaltıyordu )
B72 = {
    "asansorler": [
        {
            "beyan_yuku": "1000",
            "kabin_genisligi": "1100",
            "kabin_derinligi": "2100",
            "kapi_genisligi": "900",
            "agirlik_yeri": "Sağ",
            "kat_kapisi_tipi": "Teleskopik Sol",
            "beyan_hizi": "2",
            "halat_capi": "8",
            "aski_orani": "1",
            "makine_tipi": "Dişli",
            "kabin_konsol_arasi": "1800",
            "agirlik_konsol_arasi": "1800",
            "tahrik_kasnak_capi": "500",
            "motor_gucu": "30",
            "kabin_ray_profili": "89 x 62 x 15,88",
            "agirlik_ray_profili": "50 x 50 x 5",
            "yan_yatak": "180",
            "halat_adedi": "8",
            "kabin_agirligi": "",
            "agirlik_paten_arasi": "3700",
            "agirlik_derinligi": "155",
            "kuyu_genisligi": "1990",
            "kuyu_derinligi": "2560",
            "durak_kotlari": "; ".join(katlar.kot_metni(3900 * i) for i in range(11)),
            "kuyu_dibi_kotu": "-1,27",
            "kuyu_tavani_kotu": "+42,68",
            "md_zemini_kotu": "+41,63",
            "kabin_yana_kaciklik": "-30",
            "ray_kapi_arasi": "650",
            "kanal_isleme": "Sertleştirilmiş",
            "kolon_kesit": "25",
            "makine_kesit": "25",
            "tampon_tipi": "Hidrolik  ( enerji yutmalı )",
            "kabin_carpma_arasi": "115",
            "agirlik_carpma_arasi": "60",
            "siginma_tipi_dip": "Yatarak",
        }
    ],
    "proje_geneli": {"mk_yok": "false", "mk_uzunluk": "4110", "mk_genislik": "2600"},
    "sabitler": {},
}


def _taslak(kimlik):
    with open(os.path.join(KOK, "on-yuz", "src", "lib", "taslaklar.json"), encoding="utf-8") as f:
        t = next(x for x in json.load(f) if x["kimlik"] == kimlik)
    return {"asansorler": [dict(t["asansor"])], "proje_geneli": dict(t["proje_geneli"]), "sabitler": {}}


def _taban(ad):
    if ad == "taslak630":
        return _taslak("630")
    if ad == "md630":
        #  Makine daireli 630, 2:1 kabin altı askı ( taslakların makine dairelileri 1:1 )
        return test_yerlesim_saglamligi.standart_istek(630, False, "Sağ")
    if ad == "ornek":
        return {"asansorler": [dict(ORNEK)], "proje_geneli": {}, "sabitler": {}}
    if ad == "ornek_altta":
        return {"asansorler": [dict(ORNEK, aski_duzeni="Kabin altı")], "proje_geneli": {}, "sabitler": {}}
    if ad == "ornek_aralikli":
        #  Eski kuralın aralığı ( kabin 1.260 + 30 ) GİRİLMİŞ:  program dokunmaz
        return {"asansorler": [dict(ORNEK, kabin_kasnak_arasi="1290")], "proje_geneli": {}, "sabitler": {}}
    if ad == "ornek_alcak":
        #  Son kat 4.100:  iki korkuluk 0,70 m'yken kuyu üstü yeter ( en az 4.017 ), 1,10 m'ye 4.130 gerekir
        return {"asansorler": [dict(ORNEK, son_kat_yuksekligi="4100")], "proje_geneli": {}, "sabitler": {}}
    md = ad == "md"
    return {
        "asansorler": [dict(ASANSOR_MD if md else ASANSOR, siginma_tipi_dip="Yatarak")],
        "proje_geneli": dict(ORTAK_MD if md else ORTAK),
        "sabitler": dict(SABITLER),
    }


def _vaka(ad, alan, deger):
    taban = _taban(ad)
    veri = json.loads(json.dumps(taban))
    veri["asansorler"][0][alan] = deger
    return veri, {"asansor": taban["asansorler"][0], "proje_geneli": taban["proje_geneli"]}


def _oneriler(r, parca):
    """Metni `parca`yı içeren sorunun önerileri:  { anahtar:  ( yeni , yöntem , kaç sorun ) }."""
    c = next(c for c in r["careler"] if parca in c["metin"])
    return {o["anahtar"]: (o["yeni"], o["yontem"], len(o["gider"])) for o in c["oneriler"]}


class Care(unittest.TestCase):
    _sonuc = {}

    @classmethod
    def coz(cls, ad, alan, deger):
        if (ad, alan, deger) not in cls._sonuc:
            veri, onceki = _vaka(ad, alan, deger)
            cls._sonuc[(ad, alan, deger)] = (veri, care_uclari.coz(veri, 0, onceki))
        return cls._sonuc[(ad, alan, deger)]

    def test_her_care_bagimsiz_sinanir(self):
        for vaka in VAKALAR:
            veri, r = self.coz(*vaka)
            once = care_uclari.girdi_durumu(veri, 0)
            ortulu = {care_uclari.kimlik(h) for h in cizim_uclari.genis_sorunlar(veri, 0)} - set(once[0])
            self.assertTrue(r["careler"], vaka)
            #  Vakaların hepsi bütçenin içinde biter ( kesilmiş arama değil )
            self.assertTrue(r["tamamlandi"], (vaka, r["neden"]))
            self.assertLessEqual(r["sinama"], care_uclari.AZAMI_SINAMA, vaka)
            for c in r["careler"]:
                for o in c["oneriler"]:
                    with self.subTest(vaka=vaka, sorun=c["metin"][:50], care=(o["anahtar"], o["yeni"])):
                        sonra = care_uclari.girdi_durumu(care_uclari.oneriyi_yaz(veri, 0, o), 0)
                        s = care_uclari._sonucu(once, sonra, ortulu)
                        self.assertIn(care_uclari.kimlik(c["metin"]), s["gider"])
                        self.assertEqual(s["yeni"], [])
                        self.assertEqual(sorted(s["ortaya"]), sorted(o["ortaya_cikan"]))
                        self.assertFalse(s["kotu"])
                        self.assertNotIn(o["anahtar"], care_uclari.DISI)

    def test_secilebilir_kutu_teke_inmeden_suzer(self):
        """6 Ara ( gece B/29 ):  aynı kutunun iki seçimi aynı sorunu gideriyor;  kutu başına tek
        öneri kalır ( _sirala — seçimde seçenek sırasıyla ilki ).  Çağıranın kullanamadığı öneri
        ( avan seçicisi elle açılan kapıyı kullanmaz ) secilebilir'le ÖNCE süzülür:  sonra
        süzülseydi kutunun önerisi hiç kalmazdı.  Kullanıcının çare kutusu süzmez ( secilebilir yok )."""
        metin = "Kat kapısının kanat cebi karşı ağırlık rayına çarpıyor."

        def secim(yeni):
            return {"anahtar": "kat_kapisi_tipi", "yeni": yeni, "gider": ["kapi"], "yontem": "seçim"}

        veri = {"asansorler": [{}], "proje_geneli": {}, "sabitler": {}, "asansor": 0}
        with (
            mock.patch.object(care_uclari, "girdi_durumu", return_value=({"kapi": metin}, {}, {})),
            mock.patch.object(cizim_uclari, "izli_sorunlar", return_value=({}, {}, set())),
            mock.patch.object(cizim_uclari, "genis_sorunlar", return_value=[]),
            mock.patch.object(care_uclari, "_son_degisiklikle", return_value=[]),
            mock.patch.object(care_uclari, "_turevle", return_value=[]),
            mock.patch.object(
                care_uclari, "_secimle", return_value=[secim("Manuel Sağ"), secim("Otomatik Merkezi 4 Kanat")]
            ),
            mock.patch.object(care_uclari, "_ciftle", return_value=[]),
            mock.patch.object(care_uclari, "_taramayla", return_value=[]),
        ):
            hepsi = care_uclari.coz(veri)
            suzulen = care_uclari.coz(
                veri, secilebilir=lambda anahtar, yeni: not str(yeni).startswith("Manuel")
            )
        for r, beklenen in ((hepsi, ["Manuel Sağ"]), (suzulen, ["Otomatik Merkezi 4 Kanat"])):
            self.assertEqual([c["metin"] for c in r["careler"]], [metin])
            self.assertEqual([o["yeni"] for o in r["careler"][0]["oneriler"]], beklenen)

    def test_bos_aralikta_makine_kuyuya_girer(self):
        """9 Ara:  örnek projede kuyu 2.100.  Kasnaklar arası boşken eski kuralın aralığı ( 1.290 )
        makineyi ve tahrik kasnağını kuyudan taşırıyor, halatı duvara 69 mm yaklaştırıyordu;  çarenin
        önerisi 1.152 idi.  Program aralığı kendisi daraltır ( kopru._halati_duvardan_uzaklastir ):
        çizim kurulur.  Aralık girilmişse sorun ve çaresi kalır ( ornek_aralikli vakası )."""
        veri, _onceki = _vaka("ornek", "kuyu_genisligi", "2100")
        y = json.loads(cizim_uclari.api_cizimler(dict(veri, asansor=0)).body)
        self.assertTrue(y["aktif"], y.get("hata"))
        g, _A, _h = test_yerlesim_saglamligi.duzen_girdisi(dict(veri, asansor=0))
        self.assertEqual(g["aski"]["kasnak_arasi"], 1152.0)

    def test_sorun_varken_acik_eksi(self):
        for vaka in VAKALAR:
            veri, _r = self.coz(*vaka)
            asansorler, ortak = uygulama_istegi.asansor_girdileri(veri)
            _g, hata = cizim_uclari.asansor_girdisi(asansorler, ortak, None, "", 0)
            for h in hata:
                f = getattr(h, "fark", None)
                if f is not None:
                    self.assertLessEqual(float(f), 1e-6, (vaka, str(h)))

    def test_korkuluk_sicramasi(self):
        #  Kuyu 2.230'dan sonra soldaki boşluk 500'ü aşar, korkuluk 0,70 → 1,10 m ( m.5.4.7.4 b ):
        #  kuyu tavanına 0,30 m için son kat 4.130 gerekir.  Kuyu genişliğinde türev yok ( sıçrama ),
        #  sınırı son değişiklikten;  kuyu tavanınınki türevden.  ( 24 Kas'a dek bu vaka son kat
        #  4.250'de kuyu 2.400'dü:  regülatör sağ küpeştenin 9 mm yanındaydı — küpeşte tavana asılı
        #  parçalardan da içeri alınınca o düzen kurulur )
        _veri, r = self.coz("ornek_alcak", "kuyu_genisligi", "2400")
        o = _oneriler(r, "Korkuluk – tavan parçası")
        self.assertEqual(o["kuyu_genisligi"][:2], (2230.0, "son değişiklik"))
        self.assertEqual(o["son_kat_yuksekligi"][:2], (4130.0, "türev"))

    def test_kuyu_dibi_dort_sorunu_birden_giderir(self):
        _veri, r = self.coz("ornek", "kuyu_dibi", "1300")
        self.assertEqual(len(r["careler"]), 4)
        for c in r["careler"]:
            o = {x["anahtar"]: x for x in c["oneriler"]}
            self.assertEqual((o["kuyu_dibi"]["yeni"], len(o["kuyu_dibi"]["gider"])), (1415.0, 4), c["metin"])
            #  Bina ölçüsü:  işaretli ve bina olmayan çarelerden sonra
            self.assertTrue(o["kuyu_dibi"]["bina"])

    def test_cizime_cevrilemeyen_girdinin_caresi(self):
        _veri, r = self.coz("ornek", "kuyu_dibi", "1000")
        o = _oneriler(r, "Kabin tamponu baba yüksekliği")
        self.assertEqual(o["kuyu_dibi"][:2], (1415.0, "son değişiklik"))

    def test_secim_duzeltmesi(self):
        """Arkadaki ağırlıkla kabin altı askı çizilemez:  seçim düzeltmesi
        askı düzenini kabin üstüne alır ( türevin göremediği seçim ).  Askı bilerek
        girilmiş:  girilmemişse arkanın seçimi kendiliğinden gelir ( test_girdi_kapisi )."""
        _veri, r = self.coz("ornek_altta", "agirlik_yeri", "Arka")
        o = _oneriler(r, "Arkadaki karşı ağırlıkla")
        self.assertEqual(o["aski_duzeni"][:2], ("Kabin üstü", "seçim"))

    def test_sig_kuyu_dibinde_secim_cifti(self):
        """2 Ara ( katlanır etek planı Adım 1 ):  2:1 kabin altı askı, kuyu dibi 1,20.  Yatarak
        tek başına ( kabin altı kasnaklarla 415 < 500 ), kabin üstü tek başına ( çömelme
        910 < 1000 ) gidermez;  çare yalnız kuyuyu derinleştirmeyi öneriyordu.  Çift ikisini
        birlikte yazar.  5 Ara'dan yalnız makine dairesinde:  makine dairesizde yandaki ağırlıkla
        kabin üstü askı reddedilir ( test_sig_kuyu_dibinde_mrl_cift_yok ).  Uygulanınca çizim
        sorunsuz, sığınma uygun;  kabin üstü askıyla tahrik yeteneği uygun değil olur — öneri
        bunu söyler ( hesapta ortaya çıkan )."""
        veri, r = self.coz("md630", "kuyu_dibi", "1200")
        c = next(c for c in r["careler"] if "Sığınma yüksekliği" in c["metin"])
        cift = [o for o in c["oneriler"] if o["ek"]]
        self.assertEqual(
            [(o["anahtar"], o["yeni"], [(e["anahtar"], e["yeni"]) for e in o["ek"]]) for o in cift],
            [("siginma_tipi_dip", "Yatarak", [("aski_duzeni", "Kabin üstü")])],
        )
        self.assertEqual(cift[0]["hesapta_ortaya_cikan"], ["tahrik_yetenegi"])
        s = care_uclari.girdi_durumu(care_uclari.oneriyi_yaz(veri, 0, cift[0]), 0)
        self.assertEqual((s[0], s[1]), ({}, True))
        self.assertNotIn("siginma_alanlari", s[3])
        #  Tek seçimin giderdiği sorunda çift aranmaz;  avan seçicisi çift istemez
        r2 = care_uclari.coz(veri, 0, cift=False)
        self.assertFalse([o for c in r2["careler"] for o in c["oneriler"] if o["ek"]])

    def test_sig_kuyu_dibinde_mrl_cift_yok(self):
        """5 Ara:  makine dairesizde yandaki ağırlıkla kabin üstü askı reddedilir ( kasnaklar
        korkuluğun içinde kaldıkça halat eğik iner — kuyu_ustu.duzen_hatalari ).  630 MRL kuyu
        dibi 1,20'de çift de askı düzeni de önerilmez;  çare kuyuyu derinleştirir."""
        _veri, r = self.coz("taslak630", "kuyu_dibi_kotu", "-1,20")
        oneriler = [o for c in r["careler"] for o in c["oneriler"]]
        self.assertEqual([o["anahtar"] for o in oneriler if o["ek"]], [])
        self.assertNotIn("aski_duzeni", {o["anahtar"] for o in oneriler})
        o = _oneriler(r, "Sığınma yüksekliği")
        self.assertAlmostEqual(o["kuyu_dibi_kotu"][0], -1.29)

    def test_mrl_yan_agirlikta_kabin_ustunun_caresi_kabin_alti(self):
        """5 Ara:  ret iletisi "'Kabin altı' seçin" der;  çare o seçimi önerir."""
        _veri, r = self.coz("taslak630", "aski_duzeni", "Kabin üstü")
        o = _oneriler(r, "Makine dairesizde yandaki karşı ağırlıkla")
        self.assertEqual(o["aski_duzeni"][:2], ("Kabin altı", "seçim"))

    def test_kasnak_40_kat_halatin_altina_inmez(self):
        """2 Ara:  aynı sığ kuyuda çare kabin kasnağını 240 → 70 mm önerdi.  Kasnak belgesi "Var"
        iken hesap D/d < 40'ı belgeyle kabul eder;  belge seçilen ürünü onaylar, çarenin
        uydurduğu çapı değil.  Öneri 40 × halat çapının ( ya da girilen daha küçük çapın ) altına
        inmez."""
        _veri, r = self.coz("taslak630", "kuyu_dibi_kotu", "-1,20")
        kucuk = [
            (o["anahtar"], o["yeni"])
            for c in r["careler"]
            for o in c["oneriler"]
            if o["anahtar"] in care_uclari.KASNAKLAR and o["yeni"] < 240
        ]
        self.assertEqual(kucuk, [])

    def test_kasnak_tabani(self):
        alan = {a["anahtar"]: a for gr in uygulama_istegi.alanlar()["gruplar"] for a in gr["alanlar"]}
        taban = care_uclari._kasnak_tabani
        #  Varsayılanlar:  halat 6,5 → 260;  kasnaklar bugünkü değerlerinin altına inmez
        self.assertEqual(
            taban({}, {}, alan),
            {"kabin_kasnak_capi": 240, "agirlik_kasnak_capi": 260, "tahrik_kasnak_capi": 240},
        )
        #  Halat 8:  320;  belgeyle girilmiş 200 kabin kasnağı:  onun altına inmez
        t = taban({"halat_capi": "8", "kabin_kasnak_capi": "200"}, {"agirlik_kasnak_capi": 500.0}, alan)
        self.assertEqual(t, {"kabin_kasnak_capi": 200, "agirlik_kasnak_capi": 320, "tahrik_kasnak_capi": 240})
        self.assertFalse(care_uclari._tabanin_ustunde("kabin_kasnak_capi", 190, t))
        self.assertTrue(care_uclari._tabanin_ustunde("kabin_kasnak_capi", 200, t))
        self.assertTrue(care_uclari._tabanin_ustunde("kuyu_dibi", 1, t))

    def test_mrl_de_bir_bir_askinin_caresi_aski_orani(self):
        """30 Eki taraması:  ileti "askı oranını 2 seçin" diyordu, öneri gelmiyordu
        ( 27 çaresiz sorun )."""
        _veri, r = self.coz("mrl", "aski_orani", "1")
        o = _oneriler(r, "1:1 askı çizilmez")
        self.assertEqual((str(o["aski_orani"][0]), o["aski_orani"][1]), ("2", "seçim"))

    def test_cizimsiz_hesapta_eksik_kalan_duzeltmeyle_bozulmus_sayilmaz(self):
        """30 Eki taraması:  "askı kabin altı → kabin üstü" ağırlık raylarını uygun
        değil gösteriyordu.  Askı rayı bozmaz:  çizim kurulamayınca dolgu ölçülemiyor,
        bölüm denetlenmeden "UYGUNDUR" yazıyordu ( 1 Kas ).  Artık bölüm o hâlde
        EKSİK;  öneri kalır ve hesapta "ortaya çıkan" bölüm yoktur."""
        v = test_yerlesim_saglamligi.standart_istek(1275, True, "Arka", aski_duzeni="Kabin altı")
        v["asansorler"][0]["kuyu_derinligi"] = test_yerlesim_saglamligi.KABIN[1275][1] + 700
        once = care_uclari.girdi_durumu(v, 0)
        self.assertIn("agirlik_raylari", once[3])
        self.assertFalse(once[4])  # hesap çizimin bütün ölçülerini alamadı
        r = care_uclari.coz(v, 0)
        o = _oneriler(r, "Arkadaki karşı ağırlıkla")
        self.assertEqual(o["aski_duzeni"][:2], ("Kabin üstü", "seçim"))
        c = next(c for c in r["careler"] if "Arkadaki karşı ağırlıkla" in c["metin"])
        self.assertEqual(
            next(x for x in c["oneriler"] if x["anahtar"] == "aski_duzeni")["hesapta_ortaya_cikan"], []
        )

    def test_hesapta_ortaya_cikan_dogru_ve_sonda(self):
        """Her önerinin "hesapta ortaya çıkan"ı uygulanınca gerçekten yeni uygun
        olmayan bölümlerdir;  onları çıkaran öneriler temizlerden sonra gelir."""
        for vaka in VAKALAR:
            veri, r = self.coz(*vaka)
            once = care_uclari.girdi_durumu(veri, 0)
            for c in r["careler"]:
                sira = [bool(o["hesapta_ortaya_cikan"]) for o in c["oneriler"]]
                self.assertEqual(sira, sorted(sira), (vaka, c["metin"][:50]))
                for o in c["oneriler"]:
                    sonra = care_uclari.girdi_durumu(care_uclari.oneriyi_yaz(veri, 0, o), 0)
                    #  Yalnız bugün uygun görünen bölümler ( hesap bugün durmuşsa yok )
                    beklenen = sorted(sonra[3] - once[3]) if once[1] and sonra[1] else []
                    self.assertEqual(beklenen, o["hesapta_ortaya_cikan"], (vaka, o["anahtar"]))

    def test_tek_kuyuda_ikinci_asansorde_kuyunun_ortak_girdisi_onerilir(self):
        """Kuyunun ortak girdisi 1. asansörden okunur ( kapı ):  aday yalnız seçili asansöre
        yazılınca 2. asansörde hiç etki etmiyor, "düzeltme bulunamadı" deniyordu ( 9 Kas ).
        Öneri uygulanınca ( ön yüz ikisine birden yazar ) sorun gider.  ( 24 Kas:  küpeşte tavana
        asılı parçalardan da içeri alınınca 3.900 kurulur — sorun 3.800'de )"""
        v = test_grup.ikili(1000, "Sağ", 800, "Sol", son_kat_yuksekligi=3800)
        v.setdefault("sabitler", {})
        v["asansor"] = 1
        r = care_uclari.coz(json.loads(json.dumps(v)), 1)
        oneriler = [o for c in r["careler"] for o in c["oneriler"] if o["anahtar"] == "son_kat_yuksekligi"]
        self.assertTrue(oneriler, r["careler"])
        y = json.loads(json.dumps(v))
        y["asansorler"][0]["son_kat_yuksekligi"] = oneriler[0]["yeni"]
        once = {h for h in json.loads(cizim_uclari.api_cizimler(json.loads(json.dumps(v))).body)["hata"]}
        sonra = set(json.loads(cizim_uclari.api_cizimler(y).body).get("hata") or [])
        self.assertTrue(set(oneriler[0]["gider"]) <= once - sonra, (oneriler[0], once, sonra))

    def test_bina_olcusu_en_sonda(self):
        for vaka in VAKALAR:
            _veri, r = self.coz(*vaka)
            for c in r["careler"]:
                turev = [o["bina"] for o in c["oneriler"] if o["yontem"] == "türev"]
                self.assertEqual(turev, sorted(turev), (vaka, c["metin"][:50]))

    def test_alcak_makine_dairesinin_caresi_yukseklik(self):
        """16 Kas:  makine dairesinin yükseklik sorunları ne kadar eksik olduğunu söyler ( fark ) —
        çare bulucu odanın yüksekliğini önerir.  Eskiden düz metindi:  çare çıkmıyor, avan
        seçicisi "sığmıyor" diyordu."""
        taban = _taban("md")
        veri = json.loads(json.dumps(taban))
        veri["proje_geneli"]["md_yukseklik"] = "2000"
        #  Tabliye oda zemininde ( kot farkı yok ):  yoksa oda 2100'e çıkınca tabliyenin üstündeki
        #  yükseklik sorunu ortaya çıkar ( önceden "temiz yükseklik" sorununun arkasında ) — tek
        #  değişiklikli çare olmaz, öneri doğru olarak reddedilir
        veri["asansorler"][0]["tabliye_yuksekligi"] = "0"
        r = care_uclari.coz(
            veri, 0, {"asansor": taban["asansorler"][0], "proje_geneli": taban["proje_geneli"]}
        )
        o = _oneriler(r, "Makine dairesinin temiz yüksekliği 2000 mm < 2100 mm")
        self.assertIn("md_yukseklik", o)
        self.assertGreaterEqual(float(o["md_yukseklik"][0]), 2100)

    def test_yavas_bilgisayarda_ayni_careler(self):
        """BÜTÇE SINAMA SAYISIDIR, SAAT DEĞİL:  her sınama saati 1 sn
        ilerletince ( yavaş, yüklü bilgisayar ) çareler aynı kalır.  6 sn'lik
        duvar saatiyle bu vaka türev aşamasında kesiliyor, "Yatarak" sığınma
        çaresi düşüyordu ( ölçüldü 20 Eki )."""
        vaka = ("ornek", "kuyu_dibi", "1300")
        veri, r = self.coz(*vaka)
        asil, saat = care_uclari.girdi_durumu, [0.0]

        def yavas(v, i):
            saat[0] += 1.0
            return asil(v, i)

        sahte = mock.Mock(time=lambda: saat[0], monotonic=lambda: saat[0])
        with (
            mock.patch.object(care_uclari, "girdi_durumu", yavas),
            mock.patch.object(care_uclari, "time", sahte),
        ):
            y = care_uclari.coz(veri, 0, _vaka(*vaka)[1])
        self.assertEqual(y["careler"], r["careler"])
        self.assertEqual((y["sinama"], y["tamamlandi"]), (r["sinama"], True))

    def test_butce_biterse_yanit_soyler(self):
        """Bütçeye ya da güvenlik süresine takılan arama "tamamlandı" demez;
        bulduğu çareler yine sınanmıştır."""
        veri, onceki = _vaka("ornek_alcak", "kuyu_genisligi", "2400")
        r = care_uclari.coz(veri, 0, onceki, care_uclari.Butce(sinama=3))
        self.assertEqual((r["tamamlandi"], r["neden"], r["sinama"]), (False, "sinama", 3))
        r = care_uclari.coz(veri, 0, onceki, care_uclari.Butce(sure=-1.0))
        self.assertEqual((r["tamamlandi"], r["neden"], r["sinama"]), (False, "sure", 0))

    def test_kimlik_sayilardan_ve_sonundan_bagimsiz(self):
        self.assertEqual(
            care_uclari.kimlik(
                "Karşı ağırlık en üst konumunda tavana çarpıyor:  karşı ağırlığın üst pateni 3599.6"
            ),
            care_uclari.kimlik(
                "Karşı ağırlık en üst konumunda tavana çarpıyor:  karşı ağırlık çerçevesi 3610"
            ),
        )
        self.assertEqual(
            care_uclari.kimlik("1. – 2. durak arası 1000 mm:  kat kapısı"),
            care_uclari.kimlik("3. – 4. durak arası 900 mm:  kat kapısı"),
        )
        #  Durak adlarıyla ( KAT_ADLARI_PLANI ):  sayı adları da atılır
        self.assertEqual(
            care_uclari.kimlik("-1 ile 0 katları arası 1000 mm:  kat kapısı"),
            care_uclari.kimlik("2 ile 3 katları arası 900 mm:  kat kapısı"),
        )


def _sahte_durum(anahtar, gider):
    """girdi_durumu'nun sahtesi:  "M" sorunu, anahtar ölçüsü gider( değer ) olunca gider."""
    once = ({"M": "M:  merdiven"}, True, set(), frozenset(), True)
    temiz = ({}, True, set(), frozenset(), True)

    def durum(v, _i):
        x = v["asansorler"][0].get(anahtar, (v.get("proje_geneli") or {}).get(anahtar))
        return temiz if x is not None and gider(float(x)) else once

    return once, durum


class BinaTaramasi(unittest.TestCase):
    """AÇIĞI BİLİNMEYEN SORUNUN BİNA ÖLÇÜSÜ TARAMASI ( 27 Kas — seçici doğruluk planı Adım 2 ):
    türev ve seçimden sonra çaresiz kalan sorunda sorunun çizimine göre bina ölçüleri büyüyen
    adımlarla denenir, ikiye bölünür ( 10 mm / 1 cm );  her aday tam sınanır."""

    ALAN = {a["anahtar"]: a for gr in uygulama_istegi.alanlar()["gruplar"] for a in gr["alanlar"]}
    VERI = {"proje_geneli": {}, "asansorler": [{}]}

    def tara(self, s, degerler, durum, once, gizli=frozenset(), butce=None):
        with mock.patch.object(care_uclari, "girdi_durumu", side_effect=durum) as m:
            r = care_uclari._taramayla(
                self.VERI,
                0,
                once,
                [s],
                degerler,
                set(gizli),
                self.ALAN,
                butce or care_uclari.Butce(sure=float("inf")),
                set(),
                set(),
            )
        return r, m.call_count

    def test_buyur_ve_ikiye_boler(self):
        """1800'de yok, 1837'den sonra gider:  1850 geçer, ikiye bölme 1840'ı bulur ( 1820, 1830 geçmez )."""
        once, durum = _sahte_durum("kuyu_genisligi", lambda x: x >= 1837)
        r, n = self.tara(
            sorun.Sorun("M:  merdiven", ("merdiven",), "kuyu_dibi"), {"kuyu_genisligi": 1800.0}, durum, once
        )
        self.assertEqual(
            [(c["anahtar"], c["yeni"], c["yontem"]) for c in r], [("kuyu_genisligi", 1840.0, "tarama")]
        )
        self.assertEqual(r[0]["gider"], ["M"])
        self.assertLessEqual(n, care_uclari.TARAMA_SORUN_SINAMA)

    def test_kuyu_dibi_kotu_asagi(self):
        """Kot metredir ve kuyu dibi AŞAĞI iner:  −4,70 → −4,83 ( 1 cm çözünürlük )."""
        once, durum = _sahte_durum("kuyu_dibi_kotu", lambda x: x <= -4.83 + 1e-9)
        s = sorun.Sorun("M:  kaide", ("kabin_kaidesi",), "kuyu_kesiti_yan")
        r, _n = self.tara(s, {"kuyu_dibi_kotu": -4.7}, durum, once)
        self.assertEqual([(c["anahtar"], c["yeni"]) for c in r], [("kuyu_dibi_kotu", -4.83)])

    def test_cozulmezse_oneri_yok_ve_pay_asilmaz(self):
        once, durum = _sahte_durum("kuyu_genisligi", lambda x: False)
        r, n = self.tara(
            sorun.Sorun("M:  merdiven", ("merdiven",), "kuyu_dibi"),
            {"kuyu_genisligi": 1800.0, "kuyu_derinligi": 2700.0},
            durum,
            once,
        )
        self.assertEqual(r, [])
        self.assertLessEqual(n, care_uclari.TARAMA_SORUN_SINAMA)

    def test_taranmayanlar(self):
        """Açığı olan sorun ( türevin işi ), çizimi listede olmayan ( ürün / girdi sorunu ) ve formda
        görünmeyen ölçü taranmaz;  görünmeyenin yerine sıradaki ölçü."""
        once, durum = _sahte_durum("kuyu_derinligi", lambda x: x >= 2750)
        degerler = {"kuyu_genisligi": 1800.0, "kuyu_derinligi": 2700.0}
        farkli = sorun.Sorun("M:  merdiven", ("merdiven",), "kuyu_dibi", fark=-30.0)
        self.assertEqual(self.tara(farkli, degerler, durum, once)[0], [])
        urun = sorun.Sorun("M:  kasnak", ("tahrik_kasnagi",), "kasnak_duzeni")
        self.assertEqual(self.tara(urun, degerler, durum, once)[0], [])
        r, _n = self.tara(
            sorun.Sorun("M:  merdiven", ("merdiven",), "kuyu_dibi"),
            degerler,
            durum,
            once,
            gizli={"kuyu_genisligi"},
        )
        self.assertEqual([(c["anahtar"], c["yeni"]) for c in r], [("kuyu_derinligi", 2750.0)])

    def test_butce_biterse_durur(self):
        once, durum = _sahte_durum("kuyu_genisligi", lambda x: x >= 1837)
        r, n = self.tara(
            sorun.Sorun("M:  merdiven", ("merdiven",), "kuyu_dibi"),
            {"kuyu_genisligi": 1800.0},
            durum,
            once,
            butce=care_uclari.Butce(sinama=0),
        )
        self.assertEqual((r, n), ([], 0))

    def test_arka_mrl_kirisinin_caresi_secim(self):
        """Arkadaki ağırlıkla makine dairesizde makine duvardan duvara kirişe oturur:  ileti
        "yük bina yapısına" diyordu, öneri yoktu ( 27 Kas çare taraması:  6 çaresiz ) — seçim.
        Yük yolu bilerek raylara:  girilmemişse arkanın seçimi kendiliğinden gelir."""
        v = test_yerlesim_saglamligi.standart_istek(
            800, True, "Arka", aski_duzeni="Kabin üstü", makine_raya_biniyor="Kılavuz raylara"
        )
        v["asansorler"][0]["kuyu_derinligi"] = test_yerlesim_saglamligi.KABIN[800][1] + 700
        v["asansorler"][0]["son_kat_yuksekligi"] = 5000
        r = care_uclari.coz(v, 0, None, care_uclari.Butce(sure=float("inf")))
        self.assertEqual(
            [[(o["anahtar"], o["yeni"], o["yontem"]) for o in c["oneriler"]] for c in r["careler"]],
            [[("makine_raya_biniyor", "Bina yapısına", "seçim")]],
        )

    def test_merdiven_olcu_istetmez(self):
        """Kullanıcının kuyusu ( 27 Kas ):  800 kg MRL, kabin 1350 × 1400, kapı 900, 1800 × 2700, ağırlık
        arkada — kuyu dibi merdiveni kapının yanına sığmıyordu ( Ek F.5 b );  çare bulucu bina
        taramasıyla kuyu genişliği 1830 öneriyordu.  Merdiven çizime engel değil ( 27 Kas,
        cikti/devir/MERDIVEN_PLANI.md ):  düzen sorunsuz, çizim kurulur, çare aranmaz;  sabit
        merdivenin yerine not ( çizim yanıtının notlar'ı — ekran;  paftada VERİLER )."""
        t = avan_secici.paketler()[(800, True)]
        m = dict(
            beyan_yuku=800,
            beyan_hizi=1,
            kuyu_genisligi=1800,
            kuyu_derinligi=2700,
            kuyu_dibi_kotu="-4,70",
            durak_kotlari="; ".join(["-2,60"] + [katlar.kot_metni(700 + 3000 * i) for i in range(9)]),
            kuyu_tavani_kotu="+29,00",
            mk_yok=True,
            aski_orani=2,
            kisi=10,
            kabin_genisligi=1350,
            kabin_derinligi=1400,
            kapi_genisligi=900,
        )
        veri = avan_secici._istek(t, m, avan_secici._arka_adayi(t, m))
        self.assertEqual(care_uclari.girdi_durumu(veri, 0)[0], {})
        y = json.loads(cizim_uclari.api_cizimler(veri).body)
        self.assertTrue(y["aktif"], y.get("hata"))
        self.assertEqual(y["notlar"], [standart.KUYU_DIBI_MERDIVEN_NOTU])


def _durum(Hd, Hc, h=3700, D=155, G=960, bolumler=(), sorunlar=(), G_raydan=False, aktif=True):
    """Sahte hüküm ( care_uclari.Durum ):  dolgusu ( Hd gereken , Hc kalan — None:  ölçülmedi ) ve
    hesabın kullandığı paten arası , derinlik , genişlik;  aktif değilse hesap durmuş."""
    dolgu = dict(Hd=Hd, Hc=Hc, h=h, D=D, G=G, G_raydan=G_raydan) if aktif else None
    return care_uclari.Durum(
        ({k: k for k in sorunlar}, aktif, {}, frozenset(bolumler), aktif and Hc is not None), dolgu
    )


class KarsiAgirlikDolgusu(unittest.TestCase):
    """KARŞI AĞIRLIK DOLGUSU ( 9 Ara — gece B/72 ):  dolguyu sığmaz bırakıp payını ( Hd − Hc )
    kötüleştiren öneri atılır ( care_uclari._dolgu_bozulur ) — kasnak alt sınırı gibi:  paten
    arası, derinlik, genişlik dolgunun sığdığı ölçünün altına inmez."""

    def test_b72_paten_dolgunun_sigmadigi_boya_kisalmaz(self):
        """1.000 kg MD, kuyu 1.990:  ağırlık tavana çarpıyor, rayın üst ucunu aşıyor.  Çare bulucu
        paten arasını 3.700'den 2.990'a kısaltmayı öneriyordu;  hesap "paten arası en az 3.610"
        diyordu.  Seçici 1.990'a "uygun" dedi, 2.090'a "kuyu dibi −1,50 gerekir" ( G3 ).
        Kullanıcının çare kutusu da seçicinin zincirli çaresi de kuyu dibini önerir."""
        veri = json.loads(json.dumps(B72))
        for zincir in (False, True):
            with self.subTest(zincir=zincir), care_uclari.sinama_onbellegi():
                r = care_uclari.coz(veri, 0, zincir=zincir, cift=not zincir)
                oneriler = [o for c in r["careler"] for o in c["oneriler"]]
                self.assertIn("kuyu_dibi_kotu", {o["anahtar"] for o in oneriler})
                self.assertNotIn("agirlik_paten_arasi", {o["anahtar"] for o in oneriler})
                for o in oneriler:
                    d = care_uclari.girdi_durumu(care_uclari.oneriyi_yaz(veri, 0, o), 0).dolgu
                    if d and d["Hc"] is not None:
                        self.assertLessEqual(d["Hd"], d["Hc"], o)

    def test_bolum_sayisi_ayni_kalsa_da_dolgu_bozulursa_kotu(self):
        """B/72'nin sayıları:  kısaltma sığınma alanlarını da düzeltiyordu — uygun olmayan bölüm
        sayısı 1'de kaldı, öneri geçti.  Dolguyu sığdıran kısaltma kalır."""
        once = _durum(3480.2, 3580.0, bolumler=("siginma_alanlari",), sorunlar=("tavan",))
        sonra = _durum(3480.2, 2870.0, h=2990, bolumler=("agirlik_raylari",))
        r = care_uclari._sonucu(once, sonra, frozenset(), ("agirlik_paten_arasi", 3700, 2990))
        self.assertEqual((r["gider"], r["hesapta"], r["kotu"]), (["tavan"], ["agirlik_raylari"], True))
        sonra = _durum(3480.2, 3490.0, h=3610)
        self.assertFalse(
            care_uclari._sonucu(once, sonra, frozenset(), ("agirlik_paten_arasi", 3700, 3610))["kotu"]
        )

    def test_bugun_de_sigmiyorsa_kotulestirmeyen_kalir(self):
        """Taban bugünkü değerle dolgunun gereğinin küçüğüdür:  dolguya dokunmayan ya da payını
        iyileştiren öneri kalır, daraltan atılır."""
        once = _durum(3600.0, 3500.0)
        bozulur = care_uclari._dolgu_bozulur
        self.assertFalse(bozulur(once, _durum(3600.0, 3500.0), ("kuyu_dibi_kotu", -1.27, -1.98)))
        self.assertFalse(bozulur(once, _durum(3600.0, 3550.0, h=3750), ("agirlik_paten_arasi", 3700, 3750)))
        self.assertTrue(bozulur(once, _durum(3600.0, 3400.0, h=3600), ("agirlik_paten_arasi", 3700, 3600)))

    def test_bugun_olculmemisse_yalniz_daraltan_kotu(self):
        """Çizim kurulamayınca dolgu ölçülmez ( 1 Kas ):  düzeltme onu ortaya çıkarabilir —
        söylenir ( hesapta ), atılmaz.  Paten arasını, derinliği ya da genişliği küçülten bozar;
        genişlik boşsa ağırlık rayları arası da ( hesabın genişliği küçülür )."""
        once, bozulur = _durum(None, None), care_uclari._dolgu_bozulur
        self.assertFalse(bozulur(once, _durum(3600.0, 3500.0), ("kuyu_dibi_kotu", -1.27, -1.98)))
        self.assertTrue(bozulur(once, _durum(3600.0, 3500.0, D=130), ("agirlik_derinligi", 155, 130)))
        self.assertTrue(
            bozulur(once, _durum(3600.0, 3500.0, G=840, G_raydan=True), ("agirlik_ray_arasi", 1020, 900))
        )

    def test_hesap_bugun_durmussa_degisen_kutu_soyler(self):
        """Kuyunun planı kurulamıyorsa hesap durur, bugünün sayıları yok:  dolguyu daraltan kutu
        ( paten arası, derinlik, genişlik — genişlik boşsa ağırlık rayları arası ) küçülünce bozar."""
        once, bozulur = _durum(None, None, aktif=False), care_uclari._dolgu_bozulur
        sigmaz = _durum(3600.0, 3500.0, h=2990)
        self.assertTrue(bozulur(once, sigmaz, ("agirlik_paten_arasi", 3700, 2990)))
        self.assertFalse(bozulur(once, sigmaz, ("agirlik_paten_arasi", 2900, 2990)))
        self.assertFalse(bozulur(once, sigmaz, ("kuyu_genisligi", 1900, 2000)))
        self.assertTrue(
            bozulur(once, _durum(3600.0, 3500.0, G_raydan=True), ("agirlik_ray_arasi", 1020, 900))
        )
        self.assertFalse(bozulur(once, _durum(3600.0, 3500.0), ("agirlik_ray_arasi", 1020, 900)))

    def test_sigiyorsa_olculmediyse_ya_da_sahte_durumda_bozulmaz(self):
        once, bozulur = _durum(3480.0, 3580.0), care_uclari._dolgu_bozulur
        self.assertFalse(bozulur(once, _durum(3480.0, 3490.0, h=3610), ("agirlik_paten_arasi", 3700, 3610)))
        self.assertFalse(bozulur(once, _durum(3480.0, None, h=2990), ("agirlik_paten_arasi", 3700, 2990)))
        duz = ({}, True, set(), frozenset(), True)
        self.assertFalse(bozulur(duz, duz, ("agirlik_paten_arasi", 3700, 2990)))

    def test_durum_besli_acilir_kopyada_dolgusunu_korur(self):
        """Avan seçicisi ve testler hükmü beşli açar;  girdi_durumu saklananın kopyasını döner."""
        d = _durum(3480.0, 3580.0)
        k = copy.deepcopy(d)
        _cizim, _aktif, _hesap, _bolumler, tam = k
        self.assertEqual((k, k.dolgu, tam), (d, d.dolgu, True))

    def test_dolgunun_durdurdugu_gideren_daraltma_kaydedilir(self):
        """Avan seçicisi ağırlığı dolgu sınırına inceltip bir kez daha arar ( avan_secici.
        _ince_agirlikla ):  bağlamda yalnız SORUNU GİDEREN ve dolgu yüzünden atılan değişikliğin
        kutusu kaydedilir — sorunu gidermeyen ya da dolguyu sığdıran değil.  Bağlam yoksa hüküm aynı."""
        once = _durum(None, None, D=300, sorunlar=("ara kiris",))
        bozan = _durum(3407.0, 2980.0, D=173)
        with care_uclari.dolgunun_durdurdugu() as durdurulan:
            r = care_uclari._sonucu(once, bozan, frozenset(), ("agirlik_derinligi", 300, 173))
            kalan = _durum(3407.0, 2980.0, D=173, sorunlar=("ara kiris",))
            care_uclari._sonucu(once, kalan, frozenset(), ("agirlik_genisligi", 960, 900))
            sigan = _durum(2947.0, 2980.0, D=200)
            self.assertFalse(
                care_uclari._sonucu(once, sigan, frozenset(), ("agirlik_derinligi", 300, 200))["kotu"]
            )
        self.assertEqual((r["gider"], r["kotu"], durdurulan), (["ara kiris"], True, {"agirlik_derinligi"}))
        self.assertEqual(care_uclari._sonucu(once, bozan, frozenset(), ("agirlik_derinligi", 300, 173)), r)

    def test_secici_agirligi_dolgu_sinirina_inceltip_dar_kuyuya_sigdirir(self):
        """PR #207'nin avan taraması ( 1600 kg MRL, kuyu 2150 × 2750 ):  çare bulucunun inceltmesi
        ( 300 → 173 ) dolguyu sığmaz bırakıyordu;  atılınca seçici 2290 genişlik istedi.  Dolgunun
        sığdığı en ince ağırlıkla kabin rayları arası da daralınca mimarın kuyusu yetiyor
        ( avan_secici._ince_agirlikla ):  "uygun", kalınlık seçimlerde ve istekte, dolgu sığıyor,
        bir adım incesi sığmazdı."""
        m = {
            "beyan_yuku": "1600",
            "beyan_hizi": 1.0,
            "kuyu_genisligi": 2150,
            "kuyu_derinligi": 2750,
            "durak_kotlari": "±0,00; +3,00; +6,00; +9,00; +12,00; +15,00",
            "kuyu_dibi_kotu": "-1,60",
            "kuyu_tavani_kotu": "+19,20",
            "mk_yok": True,
        }
        paketin = float(avan_secici.paketler()[(1600, True)]["asansor"]["agirlik_derinligi"])
        r = avan_secici.sec(m)
        self.assertEqual(r["durum"], "uygun", r.get("gereken"))
        D = r["secimler"]["agirlik_derinligi"]
        self.assertEqual(r["istek"]["asansorler"][0]["agirlik_derinligi"], D)
        d = care_uclari.girdi_durumu(r["istek"], 0).dolgu
        self.assertEqual(d["D"], float(D))
        self.assertLess(d["D"], paketin)
        self.assertLessEqual(d["Hd"], d["Hc"])
        self.assertGreater(d["Hd"] * d["D"] / (d["D"] - avan_secici.DOLGU_ADIMI), d["Hc"])

    def test_secici_yalniz_kot_isteniyorsa_ince_agirlikla_aramaz(self):
        """Ağırlığın kalınlığı planda yer kaplar:  sonuç yalnız kot istiyorsa ikinci arama yapılmaz
        ( uçtan uca testin vakası, 630 kg kuyu tavanı +33,40:  37 sn sürüp +33,92 yerine +33,91
        buluyordu, istek CI'da 120 sn'yi aştı )."""
        r = {
            "durum": "gereken",
            "gereken": [{"anahtar": "kuyu_tavani_kotu", "eski": "+33,40", "yeni": "+33,92"}],
            "sinama": 5,
        }
        m = {"beyan_yuku": "630", "mk_yok": True}
        with mock.patch.object(avan_secici, "_sec", side_effect=AssertionError("aranmamalı")):
            self.assertIs(avan_secici._ince_agirlikla(m, r, 0.0), r)

    def test_secici_inceltme_payi_bir_adimsa_ince_agirlikla_aramaz(self):
        """Dolgu sınırı paketin kalınlığından ( 1250 kg MRL:  150 ) en çok bir ölçü adımı inceyse
        ikinci arama yapılmaz ( kullanıcı, 10 Ara:  "Evet, atla" — süre iki katı, kazanç 0 – 10 mm );
        pay büyükse aranır."""
        r = {
            "durum": "gereken",
            "gereken": [{"anahtar": "kuyu_derinligi", "eski": "2300", "yeni": "2570"}],
            "sinama": 5,
            "istek": {},
        }
        m = {"beyan_yuku": "1250", "mk_yok": True}
        self.assertEqual(float(avan_secici.paketler()[(1250, True)]["asansor"]["agirlik_derinligi"]), 150.0)
        ince = 150 - avan_secici.KUCULTME_ADIMI
        with (
            mock.patch.object(avan_secici, "_dolgu_siniri", return_value=(ince, 150.0)),
            mock.patch.object(avan_secici, "_sec", side_effect=AssertionError("aranmamalı")),
        ):
            self.assertIs(avan_secici._ince_agirlikla(m, r, 0.0), r)
        with (
            mock.patch.object(avan_secici, "_dolgu_siniri", return_value=(ince - 10, 150.0)),
            mock.patch.object(avan_secici, "_sec", side_effect=RuntimeError("arandı")),
            self.assertRaisesRegex(RuntimeError, "arandı"),
        ):
            avan_secici._ince_agirlikla(m, r, 0.0)

    def test_secici_cevap_beyansa_ince_agirlikla_aramaz(self):
        """Kartın 2:1'i ölçü istiyor, paketin askısı kuyuya olduğu gibi sığıyor:  cevap "beyan",
        ikinci arama yapılmaz ( kullanıcı, 10 Ara:  "Evet, atla ve yaz" — 1600 kg MD 2:1:  52 → 152
        sn, yalnız seçeneğin derinliği küçülüyordu );  paketin askısı da sığmazsa aranır."""
        m = {"beyan_yuku": "1600", "mk_yok": False, "aski_orani": "2"}
        gereken = [{"anahtar": "kuyu_derinligi", "eski": "2850", "yeni": 2980.0}]

        def secici(paketinki):
            def _sec(girdi):
                if girdi["aski_orani"] == "2":
                    #  Dolgu ağırlığın inceltilmesini durdurdu ( care_uclari._sonucu gibi )
                    care_uclari._DOLGUNUN_DURDURDUGU.get().add("agirlik_derinligi")
                    return {"durum": "gereken", "gereken": gereken, "sinama": 3, "istek": {}}
                return {"durum": paketinki, "gereken": gereken, "sinama": 1, "istek": {}}

            return _sec

        with (
            mock.patch.object(avan_secici, "_sec", side_effect=secici("uygun")),
            mock.patch.object(avan_secici, "_tek_seferde", side_effect=lambda m, r, t0: r),
            mock.patch.object(avan_secici, "_ince_agirlikla", side_effect=AssertionError("aranmamalı")),
        ):
            r = avan_secici._sec_kapisiz(m)
        self.assertEqual(r["durum"], "beyan", r)
        self.assertEqual(r["secenek"][0]["gereken"], gereken)
        ince = {"durum": "uygun", "sinama": 9}
        with (
            mock.patch.object(avan_secici, "_sec", side_effect=secici("gereken")),
            mock.patch.object(avan_secici, "_tek_seferde", side_effect=lambda m, r, t0: r),
            mock.patch.object(avan_secici, "_ince_agirlikla", return_value=ince) as arama,
        ):
            self.assertIs(avan_secici._sec_kapisiz(m), ince)
        arama.assert_called_once()


if __name__ == "__main__":
    unittest.main()
