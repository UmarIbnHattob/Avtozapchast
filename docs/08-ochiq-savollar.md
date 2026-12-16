# 8. Savollar va javoblar (biznes egasi bilan)

Yangilangan: 2026-12-16.

## 8.1. Javob olingan savollar

| № | Savol | Javob (2026-12-16) |
|---|---|---|
| 1 | Yuridik shaxsmi yoki yakka tartibdagi tadbirkormi? | Hozircha **noma'lum**. Dastlabki ma'lumot — yuridik shaxs, lekin tasdiqlanmagan |
| 2 | Ombor bormi? | **Yo'q**. Faqat buyurtma asosida, qism chet eldan olib kelib beriladi |
| 3 | Qaysi davlatlardan olib kelinadi? | Qism bor barcha davlatlardan; asosan **BAA (Dubay), Xitoy, Rossiya** |
| 4 | O'zbekistondagi yetkazib beruvchilar | **Deyarli yo'q** — barchasi chetdan keladi |
| 5 | Oldindan to'lov | **30–50%** |
| 6 | Qaytarish qoidasi | Nuqsonli qism qaytarib olinadi; mijoz talabi bilan xato xarid qilingan qism **20% komissiya** ushlab qolinib qaytarib olinadi; menejer xatosida pul **to'liq** qaytariladi |
| 7 | Yetkazish hududi | Barcha **12 ta viloyat** |
| 8 | Asosiy mijozlar | **Haydovchilar va ustaxonalar** |
| 9 | Murojaat kanallari va soni | Telefon, Telegram, Instagram — oyiga taxminan **500 ta** |
| 10 | Eng ko'p so'raladigan qismlar va modellar | Ish jarayonida aniqlanadi (sayt hisobotlari orqali) |
| 11 | Menejerlar soni | Hozircha **1 ta**, telefondan javob beradi |
| 12 | Saytga qismlarni kim kiritadi | **Menejer va adminlar** |
| 13 | Nom va domen | Domen: **autozapchast.uz** (2026-12-16 da sotib olingan). Brend nomi hali yakunlanmagan ([09-nom-va-domen.md](09-nom-va-domen.md)) |
| 14 | Logotip | Sayt tuzilgandan keyin birga qilinadi |
| 15 | Har bir davlatdan olib kelish muddati | Alohida ko'rsatilmaydi. Barcha davlatlar uchun bir xil: **5–21 ish kuni** |
| 16 | Oldindan to'lov qachon 30%, qachon 50% | Tovar summasi **50 000 000 so'mgacha — 30%**, undan oshsa — **50%** |
| 17 | Mijoz voz kechsa, oldindan to'lov qaytariladimi | Qaytariladi, lekin **yo'lkira xarajatlari va 20% komissiya** ushlab qolinadi |
| 18 | Voz kechishdagi 20% nimadan | **Umumiy tovar summasidan** |
| 19 | Chet eldagi yetkazib beruvchilar narxni qanday beradi | **Xabar ko'rinishida** |
| 20 | Muddat qaysi kundan, bayramlar | **Oldindan to'lov qabul qilingan kundan**; bayram kunlari **chiqarib tashlanadi** |
| 21 | Qaytarish muddati | **3 kalendar kuni ichida** |
| 21a | Qaytarishdagi 20% nimadan | **Umumiy tovar summasidan** (qaytarilayotgan qism narxidan emas). Buyurtma bo'yicha bir marta ushlanadi |
| 21b | Menejer xatosi bo'lsa | Pul **to'liq** qaytariladi |
| 21c | Shanba ish kunimi | **Yo'q** (faqat dushanba–juma) |
| 22 | Yetkazish usuli | **Tanish taksistlar yoki kuryerlar** orqali |
| 23 | Ustaxonalarga alohida narx | Yo'lga qo'yilsa, **kelishuv asosida** |
| 24 | Katalog API byudjeti | Hali o'ylanmagan → MVP **API'siz** boshlanadi ([05-texnik-arxitektura.md](05-texnik-arxitektura.md) da oddiy tushuntirish bor) |
| 25 | Server | **Chet elda**. Shaxsiy ma'lumot minimal yig'iladi ([06-huquqiy-va-moliyaviy.md](06-huquqiy-va-moliyaviy.md)) |
| 26 | Garaj | **Ixtiyoriy filtr**: avtomobil tanlansa faqat mos qismlar, tanlanmasa barcha qismlar |
| — | Qo'shimcha | Qismlar asosan **chet el avtomobillari** uchun, Chevrolet uchun kam. Asosiy yo'nalish — O'zbekistonda **kam uchraydigan** qismlar |

