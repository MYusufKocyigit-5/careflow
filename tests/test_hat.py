"""Hattın tamamı: tekrar kontrolü, kırmızı bayrak, onay akışı, 24 saat penceresi."""
import json

import pytest

from app import crm, hat
from app.metinler import GUVENLI_MESAJ
from app.whatsapp import PencereKapali
from tests.conftest import saat


def isle(con, metin, an, numara="905550000001", mesaj_id=None, **kw):
    return hat.gelen_mesaji_isle(con, "whatsapp", numara, metin, an=an, ad="Örnek Hasta",
                                 dis_mesaj_id=mesaj_id, **kw)


def gonderimler(con, hedef="whatsapp"):
    return [json.loads(s["govde"]) | {"_durum": s["durum"]}
            for s in con.execute("SELECT * FROM gonderimler WHERE hedef = ? ORDER BY id", (hedef,))]


def test_ayni_mesaj_kimligi_bir_kez_islenir(con):
    ilk = isle(con, "Fiyat ne kadar?", saat(8, 10), mesaj_id="wamid.1")
    ikinci = isle(con, "Fiyat ne kadar?", saat(8, 10), mesaj_id="wamid.1")
    assert ilk["durum"] == "islendi" and ikinci["durum"] == "tekrar"
    assert con.execute("SELECT COUNT(*) FROM mesajlar").fetchone()[0] == 1
    assert con.execute("SELECT COUNT(*) FROM taslaklar").fetchone()[0] == 1


def test_yeni_hastaya_aydinlatma_ve_onay_kuyrugu(con):
    ozet = isle(con, "Hi, how much is rhinoplasty?", saat(8, 10), mesaj_id="wamid.2")
    assert ozet["dil"] == "en" and ozet["niyet"] == "fiyat"
    assert ozet["otomatik"] == "aydinlatma"
    assert ozet["kaynaklar"][0].startswith("fiyat-politikasi")
    lead = crm.lead_getir(con, ozet["lead_id"])
    assert lead["riza_durumu"] == "aydinlatma_gonderildi"
    giden = gonderimler(con)
    assert len(giden) == 1 and giden[0]["_durum"] == "dry-run"  # token yok: istek atılmadı
    taslak = con.execute("SELECT * FROM taslaklar").fetchone()
    assert taslak["durum"] == "bekliyor"


def test_ham_metin_yalniz_yerelde_maskeli_kayitli(con):
    isle(con, "Randevu için TC 10000000146, tel 0532 123 45 67", saat(8, 11))
    m = con.execute("SELECT * FROM mesajlar").fetchone()
    assert "10000000146" in m["ham_metin"]
    assert m["maskeli_metin"] == "Randevu için TC [TC_NO], tel [TELEFON]"
    assert m["maskelenen"] == "TC_NO,TELEFON"
    # Denetim izinde / log ayrıntısında ham numara yok
    for o in con.execute("SELECT ayrinti FROM olaylar"):
        assert "10000000146" not in o["ayrinti"]


def test_kirmizi_bayrak_taslak_uretmez_doktora_yukseltir(con):
    ozet = isle(con, "After surgery there is bleeding that won't stop", saat(8, 12), mesaj_id="wamid.3")
    assert ozet["kirmizi_bayrak"] and ozet["aciliyet"] == "acil"
    assert ozet["taslak_id"] is None
    assert con.execute("SELECT COUNT(*) FROM taslaklar").fetchone()[0] == 0
    lead = crm.lead_getir(con, ozet["lead_id"])
    assert lead["yukseltildi"] == 1
    giden = gonderimler(con)
    assert len(giden) == 1  # yalnız güvenli tek cümle; aydınlatma bile değil
    assert giden[0]["text"]["body"] == GUVENLI_MESAJ["en"]
    assert "112" in giden[0]["text"]["body"]
    assert crm.metrikler(con)["doktora_yukseltme"] == 1


def test_onay_gonderir_ilk_yaniti_ve_asamayi_gunceller(con):
    ozet = isle(con, "Merhaba, randevu almak istiyorum", saat(8, 10))
    sonuc = hat.taslak_onayla(con, ozet["taslak_id"], "ayse", an=saat(8, 10, 12))
    assert sonuc == {"durum": "onaylandi", "gonderim": "dry-run"}
    lead = crm.lead_getir(con, ozet["lead_id"])
    assert lead["asama"] == "yanitlandi"
    assert crm.metrikler(con)["medyan_ilk_yanit_dk"] == 12.0
    turler = [o["tur"] for o in con.execute("SELECT tur FROM olaylar")]
    assert "taslak_onaylandi" in turler and "asama_degisti" in turler
    aktorler = {o["aktor"] for o in con.execute("SELECT aktor FROM olaylar")}
    assert "personel:ayse" in aktorler


