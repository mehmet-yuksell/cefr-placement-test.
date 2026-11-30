# Vercel'de yayın: site + API tek projede

Uygulamanın tamamı tek bir Vercel projesinde çalışır. Kökteki `vercel.json` iki servis tanımlar (Vercel "Services",
beta):

- `web`: Next.js sitesi (`frontend/`)
- `api`: FastAPI (`vercel_app.py`)

`/api/*` istekleri doğrudan API'ye, geri kalan her şey siteye gider. Vercel kalıcı bir sunucu sağlamadığı için
veritabanı **Neon Postgres**, hız sınırı için Redis **Upstash** olur; ikisi de Vercel panelinden ücretsiz planla
eklenir.

> **Bilmen gerekenler**
> - Vercel'in ücretsiz Hobby planı yalnızca ticari olmayan kullanım içindir.
> - Neon'un ücretsiz planı boşta kalınca uykuya geçer; uzun bir aradan sonraki ilk istek birkaç saniye sürebilir.
> - Vercel, Neon ve Upstash yurt dışı hizmetlerdir. Bunu gizlilik metnindeki barındırma yer tutucusuna yaz ve
>   yayından önce metni bir hukukçuya kontrol ettir (`frontend/src/i18n/privacy.ts`).

## 1. Vercel'e giriş ve projeyi içe aktarma

1. https://vercel.com adresinde GitHub hesabınla oturum aç.
2. **Add New → Project** ile `cefr-placement-test.` deposunu içe aktar.
   - **Root Directory:** deponun kökü (boş bırak). Servisleri `vercel.json` tanımlar.
   - Framework ve derleme ayarlarına dokunma.
3. İlk dağıtımı başlatma ya da başarısız olmasına aldırma: önce aşağıdaki veritabanı ve ayarlar gerekiyor.

## 2. Veritabanı ve Redis

Proje sayfasında **Storage** sekmesinde:

1. **Neon** (Postgres):
   - **Create** ile ücretsiz planı seç; bölge olarak Türkiye'ye en yakın Frankfurt'u (`fra1`, `eu-central-1`) seç.
   - **Connect Project** ile bu projeye bağla. Vercel `DATABASE_URL` ve `DATABASE_URL_UNPOOLED` değişkenlerini
     kendisi ekler.
2. **Upstash for Redis** (önerilir):
   - Ücretsiz planı ve aynı bölgeyi seç, sonra projeye bağla. `KV_URL` ya da `REDIS_URL` eklenir.
   - Redis olmadan da çalışır; o zaman hız sınırı her sunucusuz örnekte ayrı tutulur ve daha zayıf olur.

Fonksiyonların da aynı bölgede çalışması için: **Settings → Functions → Function Region** ayarını Frankfurt
(`fra1`) yap.

## 3. Ortam değişkenleri

**Settings → Environment Variables** sayfasında, ortam olarak en azından **Production** seçili olsun:

| Ad | Değer |
|---|---|
| `PLACEMENT_ENVIRONMENT` | `production` |
| `PLACEMENT_SECRET_KEY` | 64 karakterlik rastgele bir değer (aşağıdaki komut) |
| `PLACEMENT_PROXY_HOPS` | `1` |
| `PLACEMENT_DATABASE_POOL_SIZE` | `2` |
| `PLACEMENT_ADMIN_PASSWORD` | yönetici sayfası için bir şifre (isteğe bağlı) |
| `GOOGLE_CLIENT_ID` | isteğe bağlı, README'deki "Google sign-in" adımlarıyla |

Gizli anahtarı kendi bilgisayarında üret:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

**`PLACEMENT_SECRET_KEY`'i bir şifre yöneticisine kaydet ve asla değiştirme.** Değişirse açık testler ve paylaşım
bağlantıları geçersiz olur, dönen kullanıcılar yeni kullanıcı sayılır.

## 4. Veritabanı tablolarını oluştur (bir kez)

Bunu kendi bilgisayarında, depo klasöründe yap. Neon'un **doğrudan** (pooler'sız) adresini kullan: Vercel'de
**Settings → Environment Variables → `DATABASE_URL_UNPOOLED`**, ya da Neon panelinde "Connection string".

PowerShell:

```powershell
$env:PLACEMENT_DATABASE_URL = "<DATABASE_URL_UNPOOLED değeri>"
.venv\Scripts\placement-api migrate
Remove-Item Env:PLACEMENT_DATABASE_URL
```

Bash:

```bash
PLACEMENT_DATABASE_URL="<DATABASE_URL_UNPOOLED değeri>" .venv/bin/placement-api migrate
```

`postgres://...` biçimindeki adres olduğu gibi kullanılabilir; uygulama sürücü adını kendisi ekler. Yeni bir sürüm
veritabanı göçü içeriyorsa bu komutu o sürümü yayına almadan önce yeniden çalıştır.

## 5. Yayına al

**Deployments → Redeploy** de, ya da `master` dalına yeni bir commit gönder: Vercel her gönderimde otomatik
dağıtır. Komut satırından da yapılabilir:

```bash
npx vercel login          # bir kez, kendi hesabınla
npx vercel link           # depoyu Vercel projesine bağla
npx vercel deploy --prod
```

Kontrol listesi (`https://<proje>.vercel.app`):
- Ana sayfa, "Teste başla", bir test, sonuç sayfası.
- `/api/meta` bir JSON döndürmeli.
- `/gizlilik` ve `/privacy`.

## 6. Alan adını bağla

1. **Settings → Domains** sayfasında `ornek.com` ve `www.ornek.com` alan adlarını ekle.
2. Vercel'in gösterdiği DNS kayıtlarını alan adını aldığın yerin panelinde ekle (genellikle kök alan adı için bir
   **A** kaydı, `www` için bir **CNAME**). Sertifikayı Vercel kendisi alır.
3. Google girişi kullanıyorsan Google Cloud Console'da yetkili JavaScript kaynaklarına `https://ornek.com` ekle.

Site, paylaşım önizlemelerinde ve doğrulama sayfasında projenin üretim alan adını kendiliğinden kullanır
(`VERCEL_PROJECT_PRODUCTION_URL`). Başka bir adres gerekiyorsa `PUBLIC_BASE_URL` ve `API_ORIGIN` ile değiştirilebilir.

## Sorun giderme

| Belirti | Bakılacak yer |
|---|---|
| Site açılıyor, "Sunucuya ulaşılamadı" diyor | **Deployments → (son dağıtım) → Logs**, `api` servisi; `DATABASE_URL` bağlı mı, tablolar oluşturuldu mu (adım 4)? |
| API "PLACEMENT_SECRET_KEY must be set in production" | Adım 3'teki değişken eksik ya da yanlış ortamda |
| Uzun aradan sonra ilk istek yavaş | Neon uykudan uyanıyor; ücretsiz planda beklenir |
