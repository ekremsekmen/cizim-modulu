# -*- coding: utf-8 -*-
"""
AVAN SEÇİCİSİ — mimarın kuyusuna doğrulanmış asansör  ( 12 Kas 2026 )

Avan projesinde elde yalnız MİMARİ vardır:  kuyunun genişliği ve derinliği,
kotlar, makine dairesi var mı.  Kapasite ve hız trafik hesabından gelir.
Uygulama projesinin çizimi ise ürünü de ister ( motor, halat, ray, kaçıklıklar ).
Seçici aradaki boşluğu doldurur:  taslak projelerden ( on-yuz/src/lib/
taslaklar.json — her biri hesabı ve çizimi temiz, testler/test_taslaklar ) aynı
yükün paketini alır, mimarın kuyusuna UYARLAR, her adayı uygulamanın hesabı ve
çizimiyle sınar.

SÖZLEŞME ( kullanıcı, 12 Kas ):
  · Kabin trafik hesabının kapasitesinde kalır:  seçici kabini değiştirmez, kuyu
    büyükse fazlası boşluktur.  Kabin avan kartınınkidir ( 24 Kas — KABIN ):  standarda
    uyuyorsa paketinkinin yerine geçer, kartta boşsa paketinki;  uymuyorsa aranmaz
    ( "beyan" — kartta paketin kabini, kabin_nedenleri ).
  · Dönen asansör DOĞRULANMIŞTIR:  çizim sorunsuz, hesabın MİMARİYİ ilgilendiren
    bölümleri ( AVAN_BOLUMLERI — sığınma alanları, kabin alanı, tamponlar ) uygun.
    Mimarın kuyusuna sığan yoksa asansör dönmez;  mimardan istenecek ölçüler
    döner ( "gereken" ) — yanlış çizim hiç kurulmaz.
  · ÜRÜN bölümleri ( tahrik, motor, halat, ray, makine taşıyıcısı, elektrik ) avan
    projesinin işi değildir ( kullanıcı, 12 Kas:  "tahrikle alakalı bir işimiz yok
    ki, avan projesi bu" ) — avanın kendi motor / kuvvet / elektrik hesabı vardır.
    Seçici onları da geçirmeye çalışır ( en küçük motor, en hafif ray );
    geçiremediği asansörü engellemez, "acik_bolumler"de söylenir.
  · Avanın BEYANI ( kartın askı oranı ve makine tipi — avan motor hesabının
    girdileri ) çizimde AYNEN durur:  hesap sayfası ile pafta çelişmez ( 12 Kas ).
    Beyanla asansör kurulamıyor, paketin kendi askısıyla kurulabiliyorsa çizim
    çıkmaz;  kartta neyin seçileceği döner ( "beyan" ).
  · Karşı ağırlık önce paketteki yerinde ( yanda ) denenir;  mimarın kuyusuna öyle
    sığmıyorsa arkaya alınır ( kullanıcı, 14 Kas:  "önce yan, sığmazsa arka" ).
    Makine daireli 1:1 askıda tersi:  önce arka, sığmazsa yan ( kullanıcı, 13 Kas:  "makine
    dairesiz 2:1'de ilk yanda ağırlık, makine daireli 1:1'de ilk arkada ağırlık" ).
  · Sayı uydurulmaz:  denenen değerler formun seçenekleri, IEC 60072 motor
    kademeleri ( avan/tablolar ) ve paketin kendi değerleridir.

UYARLAMA ( 12 Kas ölçümü — cikti/araclar/avan_cizim_olcum.py ):  paket yalnız
kendi kuyu genişliğinde temizdi.  Kuyu genişleyince karşı ağırlık duvarla
birlikte uzaklaşır:  makine dairesizde halat sapar ( tek sarılma açısı kalmaz ),
makine dairelide kaide deliklere basar.  Kabin karşı ağırlığın yanına kaydırılır
( kabin – ağırlık duvarı aralığı paketteki gibi kalır );  boşluk öbür yanda kalır.
"""

import collections
import contextlib
import contextvars
import copy
import hashlib
import importlib.metadata
import json
import logging
import math
import os
import shutil
import sys
import tempfile
import threading
import time

from cizim import asamalar
from cizim import katlar
from motor.avan import tablolar
from motor.ortak.adimlar import tr, trn
from motor.uygulama import mukavemet_tablolari
from tasarim import alanlar
from uclar import care_uclari, uygulama_istegi
from yollar import KOK

log = logging.getLogger(__name__)

with open(os.path.join(KOK, "on-yuz", "src", "lib", "taslaklar.json"), encoding="utf-8") as _f:
    _TASLAKLAR = json.load(_f)
#  YALNIZ AVANIN HAZIR ASANSÖRLERİ ( 14 Kas — 450 · 1600 · 2000 · 2500 kg;  açılışın taslağı
#  değiller ):  aynı biçim.  Kabin ve kapı ISO 4190 / TS EN 81-20 Çizelge 6, kuyu formun kuralı;
#  çizimleri temiz, avanı bağlayan bölümleri uygun ( testler/test_avan_paketleri ).  450 kg'ın
#  her bölümü uygun;  1600 kg ve üstünde ÜRÜN bölümleri ( tahrik, halat … — "acik_bolumler" )
#  açık kalır:  avanı engellemez ( kullanıcı, 14 Kas:  "çıksın" ), uygulama projesinde çözülür.
with open(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "avan_paketleri.json"), encoding="utf-8"
) as _f:
    _AVAN_PAKETLERI = json.load(_f)

#  Mimarın verdikleri:  pakette ne yazarsa yazsın bunlar mimardan gelir
KOTLAR = (alanlar.DURAK_KOTLARI, "kuyu_dibi_kotu", "kuyu_tavani_kotu", "md_zemini_kotu")
#  Kat adları ve giriş katı ( kot tablosu — 13 Kas ):  kotlarla birlikte mimardan
ADLAR = (alanlar.DURAK_ADLARI, alanlar.GIRIS_DURAGI)
#  Tavan döşemesinin kalınlığı ( mimarın kesitinden — boşsa uygulamanın kuralı )
MIMARI = ("kuyu_genisligi", "kuyu_derinligi", *KOTLAR, *ADLAR, "tavan_dosemesi")
#  16 Kas:  makine dairesinin iç yüksekliği de mimarın ( boşsa uygulamanın varsayılanı 3500 —
#  paketlerde yok );  plan ölçüsü değildir:  küçük oda kuralı ( _kucuk_oda ) ona bakmaz
MIMARI_GENEL = ("mk_uzunluk", "mk_genislik", "md_yukseklik")
#  Avanın BEYANI ( kartın askı oranı ve makine tipi — avan motor hesabının girdileri ):
#  verilmişse paketinkinin yerine geçer, seçici değiştirmez
#  ( 14 Kas ) kapı genişliği ve tipi de:  trafik hesabının kapısı ( kullanıcı kararı )
BEYAN = ("aski_orani", "makine_tipi", "kapi_genisligi", "kat_kapisi_tipi")
#  K7 ( 27 Kas — kullanıcı:  "kartta 1:1 önce" ):  beyanla ÖLÇÜ İSTENİYORSA yalnız bunlarda kartın
#  değişikliği önce gelir ( _sec_kapisiz ).  Kapı trafik hesabınındır:  kapıyı daraltmak kuyuyu
#  genişletmenin yerine önerilmez ( kapı "sığmaz"da önerilir — bugünkü gibi )
BEYAN_ONCE = ("aski_orani", "makine_tipi")
#  KARTIN KABİNİ ( 24 Kas — kullanıcı:  "Evet, kullanılsın" ):  avan hesabı kabini karttan okur
#  ( alan, aydınlatma );  kartınki standarda uyuyorsa ( kabin_nedenleri ) çizim de onunla kurulur,
#  boş kutu paketinkini alır.  Seçici kabini değiştirmez ( SABIT ).  Eskiden çizimin kabini hep
#  paketinkiydi ( 13 Kas ):  kart başka kabin söyleyince çizim çıkmıyor, kart paketinkine
#  getiriliyordu.  24 Kas ölçümü ( 800 kg, makine dairesiz, kuyu 1800 × 2700, son kat 4050 ):
#  paketin 1350 × 1400 kabiniyle mimardan 1980, kartın 1300 × 1400 kabiniyle 1920 genişlik istenir.
KABIN = ("kabin_genisligi", "kabin_derinligi")
ZORUNLU = ("beyan_yuku", "beyan_hizi", "kuyu_genisligi", "kuyu_derinligi", *KOTLAR[:3])

#  Avan projesini bağlayan bölümler:  kuyunun ölçülerine ( kuyu üstü, kuyu dibi ) ve
#  kabine bakanlar.  Kalanı ürün hesabıdır — uygulama projesinde çözülür.
AVAN_BOLUMLERI = frozenset(("siginma_alanlari", "kabin_alani", "tamponlar"))

#  Bir seçimde en çok bu kadar hesap + çizim sınaması ( biri ~0,1 sn )
AZAMI_SINAMA = 120
#  Uyarlamada ( yerleşim çaresi, mimardan istenecek ölçü ) en çok bu kadar adım
AZAMI_ADIM = 6
#  MİMARDAN İSTENECEK ÖLÇÜNÜN KÜÇÜLTÜLMESİ ( 13 Kas ):  çare bulucunun adım adım topladığı
#  kuyu ölçüsü gereğinden büyük çıkabiliyordu ( 630 kg 1800 genişliğe sığarken 2110 isteniyordu ).
#  Bulunan ölçü ile mimarınki arasında, bu adımın katlarında ( mm ) ikili arama;  her deneme
#  hesap + çizimle sınanır;  genişlikte ayrıca en çok bu kadar yerleşim adımlı deneme ( _kucult ).
KUCULEN = ("kuyu_genisligi", "kuyu_derinligi")
KUCULTME_ADIMI = 10
KUCULTME_YERLESIM = 3
#  KOTLARDA YERLEŞİM ADIMLI DENEME SAYISI ( _kucult — her biri bir çare bulucu turu;  26 Kas ölçümü ):
#  üçer denemeyle uçtan uca testin vakası ( 630 kg, 1,6 m/s, 11 durak, son kat 3400 ) 21 → 28 sn uzadı,
#  CI'da 60 sn'yi aştı ( PR #171 ).  Kuyu tavanında TEK deneme üçüyle aynı kotu buluyor ( 2,5 m/s
#  hazır asansörlerin 5 taramasında 15–21 cm, vakada +34,11 → +33,92 ), süre +2 sn;  hiç denemesiz
#  1250 kg'ı ve 500 mm kısa kuyu üstünü kaçırıyor.  Kuyu dibinde küçültme üç deneme ister ( 630 MRL
#  800 sığ:  −1,29 → −1,16;  tek denemeyle hiç inmiyor ) — yalnız kuyu dibi yetmeyen aramada çalışır.
KUCULTME_YERLESIM_KOT = {"kuyu_tavani_kotu": 1, "kuyu_dibi_kotu": 3, "md_zemini_kotu": 1}
#  SINIRIN ALTI ( 27 Kas — dar eksenin G2 ölçümü:  22 senaryoda istenenin 10 mm eksiği de kuruluyordu ):
#  ikiye bölmeli yerleşim denemeleri bulunanın bir adım altına çoğu kez varmıyordu ( kullanıcının kuyusu:
#  1980 istendi, 1970 kabin rayları arası 1540 ile temiz ).  Bölmeden sonra bulunanın altı adım adım,
#  en çok bu kadar kez yerleşimle denenir;  ilk tutmayan durdurur.
KUCULTME_SON_ADIM = 3
#  KOTLAR DA KÜÇÜLTÜLÜR ( 24 Kas — T630, kuyu 2350, kuyu tavanı +19,00:  +19,37 isteniyordu, +19,18
#  yetiyor ):  çare bulucu kotu türevle önerir, sorunu O AN bağlayan parçaya göre — regülatör 1,10 m
#  korkuluğun içinde, küpeştenin 65 mm altında:  0,30 m düşey ( m.5.2.5.7.2 c ).  Regülatör öbür yana
#  alınınca bağlayan kabin halat bağlantısı olur ( korkuluğun 7,5 mm dışında:  0,10 m ) ve +19,18
#  yeter;  ama iki adımlı bu çözümü çare bulucu görmez ( her adayın sorunu tek başına gidermesi
#  gerekir ).  Kot da genişlik gibi küçültülür:  ikili arama, sonra yerleşim adımlı deneme ( _kucult ).
#  Kotlar metreyle yazılır;  arama mm'de, mimarınkinden önerilene doğru ( kuyu dibi aşağı iner ).
KUCULEN_KOT = ("kuyu_tavani_kotu", "kuyu_dibi_kotu", "md_zemini_kotu")
#  BÜTÇE SINAMA SAYISIDIR, SAAT DEĞİL ( 16 Kas — uygulamanın "düzeltme öner"i gibi, care_uclari ):
#  arama yalnız AZAMI_SINAMA / AZAMI_ADIM / AZAMI_YENIDEN ile sınırlıdır;  aynı girdi her makinede
#  aynı sonucu verir ( araclar/avan_tarama kaydıyla birebir ).  Eskiden yerel saat sınırları vardı
#  ( 4 · 12 · 24 sn ):  yavaş ya da yüklü makinede süre dolunca arama yarıda kalıyor, yanıt
#  "sığmaz" diyordu ( 630 kg 1650 × 2300:  hızlı makinede 22 sn'de uygun, CI'da sığmaz ).
#
#  GÜVENLİK SÜRESİ ( sn ):  yalnız bir isteğin sunucuyu kilitlememesi için;  normal istekte
#  ulaşılmaz ( saatsiz taramada en uzun 125 sn — CI, 4 işçi aynı anda ).  Ulaşılırsa yanıt
#  "tamamlanmadi" der — sığmaz DEMEZ ( sonuç bilinmiyor ).
GUVENLIK_SURESI = 240.0
#  SAATSİZ KİP ( araclar/avan_tarama, testler ):  güvenlik süresi de uygulanmaz.
SAATSIZ = False


class Kesildi(Exception):
    """Arama yarıda kesildi:  neden "sure" ( güvenlik süresi ) ya da "iptal" ( istek bırakıldı )."""

    def __init__(self, neden):
        super().__init__(neden)
        self.neden = neden


class _CareButcesi(care_uclari.Butce):
    """Seçicinin içindeki çare bulucunun bütçesi:  sınama sayısı aynı ( care_uclari.AZAMI_SINAMA ),
    saati yok — güvenlik süresi ve iptal seçicinin ( _koruma_bak ).  Eskiden çare bulucu kendi
    60 sn'lik saatiyle koşuyordu ( seçicinin sonucu yine makinenin hızına bağlı kalabilirdi ) ve
    iptal ona ulaşmıyordu:  bırakılan arama çare bulucuda 20 – 30 sınama daha sürüyordu."""

    def __init__(self):
        super().__init__(sure=float("inf"))

    def var(self):
        _koruma_bak()
        return super().var()


#  Bu aramanın koruması ( _korumali_sec kurar;  her sınamadan önce bakılır — _koruma_bak )
_KORUMA = contextvars.ContextVar("avan_secici_koruma", default=None)


#  ARAMANIN AŞAMALARI ( 17 Kas — kullanıcı:  "beklerken ne yapıldığını görelim" ):  ekran uzun
#  aramada aramanın GERÇEKTEN hangi adımda olduğunu gösterir;  süreye göre değişen hazır yazı ya
#  da yüzde yoktur ( bütçe sınama sayısıdır, arama çoğunlukla çok önce biter ).  kod:  ( sürerken ,
#  bitince ).  Aşama seçimi ETKİLEMEZ:  yalnız bildirilir ( ilerleme bağlamı yoksa hiçbir şey ).
ASAMALAR = {
    "paket": ("Hazır asansör seçiliyor", "Hazır asansör seçildi"),
    "yerlesim": ("Kuyuya yerleşim deneniyor", "Kuyuya yerleşim denendi"),
    "uyarlama": ("Yerleşim kuyuya uyarlanıyor", "Yerleşim kuyuya uyarlandı"),
    "olcu": ("Kuyu ölçüsü değiştirilerek yerleşim aranıyor", "Kuyu ölçüsü değiştirilerek yerleşim arandı"),
    "kucultme": ("Mimardan istenecek en küçük ölçü aranıyor", "Mimardan istenecek en küçük ölçü bulundu"),
    "dogrulama": ("İstenen ölçü yeniden doğrulanıyor", "İstenen ölçü yeniden doğrulandı"),
    "kapi_tipi": ("Öbür kat kapısı tipleri deneniyor", "Öbür kat kapısı tipleri denendi"),
    "aski": ("Hazır asansörün askısı deneniyor", "Hazır asansörün askısı denendi"),
    "agirlik": ("Karşı ağırlık inceltilerek yeniden aranıyor", "Karşı ağırlık inceltilerek yeniden arandı"),
    "oda": ("Makine dairesine yerleşim deneniyor", "Makine dairesine yerleşim denendi"),
    "kapi": ("Makine dairesi kapısı yerleştiriliyor", "Makine dairesi kapısı yerleştirildi"),
    "cizim": ("Paftalar çiziliyor", "Paftalar çizildi"),
}


def _koruma_bak():
    k = _KORUMA.get()
    if k is None:
        return
    bitis, iptal = k
    if iptal is not None and iptal():
        raise Kesildi("iptal")
    if time.monotonic() > bitis:
        raise Kesildi("sure")


#  Seçicinin değiştirmediği:  trafik hesabının kapasitesi ( kabin ), kapı, yük, hız
SABIT = frozenset(
    ("beyan_yuku", "beyan_hizi", "kabin_genisligi", "kabin_derinligi", "kabin_ic_yuksekligi")
    + ("kapi_genisligi", "kapi_yuksekligi", "durak_adedi", "seyir_mesafesi")
    + ("aski_orani", "makine_tipi")
)

