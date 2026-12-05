"""YERLEŞİMİN SAĞLAMLIĞI — standart asansörler formun varsayılan çizim
ayarlarıyla çizilir;  çizim yalnız gerçek bir engel varsa reddeder.

Program denetiminde ( 29 Eyl 2026 ) varsayılan çizim ayarlarıyla standart 72
düzenin yalnız 22'si çiziliyordu:  sığınma alanı kabin kasnağının köşesine
giriyordu, merdiven yalnız yan duvara konuyordu, kasnaklar arası halatı ray
ara kirişinin dibine koyuyordu, regülatör gergisi küçük kuyuda raya iniyordu.
Kalan retler gerçektir:  kabin üstü askı daha yüksek son kat ister, 900 ×
1.000 kabinin tavanına 1:1 bağlantıyla çömelme alanı sığmaz."""

import json
import os
import unittest
from unittest import mock

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

from uclar import cizim_uclari
from cizim import arka_aski
from cizim import hareketli
from cizim import kabin_ustu
from cizim import kopru
from cizim import kuyu_dibi
from cizim import kuyu_ustu
from cizim import parca_kotlari
from motor.uygulama import uygulama_girdisi
from tasarim import alanlar

#  ISO 4190 / TS EN 81-20 Çizelge 6'ya uygun kabinler, kuyu kabinden 950 geniş,
#  450 derin ( formun varsayılanı gibi ), kapı yüke göre.
KABIN = {
    320: (900, 1000, 800),
    450: (1000, 1250, 800),
    630: (1100, 1400, 800),
    800: (1350, 1400, 900),
    1000: (1100, 2100, 900),
    1275: (2000, 1400, 1100),
    1600: (1400, 2400, 1100),
    2000: (1500, 2700, 1300),
    2500: (1800, 2700, 1400),
}


def standart_istek(Q, mrl=True, yer="Sağ", **ek):
    kg, kd, dw = KABIN[Q]
    #  KAPI KARŞI AĞIRLIĞIN TERSİNE AÇILIR ( 2 Eki ):  bu kuyularda yandaki
    #  ağırlığın ön rayı ön duvara yakındır;  ağırlığa doğru açılan kapının
    #  kabin kapısı cebi ( kabinle yürür ) rayın konsoluna ve ara kirişe çarpar
    #  ( 26 düzenin 23'ünde ).  1.300 ve 1.400'lük kapılar 3 ya da 4 kanatlıdır:
    #  2 kanatlının cebi ( kapının yarısı + 30 ) iki yanda da sığmaz ( Fermator
    #  T3 · C4 );  ağırlık arkadaysa 4 kanatlı merkezi.
    kanat = " 3 Kanat" if dw >= 1300 else ""
    ek.setdefault(
        "kat_kapisi_tipi",
        {"Sol": f"Teleskopik{kanat} Sağ", "Sağ": f"Teleskopik{kanat} Sol"}.get(
            yer, "Otomatik Merkezi 4 Kanat" if dw >= 1300 else "Teleskopik Sol"
        ),
    )
    a = dict(
        beyan_yuku=Q,
        kabin_genisligi=kg,
        kabin_derinligi=kd,
        kapi_genisligi=dw,
        kuyu_genisligi=kg + 950,
        kuyu_derinligi=kd + 450,
        agirlik_yeri=yer,
        **ek,
    )
    pg = {"mk_yok": mrl}
    if not mrl:
        pg.update(mk_uzunluk=max(3800, kd + 2000), mk_genislik=max(2600, kg + 1200))
    return {"asansorler": [a], "proje_geneli": pg, "sabitler": {}, "asansor": 0}


def _kot(mm):
    if mm == 0:
        return "±0,00"
    return (f"{mm / 1000:+.3f}" if mm % 10 else f"{mm / 1000:+.2f}").replace(".", ",")


