"""KVKK kapısı: metin yapay zekâya gitmeden önce kişisel veriyi maskeler.

Ham metin yalnız yerel veritabanında kalır. Dışarı (bulut LLM, Notion, log)
yalnız maskeli metin ya da kimlik numarası gider.

Sıra önemli: önce uzun ve kesin kalıplar (IBAN, kart), sonra TC, en son telefon.
Böylece bir kart numarası yanlışlıkla "telefon" diye etiketlenmez.
"""
import re

IBAN_KALIBI = re.compile(r"\bTR\s?\d{2}(?:\s?\d{4}){5}\s?\d{2}\b", re.IGNORECASE)
KART_KALIBI = re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)")
TC_KALIBI = re.compile(r"(?<!\d)\d{11}(?!\d)")
EPOSTA_KALIBI = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# Ayraç olarak boşluk, tire, parantez ve nokta (202.555.0100). 10 haneden kısa tarihler etkilenmez.
TELEFON_KALIBI = re.compile(r"(?<![\w+])(?:\+|00)?\d[\d\s\-().]{8,17}\d(?!\w)")


def tc_kimlik_gecerli_mi(numara):
    """Resmî sağlama: 10. hane = ((tekler*7) - çiftler) mod 10, 11. hane = ilk 10 toplamı mod 10."""
    if len(numara) != 11 or not numara.isdigit() or numara[0] == "0":
        return False
    h = [int(c) for c in numara]
    tekler = h[0] + h[2] + h[4] + h[6] + h[8]
    ciftler = h[1] + h[3] + h[5] + h[7]
    if (tekler * 7 - ciftler) % 10 != h[9]:
        return False
    return sum(h[:10]) % 10 == h[10]


def luhn_gecerli_mi(rakamlar):
    """Kart numaralarının sağlama algoritması (Luhn)."""
    toplam = 0
    for i, c in enumerate(reversed(rakamlar)):
        n = int(c)
        if i % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        toplam += n
    return toplam % 10 == 0


def _yalniz_rakam(metin):
    return re.sub(r"\D", "", metin)


def maskele(metin):
    """(maskeli_metin, bulunan_turler) döner. Değerlerin kendisi geri dönmez."""
    bulunan = []

    def degistir(kalip, etiket, kontrol=None):
        nonlocal metin

        def _f(eslesme):
            if kontrol and not kontrol(eslesme.group(0)):
                return eslesme.group(0)  # sağlama tutmadı: dokunma
            bulunan.append(etiket)
            return f"[{etiket}]"

        metin = kalip.sub(_f, metin)

    degistir(IBAN_KALIBI, "IBAN")
    degistir(KART_KALIBI, "KART_NO",
             lambda s: 13 <= len(_yalniz_rakam(s)) <= 19 and luhn_gecerli_mi(_yalniz_rakam(s)))
    degistir(TC_KALIBI, "TC_NO", tc_kimlik_gecerli_mi)
    degistir(EPOSTA_KALIBI, "E_POSTA")
    degistir(TELEFON_KALIBI, "TELEFON", lambda s: 10 <= len(_yalniz_rakam(s)) <= 15)
    return metin, bulunan


def bas_harfler(ad):
    """Notion'a tam ad yerine yalnız baş harfler gider: 'Ayşe Yılmaz' -> 'A. Y.'"""
    parcalar = [p for p in (ad or "").split() if p]
    if not parcalar:
        return "?"
    return " ".join(p[0].upper() + "." for p in parcalar)
