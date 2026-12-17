/* autozapchast.uz — WCAG kontrast yordamchisi va Telegram mavzusini tokenlarga moslash (brauzerda window.zapContrast, Node'da module.exports).
   Telegram Mini App ranglarini dizayn tokenlariga moslashda ishlatiladi (tgapp.js): Telegram rangi bizning sirtlarimizda
   AA talabiga (matn 4.5:1, UI elementi 3:1) javob bermasa — token qiymati, u ham bermasa — yorqinligi to'g'rilangan rang.
   Test: node scripts/contrast_test.mjs */
(function (global) {
  "use strict";

  var HEX_RE = /^#([0-9a-f]{3}|[0-9a-f]{6})$/i;
  var RGB_RE = /^rgba?\(\s*(\d+(?:\.\d+)?)[\s,]+(\d+(?:\.\d+)?)[\s,]+(\d+(?:\.\d+)?)(?:[\s,/]+(\d*\.?\d+%?))?\s*\)$/i;

  // "#abc", "#aabbcc", "rgb(…)", "rgba(…)" → {r,g,b,a} (0–255, a 0–1) yoki null
  function parse(value) {
    if (!value) return null;
    var s = String(value).trim();
    var m = HEX_RE.exec(s);
    if (m) {
      var h = m[1];
      if (h.length === 3) h = h[0] + h[0] + h[1] + h[1] + h[2] + h[2];
      return { r: parseInt(h.slice(0, 2), 16), g: parseInt(h.slice(2, 4), 16), b: parseInt(h.slice(4, 6), 16), a: 1 };
    }
    m = RGB_RE.exec(s);
    if (m) {
      var a = m[4] === undefined ? 1 : (m[4].slice(-1) === "%" ? parseFloat(m[4]) / 100 : parseFloat(m[4]));
      return { r: +m[1], g: +m[2], b: +m[3], a: isNaN(a) ? 1 : a };
    }
    return null;
  }

  function toHex(c) {
    function part(v) { var x = Math.max(0, Math.min(255, Math.round(v))).toString(16); return x.length < 2 ? "0" + x : x; }
    return "#" + part(c.r) + part(c.g) + part(c.b);
  }

  // Yarim shaffof rangni fon ustiga qo'yish (masalan, rgba chiziq yoki glass fon)
  function over(fg, bg) {
    if (fg.a >= 1) return fg;
    return { r: fg.r * fg.a + bg.r * (1 - fg.a), g: fg.g * fg.a + bg.g * (1 - fg.a), b: fg.b * fg.a + bg.b * (1 - fg.a), a: 1 };
  }

  function luminance(c) {
    function ch(v) { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }
    return 0.2126 * ch(c.r) + 0.7152 * ch(c.g) + 0.0722 * ch(c.b);
  }

  // WCAG 2.x kontrast nisbati (1–21). Noto'g'ri rang — 0
  function ratio(a, b) {
    var x = typeof a === "string" ? parse(a) : a;
    var y = typeof b === "string" ? parse(b) : b;
    if (!x || !y) return 0;
    if (y.a < 1) y = over(y, { r: 255, g: 255, b: 255, a: 1 });
    if (x.a < 1) x = over(x, y);
    var l1 = luminance(x), l2 = luminance(y);
    return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
  }

  // Bir nechta fon ichidagi eng past kontrast
  function minRatio(color, backgrounds) {
    var min = Infinity;
    (backgrounds || []).forEach(function (bg) {
      var r = ratio(color, bg);
      if (r && r < min) min = r;
    });
    return min === Infinity ? 0 : min;
  }

  function passes(color, backgrounds, target) {
    return !!parse(color) && minRatio(color, backgrounds) >= target;
  }

  // Rangni oq yoki qoraga qarab bosqichma-bosqich surish (tus saqlanadi) — barcha fonlarda target ga yetguncha.
  // Yo'nalish: fonlar o'rtacha yorqinligidan uzoqlashadigan tomon. Yetmasa — null
  function adjust(color, backgrounds, target) {
    var c = parse(color);
    if (!c) return null;
    if (passes(color, backgrounds, target)) return toHex(c);
    var bgs = (backgrounds || []).map(parse).filter(Boolean);
    if (!bgs.length) return null;
    var avg = bgs.reduce(function (s, b) { return s + luminance(b); }, 0) / bgs.length;
    var towards = avg > 0.18 ? { r: 0, g: 0, b: 0 } : { r: 255, g: 255, b: 255 };
    for (var step = 1; step <= 20; step++) {
      var t = step / 20;
      var next = { r: c.r + (towards.r - c.r) * t, g: c.g + (towards.g - c.g) * t, b: c.b + (towards.b - c.b) * t, a: 1 };
      var hex = toHex(next);
      if (passes(hex, backgrounds, target)) return hex;
    }
    return null;
  }

  // Asosiy funksiya: birinchi o'tgan nomzod (Telegram rangi → token); hech biri o'tmasa — tokenning to'g'rilangani,
  // u ham bo'lmasa — oxirgi nomzodning to'g'rilangani yoki null
  function pick(candidates, backgrounds, target) {
    var list = (candidates || []).filter(function (c) { return !!parse(c); });
    for (var i = 0; i < list.length; i++) {
      if (passes(list[i], backgrounds, target)) return list[i];
    }
    for (var j = list.length - 1; j >= 0; j--) {
      var fixed = adjust(list[j], backgrounds, target);
      if (fixed) return fixed;
    }
    return null;
  }

  // --- Telegram Mini App mavzusi -----------------------------------------------------------
  var THEME_KEYS = [
    "--color-bg", "--color-input-bg", "--color-surface", "--color-glass", "--color-surface-2", "--color-border",
    "--color-text", "--color-text-muted", "--color-link", "--color-accent", "--color-accent-contrast",
    "--color-accent-text", "--color-price", "--color-success-text", "--color-warning-text", "--color-danger-text",
    "--color-info-text", "--color-neutral-text"
  ];
  // Matn rollari: [token, Telegram rangi (bo'lsa)]
  var TEXT_ROLES = [
    ["--color-text-muted", ["subtitle_text_color", "hint_color"]],
    ["--color-link", ["link_color"]],
    ["--color-danger-text", ["destructive_text_color"]],
    ["--color-accent-text", []],
    ["--color-price", []],
    ["--color-success-text", []],
    ["--color-warning-text", []],
    ["--color-info-text", []],
    ["--color-neutral-text", []]
  ];

  // Telegram themeParams → { "--token": rang } (faqat o'zgaradigan tokenlar). tokens(name) — mavzu tokenining qiymati
  function telegramTheme(tp, tokens) {
    var C = api;
    tp = tp || {};
    function tg(name) { var v = tp[name]; return v && parse(v) ? String(v).trim() : null; }
    var out = {};
    var surfaces = {
      "--color-bg": tg("secondary_bg_color") || tg("bg_color"),
      "--color-input-bg": tg("bg_color"),
      "--color-surface": tg("section_bg_color") || tg("bg_color"),
      "--color-glass": tg("section_bg_color") || tg("bg_color"),
      "--color-surface-2": tg("secondary_bg_color")
    };
    function backgrounds(map) {
      var bg = map["--color-bg"] || tokens("--color-bg");
      return ["--color-bg", "--color-input-bg", "--color-surface", "--color-surface-2", "--color-surface-3"]
        .map(function (k) { return map[k] || tokens(k); })
        .concat([map["--color-glass"] || C.toHex(C.over(C.parse(tokens("--color-glass")) || C.parse(bg), C.parse(bg)))])
        .filter(function (c) { return !!C.parse(c); });
    }
    var bgs = backgrounds(surfaces);
    var text = C.pick([tg("text_color"), tokens("--color-text")], bgs, C.TEXT);
    if (!text) {
      // Telegram sirtlarida asosiy matn o'qilmaydi (g'alati mavzu) — sirtlar ham tokenlardan
      surfaces = {};
      bgs = backgrounds(surfaces);
      text = C.pick([tg("text_color"), tokens("--color-text")], bgs, C.TEXT);
    }
    Object.keys(surfaces).forEach(function (k) { if (surfaces[k]) out[k] = surfaces[k]; });
    if (surfaces["--color-bg"] && tg("section_separator_color")) out["--color-border"] = tg("section_separator_color");
    if (text) out["--color-text"] = text;
    TEXT_ROLES.forEach(function (role) {
      var token = tokens(role[0]);
      var own = null;
      role[1].forEach(function (name) { if (!own) own = tg(name); });
      var value = C.pick([own, token], bgs, C.TEXT);
      if (value && value !== token) out[role[0]] = value;
    });
    // Ko'k tanlov (chip, segment): fon sirtlarda ≥3:1, ustidagi matn ≥4.5:1
    var btn = tg("button_color"), btnText = tg("button_text_color");
    if (btn && btnText && C.ratio(btnText, btn) >= C.TEXT && C.minRatio(btn, bgs) >= C.UI) {
      out["--color-accent"] = btn;
      out["--color-accent-contrast"] = btnText;
    } else {
      var accent = C.pick([tokens("--color-accent")], bgs, C.UI);
      if (accent && accent !== tokens("--color-accent")) out["--color-accent"] = accent;
      var onAccent = C.pick([tokens("--color-accent-contrast"), "#0B1426", "#FFFFFF"], [accent || tokens("--color-accent")], C.TEXT);
      if (onAccent && onAccent !== tokens("--color-accent-contrast")) out["--color-accent-contrast"] = onAccent;
    }
    return out;
  }

  var api = { parse: parse, toHex: toHex, over: over, ratio: ratio, minRatio: minRatio, passes: passes, adjust: adjust, pick: pick,
    TEXT: 4.5, UI: 3, THEME_KEYS: THEME_KEYS, telegramTheme: telegramTheme };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else global.zapContrast = api;
})(typeof window !== "undefined" ? window : this);