def test_duzenlenen_taslak_duzenlendi_olarak_kaydedilir(con):
    ozet = isle(con, "Merhaba, randevu almak istiyorum", saat(8, 10))
    sonuc = hat.taslak_onayla(con, ozet["taslak_id"], "ayse", "Yarın 14:00 uygun mu?", an=saat(8, 10, 5))
    assert sonuc["durum"] == "duzenlendi"
    assert gonderimler(con)[-1]["text"]["body"] == "Yarın 14:00 uygun mu?"


def test_ayni_taslak_iki_kez_onaylanamaz(con):
    ozet = isle(con, "randevu", saat(8, 10))
    hat.taslak_onayla(con, ozet["taslak_id"], "ayse", an=saat(8, 10, 5))
    with pytest.raises(ValueError):
        hat.taslak_onayla(con, ozet["taslak_id"], "ayse", an=saat(8, 10, 6))


def test_reddedilen_taslak_gonderilmez(con):
    ozet = isle(con, "randevu", saat(8, 10))
    once = len(gonderimler(con))
    hat.taslak_reddet(con, ozet["taslak_id"], "ayse")
    assert len(gonderimler(con)) == once
    assert con.execute("SELECT durum FROM taslaklar").fetchone()[0] == "reddedildi"


def test_24_saat_penceresi_kapaliysa_serbest_metin_engellenir(con):
    ozet = isle(con, "Merhaba, randevu almak istiyorum", saat(7, 12, 0))
    with pytest.raises(PencereKapali):
        hat.taslak_onayla(con, ozet["taslak_id"], "ayse", an=saat(8, 13, 0))  # 25 saat sonra
    assert con.execute("SELECT durum FROM taslaklar").fetchone()[0] == "engellendi_24s"
    # Şablon ise gider ve ilk yanıt sayılır
    assert hat.sablon_gonder(con, ozet["lead_id"], "yeniden_iletisim", "personel:ayse", an=saat(8, 13, 1)) == "dry-run"
    son = gonderimler(con)[-1]
    assert son["type"] == "template" and son["template"]["name"] == "yeniden_iletisim"


def test_24_saatin_icinde_serbest_metin_gider(con):
    ozet = isle(con, "randevu", saat(7, 13, 0))
    assert hat.taslak_onayla(con, ozet["taslak_id"], "ayse", an=saat(8, 12, 59))["gonderim"] == "dry-run"


def test_hasta_yeniden_yazinca_pencere_yenilenir(con):
    isle(con, "randevu", saat(6, 10), mesaj_id="a")
    ozet = isle(con, "hala bekliyorum, randevu?", saat(8, 9), mesaj_id="b")
    assert hat.taslak_onayla(con, ozet["taslak_id"], "ayse", an=saat(8, 9, 10))["durum"] == "onaylandi"


def test_form_leadi_onaysiz_kaydedilmez(con):
    with pytest.raises(ValueError):
        hat.form_lead_isle(con, "Ayşe Örnek", "0532 000 00 00", "bilgi", kvkk_onay=False)
    assert con.execute("SELECT COUNT(*) FROM leadler").fetchone()[0] == 0


def test_form_leadi_acik_rizali_ve_whatsapp_serbest_metni_engelli(con):
    ozet = hat.form_lead_isle(con, "Ayşe Örnek", "0532 000 00 00", "Meme estetiği hakkında bilgi almak istiyorum",
                              kvkk_onay=True, ilgi_alani="meme", an=saat(8, 13))
    lead = crm.lead_getir(con, ozet["lead_id"])
    assert lead["riza_durumu"] == "acik_riza" and lead["kanal"] == "form"
    with pytest.raises(PencereKapali):
        hat.taslak_onayla(con, ozet["taslak_id"], "ayse", an=saat(8, 13, 5))


def test_fiyat_rakami_iceren_taslak_reddedilir(con):
    class RakamYazan:
        ad = "sahte"

        def sinifla(self, metin):
            return {"dil": "tr", "niyet": "fiyat", "aciliyet": "normal"}

        def taslak_yaz(self, *a):
            return "Burun estetiği 2.500 EUR."

    ozet = isle(con, "fiyat?", saat(8, 10), saglayici=RakamYazan())
    taslak = con.execute("SELECT metin FROM taslaklar WHERE id = ?", (ozet["taslak_id"],)).fetchone()[0]
    assert "EUR" not in taslak and "kişiye özel" in taslak
    assert con.execute("SELECT COUNT(*) FROM olaylar WHERE tur = 'taslak_guvenlik_reddi'").fetchone()[0] == 1


def test_taslak_guvenlik_kontrolu():
    assert not hat.taslak_guvenli_mi("Fiyat €900")
    assert not hat.taslak_guvenli_mi("Toplam 45.000 TL")
    assert hat.taslak_guvenli_mi("Acil durumda 112'yi arayın; 1. ve 7. gün kontrol.")
