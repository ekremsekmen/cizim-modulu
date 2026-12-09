"""KORKULUĞUN ÇEVRESİNDEKİ TAVAN PARÇALARI ( 23–24 Kas ) — TS EN 81-20 m.5.2.5.7.2 c · Şekil 5 ve
m.5.4.7.4 d;  revizyon kutusu m.5.4.8 a.

Gerekçe ( cikti/arastirma/KUYU_USTU.md ):
  · Şekil 5'in 0,40 m'si izdüşümün İÇİNDE, küpeştenin kabin tarafındadır:  orada küpeştenin tepesiyle
    tavan parçası arası düşey en az 0,30 m;
  · küpeştenin öbür yanındaki parçaya 0,10 m açıklık yeter — parça küpeştenin tepesinden alçaktaysa
    yatay ( m.5.4.7.4 d ).  Eskiden korkuluğun 0,40 m DIŞINA dek düşey açıklık aranıyordu;
    izdüşüme birkaç mm değen ama küpeştenin dışında kalan parça da 0,30 istiyordu;
  · revizyon kutusu korkulukların içindedir:  küpeştenin dışındaki tavan parçası ona ölçülmez;
  · ( 24 Kas ) küpeşte tavana asılı parçalardan da içeri alınır ( m.5.4.7.4 c · d — en çok 0,15 m ):
    korkuluk yerinde açıklığı sağlamıyorsa sorunu çözen en az kadar;  yükseklik yeniden ( 0,70 /
    1,10 ), kabin üstünde yeni sorun açmamalı.
Kural yalnız gevşetir:  eskiden kurulan her düzen yine kurulur.
Regülatör ve gergi yerinde kalır:  halat seçilen kabin rayının ekseninde iner, gergi tam altındadır
( LiftDesigner 4815-6'nın kuyu üstü ve kuyu dibi planlarında da ikisi aynı düşeyde ).  24 Kas:
regülatörü duvara kaydırmak gergiyi raydan koparıyordu, yapılmadı.  Gövdenin kabine girişi kasnak
çapının ailesinden ( parcalar.regulator_ailesi ):  standart düzende Ø300 ( varsayılan, R6 ) 36 mm,
Ø240 / Ø200 ( R5 ) 5 mm."""

import copy
import unittest
from unittest import mock

from cizim import dusey
from cizim import girdi
from cizim import kabin_ustu
from cizim import kuyu_dibi
from cizim import kuyu_ustu
from cizim import sorunlu
from temel import kutu_merkezi, ortusur
from testler import altin_cizim
from testler import gercek_projeler
from testler.test_yerlesim_saglamligi import duzen_girdisi, standart_istek


def _standart(Q, yer="Sağ", mrl=True, **ek):
    """Standart düzen:  kuyu kabinden 950 geniş;  kabin 2.100, kapı 2.000, 1 m/s."""
    return standart_istek(Q, mrl, yer, kabin_ic_yuksekligi=2100, kapi_yuksekligi=2000, beyan_hizi=1.0, **ek)


def _gercek(ad, **ek):
    return gercek_projeler.istek(ad, **ek)


def _g(v):
    g, _A, hata = duzen_girdisi(copy.deepcopy(v))
    assert g is not None, hata
    return g


def _dusey(v):
    with sorunlu.kip():
        return dusey.yerlesim(_g(v))


def _ust_kirilan(d):
    """Kuyu üstünün sağlanmayan açıklıkları:  { ad:  ( değer, asgari, madde ) }."""
    return {k: x for k, x in d["ust_aciklik"].items() if x[0] < x[1] - 1e-9}


class RegulatorYerinde(unittest.TestCase):
    def test_gergi_regulatorun_tam_altinda(self):
        #  Halat düşey iner:  gergi kasnağı regülatör halatının tam altında ( LiftDesigner 4815-6:
        #  regülatör kasnağı duvardan ~125, gergi ~138 mm — ikisi de ray ekseninde )
        for v in (_standart(630, "Sağ"), _standart(1000, "Sol"), _gercek("4815-6"), _gercek("1250 KG")):
            g = _g(v)
            Y, KD = kuyu_ustu.yerlesim(g), kuyu_dibi.yerlesim(g)
            with self.subTest(kuyu=g["kuyu"]["genislik"]):
                self.assertAlmostEqual(kutu_merkezi(KD["gergi"])[0], Y["rgx"], places=6)


