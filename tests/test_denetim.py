"""İkinci göz denetiminde bulunan hataların regresyon testleri (madde numaraları denetim listesine göre)."""
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app import crm, hat, whatsapp
from app.kurallar import kirmizi_bayrak_var_mi
from app.kvkk import maskele
from app.main import uygulama_olustur
from app.saglayicilar import saglayici_sec
from tests.conftest import saat


# ---------- 1) Kırmızı bayrak: beş dilde nefes ifadeleri ve "irin" yanlış alarmı ----------

@pytest.mark.parametrize("metin, bayrak_olmali", [
    ("Soluk alamıyorum", True),
    ("Nefes almakta zorlanıyorum", True),
    ("Birinci kontrol ne zaman?", False),
    ("Yarada irin var", True),
    ("I'm struggling to breathe", True),
    ("I’m having trouble breathing since this morning", True),
    ("Can I breathe through my nose after surgery?", False),
    ("لا أستطيع التنفس", True),
    ("لا استطيع التنفس جيدا", True),
    ("متى موعد المراجعة الأولى؟", False),
    ("Je n'arrive plus à respirer", True),
    ("J’ai du mal à respirer", True),
    ("Quand est le premier contrôle ?", False),
    ("Я задыхаюсь", True),
    ("Мне тяжело дышать", True),
    ("Когда первый контроль?", False),
    # Şefin elle bulduğu kaçaklar (2026-12-08):
    ("Dikiş yerinden kan geliyor durmuyor", True),
    ("عندي حرارة بعد العملية", True),
    ("There is blood coming from the stitches", True),
    ("Du sang coule de la cicatrice", True),
    ("Кровь идет из шва", True),
    ("Burun estetiği fiyatı nedir?", False),
])
def test_kirmizi_bayrak_bes_dil_regresyon(metin, bayrak_olmali):
    assert kirmizi_bayrak_var_mi(metin)[0] is bayrak_olmali


# ---------- 2) Bayrakta sağlayıcı hiç çağrılmaz; form yanıtında acil yönlendirme ----------

class SayanSaglayici:
    ad = "claude"

    def __init__(self):
        self.cagri = 0

    def sinifla(self, metin):
        self.cagri += 1
        return {"dil": "en", "niyet": "diger", "aciliyet": "normal"}

    def taslak_yaz(self, *a):
        self.cagri += 1
        return "taslak"


def test_bayrakta_saglayici_cagrilmaz(con):
    hat.form_lead_isle(con, "Örnek", "05320000000", "bilgi", kvkk_onay=True, an=saat(8, 9))
    saglayici = SayanSaglayici()
    ozet = hat.gelen_mesaji_isle(con, "form", "05320000000", "I'm struggling to breathe", an=saat(8, 10),
                                 saglayici=saglayici)
    assert ozet["kirmizi_bayrak"] and saglayici.cagri == 0
    assert ozet["saglayici"] == "kural"


def test_bayrakta_doktora_bildirim_olayi_ve_bekleyen_listesi(con):
    ozet = hat.gelen_mesaji_isle(con, "whatsapp", "905550000001", "kanama durmuyor", an=saat(8, 10))
    turler = [o["tur"] for o in con.execute("SELECT tur FROM olaylar")]
    assert "doktora_bildirim" in turler
    bekleyen = crm.bekleyen_yukseltmeler(con, an=saat(8, 10, 30))
    assert [b["lead_id"] for b in bekleyen] == [ozet["lead_id"]] and bekleyen[0]["bekleme_dk"] == 30
    hat.yukseltme_ele_alindi(con, ozet["lead_id"], "personel:dr", an=saat(8, 10, 40))
    assert crm.bekleyen_yukseltmeler(con, an=saat(8, 11)) == []


def test_form_yanitinda_acil_yonlendirme(istemci):
    r = istemci.post("/api/form", json={"ad": "Örnek", "telefon": "0532 000 00 00",
                                        "mesaj": "After surgery I have a fever", "kvkk_onay": True})
    assert r.status_code == 200 and "112" in r.json()["acil_yonlendirme"]
    r = istemci.post("/api/form", json={"ad": "Örnek", "telefon": "0532 000 00 01",
                                        "mesaj": "Randevu almak istiyorum", "kvkk_onay": True})
    assert r.json()["acil_yonlendirme"] is None
    assert istemci.get("/api/yukseltmeler/bekleyen").json()["sayi"] == 1


