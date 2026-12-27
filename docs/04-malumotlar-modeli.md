# 4. Ma'lumotlar modeli

Asosiy g'oya: biznes **so'rov atrofida** quriladi. Qismlar asosan buyurtma asosida keladi, shuning uchun markazda
"so'rov → variant (taklif) → buyurtma" zanjiri turadi. Qismlar katalogi esa ilgari topilgan
qismlar xotirasi bo'lib xizmat qiladi: bir marta topilgan qism keyingi so'rovda tezroq topiladi.

```
Murojaat (sayt / bot / telefon / Instagram)
     │
     ▼
So'rov ── qismlar ro'yxati ── variantlar (yetkazib beruvchi, tannarx, qism narxi, olib kelish usuli/narxi, muddat)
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
| `category` | id, ota_kategoriya_id, nomi (4 tilda), slug, ikonka (Lucide nomi), kalit so'zlar (4 tilda), tavsif (4 tilda), faol, tartib, daraja, tree_path | 3 darajali daraxt: Guruh → Kategoriya → Subkategoriya |
| `part_image` | id, part_id, rasm (master), alt (4 tilda), asosiy_mi, tartib, eni, bo'yi, mazmun_xeshi, o'lchamlar (JSON) | Har bir qismda bitta asosiy rasm |

#### Kategoriyalar daraxti

- Ma'lumot: `backend/apps/catalog/category_tree.py` — 20 ta guruh, ~250 ta kategoriya (yengil va yuk mashinalari,
  avtobuslar), 4 tilda, oddiy so'zlar bilan. Har bir qism daraxtda **bitta** joyda turadi; boshqa nomlar bilan
  qidirilsa — kalit so'zlar orqali topiladi.
- **Kalit so'zlar** (`keywords`, vergul bilan): sinonimlar, so'zlashuvdagi nomlar va xato yozilishlar ("balon,
  pokrishka, rezina", "kolodka", "glushitel", "podushka dvigatelya"). Faqat qidiruvda ishlatiladi, sarlavha bo'lmaydi.
  Qidiruv barcha tillardagi nom va kalit so'zlarni solishtiradi (kirill yozuv lotinga o'giriladi), kategoriya mos
  kelsa — uning va ichki kategoriyalarining qismlari ham chiqadi.
- **Ikonka** faqat yuqori guruhlarda; ichki kategoriyalar guruh ikonkasini oladi (`icon_name`).
- `tree_path` — faqat raqamlardan iborat yo'l (har daraja: 5 xonali tartib + 9 xonali id), daraxt tartibi va
  "ichki kategoriyalar" so'rovi uchun; saqlashda avtomatik yangilanadi.
- To'ldirish: `python manage.py seed_categories` (slug bo'yicha yaratadi/yangilaydi, hech narsa o'chirmaydi;
  `--keep-edits` — admin tahrirlariga tegmaydi; `--prune` — daraxtda yo'q va qismi yo'q kategoriyalarni
  faolsizlantiradi). `seed_reference` shuni `--keep-edits` rejimida chaqiradi.
- Eski 15 ta kategoriya: slug lar saqlangan, faqat `wheels` → `tyres-wheels` (`LEGACY_SLUGS`); qismlar va narx
  qoidalari o'z joyida qoladi.

#### Qism rasmlari

- Yuklashda: Pillow bilan tekshirish (JPEG/PNG/WebP, `UPLOAD_MAX_IMAGE_MB`, uzun tomoni kamida 400 px —
  `PART_IMAGE_MIN_SIDE`), EXIF bo'yicha aylantirish, EXIF/GPS va boshqa metama'lumotni olib tashlash, sRGB.
- Master (asl nusxa, ≤2400 px) va o'lchamlar: `thumb` 192×192, `card` 640×480, `large` 1600×1200 — WebP + JPEG.
  Bir xil rangli och chetlar kesiladi, och fon plitka rangiga (#EAF0FA) almashtiriladi, qism markazda, to'liq
  ko'rinadi (hech qachon kesilmaydi), atrofida ~6% bo'sh joy. Fayllar: `media/parts/<part_id>/<id>-<xesh>…` —
  rasm almashtirilsa yoki o'chirilsa eski fayllar o'chiriladi.
- Eski rasmlar uchun: `python manage.py rebuild_part_images --missing`.
| `part_cross` | part_id, analog_part_id, manba, ishonch darajasi | Analoglar |
| `part_fitment` | part_id, modification_id yoki VIN, izoh | Moslik: qaysi avtomobilga to'g'ri kelgani tasdiqlangan |

### Yetkazib beruvchilar

| Jadval | Asosiy maydonlar | Izoh |
|---|---|---|
| `supplier` | id, nomi, davlat (BAA, Xitoy, Rossiya...), valyuta, o'rtacha muddat (min–max kun), aloqa, izoh, faol | Mijozga ko'rsatilmaydi |
| `country_logistics` | davlat, 1 kg uchun yetkazish xarajati, valyuta, izoh | Ichki hisob uchun. Menejer variantda og'irlik kiritsa, olib kelish xarajati taklif qilinadi: og'irlik × soni × 1 kg narxi × kurs (menejer o'zgartira oladi) |
| `currency_rate` | sana, valyuta, so'mdagi kurs | ⚠️ Kurs manbasi kelishilsin |
| `price_rule` | id, davlat yoki kategoriya, ustama %, minimal foyda, yaxlitlash | Sotuv narxi formulasi |

### Mijozlar va murojaatlar

| Jadval | Asosiy maydonlar |
|---|---|
| `customer` | id, telefon, ism, til, telegram_id, turi (haydovchi / ustaxona), ustaxona nomi, chegirma_foizi (kelishuv bo'yicha), viloyat, tuman/shahar |
| `garage_vehicle` | id, customer_id, VIN (ixtiyoriy), modification_id, nomi, asosiy (tanlangan). Ro'yxatdan o'tmagan mijozda bu jadval ishlatilmaydi — garaj brauzerda saqlanadi |
| `request` | id, raqam, customer_id, kanal (sayt / telegram / telefon / instagram), VIN, marka/model (matn), texpasport_rasmi, holat, menejer_id, rad_sababi, yaratilgan_vaqt |
| `request_item` | id, request_id, qism nomi, qism raqami (ma'lum bo'lsa), soni, izoh, rasm |
| `quote` | id, request_item_id, part_id (bo'lsa), turi (original / analog / ishlatilgan), supplier_id, tannarx (1 dona), valyuta, kurs, ustama %, **qism narxi** `sale_price` (1 dona, so'm, olib kelishsiz), **olib kelish usuli** `shipping_method` (avia / avtokargo / temir yo'l / dengiz / kuryer-ekspress / boshqa) va izohi `shipping_note`, og'irlik `weight_kg` (1 dona, ixtiyoriy), **olib kelish xarajati** `shipping_cost` (ichki, butun qator, so'm), **olib kelish narxi** `shipping_price` (mijozga, butun qator, so'm), muddat min–max (ish kuni, usulga bog'liq), amal qilish muddati. Bitta qism uchun turli usullar — alohida variantlar |

### Buyurtmalar, to'lovlar, qaytarish

| Jadval | Asosiy maydonlar |
|---|---|
| `order` | id, raqam, customer_id, request_id, holat, tovar summasi `goods_total`, chet eldan olib kelish `shipping_total` (qatorlar olib kelish narxlari yig'indisi), viloyatga yetkazish `delivery_fee` (menejer kiritadi), jami `total` = tovar + olib kelish + viloyatga yetkazish, oldindan_tolov_foizi (30 yoki 50), oldindan_tolov_summasi (standart: faqat tovar summasidan), kutilayotgan sana (eng erta / eng kech), yetkazish usuli, viloyat, manzil |
| `shipment` | id, order_id, usul (taksi / kuryer / olib ketish), haydovchi yoki kuryer ismi va telefoni (ixtiyoriy), jo'natilgan vaqt |
| `holiday` | sana, nomi | Bayram kunlari — muddat hisobidan chiqariladi |
| `order_cancellation` | id, order_id, sabab, yolkira_xarajati, komissiya_foizi (20), komissiya_summasi, qaytariladigan_summa, kim, vaqt |
| `order_item` | id, order_id, quote_id, soni, narx (1 dona, olib kelishsiz), tannarx (1 dona; eski buyurtmalarda yetkazish ham ichida), olib kelish usuli va izohi, olib kelish narxi (butun qator), olib kelish xarajati (ichki, butun qator) |
| `order_status_log` | id, order_id, holat, kim, vaqt, izoh |
| `payment` | id, order_id, turi (oldindan / qolgan / qaytarish), usul (naqd / karta o'tkazmasi / payme / click / uzum), summa, holat, tranzaksiya_id, fiskal chek ma'lumoti |
| `payment_qr` | id, nomi (4 tilda), ilova (click / payme / uzum / bank / boshqa), QR rasmi (ochiq media; PNG/JPG/WEBP/SVG), qabul qiluvchi, karta raqami (ko'rsatiladigan matn), izoh (4 tilda), tartib, faol |
| `payment_claim` | id, order_id, summa (mijoz yozgan), payment_qr_id, usul, chek rasmi (yopiq saqlash, muddat o'tgach o'chiriladi), izoh, holat (tasdiqlash kutilmoqda / tasdiqlandi / rad etildi), rad sababi, payment_id (tasdiqlanganda), kim, qachon. Tasdiqlanmaguncha to'langan summaga qo'shilmaydi |
| `return_request` | id, order_item_id, sabab (nuqson / mijoz_xatosi / menejer_xatosi), rasmlar, qaytarilayotgan tovar summasi, qaytariladigan olib kelish ulushi `shipping_amount` (nuqson / menejer xatosida, sozlama yoqiq bo'lsa), komissiya_foizi (nuqson: 0, mijoz xatosi: 20), komissiya asosi, qaytariladigan summa, holat |

## 4.2. Muhim qoidalar

1. **Raqamni tozalash**: qidiruvdan oldin bo'shliq, chiziqcha, nuqta olib tashlanadi va katta harfga o'tkaziladi.
2. **Kalit doim `brend + raqam`**: bir raqam turli ishlab chiqaruvchida turli qism bo'lishi mumkin.
3. **Har bir yakunlangan buyurtma katalogni boyitadi**: qism, raqam, mos VIN/avtomobil saqlanadi.
4. **Narx formulasi** (2026-12-16 dan, `apps/suppliers/pricing.py`):
   - qism narxi (1 dona) = `(tannarx × kurs) + ustama − ustaxona chegirmasi`, narx yaxlitlash qadamiga yuqoriga
     yaxlitlanadi; ustama foizi va minimal foyda — narx qoidasi yoki sozlamadan. **Olib kelish narxi qism narxiga kirmaydi.**
   - olib kelish narxi (butun qator) — menejer kiritadi; bo'sh qoldirilsa xarajatga teng (yaxlitlangan);
     xarajat bo'sh bo'lsa va og'irlik kiritilgan bo'lsa — `og'irlik × soni × 1 kg narxi × kurs`.
   - mijoz uchun variant summasi = `qism narxi × soni + olib kelish narxi`; buyurtma jami = tovar + olib kelish + viloyatga yetkazish.
   - Migratsiya (inquiries 0003): eski `delivery_cost` (1 dona) o'chirildi; mavjud variantlarda
     `shipping_cost = delivery_cost × soni`, `shipping_price = 0` (eski `sale_price` ichida yetkazish allaqachon
     bor — mijozdan ikki marta olinmasin), `sale_price` o'zgarmaydi.
