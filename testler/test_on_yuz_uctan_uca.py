"""ÖN YÜZ — GERÇEK TARAYICIDA UÇTAN UCA ( 19 Eki )

Eski arayüzün tarayıcı testleri ( TEST 5 arayüz · 6 dosya geri yükleme · 13
canlı hesap ) onunla birlikte kalktı;  bunlar yeni ön yüzün ( on-yuz/,
React ) karşılıklarıdır.  Birim testleri ( vitest ) ve sunucu sözleşmesi
( test_on_yuz_sozlesmesi ) parçaları denetler;  burada parçalar birlikte,
gerçek sunucu ve gerçek tarayıcıyla:

  1  örnek proje:  ekranın hükmü ve çizimleri sunucunun yanıtıyla aynı
  2  canlı hesap:  girdi değişince ekran taze hesabı gösterir, geride kalan
     yanıt öne geçmez;  beyan yükü değişince kabin kütlesi tablodan gelir
  3  proje dosyası:  .uygulama ve .avan kaydet → aç → aynı istek, aynı hesap;
     iki asansör ayrı kalır;  eski dosyanın onay kutusu sunucunun okuduğu seçenek;
     kaldırılan asansörün sonucu ve kapak değeri kalana geçmez ( avanda trafik
     sütununun kartı da gider )
  4  ölçü kutusu:  ölçüye tıkla → kaynakları;  yeni değer → girdi değişir
  5  teslim:  onaysız paket kapalı;  onaylı ZIP iner, içinde PDF ve .uygulama;
     çizimde sorun varken paket kapalı, hesap PDF'i açık
  7  sorunlu çizim:  kural sağlanmasa da çizim ekranda, sorunlu parça kırmızı;
     karttaki soruna tıklanınca tuval onun yerine yakınlaşır;  "Düzeltme öner"
     doğrulanmış düzeltmeleri getirir, "Uygula" kutuya yazar, sorun kalkar;
     girdi değişince eski çizimin düzeltmeleri uygulanamaz
  8  sunucuya ulaşılamazsa:  ekran söyler, "Yeniden dene" sunucu dönünce açar;
     indirme yarıda kopunca da söyler;  kapak önizlemesi pdf.js işçisini kapatır
  9  arıza matrisi:  ekranın konuştuğu her uç × her arıza türü — ekran söyler,
     sayfa çökmez, arıza kalkınca düzelir ( PR'da iki tür;  ARIZA_HEPSI=1 beşi )
  10 kaynak sayacı:  aynı işlemler tekrarlanınca açık işçi, nesne adresi,
     dinleyici ve yoldaki istek büyümez
  11 tarayıcı deposu:  engelliyken de proje açılır, dolunca değişiklik
     sekmede kalır;  ikisinde de ekran uyarır
  12 açılış listesi:  durum bütün projenin ( seçili asansörün değil ) ve
     kayıttaki girdinin hükmü;  iki sekme durumu yazışıp dönmez;  avan listede
  6  adresler:  bilinmeyen proje açılışa döner;  /yeni köke yönlenir
  Hiçbir testte konsol hatası yok.

Seçiciler rol ve ad üzerinden ( aria-label, düğme metni ) — biçime bağlı değil.

Ön yüzün DERLENMİŞ hâlini dener:  kontrol.py ( uctan_uca;  tam denetimde ön
yüz derlendikten sonra ) koşar.  Doğrudan pytest'te KONTROL_UCTAN_UCA=1 ister;
yoksa atlanır ( ve neden atlandığı görünür ).  Program kendi açtığı boş bir
portta koşar:  açık bir programa dokunmaz.
"""

import io
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock
import urllib.request
import zipfile

import ezdxf

from cizim import pafta

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(KOK, "on-yuz", "dist", "index.html")
ZAMAN = 60_000  # ms — çizim ve paket isteği için
#  Avan çizimi isteği ( seçici çare bulucuyu defalarca koşar ):  "mimardan istenecek kot" vakası
#  yerelde ~23 sn, CI makinesinde ~2,5 katı — 60 sn'yi aştı ( 26 Kas, PR #171 ).  Sınır yalnız
#  "sayfa takıldı" bekçisi;  bu istek yoldayken daha uzun beklenir.
AVAN_ZAMAN = 120_000  # ms

ATLA = None
if os.environ.get("KONTROL_UCTAN_UCA") != "1":
    ATLA = "uçtan uca:  kontrol.py uctan_uca ( ya da KONTROL_UCTAN_UCA=1 ) ile koşar"
elif not os.path.isfile(DIST):
    ATLA = "ön yüz derlenmemiş:  python -m araclar.on_yuz_derle"
else:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        ATLA = "playwright kurulu değil"


def _bos_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def yanit_govdesi(yanit):
    """Yanıtın JSON'u.  Akışlı yanıtta ( avan çizimi, application/x-ndjson — 17 Kas ) son satırın
    sonucu;  aşama satırları ( ilerleme ) atlanır."""
    if "application/x-ndjson" not in (yanit.headers.get("content-type") or ""):
        return yanit.json()
    satirlar = [json.loads(s) for s in yanit.text().splitlines() if s.strip()]
    return next(s["sonuc"] for s in reversed(satirlar) if "sonuc" in s)


class Izleyici:
    """Sayfanın istekleri:  hesap ve çizim istek / yanıt çiftleri, yoldaki
    istek sayısı ( sakinleşmeyi beklemek için ) ve konsol hataları."""

    UCLAR = (
        "/api/uygulama/coklu",
        "/api/uygulama/cizimler",
        "/api/avan",
        "/api/avan/cizimler",
        "/api/trafik",
    )

    def __init__(self, sayfa):
        self.sayfa = sayfa
        self.yolda = 0
        #  Yoldaki istekler ( adres, başladığı an ) ve bütün isteklerin sayısı:
        #  sakinleşmezse ileti hangisinin takıldığını ya da durmadan istek
        #  gittiğini söyler ( CI'da bir kez sebebi görünmeden düştü — 21 Eki )
        self.suren = {}
        self.sayi = 0
        #  Sayfa yeniden yüklenirken ( goto / reload ) yoldaki istekler:  yeni
        #  belge gelince iptal olurlar, ama Playwright onlar için ne
        #  requestfinished ne requestfailed gönderir — sayaçta kalırlar.  21 Eki:
        #  "Avan proje" kartı testi reload sırasında yoldaki alanlar isteği yüzünden
        #  60 sn bekleyip düşüyordu ( bilgisayar yüklüyken;  isteği 3 sn
        #  geciktiren sunucuyla her seferinde üretildi ).
        self.eski = set()
        self.ciftler = {u: [] for u in self.UCLAR}
        self.hatalar = []
        sayfa.on("request", self._istek)
        sayfa.on("requestfinished", self._bitti)
        sayfa.on("requestfailed", self._bitti)
        sayfa.on("framenavigated", self._yeni_belge)
        sayfa.on("pageerror", lambda e: self.hatalar.append(f"pageerror:  {e}"))
        sayfa.on("console", lambda m: m.type == "error" and self.hatalar.append(f"console:  {m.text}"))

    def _istek(self, r):
        if r.is_navigation_request() and r.frame == self.sayfa.main_frame:
            self.eski = set(self.suren)
        if "/api/" in r.url:
            self.yolda += 1
            self.sayi += 1
            self.suren[id(r)] = (f"{r.method} {r.url.split('/api/', 1)[1]}", time.time())

    def _yeni_belge(self, cerceve):
        """Yeni belge geldi:  yeniden yüklemeden önce yolda kalanlar iptal oldu."""
        if cerceve != self.sayfa.main_frame:
            return
        for k in self.eski & set(self.suren):
            self.suren.pop(k)
            self.yolda -= 1
        self.eski = set()

    def _bitti(self, r):
        if "/api/" not in r.url or self.suren.pop(id(r), None) is None:
            return  # iptal sayılıp düşülmüş istek geç bitti
        self.yolda -= 1
        uc = next((u for u in self.UCLAR if r.url.endswith(u)), None)
        yanit = r.response() if r.failure is None else None
        if uc and yanit is not None and yanit.ok:
            self.ciftler[uc].append((json.loads(r.post_data or "{}"), yanit_govdesi(yanit)))

    def sakin(self, sure=900):
        """Yolda istek kalmayıp `sure` ms öyle durana kadar bekler ( ön yüz girdiyi
        280 ms bekletip gönderir )."""
        son_hareket = baslangic = time.time()
        ilk_sayi = self.sayi
        #  Sınır bekleme boyunca KALIR ( 27 Kas, PR #172 ):  istek 60 sn'yi geçip bitince sınır
        #  yeniden 60'a iniyor, bitmiş isteğin arkasından "sakinleşmedi" deniyordu ( yolda 0 )
        sinir = self._sinir()
        while time.time() < baslangic + sinir / 1000:
            self.sayfa.wait_for_timeout(100)
            sinir = max(sinir, self._sinir())
            if self.yolda > 0:
                son_hareket = time.time()
            elif (time.time() - son_hareket) * 1000 >= sure:
                return
        simdi = time.time()
        yolda = [f"{ad} ( {simdi - t:.0f} sn )" for ad, t in self.suren.values()]
        raise AssertionError(
            f"sayfa sakinleşmedi:  istekler bitmiyor — beklerken {self.sayi - ilk_sayi} istek gitti, "
            f"yolda {self.yolda}:  {yolda}"
        )

    def _sinir(self):
        """Bekleme sınırı ( ms ):  avan çizimi isteği yoldaysa AVAN_ZAMAN."""
        if any(ad == "POST avan/cizimler" for ad, _t in self.suren.values()):
            return AVAN_ZAMAN
        return ZAMAN

    def son(self, uc):
        self.sakin()
        assert self.ciftler[uc], f"{uc} isteği gitmedi"
        return self.ciftler[uc][-1]


class _SahteSayfa:
    def __init__(self):
        self.main_frame = object()
        self.olay = {}

    def on(self, ad, f):
        self.olay[ad] = f

    def wait_for_timeout(self, ms):
        """Sahte saat:  bekleme saati ilerletir ( saat ve olaylar teste göre )."""
        self.saat[0] += ms / 1000.0
        for an, olay in list(self.zamanli):
            if self.saat[0] >= an:
                self.zamanli.remove((an, olay))
                olay()


class _SahteIstek:
    def __init__(self, sayfa, url, gezinti=False):
        self.url, self.method, self.frame = url, "GET", sayfa.main_frame
        self.failure, self.post_data, self._gezinti = None, None, gezinti

    def is_navigation_request(self):
        return self._gezinti

    def response(self):
        return None


class IzleyiciSayaci(unittest.TestCase):
    """Tarayıcısız:  yoldaki istek sayacı ( 21 Eki — reload sırasında iptal olan
    istek için olay gelmiyor, sayaç takılı kalıyordu )."""

    def test_yeniden_yuklemede_iptal_olan_istek_duser(self):
        s = _SahteSayfa()
        iz = Izleyici(s)
        eski = _SahteIstek(s, "http://x/api/uygulama/alanlar")
        s.olay["request"](eski)
        s.olay["request"](_SahteIstek(s, "http://x/", gezinti=True))  # reload
        s.olay["framenavigated"](s.main_frame)
        yeni = _SahteIstek(s, "http://x/api/uygulama/alanlar")
        s.olay["request"](yeni)
        s.olay["requestfinished"](yeni)
        self.assertEqual((iz.yolda, iz.suren), (0, {}))
        s.olay["requestfinished"](eski)  # geç gelen olay sayacı eksiye düşürmez
        self.assertEqual(iz.yolda, 0)

    def test_avan_istegi_60_sn_yi_gecip_bitince_beklenir(self):
        """Avan çizimi isteği ( AVAN_ZAMAN ) 70 sn sürüp biterse sakin() döner:  sınır istek bitince
        60 sn'ye inmez ( 27 Kas — PR #172'nin uçtan uca koşusu bundan düştü )."""
        s = _SahteSayfa()
        s.saat, s.zamanli = [1000.0], []
        iz = Izleyici(s)
        istek = _SahteIstek(s, "http://x/api/avan/cizimler")
        istek.method = "POST"
        s.olay["request"](istek)
        s.zamanli.append((1070.0, lambda: s.olay["requestfinished"](istek)))
        with mock.patch.object(time, "time", lambda: s.saat[0]):
            iz.sakin()
        self.assertEqual(iz.yolda, 0)
        self.assertGreater(s.saat[0], 1070.0)
        #  120 sn'yi aşan istek yine sakinleşmez
        uzun = _SahteIstek(s, "http://x/api/avan/cizimler")
        uzun.method = "POST"
        s.olay["request"](uzun)
        with mock.patch.object(time, "time", lambda: s.saat[0]), self.assertRaises(AssertionError):
            iz.sakin()

    def test_tek_sayfa_gezintisi_yoldaki_istegi_dusurmez(self):
        s = _SahteSayfa()
        iz = Izleyici(s)
        s.olay["request"](_SahteIstek(s, "http://x/api/avan"))
        s.olay["framenavigated"](s.main_frame)  # pushState:  belge isteği yok
        self.assertEqual(iz.yolda, 1)


def sunucu_uclari():
    """Sunucunun API uçları, KENDİ listesinden ( OpenAPI şeması:  FastAPI 0.141'de app.routes eklenen
    yönlendiricileri sarar, yollarını göstermez )."""
    import warnings

    import main

    with warnings.catch_warnings():
        #  /api/saglik GET ve HEAD aynı işlev:  "Duplicate Operation ID" uyarısı ( zararsız )
        warnings.simplefilter("ignore", UserWarning)
        yollar_ = main.app.openapi()["paths"]
    return {y for y in yollar_ if y.startswith("/api/")}


class ArizaMatrisiKapsami(unittest.TestCase):
    """Tarayıcısız:  sunucunun her API ucu arıza matrisinde — yeni uç matrise girmeden bu test
    geçmez ( 24 Eki:  sessiz hata yolları uç uç bulunuyordu ).  UÇLAR SUNUCUNUN KENDİ LİSTESİNDEN
    ( 21 Kas ):  önce ön yüz kodunda desenle aranıyordu;  paket indirmesi indirAkisli'ye geçince iki
    paket ucu desenden düştü, test sessizce geçmeye devam etti.  Matrise girmeyen uç ARIZA_DISI'nda,
    sebebiyle."""

    ARIZA_DISI = {"/api/saglik": "ön yüz çağırmaz — çalışma izleyicileri içindir"}

    def test_sunucunun_her_ucu_matriste(self):
        import inspect

        uclar = sunucu_uclari()
        self.assertGreater(len(uclar), 15, uclar)
        matris = "".join(
            inspect.getsource(getattr(OnYuzUctanUca, ad))
            for ad in ("test_ariza_matrisi_uygulama", "test_ariza_matrisi_avan", "test_ariza_matrisi_diger")
        )
        eksik = sorted(u for u in uclar - set(self.ARIZA_DISI) if f'"{u}"' not in matris)
        self.assertEqual(eksik, [], "matriste olmayan uçlar")
        #  Muafiyet eskimez:  sunucudan kalkan uç listede kalmaz
        self.assertEqual(sorted(set(self.ARIZA_DISI) - uclar), [], "sunucuda olmayan muafiyet")

    def test_on_yuzun_cagirdigi_uclar_sunucuda(self):
        """Ön yüz kodundaki uç adları sunucuda var ( yazım hatası, kaldırılan uç ).  Desen burada
        yalnız bir alt küme bulur:  eksik bulması bekçiyi zayıflatmaz ( kapsam sunucudan )."""
        import glob

        kaynak = "".join(
            open(p, encoding="utf-8").read()
            for p in glob.glob(os.path.join(KOK, "on-yuz", "src", "**", "*.ts*"), recursive=True)
            if ".test." not in p
        )
        uclar = set(re.findall(r'"(/api/[a-z_/-]+)"', kaynak))
        uclar |= {f"/api/indir/{u}" for u in re.findall(r'(?:indir(?:Akisli)?\(\s*|uc=)"([a-z-]+)"', kaynak)}
        self.assertGreater(len(uclar), 10, uclar)
        self.assertEqual(sorted(uclar - sunucu_uclari()), [], "sunucuda olmayan uçlar")


def katlar_metni(metin):
    """Kot tablosunun metni → durakların yazıldığı gibi kotları ( alttan üste )."""
    return [x.strip() for x in (metin or "").split(";") if x.strip()]


