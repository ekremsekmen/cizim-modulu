# -*- coding: utf-8 -*-
"""
HESAP → ÇİZİM KÖPRÜSÜ

Hesap programının bir asansör için topladığı girdiden ( ve hesabın
sonucundan ) çizim girdisini ( cizim/girdi.py sözleşmesi ) kurar.

TEK DOĞRULUK KAYNAĞI.  Hesapta olan bir ölçü çizimde ikinci kez sorulmaz:
kabin ve kuyu ölçüleri, ray profilleri, paten araları, tamponlar, askı oranı,
halatlar, makine ve kaidesi hesabın girdisinden gelir.  Kuyu tabanına ve ray
konsollarına gelen kuvvetler hesabın SONUCUNDAN gelir.  Yalnız çizimin
ihtiyaç duyup hesabın bilmediği ölçüler ( kuyu derinliği, durak adedi, kapının
ve kabinin kuyudaki yeri … ) ayrıca sorulur:  ALANLAR.

İKİSİNİN AYNI ŞEYİ SÖYLEMESİ DENETLENİR.  Aynı fiziksel büyüklük iki yerde
modelleniyorsa ( halat sarılma açısı, askı noktası, kasnak çapları, makine
kirişlerinin mesnet aralığı ) çizimin geometrisi hesabın girdisiyle
karşılaştırılır;  uyuşmazsa çizim durur ve DOĞRU DEĞERİ söyler.  Pafta kendi
içinde çelişmez.

Eksen dönüşümleri ( hesap:  TS EN 81-50 Ek C.1.2 — orijin kabin ray ekseni,
x kabin derinliği boyunca kapıdan arkaya, y rayları birleştiren doğrultu;
çizim:  orijin kuyunun sol-ön iç köşesi, x genişlik, y derinlik ):

    kapı hattı ( kat eşiğinin kabine bakan kenarı )  y = hat
    kabin ray ekseni                                 y = hat + RK
    askı noktası                                     y = hat + RK + xs
"""

import logging
import math

from temel import bos_mu, sayi_metni, sayi_mi
from cizim import sorun
from cizim import girdi
from cizim import geometri
from cizim import avan_kipi
from cizim import hesap_isareti
from cizim import izli
from cizim import istek_onbellegi
from cizim import dusey
from cizim import katlar
from cizim import sabitler
from tasarim import alanlar, gorunum
from cizim import arka_aski
from cizim import kabin_ustu
from cizim import kuyu_dibi, makine
from cizim import parcalar
from cizim import kuyu_ustu
from cizim import makine_dairesi
from cizim import sorunlu

log = logging.getLogger(__name__)


#  ( anahtar , etiket , birim , tür , seçenekler , varsayılan , gelişmiş , açıklama )
#  Varsayılanı None olan alan boş bırakılabilir:  değeri açıklamada yazan
#  kuraldan gelir ( varsayilan_deger ).  Tanımlar tasarım şemasında
#  ( tasarim/alanlar.py, sözleşmesi CIZ );  formda kendi tasarım grubunda durur.
ALANLAR = tuple(
    (a.anahtar, a.etiket, a.birim, a.tur, a.secenekler, a.varsayilan, a.gelismis, a.bilgi)
    for a in alanlar.ALANLAR
    if a.sozlesme == alanlar.CIZ
)
ALAN = {a[0]: a for a in ALANLAR}

#  Makine dairesi binaya aittir:  bütün asansörlerde tek değer.
PROJE_GENELI = gorunum.anahtarlar(alanlar.CIZ, proje_geneli=True)
#  Makine yerleşimine göre çizime girmeyen alanlar ( ekran gizler ).
YALNIZ_DAIRELI = gorunum.anahtarlar(alanlar.CIZ, yerlesim="daireli")
YALNIZ_MRL = gorunum.anahtarlar(alanlar.CIZ, yerlesim="mrl")


#  TEK KATALOG ( karar 12 ):  çizimin bütün ürün ölçüleri hesabın Sabitler
#  sekmesinde ( ofis standardı ) değiştirilir;  çizim, yerleşimin ölçü listesi
#  ve hesabın bölüm 11'i aynı sayıyı kullanır.  hesap anahtarı → çizim sabiti
#  ( cizim/sabitler.py;  adı farklı olan tek:  tavan_payi → tavan_kirisi ).
OFIS_SABITLERI = {sabitler.ofis_adi(c): c for c in sabitler.SABIT}


def cizim_sabitleri(A):
    """Hesabın ofis standardındaki ( A["_ofis"] ) çizim sabitleri — ezme
    sözlüğü.  Aralık dışındaki değer çizime geçmez ( CS.aralik — hesap onu
    reddeder ve durur;  sıfır yalnız boşluk ve paylarda geçerlidir ).  Ölçü
    kaynağı çözümlemesi ( olcu_kaynagi ) bir ölçüyü oynatırken de buradan
    geçer."""
    ofis = A.get("_ofis") if isinstance(A.get("_ofis"), dict) else {}
    return {
        c: float(ofis[o])
        for o, c in OFIS_SABITLERI.items()
        if sayi_mi(ofis.get(o)) and sabitler.aralik(c)[0] <= ofis[o] <= sabitler.aralik(c)[1]
    }


#  BOŞSA KURALLA DOLAN ÇİZİM ALANLARI ( varsayılanı None ):  kutu boşken
#  değer bir kuraldan gelir ( "boşsa Gy + 60" … ).  Ölçü kaynağı çözümlemesi
#  kutunun ETKİN değerini çizimin girdisinden okur — okumasaydı DBGW ölçüsü
#  "karşı ağırlık genişliğinden geliyor" görünür, ölçüyü değiştirmek Gy'yi
#  değiştirirdi.  Yol:  çizim girdisinde ( g ) değerin durduğu yer.
KURALLI = {
    "kuyu_duvar_on": ("kuyu", "duvar_on"),
    "kuyu_duvar_arka": ("kuyu", "duvar_arka"),
    "kuyu_duvar_sol": ("kuyu", "duvar_sol"),
    "kuyu_duvar_sag": ("kuyu", "duvar_sag"),
    "tavan_dosemesi": ("kuyu", "tavan_dosemesi"),
    "kabin_ray_arasi": ("kabin_ray", "arasi"),
    "agirlik_ray_arasi": ("agirlik", "ray_arasi"),
    "agirlik_ray_duvar": ("agirlik", "ray_duvar"),
    "kabin_kasnak_arasi": ("aski", "kasnak_arasi"),
    "regulator_kaciklik": ("kuyu_dibi", "regulator_kaciklik"),
    "agirlik_tampon_boyu": ("dusey", "agirlik_tampon_boyu"),
    #  Kuralı yok:  tek tamponda boştur ( etkin değeri de yok ),  ikisinde girilir
    "kabin_tampon_arasi": ("kuyu_dibi", "kabin_tampon_arasi"),
    "agirlik_tampon_arasi": ("kuyu_dibi", "agirlik_tampon_arasi"),
    "md_x": ("makine_dairesi", "x"),
    "md_y": ("makine_dairesi", "y"),
    #  Boşsa ±0,00'a en yakın durak ( katlar.durak_adlari );  yalnız yazı — hiçbir ölçü
    #  ondan türemez
    alanlar.GIRIS_DURAGI: ("dusey", "giris_duragi"),
}


def etkin_deger(g, anahtar):
    """Kuralla dolan bir çizim alanının çizimde kullanılan değeri ( yoksa None:
    ör. 1:1 askıda kasnak arası, makine dairesizde odanın yeri )."""
    b, a = KURALLI[anahtar]
    v = (g.get(b) or {}).get(a)
    return float(v) if sayi_mi(v) else None


def mrl_mi(A):
    """Makine dairesiz mi?  Girdide yoksa hesap programının varsayılanı ( MRL )."""
    return bool(A.get("mk_yok", True))


def uygulanmayan(mk_yok):
    return set(YALNIZ_DAIRELI) if mk_yok else set(YALNIZ_MRL)


def _profil(p):
    """Ray profili "89 x 62 x 15,88"  →  ( b, h )."""
    try:
        b, h = (float(x.strip().replace(",", ".")) for x in str(p).split("x")[:2])
        return b, h
    except (TypeError, ValueError):
        return None


def _en_buyuk(a, kimlik, sembol):
    """Hesap bölümündeki bütün yük durumlarının en büyük |Fx| ya da |Fy|'si."""
    b = next((b for b in a.get("bolumler") or [] if b.get("kimlik") == kimlik), None)
    d = [
        abs(x["deger"])
        for x in (b or {}).get("adimlar") or []
        if str(x.get("formul") or "").startswith(sembol + " =") and sayi_mi(x.get("deger"))
    ]
    return max(d) if d else None


def kuvvetler(a):
    """Binaya gelen yükler ( N ):  kuyu tabanı 9. bölümden, ray konsollarına
    gelen yatay kuvvetler 7. ve 8. bölümlerin bütün yük durumlarının en
    büyüğünden.  Hesap yapılamadıysa boş ( kutularda yalnız ad yazar )."""
    if not (isinstance(a, dict) and a.get("aktif")):
        return {}
    oz = a.get("ozet") or {}
    k = {s: oz[s] for s in ("FKR", "FAR", "Fkt", "Fat") if sayi_mi(oz.get(s))}
    for ad, kimlik in (("kabin", "kabin_raylari"), ("agirlik", "agirlik_raylari")):
        for s in ("Fx", "Fy"):
            v = _en_buyuk(a, kimlik, s)
            if v is not None:
                k[f"{s}_{ad}"] = v
    return k


def _deger(A, anahtar):
    """Girilmiş çizim alanı;  boş / girilmemiş ise None."""
    v = A.get(anahtar)
    return None if v is None or (isinstance(v, str) and not v.strip()) else v


def varsayilan_deger(A, anahtar):
    v = _deger(A, anahtar)
    return _kural(ALAN[anahtar][5], anahtar) if v is None else v


def tavan_dosemesi(A):
    """Tavan döşemesinin kalınlığı ( mm ):  girilmişse o, boşsa kuyu duvarı
    kalınlığı ( KURAL — izlemede kutunun kendisine de eğim ).  Çizim
    ( g["kuyu"]["tavan_dosemesi"] ) ve kotla girişin tabliyesi
    ( katlar.kot_tablosu ) aynı sayıyı kullanır:  makine dairesinin zemini
    döşemenin kalınlığına bağlı kalmaz."""
    v = _deger(A, "tavan_dosemesi")
    return v if v is not None else _kural(varsayilan_deger(A, "kuyu_duvar_kalinligi"), "tavan_dosemesi")


def _kot_girisi(A):
    """Kotla girişin iletileri ( hatalı kot tablosu ) — yoksa [].  Ölçüden türeyen
    alanlar hesabın tamamla'sında kotlardan yazılır ( katlar.kot_tablosu );  kot
    kipindeki girdi türetilmeden geldiyse PROGRAMIN HATASIDIR:  bir yol tamamla'yı
    atladı, çizim eski sayılarla sessizce kurulmasın ( KOT_PLANI § 1.2 madde 2 )."""
    if not katlar.kot_kipi(A):
        return []
    kot = A.get("_kot")
    if not isinstance(kot, dict):
        raise RuntimeError("kotla giriş türetilmeden çizime geldi ( mukavemet_girdi.tamamla atlandı )")
    return list(kot["hata"])


def _durak_adlari(A, g):
    """Durakların adları ve giriş katı ( katlar.durak_adlari — KAT_ADLARI_PLANI ) →
    g["dusey"]["durak_adlari"] · ["giris_duragi"] ( 1'den — alanın kendisi gibi ).
    Yanlış ad listesinde adlar kuraldan, iletiler g["dusey"]["ad_hatasi"]'nda:
    köprü DURMAZ ( adlar yalnız yazı — hesap ölçülerini bu girdiden alır, ad
    yüzünden eksik kalmasın );  kesitin doğrulaması söyler ( katlar.ad_sorunlari:
    pafta durur ).  Kotlar mimari:  kotla girişte ofsetli, ölçüyle girişte en alt 0."""
    kotlar, _h = dusey.durak_kotlari(g)
    if not kotlar:
        return
    ofset = dusey.kot_ofseti(g)
    adlar, giris, hata = katlar.durak_adlari(
        A.get(alanlar.DURAK_ADLARI), A.get(alanlar.GIRIS_DURAGI), [round(ofset + z) for z in kotlar]
    )
    g["dusey"]["durak_adlari"], g["dusey"]["giris_duragi"] = adlar, giris + 1
    if hata:
        g["dusey"]["ad_hatasi"] = hata


def _tam(v):
    """Sıra gibi tam sayı ( izsiz:  hiçbir ölçü ondan türemez );  boşsa None."""
    return None if v is None else int(v)


def asansor_adi(A, sira):
    """Asansörün paftadaki adı:  girilen ad, yoksa "ASANSÖR 2" ( sira 1'den )."""
    return str(A.get("asansor_adi") or "").strip() or f"ASANSÖR {sira}"


def _acik_ara(g):
    """TEK KUYUNUN ARASI ( cizim/grup.py ):  asansörün komşu yanında duvar
    yoktur, ara ayırma kirişinin yüksekliğidir ( NPU, gövdesi yatay — raylar
    flanşlarına bağlanır;  kullanıcı kararı 1 Kas ).  O yanın duvar kutusu
    okunmaz.  İki asansörlük grupta soldakinin ( sıra 1 ) sağı, sağdakinin solu;
    kiriş seçilmemişse duvar kalır ( grubun sorunu söyler ).  kuyu.acik_yan:
    çizimler o yanda duvar yerine kirişi çizer."""
    p, k = g["proje"], g["kuyu"]
    if p["grup_sirasi"] is None or p["ayirma_kirisi"] is None:
        return
    yan = "sag" if p["grup_sirasi"] == 1 else "sol"
    k[f"duvar_{yan}"] = float(makine.npu(p["ayirma_kirisi"])["h"])
    k["acik_yan"] = "Sağ" if yan == "sag" else "Sol"


def _kural(v, anahtar):
    """Boş kutunun kuralla ya da varsayılanla dolan değeri.  Ölçü kaynağı
    çözümlenirken ( izli.izleme ) kutunun kendisine eğimi 1 eklenir:  kutuya
    değer yazılsa ölçü onunla değişir;  kuralın girdilerine eğimi korunur
    ( DBGW boşsa Gy + 60 → hem DBGW'ye hem Gy'ye bağlı ).  Kapalıyken v."""
    return izli.oz(v, ("girdi", anahtar))


