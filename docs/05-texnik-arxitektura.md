# 5. Texnik arxitektura

## 5.1. Tavsiya etilgan texnologiyalar

Tanlov mezoni: Python ekotizimi (Django, Telegram bot), bitta dasturchi yoki kichik jamoa
qo'llab-quvvatlay oladigan oddiy tuzilma.

| Qatlam | Tanlov | Nima uchun |
|---|---|---|
| Backend va sayt | **Django 5.2 LTS** (shablonlar + HTMX) | Ko'p tillilik, uzoq muddatli qo'llab-quvvatlash; standart admin faqat adminlar uchun |
| Menejer paneli | Telefonga moslashgan alohida sahifalar (Django shablonlari) | Menejer telefondan ishlaydi — standart Django admin telefonda noqulay |
| Ma'lumotlar bazasi | **PostgreSQL** | Qism raqamlari bo'yicha tez qidiruv (`pg_trgm` kengaytmasi), to'liq matnli qidiruv |
| Fon vazifalari | **Celery + Redis** | Xabar yuborish, kursni yangilash |
| Telegram bot | **aiogram 3** | Mijoz so'rovlari; menejerning asosiy tezkor ish joyi |
| Fayllar (rasmlar) | S3-mos saqlash yoki server diski | Qism rasmlari; so'rovga ilova qilingan rasmlar (muddat o'tgach o'chiriladi) |
| Joylashtirish | Docker Compose, Linux server (**chet elda**) | Oddiy va takrorlanadigan o'rnatish |
| Tarjima | Django i18n + `django-modeltranslation` | Interfeys va qism nomlari 4 tilda |

⚠️ Tekshirilsin: kutubxona versiyalari loyiha boshlanadigan kuni rasmiy saytlarida qayta tekshirilsin.

### Yuklama (hisob-kitob)

Oyiga taxminan 500 ta murojaat — kuniga o'rtacha 17 ta atrofida. Bu kichik yuklama: boshlanishda bitta
o'rtacha Linux server yetarli bo'lishi kutiladi. ⚠️ Bu taxmin; sayt ishga tushgach haqiqiy trafik bo'yicha qayta baholansin.

### Menejer telefondan ishlaydi

- Barcha menejer sahifalari avval telefon ekrani uchun loyihalanadi (katta tugmalar, kam maydon, bir qo'lda ishlash).
- Eng ko'p bajariladigan amallar Telegram botda ham bo'ladi: yangi so'rovni ko'rish, holatni o'zgartirish, mijozga javob havolasini yuborish.
- Narxni hisoblash shakli: tannarx + valyuta + davlat → sotuv narxi va oldindan to'lov darhol chiqadi.

### O'zbek kirill alifbosi haqida

O'zbek lotin ↔ kirill o'girish asosan qoidaga bo'ysunadi, lekin istisnolari bor (masalan, "ts", "ye",
"yo" harf birikmalari va ruscha o'zlashgan so'zlar). Taklif: interfeys matnlari kirillda **qo'lda**
tarjima qilinadi; qism nomlari uchun avtomatik o'giruvchi + menejer tuzatishi.

## 5.2. Katalog ma'lumotlari qayerdan olinadi

### Bu nima va nega pul kerak (oddiy tilda)

Original katalog — avtomobil ishlab chiqaruvchisining qismlar bazasi: VIN kiritilsa, aynan shu avtomobilga
mos qismning zavod raqami chiqadi. Partsouq, 7zap kabi saytlarda bunday kataloglarni qo'lda ko'rish mumkin.
**Katalog API** esa shu bazani bizning saytga ulaydi: mijoz VIN kiritganda raqamlar avtomatik chiqadi.
Bu xizmat pullik, narxi provayder bilan kelishiladi.

**Qaror:** MVP **API'siz** boshlanadi (byudjet 0) — menejer ochiq kataloglarni qo'lda ishlatadi.
Murojaatlar ko'paygach, provayderlardan (Laximo va boshqalar) narx so'raladi va foydasi hisoblab ko'riladi.

Kam uchraydigan qismlar bilan ishlaganda eng muhim vazifa — **VIN bo'yicha to'g'ri original raqamni topish**.
Shuning uchun original kataloglarga kirish bu loyiha uchun odatdagi do'kondan ko'ra muhimroq. Uch yo'l bor:

