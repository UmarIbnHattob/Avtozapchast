/* autozapchast.uz — PWA va native ilova (Capacitor) uchun umumiy skript.
   Mijoz sayti ham, menejer paneli ham ulaydi. Hech narsa majburiy emas: qo'llab-quvvatlanmasa jim o'tadi. */
(function () {
  "use strict";

  var DISMISS_KEY = "zap.install.dismissed";
  var VISITS_KEY = "zap.install.visits";
  var DISMISS_DAYS = 60;
  var ua = navigator.userAgent || "";
  var cap = window.Capacitor;
  var inNativeApp = /AutozapchastApp\//.test(ua) || !!(cap && cap.isNativePlatform && cap.isNativePlatform());
  var standalone =
    (window.matchMedia && window.matchMedia("(display-mode: standalone)").matches) || window.navigator.standalone === true;
  var isIOS = /iPad|iPhone|iPod/.test(ua) || (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1);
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
  function all(sel) { return Array.prototype.slice.call(document.querySelectorAll(sel)); }

  if (inNativeApp) document.documentElement.classList.add("in-app");
  if (standalone) document.documentElement.classList.add("is-standalone");

  // --- Service worker: ro'yxatdan o'tkazish va "yangi versiya" xabari ---
  function showUpdate(reg) {
    var toast = document.getElementById("pwa-update");
    if (!toast || !reg.waiting) return;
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
    all("[data-install-app]").forEach(function (el) { el.hidden = true; });
    var banner = document.getElementById("pwa-install-banner");
    if (banner) banner.hidden = true;
  }
  function showInstallUi() {
    all("[data-install-app]").forEach(function (el) { el.hidden = false; });
    var banner = document.getElementById("pwa-install-banner");
    // Banner faqat qaytib kelgan foydalanuvchiga (2-tashrifdan) va yopilmagan bo'lsa
    var visits = parseInt(load(VISITS_KEY) || "0", 10);
    // Pastki yopishqoq panelli (narx tanlash, so'rov ustasi) yoki shaklli sahifalarda banner chiqmaydi — tugmalarni yopmasin
    var busyPage = document.querySelector(".totals-bar, [data-wizard], form[method=post] input[type=file], [data-no-install-banner]");
    if (banner && visits >= 2 && !busyPage && !dismissedRecently()) banner.hidden = false;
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

    document.addEventListener("click", function (e) {
      var btn = e.target.closest && e.target.closest("[data-install-app]");
      if (btn) {
        e.preventDefault();
        if (deferredPrompt) {
          deferredPrompt.prompt();
          deferredPrompt.userChoice.then(function (choice) {
            if (choice && choice.outcome === "accepted") hideInstallUi();
            else store(DISMISS_KEY, Date.now());
            var banner = document.getElementById("pwa-install-banner");
            if (banner) banner.hidden = true;
          });
          deferredPrompt = null;
        } else if (isIOS) {
          openIosHelp();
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

    function openExternal(url) {
      if (plugins.AppLauncher && plugins.AppLauncher.openUrl) {
        return plugins.AppLauncher.openUrl({ url: url }).catch(function () {
          if (plugins.Browser) plugins.Browser.open({ url: url });
        });
      }
      if (plugins.Browser && /^https?:/.test(url)) return plugins.Browser.open({ url: url });
      window.location.href = url;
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

    // Android "orqaga" tugmasi: ochiq oyna/menyuni yopish → tarix bo'yicha orqaga → ilovadan chiqish
    if (plugins.App && plugins.App.addListener) {
      plugins.App.addListener("backButton", function (ev) {
        var dlg = document.querySelector("dialog[open]");
        if (dlg) { if (dlg.close) dlg.close(); else dlg.removeAttribute("open"); return; }
        var det = document.querySelector("details[open].lang-switch, details[open][data-close-on-back]");
        if (det) { det.removeAttribute("open"); return; }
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
