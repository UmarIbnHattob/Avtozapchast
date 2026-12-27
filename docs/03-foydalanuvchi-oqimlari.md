# 3. Foydalanuvchi oqimlari

## 3.1. Asosiy oqim — so'rovdan yetkazishgacha

```
1. Murojaat keladi: sayt shakli / Telegram bot / telefon / Instagram
      (telefon va Instagram murojaatlarini menejer qo'lda kiritadi)
2. So'rov yaratiladi (raqam: Z-2026-000123) → menejerga Telegram xabari
3. Menejer qismni aniqlaydi: VIN bo'yicha original raqam → chet eldagi yetkazib beruvchilar (BAA, Xitoy, Rossiya va boshqalar)
4. Menejer javob tayyorlaydi: 1–3 variant (original / analog); har bir variantda qism narxi va chet eldan olib
   kelish (usul, muddat, narx) ALOHIDA. Bitta qism uchun bir nechta olib kelish usuli (masalan, avia 7–10 kun /
   avtokargo 15–21 kun) alohida variant sifatida beriladi. Oldindan to'lov: tovar summasi 50 mln so'mgacha 30%, undan oshsa 50%
5. Mijoz havolani oladi (SMS / Telegram) → har bir qism uchun bitta variantni (olib kelish usuli bilan) tanlaydi
   → buyurtma yaratiladi
6. Mijoz oldindan to'lov qiladi (buyurtma sahifasidagi statik QR orqali — Click / Payme / Uzum / bank ilovasi) va
   chek skrinshotini yuboradi → menejer pul tushganini tekshirib tasdiqlaydi (5.3-bo'lim, [05-texnik-arxitektura.md](05-texnik-arxitektura.md))
7. Menejer yetkazib beruvchiga buyurtma beradi → holatlar bo'yicha xabarlar
8. Qism O'zbekistonga keladi → qolgan to'lov → viloyatga jo'natiladi yoki olib ketiladi
9. Yakunlandi
```

## 3.2. VIN so'rov shakli

Loyiha egasining qarori (2026-12-27): so'rov **bitta qisqa sahifada** yuboriladi. Avvalgi 4 qadamli shakl bekor qilindi —
oddiy mijoz uzun shaklni to'ldirishga erinadi.

| Maydon | Mijoz nima yozadi | Majburiymi |
|---|---|---|
| Avtomobil | VIN **yoki** marka, model, yil — bitta maydonda, erkin matn | Ha (texpasport rasmi biriktirilsa — yo'q) |
| Qism | Nima kerakligi; bir nechta bo'lsa har biri yangi qatorda, soni bilan ("2 dona") | Ha |
| Telefon | Raqam | Ha |
| Qo'shimcha (yopiq bo'lim) | Texpasport rasmi, eski qism rasmi, ism, izoh | Yo'q |
| Rozilik | Shaxsiy ma'lumotlarni qayta ishlashga; ilgari rozilik bergan kirgan mijozga ko'rsatilmaydi | Ha |

VIN, marka, model, yil, soni va qism raqamini tizim matndan o'zi ajratadi (`apps/inquiries/parsing.py`, bot ham shundan
foydalanadi). Ajrata olmagan matn menejerga o'zicha ko'rinadi. Viloyat va yetkazish usuli buyurtmani tasdiqlashda so'raladi;
oldindan to'lov va bekor qilish shartlari ham o'sha sahifada ko'rsatiladi.

**Muhim:** kam uchraydigan qismda xato narxga tushadi, shuning uchun shaklda VIN kiritish **qattiq tavsiya** qilinadi
va texpasport rasmini yuklash oson bo'lishi kerak. Partsouq ham VIN qidiruvi ba'zi qismlarning mosligini
kafolatlamasligini ochiq yozadi [11] — menejer har doim qism raqamini qo'shimcha tekshiradi.

## 3.3. So'rov holatlari

| Holat | Ma'nosi |
|---|---|
| `yangi` | Murojaat keldi |
| `korib_chiqilmoqda` | Menejer qidiryapti |
| `aniqlik_kerak` | Mijozdan qo'shimcha ma'lumot (VIN, rasm) so'raldi |
| `narx_yuborildi` | Variantlar mijozga yuborildi |
| `qabul_qilindi` | Mijoz variant tanladi → buyurtmaga aylandi |
| `topilmadi` | Qism topilmadi |
| `rad_etildi` | Mijoz voz kechdi (sababi bilan — narx, muddat, boshqa) |

