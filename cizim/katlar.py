"""KATLAR — formdaki kat aralıkları ve kotla girişin okunuşu.

ARALIKLAR ( araliklar ):  isteğe bağlı kat yükseklikleri ( mm );  toplamı seyirle
aynı olmalı.

KOT YAZIMI ( kot_oku · kotlari_oku ):  durak kotları, kuyu dibi ve kuyu tavanı,
makine dairesi zemini mimari paftadaki gibi metreyle ve işaretli yazılır:
"−8,80", "+62,20", "±0,00".
  -  Nokta da virgül de ondalıktır ( paftada "+60.80" noktalı ).  Binlik ayracı
     yoktur:  kot metredir.  Tek belirsiz yazım noktalı üç ondalıktır — "1.200"
     Türkçede bin iki yüz de okunur ( programın bütün sayılarındaki kural );
     virgülle yazılır.
  -  mm'ye kadar okunur;  daha ince ondalık reddedilir, sondaki sıfırlar geçer
     ( ön yüz üç ondalıklı sayının sonuna sıfır ekler — denetim.ts kutuyaYaz ).
  -  Eksi "-" ya da paftadan kopyalanan "−" ( U+2212, "–" de );  "±" yalnız sıfırda.
  -  Değer mm'de TAM SAYI döner:  kottan türeyen ölçüler ( seyir, KY ) kayan
     nokta gürültüsü taşımasın ( float'ta −7,00 − ( −8,80 ) = 1,8000000000000007 ).
Durak kotları en alt duraktan başlayarak, noktalı virgülle ya da satır satır
yazılır;  kesin artan olmalıdır.  Kipi belirleyen de bu alandır ( kot_kipi ).
"""

import math

from temel import sayi_metni, sayi_mi
from cizim import izli
from cizim import dusey
from cizim import sorun
from cizim.dusey import ESIK_ARASI
from tasarim import alanlar
import re

#  Kot kutusunun sınırı:  metre alanlarının fiziksel tavanı ( mutlak kotla
#  yazan pafta da içinde kalır — Türkiye'nin en yüksek ili ~ 2.000 m )
KOT_AZAMI_MM = alanlar.BIRIM_AZAMI["m"] * 1000
DURAK_AZAMI = alanlar.AZAMI["durak_adedi"]
#  Durak kotları metninin en çok boyu:  100 durak × 12 karakter ( "+123,456; " )
#  yeter;  daha uzunu parçalanmadan reddedilir ( sunucunun belleği — 17 Eki ).
KOT_METNI_AZAMI = DURAK_AZAMI * 40
_KOT = re.compile(r"(?P<isaret>[+\-−–±]?)(?P<tam>\d+)(?:(?P<ayrac>[.,])(?P<ondalik>\d+))?")
_ORNEK = "−8,80 · +62,20 · ±0,00"


def kot_metni(mm):
    """İletideki kot:  "±0,00", "+3,20", "-8,805" ( mm'si olan üç ondalıkla )."""
    if mm == 0:
        return "±0,00"
    return (f"{mm / 1000.0:+.3f}" if mm % 10 else f"{mm / 1000.0:+.2f}").replace(".", ",")


