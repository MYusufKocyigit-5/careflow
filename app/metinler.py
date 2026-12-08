"""Hastaya giden sabit metinler (5 dil). Hepsi ÖRNEK; klinik kendi metnini yazar.

Neden sabit metin: çevrimdışı `kural` sağlayıcısı çeviri yapamaz. Bu yüzden
taslaklar niyete göre hazır metinden gelir; personel onaylamadan hiçbiri gitmez.
"""

DILLER = ("tr", "en", "ar", "fr", "ru")

# Kırmızı bayrakta onaysız giden TEK cümle. Tıbbi yorum içermez; yapılmayan bir şeyi
# (ör. "doktora ilettik") vaat etmez: sistem lead'i bekleyen yükseltmeler listesine alır.
GUVENLI_MESAJ = {
    "tr": "Mesajınızı acil olarak işaretledik ve bakım ekibimiz en kısa sürede dönecek; acil bir durumdaysanız beklemeden 112'yi arayın.",
    "en": "We have marked your message as urgent and our care team will get back to you as soon as possible; if this is an emergency, call 112 now.",
    "fr": "Nous avons marqué votre message comme urgent et notre équipe soignante vous répondra au plus vite ; en cas d'urgence, appelez le 112 maintenant.",
    "ar": "لقد صنّفنا رسالتك كحالة عاجلة وسيتواصل معك فريق الرعاية في أقرب وقت؛ إذا كانت حالتك طارئة فاتصل بالرقم 112 الآن.",
    "ru": "Мы отметили ваше сообщение как срочное, медицинская команда свяжется с вами как можно скорее; если состояние срочное, немедленно позвоните по номеру 112.",
}

# Yeni WhatsApp hastasına ilk otomatik mesaj: alındı bilgisi + aydınlatma metni bağlantısı.
ILK_MESAJ = {
    "tr": "Merhaba, mesajınızı aldık; koordinatörümüz en kısa sürede dönecek. Kişisel verilerinizin nasıl işlendiğini buradan okuyabilirsiniz: {link}",
    "en": "Hello, we have received your message; a coordinator will reply shortly. You can read how your personal data is processed here: {link}",
    "fr": "Bonjour, nous avons bien reçu votre message ; un coordinateur vous répondra rapidement. Le traitement de vos données personnelles est expliqué ici : {link}",
    "ar": "مرحبًا، استلمنا رسالتك وسيتواصل معك المنسق قريبًا. يمكنك قراءة كيفية معالجة بياناتك الشخصية هنا: {link}",
    "ru": "Здравствуйте! Мы получили ваше сообщение, координатор скоро ответит. О том, как обрабатываются ваши персональные данные: {link}",
}

