#!/usr/bin/env node
// backend/static/js/contrast.js uchun test: WCAG formulasi, rangni to'g'rilash va Telegram mavzusini tokenlarga
// moslash (Telegram standart palitralari va "yomon" palitralar bilan) — natija doim AA ga javob berishi kerak.
// Ishga tushirish: node scripts/contrast_test.mjs   (xato bo'lsa chiqish kodi 1)
import { createRequire } from "node:module";
import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const require = createRequire(import.meta.url);
const C = require(resolve(here, "../backend/static/js/contrast.js"));

let failed = 0;
let passed = 0;
function check(name, ok, detail = "") {
  if (ok) passed++;
  else { failed++; console.error(`FAIL ${name}${detail ? " — " + detail : ""}`); }
}
const near = (a, b, eps = 0.02) => Math.abs(a - b) <= eps;

// --- 1. Formula -----------------------------------------------------------------------------
check("oq/qora 21:1", near(C.ratio("#ffffff", "#000000"), 21));
check("bir xil rang 1:1", near(C.ratio("#2563EB", "#2563eb"), 1));
check("#999 oqda 2.85", near(C.ratio("#999999", "#ffffff"), 2.85));
check("oq #2481cc da 4.13", near(C.ratio("#ffffff", "#2481cc"), 4.13, 0.03));
check("#708499 #232e3c da 3.57", near(C.ratio("#708499", "#232e3c"), 3.57, 0.03));
check("qisqa hex", near(C.ratio("#fff", "#000"), 21));
check("rgba fon ustida", near(C.ratio("rgba(0, 0, 0, 0.5)", "#ffffff"), C.ratio("#808080", "#ffffff"), 0.05));
check("noto'g'ri rang → 0", C.ratio("salom", "#fff") === 0);
check("parse rgb()", JSON.stringify(C.parse("rgb(1, 2, 3)")) === JSON.stringify({ r: 1, g: 2, b: 3, a: 1 }));
check("toHex", C.toHex({ r: 255, g: 0, b: 16 }) === "#ff0010");
// Spetsifikatsiyadagi juftliklar (design-system.md §1.1)
check("to'q sariq tugma 6.48", near(C.ratio("#0B1426", "#FF6B35"), 6.48, 0.03));
check("yorug' narx 5.18", near(C.ratio("#C2410C", "#FFFFFF"), 5.18, 0.03));

// --- 2. Tanlash va to'g'rilash -----------------------------------------------------------
check("passes", C.passes("#55627A", ["#ffffff", "#f1f1f1"], 4.5));
check("passes emas", !C.passes("#999999", ["#ffffff"], 4.5));
const fixed = C.adjust("#999999", ["#ffffff", "#f1f1f1"], 4.5);
check("adjust kulrangni to'qlashtiradi", !!fixed && C.minRatio(fixed, ["#ffffff", "#f1f1f1"]) >= 4.5, fixed);
const lighter = C.adjust("#708499", ["#17212b", "#232e3c"], 4.5);
check("adjust qorong'ida ochlashtiradi", !!lighter && C.minRatio(lighter, ["#17212b", "#232e3c"]) >= 4.5, lighter);
check("pick: birinchi o'tgan nomzod", C.pick(["#999999", "#55627A"], ["#ffffff"], 4.5) === "#55627A");
check("pick: hech biri o'tmasa — to'g'rilangan", C.minRatio(C.pick(["#aaaaaa", "#bbbbbb"], ["#ffffff"], 4.5), ["#ffffff"]) >= 4.5);
check("pick: bo'sh → null", C.pick([], ["#fff"], 4.5) === null);

// --- 3. Telegram mavzusi → tokenlar ---------------------------------------------------------
// tokens.css dan [data-theme] bloklaridagi qiymatlar
const css = readFileSync(resolve(here, "../backend/static/css/tokens.css"), "utf8");
function themeTokens(selector) {
  const start = css.indexOf(selector);
  const block = css.slice(start, css.indexOf("}", start));
  const map = {};
  for (const m of block.matchAll(/(--[\w-]+)\s*:\s*([^;]+);/g)) map[m[1]] = m[2].trim();
  return map;
}
const TOKENS = { dark: themeTokens('[data-theme="dark"] {'), light: themeTokens('[data-theme="light"] {') };

