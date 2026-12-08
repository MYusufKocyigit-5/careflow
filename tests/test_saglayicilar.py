"""Sağlayıcılar: anahtar yoksa düşüş, Claude (sahte istemci), Ollama (httpx mock), rıza kapısı.
Hiçbir test dış servise gerçek istek atmaz."""
import json
from types import SimpleNamespace

import httpx

from app import hat
from app.saglayicilar import ClaudeSaglayici, KuralSaglayici, OllamaSaglayici, saglayici_sec
from tests.conftest import saat


class SahteClaude:
    """anthropic.Anthropic yerine geçer; client.beta.messages.create çağrılarını kaydeder."""

    def __init__(self, yanitlar):
        self.yanitlar = list(yanitlar)
        self.cagrilar = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        self.cagrilar.append(kw)
        sonraki = self.yanitlar.pop(0)
        if isinstance(sonraki, Exception):
            raise sonraki
        return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text=sonraki)])


def test_anahtar_yoksa_kurala_duser(monkeypatch):
    monkeypatch.setenv("SAGLAYICI", "claude")
    saglayici, neden = saglayici_sec()
    assert saglayici.ad == "kural" and neden == "anahtar_yok"


def test_varsayilan_kural():
    assert saglayici_sec()[0].ad == "kural"


def test_claude_json_siniflama_ve_istek_bicimi():
    istemci = SahteClaude([json.dumps({"dil": "ar", "niyet": "fiyat", "aciliyet": "normal"})])
    sonuc = ClaudeSaglayici(client=istemci).sinifla("كم السعر؟")
    assert sonuc == {"dil": "ar", "niyet": "fiyat", "aciliyet": "normal"}
    istek = istemci.cagrilar[0]
    assert istek["model"] == "claude-opus-5-5"
    assert istek["output_config"]["format"]["type"] == "json_schema"
    assert "<hasta_mesaji>" in istek["messages"][0]["content"]


def test_claude_hata_verirse_kurala_duser_ve_kaydedilir(con):
    istemci = SahteClaude([RuntimeError("ağ yok"), RuntimeError("ağ yok")])
    hat.riza_kaydet(con, _lead(con), "test")
    ozet = hat.gelen_mesaji_isle(con, "whatsapp", "905550000009", "Fiyat ne kadar?", an=saat(8, 10),
                                 saglayici=ClaudeSaglayici(client=istemci))
    assert ozet["saglayici"] == "kural" and ozet["niyet"] == "fiyat"
    assert con.execute("SELECT COUNT(*) FROM olaylar WHERE tur = 'saglayici_dususu'").fetchone()[0] == 2


def test_claude_beklenmeyen_deger_dondururse_kabul_edilmez(con):
    istemci = SahteClaude([json.dumps({"dil": "de", "niyet": "fiyat", "aciliyet": "normal"}), "taslak"])
    hat.riza_kaydet(con, _lead(con), "test")
    ozet = hat.gelen_mesaji_isle(con, "whatsapp", "905550000009", "Fiyat ne kadar?", an=saat(8, 10),
                                 saglayici=ClaudeSaglayici(client=istemci))
    assert ozet["saglayici"] == "kural" and ozet["dil"] == "tr"


def test_acik_riza_yoksa_claude_kullanilmaz(con):
    istemci = SahteClaude([])
    ozet = hat.gelen_mesaji_isle(con, "whatsapp", "905550000010", "Fiyat ne kadar?", an=saat(8, 10),
                                 saglayici=ClaudeSaglayici(client=istemci))
    assert istemci.cagrilar == []  # bulut modeline hiç istek gitmedi
    assert ozet["saglayici"] == "kural"


def test_acik_riza_varsa_claude_maskeli_metinle_cagrilir(con):
    istemci = SahteClaude([json.dumps({"dil": "tr", "niyet": "randevu", "aciliyet": "normal"}),
                           "Merhaba, randevu için uygun gününüzü yazar mısınız?"])
    ozet = hat.form_lead_isle(con, "Ayşe Örnek", "05320000000", "Randevu, TC 10000000146", kvkk_onay=True,
                              an=saat(8, 10))
    assert ozet["saglayici"] == "kural"  # form_lead_isle kendi sağlayıcısını seçer (varsayılan kural)
    ozet = hat.gelen_mesaji_isle(con, "form", "05320000000", "Randevu, TC 10000000146", an=saat(8, 11),
                                 saglayici=ClaudeSaglayici(client=istemci))
    assert ozet["saglayici"] == "claude"
    gonderilen = json.dumps([c["messages"] for c in istemci.cagrilar], ensure_ascii=False)
    assert "10000000146" not in gonderilen and "[TC_NO]" in gonderilen


def test_ollama_httpx_mock():
    def isleyici(istek):
        govde = json.loads(istek.content)
        assert istek.url.path == "/api/chat" and govde["stream"] is False
        icerik = json.dumps({"dil": "ru", "niyet": "randevu", "aciliyet": "normal"}) if "format" in govde else "Здравствуйте!"
        return httpx.Response(200, json={"message": {"content": icerik}})

    ollama = OllamaSaglayici(http_client=httpx.Client(transport=httpx.MockTransport(isleyici)))
    assert ollama.sinifla("Можно записаться?")["niyet"] == "randevu"
    assert ollama.taslak_yaz("Можно записаться?", "ru", "randevu", []) == "Здравствуйте!"


def test_kural_taslagi_hastanin_dilinde():
    k = KuralSaglayici()
    assert "112" in k.taslak_yaz("", "fr", "ameliyat_sonrasi_sikayet", [])
    assert k.taslak_yaz("", "ru", "fiyat", []).startswith("Здравствуйте")


def _lead(con):
    """Açık rızalı bir WhatsApp lead'i hazırlar."""
    from app import crm
    lead, _ = crm.lead_bul_veya_olustur(con, "whatsapp", "905550000009", "Örnek", saat(8, 9))
    return lead["id"]