#  Elle ayarlanamayanlar ( ayarlar ):  mimari, kartın beyanı, trafiğin kabini / kapısı / hızı
AYAR_DISI = frozenset((*MIMARI, *MIMARI_GENEL, *BEYAN)) | SABIT
PROJE_GENELI = frozenset(uygulama_istegi.PROJE_GENELI_ALANLAR)
#  Proje geneli girdilerden elle ayarlanabilenler ( 17 Kas — makine dairesi kapısı avanda da
#  sürüklenir, dört duvar arasında ):  yalnız çizimin kozmetiği;  isteğin proje_geneli'sine yazılır ( _Sinayici )
AYAR_GENEL = frozenset(("md_kapi_duvar", "md_kapi_konum"))

#  ÜRÜN ARAMASI — düşen bölüm → sırayla denenecek ( girdi , değerler ).  Değerler
#  küçükten büyüğe:  bölümü geçiren İLK değer alınır ( en küçük motor, en hafif ray ).
_PROFIL = alanlar.ALAN["kabin_ray_profili"].secenekler
_YATAK = tuple(x for x in alanlar.ALAN["yan_yatak"].secenekler if isinstance(x, int) and x >= 140)
URUN = {
    "motor_gucu": (("motor_gucu", tablolar.MOTOR_KADEMELERI),),
    "kabin_raylari": (("kabin_ray_profili", _PROFIL),),
    "agirlik_raylari": (("agirlik_ray_profili", _PROFIL),),
    "aski_halatlari": (("halat_adedi", tuple(range(4, 13))),),
    "makine_konstruksiyonu": (("yan_yatak", _YATAK),),
    #  Tahrik:  sertleştirilmiş kanal, denge zinciri ( BAR 2515 gibi ), en son V kanal
    "tahrik_yetenegi": (
        ("kanal_isleme", ("Sertleştirilmiş",)),
        ("denge_zinciri", ("Var",)),
        ("kanal_sekli", ("V Kanal",)),
    ),
    #  Büyük motorun akımı:  kolon hattı ve makine beslemesi birlikte büyür
    "gerilim_dusumu": (
        (("kolon_kesit", "makine_kesit"), tuple(k for k in tablolar.STANDART_KESITLER if k >= 6)),
    ),
    #  1,0 m/s üstünde enerji biriktirmeli tampon olmaz ( TS EN 81-20 m.5.8.1.5 )
    #  Paketin kendi tampon boyu / stroku ( 1250 · 1275:  1,0 m/s'nin tamponu ) hıza yetmiyorsa
    #  boş bırakılır:  program tamponu hıza göre kendi seçer ( "" — kuraldan )
    "tamponlar": (
        ("tampon_tipi", (alanlar.ALAN["tampon_tipi"].secenekler[2],)),
        (("kabin_tampon_boyu", "kabin_tampon_ezilme", "agirlik_tampon_ezilme"), ("",)),
    ),
}


def paketler():
    """{ ( yük kg , makine dairesiz mi ):  taslak }"""
    return {
        (int(t["asansor"]["beyan_yuku"]), t["proje_geneli"].get("mk_yok") == "true"): t
        for t in (*_TASLAKLAR, *_AVAN_PAKETLERI)
    }


def _metin(x):
    if isinstance(x, bool):
        return "true" if x else "false"
    return x if isinstance(x, str) else f"{x:g}"


def _sayi(x):
    return float(str(x).replace(",", "."))


def _sayili(x):
    try:
        _sayi(x)
        return x is not None and not isinstance(x, bool)
    except ValueError:
        return False


def _olcu(x):
    """Girilmiş, sıfırdan büyük ölçü mü ( boş / okunamayan / 0:  girilmemiş sayılır )."""
    return _sayili(x) and _sayi(x) > 0


def kabin(taslak, m):
    """Çizimin kabini ( mm ):  { kabin_genisligi , kabin_derinligi } — kartınki ( m, KABIN ), boş
    olan paketinki.  Standarda uygunluğu ayrıca:  kabin_nedenleri."""
    a = taslak["asansor"]
    return {k: _sayi(m[k]) if _olcu(m.get(k)) else _sayi(a[k]) for k in KABIN}


def kabin_nedenleri(taslak, m):
    """KARTIN KABİNİ STANDARDA UYUYOR MU ( 24 Kas ) — uymuyorsa nedenleri ( metin listesi;  boş:
    uygun ).  TS EN 81-20 m.5.4.2, uygulamanın kabin alanı bölümünün tablolarıyla
    ( motor/uygulama/mukavemet — çizimin hesabı aynı tabloyla denetler ):
      · alan, beyan yükünün Çizelge 6'daki en büyük alanını aşmaz ( büyük kabin beyan yükünün
        üstünde yüklenebilir;  uygulamanın hesabında da UYGUN DEĞİL — avanı bağlayan bölüm );
      · alan trafik hesabının kişisini ( m["kisi"] — verilmişse ) taşır, Çizelge 8:  pafta kartın
        kişisini yazar ( 18 Kas ), kabin o kadar yolcuyu taşımalı ( m.5.4.2.3.1 ).
    Paketin kabini denetlenmez:  hazır asansör o yükte doğrulanmıştır ( test_avan_paketleri ) —
    kart paketin kabinini söylüyorsa ( ya da boşsa ) davranış 24 Kas'tan önceki gibidir.  Alana
    kapı girintisi katılmaz:  paketlerin uzun pervazı varsayılan ( 90 mm ≤ 100 — m.5.4.2.1.3 )."""
    k = kabin(taslak, m)
    if all(k[x] == _sayi(taslak["asansor"][x]) for x in KABIN):
        return []
    q = _sayi(m["beyan_yuku"])
    alan = k["kabin_genisligi"] * k["kabin_derinligi"] / 1e6
    nedenler = []
    azami = mukavemet_tablolari.kabin_azami_alan(q)
    if azami is not None and alan > azami + 1e-9:
        nedenler.append(
            f"Kabin alanı {tr(alan)} m²:  {trn(q, 0)} kg için en çok {tr(azami)} m² "
            "( TS EN 81-20 Çizelge 6 ) — büyük kabin beyan yükünün üstünde yüklenebilir."
        )
    kisi = m.get("kisi")
    if _olcu(kisi) and mukavemet_tablolari.cizelge8_kisi(alan) < _sayi(kisi):
        nedenler.append(
            f"Kabin alanı {tr(alan)} m²:  {trn(kisi, 0)} kişi için en az "
            f"{tr(mukavemet_tablolari.cizelge8_alan(int(_sayi(kisi))))} m² ( TS EN 81-20 Çizelge 8 ) — "
            "kabin trafik hesabının kapasitesini taşımaz."
        )
    return nedenler


def _istek(taslak, m, ek=None):
    """Paket + mimarın kuyusu ( + denenen değerler ) → uygulamanın isteği."""
    a = {k: v for k, v in taslak["asansor"].items() if k not in MIMARI}
    pg = {k: v for k, v in taslak["proje_geneli"].items() if k not in MIMARI_GENEL}
    for k in ("beyan_hizi", *MIMARI, *BEYAN):
        if m.get(k) not in (None, ""):
            a[k] = _metin(m[k])
    for k in KABIN:
        if _olcu(m.get(k)):
            a[k] = _metin(_sayi(m[k]))
    #  KARTIN BOŞ KABİN KÜTLESİ ( "Gk elle" — 1 Ara, bug denetimi B1 ):  verilmişse çizim ve
    #  uygulamanın hesabı onunla;  yoksa ofis tablosundan ( uygulamanın kapısı — paketlerde alan
    #  yok ).  Eskiden kart avan hesabında kullanılıyor, çizime hiç geçmiyordu ( çizim 700 ).
    if _olcu(m.get("kabin_agirligi")):
        a["kabin_agirligi"] = _metin(_sayi(m["kabin_agirligi"]))
    for k in MIMARI_GENEL:
        if m.get(k) not in (None, "") and pg.get("mk_yok") != "true":
            pg[k] = _metin(m[k])
    #  Makine dairesinin ölçüsü verilmediyse paketinki ( formun kuralı )
    for k in MIMARI_GENEL:
        if k not in pg and k in taslak["proje_geneli"]:
            pg[k] = taslak["proje_geneli"][k]
    a.update({k: _metin(v) for k, v in (ek or {}).items()})
    #  RAY – KAPI ARASI ( RK ) seçicide 650'den başlar, gerekirse seçici büyütür ( çare bulucunun
    #  yerleşim adımı ).  23 Kas ( PR #167 ):  RK boşken köprü onu kendiliğinden büyütüyordu
    #  ( yerleşim kurtarması — cizim/kopru ).  Bu kurtarma, kuyu büyüyünce çıkan yeni sorunu
    #  ( korkuluk – kuyu tavanı ) ilk adımda gösteriyordu.  Çare bulucu yeni sorun açan adımı
    #  önermediği için iki adımlı çözüm ( kuyu genişliği + tavan kotu ) kayboluyordu:
    #  630 / 1000 kg 1100 merkezi kapıda seçici "sığmaz" deyip kapıyı daraltmayı öneriyordu.
    #  Elle ayar ( ayarlar ) bunun üstüne yazılır ( _Sinayici ).
    a.setdefault("ray_kapi_arasi", _metin(alanlar.RK_VARSAYILAN))
    return {"asansorler": [a], "proje_geneli": pg, "sabitler": {}, "asansor": 0}


def ayarlar(m):
    """ELLE AYARLANAN ÖLÇÜLER ( 14 Kas, kullanıcı:  "ölçüye tıklayınca değiştirebilmem lazım —
    ray – kapı, karşı ağırlık – duvar … hesaplamayla ilgisi yok" ).  m["ayar"]:  { uygulamanın
    asansör girdisi:  değer } — çizimde tıklanan ölçünün kaynağı ( + AYAR_GENEL:  sürüklenen
    makine dairesi kapısının yeri ).  Seçici bunları AYNEN kullanır
    ( her adayda, uyarlamada, küçültmede — _Sinayici );  kalanını yine kendi seçer ve sonucu
    yine doğrular:  ayarla asansör kurulamıyorsa çizim çıkmaz.  Mimarinin, trafiğin ve kartın
    ölçüleri ( kuyu, kotlar, kabin, kapı genişliği, yük, hız, askı ) burada değişmez — onların
    kendi kutuları vardır.  Döner { alan:  metin } ( tanınmayan / izinsiz alanlar atılır )."""
    ham = m.get("ayar") or {}
    return {
        k: _metin(v)
        for k, v in ham.items()
        if k in alanlar.ALAN
        and k not in AYAR_DISI
        and v not in (None, "")
        and (k not in PROJE_GENELI or k in AYAR_GENEL)
    }


def _kaydirma(taslak, m):
    """Kabinin yana kaçıklığı:  kabin – karşı ağırlık duvarı aralığı paketteki
    gibi kalsın.  Ağırlık arkadaysa kabin ortada kalır ( None:  dokunma ).
    Kartın kabini ( KABIN ) paketinkinden darsa ağırlık yanındaki kenarı yine paketteki yerinde
    kalır:  kabin ağırlığa doğru farkın yarısı kadar daha kayar ( geniş kabinde tersi )."""
    a = taslak["asansor"]
    yon = {"Sağ": 1, "Sol": -1}.get(a.get("agirlik_yeri", alanlar.ALAN["agirlik_yeri"].varsayilan))
    if yon is None:
        return None
    fark = _sayi(m["kuyu_genisligi"]) - _sayi(a["kuyu_genisligi"])
    fark -= kabin(taslak, m)["kabin_genisligi"] - _sayi(a["kabin_genisligi"])
    return _sayi(a.get("kabin_yana_kaciklik") or 0) + yon * fark / 2.0


class _Sinayici:
    """Hesap + çizim sınaması, sayarak ( care_uclari.girdi_durumu )."""

    def __init__(self):
        self.kalan = AZAMI_SINAMA
        self.sayi = 0
        #  Mimarın vermediği makine dairesi ölçüleri ( _oda_kurali ):  kuyuyla birlikte büyür
        self.oda = {}
        #  Kullanıcının çizimde elle ayarladığı ölçüler ( ayarlar ):  her adayda aynen durur
        self.ayar = {}

    def __call__(self, v):
        _koruma_bak()
        self.kalan -= 1
        self.sayi += 1
        asamalar.say()
        #  İsteğin kendisine yazılır ( kopya değil ):  dönen istek sınananla aynıdır
        for k, d in self.ayar.items():
            (v["proje_geneli"] if k in AYAR_GENEL else v["asansorler"][0])[k] = d
        for k, (kuyu, oda, paket) in self.oda.items():
            fark = max(0.0, _sayi(v["asansorler"][0][kuyu]) - paket)
            v["proje_geneli"][k] = _metin(oda + fark)
        cizim, aktif, hesap, uygun_degil, olctu = care_uclari.girdi_durumu(v, 0)
        bolum = sorted(x for x in uygun_degil if x)
        engel = [b for b in bolum if b in AVAN_BOLUMLERI]
        return {
            "cizim": cizim,
            "hesap": sorted(hesap),
            #  { kimlik:  metin } — ekran metni yazar ( _nedenler )
            "hesap_metni": dict(hesap),
            "bolum": bolum,
            #  avanı bağlayanlar ( AVAN_BOLUMLERI ) — "temiz" bunlara bakar
            "engel": engel,
            "temiz": not cizim and aktif and not hesap and not engel and olctu,
        }

    def var(self):
        return self.kalan > 0


#  Makine dairesinin ölçüsü → kuyunun aynı yöndeki ölçüsü ( formun kuralı:  uzunluk kabin
#  derinliğinden, genişlik kabin genişliğinden türer )
ODA_KUYU = {"mk_uzunluk": "kuyu_derinligi", "mk_genislik": "kuyu_genisligi"}


def _oda_kurali(taslak, m):
    """MİMARIN VERMEDİĞİ MAKİNE DAİRESİ ( 14 Kas — tarama:  630 ve 1000 kg makine dairelide
    paketinkinden 600 mm geniş kuyu "sığmaz" çıkıyordu ).  Oda verilmediyse hazır asansörünki
    kullanılır;  kuyu hazır asansörünkinden büyükse oda da o kadar büyür ( makine dairesi kuyunun
    üstüne kurulur — sabit kalan odanın duvarı geniş kuyunun boşluğuna basıyordu ).
    Döner { oda alanı:  ( kuyu alanı , paketin odası , paketin kuyusu ) } — mimarın verdiği
    ölçü için kayıt yoktur ( o aynen kullanılır )."""
    pg = taslak["proje_geneli"]
    if m.get("mk_yok") in (True, "true"):
        return {}
    return {
        k: (kuyu, _sayi(pg[k]), _sayi(taslak["asansor"][kuyu]))
        for k, kuyu in ODA_KUYU.items()
        if m.get(k) in (None, "") and k in pg
    }


def _urun_ara(v, d, sina, gevsek=False):
    """Düşen bölümleri ürün değerleriyle geçirmeyi dener ( URUN ).  Bir bölüm
    başka bir seçimle düşebilir ( ağır ray → motor ):  üç tur.  Döner ( istek ,
    durum , seçilenler ).

    gevsek:  yalnız avanı bağlayan bölümler aranır ve seçim yeni bir çizim sorunu ya da
    düşen bölüm çıkarabilir ( hidrolik tampon uzundur:  kuyu üstü yetmez ) — uyarlamada;
    sonuç yine baştan sona sınanır."""
    secilen = {}
    for _tur in range(3):
        degisti = False
        for bolum in [b for b in (d["engel"] if gevsek else d["bolum"]) if b in URUN]:
            for anahtar, degerler in URUN[bolum]:
                if bolum not in d["bolum"]:
                    break
                #  Birlikte değişen girdiler ( iki kablo kesiti ):  ilki bugünkü değeri verir
                anahtarlar = anahtar if isinstance(anahtar, tuple) else (anahtar,)
                bugun = v["asansorler"][0].get(anahtarlar[0])
                girilmis = bugun not in (None, "")
                if not girilmis:
                    bugun = alanlar.ALAN[anahtarlar[0]].varsayilan
                for x in degerler:
                    if not sina.var():
                        return v, d, secilen
                    #  "" = kuraldan:  yalnız pakette girilmiş değeri boşaltmak bir denemedir
                    if x == "":
                        if not girilmis:
                            continue
                        bugun = None
                    if bugun is not None and _metin(x) == (
                        bugun if isinstance(bugun, str) else _metin(bugun)
                    ):
                        continue
                    #  Sayılı kademede ( motor, halat adedi, yan yatak ) bugünkünden küçüğü denenmez
                    if _sayili(x) and _sayili(bugun) and _sayi(x) <= _sayi(bugun):
                        continue
                    y = copy.deepcopy(v)
                    for k in anahtarlar:
                        y["asansorler"][0][k] = _metin(x)
                    dy = sina(y)
                    #  Bölüm geçti ve başka hiçbir şey bozulmadı ( yeni çizim sorunu,
                    #  yeni düşen bölüm )
                    #  ( yeni düşen bölümün de düğmesi varsa sıradaki turda aranır:  büyük
                    #  motor makine taşıyıcısını düşürür, o da yan yatakla geçer )
                    if (
                        bolum not in dy["bolum"]
                        and (gevsek or set(dy["cizim"]) <= set(d["cizim"]))
                        and (gevsek or set(dy["bolum"]) - set(d["bolum"]) <= set(URUN))
                        and set(dy["hesap"]) <= set(d["hesap"])
                    ):
                        v, d, degisti = y, dy, True
                        secilen.update({k: _metin(x) for k in anahtarlar})
                        break
        if not degisti or not d["bolum"]:
            break
    return v, d, secilen


def kapi_ailesi(tip):
    """Kat kapısı tipinin ailesi:  "Teleskopik" · "Otomatik Merkezi" · "Manuel" ( kanat sayısı
    ve açılış yönü aile içi ayrıntıdır — trafik hesabı yalnız aileyi seçer )."""
    return next((a for a in ("Teleskopik", "Otomatik Merkezi", "Manuel") if str(tip).startswith(a)), None)


