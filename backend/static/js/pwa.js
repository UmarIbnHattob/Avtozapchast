/* autozapchast.uz — PWA va native ilova (Capacitor) uchun umumiy skript.
   Mijoz sayti ham, menejer paneli ham ulaydi. Hech narsa majburiy emas: qo'llab-quvvatlanmasa jim o'tadi. */
(function () {
  "use strict";

  var DISMISS_KEY = "zap.install.dismissed";
  var VISITS_KEY = "zap.install.visits";
  var DISMISS_DAYS = 60;
  var UPDATE_DISMISS_KEY = "zap.update.dismissed";
  var LAUNCH_KEY = "zap.app.launch-checked";
  var ua = navigator.userAgent || "";
  var cap = window.Capacitor;
  var inNativeApp = /AutozapchastApp\//.test(ua) || !!(cap && cap.isNativePlatform && cap.isNativePlatform());
  var standalone =
    (window.matchMedia && window.matchMedia("(display-mode: standalone)").matches) || window.navigator.standalone === true;
  var isIOS = /iPad|iPhone|iPod/.test(ua) || (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1);
  var isAndroid = /Android/i.test(ua);
  var deferredPrompt = null;
  var updateRequested = false;

  function store(key, value) {
    try {
      if (value === null) window.localStorage.removeItem(key);
      else window.localStorage.setItem(key, String(value));
    } catch (e) { /* maxfiy rejim — e'tiborsiz */ }
  }
  function load(key) {
    try { return window.localStorage.getItem(key); } catch (e) { return null; }
  }
  function sessionLoad(key) {
    try { return window.sessionStorage.getItem(key); } catch (e) { return null; }
  }
  function sessionStore(key, value) {
    try { window.sessionStorage.setItem(key, String(value)); return true; } catch (e) { return false; }
  }
  function i18n(name, fallback) {
    var box = document.getElementById("pwa-i18n");
    return (box && box.getAttribute("data-" + name)) || fallback;
  }
  // Ma'lumot kiritiladigan sahifa: forma (qidiruvdan tashqari), so'rov ustasi, narx tanlash paneli, fayl yuklash.
  // Bunday sahifalarda pastdan chiqadigan banner/xabarlar ko'rsatilmaydi — tugma va maydonlarni yopmasin.
  function isBusyPage() {
    return !!document.querySelector(
      'main form:not([role="search"]), form[method="post" i] input[type=file], .totals-bar, [data-no-install-banner]'
    );
  }
  function all(sel) { return Array.prototype.slice.call(document.querySelectorAll(sel)); }

  if (inNativeApp) document.documentElement.classList.add("in-app");
  if (standalone) document.documentElement.classList.add("is-standalone");

  // --- Yopishqoq pastki panellar va ekran klaviaturasi ---
  // Matn kiritiladigan maydon fokusda bo'lsa <html class="kb-open"> (CSS past ekranda yopishqoq panellarni bo'shatadi);
  // pastki narx paneli balandligi --sticky-bottom-h ga yoziladi (scroll-padding-bottom: fokusdagi maydon panel ostida qolmaydi).
  function isTextField(el) {
    if (!el || !el.tagName) return false;
    if (el.tagName === "TEXTAREA" || el.tagName === "SELECT") return true;
    return el.tagName === "INPUT" && !/^(button|submit|reset|checkbox|radio|file|image|range|color|hidden)$/i.test(el.type);
  }
  function updateKeyboardClass() {
    document.documentElement.classList.toggle("kb-open", isTextField(document.activeElement));
  }
  document.addEventListener("focusin", updateKeyboardClass);
  document.addEventListener("focusout", function () { setTimeout(updateKeyboardClass, 0); });

  // Fokusdagi maydon yuqori/pastki yopishqoq panel (pastki menyu, "Saqlash" tugmasi, narx paneli, banner) ostida
  // qolsa — ko'rinadigan joyga suriladi. Brauzer o'zi faqat ekrandan tashqaridagi maydonni suradi (scroll-padding
  // ni har doim ham hisobga olmaydi), panel ostidagisini emas. WCAG 2.2 SC 2.4.11.
  var STICKY_BARS = ".bottom-nav, .sticky-actions, .sticky-bar, .totals-bar, .pwa-banner, .pwa-toast, .topbar, .app-header, .offline-banner";
  var lastPointerDown = 0;
  document.addEventListener("pointerdown", function () { lastPointerDown = Date.now(); }, true);
  function revealFocused() {
    var el = document.activeElement;
    if (!isTextField(el) || !el.getBoundingClientRect) return;
    // Sichqoncha/barmoq bilan ochilgan <select>: sahifa surilsa brauzer ochiq ro'yxatni darhol yopib qo'yadi —
    // faqat klaviatura bilan (Tab) kelinganda suriladi (:focus-visible yaramaydi — Chrome'da bosilganda ham mos keladi)
    if (el.tagName === "SELECT" && Date.now() - lastPointerDown < 1000) return;
    var vv = window.visualViewport;
    var viewTop = vv ? vv.offsetTop : 0;
    var viewBottom = vv ? vv.offsetTop + vv.height : window.innerHeight;
    var top = viewTop;
    var bottom = viewBottom;
    var mid = (viewTop + viewBottom) / 2;
    all(STICKY_BARS).forEach(function (bar) {
      if (bar.contains(el) || bar.hidden) return;
      var pos = window.getComputedStyle(bar).position;
      if (pos !== "fixed" && pos !== "sticky") return;
      var b = bar.getBoundingClientRect();
      if (!b.height || b.bottom <= viewTop || b.top >= viewBottom) return;
      if (b.top >= mid) bottom = Math.min(bottom, b.top);
      else if (b.bottom <= mid) top = Math.max(top, b.bottom);
    });
    var r = el.getBoundingClientRect();
    var gap = 12;
    var dy = 0;
    // Maydon baland bo'lsa — uning yuqori qismi ko'rinib tursin
    if (r.bottom + gap > bottom) dy = Math.min(r.bottom + gap - bottom, Math.max(0, r.top - top - gap));
    else if (r.top - gap < top) dy = r.top - gap - top;
    if (dy) {
      try { window.scrollBy({ top: dy, left: 0, behavior: "instant" }); } catch (e) { window.scrollBy(0, dy); }
    }
  }
  document.addEventListener("focusin", function () { setTimeout(revealFocused, 60); });
  // Ekran klaviaturasi ochilganda (ko'rinadigan balandlik kichrayadi) — qayta tekshirish
  (window.visualViewport || window).addEventListener("resize", function () { setTimeout(revealFocused, 60); });
  function measureStickyBars() {
    var root = document.documentElement;
    var bar = document.querySelector(".totals-bar, .sticky-bar");
    root.classList.toggle("has-totals-bar", !!bar);
    root.classList.toggle("has-sticky-actions", !!document.querySelector(".sticky-actions"));
    if (bar && bar.offsetHeight) root.style.setProperty("--sticky-bottom-h", bar.offsetHeight + "px");
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", measureStickyBars);
  else measureStickyBars();
  window.addEventListener("resize", measureStickyBars);

  // --- Service worker: ro'yxatdan o'tkazish va "yangi versiya" xabari ---
  // Yangi versiyani "jim" qo'llash: sahifadan chiqishda kutayotgan SW faollashadi (qayta yuklashsiz) —
  // keyingi sahifa yangi versiyada ochiladi, kiritilgan ma'lumot yo'qolmaydi.
  var applyOnLeaveBound = false;
  function applyUpdateOnLeave(reg) {
    if (applyOnLeaveBound) return;
    applyOnLeaveBound = true;
    window.addEventListener("pagehide", function () {
      if (reg.waiting) reg.waiting.postMessage({ type: "SKIP_WAITING" });
    });
  }
  function showUpdate(reg) {
    var toast = document.getElementById("pwa-update");
    if (!toast || !reg.waiting) return;
    // Yopilgan bo'lsa (shu sessiyada) yoki forma to'ldirilayotgan sahifada — xabar chiqmaydi
    if (sessionLoad(UPDATE_DISMISS_KEY) || isBusyPage()) {
      applyUpdateOnLeave(reg);
      return;
    }
    toast.hidden = false;
    var btn = toast.querySelector("[data-pwa-reload]");
    if (btn) {
      btn.onclick = function () {
        btn.disabled = true;
        updateRequested = true;
        if (reg.waiting) reg.waiting.postMessage({ type: "SKIP_WAITING" });
        else window.location.reload();
      };
    }
    var close = toast.querySelector("[data-pwa-update-dismiss]");
    if (close) {
      close.onclick = function () {
        toast.hidden = true;
        sessionStore(UPDATE_DISMISS_KEY, "1");
        applyUpdateOnLeave(reg);
      };
    }
  }

  var swUrl = document.documentElement.getAttribute("data-sw");
  var secure = window.location.protocol === "https:" || window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1";
  if (swUrl && "serviceWorker" in navigator && secure) {
    var refreshing = false;
    navigator.serviceWorker.addEventListener("controllerchange", function () {
      // Faqat foydalanuvchi "Yangilash" ni bosganda qayta yuklaymiz (birinchi o'rnatishda clients.claim() ham
      // controllerchange beradi — u holda sahifa o'z-o'zidan qayta yuklanmasligi kerak)
      if (refreshing || !updateRequested) return;
      refreshing = true;
      window.location.reload();
    });
    window.addEventListener("load", function () {
      navigator.serviceWorker.register(swUrl, { scope: "/" }).then(function (reg) {
        if (reg.waiting && navigator.serviceWorker.controller) showUpdate(reg);
        reg.addEventListener("updatefound", function () {
          var sw = reg.installing;
          if (!sw) return;
          sw.addEventListener("statechange", function () {
            if (sw.state === "installed" && navigator.serviceWorker.controller) showUpdate(reg);
          });
        });
        // Uzoq ochiq turgan ilova (standalone) ham yangilanishni bilsin: ekranga qaytganda tekshirish
        var lastCheck = Date.now();
        document.addEventListener("visibilitychange", function () {
          if (document.visibilityState === "visible" && Date.now() - lastCheck > 30 * 60 * 1000) {
            lastCheck = Date.now();
            reg.update().catch(function () {});
          }
        });
      }).catch(function () { /* SW ishlamasa sayt odatdagidek ishlayveradi */ });
    });
  }

  // --- "Ilovani o'rnatish" (Android/Chrome: beforeinstallprompt; iOS: qo'llanma) ---
  function dismissedRecently() {
    var t = parseInt(load(DISMISS_KEY) || "0", 10);
    return t && Date.now() - t < DISMISS_DAYS * 864e5;
  }
  function hideInstallUi() {
    installUiActive = false;
    all("[data-install-app]").forEach(function (el) { el.hidden = true; });
    var banner = document.getElementById("pwa-install-banner");
    if (banner) banner.hidden = true;
  }
  var installUiActive = false;
  // Android: e'lon qilingan APK bor (banner `data-apk`) — banner "Android ilovasini yuklab olish" havolasi bilan
  // brauzer PWA o'rnatishni taklif qilmasa ham chiqadi (Samsung Internet, Firefox ...)
  var apkOffered = false;
  function offerApk() {
    var banner = document.getElementById("pwa-install-banner");
    if (!banner || !banner.hasAttribute("data-apk")) return;
    apkOffered = true;
    all("[data-android-apk]").forEach(function (el) { el.hidden = false; });
    updateBanner();
  }
  function keyboardLikelyOpen() {
    if (isTextField(document.activeElement)) return true;
    // Ekran klaviaturasi ochilganda ko'rinadigan balandlik kichrayadi
    var vh = window.visualViewport ? window.visualViewport.height : window.innerHeight;
    return vh < 560;
  }
  function bannerAllowed() {
    // Banner faqat qaytib kelgan foydalanuvchiga (2-tashrifdan), yopilmagan bo'lsa, formasiz sahifada
    // va klaviatura ochiq bo'lmaganda (past ekranda tugmalarni yopib qo'ymasin)
    var visits = parseInt(load(VISITS_KEY) || "0", 10);
    return (installUiActive || apkOffered) && visits >= 2 && !isBusyPage() && !dismissedRecently() && !keyboardLikelyOpen();
  }
  function updateBanner() {
    var banner = document.getElementById("pwa-install-banner");
    if (banner) banner.hidden = !bannerAllowed();
  }
  function showInstallUi() {
    installUiActive = true;
    all("[data-install-app]").forEach(function (el) { el.hidden = false; });
    updateBanner();
  }
  function openIosHelp() {
    var dlg = document.getElementById("pwa-ios-help");
    if (!dlg) return;
    if (typeof dlg.showModal === "function") dlg.showModal();
    else dlg.setAttribute("open", "");
  }

  if (!inNativeApp && !standalone) {
    try {
      if (!window.sessionStorage.getItem(VISITS_KEY)) {
        window.sessionStorage.setItem(VISITS_KEY, "1");
        store(VISITS_KEY, parseInt(load(VISITS_KEY) || "0", 10) + 1);
      }
    } catch (e) { /* e'tiborsiz */ }

    window.addEventListener("beforeinstallprompt", function (e) {
      e.preventDefault();
      deferredPrompt = e;
      showInstallUi();
    });
    window.addEventListener("appinstalled", function () {
      deferredPrompt = null;
      hideInstallUi();
      store(DISMISS_KEY, Date.now());
    });
    if (isIOS) {
      document.addEventListener("DOMContentLoaded", showInstallUi);
      if (document.readyState !== "loading") showInstallUi();
    }
    if (isAndroid) {
      if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", offerApk);
      else offerApk();
    }
    // Maydon tanlanganda / klaviatura ochilganda banner yashiriladi, yopilganda qaytadi
    document.addEventListener("focusin", updateBanner);
    document.addEventListener("focusout", function () { setTimeout(updateBanner, 50); });
    (window.visualViewport || window).addEventListener("resize", updateBanner);

    document.addEventListener("click", function (e) {
      var btn = e.target.closest && e.target.closest("[data-install-app]");
      if (btn) {
        e.preventDefault();
        if (deferredPrompt) {
          deferredPrompt.prompt();
          deferredPrompt.userChoice.then(function (choice) {
            if (!choice || choice.outcome !== "accepted") store(DISMISS_KEY, Date.now());
          });
          deferredPrompt = null;
          // Taklif bir marta ishlatiladi: tugmalar yashiriladi (Chrome keyinroq yangi beforeinstallprompt beradi —
          // shunda qayta ko'rinadi)
          hideInstallUi();
        } else if (isIOS) {
          openIosHelp();
        } else {
          // O'rnatish imkoni yo'q (brauzer qo'llamaydi yoki taklif allaqachon ishlatilgan)
          hideInstallUi();
        }
        return;
      }
      if (e.target.closest && e.target.closest("[data-install-dismiss]")) {
        store(DISMISS_KEY, Date.now());
        var banner = document.getElementById("pwa-install-banner");
        if (banner) banner.hidden = true;
      }
      var close = e.target.closest && e.target.closest("[data-dialog-close]");
      if (close) {
        var dlg = close.closest("dialog");
        if (dlg && typeof dlg.close === "function") dlg.close();
        else if (dlg) dlg.removeAttribute("open");
      }
    });
  } else {
    hideInstallUi();
  }

  // --- Native ilova (Capacitor) ichida ---
  if (inNativeApp && cap) {
    var plugins = cap.Plugins || {};
    var origin = window.location.origin;

    // Ilova o'rnatilmagan bo'lsa — veb muqobil (Telegram, WhatsApp, xarita); bo'lmasa — xabar
    function webFallback(url) {
      if (/^https?:/i.test(url)) return url;
      var m = /^tg:\/\/resolve\?domain=([A-Za-z0-9_]+)/i.exec(url);
      if (m) return "https://t.me/" + m[1];
      m = /^whatsapp:\/\/send\?phone=\+?(\d+)/i.exec(url);
      if (m) return "https://wa.me/" + m[1];
      m = /^geo:([^?]*)(?:\?q=(.*))?$/i.exec(url);
      if (m) return "https://maps.google.com/?q=" + (m[2] || encodeURIComponent(m[1]));
      return "";
    }
    function externalFallback(url) {
      var web = webFallback(url);
      if (web && plugins.Browser && plugins.Browser.open) {
        plugins.Browser.open({ url: web }).catch(function () { window.alert(i18n("no-app", "No app on this device can open this link.")); });
      } else {
        window.alert(i18n("no-app", "No app on this device can open this link."));
      }
    }
    function openExternal(url) {
      if (plugins.AppLauncher && plugins.AppLauncher.openUrl) {
        // Android plagini xato bermaydi — ilova topilmasa {completed: false} qaytaradi
        plugins.AppLauncher.openUrl({ url: url }).then(function (res) {
          if (!res || !res.completed) externalFallback(url);
        }).catch(function () { externalFallback(url); });
        return;
      }
      externalFallback(url);
    }

    // App Links / Universal Links: https://autozapchast.uz/... havolasi ilovani ochganda shu sahifaga o'tamiz.
    // Faqat o'z domenimiz (joriy origin yoki https + domen/www.domen); boshqa manzillar e'tiborsiz.
    function appLinkTarget(raw) {
      var u;
      try { u = new URL(raw); } catch (e) { return ""; }
      if (u.username || u.password) return "";
      if (u.origin === window.location.origin) return u.href;
      var host = window.location.host.replace(/^www\./, "");
      if (u.protocol !== "https:" || (u.host !== host && u.host !== "www." + host)) return "";
      return u.href;
    }
    function openAppLink(raw) {
      var target = appLinkTarget(raw);
      if (target && target !== window.location.href) window.location.href = target;
    }
    if (plugins.App && plugins.App.addListener) {
      // Ilova ochiq turganda bosilgan havola
      plugins.App.addListener("appUrlOpen", function (data) {
        if (data && data.url) {
          sessionStore(LAUNCH_KEY, "1");
          openAppLink(data.url);
        }
      });
    }
    // Ilova havola orqali ishga tushgan (sovuq start): bir sessiyada faqat bir marta, aks holda har sahifada
    // o'sha havolaga qaytib ketaverardi. sessionStorage ishlamasa — tekshirmaymiz (cheksiz qayta yo'naltirish xavfi).
    if (plugins.App && plugins.App.getLaunchUrl && !sessionLoad(LAUNCH_KEY) && sessionStore(LAUNCH_KEY, "1")) {
      plugins.App.getLaunchUrl().then(function (res) {
        if (res && res.url) openAppLink(res.url);
      }).catch(function () {});
    }

    // Tashqi havolalar (Telegram, Instagram, xarita, tel:) — tizim ilovasida/brauzerda ochiladi
    document.addEventListener("click", function (e) {
      if (e.defaultPrevented) return;
      var a = e.target.closest && e.target.closest("a[href]");
      if (!a) return;
      var href = a.getAttribute("href") || "";
      if (/^(tel|mailto|sms|geo|tg|whatsapp|intent):/i.test(href)) {
        e.preventDefault();
        openExternal(href);
        return;
      }
      var url;
      try { url = new URL(a.href, window.location.href); } catch (err) { return; }
      if (/^https?:$/.test(url.protocol) && url.origin !== origin) {
        e.preventDefault();
        openExternal(url.href);
      }
    }, false);

    // To'ldirilayotgan forma: biror maydon o'zgargan, lekin hali yuborilmagan
    var formDirty = false;
    var markDirty = function (e) {
      var f = e.target && e.target.form;
      if (f && !/^get$/i.test(f.getAttribute("method") || "get") && e.target.type !== "hidden") formDirty = true;
    };
    document.addEventListener("input", markDirty, true);
    document.addEventListener("change", markDirty, true);
    document.addEventListener("submit", function () { formDirty = false; }, true);

    // Android "orqaga" tugmasi: ochiq oyna/menyuni yopish → so'rov ustasining oldingi qadami →
    // (to'ldirilgan forma bo'lsa — tasdiqlash) → tarix bo'yicha orqaga → ilovadan chiqish
    if (plugins.App && plugins.App.addListener) {
      plugins.App.addListener("backButton", function (ev) {
        var dlg = document.querySelector("dialog[open]");
        if (dlg) {
          if (dlg.classList.contains("sheet") && window.zapSheet) window.zapSheet.close(dlg);
          else if (dlg.close) dlg.close(); else dlg.removeAttribute("open");
          return;
        }
        var det = document.querySelector("details[open][data-close-on-back]");
        if (det) { det.removeAttribute("open"); return; }
        if (formDirty && !window.confirm(i18n("leave-form", "Leave this page? The data you entered will be lost."))) return;
        formDirty = false;
        if (ev && ev.canGoBack) window.history.back();
        else plugins.App.exitApp();
      });
    }
    // Android WebView fayl tanlashda kamerani taklif qilmaydi — har bir rasm maydoni yoniga "Rasmga olish" tugmasi.
    // Olingan rasm asl <input type=file> ga qo'shiladi (server tekshiruvi o'zgarmaydi; kamera JPEG beradi).
    if (/Android/.test(ua) && typeof DataTransfer === "function") {
      var camLabel = document.documentElement.getAttribute("data-i18n-take-photo") || "Camera";
      var enhance = function (scope) {
        var inputs = (scope && scope.querySelectorAll ? scope : document).querySelectorAll("input[type=file]");
        Array.prototype.forEach.call(inputs, function (input) {
          if (input.getAttribute("data-camera") === "1" || input.disabled) return;
          var accept = input.getAttribute("accept") || "";
          if (accept && accept.indexOf("image") === -1) return;
          input.setAttribute("data-camera", "1");
          var btn = document.createElement("button");
          btn.type = "button";
          btn.className = "btn btn-outline btn-sm camera-btn";
          btn.textContent = camLabel;
          btn.addEventListener("click", function () {
            var cam = document.createElement("input");
            cam.type = "file";
            cam.accept = "image/*";
            cam.setAttribute("capture", "environment");
            cam.addEventListener("change", function () {
              if (!cam.files || !cam.files.length) return;
              try {
                var dt = new DataTransfer();
                if (input.multiple && input.files) {
                  for (var i = 0; i < input.files.length; i++) dt.items.add(input.files[i]);
                }
                dt.items.add(cam.files[0]);
                input.files = dt.files;
                input.dispatchEvent(new Event("change", { bubbles: true }));
              } catch (err) { /* eski WebView — oddiy tanlash qoladi */ }
            });
            cam.click();
          });
          input.insertAdjacentElement("afterend", btn);
        });
      };
      var startEnhance = function () {
        enhance(document);
        if (window.MutationObserver) {
          new MutationObserver(function (muts) {
            for (var i = 0; i < muts.length; i++) {
              for (var j = 0; j < muts[i].addedNodes.length; j++) {
                var n = muts[i].addedNodes[j];
                if (n.nodeType === 1 && n.className !== "btn btn-outline btn-sm camera-btn") enhance(n.parentNode || n);
              }
            }
          }).observe(document.body, { childList: true, subtree: true });
        }
      };
      if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", startEnhance);
      else startEnhance();
    }

    // Sarlavha to'q rangda — status bar matni oq bo'lsin (iOS; Android'da capacitor.config → SystemBars)
    if (plugins.SystemBars && plugins.SystemBars.setStyle) {
      try { plugins.SystemBars.setStyle({ style: "DARK" }).catch(function () {}); } catch (e) { /* e'tiborsiz */ }
    }

    if (plugins.SplashScreen && plugins.SplashScreen.hide) {
      var hideSplash = function () { plugins.SplashScreen.hide().catch(function () {}); };
      if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", hideSplash);
      else hideSplash();
    }
  }
})();
