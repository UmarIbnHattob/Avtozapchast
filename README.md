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
| Ombor | Yo'q — faqat buyurtma asosida |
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
| — | [Manbalar](docs/manbalar.md) | Barcha havolalar |

## Repozitoriy tuzilmasi (reja)

```
zapchast-sayt/
├── README.md
├── CLAUDE.md            # Claude Code uchun loyiha qoidalari
├── docs/                # shu yo'riqnoma
├── design/              # dizayn variantlari (loyiha egasi qo'shadi)
├── backend/             # Django loyihasi
├── bot/                 # Telegram bot
```

## Ishga tushirish (deploy)

Hamma narsa Docker Compose orqali ishlaydi: `db` (PostgreSQL 16), `redis`, `web` (Django + Gunicorn),
`worker` va `beat` (Celery), `bot` (Telegram bot), `caddy` (HTTPS, statik fayllar), `backup` (kunlik zaxira).

### 1. Server

- Chet eldagi Linux server (masalan, Ubuntu 24.04), kamida 2 GB RAM, 20 GB disk.
- Docker o'rnatish: `curl -fsSL https://get.docker.com | sh`
- Faqat 22 (SSH), 80 va 443 portlari ochiq bo'lsin (masalan, `ufw allow 22,80,443/tcp && ufw allow 443/udp && ufw enable`).

### 2. DNS

Domen panelida ikkita `A` yozuv: `autozapchast.uz` va `www.autozapchast.uz` → server IP manzili.
DNS yangilangandan keyin Caddy Let's Encrypt sertifikatini o'zi oladi va yangilab turadi; `www` asosiy domenga yo'naltiriladi.

### 3. Kod va `.env`

```bash
git clone <repozitoriy> /opt/autozapchast && cd /opt/autozapchast
cp .env.example .env && nano .env
```

Albatta to'ldiring: `DJANGO_SECRET_KEY` (uzun tasodifiy satr: `python3 -c "import secrets; print(secrets.token_urlsafe(50))"`),
`POSTGRES_PASSWORD` (faqat harf va raqam), `DJANGO_DEBUG=0`, `SITE_URL=https://autozapchast.uz`,
`TELEGRAM_BOT_TOKEN`, `TELEGRAM_BOT_USERNAME`. Docker ichida `DATABASE_URL`, `REDIS_URL` avtomatik o'rnatiladi.

### 4. Telegram bot (BotFather)

1. Telegram'da @BotFather → `/newbot` → nom va username (masalan, `autozapchast_bot`).
2. Berilgan tokenni `.env` ga: `TELEGRAM_BOT_TOKEN=...`, username'ni (@ siz): `TELEGRAM_BOT_USERNAME=autozapchast_bot`.
3. Ixtiyoriy: `/setdescription`, `/setuserpic`. Buyruqlar ro'yxatini bot o'zi o'rnatadi.

Bot havolalari (sayt yaratadi): `https://t.me/<bot>?start=login_<token>` — saytga Telegram orqali kirish,
`?start=inq_<token>` — so'rov holati, `?start=ord_<token>` — buyurtma holati (chat mijozga bog'lanadi).

### 5. Ishga tushirish

```bash
docker compose up -d --build
docker compose ps                  # hammasi "running"/"healthy" bo'lishi kerak
docker compose logs -f web bot     # loglar
```

`web` birinchi ishga tushganda migratsiya, `compilemessages` va `collectstatic` ni o'zi bajaradi.

### 6. Boshlang'ich ma'lumotlar va hisoblar

```bash
# Ma'lumotnomalar: markalar va modellar, qism kategoriyalari, bayramlar (qayta ishga tushirish xavfsiz)
docker compose exec web python manage.py seed_reference
# Sahifalar (oferta, maxfiylik siyosati va h.k.)
docker compose exec web python manage.py seed_pages
# Admin va menejer (parol so'raladi). Telegram ID ni @userinfobot dan bilib oling
docker compose exec web python manage.py create_manager admin --admin
docker compose exec web python manage.py create_manager menejer --telegram-id 123456789
```

Keyin admin panelda (`/admin/`) **Biznes sozlamalari** (telefon, Telegram, to'lov ko'rsatmasi, ustama) ni to'ldiring.
Muhim: `seed_reference` faqat sanasi o'zgarmas bayramlarni qo'shadi — **Ramazon va Qurbon hayit** sanalari va hukumat
qarori bilan ko'chiriladigan dam olish kunlarini har yili admin panelda (Bayram kunlari) qo'lda qo'shing.

Menejer botda `/start` bosadi: yangi so'rovlar xabari va tezkor tugmalar shu chatga keladi; `/new` — ochiq so'rovlar, `/panel` — panel havolasi.

### 7. Yangilash

```bash
cd /opt/autozapchast && git pull
docker compose up -d --build
```

### 8. Zaxira nusxa va tiklash

`backup` xizmati har kuni (konteyner ishga tushgan vaqtdan boshlab 24 soatda bir) `./backups` papkasiga
`db-YYYY-MM-DD_HHMM.dump` (baza) va `media-....tar.gz` (ochiq rasmlar) yozadi; 14 kundan eskilari o'chiriladi
(`BACKUP_KEEP_DAYS`). `./backups` ni vaqti-vaqti bilan boshqa joyga (boshqa server yoki bulut) ko'chirib turing.
Mijozlarning shaxsiy rasmlari (texpasport) ataylab zaxiralanmaydi — ular muddat o'tgach baribir o'chiriladi.

Bazani tiklash:

```bash
docker compose stop web worker beat bot
docker compose exec -T db pg_restore --clean --if-exists --no-owner -U zapchast -d zapchast < backups/db-2026-12-16_0300.dump
docker compose start web worker beat bot
```

Media fayllarni tiklash:

```bash
docker compose run --rm --no-deps -v "$PWD/backups:/backups:ro" --entrypoint sh web \
  -c "tar -xzf /backups/media-2026-12-16_0300.tar.gz -C /app/data/media"
```

### Ishlab chiqish (lokal)

```bash
cd backend && python manage.py runserver      # sayt
python -m bot.main --check                    # repozitoriy ildizidan: bot sozlamalarini tekshirish
python -m bot.main                            # botni ishga tushirish (TELEGRAM_BOT_TOKEN kerak)
```

Tarjima satrlarini yig'ishda bot matnlari ham kirishi uchun `makemessages` ni **repozitoriy ildizidan** ishga tushiring:
`python backend/manage.py makemessages -l uz -l uz_Cyrl -l ru -l en --ignore=docs --ignore=design --ignore=backups`
(`backend/` dan ishga tushirilsa, `bot/` dagi satrlar tushib qoladi).