def kot_oku(ham):
    """Bir kotun yazımı → ( mm tam sayı , None ) ya da ( None , ileti ).  İletinin
    başına alanın adı konur ( kapı ):  "Kuyu dibi kotu:  okunamadı ( … )"."""
    if isinstance(ham, bool) or not isinstance(ham, (int, float, str)):
        return None, f"kot olmalı ( {str(ham)[:40]!r} girildi ) — {_ORNEK}."
    if isinstance(ham, str):
        s = re.sub(r"\s", "", ham)
        m = _KOT.fullmatch(s)
        if not m:
            return None, f"okunamadı ( {ham.strip()[:40]!r} girildi ) — kot metreyle yazılır:  {_ORNEK}."
        tam, ondalik = m["tam"], m["ondalik"] or ""
        if m["ayrac"] == "." and len(ondalik) == 3 and re.fullmatch(r"[1-9]\d{0,2}", tam):
            return None, (
                f"belirsiz yazım ( {s!r} ):  nokta binlik ayracı da okunur — ondalığı virgülle "
                f"yazın ( {s.replace('.', ',')} )."
            )
        if ondalik[3:].strip("0"):
            return None, f"mm'den ince ( {s!r} girildi ) — kot en çok üç ondalıkla ( mm ) yazılır."
        mm = int(tam) * 1000 + int(ondalik[:3].ljust(3, "0"))
        if m["isaret"] == "±" and mm:
            return None, f"'±' yalnız sıfırda yazılır ( {s!r} girildi ) — {_ORNEK}."
        if m["isaret"] in ("-", "−", "–"):
            mm = -mm
    else:
        try:
            sonlu = math.isfinite(ham)
        except OverflowError:  # JSON'da 400 basamaklı tam sayı:  float'a sığmaz
            sonlu = False
        if not sonlu:
            return None, f"kot olmalı ( {str(ham)[:40]!r} girildi ) — {_ORNEK}."
        r = round(ham * 1000.0)
        if abs(ham * 1000.0 - r) > 1e-6:
            return None, f"mm'den ince ( {ham!r} girildi ) — kot en çok üç ondalıkla ( mm ) yazılır."
        mm = int(r)
    if abs(mm) > KOT_AZAMI_MM:
        sinir = f"{KOT_AZAMI_MM // 1000:,}".replace(",", ".")
        return None, f"−{sinir} ile +{sinir} m arasında olmalı ( {kot_metni(mm)} girildi )."
    return mm, None


def _tam_yazim(p):
    """Ondalıksız yazılmış kot ( "3200", "-7000" ) — mm ile girilmiş kotun
    belirtisi;  ondalıklıysa ya da okunamıyorsa None."""
    if isinstance(p, int) and not isinstance(p, bool):
        return p
    if isinstance(p, str):
        m = re.fullmatch(r"([+\-−–]?)(\d+)", re.sub(r"\s", "", p))
        if m:
            return -int(m[2]) if m[1] in ("-", "−", "–") else int(m[2])
    return None


def kotlari_oku(ham):
    """Durak kotları ( alttan üste ) → ( [ mm ] , [] ) ya da ( None , [ ileti ] ).
    Metin noktalı virgülle ya da satır satır;  liste de olur ( API )."""
    if isinstance(ham, str):
        if len(ham) > KOT_METNI_AZAMI:
            return None, [f"çok uzun ( {len(ham)} karakter ) — en çok {DURAK_AZAMI} durak girilir."]
        parcalar = [p for p in re.split(r"[;\n]", ham) if p.strip()]
    elif isinstance(ham, (list, tuple)):
        parcalar = list(ham)
    else:
        return None, [f"kotlar noktalı virgülle yazılır ( {str(ham)[:40]!r} girildi ) — −7,00; ±0,00; +3,20."]
    if len(parcalar) > DURAK_AZAMI:
        return None, [f"en çok {DURAK_AZAMI} durak girilir ( {len(parcalar)} kot girildi )."]
    #  BİRİM:  "0; 3200; 6400" mm yazılmıştır — kotun tavanı ya da durağın 11 m
    #  kuralı ( m.5.2.3.1 — çizim ) da reddederdi, ama sebebi söylemeden.  Ölçüt
    #  üçü birden:  hiçbirinde ondalık yok, biri 100'ü aşıyor, ardışık ikisinin
    #  arası 11'den fazla.  Okunuştan önce:  aralık iletisi bunu örtmesin.
    tamlar = [_tam_yazim(p) for p in parcalar]
    if (
        len(tamlar) >= 2
        and None not in tamlar
        and max(abs(t) for t in tamlar) >= 100
        and any(b - a > ESIK_ARASI / 1000.0 for a, b in zip(tamlar, tamlar[1:]))
    ):
        return None, [
            "ardışık iki durak arası 11 m'yi aşıyor — kotlar metreyle yazılır ( −7,00; ±0,00; +3,20 ); "
            "mm girdiyseniz metreye çevirin."
        ]
    kotlar, hata = [], []
    for i, p in enumerate(parcalar, 1):
        mm, ileti = kot_oku(p)
        if ileti:
            hata.append(f"{i}. kot {ileti}")
        else:
            kotlar.append(mm)
    if hata:
        return None, hata
    if len(kotlar) < 2:
        return None, [f"en az iki durak gerekir ( {len(kotlar)} kot girildi )."]
    if all(b < a for a, b in zip(kotlar, kotlar[1:])):
        return None, [
            f"ters sırada yazılmış — en alt duraktan başlayın ( {kot_metni(kotlar[-1])} … "
            f"{kot_metni(kotlar[0])} )."
        ]
    for i, (a, b) in enumerate(zip(kotlar, kotlar[1:]), 1):
        if b == a:
            return None, [f"{i}. ve {i + 1}. durak aynı kotta ( {kot_metni(a)} )."]
        if b < a:
            return None, [
                f"en alt duraktan başlayarak artan sırayla yazılır — {i + 1}. kot ( {kot_metni(b)} ) "
                f"{i}. kottan ( {kot_metni(a)} ) aşağıda."
            ]
    return kotlar, []


