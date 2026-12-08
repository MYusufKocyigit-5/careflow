"""FastAPI uygulaması: WhatsApp webhook, web formu, panel API'si, metrikler, n8n uçları.

Sunucu `app/sunucu.py` içinde kurulur (uvicorn app.sunucu:app); testler kendi
geçici veritabanlarıyla `uygulama_olustur(db_yolu)` çağırır.
"""
import json
import logging
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import BaseModel

from . import crm, hat
from .ayarlar import ISTANBUL, PROJE_KOKU, ayar, env_dosyasini_yukle
from .db import baglan
from .whatsapp import PencereKapali, imza_gecerli_mi, mesajlari_cikar

PANEL_HTML = PROJE_KOKU / "app" / "static" / "panel.html"


# ---------- İstek gövdeleri ----------

class FormGirdisi(BaseModel):
    ad: str
    telefon: str
    mesaj: str
    kvkk_onay: bool
    eposta: Optional[str] = None
    ilgi_alani: Optional[str] = None


class OnayGirdisi(BaseModel):
    personel: str
    metin: Optional[str] = None  # doluysa personel taslağı düzenlemiş demektir


class PersonelGirdisi(BaseModel):
    personel: str


class AsamaGirdisi(BaseModel):
    personel: str
    asama: str
    operasyon_tarihi: Optional[str] = None  # YYYY-MM-DD
    ilgi_alani: Optional[str] = None


class SablonGirdisi(BaseModel):
    personel: str
    sablon: str


