# -*- coding: utf-8 -*-
"""
AVAN ÇİZİMİ — avan kartından seçiciye, seçiciden çizim girdisine  ( 12 Kas 2026 )

İki yerden kullanılır ve ikisi aynı asansörü çizer:

    ekran   /api/avan/cizimler      ( uclar/avan_cizim_uclari.py )
    paket   /api/indir/proje-dwg    ( uclar/avan_uclari.py — "Projeyi indir" )

Asansörün MİMARİSİ avan kartındadır ( kuyu genişliği / derinliği, kotlar ),
makine dairesi ortak panelde;  yük Tablo-7'den ( ya da Q elle ), hız trafikten.
Seçici ( uclar/avan_secici.py ) bu kuyuya doğrulanmış asansörü bulur.
"""

import copy

from cizim import asamalar, avan_kipi, hesap_isareti, istek_onbellegi, katlar, kopru
from motor.avan import avan_hesabi, tablolar
from motor.ortak.adimlar import evet_mi
from motor.uygulama import uygulama_hesabi
from tasarim import alanlar
from temel import sayi_metni, sayi_mi
from uclar import avan_secici, cizim_uclari, uygulama_istegi
from uclar.uc_ortak import _sayi

#  Avan kartındaki mimari alanlar ( kotlar metindir — uygulamanın kot kutuları gibi okunur )
KART = ("kuyu_genisligi", "kuyu_derinligi", *avan_secici.KOTLAR, *avan_secici.ADLAR, "tavan_dosemesi")
#  Çizim İSTENDİ sayılan alanlar:  kuyu genişliği avan hesabının da girdisidir, tek başına
#  çizim isteği değildir ( eski projelerde de doludur ).  Durak kotları da değildir ( 16 Kas ):
#  kot tablosu binanındır, bütün kartlarda aynı durur — kuyusu hiç girilmemiş asansör
#  "çizimi istendi, çizilemedi" sayılmaz.  İstek KUYUNUN ölçüleridir.
ISTEK = ("kuyu_derinligi", *(k for k in avan_secici.KOTLAR if k != alanlar.DURAK_KOTLARI))


#  AVANIN BEYANI ( 12 Kas ):  avan motor hesabının askı oranı ve makine tipi çizimde aynen
#  durur — hesap sayfası "1:1 dişli" derken pafta "2:1 dişlisiz" çizmez.  Seçicinin
#  girdisi ( uygulamanın alanı ) → kartın alanı ve ekrandaki adı
BEYAN = {
    "aski_orani": ("i_palanga", "Askı oranı"),
    "makine_tipi": ("makine_tipi", "Makine tipi"),
    #  Kapı trafik hesabındadır ( kullanıcı kararı 14 Kas ):  öneri trafiğin sütununa yazılır
    "kapi_genisligi": ("kapi_genisligi", "Kapı genişliği"),
    "kat_kapisi_tipi": ("kapi_tipi", "Kapı tipi"),
}
TRAFIKTE = ("kapi_genisligi", "kat_kapisi_tipi")
#  Trafik hesabının kapı tipi ( MMO/697 Tablo-4 ) → kat kapısının ailesi ( avan_secici.kapi_ailesi ).
#  Trafik yalnız aileyi seçer;  kanat sayısı ve açılış yönü hazır asansörden / seçiciden.
KAPI_AILESI = {
    "Teleskopik Otomatik": "Teleskopik",
    "Merkezden Açılan Oto.": "Otomatik Merkezi",
    "Kabin İçi Oto. Kat K.Ç.": "Manuel",
}