#  Durağın adı en çok bu kadar karakter:  kesitte kot işaretinin üstüne sığar
#  ( "OTOPARK -2", "ZEMİN KAT" )
AD_AZAMI = 12


def _giris_sirasi(giris):
    """Giriş katının sırası ( 1'den ) ya da None:  ( sıra , ileti ).  Sayı izsiz okunur ( izlemede
    izli gelir );  avan kartı ham metin taşır:  boş metin kuraldandır, tam sayı olmayan yazım
    iletiyle kurala döner.  18 Kas ( yayın öncesi denetim ):  boş metin int() hatasıyla avan
    hesabının tamamını durduruyordu ( "invalid literal for int() …" )."""
    if giris is None or (isinstance(giris, str) and not giris.strip()):
        return None, None
    try:
        return (int(giris.strip()) if isinstance(giris, str) else int(giris)), None
    except (TypeError, ValueError, OverflowError):
        return None, f"giriş katı durağın sırasıyla yazılır ( {str(giris).strip()[:20]!r} girildi )."


def durak_adlari(ham, giris, kotlar):
    """KAT ADLARI VE GİRİŞ KATI — tek yer ( KAT_ADLARI_PLANI.md ):  durakların adları
    ve giriş katının sırası.

        ham      durak_adlari:  metin ( noktalı virgülle, alttan üste ) ya da liste;  boş
                 parça kuraldandır ( None:  hepsi kuraldan )
        giris    giris_duragi:  kaçıncı durak ( 1'den ) ya da None
        kotlar   durakların MİMARİ kotları ( mm, alttan üste — kotla girişte ofsetli;
                 ölçüyle girişte en alt durak 0 )

    Giriş katı:  verilmişse o;  yoksa kotu ±0,00'a EN YAKIN durak ( eşitse üstteki ) —
    ofisin 12 LD paftasının 12'sinde LD'nin "0" katı ( 1275:  bodrum −2,50, zemin +0,50 →
    zemin;  4815-6:  en alt durak +0,18 → o ).  Kotu ±0,00 olan durak varsa odur.
    Kuraldan ad:  giriş katı "0", altındakiler "-1", "-2" …, üstündekiler "1", "2" …
    ( LiftDesigner ve ofisin LD paftaları ).  Döner:  ( adlar , giriş sırası 0'dan , [ ileti ] )
    — iletide adlar ve giriş yine kuraldan ( çizim yazısız kalmasın )."""
    n = len(kotlar)
    hata = []
    giris, ileti = _giris_sirasi(giris)
    if ileti:
        hata.append(ileti)
    if giris is not None and not (1 <= giris <= n):
        hata.append(f"giriş katı {giris}. durak olamaz — {n} durak var ( 1 … {n} ).")
        giris = None
    g = giris - 1 if giris is not None else min(range(n), key=lambda i: (abs(kotlar[i]), -i))
    if ham is None:
        parca = []
    elif isinstance(ham, (list, tuple)):
        parca = ["" if p is None else str(p) for p in ham]
    else:
        parca = re.split(r"[;\n]", str(ham))
        while parca and not parca[-1].strip():
            parca.pop()
    parca = [p.strip() for p in parca]
    if len(parca) > n:
        hata.append(f"{len(parca)} ad yazılmış, {n} durak var — fazla adları silin.")
        parca = parca[:n]
    adlar = [p or str(i - g) for i, p in enumerate(parca + [""] * (n - len(parca)))]
    uzun = [a for a in adlar if len(a) > AD_AZAMI]
    if uzun:
        hata.append(f"durak adı en çok {AD_AZAMI} karakter olur ( {uzun[0]!r} ).")
    tekrar = sorted({a for a in adlar if adlar.count(a) > 1})
    if tekrar:
        hata.append(f"iki durağın adı aynı olamaz ( {', '.join(repr(a) for a in tekrar)} ).")
    if hata:
        adlar = [str(i - g) for i in range(n)]
    return adlar, g, hata


