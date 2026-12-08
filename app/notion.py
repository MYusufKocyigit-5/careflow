"""Notion bağdaştırıcısı: lead'i bir Notion veritabanına sayfa olarak yazar (pages.create).

Notion'a GİDEN: ad baş harfleri, aşama, kanal, lead no.
GİTMEYEN: telefon, mesaj metni, ilgi alanı (hangi işlem: sağlık verisi sayılabilir), niyet,
aciliyet, kırmızı bayrak, rıza ayrıntısı.
Neden: Notion yurt dışında barındırılan bir üçüncü taraf; sağlık verisi orada
olursa yurt dışına aktarım ve erişim yetkisi sorunu doğar. Ekip panosu için bu alanlar yeter.
"""
import json

import httpx

from .ayarlar import ayar
from .crm import olay_kaydet, simdi, zaman_yaz
from .kvkk import bas_harfler

NOTION_URL = "https://api.notion.com/v1/pages"
NOTION_SURUM = "2022-06-28"  # veritabanı ebeveyni (database_id) ile çalışan sürüm


def sayfa_govdesi(lead, veritabani_id):
    return {
        "parent": {"database_id": veritabani_id},
        "properties": {
            "Ad": {"title": [{"text": {"content": bas_harfler(lead["ad"])}}]},
            "Aşama": {"select": {"name": lead["asama"]}},
            "Kanal": {"select": {"name": lead["kanal"]}},
            "Lead No": {"number": lead["id"]},
        },
    }


def lead_yaz(con, lead, aktor="sistem", an=None, http_client=None):
    """Token yoksa dry-run: istek atılmaz, gövde kaydedilir. (durum, govde) döner."""
    an = an or simdi()
    token = ayar("NOTION_TOKEN")
    veritabani_id = ayar("NOTION_DATABASE_ID")
    govde = sayfa_govdesi(lead, veritabani_id or "DRY-RUN")
    durum = "dry-run"
    if token and veritabani_id:
        istemci = http_client or httpx.Client(timeout=10)
        try:
            yanit = istemci.post(NOTION_URL, json=govde, headers={
                "Authorization": f"Bearer {token}",
                "Notion-Version": NOTION_SURUM,
            })
            yanit.raise_for_status()
            durum = "gonderildi"
        except httpx.HTTPError as hata:
            durum = "hata"
            olay_kaydet(con, aktor, "hata", lead["id"], {"yer": "notion", "tur": type(hata).__name__}, an)
        finally:
            if http_client is None:
                istemci.close()
    con.execute("INSERT INTO gonderimler (hedef, lead_id, govde, durum, zaman) VALUES ('notion', ?, ?, ?, ?)",
                (lead["id"], json.dumps(govde, ensure_ascii=False), durum, zaman_yaz(an)))
    olay_kaydet(con, aktor, "notion_yazim", lead["id"], {"durum": durum}, an)
    return durum, govde