| Yo'l | Nima beradi | Narx | Xulosa |
|---|---|---|---|
| **A. O'z katalogi** (har bir yakunlangan buyurtmadan) | Ilgari topilgan qismlar xotirasi | Mehnat | **MVP uchun** |
| **B. TecDoc** (TecAlliance) | Sanoat standarti bo'lgan aftermarket katalog: marka, model, dvigatel, qism guruhi, qism va ular orasidagi bog'lanishlar. SOAP yoki REST orqali; ma'lumotni o'z modelingizga moslashtirish kerak [36] | Ochiq qat'iy narx yo'q, har yili kelishiladi; ma'lumot hajmi va foydalanuvchilar soniga bog'liq [36] | 2–3-bosqich, narx so'ralgandan keyin |
| **C. Laximo** | 56 marka original kataloglari, 3500+ brend bo'yicha analoglar, VIN bo'yicha tanlash, API orqali ulanish [37] | Litsenziya so'rov bo'yicha [37] | 2-bosqichda birinchi nomzod — narx va chet el markalari qamrovi so'ralsin |

Qo'shimcha:
- MVP davrida menejer ichki ish uchun ochiq original kataloglardan (Partsouq, 7zap va hokazo) telefonda qo'lda foydalanadi. ⚠️ Ularning ma'lumotini avtomatik yig'ib saytga qo'yish — foydalanish shartlarini buzishi mumkin; qilinmasin.
- Internetda TecDoc ma'lumotini beruvchi norasmiy API'lar bor (masalan, Apify platformasida). ⚠️ Ularning litsenziya huquqi tasdiqlanmagan — tijorat loyihasida ishlatishdan oldin huquqiy tekshiruv kerak.
- Xitoy avtomobillari (BYD, Chery, Haval) bo'yicha katalog qamrovi har bir provayderda alohida tekshirilsin. Partsouq BYD katalogi ham VIN bo'yicha moslikni to'liq tasdiqlamasligini o'zi yozadi [11].

## 5.3. To'lov tizimlari

**Hozir (egasi qarori, 2026-12-16): statik QR orqali to'lov.** Onlayn to'lov integratsiyasi (merchant API) hozircha
qilinmaydi. To'lov Click / Payme / Uzum yoki bank ilovasining **statik QR kodi** orqali qabul qilinadi:

1. Ega yoki admin rekvizitlarni kiritadi: menejer paneli → "Yana" → "To'lov QR kodlari va kartalar" (yoki admin →
   "Payment QR codes", model `orders.PaymentQR`: nomi 4 tilda, ilova turi, QR rasmi — PNG/JPG/WEBP, ixtiyoriy;
   qabul qiluvchi, karta raqami, izoh, tartib, faol). QR rasmi yoki karta raqamidan kamida bittasi bo'lishi shart:
   faqat karta kiritilsa, mijozga nusxalanadigan karta raqami ko'rinadi (egasi qarori, 2026-12-27). Rasm ochiq `/media/` da
   (Caddy u yerda SVG uchun `sandbox` CSP qo'yadi).
2. To'lov kutilganda (oldindan to'lov tasdiqlanmagan — `advance_due`; qism yetib kelgan / jo'natilgan / olib
   ketishga tayyor — `balance_due`) mijozning buyurtma sahifasida **to'lov kartasi** chiqadi: aniq summa (nusxalash
   tugmasi — faqat raqamlar), izohga yoziladigan buyurtma raqami, faol QR kodlar (bosilsa kattalashadi, "QR ni
   saqlash" — telefonda galereyadan skanerlash uchun), qadamma-qadam yo'riqnoma va sozlamadagi to'lov ma'lumotlari.
3. Mijoz to'lab, **"To'ladim"** shaklini yuboradi: summa, qaysi ilova, chek skrinshoti (sozlama
   `payment_receipt_required`, standart — majburiy; yopiq saqlash joyida, nomi tasodifiy), izoh → `PaymentClaim`
   (holat "tasdiqlash kutilmoqda"). Cheklovlar: buyurtma + IP bo'yicha soatiga 6 ta, IP bo'yicha 20 ta; bir vaqtda
   3 tagacha kutilayotgan xabar; 10 daqiqa ichida aynan shu summa qayta yuborilsa — takroriy deb qabul qilinmaydi;
   summa qolgan qarz − kutilayotgan xabarlardan oshmaydi.