def _ornek(**ek):
    """Ön yüzün örnek projesi ( gerçek BAR 2515 — ornek.ts ), alanları değişmiş."""
    a = dict(gercek_projeler.ornek_proje(), **{k: str(v) for k, v in ek.items()})
    return {"asansorler": [a], "proje_geneli": {}, "sabitler": {}, "asansor": 0}


def _yerinde(g, S, tavan, kenarlar, ust, kur):
    """kabin_ustu._asili_parcalardan_iceri'nin yerine:  küpeşte tavana asılı parçalardan içeri
    alınmaz ( 24 Kas'a dek böyleydi )."""
    return kenarlar, ust


class KorkulukKurali(unittest.TestCase):
    def test_standart_duzende_en_az_son_kat(self):
        #  Küpeşte tavana asılı parçalardan da içeri alınır ( 24 Kas — m.5.4.7.4 c · d ):  sol küpeşte
        #  15 → 39 mm ( korkuluk 0,70 m kalır:  460 + 39 ≤ 500 ).  Regülatörün gövdesi ( Ø300 R6
        #  izdüşüme 36 mm, Ø240 R5 5 mm girer ) küpeştenin dışında kalır;  bağlayan dışarıdaki kabin
        #  halat bağlantısı ( 645 mm sarkar ):  küpeştenin tepesinden en kısa uzaklık 0,10 m — iki
        #  çapta da 3.875.  Altında Ø300'de regülatör yine içeride ( dışarı almak için küpeşte –
        #  duvar 0,50'yi aşar, 1,10 m'lik korkuluğa kuyu tavanı yetmez ):  0,30;  Ø240'ta bağlantı
        #  dışarıda:  0,10.  Eskiden Ø300 4.065, Ø240 3.880 ( 23 Kas'a dek ikisi de 4.080 ).
        for Q in (630, 1000):
            for cap, asgari in ((300, 300.0), (240, 100.0)):
                with self.subTest(Q=Q, kasnak=cap):
                    d = _dusey(_standart(Q, son_kat_yuksekligi=3875, reg_kasnak_capi=cap))
                    self.assertEqual(_ust_kirilan(d), {})
                    sol = d["KU"]["kenarlar"]["Sol"]
                    self.assertEqual((sol["iceri"], sol["yukseklik"], sol.get("asili")), (39.0, 700.0, True))
                    d = _dusey(_standart(Q, son_kat_yuksekligi=3875 - 20, reg_kasnak_capi=cap))
                    kirilan = _ust_kirilan(d)
                    self.assertIn("korkuluk", kirilan)
                    self.assertEqual(kirilan["korkuluk"][1], asgari)
                    if cap == 300:  # çözemiyor:  küpeşte kuyudaki parçalara göre yerinde
                        sol = d["KU"]["kenarlar"]["Sol"]
                        self.assertEqual((sol["iceri"], sol.get("asili")), (15.0, None))

    def test_yerinde_saglayan_korkuluk_kipirdamaz(self):
        #  Yalnız gevşetir:  korkuluk yerinde sağlıyorsa küpeşte kuyudaki parçalara göre kalır
        #  ( 4.065:  24 Kas'tan önceki sınır )
        for v in (_standart(1000, son_kat_yuksekligi=4065), _ornek()):
            d = _dusey(v)
            with self.subTest(kuyu=d["KU"]["tavan"]):
                self.assertEqual(_ust_kirilan(d), {})
                self.assertFalse(any(k.get("asili") for k in d["KU"]["kenarlar"].values()))

    def test_ornek_projede_kupeste_regulatorden_iceri_alinir(self):
        #  Kuyu 2.400:  sağ boşluk 525 > 500, sağdaki korkuluk 1,10 m;  regülatör küpeştenin 9 mm
        #  yanında, tepesinden alçakta ( m.5.4.7.4 d ).  Montajcı küpeşteyi 91 mm içeri alır
        #  ( ≤ 0,15 m — m.5.4.7.4 c ):  çizim kurulur ( 24 Kas'a dek "9 mm < 100 mm" ile reddedilirdi ).
        #  İçeri alma ölçüsü sebebini söyler ( regülatör kabin üstü planında çizilmez ).
        g = _g(_ornek(kuyu_genisligi=2400))
        d = _dusey(_ornek(kuyu_genisligi=2400))
        sag = d["KU"]["kenarlar"]["Sağ"]
        self.assertEqual((sag["iceri"], sag["yukseklik"], sag.get("asili")), (91.0, 1100.0, True))
        self.assertEqual(dusey.dogrula(g), [])
        olcu = [el for el in kabin_ustu.ciz(g) if el["tip"] == "olcu" and el.get("metin") == "91"]
        self.assertEqual(len(olcu), 1)
        self.assertIn("tavana asılı parça", olcu[0]["kural"])
        #  Revizyon kutusunun alanı ( korkulukların içi ) küpeşteyle daralır
        self.assertEqual(kabin_ustu.korkuluklarin_ici(d["KU"])[2], d["KU"]["tavan"][2] - 91.0)

    def test_yanindaki_parcanin_iletisi(self):
        #  m.5.4.7.4 d:  engel korkuluğun yanındaki parça, açıklık yatay ( ad iki noktadan sonra:  kimlik sabit )
        #  ( 24 Kas'a dek "Korkuluk – kuyu tavanı:  9 mm < 100 mm" ).  Küpeşte yerinde kalsaydı:
        with mock.patch.object(kabin_ustu, "_asili_parcalardan_iceri", _yerinde):
            hata = dusey.dogrula(_g(_ornek(kuyu_genisligi=2400)))
        self.assertEqual(
            hata,
            [
                "Korkuluk – tavan parçası:  regülatör yanında, yatay 9 mm < 100 mm  ( TS EN 81-20 m.5.4.7.4 d )."
            ],
        )
        self.assertEqual(set(hata[0].parcalar), {"korkuluk", "regulator"})

    def test_korkuluk_yanindaki_parca_yatay_olculur(self):
        #  1250 KG:  makine şasesi korkuluğun 175 mm yanında, tepesinden alçakta — m.5.4.7.4 d
        #  ( yatay ≥ 0,10 ) sağlanır;  eskiden düşey −348 < 100 ret sebebiydi
        d = _dusey(_gercek("1250 KG"))
        self.assertEqual(d["ust_engel"]["korkuluk"][1], "kuyu tavanı")

    def test_arkadaki_agirlikta_parca_kabinin_ustunde_0_30(self):
        #  Arkadaki ağırlıkta halat kabin üstü kasnağa iner:  makine şasesi kabinin üstünde,
        #  korkuluğun 0,40 m içinde — 0,30 m aranır ( program haklı:  K106 · K408 · 12495-18 ).
        #  Ø240:  regülatör küpeştenin dışında, en yakın parça şase ( Ø300'de regülatör içeride,
        #  ona da 0,30 )
        v = copy.deepcopy(altin_cizim.duzenler()["1275 Arka 2:1 MRL"])
        v["asansorler"][0]["reg_kasnak_capi"] = 240
        d = _dusey(v)
        self.assertEqual(d["ust_aciklik"]["korkuluk"][1], 300.0)
        self.assertEqual(d["ust_engel"]["korkuluk"][1], "sase")

    def test_revizyon_kutusu_korkuluklarin_icinde(self):
        #  Kutu korkulukların içinde ( m.5.4.8 a ):  küpeştenin dışındaki tavan parçası ona ölçülmez.
        #  Ø240:  regülatörün gövdesi izdüşüme 5 mm girer ( x 460 – 465 ), küpeşte x 475 — eskiden
        #  revizyon kutusu ona ölçülüyordu
        d = _dusey(_standart(630, reg_kasnak_capi=240))
        ic = kabin_ustu.korkuluklarin_ici(d["KU"])
        t = d["KU"]["tavan"]
        self.assertTrue(t[0] <= ic[0] < ic[2] <= t[2] and t[1] <= ic[1] < ic[3] <= t[3])
        self.assertEqual(d["ust_engel"]["revizyon"][1], "kuyu tavanı")


