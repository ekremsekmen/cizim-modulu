"""BÜTÜN TESTLERDE:  programın kaydına beklenmeyen ERROR düşerse test kırılır.

Uçların son savunması ( uclar/uc_ortak.hata_kaydi ) ve yedek yollar
programın hatasını kullanıcıya genel iletiyle ya da eksik çizimle gösterir,
ayrıntıyı kayda ERROR yazar ( cizim/sorun.py BILINEN dışındaki her istisna ).
Yanıtı denetlemeyen bir test o hatayı görmezdi:  21 Eki son denetiminde
yutulan hatalar ancak istisnaları izleyen ayrı bir araçla bulunmuştu.

ERROR bekleyen test onu assertLogs ile yakalar ( yakalanan kayıt buraya
düşmez )."""

import faulthandler
import logging
import os
import tempfile

import pytest

#  SEÇİCİNİN DİSK ÖNBELLEĞİ ( uclar/avan_secici._Onbellek — işçiler arası ):  her test sürecine
#  kendi boş klasörü.  Paylaşılsaydı bir testin araması öbür süreçte / sonraki koşuda önbellekten
#  gelir, "arama yapıldı mı / durdu mu" diyen testler başka sonuç görürdü.  Uçtan uca testin
#  sunucusu ortamı devralır ( aynı klasör ).
os.environ.setdefault("AVAN_SECICI_ONBELLEK", tempfile.mkdtemp(prefix="secici-onbellek-"))

#  Programın kaydedicileri:  logging.getLogger(__name__) — paket adları
PROGRAM = frozenset(("temel", "tasarim", "cizim", "motor", "ciktilar", "uclar", "main"))


@pytest.fixture(autouse=True)
def _beklenmeyen_hata_kaydi(caplog):
    yield
    hatalar = [
        r
        for r in caplog.get_records("call")
        if r.levelno >= logging.ERROR and r.name.split(".")[0] in PROGRAM
    ]
    if hatalar:
        pytest.fail(
            "programın kaydına beklenmeyen ERROR düştü ( yutulan hata ):\n"
            + "\n".join(f"  {r.name}:  {r.getMessage()}" for r in hatalar),
            pytrace=False,
        )


#  İşçi süreç testler bittikten sonra bu kadar sn içinde kapanmazsa ( pytest_sessionfinish ).  300
#  kısaydı:  işini erken bitiren işçi, öbürleri son uzun testleri ( ~7 dk ) koşarken meşru bekler —
#  bekçi onları vurdu ( #179 üçüncü koşu, 6 sahte "çöktü" )
OTURUM_SONU_SINIRI = 1800


@pytest.hookimpl(trylast=True)
def pytest_sessionfinish(session):
    """TAKILMA BEKÇİSİ — OTURUM SONU ( 29 Kas, #179 ):  CI'da tam iş testler %98'i geçtikten sonra
    40 dakika bekleyip iptal oldu, test sınırı ( kontrol.py TEST_SINIRI ) ateşlenmedi — takılma bir
    testin içinde değil, işçinin kapanışında olabilir ( kapanmayan iş parçacığı ).  İşçi
    OTURUM_SONU_SINIRI sn içinde kapanmazsa bütün iş parçacıklarının yığını yazılır ve süreç
    kapanır ( faulthandler:  GIL tutulsa da yazar ) — iş saatlerce asılı kalmaz, yeri görünür."""
    if os.environ.get("PYTEST_XDIST_WORKER"):
        faulthandler.dump_traceback_later(OTURUM_SONU_SINIRI, exit=True)
