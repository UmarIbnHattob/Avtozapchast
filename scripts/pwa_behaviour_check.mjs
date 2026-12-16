#!/usr/bin/env node
// PWA va native ilova (Capacitor) xatti-harakatini brauzerda tekshiradi (Playwright, Chromium).
// Native qism soxta `window.Capacitor` bilan simulyatsiya qilinadi (UA + plaginlar), service worker — soxta registratsiya.
//
// Tayyorgarlik: responsive_audit.mjs dagidek (runserver + audit_fixtures.py → /tmp/audit.json).
//   node scripts/pwa_behaviour_check.mjs --fixtures /tmp/audit.json [--base http://localhost:8000]
//
// Tekshiruvlar:
//   - App Links: appUrlOpen / getLaunchUrl o'z domenidagi sahifaga olib boradi, begona domen e'tiborsiz,
//     sovuq start havolasi sessiyada bir marta;
//   - tashqi havola: AppLauncher {completed:false} → veb muqobil (Browser) yoki xabar;
//   - Android "orqaga": so'rov ustasida oldingi qadam; to'ldirilgan formadan chiqishda tasdiqlash;
//   - "Yangi versiya" xabari: formasiz sahifada chiqadi, yopiladi (sessiya davomida), formali sahifada chiqmaydi,
//     ekran tepasida (pastki tugmalarni yopmaydi);
//   - o'rnatish banneri: formali sahifada, maydon fokusda yoki past ekranda chiqmaydi; taklif ishlatilgandan keyin
//     futerdagi tugma yashiriladi;
//   - offline sahifa (mobile/*/www/error.html): "Qayta urinish" ochilmagan sahifani qayta ochadi;
//   - HTTP 400 javobi oddiy sahifa sifatida ko'rsatiladi (server tomoni; native tomoni — MainActivity).
import { createRequire } from 'node:module';
import { execSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const require = createRequire(import.meta.url);
let pw;
try {
  pw = require('playwright');
} catch {
  pw = require(join(execSync('npm root -g').toString().trim(), 'playwright'));
}
const { chromium, devices } = pw;
const repo = join(dirname(fileURLToPath(import.meta.url)), '..');

const args = Object.fromEntries(
  process.argv.slice(2).reduce((acc, a, i, arr) => {
    if (a.startsWith('--')) acc.push([a.slice(2), arr[i + 1] && !arr[i + 1].startsWith('--') ? arr[i + 1] : true]);
    return acc;
  }, []),
);
const BASE = (args.base || 'http://localhost:8000').replace(/\/$/, '');
const FX = JSON.parse(readFileSync(args.fixtures, 'utf8'));
const APP_UA = devices['Pixel 7'].userAgent + ' AutozapchastApp/1.0 (customer)';

const results = [];
function ok(cond, name, detail = '') {
  results.push({ ok: !!cond, name, detail });
  console.log(`${cond ? 'ok  ' : 'FAIL'} ${name}${detail ? ' — ' + detail : ''}`);
}

// Soxta Capacitor: chaqiruvlar window.__calls da, tinglovchilar window.__L da
function fakeCapacitor(opts) {
  window.__calls = [];
  const L = (window.__L = {});
  window.Capacitor = {
    isNativePlatform: () => true,
    Plugins: {
      App: {
        addListener: (n, f) => { L[n] = f; window.__calls.push(['addListener', n]); return Promise.resolve({ remove() {} }); },
        exitApp: () => window.__calls.push(['exitApp']),
        getLaunchUrl: () => { window.__calls.push(['getLaunchUrl']); return Promise.resolve(opts.launchUrl ? { url: opts.launchUrl } : {}); },
      },
      AppLauncher: { openUrl: (o) => { window.__calls.push(['openUrl', o.url]); return Promise.resolve({ completed: false }); } },
      Browser: { open: (o) => { window.__calls.push(['browser', o.url]); return Promise.resolve(); } },
      SplashScreen: { hide: () => Promise.resolve() },
      SystemBars: { setStyle: () => Promise.resolve() },
    },
  };
  window.alert = (m) => window.__calls.push(['alert', m]);
  window.confirm = (m) => { window.__calls.push(['confirm', m]); return !!window.__confirmAnswer; };
}

// Soxta service worker: kutayotgan (waiting) yangi versiya bor
function fakeServiceWorker() {
  window.__swMessages = [];
  const waiting = { postMessage: (m) => window.__swMessages.push(m.type), addEventListener() {} };
  const reg = { waiting, installing: null, addEventListener() {}, update: () => Promise.resolve() };
  const sw = { controller: {}, register: () => Promise.resolve(reg), addEventListener() {} };
  Object.defineProperty(navigator, 'serviceWorker', { get: () => sw, configurable: true });
  Object.defineProperty(window, 'isSecureContext', { get: () => true });
}

const browser = await chromium.launch();
const host = new URL(BASE).hostname;

async function nativeContext(opts = {}) {
  const ctx = await browser.newContext({
    viewport: { width: 412, height: 839 }, userAgent: APP_UA, isMobile: true, hasTouch: true, serviceWorkers: 'block',
  });
  await ctx.addInitScript(fakeCapacitor, opts);
  return ctx;
}

try {
  // --- App Links ---
  {
    const ctx = await nativeContext({ launchUrl: `${BASE}/buyurtma/` });
    const p = await ctx.newPage();
    await p.goto(BASE + '/');
    await p.waitForURL(`${BASE}/buyurtma/`, { timeout: 5000 }).catch(() => {});
    ok(p.url() === `${BASE}/buyurtma/`, 'getLaunchUrl: sovuq start havolasi ochiladi', p.url());
    await p.goto(BASE + '/katalog/');
    await p.waitForTimeout(400);
    ok(p.url() === `${BASE}/katalog/`, 'getLaunchUrl: keyingi sahifalarda qayta yo\'naltirmaydi', p.url());
    await p.evaluate((u) => window.__L.appUrlOpen({ url: u }), 'https://evil.example/sorov/');
    await p.waitForTimeout(300);
    ok(p.url() === `${BASE}/katalog/`, 'appUrlOpen: begona domen e\'tiborsiz');
    await p.evaluate((u) => window.__L.appUrlOpen({ url: u }), `${BASE}/sorov/${FX.inquiry_token}/`);
    await p.waitForURL(`${BASE}/sorov/${FX.inquiry_token}/`, { timeout: 5000 }).catch(() => {});
    ok(p.url() === `${BASE}/sorov/${FX.inquiry_token}/`, 'appUrlOpen: ochiq ilovada havola sahifasi ochiladi', p.url());
    await ctx.close();
  }
  {
    const ctx = await nativeContext({ launchUrl: 'https://evil.example/' });
    const p = await ctx.newPage();
    await p.goto(BASE + '/');
    await p.waitForTimeout(400);
    ok(p.url() === `${BASE}/`, 'getLaunchUrl: begona domen e\'tiborsiz', p.url());
    await ctx.close();
  }

  // --- Tashqi havolalar: {completed:false} → muqobil ---
  {
    const ctx = await nativeContext();
    const p = await ctx.newPage();
    await p.goto(BASE + '/aloqa/');
    await p.evaluate(() => {
      window.__calls = [];
      for (const href of ['whatsapp://send?phone=998901234567', 'tg://user?id=1']) {
        const a = document.createElement('a');
        a.href = href;
        a.textContent = 'x';
        document.body.appendChild(a);
        a.click();
      }
    });
    await p.waitForTimeout(300);
    const calls = await p.evaluate(() => window.__calls);
    ok(calls.some((c) => c[0] === 'browser' && c[1] === 'https://wa.me/998901234567'), 'AppLauncher {completed:false}: WhatsApp → wa.me', JSON.stringify(calls));
    ok(calls.some((c) => c[0] === 'alert'), 'AppLauncher {completed:false}: veb muqobili yo\'q → xabar');
    await ctx.close();
  }

  // --- Android "orqaga": so'rov ustasi va to'ldirilgan forma ---
  {
    const ctx = await nativeContext();
    const p = await ctx.newPage();
    await p.goto(BASE + '/');
    await p.goto(BASE + '/sorov/');
    await p.fill('[name=vehicle_text]', 'Toyota Camry 2015');
    await p.click('[data-next]');
    const step = () => p.evaluate(() => [...document.querySelectorAll('[data-step]')].find((s) => !s.hidden).dataset.step);
    ok((await step()) === '2', 'wizard: 2-qadamga o\'tildi');
    await p.evaluate(() => { window.__calls = []; window.__L.backButton({ canGoBack: true }); });
    await p.waitForTimeout(200);
    ok((await step()) === '1' && p.url() === `${BASE}/sorov/`, '"orqaga" 2-qadamda → 1-qadam (sahifa o\'zgarmaydi)');
    await p.evaluate(() => { window.__calls = []; window.__confirmAnswer = false; window.__L.backButton({ canGoBack: true }); });
    await p.waitForTimeout(300);
    const calls = await p.evaluate(() => window.__calls);
    ok(calls.some((c) => c[0] === 'confirm') && p.url() === `${BASE}/sorov/`, '"orqaga" to\'ldirilgan formada → tasdiqlash, "Yo\'q" — sahifada qoladi');
    await p.evaluate(() => { window.__confirmAnswer = true; window.__L.backButton({ canGoBack: true }); });
    await p.waitForURL(`${BASE}/`, { timeout: 5000 }).catch(() => {});
    ok(p.url() === `${BASE}/`, '"orqaga" tasdiqlangandan keyin oldingi sahifa', p.url());
    await ctx.close();
  }

  // --- "Yangi versiya" xabari ---
  {
    const ctx = await browser.newContext({ ...devices['Pixel 7'], serviceWorkers: 'block' });
    await ctx.addInitScript(fakeServiceWorker);
    const p = await ctx.newPage();
    await p.goto(BASE + '/yetkazish/');
    await p.waitForTimeout(300);
    const box = await p.evaluate(() => {
      const t = document.getElementById('pwa-update');
      const r = t.getBoundingClientRect();
      return { shown: !t.hidden, top: r.top, bottom: r.bottom, h: innerHeight };
    });
    ok(box.shown, 'toast: formasiz sahifada ko\'rsatiladi');
    ok(box.bottom < box.h / 2, 'toast: ekran tepasida (pastki tugmalarni yopmaydi)', JSON.stringify(box));
    await p.click('[data-pwa-update-dismiss]');
    ok(await p.evaluate(() => document.getElementById('pwa-update').hidden), 'toast: × bilan yopiladi');
    await p.goto(BASE + '/tolov/');
    await p.waitForTimeout(300);
    ok(await p.evaluate(() => document.getElementById('pwa-update').hidden), 'toast: yopilgandan keyin shu sessiyada qayta chiqmaydi');
    await ctx.close();

    const ctx2 = await browser.newContext({ ...devices['Pixel 7'], serviceWorkers: 'block' });
    await ctx2.addInitScript(fakeServiceWorker);
    await ctx2.addCookies([{ name: 'sessionid', value: FX.customer_session, domain: host, path: '/' }]);
    const p2 = await ctx2.newPage();
    for (const path of ['/kirish/', `/sorov/${FX.inquiry_token}/`, '/sorov/']) {
      await p2.goto(BASE + path);
      await p2.waitForTimeout(300);
      ok(await p2.evaluate(() => document.getElementById('pwa-update').hidden), `toast: formali sahifada chiqmaydi (${path})`);
    }
    await p2.goto(BASE + '/aloqa/');
    ok(JSON.stringify(await p2.evaluate(() => window.__swMessages)) === '[]', 'toast: formali sahifada SKIP_WAITING faqat sahifadan chiqishda');
    await ctx2.close();
  }

  // --- O'rnatish banneri ---
  {
    const bip = (p, outcome = 'dismissed') =>
      p.evaluate((o) => {
        const e = new Event('beforeinstallprompt', { cancelable: true });
        window.__prompted = 0;
        e.prompt = () => { window.__prompted++; };
        e.userChoice = Promise.resolve({ outcome: o });
        window.dispatchEvent(e);
      }, outcome);
    const state = (p) => p.evaluate(() => ({
      banner: !document.getElementById('pwa-install-banner').hidden,
      footer: !document.querySelector('.footer-install').hidden,
    }));
    const mk = async (viewport) => {
      const ctx = await browser.newContext({ ...devices['Pixel 7'], ...(viewport ? { viewport } : {}), serviceWorkers: 'block' });
      await ctx.addInitScript(() => { try { localStorage.setItem('zap.install.visits', '3'); sessionStorage.setItem('zap.install.visits', '1'); } catch (e) { /* */ } });
      return ctx;
    };
    let ctx = await mk();
    const p = await ctx.newPage();
    await p.goto(BASE + '/yetkazish/');
    await bip(p);
    ok((await state(p)).banner, 'banner: formasiz sahifada ko\'rsatiladi');
    for (const path of ['/', '/kirish/', '/buyurtma/', '/garaj/', '/sorov/']) {
      await p.goto(BASE + path);
      await bip(p);
      const s = await state(p);
      ok(!s.banner && s.footer, `banner: formali sahifada chiqmaydi, futer tugmasi bor (${path})`);
    }
    await p.goto(BASE + '/katalog/qidiruv/?q=filtr');
    await bip(p);
    const searchPage = await state(p);
    await p.focus('main input[name=q]');
    await p.waitForTimeout(100);
    ok(!(await state(p)).banner, 'banner: maydon fokusda — yashiriladi', `oldin: ${searchPage.banner}`);
    await p.goto(BASE + '/yetkazish/');
    await bip(p, 'dismissed');
    await p.click('.pwa-banner-install');
    await p.waitForTimeout(200);
    const after = await state(p);
    ok(!after.banner && !after.footer, 'o\'rnatish taklifi rad etilgandan keyin banner va futer tugmasi yashiriladi', JSON.stringify(after));
    await ctx.close();
    ctx = await mk({ width: 390, height: 500 });
    const p2 = await ctx.newPage();
    await p2.goto(BASE + '/yetkazish/');
    await bip(p2);
    ok(!(await state(p2)).banner, 'banner: past ekranda (klaviatura ochiq, 390×500) chiqmaydi');
    await ctx.close();
  }

  // --- Offline sahifa: "Qayta urinish" ---
  {
    const html = readFileSync(join(repo, 'mobile/customer/www/error.html'), 'utf8');
    const ctx = await browser.newContext({ viewport: { width: 390, height: 800 } });
    const visited = [];
    await ctx.route('https://autozapchast.uz/**', (route) => {
      const url = route.request().url();
      if (url.endsWith('/error.html')) return route.fulfill({ contentType: 'text/html; charset=utf-8', body: html });
      visited.push(url);
      return route.fulfill({ contentType: 'text/html', body: '<p>ok</p>' });
    });
    const p = await ctx.newPage();
    await p.goto('https://autozapchast.uz/error.html#' + encodeURIComponent('https://autozapchast.uz/ru/sorov/abc/'));
    await p.click('#retry');
    await p.waitForTimeout(300);
    ok(visited.includes('https://autozapchast.uz/ru/sorov/abc/'), 'error.html: "Qayta urinish" ochilmagan sahifaga qaytadi', JSON.stringify(visited));
    visited.length = 0;
    // Tarixda faqat offline sahifa (sovuq start) — bosh sahifa ochiladi
    const p2 = await ctx.newPage();
    await p2.addInitScript(() => Object.defineProperty(History.prototype, 'length', { get: () => 1 }));
    await p2.goto('https://autozapchast.uz/error.html#' + encodeURIComponent('https://evil.example/'));
    await p2.click('#retry');
    await p2.waitForTimeout(300);
    ok(visited.length === 1 && visited[0] === 'https://autozapchast.uz/', 'error.html: noma\'lum manzil → bosh sahifa', JSON.stringify(visited));
    await ctx.close();
  }

  // --- HTTP 400: forma xatosi oddiy sahifa (status 400 + forma) ---
  {
    const ctx = await nativeContext();
    const p = await ctx.newPage();
    await p.goto(BASE + '/buyurtma/');
    const [resp] = await Promise.all([p.waitForNavigation(), p.click('main form[method=post] [type=submit]')]);
    const hasForm = await p.evaluate(() => !!document.querySelector('main form[method=post]'));
    ok(resp && resp.status() === 400 && hasForm, 'HTTP 400 (forma xatosi) — sahifa forma bilan ko\'rsatiladi', `status ${resp && resp.status()}`);
    await ctx.close();
  }
} finally {
  await browser.close();
}

const failed = results.filter((r) => !r.ok);
console.log(`\n${results.length} tekshiruv, ${failed.length} muammo`);
process.exitCode = failed.length ? 1 : 0;
