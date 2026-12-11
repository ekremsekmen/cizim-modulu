# -*- coding: utf-8 -*-
"""
KUYU DİBİ PLANI  ( kuyu tabanından yatay kesit )

Kuyu planının duvarlarını, raylarını ve konsollarını AYNEN kullanır:  yerleşim
ikinci kez hesaplanmaz, plan() elemanlarından okunur.  Kabin ve karşı ağırlık
bu kesitte yoktur ve ÇİZİLMEZ:  kesit, en alt duraktaki kabinin en alt
noktasının altından geçer ( düşey kesitlerdeki E-E ).  Kat kapısı yalnız
KESİK çizgiyle, merdivenin ve sığınma alanının yerini göstermek için
çizilir ( ofisin "View of Pit" planındaki gibi ).  Üstüne kuyu dibinde
olanlar gelir:

  · kabin ve karşı ağırlık tamponları                 m.5.8.1.1
  · karşı ağırlık perdesi                             m.5.2.5.5.1
  · regülatör gergi kasnağı
  · SIĞINMA ALANI                                     m.5.2.5.8.1 · Çizelge 4
  · MERDİVEN  ( kuyu dibi 2,5 m'yi aşmıyorsa )         m.5.2.2.4 · Ek F
    — sabit merdivene ( Tip 1 ) yer yoksa çizilmez, VERİLER'in notu söyler:
    çizime engel değildir ( 27 Kas — merdiven_adaylari )
  · kuyu tabanına yük aktaran noktalar ( LiftDesigner "View of Pit" gibi ):
    her rayın ve tamponun ortasına ok, çerçeveli kutuda adı ve değeri —
    FKR ( bir kabin rayı ) · FAR ( bir ağırlık rayı ) · Fkt ( kabin tamponu;
    iki tamponda her birine düşen Fkt1 ) · Fat / Fat1.  Adlar ve değerler
    hesap programının 9. bölümünden ( m.5.2.1.8 );  `kuyu_dibi.kuvvetler`
    girilmemişse kutuda yalnız ad yazar.  Kutu, noktanın çevresinde parçaya,
    ölçüye, yazıya ve başka bir kutuya binmeyen ilk yere konur.
  · RAY KONSOLUNA YATAY YÜKLER:  hesabın 7. ve 8. bölümlerindeki paten
    kuvvetlerinin bütün yük durumlarındaki EN BÜYÜĞÜ ( Fx ray ağzına yandan,
    Fy ağız doğrultusunda — EN 81-50 m.5.10.5 );  tek bir noktaya değil her
    konsola gelir, tablo ve ray şemasıyla ( referans proje "Building Forces" gibi )
"""

import copy

from temel import cumle_basi, eleman_kutusu, kutu_merkezi, ortusur, sayi_metni, sayi_mi
from cizim import sorunlu
from cizim import sorun
from cizim import istek_onbellegi
from cizim import eleman
from cizim import kisaltmalar
from cizim import uslup
from cizim import geometri
from cizim import girdi
from cizim import sabitler
from cizim import parca_kotlari
from cizim import parcalar
from cizim import arka_aski
from cizim import hareketli
from cizim import standart

#  TS EN 81-20 Çizelge 4 — kuyu dibi sığınma alanının yatay ölçüleri ( mm ).
#  Adlar hesap programının "Kuyu dibi sığınma hacmi tipi" seçenekleriyle aynı.
SIGINMA = {"Dik duruş": (400.0, 500.0), "Çömelme": (500.0, 700.0), "Yatarak": (700.0, 1000.0)}
#  ve yüksekliği ( mm ) — dusey açıklığı bununla ölçer
SIGINMA_YUKSEKLIK = {"Dik duruş": 2000.0, "Çömelme": 1000.0, "Yatarak": 500.0}
#  m.5.2.2.4:  kuyu dibi 2,50 m'yi aşarsa erişim kapısı gerekir;  aşmıyorsa
#  kuyu içinde merdiven yeterlidir.
MERDIVEN_AZAMI_DERINLIK = standart.KUYU_DIBI_MERDIVEN_AZAMI
#  Ek F.5 b:  saklanan merdiven ile kat girişinin kenarı arası en çok 800 mm.
MERDIVEN_KAPI_AZAMI = 800.0
#  Ek F.2.3:  merdivenin dikmeleri ( ya da tutamağı ) en alt durağın eşiğinin en
#  az 1,10 m üstüne uzanır ( mm ).  Saklı merdiven de kuyu tabanından oraya dek
#  dikilir:  planda en alt kat kapısının ünitesine ( kasa, eşik, kanatlar, kanat
#  cebi ) ve eşik altı sacına binemez, kabinin yolunda ( kabinin_yolu ) duramaz.
MERDIVEN_ESIK_USTU = 1100.0
#  Kuyu dibinin sabit parçası ( saklı merdiven, karşı ağırlık perdesinin uzayan
#  ucu ) ile kabinin yolu ( kabin ve kabinle yürüyen parçaları — kabinin_yolu ) arası
#  en az ( mm ):  Tavaslıoğlu, Asansör kuyu yerleşimi 1.2.4.1 g — "Kuyu dibi
#  merdiveni ile kabin arası 50 mm" ( kabin ile karşı ağırlık ve ona bağlı parçalar
#  arasındaki m.5.2.5.5.1 h aralığı da 50 mm ).
KABIN_YOLU_ACIKLIGI = 50.0
#  Kabinle yürüyen kabin kapısı ünitesi ( planın adlarıyla;  durdurucular cebin
#  içindedir ):  kabin kuyu dibine inerken o da kuyu tabanına dek iner.
KABIN_KAPISI = ("kabin_esigi", "kabin_kanadi", "kabin_kanat_cebi")
#  m.5.2.5.5.1 e:  ağırlık rayları ile kuyu duvarı arasındaki boşluk bundan
#  büyükse o bölge de perdeyle korunur ( mm ).
PERDE_BOSLUGU_AZAMI = 300.0
#  Sorunların parçaları ( sorun.Sorun — ekran kuyu dibi planında işaretler )
_PARCA = {
    "kabin tamponu": ("kabin_tamponu",),
    "ağırlık tamponu": ("agirlik_tamponu",),
    "regülatör gergisi": ("gergi",),
    "kol": ("gergi_kol", "gergi_kolu"),
    "agirlik": ("gergi_agirlik", "gergi_agirligi"),
    "plaka": ("gergi_plaka", "gergi_plakasi"),
    "kontak": ("gergi_kontak", "gergi_kontagi"),
}
_RAYLAR = ("kabin_ray", "agirlik_ray", "plaka", "kol")
GERGI_PARCA = {
    "kol": "kolu",
    "agirlik": "ağırlığı",
    "plaka": "raya bağlantı plakası",
    "kontak": "güvenlik kontağı",
}
TAMPON_ADETLERI = (1, 2)
#  Hesap programının 9. bölümündeki adlar ( ozet:  FKR · FAR · Fkt · Fat, N )
KUVVETLER = ("FKR", "FAR", "Fkt", "Fat", "Fx_kabin", "Fy_kabin", "Fx_agirlik", "Fy_agirlik")
#  Kuyu tabanının kuvvetleri her zaman;  ray konsolunun yatay yükleri ( Fx / Fy ) avanda yok
#  ( ray profiline bağlı — avan_kipi ):  dördü birlikte ya hep var ya hiç
TABAN_KUVVETLERI = KUVVETLER[:4]
YANLAR = ("Sağ", "Sol")

_PLANDAN_KATMAN = ("TARAMA", "KUYU-DUVAR", "KUYU-IC", "RAY", "KONSOL", "CIVATA", "EKSEN")


def _birlesim(kutular):
    return (
        min(k[0] for k in kutular),
        min(k[1] for k in kutular),
        max(k[2] for k in kutular),
        max(k[3] for k in kutular),
    )


def raylari_topla(taban, ad):
    """Aynı adlı ray parçalarını ( flanş + gövde ) raylara toplar."""
    kutular = [eleman_kutusu(el) for el in taban if el.get("ad") == ad and el["tip"] == "dikdortgen"]
    raylar = []
    for p in kutular:
        for r in raylar:
            if ortusur(p, _birlesim(r), 1.0):
                r.append(p)
                break
        else:
            raylar.append([p])
    return sorted((_birlesim(r) for r in raylar), key=lambda k: (k[0], k[1]))


def _serbest(sira, adaylar, sinir_, engeller, eksenler=(), maskeler=()):
    """Tercih sırasıyla ölçü sırasının kotları:  yazıları hiçbir engele binmeyen
    adaylar ( kuyunun içinde kalanlardan );  hepsi biniyorsa yalnız ilki.  Ölçü çizgisi bir eksen
    çizgisiyle çakışan ( 40 mm'den yakın ) aday seçilmez:  ISO 129-1 — eksen
    ölçü çizgisi olmaz ( 13 Eki:  sığınma yazısı daralınca düşey sıra kabin
    ekseninin üstüne geçiyordu ).

    Yazıları temiz adaylardan ölçü çizgisi önceden konmuş bir yazının
    maskesinden ( maskeler — geometri.maske_kutusu;  maske çizgiyi siler )
    geçmeyen ilki yeğlenir;  hepsi geçiyorsa yazıları temiz ilki ( 4 Kas:  ön
    duvardaki merdivenin etiketi sığınmanın yatay sırasını kesiyor, "MERDİVEN
    890" tek yazı gibi okunuyordu.  Çizgi şartı yazı şartının önüne geçince
    yazısı temiz sıra atılıyor, yazısı duvara kaçan sıra seçiliyordu )."""
    uygun = [k for k in adaylar if 0 < k < sinir_] or list(adaylar[:1])
    temiz, cizgisi_kesik = [], []
    for k in uygun:
        if any(abs(k - x) < 40 for x in eksenler):
            continue
        olculer = [dict(o) for o in sira(k) if o["uzunluk"] > 1e-6]
        geometri.yazilari_yerlestir(olculer, kopuk=False)
        kutular = []
        for o in olculer:
            y_ = o["yazi"]
            w, h = eleman.yazi_eni(o["metin"], y_["h"]) / 2.0, y_["h"] / 2.0
            if y_["aci"]:
                w, h = h, w
            kutular.append((y_["x"] - w, y_["y"] - h, y_["x"] + w, y_["y"] + h))
        if any(ortusur(a, b) for a in kutular for b in engeller):
            continue
        kesik = any(
            _kesisir((min(o["a"][0], o["b"][0]), k), (max(o["a"][0], o["b"][0]), k), m)
            if o["yon"] == "yatay"
            else _kesisir((k, min(o["a"][1], o["b"][1])), (k, max(o["a"][1], o["b"][1])), m)
            for o in olculer
            for m in maskeler
        )
        (cizgisi_kesik if kesik else temiz).append(k)
    return (temiz + cizgisi_kesik) or uygun[:1]


def _tablo_satirlari(kv, ad=None):
    return ([(ad, uslup.NORMAL)] if ad else []) + [
        ("RAY KONSOLUNA YATAY YÜKLER", uslup.NORMAL),
        ("( yük durumlarının en büyüğü )", uslup.NORMAL),
        (f"Kabin rayı:  Fx = {_kn(kv['Fx_kabin'])} kN  ·  Fy = {_kn(kv['Fy_kabin'])} kN", uslup.NORMAL),
        (f"Ağırlık rayı:  Fx = {_kn(kv['Fx_agirlik'])} kN  ·  Fy = {_kn(kv['Fy_agirlik'])} kN", uslup.NORMAL),
    ]


def _tablo_eni(kv, ad=None):
    return max(eleman.yazi_eni(m, h) for m, h in _tablo_satirlari(kv, ad))


