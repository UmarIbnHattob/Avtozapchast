// Mobil ilovalar sozlamalari izchilligini tekshiradi (`npm run check`). Hech narsani o'zgartirmaydi.
//
// 1) Ilova ↔ server: UA belgisi, paket/Bundle ID, ranglar bir xil (shared/config.ts, build-www.mjs,
//    configure-native.mjs, backend/config/settings.py, backend/apps/mobile/views.py).
// 2) Native loyihalar `npm run native` dan keyin yangilangan (MainActivity, zaxira qoidalari, iOS InfoPlist.strings),
//    www/ `npm run www` dan keyin yangilangan.
// 3) Kichik birlik testlari: offline sahifadagi "Qayta urinish" manzili, pwa.js dagi App Links va tashqi havola
//    muqobillari (funksiyalar fayldan olinib, node:vm ichida ishga tushiriladi).
//
// Xato bo'lsa — ro'yxat chiqadi va chiqish kodi 1.
import { existsSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import vm from 'node:vm';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const repo = join(root, '..');
const read = (p) => readFileSync(join(root, p), 'utf8');
const readRepo = (p) => readFileSync(join(repo, p), 'utf8');

const serverOrigin = (process.env.CAP_SERVER_URL || 'https://autozapchast.uz').replace(/\/+$/, '');
const errors = [];
let checks = 0;
function check(ok, message) {
  checks += 1;
  if (!ok) errors.push(message);
}
function eq(actual, expected, message) {
  check(actual === expected, `${message}: ${JSON.stringify(actual)} ≠ ${JSON.stringify(expected)}`);
}
function match(text, re, what) {
  const m = re.exec(text);
  if (!m) errors.push(`topilmadi: ${what}`);
  return m ? m[1] : undefined;
}

// --- 1) Ilova ↔ server ---
const config = read('shared/config.ts');
const settingsPy = readRepo('backend/config/settings.py');
const viewsPy = readRepo('backend/apps/mobile/views.py');
const buildWww = read('scripts/build-www.mjs');
const native = read('scripts/configure-native.mjs');

const appUa = match(config, /export const APP_UA = '([^']+)'/, 'shared/config.ts APP_UA');
const uaToken = match(settingsPy, /MOBILE_APP_UA_TOKEN = "([^"]+)"/, 'settings.MOBILE_APP_UA_TOKEN');
check(appUa && uaToken && appUa.startsWith(uaToken), `APP_UA (${appUa}) MOBILE_APP_UA_TOKEN (${uaToken}) bilan boshlanishi kerak`);
check(existsSync(join(repo, 'backend/static/js/pwa.js')) && readRepo('backend/static/js/pwa.js').includes(`/${uaToken.replace('/', '\\/')}/`),
  'pwa.js native ilovani shu UA belgisi bo\'yicha aniqlashi kerak');