def kotla(v, i=0, kayma=0):
    """İsteğin katlarını KOTLA girer ( tasarim/alanlar KAT GİRİŞİ ):  aynı kuyu,
    en alt durak ±0,00 ( kayma mm:  bütün kotlar o kadar kayar — bodrumlu bina
    −3.500 ) — asansörün yazılı ölçüleri, yoksa formun varsayılanları.
    Eşit katlar mm'ye yuvarlanır ( seyir aynı kalır );  ölçü kutuları istekten
    çıkar ( kotla girişte okunmaz ).  Sayılar burada elle kurulur:  programın
    türetmesi ( cizim/katlar ) kullanılmaz."""
    a, pg = v["asansorler"][i], v["proje_geneli"]
    k = {**{x.anahtar: x.varsayilan for x in alanlar.ALANLAR}, **a, **pg}
    n, H = int(float(k["durak_adedi"])), round(float(str(k["seyir_mesafesi"]).replace(",", ".")) * 1000)
    ara = [float(x.replace(",", ".")) for x in str(k.get("kat_yukseklikleri") or "").split(";") if x.strip()]
    kotlar = [kayma]
    for j in range(1, n):
        kotlar.append(kotlar[-1] + round(ara[j - 1]) if ara else kayma + round(j * H / (n - 1)))
    tavan = kotlar[-1] + round(float(k["son_kat_yuksekligi"]))
    for x in alanlar.ALANLAR:
        if x.kip == alanlar.OLCU:
            a.pop(x.anahtar, None)
    a[alanlar.DURAK_KOTLARI] = "; ".join(_kot(z) for z in kotlar)
    a["kuyu_dibi_kotu"] = _kot(kayma - round(float(k["kuyu_dibi"])))
    a["kuyu_tavani_kotu"] = _kot(tavan)
    if not k.get("mk_yok"):
        doseme = k.get("tavan_dosemesi") or k["kuyu_duvar_kalinligi"]
        a["md_zemini_kotu"] = _kot(tavan + round(float(doseme)) - round(float(k["tabliye_yuksekligi"])))
    return v


def gecerli_duzen(Q, yer="Sağ", mrl=True, **ek):
    """Programın çizdiği bir standart düzen:  ( g, hata ).  Arkadaki ağırlıkta
    kuyu kabinden 700 derin ve askı kabin üstü ( 450'de ağırlık kabinin
    arkasına sığmaz — m.5.2.5.5.1 h;  bkz. test_arkadaki_agirlik… ), makine
    dairesizde makine bina yapısında, son kat 5.000."""
    if yer == "Arka":
        ek = dict(
            {"aski_duzeni": "Kabin üstü"},
            **({"makine_raya_biniyor": "Bina yapısına", "son_kat_yuksekligi": 5000} if mrl else {}),
            **ek,
        )
    v = standart_istek(Q, mrl, yer, **ek)
    if yer == "Arka":
        v["asansorler"][0]["kuyu_derinligi"] = KABIN[Q][1] + 700
    g, _A, hata = duzen_girdisi(v)
    return g, hata


def cizim_yaniti(v):
    return json.loads(cizim_uclari.api_cizimler(v).body)


def duzen_girdisi(v):
    ham, _i, proje = cizim_uclari._istek(v)
    A = uygulama_girdisi.tamamla(ham)
    g, hata = kopru.cizim_girdisi(A, None, proje, 1)
    return g, A, hata


