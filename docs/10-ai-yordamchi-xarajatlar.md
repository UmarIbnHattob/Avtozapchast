# 10. AI yordamchi: modellar, narxlar va xarajatlar

Tekshirilgan sana: **2026-12-16**. Narxlar, bepul limitlar va model nomlari tez-tez o'zgaradi. AI yoqishdan oldin
"Manbalar" bo'limidagi rasmiy sahifalarni qayta tekshiring. Aniq bo'lmagan joylar **⚠️ Tekshirilsin** deb belgilangan.

Holat: AI **hozircha ulanmaydi**. Bu hujjat — loyiha egasi bilan xarajatlarni kelishib olish uchun asos.
AI ixtiyoriy qo'shimcha: u o'chirilgan bo'lsa ham tizim to'liq ishlaydi (menejer qo'lda kiritadi).

---

## 1. Qisqa xulosa

1. **Bepul boshlash:** Cloudflare Workers AI (`gemma-4-26b-a4b-it`). Kuniga 10 000 neuron bepul, bizga kerak bo'ladigani ~1 200–1 700. Kiritilgan ma'lumot modelni o'qitishga ishlatilmaydi. Muqobil bepul variant Gemini Flash-Lite bepul tarifi, lekin u yerda ma'lumot Google o'qitishiga ketadi.
2. **Eng arzon pullik va o'zbekcha/ruschada yaxshi:** OpenAI **GPT-6 Luna** (1M token: $0.10 kirish / $0.50 chiqish). Oyiga **~$0.45–0.50**. O'zbekcha UzLiB testida 7-o'rinda (0.81) turibdi, arzon modellar orasida eng yuqori natija.
3. **Zaxira (fallback):** Google **Gemini Flash-Lite** (pullik tarif, o'qitishsiz; `gemini-3.1-flash-lite` yoki `gemini-2.5-flash-lite`). Oyiga **~$0.40–1.40**. Ikkinchi zaxira: DeepSeek `deepseek-flash` (~$0.60–1.35), lekin ma'lumot Xitoyda saqlanadi.
4. **Arxitektura:** OpenAI-mos bitta klient bo'ladi, provayder `.env` orqali almashtiriladi. Avval qoida (regex) asosidagi parser ishlaydi, AI faqat qoidalar natija bermaganda chaqiriladi. Kesh, oylik byudjet chegarasi (masalan $5) va shaxsiy ma'lumotni yubormaslik majburiy.
5. **Xulosa:** bizning hajmda (oyiga ~2–3 ming chaqiruv) pullik API **oyiga $1 dan ham kam** turadi. O'z serverimizda model ishlatish (self-hosting) bundan **50–100 baravar qimmat va sekin**, shuning uchun tavsiya etilmaydi.

---

## 2. Hisob-kitob uchun asos

| Ko'rsatkich | Qiymat |
|---|---|
| Murojaatlar | ~500 / oy |
| (a) Yetkazib beruvchi narx xabarini JSON'ga ajratish | ~3 chaqiruv/murojaat, 300–600 kirish + ~150 chiqish token |
| (b) Mijoz yozgan qism nomini tozalash | 1–2 chaqiruv/murojaat, ~300 kirish + ~100 chiqish token |
| (c) Javob qoralamasi (keyinroq) | hisobga olinmagan |
| Jami chaqiruv | ~2 000–3 000 / oy (ish kunlarida kuniga ~90–140 ta) |
| **Asosiy ssenariy** | **2.0M kirish + 0.5M chiqish token / oy** |
| **Yuqori ssenariy** | **2.5M kirish + 0.5M chiqish token / oy** |

Formula: `oylik $ = (kirish_M × kirish_narxi) + (chiqish_M × chiqish_narxi)`.

Eslatmalar:
- O'zbek va rus matni ingliz matniga nisbatan ko'proq tokenga bo'linadi. Yuqoridagi taxmin shuni hisobga oladi, lekin real o'lchov kerak ⚠️ Tekshirilsin.
- Qoida asosidagi parser oldindan ishlasa, AI chaqiruvlari taxminan **40–60% ga kamayadi**. Bu taxmin, real xabarlarda o'lchanadi ⚠️ Tekshirilsin. Jadvaldagi summalar shu kamayishsiz (eng yomon holat) hisoblangan.
- "Fikrlovchi" (reasoning/thinking) modellarda fikrlash tokenlari ham chiqish sifatida hisoblanadi. Shu sababli fikrlash rejimi **o'chiriladi** yoki minimal qo'yiladi (`reasoning_effort: none/minimal`). Aks holda chiqish 2–5 baravar oshishi mumkin.

---

## 3. Taqqoslash jadvali

Narxlar 1M token uchun USD da, standart (real vaqt) tarif. Oylik xarajat: asosiy / yuqori ssenariy.

| Provayder | Model | Narx 1M kirish / chiqish | Bepul limit | Ma'lumotdan o'qitish | O'zbekistondan to'lash | Oylik taxminiy xarajat |
|---|---|---|---|---|---|---|
| **OpenAI** | `gpt-6-luna` | $0.10 / $0.50 (kesh kirish $0.01) | Yo'q | Yo'q (standart holatda) | Ha, O'zbekiston qo'llab-quvvatlanadi; xalqaro Visa/MC karta ⚠️ | **$0.45 / $0.50** |
| OpenAI | `gpt-5.4-nano` | $0.20 / $1.25 | Yo'q | Yo'q | Ha (karta) ⚠️ | $1.03 / $1.13 |
| OpenAI | `gpt-4o-mini` | $0.15 / $0.60 | Yo'q | Yo'q | Ha (karta) ⚠️ | $0.60 / $0.68 |
| **Google** | `gemini-2.5-flash-lite` | $0.10 / $0.40 | Bor ⚠️ (limit AI Studio'da) | Bepulda **HA** (+ inson ko'rib chiqadi); pullikda yo'q | Ha, O'zbekiston ro'yxatda; Google Cloud billing karta ⚠️ | $0.40 / $0.45 (bepulda $0) |
| Google | `gemini-3.1-flash-lite` | $0.25 / $1.50 | Bor ⚠️ | Bepulda HA; pullikda yo'q | Ha ⚠️ | $1.25 / $1.38 (bepulda $0) |
| Google | `gemini-3.5-flash-lite` | $0.30 / $2.50 | Bor ⚠️ | Bepulda HA; pullikda yo'q | Ha ⚠️ | $1.85 / $2.00 |
| Google | `gemini-3.8-flash` (taqqoslash uchun) | $0.75 / $3.75 (2026-12-31 gacha aksiya), 2027-01-01 dan $1.50 / $7.50 | Bor ⚠️ | Bepulda HA | Ha ⚠️ | 2027 dan: $6.75 / $7.50 |
| **DeepSeek** | `deepseek-flash` (V4.1 Flash) | Peak: $0.30 / $1.20; off-peak: $0.15 / $0.60 | Yo'q | Aniq emas ⚠️; ma'lumot **Xitoyda** saqlanadi | PayPal, karta, Alipay, WeChat; hududga bog'liq ⚠️ | $0.60–1.20 / $0.68–1.35 |
| **Mistral** | `Ministral 3 8B` | $0.15 / $0.15 | Bepul API **endi yo'q** (Free rejimda API 402 xato beradi) | Pullikda opt-out bor ⚠️ | Karta (oldindan to'lov) ⚠️ | $0.38 / $0.45 |
| Mistral | `Mistral Small 4` | $0.15 / $0.60 ⚠️ (manbalar har xil) | Yo'q | ⚠️ | Karta ⚠️ | $0.60 / $0.68 |
| **Groq** | `openai/gpt-oss-20b` | $0.17 / $0.36 | Free tarif bor: ~100 so'rov/kun, 200K token/kun ⚠️ | Standart holatda saqlamaydi (30 kungacha log bo'lishi mumkin) | Faqat karta (Visa/MC/Amex) ⚠️ | $0.52 / $0.61 |
| Groq | `openai/gpt-oss-120b` | $0.33 / $0.71 | Xuddi shunday ⚠️ | Xuddi shunday | Karta ⚠️ | $1.02 / $1.18 |
| **OpenRouter** | `:free` modellar (masalan `google/gemma-4-26b-a4b-it:free`, `z-ai/glm-5.3:free`) | $0 / $0 | 20 so'rov/min; kuniga **50** ta (agar $10 dan kam kredit sotib olingan bo'lsa) yoki **1000** ta ($10+ sotib olinganda) | Provayderga bog'liq; sozlamada "o'qitmaydiganlar"ni tanlash va ZDR mumkin | Karta (+5.5%) yoki **kripto USDC** (+5%) | $0 (bir martalik $10 kredit tavsiya) |
| **Cloudflare Workers AI** | `@cf/google/gemma-4-26b-a4b-it` | $0.10 / $0.30 | **10 000 neuron/kun** bepul (bizga ~1 200–1 700 kerak) | **Yo'q** (rasman o'qitmaydi) | Bepul tarifda to'lov shart emas ⚠️; pullik uchun karta | **$0** (limitda) |
| Cloudflare | `@cf/openai/gpt-oss-20b` | $0.20 / $0.30 | Xuddi shu 10 000 neuron/kun | Yo'q | Xuddi shunday | $0 (limitda) |
| **Alibaba Qwen** (Singapur) | `qwen3.7-flash` | $0.03 / $0.13 | Yo'q | Yo'q ("never use your data for model training") | Alibaba Cloud xalqaro akkaunt, karta ⚠️ | $0.13 / $0.14 |
| Alibaba Qwen | `qwen-flash` | $0.05 / $0.40 | 1M token, 90 kun (yangi foydalanuvchiga) | Yo'q | Karta ⚠️ | $0.30 / $0.33 |
| **Anthropic** | `Claude Haiku 5.5` | $0.10 / $0.50 | Yo'q (minimal xarid $5) | Yo'q (API) ⚠️ | Ha, O'zbekiston qo'llab-quvvatlanadi; karta | $0.45 / $0.50 (+~30% yangi tokenizator tufayli: ~$0.60–0.65) |
| Anthropic | `Claude Haiku 4.5` | $1.00 / $5.00 | Yo'q | Yo'q ⚠️ | Ha; karta | $4.50 / $5.00 |
| **Self-hosting** (CPU) | Gemma 4 26B A4B Q4 (llama.cpp) | Token uchun to'lov yo'q | — | Ma'lumot bizda qoladi | Server ijarasi | **~$40–80 / oy** server ⚠️ |

