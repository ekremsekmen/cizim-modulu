# -*- coding: utf-8 -*-
"""
TASARIM ŞEMASI — asansörün her girdisinin TEK tanımı

Programın bütün girdileri burada, TASARIM SIRASIYLA bir kez tanımlanır:
düzen → kuyu → kabin ve kapı → raylar → karşı ağırlık → askı → makine →
makine dairesi → tamponlar → regülatör → elektrik.  Her alanın etiketi,
birimi, türü, seçenekleri, varsayılanı, formdaki yeri, doğrulama bayrakları
ve NEREDEN GELDİĞİ ( kaynağı ) burada durur;  başka bir dosyada ikinci kez
yazılmaz.

KAYNAK — bir sayı beş yerden birinden gelir.  İki kaynağı olan sayı hatadır:
hesap bir değeri, çizim başka bir değeri kullanır, pafta kendi içinde çelişir.

    GİRDİ    kullanıcının tasarım kararı
    KURAL    boşsa yerleşim kuralından gelir;  girilirse girilen kullanılır
    KATALOG  ürün ölçüsü ya da imalatçı verisi
    ÇİZİM    yerleşimden ölçülür.  Formda kutusu yoktur — yalnız sarılma
             açısı:  çizim açıyı tek bir sayı olarak bulamıyorsa girilir
    HESAP    hesabın kendi türettiği ( karşı ağırlık kütlesi, kuyu boyu … )

SÖZLEŞME — alanın hangi motorun girdisi olduğu:  MUK mukavemet hesabı
( motor/uygulama/mukavemet ), ELK elektrik hesapları ( motor/uygulama/
girdi ), CIZ çizim ( cizim/kopru ).  Motorlar kendi sözleşmelerini buradan
okur ( tasarim.gorunum.sozlesme ):  sözleşmenin biçimi ve sırası onların
beklediğidir, şema yalnız tanımın tek yerde durmasını sağlar.

FORMDA DEĞİL ( formda=False ):  motor değeri bekler ama kullanıcı girmez —
ya çizimden gelir ( saptırma kasnaklarının çapı, kabin tamponu kaidesi ),
ya çizimin tek çizebildiği değerdir ( iki kabin ve iki ağırlık rayı, kabin
ve askı iki rayın ortasında ), ya da hesabın kendisi türetir.  Arayüzden
gelen istekte böyle bir alan olsa da okunmaz ( eski proje dosyaları ).

YERLEŞİM:  "mrl" ya da "daireli" yazan alan yalnız o makine yerleşiminde
hesaba ve çizime girer;  öbüründe ekranda gizlenir ve okunmaz.

KAT GİRİŞİ ( kip ):  durak kotları doluysa katlar KOTLA girilir — durak adedi,
seyir, kat yükseklikleri, kuyu dibi, son kat ve tabliye kotlardan türer ( rapor
kaynağını "KOT" yazar ) ve kutuları okunmaz.  Boşsa katlar ÖLÇÜYLE girilir,
kot kutuları okunmaz.  Kip yerleşim gibidir:  öbür kipin alanı ekranda gizlenir
( cizim/katlar.kot_kipi ).  KOT kipindeki sayı alanı kot yazımıyla okunur:
metre, işaretli, mm'ye kadar, nokta da virgül de ondalık ( katlar.kot_oku ).
"""

from dataclasses import dataclass, replace

from cizim import girdi
from motor.ortak import ofis
from motor.uygulama import mukavemet_tablolari

GIRDI, KURAL, KATALOG, CIZIM, HESAP = "GİRDİ", "KURAL", "KATALOG", "ÇİZİM", "HESAP"

#  KARŞI AĞIRLIĞIN GENİŞLİĞİ ile RAYLARININ ARASI birbirinden türer:  iki uçta
#  paten payı ( referans proje:  790 çerçevede DBGW 850 ).  Biri girilmişse
#  öbürü ondan gelir;  ikisi de boşsa genişlik referans uygulama projesinin
#  960'ıdır.  Eskiden genişliğin varsayılanı her zaman 960'tı:  ray arası
#  1.700 girilen projede ( 1022 ) çerçeve ile ray arasında her yanda 370 mm
#  kalıyordu — paten bunu köprüleyemez ( kullanıcı kararı 1 Eki ).
AGIRLIK_PATEN_PAYI = 60.0
AGIRLIK_GENISLIGI_YEDEK = 960.0
#  KUYU GRUBUNUN AYIRMA KİRİŞİ:  DIN 1026-1 U profilleri ( NPU — hesabın tablosu;  hafif
#  "30x15" gibi özel profiller değil ).  Yetmeyen ölçüyü kirişin hesabı söyler.
AYIRMA_KIRISLERI = tuple(o for o in mukavemet_tablolari.NPU_OLCULERI if isinstance(o, int))
#  KABİN PATEN ARASI kabin iç yüksekliğinden türer:  şase kabini sarar,
#  yüksekliği kabinle birlikte değişir ( Wittur WCF06:  "yükseklik serbestçe
#  seçilir";  Has Asansör kılavuzu:  toplam kabin yüksekliği + 200 – 400, o
#  şasede patenler kirişin altında ).  Ofisin şasesi LiftDesigner'ınki — 11
#  projenin hepsinde 2.000'lik kabinde alt paten merkezi döşemenin 270 altında,
#  üst paten merkezi iç yüksekliğin 390 üstünde ( tavan 60 + kiriş boşluğu 140 +
#  kiriş 140 + paten yarısı 50 ):  h = iç yükseklik + 660.  Değişken kabin
#  yüksekliğiyle LD örneği yok ( hepsi 2.000 );  araştırma 12 Eki.
KABIN_PATEN_PAYI = 660  # tam sayı:  2.000 + 660 = 2.660 ( eski varsayılanla aynı tip )
#  RAY – KAPI ARASI ( RK ) BOŞSA:  ofisin eski varsayılanı 650 ( 23 Kas'a dek şemanın
#  varsayılanıydı ).  O yerleşimde kabin kapısının kanat cebi ya da operatörü ara kirişe,
#  ağırlık rayına çarpıyor ve kapıyı yana kaydırmak yetmiyorsa köprü çarpmayan en küçük
#  değeri bulur ( cizim/kopru — yerleşim kurtarması );  ikisini de hesap çizimden okur.
RK_VARSAYILAN = 650
KAYNAKLAR = (GIRDI, KURAL, KATALOG, CIZIM, HESAP)
MUK, ELK, CIZ = "mukavemet", "elektrik", "cizim"
#  KAT GİRİŞİNİN İKİ KİPİ ve kipi belirleyen alan ( modülün başındaki açıklama )
KOT, OLCU = "kot", "olcu"
DURAK_KOTLARI = "durak_kotlari"
#  KAT ADLARI VE GİRİŞ KATI ( cikti/devir/KAT_ADLARI_PLANI.md, 2 Kas ):  durakların
#  paftadaki adları ve binanın giriş katı — yalnız yazı ( cizim/katlar.durak_adlari )
DURAK_ADLARI, GIRIS_DURAGI = "durak_adlari", "giris_duragi"

#  TS EN 81-50 m.5.11.2.2.2 — hesaba girecek en küçük acil frenleme yavaşlaması.
ACIL_FRENLEME_ASGARI = 0.5


#  FİZİKSEL TAVAN — gerçekte olamayacak değer girdi olarak alınmaz ( 17 Eki ).
#  10¹² mm'lik kuyu genişliği yazı yerleştiricinin ızgarasında milyarlarca
#  hücre kurdu, belleği bitirdi ( geliştirme bilgisayarı çöktü;  web'de tek
#  istek sunucuyu düşürürdü ).  Her tavan o birimdeki en büyük GERÇEK değerin
#  çok üstündedir:  gerçek hiçbir proje reddedilmez, yalnız imkânsız değer.
#    mm      20 m:  tek bir asansör ölçüsü ( kuyu, kabin, kat yüksekliği, makine
#            dairesi ) — gerçek projelerde en büyüğü 4.700 ( makine dairesi )
#    m       5 km:  seyir en çok 99 × 11 m ≈ 1,1 km ( durak sınırı ve m.5.2.3.1 );
#            4:1 askıda halat boyu seyrin dört katı
#    adet    100:  durak sınırıyla aynı ( durak_adedi )
#    kg      100 t:  en ağır araç asansörü kabini ve makine birkaç ton
#    kg/m    100:  halat 0,1–2, dengeleme zinciri en çok birkaç on kg/m
#    N       1 MN · kN 10.000:  halat kopma yükü birkaç yüz kN
#    mm²     1.000:  kablo kesiti en çok birkaç yüz mm²
#    m/s²    50:  frenleme ivmesi g'nin birkaç katını aşamaz
#    kW      5.000:  en hızlı asansörlerin motoru birkaç yüz kW
#    m/s     50:  dünyanın en hızlı asansörü ~ 21 m/s
#    —       verim ( η ) 1'i aşamaz ( alanın kendi azami'si )
#    °       360:  tam tur;  aralığı olan açı alanı kendi aci'siyle denetlenir
BIRIM_AZAMI = {
    "mm": 20_000,
    "m": 5_000,
    "adet": 100,
    "kg": 100_000,
    "kg/m": 100,
    "N": 1_000_000,
    "kN": 10_000,
    "mm²": 1_000,
    "m/s²": 50,
    "kW": 5_000,
    "m/s": 50,
    "°": 360,
}


def _s(*d):
    return tuple(d)


@dataclass(frozen=True)
class Alan:
    anahtar: str
    etiket: str
    birim: str
    tur: str  # "sayi" · "secim" · "onay" · "metin" · "hesap"
    secenekler: tuple = None
    varsayilan: object = None
    kaynak: str = GIRDI
    sozlesme: str = MUK
    gelismis: bool = False  # grubun altındaki kapalı "Gelişmiş" bölümünde
    formda: bool = True
    proje_geneli: bool = False  # binaya ait:  bütün asansörlerde tek değer
    yerlesim: str = None  # "mrl" · "daireli":  yalnız bu makine yerleşiminde
    kip: str = None  # KOT · OLCU:  yalnız bu kat girişinde ( kotla / ölçüyle ) okunur
    isaretli: bool = False  # negatif olabilir ( ray ekseninden konum )
    tam_sayi: bool = False
    pozitif: bool = False  # sıfır olamaz
    opsiyonel: bool = False  # boş bırakılabilir ( motor türetir ya da atlar )
    bolen: bool = False  # hesapta bölen:  sıfır kabul edilmez
    aci: tuple = None  # ( en az , en çok ) derece
    azami: float = None  # en çok değer;  boşsa birimin fiziksel tavanı ( BIRIM_AZAMI )
    secenek_metni: dict = None  # açılır listede değerin yerine görünen yazı
    secenek_kosulu: dict = None  # { seçenek : ( yerleşim , sebep ) } — yalnız o yerleşimde
    cizimden: str = ""  # boşsa çizimden gelen değerin kuralı ( ⓘ metnine eklenir )
    #  KUYU DÜZENİ:  "ortak" — tek kuyuda kuyunun girdisi, iki asansörde aynı ( KUYU_ORTAK );
    #  "tek" — yalnız tek kuyuda okunur ( öbür düzende ekranda gizli )
    kuyu: str = None
    #  "yan":  yalnız karşı ağırlık yandayken ( Sağ / Sol ) okunur — arkadaki ağırlıkta
    #  formda gizli ( tasarim/gorunum:  agirlik_yeri;  5 Kas yok sayılan girdi taraması )
    agirlik: str = None
    bilgi: str = ""  # formdaki ⓘ metni
    grup: str = ""


def A(anahtar, etiket, birim, tur, secenekler, varsayilan, **k):
    return Alan(anahtar, etiket, birim, tur, secenekler, varsayilan, **k)


