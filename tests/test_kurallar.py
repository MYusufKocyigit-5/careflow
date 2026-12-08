import pytest

from app.kurallar import aciliyet_bul, dil_bul, kirmizi_bayrak_var_mi, niyet_bul


@pytest.mark.parametrize("metin, dil, niyet", [
    ("Merhaba, burun estetiği fiyatı ne kadar?", "tr", "fiyat"),
    ("Hi, I'd like to book an online consultation next week", "en", "randevu"),
    ("مرحبا، كم تكلفة عملية شفط الدهون؟", "ar", "fiyat"),
    ("Bonjour, combien de temps dure la récupération après une rhinoplastie ?", "fr", "islem_bilgisi"),
    ("Здравствуйте, можно отправить фото для оценки?", "ru", "fotograf_degerlendirme"),
    ("После операции немного отек, это нормально?", "ru", "ameliyat_sonrasi_sikayet"),
    ("Bonjour, je voudrais prendre rendez-vous", "fr", "randevu"),
    ("Merhaba", "tr", "diger"),
])
def test_dil_ve_niyet(metin, dil, niyet):
    assert dil_bul(metin) == dil
    assert niyet_bul(metin) == niyet


def test_ipucu_yoksa_ingilizce():
    assert dil_bul("ok 123") == "en"


def test_kelime_basi_eslesmesi_ic_kelimeyi_yakalamaz():
    # "оценки" içinde "цен" (fiyat kökü) var ama kelime başında değil
    assert niyet_bul("оценки") == "diger"


@pytest.mark.parametrize("metin", [
    "Ameliyattan sonra kanama durmuyor",
    "I have a fever since yesterday",
    "J'ai de la fièvre après l'opération",
    "لدي نزيف بعد العملية",
    "После операции сильное кровотечение",
    "nefes darlığı var",
    "severe pain in my chest",
])
def test_kirmizi_bayrak_bes_dilde(metin):
    bayrak, _ = kirmizi_bayrak_var_mi(metin)
    assert bayrak


def test_sislik_tek_basina_bayrak_degil_kizariklikla_bayrak():
    assert not kirmizi_bayrak_var_mi("Burnumda biraz şişlik var, normal mi?")[0]
    assert kirmizi_bayrak_var_mi("Şişlik arttı ve kızarıklık var")[0]
    assert kirmizi_bayrak_var_mi("swelling and redness around the stitches")[0]


def test_bayraksiz_sorular():
    for metin in ["Fiyat ne kadar?", "Can I book an appointment?", "Здравствуйте, можно отправить фото?"]:
        assert not kirmizi_bayrak_var_mi(metin)[0]


def test_aciliyet():
    assert aciliyet_bul("fiyat", True) == "acil"
    assert aciliyet_bul("ameliyat_sonrasi_sikayet", False) == "yuksek"
    assert aciliyet_bul("randevu", False) == "normal"
