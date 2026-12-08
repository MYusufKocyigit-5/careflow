"""WhatsApp Cloud API: webhook imza doğrulama, gelen mesajı okuma, gönderim bağdaştırıcısı.

Gönderim: WHATSAPP_TOKEN ve WHATSAPP_PHONE_NUMBER_ID yoksa DRY-RUN. Dry-run'da
istek atılmaz; gönderilecek JSON `gonderimler` tablosuna yazılır.
"""
import hashlib
import hmac
import json
import re
from datetime import timedelta

import httpx

from .ayarlar import ayar
from .crm import olay_kaydet, simdi, zaman_oku, zaman_yaz
from .metinler import SABLONLAR

PENCERE = timedelta(hours=24)
HEX64 = re.compile(r"[0-9a-fA-F]{64}")


class PencereKapali(Exception):
    """Son gelen mesaj 24 saatten eski: serbest metin gönderilemez, yalnız onaylı şablon."""


# ---------- Gelen ----------

def imza_gecerli_mi(ham_govde: bytes, imza_basligi: str, uygulama_sirri: str) -> bool:
    """Meta, gövdenin HMAC-SHA256 özetini 'sha256=<hex>' olarak X-Hub-Signature-256'da yollar."""
    if not uygulama_sirri or not imza_basligi or not imza_basligi.startswith("sha256="):
        return False  # sır tanımlı değilse kapıyı kapalı tut
    gelen = imza_basligi.removeprefix("sha256=")
    if not HEX64.fullmatch(gelen):
        return False  # bozuk biçim (ASCII dışı karakter compare_digest'te TypeError verirdi)
    beklenen = hmac.new(uygulama_sirri.encode(), ham_govde, hashlib.sha256).hexdigest()
    # compare_digest: karşılaştırma süresinden bilgi sızmasın
    return hmac.compare_digest(beklenen, gelen.lower())


def mesajlari_cikar(govde: dict):
    """Webhook gövdesinden metin mesajlarını düz bir listeye çevirir.
    Durum bildirimleri (okundu, iletildi) atlanır. Görsel gelirse metin yerine
    '[image] <açıklama>' yazılır; dosyanın kendisi bu demoda indirilmez."""
    sonuc = []
    for giris in govde.get("entry", []):
        for degisim in giris.get("changes", []):
            deger = degisim.get("value", {})
            adlar = {k.get("wa_id"): k.get("profile", {}).get("name") for k in deger.get("contacts", [])}
            for m in deger.get("messages", []):
                if m.get("type") == "text":
                    metin = m["text"]["body"]
                else:
                    aciklama = m.get(m.get("type"), {}).get("caption", "")
                    metin = f"[{m.get('type')}] {aciklama}".strip()
                sonuc.append({
                    "dis_mesaj_id": m["id"],
                    "gonderen": m["from"],
                    "ad": adlar.get(m["from"]),
                    "zaman_unix": int(m["timestamp"]),
                    "metin": metin,
                })
    return sonuc


# ---------- 24 saat penceresi ----------

def pencere_acik_mi(lead, an):
    """Gönderim anında 0 <= geçen süre < 24 saat. Tam 24 saat kapalıdır; gelecekteki
    (saati bozuk) bir zaman damgası da pencereyi açmaz."""
    son = zaman_oku(lead["son_whatsapp_mesaji"])
    return son is not None and timedelta(0) <= an - son < PENCERE


# ---------- Giden ----------

def _gonder(con, lead, govde, aktor, an, http_client=None):
    token = ayar("WHATSAPP_TOKEN")
    numara_id = ayar("WHATSAPP_PHONE_NUMBER_ID")
    durum = "dry-run"
    if token and numara_id:
        surum = ayar("WHATSAPP_API_SURUM", "v21.0")  # güncel sürümü Meta belgelerinden kontrol edin
        istemci = http_client or httpx.Client(timeout=10)
        try:
            yanit = istemci.post(
                f"https://graph.facebook.com/{surum}/{numara_id}/messages",
                headers={"Authorization": f"Bearer {token}"},
                json=govde,
            )
            yanit.raise_for_status()
            durum = "gonderildi"
        except httpx.HTTPError as hata:
            durum = "hata"
            olay_kaydet(con, aktor, "hata", lead["id"], {"yer": "whatsapp", "tur": type(hata).__name__}, an)
        finally:
            if http_client is None:
                istemci.close()
    con.execute("INSERT INTO gonderimler (hedef, lead_id, govde, durum, zaman) VALUES ('whatsapp', ?, ?, ?, ?)",
                (lead["id"], json.dumps(govde, ensure_ascii=False), durum, zaman_yaz(an)))
    olay_kaydet(con, aktor, "whatsapp_gonderim", lead["id"],
                {"tur": govde["type"], "durum": durum}, an)
    return durum


def metin_gonder(con, lead, metin, aktor, an=None, http_client=None):
    """Serbest metin yalnız 24 saat penceresi açıkken gönderilebilir."""
    an = an or simdi()
    if not pencere_acik_mi(lead, an):
        raise PencereKapali("Son hasta mesajı 24 saatten eski; yalnız onaylı şablon gönderilebilir.")
    govde = {"messaging_product": "whatsapp", "to": lead["dis_kimlik"],
             "type": "text", "text": {"body": metin}}
    return _gonder(con, lead, govde, aktor, an, http_client)


def sablon_gonder(con, lead, sablon, aktor, an=None, http_client=None):
    """Onaylı şablon pencere kapalıyken de gönderilebilir (Meta kuralı)."""
    if sablon not in SABLONLAR:
        raise ValueError(f"Bilinmeyen şablon: {sablon}")
    an = an or simdi()
    govde = {"messaging_product": "whatsapp", "to": lead["dis_kimlik"], "type": "template",
             "template": {"name": sablon, "language": {"code": lead["dil"] or "en"}}}
    return _gonder(con, lead, govde, aktor, an, http_client)
