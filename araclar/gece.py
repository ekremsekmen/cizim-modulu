# -*- coding: utf-8 -*-
"""GECE TARAMASI — her gece tohumlu, her gece başka düzenler ( plan cikti/devir/GECE_TARAMASI_PLANI.md,
K1–K6 kabul 28 Kas ).

Bugünkü taramalar her koşuda AYNI düzenlere bakar ( "dün çalışan bugün de çalışıyor mu" );  gece
taraması her gece başka düzen üretir ve yalnız HER DURUMDA doğru olması gereken kurallara bakar
( kayıtla karşılaştırmaz — düzenin kaydı yoktur ):  "hiç denemediğimiz yerde de çalışıyor mu".
Kanıtı:  seçicinin küçültmesindeki "sürünme" ( 1870 iste → girilince 1880 ) aylarca bütün testler
yeşilken koddaydı ( #176 ).

ÜÇ KATMAN.  Tohum koşunun saati ( CI:  YYYYMMDDHH, günde 4 koşu;  elle:  tarih );  her düzenin kendi
üreteci ( tohum + kimlik ):  aynı tohum her makinede aynı düzenleri üretir, bir düzen ötekilerin
sayısından bağımsız yeniden kurulur.
  A  gerçekçi oynatma:  çizim taramasının ÇİZİLEN düzenlerinden biri ( kayıt ) — 1–4 sayı alanı tabandaki
     değerin %75–135'i, olağan aralığa ( tasarim/alanlar.OLAGAN ) kırpılır;  %30 bir seçim de değişir
     ( o yerleşimde geçerli seçenekten ).  28 Kas ölçümü:  %67,5'i çizilir ( 29 Eki'nin serbest rastgele
     üretiminde %8 ).
  B  mimari kuyu ( avan seçicisi ):  hazır asansör × kuyu ( genişlik −600 … +600, derinlik −300 … +900 )
     × kat düzeni ( durak, kat yüksekliği, kuyu dibi, kuyu üstü ) × kapı / hız / askı.
  C  uç ve bozuk değer:  tabandan tek alana tavan, tavan + 1, 0, −1, olağan dışı, bozuk yazım.

DEĞİŞMEZLER ( bozulursa BULGU — "bilinen" listesinde değilse gece BAŞARISIZ ):
  D1  uçlar çökmez                              D2  programlama hatası yutulmaz, ERROR kaydı yok
  D3  NaN / inf / None metne sızmaz              D4  çizilen düzen tutarlı ( tarama.denetle )
  D5  çizim reddederken hesap "uygundur" demez  D6  merdiven retin sebebi değil ( M-G1 )
  D7  olağan dışı değer reddedilmez, tavanı aşan reddedilir ( katman C )
  Ç1  çare önerisi gidereceğini giderir, yeni sorun doğurmaz ( araclar/care_tarama — örneklem )
  G1 G3 G4 G5  seçicinin güvenceleri ( araclar/avan_tarama.dene — "gece|" önekli )
RAPOR ( bulgu değil ):  G2 ( istenenin 10 mm eksiği de kuruluyor ), katman başına durum dağılımı,
ret sınıfları, en yavaş düzenler.

    .venv/bin/python -m araclar.gece [--tohum T] [--sayi A=3000,B=250,C=300] [--parca 1/2] [--isci N]
                                     [--butce DK]
    .venv/bin/python -m araclar.gece --tohum T --duzen A/137      tek düzeni aynen kurar, ayrıntıyla
    .venv/bin/python -m araclar.gece --regresyon                  testler/gece_bulgulari.json

Bilinen bulgular ( düşürmez, raporda görünür ):  testler/gece_bilinen.json.  Bulunan hatanın düzeni
düzeltilince kalıcı regresyon listesine ( testler/gece_bulgulari.json — kullanıcı onayıyla ) girer:
her PR'da koşar ( testler/test_gece.py ).  AĞIR İŞTİR:  yerelde küçük sayıyla ( guvenli ), tamamı
GitHub'da ( .github/workflows/gece.yml ).
"""

import collections
import copy
import json
import logging
import math
import multiprocessing
import os
import random
import re
import sys
import time
import traceback

import yollar

yollar.kur()