Jadvalga oid izohlar:
- "Ma'lumotdan o'qitish" ustunida "Yo'q" deyilgani ham provayder abuse-monitoring uchun ma'lumotni qisqa muddat (odatda 30 kungacha) saqlashi mumkinligini inkor etmaydi.
- Cloudflare neuron hisobi rasmiy narxdan chiqarilgan: $0.011 / 1000 neuron, demak gemma-4-26b uchun 1M kirish ≈ 9 091 neuron, 1M chiqish ≈ 27 273 neuron. Kuniga ~83K kirish + ~17K chiqish token ≈ 1 200 neuron. Bu bizning hisob-kitobimiz ⚠️ Tekshirilsin.

---

## 4. O'zbek tili sifati: mavjud baholashlar

Bizning aniq vazifamiz (narx xabarini ajratish, qism nomini tozalash) bo'yicha ochiq test **yo'q**. Eng yaqin manbalar:

- **UzLiB** (tahrirchi/uzlib, GitHub): o'zbek tilshunosligi bo'yicha test savollari. Umumiy ball (0.25 = tasodifiy, 0.59 = ovoz bergan odamlar o'rtachasi):
  - GPT-6 Luna — **0.809** (arzon modellar orasida eng yuqori natija)
  - Gemini 3.5 Flash — 0.761; Gemini 3 Flash — 0.795
  - DeepSeek V4.1 Flash — 0.748
  - GPT-5.6 Luna — 0.714
  - Gemini 2.5 Flash Lite — 0.572
  - Gemma 4 26B A4B — 0.548; Gemma 4 31B — 0.554
  - gpt-oss-120b — 0.549; gpt-oss-20b — 0.458
  - GPT 5 nano — 0.493; GPT 4o mini — 0.526
  - Qwen3.5 27B — 0.454; Qwen3.8 27B — 0.396; Qwen3 4B — 0.345
  - Mistral 7B — 0.325; Llama 3.2 3B — 0.267
  - Ro'yxatda **yo'q**, ya'ni noma'lum: Gemini 3.1/3.5 Flash-Lite, Claude Haiku 5.5, Ministral 3, Mistral Small 4, qwen-flash/qwen3.7-flash.
- **UzBLiMP** (arXiv 2612.01807, 2026-dekabr): o'zbek grammatikasi lotin, kirill va yangi lotin yozuvida tekshirilgan. Katta tijorat chat-modellari uchala yozuvda ham ~97–100% natija ko'rsatgan. Faqat bitta yozuvda o'qitilgan kichik modellar boshqa yozuvda 5–48 ballgacha yo'qotgan. Bizga kerakli xulosa: **kirill o'zbekcha uchun kichik ochiq modellar xavfli**.
- **TUMLU** (arXiv 2502.11020, 2025): turkiy tillar testi. Kichik Qwen modellari o'zbekchada zaif chiqqan.

Xulosa: UzLiB tilshunoslik testi, bizning amaliy vazifamiz emas, shuning uchun uni faqat taxminiy ko'rsatkich sifatida olish kerak. Rus va ingliz tilida barcha zamonaviy modellar yaxshi ishlaydi (narx xabarlari asosan shu tillarda). Yakuniy tanlovdan oldin **50–100 ta real anonim misolda o'z testimizni** o'tkazish kerak (7-bo'limga qarang) ⚠️ Tekshirilsin.

