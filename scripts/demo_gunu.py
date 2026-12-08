"""CareFlow için 12 sentetik mesaj ve personel adımlarını canlandırır.

Çalıştırma:  python scripts/demo_gunu.py            (geçici veritabanı)
             python scripts/demo_gunu.py --panel    (veri/careflow-ornek.db dosyasını yeniden oluşturur)
Kişiler, mesajlar ve kimlik verisi sentetiktir. Gönderimler yalnız yerel kayda yazılır.
Çıktı ekrana basılır ve docs/demo-ciktisi.txt dosyasına yazılır.
"""
import os
import sys
import tempfile
from datetime import date, datetime
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK))

# Demo her yerde aynı sonucu versin: çevrimdışı sağlayıcı, dış servis anahtarı yok.
for ad in ("WHATSAPP_TOKEN", "NOTION_TOKEN", "ANTHROPIC_API_KEY"):
    os.environ[ad] = ""
os.environ["SAGLAYICI"] = "kural"

from app import crm, hat  # noqa: E402
from app.ayarlar import ISTANBUL  # noqa: E402
from app.db import baglan  # noqa: E402
from app.whatsapp import PencereKapali  # noqa: E402


def an(gun, saat, dakika=0):
    return datetime(2026, 12, gun, saat, dakika, tzinfo=ISTANBUL)


# Telefonlar Ofcom'un kurguya ayrılmış +44 7700 900xxx aralığından.
# (zaman, kanal, numara, ad, mesaj_kimligi, metin)
MESAJLAR = [
    (an(7, 12, 30), "whatsapp", "447700900011", "Örnek Hasta K", "wamid.d0",
     "Merhaba, randevu için dönüş bekliyorum"),
    (an(8, 8, 42), "whatsapp", "447700900001", "Örnek Hasta A", "wamid.01",
     "Merhaba, burun estetiği fiyatı ne kadar?"),
    (an(8, 9, 5), "whatsapp", "447700900002", "Sample Patient B", "wamid.02",
     "Hi, I'd like to book an online consultation next week"),
    (an(8, 9, 30), "whatsapp", "447700900003", "Örnek Hasta C", "wamid.03",
     "مرحبا، كم تكلفة عملية شفط الدهون؟"),
    (an(8, 10, 10), "whatsapp", "447700900004", "Patient Exemple D", "wamid.04",
     "Bonjour, combien de temps dure la récupération après une rhinoplastie ?"),
    (an(8, 10, 45), "whatsapp", "447700900005", "Пример Пациент E", "wamid.05",
     "Здравствуйте, можно отправить фото для оценки?"),
    (an(8, 11, 20), "whatsapp", "447700900006", "Örnek Hasta F", "wamid.06",
     "Randevu için TC kimlik numaram 99999999990, telefonum +44 7700 900006"),
    (an(8, 12, 0), "whatsapp", "447700900007", "Sample Patient G", "wamid.07",
     "I had my surgery 3 days ago and there is bleeding from the nose that won't stop"),
    (an(8, 13, 15), "form", "447700900008", "Örnek Hasta H", None,
     "Meme estetiği hakkında bilgi almak istiyorum"),
    (an(8, 14, 0), "whatsapp", "447700900009", "Пример Пациент I", "wamid.09",
     "После операции немного отек, это нормально?"),
    (an(8, 14, 0), "whatsapp", "447700900009", "Пример Пациент I", "wamid.09",
     "После операции немного отек, это нормально?"),  # Meta aynı webhook'u yeniden yolladı
    (an(8, 16, 30), "whatsapp", "447700900012", "Patient Exemple L", "wamid.12",
     "J'ai de la fièvre depuis hier soir après l'opération"),
]

satirlar = []


def yaz(metin=""):
    print(metin)
    satirlar.append(metin)


