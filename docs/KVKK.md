# CareFlow · Veri akışı ve KVKK tasarım notları

> CareFlow, yalnız sentetik veriyle çalıştırılan bağımsız bir teknik portföy prototipidir. Herhangi bir sağlık kuruluşuyla bağlantısı yoktur.
> Gerçek bir uygulama için teknik tasarım, veri sorumlusu ve hukuk danışmanıyla ayrıca değerlendirilmelidir.

## Hangi veri nerede

| Veri | Nerede | Dışarı çıkıyor mu |
|---|---|---|
| Ham mesaj metni, telefon / WhatsApp numarası, ad, e-posta, ilgi alanı | Yerel SQLite (`mesajlar.ham_metin`, `leadler`) | Hayır |
| Maskeli metin (adlar ve adresler maskelenmez) | Yerel SQLite; seçilirse LLM sağlayıcısına | `claude`: yurt dışına, yalnız açık rızalı hastada. `ollama`: yalnız yerel adreste |
| Niyet, aciliyet, kırmızı bayrak | Yerel SQLite | Hayır (log'a, Notion'a, Telegram'a yazılmaz) |
| Alıcı numarası + gönderilen metin ya da şablon adı | Yerel `gonderimler` + Meta | Evet, Meta'ya (iletişim kanalının kendisi; `kural` seçiliyken de) |
| Bekleyen yükseltme ve SLA ihlali olan lead numaraları, bekleme süresi | n8n üzerinden Telegram | Evet (lead no; ad, metin, belirti yok) |
| Günlük metrik toplamları | n8n üzerinden e-posta | Evet (yalnız sayılar) |
| Ad baş harfleri, aşama, kanal, lead no | Notion | Evet (ilgi alanı gönderilmez) |
| Olay günlüğü (aktör = personel adı, olay türü, zaman, kimlikler) | Yerel `olaylar` + JSON log | Hayır |

Sağlık verisi **özel nitelikli kişisel veridir** (KVKK m.6). Estetik işlem ilgisi, ameliyat sonrası şikâyet ve
fotoğraf bu kapsamda düşünülmelidir. Bu yüzden ilgi alanı (hangi işlem) Notion'a hiç gönderilmez; yalnız yerelde tutulur.
Telegram'a giden lead numarası tek başına kimlik vermez ama panelle birleşince kişiye bağlanır; Telegram sohbetine
yalnız yetkili personel eklenmelidir.

Webhook GET doğrulamasında `hub.verify_token` sorgu dizesinde gelir ve uvicorn erişim loguna düşebilir.
Üretimde erişim logu kapatılmalı (`--no-access-log`) ya da sorgu dizesi loglanmamalıdır.

## Maskeleme

LLM'e gitmeden önce `app/kvkk.py` şunları etiketle değiştirir:

- **TC kimlik no** → `[TC_NO]`, yalnız resmî sağlama algoritması tutarsa (yanlış pozitifi azaltır).
- **Kart no** → `[KART_NO]`, yalnız Luhn sağlaması tutarsa.
- **IBAN** (TR) → `[IBAN]`, **e-posta** → `[E_POSTA]`, **telefon** (10-15 hane; boşluk, tire, parantez ya da noktalı: +90 / 0 / yabancı biçim, 202.555.0100) → `[TELEFON]`.

Sağlaması tutmayan 11 haneli sayı TC sayılmaz ama telefon kuralına takılabilir; fazla maskelemek eksikten güvenlidir.
Sınır: metin içindeki **kişi adları, adresler** ve yüz içeren fotoğraflar maskelenmez. Bu yüzden maskeli metin
tam anonim değildir; bulut modeli yalnız açık rızası kayıtlı hastada kullanılır.

## Rıza

- **Web formu:** KVKK onay kutusu işaretli değilse kayıt yapılmaz. İşaretliyse `riza_durumu = acik_riza` ve zamanı kaydedilir.
- **WhatsApp:** ilk mesaja otomatik yanıtla aydınlatma metni bağlantısı gider; gönderim hata vermezse durum
  `aydinlatma_gonderildi` olur. Kırmızı bayraklı ilk mesajda önce 112 cümlesi gider, aydınlatma bağlantısı o an gitmez.
  Aydınlatma, açık rıza değildir. Personel açık rızayı aldığında `POST /api/leadler/{id}/riza` ile kaydeder.
- Bulut LLM yalnız `acik_riza` durumundaki hastada kullanılır.

Açık rıza metninin aydınlatma metninden ayrı, belirli konuya ilişkin ve özgür iradeyle verilmesi gerekir;
metinlerin kendisi kliniğin hukuk danışmanınca hazırlanmalıdır.

## Saklama süresi önerisi (karar klinikte)

- Onay kuyruğundaki taslaklar ve ham mesaj: hasta ilişkisi kapandıktan sonra belirlenen süre sonunda silme ya da anonimleştirme.
- Kayıp (`kayip`) aşamasındaki ve hiç dönüşmeyen lead'ler için daha kısa bir süre (ör. 6-12 ay) düşünülebilir.
- Olay günlüğü (denetim izi) ayrı ve daha uzun saklanabilir; içinde ham metin olmadığı için risk daha düşüktür.
- Tıbbi kayıtlar bu sistemin kapsamı dışındadır; ilgili mevzuattaki süreler geçerlidir.

Prototip bu süreleri otomatik uygulamaz; periyodik silme işi (ör. n8n ile günlük) uyarlamada yazılmalıdır.

## Yurt dışına aktarım: bulut LLM riski

Maskeli de olsa hasta mesajını yurt dışındaki bir LLM API'sine göndermek yurt dışına aktarım sayılabilir.
7499 sayılı Kanun ile değişen m.9 kapsamında standart sözleşme gibi uygun güvenceler ve Kurul'a bildirim
gündeme gelir. Mesajın kendisi ameliyat sonrası şikâyet gibi sağlık bilgisi içerebilir; maskeleme bunu ortadan kaldırmaz.

Prototipte uygulanan önlemler

1. Varsayılan sağlayıcı `kural`: mesaj hiçbir LLM'e gitmez (WhatsApp yanıtının Meta'ya gitmesi ayrı konudur, tabloya bakın).
2. `claude` yalnız açık anahtar verilirse ve yalnız açık rızası kayıtlı hastada; diğerlerinde `kural`a düşer.
3. Kırmızı bayrak kararı modele bırakılmaz; bayraklı mesajda hiçbir model çağrılmaz.
4. Ham veri döndüren `/api` uçları `PANEL_TOKEN` yoksa yalnız aynı makineden açılır; Docker'da anahtar zorunludur.

## Yerel model seçeneği

`SAGLAYICI=ollama` ile sınıflama ve taslak aynı makinedeki modelden alınır (`OLLAMA_URL`).
`OLLAMA_URL` localhost / 127.0.0.1 / ::1 dışında bir adres gösterirse sağlayıcı reddedilir, `kural`a düşülür
ve `saglayici_dususu` olayı (`ollama_yerel_degil`) yazılır; böylece "veri makineden çıkmaz" sözü ayara bağlı kalmaz.
Veri makineden çıkmaz; bedeli donanım ve daha düşük çıktı kalitesidir. Bu yol httpx mock ile test edildi,
gerçek bir Ollama sunucusuyla denenmedi.
