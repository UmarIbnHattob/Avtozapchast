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

> **Google Play / App Store siyosati haqida.** "Saytni o'rab qo'yilgan ilova" (wrapper) "minimal funksionallik"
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

### Imzolash va Google Play'ga chiqarish

1. **Google Play Console** akkaunti (bir martalik $25): https://play.google.com/console — loyiha egasi nomidan.
2. **Yuklash kaliti (upload key)** yaratish — bir marta, kalitni va parollarni xavfsiz saqlang (yo'qolsa tiklash qiyin):
   ```bash
   keytool -genkeypair -v -keystore autozapchast-upload.keystore -alias upload \
     -keyalg RSA -keysize 4096 -validity 10000
   ```
   Bitta kalit ikkala ilova uchun ishlatilishi mumkin.
3. GitHub → Settings → Secrets and variables → Actions → quyidagi **secrets**:
   - `ANDROID_KEYSTORE_BASE64` — `base64 -w0 autozapchast-upload.keystore` natijasi
   - `ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_ALIAS` (`upload`), `ANDROID_KEY_PASSWORD`
4. Actions → "Mobile Android" → **Run workflow** → `release` ✔ → Artifacts'da imzolangan **.aab** (Google Play uchun)
   va .apk. Lokal: muhit o'zgaruvchilari `ANDROID_KEYSTORE_FILE`, `ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_ALIAS`,
   `ANDROID_KEY_PASSWORD` bilan `./gradlew bundleRelease`.
5. Play Console → ilova yaratish (har biri alohida: "Autozapchast" va "AZ Menejer") → **Play App Signing** yoqilgan
   holda .aab ni avval **Internal testing** ga yuklang → sinovdan so'ng Production.
   Menejer ilovasini ommaga chiqarish shart emas: **Internal testing** yoki "Managed Google Play" (yopiq) yetarli.
6. Do'kon sahifasi uchun: ikonka 512×512 (`backend/static/img/icons/icon-512.png`), feature graphic 1024×500,
   telefon va planshet skrinshotlari, maxfiylik siyosati havolasi (`https://autozapchast.uz/sahifa/privacy/`),
   "Data safety" anketasi (telefon raqami, ism, rasm — buyurtma uchun yig'iladi).
7. **App Links** ishlashi uchun: Play Console → Setup → **App integrity** → "App signing key certificate" va
   "Upload key certificate" dagi **SHA-256** barmoq izlarini serverdagi `.env` ga yozing:
   ```
   MOBILE_ANDROID_SHA256_FINGERPRINTS=AA:BB:...,CC:DD:...
   ```
   Tekshirish: `https://autozapchast.uz/.well-known/assetlinks.json`.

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
- **versionCode** (Android, har yuklashda oshishi shart): CI'da avtomatik — GitHub run raqami
  (`APP_VERSION_CODE`). Lokal: `APP_VERSION_CODE=12 ./gradlew bundleRelease`.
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
| Google Play Console akkaunti | Android ilovalarni chiqarish |
| Upload keystore + parollar → GitHub secrets | Imzolangan release AAB |
| Play App Signing SHA-256 → `.env` `MOBILE_ANDROID_SHA256_FINGERPRINTS` | Android App Links |
| Apple Developer Program, Mac + Xcode | iOS ilovalarni yig'ish va chiqarish |
| Apple Team ID → `.env` `MOBILE_APPLE_TEAM_ID` | iOS Universal Links |
| Haqiqiy logotip (PNG 1024+) | `scripts/make_icons.py --source` |
| Firebase loyihasi (keyinroq) | Push-bildirishnomalar |
