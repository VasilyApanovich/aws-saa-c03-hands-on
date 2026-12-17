/* Courtside shell: builds the page chrome and wires the shared components.
   Classic script (no modules) so pages also work when opened from file://. */
(function () {
  "use strict";

  var course = window.SAA_COURSE || { modules: [], weeks: [], domains: {} };
  var body = document.body;
  var root = body.getAttribute("data-root") || "";
  var moduleId = body.getAttribute("data-module") || "";
  var pageId = body.getAttribute("data-page") || "";

  /* ---------- storage ---------- */
  var store = {
    get: function (key, fallback) {
      try {
        var raw = window.localStorage.getItem("saa:" + key);
        return raw === null ? fallback : JSON.parse(raw);
      } catch (e) { return fallback; }
    },
    set: function (key, value) {
      try { window.localStorage.setItem("saa:" + key, JSON.stringify(value)); } catch (e) { /* private mode */ }
    },
    remove: function (key) {
      try { window.localStorage.removeItem("saa:" + key); } catch (e) { /* ignore */ }
    }
  };

  function el(tag, attrs, children) {
    var node = document.createElement(tag);
    if (attrs) Object.keys(attrs).forEach(function (k) {
      if (k === "class") node.className = attrs[k];
      else if (k === "text") node.textContent = attrs[k];
      else if (k === "html") node.innerHTML = attrs[k];
      else if (k.slice(0, 2) === "on") node.addEventListener(k.slice(2), attrs[k]);
      else if (attrs[k] !== null && attrs[k] !== undefined) node.setAttribute(k, attrs[k]);
    });
    (children || []).forEach(function (c) { if (c) node.appendChild(typeof c === "string" ? document.createTextNode(c) : c); });
    return node;
  }

  function findModule(id) {
    for (var i = 0; i < course.modules.length; i++) if (course.modules[i].id === id) return course.modules[i];
    return null;
  }
  function moduleHref(mod, file) { return root + "modules/" + mod.slug + "/" + (file || "index.html"); }

  function isDone(modId, pgId) { return !!store.get("done:" + modId + ":" + pgId, false); }
  function progress(mod) {
    var tracked = (mod.pages || []).filter(function (p) { return p.track; });
    var done = tracked.filter(function (p) { return isDone(mod.id, p.id); }).length;
    return { done: done, total: tracked.length };
  }

  /* ---------- theme ---------- */
  function effectiveTheme() {
    var set = document.documentElement.getAttribute("data-theme");
    if (set) return set;
    return window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  }
  function toggleTheme() {
    var next = effectiveTheme() === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    store.set("theme", next);
  }

  /* ---------- top bar ---------- */
  /* The learner picks the exam date on the hub; it is stored as "YYYY-MM-DD". */
  function examDate() {
    var value = store.get("exam-date", "");
    return typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value) ? value : "";
  }
  function daysToExam() {
    var value = examDate();
    if (!value) return null;
    var parts = value.split("-");
    var exam = new Date(+parts[0], +parts[1] - 1, +parts[2]);
    var now = new Date();
    var today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
    return Math.round((exam - today) / 86400000);
  }

  function renderCountdown(node) {
    var days = daysToExam();
    node.hidden = days === null || days < 0;
    if (!node.hidden) node.innerHTML = days === 0 ? "<b>Exam day</b>" : "<b>" + days + "</b> " + (days === 1 ? "day" : "days") + " to exam";
  }

  var BALL = '<svg viewBox="0 0 32 32" aria-hidden="true"><circle cx="16" cy="16" r="14" fill="var(--accent)"/>' +
    '<path d="M2 16h28M16 2v28M6 6c5 4 5 16 0 20M26 6c-5 4-5 16 0 20" fill="none" stroke="var(--bg)" stroke-width="1.6"/></svg>';

  function buildTopbar(mod, page) {
    var crumb = el("div", { class: "crumb" });
    if (mod) {
      crumb.appendChild(el("a", { href: moduleHref(mod), text: "Module " + mod.num + " · " + mod.title }));
      if (page && page.id !== "index") crumb.appendChild(document.createTextNode("  /  " + page.title));
    }
    var countdown = el("div", { class: "countdown" });
    renderCountdown(countdown);
    var bar = el("header", { class: "topbar" }, [
      el("button", { class: "icon-btn menu-btn", "aria-label": "Toggle navigation", html: "&#9776;", onclick: function () { body.classList.toggle("nav-open"); } }),
      el("a", { class: "brand", href: root + "index.html", html: BALL + "<span>" + course.name + " <small>· " + course.tagline + "</small></span>" }),
      crumb,
      el("div", { class: "spacer" }),
      countdown,
      el("button", { class: "icon-btn", "aria-label": "Switch between light and dark theme", title: "Light / dark", html: "&#9680;", onclick: toggleTheme })
    ]);
    body.insertBefore(bar, body.firstChild);
  }

  /* ---------- side navigation ---------- */
  function buildSidenav(mod) {
    var list = el("ol");
    (mod.pages || []).forEach(function (p) {
      var li = el("li", { class: p.track && isDone(mod.id, p.id) ? "done" : "" }, [
        el("a", { href: p.file, "aria-current": p.id === pageId ? "page" : null }, [
          p.track ? el("span", { class: "tick", text: "✓", "aria-hidden": "true" }) : el("span", { class: "tick", style: "visibility:hidden" }),
          el("span", { text: p.title })
        ])
      ]);
      li.setAttribute("data-page-id", p.id);
      list.appendChild(li);
    });
    return el("nav", { class: "sidenav", "aria-label": "Module" }, [
      el("h2", { text: "Module " + mod.num }),
      el("p", { class: "mod-title", text: mod.title }),
      list,
      el("div", { class: "meta" }, [el("a", { href: root + "index.html", text: "← All modules" })])
    ]);
  }

  /* ---------- table of contents ---------- */
  function slug(text) {
    return text.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 60);
  }
  function buildToc(main) {
    var heads = Array.prototype.slice.call(main.querySelectorAll("h2"));
    if (heads.length < 2) return null;
    var nav = el("aside", { class: "toc", "aria-label": "On this page" }, [el("h2", { text: "On this page" })]);
    var links = [];
    heads.forEach(function (h) {
      if (!h.id) h.id = slug(h.textContent);
      var a = el("a", { href: "#" + h.id, text: h.textContent });
      nav.appendChild(a);
      links.push(a);
    });
    if ("IntersectionObserver" in window) {
      var current = null;
      var io = new IntersectionObserver(function (entries) {
        entries.forEach(function (en) {
          if (en.isIntersecting) {
            if (current) current.classList.remove("active");
            current = links[heads.indexOf(en.target)];
            if (current) current.classList.add("active");
          }
        });
      }, { rootMargin: "-70px 0px -70% 0px" });
      heads.forEach(function (h) { io.observe(h); });
    }
    return nav;
  }

  /* ---------- page footer: done toggle + prev/next ---------- */
  function buildFooter(main, mod, page) {
    var pages = mod.pages || [];
    var idx = pages.indexOf(page);
    if (page.track) {
      var btn = el("button", { class: "btn" });
      var note = el("p");
      var render = function () {
        var done = isDone(mod.id, page.id);
        btn.textContent = done ? "✓ Done — undo" : "Mark this part done";
        btn.className = done ? "btn" : "btn primary";
        note.textContent = done ? "Marked done. It counts toward your module progress on the hub."
          : "Finished this part? Mark it so the hub and the side navigation track your progress.";
        var li = document.querySelector('.sidenav li[data-page-id="' + page.id + '"]');
        if (li) li.classList.toggle("done", done);
      };
      btn.addEventListener("click", function () {
        store.set("done:" + mod.id + ":" + page.id, !isDone(mod.id, page.id));
        render();
      });
      render();
      main.appendChild(el("div", { class: "done-bar" }, [note, btn]));
    }
    var nav = el("nav", { class: "page-nav", "aria-label": "Previous and next part" });
    var prev = pages[idx - 1], next = pages[idx + 1];
    nav.appendChild(prev ? el("a", { class: "prev", href: prev.file, html: "<small>← Previous</small>" + prev.title }) : el("span"));
    nav.appendChild(next ? el("a", { class: "next", href: next.file, html: "<small>Next →</small>" + next.title }) : el("span"));
    main.appendChild(nav);
  }

  /* ---------- components ---------- */
  function wireCopyButtons(scope) {
    Array.prototype.forEach.call(scope.querySelectorAll("pre"), function (pre) {
      if (pre.querySelector(".copy") || pre.hasAttribute("data-nocopy")) return;
      var btn = el("button", { class: "copy", type: "button", text: "Copy" });
      btn.addEventListener("click", function () {
        var code = pre.querySelector("code") || pre;
        var text = code.innerText.replace(/\n$/, "");
        var ok = function () { btn.textContent = "Copied"; setTimeout(function () { btn.textContent = "Copy"; }, 1400); };
        if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(ok, function () {});
        else {
          var ta = el("textarea"); ta.value = text; body.appendChild(ta); ta.select();
          try { document.execCommand("copy"); ok(); } catch (e) { /* ignore */ }
          body.removeChild(ta);
        }
      });
      pre.appendChild(btn);
    });
  }

  function wireSteps(scope) {
    Array.prototype.forEach.call(scope.querySelectorAll("li.step[id]"), function (step) {
      var key = "step:" + moduleId + ":" + pageId + ":" + step.id;
      var box = el("input", { type: "checkbox" });
      box.checked = !!store.get(key, false);
      step.classList.toggle("is-done", box.checked);
      box.addEventListener("change", function () {
        store.set(key, box.checked);
        step.classList.toggle("is-done", box.checked);
        updateLabCounters();
      });
      step.appendChild(el("label", { class: "step-done" }, [box, "Step done"]));
    });
    updateLabCounters();
  }
  function updateLabCounters() {
    Array.prototype.forEach.call(document.querySelectorAll("[data-steps-counter]"), function (node) {
      var steps = document.querySelectorAll("li.step[id]");
      var done = document.querySelectorAll("li.step.is-done").length;
      node.textContent = done + " of " + steps.length + " steps done";
    });
  }

  function wirePairs(scope) {
    Array.prototype.forEach.call(scope.querySelectorAll(".pair"), function (pair) {
      var h = pair.querySelector("h3");
      var bodyEl = pair.querySelector(".pair-body");
      if (!h || !bodyEl) return;
      var key = "pair:" + (pair.id || slug(h.textContent));
      var state = el("span", { class: "state" });
      var head = el("button", { class: "pair-head", type: "button", "aria-expanded": "false" }, [el("span", { html: h.innerHTML }), state]);
      pair.replaceChild(head, h);
      bodyEl.hidden = true;
      var labels = { got: "Can explain it", fuzzy: "Still fuzzy" };
      var render = function () {
        var r = store.get(key, "");
        if (r) pair.setAttribute("data-rating", r); else pair.removeAttribute("data-rating");
        state.textContent = r ? labels[r] : "Tap to check";
      };
      head.addEventListener("click", function () {
        bodyEl.hidden = !bodyEl.hidden;
        head.setAttribute("aria-expanded", String(!bodyEl.hidden));
      });
      var rate = el("div", { class: "pair-rate" }, [
        el("button", { class: "btn small", type: "button", text: "I can explain this without notes", onclick: function () { store.set(key, "got"); render(); } }),
        el("button", { class: "btn small", type: "button", text: "Still fuzzy", onclick: function () { store.set(key, "fuzzy"); render(); } })
      ]);
      bodyEl.appendChild(rate);
      render();
    });
  }

  function wireTabs(scope) {
    Array.prototype.forEach.call(scope.querySelectorAll(".tabs"), function (tabs) {
      var buttons = Array.prototype.slice.call(tabs.querySelectorAll(".tablist button[data-tab]"));
      var panels = Array.prototype.slice.call(tabs.querySelectorAll(".tabpanel[data-tab]"));
      var select = function (name) {
        buttons.forEach(function (b) { b.setAttribute("aria-selected", String(b.getAttribute("data-tab") === name)); });
        panels.forEach(function (p) { p.hidden = p.getAttribute("data-tab") !== name; });
      };
      buttons.forEach(function (b) {
        b.setAttribute("role", "tab");
        b.addEventListener("click", function () { select(b.getAttribute("data-tab")); });
      });
      if (buttons.length) select(buttons[0].getAttribute("data-tab"));
    });
  }

  /* ---------- hub ---------- */
  function wireExamDate() {
    var input = document.getElementById("exam-date");
    var number = document.getElementById("stat-days");
    var label = document.getElementById("stat-days-label");
    if (!input || !number || !label) return;
    function render() {
      var days = daysToExam();
      number.textContent = days === null || days < 0 ? "–" : String(days);
      label.textContent = days === null ? "set your exam date to start a countdown"
        : days < 0 ? "your exam date has passed"
        : days === 1 ? "day to your exam" : "days to your exam";
      var countdown = document.querySelector(".topbar .countdown");
      if (countdown) renderCountdown(countdown);
    }
    input.value = examDate();
    input.addEventListener("change", function () {
      if (input.value) store.set("exam-date", input.value);
      else store.remove("exam-date");
      render();
    });
    render();
  }

  /* Progress lives in this browser only, under this exact address (host and port).
     Export writes every "saa:" key to a file; import puts a file's keys back. */
  function exportProgress() {
    var data = {};
    for (var i = 0; i < window.localStorage.length; i++) {
      var key = window.localStorage.key(i);
      if (key.indexOf("saa:") === 0) data[key] = window.localStorage.getItem(key);
    }
    var blob = new Blob([JSON.stringify({ app: "courtside", version: 1, exported: new Date().toISOString(), data: data }, null, 2)], { type: "application/json" });
    var link = el("a", { href: URL.createObjectURL(blob), download: "courtside-progress.json" });
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(function () { URL.revokeObjectURL(link.href); }, 1000);
    return Object.keys(data).length;
  }
  function importProgress(text) {
    var parsed = JSON.parse(text);
    if (!parsed || parsed.app !== "courtside" || !parsed.data || typeof parsed.data !== "object") throw new Error("not a Courtside progress file");
    var keys = Object.keys(parsed.data).filter(function (k) { return k.indexOf("saa:") === 0 && typeof parsed.data[k] === "string"; });
    keys.forEach(function (k) { JSON.parse(parsed.data[k]); });   // every value must be JSON, as the store writes it
    var old = [];
    for (var i = 0; i < window.localStorage.length; i++) {
      var key = window.localStorage.key(i);
      if (key.indexOf("saa:") === 0) old.push(key);
    }
    old.forEach(function (k) { window.localStorage.removeItem(k); });
    keys.forEach(function (k) { window.localStorage.setItem(k, parsed.data[k]); });
    return keys.length;
  }
  function wireProgressFile() {
    var exportBtn = document.getElementById("progress-export");
    var importBtn = document.getElementById("progress-import");
    var file = document.getElementById("progress-file");
    var note = document.getElementById("progress-note");
    if (!exportBtn || !importBtn || !file || !note) return;
    exportBtn.addEventListener("click", function () {
      try { note.textContent = "Saved " + exportProgress() + " entries to courtside-progress.json."; }
      catch (e) { note.textContent = "Could not read this browser's storage."; }
    });
    importBtn.addEventListener("click", function () { file.value = ""; file.click(); });
    file.addEventListener("change", function () {
      if (!file.files || !file.files[0]) return;
      if (!window.confirm("Replace the progress saved in this browser with the file's contents?")) return;
      var reader = new FileReader();
      reader.onload = function () {
        try { importProgress(String(reader.result)); window.location.reload(); }
        catch (e) { note.textContent = "That file is not a Courtside progress file; nothing was changed."; }
      };
      reader.readAsText(file.files[0]);
    });
  }

  function renderHub(target) {
    var partsDone = 0, partsTotal = 0;
    course.weeks.forEach(function (week) {
      var mods = course.modules.filter(function (m) { return m.week === week.n; });
      var grid = el("div", { class: "grid" });
      mods.forEach(function (m) {
        var ready = m.status === "ready";
        var pr = progress(m);
        partsDone += pr.done; partsTotal += pr.total;
        var chips = el("ul", { class: "chips" });
        (m.domains || []).forEach(function (d) { chips.appendChild(el("li", { class: "chip", text: "D" + d, title: course.domains[d] })); });
        if (m.hours) chips.appendChild(el("li", { class: "chip", text: m.hours + " h" }));
        chips.appendChild(el("li", { class: ready ? "chip allow" : "chip", text: ready ? (pr.total ? pr.done + "/" + pr.total + " parts" : "Ready") : "Not built yet" }));
        var card = el(ready ? "a" : "div", { class: ready ? "card" : "card planned", href: ready ? moduleHref(m) : null }, [
          el("h3", { text: m.num + " · " + m.title }),
          el("p", { text: m.blurb }),
          chips
        ]);
        if (ready && pr.total) {
          var bar = el("div", { class: "mod-progress" }, [el("i")]);
          bar.firstChild.style.width = Math.round(100 * pr.done / pr.total) + "%";
          card.appendChild(bar);
        }
        grid.appendChild(card);
      });
      target.appendChild(el("div", { class: "week" }, [
        el("h3", { html: "Week " + week.n + " <span>" + week.built + "</span>" }),
        grid
      ]));
    });
    var set = function (id, text) { var n = document.getElementById(id); if (n) n.textContent = text; };
    set("stat-parts", partsDone + " of " + partsTotal);
  }

  /* ---------- boot ---------- */
  function boot() {
    var main = document.querySelector("main.content");
    var mod = findModule(moduleId);
    var page = null;
    if (mod && mod.pages) mod.pages.forEach(function (p) { if (p.id === pageId) page = p; });
    buildTopbar(mod, page);

    if (main) {
      var layout = el("div", { class: mod && mod.pages ? "layout" : "layout no-side" });
      main.parentNode.insertBefore(layout, main);
      if (mod && mod.pages) layout.appendChild(buildSidenav(mod));
      layout.appendChild(main);
      if (mod && mod.pages) {
        var toc = buildToc(main);
        if (toc) layout.appendChild(toc);
        if (page) buildFooter(main, mod, page);
      }
      wireCopyButtons(main);
      wireSteps(main);
      wirePairs(main);
      wireTabs(main);
    }
    var hub = document.getElementById("hub-modules");
    if (hub) renderHub(hub);
    wireExamDate();
    wireProgressFile();
    document.dispatchEvent(new CustomEvent("saa:ready"));
  }

  window.SAA = window.SAA || {};
  window.SAA.store = store;
  window.SAA.course = course;
  window.SAA.el = el;
  window.SAA.moduleId = moduleId;
  window.SAA.pageId = pageId;

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