from araclar import avan_tarama
from araclar import care_tarama
from araclar import tarama
from motor.uygulama import mukavemet_girdi
from tasarim import alanlar
from testler import test_yerlesim_saglamligi
from uclar import avan_secici
from uclar import cizim_uclari
from uclar import uygulama_istegi
from uclar import uygulama_uclari

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CIKTI = os.path.join(KOK, "cikti", "gece")
BILINEN = os.path.join(KOK, "testler", "gece_bilinen.json")
BULGULAR = os.path.join(KOK, "testler", "gece_bulgulari.json")
SAYILAR = {"A": 3000, "B": 250, "C": 300}
#  A'da tabandaki değerin çarpanı ( gerçekçi oynatma:  bilinen geçerli düzenin çevresi )
OYNAT = (0.75, 1.35)
#  A'da bir seçimin de değişme olasılığı;  değişen sayı alanı sayısı
SECIM_OLASILIGI = 0.3
ALAN_SAYISI = (1, 4)
#  B'nin ekseni ( mm;  hazır asansörün kuyusuna göre ) ve kat düzeni ( gerçek projelerde görülen
#  aralığın çevresi — GIRDI_GOZLENEN.md:  son kat 3.400 – 5.000, kuyu dibi 1.450 – 1.700 )
B_GENISLIK = (-600, 600)
B_DERINLIK = (-300, 900)
B_DURAK = (2, 20)
B_KAT = (2800, 4500)
B_DIP = (1100, 2600)
B_UST = (3400, 5200)
#  C:  bozuk yazımlar ( kapının sebebiyle reddetmesi beklenir )
BOZUK = ("12abc", "1.200", "1e3", "", "  ", "inf", "nan", "-0")
#  Ç1 örneklemi:  sorunlu ( ret ) düzenlerin bu payında çare bulucu da denetlenir ( düzen başına ~5 sn )
CARE_PAYI = 0.25

#  D2:  uçların yakalayıp gizlediği PROGRAMLAMA hataları ( ValueError girdi reddidir, sayılmaz —
#  sorun.BILINEN );  21 Eki son denetiminin yakalayıcısı ( cikti/araclar/son_denetim/bulanik.py )
PROGRAMLAMA = (
    TypeError,
    KeyError,
    AttributeError,
    IndexError,
    ZeroDivisionError,
    NameError,
    AssertionError,
    RecursionError,
    ArithmeticError,
    StopIteration,
    UnboundLocalError,
)
#  D3:  sızan değer ( sözcüğün içindeki "inf"i — "infaz" — saymaz )
SIZINTI = re.compile(
    r"(?<![A-Za-zÇĞİÖŞÜçğıöşü])(nan|NaN|None|inf|Infinity|undefined|null)(?![A-Za-zÇĞİÖŞÜçğıöşü])"
)
SVG_YAZI = re.compile(r"<text[^>]*>([^<]*)</text>")
_ARAC = 3  # sys.monitoring araç kimliği ( 0 hata ayıklayıcı, 1 kapsam, 2 profil — boş )


# ── yakalayıcılar ( D2 ) ───────────────────────────────────────────────
class _Kayit(logging.Handler):
    """ERROR ve üstü kayıtlar ( uçta beklenmeyen hata — uc_ortak.hata_kaydi )."""

    def __init__(self):
        super().__init__(logging.DEBUG)
        self.liste = []

    def emit(self, record):
        if record.levelno >= logging.ERROR:
            koken = _koken(record.exc_info[1]) if record.exc_info and record.exc_info[1] else ""
            self.liste.append(f"{record.getMessage()[:160]}  {koken}".strip())


KAYIT = _Kayit()
YUTULAN = []
_GORULEN = set()


def _koken(e):
    """İstisnanın doğduğu yer ( depo içindeki en iç çerçeve ) ve türü."""
    tb, yer = e.__traceback__, "?"
    while tb is not None:
        f = tb.tb_frame.f_code.co_filename
        if f.startswith(KOK) and ".venv" not in f:
            yer = f"{os.path.relpath(f, KOK)}:{tb.tb_lineno}"
        tb = tb.tb_next
    return f"{type(e).__name__} @ {yer}: {str(e)[:120]}"


def _yutuldu(code, _ofs, e):
    if not isinstance(e, PROGRAMLAMA) or id(e) in _GORULEN:
        return
    f = code.co_filename
    if not f.startswith(KOK) or ".venv" in f or f.endswith(os.path.join("araclar", "gece.py")):
        return
    _GORULEN.add(id(e))
    YUTULAN.append(f"{_koken(e)}  ( yakalayan {os.path.relpath(f, KOK)}:{code.co_name} )")