## 3.4. Buyurtma holatlari

| Holat | Kim o'zgartiradi | Mijozga xabar |
|---|---|---|
| `oldindan_tolov_kutilmoqda` | tizim | ha |
| `oldindan_tolov_qabul_qilindi` | menejer | ha |
| `chet_elda_buyurtma_berildi` | menejer | ha |
| `yolda` | menejer | ha |
| `bojxonada` | menejer | ha |
| `ozbekistonga_yetib_keldi` | menejer | ha |
| `viloyatga_jonatildi` / `olib_ketishga_tayyor` | menejer | ha |
| `yakunlandi` (to'liq to'langan va topshirilgan) | menejer | yo'q |
| `bekor_qilindi` | menejer / mijoz | ha |
| `qaytarildi` | menejer | ha |

### Ombordagi qismlar

Biznes egasi qarori (2026-12-28): tovar ba'zan omborda bo'ladi. Standart — buyurtma asosida.

- Qism shaklida **"Omborda bor"** belgisi. Katalogda yozuv va filtr chiqadi, qism sahifasida qisqa muddat ko'rinadi
  (Biznes sozlamalari → Muddat, standart 1–3 ish kuni).
- So'rovdagi raqam ombordagi qismga mos kelsa, menejerga aytiladi va variant "Omborda bor" usuli bilan to'ldiriladi.
  Bu usulda chet eldan yetkazish xarajati ham, narxi ham 0.
- Hamma qismi ombordan bo'lgan buyurtma oldindan to'lovdan keyin to'g'ridan-to'g'ri `viloyatga_jonatildi` yoki
  `olib_ketishga_tayyor` ga o'tadi. Bittasi ham chet eldan bo'lsa — odatdagi bosqichlar.
- Donasi hisoblanmaydi: qism tugasa, xodim belgini o'zi olib qo'yadi.

### Narx tarkibi: tovar + chet eldan olib kelish + viloyatga yetkazish

Biznes egasi qarori (2026-12-16): boshqa xalqaro saytlardagidek, **qism narxi va chet eldan olib kelish narxi
alohida summalar**. Olib kelish narxi tanlangan kargo / usulga bog'liq (avia, avtokargo, temir yo'l, dengiz,
kuryer-ekspress, boshqa). Viloyatga yetkazish (taksi / kuryer) ham **alohida** olinadi — narxini menejer
buyurtmada kiritadi.

```
variant summasi   = qism narxi × soni + olib kelish narxi (butun qator uchun)
buyurtma jami     = tovar summasi + chet eldan olib kelish + viloyatga yetkazish
```