def kat_duzeni(kotlar_ham, giris_ham=None, alt=None, ust=None):
    """TRAFİK HESABININ KAT DÜZENİ KOT TABLOSUNDAN ( cikti/devir/KOT_TABLOSU_PLANI.md,
    16 Kas — kullanıcı:  "trafik hesabı ortalama kat yüksekliğini buradan hesaplasa …
    çizimlerle hesaplar birebir uyumlu olur" ).

    Trafik ( MMO/697 ) üç sayı ister:  N ( ana giriş ÜSTÜNDE hizmet verilen kat ), bodrum
    ( ana giriş ALTINDAKİ durak ) ve h ( ortalama kat yüksekliği, m ).  Elle girilince avanın
    ve çizimin kotlarıyla çelişebiliyordu ( trafikte 10 × 3 m, kotlarda seyir 31,2 m ).
    Kotlardan:

        N      = durak − giriş sırası          ( giriş üstündeki duraklar )
        bodrum = giriş sırası − 1
        h      = ( en üst − en alt ) / ( durak − 1 )   →   ( N + bodrum ) · h = SEYİR

    yani trafiğin toplam seyahati kotların seyriyle ( avan_hesabi.kot_turetilenleri )
    BİREBİR aynıdır.  Giriş katı çizimin kuralıyla ( durak_adlari ):  verilmişse o, yoksa
    kotu ±0,00'a en yakın durak.

    HİZMET ARALIĞI ( 17 Kas — kullanıcı:  "biri −1'e iniyor biri inmiyor senaryosunu da
    yapabilmemiz lazım" ):  alt / ust asansörün hizmet ettiği en alt ve en üst durağın
    tablodaki sırası ( 1'den;  None:  tablonun ucu ).  Kat düzeni o ARALIKTAN türer —
    bodrum ve durak sayısı asansörünküdür, h aralığın ortalaması, seyahat aralığın seyri.
    Aralık kesintisizdir ve giriş katını içerir ( trafik ana girişten yapılır ).

    Döner:  ( { N, bodrum, h, durak, seyir, giris, alt, ust } , [] )  ya da
    ( None , [ ileti ] ).  h ve seyir metre;  giris, alt, ust TABLODAKİ sıra ( 1'den )."""
    kotlar, iletiler = kotlari_oku(kotlar_ham)
    if iletiler:
        return None, [iletiler_metni("Durak kotları", iletiler)]
    giris = None
    if giris_ham is not None and str(giris_ham).strip() != "":
        try:
            giris = int(str(giris_ham).strip())
        except ValueError:
            return None, [f"Giriş katı:  durağın sırası yazılır ( {str(giris_ham).strip()[:20]!r} girildi )."]
    _adlar, g, hata = durak_adlari(None, giris, kotlar)
    if hata:
        return None, [f"Giriş katı:  {hata[0]}"]
    n = len(kotlar)
    for ad, v in (("en alt", alt), ("en üst", ust)):
        if v is not None and not (isinstance(v, int) and 1 <= v <= n):
            return None, [
                f"Hizmet aralığı:  {ad} durak {v}. durak olamaz — tabloda {n} durak var ( 1 … {n} )."
            ]
    a, u = (alt or 1) - 1, (ust or n) - 1  # sıra ( 0'dan )
    if a > g:
        return None, [
            f"Hizmet aralığı:  en alt durak ( {kot_metni(kotlar[a])} ) giriş katının ( {kot_metni(kotlar[g])} ) "
            "üstünde — asansör ana girişe hizmet etmelidir."
        ]
    if u <= g:
        return None, [
            f"Giriş katı en üst durak ( {kot_metni(kotlar[g])} ):  üstünde hizmet verilen kat yok — "
            "trafik hesabı ana girişin üstündeki katlar için yapılır."
        ]
    seyir = (kotlar[u] - kotlar[a]) / 1000.0
    return {
        "N": u - g,
        "bodrum": g - a,
        "h": seyir / (u - a),
        "durak": u - a + 1,
        "seyir": seyir,
        "giris": g + 1,
        "alt": a + 1,
        "ust": u + 1,
    }, []


