/*  AVAN PROJE — dört adım, sırayla:  trafik → avan hesapları → çizimler → kapak.
    Adımlar birbirini besler:  trafik asansör adedini, kapasiteyi ve hızı
    verir ( avan_koprusu );  ikisi kapağın asansör satırlarını doldurur
    ( kapak_bilgileri ).  Her adımın sonucu sunucudan, aynı hesap belgesiyle.  */
import { lazy, Suspense, useEffect, useMemo, useRef, useState } from "react";
import { keepPreviousData, useMutation, useQueries, useQuery } from "@tanstack/react-query";
import { NavLink, useLocation, useNavigate, useParams } from "react-router";
import { Check, ChevronRight, CircleAlert, Download, FileArchive, FilePlus, FolderOpen, Info, Loader2, Plus, Save, Undo2, X } from "lucide-react";
import {
  api,
  indir,
  indirAkisli,
  paketNotu,
  type AvanCizimYaniti,
  type AvanKotBilgisi,
  type AvanKoprusu,
  type AvanYaniti,
  type Deger,
  type KatDuzeni,
  type OlcuKaynagi,
  type Secenekler,
  type TrafikYaniti,
  type UygulamaIstegi,
} from "@/lib/api";
import { kutuyaYaz, useGecikmeli, type Ham } from "@/lib/proje";
import {
  acilisiOku,
  acilisiYaz,
  AVAN_AZAMI,
  BOS_AVAN,
  AVAN_SECIM_VARSAYILANI,
  avanAyarlari,
  avanAyarlariYaz,
  avanSecimVarsayilani,
  araliklariUyarla,
  binaKatlari,
  kartaYaz,
  kartlaraUygula,
  AVAN_KIMLIGI,
  avanDosyaGovdesi,
  avanIzi,
  manuelKMetni,
  avanDosyayaKaydet,
  avanDosyasiniAc,
  avanSabitleri,
  sabitDegeri,
  TRAFIK_AZAMI,
  trafikFarki,
  trafikSutunuKaldir,
  trafikSutununuYaz,
  yeniAvanAcilisi,
  useAvanOfisi,
  useAvanProjesi,
  type Acilis,
  type AvanProjesi,
  type EkNufus,
  AVAN_ADIMLARI,
} from "@/lib/avan";
import { avanHukmu, durumYaz } from "@/lib/durum";
import { DURAK_KOTLARI, KUYU_DIBI_KOTU, KUYU_TAVANI_KOTU, katDilimi, kotlariOku, kotYaz } from "@/lib/kotlar";
import { KatGirisi } from "@/uygulama/KotTablosu";
import { KAPAK_GRUPLARI } from "@/lib/kapak";
import { useKagitEni } from "@/lib/kagit";
import { cn, sayiYaz } from "@/lib/utils";
import { AnaSayfaBaglantisi, BasvuruBaglantilari, SunucuBekleniyor, UstSerit } from "@/components/Kabuk";
import { Anahtar, Dugme, Girdi, Ipucu, Pencere, Rozet, Secim } from "@/components/ui";
import { HesapBelgesi, HukumRozeti } from "@/components/HesapBelgesi";
import { KagitSecici } from "@/components/KagitSecici";
//  pdf.js büyüktür ( ~1 MB ):  yalnız kapak adımı açılınca iner
const PdfOnizleme = lazy(() => import("@/components/PdfOnizleme").then((m) => ({ default: m.PdfOnizleme })));

//  Tuval büyüktür:  yalnız çizimler adımı açılınca iner
const Tuval = lazy(() => import("@/uygulama/Tuval").then((m) => ({ default: m.Tuval })));
import type { OlcuSecimi } from "@/uygulama/Tuval";
import { OlcuKutusu } from "@/uygulama/OlcuKutusu";
import { useAvanDegisimi } from "@/avan/AvanDegisimOnayi";
import { GORUNME_ESIGI, IsAsamalari, birakildiMi, useAsamaliIs, useGecenSure, type IsDurumu } from "@/components/IsAsamalari";

const ADIMLAR = AVAN_ADIMLARI;

/**  Kartta çizim İSTENDİ sayılan alanlar ( sunucu:  avan_cizimi.ISTEK ) — kuyu genişliği avan
     hesabının da girdisidir, tek başına çizim isteği değildir;  durak kotları da ( binanın kot
     tablosu bütün kartlarda durur — 16 Kas ):  istek kuyunun kendi ölçüleridir  */
const CIZIM_ISTEGI = ["kuyu_derinligi", "kuyu_dibi_kotu", "kuyu_tavani_kotu", "md_zemini_kotu"];

