#!/usr/bin/env node
// Responsive audit: barcha ochiq sahifalar (va menejer paneli) × telefon/planshet/desktop o'lchamlari × tillar.
//
// Tayyorgarlik (dev muhit, DEBUG=1):
//   cd backend && python manage.py runserver 8000
//   python manage.py shell < ../scripts/audit_fixtures.py | grep AUDIT_JSON= | cut -d= -f2- > /tmp/audit.json
// Ishga tushirish:
//   node scripts/responsive_audit.mjs --fixtures /tmp/audit.json [--base http://localhost:8000]
//        [--only customer|manager] [--shots DIR] [--devices se,fold,...] [--langs uz,ru] [--json out.json]
//        [--theme dark|light]  (dizayn tizimi mavzusi: localStorage "zap.theme"; berilmasa — brauzer sozlamasi, ya'ni qorong'i)
//
// Tekshiruvlar: gorizontal siljish (sahifa va viewport'dan chiqqan elementlar), matn o'z qutisidan chiqishi,
// bosish maydoni < 44×44, input shrift < 16px (iOS zoom), dialog/modal ekranga sig'ishi, konsol xatolari,
// fokusdagi maydon yopishqoq panel ostida qolishi (Tab bilan maydonlar bo'ylab yurib; `focus: true` sahifalar, uz/ru).
import { createRequire } from 'node:module';
import { execSync } from 'node:child_process';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';

const require = createRequire(import.meta.url);
let pw;
try {
  pw = require('playwright');
} catch {
  pw = require(join(execSync('npm root -g').toString().trim(), 'playwright'));
}
const { chromium, devices } = pw;

const args = Object.fromEntries(
  process.argv.slice(2).reduce((acc, a, i, arr) => {
    if (a.startsWith('--')) acc.push([a.slice(2), arr[i + 1] && !arr[i + 1].startsWith('--') ? arr[i + 1] : true]);
    return acc;
  }, []),
);
const BASE = (args.base || 'http://localhost:8000').replace(/\/$/, '');
const FX = JSON.parse(readFileSync(args.fixtures, 'utf8'));
const SHOTS = args.shots || null;
if (SHOTS) mkdirSync(SHOTS, { recursive: true });

const androidUA = devices['Pixel 7'].userAgent;
const ipadUA = devices['iPad Mini'].userAgent;
function custom(w, h, ua, dpr = 2, mobile = true) {
  return { viewport: { width: w, height: h }, userAgent: ua, deviceScaleFactor: dpr, isMobile: mobile, hasTouch: mobile };
}
function dev(name) {
  const d = { ...devices[name] };
  delete d.defaultBrowserType;
  return d;
}
const DEVICES = {
  fold: custom(280, 653, androidUA, 3), // Galaxy Fold (yopiq) — stress test
  small320: custom(320, 568, devices['iPhone SE'].userAgent, 2),
  s8: dev('Galaxy S8'), // 360×740
  se: dev('iPhone SE (3rd gen)'), // 375×667
  i390: dev('iPhone 13'), // 390×844 — asosiy telefon kengligi (§2.2)
  pixel7: dev('Pixel 7'), // 412×915
  promax: dev('iPhone 15 Pro Max'), // 430×932
  'se-land': dev('iPhone SE (3rd gen) landscape'), // 667×375
  'pixel7-land': dev('Pixel 7 landscape'),
  'ipad-mini': dev('iPad Mini'), // 768×1024
  'ipad-mini-land': dev('iPad Mini landscape'),
  'tab-s7': custom(800, 1280, androidUA.replace('Pixel 7', 'SM-T870').replace(' Mobile', ''), 2),
  'ipad-air': custom(820, 1180, ipadUA, 2),
  'ipad-air-land': custom(1180, 820, ipadUA, 2),
  'ipad-pro': custom(1024, 1366, ipadUA, 2),
  'ipad-pro-land': custom(1366, 1024, ipadUA, 2),
  d1280: custom(1280, 800, undefined, 1, false),
  d1920: custom(1920, 1080, undefined, 1, false),
};
const SHOT_DEVICES = new Set((args['shot-devices'] || 'fold,se,se-land,ipad-mini,ipad-pro-land,d1280').split(','));
const deviceNames = args.devices ? args.devices.split(',') : Object.keys(DEVICES);
const LANGS = args.langs ? args.langs.split(',') : ['uz', 'ru', 'uz-cyrl', 'en'];
const SPOT_LANGS = new Set(['uz-cyrl', 'en']); // faqat ayrim qurilmalarda
const SPOT_DEVICES = new Set(['fold', 'se', 'ipad-mini', 'd1280']);

