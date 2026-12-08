"""WhatsApp imzası ve Notion bağdaştırıcısı (dry-run + httpx mock)."""
import hashlib
import hmac
import json

import httpx

from app import crm, hat, notion
from app.whatsapp import imza_gecerli_mi, mesajlari_cikar
from tests.conftest import TEST_SIRRI, saat


def imzala(govde: bytes, sir=TEST_SIRRI):
    return "sha256=" + hmac.new(sir.encode(), govde, hashlib.sha256).hexdigest()


def test_imza_dogru():
    govde = b'{"entry": []}'
    assert imza_gecerli_mi(govde, imzala(govde), TEST_SIRRI)


def test_imza_yanlis_sir_ya_da_degismis_govde():
    govde = b'{"entry": []}'
    assert not imza_gecerli_mi(govde, imzala(govde, "baska-sir"), TEST_SIRRI)
    assert not imza_gecerli_mi(b'{"entry": [1]}', imzala(govde), TEST_SIRRI)


def test_imza_basligi_yoksa_ya_da_sir_tanimsizsa_reddedilir():
    govde = b"{}"
    assert not imza_gecerli_mi(govde, None, TEST_SIRRI)
    assert not imza_gecerli_mi(govde, imzala(govde, ""), "")


def test_webhook_govdesi_okunur_durum_bildirimleri_atlanir():
    govde = {"entry": [{"changes": [{"value": {
        "contacts": [{"wa_id": "905551112233", "profile": {"name": "Örnek"}}],
        "messages": [
            {"id": "wamid.A", "from": "905551112233", "timestamp": "1796716800", "type": "text",
             "text": {"body": "Merhaba"}},
            {"id": "wamid.B", "from": "905551112233", "timestamp": "1796716900", "type": "image",
             "image": {"caption": "burnum"}},
        ],
        "statuses": [{"id": "wamid.X", "status": "read"}],
    }}]}]}
    mesajlar = mesajlari_cikar(govde)
    assert [m["dis_mesaj_id"] for m in mesajlar] == ["wamid.A", "wamid.B"]
    assert mesajlar[0]["ad"] == "Örnek"
    assert mesajlar[1]["metin"] == "[image] burnum"


def _form_lead(con):
    ozet = hat.form_lead_isle(con, "Ayşe Örnek", "05320000000", "Ameliyat sonrası ağrım var mı diye soracaktım",
                              kvkk_onay=True, ilgi_alani="burun", an=saat(8, 10))
    return crm.lead_getir(con, ozet["lead_id"])


def test_notion_dry_run_saglik_verisi_gondermez(con):
    lead = _form_lead(con)
    durum, govde = notion.lead_yaz(con, lead, an=saat(8, 10))
    assert durum == "dry-run"
    assert govde["properties"]["Ad"]["title"][0]["text"]["content"] == "A. Ö."
    duz = json.dumps(govde, ensure_ascii=False)
    for yasak in ("Ayşe", "0532", "05320000000", "ağrı", "Ameliyat", "niyet", "aciliyet"):
        assert yasak not in duz
    assert con.execute("SELECT durum FROM gonderimler WHERE hedef = 'notion'").fetchone()[0] == "dry-run"


def test_notion_token_varsa_pages_create_cagrilir(con, monkeypatch):
    monkeypatch.setenv("NOTION_TOKEN", "test-token")
    monkeypatch.setenv("NOTION_DATABASE_ID", "db-123")
    yakalanan = {}

    def isleyici(istek):
        yakalanan["url"] = str(istek.url)
        yakalanan["surum"] = istek.headers["Notion-Version"]
        yakalanan["govde"] = json.loads(istek.content)
        return httpx.Response(200, json={"object": "page", "id": "sayfa-1"})

    lead = _form_lead(con)
    durum, _ = notion.lead_yaz(con, lead, http_client=httpx.Client(transport=httpx.MockTransport(isleyici)))
    assert durum == "gonderildi"
    assert yakalanan["url"] == "https://api.notion.com/v1/pages"
    assert yakalanan["govde"]["parent"] == {"database_id": "db-123"}
    assert yakalanan["govde"]["properties"]["Aşama"]["select"]["name"] == "yeni"
    assert "İlgi alanı" not in yakalanan["govde"]["properties"]


def test_notion_hatasi_olay_olarak_sayilir(con, monkeypatch):
    monkeypatch.setenv("NOTION_TOKEN", "test-token")
    monkeypatch.setenv("NOTION_DATABASE_ID", "db-123")
    lead = _form_lead(con)
    istemci = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500)))
    durum, _ = notion.lead_yaz(con, lead, http_client=istemci)
    assert durum == "hata"
    assert crm.metrikler(con)["otomasyon_hatasi"] == 1


def test_whatsapp_token_varsa_graph_api_cagrilir(con, monkeypatch):
    monkeypatch.setenv("WHATSAPP_TOKEN", "test-token")
    monkeypatch.setenv("WHATSAPP_PHONE_NUMBER_ID", "12345")
    istekler = []

    def isleyici(istek):
        istekler.append(json.loads(istek.content))
        return httpx.Response(200, json={"messages": [{"id": "wamid.giden"}]})

    istemci = httpx.Client(transport=httpx.MockTransport(isleyici))
    ozet = hat.gelen_mesaji_isle(con, "whatsapp", "905551112233", "randevu", an=saat(8, 10), http_client=istemci)
    assert ozet["otomatik"] == "aydinlatma"
    assert istekler[0]["to"] == "905551112233" and istekler[0]["type"] == "text"