export function AvanCalisma() {
  const { adim = "trafik" } = useParams();
  const git = useNavigate();
  const sec = useQuery({ queryKey: ["secenekler"], queryFn: api.secenekler });
  const [p, setP] = useAvanProjesi();
  const [ofis] = useAvanOfisi();
  const konum = useLocation();
  //  Açılış bildirimi ve "Geri al"ın önceki projesi tarayıcıda da durur:  sayfa
  //  yenilenince kaybolmasın ( avan tek projedir — önceki yalnız burada yaşar )
  const [acilis, setAcilis] = useState<Acilis | null>(
    () => (konum.state as { acilis?: Acilis } | null)?.acilis ?? acilisiOku(),
  );
  useEffect(() => acilisiYaz(acilis), [acilis]);

  const katlar = binaKatlari(p);
  //  TRAFİK isteği:  bina + görünen asansör sütunları
  const trafikGirdi = useMemo(
    () => ({
      ...p.trafik,
      ek_nufus: p.ekNufus.filter((x) => x.miktar.trim() !== ""),
      //  Taahhütname yalnız tek asansör tipinde ( Tablo-10 şartlı kabul );  gizliyken hesaba girmez
      taahhutname: p.trafikAsansorleri.length === 1 ? (p.trafik.taahhutname ?? "") : "",
      //  Bütün sütunlar:  kapasitesiz sütunu sunucu atar ama ekrandaki numarasını
      //  korur — burada atılınca iletiler "ASANSÖR-1" derken ekranda 2. sütundu
      asansorler: p.trafikAsansorleri,
      //  BİNANIN KOT TABLOSU ( 16 Kas ):  doluysa trafiğin kat düzeni ( N, bodrum, h ) sunucuda
      //  ondan türer — avan hesabı ve çizim aynı kotları kullanır ( avan_uclari._kat_duzeni )
      ...(katlar.durak_kotlari && { durak_kotlari: katlar.durak_kotlari, giris_duragi: katlar.giris_duragi ?? "" }),
    }),
    [p.trafik, p.ekNufus, p.trafikAsansorleri, katlar.durak_kotlari, katlar.giris_duragi],
  );
  const tg = useGecikmeli(trafikGirdi);
  const trafik = useQuery({
    queryKey: ["trafik", tg],
    queryFn: ({ signal }) => api.trafik(tg, signal),
    placeholderData: keepPreviousData,
  });
  const kopru = trafik.data && !trafik.data.hata ? (trafik.data.avan_koprusu ?? null) : null;

  //  AVAN isteği:  asansör adedi, kapasite ve hız trafikten
  const avanGirdi = useMemo(() => {
    const ka = (kopru?.asansorler ?? []).slice(0, AVAN_AZAMI);
    const verim = sec.data?.makine_tipleri ?? {};
    return {
      ortak: { ...p.ortak, mk_yok: (p.ortak.mk_yok ?? "true") === "true" },
      asansorler: Array.from({ length: AVAN_AZAMI }, (_, i) => {
        const h = p.avanAsansorleri[i] ?? {};
        if (!ka[i]) return { aktif: false };
        //  Seçimler eski formdaki gibi hep gider:  kutudaki değer kullanıcının
        //  seçimidir, pafta kaynağını GİRİŞ yazar ( gönderilmezse KABUL )
        //  ( askının varsayılanı makine dairesine bağlıdır — avanSecimVarsayilani )
        const mrl = (p.ortak.mk_yok ?? "true") === "true";
        const secimler = Object.fromEntries(
          Object.keys(AVAN_SECIM_VARSAYILANI).map((k) => [k, h[k] || avanSecimVarsayilani(k, mrl)]),
        );
        return {
          ...h,
          //  HİZMET ARALIĞI ( 17 Kas ):  karta binanın kot tablosunun asansörün hizmet ettiği dilimi
          //  gider — avan hesabı, çizim ve paket yalnız o durakları görür ( köprünün "kat"ı )
          ...(ka[i].kat && (h.durak_kotlari ?? "").trim() !== "" ? katDilimi(h, ka[i].kat) : {}),
          ...secimler,
          aktif: true,
          kapasite: String(ka[i].P),
          V: String(ka[i].V),
          //  Trafik hesabının kapısı:  avan çizimi onu kullanır ( 14 Kas )
          kapi_genisligi: ka[i].kapi_genisligi == null ? "" : String(ka[i].kapi_genisligi),
          kapi_tipi: ka[i].kapi_tipi ?? "",
          eta: h.eta || String(verim[secimler.makine_tipi] ?? ""),
        };
      }),
      sabitler: avanSabitleri(ofis),
      trafik: kopru,
    };
  }, [p.ortak, p.avanAsansorleri, kopru, sec.data, ofis]);
  const ag = useGecikmeli(avanGirdi);
  const avan = useQuery({
    queryKey: ["avan", ag],
    queryFn: ({ signal }) => api.avan(ag, signal),
    placeholderData: keepPreviousData,
    enabled: !!kopru,
  });

  const kapakVerisi = useMemo(
    () => ({
      ...(trafik.data?.kapak_bilgileri ?? {}),
      //  Trafik hata verince avan sorgusu kapanır ama keepPreviousData eski
      //  sonucu tutar:  kapak artık var olmayan asansörlerin değerlerini
      //  basıyordu ( 20 Eki )
      ...((kopru && avan.data?.kapak_bilgileri) || {}),
      ...Object.fromEntries(Object.entries(p.kapak).filter(([, v]) => v !== "")),
    }),
    [trafik.data, kopru, avan.data, p.kapak],
  );

  const trafikDurum = !trafik.data ? null : trafik.data.hata ? "eksik" : "tamam";
  //  Yapılamayan zorunlu hesap ( topraklama, makine dairesi varsa aydınlatması — motorun
  //  hükmü ) da "eksik":  25 Eki'ye dek adım "tamam" görünüyordu, pafta ise hata kutusu basıyor
  const avanEksik =
    (avan.data?.asansorler ?? []).filter((a) => !a.aktif && a.uyari).length +
    (avan.data?.engelleyici?.length ?? 0) +
    (avan.data?.proje_hukmu?.durum === "eksik" ? 1 : 0);
  const avanDurum = !kopru ? null : !avan.data ? null : avan.data.hata || avanEksik ? "eksik" : "tamam";
  //  ÇİZİMLER ADIMININ İŞARETİ ( 13 Kas ):  mimarisi girilen asansörlerin seçici sonuçlarından —
  //  yalnız ÖNBELLEKTEKİLERDEN ( Çizimler adımı güncel girdiyle sormuşsa ).  İşaret için ayrıca
  //  sorulmaz:  seçici asansör başına saniyeler sürebilir, her tuşta bütün asansörlere koşmasın.
  //  Hepsi "uygun" → tamam;  biri çizilemiyor ( eksik, mimardan istenecek, sığmıyor, kart
  //  çelişiyor ) → eksik;  henüz bilinmiyorsa işaret yok.
  const cizimIstenen = (kopru?.asansorler ?? [])
    .slice(0, AVAN_AZAMI)
    .map((_, i) => i)
    .filter((i) => CIZIM_ISTEGI.some((k) => (p.avanAsansorleri[i]?.[k] ?? "").trim() !== ""));
  const cizimSonuclari = useQueries({
    queries: cizimIstenen.map((i) => ({
      queryKey: ["avan-cizim", avanGirdi, i],
      queryFn: ({ signal }: { signal: AbortSignal }) => api.avanCizimleri(avanGirdi, i, signal),
      enabled: false,
    })),
  });
  //  SEKMELERİN DURUMU ( 20 Kas — arayüz taslağı B12:  A / B sekmeleri yalnız "8 kişi · 1 m/s" diyordu ):
  //  aynı önbellekten — aranıyor, bulundu, çizilemiyor, aranmadı ( çizim istenmeyen kartta yok )
  const cizimHalleri: Record<number, CizimHali> = Object.fromEntries(
    cizimIstenen.map((i, j) => {
      const q = cizimSonuclari[j];
      const hal: CizimHali = q?.isFetching
        ? "araniyor"
        : q?.data && q.data.durum !== "tamamlanmadi"
          ? q.data.durum === "uygun"
            ? "bulundu"
            : "cizilemiyor"
          : "aranmadi";
      return [i, hal];
    }),
  );
  //  Çizimler adımında seçili asansör ( üstte:  paketin penceresi aranmamış asansörü açar — B11 )
  const [cizimSecili, setCizimSecili] = useState(0);
  const cizimDurum = !cizimIstenen.length
    ? null
    : cizimSonuclari.some((q) => q.data && q.data.durum !== "uygun")
      ? "eksik"
      : cizimSonuclari.every((q) => q.data?.durum === "uygun")
        ? "tamam"
        : null;
  const durumlar: Record<string, string | null> = {
    trafik: trafikDurum,
    hesaplar: avanDurum,
    cizimler: cizimDurum,
    kapak: p.kapak.project_title ? "tamam" : null,
  };

  //  EKRANDAKİ SONUÇLAR CANLI GİRDİNİN Mİ ( 21 Eki ):  paket canlı girdiyi
  //  gönderir, avan kısmının kapasitesi ve hızı ise ekrandaki trafik sonucundan
  //  ( kopru ) — trafik yenilenirken basılınca trafik sayfası yeni, avan sayfası
  //  eski kapasiteyle çıkabiliyordu.  Yenilenme bitene kadar paket inmez.
  //  İSTEK DÜŞTÜYSE de inmez ( 24 Eki ):  hata gelince sonuç silinir, köprü
  //  kalmaz;  paket asansörsüz avan hesabıyla ( yalnız topraklama ) iniyordu.
  const trafikGuncel = tg === trafikGirdi && trafik.isSuccess && !trafik.isFetching && !trafik.isPlaceholderData;
  const avanGuncel = !kopru || (ag === avanGirdi && avan.isSuccess && !avan.isFetching && !avan.isPlaceholderData);
  const sonuclarGuncel = trafikGuncel && avanGuncel;
  //  Açılış listesindeki durum ( lib/durum ):  yalnız sonuçlar güncel girdininken —
  //  yenilenirken ve bağlantı düşünce yazılmaz
  useEffect(() => {
    const h = sonuclarGuncel && trafik.data ? avanHukmu(trafik.data, kopru, avan.data) : undefined;
    if (h) durumYaz(AVAN_KIMLIGI, { iz: avanIzi(p, ofis), ...h });
  }, [sonuclarGuncel, trafik.data, kopru, avan.data, p, ofis]);
  //  Sunucu geri gelince kendiliğinden istenmez ( tarayıcı çevrimiçi kalır ):  düğmeyle
  const baglantiHatasi = !!(trafik.error || avan.error);
  const yenidenDene = () => {
    if (trafik.error) void trafik.refetch();
    if (avan.error) void avan.refetch();
  };
  const deneniyor = trafik.isFetching || avan.isFetching;
  //  BELGE YALNIZ GÜNCEL SONUÇTAN ( 25 Eki — dış inceleme ):  avan PDF'i kartların kapasite /
  //  hızını ekrandaki trafik sonucundan ( kopru ), kapak hesaptan gelen alanlarını ekrandaki
  //  sonuçlardan alır.  Trafik yanıtı gecikirken projede 13 kişi yazarken 8 kişilik asansörlerin
  //  avan PDF'i ve kapağı iniyordu — yalnız "Projeyi indir" bekliyordu.  Bütün belgeler sonuçlar
  //  güncellenene kadar bekler;  trafik PDF'i beklemez:  sunucu onu güncel girdiden kurar.
  const bekleme = sonuclarGuncel
    ? undefined
    : baglantiHatasi
      ? "Sunucuya ulaşılamadı — yeniden deneyin"
      : "Hesap güncelleniyor — bitince indirilebilir";
  //  Proje dosyası kartların kapasite / hızını trafikten yazar ( eski arayüz okur ):  trafik
  //  güncellenirken beklenir — trafiği 13, kartları 8 kişi diyen dosya kaydediliyordu.  Sunucuya
  //  ulaşılamıyorsa beklemez, trafikten gelenler yazılmaz:  kullanıcının işi hep kaydedilir.
  const kayitKoprusu = trafikGuncel ? kopru : null;
  const kayitBekleme = trafikGuncel || baglantiHatasi ? undefined : "Hesap güncelleniyor — bitince kaydedilir";
  //  PAKET EKSİK AVANLA İNMEZ ( 18 Kas — yayın öncesi denetim ):  çizim, hesap sayfası ve elektrik
  //  projesi çelişirdi ( makine dairesi ölçüsüz projede çizim hazır asansörün odasını çiziyordu ).
  //  Liste sunucunun ( avan_hesabi.teslim_eksikleri — paket ucu aynısıyla reddeder );  avan PDF'i
  //  ve kapak etkilenmez ( ara çıktı olarak inebilir )
  const paketEksikleri = (kopru && avan.data?.teslim_eksikleri) || [];
  const paketBekleme =
    bekleme ?? (paketEksikleri.length ? `Avan hesapları tamamlanmadı:  ${paketEksikleri.join("  ·  ")}` : undefined);

  //  Pakete PROJE DOSYASI da girer ( geri dönüş noktası — uygulamanın
  //  Teslim'i gibi );  React'e geçişte düşmüştü ( 20 Eki )
  //  ÇİFT BASIŞ ( 17 Kas — ön yüz denetimi ):  düğme ancak yeniden çizilince kapanır;  aynı anda iki
  //  basış iki paket başlatabiliyordu.  Paket ( ya da paketten önceki soru ) sürerken yeni basış yok sayılır.
  const indirmeSuruyor = useRef(false);
  //  Paftanın dizileceği rulo ( 60 / 90 cm — lib/kagit;  Teslim'le aynı seçim )
  const [kagit, setKagit] = useKagitEni();
  //  PAKET AKIŞLI ( 20 Kas — arayüz taslağı B2:  aranmamış asansör paketin içinde aranıyordu — 6,8 sn,
  //  17 Kas'ta 48 sn — ekranda yalnız düğmede dönen işaret vardı ):  sunucu hesapları, her asansörün
  //  aramasını ( adıyla ) ve paketin adımlarını akıtır;  pencerede görünür, Vazgeç aramayı ve paketi bırakır
  const paket = useAsamaliIs((_: void, s, ilerle) =>
    indirAkisli(
      "proje-dwg",
      {
        kapak: kapakVerisi,
        girdiler: { trafik: trafikGirdi, avan: avanGirdi },
        proje_dosyasi: avanDosyaGovdesi(p, sec.data!, ofis, kopru),
        kagit,
      },
      s,
      ilerle,
    ).finally(() => {
      indirmeSuruyor.current = false;
    }),
  );
  const paketGecen = useGecenSure(paket.durum);
  //  Paketin penceresi kapatılabilir ( iş sürer );  üst şeritteki düğme onu geri açar
  const [paketGizli, setPaketGizli] = useState(false);

  //  PAKETİN ARAMASI ( 17 Kas — yayın öncesi denetim ):  paket çizimi istenen her asansörün
  //  seçicisini koşar;  Çizimler adımında bulunmuş olan önbellekten gelir ( sunucu:  işçiler arası
  //  disk önbelleği ), BULUNMAMIŞ olan şimdi aranır — dar kuyuda asansör başına dakikalar.  Böyle
  //  bir asansör varsa önce sorulur:  Çizimlere git ( aşamalarıyla izlenir ) · yine de indir · vazgeç.
  //  Durum ekranın bu girdiyle aldığı sonuçtan ( cizimSonuclari — işaretle aynı kaynak );  ekranın
  //  bilmediği asansör SUNUCUYA sorulur ( api.avanAranacaklar — arama yapmaz ):  sayfa yenilenince
  //  ekranın sonuçları gider, sunucunun ( işçiler arası ) önbelleğindekiler kalır.  Soru düşerse
  //  pencere sebebini söyler ( "Yeniden dene" · yine de indir ) — bilinmeyen asansör "bilinmiyor".
  //  girdi:  sorunun sorulduğu avan girdisi — girdi değişince ( başka sekme ) soru eskidir, pencere kapalı sayılır
  const [paketSoru, setPaketSor] = useState<{ aranacaklar: number[]; hata?: string; girdi: unknown } | null>(null);
  const paketSor = paketSoru && paketSoru.girdi === avanGirdi ? paketSoru : null;
  //  Ekranın bu girdiyle sonucunu bildiği asansörler ( aranmış:  bulundu ya da çizilemiyor )
  const ekranBiliyor = cizimIstenen.map((_, j) => {
    const d = cizimSonuclari[j]?.data;
    return !!d && d.durum !== "tamamlanmadi";
  });
  const paketAsansorleri = cizimIstenen.map((i, j) => {
    const d = cizimSonuclari[j]?.data;
    const hal =
      d && ekranBiliyor[j]
        ? d.durum === "uygun"
          ? "bulundu"
          : "cizilemiyor"
        : paketSor?.hata
          ? "bilinmiyor"
          : paketSor && !paketSor.aranacaklar.includes(i)
            ? "hazir"
            : "aranmadi";
    return { i, ad: p.avanAsansorleri[i]?.tanim?.trim() || `Asansör ${i + 1}`, hal };
  });
  const [soruluyor, setSoruluyor] = useState(false);
  //  YARIŞ ( 17 Kas — ön yüz denetimi ):  pencere açıkken girdi değişirse ( başka sekme, eşitleme )
  //  sonuçlar yenilenir;  ana düğme kapanır ( bekleme ) ama pencerenin "Yine de indir"i açık
  //  kalıyordu — paket eski trafik sonucuyla ( 21 Eki'de kapatılan hata ) gidiyordu.  Girdi
  //  değişince pencere kapanır ( soru eskidir — paketSor );  sorunun yanıtı gelince de bekleme yeniden okunur.
  const beklemeRef = useRef(paketBekleme);
  useEffect(() => {
    beklemeRef.current = paketBekleme;
  }, [paketBekleme]);
  const paketiIndir = () => {
    if (indirmeSuruyor.current) return;
    indirmeSuruyor.current = true;
    setPaketGizli(false);
    paket.mutate();
  };
  const projeyiIndir = async () => {
    if (indirmeSuruyor.current) return;
    if (ekranBiliyor.every(Boolean)) return paketiIndir();
    indirmeSuruyor.current = true;
    let indirilecek = false;
    setSoruluyor(true);
    try {
      const r = await api.avanAranacaklar(avanGirdi);
      const hata = (r as { hata?: unknown }).hata;
      if (hata || !Array.isArray(r.aranacaklar)) throw new Error(String(hata || "Sunucunun yanıtı okunamadı"));
      if (r.aranacaklar.length) setPaketSor({ aranacaklar: r.aranacaklar, girdi: avanGirdi });
      else {
        setPaketSor(null);
        //  Soru sürerken sonuçlar yenilendiyse inmez:  düğme yeniden açılınca basılır
        indirilecek = !beklemeRef.current;
      }
    } catch (e) {
      const hata =
        e instanceof TypeError
          ? "Sunucuya ulaşılamadı"
          : e instanceof SyntaxError
            ? "Sunucunun yanıtı okunamadı"
            : e instanceof Error
              ? e.message
              : String(e);
      setPaketSor({ aranacaklar: cizimIstenen, hata, girdi: avanGirdi });
    } finally {
      setSoruluyor(false);
      indirmeSuruyor.current = false;
    }
    if (indirilecek) paketiIndir();
  };

  //  Avan tek projedir:  yenisi öncekinin yerine geçer, önceki "Geri al" ile döner
  //  ( açılıştaki kart da aynı yoldan — yeniAvanAcilisi ).  ( 17 Kas ) Açık avan doluysa önce
  //  sorulur ( AvanDegisimOnayi ):  dosyaya kaydet · kaydetmeden · vazgeç
  const degisim = useAvanDegisimi(() => {
    if (sec.data) avanDosyayaKaydet(p, sec.data, ofis, kayitKoprusu);
  });
  const yeniAvan = () => {
    setAcilis(yeniAvanAcilisi(p));
    setP(BOS_AVAN);
    git("/avan/trafik", { replace: true });
  };
  if (!sec.data) return <SunucuBekleniyor sorgu={sec} />;

  //  Dosya açılınca açık proje ezilir ( avan tek projedir, eski arayüz gibi ):
  //  önceki hâli "Geri al" için tutulur
  const dosyaAc = (o: Acilis) => {
    setAcilis({ ...o, onceki: p });
    setP(o.proje);
    git("/avan/trafik", { replace: true });
  };
  const fark = acilis ? trafikFarki(acilis.dosyaAvani, kopru) : null;
  //  Geçmişteki bildirim de silinir:  sayfa yenilenince yeniden çıkmasın
  const kapat = () => {
    setAcilis(null);
    git(konum.pathname, { replace: true });
  };

  return (
    <div className="flex h-dvh flex-col">
      <UstSerit
        sol={
          <>
            <AnaSayfaBaglantisi />
            <span className="h-5 w-px bg-cizgi" />
            <span className={cn("truncate px-2 text-[13px] font-semibold", !p.kapak.project_title && "text-metin-2")}>
              {p.kapak.project_title || "Adsız avan projesi"}
            </span>
            <Rozet>Avan</Rozet>
          </>
        }
        orta={
          <nav aria-label="Adımlar" className="flex items-center gap-1">
            {ADIMLAR.map((a, i) => (
              <div key={a.yol} className="flex items-center gap-1">
                {i > 0 && <span className="h-px w-5 bg-cizgi-2" />}
                <NavLink
                  to={`/avan/${a.yol}`}
                  className={({ isActive }) =>
                    cn(
                      "inline-flex h-8 items-center gap-2 rounded-orta px-2.5 text-[12.5px] font-medium text-metin-2 hover:bg-black/[0.04] hover:text-metin",
                      isActive && "bg-black/[0.05] text-metin",
                    )
                  }
                >
                  <span
                    className={cn(
                      "sayi flex size-5 items-center justify-center rounded-full text-[11px]",
                      durumlar[a.yol] === "tamam"
                        ? "bg-uygun text-white"
                        : durumlar[a.yol] === "eksik"
                          ? "bg-uyari text-white"
                          : "bg-black/[0.07] text-metin-2",
                    )}
                  >
                    {durumlar[a.yol] === "tamam" ? <Check className="size-3" strokeWidth={3} /> : i + 1}
                  </span>
                  {a.ad}
                </NavLink>
              </div>
            ))}
          </nav>
        }
        sag={
          <>
            <BasvuruBaglantilari />
            <DosyaDugmeleri
              sec={sec.data}
              ofis={ofis}
              ac={(o) => degisim.sor(() => dosyaAc(o), o.proje)}
              yeni={() => degisim.sor(yeniAvan)}
              kaydet={() => avanDosyayaKaydet(p, sec.data!, ofis, kayitKoprusu)}
              kaydetBekleme={kayitBekleme}
            />
            {degisim.pencere}
            <Pencere
              acik={!!paketSor}
              degisti={(a) => !a && setPaketSor(null)}
              baslik={paketSor?.hata ? "Paketin araması sorulamadı" : "Bazı asansörlerin çizimi henüz aranmadı"}
              aciklama={
                paketSor?.hata
                  ? `${paketSor.hata}.  Hangi asansörün aranacağı bilinmiyor;  paket aramayı gerekirse kendisi yapar ( dar kuyuda asansör başına bir – iki dakika ).`
                  : "Paket bu asansörler için en uygun yerleşimi şimdi arayacak.  Dar kuyuda asansör başına bir – iki dakika sürebilir."
              }
            >
              <ul data-paket-asansorleri className="mb-1 divide-y divide-cizgi rounded-orta border border-cizgi text-[13px]">
                {paketAsansorleri.map((a) => (
                  <li key={a.i} className="flex items-center justify-between px-3 py-2">
                    <span>{a.ad}</span>
                    {a.hal === "bulundu" ? (
                      <span className="flex items-center gap-1 text-[#12b76a]">
                        <Check className="size-3.5" /> bulundu
                      </span>
                    ) : a.hal === "hazir" ? (
                      <span className="flex items-center gap-1 text-[#12b76a]">
                        <Check className="size-3.5" /> aranmış
                      </span>
                    ) : a.hal === "cizilemiyor" ? (
                      <span className="text-metin-3">çizilemiyor ( pakette notu )</span>
                    ) : a.hal === "bilinmiyor" ? (
                      <span className="text-metin-3">bilinmiyor</span>
                    ) : (
                      <span className="text-uyari">aranmadı</span>
                    )}
                  </li>
                ))}
              </ul>
              <p className="mb-1 text-[12px] text-metin-3">
                Önce Çizimler adımında açarsanız aramayı aşamalarıyla izlersiniz;  paket sonra hemen iner.
              </p>
              {paketSor?.hata && (
                <Dugme tur="birincil" onClick={() => void projeyiIndir()} disabled={soruluyor}>
                  {soruluyor && <Loader2 className="animate-spin" />} Yeniden dene
                </Dugme>
              )}
              <Dugme
                tur={paketSor?.hata ? "ikincil" : "birincil"}
                onClick={() => {
                  //  İlk aranmamış asansörün sekmesi açılır ( 20 Kas — B11:  zaten bulunmuş A seçili kalıyordu );
                  //  arama orada aşamalarıyla başlar
                  const ilk = paketAsansorleri.find((a) => a.hal === "aranmadi" || a.hal === "bilinmiyor");
                  if (ilk) setCizimSecili(ilk.i);
                  setPaketSor(null);
                  git("/avan/cizimler");
                }}
              >
                Çizimlere git
              </Dugme>
              <Dugme
                disabled={!!paketBekleme}
                title={paketBekleme}
                onClick={() => {
                  setPaketSor(null);
                  paketiIndir();
                }}
              >
                Yine de indir
              </Dugme>
              <Dugme tur="hayalet" onClick={() => setPaketSor(null)}>
                Vazgeç
              </Dugme>
            </Pencere>
            <Pencere
              acik={!!paket.durum && paketGecen >= GORUNME_ESIGI && !paketGizli}
              degisti={(a) => !a && setPaketGizli(true)}
              baslik="Proje paketi"
              aciklama="Pencereyi kapatabilirsiniz:  paket bitince iner."
            >
              {paket.durum && (
                <IsAsamalari
                  durum={paket.durum}
                  gecen={paketGecen}
                  baslik={(son) => (son && !PAKET_ADIMLARI.has(son.kod) ? "Asansör aranıyor…" : "Paket hazırlanıyor…")}
                  sayac={(n) => `${n} yerleşim sınandı`}
                  alt="Vazgeçerseniz arama ve paket durur;  bulunan çizimler saklanır."
                  vazgec={paket.vazgec}
                  className="max-w-none border-0 p-0"
                />
              )}
            </Pencere>
            <Ipucu metin="Kâğıt eni ( cm ):  paket bu rulo enine dizilir">
              <span className="ml-1 shrink-0 whitespace-nowrap">
                <KagitSecici deger={kagit} degisti={setKagit} kisa />
              </span>
            </Ipucu>
            <Dugme
              tur="birincil"
              className="ml-1"
              //  Paket sürerken pencereyi geri açar ( kapatılmış olabilir )
              onClick={() => (paket.isPending ? setPaketGizli(false) : void projeyiIndir())}
              disabled={!paket.isPending && (soruluyor || !!paketBekleme)}
              title={paketBekleme}
            >
              {paket.isPending || soruluyor || (!sonuclarGuncel && !baglantiHatasi) ? <Loader2 className="animate-spin" /> : <FileArchive />}{" "}
              Projeyi indir
            </Dugme>
          </>
        }
      />
      {acilis && (
        <div className="flex items-start gap-2 border-b border-vurgu-cizgi bg-vurgu-acik px-4 py-2 text-[12.5px] text-vurgu-koyu">
          <Info className="mt-0.5 size-3.5 shrink-0" />
          <span className="flex-1 whitespace-pre-line">{[acilis.bildirim, fark].filter(Boolean).join("\n")}</span>
          {acilis.onceki && (
            <Dugme
              tur="hayalet"
              boy="kucuk"
              onClick={() => {
                setP(acilis.onceki!);
                kapat();
              }}
            >
              <Undo2 /> Geri al
            </Dugme>
          )}
          <Dugme tur="hayalet" boy="simge-kucuk" aria-label="Bildirimi kapat" onClick={kapat}>
            <X />
          </Dugme>
        </div>
      )}
      {paket.data?.hata && (
        <div className="flex items-center justify-center gap-2 border-b border-red-cizgi bg-red-acik px-4 py-1.5 text-[12.5px] whitespace-pre-line text-red">
          <CircleAlert className="size-3.5 shrink-0" /> {paket.data.hata}
        </div>
      )}
      {!!paket.data?.notlar?.length && (
        <div className="flex items-center justify-center gap-2 border-b border-uyari-cizgi bg-uyari-acik px-4 py-1.5 text-[12.5px] text-uyari">
          <CircleAlert className="size-3.5 shrink-0" /> {paket.data.notlar.map(paketNotu).join("  ·  ")}
        </div>
      )}
      {baglantiHatasi && (
        <div role="alert" className="flex items-center justify-center gap-2 border-b border-red-cizgi bg-red-acik px-4 py-1 text-[12.5px] text-red">
          <CircleAlert className="size-3.5 shrink-0" /> Sunucuya ulaşılamadı — hesap yapılamadı, proje indirilemez.
          <Dugme tur="hayalet" boy="kucuk" onClick={yenidenDene} disabled={deneniyor}>
            {deneniyor && <Loader2 className="animate-spin" />} Yeniden dene
          </Dugme>
        </div>
      )}

      {adim === "trafik" && (
        <TrafikAdimi p={p} setP={setP} sec={sec.data} sonuc={trafik.data} kotlar={avan.data?.kotlar} yukleniyor={trafik.isFetching} govde={{ girdiler: trafikGirdi, kapak: kapakVerisi }} ileri={() => git("/avan/hesaplar")} />
      )}
      {adim === "hesaplar" && (
        <HesaplarAdimi
          p={p}
          setP={setP}
          sec={sec.data}
          ofis={ofis}
          kopru={kopru}
          sonuc={avan.data}
          yukleniyor={avan.isFetching}
          trafikUlasilamadi={!!trafik.error}
          govde={{ girdiler: avanGirdi, kapak: kapakVerisi }}
          bekleme={bekleme}
          geri={() => git("/avan/trafik")}
        />
      )}
      {adim === "cizimler" && (
        <CizimlerAdimi
          p={p}
          setP={setP}
          kopru={kopru}
          girdi={avanGirdi}
          sonuc={avan.data}
          trafikUlasilamadi={!!trafik.error}
          geri={() => git("/avan/trafik")}
          secili={cizimSecili}
          setSecili={setCizimSecili}
          halleri={cizimHalleri}
        />
      )}
      {adim === "kapak" && <KapakAdimi p={p} setP={setP} sec={sec.data} kapak={kapakVerisi} bekleme={bekleme} />}
    </div>
  );
}