def _kapi_beyani(a, taslak):
    """Trafik hesabının kapısı ( kartta kapi_genisligi / kapi_tipi — ekran trafikten koyar ) →
    seçicinin beyanı.  Tip hazır asansörünkiyle aynı ailedense hazır asansörün tipi aynen
    ( yönü ve kanat sayısıyla );  değilse o ailenin tipi, hazır asansörün açılış yönüyle."""
    b = {}
    if sayi_mi(a.get("kapi_genisligi")) and a["kapi_genisligi"] > 0:
        b["kapi_genisligi"] = a["kapi_genisligi"]
    aile = KAPI_AILESI.get(a.get("kapi_tipi"))
    if aile and taslak:
        tip = taslak["asansor"].get("kat_kapisi_tipi") or alanlar.ALAN["kat_kapisi_tipi"].varsayilan
        if avan_secici.kapi_ailesi(tip) != aile:
            yon = "Sağ" if tip.endswith("Sağ") else "Sol"
            tip = aile if aile == "Otomatik Merkezi" else f"{aile} {yon}"
        #  Aynı ailede kapı araması ( avan_secici.KAPI_ARAMASI — ekranın düğmesi ) bir tip bulduysa
        #  kartın elle ayarında durur:  aile trafikle aynı kaldıkça o tip ( aile değişince yok sayılır )
        secilen = kart_ayarlari(a).get(KAPI_AYARI)
        if secilen in avan_secici.aile_kapilari(tip):
            tip = secilen
        b["kat_kapisi_tipi"] = tip
    return b


#  Kartın elle ayarında ( cizim_ayarlari ) aynı ailede aranıp bulunan kat kapısı tipi ( 8 Ara )
KAPI_AYARI = "kat_kapisi_tipi"


#  KABİN ( 24 Kas — kullanıcı:  "Evet, kullanılsın" ):  çizimin kabini KARTINKİDİR — standarda
#  uyuyorsa ( avan_secici.kabin_nedenleri:  TS EN 81-20 Çizelge 6'nın alanı, Çizelge 8'le trafiğin
#  kişisi );  kartta boş olan hazır asansörünkini alır.  Seçici kabini değiştirmez ( büyütmez,
#  küçültmez — 12 Kas ).  Uymayan kabinle çizim çıkmaz ( seçici aramaz ):  sebebi ve karta yazılacak
#  hazır asansör kabini döner ( "beyan", beyan_turu "kabin" ) — hesap sayfası ile pafta aynı kabini
#  gösterir.  13 Kas – 24 Kas:  çizimin kabini hep hazır asansörünkiydi, kartınki farklıysa çizim
#  çıkmıyordu ( 800 kg'da 1300 × 1400 yazan kart 1350 × 1400'e getiriliyordu ).
#  Kartın alanı → ( seçicinin / uygulamanın alanı , ekrandaki adı ).  Boy a = derinlik, genişlik b = genişlik.
KABIN = {
    "kabin_boyu": ("kabin_derinligi", "Kabin boyu a"),
    "kabin_genisligi": ("kabin_genisligi", "Kabin genişliği b"),
}


def _yuk(a):
    """Kartın beyan yükü ( kg ):  Q elle, yoksa kapasiteden ( MMO/697 Tablo-7 )."""
    return a.get("Q_elle") if sayi_mi(a.get("Q_elle")) else tablolar.tablo7_yuk(a.get("kapasite"))


def _kabin_girdisi(a, ortak):
    """( hazır asansör , seçicinin kabin girdisi ) ya da ( None , None ):  bu yük / düzen için hazır
    asansör yok."""
    yuk = _yuk(a)
    t = sayi_mi(yuk) and avan_secici.paketler().get((int(yuk), evet_mi(ortak.get("mk_yok"))))
    if not t:
        return None, None
    m = {"beyan_yuku": yuk, "kisi": a.get("kapasite"), **{p: a.get(k) for k, (p, _ad) in KABIN.items()}}
    return t, m