const CUSTOMER_PAGES = [
  ['home', '/'],
  ['wizard-1', '/sorov/', { step: 1 }],
  ['wizard-2', '/sorov/', { step: 2 }],
  ['wizard-3', '/sorov/', { step: 3 }],
  ['wizard-4', '/sorov/', { step: 4 }],
  ['request', `/sorov/${FX.inquiry_token}/`, { focus: 'quote' }],
  ['order', `/buyurtma/${FX.order_token}/`],
  ['lookup', '/buyurtma/'],
  ['catalog', '/katalog/'],
  ['part', null, { firstPart: true }],
  ['search', '/katalog/qidiruv/?q=filtr'],
  ['login', '/kirish/'],
  ['cabinet', '/kabinet/', { customer: true }],
  ['garage', '/garaj/'],
  ['delivery', '/yetkazish/'],
  ['payment', '/tolov/'],
  ['returns', '/qaytarish/'],
  ['contacts', '/aloqa/'],
  ['privacy', '/sahifa/privacy/'],
  ['oferta', '/sahifa/oferta/'],
  ['404', '/bunday-sahifa-yoq/'],
  ['offline', '/offline/'],
];
const MANAGER_PAGES = [
  ['m-login', '/manager/kirish/', { anon: true }],
  ['m-dashboard', '/manager/'],
  ['m-inquiries', '/manager/sorovlar/'],
  ['m-add', '/manager/sorovlar/yangi/', { focus: true }],
  ['m-inquiry', `/manager/sorovlar/${FX.inquiry_id}/`, { focus: true }],
  ['m-inquiry-quote', `/manager/sorovlar/${FX.inquiry_id}/`, { openFolds: true }],
  ['m-quote-edit', `/manager/variant/${FX.quote_id}/`, { focus: true }],
  ['m-orders', '/manager/buyurtmalar/'],
  ['m-order', `/manager/buyurtmalar/${FX.order_id}/`, { openFolds: true, focus: true }],
  ['m-holidays', '/manager/bayramlar/'],
  ['m-rates', '/manager/kurslar/'],
  ['m-more', '/manager/menyu/'],
  // 3-bosqich: qolgan menejer sahifalari (sozlamalar va xodimlar — ega sessiyasi bilan, FX.staff_id ixtiyoriy)
  ['m-claims', '/manager/tolov-xabarlari/'],
  ['m-qrs', '/manager/qr-kodlar/', { openFolds: true }],
  ['m-ai', '/manager/ai-xarajat/'],
  ['m-settings', '/manager/sozlamalar/', { focus: true }],
  ['m-staff', '/manager/xodimlar/'],
  ...(FX.staff_id ? [['m-staff-edit', `/manager/xodimlar/${FX.staff_id}/`]] : []),
];
const groups = [];
if (args.only !== 'manager') groups.push(['customer', CUSTOMER_PAGES]);
if (args.only !== 'customer') groups.push(['manager', MANAGER_PAGES]);

function langPath(lang, path) {
  return lang === 'uz' ? path : `/${lang}${path}`;
}

