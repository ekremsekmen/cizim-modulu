"""MAKİNE DAİRESİZDE GÖVDENİN YANI ve AĞIRLIK – ARA KİRİŞ AÇIKLIĞI ( 7 Ara, kullanıcı onayı ).

Gerçek ürün:  TK Elevator EOX ( makine dairesiz, 2:1 kabin altı, 1 m/s, ağırlık solda ) —
TK'nin herkese açık planlama sayfasında LiftDesigner motorunun ürettiği DWG'lerden ölçüldü
( 4 durak, 3.000'lik katlar ).  Ürünün ince şasesi, kabini, kapısı ve ara kirişi ofis
sabitleriyle;  halat düzlemi ( askı kaçıklığı ) ağırlık ekseninde, kasnaklar ø 180.

  · Gövde ağırlık eksenine bakan yanda ( eski kural ) ağırlığın halat bağlantısının üstüne
    düşüyordu:  "Kuyu üstünde makine ile ağırlık halat bağlantısı üst üste biniyor."
    Otomatik artık öbür yanı ( kasnağın önü ) dener;  yan formdan da seçilir.
  · EOX 1000'in planında ağırlık ile ara kiriş arası 16,5 mm:  sabit 20 mm kuralı onu
    reddediyordu — artık ofis sabiti ( agirlik_ara_kiris_boslugu, varsayılan 20 ).
"""

import unittest

from cizim import kuyu_ustu
from uclar import cizim_uclari, uygulama_istegi

_SABITLER = {
    "kasa_derinlik": 40,
    "kabin_esik_derinlik": 135,
    "kabin_pano_yan": 3,
    "sase_dikme": 23,
    "ara_kiris_en": 40,
}
_EOX = {
    "beyan_hizi": "1",
    "aski_orani": "2",
    "aski_duzeni": "Kabin altı",
    "mk_yok": True,
    "agirlik_yeri": "Sol",
    "kuyu_duvar_kalinligi": "200",
    "durak_adedi": "4",
    "seyir_mesafesi": "9",
    "kat_yukseklikleri": "3000; 3000; 3000",
    "kuyu_dibi": "1000",
    "kabin_ic_yuksekligi": "2200",
    "kapi_yuksekligi": "2000",
    "kat_kapisi_tipi": "Teleskopik Sol",
    "kabin_kasnak_capi": "180",
}
EOX_630 = {
    **_EOX,
    "beyan_yuku": "630",
    "kuyu_genisligi": "1600",
    "kuyu_derinligi": "1760",
    "son_kat_yuksekligi": "3380",
    "kabin_genisligi": "1100",
    "kabin_derinligi": "1400",
    "kapi_genisligi": "900",
    "kabin_yana_kaciklik": "90",
    "kapi_kaciklik": "80",
    "kabin_ray_arasi": "1153",
    "kabin_ray_profili": "75 x 62 x 10",
    "agirlik_ray_arasi": "748",
    "agirlik_ray_profili": "75 x 62 x 10",
    "agirlik_ray_duvar": "114",
    "agirlik_eksen_kaciklik": "180",
    "agirlik_derinligi": "140",
    "agirlik_genisligi": "728",
    "ray_kapi_arasi": "797.5",
    "aski_kaciklik_x": "180",
    "kabin_kasnak_arasi": "1012",
}
EOX_1000 = {
    **_EOX,
    "beyan_yuku": "1000",
    "kuyu_genisligi": "1600",
    "kuyu_derinligi": "2460",
    "son_kat_yuksekligi": "3380",
    "kabin_genisligi": "1100",
    "kabin_derinligi": "2100",
    "kapi_genisligi": "900",
    "kabin_yana_kaciklik": "90",
    "kapi_kaciklik": "80",
    "kabin_ray_arasi": "1153",
    "kabin_ray_profili": "89 x 62 x 15,88",
    "agirlik_ray_arasi": "938",
    "agirlik_ray_profili": "70 x 65 x 9",
    "agirlik_ray_duvar": "120",
    "agirlik_eksen_kaciklik": "208",
    "agirlik_derinligi": "150",
    "agirlik_genisligi": "918",
    "ray_kapi_arasi": "1147.5",
    "aski_kaciklik_x": "208",
}
CAKISMA = "Kuyu üstünde makine ile ağırlık halat bağlantısı üst üste biniyor."
ARA_KIRIS = "Karşı ağırlık ile kabin rayının ara kirişi arasında"