def _agirlik_ray_duvari(Gx, ar):
    """Ağırlık rayı ekseninin duvara uzaklığının varsayılanı:  bloğun yarısı + 50;
    rayın tırnağı duvara girmesin diye en az tırnağın uzanımı ( parcalar.tirnak_uzanimi —
    12 Kas:  100 mm'lik ağırlıkta 125 / 127'lik rayın tırnağı duvara 4 – 5 mm giriyordu )."""
    return max(Gx / 2.0 + 50.0, parcalar.tirnak_uzanimi(*ar) if ar else 0.0)


#  ÇİZİM KABULÜ ( 22 Kas ):  makine dairesinde YANDAKİ ağırlık ile kabin rayının ara
#  kirişi arasının ÜST SINIRI ( mm ).  Kaynak:  programın hazır makine daireli
#  asansörlerinin dar kuyusunda bu açıklık 1:1'de 55 – 58, 2:1'de 85 – 93 mm;  kuyu
#  genişleyince ağırlık duvarla birlikte uzaklaşıyor, sarım açısı düşüyordu ( 1:1
#  630-md +400:  156,3 → 146,7°;  2:1 1250-md +400:  180 → 166,3° — tahrik UYGUN
#  DEĞİL ).  60'ta ölçülen:  1:1 156,0° ( dar kuyudaki gibi ), 2:1 180° ( 100'de
#  178,6 ).  Alt sınır ayrıca denetlenir ( girdi._ara_kiris:  ofis sabiti agirlik_ara_kiris_boslugu ).
YAN_AGIRLIK_ARA_KIRIS_AZAMI = 60.0


def _yan_agirligi_kabine_yaklastir(g, A, h, S):
    """MAKİNE DAİRESİNDE YANDAKİ AĞIRLIK ( 1:1 ya da kabin altı 2:1 ), rayı – duvar
    BOŞSA:  kabin rayının ara kirişinden YAN_AGIRLIK_ARA_KIRIS_AZAMI'dan fazla
    uzaklaşmaz — geniş kuyuda duvardan kabine doğru kayar ( arkadaki ağırlığın
    benzeri _arka_agirlik_kabine_gore ).  Duvara yaslı kural ( _agirlik_ray_duvari )
    alt sınırdır:  sığ kuyuda eski yer kalır.

    Halat geometrisi yaklaşmayı sınırlar:
      1:1        ağırlık halatı tahrik kasnağının öbür teğetinin İÇİNE düşemez
                 ( makine_dairesi._saptirma:  saptırma dışarı alır, içeri alamaz ):
                 kabin bağlantısı ile ağırlık bağlantısı arası en az D1.
      kabin altı düşey iniş için kasnaklar arası yeniden ( _dusey_kasnak_arasi );
      2:1        halat ya da kasnak kuyudaki bir parçaya ( kabin rayı, ara kiriş )
                 çarpıyorsa ( kabin_ustu.yerlesim ) eski yer ve eski aralık kalır —
                 örnek proje ( ø240, kabin 130 kaçık ):  düşey halat kabin rayına
                 biniyordu.
    YALNIZ SARIM AÇISI İYİLEŞİYORSA:  kaydırma bedava değildir — halatın makine
    kirişine bindiği yer değişir ( 1275-md:  açı zaten 180°, 33 mm kaydırınca makine
    konstrüksiyonu UYGUN DEĞİL ).  Açı büyümüyorsa ağırlık eski yerinde kalır."""
    ag, aski = g["agirlik"], g.get("aski") or {}
    if h["mk_yok"] or ag["yeri"] not in ("Sağ", "Sol") or not bos_mu(A.get("agirlik_ray_duvar")):
        return
    duzen = aski.get("duzen")
    if duzen not in ("Doğrudan", "Kabin altı") or not (sayi_mi(h["D1"]) and h["D1"] > 0):
        return
    K = girdi.kabin_ve_agirlik_kutulari(g, S)
    kr_ = g["kabin_ray"]
    if ag["yeri"] == "Sağ":
        bosluk = K["agirlik"][0] - (K["kx"] + kr_["arasi"] / 2.0 + kr_["h"] + S["ara_kiris_en"])
        duvara = g["kuyu"]["genislik"] - K["kx"]
    else:
        bosluk = (K["kx"] - kr_["arasi"] / 2.0 - kr_["h"] - S["ara_kiris_en"]) - K["agirlik"][2]
        duvara = K["kx"]
    eski = ag["ray_duvar"]
    yeni = eski + max(0.0, bosluk - YAN_AGIRLIK_ARA_KIRIS_AZAMI)
    if duzen == "Doğrudan":
        #  Ağırlık bağlantısı ( ekseni ) ile kabin bağlantısı ( kabin ekseni ) arası ≥ D1
        yeni = min(yeni, duvara - h["D1"])
    yeni = round(yeni, 1)
    if yeni <= eski + 0.5:
        return
    aci0 = sarim_acisi(g)
    if aci0 is not None and aci0 >= 180.0 - 1e-6:
        return
    if duzen == "Doğrudan":
        ag["ray_duvar"] = _kural(yeni, "agirlik_ray_duvar")
        _aci_buyumediyse_geri(g, aci0, (eski, None))
        return
    #  Kabin altı 2:1:  aralığı girilmişse dokunulmaz ( halat o aralıktan iner )
    if not bos_mu(A.get("kabin_kasnak_arasi")) or not sayi_mi(aski.get("kasnak_capi")):
        return
    ara = _dusey_kasnak_arasi(
        K["kx"],
        g["kabin"]["genislik"],
        aski["kasnak_capi"],
        h["D1"],
        g["kuyu"]["genislik"],
        yeni,
        ag["yeri"],
        S,
    )
    if ara is None:
        return
    onceki = (ag["ray_duvar"], aski.get("kasnak_arasi"))
    ag["ray_duvar"], aski["kasnak_arasi"] = (
        _kural(yeni, "agirlik_ray_duvar"),
        _kural(ara, "kabin_kasnak_arasi"),
    )
    try:
        carpar = any(
            e.startswith(("Halat (", "Kabin kasnağı (")) for e in kabin_ustu.yerlesim(g, asili=False)["hata"]
        )
    except sorun.BILINEN:
        log.debug("yedek değer kullanılıyor ( çizim kurulamadı )", exc_info=True)
        carpar = True
    if carpar:
        ag["ray_duvar"], aski["kasnak_arasi"] = onceki
        return
    _aci_buyumediyse_geri(g, aci0, onceki)


def _yan_agirligi_halatin_altina(g, A, h, S):
    """MAKİNE DAİRESİZ, YANDAKİ AĞIRLIK, KABİN ALTI 2:1, ağırlık rayı – duvar BOŞSA:
    ağırlığın ekseni halatın altına gelir.

    Tahrik kasnağının bir teğeti kabinin yakın halatının, öbürü ağırlığa inen halatın
    üstündedir ( kuyu_ustu._yandaki_agirlik ).  Kasnaklar arası halatı düşey indirecek
    biçimde kurulur ( _dusey_kasnak_arasi );  kuyu kabinden genişse o aralık halatı
    kabin rayına çarptırır, eski kurala döner ( _kasnak_arasi_sec ) ve duvara yaslı
    ağırlık teğetin DIŞINDA kalır:  halat eğik iner ( HALAT SAPMASI — 630 kuyu 2450:
    172,5 mm ).  Eğik halat tahrik kasnağında sarım açısını düşürür ( kabin en alt
    durakta 173,9° ) ve ağırlık kasnağına YANDAN girer ( iki kasnak birbirine dik:
    kabin en altta 6° ).  Ofisin ve referans projenin MRL'lerinde halat düzdür.

    Ağırlık yalnız sapma kadar kabine kayar;  kasnaklar ve makine yerinde kalır.
    Kaymış düzen SORUNSUZ değilse ( kuyu planı — ara kiriş, kabinle 50 mm …, kabin
    üstü, kuyu dibi, kuyu tepesindeki bağlantılar, kesitte korkuluk – tavan ) ya da
    halat yine eğikse eski yer kalır:  halat bugünkü gibi eğik, hesap ofis kabulüyle
    ( MRL_SARIM_KABULU ).  Böylece kayma yeni bir sorun açamaz;  düzenin başka bir
    sorunu varken ağırlık yerinde durur, sorun giderilince kayar ( yalnız YENİ
    sorunlara bakmak yerleşimleri bir de eski yerle kurardı ).  Ağırlık duvara yaslı
    kuraldan ( _agirlik_ray_duvari ) duvara yaklaşmaz;  tek kuyuda da yalnız kendi
    kabinine kayar ( komşudan uzaklaşır )."""
    ag, aski = g["agirlik"], g.get("aski") or {}
    if not h["mk_yok"] or ag["yeri"] not in ("Sağ", "Sol") or not bos_mu(A.get("agirlik_ray_duvar")):
        return
    D1 = g["makine"].get("tahrik_kasnak_capi")
    if aski.get("duzen") != "Kabin altı" or not (sayi_mi(D1) and D1 > 0):
        return
    sag = ag["yeri"] == "Sağ"
    halatlar = geometri.halat_konumlari(g, S)
    if len(halatlar) != 2:
        return
    (xl, _y), (xr, _y2) = halatlar
    #  Tahrik kasnağının ağırlık tarafındaki teğeti ( kuyu_ustu:  ag_dusus_x )
    dusus = xr + D1 if sag else xl - D1
    eski = ag["ray_duvar"]
    yeni = round(g["kuyu"]["genislik"] - dusus if sag else dusus, 1)
    if yeni <= eski + 0.5:
        return
    #  Karar sorunlu kipten bağımsız:  ekran, hesap ve sorun listesi aynı yeri görür.
    #  Tek denetim:  temiz düzenin yerleşimlerini çizim istek önbelleğinden yeniden kullanır.
    with sorunlu.kapali():
        ag["ray_duvar"] = _kural(yeni, "agirlik_ray_duvar")
        if halat_sapmali(g) or _agirliga_bagli_sorunlar(g):
            ag["ray_duvar"] = eski


def _halati_duvardan_uzaklastir(g, A, h, S):
    """MAKİNE DAİRESİZ, YANDAKİ AĞIRLIK, KABİN ALTI 2:1, kasnaklar arası BOŞSA ( 9 Ara ):
    tahrik kasnağının ağırlık tarafından inen halat duvara halat payından
    ( girdi.HALAT_PAYI ) yakınsa aralık eksiğin iki katı daralır:  kabin kasnakları
    eksik kadar içeri, tahrik kasnağı ve halatları da ( geometri.halat_konumlari ).

    Aralığı program seçer:  düşey iniş, olmazsa eski kural kabin genişliği + 30
    ( _kapi_ve_aski, _kasnak_arasi_sec ).  Eski kural duvara bakmıyordu:  büyük kasnakta
    halatın ekseni duvara 15 mm ( gece A/1971, ø 300 ), 10 mm ( A/1645, ø 310 ), 20 mm
    ( hesap TEST 10 D/d 40, ø 320 / 8 ) iniyor, kuyu üstü reddediyordu ( HALAT – DUVAR );
    çarenin ilk önerisi de bu aralıktı.  Kullanıcının girmediği değer ret sebebi olmasın.

    Halat kabinin panosuna 20 mm'den yaklaşmaz ( _dusey_kasnak_arasi'nın sınırı ).
    Daralmış düzen SORUNSUZ değilse eski aralık kalır:  ret ve çaresi önceki gibi;  düzenin
    başka sorunu giderilince daralır ( _yan_agirligi_halatin_altina gibi ).  Girilmiş
    aralığa dokunulmaz."""
    ag, aski = g["agirlik"], g.get("aski") or {}
    if not h["mk_yok"] or ag["yeri"] not in ("Sağ", "Sol") or aski.get("duzen") != "Kabin altı":
        return
    D1, dh, Dk = g["makine"].get("tahrik_kasnak_capi"), aski.get("halat_capi"), aski.get("kasnak_capi")
    if not bos_mu(A.get("kabin_kasnak_arasi")) or not all(sayi_mi(x) and x > 0 for x in (D1, dh, Dk)):
        return
    halatlar = geometri.halat_konumlari(g, S)
    if len(halatlar) != 2:
        return
    (xl, _y), (xr, _y2) = halatlar
    #  Ağırlık tarafındaki teğet ( kuyu_ustu:  ag_dusus ) ve zarfı:  demetin yarısı + halat payı
    zarf = dh / 2.0 + girdi.HALAT_PAYI
    eksik = xr + D1 + zarf - g["kuyu"]["genislik"] if ag["yeri"] == "Sağ" else zarf - (xl - D1)
    if eksik <= 0.0:
        return
    eski = aski["kasnak_arasi"]
    yeni = float(math.floor(eski - 2.0 * eksik))
    if (yeni + Dk) / 2.0 < g["kabin"]["genislik"] / 2.0 + S["kabin_pano_yan"] + 20.0:
        return
    with sorunlu.kapali():
        aski["kasnak_arasi"] = _kural(yeni, "kabin_kasnak_arasi")
        if _agirliga_bagli_sorunlar(g):
            aski["kasnak_arasi"] = eski


def _agirliga_bagli_sorunlar(g):
    """Yandaki ağırlığın yerine bağlı çizimlerin sorunları ( metin kümesi ):  kuyu
    planı ( girdi:  ara kiriş, kabinle 50 mm … ), kabin üstü, kuyu dibi, kuyu üstü,
    düşey kesitler ( kuyu_kesiti dusey'in yerleşimini çizer ).  Kurulamayan yerleşim
    de sorundur."""
    out = {str(e) for e in geometri.dogrula(g)}
    for yerlesim in (kabin_ustu.yerlesim, kuyu_dibi.yerlesim, kuyu_ustu.yerlesim, dusey.yerlesim):
        try:
            out.update(str(e) for e in yerlesim(g)["hata"])
        except sorun.BILINEN as e:
            out.add(str(e))
    return out


