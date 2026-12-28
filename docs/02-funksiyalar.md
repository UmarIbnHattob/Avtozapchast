# 2. Sayt funksiyalari

Belgilar: **MVP** — birinchi ishga tushirishda bo'lishi shart; **2-bosqich**, **3-bosqich** — keyinroq.
"Namuna" ustunida qaysi saytdan olingani yozilgan (tahlil: [01-bozor-va-raqobatchilar.md](01-bozor-va-raqobatchilar.md)).

## 2.0. Loyihaning asosiy shartlari (funksiyalar shularga moslangan)

1. **Asosan buyurtma asosida** — qism chet eldan olib kelinadi. Omborda bo'lsa, xodim "Omborda bor" belgisini qo'yadi.
2. **Qismlar kam uchraydigan** — mijoz ko'pincha qismni katalogdan topa olmaydi. Shuning uchun asosiy yo'l — **VIN so'rov**.
3. **Bitta menejer, telefondan ishlaydi** — barcha menejer funksiyalari telefonda qulay ishlashi shart. Eng tez ish joyi — **Telegram bot**.
4. **Oyiga taxminan 500 ta murojaat**, telefon, Telegram va Instagram orqali keladi. Sayt ularni **bitta ro'yxatga** yig'ishi kerak.
5. **Oldindan to'lov**: tovar summasi 50 000 000 so'mgacha — 30%, undan oshsa — 50%. Mijoz oldindan to'lov qilmaguncha qism buyurtma qilinmaydi.
6. **Olib kelish muddati** barcha davlatlar uchun bir xil ko'rsatiladi: **5–21 ish kuni**.
7. **Mijoz voz kechsa** oldindan to'lovdan yo'lkira xarajatlari va umumiy tovar summasining 20% i ushlab qolinib, qolgani qaytariladi.
8. **Yetkazib beruvchilar narxni xabar ko'rinishida beradi** — Excel import kerak emas; menejer narxni tez kiritadigan shakl kerak.
9. **Garaj ixtiyoriy**: mijoz avtomobilini tanlasa, katalog va qidiruv faqat mos qismlarni ko'rsatadi; tanlamasa — barcha qismlar.

## 2.1. Mijoz uchun (sayt)

| № | Funksiya | Bosqich | Namuna |
|---|---|---|---|
| 1 | Bosh sahifada asosiy tugma va shakl: **"Qismni topib beramiz"** — VIN va qism nomi | MVP | Exist, avtomega.uz |
| 2 | **VIN so'rov shakli**: avtomobil ma'lumoti → kerakli qismlar (eski qism rasmi bilan) → aloqa va viloyat → tasdiqlash | MVP | avtomega.uz |
| 3 | VIN bo'lmasa: tur (yengil / yuk) → marka → model → yil → dvigatel; texpasport rasmini yuklash | MVP | RockAuto |
| 4 | Bitta so'rovda bir nechta qism | MVP | avtomega.uz |
| 5 | So'rovga javob sahifasi (maxfiy havola): variantlar (original / analog), narx, taxminiy muddat, oldindan to'lov summasi | MVP | Exist, Emex |
| 6 | Mijoz variantni tanlaydi → buyurtma yaratiladi | MVP | — |
| 7 | Buyurtma holati sahifasi (ro'yxatdan o'tmasdan, buyurtma raqami va telefon orqali ham) | MVP | autozaparab.ru |
| 8 | **Yordamchi katalog**: ilgari olib kelingan qismlar namunalari — "bunday qismlarni olib kelamiz" (narx "taxminan" yoki "so'rov bo'yicha") | MVP (oddiy) | RockAuto, Autodoc |
| 9 | Qism raqami bo'yicha qidiruv: topilmasa, shu raqam bilan avtomatik so'rov shakli ochiladi | MVP | Exist |
| 10 | Kirish telefon raqami + SMS yoki Telegram orqali | MVP | — |
| 11 | To'rt tilda interfeys: o'zbek (lotin), o'zbek (kirill), rus, ingliz | MVP | Partsouq |
| 12 | Muddatni ochiq ko'rsatish: "5–21 ish kuni" va shu asosda taxminiy sana oralig'i | MVP | Megazip |
| 13 | Yetkazish (12 viloyat), oldindan to'lov, qaytarish va kafolat sahifalari | MVP | Amayama, Megazip |
| 14 | Telegram va Instagram havolalari, "Telegram orqali yozish" tugmasi | MVP | — |
| 15 | Oldindan to'lovni onlayn qilish (Payme, Click, Uzum) | 2-bosqich | — |
| 16 | **"Mening garajim"** (ixtiyoriy filtr): avtomobil(lar)ni saqlash; tanlangan avtomobil bo'yicha katalog va qidiruv filtrlanadi; "Barcha qismlar" tugmasi bilan filtr o'chiriladi. Ro'yxatdan o'tmagan mijozda garaj faqat brauzerida saqlanadi | MVP | Autodoc |
| 17 | **Ustaxonalar kabineti**: bir nechta mijoz avtomobili, so'rovlar tarixi, kelishuv asosidagi alohida narx (chegirma foizi) | 2-bosqich | AUTODOC PRO |
| 18 | Detal sxemalari | 3-bosqich | 7zap, Partsouq |

