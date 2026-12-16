// Native loyihalarni (android/, ios/) bizning talablarga moslaydi. Takroriy ishga tushirish xavfsiz (idempotent).
// `npx cap add` dan keyin yoki Capacitor yangilangandan keyin: `npm run native` (yoki `node scripts/configure-native.mjs android|ios`).
//
// Android: kamera ruxsati, planshet/ko'p oyna (resizeableActivity), App Links, versiya (env), release imzo (env).
// iOS: kamera/galereya ruxsat matnlari, iPad 4 yo'nalish + Split View, Universal Links (entitlements), status bar.
import { existsSync, readFileSync, writeFileSync } from 'node:fs';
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
    name: 'Autozapchast',
    color: '#111827',
    // Android intent-filter "exclude" bilmaydi — mijoz ilovasi faqat mijoz bo'limlarini oladi (menejer panelini emas)
    links: LANG_PREFIXES.flatMap((l) => [
      { attr: 'android:path', value: `${l}/` },
      ...CUSTOMER_PATHS.map((p) => ({ attr: 'android:pathPrefix', value: `${l}${p}` })),
    ]),
  },
  manager: {
    name: 'AZ Menejer',
    color: '#0f2a4a',
    links: LANG_PREFIXES.map((l) => ({ attr: 'android:pathPrefix', value: `${l}/manager` })),
  },
};

const IOS_TEXTS = {
  NSCameraUsageDescription:
    'Kamera texpasport yoki eski qism rasmini olish uchun kerak. / Камера нужна, чтобы сфотографировать техпаспорт или старую деталь.',
  NSPhotoLibraryUsageDescription:
    'Galereyadan texpasport yoki qism rasmini tanlash uchun. / Доступ к галерее нужен, чтобы выбрать фото техпаспорта или детали.',
};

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

  patch(join(dir, 'app/src/main/res/values/ic_launcher_background.xml'), (xml) =>
    xml.replace(/<color name="ic_launcher_background">[^<]*<\/color>/, `<color name="ic_launcher_background">${cfg.color}</color>`),
  );

  patch(join(dir, 'app/src/main/res/values/strings.xml'), (xml) =>
    xml
      .replace(/<string name="app_name">[^<]*<\/string>/, `<string name="app_name">${cfg.name}</string>`)
      .replace(/<string name="title_activity_main">[^<]*<\/string>/, `<string name="title_activity_main">${cfg.name}</string>`),
  );

  patch(join(dir, 'app/build.gradle'), (g) => {
    // Versiya: APP_VERSION_CODE (CI'da run raqami) va mobile/package.json dagi version
    g = g.replace(/versionCode [^\n]+\n/, 'versionCode Integer.parseInt(System.getenv("APP_VERSION_CODE") ?: "1")\n');
    g = g.replace(/versionName "[^"]*"/, `versionName "${version}"`);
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

function ios(flavor, cfg) {
  const dir = join(root, flavor, 'ios', 'App');
  if (!existsSync(dir)) return;
  console.log(`[ios] ${flavor}`);
  const all = '<array>\n\t\t<string>UIInterfaceOrientationPortrait</string>\n\t\t<string>UIInterfaceOrientationPortraitUpsideDown</string>\n\t\t<string>UIInterfaceOrientationLandscapeLeft</string>\n\t\t<string>UIInterfaceOrientationLandscapeRight</string>\n\t</array>';
  const phone = '<array>\n\t\t<string>UIInterfaceOrientationPortrait</string>\n\t\t<string>UIInterfaceOrientationLandscapeLeft</string>\n\t\t<string>UIInterfaceOrientationLandscapeRight</string>\n\t</array>';

  patch(join(dir, 'App', 'Info.plist'), (xml) => {
    xml = plistSet(xml, 'CFBundleDisplayName', `<string>${cfg.name}</string>`);
    xml = plistSet(xml, 'NSCameraUsageDescription', `<string>${IOS_TEXTS.NSCameraUsageDescription}</string>`);
    xml = plistSet(xml, 'NSPhotoLibraryUsageDescription', `<string>${IOS_TEXTS.NSPhotoLibraryUsageDescription}</string>`);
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
  patch(join(dir, 'App.xcodeproj', 'project.pbxproj'), (p) => {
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
