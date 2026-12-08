"""Çevrimdışı, anahtarsız sınıflama: dil, niyet, aciliyet ve kırmızı bayrak.

Bu dosya kasıtlı olarak basit anahtar kelime eşleştirmesi kullanır:
- Her yerde çalışır (internet, anahtar, model gerekmez).
- Neden o sonucu verdiği okunabilir; personel ve denetçi kontrol edebilir.
Bilinen sınır: olumsuzlama ("ateşim yok") anlaşılmaz. Kırmızı bayrakta bu
bilerek kabul edildi: yanlış alarm, kaçırılan acilden daha ucuzdur.
"""
import re

NIYETLER = ("fiyat", "randevu", "islem_bilgisi", "fotograf_degerlendirme",
            "ameliyat_sonrasi_sikayet", "diger")
ACILIYETLER = ("acil", "yuksek", "normal")


def kucult(metin):
    # Python'un lower() fonksiyonu "İ" harfini "i̇" (iki karakter) yapar; önce düzelt.
    return metin.replace("İ", "i").replace("’", "'").lower()


# ---------- Dil ----------

DURAK_KELIMELER = {
    "tr": {"ve", "bir", "bu", "için", "ne", "kadar", "mı", "mi", "merhaba", "ben", "var",
           "nasıl", "sonra", "istiyorum", "ile", "çok", "da", "de", "ameliyat", "randevu"},
    "en": {"the", "and", "is", "i", "my", "to", "for", "how", "what", "hi", "hello",
           "can", "you", "a", "of", "after", "there", "would", "like", "it"},
    "fr": {"le", "la", "les", "et", "est", "je", "pour", "bonjour", "combien", "une",
           "un", "de", "du", "après", "mon", "ma", "vous", "j'ai", "depuis", "est-ce"},
}


def dil_bul(metin):
    """Arapça ve Kiril alfabesi harften tanınır; Latin dillerde durak kelime sayılır."""
    if re.search(r"[؀-ۿ]", metin):
        return "ar"
    if re.search(r"[Ѐ-ӿ]", metin):
        return "ru"
    kelimeler = set(re.findall(r"[\w']+", kucult(metin)))
    puan = {dil: len(kelimeler & liste) for dil, liste in DURAK_KELIMELER.items()}
    if re.search(r"[ğışĞŞİı]", metin):
        puan["tr"] += 2
    if re.search(r"[éèêàùâîôûœ]", metin):
        puan["fr"] += 2
    en_iyi = max(puan, key=puan.get)
    # Hiç ipucu yoksa İngilizce: klinik ağırlıklı yabancı hastaya hizmet veriyor.
    return en_iyi if puan[en_iyi] > 0 else "en"


# ---------- Niyet ----------
# Kelime BAŞI eşleşir, sonu serbest: "fiyat" -> "fiyatı", "цен" -> "цены" yakalanır,
# ama "оценки" içindeki "цен" yakalanmaz.
NIYET_ANAHTARLARI = {
    "ameliyat_sonrasi_sikayet": [
        "ameliyattan sonra", "ameliyat sonrası", "operasyondan sonra", "ağrı", "şişlik", "morarma", "dikiş",
        "after surgery", "after the surgery", "after my surgery", "had my surgery", "had surgery", "post-op", "swelling", "bruis", "stitches", "pain",
        "après l'opération", "après mon opération", "gonflement", "douleur", "points de suture",
        "بعد العملية", "تورم", "ألم", "غرز",
        "после операции", "отек", "отёк", "боль", "швы", "синяк",
    ],
    "fotograf_degerlendirme": [
        "fotoğraf", "resim", "[image]", "[görsel]",
        "photo", "picture", "pics",
        "صور", "صورة",
        "фото", "снимк",
    ],
    "randevu": [
        "randevu", "konsültasyon", "görüşme", "muayene",
        "appointment", "book", "consultation", "schedule",
        "rendez-vous",
        "موعد", "استشارة", "حجز",
        "запис", "консультац", "приём", "прием",
    ],
    "fiyat": [
        "fiyat", "ücret", "ne kadar", "kaç para", "maliyet",
        "price", "cost", "how much", "fees",
        "prix", "coût", "combien", "tarif",
        "سعر", "تكلفة", "بكم",
        "цен", "стоимост", "сколько стоит",
    ],
    "islem_bilgisi": [
        "nedir", "nasıl", "iyileşme", "bilgi", "hakkında",
        "how long", "recovery", "information", "what is", "procedure",
        "combien de temps", "récupération", "informations", "comment",
        "معلومات", "التعافي", "كم مدة",
        "восстановлен", "информац", "как проходит",
    ],
}


