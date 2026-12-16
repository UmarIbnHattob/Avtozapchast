# 4. Ma'lumotlar modeli

Asosiy g'oya: biznes **so'rov atrofida** quriladi. Ombor yo'q, shuning uchun markazda
"so'rov → variant (taklif) → buyurtma" zanjiri turadi. Qismlar katalogi esa ilgari topilgan
qismlar xotirasi bo'lib xizmat qiladi: bir marta topilgan qism keyingi so'rovda tezroq topiladi.

```
Murojaat (sayt / bot / telefon / Instagram)
     │
     ▼
So'rov ── qismlar ro'yxati ── variantlar (yetkazib beruvchi, tannarx, muddat, sotuv narxi)
                                   │ mijoz tanlaydi
                                   ▼
                               Buyurtma ── to'lovlar (oldindan / qolgan) ── holatlar tarixi ── qaytarish
                                   │
                                   ▼
                          Qism katalogi (brend + raqam, analoglar, mos avtomobillar)
```

## 4.1. Jadvallar

### Avtomobillar

| Jadval | Asosiy maydonlar | Izoh |
|---|---|---|
| `vehicle_type` | id, nomi (yengil, yuk, avtobus, maxsus texnika) | |
| `make` | id, nomi, vehicle_types | Toyota, Mercedes-Benz, BYD, MAN... |
| `model` | id, make_id, nomi, yillar | |
| `modification` | id, model_id, yildan, yilgacha, dvigatel kodi, hajmi, quvvati, yoqilg'i, uzatma qutisi, yuritma, kuzov | Ixtiyoriy: kam uchraydigan avtomobillarda ko'pincha faqat VIN bo'ladi |

### Qismlar (katalog xotirasi)

| Jadval | Asosiy maydonlar | Izoh |
|---|---|---|
| `brand` | id, nomi, original_mi | |
| `part` | id, brand_id, raqam, raqam_toza, nomi (4 tilda), kategoriya_id, rasmlar, katalogda_korsatilsin | `brand_id + raqam_toza` — noyob kalit |
| `category` | id, ota_kategoriya_id, nomi (4 tilda) | |
| `part_cross` | part_id, analog_part_id, manba, ishonch darajasi | Analoglar |
| `part_fitment` | part_id, modification_id yoki VIN, izoh | Moslik: qaysi avtomobilga to'g'ri kelgani tasdiqlangan |

### Yetkazib beruvchilar

| Jadval | Asosiy maydonlar | Izoh |
|---|---|---|
| `supplier` | id, nomi, davlat (BAA, Xitoy, Rossiya...), valyuta, o'rtacha muddat (min–max kun), aloqa, izoh, faol | Mijozga ko'rsatilmaydi |
| `country_logistics` | davlat, 1 kg uchun yetkazish xarajati, izoh | Ichki hisob uchun. Mijozga muddat davlat bo'yicha emas, umumiy ko'rsatiladi (5–21 ish kuni) |
| `currency_rate` | sana, valyuta, so'mdagi kurs | ⚠️ Kurs manbasi kelishilsin |
| `price_rule` | id, davlat yoki kategoriya, ustama %, minimal foyda, yaxlitlash | Sotuv narxi formulasi |

### Mijozlar va murojaatlar

| Jadval | Asosiy maydonlar |
|---|---|
| `customer` | id, telefon, ism, til, telegram_id, turi (haydovchi / ustaxona), ustaxona nomi, chegirma_foizi (kelishuv bo'yicha), viloyat, tuman/shahar |
| `garage_vehicle` | id, customer_id, VIN (ixtiyoriy), modification_id, nomi, asosiy (tanlangan). Ro'yxatdan o'tmagan mijozda bu jadval ishlatilmaydi — garaj brauzerda saqlanadi |
| `request` | id, raqam, customer_id, kanal (sayt / telegram / telefon / instagram), VIN, marka/model (matn), texpasport_rasmi, holat, menejer_id, rad_sababi, yaratilgan_vaqt |
| `request_item` | id, request_id, qism nomi, qism raqami (ma'lum bo'lsa), soni, izoh, rasm |
| `quote` | id, request_item_id, part_id (bo'lsa), turi (original / analog), supplier_id, tannarx, valyuta, yetkazish xarajati, sotuv narxi (so'm), muddat min–max, amal qilish muddati |

### Buyurtmalar, to'lovlar, qaytarish

| Jadval | Asosiy maydonlar |
|---|---|
| `order` | id, raqam, customer_id, request_id, holat, tovar summasi, jami summa, oldindan_tolov_foizi (30 yoki 50), oldindan_tolov_summasi, kutilayotgan sana (eng erta / eng kech), yetkazish usuli, viloyat, manzil |
| `shipment` | id, order_id, usul (taksi / kuryer / olib ketish), haydovchi yoki kuryer ismi va telefoni (ixtiyoriy), jo'natilgan vaqt |
| `holiday` | sana, nomi | Bayram kunlari — muddat hisobidan chiqariladi |
| `order_cancellation` | id, order_id, sabab, yolkira_xarajati, komissiya_foizi (20), komissiya_summasi, qaytariladigan_summa, kim, vaqt |
| `order_item` | id, order_id, quote_id, soni, narx |
| `order_status_log` | id, order_id, holat, kim, vaqt, izoh |
| `payment` | id, order_id, turi (oldindan / qolgan / qaytarish), usul (naqd / karta o'tkazmasi / payme / click / uzum), summa, holat, tranzaksiya_id, fiskal chek ma'lumoti |
| `return_request` | id, order_item_id, sabab (nuqson / mijoz_xatosi / menejer_xatosi), rasmlar, komissiya_foizi (nuqson: 0, mijoz xatosi: 20), qaytariladigan summa, holat |

## 4.2. Muhim qoidalar

1. **Raqamni tozalash**: qidiruvdan oldin bo'shliq, chiziqcha, nuqta olib tashlanadi va katta harfga o'tkaziladi.
2. **Kalit doim `brend + raqam`**: bir raqam turli ishlab chiqaruvchida turli qism bo'lishi mumkin.
3. **Har bir yakunlangan buyurtma katalogni boyitadi**: qism, raqam, mos VIN/avtomobil saqlanadi.
4. **Sotuv narxi formulasi**: `(tannarx × kurs) + yetkazish xarajati + ustama`, so'mga yaxlitlanadi. Formula sozlamada, kodda emas.
5. **Pul**: summalar so'mda, butun son. Payme API summani tiyinda qabul qiladi (1 so'm = 100 tiyin), Click esa so'mda [35].
6. **Sozlamalar** (keyin o'zgarishi mumkin, kodda qattiq yozilmaydi):
   - oldindan to'lov chegarasi: 50 000 000 so'm; chegaragacha 30%, chegaradan oshsa 50%;
   - bekor qilish va qaytarish komissiyasi: 20%;
   - olib kelish muddati: 5–21 ish kuni, oldindan to'lov kunidan; bayram kunlari (`holiday`) hisobga olinmaydi;
   - bekor qilishda: qaytariladigan summa = oldindan to'lov − yo'lkira − umumiy tovar summasi × 20% (0 dan kam emas — taxminiy qoida);
   - qaytarish muddati: 3 kun.
7. **Ko'p tillilik**: `django-modeltranslation` orqali (`nomi_uz`, `nomi_uz_cyrl`, `nomi_ru`, `nomi_en`).
8. **Sana**: bazada ISO (`YYYY-MM-DD`).