def kur_yakalayicilar():
    """D2'nin yakalayıcıları ( işçi süreçte bir kez )."""
    if KAYIT not in logging.getLogger().handlers:
        logging.getLogger().addHandler(KAYIT)
    m = sys.monitoring
    if m.get_tool(_ARAC) is None:
        m.use_tool_id(_ARAC, "gece")
        m.register_callback(_ARAC, m.events.EXCEPTION_HANDLED, _yutuldu)
        m.set_events(_ARAC, m.events.EXCEPTION_HANDLED)


def _yakalananlari_al():
    out = [("D2", f"yutulan hata:  {x}") for x in YUTULAN] + [
        ("D2", f"ERROR kaydı:  {x}") for x in KAYIT.liste
    ]
    YUTULAN.clear()
    KAYIT.liste.clear()
    _GORULEN.clear()
    return out


# ── üretim ─────────────────────────────────────────────────────────────
def _tabanlar():
    """Çizim taramasının ÇİZİLEN düzenleri ( kayıt ) — tek kuyu hariç:  [ ( ad , istek ) ]."""
    with open(tarama.HUKUMLER, encoding="utf-8") as f:
        kayit = json.load(f)
    return [
        (f"{grup}|{ad}", v)
        for grup in ("ana", "kapi", "diger", "oda")
        for ad, v in tarama.duzenler(grup)
        if kayit.get(grup, {}).get(ad, {}).get("durum") == "çizildi"
    ]


def _mrl(v):
    return v.get("proje_geneli", {}).get("mk_yok") in (True, "true")


def _yerlesimde(a, mrl):
    return a.yerlesim is None or a.yerlesim == ("mrl" if mrl else "daireli")


def _yuvarla(a, x):
    if a.tam_sayi or a.birim == "adet":
        return int(round(x))
    if a.birim == "mm" and abs(x) >= 100:
        return int(round(x / 10.0) * 10)
    return round(x, 2)


def _ondalik(x):
    try:
        return float(str(x).replace(",", ".")) if x not in (None, "") else None
    except ValueError:
        return None


def _oynat(R, v):
    """Katman A:  1–4 sayı alanı + %30 bir seçim.  Döner ( istek , değişenler )."""
    v = copy.deepcopy(v)
    mrl = _mrl(v)
    asansor, pg = v["asansorler"][0], v.setdefault("proje_geneli", {})
    adaylar = [
        a
        for a in alanlar.ALANLAR
        if a.anahtar in alanlar.OLAGAN
        and a.formda
        and _yerlesimde(a, mrl)
        and a.anahtar not in alanlar.OLAGAN_ADET
    ]
    degisen = []
    for a in R.sample(adaylar, R.randint(*ALAN_SAYISI)):
        yer = pg if a.proje_geneli else asansor
        taban = _ondalik(yer.get(a.anahtar))
        if taban is None:
            taban = alanlar.OLAGAN_GOZLEM.get(a.anahtar, a.varsayilan)
        alt, ust = alanlar.OLAGAN[a.anahtar]
        x = _yuvarla(a, min(max(taban * R.uniform(*OYNAT), alt), ust))
        yer[a.anahtar] = x
        degisen.append((a.anahtar, x))
    if R.random() < SECIM_OLASILIGI:
        secimler = [
            a
            for a in alanlar.ALANLAR
            if a.tur == "secim"
            and a.formda
            and a.secenekler
            and len(a.secenekler) > 1
            and _yerlesimde(a, mrl)
            and a.anahtar != "mk_yok"
        ]
        a = R.choice(secimler)
        kosul = a.secenek_kosulu or {}
        gecerli = [s for s in a.secenekler if s not in kosul or kosul[s][0] == ("mrl" if mrl else "daireli")]
        s = R.choice(gecerli)
        (pg if a.proje_geneli else asansor)[a.anahtar] = s
        degisen.append((a.anahtar, s))
    return v, degisen


def _uc(R, v):
    """Katman C:  tek alana uç ya da bozuk değer.  Döner ( istek , değişenler )."""
    v = copy.deepcopy(v)
    mrl = _mrl(v)
    a = R.choice([a for a in alanlar.ALANLAR if a.tur == "sayi" and a.formda and _yerlesimde(a, mrl)])
    tavan = alanlar.AZAMI[a.anahtar]
    secenek = [tavan, tavan + 1, 0, -1, *BOZUK]
    if a.anahtar in alanlar.OLAGAN:
        alt, ust = alanlar.OLAGAN[a.anahtar]
        secenek += [alt / 2, min(ust * 2, tavan)]
    x = R.choice(secenek)
    (v.setdefault("proje_geneli", {}) if a.proje_geneli else v["asansorler"][0])[a.anahtar] = x
    return v, [(a.anahtar, x)]