def _kelime_basi_var_mi(anahtar, metin):
    kalip = re.escape(anahtar)
    if anahtar[0].isalnum():
        kalip = r"\b" + kalip
    return re.search(kalip, metin) is not None


def niyet_bul(metin):
    """En çok anahtar eşleşen niyet kazanır. Eşitlikte sözlükteki sıra önceliklidir
    (ameliyat sonrası şikâyet en önde: kaçırılmaması en önemli olan o)."""
    kucuk = kucult(metin)
    en_iyi, en_iyi_puan = "diger", 0
    for niyet, anahtarlar in NIYET_ANAHTARLARI.items():
        puan = sum(1 for a in anahtarlar if _kelime_basi_var_mi(a, kucuk))
        if puan > en_iyi_puan:
            en_iyi, en_iyi_puan = niyet, puan
    return en_iyi


# ---------- Kırmızı bayrak ----------
# Tek başına yeterli belirtiler (düzenli ifade, küçük harfli metinde aranır).
# Kısa köklerde \b kelime başı şart ("irin" -> "birinci" yanlış alarmı). Arapçada \b yok:
# "ال" takısı kelimeye bitişik yazılır ("النزيف"), sınır koyarsak gerçek belirtiyi kaçırırız.
KIRMIZI_TEK = [
    # Türkçe
    r"\bateş", r"\bkanama", r"\bkanıyor", r"nefes darlığı", r"nefes alam", r"nefes almakta zorlan",
    r"soluk alam", r"nefesim daral", r"\bboğuluyor", r"şiddetli ağrı", r"dayanılmaz ağrı",
    r"göğüs ağrısı", r"\bbayıl", r"\birin", r"\bkan (geliyor|akıyor|sızıyor|durmuyor)",
    # İngilizce
    r"\bfever", r"\bbleed", r"short(ness)? of breath", r"can'?t breathe", r"cannot breathe",
    r"(struggl\w*|trouble|difficulty|hard) (to )?breath", r"\bbreathless",
    r"severe pain", r"unbearable pain", r"chest pain", r"\bfaint", r"\bpus\b", r"\bblood (is )?(coming|leaking|oozing)",
    # Fransızca
    r"fièvre", r"\bsaign", r"essouffl", r"mal à respirer", r"n'arrive (plus |pas )?à respirer",
    r"difficult\w* à respirer", r"douleur (intense|insupportable|très forte)", r"douleur thoracique",
    r"évanoui", r"\bpus\b", r"du sang (coule|sort)",
    # Arapça
    r"حمى", r"حرارة مرتفعة", r"(عندي|لدي) (حرارة|سخونة)", r"سخونة", r"نزيف", r"ضيق (في )?(ال)?(تنفس|نفس)", r"صعوبة في التنفس",
    r"لا (أ|ا)ستطيع التنفس", r"ألم شديد", r"إغماء", r"صديد",
    # Rusça
    r"температур", r"\bжар\b", r"кровотеч", r"кровит", r"кровь (идет|идёт|течет|течёт)", r"одышк", r"задыха", r"(трудно|тяжело) дышать",
    r"не могу дышать", r"сильная боль", r"невыносим", r"обморок", r"потерял[а]? сознание", r"\bгно",
]
# Birlikte görülünce bayrak: şişlik + kızarıklık (enfeksiyon belirtisi olabilir).
SISLIK = r"şiş|swell|swollen|gonfl|تورم|отек|отёк"
KIZARIKLIK = r"kızar|\bred(ness)?\b|rougeur|rouge|احمرار|покраснен"


def kirmizi_bayrak_var_mi(metin):
    """(True/False, eşleşen_ifade) döner. Bu karar hiçbir zaman LLM'e bırakılmaz."""
    kucuk = kucult(metin)
    for kalip in KIRMIZI_TEK:
        eslesme = re.search(kalip, kucuk)
        if eslesme:
            return True, eslesme.group(0)
    if re.search(SISLIK, kucuk) and re.search(KIZARIKLIK, kucuk):
        return True, "şişlik+kızarıklık"
    return False, None


def aciliyet_bul(niyet, kirmizi_bayrak):
    if kirmizi_bayrak:
        return "acil"
    if niyet == "ameliyat_sonrasi_sikayet":
        return "yuksek"
    return "normal"
