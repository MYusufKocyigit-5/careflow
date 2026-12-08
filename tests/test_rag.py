from app.rag import BM25, ilgili_parcalar, kelimelere_ayir, parcalara_bol


def test_bilgi_bankasi_ornek_etiketli_ve_parcali():
    parcalar = parcalara_bol()
    assert len(parcalar) >= 15
    kimlikler = {p["id"] for p in parcalar}
    assert "fiyat-politikasi#1" in kimlikler
    assert all("#" in k for k in kimlikler)


def test_turkce_kok_kirpma():
    assert kelimelere_ayir("ameliyattan") == kelimelere_ayir("Ameliyat")


def test_fiyat_sorusu_fiyat_politikasini_getirir():
    sonuc = ilgili_parcalar("Burun estetiği fiyatı ne kadar?", "fiyat")
    assert sonuc[0]["id"].startswith("fiyat-politikasi")


def test_baska_dilde_soru_niyet_kelimeleriyle_turkce_kaynak_bulur():
    sonuc = ilgili_parcalar("Здравствуйте, можно записаться?", "randevu")
    assert sonuc[0]["id"].startswith("randevu-sureci")


def test_ameliyat_sonrasi_takip_parcasi():
    ids = [p["id"] for p in ilgili_parcalar("After my surgery, when do you check on me?", "ameliyat_sonrasi_sikayet")]
    assert any(i.startswith("ameliyat-sonrasi") for i in ids)


def test_bm25_ilgisiz_sorgu_bos_doner():
    dizin = BM25([{"id": "a#1", "baslik": "randevu", "metin": "online görüşme"}])
    assert dizin.ara("xyzzy") == []