const flavors = {
  customer: {
    settingsAndroid: 'MOBILE_ANDROID_PACKAGE', settingsIos: 'MOBILE_IOS_BUNDLE_ID', theme: 'CUSTOMER_THEME', path: '/',
  },
  manager: {
    settingsAndroid: 'MOBILE_ANDROID_MANAGER_PACKAGE', settingsIos: 'MOBILE_IOS_MANAGER_BUNDLE_ID', theme: 'MANAGER_THEME', path: '/manager/',
  },
};
for (const [flavor, f] of Object.entries(flavors)) {
  const block = match(config, new RegExp(`  ${flavor}: \\{([\\s\\S]*?)\\n  \\}`), `shared/config.ts ${flavor}`) || '';
  const appId = match(block, /appId: '([^']+)'/, `${flavor}.appId`);
  const color = match(block, /color: '([^']+)'/, `${flavor}.color`);
  const path = match(block, /path: '([^']+)'/, `${flavor}.path`);
  eq(path, f.path, `${flavor}: start sahifasi`);
  eq(match(settingsPy, new RegExp(`${f.settingsAndroid} = env\\("${f.settingsAndroid}", default="([^"]+)"\\)`), f.settingsAndroid), appId,
    `${flavor}: settings.${f.settingsAndroid} ≠ appId`);
  eq(match(settingsPy, new RegExp(`${f.settingsIos} = env\\("${f.settingsIos}", default="([^"]+)"\\)`), f.settingsIos), appId,
    `${flavor}: settings.${f.settingsIos} ≠ appId`);
  eq(match(viewsPy, new RegExp(`${f.theme} = "([^"]+)"`), f.theme), color, `${flavor}: manifest theme_color ≠ ilova rangi`);
  eq(match(buildWww, new RegExp(`${flavor}: \\{[^\\n]*color: '([^']+)'`), `build-www.mjs ${flavor}.color`), color, `${flavor}: build-www.mjs rangi`);
  const nBlock = match(native, new RegExp(`  ${flavor}: \\{([\\s\\S]*?)\\n    links:`), `configure-native.mjs ${flavor}`) || '';
  eq(match(nBlock, /pkg: '([^']+)'/, `configure-native ${flavor}.pkg`), appId, `${flavor}: configure-native.mjs pkg`);
  eq(match(nBlock, /color: '([^']+)'/, `configure-native ${flavor}.color`), color, `${flavor}: configure-native.mjs rangi`);
  const capCfg = read(`${flavor}/capacitor.config.ts`);
  check(capCfg.includes(`makeConfig('${flavor}')`), `${flavor}/capacitor.config.ts makeConfig('${flavor}') ni chaqirishi kerak`);

  // --- 2) Native loyihalar va www yangilanganmi ---
  const errorPath = match(config, /errorPath: '([^']+)'/, 'errorPath');
  const shared = read(`shared/www/${errorPath}`);
  const expectedWww = shared.replaceAll('__START_URL__', `${serverOrigin}${f.path}`).replaceAll('__COLOR__', color);
  check(existsSync(join(root, flavor, 'www', errorPath)) && read(`${flavor}/www/${errorPath}`) === expectedWww,
    `${flavor}/www/${errorPath} eskirgan — \`npm run www\``);

  const androidDir = join(root, flavor, 'android');
  if (existsSync(androidDir)) {
    const javaPath = `${flavor}/android/app/src/main/java/${appId.replaceAll('.', '/')}/MainActivity.java`;
    const activity = existsSync(join(root, javaPath)) ? read(javaPath) : '';
    check(activity.includes(`package ${appId};`), `${javaPath}: package ${appId}`);
    check(activity.includes('new AppWebViewClient(bridge)') && activity.includes('new SubFrameRequest(request), errorResponse'),
      `${javaPath}: HTTP xatoda offline sahifa ochilmasligi kerak — \`npm run native\``);
    const manifest = read(`${flavor}/android/app/src/main/AndroidManifest.xml`);
    check(manifest.includes('android:allowBackup="false"') && manifest.includes('@xml/data_extraction_rules'),
      `${flavor}: AndroidManifest zaxira nusxasi o'chirilmagan — \`npm run native\``);
    for (const x of ['data_extraction_rules.xml', 'backup_rules.xml']) {
      check(existsSync(join(androidDir, 'app/src/main/res/xml', x)), `${flavor}: res/xml/${x} yo'q`);
    }
    check(manifest.includes('APP_LINKS_START'), `${flavor}: App Links intent-filter yo'q`);
  }
  const iosDir = join(root, flavor, 'ios/App/App');
  if (existsSync(iosDir)) {
    const plist = read(`${flavor}/ios/App/App/Info.plist`);
    const cam = match(plist, /<key>NSCameraUsageDescription<\/key>\s*<string>([^<]*)<\/string>/, `${flavor} NSCameraUsageDescription`);
    check(cam && /^[\x20-\x7e]+$/.test(cam), `${flavor}: Info.plist dagi asosiy ruxsat matni inglizcha bo'lishi kerak`);
    const pbx = read(`${flavor}/ios/App/App.xcodeproj/project.pbxproj`);
    for (const lang of ['en', 'uz', 'uz-Cyrl', 'ru']) {
      const file = join(iosDir, `${lang}.lproj`, 'InfoPlist.strings');
      check(existsSync(file) && readFileSync(file, 'utf8').includes('"NSCameraUsageDescription" = "'),
        `${flavor}: ${lang}.lproj/InfoPlist.strings yo'q — \`npm run native\``);
      check(pbx.includes(`${lang}.lproj/InfoPlist.strings`), `${flavor}: Xcode loyihasida ${lang}.lproj/InfoPlist.strings yo'q`);
    }
  }
}

