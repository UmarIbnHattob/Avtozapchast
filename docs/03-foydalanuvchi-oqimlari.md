# 3. Foydalanuvchi oqimlari

## 3.1. Asosiy oqim — so'rovdan yetkazishgacha

```
1. Murojaat keladi: sayt shakli / Telegram bot / telefon / Instagram
      (telefon va Instagram murojaatlarini menejer qo'lda kiritadi)
2. So'rov yaratiladi (raqam: Z-2026-000123) → menejerga Telegram xabari
3. Menejer qismni aniqlaydi: VIN bo'yicha original raqam → chet eldagi yetkazib beruvchilar (BAA, Xitoy, Rossiya va boshqalar)
4. Menejer javob tayyorlaydi: 1–3 variant (original / analog), narx, muddat (5–21 ish kuni), oldindan to'lov (50 mln so'mgacha 30%, undan oshsa 50%)
5. Mijoz havolani oladi (SMS / Telegram) → variantni tanlaydi → buyurtma yaratiladi
6. Mijoz oldindan to'lov qiladi → menejer tasdiqlaydi
7. Menejer yetkazib beruvchiga buyurtma beradi → holatlar bo'yicha xabarlar
8. Qism O'zbekistonga keladi → qolgan to'lov → viloyatga jo'natiladi yoki olib ketiladi
9. Yakunlandi
```

## 3.2. VIN so'rov shakli

Namuna: avtomega.uz dagi 4 qadamli shakl va Exist dagi "menejerga tanlash so'rovi".

| Qadam | Mijoz nima qiladi | Majburiy maydonlar |
|---|---|---|
| 1. Avtomobil | VIN kiritadi **yoki** tur, marka, model, yil, dvigatelni tanlaydi. Texpasport rasmini yuklashi mumkin | VIN yoki marka + model |
| 2. Qismlar | Bir yoki bir nechta qism: nomi, soni, izoh, eski qism rasmi, ma'lum bo'lsa qism raqami | Kamida bitta qism nomi |
| 3. Aloqa | Ism, telefon, viloyat, qulay aloqa usuli (qo'ng'iroq / Telegram), mijoz turi (haydovchi / ustaxona) | Telefon, viloyat |
| 4. Tasdiqlash | Ma'lumotlarni ko'radi; oldindan to'lov va bekor qilish shartlari haqida ogohlantirish; shaxsiy ma'lumotlarga rozilik | Rozilik |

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

### Oldindan to'lov qoidasi

| Tovar summasi | Oldindan to'lov |
|---|---|
| 50 000 000 so'mgacha (50 000 000 ham shu yerga kiradi) | 30% |
| 50 000 000 so'mdan oshsa | 50% |

⚠️ Aniqlansin: "tovar summasi"ga yetkazish narxi kiradimi yoki faqat qismlar narximi.

### Muddat

Barcha davlatlar uchun bir xil: **5–21 ish kuni**, **oldindan to'lov qabul qilingan kundan** hisoblanadi.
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

⚠️ Diqqat: 30% oldindan to'lovda komissiya (20%) va yo'lkira yig'indisi oldindan to'lovdan oshib ketishi mumkin.
Bunday holatda nima qilinishi (qaytarish 0 bo'ladimi yoki mijozdan qo'shimcha undiriladimi) biznes egasi bilan
aniqlansin. Hozircha tizimda qaytariladigan summa 0 dan kam bo'lmaydi, qo'shimcha undirish yo'q — bu **taxminiy qoida**.

## 3.5. Qaytarish oqimi

Biznes egasi tasdiqlagan qoida. Qaytarish muddati: qism topshirilgan kundan **3 kun ichida**.

| Holat | Qaror |
|---|---|
| Qism nuqsonli | Qaytarib olinadi |
| Mijoz talabi bilan xato xarid qilingan qism | 20% komissiya ushlab qolinib, qaytarib olinadi |

```
Mijoz qaytarish so'rovini yuboradi (rasm bilan) → menejer sababni belgilaydi (nuqson / mijoz xatosi)
   → tizim qaytariladigan summani hisoblaydi (mijoz xatosida: 20% ushlab qolinadi; ⚠️ 20% qism narxidan yoki to'langan umumiy summadan hisoblanishi aniqlansin)
   → qism qabul qilinadi → pul qaytariladi → buyurtma `qaytarildi`
```

⚠️ Javob berilmagan: menejer xatosi holati, qaytarishdagi 20% qaysi summadan olinishi, qaytarish yetkazmasi
xarajatini kim to'lashi, 20% qoidasining iste'molchilar huquqlarini himoya qilish qonunchiligiga mosligi.
⚠️ Aniqlansin: 3 kun kalendar kunimi yoki ish kunimi.

## 3.6. Yetkazish

12 ta viloyatga **tanish taksistlar yoki kuryerlar** orqali. Buyurtmada menejer kim orqali jo'natilganini
(haydovchi ismi, telefoni, avtomobil raqami — ixtiyoriy) va jo'natilgan vaqtni yozadi; mijozga xabar boradi.
⚠️ Javob berilmagan: yetkazish narxi qism narxiga qo'shiladimi yoki alohida olinadimi.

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