// Brauzer ichida bajariladigan tekshiruv
function inPageAudit() {
  const vw = document.documentElement.clientWidth;
  const res = { overflowX: 0, offscreen: [], textOverflow: [], smallTargets: [], smallFonts: [], dialogs: [] };
  res.overflowX = document.documentElement.scrollWidth - vw;
  const sel = (el) => {
    let s = el.tagName.toLowerCase();
    if (el.id) s += '#' + el.id;
    if (el.classList.length) s += '.' + [...el.classList].slice(0, 2).join('.');
    const t = (el.innerText || el.value || el.getAttribute('aria-label') || '').trim().replace(/\s+/g, ' ').slice(0, 30);
    return t ? `${s} "${t}"` : s;
  };
  const visible = (el) => {
    const st = getComputedStyle(el);
    if (st.visibility === 'hidden' || st.display === 'none' || Number(st.opacity) === 0) return false;
    if (el.closest('[hidden], dialog:not([open]), details:not([open]) > :not(summary)')) return false;
    const r = el.getBoundingClientRect();
    if (r.width === 0 || r.height === 0) return false;
    if (st.clip === 'rect(0px, 0px, 0px, 0px)' || st.clipPath === 'inset(50%)') return false;
    return true;
  };
  const inScroller = (el) => {
    for (let p = el.parentElement; p && p !== document.body; p = p.parentElement) {
      const ox = getComputedStyle(p).overflowX;
      if (ox === 'auto' || ox === 'scroll' || ox === 'hidden' || ox === 'clip') return true;
    }
    return false;
  };
  const all = document.body.querySelectorAll('*');
  for (const el of all) {
    if (el.closest('svg') && el.tagName.toLowerCase() !== 'svg') continue;
    if (el.closest('.skip-link, .visually-hidden, .hp-field, template, script, style')) continue;
    if (!visible(el)) continue;
    const r = el.getBoundingClientRect();
    const st = getComputedStyle(el);
    if ((r.right > vw + 1 || r.left < -1) && !inScroller(el) && st.position !== 'fixed') {
      res.offscreen.push(`${sel(el)} [${Math.round(r.left)}..${Math.round(r.right)}]`);
    }
    // Matn qutidan chiqishi (uzun so'zlar)
    const hasText = [...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim().length > 0);
    if (hasText && el.scrollWidth > el.clientWidth + 1 && st.overflowX === 'visible' && st.display !== 'inline' && el.clientWidth > 0) {
      res.textOverflow.push(`${sel(el)} (${el.scrollWidth}>${el.clientWidth})`);
    }
    // Bosish maydoni
    const tag = el.tagName.toLowerCase();
    const interactive =
      tag === 'button' || tag === 'select' || tag === 'summary' || tag === 'textarea' ||
      (tag === 'a' && el.hasAttribute('href')) ||
      (tag === 'input' && !['hidden', 'checkbox', 'radio'].includes(el.type));
    if (interactive && !inScroller(el)) {
      // Matn ichidagi oddiy havola (WCAG 2.5.8 istisnosi): inline va yonida matn bor
      const inlineText =
        tag === 'a' && st.display === 'inline' &&
        [...el.parentElement.childNodes].some((n) => n !== el && n.nodeType === 3 && n.textContent.trim().length > 1);
      if (!inlineText && (r.height < 43.5 || r.width < 43.5)) {
        res.smallTargets.push(`${sel(el)} ${Math.round(r.width)}×${Math.round(r.height)}`);
      }
    }
    if (interactive && inScroller(el) && tag !== 'a' && (r.height < 43.5)) {
      res.smallTargets.push(`${sel(el)} ${Math.round(r.width)}×${Math.round(r.height)} (scroll)`);
    }
    if ((tag === 'input' && !['hidden', 'checkbox', 'radio', 'submit', 'button', 'file'].includes(el.type)) || tag === 'select' || tag === 'textarea') {
      const fs = parseFloat(st.fontSize);
      if (fs < 16) res.smallFonts.push(`${sel(el)} ${fs}px`);
    }
    if (tag === 'dialog' && el.open) {
      if (r.bottom > innerHeight + 1 || r.right > vw + 1 || r.top < -1) res.dialogs.push(`${sel(el)} ${Math.round(r.width)}×${Math.round(r.height)}`);
    }
  }
  for (const k of ['offscreen', 'textOverflow', 'smallTargets', 'smallFonts', 'dialogs']) res[k] = [...new Set(res[k])];
  return res;
}