5. **Pul**: summalar so'mda, butun son. Payme API summani tiyinda qabul qiladi (1 so'm = 100 tiyin), Click esa so'mda [35].
6. **Sozlamalar** (keyin o'zgarishi mumkin, kodda qattiq yozilmaydi):
   - oldindan to'lov chegarasi: 50 000 000 so'm; chegaragacha 30%, chegaradan oshsa 50% — chegara va foiz faqat
     tovar summasidan (sozlamalar: `threshold_includes_delivery`, `advance_includes_shipping` — ikkalasi o'chiq);
   - bekor qilish va qaytarish komissiyasi: 20%;
   - olib kelish muddati: 5–21 ish kuni, oldindan to'lov kunidan; bayram kunlari (`holiday`) hisobga olinmaydi;
   - bekor qilishda: qaytariladigan summa = oldindan to'lov − yo'lkira − umumiy tovar summasi × 20% (0 dan kam emas — taxminiy qoida);
   - qaytarish muddati: 3 kun;
   - nuqson / menejer xatosida qismning olib kelish ulushi ham qaytariladi (`refund_shipping_on_defect`, yoqiq);
     mijoz xatosida olib kelish qaytarilmaydi; komissiya asosiga olib kelish kirmaydi.
7. **Ko'p tillilik**: `django-modeltranslation` orqali (`nomi_uz`, `nomi_uz_cyrl`, `nomi_ru`, `nomi_en`).
8. **Sana**: bazada ISO (`YYYY-MM-DD`).