def _aci_buyumediyse_geri(g, aci0, onceki):
    """Kaydırılmış ağırlıkla sarım açısı büyümediyse ( ya da çizimden bulunamıyorsa )
    eski yer ve eski kasnak aralığı ( 1:1'de None — dokunulmaz )."""
    aci1 = sarim_acisi(g)
    if aci1 is None or (aci0 is not None and aci1 <= aci0 + 0.05):
        g["agirlik"]["ray_duvar"] = onceki[0]
        if onceki[1] is not None:
            g["aski"]["kasnak_arasi"] = onceki[1]


def _arka_agirlik_kabine_gore(g, S):
    """MAKİNE DAİRELİ 1:1, AĞIRLIK ARKADA:  ağırlık rayı – duvar boşsa ağırlık
    duvara değil KABİNE göre konur — kabinle arası girdi.KABIN_AGIRLIK_ARALIGI.

    Duvara dayalı ağırlık kuyu derinleştikçe kabinden uzaklaşır, askı noktaları
    arası açılır ve SARIM AÇISI düşer ( 630 kg, ø 500:  derinlik 2050 → 2400'de
    145,6 → 133,3° );  kabine göre konunca açı kuyu derinliğinden bağımsızdır
    ( 146,7° ).  Ofisin makine daireli projelerinde de ağırlık duvara dayanmaz.
    Ağırlık hiçbir zaman eski kuraldan ( _agirlik_ray_duvari ) duvara yakın
    olmaz:  sığ kuyuda aralık zaten küçükse eski yer kalır.  Açı 150°'nin
    altındaysa ağırlık makine dairesi kurulunca kabine yaklaşır
    ( _arka_agirligi_aciya_gore_yaklastir ).  2:1'de benzeri
    arka_aski.agirlik_ray_duvari."""
    K = girdi.kabin_ve_agirlik_kutulari(g, S)
    fazla = (K["agirlik"][1] - K["kabin"][3]) - girdi.KABIN_AGIRLIK_ARALIGI
    return round(g["agirlik"]["ray_duvar"] + max(0.0, fazla), 1)


#  UYGULAMA KURALI ( 15 Kas, kullanıcı ):  tek sarımda sarım açısı en az 150°.  Hesabın
#  ALFA_EN_AZ'ı ( motor/uygulama/mukavemet_girdi ) — çizim hesabın altındaki katmandır,
#  oradan okuyamaz;  ikisinin eşitliğini test_kopru denetler.
SARIM_ACISI_EN_AZ = 150.0
#  Arkadaki ağırlığın kabine yaklaşma adımı ( mm )
ARKA_AGIRLIK_ADIMI = 5.0


def _arka_agirligi_aciya_gore_yaklastir(g, A, h, S):
    """MAKİNE DAİRELİ 1:1, AĞIRLIK ARKADA, rayı – duvar BOŞSA ( 5 Ara, kullanıcı ):
    kabine göre konan ağırlıkla ( _arka_agirlik_kabine_gore ) sarım açısı
    SARIM_ACISI_EN_AZ'ın altındaysa ağırlık ARKA_AGIRLIK_ADIMI'lık ızgarada kabine
    yaklaşır ( 125, 120 … ) ve açının tuttuğu İLK yerde durur — gerektiği kadar.
    En yakın yer kabinle girdi.KABIN_AGIRLIK_ACIKLIGI ( TS EN 81-20 m.5.2.5.5.1 h );
    açı orada da tutmuyorsa ağırlık yine oraya gelir, açı büyüdüyse:  tahrik
    yeteneği açıya bağlıdır ( 800 kg ø 480:  50 mm'de 149,3° ile uygun ).

    Sebep:  800-md arkada kabine 130 mm'de α 146,7°, tahrik yeteneği ise 147,95°
    ister — kuyu 2.000'den derinse tahrik UYGUN DEĞİL;  55 mm'de 150,1° uygun.
    Açı makine dairesinin yerleşiminden ( saptırma kasnağı ) çıkar:  oda kurulduktan
    sonra çağrılır.  Açı aralık küçüldükçe büyür ( saptırma kasnağı ağırlık
    halatının üstünde, kotu sabit — 1:1'de döşemede bağlantı yok ):  ilk yer
    ızgarada ikiye bölünerek aranır ( 16 yerleşim yerine en çok 6 )."""
    ag = g["agirlik"]
    if h["mk_yok"] or h["oran"] != 1 or ag["yeri"] != "Arka" or not bos_mu(A.get("agirlik_ray_duvar")):
        return
    aci0 = sarim_acisi(g)
    if aci0 is None or aci0 >= SARIM_ACISI_EN_AZ:
        return
    K = girdi.kabin_ve_agirlik_kutulari(g, S)
    aralik = K["agirlik"][1] - K["kabin"][3]
    eski = ag["ray_duvar"]
    #  Izgara ( kabinle aralık ):  bugünkü aralığın altındaki ilk adımdan en yakın yere
    izgara, hedef = [], math.floor(float(aralik) / ARKA_AGIRLIK_ADIMI) * ARKA_AGIRLIK_ADIMI
    if hedef >= aralik - 1e-6:
        hedef -= ARKA_AGIRLIK_ADIMI
    while hedef >= girdi.KABIN_AGIRLIK_ACIKLIGI - 1e-6:
        izgara.append(hedef)
        hedef -= ARKA_AGIRLIK_ADIMI
    if not izgara:
        return

    def _aci(hedef_):
        ag["ray_duvar"] = _kural(round(eski + aralik - hedef_, 1), "agirlik_ray_duvar")
        return sarim_acisi(g)

    def _tutar(aci):
        return aci is not None and aci >= SARIM_ACISI_EN_AZ

    aci = _aci(izgara[-1])
    if not _tutar(aci):
        #  Hiçbir yerde tutmuyor:  en yakın yer — açı büyüdüyse
        if aci is None or aci <= aci0 + 0.05:
            ag["ray_duvar"] = eski
        return
    alt, ust = 0, len(izgara) - 1  # izgara[ ust ] tutar
    while alt < ust:
        orta = (alt + ust) // 2
        if _tutar(_aci(izgara[orta])):
            ust = orta
        else:
            alt = orta + 1
    ag["ray_duvar"] = _kural(round(eski + aralik - izgara[ust], 1), "agirlik_ray_duvar")


def _dusey_kasnak_arasi(kx, kb_g, Dk, D1, G, ray_duvar, yer, S):
    """Kabin altı 2:1, ağırlık yanda, kasnaklar arası boş:  halat karşı ağırlık
    kasnağına DÜŞEY insin.  Tahrik kasnağının bir teğeti kabinin ağırlık
    tarafındaki halatın üstünde, öbür teğeti ağırlığın ekseninde olmalı:
    halat = ağırlık ekseni − D1 ( ağırlık solda:  + D1 ).  Eski kural ( kabin
    genişliği + 30 ) halatı kabin rayının ara kirişinin 20 mm dibine koyuyor
    ( kasnak 20 mm büyüyünce çizim reddediliyordu ) ve ağırlığa 25 mm eğik
    indiriyordu ( sarım açısı çizimden bulunamıyor, makine dairesinde "halat
    içeride inmeli" hatası ).  Halat kabinin panosuna 20 mm'den yaklaşırsa
    None ( eski kural ).  Ara kirişe ya da konsola çarpıyorsa çizim söyler."""
    y_ = 1.0 if yer == "Sağ" else -1.0
    ex = G - ray_duvar if yer == "Sağ" else ray_duvar
    halat = ex - y_ * D1
    yari = y_ * (halat - kx)  # kabin ekseninden halata
    if yari < kb_g / 2.0 + S["kabin_pano_yan"] + 20.0:
        return None
    return round(2.0 * yari - Dk, 3)


class _Okuyucu:
    """Hesap girdisini ( A ) alan alan okur;  hataları formdaki adla biriktirir.
    İletiler okuma sırasıyla çıkar."""

    def __init__(self, A):
        self.A, self.hata = A, []

    def sayi(self, anahtar, etiket=None, bos=False, isaretli=False, sifir=False):
        """sifir:  0 geçerli ( ör. tabliye yüksekliği — zemin tabliyeyle aynı
        hizada ),  negatif değil."""
        A = self.A
        v = A.get(anahtar) if anahtar not in ALAN else varsayilan_deger(A, anahtar)
        et = etiket or (ALAN[anahtar][1] if anahtar in ALAN else anahtar)
        if v is None and bos:
            return None
        if not sayi_mi(v):
            self.hata.append(f"{et}:  girilmemiş." if bos_mu(v) else f"{et}:  sayı olmalı ( {v!r} ).")
            return None
        if not isaretli and (v < 0 if sifir else v <= 0):
            #  Açığı ( sorun.Sorun.fark ) değerin kendisi:  kuraldan türetilen
            #  alanda ( tampon kaidesi = kuyu dibi − … ) türevi kaynağına gider
            self.hata.append(
                sorun.Sorun(
                    f"{et}:  "
                    + ("negatif olamaz" if sifir else "sıfırdan büyük olmalı")
                    + f" ( {sayi_metni(v)} ).",
                    fark=v,
                )
            )
            return None
        #  FİZİKSEL TAVAN ( alanlar.BIRIM_AZAMI ):  10¹² mm'lik kuyu yazı
        #  yerleştiricinin ızgarasında milyarlarca hücre kurup belleği bitirdi.
        #  Web isteği tavanı kapıda geçer ( uclar/uygulama_istegi );  bu bekçi
        #  sunucunun kendi ürettiği değerler için ( ölçü çözücüsü, çare ).
        asim = alanlar.azami_asimi(anahtar, v)
        if asim:
            self.hata.append(f"{et}:  {asim}")
            return None
        return izli.sayi(v)

    def secim(self, anahtar, etiket=None, secenekler=None):
        """Çizim alanı ya da ( etiket ve seçeneklerle ) hesabın bir seçim alanı."""
        A = self.A
        v = varsayilan_deger(A, anahtar) if anahtar in ALAN else A.get(anahtar)
        et = etiket or ALAN[anahtar][1]
        sec = tuple(secenekler if secenekler is not None else ALAN[anahtar][4])
        if v not in sec:
            liste = " · ".join(str(x) for x in sec)
            self.hata.append(
                f"{et}:  seçilmemiş ( {liste} )."
                if bos_mu(v)
                else f"{et}:  {liste} içinden olmalı ( {v!r} )."
            )
        return v


def cizim_girdisi(A, sonuc=None, proje_adi="", sira=1):
    """Tek asansörün çizim girdisi.

    A:      hesap girdisi ( tamamlanmış — boş alanlar hesabın varsayılanıyla
            dolu ) + çizim alanları ( ALANLAR ) + proje geneli alanlar.
    sonuc:  hesabın o asansör için sonucu ( kuvvetler buradan );  None olabilir.
    Döner:  ( g , hatalar ) — hata varsa g None.  Alanlar bölüm bölüm okunur;
    bir bölümde hata varsa sonrakine geçilmez ( iletiler okuma sırasıyla )."""
    #  Kot tablosu hatalıysa yalnız onun iletileri:  türeyen alanların kendi
    #  iletileri ( boş seyir … ) sebebi değil, sonucudur.  Hesap aynısını söyler.
    kot = _kot_girisi(A)
    if kot:
        return None, kot
    ozel = cizim_sabitleri(A)
    S = sabitler.sabitler(ozel)
    o = _Okuyucu(A)
    h = _ana_alanlar(o)
    if o.hata:
        return None, o.hata
    _cizilemeyen_kacikliklar(o, h, S)
    d = _dusey_alanlar(o, S, h["durak"])
    if o.hata:
        return None, o.hata
    k = _kapi_ve_aski(o, S, h)
    if o.hata:
        return None, o.hata
    g = _girdi_sozlugu(o, sonuc, proje_adi, sira, ozel, h, d, k)
    _durak_adlari(o.A, g)
    _acik_ara(g)
    o.hata += konsol_araligi_hatalari(g["dusey"], S)
    if not h["mk_yok"]:
        if h["oran"] == 1 and g["agirlik"]["yeri"] == "Arka" and bos_mu(A.get("agirlik_ray_duvar")):
            g["agirlik"]["ray_duvar"] = _kural(_arka_agirlik_kabine_gore(g, S), "agirlik_ray_duvar")
        _makine_dairesi_girdisi(o, g, h)
    if o.hata:
        return None, o.hata
    _arka_agirligi_aciya_gore_yaklastir(g, A, h, S)
    if k["dusey_ara"]:
        _kasnak_arasi_sec(g, k["eski_kural"])
    _yan_agirligi_kabine_yaklastir(g, A, h, S)

    if arka_aski.arkada_iki_bir(g):
        #  Arkadaki ağırlıkla 2:1:  ağırlık – duvar ölçüsü boşsa ağırlık kabine
        #  göre konur ( tahrik kasnağının kabin inişi kabin tavanının arka
        #  kenarında );  kabin kasnaklarının aralığı çapraz geometriden
        #  ( girilmişse uyuşmazlık denetimi karşılaştırır ).
        if bos_mu(A.get("agirlik_ray_duvar")) and sayi_mi(h["D1"]):
            g["agirlik"]["ray_duvar"] = _kural(
                round(arka_aski.agirlik_ray_duvari(g, S), 1), "agirlik_ray_duvar"
            )
        A_ = arka_aski.geometri(g, S)
        if "aralik" in A_:
            g["aski"]["kasnak_arasi"] = round(A_["aralik"], 1)
    if k["reg_bos"] or k["reg_yan_serbest"]:
        _regulator_yeri(g, kaciklik_serbest=k["reg_bos"], yan_serbest=k["reg_yan_serbest"])
    #  Regülatör yerini bulduktan sonra:  kaymanın denetimi son düzene bakar ( temiz
    #  düzende yerleşimleri çizim yeniden kullanır );  kaymadan önce aralık son hâlini alır
    _halati_duvardan_uzaklastir(g, A, h, S)
    _yan_agirligi_halatin_altina(g, A, h, S)
    return g, []