class UcLevhasi(unittest.TestCase):
    """30 Kas:  yandaki ağırlıkta duvardan duvara kirişlerin arasında regülatörün duvara giden
    ayağı, kirişlerin ucundaki 10 mm levhanın içinden duvara geçiyordu — hiçbir denetim söylemiyordu.
    Ayak levhanın yüzünde biter ( levhanın arkası duvar );  levhaya giren parça sorun olur."""

    def _yerlesim(self, Q, yer, reg):
        v = _standart(Q, yer, makine_raya_biniyor="Bina yapısına", regulator_yani=reg)
        g, _A, _h = duzen_girdisi(v)
        return g, kuyu_ustu.yerlesim(g)

    def test_ayak_levhanin_yuzunde_biter(self):
        for Q, yer, reg in ((800, "Sol", "Sağ"), (800, "Sağ", "Sol"), (1600, "Sol", "Sağ")):
            with self.subTest(Q=Q, yer=yer, reg=reg):
                g, Y = self._yerlesim(Q, yer, reg)
                self.assertEqual(Y["kiris_yonu"], "x")
                lev = kuyu_ustu.uc_levhalari(Y["sase"], Y["yan_yatak"]["b"], "x")
                ayak = Y["reg_ayak"]
                self.assertFalse(any(ortusur(ayak, l) for l in lev))
                G = g["kuyu"]["genislik"]
                self.assertEqual(ayak[2] if reg == "Sağ" else ayak[0], G - 10.0 if reg == "Sağ" else 10.0)
                self.assertFalse([s for s in Y["hata"] if "uç levhası" in s])

    def test_levhaya_giren_parca_sorun(self):
        with mock.patch.object(kuyu_ustu, "_ayak_levhada", lambda ayak, _l: ayak):
            _g, Y = self._yerlesim(800, "Sağ", "Sol")
        self.assertTrue([s for s in Y["hata"] if "uç levhası" in s])


