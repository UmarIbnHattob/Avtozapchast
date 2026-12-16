/* autozapchast.uz — service worker (scope "/"). Django shablonidan yaratiladi: apps/mobile/views.py.
 *
 * Qoidalar:
 *  - HTML sahifalar HECH QACHON keshlanmaydi (shaxsiy kabinet, menejer paneli, /sorov/<token>,
 *    /buyurtma/<token> — barchasi shaxsiy). Navigatsiya: avval tarmoq, tarmoq bo'lmasa — offline sahifa.
 *  - Faqat GET. POST va boshqa usullar, HTMX so'rovlari, boshqa domenlar, /media/ — SW aralashmaydi.
 *  - Statik fayllar (/static/): stale-while-revalidate (nomlar xeshlangan — eskisi xalaqit bermaydi).
 *  - Kesh nomlari versiyali; yangi SW faollashganda eskilari o'chiriladi.
 */
"use strict";

const VERSION = "{{ version }}";
const STATIC_CACHE = "az-static-" + VERSION;
const OFFLINE_CACHE = "az-offline-" + VERSION;
const PRECACHE = {{ precache_json|safe }};
const OFFLINE_URLS = {{ offline_json|safe }};
const DEFAULT_LANG = {{ default_lang|safe }};
const LANG_PREFIXES = {{ lang_prefixes_json|safe }};
const STATIC_URL = {{ static_url|safe }};

self.addEventListener("install", (event) => {
  event.waitUntil(
    Promise.all([
      caches.open(STATIC_CACHE).then((c) => c.addAll(PRECACHE.map((u) => new Request(u, { cache: "reload" })))),
      caches.open(OFFLINE_CACHE).then((c) =>
        c.addAll(Object.values(OFFLINE_URLS).map((u) => new Request(u, { cache: "reload", credentials: "omit" })))
      ),
    ])
  );
  // Birinchi o'rnatishda kutish shart emas; yangilanishda sahifa foydalanuvchidan so'raydi (SKIP_WAITING).
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(
          keys
            .filter((k) => k.startsWith("az-") && k !== STATIC_CACHE && k !== OFFLINE_CACHE)
            .map((k) => caches.delete(k))
        )
      )
      .then(() => self.clients.claim())
  );
});

self.addEventListener("message", (event) => {
  if (event.data && event.data.type === "SKIP_WAITING") self.skipWaiting();
});

function offlineUrlFor(pathname) {
  const first = pathname.split("/")[1] || "";
  const lang = LANG_PREFIXES.indexOf(first) !== -1 ? first : DEFAULT_LANG;
  return OFFLINE_URLS[lang] || OFFLINE_URLS[DEFAULT_LANG];
}

async function networkFirstNavigation(request) {
  try {
    // Javob keshga YOZILMAYDI — faqat tarmoqdan
    return await fetch(request);
  } catch (err) {
    const cached = await caches.match(offlineUrlFor(new URL(request.url).pathname), { cacheName: OFFLINE_CACHE });
    return cached || Response.error();
  }
}

async function staleWhileRevalidate(event) {
  const cache = await caches.open(STATIC_CACHE);
  const cached = await cache.match(event.request);
  const network = fetch(event.request)
    .then((resp) => {
      if (resp && resp.status === 200 && resp.type === "basic") cache.put(event.request, resp.clone());
      return resp;
    })
    .catch(() => cached);
  if (cached) {
    event.waitUntil(network.then(() => undefined));
    return cached;
  }
  return network;
}

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  if (request.headers.get("HX-Request")) return;
  if (request.mode === "navigate") {
    event.respondWith(networkFirstNavigation(request));
    return;
  }
  if (url.pathname.startsWith(STATIC_URL) && !url.search) {
    event.respondWith(staleWhileRevalidate(event));
  }
  // Qolgan hamma narsa (media, JSON, sw.js, manifest) — brauzerning odatiy yo'li
});