---

## 5. Har bir variant haqida izoh

### 5.1. OpenAI: GPT-6 Luna, nano va mini
- `gpt-6-luna` — OpenAI'ning eng tejamkor modeli ("focused, high-volume tasks"). Narxi $0.10 / $0.50. Kesh kirish $0.01, Batch/Flex tarifida $0.05 / $0.25.
- Narx sahifasida "short context" deb yozilgan, ya'ni uzun so'rovlar qimmatroq bo'lishi mumkin. Bizning so'rovlar qisqa (<1K token). Chegarasi aniq emas ⚠️ Tekshirilsin.
- API ma'lumotlari standart holatda o'qitishga ishlatilmaydi, abuse loglari 30 kungacha saqlanadi.
- OpenAI-mos API: tabiiy ravishda ha. Structured Outputs (`json_schema`) GPT-4o va undan keyingi modellarda bor. Luna uchun alohida yozilmagan ⚠️ Tekshirilsin.
- To'lov: O'zbekiston qo'llab-quvvatlanadigan davlatlar ro'yxatida bor. Xalqaro Visa/Mastercard (O'zbekiston banklari chiqaradigan valyuta kartalari) bilan oldindan kredit sotib olinadi ⚠️ Tekshirilsin (karta o'tishi bankka bog'liq).
- Bepul tarif yo'q.
- Ishonchlilik: yuqori. Rate limit akkaunt darajasiga (tier) bog'liq; bizning hajm (kuniga ~140 so'rov) eng past tierga ham sig'adi.

### 5.2. Google Gemini Flash / Flash-Lite
- Eng arzoni `gemini-2.5-flash-lite` ($0.10 / $0.40). Yopilish sanasi e'lon qilinmagan.
- `gemini-3.1-flash-lite` ($0.25 / $1.50) **2027-05-07** da yopiladi, o'rniga `gemini-3.5-flash-lite` ($0.30 / $2.50) tavsiya qilinadi. `gemini-2.5-flash` 2026-12-01 dan avtomatik 3.5-flash-lite'ga yo'naltirilmoqda.
- `gemini-3.8-flash` aksiyasi 2026-12-31 da tugaydi, keyin narx ikki baravar oshadi. Bizga Flash kerak emas, Flash-Lite yetarli.
- **Bepul tarif:** barcha Flash/Flash-Lite modellarida bor, lekin:
  - shartlarga ko'ra (2026-03-23 dan amalda) bepul tarifdagi so'rov va javoblar Google mahsulotlari va ML'ni yaxshilashga ishlatiladi, **inson tekshiruvchilar o'qishi mumkin**;
  - shartlarning o'zida "Do not submit sensitive, confidential, or personal information to the Unpaid Services" deb yozilgan;
  - aniq RPM/RPD limitlari hujjatda ko'rsatilmagan, faqat AI Studio'da ko'rinadi. Uchinchi tomon manbalari Flash-Lite uchun ~1 000–1 500 so'rov/kun deydi ⚠️ Tekshirilsin.
- Pullik tarifda ma'lumot o'qitishga ishlatilmaydi.
- OpenAI-mos endpoint: `https://generativelanguage.googleapis.com/v1beta/openai/`. Structured output ishlaydi.
- To'lov: O'zbekiston Gemini API mavjud hududlar ro'yxatida bor. Pullik tarif uchun Google Cloud billing akkaunti va karta kerak ⚠️ Tekshirilsin.
- Muhim: Gemini 3.x da chiqish narxiga "thinking" tokenlari ham kiradi, shuning uchun thinking minimal qo'yilsin.
- O'zbekcha sifati: Gemini 3.5 Flash UzLiB'da 0.761, 2.5 Flash Lite 0.572. 3.x Flash-Lite baholanmagan ⚠️.

### 5.3. DeepSeek (taqqoslash uchun)
- `deepseek-flash` (V4.1 Flash): peak vaqtda $0.30 / $1.20, off-peak vaqtda yarim narx ($0.15 / $0.60). Kesh hit kirish $0.003–0.006.
- Peak soatlar: dushanba–juma, UTC 01:00–04:00 va 06:00–10:00, ya'ni **Toshkent vaqti bilan 06:00–09:00 va 11:00–15:00**. Bu bizning ish vaqtimizga to'g'ri keladi, shuning uchun aksariyat chaqiruvlar peak narxda hisoblanadi.
- OpenAI-mos (`https://api.deepseek.com`), JSON rejimi (`response_format: json_object`) bor.
- Maxfiylik: siyosatda "we directly collect, process and store your Personal Data in People's Republic of China" deyilgan. API kiritmalari o'qitishga ishlatiladimi, bu aniq yozilmagan ⚠️ Tekshirilsin.
- To'lov: PayPal, bank kartasi, Alipay, WeChat Pay. Xalqaro kartalar ba'zan rad etiladi, kripto to'g'ridan-to'g'ri qabul qilinmaydi ⚠️.
- O'zbekcha: UzLiB 0.748, yaxshi.
- Xulosa: arzon va sifatli, lekin GPT-6 Luna'dan arzon emas. Ma'lumot Xitoyda saqlanishi va to'lov noaniqligi sababli faqat ikkinchi zaxira sifatida qaraladi.

### 5.4. Mistral
- Narxlar: Ministral 3 3B — $0.10 / $0.10; 8B — $0.15 / $0.15; 14B — $0.20 / $0.20; Mistral Small 4 — $0.15 / $0.60. Uchinchi tomon manbalarida Small 4 uchun $0.10 / $0.30 ham uchraydi ⚠️.
- **Bepul API endi yo'q.** Mistral hujjatlariga ko'ra Free rejim Vibe va Studio uchun, API so'rovlar `402` xato beradi. Oldingi "Experiment" bepul tarifida ma'lumot o'qitishga ishlatilardi.
- JSON mode va custom structured outputs bor. API OpenAI'ga o'xshash, lekin to'liq mosligi ⚠️ Tekshirilsin.
- O'zbekcha: eski Mistral 7B/Nemo modellari UzLiB'da zaif (0.32–0.41). Ministral 3 baholanmagan ⚠️.

