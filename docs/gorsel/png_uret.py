"""docs/gorsel/index.html sayfasından README PNG'lerini üretir.

Sunucu açmaz; Chrome headless sayfayı file:// ile açar. Görüntü uzun çekilir,
alttaki boş kâğıt alanı kırpılır (Pillow gerekir).
Kullanım:  py -3 docs/gorsel/png_uret.py
"""
import pathlib
import subprocess
import sys
from tempfile import TemporaryDirectory

from PIL import Image

CHROME = pathlib.Path("C:/Program Files/Google/Chrome/Application/chrome.exe")
KLASOR = pathlib.Path(__file__).resolve().parent
SAYFA = (KLASOR / "index.html").as_uri()
ZEMIN = (0xF5, 0xF2, 0xEA)
ALT_PAY = 48  # kırpmadan sonra altta bırakılan piksel (2x ölçekte)

# (dosya, parça, genişlik, çekim yüksekliği) — CSS pikseli; çıktı 2 katı
CEKIMLER = [
    ("kapak.png", "kapak", 1600, 1400),
    ("sahne-1.png", "sahne-1", 1300, 1000),
    ("sahne-2.png", "sahne-2", 1300, 1000),
    ("sahne-3.png", "sahne-3", 1300, 1100),
    ("tam-sayfa.png", None, 1280, 4200),
]


def alti_kirp(yol):
    resim = Image.open(yol).convert("RGB")
    gen, yuk = resim.size
    piksel = resim.load()
    son = 0
    for y in range(yuk - 1, -1, -1):
        if any(max(abs(a - b) for a, b in zip(piksel[x, y], ZEMIN)) > 8 for x in range(0, gen, 2)):
            son = y
            break
    kirpilan = resim.crop((0, 0, gen, min(yuk, son + 1 + ALT_PAY)))
    kirpilan.save(yol, optimize=True)
    return kirpilan.size


def cek(dosya, parca, gen, yuk):
    url = SAYFA + (f"?parca={parca}" if parca else "")
    hedef = KLASOR / dosya
    with TemporaryDirectory(prefix="careflow-chrome-") as profil:
        subprocess.run(
            [
                str(CHROME), "--headless=new", "--disable-gpu", "--hide-scrollbars",
                f"--user-data-dir={profil}", "--force-device-scale-factor=2",
                f"--window-size={gen},{yuk}", "--virtual-time-budget=5000",
                f"--screenshot={hedef}", url,
            ],
            check=True, capture_output=True, timeout=90,
        )
    g, y = alti_kirp(hedef)
    print(f"{dosya}: {g}x{y}")


if __name__ == "__main__":
    if not CHROME.exists():
        sys.exit(f"Chrome bulunamadı: {CHROME}")
    for c in CEKIMLER:
        cek(*c)