def konsol_araligi_hatalari(dy, S):
    """KONSOLLAR ÜST ÜSTE BİNEMEZ:  aralık, konsolun ray boyunca boyundan
    küçük olamaz.  0,001 mm'lik aralık 21 m seyirde 21 milyon konsol dizip
    belleği bitiriyordu ( 17 Eki ).  dy:  konsol aralıkları ( çizimin düşey
    girdisi ya da hesabın girdisi — anahtarlar aynı ).  Hesap da buradan
    söyler ( mukavemet_girdi._konsol_araliklari )."""
    hata = []
    for alan, ad, boy in (
        ("kabin_konsol_arasi", "Kabin rayı konsollar arası", S["konsol_kabin_boy"]),
        ("agirlik_konsol_arasi", "Ağırlık rayı konsollar arası", S["konsol_agirlik_boy"]),
    ):
        v = dy.get(alan)
        if sayi_mi(v) and 0 < v < boy:
            hata.append(
                f"{ad}:  konsolun ray boyunca boyundan ( {sayi_metni(boy)} mm ) küçük olamaz — "
                f"konsollar üst üste biner ( {sayi_metni(v)} girildi )."
            )
    return hata


def _ana_alanlar(o):
    """Hesabın ve çizimin ana alanları ( okuma sırası iletilerin sırasıdır )."""
    A, sayi, secim = o.A, o.sayi, o.secim
    h = {"mk_yok": mrl_mi(A)}
    #  ── HESAPTAN ──────────────────────────────────────────────────────
    h["G"] = sayi("kuyu_genisligi", "Kuyu genişliği")
    h["kb_g"], h["kb_d"] = (
        sayi("kabin_genisligi", "Kabin genişliği"),
        sayi("kabin_derinligi", "Kabin derinliği"),
    )
    #  RK boşsa ofisin değeri ( hesap da onu yazar — tamamla;  kurtarılmışsa cizimden )
    h["RK"] = sayi("ray_kapi_arasi", "Ray – kapı arası ( RK )", bos=True)
    if h["RK"] is None:
        h["RK"] = _kural(float(alanlar.RK_VARSAYILAN), "ray_kapi_arasi")
    h["kapi_g"] = sayi("kapi_genisligi", "Kat kapısı genişliği")
    h["Gy"], h["Gx"] = (
        sayi("agirlik_genisligi", "Karşı ağırlık genişliği ( Gy )"),
        sayi("agirlik_derinligi", "Karşı ağırlık derinliği ( Gx )"),
    )
    h["kr"], h["ar"] = _profil(A.get("kabin_ray_profili")), _profil(A.get("agirlik_ray_profili"))
    for p, et, a in (
        (h["kr"], "Kabin rayı profili", "kabin_ray_profili"),
        (h["ar"], "Ağırlık rayı profili", "agirlik_ray_profili"),
    ):
        if p is None:
            o.hata.append(
                f"{et}:  seçilmemiş." if bos_mu(A.get(a)) else f"{et}:  okunamadı ( {A.get(a)!r} )."
            )
    h["oran"] = secim("aski_orani", "Askı oranı", (1, 2))
    #  Hesabın seçimleri çizim modülünün kendi doğrulamasına boş gitmesin:
    #  ileti formdaki adla söylensin ( "agirlik.yeri" değil ).
    h["ag_yeri"] = secim("agirlik_yeri", "Karşı ağırlık yeri", girdi.AGIRLIK_YERLERI)
    h["sig_ust"] = secim("siginma_tipi_ust", "Kabin üstü sığınma hacmi tipi", kabin_ustu.SIGINMA)
    h["sig_dip"] = secim("siginma_tipi_dip", "Kuyu dibi sığınma hacmi tipi", kuyu_dibi.SIGINMA)
    h["mk_tip"] = secim("makine_tipi", "Makine tipi", makine.TIPLER)
    h["yan_yatak"] = secim("yan_yatak", "F  ( yan yatak — makine kirişi ölçüsü )", makine.NPU)
    h["halat_n"] = sayi("halat_adedi", "Askı halatı adedi")
    h["halat_d"] = sayi("halat_capi", "Askı halatı çapı")
    h["D1"] = sayi("tahrik_kasnak_capi", "D1 ( tahrik kasnağı çapı )")
    #  Hesabın kaçıklıkları ( ray ekseninden ):  kabin merkezi yc, askı xs · ys
    h["yc"] = sayi("kabin_kaciklik", "Kabin merkezinin y kaçıklığı ( yc )", isaretli=True)
    h["xs"] = sayi("aski_kaciklik_x", "Askı noktasının x kaçıklığı ( xs )", bos=True, isaretli=True)
    h["ys"] = sayi("aski_kaciklik_y", "Askı noktasının y kaçıklığı ( ys )", isaretli=True)
    #  ── ÇİZİMİN KENDİ ALANLARI ───────────────────────────────────────
    h["KD"] = sayi("kuyu_derinligi")
    h["durak"] = sayi("durak_adedi")
    h["kacik"] = sayi("kabin_yana_kaciklik", isaretli=True)
    h["duvar"] = sayi("kuyu_duvar_kalinligi")
    h["montaj"] = secim("kapi_montaji")
    h["kilit"] = secim("kabin_kapisi_kilidi")
    h["esik_arasi"] = sayi("esik_arasi")
    h["kapi_kacik"] = sayi("kapi_kaciklik", isaretli=True)
    h["ag_kacik"] = sayi("agirlik_eksen_kaciklik", isaretli=True)
    h["reg_kacik"] = sayi("regulator_kaciklik", bos=True, isaretli=True)
    h["reg_yan"] = secim("regulator_yani")
    return h


def _cizilemeyen_kacikliklar(o, h, S):
    """ÇİZİMİN MODELLEYEMEDİĞİ KAÇIKLIKLAR.  Çizim kabini raylarının ortasına,
    askıyı kabin ekseninin üstüne koyar;  hesap başka bir yer söylüyorsa
    pafta hesapla çelişir."""
    yc, ys = h["yc"], h["ys"]
    if abs(yc) > 1e-9:
        o.hata.append(
            f"Kabin merkezinin y kaçıklığı ( yc ) {sayi_metni(yc)} mm:  çizim kabini iki rayın "
            "tam ortasında çizer — kabin raylara göre kaçıksa bu henüz çizilemiyor."
        )
    if abs(ys) > 1e-9:
        o.hata.append(
            f"Askı noktasının y kaçıklığı ( ys ) {sayi_metni(ys)} mm:  çizim askıyı raylar "
            "arasının ortasında çizer — yana kaçık askı henüz çizilemiyor."
        )
    if h["xs"] is None:
        o.hata.append("Askı noktasının x kaçıklığı ( xs ) boş — değerini girin.")
    #  MAKARALI KABİN PATENİ ( karar 2 ):  kabin patenlerinin ölçüsü referans
    #  projenin KAYMALI kabin patenlerinden ( paten_yukseklik );  makaralı kabin
    #  pateninin ölçüleri elimizde yok — gelene kadar çizim durur, bölüm 11'in
    #  paten açıklıkları da ölçülmez.  Karşı ağırlık patenleri referans projede
    #  MAKARALIDIR ( çizimin ölçüleri o projeden — sabitler "PATEN" ):  onlar
    #  çizilir.
    if o.A.get("paten_tipi") == "Makaralı":
        o.hata.append(
            f"Kabin paten tipi makaralı:  çizim kabinde yalnız kaymalı patenin ölçüsünü "
            f"bilir ( yükseklik {sayi_metni(S['paten_yukseklik'])} mm ) — makaralı kabin pateninin "
            "ölçüleri gelene kadar çizilmez;  'Kaymalı' seçin."
        )


#  DURAK SINIRI ( gerekçesi şemada, durak_adedi ):  okuyucunun fiziksel tavanı
#  ( _Okuyucu.sayi ) aşanı _ana_alanlar'da durdurur.
DURAK_AZAMI = alanlar.AZAMI["durak_adedi"]


def _dusey_alanlar(o, S, durak):
    """Duraklar, kat yükseklikleri, kuyu dibi zinciri, yükseklikler, tamponlar."""
    sayi = o.sayi
    if durak < 2 or durak != int(durak):
        o.hata.append(f"Durak adedi en az 2 olan bir tam sayı olmalı ( {sayi_metni(durak)} ).")
    seyir = sayi("seyir_mesafesi", "Seyir mesafesi")
    kat_yuksekligi = None
    if seyir is not None and 2 <= durak <= DURAK_AZAMI and durak == int(durak):
        kat_yuksekligi, kat_hata = katlar.araliklar(o.A.get("kat_yukseklikleri"), int(durak), seyir)
        o.hata += kat_hata
    #  KUYU DİBİ ZİNCİRİ:  kabin en alt durakta dururken kaide + tampon +
    #  çarpma arası + kabinin şase altı kuyu dibine eşittir.  Hesap kaideyi
    #  boşsa buradan alır ( cizimden );  girilmişse zincir kapanmalı.
    #  TAMPONUN KURULAMAYAN DÜZENİ ( boş boy kurulamadı, yaylı tampon hızına
    #  izin verilmiyor ):  hesabın tamamla'sı iletiyi kurar ( mukavemet_girdi.
    #  _tampon_iletisi ), çizim aynısını söyler;  kaide boydan türediği için
    #  ayrıca "girilmemiş" denmez.
    if o.A.get("_tampon_iletisi"):
        o.hata.append(o.A["_tampon_iletisi"])
        return None
    KY, baba = (
        sayi("kuyu_dibi", "Kuyu dibi yüksekliği ( KY )"),
        sayi("kabin_tampon_baba", "Kabin tamponu baba yüksekliği"),
    )
    boy, carpma = (
        sayi("kabin_tampon_boyu", "Kabin tamponu uzunluğu"),
        sayi("kabin_carpma_arasi", "Kabin tamponu – çarpma plakası arası"),
    )
    if not o.hata and abs(baba + boy + carpma + S["sase_alt_derinlik"] - KY) > 0.5:
        dogru = KY - boy - carpma - S["sase_alt_derinlik"]
        o.hata.append(
            f"Kuyu dibi zinciri kapanmıyor:  kaide {sayi_metni(baba)} + tampon {sayi_metni(boy)} + çarpma arası "
            f"{sayi_metni(carpma)} + kabinin şase altı {sayi_metni(S['sase_alt_derinlik'])} = "
            f"{sayi_metni(baba + boy + carpma + S['sase_alt_derinlik'])}, kuyu dibi {sayi_metni(KY)} — kabin "
            f"tamponu kaidesine {sayi_metni(dogru)} girin ya da kutuyu boş bırakın ( çizimden gelir )."
        )
    #  Yükseklikler ( en az 2.000, kapı kabinden yüksek değil ) geometri.dogrula'da:
    #  hesap da o doğrulamada durur ( hesap.hesapla ).
    kabin_h, kapi_h = sayi("kabin_ic_yuksekligi"), sayi("kapi_yuksekligi")
    #  TAMPON ADEDİ:  çizim 1 ya da 2 tampon çizer;  ikisinde aralarındaki
    #  uzaklık girilir.  Eskiden 0 ya da 1,5 sessizce 1 sayılıyor, 2'de istenen
    #  "tamponlar arası"nın formda kutusu yoktu ( kullanıcı kararı 4 Eki ).
    tampon = {}
    for tur, et in (("kabin", "Kabin"), ("agirlik", "Ağırlık")):
        n = sayi(f"{tur}_tampon_adedi", f"{et} tamponu adedi")
        ara = sayi(f"{tur}_tampon_arasi", bos=True)
        if n is not None and n not in (1, 2):
            o.hata.append(f"{et} tamponu adedi {sayi_metni(n)}:  çizim 1 ya da 2 tampon çizer.")
        elif n == 2 and ara is None:
            o.hata.append(f"{ALAN[f'{tur}_tampon_arasi'][1]}:  iki tamponda girilmeli.")
        tampon[tur] = (int(n) if n in (1, 2) else None, ara)
    return {"kat_yuksekligi": kat_yuksekligi, "kabin_h": kabin_h, "kapi_h": kapi_h, "tampon": tampon}


def _kapi_ve_aski(o, S, h):
    """Kapı bölgesi ( kapı hattı, kabinin ön payı ), askı düzeni, regülatörün yeri."""
    A, sayi, secim = o.A, o.sayi, o.secim
    #  ── KAPI BÖLGESİ ─────────────────────────────────────────────────
    #  Kapı hattı ( kat eşiğinin kabine bakan kenarı ):  kuyu içine montajda
    #  kasa + eşik, duvar boşluğunda yalnız eşik kuyuya taşar.
    #  Eşiklerin derinliği kapı tipinden ( 3 kanatlı teleskopikte 135 — girdi.esik_derinligi ).
    kapi_tip = A.get("kat_kapisi_tipi")
    hat = girdi.kapi_bolgesi({"kapi": {"montaj": h["montaj"], "tip": kapi_tip}, "kabin": {"on_pay": 0}}, S)[
        "hat"
    ]
    on_pay = hat + h["esik_arasi"] + girdi.esik_derinligi(S, kapi_tip, kabin=True)
    kapi_arasi = hat + h["RK"]
    kx = h["G"] / 2.0 + h["kacik"]

    #  ── ASKI ─────────────────────────────────────────────────────────
    #  Askı noktasının derinlikteki yeri hesabın xs'inden:  çizimde askı
    #  merkezi kabin ( pano dahil ) merkezine göre kaydırılarak verilir.
    xs, kb_g, ag_yeri = h["xs"], h["kb_g"], h["ag_yeri"]
    aski_y = kapi_arasi + xs
    kabin_merkez = on_pay + (h["kb_d"] + S["kabin_pano_arka"]) / 2.0
    aralik = sayi("kabin_kasnak_arasi", bos=True)
    D1_, dusey_ara, eski_kural = h["D1"] or 0.0, None, None
    if h["oran"] == 1:
        #  1:1:  tek bağlantı, kabin şasesinin üst kirişinin ortasında
        aski = {"duzen": "Doğrudan", "nokta_kaciklik": aski_y - kabin_merkez}
    else:
        duzen, Dk = secim("aski_duzeni"), sayi("kabin_kasnak_capi")
        eski_kural = kb_g + 30.0 if duzen == "Kabin altı" else kb_g - 2 * 200.0 - (Dk or 0)
        if not aralik and duzen == "Kabin altı" and ag_yeri in ("Sağ", "Sol") and Dk:
            ray_duvar = sayi("agirlik_ray_duvar", bos=True) or _kural(
                _agirlik_ray_duvari(h["Gx"], h["ar"]), "agirlik_ray_duvar"
            )
            dusey_ara = _dusey_kasnak_arasi(kx, kb_g, Dk, D1_, h["G"], ray_duvar, ag_yeri, S)
        aski = {
            "duzen": duzen,
            "kasnak_capi": Dk,
            "kasnak_arasi": aralik or _kural(dusey_ara or eski_kural, "kabin_kasnak_arasi"),
            "kasnak_kaciklik": aski_y - kabin_merkez,
        }
    aski.update(halat_adedi=h["halat_n"], halat_capi=h["halat_d"])

    #  "Karşı ağırlığın karşısı" tercih edilen yandır, zorunlu değil:  gergi orada
    #  sığmıyorsa öbür kabin rayı denenir ( _regulator_yeri ).  Ağırlık arkadayken
    #  önce sağ.  28 Eki'ye dek yandaki ağırlıkta denenmiyordu:  küçük kuyuda
    #  karşıdaki gergi ağırlığı kuyudan taşırıyor, öbür yanda sığdığı hâlde ret.
    reg_yan = h["reg_yan"]
    reg_yan_serbest = reg_yan == "Karşı ağırlığın karşısı"
    if reg_yan == "Karşı ağırlığın karşısı":
        reg_yan = "Sol" if ag_yeri == "Sağ" else "Sağ"
    #  Regülatör ile kabin halat bağlantısı aynı rayın başındadır:  boşsa
    #  regülatör askı halatlarının çizgisinin öbür yanına ( referans proje:  halatlar
    #  ray ekseninin 250 önünde, regülatör 280 arkasında ).
    reg_kacik = h["reg_kacik"]
    reg_bos = reg_kacik is None
    if reg_bos:
        reg_kacik = _kural(-280.0 if xs > 0 else 280.0, "regulator_kaciklik")
    return {
        "on_pay": on_pay,
        "kapi_arasi": kapi_arasi,
        "kx": kx,
        "aski": aski,
        "dusey_ara": dusey_ara,
        "eski_kural": eski_kural,
        "reg_yan": reg_yan,
        "reg_yan_serbest": reg_yan_serbest,
        "reg_kacik": reg_kacik,
        "reg_bos": reg_bos,
        "agirlik_tampon_boyu": sayi("agirlik_tampon_boyu", bos=True)
        or _kural(sayi("kabin_tampon_boyu", "Kabin tamponu uzunluğu"), "agirlik_tampon_boyu"),
        "Da": sayi("agirlik_kasnak_capi") if h["oran"] == 2 else None,
    }