def _kuyu(R):
    """Katman B:  ( paketin anahtarı , mimari , tanım )."""
    paketler = avan_secici.paketler()
    anahtar = R.choice(sorted(paketler))
    t = paketler[anahtar]
    n, h = R.randint(*B_DURAK), R.randrange(B_KAT[0], B_KAT[1] + 1, 50)
    dip, ust = R.randrange(B_DIP[0], B_DIP[1] + 1, 10), R.randrange(B_UST[0], B_UST[1] + 1, 10)
    dg = R.randrange(B_GENISLIK[0], B_GENISLIK[1] + 1, 10)
    dd = R.randrange(B_DERINLIK[0], B_DERINLIK[1] + 1, 10)
    hiz = float(t["asansor"]["beyan_hizi"]) if R.random() < 0.7 else R.choice(avan_tarama.HIZLAR)
    m = avan_tarama.katli(t, dg, dd, (n, h, hiz, dip, ust))
    if R.random() < 0.3:
        tip, gen = R.choice(avan_tarama.KAPILAR)
        m.update(kat_kapisi_tipi=tip, kapi_genisligi=gen)
    if R.random() < 0.15:
        m["aski_orani"] = R.choice(avan_tarama.ASKILAR)
    return anahtar, m, f"{t['kimlik']}|g{dg:+d}|d{dd:+d}|n{n}|h{h}|v{hiz:g}|dip{dip}|ust{ust}"


def duzen(tohum, kimlik, tabanlar=None):
    """Bir düzen:  { kimlik , tur , veri , tanim } — kendi üreteciyle ( tohum + kimlik )."""
    R = random.Random(f"{tohum}:{kimlik}")
    katman = kimlik.split("/")[0]
    if katman == "B":
        anahtar, m, tanim = _kuyu(R)
        return {"kimlik": kimlik, "tur": "avan", "veri": [anahtar[0], anahtar[1], m], "tanim": tanim}
    ad, v = R.choice(tabanlar if tabanlar is not None else _tabanlar())
    v2, d = (_oynat if katman == "A" else _uc)(R, v)
    return {"kimlik": kimlik, "tur": "cizim", "veri": v2, "tanim": f"{ad}  {d}", "degisen": d}


def uret(tohum, sayilar):
    """[ düzen ] — A, C, B sırasıyla."""
    tabanlar = _tabanlar()
    return [duzen(tohum, f"{k}/{i}", tabanlar) for k in ("A", "C", "B") for i in range(sayilar.get(k, 0))]


# ── denetim ────────────────────────────────────────────────────────────
def _yanit(r):
    return json.loads(r.body, parse_constant=lambda c: f"__{c}__")


def _metinler(x, yol=""):
    """JSON'daki metinler ( yol , metin ) — SVG ayrı ( yazıları SVG_YAZI ile )."""
    if isinstance(x, str):
        yield yol, x
    elif isinstance(x, dict):
        for k, v in x.items():
            if k != "svg":
                yield from _metinler(v, f"{yol}.{k}")
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from _metinler(v, f"{yol}[{i}]")
    elif isinstance(x, float) and (math.isnan(x) or math.isinf(x)):
        yield yol, "nan"


def _sizintilar(nerede, x, girilen=()):
    """D3.  girilen:  düzenin kendi yazdığı değerler — ret iletisi onları geri söyler ( "= inf ( sayı
    değil )" ):  sızıntı değil ( ilk deneme koşusunun dört yanlış alarmı )."""
    yazim = {str(g).strip().lower() for g in girilen}
    out = []
    for yol, m in _metinler(x):
        for s in SIZINTI.finditer(m):
            if s.group(0).lower() in yazim:
                continue
            out.append(("D3", f"{nerede}{yol}:  '{m[max(0, s.start() - 40) : s.end() + 40]}'"))
    return out


def _kapi_reddi(v):
    """Kapının ( uygulama_istegi ) reddi:  iletiler ya da None."""
    try:
        uygulama_istegi.asansor_girdileri(copy.deepcopy(v))
    except uygulama_istegi.GecersizGirdi as e:
        return e.hatalar
    return None


