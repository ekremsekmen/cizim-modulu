"""YANDAKİ AĞIRLIĞIN YERİ — rayı – duvar boşken.

MAKİNE DAİRESİNDE KABİNE GÖRE ( 22 Kas — "fazla yer zarar vermez" taraması ):  ağırlık duvara
yaslanıyordu:  kuyu genişleyince kabinden uzaklaşıyor, sarım açısı düşüyordu ( 630-md +400:
156,3 → 146,7°;  1275-md +400:  180 → 173,3° ).  Artık kabin rayının ara kirişinden en çok
kopru.YAN_AGIRLIK_ARA_KIRIS_AZAMI uzakta;  dar kuyuda eski yer kalır, halat geometrisi izin
vermiyorsa ( 1:1 halat aralığı < D1, 2:1 düşey halat çarpıyor ) kaymaz.

MAKİNE DAİRESİZDE HALATIN ALTINDA ( 5 Ara ):  kabin altı 2:1'de kuyu genişleyince kasnak arası
eski kurala döner;  duvara yaslı ağırlık tahrik kasnağının teğetinin dışında kalır, halat eğik
iner ( 630 kuyu 2450:  172,5 mm ).  Ağırlık yalnız o kadar kabine kayar;  kaymış düzen sorunsuz
değilse yerinde kalır ( kopru._yan_agirligi_halatin_altina ).
"""

import json
import unittest
from unittest import mock

from cizim import girdi, kopru, sabitler, sorunlu
from testler import altin_cizim
from uclar import cizim_uclari, uygulama_istegi

TASLAK = {t["kimlik"]: t for t in json.load(open("on-yuz/src/lib/taslaklar.json", encoding="utf-8"))}
#  2:1 DÜZENLERİ ( 30 Kas ):  1250-md ve 1275-md taslakları 1:1 dişliye geçti ( boş kabin ofis
#  tablosundan — 1:1'de tahrik artık geçiyor ).  Buradaki 2:1 kuralları ( kabin altında halat
#  düşey, açı 180° ) taslakların eski askısıyla sınanır:  aynı kuyu, eski 2:1 girdileri.
_ESKI_2_1 = {
    "1250-md": {
        "aski_orani": "2",
        "aski_duzeni": "Kabin altı",
        "makine_tipi": "Dişlisiz",
        "halat_capi": "6.5",
        "kasnak_belgesi": "Var",
        "halat_adedi": "8",
        "denge_zinciri": "Var",
        "motor_gucu": "7.5",
        "yan_yatak": "140",
        "agirlik_derinligi": "150",
    },
    "1275-md": {
        "aski_orani": "2",
        "halat_adedi": "7",
        "kabin_kasnak_capi": "320",
        "tahrik_kasnak_capi": "320",
        "yan_yatak": "140",
    },
}
for _k, _ek in _ESKI_2_1.items():
    _t = TASLAK[_k]
    #  1:1'le gelen alanlar düşer ( eski 2:1 taslağında yoktu )
    _a = {x: y for x, y in _t["asansor"].items() if x not in ("agirlik_paten_arasi", "tahrik_kasnak_capi")}
    TASLAK[_k + " 2:1"] = {**_t, "asansor": {**_a, **_ek}}


def _istek(kimlik, asansor_ek=None, proje_ek=None, sil=()):
    t = TASLAK[kimlik]
    a = {**t["asansor"], **{k: str(v) for k, v in (asansor_ek or {}).items()}}
    for k in sil:
        a.pop(k, None)
    return {
        "asansorler": [a],
        "proje_geneli": {**t["proje_geneli"], **{k: str(v) for k, v in (proje_ek or {}).items()}},
    }


def _girdi(v):
    asansorler, ortak = uygulama_istegi.asansor_girdileri(v)
    g, hata = cizim_uclari.asansor_girdisi(asansorler, ortak, None, "", 0)
    return g, hata


def _ara_kiris_boslugu(g):
    S = sabitler.sabitler(g.get("_cizim_sabitleri"))
    K = girdi.kabin_ve_agirlik_kutulari(g, S)
    kr = g["kabin_ray"]
    if g["agirlik"]["yeri"] == "Sağ":
        return K["agirlik"][0] - (K["kx"] + kr["arasi"] / 2.0 + kr["h"] + S["ara_kiris_en"])
    return (K["kx"] - kr["arasi"] / 2.0 - kr["h"] - S["ara_kiris_en"]) - K["agirlik"][2]


def _genis(kimlik, ek, **diger):
    t = TASLAK[kimlik]
    return _istek(
        kimlik,
        {"kuyu_genisligi": int(t["asansor"]["kuyu_genisligi"]) + ek, **diger},
        {"mk_genislik": int(t["proje_geneli"]["mk_genislik"]) + 400}
        if "mk_genislik" in t["proje_geneli"]
        else None,
    )


