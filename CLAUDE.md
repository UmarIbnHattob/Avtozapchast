# Loyiha qoidalari (Claude Code uchun)

## Loyiha
Domen: `autozapchast.uz`. Django `ALLOWED_HOSTS` va sozlamalarda shu domen ishlatiladi.

Chet el avtomobillari uchun O'zbekistonda kam uchraydigan ehtiyot qismlarni buyurtma asosida chet eldan
(asosan BAA, Xitoy, Rossiya) olib kelib beruvchi xizmat sayti. Ba'zi qismlar omborda ham bo'ladi. Asosiy oqim — VIN orqali so'rov →
menejer narx beradi → oldindan to'lov (50 mln so'mgacha 30%, undan oshsa 50%) → olib kelish (5–21 ish kuni) → 12 viloyatga yetkazish.

To'liq yo'riqnoma: `docs/` papkasi. Ishni boshlashdan oldin `README.md` va tegishli `docs/` faylini o'qing.
Dizayn variantlari: `design/` papkasi (loyiha egasi beradi). Dizayn bo'yicha qarorlarni o'zingiz o'ylab topmang —
avval `design/` dagi variantlarga qarang yoki loyiha egasidan so'rang.

## Texnologiyalar
- Python, Django 5.2 LTS, PostgreSQL, Celery + Redis, aiogram 3, Docker Compose.
- Shablonlar: Django templates + HTMX. Alohida SPA freymvork ishlatilmaydi.

## Qoidalar
- Foydalanuvchi bilan muloqot va kod izohlari: o'zbek tilida (lotin). Kod nomlari (o'zgaruvchi, model, funksiya) ingliz tilida.
- Interfeys tillari: `uz` (lotin), `uz-cyrl` (kirill), `ru`, `en`. Har bir yangi matn 4 tilda qo'shiladi.
- **Mobil birinchi**: menejer faqat telefondan ishlaydi. Menejer sahifalari avval telefon ekrani uchun quriladi.
- Qism standart holatda **buyurtma asosida**. Omborda bo'lsa xodim qismda "Omborda bor" belgisini qo'yadi (`Part.in_stock`):
  chet eldan yetkazish puli yo'q, muddat qisqa (sozlamada), buyurtma chet el bosqichlarini o'tkazib yuboradi. Donasi hisoblanmaydi.
- Xodim rollari: ega yagona va cheklovsiz; administrator va menejer huquqlari **bir xil**, lekin ular xodimlarni boshqara olmaydi.
- Garaj ixtiyoriy filtr: avtomobil tanlansa faqat mos qismlar, tanlanmasa barcha qismlar. Ro'yxatdan o'tmagan mijozda garaj faqat brauzerda (localStorage, try/catch bilan).
- Shaxsiy ma'lumot minimal: telefon, ism, viloyat, manzil. Texpasport rasmi ixtiyoriy va muddat o'tgach avtomatik o'chiriladi.
- Server chet elda.
- Pul summalari so'mda, butun son (`BigIntegerField`). Payme integratsiyasida tiyinga o'tkazish (×100).
- Oldindan to'lov chegarasi (50 000 000 so'm) va foizlari (30% / 50%), bekor qilish va qaytarish komissiyasi (20%), olib kelish muddati (5–21 ish kuni, oldindan to'lov kunidan, bayramlarsiz), qaytarish muddati (3 kun), ustama va kurslar — sozlamalarda, kodda qattiq yozilmaydi.
- Qism kaliti: `brand + number_clean`. Raqamni tozalash funksiyasi bitta joyda bo'lsin.
- Maxfiy kalitlar faqat `.env` da. `.env` hech qachon commit qilinmaydi.
- Har bir model uchun admin panel va test yoziladi.
- Sana formati bazada ISO (`YYYY-MM-DD`).
- Tasdiqlanmagan ma'lumot (narx, stavka, muddat, qonun talabi) kodga "aniq" deb yozilmaydi — sozlama sifatida chiqariladi. Ochiq savollar: `docs/08-ochiq-savollar.md`.