#  ( grup , alanlar ) — FORMUN SIRASI BUDUR.  Grupların sırası tasarımın
#  sırasıdır:  mühendis önce asansörün düzenine karar verir ( yük, hız,
#  makine yeri, askı, karşı ağırlığın yeri ), sonra kuyuyu ve kabini
#  ölçülendirir, sonra parçaları seçer.
_GRUPLAR = (
    # ═══ ASANSÖR VE DÜZEN ══════════════════════════════════════════════════
    (
        "Asansör ve düzen",
        (
            #  ASANSÖR ADI.  Bir binada dört asansör olabilir ve hepsi ayrı kuyudadır;
            #  paftaları birbirinden ayırt edilebilmeli.  Boş bırakılırsa "1 nolu
            #  asansör" gibi numarayla anılır.
            A(
                "asansor_adi",
                "Asansör adı  ( paftada görünür )",
                "—",
                "metin",
                None,
                None,
                kaynak=GIRDI,
                sozlesme=MUK,
                opsiyonel=True,
                bilgi="Paftanın başlığında ve sekmede görünen ad. Hesaba girmez.",
            ),
            #  ASANSÖR TİPİ.  TS EN 81-20 m.5.7.2.3.6 kapı eşiğine binen kuvveti
            #  asansörün TİPİNE göre verir:  insan asansöründe Fs = 0,4·gn·Q, yük-insan
            #  asansöründe 0,6·gn·Q.  Beyan yüküne bağlı bir eşik ( Q < 2500 kg →
            #  0,4 ) standartta yoktur — 1600 kg bir yük-insan asansörü 0,4 ile
            #  emniyetsiz hesaplanırdı.  Gelişmiş'te DEĞİL ( 16 Eki, kullanıcı ):  ray
            #  hesabını değiştiren bir tasarım kararıdır, gözden kaçmamalı;  formda
            #  asansörün adının yanında durur.
            A(
                "asansor_tipi",
                "Asansör tipi",
                "—",
                "secim",
                mukavemet_tablolari.ASANSOR_TIPLERI,
                mukavemet_tablolari.ASANSOR_TIPLERI[0],
                kaynak=GIRDI,
                sozlesme=MUK,
                bilgi=(
                    "İnsan mı yük-insan mı. Yükleme sırasında eşiğe gelen kuvveti değiştirir: insan "
                    "asansöründe Fs = 0,4·gn·Q, yük-insanda 0,6·gn·Q ( m.5.7.2.3.6 )."
                ),
            ),
            #  SEÇENEKLER TABLODAN TÜRETİLİR.  Elle yazılan ikinci bir liste, kabin
            #  alanı tablosuyla ayrışabilir ( EN 81-20 Çizelge 6'nın bazı yükleri
            #  listede olmaz, o yüklerde hesap yapılamaz ).  Tek kaynak KABIN_ALANI'dır.
            A(
                "beyan_yuku",
                "Beyan yükü",
                "kg",
                "secim",
                tuple(k[0] for k in mukavemet_tablolari.KABIN_ALANI),
                800,
                kaynak=GIRDI,
                sozlesme=MUK,
                bilgi=(
                    "Q — kabinin taşıyacağı anma yükü. Kullanılabilir kabin alanının üst sınırını ( "
                    "Çizelge 6 ) ve yolcu sayısını belirler."
                ),
            ),
            A(
                "beyan_hizi",
                "Beyan hızı",
                "m/s",
                "secim",
                _s(0.63, 0.8, 1, 1.2, 1.6, 2, 2.5, 3, 4, 5, 6),
                1,
                kaynak=GIRDI,
                sozlesme=MUK,
                bilgi=(
                    "v — kabinin anma hızı. Motor gücüne, tampon strokuna ve regülatörün devreye girme "
                    "hızı bandına doğrudan girer."
                ),
            ),
            A(
                "mk_yok",
                "Makine dairesiz  ( MRL )",
                "—",
                "onay",
                None,
                True,
                kaynak=GIRDI,
                sozlesme=ELK,
                proje_geneli=True,
                bilgi=(
                    "Makine dairesi var mı yok mu. Dairesiz ( MRL ) seçilirse tabliye ve makine "
                    "kaidesi kolonu yoktur: kiriş burkulma kontrolü yapılmaz."
                ),
            ),
            #  GÖSTERİM  n : 1'DİR, 1 : n DEĞİL.  Oran HALAT HIZININ KABİN HIZINA
            #  oranıdır;  paydadaki 1 kabindir, baştaki sayı halat / kasnak tarafına
            #  aittir ( 2:1'de halat iki kat hızlı gider, kuvvet yarıya iner ).
            #  Etiket "( 1 : n )" yazıyordu — sektör gösteriminin tersi.  Avan tarafı
            #  zaten doğruydu ( tablolar.ASKI_ORANLARI = {"1:1": 1, "2:1": 2} ).
            A(
                "aski_orani",
                "Askı oranı  ( n : 1 )",
                "—",
                "secim",
                _s(1, 2),
                2,
                kaynak=GIRDI,
                sozlesme=MUK,
                bolen=True,
                secenek_metni={1: "1:1", 2: "2:1"},
                secenek_kosulu={
                    1: ("daireli", "Makine dairesizde 1:1 askı kullanılmaz — çizim yalnız 2:1 çizer.")
                },
                bilgi=(
                    "Halatın kabine kaç kolla bağlandığı. 1:1'de kasnak kabin hızında döner, 2:1'de halat"
                    " iki kat yol alır — kasnağa gelen kuvvet yarıya iner, halat boyu ve halat kütlesi "
                    "iki katına çıkar."
                ),
            ),
            A(
                "aski_duzeni",
                "Askı kasnaklarının yeri  ( 2:1 )",
                "—",
                "secim",
                ("Kabin altı", "Kabin üstü"),
                "Kabin altı",
                kaynak=GIRDI,
                sozlesme=CIZ,
                bilgi=(
                    "2:1 askıda kabin kasnaklarının kabinin altında mı üstünde mi olduğu. 1:1 askıda "
                    "halatlar kabine doğrudan bağlanır, bu seçim kullanılmaz."
                ),
            ),
            #  KARŞI AĞIRLIĞIN YERİ HER PROJEDE SEÇİLİR — Gelişmiş'te değildir.
            #  Yerleşimin en temel kararıdır ve hesabı da etkiler:  ağırlık YANDA
            #  ( Sağ / Sol ) olduğunda rayları kabin raylarına göre 90° dönük monte
            #  edilir, bu yüzden binanın δstr-x sehimi ağırlık rayının Y eksenine,
            #  δstr-y ise X eksenine gelir ( bkz. mukavemet._agirlik_raylari ).
            #  Arkada ise eksenler paraleldir.  Eskiden bu alan "Kabin ve kapı"
            #  grubundaydı ve Gelişmiş'teydi:  ağırlık bölümünün girdisi olduğu
            #  hâlde revizyonda o bölümün grupları arasında görünmüyordu.
            A(
                "agirlik_yeri",
                "Karşı ağırlık yeri",
                "—",
                "secim",
                _s("Sağ", "Sol", "Arka"),
                "Sağ",
                kaynak=GIRDI,
                sozlesme=MUK,
                bilgi=(
                    "Karşı ağırlığın kuyudaki yeri. Yanda ( sağ / sol ) ise rayları kabin raylarına göre "
                    "90° dönük monte edilir ve binanın iki sehim ekseni ağırlık rayında yer değiştirir."
                ),
            ),
        ),
    ),
    # ═══ KUYU VE KATLAR ════════════════════════════════════════════════════
    (
        "Kuyu ve katlar",
        (
            #  KUYU DÜZENİ ( 1 Kas, kullanıcı kararı — cikti/devir/ORTAK_KUYU_PLANI.md § 8 ):
            #  iki asansörlü projede iki asansör tek kuyuda yan yana olabilir.  Kuyunun
            #  girdileri ( KUYU_ORTAK ) o zaman bir kez girilir — iki asansörde aynıdır
            #  ( ön yüz ikisine birden yazar, kapı da eşitler:  uclar/uygulama_istegi );
            #  kuyunun çizimleri birlikte çizilir ( cizim/grup.py ).  Aralarında duvar yok:
            #  ortaya bakan raylar her konsol seviyesindeki çelik AYIRMA KİRİŞİNE bağlanır
            #  ( LiftDesigner "Separator Beam", KONE "trimmer beams";  Türkiye'de U profil,
            #  gövdesi yatay — S. Tavaslıoğlu, Asansör Montajı s.9 ).
            A(
                "kuyu_duzeni",
                "Kuyu düzeni",
                "—",
                "secim",
                _s("Ayrı", "Tek kuyu"),
                "Ayrı",
                kaynak=GIRDI,
                sozlesme=CIZ,
                proje_geneli=True,
                secenek_metni={"Ayrı": "Her asansör kendi kuyusunda", "Tek kuyu": "İki asansör tek kuyuda"},
                bilgi=(
                    "İki asansörlü projede:  her asansör kendi kuyusunda ya da ikisi tek kuyuda yan yana.  "
                    "Tek kuyuda kuyunun değerleri ( derinlik, duvarlar, katlar, kuyu dibi, son kat ) iki "
                    "asansörde aynıdır;  araya ayırma kirişi gelir, kuyu birlikte çizilir."
                ),
            ),
            #  Numara konum değildir:  12744-3'te soldaki asansör 2 numara
            A(
                "soldaki_asansor",
                "Soldaki asansör",
                "—",
                "secim",
                _s(1, 2),
                1,
                kaynak=GIRDI,
                sozlesme=CIZ,
                proje_geneli=True,
                kuyu="tek",
                secenek_metni={1: "Asansör 1", 2: "Asansör 2"},
                bilgi="Tek kuyuda, durakta kapılara bakarken solda duran asansör;  öbürü sağdadır.",
            ),
            #  Profili DIN 1026-1 U ( NPU — hesabın tablosu, mukavemet_tablolari ).  Varsayılanı
            #  yok:  ölçüyü hiçbir kaynak vermiyor, seçilmeden kiriş çizilmez ( kullanıcı kararı ).
            #  Ara kirişin yüksekliği kadardır ( konsollar iki flanşa dayanır );  adı "ayırma":
            #  yandaki ağırlığın "ara kiriş"iyle karışmasın.
            A(
                "ayirma_kirisi",
                "Ayırma kirişi  ( NPU )",
                "—",
                "secim",
                AYIRMA_KIRISLERI,
                None,
                kaynak=GIRDI,
                sozlesme=CIZ,
                proje_geneli=True,
                kuyu="tek",
                secenek_metni={o: f"NPU {o}" for o in AYIRMA_KIRISLERI},
                bilgi=(
                    "Tek kuyuda iki asansörün arasındaki çelik kiriş:  U profil ( DIN 1026-1 ), gövdesi "
                    "yatay, raylar flanşlarına bağlanır;  her konsol seviyesinde ön duvardan arka duvara.  "
                    "Ara kirişin yüksekliği kadardır.  Seçilmeden ara ve kiriş çizilmez."
                ),
            ),
            A(
                "kuyu_genisligi",
                "Kuyu genişliği  ( KG )",
                "mm",
                "sayi",
                None,
                2400,
                kaynak=GIRDI,
                sozlesme=ELK,
                bilgi=(
                    "KG — kuyunun plandaki genişliği ( tek kuyuda asansörün bölmesi:  dış duvardan ayırma "
                    "kirişine ). Yalnız kuyu aydınlatmasının bölge indeksine girer; mukavemet hesabına girmez."
                ),
            ),
            A(
                "kuyu_derinligi",
                "Kuyu derinliği  ( KD )",
                "mm",
                "sayi",
                None,
                1800,
                kaynak=GIRDI,
                sozlesme=CIZ,
                bilgi=(
                    "Kuyunun plandaki iç derinliği:  kapı duvarının iç yüzünden arka duvarın iç yüzüne.  "
                    "Kuyu genişliği ile birlikte kuyu planını kurar."
                ),
            ),
            A(
                "durak_adedi",
                "Durak adedi",
                "adet",
                "sayi",
                None,
                8,
                kaynak=GIRDI,
                sozlesme=CIZ,
                #  DURAK SINIRI:  kesitlerin çizimi durakla hızla büyür ( 100 durak
                #  0,5 sn, 150 1,75 sn, 300 9 sn, 1.000 dakikalar — 17 Eki );  web'de
                #  tek istek bir işçiyi kilitlerdi.  100, Türkiye'nin en yüksek
                #  binalarını bodrumlarıyla kapsar.  Seyir ayrıca sınırlanmaz:
                #  duraklar arası 11 m kuralı ( m.5.2.3.1 ) onu durakla bağlar.
                azami=100,
                tam_sayi=True,
                kip=OLCU,
                bilgi=(
                    "Kat kapısı sayısı ( en çok 100 ). Kat yükseklikleri boşsa duraklar "
                    "seyir / ( durak − 1 ) aralığıyla dizilir."
                ),
            ),
            A(
                "seyir_mesafesi",
                "Seyir mesafesi",
                "m",
                "sayi",
                None,
                21,
                kaynak=GIRDI,
                sozlesme=MUK,
                kip=OLCU,
                bilgi=(
                    "En alt durak eşiği ile en üst durak eşiği arasındaki düşey mesafe. Kuyu boyu "
                    "değildir — dengesiz halat kütlesi bundan hesaplanır."
                ),
            ),
            A(
                "kat_yukseklikleri",
                "Kat yükseklikleri  ( isteğe bağlı )",
                "mm",
                "metin",
                None,
                None,
                kaynak=GIRDI,
                sozlesme=CIZ,
                opsiyonel=True,
                kip=OLCU,
                bilgi=(
                    "En alt duraktan başlayarak ardışık durak aralıklarını noktalı virgülle ayırın "
                    "( örnek: 3400; 3000; 3200 ). Durak adedinden bir eksik sayı girin; "
                    "toplamı seyir mesafesine eşit olmalı. Boşsa katlar eşit dağıtılır."
                ),
            ),
            #  SON KAT YÜKSEKLİĞİ:  en üst durak döşemesinden kuyu tavanına.
            #  4.200 ( kullanıcı kararı, 29 Eyl 2026 ):  sığınma açıklıkları kuyunun
            #  çiziminden ölçülünce 3.750'de 3.300'lük şasenin üst pateni kuyu tavanına
            #  giriyordu — varsayılan asansör açılışta uygun olsun.
            A(
                "son_kat_yuksekligi",
                "Son kat yüksekliği",
                "mm",
                "sayi",
                None,
                4200,
                kaynak=GIRDI,
                sozlesme=MUK,
                pozitif=True,
                kip=OLCU,
                bilgi=(
                    "En üst durak eşiğinden kuyu tavanına ( tabliye altına ) kadar olan düşey mesafe. "
                    "Kuyu üst boşluğu ve ray boyu buradan çıkar."
                ),
            ),
            A(
                "kuyu_dibi",
                "Kuyu dibi yüksekliği  ( KY )",
                "mm",
                "sayi",
                None,
                1600,
                kaynak=GIRDI,
                sozlesme=MUK,
                kip=OLCU,
                bilgi=(
                    "KY — en alt durak eşiğinden kuyu tabanına inen DÜŞEY mesafe ( kuyu dibi derinliği )."
                    " Plandaki derinlik değildir. Kuyu dibi sığınma hacmini ve ray boyunu belirler."
                ),
            ),
            #  KOTLA GİRİŞ ( KOTLAR.md, 26 Eki ):  mimari pafta konum ( kot ) verir,
            #  mühendislik büyüklükleri iki konumun farkıdır.  Kotlar girilince durak
            #  adedi, seyir, kat yükseklikleri, KY ve son kat bunlardan türer
            #  ( cizim/katlar.py ) — hesap da çizim de türeyen sayıyı okur.  Sözleşmesi
            #  CIZ:  mukavemetin girdisi türeyen sayılardır;  kot hesabın çıktısına
            #  ( girdi listesi ) boş değerle girmesin.
            A(
                DURAK_KOTLARI,
                "Durak kotları  ( kotla giriş )",
                "m",
                "metin",
                None,
                None,
                kaynak=GIRDI,
                sozlesme=CIZ,
                opsiyonel=True,
                bilgi=(
                    "Durakların mimari kotları, en alt duraktan başlayarak noktalı virgülle "
                    "( örnek: −7,00; −3,50; ±0,00; +3,20 ). Bitmiş döşeme kotlarıdır. Girilince durak "
                    "adedi, seyir, kat yükseklikleri, kuyu dibi, son kat ve tabliye kotlardan türer; "
                    "boşsa bunlar ölçü olarak girilir."
                ),
            ),
            #  KAT ADLARI ( KAT_ADLARI_PLANI 2 Kas ):  LiftDesigner ve ofisin LD paftaları
            #  gibi giriş katı 0, altı −1, −2, üstü 1, 2 …;  elle yazılan ad onun yerine
            #  geçer.  Yalnız yazı:  hesaba ve geometriye girmez ( sözleşmesi CIZ ).
            A(
                DURAK_ADLARI,
                "Durak adları",
                "—",
                "metin",
                None,
                None,
                kaynak=GIRDI,
                sozlesme=CIZ,
                opsiyonel=True,
                bilgi=(
                    "Durakların paftadaki adları, en alt duraktan başlayarak noktalı virgülle "
                    "( örnek: -1; ZEMİN; 1; 2 ). Boş bırakılan ad giriş katından sayılır: giriş katı 0, "
                    "altındakiler -1, -2 …, üstündekiler 1, 2 … Ad en çok 12 karakterdir."
                ),
            ),
            A(
                GIRIS_DURAGI,
                "Giriş katı  ( kaçıncı durak )",
                "adet",
                "sayi",
                None,
                None,
                kaynak=GIRDI,
                sozlesme=CIZ,
                opsiyonel=True,
                tam_sayi=True,
                pozitif=True,
                bilgi=(
                    "Binanın giriş katı olan durağın sırası ( en alt durak 1 ). Boşsa kotu ±0,00'a en "
                    "yakın durak. Durak adları bu kattan sayılır; giriş görünüşü ve kapı kesiti bu katın "
                    "kapısını gösterir."
                ),
            ),
            A(
                "kuyu_dibi_kotu",
                "Kuyu dibi kotu",
                "m",
                "sayi",
                None,
                None,
                kaynak=GIRDI,
                sozlesme=CIZ,
                isaretli=True,
                opsiyonel=True,
                kip=KOT,
                bilgi=(
                    "Kuyu tabanının ( bitmiş taban ) kotu. Kuyu dibi yüksekliği ( KY ) en alt durağın "
                    "kotu ile bu kotun farkıdır. Yalnız kotla girişte sorulur."
                ),
            ),
            #  KUYU TAVANI DÖŞEMENİN ALTIDIR ( karar 2 ):  standardın kuyu tavanı ( EN 81-20
            #  3.17 ) ve bugünkü son kat oraya ölçülür.  Mimari plandaki kot döşemenin
            #  ÜSTÜDÜR;  altı yerine üstü yazılırsa kuyu üst boşluğu döşeme kalınlığı kadar
            #  büyük çıkar — güvensiz yönde.  Kiriş vb. için döşemenin altından ayrıca ofis
            #  sabiti tavan_payi kadar ( çizimde tavan_kirisi ) düşülür:  açıklama kirişin
            #  altını istemez ( 8 Ara'ya dek isterdi — ona uyan girişte pay iki kez düşülürdü ).
            A(
                "kuyu_tavani_kotu",
                "Kuyu tavanı kotu  ( döşemenin altı )",
                "m",
                "sayi",
                None,
                None,
                kaynak=GIRDI,
                sozlesme=CIZ,
                isaretli=True,
                opsiyonel=True,
                kip=KOT,
                bilgi=(
                    "Kuyu tavanının kotu: tavan döşemesinin ALTI. Kiriş vb. için program ayrıca "
                    '"Kuyu tavanı payı" kadar ( Sabitler, varsayılan 150 mm ) yer ayırır. '
                    "Mimari planda yazan döşemenin üstüdür: altı = üstü − döşeme kalınlığı. "
                    "Son kat yüksekliği bu kot ile en üst durağın kotunun farkıdır. "
                    "Yalnız kotla girişte sorulur."
                ),
            ),
            #  SIĞINMA HACMİ TİPİ  ( TS EN 81-20 m.5.2.5.7.1 · m.5.2.5.8.1 ).
            #  Standart üç duruştan BİRİNİ ister;  program bunu bilmiyor, ÇÖMELME
            #  tipini koda çivilemişti ve yatarak tipiyle uygun olan tesislere
            #  "UYGUN DEĞİL" diyordu.  Beyan edilen tip paftaya yazılır.
            A(
                "siginma_tipi_ust",
                "Kabin üstü sığınma hacmi tipi",
                "—",
                "secim",
                mukavemet_tablolari.SIGINMA_TIPLERI_UST,
                "Çömelme",
                kaynak=GIRDI,
                sozlesme=MUK,
                bilgi=(
                    "Bakım yapan kişinin kabin üstünde hangi duruşta korunacağı. Dik duruş daha büyük bir"
                    " kuyu üst boşluğu ister ( m.5.2.5.7 )."
                ),
            ),
            A(
                "siginma_tipi_dip",
                "Kuyu dibi sığınma hacmi tipi",
                "—",
                "secim",
                mukavemet_tablolari.SIGINMA_TIPLERI_DIP,
                "Çömelme",
                kaynak=GIRDI,
                sozlesme=MUK,
                bilgi=(
                    "Kuyu dibinde hangi duruşta korunulacağı. Yatarak, çömelme ve dik duruş için standart"
                    " farklı hacimler verir ( m.5.2.5.8 )."
                ),
            ),
            A(
                "kuyu_duvar_kalinligi",
                "Kuyu duvarı kalınlığı",
                "mm",
                "sayi",
                None,
                150,
                kaynak=GIRDI,
                sozlesme=CIZ,
                gelismis=True,
                bilgi=(
                    "Kuyunun duvarları ve tavan döşemesi ( kalınlığı ayrıca girilmeyenler ) ile kuyu "
                    "dibinin döşemesi bu kalınlıkta çizilir ( referans proje:  150 )."
                ),
            ),
            #  DUVARLAR AYRI AYRI ( kullanıcı isteği 2 Eki ):  LiftDesigner projelerinde
            #  kalınlıklar farklı ( 800 KG:  ön · arka 200, yanlar 250;  4815-6:  arka
            #  250, öbürleri 200 ).  Boş bırakılan duvar ortak kalınlığı alır;  planda
            #  duvarın ölçüsüne tıklanınca yalnız o duvar değişir.
            A(
                "kuyu_duvar_on",
                "Ön duvar kalınlığı  ( kapının duvarı — boşsa kuyu duvarı kalınlığı )",
                "mm",
                "sayi",
                None,
                None,
                kaynak=KURAL,
                sozlesme=CIZ,
                gelismis=True,
                bilgi='Kat kapılarının olduğu duvar.  Boşsa "Kuyu duvarı kalınlığı".',
            ),
            A(
                "kuyu_duvar_arka",
                "Arka duvar kalınlığı  ( boşsa kuyu duvarı kalınlığı )",
                "mm",
                "sayi",
                None,
                None,
                kaynak=KURAL,
                sozlesme=CIZ,
                gelismis=True,
                bilgi='Kapının karşısındaki duvar.  Boşsa "Kuyu duvarı kalınlığı".',
            ),
            A(
                "kuyu_duvar_sol",
                "Sol duvar kalınlığı  ( boşsa kuyu duvarı kalınlığı )",
                "mm",
                "sayi",
                None,
                None,
                kaynak=KURAL,
                sozlesme=CIZ,
                gelismis=True,
                bilgi='Durakta kapıya bakarken soldaki duvar.  Boşsa "Kuyu duvarı kalınlığı".',
            ),
            A(
                "kuyu_duvar_sag",
                "Sağ duvar kalınlığı  ( boşsa kuyu duvarı kalınlığı )",
                "mm",
                "sayi",
                None,
                None,
                kaynak=KURAL,
                sozlesme=CIZ,
                gelismis=True,
                bilgi='Durakta kapıya bakarken sağdaki duvar.  Boşsa "Kuyu duvarı kalınlığı".',
            ),
            #  TAVAN DÖŞEMESİ AYRI ( karar 3 ):  63444-2'de duvar 250, kuyunun üstündeki
            #  tabliye 100.  Kuyu tavanının kotu döşemenin altıdır;  tabliyenin üstü
            #  ( makinenin oturduğu yer ) bu kalınlık kadar yukarıdadır.
            A(
                "tavan_dosemesi",
                "Tavan döşemesi kalınlığı  ( boşsa kuyu duvarı kalınlığı )",
                "mm",
                "sayi",
                None,
                None,
                kaynak=KURAL,
                sozlesme=CIZ,
                gelismis=True,
                bilgi=(
                    "Kuyunun tavanındaki döşeme ( makine dairelide makinenin oturduğu tabliye ). "
                    'Boşsa "Kuyu duvarı kalınlığı".'
                ),
            ),
            A(
                "kuyu_boyu",
                "Kuyu boyu",
                "mm",
                "hesap",
                None,
                None,
                kaynak=HESAP,
                sozlesme=MUK,
                formda=False,
                bilgi="",
            ),
        ),
    ),
    # ═══ KABIN VE KAPI ═════════════════════════════════════════════════════
    (
        "Kabin ve kapı",
        (
            A(
                "kabin_genisligi",
                "Kabin genişliği",
                "mm",
                "sayi",
                None,
                1450,
                kaynak=GIRDI,
                sozlesme=MUK,
                pozitif=True,
                bilgi=(
                    "Kabinin duvardan duvara İÇ genişliği ( rayları birleştiren doğrultu, y ekseni ). "
                    "Kaplama hariç ölçülür."
                ),
            ),
            A(
                "kabin_derinligi",
                "Kabin derinliği",
                "mm",
                "sayi",
                None,
                1350,
                kaynak=GIRDI,
                sozlesme=MUK,
                pozitif=True,
                bilgi="Kabinin kapıdan arka duvara İÇ derinliği ( x ekseni ). Kaplama hariç ölçülür.",
            ),
            A(
                "kat_kapisi_tipi",
                "Kat kapısı tipi",
                "—",
                "secim",
                mukavemet_tablolari.KAPI_TIPLERI,
                "Teleskopik Sol",
                kaynak=GIRDI,
                sozlesme=MUK,
                bilgi=(
                    "Açılış düzeni ve kanat sayısı ( Teleskopik Sol / Sağ ve Otomatik Merkezi 2 "
                    "kanatlı ). Kanatlar, açılan kanatların durduğu cep ( bir kanat eni + 30 ) ve "
                    "eşik ( 3 kanatlıda 135 ) buradan çizilir;  cep sığmazsa çizim sığan tipi söyler. "
                    "Büyük kapılar 3 ya da 4 kanatlıdır."
                ),
            ),
            A(
                "kapi_genisligi",
                "Kat kapısı genişliği",
                "mm",
                "secim",
                _s(700, 800, 900, 1000, 1100, 1200, 1300, 1400),
                900,
                kaynak=GIRDI,
                sozlesme=MUK,
                bilgi="Kapının net geçiş genişliği ( kasa iç ölçüsü ).",
            ),
            A(
                "kabin_yana_kaciklik",
                "Kabinin kuyu ortasından sağa kaçıklığı  ( sola − )",
                "mm",
                "sayi",
                None,
                0,
                kaynak=GIRDI,
                sozlesme=CIZ,
                isaretli=True,  # konum kayması:  iki yöne de ( köprü öyle okur )
                #  Boşsa yerleşim kurtarması ( cizim/kopru — 23 Kas )
                cizimden=(
                    "Boşsa 0;  ağırlık ara kirişe ya da kabine çarpıyor, kanat cebi sığmıyorsa "
                    "çakışmayan en yakın değer — çizimden."
                ),
                bilgi=(
                    "Kapıya bakana göre kabin ekseninin kuyu genişliğinin ortasından uzaklığı. Karşı "
                    "ağırlık yandaysa kabin çoğunlukla öbür yana kaçar.  Kabin rayları ve kat kapısı "
                    "kabinle birlikte kayar."
                ),
            ),
            #  2.000:  ofisin kabini ( altı LiftDesigner projesinin hepsinde CH 2.000 —
            #  kullanıcı kararı 30 Eyl, 5. adım;  eskiden 2.200 ).
            A(
                "kabin_ic_yuksekligi",
                "Kabin iç yüksekliği",
                "mm",
                "sayi",
                None,
                2000,
                kaynak=GIRDI,
                sozlesme=CIZ,
                gelismis=True,
                bilgi="TS EN 81-20 m.5.4.1 en az 2.000 mm.  Düşey kesitlerde kabin bu yükseklikte çizilir.",
            ),
            A(
                "kapi_yuksekligi",
                "Kat kapısı yüksekliği",
                "mm",
                "sayi",
                None,
                2000,
                kaynak=GIRDI,
                sozlesme=CIZ,
                gelismis=True,
                bilgi="Kapının net geçiş yüksekliği;  TS EN 81-20 m.5.3.1.1 en az 2.000 mm.",
            ),
            A(
                "kapi_montaji",
                "Kat kapısının montajı",
                "—",
                "secim",
                tuple(girdi.KAPI_MONTAJLARI),
                "Kuyu içine",
                kaynak=GIRDI,
                sozlesme=CIZ,
                gelismis=True,
                bilgi=(
                    "Duvar boşluğuna:  kasa duvarın boşluğunda, eşik kuyuya taşar.  Kuyu içine:  kapı "
                    "ünitesi duvarın iç yüzüne monte ( referans proje ).  Kapı hattının ve kabinin "
                    "kuyudaki yeri buna göre değişir."
                ),
            ),
            #  m.5.2.5.3.1 c ( 29 Eki ):  kuyu – kabin eşiği arasının 0,15 m sınırı mekanik
            #  kilitli kabin kapısında kalkar;  seçenek yokken kapı duvar boşluğundaki büyük
            #  kabinler ( 2000 kg, 165 mm ) çare söylenmeden reddediliyordu.
            A(
                "kabin_kapisi_kilidi",
                "Kabin kapısı kilidi",
                "—",
                "secim",
                tuple(girdi.KABIN_KAPISI_KILITLERI),
                girdi.KABIN_KAPISI_KILITLERI[0],
                kaynak=GIRDI,
                sozlesme=CIZ,
                gelismis=True,
                bilgi=(
                    "Mekanik kilitli kabin kapısı yalnız kat kapısının kilit açma bölgesinde açılır "
                    "( TS EN 81-20 m.5.3.9.2 );  kilidi bir elektrik güvenlik tertibatı denetler "
                    "( m.5.11.2 ).  O zaman kuyunun iç yüzü ile kabin eşiği arasının 0,15 m sınırı "
                    "kalkar ( m.5.2.5.3.1 c )."
                ),
            ),
            A(
                "esik_arasi",
                "Kabin eşiği – kat eşiği arası",
                "mm",
                "sayi",
                None,
                30,
                kaynak=GIRDI,
                sozlesme=CIZ,
                gelismis=True,
                bilgi=(
                    "TS EN 81-20 m.5.3.4.1:  en çok 35 mm ( referans proje:  30 ).  Kabinin ön yüzü kapı "
                    "hattından bu açıklık + kabin eşiği derinliği kadar geridedir."
                ),
            ),
            A(
                "kapi_kaciklik",
                "Kat kapısının kabin ekseninden sağa kaçıklığı",
                "mm",
                "sayi",
                None,
                0,
                kaynak=GIRDI,
                sozlesme=CIZ,
                isaretli=True,  # konum kayması:  iki yöne de ( köprü öyle okur )
                gelismis=True,
                #  Boşsa yerleşim kurtarması ( cizim/kopru — 23 Kas )
                cizimden=(
                    "Boşsa 0 ( kapı kabinin ortasında );  kanat cebi ya da kapı operatörü duvara, "
                    "konsola, ara kirişe çarpıyorsa çarpmayan en yakın değer — çizimden."
                ),
                bilgi="Kapı boşluğunun ekseni kabinin ekseninde değilse ( sola − ).",
            ),
            #  BOŞ BIRAKILIRSA OFİS TABLOSUNDAN DOLAR  ( motor/ortak/ofis.py ).
            #  Standartlarda böyle bir çizelge yoktur — TS EN 81-20 / 81-50 kabin
            #  kütlesini ( P ) hep GİRDİ olarak tanımlar;  tablo ofisin kendi
            #  imalatçı deneyimidir ve avan tarafında da aynı yerden okunur.
            #  VARSAYILANI YOK ( 1 Ara — bug denetimi B1–B3 ):  boş da gönderilmeyen de ofis
            #  tablosundan dolar ( uygulama_istegi.asansor_girdileri ).  Hesabın örnek projesi
            #  700'ü kendisi taşır ( mukavemet_girdi.ORNEK_KABIN_AGIRLIGI ).
            A(
                "kabin_agirligi",
                "Kabin ağırlığı",
                "kg",
                "sayi",
                None,
                None,
                kaynak=GIRDI,
                sozlesme=MUK,
                gelismis=True,
                opsiyonel=True,
                bolen=True,
                bilgi=(
                    "P — kabinin BOŞ ağırlığı ( iskelet, döşeme, duvarlar, kapı ). Gezici kablo ve denge "
                    "zinciri buna dâhil değildir; onları program ayrıca ekler."
                ),
            ),
            A(
                "uzun_pervaz",
                "Uzun pervaz",
                "mm",
                "sayi",
                None,
                90,
                kaynak=GIRDI,
                sozlesme=MUK,
                gelismis=True,
                bilgi=(
                    "Kapı kasası dikmeleri arasındaki GİRİNTİNİN derinliği. 100 mm'ye kadar kabin alanına"
                    " hiç katılmaz, 100 mm'yi aşarsa girintinin tamamı alana eklenir ( m.5.4.2.1.3 )."
                ),
            ),
            #  BOŞ KABİNİN AĞIRLIK MERKEZİ ( P )  —  Ek C.1.2'nin xp · yp'si.
            #  Boş bırakılırsa TÜRETİLİR:  gövde kabin merkezinde, kapı ( ofis
            #  standardındaki ağırlığıyla ) kapı tarafında, gezici kablo ve denge
            #  zinciri kabin merkezinde kabul edilir ve yp = yc olur ( bkz.
            #  mukavemet._kabin_raylari ).  İmalatçı ağırlık merkezini veriyorsa buraya
            #  girilir;  ray ekseninden ölçülür ve P'nin TAMAMINA uygulanır ( kapı,
            #  gezici kablo, zincir dahil — m.5.7.2.3.2 ).  Referans proje bu iki değeri
            #  doğrudan sorar ( Xp · Yp );  türetme onları temsil edemiyordu — örnek
            #  projesinde xp = +250 mm iken kabin merkezi −140 mm'dedir.
            A(
                "kabin_agirlik_merkezi_x",
                "Boş kabinin ağırlık merkezi x  ( xp — boşsa türetilir )",
                "mm",
                "sayi",
                None,
                None,
                kaynak=KATALOG,
                sozlesme=MUK,
                gelismis=True,
                isaretli=True,
                opsiyonel=True,
                bilgi=(
                    "xp — BOŞ KABİN KÜTLESİNİN ağırlık merkezi, ray ekseninden ölçülür ( kabin "
                    "merkezinden değil ). Boş bırakılırsa gövde + kapı dağılımından türetilir; imalatçı "
                    "değer veriyorsa onu girin."
                ),
            ),
            A(
                "kabin_agirlik_merkezi_y",
                "Boş kabinin ağırlık merkezi y  ( yp — boşsa türetilir )",
                "mm",
                "sayi",
                None,
                None,
                kaynak=KATALOG,
                sozlesme=MUK,
                gelismis=True,
                isaretli=True,
                opsiyonel=True,
                bilgi=(
                    "yp — boş kabin kütlesinin ağırlık merkezi, rayları birleştiren doğrultuda ve ray "
                    "ekseninden. Boşsa kabin merkezinin kaçıklığına ( yc ) eşit alınır."
                ),
            ),
            #  Kabin kapısı ağırlığı burada SORULMAZ — ofis standardıdır
            #  ( motor/uygulama/uygulama_sabitleri.py · kabin_kapisi_agirligi ).
            A(
                "kapi_mekanizma_payi",
                "Kapı mekanizma ağ. mrk. payı",
                "mm",
                "sayi",
                None,
                50,
                kaynak=KATALOG,
                sozlesme=MUK,
                gelismis=True,
                bilgi=(
                    "Kapı ve mekanizmasının ağırlık merkezinin, kabin ön yüzünden ne kadar ileride "
                    "olduğu. Boş kabinin ağırlık merkezi türetilirken kullanılır."
                ),
            ),
            A(
                "kabin_kaciklik",
                "Kabin merkezinin y ekseninde kaçıklığı",
                "mm",
                "sayi",
                None,
                0,
                kaynak=CIZIM,
                sozlesme=MUK,
                formda=False,
                isaretli=True,
                bilgi=(
                    "yc — KABİN GÖVDESİNİN merkezi, iki rayı birleştiren doğrultuda ray ekseninden ne "
                    "kadar kaçık. Kabin rayların tam ortasındaysa 0 girin. Bu, ağırlığın NEREDE "
                    "DURDUĞUDUR."
                ),
            ),
            #  YERLEŞİMİN ÖLÇÜLERİ ( cizim/olculer.py ):  hesap bunları eskiden kendi
            #  formülüyle tahmin ediyordu;  program çizimin kurduğu yerleşimden alır.
            #  Boşsa ( motor doğrudan çağrılınca ) hesabın eski yaklaşığı kullanılır.
            A(
                "kabin_merkezi_x",
                "Kabin merkezinin ray eksenine uzaklığı  ( xc )",
                "mm",
                "sayi",
                None,
                None,
                kaynak=CIZIM,
                sozlesme=MUK,
                formda=False,
                isaretli=True,
                opsiyonel=True,
                bilgi=(
                    "xc — kabinin iç tabanının ortası ile kabin ray ekseni arası ( arkaya + ). Çizim "
                    "kabini eşik arası, kabin eşiği ve ray – kapı arasıyla yerleştirir;  hesap eskiden "
                    "derinlik / 2 + 130 − RK diye tahmin ediyordu."
                ),
            ),
            A(
                "esik_x",
                "Kabin eşiği ortasının ray eksenine uzaklığı  ( xi )",
                "mm",
                "sayi",
                None,
                None,
                kaynak=CIZIM,
                sozlesme=MUK,
                formda=False,
                isaretli=True,
                opsiyonel=True,
                bilgi=(
                    "xi — yükleme sırasında eşik kuvvetinin noktası:  kabin girişinin eşiğinin ortası "
                    "( m.5.7.2.3.6 ). Hesap eskiden kat eşiğinin kenarını ( −RK ) alıyordu."
                ),
            ),
        ),
    ),
    # ═══ RAYLAR VE PATENLER ════════════════════════════════════════════════
    (
        "Raylar ve patenler",
        (
            #  KUYU DERİNLİĞİ ( KD ) ve AĞIRLIK RAY MERKEZİ - DUVAR SORULMAZ.  İkisi
            #  yalnız arka ağırlıkta halat arasını ( KD − RK − ray-duvar ) türetmek
            #  için vardı;  o türetme α doğrudan beyan edilince kalktı ( bkz.
            #  "halat_arasi" notu ).  Sonra hiçbir hesaba ve paftaya girmediler —
            #  yalnız artık türetilmeyen o sayının pozitifliğini denetleyen bir
            #  kontrolde okunuyorlardı.
            A(
                "ray_kapi_arasi",
                "Ray - kapı arası  ( RK )  ( boşsa çizimden )",
                "mm",
                "sayi",
                None,
                None,
                kaynak=GIRDI,
                sozlesme=MUK,
                #  Boşsa RK_VARSAYILAN ya da yerleşim kurtarması ( cizim/kopru — 23 Kas )
                cizimden=(
                    "Boşsa 650;  kabin kapısının cebi ara kirişe çarpıyor, kapıyı kaydırmak yetmiyorsa "
                    "çarpmayan en küçük değer."
                ),
                bilgi=(
                    "RK — kılavuz ray ekseninden kat kapısı düzlemine olan yatay mesafe. Kabin merkezinin"
                    " x kaçıklığı bundan türetilir: ray kabin ortasından geçmiyorsa ray kuvveti büyür."
                ),
            ),
            A(
                "kabin_ray_profili",
                "Kabin rayı profili",
                "—",
                "secim",
                mukavemet_tablolari.RAY_PROFILLERI,
                "89 x 62 x 15,88",
                kaynak=GIRDI,
                sozlesme=MUK,
                bilgi=(
                    "Kabin kılavuz rayının T profili ( TS ISO 7465 ). Kesit değerleri ( Wx, Wy, Ix, Iy, A"
                    " ) buradan gelir."
                ),
            ),
            A(
                "agirlik_ray_profili",
                "Ağırlık rayı profili",
                "—",
                "secim",
                mukavemet_tablolari.RAY_PROFILLERI,
                "50 x 50 x 5",
                kaynak=GIRDI,
                sozlesme=MUK,
                bilgi=(
                    "Karşı ağırlık kılavuz rayının profili. Ağırlıkta güvenlik tertibatı yoksa genelde "
                    "kabininkinden küçük seçilir."
                ),
            ),
            A(
                "kabin_konsol_arasi",
                "Kabin rayı konsollar arası en uzun mesafe",
                "mm",
                "sayi",
                None,
                3000,
                kaynak=GIRDI,
                sozlesme=MUK,
                pozitif=True,
                bilgi=(
                    "İki ray konsolu arasındaki EN UZUN düşey mesafe. Gerilme bu mesafeyle doğru, sehim "
                    "ise KÜBÜYLE orantılıdır — iki katına çıkarsa sehim sekiz katına çıkar."
                ),
            ),
            A(
                "agirlik_konsol_arasi",
                "Ağırlık rayı konsollar arası en uzun mesafe",
                "mm",
                "sayi",
                None,
                3000,
                kaynak=GIRDI,
                sozlesme=MUK,
                pozitif=True,
                bilgi="Karşı ağırlık rayında iki konsol arasındaki en uzun düşey mesafe.",
            ),
            A(
                "guvenlik_tertibati",
                "Güvenlik tertibatı ( fren bloğu ) tipi",
                "—",
                "secim",
                mukavemet_tablolari.DARBE_TIPLERI_ADLARI,
                "Kaymalı",
                kaynak=GIRDI,
                sozlesme=MUK,
                bilgi=(
                    "Fren bloğunun tipi. Darbe katsayısını belirler ( kaymalı 2 · ani frenlemeli makaralı"
                    " 3 · ani frenlemeli 5 ) — ray kuvvetlerini doğrudan iki buçuk katına kadar büyütür."
                ),
            ),
            A(
                "kabin_ray_arasi",
                "Kabin rayları arası  ( DBG — boşsa kabin genişliği + 200 )",
                "mm",
                "sayi",
                None,
                None,
                kaynak=KURAL,
                sozlesme=CIZ,
                gelismis=True,
                bilgi=(
                    "İki kabin rayının birbirine bakan uçları arası.  Kabin şasesi bu aralığa sığmalıdır "
                    "( referans proje:  1.350 mm kabinde 1.550 )."
                ),
            ),
            #  "Ofis verimi η toplam sistem verimidir" ANAHTARI KALDIRILDI.
            #  η artık HER ZAMAN toplam sistem verimidir ( askı kaybı içinde ) —
            #  seçilecek bir şey kalmadı.  Bkz. motor/ortak/ofis.py, "PALANGA VERİM
            #  DÜŞÜŞÜ KALDIRILDI".  Eski projelerin JSON'unda kalan toplam_verim
            #  anahtarı yok sayılır, geri yükleme bozulmaz.
            #  PATEN ARASI h  —  ray kuvvetinin PAYDASIDIR ( Fx = … / ( n · h ) ) ve
            #  kuyudaki yığına da girer ( halat boyu, Ç.2 üst açıklığı ).
            #  Kabin:  boşsa kabin iç yüksekliği + 660 ( KABIN_PATEN_PAYI — kullanıcı
            #  kararı 12 Eki;  2.000'lik kabinde 2.660 ).  2.660 — ofisin kabini
            #  ( kullanıcı kararı 30 Eyl, 5. adım;
            #  8 Eki düzeltmesi ):  LiftDesigner'ın ön kesitlerinde ( K431 · 4815-6 ·
            #  1022 ) 2.000'lik kabinin patenleri kirişlerin DIŞINDA, merkezleri −270
            #  ve 2.390.  30 Eyl'de kirişler paten sanılıp 2.420 ( −150 / 2.270 )
            #  alınmıştı.  Has Asansör'ün kabin şasesi kılavuzunda ( Şekil 1 ) üst
            #  patenler üst kirişin altında, aralık toplam kabin yüksekliğinin
            #  200 – 400 mm fazlası.  Ofis Excel'i makine daireli 3.000 · MRL 3.300,
            #  referans proje 3.300, new block 3.200 kullanıyordu:  büyük h ray
            #  kuvvetini küçültür ( emniyetsiz yön ).  Eskiden 3.400, sonra 3.300.
            #  Karşı ağırlık:  çerçeve boyu DOLGU MALZEMESİNE bağlıdır.  Gerçek
            #  projeler:  referans proje 1.300 kg → 1.500 mm ( pik döküm ile tutarlı ) ·
            #  new block 1.838 kg → 3.200 mm.  Varsayılan malzeme BARİT:  Türk
            #  piyasasındaki blok 960 × 155 × 120 mm, 50 – 70 kg;  1.200 kg için
            #  dolgu 2.160 – 2.880 mm, travers payıyla ~3.000.  Pik dökümde ~1.500
            #  elle girilir.
            A(
                "kabin_paten_arasi",
                "Kabin paten arası  ( h — boşsa kabin iç yüksekliği + 660 )",
                "mm",
                "sayi",
                None,
                None,
                kaynak=KURAL,
                sozlesme=MUK,
                gelismis=True,
                opsiyonel=True,
                pozitif=True,
                bolen=True,
                bilgi=(
                    "h — kabinin üst ve alt patenlerinin MERKEZLERİ arasındaki düşey mesafe. Devirici "
                    "momentin kolu budur: büyüdükçe raya gelen yatay kuvvet küçülür. Patenler şase "
                    "kirişlerinin dışındadır.  Boşsa şase kabini sarar:  kabin iç yüksekliği + 660 "
                    "( 2.000'lik kabinde 2.660 )."
                ),
            ),
            A(
                "ray_celigi_rm",
                "Ray çeliği Rm",
                "N/mm²",
                "secim",
                mukavemet_tablolari.RAY_CELIKLERI,
                370,
                kaynak=KATALOG,
                sozlesme=MUK,
                gelismis=True,
                bilgi=(
                    "Ray çeliğinin çekme dayanımı. İzin verilen gerilme σperm = Rm / St buradan "
                    "hesaplanır ( Çizelge 15 )."
                ),
            ),
            #  TS EN 81-50 m.5.10.5 / Ek C.2.1.4 flanş eğilmesi için İKİ formül verir:
            #  makaralı patende 1,85·Fx/c² , kaymalı patende balata boyuna bağlı olan.
            #  PATEN TİPİ RAY BAŞINADIR.  Kabin ve karşı ağırlık patenleri ayrı
            #  seçilir:  kabinde kaymalı, karşı ağırlıkta makaralı paten yaygın bir
            #  düzendir ve tek seçimle girilemiyordu — karşı ağırlık rayının flanş
            #  gerilmesi yanlış formülle hesaplanıyordu.
            A(
                "paten_tipi",
                "Kabin paten tipi",
                "—",
                "secim",
                _s("Kaymalı", "Makaralı"),
                "Kaymalı",
                kaynak=GIRDI,
                sozlesme=MUK,
                gelismis=True,
                bilgi=(
                    "Kabin patenlerinin cinsi. Rayın boyun ( flanş ) eğilmesi makaralı ve kaymalı patende"
                    " FARKLI formülle hesaplanır."
                ),
            ),
            #  TS EN 81-50 m.5.10.5 flanş eğilmesindeki ℓ ( KABİN paten balatasının
            #  uzunluğu ).  Boş bırakılırsa ray tablosundaki balata yarı genişliğinden
            #  türetilir.  Karşı ağırlığın kaymalı pateni bu değeri KULLANMAZ:  iki
            #  patenin balatası aynı parça değildir;  onun ℓ'si kendi rayından
            #  türetilir ( bkz. mukavemet._balata_boyu ).
            A(
                "paten_balata_boyu",
                "Kabin paten balatası uzunluğu  ( ℓ )",
                "mm",
                "sayi",
                None,
                None,
                kaynak=KATALOG,
                sozlesme=MUK,
                gelismis=True,
                opsiyonel=True,
                bilgi=(
                    "ℓ — kaymalı patenin balatasının ray boyunca uzunluğu. Boşsa kareye yakın bir balata "
                    "kabul edilir. Makaralı patende kullanılmaz."
                ),
            ),
            A(
                "agirlik_paten_tipi",
                "Karşı ağırlık paten tipi",
                "—",
                "secim",
                _s("Kaymalı", "Makaralı"),
                "Kaymalı",
                kaynak=GIRDI,
                sozlesme=MUK,
                gelismis=True,
                bilgi=(
                    "Karşı ağırlık patenlerinin cinsi. Kabinden ayrı seçilir — kabinde kaymalı, ağırlıkta"
                    " makaralı yaygın bir düzendir."
                ),
            ),
            #  Ek C.2.1.2 / C.2.2.2 / C.2.3.2:  Fv = … + Fp.  Fp, bir raydaki bütün
            #  konsol klipslerinin itme kuvvetidir ( binanın oturması, betonun
            #  büzülmesi ).  Varsayılan 0, değeri tesise bağlıdır.
            A(
                "klips_itme_kuvveti",
                "Fp ( konsol klipslerinin itme kuvveti )",
                "N",
                "sayi",
                None,
                0,
                kaynak=GIRDI,
                sozlesme=MUK,
                gelismis=True,
                bilgi=(
                    "Fp — bir raydaki bütün konsol klipslerinin, betonun büzülmesi ya da binanın oturması"
                    " yüzünden uyguladığı itme kuvveti. Bilinmiyorsa 0 bırakılır."
                ),
            ),
            #  Ek C.2.1.5 / C.2.2.5 / C.2.3.5:  δ = 0,7·F·l³/(48·E·I) + δstr.
            #  δstr binanın kendi sehimidir;  varsayılan 0.
            A(
                "yapi_sehim_x",
                "δstr-x ( bina yapısının x sehimi )",
                "mm",
                "sayi",
                None,
                0,
                kaynak=GIRDI,
                sozlesme=MUK,
                gelismis=True,
                bilgi=(
                    "δstr-x — BİNA yapısının kendi sehimi ( rayın değil ). Rayın sehimine EKLENİR ve aynı"
                    " sınırla karşılaştırılır."
                ),
            ),
            A(
                "yapi_sehim_y",
                "δstr-y ( bina yapısının y sehimi )",
                "mm",
                "sayi",
                None,
                0,
                kaynak=GIRDI,
                sozlesme=MUK,
                gelismis=True,
                bilgi=(
                    "δstr-y — bina yapısının öbür eksendeki sehimi. Karşı ağırlık yanda ise rayları 90° "
                    "dönük olduğu için bu iki eksen ağırlık rayında yer değiştirir."
                ),
            ),
            A(
                "kabin_ray_sayisi",
                "Kabin rayı sayısı",
                "adet",
                "sayi",
                None,
                2,
                kaynak=CIZIM,
                sozlesme=MUK,
                formda=False,
                tam_sayi=True,
                bolen=True,
                bilgi=(
                    "Kabini kılavuzlayan ray sayısı. Kuvvet raylara eşit dağıtılır; dört rayda bir raya "
                    "düşen kuvvet yarıya iner."
                ),
            ),
            A(
                "agirlik_ray_sayisi",
                "Ağırlık rayı sayısı",
                "adet",
                "sayi",
                None,
                2,
                kaynak=CIZIM,
                sozlesme=MUK,
                formda=False,
                tam_sayi=True,
                bolen=True,
                bilgi="Karşı ağırlığı kılavuzlayan ray sayısı.",
            ),
            A(
                "kabin_ray_boyu",
                "Kabin rayı boyu",
                "m",
                "sayi",
                None,
                None,
                kaynak=CIZIM,
                sozlesme=MUK,
                pozitif=True,  # 0 anlamsız ( 13 Eki )
                formda=False,
                opsiyonel=True,
                bilgi=(
                    "En uzun kabin rayı:  kuyu tabanından üst ucuna ( rayın kütlesi ray ve kuyu tabanı "
                    "hesaplarına girer )."
                ),
            ),
            A(
                "agirlik_ray_boyu",
                "Ağırlık rayı boyu",
                "m",
                "sayi",
                None,
                None,
                kaynak=CIZIM,
                sozlesme=MUK,
                pozitif=True,  # 0 anlamsız ( 13 Eki )
                formda=False,
                opsiyonel=True,
                bilgi="En uzun karşı ağırlık rayı:  kuyu tabanından üst ucuna.",
            ),
        ),
    ),
    # ═══ KARŞI AĞIRLIK ═════════════════════════════════════════════════════
    (
        "Karşı ağırlık",
        (
            #  AĞIRLIK RAY ARASI SORULMAZ.  Mukavemet hesabına girmiyordu ( standartta
            #  ray arası → genişlik diye bir bağıntı yoktur ) ve paftada yalnız
            #  "hesaba girmez" notlu bir bilgi satırıydı;  CAD çizimi de kullanmıyordu.
            #  Ölçü kuyu yerleşim çiziminde durur.
            #  TS EN 81-20 m.5.6.1:  karşı ağırlıkta güvenlik tertibatı, kuyunun
            #  altındaki hacme girilebiliyorsa ZORUNLUDUR.  Varsa ağırlık rayı
            #  yalnız C.2.2'ye ( normal işletme ) değil TS EN 81-50 Ek C.2.1'e göre de
            #  ( k1 darbe katsayısıyla ) hesaplanmalıdır.
            A(
                "agirlik_guvenlik_tertibati",
                "Karşı ağırlıkta güvenlik tertibatı",
                "—",
                "secim",
                ("Yok",) + mukavemet_tablolari.DARBE_TIPLERI_ADLARI,
                "Yok",
                kaynak=GIRDI,
                sozlesme=MUK,
                bilgi=(
                    "Karşı ağırlıkta fren bloğu var mı. Kuyunun altındaki hacme girilebiliyorsa "
                    "ZORUNLUDUR ( m.5.6.1 ). Varsa ağırlık rayı ayrıca darbe katsayısıyla hesaplanır ve "
                    "izin verilen sehim 10 mm'den 5 mm'ye iner."
                ),
            ),
            #  KARŞI AĞIRLIĞIN KENDİ İKİ ÖLÇÜSÜ  —  TS EN 81-50 Ek C.2.2'nin Gx · Gy
            #  Eksantriklikler bunlardan çıkar:  Dxa = %10 × derinlik ( Gx ),
            #  Dya = %5 × genişlik ( Gy ).  Standardı izleyen ray hesabı kılavuzu da
            #  ikisini VERİ olarak alır ( "Gx = 130 mm, Gy = 960 mm Counterweight
            #  dimensions" ), referans uygulama projesi de doğrudan sorar.
            #
            #  ESKİDEN TÜRETİLİYORLARDI ve ikisi de yanlıştı:  genişlik ray arasından
            #  ( üç değere kilitli açılır liste ), derinlik malzemeden.  Ölçü ne ray
            #  arasının ne malzemenin özelliğidir — imal edilen ÇERÇEVENİN özelliğidir.
            #  Program kabin tarafında zaten böyle yapıyor ( kabin_genisligi ·
            #  kabin_derinligi ).
            A(
                "agirlik_genisligi",
                "Karşı ağırlık genişliği  ( Gy — boşsa DBGW − 60 )",
                "mm",
                "sayi",
                None,
                None,
                kaynak=KURAL,
                sozlesme=MUK,
                gelismis=True,
                opsiyonel=True,
                #  Çerçevenin ölçüsü:  0 anlamsız ( 13 Eki — eskiden kabul ediliyordu )
                pozitif=True,
                bilgi=(
                    "Gy — karşı ağırlık çerçevesinin genişliği. Kütlenin kaçıklığı bunun %5'i kabul "
                    "edilir ( m.5.7.2.3.3 ).  Boşsa ağırlık rayları arasından 60 eksik ( iki uçta "
                    "paten payı );  o da boşsa 960 mm."
                ),
            ),
            #  155:  standart barit bloğunun derinliği ( 960 × 155 × 120 mm, 50 kg —
            #  karar 11;  eskiden 150 ve dolgu varsayılan asansörde sığmıyordu ).
            A(
                "agirlik_derinligi",
                "Karşı ağırlık derinliği  ( Gx )",
                "mm",
                "sayi",
                None,
                155,
                kaynak=GIRDI,
                sozlesme=MUK,
                gelismis=True,
                pozitif=True,
                bilgi=(
                    "Gx — karşı ağırlık çerçevesinin derinliği. Kütlenin kaçıklığı bunun %10'u kabul edilir."
                ),
            ),
            #  3.300 ( kullanıcı kararı 30 Eyl — karar 11 ):  formun varsayılan
            #  asansöründe ( 800 kg, tablodan 800 kg kabin → karşı ağırlık 1.200 kg,
            #  2:1 ) 24 standart barit bloğu × 120 = 2.880 mm dolgu;  3.000'lik
            #  çerçevede ağırlık kasnağının altına 2.680 kalıyordu.  Ağır asansörde
            #  hesap gereken paten arasını söyler.
            #  8 Eki:  patenler çerçevenin DIŞINDA ( LiftDesigner 1022:  2.000'lik
            #  çerçeve, 100'lük patenler üstte ve altta ) — çerçeve paten arasından
            #  bir paten boyu kısa.  Kullanıcının 30 Eyl'de seçtiği 3.300'lük çerçeve
            #  ( varsayılan asansörün barit dolgusu 2.880 sığsın diye ) paten arası
            #  3.400 demektir;  eskiden paten arası = çerçeve sayılıyordu.
            A(
                "agirlik_paten_arasi",
                "Ağırlık paten arası",
                "mm",
                "sayi",
                None,
                3400,
                kaynak=GIRDI,
                sozlesme=MUK,
                gelismis=True,
                pozitif=True,
                bolen=True,
                bilgi=(
                    "Karşı ağırlığın üst ve alt patenlerinin MERKEZLERİ arasındaki düşey mesafe. "
                    "Patenler çerçevenin üstünde ve altındadır:  çerçeve bundan bir paten boyu kısadır."
                ),
            ),
            #  DOLGUYA KALAN YÜKSEKLİK ( karar 11 ):  karşı ağırlık çerçevesinde
            #  alt kirişin üstünden üst kirişin — 2:1'de ağırlık kasnağının — altına.
            #  Çizimden gelir;  hesap dolgunun sığdığını bununla denetler.
            A(
                "agirlik_dolgu_yuksekligi",
                "Karşı ağırlık çerçevesinde dolguya kalan yükseklik",
                "mm",
                "sayi",
                None,
                None,
                kaynak=CIZIM,
                sozlesme=MUK,
                pozitif=True,  # 0 anlamsız ( 13 Eki )
                formda=False,
                opsiyonel=True,
                bilgi=(
                    "Çerçevenin ( paten arası ) alt kirişinden üst kirişine — 2:1'de ağırlık kasnağının "
                    "altına — dolgu blokları için kalan yükseklik."
                ),
            ),
            A(
                "agirlik_malzemesi",
                "Karşı ağırlık malzemesi",
                "—",
                "secim",
                mukavemet_tablolari.AGIRLIK_MALZEMELERI,
                "Barit",
                kaynak=GIRDI,
                sozlesme=MUK,
                gelismis=True,
                bilgi=(
                    "Ağırlık bloklarının malzemesi. Seçim yalnız derinlik kutusunun başlangıç değerini "
                    "doldurur; hesap kutudaki sayıyı okur."
                ),
            ),
            A(
                "agirlik_ray_arasi",
                "Ağırlık rayları arası  ( DBGW — boşsa Gy + 60 )",
                "mm",
                "sayi",
                None,
                None,
                kaynak=KURAL,
                sozlesme=CIZ,
                gelismis=True,
                bilgi=(
                    "İki karşı ağırlık rayının birbirine bakan uçları arası.  Ağırlık çerçevesi ( Gy ) bu"
                    " aralıkta durur, iki uçta paten payı kalır ( referans proje:  790 çerçevede 850 ).  "
                    "Makine dairesizde makine kirişleri bu raylara oturuyorsa kirişlerin mesnet aralığı ("
                    " yan yatak boyu ) da budur."
                ),
            ),
            A(
                "agirlik_ray_duvar",
                "Karşı ağırlık ekseni – duvar arası  ( boşsa Gx / 2 + 50 )",
                "mm",
                "sayi",
                None,
                None,
                kaynak=KURAL,
                sozlesme=CIZ,
                gelismis=True,
                bilgi=(
                    "Karşı ağırlığın ekseninin yakın duvara uzaklığı:  yandaysa yan duvara, arkadaysa "
                    "arka duvara."
                ),
            ),
            A(
                "agirlik_eksen_kaciklik",
                "Karşı ağırlık ekseninin kabin rayından kaçıklığı  ( arkaya + )",
                "mm",
                "sayi",
                None,
                0,
                kaynak=GIRDI,
                sozlesme=CIZ,
                isaretli=True,  # konum kayması:  iki yöne de ( köprü öyle okur )
                gelismis=True,
                agirlik="yan",
                bilgi=(
                    "Yandaki karşı ağırlığın ekseni kabin ray ekseninin önünde ( − ) ya da arkasında ( + "
                    ") olabilir ( referans proje:  50 mm önde, −50 )."
                ),
            ),
            A(
                "karsi_agirlik",
                "Karşı ağırlık",
                "kg",
                "hesap",
                None,
                None,
                kaynak=HESAP,
                sozlesme=MUK,
                formda=False,
                bilgi="",
            ),
        ),
    ),
    # ═══ ASKI VE HALATLAR ══════════════════════════════════════════════════
    (
        "Askı ve halatlar",
        (
            A(
                "halat_adedi",
                "Askı halatı adedi",
                "adet",
                "sayi",
                None,
                7,
                kaynak=GIRDI,
                sozlesme=MUK,
                tam_sayi=True,
                bolen=True,
                bilgi=(
                    "Kabini taşıyan bağımsız halat sayısı. En az iki olmalıdır; iki halatta aranan "
                    "güvenlik katsayısı 12 yerine 16'dır."
                ),
            ),
            A(
                "halat_capi",
                "Askı halatı çapı",
                "mm",
                "secim",
                mukavemet_tablolari.HALAT_CAPLARI,
                6.5,
                kaynak=GIRDI,
                sozlesme=MUK,
                pozitif=True,
                bolen=True,
                bilgi=(
                    "Askı halatının anma çapı. En az 8 mm olmalıdır ( m.5.5.1.2 a) ); 6,5 mm gibi ince "
                    "halatlar onaylanmış kuruluş belgesiyle kullanılır ( aşağıdaki belge seçimi )."
                ),
            ),
            #  ASKI NOKTASI ( S ) — KAÇIKLIKTAN AYRI BİR NOKTADIR.
            #  Ek C.1.2 ray eksenini orijin alıp beş nokta tanımlar:  kabin merkezi
            #  ( C ), boş kabin kütlesi ( P ), beyan yükü ( Q ), ASKI ( S ) ve kapı.
            #  Kaçıklık ağırlığın NEREDE DURDUĞU, askı ise NEREDEN ASILDIĞIDIR;  ray
            #  kuvveti ikisinin arasındaki moment kolundan doğar — C.2.2.1 ve
            #  C.2.3.1 bu yüzden ( xQ − xs ) ve ( yp − ys ) yazar.
            #  Kabin ortada olup askı kaçık olabilir ( o zaman kaçıklık 0 iken kuvvet
            #  vardır ), ya da kabin kaçık olup kendi üstünden asılı olabilir ( o
            #  zaman boş kabinin momenti sıfırlanır ).
            #  C.2.1'DE ( güvenlik tertibatı ) BU NOKTA GEÇMEZ:  tertibat RAYI
            #  kavradığı için tepki ray ekseninden ölçülür.  Bölümün hükmünü genelde
            #  o durum verdiğinden ( k1 = 2 ), varsayılan 0 çoğu projede sonucu
            #  değiştirmez — ama eksantrik askılı yerleşimde gerçek değer girilmelidir.
            #  BOŞSA ÇİZİMDEN ( cizim/kopru.CIZIMDEN — tamamla ):  halatların indiği
            #  çizgi çizimin geometrisidir;  hesap ile çizim aynı xs'i kullanır.
            A(
                "aski_kaciklik_x",
                "Askı noktasının x kaçıklığı  ( xs )  ( boşsa çizimden )",
                "mm",
                "sayi",
                None,
                None,
                kaynak=KURAL,
                sozlesme=MUK,
                isaretli=True,
                cizimden="Boşsa çizimden ( 2:1 halat çizgisi;  1:1 ve arkada 0 ).",
                bilgi=(
                    "xs — HALATLARIN kabine bağlandığı askı noktasının, kabin derinliği doğrultusunda ray"
                    " ekseninden kaçıklığı. Kaçıklık ağırlığın nerede durduğu, askı ise NEREDEN "
                    "ASILDIĞIDIR; ray kuvveti ikisinin FARKINDAN doğar. Kabin ortada olup askı kaçık "
                    "olabilir."
                ),
            ),
            # Boşsa çizimden ( halat geometrisi — cizim/kopru.CIZIMDEN );  makine
            # dairesizde iniş eğikse ofis kabulü 180° ( kopru.MRL_SARIM_KABULU, kaynağı
            # KURAL );  öbür durumlarda çizim bulamıyorsa varsayılan atanmaz:  tahrik
            # kontrolleri HESAP EKSİK.
            A(
                "sarilma_acisi",
                "α — halat sarılma açısı  ( boşsa çizimden )",
                "°",
                "sayi",
                None,
                None,
                kaynak=CIZIM,
                sozlesme=MUK,
                opsiyonel=True,
                aci=(1, 360),
                cizimden=(
                    "Boşsa çizimden, açı sabitse:  iki iniş düşey ( 180° ) ya da saptırma kasnağı.  Halat"
                    " eğik iniyorsa ( HALAT SAPMASI:  açı ağırlığın konumuyla değişir ), çift sarımda ya "
                    "da çizim kurulamıyorsa girilmeli."
                ),
                bilgi="α — halatın tahrik kasnağını sardığı açı; tahrik sınırı e^(f·α) buradan çıkar.",
            ),
            A(
                "kabin_kasnak_capi",
                "Kabin askı kasnakları çapı  ( 2:1 )",
                "mm",
                "sayi",
                None,
                240,
                kaynak=KATALOG,
                sozlesme=CIZ,
                gelismis=True,
                bilgi=(
                    "Kabinin altındaki ( ya da üstündeki ) iki askı kasnağının çapı ( referans proje:  240 )."
                ),
            ),
            A(
                "agirlik_kasnak_capi",
                "Karşı ağırlık kasnağı çapı  ( 2:1 )",
                "mm",
                "sayi",
                None,
                400,
                kaynak=KATALOG,
                sozlesme=CIZ,
                gelismis=True,
                bilgi=(
                    "2:1 askıda karşı ağırlığın üstündeki kasnak ( referans proje:  400 ).  Hesabın D2'si"
                    " ( saptırma kasnaklarının ortalaması ) ve Ds'si ( en küçüğü ) boş bırakılırsa "
                    "çizilen kasnaklardan gelir."
                ),
            ),
            A(
                "kabin_kasnak_arasi",
                "Kabin askı kasnakları arası  ( 2:1 )",
                "mm",
                "sayi",
                None,
                None,
                kaynak=KURAL,
                sozlesme=CIZ,
                gelismis=True,
                bilgi=(
                    "Kasnak eksenleri arası.  Boşsa kabin altında halat ağırlığa DÜŞEY iner ( α 180° );  "
                    "panoya ya da ray ara kirişine çarpacaksa kabin genişliği + 30.  Halat eğikse makine "
                    "dairesizde ağırlık ekseni – duvar boşken ağırlık halatın altına kayar;  kayamazsa α "
                    "girilir.  Kabin üstünde kasnak dış ucu kenardan 200 içeride."
                ),
            ),
            A(
                "kanal_sekli",
                "Kasnak kanal şekli",
                "—",
                "secim",
                mukavemet_tablolari.KANAL_SEKILLERI,
                "Altı Kesik V Kanal",
                kaynak=KATALOG,
                sozlesme=MUK,
                gelismis=True,
                bilgi=(
                    "Halatın oturduğu kanalın biçimi. Sürtünme katsayısını ve halatın bükülme yorulmasını"
                    " ( Nequiv ) belirler."
                ),
            ),
            A(
                "kanal_isleme",
                "Kanal işleme şekli",
                "—",
                "secim",
                mukavemet_tablolari.KANAL_ISLEME_SEKILLERI,
                "Sertleştirilmemiş",
                kaynak=KATALOG,
                sozlesme=MUK,
                gelismis=True,
                bilgi=(
                    "Kanal yüzeyi sertleştirilmiş mi. Sertleştirilmemiş V kanalın alt kesilmesi olmak "
                    "zorundadır."
                ),
            ),
            #  γ ve β KASNAĞIN KENDİ ÖZELLİĞİDİR.  TS EN 81-50 m.5.11.2.3.1.1:
            #  "The value of the groove angle γ shall be GIVEN BY THE MANUFACTURER
            #  according to the grooving design."  Gerçek projelerde değişiyor:
            #  referans projenin makinesi ( Y-2/1-01 ) γ = 38°, ofisin Excel'i γ = 45°,
            #  EN 81-50 hesaplarının yayımlanmış örneği γ = 50° · β = 105°.
            #
            #  İKİSİ DE YALNIZ OFİS SABİTİYDİ ve tek bir projeyi modellemek için genel
            #  sabiti değiştirmek gerekiyordu — o da ofisteki BÜTÜN projeleri sessizce
            #  kaydırıyor, paftada izi kalmıyordu.  ( Makine verimi η'da düzeltilen
            #  hatanın aynısı — bkz. sistem_verimi. )
            #
            #  γ İKİ YÖNLÜDÜR, bu yüzden hiçbir ofis varsayılanı "emniyetli taraf"
            #  olamaz:  büyük γ tahrikte sürtünmeyi düşürür ( emniyetli ) ama
            #  Çizelge 2'de Nequiv(t)'yi de düşürür, yani gereken halat güvenlik
            #  katsayısını GEVŞETİR ( γ = 38° → 12 ,  γ = 50° → 5 ).  Tek dürüst
            #  çözüm, föy elde varken kasnağın gerçek açısını girmektir.
            #  β ise yalnız tahriki etkiler — Nequiv(t) altı kesik V'de β'dan bağımsızdır.
            A(
                "kasnak_gama",
                "γ — kasnak kanal açısı  ( imalatçı — boşsa ofis )",
                "°",
                "sayi",
                None,
                None,
                kaynak=KATALOG,
                sozlesme=MUK,
                gelismis=True,
                opsiyonel=True,
                bilgi=(
                    "Tahrik kasnağı kanalının açısı — kasnağın kendi özelliğidir ve makinenin teknik "
                    "föyünde yazar. Boşsa ofis değeri kullanılır. İki yönlü etkir: büyük γ tahrikte "
                    "sürtünmeyi düşürür ama gereken halat güvenlik katsayısını da düşürür."
                ),
            ),
            A(
                "kasnak_beta",
                "β — kanal alt kesme açısı  ( imalatçı — boşsa ofis )",
                "°",
                "sayi",
                None,
                None,
                kaynak=KATALOG,
                sozlesme=MUK,
                gelismis=True,
                opsiyonel=True,
                bilgi=(
                    "Kanalın alt kesme açısı — yalnız altı kesik kanallarda vardır ve en çok 105° "
                    "olabilir. Yalnız tahriki etkiler, halat güvenlik katsayısına girmez. Boşsa ofis "
                    "değeri kullanılır."
                ),
            ),
            #  BELGEYLE AŞILABİLEN İKİ SINIR:  halat çapı ≥ 8 mm ( TS EN 81-20
            #  m.5.5.1.2 a) ) ve D/d ≥ 40 ( m.5.5.2.1 ).  İkisi de uyumlaştırılmış
            #  standart şartıdır;  Asansör Yönetmeliği ( 2014/33/AB ) Ek-I 1.3 askı
            #  elemanları için sayı vermez.  240 mm kasnak ile 6,5 mm halat gibi
            #  birleşimler İKİ sapmayı birlikte, tek bir onaylanmış kuruluş belgesiyle
            #  kanıtlar ( halat üreticisinin ömür / bükülme deneyine dayanan belgesi ) —
            #  bu yüzden ayrı seçim açılmadı.  "Var" seçilirse iki sınırın altı hata
            #  sayılmaz;  Sf ( EN 81-50 m.5.12 ) yine aynen aranır — küçük kasnağın
            #  bedelini zaten o öder.  Referans proje aynı yerde Sf'yi de 12'ye indirir;  bu
            #  bilerek alınmadı.  ANAHTAR ADI ( kasnak_belgesi ) proje dosyaları için
            #  korunur.
            A(
                "kasnak_belgesi",
                "Dt/dh < 40 ya da halat çapı < 8 mm için onaylanmış kuruluş belgesi",
                "—",
                "secim",
                ("Yok", "Var"),
                "Yok",
                kaynak=KATALOG,
                sozlesme=MUK,
                gelismis=True,
                bilgi=(
                    "Halat çapı 8 mm'den ince ya da kasnak / halat oranı 40'ın altındaysa, sapmayı "
                    "kanıtlayan onaylanmış kuruluş belgesi var mı. İnce halat ile küçük kasnak genellikle"
                    " AYNI belgeyle onaylanır. Belge beyan edilirse iki sınır da hata sayılmaz; güvenlik "
                    "katsayısı yine aranır."
                ),
            ),
            A(
                "halat_birim_kutle",
                "Askı halatı 1 m ağırlığı  ( imalatçı — boşsa tablo )",
                "kg/m",
                "sayi",
                None,
                None,
                kaynak=KATALOG,
                sozlesme=MUK,
                gelismis=True,
                opsiyonel=True,
                bilgi=(
                    "Halatın metre ağırlığı. Boş bırakılırsa çap ve yapıya göre tablodan alınır; imalatçı"
                    " değeri varsa onu girin."
                ),
            ),
            A(
                "halat_kopma_kN",
                "Askı halatı en küçük kopma yükü  ( imalatçı — boşsa tablo )",
                "kN",
                "sayi",
                None,
                None,
                kaynak=KATALOG,
                sozlesme=MUK,
                gelismis=True,
                opsiyonel=True,
                bilgi=(
                    "Halatın en küçük kopma yükü. Boşsa tablodan alınır. Gerçekleşen güvenlik katsayısı "
                    "bu değerle hesaplanır."
                ),
            ),
            #  KATALOG HALAT VERİSİ.  Birim kütle ve kopma yükü TS 12385-5 tablosundan
            #  ( 6x19 / 8x19 LİF ÖZLÜ ) çapa göre okunuyordu ve elle girme yolu yoktu.
            #  Küçük kasnaklı dişlisiz makinelerde kullanılan çelik özlü / özel halatlar
            #  o tabloda HİÇ YOKTUR:  6,5 mm için tablo 0,152 kg/m · 24,7 kN derken
            #  katalog 0,179 kg/m · 31,5 kN verir.  Fark iki ayrı yöne çalışıyordu —
            #  hafif halat motoru KÜÇÜK gösteriyor ( emniyetsiz ), düşük kopma yükü ise
            #  güvenlik katsayısını olduğundan KÖTÜ gösterip standarda uyan tasarımlara
            #  "UYGUN DEĞİL" dedirtiyordu.  Boş bırakılırsa tablo kullanılır.
            #  λ — DENGE ( KOMPANZASYON ) ZİNCİRİ ORANI.  Zincir, kabin ile karşı
            #  ağırlık arasında asılıdır ve halatın kabin en alttayken yarattığı
            #  dengesizliği karşılar.  Program bunu HİÇ bilmiyordu:  zincirli bir
            #  tesiste motoru gereğinden büyük hesaplıyordu ( 120 m seyirde 20,7 kW
            #  yerine 39,3 kW ).  %0 = zincir yok  ·  %100 = tam dengeleme.
            #  YUKARI KAÇMAYA KARŞI KORUMA — TS EN 81-20 m.5.5.3 c) İKİ YOL TANIR.
            #  "…it shall not be possible to raise the empty car or the counterweight
            #  to a dangerous position if either the car or the counterweight is
            #  stalled;  EITHER  1) the ropes shall slip on the traction sheave;  OR
            #  2) the machine shall be stopped by an electric safety device."
            #  EN 81-50 m.5.11.2.1 de  T1/T2 ≥ e^(f·α)  şartını açıkça
            #  "where protection … is provided by LIMITING OF TRACTION" diye koşula
            #  bağlar.  Program bu şartı KOŞULSUZ uyguluyordu;  2. yolu kullanan bir
            #  tesis haksız yere UYGUN DEĞİL alıyordu — uzun seyirde halat kütlesi
            #  yüzünden T2 küçülmez ve kayma güvenilmez olur, o yüzden elektrikli
            #  tertibata geçilir.
            #
            #  VARSAYILAN 1. YOLDUR ve öyle kalmalıdır:  bir emniyet kontrolünü
            #  gevşeten seçenek sessizce varsayılan olamaz.  Karşılaştırdığımız üç
            #  uygulama ( referans proje · new block · ofisin Excel'i ) de 1. yolu varsayar.
            #  Hangisinin geçerli olduğu sahada m.6.3.3 deneyiyle sınanır:  karşı
            #  ağırlık tampona oturtulur, makine döndürülmeye devam edilir;  ya halat
            #  kayar ya da kabin hiç yükselmez.
            A(
                "yukari_kacma_korumasi",
                "Yukarı kaçmaya karşı koruma",
                "—",
                "secim",
                _s("Halatın kayması", "Elektrikli güvenlik tertibatı"),
                "Halatın kayması",
                kaynak=GIRDI,
                sozlesme=MUK,
                gelismis=True,
                bilgi=(
                    "Karşı ağırlık tampona oturmuşken makine yukarı dönmeye devam ederse kabinin tavana "
                    "çekilmesini ne engelliyor. Standart iki yol tanır ( m.5.5.3 c ): halatın kasnakta "
                    "kayması, ya da makineyi durduran elektrikli güvenlik tertibatı. Kumanda panosunda "
                    "böyle bir tertibat yoksa varsayılanı bırakın."
                ),
            ),
            A(
                "denge_zinciri",
                "Denge ( kompanzasyon ) zinciri",
                "—",
                "secim",
                ("Yok", "Var"),
                "Yok",
                kaynak=GIRDI,
                sozlesme=MUK,
                gelismis=True,
                bilgi=(
                    "Kuyuda kabin ile karşı ağırlık arasına asılan denge ( kompanzasyon ) zinciri var mı."
                    " Varsa halat dengesizliğini karşılar ve gereken motor gücü düşer."
                ),
            ),
            #  EN 81-50 m.5.12.2 — Nequiv(p).  Sabit değil, tesisin askı düzenine bağlıdır.
            #  Program çizilen kasnakları sayar ( cizim/olculer );  motor doğrudan
            #  çağrılıp boş bırakılırsa askı oranından ( bkz. kasnak_tek_yon_askidan ).
            A(
                "kasnak_tek_yon",
                "Tek yönde bükülmeli kasnak sayısı  ( Nps )",
                "adet",
                "sayi",
                None,
                None,
                kaynak=CIZIM,
                sozlesme=MUK,
                formda=False,
                tam_sayi=True,
                opsiyonel=True,
                bilgi=(
                    "Nps — halatın AYNI yönde büküldüğü kasnak sayısı:  halatın bir kesitinin üzerinden "
                    "geçtiği çizilen kasnaklar ( tahrik kasnağı hariç ). Halat yorulmasını ( Nequiv ) "
                    "büyütür."
                ),
            ),
            A(
                "kasnak_ters_yon",
                "Ters yönde bükülmeli kasnak sayısı  ( Npr )",
                "adet",
                "sayi",
                None,
                0,
                kaynak=CIZIM,
                sozlesme=MUK,
                formda=False,
                tam_sayi=True,
                bilgi=(
                    "Npr — halatın TERS yönde büküldüğü kasnak sayısı. Ters bükülme halatı dört kat daha "
                    "çok yorar."
                ),
            ),
            #  VARSAYILAN = STANDARDIN KENDİ TABANI ( ACIL_FRENLEME_ASGARI = 0,5 ).
            #  EN 81-50 m.5.11.2.2.2:  "Each moving element shall be considered with
            #  its proper rate of retardation …  In no case shall the rate of
            #  retardation to consider be less than …  0,5 m/s²."  Yani 0,5 bir
            #  TABANDIR;  doğrusu makinenin GERÇEK fren yavaşlamasını imalatçıdan
            #  alıp girmektir.  Bilinmiyorken standardın izin verdiği taban kullanılır.
            #
            #  Eskiden 0,8 yazıyordu ve kaynağı yazılı değildi.  Ofisin Excel'i
            #  b = 0,67·v² + 0,13·v kullanıyor;  bu bağıntı v = 1 m/s'de tam 0,80
            #  verir — 0,8 oradan gelmiş ama HIZA BAĞLI bir değer sabitlenmiş, oysa
            #  aynı bağıntı v = 1,6'da 1,92, v = 2,5'te 4,51 der.  Referans program
            #  ( referans proje ) 0,5 kullanıyor  ( bkz. testler/test_referans_paftalar.py ).
            #
            #  ETKİSİ TEK YÖNLÜ DEĞİLDİR:  a yalnız tahrik bölümüne girer ve
            #  ( gn + a ) / ( gn − a ) çarpanıyla T1/T2 oranını büyütür.  0,8 → 0,5
            #  bu çarpanı 1,178'den 1,107'ye indirir;  gerçek saha projelerinde
            #  tahrik hükmünü belirleyen TEK başat girdi budur.
            A(
                "acil_frenleme_a",
                "Acil frenleme yavaşlaması  ( a )",
                "m/s²",
                "sayi",
                None,
                ACIL_FRENLEME_ASGARI,
                kaynak=KATALOG,
                sozlesme=MUK,
                gelismis=True,
                bilgi=(
                    "a — acil duruşta kabinin yavaşlaması. Tahrik yeteneğinde halat kuvvetlerini "
                    "belirleyen başat girdidir. Varsayılan 0,5 m/s² STANDARDIN TABANIDIR ( m.5.11.2.2.2 "
                    "); makinenin gerçek fren yavaşlaması biliniyorsa imalatçı değerini girin — büyük a "
                    "tahriki zorlaştırır."
                ),
            ),
            A(
                "aski_kaciklik_y",
                "Askı noktasının y kaçıklığı  ( ys )",
                "mm",
                "sayi",
                None,
                0,
                kaynak=CIZIM,
                sozlesme=MUK,
                formda=False,
                isaretli=True,
                bilgi=(
                    "ys — askı noktasının, rayları birleştiren doğrultuda ray ekseninden kaçıklığı. Kabin"
                    " kendi askı noktasının tam altındaysa yc ile ys eşittir ve boş kabinin momenti "
                    "sıfırlanır."
                ),
            ),
            #  D2 · Ds BOŞSA ÇİZİMDEN:  çizilen kasnakların ortalaması ve en küçüğü.
            A(
                "saptirma_kasnak_capi",
                "D2 — saptırma kasnaklarının ORTALAMA çapı  ( boşsa çizimden )",
                "mm",
                "sayi",
                None,
                None,
                kaynak=CIZIM,
                sozlesme=MUK,
                formda=False,
                bolen=True,
                cizimden="Boşsa çizimden:  çizilen kasnakların ortalaması.",
                bilgi=(
                    "D2 — tahrik kasnağı HARİÇ bütün kasnakların ORTALAMA çapı. Halatın bükülme şiddeti "
                    "katsayısı Kp = (D1/D2)⁴ bundan çıkar."
                ),
            ),
            #  Ds — EN KÜÇÜK kasnak çapı.  Sf formülündeki Kp = (Dt/Dp)⁴ ORTALAMA
            #  bükülme şiddetini temsil eder;  EN 81-20 m.5.5.2.1'in D/dr ≥ 40 sınırı
            #  ise HER kasnak için ayrı ayrı geçerlidir — ortalama sınırı geçse bile
            #  tek bir küçük kasnak geçemiyor olabilir.  Boş bırakılırsa ortalama çap
            #  kullanılır ( eski davranış ).
            A(
                "saptirma_kasnak_min_capi",
                "Ds — saptırma kasnaklarının EN KÜÇÜK çapı  ( boşsa çizimden )",
                "mm",
                "sayi",
                None,
                None,
                kaynak=CIZIM,
                sozlesme=MUK,
                formda=False,
                opsiyonel=True,
                cizimden="Boşsa çizimden:  çizilen kasnakların en küçüğü.",
                bilgi=(
                    "Ds — aynı kasnakların EN KÜÇÜĞÜNÜN çapı. D/d ≥ 40 sınırı her kasnak için ayrı "
                    "geçerlidir."
                ),
            ),
            A(
                "aski_halat_boyu",
                "Askı halatının kabin tarafındaki boyu  ( kabin en alt durakta )",
                "m",
                "sayi",
                None,
                None,
                kaynak=CIZIM,
                sozlesme=MUK,
                pozitif=True,  # 0 anlamsız ( 13 Eki )
                formda=False,
                opsiyonel=True,
                bilgi=(
                    "Bir halatın tahrik kasnağından kabine;  2:1'de kabin kasnaklarının altından "
                    "geçip kuyu tavanındaki bağlantıya kadar boyu. Kabin tarafındaki halat kütlesi Gh "
                    "buradan ( motor, kaide, halat güvenliği ).  Hesap eskiden kuyu boyu − yığın + 5 m "
                    "diye tahmin ediyordu."
                ),
            ),
            A(
                "kasnak_kabin_adedi",
                "Kabinle hareket eden kasnak sayısı",
                "adet",
                "sayi",
                None,
                None,
                kaynak=CIZIM,
                sozlesme=MUK,
                formda=False,
                tam_sayi=True,
                opsiyonel=True,
                bilgi="iPcar — tahrikte ataleti sayılan kabin kasnakları ( 2:1'de iki, 1:1'de yok ).",
            ),
            A(
                "kasnak_agirlik_adedi",
                "Karşı ağırlıkla hareket eden kasnak sayısı",
                "adet",
                "sayi",
                None,
                None,
                kaynak=CIZIM,
                sozlesme=MUK,
                formda=False,
                tam_sayi=True,
                opsiyonel=True,
                bilgi="iPcwt — tahrikte ataleti sayılan karşı ağırlık kasnakları.",
            ),
            A(
                "saptirma_agirlik_capi",
                "Karşı ağırlık tarafındaki saptırma kasnağının çapı",
                "mm",
                "sayi",
                None,
                None,
                kaynak=CIZIM,
                sozlesme=MUK,
                formda=False,
                opsiyonel=True,
                bilgi=(
                    "Makine dairesinde karşı ağırlık halatını saptıran sabit kasnak ( yoksa 0 ). "
                    "Tahrikte ataleti mDP olarak ağırlık tarafına girer ( EN 81-50 m.5.11.2.2, koşul II "
                    ")."
                ),
            ),
        ),
    ),
    # ═══ MAKINE ════════════════════════════════════════════════════════════
    (
        "Makine",
        (
            #  Makine tipi motor verimini belirler;  ofisin tablosu
            #  ( motor/ortak/ofis.py ) dişlisiz makinede 0,85, dişlide 0,50 der.
            A(
                "makine_tipi",
                "Makine tipi",
                "—",
                "secim",
                tuple(ofis.MAKINE_VERIMLERI),
                "Dişlisiz",
                kaynak=GIRDI,
                sozlesme=MUK,
                bilgi=(
                    "Dişlisiz mi dişli mi. Verim girilmediğinde ofisin bu tipe ait varsayılan verimi "
                    "kullanılır."
                ),
            ),
            A(
                "motor_gucu",
                "Motor gücü",
                "kW",
                "sayi",
                None,
                4.9,
                kaynak=KATALOG,
                sozlesme=MUK,
                bilgi=(
                    "Seçilen makinenin katalog gücü. Program hesapladığı gücü bununla karşılaştırır; "
                    "küçükse bölüm uygun çıkmaz."
                ),
            ),
            A(
                "makine_agirligi",
                "Makine - motor ağırlığı  ( Gm )",
                "kg",
                "sayi",
                None,
                300,
                kaynak=KATALOG,
                sozlesme=MUK,
                pozitif=True,  # 0 anlamsız ( 13 Eki )
                bilgi=(
                    "Gm — makine ve motorun katalogdaki ağırlığı. Makine kaidesine ve kuyu üstüne gelen "
                    "yüke girer;  makine dairesizde raylara da biner — makinenin şasesi varsa ağırlığını "
                    "buna katın."
                ),
            ),
            #  C ( sap. kasnak yükü ) ve D ( makine yatak yükü ) KALDIRILDI.
            #  İkisi de YALNIZ sarılma açısını türetmek için vardı:
            #      B = H − C + D ,  α = 180° − arctan( ( Ra − 2·R1 ) / B )
            #  α artık doğrudan beyan ediliyor ( bkz. "sarilma_acisi" ), o yüzden
            #  bu iki ölçü hiçbir sonuca girmiyordu — formda durup kullanıcıyı
            #  oyalıyorlardı.  Referans proje de açıyı doğrudan sorar ve bu ölçüleri hiç
            #  istemez.
            A(
                "tahrik_kasnak_capi",
                "D1 ( tahrik kasnağı çapı )",
                "mm",
                "sayi",
                None,
                240,
                kaynak=KATALOG,
                sozlesme=MUK,
                pozitif=True,
                bolen=True,
                bilgi=(
                    "D1 — halatın üzerinden geçtiği tahrik kasnağının bölüm dairesi çapı. D1 / halat çapı"
                    " oranı en az 40 olmalıdır."
                ),
            ),
            #  BİR RAYA DÜŞEN MAKİNE YÜKÜ SORULMAZ, ÇİZİMDEN BULUNUR.  "Bina yapısına"
            #  seçildiğinde hesaba girmez;  "Kılavuz raylara" seçildiğinde kirişler
            #  iki karşı ağırlık rayına oturur ve yük ( makine + kasnak + ağırlık halat
            #  bağlantısı ) kaldıraçla bölünür;  kabin tarafının halat bağlantısı kendi
            #  kabin rayındadır ( bkz. mukavemet._ray_askilari — 14 Eki, referans proje ve
            #  LiftDesigner 4815-6 ).  Eskiden ( Gm + Tst ) dört raya eşit bölünüyordu.
            #  İmalatçının asimetrik değeri için ayrı bir kutu da vardı;  kaldırıldı.
            A(
                "makine_tst",
                "Tst — makinenin azami kasnak statik yükü  ( imalatçı )",
                "kg",
                "sayi",
                None,
                None,
                kaynak=KATALOG,
                sozlesme=MUK,
                opsiyonel=True,
                bilgi=(
                    "Makinenin taşıyabileceği en büyük kasnak statik yükü ( imalatçı verisi ). Program "
                    "hesapladığı statik yükü bununla karşılaştırır."
                ),
            ),
            #  Tst — SEÇİLEN makinenin tahrik kasnağına izin verdiği azami STATİK yük
            #  ( imalatçı kataloğu ).  Motor gücü "UYGUN" çıkıp kasnak yükü aşılmış bir
            #  makine seçilebiliyordu:  hiçbir şey bakmıyordu.  Boş bırakılırsa kontrol
            #  yapılmaz ve pafta bunu açıkça yazar.
            #  ── MAKİNE YÜKÜNÜN YOLU  ( TS EN 81-20 m.5.7.2.3.7 ) ──────────────
            #  "If the machine or rope suspensions are FIXED TO THE GUIDE RAILS,
            #   additional load cases according to the Table 13 shall be considered."
            #  m.5.2.1.8.4 aynı durumu kuyu tabanı için de anar:  "...load on traction
            #  sheave due to rebound WHEN MACHINE ON RAILS".
            #
            #  Makine dairesiz ( MRL ) tesiste makine kuyunun üstündedir ve yükü ya
            #  RAYLARA ya da BİNA YAPISINA iner.  Standart makinenin nereye
            #  oturabileceğine dair kapalı bir liste vermez — m.5.2.1.8.1 "yapı
            #  taşıyacak, ayrıntısı ulusal yapı yönetmeliğinde" der.  Hesabı
            #  değiştiren TEK ayrım, yükün asansörün KENDİ parçasına ( raya ) değip
            #  değmediğidir.
            #
            #  KİRİŞ TEK BAŞINA CEVAP DEĞİLDİR:  makinenin altındaki platformun
            #  uçları raylara cıvatalıysa yük yine raya iner — "Kılavuz raylara".
            #
            #  ONAY KUTUSU DEĞİL, AÇIK SEÇİM.  İşaretsiz bir kutu SESSİZ VARSAYIMDIR:
            #  kullanıcı dokunmadığında program onun adına "bina yapısına" diye karar
            #  vermiş oluyordu ve bu yalnız paftadaki uyarı satırında görünüyordu.
            #  Seçim olarak sorulunca hangi yolun kabul edildiği HESAP SATIRI olur.
            #  ( Eski projeler True/'EVET' taşır;  MT.makine_raya_mi ikisini de anlar. )
            #  KARAR 3 ( 29 Eyl ):  varsayılan raylara — çizim makine kirişlerini
            #  karşı ağırlık raylarına oturtur ( referans proje de öyle ).  "Bina
            #  yapısına" ( duvardan duvara kiriş ) yandaki ağırlıkta 14 Eki'den beri
            #  çizilir ( LiftDesigner 1250 KG );  önce çizim duruyordu.
            A(
                "makine_raya_biniyor",
                "Makine yükünün yolu",
                "—",
                "secim",
                mukavemet_tablolari.MAKINE_YUK_YOLU,
                mukavemet_tablolari.MAKINE_YUK_YOLU[1],
                kaynak=GIRDI,
                sozlesme=MUK,
                yerlesim="mrl",
                bilgi=(
                    "Makine ağırlığı ve kasnak yükü nereye iniyor. 'Kılavuz raylara':  kirişler iki karşı "
                    "ağırlık rayına oturur, yük kaldıraçla bu raylara bölünür ve rayların yardımcı "
                    "donanım kalemine ( MY ) eklenir. 'Bina yapısına':  makine duvardan duvara iki "
                    "kirişe oturur ( yandaki ağırlıkta kuyunun genişliğince ), yük binaya gider."
                ),
            ),
            #  PROJENİN MAKİNESİNE AİT VERİM.  Ofis değeri makine tipine göre tektir
            #  ( dişlisiz · dişli ),  ama her projenin makinesi başkadır ve
            #  imalatçının verdiği verim ondan ayrılabilir.  Tek projenin verimi için
            #  Sabitler'deki ofis değerini değiştirmek BÜTÜN projeleri değiştirirdi.
            #  Boşsa makine tipinden ofis değeri kullanılır ( bkz. sistem_verimi ).
            #  Anlamı ofis değeriyle AYNIDIR:  toplam sistem verimi, askı kaybı dâhil.
            A(
                "makine_verimi",
                "Toplam sistem verimi η  ( imalatçı — boşsa ofis değeri )",
                "—",
                "sayi",
                None,
                None,
                kaynak=KATALOG,
                sozlesme=MUK,
                gelismis=True,
                opsiyonel=True,
                azami=1,
                bilgi=(
                    "η — askı ( palanga ) kaybı DÂHİL toplam sistem verimi. İmalatçının katalog değeri; "
                    "boş bırakılırsa makine tipine göre ofis değeri kullanılır."
                ),
            ),
            #  YAN YATAK = MAKİNENİN ALTINDAKİ KİRİŞ.  Makine dairesinde kaidenin
            #  yatay kirişidir;  makine dairesiz ( MRL ) tesiste makine kuyu üstünde
            #  doğrudan bu NPU kirişlere oturur ( kolon yoktur ).  İki yerleşimde de
            #  sorulur ve bölüm 2'de eğilmeye göre denetlenir.  Varsayılan NPU 140:
            #  ofisin sahada gördüğü kiriş ( kullanıcı kararı;  örnek projede 120 ).
            A(
                "yan_yatak",
                "F  ( yan yatak — makine kirişi ölçüsü )",
                "—",
                "secim",
                mukavemet_tablolari.NPU_OLCULERI,
                140,
                kaynak=GIRDI,
                sozlesme=MUK,
                gelismis=True,
                bilgi=(
                    "Makinenin üzerine oturduğu yatay kirişin NPU ölçüsü. Eğilme gerilmesi kontrolüne girer."
                ),
            ),
            #  KİRİŞİN AÇIKLIĞI ÇİZİMDEN ( 29 Eyl, kullanıcı kararı ):  makine
            #  dairesinde kaide halatlara ortalı ve makineyi sarar, açıklığı buradan;
            #  makine dairesizde kirişler karşı ağırlık raylarına oturur ( DBGW ).
            #  Varsayılan 1.400 yalnız hesap motoru doğrudan çağrıldığında ( hesap
            #  programının kendi referans testleri );  programda çizimden gelmezse boş
            #  kalır ve bölüm 2 HESAP EKSİK der ( sayı uydurulmaz ).
            A(
                "yan_yatak_boyu",
                "Yan yatak ( makine kirişi ) boyu",
                "mm",
                "sayi",
                None,
                1400,
                kaynak=CIZIM,
                sozlesme=MUK,
                formda=False,
                pozitif=True,
                bolen=True,
                opsiyonel=True,
                bilgi=(
                    "L — makine kirişinin mesnetleri arasındaki açıklık:  makine dairesinde kaidenin "
                    "dikine kirişleri arası ( kaide halatlara ortalı, makineyi sarar ), makine "
                    "dairesizde karşı ağırlık rayları arası ( DBGW )."
                ),
            ),
            A(
                "makine_yuku_x",
                "Makine yükünün kiriş mesnedine uzaklığı  ( X )",
                "mm",
                "sayi",
                None,
                None,
                kaynak=CIZIM,
                sozlesme=MUK,
                formda=False,
                opsiyonel=True,
                bilgi=(
                    "X — tahrik kasnağının kiriş boyunca mesnetten uzaklığı:  makine dairesizde "
                    "kirişler karşı ağırlık raylarına oturur, makine dairesinde kaidenin yan "
                    "yataklarıdır. Hesap eskiden L − 335 alıyordu."
                ),
            ),
            #  Makine dairesizde ağırlık tarafının halat bağlantısı da kirişlerin
            #  üstündedir ( kuyu_ustu ):  ağırlık raylarının mesnet tepkileri ( bölüm
            #  7 · 8 · 9 ) yükün yerinden kaldıraçla bulunur.  Yoksa bağlantı kasnağın
            #  hizasında ( X ) sayılır.
            A(
                "agirlik_baglanti_x",
                "Ağırlık halat bağlantısının kiriş mesnedine uzaklığı  ( Xh )",
                "mm",
                "sayi",
                None,
                None,
                kaynak=CIZIM,
                sozlesme=MUK,
                formda=False,
                opsiyonel=True,
                bilgi=(
                    "Xh — makine dairesizde ağırlık tarafının halat bağlantısının makine kirişi "
                    "boyunca mesnetten uzaklığı:  ağırlık raylarına binen yük kaldıraçla bölünür."
                ),
            ),
            A(
                "makine_saptirma_capi",
                "Saptırma kasnağı çapı  ( makine dairesinde, gerekirse )",
                "mm",
                "sayi",
                None,
                400,
                kaynak=KATALOG,
                sozlesme=CIZ,
                gelismis=True,
                yerlesim="daireli",
                bilgi=(
                    "Makine dairesinde karşı ağırlık halatı tahrik kasnağının öbür teğetinden daha "
                    "dışarıda inmeliyse saptırma kasnağı çizilir;  o zaman bu çapta.  Çizildiyse hesabın "
                    "D2 ortalamasına da girer."
                ),
            ),
            A(
                "acil_pano_yani",
                "Acil kurtarma panosunun yanı  ( makine dairesiz )",
                "—",
                "secim",
                ("Sol", "Sağ"),
                "Sol",
                kaynak=GIRDI,
                sozlesme=CIZ,
                gelismis=True,
                yerlesim="mrl",
                bilgi=(
                    "Makine dairesizde acil kurtarma panosu en üst kattaki kat kapısının bu yanında durur."
                ),
            ),
            #  7 Ara ( kullanıcı onayı ):  TK EOX gibi halat düzlemi ağırlık ekseninden
            #  geçen makine dairesizlerde ağırlık halat bağlantısı gövdenin altına
            #  düşüyordu — gövde hep ağırlık eksenine bakan yandaydı.
            A(
                "makine_govde_yonu",
                "Makinenin yeri  ( makine dairesiz — tahrik kasnağına göre )",
                "—",
                "secim",
                ("Otomatik", "Kasnağın önünde", "Kasnağın arkasında"),
                "Otomatik",
                kaynak=GIRDI,
                sozlesme=CIZ,
                gelismis=True,
                yerlesim="mrl",
                bilgi=(
                    "Yandaki karşı ağırlıkta makine gövdesi tahrik kasnağının hangi yanında:  önünde ( kapıya"
                    " doğru ) ya da arkasında.  Otomatik:  ağırlık eksenine bakan yan;  orası halat "
                    "bağlantısına, regülatöre biniyor ya da kuyudan / şaseden taşıyorsa öbür yan."
                ),
            ),
        ),
    ),
    # ═══ MAKINE DAIRESI ════════════════════════════════════════════════════
    (
        "Makine dairesi",
        (
            A(
                "mk_uzunluk",
                "Makine dairesi uzunluğu",
                "mm",
                "sayi",
                None,
                None,
                kaynak=GIRDI,
                sozlesme=ELK,
                proje_geneli=True,
                yerlesim="daireli",
                bilgi="Makine dairesinin plandaki uzunluğu. Makine dairesi aydınlatmasına girer.",
            ),
            A(
                "mk_genislik",
                "Makine dairesi genişliği",
                "mm",
                "sayi",
                None,
                None,
                kaynak=GIRDI,
                sozlesme=ELK,
                proje_geneli=True,
                yerlesim="daireli",
                bilgi="Makine dairesinin plandaki genişliği.",
            ),
            #  TABLİYE BETON YÜKSEKLİĞİ  —  makine dairesinin ZEMİNİNDEN kuyunun
            #  üstündeki betonun ( makinenin oturduğu tabliyenin ) üstüne yükseklik:
            #  kuyu makine dairesine bu kadar taşar ( LiftDesigner'ın makine dairesi
            #  kesiti:  1.200;  betonun kalınlığı ayrıca 120 ).  Ofisin mukavemet
            #  Excel'inde adı "Kaide Yüksekliği" ( 750 ) ve son kat "en üst durak
            #  yüksekliği + kaide − 200" diye girilir.  Programda son kat zaten kuyu
            #  tavanına ölçülür:  tabliye ray ve regülatör halatı boyuna AYRICA
            #  EKLENMEZ ( 5 Eki'ye kadar "tabliye − 200" ekleniyordu — bir kez daha
            #  sayılıyordu;  çizim de onu kuyu tavanının üstünde 1.200 kalın beton
            #  sanıyordu ).  Yalnız makine daireli tesiste sorulur;  odanın kesitini
            #  ve makinenin başındaki temiz yüksekliği belirler ( çizim ).
            A(
                "tabliye_yuksekligi",
                "Tabliye beton yüksekliği",
                "mm",
                "sayi",
                None,
                1200,
                kaynak=GIRDI,
                sozlesme=MUK,
                yerlesim="daireli",
                kip=OLCU,
                bilgi=(
                    "Makine dairesinin zemininden kuyunun üstündeki beton tabliyenin ( makinenin "
                    "oturduğu yerin ) üstüne yükseklik — kuyunun makine dairesine taşan kısmı. "
                    "Betonun kalınlığı değildir. Zemin tabliyeyle aynı hizadaysa 0. Yalnız makine "
                    "daireli projede sorulur."
                ),
            ),
            #  Kotla girişte tabliye MD zemininin kotundan türer:  tabliyenin üstü
            #  ( kuyu tavanı + tavan döşemesi kalınlığı ) − MD zemini.  Bir asansörün
            #  alanıdır ( bugünkü tabliye gibi );  bina kat listesiyle binaya taşınır
            #  ( KOT_PLANI 2.2 c ).
            A(
                "md_zemini_kotu",
                "Makine dairesi zemini kotu",
                "m",
                "sayi",
                None,
                None,
                kaynak=KURAL,
                sozlesme=CIZ,
                yerlesim="daireli",
                isaretli=True,
                opsiyonel=True,
                kip=KOT,
                bilgi=(
                    "Makine dairesinin bitmiş zemin kotu. Tabliye beton yüksekliği bu kottan tabliyenin "
                    "üstüne ( kuyu tavanı + tavan döşemesi kalınlığı ) ölçülür; boşsa tabliye 1.200 "
                    "alınır. Yalnız kotla girişte ve makine daireli projede sorulur."
                ),
            ),
            A(
                "md_yukseklik",
                "Makine dairesi iç yüksekliği",
                "mm",
                "sayi",
                None,
                3500,
                kaynak=GIRDI,
                sozlesme=CIZ,
                gelismis=True,
                proje_geneli=True,
                yerlesim="daireli",
                bilgi=(
                    "Döşemeden tavana temiz yükseklik;  TS EN 81-20 m.5.2.6.3.2 çalışma alanlarında en az"
                    " 2.100 mm."
                ),
            ),
            #  ── MAKİNE DAİRESİ ( proje geneli:  oda binaya aittir ) ────────────
            A(
                "md_duvar",
                "Makine dairesi duvar kalınlığı",
                "mm",
                "sayi",
                None,
                200,
                kaynak=GIRDI,
                sozlesme=CIZ,
                gelismis=True,
                proje_geneli=True,
                yerlesim="daireli",
                bilgi="Makine dairesi duvarlarının kalınlığı.",
            ),
            A(
                "md_x",
                "Makine dairesinin kuyuya göre yeri — x  ( boşsa ortalı )",
                "mm",
                "sayi",
                None,
                None,
                kaynak=KURAL,
                sozlesme=CIZ,
                isaretli=True,  # konum kayması:  iki yöne de ( köprü öyle okur )
                gelismis=True,
                proje_geneli=True,
                yerlesim="daireli",
                bilgi=(
                    "Odanın sol iç yüzünün kuyunun sol iç yüzüne göre yeri ( sola − ).  Boşsa oda kuyunun"
                    " dış genişliğine ortalanır."
                ),
            ),
            A(
                "md_y",
                "Makine dairesinin kuyuya göre yeri — y  ( boşsa ön duvarla hizalı )",
                "mm",
                "sayi",
                None,
                None,
                kaynak=KURAL,
                sozlesme=CIZ,
                isaretli=True,  # konum kayması:  iki yöne de ( köprü öyle okur )
                gelismis=True,
                proje_geneli=True,
                yerlesim="daireli",
                bilgi=(
                    "Odanın ön iç yüzünün kuyunun ön iç yüzüne göre yeri ( öne − ).  Boşsa odanın önü "
                    "kuyunun ön duvarının dış yüzüyle hizalıdır."
                ),
            ),
            A(
                "md_kapi_duvar",
                "Makine dairesi kapısının duvarı",
                "—",
                "secim",
                ("Ön", "Arka", "Sol", "Sağ"),
                "Arka",
                kaynak=GIRDI,
                sozlesme=CIZ,
                gelismis=True,
                proje_geneli=True,
                yerlesim="daireli",
                bilgi="Kapının açıldığı duvar.",
            ),
            A(
                "md_kapi_konum",
                "Makine dairesi kapısının köşeden uzaklığı",
                "mm",
                "sayi",
                None,
                300,
                kaynak=GIRDI,
                sozlesme=CIZ,
                gelismis=True,
                proje_geneli=True,
                yerlesim="daireli",
                bilgi="Kapının bulunduğu duvarın sol ( ön ) iç köşesinden kapı boşluğuna.",
            ),
            A(
                "md_kapi_genislik",
                "Makine dairesi kapısı genişliği",
                "mm",
                "sayi",
                None,
                800,
                kaynak=GIRDI,
                sozlesme=CIZ,
                gelismis=True,
                proje_geneli=True,
                yerlesim="daireli",
                bilgi="TS EN 81-20 m.5.2.3.2 a:  en az 600 mm.",
            ),
            A(
                "md_kapi_yukseklik",
                "Makine dairesi kapısı yüksekliği",
                "mm",
                "sayi",
                None,
                2000,
                kaynak=GIRDI,
                sozlesme=CIZ,
                gelismis=True,
                proje_geneli=True,
                yerlesim="daireli",
                bilgi="TS EN 81-20 m.5.2.3.2 a:  en az 1.800 mm.",
            ),
            A(
                "md_pano_duvar",
                "Kumanda panosunun duvarı",
                "—",
                "secim",
                ("Ön", "Arka", "Sol", "Sağ"),
                "Sağ",
                kaynak=GIRDI,
                sozlesme=CIZ,
                gelismis=True,
                proje_geneli=True,
                yerlesim="daireli",
                bilgi="Kumanda panosunun durduğu duvar.",
            ),
            A(
                "sase_yuksekligi",
                "Şase yüksekliği",
                "mm",
                "sayi",
                None,
                1100,
                kaynak=GIRDI,
                sozlesme=MUK,
                gelismis=True,
                yerlesim="daireli",
                pozitif=True,
                bilgi=(
                    "Makine kaidesinin kolonlarının ( dikine kirişlerin ) boyu. Burkulma narinliği bu "
                    "boydan hesaplanır."
                ),
            ),
            #  PROFİL TİPİ SORULMAZ:  tablo yalnız NPU tanır ve seçim kutusunun tek
            #  seçeneği vardı.  Pafta profili "NPU <ölçü>" diye kendisi yazar.
            A(
                "dikine_kiris",
                "E  ( dikine kiriş ölçüsü )",
                "—",
                "secim",
                mukavemet_tablolari.NPU_OLCULERI,
                120,
                kaynak=GIRDI,
                sozlesme=MUK,
                gelismis=True,
                yerlesim="daireli",
                bilgi="Makine kaidesini taşıyan düşey kolonun NPU ölçüsü. Burkulma kontrolüne girer.",
            ),
        ),
    ),
    # ═══ TAMPONLAR ═════════════════════════════════════════════════════════
    (
        "Tamponlar",
        (
            #  TİP, KONTROLÜN KENDİSİNİ SEÇER.  TS EN 81-20 m.5.8.1 tamponları üçe
            #  ayırır ve her birine başka bir kural bağlar ( strok formülü, hız
            #  sınırı );  tip sorulmadan bu kuralların hiçbiri denetlenemiyordu.
            #  Ofis poliüretan kullanıyor, varsayılan odur.
            A(
                "tampon_tipi",
                "Tampon tipi",
                "—",
                "secim",
                mukavemet_tablolari.TAMPON_TIPLERI_ADLARI,
                mukavemet_tablolari.TAMPON_TIPLERI_ADLARI[1],
                kaynak=GIRDI,
                sozlesme=MUK,
                gelismis=True,
                bilgi=(
                    "Tamponun cinsi. Her tipin strok kuralı ayrıdır: lineer ( yaylı ), lineer olmayan ( "
                    "poliüretan ) ve enerji yutmalı ( hidrolik )."
                ),
            ),
            #  ADET, KUYU TABANINA DÜŞEN KUVVETİ BÖLER.  m.5.2.1.8.5 kuvveti
            #  "evenly distributed between the total number of car buffers" der:
            #  toplam 4·gn·(P+Q)'dur ama döşemenin TAŞIYACAĞI şey tampon BAŞINA
            #  düşendir.
            #  Tam sayı ve bölen:  0 ya da 1,5 eskiden sessizce 1 sayılıyordu ( 4 Eki ).
            A(
                "kabin_tampon_adedi",
                "Kabin tamponu adedi",
                "adet",
                "sayi",
                None,
                1,
                kaynak=GIRDI,
                sozlesme=MUK,
                gelismis=True,
                tam_sayi=True,
                bolen=True,
                bilgi=(
                    "Kabinin altındaki tampon sayısı. Kuyu tabanına gelen toplam kuvvet bu sayıya "
                    "bölünerek bir tampon altına düşen yük bulunur.  Çizim 1 ya da 2 tampon çizer."
                ),
            ),
            A(
                "kabin_tampon_arasi",
                "Kabin tamponları arası  ( iki tamponda )",
                "mm",
                "sayi",
                None,
                None,
                kaynak=GIRDI,
                sozlesme=CIZ,
                gelismis=True,
                bilgi=(
                    "İki kabin tamponunun eksenleri arası.  Tamponlar kabin rayı ekseninde, kabinin "
                    "ortasına simetrik çizilir.  Tek tamponda boş kalır."
                ),
            ),
            A(
                "agirlik_tampon_adedi",
                "Ağırlık tamponu adedi",
                "adet",
                "sayi",
                None,
                1,
                kaynak=GIRDI,
                sozlesme=MUK,
                gelismis=True,
                tam_sayi=True,
                bolen=True,
                bilgi="Karşı ağırlığın altındaki tampon sayısı.  Çizim 1 ya da 2 tampon çizer.",
            ),
            A(
                "agirlik_tampon_arasi",
                "Ağırlık tamponları arası  ( iki tamponda )",
                "mm",
                "sayi",
                None,
                None,
                kaynak=GIRDI,
                sozlesme=CIZ,
                gelismis=True,
                bilgi=(
                    "İki ağırlık tamponunun eksenleri arası.  Tamponlar ağırlığın boyunca, ortasına "
                    "simetrik çizilir.  Tek tamponda boş kalır."
                ),
            ),
            A(
                "kabin_tampon_boyu",
                "Kabin tamponu uzunluğu",
                "mm",
                "sayi",
                None,
                #  BOŞSA TİPTEN VE HIZDAN ( 28 Eki ):  eskiden her tipte 100 mm —
                #  1,6 m/s hidrolikte 173 mm'lik strok 100 mm'lik tampona sığmıyor,
                #  asansör reddediliyordu ( mukavemet_tablolari.tampon_kural_boyu )
                None,
                kaynak=KATALOG,
                sozlesme=MUK,
                opsiyonel=True,  # boşsa tipten ve hızdan;  kurulamazsa tamamla'nın iletisi
                pozitif=True,  # 0'da strok kuralı kurulamıyor, hesap çöküyordu ( 17 Eki )
                gelismis=True,
                bilgi=(
                    "Tamponun kendi boyu ( ezilmemiş hâlde ).  Boşsa:  hidrolikte gereken stroku "
                    "karşılayan en küçük YH modelinin boyu ( 1,6 m/s → YH52/175, 540 mm ), "
                    "poliüretanda 100 mm, yaylıda strok 100 mm'ye sığdıkça 100 mm.  Kullandığınız "
                    "tamponun boyu farklıysa onu yazın."
                ),
            ),
            #  STROK BOŞSA TİPTEN VE HIZDAN ( 16 Eki, kullanıcı kararı ):  eskiden
            #  hızdan bağımsız 90 mm varsayılandı — 1,6 m/s hidrolikte çizim kuyu
            #  dibini 90 mm'yle kuruyor, hesap aynı tamponu "en az 173 mm" diye
            #  reddediyordu.  Kural hesabın denetlediği bağıntının kendisidir
            #  ( mukavemet_tablolari.tampon_kural_stroku );  kayıtlı projede yazılı
            #  sayı olduğu gibi kalır.
            A(
                "kabin_tampon_ezilme",
                "Kabin tamponu ezilme miktarı  ( strok — boşsa tipten ve hızdan )",
                "mm",
                "sayi",
                None,
                None,
                kaynak=KURAL,
                sozlesme=MUK,
                opsiyonel=True,  # boşsa kuraldan;  kuralın girdileri ( tip, hız, boy ) ayrıca doğrulanır
                pozitif=True,  # 0 anlamsız ( 13 Eki )
                gelismis=True,
                bilgi=(
                    "Tamponun tam ezildiğinde kısalacağı miktar ( stroku );  kabinin en alçak konumu "
                    "bununla bulunur.  Boşsa standardın en küçüğü:  yaylıda 0,135·v² ( en az 65 mm ), "
                    "hidrolikte 0,0674·v², poliüretanda kurulu boyun %90'ı.  Katalogdaki strok "
                    "büyükse onu yazın."
                ),
            ),
            A(
                "kabin_carpma_arasi",
                "Kabin tamponu - çarpma plakası arası",
                "mm",
                "sayi",
                None,
                150,
                kaynak=GIRDI,
                sozlesme=MUK,
                gelismis=True,
                bilgi=(
                    "Tamponun üst yüzü ile kabinin altındaki çarpma plakası arasındaki boşluk ( kabin en "
                    "alt durakta iken )."
                ),
            ),
            A(
                "agirlik_tampon_baba",
                "Ağırlık tamponu baba yüksekliği",
                "mm",
                "sayi",
                None,
                300,
                kaynak=GIRDI,
                sozlesme=MUK,
                bilgi="Karşı ağırlık tamponunun beton babasının yüksekliği.",
            ),
            A(
                "agirlik_tampon_boyu",
                "Ağırlık tamponu uzunluğu  ( boşsa kabin tamponununki )",
                "mm",
                "sayi",
                None,
                None,
                kaynak=KURAL,
                sozlesme=CIZ,
                gelismis=True,
                bilgi=(
                    "Karşı ağırlık tamponunun serbest boyu ( kaideden tepesine ).  Düşey kesitlerde "
                    "ağırlık tamponu bu boyda çizilir."
                ),
            ),
            A(
                "agirlik_tampon_ezilme",
                "Ağırlık tamponu ezilme miktarı  ( strok — boşsa tipten ve hızdan )",
                "mm",
                "sayi",
                None,
                None,
                kaynak=KURAL,
                sozlesme=MUK,
                opsiyonel=True,  # boşsa kuraldan;  kuralın girdileri ( tip, hız, boy ) ayrıca doğrulanır
                pozitif=True,  # 0 anlamsız ( 13 Eki )
                gelismis=True,
                bilgi=(
                    "Karşı ağırlık tamponunun ezilme miktarı ( stroku ).  Karşı ağırlığın en üst "
                    "konumu, yani kabinin en yükseğe çıktığı yer bununla bulunur.  Boşsa kabin "
                    "tamponunun kuralıyla ( aynı tip ve hız;  poliüretanda bu tamponun boyunun %90'ı )."
                ),
            ),
            A(
                "agirlik_carpma_arasi",
                "Ağırlık tamponu - çarpma plakası arası",
                "mm",
                "sayi",
                None,
                150,
                kaynak=GIRDI,
                sozlesme=MUK,
                gelismis=True,
                bilgi="Karşı ağırlık tamponu ile ağırlığın çarpma plakası arasındaki boşluk.",
            ),
            #  BOŞSA ÇİZİMDEN:  kuyu dibi zinciri ( kuyu dibi − tampon − çarpma arası
            #  − kabinin şase altı ).
            A(
                "kabin_tampon_baba",
                "Kabin tamponu baba yüksekliği  ( boşsa çizimden )",
                "mm",
                "sayi",
                None,
                None,
                kaynak=CIZIM,
                sozlesme=MUK,
                formda=False,
                cizimden="Boşsa çizimden:  kuyu dibi − tampon − çarpma arası − kabinin şase altı.",
                bilgi=(
                    "Tamponun üzerinde durduğu beton babanın yüksekliği ( kuyu tabanından tamponun altına )."
                ),
            ),
        ),
    ),
    # ═══ HIZ REGÜLATÖRÜ ════════════════════════════════════════════════════
    (
        "Hız regülatörü",
        (
            A(
                "regulator_yani",
                "Regülatör halatının yanı",
                "—",
                "secim",
                ("Karşı ağırlığın karşısı", "Sağ", "Sol"),
                "Karşı ağırlığın karşısı",
                kaynak=GIRDI,
                sozlesme=CIZ,
                gelismis=True,
                bilgi=(
                    "Hız regülatörü halatının ve gergi kasnağının hangi kabin rayının yanından indiği.  "
                    'Karşı ağırlık arkadaysa "karşısı" sağ yan sayılır.  "Karşısı" tercihtir:  gergi '
                    "orada sığmıyorsa program öbür kabin rayını dener."
                ),
            ),
            A(
                "regulator_kaciklik",
                "Regülatör halatı – kabin ray ekseni arası  ( arkaya + )",
                "mm",
                "sayi",
                None,
                None,
                kaynak=KURAL,
                sozlesme=CIZ,
                gelismis=True,
                #  Öne eksi:  boşsa kuralı da −280 verebilir ( askı arkadaysa )
                isaretli=True,
                bilgi=(
                    "Regülatör halatının ray ekseninden uzaklığı ( referans proje:  280 arkada ).  Boşsa "
                    "280, askı halatlarının öbür yanında ( kabin halat bağlantısıyla üst üste binmesin );  "
                    "gergi raya ya da tampona çarpıyorsa program çarpmayan en yakın yeri seçer."
                ),
            ),
            #  "halat_arasi" ( Ra ) da KALDIRILDI — o da yalnız α'nın payındaydı
            #  ( A = Ra − 2·R1 ).  Arka ağırlıkta kuyu derinliği − ray-kapı arası −
            #  ağırlık ray-duvar'dan türetiliyordu;  o üç ölçü kendi hesaplarında
            #  duruyor, yalnız bu türetme kalktı.
            A(
                "reg_halat_capi",
                "Regülatör halatı çapı",
                "mm",
                "secim",
                _s(6, 6.5, 8),
                6,
                kaynak=KATALOG,
                sozlesme=MUK,
                gelismis=True,
                pozitif=True,
                bolen=True,
                bilgi=(
                    "Regülatör halatının anma çapı ( EN 12385-5 ). TS EN 81-20 çap için ayrı bir alt "
                    "sınır vermez; kasnak çapına oranı en az 30 olmalıdır ( m.5.6.2.2.1.3 c) )."
                ),
            ),
            A(
                "reg_kasnak_capi",
                "Regülatör kasnak çapı  ( Dreg )",
                "mm",
                "sayi",
                None,
                300,
                kaynak=KATALOG,
                sozlesme=MUK,
                gelismis=True,
                pozitif=True,
                bilgi=(
                    "Dreg — regülatör kasnağının bölüm dairesi çapı. Halat çapına oranı en az 30 "
                    "olmalıdır ( m.5.6.2.2.1.3 )."
                ),
            ),
            A(
                "reg_kanal_acisi",
                "Regülatör kanal açısı",
                "°",
                "sayi",
                None,
                40,
                kaynak=KATALOG,
                sozlesme=MUK,
                gelismis=True,
                bolen=True,
                aci=(1, 179),
                bilgi=(
                    "Regülatör kasnağı kanalının açısı. Halatı çekme kuvvetini belirleyen sürtünme "
                    "buradan çıkar."
                ),
            ),
            #  EŞDEĞER AĞIRLIK:  güncel gergiler kollu ( 15 – 35 kg ağırlık, kol oranıyla
            #  büyütülür ) ya da yaylıdır;  hesaba giren kasnak merkezindeki kuvvettir.
            #  Kollu gergide ağırlığın kendi kütlesi girilirse halat gerilimi düşük,
            #  halat güvenlik katsayısı İYİMSER çıkar ( referans proje:  35 kg kolda 1.030 N
            #  → eşdeğer 105 kg;  35 girilince S = 11,77, doğrusu 8,04 ).
            A(
                "reg_gergi_agirligi",
                "Regülatör gergi ağırlığı — eşdeğer  ( Gra )",
                "kg",
                "sayi",
                None,
                70,
                kaynak=KATALOG,
                sozlesme=MUK,
                pozitif=True,  # 0 anlamsız ( 13 Eki )
                gelismis=True,
                bilgi=(
                    "Gra — gergi kasnağının merkezinde oluşan kuvvet / 9,81. Kollu ya da yaylı gergide "
                    "ağırlığın kendi kütlesini DEĞİL bu eşdeğeri girin ( imalatçı belgesinde yazar ); "
                    "yalnız doğrudan asılı ağırlıkta ikisi aynıdır. Halattaki gerilimi belirler."
                ),
            ),
            #  KATALOG VERİSİ ASKI HALATINDA VARDI, REGÜLATÖRDE YOKTU.  TS 12385-5
            #  tablosu yalnız LİF ÖZLÜ halatları kapsar;  regülatör halatları çoğu
            #  zaman çelik özlüdür ve kopma yükleri belirgin biçimde yüksektir
            #  ( 6 mm:  tablo 23,1 kN — piyasadaki çelik özlü 28 kN ).  Program bu
            #  yüzden UYGUN tasarımları reddedebiliyordu.  Boş bırakılırsa tablo.
            A(
                "reg_halat_birim_kutle",
                "Regülatör halatı 1 m ağırlığı  ( imalatçı — boşsa tablo )",
                "kg/m",
                "sayi",
                None,
                None,
                kaynak=KATALOG,
                sozlesme=MUK,
                gelismis=True,
                opsiyonel=True,
                bilgi="Regülatör halatının metre ağırlığı. Boşsa tablodan alınır.",
            ),
            A(
                "reg_halat_kopma_kN",
                "Regülatör halatı en küçük kopma yükü  ( imalatçı — boşsa tablo )",
                "kN",
                "sayi",
                None,
                None,
                kaynak=KATALOG,
                sozlesme=MUK,
                gelismis=True,
                opsiyonel=True,
                bilgi=(
                    "Regülatör halatının en küçük kopma yükü. Boşsa tablodan alınır; halat güvenlik "
                    "katsayısı en az 8 olmalıdır."
                ),
            ),
            #  TS EN 81-20 m.5.6.2.2.1.1 d):  regülatörün ürettiği çekme kuvveti,
            #  "güvenlik tertibatını devreye sokmak için GEREKENİN İKİ KATI" ile
            #  300 N'un BÜYÜĞÜNDEN az olamaz.  O kuvvet İMALATÇI VERİSİDİR ( halatın
            #  kendi statik gergisinin iki katı DEĞİLDİR ).  Boş bırakılırsa yalnız
            #  300 N sınırı denetlenir ve pafta eksiği açıkça yazar.
            A(
                "guvenlik_devreye_kuvvet",
                "Güv. tertibatını devreye sokma kuvveti  ( imalatçı )",
                "N",
                "sayi",
                None,
                None,
                kaynak=KATALOG,
                sozlesme=MUK,
                gelismis=True,
                opsiyonel=True,
                bilgi=(
                    "Fren bloğunu devreye sokmak için gereken kuvvet ( fren bloğunun tip inceleme "
                    "belgesinde yazar ). Boş bırakılırsa standardın 300 N şartı denetlenir."
                ),
            ),
            #  TS EN 81-20 m.5.6.2.2.1.1 a):  devreye girme hızı beyan hızının en az
            #  %115'i ve tertibat tipine göre belirlenen üst sınırın ALTINDA olmalı.
            #  Değer regülatörün TİP İNCELEME belgesinden gelir.
            A(
                "reg_devreye_hizi",
                "Regülatör devreye girme hızı  ( imalatçı )",
                "m/s",
                "sayi",
                None,
                None,
                kaynak=KATALOG,
                sozlesme=MUK,
                pozitif=True,  # 0 anlamsız ( 13 Eki )
                gelismis=True,
                opsiyonel=True,
                bilgi=(
                    "Regülatörün fren bloğunu tetiklediği hız ( regülatörün etiketinde yazar ). Boşsa "
                    "paftaya standardın izin verdiği aralık yazılır."
                ),
            ),
            A(
                "reg_halat_boyu",
                "Regülatör halatı boyu",
                "m",
                "sayi",
                None,
                None,
                kaynak=CIZIM,
                sozlesme=MUK,
                pozitif=True,  # 0 anlamsız ( 13 Eki )
                formda=False,
                opsiyonel=True,
                bilgi=(
                    "Regülatör kasnağı ile kuyu dibindeki gergi kasnağı arası iki kez ve iki yarım "
                    "sarım. Çizim yoksa ( alt duraktan tavana − 200 ) × 2."
                ),
            ),
        ),
    ),
    # ═══ ELEKTRIK VE TOPRAKLAMA ════════════════════════════════════════════
    (
        "Elektrik ve topraklama",
        (
            #  S1 = 6 mm²:  avan motoru ve ofisin avan Excel'i de 6 kullanır;  eskiden
            #  burada kaynaksız 16 vardı ve aynı asansöre iki proje farklı kesit
            #  veriyordu.  4,9 – 15 kW'lık motorlarda ε ≤ %1,6 ve akım yeter;  daha
            #  büyük motorda yetmezse gerilim düşümü bölümü "kesiti büyütün" der.
            A(
                "kolon_kesit",
                "S1 — Kolon hattı kesiti",
                "mm²",
                "sayi",
                None,
                6,
                kaynak=GIRDI,
                sozlesme=ELK,
                gelismis=True,
                bilgi=(
                    "S1 — panodan asansör tablosuna gelen kolon hattının iletken kesiti. Gerilim düşümü "
                    "ve koruma iletkeni bundan çıkar."
                ),
            ),
            A(
                "makine_kesit",
                "S2 — Makine besleme kesiti",
                "mm²",
                "sayi",
                None,
                6,
                kaynak=GIRDI,
                sozlesme=ELK,
                gelismis=True,
                bilgi="S2 — tablodan makineye giden besleme hattının kesiti.",
            ),
            A(
                "temel_a",
                "Temel uzunluğu",
                "m",
                "sayi",
                None,
                None,
                kaynak=GIRDI,
                sozlesme=ELK,
                proje_geneli=True,
                bilgi=(
                    "Binanın temelinin uzunluğu. Temel topraklamasının eşdeğer direnci temel ALANINDAN "
                    "hesaplanır."
                ),
            ),
            A(
                "temel_b",
                "Temel genişliği",
                "m",
                "sayi",
                None,
                None,
                kaynak=GIRDI,
                sozlesme=ELK,
                proje_geneli=True,
                bilgi="Binanın temelinin genişliği.",
            ),
            A(
                "kablo_tipi_1",
                "1. bükülgen kablo tipi",
                "—",
                "secim",
                mukavemet_tablolari.KABLO_TIPLERI,
                "24 x 0,75",
                kaynak=GIRDI,
                sozlesme=MUK,
                gelismis=True,
                bilgi=(
                    "Kabine inen bükülgen ( gezici ) kablonun tipi. Metre ağırlığı buradan tabloya bakılır."
                ),
            ),
            #  GEZİCİ KABLONUN İMALATÇI AĞIRLIĞI.  Program iki kabloyu tablodan alır
            #  ( 1. tip + kat kapısından türeyen 2. tip ) ve tablo dört kablo tanır;
            #  tek kablolu ya da farklı kesitli bir tesis girilemiyordu ( referans proje
            #  örneği:  tek kablo 0,44 kg/m — tablo 2 × 0,642 = 1,284 kg/m verir ).
            #  MTrav motor gücüne, P'ye ( ray · kuyu tabanı ) ve tahrike girer.
            #  TOPLAMDIR:  bütün gezici kabloların metre ağırlıkları toplanıp yazılır.
            #  Boş bırakılırsa tablo kullanılır.
            A(
                "kablo_birim_kutle",
                "Gezici kabloların toplam 1 m ağırlığı  ( imalatçı — boşsa tablo )",
                "kg/m",
                "sayi",
                None,
                None,
                kaynak=KATALOG,
                sozlesme=MUK,
                gelismis=True,
                opsiyonel=True,
                bilgi="Bütün gezici kabloların toplam metre ağırlığı. Boşsa kablo tipinden tabloya bakılır.",
            ),
            #  2. kablo tipi GİRDİ DEĞİLDİR:  kat kapısı tipinden türetilir.
            #  Sorulmaz, hesaplanır.
            A(
                "kablo_tipi_2",
                "2. bükülgen kablo tipi",
                "—",
                "hesap",
                None,
                None,
                kaynak=HESAP,
                sozlesme=MUK,
                formda=False,
                bilgi="",
            ),
        ),
    ),
)