class YanAgirlikKabineGore(unittest.TestCase):
    def test_aci_zaten_180_ise_kaydirilmaz(self):
        """1275-md ( eski 2:1 askısıyla ):  dar kuyuda açı 180° — 33 mm kaydırmak makine konstrüksiyonunu düşürüyordu."""
        g, hata = _girdi(_istek("1275-md 2:1"))
        self.assertEqual(hata, [])
        self.assertEqual(kopru.sarim_acisi(g), 180.0)
        #  Rayı – duvar kuralın kendisi ( bloğun yarısı + 50 ):  pik döküm 150 ( 30 Kas;  eskiden 100 → 100 )
        self.assertAlmostEqual(g["agirlik"]["ray_duvar"], 125.0, places=6)

    def test_dar_kuyuda_eski_yer(self):
        """Hazır 1:1 asansörlerde açıklık zaten sınırın altında:  ağırlık yerinde."""
        for kimlik in ("630-md", "800-md", "1000-md"):
            with self.subTest(kimlik=kimlik):
                g, hata = _girdi(_istek(kimlik))
                self.assertEqual(hata, [])
                self.assertAlmostEqual(g["agirlik"]["ray_duvar"], 127.5, places=6)

    def test_genis_kuyuda_aci_korunur(self):
        for kimlik in ("630-md", "800-md", "1000-md", "1275-md"):
            taban, _ = _girdi(_istek(kimlik))
            a0 = kopru.sarim_acisi(taban)
            for ek in (200, 400):
                with self.subTest(kimlik=kimlik, ek=ek):
                    g, hata = _girdi(_genis(kimlik, ek))
                    self.assertEqual(hata, [])
                    aci = kopru.sarim_acisi(g)
                    if kimlik == "1275-md":
                        #  30 Kas:  150'lik pik döküm ağırlık dar kuyuda ara kirişe 43 mm ( sınırın
                        #  altında );  genişte sınıra ( 60 ) konur, açı 150,9 → 150,1° — sınır ölçülmüş
                        #  çizim kabulüdür, açı kuralın ( ≥ 150° ) üstünde kalır
                        self.assertGreaterEqual(aci, 150.0)
                    else:
                        self.assertGreaterEqual(aci, a0 - 0.5)
                    #  Açı zaten 180° ise kaydırılmaz ( makine kirişinin yükü değişirdi )
                    if aci < 180.0:
                        self.assertLessEqual(_ara_kiris_boslugu(g), kopru.YAN_AGIRLIK_ARA_KIRIS_AZAMI + 0.5)

    def test_iki_bir_kabin_altinda_halat_duseyde(self):
        """1250-md ( eski 2:1 kabin altı askısıyla ):  rayı – duvarı boşaltılınca kural:  her genişlikte 180°."""
        for ek in (0, 200, 400):
            with self.subTest(ek=ek):
                v = _genis("1250-md 2:1", ek)
                v["asansorler"][0].pop("agirlik_ray_duvar")
                g, hata = _girdi(v)
                self.assertEqual(hata, [])
                self.assertEqual(kopru.sarim_acisi(g), 180.0)

    def test_girilen_ray_duvar_kullanilir(self):
        """Taslağın girdiği 165 ( ofisin gerçek projesi ) kurala bırakılmaz."""
        g, _ = _girdi(_genis("1250-md", 400))
        self.assertAlmostEqual(g["agirlik"]["ray_duvar"], 165.0, places=6)

    def test_halat_carpiyorsa_kaymaz(self):
        """Örnek proje ( 2:1 kabin altı, ø240, kabin 130 kaçık ):  yaklaşınca düşey halat kabin
        rayına biniyordu ( eski aralığa dönüş "öbür teğetinden içeride" reddi verirdi ) — yer aynı."""
        asansorler, ortak = uygulama_istegi.asansor_girdileri(altin_cizim.duzenler()["örnek makine daireli"])
        g, hata = cizim_uclari.asansor_girdisi(asansorler, ortak, None, "", 0)
        self.assertFalse([h for h in hata if "teğetinden" in str(getattr(h, "metin", h))])
        self.assertGreater(_ara_kiris_boslugu(g), kopru.YAN_AGIRLIK_ARA_KIRIS_AZAMI)


def _kaymasiz(v):
    """Ağırlık halatın altına kaydırılmadan ( 5 Ara'dan önceki yer )."""
    with mock.patch.object(kopru, "_yan_agirligi_halatin_altina"):
        return _girdi(v)[0]


