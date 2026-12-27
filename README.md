# autozapchast.uz — chet el avtomobillari uchun ehtiyot qismlar sayti

O'zbekistonda **kam uchraydigan** ehtiyot qismlarni chet eldan (asosan BAA (Dubay), Xitoy, Rossiya)
**buyurtma asosida** olib kelib beruvchi xizmat sayti. Yengil va yuk avtomobillari.

Asosiy oqim — **VIN orqali so'rov**: mijoz avtomobil ma'lumoti va kerakli qismni yuboradi, menejer
qismni topib, narx va muddatni aytadi, mijoz oldindan to'lov qiladi, qism chet eldan olib kelinadi.
Katalog yordamchi vazifani bajaradi: ilgari olib kelingan va tez-tez so'raladigan qismlar namunalari.

> Hujjat holati: **3-versiya, 2026-12-16** — biznes egasining barcha javoblari asosida qayta ishlangan.
> Barcha raqam va faktlar manbaga bog'langan ([docs/manbalar.md](docs/manbalar.md)).
> "⚠️ Tekshirilsin" belgisi — taxminiy yoki mutaxassis bilan aniqlanishi kerak bo'lgan ma'lumot.

## Biznes haqida ma'lum faktlar

| Mavzu | Holat |
|---|---|
| Yo'nalish | Chet el avtomobillari (inomarka), O'zbekistonda kam uchraydigan qismlar. Chevrolet qismlari kam |
| Avtomobil turlari | Yengil va yuk avtomobillari |
| Ombor | Standart — buyurtma asosida; omborda bor qismlar "Omborda bor" belgisi bilan (2026-12-28) |
| Qayerdan olib kelinadi | Qism bor barcha davlatlardan; asosan BAA (Dubay), Xitoy, Rossiya |
| O'zbekistondagi yetkazib beruvchilar | Deyarli yo'q |
| Oldindan to'lov | Tovar summasi 50 000 000 so'mgacha — **30%**, undan oshsa — **50%** |
| Mijoz voz kechsa | Oldindan to'lovdan yo'lkira xarajatlari va **umumiy tovar summasining 20%** i ushlab qolinib, qolgani qaytariladi |
| Olib kelish muddati | Barcha davlatlar uchun bir xil: **5–21 ish kuni**, oldindan to'lov qabul qilingan kundan; bayram kunlari hisobga olinmaydi |
| Yetkazib beruvchilar narxi | Xabar ko'rinishida keladi — menejer qo'lda kiritadi |
| Qaytarish | **3 kun ichida**. Nuqsonli qism qaytarib olinadi; mijoz talabi bilan xato xarid qilingan qism 20% komissiya bilan qaytarib olinadi |
| Yetkazish | Barcha 12 ta viloyatga, tanish taksistlar yoki kuryerlar orqali |
| Mijozlar | Haydovchilar va ustaxonalar; ustaxonalarga kelishuv asosida alohida narx |
| Server | Chet elda |
| Garaj | Ixtiyoriy: mijoz avtomobilini tanlasa faqat mos qismlar, tanlamasa barcha qismlar ko'rinadi |
| Murojaat kanallari | Telefon, Telegram, Instagram — oyiga taxminan 500 ta murojaat |
| Jamoa | Hozircha bitta menejer, telefondan javob beradi; saytni menejer va adminlar to'ldiradi |
| Yuridik shakl | Hozircha noma'lum |
| Domen | **autozapchast.uz** (2026-12-16 da sotib olingan) |
| Brend nomi, logotip | Hali yakunlanmagan — birga tanlanadi |

## Texnik qarorlar

| Mavzu | Qaror |
|---|---|
| Ish modeli | VIN so'rov (asosiy) + yordamchi katalog |
| Tillar | O'zbek (lotin), O'zbek (kirill), rus, ingliz |
| Valyuta | So'm |
| Menejer ish joyi | **Telefon** — boshqaruv paneli va Telegram bot telefonga moslashgan bo'lishi shart |
| Texnologiya | Django 5.2 LTS, PostgreSQL, Celery + Redis, aiogram 3 |
| Dizayn | Variantlarni loyiha egasi Claude Code ga alohida beradi |

## Hujjatlar