def _proje(o, sonuc, proje_adi, sira):
    """Çizim girdisinin "proje" bölümü:  adlar, ölçek, hesabın hükmü, kuyu grubu."""
    return {
        "ad": proje_adi or "",
        "asansor": asansor_adi(o.A, sira),
        "olcek": 20,
        #  Hesabın uygun bulmadığı bölümler:  ekran parçalarını turuncu
        #  işaretler, pafta her çizimin künyesinin altına not yazar
        #  ( cizim/hesap_isareti.py — 1 Kas )
        #  Avanda ürün bölümleri hüküm değildir ( cizim/avan_kipi.py ):  işaret / not yok
        "hesap_uygun_degil": [] if avan_kipi.acik() else hesap_isareti.uygun_olmayanlar(sonuc),
        "avan": avan_kipi.acik(),
        #  Avanın kendi motor gücü ( Nsç, kW ) ve kişi sayısı ( trafik hesabının kapasitesi ) —
        #  veri tablosuna
        "avan_motor_gucu": avan_kipi.veri().get("motor_gucu"),
        "avan_kisi": avan_kipi.veri().get("kisi"),
        #  Tek kuyuda ( tasarim/alanlar KUYU DÜZENİ ) asansörün kuyudaki yeri — 1 solda,
        #  2 sağda;  None:  kendi kuyusunda ( cizim/grup.py ) — ve aradaki ayırma kirişi
        #  ( NPU;  None:  seçilmedi )
        **_kuyu_duzeni(o, sira),
    }


def _kuyu_duzeni(o, sira):
    """Tek kuyuda asansörün yeri ( "Soldaki asansör" — numara konum değildir ) ve
    aradaki ayırma kirişi;  kendi kuyusundaysa ikisi de None."""
    if o.secim("kuyu_duzeni") != gorunum.TEK_KUYU:
        return {"grup_sirasi": None, "ayirma_kirisi": None}
    #  Hesap motoru çizimden ölçerken sırasız çağırır:  numara girdide
    #  ( uygulama_hesabi.hesapla_coklu )
    no = o.A.get("_asansor_no") or sira
    return {
        "grup_sirasi": 1 if no == o.secim("soldaki_asansor") else 2,
        "ayirma_kirisi": _deger(o.A, "ayirma_kirisi"),
    }


def _girdi_sozlugu(o, sonuc, proje_adi, sira, ozel, h, d, k):
    """Çizim girdisi ( g ) — makine dairesi hariç.  Değerler sözlüğün yazılış
    sırasıyla okunur ( hata iletilerinin sırası )."""
    A, sayi, secim = o.A, o.sayi, o.secim
    G, duvar, kb_g, kx, kapi_g = h["G"], h["duvar"], h["kb_g"], k["kx"], h["kapi_g"]
    Gy, Gx, kr, ar, tampon = h["Gy"], h["Gx"], h["kr"], h["ar"], d["tampon"]
    return {
        #  Hesabın Sabitler sekmesindeki kabin ölçüleri:  bütün çizimler okur
        "_cizim_sabitleri": ozel,
        "proje": _proje(o, sonuc, proje_adi, sira),
        #  Duvarlar ayrı ayrı ( boşsa ortak kalınlık );  kuyu dibinin ve tavanın
        #  döşemesi ortak kalınlıktadır ( eskiden ön duvarınkini kullanıyordu ).
        #  Tavan döşemesinin kendi kutusu var ( karar 3 — KOT_PLANI ):  boşsa ortak
        #  kalınlık ( tavan_dosemesi );  kesitler ve makine dairesi onu okur.
        "kuyu": {
            "genislik": G,
            "derinlik": h["KD"],
            "doseme": duvar,
            "tavan_dosemesi": (sayi("tavan_dosemesi", bos=True) or _kural(duvar, "tavan_dosemesi"))
            if duvar
            else None,
            **{
                f"duvar_{y}": (sayi(f"kuyu_duvar_{y}", bos=True) or _kural(duvar, f"kuyu_duvar_{y}"))
                if duvar
                else None
                for y in ("on", "arka", "sol", "sag")
            },
        },
        "kabin": {"genislik": kb_g, "derinlik": h["kb_d"], "kaciklik_y": h["kacik"], "on_pay": k["on_pay"]},
        "kapi": {
            "genislik": kapi_g,
            "sol_pay": kx + h["kapi_kacik"] - kapi_g / 2.0,
            "yukseklik": d["kapi_h"],
            "tip": A.get("kat_kapisi_tipi"),
            "montaj": h["montaj"],
            "kilit": h["kilit"],
        },
        "kabin_ray": {
            "arasi": sayi("kabin_ray_arasi", bos=True) or _kural(kb_g + 200.0, "kabin_ray_arasi"),
            "kapi_arasi": k["kapi_arasi"],
            "b": kr[0],
            "h": kr[1],
        },
        "agirlik": {
            "yeri": h["ag_yeri"],
            "genislik": Gy,
            "derinlik": Gx,
            "ray_arasi": sayi("agirlik_ray_arasi", bos=True)
            or _kural(Gy + alanlar.AGIRLIK_PATEN_PAYI, "agirlik_ray_arasi"),
            "ray_duvar": sayi("agirlik_ray_duvar", bos=True)
            or _kural(_agirlik_ray_duvari(Gx, ar), "agirlik_ray_duvar"),
            "eksen_kaciklik": h["ag_kacik"],
            "b": ar[0],
            "h": ar[1],
            "kasnak_capi": k["Da"],
            #  yalnız çizilen biçim için ( zarf iki tipte aynı — sabitler PATEN )
            "paten_tipi": A.get("agirlik_paten_tipi"),
        },
        "aski": k["aski"],
        "kabin_ustu": {"siginma_tipi": h["sig_ust"]},
        "kuyu_dibi": {
            "derinlik": sayi("kuyu_dibi", "Kuyu dibi yüksekliği ( KY )"),
            "siginma_tipi": h["sig_dip"],
            "kabin_tampon_adedi": tampon["kabin"][0],
            "kabin_tampon_arasi": tampon["kabin"][1],
            "agirlik_tampon_adedi": tampon["agirlik"][0],
            "agirlik_tampon_arasi": tampon["agirlik"][1],
            "regulator_yan": k["reg_yan"],
            "regulator_kaciklik": k["reg_kacik"],
            "regulator_halat_capi": sayi("reg_halat_capi", "Regülatör halatı çapı"),
            "regulator_kasnak_capi": sayi("reg_kasnak_capi", "Regülatör kasnak çapı"),
            #  Hesap yapılamadıysa yok ( kutularda yalnız ad yazar ).  Avanda avanın kendi
            #  hesabından, ray konsolu yükleri olmadan ( avan_kipi )
            "kuvvetler": (avan_kipi.veri().get("kuvvetler") if avan_kipi.acik() else kuvvetler(sonuc))
            or None,
        },
        "dusey": {
            "kabin_ic_yukseklik": d["kabin_h"],
            "kabin_paten_arasi": sayi("kabin_paten_arasi", "Kabin paten arası"),
            "agirlik_paten_arasi": sayi("agirlik_paten_arasi", "Ağırlık paten arası"),
            "son_kat": sayi("son_kat_yuksekligi", "Son kat yüksekliği"),
            "beyan_hizi": sayi("beyan_hizi", "Beyan hızı"),
            "durak_adedi": int(h["durak"]),
            "kat_yuksekligi": d["kat_yuksekligi"],
            #  Kotla girişte en alt durağın kotu:  yalnız kot yazılarına eklenir
            #  ( dusey.kot_yazisi );  ölçüyle girişte yok — eski girdi aynı kalır
            **({"kot_ofseti": float(A["_kot"]["ofset"])} if katlar.kot_kipi(A) else {}),
            "kabin_tampon_baba": sayi("kabin_tampon_baba", "Kabin tamponu baba yüksekliği"),
            "kabin_tampon_boyu": sayi("kabin_tampon_boyu", "Kabin tamponu uzunluğu"),
            "kabin_carpma_arasi": sayi("kabin_carpma_arasi", "Kabin tamponu – çarpma plakası arası"),
            "kabin_tampon_ezilme": sayi("kabin_tampon_ezilme", "Kabin tamponu ezilme miktarı"),
            "agirlik_tampon_baba": sayi("agirlik_tampon_baba", "Ağırlık tamponu baba yüksekliği"),
            "agirlik_tampon_boyu": k["agirlik_tampon_boyu"],
            "agirlik_carpma_arasi": sayi("agirlik_carpma_arasi", "Ağırlık tamponu – çarpma plakası arası"),
            "agirlik_tampon_ezilme": sayi("agirlik_tampon_ezilme", "Ağırlık tamponu ezilme miktarı"),
            "kabin_konsol_arasi": sayi("kabin_konsol_arasi", "Kabin rayı konsollar arası"),
            "agirlik_konsol_arasi": sayi("agirlik_konsol_arasi", "Ağırlık rayı konsollar arası"),
        },
        "makine": {
            "tahrik_kasnak_capi": h["D1"],
            "yeri": "Kuyu üstü" if h["mk_yok"] else "Makine dairesi",
            "tip": h["mk_tip"],
            "yan_yatak": h["yan_yatak"],
            #  Makine dairesizde kirişlerin oturduğu yer ( hesabın "Makine yükünün
            #  yolu" ):  karşı ağırlık raylarına ya da duvardan duvara ( bina yapısı ).
            #  Arkadaki ağırlıkta makine hep duvardan duvara kirişlerdedir.
            "kiris": "duvar" if A.get("makine_raya_biniyor") == "Bina yapısına" else "ray",
            "saptirma_kasnak_capi": sayi("makine_saptirma_capi"),
            #  Makine dairesizde gövdenin tahrik kasnağına göre yanı ( kuyu_ustu._govde_yani )
            "govde_yonu": secim("makine_govde_yonu"),
        },
        "kuyu_ustu": {"acil_pano_yan": secim("acil_pano_yani")},
        "veri": _veri(A, sonuc),
    }


def _veri(A, sonuc):
    """Yalnız veri tablosunda yazılanlar ( veri_tablosu ) — çizimin geometrisine
    girmez, boşsa satırı yazılmaz ( hata değil ).  Kişi sayısı hesabın
    özetinden ( TS EN 81-20 m.5.4.2.3:  yükten ve kabin alanından
    bulunan iki sayının küçüğü )."""

    def sayi(k):
        v = A.get(k)
        return float(v) if sayi_mi(v) and v > 0 else None

    def yazi(k):
        v = A.get(k)
        return None if bos_mu(v) else " ".join(str(v).split())

    oz = (sonuc.get("ozet") or {}) if isinstance(sonuc, dict) and sonuc.get("aktif") else {}
    return {
        "tip": yazi("asansor_tipi"),
        "yuk": sayi("beyan_yuku"),
        "kisi": oz["kabin_kisi"] if sayi_mi(oz.get("kabin_kisi")) else None,
        "motor_gucu": sayi("motor_gucu"),
        "kabin_rayi": yazi("kabin_ray_profili"),
        "agirlik_rayi": yazi("agirlik_ray_profili"),
        "tampon": yazi("tampon_tipi"),
        "guvenlik": yazi("guvenlik_tertibati"),
    }


