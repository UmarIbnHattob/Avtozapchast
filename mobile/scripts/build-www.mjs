// customer/www va manager/www papkalarini shared/www shablonidan yaratadi.
// Staging: CAP_SERVER_URL=https://staging.autozapchast.uz node scripts/build-www.mjs
import { mkdirSync, readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const origin = (process.env.CAP_SERVER_URL || 'https://autozapchast.uz').replace(/\/+$/, '');
const flavors = {
  customer: { url: `${origin}/`, color: '#111827' },
  manager: { url: `${origin}/manager/`, color: '#0f2a4a' },
};
const src = join(root, 'shared', 'www');
for (const [name, f] of Object.entries(flavors)) {
  const out = join(root, name, 'www');
  mkdirSync(out, { recursive: true });
  for (const file of readdirSync(src)) {
    const html = readFileSync(join(src, file), 'utf8').replaceAll('__START_URL__', f.url).replaceAll('__COLOR__', f.color);
    writeFileSync(join(out, file), html);
  }
  console.log(`${name}/www → ${f.url}`);
}