def ad_tablosu(A):
    """Kot tablosunun ad sütunu ( mukavemet_girdi._kottan → yanıtın girdisinin "_kot"u:
    ön yüz kuraldan adı soluk gösterir, kendisi hesaplamaz ):  { "adlar" : [ ad ]
    ( alttan;  boş olan kuraldan ) , "giris" : giriş katı ( 1'den ) , "ad_hatasi" :
    [ ileti ] }.  Kotlar okunamıyorsa {} ( sebebini kot tablosu söyler )."""
    kotlar, iletiler = kotlari_oku(A.get(alanlar.DURAK_KOTLARI))
    if iletiler or not kotlar:
        return {}
    adlar, giris, hata = durak_adlari(A.get(alanlar.DURAK_ADLARI), A.get(alanlar.GIRIS_DURAGI), kotlar)
    return {"adlar": adlar, "giris": giris + 1, "ad_hatasi": hata}


def adlar_ve_giris(g):
    """Çizimin durak adları ve giriş katının sırası ( 0'dan ):  köprünün yazdığı
    ( g["dusey"]["durak_adlari"] · ["giris_duragi"] — kopru._durak_adlari ), yoksa
    kuraldan ( elle kurulmuş çizim girdisi:  testlerin örnekleri;  köprüden sonra
    durak sayısı değişmiş girdi ).  Durak yoksa ( [] , 0 )."""
    kotlar, _h = dusey.durak_kotlari(g)
    if not kotlar:
        return [], 0
    dy = g["dusey"]
    adlar = dy.get("durak_adlari")
    if adlar and len(adlar) == len(kotlar):
        return adlar, dy["giris_duragi"] - 1
    ofset = dusey.kot_ofseti(g)
    adlar, giris, _hata = durak_adlari(None, None, [round(ofset + z) for z in kotlar])
    return adlar, giris


def ad_sorunlari(g):
    """Kat adlarının sorunları ( kopru._durak_adlari — fazla / aynı / uzun ad, aralık
    dışı giriş ) — kesitlerin doğrulaması ( kuyu_kesiti.dogrula ):  pafta ve teslim
    durur, ekran kesiti kuraldan adlarla çizer;  hesap durmaz ( adlar yalnız yazı )."""
    return [
        sorun.Sorun(f"Kat adları:  {h}", ("durak_adi",), "kuyu_kesiti_yan")
        for h in (g.get("dusey") or {}).get("ad_hatasi") or []
    ]