class TahrikKasnagininHalati(unittest.TestCase):
    """KUYU ÜSTÜNDEN İNEN HALAT DUVARA HALAT PAYINDAN YAKIN İNMEZ ( girdi.HALAT_PAYI — kullanıcı
    kararı 15 Eki;  kuyu_ustu._halat_duvar_hatalari ).  6 Ara ( gece A/74 ):  1600 kg MRL, ağırlık
    sağda, ø300 tahrik kasnağı — kasnağın ağırlık tarafındaki teğeti duvara 2 mm kalıyordu, oradan
    inen halat betona giriyordu.  8 Ara ( gece A/1971, A/1645 ):  halat yarım çapıyla kuyunun
    içindeydi ama ekseni duvara 15 / 10 mm — çizimdeki halat ( ø 40 ) betondaydı.

    9 Ara:  üçünde de kabin kasnakları arası boştu;  programın seçtiği aralık ( eski kural kabin
    genişliği + 30 ) halatı duvara yaklaştırıyordu.  Boşsa program aralığı daraltır
    ( kopru._halati_duvardan_uzaklastir );  girilmişse dokunmaz, kural reddeder."""

    VERI = {
        "asansorler": [
            {
                "beyan_yuku": 1600,
                "kabin_genisligi": 1690,
                "kabin_derinligi": 2400,
                "kapi_genisligi": 1100,
                "kuyu_genisligi": 2350,
                "kuyu_derinligi": 2850,
                "agirlik_yeri": "Sağ",
                "kat_kapisi_tipi": "Teleskopik Sağ",
                "agirlik_tampon_baba": 390,
                "tahrik_kasnak_capi": 300,
                "kuyu_duvar_sag": 200,
            }
        ],
        "proje_geneli": {"mk_yok": True},
        "sabitler": {},
        "asansor": 0,
    }

    #  Eski kuralın aralığı ( kabin genişliği 1.690 + 30 ) GİRİLMİŞ:  program daraltmaz
    ELLE = {"kabin_kasnak_arasi": 1720}

    def _girdi(self, **degisen):
        v = copy.deepcopy(self.VERI)
        v["asansorler"][0].update(degisen)
        g, _A, _h = duzen_girdisi(v)
        return g

    def _halat_hatalari(self, **degisen):
        g = self._girdi(**{**self.ELLE, **degisen})
        return [str(h) for h in kuyu_ustu.yerlesim(g)["hata"] if "duvara çok yakın" in str(h)]

    def test_halat_duvara_girmez(self):
        import json

        from uclar import cizim_uclari

        v = copy.deepcopy(self.VERI)
        v["asansorler"][0].update(self.ELLE)
        y = json.loads(cizim_uclari.api_cizimler(v).body)
        self.assertFalse(y["aktif"])
        self.assertTrue(
            any("tahrik kasnağının ağırlık tarafından inen halat duvara çok yakın" in h for h in y["hata"]),
            y["hata"],
        )

    def test_bos_aralikta_program_daraltir(self):
        """Aralık boş:  eksiğin ( 21,25 ) iki katı daralır, tam mm'ye aşağı — 1.720 → 1.677.
        Halat duvardan 20 mm'den 0,25 mm fazla uzak, çizim kurulur."""
        import json

        from uclar import cizim_uclari

        y = json.loads(cizim_uclari.api_cizimler(copy.deepcopy(self.VERI)).body)
        self.assertTrue(y["aktif"], y.get("hata"))
        g = self._girdi()
        self.assertEqual(g["aski"]["kasnak_arasi"], 1677.0)
        ad, _p, z = kuyu_ustu._halat_zarflari(g, kuyu_ustu.yerlesim(g))[1]
        self.assertIn("ağırlık tarafından", ad)
        self.assertAlmostEqual(g["kuyu"]["genislik"] - z[2], 0.25)

    def test_daralma_kabin_panosuna_yaklasmaz(self):
        """Halat kabinin panosuna 20 mm'den yaklaşacaksa daralmaz ( düşey inişin sınırı —
        kopru._dusey_kasnak_arasi ):  ø 378'de 1.521 ( halat panodan 20,5 ), ø 380'de 1.517
        gerekirdi ( 18,5 ) — eski aralık kalır, kural reddeder."""
        g = self._girdi(tahrik_kasnak_capi=378)
        self.assertEqual(g["aski"]["kasnak_arasi"], 1521.0)
        self.assertEqual([h for h in kuyu_ustu.yerlesim(g)["hata"] if "duvara çok yakın" in str(h)], [])
        g = self._girdi(tahrik_kasnak_capi=380)
        self.assertEqual(g["aski"]["kasnak_arasi"], 1720.0)
        self.assertTrue([h for h in kuyu_ustu.yerlesim(g)["hata"] if "duvara çok yakın" in str(h)])

    def test_halat_payi_sinirda(self):
        """Aralık girilmiş.  Teğet duvara 2 mm:  demetin yüzü duvarın 1,25 mm içinde, 20 mm pay
        için 21,25 eksik ( iletide 21,2 ).  Kasnak 21 mm küçülünce yine yakın, 22 mm küçülünce değil."""
        h = self._halat_hatalari()
        self.assertEqual(len(h), 1, h)
        self.assertIn("en az 20 mm ( halat payı ) kalmalı, 21,2 mm eksik", h[0])
        self.assertEqual(len(self._halat_hatalari(tahrik_kasnak_capi=279)), 1)
        self.assertEqual(self._halat_hatalari(tahrik_kasnak_capi=278), [])

    def test_alti_halatin_zarfi(self):
        """Tahrik kasnağının iki yanı, iki bağlantı ve regülatörün iki yanı — yandaki ve arkadaki
        ağırlıkta:  zarfın ortası halatın yeri, enine halat payı + yarım çap."""
        for yer in ("Sağ", "Sol", "Arka"):
            v = _standart(1000, yer)
            if yer == "Arka":
                v["asansorler"][0]["kuyu_derinligi"] = 2100
            g, _A, _h = duzen_girdisi(v)
            Y = kuyu_ustu.yerlesim(g)
            y0, rk = Y["halatlar"][0][1], Y["reg_kasnak"]
            rx = (rk[0] + rk[2]) / 2.0
            noktalar = [
                Y.get("kabin_inis") or (Y["yakin"], y0),
                Y["ag_dusus"],
                Y["ag_teget2"],
                Y.get("kabin_baglanti_nokta") or (Y["uzak"], y0),
                (rx, rk[1]),
                (rx, rk[3]),
            ]
            yaricap = [g["aski"]["halat_capi"] / 2.0] * 4 + [g["kuyu_dibi"]["regulator_halat_capi"] / 2.0] * 2
            zarflar = kuyu_ustu._halat_zarflari(g, Y)
            with self.subTest(yer=yer):
                self.assertEqual(Y["hata"], [])
                self.assertEqual(len(zarflar), 6)
                for (ad, _p, z), nokta, r in zip(zarflar, noktalar, yaricap):
                    for a, b in zip(kutu_merkezi(z), nokta):
                        self.assertAlmostEqual(a, b, msg=ad)
                    self.assertAlmostEqual(min(z[2] - z[0], z[3] - z[1]) / 2.0, girdi.HALAT_PAYI + r, msg=ad)


if __name__ == "__main__":
    unittest.main()
