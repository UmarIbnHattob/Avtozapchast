// Native loyihalarni (android/, ios/) bizning talablarga moslaydi. Takroriy ishga tushirish xavfsiz (idempotent).
// `npx cap add` dan keyin yoki Capacitor yangilangandan keyin: `npm run native` (yoki `node scripts/configure-native.mjs android|ios`).
//
// Android: kamera ruxsati, planshet/ko'p oyna (resizeableActivity), App Links, versiya (env), release imzo (env),
//          zaxira nusxa o'chirilgan (sessiya cookie'lari bulutga/boshqa qurilmaga ko'chmasin),
//          MainActivity (HTTP 4xx/5xx javoblarida offline sahifa chiqmasin — faqat haqiqiy tarmoq xatosida).
// iOS: kamera/galereya ruxsat matnlari (inglizcha asosiy + en/uz/uz-Cyrl/ru InfoPlist.strings), iPad 4 yo'nalish +
//      Split View, Universal Links (entitlements), status bar.
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const only = process.argv[2]; // "android" | "ios" | undefined (ikkalasi)
const host = new URL(process.env.CAP_SERVER_URL || 'https://autozapchast.uz').host;
const version = JSON.parse(readFileSync(join(root, 'package.json'), 'utf8')).version;

const LANG_PREFIXES = ['', '/uz-cyrl', '/ru', '/en'];
const CUSTOMER_PATHS = ['/sorov', '/buyurtma', '/katalog', '/kabinet', '/garaj', '/kirish', '/yetkazish', '/tolov', '/qaytarish', '/aloqa', '/sahifa'];

const FLAVORS = {
  customer: {
    pkg: 'uz.autozapchast.app',
    name: 'Autozapchast',
    color: '#14213D',
    // Android intent-filter "exclude" bilmaydi — mijoz ilovasi faqat mijoz bo'limlarini oladi (menejer panelini emas)
    links: LANG_PREFIXES.flatMap((l) => [
      { attr: 'android:path', value: `${l}/` },
      ...CUSTOMER_PATHS.map((p) => ({ attr: 'android:pathPrefix', value: `${l}${p}` })),
    ]),
  },
  manager: {
    pkg: 'uz.autozapchast.manager',
    name: 'AZ Menejer',
    color: '#14213D',
    links: LANG_PREFIXES.map((l) => ({ attr: 'android:pathPrefix', value: `${l}/manager` })),
  },
};

// iOS ruxsat oynasi matnlari. Info.plist da — inglizcha (asosiy, CFBundleDevelopmentRegion = en),
// tarjimalar — <til>.lproj/InfoPlist.strings (tizim tili bo'yicha tanlanadi).
const IOS_TEXTS = {
  en: {
    NSCameraUsageDescription: 'The camera is used to take a photo of your vehicle registration certificate or the old part.',
    NSPhotoLibraryUsageDescription: 'Photo library access lets you choose a photo of your vehicle registration certificate or the part.',
  },
  uz: {
    NSCameraUsageDescription: 'Kamera texpasport yoki eski qism rasmini olish uchun kerak.',
    NSPhotoLibraryUsageDescription: 'Galereyaga ruxsat texpasport yoki qism rasmini tanlash uchun kerak.',
  },
  'uz-Cyrl': {
    NSCameraUsageDescription: 'Камера техпаспорт ёки эски қисм расмини олиш учун керак.',
    NSPhotoLibraryUsageDescription: 'Галереяга рухсат техпаспорт ёки қисм расмини танлаш учун керак.',
  },
  ru: {
    NSCameraUsageDescription: 'Камера нужна, чтобы сфотографировать техпаспорт или старую деталь.',
    NSPhotoLibraryUsageDescription: 'Доступ к галерее нужен, чтобы выбрать фото техпаспорта или детали.',
  },
};
const IOS_LANGS = Object.keys(IOS_TEXTS);

