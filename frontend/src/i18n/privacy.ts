/*
 * TASLAK / DRAFT — KVKK aydınlatma metni taslağıdır; yayından önce bir hukukçu tarafından kontrol edilmelidir.
 * Köşeli parantez içindeki yer tutucular ([VERİ SORUMLUSU], [İLETİŞİM], [SAKLAMA SÜRESİ], ...) doldurulmalıdır.
 * Draft privacy notice under Turkish Law No. 6698 (KVKK); it needs legal review before publication, and every
 * bracketed placeholder must be filled in.
 *
 * Every factual statement here describes what the code does; keep them in step when the data model changes.
 */
import type { Lang } from "./core";

export interface PrivacySection {
  title: string;
  paragraphs?: string[];
  items?: string[];
}

export interface PrivacyContent {
  title: string;
  updated: string;
  intro: string;
  sections: PrivacySection[];
  other: { href: string; label: string };
  back: string;
}

export const PRIVACY_PATH: Record<Lang, string> = { tr: "/gizlilik", en: "/privacy" };

export const privacy: Record<Lang, PrivacyContent> = {
  tr: {
    title: "Gizlilik ve Kişisel Verilerin Korunması Aydınlatma Metni",
    updated: "Son güncelleme: [TARİH]",
    intro:
      "Bu metin, 6698 sayılı Kişisel Verilerin Korunması Kanunu (KVKK) madde 10 uyarınca, İngilizce seviye testini " +
      "kullanırken hangi verilerin işlendiğini açıklar. Testi çözmek için e-posta, ad veya hesap gerekmez.",
    sections: [
      {
        title: "1. Veri sorumlusu",
        paragraphs: ["[VERİ SORUMLUSUNUN ADI / UNVANI], [ADRES]. İletişim: [İLETİŞİM E-POSTA ADRESİ]."],
      },
      {
        title: "2. İşlenen veriler",
        items: [
          "Tarayıcı kimliği: Tarayıcınız ilk ziyarette rastgele bir kimlik üretir ve kendi yerel depolamasında " +
            "(localStorage) tutar. Sunucuda bu kimliğin kendisi değil, yalnızca gizli bir anahtarla hesaplanan " +
            "HMAC-SHA256 özeti saklanır.",
          "Google ile giriş (isteğe bağlı): Google'ın doğruladığı hesap kimliğiniz (sub) okunur ve yalnızca HMAC özeti " +
            "saklanır. Google'ın gönderdiği belirteçteki e-posta adresi, ad ve fotoğraf okunmaz ve saklanmaz; " +
            "belirtecin kendisi de saklanmaz.",
          "Test verileri: seçtiğiniz cevaplar ve doğru/yanlış bilgisi, her soru için yanıt süreleri (ilk yanıt süresi " +
            "dahil), dinleme kayıtlarının oynatılma sayısı, sonuç (seviye, puanlar), testin başlangıç, son etkinlik ve " +
            "bitiş zamanları, deneme numarası.",
          "Paylaşım bağlantısı (yalnızca siz oluşturursanız): rastgele bağlantı kimliği, oluşturulma ve geri alınma " +
            "zamanı.",
          "IP adresi: yalnızca kötüye kullanımı sınırlamak (hız sınırı) için en fazla 60 saniye tutulur; uygulama " +
            "günlüklerine yazılmaz. Günlüklerde istek kimliği, adres yolu, durum kodu, süre ve kullanıcı özetinin ilk " +
            "12 karakteri bulunur.",
          "Tarayıcınızda tutulanlar: rastgele tarayıcı kimliği, test oturumu belirteci ve dil tercihi. Bunlar " +
            "tarayıcınızdan çıkmaz; yalnızca istek sırasında sunucuya gönderilir.",
        ],
      },
      {
        title: "3. İşlemediğimiz veriler",
        items: [
          "E-posta adresi, ad-soyad, fotoğraf, telefon numarası veya Google profil bilgileri.",
          "Reklam veya analitik amaçlı takip verileri. Bu site çerez kullanmaz.",
        ],
      },
      {
        title: "4. İşleme amaçları",
        items: [
          "Testi sunmak, sonucunuzu hesaplamak ve göstermek.",
          "Yarım kalan testi kaldığınız yerden sürdürmenizi sağlamak.",
          "Testi tekrar çözdüğünüzde daha önce gördüğünüz soruları mümkün olduğunca tekrarlamamak.",
          "Soru kalitesini istatistiksel olarak iyileştirmek (takma adlı yanıt verileriyle kalibrasyon).",
          "Hizmetin güvenliğini sağlamak (hız sınırı).",
        ],
      },
      {
        title: "5. Hukuki sebepler",
        paragraphs: [
          "KVKK madde 5/2(c): talebiniz üzerine testin sunulması için gerekli olması; madde 5/2(f): hizmet güvenliği " +
            "ve soru kalitesinin iyileştirilmesi için veri sorumlusunun meşru menfaati. [HUKUKİ KONTROL GEREKİR]",
        ],
      },
      {
        title: "6. Aktarım",
        items: [
          "Veriler [BARINDIRMA SAĞLAYICISI, ÜLKE] üzerindeki sunucularda işlenir.",
          "Google ile giriş yalnızca «Google ile devam et» düğmesine tıkladığınızda devreye girer: Google'ın betiği " +
            "ancak o zaman yüklenir ve Google, giriş sırasında kendi gizlilik politikasına göre veri işler (yurt dışı " +
            "aktarım). Düğmeye tıklamazsanız Google'a hiçbir istek gönderilmez.",
          "Bir paylaşım bağlantısı oluşturursanız, bağlantıyı açan herkes yalnızca seviyeyi, ölçekli puanı, alan " +
            "bantlarını, test tarihini ve test sürümünü görür. Bağlantıyı istediğiniz zaman geri alabilirsiniz.",
          "Veriler başka kimseyle paylaşılmaz ve satılmaz.",
        ],
      },
      {
        title: "7. Saklama süresi",
        items: [
          "Test kayıtları [SAKLAMA SÜRESİ, örn. 24 ay] boyunca saklanır; ardından silinir veya anonim hâle getirilir.",
          "Hız sınırı kayıtları (IP adresi) en geç 60 saniyede kendiliğinden silinir.",
          "Tarayıcınızdaki veriler, tarayıcı verilerini temizlediğinizde silinir.",
        ],
      },
      {
        title: "8. Haklarınız",
        paragraphs: [
          "KVKK madde 11 uyarınca kişisel verilerinizin işlenip işlenmediğini öğrenme, bilgi talep etme, amacını " +
            "öğrenme, aktarıldığı üçüncü kişileri bilme, düzeltilmesini veya silinmesini isteme, itiraz etme ve zararın " +
            "giderilmesini talep etme haklarına sahipsiniz.",
          "Başvurularınızı [İLETİŞİM E-POSTA ADRESİ] adresine iletebilirsiniz. Kim olduğunuzu bilmediğimiz için, " +
            "kaydınızı bulabilmemiz amacıyla sizden test tarihini ve varsa paylaşım bağlantınızı isteyebiliriz.",
        ],
      },
    ],
    other: { href: "/privacy", label: "English version" },
    back: "Ana sayfaya dön",
  },
  en: {
    title: "Privacy Notice",
    updated: "Last updated: [DATE]",
    intro:
      "This notice explains, under Article 10 of the Turkish Personal Data Protection Law No. 6698 (KVKK), which " +
      "data is processed when you use the English placement test. No email, name or account is needed to take it.",
    sections: [
      {
        title: "1. Data controller",
        paragraphs: ["[NAME OF THE DATA CONTROLLER], [ADDRESS]. Contact: [CONTACT EMAIL ADDRESS]."],
      },
      {
        title: "2. Data we process",
        items: [
          "Browser id: on your first visit your browser creates a random id and keeps it in its local storage " +
            "(localStorage). The server never stores the id itself, only an HMAC-SHA256 hash of it computed with a " +
            "secret key.",
          "Google sign-in (optional): your account id (sub), as verified by Google, is read and only its HMAC hash is " +
            "stored. The email address, name and picture in Google's token are not read or stored, and neither is " +
            "the token itself.",
          "Test data: the answers you choose and whether they are correct, the time spent on each question " +
            "(including the time to the first answer), how often listening clips were played, the result (level, " +
            "scores), when the test started, was last active and finished, and the attempt number.",
          "Share link (only if you create one): a random link id and when it was created and revoked.",
          "IP address: kept for at most 60 seconds, only to limit abuse (rate limiting); it is not written to the " +
            "application logs. The logs contain a request id, the path, the status code, the duration and the " +
            "first 12 characters of the user hash.",
          "Kept in your browser: the random browser id, the test session token and your language preference. They " +
            "stay in your browser and are only sent to the server with requests.",
        ],
      },
      {
        title: "3. Data we do not process",
        items: [
          "Email address, name, photo, phone number or Google profile details.",
          "Tracking data for advertising or analytics. This site sets no cookies.",
        ],
      },
      {
        title: "4. Purposes",
        items: [
          "Running the test and calculating and showing your result.",
          "Letting you continue an unfinished test where you left off.",
          "Avoiding questions you have already seen when you retake the test.",
          "Improving question quality statistically (calibration with pseudonymous answer data).",
          "Keeping the service secure (rate limiting).",
        ],
      },
      {
        title: "5. Legal grounds",
        paragraphs: [
          "KVKK Article 5/2(c): necessary to provide the test you asked for; Article 5/2(f): the controller's " +
            "legitimate interest in service security and question quality. [NEEDS LEGAL REVIEW]",
        ],
      },
      {
        title: "6. Transfers",
        items: [
          "Data is processed on servers at [HOSTING PROVIDER, COUNTRY].",
          "Google sign-in only starts when you click “Continue with Google”: only then is Google's script loaded, " +
            "and Google processes data during sign-in under its own privacy policy (a transfer abroad). If you do " +
            "not click it, no request is sent to Google.",
          "If you create a share link, anyone who opens it sees only the level, scaled score, domain bands, test " +
            "date and test version. You can revoke the link at any time.",
          "Data is not shared with anyone else and is never sold.",
        ],
      },
      {
        title: "7. Retention",
        items: [
          "Test records are kept for [RETENTION PERIOD, e.g. 24 months] and then deleted or anonymised.",
          "Rate-limit records (IP addresses) expire on their own within 60 seconds.",
          "Data in your browser is deleted when you clear your browser data.",
        ],
      },
      {
        title: "8. Your rights",
        paragraphs: [
          "Under KVKK Article 11 you may learn whether your personal data is processed, request information about " +
            "it and its purpose, know the third parties it is transferred to, ask for it to be corrected or deleted, " +
            "object, and claim compensation for damage.",
          "Send requests to [CONTACT EMAIL ADDRESS]. As we do not know who you are, we may ask for the date of your " +
            "test and, if you have one, your share link so that we can find your record.",
        ],
      },
    ],
    other: { href: "/gizlilik", label: "Türkçe sürüm" },
    back: "Back to the home page",
  },
};