GRUPLAR = tuple(ad for ad, _a in _GRUPLAR)
#  TEK KUYUNUN GİRDİLERİ ( kuyu="ortak" ):  kuyu iki asansöre ortaktır — derinliği,
#  duvarları ( içteki yan duvar yerine ayırma kirişi:  cizim/kopru._acik_ara ), katları
#  ve kotları, kuyu dibi, son kat, tavan döşemesi;  makine dairesi de ortak ( zemini,
#  tabliyesi ).  Asansörün kendi bölme genişliği ( kuyu_genisligi ) ortak değildir.
KUYU_ORTAK = frozenset(
    (
        "kuyu_derinligi",
        "durak_adedi",
        "seyir_mesafesi",
        "kat_yukseklikleri",
        "son_kat_yuksekligi",
        "kuyu_dibi",
        DURAK_KOTLARI,
        DURAK_ADLARI,
        GIRIS_DURAGI,
        "kuyu_dibi_kotu",
        "kuyu_tavani_kotu",
        "kuyu_duvar_kalinligi",
        "kuyu_duvar_on",
        "kuyu_duvar_arka",
        "kuyu_duvar_sol",
        "kuyu_duvar_sag",
        "tavan_dosemesi",
        "md_zemini_kotu",
        "tabliye_yuksekligi",
    )
)
ALANLAR = tuple(
    replace(a, grup=ad, kuyu=a.kuyu or ("ortak" if a.anahtar in KUYU_ORTAK else None))
    for ad, al in _GRUPLAR
    for a in al
)
ALAN = {a.anahtar: a for a in ALANLAR}