// Android: zaxira nusxadan (Google Drive) va qurilmadan qurilmaga ko'chirishdan hamma narsa chiqarib tashlanadi —
// WebView cookie'lari (menejer sessiyasi) boshqa qurilmada login qilmasdan ochilib qolmasin.
const BACKUP_DOMAINS = ['root', 'file', 'database', 'sharedpref', 'external'];
const DATA_EXTRACTION_RULES =
  '<?xml version="1.0" encoding="utf-8"?>\n' +
  '<!-- scripts/configure-native.mjs yaratadi. Android 12+: bulutga zaxira va qurilmadan qurilmaga ko\'chirish o\'chirilgan. -->\n' +
  '<data-extraction-rules>\n' +
  ['cloud-backup', 'device-transfer']
    .map((tag) => `    <${tag}>\n` + BACKUP_DOMAINS.map((d) => `        <exclude domain="${d}" path="." />\n`).join('') + `    </${tag}>\n`)
    .join('') +
  '</data-extraction-rules>\n';
const FULL_BACKUP_CONTENT =
  '<?xml version="1.0" encoding="utf-8"?>\n' +
  '<!-- scripts/configure-native.mjs yaratadi. Android 11 va eski: zaxira nusxaga hech narsa kirmaydi. -->\n' +
  '<full-backup-content>\n' +
  BACKUP_DOMAINS.map((d) => `    <exclude domain="${d}" path="." />\n`).join('') +
  '</full-backup-content>\n';

// MainActivity: Capacitor'ning BridgeWebViewClient i server.errorPath ni HAR QANDAY HTTP xato statusida (400, 404, 429,
// 503...) ham ochadi — forma xatolari, rate limit va 404 sahifalar o'rniga "Internet yo'q" chiqib qolardi.
// Bizning klient: HTTP xatoda — sahifa odatdagidek ko'rsatiladi; faqat asosiy freymning tarmoq xatosida offline sahifa,
// muvaffaqiyatsiz manzil esa "#" dan keyin uzatiladi ("Qayta urinish" aynan shu sahifani qayta ochadi).
function mainActivity(pkg) {
  return `package ${pkg};

// scripts/configure-native.mjs yaratadi — qo'lda o'zgartirmang (keyingi \`npm run native\` qayta yozadi).

import android.net.Uri;
import android.os.Bundle;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebView;
import androidx.activity.EdgeToEdge;
import com.getcapacitor.Bridge;
import com.getcapacitor.BridgeActivity;
import com.getcapacitor.BridgeWebViewClient;
import java.util.Map;

public class MainActivity extends BridgeActivity {

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        EdgeToEdge.enable(this);
        if (bridge != null) {
            bridge.setWebViewClient(new AppWebViewClient(bridge));
        }
    }

    /** Offline sahifani faqat haqiqiy tarmoq xatosida ko'rsatadi (HTTP 4xx/5xx — sayt javobi, odatdagidek ko'rinadi). */
    static class AppWebViewClient extends BridgeWebViewClient {

        private final Bridge appBridge;

        AppWebViewClient(Bridge bridge) {
            super(bridge);
            this.appBridge = bridge;
        }

        @Override
        public void onReceivedHttpError(WebView view, WebResourceRequest request, WebResourceResponse errorResponse) {
            // Capacitor tinglovchilari xabar oladi, lekin errorPath ochilmaydi (so'rov "asosiy freym emas" deb uzatiladi)
            super.onReceivedHttpError(view, new SubFrameRequest(request), errorResponse);
        }

        @Override
        public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
            super.onReceivedError(view, new SubFrameRequest(request), error);
            String errorUrl = appBridge.getErrorUrl();
            if (errorUrl == null || !request.isForMainFrame() || !isLoadFailure(error.getErrorCode())) {
                return;
            }
            String failed = request.getUrl().toString();
            if (failed.startsWith(errorUrl)) {
                return; // offline sahifaning o'zi ochilmasa — qayta-qayta yuklamaymiz
            }
            view.loadUrl(errorUrl + "#" + Uri.encode(failed));
        }

        /**
         * Sahifa yuklanmadi (DNS, ulanish, timeout, SSL, ...). ERROR_UNSUPPORTED_SCHEME (tg:, tel: kabi havolalar —
         * ular tashqi ilovada ochiladi) offline holat emas.
         */
        static boolean isLoadFailure(int code) {
            return code != ERROR_UNSUPPORTED_SCHEME;
        }
    }

    /** So'rovni "asosiy freym emas" qilib ko'rsatadigan o'rovchi (qolgan hamma narsa asl so'rovdan). */
    static class SubFrameRequest implements WebResourceRequest {

        private final WebResourceRequest request;

        SubFrameRequest(WebResourceRequest request) {
            this.request = request;
        }

        @Override
        public Uri getUrl() {
            return request.getUrl();
        }

        @Override
        public boolean isForMainFrame() {
            return false;
        }

        @Override
        public boolean isRedirect() {
            return request.isRedirect();
        }

        @Override
        public boolean hasGesture() {
            return request.hasGesture();
        }

        @Override
        public String getMethod() {
            return request.getMethod();
        }

        @Override
        public Map<String, String> getRequestHeaders() {
            return request.getRequestHeaders();
        }
    }
}
`;
}

