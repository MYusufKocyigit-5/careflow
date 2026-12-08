"""CRM: lead aşamaları, denetim izi (olay günlüğü), SLA, takip listesi ve metrikler."""
import json
import logging
import statistics
from datetime import datetime, timedelta

from .ayarlar import ISTANBUL, ayar

ASAMALAR = ("yeni", "yanitlandi", "konsultasyon", "teklif", "operasyon", "takip", "kapandi", "kayip")
KAPALI_ASAMALAR = ("kapandi", "kayip")
ILGI_ALANLARI = ("yüz", "burun", "meme", "vücut", "diğer")
TAKIP_GUNLERI = (1, 7, 30)

log = logging.getLogger("careflow")


def simdi():
    return datetime.now(ISTANBUL)


def zaman_yaz(an):
    return an.astimezone(ISTANBUL).isoformat(timespec="seconds")


def zaman_oku(metin):
    return datetime.fromisoformat(metin) if metin else None


# ---------- Denetim izi + yapılandırılmış log ----------

def olay_kaydet(con, aktor, tur, lead_id=None, ayrinti=None, an=None):
    """Her önemli adım hem veritabanına (denetim izi) hem JSON log satırına yazılır.
    Ayrıntıya ASLA ham hasta metni konmaz; yalnız kimlik, tür, etiket."""
    an = an or simdi()
    ayrinti_json = json.dumps(ayrinti or {}, ensure_ascii=False)
    con.execute(
        "INSERT INTO olaylar (zaman, aktor, lead_id, tur, ayrinti) VALUES (?, ?, ?, ?, ?)",
        (zaman_yaz(an), aktor, lead_id, tur, ayrinti_json),
    )
    log.info(json.dumps({"olay": tur, "aktor": aktor, "lead_id": lead_id, **(ayrinti or {})},
                        ensure_ascii=False))


# ---------- Lead ----------

def lead_getir(con, lead_id):
    return con.execute("SELECT * FROM leadler WHERE id = ?", (lead_id,)).fetchone()


def lead_bul_veya_olustur(con, kanal, dis_kimlik, ad, an):
    """(lead, yeni_mi) döner. Aynı kanal + numara her zaman aynı lead'e gider."""
    lead = con.execute("SELECT * FROM leadler WHERE kanal = ? AND dis_kimlik = ?",
                       (kanal, dis_kimlik)).fetchone()
    if lead:
        return lead, False
    imlec = con.execute(
        "INSERT INTO leadler (kanal, dis_kimlik, ad, olusturma) VALUES (?, ?, ?, ?)",
        (kanal, dis_kimlik, ad, zaman_yaz(an)),
    )
    olay_kaydet(con, "sistem", "lead_olustu", imlec.lastrowid, {"kanal": kanal}, an)
    return lead_getir(con, imlec.lastrowid), True


def asama_degistir(con, lead_id, yeni_asama, aktor, an=None, operasyon_tarihi=None, ilgi_alani=None):
    if yeni_asama not in ASAMALAR:
        raise ValueError(f"Geçersiz aşama: {yeni_asama}")
    if ilgi_alani is not None and ilgi_alani not in ILGI_ALANLARI:
        raise ValueError(f"Geçersiz ilgi alanı: {ilgi_alani}")
    eski = lead_getir(con, lead_id)
    if eski is None:
        raise LookupError("Lead bulunamadı")
    con.execute("UPDATE leadler SET asama = ? WHERE id = ?", (yeni_asama, lead_id))
    if operasyon_tarihi:
        con.execute("UPDATE leadler SET operasyon_tarihi = ? WHERE id = ?", (operasyon_tarihi, lead_id))
    if ilgi_alani:
        con.execute("UPDATE leadler SET ilgi_alani = ? WHERE id = ?", (ilgi_alani, lead_id))
    olay_kaydet(con, aktor, "asama_degisti", lead_id, {"eski": eski["asama"], "yeni": yeni_asama}, an)


# ---------- SLA: ilk yanıt süresi (mesai içi) ----------

def _sla_ayarlari():
    return int(ayar("MESAI_BASLA", "9")), int(ayar("MESAI_BITIS", "18")), int(ayar("SLA_DAKIKA", "15"))


def sla_son_tarih(gelis):
    """Mesai Pzt-Cmt. Mesai içinde gelen mesajın süresi hemen, dışında gelenin
    bir sonraki mesai başında işlemeye başlar. (Basitleştirme: mesai bitişi
    süreyi durdurmaz; 17:55'te gelen mesajın son tarihi 18:10'dur.)"""
    basla, bitis, dakika = _sla_ayarlari()
    an = gelis.astimezone(ISTANBUL)
    while True:
        is_gunu = an.weekday() < 6  # 6 = pazar
        if is_gunu and basla <= an.hour < bitis:
            break
        if is_gunu and an.hour < basla:
            an = an.replace(hour=basla, minute=0, second=0, microsecond=0)
            break
        an = (an + timedelta(days=1)).replace(hour=basla, minute=0, second=0, microsecond=0)
    return an + timedelta(minutes=dakika)