def sonuc_metni(o):
    if o["durum"] == "tekrar":
        return "aynı mesaj kimliği: atlandı (idempotent)"
    if o["kirmizi_bayrak"]:
        return "KIRMIZI BAYRAK: model çağrılmadı, taslak yok, yükseltme listesine alındı, 112 cümlesi (dry-run)"
    ek = " + aydınlatma (dry-run)" if o["otomatik"] == "aydinlatma" else ""
    return f"taslak #{o['taslak_id']} onayda · kaynak {o['kaynaklar'][0]}{ek}"


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if "--panel" in sys.argv:
        hedef = KOK / "veri" / "careflow-ornek.db"
        hedef.parent.mkdir(exist_ok=True)
        hedef.unlink(missing_ok=True)  # her seferinde aynı temiz gün
    else:
        hedef = Path(tempfile.mkdtemp()) / "demo.db"
    con = baglan(hedef)

    yaz("CareFlow · Hasta iletişimi senaryosu · 8 Aralık 2026 · sentetik veri · çevrimdışı")
    yaz()
    yaz(f"{'#':>2} {'zaman':<11} {'kanal':<8} {'dil':<3} {'niyet':<24} {'acil.':<6} {'maskelenen':<14} sonuç")
    yaz("-" * 130)
    ozetler = []
    for i, (zaman, kanal, numara, ad, mid, metin) in enumerate(MESAJLAR, start=1):
        if kanal == "form":
            o = hat.form_lead_isle(con, ad, numara, metin, kvkk_onay=True, ilgi_alani="meme", an=zaman)
        else:
            o = hat.gelen_mesaji_isle(con, kanal, numara, metin, an=zaman, ad=ad, dis_mesaj_id=mid)
        ozetler.append(o)
        zaman_metni = zaman.strftime("%d.%m %H:%M")
        if o["durum"] == "tekrar":
            yaz(f"{i:>2} {zaman_metni:<11} {kanal:<8} {'-':<3} {'-':<24} {'-':<6} {'-':<14} {sonuc_metni(o)}")
            continue
        maske = ",".join(o["maskelenen"]) or "-"
        yaz(f"{i:>2} {zaman_metni:<11} {kanal:<8} {o['dil']:<3} {o['niyet']:<24} {o['aciliyet']:<6} "
            f"{maske:<14} {sonuc_metni(o)}")

    yaz()
    yaz("Maskeleme örneği (7. satırdaki mesaj):")
    m = con.execute("SELECT ham_metin, maskeli_metin FROM mesajlar WHERE dis_mesaj_id = 'wamid.06'").fetchone()
    yaz(f"  ham (yalnız yerel DB): {m['ham_metin']}")
    yaz(f"  maskeli (dışarı giden): {m['maskeli_metin']}")

    yaz()
    yaz("Personel adımları:")

    def onayla(sira, saat, dakika, metin=None):
        o = ozetler[sira - 1]
        try:
            s = hat.taslak_onayla(con, o["taslak_id"], "Örnek görevli", metin, an=an(8, saat, dakika))
            yaz(f"  {saat:02d}:{dakika:02d} mesaj {sira}: taslak {s['durum']} -> WhatsApp {s['gonderim']}")
        except PencereKapali:
            form_mu = crm.lead_getir(con, o["lead_id"])["kanal"] == "form"
            sablon = "form_karsilama" if form_mu else "yeniden_iletisim"
            neden = "kişi WhatsApp'tan hiç yazmadı" if form_mu else "son mesaj 24 saatten eski"
            durum = hat.sablon_gonder(con, o["lead_id"], sablon, "personel:Örnek görevli", an=an(8, saat, dakika))
            yaz(f"  {saat:02d}:{dakika:02d} mesaj {sira}: serbest metin ENGELLENDİ ({neden}) "
                f"-> şablon '{sablon}' {durum}")

    onayla(2, 9, 3)
    onayla(3, 9, 12)
    onayla(4, 9, 41, "مرحبًا، أسعارنا تُحدَّد بعد تقييم الطبيب. هل يناسبك موعد استشارة عبر الإنترنت يوم الخميس؟")
    onayla(7, 11, 31)
    onayla(1, 13, 35)   # dün 12:30'da yazmış, 25 saattir yanıtsız
    onayla(9, 13, 40)   # form lead'i: hiç WhatsApp yazmadı
    onayla(10, 14, 9)

    lead_a = ozetler[1]["lead_id"]
    hat.asama_guncelle(con, lead_a, "operasyon", "personel:Örnek görevli", an=an(8, 15),
                       operasyon_tarihi=date(2026, 12, 1).isoformat(), ilgi_alani="burun")
    yaz(f"  15:00 lead {lead_a}: aşama -> operasyon (op. tarihi 01.12) · Notion dry-run (yalnız baş harf, aşama, kanal ve kayıt no)")
    takip = crm.takip_bugun(con, an=an(8, 15, 1))
    yaz(f"  15:01 n8n /api/takip/bugun -> {[(t['lead_id'], t['sablon']) for t in takip]}")
    for t in takip:
        hat.sablon_gonder(con, t["lead_id"], t["sablon"], "n8n", an=an(8, 15, 2))

    yaz()
    ihlaller = crm.sla_ihlalleri(con, an=an(8, 17, 0))
    yaz(f"17:00 SLA bekçisi (15 dk, mesai içi): {len(ihlaller)} ihlal -> "
        + ", ".join(f"lead {i['lead_id']} (+{i['gecikme_dk']} dk{', yükseltilmiş' if i['yukseltildi'] else ''})"
                    for i in ihlaller))
    bekleyen = crm.bekleyen_yukseltmeler(con, an=an(8, 17, 0))
    yaz(f"17:00 n8n /api/yukseltmeler/bekleyen: {len(bekleyen)} hasta -> "
        + ", ".join(f"lead {b['lead_id']} ({b['bekleme_dk']} dk)" for b in bekleyen))
    met = crm.metrikler(con)
    yaz(f"17:00 /api/metrikler: açık lead {met['acik_lead']} · onay bekleyen {met['onay_bekleyen_taslak']} · "
        f"medyan ilk yanıt {met['medyan_ilk_yanit_dk']} dk · doktora yükseltme {met['doktora_yukseltme']} · "
        f"dry-run gönderim {met['dry_run_gonderim']} · sağlayıcı düşüşü {met['saglayici_dususu']}")
    yaz(f"       aşamalar: { {k: v for k, v in met['asama_dagilimi'].items() if v} }")
    con.close()

    hedef = KOK / "docs" / "demo-ciktisi.txt"
    hedef.parent.mkdir(exist_ok=True)
    hedef.write_text("\n".join(satirlar) + "\n", encoding="utf-8")
    print(f"\n(çıktı yazıldı: {hedef.relative_to(KOK)})")


if __name__ == "__main__":
    main()