function DosyaDugmeleri({
  sec,
  ofis,
  ac,
  yeni,
  kaydet,
  kaydetBekleme,
}: {
  sec: Secenekler;
  ofis: Ham;
  ac: (o: Acilis) => void;
  yeni: () => void;
  kaydet: () => void;
  /**  Kayıt bekliyorsa sebebi  */
  kaydetBekleme?: string;
}) {
  const girdi = useRef<HTMLInputElement>(null);
  const [hata, setHata] = useState("");
  const oku = async (f: File | undefined) => {
    if (!f) return;
    if (f.size > 2 * 1024 * 1024) return setHata("Dosya çok büyük — bir proje dosyası değil.");
    const o = avanDosyasiniAc(await f.text(), f.name, sec, ofis);
    if (typeof o === "string") return setHata(o);
    setHata("");
    ac(o);
  };
  return (
    <span className="flex items-center gap-1">
      {hata && <span className="max-w-72 text-right text-[12px] leading-snug text-red">{hata}</span>}
      <Ipucu metin="Yeni avan projesi ( açık avan doluysa önce sorulur )">
        <Dugme tur="hayalet" boy="simge" className="min-[1440px]:w-auto min-[1440px]:px-2.5" aria-label="Yeni avan projesi" onClick={yeni}>
          <FilePlus />
          <span className="hidden min-[1440px]:inline">Yeni</span>
        </Dugme>
      </Ipucu>
      <Ipucu metin="Proje dosyasını aç ( .avan )">
        <Dugme tur="hayalet" boy="simge" className="min-[1440px]:w-auto min-[1440px]:px-2.5" aria-label="Proje dosyasını aç" onClick={() => girdi.current?.click()}>
          <FolderOpen />
          <span className="hidden min-[1440px]:inline">Aç</span>
        </Dugme>
      </Ipucu>
      <Ipucu metin={kaydetBekleme ?? "Proje dosyası olarak kaydet ( .avan ) — eski arayüz de açar"}>
        <Dugme
          tur="hayalet"
          boy="simge"
          className="min-[1440px]:w-auto min-[1440px]:px-2.5"
          aria-label="Proje dosyası olarak kaydet"
          onClick={kaydet}
          disabled={!!kaydetBekleme}
          title={kaydetBekleme}
        >
          <Save />
          <span className="hidden min-[1440px]:inline">Kaydet</span>
        </Dugme>
      </Ipucu>
      <input
        ref={girdi}
        type="file"
        accept=".avan,.json"
        className="hidden"
        onChange={(e) => {
          void oku(e.target.files?.[0]);
          e.target.value = "";
        }}
      />
    </span>
  );
}

/* ───────────────────────────── ortak düzen:  solda girdi, sağda sonuç */
function Duzen({ sol, sag }: { sol: React.ReactNode; sag: React.ReactNode }) {
  return (
    <div className="flex min-h-0 flex-1">
      <aside className="w-[420px] shrink-0 overflow-y-auto border-r border-cizgi bg-yuzey">{sol}</aside>
      <main className="min-w-0 flex-1 overflow-y-auto">
        <div className="mx-auto max-w-[900px] px-8 py-6">{sag}</div>
      </main>
    </div>
  );
}

function Kume({ baslik, alt, children }: { baslik: string; alt?: string; children: React.ReactNode }) {
  return (
    <section className="border-b border-cizgi px-4 py-4">
      <h2 className="text-[13px] font-semibold">{baslik}</h2>
      {alt && <p className="mt-0.5 text-[12px] text-metin-3">{alt}</p>}
      <div className="mt-3 space-y-2">{children}</div>
    </section>
  );
}

/**  "③ Kat sayısı N":  MMO/697 formunun alan numarası tek boy bir dairede ( ①…⑪
     karakterleri yazı tipinden yazı tipine farklı boyda çıkıyordu ).  Erişilebilir ad
     aynı kalır:  karakter ekran okuyucuya gizli metinle gider ( testler etiketle bulur )  */
function NumaraliEtiket({ metin }: { metin: string }) {
  const m = /^([\u2460-\u2473])\s*(.*)$/.exec(metin);
  if (!m) return <>{metin}</>;
  return (
    <>
      <span
        aria-hidden
        className="mr-1.5 inline-flex size-[18px] items-center justify-center rounded-full border border-cizgi-2 align-[1px] text-[10.5px] font-semibold text-metin-3 tabular-nums"
      >
        {m[1].codePointAt(0)! - 0x2460 + 1}
      </span>
      <span className="sr-only">{m[1]} </span>
      {m[2]}
    </>
  );
}

function Satir({ etiket, id, children, ipucu }: { etiket: string; id: string; children: React.ReactNode; ipucu?: string }) {
  return (
    <div className="grid grid-cols-[1fr_168px] items-center gap-2">
      <label htmlFor={id} className="text-[12.5px] text-metin-2">
        <NumaraliEtiket metin={etiket} />
        {ipucu && <span className="ml-1 text-metin-3">· {ipucu}</span>}
      </label>
      {children}
    </div>
  );
}

/* ───────────────────────────── 1 · TRAFİK */
/**  Trafik sütununun kendi kat düzeni:  kot tablosu doluyken okunmaz ( sunucu:  ASANSOR_KAT_ALANLARI )  */
const SUTUN_KAT = ["durak", "h", "bodrum"];
/**  Kot tablosu doluyken sütunun kilitli kat kutularında yazan:  asansörün hizmet aralığından
     türeyen durak sayısı ( bodrum dahil toplam ), kat yüksekliği ve bodrum durağı  */
function sutunYazi(d: (KatDuzeni & { h: number }) | undefined, k: string): string {
  if (!d) return "";
  //  ( 17 Kas ) Durak:  bodrum dahil toplam, bodrum ayrıca yazılır — eskiden N + 1 ( 8 ) yazıyordu,
  //  kat tablosunda 9 durak varken kafa karıştırıyordu ( hesap 9 durakla yapılıyordu )
  if (k === "durak") return d.bodrum ? `${d.N + 1 + d.bodrum} ( ${d.bodrum} bodrum )` : String(d.N + 1);
  return k === "bodrum" ? String(d.bodrum) : sayiYaz(Math.round(d.h * 1000) / 1000);
}