// --- 3) Birlik testlari ---
function extractFunction(src, name) {
  const start = src.indexOf(`function ${name}(`);
  if (start < 0) throw new Error(`function ${name} topilmadi`);
  let depth = 0;
  for (let i = src.indexOf('{', start); i < src.length; i++) {
    if (src[i] === '{') depth++;
    else if (src[i] === '}' && --depth === 0) return src.slice(start, i + 1);
  }
  throw new Error(`function ${name} yopilmagan`);
}

// error.html: "Qayta urinish" qaysi sahifani ochadi
{
  const html = read('shared/www/error.html');
  const fn = extractFunction(html, 'failedUrl');
  const run = (hash) => {
    const ctx = { window: { location: { hash } }, URL, decodeURIComponent };
    vm.runInNewContext(`var START_URL = "https://autozapchast.uz/"; ${fn}; result = failedUrl();`, ctx);
    return ctx.result;
  };
  const enc = encodeURIComponent;
  eq(run('#' + enc('https://autozapchast.uz/sorov/abc/')), 'https://autozapchast.uz/sorov/abc/', 'error.html: o\'z sahifasi');
  eq(run('#' + enc('https://www.autozapchast.uz/ru/buyurtma/')), 'https://www.autozapchast.uz/ru/buyurtma/', 'error.html: www');
  eq(run('#' + enc('https://evil.example/autozapchast.uz/')), '', 'error.html: begona domen');
  eq(run('#' + enc('http://autozapchast.uz/sorov/')), '', 'error.html: http');
  eq(run('#' + enc('https://autozapchast.uz/error.html')), '', 'error.html: o\'zi');
  eq(run(''), '', 'error.html: hash yo\'q');
  eq(run('#%E0%A4%A'), '', 'error.html: buzilgan hash');
}

// pwa.js: App Links manzili va tashqi havola muqobili
{
  const js = readRepo('backend/static/js/pwa.js');
  const target = extractFunction(js, 'appLinkTarget');
  const fallback = extractFunction(js, 'webFallback');
  const link = (raw, origin = 'https://autozapchast.uz') => {
    const u = new URL(origin);
    const ctx = { window: { location: { origin: u.origin, host: u.host } }, URL };
    vm.runInNewContext(`${target}; result = appLinkTarget(${JSON.stringify(raw)});`, ctx);
    return ctx.result;
  };
  eq(link('https://autozapchast.uz/sorov/t0k3n/'), 'https://autozapchast.uz/sorov/t0k3n/', 'appLinkTarget: o\'z domeni');
  eq(link('https://www.autozapchast.uz/ru/'), 'https://www.autozapchast.uz/ru/', 'appLinkTarget: www');
  eq(link('https://autozapchast.uz.evil.com/'), '', 'appLinkTarget: o\'xshash domen');
  eq(link('https://user:pw@autozapchast.uz/'), '', 'appLinkTarget: login@');
  eq(link('http://autozapchast.uz/'), '', 'appLinkTarget: http');
  eq(link('javascript:alert(1)'), '', 'appLinkTarget: javascript:');
  eq(link('not a url'), '', 'appLinkTarget: buzilgan');
  eq(link('http://localhost:8000/sorov/', 'http://localhost:8000'), 'http://localhost:8000/sorov/', 'appLinkTarget: joriy origin');
  const web = (raw) => {
    const ctx = { encodeURIComponent };
    vm.runInNewContext(`${fallback}; result = webFallback(${JSON.stringify(raw)});`, ctx);
    return ctx.result;
  };
  eq(web('tg://resolve?domain=autozapchast'), 'https://t.me/autozapchast', 'webFallback: Telegram');
  eq(web('whatsapp://send?phone=+998901234567'), 'https://wa.me/998901234567', 'webFallback: WhatsApp');
  eq(web('geo:41.31,69.24'), 'https://maps.google.com/?q=41.31%2C69.24', 'webFallback: geo');
  eq(web('tg://user?id=1'), '', 'webFallback: Telegram foydalanuvchi (veb muqobili yo\'q)');
  eq(web('tel:+998901234567'), '', 'webFallback: tel');
}

if (errors.length) {
  console.error(`${errors.length} ta muammo (${checks} tekshiruvdan):`);
  for (const e of errors) console.error(`  - ${e}`);
  process.exitCode = 1;
} else {
  console.log(`OK: ${checks} tekshiruv`);
}