def _okunmaz(v, k):
    """Kapı bu istekte k'yi hiç okumuyor mu:  ekranda gizli alan ( makine yerleşimine, kat girişi
    kipine, kuyu düzenine göre ) kapıda None'a döner.  Kuralı kopyalamaz, kapıya sorar."""
    try:
        asansorler, ortak = uygulama_istegi.asansor_girdileri(copy.deepcopy(v))
    except uygulama_istegi.GecersizGirdi:
        return False
    g = asansorler[0] if k in asansorler[0] else ortak
    return k in g and g[k] is None


def _d7(v, degisen):
    """D7 ( katman C ):  olağan dışı ama kesin kurallara uyan değer kapıda reddedilmez;  tavanı aşan
    reddedilir — kapının okuduğu alanda.  OKUNMAYAN ALAN ( 4 Ara:  C/65, C/193, C/223, C/275 ):
    ölçüyle girişte kot kutuları okunmaz ( gorunum.kip_disi ), tavanı aşan kotu kapının geçirmesi
    doğru — bulgu değil."""
    ((k, x),) = degisen
    if isinstance(x, str) or k not in mukavemet_girdi.form_kurallari():
        return []
    kural = mukavemet_girdi.form_kurallari()[k]
    red = _kapi_reddi(v)
    etiket = alanlar.ALAN[k].etiket.split("  (")[0]
    if x > alanlar.AZAMI[k] and not red and not _okunmaz(v, k):
        return [("D7", f"{k} = {x:g} tavanı ( {alanlar.AZAMI[k]:g} ) aşıyor ama kapı geçirdi")]
    alt = kural["en_az"]
    #  Tam sayı kuralı da kesin kuraldır ( tampon adedi 0,5 — ilk gece C/97, C/146:  kapı doğru reddetti )
    kesin = (
        (alt is None or (x >= alt if kural["en_az_dahil"] else x > alt))
        and x <= kural["en_cok"]
        and (not kural.get("tam_sayi") or float(x).is_integer())
    )
    if kesin and alanlar.olagan_disi(k, x) and red and any(etiket in h for h in red):
        return [("D7", f"{k} = {x:g} olağan dışı ama kural içinde — kapı reddetti:  {red[0][:120]}")]
    return []


def denetle_cizim(d, R=None):
    """Katman A / C:  ( bulgular , bilgi ).  bulgular:  [ ( kural , ileti ) ]."""
    v, kimlik = d["veri"], d["kimlik"]
    R = R or random.Random(f"care:{kimlik}")
    bulgu, bilgi = [], {}
    try:
        y = _yanit(cizim_uclari.api_cizimler(copy.deepcopy(v)))
    except Exception:  # noqa: BLE001 — çökme bulgudur ( D1 )
        return [("D1", "çizim ucu çöktü:  " + traceback.format_exc(limit=3).strip().splitlines()[-1])], {
            "durum": "çöktü"
        }
    hata = y.get("hata") or []
    bilgi["durum"] = "çizildi" if y.get("aktif") else "ret"
    bilgi["ret"] = (
        (hata[0] if isinstance(hata, list) and hata else str(hata))[:160] if not y.get("aktif") else ""
    )
    girilen = [x for _k, x in d.get("degisen") or []]
    bulgu += _sizintilar(
        "çizim", {k: y[k] for k in ("hata", "sorunlar", "notlar", "kurulamayan") if k in y}, girilen
    )
    for c in y.get("cizimler") or []:
        for m in SVG_YAZI.findall(c.get("svg") or ""):
            bulgu += _sizintilar(f"svg {c.get('ad')}", m, girilen)
    try:
        h = _yanit(uygulama_uclari.api_uygulama_coklu(copy.deepcopy(v)))
        bulgu += _sizintilar("hesap", h, girilen)
        a = (h.get("asansorler") or [{}])[0] if h.get("aktif") else {}
        genel = str((a.get("ozet") or {}).get("genel_sonuc"))
        if not y.get("aktif") and y.get("cizimler") is not None and genel.startswith("UYGUNDUR"):
            bulgu.append(("D5", f"çizim reddediyor ( {bilgi['ret'][:90]} ) ama hesap:  {genel[:60]}"))
    except Exception:  # noqa: BLE001
        bulgu.append(("D1", "hesap ucu çöktü:  " + traceback.format_exc(limit=3).strip().splitlines()[-1]))
    if y.get("aktif"):
        try:
            g, _A, _h = test_yerlesim_saglamligi.duzen_girdisi(copy.deepcopy(v))
            bulgu += [("D4", s) for s in tarama.denetle(g)]
        except Exception:  # noqa: BLE001
            bulgu.append(
                ("D1", "çizim denetimi çöktü:  " + traceback.format_exc(limit=3).strip().splitlines()[-1])
            )
    elif isinstance(hata, list) and y.get("cizimler") is not None:
        bulgu += [("D6", s) for s in tarama.merdiven_sebep_mi(copy.deepcopy(v), hata)]
        if y.get("sorunlar") and R.random() < CARE_PAYI:
            c = care_tarama.dene((kimlik, copy.deepcopy(v)))
            bulgu += [("Ç1", s) for s in c.get("ihlal") or []]
            bilgi["care"] = True
    if kimlik.startswith("C/"):
        bulgu += _d7(v, [tuple(x) for x in d.get("degisen") or []])
    return bulgu + _yakalananlari_al(), bilgi