def azami(a):
    """Sayı alanının en çok değeri ( açı alanında aci'nin üst ucu )."""
    if a.aci:
        return a.aci[1]
    return a.azami if a.azami is not None else BIRIM_AZAMI.get(a.birim)


AZAMI = {a.anahtar: azami(a) for a in ALANLAR if a.tur == "sayi"}


def azami_asimi(anahtar, d):
    """Tavanı aşan değerin iletisinin gövdesi ( "en çok 20.000 mm olabilir
    ( 1e+12 girildi )" );  aşmıyorsa None."""
    ust = AZAMI.get(anahtar)
    if ust is None or d <= ust:
        return None
    birim = ALAN[anahtar].birim
    ust_ = f"{ust:,}".replace(",", ".")  # tavanlar tam sayıdır:  20.000 ( Türkçe binlik )
    #  Girilen:  ondalık virgülle ( 25000,5 );  çok büyüğü üslü kalır ( 1e+12 — sayi_metni 13 hane yazardı )
    girilen = f"{d:g}".replace(".", ",")
    return f"en çok {ust_}{'' if birim == '—' else ' ' + birim} olabilir ( {girilen} girildi )."


#  OLAĞAN ARALIK ( 28 Kas — kullanıcı:  "devasa değerler girilebiliyor … duvar kalınlığını 300 cm
#  yapmıştım, pratikte olamayacak bir şey";  plan cikti/devir/GIRDI_SINIRLARI_PLANI.md, tablo
#  GIRDI_ARALIK_TABLOSU.md — onaylı ).  Kesin tavandan ( AZAMI — çökme koruması, ret ) ayrı:  dışındaki
#  değer REDDEDİLMEZ, ekran sorar ( "olağan dışı — doğru mu?" ) ve teslim listeler;  pafta değişmez.
#  Kural tek:  dayanak ÷ OLAGAN_KAT … dayanak × OLAGAN_KAT.  Dayanak ofisin varsayılanı;  varsayılanı
#  olmayan alanda ofis projelerindeki gözlemlerin ortancası ( OLAGAN_GOZLEM — 6 gerçek proje, örnek
#  proje, 18 paket, hesabın test girdisi;  en az 3 gözlem ).  k = 5:  bilinen gerçek girdilerin hiçbiri
#  uyarı almaz ( k = 3'te 15 kW'lık motor alıyordu ), bir sıfırın fazla / eksik yazılması ( × 10 ) her
#  alanda yakalanır.  Sayı uydurulmaz:  dayanağı olmayan alan bilerek aralıksızdır ( OLAGAN_YOK ).
OLAGAN_KAT = 5
OLAGAN_GOZLEM = {
    #  Varsayılanı kalktı ( 1 Ara — boşsa ofis tablosundan );  aralık eskisi gibi 700'den ( 140 – 3.500 ):
    #  ofis tablosunun 450 – 2.500 kg kütleleri ( 500 – 1.900 ) içinde
    "kabin_agirligi": 700.0,
    "kuyu_duvar_on": 200.0,
    "kuyu_duvar_arka": 200.0,
    "kuyu_duvar_sol": 200.0,
    "kuyu_duvar_sag": 225.0,
    "ray_kapi_arasi": 1057.5,
    "kabin_ray_arasi": 1540.0,
    "agirlik_ray_arasi": 1200.0,
    "agirlik_ray_duvar": 177.5,
    "mk_uzunluk": 4100.0,
    "mk_genislik": 2600.0,
    "kabin_tampon_boyu": 630.0,
    "kabin_tampon_ezilme": 180.0,
    "agirlik_tampon_ezilme": 180.0,
}
#  Standardın alt sınırı ( TS EN 81-20 ) varsa olağan aralığın alt ucu odur
OLAGAN_STANDART_ALT = {
    "kapi_yuksekligi": 2000.0,  # m.5.3.2.1 — girişin net yüksekliği en az 2 m
    "kabin_ic_yuksekligi": 2000.0,  # m.5.4.1
    "md_yukseklik": 2100.0,  # m.5.2.6.3.2.1 — çalışma alanında net yükseklik
    "md_kapi_yukseklik": 2000.0,  # m.5.2.3.2 a
    "md_kapi_genislik": 600.0,  # m.5.2.3.2 a
}
#  Adetler tek tek:  program yalnız 1 ve 2 tamponu çizer ( cizim/kuyu_dibi.TAMPON_ADETLERI )
OLAGAN_ADET = {"kabin_tampon_adedi": (1.0, 2.0), "agirlik_tampon_adedi": (1.0, 2.0)}
#  Bilerek aralıksız ( sebebiyle ) — yeni sayı alanı ya aralık ya da burada sebep alır ( _denetle )
_KONUM = "konum / kot / bina düzeni — büyüklüğü kuyuya ve binaya bağlı, taşanı çizim söyler"
_KENDI = "kendi aralığı var ( açı / katalog — kesin kural )"
_SORULACAK = "dayanak yok ( varsayılan yok, ofis projelerinde 3'ten az gözlem ) — değer verilirse eklenir"
OLAGAN_YOK = {
    **dict.fromkeys(
        (
            "seyir_mesafesi",
            "kuyu_dibi_kotu",
            "kuyu_tavani_kotu",
            "md_zemini_kotu",
            "kabin_yana_kaciklik",
            "kapi_kaciklik",
            "kabin_agirlik_merkezi_x",
            "kabin_agirlik_merkezi_y",
            "kabin_kaciklik",
            "kabin_merkezi_x",
            "esik_x",
            "agirlik_eksen_kaciklik",
            "aski_kaciklik_x",
            "aski_kaciklik_y",
            "md_x",
            "md_y",
            "regulator_kaciklik",
            "durak_adedi",
            "giris_duragi",
        ),
        _KONUM,
    ),
    **dict.fromkeys(
        (
            "sarilma_acisi",
            "reg_kanal_acisi",
            "halat_birim_kutle",
            "halat_kopma_kN",
            "reg_halat_birim_kutle",
            "reg_halat_kopma_kN",
            "kablo_birim_kutle",
            "makine_tst",
            "makine_verimi",
        ),
        _KENDI,
    ),
    **dict.fromkeys(
        (
            "halat_adedi",
            "kabin_ray_sayisi",
            "agirlik_ray_sayisi",
            "kasnak_tek_yon",
            "kasnak_ters_yon",
            "kasnak_kabin_adedi",
            "kasnak_agirlik_adedi",
            "tavan_dosemesi",
            "kabin_paten_arasi",
            "paten_balata_boyu",
            "klips_itme_kuvveti",
            "yapi_sehim_x",
            "yapi_sehim_y",
            "kabin_ray_boyu",
            "agirlik_ray_boyu",
            "agirlik_genisligi",
            "agirlik_dolgu_yuksekligi",
            "kabin_kasnak_arasi",
            "kasnak_gama",
            "kasnak_beta",
            "saptirma_kasnak_capi",
            "saptirma_kasnak_min_capi",
            "aski_halat_boyu",
            "saptirma_agirlik_capi",
            "makine_yuku_x",
            "agirlik_baglanti_x",
            "kabin_tampon_arasi",
            "agirlik_tampon_arasi",
            "agirlik_tampon_boyu",
            "kabin_tampon_baba",
            "guvenlik_devreye_kuvvet",
            "reg_devreye_hizi",
            "reg_halat_boyu",
            "temel_a",
            "temel_b",
        ),
        _SORULACAK,
    ),
}


