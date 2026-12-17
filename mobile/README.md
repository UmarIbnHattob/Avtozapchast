# autozapchast.uz — mobil ilovalar (Android va iOS)

Ikkita ilova, bitta kod bazasi ([Capacitor 9](https://capacitorjs.com)):

| Ilova | Papka | Android paketi / iOS Bundle ID | Ochiladigan sahifa |
|---|---|---|---|
| **Autozapchast** (mijozlar) | `customer/` | `uz.autozapchast.app` | `https://autozapchast.uz/` |
| **AZ Menejer** (menejerlar) | `manager/` | `uz.autozapchast.manager` | `https://autozapchast.uz/manager/` |

Ilova — saytning o'zi (WebView), lekin native imkoniyatlar bilan:

- **Kamera** — texpasport va eski qism rasmini ilova ichida suratga olish (Android: har rasm maydoni yonida
  "Rasmga olish" tugmasi; iOS: tizim menyusi "Kamera / Galereya").
- **Offline sahifa** — internet yo'q bo'lsa 4 tilda tushunarli sahifa va "Qayta urinish" (`shared/www/error.html`) —
  aynan ochilmagan sahifani qayta ochadi; sayt ham service worker orqali offline sahifani ko'rsatadi.
  Faqat haqiqiy tarmoq xatosida chiqadi: serverning HTTP 4xx/5xx javoblari (forma xatosi 400, 404, 429...) odatdagidek
  ko'rsatiladi (Android: `MainActivity` — Capacitor'ning standart klienti HTTP xatoda ham offline sahifani ochardi;
  iOS: WKWebView HTTP statusda xato bermaydi, faqat tarmoq xatosida).
- **Havolalar** — `https://autozapchast.uz/...` havolalari (Telegram, SMS) ilovada aynan shu sahifada ochiladi
  (Android App Links, iOS Universal Links; `pwa.js`: `appUrlOpen` va `App.getLaunchUrl()`, faqat o'z domenimiz).
  Telegram, Instagram, telefon raqami, xarita — tizim ilovasida ochiladi; ilova o'rnatilmagan bo'lsa — veb versiyasi
  (t.me, wa.me, xarita) yoki tushunarli xabar.
- **Android "orqaga" tugmasi** — avval ochiq oynani yopadi, so'rov ustasida oldingi qadamga qaytaradi, to'ldirilgan
  formadan chiqishdan oldin so'raydi, keyin oldingi sahifaga, oxirida ilovadan chiqadi.
- **Zaxira nusxa o'chirilgan** (`allowBackup="false"` + `data_extraction_rules.xml`) — sessiya cookie'lari Google
  Drive zaxirasiga va yangi telefonga ko'chmaydi (menejer qayta login qiladi).
- **Telefon va planshet** — barcha yo'nalishlar (portret/landshaft), planshetda ko'p oyna (Android split-screen,
  iPad Split View / Slide Over), ekran chetidagi "chuqurcha" va gesture panel uchun xavfsiz zonalar.
- **Splash ekran va status bar** brend ranglarida; ikonkalar bitta manbadan yaratiladi.
- Sayt ilova ichida ochilganini biladi (User-Agent oxirida `AutozapchastApp/1.0`) va "Ilovani o'rnatish"
  tugmasini yashiradi.

> **Tarqatish:** hozircha ilova do'konlariga chiqarilmaydi — Android ilovalar saytdan **imzolangan APK** sifatida
> yuklab olinadi (`/ilova/`, pastda "Imzolash va saytdan tarqatish"). iPhone'da — "Bosh ekranga qo'shish" (PWA).
>
> **Google Play / App Store siyosati haqida (keyinchalik do'konga chiqilsa).** "Saytni o'rab qo'yilgan ilova" (wrapper) "minimal funksionallik"
> sababli rad etilishi mumkin (Google Play: *Minimum functionality*, Apple: *Guideline 4.2*). Yuqoridagi native
> imkoniyatlar (kamera, offline sahifa, deep link'lar, orqaga tugmasi) shu xavfni kamaytiradi. Tavsiya: keyingi
> bosqichda **push-bildirishnomalar** (Firebase Cloud Messaging + APNs; "narx tayyor", "buyurtma yo'lda") qo'shing —
> bu ham do'konlar uchun, ham mijozlar uchun eng foydali native imkoniyat. Loyiha bunga tayyor
> (`google-services.json` qo'shilsa Android'da Firebase plagini avtomatik ulanadi).

---

## Tuzilma

```
mobile/
  package.json            npm workspaces (customer, manager) + skriptlar; package-lock.json shu yerda
  shared/config.ts        ikkala ilova uchun umumiy Capacitor sozlamasi (domen, ranglar, UA, splash...)
  shared/www/             offline/xato sahifasi shabloni (4 tilda)
  customer/  manager/     har biri: capacitor.config.ts, assets/ (ikonka manbasi), www/, android/, ios/
  scripts/build-www.mjs           shared/www → customer/www, manager/www
  scripts/configure-native.mjs    native loyihalarni sozlaydi (ruxsatlar, yo'nalishlar, App Links, imzo, MainActivity,
                                  zaxira qoidalari, iOS ruxsat matnlari tarjimalari...)
  scripts/create-keystore.sh      Android imzo kaliti (bir marta, egasining kompyuterida; repozitoriydan tashqarida)
  scripts/check-config.mjs        `npm run check`: ilova ↔ server sozlamalari izchilligi, native fayllar yangilanganmi,
                                  offline sahifa va pwa.js mantiqining kichik testlari (CI'da ham ishlaydi)
```

Kerak: **Node.js 24+**. Android uchun **JDK 21** va Android SDK (Android Studio bilan keladi).
iOS uchun **Mac + Xcode 26+** (Capacitor 9 talabi).

```bash
cd mobile
npm ci              # birinchi marta
npm run sync        # www yaratish + cap sync (android, ios) + native sozlamalar
```

---

## Android

### 1-usul: GitHub Actions (kompyuterga hech narsa o'rnatmasdan)

`mobile/**` o'zgargan har push'da `.github/workflows/mobile-android.yml` ikkala ilovaning **debug APK**
faylini yig'adi: GitHub → **Actions** → "Mobile Android" → oxirgi run → **Artifacts**
(`autozapchast-customer-debug-apk`, `autozapchast-manager-debug-apk`). APK ni telefonga tashlab o'rnatish mumkin
(sozlamalarda "Noma'lum manbalardan o'rnatish"ga ruxsat bering). Debug APK — faqat sinov uchun.

### 2-usul: o'z kompyuterida (Android Studio)

```bash
cd mobile
npm ci
npm run sync:android
cd customer && npx cap open android          # menejer: cd manager
```

Android Studio'da ▶ Run (telefon USB orqali yoki emulyator). Buyruq qatoridan:
`cd customer/android && ./gradlew assembleDebug` → `app/build/outputs/apk/debug/app-debug.apk`.

### Imzolash va saytdan tarqatish (APK, do'konlarsiz)

Loyiha egasining qarori: hozircha Google Play / App Store'ga chiqarilmaydi. Ilovalar **imzolangan APK** ko'rinishida
saytdan yuklab olinadi: mijozlar — `https://autozapchast.uz/ilova/`, menejerlar — menejer paneli → **Yana** →
**Menejer ilovasi (APK)** (fayl yopiq joyda, faqat kirgan xodimga beriladi). iPhone uchun APK yo'q — `/ilova/`
sahifasida "Bosh ekranga qo'shish" (PWA) qo'llanmasi bor.

#### A. Imzo kaliti — bir marta (loyiha egasining kompyuterida)

Kerak: **Java JDK** (masalan, [Temurin 21](https://adoptium.net); `keytool` shu bilan keladi). Windows'da buyruqni
**Git Bash** ichida ishga tushiring.

```bash
bash mobile/scripts/create-keystore.sh          # kalit: ~/autozapchast-keys/autozapchast-release.jks (repozitoriydan tashqarida)
```

Skript parol so'raydi (kamida 8 belgi), kalitni yaratadi va quyidagilarni chiqaradi:
- **SHA-256 barmoq izi** → serverdagi `.env` ga: `MOBILE_ANDROID_SHA256_FINGERPRINTS=AA:BB:...` va
  `docker compose up -d` (Android App Links: `https://autozapchast.uz/...` havolalari ilovada ochiladi;
  tekshirish — `https://autozapchast.uz/.well-known/assetlinks.json`);
- **GitHub secrets** uchun qiymatlar.

> **Kalitni zaxiralang** (fleshka + parollar menejeri). Kalit yo'qolsa, yangi versiyani eski ilova ustiga o'rnatib
> bo'lmaydi — har bir foydalanuvchi ilovani o'chirib, qaytadan o'rnatishi kerak bo'ladi. Bitta kalit ikkala ilova
> uchun ishlatiladi. Kalit faylini hech qachon repozitoriyga qo'shmang.

#### B. GitHub secrets — bir marta

GitHub → repozitoriy → **Settings → Secrets and variables → Actions → New repository secret** — 4 ta:

| Secret | Qiymat |
|---|---|
| `ANDROID_KEYSTORE_BASE64` | skript chiqargan uzun qator (yoki `base64 < kalit.jks \| tr -d '\n' \| gh secret set ANDROID_KEYSTORE_BASE64`) |
| `ANDROID_KEYSTORE_PASSWORD` | kalit paroli |
| `ANDROID_KEY_ALIAS` | `autozapchast` |
| `ANDROID_KEY_PASSWORD` | o'sha parol (PKCS12 kalitda ikkalasi bir xil) |

#### C. Har yangi versiyada (5 qadam)

1. GitHub → **Actions** → **Mobile Android** → **Run workflow**: `release` ✔; `version_name` — masalan `1.1.0`
   (bo'sh qolsa `mobile/package.json` dagi version); `version_code` — odatda **bo'sh** qoldiring (run raqami olinadi,
   u har safar o'sadi).
2. Run tugagach (~15–25 daqiqa) — run sahifasi → **Artifacts**: `autozapchast-release-1.1.0-<kod>` (mijoz) va
   `az-menejer-release-1.1.0-<kod>` (menejer). Zip ichida imzolangan `autozapchast-1.1.0-<kod>.apk`
   (imzo CI'da `apksigner verify` bilan tekshiriladi) va `.aab` (keyinchalik Google Play uchun; saytga kerak emas).
   Run'ning **Summary** sahifasida admin uchun versiya, kod va APK SHA-256 jadvali bor.
3. Saytning admin paneli → **Mobil ilova → App releases → Add**: ilova (mijoz / menejer), *version name*,
   *version code* (Summary'dagi qiymatlar), APK fayli, ixtiyoriy "Nima yangi" (4 tilda). Katta fayl yuklanayotganda
   foiz ko'rsatiladi — sahifani yopmang. Server faylni tekshiradi (haqiqiy APK, 150 MB gacha, versiya kodi
   oldingisidan katta) va SHA-256 ni o'zi hisoblaydi — Summary'dagi bilan bir xil bo'lishi kerak.
4. **Published** belgisini qo'yib saqlang — `/ilova/` sahifasida darhol yangi versiya (eski versiya avtomatik
   almashadi; kerak bo'lsa eski yozuvdan belgini olib tashlash shart emas — eng katta *version code* beriladi).
5. Telefonda tekshiring: `/ilova/` → **APK yuklab olish** → o'rnatish (yangilash — eski ilova ustiga, ma'lumotlar
   saqlanadi). Yuklab olishlar soni admin ro'yxatida ko'rinadi.

Qo'shish va e'lon qilish — ega va adminlar ("Admins" guruhi); o'chirish — faqat ega; menejerlar admin panelga kirmaydi.
Lokal yig'ish (kompyuterda): `APP_VERSION_NAME=1.1.0 APP_VERSION_CODE=12 ANDROID_KEYSTORE_FILE=~/autozapchast-keys/autozapchast-release.jks
ANDROID_KEYSTORE_PASSWORD=... ANDROID_KEY_ALIAS=autozapchast ANDROID_KEY_PASSWORD=... ./gradlew assembleRelease`
→ `app/build/outputs/apk/release/app-release.apk`.

#### Keyinchalik Google Play (ixtiyoriy)

Play Console ($25) → ilova yaratish → **Play App Signing** → `.aab` ni Internal testing'ga. Shu kalitni "upload
key" sifatida ishlatish mumkin. Play o'z imzo kaliti bilan qayta imzolaydi: uning SHA-256 barmoq izini (Setup →
App integrity) ham `.env` dagi `MOBILE_ANDROID_SHA256_FINGERPRINTS` ga vergul bilan qo'shing. Diqqat: saytdan
o'rnatilgan APK va Play'dagi ilova imzosi har xil bo'lsa, biri ikkinchisining ustiga o'rnatilmaydi.

---

## iOS (iPhone va iPad) — Mac kerak

1. **Apple Developer Program** a'zoligi ($99/yil): https://developer.apple.com/programs/ — tashkilot sifatida
   ro'yxatdan o'tish uchun D-U-N-S raqami kerak bo'ladi.
2. Mac'da: Xcode 26+ (App Store'dan), Node.js 24+.
   ```bash
   cd mobile
   npm ci
   npm run sync:ios
   cd customer && npx cap open ios        # Xcode ochiladi (menejer: cd manager)
   ```
   iOS loyihasi **Swift Package Manager** bilan (CocoaPods kerak emas).
3. Xcode → App target → **Signing & Capabilities**: Team ni tanlang ("Automatically manage signing").
   **Associated Domains** (`applinks:autozapchast.uz`) allaqachon `App/App.entitlements` da — App ID uchun Apple
   Developer'da "Associated Domains" yoqiladi (avtomatik imzolashda Xcode o'zi yoqadi).
4. Serverdagi `.env` ga **Team ID** (Apple Developer → Membership, 10 belgi):
   ```
   MOBILE_APPLE_TEAM_ID=ABCDE12345
   ```
   Tekshirish: `https://autozapchast.uz/.well-known/apple-app-site-association`.
5. Sinov: Xcode'da iPhone/iPad simulyator yoki USB bilan ulangan qurilma → ▶.
6. Chiqarish: Product → **Archive** → Distribute App → **App Store Connect** → TestFlight (sinov) → App Store.
   App Store Connect'da: skrinshotlar (6.9" iPhone va 13" iPad — ilova iPad'ni ham qo'llaydi), maxfiylik
   siyosati havolasi, "App Privacy" anketasi. Menejer ilovasi uchun TestFlight yoki "Unlisted" tarqatish yetarli.

---

## Ikonka va logotipni almashtirish (bitta buyruq)

Haqiqiy logotip tayyor bo'lganda (kvadrat PNG, kamida 1024×1024, shaffof fon):

```bash
python scripts/make_icons.py --source path/to/logo.png      # repo ildizidan; fon ranglari: --bg, --bg-manager
cd mobile && npm run assets && npm run native              # Android mipmap + iOS AppIcon + splash
```

Bu buyruq saytning barcha ikonkalarini (PWA manifest, favicon, apple-touch-icon), menejer ilovasi ikonkalarini va
Android/iOS ikonka + splash ekranlarini yangilaydi. Natijani commit qiling.

## Staging (sinov) serverga ulash

```bash
CAP_SERVER_URL=https://staging.autozapchast.uz npm run sync
```

Domen `shared/config.ts` va `scripts/configure-native.mjs` da `CAP_SERVER_URL` dan olinadi (standart:
`https://autozapchast.uz`). Production'ga qaytish uchun o'zgaruvchisiz `npm run sync`. Staging serverining
`ALLOWED_HOSTS` va HTTPS sertifikati to'g'ri bo'lishi kerak.

## Versiyani oshirish

- **versionName / MARKETING_VERSION**: `mobile/package.json` dagi `"version"` (masalan `1.1.0`) → `npm run native`.
  Android'da `APP_VERSION_NAME` muhit o'zgaruvchisi (CI: `version_name` kiritmasi) ustun turadi.
- **versionCode** (Android, har yangi APK da oshishi shart — aks holda telefon yangilanishni o'rnatmaydi va admin
  panel faylni qabul qilmaydi): CI'da avtomatik — GitHub run raqami (`APP_VERSION_CODE`) yoki `version_code`
  kiritmasi. Lokal: `APP_VERSION_CODE=12 ./gradlew assembleRelease`.
- **Build** raqami (iOS): Xcode → target → General → Build (har yuklashda oshiring).

Sayt (HTML/CSS/JS) o'zgarishlari uchun ilovani qayta chiqarish **shart emas** — ilova saytni to'g'ridan-to'g'ri
ochadi. Qayta chiqarish faqat native qism (ikonka, ruxsatlar, Capacitor versiyasi, yangi plagin) o'zgarganda kerak.

## Tekshirish

```bash
cd mobile && npm run check                     # sozlamalar izchilligi (Node, tarmoqsiz)
# Brauzerda xatti-harakat (dev server + scripts/audit_fixtures.py, responsive_audit.mjs dagidek):
node scripts/pwa_behaviour_check.mjs --fixtures /tmp/audit.json --base http://localhost:8000   # repo ildizidan
```

Qurilmada qo'lda: ilovada mijoz kirish sahifasida noto'g'ri SMS kod kiriting — forma xatosi ko'rinishi kerak
("Internet yo'q" emas); `adb shell am start -a android.intent.action.VIEW -d https://autozapchast.uz/buyurtma/` —
ilova buyurtma sahifasida ochilishi kerak.

## Capacitor'ni yangilash

```bash
cd mobile
npm install @capacitor/core@latest @capacitor/cli@latest @capacitor/android@latest @capacitor/ios@latest --workspaces
npm run sync
```

`npx cap add` yoki yangilanishdan keyin har doim `npm run native` (ruxsatlar, yo'nalishlar, App Links qayta qo'yiladi).

## Loyiha egasi beradigan narsalar

| Nima | Qayerda kerak |
|---|---|
| Java JDK (kompyuterda) → `mobile/scripts/create-keystore.sh` | Imzo kaliti (bir marta, zaxiralanadi) |
| Kalit + parollar → 4 ta GitHub secret | Imzolangan release APK (saytdan tarqatish) |
| Kalit SHA-256 → `.env` `MOBILE_ANDROID_SHA256_FINGERPRINTS` | Android App Links |
| Google Play Console akkaunti (keyinchalik, ixtiyoriy) | Do'konga chiqarish |
| Apple Developer Program, Mac + Xcode | iOS ilovalarni yig'ish va chiqarish |
| Apple Team ID → `.env` `MOBILE_APPLE_TEAM_ID` | iOS Universal Links |
| Haqiqiy logotip (PNG 1024+) | `scripts/make_icons.py --source` |
| Firebase loyihasi (keyinroq) | Push-bildirishnomalar |