## 8.2. Javob berilmagan kichik savollar

Ular ish boshlashga to'sqinlik qilmaydi: tizimda sozlama sifatida qoldiriladi va keyin to'ldiriladi.

1. 50 000 000 so'm chegarasidagi "tovar summasi"ga yetkazish narxi kiradimi?
2. Bekor qilishda ushlab qolinadigan summa oldindan to'lovdan oshib ketsa (30% oldindan to'lovda bo'lishi mumkin), mijozdan qo'shimcha undiriladimi? Hozircha: qaytariladigan summa 0, qo'shimcha undirilmaydi (taxminiy qoida).
3. Qaytarish: qaytarish yetkazmasini kim to'laydi? (Javob olingan: menejer xatosida pul to'liq qaytariladi; 20% umumiy tovar summasidan; 3 kun — kalendar kuni.)
4. Toshkent shahri va Qoraqalpog'iston Respublikasi yetkazish hududiga kiradimi?
5. Viloyatga yetkazish narxi qism narxiga qo'shiladimi yoki alohida olinadimi?
6. ~~Shanba ish kuni hisoblanadimi?~~ Javob olingan: **yo'q**.
7. Yuridik shakl (oferta uchun).

## 8.3. Ochiq savollar bo'yicha tizimdagi vaqtinchalik qarorlar

Barchasi admin paneldagi **Biznes sozlamalari** (`/admin/core/businesssettings/`) da o'zgartiriladi.

| № | Savol | Hozirgi qiymat (taxminiy) | Qayerda o'zgartiriladi |
|---|---|---|---|
| 1 | Chegaradagi "tovar summasi"ga yetkazish kiradimi | Kirmaydi | "Yetkazish narxi tovar summasiga qo'shiladi" belgisi |
| 2 | Ushlab qolinadigan summa oldindan to'lovdan oshsa | Qaytarish 0, qo'shimcha undirilmaydi; menejerga ogohlantirish chiqadi | Kod (biznes qarori kerak) |
| 3a | Menejer xatosida komissiya | **0% (to'liq qaytariladi) — biznes egasi tasdiqladi** | "Menejer xatosida qaytarish komissiyasi" |
| 3b | Qaytarishdagi 20% qaysi summadan | **Buyurtmaning umumiy tovar summasidan — biznes egasi tasdiqladi.** Buyurtma bo'yicha bir marta ushlanadi; qaytariladigan summa 0 dan kam emas | "Qaytarish komissiyasi nimadan hisoblanadi" (standart: umumiy tovar summasidan) |
| 3c | 3 kun kalendar yoki ish kuni | **Kalendar kuni — biznes egasi tasdiqladi** | "Qaytarish muddati ish kunlarida" belgisi (o'chiq) |
| 4 | Toshkent shahri va Qoraqalpog'iston | Ikkalasi ham ro'yxatda, faol | Admin → Viloyatlar |
| 5 | Viloyatga yetkazish narxi | Alohida maydon, menejer kiritadi (standart 0) | Buyurtma sahifasi (menejer paneli) |
| 6 | Shanba ish kunimi | **Yo'q (faqat dushanba–juma) — biznes egasi tasdiqladi** | "Shanba ish kuni" belgisi |
| 7 | Yuridik shakl | Oferta qoralama holatida | Admin → Sahifalar |
| — | Standart ustama (narx qoidasi bo'lmasa) | 0% — menejerga ogohlantirish chiqadi | "Standart ustama" yoki Admin → Narx qoidalari |
| — | Narx varianti amal qilish muddati | 7 kun | "Narx taklifi amal qiladi, kun" |
| — | Mijoz rasmlari o'chirilishi | So'rov/buyurtma yopilgandan 30 kun keyin | "Mijoz rasmlari o'chiriladi, kun" |
| — | Ramazon va Qurbon hayit, ko'chirilgan dam olish kunlari | Avtomatik qo'shilmaydi | Menejer paneli → Bayramlar |
| — | SMS provayder | Tanlanmagan (Telegram ishlaydi; SMS o'chiq) | `.env`: `SMS_BACKEND=eskiz` + kalitlar |
| — | Valyuta kursi manbasi | Menejer qo'lda kiritadi | "Kurslarni Markaziy bankdan avtomatik yangilash" belgisi |
