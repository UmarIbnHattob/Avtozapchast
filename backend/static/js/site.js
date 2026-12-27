/* autozapchast.uz — sayt skriptlari (progressive enhancement: JS o'chiq bo'lsa ham shakllar ishlaydi). */
(function () {
  "use strict";

  var GARAGE_KEY = "zap.garage.v1";
  var body = document.body;
  var loggedIn = body.getAttribute("data-logged-in") === "1";

  // --- Garaj (localStorage, try/catch bilan: maxfiy rejimda yoki taqiqlanganda xato bermasin) ---
  function readGarage() {
    try {
      var raw = window.localStorage.getItem(GARAGE_KEY);
      var data = raw ? JSON.parse(raw) : null;
      if (!data || !Array.isArray(data.vehicles)) return { vehicles: [], active: null };
      return data;
    } catch (e) {
      return { vehicles: [], active: null };
    }
  }
  function writeGarage(data) {
    try { window.localStorage.setItem(GARAGE_KEY, JSON.stringify(data)); return true; } catch (e) { return false; }
  }
  function clearGarage() {
    try { window.localStorage.removeItem(GARAGE_KEY); } catch (e) { /* e'tiborsiz */ }
  }
  function activeVehicle(data) {
    data = data || readGarage();
    for (var i = 0; i < data.vehicles.length; i++) {
      if (String(data.vehicles[i].id) === String(data.active)) return data.vehicles[i];
    }
    return null;
  }
  function vehicleTitle(v) {
    if (!v) return "";
    if (v.title) return v.title;
    var parts = [v.makeName, v.modelName, v.year].filter(Boolean);
    return parts.join(" ") || v.vin || "";
  }
  function serverGarage() {
    var el = document.getElementById("server-garage");
    if (!el) return [];
    try { return JSON.parse(el.textContent) || []; } catch (e) { return []; }
  }

  // --- Garaj chipi (qidiruv varag'i, katalog va h.k.; ro'yxatdan o'tmagan mijoz — brauzer garajidan) ---
  function renderChip() {
    var v = activeVehicle();
    document.querySelectorAll("[data-garage-chip]").forEach(function (chip) {
      if (chip.getAttribute("data-server") === "1") return;
      var text = chip.querySelector(".chip-text");
      if (v) {
        text.textContent = vehicleTitle(v);
        chip.classList.add("is-active");
      } else {
        text.textContent = body.getAttribute("data-i18n-choose-vehicle") || text.textContent;
        chip.classList.remove("is-active");
      }
    });
  }

  // --- Katalog: brauzer garajidagi avtomobil bo'yicha filtr ---
  function catalogRedirect() {
    if (loggedIn || !body.hasAttribute("data-catalog-page") || body.hasAttribute("data-no-garage-redirect")) return;
    var v = activeVehicle();
    if (!v || !v.make) return;
    var url = new URL(window.location.href);
    if (url.searchParams.has("make") || url.searchParams.has("all")) return;
    url.searchParams.set("make", v.make);
    if (v.model) url.searchParams.set("model", v.model);
    if (v.year) url.searchParams.set("year", v.year);
    url.searchParams.set("garage", "1");
    url.searchParams.delete("page");
    window.location.replace(url.toString());
  }

  // --- Kirgandan keyin brauzer garajini serverga ko'chirish ---
  function syncGarage() {
    if (!loggedIn) return;
    var data = readGarage();
    // Server avval rad etgan yozuvlar har sahifada qayta yuborilmaydi
    data = { vehicles: data.vehicles.filter(function (v) { return !v.syncRejected; }), active: data.active };
    if (!data.vehicles.length) return;
    var url = body.getAttribute("data-garage-sync-url");
    var token = document.querySelector('meta[name="csrf-token"]');
    fetch(url, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRFToken": token ? token.content : "" },
      body: JSON.stringify(data)
    }).then(function (r) { return r.ok ? r.json() : null; }).then(function (res) {
      if (res && res.ok) {
        // Faqat server saqlagan yozuvlar o'chiriladi; qabul qilinmaganlari brauzerda qoladi
        var stored = (res.stored || []).map(String);
        var rest = readGarage();
        rest.vehicles = rest.vehicles.filter(function (v) { return stored.indexOf(String(v.id)) === -1; });
        rest.vehicles.forEach(function (v) { v.syncRejected = true; });
        if (!rest.vehicles.length) {
          clearGarage();
        } else {
          if (stored.indexOf(String(rest.active)) !== -1) rest.active = null;
          writeGarage(rest);
        }
        if (res.added > 0 && !document.querySelector("[data-request-form]")) window.location.reload();
      }
    }).catch(function () { /* keyingi safar qayta urinadi */ });
  }

  // --- Garaj sahifasi (ro'yxatdan o'tmagan mijoz) ---
  function initLocalGarage() {
    var list = document.querySelector("[data-local-garage-list]");
    var form = document.querySelector("[data-local-garage-form]");
    if (!list && !form) return;

    function icon(name, size) {
      var use = document.querySelector("svg use[href*='icons.svg']");
      var sprite = use ? use.getAttribute("href").split("#")[0] : "";
      size = size || 20;
      return sprite ? '<svg class="icon' + (size !== 20 ? " icon-" + size : "") + '" width="' + size + '" height="' + size + '" aria-hidden="true" focusable="false"><use href="' + sprite + "#" + name + '"></use></svg>' : "";
    }
    function render() {
      if (!list) return;
      var data = readGarage();
      list.innerHTML = "";
      var clear = document.querySelector("[data-local-garage-clear]");
      if (clear) clear.hidden = !data.vehicles.length;
      var add = document.querySelector(".garage-add");
      if (add && !data.vehicles.length) add.open = true;
      if (!data.vehicles.length) {
        var li = document.createElement("li");
        li.className = "empty-state";
        li.innerHTML = '<span class="empty-state-icon" aria-hidden="true">' + icon("car", 24) + '</span><p class="empty-state-title"></p>';
        li.querySelector(".empty-state-title").textContent = list.getAttribute("data-i18n-empty");
        list.appendChild(li);
        return;
      }
      data.vehicles.forEach(function (v) {
        var isActive = String(v.id) === String(data.active);
        var row = document.createElement("li");
        row.className = "vehicle-card" + (isActive ? " is-selected" : "");
        var head = document.createElement("div");
        head.className = "vehicle-card-head";
        head.innerHTML = '<span class="vehicle-card-icon" aria-hidden="true">' + icon("car", 24) + '</span><div class="vehicle-card-id"><h2 class="vehicle-card-title"></h2></div>';
        head.querySelector(".vehicle-card-title").textContent = vehicleTitle(v);
        if (v.vin) {
          var vin = document.createElement("p");
          vin.className = "vehicle-card-vin vin";
          vin.textContent = v.vin;
          head.querySelector(".vehicle-card-id").appendChild(vin);
        }
        if (isActive) {
          var badge = document.createElement("span");
          badge.className = "badge badge-soft-info";
          badge.innerHTML = icon("check", 16);
          badge.appendChild(document.createTextNode(list.getAttribute("data-i18n-selected")));
          head.appendChild(badge);
        }
        var actions = document.createElement("div");
        actions.className = "vehicle-card-actions";
        var params = new URLSearchParams();
        if (v.vin) params.set("vin", v.vin);
        if (v.make) params.set("make", v.make);
        if (v.model) params.set("model", v.model);
        if (v.year) params.set("year", v.year);
        var req = document.createElement("a");
        req.href = list.getAttribute("data-inquiry-url") + "?" + params.toString();
        if (isActive) {
          req.className = "btn btn-primary";
          req.innerHTML = icon("plus");
          req.appendChild(document.createTextNode(list.getAttribute("data-i18n-request")));
          actions.appendChild(req);
          var cat = document.createElement("a");
          cat.className = "btn btn-secondary";
          cat.href = list.getAttribute("data-catalog-url");
          cat.innerHTML = icon("layout-grid");
          cat.appendChild(document.createTextNode(list.getAttribute("data-i18n-catalog")));
          actions.appendChild(cat);
        } else {
          var sel = document.createElement("button");
          sel.type = "button";
          sel.className = "btn btn-secondary";
          sel.innerHTML = icon("check");
          sel.appendChild(document.createTextNode(list.getAttribute("data-i18n-select")));
          sel.addEventListener("click", function () {
            var d = readGarage(); d.active = v.id; writeGarage(d); render(); renderChip();
          });
          actions.appendChild(sel);
          req.className = "btn btn-ghost";
          req.textContent = list.getAttribute("data-i18n-request");
          actions.appendChild(req);
        }
        var del = document.createElement("button");
        del.type = "button";
        del.className = "icon-btn vehicle-card-delete";
        del.setAttribute("aria-label", list.getAttribute("data-i18n-remove") + ": " + vehicleTitle(v));
        del.innerHTML = icon("trash-2");
        del.addEventListener("click", function () {
          var d = readGarage();
          d.vehicles = d.vehicles.filter(function (x) { return String(x.id) !== String(v.id); });
          if (String(d.active) === String(v.id)) d.active = d.vehicles.length ? d.vehicles[0].id : null;
          writeGarage(d); render(); renderChip();
        });
        actions.appendChild(del);
        row.appendChild(head);
        row.appendChild(actions);
        list.appendChild(row);
      });
    }

    var clearBtn = document.querySelector("[data-local-garage-clear]");
    if (clearBtn) {
      clearBtn.addEventListener("click", function () {
        var d = readGarage(); d.active = null; writeGarage(d); render(); renderChip();
      });
    }

    if (form) {
      form.addEventListener("submit", function (e) {
        e.preventDefault();
        var make = form.querySelector("[name=make]");
        var model = form.querySelector("[name=model]");
        var year = form.querySelector("[name=year]");
        var vin = form.querySelector("[name=vin]");
        var title = form.querySelector("[name=title]");
        // Majburiy maydonlar, yil va VIN — ui.js zapForm (form[data-validate], maydon ostida xato) shu ishlovchidan oldin
        if (window.zapForm && window.zapForm.validate(form)) return;
        var v = {
          id: Date.now(),
          make: parseInt(make.value, 10),
          makeName: make.options[make.selectedIndex].text,
          model: model.value ? parseInt(model.value, 10) : null,
          modelName: model.value ? model.options[model.selectedIndex].text.replace(/\s*\(.*\)$/, "") : "",
          year: year.value ? parseInt(year.value, 10) : null,
          vin: (vin.value || "").toUpperCase().replace(/\s+/g, ""),
          title: (title.value || "").trim(),
          custom: !!(title.value || "").trim()
        };
        var d = readGarage();
        if (d.vehicles.length >= 20) d.vehicles.shift();
        d.vehicles.push(v);
        d.active = v.id;
        if (!writeGarage(d)) { alert("localStorage unavailable"); return; }
        form.reset();
        var addBox = form.closest("details");
        if (addBox) addBox.open = false;
        render(); renderChip();
        if (list) list.scrollIntoView({ behavior: "smooth", block: "nearest" });
      });
    }
    render();
  }

  // --- Mijoz turi: ustaxona nomi maydoni ---
  function initWorkshopToggle(root) {
    var radios = root.querySelectorAll("input[name=customer_type]");
    var field = root.querySelector(".workshop-field");
    if (!radios.length || !field) return;
    function update() {
      var checked = root.querySelector("input[name=customer_type]:checked");
      field.hidden = !(checked && checked.value === "workshop");
    }
    radios.forEach(function (r) { r.addEventListener("change", update); });
    update();
  }

  // --- So'rov shakli (bitta sahifa): garajdan tanlash; texpasport rasmi biriktirilsa avtomobil matni shart emas ---
  // Maydon xatolari va "yuborilmoqda" holati — ui.js (data-validate)
  function initRequestForm() {
    var form = document.querySelector("[data-request-form]");
    if (!form) return;
    var vehicle = form.querySelector("[name=vehicle]");
    var photo = form.querySelector("[name=registration_photo]");
    if (photo) photo.addEventListener("change", function () {
      var has = !!(photo.files && photo.files.length);
      vehicle.toggleAttribute("data-required", !has);
      if (has && window.zapForm) window.zapForm.clearError(vehicle);
    });

    var pick = form.querySelector("[data-garage-pick]");
    var vehicles = loggedIn ? serverGarage() : readGarage().vehicles;
    if (pick && vehicles.length) {
      pick.hidden = false;
      vehicles.forEach(function (v) {
        var b = document.createElement("button");
        b.type = "button";
        b.className = "chip";
        b.textContent = vehicleTitle(v);
        b.addEventListener("click", function () {
          var name = [v.makeName, v.modelName, v.year].filter(Boolean).join(" ");
          vehicle.value = [name, v.vin].filter(Boolean).join(" ");
          pick.querySelectorAll("button").forEach(function (x) { x.setAttribute("aria-pressed", x === b ? "true" : "false"); });
          if (window.zapForm) window.zapForm.clearError(vehicle);
        });
        b.setAttribute("aria-pressed", "false");
        pick.appendChild(b);
      });
    }
  }

  // --- Variant tanlash: tovar, chet eldan olib kelish, jami va oldindan to'lov ---
  // Qoidalar serverdagi `orders.services.advance_terms` bilan bir xil (sozlamalar data-атрибутларда):
  // chegara tovar summasidan (sozlamada yoqilsa + olib kelish), foiz tovar summasidan (yoqilsa + olib kelish).
  function formatAmount(n, currency) {
    // Server (core.utils.format_amount) bilan bir xil: minglik ajratuvchi — ajralmas bo'shliq
    return String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, "\u00a0") + " " + currency;
  }
  // --- "Boshqa summa": oldindan to'lov uchun eng kam summadan jamigacha (orders/_advance_other.html) ---
  function initAdvanceOther() {
    document.querySelectorAll("[data-advance-other]").forEach(function (box) {
      var input = box.querySelector("input");
      var range = box.querySelector("[data-advance-range]");
      var form = box.closest("form");
      if (!input || !form) return;
      var currency = box.getAttribute("data-currency") || "";
      function limit(name) { return Number(box.getAttribute("data-" + name)) || 0; }
      function fill(name) {
        return (box.getAttribute(name) || "").replace("{min}", formatAmount(limit("min"), currency))
          .replace("{max}", formatAmount(limit("max"), currency));
      }
      function check() {
        var raw = input.value.trim();
        if (!raw) return "";
        var text = raw.replace(/\s+/g, "");
        if (!/^\d+$/.test(text)) return fill("data-error-number");
        if (Number(text) < limit("min")) return fill("data-error-min");
        if (Number(text) > limit("max")) return fill("data-error-max");
        return "";
      }
      function show() {
        var message = check();
        if (window.zapForm) { if (message) window.zapForm.setError(input, message); else window.zapForm.clearError(input); }
        return message;
      }
      // Tanlov o'zgarsa (options sahifasi) chegaralar yangilanadi; hali variant tanlanmagan bo'lsa — yashirin
      box.zapRefresh = function () {
        box.hidden = !limit("min");
        if (range) range.textContent = fill("data-range");
        if (input.value.trim()) show();
      };
      input.addEventListener("input", function () { if (window.zapForm) window.zapForm.clearError(input); });
      input.addEventListener("blur", function () {
        var text = input.value.replace(/\s+/g, "");
        if (/^\d+$/.test(text)) input.value = formatAmount(Number(text), "").trim();
        show();
      });
      // Yopilsa — tanlov bekor: eng kam summa to'lanadi
      box.addEventListener("toggle", function () {
        if (box.open) { input.focus({ preventScroll: true }); return; }
        input.value = "";
        if (window.zapForm) window.zapForm.clearError(input);
      });
      form.addEventListener("submit", function (e) {
        if (box.hidden || !show()) return;
        e.preventDefault();
        if (window.zapForm) window.zapForm.focus(input); else input.focus();
      });
      box.zapRefresh();
    });
  }

  function initQuoteForm() {
    var form = document.querySelector("[data-quote-form]");
    if (!form) return;
    var threshold = Number(form.getAttribute("data-threshold"));
    var low = Number(form.getAttribute("data-low"));
    var high = Number(form.getAttribute("data-high"));
    var thresholdShipping = form.getAttribute("data-threshold-shipping") === "1";
    var advanceShipping = form.getAttribute("data-advance-shipping") === "1";
    var currency = form.getAttribute("data-currency") || "";
    function setText(selector, text) {
      var node = form.querySelector(selector);
      if (node) node.textContent = text;
    }
    function update() {
      var goods = 0, shipping = 0;
      form.querySelectorAll("input[type=radio][data-goods]:checked").forEach(function (r) {
        goods += Number(r.getAttribute("data-goods")) || 0;
        shipping += Number(r.getAttribute("data-shipping")) || 0;
      });
      var percent = (goods + (thresholdShipping ? shipping : 0)) <= threshold ? low : high;
      var base = goods + (advanceShipping ? shipping : 0);
      // Serverdagi percent_of bilan bir xil: 0,5 va undan yuqori — yuqoriga
      var advance = Math.floor(base * percent / 100 + 0.5);
      setText("[data-goods-total]", formatAmount(goods, currency));
      setText("[data-shipping-total]", formatAmount(shipping, currency));
      setText("[data-total]", formatAmount(goods + shipping, currency));
      setText("[data-advance]", formatAmount(advance, currency));
      setText("[data-advance-percent]", percent);
      var other = form.querySelector("[data-advance-other]");
      if (other && other.zapRefresh) {
        other.setAttribute("data-min", advance);
        other.setAttribute("data-max", goods + shipping);
        other.zapRefresh();
      }
    }
    form.addEventListener("change", update);
    update();
    form.addEventListener("submit", function (e) {
      if (e.defaultPrevented) return; // "Boshqa summa" xatosi
      var btn = form.querySelector("button[type=submit]");
      if (btn) setTimeout(function () {
        if (btn.disabled) return;
        btn.disabled = true;
        btn.setAttribute("data-locked", "1"); // bfcache'dan qaytganda ui.js qayta yoqadi
      }, 0);
    });
  }


  // --- Qism galereyasi (catalog/part.html): scroll-snap lenta + nuqtalar/hisoblagich/kichik rasmlar, strelkalar va
  // klaviatura; rasm bosilsa to'liq ekranli ko'rish (<dialog class="lightbox">, rasmlar #part-gallery JSON dan).
  // Animatsiya faqat transform/opacity; prefers-reduced-motion da silliq aylantirishsiz.
  function initGallery() {
    var root = document.querySelector("[data-gallery]");
    if (!root) return;
    var track = root.querySelector("[data-gallery-track]");
    if (!track) return;
    var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    var slides = Array.prototype.slice.call(track.querySelectorAll(".gallery-slide"));
    var dots = root.querySelectorAll(".gallery-dots > span");
    var thumbs = root.querySelectorAll("[data-gallery-thumb]");
    var current = root.querySelector("[data-gallery-current]");
    var prev = root.querySelector("[data-gallery-prev]");
    var next = root.querySelector("[data-gallery-next]");
    var index = 0;

    function setIndex(i) {
      index = i;
      dots.forEach(function (d, k) { d.classList.toggle("is-current", k === i); });
      thumbs.forEach(function (t, k) { if (k === i) t.setAttribute("aria-current", "true"); else t.removeAttribute("aria-current"); });
      if (current) current.textContent = String(i + 1);
      if (prev) prev.disabled = i === 0;
      if (next) next.disabled = i === slides.length - 1;
    }
    function go(i, instant) {
      i = Math.max(0, Math.min(slides.length - 1, i));
      track.scrollTo({ left: slides[i].offsetLeft - track.offsetLeft, behavior: reduce || instant ? "auto" : "smooth" });
      setIndex(i);
    }
    var ticking = false;
    track.addEventListener("scroll", function () {
      if (ticking) return;
      ticking = true;
      window.requestAnimationFrame(function () {
        ticking = false;
        var i = Math.round(track.scrollLeft / Math.max(1, track.clientWidth));
        if (i !== index) setIndex(Math.max(0, Math.min(slides.length - 1, i)));
      });
    }, { passive: true });
    if (prev) prev.addEventListener("click", function () { go(index - 1); });
    if (next) next.addEventListener("click", function () { go(index + 1); });
    thumbs.forEach(function (t) {
      t.addEventListener("click", function (e) { e.preventDefault(); go(Number(t.getAttribute("data-gallery-thumb"))); });
    });
    track.addEventListener("keydown", function (e) {
      if (e.key === "ArrowLeft") { e.preventDefault(); go(index - 1); }
      else if (e.key === "ArrowRight") { e.preventDefault(); go(index + 1); }
    });
    setIndex(0);

    // To'liq ekranli ko'rish
    var dlg = document.querySelector("[data-lightbox]");
    var dataEl = document.getElementById("part-gallery");
    if (!dlg || typeof dlg.showModal !== "function" || !dataEl) return;
    var images = [];
    try { images = JSON.parse(dataEl.textContent) || []; } catch (e) { images = []; }
    if (!images.length) return;
    var lbTrack = dlg.querySelector("[data-lb-track]");
    var lbCount = dlg.querySelector("[data-lb-count]");
    var lbPrev = dlg.querySelector("[data-lb-prev]");
    var lbNext = dlg.querySelector("[data-lb-next]");
    var lbIndex = 0, built = false, opener = null;
    function build() {
      if (built) return;
      built = true;
      images.forEach(function (im, k) {
        var fig = document.createElement("figure");
        fig.className = "lightbox-slide";
        var pic = document.createElement("picture");
        if (im.large && im.large.webp) {
          var src = document.createElement("source");
          src.type = "image/webp";
          src.srcset = im.large.webp;
          pic.appendChild(src);
        }
        var img = document.createElement("img");
        img.src = (im.large && im.large.jpg) || "";
        img.alt = im.alt || "";
        if (im.large) { img.width = im.large.width; img.height = im.large.height; }
        img.decoding = "async";
        if (k > 0) img.loading = "lazy";
        pic.appendChild(img);
        fig.appendChild(pic);
        lbTrack.appendChild(fig);
      });
    }
    function lbSet(i) {
      lbIndex = i;
      if (lbCount) lbCount.textContent = (i + 1) + " / " + images.length;
      if (lbPrev) lbPrev.disabled = i === 0;
      if (lbNext) lbNext.disabled = i === images.length - 1;
    }
    function lbGo(i, instant) {
      i = Math.max(0, Math.min(images.length - 1, i));
      lbTrack.scrollTo({ left: i * lbTrack.clientWidth, behavior: reduce || instant ? "auto" : "smooth" });
      lbSet(i);
    }
    var lbTicking = false;
    lbTrack.addEventListener("scroll", function () {
      if (lbTicking) return;
      lbTicking = true;
      window.requestAnimationFrame(function () {
        lbTicking = false;
        var i = Math.round(lbTrack.scrollLeft / Math.max(1, lbTrack.clientWidth));
        if (i !== lbIndex) lbSet(Math.max(0, Math.min(images.length - 1, i)));
      });
    }, { passive: true });
    function open(i, from) {
      build();
      opener = from || null;
      dlg.classList.remove("is-closing");
      dlg.showModal();
      document.documentElement.classList.add("sheet-open");
      lbGo(i, true);
    }
    function close() {
      if (!dlg.open || dlg.classList.contains("is-closing")) return;
      dlg.classList.add("is-closing");
      window.setTimeout(function () {
        dlg.classList.remove("is-closing");
        dlg.close();
      }, reduce ? 0 : 180);
    }
    dlg.addEventListener("close", function () {
      document.documentElement.classList.remove("sheet-open");
      go(lbIndex, true); // ko'rilgan rasm sahifada ham tanlangan bo'lsin
      if (opener && opener.focus) opener.focus({ preventScroll: true });
    });
    dlg.addEventListener("cancel", function (e) { e.preventDefault(); close(); });
    dlg.addEventListener("click", function (e) {
      if (e.target.closest("[data-lb-close]")) close();
      else if (e.target.closest("[data-lb-prev]")) lbGo(lbIndex - 1);
      else if (e.target.closest("[data-lb-next]")) lbGo(lbIndex + 1);
      else if (e.target === dlg || e.target.classList.contains("lightbox-slide")) close();
    });
    dlg.addEventListener("keydown", function (e) {
      if (e.key === "ArrowLeft") { e.preventDefault(); lbGo(lbIndex - 1); }
      else if (e.key === "ArrowRight") { e.preventDefault(); lbGo(lbIndex + 1); }
    });
    // Pastga surib yopish (telefon)
    var startY = null, startX = 0;
    lbTrack.addEventListener("touchstart", function (e) { startY = e.touches[0].clientY; startX = e.touches[0].clientX; }, { passive: true });
    lbTrack.addEventListener("touchend", function (e) {
      if (startY === null) return;
      var dy = e.changedTouches[0].clientY - startY, dx = Math.abs(e.changedTouches[0].clientX - startX);
      startY = null;
      if (dy > 90 && dy > dx * 1.5) close();
    }, { passive: true });
    slides.forEach(function (slide) {
      slide.addEventListener("click", function (e) {
        if (e.metaKey || e.ctrlKey || e.shiftKey) return;
        e.preventDefault();
        open(Number(slide.getAttribute("data-index")) || 0, slide);
      });
    });
  }


  // --- Kirish: 6 xonali kod to'lmaguncha "Kirish" o'chiq; "Kodni qayta yuborish" — 60 soniyalik taymer (server ham cheklaydi)
  function initOtpForms() {
    document.querySelectorAll("[data-otp-form]").forEach(function (form) {
      var box = form.querySelector("[data-otp]");
      var target = box ? document.getElementById(box.getAttribute("data-otp")) : null;
      var btn = form.querySelector("button[type=submit]");
      if (!box || !target || !btn) return;
      function update() { btn.disabled = (target.value || "").replace(/\D/g, "").length !== 6; }
      box.addEventListener("input", function () { window.setTimeout(update, 0); });
      box.addEventListener("paste", function () { window.setTimeout(update, 0); });
      target.addEventListener("change", function () { update(); if (!btn.disabled) btn.focus(); });
      update();
    });
    var resend = document.querySelector("[data-resend]");
    if (!resend) return;
    var rbtn = resend.querySelector("[data-resend-btn]");
    var timer = resend.querySelector("[data-resend-timer]");
    var left = 60;
    function tick() {
      if (left <= 0) { rbtn.disabled = false; timer.hidden = true; return; }
      rbtn.disabled = true;
      timer.hidden = false;
      timer.textContent = "0:" + (left < 10 ? "0" : "") + left;
      left -= 1;
      window.setTimeout(tick, 1000);
    }
    tick();
  }

  // Marka tanlanmasdan (guruhlangan ro'yxatdan) model tanlansa — markani ham belgilaymiz
  document.addEventListener("change", function (e) {
    var model = e.target;
    if (!model || model.tagName !== "SELECT" || model.name !== "model" || !model.value) return;
    var form = model.closest("form");
    var make = form ? form.querySelector("select[name=make]") : null;
    var opt = model.options[model.selectedIndex];
    var group = opt ? opt.parentElement : null;
    if (!make || make.value || !group || group.tagName !== "OPTGROUP") return;
    for (var i = 0; i < make.options.length; i++) {
      if (make.options[i].text.trim() === group.label) { make.value = make.options[i].value; break; }
    }
  });

  // Mobil ekranda katalog filtrlari yopiq holda ko'rsatiladi (qismlar birinchi ko'rinsin)
  if (window.matchMedia && window.matchMedia("(max-width: 1023.98px)").matches) {
    document.querySelectorAll("details.filters[open]").forEach(function (d) { d.removeAttribute("open"); });
  }

  // --- Ichki sarlavhadagi "orqaga": shu saytdan kelingan bo'lsa — brauzer tarixi bo'yicha (to'ldirilgan forma saqlanadi)
  document.addEventListener("click", function (e) {
    var back = e.target.closest && e.target.closest("[data-back]");
    if (!back || e.metaKey || e.ctrlKey || e.shiftKey) return;
    var ref = document.referrer;
    if (ref && window.history.length > 1) {
      try {
        if (new URL(ref).origin === window.location.origin && ref !== window.location.href) { e.preventDefault(); window.history.back(); }
      } catch (err) { /* oddiy havola */ }
    }
  });

  renderChip();
  catalogRedirect();
  syncGarage();
  initLocalGarage();
  initRequestForm();
  initAdvanceOther();
  initQuoteForm();
  initGallery();
  initOtpForms();
  document.querySelectorAll("form").forEach(initWorkshopToggle);
})();