def _makine_dairesi_girdisi(o, g, h):
    """Makine dairesinin girdisi ( g["makine_dairesi"] )."""
    sayi, secim = o.sayi, o.secim
    G, ku = h["G"], g["kuyu"]
    genislik, derinlik = (
        sayi("mk_genislik", "Makine dairesi genişliği"),
        sayi("mk_uzunluk", "Makine dairesi uzunluğu"),
    )
    md_duvar = sayi("md_duvar")
    mx, my = sayi("md_x", bos=True, isaretli=True), sayi("md_y", bos=True, isaretli=True)
    if genislik is None:
        return
    x = (
        mx
        if mx is not None
        else _kural(-ku["duvar_sol"] - (genislik - (G + ku["duvar_sol"] + ku["duvar_sag"])) / 2.0, "md_x")
    )
    #  TEK KUYUDA oda iki asansörün:  yeri kuyunun sol iç köşesine göre ( soldaki
    #  asansörün koordinatı ), boşsa bütün kuyuya ortalı;  sağdaki asansör odayı
    #  soldaki bölme + kiriş kadar solda görür ( uygulama_istegi._tek_kuyu_bolmeleri )
    bolme = o.A.get("_kuyu_bolmeleri")
    if g["proje"]["grup_sirasi"] and g["kuyu"].get("acik_yan") and bolme:
        Gs, Gr = bolme
        ara = g["kuyu"]["duvar_sag" if g["proje"]["grup_sirasi"] == 1 else "duvar_sol"]
        t = ku["duvar_sol"] if g["proje"]["grup_sirasi"] == 1 else ku["duvar_sag"]
        if mx is None:
            x = _kural(-t - (genislik - (Gs + ara + Gr + 2 * t)) / 2.0, "md_x")
        if g["proje"]["grup_sirasi"] == 2:
            x = x - (Gs + ara)
    g["makine_dairesi"] = {
        "genislik": genislik,
        "derinlik": derinlik,
        "duvar": md_duvar,
        #  Boşsa oda kuyunun dış genişliğine ortalı, önü kuyunun ön
        #  duvarının dış yüzüyle hizalı ( çizim örneğinin düzeni ).  Duvarlar
        #  KENDİ kalınlıklarıyla:  ortak kalınlıkla kurulunca sol / ön duvarı
        #  farklı kuyuda oda sessizce kayıyordu ( 20 Eki ).
        "x": x,
        "y": my if my is not None else _kural(-ku["duvar_on"], "md_y"),
        "kapi_duvar": secim("md_kapi_duvar"),
        "kapi_konum": sayi("md_kapi_konum"),
        "kapi_genislik": sayi("md_kapi_genislik"),
        "pano_duvar": secim("md_pano_duvar"),
        "yukseklik": sayi("md_yukseklik"),
        "kapi_yukseklik": sayi("md_kapi_yukseklik"),
        "tabliye_yuksekligi": sayi("tabliye_yuksekligi", "Tabliye beton yüksekliği", sifir=True),
        "sase_yuksekligi": sayi("sase_yuksekligi", "Şase yüksekliği"),
        "dikine_kiris": secim("dikine_kiris", "E  ( dikine kiriş ölçüsü )", makine.NPU),
    }
    _tek_kuyu_odasi(g)


def _tek_kuyu_odasi(g):
    """TEK KUYUDA makine dairesi iki asansörün:  her asansörün panosu ve çalışma
    alanı odanın KENDİ yarısında ( sınır ayırma kirişinin ortası — makine_dairesi.
    _pano_yeri );  pano duvarı yan duvarsa ( Sol · Sağ ) her asansör kendi dış yan
    duvarını kullanır ( iki pano aynı köşeye düşmesin — kullanıcı kararı 2 Kas:
    "her biri kendi asansörünün tarafında" )."""
    yan = g["kuyu"].get("acik_yan")
    if not g["proje"]["grup_sirasi"] or not yan:
        return
    md, k = g["makine_dairesi"], g["kuyu"]
    xm = k["genislik"] + k["duvar_sag"] / 2.0 if yan == "Sağ" else -k["duvar_sol"] / 2.0
    md["yari"] = (yan, xm)
    #  Ana şalteri ve panosu asansörün adıyla ( m.5.10.5.2 )
    md["pano_adi"] = f"{g['proje']['asansor']} PANOSU"
    if md["pano_duvar"] in ("Sol", "Sağ"):
        md["pano_duvar"] = "Sol" if yan == "Sağ" else "Sağ"


def _kasnak_arasi_sec(g, eski_kural):
    """Düşey iniş için bulunan kasnaklar arası halatı kuyudaki bir parçaya
    ( kabin rayının ara kirişi, konsol ) çarptırıyorsa eski kural:  kuyu
    kabinden geniş, ağırlık duvarla birlikte uzaklaşmışsa halat kabine yakın
    kalır, ağırlığa eğik iner ( sapma ölçüsü;  sarım açısı girilmeli ).  Makine
    dairesizde rayı – duvar boşsa ağırlık sonra halatın altına kayar
    ( _yan_agirligi_halatin_altina )."""

    try:
        #  Kasnağın kendisi de çarpabilir ( kabin_ustu._kasnak_engelleri — 15 Eki )
        carpar = any(
            h.startswith(("Halat (", "Kabin kasnağı (")) for h in kabin_ustu.yerlesim(g, asili=False)["hata"]
        )
    except sorun.BILINEN:
        log.debug("yedek değer kullanılıyor ( çizim kurulamadı )", exc_info=True)
        carpar = True
    if carpar:
        g["aski"]["kasnak_arasi"] = _kural(eski_kural, "kabin_kasnak_arasi")


def _regulator_yeri(g, kaciklik_serbest=True, yan_serbest=False):
    """Regülatör kaçıklığı boşsa:  varsayılan yer ( 280, askı halatlarının
    öbür yanında ) gergiyi bir raya, tampona ya da duvara çarptırıyorsa ( 320
    kg kabinlerde ağırlık arka duvarı aşar ) çarpmayan en yakın yer seçilir:  öbür yan,
    sonra 200 · 360 · 440 ( gerginin oluk aralığına kırpılır ).  yan_serbest
    ( "karşı ağırlığın karşısı" — ağırlık arkada ya da yanda ):  ilk ray çarpıyorsa öbür kabin rayı da denenir
    ( 12495-18:  sağ ray duvara 50 mm, eski 160'lık gergi ağırlığı duvara 7,5
    kalıyordu;  82'lik ağırlıkla sağ rayın önüne, −280'e iner ).
    Hiçbiri çarpmaktan kurtulmuyorsa varsayılan kalır ( çizim hatayı söyler )."""
    kd = g["kuyu_dibi"]
    kd["regulator_kaciklik"], kd["regulator_yan"] = _regulator_secimi(
        g, kaciklik_serbest=kaciklik_serbest, yan_serbest=yan_serbest
    )


@istek_onbellegi.sakla
def _regulator_secimi(g, kaciklik_serbest, yan_serbest):
    """_regulator_yeri'nin bulduğu ( kaçıklık , yan ).  Girdinin içeriğiyle saklanır
    ( istek_onbellegi ):  çizim girdisi bir sınamada birkaç kez kurulur ( hesabın
    varsayılanları, çizimden gelen değerler, kurtarma, çizim ), her seferinde
    adaylar baştan deneniyordu — her aday bir kuyu dibi ve kuyu üstü / makine
    dairesi yerleşimi:  avan seçicisinde yerleşim isteklerinin yarısı ( 11 Ara ölçümü,
    2000 kg makine daireli:  37.920'nin 18.720'si ).  Adayları denerken g'yi yerinde
    değiştirir;  çağıran sonucu yazar ( önbellekten gelince g değişmemiştir )."""
    kd = g["kuyu_dibi"]
    ilk, ilk_yan = kd["regulator_kaciklik"], kd["regulator_yan"]

    def carpisma(c, yan=ilk_yan):
        #  Gergi kuyu dibinde, regülatörün kendisi kuyu tepesinde ( ya da
        #  makine dairesinde ):  ikisi de çarpmamalı.
        #  Kuyu dibinde çarpıyorsa tepeye bakılmaz ( makine dairesinin bakım
        #  alanını aramak pahalı — ölçü çözümlemesi her çizimi yüzlerce kez kurar ).
        kd["regulator_kaciklik"], kd["regulator_yan"] = c, yan
        try:
            h = [x for x in kuyu_dibi.yerlesim(g)["hata"] if "egülatör" in x]
            if h:
                return h
            h = (
                kuyu_ustu.yerlesim(g) if g["makine"]["yeri"] == "Kuyu üstü" else makine_dairesi.yerlesim(g)
            ).get("hata") or []
        except sorun.BILINEN:
            log.debug("yedek değer kullanılıyor ( çizim kurulamadı )", exc_info=True)
            return ["?"]
        return [x for x in h if "egülatör" in x]

    isaret = 1 if ilk > 0 else -1
    #  Adaylar gerginin oluk aralığına kırpılır ( kuyu_dibi._gergi_rayda:  plaka
    #  rayda kalmalı — Ø240'ta 267 – 442 )
    lo, hi = parcalar.gergi_ray_araligi(kd["regulator_kasnak_capi"])
    adaylar = (max(200.0, math.ceil(lo)), 360.0, min(440.0, math.floor(hi)))
    kaciklar = [ilk] + (
        [-ilk] + [v * i for v in adaylar for i in (isaret, -isaret)] if kaciklik_serbest else []
    )
    yanlar = [ilk_yan] + ([("Sol" if ilk_yan == "Sağ" else "Sağ")] if yan_serbest else [])
    for yan in yanlar:
        for c in kaciklar:
            if not carpisma(c, yan):
                return c, yan
    return ilk, ilk_yan


#  HESABIN ÇİZİMDEN TÜRETİLEN GİRDİLERİ:  hesapta BOŞ bırakılırsa değeri
#  çizimin geometrisinden gelir ve hesaba o değer girer ( ekranda kutunun
#  içinde gri yazar ).  Girilmişse girilen kullanılır ve çizimle
#  karşılaştırılır ( tutarlilik ).
#  Kuralları tasarım şemasındadır ( Alan.cizimden ).
CIZIMDEN = gorunum.cizimden()


def kasnaklar(g):
    """Çizilen saptırma kasnaklarının çapları ( tahrik kasnağı hariç ):  2:1
    askıda iki kabin kasnağı ve karşı ağırlık kasnağı, makine dairesinde
    çizildiyse saptırma kasnağı."""
    a, c = g["aski"], []
    if a["duzen"] != "Doğrudan":
        c += [a["kasnak_capi"], a["kasnak_capi"], g["agirlik"]["kasnak_capi"]]
    if g["makine"]["yeri"] == "Makine dairesi":
        try:
            sap = makine_dairesi.yerlesim(g).get("saptirma")
        except sorun.BILINEN:
            log.debug("yedek değer kullanılıyor ( çizim zaten reddeder )", exc_info=True)
            sap = None
        if sap:
            c.append(sap["D"])
    return c


def _aski_x(A):
    """Askının ray ekseninden kaçıklığı ( xs ).
      2:1   ağırlık yandayken:  tahrik kasnağının iki halat inişi aynı düşey
            düzlemdedir;  kabin kasnaklarının çizgisi karşı ağırlık kasnağının
            kabine yakın teğetindedir ( referans proje:  kasnaklar ağırlık ekseninin
            200, ray ekseninin 250 önünde ).
      1:1   halatlar kabin şasesinin üst kirişinin ortasındaki bağlantıda biter;
            kiriş ray ekseni üstündedir:  0 ( LiftDesigner 12744-3 ).
      2:1   ağırlık arkadayken ( kabin üstünde çapraz kasnaklar — arka_aski ):
            iki düşey halatın ortası kabinin ( pano dahil ) derinlik ortasıdır
            ( kullanıcı kararı:  askı kabin merkezinde ).
    Ölçüsü eksikse None.

    YALNIZ KENDİ ÖLÇÜLERİNDEN hesaplanır:  başka bir girdideki hata ( kuyu
    dibi zinciri, kuyu derinliği … ) türetmeyi durdurmaz — o hata kendi
    iletisiyle söylenir, "xs boş" diye değil."""
    oran = A.get("aski_orani")
    if oran == 1:
        return 0.0
    if (
        oran == 2
        and A.get("agirlik_yeri") == "Arka"
        and varsayilan_deger(A, "kapi_montaji") in girdi.KAPI_MONTAJLARI
    ):
        v = [A.get("ray_kapi_arasi"), A.get("kabin_derinligi"), varsayilan_deger(A, "esik_arasi")]
        if not all(sayi_mi(x) for x in v):
            return None
        RK, kb_d, esik = v
        S = sabitler.sabitler(cizim_sabitleri(A))
        tip = A.get("kat_kapisi_tipi")
        hat = girdi.kapi_bolgesi(
            {"kapi": {"montaj": varsayilan_deger(A, "kapi_montaji"), "tip": tip}, "kabin": {"on_pay": 0}}, S
        )["hat"]
        return (
            hat
            + esik
            + girdi.esik_derinligi(S, tip, kabin=True)
            + (kb_d + S["kabin_pano_arka"]) / 2.0
            - (hat + RK)
        )
    if (
        oran != 2
        or A.get("agirlik_yeri") not in ("Sağ", "Sol")
        or varsayilan_deger(A, "kapi_montaji") not in girdi.KAPI_MONTAJLARI
    ):
        return None
    v = [A.get("ray_kapi_arasi"), A.get("kabin_derinligi")] + [
        varsayilan_deger(A, k) for k in ("esik_arasi", "agirlik_eksen_kaciklik")
    ]
    Da = varsayilan_deger(A, "agirlik_kasnak_capi")
    if not all(sayi_mi(x) for x in v + [Da]):
        return None
    RK, kb_d, esik, ag_kacik = v
    S = sabitler.sabitler(cizim_sabitleri(A))
    tip = A.get("kat_kapisi_tipi")
    hat = girdi.kapi_bolgesi(
        {"kapi": {"montaj": varsayilan_deger(A, "kapi_montaji"), "tip": tip}, "kabin": {"on_pay": 0}}, S
    )["hat"]
    ray_y = hat + RK
    kabin = hat + esik + girdi.esik_derinligi(S, tip, kabin=True) + (kb_d + S["kabin_pano_arka"]) / 2.0
    ag_y = ray_y + ag_kacik
    return min((ag_y - Da / 2.0, ag_y + Da / 2.0), key=lambda t: abs(t - kabin)) - ray_y


def _saptirma(g):
    """Makine dairesindeki saptırma kasnağı ( yoksa, makine dairesizde ya da
    çizim kurulamıyorsa None ).  Gerekip gerekmediği ve çapı halat aralığı ile
    tahrik kasnağından çıkar — odanın öbür hatalarından bağımsız."""
    if g is None or g["makine"]["yeri"] != "Makine dairesi":
        return None

    try:
        return makine_dairesi.yerlesim(g).get("saptirma")
    except sorun.BILINEN:
        log.debug("yedek değer kullanılıyor ( çizim kendi hatasını söyler )", exc_info=True)
        return None


