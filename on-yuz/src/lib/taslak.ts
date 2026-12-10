/*  TASLAK PROJELER ( 3 Kas, kullanıcı:  "her şeyi uygun tertemiz projeler taslak halinde
    olsun, kullanıcı birine tıklayıp devam edebilsin" ) — açılışın sağında, son projelerin
    üstünde.  Her yük makine dairesiz ve makine daireli ( 3 Kas — 10 taslak ), 1,0 m/s, 6 durak
    ( ±0,00 … +15,00 );  makine dairesi formun kuralıyla.
    Ölçülerin kaynağı ( sayı uydurulmaz ):  630 · 800 · 1000 kabini ve kapısı ISO 4190 /
    TS EN 81-20 Çizelge 6;  1250 ofisin gerçek projesi;  1275 örnek projenin gerçek
    asansörü ( BAR 2515 ).  Kuyu ve öbür girdiler formun kuralı;  motor IEC 60072 güçlerinin
    hesabı karşılayan en küçüğü, raylar hesabı geçen en hafif profil.  MRL makinesinin ince
    halatı onaylanmış kuruluş belgesiyle ( 1275:  8 mm, 320 kasnak — belgesiz ).  Makine dairelide
    ( kullanıcı:  "genelde 1:1 askı, dişli motor" ) 630 · 800 · 1000 1:1 dişli ( 8 mm, 500 — sarım açısı
    en az 150°:  ofisin makine daireli 1:1 paftalarında ø 480 – 540, 150 – 157°;  15 Kas );  30 Kas:
    1250 ve 1275 de 1:1 dişli ( 500, 9 × 8 mm ).  Boş kabin kütlesi ofis tablosundan ( kabin_agirligi
    boş metin — alan yoksa sunucu 700 alıyordu, 1250'de 1:1 tahrik bu yüzden geçmiyordu );  ağırlaşan
    karşı ağırlığın barit dolgusu için makine dairelide paten arası uzar ( 1000-md:  3.700, 1250-md:
    3.800 );  makine dairesizde 1000 ve 1250 pik döküm ( barit 4.000 / 4.100 ister:  1250'de kuyu
    tepesinde şaseye çarpar, 1000'de 2,5 m/s'de 52 cm fazla kuyu tavanı ister — kullanıcı, 30 Kas ).
    Pik döküm piyasadaki demir döküm blokla ( yoğunluk 3.800, derinlik 150 — RATE D4 96;  eskiden
    7.200 / 100, iyimser ):  barit tek sıra sığmaz, çift sıra yandaki ağırlıkta ara kirişe çarpar.
    1250'nin kat kapısı duvar boşluğunda ( 9 Ara, kullanıcı ):  kuyu gerçek projenin 2.400'ü —
    kapı kuyu içine takılırsa kabin 60 mm geri gider, arkasında 10 mm kalır;  ağırlık yandayken
    en az 50 istenir ( cizim/sabitler.kabin_arka_boslugu ) ve kuyu 2.440 olur.
    Seçici:  cikti/araclar/taslak_secici.py ( git dışı ).
    UYGUNLUK GÜVENCESİ:  testler/test_taslaklar.py — hesabın her bölümü uygun, çizim
    temiz, kalite kapısı 0;  taslaklar.json o testle birlikte değişir ( pytest de okur ).
    Tıklanınca YENİ proje olarak açılır:  taslağın kendisi değişmez.                 */
import liste from "./taslaklar.json";
import { yeniUygulama, type Ham, type UygulamaProjesi } from "./proje";

export interface Taslak {
  kimlik: string;
  /**  "Makine dairesiz" · "Makine daireli" — açılışta kümesi  */
  duzen: string;
  ad: string;
  ozet: string;
  kaynak: string;
  asansor: Ham;
  proje_geneli: Ham;
}

//  JSON'un çıkarılan tipi alanları taslak taslak ayırır ( isteğe bağlı = undefined ):  hepsi metin
export const TASLAKLAR = liste as unknown as Taslak[];
export const TASLAK_DUZENI = "1,0 m/s · 6 durak";

/**  Düzenine göre kümeler, taslak dosyasının sırasıyla  */
export function taslakKumeleri(): [string, Taslak[]][] {
  const k = new Map<string, Taslak[]>();
  for (const t of TASLAKLAR) k.set(t.duzen, [...(k.get(t.duzen) ?? []), t]);
  return [...k];
}

/**  Taslaktan yeni proje ( tarayıcıya yazılır );  bilinmeyen taslakta null.  */
export function taslaktanProje(kimlik: string): UygulamaProjesi | null {
  const t = TASLAKLAR.find((x) => x.kimlik === kimlik);
  if (!t) return null;
  return yeniUygulama(false, {
    kimlik: { project_title: `${t.ad} · ${t.duzen.toLocaleLowerCase("tr-TR")} ( taslak )`, owner: "", sheet_no: "" },
    asansorler: [{ ...t.asansor }],
    proje_geneli: { ...t.proje_geneli },
    kapak: {},
  });
}