4. Menejerlarga Telegram xabari (summa, raqam, ilova, panel va chek havolalari); bosh sahifada "Tasdiqlanishi
   kerak bo'lgan to'lovlar" hisoblagichi, alohida ro'yxat va buyurtma sahifasida chek rasmi.
5. Menejer chekni va pul tushganini tekshiradi: **Tasdiqlash** — `record_payment` qoidalari bilan
   (yopiq buyurtma, ortiqcha to'lovdan himoya, qatorni qulflash) `Payment` (CONFIRMED) yoziladi: oldindan to'lov
   tasdiqlanmagan bo'lsa — "oldindan", aks holda — "qolgan"; usul — tanlangan ilova; summani chekka qarab tuzatish
   mumkin. Oldindan to'lov to'liq qoplansa, "oldindan to'lovni ham tasdiqlash" belgisi bilan `confirm_advance`
   ham bajariladi. **Rad etish** — sabab bilan. Ikkala holatda mijozga xabar (Telegram, bo'lmasa SMS).
6. **Tasdiqlanmagan xabar hech qayerda to'langan hisoblanmaydi** (`amount_paid`, `balance_due`, kabinet va
   menejer ro'yxati faqat CONFIRMED `Payment` ni sanaydi).
7. Cheklar shaxsiy ma'lumot: buyurtma yopilgandan `photo_retention_days` kun o'tgach `purge_expired_photos`
   ularni o'chiradi.

**Keyinroq (ehtimol):** oldindan to'lov va qolgan summani saytning o'zida onlayn qabul qilish:

| Provayder | Integratsiya | Izoh | Manba |
|---|---|---|---|
| **Payme** (Payme Business) | Merchant API — to'lov Payme shaklida, karta ma'lumoti serverimizga tushmaydi; Subscribe API — o'z shaklimiz | Summa tiyinda | [38], [35] |
| **Click** | SHOP API (mijoz Click ilovasidan to'laydi) va Merchant API; to'lov ikki bosqichli: tayyorlash + yakunlash | Ulanishda merchant_id, service_id, secret_key beriladi | [39], [40] |
| **Uzum Bank** | — | O'zbekistondagi eng keng tarqalgan uch provayderdan biri | [40] |

Tayyor ochiq kutubxona: `paytechuz` (Python) — Payme, Click, Uzum, Paynet, Octo uchun yagona interfeys, Django va FastAPI'ni qo'llaydi [41]. ⚠️ Kutubxona rasmiy emas; ishlatishdan oldin kodini ko'rib chiqish va test rejimida sinash kerak.

Ulanish tartibi: provayder biznesni tekshiradi, komissiyani kelishadi va test muhiti kalitlarini beradi [40].

## 5.4. Tizim tuzilmasi

```
             ┌──────────────┐        ┌───────────────┐
 Mijoz ─────►│  Django sayt │◄──────►│  PostgreSQL   │
 (brauzer)   │  (4 tilda)   │        └───────────────┘
             └──────┬───────┘
                    │                 ┌───────────────┐
 Menejer ──────────►│ Menejer paneli  │ Celery+Redis  │── xabarlar, kurs
                    │                 └───────────────┘
                    ▼
             ┌──────────────┐        ┌───────────────────────────┐
 Telegram ◄─►│  aiogram bot │        │ Tashqi: Payme, Click, Uzum │
             └──────────────┘        │ Katalog API (2-bosqich)    │
                                     │ SMS provayder              │
                                     └───────────────────────────┘
```

## 5.5. Xavfsizlik va sifat

- Maxfiy kalitlar faqat `.env` faylida; `.env` GitHub'ga yuklanmaydi (`.gitignore`).
- Repozitoriy **yopiq** (private) bo'lsin: unda yetkazib beruvchilar va narx qoidalari bo'ladi.
- Har kuni ma'lumotlar bazasi zaxira nusxasi.
- To'lov provayderlari so'rovlarida imzo/autentifikatsiya tekshiruvi majburiy.
- Qidiruv tezligi: qism raqami bo'yicha qidiruv 1 soniyadan tez bo'lishi maqsad qilinsin (Shopify maqolasida 5 soniyadan uzoq qidiruv mijoz yo'qotishiga olib kelishi aytilgan [42]).