// Tab bilan barcha matn maydonlari bo'ylab yuradi: fokusdagi maydonning ≥ 40% i ko'rinmasa (yopishqoq panel, pastki menyu,
// xabar ostida yoki ekrandan tashqarida) — muammo. WCAG 2.2 SC 2.4.11 (Focus Not Obscured).
const FOCUS_LANGS = new Set(['uz', 'ru']);
async function focusAudit(page, mode) {
  if (mode === 'quote') {
    // Narx tanlash: har guruhdan birinchi variant — yetkazish maydonlari ko'rinadi
    await page.evaluate(() => {
      const seen = {};
      document.querySelectorAll('input[type=radio]').forEach((r) => { if (!seen[r.name]) { seen[r.name] = 1; r.click(); } });
    });
  }
  const hidden = [];
  const seen = new Set();
  for (let i = 0; i < 80; i++) {
    await page.keyboard.press('Tab');
    await page.waitForTimeout(120); // pwa.js maydonni panel ostidan chiqaradi (focusin + 60ms)
    const r = await page.evaluate(() => {
      const el = document.activeElement;
      if (!el || el === document.body) return null;
      if (!/^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName) || /^(radio|checkbox|file|hidden)$/.test(el.type)) return { skip: 1 };
      const r = el.getBoundingClientRect();
      const x = r.left + Math.min(r.width / 2, 40);
      let bad = 0;
      let total = 0;
      for (let y = r.top + 2; y < r.bottom - 1; y += 4) {
        total++;
        if (y < 0 || y >= innerHeight) { bad++; continue; }
        const t = document.elementFromPoint(x, y);
        const label = t && t.closest('label');
        if (t !== el && !el.contains(t) && !(label && label.contains(el))) bad++;
      }
      const t = document.elementFromPoint(x, Math.min(innerHeight - 1, Math.max(0, r.bottom - 3)));
      const by = t && t.closest('.totals-bar, .bottomnav, .sticky-actions, .pwa-toast, .pwa-banner, .topbar, .site-header');
      return { name: el.name || el.id || el.tagName, pct: total ? Math.round((100 * bad) / total) : 0, by: by ? by.className.split(' ')[0] : '' };
    });
    if (!r) break;
    if (r.skip) continue;
    if (seen.has(r.name) && i > 5) {
      // Aylanib boshiga qaytdik
      if ([...seen][0] === r.name) break;
    }
    seen.add(r.name);
    if (r.pct >= 40) hidden.push(`${r.name} ${r.pct}%${r.by ? ' (' + r.by + ')' : ''}`);
  }
  return [...new Set(hidden)];
}

const browser = await chromium.launch();
const results = [];
let partUrl = null;

