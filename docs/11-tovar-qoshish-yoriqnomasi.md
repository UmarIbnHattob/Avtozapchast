# 11. Katalogga tovar qo'shish — menejerlar uchun yo'riqnoma

Tovarni **ega** va **administrator** rolidagi xodimlar qo'shadi. "Menejer" rolida katalog bo'limi ko'rinmaydi.

## Boshlashdan oldin tayyorlab qo'ying

- Qismning aniq raqami (qutisidan, qismning o'zidan yoki yetkazib beruvchidan).
- Brendi: Toyota, Bosch, KYB va h.k.
- 1–5 ta rasm. Talablari pastda.
- Qaysi avtomobillarga tushishi: marka, model, yillari.

## Ketma-ketlik

1. `autozapchast.uz/manager/` ga kiring → pastda **Yana** → **Qismlar**.
2. Avval qidiruvga qism raqamini yozing. Chiqsa, yangisini qo'shmang, borini oching va to'ldiring.
3. Yuqoridagi **Qo'shish: qism** tugmasini bosing.
4. **Brend** — nomini yozib, ro'yxatdan tanlang. Ro'yxatda bo'lmasa, yonidagi yashil **+** bilan qo'shing.
5. **Qism raqami** — xatosiz ko'chiring. Harf va raqamlarni ikki marta solishtiring (O va 0, I va 1).
6. **Nomi [uz]** — qisqa va tushunarli: `Oldingi tormoz kolodkalari, komplekt`. Brend va raqamni nomga yozmang,
   sayt ularni o'zi ko'rsatadi.
7. **Nomi [ru]** — ruscha nomi: `Тормозные колодки передние, комплект`.
8. **Kategoriya** — nomini yozib qidiring (`kolodka`, `filtr`, `svecha`) va eng aniq bo'limni tanlang.
9. **Rasm qo'shish** — hamma rasmni birdaniga tanlang. Birinchisi katalogda ko'rinadigan asosiy rasm bo'ladi.
   Logo qo'yish, kesish, fonni tekislash kerak emas: sayt buni o'zi qiladi.
10. **Omborda bor** — faqat tovar hozir omborimizda bo'lsa belgilang. Belgilanmasa, "buyurtma asosida" bo'ladi.
    Oxirgisi sotilgach, belgini olib qo'ying.
11. **Katalogda ko'rsatish** — belgi yoqilgan tursin. O'chirilsa, mijozlar qismni ko'rmaydi.
12. **Taxminiy narx, so'm** — faqat aniq bilsangiz yozing. Bilmasangiz bo'sh qoldiring, saytda
    "Narxi so'rov bo'yicha" deb chiqadi.
13. **Tavsif [uz]** va **Tavsif [ru]** — 1–3 gap: nima uchun, komplektda nechta, nimasiga e'tibor berish kerak.
14. **Mosliklar** → **Yana qo'shish: Moslik** — marka, model, yildan, yilgacha. Bir nechta avtomobilga tushsa,
    har birini alohida qator qiling. Ishonchingiz komil bo'lmasa, yozmang.
15. **Analoglar** — shu qismning boshqa brenddagi o'rinbosari katalogda bo'lsa, qo'shing (ixtiyoriy).
16. **Saqlash** ni bosing. Ketma-ket bir nechta tovar qo'shsangiz: **Saqlash va yana qo'shish**.
17. Saytning **Katalog** sahifasida tovarni oching va tekshiring: rasm, nom, raqam, kategoriya to'g'rimi?

Kirillcha matnlarni to'ldirish shart emas: bo'sh qolsa, lotinchadan avtomatik yoziladi.

## Rasm talablari

- Uzun tomoni kamida 400 px, yaxshisi 1200 px va undan katta. JPG, PNG yoki WEBP.
- Bitta rasmda bitta tovar, to'liq ko'rinsin. Fon oq yoki och, bir xil rangda, yorug' joyda.
- Rasmda boshqa do'kon logosi, telefon raqami yoki yozuv bo'lmasin.
- O'zingiz olgan yoki yetkazib beruvchi ruxsat bergan rasmni ishlating. Boshqa saytlardan rasm olmang.

## Ko'p uchraydigan xatolar

| Xato | To'g'risi |
|---|---|
| Nomga hamma narsani yozish: `Kolodka Toyota 04465 original arzon` | `Oldingi tormoz kolodkalari, komplekt` |
| Nom yoki tavsifga "omborda bor" deb yozish | **Omborda bor** belgisini qo'yish |
| Tovar tugagach belgini qoldirish | Belgini darhol olib qo'yish |
| Bitta tovarni ikki marta qo'shish | Avval raqami bo'yicha qidirish |
| Taxmin bilan narx yoki moslik yozish | Bo'sh qoldirish: menejer VIN bo'yicha aniqlaydi |

## Tovarni yashirish

O'chirmang. Tovarni oching, **Katalogda ko'rsatish** belgisini olib, **Saqlash** ni bosing.

Namuna sifatida katalogdagi 10 ta tayyor qismga qarang (`seed_sample_parts` buyrug'i qo'shadi).
