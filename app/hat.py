"""Hat: bir hasta mesajının baştan sona yolculuğu ve personel onay adımı.

    gelen mesaj -> tekrar kontrolü -> KVKK maskeleme -> kırmızı bayrak
      -> sınıflama (sağlayıcı) -> bilgi bankası (BM25) -> taslak -> onay kuyruğu
"""
import json
import re

from . import crm, notion, whatsapp
from .ayarlar import ayar
from .crm import olay_kaydet, simdi, zaman_yaz
from .kurallar import kirmizi_bayrak_var_mi
from .kvkk import maskele
from .metinler import GUVENLI_MESAJ, ILK_MESAJ
from .rag import ilgili_parcalar
from .saglayicilar import KuralSaglayici, saglayici_sec

# Taslakta para tutarı varsa (ör. "2500 EUR", "€900") taslak reddedilir: kesin fiyat verilmez.
FIYAT_KALIBI = re.compile(
    r"\d[\d.,\s]*\s?(€|\$|£|₺|\btl\b|\blira|\beur\b|\beuro|\bavro|\busd\b|\bdolar|\bdollar|евро|доллар|лир|руб"
    r"|يورو|دولار|ليرة)|(€|\$|£|₺)\s?\d",
    re.IGNORECASE,
)


def taslak_guvenli_mi(metin):
    return FIYAT_KALIBI.search(metin) is None


def _saglayiciyla(con, saglayici, lead_id, an, islem):
    """islem(saglayici) çalıştırır; hata olursa `kural` ile tekrarlar ve düşüşü kaydeder."""
    try:
        return islem(saglayici), saglayici.ad
    except Exception as hata:  # bilerek geniş: sağlayıcı ne yaparsa yapsın hasta mesajı kaybolmasın
        olay_kaydet(con, "sistem", "saglayici_dususu", lead_id,
                    {"saglayici": saglayici.ad, "neden": type(hata).__name__}, an)
        return islem(KuralSaglayici()), "kural"