- Menejer variantda: qism tannarxi, valyuta, ustama → qism narxi (olib kelishsiz); olib kelish usuli, muddati,
  ichki xarajati (kargo nima oladi; og'irlik kiritilsa — davlatning 1 kg narxi bo'yicha taklif) va mijozga
  olib kelish narxi (bo'sh qoldirilsa — xarajatga teng). Preview'da qism va olib kelish foydasi alohida ko'rinadi.
- Mijoz variant kartasida: turi, brend, raqam, qism narxi, olib kelish usuli + muddat + narxi, variant jami.
  Pastki panel: tovar / olib kelish / jami / oldindan to'lov.

### Oldindan to'lov qoidasi

Chegara va foiz **faqat tovar summasidan** (olib kelish va viloyatga yetkazishsiz) — biznes egasi qarori.

| Tovar summasi | Oldindan to'lov |
|---|---|
| 50 000 000 so'mgacha (50 000 000 ham shu yerga kiradi) | tovar summasining 30% |
| 50 000 000 so'mdan oshsa | tovar summasining 50% |

Chet eldan olib kelish va viloyatga yetkazish qolgan to'lov bilan to'lanadi. Sozlamalar (admin va menejer
panelidagi "Biznes sozlamalari"da egasi o'zgartiradi):
- "Chegarani tekshirishda olib kelish va viloyatga yetkazish ham qo'shiladi" (`threshold_includes_delivery`) — standart **o'chiq**;
- "Oldindan to'lov chet eldan olib kelishni ham qamraydi" (`advance_includes_shipping`) — standart **o'chiq**
  (yoqilsa foiz tovar + olib kelish summasidan olinadi; viloyatga yetkazish baribir kirmaydi).

### Menejer tasdig'i, boshqa foiz va "Boshqa summa"

Biznes egasi qoidasi (2026-12-27):

```
Mijoz variantni tanlab buyurtma beradi → "Menejer tasdig'i kutilmoqda" (to'lov hali so'ralmaydi)
   → menejer buyurtmani tekshirib tasdiqlaydi va foizni belgilaydi: 30%, 50%, 100% yoki istalgan 1–100%
   → mijozga aniq summa bilan xabar boradi → "Oldindan to'lov kutilmoqda"
```

- Foiz yuqoridagi sozlama bilan bir xil bazadan (standart — faqat tovar summasidan) olinadi, 100% bo'lsa ham.
- Mijoz to'lov yubormaguncha menejer foizni o'zgartira oladi; mijozga yangi summa haqida xabar boradi.
- Mijoz "Boshqa summa" orqali ko'proq to'lashi mumkin: eng kam oldindan to'lovdan buyurtma jamisigacha.
  Kam summa qabul qilinmaydi. Menejer belgilagan summa kattaroq bo'lsa, o'sha so'raladi.

### Muddat

Umumiy oraliq: **5–21 ish kuni**, **oldindan to'lov qabul qilingan kundan** hisoblanadi. Aniq muddat har bir
variantda (tanlangan olib kelish usuliga qarab) yoziladi; buyurtmada tanlangan variantlarning eng katta muddati olinadi.
Dam olish va **bayram kunlari ish kunlariga kirmaydi**. Sayt shu asosda taxminiy sana oralig'ini hisoblaydi.
Bayram kunlari ro'yxatini admin boshqaruv panelida yuritadi.

⚠️ Aniqlansin (dasturchi uchun): shanba ish kunimi yoki dam olish kunimi. Sozlamada belgilanadi.

### Mijoz voz kechsa (bekor qilish)

Oldindan to'lovdan keyin mijoz voz kechsa, oldindan to'lov **yo'lkira xarajatlari va 20% komissiya ushlab qolinib** qaytariladi.

```
qaytariladigan summa = oldindan to'lov − yo'lkira xarajatlari − (umumiy tovar summasi × 20%)
```

Misol (hisob-kitob namunasi): tovar summasi 10 000 000 so'm, oldindan to'lov 30% = 3 000 000 so'm,
yo'lkira 500 000 so'm → qaytariladi: 3 000 000 − 500 000 − 2 000 000 = **500 000 so'm**.

Komissiya **tovar summasidan** (olib kelish narxisiz). Mijoz olib kelish uchun ham oldindan to'lagan bo'lsa,
u "to'langan" summaga kiradi va formula o'zgarmaydi.

⚠️ Diqqat: 30% oldindan to'lovda komissiya (20%) va yo'lkira yig'indisi oldindan to'lovdan oshib ketishi mumkin.
Bunday holatda nima qilinishi (qaytarish 0 bo'ladimi yoki mijozdan qo'shimcha undiriladimi) biznes egasi bilan
aniqlansin. Hozircha tizimda qaytariladigan summa 0 dan kam bo'lmaydi, qo'shimcha undirish yo'q — bu **taxminiy qoida**.

## 3.5. Qaytarish oqimi

Biznes egasi tasdiqlagan qoida (2026-12-16). Qaytarish muddati: qism topshirilgan kundan **3 kalendar kuni ichida**
(ish kuni emas). Shanba ish kuni hisoblanmaydi (bu faqat olib kelish muddati hisobiga ta'sir qiladi).

| Holat | Qaror |
|---|---|
| Qism nuqsonli | Qaytarib olinadi, pul **to'liq** qaytariladi (qism narxi + shu qismning olib kelish ulushi*) |
| Menejer xatosi (noto'g'ri qism tanlangan) | Qaytarib olinadi, pul **to'liq** qaytariladi (komissiya 0%; qism narxi + olib kelish ulushi*) |
| Mijoz talabi bilan xato xarid qilingan qism | **20% komissiya** ushlab qolinib, qaytarib olinadi |

\* Sozlama "Nuqson yoki menejer xatosida olib kelish narxi ham qaytariladi" (`refund_shipping_on_defect`,
standart **yoqiq**). Olib kelish ulushi = qatordagi olib kelish narxi × qaytarilayotgan dona / qatordagi dona.
Mijoz xatosida olib kelish narxi **qaytarilmaydi**.

**20% komissiya buyurtmaning umumiy tovar summasidan** hisoblanadi (qaytarilayotgan qism narxidan emas;
yetkazish narxi kirmaydi). Qaytariladigan summa = qaytarilayotgan qism summasi − komissiya, lekin 0 dan kam emas.
Komissiya buyurtma bo'yicha **bir marta** ushlanadi: mijoz bir buyurtmadan bir necha qismni alohida-alohida
qaytarsa ham, jami ushlangan komissiya `tovar summasi × 20%` dan oshmaydi (oldingi qaytarishlarda ushlangani
ayirib tashlanadi; rad etilgan qaytarishlar hisobga olinmaydi).

Misol (buyurtma tovar summasi 10 000 000 so'm, komissiya 20% × 10 000 000 = 2 000 000 so'm):

| Qaytarilayotgan qism | Ushlanadigan komissiya | Qaytariladi |
|---|---|---|
| 2 000 000 so'm | 2 000 000 so'm | **0 so'm** |
| 5 000 000 so'm | 2 000 000 so'm | **3 000 000 so'm** |
| Avval 1 000 000 so'mlik qism (komissiya 1 000 000 ushlangan), keyin 5 000 000 so'mlik qism | 1 000 000 so'm (qolgan qismi) | **4 000 000 so'm** |

Qaytariladigan summa 0 bo'lsa (komissiya qism narxidan kam emas), mijoz so'rov yuborishdan oldin ogohlantiriladi
va buni alohida belgi bilan tasdiqlaydi. Qaytarish sahifasida har bir qism bo'yicha qaytariladigan summa oldindan
ko'rsatiladi.

```
Mijoz qaytarish so'rovini yuboradi (rasm bilan) → menejer sababni belgilaydi (nuqson / mijoz xatosi / menejer xatosi)
   → tizim qaytariladigan summani hisoblaydi (mijoz xatosida: 20% umumiy tovar summasidan, oldin ushlangani ayiriladi)
   → qism qabul qilinadi → pul qaytariladi → barcha qismlar qaytarilsa buyurtma `qaytarildi`
```

Sozlamalar (admin → Biznes sozlamalari): komissiya foizlari (mijoz xatosi 20%, menejer xatosi 0%),
"Qaytarish komissiyasi nimadan hisoblanadi" (standart — buyurtmaning umumiy tovar summasidan; zarur bo'lsa
"qaytarilayotgan qism narxidan" ga o'tkazish mumkin), qaytarish muddati (3 kun) va "ish kunlarida" belgisi (o'chiq).

⚠️ Javob berilmagan: qaytarish yetkazmasi xarajatini kim to'lashi, 20% qoidasining iste'molchilar huquqlarini
himoya qilish qonunchiligiga mosligi.

## 3.6. Yetkazish

12 ta viloyatga **tanish taksistlar yoki kuryerlar** orqali. Buyurtmada menejer kim orqali jo'natilganini
(haydovchi ismi, telefoni, avtomobil raqami — ixtiyoriy) va jo'natilgan vaqtni yozadi; mijozga xabar boradi.
Viloyatga yetkazish narxi **alohida** olinadi (biznes egasi javobi, 2026-12-16): menejer buyurtma sahifasida
kiritadi, buyurtma jami qayta hisoblanadi; oldindan to'lov o'zgarmaydi (u faqat tovar summasidan).

## 3.7. Garaj va katalog filtri

```
Mijoz saytga kiradi
   ├─ Garajda avtomobil tanlangan  → katalog va qidiruv faqat shu avtomobilga mos qismlarni ko'rsatadi
   │                                 (yuqorida: "Toyota Land Cruiser 200 uchun ko'rsatilmoqda · Barcha qismlar")
   └─ Avtomobil tanlanmagan        → barcha qismlar ko'rinadi
```

- Garaj **ixtiyoriy**: mijoz hech qachon avtomobil kiritishga majbur emas.
- Ro'yxatdan o'tmagan mijozda garaj faqat uning brauzerida saqlanadi (serverga yozilmaydi).
- Ro'yxatdan o'tgan mijozda garaj hisobiga bog'lanadi va boshqa qurilmada ham ko'rinadi.
- VIN so'rov shaklida garajdagi avtomobilni bir bosishda tanlash mumkin.

## 3.8. Ustaxonalar

Mijozlarning asosiy qismi — haydovchilar va ustaxonalar. Ustaxona uchun farqlar (2-bosqich):
- profilda "ustaxona" belgisi va nomi;
- bitta hisobdan turli mijoz avtomobillari uchun so'rov yuborish;
- so'rovlar va buyurtmalar tarixi;
- yo'lga qo'yilganda **kelishuv asosida** alohida narx (har bir ustaxona uchun chegirma foizi menejer tomonidan belgilanadi).