def denetle_avan(d):
    """Katman B:  ( bulgular , bilgi ) — avan_tarama.dene ( "gece|" öneki:  G1 G3 G4 G5;  G2, G3K, G3D
    raporu )."""
    beyan, mk, m = d["veri"]
    r = avan_tarama.dene((f"gece|{d['kimlik']}", (beyan, mk), m))
    bulgu = [("G", s) for s in r["ihlal"]]
    if r["hukum"].get("durum") == "ÇÖKME":
        bulgu = [("D1", "seçici çöktü:  " + "; ".join(r["ihlal"]))]
    bilgi = {
        "durum": r["hukum"].get("durum"),
        "g2": [
            f"{g}  {s}" if g != "G2" else s for g, s in r.get("guvence") or [] if g in ("G2", "G3K", "G3D")
        ],
    }
    return bulgu + _yakalananlari_al(), bilgi


#  İşçinin başladığı düzenler ( kimlik → başlangıç, time.time ) — süre bütçesi dolunca hangileri
#  yarıda kaldı ( tara );  işçide _isci_kur kurar, ana süreçte yok
_BASLAYAN = None


def _isci_kur(baslayan=None):
    global _BASLAYAN
    _BASLAYAN = baslayan
    avan_secici.SAATSIZ = True
    kur_yakalayicilar()


def calistir(d):
    """Bir düzenin sonucu ( işçi süreçte ):  { kimlik , tanim , durum , bulgu , ... , sure }."""
    t0 = time.monotonic()
    if _BASLAYAN is not None:
        _BASLAYAN[d["kimlik"]] = time.time()
    try:
        bulgu, bilgi = denetle_avan(d) if d["tur"] == "avan" else denetle_cizim(d)
    except Exception:  # noqa: BLE001 — denetimin kendisi çöktü:  bulgudur
        bulgu, bilgi = (
            [("D1", "denetim çöktü:  " + traceback.format_exc(limit=4).strip().splitlines()[-1])],
            {},
        )
    sonuc = {
        "kimlik": d["kimlik"],
        "tanim": d["tanim"],
        **bilgi,
        "bulgu": bulgu,
        "sure": round(time.monotonic() - t0, 1),
    }
    if bulgu:
        sonuc["veri"] = d["veri"]  # yeniden kurmak için ( --duzen de kurar )
    return sonuc


# ── bilinen bulgular ve rapor ──────────────────────────────────────────
def _oku(yol):
    if not os.path.exists(yol):
        return []
    with open(yol, encoding="utf-8") as f:
        return json.load(f)


def bilinen_mi(kural, ileti, bilinen):
    """Bulgu bilinen listede mi ( aynı kural, iletide "icerir" geçiyor )."""
    return any(b["kural"] == kural and b["icerir"] in ileti for b in bilinen)


def _sure_metni(sn):
    return f"{sn:.0f} sn" if sn < 120 else f"{sn / 60:.0f} dk"


def _surenler(baslayan, sonuclar):
    """Başlamış, bitmemiş düzenler ve süreleri ( nabız satırı )."""
    biten, simdi = {s["kimlik"] for s in sonuclar}, time.time()
    s_ = sorted(((k, simdi - t) for k, t in dict(baslayan).items() if k not in biten), key=lambda x: -x[1])
    return " · ".join(f"{k} {_sure_metni(sn)}" for k, sn in s_) or "—"