// Telegram standart palitralari (Android/Desktop/iOS) va ataylab yomon palitralar
const PALETTES = {
  "light (standart)": ["light", {
    bg_color: "#ffffff", text_color: "#000000", hint_color: "#999999", link_color: "#2481cc",
    button_color: "#2481cc", button_text_color: "#ffffff", secondary_bg_color: "#f1f1f1",
    section_bg_color: "#ffffff", subtitle_text_color: "#999999", destructive_text_color: "#cc2929",
    section_separator_color: "#e7e7e7",
  }],
  "light (iOS)": ["light", {
    bg_color: "#ffffff", text_color: "#000000", hint_color: "#8e8e93", link_color: "#007aff",
    button_color: "#007aff", button_text_color: "#ffffff", secondary_bg_color: "#efeff4",
    section_bg_color: "#ffffff", subtitle_text_color: "#8e8e93", destructive_text_color: "#ff3b30",
  }],
  "dark (standart)": ["dark", {
    bg_color: "#17212b", text_color: "#f5f5f5", hint_color: "#708499", link_color: "#6ab3f3",
    button_color: "#5288c1", button_text_color: "#ffffff", secondary_bg_color: "#232e3c",
    section_bg_color: "#17212b", subtitle_text_color: "#708499", destructive_text_color: "#ec3942",
    section_separator_color: "#111921",
  }],
  "dark (iOS)": ["dark", {
    bg_color: "#000000", text_color: "#ffffff", hint_color: "#98989e", link_color: "#3e88f7",
    button_color: "#3e88f7", button_text_color: "#ffffff", secondary_bg_color: "#1c1c1d",
    section_bg_color: "#2c2c2e", subtitle_text_color: "#98989e", destructive_text_color: "#eb5545",
  }],
  "yomon: matn foni bilan bir xil": ["dark", {
    bg_color: "#333333", text_color: "#3a3a3a", hint_color: "#3b3b3b", link_color: "#353535",
    button_color: "#343434", button_text_color: "#363636", secondary_bg_color: "#303030",
  }],
  "yomon: yorug' sxema, to'q fon": ["light", {
    bg_color: "#101010", text_color: "#111111", secondary_bg_color: "#151515",
  }],
  "bo'sh themeParams": ["dark", {}],
  "noto'g'ri qiymatlar": ["light", { bg_color: "red", text_color: "url(x)", button_color: "#12" }],
};

const TEXT_ROLES = ["--color-text", "--color-text-muted", "--color-link", "--color-accent-text", "--color-price",
  "--color-success-text", "--color-warning-text", "--color-danger-text", "--color-info-text", "--color-neutral-text"];
const SURFACES = ["--color-bg", "--color-input-bg", "--color-surface", "--color-surface-2", "--color-surface-3"];

for (const [name, [scheme, tp]] of Object.entries(PALETTES)) {
  const tokens = TOKENS[scheme];
  const out = C.telegramTheme(tp, (k) => tokens[k] || "");
  const value = (k) => out[k] || tokens[k];
  const bg = value("--color-bg");
  const glass = out["--color-glass"] || C.toHex(C.over(C.parse(tokens["--color-glass"]), C.parse(bg)));
  const surfaces = SURFACES.map(value).concat([glass]);
  for (const role of TEXT_ROLES) {
    const r = C.minRatio(value(role), surfaces);
    check(`${name}: ${role} ≥ 4.5`, r >= 4.5, `${value(role)} → ${r.toFixed(2)}`);
  }
  const accent = value("--color-accent");
  const onAccent = value("--color-accent-contrast");
  check(`${name}: tanlangan chip matni ≥ 4.5`, C.ratio(onAccent, accent) >= 4.5, `${onAccent} / ${accent} → ${C.ratio(onAccent, accent).toFixed(2)}`);
  check(`${name}: ko'k UI sirtlarda ≥ 3`, C.minRatio(accent, surfaces) >= 3, `${accent} → ${C.minRatio(accent, surfaces).toFixed(2)}`);
  // Brend ranglari hech qachon o'zgarmaydi
  for (const k of ["--color-primary", "--color-primary-contrast", "--color-header-bg"]) {
    check(`${name}: ${k} o'zgarmaydi`, !(k in out));
  }
  for (const k of Object.keys(out)) check(`${name}: ${k} — ruxsat etilgan kalit`, C.THEME_KEYS.includes(k));
}

// Standart palitralarda Telegram sirtlari haqiqatan ishlatiladi (moslash o'chib qolmagan)
const std = C.telegramTheme(PALETTES["light (standart)"][1], (k) => TOKENS.light[k] || "");
check("standart yorug': fon Telegram'niki", std["--color-bg"] === "#f1f1f1");
check("standart yorug': #999 kulrang matn ishlatilmaydi", std["--color-text-muted"] !== "#999999");
check("standart yorug': #2481cc havola ishlatilmaydi", std["--color-link"] !== "#2481cc");
check("standart yorug': #2481cc chip ishlatilmaydi", std["--color-accent"] !== "#2481cc");
const stdDark = C.telegramTheme(PALETTES["dark (standart)"][1], (k) => TOKENS.dark[k] || "");
check("standart qorong'i: Telegram matni ishlatiladi", stdDark["--color-text"] === "#f5f5f5");
check("standart qorong'i: havola #6ab3f3 o'tadi", stdDark["--color-link"] === "#6ab3f3");

console.log(`contrast.js: ${passed} ta tekshiruv o'tdi, ${failed} ta xato`);
process.exit(failed ? 1 : 0);