function TrafikAdimi({
  p,
  setP,
  sec,
  sonuc,
  yukleniyor,
  govde,
  ileri,
  kotlar,
}: {
  govde: unknown;
  /**  Avan yanıtından kat adları ( kuraldan adlar — tablonun soluk yer tutucuları )  */
  /**  Avan hesabının kot bilgileri ( asansör sırasıyla ):  kat adları buradan  */
  kotlar: (AvanKotBilgisi | null)[] | undefined;
  p: AvanProjesi;
  setP: React.Dispatch<React.SetStateAction<AvanProjesi>>;
  sec: Secenekler;
  sonuc: TrafikYaniti | undefined;
  yukleniyor: boolean;
  ileri: () => void;
}) {
  const t = (k: string) => p.trafik[k] ?? "";
  const yaz = (k: string, d: string) => setP((q) => ({ ...q, trafik: { ...q.trafik, [k]: d } }));
  //  Sütuna kapasite seçilince asansörünün avan kartı da yerini alır ( lib/avan )
  const ay = (i: number, k: string, d: string) => setP((q) => trafikSutununuYaz(q, i, k, d));
  const hizli = sec.hizli_etiketleri[t("bina_tipi")] ?? sec.hizli_etiketleri[""];
  const manuelK = manuelKMetni(t("bina_tipi"), sec);
  //  Etiketi yalnız numaradan ibaretse ( "⑤" ) bu bina tipinde hızlı giriş yoktur
  const hizliVar = hizli.hizli1[0].trim().length > 1;
  const ekYaz = (i: number, d: Partial<EkNufus>) =>
    setP((q) => ({ ...q, ekNufus: q.ekNufus.map((x, j) => (j === i ? { ...x, ...d } : x)) }));
  const o = sonuc?.ozet;
  //  Kot tablosu doluysa kat düzeni ondan:  N / h / bodrum kutuları kilitli, değerleri yanıttan
  const bina = binaKatlari(p);
  const tabloDolu = (bina.durak_kotlari ?? "").trim() !== "";
  const duzen = sonuc?.kat_duzeni;
  //  Hizmet aralığının seçenekleri:  tablonun durakları ( sıra · ad · kot )
  const binaKotlari = kotlariOku(bina.durak_kotlari);
  const durakSayisi = binaKotlari.length;
  //  Kat adları ( sunucunun kuraldan adları ) EN GENİŞ aralıklı asansörün kartından:  kartı
  //  tablonun bir dilimiyse ( hizmet aralığı ) adlar o dilimin sırasıyladır — tablodaki sıraya
  //  kaydırılır ( dilimin dışındaki durağın adı kuraldan gösterilemez:  boş kalır )
  const kopruAsansorleri = sonuc?.avan_koprusu?.asansorler ?? [];
  const genis = kopruAsansorleri.reduce(
    (en, a, i) => ((a.kat ? a.kat.ust - a.kat.alt : -1) > (kopruAsansorleri[en]?.kat ? kopruAsansorleri[en].kat!.ust - kopruAsansorleri[en].kat!.alt : -1) ? i : en),
    0,
  );
  const kot = kotlar?.[genis] ?? kotlar?.find((x) => !!x);
  const adListesi = Array.isArray(kot?.adlar?.adlar) ? (kot.adlar.adlar as unknown[]) : [];
  const adKaymasi = (kopruAsansorleri[genis]?.kat?.alt ?? 1) - 1;
  const durakAdi = (j: number) => (typeof adListesi[j - adKaymasi] === "string" ? (adListesi[j - adKaymasi] as string) : "");
  const durakSecenekleri = binaKotlari.map((k, j) => ({
    deger: String(j + 1),
    ad: `${j + 1}. durak${durakAdi(j) ? ` · ${durakAdi(j)}` : ""}${k === null ? "" : ` · ${kotYaz(k)}`}`,
  }));
  //  Sütunun ( asansörün ) kendi düzeni:  sunucunun türettiği ( sira = sütunun numarası )
  const sutunDuzeni = (i: number) => duzen?.asansorler?.find((d) => d.sira === i + 1);
  const duzenYazi: Record<string, string> = duzen
    ? { N: String(duzen.N), h: sayiYaz(Math.round(duzen.h * 1000) / 1000), bodrum: String(duzen.bodrum) }
    : {};
  const ILERI = ["h", "bodrum", "manuel_ta", "manuel_tk", "manuel_tg", "manuel_tp"];
  const ileriDolu = p.trafikAsansorleri.reduce((n, a) => n + ILERI.filter((k) => (a[k] ?? "").trim()).length, 0);
  //  Kullanıcı açıp kapatmadıysa ( null ) doluyken açıktır:  dosyadan gelen değer gizli kalmasın
  const [ileriAcik, setIleri] = useState<boolean | null>(null);
  const ayrinti = ileriAcik ?? ileriDolu > 0;

  return (
    <Duzen
      sol={
        <>
          <Kume baslik="Katlar" alt="Binanın durak kotları — trafik, avan hesabı ve çizim aynı tablodan">
            <KatGirisi
              h={bina}
              kullanilan={
                kot
                  ? ({
                      _kot: { ...kot.adlar, adlar: binaKotlari.map((_, j) => durakAdi(j)), giris: duzen?.giris ?? null },
                    } as unknown as Record<string, Deger>)
                  : undefined
              }
              daireli={false}
              doseme={0}
              etkin={() => undefined}
              yaz={(k, d) => setP((q) => kartaYaz(q, 0, k, d))}
              hepsine={(f) =>
                setP((q) =>
                  kartlaraUygula(q, f, (i) => {
                    //  Kuyu tavanı / dibi yalnız tablonun o ucuna hizmet eden asansörde kayar
                    const kat = sonuc?.avan_koprusu?.asansorler?.[i]?.kat;
                    return { ust: !kat || kat.ust === durakSayisi, alt: !kat || kat.alt === 1 };
                  }),
                )
              }
              olay={(o) => setP((q) => araliklariUyarla(q, o))}
              kapsam="duraklar"
              bosAcik
            />
            {tabloDolu && duzen && (
              <p className="text-[12px] text-metin-3">
                Kotlardan:  {duzen.durak} durak · seyir {sayiYaz(duzen.seyir)} m · giriş katı {duzen.giris}. durak
              </p>
            )}
          </Kume>
          <Kume baslik="Bina" alt="MMO/697 s.12 — nüfus ve bekleme ölçütü bina tipinden">
            <Satir etiket="① Bina tipi" id="t-bina">
              <Secim
                id="t-bina"
                etiket="Bina tipi"
                deger={t("bina_tipi")}
                degisti={(d) => yaz("bina_tipi", d)}
                secenekler={sec.bina_tipleri.map((b) => ({ deger: b, ad: b }))}
              />
            </Satir>
            {[
              ["bina_yuksekligi", "② Bina yüksekliği", "m"],
              ["N", "③ Kat sayısı N", "kat"],
              ["yapi_yuksekligi", "④ Yapı yüksekliği", "m"],
              ["h", "⑦ Kat yüksekliği h", "m"],
              ["bodrum", "⑪ Bodrum durağı", "durak"],
            ].map(([k, e, b]) => {
              //  Kat düzeni kot tablosundan:  kutu kilitli, değeri sunucunun türettiği
              const kilit = tabloDolu && (k === "N" || k === "h" || k === "bodrum");
              return (
                <Satir key={k} etiket={e} id={`t-${k}`} ipucu={kilit ? "kotlardan" : undefined}>
                  <Girdi
                    id={`t-${k}`}
                    value={kilit ? (duzenYazi[k] ?? "") : t(k)}
                    birim={b}
                    disabled={kilit}
                    title={kilit ? "Kot tablosundan hesaplanır — değiştirmek için Katlar tablosunu düzenleyin" : undefined}
                    onChange={(ev) => yaz(k, ev.target.value)}
                    placeholder={kilit ? "kotlardan" : k === "bodrum" ? "0" : ""}
                  />
                </Satir>
              );
            })}
          </Kume>
          <Kume baslik="Elle ortak V ve k" alt="Boş bırakın — hız Tablo-2 asgarisinden, k Tablo-9'dan.  Elle değerin gerekçesi paftaya yazılır.">
            <Satir etiket="Manuel ortak V" id="t-mV">
              <Secim
                id="t-mV"
                etiket="Manuel ortak V"
                deger={t("manuel_V") || "_"}
                degisti={(d) => yaz("manuel_V", d === "_" ? "" : d)}
                secenekler={[{ deger: "_", ad: "Tablo-2" }, ...sec.hizlar.map((x) => ({ deger: String(x), ad: `${sayiYaz(x)} m/s` }))]}
              />
            </Satir>
            <Satir etiket="Manuel k" id="t-mk" ipucu={manuelK.ipucu}>
              <Girdi id="t-mk" value={t("manuel_k")} placeholder={manuelK.yer} onChange={(e) => yaz("manuel_k", e.target.value)} />
            </Satir>
          </Kume>
          <Kume baslik="Nüfus" alt={hizliVar ? "Hızlı giriş bina tipine göre;  ek kalemler Tablo-1'den" : "Bu bina tipinde hızlı giriş yok — nüfus Tablo-1 kalemlerinden"}>
            {hizliVar && (
              <Satir etiket={hizli.hizli1[0]} id="t-h1" ipucu={hizli.hizli1[1].replace(/[()]/g, "").trim()}>
                <Girdi id="t-h1" value={t("hizli1")} onChange={(e) => yaz("hizli1", e.target.value)} />
              </Satir>
            )}
            {hizliVar && hizli.hizli2[0].trim().length > 1 && (
              <Satir etiket={hizli.hizli2[0]} id="t-h2">
                <Girdi id="t-h2" value={t("hizli2")} onChange={(e) => yaz("hizli2", e.target.value)} />
              </Satir>
            )}
            {p.ekNufus.map((x, i) => (
              <div key={i} className="grid grid-cols-[1fr_96px_auto] items-center gap-x-2 gap-y-1">
                <Secim
                  className="col-span-3"
                  etiket={`${i + 1}. nüfus kalemi`}
                  deger={x.kalem}
                  degisti={(d) => ekYaz(i, { kalem: d })}
                  secenekler={sec.nufus_kalemleri.map((k) => ({ deger: k, ad: k }))}
                />
                <Girdi
                  aria-label={`${i + 1}. kalemin açıklaması`}
                  yazi
                  maxLength={120}
                  value={x.aciklama}
                  placeholder="Açıklama"
                  onChange={(e) => ekYaz(i, { aciklama: e.target.value })}
                />
                <Girdi
                  aria-label={`${i + 1}. kalemin miktarı`}
                  value={x.miktar}
                  birim={sec.tablo_1[x.kalem]?.birim}
                  onChange={(e) => ekYaz(i, { miktar: e.target.value })}
                />
                <Dugme
                  tur="hayalet"
                  boy="simge-kucuk"
                  aria-label={`${i + 1}. kalemi sil`}
                  onClick={() => setP((q) => ({ ...q, ekNufus: q.ekNufus.filter((_, j) => j !== i) }))}
                >
                  <X />
                </Dugme>
              </div>
            ))}
            <Dugme
              tur="hayalet"
              boy="kucuk"
              onClick={() =>
                setP((q) => ({ ...q, ekNufus: [...q.ekNufus, { kalem: sec.nufus_kalemleri[0], miktar: "", aciklama: "" }] }))
              }
            >
              <Plus /> Nüfus kalemi ekle
            </Dugme>
          </Kume>
          <Kume baslik="Asansörler" alt="Farklı tiplerde grup formülü kendiliğinden uygulanır">
            {/*  Sabit sütun düzeni:  seçim kutusunun uzun metni ( "Teleskopik Otomatik" )
                 sütunu genişletip ikinci asansörü panelin dışına itiyordu  */}
            <div className="overflow-x-auto rounded-orta border border-cizgi">
              <table className="w-full table-fixed text-[12.5px]">
                <colgroup>
                  <col className="w-[84px]" />
                </colgroup>
                <thead className="bg-yuzey-2 text-[11.5px] text-metin-3">
                  <tr>
                    <th className="px-2 py-1.5 text-left font-medium"> </th>
                    {p.trafikAsansorleri.map((_, i) => (
                      <th key={i} className="px-1 py-1.5 font-medium">
                        <span className="inline-flex items-center gap-1">
                          {i + 1}
                          {i > 0 && (
                            <button
                              type="button"
                              aria-label={`${i + 1}. asansörü kaldır`}
                              onClick={() => setP((q) => trafikSutunuKaldir(q, i))}
                            >
                              <X className="size-3" />
                            </button>
                          )}
                        </span>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-cizgi">
                  {[
                    { k: "P", e: "⑧ Kapasite", s: sec.kapasiteler.map((x) => ({ deger: String(x), ad: `${x} kişi` })) },
                    {
                      k: "V",
                      e: "Hız",
                      s: [{ deger: "_", ad: "Tablo-2 asgari" }, ...sec.hizlar.map((x) => ({ deger: String(x), ad: `${sayiYaz(x)} m/s` }))],
                    },
                    { k: "kapi_genisligi", e: "Kapı", s: sec.kapi_genislikleri.map((x) => ({ deger: String(x), ad: `${x} mm` })) },
                    { k: "kapi_tipi", e: "Kapı tipi", s: sec.kapi_tipleri.map((x) => ({ deger: x, ad: x })) },
                  ].map(({ k, e, s }) => (
                    <tr key={k}>
                      <td className="px-2 py-1 text-metin-2">
                        <NumaraliEtiket metin={e} />
                      </td>
                      {p.trafikAsansorleri.map((a, i) => (
                        <td key={i} className="px-1 py-1">
                          <Secim
                            etiket={`${i + 1}. asansör ${e}`}
                            deger={a[k] || (k === "V" ? "_" : "")}
                            degisti={(d) => ay(i, k, d === "_" ? "" : d)}
                            secenekler={s}
                          />
                        </td>
                      ))}
                    </tr>
                  ))}
                  {tabloDolu &&
                    (
                      [
                        ["alt_durak", "En alt durak", "en alt"],
                        ["ust_durak", "En üst durak", "en üst"],
                      ] as const
                    ).map(([k, e, tumu]) => (
                      <tr key={k}>
                        <td className="px-2 py-1 text-metin-2">{e}</td>
                        {p.trafikAsansorleri.map((a, i) => (
                          <td key={i} className="px-1 py-1">
                            {/*  Hizmet aralığı:  asansörün indiği / çıktığı son durak ( boş:  tablonun ucu )  */}
                            <Secim
                              etiket={`${i + 1}. asansör ${e}`}
                              deger={a[k] || "_"}
                              degisti={(d) => ay(i, k, d === "_" ? "" : d)}
                              secenekler={[{ deger: "_", ad: `${tumu} ( tablonun ucu )` }, ...durakSecenekleri]}
                            />
                          </td>
                        ))}
                      </tr>
                    ))}
                  {[
                    ["durak", "Durak", "N+1"],
                    ...(ayrinti
                      ? [
                          ["h", "h (m)", "ortak"],
                          ["bodrum", "Bodrum durağı", "ortak"],
                          ["manuel_ta", "ta (s)", "T-4"],
                          ["manuel_tk", "tk (s)", "T-4"],
                          ["manuel_tg", "tg (s)", "T-6"],
                          ["manuel_tp", "tp (s)", "T-8"],
                        ]
                      : []),
                  ].map(([k, e, yer]) => (
                    <tr key={k}>
                      <td className="px-2 py-1 text-metin-2">{e}</td>
                      {p.trafikAsansorleri.map((a, i) => (
                        <td key={i} className="px-1 py-1">
                          {/*  Kot tablosu doluyken bütün asansörler tablonun tamamını kullanır  */}
                          <Girdi
                            aria-label={`${i + 1}. asansör ${e}`}
                            value={tabloDolu && SUTUN_KAT.includes(k) ? sutunYazi(sutunDuzeni(i), k) : (a[k] ?? "")}
                            placeholder={tabloDolu && SUTUN_KAT.includes(k) ? "kotlardan" : yer}
                            disabled={tabloDolu && SUTUN_KAT.includes(k)}
                            onChange={(ev) => ay(i, k, ev.target.value)}
                          />
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <button
              type="button"
              onClick={() => setIleri(!ayrinti)}
              aria-expanded={ayrinti}
              className="inline-flex items-center gap-1 text-[12px] font-medium text-metin-2 hover:text-metin"
            >
              <ChevronRight className={cn("size-3 transition-transform", ayrinti && "rotate-90")} />
              İleri seçenekler · bodrum ve imalatçı süreleri
              {ileriDolu > 0 && <Rozet tur="vurgu">{ileriDolu} dolu</Rozet>}
            </button>
            {ayrinti && (
              <p className="text-[12px] text-metin-3">
                İmalatçı katalog süresi girilirse tablo değerinin yerine o kullanılır;  paftada marka-model ve teknik föy referansı belirtilmelidir.
              </p>
            )}
            {p.trafikAsansorleri.length === 1 && (
              <Satir etiket="Taahhütname" id="t-taahhut" ipucu="Tablo-10 şartlı kabul">
                <Secim
                  id="t-taahhut"
                  etiket="Taahhütname"
                  deger={t("taahhutname") || "Yok"}
                  degisti={(d) => yaz("taahhutname", d)}
                  secenekler={[
                    { deger: "Yok", ad: "Yok" },
                    { deger: "Var", ad: "Var" },
                  ]}
                />
              </Satir>
            )}
            {p.trafikAsansorleri.length < TRAFIK_AZAMI && (
              <Dugme
                tur="hayalet"
                boy="kucuk"
                onClick={() => setP((q) => ({ ...q, trafikAsansorleri: [...q.trafikAsansorleri, { ...q.trafikAsansorleri[0] }] }))}
              >
                <Plus /> Asansör tipi ekle
              </Dugme>
            )}
          </Kume>
        </>
      }
      sag={
        <>
          <div className="mb-4 flex items-end justify-between">
            <div>
              <p className="text-[12px] text-metin-3">MMO/697, 2. Baskı — s.11-17</p>
              <h1 className="text-[18px] font-semibold tracking-tight">Trafik hesabı</h1>
            </div>
            <div className="flex items-center gap-2">
              {yukleniyor && <Loader2 className="size-4 animate-spin text-metin-3" />}
              <IndirDugmesi uc="trafik-pdf" govde={govde} kapali={!!sonuc?.hata} />
            </div>
          </div>
          {sonuc?.hata && !t("bina_tipi").trim() ? (
            //  ( 17 Kas ) Yeni proje:  hata değil, başlangıç — eskiden boş projede turuncu "yapılamadı"
            <div className="rounded-buyuk border border-cizgi bg-yuzey px-5 py-4">
              <p className="text-[13px] font-semibold">Trafik hesabına başlayın</p>
              <p className="mt-1 text-[12.5px] leading-relaxed text-metin-2">
                Soldan sırayla:  binanın durak kotları ( Katlar ), bina tipi ve yükseklikleri, nüfus, asansörün kapasitesi ve
                kapısı.  Hesap girdikçe kendiliğinden yapılır.
              </p>
            </div>
          ) : sonuc?.hata ? (
            <div className="rounded-buyuk border border-uyari-cizgi bg-uyari-acik px-5 py-4">
              <p className="text-[13px] font-semibold text-uyari">Trafik hesabı yapılamadı</p>
              <p className="mt-1 text-[12.5px] text-metin-2">{String(sonuc.hata).replace(/^HESAP HATASI:\s*/, "")}</p>
            </div>
          ) : o ? (
            <div className="space-y-4">
              <section className="overflow-hidden rounded-buyuk border border-cizgi bg-yuzey shadow-panel">
                <div className="flex items-start justify-between gap-4 px-5 py-4">
                  <div>
                    <p className="text-[15px] font-semibold">{o.sonuc_cumlesi}</p>
                    <p className="mt-1 text-[12.5px] text-metin-2">
                      {o.bina_tipi} · hesap standardı <b className="font-medium text-metin">{o.standart}</b>
                    </p>
                  </div>
                  <HukumRozeti uygun={(o.karar_olcutleri ?? []).every((k) => k.uygun)} />
                </div>
                <div className="grid grid-cols-5 border-t border-cizgi">
                  {[
                    ["B", sayiYaz(o.B), "kişi"],
                    ["TR", sayiYaz(o.TR), "s"],
                    ["R", sayiYaz(o.R), "kişi/5dk"],
                    ["Ieer", sayiYaz(o.Ieer), `s ≤ ${o.Izul}`],
                    ["Adet", String(o.adet), "asansör"],
                  ].map(([s, d, b], i) => (
                    <div key={s} className={cn("px-4 py-3", i && "border-l border-cizgi")}>
                      <p className="font-mono text-[11.5px] text-metin-3">{s}</p>
                      <p className="sayi mt-0.5 text-[17px] font-semibold">{d}</p>
                      <p className="text-[11px] text-metin-3">{b}</p>
                    </div>
                  ))}
                </div>
                <ul className="divide-y divide-cizgi border-t border-cizgi">
                  {(o.karar_olcutleri ?? []).map((k) => (
                    <li key={k.ad} className="flex items-center gap-3 px-5 py-2">
                      <span className="w-16 text-[12px] font-medium text-metin-2">{k.ad}</span>
                      <span className="flex-1 font-mono text-[11.5px]">{k.metin}</span>
                      <HukumRozeti uygun={k.uygun} />
                    </li>
                  ))}
                </ul>
              </section>
              <Iletiler iletiler={sonuc?.uyarilar ?? []} />
              {!!sonuc?.oneriler?.length && (
                <section className="overflow-hidden rounded-buyuk border border-cizgi bg-yuzey shadow-panel">
                  <header className="border-b border-cizgi px-5 py-3 text-[14px] font-semibold">Alternatifler</header>
                  <table className="w-full text-[12.5px]">
                    <tbody className="divide-y divide-cizgi">
                      {sonuc.oneriler.slice(0, 6).map((x) => (
                        <tr key={x.secenek}>
                          <td className="px-5 py-2">{x.secenek.split("  ·")[0]}</td>
                          <td className="sayi px-2 py-2 text-right">{x.adet} adet</td>
                          <td className="sayi px-2 py-2 text-right text-metin-2">Ieer {sayiYaz(x.Ieer)} s</td>
                          <td className="px-5 py-2 text-right text-[11.5px] text-metin-3">{x.erisilebilir ? "erişilebilir" : "EN 81-70 dışı"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </section>
              )}
              <HesapBelgesi bolumler={sonuc?.bolumler ?? []} />
              <div className="flex justify-end">
                <Dugme tur="birincil" onClick={ileri}>
                  Avan hesaplarına geç
                </Dugme>
              </div>
            </div>
          ) : null}
        </>
      }
    />
  );
}

/* ───────────────────────────── 2 · AVAN HESAPLARI */
type AvanAlani = {
  k: string;
  e: string;
  birim?: string;
  tur?: "metin" | "secim";
  secenekler?: (s: Secenekler) => { deger: string; ad: string }[];
  /**  Seçimde "ofis standardı" ( boş ) şıkkı var mı  */
  bosOlur?: boolean;
  /**  Boş kutuda görünen:  ofis standardı ( bu tarayıcınınki ) ya da kural  */
  yer?: (s: Secenekler, h: Ham, ofis: Ham) => string;
};

const VAR_YOK = () => [
  { deger: "Yok", ad: "Yok" },
  { deger: "Var", ad: "Var" },
];
const KESIT = (s: Secenekler) => s.kesitler.map((x) => ({ deger: String(x), ad: `${sayiYaz(x)} mm²` }));
const OFIS = (k: string) => (s: Secenekler, _h: Ham, ofis: Ham) => sabitDegeri(s, ofis, k);

/*  Eski arayüzün avan formuyla aynı alanlar, aynı birimler ( 19 Eki kaldırıldı ).
    Uzunluklar karışıktır:  kuyu ve kabin ölçüleri mm, kuyu yüksekliği ve
    kablo uzunlukları m — sunucunun beklediği budur.                      */
const AVAN_TEMEL: AvanAlani[] = [
  { k: "tanim", e: "Asansör adı", tur: "metin" },
  {
    k: "i_palanga",
    e: "i — Askı oranı",
    tur: "secim",
    secenekler: (s) => Object.entries(s.aski_oranlari).map(([ad, d]) => ({ deger: String(d), ad })),
  },
  { k: "eta", e: "η — Makine verimi", yer: (s, h) => sayiYaz(s.makine_tipleri[h.makine_tipi || "Dişlisiz"]) },
  { k: "Hk", e: "Hk — Kuyu yüksekliği", birim: "m" },
  { k: "kuyu_genisligi", e: "Kuyu genişliği", birim: "mm" },
  { k: "kabin_boyu", e: "Kabin boyu a", birim: "mm" },
  { k: "kabin_genisligi", e: "Kabin genişliği b", birim: "mm" },
  { k: "Nsc", e: "Nsç — Motor gücü", birim: "kW", yer: () => "otomatik" },
  { k: "denge_zinciri", e: "Denge zinciri", tur: "secim", secenekler: VAR_YOK },
  { k: "agirlik_guvenlik_tertibati", e: "Karşı ağırlıkta güvenlik tertibatı", tur: "secim", secenekler: VAR_YOK },
];

const AVAN_OFISTEN_FARKLI: AvanAlani[] = [
  { k: "Q_elle", e: "Q elle — yalnız Tablo-7 dışı", birim: "kg" },
  { k: "Gk_elle", e: "Gk elle", birim: "kg", yer: () => "Tablo-11" },
  { k: "gr", e: "gr — Ray birim kütlesi", birim: "kg/m", yer: OFIS("gr") },
  { k: "Fmk", e: "Fmk — Makine ağırlığı", birim: "kg", yer: OFIS("Fmk") },
  { k: "Fsh", e: "Fsh — Sehpa ağırlığı", birim: "kg", yer: OFIS("Fsh") },
  { k: "q_denge", e: "q — Denge faktörü", yer: OFIS("q_denge") },
  { k: "S1", e: "S1 — Kolon hattı kesiti", tur: "secim", secenekler: KESIT, bosOlur: true, yer: OFIS("S1") },
  { k: "L1", e: "L1 — Kolon hattı uzunluğu", birim: "m", yer: () => "Hk + pay" },
  { k: "S2", e: "S2 — Makine besleme kesiti", tur: "secim", secenekler: KESIT, bosOlur: true, yer: OFIS("S2") },
  { k: "L2", e: "L2 — Makine besleme uzunluğu", birim: "m", yer: OFIS("L2") },
  { k: "kablo_tipi", e: "Kablo tipi", tur: "metin", yer: OFIS("kablo_tipi") },
  { k: "zincir_birim_kutle", e: "mz — Denge zinciri birim kütlesi", birim: "kg/m", yer: OFIS("zincir_birim_kutle") },
];

function AvanAlanSatiri({
  a,
  sec,
  ofis,
  h,
  yaz,
  mrl = true,
}: {
  a: AvanAlani;
  sec: Secenekler;
  ofis: Ham;
  h: Ham;
  yaz: (k: string, d: string) => void;
  /**  Makine dairesi yok mu:  askı oranının boş kutudaki değeri buna bağlıdır  */
  mrl?: boolean;
}) {
  const id = `a-${a.k}`;
  return (
    <Satir etiket={a.e} id={id}>
      {a.tur === "secim" && a.secenekler ? (
        <Secim
          id={id}
          etiket={a.e}
          deger={h[a.k] || avanSecimVarsayilani(a.k, mrl) || (a.bosOlur ? "_" : "")}
          degisti={(d) => yaz(a.k, d === "_" ? "" : d)}
          secenekler={[
            ...(a.bosOlur ? [{ deger: "_", ad: `ofis standardı ( ${a.yer?.(sec, h, ofis) ?? ""} mm² )` }] : []),
            ...a.secenekler(sec),
          ]}
        />
      ) : (
        <Girdi
          id={id}
          value={h[a.k] ?? ""}
          birim={a.birim}
          yazi={a.tur === "metin"}
          maxLength={a.tur === "metin" ? 120 : 32}
          placeholder={a.yer?.(sec, h, ofis) ?? ""}
          onChange={(ev) => yaz(a.k, ev.target.value)}
        />
      )}
    </Satir>
  );
}

/**  KATLAR ( 13 Kas — kullanıcı:  "Hk kotlardan hesaplanmalı;  uygulama projesindeki kot
     tablosunun aynısı avanda da" ):  uygulamanın kot tablosu avan kartına yazar.  Kuyu
     yüksekliği ve seyir sunucuda kotlardan türer ( kot ) — ekran hesaplamaz.  Hesaplar ve
     Çizimler adımı aynı tabloyu gösterir ( aynı kart ).  Kartta hiç kot yoksa ve eski
     projeden elle yazılmış Hk varsa o geçerlidir;  kutusu yalnız o zaman görünür.  */
function AvanKatlar({
  on,
  h,
  yaz,
  mrl,
  kot,
  kat,
}: {
  /**  Kutu kimliklerinin ön eki ( adım başına )  */
  on: string;
  h: Ham;
  yaz: (k: string, d: string) => void;
  mrl: boolean;
  kot: AvanKotBilgisi | null | undefined;
  /**  Asansörün hizmet aralığı ( köprüden ):  kartın kotları binanın tablosunun bu dilimidir  */
  kat: KatDuzeni | undefined;
}) {
  const kotVar = [DURAK_KOTLARI, KUYU_DIBI_KOTU, KUYU_TAVANI_KOTU].some((k) => (h[k] ?? "").trim() !== "");
  //  Kartın gördüğü kotlar:  binanın tablosunun asansörün hizmet ettiği dilimi
  const dilim: Ham = kat && (h[DURAK_KOTLARI] ?? "").trim() !== "" ? { ...h, ...katDilimi(h, kat) } : h;
  const dilimKotlari = kotlariOku(dilim[DURAK_KOTLARI]).filter((x): x is number => x !== null);
  const mm = (x: number | null | undefined) => (typeof x === "number" ? Math.round(x * 1000) : undefined);
  //  Kot tablosunun özeti uygulamanın adlarıyla ( durak, seyir m, KY ve son kat mm )
  const kullanilan = kot
    ? ({
        durak_adedi: kot.durak ?? undefined,
        seyir_mesafesi: kot.seyir ?? undefined,
        kuyu_dibi: mm(kot.kuyu_dibi),
        son_kat_yuksekligi: mm(kot.ust_bosluk),
        _kot: kot.adlar,
      } as unknown as Record<string, Deger>)
    : undefined;
  return (
    <div>
      {/*  Durak kotları binanın tablosundadır ( Trafik hesabı → Katlar ):  kartta asansörün hizmet
           ettiği duraklar salt okunur, yalnız kuyuya özgü kotlar girilir ( 17 Kas )  */}
      <KatGirisi
        h={dilim}
        kullanilan={kullanilan}
        daireli={!mrl}
        doseme={kot?.doseme ?? 0}
        etkin={() => undefined}
        yaz={yaz}
        kapsam="kuyu"
        duraklar={
          <div className="flex items-center gap-1.5 py-px" data-hizmet-araligi>
            <span className="min-w-0 flex-1 truncate text-[12px] text-metin-2">Hizmet ettiği duraklar</span>
            <span className="sayi text-right text-[12px] text-metin-2">
              {dilimKotlari.length
                ? `${kotYaz(dilimKotlari[0])} … ${kotYaz(dilimKotlari[dilimKotlari.length - 1])} · ${dilimKotlari.length} durak`
                : "—"}
            </span>
            <span className="w-5" />
          </div>
        }
      />
      {kotVar && (
        <Satir etiket="Tavan döşemesi kalınlığı" id={`${on}-tavan_dosemesi`}>
          <Girdi
            id={`${on}-tavan_dosemesi`}
            value={h.tavan_dosemesi ?? ""}
            birim="mm"
            placeholder={kot?.doseme_kural ? String(kot.doseme_kural) : undefined}
            onChange={(ev) => yaz("tavan_dosemesi", ev.target.value)}
          />
        </Satir>
      )}
      {(kot?.hata ?? []).map((x) => (
        <p key={x} className="mb-1 text-[12px] font-medium text-red">
          {x}
        </p>
      ))}
      {kotVar ? (
        <Satir etiket="Hk — Kuyu yüksekliği" id={`${on}-Hk`} ipucu="kotlardan">
          <output id={`${on}-Hk`} className="sayi block text-right text-[13px] text-metin-2">
            {typeof kot?.Hk === "number" ? `${sayiYaz(kot.Hk)} m` : "kuyu dibi ve kuyu tavanı kotu girilince"}
          </output>
        </Satir>
      ) : (
        (h.Hk ?? "").trim() !== "" && (
          <Satir etiket="Hk — Kuyu yüksekliği" id={`${on}-Hk`} ipucu="elle — kotlar girilince kotlardan">
            <Girdi id={`${on}-Hk`} value={h.Hk ?? ""} birim="m" onChange={(ev) => yaz("Hk", ev.target.value)} />
          </Satir>
        )
      )}
    </div>
  );
}

/*  ( 17 Kas — kullanıcı:  "kuyu genişliği avan hesapları kısmında, kuyu derinliği çizimler kısmında" )
    MİMARİ ve BİNA blokları Avan hesapları ile Çizimler adımında AYNI bileşen:  aynı kutular, aynı
    sıra.  Eskiden iki adımın sol paneli ayrı yazılmıştı:  kuyu derinliği yalnız Çizimler'de, kuyu
    genişliği hesapta asansörün alanları arasındaydı.  on:  kutuların kimlik öneki ( a · c — ölçüye
    tıklayınca odaklanan kutu c-… )  */
const MIMARI_KUTULARI = new Set(["Hk", "kuyu_genisligi"]);

function MimariKume({
  on,
  ad,
  h,
  yaz,
  mrl,
  kot,
  kat,
}: {
  on: string;
  ad: string;
  h: Ham;
  yaz: (k: string, d: string) => void;
  mrl: boolean;
  kot: React.ComponentProps<typeof AvanKatlar>["kot"];
  kat: React.ComponentProps<typeof AvanKatlar>["kat"];
}) {
  return (
    <Kume baslik={`${ad} · mimari`} alt="Mimari projeden okunan ölçüler;  asansörü program seçer">
      {[
        ["kuyu_genisligi", "Kuyu genişliği", "mm"],
        ["kuyu_derinligi", "Kuyu derinliği", "mm"],
      ].map(([k, e, b]) => (
        <Satir key={k} etiket={e} id={`${on}-${k}`}>
          <Girdi id={`${on}-${k}`} value={h[k] ?? ""} birim={b} onChange={(ev) => yaz(k, ev.target.value)} />
        </Satir>
      ))}
      <AvanKatlar on={on} h={h} yaz={yaz} mrl={mrl} kot={kot} kat={kat} />
    </Kume>
  );
}

function BinaKume({ on, ortak, yaz, mrl }: { on: string; ortak: Ham; yaz: (k: string, d: string) => void; mrl: boolean }) {
  return (
    <Kume baslik="Bina" alt="Bütün asansörler için bir kez">
      <Satir etiket="Makine dairesi yok ( MRL )" id={`${on}-mrl`}>
        <div className="flex justify-end">
          <Anahtar id={`${on}-mrl`} acik={mrl} degisti={(d) => yaz("mk_yok", String(d))} etiket="Makine dairesi yok" />
        </div>
      </Satir>
      {!mrl &&
        [
          ["mk_uzunluk", "Makine dairesi uzunluğu A", "mm"],
          ["mk_genislik", "Makine dairesi genişliği B", "mm"],
          //  16 Kas:  mimarın makine dairesi yüksekliği ( boşsa uygulamanın varsayılanı 3500 )
          ["md_yukseklik", "Makine dairesi iç yüksekliği", "mm"],
        ].map(([k, e, b]) => (
          <Satir key={k} etiket={e} id={`${on}-${k}`}>
            <Girdi
              id={`${on}-${k}`}
              value={ortak[k] ?? ""}
              birim={b}
              placeholder={k === "md_yukseklik" ? "3500" : undefined}
              onChange={(ev) => yaz(k, ev.target.value)}
            />
          </Satir>
        ))}
    </Kume>
  );
}

/**  Sunucunun adı gelmediyse ( bağlantı yok ) anahtarın okunur hâli:  "kuyu_duvar_kalinligi" →
     "Kuyu duvar kalinligi"  */
function okunurAd(k: string): string {
  const s = k.replace(/_/g, " ");
  return s.charAt(0).toLocaleUpperCase("tr-TR") + s.slice(1);
}

/**  Çizimin kabini karttakinden farklıysa ( kart boş, eksik ya da kabini standarda uymuyor ):  tek
     tıkla karta.  Standarda uyan kart kabiniyle çizim o kabinle kurulur ve düğme görünmez;  boş kutu
     ve uymayan kabin yerine hazır asansörünki ( sunucu:  avan_cizimi.cizimin_kabini ).  */
function KabinDoldur({
  h,
  yaz,
  kabin,
}: {
  h: Ham;
  yaz: (k: string, d: string) => void;
  kabin: { kabin_boyu: number; kabin_genisligi: number } | null | undefined;
}) {
  if (!kabin) return null;
  const ayni = (["kabin_boyu", "kabin_genisligi"] as const).every((k) => sayiOkuYerel(h[k]) === kabin[k]);
  if (ayni) return null;
  return (
    <button
      type="button"
      onClick={() => {
        yaz("kabin_boyu", String(kabin.kabin_boyu));
        yaz("kabin_genisligi", String(kabin.kabin_genisligi));
      }}
      className="mt-1 block w-full text-right text-[12px] font-medium text-vurgu-koyu hover:underline"
    >
      Çizimin kabini · {kabin.kabin_boyu} × {kabin.kabin_genisligi} mm
    </button>
  );
}

/**  Kutudaki sayı ( virgül de ondalık );  boş / okunamayan null  */
function sayiOkuYerel(v: string | undefined): number | null {
  const s = (v ?? "").trim().replace(",", ".");
  return s !== "" && Number.isFinite(Number(s)) ? Number(s) : null;
}

function HesaplarAdimi({
  p,
  setP,
  sec,
  ofis,
  kopru,
  sonuc,
  yukleniyor,
  trafikUlasilamadi,
  govde,
  bekleme,
  geri,
}: {
  govde: unknown;
  p: AvanProjesi;
  setP: React.Dispatch<React.SetStateAction<AvanProjesi>>;
  sec: Secenekler;
  ofis: Ham;
  kopru: AvanKoprusu | null;
  sonuc: AvanYaniti | undefined;
  yukleniyor: boolean;
  /**  Trafik isteği düştü:  köprü yok ama sebep eksik trafik girdisi değil  */
  trafikUlasilamadi: boolean;
  /**  Sonuçlar güncel değilken PDF'in beklemesinin sebebi  */
  bekleme?: string;
  geri: () => void;
}) {
  const [secili, setSecili] = useState(0);
  const [farkliAcik, setFarkliAcik] = useState(false);
  //  Trafik isteği düşünce de köprü yoktur:  "Önce trafik hesabı" demek yanıltıyordu
  //  ( 24 Eki ) — sebep üstteki bağlantı şeridinde, "Yeniden dene" orada
  if (!kopru)
    return (
      <div className="flex flex-1 items-center justify-center">
        <div className="max-w-sm text-center">
          <p className="text-[14px] font-semibold">{trafikUlasilamadi ? "Trafik hesabı alınamadı" : "Önce trafik hesabı"}</p>
          <p className="mt-1 text-[13px] text-metin-2">
            {trafikUlasilamadi
              ? "Sunucuya ulaşılamadı;  asansör adedi, kapasite ve hız trafik hesabından gelir."
              : "Asansör adedi, kapasite ve hız trafik hesabından gelir."}
          </p>
          {!trafikUlasilamadi && (
            <Dugme className="mt-4" onClick={geri}>
              Trafik hesabına dön
            </Dugme>
          )}
        </div>
      </div>
    );
  const asansorler = kopru.asansorler.slice(0, AVAN_AZAMI);
  const i = Math.min(secili, asansorler.length - 1);
  const h = p.avanAsansorleri[i] ?? {};
  const ad = (j: number) => p.avanAsansorleri[j]?.tanim?.trim() || `Asansör ${j + 1}`;
  //  Durak kotu / kat adı / giriş katı binanındır:  bütün kartlara ( lib/avan.kartaYaz )
  const ay = (k: string, d: string) => setP((q) => kartaYaz(q, i, k, d));
  const oy = (k: string, d: string) => setP((q) => ({ ...q, ortak: { ...q.ortak, [k]: d } }));
  const asonuc = sonuc?.asansorler?.find((x) => x.no === i + 1);
  const mrl = (p.ortak.mk_yok ?? "true") === "true";
  const farkliDolu = AVAN_OFISTEN_FARKLI.filter((a) => (h[a.k] ?? "").trim()).length;

  return (
    <Duzen
      sol={
        <>
          <div className="flex flex-wrap items-center gap-1 border-b border-cizgi px-4 py-3">
            {asansorler.map((a, j) => (
              <button
                key={j}
                type="button"
                onClick={() => setSecili(j)}
                aria-current={j === i ? "true" : undefined}
                className={cn(
                  "rounded-orta px-2.5 py-1.5 text-left text-[12.5px] hover:bg-black/[0.04]",
                  j === i && "bg-vurgu-acik text-vurgu-koyu hover:bg-vurgu-acik",
                )}
              >
                <span className="block max-w-28 truncate font-medium">{ad(j)}</span>
                <span className="sayi text-[11px] text-metin-3">
                  {a.P} kişi · {sayiYaz(a.V)} m/s
                </span>
              </button>
            ))}
          </div>
          {kopru.asansorler.length > AVAN_AZAMI && (
            <p className="border-b border-uyari-cizgi bg-uyari-acik px-4 py-2 text-[12px] text-uyari">
              Trafik {kopru.asansorler.length} asansör veriyor;  avan en çok {AVAN_AZAMI} asansör hesaplar.
            </p>
          )}
          <Kume baslik={`${ad(i)} · asansör`} alt="Kapasite ve hız trafikten;  değiştirmek için trafiğe dönün">
            <Satir etiket="Kapasite · hız" id="a-kh" ipucu="trafikten">
              <span className="sayi text-right text-[13px] text-metin-2">
                {asansorler[i].P} kişi · {sayiYaz(asansorler[i].V)} m/s
              </span>
            </Satir>
            <Satir etiket="Makine tipi" id="a-mt">
              <Secim
                id="a-mt"
                etiket="Makine tipi"
                deger={h.makine_tipi || AVAN_SECIM_VARSAYILANI.makine_tipi}
                degisti={(d) => ay("makine_tipi", d)}
                secenekler={Object.keys(sec.makine_tipleri).map((x) => ({ deger: x, ad: x }))}
              />
            </Satir>
            {AVAN_TEMEL.filter((a) => !MIMARI_KUTULARI.has(a.k)).map((a) =>
              a.k === "kabin_genisligi" ? (
                <div key={a.k}>
                  <AvanAlanSatiri a={a} sec={sec} ofis={ofis} h={h} yaz={ay} mrl={mrl} />
                  <KabinDoldur h={h} yaz={ay} kabin={sonuc?.kotlar?.[i]?.kabin} />
                </div>
              ) : (
                <AvanAlanSatiri key={a.k} a={a} sec={sec} ofis={ofis} h={h} yaz={ay} mrl={mrl} />
              ),
            )}
            <button
              type="button"
              onClick={() => setFarkliAcik(!farkliAcik)}
              aria-expanded={farkliAcik}
              className="mt-1 inline-flex items-center gap-1 text-[12px] font-medium text-metin-2 hover:text-metin"
            >
              <ChevronRight className={cn("size-3 transition-transform", farkliAcik && "rotate-90")} />
              Ofis standardından farklı değerler · {AVAN_OFISTEN_FARKLI.length}
              {farkliDolu > 0 && <Rozet tur="vurgu">{farkliDolu} dolu</Rozet>}
            </button>
            {farkliAcik && (
              <div className="space-y-2 border-l border-cizgi pl-3">
                <p className="text-[12px] text-metin-3">Boş bırakılan ofis standardıdır;  yalnız bu asansörde farklıysa doldurun.</p>
                {AVAN_OFISTEN_FARKLI.map((a) => (
                  <AvanAlanSatiri key={a.k} a={a} sec={sec} ofis={ofis} h={h} yaz={ay} mrl={mrl} />
                ))}
              </div>
            )}
          </Kume>
          <MimariKume on="a" ad={ad(i)} h={h} yaz={ay} mrl={mrl} kot={sonuc?.kotlar?.[i]} kat={kopru.asansorler[i]?.kat} />
          <BinaKume on="a" ortak={p.ortak} yaz={oy} mrl={mrl} />
          <Kume baslik="Topraklama" alt="Temel topraklama hesabı için">
            {[
              ["temel_a", "Temel uzunluğu a", "m"],
              ["temel_b", "Temel genişliği b", "m"],
            ].map(([k, e, b]) => (
              <Satir key={k} etiket={e} id={`a-${k}`}>
                <Girdi id={`a-${k}`} value={p.ortak[k] ?? ""} birim={b} onChange={(ev) => oy(k, ev.target.value)} />
              </Satir>
            ))}
          </Kume>
        </>
      }
      sag={
        <>
          <div className="mb-4 flex items-end justify-between">
            <div>
              <p className="text-[12px] text-metin-3">{ad(i)}</p>
              <h1 className="text-[18px] font-semibold tracking-tight">Avan hesapları</h1>
            </div>
            <div className="flex items-center gap-2">
              {/*  Yenilenirken ekrandaki sonuç önceki girdinindir ( trafik adımı gibi )  */}
              {yukleniyor && <Loader2 className="size-4 animate-spin text-metin-3" />}
              <IndirDugmesi
                uc="avan-pdf"
                govde={govde}
                kapali={!!sonuc?.hata || !!sonuc?.engelleyici?.length}
                bekleme={bekleme}
              />
            </div>
          </div>
          {sonuc?.hata && <Iletiler iletiler={[sonuc.hata]} kirmizi />}
          <Iletiler iletiler={sonuc?.engelleyici ?? []} kirmizi />
          <Iletiler iletiler={(sonuc?.uyarilar ?? []).filter((u) => !(sonuc?.asansorler ?? []).some((x) => x.uyari === u))} />
          {asonuc && !asonuc.aktif ? (
            <div className="rounded-buyuk border border-uyari-cizgi bg-uyari-acik px-5 py-4">
              <p className="text-[13px] font-semibold text-uyari">Girdi tamamlanmadı</p>
              <p className="mt-1 text-[12.5px] text-metin-2">
                {String(asonuc.uyari ?? "")
                  .replace(/!+/g, "")
                  .replace(/^\s*\d+ NOLU ASANSÖR —\s*/i, "")
                  //  ( 17 Kas ) Başlık zaten "Girdi tamamlanmadı":  sunucunun metnindeki aynı söz atılır
                  .replace(/^\s*girdi tamamlanmad[ıi]\s*[·:—-]?\s*/i, "")
                  .trim()}
              </p>
            </div>
          ) : (
            <HesapBelgesi bolumler={asonuc?.bolumler ?? []} />
          )}
          <BinaHesabi baslik="Bina · makine dairesi" h={sonuc?.makine_dairesi} />
          <BinaHesabi baslik="Bina · temel topraklama" h={sonuc?.topraklama} />
        </>
      }
    />
  );
}

/**  Binaya ait hesap ( bir kez ):  uygulanmıyorsa ya da eksikse sebebi  */
function BinaHesabi({ baslik, h }: { baslik: string; h: AvanYaniti["topraklama"] }) {
  if (!h) return null;
  return (
    <div className="mt-6">
      <p className="mb-2 text-[12px] font-medium tracking-wide text-metin-3 uppercase">{baslik}</p>
      {h.aktif ? (
        <HesapBelgesi bolumler={h.bolumler ?? []} />
      ) : (
        <p className="rounded-orta border border-cizgi bg-yuzey px-4 py-3 text-[12.5px] text-metin-2">
          {String(h.uyari ?? "Uygulanmaz.")
            .replace(/!+/g, "")
            .trim()}
        </p>
      )}
    </div>
  );
}

/**  Sunucunun iletileri:  "ℹ" ile başlayan not ( mavi ), "⚠" uyarı, engelleyici kırmızı  */
function Iletiler({ iletiler, kirmizi }: { iletiler: string[]; kirmizi?: boolean }) {
  if (!iletiler.length) return null;
  return (
    <div className="mb-4 space-y-2">
      {iletiler.map((u) => {
        const not = u.trim().startsWith("ℹ");
        return (
          <p
            key={u}
            className={cn(
              "rounded-orta border px-4 py-2.5 text-[12.5px] whitespace-pre-line",
              kirmizi
                ? "border-red-cizgi bg-red-acik text-red"
                : not
                  ? "border-vurgu-cizgi bg-vurgu-acik text-vurgu-koyu"
                  : "border-uyari-cizgi bg-uyari-acik text-uyari",
            )}
          >
            {u.replace(/^[⚠ℹ!\s]+/, "").replace(/[\s!]+$/, "")}
          </p>
        );
      })}
    </div>
  );
}

/* ───────────────────────────── 3 · ÇİZİMLER */
/*  Avanda elde yalnız MİMARİ vardır:  kuyunun ölçüleri ve kotlar.  Sunucunun seçicisi
    ( uclar/avan_secici.py ) trafik hesabının kapasitesi ve hızıyla bu kuyuya doğrulanmış
    asansörü bulur;  çizimler uygulamanınkilerdir ( ürün yazıları olmadan ).  Asansör
    bulunamazsa çizim yoktur:  mimardan istenecek ölçüler ya da sebep gösterilir.  */
const MIMARI_ETIKET: Record<string, string> = {
  beyan_yuku: "Kapasite",
  beyan_hizi: "Hız",
  kuyu_genisligi: "Kuyu genişliği",
  kuyu_derinligi: "Kuyu derinliği",
  durak_kotlari: "Durak kotları",
  kuyu_dibi_kotu: "Kuyu dibi kotu",
  kuyu_tavani_kotu: "Kuyu tavanı kotu",
  md_zemini_kotu: "Makine dairesi zemini kotu",
};

function CizimlerAdimi({
  p,
  setP,
  kopru,
  girdi,
  sonuc,
  trafikUlasilamadi,
  geri,
  secili,
  setSecili,
  halleri,
}: {
  p: AvanProjesi;
  setP: React.Dispatch<React.SetStateAction<AvanProjesi>>;
  kopru: AvanKoprusu | null;
  /**  Avan hesabının isteği ( kartlar + ortak ) — seçici aynı girdiyi okur  */
  girdi: unknown;
  /**  Avan hesabının yanıtı:  kot tablosunun türetilenleri ( kotlar )  */
  sonuc: AvanYaniti | undefined;
  trafikUlasilamadi: boolean;
  geri: () => void;
  /**  Seçili asansör ( üstte tutulur:  paketin penceresi aranmamış asansörü açar )  */
  secili: number;
  setSecili: (i: number) => void;
  /**  Asansörlerin çizim durumu ( sekmelerde;  çizim istenmeyen kartta yok )  */
  halleri: Record<number, CizimHali>;
}) {
  const asansorler = (kopru?.asansorler ?? []).slice(0, AVAN_AZAMI);
  const i = Math.max(0, Math.min(secili, asansorler.length - 1));
  //  Seçici saniyeler sürebilir:  yazarken her tuşta istenmez
  const g = useGecikmeli(girdi, 500);
  //  Alanların adları ( elle ayar listesi ):  seçici yanıt vermeden de okunur ad ( 17 Kas )
  const sema = useQuery({ queryKey: ["alanlar"], queryFn: api.alanlar, staleTime: Infinity });
  const alanBilgisi = (k: string) => sema.data?.gruplar.flatMap((gr) => gr.alanlar).find((a) => a.anahtar === k);
  //  ARAMANIN AŞAMALARI ( 17 Kas ):  sunucu aramanın gerçek aşamalarını akıtır ( IsAsamalari );
  //  hangi girdinin, hangi asansörün araması olduğu da tutulur — eski aramanın aşaması görünmez
  const [arama, setArama] = useState<(IsDurumu & { g: unknown; i: number }) | null>(null);
  const cizim = useQuery({
    queryKey: ["avan-cizim", g, i],
    queryFn: ({ signal }) => {
      const bas = performance.now();
      setArama({ g, i, bas, d: null });
      return api.avanCizimleri(g, i, signal, (d) => setArama((x) => (x && x.bas === bas ? { ...x, d } : x)));
    },
    placeholderData: keepPreviousData,
    //  Yalnız oturmuş girdiyle:  trafik gelince ( köprü ) geciken değer bir süre eski
    //  ( asansörsüz ) girdidir — onunla istenirse "bu asansör yok" dönerdi
    enabled: !!kopru && g === girdi,
  });
  //  ÇİZİM SEÇİLİ ASANSÖRÜN ( 18 Kas — yayın öncesi denetim ):  sekme değişince yeni asansör aranırken
  //  önceki yanıt ( keepPreviousData ) ÖBÜR asansörünkiydi — B sekmesinde A'nın çizimi "yükleniyor" diye
  //  duruyor, üstünde değiştirilen ölçü ( ölçü kutusu ) ya da sürüklenen kapı A'nın isteğinden B'nin
  //  kartına yazılıyordu ( dar kuyuda arama dakikalar sürer ).  Önceki yanıt yalnız AYNI asansörünse
  //  gösterilir:  girdi değişirken çizim yerinde kalır, sekme değişince yeni asansörün araması görünür.
  const [yanitAsansoru, setYanitAsansoru] = useState<{ d: AvanCizimYaniti; i: number } | null>(null);
  if (cizim.data && !cizim.isPlaceholderData && (yanitAsansoru?.d !== cizim.data || yanitAsansoru.i !== i))
    setYanitAsansoru({ d: cizim.data, i });
  const r = cizim.isPlaceholderData && yanitAsansoru?.i !== i ? undefined : cizim.data;
  //  Süren arama ( bu girdinin, bu asansörün ):  GORUNME_ESIGI'nden uzun sürünce görünür
  const sureN = cizim.isFetching && arama && arama.g === g && arama.i === i ? arama : null;
  const gecen = useGecenSure(sureN);
  const asamalar = sureN && gecen >= GORUNME_ESIGI ? sureN : null;
  //  ÖLÇÜYE TIKLAMA ( 13 Kas ):  avanda çizim seçicinindir;  yalnız MİMARİDEN gelen ölçüler
  //  ( kuyu genişliği / derinliği, kotlar, tavan döşemesi, makine dairesi ) değişir — tıklanınca
  //  soldaki kutusu odaklanır.  Kaynağı uygulamanın ölçü ucu söyler ( seçicinin isteğiyle ).
  //  Seçim, yapıldığı girdi ve asansörle tutulur:  girdi değişince ( yeni çizim ) düşer —
  //  ölçünün sırası değişmiş olabilir
  //  ( 14 Kas ) ÖLÇÜ DEĞİŞTİRME:  seçicinin ölçüleri de ( ray – kapı, kaçıklıklar, karşı ağırlık … )
  //  tıklanınca uygulamanın ölçü kutusuyla değişir;  değer karta "elle ayar" olarak yazılır
  //  ( cizim_ayarlari ) ve seçici onu aynen kullanır.  tut:  kutudan değişiklik uygulandı —
  //  girdi değişse de kutu sonucu göstermek için açık kalır
  const [secim, setSecim] = useState<{ o: OlcuSecimi; girdi: unknown; asansor: number; tut?: boolean } | null>(null);
  const olcu = secim && (secim.tut || secim.girdi === girdi) && secim.asansor === secili ? secim.o : null;
  const setOlcu = (o: OlcuSecimi | null) => {
    setSecim(o && { o, girdi, asansor: secili });
    setBeklenen(null);
  };
  //  Kutunun yazdığı değişiklikten sonra beklenen istek ( kutu "girdi değişti" sanmasın )
  const [beklenen, setBeklenen] = useState<UygulamaIstegi | null>(null);
  const istek = r?.durum === "uygun" ? r.istek : undefined;
  const kaynak = useQuery({
    queryKey: ["avan-olcu", istek, olcu?.cizim, olcu?.index, olcu?.metin],
    queryFn: () => api.olcu(istek!, 0, olcu!.cizim, olcu!.index, olcu!.metin),
    enabled: !!olcu && !!istek,
  });
  //  KAPI BIRAKILDIĞI YERE KONAMADI ( seçici:  kapi_reddi ):  çizim eski kapısıyla gelir;  sebep
  //  söylenir, kartın kapı ayarı kaldırılır ( yoksa oda değişince kapı kendiliğinden sıçrardı )
  //  Ret yalnız bu asansörün kendi yanıtından ( 18 Kas ):  önceki yanıt ( keepPreviousData ) sekme
  //  değişince öbür asansörünkiydi — A'nın reddi B'nin kartındaki kapı ayarını siliyordu.  İleti de
  //  reddedilen asansörün sekmesinde görünür.
  const [kapiReddi, setKapiReddi] = useState<{ i: number; metin: string[] } | null>(null);
  const red = cizim.isPlaceholderData ? undefined : cizim.data?.kapi_reddi;
  //  Yeni ret yanıtı:  ileti durumu yanıt değişince ( işleme sırasında ) güncellenir
  const [gorulenRed, setGorulenRed] = useState(red);
  if (red !== gorulenRed) {
    setGorulenRed(red);
    if (red?.length) setKapiReddi({ i, metin: red });
  }
  useEffect(() => {
    if (!red?.length) return;
    setP((q) => {
      const { md_kapi_duvar: _d, md_kapi_konum: _k, ...kalan } = avanAyarlari(q.avanAsansorleri[i] ?? {});
      return kartaYaz(q, i, "cizim_ayarlari", avanAyarlariYaz(kalan));
    });
  }, [red, i, setP]);
  const yan = useRef<HTMLElement>(null);
  const mimari = olcu && kaynak.data?.aktif ? mimariKaynagi(kaynak.data.kaynaklar ?? []) : null;
  const hedef = mimari ? kutuSecicisi(mimari) : null;
  useEffect(() => {
    if (!hedef) return;
    const kutu = yan.current?.querySelector<HTMLInputElement>(hedef);
    kutu?.focus();
    kutu?.select();
    kutu?.scrollIntoView({ block: "nearest" });
  }, [hedef, olcu]);
  //  AYNI AİLEDE KAPI ARAMASI ( 8 Ara — kullanıcı:  "düğmeyle isteğe bağlı", "yalnız aynı aile" ):
  //  mimardan ölçü isteniyorsa kartın kapı ailesindeki öbür tipler ( kanat sayısı, açılış yönü ) de
  //  denenir — dakikalar sürebildiği için yalnız istenince.  Daha az ölçü isteyen tip bulunursa kartın
  //  elle ayarına yazılır ( kat_kapisi_tipi — sunucu:  avan_cizimi._kapi_beyani ):  çizim ve paket onunla,
  //  soldaki listeden kaldırılabilir.  Girdi ya da sekme değişince arama bırakılır.  ( kancalar erken
  //  dönüşten önce;  düğme ve yazıları kapiAra / kapiEk — aşağıda )
  const kapiAramasi = useAsamaliIs((v: { g: unknown; i: number }, s, ilerle) => api.avanCizimleri(v.g, v.i, s, ilerle, true));
  const kapiGecen = useGecenSure(kapiAramasi.durum);
  const [kapiSonucu, setKapiSonucu] = useState<{ g: unknown; i: number; hal: "bulundu" | "yok" | "yarim" | "hata"; tip?: string } | null>(
    null,
  );
  const kapiVazgec = kapiAramasi.vazgec;
  useEffect(() => () => kapiVazgec(), [g, i, kapiVazgec]);
  if (!kopru)
    return (
      <div className="flex flex-1 items-center justify-center">
        <div className="max-w-sm text-center">
          <p className="text-[14px] font-semibold">{trafikUlasilamadi ? "Trafik hesabı alınamadı" : "Önce trafik hesabı"}</p>
          <p className="mt-1 text-[13px] text-metin-2">Asansör adedi, kapasite ve hız trafik hesabından gelir.</p>
          {!trafikUlasilamadi && (
            <Dugme className="mt-4" onClick={geri}>
              Trafik hesabına dön
            </Dugme>
          )}
        </div>
      </div>
    );
  const h = p.avanAsansorleri[i] ?? {};
  const ad = (j: number) => p.avanAsansorleri[j]?.tanim?.trim() || `Asansör ${j + 1}`;
  //  Durak kotu / kat adı / giriş katı binanındır:  bütün kartlara ( lib/avan.kartaYaz )
  const ay = (k: string, d: string) => setP((q) => kartaYaz(q, i, k, d));
  const oy = (k: string, d: string) => setP((q) => ({ ...q, ortak: { ...q.ortak, [k]: d } }));
  const mrl = (p.ortak.mk_yok ?? "true") === "true";
  const guncel = g === girdi && cizim.isSuccess && !cizim.isFetching && !cizim.isPlaceholderData;
  const ayarlar = avanAyarlari(h);
  const ayarYaz = (d: Record<string, string>) => ay("cizim_ayarlari", avanAyarlariYaz(d));
  const kapiAra = () => {
    const v = { g, i };
    setKapiSonucu(null);
    kapiAramasi.mutate(v, {
      onSuccess: (y) => {
        const tip = y.kapi_tipi_secimi;
        if (y.kapi_aramasi === "bulundu" && tip) {
          setP((q) =>
            kartaYaz(q, v.i, "cizim_ayarlari", avanAyarlariYaz({ ...avanAyarlari(q.avanAsansorleri[v.i] ?? {}), kat_kapisi_tipi: tip })),
          );
          setKapiSonucu({ ...v, hal: "bulundu", tip });
        } else setKapiSonucu({ ...v, hal: y.kapi_aramasi === "yarim" || y.durum === "tamamlanmadi" ? "yarim" : "yok" });
      },
      onError: (e) => {
        if (!birakildiMi(e)) setKapiSonucu({ ...v, hal: "hata" });
      },
    });
  };
  const kapiSuruyor = !!kapiAramasi.durum && kapiAramasi.variables?.g === g && kapiAramasi.variables?.i === i;
  const kapiHal = kapiSonucu && kapiSonucu.g === g && kapiSonucu.i === i ? kapiSonucu.hal : null;
  const kapiEk = (
    <div data-kapi-aramasi className="mt-4 border-t border-cizgi pt-3">
      {kapiSuruyor ? (
        <IsAsamalari
          durum={kapiAramasi.durum!}
          gecen={kapiGecen}
          kucuk
          baslik="Aynı ailedeki kapı tipleri deneniyor…"
          sayac={(n) => `${n} yerleşim sınandı`}
          vazgec={kapiAramasi.vazgec}
        />
      ) : (
        <>
          <p className="text-[12.5px] text-metin-2">
            Kartın kapı ailesindeki öbür tipler ( kanat sayısı, açılış yönü ) daha az ölçü isteyebilir.  Trafik hesabı değişmez;  arama
            birkaç dakika sürebilir.
          </p>
          {kapiHal && kapiHal !== "bulundu" && (
            <p role="status" className="mt-1.5 text-[12.5px] font-medium text-metin">
              {kapiHal === "yok"
                ? "Aynı ailede daha az ölçü isteyen kapı tipi yok."
                : kapiHal === "yarim"
                  ? "Arama güvenlik süresinde bitmedi — yeniden deneyin."
                  : "Arama yapılamadı ( sunucuya ulaşılamadı )."}
            </p>
          )}
          <Dugme boy="kucuk" className="mt-2" onClick={kapiAra} disabled={kapiAramasi.isPending}>
            Aynı ailede öbür kapı tipleriyle dene
          </Dugme>
        </>
      )}
    </div>
  );
  //  MAKİNE DAİRESİ KAPISI SÜRÜKLENİR ( 17 Kas — uygulamadaki gibi, dört duvar arasında ):  duvarı
  //  ve köşeden uzaklığı kartın elle ayarına yazılır ( avan_secici.AYAR_GENEL )
  const kapiTasi = (duvar: string, konum: number) => {
    setKapiReddi(null);
    ayarYaz({ ...ayarlar, md_kapi_duvar: duvar, md_kapi_konum: String(konum) });
  };
  //  Kutunun değişikliği:  mimari ölçü kendi kutusuna ( kart / bina ), kalanı elle ayara
  const kutudanYaz = (d: { anahtar: string; deger: number }[]): UygulamaIstegi => {
    const karta: Record<string, string> = {};
    const binaya: Record<string, string> = {};
    const ayar: Record<string, string> = {};
    for (const x of d) {
      const v = kutuyaYaz(x.deger);
      if (KART_OLCULERI.has(x.anahtar)) karta[x.anahtar] = v;
      else if (BINA_OLCULERI.has(x.anahtar)) binaya[x.anahtar] = v;
      else ayar[x.anahtar] = v;
    }
    setP((q) => ({
      ...q,
      ortak: { ...q.ortak, ...binaya },
      avanAsansorleri: q.avanAsansorleri.map((a, j) =>
        j === i ? { ...a, ...karta, cizim_ayarlari: avanAyarlariYaz({ ...avanAyarlari(a), ...ayar }) } : a,
      ),
    }));
    const yeni: UygulamaIstegi = {
      ...istek!,
      asansorler: [{ ...istek!.asansorler[0], ...karta, ...ayar }],
      proje_geneli: { ...istek!.proje_geneli, ...binaya },
    };
    setBeklenen(yeni);
    setSecim((x) => x && { ...x, tut: true });
    return yeni;
  };


  return (
    <div className="flex min-h-0 flex-1">
      <aside ref={yan} className="w-[420px] shrink-0 overflow-y-auto border-r border-cizgi bg-yuzey">
        <div className="flex flex-wrap items-center gap-1 border-b border-cizgi px-4 py-3">
          {asansorler.map((a, j) => (
            <button
              key={j}
              type="button"
              onClick={() => setSecili(j)}
              aria-current={j === i ? "true" : undefined}
              className={cn(
                "rounded-orta px-2.5 py-1.5 text-left text-[12.5px] hover:bg-black/[0.04]",
                j === i && "bg-vurgu-acik text-vurgu-koyu hover:bg-vurgu-acik",
              )}
            >
              <span className="flex items-center gap-1.5">
                <span className="block max-w-28 truncate font-medium">{ad(j)}</span>
                {halleri[j] && <CizimHaliIsareti hal={halleri[j]} />}
              </span>
              <span className="sayi text-[11px] text-metin-3">
                {a.P} kişi · {sayiYaz(a.V)} m/s
              </span>
              {/*  Durum ekran okuyucuya adın SONUNDA ( işaret görsel ):  sekmenin adı "B 8 kişi …" diye
                   başlar — uçtan uca testler de onunla seçer  */}
              {halleri[j] && <span className="sr-only">, {HAL_METNI[halleri[j]]}</span>}
            </button>
          ))}
        </div>
        <MimariKume on="c" ad={ad(i)} h={h} yaz={ay} mrl={mrl} kot={sonuc?.kotlar?.[i]} kat={kopru.asansorler[i]?.kat} />
        {Object.keys(ayarlar).length > 0 && (
          <Kume baslik="Elle ayarlanan ölçüler" alt="Çizimde tıklayıp değiştirdikleriniz;  kalanını program seçer">
            <ul className="space-y-1">
              {Object.entries(ayarlar).map(([k, v]) => {
                const bilgi = r?.ayarlar?.find((x) => x.anahtar === k) ?? alanBilgisi(k);
                return (
                  <li key={k} className="flex items-center gap-2 text-[12.5px]">
                    <span className="min-w-0 flex-1 truncate">{(bilgi?.etiket ?? okunurAd(k)).replace(/\s*\(mm\)$/, "")}</span>
                    <span className="sayi">
                      {v} <span className="text-metin-3">{bilgi?.birim ?? ""}</span>
                    </span>
                    <Dugme
                      tur="hayalet"
                      boy="simge-kucuk"
                      aria-label={`${bilgi?.etiket ?? k} ayarını kaldır`}
                      onClick={() => ayarYaz(Object.fromEntries(Object.entries(ayarlar).filter(([x]) => x !== k)))}
                    >
                      <X />
                    </Dugme>
                  </li>
                );
              })}
            </ul>
            <Dugme boy="kucuk" className="mt-2" onClick={() => ayarYaz({})}>
              Hepsini kaldır — program seçsin
            </Dugme>
          </Kume>
        )}
        <BinaKume on="c" ortak={p.ortak} yaz={oy} mrl={mrl} />
      </aside>
      <main className="relative flex min-w-0 flex-1 flex-col overflow-hidden">
        {cizim.error ? (
          <CizimIletisi baslik="Sunucuya ulaşılamadı" kirmizi>
            <Dugme className="mt-3" onClick={() => void cizim.refetch()} disabled={cizim.isFetching}>
              {cizim.isFetching && <Loader2 className="animate-spin" />} Yeniden dene
            </Dugme>
          </CizimIletisi>
        ) : r?.durum === "tamamlanmadi" ? (
          //  Arama güvenlik süresinde bitmedi ( 16 Kas — bütçe sınama sayısıdır, saat değil:  süre
          //  yalnız sunucuyu korur ) — "sığmıyor" denmez, sonuç bilinmiyor;  yeniden denenir
          <CizimIletisi baslik="Asansör araması tamamlanamadı" alt={r.hata ?? ""} kirmizi>
            <Dugme className="mt-3" onClick={() => void cizim.refetch()} disabled={cizim.isFetching}>
              {cizim.isFetching && <Loader2 className="animate-spin" />} Yeniden dene
            </Dugme>
          </CizimIletisi>
        ) : !r && asamalar ? (
          <div className="flex flex-1 items-center justify-center overflow-y-auto p-8">
            <AramaKarti durum={asamalar} gecen={gecen} />
          </div>
        ) : !r ? (
          <CizimIletisi
            baslik="Asansör seçiliyor…"
            alt="Kuyuya uyan asansör aranıyor;  çoğunlukla birkaç saniye, dar kuyuda mimardan istenecek ölçü aranırken bir – iki dakika sürebilir."
            donuyor
          />
        ) : r.durum === "uygun" && r.cizim?.cizimler?.length ? (
          <>
            {!!r.acik_bolum_adlari?.length && (
              <p className="border-b border-cizgi bg-yuzey px-4 py-1.5 text-[12px] text-metin-2">
                <Info className="mr-1 inline size-3.5 align-[-2px]" />
                Uygulama projesinde çözülecek:  {r.acik_bolum_adlari.join(" · ")} ( ürün seçimi — avan çizimini etkilemez ).
              </p>
            )}
            {/*  Çizimi durdurmayan notlar ( 27 Kas — kuyu dibinde sabit merdivene yer yok:  hangi merdivenin
                 seçileceği;  paftada VERİLER'in NOTLAR'ında da )  */}
            {(r.cizim.notlar ?? []).map((n) => (
              <p key={n} data-cizim-notu className="border-b border-cizgi bg-yuzey px-4 py-1.5 text-[12px] text-metin-2">
                <Info className="mr-1 inline size-3.5 align-[-2px]" />
                {n}
              </p>
            ))}
            {olcu && kaynak.data && mimari && (
              <p role="status" className="border-b border-cizgi bg-yuzey px-4 py-1.5 text-[12px] text-metin-2">
                <Info className="mr-1 inline size-3.5 align-[-2px]" />
                <span className="sayi font-medium text-metin">{olcu.metin}</span>
                {` — mimariden:  ${[...new Set((kaynak.data.kaynaklar ?? []).map((k) => k.etiket))].join(" · ")}.  `}
                {/*  Durak kotları binanın tablosundadır ( 17 Kas ):  kartta kutusu yoktur  */}
                {mimari.anahtar === "durak_kotlari" ? "Trafik hesabı → Katlar tablosundan değiştirin." : "Soldaki kutudan değiştirin."}
              </p>
            )}
            {kapiSonucu?.hal === "bulundu" && kapiSonucu.i === i && (
              <p role="status" data-kapi-bulundu className="flex items-start gap-2 border-b border-cizgi bg-yuzey px-4 py-1.5 text-[12px] text-metin-2">
                <Info className="mt-px size-3.5 shrink-0" />
                <span className="flex-1">
                  <span className="font-medium text-metin">Kat kapısı tipi {kapiSonucu.tip} seçildi</span> ( aynı aile — trafik hesabı
                  değişmez ).  Soldaki elle ayarlardan kaldırılabilir.
                </span>
                <button type="button" aria-label="Kapat" className="shrink-0 text-metin-2 hover:text-metin" onClick={() => setKapiSonucu(null)}>
                  <X className="size-3.5" />
                </button>
              </p>
            )}
            {kapiReddi?.i === i && (
              <p role="alert" data-kapi-reddi className="flex items-start gap-2 border-b border-cizgi bg-yuzey px-4 py-1.5 text-[12px] text-metin-2">
                <CircleAlert className="mt-px size-3.5 shrink-0 text-[#f79009]" />
                <span className="flex-1">
                  <span className="font-medium text-metin">Kapı oraya konamıyor, eski yerinde bırakıldı.</span> {kapiReddi.metin.join("  ")}
                </span>
                <button type="button" aria-label="Kapat" className="shrink-0 text-metin-2 hover:text-metin" onClick={() => setKapiReddi(null)}>
                  <X className="size-3.5" />
                </button>
              </p>
            )}
            <div className="relative min-h-0 flex-1 overflow-hidden">
              <Suspense fallback={null}>
                <Tuval
                  cizimler={r.cizim.cizimler}
                  durum={guncel ? "guncel" : "yukleniyor"}
                  secili={olcu}
                  olcuSec={(o) => setOlcu(o)}
                  kapiTasi={mrl ? null : kapiTasi}
                >
                  {(konum) =>
                    //  Mimariden gelen ölçü soldaki kutusundan;  kalanı ölçü kutusundan ( elle ayar )
                    olcu &&
                    konum &&
                    istek &&
                    !mimari &&
                    (secim?.tut || kaynak.data?.aktif) && (
                      <OlcuKutusu
                        key={`${olcu.cizim}:${olcu.index}:${olcu.metin}`}
                        istek={istek}
                        //  Ekrandaki çizim eski girdininse ( yenisi aranıyor ) kutu yazmaz:  "ölçüye
                        //  yeniden tıklayın" der — uygulamanın ölçü kutusuyla aynı kural ( 18 Kas )
                        guncel={beklenen ?? (guncel ? istek : null)}
                        asansor={0}
                        olcu={olcu}
                        konum={konum}
                        kapat={() => setOlcu(null)}
                        yaz={(d) => kutudanYaz(d)}
                        kilitli={(k) => AVAN_KILITLI.has(k.anahtar) || (k.yer === "proje" && !BINA_OLCULERI.has(k.anahtar))}
                        kilitNotu="Kabin Hesaplar adımındaki avan kartından, kapı ve hız trafik hesabından;  durak kotları Trafik hesabındaki Katlar tablosundan, kuyu kotları soldan değişir."
                      />
                    )
                  }
                </Tuval>
              </Suspense>
            </div>
          </>
        ) : (
          <CizimSonucu
            r={r}
            donuyor={!guncel}
            kapiEk={kapiEk}
            kartaUygula={() => {
              //  Kapı önerisi trafik hesabının sütununa ( tek tipte bütün sütunlara ), kalanı avan kartına
              const karta = Object.fromEntries((r.beyan ?? []).filter((b) => b.yer !== "trafik").map((b) => [b.kart, b.yeni]));
              const trafige = Object.fromEntries((r.beyan ?? []).filter((b) => b.yer === "trafik").map((b) => [b.kart, b.yeni]));
              const sutun = asansorler[i]?.sutun ?? null;
              setP((q) => ({
                ...q,
                avanAsansorleri: q.avanAsansorleri.map((a, j) => (j === i ? { ...a, ...karta } : a)),
                trafikAsansorleri: Object.keys(trafige).length
                  ? q.trafikAsansorleri.map((t, j) => (sutun === null || j === sutun ? { ...t, ...trafige } : t))
                  : q.trafikAsansorleri,
              }));
            }}
          />
        )}
        {/*  Eski sonuç görünürken yenisi aranıyor:  aşamalar köşede  */}
        {r && asamalar && (
          <div className="pointer-events-none absolute top-14 right-3 z-20">
            <AramaKarti durum={asamalar} gecen={gecen} kucuk />
          </div>
        )}
      </main>
    </div>
  );
}

/**  Avanda mimariden gelen girdiler ( kart + bina ) — çizimde yalnız bunların ölçüsü değişir  */
const MIMARI_GIRDILERI = new Set([
  "kuyu_genisligi",
  "kuyu_derinligi",
  "durak_kotlari",
  "kuyu_dibi_kotu",
  "kuyu_tavani_kotu",
  "md_zemini_kotu",
  "tavan_dosemesi",
  "mk_uzunluk",
  "mk_genislik",
  "md_yukseklik",
]);

/**  Ölçü kutusunun değişikliği nereye yazılır:  kartın mimari kutuları · binanın kutuları ·
     ( kalanı ) kartın elle ayarları  */
const KART_OLCULERI = new Set(["kuyu_genisligi", "kuyu_derinligi", "tavan_dosemesi"]);
const BINA_OLCULERI = new Set(["mk_uzunluk", "mk_genislik", "md_yukseklik"]);
/**  Avan çiziminde ölçü kutusundan DEĞİŞMEYEN kaynaklar:  kartın kabini, trafik hesabının kapısı /
     hızı, kartın askısı ve makine tipi, kot tablosu  */
const AVAN_KILITLI = new Set([
  "beyan_yuku",
  "beyan_hizi",
  "kabin_genisligi",
  "kabin_derinligi",
  "kabin_ic_yuksekligi",
  "kapi_genisligi",
  "kapi_yuksekligi",
  "kat_kapisi_tipi",
  "aski_orani",
  "makine_tipi",
  "durak_adedi",
  "seyir_mesafesi",
  "durak_kotlari",
  "kuyu_dibi_kotu",
  "kuyu_tavani_kotu",
  "md_zemini_kotu",
]);

/**  Ölçünün odaklanacak kaynağı:  ölçüyü belirleyen girdilerin HEPSİ mimaridense ( ofis
     standardı sayılmaz ) değiştirilebilen ilki, yoksa sonuncusu ( kat arasında üstteki
     durak );  bir tanesi bile seçicininse null — ölçü avanda değişmez.  */
function mimariKaynagi(kaynaklar: OlcuKaynagi[]): OlcuKaynagi | null {
  const girdiler = kaynaklar.filter((k) => k.yer !== "ofis");
  if (!girdiler.length || !girdiler.every((k) => MIMARI_GIRDILERI.has(k.anahtar))) return null;
  return girdiler.find((k) => k.degistirilir) ?? girdiler[girdiler.length - 1];
}

/**  Kaynağın soldaki kutusu ( Çizimler adımı:  kimlikler "c-…", kot tablosunun etiketleri )  */
function kutuSecicisi(k: OlcuKaynagi): string {
  if (k.anahtar === "durak_kotlari") return `[aria-label="${(k.durak ?? 0) + 1}. durağın kotu"]`;
  if (k.anahtar === "kuyu_dibi_kotu") return '[aria-label="Kuyu dibi kotu"]';
  if (k.anahtar === "kuyu_tavani_kotu") return '[aria-label^="Kuyu tavanı kotu"]';
  if (k.anahtar === "md_zemini_kotu") return '[aria-label="Makine dairesi zemini kotu"]';
  return `#c-${k.anahtar}`;
}

/**  Çizim alanının ortasındaki ileti ( bekleme, hata, çizim çıkmayan sonuçlar )  */
function CizimIletisi({
  baslik,
  alt,
  kirmizi,
  donuyor,
  children,
}: {
  baslik: string;
  alt?: string;
  kirmizi?: boolean;
  donuyor?: boolean;
  children?: React.ReactNode;
}) {
  return (
    <div className="flex flex-1 items-center justify-center overflow-y-auto p-8">
      <div className="w-full max-w-xl">
        <p className={cn("flex items-center gap-2 text-[15px] font-semibold", kirmizi && "text-red")}>
          {donuyor && <Loader2 className="size-4 animate-spin text-metin-3" />}
          {baslik}
        </p>
        {alt && <p className="mt-1 text-[13px] text-metin-2">{alt}</p>}
        {children}
      </div>
    </div>
  );
}

/**  Denenip kullanılmayan yerleşimin sorunları ( 27 Kas — ağırlık arkadaki düzeni kuyu dibi
     merdiveni bağlıyordu;  ekran yalnız yandakinin ölçüsünü söylüyordu, sebep görünmüyordu )  */
function DenenenYerlesim({ r }: { r: AvanCizimYaniti }) {
  if (!r.denenen?.length && !r.secenek?.length) return null;
  return (
    <div className="mt-4" aria-label="Denenen öbür yerleşim">
      {(r.secenek ?? []).map((x) => (
        <div key={`s-${x.yerlesim}`} aria-label="Öbür yerleşimin isteği" className="mb-3 rounded-orta border border-cizgi px-4 py-3">
          <p className="text-[13px] font-semibold text-metin-2">
            {x.kosul_yazi ? `Ya da kartta ${x.kosul_yazi} kalırsa ( karşı ${x.yerlesim} ), mimardan:` : `Ya da karşı ${x.yerlesim}:`}
          </p>
          {x.gereken.map((g) => (
            <p key={g.anahtar} className="mt-1 text-[13px] text-metin-2">
              {g.etiket}:  <span className="sayi">{g.eski ?? "—"}</span> → <span className="sayi">{g.yeni}</span>
            </p>
          ))}
        </div>
      ))}
      {(r.denenen ?? []).map((x) => (
        <div key={x.yerlesim}>
          <p className="text-[13px] font-semibold text-metin-2">
            Karşı {x.yerlesim} mimarın bugünkü ölçüleriyle kurulmadı:
          </p>
          <ul className="mt-1 list-disc space-y-1 pl-5 text-[12.5px] text-metin-2">
            {x.nedenler.map((n) => (
              <li key={n}>{n}</li>
            ))}
          </ul>
        </div>
      ))}
    </div>
  );
}

/**  Çizim çıkmayan sonuçlar:  eksik mimari, mimardan istenecek ölçüler, sığmayan kuyu  */
function CizimSonucu({
  r,
  donuyor,
  kartaUygula,
  kapiEk,
}: {
  r: AvanCizimYaniti;
  donuyor: boolean;
  kartaUygula: () => void;
  /**  "gereken"de aynı ailede kapı araması ( düğme, aşamaları, sonucu )  */
  kapiEk?: React.ReactNode;
}) {
  if (r.durum === "beyan")
    return (
      <CizimIletisi
        baslik={
          r.beyan_turu === "kabin"
            ? "Avan kartındaki kabin standarda uymuyor"
            : r.beyan_turu === "kapi"
              ? "Trafik hesabının kapısıyla bu kuyuya asansör kurulamadı"
              : "Avan hesabının askısıyla bu kuyuya asansör kurulamadı"
        }
        alt={
          r.beyan_turu === "kapi"
            ? "Çizim, trafik hesabında seçilen kapı genişliğini ve tipini kullanır;  trafik sayfası ile pafta aynı kapıyı gösterir.  Trafik hesabında aşağıdaki seçilirse çizim çıkar ( trafik hesabı da buna göre yenilenir — kapı süreleri değişir )."
            : r.beyan_turu === "kabin"
            ? "Çizim avan kartının kabinini kullanır — kabin TS EN 81-20'ye uyuyorsa;  hesap sayfası ile pafta aynı kabini gösterir.  Kart aşağıdaki ölçülere ( hazır asansörün kabini ) ya da standarda uyan başka bir kabine getirilince çizim çıkar ( kabin aydınlatması hesabı da buna göre yenilenir )."
            : "Çizim, avan hesabındaki askı oranını ve makine tipini kullanır;  hesap sayfası ile pafta aynı asansörü gösterir.  Avan kartında aşağıdaki seçilirse çizim çıkar ( motor gücü hesabı da buna göre yenilenir )."
        }
        donuyor={donuyor}
      >
        {r.beyan_turu === "kabin" && (r.nedenler ?? []).length > 0 && (
          <ul className="mt-3 list-disc space-y-1 pl-5 text-[13px] text-metin-2">
            {(r.nedenler ?? []).map((n) => (
              <li key={n}>{n}</li>
            ))}
          </ul>
        )}
        <div className="mt-4 overflow-hidden rounded-orta border border-uyari-cizgi">
          {(r.beyan ?? []).map((b) => (
            <div key={b.kart} className="border-b border-uyari-cizgi bg-uyari-acik px-4 py-3 last:border-b-0">
              <p className="text-[13px] font-semibold text-uyari">
                {b.etiket}:  <span className="sayi">{b.eski_yazi}</span> → <span className="sayi">{b.yeni_yazi}</span>
              </p>
            </div>
          ))}
        </div>
        <Dugme className="mt-3" onClick={kartaUygula} disabled={donuyor}>
          {r.beyan_turu === "kapi" ? "Trafik hesabına uygula" : "Avan kartına uygula"}
        </Dugme>
        <DenenenYerlesim r={r} />
      </CizimIletisi>
    );
  if (r.durum === "eksik")
    return (
      <CizimIletisi baslik="Mimari ölçüler eksik" alt="Çizim için soldaki alanlar doldurulmalı:" donuyor={donuyor}>
        <ul className="mt-3 list-disc space-y-1 pl-5 text-[13px] text-metin-2">
          {(r.eksik ?? []).map((k) => (
            <li key={k}>{MIMARI_ETIKET[k] ?? k}</li>
          ))}
        </ul>
      </CizimIletisi>
    );
  if (r.durum === "gereken")
    return (
      <CizimIletisi
        baslik="Mimari ölçü yetmiyor — mimardan istenecek"
        alt="Çizim, kuyu ve makine dairesi aşağıdaki ölçülere getirilince çıkar.  Asansör trafik hesabının kapasitesindedir;  kabin avan kartınınkidir, seçici küçültmez ( kartta standarda uyan daha küçük kabinle de denenebilir )."
        donuyor={donuyor}
      >
        <div className="mt-4 overflow-hidden rounded-orta border border-uyari-cizgi">
          {(r.gereken ?? []).map((g) => (
            <div key={g.anahtar} className="border-b border-uyari-cizgi bg-uyari-acik px-4 py-3 last:border-b-0">
              <p className="text-[13px] font-semibold text-uyari">
                {g.etiket}:  <span className="sayi">{g.eski ?? "—"}</span> → <span className="sayi">{g.yeni}</span>
              </p>
              {g.sebep && (
                <p className="mt-1 text-[12.5px] text-metin-2">
                  {r.yerlesim ? `Karşı ${r.yerlesim}:  ` : ""}
                  {g.sebep}
                </p>
              )}
            </div>
          ))}
        </div>
        {r.yarim === "sure" && (
          <p role="status" data-yarim className="mt-2 text-[12.5px] text-metin-2">
            <Info className="mr-1 inline size-3.5 align-[-2px]" />
            Daha küçük ölçü aranırken güvenlik süresi doldu:  bu ölçüler doğrulandı ve yeter, ama daha küçüğü de olabilir.
          </p>
        )}
        <DenenenYerlesim r={r} />
        {kapiEk}
      </CizimIletisi>
    );
  if (r.durum === "sigmaz")
    return (
      <CizimIletisi
        baslik="Bu kuyuya asansör sığmıyor"
        alt={`Mimardan istenecek ölçü de bulunamadı.  Sebepler${r.yerlesim ? ` ( karşı ${r.yerlesim} )` : ""}:`}
        kirmizi
        donuyor={donuyor}
      >
        <ul className="mt-3 list-disc space-y-1 pl-5 text-[13px] text-metin-2">
          {(r.nedenler ?? []).map((n) => (
            <li key={n}>{n}</li>
          ))}
        </ul>
        <DenenenYerlesim r={r} />
      </CizimIletisi>
    );
  if (r.durum === "paket_yok" && r.hiz)
    return (
      <CizimIletisi
        baslik="Bu hızda avan çizimi çıkmaz"
        alt={`Avan çizimi ${(r.hizlar ?? []).map((v) => String(v).replace(".", ",")).join(" · ")} m/s hızlarda çıkar;  bu hız uygulama projesinin hız listesinde yok.  Avan hesabı etkilenmez.`}
        donuyor={donuyor}
      />
    );
  if (r.durum === "paket_yok")
    return (
      <CizimIletisi
        baslik="Bu kapasite için hazır asansör yok"
        alt="Avan çizimi 6, 8, 10, 13, 16, 20, 25 ve 30 kişilik asansörlerde çıkar ( 450 · 630 · 800 · 1000 · 1275 · 1600 · 2000 · 2500 kg )."
        donuyor={donuyor}
      />
    );
  return <CizimIletisi baslik="Çizim kurulamadı" alt={r.hata ?? ""} kirmizi donuyor={donuyor} />;
}

/* ───────────────────────────── 4 · KAPAK */
function KapakAdimi({
  p,
  setP,
  sec,
  kapak,
  bekleme,
}: {
  p: AvanProjesi;
  setP: React.Dispatch<React.SetStateAction<AvanProjesi>>;
  sec: Secenekler;
  kapak: Record<string, string>;
  /**  Hesaptan gelen alanlar güncel değilken PDF'in beklemesinin sebebi  */
  bekleme?: string;
}) {
  const turetilen = new Set<string>(sec.kapak_turetilen);
  const gecikmeli = useGecikmeli(kapak, 600);
  const onizleme = useQuery({
    queryKey: ["kapak-pdf", gecikmeli],
    enabled: !!gecikmeli.project_title,
    placeholderData: keepPreviousData,
    queryFn: async () => {
      let r: Response;
      try {
        r = await fetch("/api/indir/kapak-pdf", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ kapak: gecikmeli }),
        });
      } catch {
        throw new Error("Sunucuya ulaşılamadı — önizleme alınamadı.");
      }
      //  Sunucu reddederse JSON ileti gelir:  PDF diye çizilmesin, sebebi görünsün
      if ((r.headers.get("Content-Type") || "").includes("application/json")) {
        let j: { hata?: unknown };
        try {
          j = await r.json();
        } catch {
          throw new Error(`Sunucunun yanıtı okunamadı ( ${r.status} ) — önizleme alınamadı.`);
        }
        throw new Error(Array.isArray(j.hata) ? j.hata.join(" ") : String(j.hata ?? "Kapak üretilemedi"));
      }
      //  JSON olmayan hata da ( ağ geçidi 502 / 504 ):  sayfası PDF diye çizilmeye
      //  çalışılıyor, önizleme sonsuza dek dönüyordu ( 24 Eki )
      if (!r.ok) throw new Error(`Sunucu yanıt vermedi ( ${r.status} ) — önizleme alınamadı.`);
      //  Yanıt inerken bağlantı koparsa tarayıcının iletisi ( "network error" ) değil
      try {
        return await r.arrayBuffer();
      } catch {
        throw new Error("Önizleme inerken bağlantı koptu — önizleme alınamadı.");
      }
    },
  });
  return (
    <Duzen
      sol={
        <>
          {KAPAK_GRUPLARI.map((k) => (
            <Kume key={k.baslik} baslik={k.baslik} alt={k.baslik === "Asansör" ? "Boş bırakılanlar hesaptan gelir;  yazarsanız sizinki geçer" : undefined}>
              {k.alanlar.map(([a, e]) => (
                <Satir key={a} etiket={e} id={`k-${a}`}>
                  <Girdi
                    id={`k-${a}`}
                    yazi
                    value={p.kapak[a] ?? ""}
                    maxLength={200}
                    placeholder={turetilen.has(a) ? (kapak[a] ?? "hesaptan") : ""}
                    onChange={(ev) => setP((q) => ({ ...q, kapak: { ...q.kapak, [a]: ev.target.value } }))}
                  />
                </Satir>
              ))}
            </Kume>
          ))}
        </>
      }
      sag={
        <>
          <div className="mb-4 flex items-end justify-between">
            <div>
              <p className="text-[12px] text-metin-3">Sunucunun ürettiği PDF — paketteki kapağın aynısı</p>
              <h1 className="text-[18px] font-semibold tracking-tight">Kapak</h1>
            </div>
            <IndirDugmesi uc="kapak-pdf" govde={{ kapak }} kapali={!kapak.project_title} bekleme={bekleme} />
          </div>
          <div className="overflow-hidden rounded-buyuk border border-cizgi bg-yuzey shadow-panel">
            {onizleme.error ? (
              <div
                role="alert"
                className="flex h-[calc(100dvh-170px)] flex-col items-center justify-center gap-3 px-8 text-center text-[13px] text-red"
              >
                {onizleme.error.message}
                <Dugme onClick={() => onizleme.refetch()} disabled={onizleme.isFetching}>
                  {onizleme.isFetching && <Loader2 className="animate-spin" />} Yeniden dene
                </Dugme>
              </div>
            ) : kapak.project_title ? (
              <div className="h-[calc(100dvh-170px)]">
                <Suspense fallback={null}>
                  <PdfOnizleme veri={onizleme.data} />
                </Suspense>
              </div>
            ) : (
              <div className="flex h-[calc(100dvh-170px)] items-center justify-center text-[13px] text-metin-3">
                Önizleme için kapak başlığını yazın
              </div>
            )}
          </div>
        </>
      }
    />
  );
}

/**  bekleme:  belge ekrandaki sonuçlardan kuruluyor ve onlar güncel değil — sebebi ( düğme kapalı )  */
function IndirDugmesi({ uc, govde, kapali, bekleme }: { uc: string; govde: unknown; kapali?: boolean; bekleme?: string }) {
  const m = useMutation({ mutationFn: () => indir(uc, govde) });
  //  Sunucunun reddi düğmenin yanında okunur ( yalnız ipucunda kalmasın )
  return (
    <span className="flex max-w-md items-center gap-2">
      {m.data?.hata && <span className="text-right text-[12px] leading-snug text-red">{m.data.hata}</span>}
      <Ipucu metin={bekleme ?? "PDF olarak indir"}>
        <Dugme onClick={() => m.mutate()} disabled={kapali || !!bekleme || m.isPending} title={bekleme}>
          {m.isPending ? <Loader2 className="animate-spin" /> : <Download />} PDF
        </Dugme>
      </Ipucu>
    </span>
  );
}

/**  Avan paketinin kendi adımları ( sunucu:  avan_uclari.PAKET_ASAMALARI );  öbürleri asansörün araması  */
const PAKET_ADIMLARI = new Set(["hesaplar", "hazir", "sayfalar", "cizimler", "dwg", "pdf"]);

/**  Asansör aramasının aşamaları ( Çizimler adımı ):  çizimler kurulurken başlık değişir  */
function AramaKarti({ durum, gecen, kucuk }: { durum: IsDurumu; gecen: number; kucuk?: boolean }) {
  return (
    <IsAsamalari
      durum={durum}
      gecen={gecen}
      kucuk={kucuk}
      baslik={(son) => (son?.kod === "cizim" ? "Çizimler kuruluyor…" : "Asansör seçiliyor…")}
      sayac={(n) => `${n} yerleşim sınandı`}
      alt="Girdiyi değiştirirseniz bu arama bırakılır, yenisi başlar."
    />
  );
}

/**  Bir asansörün çizim durumu ( Çizimler adımının sekmeleri ) — seçicinin sonucundan  */
type CizimHali = "araniyor" | "bulundu" | "cizilemiyor" | "aranmadi";
const HAL_METNI: Record<CizimHali, string> = {
  araniyor: "aranıyor",
  bulundu: "bulundu",
  cizilemiyor: "çizilemiyor",
  aranmadi: "aranmadı",
};

/**  Sekmedeki görsel işaret ( adı HAL_METNI;  ekran okuyucu onu sekmenin sonunda okur )  */
function CizimHaliIsareti({ hal }: { hal: CizimHali }) {
  if (hal === "araniyor")
    return (
      <span aria-hidden className="inline-flex items-center gap-1 text-[11px] font-normal text-metin-3">
        <Loader2 className="size-3 animate-spin" /> {HAL_METNI.araniyor}
      </span>
    );
  return (
    <span
      aria-hidden
      className={cn(
        "inline-flex items-center gap-1 text-[11px] font-normal",
        hal === "bulundu" ? "text-uygun" : hal === "cizilemiyor" ? "text-red" : "text-metin-3",
      )}
    >
      <span
        aria-hidden
        className={cn(
          "size-1.5 rounded-full",
          hal === "bulundu" ? "bg-uygun" : hal === "cizilemiyor" ? "bg-red" : "border border-metin-3",
        )}
      />
      {HAL_METNI[hal]}
    </span>
  );
}