def sla_ihlalleri(con, an=None):
    """İlk yanıtı verilmemiş ve süresi geçmiş açık lead'ler (n8n bekçisi bunu okur)."""
    an = an or simdi()
    satirlar = con.execute(
        "SELECT id, kanal, dil, asama, olusturma, yukseltildi FROM leadler "
        "WHERE ilk_yanit_zamani IS NULL AND asama NOT IN ('kapandi', 'kayip')"
    ).fetchall()
    ihlaller = []
    for s in satirlar:
        son = sla_son_tarih(zaman_oku(s["olusturma"]))
        if son < an:
            ihlaller.append({
                "lead_id": s["id"], "kanal": s["kanal"], "dil": s["dil"],
                "yukseltildi": bool(s["yukseltildi"]),
                "son_tarih": zaman_yaz(son),
                "gecikme_dk": int((an - son).total_seconds() // 60),
            })
    return ihlaller


# ---------- Doktora yükseltilen, henüz ele alınmamış hastalar ----------

def bekleyen_yukseltmeler(con, an=None):
    """n8n bunu okuyup ekibe bildirim atar. Belirti/metin içermez; yalnız lead no ve bekleme süresi."""
    an = an or simdi()
    sonuc = []
    for s in con.execute("SELECT l.id, l.dil, MAX(m.zaman) AS zaman FROM leadler l "
                         "JOIN mesajlar m ON m.lead_id = l.id AND m.kirmizi_bayrak = 1 "
                         "WHERE l.yukseltildi = 1 GROUP BY l.id ORDER BY zaman").fetchall():
        bekleme = int((an - zaman_oku(s["zaman"])).total_seconds() // 60)
        sonuc.append({"lead_id": s["id"], "dil": s["dil"], "zaman": s["zaman"], "bekleme_dk": bekleme})
    return sonuc


# ---------- Ameliyat sonrası takip ----------

def takip_bugun(con, an=None):
    """Operasyonun 1., 7. ve 30. günündeki lead'ler. Bugün zaten gönderildiyse
    tekrar listelenmez; n8n iş akışı iki kez çalışsa da hasta iki mesaj almaz."""
    an = an or simdi()
    bugun = an.astimezone(ISTANBUL).date()
    sonuc = []
    for s in con.execute("SELECT id, dil, operasyon_tarihi FROM leadler "
                         "WHERE operasyon_tarihi IS NOT NULL").fetchall():
        gun = (bugun - datetime.fromisoformat(s["operasyon_tarihi"]).date()).days
        if gun not in TAKIP_GUNLERI:
            continue
        sablon = f"takip_{gun}_gun"
        zaten = con.execute(
            # Hatalı gönderim sayılmaz: ertesi çalıştırmada yeniden denenir.
            # Dry-run sayılır: demo ortamında "gönderildi" yerine geçer (token verilince dry-run olmaz).
            "SELECT 1 FROM gonderimler WHERE hedef = 'whatsapp' AND lead_id = ? AND durum != 'hata' "
            "AND govde LIKE ? AND substr(zaman, 1, 10) = ?",
            (s["id"], f'%"{sablon}"%', bugun.isoformat()),
        ).fetchone()
        if not zaten:
            sonuc.append({"lead_id": s["id"], "gun": gun, "sablon": sablon, "dil": s["dil"] or "en"})
    return sonuc


# ---------- Metrikler ----------

def metrikler(con):
    dagilim = {a: 0 for a in ASAMALAR}
    for s in con.execute("SELECT asama, COUNT(*) AS n FROM leadler GROUP BY asama"):
        dagilim[s["asama"]] = s["n"]
    sureler = []
    for s in con.execute("SELECT olusturma, ilk_yanit_zamani FROM leadler "
                         "WHERE ilk_yanit_zamani IS NOT NULL"):
        fark = zaman_oku(s["ilk_yanit_zamani"]) - zaman_oku(s["olusturma"])
        sureler.append(fark.total_seconds() / 60)

    def say(sorgu, *parametre):
        return con.execute(sorgu, parametre).fetchone()[0]

    return {
        "acik_lead": sum(n for a, n in dagilim.items() if a not in KAPALI_ASAMALAR),
        "asama_dagilimi": dagilim,
        "medyan_ilk_yanit_dk": round(statistics.median(sureler), 1) if sureler else None,
        "doktora_yukseltme": say("SELECT COUNT(*) FROM olaylar WHERE tur = 'doktora_yukseltildi'"),
        "onay_bekleyen_taslak": say("SELECT COUNT(*) FROM taslaklar WHERE durum = 'bekliyor'"),
        "otomasyon_hatasi": say("SELECT COUNT(*) FROM olaylar WHERE tur = 'hata'"),
        "saglayici_dususu": say("SELECT COUNT(*) FROM olaylar WHERE tur = 'saglayici_dususu'"),
        "dry_run_gonderim": say("SELECT COUNT(*) FROM gonderimler WHERE durum = 'dry-run'"),
    }
