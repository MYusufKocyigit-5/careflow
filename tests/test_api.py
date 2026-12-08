"""Uçtan uca: FastAPI TestClient ile webhook -> taslak -> onay -> metrik."""
import hashlib
import hmac
import json
import time

from tests.conftest import TEST_SIRRI


def imzali_gonder(istemci, govde):
    ham = json.dumps(govde).encode()
    imza = "sha256=" + hmac.new(TEST_SIRRI.encode(), ham, hashlib.sha256).hexdigest()
    return istemci.post("/webhook/whatsapp", content=ham,
                        headers={"X-Hub-Signature-256": imza, "Content-Type": "application/json"})


def wa_govdesi(mesaj_id, metin, numara="905551112233"):
    return {"entry": [{"changes": [{"value": {
        "contacts": [{"wa_id": numara, "profile": {"name": "Örnek Hasta"}}],
        "messages": [{"id": mesaj_id, "from": numara, "timestamp": str(int(time.time())),
                      "type": "text", "text": {"body": metin}}],
    }}]}]}


def test_get_dogrulama(istemci):
    r = istemci.get("/webhook/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "dogrulama-test",
                                                 "hub.challenge": "12345"})
    assert r.status_code == 200 and r.text == "12345"
    r = istemci.get("/webhook/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "yanlis",
                                                 "hub.challenge": "12345"})
    assert r.status_code == 403


def test_imzasiz_webhook_401(istemci):
    r = istemci.post("/webhook/whatsapp", json=wa_govdesi("wamid.1", "Merhaba"))
    assert r.status_code == 401


def test_uctan_uca_webhook_onay_metrik(istemci):
    r = imzali_gonder(istemci, wa_govdesi("wamid.1", "Merhaba, randevu almak istiyorum"))
    assert r.status_code == 200 and r.json()["durumlar"] == ["islendi"]
    r = imzali_gonder(istemci, wa_govdesi("wamid.1", "Merhaba, randevu almak istiyorum"))
    assert r.json()["durumlar"] == ["tekrar"]

    leadler = istemci.get("/api/leadler").json()
    assert len(leadler) == 1 and leadler[0]["bekleyen"] == 1
    detay = istemci.get(f"/api/leadler/{leadler[0]['id']}").json()
    taslak = detay["taslaklar"][0]
    assert taslak["kaynaklar"][0].startswith("randevu-sureci")

    r = istemci.post(f"/api/taslaklar/{taslak['id']}/onayla", json={"personel": "ayse"})
    assert r.status_code == 200 and r.json()["gonderim"] == "dry-run"
    r = istemci.post(f"/api/taslaklar/{taslak['id']}/onayla", json={"personel": "ayse"})
    assert r.status_code == 400

    m = istemci.get("/api/metrikler").json()
    assert m["acik_lead"] == 1 and m["asama_dagilimi"]["yanitlandi"] == 1
    assert m["onay_bekleyen_taslak"] == 0
    assert istemci.get("/api/sla/ihlaller").json()["sayi"] == 0


def test_kirmizi_bayrak_api_uzerinden(istemci):
    imzali_gonder(istemci, wa_govdesi("wamid.9", "After my surgery I have a fever"))
    lead = istemci.get("/api/leadler").json()[0]
    assert lead["yukseltildi"] == 1 and lead["bekleyen"] == 0
    assert istemci.get("/api/metrikler").json()["doktora_yukseltme"] == 1


def test_form_ucu(istemci):
    r = istemci.post("/api/form", json={"ad": "Ayşe Örnek", "telefon": "0532 000 00 00",
                                        "mesaj": "Bilgi almak istiyorum", "kvkk_onay": False})
    assert r.status_code == 400
    r = istemci.post("/api/form", json={"ad": "Ayşe Örnek", "telefon": "0532 000 00 00",
                                        "mesaj": "Bilgi almak istiyorum", "kvkk_onay": True, "ilgi_alani": "burun"})
    assert r.status_code == 200
    r2 = istemci.post(f"/api/taslaklar/{r.json()['taslak_id']}/onayla", json={"personel": "ayse"})
    assert r2.status_code == 409  # WhatsApp penceresi yok: şablon gerekir
    r3 = istemci.post(f"/api/leadler/{r.json()['lead_id']}/sablon", json={"personel": "ayse", "sablon": "form_karsilama"})
    assert r3.status_code == 200
    assert istemci.post(f"/api/leadler/{r.json()['lead_id']}/sablon",
                        json={"personel": "ayse", "sablon": "uydurma"}).status_code == 400


def test_panel_anahtari(istemci, monkeypatch):
    monkeypatch.setenv("PANEL_TOKEN", "gizli-test")
    assert istemci.get("/api/metrikler").status_code == 401
    assert istemci.get("/api/metrikler", headers={"X-Panel-Token": "gizli-test"}).status_code == 200


def test_panel_html_ve_takip_ucu(istemci):
    r = istemci.get("/")
    assert r.status_code == 200 and "Hasta iletişim paneli" in r.text
    assert istemci.get("/api/takip/bugun").json() == []