def cizimin_kabini(a, ortak):
    """Bu asansörün çiziminin kabini ( mm ) — { kabin_boyu , kabin_genisligi }:  kartınki ( boş olan
    hazır asansörünki );  kartınki standarda uymuyorsa hazır asansörünki ( kart ona getirilince
    çizim çıkar ) — ya da None:  bu yük / düzen için hazır asansör yok."""
    t, m = _kabin_girdisi(a, ortak)
    if t is None:
        return None
    k = avan_secici.kabin(t, {} if avan_secici.kabin_nedenleri(t, m) else m)
    return {kart: k[p] for kart, (p, _ad) in KABIN.items()}


def kabin_uymuyor(a, ortak):
    """Kartın kabini standarda uymuyor mu ( çizimi çıkmaz, seçici aramaz — avan_secici.kabin_nedenleri )."""
    t, m = _kabin_girdisi(a, ortak)
    return bool(t and avan_secici.kabin_nedenleri(t, m))


def avan_ozeti(g, i):
    """i. asansörün avan hesabının özeti ( motor.avan.avan_hesabi — seçilen motor gücü
    Nsç … ) ya da None:  avan hesabı reddedildi / asansör hesaplanamadı."""
    s = avan_hesabi.hesapla(g)
    return next((x for x in (s.get("ozet") or {}).get("asansorler") or [] if x.get("no") == i + 1), None)


#  Kuyu tabanının kuvvetleri:  çizimin adı ( cizim/kuyu_dibi.KUVVETLER ) ← avan hesabının özeti
AVAN_KUVVETLERI = {"FKR": "PR", "FAR": "PK", "Fkt": "P1", "Fat": "P2"}


def avan_kuvvetleri(ozet):
    """Avan hesabının kuyu tabanı kuvvetleri ( N ), çizimin adlarıyla — biri yoksa None ( paftada
    yalnız adlar yazar ).  Avan paftası bunları yazar, seçicinin hazır asansörününkini değil:
    hesap belgesindeki sayıyla aynı ( 17 Kas — eskiden pafta uygulama hesabından yazıyordu;
    makine dairesizde ağırlık rayında belge 3,6 kN, pafta 24 kN diyordu )."""
    d = {ad: (ozet or {}).get(k) for ad, k in AVAN_KUVVETLERI.items()}
    return d if all(sayi_mi(v) and v > 0 for v in d.values()) else None


def _beyan(a, sabitler):
    """Kartın beyanı, avan motor hesabının okuduğu gibi:  askı oranı kartta boşsa ofis
    standardı ( avan_hesabi.sabitler ), makine tipi kartta seçilmişse.  Avan hesabı
    tamamlanmamış olsa da aynıdır ( çizim hesap bitince değişmez ).  Uygulamanın seçeneği
    olmayan değer ( 4:1 askı ) beyan edilmez — seçici paketinkini kullanır."""
    i = a.get("i_palanga")
    if not sayi_mi(i):
        i = avan_hesabi.sabitler(sabitler).get("i_palanga")
    tip = a.get("makine_tipi")
    b = {}
    if i in tablolar.ASKI_ORANLARI.values():
        b["aski_orani"] = int(i)
    if tip in tablolar.MAKINE_TIPLERI:
        b["makine_tipi"] = tip
    return b


def _yazi(anahtar, deger):
    if anahtar == "kapi_genisligi":
        return f"{deger} mm"
    return tablolar.aski_orani_metni(int(deger)) if anahtar == "aski_orani" else deger