def _oneri_sec(v, kapi_kilidi=False, bina_once=False, yalniz_yerlesim=False, kilit=frozenset()):
    """Çare bulucunun ( care_uclari.coz ) önerilerinden sıradaki adım:  önce YERLEŞİM
    ( kaçıklıklar, kapı tipi — seçicinin kendi kararı ), sonra BİNA ( mimardan istenir );
    ikisinde de başka sorun açmayan önce.  Kabin, kapı genişliği, yük, hız değişmez;
    otomatik kapı elle açılan kapıya çevrilmez.

    bina_once:  sıra tersine — önce mimardan istenecek ölçü.  Yerleşim adımı ( kaçıklık ) bazen
    sorunu yalnız kabini küçülterek çözülür hâle getirir ( kabin değişmez → çıkmaz );  aynı
    aday bu sırayla bir kez daha denenir ( _sec.yerlesim )."""

    def secilebilir(anahtar, yeni):
        return _kullanilir(anahtar, yeni, anahtar in care_uclari.BINA, v, kapi_kilidi, yalniz_yerlesim, kilit)

    def oneriler_(zincir):
        #  Çare araması seçicinin uyarlama aşamasının parçası:  kendi aşamaları ve sınamaları ekrana gitmez.
        #  Seçicinin kullanamadığı öneriler çare bulucuda, kutu başına teke inmeden süzülür ( secilebilir )
        with asamalar.sessiz():
            careler = care_uclari.coz(
                v, 0, None, _CareButcesi(), zincir=zincir, cift=False, secilebilir=secilebilir
            )["careler"]
        return _suz(careler, v, kapi_kilidi, yalniz_yerlesim, kilit)

    #  Yeni sorun açmayan öneri yoksa yeni sorun açanı ( zincir — care_uclari.coz ):  açtığı sorunu
    #  uyarlamanın ( _uyarla ) bir sonraki adımı çözer.  Tek ölçünün çözemediği sorun ( 30 Kas,
    #  gece B/127:  korkuluk 1,10 → kuyu tavanı, tavan → makine dairesi ) "sığmaz" sanılıyordu
    oneriler = oneriler_(False) or oneriler_(True)
    oneriler.sort(
        key=lambda o: (bool(o["ortaya_cikan"] or o["hesapta_ortaya_cikan"]), o["bina"] != bina_once)
    )
    return oneriler[0] if oneriler else None


def _suz(careler, v, kapi_kilidi, yalniz_yerlesim, kilit):
    """Çarelerin önerilerinden seçicinin kullanabilecekleri ( _oneri_sec )."""
    return [
        o
        for c in careler
        for o in c["oneriler"]
        if _kullanilir(o["anahtar"], o["yeni"], o["bina"], v, kapi_kilidi, yalniz_yerlesim, kilit)
    ]


def _kullanilir(anahtar, yeni, bina, v, kapi_kilidi, yalniz_yerlesim, kilit):
    """Çare bulucunun bir önerisini ( anahtar → yeni ) seçici kullanabilir mi ( _suz;  çare bulucu
    da öneriler kutu başına teke inmeden önce sorar — care_uclari.coz secilebilir )."""
    return (
        anahtar not in SABIT
        #  Kullanıcının elle ayarladığı ölçü ( ayarlar ):  çare onu değiştirmez
        and anahtar not in kilit
        #  yalniz_yerlesim:  mimardan ölçü istenmez ( dar kuyuda önce kaçıklıklarla sığdırma )
        and not (yalniz_yerlesim and bina)
        and not str(yeni).startswith("Manuel")
        #  Trafik hesabının kapısı ( beyan ):  çare beyan edilen kapı tipini değiştirmez — ailesini,
        #  kanat sayısını, açılış yönünü ( test_kapi_beyani;  avan taraması beyanı aynen ister ).
        #  6 Ara'ya dek kural yalnız aileyi kilitliyordu ( "3 kanat olur" ), ama çare bulucunun kutu
        #  başına tek önerisi elle açılan kapı çıkınca aile içindeki öneri seçiciye ulaşmıyordu;
        #  ulaşınca ( secilebilir ) taramanın 23 kapı senaryosunda beyan kapı 3 / 4 kanada, açılışı
        #  öbür yana dönüyordu
        and not (kapi_kilidi and anahtar == "kat_kapisi_tipi")
    )


def _uyarla(v, d, sina, kapi_kilidi=False, bina_once=False, yalniz_yerlesim=False, adim=AZAMI_ADIM):
    """Sorunlu adayı adım adım temize çeker:  ürün ( gevşek ) → çare bulucunun önerisi.
    Döner ( istek , durum , seçilenler , gereken listesi )."""
    secilen, gereken, ilk = {}, {}, v
    for _adim in range(adim):
        if not d["temiz"] and d["engel"]:
            v, d, s = _urun_ara(v, d, sina, gevsek=True)
            secilen.update(s)
        if d["temiz"] or not d["cizim"] or not sina.var():
            break
        oneri = _oneri_sec(v, kapi_kilidi, bina_once, yalniz_yerlesim, frozenset(sina.ayar))
        if oneri is None:
            break
        v = care_uclari.girdi_yaz(v, 0, oneri["anahtar"], oneri["yeni"])
        if oneri["bina"]:
            gereken[oneri["anahtar"]] = {
                "anahtar": oneri["anahtar"],
                "etiket": oneri["etiket"],
                "yeni": oneri["yeni"],
                "sebep": oneri["gider"][0] if oneri["gider"] else "",
            }
        else:
            secilen[oneri["anahtar"]] = {**v.get("proje_geneli", {}), **v["asansorler"][0]}.get(
                oneri["anahtar"]
            )
        d = sina(v)
    if not d["temiz"] and d["engel"]:
        v, d, s = _urun_ara(v, d, sina, gevsek=True)
        secilen.update(s)
    a = {**ilk.get("proje_geneli", {}), **ilk["asansorler"][0]}
    for g in gereken.values():
        g["eski"] = a.get(g["anahtar"])
        if g["anahtar"] in KOTLAR:
            g["yeni"] = _kot_metni(g["yeni"])
    return v, d, secilen, list(gereken.values())


#  Kuyu ölçüsü → kabinin aynı yöndeki ölçüsü ( kabin çevresindeki aralık paketteki gibi kalsın )
KUYU_KABIN = {"kuyu_genisligi": "kabin_genisligi", "kuyu_derinligi": "kabin_derinligi"}


def _paket_kuyusu(taslak, m):
    """Paketin kuyusu, kabin farkı kadar ( mm ):  kartın kabini ( KABIN ) paketinkinden 50 mm darsa
    kuyu da 50 mm dar — kabin çevresindeki aralıklar paketteki gibi.  Kabin paketinkiyse paketin
    kuyusu."""
    a, k = taslak["asansor"], kabin(taslak, m)
    return {x: _sayi(a[x]) + k[y] - _sayi(a[y]) for x, y in KUYU_KABIN.items()}


def _paket_olcusunde(taslak, m, ek, sina):
    """Mimarın kuyusu paketinkinden ( _paket_kuyusu ) dar / sığ ise aynı aday paketin kuyu
    ölçüsüyle ( kabin yine ağırlığın yanında ).  Döner ( istek , durum , seçilenler , gereken )
    ya da None:  kuyu paketinkinden küçük değil."""
    paketin = _paket_kuyusu(taslak, m)
    buyuyen = {k: paketin[k] for k in KUCULEN if _sayi(m[k]) < paketin[k]}
    if not buyuyen:
        return None
    m2 = {**m, **buyuyen}
    ek2 = dict(ek)
    if "kabin_yana_kaciklik" in ek2:
        ek2["kabin_yana_kaciklik"] = round(_kaydirma(taslak, m2))
    v = _istek(taslak, m2, ek2)
    d = sina(v)
    secilen = dict(ek2)
    if d["bolum"]:
        v, d, s = _urun_ara(v, d, sina)
        secilen.update(s)
    gereken = [
        {
            "anahtar": k,
            "etiket": alanlar.ALAN[k].etiket,
            "eski": _metin(m[k]),
            "yeni": _sayi(x),
            "sebep": "Bu kabin ve karşı ağırlığı daha küçük kuyuya sığmıyor.",
        }
        for k, x in buyuyen.items()
    ]
    return v, d, secilen, gereken


