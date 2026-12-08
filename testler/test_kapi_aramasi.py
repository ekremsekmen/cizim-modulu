# -*- coding: utf-8 -*-
"""AYNI AİLEDE KAPI ARAMASI ( 8 Ara — seçici algoritma planı;  kullanıcı:  "düğmeyle isteğe bağlı",
"yalnız aynı aile" ).  Arama yapmaz:  seçimin kendisi ( _sec, _tek_seferde ) sahtedir — burada
sınanan, kapıların sırası, kararın kuralı ( sonuç bugünkünden kötü olamaz ) ve bulunan tipin kartta
saklanmasıdır ( avan_cizimi._kapi_beyani ).  Gerçek seçimdeki etkisi ölçümle:
cikti/devir/SECICI_ALGORITMA_PLANI.md."""

import unittest
from unittest import mock

from uclar import avan_cizimi, avan_secici

PAKET = avan_secici.paketler()[(2000, True)]


def _m(**ek):
    return {"beyan_yuku": 2000, "mk_yok": True, "kat_kapisi_tipi": "Teleskopik 3 Kanat Sol", **ek}


def _gereken(artis, kapi, n=1):
    g = [{"anahtar": "kuyu_genisligi", "eski": 2000, "yeni": 2000 + artis, "etiket": "", "sebep": ""}]
    if n == 2:
        g.append({"anahtar": "kuyu_derinligi", "eski": 2000, "yeni": 2000 + artis, "etiket": "", "sebep": ""})
    return {
        "durum": "gereken",
        "gereken": g,
        "istek": {"asansorler": [{"kat_kapisi_tipi": kapi}]},
        "sinama": 1,
        "sure": 0,
    }


class AileKapilari(unittest.TestCase):
    def test_sira_ve_aile(self):
        self.assertEqual(
            avan_secici.aile_kapilari("Teleskopik 3 Kanat Sol"),
            ["Teleskopik 3 Kanat Sol", "Teleskopik 3 Kanat Sağ", "Teleskopik Sol", "Teleskopik Sağ"],
        )
        self.assertEqual(
            avan_secici.aile_kapilari("Otomatik Merkezi"), ["Otomatik Merkezi", "Otomatik Merkezi 4 Kanat"]
        )
        #  Elle açılan aranmaz
        self.assertEqual(avan_secici.aile_kapilari("Manuel Sağ"), [])


