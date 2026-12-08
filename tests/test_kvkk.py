import pytest

from app.kvkk import bas_harfler, luhn_gecerli_mi, maskele, tc_kimlik_gecerli_mi


def test_gecerli_tc_maskelenir():
    metin, bulunan = maskele("TC kimlik numaram 10000000146")
    assert metin == "TC kimlik numaram [TC_NO]"
    assert bulunan == ["TC_NO"]


def test_saglamasi_tutmayan_11_hane_tc_sayilmaz():
    assert not tc_kimlik_gecerli_mi("12345678901")
    metin, bulunan = maskele("sipariş no 12345678901")
    # TC denmez; 11 hane olduğu için telefon kuralına takılır. Fazla maskelemek, eksikten güvenlidir.
    assert "TC_NO" not in bulunan
    assert metin == "sipariş no [TELEFON]"


def test_sifirla_baslayan_tc_gecersiz():
    assert not tc_kimlik_gecerli_mi("01234567890")


@pytest.mark.parametrize("telefon", ["0532 123 45 67", "+90 532 123 45 67", "+44 20 7946 0958", "05321234567"])
def test_telefon_bicimleri_maskelenir(telefon):
    metin, bulunan = maskele(f"numaram {telefon} arayın")
    assert metin == "numaram [TELEFON] arayın"
    assert bulunan == ["TELEFON"]


def test_eposta_iban_kart_maskelenir():
    metin, bulunan = maskele("TR33 0006 1005 1978 6457 8413 26 ve 4111 1111 1111 1111, mail: hasta@example.com")
    assert metin == "[IBAN] ve [KART_NO], mail: [E_POSTA]"
    assert sorted(bulunan) == ["E_POSTA", "IBAN", "KART_NO"]


def test_luhn():
    assert luhn_gecerli_mi("4111111111111111")
    assert not luhn_gecerli_mi("4111111111111112")


def test_kisa_sayilar_ve_tarihler_dokunulmaz():
    metin, bulunan = maskele("Ameliyat 08.12.2026 saat 10:30, 3 gün sonra kontrol")
    assert bulunan == []


def test_bas_harfler():
    assert bas_harfler("Ayşe Yılmaz") == "A. Y."
    assert bas_harfler(None) == "?"