for (const [group, pages] of groups) {
  for (const devName of deviceNames) {
    const d = DEVICES[devName];
    for (const lang of LANGS) {
      if (SPOT_LANGS.has(lang) && !SPOT_DEVICES.has(devName)) continue;
      // serviceWorkers: 'block' — SW so'rovlari page.route() ni chetlab o'tadi (404 sahifa almashtirilmay qoladi)
      const ctxOpts = { ...d, locale: lang === 'ru' ? 'ru-RU' : 'uz-UZ', serviceWorkers: 'block' };
      const ctx = await browser.newContext(ctxOpts);
      if (args.theme) await ctx.addInitScript((t) => { try { localStorage.setItem('zap.theme', t); } catch (e) { /* */ } }, args.theme);
      const host = new URL(BASE).hostname;
      const cookies = [{ name: 'django_language', value: lang, domain: host, path: '/' }];
      await ctx.addCookies(cookies);
      for (const [name, path, opt = {}] of pages) {
        const page = await ctx.newPage();
        const errors = [];
        page.on('pageerror', (e) => errors.push(String(e.message).slice(0, 120)));
        page.on('console', (m) => {
          if (m.type() === 'error' && !/favicon|404 \(Not Found\)/.test(m.text())) errors.push(m.text().slice(0, 120));
        });
        await ctx.clearCookies();
        await ctx.addCookies(cookies);
        const sess = group === 'manager' ? (opt.anon ? null : FX.manager_session) : opt.customer ? FX.customer_session : null;
        if (sess) await ctx.addCookies([{ name: 'sessionid', value: sess, domain: host, path: '/' }]);
        let url = path;
        if (opt.firstPart) {
          if (!partUrl) {
            await page.goto(BASE + '/katalog/');
            partUrl = await page.evaluate(() => {
              const a = document.querySelector('.part-card-name, .part-card a[href*="/qism/"]');
              return a ? new URL(a.href).pathname : null;
            });
          }
          url = partUrl;
          if (!url) { await page.close(); continue; }
        }
        const full = BASE + langPath(lang, url);
        try {
          const resp = await page.goto(full, { waitUntil: 'load' });
          // DEBUG=1 da Django texnik 404 sahifasi chiqadi — o'rniga bizning 404.html (audit_fixtures.py render qilgan)
          if (name === '404' && FX.page404 && (await page.title()).includes('Page not found at')) {
            await page.route(full, (route) => route.fulfill({ status: 404, contentType: 'text/html; charset=utf-8', body: FX.page404[lang] }));
            await page.goto(full, { waitUntil: 'load' });
          }
          if (opt.step) {
            await page.evaluate((n) => {
              document.querySelectorAll('section[data-step]').forEach((s) => { s.hidden = Number(s.dataset.step) !== n; });
              const prev = document.querySelector('[data-prev]');
              const next = document.querySelector('[data-next]');
              if (prev) prev.hidden = n === 1;
              if (next) next.hidden = n === 4;
            }, opt.step);
          }
          if (opt.openFolds) {
            await page.evaluate(() => document.querySelectorAll('details').forEach((d) => { d.open = true; }));
          }
          await page.waitForTimeout(150);
          const r = await page.evaluate(inPageAudit);
          r.focusHidden = opt.focus && FOCUS_LANGS.has(lang) ? await focusAudit(page, opt.focus) : [];
          r.status = resp ? resp.status() : 0;
          r.errors = errors;
          r.device = devName;
          r.lang = lang;
          r.page = name;
          r.url = full;
          r.pass = r.overflowX <= 0 && !r.offscreen.length && !r.textOverflow.length && !r.smallTargets.length && !r.smallFonts.length && !r.dialogs.length && !r.focusHidden.length && !errors.length;
          results.push(r);
          if (SHOTS && SHOT_DEVICES.has(devName) && (lang === 'uz' || lang === 'ru' || devName === 'se')) {
            await page.screenshot({ path: join(SHOTS, `${group}-${name}-${devName}-${lang}.png`), fullPage: true });
          }
        } catch (e) {
          results.push({ device: devName, lang, page: name, url: full, pass: false, errors: [String(e.message).slice(0, 200)] });
        }
        await page.close();
      }
      await ctx.close();
    }
  }
}
await browser.close();

// Hisobot
const fails = results.filter((r) => !r.pass);
const byPage = {};
for (const r of results) {
  byPage[r.page] ??= {};
  byPage[r.page][r.device] ??= true;
  if (!r.pass) byPage[r.page][r.device] = false;
}
const devs = deviceNames;
console.log(['page'.padEnd(16), ...devs.map((d) => d.slice(0, 6).padEnd(6))].join(' '));
for (const [p, row] of Object.entries(byPage)) {
  console.log([p.padEnd(16), ...devs.map((d) => (row[d] === undefined ? '  -   ' : row[d] ? ' ok   ' : ' FAIL '))].join(' '));
}
console.log(`\n${results.length} tekshiruv, ${fails.length} muammo`);
for (const f of fails.slice(0, Number(args.limit || 60))) {
  const parts = [];
  if (f.overflowX > 0) parts.push(`overflowX=${f.overflowX}`);
  for (const k of ['offscreen', 'textOverflow', 'smallTargets', 'smallFonts', 'dialogs', 'focusHidden', 'errors']) {
    if (f[k] && f[k].length) parts.push(`${k}: ${f[k].slice(0, 4).join(' | ')}${f[k].length > 4 ? ` (+${f[k].length - 4})` : ''}`);
  }
  console.log(`- ${f.page} @ ${f.device} [${f.lang}]: ${parts.join('; ')}`);
}
if (args.json) writeFileSync(args.json, JSON.stringify(results, null, 1));
process.exitCode = fails.length ? 1 : 0;