@unittest.skipIf(ATLA, ATLA)
class OnYuzUctanUca(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = _bos_port()
        cls.url = f"http://127.0.0.1:{cls.port}"
        cls.sunucu = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(cls.port),
                "--log-level",
                "warning",
            ],
            cwd=os.path.join(KOK, "hesap"),
            #  Seçicinin disk önbelleği bu sunucuya özel, boş ( avan_secici._Onbellek ):  aynı süreçteki
            #  birim testlerinin aramaları "arama aşamaları görünür" diyen testi bozmasın
            env={**os.environ, "AVAN_SECICI_ONBELLEK": tempfile.mkdtemp(prefix="secici-uctan-uca-")},
        )
        for _ in range(120):
            try:
                with urllib.request.urlopen(cls.url + "/api/saglik", timeout=1):
                    break
            except OSError:
                time.sleep(0.5)
        else:
            cls.sunucu.terminate()
            raise RuntimeError("program açılamadı")
        cls.pw = sync_playwright().start()
        cls.tarayici = cls.pw.chromium.launch()
        with urllib.request.urlopen(cls.url + "/api/uygulama/alanlar", timeout=30) as c:
            cls.sema = json.load(c)
        cls.etiket = {a["anahtar"]: a["etiket"] for g in cls.sema["gruplar"] for a in g["alanlar"]}

    @classmethod
    def tearDownClass(cls):
        cls.tarayici.close()
        cls.pw.stop()
        cls.sunucu.terminate()
        cls.sunucu.wait(timeout=30)

    def setUp(self):
        #  Her test boş bir tarayıcıyla ( projeler localStorage'da )
        self.baglam = self.tarayici.new_context(
            viewport={"width": 1440, "height": 900}, accept_downloads=True
        )
        self.baglam.set_default_timeout(ZAMAN)
        self.sayfa = self.baglam.new_page()
        self.iz = Izleyici(self.sayfa)

    def tearDown(self):
        hatalar = self.iz.hatalar
        self.baglam.close()
        self.assertEqual(hatalar, [], "\n".join(hatalar))

    # ------------------------------------------------------------ yardımcılar
    def ornek_projeyi_ac(self):
        self.sayfa.goto(self.url + "/uygulama/ornek")
        self.sayfa.wait_for_url(re.compile(r"/uygulama/[0-9a-z]{6,}$"))
        self.iz.sakin()

    def ad(self, anahtar):
        """Alanın ekrandaki adı ( şemanın etiketi, açıklamasız ) — on-yuz etiketBol."""
        e = self.etiket[anahtar]
        return e[: e.index("(")].strip() if "(" in e else e.strip()

    def serit_dugmesi(self, ad=None, baslik=None):
        """Şeritteki çizim düğmesi ( ad:  başlığın başı;  baslik:  tam başlık ).  Şeride sığmayıp
        "Diğer"e indiyse ( 20 Kas — B7 ) kutu açılır, oradaki düğme."""
        serit = self.sayfa.get_by_role("navigation", name="Çizimler")
        serit.wait_for()

        def bul(yer):
            if baslik is not None:
                return yer.locator(f'button[title="{baslik}"]')
            return yer.get_by_role("button", name=re.compile("^" + re.escape(ad)))

        if bul(serit).count():
            return bul(serit)
        serit.get_by_role("button", name=re.compile(r"^Diğer çizimler")).click()
        return bul(self.sayfa.get_by_role("dialog", name="Öteki çizimler"))

    def cizimi_ac(self, ad):
        """Tuvalde çizimi açar ( alttaki şerit — tuvalde bir çizim görünür ):  ad başlığın başı."""
        self.serit_dugmesi(ad).click()

    def alan_kutusu(self, anahtar):
        """Alan aramayla öne getirilir ( kapalı grup ya da Gelişmiş'te olsa da )."""
        ara = self.sayfa.get_by_role("complementary", name="Girdiler").get_by_label("Alan ara")
        ara.fill(self.ad(anahtar))
        return self.sayfa.get_by_role("complementary", name="Girdiler").get_by_label(
            self.ad(anahtar), exact=True
        )

    def secim_yap(self, anahtar, gorunen):
        self.alan_kutusu(anahtar).click()
        self.sayfa.get_by_role("option", name=gorunen, exact=True).click()

    def sayaclar(self):
        metin = self.sayfa.get_by_role("complementary", name="Uygunluk").inner_text()
        m = re.search(r"(\d+)\s*uygun değil\s*(\d+)\s*uygun\s*(\d+)\s*bilgi", metin)
        self.assertIsNotNone(m, metin[:300])
        return tuple(int(x) for x in m.groups())

    # ------------------------------------------------------------ 1 örnek proje
    def test_ornek_proje_hukmu_ve_cizimleri_sunucununki(self):
        self.ornek_projeyi_ac()
        _istek, hesap = self.iz.son("/api/uygulama/coklu")
        bolumler = hesap["asansorler"][0]["bolumler"] + (hesap.get("proje_geneli") or [])
        beklenen = (
            sum(b["sonuc"] is not None and b["sonuc"].get("uygun") is False for b in bolumler),
            sum(b["sonuc"] is not None and b["sonuc"].get("uygun") is True for b in bolumler),
            sum(b["sonuc"] is None or b["sonuc"].get("uygun") is None for b in bolumler),
        )
        self.assertEqual(self.sayaclar(), beklenen)

        _istek, cizim = self.iz.son("/api/uygulama/cizimler")
        self.assertTrue(cizim["aktif"], cizim.get("hata"))
        #  Her çizim tuvalde, sunucunun SVG'siyle ( ölçüleri tıklanır )
        self.assertEqual(self.sayfa.locator("[data-cizim]").count(), len(cizim["cizimler"]))
        #  Bütün çizimlerin ölçüleri sayfada ( tuvalde biri görünür — şerit seçer )
        self.assertGreater(self.sayfa.locator("figure[data-cizim] .olcu").count(), 50)
        #  Çizim yazı tipi yüklü ( SVG'nin "CizimYazi"sı;  yoksa Arial'a düşer )
        self.assertTrue(self.sayfa.evaluate("document.fonts.load('12px CizimYazi').then(f => f.length > 0)"))

    # ------------------------------------------------------------ 2 canlı hesap
    def test_canli_hesap_son_girdinin_sonucunu_gosterir(self):
        from motor.ortak import ofis

        self.ornek_projeyi_ac()
        #  İki değişiklik arka arkaya:  ilkinin yanıtı ikincisini ezmemeli
        self.secim_yap("beyan_yuku", "1.000")
        self.secim_yap("beyan_yuku", "630")
        istek, hesap = self.iz.son("/api/uygulama/coklu")
        a = istek["asansorler"][0]
        self.assertEqual(a["beyan_yuku"], "630")
        #  Yük değişti:  kabin kütlesi BOŞ gider ( tablodan ) — silinseydi varsayılan 700 olurdu
        self.assertEqual(a.get("kabin_agirligi"), "")
        tablo = ofis.bos_kabin_kutlesi(630)
        self.assertEqual(hesap["asansorler"][0]["girdi"]["kabin_agirligi"], tablo)
        #  Ekran son hesabın değerini gösterir
        kutu = self.alan_kutusu("kabin_agirligi")
        self.assertEqual(kutu.input_value(), "")
        self.assertEqual(kutu.get_attribute("placeholder"), f"{tablo:,.0f}".replace(",", "."))

    # ------------------------------------------------------------ 3 proje dosyası
    def _hesap_istegi(self):
        istek, hesap = self.iz.son("/api/uygulama/coklu")
        return {k: istek[k] for k in ("asansorler", "proje_geneli", "sabitler")}, hesap

    def test_uygulama_dosyasi_gidis_donus(self):
        self.ornek_projeyi_ac()
        #  İkinci asansör, birinciden farklı
        self.sayfa.get_by_role("button", name="Asansör ekle").click()
        self.iz.sakin()
        self.secim_yap("beyan_yuku", "1.000")
        once, hesap_once = self._hesap_istegi()
        self.assertEqual(len(once["asansorler"]), 2)
        self.assertNotEqual(once["asansorler"][0], once["asansorler"][1])

        self.sayfa.get_by_role("button", name=re.compile("Örnek proje")).first.click()
        with self.sayfa.expect_download() as indirme:
            self.sayfa.get_by_role("button", name="Dosyaya kaydet").click()
        with tempfile.TemporaryDirectory() as klasor:
            dosya = os.path.join(klasor, "proje.uygulama")
            indirme.value.save_as(dosya)
            self.assertEqual(json.load(open(dosya, encoding="utf-8"))["__mod"], "uygulama")
            #  Boş bir tarayıcıda açılır ( başka bilgisayar gibi )
            self.baglam.clear_cookies()
            self.sayfa.evaluate("localStorage.clear()")
            self.sayfa.goto(self.url + "/")
            for u in self.iz.ciftler.values():
                u.clear()
            with self.sayfa.expect_file_chooser() as secici:
                self.sayfa.get_by_role("button", name="Dosya seç").click()
            secici.value.set_files(dosya)
            self.sayfa.wait_for_url(re.compile(r"/uygulama/[0-9a-z]{6,}$"))
        sonra, hesap_sonra = self._hesap_istegi()
        self.assertEqual(sonra, once)
        self.assertEqual(hesap_sonra, hesap_once)

    # ------------------------------------------------------------ kotla giriş
    def _pafta_kotlari(self):
        """Ekrandaki paftaların kot yazıları ( "±0,00", "-7,00" … )."""
        return self.sayfa.evaluate(
            "[...document.querySelectorAll('svg text')].map(x => x.textContent.trim())"
            ".filter(x => /^[±+-]\\d+,\\d\\d$/.test(x))"
        )

    def kuyu_dibi_kotu(self, deger):
        """Kuyu dibi kotu kat tablosundadır ( kotla giriş ):  çekmece açılır, kot yazılır, çekmece
        kapanır ( Girdiler yine görünür ).  25 Kas'tan beri sorunlu çizimin tetiği −1,40:  kabinin
        en alt kısmı kuyu tabanına 485 < 500 mm ( m.5.2.5.8.2 a ) — tek sorun."""
        tablo = self._katlar()
        tablo.get_by_label("Kuyu dibi kotu", exact=True).fill(deger)
        tablo.get_by_role("button", name="Kat tablosunu kapat").click()

    def _katlar(self):
        """Kot tablosu açık ( Ö3 · K5:  panelin yanındaki çekmecede — panelde özet ve
        "Kotları düzenle";  açıkken tuval düşey kesitte )."""
        tablo = self.sayfa.get_by_role("region", name="Kat tablosu")
        if not tablo.count():
            girdiler = self.sayfa.get_by_role("complementary", name="Girdiler")
            girdiler.get_by_label("Alan ara").fill("")  # aramada gruplar süzülür, özet gizlenir
            duzenle = girdiler.get_by_role("button", name="Kotları düzenle")
            if not duzenle.is_visible():
                girdiler.get_by_role("button", name=re.compile("^Kuyu ve katlar")).click()
            duzenle.click()
        tablo.get_by_label("1. durağın kotu", exact=True).wait_for()
        return tablo

    def test_kotla_giris_hesabi_degistirmez_dosyada_kalir(self):
        """Kotla giriş ( KOT_PLANI 6. adım;  2 Kas'tan beri YALNIZ kotla — "Ölçüyle"
        seçici yok ):  örnek proje kotla, türetme sunucuda — ölçüyle girilmiş hâliyle
        aynı sayılar;  kotlar kayınca paftanın kot yazıları kayar, hesap aynı;  dosyada
        kotlar kalır."""
        self.ornek_projeyi_ac()
        sayac = self.sayaclar()
        girdiler = self._katlar()
        self.assertEqual(girdiler.get_by_role("radio", name="Ölçüyle").count(), 0)
        istek, hesap = self._hesap_istegi()
        a, g = istek["asansorler"][0], hesap["asansorler"][0]["girdi"]
        self.assertEqual(a["durak_kotlari"].split("; ")[:2], ["±0,00", "+3,00"])
        self.assertNotIn("seyir_mesafesi", a)
        self.assertEqual(
            (g["durak_adedi"], g["seyir_mesafesi"], g["kuyu_dibi"], g["son_kat_yuksekligi"]),
            (15, 42, 1750, 4250),
        )
        self.assertEqual(self.sayaclar(), sayac)
        #  Mimarın ±0,00'ına:  bütün kotlar −7,00 — hesap aynı, paftanın kotları kayık
        girdiler.get_by_role("button", name="Kaydır").click()
        girdiler.get_by_label("Bütün kotlar ne kadar kaysın ( m )").fill("-7,00")
        girdiler.get_by_role("button", name="Uygula", exact=True).click()
        self.iz.sakin()
        once, hesap_once = self._hesap_istegi()
        self.assertEqual(self.sayaclar(), sayac)
        self.iz.son("/api/uygulama/cizimler")
        kotlar = self._pafta_kotlari()
        for k in ("-7,00", "+35,00", "-8,75"):
            self.assertIn(k, kotlar)
        self.assertNotIn("±0,00", kotlar[:1])
        #  Dosyaya kaydet, boş bir tarayıcıda aç:  kotlar aynen
        self.sayfa.get_by_role("button", name=re.compile("Örnek proje")).first.click()
        with self.sayfa.expect_download() as indirme:
            self.sayfa.get_by_role("button", name="Dosyaya kaydet").click()
        with tempfile.TemporaryDirectory() as klasor:
            dosya = os.path.join(klasor, "kotla.uygulama")
            indirme.value.save_as(dosya)
            self.sayfa.evaluate("localStorage.clear()")
            self.sayfa.goto(self.url + "/")
            for u in self.iz.ciftler.values():
                u.clear()
            with self.sayfa.expect_file_chooser() as secici:
                self.sayfa.get_by_role("button", name="Dosya seç").click()
            secici.value.set_files(dosya)
            self.sayfa.wait_for_url(re.compile(r"/uygulama/[0-9a-z]{6,}$"))
        sonra, hesap_sonra = self._hesap_istegi()
        self.assertEqual(sonra, once)
        self.assertEqual(hesap_sonra, hesap_once)

    def _pafta_yazilari(self):
        return self.sayfa.evaluate(
            "[...document.querySelectorAll('svg text')].map(x => x.textContent.trim())"
        )

    def test_kat_adlari_ve_giris_kati(self):
        """KAT_ADLARI_PLANI 3. adım:  kot tablosunda ad yazılır ( boşu kuraldan, soluk —
        sunucunun "_kot"undan ), kapı düğmesi giriş katını seçer;  pafta adları ve giriş
        katının kotunu yazar;  durak silinince adlar ve giriş kayar;  dosyada kalır.
        Aynı ad paftayı durdurur, hesabı durdurmaz."""
        self.ornek_projeyi_ac()
        girdiler = self._katlar()
        self.assertEqual(
            girdiler.get_by_label("1. durağın adı", exact=True).get_attribute("placeholder"), "0"
        )
        ad = girdiler.get_by_label("1. durağın adı", exact=True)
        ad.fill("OTOPARK")
        ad.press("Enter")
        girdiler.get_by_role("button", name="3. durak giriş katı", exact=True).click()
        self.iz.sakin()
        istek, _h = self._hesap_istegi()
        a = istek["asansorler"][0]
        self.assertEqual((a["durak_adlari"], a["giris_duragi"]), ("OTOPARK", "3"))
        self.assertEqual(
            girdiler.get_by_label("2. durağın adı", exact=True).get_attribute("placeholder"), "-1"
        )
        self.assertEqual(
            girdiler.get_by_role("button", name="3. durak giriş katı", exact=True).get_attribute(
                "aria-pressed"
            ),
            "true",
        )
        self.iz.son("/api/uygulama/cizimler")
        y = self._pafta_yazilari()
        self.assertIn("OTOPARK", y)
        self.assertIn("0  ·  +6,00", y)  # veri tablosu:  giriş katı
        #  Giriş katı silinir:  adı olan 1. durak gider, giriş 3 → 2
        girdiler.get_by_role("button", name="1. durak — sil", exact=True).click()
        self.iz.sakin()
        istek, _h = self._hesap_istegi()
        a = istek["asansorler"][0]
        self.assertNotIn("durak_adlari", a)
        self.assertEqual(a["giris_duragi"], "2")
        #  Aynı ad:  pafta durur, hesap eksiksiz
        _i, temiz = self._hesap_istegi()
        ad = girdiler.get_by_label("1. durağın adı", exact=True)
        ad.fill("1")
        ad.press("Enter")
        self.iz.sakin()
        _i, hesap = self._hesap_istegi()
        self.assertTrue(
            girdiler.get_by_text(re.compile("Kat adları:  iki durağın adı aynı olamaz")).is_visible()
        )
        self.assertEqual(
            [b.get("sonuc") for b in hesap["asansorler"][0]["bolumler"]],
            [b.get("sonuc") for b in temiz["asansorler"][0]["bolumler"]],
        )
        ad.fill("ZEMİN KAT")
        ad.press("Enter")
        self.iz.sakin()
        once, _h = self._hesap_istegi()
        self.assertEqual(once["asansorler"][0]["durak_adlari"], "ZEMİN KAT")
        #  Dosyaya kaydet, boş bir tarayıcıda aç:  adlar ve giriş aynen
        self.sayfa.get_by_role("button", name=re.compile("Örnek proje")).first.click()
        with self.sayfa.expect_download() as indirme:
            self.sayfa.get_by_role("button", name="Dosyaya kaydet").click()
        with tempfile.TemporaryDirectory() as klasor:
            dosya = os.path.join(klasor, "adli.uygulama")
            indirme.value.save_as(dosya)
            self.sayfa.evaluate("localStorage.clear()")
            self.sayfa.goto(self.url + "/")
            for u in self.iz.ciftler.values():
                u.clear()
            with self.sayfa.expect_file_chooser() as secici:
                self.sayfa.get_by_role("button", name="Dosya seç").click()
            secici.value.set_files(dosya)
            self.sayfa.wait_for_url(re.compile(r"/uygulama/[0-9a-z]{6,}$"))
        sonra, _h = self._hesap_istegi()
        self.assertEqual(sonra, once)

    def test_taslak_projeyle_baslanir(self):
        """Açılışın sağında taslak projeler ( lib/taslak — 3 Kas ):  kart tıklanınca YENİ
        proje açılır, taslağın değerleriyle;  hesabın hiçbir bölümü uygun değil değil,
        çizim kurulur;  son projelerde görünür, taslak kartı yerinde kalır."""
        self.sayfa.goto(self.url + "/")
        kart = self.sayfa.get_by_role("link", name="1000 kg · 13 kişi · Makine daireli taslağıyla yeni proje")
        kart.wait_for()
        self.assertEqual(
            self.sayfa.get_by_role("link", name=re.compile("taslağıyla yeni proje$")).count(), 10
        )
        kart.click()
        self.sayfa.wait_for_url(re.compile(r"/uygulama/[0-9a-z]{6,}$"))
        self.iz.sakin()
        istek, hesap = self._hesap_istegi()
        a = istek["asansorler"][0]
        self.assertEqual(
            (a["beyan_yuku"], a["kabin_genisligi"], a["kabin_derinligi"]), ("1000", "1100", "2100")
        )
        self.assertEqual(istek["proje_geneli"]["mk_yok"], "false")
        b = hesap["asansorler"][0]["bolumler"]
        self.assertEqual([x["baslik"] for x in b if (x.get("sonuc") or {}).get("uygun") is False], [])
        _i, cizim = self.iz.son("/api/uygulama/cizimler")
        self.assertTrue(cizim["aktif"], cizim.get("hata"))
        self.assertFalse(cizim.get("hata"))
        self.sayfa.goto(self.url + "/")
        self.assertTrue(
            self.sayfa.get_by_text("1000 kg · 13 kişi · makine daireli ( taslak )").first.is_visible()
        )
        self.assertTrue(kart.is_visible())

    def _odanin_ekrani(self, kapi, bilgi):
        """Makine dairesinin EKRANDAKİ yeri ( piksel ), kapının kutusundan ve çizimle gelen kapı
        bilgisinden:  { s:  piksel / mm , sol , sag , on } — sol / sağ duvarın iç yüzünün x'i, ön
        duvarın iç yüzünün y'si ( ekranda altta;  arka = on − derinlik · s )."""
        b = kapi.bounding_box()
        yatay = bilgi["duvar"] in ("Ön", "Arka")
        s = (b["width"] if yatay else b["height"]) / bilgi["en"]
        if yatay:
            sol = b["x"] - bilgi["konum"] * s
            on = b["y"] if bilgi["duvar"] == "Ön" else b["y"] + b["height"] + bilgi["derinlik"] * s
        else:
            sol = b["x"] + b["width"] if bilgi["duvar"] == "Sol" else b["x"] - bilgi["genislik"] * s
            on = b["y"] + b["height"] + bilgi["konum"] * s
        return {"s": s, "sol": sol, "sag": sol + bilgi["genislik"] * s, "on": on}

    def _kapiyi_surukle(self, kapi, x1, y1, ara=None):
        """Makine dairesi kapısını ortasından tutup ( x1 , y1 ) ekran noktasına sürükler;
        ara:  bırakmadan önce çağrılır ( gölgenin denetimi )."""
        b = kapi.bounding_box()
        x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
        self.sayfa.mouse.move(x, y)
        self.sayfa.mouse.down()
        for i in range(1, 9):
            self.sayfa.mouse.move(x + (x1 - x) * i / 8, y + (y1 - y) * i / 8)
        if ara:
            ara()
        self.sayfa.mouse.up()
        self.iz.sakin()

    def test_makine_dairesi_kapisi_suruklenir(self):
        """17 Kas ( kullanıcı:  "makine dairesindeki kapının yerini sürükleyerek değiştirebilmek
        istiyorum … sağdaki soldaki karşıdaki duvara da geçmesi lazım" ):  makine dairesi planında
        kapı fareyle sürüklenir — kendi duvarı boyunca kayar ( 10 mm adım, ucunda durur ), işaretçi
        başka duvara yaklaşınca o duvara geçer;  bırakılınca duvarı ve "köşeden uzaklık" girdisi
        birlikte yazılır, çizim yeniden kurulur.  Sürüklerken yeni yeri gölgeyle gösterilir.
        Sürüklemeden tıklamak parçanın kutusunu açar ( bugünkü gibi ).
        630-md:  oda 2.600 × 3.800, kapı 800 arka duvarda, köşeden 300."""
        self.sayfa.goto(self.url + "/")
        self.sayfa.get_by_role("link", name="630 kg · 8 kişi · Makine daireli taslağıyla yeni proje").click()
        self.sayfa.wait_for_url(re.compile(r"/uygulama/[0-9a-z]{6,}$"))
        self.sayfa.goto(self.sayfa.url + "?cizim=makine_dairesi")
        kapi = self.sayfa.locator('[data-cizim="makine_dairesi"] [data-parca^="oda_kapisi-"]').first
        kapi.wait_for(state="attached")
        self.iz.sakin()
        golge = self.sayfa.locator('[data-cizim="makine_dairesi"] [data-kapi-golge]')

        def son():
            istek, cizim = self.iz.son("/api/uygulama/cizimler")
            pg = istek["proje_geneli"]
            return pg.get("md_kapi_duvar"), pg.get("md_kapi_konum"), cizim

        def orta(b):
            return b["x"] + b["width"] / 2, b["y"] + b["height"] / 2

        #  Çizimle gelen kapı bilgisi ( ekran odayı bundan bulur )
        def kapi_bilgisi(cizim):
            return next(c["kapi"] for c in cizim["cizimler"] if c["ad"] == "makine_dairesi")

        _istek, cizim = self.iz.son("/api/uygulama/cizimler")
        self.assertEqual(
            kapi_bilgisi(cizim),
            {"duvar": "Arka", "konum": 300, "en": 800, "genislik": 2600, "derinlik": 3800},
        )

        #  1 )  Kendi duvarında:  sağa 80 px
        b0 = kapi.bounding_box()
        x, y = orta(b0)
        self._kapiyi_surukle(kapi, x + 80, y)
        duvar, k, cizim = son()
        self.assertTrue(cizim["aktif"], cizim.get("hata"))
        self.assertIn(duvar, (None, "Arka"))
        self.assertGreater(int(k), 300)
        self.assertEqual(int(k) % 10, 0)
        self.assertGreater(kapi.bounding_box()["x"], b0["x"] + 40)
        self.assertEqual(golge.count(), 0)
        #  2 )  Duvarın ucunda durur ( işaretçi köşeyi yatayda aşsa da arka duvarda kalır )
        x, y = orta(kapi.bounding_box())
        self._kapiyi_surukle(kapi, x + 600, y)
        duvar, k, cizim = son()
        self.assertEqual((duvar, k), ("Arka", "1800"))
        self.assertTrue(cizim["aktif"], cizim.get("hata"))
        self.assertEqual(cizim.get("sorunlar") or [], [])
        #  3 )  SAĞ DUVARA.  Arka duvar ekranda üstte;  yan duvarda köşeden uzaklık ön ( alt )
        #  köşeden ölçülür.  Odanın ekrandaki yeri her adımda yeniden bulunur ( _odanin_ekrani ):
        #  çizim yeniden kurulunca levhadaki ölçeği ve yeri değişebilir
        o = self._odanin_ekrani(kapi, kapi_bilgisi(cizim))
        #  Kapının ortası ön köşeden 3.000 → konum 2.600

        def golgede():
            self.assertEqual(golge.count(), 1)
            self.assertEqual(golge.get_attribute("data-duvar"), "Sağ")
            g = golge.bounding_box()
            self.assertGreater(g["height"], g["width"] * 2)  # düşey duvarda:  boyu eninden uzun
            self.assertAlmostEqual(g["x"], o["sag"], delta=3)

        self._kapiyi_surukle(kapi, o["sag"] + 6, o["on"] - 3000 * o["s"], ara=golgede)
        duvar, k, cizim = son()
        self.assertEqual(duvar, "Sağ")
        self.assertAlmostEqual(int(k), 2600, delta=30)
        #  Yeni yer başka bir kuralı bozabilir ( burada pano aynı duvara sığmaz ):  çizim yine
        #  gelir ( sorunlu çizim — kapı işaretli, sebebi yazılı ), kapı yeniden sürüklenebilir
        self.assertEqual(kapi_bilgisi(cizim)["duvar"], "Sağ")
        self.assertEqual(golge.count(), 0)
        b = kapi.bounding_box()
        self.assertGreater(b["height"], b["width"] * 2)
        #  4 )  KARŞI ( ön ) ve SOL duvar:  yazılan duvar çizimin kullandığı duvardır
        for ad in ("Ön", "Sol"):
            with self.subTest(duvar=ad):
                o = self._odanin_ekrani(kapi, kapi_bilgisi(cizim))
                nokta = (
                    (o["sol"] + 900 * o["s"], o["on"] + 6)
                    if ad == "Ön"
                    else (o["sol"] - 6, o["on"] - 3300 * o["s"])
                )
                self._kapiyi_surukle(kapi, *nokta)
                duvar, k, cizim = son()
                self.assertEqual(duvar, ad)
                bilgi = kapi_bilgisi(cizim)
                self.assertEqual((bilgi["duvar"], bilgi["konum"]), (ad, int(k)))
        #  5 )  Arka duvara geri:  çizim yine sorunsuz
        o = self._odanin_ekrani(kapi, kapi_bilgisi(cizim))
        self._kapiyi_surukle(kapi, o["sol"] + 1200 * o["s"], o["on"] - 3800 * o["s"] - 6)
        duvar, k, cizim = son()
        self.assertEqual(duvar, "Arka")
        self.assertTrue(cizim["aktif"], cizim.get("hata"))
        self.assertEqual(cizim.get("sorunlar") or [], [])
        #  Sürüklemeden tıklamak:  parçanın kutusu ( konumu girdisiyle ) — kapının üstünde "KAPI 800"
        #  yazısı var:  tuval noktanın altındaki parçayı bulur ( parcaBul ), tıklama noktaya yapılır
        self.sayfa.mouse.click(*orta(kapi.bounding_box()))
        kutu = self.sayfa.get_by_role("dialog").filter(has_text="Makine dairesi kapısı")
        kutu.wait_for()
        #  Girdileri sunucudan gelir ( "Girdileri bulunuyor" ):  metin beklenerek okunur
        kutu.get_by_text("köşeden uzaklığı").first.wait_for()

    def _dosyadan_ac(self, alanlar):
        """Eski biçimli proje dosyasını ( alanlar ) boş tarayıcıda açar."""
        govde = {"__mod": "uygulama", "__surum": 1, "alanlar": alanlar}
        with tempfile.TemporaryDirectory() as klasor:
            dosya = os.path.join(klasor, "proje.uygulama")
            with open(dosya, "w", encoding="utf-8") as f:
                json.dump(govde, f, ensure_ascii=False)
            self.sayfa.goto(self.url + "/")
            with self.sayfa.expect_file_chooser() as secici:
                self.sayfa.get_by_role("button", name="Dosya seç").click()
            secici.value.set_files(dosya)
            self.sayfa.wait_for_url(re.compile(r"/uygulama/[0-9a-z]{6,}$"))
        self.iz.sakin()

    def test_birlesik_cizimde_olcu_kendi_asansorunun(self):
        """Ortak kuyu planının son maddesi ( ORTAK_KUYU_PLANI § 8 madde 4 ):  tek kuyunun
        birleşik çiziminde ölçüye tıklanır, ölçü hangi asansörünse onun girdisi;
        değiştirilince değişiklik O asansöre yazılır ( açık sekme 1. asansörken )."""
        from testler.test_grup import ikili

        v = ikili()
        alanlar = {f"m_{k}": str(x) for k, x in v["proje_geneli"].items()}
        alanlar.update(
            mk_proje_adi="TEK KUYU",
            __muk_adet=2,
            __muk_aktif=0,
            __muk_asansorler=[{k: str(x) for k, x in a.items()} for a in v["asansorler"]],
        )
        self._dosyadan_ac(alanlar)
        cizim = self.sayfa.locator('[data-cizim="kuyu_grubu_kuyu_dibi"]')
        self.serit_dugmesi(baslik=cizim.get_attribute("aria-label")).click()
        olculer = cizim.get_by_role("button", name=re.compile(r"^Ölçü "))
        self.assertGreater(olculer.count(), 10)
        bulundu = None
        for n in range(olculer.count() - 1, -1, -1):
            o = olculer.nth(n)
            o.scroll_into_view_if_needed()
            with self.sayfa.expect_response(lambda r: r.url.endswith("/api/uygulama/olcu")) as yanit:
                o.focus()
                self.sayfa.keyboard.press("Enter")
            y = yanit.value.json()
            degisen = [k for k in y.get("kaynaklar") or [] if k["degistirilir"] and k["yer"] == "asansor"]
            if y["aktif"] and y["kendi"]["asansor"] == 1 and degisen:
                bulundu = (o, y, degisen[0]["anahtar"])
                break
            self.sayfa.keyboard.press("Escape")
        self.assertIsNotNone(bulundu, "öbür asansörün değiştirilebilen ölçüsü yok")
        o, y, anahtar = bulundu
        kutu = self.sayfa.get_by_role("dialog", name=re.compile(r"^Ölçü "))
        kutu.get_by_text(re.compile("Öbür asansörün ölçüsü")).wait_for()
        once, _h = self._hesap_istegi()
        kutu.get_by_role("textbox").fill(str(round(y["deger"]) + 20))
        with self.sayfa.expect_response(lambda r: r.url.endswith("/api/uygulama/olcu_degistir")) as yanit:
            kutu.get_by_role("button", name="Uygula").click()
        d = yanit.value.json()
        self.assertTrue(d["aktif"], d)
        self.iz.sakin()
        sonra, _h = self._hesap_istegi()
        degisen = {x["anahtar"] for x in d["degisiklikler"]}
        self.assertIn(anahtar, degisen)
        ortak = set(
            json.loads(urllib.request.urlopen(self.url + "/api/uygulama/alanlar").read())["kuyu_duzeni"][
                "ortak"
            ]
        )
        for k in degisen - ortak:
            self.assertNotEqual(sonra["asansorler"][1].get(k), once["asansorler"][1].get(k), k)
            self.assertEqual(sonra["asansorler"][0].get(k), once["asansorler"][0].get(k), k)

    def test_eski_dosyanin_onay_kutusu_sunucunun_okudugu_secenek(self):
        """24 Eki ( dış inceleme ):  makine yükünün yolu eskiden onay kutusuydu;
        eski dosyanın işaretsizi ( false ) sunucuda "Bina yapısına" okunur
        ( makine_yuk_yolu ).  Ön yüz tanımayıp varsayılana ( "Kılavuz raylara" )
        döndürüyordu:  proje başka bir yük yoluyla hesaplanıyordu."""
        eski = {
            "__mod": "uygulama",
            "__surum": 1,
            "alanlar": {
                "mk_proje_adi": "Eski",
                "m_mk_yok": True,
                "__muk_adet": 1,
                "__muk_asansorler": [{"makine_raya_biniyor": False}],
            },
        }
        self.sayfa.goto(self.url + "/")
        with tempfile.TemporaryDirectory() as klasor:
            dosya = os.path.join(klasor, "eski.uygulama")
            with open(dosya, "w", encoding="utf-8") as f:
                json.dump(eski, f)
            with self.sayfa.expect_file_chooser() as secici:
                self.sayfa.get_by_role("button", name="Dosya seç").click()
            secici.value.set_files(dosya)
            self.sayfa.wait_for_url(re.compile(r"/uygulama/[0-9a-z]{6,}$"))
        istek, _hesap = self.iz.son("/api/uygulama/coklu")
        self.assertEqual(istek["asansorler"][0].get("makine_raya_biniyor"), "Bina yapısına")
        self.assertIn("Bina yapısına", self.alan_kutusu("makine_raya_biniyor").inner_text())
        bildirim = self.sayfa.get_by_role("status").inner_text()
        self.assertIn('"eski.uygulama" açıldı.', bildirim)
        self.assertNotIn("varsayılana döndü", bildirim)

    def test_avan_dosyasi_gidis_donus(self):
        self.sayfa.goto(self.url + "/avan/trafik")
        #  Avan projesi:  bina, tek tip asansör, avan kartları ( ölçüler mm )
        self.sayfa.evaluate(
            """() => localStorage.setItem('asansor:avan', JSON.stringify({
                trafik: {bina_tipi: 'Konut', bina_yuksekligi: '30', yapi_yuksekligi: '31', N: '10', h: '3',
                         hizli1: '20', hizli2: '2'},
                ekNufus: [],
                trafikAsansorleri: [{P: '8', kapi_genisligi: '800', kapi_tipi: 'Teleskopik Otomatik'}],
                ortak: {mk_yok: 'true', temel_a: '20', temel_b: '15'},
                avanAsansorleri: [{tanim: 'A', Hk: '34', kuyu_genisligi: '1800', kabin_boyu: '1400',
                                   kabin_genisligi: '1100'}, {}, {}, {}],
                kapak: {project_title: 'Avan deneme'}}))"""
        )
        self.sayfa.goto(self.url + "/avan/hesaplar")
        once, avan_once = self.iz.son("/api/avan")
        self.assertTrue(any(a.get("aktif") for a in avan_once["asansorler"]), avan_once)

        with self.sayfa.expect_download() as indirme:
            self.sayfa.get_by_role("button", name="Proje dosyası olarak kaydet").click()
        with tempfile.TemporaryDirectory() as klasor:
            dosya = os.path.join(klasor, "proje.avan")
            indirme.value.save_as(dosya)
            self.sayfa.evaluate("localStorage.clear()")
            self.sayfa.goto(self.url + "/avan/hesaplar")
            self.iz.sakin()
            for u in self.iz.ciftler.values():
                u.clear()
            with self.sayfa.expect_file_chooser() as secici:
                self.sayfa.get_by_role("button", name="Proje dosyasını aç").click()
            secici.value.set_files(dosya)
            self.assertIn("açıldı", self.sayfa.get_by_text(re.compile("açıldı")).first.inner_text())
            self.sayfa.get_by_role("link", name=re.compile("Avan hesapları")).click()
            sonra, avan_sonra = self.iz.son("/api/avan")
            self.assertEqual(sonra, once)
            self.assertEqual(avan_sonra, avan_once)

            #  Uygulama kısmı avan dosyasını açmaz:  açık hata, sayfa ve avan projesi yerinde
            avan_kaydi = self.sayfa.evaluate("localStorage.getItem('asansor:avan')")
            self.ornek_projeyi_ac()
            adres = self.sayfa.url
            self.sayfa.get_by_role("button", name=re.compile("Örnek proje")).first.click()
            with self.sayfa.expect_file_chooser() as secici:
                self.sayfa.get_by_role("button", name="Dosyadan aç").click()
            secici.value.set_files(dosya)
            self.sayfa.get_by_text(
                "Bu bir avan projesi dosyası — avan ekranından ya da açılış sayfasından açın."
            ).wait_for()
            self.assertEqual(self.sayfa.url, adres)
            self.assertEqual(self.sayfa.evaluate("localStorage.getItem('asansor:avan')"), avan_kaydi)

            #  Açılış ikisini de alır, avan dosyası avan kısmında açılır
            self.sayfa.goto(self.url + "/")
            with self.sayfa.expect_file_chooser() as secici:
                self.sayfa.get_by_role("button", name="Dosya seç").click()
            secici.value.set_files(dosya)
            self.sayfa.wait_for_url(re.compile(r"/avan/trafik$"))

    def kayitli_asansorler(self):
        """Tarayıcıda kayıtlı projenin asansörleri ( aynı istek önbellekten yanıtlanır,
        ağdan görünmez — durum kaydın kendisinden okunur )."""
        self.iz.sakin()
        kimlik = self.sayfa.url.rstrip("/").rsplit("/", 1)[-1].split("?")[0]
        return self.sayfa.evaluate(f"JSON.parse(localStorage.getItem('asansor:proje:{kimlik}')).asansorler")

    def sekmeler(self):
        return self.sayfa.get_by_role("navigation", name="Asansörler").get_by_role(
            "button", name=re.compile(r"^(?!.*kaldır)")
        )

    def test_kaldirilan_asansorun_sonucu_kalanda_gorunmez(self):
        """Sırayı kaydıran kaldırmada son hesap eski dizilişindir:  sonuç asansöre
        sırasıyla eşlendiği için 1.'nin ( hepsi uygun ) hükümleri 2.'nin
        sekmesinde görünüyordu ( 21 Eki ).  Yeni hesap tutulurken sonuç yok;
        gelince 2.'nin kendi hükmü ( kuyu dibi kotu −1,40:  uygun değil bölüm var )."""
        self.ornek_projeyi_ac()
        self.sayfa.get_by_role("button", name="Asansör ekle").click()
        self.iz.sakin()
        self.kuyu_dibi_kotu("-1,40")
        self.iz.sakin()
        self.assertGreater(self.sayaclar()[0], 0)
        tutulan = []
        self.sayfa.route("**/api/uygulama/coklu", lambda r: tutulan.append(r))
        try:
            self.sayfa.get_by_role("button", name=re.compile(r"asansörünü kaldır$")).first.click()
            #  Girdi gecikmesinden sonra yeni hesap tutulur ( süreyle değil, olunca — 21 Kas )
            self._bekle(lambda: tutulan, "yeni hesap istenmedi")
            metin = self.sayfa.get_by_role("complementary", name="Uygunluk").inner_text()
            m = re.search(r"(\d+)\s*uygun değil\s*(\d+)\s*uygun", metin)
            self.assertFalse(
                m and int(m.group(2)) > 0, f"kaldırılan asansörün hükümleri görünüyor:  {metin[:200]}"
            )
        finally:
            for r in tutulan:
                r.continue_()
            self.sayfa.unroute("**/api/uygulama/coklu")
        self.iz.sakin()
        self.assertGreater(self.sayaclar()[0], 0)

    def test_asansor_eklenir_kaldirilir_geri_alinir(self):
        self.ornek_projeyi_ac()
        ekle = self.sayfa.get_by_role("button", name="Asansör ekle")
        ekle.click()
        ekle.click()
        #  Eklenen asansöre geçilir;  ad kopyalanmaz ( "Asansör 3" )
        self.assertEqual(self.sekmeler().count() - 1, 3)  # ekle düğmesi de bir düğme
        self.assertEqual(
            self.sayfa.get_by_role("button", name="Asansör 3", exact=True).get_attribute("aria-current"),
            "page",
        )
        self.secim_yap("beyan_yuku", "1.000")
        once, _h = self._hesap_istegi()
        self.assertEqual([x.get("beyan_yuku") for x in once["asansorler"]][2], "1000")

        #  Ortadaki kaldırılır:  sıra korunur
        self.sayfa.get_by_role("button", name="Asansör 2 asansörünü kaldır").click()
        sonra, _h = self._hesap_istegi()
        self.assertEqual(sonra["asansorler"], [once["asansorler"][0], once["asansorler"][2]])
        #  Geri alınır:  üç asansör, aynı girdiler
        self.sayfa.get_by_role("status").get_by_role("button", name="Geri al").click()
        self.assertEqual(self.kayitli_asansorler(), once["asansorler"])
        self.assertEqual(self.sekmeler().count() - 1, 3)
        #  Tek asansörde kaldırma düğmesi yok
        for _ in range(2):
            self.sayfa.get_by_role("button", name=re.compile(r"asansörünü kaldır$")).first.click()
        self.assertEqual(self.sayfa.get_by_role("button", name=re.compile(r"asansörünü kaldır$")).count(), 0)

    def kayitli_kapak(self):
        self.iz.sakin()
        kimlik = self.sayfa.url.rstrip("/").rsplit("/", 1)[-1].split("?")[0]
        return self.sayfa.evaluate(f"JSON.parse(localStorage.getItem('asansor:proje:{kimlik}')).kapak")

    def test_kaldirilan_asansorun_kapak_degeri_kalana_gecmez(self):
        """24 Eki ( Codex ):  kapağın asansöre özgü değeri ( "capacity.1" ) asansörün
        sırasına bağlıdır;  1. asansör kaldırılınca kalan 1000 kg'lık asansörün
        tablosuna kaldırılanın değeri basılıyordu.  Kaldırılanınki silinir,
        sonrakiler kayar;  "Geri al" kapağı da döndürür, kapağa yazılınca kapanır."""
        self.ornek_projeyi_ac()
        self.sayfa.get_by_role("button", name="Asansör ekle").click()
        self.secim_yap("beyan_yuku", "1.000")
        self.iz.sakin()
        self.sayfa.get_by_role("button", name=re.compile("Örnek proje")).first.click()
        bilgiler = self.sayfa.get_by_role("dialog", name="Proje bilgileri")
        bilgiler.get_by_role("button", name="Kapak sayfası").click()
        bilgiler.get_by_role("radio", name="1. asansör").click()
        bilgiler.get_by_label("Kapasite", exact=True).fill("1275 kg / 17 kişi")
        bilgiler.get_by_role("radio", name="2. asansör").click()
        bilgiler.get_by_label("Hız", exact=True).fill("1 m/s")
        self.sayfa.keyboard.press("Escape")
        bilgiler.wait_for(state="detached")
        once = {"capacity.1": "1275 kg / 17 kişi", "speed.2": "1 m/s"}
        self.assertEqual(self.kayitli_kapak(), once)

        self.sayfa.get_by_role("button", name=re.compile(r"asansörünü kaldır$")).first.click()
        self.assertEqual([a.get("beyan_yuku") for a in self.kayitli_asansorler()], ["1000"])
        self.assertEqual(self.kayitli_kapak(), {"speed.1": "1 m/s"})
        self.sayfa.get_by_role("status").get_by_role("button", name="Geri al").click()
        self.assertEqual(self.kayitli_kapak(), once)

        #  Kaldırmadan sonra kapağa yazılınca geri alma kapanır:  yazılanı ezerdi
        self.sayfa.get_by_role("button", name=re.compile(r"asansörünü kaldır$")).first.click()
        geri_al = self.sayfa.get_by_role("status").get_by_role("button", name="Geri al")
        self.assertEqual(geri_al.count(), 1)
        self.sayfa.get_by_role("button", name=re.compile("Örnek proje")).first.click()
        kapak = bilgiler.get_by_role("button", name="Kapak sayfası")
        if kapak.get_attribute("aria-expanded") != "true":
            kapak.click()
        bilgiler.get_by_label("İl", exact=True).fill("Konya")
        self.sayfa.keyboard.press("Escape")
        bilgiler.wait_for(state="detached")
        self.assertEqual(geri_al.count(), 0)
        self.assertEqual(self.kayitli_kapak(), {"speed.1": "1 m/s", "city": "Konya"})

    def test_yeni_avan_projesi_oncekini_geri_alir(self):
        self.sayfa.goto(self.url + "/avan/trafik")
        self.sayfa.evaluate(
            """() => localStorage.setItem('asansor:avan', JSON.stringify({
                trafik: {bina_tipi: 'Konut', N: '10'}, ekNufus: [], trafikAsansorleri: [{P: '8'}],
                ortak: {}, avanAsansorleri: [{}, {}, {}, {}], kapak: {project_title: 'Eski avan'}}))"""
        )
        self.sayfa.reload()
        self.iz.sakin()
        kayit = "JSON.parse(localStorage.getItem('asansor:avan'))"
        self.sayfa.get_by_role("button", name="Yeni avan projesi").click()
        #  ( 17 Kas ) Açık avan doluyken önce sorulur
        pencere = self.sayfa.get_by_role("dialog", name="Açık avan projesi kapanacak")
        self.assertIn("Eski avan", pencere.inner_text())
        pencere.get_by_role("button", name="Kaydetmeden devam et").click()
        istek, _y = self.iz.son("/api/trafik")
        self.assertNotIn("bina_tipi", istek["girdiler"])
        #  Yeni projenin tek, boş sütunu:  sütunlar olduğu gibi gider, kapasitesizi
        #  sunucu atar ( ekrandaki numarası korunsun — 21 Eki )
        self.assertEqual(istek["girdiler"]["asansorler"], [{}])
        self.assertEqual(self.sayfa.evaluate(kayit)["kapak"], {})
        self.sayfa.get_by_role("button", name="Geri al").click()
        self.iz.sakin()
        eski = self.sayfa.evaluate(kayit)
        self.assertEqual(
            (eski["trafik"], eski["kapak"]),
            ({"bina_tipi": "Konut", "N": "10"}, {"project_title": "Eski avan"}),
        )

    def test_avan_degisim_penceresi_tek_seferlik(self):
        """18 Kas ( yayın öncesi denetim ):  açılıştaki "Yeni avan başlat" sorusunda "Dosyaya kaydet ve
        devam et" seçenekleri sunucudan bekler.  Sunucuya ulaşılamazsa sebebi söylenir ( pencere eskiden
        sessizce açık kalıyordu );  çift basış TEK dosya indirir, önceki proje "Geri al"da kalır
        ( eskiden devam iki kez koşuyor, ikinci "yeni avan" boş projeyi önceki sayıp kaydı siliyordu )."""
        self.sayfa.goto(self.url + "/")
        self.sayfa.evaluate(
            """() => localStorage.setItem('asansor:avan', JSON.stringify({
                trafik: {bina_tipi: 'Konut', N: '10'}, ekNufus: [], trafikAsansorleri: [{P: '8'}],
                ortak: {}, avanAsansorleri: [{}, {}, {}, {}], kapak: {project_title: 'Eski avan'}}))"""
        )
        self.sayfa.reload()
        indirmeler = []
        self.sayfa.on("download", lambda d: indirmeler.append(d))
        pencere = self.sayfa.get_by_role("dialog", name="Açık avan projesi kapanacak")
        kaydet = pencere.get_by_role("button", name="Dosyaya kaydet ve devam et")
        self.sayfa.route("**/api/secenekler", lambda r: r.fulfill(status=503, body="kapalı"))
        self.sayfa.get_by_role("button", name="Yeni avan başlat").click()
        kaydet.click()
        pencere.get_by_role("alert").filter(has_text="Dosyaya kaydedilemedi").wait_for()
        self.assertIn("Sunucu yanıt vermedi", pencere.inner_text())
        self.assertEqual(indirmeler, [])
        self.sayfa.unroute("**/api/secenekler")
        #  Çift basış ( ekran arada yeniden çizilmez )
        kaydet.evaluate("b => { b.click(); b.click(); }")
        self.sayfa.wait_for_url("**/avan/trafik")
        self._bekle(lambda: len(indirmeler) >= 1, "avan dosyası inmedi")
        self.iz.sakin()
        self.assertEqual(len(indirmeler), 1)
        self.assertTrue(indirmeler[0].suggested_filename.endswith(".avan"), indirmeler[0].suggested_filename)
        self.sayfa.get_by_role("button", name="Geri al").click()
        self.iz.sakin()
        kayit = self.sayfa.evaluate("JSON.parse(localStorage.getItem('asansor:avan'))")
        self.assertEqual(kayit["kapak"], {"project_title": "Eski avan"})
        #  Tarayıcı düşen isteği konsola yazar ( beklenen )
        self.iz.hatalar = [h for h in self.iz.hatalar if "503" not in h]

    def test_ornek_proje_gercek_ve_her_bolumu_uygun(self):
        """Örnek gerçekte var olan bir asansör ( on-yuz/src/lib/ornek.ts ):  hiçbir
        bölüm "uygun değil" değil, çizimler kurulur;  tarayıcıda kalmış ESKİ
        örnek ( boş değerli, sürümsüz ) açılınca yenilenir."""
        self.ornek_projeyi_ac()
        self.assertEqual(self.sayaclar()[0], 0)
        _istek, hesap = self.iz.son("/api/uygulama/coklu")
        self.assertTrue(hesap["ozet"]["tumu_uygun"], hesap["ozet"])
        _istek, cizim = self.iz.son("/api/uygulama/cizimler")
        self.assertTrue(cizim["aktif"], cizim.get("hata"))
        kimlik = self.sayfa.url.rstrip("/").rsplit("/", 1)[-1]
        self.assertEqual(self.kayitli_asansorler()[0].get("beyan_yuku"), "1275")
        self.sayfa.evaluate(
            f"""(() => {{ const k = 'asansor:proje:{kimlik}';
                const p = JSON.parse(localStorage.getItem(k));
                delete p.ornekSurumu;  p.asansorler = [{{}}];
                localStorage.setItem(k, JSON.stringify(p)); }})()"""
        )
        self.sayfa.goto(self.url + "/")
        self.ornek_projeyi_ac()
        self.assertTrue(self.sayfa.url.endswith(kimlik))
        self.assertEqual(self.kayitli_asansorler()[0].get("beyan_yuku"), "1275")

    def test_ornek_proje_tektir_ve_sifirlanir(self):
        self.ornek_projeyi_ac()
        ilk = self.sayfa.url
        ornek = self.kayitli_asansorler()
        self.secim_yap("beyan_yuku", "1.000")
        self.sayfa.goto(self.url + "/")
        self.ornek_projeyi_ac()
        #  Aynı örnek açılır ( yeni kopya değil ), değeri durur
        self.assertEqual(self.sayfa.url, ilk)
        ornekler = self.sayfa.evaluate(
            "JSON.parse(localStorage.getItem('asansor:projeler')).filter(x => x.ornek).length"
        )
        self.assertEqual(ornekler, 1)
        self.assertEqual(self.kayitli_asansorler()[0].get("beyan_yuku"), "1000")
        self.sayfa.get_by_role("button", name="Örneği sıfırla").click()
        self.assertEqual(self.kayitli_asansorler(), ornek)

    def test_iki_sekme_ayni_projeyi_esitler(self):
        self.ornek_projeyi_ac()
        adres = self.sayfa.url
        ikinci = self.baglam.new_page()
        iz2 = Izleyici(ikinci)
        ikinci.goto(adres)
        iz2.sakin()

        def beyan(sayfa):
            return sayfa.get_by_role("complementary", name="Girdiler").get_by_role(
                "combobox", name=self.ad("beyan_yuku"), exact=True
            )

        #  Birinci sekmede değişen ikincide görünür
        self.secim_yap("beyan_yuku", "1.000")
        iz2.sakin()
        ikinci.get_by_role("complementary", name="Girdiler").get_by_label("Alan ara").fill(
            self.ad("beyan_yuku")
        )
        #  Seçim kutusu birimi de gösterir ( 5 Kas, arayüz Ö2:  "800" yerine "800 kg" )
        self.assertEqual(beyan(ikinci).inner_text().strip(), "1.000 kg")
        #  İkincide eklenen asansör birinciye geçer;  birincinin değişikliği ezilmez
        ikinci.get_by_role("button", name="Asansör ekle").click()
        iz2.sakin()
        kayit = self.kayitli_asansorler()
        self.assertEqual(len(kayit), 2)
        self.assertEqual(kayit[0].get("beyan_yuku"), "1000")
        self.assertEqual(self.sekmeler().count() - 1, 2)
        #  Birincide silinince ikinci söyler ve projeyi yeniden yazmaz
        self.sayfa.get_by_role("button", name=re.compile("Örnek proje")).first.click()
        self.sayfa.get_by_role("button", name="Projeyi sil").click()
        self.sayfa.get_by_role("button", name="Sil", exact=True).click()
        uyari = ikinci.get_by_role("alert").filter(has_text="başka bir sekmede silindi")
        uyari.wait_for()
        kimlik = adres.rsplit("/", 1)[-1]
        ikinci.get_by_role("button", name="Asansör ekle").click()
        iz2.sakin()
        self.assertIsNone(ikinci.evaluate(f"localStorage.getItem('asansor:proje:{kimlik}')"))
        self.assertEqual(iz2.hatalar, [])

    # ------------------------------------------------------------ 12 açılış listesi
    #  Sayfanın tarayıcı deposuna yazdıkları ( anahtar → sayı )
    YAZMA_SAYACI = """(() => {
        const yaz = Storage.prototype.setItem;
        window.__yazma = {};
        Storage.prototype.setItem = function (k, v) {
            if (this === window.localStorage) window.__yazma[k] = (window.__yazma[k] || 0) + 1;
            return yaz.call(this, k, v);
        };
    })();"""

    def liste_satiri(self, ad):
        """Açılış listesinde projenin satırı ( sayfa yeniden yüklenir:  liste depodan okunur )."""
        self.sayfa.goto(self.url + "/")
        self.iz.sakin()
        satir = self.sayfa.get_by_role("region", name="Son projeler").get_by_role(
            "button", name=re.compile(ad)
        )
        return re.sub(r"\s+", " ", satir.inner_text()).strip()

    def test_listedeki_durum_butun_projenin(self):
        """24 Eki:  listedeki durum ekranda SEÇİLİ asansörün hükmüydü — ikinci asansör
        hesaplanamazken birinciye geçilince proje "Uygun" görünüyordu.  Liste yalnız
        asansörlerin "uygun değil" bölümlerini saydığından "hesap eksik" ( temel
        genişliği yok ) ve proje geneli "uygun değil" ( topraklama ) de "Uygun"du."""
        self.ornek_projeyi_ac()
        proje = self.sayfa.url
        self.assertRegex(self.liste_satiri("Örnek proje"), r"\bUygun$")
        self.sayfa.goto(proje)
        self.sayfa.get_by_role("button", name="Asansör ekle").click()
        self.iz.sakin()
        self.alan_kutusu("kuyu_genisligi").fill("1000")
        _istek, hesap = self.iz.son("/api/uygulama/coklu")
        self.assertEqual([a["aktif"] for a in hesap["asansorler"]], [True, False])
        self.sekmeler().nth(0).click()
        self.iz.sakin()
        self.assertRegex(self.liste_satiri("Örnek proje"), r"Hesap durdu$")

        #  Yapılamayan zorunlu hesap:  "Uygun" değil
        self.sayfa.goto(proje)
        self.sayfa.get_by_role("button", name=re.compile(r"asansörünü kaldır$")).last.click()
        self.alan_kutusu("temel_a").fill("20")
        _istek, hesap = self.iz.son("/api/uygulama/coklu")
        self.assertEqual(len(hesap["asansorler"]), 1)
        self.assertTrue(hesap["ozet"]["asansorler"][0]["eksik_hesap"], hesap["ozet"])
        self.assertRegex(self.liste_satiri("Örnek proje"), r"Hesap eksik$")

        #  Proje geneli bölüm ( topraklama ) uygun değil:  sayılır
        self.sayfa.evaluate("localStorage.setItem('asansor:ofis', JSON.stringify({beta: '5000'}))")
        self.sayfa.goto(proje)
        self.alan_kutusu("temel_a").fill("2")
        self.alan_kutusu("temel_b").fill("2")
        _istek, hesap = self.iz.son("/api/uygulama/coklu")
        self.assertFalse(hesap["ozet"]["proje_geneli_uygun"], hesap["ozet"])
        self.assertRegex(self.liste_satiri("Örnek proje"), r"1 bölüm uygun değil$")

    def test_iki_sekme_farkli_asansorde_durum_yazisip_donmez(self):
        """24 Eki:  durum sekmeler arası eşitlenen proje kaydına yazılıyordu;  aynı
        proje iki sekmede farklı asansör seçili açıkken her sekme öbürünün yazdığını
        görüp kendi hükmünü yeniden yazıyordu ( 4,5 sn'de sekme başına 1.100 kayıt ).
        Sakin sekmeler hiçbir şey yazmaz;  ikisi aynı ( bütün projenin ) durumu bilir."""
        self.baglam.add_init_script(self.YAZMA_SAYACI)
        self.ornek_projeyi_ac()
        adres = self.sayfa.url
        kimlik = adres.rsplit("/", 1)[1]
        self.sayfa.get_by_role("button", name="Asansör ekle").click()
        self.iz.sakin()
        self.alan_kutusu("kuyu_genisligi").fill("1000")
        self.iz.sakin()
        self.sekmeler().nth(0).click()
        ikinci = self.baglam.new_page()
        iz2 = Izleyici(ikinci)
        ikinci.goto(adres)
        iz2.sakin()
        ikinci.get_by_role("navigation", name="Asansörler").get_by_role(
            "button", name=re.compile(r"^(?!.*kaldır)")
        ).nth(1).click()
        iz2.sakin()
        self.iz.sakin()
        for s in (self.sayfa, ikinci):
            s.evaluate("window.__yazma = {}")
        #  Kasıtlı süre:  olumsuz denetim — bu sürede hiçbir sekme yazmamalı ( olay beklenemez )
        self.sayfa.wait_for_timeout(3000)
        self.assertEqual((self.sayfa.evaluate("window.__yazma"), ikinci.evaluate("window.__yazma")), ({}, {}))
        for s in (self.sayfa, ikinci):
            self.assertEqual(
                s.evaluate(f"JSON.parse(localStorage.getItem('asansor:durum:{kimlik}')).hukum"), "durdu"
            )
        self.assertEqual(iz2.hatalar, [])

    def test_listedeki_durum_kayittaki_girdinin(self):
        """Durum hesaplandığı girdinindir:  girdi değişip sonuç gelmeden sekme
        kapanınca ( burada:  kayıt dışarıdan değişir ) liste eski hükmü göstermez,
        "Hesaplanmadı" der;  proje açılınca yeni girdiyle hesaplanır.  Ofis
        standardı değişince de.  Hesabın durumu "Güncellendi"yi değiştirmez."""
        self.ornek_projeyi_ac()
        proje = self.sayfa.url
        kimlik = proje.rsplit("/", 1)[1]
        kayit = f"JSON.parse(localStorage.getItem('asansor:proje:{kimlik}'))"
        zaman = self.sayfa.evaluate(kayit)["guncellendi"]
        self.assertRegex(self.liste_satiri("Örnek proje"), r"\bUygun$")
        self.sayfa.evaluate(
            f"""(() => {{ const p = {kayit};  p.asansorler[0].kuyu_genisligi = '1000';
                localStorage.setItem('asansor:proje:{kimlik}', JSON.stringify(p)); }})()"""
        )
        self.assertRegex(self.liste_satiri("Örnek proje"), r"Hesaplanmadı$")
        self.sayfa.goto(proje)
        self.iz.sakin()
        self.assertRegex(self.liste_satiri("Örnek proje"), r"Hesap durdu$")
        self.sayfa.evaluate("localStorage.setItem('asansor:ofis', JSON.stringify({beta: '5000'}))")
        self.assertRegex(self.liste_satiri("Örnek proje"), r"Hesaplanmadı$")
        self.assertEqual(self.sayfa.evaluate(kayit)["guncellendi"], zaman)

    def test_avan_son_projelerde(self):
        """24 Eki:  avan kaydediliyordu ama "Son projeler"e hiç girmiyordu.  Avan tek
        projedir:  listede bir satır ( adı kapaktan ), durumu avanın hükmü;  satıra
        tıklanınca avana dönülür.  Ekranı açmak "Güncellendi"yi değiştirmez."""
        self.sayfa.goto(self.url + "/")
        self.assertIn("Henüz proje yok", self.sayfa.get_by_role("region", name="Son projeler").inner_text())
        self.sayfa.get_by_role("link", name=re.compile(r"^Avan proje")).click()
        self.sayfa.wait_for_url(re.compile(r"/avan/trafik$"))
        self.iz.sakin()
        #  Boş avan listede yok
        self.assertNotIn("avan projesi", self.liste_satiri_metni())
        self.sayfa.goto(self.url + "/avan/trafik")
        self.iz.sakin()
        self.sayfa.get_by_label("③ Kat sayısı N").fill("10")
        _istek, trafik = self.iz.son("/api/trafik")
        self.assertTrue(trafik["hata"])
        zaman = self.sayfa.evaluate("localStorage.getItem('asansor:avan-zaman')")
        self.assertRegex(
            self.liste_satiri("Adsız avan projesi"), r"^Adsız avan projesi Avan — az önce Hesap durdu$"
        )
        self.sayfa.get_by_role("region", name="Son projeler").get_by_role(
            "button", name=re.compile("Adsız avan projesi")
        ).click()
        self.sayfa.wait_for_url(re.compile(r"/avan/trafik$"))
        self.iz.sakin()
        self.assertEqual(self.sayfa.get_by_label("③ Kat sayısı N").input_value(), "10")
        self.assertEqual(self.sayfa.evaluate("localStorage.getItem('asansor:avan-zaman')"), zaman)

        #  25 Eki ( dış inceleme ):  kartları dolu ama temel ölçüleri boş — topraklama
        #  yapılamadı ( avan paftası yerine hata kutusu basar );  liste "Uygun" diyordu,
        #  "Avan hesapları" adımı "tamam"dı
        _trafik, avan, satir = self._hesaplanan_avan({"mk_yok": "true"})
        self.assertTrue(all(a["aktif"] for a in avan["asansorler"]), avan["asansorler"])
        self.assertFalse(avan["topraklama"]["aktif"])
        self.assertTrue(satir.endswith("Hesap eksik"), satir)
        self.sayfa.goto(self.url + "/avan/hesaplar")
        self.iz.sakin()
        adim = self.sayfa.get_by_role("navigation", name="Adımlar").get_by_role(
            "link", name=re.compile("Avan hesapları")
        )
        self.assertIn("bg-uyari", adim.locator("span").first.get_attribute("class"))

        #  Hesaplanan avan:  trafiğin verdiği asansörlerin kartları dolu, topraklama
        #  hesaplandı — durum iki hesabın motor hükmünden ( avan hesabı gelince yazılır )
        trafik, avan, satir = self._hesaplanan_avan({"mk_yok": "true", "temel_a": "20", "temel_b": "15"})
        self.assertTrue(avan["topraklama"]["aktif"])
        self.assertTrue(
            satir.startswith(f"Avan deneme Avan {len(trafik['avan_koprusu']['asansorler'])} "), satir
        )
        self.assertTrue(satir.endswith(self._rozet(trafik["proje_hukmu"], avan["proje_hukmu"])), satir)

    @staticmethod
    def _rozet(*hukumler):
        """Listenin rozeti:  hükümlerin ağırı ( lib/durum avanHukmu ), Acilis'in metniyle."""
        sira = ["durdu", "uygun_degil", "eksik", "uygun"]
        durum = min((h["durum"] for h in hukumler), key=sira.index)
        sayi = sum(h["uygun_degil"] for h in hukumler)
        return {
            "durdu": "Hesap durdu",
            "eksik": "Hesap eksik",
            "uygun_degil": f"{sayi} bölüm uygun değil" if sayi else "Uygun değil",
            "uygun": "Uygun",
        }[durum]

    def _avan_kaydi(self, ortak):
        """Kartları dolu avan tarayıcıya yazılır ( 'ortak':  bina geneli;  trafik 8 kişi, iki asansör )."""
        self.sayfa.evaluate(
            """ortak => { const kart = {Hk: '34', kuyu_genisligi: '1800', kabin_boyu: '1400', kabin_genisligi: '1100'};
                localStorage.setItem('asansor:avan', JSON.stringify({
                trafik: {bina_tipi: 'Konut', bina_yuksekligi: '30', yapi_yuksekligi: '31', N: '10', h: '3',
                         hizli1: '20', hizli2: '2'},
                ekNufus: [],
                trafikAsansorleri: [{P: '8', kapi_genisligi: '800', kapi_tipi: 'Teleskopik Otomatik'}],
                ortak,
                avanAsansorleri: [{tanim: 'A', ...kart}, {tanim: 'B', ...kart}, {tanim: 'C', ...kart}, {tanim: 'D', ...kart}],
                kapak: {project_title: 'Avan deneme'}})); }""",
            ortak,
        )

    def test_avan_makine_dairesi_kapisi_suruklenir(self):
        """17 Kas ( kullanıcı, avanda:  "kapıyı tutunca tuval kayıyor … sağdaki soldaki karşıdaki
        duvara da geçmesi lazım" ):  makine dairesi kapısı avan çiziminde de sürüklenir — duvarı
        ve yeri kartın elle ayarına yazılır ( cizim_ayarlari:  md_kapi_duvar, md_kapi_konum ),
        seçici isteğin proje_geneli'sinde aynen kullanır, soldaki "elle ayarlanan" listesinde
        görünür.  ( Uygun olmayan yerin reddi:  test_avan_cizim_ucu, test_avan_secici. )"""
        self.sayfa.goto(self.url + "/")
        self._avan_kaydi({"mk_yok": "false"})
        self.sayfa.evaluate(
            """() => { const p = JSON.parse(localStorage.getItem('asansor:avan'));
                const kotlar = Array.from({length: 11}, (_, i) => i ? `+${i * 3},00` : '±0,00').join('; ');
                p.avanAsansorleri = p.avanAsansorleri.map(a => ({...a, kuyu_genisligi: '2050', kuyu_derinligi: '1850', durak_kotlari: kotlar,
                    kuyu_dibi_kotu: '-1,50', kuyu_tavani_kotu: '+33,80', md_zemini_kotu: '+33,95'}));
                localStorage.setItem('asansor:avan', JSON.stringify(p)); }"""
        )
        self.sayfa.goto(self.url + "/avan/cizimler")
        _istek, yanit = self.iz.son("/api/avan/cizimler")
        self.assertEqual(yanit["durum"], "uygun", {k: v for k, v in yanit.items() if k != "cizim"})
        kapi = self.sayfa.locator('[data-cizim="makine_dairesi"] [data-parca^="oda_kapisi-"]').first
        #  Çizim şeridinden makine dairesi planına geçilir
        self.sayfa.get_by_role("button", name=re.compile("MAKİNE DAİRESİ PLANI", re.I)).first.click()
        kapi.wait_for(state="visible")
        self.iz.sakin()
        ilk = int(yanit["istek"]["proje_geneli"].get("md_kapi_konum") or 300)
        b = kapi.bounding_box()
        x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
        self._kapiyi_surukle(kapi, x + 60, y)
        _istek, yanit = self.iz.son("/api/avan/cizimler")
        self.assertEqual(yanit["durum"], "uygun", {k: v for k, v in yanit.items() if k != "cizim"})
        yeni = int(yanit["istek"]["proje_geneli"]["md_kapi_konum"])
        self.assertGreater(yeni, ilk)
        self.assertEqual(yeni % 10, 0)
        self.assertGreater(kapi.bounding_box()["x"], b["x"] + 20)
        self.assertIn("Makine dairesi kapısının köşeden uzaklığı", self.sayfa.inner_text("body"))

        def ayar():
            return self.sayfa.evaluate(
                "() => JSON.parse(localStorage.getItem('asansor:avan')).avanAsansorleri[0].cizim_ayarlari"
            )

        self.assertEqual(ayar(), f"md_kapi_duvar=Arka;md_kapi_konum={yeni}")
        #  BAŞKA DUVARA ( sol ):  odanın ölçüleri çizimle gelen kapı bilgisinden
        bilgi = next(c["kapi"] for c in yanit["cizim"]["cizimler"] if c["ad"] == "makine_dairesi")
        o = self._odanin_ekrani(kapi, bilgi)
        self._kapiyi_surukle(kapi, o["sol"] - 6, o["on"] - (bilgi["derinlik"] - 500) * o["s"])
        _istek, yanit = self.iz.son("/api/avan/cizimler")
        self.assertEqual(yanit["durum"], "uygun", {k: v for k, v in yanit.items() if k != "cizim"})
        self.assertNotIn("kapi_reddi", yanit)
        pg = yanit["istek"]["proje_geneli"]
        self.assertEqual(pg["md_kapi_duvar"], "Sol")
        self.assertEqual(ayar(), f"md_kapi_duvar=Sol;md_kapi_konum={pg['md_kapi_konum']}")
        b = kapi.bounding_box()
        self.assertGreater(b["height"], b["width"] * 2)
        self.assertEqual(self.sayfa.locator("[data-kapi-reddi]").count(), 0)

    def _hesaplanan_avan(self, ortak):
        """Kartları dolu avan açılır;  ( trafik, avan, liste satırı )."""
        self._avan_kaydi(ortak)
        self.sayfa.goto(self.url + "/avan/hesaplar")
        _istek, avan = self.iz.son("/api/avan")
        _istek, trafik = self.iz.son("/api/trafik")
        return trafik, avan, self.liste_satiri("Avan deneme")

    def test_avan_mimari_iki_adimda_ayni(self):
        """17 Kas ( kullanıcı:  "kuyu genişliği avan hesapları kısmında, kuyu derinliği çizimler
        kısmında" ):  mimari ve bina blokları Avan hesapları ile Çizimler'de aynı kutularla, aynı
        sırayla;  birinde yazılan ötekinde görünür.  Temel ölçüleri yalnız hesapta ( Topraklama )."""
        self.sayfa.goto(self.url + "/")
        self._avan_kaydi({"mk_yok": "false"})

        def kutular(adim):
            self.sayfa.goto(self.url + f"/avan/{adim}")
            yan = self.sayfa.locator("aside")
            yan.get_by_label("Kuyu derinliği").wait_for()
            return yan.evaluate(
                """y => [...y.querySelectorAll('section, div')].filter(b => /· mimari|^Bina/.test(b.querySelector('h2, h3, p, span')?.innerText ?? ''))
                       .length && [...y.querySelectorAll('input, button[role=switch]')]
                       .map(e => e.getAttribute('aria-label') || document.querySelector(`label[for="${e.id}"]`)?.innerText || '')
                       .filter(s => /Kuyu|kot|Döşeme|döşeme|Makine dairesi|yükseklik|Son kat|KY/.test(s))"""
            )

        hesap, cizim = kutular("hesaplar"), kutular("cizimler")
        self.assertEqual(hesap, cizim)
        for ad in (
            "Kuyu genişliği",
            "Kuyu derinliği",
            "Makine dairesi iç yüksekliği",
        ):
            self.assertIn(ad, hesap)
        #  Hesapta yazılan derinlik çizimde
        self.sayfa.goto(self.url + "/avan/hesaplar")
        self.sayfa.locator("aside").get_by_label("Kuyu derinliği").fill("2350")
        self.iz.sakin()
        self.sayfa.goto(self.url + "/avan/cizimler")
        self.assertEqual(self.sayfa.locator("aside").get_by_label("Kuyu derinliği").input_value(), "2350")
        #  Temel yalnız hesapta
        self.assertEqual(self.sayfa.get_by_label("Temel uzunluğu a").count(), 0)
        self.sayfa.goto(self.url + "/avan/hesaplar")
        self.sayfa.get_by_label("Temel uzunluğu a").wait_for()

    def test_avan_kotlari_klavyeden(self):
        """17 Kas ( kullanıcı:  "kotları girmeye çalıştığımda ilk başta açılan trafik hesabında
        giremiyorum" ):  yeni avan projesinde Katlar tablosunda yazılacak satır yoktu, "Durak ekle"
        de yalnız kot varken çıkıyordu.  Şimdi boş tabloda en alt durağın kutusu var;  Enter bir
        kat yukarıya durak ekler ( son aralık kadar, ilkinde 3,00 m ) ve ona geçer — kotlar
        klavyeden art arda yazılır.  "Durak ekle" hep görünür;  ↓ alttaki durağa döner."""
        self.sayfa.goto(self.url + "/")
        self.sayfa.get_by_role("link", name=re.compile("Avan proje")).click()
        self.sayfa.wait_for_url(re.compile(r"/avan/trafik$"))
        ilk = self.sayfa.get_by_label("1. durağın kotu", exact=True)
        ilk.wait_for()
        self.assertEqual((ilk.input_value(), ilk.get_attribute("placeholder")), ("", "±0,00"))
        self.assertEqual(self.sayfa.get_by_label("2. durağın kotu", exact=True).count(), 0)
        self.assertTrue(self.sayfa.get_by_role("button", name="Durak ekle").is_visible())

        def odakta():
            return self.sayfa.evaluate("document.activeElement?.getAttribute('aria-label')")

        ilk.fill("0,00")
        ilk.press("Enter")
        ikinci = self.sayfa.get_by_label("2. durağın kotu", exact=True)
        ikinci.wait_for()
        self.assertEqual(odakta(), "2. durağın kotu")
        self.assertEqual(ikinci.input_value(), "+3,00")
        #  Önerilen kot seçili:  yazılan onun yerine geçer
        self.sayfa.keyboard.type("3,20")
        self.sayfa.keyboard.press("Enter")
        ucuncu = self.sayfa.get_by_label("3. durağın kotu", exact=True)
        ucuncu.wait_for()
        self.assertEqual((odakta(), ucuncu.input_value()), ("3. durağın kotu", "+6,40"))
        self.sayfa.keyboard.type("6,20")
        #  ↓ alttaki durak;  "Durak ekle" en üste ( son aralık:  3.000 )
        self.sayfa.keyboard.press("ArrowDown")
        self.assertEqual(odakta(), "2. durağın kotu")
        self.sayfa.get_by_role("button", name="Durak ekle").click()
        dorduncu = self.sayfa.get_by_label("4. durağın kotu", exact=True)
        dorduncu.wait_for()
        self.assertEqual((odakta(), dorduncu.input_value()), ("4. durağın kotu", "+9,20"))
        #  Yazılanlar projede ve trafik hesabında
        self.iz.sakin()
        kot = self.sayfa.evaluate(
            "JSON.parse(localStorage.getItem('asansor:avan')).avanAsansorleri[0].durak_kotlari"
        )
        self.assertEqual(katlar_metni(kot), ["0,00", "3,20", "6,20", "+9,20"])
        istek, _yanit = self.iz.son("/api/trafik")
        self.assertEqual(katlar_metni(istek["girdiler"]["durak_kotlari"]), ["0,00", "3,20", "6,20", "+9,20"])

    def test_avan_hizmet_araligi(self):
        """17 Kas ( kullanıcı:  "biri −1'e iniyor biri inmiyor senaryosunu da yapabilmemiz lazım" ):
        bodrumlu binada iki asansör tipi;  2. sütun bodruma inmez ( en alt durak:  giriş ).
        Trafik her asansörü kendi aralığıyla hesaplar;  avan kartına tablonun o dilimi gider
        ( durak sayısı, seyir ), kartta hizmet ettiği duraklar yazar."""
        self.sayfa.goto(self.url + "/")
        kart = {"Hk": "", "kuyu_genisligi": "1800", "kabin_boyu": "1400", "kabin_genisligi": "1100"}
        kot = "-3,00; ±0,00; +3,00; +6,00; +9,00"
        self.sayfa.evaluate(
            """([kart, kot]) => localStorage.setItem('asansor:avan', JSON.stringify({
                trafik: {bina_tipi: 'Konut', bina_yuksekligi: '12', yapi_yuksekligi: '13', hizli1: '8', hizli2: '2'},
                ekNufus: [],
                trafikAsansorleri: [
                    {P: '8', kapi_genisligi: '800', kapi_tipi: 'Teleskopik Otomatik'},
                    {P: '6', kapi_genisligi: '800', kapi_tipi: 'Teleskopik Otomatik', alt_durak: '2'}],
                ortak: {mk_yok: 'true'},
                avanAsansorleri: [
                    {tanim: 'A', ...kart, durak_kotlari: kot, kuyu_dibi_kotu: '-4,60', kuyu_tavani_kotu: '+13,20'},
                    {tanim: 'B', ...kart, durak_kotlari: kot, kuyu_dibi_kotu: '-1,60', kuyu_tavani_kotu: '+13,20'},
                    {}, {}],
                kapak: {project_title: 'Hizmet aralığı'}}))""",
            [kart, kot],
        )
        self.sayfa.goto(self.url + "/avan/trafik")
        #  Sütunun aralığı seçim kutusunda ( tablonun durakları )
        secim = self.sayfa.get_by_label("2. asansör En alt durak")
        secim.wait_for()
        self.assertIn("2. durak", secim.inner_text())
        _istek, t = self.iz.son("/api/trafik")
        self.assertIsNone(t.get("hata"), t.get("hata"))
        a, b = t["avan_koprusu"]["asansorler"][:2]
        self.assertEqual((a["kat"]["alt"], a["kat"]["durak"], a["bodrum"]), (1, 5, 1))
        self.assertEqual((b["kat"]["alt"], b["kat"]["durak"], b["bodrum"]), (2, 4, 0))
        self.assertAlmostEqual(a["toplam_seyahat"], 12.0, places=9)
        self.assertAlmostEqual(b["toplam_seyahat"], 9.0, places=9)
        #  Sütunun kilitli kat kutuları asansörün kendi düzenini yazar
        self.assertEqual(self.sayfa.get_by_label("2. asansör Durak").input_value(), "4")
        #  Bodrumlu sütunda durak toplamı bodrum dahil, bodrum açıkça yazılır ( tablodaki 5 durak )
        self.assertEqual(self.sayfa.get_by_label("1. asansör Durak").input_value(), "5 ( 1 bodrum )")

        self.sayfa.goto(self.url + "/avan/hesaplar")
        istek, avan = self.iz.son("/api/avan")
        asl = istek["girdiler"]["asansorler"]
        self.assertEqual(asl[0]["durak_kotlari"], kot)
        self.assertEqual(asl[1]["durak_kotlari"], "±0,00; +3,00; +6,00; +9,00")
        self.assertEqual(asl[1]["giris_duragi"], "1")
        self.assertEqual([avan["kotlar"][i]["durak"] for i in (0, 1)], [5, 4])
        self.assertEqual([u for u in avan["uyarilar"] if "kat düzeni" in u], [])
        #  B'nin kartı:  hizmet ettiği duraklar ±0,00 … +9,00
        self.sayfa.get_by_role("button", name=re.compile("^B")).first.click()
        hizmet = self.sayfa.locator("[data-hizmet-araligi]")
        hizmet.filter(has_text="4 durak").wait_for()
        self.assertIn("±0,00 … +9,00", hizmet.inner_text())

    def test_avan_arama_asamalari(self):
        """17 Kas ( kullanıcı:  "beklerken geri bildirim verelim … doğru yapmamız gerekiyor" ):
        uzun aramada Çizimler adımı aramanın GERÇEK aşamalarını gösterir ( sunucu akıtır —
        avan_secici.Ilerleme ).  Liste sonuç gelince kaybolur;  akışlı istek olağan biter
        ( izleyici yalnız biten isteğin yanıtını kaydeder — Chromium okuyucuyla okunan uzun
        akışı "kesildi" sayıyordu, ön yüz XHR'ye geçti )."""
        self.sayfa.goto(self.url + "/")
        self.sayfa.evaluate(
            """() => localStorage.setItem('asansor:avan', JSON.stringify({
                trafik: {bina_tipi: 'Konut', bina_yuksekligi: '16', yapi_yuksekligi: '17', hizli1: '8', hizli2: '2'},
                ekNufus: [],
                trafikAsansorleri: [{P: '8', kapi_genisligi: '800', kapi_tipi: 'Teleskopik Otomatik'}],
                ortak: {mk_yok: 'true'},
                avanAsansorleri: [
                    {tanim: 'A', kuyu_genisligi: '2350', kuyu_derinligi: '1850',
                     durak_kotlari: '±0,00; +3,00; +6,00; +9,00; +12,00; +15,00',
                     kuyu_dibi_kotu: '-1,50', kuyu_tavani_kotu: '+18,70'},
                    {}, {}, {}],
                kapak: {project_title: 'Aşamalar'}}))"""
        )
        self.sayfa.goto(self.url + "/avan/cizimler")
        #  Geniş kuyuda kuyu üstü yetmez:  arama birkaç saniye sürer ( yerleşim → küçültme → doğrulama ).
        #  Son kat 3.700 ( 24 Kas:  4.200 artık yetiyor;  25 Kas küpeşte tavana asılı parçalardan da
        #  içeri alınınca 3.800 de yetiyor — test_avan_cizim_ucu.GENIS_YETMEZ )
        liste = self.sayfa.locator("[data-arama-asamalari]")
        liste.filter(has_text="Hazır asansör seçildi").wait_for()
        self.assertIn("Asansör seçiliyor", liste.inner_text())
        self.assertGreaterEqual(liste.locator("[data-asama]").count(), 2)
        _istek, yanit = self.iz.son("/api/avan/cizimler")
        self.assertEqual(yanit["durum"], "gereken", yanit)
        self.sayfa.wait_for_selector("text=mimardan istenecek")
        self.assertEqual(liste.count(), 0)
        self.assertEqual(self.iz.hatalar, [])

    def test_avan_paketi_aranmamis_asansoru_sorar(self):
        """17 Kas ( yayın öncesi denetim ):  paket çizimi istenen asansörün seçicisini koşar;
        Çizimler adımında bulunmamışsa ( dar kuyuda dakikalar ) önce sorulur:  Çizimlere git ·
        Yine de indir · Vazgeç.  Aranmışsa ( bulundu ya da çizilemiyor ) sormadan iner."""
        self.sayfa.goto(self.url + "/")
        #  Kuyu bu teste özgü ( tavan +18,60 — kuyu üstü yetmez ):  başka testin araması sunucunun
        #  önbelleğinde olurdu.
        #  Avan hesabı eksiksiz ( kabin ):  eksik avanla paket kapalıdır ( test_eksik_avanda_paket_kapali )
        self.sayfa.evaluate(
            """() => localStorage.setItem('asansor:avan', JSON.stringify({
                trafik: {bina_tipi: 'Konut', bina_yuksekligi: '16', yapi_yuksekligi: '17', hizli1: '8', hizli2: '2'},
                ekNufus: [],
                trafikAsansorleri: [{P: '8', kapi_genisligi: '800', kapi_tipi: 'Teleskopik Otomatik'}],
                ortak: {mk_yok: 'true', temel_a: '20', temel_b: '15'},
                avanAsansorleri: [
                    {tanim: 'A', kuyu_genisligi: '2350', kuyu_derinligi: '1850',
                     durak_kotlari: '±0,00; +3,00; +6,00; +9,00; +12,00; +15,00',
                     kuyu_dibi_kotu: '-1,50', kuyu_tavani_kotu: '+18,60',
                     kabin_boyu: '1400', kabin_genisligi: '1100'},
                    {}, {}, {}],
                kapak: {project_title: 'Paket'}}))"""
        )
        self.sayfa.goto(self.url + "/avan/trafik")
        self.iz.son("/api/avan")
        indir = self.sayfa.get_by_role("button", name="Projeyi indir")
        self._bekle(indir.is_enabled, "avan paketi indirilemiyor")
        paket_istekleri = []
        self.sayfa.on("request", lambda r: "/api/indir/proje-dwg" in r.url and paket_istekleri.append(r))
        indir.click()
        pencere = self.sayfa.get_by_role("dialog")
        pencere.filter(has_text="henüz aranmadı").wait_for()
        satir = pencere.locator("[data-paket-asansorleri] li")
        self.assertEqual(satir.count(), 1)
        self.assertIn("aranmadı", satir.first.inner_text())
        pencere.get_by_role("button", name="Vazgeç").click()
        pencere.wait_for(state="detached")
        self.assertEqual(paket_istekleri, [])
        #  YARIŞ ( 17 Kas — ön yüz denetimi ):  pencere açıkken girdi başka sekmede değişir
        #  ( eşitleme ) — sonuçlar yenilenir;  pencere kapanır, eski sonuçla paket gitmez
        indir.click()
        pencere.filter(has_text="henüz aranmadı").wait_for()
        self.sayfa.evaluate(
            """() => { const p = JSON.parse(localStorage.getItem('asansor:avan'));
                p.ortak.temel_a = '21';  const m = JSON.stringify(p);
                localStorage.setItem('asansor:avan', m);
                window.dispatchEvent(new StorageEvent('storage',
                    {key: 'asansor:avan', newValue: m, storageArea: localStorage})); }"""
        )
        pencere.wait_for(state="detached")
        self.iz.sakin()
        self.assertEqual(paket_istekleri, [])
        #  Çizimlere git:  arama orada yapılır ( kuyu üstü yetmiyor — mimardan istenecek )
        indir.click()
        pencere.get_by_role("button", name="Çizimlere git").click()
        self.sayfa.wait_for_url("**/avan/cizimler")
        _istek, yanit = self.iz.son("/api/avan/cizimler")
        self.assertEqual(yanit["durum"], "gereken", yanit)
        #  Aranmış ( çizilemiyor ):  sormadan iner, notu başlıkta.  ÇİFT BASIŞ ( 17 Kas ):  tek paket
        with self.sayfa.expect_download(timeout=ZAMAN) as d:
            #  Üç basış aynı anda ( ekran arada yeniden çizilmez — korumasız sürümde üç paket gidiyordu )
            indir.evaluate("b => { b.click(); b.click(); b.click(); }")
        #  Soru sorulmaz ( aranmış );  uzun pakette ilerleme penceresi ( 20 Kas ) olabilir — o soru değil
        self.assertEqual(self.sayfa.get_by_role("dialog").filter(has_text="henüz aranmadı").count(), 0)
        self.assertTrue(d.value.suggested_filename.endswith(".zip"))
        self.assertEqual(len(paket_istekleri), 1)
        #  Kâğıt eni ( 19 Kas ):  seçilmedikçe ofisin şablonu — 60 cm
        self.assertEqual(json.loads(paket_istekleri[0].post_data)["kagit"], 600)

    def test_eksik_avanda_paket_kapali(self):
        """18 Kas ( yayın öncesi denetim ):  avan hesabı eksikken "Projeyi indir" kapalı, sebebi
        üstünde yazar ( sunucunun listesi — avan_hesabi.teslim_eksikleri;  paket ucu da aynısıyla
        reddeder ).  Eksik avanla iniyordu:  çizim tam görünürken hesap sayfası ve elektrik projesi
        eksikti.  Kabin "Çizimin kabini" ile doldurulunca açılır."""
        self.sayfa.goto(self.url + "/")
        self.sayfa.evaluate(
            """() => localStorage.setItem('asansor:avan', JSON.stringify({
                trafik: {bina_tipi: 'Konut', bina_yuksekligi: '30', yapi_yuksekligi: '31', N: '10', h: '3',
                         hizli1: '20', hizli2: '2'},
                ekNufus: [],
                trafikAsansorleri: [{P: '8', kapi_genisligi: '800', kapi_tipi: 'Teleskopik Otomatik'}],
                ortak: {mk_yok: 'true', temel_a: '20', temel_b: '15'},
                avanAsansorleri: [{tanim: 'A', Hk: '34', kuyu_genisligi: '1800'},
                                  {tanim: 'B', Hk: '34', kuyu_genisligi: '1800', kabin_boyu: '1400',
                                   kabin_genisligi: '1100'}, {}, {}],
                kapak: {project_title: 'Eksik avan'}}))"""
        )
        self.sayfa.goto(self.url + "/avan/hesaplar")
        _istek, avan = self.iz.son("/api/avan")
        self.assertTrue(
            any("Kabin boyu" in x for x in avan["teslim_eksikleri"]), avan.get("teslim_eksikleri")
        )
        indir = self.sayfa.get_by_role("button", name="Projeyi indir")
        self.assertTrue(indir.is_disabled())
        self.assertIn("Kabin boyu", indir.get_attribute("title") or "")
        self.sayfa.get_by_role("button", name=re.compile("Çizimin kabini")).click()
        self._bekle(indir.is_enabled, "eksik giderilince paket açılmadı")
        _istek, avan = self.iz.son("/api/avan")
        self.assertEqual(avan["teslim_eksikleri"], [])

    def test_avan_sekmesinde_obur_asansorun_cizimi_kalmaz(self):
        """18 Kas ( yayın öncesi denetim ):  sekme değişince yeni asansör aranırken ekranda önceki
        asansörün çizimi kalıyordu ( keepPreviousData ) — B sekmesinde A'nın çizimi "yükleniyor" diye
        duruyor, üstünde değiştirilen ölçü A'nın isteğinden B'nin kartına yazılıyordu.  Artık B
        aranırken çizim yok, arama görünür;  sonra B'nin kendi çizimi;  A'ya dönünce A'nınki."""
        self.sayfa.goto(self.url + "/")
        #  B'nin kuyusu bu teste özgü ( 2350 genişlik, tavan +19,25 ):  arama önbellekten gelmesin
        self.sayfa.evaluate(
            """() => localStorage.setItem('asansor:avan', JSON.stringify({
                trafik: {bina_tipi: 'Konut', bina_yuksekligi: '16', yapi_yuksekligi: '17', hizli1: '8', hizli2: '2'},
                ekNufus: [],
                trafikAsansorleri: [{P: '8', kapi_genisligi: '800', kapi_tipi: 'Teleskopik Otomatik'},
                                    {P: '8', kapi_genisligi: '800', kapi_tipi: 'Teleskopik Otomatik'}],
                ortak: {mk_yok: 'true'},
                avanAsansorleri: [
                    {tanim: 'A', kuyu_genisligi: '2050', kuyu_derinligi: '1850',
                     durak_kotlari: '±0,00; +3,00; +6,00; +9,00; +12,00; +15,00',
                     kuyu_dibi_kotu: '-1,50', kuyu_tavani_kotu: '+19,40'},
                    {tanim: 'B', kuyu_genisligi: '2350', kuyu_derinligi: '1850',
                     durak_kotlari: '±0,00; +3,00; +6,00; +9,00; +12,00; +15,00',
                     kuyu_dibi_kotu: '-1,50', kuyu_tavani_kotu: '+19,25'},
                    {}, {}],
                kapak: {project_title: 'Sekmeler'}}))"""
        )
        self.sayfa.goto(self.url + "/avan/cizimler")
        _istek, yanit = self.iz.son("/api/avan/cizimler")
        self.assertEqual(yanit["durum"], "uygun", yanit)
        ana = self.sayfa.locator("main")
        plan = ana.locator('[data-cizim="kuyu_plani"]')
        plan.wait_for(state="attached")
        self.assertEqual(plan.locator(".olcu", has_text="SW2050").count(), 1)
        sekme = self.sayfa.locator("aside").get_by_role("button", name=re.compile(r"^B\s*8 kişi"))
        sekme.click()
        #  Aynı anda ( yanıt beklenmeden ):  A'nın çizimi yok, B'nin araması görünür
        self.assertEqual(ana.locator("[data-cizim]").count(), 0)
        self.assertIn("Asansör seçiliyor", ana.inner_text())
        istek, yanit = self.iz.son("/api/avan/cizimler")
        self.assertEqual(istek["asansor"], 1)
        self.assertEqual(yanit["durum"], "uygun", yanit.get("nedenler") or yanit.get("gereken"))
        plan.locator(".olcu", has_text="SW2350").wait_for(state="attached")
        self.assertEqual(plan.locator(".olcu", has_text="SW2050").count(), 0)
        kartlar = self.sayfa.evaluate("JSON.parse(localStorage.getItem('asansor:avan')).avanAsansorleri")
        self.assertFalse(kartlar[1].get("cizim_ayarlari"))
        #  A'ya dönüş:  A'nın çizimi ( önbellekten )
        self.sayfa.locator("aside").get_by_role("button", name=re.compile(r"^A\s*8 kişi")).click()
        plan.locator(".olcu", has_text="SW2050").wait_for(state="attached")

    def test_avan_cizimleri(self):
        """12 Kas:  avan projesinde çizim ( "Çizimler" adımı ).  Mimari eksikken hangi
        alanların eksik olduğu söylenir;  dolunca seçicinin bulduğu asansörün çizimleri
        gelir ( ürün yazısı yok );  kuyu üstü yetmeyen kuyuda çizim yoktur, mimardan
        istenecek kot gösterilir.  Girilenler sayfa yenilenince durur."""
        self.sayfa.goto(self.url + "/")
        self._avan_kaydi({"mk_yok": "true"})
        self.sayfa.goto(self.url + "/avan/cizimler")
        _istek, yanit = self.iz.son("/api/avan/cizimler")
        self.assertEqual(yanit["durum"], "eksik", yanit)
        ana = self.sayfa.locator("main")
        self.assertIn("Mimari ölçüler eksik", ana.inner_text())
        self.assertIn("Kuyu derinliği", ana.inner_text())
        self.assertNotIn("Kuyu genişliği", ana.inner_text())

        self.sayfa.get_by_label("Kuyu genişliği").fill("2050")
        self.sayfa.get_by_label("Kuyu derinliği").fill("1850")
        #  KOT TABLOSU BİNANINDIR ( 16 Kas ):  Trafik adımının başında, kot yokken de açık;  kartta
        #  durak satırı yoktur ( 17 Kas ) — yalnız kuyuya özgü kotlar.  Hızlı doldur 11 durağı
        #  ( 10 kat + ana giriş, 3 m ) yazar — BÜTÜN kartlara aynı metin
        self.assertEqual(self.sayfa.get_by_label("1. durağın kotu", exact=True).count(), 0)
        self.sayfa.goto(self.url + "/avan/trafik")
        self.sayfa.get_by_role("button", name="Hızlı doldur").click()
        self.sayfa.get_by_label("Durak sayısı").fill("11")
        self.sayfa.get_by_label("Kat yüksekliği ( mm )").fill("3000")
        self.sayfa.get_by_role("button", name="Uygula").click()
        self.sayfa.get_by_label("11. durağın kotu").wait_for()
        kartlar = self.sayfa.evaluate(
            "() => JSON.parse(localStorage.getItem('asansor:avan')).avanAsansorleri.map(a => a.durak_kotlari)"
        )
        kotlar = kartlar[0]
        self.assertTrue(kotlar.startswith("±0,00; +3,00") and kotlar.endswith("+30,00"), kotlar)
        self.assertEqual(set(kartlar), {kotlar})
        #  Trafik hesabı kat düzenini aynı tablodan alır:  istek kotları taşır, yanıt türetileni verir
        istek, yanit = self.iz.son("/api/trafik")
        self.assertEqual(istek["girdiler"]["durak_kotlari"], kotlar)
        self.assertEqual(
            {k: yanit["kat_duzeni"][k] for k in ("N", "bodrum", "h", "durak", "seyir")},
            {"N": 10, "bodrum": 0, "h": 3, "durak": 11, "seyir": 30},
        )
        self.assertEqual(self.sayfa.get_by_label("1. durağın kotu", exact=True).input_value(), "±0,00")
        #  Kartta asansörün hizmet ettiği duraklar salt okunur ( tablonun tamamı )
        self.sayfa.goto(self.url + "/avan/cizimler")
        hizmet = self.sayfa.locator("[data-hizmet-araligi]")
        hizmet.filter(has_text="11 durak").wait_for()
        self.assertIn("±0,00 … +30,00", hizmet.inner_text())
        self.assertEqual(self.sayfa.get_by_label("1. durağın kotu", exact=True).count(), 0)
        #  Trafik 1,6 m/s veriyor:  kuyu dibi 1,80, kuyu üstü 4,60 m
        self.sayfa.get_by_label("Kuyu dibi kotu").fill("-1,80")
        self.sayfa.get_by_label("Kuyu tavanı kotu").fill("+34,60")
        istek, yanit = self.iz.son("/api/avan/cizimler")
        self.assertEqual(yanit["durum"], "uygun", yanit.get("nedenler") or yanit.get("gereken"))
        self.assertEqual(istek["girdiler"]["asansorler"][0]["kuyu_derinligi"], "1850")
        self.sayfa.wait_for_selector("main svg", state="attached")
        metin = ana.inner_text()
        self.assertIn("KUYU PLANI", metin)
        #  Kasnak düzenlemesi avanda da ( 17 Kas ):  çizim şeridinde düğmesi ( ad cümle düzeninde
        #  yazar, erişilebilir adı başlıktır )
        self.assertEqual(self.sayfa.get_by_role("button", name=re.compile("^KASNAK DÜZENLEMESİ")).count(), 1)
        #  Adım şeridi ( 13 Kas ):  çizim çıkınca Çizimler adımı "tamam" işaretli
        isaret = self.sayfa.locator('nav[aria-label="Adımlar"] a[href="/avan/cizimler"] span').first
        self.assertIn("bg-uygun", isaret.get_attribute("class"))

        #  KUYU YÜKSEKLİĞİ KOTLARDAN ( 13 Kas ):  kartta elle yazılmış Hk ( 34 ) artık okunmaz —
        #  +34,60 − ( −1,80 ) = 36,4 m;  Hesaplar adımında aynı kot tablosu ve türetilen Hk
        _istek, avan = self.iz.son("/api/avan")
        self.assertEqual(avan["ozet"]["asansorler"][0]["Hk"], 36.4)
        self.assertEqual(avan["kotlar"][0]["seyir"], 30)
        yan = self.sayfa.locator("aside")
        self.assertIn("Kotlardan: 11 durak · seyir 30 m", " ".join(yan.inner_text().split()))
        self.assertIn("36,4 m", yan.inner_text())
        self.sayfa.goto(self.url + "/avan/hesaplar")
        self.sayfa.get_by_label("Kuyu tavanı kotu").wait_for()
        self.assertEqual(self.sayfa.get_by_label("Kuyu tavanı kotu").input_value(), "+34,60")
        self.assertEqual(self.sayfa.get_by_label("Hk — Kuyu yüksekliği").count(), 1)
        #  Sayfa yeniden yüklendi:  türetilen Hk avan yanıtıyla gelir ( trafik → avan ) — beklenir
        #  ( 14 Kas:  beklenmeden okunuyordu, yavaş koşuda kutu henüz "… kotu girilince" diyordu )
        self.sayfa.locator("#a-Hk").filter(has_text="36,4 m").wait_for()
        self.sayfa.goto(self.url + "/avan/cizimler")
        self.sayfa.get_by_label("Kuyu tavanı kotu").wait_for()

        #  ÖLÇÜYE TIKLAMA ( 13 Kas ):  mimariden gelen ölçü ( SW ) soldaki kutusunu odaklar;
        #  seçicinin ölçüsü ölçü kutusuyla değişir ( aşağıda )
        self.sayfa.wait_for_selector("main svg", state="attached")
        self.sayfa.get_by_role("button", name=re.compile("KUYU PLANI")).click()
        plan = self.sayfa.locator('main [data-cizim="kuyu_plani"]')
        plan.locator(".olcu", has_text="SW2050").first.click()
        durum = self.sayfa.locator("main [role=status]")
        durum.filter(has_text="SW2050").wait_for()
        self.assertIn("mimariden", durum.inner_text())
        self.assertEqual(self.sayfa.evaluate("() => document.activeElement.id"), "c-kuyu_genisligi")
        #  ( 14 Kas ) SEÇİCİNİN ÖLÇÜSÜ DE DEĞİŞİR:  uygulamanın ölçü kutusu açılır ( DBG — ray arası )
        kutu = self.sayfa.locator("[data-olcu-kutu][role=dialog]")
        plan.locator(".olcu", has_text="DBG").first.click()
        #  ( kaynaklar sunucudan gelir — beklenir )
        kutu.filter(has_text=re.compile("ray", re.I)).wait_for()
        kutu.get_by_label("Kapat").click()
        kutu.wait_for(state="detached")
        #  Ray – kapı ölçüsü ( 800 = RK 650 + kasa 60 + eşik 90 ) 850 yapılır:  değer karta ELLE AYAR
        #  olarak yazılır, seçici aynen kullanır, solda listelenir
        plan.locator(".olcu").filter(has_text=re.compile(r"^\s*800\s*$")).first.click()
        kutu.filter(has_text="Ray - kapı arası").wait_for()
        kutu.get_by_label("Yeni ölçü").fill("850")
        kutu.get_by_role("button", name="Uygula").click()
        istek, yanit = self.iz.son("/api/avan/cizimler")
        self.assertEqual(istek["girdiler"]["asansorler"][0]["cizim_ayarlari"], "ray_kapi_arasi=700")
        self.assertEqual(yanit["durum"], "uygun", yanit.get("nedenler") or yanit.get("gereken"))
        self.assertEqual(yanit["istek"]["asansorler"][0]["ray_kapi_arasi"], "700")
        self.assertEqual([x["anahtar"] for x in yanit["ayarlar"]], ["ray_kapi_arasi"])
        yan = self.sayfa.locator("aside")
        self.assertIn("Elle ayarlanan ölçüler", yan.inner_text())
        #  Ayar kaldırılır:  ölçüyü yine program seçer
        if kutu.count():
            kutu.get_by_label("Kapat").click()
        yan.get_by_role("button", name=re.compile("ayarını kaldır")).click()
        istek, yanit = self.iz.son("/api/avan/cizimler")
        self.assertEqual(istek["girdiler"]["asansorler"][0].get("cizim_ayarlari", ""), "")
        self.assertEqual(yanit["ayarlar"], [])
        self.assertNotIn("Elle ayarlanan ölçüler", yan.inner_text())

        #  TAVAN DÖŞEMESİ KALINLIĞI:  kartta girilir ( boşsa kuraldan 150 ), çizime geçer;
        #  "döşemenin üstü" = kuyu tavanı + kalınlık
        doseme = self.sayfa.get_by_label("Tavan döşemesi kalınlığı")
        self.assertEqual(doseme.get_attribute("placeholder"), "150")
        ustu = self.sayfa.get_by_label("Tavan döşemesinin üstü")
        self.assertEqual(ustu.input_value(), "+34,75")
        doseme.fill("200")
        istek, yanit = self.iz.son("/api/avan/cizimler")
        self.assertEqual(istek["girdiler"]["asansorler"][0]["tavan_dosemesi"], "200")
        self.assertEqual(yanit["durum"], "uygun", yanit)
        self.assertEqual(yanit["istek"]["asansorler"][0]["tavan_dosemesi"], "200")
        self.sayfa.wait_for_function(
            """() => document.querySelector('[aria-label^="Tavan döşemesinin üstü"]')?.value === '+34,80'"""
        )
        doseme.fill("")
        self.iz.son("/api/avan/cizimler")

        #  Kuyu üstü yetmiyor ( 3,40 m ):  çizim yok, mimardan istenecek kot
        self.sayfa.get_by_label("Kuyu tavanı kotu").fill("+33,40")
        _istek, yanit = self.iz.son("/api/avan/cizimler")
        self.assertEqual(yanit["durum"], "gereken")
        self.assertNotIn("cizim", yanit)
        self.sayfa.wait_for_selector("text=mimardan istenecek")
        self.assertIn("bg-uyari", isaret.get_attribute("class"))
        self.assertIn("Kuyu tavanı kotu", ana.inner_text())
        self.assertIn(yanit["gereken"][0]["yeni"], ana.inner_text())
        self.assertEqual(ana.locator("svg[data-cizim], figure svg").count(), 0)

        #  Kayıt:  sayfa yenilenince girilenler yerinde
        self.sayfa.reload()
        self.iz.sakin()
        self.assertEqual(self.sayfa.get_by_label("Kuyu genişliği").input_value(), "2050")
        self.assertEqual(self.sayfa.get_by_label("Kuyu tavanı kotu").input_value(), "+33,40")

        #  KARTIN ASKISI ( 12 Kas ):  çizim avan hesabının askı oranını kullanır.  Makine
        #  dairesizde 1:1 kurulamaz:  çizim çıkmaz ( hesap sayfasıyla çelişen pafta yerine ),
        #  kartta seçilecek değer gösterilir;  "Avan kartına uygula" kartı düzeltir.
        self.sayfa.get_by_label("Kuyu tavanı kotu").fill("+34,60")
        _istek, yanit = self.iz.son("/api/avan/cizimler")
        self.assertEqual(yanit["durum"], "uygun", yanit)
        self.sayfa.evaluate(
            """() => { const p = JSON.parse(localStorage.getItem('asansor:avan'));
                p.avanAsansorleri[0].i_palanga = '1';
                localStorage.setItem('asansor:avan', JSON.stringify(p)); }"""
        )
        self.sayfa.reload()
        istek, yanit = self.iz.son("/api/avan/cizimler")
        self.assertEqual(istek["girdiler"]["asansorler"][0]["i_palanga"], "1")
        self.assertEqual(yanit["durum"], "beyan", yanit)
        self.assertNotIn("cizim", yanit)
        self.sayfa.wait_for_selector("text=Avan kartına uygula")
        self.assertIn("Askı oranı: 1:1 → 2:1", " ".join(ana.inner_text().split()))
        self.assertEqual(ana.locator("svg[data-cizim], figure svg").count(), 0)
        self.sayfa.get_by_role("button", name="Avan kartına uygula").click()
        istek, yanit = self.iz.son("/api/avan/cizimler")
        self.assertEqual(istek["girdiler"]["asansorler"][0]["i_palanga"], "2")
        self.assertEqual(yanit["durum"], "uygun", yanit)
        self.sayfa.wait_for_selector("main svg", state="attached")

        #  KARTIN KABİNİ ( 24 Kas ):  çizimin kabini kartınkidir — standarda uyuyorsa.  Uymayan kabinde
        #  ( 1100 × 1600 = 1,76 m² > 630 kg'ın 1,66 m²'si — Çizelge 6 ) çizim çıkmaz, sebebi yazar;
        #  "Avan kartına uygula" ya da Hesaplar adımındaki "Çizimin kabini" düğmesi kartı hazır
        #  asansörün kabinine ( 1400 × 1100 ) getirir.
        self.sayfa.evaluate(
            """() => { const p = JSON.parse(localStorage.getItem('asansor:avan'));
                p.avanAsansorleri[0].kabin_boyu = '1600';
                localStorage.setItem('asansor:avan', JSON.stringify(p)); }"""
        )
        self.sayfa.reload()
        _istek, yanit = self.iz.son("/api/avan/cizimler")
        self.assertEqual((yanit["durum"], yanit.get("beyan_turu")), ("beyan", "kabin"), yanit)
        self.sayfa.wait_for_selector("text=Avan kartındaki kabin standarda uymuyor")
        metin = " ".join(ana.inner_text().split())
        self.assertIn("Kabin boyu a: 1600 mm → 1400 mm", metin)
        self.assertIn("Çizelge 6", metin)
        self.sayfa.goto(self.url + "/avan/hesaplar")
        self.sayfa.get_by_role("button", name=re.compile("Çizimin kabini · 1400 × 1100 mm")).click()
        self.assertEqual(self.sayfa.get_by_label("Kabin boyu a").input_value(), "1400")
        self.sayfa.goto(self.url + "/avan/cizimler")
        _istek, yanit = self.iz.son("/api/avan/cizimler")
        self.assertEqual(yanit["durum"], "uygun", yanit)
        #  Standarda uyan başka kabin ( 1050 × 1400 = 1,47 m² — 8 kişi en az 1,45 ) çizime girer;
        #  Hesaplar adımında "Çizimin kabini" düğmesi görünmez ( kart çizimin kabini )
        self.sayfa.evaluate(
            """() => { const p = JSON.parse(localStorage.getItem('asansor:avan'));
                p.avanAsansorleri[0].kabin_genisligi = '1050';
                localStorage.setItem('asansor:avan', JSON.stringify(p)); }"""
        )
        self.sayfa.reload()
        _istek, yanit = self.iz.son("/api/avan/cizimler")
        self.assertEqual(yanit["durum"], "uygun", yanit)
        self.assertEqual(yanit["istek"]["asansorler"][0]["kabin_genisligi"], "1050")
        self.sayfa.wait_for_selector("main svg", state="attached")
        self.sayfa.goto(self.url + "/avan/hesaplar")
        self.sayfa.get_by_label("Kabin boyu a").wait_for()
        self.iz.son("/api/avan")
        self.assertEqual(self.sayfa.get_by_role("button", name=re.compile("Çizimin kabini")).count(), 0)

    def test_avan_belgeleri_guncel_sonucu_bekler(self):
        """25 Eki ( dış inceleme ):  avan PDF'i kartların kapasite / hızını ekrandaki
        trafik sonucundan, kapak hesaptan gelen alanlarını ekrandaki sonuçlardan alır.
        Trafikte kapasite 8 → 13 yapılıp yanıt gecikirken avan PDF'i ve kapak 8 kişiyle
        iniyordu, proje dosyası trafiği 13, kartları 8 kişi diye kaydediliyordu ( yalnız
        "Projeyi indir" bekliyordu ).  Belgeler ve kayıt güncel sonucu bekler;  sunucuya
        ulaşılamazsa kayıt beklemez, trafikten gelen değerleri yazmaz."""
        self.sayfa.goto(self.url + "/")
        self._avan_kaydi({"mk_yok": "true", "temel_a": "20", "temel_b": "15"})
        self.sayfa.goto(self.url + "/avan/trafik")
        self.iz.sakin()
        adimlar = self.sayfa.get_by_role("navigation", name="Adımlar")
        kaydet = self.sayfa.get_by_role("button", name="Proje dosyası olarak kaydet")
        pdf = self.sayfa.get_by_role("button", name="PDF", exact=True)

        def kapasite(deger):
            self.sayfa.get_by_label("1. asansör ⑧ Kapasite").click()
            self.sayfa.get_by_role("option", name=f"{deger} kişi", exact=True).click()

        def indir(uc):
            with self.sayfa.expect_request(lambda r: r.url.endswith(uc)) as istek:
                with self.sayfa.expect_download():
                    pdf.click()
            return json.loads(istek.value.post_data)

        def adima_git(adim):
            """Adım bağlantısı;  yeni adım çizilene kadar beklenir ( öncekinin PDF'i sorulmasın )."""
            adimlar.get_by_role("link", name=re.compile(adim)).click()
            self.sayfa.get_by_role("heading", level=1, name=adim, exact=True).wait_for()

        def kayit():
            with self.sayfa.expect_download() as d:
                kaydet.click()
            with open(d.value.path(), encoding="utf-8") as f:
                a = json.load(f)["alanlar"]
            return a["c_P1"], a["a_kapasite1"]

        tutulan = []
        self.sayfa.route("**/api/trafik", lambda r: tutulan.append(r))
        try:
            kapasite(13)
            #  Girdi gecikmesinden sonra trafik yanıtı tutulur ( süreyle değil, olunca — 21 Kas )
            self._bekle(lambda: tutulan, "trafik istenmedi")
            self.assertTrue(kaydet.is_disabled(), "güncel olmayan sonuçla proje dosyası kaydedilir")
            for adim in ("Avan hesapları", "Kapak"):
                adima_git(adim)
                self.assertTrue(pdf.is_disabled(), f"{adim}:  güncel olmayan sonuçla PDF iner")
        finally:
            for r in tutulan:
                r.continue_()
            self.sayfa.unroute("**/api/trafik")
        self.iz.sakin()
        self.assertEqual(indir("/api/indir/kapak-pdf")["kapak"]["capacity"], "13 kişi")
        adima_git("Avan hesapları")
        g = indir("/api/indir/avan-pdf")["girdiler"]
        self.assertEqual([a["kapasite"] for a in g["asansorler"] if a["aktif"]], ["13", "13"])
        self.assertEqual(kayit(), ("13", "13"))

        #  Sunucuya ulaşılamıyor ( fetch sarmalı — route.abort konsola yazar ):  kayıt
        #  beklemez ( iş kaybolmasın ), trafikten gelen değerler yazılmaz
        self.sayfa.evaluate(self.ARIZA_BETIGI)
        self.sayfa.evaluate(
            "sessionStorage.setItem('__ariza', JSON.stringify({yol: '/api/trafik', tur: 'baglanti'}))"
        )
        adima_git("Trafik hesabı")
        kapasite(10)  # önbellekte sonucu olmayan girdi:  istek gider, düşer
        self.sayfa.get_by_role("alert").filter(has_text="Sunucuya ulaşılamadı").wait_for()
        self.assertEqual(kayit(), ("10", ""))
        self.sayfa.evaluate("sessionStorage.removeItem('__ariza')")

    def test_geri_al_baska_sekmenin_degisikligini_ezmez(self):
        """25 Eki ( dış inceleme ):  "Geri al" kaldırmadan önceki listenin tamamını geri
        yazar;  başka sekmede yazılan girdi şeridi kapatmıyordu — bir sekmede asansör
        kaldırılıp öbüründe kuyu genişliği 2210 yapılınca ilk sekmedeki "Geri al" onu
        sessizce 2200'e döndürüyordu.  Proje kaldırmanın bıraktığı hâlde değilse geri
        alınmaz ( değişiklik yoksa alınır:  test_asansor_eklenir_kaldirilir_geri_alinir )."""
        self.ornek_projeyi_ac()
        adres = self.sayfa.url
        kimlik = adres.rsplit("/", 1)[1]
        genislikler = f"JSON.parse(localStorage.getItem('asansor:proje:{kimlik}')).asansorler.map(a => a.kuyu_genisligi)"
        self.sayfa.get_by_role("button", name="Asansör ekle").click()
        self.iz.sakin()
        self.sayfa.get_by_role("button", name=re.compile(r"asansörünü kaldır$")).last.click()
        geri_al = self.sayfa.get_by_role("status").get_by_role("button", name="Geri al")
        geri_al.wait_for()
        ikinci = self.baglam.new_page()
        iz2 = Izleyici(ikinci)
        ikinci.goto(adres)
        iz2.sakin()
        girdiler = ikinci.get_by_role("complementary", name="Girdiler")
        girdiler.get_by_label("Alan ara").fill(self.ad("kuyu_genisligi"))
        girdiler.get_by_label(self.ad("kuyu_genisligi"), exact=True).fill("2210")
        iz2.sakin()
        self.iz.sakin()
        geri_al.wait_for(state="detached")
        self.assertEqual(self.sayfa.evaluate(genislikler), ["2210"])
        self.assertEqual(iz2.hatalar, [])

    def test_hukumsuz_bolum_ekrani_cokertmez(self):
        """25 Eki:  temel ölçülerinin ikisi de girilince topraklama hesaplanır;  yatay
        ve dikey topraklayıcının ve iletkenlerin bölümü hükümsüzdür, sunucu sonucunu
        null gönderir.  Uygunluk paneli hükümsüz bölümün metnini okuyup ekranı
        çökertiyordu ( tip, sonucu hep var sayıyordu ).  Bölümler listede, ekran ayakta."""
        self.ornek_projeyi_ac()
        self.alan_kutusu("temel_a").fill("20")
        self.alan_kutusu("temel_b").fill("15")
        _istek, hesap = self.iz.son("/api/uygulama/coklu")

        #  Ekran bölüm adını cümle düzeninde yazar ( "Yatay ( temel ) topraklayıcı" )
        def kucuk(m):
            return m.replace("I", "ı").replace("İ", "i").lower()

        sonucsuz = [
            kucuk(b["baslik"].split(" - ", 1)[1].strip()) for b in hesap["proje_geneli"] if b["sonuc"] is None
        ]
        self.assertTrue(sonucsuz, hesap["proje_geneli"])
        #  Uygun ve bilgi bölümleri kapalı listede ( 6 Kas )
        uygunluk = self.sayfa.get_by_role("complementary", name="Uygunluk")
        uygunluk.get_by_role("button", name=re.compile(r"^Uygun bölümler")).click()
        panel = kucuk(uygunluk.inner_text())
        for ad in sonucsuz:
            self.assertIn(ad, panel)
        #  Hesap belgesi de ( bölümler sonucuyla basılır )
        self.sayfa.get_by_role("radio", name="Hesap").click()
        self.iz.sakin()
        belge = kucuk(self.sayfa.get_by_role("main").inner_text())
        for ad in sonucsuz:
            self.assertIn(ad, belge)

    def liste_satiri_metni(self):
        self.sayfa.goto(self.url + "/")
        self.iz.sakin()
        return self.sayfa.get_by_role("region", name="Son projeler").inner_text()

    def test_avan_geri_al_sayfa_yenilenince_durur(self):
        self.sayfa.goto(self.url + "/avan/trafik")
        self.sayfa.evaluate(
            """() => localStorage.setItem('asansor:avan', JSON.stringify({
                trafik: {bina_tipi: 'Konut'}, ekNufus: [], trafikAsansorleri: [{P: '8'}],
                ortak: {}, avanAsansorleri: [{}, {}, {}, {}], kapak: {project_title: 'Eski avan'}}))"""
        )
        self.sayfa.reload()
        self.sayfa.get_by_role("button", name="Yeni avan projesi").click()
        self.sayfa.get_by_role("button", name="Kaydetmeden devam et").click()
        self.iz.sakin()
        self.sayfa.reload()
        self.sayfa.get_by_role("button", name="Geri al").click()
        self.iz.sakin()
        kayit = self.sayfa.evaluate("JSON.parse(localStorage.getItem('asansor:avan'))")
        self.assertEqual(kayit["kapak"], {"project_title": "Eski avan"})
        #  Bildirim kapandı:  bir daha yenilenince çıkmaz
        self.sayfa.reload()
        self.iz.sakin()
        self.assertEqual(self.sayfa.get_by_role("button", name="Geri al").count(), 0)

    def test_acilistaki_avan_karti_acik_avana_devam_eder(self):
        """17 Kas ( kullanıcı:  "avan projede yaptığımda programı kapattığımda gidiyor" ):  açılıştaki
        "Avan proje" kartı açık avanın üzerine SORMADAN boş proje yazıyordu ( 21 Eki kararı ).  Açık
        avan varken kart adını gösterir ve ona DEVAM eder;  yenisi "Yeni avan başlat"tan, önce
        sorularak:  vazgeç ( dokunulmaz ) · kaydetmeden ( "Geri al" yine döner ) · dosyaya kaydet
        ( .avan iner, sonra yeni )."""
        kayit = "JSON.parse(localStorage.getItem('asansor:avan'))"
        eski = """() => localStorage.setItem('asansor:avan', JSON.stringify({
                trafik: {bina_tipi: 'Konut'}, ekNufus: [], trafikAsansorleri: [{P: '8'}],
                ortak: {}, avanAsansorleri: [{}, {}, {}, {}], kapak: {project_title: 'Eski avan'}}))"""
        self.sayfa.goto(self.url + "/")
        self.sayfa.evaluate(eski)
        self.sayfa.reload()
        kart = self.sayfa.get_by_role("link", name=re.compile(r"^Avan proje"))
        self.assertIn("Eski avan", kart.inner_text())
        self.assertIn("Devam et", kart.inner_text())
        kart.click()
        self.sayfa.wait_for_url(re.compile(r"/avan/trafik$"))
        self.iz.sakin()
        self.assertEqual(self.sayfa.evaluate(kayit)["kapak"], {"project_title": "Eski avan"})
        self.assertEqual(self.sayfa.get_by_role("button", name="Geri al").count(), 0)

        #  Yeni avan başlat:  önce sorulur — Vazgeç hiçbir şeye dokunmaz
        self.sayfa.goto(self.url + "/")
        self.sayfa.get_by_role("button", name="Yeni avan başlat").click()
        pencere = self.sayfa.get_by_role("dialog", name="Açık avan projesi kapanacak")
        self.assertIn("Eski avan", pencere.inner_text())
        pencere.get_by_role("button", name="Vazgeç").click()
        self.assertEqual(self.sayfa.url, self.url + "/")
        self.assertEqual(self.sayfa.evaluate(kayit)["kapak"], {"project_title": "Eski avan"})

        #  Kaydetmeden devam:  yeni ( boş ) avan, önceki "Geri al" ile döner
        self.sayfa.get_by_role("button", name="Yeni avan başlat").click()
        self.sayfa.get_by_role("button", name="Kaydetmeden devam et").click()
        self.sayfa.wait_for_url(re.compile(r"/avan/trafik$"))
        self.sayfa.get_by_role("button", name="Geri al").wait_for()
        self.iz.sakin()
        self.assertEqual(self.sayfa.evaluate(kayit)["kapak"], {})
        self.sayfa.get_by_role("button", name="Geri al").click()
        self.iz.sakin()
        self.assertEqual(self.sayfa.evaluate(kayit)["kapak"], {"project_title": "Eski avan"})

        #  Dosyaya kaydet ve devam:  açık avanın dosyası iner, sonra yeni avan
        self.sayfa.goto(self.url + "/")
        self.sayfa.get_by_role("button", name="Yeni avan başlat").click()
        with self.sayfa.expect_download() as indirme:
            self.sayfa.get_by_role("button", name="Dosyaya kaydet ve devam et").click()
        with tempfile.TemporaryDirectory() as klasor:
            dosya = os.path.join(klasor, indirme.value.suggested_filename)
            indirme.value.save_as(dosya)
            with open(dosya, encoding="utf-8") as f:
                self.assertEqual(json.load(f)["alanlar"]["k_project_title"], "Eski avan")
        self.sayfa.wait_for_url(re.compile(r"/avan/trafik$"))
        self.iz.sakin()
        self.assertEqual(self.sayfa.evaluate(kayit)["kapak"], {})

    def test_acilista_avan_dosyasi_once_sorar(self):
        """Açılışta .avan dosyası açmak açık avanın yerine geçer:  dolu avan varken önce sorulur;
        Vazgeç açık avana dokunmaz, "Kaydetmeden devam et" dosyayı açar."""
        kayit = "JSON.parse(localStorage.getItem('asansor:avan'))"
        self.sayfa.goto(self.url + "/")
        self.sayfa.evaluate(
            """() => localStorage.setItem('asansor:avan', JSON.stringify({
                trafik: {bina_tipi: 'Konut'}, ekNufus: [], trafikAsansorleri: [{P: '8'}],
                ortak: {}, avanAsansorleri: [{}, {}, {}, {}], kapak: {project_title: 'Eski avan'}}))"""
        )
        self.sayfa.reload()
        govde = {
            "__mod": "avan",
            "__surum": 1,
            "alanlar": {"__mod": "avan", "c_bina_tipi": "Konut", "k_project_title": "Dosyadaki avan"},
        }
        with tempfile.TemporaryDirectory() as klasor:
            dosya = os.path.join(klasor, "yeni.avan")
            with open(dosya, "w", encoding="utf-8") as f:
                json.dump(govde, f, ensure_ascii=False)
            for secim, beklenen in (("Vazgeç", "Eski avan"), ("Kaydetmeden devam et", "Dosyadaki avan")):
                with self.subTest(secim=secim):
                    self.sayfa.goto(self.url + "/")
                    with self.sayfa.expect_file_chooser() as secici:
                        self.sayfa.get_by_role("button", name="Dosya seç").click()
                    secici.value.set_files(dosya)
                    pencere = self.sayfa.get_by_role("dialog", name="Açık avan projesi kapanacak")
                    self.assertIn("Eski avan", pencere.inner_text())
                    pencere.get_by_role("button", name=secim).click()
                    self.iz.sakin()
                    self.assertEqual(self.sayfa.evaluate(kayit)["kapak"].get("project_title"), beklenen)

    def test_bos_avanda_yeni_sormaz(self):
        """Avan boşken ( kaybedilecek bir şey yok ) "Yeni avan projesi" sormadan çalışır;  açılışta
        kart "Yeni avan proje" der, "Yeni avan başlat" bağlantısı yoktur."""
        self.sayfa.goto(self.url + "/")
        self.assertIn(
            "Yeni avan proje", self.sayfa.get_by_role("link", name=re.compile(r"^Avan proje")).inner_text()
        )
        self.assertEqual(self.sayfa.get_by_role("button", name="Yeni avan başlat").count(), 0)
        self.sayfa.goto(self.url + "/avan/trafik")
        self.iz.sakin()
        self.sayfa.get_by_role("button", name="Yeni avan projesi").click()
        self.iz.sakin()
        self.assertEqual(self.sayfa.get_by_role("dialog").count(), 0)

    # ------------------------------------------------------------ 4 ölçü kutusu
    def test_olcu_kutusu_girdiyi_degistirir(self):
        self.ornek_projeyi_ac()
        self.cizimi_ac("A-A")  # kuyu dibi derinliği kesitin ölçüsü
        olcu = self.sayfa.get_by_role("button", name=re.compile(r"^Ölçü KUYU DİBİ")).first
        olcu.scroll_into_view_if_needed()
        olcu.focus()
        self.sayfa.keyboard.press("Enter")
        kutu = self.sayfa.get_by_role("dialog", name=re.compile(r"^Ölçü "))
        kutu.get_by_role("button", name="Uygula").wait_for()
        eski = int(re.search(r"\d+", olcu.get_attribute("aria-label").replace(".", "")).group())
        kutu.get_by_role("textbox").fill(str(eski + 50))
        with self.sayfa.expect_response(lambda r: r.url.endswith("/api/uygulama/olcu_degistir")) as yanit:
            kutu.get_by_role("button", name="Uygula").click()
        d = yanit.value.json()
        self.assertTrue(d["aktif"], d)
        self.assertEqual(d["olcu"], eski + 50)
        degisiklik = d["degisiklikler"][0]
        istek, _hesap = self.iz.son("/api/uygulama/coklu")
        yer = (
            istek["proje_geneli"]
            if degisiklik["anahtar"] in self.sema["proje_geneli"]
            else istek["asansorler"][0]
        )
        self.assertEqual(float(str(yer[degisiklik["anahtar"]]).replace(",", ".")), degisiklik["deger"])
        #  Bir kutu, bir değişiklik:  ikinci "Uygula" ilk değişikliği görmeden
        #  hesaplanıyordu ( kutu açıldığı andaki girdilerle konuşur;  21 Eki )
        self.assertTrue(kutu.get_by_role("button", name="Uygula").is_disabled())
        self.assertTrue(kutu.get_by_text("ölçüye yeniden tıklayın").is_visible())

    def _olcuyu_ac(self, desen=r"^Ölçü KUYU DİBİ", cizim="A-A"):
        if cizim:
            self.cizimi_ac(cizim)
        olcu = self.sayfa.get_by_role("button", name=re.compile(desen)).first
        olcu.scroll_into_view_if_needed()
        olcu.focus()
        self.sayfa.keyboard.press("Enter")
        kutu = self.sayfa.get_by_role("dialog", name=re.compile(r"^Ölçü "))
        kutu.get_by_role("button", name="Uygula").wait_for()
        return olcu, kutu

    def test_olcu_kutusu_degisen_girdiyle_uygulanmaz(self):
        """22 Eki ( dış inceleme ):  kutu açıkken başka bir girdi ( kuyu genişliği )
        değişti, kutu eski girdiyle hesaplayıp "doğrulandı" dedi, yazılan değer
        yeni girdinin üstüne binip başka bir ölçü kurdu.  Artık "Uygula" kapanır;
        aynı ölçüye yeniden tıklamak güncel girdiyle açar.  Yanıt yoldayken kutu
        kapanırsa geç gelen değişiklik projeye yazılmaz."""
        self.ornek_projeyi_ac()
        _olcu, kutu = self._olcuyu_ac()
        self.alan_kutusu("kuyu_genisligi").fill("2220")
        self.iz.sakin()
        self.assertTrue(kutu.get_by_role("button", name="Uygula").is_disabled())
        self.assertIn("Girdiler kutu açıldıktan sonra değişti", kutu.inner_text())
        #  Yeniden tıklama güncel girdiyle yeni kutu açar
        olcu, kutu = self._olcuyu_ac()
        self.assertTrue(kutu.get_by_role("button", name="Uygula").is_enabled())
        self.assertNotIn("Girdiler kutu açıldıktan sonra değişti", kutu.inner_text())

        #  Yanıt yoldayken kutu kapanır:  geç yanıt yazılmaz
        once = self.kayitli_asansorler()
        eski = int(re.search(r"\d+", olcu.get_attribute("aria-label").replace(".", "")).group())
        tutulan = []
        self.sayfa.route("**/api/uygulama/olcu_degistir", lambda r: tutulan.append(r))
        try:
            kutu.get_by_role("textbox").fill(str(eski + 50))
            kutu.get_by_role("button", name="Uygula").click()
            for _ in range(100):
                if tutulan:
                    break
                self.sayfa.wait_for_timeout(100)
            self.assertTrue(tutulan, "ölçü isteği gitmedi")
            self.sayfa.keyboard.press("Escape")
            kutu.wait_for(state="detached")
        finally:
            for r in tutulan:
                r.continue_()
            self.sayfa.unroute("**/api/uygulama/olcu_degistir")
        #  Kasıtlı süre:  olumsuz denetim — bırakılan yanıtlar kayda yazmamalı ( olay beklenemez )
        self.sayfa.wait_for_timeout(1500)
        self.assertEqual(self.kayitli_asansorler(), once)

    def test_olcu_hedefi_guncel_cizimde_dogrulanir_ve_sonradan_gecersizlesir(self):
        """Kuyu değişince 420 yerine 430 üreten senaryo; onay yalnız yeni
        çizim gelince görünür ve sonraki girdi değişiminde kaldırılır."""
        self.ornek_projeyi_ac()
        olcu = self.sayfa.locator('figure[data-cizim="kuyu_plani"] .olcu[data-olcu="4"]')
        self.assertEqual(olcu.get_attribute("aria-label"), "Ölçü 425")

        def ac():
            olcu.scroll_into_view_if_needed()
            olcu.focus()
            self.sayfa.keyboard.press("Enter")
            kutu = self.sayfa.get_by_role("dialog", name=re.compile(r"^Ölçü "))
            kutu.get_by_role("button", name="Uygula", exact=True).wait_for()
            return kutu

        kutu = ac()
        self.alan_kutusu("kuyu_genisligi").fill("2220")
        self.iz.sakin()
        self.assertTrue(kutu.get_by_role("button", name="Uygula", exact=True).is_disabled())
        kutu = ac()
        kutu.get_by_role("textbox").fill("420")
        tutulan = []
        self.sayfa.route("**/api/uygulama/cizimler", lambda r: tutulan.append(r))
        try:
            with self.sayfa.expect_response(lambda r: r.url.endswith("/api/uygulama/olcu_degistir")) as yanit:
                kutu.get_by_role("button", name="Uygula", exact=True).click()
            d = yanit.value.json()
            self.assertTrue(d["aktif"], d)
            if d.get("uyarilar"):
                kutu.get_by_role("button", name="Yine de uygula", exact=True).click()
            kutu.get_by_text("Değişiklik uygulandı; çizim güncelleniyor.").wait_for()
            self.assertNotIn("Çizim yeniden kuruldu", kutu.inner_text())
        finally:
            self.sayfa.unroute("**/api/uygulama/cizimler")
            for rota in tutulan:
                rota.continue_()
        self.iz.sakin()
        self.assertEqual(olcu.get_attribute("aria-label"), "Ölçü 420")
        self.assertIn("ölçü 420 mm", kutu.inner_text())
        self.alan_kutusu("kuyu_genisligi").fill("2240")
        self.iz.sakin()
        self.assertIn("Girdiler kutu açıldıktan sonra değişti", kutu.inner_text())
        self.assertNotIn("Çizim yeniden kuruldu", kutu.inner_text())

    def test_yakinda_net_ve_olcu_kutusu_tuvale_sigar(self):
        """20 Eki ( kullanıcı:  "ölçüyü belirleyen kutucuğun tamamı görünmüyor,
        çizim ekranı bulanıklaşıyor" ):  yakınlaşma durunca levhanın CSS ölçeği
        1'e döner, çizimler kendi boyunda yeniden çizilir ( Safari büyütülmüş
        resim gösteriyordu );  kaynağı çok ölçünün kutusu kısa pencerede de
        tuvale, araç şeridinin altına sığar, listesi kayar, "Uygula" görünür."""
        self.sayfa.set_viewport_size({"width": 1280, "height": 560})
        self.ornek_projeyi_ac()
        plan = self.sayfa.locator('figure[data-cizim="kuyu_plani"]').bounding_box()
        self.sayfa.mouse.move(plan["x"] + plan["width"] / 2, plan["y"] + plan["height"] / 2)
        levha = "document.querySelector('figure[data-cizim]').parentElement"
        durdu = lambda: self.sayfa.evaluate(f"{levha}.style.transform").endswith("scale(1)")
        once = self._yakinlik()
        for _ in range(12):
            self.sayfa.mouse.wheel(0, -120)
        #  Süreyle değil, olunca ( 21 Kas ):  yakınlaştı ve yakınlaşma durunca ( 120 ms ) ölçek 1'e döndü
        self._bekle(
            lambda: self._yakinlik() > once and durdu(), "yakınlaşma durunca levhanın ölçeği 1'e dönmedi"
        )
        en = self.sayfa.evaluate(
            "(() => { const f = document.querySelector('figure[data-cizim=\"kuyu_plani\"]');"
            "  return [parseFloat(f.style.width), f.getBoundingClientRect().width] })()"
        )
        self.assertAlmostEqual(en[0], en[1], delta=1.0)
        self.sayfa.get_by_role("button", name="Sığdır").click()
        self._bekle(durdu, "sığdırınca levha durmadı")
        #  Kaynağı en az 6 olan bir kuyu planı ölçüsü
        tuval = self.sayfa.locator(".bg-tuval").bounding_box()
        olculer = self.sayfa.locator('figure[data-cizim="kuyu_plani"] .olcu')
        kutu = self.sayfa.get_by_role("dialog", name=re.compile(r"^Ölçü "))
        for j in range(olculer.count()):
            olculer.nth(j).focus()
            self.sayfa.keyboard.press("Enter")
            kutu.get_by_role("radiogroup").wait_for()
            if kutu.get_by_role("radio").count() >= 6:
                break
            self.sayfa.keyboard.press("Escape")
        else:
            self.fail("kaynağı 6'dan çok ölçü yok")

        def sigdi():
            k = kutu.bounding_box()
            return k and k["y"] >= tuval["y"] + 60 and k["y"] + k["height"] <= tuval["y"] + tuval["height"]

        #  Kutu boyunu ölçüp yerine oturunca ( süreyle değil, olunca — 21 Kas )
        self._bekle(sigdi, "ölçü kutusu tuvale sığmadı")
        k = kutu.bounding_box()
        self.assertGreaterEqual(k["y"], tuval["y"] + 60)
        self.assertLessEqual(k["y"] + k["height"], tuval["y"] + tuval["height"])
        self.assertTrue(kutu.get_by_role("button", name="Uygula").is_visible())
        liste = kutu.get_by_role("radiogroup")
        self.assertEqual(liste.evaluate("u => getComputedStyle(u).overflowY"), "auto")

    def test_parca_adi_ve_vurgusu(self):
        """Parçanın üstüne gelince adı yazar ( sunucunun data-ad'ı ) ve o parçanın
        bütün öğeleri vurgulanır;  fare çıkınca ikisi de kalkar."""
        self.ornek_projeyi_ac()
        ray = self.sayfa.locator('figure[data-cizim="kuyu_plani"] [data-parca^="kabin_ray-"]').first
        kutu = ray.bounding_box()
        self.sayfa.mouse.move(kutu["x"] + kutu["width"] / 2, kutu["y"] + kutu["height"] / 2)
        ipucu = self.sayfa.get_by_role("tooltip")
        ipucu.wait_for()
        #  Vurgulanan TEK parça ( bütün öğeleri ) ve ipucu onun adı — üst üste
        #  gelenlerden en küçüğü:  rayın ortasında ray tırnağı olabilir
        vurgulu = self.sayfa.locator(".parca-ustunde")
        self.assertGreater(vurgulu.count(), 0)
        kimlikler = {vurgulu.nth(j).get_attribute("data-parca") for j in range(vurgulu.count())}
        self.assertEqual(len(kimlikler), 1, kimlikler)
        self.assertEqual(ipucu.inner_text().strip(), vurgulu.first.get_attribute("data-ad"))
        self.sayfa.mouse.move(1, 1)
        ipucu.wait_for(state="hidden")
        self.assertEqual(vurgulu.count(), 0)

    def test_cizim_seridi_tumu_ve_son_bakilan(self):
        """Ö3 ( K1 · K2 · K4 ):  tuvalde tek çizim — açılışta kuyu planı;  alttaki
        şerit çizimler arasında geçer;  Tümü bütün çizimleri kartlarda gösterir,
        karta tıklamak onu açar;  proje yeniden açılınca son bakılan çizim gelir.
        Çizimlerin hepsi sayfada kalır ( sorun ve parça aramaları ), biri görünür."""
        self.ornek_projeyi_ac()
        gorunen = lambda: [
            f.get_attribute("data-cizim")
            for f in self.sayfa.locator("figure[data-cizim]").all()
            if f.is_visible()
        ]
        self.assertEqual(gorunen(), ["kuyu_plani"])
        serit = self.sayfa.get_by_role("navigation", name="Çizimler")
        serit.get_by_role("button", name=re.compile(r"^B-B")).click()
        self.assertEqual(gorunen(), ["kuyu_kesiti_on"])
        self.assertEqual(
            serit.locator("[aria-pressed=true]").get_attribute("aria-label"), "B-B KUYU DÜŞEY KESİTİ"
        )
        #  Şeritteki düğmeler şeridin içinde ( 6 Kas:  sağdakiler taşıp görünmüyordu );  20 Kas'tan
        #  ( B7 ) düğme adı kadar geniş, adı kesilmez — sığmayanlar sırayla "Diğer"de, eksik çizim yok
        s = serit.bounding_box()
        for d in serit.get_by_role("button").all():
            k = d.bounding_box()
            self.assertTrue(
                k["x"] >= s["x"] and k["x"] + k["width"] <= s["x"] + s["width"] + 0.5,
                d.get_attribute("aria-label"),
            )
            self.assertTrue(
                d.evaluate(
                    "e => [...e.querySelectorAll('.truncate')].every(x => x.scrollWidth <= x.clientWidth)"
                ),
                d.get_attribute("aria-label"),
            )
        seritte = serit.locator("button[title]").count()
        diger = serit.get_by_role("button", name=re.compile(r"^Diğer çizimler"))
        inen = 0
        if diger.count():
            diger.click()
            kutu = self.sayfa.get_by_role("dialog", name="Öteki çizimler")
            inen = kutu.get_by_role("button").count()
            #  Diğer'den açılan çizim şeride çıkar, basılı ( açık çizim hep şeritte )
            ad = kutu.get_by_role("button").last.get_attribute("aria-label")
            kutu.get_by_role("button").last.click()
            self.assertEqual(serit.locator("[aria-pressed=true]").get_attribute("aria-label"), ad)
        self.assertGreater(seritte, 2)
        self.assertEqual(seritte + inen, self.sayfa.locator("figure[data-cizim]").count())
        serit.get_by_role("button", name="Tümü").click()
        self.assertEqual(len(gorunen()), self.sayfa.locator("figure[data-cizim]").count())
        kart = self.sayfa.locator('figure[data-cizim="kuyu_dibi"]').bounding_box()
        self.sayfa.mouse.click(kart["x"] + kart["width"] / 2, kart["y"] + kart["height"] / 2)
        self.assertEqual(gorunen(), ["kuyu_dibi"])
        self.sayfa.reload()
        self.iz.sakin()
        self.assertEqual(gorunen(), ["kuyu_dibi"])

    def test_parcaya_tiklayinca_girdileri_ve_kutudan_yazma(self):
        """Ö3 ( K6 ):  parçaya tıklayınca onu belirleyen girdiler ( /api/uygulama/parca );
        kutudaki değer formun alanına yazılır, hesap ve çizim kendi akışıyla gelir;
        ofis standardı salt;  Escape kapatır."""
        self.ornek_projeyi_ac()
        ray = self.sayfa.locator('figure[data-cizim="kuyu_plani"] [data-parca^="kabin_ray-"]').first
        k = ray.bounding_box()
        with self.sayfa.expect_response(lambda r: r.url.endswith("/api/uygulama/parca")):
            self.sayfa.mouse.click(k["x"] + k["width"] / 2, k["y"] + k["height"] / 2)
        kutu = self.sayfa.get_by_role("dialog", name=re.compile(r"^Parça "))
        kutu.get_by_role("list", name="Değiştirilebilen girdiler").wait_for()
        kutu.get_by_role("list", name="Burada değişmeyen girdiler").wait_for()
        #  Seçimler istenince:  ray profili de ( sunucu her seçimi dener )
        with self.sayfa.expect_response(lambda r: r.url.endswith("/api/uygulama/parca")):
            kutu.get_by_role("button", name="Seçimleri de bul").click()
        kutu.get_by_text("Kabin rayı profili").wait_for()
        girdi = kutu.locator("#parca-kuyu_genisligi")
        girdi.fill("2250")
        girdi.press("Enter")
        istek, _c = self.iz.son("/api/uygulama/cizimler")
        self.assertEqual(istek["asansorler"][0]["kuyu_genisligi"], "2250")
        self.assertEqual(self.alan_kutusu("kuyu_genisligi").input_value(), "2250")
        self.sayfa.keyboard.press("Escape")
        kutu.wait_for(state="detached")

    def _ustte(self, yer):
        """Öğe ekranda en üstte mi:  ortasındaki nokta ona düşer.  is_visible yalnız biçime
        bakar — tam ekranın arkasında kalan öğe görünür sayılırdı."""
        return yer.evaluate(
            "e => { const r = e.getBoundingClientRect();"
            "  const u = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);"
            "  return !!u && e.contains(u) }"
        )

    def _parca_kutusu(self, parca):
        """Kuyu planında parçanın ilk örneğinin ortasına fareyle tıklanır:  parça kutusu."""
        k = self.sayfa.locator(
            f'figure[data-cizim="kuyu_plani"] [data-parca^="{parca}-"]'
        ).first.bounding_box()
        with self.sayfa.expect_response(lambda r: r.url.endswith("/api/uygulama/parca")):
            self.sayfa.mouse.click(k["x"] + k["width"] / 2, k["y"] + k["height"] / 2)
        return self.sayfa.get_by_role("dialog", name=re.compile(r"^Parça "))

    def _kapi_genisligini_sec(self, kutu):
        """Parça kutusundaki kapı genişliği seçimi FAREYLE ( gerçek basış ve bırakış ) açılır,
        şimdikinden başka bir seçenek seçilir:  seçilen değer.  Liste en üstte görünür,
        kutu açıkken aynı parçanın kalır."""
        secim = kutu.locator("#parca-kapi_genisligi")
        ad = kutu.get_attribute("aria-label")
        s = secim.bounding_box()
        self.sayfa.mouse.click(s["x"] + s["width"] / 2, s["y"] + s["height"] / 2)
        liste = self.sayfa.get_by_role("listbox")
        liste.wait_for()
        self.assertTrue(self._ustte(liste))
        #  Liste açıkken sayfanın geri kalanı aria-hidden ( Radix ):  kutu rolüyle bulunmaz
        acik = self.sayfa.locator("[data-olcu-kutu][role=dialog]")
        self.assertEqual(acik.count(), 1)
        self.assertEqual(acik.get_attribute("aria-label"), ad)
        secenek = liste.locator('[role=option]:not([data-state="checked"]):not([data-disabled])').first
        deger = secenek.inner_text().strip()
        secenek.click()
        liste.wait_for(state="detached")
        return deger

    def test_parca_kutusundaki_secim_fareyle_acilir(self):
        """6 Kas:  parça kutusundaki seçim ( kapı genişliği ) fareyle açılamıyordu — liste
        basışta açılıp sayfayı ( kutuyu da ) fareye kapatıyor, parçalar açık kalıyordu
        ( pointer-events: all ):  bırakış kutunun altındaki parçaya düşüyor, kutu o
        parçaya geçiyordu ( altında parça yoksa kapanıyordu ).  Liste açılır, kutu yerinde
        kalır, seçilen değer formun alanına yazılır."""
        self.ornek_projeyi_ac()
        kutu = self._parca_kutusu("kat_esigi")
        deger = self._kapi_genisligini_sec(kutu)
        istek, _c = self.iz.son("/api/uygulama/cizimler")
        self.assertEqual(istek["asansorler"][0]["kapi_genisligi"], deger)
        self.assertTrue(kutu.is_visible())

    def test_tuvalin_tam_ekraninda_acilir_ogeler(self):
        """6 Kas:  tuval tam ekrandayken Katmanlar menüsü, yardım, ipuçları ve parça
        kutusunun seçim listesi görünmüyordu ( body'ye çiziliyorlardı;  tam ekranda yalnız
        tuvalin içi görünür ).  Tam ekrana girince çizim yeni boya sığdırılır ( sol üstte
        kalıyordu );  tam ekrandaki menüye basmak tuvale tıklama sayılmaz."""
        self.ornek_projeyi_ac()
        self.sayfa.get_by_role("button", name="Tam ekran").click()
        self.sayfa.wait_for_function("!!document.fullscreenElement")
        en, boy = self.sayfa.viewport_size["width"], self.sayfa.viewport_size["height"]

        def sigdi():
            f = self.sayfa.locator("figure[data-cizim]:visible").bounding_box()
            return f and abs(f["x"] + f["width"] / 2 - en / 2) < en * 0.05 and f["height"] > boy * 0.6

        #  Yeni boya sığdırılınca ( süreyle değil, olunca — 21 Kas )
        self._bekle(sigdi, "tam ekranda çizim yeni boya sığdırılmadı")
        f = self.sayfa.locator("figure[data-cizim]:visible").bounding_box()
        self.assertLess(abs(f["x"] + f["width"] / 2 - en / 2), en * 0.05, f)
        self.assertGreater(f["height"], boy * 0.6, f)
        katmanlar = self.sayfa.get_by_role("button", name="Katmanlar")
        katmanlar.click()
        eksen = self.sayfa.get_by_role("menuitemcheckbox", name="EKSEN")
        self.assertTrue(self._ustte(eksen))
        eksen.click()
        self.assertIn("1 gizli", katmanlar.inner_text())
        katmanlar.click()
        self.sayfa.get_by_role("button", name="Sığdır").hover()
        ipucu = self.sayfa.locator("[data-acilir]", has_text="Sığdır").first
        ipucu.wait_for()
        self.assertTrue(self._ustte(ipucu))
        kutu = self._parca_kutusu("kat_esigi")
        deger = self._kapi_genisligini_sec(kutu)
        istek, _c = self.iz.son("/api/uygulama/cizimler")
        self.assertEqual(istek["asansorler"][0]["kapi_genisligi"], deger)
        self.assertTrue(self.sayfa.evaluate("!!document.fullscreenElement"))
        self.sayfa.evaluate("document.exitFullscreen()")
        self.sayfa.wait_for_function("!document.fullscreenElement")

    def test_kat_cekmecesi_tuvale_yer_birakir(self):
        """6 Kas:  çekmece Girdiler panelinin YANINDA açılınca tuval 1280 px ekranda 88,
        1440'ta 248 px'e iniyordu — araç şeridi kesiliyor, durum hapı Katmanlar'ın
        üstüne biniyor, şerit düğmeleri 14 px.  Çekmece Girdiler'in yerinde açılır
        ( panel gizli, Uygunluk görünür — kullanıcının seçimi ), şerit yok ( tuval düşey
        kesitte kalır ), sığmayan durum hapı araç şeridinin altına iner;  odak çekmeceye
        geçer, kapanınca özetin düğmesine döner."""
        self.sayfa.set_viewport_size({"width": 1280, "height": 800})
        self.ornek_projeyi_ac()
        #  Uzun hap:  çizim uygun değil ( kuyu dibi −1,40 — test_sorunlu_cizim_ekranda_parcasi_kirmizi )
        self.kuyu_dibi_kotu("-1,40")
        self.iz.son("/api/uygulama/cizimler")
        tablo = self._katlar()
        olc = self.sayfa.evaluate(
            "() => { const kap = document.querySelector('figure[data-cizim]').parentElement.parentElement;"
            "  const k = kap.getBoundingClientRect();"
            "  const [a, h] = [...kap.querySelectorAll('[data-tuval-arac]')].map((e) => e.getBoundingClientRect());"
            "  return { tuval: k.width, tasma: a.right - k.right, hap: h.width,"
            "    biner: h.left < a.right && h.right > a.left && h.top < a.bottom && h.bottom > a.top } }"
        )
        self.assertGreaterEqual(olc["tuval"], 400, olc)
        self.assertLessEqual(olc["tasma"], 0, olc)
        self.assertGreater(olc["hap"], 100, olc)  # "Uygun değil · 1 sorun"
        self.assertFalse(olc["biner"], olc)
        self.assertEqual(self.sayfa.get_by_role("complementary", name="Girdiler").count(), 0)
        self.assertTrue(self.sayfa.get_by_role("complementary", name="Uygunluk").is_visible())
        self.assertEqual(self.sayfa.get_by_role("navigation", name="Çizimler").count(), 0)
        self.assertEqual(self.sayfa.evaluate("document.activeElement.id"), "kat-tablosu")
        tablo.get_by_role("button", name="Kat tablosunu kapat").click()
        self.assertTrue(self.sayfa.get_by_role("complementary", name="Girdiler").is_visible())
        self.assertTrue(self.sayfa.get_by_role("navigation", name="Çizimler").is_visible())
        self.assertEqual(self.sayfa.evaluate("document.activeElement.id"), "kat-ozeti-dugmesi")

    def test_uygunluk_karti_yukler_ve_kat_cekmecesi(self):
        """Ö3:  uygun değil kartı nedeni ve öneriyi sunucunun maddelerinden yazar;
        "Çizimde göster" bölümün parçalarının göründüğü çizime geçer;  kuyu tabanı
        yükleri kapalı listede ( tablosu hesap belgesinde );  kat tablosu açılınca tuval B-B'de,
        kapanınca önceki çizimde ( K5 )."""
        self.ornek_projeyi_ac()
        panel = self.sayfa.get_by_role("complementary", name="Uygunluk")
        _istek, hesap = self.iz.son("/api/uygulama/coklu")
        #  Kuyu tabanı yükleri panelde tablo değil ( 6 Kas:  sayılar hesap belgesinde ):  bölüm
        #  kapalı listede, gri noktayla
        kt = next(b for b in hesap["asansorler"][0]["bolumler"] if b["kimlik"] == "kuyu_tabani")
        self.assertNotIn(kt["sonuc"]["degerler"][0]["aciklama"], panel.inner_text())
        panel.get_by_role("button", name=re.compile(r"^Uygun bölümler")).click()
        kucuk = lambda m: m.replace("I", "ı").replace("İ", "i").lower()
        self.assertIn(kucuk(kt["ad"])[:20], kucuk(panel.inner_text()))
        self.alan_kutusu("motor_gucu").fill("2")
        _istek, hesap = self.iz.son("/api/uygulama/coklu")
        motor = next(b for b in hesap["asansorler"][0]["bolumler"] if b["kimlik"] == "motor_gucu")
        (madde,) = motor["sonuc"]["maddeler"]
        kart = panel.locator("article").filter(has_text=madde["neden"])
        self.assertIn(madde["oneri"], kart.inner_text())
        kart.get_by_role("button", name="Çizimde göster").click()
        gorunen = self.sayfa.locator("figure[data-cizim]:visible")
        self.assertEqual(gorunen.count(), 1)
        self.assertGreater(gorunen.locator(".parca-hesap-secili").count(), 0)
        once = gorunen.get_attribute("data-cizim")
        tablo = self._katlar()
        self.assertEqual(
            self.sayfa.locator("figure[data-cizim]:visible").get_attribute("data-cizim"), "kuyu_kesiti_on"
        )
        tablo.get_by_role("button", name="Kat tablosunu kapat").click()
        self.assertEqual(self.sayfa.locator("figure[data-cizim]:visible").get_attribute("data-cizim"), once)
        #  Çekmece açıkken Girdiler gizli ( 6 Kas ):  "İlgili girdiler" çipi çekmeceyi kapatır,
        #  grubu Girdiler panelinde gösterir — açık kalsa çip hiçbir şey göstermezdi
        grup = self.sema["bolum_grubu"]["motor_gucu"][0]
        self._katlar()
        kart.get_by_role("button", name=grup, exact=True).click()
        self.assertEqual(self.sayfa.get_by_role("region", name="Kat tablosu").count(), 0)
        self.assertTrue(self.sayfa.get_by_role("complementary", name="Girdiler").is_visible())
        self.assertTrue(self.sayfa.locator(f'[data-grup="{grup}"]').is_visible())

    # ------------------------------------------------------------ 7 sorunlu çizim
    def test_sorunlu_cizim_ekranda_parcasi_kirmizi(self):
        """Kuyu dibi kotu −1,75 → −1,40:  kabin tam ezilmiş tamponundayken en alt kısmı
        ( kabin kasnağı ) kuyu tabanına 485 < 500 mm ( m.5.2.5.8.2 a ).  25 Kas'a dek tetik
        kuyu 2.400'dü ( regülatör sağ küpeştenin 9 mm yanında ):  küpeşte tavana asılı
        parçalardan da içeri alınınca o düzen kurulur.  Çizim yine gelir;  sorunun parçaları
        kırmızı;  soruna tıklayınca tuval o çizimde parçaya yakınlaşır ( bütün
        kesit sığınca tepedeki korkuluk okunmuyordu );  düzelince işaret kalkar."""
        self.ornek_projeyi_ac()
        self.kuyu_dibi_kotu("-1,40")
        istek, cizim = self.iz.son("/api/uygulama/cizimler")
        self.assertEqual(istek["asansorler"][0]["kuyu_dibi_kotu"], "-1,40")
        self.assertFalse(cizim["aktif"])
        self.assertEqual(self.sayfa.locator("figure[data-cizim]").count(), len(cizim["cizimler"]))
        kart = self.sayfa.get_by_role("alert")
        self.assertIn("Çizim uygun değil", kart.inner_text())
        (sorun,) = cizim["sorunlar"]
        self.assertTrue(sorun["parcalar"])
        kirmizi = self.sayfa.locator(".parca-sorunlu")
        self.assertGreater(kirmizi.count(), 0)
        adlar = {kirmizi.nth(j).get_attribute("data-ad") for j in range(kirmizi.count())}
        self.assertEqual(adlar, set(sorun["parcalar"]))

        kart.get_by_role("button", name=sorun["metin"]).click()
        secili = self.sayfa.locator(f'figure[data-cizim="{sorun["cizim"]}"] .parca-sorun-secili')
        secili.first.wait_for(state="attached")
        tuval = self.sayfa.locator(".bg-tuval").bounding_box()

        def gorunen():
            #  Görünür öğeler ( boyutsuz öğenin kutusu yok )
            return [
                k
                for j in range(secili.count())
                if (k := secili.nth(j).bounding_box()) and (k["width"] or k["height"])
            ]

        def yakinlasti():
            k = gorunen()
            return (
                k
                and self._yakinlik() > 100
                and min(x["y"] for x in k) >= tuval["y"]
                and max(x["y"] + x["height"] for x in k) <= tuval["y"] + tuval["height"]
            )

        #  Yakınlaşma bitince ( süreyle değil, olunca — 21 Kas )
        self._bekle(yakinlasti, "sorunun parçalarına yakınlaşılmadı")
        kutular = gorunen()
        self.assertTrue(kutular)
        ust = min(k["y"] for k in kutular)
        alt = max(k["y"] + k["height"] for k in kutular)
        #  Parçalar tuvalin içinde ve okunacak boyda
        self.assertGreaterEqual(ust, tuval["y"])
        self.assertLessEqual(alt, tuval["y"] + tuval["height"])
        #  Sorunun tek parçası kabin kasnağı ( Ø 320 ):  yakınlaşınca ~34 px ( 25 Kas'a dek tetiğin
        #  parçaları korkuluk + regülatördü, 80 px'i aşıyordu )
        self.assertGreater(alt - ust, 25, kutular)
        #  Yakınlaştı ( hepsi sığdığındaki görünümden büyük ) — A-A'ya gidip bütün
        #  kuyuyu sığdırınca %63'e uzaklaşıyordu
        arac = self.sayfa.locator("[data-tuval-arac]").first.inner_text()
        self.assertGreater(int(re.search(r"(\d+)%", arac).group(1)), 100, arac)

        #  Açılıştaki girdiye dönüş:  yanıt önbellekten ( istek gitmeyebilir ) — ekrana bakılır
        self.kuyu_dibi_kotu("-1,75")
        self.sayfa.get_by_role("alert").wait_for(state="detached")
        self.assertEqual(self.sayfa.locator(".parca-sorunlu, .parca-sorun-secili").count(), 0)

    def test_duzeltme_oner_ve_uygula(self):
        """Kuyu dibi kotu −1,75 → −1,40 ( kabin kasnağı kuyu tabanına 485 < 500 mm ):
        düzeltme gelir — kuyu dibi kotunun sınırı −1,42 ( son değişiklik:  ön yüz son temiz
        girdiyi gönderir;  bina ölçüsü ), türevden kabin tamponu – çarpma arası;  "Uygula"
        kutuya yazar, sorun kalkar ( uclar/care_uclari.py ).  Kabin kasnağı 320 → 290 önerisi
        2 Ara'dan beri gelmez:  halat 8 mm, 290 < 40 × 8 ( care_uclari.KASNAKLAR ).
        25 Kas'a dek tetik kuyu 2.400'dü:  küpeşte tavana asılı parçalardan da içeri
        alınınca o düzen kurulur."""
        self.ornek_projeyi_ac()
        self.kuyu_dibi_kotu("-1,40")
        self.iz.sakin()
        kart = self.sayfa.get_by_role("alert")
        with self.sayfa.expect_response(
            lambda r: r.url.endswith("/api/uygulama/care"), timeout=30_000
        ) as yanit:
            kart.get_by_role("button", name="Düzeltme öner").click()
        #  Akışlı yanıt ( 20 Kas — aramanın aşamaları ):  son satırın sonucu
        d = yanit_govdesi(yanit.value)
        self.assertTrue(d["aktif"], d)
        oneriler = {o["anahtar"]: o["yeni"] for c in d["careler"] for o in c["oneriler"]}
        self.assertEqual(oneriler, {"kuyu_dibi_kotu": -1.42, "kabin_carpma_arasi": 135})
        liste = kart.get_by_role("list", name="Düzeltmeler")
        liste.wait_for()
        self.assertIn("bina ölçüsü", liste.inner_text())
        carpma = re.escape(self.ad("kabin_carpma_arasi"))
        kart.get_by_role("button", name=re.compile(rf"^{carpma} 135 yap$")).click()
        self.sayfa.get_by_role("alert").wait_for(state="detached")
        self.assertEqual(self.alan_kutusu("kabin_carpma_arasi").input_value(), "135")
        istek, cizim = self.iz.son("/api/uygulama/cizimler")
        self.assertEqual(istek["asansorler"][0]["kabin_carpma_arasi"], "135")
        self.assertTrue(cizim["aktif"], cizim.get("hata"))

    def test_duzeltmenin_hesapta_cikaracagi_bolum_soylenir(self):
        """Düzeltmeden sonra hesapta uygun olmayan çıkacak bölüm önerinin yanında söylenir
        ( sunucu hesapta_ortaya_cikan — 1 Kas;  ekran göstermiyordu, 9 Kas )."""
        self.ornek_projeyi_ac()
        self.kuyu_dibi_kotu("-1,40")
        self.iz.sakin()

        def yama(route):
            yanit = route.fetch()
            if "application/x-ndjson" not in (yanit.headers.get("content-type") or ""):
                d = yanit.json()
                d["careler"][0]["oneriler"][0]["hesapta_ortaya_cikan"] = ["motor_gucu"]
                return route.fulfill(response=yanit, json=d)
            #  Akışlı yanıt ( 20 Kas — aramanın aşamaları ):  son satırın sonucu yamalanır
            satirlar = [json.loads(s) for s in yanit.text().splitlines() if s.strip()]
            satirlar[-1]["sonuc"]["careler"][0]["oneriler"][0]["hesapta_ortaya_cikan"] = ["motor_gucu"]
            govde = "".join(json.dumps(s, ensure_ascii=False) + "\n" for s in satirlar)
            route.fulfill(status=200, content_type="application/x-ndjson", body=govde)

        self.sayfa.route("**/api/uygulama/care", yama)
        kart = self.sayfa.get_by_role("alert")
        kart.get_by_role("button", name="Düzeltme öner").click()
        kart.get_by_role("list", name="Düzeltmeler").first.wait_for()
        self.assertIn("hesapta 1 bölüm uygun değil çıkar", kart.inner_text())

    def test_secim_ciftinin_kutulari_birlikte_yazilir(self):
        """Seçim çifti ( 2 Ara — care_uclari.SECIM_CIFTLERI ):  öneri ikinci kutuyu "ek"te taşır;
        kartta ikisi de yazılır, "Uygula" ikisini TEK adımda yazar ( biri tek başına sorunu
        gidermez ).  Yanıt yamalanır:  örnek projede çift gerekmez."""
        self.ornek_projeyi_ac()
        self.kuyu_dibi_kotu("-1,40")
        self.iz.sakin()
        sig = self.ad("siginma_tipi_dip")
        ek = [
            {
                "anahtar": "siginma_tipi_dip",
                "etiket": sig,
                "eski": "Çömelme",
                "girilmis": False,
                "yeni": "Yatarak",
            }
        ]

        def ekle(d):
            #  Çarpma arasının önerisine ( sıradaki yeri sabit değil )
            o = next(o for c in d["careler"] for o in c["oneriler"] if o["anahtar"] == "kabin_carpma_arasi")
            o["ek"] = ek

        def yama(route):
            yanit = route.fetch()
            if "application/x-ndjson" not in (yanit.headers.get("content-type") or ""):
                d = yanit.json()
                ekle(d)
                return route.fulfill(response=yanit, json=d)
            satirlar = [json.loads(s) for s in yanit.text().splitlines() if s.strip()]
            ekle(satirlar[-1]["sonuc"])
            govde = "".join(json.dumps(s, ensure_ascii=False) + "\n" for s in satirlar)
            route.fulfill(status=200, content_type="application/x-ndjson", body=govde)

        self.sayfa.route("**/api/uygulama/care", yama)
        kart = self.sayfa.get_by_role("alert")
        kart.get_by_role("button", name="Düzeltme öner").click()
        kart.get_by_role("list", name="Düzeltmeler").first.wait_for()
        self.assertIn("birlikte uygulanır", kart.inner_text())
        carpma = re.escape(self.ad("kabin_carpma_arasi"))
        dugme = kart.get_by_role(
            "button", name=re.compile(rf"^{carpma} 135 ve {re.escape(sig)} Yatarak yap$")
        )
        dugme.first.click()
        self.iz.sakin()
        istek, _cizim = self.iz.son("/api/uygulama/cizimler")
        a = istek["asansorler"][0]
        self.assertEqual((a.get("kabin_carpma_arasi"), a.get("siginma_tipi_dip")), ("135", "Yatarak"))
        self.sayfa.unroute("**/api/uygulama/care")

    def test_duzeltme_asansorune_yazilir(self):
        """İkiz asansörler ( eklenen asansör 1. asansörün kopyası ):  sorunun
        metni ikisinde aynı.  1.'nin düzeltmeleri 2.'nin kartında görünmez —
        istek bütün asansörleri taşır, sekme değişince aynı kalıyordu;  "Uygula"
        1. için bulunan değeri 2.'ye yazıyordu ( 20 Eki ).  2.'nin düzeltmeleri
        kendisinin:  hiç temiz çizimi olmadığından son değişikliğin sınırı yok
        ( aynı kabin yüksekliğini türevden bulur ), türevden kuyu tavanının kotu
        +46,53 var ( örnek kotla );  yalnız 2.'ye yazılır.  Sorun:  kabin iç
        yüksekliği 2.100 → 2.400 — kabin halat bağlantısı korkuluğa 25 < 300,
        revizyon kutusuna 225 < 500 ( 24 Kas'a dek kuyu 2.300 idi:  korkuluk
        kuralı düzelince o düzen kurulur;  25 Kas'a dek kabin 2.200 idi:  küpeşte
        tavana asılı parçalardan da içeri alınınca o düzen kurulur )."""
        self.ornek_projeyi_ac()
        self.alan_kutusu("kabin_ic_yuksekligi").fill("2400")
        self.iz.sakin()
        self.sayfa.get_by_role("button", name="Asansör ekle").click()
        self.iz.sakin()
        birinci, ikinci = self.sekmeler().nth(0), self.sekmeler().nth(1)
        birinci.click()
        self.iz.sakin()

        def care_iste():
            kart = self.sayfa.get_by_role("alert")
            with self.sayfa.expect_response(
                lambda r: r.url.endswith("/api/uygulama/care"), timeout=30_000
            ) as yanit:
                kart.get_by_role("button", name="Düzeltme öner").click()
            #  İki sorun ( revizyon kutusu, korkuluk ):  her birinin kendi listesi
            kart.get_by_role("list", name="Düzeltmeler").first.wait_for()
            return yanit.value.request.post_data_json["asansor"], kart

        self.assertEqual(care_iste()[0], 0)
        ikinci.click()
        self.iz.sakin()
        kart = self.sayfa.get_by_role("alert")
        self.assertIn("Korkuluk – tavan parçası", kart.inner_text())
        self.assertEqual(kart.get_by_role("list", name="Düzeltmeler").count(), 0)
        self.assertEqual(kart.get_by_role("button", name="Yeniden ara").count(), 0)

        asansor, kart = care_iste()
        self.assertEqual(asansor, 1)
        self.assertNotIn("son değişikliğin sınırı", kart.inner_text())
        tavan = re.escape(self.ad("kuyu_tavani_kotu"))
        #  Aynı düzeltme iki sorunun listesinde:  birine basılır, ikisi birden gider
        kart.get_by_role("button", name=re.compile(rf"^{tavan} 46,53 yap$")).first.click()
        self.sayfa.get_by_role("alert").wait_for(state="detached")
        self.assertEqual(
            [(a.get("kabin_ic_yuksekligi"), a.get("kuyu_tavani_kotu")) for a in self.kayitli_asansorler()],
            [("2400", "+46,25"), ("2400", "46,53")],
        )

    def test_duzeltme_degisen_girdiyle_uygulanmaz(self):
        """24 Eki ( dış inceleme ):  girdi değişince yeni çizim gelene kadar eski
        çizimin düzeltmeleri kartta kalıyor, "Uygula" eski girdide sınanmış değeri
        yeni girdinin üstüne yazıyordu.  Yeni çizim beklenirken ne düzeltmeler ne
        arama düğmesi görünür;  girdi ekrandaki çizimin girdisine dönünce aynı
        girdinin sınanmış düzeltmeleri geri gelir."""
        self.ornek_projeyi_ac()
        self.kuyu_dibi_kotu("-1,40")
        self.iz.sakin()
        kart = self.sayfa.get_by_role("alert")
        with self.sayfa.expect_response(lambda r: r.url.endswith("/api/uygulama/care"), timeout=30_000):
            kart.get_by_role("button", name="Düzeltme öner").click()
        liste = kart.get_by_role("list", name="Düzeltmeler")
        liste.wait_for()
        uygula = kart.get_by_role("button", name=re.compile(r" yap$"))
        arama = kart.get_by_role("button", name=re.compile(r"^(Düzeltme öner|Yeniden ara)$"))
        self.assertGreater(uygula.count(), 0)
        tutulan = []
        self.sayfa.route("**/api/uygulama/cizimler", lambda r: tutulan.append(r))
        try:
            #  Girdi değişir, yeni çizim yolda tutulur:  ekranda eski çizim ve sorunu
            self.kuyu_dibi_kotu("-1,41")
            for _ in range(100):
                if tutulan:
                    break
                self.sayfa.wait_for_timeout(100)
            self.assertTrue(tutulan, "çizim isteği gitmedi")
            self.assertIn("Kuyu tabanı – kabinin en alt kısmı", kart.inner_text())
            self.assertEqual((liste.count(), uygula.count(), arama.count()), (0, 0, 0))
            #  Ekrandaki çizimin girdisine dönüş:  onun düzeltmeleri yine geçerli
            self.kuyu_dibi_kotu("-1,40")
            liste.wait_for()
            self.assertGreater(uygula.count(), 0)
        finally:
            for r in tutulan:
                r.continue_()
            self.sayfa.unroute("**/api/uygulama/cizimler")
        self.iz.sakin()
        self.assertEqual(self.kayitli_asansorler()[0].get("kuyu_dibi_kotu"), "-1,40")

    # ------------------------------------------------------------ 5 teslim
    def test_teslim_onaysiz_kapali_onayli_paket_iner(self):
        """KÂĞIT ENİ ( 19 Kas ):  ilk açılışta 60 cm;  90 cm seçilince paket 90 cm'lik ruloya dizilir
        ( OKUBENI, DXF'in çerçevesi 900 mm ) ve seçim bu tarayıcıda hatırlanır."""
        self.ornek_projeyi_ac()
        self.sayfa.get_by_role("button", name="Teslim").click()
        teslim = self.sayfa.get_by_role("dialog", name="Teslim")
        #  Paketin içeriğinde elektrik projesi de yazar ( 23 Eki:  pakette vardı, listede yoktu );
        #  tam eşleşme:  çekmecenin açıklaması da "elektrik projesi" der
        teslim.get_by_text("Elektrik projesi", exact=True).wait_for()
        self.assertIn("asansör başına bir A3 sayfa", teslim.inner_text())
        kagit = teslim.get_by_role("radiogroup", name="Kâğıt eni")
        self.assertEqual(kagit.get_by_role("radio", name="60 cm").get_attribute("aria-checked"), "true")
        kagit.get_by_role("radio", name="90 cm").click()
        paket = teslim.get_by_role("button", name=re.compile("Paketi indir"))
        self.assertTrue(paket.is_disabled())
        teslim.get_by_role("checkbox").check()
        self.assertTrue(paket.is_enabled())
        with self.sayfa.expect_download(timeout=180_000) as indirme:
            paket.click()
        with tempfile.TemporaryDirectory() as klasor:
            yol = os.path.join(klasor, "paket.zip")
            indirme.value.save_as(yol)
            with open(yol, "rb") as f:
                z = zipfile.ZipFile(io.BytesIO(f.read()))
            adlar = z.namelist()
            okubeni = z.read("OKUBENI.txt").decode("utf-8")
            dxf = z.read(next(a for a in adlar if a.endswith(".dxf"))).decode("utf-8")
        self.assertTrue(any(a.endswith(".pdf") for a in adlar), adlar)
        self.assertTrue(any(a.endswith(".uygulama") for a in adlar), adlar)
        self.assertTrue(any(a.lower().endswith((".dxf", ".dwg")) for a in adlar), adlar)
        self.assertIn("90 cm enindeki rulo", okubeni)
        sol = [
            e
            for e in ezdxf.read(io.StringIO(dxf)).modelspace().query("LINE")
            if abs(e.dxf.start.x - pafta.BANT[0]) < 0.5 and abs(e.dxf.end.x - pafta.BANT[0]) < 0.5
        ]
        self.assertEqual([round(abs(e.dxf.end.y - e.dxf.start.y)) for e in sol], [900])
        #  Seçim hatırlanır
        self.sayfa.keyboard.press("Escape")
        self.sayfa.reload()
        self.iz.sakin()
        self.sayfa.get_by_role("button", name="Teslim").click()
        kagit = self.sayfa.get_by_role("dialog", name="Teslim").get_by_role("radiogroup", name="Kâğıt eni")
        self.assertEqual(kagit.get_by_role("radio", name="90 cm").get_attribute("aria-checked"), "true")

    def test_hesabin_uygun_bulmadigi_bolum_turuncu_teslim_ayrica_onaylanir(self):
        """1 Kas:  motor küçültülünce hesap "motor gücü uygun değil" der, çizim
        kurulur.  Makine ve tahrik kasnağı tuvalde turuncu;  panelde bölüme
        tıklanınca vurgulanır;  paket iki onayla iner ( değerler + uygun
        olmayan bölümler ) — girdi düzelince ikinci onay kalkar."""
        self.ornek_projeyi_ac()
        self.alan_kutusu("motor_gucu").fill("1")
        self.iz.sakin()
        _istek, cizim = self.iz.son("/api/uygulama/cizimler")
        self.assertTrue(cizim["aktif"], cizim.get("hata"))
        self.assertIn("motor_gucu", cizim["hesap_parcalari"])
        turuncu = self.sayfa.locator(".parca-hesap")
        self.assertGreater(turuncu.count(), 0)
        adlar = {turuncu.nth(j).get_attribute("data-ad") for j in range(turuncu.count())}
        self.assertLessEqual(adlar, {a for p in cizim["hesap_parcalari"].values() for a in p})
        self.assertEqual(self.sayfa.locator(".parca-hesap-secili").count(), 0)
        panel = self.sayfa.get_by_role("complementary", name="Uygunluk")
        panel.get_by_role("button", name=re.compile("MOTOR GÜCÜ", re.I)).click()
        secili = self.sayfa.locator(".parca-hesap-secili")
        secili.first.wait_for(state="attached")
        self.assertEqual(
            {secili.nth(j).get_attribute("data-ad") for j in range(secili.count())},
            set(cizim["hesap_parcalari"]["motor_gucu"]) & adlar,
        )

        self.sayfa.get_by_role("button", name="Teslim").click()
        teslim = self.sayfa.get_by_role("dialog", name="Teslim")
        paket = teslim.get_by_role("button", name=re.compile("Paketi indir"))
        teslim.get_by_role("checkbox", name=re.compile("gözden geçirdim")).check()
        ikinci = teslim.get_by_role("checkbox", name=re.compile("bilerek teslim"))
        self.assertTrue(paket.is_disabled())
        ikinci.check()
        self.assertTrue(paket.is_enabled())
        #  Girdi düzelince bölüm uygun:  ikinci onay kalkar, paket yine açık
        self.sayfa.keyboard.press("Escape")
        self.alan_kutusu("motor_gucu").fill("12,5")
        self.iz.sakin()
        self.assertEqual(self.sayfa.locator(".parca-hesap").count(), 0)
        self.sayfa.get_by_role("button", name="Teslim").click()
        teslim.get_by_role("checkbox", name=re.compile("gözden geçirdim")).wait_for()
        self.assertEqual(teslim.get_by_role("checkbox", name=re.compile("bilerek teslim")).count(), 0)

    def test_teslim_sorunlu_cizimde_paket_kapali_hesap_pdf_acik(self):
        self.ornek_projeyi_ac()
        self.kuyu_dibi_kotu("-1,40")
        self.iz.sakin()
        self.sayfa.get_by_role("button", name="Teslim").click()
        teslim = self.sayfa.get_by_role("dialog", name="Teslim")
        teslim.get_by_text(re.compile(r"Çizimde 1 sorun var")).wait_for()
        teslim.get_by_role("checkbox").check()
        self.assertTrue(teslim.get_by_role("button", name=re.compile("Paketi indir")).is_disabled())
        self.assertTrue(teslim.get_by_role("button", name="Yalnız hesap PDF'i").is_enabled())

    def test_reddedilen_asansor_ekrani_cokertmez_teslimi_kapatir(self):
        """22 Eki ( dış inceleme ):  ikinci asansöre dar kuyu ( 1000 ) girilince
        yanıt yine aktif, reddedilenin bölümleri yok — ekran olmayan listeyi
        okuyup çöküyordu, yenilemek de kurtarmıyordu ( proje kayıtlı ).  Artık
        sebebi görünür, teslim kapanır;  yenilenen sayfa açılır."""
        self.ornek_projeyi_ac()
        self.sayfa.get_by_role("button", name="Asansör ekle").click()
        self.iz.sakin()
        self.alan_kutusu("kuyu_genisligi").fill("1000")
        _istek, hesap = self.iz.son("/api/uygulama/coklu")
        self.assertTrue(hesap["aktif"])
        self.assertFalse(hesap["asansorler"][1]["aktif"])
        self.assertIn("2 nolu asansör", self.sayfa.get_by_role("alert").inner_text())
        self.sayfa.get_by_role("button", name="Teslim").click()
        teslim = self.sayfa.get_by_role("dialog", name="Teslim")
        teslim.get_by_text(re.compile(r"2 nolu asansör hesaplanamadı")).wait_for()
        teslim.get_by_role("checkbox").check()
        self.assertTrue(teslim.get_by_role("button", name=re.compile("Paketi indir")).is_disabled())
        #  Kayıtlı proje yeniden açılır ( eskiden yenilemede de çöküyordu )
        self.sayfa.reload()
        self.iz.sakin()
        self.sayfa.get_by_role("button", name="Teslim").wait_for()

    def test_hesap_gorunumunde_duzelen_cizim_teslimi_kapatmaz(self):
        """22 Eki ( dış inceleme ):  çizimde sorun varken hesap görünümüne geçilip
        girdi düzeltildi;  hesap görünümünde çizim istenmediği için eski sorunlu
        çizim teslimi kapatıyordu.  Teslim açılınca son girdinin çizimi istenir."""
        self.ornek_projeyi_ac()
        self.kuyu_dibi_kotu("-1,40")
        self.iz.sakin()
        self.sayfa.get_by_role("radio", name="Hesap").click()
        self.iz.sakin()
        self.kuyu_dibi_kotu("-1,75")
        self.iz.sakin()
        self.sayfa.get_by_role("button", name="Teslim").click()
        teslim = self.sayfa.get_by_role("dialog", name="Teslim")
        self.iz.sakin()
        self.assertNotIn("Çizimde 1 sorun var", teslim.inner_text())
        teslim.get_by_role("checkbox").check()
        self.assertTrue(teslim.get_by_role("button", name=re.compile("Paketi indir")).is_enabled())
        #  Ters yön:  hesap görünümünde bozulan çizim teslimde yakalanır
        self.sayfa.keyboard.press("Escape")
        self.kuyu_dibi_kotu("-1,40")
        self.iz.sakin()
        self.sayfa.get_by_role("button", name="Teslim").click()
        teslim.get_by_text(re.compile(r"Çizimde 1 sorun var")).wait_for()
        self.assertTrue(teslim.get_by_role("button", name=re.compile("Paketi indir")).is_disabled())

    # ------------------------------------------------------------ 8 sunucuya ulaşılamazsa
    def test_baslangic_verisi_gelmezse_ekran_soyler_yeniden_dener(self):
        """24 Eki ( dış inceleme ):  avan ekranı /api/secenekler düşünce hata
        göstermeden "Yükleniyor"da kalıyordu;  ofis standardı ve tablolar da
        ( /api/uygulama/alanlar ).  Ulaşılamadığı söylenir;  "Yeniden dene"
        sunucu dönünce ekranı açar."""
        for adres, uc, acilan in (
            ("/avan/trafik", "**/api/secenekler", self.sayfa.get_by_role("navigation", name="Adımlar")),
            (
                "/ofis-standardi",
                "**/api/uygulama/alanlar",
                self.sayfa.get_by_role("heading", name="Ofis standardı"),
            ),
            ("/tablolar", "**/api/uygulama/alanlar", self.sayfa.get_by_role("heading", name="Tablolar")),
        ):
            self.sayfa.route(uc, lambda r: r.fulfill(status=503, body="kapalı"))
            self.sayfa.goto(self.url + adres)
            hata = self.sayfa.get_by_role("alert")
            hata.get_by_role("button", name="Yeniden dene").wait_for(timeout=15_000)
            self.assertIn("Sunucuya ulaşılamadı", hata.inner_text(), adres)
            self.sayfa.unroute(uc)
            hata.get_by_role("button", name="Yeniden dene").click()
            acilan.wait_for()
            self.assertEqual(hata.count(), 0, adres)
            self.iz.sakin()
        #  Tarayıcı düşen isteği konsola yazar ( beklenen )
        self.iz.hatalar = [h for h in self.iz.hatalar if "503" not in h]

    def _yakinlik(self):
        """Tuvalin araç şeridindeki yakınlık ( % )."""
        return int(re.search(r"(\d+)%", self.sayfa.locator("[data-tuval-arac]").first.inner_text()).group(1))

    def _bekle(self, kosul, ileti, sure=15):
        son = time.time() + sure
        while not kosul():
            self.assertLess(time.time(), son, ileti)
            self.sayfa.wait_for_timeout(100)

    def test_avan_trafik_dusunce_proje_inmez(self):
        """24 Eki ( sınıf taraması ):  /api/trafik düşünce sonuç silinip köprü
        kalmıyordu, "Projeyi indir" açıktı — paket asansörsüz avan hesabıyla
        ( yalnız topraklama ) iniyordu;  avan adımı "Önce trafik hesabı" diyordu.
        İndirme kapanır, sebep söylenir, "Yeniden dene" sunucu dönünce açar."""
        self.sayfa.goto(self.url + "/avan/trafik")
        self.sayfa.evaluate(
            """() => localStorage.setItem('asansor:avan', JSON.stringify({
                trafik: {bina_tipi: 'Konut', bina_yuksekligi: '30', yapi_yuksekligi: '31', N: '10', h: '3',
                         hizli1: '20', hizli2: '2'},
                ekNufus: [],
                trafikAsansorleri: [{P: '8', kapi_genisligi: '800', kapi_tipi: 'Teleskopik Otomatik'}],
                ortak: {mk_yok: 'true', temel_a: '20', temel_b: '15'},
                avanAsansorleri: [{tanim: 'A', Hk: '34', kuyu_genisligi: '1800', kabin_boyu: '1400',
                                   kabin_genisligi: '1100'},
                                  {tanim: 'B', Hk: '34', kuyu_genisligi: '1800', kabin_boyu: '1400',
                                   kabin_genisligi: '1100'}, {}, {}],
                kapak: {project_title: 'Avan deneme'}}))"""
        )
        self.sayfa.goto(self.url + "/avan/trafik")
        self.iz.son("/api/avan")
        indir = self.sayfa.get_by_role("button", name="Projeyi indir")
        self._bekle(indir.is_enabled, "örnek avan projesi indirilemiyor")

        self.sayfa.route("**/api/trafik", lambda r: r.fulfill(status=503, body="kapalı"))
        self.sayfa.get_by_label("③ Kat sayısı N").fill("11")
        serit = self.sayfa.get_by_role("alert").filter(has_text="Sunucuya ulaşılamadı")
        serit.get_by_role("button", name="Yeniden dene").wait_for(timeout=15_000)
        self.assertTrue(indir.is_disabled())
        self.sayfa.get_by_role("link", name=re.compile("Avan hesapları")).click()
        self.sayfa.get_by_text("Trafik hesabı alınamadı").wait_for()
        self.assertEqual(self.sayfa.get_by_text("Önce trafik hesabı").count(), 0)

        self.sayfa.unroute("**/api/trafik")
        serit.get_by_role("button", name="Yeniden dene").click()
        serit.wait_for(state="detached")
        self._bekle(indir.is_enabled, "sunucu dönünce indirme açılmadı")
        istek, _avan = self.iz.son("/api/avan")
        self.assertTrue(any(a.get("aktif") for a in istek["girdiler"]["asansorler"]), istek)
        self.iz.hatalar = [h for h in self.iz.hatalar if "503" not in h]

    def test_baglanti_kopunca_yeniden_dene_gunceller(self):
        """24 Eki ( sınıf taraması ):  hesap / çizim isteği düşünce kart "bağlantı
        gelince kendiliğinden güncellenir" diyordu;  istek yalnız tarayıcının
        bağlantısı kopup gelince yeniden gider — sunucu yeniden başlayınca ekran
        girdi değişene kadar takılı kalıyordu.  "Yeniden dene" ister."""
        self.ornek_projeyi_ac()
        for uc in ("**/api/uygulama/coklu", "**/api/uygulama/cizimler"):
            self.sayfa.route(uc, lambda r: r.fulfill(status=503, body="kapalı"))
        self.alan_kutusu("kuyu_genisligi").fill("2210")
        kart = self.sayfa.get_by_role("alert").filter(has_text="Bağlantı yok")
        kart.get_by_role("button", name="Yeniden dene").wait_for(timeout=15_000)
        self.assertNotIn("kendiliğinden", kart.inner_text())

        for uc in ("**/api/uygulama/coklu", "**/api/uygulama/cizimler"):
            self.sayfa.unroute(uc)
        kart.get_by_role("button", name="Yeniden dene").click()
        kart.wait_for(state="detached")
        istek, hesap = self.iz.son("/api/uygulama/coklu")
        self.assertEqual(istek["asansorler"][0]["kuyu_genisligi"], "2210")
        self.assertTrue(hesap["aktif"], hesap.get("hata"))
        self.iz.hatalar = [h for h in self.iz.hatalar if "503" not in h]

    def test_kapak_onizlemesi_hata_yanitini_soyler(self):
        """24 Eki ( sınıf taraması ):  ağ geçidinin JSON olmayan hatası ( 502 )
        PDF diye çizilmeye çalışılıyor, pdf.js'in reddi yutuluyor, önizleme
        sonsuza dek dönüyordu.  Hata ve okunamayan PDF söylenir."""
        self.sayfa.goto(self.url + "/avan/trafik")
        self.sayfa.evaluate(
            """() => localStorage.setItem('asansor:avan', JSON.stringify({
                trafik: {bina_tipi: 'Konut'}, ekNufus: [], trafikAsansorleri: [{P: '8'}],
                ortak: {}, avanAsansorleri: [{}, {}, {}, {}], kapak: {project_title: 'Kapak deneme'}}))"""
        )
        uc = "**/api/indir/kapak-pdf"
        #  Yanıt başarılı ama PDF değil:  pdf.js okuyamaz
        self.sayfa.route(uc, lambda r: r.fulfill(status=200, content_type="application/pdf", body="bozuk"))
        self.sayfa.goto(self.url + "/avan/kapak")
        self.sayfa.get_by_role("alert").filter(has_text="Önizleme açılamadı").wait_for(timeout=15_000)
        self.sayfa.unroute(uc)

        #  Ağ geçidinin HTML hatası:  sebebi ve "Yeniden dene"
        self.sayfa.route(
            uc, lambda r: r.fulfill(status=502, content_type="text/html", body="<html>502</html>")
        )
        self.sayfa.get_by_label("Kapak başlığı").fill("Kapak deneme 2")
        hata = self.sayfa.get_by_role("alert").filter(has_text="Sunucu yanıt vermedi ( 502 )")
        hata.get_by_role("button", name="Yeniden dene").wait_for(timeout=15_000)
        self.sayfa.unroute(uc)
        hata.get_by_role("button", name="Yeniden dene").click()
        hata.wait_for(state="detached")
        main = self.sayfa.get_by_role("main")
        self._bekle(lambda: main.locator(".animate-spin").count() == 0, "önizleme çizilmedi")
        self.assertEqual(self.sayfa.get_by_role("alert").count(), 0)
        self.iz.hatalar = [h for h in self.iz.hatalar if "502" not in h]

    def _avan_kapagi(self, baslik="Kapak deneme"):
        self.sayfa.goto(self.url + "/avan/trafik")
        self.sayfa.evaluate(
            """b => localStorage.setItem('asansor:avan', JSON.stringify({
                trafik: {bina_tipi: 'Konut'}, ekNufus: [], trafikAsansorleri: [{P: '8'}],
                ortak: {}, avanAsansorleri: [{}, {}, {}, {}], kapak: {project_title: b}}))""",
            baslik,
        )
        self.sayfa.goto(self.url + "/avan/kapak")

    def test_kapak_onizlemesi_iscisini_kapatir(self):
        """24 Eki ( Codex ):  pdf.js her önizlemede yeni bir işçi ( Web Worker ) açıyor,
        kapatmıyordu — altı güncellemeden sonra altısı da çalışıyordu, kapaktan
        çıkınca da kapanmıyordu.  Sayfa çizilince belge işçisiyle kapanır."""
        self.sayfa.add_init_script(
            """(() => {
                const W = window.Worker;
                window.__isci = { acilan: 0, kapanan: 0 };
                window.Worker = class extends W {
                    constructor(...a) { super(...a); window.__isci.acilan++; }
                    terminate() { window.__isci.kapanan++; return super.terminate(); }
                };
            })()"""
        )
        self._avan_kapagi()
        isci = lambda: self.sayfa.evaluate("window.__isci")
        for i in range(1, 4):
            if i > 1:
                self.sayfa.get_by_label("Kapak başlığı").fill(f"Kapak deneme {i}")
            self._bekle(lambda n=i: isci()["acilan"] >= n, f"{i}. önizleme gelmedi")
            self._bekle(
                lambda: isci()["acilan"] == isci()["kapanan"], f"önizlemenin işçisi kapanmadı:  {isci()}"
            )
        self.assertEqual(self.sayfa.get_by_role("main").locator(".animate-spin").count(), 0)
        self.assertEqual(self.sayfa.get_by_role("alert").count(), 0)
        #  Kapaktan çıkınca açık işçi kalmaz
        self.sayfa.get_by_role("link", name=re.compile("Trafik hesabı")).click()
        self.sayfa.wait_for_url(re.compile(r"/avan/trafik$"))
        s = isci()
        self.assertEqual(s["acilan"], s["kapanan"], s)

    def test_indirme_yarida_kopunca_soyler(self):
        """24 Eki ( Codex ):  dosya inerken bağlantı kopunca ( gövde yarıda ) indirme
        reddediliyor, düğme sessizce eski hâline dönüyordu — dosya yok, ileti yok.
        Yanıtın ilk parçası gelip akış koparılır ( Playwright'ın route'u gövdeyi
        yarıda kesemez )."""
        self._avan_kapagi()
        self._bekle(
            lambda: self.sayfa.get_by_role("main").locator(".animate-spin").count() == 0, "önizleme çizilmedi"
        )
        self.sayfa.evaluate(
            """() => {
                const F = window.fetch.bind(window);
                window.fetch = async (u, o) => {
                    const r = await F(u, o);
                    if (!String(u).endsWith('/api/indir/kapak-pdf')) return r;
                    const okuyucu = r.body.getReader();
                    const akim = new ReadableStream({ async start(c) {
                        const { value } = await okuyucu.read();
                        okuyucu.cancel().catch(() => {});  // bağlantı gerçekten kopar ( ARIZA_BETIGI )
                        if (value) c.enqueue(value);
                        c.error(new TypeError('network error'));
                    } });
                    return new Response(akim, { status: r.status, headers: r.headers });
                };
            }"""
        )
        inen = []
        self.sayfa.on("download", lambda d: inen.append(d))
        dugme = self.sayfa.get_by_role("button", name="PDF", exact=True)
        dugme.click()
        self.sayfa.get_by_text("Dosya inerken bağlantı koptu").wait_for(timeout=15_000)
        self.assertTrue(dugme.is_enabled())
        self.assertEqual(inen, [])

    def test_avan_trafik_sutunu_kaldirilinca_karti_da_gider(self):
        """24 Eki ( sınıf taraması ):  avan kartları trafiğin verdiği asansörlerin
        sırasıyladır;  2. sütun kaldırılınca kartı yerinde kalıyor, 3. sütunun
        asansörü 2.'nin kabin ve kuyu ölçüleriyle hesaplanıyordu."""
        self.sayfa.goto(self.url + "/avan/trafik")
        self.sayfa.evaluate(
            """() => localStorage.setItem('asansor:avan', JSON.stringify({
                trafik: {bina_tipi: 'Konut', bina_yuksekligi: '30', yapi_yuksekligi: '31', N: '10', h: '3',
                         hizli1: '20', hizli2: '2'},
                ekNufus: [],
                trafikAsansorleri: [
                    {P: '8', kapi_genisligi: '800', kapi_tipi: 'Teleskopik Otomatik'},
                    {P: '13', kapi_genisligi: '900', kapi_tipi: 'Teleskopik Otomatik'},
                    {P: '10', kapi_genisligi: '900', kapi_tipi: 'Teleskopik Otomatik'}],
                ortak: {mk_yok: 'true', temel_a: '20', temel_b: '15'},
                avanAsansorleri: [
                    {tanim: 'A', Hk: '34', kuyu_genisligi: '1600', kabin_boyu: '1250', kabin_genisligi: '1000'},
                    {tanim: 'B', Hk: '34', kuyu_genisligi: '2000', kabin_boyu: '1500', kabin_genisligi: '1400'},
                    {tanim: 'C', Hk: '34', kuyu_genisligi: '1800', kabin_boyu: '1400', kabin_genisligi: '1100'},
                    {}],
                kapak: {project_title: 'Sütun deneme'}}))"""
        )
        self.sayfa.goto(self.url + "/avan/trafik")
        kart = lambda istek: [
            (a["tanim"], a["kapasite"], a["kabin_genisligi"])
            for a in istek["girdiler"]["asansorler"]
            if a["aktif"]
        ]
        istek, _avan = self.iz.son("/api/avan")
        self.assertEqual(kart(istek), [("A", "8", "1000"), ("B", "13", "1400"), ("C", "10", "1100")])
        self.sayfa.get_by_role("button", name="2. asansörü kaldır").click()
        istek, avan = self.iz.son("/api/avan")
        self.assertEqual(kart(istek), [("A", "8", "1000"), ("C", "10", "1100")])
        self.assertTrue(all(a["aktif"] for a in avan["asansorler"][:2]), avan)

    def test_avan_sonradan_secilen_kapasite_kartlari_kaydirmaz(self):
        """Sınıf taraması ( rastgele işlem dizisi ):  yeni avan projesinde 1. sütunun
        kapasitesi seçili gelmez.  2. sütunun kapasitesi seçilip 1. kart ( onun
        asansörü ) doldurulduktan sonra 1. sütuna kapasite seçilince kart kime gider?"""
        self.sayfa.goto(self.url + "/avan/trafik")
        self.sayfa.evaluate(
            """() => localStorage.setItem('asansor:avan', JSON.stringify({
                trafik: {bina_tipi: 'Konut', bina_yuksekligi: '30', yapi_yuksekligi: '31', N: '10', h: '3',
                         hizli1: '20', hizli2: '2'},
                ekNufus: [],
                trafikAsansorleri: [{kapi_genisligi: '800', kapi_tipi: 'Teleskopik Otomatik'},
                                    {P: '13', kapi_genisligi: '900', kapi_tipi: 'Teleskopik Otomatik'}],
                ortak: {mk_yok: 'true', temel_a: '20', temel_b: '15'},
                avanAsansorleri: [{tanim: 'B', Hk: '34', kuyu_genisligi: '2000', kabin_boyu: '1500',
                                   kabin_genisligi: '1400'}, {}, {}, {}],
                kapak: {project_title: 'Kapasite deneme'}}))"""
        )
        self.sayfa.goto(self.url + "/avan/trafik")
        istek, _avan = self.iz.son("/api/avan")
        aktif = [a for a in istek["girdiler"]["asansorler"] if a["aktif"]]
        self.assertEqual([(a.get("tanim"), a["kapasite"]) for a in aktif][:1], [("B", "13")])
        self.sayfa.get_by_label("1. asansör ⑧ Kapasite").click()
        self.sayfa.get_by_role("option", name="8 kişi", exact=True).click()
        istek, _avan = self.iz.son("/api/avan")
        aktif = {a["kapasite"]: a.get("tanim") for a in istek["girdiler"]["asansorler"] if a["aktif"]}
        self.assertEqual(aktif.get("13"), "B", f"13 kişilik asansörün kartı kaydı:  {aktif}")

    def test_duzeltmenin_son_temiz_girdisi_kendi_asansorunun(self):
        """Düzeltme öner son değişikliği asansörün SON TEMİZ girdisine göre arar;
        o girdi asansörün sırasıyla tutuluyor.  1. asansör kaldırılınca 2.'nin
        isteğine 1.'nin girdisi gidiyor mu?"""
        self.ornek_projeyi_ac()
        self.sayfa.get_by_role("button", name="Asansör ekle").click()
        self.alan_kutusu("kuyu_derinligi").fill("2750")
        self.iz.sakin()
        self.kuyu_dibi_kotu("-1,40")
        self.iz.sakin()
        self.sayfa.get_by_role("button", name=re.compile(r"asansörünü kaldır$")).first.click()
        self.iz.sakin()
        with self.sayfa.expect_request(
            lambda r: r.url.endswith("/api/uygulama/care"), timeout=30_000
        ) as istek:
            self.sayfa.get_by_role("alert").get_by_role("button", name="Düzeltme öner").click()
        onceki = (json.loads(istek.value.post_data) or {}).get("onceki") or {}
        self.assertIn(
            (onceki.get("asansor") or {}).get("kuyu_derinligi"),
            ("2750", None),
            "kaldırılan 1. asansörün son temiz girdisi gitti",
        )

    def test_asansor_sayisi_degisince_cizim_eski_listeyle_istenmez(self):
        """Sınıf taraması ( sıra / bayat eşleşme ):  ekleme, kaldırma ve geri almadan
        sonra seçili sıra yeni listenindir;  gecikmeli istek 300 ms eski listeyle
        gidiyordu — eklemede sunucu sırayı kırpıp son asansörün çizimini, kaldırmada
        kaldırılanınkini döndürüyordu ( yoldaki hesap yanıtı da eski sırayla gelip
        kaldırılanın hükümlerini kalanın sekmesine koyabiliyordu ).  25 Eki:  yalnız
        YENİ açılan projede geçiyordu ( durum yazımı gecikmeli değeri tesadüfen
        tazeliyordu );  yeniden açılan projede eski liste her seferinde gidiyordu —
        gecikmeli değer render sırasında yazılınca React onu geri alabiliyordu
        ( lib/proje useGecikmeli )."""
        self.ornek_projeyi_ac()
        self.sayfa.reload()
        self.iz.sakin()
        giden = []

        def dinle(r):
            if r.url.endswith("/api/uygulama/cizimler"):
                g = json.loads(r.post_data)
                giden.append((len(g["asansorler"]), g["asansor"]))

        self.sayfa.on("request", dinle)

        def dene(adim, dugme, sayi, gitmeli=None):
            giden.clear()
            dugme.click()
            self.iz.sakin()
            #  Aynı girdinin çizimi önbellekten gelir ( istek gitmeyebilir ):  eski listeyle giden olmamalı
            self.assertEqual([g for g in giden if g[0] != sayi], [], f"{adim}:  çizim eski listeyle istendi")
            if gitmeli:
                self.assertIn(gitmeli, giden, f"{adim}:  yeni listenin çizimi istenmedi")

        dene("ekleme", self.sayfa.get_by_role("button", name="Asansör ekle"), 2, (2, 1))
        #  Kalan asansör 1.'nin kopyası olmasın:  kaldırmadan sonraki istek önbellekte olmaz
        self.alan_kutusu("kuyu_derinligi").fill("2750")
        self.iz.sakin()
        kaldir = self.sayfa.get_by_role("button", name=re.compile(r"asansörünü kaldır$")).first
        dene("kaldırma", kaldir, 1, (1, 0))
        dene("geri alma", self.sayfa.get_by_role("status").get_by_role("button", name="Geri al"), 2)

    # ------------------------------------------------------------ 9 arıza matrisi
    #  24 Eki ( sınıf taraması ):  sessiz hata yolları birer birer bulunuyordu.  Ekranın
    #  konuştuğu her uç × her arıza:  ekran bir şey söyler ( sonsuza dek dönmez, sayfa
    #  hatası yok ), arıza kalkınca düzelir.  Arıza fetch'in sarmalıyla ( Playwright'ın
    #  route'u gövdeyi yarıda kesemez );  sessionStorage '__ariza' = { yol , tur }
    #  sayfa yenilense de durur.  ret:  sunucunun gerçek reddinin biçimi ( main.py
    #  IstekBoyutu, 413 ) — iletisi ekranda görünmeli.
    ARIZA_BETIGI = """(() => {
        const F = window.fetch.bind(window);
        window.__ariza = 0;
        window.fetch = async (girdi, secenek) => {
            let a = null;
            try { a = JSON.parse(sessionStorage.getItem('__ariza') || 'null'); } catch {}
            const adres = typeof girdi === 'string' ? girdi : girdi.url;
            if (!a || !adres.includes(a.yol)) return F(girdi, secenek);
            window.__ariza++;
            const yanit = (govde, durum, tur) =>
                new Response(govde, { status: durum, headers: { 'Content-Type': tur } });
            if (a.tur === 'baglanti') throw new TypeError('Failed to fetch');
            if (a.tur === 'sayfa') return yanit('<html><body>502 Bad Gateway</body></html>', 502, 'text/html');
            if (a.tur === 'ret')
                return yanit(JSON.stringify({ aktif: false, hata: ['DENEME REDDİ'] }), 413, 'application/json');
            if (a.tur === 'bozuk') return yanit('<html>bozuk</html>', 200, 'application/json');
            //  Yarıda kesilen yanıt:  ilk parçanın yarısı, sonra bağlantı GERÇEKTEN kopar ( 21 Kas — #159'un
            //  CI'ı:  okuyucu kapatılmadan bırakılınca gerçek istek açık kalıyordu;  akışlı paketin son
            //  satırı ( base64 ZIP, ~1 MB ) okunmayınca tarayıcının tamponu doluyor, istek bitmiyor,
            //  matrisin sonraki aşaması "sayfa sakinleşmedi" diye düşüyordu )
            const r = await F(girdi, secenek);
            const okuyucu = r.body.getReader();
            return new Response(new ReadableStream({ async start(c) {
                const { value } = await okuyucu.read();
                okuyucu.cancel().catch(() => {});
                if (value) c.enqueue(value.slice(0, Math.max(1, value.length >> 1)));
                c.error(new TypeError('network error'));
            } }), { status: r.status, headers: r.headers });
        };
        //  XMLHttpRequest DE ( 17 Kas — avan çizimi akışlı yanıtı XHR ile okur:  lib/api.akisla ):
        //  aynı beş arıza, ekranın dinlediği olaylarla ( onprogress · onload · onerror ).
        //  Eskiden yalnız fetch yakalanıyordu:  avan çizimi isteği arızasız gidiyordu
        //  ( "istek gitmedi" ).
        const X = window.XMLHttpRequest;
        window.XMLHttpRequest = class extends X {
            open(yontem, adres, ...kalan) {
                this.__adres = String(adres);
                this.__yontem = yontem;
                this.__basliklar = {};
                return super.open(yontem, adres, ...kalan);
            }
            setRequestHeader(k, v) {
                this.__basliklar[k] = v;
                return super.setRequestHeader(k, v);
            }
            send(govde) {
                let a = null;
                try { a = JSON.parse(sessionStorage.getItem('__ariza') || 'null'); } catch {}
                if (!a || !this.__adres.includes(a.yol)) return super.send(govde);
                window.__ariza++;
                //  Sahte yanıt:  durum, tür, metin;  olaylar sırayla ( önce ilerleme )
                const sahte = (metin, durum, tur, son) => {
                    Object.defineProperty(this, 'status', { value: durum, configurable: true });
                    Object.defineProperty(this, 'responseText', { value: metin, configurable: true });
                    this.getResponseHeader = (k) => (k.toLowerCase() === 'content-type' ? tur : null);
                    setTimeout(() => {
                        this.onprogress?.();
                        (son === 'hata' ? this.onerror : this.onload)?.();
                    }, 0);
                };
                if (a.tur === 'baglanti') return void setTimeout(() => this.onerror?.(), 0);
                if (a.tur === 'sayfa') return sahte('<html><body>502 Bad Gateway</body></html>', 502, 'text/html');
                if (a.tur === 'ret')
                    return sahte(JSON.stringify({ aktif: false, hata: ['DENEME REDDİ'] }), 413, 'application/json');
                if (a.tur === 'bozuk') return sahte('<html>bozuk</html>', 200, 'application/json');
                //  Yarıda kesilen yanıt:  gerçek yanıtın ilk parçasının yarısı, sonra bağlantı kopar
                //  ( gerçekten:  okuyucu kapatılır — fetch yolundaki not )
                F(this.__adres, { method: this.__yontem, headers: this.__basliklar, body: govde }).then(async (r) => {
                    const okuyucu = r.body.getReader();
                    const { value } = await okuyucu.read();
                    okuyucu.cancel().catch(() => {});
                    const yarim = value ? new TextDecoder().decode(value.slice(0, Math.max(1, value.length >> 1))) : '';
                    sahte(yarim, r.status, r.headers.get('Content-Type') || '', 'hata');
                }, () => setTimeout(() => this.onerror?.(), 0));
            }
        };
    })()"""
    #  Beş türün matrisi ~6–7 dk:  PR'da gerçek hata bulan iki tür koşar ( sunucunun
    #  reddi, yarıda kesilen yanıt );  beşi birden ARIZA_HEPSI=1 ile — Actions'ta elle
    #  başlatılan Denetim de beşini koşar ( ön yüzün sunucuyla konuşması değişince ).
    ARIZALAR = (
        ("baglanti", "sayfa", "ret", "bozuk", "kesik")
        if os.environ.get("ARIZA_HEPSI") == "1"
        else ("ret", "kesik")
    )
    #  Ekranın arızayı söylediği sözler ( "DENEME REDDİ":  sunucunun ret iletisi )
    ARIZA_SOZU = (
        "ulaşılamadı",
        "yanıt vermedi",
        "okunamadı",
        "koptu",
        "alınamadı",
        "açılamadı",
        "Bağlantı yok",
        "DENEME REDDİ",
    )

    def _ariza_kur(self, yol=None, tur=None):
        if not self.sayfa.url.startswith(self.url):
            return  # boş sayfada sessionStorage yok;  sayfa açılınca kurulur
        self.sayfa.evaluate(
            "a => a ? sessionStorage.setItem('__ariza', JSON.stringify(a)) : sessionStorage.removeItem('__ariza')",
            {"yol": yol, "tur": tur} if yol else None,
        )

    def _sozler(self):
        metin = self.sayfa.evaluate("document.body.innerText")
        return {s for s in self.ARIZA_SOZU if s in metin}

    def _arizalari_dene(self, ad, yol, hazirla, tetik, bulgular, duzelt=None, sure=15, get=False):
        """Her arıza türünde:  hazırla ( arızasız ) → arıza → tetik → ekran söyler mi →
        arıza kalkar → "Yeniden dene" ( yoksa duzelt, o da yoksa tetik ) → düzelir mi.
        duzelt=False:  düzelme denenmez ( paket gibi uzun istekler );  sure:  yanıtın
        en uzun süresi ( sn );  get:  gövdesiz istek — boyut reddi ( ret ) olmaz."""
        for i, tur in enumerate(self.ARIZALAR):
            if get and tur == "ret":
                continue
            on = f"{ad} · {tur}"
            self._ariza_kur()
            #  Önceki türde sayfa çöktüyse ( yönlendiricinin hata ekranı ) baştan açılır
            if getattr(self, "_cokmus", False):
                self.sayfa.reload()
                self.iz.sakin()
                self._cokmus = False
            hazirla(i)
            self.iz.sakin()
            once = self._sozler()
            h0 = len(self.iz.hatalar)
            self.sayfa.evaluate("window.__ariza = 0")
            self._ariza_kur(yol, tur)
            try:
                tetik(i)
            except Exception as e:  # noqa: BLE001 — bulgu olarak yazılır
                bulgular.append(f"{on}:  tetiklenemedi ( {str(e).splitlines()[0][:160]} )")
                continue
            yeni, son = set(), time.time() + sure
            while time.time() < son:
                yeni = self._sozler() - once
                if yeni:
                    break
                self.sayfa.wait_for_timeout(200)
            if not self.sayfa.evaluate("window.__ariza"):
                bulgular.append(f"{on}:  istek gitmedi ( tetik yanlış )")
            elif not yeni:
                donuyor = self.sayfa.locator(".animate-spin").count()
                bulgular.append(f"{on}:  ekran bir şey söylemedi{' — dönüp duruyor' if donuyor else ''}")
            elif tur == "ret" and "DENEME REDDİ" not in yeni:
                bulgular.append(
                    f"{on}:  sunucunun ret iletisi görünmedi ( ekranda:  {', '.join(sorted(yeni))} )"
                )
            hatalar = self.iz.hatalar[h0:]
            del self.iz.hatalar[h0:]
            if hatalar:
                bulgular.append(f"{on}:  sayfa / konsol hatası:  {[h[:200] for h in hatalar[:2]]}")
                self._cokmus = True
            self._ariza_kur()
            if not yeni or duzelt is False:
                continue
            dene = self.sayfa.get_by_role("button", name="Yeniden dene")
            try:
                if dene.count() and dene.first.is_visible():
                    dene.first.click()
                else:
                    (duzelt or tetik)(i)
            except Exception as e:  # noqa: BLE001
                bulgular.append(f"{on}:  düzeltilemedi ( {str(e).splitlines()[0][:160]} )")
                continue
            kalan, son = yeni, time.time() + max(20, sure)
            while time.time() < son:
                kalan = self._sozler() & yeni
                if not kalan:
                    break
                self.sayfa.wait_for_timeout(250)
            if kalan:
                bulgular.append(f"{on}:  arıza kalkınca düzelmedi ( ekranda:  {', '.join(sorted(kalan))} )")
            del self.iz.hatalar[h0:]

    def test_ariza_duzenegi_kesikte_baglantiyi_kapatir(self):
        """Düzeneğin kendini sınaması ( 21 Kas — #159'un CI'ı ):  "kesik" arızası gerçek isteğin ilk
        parçasını okuyup okuyucuyu kapatmadan bırakıyordu;  akışlı paketin son satırı ( ~1 MB )
        okunmayınca istek bitmiyor, matrisin sonraki aşaması "sayfa sakinleşmedi" diye düşüyordu.
        Kesikten sonra gerçek istek kapanmalı:  bağlantı gerçekten kopar ( sunucu da işi bırakır )."""
        self.sayfa.add_init_script(self.ARIZA_BETIGI)
        self.ornek_projeyi_ac()
        self.sayfa.get_by_role("button", name="Teslim").click()
        teslim = self.sayfa.get_by_role("dialog", name="Teslim")
        teslim.get_by_role("checkbox").check()
        self._ariza_kur("/api/indir/uygulama-dwg", "kesik")
        self.sayfa.evaluate("window.__ariza = 0")
        teslim.get_by_role("button", name=re.compile("Paketi indir")).click()
        self._bekle(self._sozler, "kesik arıza ekranda söylenmedi")
        self.assertEqual(self.sayfa.evaluate("window.__ariza"), 1)
        self._ariza_kur()

        def acik():
            return [ad for ad, _t in self.iz.suren.values() if "indir/uygulama-dwg" in ad]

        self._bekle(lambda: not acik(), f"kesik arıza gerçek isteği açık bıraktı:  {acik()}", sure=10)

    def test_ariza_matrisi_uygulama(self):
        self.sayfa.add_init_script(self.ARIZA_BETIGI)
        b = []
        self.ornek_projeyi_ac()
        adres = self.sayfa.url

        def ac(i):
            self.sayfa.keyboard.press("Escape")
            if self.sayfa.url != adres or self._sozler():
                self.sayfa.goto(adres)
                self.iz.sakin()

        def kuyu(deger):
            return lambda i: self.alan_kutusu("kuyu_genisligi").fill(str(deger + 5 * i))

        def olcu(kaydir):
            def ac_(i):
                self.cizimi_ac("KUYU PLANI")
                o = self.sayfa.get_by_role("button", name=re.compile(r"^Ölçü ")).nth(3 + 7 * i + kaydir)
                o.scroll_into_view_if_needed()
                o.focus()
                self.sayfa.keyboard.press("Enter")

            return ac_

        def olcu_kutusu(i):
            ac(i)
            #  Önceki türün değişikliğiyle çizim yenilenirken açılan kutu "ölçüye yeniden tıklayın" der
            self.iz.sakin()
            self._olcuyu_ac()

        def parca(i):
            #  Kuyu planında bir kabin rayı ( tıklanan noktada en küçük parça )
            self.cizimi_ac("KUYU PLANI")
            #  Her türde başka bir örnek ( aynı parçanın yanıtı önbellekte:  istek gitmez )
            kimlikler = self.sayfa.evaluate(
                "[...new Set([...document.querySelectorAll("
                '\'figure[data-cizim="kuyu_plani"] [data-parca^="kabin_ray-"]\')].map(e => e.dataset.parca))]'
            )
            p = self.sayfa.locator(
                f'figure[data-cizim="kuyu_plani"] [data-parca="{kimlikler[i % len(kimlikler)]}"]'
            ).first
            k = p.bounding_box()
            self.sayfa.mouse.click(k["x"] + k["width"] / 2, k["y"] + k["height"] / 2)

        def uygula(i):
            kutu = self.sayfa.get_by_role("dialog", name=re.compile(r"^Ölçü "))
            olcu_ = self.sayfa.get_by_role("button", name=re.compile(r"^Ölçü KUYU DİBİ")).first
            eski = int(re.search(r"\d+", olcu_.get_attribute("aria-label").replace(".", "")).group())
            kutu.get_by_role("textbox").fill(str(eski + 10 * (i + 1)))
            kutu.get_by_role("button", name="Uygula").click()

        def teslim(paket):
            def ac_(i):
                ac(i)
                self.alan_kutusu("kuyu_genisligi").fill("2200")
                self.iz.sakin()
                self.sayfa.get_by_role("button", name="Teslim").click()
                if paket:
                    self.sayfa.get_by_role("dialog", name="Teslim").get_by_role("checkbox").check()

            return ac_

        def sorunlu(i):
            ac(i)
            self.kuyu_dibi_kotu(f"-1,{40 - i}")
            self.iz.sakin()

        self._arizalari_dene(
            "form şeması", "/api/uygulama/alanlar", ac, lambda i: self.sayfa.reload(), b, get=True
        )
        self._arizalari_dene("hesap", "/api/uygulama/coklu", ac, kuyu(2205), b, duzelt=kuyu(2180))
        self._arizalari_dene("çizim", "/api/uygulama/cizimler", ac, kuyu(2207), b, duzelt=kuyu(2182))
        self._arizalari_dene("ölçü kaynağı", "/api/uygulama/olcu", ac, olcu(0), b, duzelt=olcu(1))
        self._arizalari_dene("ölçü değiştir", "/api/uygulama/olcu_degistir", olcu_kutusu, uygula, b)
        self._arizalari_dene("parça girdileri", "/api/uygulama/parca", ac, parca, b)
        pdf = lambda i: self.sayfa.get_by_role("button", name="Yalnız hesap PDF'i").click()
        self._arizalari_dene("hesap PDF'i", "/api/indir/uygulama-pdf", teslim(False), pdf, b)
        paket = lambda i: self.sayfa.get_by_role("button", name=re.compile("Paketi indir")).click()
        self._arizalari_dene(
            "teslim paketi", "/api/indir/uygulama-dwg", teslim(True), paket, b, duzelt=False, sure=180
        )
        oner = lambda i: self.sayfa.get_by_role("alert").get_by_role("button", name="Düzeltme öner").click()
        self._arizalari_dene("düzeltme öner", "/api/uygulama/care", sorunlu, oner, b, sure=60)
        self.assertEqual(b, [], "\n" + "\n".join(b))

    def test_ariza_matrisi_avan(self):
        self.sayfa.add_init_script(self.ARIZA_BETIGI)
        b = []
        self.sayfa.goto(self.url + "/avan/trafik")
        self.sayfa.evaluate(
            """() => localStorage.setItem('asansor:avan', JSON.stringify({
                trafik: {bina_tipi: 'Konut', bina_yuksekligi: '30', yapi_yuksekligi: '31', N: '10', h: '3',
                         hizli1: '20', hizli2: '2'},
                ekNufus: [],
                trafikAsansorleri: [{P: '8', kapi_genisligi: '800', kapi_tipi: 'Teleskopik Otomatik'}],
                ortak: {mk_yok: 'true', temel_a: '20', temel_b: '15'},
                avanAsansorleri: [{tanim: 'A', Hk: '34', kuyu_genisligi: '1800', kabin_boyu: '1400',
                                   kabin_genisligi: '1100'},
                                  {tanim: 'B', Hk: '34', kuyu_genisligi: '1800', kabin_boyu: '1400',
                                   kabin_genisligi: '1100'}, {}, {}],
                kapak: {project_title: 'Avan deneme'}}))"""
        )

        def adim(yol):
            def h(i):
                if not self.sayfa.url.endswith(yol) or self._sozler():
                    self.sayfa.goto(self.url + yol)
                    self.iz.sakin()
                if yol.endswith("kapak"):
                    main = self.sayfa.get_by_role("main")
                    self._bekle(lambda: main.locator(".animate-spin").count() == 0, "önizleme çizilmedi", 30)

            return h

        def kutu(secici, deger):
            return lambda i: self.sayfa.locator(secici).fill(str(deger + i))

        pdf = lambda i: self.sayfa.get_by_role("button", name="PDF", exact=True).click()
        baslik = lambda i: self.sayfa.get_by_label("Kapak başlığı").fill(f"Avan deneme {i}")
        self._arizalari_dene(
            "seçenekler", "/api/secenekler", adim("/avan/trafik"), lambda i: self.sayfa.reload(), b, get=True
        )
        n = self.sayfa.get_by_label("③ Kat sayısı N")
        self._arizalari_dene(
            "trafik",
            "/api/trafik",
            adim("/avan/trafik"),
            lambda i: n.fill(str(11 + i)),
            b,
            duzelt=lambda i: n.fill(str(21 + i)),
        )
        self._arizalari_dene(
            "avan hesabı",
            "/api/avan",
            adim("/avan/hesaplar"),
            kutu("#a-kuyu_genisligi", 1810),
            b,
            duzelt=kutu("#a-kuyu_genisligi", 1830),
        )
        self._arizalari_dene(
            "avan çizimleri",
            "/api/avan/cizimler",
            adim("/avan/cizimler"),
            kutu("#c-kuyu_derinligi", 1810),
            b,
            duzelt=kutu("#c-kuyu_derinligi", 1830),
        )
        self._arizalari_dene("trafik PDF'i", "/api/indir/trafik-pdf", adim("/avan/trafik"), pdf, b)
        self._arizalari_dene("avan PDF'i", "/api/indir/avan-pdf", adim("/avan/hesaplar"), pdf, b)
        self._arizalari_dene(
            "kapak önizlemesi",
            "/api/indir/kapak-pdf",
            adim("/avan/kapak"),
            baslik,
            b,
            duzelt=lambda i: self.sayfa.get_by_label("Kapak başlığı").fill(f"Avan yeni {i}"),
        )
        self._arizalari_dene("kapak PDF'i", "/api/indir/kapak-pdf", adim("/avan/kapak"), pdf, b)
        paket = lambda i: self.sayfa.get_by_role("button", name="Projeyi indir").click()

        def yenilenmis(i):
            #  Sayfa yenilenince ekranın çizim sonuçları gider:  paket önce sunucuya sorar
            #  ( /api/avan/aranacaklar — 17 Kas );  soru düşerse pencere sebebini söyler
            self.sayfa.goto(self.url + "/avan/trafik")
            self.iz.sakin()

        self._arizalari_dene("paketin araması", "/api/avan/aranacaklar", yenilenmis, paket, b)
        self._arizalari_dene(
            "avan paketi", "/api/indir/proje-dwg", adim("/avan/trafik"), paket, b, duzelt=False, sure=180
        )
        self.assertEqual(b, [], "\n" + "\n".join(b))

    def test_ariza_matrisi_diger(self):
        self.sayfa.add_init_script(self.ARIZA_BETIGI)
        self.sayfa.goto(self.url + "/")
        b = []

        def sayfa(yol):
            def h(i):
                self.sayfa.goto(self.url + yol)

            return h

        yenile = lambda i: self.sayfa.reload()

        def avan_sekmesi(i):
            #  Avanın seçenekleri yalnız Avan sekmesi seçilince istenir
            self.sayfa.reload()
            self.sayfa.get_by_role("radio", name="Avan").click()

        for ad, uc, yol, tetik in (
            ("ofis standardı ( uygulama )", "/api/uygulama/alanlar", "/ofis-standardi", yenile),
            ("ofis standardı ( avan )", "/api/secenekler", "/ofis-standardi", avan_sekmesi),
            ("tablolar", "/api/uygulama/alanlar", "/tablolar", yenile),
        ):
            self._arizalari_dene(ad, uc, sayfa(yol), tetik, b, get=True)
        with tempfile.TemporaryDirectory() as klasor:
            dosya = os.path.join(klasor, "deneme.uygulama")
            with open(dosya, "w", encoding="utf-8") as f:
                json.dump(
                    {"__mod": "uygulama", "__surum": 1, "alanlar": {"m_adet": "1", "__muk_asansorler": [{}]}},
                    f,
                )

            def sec(i):
                with self.sayfa.expect_file_chooser() as secici:
                    self.sayfa.get_by_role("button", name="Dosya seç").click()
                secici.value.set_files(dosya)

            def acilista_dusmus(i):
                #  Açılış şemayı sayfa açılırken alır;  orada düştüyse dosya açılınca yeniden ister
                self.sayfa.reload()
                sec(i)

            self._arizalari_dene(
                "açılışta dosya açma",
                "/api/uygulama/alanlar",
                sayfa("/"),
                acilista_dusmus,
                b,
                duzelt=sec,
                get=True,
            )
        self.assertEqual(b, [], "\n" + "\n".join(b))

    # ------------------------------------------------------------ 10 kaynak sayacı
    #  Aynı işlemler sayfa içinde ( yenilemeden ) tekrar tekrar:  açık işçi, nesne
    #  adresi, aralık, gözlemci, window / document dinleyicisi ve yoldaki istek başa
    #  döner mi?  Tam yenileme her şeyi sıfırlar — gezinme pushState ile.
    SAYAC_BETIGI = """(() => {
        const s = window.__kaynak = { isci: 0, adres: 0, aralik: 0, gozlemci: 0, istek: 0, dinleyici: {} };
        const W = window.Worker;
        window.Worker = class extends W {
            constructor(...a) { super(...a); s.isci++; }
            terminate() { s.isci--; return super.terminate(); }
        };
        const adresler = new Set(), ac = URL.createObjectURL, kapa = URL.revokeObjectURL;
        URL.createObjectURL = (o) => { const u = ac.call(URL, o); adresler.add(u); s.adres = adresler.size; return u; };
        URL.revokeObjectURL = (u) => { adresler.delete(u); s.adres = adresler.size; return kapa.call(URL, u); };
        const araliklar = new Set(), si = window.setInterval, ci = window.clearInterval;
        window.setInterval = (...a) => { const k = si.apply(window, a); araliklar.add(k); s.aralik = araliklar.size; return k; };
        window.clearInterval = (k) => { araliklar.delete(k); s.aralik = araliklar.size; return ci.call(window, k); };
        for (const ad of ['ResizeObserver', 'MutationObserver', 'IntersectionObserver']) {
            const G = window[ad];
            if (!G) continue;
            window[ad] = class extends G {
                observe(...a) { if (!this.__izliyor) { this.__izliyor = true; s.gozlemci++; } return super.observe(...a); }
                disconnect() { if (this.__izliyor) { this.__izliyor = false; s.gozlemci--; } return super.disconnect(); }
            };
        }
        const kimlik = new WeakMap(), kayitli = new Set();
        let n = 0;
        const anahtar = (h, t, f, o) => {
            if (!kimlik.has(f)) kimlik.set(f, ++n);
            return h + '|' + t + '|' + kimlik.get(f) + '|' + (typeof o === 'boolean' ? o : !!(o && o.capture));
        };
        const say = () => {
            const d = {};
            for (const k of kayitli) { const t = k.split('|').slice(0, 2).join(':'); d[t] = (d[t] || 0) + 1; }
            s.dinleyici = d;
        };
        const ekle = EventTarget.prototype.addEventListener, cikar = EventTarget.prototype.removeEventListener;
        EventTarget.prototype.addEventListener = function (t, f, o) {
            if ((this === window || this === document) && f && !(o && o.once)) {
                const k = anahtar(this === window ? 'window' : 'document', t, f, o);
                kayitli.add(k);
                if (o && o.signal) o.signal.addEventListener('abort', () => { kayitli.delete(k); say(); });
                say();
            }
            return ekle.call(this, t, f, o);
        };
        EventTarget.prototype.removeEventListener = function (t, f, o) {
            if ((this === window || this === document) && f) { kayitli.delete(anahtar(this === window ? 'window' : 'document', t, f, o)); say(); }
            return cikar.call(this, t, f, o);
        };
        const F = window.fetch.bind(window);
        window.fetch = (...a) => { s.istek++; return F(...a).finally(() => { s.istek--; }); };
    })()"""

    def _git(self, yol):
        """Sayfa içi gezinme ( yönlendirici popstate'i dinler ):  sayfa yenilenmez."""
        self.sayfa.evaluate(
            "y => { history.pushState({}, '', y); dispatchEvent(new PopStateEvent('popstate')); }", yol
        )
        self.iz.sakin()

    def _kaynak_dongusu(self, proje):
        self._git(proje)
        ekle = self.sayfa.get_by_role("button", name="Asansör ekle")
        ekle.click()
        self.iz.sakin()
        self.sayfa.get_by_role("button", name=re.compile(r"asansörünü kaldır$")).last.click()
        self.sayfa.get_by_role("status").get_by_role("button", name="Geri al").click()
        self.sayfa.get_by_role("button", name=re.compile(r"asansörünü kaldır$")).last.click()
        self.iz.sakin()
        self._olcuyu_ac()
        self.sayfa.keyboard.press("Escape")
        for dugme in ("Teslim", re.compile("Örnek proje")):
            self.sayfa.get_by_role("button", name=dugme).first.click()
            self.sayfa.get_by_role("dialog").first.wait_for()
            self.sayfa.keyboard.press("Escape")
            self.sayfa.get_by_role("dialog").first.wait_for(state="detached")
        self._git(proje + "?gorunum=hesap")
        self._git(proje)
        for yol in ("/avan/trafik", "/avan/hesaplar", "/avan/kapak"):
            self._git(yol)
        main = self.sayfa.get_by_role("main")
        self._bekle(lambda: main.locator(".animate-spin").count() == 0, "önizleme çizilmedi", 30)
        with self.sayfa.expect_download():
            self.sayfa.get_by_role("button", name="PDF", exact=True).click()
        for yol in ("/avan/trafik", "/tablolar", "/ofis-standardi", "/"):
            self._git(yol)
        #  İndirmenin adresi 3 sn sonra bırakılır:  süreyle değil, olunca ( 21 Kas — yavaş makinede
        #  zamanlayıcı geç düşebilir;  hiç bırakılmazsa burada söylenir )
        self._bekle(
            lambda: self.sayfa.evaluate("window.__kaynak.adres") == 0, "indirmenin adresi bırakılmadı", 15
        )
        return self.sayfa.evaluate("JSON.parse(JSON.stringify(window.__kaynak))")

    def test_kaynak_sayaci_tekrarda_buyumez(self):
        self.sayfa.add_init_script(self.SAYAC_BETIGI)
        self.sayfa.goto(self.url + "/avan/trafik")
        self.sayfa.evaluate(
            """() => localStorage.setItem('asansor:avan', JSON.stringify({
                trafik: {bina_tipi: 'Konut'}, ekNufus: [], trafikAsansorleri: [{P: '8'}],
                ortak: {}, avanAsansorleri: [{}, {}, {}, {}], kapak: {project_title: 'Kaynak deneme'}}))"""
        )
        self.ornek_projeyi_ac()
        proje = "/" + self.sayfa.url.split("/", 3)[3]
        sayimlar = [self._kaynak_dongusu(proje) for _ in range(4)]
        duz = [
            {
                **{k: v for k, v in s.items() if k != "dinleyici"},
                **{f"dinleyici {t}": n for t, n in s["dinleyici"].items()},
            }
            for s in sayimlar
        ]
        artan = {
            k: [d.get(k, 0) for d in duz] for k in set().union(*duz) if duz[3].get(k, 0) > duz[1].get(k, 0)
        }
        self.assertEqual(artan, {}, f"tekrarla büyüyen kaynaklar:  {artan}\nsayımlar:  {duz}")
        self.assertEqual((duz[3]["isci"], duz[3]["istek"], duz[3]["adres"]), (0, 0, 0), duz[3])

    # ------------------------------------------------------------ 11 tarayıcı deposu
    #  24 Eki ( genel denetim ):  depo yazılamayınca ( site verisi engelli, depo dolu )
    #  yeni ve örnek proje kaydedilemeyip açılışa "bu tarayıcıda yok" diye geri
    #  atılıyor, dolu depoda değişiklikler sessizce kayboluyordu ( lib/depo ).
    DEPO_UYARISI = "Tarayıcı bu siteye veri kaydetmiyor"

    def test_depo_engelliyken_proje_acilir_ve_uyarir(self):
        self.sayfa.add_init_script(
            """Object.defineProperty(window, 'localStorage', { configurable: true,
                get() { throw new DOMException('Access is denied for this document.', 'SecurityError'); } });"""
        )
        uyari = self.sayfa.get_by_role("alert").filter(has_text=self.DEPO_UYARISI)
        self.sayfa.goto(self.url + "/")
        uyari.wait_for()
        for yol in ("/uygulama/yeni", "/uygulama/ornek"):
            self.sayfa.goto(self.url + yol)
            self.sayfa.wait_for_url(re.compile(r"/uygulama/[0-9a-z]{6,}$"))
            self.iz.sakin()
            uyari.wait_for()
            self.assertNotIn("bu tarayıcıda yok", self.sayfa.evaluate("document.body.innerText"), yol)
        #  Örnek projede çalışılır:  girdi değişince hesap yenilenir
        self.alan_kutusu("kuyu_derinligi").fill("2750")
        istek, _hesap = self.iz.son("/api/uygulama/coklu")
        self.assertEqual(istek["asansorler"][0].get("kuyu_derinligi"), "2750")
        self.sayfa.goto(self.url + "/avan/trafik")
        uyari.wait_for()

    def test_depo_dolunca_degisiklik_sekmede_kalir_ve_uyarir(self):
        self.ornek_projeyi_ac()
        proje = "/" + self.sayfa.url.split("/", 3)[3]
        uyari = self.sayfa.get_by_role("alert").filter(has_text=self.DEPO_UYARISI)
        self.assertEqual(uyari.count(), 0)
        self.sayfa.evaluate(
            """() => {
                const yaz = Storage.prototype.setItem;
                window.__dolu = true;
                Storage.prototype.setItem = function (k, v) {
                    if (window.__dolu && k.startsWith('asansor:')) throw new DOMException('dolu', 'QuotaExceededError');
                    return yaz.call(this, k, v);
                };
            }"""
        )
        self.alan_kutusu("kuyu_derinligi").fill("2750")
        self.iz.sakin()
        uyari.wait_for()
        #  Sayfa içinde açılışa gidip dönünce değişiklik yerinde ( depoda eskisi duruyor )
        self._git("/")
        self._git(proje)
        self.assertEqual(self.alan_kutusu("kuyu_derinligi").input_value(), "2750")
        #  Yer açıldı:  sıradaki kayıt bekleyeni de depoya yazar, uyarı kalkar
        self.sayfa.evaluate("window.__dolu = false")
        self.alan_kutusu("kuyu_genisligi").fill("2210")
        self.iz.sakin()
        uyari.wait_for(state="detached")
        kayit = self.sayfa.evaluate(
            "id => JSON.parse(localStorage.getItem('asansor:proje:' + id))", proje.rsplit("/", 1)[1]
        )
        self.assertEqual(
            (kayit["asansorler"][0].get("kuyu_derinligi"), kayit["asansorler"][0].get("kuyu_genisligi")),
            ("2750", "2210"),
        )

    # ------------------------------------------------------------ 6 adresler
    def test_bilinmeyen_proje_acilisa_doner(self):
        self.sayfa.goto(self.url + "/uygulama/yokboyle1")
        self.sayfa.wait_for_url(self.url + "/")
        self.assertIn("bu tarayıcıda yok", self.sayfa.get_by_role("status").inner_text())

    def test_eski_yeni_adresi_koke_yonlenir(self):
        self.sayfa.goto(self.url + "/yeni/tablolar")
        self.assertEqual(self.sayfa.url, self.url + "/tablolar")
        self.sayfa.get_by_role("heading", name="Tablolar").first.wait_for()


if __name__ == "__main__":
    unittest.main()
