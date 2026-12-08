# CareFlow

**Hasta iletişimi ve sağlık operasyonları için modüler yapay zekâ ve otomasyon prototipi.**

WhatsApp ve web formuna gelen mesajlar farklı dillerde, farklı saatlerde ve farklı aciliyetlerle ulaşır. CareFlow bunları tek bir iş akışına alır. Ekip hangi mesajın yanıt beklediğini, yanıt taslağının hangi bilgiye dayandığını ve hangi kaydın öncelikle ele alınacağını aynı panelde görür. İlk yanıt hedefleri, randevu aşamaları ve ameliyat sonrası takip aynı kayıt üzerinden izlenir.

CareFlow bağımsız bir teknik portföy projesidir. Herhangi bir klinik, doktor veya sağlık kuruluşuyla bağlantısı yoktur. Kişiler, mesajlar, adresler ve bilgi bankası içeriği sentetiktir. Prototipi yalnız sentetik verilerle çalıştırın.

## Bir hasta iletişimi günü

![CareFlow akış haritası: mesajların taslak, acil inceleme, şablon ve tekrar yollarına dağılımı](docs/gorsel/kapak.png)

| Rusça taslak ve kaynakları | Öncelikli inceleme | Verinin maskelenmesi |
|---|---|---|
| ![Rusça taslak ve personel onayı](docs/gorsel/sahne-1.png) | ![Bekleyen yükseltmeler ve personel işlemi](docs/gorsel/sahne-2.png) | ![Sentetik ham mesaj ve maskeli karşılığı](docs/gorsel/sahne-3.png) |

[Üç sahnenin tamamı](docs/gorsel/index.html) · [Sentetik senaryonun işlem çıktısı](docs/demo-ciktisi.txt)

## Mesaj akışı

```mermaid
flowchart LR
    WA[WhatsApp webhook<br/>imza + tekrar kontrolü] --> K
    F[Web formu API<br/>POST /api/form<br/>KVKK onay kutusu] --> K
    K[KVKK kapısı<br/>TC/telefon/e-posta/IBAN/kart maskele] --> B{Kırmızı bayrak?<br/>kural tabanlı, modelden önce}
    B -- evet --> D[Model çağrılmaz, taslak yok<br/>bekleyen yükseltme + olay kaydı<br/>hazır acil yönlendirme mesajı]
    D --> Y["GET /api/yukseltmeler/bekleyen"] --> N8
    B -- hayır --> S[Sınıflama<br/>dil · niyet · aciliyet<br/>kural / claude / ollama]
    S --> R[Bilgi bankası<br/>BM25, kaynak kimlikli]
    R --> T[Taslak] --> O[Onay kuyruğu<br/>personel onaylar/düzenler]
    O --> P{Son WhatsApp mesajı<br/>24 saatten yeni mi?}
    P -- evet --> G[WhatsApp serbest metin<br/>token yoksa dry-run]
    P -- "hayır / form lead'i" --> SB[Yalnız onaylı şablon<br/>POST /api/leadler/id/sablon]
    O --> C[CRM aşaması + olay günlüğü] --> N[Notion<br/>baş harf · aşama · kanal · lead no]
    C --> M["Metrikler · ilk yanıt hedefi · takip listesi"] --> N8[n8n iş akışları]
```

## Yerelde çalıştırma

