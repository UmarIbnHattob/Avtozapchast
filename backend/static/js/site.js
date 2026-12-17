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
        if (res.added > 0 && !document.querySelector("[data-wizard]")) window.location.reload();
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
    var steps = Array.prototype.slice.call(form.querySelectorAll(".wizard-step[data-step]"));
    var progress = form.querySelectorAll("[data-progress]");
    var prevBtn = form.querySelector("[data-prev]");
    var nextBtn = form.querySelector("[data-next]");
    var current = 1;

    var submitBtn = form.querySelector("[data-wizard-nav] [data-submit]");
    var headerMeta = document.querySelector("[data-header-meta]");
    var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    // Avtomobil xulosasi (2-qadamdagi chip va desktop chap panel): VIN, marka/model/yil yoki matn
    function vehicleSummary() {
      function text(name) {
        var el = form.querySelector("[name=" + name + "]");
        if (!el) return "";
        if (el.tagName === "SELECT") return el.value ? el.options[el.selectedIndex].text.replace(/\s*\(.*\)$/, "") : "";
        return (el.value || "").trim();
      }
      var make = text("make"), model = text("model");
      if (make && model.indexOf(make) === 0) make = "";
      var label = [make, model, text("year")].filter(Boolean).join(" ") || text("vehicle_text");
      var vin = text("vin").toUpperCase();
      return [label, vin].filter(Boolean).join(" · ");
    }
    function renderVehicle() {
      var summary = vehicleSummary();
      document.querySelectorAll("[data-vehicle-summary]").forEach(function (el) { el.textContent = summary; });
      document.querySelectorAll("[data-vehicle-box]").forEach(function (el) { el.hidden = !summary; });
    }

    function show(n, focus) {
      var previous = current;
      current = Math.max(1, Math.min(steps.length, n));
      steps.forEach(function (s) {
        var on = Number(s.getAttribute("data-step")) === current;
        s.hidden = !on;
        s.classList.remove("is-entering", "is-entering-back");
        if (on && focus && !reduce) { void s.offsetWidth; s.classList.add(current < previous ? "is-entering-back" : "is-entering"); }
      });
      progress.forEach(function (p) {
        var i = Number(p.getAttribute("data-progress"));
        var wasDone = p.classList.contains("is-done");
        p.classList.toggle("is-current", i === current);
        p.classList.toggle("is-done", i < current);
        p.classList.toggle("is-new", i < current && !wasDone && !!focus);
        var stepper = p.parentNode;
        if (focus && stepper && !stepper.classList.contains("is-animated")) stepper.classList.add("is-animated");
      });
      prevBtn.hidden = current === 1;
      nextBtn.hidden = current === steps.length;
      if (submitBtn) submitBtn.hidden = current !== steps.length;
      if (headerMeta) headerMeta.textContent = current + " / " + steps.length;
      renderVehicle();
      if (current === steps.length) buildSummary();
      if (focus) {
        var title = steps[current - 1].querySelector("h2");
        if (title) { title.setAttribute("tabindex", "-1"); title.focus({ preventScroll: true }); }
        window.scrollTo({ top: 0, behavior: reduce ? "auto" : "smooth" });
      }
    }
    form.addEventListener("click", function (e) {
      var go = e.target.closest && e.target.closest("[data-goto]");
      if (!go) return;
      var target = Number(go.getAttribute("data-goto"));
      if (target < current) show(target, true);
    });
    form.addEventListener("change", function (e) {
      if (e.target && /^(vin|make|model|year|vehicle_text)$/.test(e.target.name)) renderVehicle();
    });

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
      var btn = e.submitter || form.querySelector("[data-submit]");
      if (btn) { btn.classList.add("is-loading"); btn.setAttribute("aria-busy", "true"); }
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
        row.querySelectorAll("[name^=items-], [id^=id_items-], label[for^=id_items-], [aria-describedby*=id_items-]").forEach(function (el) {
          ["name", "id", "for", "aria-describedby"].forEach(function (attr) {
            var val = el.getAttribute(attr);
            if (val) el.setAttribute(attr, val.replace(/items-(\d+|__prefix__)-/g, "items-" + index + "-"));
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
      row.classList.add("is-entering");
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
        b.className = "chip";
        b.setAttribute("aria-pressed", "false");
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
            pick.querySelectorAll("button").forEach(function (x) { x.setAttribute("aria-pressed", x === b ? "true" : "false"); });
            renderVehicle();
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

  // 4-qadam: uchta xulosa kartasi (avtomobil, qismlar, aloqa) — "O'zgartirish" tugmasi qadamga qaytaradi
  function buildSummary() {
    var form = document.querySelector("[data-wizard]");
    if (!form) return;
    function val(name) {
      var el = form.querySelector("[name=" + name + "]");
      if (!el) return "";
      if (el.closest(".workshop-field[hidden]")) return "";
      if (el.tagName === "SELECT") return el.value ? el.options[el.selectedIndex].text : "";
      if (el.type === "radio") {
        var c = form.querySelector("[name=" + name + "]:checked");
        return c ? c.parentElement.textContent.trim() : "";
      }
      if (el.type === "checkbox") return "";
      if (el.type === "file") return el.files && el.files.length ? el.files[0].name : "";
      return (el.value || "").trim();
    }
    function label(name) {
      var wrap = form.querySelector('[data-field="' + name + '"]');
      var l = wrap ? wrap.querySelector(".field-label, label, legend") : null;
      return l ? l.textContent.replace("*", "").replace(/\s+/g, " ").trim() : name;
    }
    function rows(box, names) {
      if (!box) return;
      box.innerHTML = "";
      names.forEach(function (n) {
        var v = val(n);
        if (!v) return;
        var div = document.createElement("div");
        var dt = document.createElement("dt"); dt.textContent = label(n);
        var dd = document.createElement("dd"); dd.textContent = v;
        if (n === "vin" || n === "phone") dd.className = "tabular";
        div.appendChild(dt); div.appendChild(dd); box.appendChild(div);
      });
      if (!box.children.length) {
        var empty = document.createElement("div");
        empty.innerHTML = "<dd>—</dd>";
        box.appendChild(empty);
      }
    }
    rows(form.querySelector('[data-summary="vehicle"]'), ["vin", "vehicle_type", "make", "model", "year", "engine", "vehicle_text", "registration_photo"]);
    rows(form.querySelector('[data-summary="contact"]'), ["customer_name", "phone", "region", "contact_method", "customer_type", "workshop_name", "comment"]);
    var parts = form.querySelector('[data-summary="parts"]');
    if (parts) {
      parts.innerHTML = "";
      form.querySelectorAll("[data-item-row]").forEach(function (row) {
        var name = row.querySelector("[name$=-name]");
        var num = row.querySelector("[name$=-part_number]");
        var qty = row.querySelector("[name$=-quantity]");
        var photo = row.querySelector("input[type=file]");
        if (!name || !name.value.trim()) return;
        var li = document.createElement("li");
        var title = document.createElement("span");
        title.className = "review-part-name";
        title.textContent = name.value.trim();
        var q = document.createElement("span");
        q.className = "review-part-qty";
        q.textContent = "× " + (qty && qty.value ? qty.value : 1);
        li.appendChild(title); li.appendChild(q);
        var meta = [num && num.value.trim(), photo && photo.files && photo.files.length ? photo.files[0].name : ""].filter(Boolean).join(" · ");
        if (meta) {
          var m = document.createElement("span");
          m.className = "review-part-meta";
          m.textContent = meta;
          li.appendChild(m);
        }
        parts.appendChild(li);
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
  initWizard();
  initQuoteForm();
  initGallery();
  initOtpForms();
  document.querySelectorAll("form").forEach(function (f) { if (!f.hasAttribute("data-wizard")) initWorkshopToggle(f); });
})();