function patch(file, fn) {
  if (!existsSync(file)) {
    console.warn(`  (yo'q, o'tkazib yuborildi) ${file}`);
    return;
  }
  const before = readFileSync(file, 'utf8');
  const after = fn(before);
  if (after !== before) {
    writeFileSync(file, after);
    console.log(`  o'zgardi: ${file.replace(root + '/', '')}`);
  }
}

function writeIfChanged(file, content) {
  if (existsSync(file) && readFileSync(file, 'utf8') === content) return;
  mkdirSync(dirname(file), { recursive: true });
  writeFileSync(file, content);
  console.log(`  o'zgardi: ${file.replace(root + '/', '')}`);
}

function android(flavor, cfg) {
  const dir = join(root, flavor, 'android');
  if (!existsSync(dir)) return;
  console.log(`[android] ${flavor}`);

  patch(join(dir, 'app/src/main/AndroidManifest.xml'), (xml) => {
    // Kamera (fayl tanlashda "rasmga olish"); kamerasiz planshetlar Google Play'da filtrlanmasin
    if (!xml.includes('android.permission.CAMERA')) {
      xml = xml.replace(
        '<uses-permission android:name="android.permission.INTERNET" />',
        '<uses-permission android:name="android.permission.INTERNET" />\n' +
          '    <uses-permission android:name="android.permission.CAMERA" />\n' +
          '    <uses-feature android:name="android.hardware.camera" android:required="false" />\n' +
          '    <uses-feature android:name="android.hardware.camera.autofocus" android:required="false" />',
      );
    }
    // Zaxira nusxa: o'chirilgan (WebView cookie'lari/sessiya bulutga va boshqa qurilmaga ko'chmasin)
    xml = xml.replace(/android:allowBackup="true"/, 'android:allowBackup="false"');
    if (!xml.includes('android:dataExtractionRules')) {
      xml = xml.replace(
        'android:allowBackup="false"',
        'android:allowBackup="false"\n        android:fullBackupContent="@xml/backup_rules"\n        android:dataExtractionRules="@xml/data_extraction_rules"',
      );
    }
    // Planshet: ko'p oyna, har qanday nisbat, barcha yo'nalishlar (screenOrientation berilmaydi = hammasi)
    if (!xml.includes('android:resizeableActivity')) {
      xml = xml.replace('android:supportsRtl="true"', 'android:supportsRtl="true"\n        android:resizeableActivity="true"');
    }
    if (!xml.includes('android:windowSoftInputMode')) {
      xml = xml.replace('android:launchMode="singleTask"', 'android:launchMode="singleTask"\n            android:windowSoftInputMode="adjustResize"');
    }
    // App Links (https://autozapchast.uz/... havolalari ilovada ochiladi; /.well-known/assetlinks.json kerak)
    xml = xml.replace(/\n\s*<!-- APP_LINKS_START[\s\S]*?APP_LINKS_END -->/g, '');
    const data = cfg.links.map((l) => `                <data ${l.attr}="${l.value}" />`).join('\n');
    const filter =
      `\n            <!-- APP_LINKS_START (scripts/configure-native.mjs yaratadi) -->\n` +
      `            <intent-filter android:autoVerify="true">\n` +
      `                <action android:name="android.intent.action.VIEW" />\n` +
      `                <category android:name="android.intent.category.DEFAULT" />\n` +
      `                <category android:name="android.intent.category.BROWSABLE" />\n` +
      `                <data android:scheme="https" />\n` +
      `                <data android:host="${host}" />\n` +
      `${data}\n` +
      `            </intent-filter>\n` +
      `            <!-- APP_LINKS_END -->`;
    xml = xml.replace(/(<category android:name="android.intent.category.LAUNCHER" \/>\s*<\/intent-filter>)/, `$1${filter}`);
    // Tashqi ilovalarni ochish (Android 11+ paket ko'rinishi): brauzer, telefon, Telegram
    if (!xml.includes('<queries>')) {
      xml = xml.replace(
        '    <!-- Permissions -->',
        '    <queries>\n' +
          '        <intent><action android:name="android.intent.action.VIEW" /><data android:scheme="https" /></intent>\n' +
          '        <intent><action android:name="android.intent.action.DIAL" /></intent>\n' +
          '        <intent><action android:name="android.intent.action.VIEW" /><data android:scheme="tel" /></intent>\n' +
          '        <intent><action android:name="android.intent.action.VIEW" /><data android:scheme="tg" /></intent>\n' +
          '        <intent><action android:name="android.media.action.IMAGE_CAPTURE" /></intent>\n' +
          '    </queries>\n\n    <!-- Permissions -->',
      );
    }
    return xml;
  });

  writeIfChanged(join(dir, 'app/src/main/res/xml/data_extraction_rules.xml'), DATA_EXTRACTION_RULES);
  writeIfChanged(join(dir, 'app/src/main/res/xml/backup_rules.xml'), FULL_BACKUP_CONTENT);
  writeIfChanged(join(dir, 'app/src/main/java', ...cfg.pkg.split('.'), 'MainActivity.java'), mainActivity(cfg.pkg));

  patch(join(dir, 'app/src/main/res/values/ic_launcher_background.xml'), (xml) =>
    xml.replace(/<color name="ic_launcher_background">[^<]*<\/color>/, `<color name="ic_launcher_background">${cfg.color}</color>`),
  );

  patch(join(dir, 'app/src/main/res/values/strings.xml'), (xml) =>
    xml
      .replace(/<string name="app_name">[^<]*<\/string>/, `<string name="app_name">${cfg.name}</string>`)
      .replace(/<string name="title_activity_main">[^<]*<\/string>/, `<string name="title_activity_main">${cfg.name}</string>`),
  );

  patch(join(dir, 'app/build.gradle'), (g) => {
    // Versiya: APP_VERSION_CODE (CI'da run raqami yoki qo'lda kiritilgan) va APP_VERSION_NAME (bo'lmasa —
    // mobile/package.json dagi version). Saytdan tarqatiladigan APK uchun versionCode har safar oshishi shart.
    g = g.replace(/versionCode [^\n]+\n/, 'versionCode Integer.parseInt(System.getenv("APP_VERSION_CODE") ?: "1")\n');
    g = g.replace(/versionName [^\n]+\n/, `versionName System.getenv("APP_VERSION_NAME") ?: "${version}"\n`);
    // Release imzo: kalit fayli va parollar faqat muhit o'zgaruvchilarida (CI secrets); bo'lmasa release imzosiz
    if (!g.includes('signingConfigs')) {
      g = g.replace(
        '    buildTypes {',
        '    signingConfigs {\n' +
          '        release {\n' +
          '            if (System.getenv("ANDROID_KEYSTORE_FILE")) {\n' +
          '                storeFile file(System.getenv("ANDROID_KEYSTORE_FILE"))\n' +
          '                storePassword System.getenv("ANDROID_KEYSTORE_PASSWORD")\n' +
          '                keyAlias System.getenv("ANDROID_KEY_ALIAS")\n' +
          '                keyPassword System.getenv("ANDROID_KEY_PASSWORD")\n' +
          '            }\n' +
          '        }\n' +
          '    }\n' +
          '    buildTypes {',
      );
      g = g.replace(
        "            proguardFiles getDefaultProguardFile('proguard-android-optimize.txt'), 'proguard-rules.pro'\n",
        "            proguardFiles getDefaultProguardFile('proguard-android-optimize.txt'), 'proguard-rules.pro'\n" +
          '            if (System.getenv("ANDROID_KEYSTORE_FILE")) {\n' +
          '                signingConfig signingConfigs.release\n' +
          '            }\n',
      );
    }
    return g;
  });
}

