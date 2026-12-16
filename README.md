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