def giris_kotu(g):
    """Giriş katının durağının iç kotu ( mm, en alt durak 0 ) — giriş görünüşünün ve
    kapı kesitinin kot yazısı:  kapı her katta aynıdır, yazı giriş katınındır."""
    kotlar, _h = dusey.durak_kotlari(g)
    _adlar, giris = adlar_ve_giris(g)
    return kotlar[giris] if kotlar else 0.0


def kot_kipi(A):
    """Katlar kotla mı girildi:  durak kotları dolu ( yalnız boşluk değil ) —
    tasarim/alanlar KAT GİRİŞİ.  Okunamayan bir değer de kotla giriştir:  kapı
    onun hatasını söyler."""
    v = (A or {}).get(alanlar.DURAK_KOTLARI)
    if v is None:
        return False
    if isinstance(v, str):
        return bool(v.strip())
    if isinstance(v, (list, tuple)):
        return bool(v)
    return True


def kotlari_yaz(kotlar):
    """Durak kotları ( mm ) → alanın metni ( alttan üste, noktalı virgülle ) —
    ölçü kaynağı bir durağın kotunu oynatırken."""
    return "; ".join(kot_metni(round(float(k))) for k in kotlar)


def iletiler_metni(etiket, iletiler):
    """Bir alanın iletileri tek satırda:  ilk üçü, fazlası sayıyla — kapı ve
    türetme aynı cümleyi kurar."""
    ek = f"  ( + {len(iletiler) - 3} )" if len(iletiler) > 3 else ""
    return f"{etiket}:  " + "  ·  ".join(iletiler[:3]) + ek


def _tam(v):
    """Kapının okuduğu türde:  tam değerli düz sayı int ( "4600" → 4600 — uc_ortak
    _sayi );  izli sayı izini korur ( ölçü kaynağı )."""
    if isinstance(v, izli.Izli):
        return v
    return int(v) if float(v).is_integer() else v


def _mm_metni(x):
    return kot_metni(round(float(x)))


#  Kotla girişte zorunlu kutular.  Makine dairesinin zemini KURAL:  boşsa tabliye
#  beton yüksekliğinin varsayılanı ( ölçüyle girişteki gibi — boş alan varsayılanı
#  alır;  makine dairesize dönen kotlu proje takılmasın )
ZORUNLU = ("kuyu_dibi_kotu", "kuyu_tavani_kotu")
TABLIYE_KURALI = alanlar.ALAN["tabliye_yuksekligi"].varsayilan