## 2.2. Menejer uchun (telefonga moslashgan panel + Telegram bot)

| № | Funksiya | Bosqich |
|---|---|---|
| 1 | **Barcha murojaatlar bitta ro'yxatda**: saytdan va botdan avtomatik; telefon va Instagram murojaatlarini menejer 1 daqiqada qo'lda qo'shadi (manba belgisi bilan) | MVP |
| 2 | Yangi so'rov kelganda Telegram xabari; bot ichidan so'rovni ochish | MVP |
| 3 | So'rovga javob: variantlar, yetkazib beruvchi (ichki), tannarx, valyuta, yetkazish xarajati, ustama → sotuv narxi avtomatik hisoblanadi | MVP |
| 4 | Oldindan to'lov summasi avtomatik hisoblanadi (50 mln so'mgacha 30%, undan oshsa 50%); menejer qabul qilinganini belgilaydi | MVP |
| 5 | Buyurtma holatini o'zgartirish → mijozga avtomatik xabar | MVP |
| 6 | Qaytarish: sababini tanlash (nuqson / mijoz xatosi), 20% komissiyani avtomatik hisoblash | MVP |
| 6a | Bekor qilish: mijoz voz kechsa, yo'lkira xarajati kiritiladi, 20% komissiya (umumiy tovar summasidan) va qaytariladigan summa avtomatik hisoblanadi | MVP |
| 6b | Bayram kunlari ro'yxatini yuritish (muddat hisobi uchun) | MVP |
| 6c | Ustaxonaga kelishilgan chegirma foizini belgilash | 2-bosqich |
| 7 | Yordamchi katalogga qism qo'shish (yakunlangan buyurtmadan bir tugma bilan) | MVP |
| 8 | Hisobotlar: murojaatlar soni (kanal bo'yicha), buyurtmaga aylanish foizi, foyda | 2-bosqich |
| 9 | Yetkazib beruvchilar ro'yxati va ishonchliligi; ularning xabaridagi narxni tez kiritish (nusxa olib qo'yish) | 2-bosqich |
| 10 | Valyuta kursi va narx qoidalari (davlat bo'yicha yetkazish xarajati) | 2-bosqich |
| 11 | Bir nechta menejer va rollar (admin / menejer) | 2-bosqich |
| 12 | **Avtomatik eslatmalar**: menejerga javobsiz so'rov, tasdiqlanmagan buyurtma va tekshirilmagan to'lov haqida; mijozga javob berilmagan narx haqida (ko'pi bilan 2 ta xabar). Vaqtlari — Biznes sozlamalari → Eslatmalar | Tayyor |
| 13 | **Yetkazib beruvchiga tayyor matn** (rus/ingliz): VIN, avtomobil, qismlar; mijozning ismi, telefoni va izohisiz | Tayyor |
| 14 | **Narx tarixi**: shu raqamga oldin berilgan narxlar va "Shu narxni olish" | Tayyor |
| 15 | **Tayyor savollar**: bitta bosishda, mijoz tilida (panel va bot). Ro'yxati — Yana → Tayyor savollar | Tayyor |

## 2.3. Telegram bot

| № | Funksiya | Bosqich |
|---|---|---|
| 1 | Mijoz: VIN (yoki texpasport rasmi) va qism nomini yuborish → so'rov yaratiladi | MVP |
| 2 | Mijoz: buyurtma holatini so'rash | MVP |
| 3 | Menejer: yangi so'rov va buyurtma xabarlari, tezkor tugmalar ("ko'rib chiqilmoqda", "narx yuborildi") | MVP |
| 4 | Mijozga holat o'zgarganda xabar | MVP |

## 2.4. MVP'ga kirmaydigan narsalar (ataylab)

- To'liq internet-do'kon (savatcha + darhol to'lov) — tovarlarning asosiy qismi buyurtma asosida kelgani uchun kerak emas; har bir buyurtma menejer orqali o'tadi.
- Yetkazib beruvchilar o'zi narx yuklaydigan marketpleys (Emex modeli).
- To'liq TecDoc integratsiyasi — litsenziya narxi aniq bo'lmaguncha ([05-texnik-arxitektura.md](05-texnik-arxitektura.md)).
- Instagram Direct xabarlarini avtomatik olish — ⚠️ Meta'ning rasmiy API ruxsatlari talab qilinadi, keyinroq ko'rib chiqiladi.
- Mobil ilova — sayt telefonga moslashgan bo'lsa yetarli.