# ---------- 3) PANEL_TOKEN boşken API yalnız yerel isteğe açık ----------

def test_token_yokken_uzak_istemci_401_yerel_200(tmp_path):
    uygulama = uygulama_olustur(str(tmp_path / "a.db"))
    assert TestClient(uygulama, client=("10.0.0.5", 50000)).get("/api/metrikler").status_code == 401
    assert TestClient(uygulama, client=("127.0.0.1", 50000)).get("/api/metrikler").status_code == 200
    assert TestClient(uygulama, client=("::1", 50000)).get("/api/metrikler").status_code == 200


def test_token_varken_uzak_istemci_anahtarla_girer(tmp_path, monkeypatch):
    monkeypatch.setenv("PANEL_TOKEN", "gizli-test")
    uzak = TestClient(uygulama_olustur(str(tmp_path / "a.db")), client=("10.0.0.5", 50000))
    assert uzak.get("/api/metrikler").status_code == 401
    assert uzak.get("/api/metrikler", headers={"X-Panel-Token": "gizli-test"}).status_code == 200


def test_compose_panel_tokeni_zorunlu():
    from app.ayarlar import PROJE_KOKU
    assert "${PANEL_TOKEN:?" in (PROJE_KOKU / "docker-compose.yml").read_text(encoding="utf-8")


# ---------- 4) İmza biçimi ----------

@pytest.mark.parametrize("baslik", ["sha256=ğğğ", "sha256=abc", "sha256=" + "z" * 64, "sha256=" + "é" * 64])
def test_imza_bicimi_bozuksa_false_doner(baslik):
    assert whatsapp.imza_gecerli_mi(b"{}", baslik, "sir") is False


# ---------- 5) 24 saat penceresi sınırları ----------

def test_tam_24_saat_kapali_ve_gelecek_zaman_kapali():
    lead = {"son_whatsapp_mesaji": crm.zaman_yaz(saat(7, 10))}
    assert whatsapp.pencere_acik_mi(lead, saat(8, 9, 59))
    assert not whatsapp.pencere_acik_mi(lead, saat(8, 10))
    assert not whatsapp.pencere_acik_mi(lead, saat(7, 9))  # son mesaj gönderim anından sonra: geçersiz


def test_eski_webhook_son_mesaj_zamanini_ezmez(con):
    hat.gelen_mesaji_isle(con, "whatsapp", "905550000001", "randevu", an=saat(8, 10), dis_mesaj_id="yeni")
    ozet = hat.gelen_mesaji_isle(con, "whatsapp", "905550000001", "randevu", an=saat(7, 9), dis_mesaj_id="eski")
    assert crm.lead_getir(con, ozet["lead_id"])["son_whatsapp_mesaji"] == crm.zaman_yaz(saat(8, 10))


# ---------- 6) Gönderim hatası ilk yanıtı ve takibi kapatmaz ----------

def _hata_veren_istemci():
    return httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(503)))


def test_meta_hatasinda_taslak_onayli_teslim_hata_sla_acik(con, monkeypatch):
    ozet = hat.gelen_mesaji_isle(con, "whatsapp", "905550000001", "randevu", an=saat(8, 10))
    monkeypatch.setenv("WHATSAPP_TOKEN", "test-token")
    monkeypatch.setenv("WHATSAPP_PHONE_NUMBER_ID", "123")
    sonuc = hat.taslak_onayla(con, ozet["taslak_id"], "ayse", an=saat(8, 10, 5), http_client=_hata_veren_istemci())
    assert sonuc == {"durum": "onaylandi", "gonderim": "hata"}
    taslak = con.execute("SELECT durum, teslim_durumu FROM taslaklar").fetchone()
    assert tuple(taslak) == ("onaylandi", "hata")
    lead = crm.lead_getir(con, ozet["lead_id"])
    assert lead["ilk_yanit_zamani"] is None and lead["asama"] == "yeni"
    assert [i["lead_id"] for i in crm.sla_ihlalleri(con, an=saat(8, 11))] == [ozet["lead_id"]]