Windows PowerShell 7.5 ve üzeri, Python 3.12 ve üzeri.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe scripts\demo_gunu.py --panel
$env:DB_YOLU = "veri/careflow-ornek.db"
$env:SAGLAYICI = "kural"
$env:WHATSAPP_TOKEN = $env:NOTION_TOKEN = ""
.\.venv\Scripts\python.exe -m uvicorn app.sunucu:app
```

Paneli [yerel adresten](http://127.0.0.1:8000) açın. [API belgeleri](http://127.0.0.1:8000/docs) aynı sunucudadır.

Canlandırma her çalıştığında yalnız kendi veritabanını (`veri/careflow-ornek.db`) baştan oluşturur.
Komutu `--panel` olmadan çalıştırmak, veritabanını geçici bir klasörde oluşturur. Her iki komut da
[senaryo çıktısını](docs/demo-ciktisi.txt) yeniler. Örnek telefonlar [Ofcom'un kurgu için ayırdığı aralıktan](https://www.ofcom.org.uk/phones-and-broadband/phone-numbers/numbers-for-drama) seçilmiştir.

Diğer ayarlar için [.env.example](.env.example) dosyasını `.env` olarak kopyalayabilirsiniz.
`PANEL_TOKEN` boşsa `/api` uçları yalnız aynı makineden (127.0.0.1 / ::1) gelen isteklere açıktır.
Görseller, sentetik panel ekranları ve senaryo çıktısıyla hazırlanmıştır. Görsel sayfasından PNG'leri yeniden
üretmek için Chrome ve Pillow kurulu bir ortamda `py -3 docs/gorsel/png_uret.py` çalıştırın.

Sentetik senaryodan seçilmiş kayıtlar:

```
 # zaman       kanal    dil niyet                    acil.  maskelenen     sonuç
 2 08.12 08:42 whatsapp tr  fiyat                    normal -              taslak #2 onayda · kaynak fiyat-politikasi#1 + aydınlatma (dry-run)
 7 08.12 11:20 whatsapp tr  randevu                  normal TC_NO,TELEFON  taslak #7 onayda · kaynak randevu-sureci#1 + aydınlatma (dry-run)
 8 08.12 12:00 whatsapp en  ameliyat_sonrasi_sikayet acil   -              KIRMIZI BAYRAK: model çağrılmadı, taslak yok, yükseltme listesine alındı, 112 cümlesi (dry-run)
11 08.12 14:00 whatsapp -   -                        -      -              aynı mesaj kimliği: atlandı (idempotent)
  13:35 mesaj 1: serbest metin ENGELLENDİ (son mesaj 24 saatten eski) -> şablon 'yeniden_iletisim' dry-run