class Karar(unittest.TestCase):
    """_obur_kapilarla:  seçim ( _sec ) ve doğrulama ( _tek_seferde ) kapıya göre sahte."""

    def kos(self, sonuclar, dogrulanan=None, r=None):
        denenen = []

        def sec(m, taban=None, sinir=None):
            denenen.append(m["kat_kapisi_tipi"])
            return sonuclar[m["kat_kapisi_tipi"]]

        def tek(m, r2, t0):
            return (dogrulanan or {}).get(m["kat_kapisi_tipi"], r2)

        with mock.patch.object(avan_secici, "paketler", return_value={(2000, True): PAKET}):
            with (
                mock.patch.object(avan_secici, "_sec", side_effect=sec),
                mock.patch.object(avan_secici, "_tek_seferde", side_effect=tek),
            ):
                sonuc = avan_secici._obur_kapilarla(_m(), r or _gereken(10, "Teleskopik 3 Kanat Sol"), 0)
        return sonuc, denenen

    def test_oldugu_gibi_sigan_secilir_ve_durulur(self):
        sonuc, denenen = self.kos(
            {
                "Teleskopik 3 Kanat Sağ": _gereken(10, "Teleskopik 3 Kanat Sağ"),
                "Teleskopik Sol": {"durum": "uygun", "sinama": 1, "istek": {}},
            }
        )
        self.assertEqual(
            (sonuc["durum"], sonuc["kapi_aramasi"], sonuc["kapi_tipi_secimi"]),
            ("uygun", "bulundu", "Teleskopik Sol"),
        )
        #  Uygun bulununca sıradaki ( Teleskopik Sağ ) denenmez;  bugünkünün kapısı da denenmez
        self.assertEqual(denenen, ["Teleskopik 3 Kanat Sağ", "Teleskopik Sol"])

    def test_esit_ya_da_buyuk_istek_bugunkunu_birakmaz(self):
        sonuc, _ = self.kos(
            {
                "Teleskopik 3 Kanat Sağ": _gereken(10, "Teleskopik 3 Kanat Sağ"),
                "Teleskopik Sol": _gereken(200, "Teleskopik Sol"),
                "Teleskopik Sağ": {"durum": "sigmaz", "sinama": 1},
            }
        )
        self.assertEqual((sonuc["kapi_aramasi"], sonuc["gereken"][0]["yeni"]), ("yok", 2010))
        self.assertNotIn("kapi_tipi_secimi", sonuc)

    def test_az_isteyen_dogrulanir_dogrulanamazsa_siradaki(self):
        bugun = _gereken(300, "Teleskopik 3 Kanat Sol", n=2)
        sonuc, _ = self.kos(
            {
                "Teleskopik 3 Kanat Sağ": _gereken(400, "Teleskopik 3 Kanat Sağ"),
                "Teleskopik Sol": _gereken(50, "Teleskopik Sol"),
                "Teleskopik Sağ": _gereken(90, "Teleskopik Sağ"),
            },
            #  En küçüğün ( Sol, +50 ) doğrulaması iki ölçüye çıkıyor:  bugünkünden iyi değil
            dogrulanan={"Teleskopik Sol": _gereken(320, "Teleskopik Sol", n=2)},
            r=bugun,
        )
        self.assertEqual((sonuc["kapi_aramasi"], sonuc["kapi_tipi_secimi"]), ("bulundu", "Teleskopik Sağ"))
        self.assertEqual(avan_secici._bedel(sonuc["gereken"]), (1, 90))

    def test_sure_dolarsa_bugunku(self):
        bugun = _gereken(10, "Teleskopik 3 Kanat Sol")

        def sec(m, taban=None, sinir=None):
            raise avan_secici.Kesildi("sure")

        with mock.patch.object(avan_secici, "_sec", side_effect=sec):
            sonuc = avan_secici._obur_kapilarla(_m(), bugun, 0)
        self.assertEqual((sonuc["kapi_aramasi"], sonuc["gereken"]), ("yarim", bugun["gereken"]))
        with mock.patch.object(
            avan_secici,
            "_sec",
            side_effect=lambda *a, **k: (_ for _ in ()).throw(avan_secici.Kesildi("iptal")),
        ):
            with self.assertRaises(avan_secici.Kesildi):
                avan_secici._obur_kapilarla(_m(), bugun, 0)

    def test_gereken_degilse_aranmaz(self):
        r = {"durum": "uygun", "sinama": 1}
        with mock.patch.object(avan_secici, "_sec") as sec:
            self.assertIs(avan_secici._obur_kapilarla(_m(), r, 0), r)
        sec.assert_not_called()


class Kartta(unittest.TestCase):
    """Bulunan tip kartın elle ayarında ( cizim_ayarlari ) durur;  aile trafikle aynı kaldıkça."""

    def test_aile_ayniysa_ayardaki_tip(self):
        a = {"kapi_tipi": "Teleskopik Otomatik", "cizim_ayarlari": "kat_kapisi_tipi=Teleskopik Sağ"}
        self.assertEqual(
            avan_cizimi._kapi_beyani(a, {"asansor": PAKET["asansor"]})["kat_kapisi_tipi"], "Teleskopik Sağ"
        )
        self.assertEqual(
            [x["anahtar"] for x in avan_cizimi.ayar_adlari(a)],
            ["kat_kapisi_tipi"],
        )
        #  Seçicinin elle ayarına girmez ( beyandır )
        self.assertNotIn("kat_kapisi_tipi", avan_secici.ayarlar({"ayar": avan_cizimi.kart_ayarlari(a)}))

    def test_aile_degisince_yok_sayilir(self):
        a = {"kapi_tipi": "Merkezden Açılan Oto.", "cizim_ayarlari": "kat_kapisi_tipi=Teleskopik Sağ"}
        self.assertEqual(
            avan_cizimi._kapi_beyani(a, {"asansor": PAKET["asansor"]})["kat_kapisi_tipi"], "Otomatik Merkezi"
        )


if __name__ == "__main__":
    unittest.main()