def _ortusur(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


class StandartAsansorler(unittest.TestCase):
    def test_varsayilan_ayarlarla_cizilir(self):
        for Q in KABIN:
            for yer in ("Sağ", "Sol"):
                for ad, mrl, ek in (
                    ("makine dairesiz 2:1", True, {}),
                    ("makine daireli 2:1", False, {}),
                    ("makine daireli 1:1", False, {"aski_orani": 1}),
                ):
                    if Q == 320 and ek:
                        continue  # 900 × 1.000 tavanına 1:1 bağlantıyla çömelme sığmaz
                    d = cizim_yaniti(standart_istek(Q, mrl, yer, **ek))
                    if Q == 320:
                        #  900 × 1.000 tavanını şasenin üst kirişi ( ray ekseninde
                        #  300 — ÇİZİM KABULÜ ) ikiye böler:  kirişin önünde ve
                        #  arkasında çömelme alanına yer kalmaz ( 4 Eki;  eskiden
                        #  alan kirişin altına giriyordu ).
                        self.assertFalse(d.get("aktif"), (Q, yer, ad))
                        self.assertTrue(any("şasenin üst kirişi" in h for h in d["hata"]), d["hata"])
                        continue
                    self.assertTrue(d.get("aktif"), (Q, yer, ad, d.get("hata")))

    def test_arkadaki_agirlikla_iki_bir(self):
        #  Kabin üstünde çapraz kasnaklar ( arka_aski ).  Kuyu kabinden 450 derin
        #  olunca ağırlık kabinin arkasına sığmaz ( kapı bölgesi + pano sonrası
        #  147 mm;  ağırlık 160 + 50 açıklık — m.5.2.5.5.1 h ):  gerçek ret.  700
        #  derinde 630 kg'dan küçükler çizilmez:  kasnaklar arasındaki çapraz halat
        #  ( tavanın 80 üstünde ) ve şasenin üst kirişi 900 × 1.000, 1.000 × 1.250
        #  tavanlarını çömelme alanının sığmadığı parçalara böler ( 10 Eki'ye dek
        #  yalnız 320 kg;  halat ve kabin üstü askıda kiriş engel sayılmıyordu —
        #  hareketli.kabin_parcalari ).  630 ( 1.100 × 1.400 ) 5 Ara'ya dek
        #  çizilmiyordu:  ağırlık kabine 62,5 mm'deydi, arka küpeşte ondan 0,10 m için
        #  37,5 içeri alınıyor, alana 20 mm yetmiyordu ( arka_aski.agirlik_ray_duvari:
        #  ağırlık artık kabine 0,10 m ).  Makine dairesizde makine duvardan duvara
        #  kirişte ( bina yapısına ), kabinin üstünde:  son kat 5.000.
        for Q in KABIN:
            kd = KABIN[Q][1]
            for mrl, ek in (
                (True, {"makine_raya_biniyor": "Bina yapısına", "son_kat_yuksekligi": 5000}),
                (False, {}),
            ):
                for derin, cizilir in ((450, False), (700, Q not in (320, 450))):
                    v = standart_istek(Q, mrl, "Arka", aski_duzeni="Kabin üstü", **ek)
                    v["asansorler"][0]["kuyu_derinligi"] = kd + derin
                    d = cizim_yaniti(v)
                    self.assertEqual(bool(d.get("aktif")), cizilir, (Q, mrl, derin, d.get("hata")))
                    if derin == 450:
                        self.assertTrue(any("m.5.2.5.5.1 h" in h for h in d["hata"]), d["hata"])
                    elif not cizilir:
                        self.assertTrue(any("aralarındaki halat" in h for h in d["hata"]), d["hata"])

    def test_kabin_ustu_askiya_yuksek_son_kat_gerekir(self):
        #  Kabin tepede:  kabin üstündeki kasnak ile kuyu tavanı arasında en az 0,50 m
        #  ( m.5.2.5.7.2 a ).  Yandaki ağırlıkla kabin üstü askı yalnız makine dairesinde
        #  ( 5 Ara — makine dairesizde reddedilir:  kuyu_ustu.duzen_hatalari ).  Ofisin
        #  kabiniyle ( kabin 2.000;  kasnaklar gerçek üst kirişin üstünde ) varsayılan son
        #  kat yeter, 3.535'te çizilir, 3.534'te kasnak – tavan 499 < 500 kalır.  ( Makine
        #  dairesizde tavandaki kasnak kabinin öbür halatının kuyu tavanındaki bağlantısının
        #  altına geliyordu — 645 sarkar:  4.030 gerekiyordu. )
        for Q in (450, 1000, 2500):
            self.assertTrue(cizim_yaniti(standart_istek(Q, False, aski_duzeni="Kabin üstü")).get("aktif"), Q)
            self.assertTrue(
                cizim_yaniti(standart_istek(Q, False, aski_duzeni="Kabin üstü", son_kat_yuksekligi=3535)).get(
                    "aktif"
                ),
                Q,
            )
            d = cizim_yaniti(standart_istek(Q, False, aski_duzeni="Kabin üstü", son_kat_yuksekligi=3534))
            self.assertTrue(any("m.5.2.5.7.2 a" in h for h in d.get("hata") or []), (Q, d.get("hata")))
            d = cizim_yaniti(standart_istek(Q, aski_duzeni="Kabin üstü", son_kat_yuksekligi=5000))
            self.assertFalse(d.get("aktif"), Q)
            self.assertTrue(any("'Kabin altı' seçin" in h for h in d.get("hata") or []), (Q, d.get("hata")))


class SiginmaAlani(unittest.TestCase):
    def test_kabin_kasnaklarinin_ve_halatin_altina_dusmez(self):
        #  1.350 × 1.400 kabin:  alan kapıya en yakın yerde sağ kasnağın köşesine
        #  giriyor, yükseklik 945 kalıyordu ( 1.000 gerekir ).
        g, _A, _h = duzen_girdisi(standart_istek(800))
        KD = kuyu_dibi.yerlesim(g)
        alcak = kuyu_dibi.kabin_alti_askisi(g, KD["S"], KD["taban"])
        self.assertEqual(len(alcak), 3)  # iki kasnak + aradaki halat
        self.assertFalse(any(_ortusur(KD["siginma"], k) for k in alcak), KD["siginma"])
        self.assertTrue(cizim_yaniti(standart_istek(800)).get("aktif"))

    def test_dar_bosluk_izgarada_kacmaz(self):
        #  1.000 × 1.250 kabin:  halat şeridinin arkasında 507 mm'lik bant;  25 mm
        #  ızgara ya şeride 1 mm değiyor ya kabinden taşıyordu.
        g, _A, _h = duzen_girdisi(standart_istek(450))
        KD = kuyu_dibi.yerlesim(g)
        alcak = kuyu_dibi.kabin_alti_askisi(g, KD["S"], KD["taban"])
        self.assertFalse(any(_ortusur(KD["siginma"], k) for k in alcak), KD["siginma"])

    def test_kucuk_kabinde_kuyu_tabaninin_baska_yerinde(self):
        #  900 × 1.000:  ortadaki tamponun iki yanı 500'e yetmez;  m.5.2.5.8.1
        #  yalnız kuyu tabanında engelsiz bir alan ister — alan kabinin izinin
        #  dışına taşar, karşı ağırlığın şeridine girmez.
        g, _A, _h = duzen_girdisi(standart_istek(320))
        KD = kuyu_dibi.yerlesim(g)
        self.assertEqual([h for h in KD["hata"] if "sığınma" in h], [])
        sg = KD["siginma"]
        self.assertTrue(
            sg[0] < KD["kabin"][0]
            or sg[2] > KD["kabin"][2]
            or sg[1] < KD["kabin"][1]
            or sg[3] > KD["kabin"][3],
            sg,
        )
        self.assertLess(sg[2], min(k[0] for k in KD["agirlik_raylari"]))  # ağırlık sağda


class Sekil4Girintisi(unittest.TestCase):
    """TS EN 81-20 m.5.2.5.7.1 · Şekil 4:  çömelme alanında bir yanda, alt kenarda
    0,10 × 0,30 m girinti — yalnız tavana sabit, tepesi 0,30 m'yi aşmayan parça
    ( şasenin üst kirişi, tavandan 280 ).  28 Eki'ye dek girinti yoktu:  50'lik
    kiriş profili alanın kenarına 1 mm girse ret.  Ray – kapı arası 650 yerine
    600 olan 320 kg kabinde alan ancak girintiyle sığar."""

    VAKALAR = ((320, 600, "Ön"), (320, 800, "Arka"), (450, 800, "Arka"))

    def _g(self, Q, rk=None, **ek):
        if rk is not None:
            ek["ray_kapi_arasi"] = rk
        return duzen_girdisi(standart_istek(Q, **ek))[0]

    def _yerlesim(self, Q, rk=None, **ek):
        return kabin_ustu.yerlesim(self._g(Q, rk, **ek))

    def test_alan_yalniz_girintiyle_sigar(self):
        for Q, rk, yan in self.VAKALAR:
            with self.subTest(Q=Q, rk=rk):
                Y = self._yerlesim(Q, rk)
                self.assertEqual(Y["girinti"], yan)
                sg = Y["siginma"]
                self.assertEqual(sorted((sg[2] - sg[0], sg[3] - sg[1])), [500.0, 700.0])
                with mock.patch.dict(kabin_ustu.GIRINTI, clear=True):
                    self.assertIsNone(self._yerlesim(Q, rk)["siginma"])

    def test_alana_giren_yalniz_alcak_sabit_parca_ve_seritte(self):
        d = kabin_ustu.GIRINTI["Çömelme"][0]
        for Q, rk, yan in self.VAKALAR:
            with self.subTest(Q=Q, rk=rk):
                Y = self._yerlesim(Q, rk)
                x0, y0, x1, y1 = sg = Y["siginma"]
                serit = {
                    "Sol": (x0, y0, x0 + d, y1),
                    "Sağ": (x1 - d, y0, x1, y1),
                    "Ön": (x0, y0, x1, y0 + d),
                    "Arka": (x0, y1 - d, x1, y1),
                }[yan]
                girenler = [p for p in Y["engeller"] if _ortusur(sg, p)]
                self.assertTrue(girenler)
                for p in girenler:
                    self.assertIn(tuple(p), Y["alcaklar"])
                    kesisim = (max(p[0], x0), max(p[1], y0), min(p[2], x1), min(p[3], y1))
                    self.assertTrue(
                        serit[0] - 1e-6 <= kesisim[0]
                        and kesisim[2] <= serit[2] + 1e-6
                        and serit[1] - 1e-6 <= kesisim[1]
                        and kesisim[3] <= serit[3] + 1e-6,
                        (p, sg, yan),
                    )

    def test_halat_kasnak_ve_operator_girintiye_girmez(self):
        #  Arkadaki ağırlıkla 2:1 kabin üstünde kasnaklar ( tavandan 320 ) ve
        #  aralarındaki halat ( hareketli ):  hiçbiri girintiye sayılmaz
        g = self._g(630, yer="Arka", aski_duzeni="Kabin üstü")
        Y = kabin_ustu.yerlesim(g)
        self.assertNotIn(tuple(Y["operator"]), Y["alcaklar"])
        S = Y["S"]
        kt = parca_kotlari.kabin_kotlari(g["dusey"], S, 0.0, g.get("aski"), arka_aski.arkada_iki_bir(g))
        for ad, k, _alt, _ust in hareketli.kabin_parcalari(g, S, Y["taban"], kt):
            if ad in (hareketli.HALAT, hareketli.KASNAK):
                self.assertNotIn(tuple(k), Y["alcaklar"], ad)

    def test_dik_durusta_girinti_yok(self):
        self.assertNotIn("Dik duruş", kabin_ustu.GIRINTI)


class Merdiven(unittest.TestCase):
    def test_genis_kuyuda_kapinin_yaninda(self):
        #  2.000 genişlikte kabin, kuyu 2.950:  yan duvarlar kapıdan 800'den uzak
        g, _A, _h = duzen_girdisi(standart_istek(1275))
        KD = kuyu_dibi.yerlesim(g)
        self.assertEqual(KD["merdiven"][1], 0.0)
        self.assertTrue(cizim_yaniti(standart_istek(1275)).get("aktif"))


class KasnaklarArasi(unittest.TestCase):
    def test_bossa_halat_agirliga_duseyince_iner(self):
        #  Varsayılan asansör:  eski kural ( kabin + 30 ) halatı ağırlığa 25 mm eğik
        #  indiriyordu — sarım açısı çizimden bulunamıyordu.
        v = {"asansorler": [{}], "proje_geneli": {}, "sabitler": {}, "asansor": 0}
        g, A, _h = duzen_girdisi(v)
        self.assertEqual(kuyu_ustu.yerlesim(g)["sapma"][0], 0.0)
        self.assertEqual(A["sarilma_acisi"], 180.0)
        self.assertNotEqual(g["aski"]["kasnak_arasi"], 1450 + 30)

    def test_kasnak_buyuyunce_ara_kirise_carpmaz(self):
        #  Kabin kasnağı 240 → 260:  eski kuralda halat ara kirişin 20 mm payına
        #  giriyordu ( çizim reddediliyordu ).
        v = {"asansorler": [{"kabin_kasnak_capi": 260}], "proje_geneli": {}, "sabitler": {}, "asansor": 0}
        self.assertTrue(cizim_yaniti(v).get("aktif"), cizim_yaniti(v).get("hata"))

    def test_carpiyorsa_eski_kural(self):
        #  Kuyu 100 geniş:  ağırlık duvarla birlikte uzaklaşır, düşey inen halat ara
        #  kirişe girerdi — halat kabine yakın kalır ( eğik iner, α girilir ).
        v = {"asansorler": [{"kuyu_genisligi": 2500}], "proje_geneli": {}, "sabitler": {}, "asansor": 0}
        g, A, _h = duzen_girdisi(v)
        self.assertEqual(g["aski"]["kasnak_arasi"], 1450 + 30)
        self.assertFalse(any(h.startswith("Halat (") for h in kabin_ustu.yerlesim(g)["hata"]))

    def test_girilen_kasnak_arasi_degismez(self):
        v = {"asansorler": [{"kabin_kasnak_arasi": 1400}], "proje_geneli": {}, "sabitler": {}, "asansor": 0}
        self.assertEqual(duzen_girdisi(v)[0]["aski"]["kasnak_arasi"], 1400)


class MakineKaidesi(unittest.TestCase):
    def test_ayak_plakalari_odanin_icinde(self):
        """Dikine kirişlerin ayak plakaları ( 150 ) kaidenin kutusundan taşar:
        kaide odaya plakalarıyla sığar.  Eskiden yalnız kutuya bakılıyordu —
        1.275 kg makine dairesinde plaka oda duvarının 21,5 mm içine
        çiziliyordu."""
        from cizim import makine, makine_dairesi

        for yer in ("Sağ", "Sol"):
            g, _A, _h = duzen_girdisi(standart_istek(1275, False, yer, aski_duzeni="Kabin altı"))
            Y = makine_dairesi.yerlesim(g)
            k, S = Y["kaide"], kuyu_ustu.yerlesim(g)["S"]
            a = makine.ayak_plakasi(k["E"], S)
            for x, y in makine.ayaklar(Y["cerceve"], k["E"], k["F"], k["uzun_x"]):
                p = (x - a / 2.0, y - a / 2.0, x + a / 2.0, y + a / 2.0)
                self.assertTrue(makine_dairesi.icinde(p, Y["oda"]), (yer, p, Y["oda"]))


class Regulator(unittest.TestCase):
    def test_bossa_carpmayan_yer(self):
        #  900 × 1.000 kabin, 1.450 derin kuyu, Ø200 gergi kasnağı:  varsayılan
        #  280'de ağırlık arka duvarı aşar ( 800 + 280 + 380 ), önde regülatör
        #  tepede kabin halat bağlantısına biner — program çarpmayan en yakın yeri
        #  seçer:  oluğun en kısası 212 ( 162,5 · cos 15° + 54,5 ).
        g, _A, _h = duzen_girdisi(standart_istek(320, reg_kasnak_capi=200))
        self.assertEqual(g["kuyu_dibi"]["regulator_kaciklik"], 212)
        self.assertEqual([h for h in kuyu_dibi.yerlesim(g)["hata"] if "egülatör" in h], [])
        self.assertEqual([h for h in kuyu_ustu.yerlesim(g)["hata"] if "egülatör" in h], [])
        #  Ø300'de oluğun en kısası 267:  karşıdaki ( sol ) rayda ağırlık duvara 3 mm —
        #  yer yok ( eskiden kol öne dönüp rayın üstüne biniyordu ).  28 Eki'den beri
        #  "karşısı" tercihtir:  gergi ağırlığın yanındaki sağ raya, −360'a geçer.
        g, _A, _h = duzen_girdisi(standart_istek(320))
        self.assertEqual(
            (g["kuyu_dibi"]["regulator_yan"], g["kuyu_dibi"]["regulator_kaciklik"]), ("Sağ", -360)
        )
        self.assertEqual([h for h in kuyu_dibi.yerlesim(g)["hata"] if "egülatör" in h], [])
        self.assertEqual([h for h in kuyu_ustu.yerlesim(g)["hata"] if "egülatör" in h], [])
        #  Yan seçilmişse yerinde kalır:  çizim sorunu söyler
        g, _A, _h = duzen_girdisi(standart_istek(320, regulator_yani="Sol"))
        self.assertTrue(any("gergisinin ağırlığı" in h for h in kuyu_dibi.yerlesim(g)["hata"]))

    def test_girilen_yer_degismez(self):
        g, _A, _h = duzen_girdisi(standart_istek(320, regulator_kaciklik=280))
        self.assertEqual(g["kuyu_dibi"]["regulator_kaciklik"], 280)
        self.assertTrue(any("gergisinin ağırlığı" in h for h in kuyu_dibi.yerlesim(g)["hata"]))


if __name__ == "__main__":
    unittest.main()
