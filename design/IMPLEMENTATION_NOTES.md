# Dizayn tizimini joriy qilish — qaydlar

Manba: `design/design-system.md` (v1.0). Bu fayl — spetsifikatsiyadan chetlanishlar, tuzatishlar va keyingi
bosqichlar uchun qo'llanma. **1-bosqich (asos)** bajarildi: tokenlar, shrift, ikonkalar, umumiy komponentlar,
animatsiya, mijoz va menejer qobig'i (sarlavha, pastki menyu, footer, toast, varaqlar), mustaqil sahifalar.
**2-bosqich** (mijoz sahifalari) va **3-bosqich** (menejer sahifalari) faqat sahifa shablonlarini qayta yozadi.

## Fayllar

| Fayl | Nima |
|---|---|
| `backend/static/css/tokens.css` | §1 tokenlari o'zgarishsiz + qo'shimcha tokenlar (pastda). Ikkala bazada birinchi yuklanadi |
| `backend/static/fonts/inter/` | Inter 5.3.2 o'zgaruvchan (variable, 400–700) WOFF2 (latin, latin-ext, cyrillic, cyrillic-ext) + `inter.css` (`font-display: swap`, `unicode-range`) |
| `backend/static/img/icons.svg` | Lucide 1.93 sprayti (95 ta `<symbol id="nom">`, shu jumladan katalog kategoriyalari ikonkalari) |
| `tools/design-assets/` | Shrift va spraytni qayta yaratish: `npm ci && npm run build` (ikonka qo'shish — `build.mjs` dagi `ICONS`) |
| `backend/static/css/components.css` | Umumiy komponentlar + animatsiya (§3, §4) — mijoz va menejer uchun bitta fayl |
| `backend/static/css/site.css`, `manager.css` | Faqat qobiq va sahifaga xos (eski) uslublar, tokenlarga ko'chirilgan |
| `backend/static/js/ui.js` | Mavzu, varaq (bottom sheet), toast, segment indikatori, count-up, narx "tiq"i, stagger, OTP, miqdor, rasm ko'rish, oflayn banner, tugma "yuklanmoqda" |
| `backend/apps/core/templatetags/ui.py` | `{% icon %}`, `status_badge` filtri, `{% theme_script %}` |
| `templates/includes/site_header.html`, `bottom_nav.html`, `site_footer.html`, `sheets.html`, `messages.html`, `garage_chip.html`, `inner_header.html`, `font_preload.html` | Mijoz qobig'i |
| `templates/mobile/_standalone_style.html` | Oflayn va 500 sahifalari uchun ichki uslub (asosiy CSS'siz) |

## Spetsifikatsiyadan chetlanishlar va tuzatishlar

1. **Kontrast (§1.1, §6) avtomatik tekshirildi** (WCAG formulasi bilan skript): spetsifikatsiya juftliklari o'tadi
   (masalan, to'q sariq tugma + `#0B1426` 6.48:1, yorug' narx `#C2410C` oqda 5.18:1, qorong'i `muted` `surface-2` da 5.84:1).
   Yagona istisno — **bosilgan** holat (`#D9480F` + `#0B1426` = 4.28:1); bu bir zumlik holat, matn qoldirildi.
2. **`.btn-sm` balandligi 44px** (spetsifikatsiyada 40 + 44 bosish maydoni). Responsive audit va WCAG 2.5.8 bosish maydonini
   elementning o'zidan o'lchaydi; farq faqat padding/shriftda.
3. **Maydon fokus "halo"si darhol chiqadi** (§4 da `opacity` bilan psevdo-element). `<input>` psevdo-element ololmaydi;
   `box-shadow` animatsiyasi esa "faqat transform/opacity" qoidasini buzadi. Natija — reduced-motion varianti bilan bir xil.
4. **Toast**: muvaffaqiyat/ma'lumot 4 soniyada yopiladi (sichqoncha/fokusda pauza); **xato va ogohlantirish o'z-o'zidan
   yopilmaydi** (WCAG 2.2.1 — o'qishga vaqt), × tugmasi bor. Django `messages` hammasi toast; JS o'chiq bo'lsa oddiy oqimda.
5. **`theme-color` ikkala mavzuda `#14213D`** — §1 bo'yicha sarlavha ikkala mavzuda to'q ko'k, brauzer paneli sarlavha bilan
   bir xil bo'lishi kerak. `ui.js` mavzu almashganda `--color-header-bg` dan qayta yozadi (token o'zgarsa ham to'g'ri).
6. **Mavzu saqlash**: `localStorage["zap.theme"]` = `dark` | `light`; yozuv yo'q = "Tizim" (prefers-color-scheme, o'zgarsa
   kuzatiladi). Kabinetdagi 3-segmentli boshqaruv uchun `[data-theme-set="dark|light|system"]` tayyor (2-bosqich).
7. **Telegram Mini App**: mavzuni Telegram belgilaydi (`colorScheme` → `data-theme`), sayt tugmasi yashirin; Telegram
   ranglari tokenlarga moslanadi (fon, sirtlar, matn, chiziq, havola, ko'k tanlov rangi), **to'q sariq CTA, narx va sarlavha
   o'zgarmaydi**. Bo'yashdan oldingi skript Telegram fonidan mavzuni oldindan aniqlaydi (miltillash yo'q). Pastki menyu
   Mini App'da ham bor (Telegram'ning o'z navigatsiyasi yo'q), xavfsiz hududlar hisobga olinadi.
8. **Sarlavha**: telefonda logo + qidiruv + til + mavzu (spetsifikatsiyada qidiruv yo'q — loyiha egasi talabi bilan qidiruv
   ikonkasi qo'shildi, u varaq ochadi; JS'siz — `/katalog/qidiruv/`). "Kirish"/"Kabinet" telefonda pastki menyuda.
   Desktopda (≥1024) matnli menyu 5 ta havola (Katalog, Qism so'rash, Buyurtma holati, Yetkazish, Aloqa) — "To'lov" va
   "Qaytarish" footerda (7 ta havola 4 tilda sig'maydi). 1024–1279px da menyu ikkinchi qatorga o'tadi.
   Telegram tugmasi desktopda ikonka (sozlamada `telegram_username` bo'lsa); telefonda — footer va (2-bosqich) bosh sahifa kartasi.
9. **Garaj chipi** sarlavhadan qidiruv varag'iga ko'chdi (§3.8 bo'yicha sarlavhada yo'q); `includes/garage_chip.html` —
   2-bosqichda katalog va ustaning 2-qadamiga qo'shiladi. `site.js` endi barcha `[data-garage-chip]` larni yangilaydi.
10. **Til tugmasi**: telefonda pastki varaq, desktopda tugma ostidagi menyu (bitta `<dialog>`, `data-menu-desktop`);
    JS'siz — footerdagi til ro'yxatiga (`#footer-langs`) havola. Footerga 4 til havolasi qo'shildi.
11. **Pastki menyu (mijoz)**: "Buyurtmalar" kirgan mijozda kabinetdagi `#orders` bo'limiga, aks holda buyurtma qidirishga;
    "Kabinet" — kirish yoki kabinet. FAB'da ko'rinadigan yorliq yo'q (`aria-label`). ≥1024 da yashirin (desktop menyusi bor).
    So'rov ustasida (`{% block bottom_nav %}{% endblock %}`) va `.sticky-bar`/`.totals-bar` bor sahifalarda (CSS `:has` +
    `pwa.js` dagi `html.has-totals-bar`) yashiriladi.
12. **Menejer**: yuqori panelda mavzu tugmasi va bildirishnoma (yangi so'rovlar + tasdiqlanmagan to'lovlar soni, ko'k nuqta;
    yangi so'rov bo'lsa — "Yangi" ro'yxati, faqat to'lov bo'lsa — to'lovlar sahifasi). Sana qatori `{% block topbar_sub %}`
    (hozircha bosh sahifada). ≥1024 da 76px chap panel: "+" tepada, sozlamalar pastda (faqat `is_admin_role`).
13. **Status badge'lar**: spetsifikatsiya jadvalidagi barcha holatlar `Inquiry.Status`/`Order.Status` kodlariga moslandi.
    Jadvalda yo'q holatlar shu mantiq bilan: qaytarish (`requested` soft-warning, `approved` soft-info, `rejected` soft-danger,
    `refunded` outline-success), to'lov xabari (`pending` soft-info, `confirmed` soft-success, `rejected` soft-danger),
    to'lov (`pending` soft-warning, `confirmed` soft-success, `cancelled` outline-neutral). Kanal — doim neytral.
14. **Oflayn sahifa**: "keshlangan buyurtmalar ro'yxati" (§5.1) qilinmadi — SW sahifalarni ataylab keshlamaydi (shaxsiy
    ma'lumot qurilmada qolmasin). Banner + ikonka + sarlavha + "Qayta urinish".
15. **404**: §5.1 bo'yicha raqam, sarlavha, jumla, asosiy "Qism so'rash" + ikkilamchi "Bosh sahifa"; "Buyurtmani topish"
    matnli havola bo'lib qoldi. **500** — mustaqil sahifa, yangi ranglar.
16. **Shrift preload**: lotin 400/600 har doim; kirill 400/600 faqat `ru` va `uz-cyrl` sahifalarida (lotin sahifada ~16 KB
    tejaladi). O'zbek harflari (o‘ g‘ ʼ ў қ ғ ҳ) Inter'da 4 qalinlikda tekshirildi (Playwright skrinshoti).
17. **Kritik CSS ichiga joylanmadi** (§6 "critical CSS inline"): 4 ta kichik CSS fayl, SW oldindan keshlaydi, WhiteNoise
    siqadi. Kerak bo'lsa keyin qilinadi.
18. **HTMX animatsiyasi ixtiyoriy**: global `.htmx-added { opacity: 0 }` select/option almashtirishlarini ham yashirib
    yuborardi — faqat `.hx-fade` nishonida ishlaydi (pastda).
19. **Glass**: `.card` da blur yo'q (orqasida kontent yo'q); `.glass` klassi faqat kontent ustidagi elementlar uchun,
    yorug' mavzuda va qo'llanmasa — blur'siz. Blur li element hech qachon harakatlanmaydi.
20. **Ikonkalar**: tashqi sprayt fayli (`<use href="/static/img/icons.svg#nom">`, keshlanadi, SW oldindan yuklaydi) —
    har sahifaga 15 KB inline SVG qo'shilmaydi. AI uchun `cpu` (uchqun/emoji yo'q). Telegram — `send`.
    Noma'lum nom (masalan, ma'lumotdan kelgan kategoriya ikonkasi) sahifani buzmaydi: `package` chiqadi va jurnalga
    ogohlantirish yoziladi; shablonlardagi nomlar va `CategoryIcon` qiymatlari testda tekshiriladi.
21. **Logotip ranglari** spetsifikatsiya palitrasiga o'tkazildi: `#132C4A → #14213D`, `#F5631A → #FF6B35` (design/logo/*.svg,
    favicon, `logo_mark.html`). PWA/favicon/Capacitor manba ikonkalari `scripts/make_icons.py` bilan qayta yaratildi
    (mijoz foni `#14213D`, menejer foni `#FF6B35`). Manifest: `theme_color #14213D`, `background_color #0B1426`;
    Capacitor `color` ikkala ilovada `#14213D`; `mobile/*/www` `npm run www` bilan yangilandi.
    **Qilinmadi**: `cd mobile && npm run assets && npm run native` — `mobile/package.json` Node ≥24 talab qiladi, muhitda
    Node 22. Node 24 bor kompyuterda: `cd mobile && npm ci && npm run assets && npm run sync` (Android/iOS ikonka va splash,
    `ic_launcher_background`, `android/.../assets/public`).

## Qo'shimcha tokenlar (tokens.css, "Qo'shimcha" bo'limi)

`--font-mono`, `--font-size-body` / `--line-height-body` (15/1.45 → desktopda 16/1.5), `--radius-xs` (8),
`--safe-left/right`, `--gutter` (16 → 24 planshetdan), `--header-h` (60 → 72), `--topbar-h`, `--bottom-nav-h` (64),
`--rail-w` (76), `--sheet-max-w` (480), `--halo`, z-index shkalasi (`--z-raised/sticky/header/nav/banner/sheet/toast/skip`),
ranglar: `--color-input-bg`, `--color-neutral-text`, `--color-outline-neutral`, `--color-outline-success`,
`--color-secondary-border(-hover)`, `--color-selected-fill`, `--color-radio-ring`, `--color-header-hover/border`,
`--color-scrim`, `--color-image-tile`, `--color-skeleton-shine`.

## 2–3-bosqich uchun: mavjud komponentlar

Shablonda: `{% load ui %}` → `{% icon "nom" %}` (`size=16|20|24`, `label="..."` — ma'noli ikonka, `class="..."`).
Holat: `<span class="{{ order|status_badge }}">{{ order.get_status_display }}</span>`
(`{{ quote|status_badge:"quote" }}`, `{{ code|status_badge:"inquiry" }}`, `{{ x|status_badge:"channel" }}`).

| Komponent | Klasslar / belgilash |
|---|---|
| Tugma | `.btn` (ikkilamchi) + `.btn-primary` / `.btn-secondary` / `.btn-ghost` / `.btn-danger` / `.btn-telegram` / `.btn-add`; `.btn-sm` / `.btn-lg` / `.btn-block` / `.btn-icon`; yuklanish `.is-loading` yoki `aria-busy="true"` (POST forma yuborilganda avtomatik; o'chirish: `form[data-no-loading]`) |
| Ikonka tugmasi | `.icon-btn` (44×44, chegarali) |
| Maydon | `.field` > `label.field-label` + input/select/textarea (52px) + `.help` + `.errorlist`; xato — `.field.has-error` yoki `aria-invalid="true"` |
| Rozilik | `label.check > input[type=checkbox] + span` |
| Segment | `.segmented` > `label > input[type=radio]` yoki `button[aria-pressed]` (5 ta bo'lsa `.is-5`); indikator JS bilan |
| Chip | `.chips` (`.chips-scroll` — gorizontal) > `.chip` (`aria-pressed` / `.is-selected` / ichida radio) |
| Garaj chipi | `{% include "includes/garage_chip.html" %}` |
| Miqdor | `.qty-stepper` > `button[data-step="-1"]` + `input[type=number]` + `button[data-step="1"]` |
| OTP | `<div class="otp" data-otp="id_code">` 6 × `<input inputmode="numeric" autocomplete="one-time-code">` + yashirin asl maydon; taymer `.otp-timer` |
| Rasm yuklash | `.upload[data-upload][data-i18n-remove="..."]` > `label.upload-add` (ichida `input[type=file]`, kamera ikonkasi, yorliq) |
| Kartochka | `.card` (`.card-compact`), bosiladigan — `a.card` / `.card-link`; daraja `.surface-1`, `.surface-3`, `.glass` |
| Variant kartasi | `.option-card` (`button[aria-pressed]` yoki ichida radio) > `.option-card-head` (badge + `.option-brand` + `.radio-dot`), `.option-card-number`, `.amount-row`lar, `.option-card-total` |
| Plitka | `.tile` (ikonka 24 + yorliq), keng "Qism so'rash" — `.tile.tile-primary` > `.tile-icon` |
| KPI | `.kpi-grid` > `a.kpi` (`.is-attention`) > `.kpi-label`, `.kpi-value[data-count-up]`, `.kpi-sub` |
| Belgi | `.badge` + `badge-info` / `badge-neutral` / `badge-soft-{info,success,warning,danger}` / `badge-outline-{neutral,success}` / `badge-original|analog|used`; `.badge-lg` |
| Bosqichlar | `ol.stepper` (`style="--steps:4"`) > `li.is-done|.is-current` > `.stepper-dot` + `.stepper-label`; `.stepper-count` ("2 / 4"); vertikal — `.stepper-vertical` |
| Vaqt chizig'i | `ol.timeline[data-animate]` > `li.is-done|.is-current|.is-cancelled|.is-returned` > `.timeline-title` + `.timeline-meta` |
| Summalar | `.amounts` > `.amount-row` (`.is-total`, `.is-highlight`) > `span` + `span`; narx matni `.price` |
| Ro'yxat qatori | `.list-rows` > `a.list-row` > ikonka + `.list-row-label` + `.list-row-value` + `chevron-right` (`.list-row-chevron`) |
| Jadval | `.table-wrap > table` (`.table-sticky-first`), `td.num` |
| Yopishqoq panel | `.sticky-bar` (> `.amounts` + `.sticky-bar-actions`); narx "tiq"i — `[data-tick]` (matn o'zgarsa avtomatik) |
| Varaq | `<dialog class="sheet" id="x">` > `.sheet-grabber` + `.sheet-head` (`h2.sheet-title` + `.icon-btn.sheet-close[data-sheet-close]`) + `.sheet-body`; ochish — `[data-sheet-open="x"]` yoki `zapSheet.open("x")`; desktopda menyu — `data-menu-desktop` |
| Toast | Django `messages` avtomatik; JS: `zapToast("matn", "success|info|warning|error")` |
| Banner | `.banner` + `.banner-{success,warning,danger,info}` (ikonka + matn) |
| Bo'sh holat | `.empty-state` (`.is-entering`) > `.empty-state-icon` + `h2.empty-state-title` + `p.empty-state-text` + bitta `.btn-primary` |
| Skelet | `.skeleton` (+ `.skeleton-img`, `.skeleton-line`) |
| Diagrammalar | `ul.chart-bars[role=img][aria-label]` > `li[style="--v:.42"]` > `span` + `b`; `ol.chart-columns` > `li[style="--v:.6"]` (`.is-off`) > `b` + `span` |
| Qism rasmi | `{% load catalog_tags %}{% part_picture obj "thumb|card|large" %}` → `.part-picture` (`--thumb` 96px 1:1, `--card`/`--large` 4:3, `--empty` — ikonkali plitka); fon `#EAF0FA` ikkala mavzuda. Kategoriyalar: `{% category_tree depth=1 as groups %}` (`name`, `icon_name`, `part_count`, `subcategories`, `get_absolute_url`) |
| Animatsiya | ro'yxat navbati `.stagger-in`; HTMX — nishonga `.hx-fade` + `hx-swap="innerHTML swap:120ms settle:200ms"`; sahifa o'tishi avtomatik (View Transitions) |
| Qobiq bloklari | mijoz: `{% block site_header %}` (ichki sahifa — `includes/inner_header.html`), `{% block bottom_nav %}`, `{% block site_footer %}`, `{% block body_class %}`; menejer: `back`, `heading`, `topbar_sub`, `topbar_action`, `bottomnav`, `topbar` |

Eski nomlar hali ishlaydi (2–3-bosqichda olib tashlanadi): `.btn-accent` (= primary), `.btn-outline` (= secondary),
`.btn-link`, `.btn-ghost-danger` (= danger), `.btn-xl`, `.alert*` (= banner), `.notice`, `.form-field`, `.chip.on`,
`.timeline li.done/.current`, `.totals-bar`, `.counter`, `.msg`, `.banner-warn/.banner-pay`, `.kv`, `.quote*`.

### 2-bosqich (mijoz) — sahifalar bo'yicha
- **Bosh sahifa**: hero (eyebrow badge, H1, tezkor forma kartasi), qism raqami qidiruvi, `.tile` lar (keng `tile-primary`
  + 2×2), "qanday ishlaydi" (desktopda 01–04 ustunlar), ishonch bloklari, katalog kartalari, Telegram kartasi.
  `.hero`, `.steps`, `.trust`, `.truck-banner` — eski uslublar.
- **So'rov ustasi**: pastki menyu allaqachon yashirin. `wizard-progress` → `.stepper`; navigatsiya → `.sticky-bar`
  (Orqaga 112px + asosiy); 2-qadam — `garage_chip`, `.qty-stepper`, `.upload`, `.btn-add`; 3-qadam — `.segmented`.
  Sarlavha: `inner_header.html` (`meta="2 / 4"`). `site.js` dagi `data-progress`, `data-prev/next` mantiqi saqlansin.
- **Narx variantlari**: `.quote` → `.option-card`; `.totals-bar` → `.sticky-bar` + `.amounts` (`[data-tick]` qo'shing);
  planshetda 300px o'ng ustun. `site.js` `initQuoteForm` `data-goods/shipping/total/advance` atributlariga tayanadi.
- **Buyurtma kuzatish**: `ol.timeline` (`done/current` → `is-done/is-current`, `data-animate`), muddat kartasi, `.amounts`,
  to'lov kartasi (`_pay_card.html`, `pay-*` uslublari tokenlashgan), qaytarish — `.btn-danger`.
- **Katalog / qism**: `part_card.html` (telefonda 96×96 ro'yxat), `.chips-scroll` filtrlar, `.skeleton`, `.empty-state`
  ("So'rov yuborish" bilan), garaj segmenti.
- **Kirish / kabinet / garaj**: `.otp`, `.btn-telegram`; kabinetda til — 4 segment, mavzu — `[data-theme-set]` 3 segment
  (To'q / Yorug' / Tizim — yangi matnlar kerak bo'ladi), `.list-rows`.
- **Ma'lumot sahifalari**: sahifa chiplari, `.prose` (H1 26, matn 15/1.45), desktopda chap ro'yxat.
- **Emoji qoldiqlari** (sahifa matnida): `orders/public.html` ("✈"), `orders/return.html` ("⚠"), `pages/page.html` ("⚠️"),
  `catalog/part.html` va `part_card.html` dagi "≈" (bu belgi, emoji emas — qolishi mumkin), `cabinet.html` / `home.html` "→".

### 3-bosqich (menejer)
- **Bosh sahifa**: `.counter` → `.kpi-grid` / `.kpi` (`data-count-up`), 3 tezkor amal, `chart-bars` (kanallar),
  `chart-columns` (hafta), so'nggi so'rovlar. `topbar_sub` sanasi bor.
- **Ro'yxatlar**: status chiplari `.chips-scroll`, kanal `.segmented`; kartochkada `status_badge` allaqachon ishlatilgan.
- **So'rov / buyurtma tafsiloti**: tugmalardagi emoji ikonka bilan almashtirildi; qolgan emoji (ma'lumot qatorlari):
  `inquiry_detail.html` (✈ 💬), `order_detail.html` (✈ 📚 ⚠️ 💬 −), `staff_list.html` (✈ 🔔 🔕 ⛔), `more.html`
  (menyu — `.list-rows` + ikonkalar), `dashboard.html` (💳 banner), `partials/assistant_*` (✦ ⌕ 🔒 🚗), `quote_form.html` (🔧 ✈ legend).
- **Formalar**: `manager/partials/field.html` (`.field` + `.label`) yangi maydon uslubini oladi; `.form-group` → kartochka;
  jonli hisob `.preview` → ko'k chegarali karta. Saqlash — `.sticky-actions` → `.sticky-bar`.
- **Xodimlar, sozlamalar, bayramlar, kurslar**: `.list-rows`, `.segmented` (yil), `.table-wrap` (planshetda jadval).

## Yangi tarjima matnlari (msgid)
- `Dark theme` — mavzu tugmasining `aria-label` i (mijoz va menejer sarlavhasi; `aria-pressed` bilan).
- `Share my phone number` — Mini App kirish sahifasidagi tugma (emoji'siz; eski `📱 Share my phone number` bot klaviaturasida
  ishlatilishda davom etadi).

Mavjud matnlar qayta ishlatildi: pastki menyuda `Account` (uz "Hisob", ru "Учётная запись" — ruschasi pastki menyuda 2 qatorga
o'tadi; "Кабинет" qisqaroq bo'lardi — tarjimani yangilash tavsiya etiladi), `Home`, `Catalogue`, `Orders`, `Requests`, `More`,
`Quick add`, `Notifications`, `Business settings`, `Language`, `Search`, `Close`, `No internet connection`, `Try again`,
`Write in Telegram`, `Back`, `Request a part`, `Find my order`, `Server error`.

## 3-bosqich (menejer paneli) — bajarildi

Barcha `templates/manager/**` sahifalari yangi komponentlarga o'tkazildi, emoji yo'q (`{% icon %}`), `manager.css` noldan
qayta yozildi (eski `.counter`, `.quote`, `.preview`, `.menu`, `.rates-grid`, `.msg`, `.fold`, `.form-group` (eski),
`.sticky-actions` va h.k. o'chirildi). Biznes mantiqi o'zgarmadi; Python'da faqat ko'rinish konteksti qo'shildi.

**Yangi fayllar**: `manager/partials/inquiry_filters.html` (qidiruv + holat chiplari + kanal segmentlari),
`quote_card.html` (variant kartasi), `ship_icon.html` (olib kelish usuli ikonkasi), `staff_flags.html`;
test: `apps/manager/tests/test_design_phase3.py`.

**Python (faqat ko'rinish uchun)** — `apps/manager/views.py`:
- `dashboard`: `inq` / `orders` hisoblagichlari (eski `inquiry_cards` / `order_cards` o'rniga), `channel_chart`
  (oxirgi 30 kun, kanallar bo'yicha), `week_chart` (oxirgi 7 kun; dam olish va bayram kunlari `is-off`).
  Diagramma ulushi (`--v`) view'da nuqtali satr qilib beriladi — `ru` tilida `0,5` bo'lib CSS buzilmasin.
- `_inquiry_filtered()` — ro'yxat filtri bitta joyda; `inquiry_list` oxirgi filtrni sessiyaga yozadi
  (`manager_inquiry_list_qs`), so'rov sahifasi planshetda shu filtr bo'yicha 30 ta so'rovni chap ustunda ko'rsatadi (`sidebar`).
- `order_detail`: `claims` (select_related) va `pending_claims` soni. `price_preview`: `shipping_method` (ikonka uchun).
- `ui.js` ga qo'shildi: `window.zapSegmentsRefresh(scope)` — AI yordamchi radio'ni JS bilan tanlaganda segment indikatori.
- `scripts/responsive_audit.mjs`: menejer sahifalari ro'yxatiga to'lov xabarlari, QR, AI xarajat, sozlamalar, xodimlar.

**Chetlanishlar va qarorlar**
1. **Planshet "ro'yxat + tafsilot" faqat ≥1024px** (76 rail + 348 ro'yxat + tafsilot). 768px da 348px ro'yxatdan keyin
   tafsilotga ~370px qoladi — narx shakli sig'maydi; 768 da tafsilot to'liq kenglikda, kartochkalar 2 ustunda.
   Ro'yxat sahifasida (≥1024) o'ng tomonda "So'rovni tanlang" bo'sh holati.
2. **2 ustun — container query** (`.detail`, `.quote-form`, `.dash-main`): ustunlar sahifa emas, blok kengligiga qarab
   (≥720 / ≥640) yoqiladi. Natija: 768 (ro'yxatsiz) — 2 ustun; 1024 (ro'yxat bilan, ~530px) — 1 ustun; 1366 — 2 ustun.
   "Jonli hisob ikkala ustun bo'ylab" — variant shaklida "Qism" | "Yetkazish" yonma-yon, hisob kartasi ostida to'liq kenglikda.
3. **Yopishqoq panelli sahifalarda pastki menyu yashirin** (<1024): so'rov sahifasi ("Topilmadi" + "Narxlarni yuborish"),
   tez qo'shish, sozlamalar ("Saqlash"). Mijoz sayti bilan bir xil qoida; orqaga — yuqori paneldagi tugma.
   ≥768 da panel suzuvchi karta (radius 20), tugmalar o'ngda.
4. **"Topilmadi" holat kartasidan yopishqoq panelga ko'chdi** (spetsifikatsiya bo'yicha). "Aniqlik kerak" va "Rad etdi" —
   pastki varaqlar (bottom sheet). "Boshqa olib kelish usuli bilan nusxa" — varaq (usul ikonkalari bilan).
5. **Kurslar**: spetsifikatsiyada "har valyuta — bitta maydon + yopishqoq Saqlash". Backend bitta POST da bitta kurs qabul
   qiladi (biznes mantiqiga tegmaslik uchun) — har qator o'z formasi va ✓ tugmasi bilan (bugungi sana); boshqa sana uchun
   "Boshqa sana uchun kurs" ochiluvchi bo'limi (eski to'liq forma).
6. **Bosh sahifa KPI**: yangi so'rovlar (pastida "ko'rib chiqilmoqda"), avans kutilmoqda ("tasdiqlash kerak" — QR to'lovlar),
   yo'lda (avans olingan…bojxona; pastida "yetib keldi"), qaytarishlar ("pul qaytarish kerak"). Eski "aniqlik kerak",
   "narx yuborildi" hisoblagichlari olib tashlandi — ular ro'yxatdagi holat chiplarida. Kanal diagrammasi — oxirgi 30 kun.
7. **Bitta asosiy tugma** qoidasi: so'rov sahifasida variant shakli ochiq bo'lsa "Variantni saqlash" ham to'q sariq
   (shakl ichidagi asosiy amal); yopishqoq "Narxlarni yuborish" variant bo'lmasa o'chiq.
8. **Bekor qilish**: tasdiq kutayotgan QR to'lov bo'lsa — ogohlantirish banneri + tugma `disabled` (servis ham rad etadi);
   HTMX hisobida ham ogohlantirish (`calc.pending_claims`). **Viloyatga yetkazish narxi** formasi har qanday faol
   buyurtmada ("Oldindan to'lov o'zgarmaydi" izohi; istisno — "chegara yetkazish bilan" qoidasi va hali to'lov yo'q).
9. **Son o'zgartirish**: `confirm_resend` belgisi faqat qismda variant bor va holat "narx yuborildi" bo'lsa; son — `.qty-stepper`.
10. **Tabular raqamlar**: Inter'da `tnum` chiziqchani raqam kengligiga cho'zadi (`Z - 2026 - 000040`) — so'rov/buyurtma
    raqami, qism raqami (`.req-num`, `.option-card-number`, `.part-no`) oddiy raqamlarda; summalar va sanalar — tabular.
11. **Kechikkan yangi so'rov** (2 soatdan ortiq): chap chetda qizil chiziq + yosh qizil matnda (faqat rang emas — matn ham).
12. **Xodimlar**: telefonda ro'yxat qatorlari (avatar, ism, @login · telefon, Telegram/bildirishnoma, rol belgisi),
    ≥768 — jadval. Sarlavhada "Faqat egasi" belgisi (to'q ko'k fonda ikkala mavzuda bir xil rang).
13. **Nusxa olish**: tugma ikonkasi 1,2 s "check" ga almashadi + "Nusxa olindi" toast (eski "✓" matni o'rniga).
14. **Kirish sahifasi**: logotip belgisi, domen, karta ichida forma, pastda mavzu tugmasi (yuqori panel yo'q).
15. AI yordamchi: `cpu` ikonkasi, "Ajratish" + "Katalogdan topish" tugmalari, nomzodlarda ishonch chizig'i (chapda rang +
    foiz matni), tanlangan nomzod — ko'k halo; to'ldirilgan maydon — 1,6 s yashil halqa (faqat opacity).

16. **Kanal filtri** (5 segment): blok kengligi <440px bo'lsa (telefon, planshetdagi 348px ro'yxat) — faqat ikonka
    (globus / send / telefon / kamera, "Barchasi" — panjara), yorliq ekran o'quvchi va `title` uchun; kengroqda — matn.
    4 tildagi yorliqlar 5 segmentda 60px ga sig'maydi (spetsifikatsiyadagi 12px ham yetmaydi).
17. Xodimlar jadvali ≥768; <1024 da tahrirlash ustuni yashirin (ism — havola).

**Tekshiruv**: `scripts/responsive_audit.mjs --only manager --langs uz,ru` — 19 sahifa × 17 qurilma × 2 til (612 tekshiruv):
to'liq yurish — qorong'i 7, yorug' 1 muammo (QR belgisi 280px da, ochilayotgan chevron 2–3px) → tuzatildi; tuzatishdan keyin
muammoli qurilmalarda (fold, 320, 360, 375, iPad Air yotiq, iPad Pro) qayta — 216/216 ikkala mavzuda, 0 muammo.

**Yangi tarjima matnlari (msgid)** — `.po` ga qo'shilmadi (makemessages + tarjima kerak):
`%(days)s days`, `Add another option`, `All caught up`, `Another shipping method`, `Calculation`, `Choose a request`,
`Confirm or reject pending payments first.`, `Customer's link`, `Customer, vehicle, parts and the price form open here.`,
`Day off or holiday`, `Decrease`, `Increase`, `Enter today's rate for each currency. Prices of new options are calculated with the latest rate.`,
`Last 7 days`, `No new requests are waiting for an answer.`, `Nothing will be refunded`,
`Orders appear here when a customer accepts the prices.`, `Other status`, `Owner and administrators`, `Owner only`,
`Phone, Telegram or Instagram request`, `QR payments with receipts`, `Quick actions`, `Rate for another date`,
`Requests by channel`, `Requests in the last 7 days`, `The advance payment does not change.`,
`The part data of %(name)s %(number)s is copied; enter the shipping price and lead time for the new method.`,
`The shipping prices of the options are recalculated for the new quantity.`,
`Try another filter or search by number, phone, VIN or part.`, `Vehicle and parts`, `arrived`, `being reviewed`,
`refunds due`, `to confirm`. `Send the updated prices to the customer again` — formada bor edi,
`.po` da tarjimasi tekshirilsin.

## 2-bosqich (mijoz sahifalari) — bajarildi

Barcha mijoz shablonlari (`base`, `includes/`, `pages/`, `inquiries/`, `orders/`, `catalog/`, `customers/`, `telegram_app/`,
`404`) yangi komponentlarga o'tkazildi; eski klasslar (`.btn-accent/.btn-outline/.btn-link`, `.alert*`, `.notice`,
`.form-field`, `.totals-bar`, `.kv`, `.quote*`, `.wizard-progress`, `.vehicle-item`) va emoji (✈ ⚠ ⚠️ →) ishlatilmaydi
(test: `apps/pages/tests/test_customer_design.py`). `site.css` qayta yozildi: qobiq + sahifa bo'limlari, eski sahifa
uslublari o'chirildi. Biznes mantiqi o'zgarmadi.

**Yangi/qayta yozilgan fayllar**: `includes/page_headers.html` (ichki sahifa: telefonda "orqaga" sarlavhasi, desktopda
to'liq sarlavha), `includes/form_field.html` (vidjet bo'yicha: `.check`, radio → `.segmented` / `.chips` /
`stacked=1` → `.radio-list`, fayl → `.upload` oldindan ko'rish bilan), `includes/part_card.html` (butun karta — bitta havola),
`catalog/_garage_bar.html`, `inquiries/_vehicle_rows.html`, `customers/_otp.html`, `pages/_info_base.html`, `pages/_cta.html`;
o'chirildi: `pages/_page_header.html`.

**JS (`site.js`)**: usta — qadam animatsiyasi (oldinga/orqaga yo'nalishli `translateX` + `opacity`), stepper `is-new`
chizilishi, sarlavhadagi "N / 4", avtomobil xulosasi (2-qadam chipi, desktop chap panel), `[data-goto]` "Tahrirlash",
4-qadamda uchta xulosa kartasi; qism qatorlari qayta raqamlanganda `aria-describedby` ham; garajdan tanlash — chiplar;
`[data-back]` (shu saytdan kelingan bo'lsa — tarix bo'yicha orqaga); galereya + lightbox (`initGallery`); OTP shakli
(6 raqam to'lmaguncha "Kirish" o'chiq, qayta yuborish 60 s taymeri); brauzer garaji kartalari yangi ko'rinishda.
`formatAmount` endi server bilan bir xil ajralmas bo'shliq ishlatadi (narx "tiq"i yuklanishda bekorga ishlamaydi).
`payment.js`: QR kattalashtirish — `ui.js` pastki varag'i (`dialog.sheet`), nusxa tugmasi ikonkani saqlaydi + toast.

**Python (faqat ko'rinish konteksti)**: `orders/views.py` `_timeline()` — vaqt chizig'i bosqichlariga holat jurnalidan sana;
bekor qilingan/qaytarilgan buyurtmada jurnalda bor bosqichlar "o'tgan" va oxirida yakuniy (qizil/kulrang) nuqta (§3.5).
`customers/views.py` `cabinet` — `active_order` (eng so'nggi faol buyurtma kartasi uchun).
`scripts/responsive_audit.mjs`: so'rov ustasi qadamlari `section[data-step]` bo'yicha (miqdor tugmalari ham `data-step` ishlatadi).

**Chetlanishlar va qarorlar**
1. **Ichki sahifa sarlavhasi** (§3.8 "Inner pages: back + title"): so'rov ustasi, variantlar, buyurtma, qaytarish, qism,
   ma'lumot sahifalarida telefon/planshetda (<1024) "orqaga" sarlavhasi, desktopda to'liq menyu (ikkala `<header>` DOM da,
   biri CSS bilan yashirin — `view-transition-name` to'qnashmaydi). Buyurtma/so'rov sarlavhasida faqat raqam (to'liq "Buyurtma
   B-2026-000011" + uzun holat belgisi 390px ga sig'masdi); belgi <480px da sahifa sarlavhasi yonida, 480–1023 da ichki sarlavhada.
2. **Bosh sahifa**: "14 ta viloyatga" o'rniga "O'zbekistonning barcha viloyatlariga taksi yoki kuryer orqali" (son yozilmaydi).
   "Qanday ishlaydi" 5 emas 4 qadam (spetsifikatsiya): so'rov → narx → avans (foiz sozlamadan) → muddat (kun sozlamadan).
   Ishonch bloklari: telefonda 2×2 emas, ro'yxat (matnlar uzun, 170px ustunda 8–10 qatorga cho'zilardi), ≥640 — 2×2, ≥1024 — 4.
   4-blok "VIN bo'yicha tekshiriladi" qo'shildi (spetsifikatsiyada 4 ta, eski sahifada 3 ta edi). **Kategoriya plitkalari**
   (`category_tree depth=1`, barcha guruhlar, ikonka + qismlar soni) — telefonda 2 qatorli gorizontal lenta (scroll-snap),
   planshetda 4, desktopda 5 ustun. "Yuk mashinalari" plitkasi `truck-bus` kategoriyasiga olib boradi. Telegram kartasi
   `biz.telegram_username` yoki bot nomi bo'lsa chiqadi (hech biri bo'lmasa — yo'q).
3. **So'rov ustasi**: "Transport turi" `select` bo'lib qoldi (spetsifikatsiyada segment) — u HTMX bilan markalar ro'yxatini
   yangilaydi va turlar soni bazadan keladi. 2-qadamdagi chip garaj sahifasiga emas, 1-qadamga qaytaradi (to'ldirilgan
   avtomobil xulosasi — foydaliroq). Mockup taklifi (yangi qism kartasida faqat nom va raqam) qilinmadi — 5 maydon darhol
   ko'rinadi (§7 ruxsat beradi). Desktopda yuborish/keyingi tugmalari forma ostida o'ngda (yopishqoq emas).
4. **Narx variantlari**: telefonda yopishqoq panel ixcham — Tovar | Yetkazish bir qatorda, keyin Jami va Avans (N%) ajratilgan
   qatori, keyin tugma (to'rt qator ustma-ust ekranning 40% ini egallardi). Desktopda variantlar 2 ustun, 3+ variant — 3 ustun,
   "Kerak emas" — to'liq kenglikdagi ingichka karta. Variant kartasidagi olib kelish usuli va muddati ikki qatorda.
5. **Buyurtma sahifasi**: telefonda to'lov kartasi birinchi (to'lov kerak bo'lsa — asosiy harakat), keyin sana, holat,
   summalar... (spetsifikatsiyada to'lov summalardan keyin). Desktopda to'lov kartasi keng chap ustunda (420px o'ng ustunda
   QR + forma juda uzun bo'lib, chap ustun bo'sh qolardi); o'ngda hisobotlar, summalar, yetkazish, qaytarish.
   "Men to'ladim" ochiq bo'lsa sarlavha-tugma ikkilamchi ko'rinadi (ekranda bitta asosiy tugma). QR kodlar telefonda 3 ustun,
   bosilsa pastki varaqda oq fonda katta kod + summa + izoh + "Saqlash". `[QABUL QILUVCHI]` kabi ma'lumot faqat sozlamadan.
6. **Qaytarish sahifasi**: qism bo'yicha jadval o'rniga kartalar (390px da "Qaytariladi" ustuni ekrandan chiqardi);
   sabab — ustma-ust radio qatorlari (uzun yorliqlar). Qoidalar va namunalar — `return_commission_rule.html` va sozlamalar.
7. **Katalog**: telefonda filtrlar (tur, marka, model, yil) yig'iladigan "Filtrlar" chipi ostida, kategoriyalar — chiplar
   (tanlangan guruhda ichki kategoriyalar ikkinchi qatorda); desktopda chap 260px ustun: yig'iladigan guruhlar daraxti
   (`only_with_parts=True`, sonlar bilan) + filtr shakli. **Skelet** qo'llanmadi — katalog HTMX bilan emas, oddiy sahifa
   o'tishi (View Transitions) bilan ishlaydi; o'rniga natijalar `stagger-in` bilan chiqadi. Qism kartasi telefonda ro'yxat,
   ≥640 da panjara; kartada "So'rash" tugmasi olib tashlandi (butun karta — havola; so'rash qism sahifasida).
8. **Qism sahifasi — galereya**: 4:3 asosiy rasm (telefonda ekran chetidan chetigacha), scroll-snap bilan surish + nuqtalar,
   planshet/desktopda kichik rasmlar lentasi va (≥1024) sichqoncha bilan ko'rinadigan strelkalar, ← → klaviatura;
   bosilsa to'liq ekranli lightbox (`<dialog>`, qora fon, surish, strelkalar, Esc / pastga surish bilan yopiladi, fokus
   qaytadi; ko'rilgan rasm sahifada ham tanlanadi). JS'siz: lenta barmoq bilan suriladi, rasm havolasi katta JPEG ni ochadi.
   Rasm yo'q bo'lsa — kategoriya ikonkali plitka. "Garajga mosligi" eslatmasi: aniq moslik hisoblanmaydi (garaj bilan
   solishtirish yo'q) — "So'rovga VIN qo'shing, menejer tekshiradi" eslatmasi.
9. **Kirish**: Telegram bosqichi sarlavhasida "tavsiya etiladi" belgisi, tugma "Telegramni ochish"; kod bosqichida telefon
   qatori + "Boshqa raqam", 6 katak OTP (JS'siz — oddiy maydon), "Kirish" 6 raqam kiritilguncha o'chiq, qayta yuborish
   taymeri 60 s (server ham 1 daqiqa cheklaydi). Telegram tasdiqlagandan keyingi 6 xonali kod ham OTP kataklarida.
10. **Kabinet**: profil kartasi (tahrirlash — ochiladigan shakl), faol buyurtma kartasi (bosqichlar soniga teng bo'lakli
    progress, kutilayotgan sana, qolgan summa), buyurtmalar, so'rovlar ("Narxlar yuborildi" so'rovida "Variantlarni tanlang"),
    sozlamalar: garaj, til (4 segment — havolalar), mavzu (To'q / Yorug' / Tizim — `[data-theme-set]`, JS kerak), chiqish.
    Desktopda chapda 240px menyu.
11. **Garaj**: tahrirlash tugmasi yo'q (backendda tahrirlash amali yo'q — faqat tanlash/o'chirish/qo'shish).
    "Avtomobil qo'shish" — chiziqli tugma, bosilganda shakl ochiladi (garaj bo'sh bo'lsa ochiq).
12. **Ma'lumot sahifalari**: oltita sahifa (yetkazish, to'lov, qaytarish, aloqa, oferta, maxfiylik) chiplarda / desktopda chap
    ro'yxatda (spetsifikatsiyada beshta). Avans foizlari va namunalar — kartalar (jadval o'rniga), formula — ajratilgan qator,
    "qanday to'lash" — raqamlangan qadamlar, qaytarish holatlari — ikonka kartalari. Huquqiy matn 14/1.6, bandlar raqamlangan
    (`## ` sarlavhalar avtomatik 1., 2., ...). Qoralama belgisi — `.banner-warning` (⚠️ emoji o'rniga).
13. **Oflayn sahifa** o'zgarmadi (1-bosqich, §5.1 dagi "keshlangan buyurtmalar" yo'q — 14-band).
14. **Bosish maydoni**: matn ichidagi havolalar (non-kroshka, qism kategoriyasi) `min-height/min-width: 44px` + manfiy margin.
15. **Planshet (768–899) bosh sahifa hero** bir ustunli (forma ≤560px): spetsifikatsiyadagi ikki ustun 768 da matnga ~270px
    qoldirib, sarlavha 3–4 qatorga bo'linardi; ikki ustun ≥900px dan. **Buyurtma sahifasi 768–1023 da** to'lov kartasi bo'lsa
    bitta ustun (≤640px) — QR, nusxa qatorlari va "To'ladim" shakli 350px ustunga sig'maydi; to'lov kerak bo'lmasa — 2 ustun.
16. **Radio segmentlari ≤4 variant** (5 ta — chiplar): to'lov ilovasi (QR'lar + "Boshqa") 5 ta bo'lganda yorliq so'z
    o'rtasidan bo'linardi. Planshetda so'rov ustasi paneli suzuvchi karta (radius 20, pastdan 12px).
17. **Katalog chap ustuni yopishqoq emas**: 20 guruhli daraxt + filtr shakli ekrandan baland; yopishqoq + ichki aylantirish
    shaklni kesib qo'yardi.

**Yangi tarjima matnlari (msgid)** — `.po` ga qo'shilmadi:
`From the UAE, China and Russia to order`, `Trucks`, `Checked by VIN`, `Parts catalogue`,
`Delivery to all regions of Uzbekistan by taxi or courier`, `The manager will contact you with prices.`,
`Check the request before sending.`, `Recipient`, `Card number`, `Maybe you are looking for`, `Settings`, `Theme`, `Dark`,
`Light`, `System`. 3-bosqich bilan umumiy (u yerda ham yangi): `Nothing will be refunded`, `Decrease`, `Increase`.

## Yakuniy tuzatishlar (yakuniy QA, 2026-12-17)

Yakuniy ko'rikdagi 19 ta nuqson tuzatildi. Biznes mantiqi o'zgarmadi.

**Yuqori**
1. **Server o'chirgan tugmalar** (`manager.js`): `pageshow` endi barcha `button[disabled]` larni yoqmaydi. Ikki marta
   yuborishdan himoya faqat hozir faol tugmalarni o'chiradi va ularga `data-locked` qo'yadi. Yuborish to'xtatilgan
   bo'lsa (`defaultPrevented`) hech narsa o'chirilmaydi. Belgilangan tugmalarni faqat `ui.js` qayta yoqadi, faqat bfcache'dan
   qaytganda (`event.persisted`). `payment.js` va `site.js` ham `data-locked` ishlatadi. Server tomonidagi rad etish saqlangan.
2. **Telegram Mini App kontrasti**: yangi `static/js/contrast.js` (WCAG formulasi, `pick`/`adjust`, `telegramTheme`).
   Mini App'da Telegram rangi sirtlar (fon, karta, maydon) uchun olinadi. Matn, havola, ko'k tanlov va holat matnlari
   shu sirtlarning barchasida (surface-3 va glass bilan) AA darajasiga yetishi shart: matn 4.5:1, UI 3:1.
   Yetmasa token qiymati olinadi. Token ham yetmasa, yorqinligi to'g'rilangan rang olinadi. Asosiy matn umuman o'qilmaydigan
   mavzuda sirtlar ham tokenlardan olinadi. Tanlangan chipda Telegram tugma juftligi
   faqat ikkala shart bajarilsa olinadi (masalan, standart yorug' `#2481cc` + oq = 4.13 — olinmaydi). Test:
   `node scripts/contrast_test.mjs` (201 tekshiruv, pytest'dan ham chaqiriladi).
3. **"Men to'ladim" xatolari**: shakl manzili `…#pay-form`, shuning uchun JS'siz ham sahifa shaklga tushadi. Shakl boshida
   `role="alert"` xulosa banneri chiqadi. Xato toasti `messages.error` orqali keladi. `payment.js` birinchi xato maydonga
   fokus beradi. Mijoz tomonidagi tekshiruv `data-validate` (`ui.js` `zapForm`) orqali ishlaydi va server qoidalari bilan bir xil:
   summa majburiy va noldan katta (`pattern`), ilova majburiy, chek majburiy (`data-msg-required` — formadagi matn).

**O'rta**
4. Yopishqoq panel: chap forma `flex: none`, faqat asosiy tugma torayadi (2 qator, so'z bo'linmaydi). <390px da asosiy
   tugma ikonkasiz, ikkilamchi tugma ≥96px. 280–390px oralig'ida 4 tilda kesishish yo'q.
5. Kurs toasti: `core.utils.format_decimal` (`12 650`, `12 650.5`), eksponent yo'q.
6. **Maydon ostidagi xatolar** (brauzer pufakchasi o'rniga): `ui.js` → `window.zapForm` (`validate`, `focus`, `setError`,
   `clearError`). Xatoda maydon qizil chegara (`.has-error`) va `aria-invalid` oladi, ostida xabar chiqadi. Xabar `aria-describedby`
   bilan bog'lanadi. Matnlar `<html data-i18n-*>` dan olinadi (`includes/form_i18n.html` — Django'ning o'z msgid'lari, server
   xatolari bilan bir xil). Yozish yoki tanlash xatoni tozalaydi. Xato maydon ekran o'rtasiga darhol suriladi (silliq aylantirish
   `pwa.js revealFocused` bilan to'qnashib, yorliqni sarlavha ostida qoldirardi). Radio guruhi, rasm yuklash va katakcha ham
   qizil chegara oladi. Ishlatilgan joylar: so'rov ustasi (qadamlar: VIN, telefon, ustaxona — `site.js customCheck`),
   garaj (VIN `pattern`), qaytarish, kabinet profili, kirish (telefon), "To'ladim".
7. `.form-grid`: maydonlar orasidagi masofani `row-gap` beradi, grid ichidagi maydonning pastki chekkasi 0, grid ostida 16px.
8. Kontrast: `.note` ichidagi havola `--color-accent-text` oladi (yorug'da 5.66:1). Yangi token `--color-price-strong`:
   yorug'da `#B43C0B` (oqda 5.85, surface-2 da 4.93), qorong'ida `#FF6B35`. U surface-2 va yumshoq fondagi narxlar uchun:
   qaytarish kartasi jami, `.amount-row.is-highlight`. `--color-price` (#C2410C) spetsifikatsiyadagidek qoldi.
   `.preview-error` qattiq sirtda, qizil chegara bilan turadi. Kirish sahifasidagi ".uz" `--color-text-muted` oladi
   (to'q sariq — faqat CTA va narx).
9. **403**: `handler403 = apps.core.views.permission_denied`. Menejer panelida panel qobig'i ishlatiladi: `manager/403.html`,
   "Faqat egasi" yoki "Ega va administratorlar" belgisi (`PermissionDenied("owner"|"admin")`), rol va "Bosh sahifaga" havolasi.
   Saytda `403.html` (404 tuzilishida). CSRF xatosi `403_csrf.html` — mustaqil sahifa (500 kabi), ikkala mavzuda.
10. Pastki menyu yorlig'i so'z o'rtasidan bo'linmaydi: `word-break: keep-all; hyphens: none`. Shrift <390px da 10.5px,
    <360px da 10px, <310px da 9px. Chap panel ichki kengligi 68px (eng uzun "Буюртмалар" 64px, "созламалари" 66px).
    Tavsiya: ru tarjimada "More" → "Ещё" ("Подробнее" ma'nosi boshqa).

**Past**
11. Raqam-identifikatorlar (`.pay-ref`, `.part-number`, `.option-card-number`, `.part-card-meta`, `.part-sub`, `.page-meta`,
    ichki sarlavha meta) oddiy raqamlarda yoziladi, shuning uchun chiziqcha cho'zilmaydi. Matn o'zgarmaydi. VIN tabular qoldi.
12. Olib kelish usuli ikonkasi: `manager/partials/ship_icon.html` (`size` parametri bilan). Havo — `plane`, avto — `truck`,
    temir yo'l — `train-front`, dengiz — `ship`, kuryer va boshqa — `package`. Mijoz buyurtma sahifasida ham ishlatiladi.
    Spraytga `train-front` va `ship` qo'shildi (97 ikonka).
13. Ko'plik: bosh sahifa KPI, "N kun", "N so'rov", AI nomzod muddati va variant kartasidagi muddat `blocktranslate count` bilan
    yoziladi (to'liq ibora).
14. Django'ning o'z xato matnlari (uz_Cyrl katalogi yo'q) `apps/core/django_messages.py` da (`gettext_noop`/`ngettext_lazy`)
    yig'ildi. `makemessages` ularni oladi, tarjimasi `locale/uz_Cyrl` da bo'ladi. Test: msgid'lar Django'nikiga harfma-harf teng.
15. Menejer buyurtmasida bitta to'q sariq tugma (`primary_action`) bor. Ustuvorlik: kutilayotgan to'lov xabari (faqat birinchisi),
    keyin "To'lovni saqlash" (avans to'lanmagan bo'lsa), keyin "Avansni tasdiqlash", keyin keyingi holat. Qolganlari ikkilamchi.
16. **View Transitions xatosi**: sababi — `@view-transition` qoidasi faqat tashqi CSS'da edi. Chromium yangi sahifaning uslubini
    CSS yuklanmasdan oldin bir marta hisoblaganda o'tishni "ViewTransition opt-in disabled" bilan bekor qilardi.
    Endi `<head>` boshida `<style>@view-transition{navigation:auto}</style>` turadi (ikkala qobiqda). 30+ o'tishda 0 xato
    (oldin ~80%).
17. Footer havolalari va `.section-link` `min-width: 44px` oldi.
18. Fold 280: `.pay-card` `grid-template-columns: minmax(0,1fr)`, buyurtma raqami <300px kartada 16px. Ortiqcha 2px yo'qoldi.
19. Ro'yxatdan o'tmagan mijoz garajida JS'siz "Avtomobil qo'shish" bloki ko'rinmaydi (`js-only`).
- "Rasmsiz analog kartasi": `catalog/part.html` → `includes/part_card.html` → `part_picture` → `_placeholder` yo'li
  qayta tekshirildi. Rasmsiz qism ikkala o'lchamda (thumb, card) kategoriya ikonkali plitka oladi. O'zgartirish kerak emas.

**Testlar**: `apps/core/tests/test_final_fixes.py`, `test_django_messages.py`, `test_design_system.py` (kontrast skripti,
`tg_head` tartibi). `scripts/responsive_audit.mjs` ga `i390` (iPhone 13, 390×844) qo'shildi.