def gelen_mesaji_isle(con, kanal, dis_kimlik, metin, an=None, ad=None, dis_mesaj_id=None,
                      saglayici=None, acik_riza=False, http_client=None):
    """Bir hasta mesajını işler ve ne olduğunu özetleyen bir sözlük döner."""
    an = an or simdi()

    # 1) Tekrar kontrolü: Meta aynı webhook'u birden fazla yollayabilir.
    if dis_mesaj_id and con.execute("SELECT 1 FROM mesajlar WHERE dis_mesaj_id = ?",
                                    (dis_mesaj_id,)).fetchone():
        olay_kaydet(con, "sistem", "tekrar_mesaj_atlandi", None, {"dis_mesaj_id": dis_mesaj_id}, an)
        return {"durum": "tekrar"}

    lead, yeni_lead = crm.lead_bul_veya_olustur(con, kanal, dis_kimlik, ad, an)
    if acik_riza and lead["riza_durumu"] != "acik_riza":
        riza_kaydet(con, lead["id"], "sistem", an, kaynak=kanal)
        lead = crm.lead_getir(con, lead["id"])

    # 2) KVKK kapısı: bundan sonra dışarı giden her şey maskeli metinden üretilir.
    maskeli, maskelenen = maskele(metin)

    # 3) Kırmızı bayrak: kural tabanlı ve modelden ÖNCE. Bayrakta hiçbir sağlayıcı çağrılmaz;
    #    dil de yerel kuraldan bulunur. Böylece acil yanıt modelin hızına/hatasına bağlı kalmaz.
    bayrak, _ = kirmizi_bayrak_var_mi(maskeli)
    if bayrak:
        sinif, kullanilan = KuralSaglayici().sinifla(maskeli), "kural"
        sinif["aciliyet"] = "acil"
    else:
        # 4) Sağlayıcı seçimi + KVKK: bulut modeline yalnız açık rızası olan hastanın metni gider.
        dusus = None
        if saglayici is None:
            saglayici, dusus = saglayici_sec()
        if saglayici.ad == "claude" and lead["riza_durumu"] != "acik_riza":
            saglayici, dusus = KuralSaglayici(), "acik_riza_yok"
        if dusus:
            olay_kaydet(con, "sistem", "saglayici_dususu", lead["id"], {"neden": dusus}, an)
        sinif, kullanilan = _saglayiciyla(con, saglayici, lead["id"], an, lambda s: s.sinifla(maskeli))

    imlec = con.execute(
        "INSERT INTO mesajlar (lead_id, dis_mesaj_id, yon, ham_metin, maskeli_metin, maskelenen, zaman, "
        "dil, niyet, aciliyet, kirmizi_bayrak, saglayici) VALUES (?, ?, 'gelen', ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (lead["id"], dis_mesaj_id, metin, maskeli, ",".join(maskelenen), zaman_yaz(an),
         sinif["dil"], sinif["niyet"], sinif["aciliyet"], int(bayrak), kullanilan),
    )
    mesaj_id = imlec.lastrowid
    con.execute("UPDATE leadler SET dil = ? WHERE id = ?", (sinif["dil"], lead["id"]))
    if kanal == "whatsapp":
        # Yalnız ileri taşı: geç gelen eski bir webhook pencereyi geriye çekmesin.
        # (Zamanlar hep aynı +03:00 biçiminde yazıldığı için metin karşılaştırması sırayı korur.)
        con.execute("UPDATE leadler SET son_whatsapp_mesaji = ? WHERE id = ? "
                    "AND (son_whatsapp_mesaji IS NULL OR son_whatsapp_mesaji < ?)",
                    (zaman_yaz(an), lead["id"], zaman_yaz(an)))
    # Log'a mesaj metni, niyet ya da belirti yazılmaz (sağlık verisi); yalnız teknik bilgi.
    olay_kaydet(con, "sistem", "mesaj_alindi", lead["id"],
                {"mesaj_id": mesaj_id, "saglayici": kullanilan, "maskelenen": maskelenen}, an)
    lead = crm.lead_getir(con, lead["id"])

    ozet = {"durum": "islendi", "lead_id": lead["id"], "mesaj_id": mesaj_id, **sinif,
            "kirmizi_bayrak": bayrak, "maskelenen": maskelenen, "saglayici": kullanilan,
            "taslak_id": None, "kaynaklar": [], "otomatik": None, "acil_yonlendirme": None}

    # 5) Kırmızı bayrak: taslak YOK. Lead "bekleyen yükseltmeler" listesine girer
    #    (panel + GET /api/yukseltmeler/bekleyen, n8n bunu okuyup bildirim atar) ve hastaya
    #    tek cümlelik acil yönlendirme gider. Ayrı bir doktor bildirim kanalı bu demoda yok.
    if bayrak:
        con.execute("UPDATE leadler SET yukseltildi = 1 WHERE id = ?", (lead["id"],))
        olay_kaydet(con, "sistem", "doktora_yukseltildi", lead["id"], {"mesaj_id": mesaj_id}, an)
        olay_kaydet(con, "sistem", "doktora_bildirim", lead["id"], {"kanal": "bekleyen_listesi"}, an)
        ozet["acil_yonlendirme"] = GUVENLI_MESAJ[sinif["dil"]]
        if kanal == "whatsapp":
            whatsapp.metin_gonder(con, lead, GUVENLI_MESAJ[sinif["dil"]], "sistem", an, http_client)
            ozet["otomatik"] = "guvenli_mesaj"
        con.commit()
        return ozet

    # Yeni WhatsApp hastası: alındı bilgisi + aydınlatma metni bağlantısı (tıbbi içerik yok).
    if kanal == "whatsapp" and yeni_lead:
        link = ayar("AYDINLATMA_URL", "https://careflow.example/aydinlatma")
        teslim = whatsapp.metin_gonder(con, lead, ILK_MESAJ[sinif["dil"]].format(link=link), "sistem", an,
                                       http_client)
        if lead["riza_durumu"] == "yok" and teslim != "hata":
            con.execute("UPDATE leadler SET riza_durumu = 'aydinlatma_gonderildi', riza_zamani = ? WHERE id = ?",
                        (zaman_yaz(an), lead["id"]))
        ozet["otomatik"] = "aydinlatma"

    # 6) Bilgi bankası + taslak -> onay kuyruğu.
    parcalar = ilgili_parcalar(maskeli, sinif["niyet"])
    taslak, _ = _saglayiciyla(con, saglayici, lead["id"], an,
                              lambda s: s.taslak_yaz(maskeli, sinif["dil"], sinif["niyet"], parcalar))
    if not taslak_guvenli_mi(taslak):
        olay_kaydet(con, "sistem", "taslak_guvenlik_reddi", lead["id"], {"neden": "fiyat_rakami"}, an)
        taslak = KuralSaglayici().taslak_yaz(maskeli, sinif["dil"], sinif["niyet"], parcalar)
    kaynaklar = [p["id"] for p in parcalar]
    imlec = con.execute(
        "INSERT INTO taslaklar (mesaj_id, lead_id, metin, kaynaklar, olusturma) VALUES (?, ?, ?, ?, ?)",
        (mesaj_id, lead["id"], taslak, json.dumps(kaynaklar), zaman_yaz(an)),
    )
    olay_kaydet(con, "sistem", "taslak_olustu", lead["id"], {"taslak_id": imlec.lastrowid}, an)
    con.commit()
    ozet.update(taslak_id=imlec.lastrowid, kaynaklar=kaynaklar)
    return ozet