def _kuvvet_tablosu(kv, x, y, ad=None):
    """RAY KONSOLUNA YATAY YÜKLER ve altında Fx / Fy yönlerini gösteren ray şeması.
    ad:  tek kuyunun ortak çiziminde asansörün adı ( tablonun başında )."""
    satirlar = _tablo_satirlari(kv, ad)
    bas = 3 if ad else 2
    e = []
    for i, (metin, h) in enumerate(satirlar):
        #  Başlıktan sonra yarım satır boşluk
        yy = y - 90 * i - (55 if i >= bas else 0)
        e.append(eleman.ad(eleman.yazi(x, yy, metin, h, hiza="sol"), "kuvvet_tablosu"))
    #  Ray şeması ( planda, ölçeksiz ):  taban, ağız;  Fy ağzın doğrultusunda,
    #  Fx ağza yandan ( EN 81-50 m.5.10.5:  "Fx … by a guide shoe to the flange" )
    cx, cy = x + 330, yy - 560
    for kutu in ((cx - 150, cy, 300, 30), (cx - 20, cy + 30, 40, 220)):
        e.append(eleman.ad(eleman.dikdortgen("RAY", *kutu), "kuvvet_semasi"))
    uc = cy + 250
    e.append(eleman.ad(eleman.ok("YUK", cx, uc + 230, cx, uc + 15), "kuvvet_semasi"))
    e.append(eleman.ad(eleman.ok("YUK", cx - 280, cy + 160, cx - 25, cy + 160), "kuvvet_semasi"))
    e.append(eleman.ad(eleman.yazi(cx + 50, uc + 150, "Fy", uslup.NORMAL, hiza="sol"), "kuvvet_semasi"))
    e.append(eleman.ad(eleman.yazi(cx - 160, cy + 215, "Fx", uslup.NORMAL), "kuvvet_semasi"))
    return e


def _kn(v):
    """N → kN, iki ondalık, virgülle:  30683 → "30,68" """
    return f"{v / 1000.0:.2f}".replace(".", ",")


#  Yük kutusunun yazısı ve kutunun yazı çevresindeki payı ( mm, 1/20'de )
YUK_YAZI = uslup.NORMAL
YUK_PAY = 30.0
#  Normal boyla hiçbir yere sığmayan kutuların boyu ( _yuk_etiketleri )
YUK_YAZI_KUCUK = uslup.KUCUK
YUK_UZAK = 2000.0
_YUK_DISI = ("EKSEN", "CERCEVE", "TARAMA", "KUYU-DUVAR", "KUYU-IC", "GIZLI")


def _engeller(e, siginma=True, olcu_cizgisi=True):
    """Yük kutusunun binmemesi gerekenler:  parçalar, yazılar, ölçü çizgileri ve
    yazıları ( eksenler, duvarlar, çerçeve değil ).  siginma / olcu_cizgisi
    False:  sığınma alanının yüzeyi / ölçü çizgisi engel sayılmaz ( yazıları
    sayılır )."""
    kutular, yazilar = [], []
    for el in e:
        if (
            el["katman"] in _YUK_DISI
            or el["tip"] == "tarama"
            or (not siginma and el["katman"] == "SIGINMA" and el["tip"] != "yazi")
        ):
            continue
        if el["tip"] == "olcu":
            a, b, k = el["a"], el["b"], el["kot"]
            if olcu_cizgisi:
                kutular.append(
                    (min(a[0], b[0]), k - 15, max(a[0], b[0]), k + 15)
                    if el["yon"] == "yatay"
                    else (k - 15, min(a[1], b[1]), k + 15, max(a[1], b[1]))
                )
            yazilar.append(geometri.yazi_kutusu(el))
        elif el["tip"] == "yazi":
            yazilar.append(geometri.sinir([el]))
        else:
            kutular.append(_cizilen_kutu(el))
    return kutular, yazilar


def _cizilen_kutu(el):
    """Elemanın ÇİZİLEN kutusu:  zarfı ve biçiminin noktaları.  Ray konsolunun kolunun zarfı
    bilerek dardır ( geometri — kuyu dibi gergisi konsola "çarpmasın" ), çizilen biçimi
    ( konsol çifti ) konsolun bütün boyuncadır:  yük kutusu zarfa bakınca çizilen plakanın
    üstüne konuyordu ( 30 Kas, ilk gece taraması — 'FKR' / KONSOL kol, 4 düzen )."""
    k = geometri.sinir([el])
    for b in el.get("bicim") or []:
        for x, y in b["noktalar"]:
            k = (min(k[0], x), min(k[1], y), max(k[2], x), max(k[3], y))
    return k


def _kesisir(p, q, kutu, pay=0.0):
    """p–q doğru parçası kutuyu keser mi ( Liang–Barsky )."""
    x0, y0, x1, y1 = kutu[0] - pay, kutu[1] - pay, kutu[2] + pay, kutu[3] + pay
    dx, dy = q[0] - p[0], q[1] - p[1]
    t0, t1 = 0.0, 1.0
    for d, a, b in ((dx, p[0] - x0, x1 - p[0]), (dy, p[1] - y0, y1 - p[1])):
        if abs(d) < 1e-12:
            if a < 0 or b < 0:
                return False
            continue
        ta, tb = (-a / d, b / d) if d > 0 else (b / d, -a / d)
        t0, t1 = max(t0, ta), min(t1, tb)
        if t0 > t1:
            return False
    return True