def _olagan(a):
    """( alt , üst ) ya da None ( OLAGAN_YOK )."""
    if a.anahtar in OLAGAN_YOK:
        return None
    if a.anahtar in OLAGAN_ADET:
        return OLAGAN_ADET[a.anahtar]
    d = OLAGAN_GOZLEM.get(a.anahtar, a.varsayilan)
    alt = max(d / OLAGAN_KAT, OLAGAN_STANDART_ALT.get(a.anahtar, 0.0))
    #  Üst uç kesin tavanı aşamaz ( son kat 4.200 × 5 = 21.000 > 20.000 — tavan zaten reddeder )
    return (alt, min(d * OLAGAN_KAT, azami(a)))


OLAGAN = {a.anahtar: r for a in ALANLAR if a.tur == "sayi" and (r := _olagan(a)) is not None}


def olagan_disi(anahtar, d):
    """Olağan aralığın dışındaki değerin iletisi ( "kuyu duvarı kalınlığı 3.000 mm — olağan
    30 – 750 mm" ) ya da None.  Ret değil:  ekran sorar."""
    r = OLAGAN.get(anahtar)
    if r is None or r[0] <= d <= r[1]:
        return None
    a = ALAN[anahtar]
    birim = "" if a.birim == "—" else " " + a.birim

    def yaz(x):
        return f"{x:,.0f}".replace(",", ".") if abs(x) >= 100 else f"{x:g}".replace(".", ",")

    return f"{a.etiket.split('  (')[0]} {yaz(d)}{birim} — olağan {yaz(r[0])} – {yaz(r[1])}{birim}"