def form_lead_isle(con, ad, telefon, mesaj, kvkk_onay, eposta=None, ilgi_alani=None, an=None):
    """Web formu. Onay kutusu işaretli değilse hiçbir şey kaydedilmez."""
    if not kvkk_onay:
        raise ValueError("KVKK açık rıza onayı olmadan form kaydedilmez.")
    an = an or simdi()
    numara = re.sub(r"\D", "", telefon)
    ozet = gelen_mesaji_isle(con, "form", numara, mesaj, an=an, ad=ad, acik_riza=True)
    con.execute("UPDATE leadler SET eposta = ?, ilgi_alani = ? WHERE id = ?",
                (eposta, ilgi_alani, ozet["lead_id"]))
    con.commit()
    return ozet


def riza_kaydet(con, lead_id, aktor, an=None, kaynak="panel"):
    an = an or simdi()
    con.execute("UPDATE leadler SET riza_durumu = 'acik_riza', riza_zamani = ? WHERE id = ?",
                (zaman_yaz(an), lead_id))
    olay_kaydet(con, aktor, "acik_riza_kaydedildi", lead_id, {"kaynak": kaynak}, an)
    con.commit()


# ---------- Personel adımları ----------

def asama_guncelle(con, lead_id, asama, aktor, an=None, operasyon_tarihi=None, ilgi_alani=None):
    """Aşama değişir, olay yazılır, Notion'a (sağlık verisi olmadan) aktarılır."""
    an = an or simdi()
    crm.asama_degistir(con, lead_id, asama, aktor, an, operasyon_tarihi, ilgi_alani)
    notion.lead_yaz(con, crm.lead_getir(con, lead_id), aktor, an)
    con.commit()


def _ilk_yanit_kaydet(con, lead, aktor, an):
    if lead["ilk_yanit_zamani"] is None:
        con.execute("UPDATE leadler SET ilk_yanit_zamani = ? WHERE id = ?", (zaman_yaz(an), lead["id"]))
    if lead["asama"] == "yeni":
        asama_guncelle(con, lead["id"], "yanitlandi", aktor, an)


