"""SQLite: tek dosya, kurulum yok. Kliniğe uyarlamada aynı tablolar Postgres'e taşınır.

Ham hasta metni YALNIZ burada (mesajlar.ham_metin) tutulur.
"""
import sqlite3
from pathlib import Path

SEMA = """
CREATE TABLE IF NOT EXISTS leadler (
    id INTEGER PRIMARY KEY,
    kanal TEXT NOT NULL,                 -- whatsapp | form
    dis_kimlik TEXT NOT NULL,            -- WhatsApp numarası ya da formdaki telefon (yalnız yerel)
    ad TEXT,
    eposta TEXT,
    dil TEXT,
    asama TEXT NOT NULL DEFAULT 'yeni',
    ilgi_alani TEXT,
    riza_durumu TEXT NOT NULL DEFAULT 'yok',   -- yok | aydinlatma_gonderildi | acik_riza
    riza_zamani TEXT,
    olusturma TEXT NOT NULL,             -- ilk temas zamanı (SLA bunun üzerinden)
    ilk_yanit_zamani TEXT,               -- personelin ilk onaylı yanıtı
    son_whatsapp_mesaji TEXT,            -- 24 saat penceresi bunun üzerinden
    yukseltildi INTEGER NOT NULL DEFAULT 0,   -- 0 yok | 1 bekliyor | 2 ele alındı
    operasyon_tarihi TEXT,
    UNIQUE (kanal, dis_kimlik)
);
CREATE TABLE IF NOT EXISTS mesajlar (
    id INTEGER PRIMARY KEY,
    lead_id INTEGER NOT NULL REFERENCES leadler(id),
    dis_mesaj_id TEXT UNIQUE,            -- WhatsApp mesaj kimliği: tekrar gelirse yok sayılır
    yon TEXT NOT NULL,                   -- gelen | giden
    ham_metin TEXT,
    maskeli_metin TEXT,
    maskelenen TEXT,                     -- bulunan türler, ör. "TC_NO,TELEFON"
    zaman TEXT NOT NULL,
    dil TEXT, niyet TEXT, aciliyet TEXT,
    kirmizi_bayrak INTEGER NOT NULL DEFAULT 0,
    saglayici TEXT
);
CREATE TABLE IF NOT EXISTS taslaklar (
    id INTEGER PRIMARY KEY,
    mesaj_id INTEGER NOT NULL REFERENCES mesajlar(id),
    lead_id INTEGER NOT NULL REFERENCES leadler(id),
    metin TEXT NOT NULL,
    kaynaklar TEXT NOT NULL,             -- JSON liste: ["fiyat-politikasi#1", ...]
    durum TEXT NOT NULL DEFAULT 'bekliyor',  -- bekliyor | onaylandi | duzenlendi | reddedildi | engellendi_24s
    teslim_durumu TEXT,                  -- onaydan sonra: dry-run | gonderildi | hata
    olusturma TEXT NOT NULL,
    karar_veren TEXT,
    karar_zamani TEXT
);
CREATE TABLE IF NOT EXISTS gonderimler (
    id INTEGER PRIMARY KEY,
    hedef TEXT NOT NULL,                 -- whatsapp | notion
    lead_id INTEGER,
    govde TEXT NOT NULL,                 -- gönderilen (ya da dry-run'da gönderilecek) JSON
    durum TEXT NOT NULL,                 -- dry-run | gonderildi | hata
    zaman TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS olaylar (     -- denetim izi: kim, ne, ne zaman
    id INTEGER PRIMARY KEY,
    zaman TEXT NOT NULL,
    aktor TEXT NOT NULL,                 -- sistem | personel:<ad> | n8n
    lead_id INTEGER,
    tur TEXT NOT NULL,
    ayrinti TEXT
);
"""


def baglan(yol):
    Path(yol).parent.mkdir(parents=True, exist_ok=True)
    # FastAPI bağımlılığı bağlantıyı bir iş parçacığında açıp uç fonksiyonu başka birinde
    # çalıştırabiliyor. Her istek kendi bağlantısını kullandığı için eşzamanlı paylaşım yok.
    con = sqlite3.connect(yol, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.executescript(SEMA)
    return con