function plistSet(xml, key, valueXml) {
  const re = new RegExp(`\\s*<key>${key}</key>\\s*(<string>[^<]*</string>|<true/>|<false/>|<array>[\\s\\S]*?</array>)`);
  xml = xml.replace(re, '');
  return xml.replace(/<\/dict>\s*<\/plist>\s*$/, `\t<key>${key}</key>\n\t${valueXml}\n</dict>\n</plist>\n`);
}

// Xcode loyihasiga InfoPlist.strings (PBXVariantGroup) qo'shadi — bir marta (ID lar o'zgarmas, takroriy ishga tushirish xavfsiz)
const PBX_BUILD_ID = 'A7F0C1D2E3F4000000000001';
const PBX_GROUP_ID = 'A7F0C1D2E3F4000000000002';
const pbxFileId = (i) => `A7F0C1D2E3F40000000001${String(i).padStart(2, '0')}`;
const pbxQuote = (v) => (/^[A-Za-z0-9_.\/]+$/.test(v) ? v : `"${v}"`);

function pbxAddInfoPlistStrings(p) {
  if (!p.includes('InfoPlist.strings in Resources')) {
    p = p.replace(
      '/* End PBXBuildFile section */',
      `\t\t${PBX_BUILD_ID} /* InfoPlist.strings in Resources */ = {isa = PBXBuildFile; fileRef = ${PBX_GROUP_ID} /* InfoPlist.strings */; };\n/* End PBXBuildFile section */`,
    );
    const refs = IOS_LANGS.map(
      (l, i) =>
        `\t\t${pbxFileId(i)} /* ${l} */ = {isa = PBXFileReference; lastKnownFileType = text.plist.strings; name = ${pbxQuote(l)}; path = ${pbxQuote(`${l}.lproj/InfoPlist.strings`)}; sourceTree = "<group>"; };\n`,
    ).join('');
    p = p.replace('/* End PBXFileReference section */', `${refs}/* End PBXFileReference section */`);
    // App guruhi: Info.plist yoniga
    p = p.replace(
      /(\n(\t+)[0-9A-F]{24} \/\* Info\.plist \*\/,)/,
      `$1\n$2${PBX_GROUP_ID} /* InfoPlist.strings */,`,
    );
    // Resources bosqichi
    p = p.replace(
      /(isa = PBXResourcesBuildPhase;\s*buildActionMask = \d+;\s*files = \(\n)/,
      `$1\t\t\t\t${PBX_BUILD_ID} /* InfoPlist.strings in Resources */,\n`,
    );
    const children = IOS_LANGS.map((l, i) => `\t\t\t\t${pbxFileId(i)} /* ${l} */,\n`).join('');
    p = p.replace(
      '/* End PBXVariantGroup section */',
      `\t\t${PBX_GROUP_ID} /* InfoPlist.strings */ = {\n\t\t\tisa = PBXVariantGroup;\n\t\t\tchildren = (\n${children}\t\t\t);\n\t\t\tname = InfoPlist.strings;\n\t\t\tsourceTree = "<group>";\n\t\t};\n/* End PBXVariantGroup section */`,
    );
  }
  // Loyiha tillari
  p = p.replace(/knownRegions = \(([\s\S]*?)\);/, (m, body) => {
    const have = body.split(',').map((x) => x.trim().replace(/"/g, '')).filter(Boolean);
    const indent = (body.match(/\n(\t+)/) || [null, '\t\t\t\t'])[1];
    const want = [...have, ...IOS_LANGS.filter((l) => !have.includes(l))];
    return `knownRegions = (\n${want.map((l) => `${indent}${pbxQuote(l)},`).join('\n')}\n${indent.slice(1)});`;
  });
  return p;
}

function ios(flavor, cfg) {
  const dir = join(root, flavor, 'ios', 'App');
  if (!existsSync(dir)) return;
  console.log(`[ios] ${flavor}`);
  const all = '<array>\n\t\t<string>UIInterfaceOrientationPortrait</string>\n\t\t<string>UIInterfaceOrientationPortraitUpsideDown</string>\n\t\t<string>UIInterfaceOrientationLandscapeLeft</string>\n\t\t<string>UIInterfaceOrientationLandscapeRight</string>\n\t</array>';
  const phone = '<array>\n\t\t<string>UIInterfaceOrientationPortrait</string>\n\t\t<string>UIInterfaceOrientationLandscapeLeft</string>\n\t\t<string>UIInterfaceOrientationLandscapeRight</string>\n\t</array>';

  patch(join(dir, 'App', 'Info.plist'), (xml) => {
    xml = plistSet(xml, 'CFBundleDisplayName', `<string>${cfg.name}</string>`);
    xml = plistSet(xml, 'NSCameraUsageDescription', `<string>${IOS_TEXTS.en.NSCameraUsageDescription}</string>`);
    xml = plistSet(xml, 'NSPhotoLibraryUsageDescription', `<string>${IOS_TEXTS.en.NSPhotoLibraryUsageDescription}</string>`);
    xml = plistSet(xml, 'UISupportedInterfaceOrientations', phone);
    xml = plistSet(xml, 'UISupportedInterfaceOrientations~ipad', all);
    xml = plistSet(xml, 'UIRequiresFullScreen', '<false/>');
    xml = plistSet(xml, 'UIStatusBarStyle', '<string>UIStatusBarStyleLightContent</string>');
    xml = plistSet(xml, 'ITSAppUsesNonExemptEncryption', '<false/>');
    return xml;
  });

  // Universal Links: Associated Domains (Apple Developer'da App ID uchun yoqilgan bo'lishi kerak)
  const ent = join(dir, 'App', 'App.entitlements');
  const entXml =
    '<?xml version="1.0" encoding="UTF-8"?>\n' +
    '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n' +
    '<plist version="1.0">\n<dict>\n' +
    '\t<key>com.apple.developer.associated-domains</key>\n' +
    `\t<array>\n\t\t<string>applinks:${host}</string>\n\t\t<string>webcredentials:${host}</string>\n\t</array>\n` +
    '</dict>\n</plist>\n';
  if (!existsSync(ent) || readFileSync(ent, 'utf8') !== entXml) {
    writeFileSync(ent, entXml);
    console.log(`  o'zgardi: ${ent.replace(root + '/', '')}`);
  }
  // Ruxsat matnlarining tarjimalari: App/<til>.lproj/InfoPlist.strings
  for (const lang of IOS_LANGS) {
    const body = Object.entries(IOS_TEXTS[lang])
      .map(([k, v]) => `"${k}" = "${v.replace(/\\/g, '\\\\').replace(/"/g, '\\"')}";`)
      .join('\n');
    writeIfChanged(join(dir, 'App', `${lang}.lproj`, 'InfoPlist.strings'), `/* scripts/configure-native.mjs yaratadi */\n${body}\n`);
  }

  patch(join(dir, 'App.xcodeproj', 'project.pbxproj'), (p) => {
    p = pbxAddInfoPlistStrings(p);
    if (!p.includes('CODE_SIGN_ENTITLEMENTS')) {
      p = p.replace(/(\n(\s*)INFOPLIST_FILE = App\/Info.plist;)/g, '\n$2CODE_SIGN_ENTITLEMENTS = App/App.entitlements;$1');
    }
    // Universal (iPhone + iPad)
    p = p.replace(/TARGETED_DEVICE_FAMILY = "?[0-9,]+"?;/g, 'TARGETED_DEVICE_FAMILY = "1,2";');
    p = p.replace(/MARKETING_VERSION = [^;]+;/g, `MARKETING_VERSION = ${version};`);
    return p;
  });
}

for (const [flavor, cfg] of Object.entries(FLAVORS)) {
  if (!only || only === 'android') android(flavor, cfg);
  if (!only || only === 'ios') ios(flavor, cfg);
}
console.log('Tayyor.');