def mimari(a, ortak, sabitler=None):
    """Avan asansörü ( okunmuş kart ) + ortak panel ( + ofis standardı ) → seçicinin girdisi."""
    yuk = _yuk(a)
    m = {"beyan_yuku": yuk, "beyan_hizi": a.get("V"), "mk_yok": evet_mi(ortak.get("mk_yok"))}
    m.update({k: a.get(k) for k in KART})
    #  Kartın kabini ( boşsa seçici hazır asansörünkini alır ) ve trafiğin kişisi ( kabin taşımalı )
    m.update({p: a.get(k) for k, (p, _ad) in KABIN.items()})
    m["kisi"] = a.get("kapasite")
    #  Kartın boş kabin kütlesi ( "Gk elle" ):  avan hesabıyla çizim aynı kabinle ( 1 Ara )
    if _sayi(a.get("Gk_elle")) is not None:
        m["kabin_agirligi"] = _sayi(a.get("Gk_elle"))
    if not m["mk_yok"]:
        m.update({k: ortak.get(k) for k in avan_secici.MIMARI_GENEL})
    m.update(_beyan(a, sabitler))
    m["ayar"] = kart_ayarlari(a)
    m.update(_kapi_beyani(a, sayi_mi(yuk) and avan_secici.paketler().get((int(yuk), m["mk_yok"]))))
    return m


#  Kartta çizimin elle ayarlanan ölçüleri ( ekran yazar — "girdi=değer;girdi=değer" ):  çizimde
#  tıklanan ölçünün kaynağı olan uygulama girdileri ( avan_secici.ayarlar )
AYAR_ALANI = "cizim_ayarlari"


def kart_ayarlari(a):
    """Kartın elle ayarlanan ölçüleri → { uygulamanın girdisi:  değer metni }."""
    d = {}
    for parca in str(a.get(AYAR_ALANI) or "").split(";"):
        k, _es, v = parca.partition("=")
        if k.strip() and v.strip():
            d[k.strip()] = v.strip()
    return d


def doseme_kurali(a):
    """Kartın tavan döşemesi boşken çizimin kullandığı kalınlık ( mm ):  kuyu duvarı kalınlığı
    ( kopru.tavan_dosemesi ) — çizimde elle ayarlandıysa o ( kartın cizim_ayarlari'sı, seçicinin
    kabul ettiği gibi:  avan_secici.ayarlar ).  16 Kas:  kot tablosu ayarı görmüyordu — duvar
    250'ye ayarlı kartta tablo döşemeyi 150 ( döşemenin üstü +11,20 ), çizim 250 ( tabliye
    +11,30 ) alıyordu;  makine dairesi zemini tabloya göre girilince planda "TABLİYE +100" çıktı.
    Okunamayan ayar ( elle düzenlenmiş dosya ) kuraldandır — seçici onu uygulamanın kapısında zaten
    reddeder;  18 Kas:  float() hatası avan hesabının tamamını durduruyordu."""
    duvar = _sayi(avan_secici.ayarlar({"ayar": kart_ayarlari(a)}).get("kuyu_duvar_kalinligi"))
    A = {"kuyu_duvar_kalinligi": float(duvar)} if duvar is not None else {}
    return kopru.tavan_dosemesi(A)


def kot_bilgisi(g):
    """Kot tablosunun sunucudan beklediği ( ekran hesaplamaz ) — asansör sırasıyla, kartı
    olmayan için None:  hesabın kotlardan türettikleri ( avan_hesabi.kot_turetilenleri —
    Hk, seyir, durak, kuyu_dibi, ust_bosluk;  m ), "hata" ( kullanılamayan kot ), "adlar"
    ( katlar.ad_tablosu — kuraldan kat adları, giriş katı ) ve "doseme" ( tavan döşemesinin
    çizimdeki kalınlığı, mm — kartta girilmişse o, boşsa kuraldan:  "doseme_kural" )."""
    liste = []
    for a in g["asansorler"]:
        if a is None:
            liste.append(None)
            continue
        kural = doseme_kurali(a)
        t, hata = avan_hesabi.kot_turetilenleri(a)
        #  Kartta girilmişse o ( aralığını uygulamanın kapısı denetler — seçici söyler )
        d = a.get("tavan_dosemesi")
        doseme = d if sayi_mi(d) and d > 0 else kural
        liste.append(
            {
                **(t or {}),
                "hata": hata,
                "adlar": katlar.ad_tablosu(a),
                "doseme": doseme,
                "doseme_kural": kural,
                #  Çizimin kabini ( kartınki;  boş olan ya da standarda uymayan kartta hazır
                #  asansörünki ) — kartın kabin kutularına ( ekranın "Çizimin kabini" düğmesi )
                "kabin": cizimin_kabini(a, g["ortak"]),
            }
        )
    return liste


