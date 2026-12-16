/* autozapchast.uz — Telegram Mini App ichida sayt.
   Faqat Telegram ichida ishlaydi (Telegram.WebApp.initData bo'sh bo'lmasa); oddiy brauzerda hech narsa qilmaydi.
   - mavzu: colorScheme → <html data-theme>, themeParams → dizayn tokenlari; brend to'q sariq CTA va sarlavha o'zgarmaydi;
   - viewportStableHeight va xavfsiz hududlar (safeAreaInset + contentSafeAreaInset) → CSS o'zgaruvchilari;
   - Telegram "Orqaga" tugmasi (tarix bo'lsa), t.me havolalari — openTelegramLink, tashqi havolalar — openLink;
   - asosiy tugmalarda yengil tebranish (haptic), forma to'ldirilayotganda yopishdan oldin tasdiqlash;
   - /tg/ sahifasida: initData → /tg/auth/, kerak bo'lsa "Raqamni ulashish" (requestContact) va /tg/status/ so'rovi.
   initDataUnsafe ishlatilmaydi: foydalanuvchini faqat server initData imzosini tekshirib aniqlaydi. */
(function () {
  "use strict";

  var SCRIPT_URL = "https://telegram.org/js/telegram-web-app.js";
  var STACK_KEY = "zap.tg.stack";
  var POLL_INTERVAL = 1500;
  var POLL_TIMEOUT = 120000;
  var COLOR_RE = /^#[0-9a-f]{3,8}$/i;
  var root = document.documentElement;

  function sessionGet(key) {
    try { return window.sessionStorage.getItem(key); } catch (e) { return null; }
  }
  function sessionSet(key, value) {
    try { window.sessionStorage.setItem(key, value); } catch (e) { /* maxfiy rejim — e'tiborsiz */ }
  }
  function getWebApp() {
    var tg = window.Telegram;
    return tg && tg.WebApp && tg.WebApp.initData ? tg.WebApp : null;
  }
  function atLeast(wa, version) {
    try { return !!(wa.isVersionAtLeast && wa.isVersionAtLeast(version)); } catch (e) { return false; }
  }
  function safe(fn) {
    try { fn(); } catch (e) { /* eski Telegram mijozi — e'tiborsiz */ }
  }
  function launchedFromTelegram() {
    // Birinchi sahifada initData manzil "hash" ida keladi; keyingi sahifalarda Telegram skripti uni sessionStorage'da saqlaydi
    return /(?:^#|&)tgWebAppData=/.test(window.location.hash || "") || !!sessionGet("__telegram__initParams");
  }
  function loadScript(done) {
    var s = document.createElement("script");
    s.src = SCRIPT_URL;
    s.onload = done;
    s.onerror = done;
    document.head.appendChild(s);
  }

  // --- Mavzu va o'lchamlar ---
  function applyTheme(wa) {
    var tp = wa.themeParams || {};
    var scheme = wa.colorScheme === "light" ? "light" : "dark";
    root.setAttribute("data-tg-scheme", scheme);
    // Dizayn tizimi mavzusi Telegram'nikiga teng (sayt tugmasi Mini App'da yashirin); ui.js boshqaruvlarni yangilaydi
    if (window.zapApplyTheme) window.zapApplyTheme(scheme); else root.setAttribute("data-theme", scheme);
    // Telegram ranglari → dizayn tokenlari (fon, sirtlar, matn, chiziqlar, havolalar, ikkilamchi ko'k tugmalar).
    // Brend to'q sariq asosiy tugma (--color-primary), narx rangi va sarlavha rangi o'zgarmaydi.
    var map = [
      ["--color-bg", tp.secondary_bg_color || tp.bg_color],
      ["--color-input-bg", tp.bg_color],
      ["--color-surface", tp.section_bg_color || tp.bg_color],
      ["--color-glass", tp.section_bg_color || tp.bg_color],
      ["--color-surface-2", tp.secondary_bg_color],
      ["--color-text", tp.text_color],
      ["--color-text-muted", tp.subtitle_text_color || tp.hint_color],
      ["--color-border", tp.section_separator_color],
      ["--color-link", tp.link_color],
      // Ko'k (tanlangan holat, chiplar) — Telegram tugma rangi va uning matni (kontrast juftlik)
      ["--color-accent", tp.button_color],
      ["--color-accent-contrast", tp.button_text_color],
      ["--color-danger-text", tp.destructive_text_color]
    ];
    map.forEach(function (pair) {
      if (pair[1] && COLOR_RE.test(pair[1])) root.style.setProperty(pair[0], pair[1]);
      else root.style.removeProperty(pair[0]);
    });
    // Telegram sarlavhasi va foni sayt bilan bir xil rangda (sarlavha — brend rangi)
    var cs = window.getComputedStyle(root);
    var header = cs.getPropertyValue("--color-header-bg").trim();
    var bg = cs.getPropertyValue("--color-bg").trim();
    if (atLeast(wa, "6.9") && COLOR_RE.test(header)) safe(function () { wa.setHeaderColor(header); });
    if (atLeast(wa, "6.1") && COLOR_RE.test(bg)) safe(function () { wa.setBackgroundColor(bg); });
    if (atLeast(wa, "7.10") && wa.setBottomBarColor) {
      var bar = cs.getPropertyValue("--color-surface").trim();
      if (COLOR_RE.test(bar)) safe(function () { wa.setBottomBarColor(bar); });
    }
  }
  function applyViewport(wa) {
    var height = wa.viewportStableHeight || wa.viewportHeight;
    if (height) root.style.setProperty("--tgapp-stable-h", Math.round(height) + "px");
    var device = wa.safeAreaInset || {};
    var content = wa.contentSafeAreaInset || {};
    ["top", "right", "bottom", "left"].forEach(function (side) {
      var value = (Number(device[side]) || 0) + (Number(content[side]) || 0);
      root.style.setProperty("--tgapp-inset-" + side, value + "px");
    });
  }

  // --- "Orqaga" tugmasi: Mini App ichida ochilgan sahifalar ro'yxati (sessionStorage) ---
  function navigationType() {
    try {
      var nav = window.performance.getEntriesByType("navigation")[0];
      if (nav && nav.type) return nav.type;
    } catch (e) { /* eski brauzer */ }
    return "navigate";
  }
  function loadStack() {
    try {
      var stack = JSON.parse(sessionGet(STACK_KEY) || "[]");
      return Array.isArray(stack) ? stack : [];
    } catch (e) { return []; }
  }
  function updateBackButton(wa, type) {
    var bb = wa.BackButton;
    if (!bb || !atLeast(wa, "6.1")) return;
    var here = window.location.pathname + window.location.search;
    var stack = loadStack();
    if (document.querySelector("[data-tg-entry]")) {
      stack = []; // kirish sahifasi o'zini keyingi sahifa bilan almashtiradi — tarix shu yerdan boshlanadi
    } else if (type === "back_forward") {
      var index = stack.lastIndexOf(here);
      if (index >= 0) stack = stack.slice(0, index + 1);
      else stack.push(here);
    } else if (stack[stack.length - 1] !== here) {
      stack.push(here);
    }
    if (stack.length > 50) stack = stack.slice(-50);
    sessionSet(STACK_KEY, JSON.stringify(stack));
    safe(function () { if (stack.length > 1) bb.show(); else bb.hide(); });
    return stack;
  }
  function setupBackButton(wa) {
    var bb = wa.BackButton;
    if (!bb || !atLeast(wa, "6.1")) return;
    var stack = updateBackButton(wa, navigationType());
    bb.onClick(function () {
      var here = window.location.pathname + window.location.search;
      var previous = stack && stack.length > 1 ? stack[stack.length - 2] : null;
      haptic(wa, "impact");
      window.history.back();
      // Tarix bo'sh bo'lsa (masalan, sahifa qayta ochilgan) — oldingi sahifaga to'g'ridan-to'g'ri
      if (previous) {
        window.setTimeout(function () {
          if (window.location.pathname + window.location.search === here) window.location.href = previous;
        }, 400);
      }
    });
    // bfcache: orqaga qaytilganda skript qayta ishlamaydi — ro'yxat va tugma holatini yangilaymiz
    window.addEventListener("pageshow", function (e) {
      if (e.persisted) stack = updateBackButton(wa, "back_forward");
    });
  }

  // --- Havolalar: t.me — Telegram ichida, tashqi saytlar — brauzerda ---
  function setupLinks(wa) {
    document.addEventListener("click", function (e) {
      if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      var link = e.target.closest && e.target.closest("a[href]");
      if (!link || link.hasAttribute("download")) return;
      var url;
      try { url = new URL(link.getAttribute("href"), window.location.href); } catch (err) { return; }
      if (url.protocol !== "https:" && url.protocol !== "http:") return; // tel:, mailto:, tg:// — odatdagidek
      var host = url.hostname.toLowerCase();
      if (host === "t.me" || host === "telegram.me" || host === "www.telegram.me") {
        e.preventDefault();
        safe(function () { wa.openTelegramLink("https://t.me" + url.pathname + url.search); });
        return;
      }
      // Tashqi sayt yoki yangi oynada ochiladigan sahifa (masalan, maxfiylik siyosati) — Mini App holati saqlanadi
      if (url.origin !== window.location.origin || link.target === "_blank") {
        e.preventDefault();
        safe(function () { wa.openLink(url.href); });
      }
    });
  }

  // --- Tebranish (haptic) ---
  function haptic(wa, kind) {
    var h = wa.HapticFeedback;
    if (!h || !atLeast(wa, "6.1")) return;
    safe(function () {
      if (kind === "impact") h.impactOccurred("light");
      else if (kind === "select") h.selectionChanged();
      else h.notificationOccurred(kind);
    });
  }
  function setupHaptics(wa) {
    document.addEventListener("click", function (e) {
      if (e.target.closest && e.target.closest(".btn-accent, .btn-primary, .btn-telegram, .bottom-nav a, button[type=submit]")) haptic(wa, "impact");
    }, true);
    document.addEventListener("change", function (e) {
      var t = e.target;
      if (t && (t.type === "radio" || t.type === "checkbox")) haptic(wa, "select");
    });
    if (document.querySelector(".toast-region .toast-success")) haptic(wa, "success");
    else if (document.querySelector(".toast-region .toast-error, .errorlist")) haptic(wa, "error");
  }

  // --- Forma to'ldirilayotganda Mini App'ni tasodifan yopib yubormaslik ---
  function setupClosingConfirmation(wa) {
    if (!atLeast(wa, "6.2")) return;
    safe(function () { wa.disableClosingConfirmation(); });
    document.addEventListener("input", function (e) {
      var form = e.target && e.target.form;
      if (form && (form.getAttribute("method") || "").toLowerCase() === "post" && form.getAttribute("role") !== "search") {
        safe(function () { wa.enableClosingConfirmation(); });
      }
    });
    document.addEventListener("submit", function () {
      safe(function () { wa.disableClosingConfirmation(); });
    }, true);
  }

  // --- /tg/ kirish sahifasi ---
  function runEntry(wa, entry) {
    var states = Array.prototype.slice.call(entry.querySelectorAll("[data-tg-state]"));
    var consentBox = entry.querySelector("[data-tg-consent]");
    var shareBtn = entry.querySelector("[data-tg-share]");
    var messageBox = entry.querySelector("[data-tg-message]");
    var meta = document.querySelector('meta[name="csrf-token"]');
    var csrfToken = meta ? meta.getAttribute("content") : "";

    function text(name) { return entry.getAttribute("data-i18n-" + name) || ""; }
    function show(name) {
      states.forEach(function (s) { s.hidden = s.getAttribute("data-tg-state") !== name; });
    }
    function message(value) {
      if (!messageBox) return;
      messageBox.textContent = value || "";
      messageBox.hidden = !value;
    }
    function parse(response) {
      return response.json().catch(function () { return {}; });
    }
    function post(url, data) {
      return fetch(url, {
        method: "POST",
        credentials: "same-origin",
        headers: { "X-CSRFToken": csrfToken, "Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json" },
        body: new URLSearchParams(data).toString()
      }).then(parse);
    }
    function fail(value) {
      var box = entry.querySelector("[data-tg-error]");
      if (box) box.textContent = value || text("error");
      show("error");
      haptic(wa, "error");
    }
    function go(url) { window.location.replace(url); }

    function showLogin() {
      if (!atLeast(wa, "6.9") || typeof wa.requestContact !== "function") { show("unsupported"); return; }
      message("");
      show("login");
    }
    function authenticate() {
      show("loading");
      post(entry.getAttribute("data-auth-url"), {
        init_data: wa.initData,
        next: entry.getAttribute("data-next") || "",
        login: entry.getAttribute("data-login") || ""
      }).then(function (data) {
        if (data.redirect) { go(data.redirect); return; }
        if (data.status === "pending") { showLogin(); return; }
        fail(data.message);
      }, function () { fail(); });
    }
    function poll() {
      var started = Date.now();
      (function tick() {
        fetch(entry.getAttribute("data-status-url"), { credentials: "same-origin", headers: { "Accept": "application/json" } })
          .then(parse)
          .then(function (data) {
            if (data.status === "ok" && data.redirect) { haptic(wa, "success"); go(data.redirect); return; }
            if (data.status === "expired") { authenticate(); return; }
            if (Date.now() - started > POLL_TIMEOUT) { showLogin(); message(text("timeout")); return; }
            window.setTimeout(tick, POLL_INTERVAL);
          }, function () { window.setTimeout(tick, POLL_INTERVAL * 2); });
      })();
    }

    if (shareBtn) {
      shareBtn.addEventListener("click", function () {
        if (consentBox && !consentBox.checked) {
          message(text("consent"));
          haptic(wa, "error");
          consentBox.focus();
          return;
        }
        message("");
        // Rozilik serverda qayd etiladi; kontakt so'rovi shu bosishning o'zida ochiladi
        var consentSaved = post(entry.getAttribute("data-consent-url"), { consent: "1" });
        wa.requestContact(function (shared) {
          if (shared) {
            show("waiting");
            consentSaved.then(poll, poll);
          } else {
            showLogin();
            message(text("declined"));
          }
        });
      });
    }
    if (consentBox) consentBox.addEventListener("change", function () { if (consentBox.checked) message(""); });
    var retry = entry.querySelector("[data-tg-retry]");
    if (retry) retry.addEventListener("click", authenticate);

    authenticate();
  }

  function init(wa) {
    root.setAttribute("data-tg", "");
    safe(function () { wa.ready(); });
    safe(function () { wa.expand(); });
    // Sahifani pastga surish Mini App'ni yopib yubormasin (Bot API 7.7+)
    if (atLeast(wa, "7.7") && wa.disableVerticalSwipes) safe(function () { wa.disableVerticalSwipes(); });
    if (wa.MainButton) safe(function () { wa.MainButton.hide(); });
    applyTheme(wa);
    applyViewport(wa);
    safe(function () {
      wa.onEvent("themeChanged", function () { applyTheme(wa); });
      wa.onEvent("viewportChanged", function () { applyViewport(wa); });
      wa.onEvent("safeAreaChanged", function () { applyViewport(wa); });
      wa.onEvent("contentSafeAreaChanged", function () { applyViewport(wa); });
    });
    setupBackButton(wa);
    setupLinks(wa);
    setupHaptics(wa);
    setupClosingConfirmation(wa);
    var entry = document.querySelector("[data-tg-entry]");
    if (entry) runEntry(wa, entry);
  }

  function notInTelegram() {
    // Telegram tashqarisi (yoki Telegram ichidagi oddiy brauzer): Mini App belgisi olib tashlanadi
    root.removeAttribute("data-tg");
    var entry = document.querySelector("[data-tg-entry]");
    if (entry) {
      Array.prototype.forEach.call(entry.querySelectorAll("[data-tg-state]"), function (s) {
        s.hidden = s.getAttribute("data-tg-state") !== "outside";
      });
    }
  }

  function boot() {
    var wa = getWebApp();
    if (wa) { init(wa); return; }
    var entry = document.querySelector("[data-tg-entry]");
    if (window.Telegram && window.Telegram.WebApp) { notInTelegram(); return; }
    if (entry || launchedFromTelegram() || root.hasAttribute("data-tg")) {
      if (entry) {
        Array.prototype.forEach.call(entry.querySelectorAll("[data-tg-state]"), function (s) {
          s.hidden = s.getAttribute("data-tg-state") !== "loading";
        });
      }
      loadScript(function () {
        var loaded = getWebApp();
        if (loaded) init(loaded);
        else notInTelegram();
      });
    }
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