def ozet(tohum, sonuclar, bilinen, yarim=()):
    """Raporun metni ( Markdown ) ve yeni bulgu sayısı.  yarim:  süre bütçesinde bakılamayan düzenler
    [ ( kimlik , kaç sn sürüyordu ya da None:  başlamadı ) ]."""
    yeni, eski = [], []
    for s in sonuclar:
        for kural, ileti in s["bulgu"]:
            (eski if bilinen_mi(kural, ileti, bilinen) else yeni).append((s["kimlik"], kural, ileti))
    L = [f"# Gece taraması — tohum {tohum}", ""]
    for k in ("A", "C", "B"):
        s_ = [s for s in sonuclar if s["kimlik"].startswith(k + "/")]
        if not s_:
            continue
        sure = sorted(s["sure"] for s in s_)
        L.append(
            f"- **{k}**:  {len(s_)} düzen · {dict(collections.Counter(s.get('durum') for s in s_))} · "
            f"ortalama {sum(sure) / len(sure):.1f} sn, en uzun {sure[-1]} sn"
        )
    g2 = [g for s in sonuclar for g in s.get("g2") or []]
    L += [
        "",
        f"**Yeni bulgu:  {len(yeni)}**  ·  bilinen:  {len(eski)}  ·  G2 + G3K + G3D ( rapor ):  {len(g2)}",
        "",
    ]
    for kimlik, kural, ileti in yeni[:200]:
        L.append(
            f"- `{kimlik}` **{kural}**  {ileti[:300]}  —  `python -m araclar.gece --tohum {tohum} --duzen {kimlik}`"
        )
    if eski:
        L += ["", "Bilinen ( açık ):"] + [f"- `{k}` {r}  {i[:160]}" for k, r, i in eski[:50]]
    retler = collections.Counter(s.get("ret", "")[:80] for s in sonuclar if s.get("ret"))
    if retler:
        L += ["", "En sık ret sebepleri:"] + [f"- {n} × {r}" for r, n in retler.most_common(10)]
    yavas = sorted(sonuclar, key=lambda s: -s["sure"])[:5]
    L += ["", "En yavaş:  " + " · ".join(f"`{s['kimlik']}` {s['sure']} sn" for s in yavas)]
    if yarim:
        L += [
            "",
            f"**Süre bütçesi doldu:  {len(yarim)} düzene bakılamadı** ( bulgu sayılmaz;  aynı tohumla "
            "yeniden kurulur ):",
        ] + [
            f"- `{k}`  " + (f"{_sure_metni(sn)} sürüyordu" if sn is not None else "başlamadı")
            for k, sn in yarim[:60]
        ]
    return "\n".join(L) + "\n", len(yeni)


#  İlerleme:  düzen sayısı bundan azsa ( seçici parçası, ~60 kuyu ) her biri yazılır, çoksa yüzde bir;
#  arada en geç NABIZ sn'de bir "sürüyor" satırı — iş kesilirse hangi düzende takıldığı görünür
#  ( 11 Ara:  bir parça 2 saatte kesildi, 62 kuyunun hiçbiri raporlanmadı, günlükte tek satır yoktu )
TEK_TEK = 300
NABIZ = 300