| № | Fayl | Mazmuni |
|---|---|---|
| 1 | [Bozor va raqobatchilar](docs/01-bozor-va-raqobatchilar.md) | Bozor, eng yaxshi saytlar tahlili, ulardan nima olamiz |
| 2 | [Funksiyalar](docs/02-funksiyalar.md) | Sayt imkoniyatlari: MVP va keyingi bosqichlar |
| 3 | [Foydalanuvchi oqimlari](docs/03-foydalanuvchi-oqimlari.md) | So'rov, oldindan to'lov, olib kelish, yetkazish, qaytarish |
| 4 | [Ma'lumotlar modeli](docs/04-malumotlar-modeli.md) | Jadvallar va qoidalar |
| 5 | [Texnik arxitektura](docs/05-texnik-arxitektura.md) | Texnologiyalar, kataloglar API, to'lov, Telegram |
| 6 | [Huquqiy va moliyaviy talablar](docs/06-huquqiy-va-moliyaviy.md) | Shaxsiy ma'lumotlar, fiskal chek, oferta, qaytarish |
| 7 | [Yo'l xaritasi](docs/07-yol-xaritasi.md) | Bosqichlar va GitHub vazifalari |
| 8 | [Ochiq savollar](docs/08-ochiq-savollar.md) | Javoblar va hali ochiq savollar |
| 9 | [Nom va domen](docs/09-nom-va-domen.md) | Tanlangan domen va keyingi qadamlar |
| 10 | [AI yordamchi xarajatlari](docs/10-ai-yordamchi-xarajatlar.md) | Arzon va bepul modellar taqqoslash, tavsiya |
| — | [Manbalar](docs/manbalar.md) | Barcha havolalar |

## Repozitoriy tuzilmasi

```
├── README.md, CLAUDE.md
├── docs/                    # yo'riqnoma (bozor, funksiyalar, oqimlar, model, arxitektura, huquq)
├── design/                  # dizayn variantlari (loyiha egasi qo'shadi)
├── backend/                 # Django loyihasi
│   ├── config/              # sozlamalar, URL, Celery
│   ├── apps/
│   │   ├── core/            # biznes sozlamalari (BusinessSettings), bayramlar, viloyatlar, yordamchi funksiyalar
│   │   ├── accounts/        # xodimlar (admin, menejer)
│   │   ├── vehicles/        # tur → marka → model → modifikatsiya
│   │   ├── catalog/         # qismlar katalogi, analoglar, moslik
│   │   ├── suppliers/       # yetkazib beruvchilar, kurslar, narx qoidalari, narx formulasi
│   │   ├── customers/       # mijozlar, garaj, telefon/Telegram orqali kirish
│   │   ├── inquiries/       # so'rovlar (VIN so'rov), narx variantlari
│   │   ├── orders/          # buyurtma, to'lov, jo'natish, bekor qilish, qaytarish
│   │   ├── notifications/   # Telegram/SMS xabarlari, Celery vazifalari
│   │   ├── pages/           # bosh sahifa, ma'lumot va huquqiy sahifalar, SEO
│   │   ├── manager/         # telefon uchun menejer paneli (/manager/)
│   │   ├── mobile/          # PWA: manifest, service worker, oflayn sahifa, .well-known
│   │   └── telegram_app/    # Telegram Mini App (/tg/): initData tekshiruvi, Telegram ichida avtomatik kirish
│   ├── templates/, static/, locale/ (uz, uz_Cyrl, ru, en)
├── bot/                     # Telegram bot (aiogram 3)
├── mobile/                  # Android/iOS ilovalari (Capacitor): customer/, manager/ — mobile/README.md
├── scripts/                 # ikonka yaratish, o'lchamlar auditi
├── docker/, Dockerfile, docker-compose.yml, Caddyfile
└── .github/workflows/       # Android APK yig'ish
```

### Asosiy manzillar

| Manzil | Nima |
|---|---|
| `/` | Bosh sahifa (o'zbek lotin; `/uz-cyrl/`, `/ru/`, `/en/` — boshqa tillar) |
| `/sorov/` | So'rov shakli: bitta sahifa, uchta maydon (avtomobil yoki VIN, qism, telefon) |
| `/sorov/<maxfiy-kod>/` | So'rov holati va narx variantlarini tanlash |
| `/buyurtma/`, `/buyurtma/<maxfiy-kod>/` | Buyurtmani topish va holati |
| `/katalog/` | Yordamchi katalog va qidiruv |
| `/kirish/`, `/kabinet/`, `/garaj/` | Kirish (Telegram yoki SMS kod), kabinet, garaj |
| `/tg/` | Telegram Mini App kirish nuqtasi (bot menyusi / "🛒 Ilovani ochish" tugmasi ochadi) |
| `/manager/` | Menejer paneli (telefon uchun) |
| `/manager/boshqaruv/` | Shu panel ichidagi boshqaruv bo'limlari (katalog, narx qoidalari, sahifalar ...) — "Yana" menyusidan ochiladi. Eski `/admin/` manzili shu yerga yo'naltiriladi |

### Testlar

```bash
cd backend && python -m pytest apps
```

## Ishga tushirish (deploy)

Hamma narsa Docker Compose orqali ishlaydi: `db` (PostgreSQL 16), `redis`, `web` (Django + Gunicorn),
`worker` va `beat` (Celery), `bot` (Telegram bot), `caddy` (HTTPS, statik fayllar), `backup` (kunlik zaxira).

### 1. Server

Tez yo'l (yangi Ubuntu server, bitta yoki bir nechta sayt): `git clone https://github.com/UmarIbnHattob/Avtozapchast.git /opt/autozapchast && bash /opt/autozapchast/deploy/bootstrap.sh`.
Skript devor, Docker, umumiy proksi (2a-bo'lim), tasodifiy kalitlar bilan `.env` va saytni o'zi tayyorlaydi; keyin 6-bo'limga o'ting.

- Chet eldagi Linux server (masalan, Ubuntu 24.04), kamida 2 GB RAM, 20 GB disk.
- Docker o'rnatish: `curl -fsSL https://get.docker.com | sh`
- Faqat 22 (SSH), 80 va 443 portlari ochiq bo'lsin (masalan, `ufw allow 22,80,443/tcp && ufw allow 443/udp && ufw enable`).

### 2. DNS

Domen panelida ikkita `A` yozuv: `autozapchast.uz` va `www.autozapchast.uz` → server IP manzili.
DNS yangilangandan keyin Caddy Let's Encrypt sertifikatini o'zi oladi va yangilab turadi; `www` asosiy domenga yo'naltiriladi.

`AAAA` (IPv6) yozuv **qo'shmang**. Docker IPv6 ulanishlarda mijozning haqiqiy IP manzilini yashiradi — hamma IPv6
mijozlar bitta manzildan kelgandek ko'rinadi va urinishlar cheklovi (rate limit) ularni birga sanaydi. Tekshirish:
`dig +short autozapchast.uz A` → server IP, `dig +short autozapchast.uz AAAA` → bo'sh.

### 2a. Bir serverda bir nechta sayt (umumiy proksi)

Server faqat shu sayt uchun bo'lsa — bu bo'limni o'tkazib yuboring (sayt o'z Caddy'si bilan 80/443 ni o'zi oladi).

Bir serverda bir nechta sayt bo'lsa, 80/443 portlarni faqat bitta **umumiy proksi** (`edge`) egallaydi. U HTTPS
sertifikatlarini oladi va so'rovni domen bo'yicha kerakli saytga uzatadi. Har bir sayt — alohida Docker Compose
loyihasi: o'z bazasi, Redis'i, tarmog'i va volume'lari bilan. Saytlar bir-birining bazasini ko'rmaydi; umumiy `edge`
tarmog'ida har saytning faqat old eshigi (`<nom>-front`) ko'rinadi.

```
internet ─► edge (Caddy, 80/443, TLS) ─┬─► autozapchast-front ─► web, worker, db, redis… (autozapchast tarmog'i)
                                       ├─► sayt2-front ─► … (sayt2 tarmog'i)
                                       └─► sayt3-front ─► … (sayt3 tarmog'i)
```

1. Umumiy proksi (bir marta):
   ```bash
   mkdir -p /opt/edge && cp -r /opt/autozapchast/deploy/edge/. /opt/edge/
   nano /opt/edge/Caddyfile            # email qatorini oching (Let's Encrypt ogohlantirishlari uchun)
   cd /opt/edge && docker compose up -d
   ```
2. Shu sayt `.env` ida (3-bo'lim) qo'shimcha qatorlarni oching:
   ```
   COMPOSE_FILE=docker-compose.yml:docker-compose.edge.yml
   GUNICORN_WORKERS=2
   CELERY_CONCURRENCY=1
   ```
   Shunda saytning ichki Caddy'si port ochmaydi, `edge` tarmog'iga `autozapchast-front` nomi bilan ulanadi va
   mijozning haqiqiy IP manzili va `https` belgisini proksidan qabul qiladi. Qolgan buyruqlar (`docker compose up -d`
   va h.k.) o'zgarmaydi.
3. Boshqa sayt qo'shish: `/opt/edge/sites/_namuna.caddy.example` dan nusxa oling (`<nom>.caddy`), domen va
   `<nom>-front:80` ni yozing, so'ng `cd /opt/edge && docker compose restart caddy`. Boshqa saytning compose faylida
   ham `ports:` bo'lmasligi va old xizmati `edge` tarmog'iga `<nom>-front` taxallusi bilan ulanishi kerak.

Muhim: saytlarning compose fayllarida `ports:` ochmang (faqat `edge` ochadi). Docker portlari `ufw` ni chetlab
o'tadi — ochilgan port internetga ham ochiq bo'ladi. Xotira: bitta sayt (2 worker bilan) taxminan 400 MB ishlatadi,
8 GB serverda 3 sayt bemalol sig'adi.

### 3. Kod va `.env`

```bash
git clone <repozitoriy> /opt/autozapchast && cd /opt/autozapchast
cp .env.example .env && nano .env
```

Albatta to'ldiring: `DJANGO_SECRET_KEY` (uzun tasodifiy satr: `python3 -c "import secrets; print(secrets.token_urlsafe(50))"`),
`POSTGRES_PASSWORD` (faqat harf va raqam), `DJANGO_DEBUG=0`, `SITE_URL=https://autozapchast.uz`,
`TELEGRAM_BOT_TOKEN`, `TELEGRAM_BOT_USERNAME`. Docker ichida `DATABASE_URL`, `REDIS_URL` avtomatik o'rnatiladi
(`.env` dagi `DATABASE_URL`/`REDIS_URL` faqat lokal ishlab chiqish uchun — pastga qarang).

`DJANGO_DEBUG=0` da `DJANGO_SECRET_KEY` bo'sh, `change-me` yoki 32 belgidan qisqa bo'lsa sayt, worker va bot
**ishga tushmaydi** (ataylab: ma'lum kalit bilan sessiya va CSRF imzolarini soxtalashtirish mumkin).

**SMS (Eskiz.uz).** Telegram'siz mijozlar uchun kirish kodi va holat xabarlari SMS orqali ketadi:
`SMS_BACKEND=eskiz`, `ESKIZ_EMAIL`, `ESKIZ_PASSWORD`, `ESKIZ_FROM` (Eskiz kabinetidan) ni yozing va admin panelda
**Biznes sozlamalari → "SMS yuborish"** ni yoqing. Sozlanmasa: `DEBUG=0` da SMS-kod bilan kirish "hozircha mavjud emas"
(503) deydi (Telegram orqali kirish ishlaydi), Telegram'siz mijozlar holat xabarlarini olmaydi — menejer qo'ng'iroq qiladi
(bot menejerga "xabar yetkazilmadi, qo'ng'iroq qiling" deb aytadi).

### 4. Telegram bot (BotFather)

1. Telegram'da @BotFather → `/newbot` → nom va username (masalan, `autozapchast_bot`).
2. Berilgan tokenni `.env` ga: `TELEGRAM_BOT_TOKEN=...`, username'ni (@ siz): `TELEGRAM_BOT_USERNAME=autozapchast_bot`.
3. Ixtiyoriy: `/setdescription`, `/setuserpic`. Buyruqlar ro'yxatini bot o'zi o'rnatadi.

Bot havolalari (sayt yaratadi): `https://t.me/<bot>?start=login_<token>` — saytga Telegram orqali kirish,
`?start=inq_<token>` — so'rov holati, `?start=ord_<token>` — buyurtma holati.

Xavfsizlik qoidalari:
- Telegram akkaunti mijoz yozuviga **faqat tasdiqlangan kontakt** (botdagi "📱 Raqamni ulashish" tugmasi — telefonni
  Telegram o'zi tasdiqlaydi) orqali bog'lanadi. Qo'lda yozilgan telefon hech qachon bog'lamaydi.
- `inq_`/`ord_` havolasi chatni mijozga bog'lamaydi — chat faqat **shu** so'rov/buyurtma xabarlarini oladi.
- Saytga Telegram orqali kirish: kontakt ulashilgach bot bir martalik 6 xonali kod beradi, u sayt sahifasida kiritiladi
  (begona odam yuborgan kirish havolasini bosgan mijozning hisobiga hujumchi kira olmaydi). Bot xabarida domen va
  "o'zingiz ochmagan bo'lsangiz ulashmang" ogohlantirishi bor.

### 4a. Telegram Mini App (sayt Telegram ichida)

**Nima bu.** Mijoz botdagi **"🛒 Ilovani ochish"** tugmasini yoki chat yonidagi menyu tugmasini bosadi — butun sayt
(katalog, so'rov yuborish, buyurtma holati, kabinet, garaj) Telegram ichida ochiladi. Ranglar Telegram mavzusiga
(yorug'/qorong'i) moslashadi, brend to'q sariq tugmalari saqlanadi; Telegram'ning "Orqaga" tugmasi, tebranish,
t.me havolalari Telegram ichida, tashqi havolalar brauzerda ochiladi. Til birinchi ochilishda mijoz/bot tilidan yoki
Telegram tilidan (uz/ru/en) tanlanadi, sarlavhadagi til almashtirgich ishlaydi.

**Kirish.** Telegram har ochilishda imzolangan `initData` beradi; server uni bot tokeni bilan tekshiradi
(`TELEGRAM_INITDATA_MAX_AGE`, standart 24 soat). Telegram akkaunti mijozga **tasdiqlangan kontakt** orqali bog'langan
bo'lsa — mijoz avtomatik kiradi (kod kerak emas). Bog'lanmagan bo'lsa sayt kirmasdan ishlayveradi; kabinet kabi
sahifalarda "Raqamni ulashish" qadami chiqadi: maxfiylik siyosatiga rozilik → Telegram'ning raqam ulashish oynasi →
raqam botga tasdiqlangan kontakt sifatida keladi → bot mijozni bog'laydi → Mini App o'zi kiritadi. Qo'lda yozilgan
telefon hech qachon Telegram'ni bog'lamaydi (avvalgi xavfsizlik qoidasi o'zgarmaydi).

**Sozlash (BotFather).** Mini App faqat **HTTPS domen** bilan ishlaydi (localhost yoki IP emas).

1. `.env` da `SITE_URL=https://autozapchast.uz` bo'lsa, `MINI_APP_URL` avtomatik `https://autozapchast.uz/tg/` bo'ladi
   (boshqa manzil kerak bo'lsa `MINI_APP_URL=...` yozing). Bot va `web` ni qayta ishga tushiring:
   `docker compose up -d --build`. Bot ishga tushganda menyu tugmasini o'zi o'rnatadi (`setChatMenuButton`), `/start`
   va `/app` xabarlarida "🛒 Ilovani ochish" tugmasi chiqadi. Tekshirish: `docker compose exec bot python -m bot.main --check`
   ("Mini App: https://..." deb yozadi).
2. @BotFather → `/mybots` → bot → **Bot Settings → Configure Mini App → Enable Mini App** va manzilni kiriting:
   `https://autozapchast.uz/tg/` (bot profilida "Open App" tugmasi va `https://t.me/<bot>?startapp` havolasi uchun).
   Ixtiyoriy: `/newapp` — alohida nomli Mini App (`https://t.me/<bot>/<nom>` havolasi), manzil yana `.../tg/`.
3. Menyu tugmasini qo'lda o'rnatish ham mumkin (bot buni o'zi qiladi): BotFather → bot → **Bot Settings → Menu Button**.

**Lokal sinov.** Telegram `http://localhost` ni ochmaydi. Sinash uchun vaqtinchalik HTTPS tunnel ishlating, masalan
[Cloudflare Tunnel](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/do-more-with-tunnels/trycloudflare/):
`cloudflared tunnel --url http://localhost:8000` (yoki `ngrok http 8000`). Berilgan `https://....trycloudflare.com`
manzilini `.env` ga yozing: `SITE_URL=https://....trycloudflare.com`, `DJANGO_ALLOWED_HOSTS=...trycloudflare.com,localhost`,
`DJANGO_CSRF_TRUSTED_ORIGINS=https://....trycloudflare.com`, so'ng sayt va botni qayta ishga tushiring. Telegram Web
(web.telegram.org) uchun sessiya cookie'lari `SameSite=None; Secure` bo'lishi kerak — bu faqat `DJANGO_DEBUG=0` (HTTPS)
rejimida yoqiladi; telefon ilovalarida DEBUG rejimida ham ishlaydi.

**Cheklovlar.** Telegram Web (brauzerdagi web.telegram.org) Mini App'ni iframe ichida ochadi: uchinchi tomon
cookie'larini bloklaydigan brauzerlarda (Safari, Brave, "uchinchi tomon cookie'larini bloklash" yoqilgan Chrome)
kirish saqlanmasligi mumkin — sayt ko'rish va so'rov yuborish ishlaydi. Telefon va kompyuter Telegram ilovalarida
bunday cheklov yo'q. Mijoz sahifalari faqat Telegram domenlari ichida iframe'ga olinadi (CSP `frame-ancestors`),
`/manager/` va `/admin/` hech qachon iframe'da ochilmaydi.

### 5. Ishga tushirish

```bash
docker compose up -d --build
docker compose ps                  # hammasi "healthy" bo'lishi kerak (web, worker, beat, bot da healthcheck bor)
docker compose logs -f web bot     # loglar
```

`web` birinchi ishga tushganda migratsiya, `compilemessages` va `collectstatic` ni o'zi bajaradi.
Healthcheck'lar: `web` — port ochiq; `worker` — `celery inspect ping`; `beat` — jarayon va Redis; `bot` — polling
sikli har 30 soniyada yangilaydigan fayl (`python -m bot.main --health`). Biror xizmat "unhealthy"/"restarting" bo'lsa —
`docker compose logs <xizmat>`.

Yuklash chegarasi: Caddy so'rov tanasini 220 MB gacha qabul qiladi (shakldagi 21 ta rasm × 10 MB) — `UPLOAD_MAX_IMAGE_MB`
o'zgartirilsa, `docker/caddy/site.caddy` dagi `max_size` ni ham moslang. Undan katta so'rovga 4 tilda tushunarli 413 sahifa ko'rsatiladi.

### 6. Boshlang'ich ma'lumotlar va hisoblar

```bash
# Ma'lumotnomalar: markalar va modellar, qism kategoriyalari daraxti, bayramlar (qayta ishga tushirish xavfsiz)
docker compose exec web python manage.py seed_reference
# Kategoriyalar daraxtini alohida yangilash (nomlar va kalit so'zlar slug bo'yicha; --keep-edits — admin tahrirlari qoladi)
docker compose exec web python manage.py seed_categories
# Katalogga 10 ta namunaviy qism (4 tilda, rasmi bilan); bazada bor qismga tegmaydi
docker compose exec web python manage.py seed_sample_parts
# Eski qism rasmlarini bir xil o'lcham va logoga keltirish (yangilanishda fonda o'zi ham bajariladi)
docker compose exec web python manage.py rebuild_part_images --missing
# Sahifalar (oferta, maxfiylik siyosati va h.k.)
docker compose exec web python manage.py seed_pages
# Sayt egasi hisobi (parol so'raladi). 123456789 o'rniga o'zingizning Telegram ID raqamingiz
docker compose exec web python manage.py create_manager <login> --owner --telegram-id 123456789
```

Qism rasmlariga sayt logosi avtomatik qo'yiladi (`backend/apps/catalog/assets/watermark.png`); asl rasm logosiz
saqlanadi. Menejerlar uchun yo'riqnoma: `docs/11-tovar-qoshish-yoriqnomasi.md`.

**Xodimlar va rollar.** Sayt egasi (owner) — bitta, bu siz. Adminlar va menejerlarni **faqat ega** qo'shadi:
menejer panelida (`/manager/`) → **Menyu → Xodimlar → ＋ Xodim qo'shish** (ism, login, rol, Telegram ID; vaqtinchalik
parol avtomatik yaratiladi va **bir marta** ko'rsatiladi — nusxa olib xodimga bering). Shu sahifada ega rolni
o'zgartiradi, parolni yangilaydi va kirishni bloklaydi/qaytaradi (hisob va tarix o'chirilmaydi).

| Rol | Nima qila oladi |
|---|---|
| Ega (owner) | Hammasi + xodimlarni qo'shish, rolini o'zgartirish, bloklash. Yagona superuser |
| Administrator va menejer | Huquqlari **bir xil** (2026-12-28): so'rovlar, buyurtmalar, to'lovlar, katalog, biznes sozlamalari, to'lov kartalari, yetkazib beruvchilar, narx qoidalari, mijozlar, sahifalar ("Admins" guruhi). Xodimlarni ko'rmaydi va boshqara olmaydi |

To'lov kartasi, QR kod yoki to'lov ko'rsatmalari o'zgarsa, **egaga Telegramda xabar boradi** (kim, eski → yangi qiymat).
Buning uchun Xodimlar bo'limida eganing Telegram ID'si kiritilgan bo'lishi shart.

**Telegram ID nima?** Har bir Telegram akkauntining doimiy raqami (masalan, `123456789`; @username emas, telefon
raqami ham emas). Bilish uchun: Telegram'da **@userinfobot** ni oching va `/start` bosing — bot "Id: 123456789"
deb javob beradi. Telegram ID yangi so'rovlar haqida xabar olish va botdagi tezkor tugmalar (so'rov holatini
o'zgartirish) uchun kerak. Xodim bot bilan bir marta `/start` qilgan bo'lishi kerak — aks holda bot unga yoza olmaydi.

Egalikni boshqa hisobga o'tkazish (eski ega admin bo'ladi):
`docker compose exec web python manage.py create_manager <yangi-login> --owner --transfer-owner`.
Parolni unutgan ega: `docker compose exec web python manage.py create_manager <login> --owner` (yangi parol so'raladi).

Keyin menejer panelida **Menyu → Biznes sozlamalari** (standart ustama, oldindan to'lov, komissiyalar, muddatlar,
telefon, Telegram, to'lov ko'rsatmasi) ni to'ldiring. Hamma sozlamalar shu sahifada.
Muhim: `seed_reference` faqat sanasi o'zgarmas bayramlarni (joriy va keyingi yil) qo'shadi. Keyingi yillar uchun
Celery beat har yili **1-dekabrda** keyingi yil bayramlarini o'zi qo'shadi (`seed_next_year_holidays`; qo'lda:
`seed_reference --only holidays --year 2028`). **Ramazon va Qurbon hayit** sanalari va hukumat qarori bilan
ko'chiriladigan dam olish kunlarini har yili admin panelda (Bayram kunlari) qo'lda qo'shing — aks holda
"5–21 ish kuni" muddati bayramlarni ish kuni deb hisoblaydi.

Shaxsiy rasmlar: yopilgan so'rov/buyurtma rasmlari `photo_retention_days` (Biznes sozlamalari) kundan keyin, yopilmay
qolgan (harakatsiz) so'rov rasmlari esa oxirgi o'zgarishdan shu muddatning 3 barobaridan keyin avtomatik o'chiriladi.
`seed_pages` maxfiylik siyosatiga shu muddatlarni yozadi; sozlama o'zgarsa `seed_pages --force` (yoki matnni adminda tahrirlang).

Menejer botda `/start` bosadi: yangi so'rovlar xabari va tezkor tugmalar shu chatga keladi; `/new` — ochiq so'rovlar, `/panel` — panel havolasi.

### 7. Yangilash

```bash
cd /opt/autozapchast && git pull
docker compose up -d --build
```

Caddy sozlamasi (`docker/caddy/`, `Caddyfile`) o'zgargan bo'lsa: `docker compose up -d --force-recreate caddy` — oddiy `up -d`
eski faylni ko'rib turaveradi. Rasm o'lchamlari o'zgargan bo'lsa: `docker compose exec web python manage.py rebuild_part_images --missing`.

**Tezlik uchun nima qilingan** (o'zgartirganda buzib qo'ymang; testlar: `apps/core/tests/test_performance.py`):
CSS/JS `collectstatic` da siqiladi (`apps/core/storage.py`) va brotli bilan beriladi; xeshlangan fayllar 1 yil keshlanadi; shrift —
bitta o'zgaruvchan fayl; kategoriya bo'laklari keshda (qism yoki kategoriya saqlansa darhol yangilanadi, `QuerySet.update()` bilan
o'zgartirilsa — 5 daqiqagacha); har bir Gunicorn worker mijoz qabul qilishdan oldin "isitiladi" (`backend/gunicorn.conf.py`); ochiq sahifalar
havolaga olib borilganda oldindan yuklanadi (`includes/speculation_rules.html`).

### 8. Zaxira nusxa va tiklash

`backup` xizmati konteyner ishga tushganda va har kuni `BACKUP_AT` da (standart 03:00, Toshkent vaqti) `./backups` papkasiga
`db-YYYY-MM-DD_HHMM.dump` (baza) va `media-....tar.gz` (ochiq rasmlar) yozadi; 14 kundan eskilari o'chiriladi
(`BACKUP_KEEP_DAYS`). Mijozlarning shaxsiy rasmlari (texpasport) ataylab zaxiralanmaydi — ular muddat o'tgach baribir o'chiriladi.

⚠️ Zaxirada mijozlarning shaxsiy ma'lumotlari (telefon, ism, manzil) bor va u **shifrlanmagan holda shu serverda** turadi —
server yo'qolsa, zaxira ham yo'qoladi. **Har kuni** shifrlab boshqa joyga ko'chiring, masalan (cron, server egasi):

```bash
# GPG bilan shifrlash va boshqa serverga yuborish (kalit va manzilni o'zingiz sozlang)
gpg --batch --yes --recipient you@example.com --encrypt backups/db-$(date +%F)_*.dump
rsync -a backups/*.gpg backup-user@boshqa-server:/backups/autozapchast/
```

Bazani tiklash:

```bash
docker compose stop web worker beat bot
# .env dagi POSTGRES_USER / POSTGRES_DB qiymatlari ishlatiladi (konteyner ichidagi o'zgaruvchilar)
docker compose exec -T db sh -c 'pg_restore --clean --if-exists --no-owner -U "$POSTGRES_USER" -d "$POSTGRES_DB"' \
  < backups/db-2026-12-16_0300.dump
docker compose start web worker beat bot
```

Media fayllarni tiklash:

```bash
docker compose run --rm --no-deps -v "$PWD/backups:/backups:ro" --entrypoint sh web \
  -c "tar -xzf /backups/media-2026-12-16_0300.tar.gz -C /app/data/media"
```

### AI yordamchi (hozircha o'chiq)

Menejer narx varianti shaklida yetkazib beruvchi xabarini joylaydi → "Ajratish" → nomzodni tanlaydi → shakl to'ldiriladi
(raqam, brend, tannarx, valyuta, muddat, tur). Hech narsa avtomatik saqlanmaydi. Bu **bepul qoidalar** asosida ishlaydi.

AI (OpenAI-mos: OpenAI, Gemini, DeepSeek, OpenRouter, Groq, Cloudflare) faqat `.env` da `AI_ENABLED=1`,
`AI_BASE_URL`, `AI_API_KEY`, `AI_MODEL` berilganda va qoidalar natijasi ishonchsiz bo'lganda chaqiriladi.
Oylik chegara: `AI_MONTHLY_BUDGET_USD` (standart $5), kunlik limit: `AI_DAILY_LIMIT`. Xarajat hisobi uchun
`AI_PRICE_INPUT_PER_M` / `AI_PRICE_OUTPUT_PER_M` (1M token narxi, USD). AI'ga mijozning shaxsiy ma'lumoti
yuborilmaydi. Xarajatni xodimlar "Biznes sozlamalari → AI chaqiruvlari va xarajati" sahifasida ko'radi.
Batafsil: [docs/10-ai-yordamchi-xarajatlar.md](docs/10-ai-yordamchi-xarajatlar.md).

### Shaxsiy kompyuterda ishga tushirish (domensiz)

Domen yoki server tayyor bo'lmasa ham saytni o'z kompyuteringizda to'liq ko'rish mumkin (sayt, menejer paneli,
Celery va Telegram bot). Bot `polling` rejimida ishlaydi — domen kerak emas.

1. [Docker Desktop](https://www.docker.com/products/docker-desktop/) ni o'rnating (Windows, macOS yoki Linux).
2. Repozitoriyni yuklab oling va `.env.example` dan nusxa olib `.env` yarating. To'ldirish shart bo'lganlar:
   `POSTGRES_PASSWORD` (istalgan parol), `DJANGO_SECRET_KEY` (kamida 50 belgili tasodifiy qator),
   `TELEGRAM_BOT_TOKEN` va `TELEGRAM_BOT_USERNAME` (bot ishlashi uchun).
3. Ishga tushiring:

```bash
docker compose -f docker-compose.yml -f docker-compose.local.yml up -d --build
```

4. Boshlang'ich ma'lumotlar va egasi hisobi:

```bash
docker compose -f docker-compose.yml -f docker-compose.local.yml exec web python manage.py seed_reference
```

```bash
docker compose -f docker-compose.yml -f docker-compose.local.yml exec web python manage.py seed_pages
```

```bash
docker compose -f docker-compose.yml -f docker-compose.local.yml exec web python manage.py create_manager <login> --owner --telegram-id 123456789
```

Adminlar va menejerlarni keyin panelda qo'shasiz (yuqoridagi "Xodimlar va rollar" bo'limiga qarang).

5. Sayt: http://localhost:8000 · Menejer paneli: http://localhost:8000/manager/

Bu rejimda HTTPS (Caddy) va zaxira nusxa xizmati ishlamaydi. Telegram xabarlaridagi havolalar `localhost` ga
olib boradi — ular faqat shu kompyuterda ochiladi.

### Ishlab chiqish (lokal)

Lokal ishlab chiqishda `.env` dagi manzillarni `localhost` ga o'zgartiring (`.env.example` dagi `db`/`redis` — Docker
ichidagi nomlar): `DATABASE_URL=postgres://zapchast:zapchast@localhost:5432/zapchast`,
`REDIS_URL=redis://localhost:6379/0`, `CACHE_URL=redis://localhost:6379/1`, `DJANGO_DEBUG=1`.

```bash
cd backend && python manage.py runserver      # sayt
python -m bot.main --check                    # repozitoriy ildizidan: bot sozlamalarini tekshirish
python -m bot.main                            # botni ishga tushirish (TELEGRAM_BOT_TOKEN kerak)
```

Tarjima satrlarini yig'ishda bot matnlari ham kirishi uchun `makemessages` ni **repozitoriy ildizidan** ishga tushiring:
`python backend/manage.py makemessages -l uz -l uz_Cyrl -l ru -l en --ignore=docs --ignore=design --ignore=backups`
(`backend/` dan ishga tushirilsa, `bot/` dagi satrlar tushib qoladi).