def ayar_adlari(a):
    """Kartın elle ayarları ( seçicinin kabul ettikleri — avan_secici.ayarlar ), ekrandaki adlarıyla:
    [ { anahtar , etiket , deger , birim } ]."""
    liste = [
        {"anahtar": k, "etiket": alanlar.ALAN[k].etiket, "deger": v, "birim": alanlar.ALAN[k].birim or ""}
        for k, v in avan_secici.ayarlar({"ayar": kart_ayarlari(a)}).items()
    ]
    #  Aynı ailede aranıp bulunan kapı tipi ( _kapi_beyani ) de soldaki listede — kaldırılabilir
    kapi = kart_ayarlari(a).get(KAPI_AYARI)
    if kapi:
        liste.append(
            {"anahtar": KAPI_AYARI, "etiket": alanlar.ALAN[KAPI_AYARI].etiket, "deger": kapi, "birim": ""}
        )
    return liste


def secim(g, i, kapi_aramasi=False):
    """Okunmuş avan girdisinin ( avan_uclari.avan_girdisi ) i. asansörü için seçicinin
    sonucu ( avan_secici.sec ) ya da { durum:  "hata" , hata } — asansör yoksa.  kapi_aramasi:
    ölçü isteniyorsa kartın kapı ailesindeki öbür tipler de denenir ( ekranın düğmesi —
    avan_secici.KAPI_ARAMASI )."""
    asansorler = g["asansorler"]
    if not 0 <= i < len(asansorler) or asansorler[i] is None:
        return {
            "durum": "hata",
            "hata": "Avan hesabında bu asansör yok — kapasite ve hız trafik hesabından gelir.",
        }
    #  Elle ayarlanan ölçüler, ekrandaki adlarıyla ( soldaki liste — kaldırılabilir ).  17 Kas:  çizim
    #  çıkmasa da ( standarda uymayan kabin ) gönderilir — ekranda ad yerine "kuyu_duvar_kalinligi" yazıyordu
    ayar_listesi = ayar_adlari(asansorler[i])
    m = mimari(asansorler[i], g["ortak"], g.get("sabitler"))
    if kapi_aramasi:
        m[avan_secici.KAPI_ARAMASI] = True
    r = avan_secici.sec(m)
    r["ayarlar"] = ayar_listesi
    #  Standarda uymayan kabin ( seçici aramadı ):  kartın alanları, kartın sırasıyla ( boy a, genişlik b )
    if r.get("beyan_turu") == "kabin":
        kartta = {p: (k, ad) for k, (p, ad) in KABIN.items()}
        for b in r["beyan"]:
            kart, ad = kartta[b["anahtar"]]
            b.update(kart=kart, etiket=ad, eski_yazi=f"{b['eski']} mm", yeni_yazi=f"{b['yeni']} mm")
        r["beyan"].sort(key=lambda b: list(KABIN).index(b["kart"]))
        return r
    ozet = avan_ozeti(g, i)
    #  Avanın kendi motor gücü ( Nsç ):  paftanın bilgi tablosuna ( cizim/avan_kipi.py );  kuyu
    #  tabanının kuvvetleri de avanın hesabından ( 17 Kas — hesap belgesiyle aynı sayı ).  Kişi
    #  kartın kapasitesi ( trafikten — hesap belgesi ve kapak da onu yazar;  18 Kas:  pafta hazır
    #  asansörün kabininden TS EN 81-20 ile 1600 kg'da 21 kişi diyordu, belge 20 )
    r["avan"] = {
        "motor_gucu": (ozet or {}).get("Nsc"),
        "kuvvetler": avan_kuvvetleri(ozet),
        "kisi": asansorler[i].get("kapasite"),
    }
    #  Beyan çelişkisi kartın diliyle:  kartın alanı, ekrandaki adı, "2:1" yazımı
    for b in r.get("beyan") or []:
        kart, ad = BEYAN[b["anahtar"]]
        b.update(
            kart=kart,
            etiket=ad,
            eski_yazi=_yazi(b["anahtar"], b["eski"]),
            yeni_yazi=_yazi(b["anahtar"], b["yeni"]),
        )
        #  Kapı trafik hesabının girdisidir:  öneri trafiğin diliyle ( tip adı ), trafiğe yazılır
        if b["anahtar"] in TRAFIKTE:
            b["yer"] = "trafik"
            if b["anahtar"] == "kat_kapisi_tipi":
                aile = avan_secici.kapi_ailesi(b["yeni"])
                b["yeni"] = b["yeni_yazi"] = next(t for t, x in KAPI_AILESI.items() if x == aile)
                b["eski_yazi"] = asansorler[i].get("kapi_tipi") or b["eski"]
    if any(b.get("yer") == "trafik" for b in r.get("beyan") or []):
        r["beyan_turu"] = "kapi"
    #  Kartın değeri kalırsa istenecek ölçüler ( avan_secici._sec_kapisiz — K7 ):  koşul kartın diliyle
    for x in r.get("secenek") or []:
        if x.get("kosul"):
            x["kosul_yazi"] = ",  ".join(f"{BEYAN[k][1]} {_yazi(k, v)}" for k, v in x["kosul"])
    return r