def _kasnak_caplari(A, sap):
    """Hesabın D2 / Ds'si için çizilecek saptırma kasnakları — girdilerden
    doğrudan:  2:1 askıda iki kabin kasnağı ve karşı ağırlık kasnağı;  makine
    dairesinde çiziliyorsa saptırma kasnağı ( sap )."""
    c = []
    if A.get("aski_orani") == 2:
        Dk, Da = varsayilan_deger(A, "kabin_kasnak_capi"), varsayilan_deger(A, "agirlik_kasnak_capi")
        if not (sayi_mi(Dk) and sayi_mi(Da) and Dk > 0 and Da > 0):
            return None
        c = [izli.sayi(Dk), izli.sayi(Dk), izli.sayi(Da)]
    if sap:
        c.append(sap["D"])
    return c


def _cift_sarim(A):
    """Kanal çift sarımlı mı:  halat tahrik kasnağının üzerinden iki kez geçer."""
    return "çift sarım" in str(A.get("kanal_sekli") or "").lower()


#  ══ YERLEŞİM KURTARMASI ( 23 Kas ) ══════════════════════════════════════════
#  Kabinin yana kaçıklığı ve kat kapısının kaçıklığı BOŞSA 0'dır ( kabin kuyunun,
#  kapı kabinin ortasında ).  Kurulabilen düzenlerin çoğunda doğrudur;  ama yandaki
#  ağırlıklı gerçek kuyularda ( ofisin referans projesi ve LD 4815-6:  kuyu kabinden
#  750 geniş ) ağırlık kabin rayının ara kirişine çarpıyor, kabin kapısının kanat cebi
#  ara kirişe ya da duvara giriyordu:  kuyu yetiyorken çizim kurulmuyor, "Düzeltme
#  öner" iki üç adımda kuruyordu ( 23 Kas taraması — cikti/araclar/kurulamayan_23kas ).
#  Kurtarma o adımları ilk kurulumda atar:  varsayılan yerleşim planda çakışıyorsa
#  sorunun açığı ( Sorun.fark ) ya da çakışan kutular kadar kabini ağırlıktan, kapıyı
#  engelden uzağa kaydırır;  her adımda yeniden kurup denetler.
#    ·  yalnız BOŞ alanlar oynar ( girilen değer olduğu gibi kalır );
#    ·  yalnız yerleşimin çakışmaları için ( _yerlesim_sorunlari ) — başka bir sorun
#       varsa çalışmaz;  çözemezse varsayılanlar kalır:  kurulabilen düzen değişmez;
#    ·  İKİ TUR:  önce yalnız yanal kaydırma;  çözülmezse ve RK ( ray – kapı arası )
#       boşsa RK da oynar — kabin kapısının cebi ya da operatörü arkasındaki ara
#       kirişe, konsola, ağırlığa çarpıyorsa raylar ( ve yandaki ağırlık ) çakışma kadar
#       arkaya alınır ( derin kabinde ağırlığa doğru açılan ya da merkezi kapı:  BAR
#       2515, 1000 kg 1.100 × 2.100 — 23 Kas ).  RK hesabın girdisidir ( ray hesabı ):
#       yalnız yanal yetmediğinde ve kabin ortasının RK_KABIN_ORTASI_PAYI arkasına dek;
#       askı kaçıklığı ( xs — RK'dan türer ) yeniden hesaplanır;
#    ·  tek kuyuda çalışmaz:  komşu asansörün yeri bu denetimde yok.
#  Değer çizimden gelir ( CIZIMDEN ):  hesap, ekran ( soluk kutu ) ve bütün çizimler
#  aynı sayıyı okur.
KURTARMA_ALANLARI = ("kabin_yana_kaciklik", "kapi_kaciklik")
RK = "ray_kapi_arasi"
KURTARMA_TURU = 6
#  ÇİZİM KABULÜ:  kurtarılan RK en çok kabin derinliğinin ortasının bu kadar arkasına
#  ( ofisin gerçek projelerinde ray kabin ortasının 60 – 190 mm arkasında:  LD 4815-6
#  RK 890, referans proje 1.017 — 1.400 derin kabin;  BAR 2515 1.370 — 2.100 derin )
RK_KABIN_ORTASI_PAYI = 200.0
#  girdi.dogrula'nın kurtarılabilen sorunları ( parça listeleriyle tanınır ):  ağırlık –
#  ara kiriş ( _ara_kiris ), ağırlık – kabin 50 mm ( m.5.2.5.5.1 h ), kanat cebi – duvar
_AGIRLIK_SORUNLARI = (("ara_kiris",) + girdi.P_AGIRLIK, girdi.P_AGIRLIK + girdi.P_KABIN)
_CEP_SORUNU = girdi.P_KANAT
#  Kabinle birlikte kaymayan engeller:  kabin kayınca kapı onlardan uzaklaşır
_KABINLE_KAYMAYAN = frozenset(("agirlik_ray", "agirlik_blok"))


def _yerlesim_sorunlari(g):
    """Yerleşimin kurtarılabilen çakışmaları ( tür , veri ) — denetimlerin
    sırasıyla:  girdi ( ağırlık, kanat cebi – duvar ), kanat cebi – kuyu
    parçaları, kapı operatörü.  [] temiz;  None:  başka bir sorun var."""
    hata = girdi.dogrula(g)
    if hata:
        tur = []
        for h in hata:
            p = sorun.parcalari(h)
            if p in _AGIRLIK_SORUNLARI:
                tur.append(("agirlik", h))
            elif p == _CEP_SORUNU:
                tur.append(("cep_duvar", h))
            else:
                return None
        return tur
    S = sabitler.sabitler(g.get("_cizim_sabitleri"))
    cift = geometri.kanat_cebi_cakismalari(g, S)
    if cift:
        return [("cep_engel", c) for c in cift]
    try:
        ku = kabin_ustu.yerlesim(g, asili=False)  # operatör küpeşteye bağlı değil
    except sorun.BILINEN:
        log.debug("kabin üstü kurulamadı:  kurtarma operatöre bakmaz", exc_info=True)
        return []
    return [("operator", c) for c in kabin_ustu.operator_cakismalari(ku)]


def _kapiyi_kaydir(g, x, serbest, kayma, kabinle):
    """Kat kapısını kayma kadar ( + sağa ) kaydırır:  önce kabinin önünde ( kapı
    kaçıklığı — kapı boşluğu kabinin önünden taşmaz:  girdi._sase_ve_kapi ), kalanı
    kabinle ( kabinle:  engel kabinle kaymıyorsa ).  Tam kaydırılamıyorsa None."""
    y, kalan = {}, kayma
    if "kapi_kaciklik" in serbest:
        sinir = max(0.0, (g["kabin"]["genislik"] - g["kapi"]["genislik"]) / 2.0)
        yeni = max(-sinir, min(sinir, x["kapi_kaciklik"] + kayma))
        if yeni != x["kapi_kaciklik"]:
            y["kapi_kaciklik"] = yeni
            kalan = kayma - (yeni - x["kapi_kaciklik"])
    if kalan and kabinle and "kabin_yana_kaciklik" in serbest:
        y["kabin_yana_kaciklik"] = x["kabin_yana_kaciklik"] + kalan
        kalan = 0.0
    return y if y and not kalan else None


def _ayir(a, b):
    """a'nın ( kapıyla kayan kutu ) b'den yatayda ayrılması için kayması ( + sağa;  tam mm )."""
    if a[0] + a[2] < b[0] + b[2]:
        return -float(math.ceil(a[2] - b[0] - 1e-9))
    return float(math.ceil(b[2] - a[0] - 1e-9))


def _rk_adimi(g, x, a, b):
    """Kapıyla kayan kutuya ( a — kanat cebi, operatör ) çarpan engeli ( b ) RK'yı büyüterek
    onun arkasına alır:  engeller ( raylar, konsollar, ara kiriş, yandaki ağırlık ) RK'yla
    birlikte arkaya kayar — engelin önü kutunun arkasına gelene dek ( engel kutunun önünden
    başlasa da:  ağırlık rayları arası geniş girilmişse ara kiriş cepten önde başlar ), kabin
    ortasının RK_KABIN_ORTASI_PAYI arkasını geçmeden.  Geçiyorsa None."""
    if RK not in x:
        return None
    yeni = float(x[RK] + math.ceil(a[3] - b[1] - 1e-9))
    kb, S = g["kabin"], sabitler.sabitler(g.get("_cizim_sabitleri"))
    hat = g["kabin_ray"]["kapi_arasi"] - x[RK]  # kapı hattı ( kapı_arasi = hat + RK )
    tavan = kb["on_pay"] - hat + (kb["derinlik"] + S["kabin_pano_arka"]) / 2.0 + RK_KABIN_ORTASI_PAYI
    return {RK: yeni} if yeni <= tavan else None


def _kurtarma_adimi(g, x, serbest, tur, veri, rk_acik=False):
    """Bir çakışmayı gideren kaydırma ( alan → yeni değer ) ya da None.  rk_acik:
    ikinci tur — kanat cebi ve operatör çarpmasında önce RK."""
    if tur == "agirlik":
        uzak = {"Sağ": -1.0, "Sol": 1.0}.get(g["agirlik"]["yeri"])  # ağırlıktan uzağa
        fark = getattr(veri, "fark", None)
        if uzak is None or "kabin_yana_kaciklik" not in serbest or not sayi_mi(fark) or fark >= 0:
            return None
        return {"kabin_yana_kaciklik": x["kabin_yana_kaciklik"] + uzak * math.ceil(-fark - 1e-9)}
    if tur == "cep_duvar":
        G, saga, sola = g["kuyu"]["genislik"], 0.0, 0.0
        for c0, c1 in girdi.kanat_cepleri(g, sabitler.sabitler(g.get("_cizim_sabitleri"))):
            saga = max(saga, math.ceil(-c0 - 1e-9)) if c0 < -1e-6 else saga
            sola = max(sola, math.ceil(c1 - G - 1e-9)) if c1 > G + 1e-6 else sola
        if (saga and sola) or not (saga or sola):
            return None  # iki yanda da taşıyor:  kaydırmak çözmez
        return _kapiyi_kaydir(g, x, serbest, saga or -sola, kabinle=True)
    if tur == "cep_engel":
        cep, engel = veri
        a = (cep["x"], cep["y"], cep["x"] + cep["g"], cep["y"] + cep["d"])
        b = (engel["x"], engel["y"], engel["x"] + engel["g"], engel["y"] + engel["d"])
        return (_rk_adimi(g, x, a, b) if rk_acik else None) or _kapiyi_kaydir(
            g, x, serbest, _ayir(a, b), kabinle=engel.get("ad") in _KABINLE_KAYMAYAN
        )
    operator, parca = veri
    return (_rk_adimi(g, x, operator, parca) if rk_acik else None) or _kapiyi_kaydir(
        g, x, serbest, _ayir(operator, parca), kabinle=False
    )


def _aday(B, x, xs_turev):
    """Kurtarmanın denediği girdi:  RK değiştiyse ve askı kaçıklığı ( xs ) çizimden
    geliyorsa o da yeni RK'yla ( _aski_x — cizimden'deki gibi )."""
    A = {**B, **x}
    if xs_turev and A.get(RK) != B.get(RK):
        xs = _aski_x(A)
        A["aski_kaciklik_x"] = 0.0 if xs is None else xs
    return A


def _kurtar(B, g0, serbest, rk_acik, xs_turev):
    """Bir kurtarma turu:  değişen değerler ( RK değiştiyse xs de );  {} varsayılan
    yerleşim temiz;  None çözülemedi."""
    taban = {k: (B[k] if k == RK else 0.0) for k in serbest}
    g, x, gorulen = g0, dict(taban), set()
    for tur in range(KURTARMA_TURU + 1):
        sorunlar = _yerlesim_sorunlari(g) if g is not None else None
        if sorunlar is None:
            return None
        if not sorunlar:
            y = {k: v for k, v in x.items() if v != taban[k]}
            if RK in y and xs_turev:
                y["aski_kaciklik_x"] = _aday(B, x, True)["aski_kaciklik_x"]
            return y
        adim = _kurtarma_adimi(g, x, serbest, *sorunlar[0], rk_acik=rk_acik) if tur < KURTARMA_TURU else None
        if not adim:
            return None
        x = {**x, **adim}
        imza = tuple(x[k] for k in serbest)
        if imza in gorulen:
            return None
        gorulen.add(imza)
        g, _hata = cizim_girdisi(_aday(B, x, xs_turev))
    return None


def _yerlesim_kurtarmasi(B, serbest, xs_turev=False):
    """( boş alanların kurtarılmış değerleri , varsayılan yerleşimin çizim girdisi ) —
    yukarıdaki not.  serbest:  boş bırakılmış KURTARMA_ALANLARI ve RK ( B'de RK geçici
    olarak ofisin değeri );  xs_turev:  askı kaçıklığı çizimden mi.  Değerler yalnız
    değişenler;  {} ise yerleşim değişmez ve ikincisi aynı girdinin çizimidir
    ( cizimden açı ve kasnaklar için yeniden kurmaz )."""
    if not serbest or B.get("kuyu_duzeni") == "Tek kuyu":
        return {}, None
    g0, _hata = cizim_girdisi(B)
    yanal = tuple(k for k in serbest if k != RK)
    y = _kurtar(B, g0, yanal, False, xs_turev) if yanal else None
    if y is None and RK in serbest:
        y = _kurtar(B, g0, serbest, True, xs_turev)
    return y or {}, g0