def kot_tablosu(A, doseme, daireli):
    """KOTLA GİRİŞİN TÜRETMESİ — tek yer ( KOT_PLANI § 1.2 ):  hesap
    ( mukavemet_girdi.tamamla ) türetilenleri girdiye yazar, çizim onları okur.

        A        girdi:  kot kutuları m ( izlemede izli ), durak kotları metin
        doseme   tavan döşemesinin kalınlığı ( mm — kopru.tavan_dosemesi:  çizimin
                 kullandığı sayının aynısı, türeviyle )
        daireli  makine daireli mi:  tabliye yalnız orada türer

    Döner ( türetilen , kot , hatalar ):
        türetilen  durak_adedi · seyir_mesafesi ( m ) · kat_yukseklikleri ( mm
                   listesi, alttan ) · kuyu_dibi · son_kat_yuksekligi ·
                   tabliye_yuksekligi ( mm;  daireli ) — makine dairesinin zemini
                   boşsa kuralın kotu da ( md_zemini_kotu, m )
        kot        ofset:  en alt durağın kotu ( mm — yalnız yazılar;  iç koordinat
                   0 = en alt durak ) · kaynak:  alan → "+57,60 − ( -7,00 )"
        hatalar    [ ileti ] — doluysa türetilen boştur:  hesap da çizim de durur.
    Kotla giriş değilse ( {} , {} , [] ).

    Kotlar mm'de tam sayıdır ( kot_oku );  kutunun izli değeri mm'ye oturtulur,
    türevi korunur ( izli.oturt ):  ∂KY / ∂kuyu_dibi_kotu = −1.000 mm / m."""
    if not kot_kipi(A):
        return {}, {}, []
    et = {k: alanlar.ALAN[k].etiket for k in (alanlar.DURAK_KOTLARI, "md_zemini_kotu") + ZORUNLU}
    hata = []
    kotlar, iletiler = kotlari_oku(A.get(alanlar.DURAK_KOTLARI))
    if iletiler:
        hata.append(iletiler_metni(et[alanlar.DURAK_KOTLARI], iletiler))
    mm = {}
    for k in ZORUNLU + (("md_zemini_kotu",) if daireli else ()):
        v = A.get(k)
        if v is None or (isinstance(v, str) and not v.strip()):
            if k in ZORUNLU:
                hata.append(f"{et[k]}:  kotla girişte girilmeli.")
            continue
        okunan, ileti = kot_oku(v)
        if ileti:
            hata.append(f"{et[k]}:  {ileti}")
        else:
            mm[k] = izli.oturt(v * 1000.0) if isinstance(v, (int, float)) else float(okunan)
    if hata:
        return {}, {}, hata
    #  İzlemede her durağın kotu kendi kimliğini taşır ( ( "kot" , sıra ) — ölçü
    #  kaynağı:  kat yüksekliği iki durağın kotundan, seyir uçlarınkinden );  çare
    #  onları önermez ( yalnız girdi kutuları — durak kotları mimariden gelir )
    kotlar = [izli.girdi(k, ("kot", j)) for j, k in enumerate(kotlar)]
    alt, ust = kotlar[0], kotlar[-1]
    dip, tavan = mm["kuyu_dibi_kotu"], mm["kuyu_tavani_kotu"]
    if not dip < alt:
        hata.append(
            f"{et['kuyu_dibi_kotu']}:  en alt durağın altında olmalı ( kuyu dibi {_mm_metni(dip)}, "
            f"en alt durak {kot_metni(alt)} )."
        )
    if not tavan > ust:
        hata.append(
            f"{et['kuyu_tavani_kotu']}:  en üst durağın üstünde olmalı ( kuyu tavanı {_mm_metni(tavan)}, "
            f"en üst durak {kot_metni(ust)} )."
        )
    #  Tabliye:  makine dairesinin zemininden tabliyenin üstüne ( kuyu tavanı +
    #  döşeme ).  Döşeme sayı değilse çizim onun iletisini verir;  tabliye türemez.
    tabliye = daireli and sayi_mi(doseme) and doseme > 0
    kuralla = tabliye and "md_zemini_kotu" not in mm
    if kuralla:
        #  Boş kutu:  zemin tabliyenin üstünden varsayılan kadar aşağıda;  izlemede
        #  kutunun kendisine eğim ( kopru._kural gibi — ölçü kaynağı onu gösterir )
        md_m = izli.oz((tavan + doseme - TABLIYE_KURALI) / 1000.0, ("girdi", "md_zemini_kotu"))
        mm["md_zemini_kotu"] = izli.oturt(md_m * 1000.0)
    if tabliye and mm["md_zemini_kotu"] > tavan + doseme:
        hata.append(
            f"{et['md_zemini_kotu']}:  tabliyenin üstünden yukarıda olamaz ( zemin "
            f"{_mm_metni(mm['md_zemini_kotu'])}, tabliyenin üstü {_mm_metni(tavan + doseme)} = kuyu "
            f"tavanı + tavan döşemesi {sayi_metni(float(doseme))} mm )."
        )
    if hata:
        return {}, {}, hata
    turetilen = {
        "durak_adedi": len(kotlar),
        "seyir_mesafesi": _tam((ust - alt) / 1000.0),
        "kat_yukseklikleri": [b - a for a, b in zip(kotlar, kotlar[1:])],
        "kuyu_dibi": _tam(alt - dip),
        "son_kat_yuksekligi": _tam(tavan - ust),
    }
    kaynak = {
        "durak_adedi": f"{len(kotlar)} durak kotu",
        "seyir_mesafesi": f"{kot_metni(ust)} − ( {kot_metni(alt)} )",
        "kat_yukseklikleri": "ardışık durak kotlarının farkı",
        "kuyu_dibi": f"{kot_metni(alt)} − ( {_mm_metni(dip)} )",
        "son_kat_yuksekligi": f"{_mm_metni(tavan)} − ( {kot_metni(ust)} )",
    }
    if tabliye:
        md = mm["md_zemini_kotu"]
        turetilen["tabliye_yuksekligi"] = _tam(tavan + doseme - md)
        kaynak["tabliye_yuksekligi"] = (
            f"{_mm_metni(tavan)} + {sayi_metni(float(doseme))} mm − ( {_mm_metni(md)} )"
        )
        if kuralla:  # ekranın soluk gösterdiği:  kuralın zemin kotu
            turetilen["md_zemini_kotu"] = md_m
    return turetilen, {"ofset": alt, "kaynak": kaynak}, []