class YanAgirlikHalatinAltinda(unittest.TestCase):
    """Makine dairesiz, kabin altı 2:1, ağırlık rayı – duvar boş ( MRL taslakları )."""

    def test_taslak_kuyusunda_yer_degismez(self):
        """Taslakların kuyusunda halat zaten düz iner:  ağırlık yerinde ( 1250'nin rayı –
        duvarı girilmiş )."""
        for kimlik in ("630", "800", "1000", "1250", "1275"):
            with self.subTest(kimlik=kimlik):
                g, hata = _girdi(_istek(kimlik))
                self.assertEqual(hata, [])
                self.assertEqual(kopru.sarim_acisi(g), 180.0)
                self.assertAlmostEqual(
                    g["agirlik"]["ray_duvar"], _kaymasiz(_istek(kimlik))["agirlik"]["ray_duvar"], places=6
                )

    def test_genis_kuyuda_halat_duz_iner(self):
        """Kuyu genişleyince kaymasız ağırlıkta halat eğik iner ( sapma );  ağırlık kabine
        kayar, halat düz, α 180°.  1275 +200'de kasnak arası halatı zaten düşey indirir:  yer
        aynı."""
        for kimlik, yerler in (
            ("630", ("Sağ", "Sol")),
            ("800", ("Sağ", "Sol")),
            ("1000", ("Sağ", "Sol")),
            ("1275", ("Sol",)),
        ):
            for yer in yerler:
                taban = _girdi(_istek(kimlik, {"agirlik_yeri": yer}))[0]["agirlik"]["ray_duvar"]
                for ek in (200, 400):
                    with self.subTest(kimlik=kimlik, yer=yer, ek=ek):
                        v = _genis(kimlik, ek, agirlik_yeri=yer)
                        g, hata = _girdi(v)
                        self.assertEqual(hata, [])
                        self.assertFalse(kopru.halat_sapmali(g))
                        self.assertEqual(kopru.sarim_acisi(g), 180.0)
                        if (kimlik, ek) == ("1275", 200):
                            self.assertAlmostEqual(g["agirlik"]["ray_duvar"], taban, places=6)
                        else:
                            self.assertTrue(kopru.halat_sapmali(_kaymasiz(v)))
                            self.assertGreater(g["agirlik"]["ray_duvar"], taban)

    def test_girilen_ray_duvar_korunur(self):
        """Girilen rayı – duvar kurala bırakılmaz:  630 kuyu 2450'de 127,5 girilince halat eğik
        iner ( hesap ofis kabulüyle — test_kopru.test_mrl_halat_sapmasinda_ofis_kabulu_180 )."""
        g, hata = _girdi(_istek("630", {"kuyu_genisligi": 2450, "agirlik_ray_duvar": 127.5}))
        self.assertEqual(hata, [])
        self.assertAlmostEqual(g["agirlik"]["ray_duvar"], 127.5, places=6)
        self.assertTrue(kopru.halat_sapmali(g))

    def test_sorun_varsa_yerinde_kalir(self):
        """Kaymış düzenin bir sorunu varsa ( kuyu planı, kabin üstü, kuyu dibi, kuyu üstü,
        düşey kesitler ) ağırlık yerinde kalır:  kayma yeni sorun açamaz."""
        v = _genis("630", 400)
        with mock.patch.object(kopru, "_agirliga_bagli_sorunlar", return_value={"sorun"}):
            g, _ = _girdi(v)
        self.assertAlmostEqual(g["agirlik"]["ray_duvar"], _kaymasiz(v)["agirlik"]["ray_duvar"], places=6)
        self.assertTrue(kopru.halat_sapmali(g))

    def test_karar_sorunlu_kipten_bagimsiz(self):
        """Ekranın sorunlu kipinde de ağırlık hesaptaki ve sorun listesindeki yerde.  Sığ kuyu
        dibinde ( -1,15:  sığınma sorunları ) kaymaz, sorun giderilince ( -1,60 ) kayar."""
        for dip in ("-1,60", "-1,15"):
            with self.subTest(dip=dip):
                v = _genis("630", 400, kuyu_dibi_kotu=dip)
                g, hata = _girdi(v)
                with sorunlu.kip():
                    gk, _ = _girdi(_genis("630", 400, kuyu_dibi_kotu=dip))
                self.assertAlmostEqual(gk["agirlik"]["ray_duvar"], g["agirlik"]["ray_duvar"], places=6)
                eski = _kaymasiz(v)["agirlik"]["ray_duvar"]
                if dip == "-1,15":
                    self.assertTrue([h for h in hata if "Sığınma" in str(h)])
                    self.assertAlmostEqual(g["agirlik"]["ray_duvar"], eski, places=6)
                else:
                    self.assertEqual(hata, [])
                    self.assertGreater(g["agirlik"]["ray_duvar"], eski)


if __name__ == "__main__":
    unittest.main()