def _sayi_yazi(x):
    """Ölçü, okunduğu gibi:  2030.0 → "2030", 2030.5 → "2030,5" ( temel.sayi_metni );  kot metni aynen."""
    return x if isinstance(x, str) else sayi_metni(x)


def neden_yazisi(n):
    """Seçicinin bir sebebi, ekrandaki diliyle:  geçmeyen avan bölümü "bölüm:<kimlik>" → "<adı>:
    hesabı uygun değil" ( 4 Ara:  sığmazın sebebi gerçek engel — yalnız bir bölüm olabilir,
    paketin notu kimliği yazardı );  öbürleri aynen."""
    if n.startswith("bölüm:"):
        return f"{hesap_isareti.KISA_AD.get(n[6:], n[6:])}:  hesabı uygun değil"
    return n


def cizimsiz_sebebi(r):
    """Çizimi çıkmayan asansörün sebebi, tek satır ( paketteki nota — 14 Kas:  not hangi
    asansörün neden çizilmediğini söylemiyordu ).  r:  secim( g , i ) sonucu."""
    durum = r["durum"]
    if durum == "eksik":
        adlar = [alanlar.ALAN[k].etiket if k in alanlar.ALAN else k for k in r.get("eksik") or []]
        return "mimari ölçü eksik:  " + ", ".join(adlar)
    if durum == "gereken":
        return "mimardan istenecek:  " + ";  ".join(
            f"{g['etiket']} {_sayi_yazi(g['eski']) if g.get('eski') not in (None, '') else '—'} → {_sayi_yazi(g['yeni'])}"
            for g in r["gereken"]
        )
    if durum == "beyan":
        yer = "trafik hesabında" if r.get("beyan_turu") == "kapi" else "avan kartında"
        secilecek = f"{yer} seçilecek:  " + ";  ".join(
            f"{b['etiket']} {b.get('eski_yazi', b['eski'])} → {b.get('yeni_yazi', b['yeni'])}"
            for b in r["beyan"]
        )
        if r.get("beyan_turu") == "kabin":
            return f"kartın kabini standarda uymuyor ( {' '.join(r.get('nedenler') or [])} );  {secilecek}"
        return secilecek
    if durum == "sigmaz":
        return "bu kuyuya asansör sığmıyor:  " + neden_yazisi(
            str((r.get("nedenler") or ["sebep bulunamadı"])[0])
        )
    if durum == "paket_yok":
        if r.get("hiz"):
            return "bu hızda avan çizimi çıkmaz ( uygulama projesinin hız listesinde yok )"
        return "bu kapasite için hazır asansör yok"
    if durum == "uygun":
        return "çizim kurulamadı"
    return str(r.get("hata") or "çizim kurulamadı")


