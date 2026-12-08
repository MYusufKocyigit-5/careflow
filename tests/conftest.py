from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app.ayarlar import ISTANBUL
from app.db import baglan
from app.main import uygulama_olustur

TEST_SIRRI = "test-uygulama-sirri"


@pytest.fixture(autouse=True)
def temiz_ortam(monkeypatch):
    """Geliştiricinin .env'i ya da ortamı testlere sızmasın: dış servis anahtarları BOŞ.
    Boş string bilerek: .env okuyucu mevcut değişkeni ezmez, böylece gerçek istek atılamaz."""
    for ad in ("WHATSAPP_TOKEN", "WHATSAPP_PHONE_NUMBER_ID", "NOTION_TOKEN", "NOTION_DATABASE_ID",
               "ANTHROPIC_API_KEY", "PANEL_TOKEN", "SAGLAYICI"):
        monkeypatch.setenv(ad, "")
    monkeypatch.setenv("WHATSAPP_APP_SECRET", TEST_SIRRI)
    monkeypatch.setenv("WHATSAPP_VERIFY_TOKEN", "dogrulama-test")


@pytest.fixture
def con(tmp_path):
    baglanti = baglan(tmp_path / "test.db")
    yield baglanti
    baglanti.close()


@pytest.fixture
def istemci(tmp_path):
    # Panel API'si anahtarsızken yalnız yerel isteğe açık; testler yerel istemci gibi davranır.
    return TestClient(uygulama_olustur(str(tmp_path / "api.db")), client=("127.0.0.1", 50000))


def saat(gun, saat_, dakika=0):
    """Aralık 2026'da İstanbul saatiyle bir an. 8 Aralık 2026 salı."""
    return datetime(2026, 12, gun, saat_, dakika, tzinfo=ISTANBUL)