def uygulama_olustur(db_yolu=None):
    env_dosyasini_yukle()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    db_yolu = db_yolu or ayar("DB_YOLU", str(PROJE_KOKU / "veri" / "clinic.db"))
    baglan(db_yolu).close()  # şemayı baştan kur

    app = FastAPI(
        title="CareFlow",
        description=(
            "Hasta iletişimi, personel onayı ve takip süreçleri için modüler bir prototip. "
            "Yalnız sentetik veri kullanan bağımsız bir teknik portföy projesidir. "
            "Herhangi bir sağlık kuruluşuyla bağlantısı yoktur."
        ),
    )

    def db():
        # Her istek kendi bağlantısını açar; SQLite bağlantısı iş parçacıkları arasında paylaşılmaz.
        con = baglan(db_yolu)
        try:
            yield con
        finally:
            con.close()

    def panel_yetkisi(request: Request, x_panel_token: Optional[str] = Header(default=None)):
        """/api uçları ham hasta verisi döndürür.
        PANEL_TOKEN tanımlıysa X-Panel-Token başlığı şart (n8n de bunu yollar).
        Tanımlı değilse yalnız aynı makineden (127.0.0.1 / ::1) gelen isteğe cevap verilir."""
        beklenen = ayar("PANEL_TOKEN")
        if beklenen:
            if x_panel_token != beklenen:
                raise HTTPException(401, "Panel anahtarı gerekli")
        elif request.client is None or request.client.host not in ("127.0.0.1", "::1"):
            raise HTTPException(401, "PANEL_TOKEN tanımlı değil: API yalnız yerel makineden kullanılabilir")

    # ---------- WhatsApp webhook ----------

    @app.get("/webhook/whatsapp", response_class=PlainTextResponse)
    def webhook_dogrula(mode: str = Query(alias="hub.mode"), token: str = Query(alias="hub.verify_token"),
                        challenge: str = Query(alias="hub.challenge")):
        """Meta, webhook'u kaydederken bu GET ile doğrulama ister."""
        beklenen = ayar("WHATSAPP_VERIFY_TOKEN")
        if mode == "subscribe" and beklenen and token == beklenen:
            return challenge
        raise HTTPException(403, "Doğrulama başarısız")

    @app.post("/webhook/whatsapp")
    async def webhook_al(request: Request, x_hub_signature_256: Optional[str] = Header(default=None)):
        ham = await request.body()  # imza ham gövde üzerinden hesaplanır, JSON'a çevirmeden önce
        if not imza_gecerli_mi(ham, x_hub_signature_256, ayar("WHATSAPP_APP_SECRET")):
            raise HTTPException(401, "İmza geçersiz")
        con = baglan(db_yolu)
        try:
            sonuclar = []
            for m in mesajlari_cikar(json.loads(ham)):
                an = datetime.fromtimestamp(m["zaman_unix"], ISTANBUL)
                sonuclar.append(hat.gelen_mesaji_isle(
                    con, "whatsapp", m["gonderen"], m["metin"], an=an, ad=m["ad"],
                    dis_mesaj_id=m["dis_mesaj_id"]))
        finally:
            con.close()
        # Meta 200 bekler; ayrıntı yalnız bizim test ve log'umuz için.
        return {"alindi": len(sonuclar), "durumlar": [s["durum"] for s in sonuclar]}

    # ---------- Web formu ----------

    @app.post("/api/form")
    def form(girdi: FormGirdisi, con=Depends(db)):
        if girdi.ilgi_alani and girdi.ilgi_alani not in crm.ILGI_ALANLARI:
            raise HTTPException(422, f"ilgi_alani şunlardan biri olmalı: {crm.ILGI_ALANLARI}")
        try:
            ozet = hat.form_lead_isle(con, girdi.ad, girdi.telefon, girdi.mesaj, girdi.kvkk_onay,
                                      girdi.eposta, girdi.ilgi_alani)
        except ValueError as hata:
            raise HTTPException(400, str(hata))
        # Kırmızı bayrakta form sayfası hastaya bu cümleyi göstermeli (acilse 112).
        return {"lead_id": ozet["lead_id"], "taslak_id": ozet["taslak_id"],
                "acil_yonlendirme": ozet["acil_yonlendirme"]}

    # ---------- Panel ----------

    @app.get("/", include_in_schema=False)
    def panel():
        return FileResponse(PANEL_HTML)

    @app.get("/saglik")
    def saglik():
        return {"durum": "ok"}

    api = APIRouter(prefix="/api", dependencies=[Depends(panel_yetkisi)])

    @api.get("/leadler")
    def leadler(con=Depends(db)):
        satirlar = con.execute(
            "SELECT l.id, l.ad, l.kanal, l.dil, l.asama, l.yukseltildi, l.riza_durumu, "
            "(SELECT COUNT(*) FROM taslaklar t WHERE t.lead_id = l.id AND t.durum = 'bekliyor') AS bekleyen "
            "FROM leadler l ORDER BY (l.yukseltildi = 1) DESC, l.id DESC").fetchall()
        return [dict(s) for s in satirlar]

    @api.get("/leadler/{lead_id}")
    def lead_detay(lead_id: int, con=Depends(db)):
        lead = crm.lead_getir(con, lead_id)
        if lead is None:
            raise HTTPException(404, "Lead bulunamadı")

        def liste(sorgu):
            return [dict(s) for s in con.execute(sorgu, (lead_id,)).fetchall()]

        taslaklar = liste("SELECT * FROM taslaklar WHERE lead_id = ? ORDER BY id")
        for t in taslaklar:
            t["kaynaklar"] = json.loads(t["kaynaklar"])
        return {
            "lead": dict(lead),
            "mesajlar": liste("SELECT * FROM mesajlar WHERE lead_id = ? ORDER BY zaman, id"),
            "taslaklar": taslaklar,
            "olaylar": liste("SELECT zaman, aktor, tur, ayrinti FROM olaylar WHERE lead_id = ? ORDER BY id"),
        }

    @api.post("/taslaklar/{taslak_id}/onayla")
    def onayla(taslak_id: int, girdi: OnayGirdisi, con=Depends(db)):
        try:
            return hat.taslak_onayla(con, taslak_id, girdi.personel, girdi.metin)
        except LookupError as hata:
            raise HTTPException(404, str(hata))
        except PencereKapali as hata:
            raise HTTPException(409, str(hata))
        except ValueError as hata:
            raise HTTPException(400, str(hata))

    @api.post("/taslaklar/{taslak_id}/reddet")
    def reddet(taslak_id: int, girdi: PersonelGirdisi, con=Depends(db)):
        try:
            hat.taslak_reddet(con, taslak_id, girdi.personel)
        except LookupError as hata:
            raise HTTPException(404, str(hata))
        return {"durum": "reddedildi"}

    @api.post("/leadler/{lead_id}/asama")
    def asama(lead_id: int, girdi: AsamaGirdisi, con=Depends(db)):
        try:
            hat.asama_guncelle(con, lead_id, girdi.asama, f"personel:{girdi.personel}",
                               operasyon_tarihi=girdi.operasyon_tarihi, ilgi_alani=girdi.ilgi_alani)
        except LookupError as hata:
            raise HTTPException(404, str(hata))
        except ValueError as hata:
            raise HTTPException(400, str(hata))
        return {"durum": "ok"}

    @api.post("/leadler/{lead_id}/sablon")
    def sablon(lead_id: int, girdi: SablonGirdisi, con=Depends(db)):
        aktor = "n8n" if girdi.personel == "n8n" else f"personel:{girdi.personel}"
        try:
            return {"gonderim": hat.sablon_gonder(con, lead_id, girdi.sablon, aktor)}
        except LookupError as hata:
            raise HTTPException(404, str(hata))
        except ValueError as hata:
            raise HTTPException(400, str(hata))

    @api.post("/leadler/{lead_id}/riza")
    def riza(lead_id: int, girdi: PersonelGirdisi, con=Depends(db)):
        if crm.lead_getir(con, lead_id) is None:
            raise HTTPException(404, "Lead bulunamadı")
        hat.riza_kaydet(con, lead_id, f"personel:{girdi.personel}")
        return {"durum": "acik_riza"}

    # ---------- İzleme ve n8n uçları ----------

    @api.get("/metrikler")
    def metrikler(con=Depends(db)):
        return crm.metrikler(con)

    @api.get("/sla/ihlaller")
    def sla_ihlaller(con=Depends(db)):
        ihlaller = crm.sla_ihlalleri(con)
        return {"sayi": len(ihlaller), "ihlaller": ihlaller}

    @api.get("/yukseltmeler/bekleyen")
    def yukseltmeler(con=Depends(db)):
        bekleyen = crm.bekleyen_yukseltmeler(con)
        return {"sayi": len(bekleyen), "yukseltmeler": bekleyen}

    @api.post("/leadler/{lead_id}/yukseltme-ele-alindi")
    def yukseltme_ele_alindi(lead_id: int, girdi: PersonelGirdisi, con=Depends(db)):
        try:
            hat.yukseltme_ele_alindi(con, lead_id, f"personel:{girdi.personel}")
        except LookupError as hata:
            raise HTTPException(404, str(hata))
        return {"durum": "ele_alindi"}

    @api.get("/takip/bugun")
    def takip(con=Depends(db)):
        return crm.takip_bugun(con)

    app.include_router(api)
    return app