def aranacaklar(g):
    """Paketin ŞİMDİ arama yapacağı asansörler ( sıra, 0'dan ):  çizimi istenen ve seçicinin sonucu
    sunucuda hazır olmayanlar ( avan_secici.aranacak_mi — arama yapmaz;  kabini standarda uymayan
    kart aranmaz ).  Ekran paketten önce sorar:  sayfa yenilenince ekranın kendi bildiği sonuçlar
    gider, sunucunun ( işçiler arası ) önbelleğindekiler kalır ( 17 Kas )."""
    return [
        i
        for i, a in enumerate(g["asansorler"])
        if a is not None and istendi(a) and avan_secici.aranacak_mi(mimari(a, g["ortak"], g.get("sabitler")))
    ]


def istendi(a):
    """Bu kartta çizim için bir şey girilmiş mi ( ISTEK )."""
    return any(a.get(k) not in (None, "") for k in ISTEK)


def paket_cizimleri(g, proje_adi, adlar):
    """Paketin çizimleri:  ( [ çizim girdisi — avan kipinde ] , [ çizimi olmayan
    asansörler:  ( ad , sebep ) ] ).  adlar:  asansörlerin paftadaki adları ( sırayla ).

    Yalnız çizimi İSTENEN asansörler ( mimarisi girilmiş kartlar ):  hiçbir kartta
    mimari yoksa paket bugünkü gibidir ( çizimsiz, notsuz ).  İstenip de çizilemeyen
    asansör ( eksik mimari, mimardan istenecek ölçü, sığmayan kuyu ) pakete çizimsiz
    girer ve adı döner — çağıran kullanıcıya SÖYLER."""
    gler, eksik = [], []
    #  Ekran ( akışlı paket — avan_uclari ) her asansörün aramasını adıyla görür:  önbellekte hazır
    #  olan "çizimi hazır", aranan seçicinin kendi aşamalarıyla ( "B · Kuyuya yerleşim deneniyor" )
    aranacak = set(aranacaklar(g))
    for i, a in enumerate(g["asansorler"]):
        if a is None or not istendi(a):
            continue
        ad = str(a.get("tanim") or "").strip() or f"{i + 1}. asansör"
        with asamalar.onekle(f"{ad} · "):
            if i not in aranacak and not kabin_uymuyor(a, g["ortak"]):
                asamalar.asama("hazir")
            r = secim(g, i)
        cg = None
        if r["durum"] == "uygun":
            v = copy.deepcopy(r["istek"])
            v["asansorler"][0]["asansor_adi"] = adlar[i]
            #  Avan kipi ( cizim/avan_kipi.py ):  ürün yazıları ve hesap işareti yok
            with avan_kipi.etkin(r["avan"]), istek_onbellegi.etkin():
                A, o = uygulama_istegi.asansor_girdileri(copy.deepcopy(v))
                s = uygulama_hesabi.hesapla_coklu(A, o)
                ((cg, hata),) = cizim_uclari.girdiler(v, A, o, s, proje_adi)
            if hata:
                cg = None
            elif sum(1 for x in g["asansorler"] if x is not None) > 1:
                #  Öbür asansörler çizilemese de paftada bu asansörün adı yazar ( cizim/pafta.bloklar )
                cg["proje"]["cok_asansorlu"] = True
        if cg is None:
            eksik.append((adlar[i], cizimsiz_sebebi(r)))
        else:
            gler.append(cg)
    return gler, eksik