```

## Modüller

| Yol | Ne yapar |
|---|---|
| `app/hat.py` | Bir mesajın baştan sona yolculuğu, onay/ret, şablon gönderimi, yükseltmeyi kapatma |
| `app/kvkk.py` | Maskeleme (TC sağlama algoritması, Luhn), baş harfler |
| `app/kurallar.py` | Çevrimdışı dil/niyet/aciliyet ve kırmızı bayrak kuralları (5 dil) |
| `app/saglayicilar.py` | `kural`, `claude`, `ollama` sağlayıcıları; aynı iki metot |
| `app/rag.py` ve `kb/` | `kb/` parçalama ve saf Python BM25 |
| `app/whatsapp.py` | İmza doğrulama, webhook okuma, 24 saat penceresi, gönderim (dry-run) |
| `app/notion.py` | Notion `pages.create` (dry-run) |
| `app/crm.py` | Aşamalar, olay günlüğü, SLA, bekleyen yükseltmeler, takip listesi, metrikler |
| `app/main.py` | FastAPI uçları; `app/static/panel.html` tek sayfalık panel |
| `n8n/` | SLA + yükseltme bekçisi, günlük rapor, ameliyat sonrası takip iş akışları |

## Öncelikli inceleme

Beş dilde sağlık ekibinin incelemesine ayrılacak ifadeler sabit kurallarla işaretlenir.

1. Hiçbir model çağrılmaz, taslak üretilmez.
2. Lead `yukseltildi = 1` olur; olay günlüğüne `doktora_yukseltildi` ve `doktora_bildirim` yazılır.
3. Hastaya tek cümle gider: mesajın acil işaretlendiği ve acilse 112'nin aranması (WhatsApp'ta dry-run; formda API yanıtındaki `acil_yonlendirme` alanı).
4. Lead, `GET /api/yukseltmeler/bekleyen` listesine girer; n8n bekçisi 10 dakikada bir bu listeyi okuyup Telegram'a bildirim atar.
   Personel "ele alındı" diyene kadar listede kalır.

Doktorun telefonuna doğrudan giden ayrı bir bildirim kanalı **yoktur**; bildirim n8n iş akışına ve panele bağlıdır.

## KVKK kararları

Ayrıntı: [docs/KVKK.md](docs/KVKK.md). Kısaca:

- Ham metin yalnız yerel SQLite'ta. Sınıflama, taslak ve Notion yalnız **maskeli** metin ya da kimlik görür.
- Maskeleme numaraları, e-postayı, IBAN'ı ve kartı yakalar; **metindeki adları ve adresleri yakalamaz**.
  Bu yüzden bulut model (`claude`) yalnız **açık rızası kayıtlı** hastada kullanılır; değilse `kural`a düşülür ve kaydedilir.
- `ollama` yalnız yerel adreste (localhost / 127.0.0.1 / ::1) kabul edilir; uzak adres verilirse `kural`a düşülür.
- Log ve olay günlüğüne mesaj metni, niyet ya da belirti yazılmaz; personel adı (aktör) ve teknik kimlikler yazılır.
- Kırmızı bayrak kararı modele bırakılmaz; olumsuzlamayı anlamaz (bilerek: yanlış alarm, kaçırılan acilden ucuzdur).
- **Dışarı giden veriler:** Meta'ya hastanın numarası ve gönderilen metin (iletişim kanalının kendisi);
  Telegram'a (n8n) bekleyen lead numaraları ve bekleme süreleri; Notion'a ad baş harfleri, aşama, kanal, lead no.
  İlgi alanı (hangi işlem) Notion'a gönderilmez.
- Webhook GET doğrulamasında `hub.verify_token` sorgu dizesinde gelir ve uvicorn erişim loguna düşebilir;
  üretimde `--no-access-log` ya da sorgu dizesini silen bir log ayarı kullanın.

## Claude kullanımı

`SAGLAYICI=claude` ve `ANTHROPIC_API_KEY` verilirse sınıflama JSON şemalı çıktıyla (`output_config.format`), taslak
bilgi bankası parçalarıyla `claude-opus-5-5` modelinden alınır (`CLAUDE_MODEL` ile değiştirilebilir). Model güvenlik
nedeniyle reddettiğinde API'nin sunucu tarafı yedek modeli (`fallbacks="default"`) yalnız uygun ret türlerinde
devreye girer. Her hata, beklenmeyen değer ya da ret `kural`a düşer ve `saglayici_dususu` olarak sayılır.
Taslakta para tutarı görülürse (ör. "2.500 TL", "2500 lira", "€2500") taslak atılır, hazır metin kullanılır.
Bu yol testlerde sahte istemciyle denendi; **gerçek API'ye istek atılmadı.**

## Doğrulama durumu

| Parça | Durum |
|---|---|
| İmza doğrulama, tekrar kontrolü, maskeleme, kurallar, BM25, onay akışı, 24 saat kuralı, SLA, metrikler | Çalışıyor, testli |
| WhatsApp gönderimi | Gerçek Graph API çağrısı kodu var; token yoksa **dry-run** (gövde `gonderimler` tablosunda) |
| Notion | Gerçek `pages.create` kodu var; token yoksa **dry-run** |
| Claude | Gerçek SDK çağrısı kodu var; testlerde sahte istemci, **gerçek istek atılmadı** |
| Ollama | Gerçek HTTP kodu var; testlerde httpx mock, **gerçek Ollama ile denenmedi** |
| Doktora bildirim | Olay + bekleyen listesi + n8n Telegram düğümü; **doğrudan bildirim kanalı yok** |
| n8n iş akışları | Gerçek düğüm tipleri (scheduleTrigger, httpRequest, if, telegram, emailSend); **n8n'e içe aktarılıp denenmedi** |
| Dockerfile, docker-compose.yml | Konteyner kurulumu **henüz doğrulanmadı**. Compose `PANEL_TOKEN` ister |
| Bilgi bankası, adres, şablon metinleri | Sentetik |

**Simülasyon modu (dry-run).** Anahtar verilmemişse WhatsApp ve Notion'a istek atılmaz; gönderilecek JSON `gonderimler`
tablosuna `dry-run` durumuyla yazılır. Prototipte dry-run "gönderildi" yerine geçer: ilk yanıt sayılır, takip
mesajı aynı gün tekrar listelenmez. Gerçek gönderim `hata` dönerse taslak onaylı kalır ama teslim durumu
`hata` olur, ilk yanıt sayılmaz (SLA açık kalır) ve takip ertesi çalıştırmada yeniden listelenir.

## Farklı kliniklere uyarlama

İlk uyarlama noktaları kurumun onaylı içeriği için bilgi bankası ve mesaj şablonları, çalışma saatleri
ve ilk yanıt hedefi için ortam ayarları, düzenli takip için n8n akışlarıdır. Mesaj işleme hattı, model
sağlayıcıları ve dış servis bağlantıları ayrı modüllerde durur.

Gerçek bir kuruluma hazırlıkta değerlendirilecek adımlar:

1. **Veritabanı:** SQLite yerine PostgreSQL. Tablolar aynı; `sqlite3` yerine `psycopg`. Ham metin sütunu için
   erişimi kısıtlı ayrı şema ve saklama süresi işi.
2. **Arama:** BM25 yerine (ya da yanında) pgvector + çok dilli embedding. `rag.ilgili_parcalar()` arayüzü aynı kalır;
   böylece Türkçe bilgi bankasında Arapça/Rusça soru da anlamca eşleşir.
3. **WhatsApp:** kliniğin kullandığı BSP ya da doğrudan Cloud API. Şablon adları Meta'da onaylatılır;
   `metinler.SABLONLAR` listesi o adlarla eşleştirilir. Webhook işleme bir kuyruğa (ör. Redis) alınır.
4. **n8n:** kendi sunucuda (self-host) çalıştırılır; böylece iş akışı verisi kliniğin sunucusunda kalır.
   HTTP düğümlerine `X-Panel-Token` başlığı (Header Auth kimlik bilgisi), Telegram ve SMTP kimlik bilgileri eklenir.
5. **Panel:** kişiye özel personel girişi (şu an tek paylaşılan anahtar), rol bazlı yetki.

## Bilinen sınırlar

- Kural tabanlı sınıflama anahtar kelimeye dayanır; olumsuzlama ("ateşim yok") ve ima edilen anlamı kaçırır.
- Çevrimdışı modda taslak çeviri değil, niyete göre hazır metindir; bilgi bankası kaynakları personele gösterilir.
- Mesaj içindeki kişi adları ve adresler maskelenmez (yalnız numara/e-posta/IBAN/kart/TC).
- Görsel mesajların dosyası indirilmez; yalnız "[image] açıklama" olarak işlenir.
- SLA mesai bitişinde durmaz (17:55'te gelen mesajın son tarihi 18:10).
- Doktora yükseltilen hastaya panelden serbest mesaj kutusu yok; dönüş telefonla ya da şablonla yapılır.
- Teslimi `hata` olan taslak için otomatik yeniden deneme yok; personel şablonla ya da telefonla döner.
- Aynı kişinin formdan ve WhatsApp'tan gelen kayıtları birleştirilmez.
- Webhook işlemesi senkron; yoğun trafikte kuyruk gerekir.
- Onay atomik değil ve işlem (transaction) sınırları fonksiyonlara dağınık: aynı taslağa eşzamanlı iki onay iki gönderim üretebilir.
- `ollama` yalnız yerel adreste çalışır; compose'daki ayrı `ollama` servisi bu kurala takılır (aynı makinede çalıştırın).
