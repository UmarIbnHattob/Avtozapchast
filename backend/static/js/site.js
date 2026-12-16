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

  // --- Sarlavhadagi garaj belgisi (ro'yxatdan o'tmagan mijoz) ---
  function renderChip() {
    var chip = document.querySelector("[data-garage-chip]");
    if (!chip || chip.getAttribute("data-server") === "1") return;
    var v = activeVehicle();
    var text = chip.querySelector(".chip-text");
    if (v) {
      text.textContent = vehicleTitle(v);
      chip.classList.add("is-active");
    } else {
      text.textContent = body.getAttribute("data-i18n-choose-vehicle") || text.textContent;
      chip.classList.remove("is-active");
    }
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
        if (res.added > 0 && !document.querySelector("[data-wizard]")) window.location.reload();
      }
    }).catch(function () { /* keyingi safar qayta urinadi */ });
  }

  // --- Garaj sahifasi (ro'yxatdan o'tmagan mijoz) ---
  function initLocalGarage() {
    var list = document.querySelector("[data-local-garage-list]");
    var form = document.querySelector("[data-local-garage-form]");
    if (!list && !form) return;

    function render() {
      if (!list) return;
      var data = readGarage();
      list.innerHTML = "";
      if (!data.vehicles.length) {
        var p = document.createElement("p");
        p.className = "muted";
        p.textContent = list.getAttribute("data-i18n-empty");
        list.appendChild(p);
        return;
      }
      data.vehicles.forEach(function (v) {
        var isActive = String(v.id) === String(data.active);
        var row = document.createElement("div");
        row.className = "vehicle-item" + (isActive ? " is-active" : "");
        var info = document.createElement("div");
        var strong = document.createElement("strong");
        strong.textContent = vehicleTitle(v);
        info.appendChild(strong);
        if (isActive) {
          var badge = document.createElement("span");
          badge.className = "badge badge-quoted";
          badge.style.marginLeft = "0.5rem";
          badge.textContent = list.getAttribute("data-i18n-selected");
          info.appendChild(badge);
        }
        if (v.vin) {
          var vin = document.createElement("div");
          vin.className = "small muted mono";
          vin.textContent = v.vin;
          info.appendChild(vin);
        }
        var actions = document.createElement("div");
        actions.className = "actions";
        if (!isActive) {
          var sel = document.createElement("button");
          sel.type = "button";
          sel.className = "btn btn-sm btn-primary";
          sel.textContent = list.getAttribute("data-i18n-select");
          sel.addEventListener("click", function () {
            var d = readGarage(); d.active = v.id; writeGarage(d); render(); renderChip();
          });
          actions.appendChild(sel);
        }
        var req = document.createElement("a");
        req.className = "btn btn-sm btn-outline";
        var params = new URLSearchParams();
        if (v.vin) params.set("vin", v.vin);
        if (v.make) params.set("make", v.make);
        if (v.model) params.set("model", v.model);
        if (v.year) params.set("year", v.year);
        req.href = list.getAttribute("data-inquiry-url") + "?" + params.toString();
        req.textContent = list.getAttribute("data-i18n-request");
        actions.appendChild(req);
        var del = document.createElement("button");
        del.type = "button";
        del.className = "btn btn-sm btn-danger";
        del.textContent = list.getAttribute("data-i18n-remove");
        del.addEventListener("click", function () {
          var d = readGarage();
          d.vehicles = d.vehicles.filter(function (x) { return String(x.id) !== String(v.id); });
          if (String(d.active) === String(v.id)) d.active = d.vehicles.length ? d.vehicles[0].id : null;
          writeGarage(d); render(); renderChip();
        });
        actions.appendChild(del);
        row.appendChild(info);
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
        if (!make.value) { make.setCustomValidity(" "); make.reportValidity(); make.setCustomValidity(""); make.focus(); return; }
        if (!year.checkValidity()) { year.reportValidity(); return; }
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

  function loadModels(makeSelect, modelSelect, makeId, modelId) {
    var base = makeSelect.getAttribute("hx-get");
    if (!base || !modelSelect) return Promise.resolve();
    var url = base + "?make=" + encodeURIComponent(makeId || "") + (modelId ? "&model=" + encodeURIComponent(modelId) : "");
    return fetch(url, { credentials: "same-origin" }).then(function (r) { return r.text(); }).then(function (html) {
      modelSelect.innerHTML = html;
      if (modelId) modelSelect.value = String(modelId);
    });
  }

  // --- So'rov ustasi ---
  function initWizard() {
    var form = document.querySelector("[data-wizard]");
    if (!form) return;
    form.noValidate = true;
    var steps = Array.prototype.slice.call(form.querySelectorAll("[data-step]"));
    var progress = form.querySelectorAll("[data-progress]");
    var prevBtn = form.querySelector("[data-prev]");
    var nextBtn = form.querySelector("[data-next]");
    var current = 1;

    function show(n, focus) {
      current = Math.max(1, Math.min(steps.length, n));
      steps.forEach(function (s) { s.hidden = Number(s.getAttribute("data-step")) !== current; });
      progress.forEach(function (p) {
        var i = Number(p.getAttribute("data-progress"));
        p.classList.toggle("is-current", i === current);
        p.classList.toggle("is-done", i < current);
      });
      prevBtn.hidden = current === 1;
      nextBtn.hidden = current === steps.length;
      if (current === steps.length) buildSummary();
      if (focus) {
        var title = steps[current - 1].querySelector("h2");
        if (title) { title.setAttribute("tabindex", "-1"); title.focus({ preventScroll: true }); }
        form.scrollIntoView({ behavior: "smooth", block: "start" });
      }
    }

    function stepError(step, message) {
      var box = step.querySelector("[data-step-error]");
      if (!box) {
        box = document.createElement("ul");
        box.className = "errorlist nonfield";
        box.setAttribute("role", "alert");
        box.setAttribute("data-step-error", "");
        step.insertBefore(box, step.children[1]);
      }
      box.innerHTML = "";
      if (message) {
        var li = document.createElement("li");
        li.textContent = message;
        box.appendChild(li);
        box.hidden = false;
      } else {
        box.hidden = true;
      }
    }

    function validateStep(n) {
      var step = steps[n - 1];
      var fields = step.querySelectorAll("input, select, textarea");
      for (var i = 0; i < fields.length; i++) {
        var f = fields[i];
        if (f.type === "hidden" || f.closest("[hidden]") || f.closest(".hp-field")) continue;
        if (!f.checkValidity()) { f.reportValidity(); f.focus(); return false; }
      }
      if (n === 1) {
        var vin = form.querySelector("[name=vin]");
        var cleanVin = (vin.value || "").toUpperCase().replace(/\s+/g, "");
        vin.value = cleanVin;
        if (cleanVin && !/^[A-Z0-9-]{5,20}$/.test(cleanVin)) {
          stepError(step, form.getAttribute("data-i18n-vin"));
          vin.focus();
          return false;
        }
        var model = form.querySelector("[name=model]");
        var text = form.querySelector("[name=vehicle_text]");
        if (!cleanVin && !model.value && !(text.value || "").trim()) {
          stepError(step, form.getAttribute("data-i18n-vehicle"));
          vin.focus();
          return false;
        }
        stepError(step, "");
      }
      if (n === 3) {
        // Telefon: serverdagi normalize_phone bilan bir xil qoida (9 xona, 998 + 9 xona yoki + bilan xalqaro)
        var phoneEl = form.querySelector("[name=phone]");
        if (phoneEl && phoneEl.value.trim()) {
          var raw = phoneEl.value.trim();
          var digits = raw.replace(/\D/g, "");
          var okPhone = digits.length === 9 || (digits.length === 12 && digits.indexOf("998") === 0) ||
            (raw.charAt(0) === "+" && digits.length >= 10 && digits.length <= 15 && digits.indexOf("998") !== 0);
          if (!okPhone) {
            phoneEl.setCustomValidity(form.getAttribute("data-i18n-phone") || " ");
            phoneEl.reportValidity();
            phoneEl.setCustomValidity("");
            phoneEl.focus();
            return false;
          }
        }
        var type = form.querySelector("input[name=customer_type]:checked");
        var ws = form.querySelector("[name=workshop_name]");
        if (type && type.value === "workshop" && !(ws.value || "").trim()) {
          ws.setCustomValidity(form.getAttribute("data-i18n-required"));
          ws.reportValidity();
          ws.setCustomValidity("");
          ws.focus();
          return false;
        }
      }
      return true;
    }

    nextBtn.addEventListener("click", function () { if (validateStep(current)) show(current + 1, true); });
    prevBtn.addEventListener("click", function () { show(current - 1, true); });

    form.addEventListener("submit", function (e) {
      for (var n = 1; n <= steps.length; n++) {
        if (n !== current) show(n, false);
        if (!validateStep(n)) {
          e.preventDefault();
          return;
        }
      }
      var btn = form.querySelector("[data-submit]");
      if (btn) { btn.disabled = true; btn.insertAdjacentHTML("afterbegin", '<span class="spinner" aria-hidden="true"></span>'); }
      // Ro'yxatdan o'tmagan mijoz: avtomobilni brauzer garajiga saqlash
      var save = form.querySelector("[name=save_to_garage]");
      if (!loggedIn && save && save.checked) {
        var make = form.querySelector("[name=make]");
        var model = form.querySelector("[name=model]");
        var vinEl = form.querySelector("[name=vin]");
        var yearEl = form.querySelector("[name=year]");
        if (make.value || vinEl.value) {
          var d = readGarage();
          var v = {
            id: Date.now(),
            make: make.value ? parseInt(make.value, 10) : null,
            makeName: make.value ? make.options[make.selectedIndex].text : "",
            model: model.value ? parseInt(model.value, 10) : null,
            modelName: model.value ? model.options[model.selectedIndex].text.replace(/\s*\(.*\)$/, "").replace(make.value ? make.options[make.selectedIndex].text + " " : "", "") : "",
            year: yearEl.value ? parseInt(yearEl.value, 10) : null,
            vin: vinEl.value || "",
            title: ""
          };
          var dup = d.vehicles.some(function (x) { return x.make === v.make && x.model === v.model && x.year === v.year && (x.vin || "") === v.vin; });
          if (!dup) { d.vehicles.push(v); if (!d.active) d.active = v.id; writeGarage(d); }
        }
      }
    });

    // Qismlar ro'yxati (Django formset)
    var itemsBox = form.querySelector("[data-items]");
    var template = document.getElementById("item-template");
    var total = form.querySelector("[name=items-TOTAL_FORMS]");
    var maxForms = form.querySelector("[name=items-MAX_NUM_FORMS]");
    function renumber() {
      var rows = itemsBox.querySelectorAll("[data-item-row]");
      rows.forEach(function (row, index) {
        row.querySelector("[data-item-num]").textContent = index + 1;
        row.querySelectorAll("[name^=items-], [id^=id_items-], label[for^=id_items-]").forEach(function (el) {
          ["name", "id", "for"].forEach(function (attr) {
            var val = el.getAttribute(attr);
            if (val) el.setAttribute(attr, val.replace(/items-(\d+|__prefix__)-/, "items-" + index + "-"));
          });
        });
        var remove = row.querySelector("[data-item-remove]");
        if (remove) remove.hidden = rows.length === 1;
        var nameInput = row.querySelector("[name$=-name]");
        if (nameInput) nameInput.required = true;
      });
      total.value = rows.length;
      var addBtn = form.querySelector("[data-item-add]");
      if (addBtn) addBtn.hidden = maxForms && rows.length >= Number(maxForms.value || 1000);
    }
    form.querySelector("[data-item-add]").addEventListener("click", function () {
      var html = template.innerHTML.replace(/__prefix__/g, String(itemsBox.children.length)).replace(/__num__/g, "");
      var wrap = document.createElement("div");
      wrap.innerHTML = html.trim();
      var row = wrap.firstElementChild;
      itemsBox.appendChild(row);
      var qty = row.querySelector("[name$=-quantity]");
      if (qty && !qty.value) qty.value = 1;
      renumber();
      var first = row.querySelector("input");
      if (first) first.focus();
    });
    itemsBox.addEventListener("click", function (e) {
      var btn = e.target.closest("[data-item-remove]");
      if (!btn) return;
      var rows = itemsBox.querySelectorAll("[data-item-row]");
      if (rows.length <= 1) return;
      btn.closest("[data-item-row]").remove();
      renumber();
    });
    renumber();

    // Garajdan tanlash
    var pick = form.querySelector("[data-garage-pick]");
    var vehicles = loggedIn ? serverGarage() : readGarage().vehicles;
    if (pick && vehicles.length) {
      pick.hidden = false;
      vehicles.forEach(function (v) {
        var b = document.createElement("button");
        b.type = "button";
        b.className = "btn btn-sm btn-outline";
        b.textContent = vehicleTitle(v);
        b.addEventListener("click", function () {
          var vin = form.querySelector("[name=vin]");
          var make = form.querySelector("[name=make]");
          var model = form.querySelector("[name=model]");
          var year = form.querySelector("[name=year]");
          var type = form.querySelector("[name=vehicle_type]");
          vin.value = v.vin || "";
          year.value = v.year || "";
          if (type) type.value = "";
          var finish = function () {
            pick.querySelectorAll("button").forEach(function (x) { x.classList.remove("btn-primary"); x.classList.add("btn-outline"); });
            b.classList.add("btn-primary"); b.classList.remove("btn-outline");
          };
          if (v.make) {
            make.value = String(v.make);
            if (make.value !== String(v.make)) {
              // marka joriy ro'yxatda yo'q (tur filtri) — ro'yxatni qayta yuklaymiz
              var url = make.closest("form").querySelector("[name=vehicle_type]").getAttribute("hx-get");
              fetch(url + "?make=" + v.make, { credentials: "same-origin" }).then(function (r) { return r.text(); }).then(function (html) {
                make.innerHTML = html; make.value = String(v.make);
                loadModels(make, model, v.make, v.model).then(finish);
              });
            } else {
              loadModels(make, model, v.make, v.model).then(finish);
            }
          } else {
            finish();
          }
        });
        pick.appendChild(b);
      });
    }

    initWorkshopToggle(form);

    // Server xato qaytargan bo'lsa — xatosi bor birinchi qadamni ochamiz
    var startStep = 1;
    for (var i = 0; i < steps.length; i++) {
      if (steps[i].querySelector(".field-error, .errorlist")) { startStep = i + 1; break; }
    }
    var hasErrors = !!form.querySelector(".errorlist");
    show(startStep, false);
    if (hasErrors) form.scrollIntoView({ block: "start" });
  }

  function buildSummary() {
    var form = document.querySelector("[data-wizard]");
    var box = form.querySelector("[data-summary]");
    if (!box) return;
    function val(name) {
      var el = form.querySelector("[name=" + name + "]");
      if (!el) return "";
      if (el.tagName === "SELECT") return el.value ? el.options[el.selectedIndex].text : "";
      if (el.type === "radio") {
        var c = form.querySelector("[name=" + name + "]:checked");
        return c ? c.parentElement.textContent.trim() : "";
      }
      if (el.type === "file") return el.files && el.files.length ? el.files[0].name : "";
      return (el.value || "").trim();
    }
    function label(name) {
      var wrap = form.querySelector('[data-field="' + name + '"]');
      var l = wrap ? wrap.querySelector("label, legend") : null;
      return l ? l.textContent.replace("*", "").trim() : name;
    }
    var rows = [];
    ["vin", "make", "model", "year", "engine", "vehicle_text", "registration_photo"].forEach(function (n) {
      var v = val(n); if (v) rows.push([label(n), v]);
    });
    form.querySelectorAll("[data-item-row]").forEach(function (row, i) {
      var name = row.querySelector("[name$=-name]");
      var num = row.querySelector("[name$=-part_number]");
      var qty = row.querySelector("[name$=-quantity]");
      if (name && name.value.trim()) {
        rows.push([(row.querySelector("h3") || {}).textContent || String(i + 1),
          name.value.trim() + (num && num.value.trim() ? " · " + num.value.trim() : "") + " × " + (qty && qty.value ? qty.value : 1)]);
      }
    });
    ["customer_name", "phone", "region", "contact_method", "customer_type", "workshop_name"].forEach(function (n) {
      var v = val(n); if (v) rows.push([label(n), v]);
    });
    var dl = document.createElement("dl");
    rows.forEach(function (r) {
      var dt = document.createElement("dt"); dt.textContent = r[0].replace(/\s+/g, " ");
      var dd = document.createElement("dd"); dd.textContent = r[1];
      dl.appendChild(dt); dl.appendChild(dd);
    });
    box.innerHTML = "";
    box.appendChild(dl);
  }

  // --- Variant tanlash: tovar, chet eldan olib kelish, jami va oldindan to'lov ---
  // Qoidalar serverdagi `orders.services.advance_terms` bilan bir xil (sozlamalar data-атрибутларда):
  // chegara tovar summasidan (sozlamada yoqilsa + olib kelish), foiz tovar summasidan (yoqilsa + olib kelish).
  function formatAmount(n, currency) {
    return String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, " ") + " " + currency;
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
    }
    form.addEventListener("change", update);
    update();
    form.addEventListener("submit", function () {
      var btn = form.querySelector("button[type=submit]");
      if (btn) setTimeout(function () { btn.disabled = true; }, 0);
    });
  }

  // --- HTMX: marka almashtirilganda model ro'yxatini tozalash ---
  document.addEventListener("htmx:afterSwap", function (e) {
    var target = e.detail && e.detail.target;
    if (target && target.tagName === "SELECT" && target.name === "make") {
      var form = target.closest("form");
      var model = form ? form.querySelector("select[name=model]") : null;
      if (model) model.innerHTML = '<option value="">' + (model.options[0] ? model.options[0].text : "—") + "</option>";
    }
  });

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

  // Til menyusi: tashqariga bosilganda yopiladi
  document.addEventListener("click", function (e) {
    document.querySelectorAll("details.lang-switch[open]").forEach(function (d) {
      if (!d.contains(e.target)) d.removeAttribute("open");
    });
  });

  // Mobil ekranda katalog filtrlari yopiq holda ko'rsatiladi (qismlar birinchi ko'rinsin)
  if (window.matchMedia && window.matchMedia("(max-width: 899px)").matches) {
    document.querySelectorAll("details.filters[open]").forEach(function (d) { d.removeAttribute("open"); });
  }

  renderChip();
  catalogRedirect();
  syncGarage();
  initLocalGarage();
  initWizard();
  initQuoteForm();
  document.querySelectorAll("form").forEach(function (f) { if (!f.hasAttribute("data-wizard")) initWorkshopToggle(f); });
})();