def cizimden(A):
    """Boş bırakılmış ( None ) hesap girdilerinin çizimden gelen değerleri.
    Sıra:  kaide ve askı kaçıklığı önce ( girdilerden;  makine dairesindeki
    saptırma kasnağının yeri onlarla kurulan çizime bağlı ), sonra yerleşimin
    kaçıklıkları ( kurtarma — çizimi kurmak kaideyi ve askıyı ister;  ikisi yanal
    kaçıklığa bağlı değil ), sarılma açısı ve kasnaklar o yerleşimden en son."""
    d, B = {}, dict(A)
    #  Yerleşimin kaçıklıkları çizim alanıdır:  girilmemişse hesabın girdisinde hiç
    #  yoktur ( boş kutu ) — yoksa da boştur ( RK de:  motor doğrudan çağrılınca )
    bos = [
        k
        for k in CIZIMDEN
        if (k in A and A[k] is None) or (k in KURTARMA_ALANLARI + (RK,) and _deger(A, k) is None)
    ]
    if not bos:
        return d
    #  RK boşsa geçici olarak ofisin değeri:  kaide, askı ve kurtarma onu okur;  kurtarma
    #  değiştirmezse döndürülmez ( hesap eskisi gibi işaretsiz yazar — mukavemet_girdi.tamamla )
    if RK in bos:
        B[RK] = float(alanlar.RK_VARSAYILAN)
    if "kabin_tampon_baba" in bos:
        v = [B.get(k) for k in ("kuyu_dibi", "kabin_tampon_boyu", "kabin_carpma_arasi")]
        if all(sayi_mi(x) for x in v):
            d["kabin_tampon_baba"] = (
                v[0] - v[1] - v[2] - sabitler.sabitler(cizim_sabitleri(B))["sase_alt_derinlik"]
            )
    if "aski_kaciklik_x" in bos:
        #  Çizimden bulunamıyorsa ( arkadaki karşı ağırlık ) hesabın eski
        #  varsayılanı:  askı ray ekseninde ( 0 ).
        xs = _aski_x(B)
        d["aski_kaciklik_x"] = 0.0 if xs is None else xs
    B.update(d)
    gc = None
    serbest = tuple(k for k in KURTARMA_ALANLARI + (RK,) if k in bos)
    if serbest:
        y, gc = _yerlesim_kurtarmasi(B, serbest, "aski_kaciklik_x" in bos)
        if y:
            d.update(y)
            B.update(y)
            gc = None  # kurtarılmış yerleşim:  açı ve kasnaklar ondan
    kasnak = {"saptirma_kasnak_capi", "saptirma_kasnak_min_capi"} & set(bos)
    if (kasnak or "sarilma_acisi" in bos) and gc is None:
        gc, _hata = cizim_girdisi(B)
    if "sarilma_acisi" in bos and not _cift_sarim(B):
        #  Çift sarımı çizim çizmez ( tek geçiş );  açısı girilmeli.
        alfa = sarim_acisi(gc) if gc is not None else None
        if alfa is not None:
            d["sarilma_acisi"] = alfa
        elif gc is not None and halat_sapmali(gc):
            #  OFİS KABULÜ ( 2 Ara — kullanıcı:  "makine dairesiz düzende 180 giriyoruz hep" ):
            #  makine dairesizde iniş eğikse çizimin tek açısı yok ( sarim_acisi );  ofis 180°
            #  girer.  Kaynağı ayrı yazılır ( girilmiş ya da çizimden ölçülmüş sanılmasın ).
            d["sarilma_acisi"] = MRL_SARIM_KABULU
            d[KABUL_ISARETI] = {"sarilma_acisi": MRL_SARIM_KABUL_METNI}
    if kasnak:
        c = _kasnak_caplari(B, _saptirma(gc))
        if c == [] and sayi_mi(B.get("tahrik_kasnak_capi")):
            #  Saptırma kasnağı yok ( 1:1, makine dairesinde saptırmasız ):  D2 ve
            #  Ds hesapta etkisizdir — tahrik kasnağının çapı verilir ( Kp = 1,
            #  D/d denetimi tahrik kasnağınınkiyle aynı ).
            c = [izli.sayi(B["tahrik_kasnak_capi"])]
        if c:
            if "saptirma_kasnak_capi" in bos:
                d["saptirma_kasnak_capi"] = round(sum(c) / len(c), 1)
            #  Ds boşsa D2 girilmiş olsa da çizimden:  hesabın kendi kuralı ( Ds
            #  boşsa D2 ) en küçük kasnağı ortalamayla ölçerdi — 2:1'de 240'lık
            #  kabin kasnaklarının D/d denetimi 294 ile yapılırdı.  Girilen D2
            #  çizimin en küçük kasnağından da küçükse türetilmez:  hesap Ds'yi
            #  D2'ye düşürür ( güvenli yön ), çizim D2'nin uyuşmadığını söyler —
            #  yoksa hesap dokunulmamış Ds'yi "ters girilmiş" diye reddederdi.
            D2 = d.get("saptirma_kasnak_capi", B.get("saptirma_kasnak_capi"))
            if "saptirma_kasnak_min_capi" in bos and not (sayi_mi(D2) and min(c) > D2):
                d["saptirma_kasnak_min_capi"] = min(c)
    return d


#  Makine dairesizde halat sapmalıyken ( sarim_acisi None ) hesabın açısı:  ofis kabulü
MRL_SARIM_KABULU = 180.0
MRL_SARIM_KABUL_METNI = "ofis kabulü:  makine dairesizde halat sapmalı iniş, α = 180°"
#  cizimden'in yanıtında kuralla ( ölçülmeden ) doldurulan alanların kaynağı:  { anahtar : kural }
KABUL_ISARETI = "_kabul"


def halat_sapmali(g):
    """Makine dairesiz ve kuyu üstü kuruldu, ama ağırlık tarafındaki iniş eğik ( HALAT
    SAPMASI ):  çizimin tek açısı yok ( sarim_acisi None ).  Kurulamayan geometride False."""
    try:
        if g["makine"]["yeri"] != "Kuyu üstü":
            return False
        Y = kuyu_ustu.yerlesim(g)
        return "sapma" in Y and abs(Y["sapma"][0]) > 0.5
    except sorun.BILINEN:
        log.debug("halat sapması okunamadı ( çizim zaten reddetti )", exc_info=True)
        return False


def sarim_acisi(g):
    """Çizimdeki halatın tahrik kasnağını sardığı açı ( ° ) — yalnız çizim onu
    TEK BİR SAYI olarak biliyorsa:
      · iki iniş düşey:  180°
      · makine dairesinde saptırma kasnağı halatın yönünü sabitler:  tahrik
        kasnağı ile saptırma kasnağının ortak teğetlerinden
    Makine dairesizde ağırlık tarafındaki iniş kasnağın düzleminde eğikse
    ( HALAT SAPMASI ) açı ağırlığın konumuyla değişir ( ağırlık tepedeyken
    halat kısa, sapma birkaç derece ):  None — hesabın tek açısı buradan
    seçilemez ( çekiş ve kayma denetimleri açıya ters yönde bağlıdır ).
    Çizim kurulamıyorsa da None."""
    try:
        if g["makine"]["yeri"] == "Kuyu üstü":
            Y = kuyu_ustu.yerlesim(g)
            #  Kurma ile denetim ayrı:  kuyu üstündeki bir çakışma açıyı
            #  değiştirmez;  yalnız geometri kurulamadıysa açı yok.
            if "sapma" not in Y:
                return None
            return 180.0 if abs(Y["sapma"][0]) <= 0.5 else None

        Y = makine_dairesi.yerlesim(g)
        if "saptirma" not in Y or Y.get("halat_kurulamadi"):
            return None
        sp = Y.get("saptirma")
        if not sp:
            return 180.0
        return round(sp["sarim"], 1) if "sarim" in sp else None
    except sorun.BILINEN:
        log.debug("yedek değer kullanılıyor ( çizim zaten reddetti )", exc_info=True)
        return None


#  Saptırma uyuşmazlığında işaretlenen:  çizilen kasnaklar ( sorun.Sorun )
_KASNAKLAR = ("saptirma_kasnagi", "kabin_kasnak", "kabin_kasnagi", "agirlik_kasnagi", "agirlik_kasnak")


def _uyusmazliklar(g, A):
    """[ ( ileti , düzeltme ) ] — hesabın girdisi ile çizimin geometrisinin
    ayrı söylediği büyüklükler.  Düzeltme { girdi : çizimdeki değer } ( ya
    da çizilemeyen bir durumda None ):  ölçüden değiştirmede bağlı büyüklükler
    birlikte güncellenir ( kuyu genişliği değişince L = DBGW … ).  İleti ile
    düzeltme aynı yerde kurulur:  biri değişip öteki eskimesin."""
    liste = []
    #  HALAT SARILMA AÇISI:  tahrik kasnağı ile karşı ağırlığa inen halatın
    #  geometrisinden çıkar;  hesabın tahrik ( kayma ) kontrolüne girer.  Boşsa
    #  çizimden gelir ( cizimden );  girilmişse çizimle aynı olmalı.
    #  ÇİFT SARIM:  çizim halatı kasnağın üzerinden bir kez geçirir;  paftadaki
    #  sarım açısı hesabınkiyle çelişirdi.  Kuyunun geometrisi ( bölüm 11 ) sarım
    #  sayısından bağımsızdır — yalnız çizim durur.
    alfa, sarim = A.get("sarilma_acisi"), sarim_acisi(g)
    if _cift_sarim(A):
        liste.append(
            (
                sorun.Sorun(
                    "Çift sarımlı kanal:  çizim halatı tahrik kasnağının üzerinden bir kez "
                    "geçirir — çift sarım ( ikinci kasnak, iki geçiş ) henüz çizilemiyor.",
                    ("tahrik_kasnagi",),
                    "kasnak_duzeni",
                ),
                None,
            )
        )
        sarim = None
    if sarim is not None and sayi_mi(alfa) and abs(alfa - sarim) >= 0.5:
        liste.append(
            (
                sorun.Sorun(
                    f"Halat sarılma açısı:  çizimdeki halat geometrisi α = {sayi_metni(sarim)}° veriyor, "
                    f"hesapta {sayi_metni(alfa)}° — α'yı boş bırakın ( çizimden gelir ).",
                    ("tahrik_kasnagi",),
                    "kasnak_duzeni",
                ),
                {"sarilma_acisi": round(sarim, 1)},
            )
        )
    #  SAPTIRMA KASNAKLARI:  hesabın D2'si çizilen kasnakların ortalaması,
    #  Ds'si en küçüğü ( TS EN 81-50 m.5.12:  Dp ortalama çap ).
    cap = kasnaklar(g)
    if cap:
        ort, en_kucuk = sum(cap) / len(cap), min(cap)
        D2, Ds = A.get("saptirma_kasnak_capi"), A.get("saptirma_kasnak_min_capi")
        Ds = Ds if sayi_mi(Ds) else D2
        yazi = " · ".join(sayi_metni(c) for c in cap)
        if sayi_mi(D2) and abs(D2 - ort) >= 1.0:
            liste.append(
                (
                    sorun.Sorun(
                        f"Saptırma kasnakları:  çizimdeki kasnaklar ( {yazi} ) ortalaması "
                        f"{sayi_metni(ort)} mm, hesaptaki D2 {sayi_metni(D2)} — D2'yi boş bırakın ( çizimden gelir ) "
                        "ya da kasnak çaplarını düzeltin.",
                        _KASNAKLAR,
                    ),
                    {"saptirma_kasnak_capi": round(ort, 1)},
                )
            )
        if sayi_mi(Ds) and abs(Ds - en_kucuk) >= 0.5:
            liste.append(
                (
                    sorun.Sorun(
                        f"Saptırma kasnakları:  çizimdeki en küçük kasnak {sayi_metni(en_kucuk)} mm, hesaptaki "
                        f"Ds {sayi_metni(Ds)} — Ds'yi boş bırakın ( çizimden gelir ).",
                        _KASNAKLAR,
                    ),
                    {"saptirma_kasnak_min_capi": en_kucuk},
                )
            )
    #  MAKİNE KİRİŞİ BİNA YAPISINA:  yandaki ağırlıkta da duvardan duvara
    #  kirişler çizilir ( 14 Eki — LiftDesigner 1250 KG;  karar 3'te çizilmiyordu,
    #  çizim duruyordu ).  Yan yatak boyu girdi değildir:  raylara oturan kirişte
    #  DBGW, duvardan duvara kirişte kuyunun genişliği / derinliği, kaidede
    #  kaidenin açıklığı.
    arka = g["agirlik"]["yeri"] == "Arka"
    #  ARKADAKİ AĞIRLIKTA makine dairesizde makine duvardan duvara iki kirişe
    #  oturur ( kullanıcı kararı — 12495-18 ):  yük bina yapısına gider.
    if g["makine"]["yeri"] == "Kuyu üstü" and arka and A.get("makine_raya_biniyor") == "Kılavuz raylara":
        liste.append(
            (
                sorun.Sorun(
                    "Karşı ağırlık arkadayken makine dairesizde makine duvardan duvara iki kirişe "
                    "oturur ( kuyu derinliğince ) — yük bina yapısına gider:  'Makine yükünün "
                    "yolu' için 'Bina yapısına' seçin.",
                    ("makine_sasesi",),
                    "kuyu_ustu",
                ),
                {"makine_raya_biniyor": "Bina yapısına"},
            )
        )
    #  Arkadaki ağırlıkla 2:1:  kabin kasnaklarının aralığı çapraz geometriden

    if (
        arka_aski.arkada_iki_bir(g)
        and sayi_mi(A.get("kabin_kasnak_arasi"))
        and abs(A["kabin_kasnak_arasi"] - g["aski"]["kasnak_arasi"]) >= 1.0
    ):
        liste.append(
            (
                sorun.Sorun(
                    f"Arkadaki ağırlıkla 2:1:  kabin kasnaklarının aralığı çapraz düzlemden "
                    f"{sayi_metni(g['aski']['kasnak_arasi'])} mm ( askı kabin merkezinde ), girilen "
                    f"{sayi_metni(A['kabin_kasnak_arasi'])} — kutuyu boş bırakın.",
                    ("kabin_kasnak", "kabin_kasnak_capraz"),
                    "kuyu_plani",
                ),
                {"kabin_kasnak_arasi": g["aski"]["kasnak_arasi"]},
            )
        )
    return liste


def tutarlilik(g, A):
    """Hesabın girdisi ile çizimin geometrisi aynı şeyi söylüyor mu?  Aynı
    fiziksel büyüklük iki yerde modelleniyorsa ikisi eşit olmalıdır;
    uyuşmazlık metin listesi olarak döner ( doğru değeriyle ).  g geçerli
    olmalı ( çizimlerin doğrulamasından geçmiş )."""
    return [m for m, _d in _uyusmazliklar(g, A)]


def tutarlilik_duzeltmeleri(g, A):
    """Uyuşmazlıkları gideren girdi değerleri ( { girdi : değer } )."""
    d = {}
    for _m, duz in _uyusmazliklar(g, A):
        d.update(duz or {})
    return d
