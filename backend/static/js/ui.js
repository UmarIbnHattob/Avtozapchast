/* autozapchast.uz — dizayn tizimi komponentlari (mijoz sayti va menejer paneli uchun umumiy).
   design/design-system.md §3–§4. Kutubxonasiz; har bir qism tegishli element bo'lmasa hech narsa qilmaydi.
   - mavzu: [data-theme-toggle] (qorong'i ↔ yorug'), [data-theme-set="dark|light|system"]; localStorage "zap.theme"
   - pastki varaq: [data-sheet-open="id"] → <dialog class="sheet" id="id">; [data-sheet-close]; Esc, fon, pastga surish
   - toast: .toast-region ichidagi xabarlar (Django messages) + window.zapToast(matn, ton)
   - segment indikatori, hisoblagich (count-up), narx "tiq"i, ro'yxat navbati (stagger), vaqt chizig'i/diagramma chizilishi
   - tugma "yuklanmoqda" holati (POST forma yuborilganda), oflayn banner, OTP kataklari, miqdor tugmalari, rasm oldindan ko'rish */
(function () {
  "use strict";

  var root = document.documentElement;
  var THEME_KEY = "zap.theme";
  var reduceMotion = window.matchMedia ? window.matchMedia("(prefers-reduced-motion: reduce)") : { matches: false };
  function all(sel, scope) { return Array.prototype.slice.call((scope || document).querySelectorAll(sel)); }
  function store(key, value) { try { if (value === null) localStorage.removeItem(key); else localStorage.setItem(key, value); } catch (e) { /* maxfiy rejim */ } }
  function load(key) { try { return localStorage.getItem(key); } catch (e) { return null; } }

  // ---------------------------------------------------------------- Mavzu
  var systemLight = window.matchMedia ? window.matchMedia("(prefers-color-scheme: light)") : { matches: false };
  function preference() {
    var p = load(THEME_KEY);
    return p === "dark" || p === "light" ? p : "system";
  }
  function resolved(pref) { return pref === "system" ? (systemLight.matches ? "light" : "dark") : pref; }
  function syncThemeControls() {
    var theme = root.getAttribute("data-theme") || "dark";
    var pref = preference();
    all("[data-theme-toggle]").forEach(function (b) { b.setAttribute("aria-pressed", theme === "dark" ? "true" : "false"); });
    all("[data-theme-set]").forEach(function (b) {
      var on = b.getAttribute("data-theme-set") === pref;
      if (b.type === "radio") b.checked = on; else b.setAttribute("aria-pressed", on ? "true" : "false");
    });
    var meta = document.querySelector('meta[name="theme-color"]');
    if (meta) {
      var color = getComputedStyle(root).getPropertyValue("--color-header-bg").trim();
      if (/^#[0-9a-f]{3,8}$/i.test(color)) meta.setAttribute("content", color);
    }
  }
  function applyTheme(theme) {
    if (root.hasAttribute("data-tg")) return; // Telegram Mini App: mavzuni Telegram belgilaydi (tgapp.js)
    root.setAttribute("data-theme", theme);
    syncThemeControls();
    segmentsRefresh();
  }
  document.addEventListener("click", function (e) {
    var toggle = e.target.closest && e.target.closest("[data-theme-toggle]");
    if (toggle) {
      var next = (root.getAttribute("data-theme") === "light") ? "dark" : "light";
      store(THEME_KEY, next);
      applyTheme(next);
      return;
    }
    var set = e.target.closest && e.target.closest("[data-theme-set]");
    if (set && set.type !== "radio") {
      var pref = set.getAttribute("data-theme-set");
      store(THEME_KEY, pref === "system" ? null : pref);
      applyTheme(resolved(pref));
    }
  });
  document.addEventListener("change", function (e) {
    var t = e.target;
    if (t && t.type === "radio" && t.hasAttribute("data-theme-set") && t.checked) {
      var pref = t.getAttribute("data-theme-set");
      store(THEME_KEY, pref === "system" ? null : pref);
      applyTheme(resolved(pref));
    }
  });
  function onSystemChange() { if (preference() === "system") applyTheme(resolved("system")); }
  if (systemLight.addEventListener) systemLight.addEventListener("change", onSystemChange);
  else if (systemLight.addListener) systemLight.addListener(onSystemChange);
  // Boshqa oynada o'zgartirilsa
  window.addEventListener("storage", function (e) { if (e.key === THEME_KEY) applyTheme(resolved(preference())); });
  window.zapApplyTheme = function (theme) { root.setAttribute("data-theme", theme); syncThemeControls(); segmentsRefresh(); };

  // ---------------------------------------------------------------- Pastki varaq (dialog.sheet)
  var desktopMenu = window.matchMedia ? window.matchMedia("(min-width: 1024px)") : { matches: false };
  var openers = new WeakMap();
  function finishClose(dlg) {
    dlg.classList.remove("is-closing", "is-menu");
    dlg.style.transform = "";
    dlg.style.left = dlg.style.top = dlg.style.right = "";
    if (dlg.open) dlg.close();
  }
  function closeSheet(dlg) {
    if (!dlg || !dlg.open || dlg.classList.contains("is-closing")) return;
    var duration = dlg.classList.contains("is-menu") ? 120 : 200;
    if (reduceMotion.matches) duration = 120;
    dlg.classList.add("is-closing");
    window.setTimeout(function () { finishClose(dlg); }, duration);
  }
  function placeMenu(dlg, opener) {
    var r = opener.getBoundingClientRect();
    var width = dlg.offsetWidth || 240;
    var left = Math.min(Math.max(8, r.right - width), window.innerWidth - width - 8);
    dlg.style.left = left + "px";
    dlg.style.top = (r.bottom + 6) + "px";
  }
  function openSheet(dlg, opener) {
    if (!dlg || typeof dlg.showModal !== "function") return false;
    if (dlg.open) { closeSheet(dlg); return true; }
    openers.set(dlg, opener || document.activeElement);
    if (opener && dlg.hasAttribute("data-menu-desktop") && desktopMenu.matches) {
      dlg.classList.add("is-menu");
      dlg.style.position = "fixed";
      dlg.show();
      placeMenu(dlg, opener);
      var first = dlg.querySelector("[aria-current='true'], a, button");
      if (first) first.focus();
    } else {
      dlg.showModal();
      root.classList.add("sheet-open");
    }
    if (opener) opener.setAttribute("aria-expanded", "true");
    return true;
  }
  window.zapSheet = { open: function (id) { return openSheet(document.getElementById(id)); }, close: closeSheet };

  document.addEventListener("click", function (e) {
    var opener = e.target.closest && e.target.closest("[data-sheet-open]");
    if (opener) {
      if (e.metaKey || e.ctrlKey || e.shiftKey) return;
      var dlg = document.getElementById(opener.getAttribute("data-sheet-open"));
      if (openSheet(dlg, opener)) e.preventDefault();
      return;
    }
    var closer = e.target.closest && e.target.closest("[data-sheet-close]");
    if (closer) { closeSheet(closer.closest("dialog")); return; }
    // Fon (scrim) bosilsa: modal dialogning o'zi nishon bo'ladi
    if (e.target.tagName === "DIALOG" && e.target.classList.contains("sheet")) {
      var rect = e.target.getBoundingClientRect();
      var inside = e.clientX >= rect.left && e.clientX <= rect.right && e.clientY >= rect.top && e.clientY <= rect.bottom;
      if (!inside || e.target.classList.contains("is-menu")) closeSheet(e.target);
      return;
    }
    // Menyu rejimi: tashqariga bosilsa yopiladi
    all("dialog.sheet.is-menu[open]").forEach(function (m) { if (!m.contains(e.target)) closeSheet(m); });
  });
  document.addEventListener("keydown", function (e) {
    if (e.key !== "Escape") return;
    all("dialog.sheet.is-menu[open]").forEach(function (m) { closeSheet(m); });
  });
  function bindSheet(dlg) {
    if (dlg.getAttribute("data-sheet-bound")) return;
    dlg.setAttribute("data-sheet-bound", "1");
    // Esc (modal): yopilish animatsiyasi bilan
    dlg.addEventListener("cancel", function (e) { e.preventDefault(); closeSheet(dlg); });
    dlg.addEventListener("close", function () {
      dlg.classList.remove("is-closing", "is-menu");
      if (!document.querySelector("dialog.sheet[open]:not(.is-menu)")) root.classList.remove("sheet-open");
      var opener = openers.get(dlg);
      if (opener) {
        opener.setAttribute("aria-expanded", "false");
        if (typeof opener.focus === "function" && document.contains(opener)) opener.focus();
      }
    });
    dlg.addEventListener("focusout", function (e) {
      if (dlg.classList.contains("is-menu") && e.relatedTarget && !dlg.contains(e.relatedTarget)) closeSheet(dlg);
    });
    // Pastga surib yopish (telefon): tutqich yoki sarlavha orqali
    var handle = dlg.querySelectorAll(".sheet-grabber, .sheet-head");
    var startY = null, startT = 0, dy = 0;
    Array.prototype.forEach.call(handle, function (h) {
      h.addEventListener("pointerdown", function (e) {
        if (dlg.classList.contains("is-menu") || e.pointerType === "mouse" || (e.target.closest && e.target.closest("button, a"))) return;
        startY = e.clientY; startT = Date.now(); dy = 0;
        dlg.style.transition = "none";
        h.setPointerCapture && h.setPointerCapture(e.pointerId);
      });
      h.addEventListener("pointermove", function (e) {
        if (startY === null) return;
        dy = Math.max(0, e.clientY - startY);
        dlg.style.transform = "translateY(" + dy + "px)";
      });
      var end = function () {
        if (startY === null) return;
        var fast = dy > 30 && Date.now() - startT < 250;
        startY = null;
        dlg.style.transition = "";
        if (dy > 80 || fast) {
          dlg.style.transform = "";
          closeSheet(dlg);
        } else {
          dlg.style.transition = "transform 200ms cubic-bezier(0.2, 0.8, 0.2, 1)";
          dlg.style.transform = "";
          window.setTimeout(function () { dlg.style.transition = ""; }, 220);
        }
      };
      h.addEventListener("pointerup", end);
      h.addEventListener("pointercancel", end);
    });
  }
  window.addEventListener("resize", function () {
    all("dialog.sheet.is-menu[open]").forEach(function (m) { closeSheet(m); });
  });

  // ---------------------------------------------------------------- Toast
  var TOAST_TIME = 4000;
  var ICONS = { success: "circle-check", warning: "triangle-alert", error: "circle-alert", danger: "circle-alert", info: "info", debug: "info" };
  function spriteUrl() {
    var use = document.querySelector("svg use[href*='icons.svg']");
    return use ? use.getAttribute("href").split("#")[0] : "";
  }
  function dismissToast(toast) {
    if (!toast || toast.classList.contains("is-leaving")) return;
    toast.classList.add("is-leaving");
    window.setTimeout(function () { if (toast.parentNode) toast.parentNode.removeChild(toast); }, 140);
  }
  function armToast(toast) {
    if (toast.getAttribute("data-armed")) return;
    toast.setAttribute("data-armed", "1");
    var close = toast.querySelector("[data-toast-close]");
    if (close) close.addEventListener("click", function () { dismissToast(toast); });
    // Xato va ogohlantirish o'z-o'zidan yo'qolmaydi (o'qishga vaqt — WCAG 2.2.1); qolganlari 4 soniyada
    if (/toast-(error|danger|warning)/.test(toast.className)) return;
    var timer = null, left = TOAST_TIME, started = 0;
    function start() { started = Date.now(); timer = window.setTimeout(function () { dismissToast(toast); }, left); }
    function pause() { if (timer) { window.clearTimeout(timer); timer = null; left -= Date.now() - started; } }
    toast.addEventListener("mouseenter", pause);
    toast.addEventListener("focusin", pause);
    toast.addEventListener("mouseleave", function () { if (!timer) start(); });
    toast.addEventListener("focusout", function () { if (!timer) start(); });
    start();
  }
  function region() {
    var r = document.querySelector("[data-toast-region]");
    if (!r) {
      r = document.createElement("div");
      r.className = "toast-region";
      r.setAttribute("data-toast-region", "");
      r.setAttribute("aria-live", "polite");
      document.body.appendChild(r);
    }
    return r;
  }
  window.zapToast = function (text, tone) {
    tone = ICONS[tone] ? tone : "info";
    var toast = document.createElement("div");
    toast.className = "toast toast-" + tone;
    toast.setAttribute("role", tone === "error" || tone === "danger" ? "alert" : "status");
    var sprite = spriteUrl();
    if (sprite) {
      toast.innerHTML = '<svg class="icon" width="20" height="20" aria-hidden="true" focusable="false"><use href="' + sprite + "#" + ICONS[tone] + '"></use></svg>';
    }
    var span = document.createElement("span");
    span.className = "toast-text";
    span.textContent = text;
    toast.appendChild(span);
    var close = document.createElement("button");
    close.type = "button";
    close.className = "toast-close";
    close.setAttribute("data-toast-close", "");
    close.setAttribute("aria-label", (document.querySelector("[data-toast-region]") || root).getAttribute("data-i18n-close") || "Close");
    close.innerHTML = sprite ? '<svg class="icon icon-16" width="16" height="16" aria-hidden="true" focusable="false"><use href="' + sprite + '#x"></use></svg>' : "×";
    toast.appendChild(close);
    region().appendChild(toast);
    armToast(toast);
    return toast;
  };

  // ---------------------------------------------------------------- Maydon xatolari (§3.2) — brauzer pufakchasi o'rniga
  // Qizil chegara (.has-error + aria-invalid) va maydon ostida sahifa tilidagi xabar (.errorlist). Matnlar <html>
  // dagi data-i18n-* (gettext) dan; maydonning o'z matni — data-msg-required / data-msg-invalid.
  // Ishlatish: form[data-validate] (yuborishda avtomatik; data-validate-toast — xato toasti ham) yoki
  // zapForm.validate(scope, custom) → birinchi xato maydon (yoki null), zapForm.focus(control).
  function i18n(name, fallback) { return root.getAttribute("data-i18n-" + name) || fallback || ""; }
  function fieldBox(control) {
    return control.closest(".field") || control.closest(".field-fieldset") || control.parentNode;
  }
  function groupOf(control) {
    if (control.type !== "radio" || !control.name) return [control];
    var scope = control.form || document;
    return all('input[type=radio][name="' + control.name.replace(/"/g, '\\"') + '"]', scope);
  }
  function skipControl(c) {
    return c.disabled || /^(hidden|submit|button|reset|image)$/.test(c.type) || !!c.closest("[hidden], .hp-field, [data-novalidate]");
  }
  function controlMessage(c) {
    var group = groupOf(c);
    var required = group.some(function (x) { return x.required || x.hasAttribute("data-required"); });
    var custom = c.getAttribute("data-msg-required");
    if (c.type === "radio" || c.type === "checkbox") {
      var checked = group.some(function (x) { return x.checked; });
      return required && !checked ? custom || i18n("required", "This field is required.") : "";
    }
    if (c.type === "file") return required && !(c.files && c.files.length) ? custom || i18n("required") : "";
    var value = (c.value || "").trim();
    if (!value) return required ? custom || i18n("required", "This field is required.") : "";
    var v = c.validity || {};
    var limit;
    if (v.rangeUnderflow) { limit = c.min; return i18n("min").replace("%(limit_value)s", limit); }
    if (v.rangeOverflow) { limit = c.max; return i18n("max").replace("%(limit_value)s", limit); }
    if (v.typeMismatch || v.patternMismatch || v.badInput || v.stepMismatch || v.tooLong || v.tooShort || v.customError) {
      return c.getAttribute("data-msg-invalid") || c.validationMessage && v.customError && c.validationMessage.trim() || i18n("invalid", "Enter a valid value.");
    }
    return "";
  }
  function clearError(control) {
    var box = fieldBox(control);
    if (!box) return;
    box.classList.remove("has-error");
    all(".errorlist:not(.nonfield)", box).forEach(function (ul) {
      // Faqat shu maydonning xatolari (ichki formset maydonlari emas)
      if (ul.closest(".field, .field-fieldset") === box || ul.parentNode === box) ul.parentNode.removeChild(ul);
    });
    groupOf(control).forEach(function (x) {
      x.removeAttribute("aria-invalid");
      var ids = (x.getAttribute("aria-describedby") || "").split(/\s+/).filter(function (id) { return id && !/_cerror$/.test(id); });
      if (ids.length) x.setAttribute("aria-describedby", ids.join(" ")); else x.removeAttribute("aria-describedby");
    });
  }
  function setError(control, message) {
    clearError(control);
    if (!message) return;
    var box = fieldBox(control);
    var group = groupOf(control);
    var id = (group[0].name || group[0].id || "field").replace(/[^\w-]/g, "_") + "_cerror";
    var ul = document.createElement("ul");
    ul.className = "errorlist";
    ul.id = id;
    var li = document.createElement("li");
    li.textContent = message;
    ul.appendChild(li);
    box.classList.add("has-error");
    box.appendChild(ul);
    group.forEach(function (x) {
      x.setAttribute("aria-invalid", "true");
      var ids = (x.getAttribute("aria-describedby") || "").split(/\s+/).filter(Boolean);
      ids.push(id);
      x.setAttribute("aria-describedby", ids.join(" "));
    });
  }
  function validateScope(scope, custom) {
    var first = null;
    var seen = {};
    all("input, select, textarea", scope).forEach(function (c) {
      if (skipControl(c)) return;
      if (c.type === "radio") {
        if (seen[c.name]) return;
        seen[c.name] = true;
      }
      var message = controlMessage(c) || (custom ? custom(c) || "" : "");
      setError(c, message);
      if (message && !first) first = c;
    });
    return first;
  }
  function focusControl(control) {
    if (!control) return;
    // Yopiq <details> ichida bo'lsa — ochiladi
    for (var d = control.closest("details"); d; d = d.parentNode.closest ? d.parentNode.closest("details") : null) d.open = true;
    var group = groupOf(control);
    var target = group.filter(function (x) { return x.checked; })[0] || group[0];
    var box = fieldBox(control) || control;
    // Maydon (yorlig'i bilan) ekran o'rtasida — yopishqoq sarlavha, xato toasti va pastki panel ostida qolmaydi;
    // ekrandan baland maydon — yuqoridan (.field scroll-margin-top + html scroll-padding-top)
    // Darhol (smooth emas): fokusdan keyin pwa.js revealFocused maydon hali ko'rinmasa sahifani o'zi surib, silliq
    // aylantirishni to'xtatib qo'yardi — yorliq sarlavha ostida qolardi
    var tall = box.getBoundingClientRect().height > window.innerHeight * 0.5;
    box.scrollIntoView({ block: tall ? "start" : "center", behavior: "auto" });
    try { target.focus({ preventScroll: true }); } catch (e) { target.focus(); }
  }
  window.zapForm = { validate: validateScope, setError: setError, clearError: clearError, focus: focusControl, message: controlMessage };

  // Yozish/tanlash bilan xato tozalanadi (maydon endi to'g'ri bo'lsa); server xatosi ham
  function revalidate(e) {
    var c = e.target;
    if (!c || !c.closest || skipControl(c)) return;
    var box = c.closest(".has-error") || (c.getAttribute("aria-invalid") === "true" ? c : null);
    if (!box) return;
    if (!controlMessage(c)) clearError(c);
  }
  document.addEventListener("input", revalidate);
  document.addEventListener("change", revalidate);

  document.addEventListener("submit", function (e) {
    var form = e.target;
    if (!form || !form.hasAttribute || !form.hasAttribute("data-validate")) return;
    var first = validateScope(form);
    if (!first) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    focusControl(first);
    if (form.hasAttribute("data-validate-toast")) window.zapToast(i18n("form-errors", "Please correct the errors in the form."), "error");
  }, true);

  // ---------------------------------------------------------------- Segment indikatori
  function segmentsRefresh(scope) {
    all(".segmented", scope).forEach(function (seg) {
      var ind = seg.querySelector(".segmented-indicator");
      if (!ind) {
        ind = document.createElement("span");
        ind.className = "segmented-indicator";
        ind.setAttribute("aria-hidden", "true");
        seg.insertBefore(ind, seg.firstChild);
        seg.classList.add("has-indicator");
        ind.style.transition = "none";
      }
      var checked = seg.querySelector("input:checked");
      var active = checked ? checked.closest("label") : seg.querySelector("button[aria-pressed='true'], a[aria-current]");
      if (!active) { ind.style.opacity = "0"; return; }
      ind.style.opacity = "1";
      ind.style.width = active.offsetWidth + "px";
      ind.style.transform = "translateX(" + active.offsetLeft + "px)";
      if (ind.style.transition === "none") { void ind.offsetWidth; ind.style.transition = ""; }
    });
  }
  document.addEventListener("change", function (e) {
    var seg = e.target && e.target.closest && e.target.closest(".segmented");
    if (seg) segmentsRefresh(seg.parentNode);
  });
  document.addEventListener("click", function (e) {
    var btn = e.target.closest && e.target.closest(".segmented > button[aria-pressed]");
    if (!btn || btn.hasAttribute("data-theme-set")) {
      if (btn) window.setTimeout(function () { segmentsRefresh(btn.parentNode.parentNode); }, 0);
      return;
    }
    all("button[aria-pressed]", btn.parentNode).forEach(function (b) { b.setAttribute("aria-pressed", b === btn ? "true" : "false"); });
    segmentsRefresh(btn.parentNode.parentNode);
  });
  window.addEventListener("resize", function () { segmentsRefresh(); });
  // Radio JS bilan tanlansa (masalan, menejer AI yordamchisi shaklni to'ldirganda) — indikatorni yangilash
  window.zapSegmentsRefresh = function (scope) { segmentsRefresh(scope); };

  // ---------------------------------------------------------------- Hisoblagich (count-up), narx "tiq"i
  function countUp(el) {
    var text = el.textContent;
    var target = parseInt(text.replace(/[^\d]/g, ""), 10);
    if (!target || reduceMotion.matches || el.getAttribute("data-counted")) return;
    el.setAttribute("data-counted", "1");
    var sep = /\d[\s\u00a0\u202f]\d/.test(text) ? (text.match(/\d([\s\u00a0\u202f])\d/) || [, "\u202f"])[1] : "";
    var prefix = text.slice(0, text.search(/\d/));
    var suffix = text.slice(text.search(/\d[^\d]*$/) + 1);
    function fmt(n) {
      var s = String(n);
      return prefix + (sep ? s.replace(/\B(?=(\d{3})+(?!\d))/g, sep) : s) + suffix;
    }
    var start = null, duration = 640;
    function frame(t) {
      if (start === null) start = t;
      var p = Math.min(1, (t - start) / duration);
      var eased = 1 - Math.pow(1 - p, 3);
      el.textContent = fmt(Math.round(target * eased));
      if (p < 1) window.requestAnimationFrame(frame); else el.textContent = text;
    }
    el.textContent = fmt(0);
    window.requestAnimationFrame(frame);
  }
  window.zapTick = function (el) {
    if (!el || reduceMotion.matches) return;
    el.classList.remove("is-ticking");
    void el.offsetWidth;
    el.classList.add("is-ticking");
  };
  function observeTicks(scope) {
    if (!window.MutationObserver) return;
    all("[data-tick]", scope).forEach(function (el) {
      if (el.getAttribute("data-tick-bound")) return;
      el.setAttribute("data-tick-bound", "1");
      var last = el.textContent;
      new MutationObserver(function () {
        if (el.textContent !== last) { last = el.textContent; window.zapTick(el); }
      }).observe(el, { childList: true, characterData: true, subtree: true });
    });
  }

  // ---------------------------------------------------------------- Navbat bilan chiqish, chizilish
  function stagger(scope) {
    all(".stagger-in", scope).forEach(function (list) {
      Array.prototype.forEach.call(list.children, function (child, i) { child.style.setProperty("--i", i); });
    });
    all(".timeline[data-animate], .chart-bars, .chart-columns", scope).forEach(function (list) {
      Array.prototype.forEach.call(list.children, function (child, i) { child.style.setProperty("--i", i); });
      list.classList.add("is-animated");
    });
    all("[data-count-up]", scope).forEach(countUp);
  }

  // ---------------------------------------------------------------- Tugma: "yuklanmoqda"
  document.addEventListener("submit", function (e) {
    var form = e.target;
    var btn = e.submitter;
    if (!btn || !btn.classList || !btn.classList.contains("btn")) return;
    if (form.hasAttribute("data-no-loading") || form.getAttribute("target") || (form.getAttribute("method") || "get").toLowerCase() !== "post") return;
    window.setTimeout(function () {
      if (e.defaultPrevented) return; // HTMX, mijoz tekshiruvi va h.k.
      btn.classList.add("is-loading");
      btn.setAttribute("aria-busy", "true");
    }, 0);
  });
  window.addEventListener("pageshow", function (e) {
    all(".btn.is-loading").forEach(function (b) { b.classList.remove("is-loading"); b.removeAttribute("aria-busy"); });
    // Ikki marta yuborishdan himoya o'chirgan tugmalar (data-locked) — faqat bfcache'dan qaytganda qayta yoqiladi.
    // Server shablonda o'chirib bergan tugmalarga (data-locked yo'q) tegilmaydi.
    if (!e.persisted) return;
    all("button[data-locked]").forEach(function (b) { b.disabled = false; b.removeAttribute("data-locked"); });
  });

  // ---------------------------------------------------------------- Oflayn banner
  function updateOnline() {
    var offline = navigator.onLine === false;
    all("[data-offline-banner]").forEach(function (b) { b.hidden = !offline; });
    root.classList.toggle("is-offline", offline);
  }
  window.addEventListener("online", updateOnline);
  window.addEventListener("offline", updateOnline);

  // ---------------------------------------------------------------- OTP (6 katak → bitta maydon)
  function bindOtp(box) {
    if (box.getAttribute("data-otp-bound")) return;
    box.setAttribute("data-otp-bound", "1");
    var cells = all("input", box);
    var target = document.getElementById(box.getAttribute("data-otp"));
    function sync() { if (target) target.value = cells.map(function (c) { return c.value; }).join(""); }
    function fill(from, digits) {
      for (var i = 0; i < digits.length && from + i < cells.length; i++) cells[from + i].value = digits[i];
      var next = cells[Math.min(from + digits.length, cells.length - 1)];
      next.focus();
      sync();
      if (target && target.value.length === cells.length) target.dispatchEvent(new Event("change", { bubbles: true }));
    }
    cells.forEach(function (cell, i) {
      cell.addEventListener("input", function () {
        var digits = cell.value.replace(/\D/g, "");
        cell.value = "";
        if (digits) fill(i, digits); else sync();
      });
      cell.addEventListener("keydown", function (e) {
        if (e.key === "Backspace" && !cell.value && i > 0) { cells[i - 1].value = ""; cells[i - 1].focus(); sync(); e.preventDefault(); }
        else if (e.key === "ArrowLeft" && i > 0) cells[i - 1].focus();
        else if (e.key === "ArrowRight" && i < cells.length - 1) cells[i + 1].focus();
      });
      cell.addEventListener("paste", function (e) {
        var text = (e.clipboardData || window.clipboardData).getData("text").replace(/\D/g, "");
        if (text) { e.preventDefault(); fill(0, text.slice(0, cells.length)); }
      });
    });
  }

  // ---------------------------------------------------------------- Miqdor tugmalari
  document.addEventListener("click", function (e) {
    var btn = e.target.closest && e.target.closest(".qty-stepper [data-step]");
    if (!btn) return;
    var input = btn.closest(".qty-stepper").querySelector("input");
    if (!input) return;
    var min = input.min !== "" ? Number(input.min) : 1;
    var max = input.max !== "" ? Number(input.max) : Infinity;
    var value = Math.min(max, Math.max(min, (Number(input.value) || 0) + Number(btn.getAttribute("data-step"))));
    input.value = value;
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.dispatchEvent(new Event("change", { bubbles: true }));
    updateQty(btn.closest(".qty-stepper"));
  });
  function updateQty(box) {
    var input = box.querySelector("input");
    if (!input) return;
    var min = input.min !== "" ? Number(input.min) : 1;
    var max = input.max !== "" ? Number(input.max) : Infinity;
    all("[data-step]", box).forEach(function (b) {
      var step = Number(b.getAttribute("data-step"));
      b.disabled = step < 0 ? Number(input.value) <= min : Number(input.value) >= max;
    });
  }

  // ---------------------------------------------------------------- Rasm oldindan ko'rish (.upload[data-upload])
  function bindUpload(box) {
    if (box.getAttribute("data-upload-bound")) return;
    box.setAttribute("data-upload-bound", "1");
    var input = box.querySelector("input[type=file]");
    if (!input) return;
    var add = input.closest(".upload-add");
    var removeLabel = box.getAttribute("data-i18n-remove") || "Remove";
    var urls = [];
    function render() {
      urls.forEach(function (u) { URL.revokeObjectURL(u); });
      urls = [];
      all(".upload-thumb", box).forEach(function (t) { t.parentNode.removeChild(t); });
      Array.prototype.forEach.call(input.files || [], function (file, index) {
        if (!/^image\//.test(file.type)) return;
        var url = URL.createObjectURL(file);
        urls.push(url);
        var thumb = document.createElement("div");
        thumb.className = "upload-thumb";
        var img = document.createElement("img");
        img.src = url; img.alt = file.name; img.width = 88; img.height = 88;
        var rm = document.createElement("button");
        rm.type = "button"; rm.className = "upload-remove"; rm.setAttribute("aria-label", removeLabel + ": " + file.name);
        var sprite = spriteUrl();
        rm.innerHTML = sprite ? '<svg class="icon" aria-hidden="true" focusable="false"><use href="' + sprite + '#x"></use></svg>' : "×";
        rm.addEventListener("click", function () {
          if (typeof DataTransfer === "function") {
            var dt = new DataTransfer();
            Array.prototype.forEach.call(input.files, function (f, i) { if (i !== index) dt.items.add(f); });
            input.files = dt.files;
          } else {
            input.value = "";
          }
          input.dispatchEvent(new Event("change", { bubbles: true }));
          if (add) add.focus && input.focus();
        });
        thumb.appendChild(img);
        thumb.appendChild(rm);
        box.insertBefore(thumb, add || null);
      });
      if (add && !input.multiple) add.hidden = !!(input.files && input.files.length);
    }
    input.addEventListener("change", render);
  }

  // ---------------------------------------------------------------- Ishga tushirish
  function init(scope) {
    all("dialog.sheet", scope).forEach(bindSheet);
    all(".toast", scope).forEach(armToast);
    all("[data-otp]", scope).forEach(bindOtp);
    all(".qty-stepper", scope).forEach(updateQty);
    all(".upload[data-upload]", scope).forEach(bindUpload);
    all("form[data-validate]", scope).forEach(function (f) { f.noValidate = true; });
    observeTicks(scope);
    stagger(scope);
    segmentsRefresh(scope);
  }
  function boot() {
    syncThemeControls();
    updateOnline();
    init(document);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
  // HTMX bilan kelgan yangi kontent
  document.addEventListener("htmx:load", function (e) { if (e.target && e.target.querySelectorAll) init(e.target); });
  // bfcache: sahifaga qaytilganda ochiq varaq yopiq bo'lsin
  window.addEventListener("pageshow", function (e) {
    if (e.persisted) all("dialog.sheet[open]").forEach(finishClose);
  });
})();
