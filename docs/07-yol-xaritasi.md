# 7. Yo'l xaritasi

Har bir band — GitHub'da alohida vazifa (issue). Muddatlar ataylab yozilmadi.

## 0-bosqich. Tayyorgarlik

- [x] Domen sotib olindi: autozapchast.uz ([09-nom-va-domen.md](09-nom-va-domen.md))
- [x] Yopiq GitHub repozitoriysi
- [ ] Dizayn variantlarini `design/` papkasiga qo'shish (loyiha egasi)
- [ ] [08-ochiq-savollar.md](08-ochiq-savollar.md) dagi ochiq savollarga javob olish (ayniqsa qaytarish va yetkazish tafsilotlari)
- [ ] Ilgari olib kelingan qismlar ro'yxati (bo'lsa) — yordamchi katalog uchun

## 1-bosqich. MVP — "so'rov mashinasi"

**Asos**
- [x] Django loyihasi, PostgreSQL, Docker Compose, `.env`
- [x] 4 tilli interfeys (o'zbek lotin, o'zbek kirill, rus, ingliz)
- [x] Ma'lumotlar modeli: mijoz, so'rov, variant, buyurtma, to'lov, qaytarish, qism, yetkazib beruvchi

**Mijoz tomoni**
- [x] Bosh sahifa: "Qismni topib beramiz" shakli
- [x] Bitta sahifalik so'rov shakli: VIN yoki avtomobil, qism, telefon (rasm, ism va izoh ixtiyoriy)
- [x] So'rovga javob sahifasi (maxfiy havola): variantlar, narx, muddat, oldindan to'lov
- [x] Buyurtma holati sahifasi
- [x] Qism raqami bo'yicha qidiruv → topilmasa so'rov shakli
- [x] Ixtiyoriy garaj: avtomobil tanlansa katalog filtrlanadi, tanlanmasa barcha qismlar (ro'yxatdan o'tmaganda brauzerda saqlanadi)
- [x] Yordamchi katalog (oddiy)
- [x] Telefon orqali kirish (SMS kod yoki Telegram)

**Menejer tomoni (telefon uchun)**
- [x] Barcha murojaatlar ro'yxati (kanal belgisi bilan), telefon/Instagram murojaatini tez qo'shish
- [x] Narx hisoblash shakli (tannarx, valyuta, davlat, ustama → sotuv narxi va oldindan to'lov)
- [x] Buyurtma holatlarini o'zgartirish
- [x] Qaytarish (3 kun, nuqson / mijoz xatosi, 20% komissiya)
- [x] Bekor qilish hisobi (oldindan to'lov − yo'lkira − umumiy tovar summasi × 20%)
- [x] Bayram kunlari ro'yxati va 5–21 ish kuni muddat hisobi
- [x] Jo'natish: taksi yoki kuryer ma'lumoti
- [x] Yakunlangan buyurtmadan katalogga qism qo'shish

**Telegram bot**
- [x] Mijoz: so'rov yuborish, holatni bilish
- [x] Menejer: yangi so'rov xabari, tezkor tugmalar
- [x] Mijozga holat xabarlari

**Ishga tushirish**
- [x] Oferta, maxfiylik, yetkazish, oldindan to'lov, qaytarish sahifalari — qoralama tayyor; ⚠️ huquqshunos ko'rib chiqishi kerak
- [x] Serverga joylashtirish, HTTPS, kunlik zaxira nusxa — Docker Compose + Caddy + backup tayyor; ⚠️ server sotib olib ishga tushirish kerak (README, "Ishga tushirish")
- [x] SEO asoslari: sitemap, sarlavhalar, 4 tilda `hreflang`

## 2-bosqich. O'sish

- [ ] Original kataloglar API — provayderlardan narx so'rash, foydasini hisoblash, keyin ulash (Laximo birinchi nomzod)
- [ ] Onlayn to'lov: Payme, Click, Uzum (fiskal chek bilan)
- [ ] Ustaxonalar kabineti (kelishuv asosidagi chegirma)
- [ ] Yetkazib beruvchilar, davlatlar bo'yicha logistika va narx qoidalari
- [ ] Hisobotlar: kanal bo'yicha murojaatlar, buyurtmaga aylanish, foyda
- [ ] Bir nechta menejer va rollar

## 3-bosqich. Kengayish

- [ ] Detal sxemalari
- [ ] 1C ga eksport

## Qo'shimcha (2026-12-16 da bajarildi)

- [x] Mobil ilovalar: PWA (mijoz + menejer), Android va iOS ilovalari (Capacitor), telefon va planshetlarning barcha o'lchamlarida tekshiruv — `mobile/README.md`
- [x] Mustaqil tekshiruv (QA): 76 ta xato topildi va tuzatildi, 396 ta avtomatik test