### 5.5. Groq
- `openai/gpt-oss-20b` — $0.17 / $0.36; `gpt-oss-120b` — $0.33 / $0.71. Llama modellari uchun narx "Contact sales".
- Free tarif bor. Limit sahifasida gpt-oss uchun 10 RPM, 100 RPD, 8K TPM, 200K TPD ko'rsatilgan. Bu jadval qaysi tarifga tegishli ekani aniq emas ⚠️. Agar kuniga 100 so'rov bo'lsa, bizga (kuniga 90–140) **yetmaydi**.
- Ma'lumot standart holatda saqlanmaydi, muammolarni tekshirish uchun 30 kungacha log bo'lishi mumkin (o'chirib qo'yish mumkin).
- OpenAI-mos API, juda tez ishlaydi. To'lov faqat karta orqali.
- O'zbekcha: gpt-oss-20b 0.458, 120b 0.549, ya'ni o'rtacha. gpt-oss reasoning modeli bo'lgani uchun chiqish tokenlari ko'payishi mumkin.

### 5.6. OpenRouter bepul modellari
- 2026-12-16 holatida ~27 ta `:free` model bor (Gemma 4 26B/31B, GLM 5.3, Nemotron va boshqalar). Ro'yxat tez-tez o'zgaradi.
- Limit: 20 so'rov/min. Jami **$10 dan kam** kredit sotib olingan bo'lsa kuniga **50 ta**, $10+ sotib olingan bo'lsa kuniga **1000 ta**. Bizga 1000 ta kerak, ya'ni bir martalik $10 to'lov kerak bo'ladi.
- Maxfiylik: OpenRouter o'zi prompt'larni standart holatda loglamaydi, lekin bepul modellarni beruvchi provayderlar har xil siyosatga ega. Sozlamalarda "o'qitadigan provayderlarga yo'naltirma" va ZDR (`provider.zdr: true`) yoqilishi kerak. Bu holda ba'zi bepul modellar umuman ishlamay qolishi mumkin ⚠️.
- To'lov: karta (+5.5%, kamida $0.80) yoki **kripto USDC** (+5%, Coinbase orqali kamida $10). Karta o'tmasa, bu O'zbekistondan to'lashning eng ishonchli yo'li.
- Afzalligi: bitta OpenAI-mos API orqali OpenAI, Google, DeepSeek, Mistral va boshqalarga kirish mumkin. Pullik modellar ham shu yerda (asl narxda, to'lov komissiyasi alohida).
- Kamchiligi: bepul modellar ishonchsiz (navbat, 429 xatolar, model yo'qolib qolishi).

### 5.7. Cloudflare Workers AI
- Kuniga **10 000 neuron bepul**, Free va Paid tariflarning ikkalasida ham. Undan oshganda Free tarifda so'rovlar xato beradi (ortiqcha to'lov olinmaydi), Paid tarifda $0.011 / 1000 neuron to'lanadi.
- `gemma-4-26b-a4b-it` ($0.10 / $0.30, 256K kontekst, function calling bor) bizning hajmda kuniga ~1 200–1 700 neuron sarflaydi, ya'ni limitning ~15%.
- Rasmiy hujjatda: "Cloudflare does not use Customer Content processed by Workers AI to train AI models."
- OpenAI-mos endpoint: `https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/v1`. `response_format` parametri bor, JSON schema to'liq ishlashi ⚠️ Tekshirilsin.
- Rate limit: 300 so'rov/min (Paid talab qiladigan modellarda 20/min). Gemma 4 Free tarifda ishlaydimi ⚠️ Tekshirilsin.
- O'zbekcha: Gemma 4 26B UzLiB'da 0.548. Ruscha/inglizcha narx xabarlari uchun yetarli, o'zbekcha nomlarni tozalashda xatolar bo'lishi mumkin.
- Xulosa: **eng yaxshi bepul start**. O'qitish yo'q, limit katta, karta talab qilinmaydi.

### 5.8. Alibaba Qwen
- Eng arzoni `qwen3.7-flash` ($0.03 / $0.13, 32K gacha), bizning hajmda oyiga ~$0.13. `qwen-flash` — $0.05 / $0.40.
- Yangi foydalanuvchiga ko'p modellarda 1M token bepul (90 kun, faqat Singapur hududida).
- Rasman: "will never use your data for model training".
- OpenAI-mos endpoint: `https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1` (eski `dashscope-intl.aliyuncs.com` ham ishlaydi).
- O'zbekcha: Qwen oilasi UzLiB'da zaif (27B modellar 0.40–0.45). Flash modellari baholanmagan ⚠️. Narx bo'yicha eng arzoni, lekin o'zbekcha uchun xavfli. Ruscha/inglizcha narx xabarlarini ajratish (a) uchun yaroqli bo'lishi mumkin ⚠️.
- To'lov: Alibaba Cloud xalqaro akkaunti va karta ⚠️ Tekshirilsin.

### 5.9. Anthropic Claude Haiku (taqqoslash uchun)
- `Claude Haiku 5.5` — $0.10 / $0.50 (100K tokengacha bo'lgan so'rovlar uchun), Batch tarifida $0.05 / $0.25. `Claude Haiku 4.5` — $1 / $5.
- Yangi tokenizator bir xil matnni ~30% ko'proq tokenga bo'ladi, shuning uchun amalda GPT-6 Luna'dan biroz qimmat (oyiga ~$0.60).
- Bepul tarif ham, bepul kredit ham yo'q. Minimal xarid $5 (prepaid), bu esa o'zi tabiiy byudjet chegarasi bo'ladi.
- O'zbekiston qo'llab-quvvatlanadi, karta bilan to'lanadi.
- API OpenAI-mos emas (o'z SDK'si bor). OpenRouter orqali OpenAI-mos qilib ishlatish mumkin.
- O'zbekcha: Haiku 5.5 UzLiB'da yo'q ⚠️. Katta Claude modellari 0.77–0.78.

### 5.10. O'z serverimizda (self-hosting, faqat CPU)
- O'zbekchada yaroqli eng kichik ochiq model Gemma 4 26B A4B (MoE, ~4B faol parametr). Q4 kvantlashda ~16–18 GB RAM kerak.
- CPU'da tezlik (uchinchi tomon o'lchovlari): 4–8 yadroda **~5–10 token/s**. Bitta chaqiruv (500 kirish + 150 chiqish) **~20–45 soniya** davom etadi ⚠️ Tekshirilsin. Celery'da fon vazifasi sifatida ishlashi mumkin, lekin menejer javobni kutib qoladi.
- Kichikroq modellar (Qwen3 4B, Llama 3.2 3B) tezroq, lekin o'zbekchada juda zaif (UzLiB 0.27–0.35).
- Xarajat: asosiy serverdan alohida 8 vCPU / 32 GB server kerak bo'ladi, bu taxminan **$40–80 / oy** ⚠️ Tekshirilsin. Asosiy Django serverida ishlatilsa, sayt sekinlashadi.
- Afzalligi: ma'lumot tashqariga chiqmaydi. Kamchiligi: API'dan **50–100 baravar qimmat**, sekin, sifati past va qo'shimcha texnik xizmat talab qiladi.
- Xulosa: **tavsiya etilmaydi**. Hajm 50–100 baravar oshsa yoki qonun ma'lumotni tashqariga chiqarishni taqiqlasa, qayta ko'rib chiqiladi.