def _girdi(asansor, sabitler=None, **ek):
    a = {**asansor, **ek}
    pg = {k: a.pop(k) for k in list(a) if k in uygulama_istegi.PROJE_GENELI_ALANLAR}
    v = {"asansorler": [a], "proje_geneli": pg, "sabitler": dict(sabitler or _SABITLER), "asansor": 0}
    asansorler, ortak = uygulama_istegi.asansor_girdileri(v)
    g, hata = cizim_uclari.asansor_girdisi(asansorler, ortak, None, "", 0)
    return g, [str(h) for h in hata]


def _iletiler(Y):
    return [str(h) for h in Y.get("hata") or []]


class GovdeninYani(unittest.TestCase):
    def test_otomatik_kasnagin_onune_alir(self):
        g, hata = _girdi(EOX_630)
        self.assertIsNotNone(g, hata)
        Y = kuyu_ustu.yerlesim(g)
        self.assertNotIn(CAKISMA, _iletiler(Y))
        self.assertEqual(Y["s"], -1.0)
        #  Gövde kasnağın önünde ( kapıya doğru ), şasenin üstünde
        self.assertLess(Y["govde"][3], Y["kasnak"][1])
        self.assertGreaterEqual(Y["govde"][1], Y["sase"][1])

    def test_secilen_yan_zorlanir(self):
        g, _ = _girdi(EOX_630, makine_govde_yonu="Kasnağın arkasında")
        Y = kuyu_ustu.yerlesim(g)
        self.assertEqual(Y["s"], 1.0)
        self.assertIn(CAKISMA, _iletiler(Y))
        g, _ = _girdi(EOX_630, makine_govde_yonu="Kasnağın önünde")
        Y = kuyu_ustu.yerlesim(g)
        self.assertEqual(Y["s"], -1.0)
        self.assertNotIn(CAKISMA, _iletiler(Y))

    def test_temiz_yan_degismez(self):
        """Ağırlık eksenine bakan yan temizse Otomatik eski yerleşimi verir."""
        g, _ = _girdi(EOX_630, agirlik_eksen_kaciklik="0", aski_kaciklik_x="-200")
        g2, _ = _girdi(
            EOX_630,
            agirlik_eksen_kaciklik="0",
            aski_kaciklik_x="-200",
            makine_govde_yonu="Kasnağın arkasında",
        )
        Y, Y2 = kuyu_ustu.yerlesim(g), kuyu_ustu.yerlesim(g2)
        self.assertEqual(Y["s"], 1.0)
        self.assertEqual(Y["govde"], Y2["govde"])


class AraKirisAcikligi(unittest.TestCase):
    def test_ofis_sabiti(self):
        _, hata = _girdi(EOX_1000)
        self.assertTrue(any(ARA_KIRIS in h and "16,5" in h and "en az 20" in h for h in hata), hata)
        _, hata = _girdi(EOX_1000, sabitler={**_SABITLER, "agirlik_ara_kiris_boslugu": 15})
        self.assertFalse(any(ARA_KIRIS in h for h in hata), hata)
        _, hata = _girdi(EOX_1000, sabitler={**_SABITLER, "agirlik_ara_kiris_boslugu": 17})
        self.assertTrue(any(ARA_KIRIS in h and "en az 17" in h for h in hata), hata)


if __name__ == "__main__":
    unittest.main()