def tara(tohum, sayilar, parca=(1, 1), isci=2, butce=None):
    """butce ( dk ):  dolunca yeni düzen başlamaz, sürenler bırakılır;  bitenler raporlanır, bakılamayanlar
    raporda ayrı ( bulgu değil ).  CI işi süre sınırında kesilince ( gece.yml timeout-minutes ) bütün
    parçanın sonucu kayboluyordu."""
    duzenler = uret(tohum, sayilar)[parca[0] - 1 :: parca[1]]
    print(
        f"gece taraması:  tohum {tohum}, {len(duzenler)} düzen, parça {parca[0]}/{parca[1]}, {isci} işçi"
        + (f", bütçe {butce:g} dk" if butce else ""),
        flush=True,
    )
    t0, sonuclar, yarim = time.monotonic(), [], []
    son = t0 + butce * 60 if butce else None
    with multiprocessing.Manager() as yonetici:
        baslayan = yonetici.dict()
        with multiprocessing.Pool(isci, initializer=_isci_kur, initargs=(baslayan,)) as havuz:
            sira, nabiz = havuz.imap_unordered(calistir, duzenler), t0
            while len(sonuclar) < len(duzenler):
                kalan = None if son is None else son - time.monotonic()
                if kalan is not None and kalan <= 0:
                    break
                try:
                    s = sira.next(timeout=min(NABIZ, kalan) if kalan is not None else NABIZ)
                except multiprocessing.TimeoutError:
                    s = None
                dk = (time.monotonic() - t0) / 60
                if s is None:
                    if time.monotonic() - nabiz >= NABIZ:
                        nabiz = time.monotonic()
                        print(
                            f"  … {len(sonuclar)} / {len(duzenler)}  ·  {dk:.1f} dk  ·  sürüyor:  "
                            + _surenler(baslayan, sonuclar),
                            flush=True,
                        )
                    continue
                sonuclar.append(s)
                for kural, ileti in s["bulgu"]:
                    print(f"  BULGU  {s['kimlik']}  {kural}  {ileti[:200]}", flush=True)
                if len(duzenler) <= TEK_TEK:
                    print(
                        f"  {len(sonuclar)} / {len(duzenler)}  ·  {dk:.1f} dk  ·  {s['kimlik']}  "
                        f"{s.get('durum') or ''}  {s['sure']} sn",
                        flush=True,
                    )
                elif len(sonuclar) % 100 == 0:
                    print(f"  {len(sonuclar)} / {len(duzenler)}  ·  {dk:.1f} dk", flush=True)
            if len(sonuclar) < len(duzenler):
                biten, simdi = {s["kimlik"] for s in sonuclar}, time.time()
                bas = dict(baslayan)
                yarim = [
                    (d["kimlik"], simdi - bas[d["kimlik"]] if d["kimlik"] in bas else None)
                    for d in duzenler
                    if d["kimlik"] not in biten
                ]
                yarim.sort(key=lambda x: (x[1] is None, -(x[1] or 0)))
                print(f"  SÜRE BÜTÇESİ DOLDU ( {butce:g} dk ):  {len(yarim)} düzene bakılamadı", flush=True)
                if os.environ.get("GITHUB_ACTIONS"):
                    #  İşin sayfasında uyarı ( iş düşmez:  bakılamayan düzen bulgu değil )
                    print(
                        f"::warning::Gece taraması süre bütçesi doldu:  {len(yarim)} düzene bakılamadı",
                        flush=True,
                    )
                havuz.terminate()
    sonuclar.sort(key=lambda s: (s["kimlik"][0], int(s["kimlik"].split("/")[1])))
    metin, yeni = ozet(tohum, sonuclar, _oku(BILINEN), yarim)
    klasor = os.path.join(CIKTI, str(tohum))
    os.makedirs(klasor, exist_ok=True)
    ad = f"parca{parca[0]}"
    with open(os.path.join(klasor, f"{ad}.json"), "w", encoding="utf-8") as f:
        json.dump(sonuclar, f, ensure_ascii=False, indent=1)
    with open(os.path.join(klasor, f"{ad}.md"), "w", encoding="utf-8") as f:
        f.write(metin)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(metin)
    print("\n" + metin + f"\nduvar saati {(time.monotonic() - t0) / 60:.1f} dk")
    return 1 if yeni else 0


def tek(tohum, kimlik):
    """Tek düzeni aynen kurar ve denetler ( bulgunun yerelde yeniden kurulması )."""
    _isci_kur()
    d = duzen(tohum, kimlik)
    print(f"{kimlik}:  {d['tanim']}")
    s = calistir(d)
    print(json.dumps({k: v for k, v in s.items() if k != "veri"}, ensure_ascii=False, indent=1))
    return 1 if s["bulgu"] else 0


def regresyon():
    """Kalıcı regresyon listesi:  [ ( kimlik , bulgular ) ]."""
    _isci_kur()
    return [(d["kimlik"], calistir(d)["bulgu"]) for d in _oku(BULGULAR)]


def main(argv):
    def arg(ad, varsayilan=None):
        return argv[argv.index(ad) + 1] if ad in argv else varsayilan

    tohum = int(arg("--tohum", time.strftime("%Y%m%d")))
    if "--regresyon" in argv:
        kotu = [(k, b) for k, b in regresyon() if b]
        for k, b in kotu:
            print(f"  BOZUK  {k}:  {b}")
        print(f"regresyon:  {len(_oku(BULGULAR))} düzen, bozuk {len(kotu)}")
        return 1 if kotu else 0
    if "--duzen" in argv:
        return tek(tohum, arg("--duzen"))
    sayilar = dict(SAYILAR)
    if "--sayi" in argv:
        sayilar = {k: int(x) for k, x in (p.split("=") for p in arg("--sayi").split(","))}
    parca = tuple(int(x) for x in arg("--parca", "1/1").split("/"))
    x = os.environ.get("KONTROL_IS", "2")
    isci = int(arg("--isci", (os.cpu_count() or 2) if x == "auto" else x))
    butce = float(arg("--butce")) if "--butce" in argv else None
    return tara(tohum, sayilar, parca, isci, butce)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