def _cakisir(p1, q1, p2, q2):
    def yon(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

    return (yon(p1, q1, p2) * yon(p1, q1, q2) < 0) and (yon(p2, q2, p1) * yon(p2, q2, q1) < 0)


def _yuk_etiketleri(e, noktalar, G, D):
    """Her yük noktasına ok ve çerçeveli kutu ( LiftDesigner "View of Pit" gibi,
    ama değeriyle ).  Kutu noktanın çevresinde, kuyunun içinde, hiçbir parçaya,
    yazıya, ölçüye ve başka kutuya binmeyen, oku da başka kutuyu / oku
    kesmeyen ilk yere konur:  önce kuyunun ortasına bakan yönler, önce kısa ok.
    En az seçeneği olan nokta ( duvar dibindeki tampon, ray ) önce yerleşir;
    ortadaki nokta sona kalır, onun yeri boldur.  Yer yoksa önce sığınma
    alanının yüzeyine ( yazısına değil ), sonra ölçü çizgisine ( yazısına
    değil ) binmesine izin verilir.  Bunların hiçbirinde yer çıkmazsa kutular
    KÜÇÜK yazıyla yeniden denenir ( 10 Kas — kutu bizim koyduğumuz bir
    gösterimdir, fiziksel sınır değil:  tek kuyuda iki küçük asansörde komşunun
    bölmesi kapalı olduğundan yer kalmıyor, bütün çizim duruyordu )."""
    #  Sıra:  hiçbir şeye binmeden içeride, sonra kuyunun DIŞINDA ( duvarın
    #  ötesinde;  ok duvarın üstünden noktayı gösterir ) · sığınma alanının
    #  yüzeyine binerek içeride / dışarıda · ölçü çizgisine binerek içeride /
    #  dışarıda.  Yazılar büyüyünce ( 5 Eki ) küçük kuyularda
    #  kutular içeride yer bulamıyor, çizim duruyordu;  ölçü çizgisinin
    #  kutunun içinden geçmesi dışarıdaki kutudan daha kötü okunur.
    duvar = [geometri.sinir([el]) for el in e if el["katman"] == "KUYU-DUVAR" and el["tip"] != "yazi"]
    dis = (
        (
            min(d[0] for d in duvar),
            min(d[1] for d in duvar),
            max(d[2] for d in duvar),
            max(d[3] for d in duvar),
        )
        if duvar
        else None
    )
    hata = None
    #  Son çare ( uzak ):  kutu kuyudan 2 m'ye kadar uzağa, uzun okla
    for boy, uzak in ((YUK_YAZI, False), (YUK_YAZI_KUCUK, False), (YUK_YAZI, True), (YUK_YAZI_KUCUK, True)):
        for kademe, disari in (
            ({}, False),
            ({}, True),
            ({"siginma": False}, False),
            ({"siginma": False}, True),
            ({"siginma": False, "olcu_cizgisi": False}, False),
            ({"siginma": False, "olcu_cizgisi": False}, True),
        ):
            if (disari and dis is None) or (uzak and not disari):
                continue
            try:
                return _yuk_yerlesimi(
                    e,
                    noktalar,
                    G,
                    D,
                    *_engeller(e, **kademe),
                    dis=dis if disari else None,
                    boy=boy,
                    uzak=uzak,
                )
            except ValueError as h:
                hata = hata or h
    raise hata


def _disarida(k, dis, bant):
    """Kutu kuyunun ( duvarlarıyla — dis ) dışında ve ona bant'tan yakın mı."""
    return (
        (k[2] <= dis[0] - 20 or k[0] >= dis[2] + 20 or k[3] <= dis[1] - 20 or k[1] >= dis[3] + 20)
        and dis[0] - bant <= k[0]
        and k[2] <= dis[2] + bant
        and dis[1] - bant <= k[1]
        and k[3] <= dis[3] + bant
    )


def _yuk_yerlesimi(e, noktalar, G, D, kutular, yazilar, dis=None, boy=None, uzak=False):
    boy = boy or YUK_YAZI
    ic_pay = YUK_PAY * boy / YUK_YAZI
    #  24 yön:  eksenler, köşegenler ve aralarındaki ( 1 : 2 ve 1 : 3 ) doğrultular;
    #  ok boyları 75'er artar ( 16 yön ve 150'lik adımla sağ aynalı düzende
    #  ağırlık tamponunun kutusu ölçü çizgisine biniyordu )
    yonler = [
        (1, 1),
        (-1, 1),
        (1, -1),
        (-1, -1),
        (1, 0),
        (-1, 0),
        (0, 1),
        (0, -1),
        (2, 1),
        (-2, 1),
        (2, -1),
        (-2, -1),
        (1, 2),
        (-1, 2),
        (1, -2),
        (-1, -2),
        (3, 1),
        (-3, 1),
        (3, -1),
        (-3, -1),
        (1, 3),
        (-1, 3),
        (1, -3),
        (-1, -3),
    ]

    def adaylar(p, metin):
        px, py = p
        w, h = eleman.yazi_eni(metin, boy) + 2 * ic_pay, boy + 2 * ic_pay
        ox, oy = G / 2.0 - px, D / 2.0 - py
        #  Okun başladığı nokta bir yazının payının içindeyse ( yazı noktaya
        #  bitişik ) o yazı paysız sayılır:  yoksa noktadan çıkan her ok onu
        #  "kesiyor" sayılıyor, kutuya aday kalmıyordu ( yazılar büyüyünce, 5 Eki )
        #  Nokta bir yazının ALTINDAYSA ( içinde ) her ok o yazıyı keser:  o
        #  yazı ok için engel sayılmaz ( None ) — saymak kutuyu yersiz bırakıp
        #  bütün çizimi durduruyordu.  Kutunun kendisi yine yazıya binemez.
        okp = [
            None
            if (b[0] < px < b[2] and b[1] < py < b[3])
            else 0.0
            if (b[0] - 15 <= px <= b[2] + 15 and b[1] - 15 <= py <= b[3] + 15)
            else 15.0
            for b in yazilar
        ]
        sira = sorted(yonler, key=lambda u: -(u[0] * ox + u[1] * oy) / (u[0] ** 2 + u[1] ** 2) ** 0.5)
        for L in (
            (220, 285, 350, 425, 500, 575, 650, 725, 800, 900, 1000, 1100, 1200, 1400)
            + ((1600, 1800, 2000, 2300) if dis else ())
            + ((2600, 2900, 3200, 3600) if uzak else ())
        ):
            for ux, uy in sira:
                n = (ux * ux + uy * uy) ** 0.5
                q = (px + L * ux / n, py + L * uy / n)
                x0 = (q[0] if ux > 0 else q[0] - w) if ux else q[0] - w / 2.0
                y0 = (q[1] - h / 2.0) if ux else (q[1] if uy > 0 else q[1] - h)
                k = (x0, y0, x0 + w, y0 + h)
                if not (20 <= k[0] and k[2] <= G - 20 and 20 <= k[1] and k[3] <= D - 20):
                    if dis is None or not _disarida(k, dis, YUK_UZAK if uzak else 900.0):
                        continue
                if any(ortusur(k, b, 20) for b in kutular + yazilar) or any(
                    pay is not None and _kesisir(p, q, b, pay) for b, pay in zip(yazilar, okp)
                ):
                    continue
                yield q, k

    def uyar(p, q, k, konan):
        return not any(ortusur(k, b, 20) for b, _, _ in konan) and not any(
            _kesisir(p, q, b, 15) or _kesisir(a, c, k, 15) or _cakisir(p, q, a, c) for b, a, c in konan
        )

    #  En az seçeneği olan önce;  bir kutu sonrakilere yer bırakmıyorsa bir
    #  öncekinin sıradaki yeri denenir ( geri izleme, sınırlı adım )
    aday = [list(adaylar(*n)) for n in noktalar]
    sira = sorted(range(len(noktalar)), key=lambda i: len(aday[i]))
    konan, adim = [], [0]  # konan:  ( kutu, nokta, ok ucu )

    def yerlestir(j):
        if j == len(sira):
            return True
        p = noktalar[sira[j]][0]
        for q, k in aday[sira[j]]:
            adim[0] += 1
            if adim[0] > (200000 if dis else 20000):
                return False
            if uyar(p, q, k, konan):
                konan.append((k, p, q))
                if yerlestir(j + 1):
                    return True
                konan.pop()
        return False

    if not yerlestir(0):
        eksik = noktalar[sira[len(konan)]][1]
        raise ValueError(f"Kuyu dibi planında {eksik!r} yük kutusuna yer yok.")
    yeni = []
    for i, (k, p, q) in zip(sira, konan):
        metin = noktalar[i][1]
        yeni.append(eleman.ad(eleman.dikdortgen("YUK", k[0], k[1], k[2] - k[0], k[3] - k[1]), "yuk_kutusu"))
        yeni.append(
            eleman.ad(eleman.yazi((k[0] + k[2]) / 2.0, (k[1] + k[3]) / 2.0, metin, boy, katman="YUK"), "yuk")
        )
        yeni.append(eleman.ad(eleman.ok("YUK", q[0], q[1], p[0], p[1]), "yuk_oku"))
    return yeni


def kabin_alti_askisi(g, S, taban):
    """Kabin altı askıda kabinin tabanından aşağı sarkan askı:  iki kabin
    kasnağı ve aralarında yatay giden halat ( kasnakların alt teğetinde ) —
    plan kutuları.  Başka askıda boş liste."""
    if (g.get("aski") or {}).get("duzen") != "Kabin altı":
        return []
    kasnak = [eleman_kutusu(el) for el in taban if el.get("ad") == "kabin_kasnak"]
    if len(kasnak) < 2:
        return kasnak
    return kasnak + [
        (
            min(k[0] for k in kasnak),
            min(k[1] for k in kasnak),
            max(k[2] for k in kasnak),
            max(k[3] for k in kasnak),
        )
    ]


def sarkan_parcalar(g, S, taban, yukseklik):
    """Kabin tam ezilmiş tamponundayken kuyu tabanının `yukseklik` üstüne
    inen kabin parçalarının plan kutuları ( kabinin gövdesi hariç:  alan onun
    altında aranır, yüksekliğini dusey ölçer ).  Alt şase kirişi, patenler,
    fren bloğu … — hareketli.kabin_parcalari.  Eskiden yalnız kabin altı
    kasnakları sayılıyordu:  1275 kg'lık 2000 × 1400 kabinde, kuyu dibi 1400,
    alan alt kirişin altına düşüyor, kirişin altı tabandan 940 iken sığınma
    1.110 ( platformun altı ) ölçülüyordu.  Düşey girdi eksikse boş liste."""

    kd = g.get("kuyu_dibi") or {}
    if not sayi_mi(kd.get("derinlik")):
        return []
    sinir = -kd["derinlik"] + yukseklik
    return [
        k for ad, k, alt, _ in _en_alttaki_kabin(g, S, taban) if ad != hareketli.KABIN and alt < sinir - 1e-9
    ]


def _en_alttaki_kabin(g, S, taban):
    """Kabin tam ezilmiş tamponundayken parçaları ( hareketli.kabin_parcalari:
    ad, plan kutusu, alt ve üst kotu — kotlar en alt durağın döşemesinden );
    düşey girdi eksikse boş liste."""
    dy = g.get("dusey") or {}
    gerekli = ("kabin_carpma_arasi", "kabin_tampon_ezilme", "kabin_ic_yukseklik", "kabin_paten_arasi")
    if not all(sayi_mi(dy.get(k)) for k in gerekli):
        return []
    kt = parca_kotlari.kabin_kotlari(
        dy,
        S,
        -(dy["kabin_carpma_arasi"] + dy["kabin_tampon_ezilme"]),
        g.get("aski"),
        arka_aski.arkada_iki_bir(g),
    )
    return hareketli.kabin_parcalari(g, S, taban, kt)


def kabinin_yolu(g, S, taban, tepe):
    """Kuyu tabanından `tepe`ye ( en alt durağın döşemesinden ) dek uzanan sabit
    bir parçanın planda çarpabileceği kabin parçaları ( kutular ):  kabinin
    gövdesi, kabin kapısı ünitesi ( KABIN_KAPISI — kabinle kuyu tabanına dek
    iner ) ve kabin en alttayken ( tam ezilmiş tamponunda ) alt ucu tepenin
    altında kalan şase, patenler, fren bloğu, kasnaklar.  Düşey girdi eksikse
    yalnız gövde ve kapı ünitesi."""
    yol = [
        eleman_kutusu(el)
        for el in taban
        if el.get("ad") in ("kabin_dis",) + KABIN_KAPISI and el["tip"] == "dikdortgen"
    ]
    return yol + [
        k for ad, k, alt, _ in _en_alttaki_kabin(g, S, taban) if ad != hareketli.KABIN and alt < tepe - 1e-9
    ]


def esik_alti_saci_izi(g, S):
    """En alt durağın eşik altı sacının ( girdi.esik_alti_saci — kuyuya sarkar )
    plandaki kutusu:  kapı hattında, pahı duvara doğru."""
    sac = girdi.esik_alti_saci(g, S)
    return (sac["x"][0], sac["u"] - (sac["pah"][0] if sac["pah"] else 0.0), sac["x"][1], sac["u"])


def _perdeyi_uzat(perde, ag_yan, G, D, engeller, yol=()):
    """Perdeyi iki ucunda, boşluk PERDE_BOSLUGU_AZAMI'yı aşıyorsa duvara ya da
    araya giren ilk engele uzatır.  →  ( perde, korunan bölgeler [ kutu ],
    dönüşler [ ( x0, y0, x1, y1 ) ] ):  korunan, uzayan parça ile ağırlığın
    yanındaki duvar arası.

    engeller:  kuyu tabanından yükselen sabit parçalar ( boşluğu kapatır );  yol:
    perdeyi durduran ama boşluğu kapatmayan parçalar — kabinin yolu
    ( KABIN_YOLU_ACIKLIGI kadar büyütülmüş;  kabinle yürür ) ve en alt kat kapısının
    ünitesi ( durak döşemesinde, kuyu tabanından kuyu dibi derinliği kadar yukarıda:
    perdenin 0,30 – 2,0 m bandının altı açık kalır ).  Perde orada biter;  ucu ile
    ötesindeki ilk sabit parça ( ya da duvar ) arası yine PERDE_BOSLUGU_AZAMI'yı
    aşıyorsa perde oradan ağırlığın duvarına DÖNER ( m.5.2.5.5.1 e:  ray – duvar arası
    korunur;  h:  kabinin yolundan 50 mm ).  Ağırlığın bölgesi önden kapanır,
    kabinin yolunun önünde kalan şeritte ağırlığın parçası yoktur.  ( 5 Kas:
    örnek projelerde perde kabin kapısının cebinden 50 mm önce, ön duvardan 320
    mm'de bitiyordu — boşluk sessizce kalıyordu.  LiftDesigner'ın kuyu dibi
    görünüşünde de perde ağırlığı saran, uçları duvara dönen bir kutu. )"""
    x0, y0, x1, y1 = perde
    korunan, donus = [], []
    yol = list(yol)
    tum = list(engeller) + yol
    A = PERDE_BOSLUGU_AZAMI
    if x0 == x1:  # yandaki ağırlık:  perde y boyunca
        duvar = (x0, G) if ag_yan == "Sağ" else (0.0, x0)
        dx = G if ag_yan == "Sağ" else 0.0  # ağırlığın duvarı

        def kes(liste):
            return [k for k in liste if k[0] < x0 < k[2]]

        def don(y):
            """y hizasında perdeden ağırlığın duvarına ( ya da araya giren ilk parçaya )."""
            ust = [k for k in tum if k[1] < y < k[3]]
            if ag_yan == "Sağ":
                son = min([k[0] for k in ust if k[0] >= x0 - 1e-6] + [dx])
            else:
                son = max([k[2] for k in ust if k[2] <= x0 + 1e-6] + [dx])
            return (x0, y, son, y)

        on_s = max([k[3] for k in kes(engeller) if k[3] <= y0 + 1e-6] + [0.0])
        on = max([k[3] for k in kes(yol) if k[3] <= y0 + 1e-6] + [on_s])
        arka_s = min([k[1] for k in kes(engeller) if k[1] >= y1 - 1e-6] + [D])
        arka = min([k[1] for k in kes(yol) if k[1] >= y1 - 1e-6] + [arka_s])
        if y0 - on_s > A:
            korunan.append((duvar[0], on, duvar[1], y0))
            y0 = on
            if on - on_s > A:
                donus.append(don(on))
        if arka_s - y1 > A:
            korunan.append((duvar[0], y1, duvar[1], arka))
            y1 = arka
            if arka_s - arka > A:
                donus.append(don(arka))
    else:  # arkadaki ağırlık:  perde x boyunca, ağırlığın duvarı arkada

        def kes(liste):
            return [k for k in liste if k[1] < y0 < k[3]]

        def don(x):
            ust = [k for k in tum if k[0] < x < k[2]]
            return (x, y0, x, min([k[1] for k in ust if k[1] >= y0 - 1e-6] + [D]))

        sol_s = max([k[2] for k in kes(engeller) if k[2] <= x0 + 1e-6] + [0.0])
        sol = max([k[2] for k in kes(yol) if k[2] <= x0 + 1e-6] + [sol_s])
        sag_s = min([k[0] for k in kes(engeller) if k[0] >= x1 - 1e-6] + [G])
        sag = min([k[0] for k in kes(yol) if k[0] >= x1 - 1e-6] + [sag_s])
        if x0 - sol_s > A:
            korunan.append((sol, y0, x0, D))
            x0 = sol
            if sol - sol_s > A:
                donus.append(don(sol))
        if sag_s - x1 > A:
            korunan.append((x1, y0, sag, D))
            x1 = sag
            if sag_s - sag > A:
                donus.append(don(sag))
    return (x0, y0, x1, y1), korunan, donus


def gergi_yonu(g, kasnak):
    """( yon , yan ):  kolun planda doğrultusu ( y ekseninde, raydan kasnağa:  +1 /
    −1 ) ve plakanın rayın hangi yanında olduğu ( x ekseninde, duvara doğru )."""
    gx, gy = kutu_merkezi(kasnak)
    yon = 1.0 if gy >= g["kabin_ray"]["kapi_arasi"] else -1.0
    yan = 1.0 if gx > g["kuyu"]["genislik"] / 2.0 else -1.0
    return yon, yan


def gergi_geometrisi(S, kasnak):
    """R4K'nin geometrisi ( parcalar.gergi_geometrisi ) ofisin ağırlık ölçüleriyle."""
    yakin, uzak = S["gergi_agirlik_yakin"], S["gergi_agirlik_uzak"]
    return parcalar.gergi_geometrisi(
        kasnak[3] - kasnak[1], (yakin + uzak) / 2.0, uzak - yakin, S["gergi_agirlik_yukseklik"]
    )


def gergi_parcalari(g, S, kasnak, ray):
    """R4K tipi gerginin plan zarfları:  kol ( mafsaldan pime ), ağırlık, raya
    bağlantı plakası, güvenlik kontağı ( parcalar.gergi_geometrisi — PFB
    kılavuzu s. 70 ).  ray:  plakanın bağlı olduğu kabin rayının plan kutusu.

    Kol HEP RAYDAN KASNAĞA DOĞRUDUR:  mafsal rayın plakasında, kasnak ortada,
    ağırlık uçta.  Eskiden ağırlık duvara sığmayınca kol öbür yöne dönüyordu
    ( kasnağın öbür yanına ) — kollu gergide bu, plakanın raydan kopması olur;
    ağırlık sığmıyorsa regülatörün yeri değişir ( kopru._regulator_yeri ).
    Plaka rayın tabanının arka yüzünde ( duvar yanında — tırnaklar tabanı plakaya
    bastırır ), kontak plakanın arkasında."""
    gx, gy = kutu_merkezi(kasnak)
    yon, yan = gergi_yonu(g, kasnak)
    K = gergi_geometrisi(S, kasnak)["kutular"]

    def plan(s, x0, x1):
        y0, y1 = sorted((gy + yon * s[0], gy + yon * s[1]))
        return (min(x0, x1), y0, max(x0, x1), y1)

    ke, ae = S["gergi_kasnak_eni"] / 2.0, S["gergi_agirlik_eni"] / 2.0
    arka = ray[2] if yan > 0 else ray[0]  # rayın tabanının arka yüzü
    pa = arka + yan * parcalar.GERGI_PLAKA[3]  # plakanın arka yüzü
    return {
        "kol": plan(K["kol"], gx - ke, gx + ke),
        "agirlik": plan(K["agirlik"], gx - ae, gx + ae),
        "plaka": plan(K["plaka"], arka, pa),
        "kontak": plan(K["kontak"], pa, pa + yan * parcalar.GERGI_KONTAK_DERIN),
    }


def _gergi_rayda(kasnak, ry):
    """Plakanın olukları rayın üstüne düşmeli:  kasnak ile ray ekseni arası
    oluğun boyunca ( PFB R4K:  175 mm'lik oluklar )."""
    kac = abs(kutu_merkezi(kasnak)[1] - ry)
    cap = kasnak[3] - kasnak[1]
    lo, hi = parcalar.gergi_ray_araligi(cap)
    if lo - 0.5 <= kac <= hi + 0.5:
        return []
    return [
        sorun.Sorun(
            f"Regülatör gergisinin raya bağlantı plakası kabin rayına oturmuyor:  kasnak ile ray "
            f"ekseni arası {kac:.0f} mm — Ø{sayi_metni(cap)} kasnakta {lo:.0f} – {hi:.0f} olmalı ( kollu gergi, "
            "plakanın oluğu 175 mm ) — regülatör kaçıklığını değiştirin.",
            _PARCA["plaka"] + ("kabin_ray",),
            "kuyu_dibi",
        )
    ]


def _girdi_hatalari(kd):
    """Kuyu dibi girdisinin eksikleri:  [ ileti ]."""
    hata = []
    for alan, secenek in (("siginma_tipi", tuple(SIGINMA)), ("regulator_yan", YANLAR)):
        if kd.get(alan) not in secenek:
            hata.append(f"kuyu_dibi.{alan}: {secenek} içinden olmalı ( {kd.get(alan)!r} ).")
    for alan in ("kabin_tampon_adedi", "agirlik_tampon_adedi"):
        if kd.get(alan) not in TAMPON_ADETLERI:
            hata.append(f"kuyu_dibi.{alan}: {TAMPON_ADETLERI} içinden olmalı ( {kd.get(alan)!r} ).")
    for alan in ("derinlik", "regulator_kaciklik", "regulator_kasnak_capi"):
        v = kd.get(alan)
        if (
            not isinstance(v, (int, float))
            or isinstance(v, bool)
            or (alan != "regulator_kaciklik" and v <= 0)
        ):
            hata.append(f"kuyu_dibi.{alan}: sayı olmalı ( {v!r} ).")
    kuvvet = kd.get("kuvvetler")
    if kuvvet is not None:
        if not isinstance(kuvvet, dict) or set(kuvvet) not in (set(KUVVETLER), set(TABAN_KUVVETLERI)):
            hata.append(f"kuyu_dibi.kuvvetler: {KUVVETLER} girilmeli ( {kuvvet!r} ).")
        else:
            for ad in kuvvet:
                v = kuvvet[ad]
                #  Ray kuvveti sıfır olabilir ( ör. yük ekseni ray ekseninde );
                #  kuyu tabanı yükü olamaz
                if (
                    not isinstance(v, (int, float))
                    or isinstance(v, bool)
                    or v < 0
                    or (v == 0 and not ad.startswith(("Fx", "Fy")))
                ):
                    hata.append(f"kuyu_dibi.kuvvetler.{ad}: pozitif sayı ( N ) olmalı ( {v!r} ).")
    for adet, ara in (
        ("kabin_tampon_adedi", "kabin_tampon_arasi"),
        ("agirlik_tampon_adedi", "agirlik_tampon_arasi"),
    ):
        if kd.get(adet) == 2:
            v = kd.get(ara)
            if not isinstance(v, (int, float)) or isinstance(v, bool) or v <= 0:
                hata.append(f"kuyu_dibi.{ara}: iki tamponda tamponlar arası girilmeli ( {v!r} ).")
    return hata


@istek_onbellegi.sakla
def yerlesim(g, cizim_sabitleri=None):
    """Kuyu dibinin yerleşimi — çizim de doğrulama da bunu kullanır."""
    S = sabitler.sabitler(g.get("_cizim_sabitleri") if cizim_sabitleri is None else cizim_sabitleri)
    kd = g.get("kuyu_dibi") or {}
    hata = _girdi_hatalari(kd)
    if hata:
        return sorun.durdu(hata)

    taban = geometri.plan(g, S, kapi_duzeyi=False)
    G, D = g["kuyu"]["genislik"], g["kuyu"]["derinlik"]
    kabin = eleman_kutusu(next(el for el in taban if el.get("ad") == "kabin_dis"))
    blok = eleman_kutusu(next(el for el in taban if el.get("ad") == "agirlik_blok"))
    kabin_raylari = raylari_topla(taban, "kabin_ray")
    agirlik_raylari = raylari_topla(taban, "agirlik_ray")
    konsollar = [eleman_kutusu(el) for el in taban if el["katman"] == "KONSOL" and el["tip"] == "dikdortgen"]
    ag_yan = g["agirlik"]["yeri"] if g["agirlik"]["yeri"] in ("Sağ", "Sol") else None
    ry = g["kabin_ray"]["kapi_arasi"]
    kabin_tamponlari, agirlik_tamponlari = _tamponlar(kd, S, (kabin[0] + kabin[2]) / 2.0, ry, blok, ag_yan)
    perde = _perde(ag_yan, blok, kabin, konsollar, kabin_raylari, agirlik_raylari)

    #  ── REGÜLATÖR GERGİ KASNAĞI ──────────────────────────────────────
    #  Seçilen yandaki kabin rayının hizasında, ray ekseninin kaciklik kadar
    #  arkasında;  planda kasnak yandan görünür ( boyu çap, eni sabit ).
    ray = kabin_raylari[-1] if kd["regulator_yan"] == "Sağ" else kabin_raylari[0]
    gx, gy = kutu_merkezi(ray)[0], ry + kd["regulator_kaciklik"]
    dg_, eg = kd["regulator_kasnak_capi"] / 2.0, S["gergi_kasnak_eni"] / 2.0
    gergi = (gx - eg, gy - dg_, gx + eg, gy + dg_)
    gergi_donanim = gergi_parcalari(g, S, gergi, ray)
    hata += _gergi_rayda(gergi, ry)

    #  m.5.2.5.5.1 e:  perdenin ucu ile duvar arasında 0,30 m'den büyük boşluk
    #  kalıyorsa o bölge de korunur — perde o yanda duvara ya da araya giren
    #  ilk sabit parçaya ( konsol, kabin rayı, tampon, gergi, en alt durağın kapı
    #  ünitesi ) uzar.  Perde ile duvar arasında kalan bölge ağırlığın korunan
    #  alanıdır:  merdiven oraya saklanmaz.  ( Eskiden perde ağırlık raylarının
    #  hizasında bitiyordu;  standart düzenlerin çoğunda ucu ile duvar arası
    #  340 – 365 mm kalıyordu. )  Perde kuyu tabanından en az 2,0 m yükseğe çıkar
    #  ( m.5.2.5.5.1 b ):  kabinin yoluna ( kabin kapısının cebi — kabin en
    #  alttayken o yüksekliğin içine iner ) uzayamaz, ondan KABIN_YOLU_ACIKLIGI
    #  önce biter.  Eskiden kat kapısının ünitesine dek uzuyor, örnek projelerde
    #  ve "1250 KG"de kabin kapısının cebinin içinden geçiyordu.
    kapi_unitesi = [
        eleman_kutusu(el)
        for el in taban
        if el.get("ad") in ("kapi_kasasi", "kat_esigi", "kanat_cebi") and el["tip"] == "dikdortgen"
    ]
    a = KABIN_YOLU_ACIKLIGI
    perde_yolu = [
        (k[0] - a, k[1] - a, k[2] + a, k[3] + a)
        for k in kabinin_yolu(g, S, taban, standart.AGIRLIK_PERDESI_YUKSEKLIGI - kd["derinlik"])
    ]
    perde, korunan, perde_donusu = _perdeyi_uzat(
        perde,
        ag_yan,
        G,
        D,
        konsollar + kabin_raylari + kabin_tamponlari + [gergi] + list(gergi_donanim.values()),
        kapi_unitesi + perde_yolu,
    )
    sabit = (
        konsollar
        + kabin_raylari
        + agirlik_raylari
        + [blok]
        + kabin_tamponlari
        + agirlik_tamponlari
        + [gergi]
        + list(gergi_donanim.values())
        + korunan
    )
    merdivenler = merdiven_adaylari(
        g,
        kd,
        S,
        sabit + kapi_unitesi + [esik_alti_saci_izi(g, S)],
        kabinin_yolu(g, S, taban, MERDIVEN_ESIK_USTU),
    )
    hata += _cakismalar(
        G,
        D,
        kabin,
        blok,
        konsollar,
        kabin_raylari,
        agirlik_raylari,
        kabin_tamponlari,
        agirlik_tamponlari,
        gergi,
        gergi_donanim,
    )
    tip = kd["siginma_tipi"]
    merdiven, siginma = _merdiven_ve_siginma(
        merdivenler, lambda ek, h: _siginma_yeri(g, S, taban, tip, kabin, perde, ag_yan, sabit + ek, h), hata
    )
    return {
        "taban": taban,
        "kabin": kabin,
        "blok": blok,
        "kabin_raylari": kabin_raylari,
        "agirlik_raylari": agirlik_raylari,
        "kabin_tamponlari": kabin_tamponlari,
        "agirlik_tamponlari": agirlik_tamponlari,
        "perde": perde,
        "perde_donusu": perde_donusu,
        "gergi": gergi,
        "gergi_donanim": gergi_donanim,
        "merdiven": merdiven,
        "merdiven_notu": _merdiven_notu(kd, merdiven),
        "siginma": siginma,
        "siginma_tipi": tip,
        "hata": hata,
        "S": S,
        "ag_yan": ag_yan,
    }


def _tamponlar(kd, S, kx, ry, blok, ag_yan):
    """TAMPONLAR:  kabin tamponu kabin ekseninde, ray ekseni üstünde durur
    ( referans proje ve LiftDesigner paftaları ).  İki tamponda ray ekseni
    boyunca simetrik.  Ağırlık tamponu ağırlığın ortasında;  iki tamponda
    ağırlığın boyu doğrultusunda simetrik.  ( kabin tamponları, ağırlık tamponları )"""
    t = S["tampon_taban"] / 2.0

    def _tampon(cx, cy):
        return (cx - t, cy - t, cx + t, cy + t)

    if kd["kabin_tampon_adedi"] == 1:
        kabin_tamponlari = [_tampon(kx, ry)]
    else:
        a = kd["kabin_tampon_arasi"] / 2.0
        kabin_tamponlari = [_tampon(kx - a, ry), _tampon(kx + a, ry)]
    bx, by = kutu_merkezi(blok)
    if kd["agirlik_tampon_adedi"] == 1:
        agirlik_tamponlari = [_tampon(bx, by)]
    else:
        a = kd["agirlik_tampon_arasi"] / 2.0
        agirlik_tamponlari = (
            [_tampon(bx, by - a), _tampon(bx, by + a)]
            if ag_yan
            else [_tampon(bx - a, by), _tampon(bx + a, by)]
        )
    return kabin_tamponlari, agirlik_tamponlari


def _perde(ag_yan, blok, kabin, konsollar, kabin_raylari, agirlik_raylari):
    """KARŞI AĞIRLIK PERDESİ  ( m.5.2.5.5.1 ):  ağırlığın kuyuya bakan yüzünde,
    ağırlık rayları arasının tamamı boyunca ( d:  en az ağırlığın genişliği
    kadar ).  Ağırlık ile ona en yakın parça arasındaki boşluğun ortasından
    geçer.  ( x0, y0, x1, y1 ) çizgisi."""
    ar = _birlesim(agirlik_raylari)
    if ag_yan == "Sol":
        komsu = min([k[0] for k in konsollar + kabin_raylari if k[0] > blok[2]] + [kabin[0]])
        px = (blok[2] + komsu) / 2.0
        return (px, ar[1], px, ar[3])
    if ag_yan == "Sağ":
        komsu = max([k[2] for k in konsollar + kabin_raylari if k[2] < blok[0]] + [kabin[2]])
        px = (blok[0] + komsu) / 2.0
        return (px, ar[1], px, ar[3])
    py = (blok[1] + kabin[3]) / 2.0
    return (ar[0], py, ar[2], py)


def merdiven_adaylari(g, kd, S, sabit, yol):
    """MERDİVEN  ( m.5.2.2.4 · Ek F ):  sabit merdivenin ( Tip 1 ) yerleri, tercih
    sırasıyla — yan duvara yaslı ( kapıya yakın yan önce ), sonra kapının yanında
    ön duvara yaslı ( yan duvar kapıdan 800 mm'den uzaksa — geniş kuyu;  Ek F.5 b
    yalnız kapı kenarına uzaklığı sınırlar ).  Çizilen, sığınma alanının yerini
    kapatmayan ilkidir ( _merdiven_ve_siginma ).  Kuyu dibi 2,5 m'yi aşıyorsa
    merdiven değil erişim kapısı gerekir — çizilmez ( mimarinindir );  VERİLER'in
    notu ve hesabın uyarısı söyler ( standart.KUYU_DIBI_KAPISI_NOTU ).  Kutular.

    sabit:  merdivenin binemeyeceği sabit parçalar — kuyu dibinin donanımı ve
    ( merdiven eşiğin 1,10 m üstüne uzandığı için — Ek F.2.3 ) en alt kat
    kapısının ünitesi ile eşik altı sacı.  yol:  kabinin yolu ( kabinin_yolu );
    merdiven ondan en az KABIN_YOLU_ACIKLIGI uzakta durur.  Eskiden ikisi de
    engel değildi:  223 çizilen standart düzenin 60'ında merdiven en alt kapının
    kanat cebine, kasasına, eşik altı sacına giriyordu;  48'inde kabin kapısının
    cebi ( kabinle iner ) merdivenin içinden geçiyordu.

    YERİ YOKSA ÇİZİM REDDEDİLMEZ ( 27 Kas — kullanıcı:  "merdiven hiç bir türlü
    çizime engel olmamalı … gerçekten kuyuya sığan bir asansörü reddetmek fazla
    sert" ):  m.5.2.2.4 b erişim kapısı YA DA Ek F'nin altı tipinden birini ister,
    program yalnız Tip 1'i bilir ( saklıyken de eşiğin 1,10 m üstüne uzanır ).
    Boş listede merdiven çizilmez, not söyler ( _merdiven_notu — katlanır, tabanda
    saklanan merdiven ya da kapı sahada seçilir;  yeri ürüne bağlı, uydurulmaz ).
    Eskiden sorundu:  kullanıcının kuyusu ( 800 kg, kabin 1350 × 1400, kapı 900,
    1800 × 2700, ağırlık arkada ) yalnız bu yüzden reddediliyor, seçici 1830
    istiyordu."""
    if kd["derinlik"] > MERDIVEN_AZAMI_DERINLIK:
        return []
    G, D = g["kuyu"]["genislik"], g["kuyu"]["derinlik"]
    kp = g["kapi"]
    x0, x1 = kp["sol_pay"], kp["sol_pay"] + kp["genislik"]
    me, md = S["merdiven_eni"], S["merdiven_derinlik"]
    a = KABIN_YOLU_ACIKLIGI

    def engeller(k):
        """k'ye binen sabit parçalar ve kabinin yolundan a'dan yakın olanlar:
        [ ( kutu , pay ) ]."""
        return [(p, 0.0) for p in sabit if ortusur(k, p)] + [(p, a) for p in yol if ortusur(k, p, a)]

    #  Kapıya en yakın boş yer:  merdiven binen parçanın öbür kenarına atlar ( ona
    #  yaslanır ).  Eskiden 25 mm adımla aranıyordu:  kasaya yaslanınca tam sığan
    #  yer ( örnek, regülatör sağda −440:  kasa ile duvar arası 350 ) atlanıyordu.
    yanlar = []
    for yan, mx0, kenar in (("Sol", 0.0, x0), ("Sağ", G - md, x1)):
        y = 0.0
        while y + me <= D:
            k = (mx0, y, mx0 + md, y + me)
            eng = engeller(k)
            if not eng:
                #  Ek F.5 b:  kat girişinin kenarından merdivene
                dx = max(0.0, k[0] - kenar, kenar - k[2])
                uzak = (dx**2 + k[1] ** 2) ** 0.5
                if uzak <= MERDIVEN_KAPI_AZAMI:
                    yanlar.append((uzak, y, yan, k))
                break
            y = max(p[3] + pay for p, pay in eng)
    #  Ön duvarda, kapı boşluğunun iki yanında ( eni ön duvar boyunca ) — yan duvarlardan
    #  sonra ( 27 Kas'a dek yalnız yan duvarda yer yokken aranırdı:  ilk aday aynı )
    onler = []
    for yon, kenar in ((-1.0, x0), (1.0, x1)):
        x = kenar if yon > 0 else kenar - me
        while 0.0 <= x and x + me <= G:
            k = (x, 0.0, x + me, md)
            uzak = max(0.0, k[0] - kenar, kenar - k[2])
            if uzak > MERDIVEN_KAPI_AZAMI:
                break
            eng = engeller(k)
            if not eng:
                onler.append((uzak, 0.0, "Ön", k))
                break
            x = max(p[2] + pay for p, pay in eng) if yon > 0 else min(p[0] - pay for p, pay in eng) - me
    return [a[3] for a in sorted(yanlar)] + [a[3] for a in sorted(onler)]


def _merdiven_ve_siginma(merdivenler, siginma_yeri, hata):
    """MERDİVEN SIĞINMA ALANININ YERİNİ KAPATMAZ ( 27 Kas — merdiven çizime engel
    değildir ):  merdivenin yerleri ( merdiven_adaylari ) sırayla denenir,
    sığınma alanının yer bulduğu ilki çizilir.  Hiçbiriyle yer yoksa ama
    merdivensiz varsa merdiven çizilmez ( _merdiven_notu söyler );  merdivensiz de
    yoksa ret gerçektir:  merdiven bugünkü gibi ilk yerinde, sorun sığınmanındır.
    Merdiven kabinin yolundan ( gövdesi dahil ) en az KABIN_YOLU_ACIKLIGI uzak
    durduğu için kabinin altındaki sığınmaya binmez;  yalnız sığınma kuyu
    tabanının başka yerine kayınca ( _siginma_yeri ) karşılaşırlar.

    siginma_yeri( ek engeller , hata listesi ):  _siginma_yeri'nin çağrısı.
    Döner ( merdiven ya da None , sığınma ya da None )."""
    for m in merdivenler:
        h = []
        s = siginma_yeri([m], h)
        if s is not None:
            return m, s
    h = []
    s = siginma_yeri([], h)
    hata += h
    return (merdivenler[0] if s is None and merdivenler else None), s


def _merdiven_notu(kd, merdiven):
    """Merdiven çizilmediyse ( yeri yok — merdiven_adaylari ) VERİLER'in ve ekranın
    notu ( standart.KUYU_DIBI_MERDIVEN_NOTU );  çizildiyse ya da kuyu dibi 2,50 m'yi
    aşıyorsa ( erişim kapısı notu — standart.KUYU_DIBI_KAPISI_NOTU ) None."""
    if merdiven is not None or standart.kuyu_dibi_kapisi_gerekir(kd["derinlik"]):
        return None
    return standart.KUYU_DIBI_MERDIVEN_NOTU


def _cakismalar(
    G,
    D,
    kabin,
    blok,
    konsollar,
    kabin_raylari,
    agirlik_raylari,
    kabin_tamponlari,
    agirlik_tamponlari,
    gergi,
    gergi_donanim,
):
    """ÇAKIŞMALAR:  tamponlar, gergi ve donanımı kuyunun içinde, raylara ve
    konsollara değmeden;  tamponlar kabinin / ağırlığın altında."""
    hata = []
    for ad, liste in (
        ("kabin tamponu", kabin_tamponlari),
        ("ağırlık tamponu", agirlik_tamponlari),
        ("regülatör gergisi", [gergi]),
    ):
        for k in liste:
            if k[0] < 0 or k[1] < 0 or k[2] > G or k[3] > D:
                hata.append(
                    sorun.Sorun(
                        f"{cumle_basi(ad)} kuyunun dışına taşıyor.",
                        _PARCA[ad],
                        "kuyu_dibi",
                        fark=sorun.icinde(k, G, D),
                    )
                )
            elif any(ortusur(k, p) for p in konsollar + kabin_raylari + agirlik_raylari):
                hata.append(
                    sorun.Sorun(
                        f"{cumle_basi(ad)} bir ray ya da konsolla çakışıyor.",
                        _PARCA[ad] + _RAYLAR,
                        "kuyu_dibi",
                        fark=min(sorun.ayrik(k, p) for p in konsollar + kabin_raylari + agirlik_raylari),
                    )
                )
    for ad, parca in gergi_donanim.items():
        if parca[0] < 0 or parca[1] < 0 or parca[2] > G or parca[3] > D:
            hata.append(
                sorun.Sorun(
                    f"Regülatör gergisinin {GERGI_PARCA[ad]} kuyunun dışına taşıyor.",
                    _PARCA[ad],
                    "kuyu_dibi",
                    fark=sorun.icinde(parca, G, D),
                )
            )
        elif ad == "agirlik" and min(parca[0], parca[1], G - parca[2], D - parca[3]) < girdi.ASGARI_ACIKLIK:
            #  Eskiden örnekte arka duvara 3 mm kalıyordu:  pratikte değiyordu
            hata.append(
                sorun.Sorun(
                    f"Regülatör gergisinin ağırlığı duvara "
                    f"{sayi_metni(min(parca[0], parca[1], G - parca[2], D - parca[3]))} mm ( en az "
                    f"{sayi_metni(girdi.ASGARI_ACIKLIK)} — çizimin çakışma payı ) — regülatör kaçıklığını değiştirin.",
                    _PARCA["agirlik"],
                    "kuyu_dibi",
                    fark=sorun.icinde(parca, G, D) - girdi.ASGARI_ACIKLIK,
                )
            )
        #  Plaka ve kontak bağlı olduğu rayın arkasındadır ( konsollar gibi );  kol o
        #  rayın yanında biter ( oluk aralığı — _gergi_rayda ), öbür raylara
        #  değmemeli;  ağırlık hiçbir raya.
        engeller = kabin_tamponlari + agirlik_tamponlari
        if ad == "agirlik":
            engeller += kabin_raylari + agirlik_raylari
        elif ad == "kol":
            gx_ = kutu_merkezi(gergi)[0]  # bağlı olduğu ray:  kasnakla aynı x çizgisinde
            engeller += [r for r in kabin_raylari if not r[0] <= gx_ <= r[2]] + agirlik_raylari
        if any(ortusur(parca, p) for p in engeller):
            hata.append(
                sorun.Sorun(
                    f"Regülatör gergisinin {GERGI_PARCA[ad]} tampona ya da raya çarpıyor — "
                    "regülatörün yerini ( kaçıklığı ya da yanı ) değiştirin.",
                    _PARCA[ad] + ("kabin_tamponu", "agirlik_tamponu") + _RAYLAR,
                    "kuyu_dibi",
                    fark=min(sorun.ayrik(parca, p) for p in engeller),
                )
            )
    for k in agirlik_tamponlari:
        if not (blok[0] <= kutu_merkezi(k)[0] <= blok[2] and blok[1] <= kutu_merkezi(k)[1] <= blok[3]):
            hata.append(
                sorun.Sorun(
                    "Ağırlık tamponu karşı ağırlığın altına düşmüyor — tamponlar arasını daraltın.",
                    ("agirlik_tamponu",),
                    "kuyu_dibi",
                )
            )
    for k in kabin_tamponlari:
        if not (kabin[0] <= kutu_merkezi(k)[0] <= kabin[2]):
            hata.append(
                sorun.Sorun(
                    "Kabin tamponu kabinin altına düşmüyor — tamponlar arasını daraltın.",
                    ("kabin_tamponu",),
                    "kuyu_dibi",
                )
            )
    if len(kabin_tamponlari) == 2 and ortusur(*kabin_tamponlari):
        hata.append(
            sorun.Sorun(
                "İki kabin tamponu üst üste biniyor — tamponlar arasını açın.",
                ("kabin_tamponu",),
                "kuyu_dibi",
            )
        )
    if len(agirlik_tamponlari) == 2 and ortusur(*agirlik_tamponlari):
        hata.append(
            sorun.Sorun(
                "İki ağırlık tamponu üst üste biniyor — tamponlar arasını açın.",
                ("agirlik_tamponu",),
                "kuyu_dibi",
            )
        )
    return hata


def _siginma_yeri(g, S, taban, tip, kabin, perde, ag_yan, engel, hata):
    """SIĞINMA ALANI  ( Çizelge 4 ):  kabinin izinin altında ( yüksekliği
    kabinin altına göre hesaplanır ), sabit donanıma basmadan, kapıya ve kabin
    eksenine en yakın yere.  Kutu ya da None.

    Kabin altı askıda kasnaklar ve aralarındaki halat kabinin tabanından
    aşağıdadır;  alt şase kirişi, patenler, fren bloğu, en alt durağın eşik
    altı sacı da alanın yüksekliğine inebilir ( sarkan_parcalar ):  alan önce
    onların altına düşmeyen yerde
    aranır ( yoksa onların altında — yüksekliği düşey kesit denetler ).  Eskiden kasnak
    planda hiç engel sayılmıyordu:  alan kapıya yakın diye kasnağın köşesine
    giriyor, kasnaktan birkaç santim ötede tam yükseklik varken proje
    "sığınma yüksekliği 945 < 1000" diye reddediliyordu.

    Kabinin altında yer yoksa kuyu tabanının başka bir yeri:  m.5.2.5.8.1
    yalnız "kuyu tabanında engelsiz bir alan" ister ( kabinin izinin dışında
    üstünde kabin yoktur ).  Karşı ağırlığın indiği şerit ( perdenin ötesi )
    sayılmaz.  Küçük kabinde ( 900 × 1.000 ) ortadaki tamponun iki yanı
    500'e yetmiyor, proje reddediliyordu."""
    G, D = g["kuyu"]["genislik"], g["kuyu"]["derinlik"]
    kx = (kabin[0] + kabin[2]) / 2.0
    alcak = kabin_alti_askisi(g, S, taban) + sarkan_parcalar(g, S, taban, SIGINMA_YUKSEKLIK[tip])
    #  En alt durağın eşik altı sacı da kuyuya sarkar ( sabit;  m.5.2.5.3.2 )
    if g["kuyu_dibi"]["derinlik"] + girdi.esik_alti_saci(g, S)["alt"] < SIGINMA_YUKSEKLIK[tip]:
        alcak.append(esik_alti_saci_izi(g, S))
    bolge = (max(0.0, kabin[0]), max(0.0, kabin[1]), min(G, kabin[2]), min(D, kabin[3]))
    if ag_yan == "Sağ":
        agirlik_seridi = (perde[0], 0.0, G, D)
    elif ag_yan == "Sol":
        agirlik_seridi = (0.0, 0.0, perde[0], D)
    else:
        agirlik_seridi = (0.0, perde[1], G, D)
    adaylar = []
    for bolge_, engeller, kenar in (
        (bolge, engel + alcak, False),
        (bolge, engel + alcak, True),
        (bolge, engel, False),
        (bolge, engel, True),
        ((0.0, 0.0, G, D), engel + alcak + [agirlik_seridi], False),
        ((0.0, 0.0, G, D), engel + alcak + [agirlik_seridi], True),
    ):
        adaylar = [
            (round(k[1], 3), abs((k[0] + k[2]) / 2.0 - kx), k)
            for w, h in {SIGINMA[tip], SIGINMA[tip][::-1]}
            for k in geometri.en_alt_yer_adaylari(bolge_, w, h, engeller, kenar)
        ]
        if adaylar:
            break
    if adaylar:
        return min(adaylar)[2]
    a, b = SIGINMA[tip]
    hata.append(
        sorun.Sorun(
            f"Kuyu dibinde {tip.lower()} tipi sığınma alanına ( {sayi_metni(a)} × {sayi_metni(b)} mm, "
            "TS EN 81-20 Çizelge 4 ) yer yok — tamponlar, gergi ve karşı "
            "ağırlığın şeridi dışında kalmalı.",
            #  Merdiven yok:  sığınmanın yerini kapatamaz ( _merdiven_ve_siginma — 27 Kas )
            ("siginma", "kabin_tamponu", "agirlik_tamponu", "gergi"),
            "kuyu_dibi",
        )
    )
    return None


def dogrula(g):
    hata = geometri.dogrula(g)
    #  Sorunlu kipte ( cizim/sorunlu.py ) ilk hatada durulmaz:  çare bulucu gizli
    #  kalan sorunları da görür ( uclar/care_uclari.py ).  Kip kapalıyken aynı.
    if hata and not sorunlu.acik():
        return hata
    return hata + yerlesim(g)["hata"]


def ciz(g, cizim_sabitleri=None):
    """Kuyu dibi planının elemanları."""
    Y = yerlesim(g, cizim_sabitleri)
    k = g["kuyu"]
    G, D, don = k["genislik"], k["derinlik"], k["duvar_on"]
    e = [el for el in Y["taban"] if el["katman"] in _PLANDAN_KATMAN and el["tip"] != "yazi"]
    #  Tek kuyunun ortak çiziminde komşunun yeri kapalı ( geometri.cit )
    e = geometri.cit(g) + e

    #  Kat kapısı:  yalnız yer göstermek için, kesik ( kabin bu kesitte yok )
    kp = g["kapi"]
    e.append(eleman.ad(eleman.dikdortgen("GIZLI", kp["sol_pay"], -don, kp["genislik"], don), "kapi_izi"))
    e += _donanim(Y, parcalar.tampon_tipi((g.get("veri") or {}).get("tampon")))
    #  Kuyu grubunun açık arasında iki kuyu dibi arasındaki perde ( m.5.2.5.5.2.1 )
    e += geometri.grup_perdesi(g)

    #  ── YAZILAR ──────────────────────────────────────────────────────
    #  Kuyu tabanına yük aktaran noktalar ( kutuları en sonda, ölçülerden sonra
    #  yerleşir ki onlara da binmesin )
    kv = g["kuyu_dibi"].get("kuvvetler")
    noktalar = _yuk_noktalari(g, Y, kv)
    gr, p = Y["gergi"], Y["perde"]
    e.append(
        eleman.yazi(
            kutu_merkezi(gr)[0] - (80 if gr[0] > G / 2 else -80),
            kutu_merkezi(gr)[1],
            "REGÜLATÖR GERGİSİ",
            uslup.NORMAL,
            aci=90,
        )
    )
    #  Perde yazısı ağırlıkla perde arasındaki boşluğa, tamponun yanına
    #  denk gelmeyen yarıya yazılır — yük okları yerleştikten sonra ( en sonda ),
    #  okların geçtiği yerden kaydırılarak.
    bl = Y["blok"]
    tamp = _birlesim(Y["agirlik_tamponlari"])
    if p[0] == p[2]:
        perde_yazisi = ((p[0] + (bl[2] if Y["ag_yan"] == "Sol" else bl[0])) / 2.0, (tamp[3] + p[3]) / 2.0, 90)
    else:
        perde_yazisi = ((tamp[2] + p[2]) / 2.0, (p[1] + bl[1]) / 2.0, 0)

    e += _olculer(g, Y)
    siginma_olculeri = _siginma_olculeri(Y["siginma"], G, D, e) if Y["siginma"] else []
    e += siginma_olculeri
    e = [el for el in e if not (el["tip"] == "olcu" and el["uzunluk"] < 1e-6)]
    #  Yük kutuları, merdiven ve perde yazısı ölçü yazılarına göre konur:  yazılar
    #  kopukluk için kaydırılmaz ( geometri.yazilari_yerlestir )
    geometri.yazilari_yerlestir(e, kopuk=False)
    _yaziyi_araliga_al(e, [o for o in siginma_olculeri if o["uzunluk"] >= 1e-6])
    if geometri.olcu_kipi():  # ölçü çözümlemesi:  ölçüler yukarıda bitti
        return e
    if Y["merdiven"]:
        e.append(_merdiven_yazisi(Y["merdiven"], G, e))
    e += _yuk_etiketleri(e, noktalar, G, D)
    e.append(eleman.ad(_perde_yazisi(e, perde_yazisi, p), "perde_yazi"))
    e += geometri.grup_perdesi_adi(e)
    #  Ray konsoluna yatay yükler:  sağdaki ölçülerin ( ve kuyunun dışına konmuş
    #  yük kutularının ) dışında, kuyunun üst hizasından.  Yük kutularından
    #  SONRA:  dışarıdaki kutu tablonun yerine taşıyordu.
    #  Tek kuyunun ortak çiziminde soldaki asansörün tablosu kuyunun solunda,
    #  başında asansörün adıyla ( iki asansörün tablosu ayrı okunur )
    if kv and "Fx_kabin" in kv:
        komsu = geometri.komsu_yani(g)
        ad = g["proje"]["asansor"] if komsu else None
        s1 = G + k["duvar_sag"] + 120 + geometri.SIRA_ARASI
        b = geometri.sinir(geometri.citsiz(e))
        if komsu == "Sağ":
            x = min(-k["duvar_sol"] - 120 - geometri.SIRA_ARASI - 250, b[0] - 150) - _tablo_eni(kv, ad)
        else:
            x = max(s1 + 250, b[2] + 150)
        e += _kuvvet_tablosu(kv, x, D - 20, ad)
    #  Parçaya ( ara kiriş, gergi ... ) binen ölçü yazıları, yük kutuları
    #  konduktan sonra ölçüleri boyunca boş yere kayar ( girdi taraması, 4 Eki ).
    #  Önce kaydırılınca bir düzende yük kutusuna yer kalmıyordu.
    geometri.parcadan_kaydir(e, ek_katman=("YUK",))
    if not perde_yazisi[2]:
        _perde_yazisini_kurtar(e, perde_yazisi, p)
    return e


def _perde_yazisini_kurtar(e, yer, p):
    """ARKADAKİ AĞIRLIK KABİNE YAKINKEN ( makine daireli 1:1'de kabine göre konur —
    kopru._arka_agirlik_kabine_gore:  perde bloğun 65 mm önünde ) perde yazısı perde
    ile ağırlık arasına sığmaz, maskesi parçanın kenarını siler.  Çoğu düzende bunu
    çizimlerin son adımı düzeltir ( geometri.etiketleri_ayir:  yazıyı en az kaydırarak
    kenardan uzaklaştırır ) — ama yazıyı KISALTAMAZ:  perdenin kuyu yanında sığınmanın
    ölçü sırası varken tam ad hiçbir yere sığmaz ve kenar silinmiş kalır ( girdi
    taraması, 15 Kas:  450 / 1600 Arka MD ).  Yalnız o durumda yazı burada, perdenin
    KUYU YANINA, gerekirse kısaltılarak konur ( _perde_yazisi ).  Son adımın
    temizlediği yazıya dokunulmaz;  yeni yer de kenar siliyorsa eski yer kalır."""

    def ayir(liste):
        i = next((n for n, el in enumerate(liste) if el.get("ad") == "perde_yazi"), None)
        return i, (None if i is None else liste[:i] + liste[i + 1 :])

    i, kalan = ayir(e)
    if i is None or not _kenar_siler(kalan, e[i]):
        return
    son = geometri.etiketleri_ayir(copy.deepcopy(e))
    j, son_kalan = ayir(son)
    if j is not None and not _kenar_siler(son_kalan, son[j]):
        return
    yedek = _perde_yazisi(kalan, (yer[0], p[1] - (uslup.NORMAL + 30.0) / 2.0, 0), p)
    if not _kenar_siler(kalan, yedek):
        e[i] = eleman.ad(yedek, "perde_yazi")


#  Maskenin sildiği çizginin sayılmayan boyu:  kalite karnesinin eşiği ( geometri.
#  MASKE_ESIGI kâğıtta mm ) — kuyu dibi 1/20'de çizilir
_MASKE_ESIGI = geometri.MASKE_ESIGI * 20.0


def _yaziyi_araliga_al(e, siradakiler):
    """Sığınma ölçüsünün yazısının maskesi bir parçanın / duvarın kenarını siliyorsa yazı
    kendi aralığının içinde, ortaya en yakın temiz yere kayar:  aralığın ortasında parça
    ( regülatör gergisi ) var diye yazı duvarın üstüne, ucun dışına çıkıyordu ( "690" — 8 Kas
    çizim denetimi 8. adımı ).  Temiz yer yoksa yerinde kalır."""
    kenarlar = geometri.KenarIzgarasi(geometri.parca_kenarlari(e))
    olculer = geometri.OlcuIzgarasi(e)

    def kenar_siler(m):
        return sum(geometri.kutudaki_boy(s, m) for s in kenarlar.adaylar(m)) > _MASKE_ESIGI

    for o in siradakiler:
        m0 = geometri.maske_kutusu(o)
        if not kenar_siler(m0):
            continue
        y_ = o["yazi"]
        i, anahtar = (0, "x") if o["yon"] == "yatay" else (1, "y")
        bas, son = sorted((o["a"][i], o["b"][i]))
        yari = (m0[2 + i] - m0[i]) / 2.0
        orta0 = (m0[2 + i] + m0[i]) / 2.0
        kaydirma = y_[anahtar] - orta0
        obur = [geometri.yazi_kutusu(x) for x in e if x is not o and x["tip"] == "olcu" and x.get("yazi")]
        obur += [geometri.sinir([x]) for x in e if x["tip"] == "yazi"]
        adaylar = sorted(
            (bas + yari + 10 * n for n in range(int(max(0.0, son - bas - 2 * yari) / 10) + 1)),
            key=lambda u: abs(u - (bas + son) / 2.0),
        )
        for u in adaylar:
            d = u - orta0
            m = (m0[0] + d, m0[1], m0[2] + d, m0[3]) if i == 0 else (m0[0], m0[1] + d, m0[2], m0[3] + d)
            boy, uc = olculer.silinen(m, o)
            if kenar_siler(m) or boy > _MASKE_ESIGI or uc or any(ortusur(m, b) for b in obur):
                continue
            y_[anahtar] = u + kaydirma
            break


def _cizgi_silmez(olculer, el):
    """Yazının maskesi ( geometri.maske_kutusu ) bir ölçü çizgisinden eşikten
    fazlasını silmiyor, ucunu örtmüyor mu — kalite karnesinin "maske ölçü
    çizgisini siliyor" kuralı ( olculer:  geometri.OlcuIzgarasi )."""
    boy, uc = olculer.silinen(geometri.maske_kutusu(el), el)
    return boy <= _MASKE_ESIGI and not uc


def _kenar_siler(e, el):
    """Yazının maskesi bir parça kenarından eşikten fazlasını siliyor mu — kalite
    karnesinin "maske parça / duvar kenarını siliyor" kuralı ( araclar/karne._maskeler )."""
    m = geometri.maske_kutusu(el)
    kenarlar = geometri.KenarIzgarasi(geometri.parca_kenarlari(e))
    return sum(geometri.kutudaki_boy(s, m) for s in kenarlar.adaylar(m)) > _MASKE_ESIGI


def _merdiven_yazisi(m, G, e):
    """MERDİVEN yazısı merdivenin boyunca, ölçüler yerleştikten sonra ( yük
    kutuları gibi ):  önce İÇİNE ( uslup.KUCUK — 1,8 mm;  350 × 100'lük merdivende
    265 mm, maskesi de içinde );  içinden bir ölçü çizgisi geçiyorsa ( maske
    onu silerdi ) 2,5 mm'de kuyunun içine doğru yanına ( 110 · 180 · … mm ) —
    bir parçaya, yazıya binmeyen, maskesi parça kenarını ya da ölçü çizgisini
    silmeyen ilk yere;  yoksa içine ( içine sığmıyorsa yanındaki ilk yere ).

    Eskiden yazı 2,5 mm'de ( 369 mm — sığmıyordu ) ölçülerden önce yanına
    yazılıyordu:  ön duvara yaslı merdivende ön duvarı kesip alttaki ölçü
    zincirine kayıyor, sığınmanın ölçü sırasını kesiyordu ( 4 Kas — kapı ünitesi
    engel olunca 148 düzende merdiven ön duvara geçti;  kullanıcı "içine
    sığdırılabilir" dedi ).  Yanındaki yer bir parçanın ( ağırlık rayı, konsol,
    tampon ) üstüne düşüyorsa yazı aynı doğrultuda dışarı kayar ( 175 – 190
    mm'lik merdivende yazı ağırlık rayının ayağını örtüyor, oradaki yük
    noktasından çıkan her ok onu kestiği için yük kutusu yer bulamıyordu ).
    Ön duvara yaslı merdivende yazı yatay, kuyunun yan duvarlarına taşmaz."""
    cx, cy = kutu_merkezi(m)
    yatay = m[2] - m[0] > m[3] - m[1]  # ön duvarda:  eni ön duvar boyunca
    boy, en = sorted((m[2] - m[0], m[3] - m[1]), reverse=True)
    ic = (
        [eleman.yazi(cx, cy, "MERDİVEN", uslup.KUCUK, aci=0 if yatay else 90)]
        if eleman.yazi_eni("MERDİVEN", uslup.KUCUK) <= boy - 40 and uslup.KUCUK <= en - 20
        else []
    )
    aralik = (110.0, 180.0, 250.0, 320.0, 390.0)
    if yatay:
        w = eleman.yazi_eni("MERDİVEN", uslup.NORMAL) / 2.0 + 20.0
        x = min(max(cx, w), G - w)
        #  Merdivenin hizasında, sonra kuyunun ortasına doğru kaydırılmış ( 27 Kas — dar merdiven
        #  ön duvarda yan duvara yakınsa hizadaki yazı yan duvar boyunca inen ara kirişe biniyordu )
        icerisi = 1.0 if x < G / 2 else -1.0
        xs = [x] + [min(max(x + icerisi * k * w, w), G - w) for k in (0.5, 1.0)]
        yan = [eleman.yazi(x_, cy + d, "MERDİVEN", uslup.NORMAL) for d in aralik for x_ in xs]
    else:
        yon = 1.0 if m[0] < G / 2 else -1.0
        yan = [eleman.yazi(cx + yon * d, cy, "MERDİVEN", uslup.NORMAL, aci=90) for d in aralik]
    olculer = geometri.OlcuIzgarasi(e)
    parca_kutulari = [
        geometri.sinir([el])
        for el in e
        if el["katman"] in geometri.PARCA_KATMANLARI and el.get("ad") != "merdiven" and el["tip"] != "yazi"
    ]
    kenarlar = geometri.KenarIzgarasi(geometri.parca_kenarlari(e))
    #  Başka yazılar ( taramanın ölçüsüyle:  kutular 2 mm'den fazla binmesin )
    yazilar = [geometri.sinir([el]) for el in e if el["tip"] == "yazi"]
    yazilar += [geometri.yazi_kutusu(el) for el in e if el["tip"] == "olcu" and el.get("yazi")]

    def temiz(y, icinde):
        k = geometri.sinir([y])
        if not _cizgi_silmez(olculer, y) or any(ortusur(k, b, -2.0) for b in yazilar):
            return False
        mk = geometri.maske_kutusu(y)
        return icinde or not (
            any(ortusur(k, p) for p in parca_kutulari)
            or sum(geometri.kutudaki_boy(s, mk) for s in kenarlar.adaylar(mk)) > _MASKE_ESIGI
        )

    secilen = next(
        (y for y, icinde in [(y, True) for y in ic] + [(y, False) for y in yan] if temiz(y, icinde)), None
    )
    if secilen is not None:
        return secilen
    if ic:
        return ic[0]
    #  Tam temiz yer yoksa ( küçük merdiven ) eski ölçüt:  bir parçaya binmeyen ilk yer
    engel = _engeller([el for el in e if el.get("ad") != "merdiven"])[0]
    return next((y for y in yan if not any(ortusur(geometri.sinir([y]), p) for p in engel)), yan[0])


def _kenarlari_bol(kutu, ortuler):
    """Dikdörtgenin kenarlarını üstündeki parçaların ( kutular ) örttüğü ve
    görünen kısımlarına böler:  ( görünen kenarlar [ [ p, q ] ], örtülenler [ ( p, q ) ] ).
    Örtünün kenarına denk gelen çizgi görünür sayılır."""
    x0, y0, x1, y1 = kutu
    gorunur, gizli = [], []
    for p, q in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
        yatay = p[1] == q[1]
        a, b = sorted((p[0], q[0])) if yatay else sorted((p[1], q[1]))
        sabit = p[1] if yatay else p[0]
        araliklar = []
        for k in ortuler:
            k0, k1, l0, l1 = (k[0], k[2], k[1], k[3]) if yatay else (k[1], k[3], k[0], k[2])
            if l0 < sabit < l1 and max(a, k0) < min(b, k1):
                araliklar.append((max(a, k0), min(b, k1)))
        kesim = sorted({a, b, *(v for ab in araliklar for v in ab)})
        for s0, s1 in zip(kesim, kesim[1:]):
            m = (s0 + s1) / 2.0
            u, v = ((s0, sabit), (s1, sabit)) if yatay else ((sabit, s0), (sabit, s1))
            if any(r0 <= m <= r1 for r0, r1 in araliklar):
                gizli.append((u, v))
            else:
                gorunur.append([u, v])
    return gorunur, gizli


def _gergi_konsol_altinda(Y):
    """Kabin rayının en alttaki konsolu ( kuyu tabanından konsol_ilk, konsol_yukseklik
    kalın ) gerginin plakasının ve kontağının üstündeyse tepeden bakınca onları
    örter:  { parça:  ( görünen kenarlar, örtülen kenarlar ) } — örtülen yoksa boş."""
    S = Y["S"]
    alt = S["konsol_ilk"] - S["konsol_yukseklik"]
    K = gergi_geometrisi(S, Y["gergi"])["kutular"]
    konsollar = [
        eleman_kutusu(el) for el in Y["taban"] if el["katman"] == "KONSOL" and el["tip"] == "dikdortgen"
    ]
    sonuc = {}
    for ad in ("plaka", "kontak"):
        if S["gergi_kasnak_merkez"] + K[ad][3] >= alt:
            continue
        kutu = Y["gergi_donanim"][ad]
        gorunur, gizli = _kenarlari_bol(kutu, [k for k in konsollar if ortusur(kutu, k)])
        if gizli:
            sonuc[ad] = (gorunur, gizli)
    return sonuc


def _donanim(Y, tampon_tipi="poliuretan"):
    """Tamponlar ( taban sacı + gövde;  tipine göre poliüretanın pahı, hidroliğin
    başlığı ve kontağı — parcalar.tampon_plani ), perde, regülatör gergisi ve
    donanımı ( regülatör halatının iki noktası;  konsolun altında kalan plaka ve
    kontak kesik ), merdiven ( yazısı ölçülerden sonra — _merdiven_yazisi ),
    sığınma alanı."""
    S = Y["S"]
    tc = S["tampon_capi"]
    e = []
    for liste, ad in ((Y["kabin_tamponlari"], "kabin_tamponu"), (Y["agirlik_tamponlari"], "agirlik_tamponu")):
        for kutu in liste:
            cx, cy = kutu_merkezi(kutu)
            e.append(
                eleman.ad(
                    eleman.dikdortgen("TAMPON", kutu[0], kutu[1], kutu[2] - kutu[0], kutu[3] - kutu[1]), ad
                )
            )
            e.append(eleman.ad(eleman.daire("TAMPON", cx, cy, tc / 2.0), ad))
            for r in parcalar.tampon_plani(tampon_tipi, tc):
                e.append(eleman.ad(eleman.daire("TAMPON", cx, cy, r), ad))
            if tampon_tipi == "hidrolik":
                x0, y0, x1, y1 = parcalar.tampon_kontagi(tc, S["tampon_taban"])
                e.append(eleman.ad(eleman.dikdortgen("TAMPON", cx + x0, cy + y0, x1 - x0, y1 - y0), ad))
    e.append(eleman.ad(eleman.cizgi("PERDE", *Y["perde"]), "perde"))
    #  Kabinin yolunda biten perdenin ağırlığın duvarına dönen kolu ( _perdeyi_uzat )
    e += [eleman.ad(eleman.cizgi("PERDE", *d), "perde") for d in Y["perde_donusu"]]
    gr = Y["gergi"]
    e.append(eleman.ad(eleman.dikdortgen("KASNAK", gr[0], gr[1], gr[2] - gr[0], gr[3] - gr[1]), "gergi"))
    #  Regülatör halatı kasnağın iki ucundan tepedeki regülatöre çıkar ( kuyu üstü
    #  planında aynı noktalar — kuyu_ustu.regulator_cizimi )
    gx, gy = kutu_merkezi(gr)
    for y in (gr[1], gr[3]):
        e.append(
            eleman.ad(eleman.daire("HALAT", gx, y, parcalar.REGULATOR_HALAT_SEMBOLU), "regulator_halati")
        )
    gizli = _gergi_konsol_altinda(Y)
    for ad, kutu in Y["gergi_donanim"].items():
        el = eleman.ad(
            eleman.dikdortgen(
                "KONSOL" if ad in ("kol", "plaka") else "MAKINE",
                kutu[0],
                kutu[1],
                kutu[2] - kutu[0],
                kutu[3] - kutu[1],
            ),
            "gergi_" + ad,
        )
        e.append(el)
        if ad in gizli:
            gorunur, arkada = gizli[ad]
            el["bicim"] = [{"noktalar": k, "kapali": False} for k in gorunur]
            e += [eleman.ad(eleman.cizgi("GIZLI", *p, *q), "gergi_" + ad) for p, q in arkada]
    m = Y["merdiven"]
    if m:
        #  Yazısı ölçülerden sonra konur ( ciz — _merdiven_yazisi )
        e.append(eleman.ad(eleman.dikdortgen("MERDIVEN", m[0], m[1], m[2] - m[0], m[3] - m[1]), "merdiven"))
    sg = Y["siginma"]
    if sg:
        e.append(
            eleman.ad(eleman.dikdortgen("SIGINMA", sg[0], sg[1], sg[2] - sg[0], sg[3] - sg[1]), "siginma")
        )
        a, b = SIGINMA[Y["siginma_tipi"]]
        e += geometri.alan_yazisi(sg, ["SIĞINMA ALANI", f"{eleman.buyuk(Y['siginma_tipi'])}  {a:g} × {b:g}"])
    return e


def _yuk_noktalari(g, Y, kv):
    """Kuyu tabanına yük aktaran noktalar:  [ ( merkez, yazı ) ]."""
    kd = g["kuyu_dibi"]
    noktalar = []
    for liste, ad, adet in (
        (Y["kabin_tamponlari"], "Fkt", kd["kabin_tampon_adedi"]),
        (Y["agirlik_tamponlari"], "Fat", kd["agirlik_tampon_adedi"]),
        (Y["kabin_raylari"], "FKR", 1),
        (Y["agirlik_raylari"], "FAR", 1),
    ):
        #  İki tamponda her birine düşen:  hesap paftasındaki Fkt1 = Fkt / ncar
        ad_ = ad + ("1" if adet > 1 else "")
        metin = f"{ad_} = {_kn(kv[ad] / adet)} kN" if kv else ad_
        noktalar += [(kutu_merkezi(k), metin) for k in liste]
    return noktalar


def _olculer(g, Y):
    """Üst:  tampon eksenleri ( ağırlık ekseni · kabin ekseni );  sağ:  ray
    ekseni ve regülatör gergisi;  alt:  kat kapısı ve merdivenin kapıya
    uzaklığı."""
    k, kp = g["kuyu"], g["kapi"]
    G, D, don, dar = k["genislik"], k["derinlik"], k["duvar_on"], k["duvar_arka"]
    ry = g["kabin_ray"]["kapi_arasi"]
    u0, u1 = D + dar + 120, D + dar + 120 + geometri.SIRA_ARASI
    s0, s1 = geometri.sag_sira(g, 0), geometri.sag_sira(g, 1)
    a0 = -don - 120
    xs = sorted({0.0, G} | {kutu_merkezi(t)[0] for t in Y["kabin_tamponlari"] + Y["agirlik_tamponlari"]})
    e = [eleman.olcu("yatay", (a, 0), (b, 0), u0) for a, b in zip(xs, xs[1:])]
    e.append(eleman.olcu("yatay", (0, 0), (G, 0), u1, kisaltmalar.kodlu("SW", G), ad="kuyu_genisligi"))
    ys = sorted(
        {0.0, D, ry, kutu_merkezi(Y["gergi"])[1]} | {kutu_merkezi(t)[1] for t in Y["agirlik_tamponlari"]}
    )
    e += [eleman.olcu("dusey", (0, a), (0, b), s0) for a, b in zip(ys, ys[1:])]
    e.append(eleman.olcu("dusey", (0, 0), (0, D), s1, kisaltmalar.kodlu("SD", D), ad="kuyu_derinligi"))
    kapi = (kp["sol_pay"], kp["sol_pay"] + kp["genislik"])
    xs = sorted({0.0, G, *kapi} | ({Y["merdiven"][0], Y["merdiven"][2]} if Y["merdiven"] else set()))
    e += [
        eleman.olcu("yatay", (a, 0), (b, 0), a0, kisaltmalar.kodlu("DW", kp["genislik"]), ad="kapi_genisligi")
        if (a, b) == kapi
        else eleman.olcu("yatay", (a, 0), (b, 0), a0)
        for a, b in zip(xs, xs[1:])
    ]
    return e


def _siginma_olculeri(sg, G, D, e):
    """Sığınma alanının yeri — kuyu duvarlarından.  Ölçü sırası sığınmanın
    üstünde / sağında;  yazısı bir parçaya ( tampon, gergi, merdiven, ray,
    nokta adı ) biniyorsa öbür yanına geçer ( Yatarak sığınmada "1000"
    kabin tamponunun üstüne düşüyordu )."""
    engel = [
        geometri.sinir([el])
        for el in e
        if el["katman"] in geometri.PARCA_KATMANLARI or (el["tip"] == "yazi" and el.get("katman") == "YAZI")
    ]

    def yatay(k):
        return [
            eleman.olcu("yatay", (0, 0), (sg[0], 0), k),
            eleman.olcu("yatay", (sg[0], 0), (sg[2], 0), k),
            eleman.olcu("yatay", (sg[2], 0), (G, 0), k),
        ]

    def dusey(k):
        return [
            eleman.olcu("dusey", (0, 0), (0, sg[1]), k),
            eleman.olcu("dusey", (0, sg[1]), (0, sg[3]), k),
            eleman.olcu("dusey", (0, sg[3]), (0, D), k),
        ]

    #  Eksenler:  yatay sıra yatay eksene, düşey sıra düşey eksene çakışmasın
    eksen = [el for el in e if el["tip"] == "eksen" or el.get("katman") == "EKSEN"]
    yatay_eksen = [el["y1"] for el in eksen if "y1" in el and abs(el["y1"] - el["y2"]) < 1e-6]
    dusey_eksen = [el["x1"] for el in eksen if "x1" in el and abs(el["x1"] - el["x2"]) < 1e-6]

    #  Adaylar sığınmanın iki yanında, yakından uzağa ( 70 — bir yazı boyu ):
    #  yakındaki iki sıradan biri eksene düşüyor, öbürünün yazısı bir parçaya
    #  biniyorsa bir sonraki.  Eskiden yalnız ikisi vardı:  kapının yanında ön
    #  duvara geçen merdiven sağdakini, kabin ekseni soldakini kapatınca sıra
    #  merdivenin kenarından iniyor, "270" ön duvarın taramasına kaçıyordu ( 4 Kas ).
    #  60 en sonda:  sığınmayla duvar arası darsa 90'ın yazısı duvara kaçıyordu.
    def adaylar(ust, alt):
        return tuple(k for d in (90.0, 160.0, 230.0, 60.0) for k in (ust + d, alt - d))

    maskeler = [m for el in e if el["tip"] == "yazi" and (m := geometri.maske_kutusu(el))]
    yataylar = _serbest(yatay, adaylar(sg[3], sg[1]), D, engel, yatay_eksen, maskeler)
    duseyler = _serbest(dusey, adaylar(sg[2], sg[0]), G, engel, dusey_eksen, maskeler)
    #  İki sıra birbirini keser:  ayrı ayrı seçilince birinin yazısı öbürünün çizgisini
    #  siliyor ( "305" ), duvara kaçıyor ( "635" ) ya da komşu aralığa düşüyordu
    #  ( "162,5" — 8 Kas çizim denetimi 8. adımı ).  En az kusurlu çift, eşitse
    #  tercih sırasıyla ilki.
    enaz, secilen = None, None
    for ky in yataylar:
        for kd in duseyler:
            n = _sira_kusuru(e, yatay(ky) + dusey(kd))
            if enaz is None or n < enaz:
                enaz, secilen = n, yatay(ky) + dusey(kd)
            if n == 0:
                return secilen
    return secilen


#  Yazının çizgisinden kopuk sayıldığı uzaklık, yazı boyunun katı ( araclar/karne )
_KOPUK = 1.5


def _sira_kusuru(e, yeni):
    """Yeni ölçülerin ( yeni ) yazıları, çizimin öbür ölçüleriyle birlikte yerleşince
    kusur sayısı:  çizgisinden kopuk, maskesi bir ölçü çizgisini / parça kenarını
    siliyor ya da zincirin başka aralığının hizasında ( araclar/karne )."""
    d = [
        {a: b for a, b in el.items() if a != "yazi"} if el["tip"] == "olcu" else el
        for el in e
        if not (el["tip"] == "olcu" and el["uzunluk"] < 1e-6)
    ]
    sira = [dict(o) for o in yeni if o["uzunluk"] > 1e-6]
    d += sira
    geometri.yazilari_yerlestir(d, kopuk=False)
    olculer = geometri.OlcuIzgarasi(d)
    kenarlar = geometri.KenarIzgarasi(geometri.parca_kenarlari(d))
    n = 0
    for o in sira:
        y_ = o["yazi"]
        n += abs(y_["y"] - o["kot"] if o["yon"] == "yatay" else y_["x"] - o["kot"]) > _KOPUK * y_["h"]
        m = geometri.maske_kutusu(o)
        boy, uc = olculer.silinen(m, o)
        n += boy > _MASKE_ESIGI or uc > 0
        n += sum(geometri.kutudaki_boy(s, m) for s in kenarlar.adaylar(m)) > _MASKE_ESIGI
    kimlik = {id(o) for o in sira}
    return n + sum(id(o) in kimlik for o, _p in geometri.yanlis_aralikta(d, 20.0))


def _perde_yazisi(e, yer, p):
    """KARŞI AĞIRLIK PERDESİ:  tercih edilen yerde;  bir yük okuna ya da kutusuna,
    bir yazıya değiyorsa perde boyunca en yakın boş yere kayar."""
    x, y, aci = yer
    h = uslup.NORMAL
    oklar = [((o["x1"], o["y1"]), (o["x2"], o["y2"])) for o in e if o.get("ad") == "yuk_oku"]
    engel = [
        geometri.sinir([o])
        for o in e
        if o.get("ad") in ("yuk_kutusu", "yuk") or (o["tip"] == "yazi" and o["katman"] == "YAZI")
    ]
    #  Ölçü yazıları da ( eskiden sayılmıyordu — girdi taraması, 4 Eki )
    engel += [geometri.yazi_kutusu(o) for o in e if o["tip"] == "olcu" and o.get("yazi")]
    boy = (p[1], p[3]) if aci else (p[0], p[2])
    orta = y if aci else x
    olculer = geometri.OlcuIzgarasi(e)
    #  Önce maskesi bir ölçü çizgisini silmeyen yer ( 4 Kas:  sığınmanın ölçü
    #  sırası perdenin yanına geçince yazı sıranın iki ucunu örtüyordu ), yoksa
    #  eskisi gibi.  Tam adı sığmıyorsa ( oklar perdeyi sık kesiyor ) kısaltılır.
    for cizgi_sarti in (True, False):
        for metin in ("KARŞI AĞIRLIK PERDESİ", "AĞIRLIK PERDESİ", "PERDE"):
            L = eleman.yazi_eni(metin, h)
            adaylar = sorted(
                (
                    orta + d
                    for d in range(-2000, 2001, 20)
                    if boy[0] + L / 2.0 <= orta + d <= boy[1] - L / 2.0
                ),
                key=lambda c: abs(c - orta),
            )
            for c in adaylar:
                k = (
                    (x - h / 2.0, c - L / 2.0, x + h / 2.0, c + L / 2.0)
                    if aci
                    else (c - L / 2.0, y - h / 2.0, c + L / 2.0, y + h / 2.0)
                )
                if any(_kesisir(a, b, k, 15) for a, b in oklar) or any(ortusur(k, b, 15) for b in engel):
                    continue
                yazi = eleman.yazi(x, c, metin, h, aci=90) if aci else eleman.yazi(c, y, metin, h)
                if not cizgi_sarti or _cizgi_silmez(olculer, yazi):
                    return yazi
    metin = "KARŞI AĞIRLIK PERDESİ"
    return eleman.yazi(x, orta, metin, h, aci=90) if aci else eleman.yazi(orta, y, metin, h)