TASLAK = {
    "fiyat": {
        "tr": "Merhaba, ilginiz için teşekkür ederiz. Fiyatlarımız kişiye özeldir ve doktor değerlendirmesinden sonra netleşir. İsterseniz online ön görüşme planlayalım; size uygun gün ve saati yazabilir misiniz?",
        "en": "Hello, thank you for your interest. Our prices are personalised and are confirmed after the doctor's assessment. Would you like to schedule an online pre-consultation? Please share a day and time that suit you.",
        "fr": "Bonjour, merci de votre intérêt. Nos tarifs sont personnalisés et sont confirmés après l'évaluation du médecin. Souhaitez-vous planifier une pré-consultation en ligne ? Indiquez-nous le jour et l'heure qui vous conviennent.",
        "ar": "مرحبًا، شكرًا لاهتمامك. أسعارنا تُحدَّد لكل شخص بعد تقييم الطبيب. هل ترغب في تحديد موعد لاستشارة أولية عبر الإنترنت؟ يرجى إرسال اليوم والوقت المناسبين لك.",
        "ru": "Здравствуйте, спасибо за интерес. Стоимость рассчитывается индивидуально после оценки врача. Хотите назначить предварительную онлайн-консультацию? Напишите, пожалуйста, удобные день и время.",
    },
    "randevu": {
        "tr": "Merhaba, randevu talebinizi aldık. Online veya yüz yüze görüşme için size uygun gün ve saat aralığını yazar mısınız? Koordinatörümüz takvimi kontrol edip onaylayacak.",
        "en": "Hello, we have received your appointment request. Could you share the days and times that suit you for an online or in-person consultation? Our coordinator will check the calendar and confirm.",
        "fr": "Bonjour, nous avons bien reçu votre demande de rendez-vous. Pourriez-vous indiquer les jours et horaires qui vous conviennent pour une consultation en ligne ou sur place ? Notre coordinateur vérifiera le planning et confirmera.",
        "ar": "مرحبًا، استلمنا طلب الموعد. هل يمكنك إرسال الأيام والأوقات المناسبة لك لاستشارة عبر الإنترنت أو حضوريًا؟ سيتحقق المنسق من الجدول ويؤكد الموعد.",
        "ru": "Здравствуйте, мы получили вашу заявку на запись. Напишите, пожалуйста, удобные дни и время для онлайн- или очной консультации. Координатор проверит расписание и подтвердит.",
    },
    "islem_bilgisi": {
        "tr": "Merhaba, sorunuz için teşekkürler. İşlemle ilgili genel bilgileri koordinatörümüz size iletecek; kişiye özel değerlendirmeyi doktorumuz konsültasyonda yapar. Hangi işlemle ilgilendiğinizi biraz daha anlatır mısınız?",
        "en": "Hello, thank you for your question. Our coordinator will send you general information about the procedure; a personal assessment is made by our doctor during the consultation. Could you tell us a little more about the procedure you are interested in?",
        "fr": "Bonjour, merci pour votre question. Notre coordinateur vous enverra des informations générales sur l'intervention ; l'évaluation personnalisée est faite par notre médecin lors de la consultation. Pouvez-vous nous en dire un peu plus sur l'intervention qui vous intéresse ?",
        "ar": "مرحبًا، شكرًا على سؤالك. سيرسل لك المنسق معلومات عامة عن الإجراء، أما التقييم الشخصي فيقوم به الطبيب أثناء الاستشارة. هل يمكنك إخبارنا بالمزيد عن الإجراء الذي يهمك؟",
        "ru": "Здравствуйте, спасибо за вопрос. Координатор пришлёт вам общую информацию о процедуре, а индивидуальную оценку проводит врач на консультации. Расскажите, пожалуйста, подробнее, какая процедура вас интересует?",
    },
    "fotograf_degerlendirme": {
        "tr": "Merhaba, fotoğraflarınızı doktor değerlendirmesi için gönderebilirsiniz; yalnız bu değerlendirme için kullanılır. Değerlendirme sonrası koordinatörümüz size dönüş yapacak.",
        "en": "Hello, you can send your photos for the doctor's assessment; they are used only for this assessment. Our coordinator will get back to you afterwards.",
        "fr": "Bonjour, vous pouvez envoyer vos photos pour l'évaluation du médecin ; elles servent uniquement à cette évaluation. Notre coordinateur reviendra vers vous ensuite.",
        "ar": "مرحبًا، يمكنك إرسال صورك لتقييمها من قبل الطبيب؛ تُستخدم الصور لهذا التقييم فقط. سيتواصل معك المنسق بعد ذلك.",
        "ru": "Здравствуйте, вы можете отправить фотографии для оценки врачом; они используются только для этой оценки. После этого координатор свяжется с вами.",
    },
    "ameliyat_sonrasi_sikayet": {
        "tr": "Geçmiş olsun, mesajınızı aldık ve bakım ekibimize ilettik. Hemşiremiz ya da doktorumuz sizinle en kısa sürede iletişime geçecek. Durumunuz kötüleşirse ya da acil bir durum olursa lütfen 112'yi arayın.",
        "en": "We have received your message and passed it to our care team. Our nurse or doctor will contact you shortly. If your condition gets worse or it is an emergency, please call 112.",
        "fr": "Nous avons bien reçu votre message et l'avons transmis à notre équipe soignante. Notre infirmière ou notre médecin vous contactera rapidement. Si votre état s'aggrave ou en cas d'urgence, appelez le 112.",
        "ar": "نتمنى لك السلامة. استلمنا رسالتك وأحلناها إلى فريق الرعاية، وسيتواصل معك الممرض أو الطبيب قريبًا. إذا ساءت حالتك أو كانت حالة طارئة فاتصل بالرقم 112.",
        "ru": "Мы получили ваше сообщение и передали его медицинской команде. Медсестра или врач скоро свяжется с вами. Если состояние ухудшится или ситуация срочная, позвоните по номеру 112.",
    },
    "diger": {
        "tr": "Merhaba, mesajınız için teşekkürler. Koordinatörümüz en kısa sürede size dönüş yapacak.",
        "en": "Hello, thank you for your message. Our coordinator will get back to you shortly.",
        "fr": "Bonjour, merci pour votre message. Notre coordinateur vous répondra rapidement.",
        "ar": "مرحبًا، شكرًا على رسالتك. سيتواصل معك المنسق قريبًا.",
        "ru": "Здравствуйте, спасибо за сообщение. Координатор скоро ответит вам.",
    },
}

# Meta'da önceden onaylatılması gereken şablonlar. Metnin kendisi Meta'da durur;
# burada yalnız adı ve personelin göreceği açıklama var.
SABLONLAR = {
    "yeniden_iletisim": "24 saat penceresi kapandığında: 'Size dönmek istiyoruz, uygun musunuz?'",
    "form_karsilama": "Formdan gelen kişiye ilk WhatsApp mesajı",
    "takip_1_gun": "Ameliyat sonrası 1. gün: nasılsınız, sorunuz var mı?",
    "takip_7_gun": "Ameliyat sonrası 7. gün: kontrol hatırlatması",
    "takip_30_gun": "Ameliyat sonrası 30. gün: memnuniyet ve kontrol",
    "randevu_hatirlatma": "Randevudan bir gün önce hatırlatma",
}