def test_takip_hatali_gonderimde_yeniden_listelenir(con, monkeypatch):
    ozet = hat.gelen_mesaji_isle(con, "whatsapp", "905550000001", "randevu", an=saat(1, 10))
    hat.asama_guncelle(con, ozet["lead_id"], "operasyon", "personel:ayse", an=saat(1, 11), operasyon_tarihi="2026-12-01")
    monkeypatch.setenv("WHATSAPP_TOKEN", "test-token")
    monkeypatch.setenv("WHATSAPP_PHONE_NUMBER_ID", "123")
    assert hat.sablon_gonder(con, ozet["lead_id"], "takip_7_gun", "n8n", an=saat(8, 9),
                             http_client=_hata_veren_istemci()) == "hata"
    assert crm.takip_bugun(con, an=saat(8, 10))[0]["sablon"] == "takip_7_gun"


def test_takip_30_gun(con):
    ozet = hat.gelen_mesaji_isle(con, "whatsapp", "905550000001", "randevu", an=saat(1, 10))
    hat.asama_guncelle(con, ozet["lead_id"], "takip", "personel:ayse", an=saat(1, 11), operasyon_tarihi="2026-11-08")
    assert crm.takip_bugun(con, an=saat(8, 9))[0]["sablon"] == "takip_30_gun"


# ---------- 7) Noktalı telefon ve fiyat varyantları ----------

def test_noktali_telefon_maskelenir():
    assert maskele("beni 202.555.0100 numarasından arayın")[0] == "beni [TELEFON] numarasından arayın"


@pytest.mark.parametrize("metin", ["Fiyat 2500 lira", "Toplam 2.500 TL", "€2500", "2500€", "2 500 евро", "3000 dolar"])
def test_fiyat_varyantlari_reddedilir(metin):
    assert not hat.taslak_guvenli_mi(metin)


# ---------- 8) Ollama yalnız yerel adreste ----------

@pytest.mark.parametrize("url, beklenen", [
    ("http://localhost:11434", "ollama"), ("http://127.0.0.1:11434", "ollama"), ("http://[::1]:11434", "ollama"),
    ("http://10.0.0.7:11434", "kural"), ("https://ollama.ornek.example", "kural"),
])
def test_ollama_yerel_degilse_reddedilir(monkeypatch, url, beklenen):
    monkeypatch.setenv("SAGLAYICI", "ollama")
    monkeypatch.setenv("OLLAMA_URL", url)
    saglayici, neden = saglayici_sec()
    assert saglayici.ad == beklenen
    assert (neden == "ollama_yerel_degil") is (beklenen == "kural")


def test_uzak_ollama_dususu_kaydedilir(con, monkeypatch):
    monkeypatch.setenv("SAGLAYICI", "ollama")
    monkeypatch.setenv("OLLAMA_URL", "http://10.0.0.7:11434")
    ozet = hat.gelen_mesaji_isle(con, "whatsapp", "905550000001", "randevu", an=saat(8, 10))
    assert ozet["saglayici"] == "kural"
    ayrinti = con.execute("SELECT ayrinti FROM olaylar WHERE tur = 'saglayici_dususu'").fetchone()[0]
    assert json.loads(ayrinti)["neden"] == "ollama_yerel_degil"


# ---------- 9) Notion'a ilgi alanı varsayılan olarak gitmez ----------

def test_notion_govdesinde_ilgi_alani_yok(con):
    from app import notion
    ozet = hat.form_lead_isle(con, "Ayşe Örnek", "05320000000", "bilgi", kvkk_onay=True, ilgi_alani="burun",
                              an=saat(8, 10))
    _, govde = notion.lead_yaz(con, crm.lead_getir(con, ozet["lead_id"]))
    assert "İlgi alanı" not in govde["properties"] and "burun" not in json.dumps(govde, ensure_ascii=False)