---

## 6. Tavsiya

| Rol | Variant | Nega | Oylik |
|---|---|---|---|
| 1. Bepul start (sinov davri) | Cloudflare Workers AI, `gemma-4-26b-a4b-it` | Bepul, o'qitmaydi, limit 6–8 baravar zaxira bilan, OpenAI-mos | $0 |
| 1a. Muqobil bepul | Gemini `gemini-2.5-flash-lite` / `gemini-3.1-flash-lite` bepul tarifi | O'zbekchada Gemma'dan biroz yaxshiroq bo'lishi mumkin, **lekin** ma'lumot o'qitishga ketadi va inson ko'radi. Faqat anonimlashtirilgan matn yuboriladi | $0 |
| 2. Asosiy pullik | OpenAI `gpt-6-luna` | Arzon modellar orasida o'zbekcha bo'yicha eng yaxshi natija (UzLiB 0.81), o'qitmaydi, O'zbekiston qo'llab-quvvatlanadi | ~$0.45–0.50 |
| 3. Zaxira | Gemini Flash-Lite (pullik) | Boshqa kompaniya, juda arzon, o'qitmaydi | ~$0.40–1.40 |
| 3a. Ikkinchi zaxira yoki to'lov muammosi bo'lsa | OpenRouter (kripto USDC bilan to'lab), ichida `gpt-6-luna` yoki `deepseek-flash` | Karta o'tmasa ham ishlaydi | ~$0.5–1.5 + 5% komissiya |
| Oxirgi zaxira | AI o'chiq, faqat qoidalar va menejer | Tizim AI'siz ham to'liq ishlaydi | $0 |

Tavsiya etilgan reja:
1. Avval qoida asosidagi parser yoziladi (AI'siz).
2. 50–100 ta real, anonimlashtirilgan xabardan test to'plami yig'iladi. Unda 3–4 provayder solishtiriladi (Cloudflare Gemma 4, Gemini Flash-Lite, GPT-6 Luna, DeepSeek flash).
3. Loyiha egasi natija va xarajatni ko'rib, qaror qiladi.
4. Pullik variantga o'tilsa, **$5–10 oldindan kredit** sotib olinadi. Bizning hajmda bu 10–20 oyga yetadi.

---

## 7. Tavsiya etilgan arxitektura

```
Xabar (yetkazib beruvchi / mijoz)
   │
   ▼
[1] Shaxsiy ma'lumotni tozalash (telefon, ism, manzil, @username, karta raqami → olib tashlanadi)
   │
   ▼
[2] Qoida asosidagi parser (regex + lug'at)  ── ishonch yuqori ──► natija (AI chaqirilmaydi)
   │ ishonch past / maydonlar yetishmaydi
   ▼
[3] Kesh (normallashtirilgan matn xeshi)     ── topildi ──► natija
   │ topilmadi
   ▼
[4] Byudjet tekshiruvi (oylik limit) ── limit tugagan ──► "qo'lda kiriting"
   │
   ▼
[5] LLM klient (OpenAI-mos) → asosiy provayder → xato/timeout → zaxira provayder
   │
   ▼
[6] Javobni tekshirish (JSON schema, qism raqami asl matnda bormi, valyuta ro'yxatdami)
   │
   ▼
[7] Menejer tasdiqlaydi (AI hech qachon narxni avtomatik tasdiqlamaydi)
```

### 7.1. Bitta OpenAI-mos klient, provayder `.env` orqali tanlanadi
- `openai` Python SDK ishlatiladi. Barcha tavsiya etilgan provayderlarda OpenAI-mos endpoint bor (Gemini, DeepSeek, Groq, OpenRouter, Cloudflare, Qwen). Anthropic esa OpenRouter orqali ulanadi.
- `.env` misoli (kalitlar faqat `.env` da, commit qilinmaydi):
  ```
  AI_ENABLED=false
  AI_BASE_URL=https://api.openai.com/v1
  AI_API_KEY=...
  AI_MODEL=gpt-6-luna
  AI_FALLBACK_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/
  AI_FALLBACK_API_KEY=...
  AI_FALLBACK_MODEL=gemini-2.5-flash-lite
  AI_TIMEOUT_SECONDS=20
  ```
- Narxlar (1M token uchun kirish/chiqish), oylik byudjet va yoqish/o'chirish **admin paneldagi sozlamada** saqlanadi, kodda qattiq yozilmaydi (loyiha qoidasi).
- `temperature=0`, `max_tokens≈200`, fikrlash rejimi o'chiq yoki minimal. Javob strukturali JSON (`response_format`) ko'rinishida olinadi, provayder qo'llamasa oddiy JSON rejimi ishlatiladi.

### 7.2. Avval qoidalar, AI faqat kerak bo'lganda
- Yetkazib beruvchi xabari uchun regex quyidagilarni ajratadi:
  - qism raqami (`\b[0-9A-Z]{4,}[-\s]?[0-9A-Z]{3,}\b` kabi andozalar);
  - narx va valyuta (`$`, `USD`, `AED`, `руб`, `₽`, `¥`, `CNY`);
  - muddat (`7-10 days`, `5–7 дней`, `кун`);
  - joy kodi (`DXB`, `SHJ`, `GZ`);
  - holat (`OEM`, `orig`, `аналог`).

  Barcha asosiy maydonlar topilsa, AI chaqirilmaydi.
- Mijoz yozgan matn uchun sinonimlar lug'ati ishlatiladi: `amortizator/амортизатор/amortizatr → Amortizator`, `lend kruzer/ленд крузер → Toyota Land Cruiser`. Lug'at admin panelda to'ldiriladi. Menejer tasdiqlagan AI natijalari lug'atga taklif sifatida qo'shiladi. Vaqt o'tishi bilan qoidalar kuchayadi va AI chaqiruvlari kamayadi.
- Qism raqami **bitta** `number_clean` funksiyasi orqali tozalanadi (loyiha qoidasi). AI qaytargan raqam ham shu funksiyadan o'tadi.

### 7.3. Kesh
- Kalit: `sha256(provayder + model + prompt_versiyasi + normallashtirilgan_matn)`. Kesh Redis'da (masalan 30 kun) yoki bazada saqlanadi.
- Bir xil so'rovlar ("old amortizator lend kruzer 200") qayta chaqiruvsiz javob oladi.
- Tizim prompt'i qisqa va o'zgarmas qilib yoziladi. Shunda provayder tomonidagi kesh (OpenAI cached input $0.01, DeepSeek cache hit) qo'shimcha tejaydi.

### 7.4. Oylik byudjet chegarasi
- Har bir chaqiruv `AIUsageLog` modeliga yoziladi: sana, provayder, model, vazifa turi, kirish/chiqish token (javobdagi `usage` maydonidan), hisoblangan narx, kechikish, muvaffaqiyat. Model uchun admin panel va test yoziladi (loyiha qoidasi).
- Har bir chaqiruvdan oldin joriy oy summasi tekshiriladi. Summa `AI_MONTHLY_BUDGET_USD` (masalan $5) dan oshsa, AI o'chadi, menejerga "qo'lda kiriting" deb ko'rsatiladi va adminga Telegram xabar boradi. 80% ga yetganda ogohlantirish yuboriladi.
- Provayder tomonida ham chegara qo'yiladi: oldindan to'langan kredit (OpenAI, Anthropic, OpenRouter, DeepSeek) eng ishonchli chegara hisoblanadi. Google Cloud'dagi budget alert faqat ogohlantiradi, to'xtatmaydi ⚠️ Tekshirilsin.
- Kunlik so'rov limiti ham qo'yiladi (masalan 300). Xato yoki sikl tufayli xarajat portlab ketmasligi uchun.

### 7.5. Shaxsiy ma'lumot hech qachon yuborilmaydi
- AI'ga **faqat** qism matni va yetkazib beruvchi xabari matni yuboriladi. Mijoz ismi, telefoni, viloyati, manzili, texpasport rasmi va VIN hech qachon yuborilmaydi. VIN kerak bo'lsa ham alohida qaror kerak ⚠️.
- Yuborishdan oldin regex bilan telefon (`+998…`, `+7…`, `+971…`), email, `@username`, karta raqami kabi ma'lumotlar olib tashlanadi.
- Yetkazib beruvchi narxlari tijorat siri hisoblanadi. Shuning uchun bepul tariflardan (Gemini free, OpenRouter free) faqat sinov davrida foydalaniladi, keyin o'qitmaydigan pullik tarifga o'tiladi.
- Bu [06-huquqiy-va-moliyaviy.md](06-huquqiy-va-moliyaviy.md) dagi "minimal shaxsiy ma'lumot" tamoyiliga mos.

### 7.6. Ishonchlilik
- AI chaqiruvlari Celery vazifasi sifatida ishlaydi, sahifa bloklanmaydi. Natija HTMX orqali yangilanadi.
- Timeout 20 soniya, 1 marta qayta urinish, keyin zaxira provayder, keyin qo'lda kiritish.
- Javob tekshiriladi: JSON sxemaga mos bo'lishi kerak; qism raqami asl xabarda bo'lishi kerak (AI raqam "o'ylab topmasligi" uchun); narx musbat son va valyuta ruxsat etilgan ro'yxatda bo'lishi kerak. Tekshiruvdan o'tmasa, natija menejerga "shubhali" belgisi bilan ko'rsatiladi.
- Prompt versiyalanadi (`prompt_version`). Har chorakda test to'plamida qayta tekshiriladi, provayder yoki model o'zgarganda ham.

---

## 8. Xavflar

| Xavf | Ta'siri | Choralar |
|---|---|---|
| Narx yoki bepul limit o'zgaradi (masalan Gemini 3.8 Flash aksiyasi 2026-12-31 da tugaydi) | Xarajat oshadi yoki bepul variant yopiladi | Narxlar sozlamada saqlanadi, byudjet chegarasi va zaxira provayder bor |
| Model yopiladi (gemini-3.1-flash-lite: 2027-05-07) | Xatolar | Model nomi `.env` da; deprecation sahifalarini har chorakda tekshirish |
| Bepul tarifda ma'lumot o'qitishga ketadi va inson ko'radi (Gemini free, ba'zi OpenRouter free provayderlari) | Tijorat ma'lumoti (narxlar) oshkor bo'ladi | Faqat anonim matn yuboriladi; doimiy ishlash uchun o'qitmaydigan tarif |
| AI noto'g'ri narx yoki qism raqami qaytaradi (gallyutsinatsiya) | Noto'g'ri narx mijozga ketadi | AI faqat taklif beradi, menejer tasdiqlaydi; qism raqami asl matnda bo'lishi tekshiriladi |
| O'zbekcha (ayniqsa kirill) sifati past | Noto'g'ri tozalash | Real test to'plami; sinonimlar lug'ati; kuchliroq modelga almashtirish |
| O'zbekistondan karta o'tmaydi yoki sanksiya/hudud cheklovi | Xizmat to'xtaydi | Bir nechta provayder; OpenRouter kripto (USDC); prepaid kredit |
| DeepSeek: ma'lumot Xitoyda saqlanadi | Huquqiy va maxfiylik xavfi | Faqat zaxira; shaxsiy ma'lumot umuman yuborilmaydi |
| Bepul modellarda rate limit (429), navbat, model yo'qolishi | Kechikish | Zaxira provayder; qo'lda kiritish doim mavjud |
| Reasoning tokenlari tufayli chiqish narxi kutilmaganda oshadi | Byudjet oshadi | Fikrlash o'chiq yoki minimal; `max_tokens` cheklovi; `usage` monitoringi |
| Xato yoki sikl tufayli ko'p chaqiruv | Hisob kutilmaganda oshadi | Kunlik so'rov limiti, oylik byudjet, prepaid kredit |
| Provayderga bog'lanib qolish (vendor lock-in) | Almashtirish qiyinlashadi | Faqat OpenAI-mos API, provayderga xos funksiyalar ishlatilmaydi |
| Shaxsiy ma'lumotni chet elga uzatish bo'yicha qonun talablari | Jarima xavfi | Shaxsiy ma'lumot yuborilmaydi; [06-huquqiy-va-moliyaviy.md](06-huquqiy-va-moliyaviy.md) ga qarang ⚠️ Tekshirilsin |

---

## 9. Manbalar

Barcha sahifalar **2026-12-16** da ochib ko'rilgan.

Narxlar va shartlar (rasmiy):
- Google Gemini narxlari: https://aistudio.google.com/docs/pricing (eski manzil: https://ai.google.dev/gemini-api/docs/pricing)
- Google Gemini rate limitlari: https://aistudio.google.com/docs/rate-limits (aniq limitlar AI Studio'da: https://aistudio.google.com/rate-limit)
- Google Gemini mavjud hududlar (O'zbekiston bor): https://aistudio.google.com/docs/available-regions
- Google Gemini API shartlari (bepul tarif, 2026-03-23 dan amalda): https://aistudio.google.com/docs/terms
- Google Gemini deprecation sanalari: https://aistudio.google.com/docs/deprecations
- Google Gemini OpenAI-mosligi: https://aistudio.google.com/docs/openai
- OpenAI API narxlari: https://developers.openai.com/api/docs/pricing
- OpenAI modellari (GPT-6 Luna): https://developers.openai.com/api/docs/models
- OpenAI ma'lumotlardan foydalanish: https://developers.openai.com/api/docs/guides/your-data
- OpenAI Structured Outputs: https://developers.openai.com/api/docs/guides/structured-outputs
- OpenAI qo'llab-quvvatlanadigan davlatlar: https://help.openai.com/en/articles/5347006-openai-api-supported-countries-and-territories
- DeepSeek narxlari: https://api-docs.deepseek.com/quick_start/pricing
- DeepSeek API (OpenAI-mos): https://api-docs.deepseek.com/
- DeepSeek JSON rejimi: https://api-docs.deepseek.com/guides/json_mode
- DeepSeek maxfiylik siyosati: https://cdn.deepseek.com/policies/en-US/deepseek-privacy-policy.html
- DeepSeek FAQ (to'lov usullari): https://api-docs.deepseek.com/faq
- Mistral API narxlari: https://docs.mistral.ai/inference/pricing
- Mistral tariflari: https://mistral.ai/pricing
- Mistral foydalanish limitlari (Free rejimda API yo'q): https://docs.mistral.ai/admin/billing-usage/usage-limits
- Mistral structured output: https://docs.mistral.ai/capabilities/structured_output/
- Groq modellari va narxlari: https://console.groq.com/docs/models
- Groq rate limitlari: https://console.groq.com/docs/rate-limits
- Groq ma'lumotlar siyosati: https://console.groq.com/docs/your-data
- Groq billing FAQ: https://console.groq.com/docs/billing-faqs
- OpenRouter bepul modellar ro'yxati: https://openrouter.ai/models?max_price=0
- OpenRouter limitlari: https://openrouter.ai/docs/api-reference/limits
- OpenRouter FAQ (to'lov, kripto, komissiya): https://openrouter.ai/docs/faq
- OpenRouter provayder logging/ZDR: https://openrouter.ai/docs/guides/privacy/provider-logging
- Cloudflare Workers AI narxlari: https://developers.cloudflare.com/workers-ai/platform/pricing/
- Cloudflare Workers AI limitlari: https://developers.cloudflare.com/workers-ai/platform/limits/
- Cloudflare Workers AI ma'lumotlardan foydalanish: https://developers.cloudflare.com/workers-ai/platform/data-usage/
- Cloudflare OpenAI-mosligi: https://developers.cloudflare.com/workers-ai/configuration/open-ai-compatibility/
- Cloudflare Gemma 4 26B modeli: https://developers.cloudflare.com/workers-ai/models/gemma-4-26b-a4b-it/
- Alibaba Model Studio narxlari: https://www.alibabacloud.com/help/en/model-studio/model-pricing
- Alibaba Model Studio maxfiylik: https://www.alibabacloud.com/help/en/model-studio/privacy-notice
- Alibaba OpenAI-mosligi: https://www.alibabacloud.com/help/en/model-studio/compatibility-of-openai-with-dashscope
- Anthropic Claude narxlari: https://platform.claude.com/docs/en/about-claude/pricing
- Anthropic qo'llab-quvvatlanadigan davlatlar: https://www.anthropic.com/supported-countries

O'zbek tili baholashlari:
- UzLiB reytingi: https://github.com/tahrirchi/uzlib (jadval: https://raw.githubusercontent.com/tahrirchi/uzlib/main/LEADERBOARD.md)
- UzBLiMP (arXiv 2612.01807): https://arxiv.org/abs/2612.01807
- TUMLU (arXiv 2502.11020): https://arxiv.org/abs/2502.11020

Self-hosting tezligi (uchinchi tomon, taxminiy):
- https://www.kunalganglani.com/blog/gemma-4-cpu-inference-benchmark
- https://runaihome.com/blog/gemma-4-26b-cpu-only-xeon-home-lab-inference-2026/
- https://gemma4all.com/blog/gemma-4-cpu-only

Uchinchi tomon (faqat ma'lumot uchun, rasmiy emas):
- Gemini bepul tarif limitlari haqida: https://fast.io/resources/gemini-daily-limit/
- Mistral Experiment tarifi (eski): https://techcrunch.com/2024/09/17/mistral-launches-a-free-tier-for-developers-to-test-its-ai-models

---

## 10. Amalga oshirilgan asos (2026-12-16)

Holat: **AI o'chiq** (`AI_ENABLED=0`). Bepul qoida asosidagi parser hozirdan ishlaydi. AI xarajatlari kelishilgach,
faqat `.env` to'ldiriladi — kod o'zgarmaydi.

### 10.1. Menejer uchun (telefonda)
- So'rov sahifasida har bir qismning "＋ Variant qo'shish" shaklida (va variantni tahrirlashda) **"Yetkazib beruvchi
  xabarini joylash"** bloki bor. Menejer xabarni joylaydi → "Ajratish" → nomzodlar ro'yxati chiqadi (raqam, brend,
  narx va valyuta, muddat, holat, davlat, ishonch foizi). Nomzodga bosilsa — shakl to'ldiriladi (raqam, brend, tannarx,
  valyuta, muddat, tur), narx hisobi darhol yangilanadi. **Hech narsa avtomatik saqlanmaydi**: menejer tekshirib
  "Saqlash" ni bosadi.
- Izoh (`note`) maydoni to'ldirilmaydi — u mijozga ko'rinadi, yetkazib beruvchi haqidagi ma'lumot (davlat, ombor)
  mijozga ketmasligi kerak. Izohlar nomzod kartasida menejerga ko'rsatiladi.
- "Katalogdan topish" tugmasi: mijoz yozgan qism nomi (masalan, "amortizatr", "колодки") sinonimlar va kirill↔lotin
  orqali tushuniladi va katalogdagi mos qismlar taklif qilinadi; bosilsa brend va raqam to'ldiriladi.
- Ega va adminlar "Biznes sozlamalari" sahifasida AI holatini (o'chiq / yoqilgan, model, byudjet, shu oydagi xarajat)
  va "AI chaqiruvlari va xarajati" sahifasini ko'radi.

### 10.2. Qoida asosidagi parser (`backend/apps/assistant/parser.py`)
- Rus / ingliz / o'zbek aralash matn; bir xabarda bir nechta qism (har qatorda yoki bir qatorda `,` `;` `/` `и` bilan).
- Narx: `85$`, `$85`, `85 usd`, `85.50`, `1 250`, `1,250.00`, `1.250`, `85 дол`, `AED 300`, `300 dhs`, `¥450`,
  `1500₽`/`руб`/`р.`, `45 евро`, `120 000 so'm`/`сум`. Valyuta `suppliers.Currency` ga moslanadi; `¥` — CNY.
  Yetkazish/cargo narxi ("доставка 10$", "cargo 5$/kg") qism narxi deb olinmaydi.
- Muddat: `7-10 days`, `7–10 дней`, `2 weeks`, `1-2 недели`, `10 kun`, `12-15 ish kuni`, `срок 7-10`.
- Holat: OEM/original/оригинал/asl → original; аналог/aftermarket → analog; б/у/контракт/used → used.
  Yozilmagan bo'lsa — brend bo'yicha (Toyota → original, KYB → analog).
- Brend: `catalog.Brand` jadvali + ichki ro'yxat (OEM va aftermarket, kirill yozilishlari bilan). "for Toyota",
  "для Тойота", "Toyota uchun" — avtomobil markasi, qism brendi emas.
- Davlat belgisi: DXB/Dubai/ОАЭ → AE, Китай/China/GZ → CN, Москва/RU → RU va h.k.
- Sarlavha va oxirgi qatorlar umumiy hisoblanadi ("Цены в AED", "срок 5-7 дней, оригинал" — barcha qismlarga).
- Qism raqami faqat `apps.core.utils.clean_part_number` orqali tozalanadi. Sana, yil, VIN, model/dvigatel kodlari
  (LC200, 1GR-FE) qism raqami deb olinmaydi.
- Har bir maydon uchun ishonch (0..1) va umumiy baho; 0.6 dan past yoki narx/raqam yo'q bo'lsa — "AI kerak".

### 10.3. AI qatlami (o'chiq)
- `backend/apps/assistant/providers.py` — bitta OpenAI-mos klient (standart `urllib`, yangi kutubxona yo'q):
  OpenAI, Gemini (OpenAI-mos endpoint), DeepSeek, OpenRouter, Groq, Cloudflare Workers AI, Mistral, Qwen.
  `response_format: json_schema` (strict), qo'llanmasa — `json_object`. `temperature=0`.
- `backend/apps/assistant/services.py` oqimi: shaxsiy ma'lumotni tozalash → qoidalar → (ishonch past bo'lsa) kesh →
  oylik byudjet → kunlik limit → provayder → qat'iy tekshiruv (raqam asl matnda bo'lishi, narx musbat, valyuta
  ro'yxatda) → `AIUsage` jurnali → kesh (Redis, `AI_CACHE_DAYS`). Har qanday xato, timeout, 429, byudjet tugashi —
  qoidalar natijasi ko'rsatiladi va menejerga sababi yoziladi.
- Shaxsiy ma'lumot (`scrub.py`): telefon, email, @username / t.me, havola, karta raqami, VIN, "Ism: ..." va mijozning
  aniq ismi/telefoni/VIN'i AI'ga yuborilishidan oldin olib tashlanadi.
- 2-vazifa — mijoz yozgan qism nomini normallashtirish (`normalize.py`): sinonimlar lug'ati (uz/ru/en, ~40 tushuncha),
  kirill↔lotin, avtomobil nomlari (lend kruzer → Toyota Land Cruiser). AI faqat qoidalar hech narsa topmasa ishlaydi.
  Ommaviy qidiruv uchun tayyor funksiyalar: `expand_search_terms(query)`, `catalog_suggestions(text, qs=...)`
  (ommaviy sahifalar hali o'zgartirilmagan).
- `AIUsage` modeli: sana, vazifa, provayder, model, kirish/chiqish token, taxminiy narx (USD), muvaffaqiyat,
  kechikish, xato. Matn va javob **saqlanmaydi**. Admin panelda faqat ko'rish.
- Hozircha AI chaqiruvi so'rov ichida (sinxron, `AI_TIMEOUT` soniya). Zaxira provayder (`AI_FALLBACK_*`) va Celery
  vazifasi — AI yoqilgandan keyin kerak bo'lsa qo'shiladi.

### 10.4. `.env` kalitlari
```
AI_ENABLED=0                 # 1 — yoqish (xarajat kelishilgandan keyin)
AI_BASE_URL=                 # masalan https://api.openai.com/v1
AI_API_KEY=                  # faqat .env da
AI_MODEL=                    # masalan gpt-6-luna yoki @cf/google/gemma-4-26b-a4b-it
AI_TIMEOUT=15                # soniya
AI_MONTHLY_BUDGET_USD=5      # oylik chegara; 0 va narxlar 0 bo'lsa — chegarasiz (bepul provayder)
AI_DAILY_LIMIT=300           # kunlik chaqiruvlar soni
AI_PRICE_INPUT_PER_M=0       # 1M kirish token narxi, USD (xarajat hisobi uchun)
AI_PRICE_OUTPUT_PER_M=0      # 1M chiqish token narxi, USD
AI_CACHE_DAYS=30             # bir xil matn uchun natija keshi
```
Narxlar provayder sahifasidan olinadi (3-bo'lim) va o'zgarsa faqat `.env` yangilanadi ⚠️ Tekshirilsin.
