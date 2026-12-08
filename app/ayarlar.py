"""Ayarlar ortam değişkenlerinden okunur. Gizli anahtarlar koda ya da depoya yazılmaz."""
import os
from datetime import timedelta, timezone
from pathlib import Path

# İstanbul 2016'dan beri yaz saati uygulamıyor; sabit UTC+3 yeterli ve
# Windows'ta ek tzdata paketi gerektirmez.
ISTANBUL = timezone(timedelta(hours=3))

PROJE_KOKU = Path(__file__).resolve().parent.parent


def ayar(ad, varsayilan=""):
    """Her çağrıda ortamdan okur; testler monkeypatch ile değiştirebilsin diye önbellek yok."""
    return os.environ.get(ad, varsayilan)


def env_dosyasini_yukle(yol=None):
    """Basit .env okuyucu: KEY=VALUE satırları. Zaten tanımlı değişkeni ezmez."""
    yol = Path(yol or PROJE_KOKU / ".env")
    if not yol.exists():
        return
    for satir in yol.read_text(encoding="utf-8").splitlines():
        satir = satir.strip()
        if not satir or satir.startswith("#") or "=" not in satir:
            continue
        anahtar, deger = satir.split("=", 1)
        os.environ.setdefault(anahtar.strip(), deger.strip())