def taslak_onayla(con, taslak_id, personel, yeni_metin=None, an=None, http_client=None):
    """Personel onaylar (isterse düzenler) -> WhatsApp'a gider. 24 saat kuralı burada uygulanır."""
    an = an or simdi()
    taslak = con.execute("SELECT * FROM taslaklar WHERE id = ?", (taslak_id,)).fetchone()
    if taslak is None:
        raise LookupError("Taslak bulunamadı")
    if taslak["durum"] != "bekliyor":
        raise ValueError(f"Taslak zaten karara bağlanmış: {taslak['durum']}")
    lead = crm.lead_getir(con, taslak["lead_id"])
    aktor = f"personel:{personel}"
    metin = (yeni_metin or taslak["metin"]).strip()

    if lead["kanal"] != "whatsapp" or not whatsapp.pencere_acik_mi(lead, an):
        con.execute("UPDATE taslaklar SET durum = 'engellendi_24s', karar_veren = ?, karar_zamani = ? WHERE id = ?",
                    (aktor, zaman_yaz(an), taslak_id))
        olay_kaydet(con, aktor, "pencere_kapali_engellendi", lead["id"], {"taslak_id": taslak_id}, an)
        con.commit()
        raise whatsapp.PencereKapali(
            "24 saat penceresi kapalı (ya da kişi WhatsApp'tan yazmadı): serbest metin gönderilemez, "
            "onaylı şablon kullanın (ör. yeniden_iletisim, form_karsilama).")

    gonderim = whatsapp.metin_gonder(con, lead, metin, aktor, an, http_client)
    yeni_durum = "duzenlendi" if metin != taslak["metin"] else "onaylandi"
    # Karar (onay) ile teslim ayrı tutulur: Meta hata dönerse taslak onaylı kalır ama teslim "hata" olur.
    con.execute("UPDATE taslaklar SET durum = ?, teslim_durumu = ?, metin = ?, karar_veren = ?, karar_zamani = ? "
                "WHERE id = ?", (yeni_durum, gonderim, metin, aktor, zaman_yaz(an), taslak_id))
    olay_kaydet(con, aktor, "taslak_onaylandi", lead["id"], {"taslak_id": taslak_id, "durum": yeni_durum}, an)
    if gonderim != "hata":  # hasta mesajı almadıysa ilk yanıt verilmiş sayılmaz, SLA açık kalır
        con.execute("INSERT INTO mesajlar (lead_id, yon, ham_metin, maskeli_metin, zaman) "
                    "VALUES (?, 'giden', ?, ?, ?)", (lead["id"], metin, maskele(metin)[0], zaman_yaz(an)))
        _ilk_yanit_kaydet(con, lead, aktor, an)
    con.commit()
    return {"durum": yeni_durum, "gonderim": gonderim}


def taslak_reddet(con, taslak_id, personel, an=None):
    an = an or simdi()
    taslak = con.execute("SELECT * FROM taslaklar WHERE id = ?", (taslak_id,)).fetchone()
    if taslak is None:
        raise LookupError("Taslak bulunamadı")
    con.execute("UPDATE taslaklar SET durum = 'reddedildi', karar_veren = ?, karar_zamani = ? WHERE id = ?",
                (f"personel:{personel}", zaman_yaz(an), taslak_id))
    olay_kaydet(con, f"personel:{personel}", "taslak_reddedildi", taslak["lead_id"], {"taslak_id": taslak_id}, an)
    con.commit()


def sablon_gonder(con, lead_id, sablon, aktor, an=None, http_client=None):
    """Onaylı şablon: pencere kapalıyken de gider. Personel gönderirse ilk yanıt sayılır."""
    an = an or simdi()
    lead = crm.lead_getir(con, lead_id)
    if lead is None:
        raise LookupError("Lead bulunamadı")
    durum = whatsapp.sablon_gonder(con, lead, sablon, aktor, an, http_client)
    if aktor.startswith("personel:") and durum != "hata":
        _ilk_yanit_kaydet(con, lead, aktor, an)
    con.commit()
    return durum


def yukseltme_ele_alindi(con, lead_id, aktor, an=None):
    """Doktor/hemşire hastayla ilgilendiğinde lead bekleyen yükseltmeler listesinden çıkar."""
    an = an or simdi()
    if crm.lead_getir(con, lead_id) is None:
        raise LookupError("Lead bulunamadı")
    con.execute("UPDATE leadler SET yukseltildi = 2 WHERE id = ? AND yukseltildi = 1", (lead_id,))
    olay_kaydet(con, aktor, "yukseltme_ele_alindi", lead_id, None, an)
    con.commit()