def _kucult(v, d, gereken, sina, taslak, kapi_kilidi=False, anahtarlar=(*KUCULEN, *KUCULEN_KOT), sinir=None):
    """Mimardan istenecek kuyu ölçülerini ( KUCULEN ) ve kotları ( KUCULEN_KOT ) temiz kalan en
    küçük değere indirir.  Döner ( istek , durum , gereken ).  Genişlik denenirken kabin de ağırlığın
    yanına yeniden kaydırılır ( _kaydirma — uyarlamanın başındaki kaydırma mimarın ilk genişliği
    içindi ).  Mimarın kendi ölçüsü de temizse o ölçü istenmez ( listeden düşer ).

    İki aşama, ikisi de saate bakmaz ( sonuç makinenin hızına göre değişmez ):
      1  ikili arama, yalnız sınama ( hızlı );
      2  genişlikte, derinlikte ve kotlarda, bulunanın altında en çok KUCULTME_YERLESIM deneme daha — her
         birinde bir yerleşim adımı ( çare bulucu:  kapı kaçıklığı dar kuyuda kapıyı yerinde tutar;
         regülatörün yanı korkuluğun yanındaki parçayı değiştirir, kuyu tavanı alçalır ).
    Kot metreyle yazılır:  adımlar mm'de, mimarınkinden ( eski ) önerilene ( yeni ) doğru.
    sinir ( mm — _sinirla_kucult ):  artışı bundan küçük istek;  olmuyorsa gereken None."""
    yanda = v["asansorler"][0].get("agirlik_yeri", taslak["asansor"].get("agirlik_yeri")) == taslak[
        "asansor"
    ].get("agirlik_yeri")

    def dene(anahtar, x, yerlesim, taban=None):
        """( istek , durum ) ya da None.  taban:  ( istek , durum ) — deneme bundan türer ( yoksa
        bulunan son temiz istekten )."""
        tv, td = taban or (v, d)
        y = care_uclari.girdi_yaz(tv, 0, anahtar, x)
        adaylar = [y]
        if anahtar == "kuyu_genisligi" and yanda:
            kay = _kaydirma(taslak, {**{k: v["asansorler"][0].get(k) for k in KABIN}, "kuyu_genisligi": x})
            if kay is not None:
                adaylar.insert(0, care_uclari.girdi_yaz(y, 0, "kabin_yana_kaciklik", round(kay)))
        for i, y in enumerate(adaylar):
            if not sina.var():
                return None
            dy = sina(y)
            #  Kotta avanı bağlayan bölüm düşse de yerleşim denenir:  kuyu üstünün açıklıkları hesabın
            #  sığınma bölümünde de denetlenir ( korkuluk – tavan sorunu "siginma_alanlari"nı düşürür )
            if (
                yerlesim
                and i == 0
                and not dy["temiz"]
                and dy["cizim"]
                and (anahtar in KUCULEN_KOT or not dy["engel"])
            ):
                y, dy, _s, _g = _uyarla(y, dy, sina, kapi_kilidi, yalniz_yerlesim=True, adim=1)
            #  Temiz ve yeni bir ürün bölümü de düşürmüyor
            if dy["temiz"] and set(dy["bolum"]) <= set(td["bolum"]):
                return y, dy
        return None

    #  Önce derinlik, sonra genişlik, en son kotlar ( planın ölçüsü korkuluğun yüksekliğini belirler )
    for g in sorted(
        (g for g in gereken if g["anahtar"] in anahtarlar and _sayili(g["eski"])),
        key=lambda g: (g["anahtar"] != "kuyu_derinligi", g["anahtar"] in KUCULEN_KOT),
    ):
        kot = g["anahtar"] in KUCULEN_KOT
        if kot:
            alt, ust = round(_sayi(g["eski"]) * 1000), round(_sayi(g["yeni"]) * 1000)
        else:
            alt, ust = _sayi(g["eski"]), _sayi(g["yeni"])
        #  Kuyu dibi kotu aşağı iner:  adımlar mimarınkinden önerilene doğru
        yon = -1 if kot and ust < alt else 1
        n = int(-(-(yon * (ust - alt)) // KUCULTME_ADIMI))
        if n < 1:
            continue
        #  alt + k · adım:  k = n bulunan ölçü ( temiz ), k = 0 mimarınki.  En küçük temiz k aranır
        dusuk, yuksek = -1, n
        if sinir is not None and (k_s := int((sinir - 1) // KUCULTME_ADIMI)) < n:
            sonuc = dene(g["anahtar"], _adimdaki(alt, yon, k_s, kot), True) if k_s >= 1 else None
            if sonuc is None:
                return v, d, None
            yuksek, (v, d) = k_s, sonuc
        while yuksek - dusuk > 1:
            k = 0 if dusuk < 0 and yuksek == n else (dusuk + yuksek) // 2
            sonuc = dene(g["anahtar"], _adimdaki(alt, yon, k, kot), False)
            if sonuc is None:
                dusuk = k
            else:
                yuksek, (v, d) = k, sonuc
        #  DERİNLİK DE ( 6 Ara — gece B/172 ):  kuyu paketinkinden sığ olunca uyarlama paketin
        #  derinliğinden başlar ( _paket_olcusunde );  orada seçilen ağırlık rayı düzeni sığ kuyuda
        #  dışarı taşıyor, yerleşimsiz küçültme 1630'da kalıyordu — 450 kg MD 2040 × 1560'ta yalnız
        #  tavan gerekiyordu ( ağırlık ray arası tek yerleşim adımıyla 1560 da temiz )
        if g["anahtar"] in KUCULEN or kot:
            #  k = 0 ( mimarın ölçüsü ) ikiye bölmede denenmez:  _sec.yerlesim onu yerleşimle denedi
            dusuk = 0
            #  KOTTA DENEMELER ÜST ÜSTE BİNMEZ:  her biri aynı düzenden ( yerleşimsiz bulunan ) tek
            #  yerleşim adımıyla — mimar o kotu girince seçici aynı düzeni uyarlamada yeniden bulur
            #  ( _tek_seferde ).  Birikince ( karşı ağırlık çarpma arası + regülatörün yanı ) iki adımlı,
            #  yeniden bulunamayan düzen çıkıyor, doğrulama turları kotu adım adım geri büyütüyordu.
            taban = (v, d) if kot else None
            for _deneme in range(KUCULTME_YERLESIM_KOT[g["anahtar"]] if kot else KUCULTME_YERLESIM):
                if yuksek - dusuk <= 1:
                    break
                k = (dusuk + yuksek) // 2
                sonuc = dene(g["anahtar"], _adimdaki(alt, yon, k, kot), True, taban)
                if sonuc is None:
                    dusuk = k
                else:
                    yuksek, (v, d) = k, sonuc
            #  AMA SON ADIMLAR k = 0'A DEK İNER ( 28 Kas ):  _sec.yerlesim onu taze adayla denedi,
            #  bulunan düzenle değil.  Atlanınca her seçim en iyi ihtimalle girilenin bir adım üstünü
            #  buluyordu:  1275 kg MD 1700 → 1850, 1850 girilince 1860, 1860 → 1870 … ( doğrulama
            #  turları 10'ar mm sürünüyor, AZAMI_YENIDEN dolunca doğrulanmamış ölçü dönüyordu — dar
            #  taramada üç senaryo, kuyu dibi merdiveni engel olmaktan çıkınca görüldü ).  İkiye
            #  bölmenin noktaları değişmez:  alt sınır baştan −1 olunca kayan noktalar 2,5 m/s
            #  1250 kg'da kuyu tavanını +19,35'ten +19,47'ye çıkarıyordu.
            if dusuk == 0:
                dusuk = -1
            for _son in range(KUCULTME_SON_ADIM):
                if yuksek - dusuk <= 1:
                    break
                sonuc = dene(g["anahtar"], _adimdaki(alt, yon, yuksek - 1, kot), True, taban)
                if sonuc is None:
                    break
                yuksek, (v, d) = yuksek - 1, sonuc
        if yuksek < n:
            g["yeni"] = _adimdaki(alt, yon, yuksek, kot)
    return v, d, [g for g in gereken if not _istenmez(g, anahtarlar)]


def _istenmez(g, anahtarlar):
    """Küçültülen ölçüde ( _kucult ) mimarın kendi ölçüsü yetiyor ( kot:  önerilen mimarınkine indi )."""
    if g["anahtar"] not in anahtarlar:
        return False
    if g["anahtar"] in KUCULEN_KOT:
        return _sayi(g["yeni"]) == _sayi(g["eski"])
    return _sayi(g["yeni"]) <= _sayi(g["eski"])


def _sinirla_kucult(v, d, gereken, sina, taslak, kilit, sinir):
    """_kucult — geçilmesi gereken istekle ( sinir:  _bedel ya da None;  _obur_kapilarla ).  Sınır
    tek ölçülüyse ve istek de tek ölçüyse önce artışı sınırın hemen altındaki ölçü bir kez yerleşimle
    denenir;  temiz değilse küçültme yapılmaz ( bu yapılandırma sınırı geçemez — istek küçültülmeden
    döner, karşılaştırmada kaybeder )."""
    tek = sinir[1] if sinir is not None and sinir[0] == 1 and len(gereken) == 1 else None
    sonuc = _kucult(v, d, gereken, sina, taslak, kilit, sinir=tek)
    return (v, d, gereken) if sonuc[2] is None else sonuc


def _yerlesimde_kucult(m, bulunan, sina, taslak, kilit, sinir):
    """Bir yerleşimin "gereken" sonucunun ilk küçültmesi ( _sec.yerlesim ):  hızlı sınır
    ( _sinirla_kucult ), seçimler küçülen isteğe göre;  sonra seçimin kendisiyle en küçüğe
    ( _istegi_kucult ) — BEKLER:  öbür yerleşim uygun çıkmazsa yapılır ( _yerlesimler:  bu istek
    ancak o zaman kullanılır ).  bulunan:  ( istek , durum , gereken , seçilenler ).  Döner
    ( istek , durum , gereken , seçilenler , bekleyen küçültme )."""
    v, d, gereken, secilen = bulunan
    asamalar.asama("kucultme")
    v, d, gereken = _sinirla_kucult(v, d, gereken, sina, taslak, kilit, sinir)
    a = v["asansorler"][0]
    secilen = {k: x if a.get(k) is None else a[k] for k, x in secilen.items()}

    def bekleyen(alanlar_):
        _istegi_kucult(m, alanlar_, sina)

    return v, d, gereken, secilen, bekleyen


def _uygun_mu(m, olculer, sina):
    """KÂHİN:  mimar olculer'i girince seçim ölçü istemeden kurulur mu ( _istegi_kucult ).  Seçimin
    kendisi ( _sec ) küçültmesiz koşar:  "uygun" kararı küçültmeden önce verilir, sonuç sec'inkiyle
    aynıdır — yerleşimlerin sırası, adayları, uyarlaması, bütçesi.  Ayrı bir tahmin yolu yoktur:
    mimara söylenen ölçü girilince seçici aynı düzeni bulur.  Döner seçimin "uygun" sonucu ya da
    None;  sınamaları sina'nın sayısına eklenir ( bütçesi kendinindir ).  Aşamaları ekrana gitmez."""
    m2 = {**m, **olculer}
    onbellek = _UYGUN_ONBELLEGI.get()
    anahtar = _anahtar(m2)
    if onbellek is not None and anahtar in onbellek:
        r = onbellek[anahtar]
        return None if r is None else copy.deepcopy(r)
    with asamalar.sessiz():
        r = _sec(m2, kucult=False)
    #  Sınamaları seçimin sayısına da ekrandakine de girer ( aşamaları girmez )
    sina.sayi += r["sinama"]
    for _ in range(r["sinama"]):
        asamalar.say()
    r = r if r["durum"] == "uygun" else None
    if onbellek is not None:
        onbellek[anahtar] = copy.deepcopy(r)
    return r


#  AYNI GİRDİNİN "UYGUN" KARARI BİR KEZ ( _sec_ham'ın bağlamı ):  { girdi ( _anahtar ):  "uygun"
#  sonucu ya da None ( değil ) }.  En küçüğe inerken ( _istegi_kucult ) aynı ölçüler birkaç yerde
#  denenir ( iki yerleşim, doğrulama — _tek_seferde );  doğrulamanın seçimi de bulunan "uygun"u
#  yeniden kurmaz ( _sec ).  Karar belirlenimlidir ( bütçe sınama sayısı — saat değil ).
_UYGUN_ONBELLEGI = contextvars.ContextVar("avan_secici_uygun", default=None)
#  TUTMAYAN DEĞERLER ( 11 Ara ):  { ( ölçü , yön , öbür ölçüler — _anahtar ):  [ "uygun" demeyen
#  değer ( mm ) ] }.  Arama ( _istegi_kucult ) bir ölçüde tekdüzeliği zaten varsayar:  öbürleri
#  dururken tutmayan değerin altı da tutmaz.  Bu bilgi iki yerleşimin aramaları arasında da
#  geçerlidir ( kâhin yerleşimden bağımsızdır — _uygun_mu ):  uçtan uca testin vakasında ( 630 kg
#  MRL, kuyu tavanı +33,40 ) yan +33,91'in tutmadığını bulmuştu, arka kendi aramasında +33,87'yi
#  bir daha baştan seçiyordu ( 18 sn — tutmayan seçim bütün uyarlamayı dener ).
_TUTMAYAN = contextvars.ContextVar("avan_secici_tutmayan", default=None)


@contextlib.contextmanager
def _uygun_onbellegi():
    if _UYGUN_ONBELLEGI.get() is not None:
        yield
        return
    token = _UYGUN_ONBELLEGI.set({})
    token_2 = _TUTMAYAN.set({})
    try:
        yield
    finally:
        _TUTMAYAN.reset(token_2)
        _UYGUN_ONBELLEGI.reset(token)


def _tutmayanlar(m, olculer, anahtar, yon):
    """Ölçünün öbürleri ( m ve olculer ) dururken bilinen tutmayan değerleri ( _TUTMAYAN — listenin
    kendisi, eklenir ) ya da None ( bağlam dışında )."""
    hepsi = _TUTMAYAN.get()
    if hepsi is None:
        return None
    obur = _anahtar({x: v for x, v in {**m, **olculer}.items() if x != anahtar})
    return hepsi.setdefault((anahtar, yon, obur), [])


def _ara_istegi_tut(m, gereken, olculer, r, sina):
    """Küçültmenin "uygun" diyen denemesi ( _istegi_kucult ):  mimarın girdisiyle ( m ) yapılan
    küçültmedeyse, tek seferde doğrulanmış sonuç henüz yoksa ve tutulandan küçükse ( _bedel )
    korumalı aramanın ara isteği olur ( _Dogrulanmis.aday ).  olculer:  denenen ölçüler — r'nin
    girdisi m'nin bunlarla değişmişi;  satırlar gereken'inki ( etiket, mimarın değeri, sebep )."""
    tutucu = _DOGRULANMIS.get()
    if tutucu is None or tutucu.sonuc is not None or _anahtar(m) != tutucu.anahtar:
        return
    satirlar = [
        {
            **g,
            "yeni": olculer[g["anahtar"]]
            if isinstance(olculer[g["anahtar"]], str)
            else float(olculer[g["anahtar"]]),
        }
        for g in gereken
        if g["anahtar"] in olculer
    ]
    bedel = _bedel(satirlar)
    if tutucu.aday is not None and bedel >= tutucu.bedel:
        return
    yeri = r["istek"]["asansorler"][0].get("agirlik_yeri")
    tutucu.bedel = bedel
    tutucu.aday = copy.deepcopy(
        {
            "durum": "gereken",
            "paket": r.get("paket"),
            "gereken": satirlar,
            "istek": r["istek"],
            "secimler": r.get("secimler") or {},
            "acik_bolumler": r.get("acik_bolumler") or [],
            "yerlesim": "ağırlık arkada" if yeri == "Arka" else "ağırlık yanda",
            "denenen": [],
            "secenek": [],
            "sinama": sina.sayi,
        }
    )


def _istek_olculeri(gereken):
    """Bir isteğin ölçüleri, mimarın formundaki yazımıyla ( kot metin, uzunluk tam sayı mm )."""
    return {
        g["anahtar"]: g["yeni"] if isinstance(g["yeni"], str) else int(round(_sayi(g["yeni"])))
        for g in gereken
    }


def _istegi_kucult(m, alanlar_, sina):
    """İSTENEN HER ÖLÇÜ EN KÜÇÜĞE ( 10 Ara — kullanıcı:  "problemi kökten çözelim, aksi takdirde bir
    yeri düzeltirken bir yeri bozuyoruz" ):  bir yerleşimin "gereken" sonucunun ölçüleri ( kuyu
    genişliği, derinliği, makine dairesi, kotlar ) teker teker, öbürleri istenen değerinde dururken,
    mimar girince seçimin ÖLÇÜ İSTEMEDEN kurulduğu ( _uygun_mu ) en küçük değere indirilir.  Bulunan
    ölçüde seçim "uygun" der, bir adım ( KUCULTME_ADIMI;  kot 0,01 m ) eksiğinde demez — dar taramanın
    G2'si tanımı gereği tutar ( araclar/avan_tarama ).  İstek, seçimler ve açık bölümler o seçiminkidir
    ( mimarın göreceği düzen );  ağırlık başka yere geçtiyse yerleşimin adı da ( _yerlesim ).

    Neden:  küçültme ( _kucult ) bulunan düzeni daraltır, her denemede en çok bir yerleşim adımı atar;
    mimar daha küçük ölçü girince ise seçim baştan kurulur, adımlar birikir, başka yerleşimden de
    geçebilir.  İki yol ayrıydı, istek gerçekte gerekenden büyük çıkıyordu:  1250 kg MD, 900 kapı,
    1850 × 2400'de yanda 1980 istendi, 1920 yetiyordu ( arka +120 yandaki +130'a yeğlendi — oysa yan
    +70 );  #208'in dar taramasında 17 istek 10 mm fazlaydı ( G2 ).  _kucult kalır:  hızlı ilk sınır.

    Arama:  isteğin bir adım altı;  tutmazsa ölçü kalır ( çoğu seçimde tek deneme ).  Tutarsa öbür
    ölçüler istenirken önce mimarın kendi değeri ( 12 Ara — gece B/146:  genişlik +380 istenmişti, tavan
    yükselince hiç gerekmiyordu;  3370'ten 2990'a dokuz tam seçimle iniliyordu ):  tutarsa ölçü istenmez.
    Tutmazsa aşağı adım ikiye katlanarak ( 1 , 2 , 4 … ) inilir, tutmayan ilk değerle son tutan arası ikiye
    bölünür ( fark çoğunlukla birkaç adım;  deneme seçimin kendisi kadar sürer ).  Mimarın değerine inen
    ölçü istenmez.  Mimarın kendi ölçüleri ( yalnız bu ölçü isteniyorsa ) denenmez:  sonuç zaten "gereken"di.
    Sırası _kucult'unki:  derinlik, genişlik, öbürleri, en son kotlar."""
    gereken = alanlar_["gereken"]
    olculer = _istek_olculeri(gereken)
    bulunan = None
    for g in sorted(
        gereken,
        key=lambda g: (
            g["anahtar"] != "kuyu_derinligi",
            g["anahtar"] != "kuyu_genisligi",
            g["anahtar"] in KOTLAR,
        ),
    ):
        k_ = g["anahtar"]
        kot = k_ in KOTLAR
        if not (_sayili(g["eski"]) and _sayili(g["yeni"])) or (kot and k_ not in KUCULEN_KOT):
            continue
        alt, ust = (round(_sayi(g[x]) * 1000) if kot else _sayi(g[x]) for x in ("eski", "yeni"))
        yon = -1 if ust < alt else 1
        n = int(-(-(yon * (ust - alt)) // KUCULTME_ADIMI))
        #  Öbür ölçüler mimarınkiyse k = 0 mimarın kendi kuyusu:  "uygun" değildi
        dusuk = 0 if all(x == k_ for x in olculer) else -1
        if n - 1 <= dusuk:
            continue

        def deger(k, alt=alt, yon=yon, kot=kot):
            x = _adimdaki(alt, yon, k, kot)
            return x if kot else int(round(x))

        def dene(k, k_=k_, deger=deger, alt=alt, yon=yon):
            #  Bilinen tutmayanın altı denenmez ( _TUTMAYAN )
            x = alt + yon * k * KUCULTME_ADIMI
            tutmayan = _tutmayanlar(m, olculer, k_, yon)
            if tutmayan and any(yon * (x - f) <= 0 for f in tutmayan):
                return None
            denenen = {**olculer, k_: deger(k)}
            r = _uygun_mu(m, denenen, sina)
            if r is None and tutmayan is not None:
                tutmayan.append(x)
            if r is not None:
                #  Doğrulanmış ara istek ( süre dolarsa — _Dogrulanmis );  mimarın değerine inen ölçü istenmez
                _ara_istegi_tut(m, gereken, {a: v for a, v in denenen.items() if k or a != k_}, r, sina)
            return r

        yuksek, son = n - 1, dene(n - 1)
        if son is None:
            continue
        #  Önce mimarın kendi değeri ( k = 0 — öbür ölçüler istenirken bu ölçü çoğu kez hiç
        #  gerekmez ):  tutarsa ölçü istenmez, tek deneme.  Tutmazsa aşağıdaki arama bir deneme fazlasıyla
        #  aynı yoldan iner ( tekdüzelik — sonuç aynı en küçük değer )
        if dusuk < 0 < yuksek:
            r = dene(0)
            if r is None:
                dusuk = 0
            else:
                yuksek, son = 0, r
        fark = 1
        while yuksek - fark > dusuk:
            k = yuksek - fark
            r = dene(k)
            if r is None:
                dusuk = k
                break
            yuksek, son, fark = k, r, fark * 2
        while yuksek - dusuk > 1:
            k = (dusuk + yuksek) // 2
            r = dene(k)
            if r is None:
                dusuk = k
            else:
                yuksek, son = k, r
        bulunan = son
        if yuksek == 0:
            olculer.pop(k_)
        else:
            olculer[k_] = deger(yuksek)
            g["yeni"] = deger(yuksek) if kot else float(deger(yuksek))
    if bulunan is None:
        return
    alanlar_.update(
        gereken=[g for g in gereken if g["anahtar"] in olculer],
        istek=bulunan["istek"],
        secimler=bulunan.get("secimler") or {},
        acik_bolumler=bulunan.get("acik_bolumler") or [],
    )
    yeri = bulunan["istek"]["asansorler"][0].get("agirlik_yeri")
    alanlar_["_yerlesim"] = "ağırlık arkada" if yeri == "Arka" else "ağırlık yanda"


def _kucultmeyi_bitir(alanlar_):
    """Ölçü isteyen yerleşimin bekleyen küçültmesi ( _sec.yerlesim bırakır — _istegi_kucult ):
    _yerlesimler karşılaştırmadan önce çağırır, öbür yerleşim uygunsa çağırmaz ( istek kullanılmaz,
    denemeler pahalı ).  Varsa yapılır, anahtar atılır."""
    f = alanlar_.pop("_kucult", None)
    if f is not None:
        f(alanlar_)


def _adimdaki(alt, yon, k, kot):
    """Küçültmenin k. adımındaki değer:  alt + yon · k · KUCULTME_ADIMI;  kot ( mm ) formun yazımıyla."""
    x = alt + yon * k * KUCULTME_ADIMI
    return katlar.kot_metni(round(x)) if kot else x


def _kot_metni(deger):
    """Çare bulucunun kot önerisi ( m, sayı ) → formun yazımı ( "+19,37" )."""
    return katlar.kot_metni(round(float(deger) * 1000)) if not isinstance(deger, str) else deger


def sec(m):
    """Mimarın kuyusuna asansör.

    m:  beyan_yuku ( kg ), beyan_hizi, kuyu_genisligi, kuyu_derinligi, durak_kotlari,
        kuyu_dibi_kotu, kuyu_tavani_kotu, mk_yok;  makine dairesi varsa md_zemini_kotu,
        isteğe bağlı mk_uzunluk / mk_genislik / md_yukseklik;  isteğe bağlı avanın beyanı ( BEYAN:
        aski_orani, makine_tipi ) — verilmişse istekte aynen durur;  isteğe bağlı kartın kabini
        ( KABIN — boşsa paketinki ) ve kişi ( kisi — trafik hesabının kapasitesi:  kabin bunu
        taşımalı, kabin_nedenleri );  isteğe bağlı ayar ( { girdi:  değer } — çizimde elle
        ayarlanan ölçüler, ayarlar ).

    Döner { durum , … }:
      "uygun"      istek ( uygulamanın isteği — çizimi ve avanı bağlayan bölümleri temiz ),
                   secimler, acik_bolumler ( geçirilemeyen ürün bölümleri — çoğunlukla boş )
      "gereken"    gereken [ { anahtar , etiket , eski , yeni , sebep } ] — mimarın
                   ölçüleri böyle olursa temiz;  istek o ölçülerle
      "sigmaz"     nedenler [ metin ] — mimardan istenecek ölçü de bulunamadı;  seçicinin
                   adımlarından sonra kalan engel ( 4 Ara — ilk adayın ham sorunları değil )
                   "gereken" ve "sigmaz"de ayrıca yerlesim ( sonucun yerleşimi:  "ağırlık yanda" |
                   "ağırlık arkada" ), denenen [ { yerlesim , nedenler } ] — denenip
                   kullanılmayan yerleşimin mimarın ölçülerindeki sorunları ( 27 Kas:  ağırlık
                   arkadaki düzeni kuyu dibi merdiveni bağlıyordu, ekran yalnız yandakinin
                   ölçüsünü söylüyordu — sebep görünmüyordu ) ve secenek [ { yerlesim , gereken } ]
                   — kullanılmayan yerleşim de ölçü istiyorsa onun isteği ( ekran "ya da" der;
                   iki istekten küçüğü sonuç — _yerlesimler, _tek_seferde )
      "paket_yok"  bu yük / düzen için paket yok;  hiz ( True ) + hizlar:  bu hızda çizim
                   çıkmaz ( uygulamanın hız listesinde yok — 1,75 · 3,5 m/s )
      "eksik"      eksik [ anahtar ] — mimari girdi eksik
      "beyan"      beyan [ { anahtar , etiket , eski , yeni } ] — avanın beyanıyla asansör
                   kurulamadı;  kartta bunlar seçilirse kurulur ( doğrulanmış, en az değişiklik ).
                   beyan_turu "kabin":  kartın kabini standarda uymuyor ( aranmadı ) — nedenler
                   [ metin ], kartta paketin kabini
    Hepsinde sinama ( sayı ) ve sure ( sn ).

    MAKİNE DAİRESİ KAPISI ( AYAR_GENEL — ekranda sürüklenir ):  asansörün seçimini etkilemez;
    seçim kapısız yapılır, kapı bulunan isteğe SONRA taşınır ( _kapiyi_tasi ).  Eskiden kapı da
    aramaya giriyordu:  uygun olmayan yerde seçici saniyelerce arayıp ilgisiz bir gerekçeyle
    "sığmaz" diyor, çizim kayboluyordu.

    SUNUCUDA ( korumali bağlamı — avan çizim ucu, paket ):  güvenlik süresi, iptal ve önbellek
    ( _korumali_sec );  yarıda kalırsa "tamamlanmadi" ( neden , hata ).  Bağlam yoksa ( testler,
    tarama ) ham arama."""
    iptal = _SUNUCU.get()
    if iptal is not None:
        return _korumali_sec(m, iptal)
    return _sec_ham(m)


def _sec_ham(m):
    """sec — koruma ve sonuç önbelleği olmadan ( aramanın içinde aynı adayın sınaması bir kez
    hesaplanır — care_uclari.sinama_onbellegi )."""
    kapisiz, kapi = _kapisi_ayri(m)
    with care_uclari.sinama_onbellegi(), _uygun_onbellegi():
        r = _sec_kapisiz(kapisiz)
    return _kapiyi_tasi(r, kapi) if kapi else r


def _kapisi_ayri(m):
    """( kapısız girdi , kapı ) — makine dairesi kapısının elle ayarı ( AYAR_GENEL ) seçimden
    ayrılır:  kapı asansörün seçimini etkilemez, bulunan isteğe sonra taşınır ( _kapiyi_tasi ).
    Kapı ayarı yoksa ( m , {} )."""
    kapi = {k: v for k, v in ayarlar(m).items() if k in AYAR_GENEL}
    if not kapi:
        return m, {}
    ayar = m.get("ayar") or {}
    return {**m, "ayar": {k: v for k, v in ayar.items() if k not in AYAR_GENEL}}, kapi


def _anahtar(m):
    """Seçicinin önbellek anahtarı:  girdinin kendisi ( sıralı JSON );  ayarsız girdi boş ayarla aynı
    ( ayarlar ikisini de boş okur — kapısı ayrılan girdi boş ayarla kalır, _kapisi_ayri )."""
    return json.dumps({**m, "ayar": m.get("ayar") or {}}, sort_keys=True, ensure_ascii=False, default=str)


#  Sunucu bağlamı ( korumali ):  None değilse seçici korumalı çalışır;  değer iptal sorgusu
_SUNUCU = contextvars.ContextVar("avan_secici_sunucu", default=None)
#  SÜRE DOLUNCA DOĞRULANMIŞ SONUÇ ( 11 Ara — kullanıcı:  "süre dolunca elde olan doğru cevap verilsin" ):
#  korumalı aramada ( _korumali_sec ) _Dogrulanmis;  yoksa None ( tarama, testler — tutulmaz )
_DOGRULANMIS = contextvars.ContextVar("avan_secici_dogrulanmis", default=None)


class _Dogrulanmis:
    """Korumalı aramanın süre dolunca verebileceği doğrulanmış "gereken" ( _korumali_sec ).

    sonuc:  tek seferde doğrulanmış istek ( _dogrulanmisi_tut — _sec_kapisiz koyar );  sonraki adımlar
    ( kartın beyanı, ince ağırlık ) yalnız iyileştirir.

    aday:  KÜÇÜLTMENİN ARA İSTEĞİ ( 12 Ara — gece B/146, B/150, B/213:  seçim 300 – 380 sn, süre ölçü
    küçültülürken doluyordu;  doğrulanmış istek henüz yoktu, mimar her denemede "tamamlanmadı"
    görüyordu ).  Küçültmenin "uygun" diyen her denemesi ( _istegi_kucult — kâhin ) doğrulamanın
    yapacağı seçimin kendisidir:  mimar o ölçüleri girince seçim ölçü istemeden kurulur ( _dogrula aynı
    girdiyi seçer, sonucu _UYGUN_ONBELLEGI'nden alır ).  Mimarın girdisiyle ( anahtar ) yapılan
    küçültmenin denemelerinden en küçük istek ( _bedel ) tutulur;  sonuc varsa o yeğlenir.  Sonuç ancak
    süre dolunca kullanılır:  süresinde biten seçimin sonucu değişmez."""

    def __init__(self, m):
        self.anahtar = _anahtar(m)
        self.sonuc = None
        self.aday = None
        self.bedel = None

    def yarim(self):
        """Süre dolunca dönecek doğrulanmış sonuç ya da None."""
        return self.sonuc or self.aday


@contextlib.contextmanager
def korumali(iptal=None):
    """Bu bağlamdaki seçimler korumalı ve önbellekli ( sunucu uçları ).  iptal:  çağrılınca True
    dönerse arama durur ( ekran isteği bıraktı ) — yoksa yalnız güvenlik süresi."""
    token = _SUNUCU.set(iptal or (lambda: False))
    try:
        yield
    finally:
        _SUNUCU.reset(token)


def _korumali_sec(m, iptal):
    """SUNUCUNUN SEÇİCİSİ:  arama + güvenlik süresi + iptal + önbellek.

      · Güvenlik süresi ( GUVENLIK_SURESI ) ya da iptal ( iptal() True — ekran isteği bıraktı )
        aramayı keser:  yanıt { durum:  "tamamlanmadi" , neden , hata } — sığmaz demez.  DOĞRULANMIŞ
        İSTEK BULUNMUŞSA ( 11 Ara ):  süre iyileştirmede ( kartın beyanı, ince ağırlık ) dolduysa o
        "gereken" döner, yarim "sure" ile — saklanmaz ( _dogrulanmisi_tut ).  2500 kg makine daireli,
        kuyu 2490 × 3160:  129. saniyede derinlik 3340 doğrulanmıştı, ince ağırlık 3290'ı arıyordu;
        240. saniyede "tamamlanmadı — yeniden deneyin" deniyordu ( her denemede aynısı ).
      · ÖNBELLEK:  bütçe saat değil sınama sayısı olduğu için aynı girdinin sonucu hep aynıdır;
        son ONBELLEK_BOYU sonuç saklanır ( geri al, aynı kuyuya dönüş, paketi indirme anında ).
        Yarıda kalan sonuç saklanmaz.  Dönen sonuç kopyadır ( çağıran değiştirebilir ).  Bellekte
        yoksa İŞÇİLER ARASI disk önbelleğine bakılır ( _Onbellek ).
      · MAKİNE DAİRESİ KAPISI ( AYAR_GENEL ) seçimi etkilemez:  kapısız seçim önbellekten alınır
        ( yoksa aranır, kapısız anahtarla saklanır ), kapı ona taşınır — tek sınama.  18 Kas ( yayın
        öncesi denetim ):  önbellek yalnız kapılı anahtara bakıyordu, kapı her sürüklenişte bütün
        arama baştan yapılıyordu ( 800 kg makine daireli örnek:  kapısız önbellekten 0,26 sn, her
        kapı yeri 9,7 sn;  dar kuyuda dakikalar ).

    Saatsiz kipte ( SAATSIZ ) güvenlik süresi yok;  iptal ve önbellek yine çalışır."""
    anahtar = _anahtar(m)
    r = _ONBELLEK.al(anahtar)
    if r is not None:
        return r
    if m.get(KAPI_ARAMASI):
        return _korumali_kapi_aramasi(m, anahtar, iptal)
    kapisiz, kapi = _kapisi_ayri(m)
    if kapi:
        r = _korumali_sec(kapisiz, iptal)
        if r["durum"] == "tamamlanmadi":
            return r
        r = _kapiyi_tasi(r, kapi)
        if not r.get("yarim"):
            _ONBELLEK.koy(anahtar, r)
        return r
    t0 = time.monotonic()
    token = _KORUMA.set((float("inf") if SAATSIZ else t0 + GUVENLIK_SURESI, iptal))
    dogrulanmis = _Dogrulanmis(m)
    token_2 = _DOGRULANMIS.set(dogrulanmis)
    try:
        r = _sec_ham(m)
    except Kesildi as e:
        sure = round(time.monotonic() - t0, 2)
        #  Doğrulanmış istek bulunmuştu ( iyileştirilirken ya da küçültülürken süre doldu ):  o döner,
        #  saklanmaz
        yarim = dogrulanmis.yarim() if e.neden == "sure" else None
        if yarim is not None:
            return {**copy.deepcopy(yarim), "yarim": "sure", "sure": sure}
        return {
            "durum": "tamamlanmadi",
            "neden": e.neden,
            "hata": TAMAMLANMADI[e.neden],
            "sinama": 0,
            "sure": sure,
        }
    finally:
        _DOGRULANMIS.reset(token_2)
        _KORUMA.reset(token)
    _ONBELLEK.koy(anahtar, r)
    return r


def _korumali_kapi_aramasi(m, anahtar, iptal):
    """Düğmenin araması ( KAPI_ARAMASI ) sunucuda:  bugünkü seçim önbellekten ( ekran onu az önce
    gösterdi — çoğunlukla anında ), aynı ailedeki kapılar KENDİ güvenlik süresiyle ( süre dolarsa
    bugünkü sonuç, kapi_aramasi "yarim" — saklanmaz ).  Makine dairesi kapısı sonra taşınır."""
    r0 = _korumali_sec(_bayraksiz(m), iptal)
    if r0["durum"] != "gereken":
        return r0
    kapisiz, kapi = _kapisi_ayri(_bayraksiz(m))
    t0 = time.monotonic()
    token = _KORUMA.set((float("inf") if SAATSIZ else t0 + GUVENLIK_SURESI, iptal))
    try:
        with care_uclari.sinama_onbellegi():
            r = _obur_kapilarla(kapisiz, copy.deepcopy(r0), t0)
    except Kesildi as e:
        return {**r0, "kapi_aramasi": "yarim", "kesildi": e.neden}
    finally:
        _KORUMA.reset(token)
    r = _kapiyi_tasi(r, kapi) if kapi else r
    if r.get("kapi_aramasi") != "yarim" and not r.get("yarim"):
        _ONBELLEK.koy(anahtar, r)
    return r


#  Yarıda kalan aramanın ekrandaki / paketteki sebebi
TAMAMLANMADI = {
    "sure": "asansör araması güvenlik süresinde bitmedi ( sunucu yoğun olabilir ) — yeniden deneyin",
    "iptal": "asansör araması bırakıldı ( girdi değişti )",
}
ONBELLEK_BOYU = 64
#  Disk önbelleğinde en çok bu kadar sonuç ( eskiler silinir;  bir sonuç ~10 – 60 KB )
DISK_ONBELLEK_AZAMI = 2000


class _Onbellek:
    """SEÇİCİNİN ÖNBELLEĞİ:  bellek ( işçinin kendi, son ONBELLEK_BOYU ) + DİSK ( İŞÇİLER ARASI ).

    17 Kas ( yayın öncesi denetim ):  sunucu dört işçiyle çalışır, bellek önbelleği işçi
    başınadır.  "Projeyi indir" Çizimler adımında bulunan asansörü başka bir işçide
    bulamayınca aramayı baştan yapıyordu — kullanıcının 2 asansörlü projesinde paket 48 sn
    ( 23,7 + 24,1 ), dar kuyuda asansör başına dakikalar;  vekil sunucunun zaman aşımı ( 30 –
    60 sn ) indirmeyi düşürürdü.  Sonuç diske de yazılır, öbür işçiler oradan okur.

      · Klasör:  AVAN_SECICI_ONBELLEK ( "kapali":  disk yok ) ya da geçici klasörde
        kullanıcıya özel bir klasör ( yalnız sahibi okur / yazar — 0700 ).
      · PROGRAM DEĞİŞİNCE geçersiz:  alt klasörün adı programın kod imzasıdır ( _kod_imzasi —
        hesap / çizim / tasarım kodu ve hazır asansörler );  eski imzaların klasörleri silinir.
        Aynı imzada sonuç aynıdır ( bütçe deterministik ).
      · Yalnız JSON'a birebir dönüşen sonuç yazılır ( okunan bellektekiyle aynı olsun );  yazım
        atomiktir ( geçici dosya + yeniden adlandırma:  yarım dosya okunmaz );  okunamayan dosya
        yok sayılır ( arama yapılır ).  Disk hatası aramayı durdurmaz:  önbelleksiz devam."""

    def __init__(self):
        self._bellek = collections.OrderedDict()
        self._kilit = threading.Lock()
        self._klasor = None  # None:  henüz kurulmadı;  False:  disk kapalı / kurulamadı

    def __len__(self):
        return len(self._bellek)

    def clear(self):
        """Bellek ve disk ( testler:  yeni arama yapılsın )."""
        with self._kilit:
            self._bellek.clear()
            k = self._disk()
        if k:
            with contextlib.suppress(OSError):
                for ad in os.listdir(k):
                    with contextlib.suppress(OSError):
                        os.remove(os.path.join(k, ad))

    def al(self, anahtar):
        """Saklanan sonucun kopyası ya da None."""
        with self._kilit:
            r = self._bellek.get(anahtar)
            if r is not None:
                self._bellek.move_to_end(anahtar)
                return copy.deepcopy(r)
        r = self._diskten(anahtar)
        if r is not None:
            self._bellege(anahtar, r)
            return copy.deepcopy(r)
        return None

    def koy(self, anahtar, r):
        self._bellege(anahtar, copy.deepcopy(r))
        self._diske(anahtar, r)

    def _bellege(self, anahtar, r):
        with self._kilit:
            self._bellek[anahtar] = r
            while len(self._bellek) > ONBELLEK_BOYU:
                self._bellek.popitem(last=False)

    def _disk(self):
        """Disk klasörü ya da False ( kapalı / kurulamadı ) — ilk kullanımda kurulur.  Klasör
        sonradan silinmişse ( geçici klasör temizliği ) yeniden kurulur:  yoksa işçi yeniden
        başlayana kadar önbelleksiz kalırdı."""
        if self._klasor is None or (self._klasor and not os.path.isdir(self._klasor)):
            self._klasor = _disk_klasoru()
        return self._klasor

    def _yol(self, anahtar):
        k = self._disk()
        return k and os.path.join(k, hashlib.sha256(anahtar.encode("utf-8")).hexdigest() + ".json")

    def _diskten(self, anahtar):
        yol = self._yol(anahtar)
        if not yol:
            return None
        try:
            with open(yol, encoding="utf-8") as f:
                kayit = json.load(f)
        except (OSError, ValueError):
            return None
        #  Özet çakışmasına karşı:  kayıt kendi anahtarını taşır
        if not isinstance(kayit, dict) or kayit.get("anahtar") != anahtar:
            return None
        return kayit.get("sonuc")

    def _diske(self, anahtar, r):
        yol = self._yol(anahtar)
        if not yol:
            return
        try:
            metin = json.dumps({"anahtar": anahtar, "sonuc": r}, ensure_ascii=False)
            if json.loads(metin)["sonuc"] != r:
                return  # JSON'a birebir dönmüyor:  diskten okunan farklı olurdu
            gecici = f"{yol}.{os.getpid()}.{threading.get_ident()}.tmp"
            with open(gecici, "w", encoding="utf-8") as f:
                f.write(metin)
            os.replace(gecici, yol)
            self._buda(os.path.dirname(yol))
        except (OSError, TypeError, ValueError):
            log.warning("seçicinin disk önbelleğine yazılamadı", exc_info=True)
            with contextlib.suppress(OSError, UnboundLocalError):
                os.remove(gecici)

    @staticmethod
    def _buda(k):
        """En çok DISK_ONBELLEK_AZAMI sonuç:  fazlası, en eskiden başlayarak silinir."""
        with os.scandir(k) as it:
            dosyalar = [e for e in it if e.name.endswith(".json")]
        if len(dosyalar) <= DISK_ONBELLEK_AZAMI:
            return
        dosyalar.sort(key=lambda e: e.stat().st_mtime)
        for e in dosyalar[: len(dosyalar) - DISK_ONBELLEK_AZAMI]:
            with contextlib.suppress(OSError):
                os.remove(e.path)


#  İMZANIN KAPSADIĞI:  kod ve veri dosyaları ( KOK'a göre klasörler, türler ) — YAZI TİPLERİ DE:
#  çizimdeki yazının eni yazı tipinden ölçülür ( cizim/pdf — stringWidth );  yazıların yerleşimi ve
#  seçicinin "çizim temiz" kararı ona bağlıdır.  Yazının ölçüsünü ve çizimi kuran kütüphanelerin
#  sürümü de ( _IMZA_KUTUPHANELERI ).
_IMZA_KLASORLERI = ("cizim", "hesap", "tasarim")
_IMZA_TURLERI = (".py", ".json", ".ttf", ".otf")
_IMZA_KUTUPHANELERI = ("reportlab", "ezdxf")


def _imza_hesapla(kok=KOK, veri=None):
    """Programın seçiciyi etkileyen her şeyinin özeti:
      · kod ve veri dosyalarının adları ve içerikleri ( _IMZA_KLASORLERI, _IMZA_TURLERI —
        dogrulama / __pycache__ hariç ) + temel.py;
      · seçicinin YÜKLEDİĞİ hazır asansörler ( veri;  boşsa bu sürecinkiler — _TASLAKLAR,
        _AVAN_PAKETLERI ):  taslakların dosyası kod klasörlerinin DIŞINDA ( on-yuz/src/lib/
        taslaklar.json ) — dosyanın kendisi değil, bu sürecin kullandığı veri özetlenir;
      · kütüphane sürümleri ( _IMZA_KUTUPHANELERI ) ve Python'un ana sürümü.
    Aynı program her işçide aynı imzayı verir.  YENİ BİR VERİ KAYNAĞI ( dosyadan okunan, kod
    klasörlerinin dışında ya da başka türde ) seçiciyi etkiliyorsa buraya eklenmelidir."""
    h = hashlib.sha256()
    yollar_ = [os.path.join(kok, "temel.py")]
    for kl in _IMZA_KLASORLERI:
        for k, dizinler, dosyalar in os.walk(os.path.join(kok, kl)):
            dizinler[:] = sorted(x for x in dizinler if x not in ("__pycache__", "dogrulama"))
            yollar_ += [os.path.join(k, x) for x in sorted(dosyalar) if x.endswith(_IMZA_TURLERI)]
    for yol in yollar_:
        h.update(os.path.relpath(yol, kok).encode("utf-8") + b"\0")
        with open(yol, "rb") as f:
            h.update(f.read())
        h.update(b"\0")
    veri = [_TASLAKLAR, _AVAN_PAKETLERI] if veri is None else veri
    h.update(json.dumps(veri, sort_keys=True, ensure_ascii=False).encode("utf-8") + b"\0")
    for ad in _IMZA_KUTUPHANELERI:
        try:
            surum = importlib.metadata.version(ad)
        except importlib.metadata.PackageNotFoundError:
            surum = "-"
        h.update(f"{ad}={surum}\0".encode())
    h.update(f"python={sys.version_info[0]}.{sys.version_info[1]}".encode())
    return h.hexdigest()[:20]


#  İŞÇİ AÇILIRKEN hesaplanır ( modül yüklenince:  kod ve veri o an yüklenmiştir ).  17 Kas denetimi:
#  eskiden ilk disk kullanımında hesaplanıyor ve taslak verisini, yazı tiplerini, kütüphane
#  sürümlerini KAPSAMIYORDU — yalnız taslaklar.json değişen bir güncellemeden sonra eski hazır
#  asansörle bulunmuş sonuç kullanılırdı ( yanlış pafta, hatasız );  güncelleme dosyaları yerinde
#  değiştirirken eski bir işçi de eski koduyla bulduğu sonucu YENİ imzayla yazabilirdi.
_KOD_IMZASI = _imza_hesapla()


def _kod_imzasi():
    """Bu sürecin kod imzası ( _KOD_IMZASI )."""
    return _KOD_IMZASI


def _disk_klasoru():
    """Disk önbelleğinin bu programa ait klasörü ( kurulur ) ya da False."""
    ayar = os.environ.get("AVAN_SECICI_ONBELLEK", "")
    if ayar.strip().lower() == "kapali":
        return False
    kok = ayar or os.path.join(tempfile.gettempdir(), f"asansor-secici-onbellegi-{_kullanici()}")
    try:
        imza = _kod_imzasi()
        os.makedirs(kok, mode=0o700, exist_ok=True)
        #  Başkasının klasörü ya da herkese açık:  güvenilmez ( içine sonuç konabilir )
        st = os.stat(kok)
        if hasattr(os, "getuid") and (st.st_uid != os.getuid() or st.st_mode & 0o077):
            log.warning("seçicinin disk önbelleği kullanılmıyor:  %s güvenli değil", kok)
            return False
        k = os.path.join(kok, imza)
        os.makedirs(k, mode=0o700, exist_ok=True)
        for ad in os.listdir(kok):
            if ad != imza:
                shutil.rmtree(os.path.join(kok, ad), ignore_errors=True)
        return k
    except OSError:
        log.warning("seçicinin disk önbelleği kurulamadı", exc_info=True)
        return False


def _kullanici():
    return os.getuid() if hasattr(os, "getuid") else (os.environ.get("USERNAME") or "x")


_ONBELLEK = _Onbellek()


def _kapiyi_tasi(r, kapi):
    """Seçilen asansörün makine dairesi kapısı kullanıcının bıraktığı yere ( kapi:  { md_kapi_duvar ,
    md_kapi_konum } ).  Çizim orada da temizse istek o kapıyla döner;  değilse istek ( ve çizim )
    eski kapısıyla kalır, sebep "kapi_reddi"nde ( [ metin ] ) — ekran söyler, ayarı kaldırır."""
    if r.get("durum") != "uygun":
        return r
    v = copy.deepcopy(r["istek"])
    v["proje_geneli"].update(kapi)
    asamalar.asama("kapi")
    cizim, aktif, _hesap, _uygun_degil, _olctu = care_uclari.girdi_durumu(v, 0)
    r["sinama"] = r.get("sinama", 0) + 1
    if aktif and not cizim:
        r["istek"] = v
    else:
        r["kapi_reddi"] = list(cizim.values()) or ["Makine dairesi kapısı oraya konamıyor."]
    return r


def _sec_kapisiz(m):
    """sec — makine dairesi kapısının elle ayarı dışında.

    AVANIN BEYANI ( askı oranı, makine tipi, kapı ):  beyanla kurulamıyorsa ( sığmaz ) paketin kendi
    değerleri denenir, kurulursa "beyan" — kartta seçilecek.  BEYANLA ÖLÇÜ İSTENİYORSA ( 27 Kas,
    K7 — kullanıcı:  "kartta 1:1 önce";  yalnız askı ve makine tipi — BEYAN_ONCE ):  paketin değerleriyle mimarın kuyusuna OLDUĞU GİBİ
    sığıyorsa yine "beyan" önce gelir ( mimarın binası değişmez );  beyanla istenen ölçüler
    secenek'tir ( kosul:  kartın değeri kalırsa ).  Bina taraması ( çare bulucu ) 2:1'e kuyu
    önerince 630 / 450 kg MD'de "kartta 1:1" yerine "kuyu +380" deniyordu."""
    t0 = time.monotonic()
    if m.get(KAPI_ARAMASI):
        #  Düğmenin araması:  bugünkü seçim, ölçü istiyorsa aynı ailedeki öbür kapı tipleri
        return _obur_kapilarla(_bayraksiz(m), _sec_kapisiz(_bayraksiz(m)), t0)
    with care_uclari.dolgunun_durdurdugu() as durdurulan:
        r = _sec(m)
        if r["durum"] == "gereken":
            r = _tek_seferde(m, r, t0)
    r.pop("_nedenler", None)
    _dogrulanmisi_tut(r)
    beyanli = _beyanla(m, r, t0)
    if beyanli is not None:
        return beyanli
    #  Karşı ağırlık dolgu sınırında:  beyandan SONRA — cevap "beyan" ise aranmaz ( _ince_agirlikla )
    if r["durum"] == "gereken" and "agirlik_derinligi" in durdurulan:
        r = _ince_agirlikla(m, r, t0)
    return r


def _dogrulanmisi_tut(r):
    """Korumalı aramada ( _DOGRULANMIS ) doğrulanmış "gereken"in kopyası tutulur:  sonraki adımlar
    ( _beyanla, _ince_agirlikla ) iyileştirmedir, süre orada dolarsa _korumali_sec bunu döndürür
    ( "yarim" ).  "sığmaz" tutulmaz:  kartın beyanı aranmadan sığmaz denmez."""
    tutucu = _DOGRULANMIS.get()
    if tutucu is not None and r["durum"] == "gereken":
        tutucu.sonuc = copy.deepcopy(r)


def _beyanla(m, r, t0):
    """_sec_kapisiz'in beyan denetimi:  beyanla kurulamıyorsa ( sığmaz ) ya da ölçü isteniyorsa
    paketin kendi değerleri denenir.  Kurulursa "beyan" sonucu;  kurulmazsa None ( r'nin sınama
    sayısı ve süresi denemelerle güncellenir )."""
    beyan = {k: _metin(m[k]) for k in BEYAN if m.get(k) not in (None, "")}
    if r["durum"] not in ("sigmaz", "gereken") or not beyan:
        return None
    gerekenle = r["durum"] == "gereken"
    if gerekenle:
        beyan = {k: x for k, x in beyan.items() if k in BEYAN_ONCE}
    taslak = paketler()[(int(_sayi(m["beyan_yuku"])), m.get("mk_yok") in (True, "true"))]
    kendi = {k: taslak["asansor"].get(k) or _metin(alanlar.ALAN[k].varsayilan) for k in beyan}
    farkli = [k for k in beyan if kendi[k] != beyan[k]]
    if not farkli:
        return None
    #  Paketin kendi askısı ( hızlı — çoğunlukla tek sınama ):  o da kurulamıyorsa sebep beyan değil
    denemeler = [farkli] + ([[k] for k in farkli] if len(farkli) > 1 else [])
    bulunan, sinama = None, r["sinama"]
    for i, degisen in enumerate(denemeler):
        #  Tek değişiklik denemeleri:  bulunamazsa hepsini değiştiren öneri kalır
        with asamalar.alt_is("aski"):
            r2 = _sec({**m, **{k: kendi[k] for k in degisen}})
        sinama += r2["sinama"]
        #  Beyanla ölçü isteniyorsa kartın değişikliği ancak mimarın kuyusuna olduğu gibi sığarsa
        if r2["durum"] in (("uygun",) if gerekenle else ("uygun", "gereken")):
            bulunan = degisen
            if i > 0:
                break
        elif i == 0:
            break
    r["sinama"], r["sure"] = sinama, round(time.monotonic() - t0, 2)
    if bulunan is None:
        return None
    sonuc = {
        "durum": "beyan",
        "beyan": [
            {"anahtar": k, "etiket": alanlar.ALAN[k].etiket, "eski": beyan[k], "yeni": kendi[k]}
            for k in bulunan
        ],
        "paket": taslak["kimlik"],
        "sinama": sinama,
        "sure": r["sure"],
    }
    if gerekenle:
        #  kosul:  kartın kalan değerleri [ [ anahtar , değer ] ] — ekranın yazısı avan_cizimi.secim'de
        kosul = [[k, beyan[k]] for k in bulunan]
        sonuc["secenek"] = [{"yerlesim": r.get("yerlesim"), "gereken": r["gereken"], "kosul": kosul}]
    return sonuc


#  KARŞI AĞIRLIK DOLGU SINIRINDA ( 10 Ara — PR #207'nin avan taraması;  kullanıcı:  "Evet, ekle" ):
#  çare bulucu dolguyu sığmaz bırakan inceltmeyi atar ( care_uclari._dolgu_bozulur — gece B/72 ).
#  Eskiden seçici ağırlığı 300'den 166 – 173 mm'ye inceltip dar kuyuya "uygun" diyordu, dolgu
#  427 – 2.222 mm sığmıyordu.  İnceltme atılınca kuyu genişletiliyordu ( 1600 kg MRL, kuyu 2150:
#  2290 istendi ).  Oysa ağırlık dolgunun sığdığı en ince kalınlığa ( 200 ) indirilip kabin rayları
#  arası daraltılınca 2150'ye sığıyor.  İki adım birlikte gerekiyor, çare bulucu her adımda tek ölçü
#  değiştirir.  Dolgu bir inceltmeyi durdurduysa ( care_uclari.dolgunun_durdurdugu ), cevap beyan
#  değilse, sonuç kuyunun planından ölçü istiyorsa ve ağırlık paketinkinden bir ölçü adımından fazla
#  incelebiliyorsa seçim ağırlık o kalınlığa sabitlenerek bir kez daha yapılır ( _ince_agirlikla ).
#  Kalınlık bu adıma yukarı yuvarlanır ( 1600 kg MRL:  198 → 200 ).
DOLGU_ADIMI = 10


def _ince_agirlikla(m, r, t0):
    """r ölçü istiyor ve dolgu ağırlığın inceltilmesini durdurdu:  seçim, ağırlık dolgunun sığdığı
    en ince kalınlığa ( _dolgu_siniri ) sabitlenerek ( elle ayar gibi — ayarlar ) bir kez daha
    yapılır ve doğrulanır ( _tek_seferde ).  Mimarın kuyusuna sığıyorsa ya da daha az ölçü
    istiyorsa ( _bedel ) ve dolgusu gerçekten sığıyorsa ( _dolgu_sigar ) o alınır:  kalınlık
    seçimlerdedir.  Eşitse r kalır ( kalın ağırlık ).  Kalınlığı kullanıcı elle ayarladıysa aranmaz.

    Sınır PAKETİN kalınlığıyla karşılaştırılır, r'ninkiyle değil:  arama ağırlığı küçültmede
    sınıra dek inceltmiş olabilir ( 2500 kg makine daireli, kuyu 2550 × 3050:  300 → 270, derinlik
    3450 istendi );  baştan sınırda başlayan arama başka yoldan gider ( 3380 yetiyor ).

    YALNIZ PLANIN ÖLÇÜSÜ İSTENİYORSA ( KUCULEN ):  ağırlığın kalınlığı planda yer kaplar.  Yalnız kot
    isteniyorsa aranmaz ( 10 Ara — uçtan uca testin vakası, 630 kg MRL, kuyu tavanı +33,40:  ikinci
    arama 37 sn sürüp +33,92 yerine +33,91 buldu, istek CI'da 120 sn'yi aştı ).

    İNCELTME PAYI BİR ÖLÇÜ ADIMINI ( KUCULTME_ADIMI ) GEÇMİYORSA aranmaz ( 10 Ara — kullanıcı:
    "Evet, atla" ):  1250 kg ( 150 → 140, 155 → 150 ) ve 2500 kg MRL ( 300 → 290 ) — ikinci arama
    süreyi iki katına çıkarıyor ( 1250 kg MRL:  48 → 96 sn ), kazanç 0 – 10 mm.

    CEVAP "BEYAN" OLACAKSA aranmaz ( _sec_kapisiz beyanı önce dener — _beyanla;  10 Ara, kullanıcı:
    "Evet, atla ve yaz" ):  orada yalnız beyanla istenen ölçü ( secenek ) küçülüyordu, süre üç katı
    ( 1600 kg MD 2:1 beyanı:  52 → 152 sn, derinlik 2980 yerine 2930;  2000 kg:  67 → 128 sn, 3400
    yerine 3360 ).  Bedeli:  ince ağırlıkla beyanın kuyuya olduğu gibi sığacağı durumda "uygun"
    yerine "beyan" ( kartta paketin değeri — K7'nin sırası );  avan taramasının 581 senaryosunda yok."""
    if "agirlik_derinligi" in ayarlar(m) or not any(g["anahtar"] in KUCULEN for g in r["gereken"]):
        return r
    sinir = _dolgu_siniri(r["istek"])
    if sinir is None:
        return r
    ince, simdiki = sinir
    taslak = paketler()[(int(_sayi(m["beyan_yuku"])), m.get("mk_yok") in (True, "true"))]
    paketin = taslak["asansor"].get("agirlik_derinligi")
    if (_sayi(paketin) if _olcu(paketin) else simdiki) - ince <= KUCULTME_ADIMI:
        return r
    m2 = {**m, "ayar": {**(m.get("ayar") or {}), "agirlik_derinligi": str(ince)}}
    with asamalar.alt_is("agirlik", f"{ince} mm"):
        r2 = _sec(m2)
        r2["sinama"] += r["sinama"]
        if r2["durum"] == "gereken":
            r2 = _tek_seferde(m2, r2, t0)
    sinama = r2["sinama"]
    iyi = r2["durum"] == "uygun" or (
        r2["durum"] == "gereken" and _bedel(r2["gereken"]) < _bedel(r["gereken"])
    )
    if iyi and _dolgu_sigar(r2["istek"]):
        r = {**r2, "secimler": {**(r2.get("secimler") or {}), "agirlik_derinligi": str(ince)}}
        r.pop("_nedenler", None)
    return {**r, "sinama": sinama, "sure": round(time.monotonic() - t0, 2)}


def _dolgu_siniri(v):
    """( dolgunun sığdığı en ince ağırlık kalınlığı , bugünkü ) mm — v'nin hesabından
    ( care_uclari.girdi_durumu dolgusu ):  gereken yükseklik kalınlıkla ters orantılı ( mukavemet
    _dolgu:  Hd = kütle / ( yoğunluk · kalınlık · genişlik ) ).  DOLGU_ADIMI'na yukarı.  Çerçevede
    kalan yükseklik ( Hc ) seçimde değişebilir:  bulunanın dolgusu yine sınanır ( _dolgu_sigar ).
    Ölçülemiyorsa None."""
    d = care_uclari.girdi_durumu(copy.deepcopy(v), 0).dolgu or {}
    if not all(d.get(x) for x in ("Hd", "Hc", "D")):
        return None
    return math.ceil(d["Hd"] * d["D"] / d["Hc"] / DOLGU_ADIMI) * DOLGU_ADIMI, d["D"]


def _dolgu_sigar(v):
    """v'nin karşı ağırlık dolgusu çerçeveye sığıyor mu ( ölçülemiyorsa hayır )."""
    d = care_uclari.girdi_durumu(copy.deepcopy(v), 0).dolgu or {}
    return d.get("Hd") is not None and d.get("Hc") is not None and d["Hd"] <= d["Hc"]


#  AYNI AİLEDE KAPI TİPİ ARAMASI ( 8 Ara — seçici algoritma planı;  kullanıcı:  "düğmeyle isteğe
#  bağlı", "yalnız aynı aile" ):  m'de bu anahtar doğruysa seçim mimardan ölçü isterse kartın kapı
#  ailesindeki öbür tipler ( kanat sayısı, açılış yönü ) de denenir.  Varsayılan seçimde YOK:  ölçümde
#  23 senaryoda 6 iyileşme, 0 kötüleşme ama ölçü isteyen seçimde süre × 5 ( ortanca ), en uzun 245 sn
#  ( cikti/devir/SECICI_ALGORITMA_PLANI.md ).  Trafik hesabı yalnız aileyi kullanır:  aile değişmez.
KAPI_ARAMASI = "kapi_aramasi"


def _bayraksiz(m):
    return {k: v for k, v in m.items() if k != KAPI_ARAMASI}


def _kapi_ozellik(k):
    """( aile , kanat sayısı , açılış yönü ) — kapı sırası için."""
    kanat = 4 if "4 Kanat" in k else 3 if "3 Kanat" in k else 2
    yon = "Sağ" if "Sağ" in k else "Sol" if "Sol" in k else "-"
    return kapi_ailesi(k), kanat, yon


def aile_kapilari(kapi):
    """kapi'nın ailesindeki kat kapısı tipleri, kapi'ya en yakın önce:  kendisi, yalnız açılış
    yönü farklı, kanat sayısı farklı ( elle açılanda boş — aranmaz )."""
    aile, k0, y0 = _kapi_ozellik(kapi or "")
    if aile in (None, "Manuel"):
        return []
    kapilar = [k for k in alanlar.ALAN["kat_kapisi_tipi"].secenekler if kapi_ailesi(k) == aile]

    def anahtar(k):
        _a, kn, y = _kapi_ozellik(k)
        return (k != kapi, kn != k0, y != y0, kapilar.index(k))

    return sorted(kapilar, key=anahtar)


def _obur_kapilarla(m, r, t0):
    """ÖLÇÜ İSTENİYORSA AYNI AİLEDEKİ ÖBÜR KAPI TİPLERİ ( KAPI_ARAMASI ):  r ( bugünkü seçimin
    sonucu — doğrulanmış ) "gereken"se kartın kapısının ( m'nin beyanı, yoksa paketinki ) ailesindeki
    öbür tipler kilitli denenir ( sinir:  r'nin isteği — tek ölçülüyse küçültme önce sınırın altını
    dener ).  Mimarın kuyusuna OLDUĞU GİBİ sığan ilk tip seçilir;  yoksa daha az isteyenler küçükten
    büyüğe O KAPIYLA doğrulanır ( _tek_seferde — kart o kapıyı alınca seçici aynı sonucu bulur ).
    Eşitse ya da hiçbiri geçemiyorsa r kalır:  sonuç bugünkünden kötü olamaz.

    Sonuçta kapi_aramasi:  "bulundu" ( kapi_tipi_secimi:  karta yazılacak tip ) · "yok" · "yarim"
    ( güvenlik süresi bu aşamada doldu — r döner ).  r "gereken" değilse aranmaz ( r aynen )."""
    if r["durum"] != "gereken":
        return r
    taslak = paketler()[(int(_sayi(m["beyan_yuku"])), m.get("mk_yok") in (True, "true"))]
    kart = m.get("kat_kapisi_tipi") or taslak["asansor"].get("kat_kapisi_tipi")
    simdiki = ((r.get("istek") or {}).get("asansorler") or [{}])[0].get("kat_kapisi_tipi") or kart
    sinir = _bedel(r["gereken"])
    sinama, adaylar = r["sinama"], []

    def bitti(x, durum, **ek):
        return {**x, "sinama": sinama, "sure": round(time.monotonic() - t0, 2), "kapi_aramasi": durum, **ek}

    try:
        #  Her kapının araması alt iş:  ekranda denenen tip görünür ( içindeki aşamalar değil )
        for k in aile_kapilari(kart):
            if k == simdiki:
                continue
            with asamalar.alt_is("kapi_tipi", k):
                r2 = _sec({**m, "kat_kapisi_tipi": k}, sinir=sinir)
            sinama += r2["sinama"]
            if r2["durum"] == "uygun":
                r2.pop("_nedenler", None)
                return bitti(r2, "bulundu", kapi_tipi_secimi=k)
            if r2["durum"] == "gereken" and _bedel(r2["gereken"]) < sinir:
                adaylar.append((_bedel(r2["gereken"]), len(adaylar), k, r2))
        for _b, _i, k, r2 in sorted(adaylar, key=lambda x: x[:2]):
            with asamalar.alt_is("dogrulama", k):
                aday = _tek_seferde({**m, "kat_kapisi_tipi": k}, {**r2, "sinama": sinama}, t0)
            sinama = aday["sinama"]
            if aday["durum"] == "gereken" and _bedel(aday["gereken"]) < sinir:
                return bitti(aday, "bulundu", kapi_tipi_secimi=k)
    except Kesildi as e:
        if e.neden != "sure":
            raise
        return bitti(r, "yarim")
    return bitti(r, "yok")


#  İstenen ölçüyle yeniden seçim en çok bu kadar kez ( _tek_seferde ).  30 Kas ( gece B/84:  2500 kg,
#  kuyu dibi -1,14 → -1,31 isteniyor, -1,31 girilince -1,32;  üçüncü turda oturuyor ):  2 → 3
AZAMI_YENIDEN = 3


def _dogrula(m, r):
    """İstenen ölçülerle seçim bir kez daha ( _tek_seferde ):  yine ölçü isteniyorsa o ölçü de
    listeye girer ( mimarın ilk değerinden ), en çok AZAMI_YENIDEN kez.  Döner ( sonuç , son
    yeniden seçim ) — sonuç r'nin kopyası;  yeniden seçim "gereken" kaldıysa onun alanlarıyla."""
    ilk = {g["anahtar"]: g["eski"] for g in r["gereken"]}
    r2 = None
    for _tur in range(AZAMI_YENIDEN):
        m2 = dict(m)
        for g in r["gereken"]:
            m2[g["anahtar"]] = g["yeni"] if isinstance(g["yeni"], str) else int(round(g["yeni"]))
        with asamalar.alt_is("dogrulama"):
            r2 = _sec(m2, taban=m)
        r = {**r, "sinama": r["sinama"] + r2["sinama"]}
        if r2["durum"] != "gereken":
            break
        #  Yine ölçü isteniyor:  önceki istekler geçerli kalır, yenileri eklenir / büyür
        yeni = {g["anahtar"]: g for g in r["gereken"]}
        for g in r2["gereken"]:
            ilk.setdefault(g["anahtar"], g["eski"])
            yeni[g["anahtar"]] = {**g, "eski": ilk[g["anahtar"]]}
        r = {**r2, "gereken": list(yeni.values()), "sinama": r["sinama"], "_nedenler": r.get("_nedenler")}
    return r, r2


def _tek_seferde(m, r, t0):
    """MİMARA SÖYLENEN ÖLÇÜ TEK SEFERDE YETER ( 14 Kas — tarama:  1250 kg makine dairelide
    "kuyu genişliği 2020" isteniyor, 2020 girilince bu kez 2030 isteniyordu ).  Küçültme
    ( _kucult ) temiz bir yerleşim bulur;  ama mimar o ölçüyü girince seçim baştan yapılır ve
    aynı yerleşime varmayabilir.  İstenen ölçülerle seçim burada bir kez daha yapılır ( _dogrula ).

    DOĞRULANMAYAN İSTEK SÖYLENMEZ ( 11 Ara — gece B/51, B/244;  kullanıcı:  "bir yeri düzeltirken bir
    yeri bozmayalım" ):  yeniden seçim "sığmaz" derse ya da AZAMI_YENIDEN turda yine ölçü isterse
    istek doğrulanmamıştır.  Doğrulanan seçenek ( öbür yerleşim ) varsa o sonuç olur;  yoksa sonuç
    "sığmaz" ( _dogrulanmayan ) — _sec_kapisiz kartın beyanını dener.  Eskiden o ana dek bulunan
    kalıyordu:  630 kg makine daireli 2:1, kuyu 1590 × 1810:  genişlik 2010 ( + kotlar ) istendi,
    girilince 2:1 kurulmadı ( yeniden seçim "sığmaz";  küçültme bulduğu düzeni seçimleri kilitli
    daraltıyor, baştan seçim o düzene varmıyor ) ve seçici bu kez "kartta 1:1" dedi.  2250 × 1550'de
    istek her turda ~380 mm büyüdü ( 2630 → 3010 → 3390 → 3770 — genişlik halatın kasnaktan inişini
    düzeltmez ).

    SEÇENEK DE DOĞRULANIR ( 27 Kas ):  öbür yerleşimin isteği ( secenek ) doğrulanmış seçilenden
    küçükse ( seçilen doğrulanmadıysa her zaman ) o da doğrulanır;  doğrulanmış istekleri küçük olan
    ( _bedel ) sonuç olur.  İlk aramada 630 kg 1600 × 1600'de arka tek ölçü ( derinlik +345 ) görünüp
    yanın iki ölçüsüne ( +210 ) yeğ tutuluyordu;  doğrulanınca arka genişlik de istedi ( +355 ).
    Doğrulanamayan seçenek de söylenmez ( secenek'ten düşer ).

    DENENEN ve SEÇENEK:  kullanılmayan yerleşimin sorunları ilk seçimdekidir — mimarın bugünkü
    ölçüleriyle ( _nedenler );  sonucun yerleşimi ikisinden de çıkar."""
    sonuc, r2 = _dogrula(m, r)
    dogru = _dogrulandi(r2)
    secenek, tutmayan = list(r.get("secenek") or []), []
    for x in r.get("secenek") or []:
        if dogru and _bedel(x["gereken"]) >= _bedel(sonuc["gereken"]):
            continue
        aday, a2 = _dogrula(
            m, {**r, "gereken": x["gereken"], "yerlesim": x["yerlesim"], "sinama": sonuc["sinama"]}
        )
        sonuc["sinama"] = aday["sinama"]
        if not _dogrulandi(a2):
            tutmayan.append(x["yerlesim"])
            continue
        #  İstek seçeneğin yerleşimininki:  doğrulayan seçimden — seçimleri ve açık ürün bölümleri
        #  de onunki ( 30 Kas, gece B/169:  istek arka yerleşimin, açık bölümler yanınkiydi —
        #  hesapta düşen makine konstrüksiyonu ekranda söylenmiyordu )
        for k in ("istek", "secimler", "acik_bolumler"):
            aday[k] = a2[k]
        if not dogru or _bedel(aday["gereken"]) < _bedel(sonuc["gereken"]):
            secenek = [{"yerlesim": sonuc.get("yerlesim"), "gereken": sonuc["gereken"]}] if dogru else []
            sonuc, dogru = aday, True
    if not dogru:
        sonuc = _dogrulanmayan(r, sonuc, r2)
    yer = sonuc.get("yerlesim")
    nedenler = sonuc.pop("_nedenler", None) or r.get("_nedenler") or {}
    sonuc["denenen"] = [{"yerlesim": k, "nedenler": v} for k, v in nedenler.items() if k != yer and v]
    sonuc["secenek"] = [x for x in secenek if x["yerlesim"] != yer and x["yerlesim"] not in tutmayan]
    sonuc["sure"] = round(time.monotonic() - t0, 2)
    return sonuc


def _dogrulandi(r2):
    """İstenen ölçülerle son yeniden seçim ( _dogrula ) ölçü istemeden kuruldu mu."""
    return r2 is not None and r2["durum"] == "uygun"


def _dogrulanmayan(r, sonuc, r2):
    """Doğrulanmayan isteğin yerine "sığmaz" ( _tek_seferde ):  yerleşimi isteğinki;  sebebi istenen
    ölçülerdeki yeniden seçimin engeli ( "sığmaz"ın nedenleri ya da yine istediği ölçülerin sebepleri ),
    o yoksa mimarın ölçülerindeki sorunlar ( _nedenler )."""
    yer = sonuc.get("yerlesim") or r.get("yerlesim")
    if r2 is not None and r2["durum"] == "sigmaz":
        sebep = list(r2.get("nedenler") or [])
    else:
        sebep = list(dict.fromkeys(g["sebep"] for g in (r2 or {}).get("gereken") or [] if g.get("sebep")))
    nedenler = r.get("_nedenler") or {}
    atilan = ("gereken", "istek", "secimler", "acik_bolumler", "secenek", "denenen", "_nedenler")
    return {
        **{k: v for k, v in r.items() if k not in atilan},
        "durum": "sigmaz",
        "sinama": sonuc["sinama"],
        "yerlesim": yer,
        "nedenler": sebep or list(nedenler.get(yer) or []),
        "_nedenler": nedenler,
    }


def _on_denetim(m):
    """Aramasız sonuç:  ( durum , alanlar ) — mimari eksik, bu hızda / yükte hazır asansör yok,
    kartın kabini standarda uymuyor — ya da None ( seçici arar ).  _sec ve aranacak_mi aynı
    kuralı kullanır."""
    eksik = [k for k in ZORUNLU if m.get(k) in (None, "")]
    mk_yok = m.get("mk_yok") in (True, "true")
    if not mk_yok and m.get("md_zemini_kotu") in (None, ""):
        eksik.append("md_zemini_kotu")
    if eksik:
        return "eksik", {"eksik": eksik}
    #  Avanın hız listesinde olup uygulamanın listesinde olmayan hızlar ( 1,75 · 3,5 m/s ):
    #  çizim çıkmaz ( kullanıcı kararı, 14 Kas ) — eskiden "geçersiz seçim" hatası görünüyordu
    hizlar = alanlar.ALAN["beyan_hizi"].secenekler
    if not any(_sayili(x) and _sayi(x) == _sayi(m["beyan_hizi"]) for x in hizlar):
        return "paket_yok", {"hiz": True, "hizlar": [x for x in hizlar if _sayili(x)]}
    if (int(_sayi(m["beyan_yuku"])), mk_yok) not in paketler():
        return "paket_yok", {}
    #  Kartın kabini standarda uymuyor ( kabin_nedenleri ):  aranmaz — o kabinle uygulamanın hesabı
    #  ( kabin alanı ) ya da pafta ( kişi ) çelişir.  Kartta paketin kabini seçilince aranır.
    taslak = paketler()[(int(_sayi(m["beyan_yuku"])), mk_yok)]
    nedenler = kabin_nedenleri(taslak, m)
    if nedenler:
        k = kabin(taslak, m)
        beyan = [
            {
                "anahtar": x,
                "etiket": alanlar.ALAN[x].etiket,
                "eski": _metin(k[x]),
                "yeni": taslak["asansor"][x],
            }
            for x in KABIN
            if k[x] != _sayi(taslak["asansor"][x])
        ]
        return "beyan", {
            "beyan_turu": "kabin",
            "beyan": beyan,
            "nedenler": nedenler,
            "paket": taslak["kimlik"],
        }
    return None


def aranacak_mi(m):
    """Sunucunun seçicisi ( korumali ) bu girdi için ŞİMDİ arama yapacak mı:  önbellekte ( bellek
    ya da disk ) sonucu yok ve aramasız bir sonucu da yok ( _on_denetim ).  Arama yapmaz — paketin
    "henüz aranmadı" sorusu için ( 17 Kas )."""
    if _on_denetim(m) is not None or _ONBELLEK.al(_anahtar(m)) is not None:
        return False
    #  Kapısız seçimi hazırsa kapı yalnız taşınır ( tek sınama — _korumali_sec ):  arama değildir
    kapisiz, kapi = _kapisi_ayri(m)
    return not kapi or _ONBELLEK.al(_anahtar(kapisiz)) is None


def _sec(m, taban=None, sinir=None, kucult=True):
    """_sec_ic — "uygun" kararı önbellekten ( _UYGUN_ONBELLEGI:  bulunan "uygun" yeniden kurulmaz )."""
    onbellek = _UYGUN_ONBELLEGI.get()
    if onbellek is None:
        return _sec_ic(m, taban, sinir, kucult)
    anahtar = _anahtar(m)
    if onbellek.get(anahtar) is not None:
        return {**copy.deepcopy(onbellek[anahtar]), "sinama": 0, "sure": 0.0}
    r = _sec_ic(m, taban, sinir, kucult)
    if r["durum"] in ("uygun", "gereken", "sigmaz"):
        onbellek[anahtar] = copy.deepcopy(r) if r["durum"] == "uygun" else None
    return r


def _sec_ic(m, taban=None, sinir=None, kucult=True):
    """sec'in bir denemesi:  m'nin beyanı ( varsa ) değiştirilmeden.  taban:  yerleşimler
    karşılaştırılırken isteğin ölçüldüğü mimari ( _tek_seferde — mimarın ilk ölçüleri );  yoksa m.
    sinir:  geçilmesi gereken istek ( _bedel — _obur_kapilarla;  _sinirla_kucult ).  kucult False:
    istenen ölçüler küçültülmez ( _uygun_mu — yalnız "uygun" mu sorulur;  karar aynıdır )."""
    t0 = time.monotonic()
    sina = _Sinayici()

    def son(durum, **ek):
        return {"durum": durum, "sinama": sina.sayi, "sure": round(time.monotonic() - t0, 2), **ek}

    on = _on_denetim(m)
    if on is not None:
        durum, ek = on
        return son(durum, **ek)
    mk_yok = m.get("mk_yok") in (True, "true")
    taslak = paketler()[(int(_sayi(m["beyan_yuku"])), mk_yok)]
    asamalar.asama(
        "paket",
        f"{int(_sayi(m['beyan_yuku']))} kg · {'makine dairesiz' if mk_yok else 'makine daireli'} · "
        f"{_etkin_aski(taslak, m)}:1",
    )
    kucuk = _kucuk_oda(taslak, m)
    if kucuk:
        return _kucuk_odada(taslak, m, kucuk)
    sina.oda = _oda_kurali(taslak, m)
    sina.ayar = ayarlar(m)

    def yerlesim(adaylar, kucult=kucult):
        """Adayları sırayla dener:  olduğu gibi temiz olan → uyarlananlar.  Döner
        ( "uygun" | "gereken" | "sigmaz" , sonucun alanları ).  kucult:  mimardan istenecek ölçüler
        en küçüğe indirilir ( _kucult ) — "gereken"i kullanılmayacak yerleşimde gereksiz."""
        kalan = []
        for ek in adaylar:
            if not sina.var():
                break
            v = _istek(taslak, m, ek)
            d = sina(v)
            secilen = dict(ek)
            if d["bolum"]:
                v, d, s = _urun_ara(v, d, sina)
                secilen.update(s)
            if d["temiz"]:
                return "uygun", dict(istek=v, secimler=secilen, acik_bolumler=d["bolum"])
            kalan.append((v, d, secilen, ek))
        #  Hiçbiri olduğu gibi temiz değil:  adaylar sırayla uyarlanır
        kilit = m.get("kat_kapisi_tipi") not in (None, "")
        buyutuldu, engel = [], []
        #  Önce yerleşim adımları, olmadıysa aynı aday önce mimardan istenecek ölçüyle ( _oneri_sec )
        for bina_once in (False, True):
            asamalar.asama("olcu" if bina_once else "uyarlama")
            for v, d, secilen, ek in kalan:
                #  Kuyu paketinkinden küçükse çare aranmaz:  paketin ölçüsünden başlanır ( o ölçüde
                #  doğrulanmıştır ), aşağıda en küçüğe indirilir.  Bir kez:  ilk yan adayında
                once = []
                if not bina_once and not buyutuldu and ek.get("agirlik_yeri") != "Arka":
                    buyutuldu.append(True)
                    buyuk = _paket_olcusunde(taslak, m, ek, sina)
                    #  Önce mimarın kuyusunda, yalnız yerleşimle ( kaçıklıklar ):  sığıyorsa ölçü istenmez.
                    #  KUYU PAKETİNKİNDEN KÜÇÜK DEĞİLSE DE ( 7 Ara gece B/127 ):  bu adım yalnız dar kuyuda
                    #  vardı;  2000 kg MRL 2420'de ağırlığı inceltip ray – kapı arasını büyüterek sığıyor,
                    #  100 mm geniş ( paketinkinden geniş ) kuyuda uyarlama yeni sorun açmayan kuyu
                    #  genişliğini ( 2788 ) yeni sorun açan ağırlık inceltmeden önce seçiyordu
                    v1, d1, s1, _g = _uyarla(v, d, sina, kilit, yalniz_yerlesim=True)
                    if d1["temiz"]:
                        v, d, secilen = v1, d1, {**secilen, **s1}
                    elif buyuk:
                        v, d, secilen, once = buyuk
                v2, d2, s, gereken = _uyarla(v, d, sina, kilit, bina_once)
                #  Uyarlama aynı ölçüyü bir daha büyüttüyse tek satır:  mimarın değeri → son değer
                for g in gereken:
                    ilk = next((x for x in once if x["anahtar"] == g["anahtar"]), None)
                    if ilk:
                        g["eski"] = ilk["eski"]
                gereken = [x for x in once if x["anahtar"] not in {g["anahtar"] for g in gereken}] + gereken
                if d2["temiz"]:
                    secilen = {**secilen, **s}
                    bekleyen = None
                    if gereken and kucult:
                        v2, d2, gereken, secilen, bekleyen = _yerlesimde_kucult(
                            m, (v2, d2, gereken, secilen), sina, taslak, kilit, sinir
                        )
                    #  Uyarlama yerleşimi değiştirdi:  ürün bölümleri bir kez daha aranır ( sıkı )
                    if d2["bolum"]:
                        v2, d2, s = _urun_ara(v2, d2, sina)
                        secilen.update(s)
                    ortak = dict(istek=v2, secimler=secilen, acik_bolumler=d2["bolum"])
                    if not gereken:
                        return "uygun", ortak
                    #  Mimarın ölçülerindeki sorunlar ( ilk aday ):  bu yerleşim kullanılmazsa
                    #  "denenen"de söylenir
                    return "gereken", dict(
                        gereken=gereken, _mimarda=_nedenler(kalan[0][1]), _kucult=bekleyen, **ortak
                    )
                #  GERÇEK ENGEL ( 4 Ara, gece B/155 ):  mimarın kuyusunda, seçicinin kendi adımları
                #  ( ray arası, ağırlık derinliği … ) denendikten sonra kalan sorun.  Sığmayan yerleşim
                #  kullanılmazsa "denenen"de, sonuç "sığmaz"sa sebebinde bu söylenir ( _yerlesimler ):
                #  ilk adayın ham sorunları ( ray – duvar 6 mm, 50 mm açıklık, kanat cebi ) seçicinin
                #  kendi çözdükleriydi, asıl engel kabin üstü kasnağının korkuluğun yolunu kesmesiydi.
                #  Kuyu büyütülmüşse ( gereken ) ya da arama bütçesi bittiyse ham sorunlar kalır.
                if not engel and not gereken and sina.var():
                    engel = _nedenler(d2)
        _v, d, _s, _ek = kalan[0]
        return "sigmaz", dict(nedenler=_nedenler(d), _engel=engel)

    #  YERLEŞİM ADAYLARI.  Yan:  kabin ağırlığın yanında ( ölçülen çare ), sonra pakette olduğu
    #  gibi.  Arka ( kullanıcı kararı 14 Kas ):  dar ve derin kuyu.  Hangisi önce ( _once_arka ):
    #  makine daireli 1:1 askıda arka, öbürlerinde yan ( kullanıcı, 13 Kas ).  Sıra:  ilki uygun →
    #  ikincisi uygun → ilki ( mimardan istenecek ) → ikincisi ( mimardan istenecek ) → sığmaz;
    #  mimarın bugünkü kuyusuna sığan yerleşim, mimardan ölçü istemekten önce gelir ( benim yorumum ).
    kay = _kaydirma(taslak, m)
    yan = ([{"kabin_yana_kaciklik": round(kay)}] if kay is not None else []) + [{}]
    arka = _arka_adayi(taslak, m)
    sira = [yan] if arka is None else ([[arka], yan] if _once_arka(taslak, m) else [yan, [arka]])

    def yer(adaylar):
        return "ağırlık arkada" if adaylar[0] is arka else "ağırlık yanda"

    durum, alanlar_ = _yerlesimler([(yer(x), x) for x in sira], yerlesim, sina, m, taban or m)
    return son(durum, paket=taslak["kimlik"], **alanlar_)


def _yerlesimler(sira, yerlesim, sina, m=None, taban=None):
    """Yerleşimler sırayla ( _sec.yerlesim ):  ilki uygunsa o;  değilse ikincisi de denenir.  sira:
    [ ( ad , adaylar ) ].  Döner ( durum , alanlar ) — "uygun" olmayanda yerlesim ( sonucun adı ),
    denenen ( kullanılmayan yerleşimin mimarın ölçülerindeki sorunları ) ve secenek ( kullanılmayan
    yerleşim de ölçü istiyorsa onun istediği — ekran "ya da" der ).

    İKİSİ DE ÖLÇÜ İSTERSE ( 27 Kas — seçici doğruluk planı Adım 4, K2 ):  ikisi de küçültülür, daha
    az ölçü isteyen, eşitse toplam artışı küçük olan, o da eşitse sıradaki ilk seçilir ( _bedel ).
    24 Kas'tan beri ikincinin isteği küçültülmeden atılıyordu ( süre ):  1000 kg MRL 1550 × 3050'de
    yan 1850 istendi, arka 1650'de uygundu.  Bedel MİMARIN İLK ÖLÇÜLERİNE ( taban ) göre:  istenen
    ölçüyle yeniden seçimde ( _tek_seferde ) m büyütülmüştür — m'ye göre ölçülünce öbür yerleşim
    ucuz görünüp seçiliyordu ( 630 kg 1600 × 1600:  yan +210 yerine arka +355 ).

    m / taban verilmezse ( testler ) istek kendi eskisine göre ölçülür."""
    (ad, ilk), *kalan = sira
    asamalar.asama("yerlesim", ad)
    durum, alanlar_ = yerlesim(ilk)
    denenen, secenek = [], []
    if durum != "uygun" and kalan:
        ikinci, adaylar = kalan[0]
        sina.kalan = AZAMI_SINAMA
        asamalar.asama("yerlesim", ikinci)
        durum_2, alanlar_2 = yerlesim(adaylar)
        #  Ölçü isteyenin en küçüğe inmesi ( _istegi_kucult ) karşılaştırmadan önce — öbürü uygunsa
        #  istek kullanılmaz, yapılmaz.  Ağırlık başka yere geçtiyse yerleşimin adı da
        if durum_2 != "uygun":
            _kucultmeyi_bitir(alanlar_)
            _kucultmeyi_bitir(alanlar_2)
            ad = alanlar_.pop("_yerlesim", ad)
            ikinci = alanlar_2.pop("_yerlesim", ikinci)
        if durum_2 == "uygun" or (
            durum_2 == "gereken"
            and (
                durum == "sigmaz"
                or _bedel(alanlar_2["gereken"], m, taban) < _bedel(alanlar_["gereken"], m, taban)
            )
        ):
            ad, ikinci = ikinci, ad
            durum, alanlar_, durum_2, alanlar_2 = durum_2, alanlar_2, durum, alanlar_
        #  KULLANILMAYAN YERLEŞİM ( 27 Kas ):  mimarın ölçülerinde neden olmadığı ve — o da ölçü
        #  istiyorsa — istediği ( ekran söyler ).  Sığmıyorsa gerçek engeli ( _engel — 4 Ara )
        neden = _mimardaki(alanlar_2)
        if durum != "uygun" and neden:
            denenen.append({"yerlesim": ikinci, "nedenler": neden})
        if durum != "uygun" and durum_2 == "gereken":
            secenek.append({"yerlesim": ikinci, "gereken": alanlar_2["gereken"]})
    else:
        _kucultmeyi_bitir(alanlar_)
        ad = alanlar_.pop("_yerlesim", ad)
    if durum != "uygun":
        #  SIĞMAZ SONUCUNUN SEBEBİ ( 4 Ara ):  ekranın kırmızı kutusu ( "Bu kuyuya asansör sığmıyor
        #  — Sebepler" ) ve paketin notu ilk adayın ham sorunlarını söylüyordu — seçicinin kendi
        #  çözdüklerini ( B/155:  ray – duvar 6 mm, 50 mm açıklık, kanat cebi;  asıl engel kasnak –
        #  korkuluk ).  Sebep de "denenen" gibi adımlardan sonra kalan gerçek engel;  o yoksa
        #  ( kuyu büyütüldü, arama bütçesi bitti ) ham sorunlar
        if durum == "sigmaz" and alanlar_.get("_engel"):
            alanlar_["nedenler"] = alanlar_["_engel"]
        #  Her yerleşimin mimarın ölçülerindeki sebepleri ( _tek_seferde seçeneğe geçerse denenen
        #  öbürününkiyle yeniden kurulur;  sonda atılır — _sec_kapisiz )
        nedenler = {ad: _mimardaki(alanlar_)}
        nedenler.update({x["yerlesim"]: x["nedenler"] for x in denenen})
        alanlar_.update(yerlesim=ad, denenen=denenen, secenek=secenek, _nedenler=nedenler)
    alanlar_.pop("_mimarda", None)
    alanlar_.pop("_engel", None)
    alanlar_.pop("_kucult", None)
    return durum, alanlar_


def _mimardaki(alanlar_):
    """Bir yerleşimin mimarın ölçülerinde neden olmadığı ( yerlesim'in sonucundan ):  ölçü
    istiyorsa ilk adayın sorunları ( _mimarda ), sığmıyorsa seçicinin adımlarından sonra kalan
    gerçek engel ( _engel ), o da yoksa ilk adayın sorunları ( nedenler )."""
    return alanlar_.get("_mimarda") or alanlar_.get("_engel") or alanlar_.get("nedenler")


def _mm(x, kot=False):
    """Ölçü ( mm ) ya da kot ( metre — metin ya da sayı ) → mm;  okunamazsa None."""
    if kot:
        mm, _h = katlar.kot_oku(x if isinstance(x, str) else katlar.kot_metni(round(float(x) * 1000)))
        return mm
    return _sayi(x)


def _bedel(gereken, m=None, taban=None):
    """İki yerleşimin isteğini karşılaştırma ( K2 ):  ( değişen ölçü sayısı , toplam artış mm ) —
    mimarın ilk ölçülerine ( taban ) göre:  sonuç ölçüleri m'dekiler, istenenlerle değişmiş;  m'nin
    tabandan farkı ( önceki turda istenen ) da sayılır.  m / taban yoksa isteğin kendi eskisine göre."""
    son = {g["anahtar"]: g["yeni"] for g in gereken}
    ilk = {g["anahtar"]: g["eski"] for g in gereken}
    if m is not None and taban is not None:
        for k in set(m) | set(taban):
            if k not in son and m.get(k) != taban.get(k) and _mm(m.get(k), k in KOTLAR) is not None:
                son[k] = m[k]
        ilk = {k: taban.get(k, ilk.get(k)) for k in son}
    artis = []
    for k, y in son.items():
        a, b = _mm(y, k in KOTLAR), _mm(ilk.get(k), k in KOTLAR)
        artis.append(abs(a - b) if a is not None and b is not None else float("inf"))
    return sum(1 for x in artis if x > 0), sum(artis)


def _nedenler(d):
    """Sınamanın ( _Sinayici ) sorunları, metin listesi:  çizimin, hesabın ( çizimde aynı
    sorun yoksa — hesap çoğu kez çizimin sebebiyle durur );  geçmeyen avan bölümü
    "bölüm:<kimlik>" ( uç ekrandaki adına çevirir ).  27 Kas'a dek hesabınki KİMLİK
    biçimiyle ( sayılar "#", ilk iki noktadan sonrası yok ) ve çizimdekinin ikinci kopyası
    olarak ekrana gidiyordu ( "Kabin rayı sol duvara # mm giriyor" )."""
    hesap = d.get("hesap_metni") or {}
    metinler = list(d["cizim"].values()) + [hesap.get(k, k) for k in d["hesap"] if k not in d["cizim"]]
    return list(dict.fromkeys(metinler)) + [f"bölüm:{b}" for b in d["engel"]]


def _kucuk_oda(taslak, m):
    """Mimarın makine dairesinin hazır asansörünkinden küçük ölçüleri → { alan:  hazır asansörünki }."""
    pg = taslak["proje_geneli"]
    if m.get("mk_yok") in (True, "true"):
        return {}
    return {
        k: pg[k] for k in ODA_KUYU if m.get(k) not in (None, "") and k in pg and _sayi(m[k]) < _sayi(pg[k])
    }


def _kucuk_odada(taslak, m, kucuk):
    """MAKİNE DAİRESİ ( 13 Kas ):  mimarın odası hazır asansörünkinden küçük.  Çare bulucu oda
    ölçüsü önermez;  küçük odada asansör "sığmaz" çıkıyor, sebep olarak da kuyu gösteriliyordu.
    Asansör önce hazır asansörün odasıyla seçilir ( o ölçüde doğrulanmıştır ), sonra mimarın
    odasına konur:  olduğu gibi ya da bir – iki yerleşim adımıyla ( pano / kapı duvarı ) temizse
    oda yetiyordur;  değilse odanın ölçüsü de mimardan istenir, en küçüğe indirilerek
    ( _kucult — yalnız sınama ).  Döner _sec'in sonucu."""
    t0 = time.monotonic()
    r = _sec({**m, **kucuk})
    if r["durum"] not in ("uygun", "gereken"):
        return r
    asamalar.asama("oda")
    sina = _Sinayici()
    sina.ayar = ayarlar(m)
    buyuk = r["istek"]
    v = buyuk
    for k in kucuk:
        v = care_uclari.girdi_yaz(v, 0, k, _metin(m[k]))
    d = sina(v)
    secilen = {}
    if not d["temiz"] and d["cizim"]:
        v, d, secilen, _g = _uyarla(v, d, sina, yalniz_yerlesim=True, adim=2)
    gereken = []
    if not d["temiz"]:
        d = sina(buyuk)
        gereken = [
            {
                "anahtar": k,
                "etiket": alanlar.ALAN[k].etiket,
                "eski": _metin(m[k]),
                "yeni": _sayi(x),
                "sebep": "Makine ve kumanda panosu daha küçük makine dairesine sığmıyor.",
            }
            for k, x in kucuk.items()
        ]
        v, d, gereken = _kucult(buyuk, d, gereken, sina, taslak, anahtarlar=tuple(ODA_KUYU))
        secilen = {}
    gereken = r.get("gereken", []) + gereken
    return {
        **r,
        "durum": "gereken" if gereken else "uygun",
        **({"gereken": gereken} if gereken else {}),
        "istek": v,
        "secimler": {**r["secimler"], **secilen},
        "acik_bolumler": d["bolum"],
        "sinama": r["sinama"] + sina.sayi,
        "sure": round(time.monotonic() - t0, 2),
    }


def _etkin_aski(taslak, m):
    """Asansörün askı oranı ( "1" | "2" ):  avanın beyanı, yoksa paketinki, yoksa formun varsayılanı."""
    aski = (
        m.get("aski_orani") if m.get("aski_orani") not in (None, "") else taslak["asansor"].get("aski_orani")
    )
    return _metin(aski if aski not in (None, "") else alanlar.ALAN["aski_orani"].varsayilan)


def _once_arka(taslak, m):
    """Karşı ağırlık önce arkada mı denenir:  makine daireli 1:1 askıda ( kullanıcı, 13 Kas ).
    Makine dairesiz 2:1'de ve öbür birleşimlerde önce yan."""
    return m.get("mk_yok") not in (True, "true") and _etkin_aski(taslak, m) == "1"


def _arka_adayi(taslak, m):
    """Paketin yandaki karşı ağırlığını arkaya alan aday ( ek girdiler ) ya da None:  paketin
    ağırlığı zaten arkada.  Programın arka yerleşim kuralları ( cizim/kopru ):  2:1 askıda
    kasnaklar kabin üstünde ( çapraz ), makine dairesizde makine duvardan duvara kirişe oturur
    ( yük bina yapısına ).  Kabin ortalanır;  kalanı uyarlama bulur ( kapı kaçıklığı … ).

    PAKETİN RAY – DUVAR ÖLÇÜSÜ YAN DUVARINDIR ( 6 Ara — gece B/29, B/182 ):  1250 kg paketleri
    ağırlık rayı – duvarı 165 girer;  yandaki ağırlıkta yan duvara uzaklıktır.  Arkada aynı kutu
    arka duvara uzaklık olur:  ağırlık arka duvara çakılı kalıyor, kuyu derinleştikçe kabinden
    uzaklaşıyordu — 2:1'de kabin halatının bağlantısı ( H, P'nin kabin eksenine göre aynası ) ön
    duvarın dışına düştü ( kuyu 3.320:  y −255 ).  Arkada ağırlığın yeri programın arka kuralından
    ( cizim/kopru — 2:1 arka_aski.agirlik_ray_duvari, 1:1 kabine göre ):  kutu boşaltılır."""
    a = taslak["asansor"]
    if a.get("agirlik_yeri", alanlar.ALAN["agirlik_yeri"].varsayilan) == "Arka":
        return None
    ek = {"agirlik_yeri": "Arka", "kabin_yana_kaciklik": 0}
    if a.get("agirlik_ray_duvar") not in (None, ""):
        ek["agirlik_ray_duvar"] = ""
    if _etkin_aski(taslak, m) == "2":
        ek["aski_duzeni"] = "Kabin üstü"
    if m.get("mk_yok") in (True, "true"):
        ek["makine_raya_biniyor"] = "Bina yapısına"
    return ek
