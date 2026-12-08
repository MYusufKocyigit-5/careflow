"""Bilgi bankası: kb/*.md dosyalarını parçalara böler ve saf Python BM25 ile arar.

Neden vektör veritabanı yok: 6 dosyalık bir SSS için BM25 yeterli, kurulum
gerektirmez ve sonucu açıklanabilir (hangi kelime eşleşti belli).
Büyüyünce geçiş yolu README'de: pgvector + embedding, aynı `ara()` arayüzüyle.
"""
import math
import re
from collections import Counter
from pathlib import Path

from .ayarlar import PROJE_KOKU
from .kurallar import kucult

KB_KLASORU = PROJE_KOKU / "kb"

# Çevrimdışı modda hasta başka dilde yazsa da Türkçe bilgi bankasında arama
# yapabilmek için, niyete göre sorguya Türkçe kelimeler eklenir.
NIYET_SORGU_KELIMELERI = {
    "fiyat": "fiyat ücret teklif ödeme",
    "randevu": "randevu online görüşme muayene",
    "islem_bilgisi": "işlem genel bilgi iyileşme süreç",
    "fotograf_degerlendirme": "fotoğraf değerlendirme ön görüşme",
    "ameliyat_sonrasi_sikayet": "ameliyat sonrası takip bakım",
    "diger": "randevu adres ulaşım",
}


def kelimelere_ayir(metin):
    """Küçük harf + ilk 5 harf. Türkçe ekli dil olduğu için basit bir kök bulma:
    'ameliyattan' ve 'ameliyat' ikisi de 'ameli' olur."""
    return [k[:5] for k in re.findall(r"\w+", kucult(metin)) if len(k) > 1]


def parcalara_bol(klasor=KB_KLASORU):
    """Her '## ' başlığı bir parça. Kimlik: dosya-adi#sira (ör. fiyat-politikasi#1)."""
    parcalar = []
    for dosya in sorted(Path(klasor).glob("*.md")):
        bolumler = re.split(r"^## ", dosya.read_text(encoding="utf-8"), flags=re.MULTILINE)
        for sira, bolum in enumerate(bolumler[1:], start=1):  # [0] = dosya başı / ÖRNEK uyarısı
            baslik, _, govde = bolum.partition("\n")
            parcalar.append({
                "id": f"{dosya.stem}#{sira}",
                "baslik": baslik.strip(),
                "metin": govde.strip(),
            })
    return parcalar


class BM25:
    """Klasik BM25 (k1=1.5, b=0.75). Her parça için kelime sayıları bir kez hesaplanır."""

    def __init__(self, parcalar, k1=1.5, b=0.75):
        self.parcalar = parcalar
        self.k1, self.b = k1, b
        self.sayimlar = [Counter(kelimelere_ayir(p["baslik"] + " " + p["metin"])) for p in parcalar]
        self.uzunluklar = [sum(s.values()) for s in self.sayimlar]
        self.ort_uzunluk = sum(self.uzunluklar) / max(len(parcalar), 1)
        belge_frekansi = Counter()
        for sayim in self.sayimlar:
            belge_frekansi.update(sayim.keys())
        n = len(parcalar)
        self.idf = {k: math.log(1 + (n - df + 0.5) / (df + 0.5)) for k, df in belge_frekansi.items()}

    def ara(self, sorgu, k=3):
        sorgu_kelimeleri = kelimelere_ayir(sorgu)
        sonuclar = []
        for i, sayim in enumerate(self.sayimlar):
            puan = 0.0
            for kelime in sorgu_kelimeleri:
                tf = sayim.get(kelime, 0)
                if tf == 0:
                    continue
                payda = tf + self.k1 * (1 - self.b + self.b * self.uzunluklar[i] / self.ort_uzunluk)
                puan += self.idf[kelime] * tf * (self.k1 + 1) / payda
            if puan > 0:
                sonuclar.append({**self.parcalar[i], "puan": round(puan, 3)})
        sonuclar.sort(key=lambda p: p["puan"], reverse=True)
        return sonuclar[:k]


_dizin = None


def dizin():
    """Bilgi bankası bir kez okunur (süreç ömrü boyunca)."""
    global _dizin
    if _dizin is None:
        _dizin = BM25(parcalara_bol())
    return _dizin


def ilgili_parcalar(maskeli_metin, niyet, k=3):
    sorgu = maskeli_metin + " " + NIYET_SORGU_KELIMELERI.get(niyet, "")
    return dizin().ara(sorgu, k=k)
