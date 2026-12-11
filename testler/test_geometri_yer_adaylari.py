"""BOŞ YER ADAYLARI ( geometri.yer_adaylari ) — engellere basmayan kutuların
konumları dilimle bulunur ( 11 Ara — seçicinin süresinin beşte biri her konumu
her engelle tek tek sınamaktı ).  Sonuç kaba aramayla, sırası ve sayıların
türü dahil birebir aynı olmalı:  kuyu dibinin sığınma alanı ve kabin üstünün
sığınma yeri bu listenin en küçüğünü seçer."""

import random
import unittest

from cizim import geometri
from cizim import izli


def _kaba(bolge, w, h, engeller, kenar=False, adim=25.0):
    """Eski yol:  her konum her engelle ( 11 Ara'ya dek geometri.yer_adaylari )."""
    x0, y0, x1, y1 = bolge

    def konumlar(a0, a1, boy, yasla):
        s = {a0 + i * adim for i in range(int((a1 - boy - a0) / adim + 1e-9) + 1)}
        if kenar:
            s |= {a1 - boy} | set(yasla)
        return sorted(a for a in s if a0 - 1e-9 <= a and a + boy <= a1 + 1e-9)

    xs = konumlar(x0, x1, w, [p[2] for p in engeller] + [p[0] - w for p in engeller])
    ys = konumlar(y0, y1, h, [p[3] for p in engeller] + [p[1] - h for p in engeller])
    return [
        (x, y, x + w, y + h)
        for y in ys
        for x in xs
        if not any(x < p[2] and p[0] < x + w and y < p[3] and p[1] < y + h for p in engeller)
    ]


def _ayni(test, a, b):
    test.assertEqual(a, b)
    test.assertEqual([tuple(type(v) for v in k) for k in a], [tuple(type(v) for v in k) for k in b])


def _secim(f, bolge, boy, engeller, kenar, kx):
    """Sığınma alanlarının seçimi ( kuyu_dibi / kabin_ustu._siginma_yeri ):  iki yönüyle en
    küçük ( yuvarlanmış y , eksene uzaklık , kutu ) — girintide ilk en küçük ( ilk ikisiyle )."""
    a = [
        (round(k[1], 3), abs((k[0] + k[2]) / 2.0 - kx), k)
        for w, h in {boy, boy[::-1]}
        for k in f(bolge, w, h, engeller, kenar)
    ]
    return (min(a), min(a, key=lambda x: x[:2])) if a else None


class YerAdaylari(unittest.TestCase):
    def test_rastgele_kaba_aramayla_ayni(self):
        """Kesirli ve tam sayılı kuyular, ızgaraya ve birbirine değen, bölgeden
        taşan, ters ( x0 > x1 ) ve boş engeller."""
        rnd = random.Random(20261211)
        for n in range(3000):
            G, D = rnd.choice([(900.0, 1000.0), (1690.0, 2010.5), (2490, 3160)])
            bolge = (rnd.choice([0, 12.5, 37.0]), rnd.choice([0, 7.25]), G, D)
            w, h = rnd.choice([(500.0, 600.0), (600, 500), (507.3, 1000.0), (1000.0, 2000.0)])
            engeller = []
            for _ in range(rnd.randrange(0, 12)):
                x, y = (
                    rnd.choice([rnd.uniform(-200, G + 200), rnd.randrange(0, int(G), 25)]),
                    rnd.choice([rnd.uniform(-200, D + 200), rnd.randrange(0, int(D), 25)]),
                )
                a, b = (
                    rnd.choice([rnd.uniform(-300, 900), 25 * rnd.randrange(-4, 30)]),
                    rnd.uniform(-100, 700),
                )
                engeller.append((x, y, x + a, y + b))
            if engeller and rnd.random() < 0.3:
                #  Engelin kenarı tam aday konumunda ( eşitlik sınırda )
                p = engeller[0]
                engeller.append((bolge[0] + 25 * 3, p[1], bolge[0] + 25 * 3 + w, p[3]))
            kenar = rnd.random() < 0.5
            with self.subTest(n=n):
                _ayni(
                    self,
                    geometri.yer_adaylari(bolge, w, h, engeller, kenar),
                    _kaba(bolge, w, h, engeller, kenar),
                )

    def test_en_alt_satirlar_en_kucugu_tasir(self):
        """en_alt_yer_adaylari:  yuvarlanmış y'si en küçük olanlar, aynı sırayla;  sığınma
        alanlarının seçimi ( iki yönüyle, en küçük — ve girintide ilk en küçük ) aynı."""
        rnd = random.Random(1211)
        for n in range(1500):
            G, D = rnd.choice([(900.0, 1000.0), (1690.0, 2010.5), (2490, 3160)])
            bolge = (rnd.choice([0, 12.5]), rnd.choice([0, 7.25, 0.0004]), G, D)
            boy = rnd.choice([(500.0, 600.0), (507.3, 1000.0), (1000.0, 2000.0)])
            engeller = []
            for _ in range(rnd.randrange(0, 14)):
                x, y = rnd.uniform(-200, G + 200), rnd.uniform(-200, D + 200)
                engeller.append((x, y, x + rnd.uniform(-300, 900), y + rnd.uniform(-100, 900)))
            kenar = rnd.random() < 0.5
            kx = rnd.uniform(0, G)
            with self.subTest(n=n):
                tam = geometri.yer_adaylari(bolge, *boy, engeller, kenar)
                alt = geometri.en_alt_yer_adaylari(bolge, *boy, engeller, kenar)
                en = min((round(k[1], 3) for k in tam), default=None)
                self.assertEqual(alt, [k for k in tam if round(k[1], 3) == en])
                self.assertEqual(
                    _secim(geometri.en_alt_yer_adaylari, bolge, boy, engeller, kenar, kx),
                    _secim(geometri.yer_adaylari, bolge, boy, engeller, kenar, kx),
                )

    def test_engelsiz_ve_yer_yok(self):
        _ayni(self, geometri.yer_adaylari((0, 0, 100, 100), 50, 50, []), _kaba((0, 0, 100, 100), 50, 50, []))
        self.assertEqual(geometri.yer_adaylari((0, 0, 100, 100), 50, 50, [(-10, -10, 200, 200)]), [])
        self.assertEqual(geometri.yer_adaylari((0, 0, 40, 100), 50, 50, []), [])

    def test_izli_sayilarla_ayni(self):
        """Çare bulucu iz sürerken sayılar izlidir:  türevleri de aynı kalmalı."""
        with izli.izleme():
            G = izli.Izli(1650.0, {"kuyu_genisligi": 1.0})
            D = izli.Izli(2010.0, {"kuyu_derinligi": 1.0})
            bolge = (0.0, 0.0, G, D)
            engeller = [(G - 300.0, 0.0, G, 700.0), (0.0, D - 400.0, 900.0, D), (600.0, 900.0, 800.0, 1200.0)]
            for kenar in (False, True):
                a = geometri.yer_adaylari(bolge, 600.0, 500.0, engeller, kenar)
                b = _kaba(bolge, 600.0, 500.0, engeller, kenar)
                _ayni(self, a, b)
                self.assertEqual(
                    [[getattr(v, "t", None) for v in k] for k in a],
                    [[getattr(v, "t", None) for v in k] for k in b],
                )


if __name__ == "__main__":
    unittest.main()
