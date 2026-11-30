# Canlıya alma: tek sunucu + kendi alan adın

Bu rehber uygulamayı bir sunucuda, kendi alan adınla ve HTTPS ile yayına alır. Gereken her şey depoda:
`docker-compose.yml` (uygulama), `docker-compose.prod.yml` (üretim eki: HTTPS, gerçek sırlar zorunlu) ve
`deploy/Caddyfile` (sertifikayı Let's Encrypt'ten kendisi alıp yenileyen ön sunucu).

Aşağıda `ornek.com` yerine kendi alan adını, `SUNUCU_IP` yerine sunucunun IP adresini yaz.

## 0. Yayından önce

- **Gizlilik metni:** `frontend/src/i18n/privacy.ts` içindeki köşeli parantezli yer tutucuları doldur (veri
  sorumlusu, iletişim adresi, barındırma sağlayıcısı ve ülkesi, saklama süresi) ve metni bir hukukçuya kontrol
  ettir. Taslak hâliyle yayına alma.
- **Barındırma yeri:** sunucu yurt dışındaysa bu, KVKK açısından yurt dışına aktarım demektir; gizlilik metnine
  yaz. Türkiye'de bir sunucu bu konuyu sadeleştirir.

## 1. Sunucu

- Ubuntu 24.04 LTS, en az **2 vCPU / 4 GB RAM / 40 GB disk** (ön yüzün derlenmesi belleği zorlar; 2 GB'ta derleme
  yarıda kalabilir).
- Herhangi bir VPS sağlayıcısı olur. Sunucuya `root` ya da `sudo` yetkili bir kullanıcıyla SSH ile bağlanabilmen
  yeterli.

## 2. Alan adını sunucuya yönlendir (DNS)

Alan adını aldığın yerin DNS panelinde:

| Tür | Ad | Değer |
|---|---|---|
| A | `@` | `SUNUCU_IP` |
| A | `www` | `SUNUCU_IP` |

Cloudflare kullanıyorsan bu iki kayıtta turuncu bulutu kapat (**DNS only**). Açık kalırsa Caddy sertifika alamayabilir
ve bütün ziyaretçiler Cloudflare'in adresinden geliyormuş gibi görünür; hız sınırı herkesi tek kişi sayar.

Yayılmasını kontrol et (kendi bilgisayarında): `nslookup ornek.com` sunucunun IP'sini göstermeli. Bu birkaç dakika
ile birkaç saat sürebilir.

## 3. Sunucuyu hazırla

```bash
ssh root@SUNUCU_IP

apt update && apt -y upgrade
# Güvenlik duvarı: yalnızca SSH, HTTP ve HTTPS
ufw allow OpenSSH && ufw allow 80/tcp && ufw allow 443/tcp && ufw allow 443/udp && ufw --force enable
# Docker (resmî kurulum betiği)
curl -fsSL https://get.docker.com | sh
docker compose version   # "Docker Compose version v2..." görmelisin
```

## 4. Kodu indir

```bash
mkdir -p /opt && cd /opt
git clone -b master https://github.com/mehmet-yuksell/cefr-placement-test..git cefr
cd /opt/cefr
```

Depo gizliyse GitHub şifre yerine bir **erişim belirteci** (Settings → Developer settings → Personal access tokens,
yalnızca bu depoya okuma izni) ister. Belirteci kimseyle paylaşma.

## 5. Ayarlar: `.env`

```bash
cd /opt/cefr
cat > .env <<EOF
COMPOSE_FILE=docker-compose.yml:docker-compose.prod.yml
DOMAIN=ornek.com
PLACEMENT_SECRET_KEY=$(openssl rand -hex 32)
POSTGRES_PASSWORD=$(openssl rand -hex 24)
PLACEMENT_ADMIN_PASSWORD=$(openssl rand -hex 12)
GOOGLE_CLIENT_ID=
EOF
chmod 600 .env
cat .env   # yönetici şifresini buradan al ve bir şifre yöneticisine kaydet
```

- `COMPOSE_FILE` satırı sayesinde bundan sonra her komut otomatik olarak üretim ekiyle çalışır.
- `DOMAIN` başında `https://` olmadan yazılır.
- **`PLACEMENT_SECRET_KEY`'i asla değiştirme ve `.env`'i yedekle.** Anahtar değişirse açık testler ve paylaşım
  bağlantıları geçersiz olur, dönen kullanıcılar yeni kullanıcı sayılır.
- Google girişi isteğe bağlı: önce README'deki "Google sign-in" adımlarıyla bir istemci kimliği al (yetkili kaynak:
  `https://ornek.com`), sonra `GOOGLE_CLIENT_ID=` satırına yaz.
- Sırlardan biri eksikse üretim eki çalışmayı reddeder; geliştirme varsayılanları yayına çıkamaz.

## 6. Başlat

```bash
docker compose up -d --build     # ilk derleme 5-10 dakika sürebilir
docker compose ps                # db, redis, api, web "healthy", caddy "Up" olmalı
```

Tarayıcıda `https://ornek.com` açılmalı (`http://` ve `www.` otomatik olarak buraya yönlenir). Sertifika ilk açılışta
birkaç saniyede alınır.

Kontrol listesi:
- Ana sayfa, "Teste başla", bir test, sonuç sayfası.
- `https://ornek.com/gizlilik` ve `/privacy`.
- `https://ornek.com/admin` (yönetici şifresi `.env`'de).

## 7. Güncelleme (yeni sürüm)

```bash
cd /opt/cefr
git pull
docker compose up -d --build     # veritabanı göçleri "migrate" servisiyle kendiliğinden çalışır
```

## 8. Yedekleme

Veritabanını her gece yedekle ve yedeği sunucunun dışına da kopyala:

```bash
mkdir -p /opt/backups
crontab -e
# şu satırı ekle:
0 3 * * * cd /opt/cefr && docker compose exec -T db pg_dump -U placement placement | gzip > /opt/backups/placement-$(date +\%F).sql.gz && find /opt/backups -name '*.sql.gz' -mtime +14 -delete
```

`.env` dosyasını da güvenli bir yerde sakla (anahtar olmadan yedek tek başına işe yaramaz).

Geri yükleme (boş bir veritabanına):

```bash
gunzip -c /opt/backups/placement-2026-12-01.sql.gz | docker compose exec -T db psql -U placement placement
```

## 9. Sorun giderme

| Belirti | Bakılacak yer |
|---|---|
| Site açılmıyor, sertifika hatası | `docker compose logs caddy`; DNS sunucunun IP'sini gösteriyor mu, 80 ve 443 açık mı? |
| "Sunucuya ulaşılamadı" | `docker compose logs api web` |
| Başlarken "required variable ... is missing" | `.env`'de o satır eksik |
| Disk doluyor | `docker system prune` (eski imajları siler), `/opt/backups` |

Kayıtları canlı izlemek için: `docker compose logs -f api web caddy`.
