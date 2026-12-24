#!/usr/bin/env node
// Dizayn tizimi statik fayllari (design/design-system.md §2.1, §2.4):
//   1) Inter shrifti — o'zgaruvchan (variable, 400–700) WOFF2: latin, latin-ext, cyrillic, cyrillic-ext →
//      backend/static/fonts/inter/*.woff2 + inter.css (@font-face, font-display: swap, unicode-range).
//      Har bir yozuv uchun bitta fayl barcha qalinliklarni beradi — 4 ta alohida fayl o'rniga (2 barobar kam trafik)
//   2) Lucide ikonkalari → backend/static/img/icons.svg (<symbol id="nom">, faqat ICONS ro'yxatidagilar)
//
// Ishlatish:  cd tools/design-assets && npm ci && npm run build
// Yangi ikonka kerak bo'lsa — ICONS ro'yxatiga qo'shing va qayta ishga tushiring (emoji ishlatilmaydi).
import { copyFileSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const repo = join(here, '..', '..');
const modules = join(here, 'node_modules');
const staticDir = join(repo, 'backend', 'static');

// --- 1) Inter ---
const SUBSETS = ['latin', 'latin-ext', 'cyrillic', 'cyrillic-ext'];
const fontSrc = join(modules, '@fontsource-variable', 'inter');
const fontOut = join(staticDir, 'fonts', 'inter');
mkdirSync(fontOut, { recursive: true });

function unicodeRange(subset) {
  const css = readFileSync(join(fontSrc, 'index.css'), 'utf8');
  const block = css.split(`/* inter-${subset}-wght-normal */`)[1];
  const m = block && /unicode-range:\s*([^;]+);/.exec(block);
  if (!m) throw new Error(`unicode-range topilmadi: ${subset}`);
  return m[1].trim();
}

const version = JSON.parse(readFileSync(join(fontSrc, 'package.json'), 'utf8')).version;
let css = `/* Inter ${version} (@fontsource-variable/inter) — SIL Open Font License 1.1 (LICENSE.txt).
   Avtomatik yaratilgan: tools/design-assets/build.mjs — qo'lda tahrirlamang. */\n`;
for (const old of readdirSync(fontOut)) if (old.endsWith('.woff2')) rmSync(join(fontOut, old));
for (const subset of SUBSETS) {
  const file = `inter-${subset}-wght-normal.woff2`;
  copyFileSync(join(fontSrc, 'files', file), join(fontOut, file));
  css += `@font-face{font-family:"Inter";font-style:normal;font-weight:400 700;font-display:swap;` +
    `src:url("${file}") format("woff2");unicode-range:${unicodeRange(subset)}}\n`;
}
writeFileSync(join(fontOut, 'inter.css'), css);
copyFileSync(join(fontSrc, 'LICENSE'), join(fontOut, 'LICENSE.txt'));
console.log(`fonts/inter: ${SUBSETS.length} WOFF2 + inter.css`);

// --- 2) Lucide sprayt ---
// §2.4 dagi ro'yxat + loyihada kerak bo'lganlar (QR to'lov, nusxa, chek, yuklash, AI = cpu, va h.k.)
const ICONS = [
  // design-system.md §2.4
  'arrow-left', 'arrow-right', 'chevron-right', 'chevron-down', 'plus', 'check', 'x', 'search', 'car', 'truck',
  'package', 'map-pin', 'layout-grid', 'layout-dashboard', 'house', 'user', 'users', 'camera', 'calendar', 'clock',
  'shield', 'rotate-ccw', 'send', 'bell', 'clipboard-list', 'menu', 'arrow-left-right', 'trash-2', 'phone', 'pencil',
  'wifi-off', 'settings', 'log-out', 'plane', 'sun', 'moon',
  // qo'shimcha
  'chevron-left', 'chevron-up', 'minus', 'qr-code', 'copy', 'receipt', 'wallet', 'credit-card', 'banknote', 'upload',
  'download', 'image', 'file-text', 'cpu', 'globe', 'info', 'circle-alert', 'triangle-alert', 'circle-check',
  'circle-x', 'circle-help', 'message-circle', 'external-link', 'inbox', 'refresh-cw', 'key-round', 'lock', 'ban',
  'percent', 'store', 'smartphone', 'history', 'list', 'sliders-horizontal', 'eye', 'wrench', 'hash', 'monitor',
  'user-plus', 'undo-2', 'loader-circle',
  // olib kelish usuli ikonkalari (manager/partials/ship_icon.html: havo, avto, temir yo'l, dengiz)
  'train-front', 'ship',
  // katalog kategoriyalari (apps/catalog/models.CategoryIcon)
  'circle-dot', 'cog', 'zap', 'fuel', 'filter', 'droplet', 'thermometer', 'wind', 'move-vertical', 'life-buoy', 'disc',
  'battery', 'lightbulb', 'armchair', 'fan', 'cloud-rain', 'gauge', 'layers',
];
const iconDir = join(modules, 'lucide-static', 'icons');
const lucideVersion = JSON.parse(readFileSync(join(modules, 'lucide-static', 'package.json'), 'utf8')).version;
let sprite = `<svg xmlns="http://www.w3.org/2000/svg">\n<!-- Lucide ${lucideVersion} (lucide-static), ISC License — https://lucide.dev. ` +
  `Avtomatik yaratilgan: tools/design-assets/build.mjs -->\n`;
for (const name of ICONS) {
  const svg = readFileSync(join(iconDir, `${name}.svg`), 'utf8');
  const body = svg
    .replace(/<!--[\s\S]*?-->/g, '')
    .replace(/^[\s\S]*?<svg[^>]*>/, '')
    .replace(/<\/svg>\s*$/, '')
    .replace(/\s*\n\s*/g, '')
    .replace(/\s+\/>/g, '/>');
  sprite += `<symbol id="${name}" viewBox="0 0 24 24">${body}</symbol>\n`;
}
sprite += '</svg>\n';
mkdirSync(join(staticDir, 'img'), { recursive: true });
writeFileSync(join(staticDir, 'img', 'icons.svg'), sprite);
console.log(`img/icons.svg: ${ICONS.length} ta ikonka`);
