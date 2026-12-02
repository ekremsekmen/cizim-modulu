/*  UYGULAMA PROJESİ — ÇALIŞMA ALANI
    Tek ekran, üç bölge:  girdiler · çizim ( ya da hesap ) · uygunluk.
    Sunucuyla konuşma useSunucu'da ( gecikme, yarış, hata ve "güncel değil"
    kuralları );  burada yalnız ekranın durumu ve düzeni.                    */
import { useCallback, useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router";
import {
  Calculator,
  ChevronDown,
  CircleAlert,
  DraftingCompass,
  FolderOpen,
  Lightbulb,
  Loader2,
  LocateFixed,
  Package,
  Plus,
  Save,
  TriangleAlert,
  Undo2,
  X,
} from "lucide-react";
import {
  api,
  type AlanSemasi,
  type Bolum,
  type CareOnerisi,
  type CareYanit,
  type CizimSorunu,
  type CokluYanit,
  type OncekiGirdi,
  type UygulamaIstegi,
} from "@/lib/api";
import {
  alanYaz,
  asansorAdedi,
  asansorEkle,
  asansorKaldir,
  ayniGirdi,
  kutuyaYaz,
  istekKur,
  ornekSifirla,
  useOfisStandardi,
  useUygulamaProjesi,
  kotlayaCevir,
  type Ham,
  type UygulamaProjesi,
} from "@/lib/proje";
import { durumYaz, izi } from "@/lib/durum";
import { dosyayaKaydet } from "@/lib/dosya";
import { useDosyaAc } from "@/ekranlar/useDosyaAc";
import { cn, etiketBol, sayiYaz } from "@/lib/utils";
import { AnaSayfaBaglantisi, BasvuruBaglantilari, SunucuBekleniyor, UstSerit } from "@/components/Kabuk";
import { Bolumlu, Dugme, HukumNoktasi, Ipucu, Rozet } from "@/components/ui";
import { HesapBelgesi } from "@/components/HesapBelgesi";
import { GORUNME_ESIGI, IsAsamalari, birakildiMi, useAsamaliIs, useGecenSure, type IsDurumu } from "@/components/IsAsamalari";
import { GirdiPaneli } from "./GirdiPaneli";
import { Tuval, type OlcuSecimi, type Parca } from "./Tuval";
import { OlcuKutusu } from "./OlcuKutusu";
import { ParcaKutusu } from "./ParcaKutusu";
import { UygunlukPaneli } from "./UygunlukPaneli";
import { Teslim } from "./Teslim";
import { ProjeBilgileri } from "./ProjeBilgileri";
import { useSunucu, type Sorun } from "./useSunucu";

/**  "Geri al"ın yazdığı hâlin izi:  asansörler ve kapak  */
const halIzi = (p: UygulamaProjesi) => izi({ asansorler: p.asansorler, kapak: p.kapak });

export function Calisma({ proje, bildirim }: { proje: UygulamaProjesi; bildirim?: string }) {
  const sema = useQuery({ queryKey: ["alanlar"], queryFn: api.alanlar, staleTime: Infinity });
  if (!sema.data) return <SunucuBekleniyor sorgu={sema} metin="Form şeması yükleniyor" />;
  return <CalismaIc sema={sema.data} baslangic={proje} bildirim={bildirim} />;
}

function CalismaIc({ sema, baslangic, bildirim }: { sema: AlanSemasi; baslangic: UygulamaProjesi; bildirim?: string }) {
  //  Katlar yalnız kotla girilir:  kotsuz proje ( yeni, eski dosya ) açılırken kotlara çevrilir
  const [proje, guncelle, sil, baskaSekmedeSilindi] = useUygulamaProjesi(kotlayaCevir(sema, baslangic));
  const [ofis] = useOfisStandardi();
  //  Üst şeritteki dosya düğmeleri ( 20 Kas — arayüz taslağı B9:  avanda üst şeritte, uygulamada proje
  //  bilgileri çekmecesinin dibindeydi;  proje tarayıcıda durur, dosyaya kaydetmek görünür olmalı )
  const dosya = useDosyaAc(sema, ofis, "uygulama");
  const [params, setParams] = useSearchParams();
  const gorunum = (params.get("gorunum") as "cizim" | "hesap") ?? "cizim";
  const [asansor, setAsansor] = useState(0);
  //  Girdiler panelinde seçili bölüm ( 22 Kas:  bölüm bölüm ) — adreste durur:  sayfa
  //  yenilense de kullanıcı kaldığı bölümde açar
  const bolum = params.get("bolum") ?? sema.gruplar[0]?.ad ?? "";
  const bolumSec = useCallback(
    (g: string) =>
      setParams(
        (p) => {
          if ((p.get("bolum") ?? sema.gruplar[0]?.ad) === g) return p;
          const y = new URLSearchParams(p);
          if (g === sema.gruplar[0]?.ad) y.delete("bolum");
          else y.set("bolum", g);
          return y;
        },
        { replace: true },
      ),
    [setParams, sema],
  );
  //  Birkaç gruba bağlı bir şey ( ölçü, hesap bölümü ) seçilince:  seçili bölüm onlardan
  //  biriyse kalınır ( kullanıcının yerini bozma ), değilse ilkine gidilir;  öbürleri
  //  şeritte vurgulu
  const bolumlereGit = useCallback(
    (gruplar: string[]) => {
      if (!gruplar.length) return;
      setParams(
        (p) => {
          if (gruplar.includes(p.get("bolum") ?? sema.gruplar[0]?.ad ?? "")) return p;
          const y = new URLSearchParams(p);
          if (gruplar[0] === sema.gruplar[0]?.ad) y.delete("bolum");
          else y.set("bolum", gruplar[0]);
          return y;
        },
        { replace: true },
      );
    },
    [setParams, sema],
  );
  const [alanOdak, setAlanOdak] = useState<{ anahtar: string; n: number } | null>(null);
  const [secili, setSecili] = useState<string | null>(null);
  const [olcu, setOlcuHam] = useState<OlcuSecimi | null>(null);
  //  Ölçü kutusu açıkken ölçüyü belirleyen alanlar solda vurgulu
  //  Her tıklama yeni bir kutu ( aynı ölçüye de ):  kutu açıldığı andaki girdiyle
  //  çalışır, "ölçüye yeniden tıklayın" güncel girdiyle yeniden açar
  const [olcuOturumu, setOlcuOturumu] = useState(0);
  const [olcuAlanlari, setOlcuAlanlari] = useState<string[]>([]);
  //  Tıklanan parça ( kutusu açık ) — ölçü kutusuyla birlikte açılmaz
  const [parca, setParca] = useState<Parca | null>(null);
  const setOlcu = (o: OlcuSecimi | null) => {
    setOlcuHam(o);
    if (o) setOlcuOturumu((n) => n + 1);
    if (!o) {
      setOlcuAlanlari([]);
      setParca(null);
    }
  };
  const olcuKaynaklari = useCallback(
    (anahtarlar: string[]) => {
      setOlcuAlanlari(anahtarlar);
      const gruplar = sema.gruplar.filter((g) => g.alanlar.some((x) => anahtarlar.includes(x.anahtar))).map((g) => g.ad);
      bolumlereGit(gruplar);
    },
    [sema, bolumlereGit],
  );
  //  Kartta seçilen sorun:  tuval onun çizimine gider, parçaları öne çıkar
  const [sorunOdak, setSorunOdak] = useState<{ sorun: CizimSorunu; n: number } | null>(null);
  const [teslimAcik, setTeslimAcik] = useState(params.get("teslim") === "1");
  const [bilgilerAcik, setBilgilerAcik] = useState(false);
  const [duyuru, setDuyuru] = useState(bildirim ?? "");
  //  Kaldırılan asansörler geri alınabilir ( onay sorulmaz, geri dönüş var ).  Kapak da
  //  döner:  asansöre özgü değerleri kaldırmayla kaydı ( lib/kapak kapakSirala )
  const [geriAl, setGeriAl] = useState<{
    metin: string;
    asansorler: Ham[];
    kapak: UygulamaProjesi["kapak"];
    aktif: number;
    /**  Kaldırmanın bıraktığı hâlin izi ( asansörler ve kapak )  */
    sonra: string;
  } | null>(null);
  //  GERİ AL YALNIZ KALDIRMANIN BIRAKTIĞI HÂLDE:  önceki listenin tamamını geri yazar.
  //  Buradaki girdi şeridi kapatır;  25 Eki ( dış inceleme ):  başka sekmede yazılan
  //  girdi kapatmıyordu, "Geri al" onu sessizce eziyordu.  Değişiklik nereden gelirse
  //  gelsin asansörler ya da kapak artık o hâlde değilse geri alınmaz.
  const geriAlinabilir = useMemo(
    () => (geriAl && halIzi(proje) === geriAl.sonra ? geriAl : null),
    [geriAl, proje],
  );
  const a = Math.min(asansor, proje.asansorler.length - 1);

  //  Çizim, çizim görünümünde ve teslim açıkken istenir:  teslim son girdinin
  //  çiziminin sorunlarına bakar ( hesap görünümünde eski çizime bakıyordu )
  const s = useSunucu(sema, proje, ofis, a, gorunum === "cizim" || teslimAcik);
  //  Hesabın uygun bulmadığı bütün bölümlerin parçaları ( tuval turuncu işaretler )
  const hesapParcalari = useMemo(() => [...new Set(Object.values(s.hesapParcalari).flat())], [s.hesapParcalari]);
  //  SIRAYI KAYDIRAN KALDIRMADAN SONRA ( 21 Eki ):  son hesap eski dizilişindir —
  //  sonuç asansöre sırasıyla eşlendiği için kaldırılan asansörün hükümleri
  //  ( ve sekme noktaları ) kalanınkinde görünüyordu.  Yeni hesap gelene kadar
  //  gösterilmez;  sondan kaldırma sırayı bozmaz, geri alma eski dizilişi döndürür.
  const [kaymis, setKaymis] = useState<CokluYanit>();
  const sonHesap = s.sonHesap !== kaymis ? s.sonHesap : undefined;
  const sonuc = sonHesap?.asansorler?.[a];
  const bolumler: Bolum[] = useMemo(
    () => [...(sonuc?.bolumler ?? []), ...(sonHesap?.proje_geneli ?? [])],
    [sonuc, sonHesap],
  );

  const grupHatasi = useMemo(() => {
    const m: Record<string, number> = {};
    for (const b of bolumler)
      if (b.sonuc?.uygun === false) for (const g of sema.bolum_grubu[b.kimlik] ?? []) m[g] = (m[g] ?? 0) + 1;
    return m;
  }, [bolumler, sema]);

  //  Açılış listesindeki durum ( lib/durum ):  proje kaydına değil ayrı anahtara —
  //  başka sekmede silindiyse yazılmaz
  useEffect(() => {
    if (s.durum && !baskaSekmedeSilindi) durumYaz(proje.id, s.durum);
  }, [proje.id, s.durum, baskaSekmedeSilindi]);

  const yaz = useCallback(
    (anahtar: string, deger: string) => {
      guncelle((p) => alanYaz(p, sema, a, anahtar, deger));
      //  Kaldırmadan sonra girdi değişti:  geri almak bu değişikliği ezerdi
      setGeriAl(null);
    },
    [guncelle, sema, a],
  );
  //  MAKİNE DAİRESİ KAPISI SÜRÜKLENİR ( 17 Kas — kullanıcı:  "kapının yerini sürükleyerek
  //  değiştirebilmek istiyorum … sağdaki soldaki karşıdaki duvara da geçmesi lazım" ):  tuval
  //  kapının bırakıldığı duvarı ve köşeden uzaklığı verir, ikisi birlikte yazılır ( tek adım ).
  //  Uygun olmayan yeri sunucu söyler ( kapı işaretlenir ).
  const kapiTasi = useCallback(
    (duvar: string, konum: number) => {
      guncelle((p) => alanYaz(alanYaz(p, sema, a, "md_kapi_duvar", duvar), sema, a, "md_kapi_konum", String(konum)));
      setGeriAl(null);
    },
    [guncelle, sema, a],
  );
  //  Proje bilgilerinde yazılan da öyle:  geri almak kapağı kaldırmadan önceki hâline döndürür
  const bilgileriGuncelle = useCallback(
    (f: (p: UygulamaProjesi) => UygulamaProjesi) => {
      guncelle(f);
      setGeriAl(null);
    },
    [guncelle],
  );

  const sec = (b: Bolum) => {
    setSecili(b.kimlik);
    bolumlereGit(sema.bolum_grubu[b.kimlik] ?? []);
    if (gorunum === "hesap")
      requestAnimationFrame(() => document.getElementById(`bolum-${b.kimlik}`)?.scrollIntoView({ behavior: "smooth" }));
  };

  const gorunumSec = (g: "cizim" | "hesap") => {
    //  İşlevli:  aynı anda bölüm de değişebilir ( adreste ikisi birlikte )
    setParams(
      (p) => {
        const y = new URLSearchParams(p);
        if (g === "cizim") y.delete("gorunum");
        else y.set("gorunum", g);
        return y;
      },
      { replace: true },
    );
    setOlcu(null);
  };
  //  Seçim yalnız o sorun hâlâ listedeyse geçerli ( giderilince işaret kalkar )
  const gecerliOdak =
    sorunOdak &&
    (s.sorun?.tur === "hesap" || s.sorun?.tur === "cizim") &&
    s.sorun.maddeler.some((m) => m.metin === sorunOdak.sorun.metin)
      ? sorunOdak
      : null;
  //  ÇARE ( sunucu:  uclar/care_uclari.py ):  istenince bulunur ( birkaç saniye,
  //  makine daireli projede 10 sn'yi aşabilir — her tuşta değil;  bütçe sınama
  //  sayısıdır, saat değil );  yalnız ekrandaki çizimin girdisi ve ASANSÖRÜ için
  //  geçerlidir.  İstek bütün asansörleri taşır, sekme değişince aynı kalır:
  //  eskiden 1. asansörün çareleri 2.'nin kartında görünüyor ( sorun metni
  //  aynıysa — ikiz asansörler ), "Uygula" 2.'ye yazıyordu ( 20 Eki ).
  //  ARAMANIN AŞAMALARI ( 20 Kas — arayüz taslağı B5:  1,5 – 3,7 sn, en uzun vaka 13,5 sn;  ekranda yalnız
  //  küçük "Aranıyor…" vardı ):  sunucu aşamaları ve sınama sayısını akıtır, Vazgeç aramayı bırakır
  const care = useAsamaliIs(
    (v: { istek: UygulamaIstegi; asansor: number; onceki: OncekiGirdi | null }, s, ilerle) =>
      api.care(v.istek, v.asansor, v.onceki, s, ilerle),
  );
  const careGecen = useGecenSure(care.durum);
  //  GİRDİ DEĞİŞİNCE ( 24 Eki ):  yeni çizim gelene kadar ( 300 ms bekleme + kurulum )
  //  ekrandaki çizim ve düzeltmeleri eski girdinindir — "Uygula" eski girdide
  //  sınanmış değeri yeni girdinin üstüne yazıyordu;  bir düzeltme uygulanınca
  //  öbürleri de onu görmeden sınanmış kalıyordu.  Düzeltmeler yalnız girdi
  //  ekrandaki çizimin girdisiyken gösterilir ve aranır ( ölçü kutusunun kuralı ).
  const cizimGirdisinde = useMemo(() => ayniGirdi(s.istek, s.cizimIstegi), [s.istek, s.cizimIstegi]);
  const careBuGirdinin =
    cizimGirdisinde && care.variables?.istek === s.cizimIstegi && care.variables?.asansor === a;
  const careler = careBuGirdinin ? care.data : undefined;
  //  Yanıt gelmedi ( bağlantı, vekilin zaman aşımı ):  düğme sessizce eski hâline dönüyordu
  const careHatasi =
    careBuGirdinin && care.error && !birakildiMi(care.error)
      ? `Düzeltme aranamadı — sunucuya ulaşılamadı ( ${care.error.message} ).`
      : undefined;
  const careBul =
    s.cizimIstegi && cizimGirdisinde
      ? () => care.mutate({ istek: s.cizimIstegi!, asansor: a, onceki: s.oncekiTemiz })
      : undefined;
  //  Seçim çifti ( o.ek ):  kutular TEK adımda yazılır — biri tek başına sorunu gidermez
  const careUygula = (o: CareOnerisi) => {
    const metin = (v: number | string) => (typeof v === "number" ? kutuyaYaz(v) : v);
    guncelle((p) =>
      (o.ek ?? []).reduce((q, e) => alanYaz(q, sema, a, e.anahtar, metin(e.yeni)), alanYaz(p, sema, a, o.anahtar, metin(o.yeni))),
    );
    setGeriAl(null);
  };
  const sorunuGoster = (m: CizimSorunu) => {
    if (gorunum !== "cizim") gorunumSec("cizim");
    setSorunOdak((o) => ({ sorun: m, n: (o?.n ?? 0) + 1 }));
  };

  const asansorHukmu = (i: number) => sonHesap?.ozet?.asansorler?.[i]?.tumu_uygun;
  const asansorAdi = (i: number) => proje.asansorler[i]?.asansor_adi?.trim() || `Asansör ${i + 1}`;

  const ekle = () => {
    guncelle((p) => asansorEkle(p, sema.asansor_azami));
    setAsansor(proje.asansorler.length);
    setGeriAl(null);
    setOlcu(null);
  };
  /**  Asansör kaldırma ( sekmeden ya da adetten ):  önceki hâl "Geri al" için tutulur  */
  const kaldirildi = (metin: string, yeni: UygulamaProjesi) => {
    setGeriAl({ metin, asansorler: proje.asansorler, kapak: proje.kapak, aktif: a, sonra: halIzi(yeni) });
    guncelle(() => yeni);
    setOlcu(null);
  };
  const kaldir = (i: number) => {
    if (i < proje.asansorler.length - 1) setKaymis(s.sonHesap);
    kaldirildi(`"${asansorAdi(i)}" kaldırıldı.`, asansorKaldir(proje, i));
    //  Sağdaki sekme kaldırılınca aynı asansörde kalınır;  kendisi kaldırılınca soldakine geçilir
    if (i < a || (i === a && a > 0)) setAsansor(a - 1);
  };
  const adetDegisti = (n: number) => {
    if (n >= proje.asansorler.length) {
      guncelle((p) => asansorAdedi(p, n, sema.asansor_azami));
      return setGeriAl(null);
    }
    const giden = proje.asansorler.length - n;
    kaldirildi(`Son ${giden} asansör kaldırıldı.`, asansorAdedi(proje, n, sema.asansor_azami));
  };
  const ad = proje.kimlik.project_title || "Adsız uygulama projesi";
  const etiket = (k: string) => {
    for (const g of sema.gruplar) for (const x of g.alanlar) if (x.anahtar === k) return etiketBol(x.etiket)[0];
    return k;
  };
  const eskiSonucYok = gorunum === "cizim" ? !s.cizimler.length : !bolumler.length;
  //  Kat tablosu çekmecesi ( K5 ):  açıkken tuval düşey kesitte ( B-B )
  const [katlarAcik, setKatlarAcik] = useState(false);
  //  Uygunluk kartının "Çizimde göster"i:  tuval bölümün parçalarını en çok gösteren çizime geçer
  const [hesapOdak, setHesapOdak] = useState<{ parcalar: string[]; n: number } | null>(null);
  const cizimdeGoster = (b: Bolum) => {
    setSecili(b.kimlik);
    if (gorunum !== "cizim") gorunumSec("cizim");
    setHesapOdak((o) => ({ parcalar: s.hesapParcalari[b.kimlik] ?? [], n: (o?.n ?? 0) + 1 }));
  };
  //  "İlgili girdiler" çipi:  grup solda açılır ve görünür.  Girdiler paneline götüren
  //  eylemler kat tablosunu kapatır:  çekmece açıkken panel gizlidir ( GirdiPaneli —
  //  6 Kas );  açık kalsa çip ve kural maddesi hiçbir şey göstermezdi.
  const grupAc = (g: string) => {
    setKatlarAcik(false);
    bolumSec(g);
  };
  const alanaGit = (anahtar: string) => {
    setKatlarAcik(false);
    //  Alan başka bölümdeyse önce o bölüm;  panel sekmesini açar ve kutuya odaklanır
    const g = sema.gruplar.find((x) => x.alanlar.some((y) => y.anahtar === anahtar))?.ad;
    if (g) bolumSec(g);
    setAlanOdak((o) => ({ anahtar, n: (o?.n ?? 0) + 1 }));
  };
  //  SORUNLAR PANELİN BAŞINDA ( Ö3 · K3 ):  tuvali örtmez;  gösterecek eski sonuç yoksa
  //  ( ilk açılış kurulamadı ) kart eskisi gibi ortada.  Tuvaldeki hap oraya götürür.
  const sorunSayisi = s.sorun && (s.sorun.tur === "hesap" || s.sorun.tur === "cizim") ? s.sorun.maddeler.length : 0;
  const sorunlaraGit = () => {
    const k = document.getElementById("sorunlar");
    k?.scrollIntoView({ behavior: "smooth", block: "start" });
    k?.focus({ preventScroll: true });
  };
  const sorunKarti = (panel: boolean) =>
    s.sorun && (
      <SorunKarti
        sorun={s.sorun}
        koyu={!panel && gorunum === "cizim"}
        orta={eskiSonucYok}
        panel={panel}
        etiket={(k) => etiket(k)}
        cokAsansor={proje.asansorler.length > 1}
        sorunuGoster={sorunuGoster}
        alanaGit={alanaGit}
        seciliSorun={gecerliOdak?.sorun.metin ?? null}
        careBul={careBul}
        careYolda={care.isPending && careBuGirdinin}
        careDurum={careBuGirdinin && careGecen >= GORUNME_ESIGI ? care.durum : null}
        careGecen={careGecen}
        careVazgec={care.vazgec}
        careler={careler}
        careHatasi={careHatasi}
        careUygula={careUygula}
        bolumAdi={(k) => bolumler.find((b) => b.kimlik === k)?.ad ?? k}
        yenidenDene={s.yenidenDene}
        yenidenDeneniyor={s.yenidenDeneniyor}
      />
    );

  return (
    <div className="flex h-dvh flex-col">
      <UstSerit
        sol={
          <>
            <AnaSayfaBaglantisi />
            <span className="h-5 w-px bg-cizgi" />
            <button
              type="button"
              onClick={() => setBilgilerAcik(true)}
              className="inline-flex min-w-0 items-center gap-1 rounded-orta px-2 py-1 hover:bg-black/[0.04]"
            >
              <span className={cn("truncate text-[13px] font-semibold", !proje.kimlik.project_title && "text-metin-2")}>
                {ad}
              </span>
              <ChevronDown className="size-3.5 shrink-0 text-metin-3" />
            </button>
            {proje.ornek ? <Rozet tur="uyari">ÖRNEK</Rozet> : <Rozet>Uygulama</Rozet>}
          </>
        }
        orta={
          <nav aria-label="Asansörler" className="flex items-center gap-0.5 rounded-orta bg-black/[0.05] p-0.5">
            {proje.asansorler.map((_, i) => (
              <div
                key={i}
                className={cn(
                  "group inline-flex h-7 items-center rounded-kucuk text-[12.5px] font-medium text-metin-2 hover:text-metin",
                  i === a && "bg-yuzey text-metin shadow-panel",
                )}
              >
                <button
                  type="button"
                  onClick={() => {
                    setAsansor(i);
                    setOlcu(null);
                  }}
                  aria-current={i === a ? "page" : undefined}
                  className={cn("inline-flex h-7 items-center gap-1.5 pl-2.5", proje.asansorler.length > 1 ? "pr-1" : "pr-2.5")}
                >
                  <HukumNoktasi uygun={asansorHukmu(i)} />
                  <span className="max-w-32 truncate">{asansorAdi(i)}</span>
                </button>
                {proje.asansorler.length > 1 && (
                  <Ipucu metin="Asansörü kaldır ( geri alınabilir )" yan="bottom">
                    <button
                      type="button"
                      aria-label={`${asansorAdi(i)} asansörünü kaldır`}
                      onClick={() => kaldir(i)}
                      className={cn(
                        "mr-1 inline-flex size-5 items-center justify-center rounded-kucuk text-metin-3 hover:bg-black/[0.06] hover:text-metin focus-visible:opacity-100",
                        i === a ? "opacity-100" : "opacity-0 group-hover:opacity-100",
                      )}
                    >
                      <X className="size-3" />
                    </button>
                  </Ipucu>
                )}
              </div>
            ))}
            {proje.asansorler.length < sema.asansor_azami && (
              <Ipucu metin="Asansör ekle ( 1 nolunun kopyası )" yan="bottom">
                <button
                  type="button"
                  aria-label="Asansör ekle"
                  onClick={ekle}
                  className="inline-flex size-7 items-center justify-center rounded-kucuk text-metin-3 hover:bg-black/[0.05] hover:text-metin"
                >
                  <Plus className="size-3.5" />
                </button>
              </Ipucu>
            )}
          </nav>
        }
        sag={
          <>
            <Bolumlu
              etiket="Görünüm"
              deger={gorunum}
              degisti={gorunumSec}
              secenekler={[
                { deger: "cizim", ad: <><DraftingCompass /> Çizim</> },
                { deger: "hesap", ad: <><Calculator /> Hesap</> },
              ]}
            />
            <span className="mx-1 h-5 w-px bg-cizgi" />
            <BasvuruBaglantilari />
            <span className="flex items-center gap-1">
              {dosya.hata && <span className="max-w-72 text-right text-[12px] leading-snug text-red">{dosya.hata}</span>}
              <Ipucu metin="Proje dosyasını aç ( .uygulama ) — yeni proje olarak açılır">
                <Dugme
                  tur="hayalet"
                  boy="simge"
                  className="min-[1440px]:w-auto min-[1440px]:px-2.5"
                  aria-label="Proje dosyasını aç"
                  onClick={dosya.sec}
                >
                  <FolderOpen />
                  <span className="hidden min-[1440px]:inline">Aç</span>
                </Dugme>
              </Ipucu>
              <Ipucu metin="Proje dosyası olarak kaydet ( .uygulama ) — başka bilgisayarda da açılır">
                <Dugme
                  tur="hayalet"
                  boy="simge"
                  className="min-[1440px]:w-auto min-[1440px]:px-2.5"
                  aria-label="Proje dosyası olarak kaydet"
                  onClick={() => dosyayaKaydet(proje, sema, ofis)}
                >
                  <Save />
                  <span className="hidden min-[1440px]:inline">Kaydet</span>
                </Dugme>
              </Ipucu>
              {dosya.girdi}
            </span>
            <Dugme tur="birincil" className="ml-1" onClick={() => setTeslimAcik(true)}>
              <Package /> Teslim
            </Dugme>
          </>
        }
      />

      {baskaSekmedeSilindi && (
        <div role="alert" className="flex shrink-0 items-center gap-2 border-b border-red-cizgi bg-red-acik px-4 py-1.5 text-[12.5px] text-red">
          <CircleAlert className="size-3.5 shrink-0" />
          Bu proje başka bir sekmede silindi — buradaki değişiklikler kaydedilmiyor.  Saklamak için dosyaya kaydedin
          ( proje bilgileri ).
        </div>
      )}
      {geriAlinabilir && (
        <div role="status" className="flex shrink-0 items-center gap-2 border-b border-vurgu-cizgi bg-vurgu-acik px-4 py-1.5 text-[12.5px] text-vurgu-koyu">
          <span className="flex-1">{geriAlinabilir.metin}</span>
          <Dugme
            tur="hayalet"
            boy="kucuk"
            onClick={() => {
              guncelle((p) => ({ ...p, asansorler: geriAlinabilir.asansorler, kapak: geriAlinabilir.kapak }));
              setAsansor(geriAlinabilir.aktif);
              setGeriAl(null);
              setKaymis(undefined);
            }}
          >
            <Undo2 /> Geri al
          </Dugme>
          <button type="button" aria-label="Kapat" onClick={() => setGeriAl(null)}>
            <X className="size-3.5" />
          </button>
        </div>
      )}
      {duyuru && (
        <div role="status" className="flex shrink-0 items-start gap-2 border-b border-vurgu-cizgi bg-vurgu-acik px-4 py-2 text-[12.5px] text-vurgu-koyu">
          <span className="flex-1 whitespace-pre-line">{duyuru}</span>
          <button type="button" aria-label="Kapat" onClick={() => setDuyuru("")}>
            <X className="size-3.5" />
          </button>
        </div>
      )}

      {proje.ornek && (
        <div className="flex h-8 shrink-0 items-center justify-center gap-2 border-b border-uyari-cizgi bg-uyari-acik text-[12.5px] text-uyari">
          <TriangleAlert className="size-3.5" />
          Örnek proje — programı tanımak için;  değerleri yeni projelere taşınmaz.
          <Link to="/uygulama/yeni" className="font-medium underline underline-offset-2">
            Kendi projenizi başlatın
          </Link>
          <span aria-hidden>·</span>
          <button
            type="button"
            onClick={() => {
              guncelle(ornekSifirla);
              setAsansor(0);
              setGeriAl(null);
              setOlcu(null);
            }}
            className="font-medium underline underline-offset-2"
          >
            Örneği sıfırla
          </button>
        </div>
      )}

      <div className="flex min-h-0 flex-1">
        <GirdiPaneli
          sema={sema}
          proje={proje}
          asansor={a}
          yaz={yaz}
          bolum={bolum}
          bolumSec={bolumSec}
          odak={alanOdak}
          vurgulu={secili ? (sema.bolum_grubu[secili] ?? []) : []}
          vurguluAlanlar={olcuAlanlari}
          grupHatasi={grupHatasi}
          kullanilan={sonuc?.girdi}
          katlarAcik={katlarAcik}
          katlarDegisti={(k) => {
            setKatlarAcik(k);
            if (k && gorunum !== "cizim") gorunumSec("cizim");
          }}
        />

        <main className="relative min-w-0 flex-1 overflow-hidden">
          {gorunum === "cizim" ? (
            <Tuval
              cizimler={s.cizimler}
              durum={s.cizimDurumu}
              secili={olcu}
              olcuSec={(o) => setOlcu(o)}
              odak={params.get("cizim")}
              hatirla={`tuval-cizim:${proje.id}`}
              kapiTasi={kapiTasi}
              seciliParca={parca}
              parcaSec={(p) => {
                setParca(p);
                if (!p) setOlcuAlanlari([]);
              }}
              parcaKutusu={(konum) =>
                parca &&
                s.cizimIstegi && (
                  <ParcaKutusu
                    key={`${parca.cizim}:${parca.id}`}
                    istek={s.cizimIstegi}
                    asansor={a}
                    parca={parca}
                    konum={konum}
                    kapat={() => setOlcu(null)}
                    yaz={yaz}
                    girdilerGeldi={olcuKaynaklari}
                  />
                )
              }
              hesapOdak={hesapOdak}
              geciciCizim={katlarAcik ? "kuyu_kesiti_on" : null}
              sorunSayisi={sorunSayisi}
              sorunlaraGit={sorunlaraGit}
              sorunluParcalar={s.sorunluParcalar}
              sorunOdak={gecerliOdak}
              hesapParcalari={hesapParcalari}
              hesapSecili={secili ? (s.hesapParcalari[secili] ?? []) : []}
            >
              {(konum) =>
                olcu &&
                konum &&
                s.cizimIstegi && (
                  <OlcuKutusu
                    key={olcuOturumu}
                    istek={s.cizimIstegi}
                    guncel={s.istek}
                    asansor={a}
                    olcu={olcu}
                    konum={konum}
                    kapat={() => setOlcu(null)}
                    kaynaklarGeldi={olcuKaynaklari}
                    yaz={(d, n) => {
                      const degistir = (p: UygulamaProjesi) =>
                        d.reduce((q, x) => alanYaz(q, sema, n, x.anahtar, kutuyaYaz(x.deger)), p);
                      guncelle(degistir);
                      setGeriAl(null);
                      return istekKur(degistir(proje), ofis);
                    }}
                  />
                )
              }
            </Tuval>
          ) : (
            <div className="h-full overflow-y-auto">
              <div className="mx-auto max-w-[920px] px-8 py-6">
                <div className="mb-4 flex items-end justify-between">
                  <div>
                    <p className="text-[12px] text-metin-3">Asansör {a + 1}</p>
                    <h1 className="text-[18px] font-semibold tracking-tight">Uygulama projesi hesapları</h1>
                  </div>
                  <span className="text-[12px] text-metin-3">paftadaki sırayla · {bolumler.length} bölüm</span>
                </div>
                <div className={cn(s.hesapEski && "opacity-50")}>
                  <HesapBelgesi bolumler={bolumler} secili={secili} />
                </div>
              </div>
            </div>
          )}

          {eskiSonucYok && sorunKarti(false)}
        </main>

        <UygunlukPaneli
          bolumler={bolumler}
          //  Hesabın uyarıları ve çizimin durdurmayan notları ( kuyu dibi merdiveni — 27 Kas )
          uyarilar={[...(sonuc?.uyarilar ?? []), ...s.cizimNotlari]}
          bolumGrubu={sema.bolum_grubu}
          secili={secili}
          sec={sec}
          durdu={s.hesapEski}
          parcali={s.hesapParcalari}
          cizimdeGoster={cizimdeGoster}
          grupAc={grupAc}
          sorunlar={!eskiSonucYok && sorunKarti(true)}
        />
      </div>

      <Teslim
        acik={teslimAcik}
        degisti={setTeslimAcik}
        sema={sema}
        proje={proje}
        hesap={sonHesap}
        istek={s.istek}
        engel={
          s.hatalar.length
            ? { metin: "Kural dışı girdi var — düzeltilmeden paket inmez.", ciddi: true }
            : s.reddedilen.length
              ? {
                  metin: `${s.reddedilen.map((i) => i + 1).join(", ")} nolu asansör hesaplanamadı — sebebi o asansörün çalışma alanında.`,
                  ciddi: true,
                }
            : s.hesapEski
              ? { metin: "Hesap güncel girdilerle yapılamadı — sebebi çalışma alanında.", ciddi: true }
              : s.cizimDenetleniyor
                ? { metin: "Çizim denetleniyor…", ciddi: false }
              : s.cizimSorunSayisi
                ? {
                    metin: `Çizimde ${s.cizimSorunSayisi} sorun var — giderilmeden paket inmez ( sorunlar çalışma alanında ).`,
                    ciddi: true,
                    yalnizPaket: true,
                  }
                : s.hesapYolda
                ? { metin: "Hesap yenileniyor…", ciddi: false }
                : null
        }
        ofis={ofis}
        cizimSayisi={s.cizimler.length}
        projeyiAc={() => {
          setTeslimAcik(false);
          setBilgilerAcik(true);
        }}
      />
      <ProjeBilgileri
        acik={bilgilerAcik}
        degisti={setBilgilerAcik}
        proje={proje}
        guncelle={bilgileriGuncelle}
        adetDegisti={adetDegisti}
        sil={sil}
        sema={sema}
        ofis={ofis}
      />
    </div>
  );
}

function SorunKarti({
  sorun,
  koyu,
  orta,
  panel = false,
  etiket,
  cokAsansor,
  sorunuGoster,
  alanaGit,
  seciliSorun,
  careBul,
  careYolda,
  careDurum,
  careGecen,
  careVazgec,
  careler,
  careHatasi,
  careUygula,
  bolumAdi,
  yenidenDene,
  yenidenDeneniyor,
}: {
  sorun: Sorun;
  koyu: boolean;
  /**  Gösterilecek eski sonuç yoksa kart ortada durur  */
  orta: boolean;
  /**  Uygunluk panelinin başında ( akışta;  tuvalde değil )  */
  panel?: boolean;
  etiket: (anahtar: string) => string;
  cokAsansor: boolean;
  /**  Parçası olan sorun tıklanınca:  tuval onu çizimde gösterir  */
  sorunuGoster: (m: CizimSorunu) => void;
  /**  Kural dışı girdinin maddesi:  Girdiler panelindeki kutusuna ( panel gizliyse açılır )  */
  alanaGit: (anahtar: string) => void;
  seciliSorun: string | null;
  /**  Çareleri iste ( ekrandaki çizimin girdisiyle );  yoksa düğme yok  */
  careBul?: () => void;
  careYolda: boolean;
  /**  Süren aramanın aşamaları ( 1 sn'den uzun sürünce;  yoksa null )  */
  careDurum: IsDurumu | null;
  careGecen: number;
  /**  Aramayı bırakır ( sunucu bir sonraki sınamada durur )  */
  careVazgec: () => void;
  careler?: CareYanit;
  /**  Arama isteği yanıtsız kaldı  */
  careHatasi?: string;
  careUygula: (o: CareOnerisi) => void;
  /**  Hesap bölümünün adı ( kimliğinden ):  düzeltmenin uygun değil yapacağı bölümler  */
  bolumAdi: (kimlik: string) => string;
  /**  Bağlantı sorununda düşen istekleri yeniden ister  */
  yenidenDene: () => void;
  yenidenDeneniyor: boolean;
}) {
  //  Çizim sorunlu da olsa ekrandaysa kart küçültülebilir ( çizime bakılsın )
  const [kucuk, setKucuk] = useState(false);
  const cizimGuncel = (sorun.tur === "hesap" || sorun.tur === "cizim") && sorun.cizimGuncel;
  const baslik =
    sorun.tur === "kural"
      ? "Kural dışı girdi — sunucuya gönderilmedi"
      : sorun.tur === "baglanti"
        ? "Bağlantı yok"
        : sorun.tur === "hesap"
          ? "Hesap durdu"
          : cizimGuncel
            ? "Çizim uygun değil"
            : "Çizim kurulamadı";
  const alt = orta
    ? "Bu girdilerle hesap ve çizim kurulamıyor;  düzeltince kendiliğinden gelir."
    : cizimGuncel
      ? sorun.tur === "hesap"
        ? "Çizim bu girdilerle kuruldu;  hükümler son geçerli girdilerin."
        : "Çizim bu girdilerle kuruldu;  sorunlar giderilmeden paket inmez."
      : "Ekrandaki çizim ve hükümler son geçerli girdilerin.";
  //  git:  maddenin gösterdiği yer ( kural dışı girdide kutu, sorunda çizimdeki parça )
  const maddeler: { metin: string; git?: () => void; cizimde?: boolean; cozum?: boolean }[] =
    sorun.tur === "kural"
      ? sorun.maddeler.map((h) => ({
          metin: `${h.asansor !== null && cokAsansor ? `Asansör ${h.asansor + 1} · ` : ""}${etiket(h.anahtar)}:  ${h.hata}`,
          git: () => alanaGit(h.anahtar),
        }))
      : sorun.tur === "baglanti"
        ? [{ metin: sorun.ileti }]
        : sorun.maddeler.map((m) =>
            cizimGuncel && m.parcalar.length
              ? { metin: m.metin, git: () => sorunuGoster(m), cizimde: true, cozum: true }
              : { metin: m.metin, cozum: cizimGuncel },
          );
  //  Çareler sorunun metniyle eşleşir ( hesabın yalnız kendi iletisi olan sorunun çaresi yok )
  const careSorunu = (metin: string) => careler?.careler?.find((c) => c.metin === metin);
  const careAcik = !!careler?.aktif && !orta;
  return (
    <div
      role="alert"
      id={panel ? "sorunlar" : undefined}
      tabIndex={panel ? -1 : undefined}
      className={cn(
        "overflow-hidden rounded-buyuk border",
        panel
          ? "scroll-mt-3 outline-none focus-visible:ring-3 focus-visible:ring-red/20"
          : orta
            ? "absolute top-1/2 left-1/2 z-20 w-[520px] max-w-[calc(100%-48px)] -translate-x-1/2 -translate-y-1/2 shadow-kalkik"
            : "absolute bottom-16 left-3 z-20 w-[440px] max-w-[calc(100%-24px)] shadow-kalkik",
        koyu ? "border-red/40 bg-[#2b1d1f] text-[#fecdca]" : "border-red-cizgi bg-yuzey text-metin",
      )}
    >
      <div className={cn("flex items-start gap-2 px-4 pt-3", kucuk ? "pb-3" : "pb-2", panel && "flex-wrap px-3")}>
        <CircleAlert className={cn("mt-0.5 size-4 shrink-0", koyu ? "text-[#f97066]" : "text-red")} />
        <div className={cn("min-w-0 flex-1", panel && "basis-[calc(100%-56px)]")}>
          <p className={cn("text-[13px] font-semibold", koyu ? "text-white" : "text-red")}>
            {baslik} <span className="sayi font-normal opacity-70">· {maddeler.length}</span>
          </p>
          {!kucuk && <p className={cn("text-[12px]", koyu ? "text-[#fecdca]/70" : "text-metin-3")}>{alt}</p>}
        </div>
        {cizimGuncel && !orta && careBul && !kucuk && (
          <button
            type="button"
            onClick={careBul}
            disabled={careYolda}
            title="Her sorun için hesap ve çizim yeniden kurularak sınanmış sayılı düzeltmeler — uygulamak sizin kararınız"
            className={cn(
              "inline-flex h-6 shrink-0 items-center gap-1 rounded-kucuk border px-2 text-[11.5px] font-medium",
              koyu ? "border-white/15 text-white hover:bg-white/10" : "border-cizgi text-metin hover:bg-black/[0.04]",
              careYolda && "opacity-70",
            )}
          >
            {careYolda ? <Loader2 className="size-3 animate-spin" /> : <Lightbulb className="size-3" />}
            {careYolda ? "Aranıyor…" : careAcik ? "Yeniden ara" : "Düzeltme öner"}
          </button>
        )}
        {sorun.tur === "baglanti" && (
          <button
            type="button"
            onClick={yenidenDene}
            disabled={yenidenDeneniyor}
            className={cn(
              "inline-flex h-6 shrink-0 items-center gap-1 rounded-kucuk border px-2 text-[11.5px] font-medium",
              koyu ? "border-white/15 text-white hover:bg-white/10" : "border-cizgi text-metin hover:bg-black/[0.04]",
              yenidenDeneniyor && "opacity-70",
            )}
          >
            {yenidenDeneniyor && <Loader2 className="size-3 animate-spin" />} Yeniden dene
          </button>
        )}
        {cizimGuncel && !orta && (
          <button
            type="button"
            aria-expanded={!kucuk}
            aria-label={kucuk ? "Sorunları göster" : "Sorunları gizle"}
            onClick={() => setKucuk(!kucuk)}
            className="-mr-1 inline-flex size-6 shrink-0 items-center justify-center rounded-kucuk opacity-70 hover:bg-white/10 hover:opacity-100"
          >
            <ChevronDown className={cn("size-4 transition-transform", !kucuk && "rotate-180")} />
          </button>
        )}
      </div>
      {careDurum && !kucuk && (
        <div className={cn("pb-2", panel ? "px-3" : "px-4 pl-10")}>
          <IsAsamalari
            kucuk
            durum={careDurum}
            gecen={careGecen}
            baslik="Düzeltme aranıyor…"
            sayac={(n) => `${n} düzeltme sınandı`}
            vazgec={careVazgec}
            className="w-full shadow-none"
          />
        </div>
      )}
      {careler && !careler.aktif && !kucuk && (
        <p className="px-4 pb-2 pl-10 text-[12px] opacity-80">{careler.hata?.join(" ") || "Düzeltme aranamadı."}</p>
      )}
      {careHatasi && !kucuk && <p className="px-4 pb-2 pl-10 text-[12px] opacity-80">{careHatasi}</p>}
      {/*  Kesilen arama söylenir ( eksik sonuç tamamlanmış gibi görünmesin ):  bütçe
           sayıdır, yeniden denemek aynı sonucu verir;  güvenlik süresi ( yüklü
           bilgisayar ) yeniden denemeyle geçebilir  */}
      {careAcik && careler.tamamlandi === false && !kucuk && (
        <p className="px-4 pb-2 pl-10 text-[12px] opacity-80">
          {careler.neden === "sure"
            ? "Arama güvenlik süresinde kesildi — düzeltmeler eksik olabilir;  yeniden deneyin."
            : "Arama sınırına ulaşıldı — bütün adaylar denenmedi, düzeltmeler eksik olabilir."}
        </p>
      )}
      {/*  Panelde liste kesilmez ( 20 Kas — arayüz taslağı B4:  "Hesap durdu · 4" kartının 4. maddesi
           iç kaydırmada gizliydi, işareti yoktu );  kart panelin kendi kaydırmasındadır.  Tuvalin
           ortasındaki kartta ( eski sonuç yok ) ekranın yarısıyla sınırlı.  */}
      <ul hidden={kucuk} className={cn("space-y-1 px-4 pb-3 pl-10", !panel && "max-h-[50vh] overflow-y-auto")}>
        {maddeler.map((m, i) => (
          <li key={i} className="list-disc text-[12.5px] leading-snug marker:text-current/50">
            {m.git ? (
              <button
                type="button"
                onClick={m.git}
                title={m.cizimde ? "Çizimde göster" : undefined}
                className={cn(
                  //  block:  satır içi düğmede madde işareti son satıra hizalanıyordu
                  "block text-left underline-offset-2 hover:underline",
                  m.cizimde && seciliSorun === m.metin && (koyu ? "text-white" : "font-medium"),
                )}
              >
                {m.metin}
                {m.cizimde && <LocateFixed aria-hidden className="ml-1 inline size-3 align-[-1px] opacity-60" />}
              </button>
            ) : (
              m.metin
            )}
            {careAcik && m.cozum && <CareListesi c={careSorunu(m.metin)} koyu={koyu} uygula={careUygula} bolumAdi={bolumAdi} />}
          </li>
        ))}
      </ul>
    </div>
  );
}

/**  Düzeltmedeki değer:  sayı Türkçe biçimde, seçim olduğu gibi  */
function degerYaz(v: number | string | null) {
  return typeof v === "number" ? sayiYaz(v) : (v ?? "");
}

/**  Bir sorunun doğrulanmış düzeltmeleri ( ekranda "düzeltme";  kodda çare ):
     "Kuyu genişliği  2.300 → 2.230  [ Uygula ]" — program kendiliğinden
     uygulamaz, seçim mühendisin ( bina ölçüsü olabilir )  */
function CareListesi({
  c,
  koyu,
  uygula,
  bolumAdi,
}: {
  c: { metin: string; oneriler: CareOnerisi[] } | undefined;
  koyu: boolean;
  uygula: (o: CareOnerisi) => void;
  bolumAdi: (kimlik: string) => string;
}) {
  if (!c?.oneriler.length)
    return <p className="mt-1 text-[11.5px] opacity-70">Doğrulanmış düzeltme bulunamadı — girdileri elle gözden geçirin.</p>;
  return (
    <ul aria-label="Düzeltmeler" className="mt-1 mb-1.5 space-y-1">
      {c.oneriler.map((o) => {
        //  ÜÇ SATIR ( 20 Kas — arayüz taslağı B6:  "boş ( Teleskopik Sol ) → Manuel Sağ" 324 px'lik panelde
        //  "Uygula"nın altına giriyordu ):  alanın adı, eski → yeni, notlar;  "Uygula" sağda sabit
        const notlar = [
          o.gider.length > 1 && `${o.gider.length} sorun birden gider`,
          (o.ek ?? []).length > 0 && "birlikte uygulanır",
          o.yontem === "son değişiklik" && "son değişikliğin sınırı",
        ].filter(Boolean);
        return (
          <li
            key={[o.anahtar, ...(o.ek ?? []).map((e) => e.anahtar)].join("+")}
            className={cn(
              "flex items-center gap-2 rounded-kucuk px-2 py-1.5 text-[12px]",
              koyu ? "bg-white/[0.06]" : "bg-black/[0.03]",
            )}
          >
            <span className="min-w-0 flex-1">
              <span className="block font-medium">
                {etiketBol(o.etiket)[0]}
                {o.bina && (
                  <span className={cn("ml-1.5 rounded-full px-1.5 text-[10.5px] font-normal", koyu ? "bg-[#3a2c12] text-[#fbbf24]" : "bg-uyari-acik text-uyari")}>
                    bina ölçüsü
                  </span>
                )}
              </span>
              <span className={cn("block [overflow-wrap:anywhere]", typeof o.yeni === "number" && "sayi")}>
                {o.girilmis ? degerYaz(o.eski) : `boş ( ${degerYaz(o.eski)} )`} → <b>{degerYaz(o.yeni)}</b>
              </span>
              {(o.ek ?? []).map((e) => (
                <span key={e.anahtar} className="block [overflow-wrap:anywhere]">
                  <span className="font-medium">+ {etiketBol(e.etiket)[0]}:</span>{" "}
                  {e.girilmis ? degerYaz(e.eski) : `boş ( ${degerYaz(e.eski)} )`} → <b>{degerYaz(e.yeni)}</b>
                </span>
              ))}
              {(notlar.length > 0 || o.ortaya_cikan.length > 0 || o.hesapta_ortaya_cikan.length > 0) && (
                <span className="block text-[11.5px] opacity-70">
                  {notlar.join("  ·  ")}
                  {o.ortaya_cikan.length > 0 && (
                    <span title={o.ortaya_cikan.join("\n")}>
                      {notlar.length > 0 && "  ·  "}sonra {o.ortaya_cikan.length} gizli sorun görünür
                    </span>
                  )}
                  {o.hesapta_ortaya_cikan.length > 0 && (
                    <span title={o.hesapta_ortaya_cikan.map(bolumAdi).join("\n")}>
                      {(notlar.length > 0 || o.ortaya_cikan.length > 0) && "  ·  "}hesapta {o.hesapta_ortaya_cikan.length} bölüm uygun
                      değil çıkar
                    </span>
                  )}
                </span>
              )}
            </span>
            <button
              type="button"
              onClick={() => uygula(o)}
              aria-label={[o, ...(o.ek ?? [])].map((x) => `${etiketBol(x.etiket)[0]} ${degerYaz(x.yeni)}`).join(" ve ") + " yap"}
              className={cn(
                "shrink-0 rounded-kucuk border px-2 py-0.5 text-[11.5px] font-medium",
                koyu ? "border-white/20 text-white hover:bg-white/10" : "border-cizgi hover:bg-black/[0.04]",
              )}
            >
              Uygula
            </button>
          </li>
        );
      })}
    </ul>
  );
}
