# 7. Yo'l xaritasi

Har bir band — GitHub'da alohida vazifa (issue). Muddatlar ataylab yozilmadi.

## 0-bosqich. Tayyorgarlik

- [x] Domen sotib olindi: autozapchast.uz ([09-nom-va-domen.md](09-nom-va-domen.md))
- [ ] Yopiq GitHub repozitoriysi, `main` va `dev` tarmoqlari
- [ ] Dizayn variantlarini `design/` papkasiga qo'shish (loyiha egasi)
- [ ] [08-ochiq-savollar.md](08-ochiq-savollar.md) dagi ochiq savollarga javob olish (ayniqsa qaytarish va yetkazish tafsilotlari)
- [ ] Ilgari olib kelingan qismlar ro'yxati (bo'lsa) — yordamchi katalog uchun

## 1-bosqich. MVP — "so'rov mashinasi"

**Asos**
- [ ] Django loyihasi, PostgreSQL, Docker Compose, `.env`
- [ ] 4 tilli interfeys (o'zbek lotin, o'zbek kirill, rus, ingliz)
- [ ] Ma'lumotlar modeli: mijoz, so'rov, variant, buyurtma, to'lov, qaytarish, qism, yetkazib beruvchi

**Mijoz tomoni**
- [ ] Bosh sahifa: "Qismni topib beramiz" shakli
- [ ] 4 qadamli VIN so'rov shakli (rasm yuklash, viloyat, mijoz turi)
- [ ] So'rovga javob sahifasi (maxfiy havola): variantlar, narx, muddat, oldindan to'lov
- [ ] Buyurtma holati sahifasi
- [ ] Qism raqami bo'yicha qidiruv → topilmasa so'rov shakli
- [ ] Ixtiyoriy garaj: avtomobil tanlansa katalog filtrlanadi, tanlanmasa barcha qismlar (ro'yxatdan o'tmaganda brauzerda saqlanadi)
- [ ] Yordamchi katalog (oddiy)
- [ ] Telefon orqali kirish (SMS kod yoki Telegram)

**Menejer tomoni (telefon uchun)**
- [ ] Barcha murojaatlar ro'yxati (kanal belgisi bilan), telefon/Instagram murojaatini tez qo'shish
- [ ] Narx hisoblash shakli (tannarx, valyuta, davlat, ustama → sotuv narxi va oldindan to'lov)
- [ ] Buyurtma holatlarini o'zgartirish
- [ ] Qaytarish (3 kun, nuqson / mijoz xatosi, 20% komissiya)
- [ ] Bekor qilish hisobi (oldindan to'lov − yo'lkira − umumiy tovar summasi × 20%)
- [ ] Bayram kunlari ro'yxati va 5–21 ish kuni muddat hisobi
- [ ] Jo'natish: taksi yoki kuryer ma'lumoti
- [ ] Yakunlangan buyurtmadan katalogga qism qo'shish

**Telegram bot**
- [ ] Mijoz: so'rov yuborish, holatni bilish
- [ ] Menejer: yangi so'rov xabari, tezkor tugmalar
- [ ] Mijozga holat xabarlari

**Ishga tushirish**
- [ ] Oferta, maxfiylik, yetkazish, oldindan to'lov, qaytarish sahifalari (huquqshunos ko'rgandan keyin)
- [ ] Serverga joylashtirish, HTTPS, kunlik zaxira nusxa
- [ ] SEO asoslari: sitemap, sarlavhalar, 4 tilda `hreflang`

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