def araliklar(ham, durak, seyir):
    if ham is None or (isinstance(ham, str) and not ham.strip()):
        return seyir * 1000.0 / (durak - 1), []
    if isinstance(ham, str):
        parcalar = re.split(r"[;\n]", ham.strip())
        #  Sondaki ayraç bir aralık değildir ( "3400; 3000;" — 6 Ara:  "3 girildi" diyordu;  ön yüz
        #  kotlar.katAraliklari ve durak adları da öyle okur ).  Aradaki boş parça hatadır.
        while len(parcalar) > 1 and not parcalar[-1].strip():
            parcalar.pop()
    elif isinstance(ham, (list, tuple)):
        parcalar = ham
    else:
        return None, ["Kat yükseklikleri: mm cinsinden, noktalı virgülle ayrılmış bir liste olmalı."]
    if len(parcalar) != durak - 1:
        return None, [
            f"Kat yükseklikleri: {sayi_metni(durak)} durak için {sayi_metni(durak - 1)} aralık girilmeli "
            f"( {len(parcalar)} girildi )."
        ]
    sonuc, hata = [], []
    for i, p in enumerate(parcalar):
        if isinstance(p, str):
            p = p.strip()
            if re.fullmatch(r"[+-]?[1-9]\d{0,2}[.,]\d{3}", p):
                hata.append(
                    f"{i + 1}. kat yüksekliği: belirsiz sayı yazımı {p!r}; "
                    "binlik ayracı kullanmayın ( örnek: 3400 )."
                )
                continue
            try:
                p = float(p.replace(",", "."))
            except ValueError:
                p = None
        if (
            not isinstance(p, (int, float))
            or isinstance(p, bool)
            or not math.isfinite(p)
            or p <= 0
            or p > 1e12
        ):
            hata.append(f"{i + 1}. kat yüksekliği: sıfırdan büyük, sonlu bir sayı olmalı.")
        else:
            sonuc.append(izli.sayi(p))  # kotla girişin listesi izli olabilir ( kot_tablosu )
    if hata:
        return None, hata
    toplam = izli.fsum(sonuc)
    if abs(toplam - seyir * 1000.0) > 0.5:
        return None, [
            f"Kat yükseklikleri toplamı {sayi_metni(toplam)} mm, seyir mesafesi "
            f"{sayi_metni(seyir * 1000.0)} mm — iki değer aynı olmalı."
        ]
    return sonuc, []