def _denetle():
    """Şemanın kendi tutarlılığı — içe aktarılırken bir kez."""
    gorulen = set()
    for a in ALANLAR:
        assert a.anahtar not in gorulen, f"iki kez tanımlı: {a.anahtar}"
        assert a.tur != "sayi" or float(azami(a) or 0).is_integer(), f"tavan tam sayı değil: {a.anahtar}"
        gorulen.add(a.anahtar)
        assert a.kaynak in KAYNAKLAR, (a.anahtar, a.kaynak)
        assert a.sozlesme in (MUK, ELK, CIZ), (a.anahtar, a.sozlesme)
        assert a.yerlesim in (None, "mrl", "daireli"), (a.anahtar, a.yerlesim)
        assert a.kip in (None, KOT, OLCU), (a.anahtar, a.kip)
        #  Kuyunun ortak girdisi asansörde durur ( iki asansöre yazılır ), tek kuyunun
        #  seçimleri projede
        assert a.kuyu in (None, "ortak", "tek"), (a.anahtar, a.kuyu)
        assert a.kuyu != "ortak" or (not a.proje_geneli and a.formda), f"kuyunun girdisi: {a.anahtar}"
        assert a.kuyu != "tek" or a.proje_geneli, f"tek kuyu alanı projede: {a.anahtar}"
        #  Kot kutusu kot yazımıyla okunur ( metre, işaretli ) ve ölçüyle girişte
        #  okunmadığı için boş kalabilir;  kipi belirleyen alanın kipi olamaz
        assert a.kip != KOT or (a.birim == "m" and a.isaretli and a.opsiyonel), f"kot alanı: {a.anahtar}"
        assert a.anahtar != DURAK_KOTLARI or a.kip is None, a.anahtar
        assert a.formda or a.kaynak in (CIZIM, HESAP), f"formda olmayan girdi: {a.anahtar}"
        assert a.formda or not a.gelismis, f"formda olmayan alan gelişmiş olamaz: {a.anahtar}"
        assert a.bilgi.strip() or not a.formda, f"açıklaması yok: {a.anahtar}"
        if a.secenek_kosulu:
            assert set(a.secenek_kosulu) <= set(a.secenekler or ()), a.anahtar
        #  Yeni bir birim tavansız kalmasın:  üst sınırı olmayan sayı alanı
        #  imkânsız değeri ( 10¹² ) çizime kadar taşır
        if a.tur == "sayi":
            assert azami(a) is not None, f"fiziksel tavanı yok ( BIRIM_AZAMI ): {a.anahtar} [{a.birim}]"
            #  S-G1 / S-G2 ( olağan aralık ):  her sayı alanı ya aralık ya da bilinçli sebep alır;
            #  aralık tavanın içinde, varsayılan aralığın içinde
            r = OLAGAN.get(a.anahtar)
            assert (r is None) == (a.anahtar in OLAGAN_YOK), f"olağan aralığı belirsiz: {a.anahtar}"
            assert r is not None or a.anahtar in OLAGAN_YOK, a.anahtar
            if r is not None:
                assert 0 < r[0] <= r[1] <= azami(a), f"olağan aralık tavanı aşıyor: {a.anahtar} {r}"
                v = a.varsayilan
                assert v is None or r[0] <= v <= r[1], f"varsayılan olağan aralığın dışında: {a.anahtar}"
    assert set(OLAGAN_YOK) <= set(AZAMI), set(OLAGAN_YOK) - set(AZAMI)
    assert set(OLAGAN_GOZLEM) | set(OLAGAN_STANDART_ALT) | set(OLAGAN_ADET) <= set(OLAGAN), (
        "aralıksız dayanak"
    )


_denetle()
