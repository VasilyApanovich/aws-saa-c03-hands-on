/* Courtside quiz engine.
   Data contract (one file per module, loaded with a classic <script> tag):

   window.SAA_QUIZ = window.SAA_QUIZ || {};
   window.SAA_QUIZ["m01"] = {
     title: "IAM and multi-account",
     questions: [{
       id: "m01-q01",            // stable, unique
       task: "1.1",              // exam guide task statement
       topic: "Cross-account",   // short label used in the breakdown
       qualifier: "least operational overhead",   // the superlative or constraint type, or ""
       stem: "<p>…scenario…</p><p>Which solution meets these requirements?</p>",   // HTML
       select: 1,                // how many options are correct
       options: [{ text: "…", correct: true, why: "…" }, …],   // why = why right / why wrong, HTML allowed
       decider: "…the phrase in the stem that decides the answer, and how…",
       takeaway: "…the one-line rule to remember…",
       refs: [{ label: "IAM User Guide: …", url: "https://docs.aws.amazon.com/…" }]
     }]
   };

   Usage: <div id="quiz" data-quiz="m01"></div> then SAA.quiz.mountAll(). */
(function () {
  "use strict";
  var SAA = window.SAA = window.SAA || {};
  var LETTERS = "ABCDEFGH";
  var SECONDS_PER_QUESTION = 120;   // the real exam allows 130 minutes for 65 questions

  function shuffle(list) {
    var a = list.slice();
    for (var i = a.length - 1; i > 0; i--) {
      var j = Math.floor(Math.random() * (i + 1));
      var t = a[i]; a[i] = a[j]; a[j] = t;
    }
    return a;
  }
  function h(tag, attrs, children) { return SAA.el(tag, attrs, children); }
  function fmtTime(s) {
    var m = Math.floor(s / 60), r = s % 60;
    return m + ":" + (r < 10 ? "0" : "") + r;
  }

  function mount(container, bank) {
    var storeKey = "quiz:" + bank.id;
    var saved = SAA.store.get(storeKey, { q: {}, attempts: [] });
    var state = { mode: "study", pool: "all" };
    var timerHandle = null;

    function missedIds() {
      return bank.questions.filter(function (q) { return saved.q[q.id] && saved.q[q.id].last === false; }).map(function (q) { return q.id; });
    }

    function start() {
      var pool = bank.questions;
      if (state.pool === "missed") {
        var ids = missedIds();
        pool = bank.questions.filter(function (q) { return ids.indexOf(q.id) !== -1; });
      }
      state.questions = shuffle(pool);
      state.optOrder = {};
      state.questions.forEach(function (q) { state.optOrder[q.id] = shuffle(q.options.map(function (_, i) { return i; })); });
      state.cursor = 0;
      state.answers = {};
      state.checked = {};
      state.flagged = {};
      state.finished = false;
      state.reviewing = false;
      clearInterval(timerHandle);
      if (state.mode === "timed" && state.questions.length) {
        state.remaining = state.questions.length * SECONDS_PER_QUESTION;
        timerHandle = setInterval(function () {
          state.remaining--;
          var t = container.querySelector(".quiz-timer");
          if (t) { t.textContent = fmtTime(Math.max(state.remaining, 0)); t.classList.toggle("low", state.remaining < 120); }
          if (state.remaining <= 0) finish();
        }, 1000);
      }
      render();
    }

    function isCorrect(q) {
      var chosen = (state.answers[q.id] || []).slice().sort().join(",");
      var right = q.options.map(function (o, i) { return o.correct ? i : -1; }).filter(function (i) { return i >= 0; }).sort().join(",");
      return chosen === right;
    }

    function record(q) {
      var rec = saved.q[q.id] || { seen: 0, wrong: 0, last: null };
      rec.seen++;
      rec.last = isCorrect(q);
      if (!rec.last) rec.wrong++;
      saved.q[q.id] = rec;
      SAA.store.set(storeKey, saved);
    }

    function finish() {
      clearInterval(timerHandle);
      if (state.finished) return;
      state.finished = true;
      if (state.mode === "timed") state.questions.forEach(record);
      var score = state.questions.filter(isCorrect).length;
      saved.attempts.push({ t: Date.now(), mode: state.mode, pool: state.pool, score: score, total: state.questions.length });
      saved.attempts = saved.attempts.slice(-20);
      SAA.store.set(storeKey, saved);
      render();
    }

    /* ----- rendering ----- */
    function seg(label, options, current, onPick) {
      var wrap = h("div", { class: "seg", role: "group", "aria-label": label });
      options.forEach(function (o) {
        wrap.appendChild(h("button", {
          type: "button", text: o.label, "aria-pressed": String(o.value === current), disabled: o.disabled ? "" : null,
          onclick: function () { onPick(o.value); }
        }));
      });
      return wrap;
    }

    function renderBar() {
      var missed = missedIds().length;
      var bar = h("div", { class: "quiz-bar" }, [
        seg("Mode", [{ label: "Study", value: "study" }, { label: "Timed", value: "timed" }], state.mode, function (v) { state.mode = v; start(); }),
        seg("Questions", [{ label: "All " + bank.questions.length, value: "all" }, { label: "Missed " + missed, value: "missed", disabled: !missed }], state.pool, function (v) { state.pool = v; start(); }),
        h("div", { class: "grow" })
      ]);
      if (state.mode === "timed" && !state.finished) bar.appendChild(h("span", { class: "quiz-timer", text: fmtTime(Math.max(state.remaining, 0)), title: "Two minutes per question, like the exam" }));
      bar.appendChild(h("button", { class: "btn small", type: "button", text: "Restart", onclick: start }));
      return bar;
    }

    function renderQuestion(q, showFeedback) {
      var order = state.optOrder[q.id];
      var chosen = state.answers[q.id] || [];
      var locked = showFeedback;
      var card = h("div", { class: "q-card" });

      var meta = h("div", { class: "q-meta" }, [
        h("span", { text: "Question " + (state.cursor + 1) + " of " + state.questions.length }),
        h("span", { class: "chip", text: "Task " + q.task }),
        q.topic ? h("span", { class: "chip", text: q.topic }) : null,
        q.qualifier ? h("span", { class: "chip accent", text: q.qualifier }) : null
      ]);
      card.appendChild(meta);
      card.appendChild(h("div", { class: "q-stem", html: q.stem }));
      if (q.select > 1) card.appendChild(h("p", { class: "q-select", text: "Select " + ["", "ONE", "TWO", "THREE", "FOUR"][q.select] + "." }));

      var list = h("ul", { class: "q-options" });
      order.forEach(function (optIndex, pos) {
        var opt = q.options[optIndex];
        var picked = chosen.indexOf(optIndex) !== -1;
        var btn = h("button", { class: "q-opt", type: "button", "aria-pressed": String(picked), disabled: locked ? "" : null }, [
          h("span", { class: "letter", text: LETTERS[pos] }),
          h("span", { html: opt.text })
        ]);
        if (showFeedback) {
          if (opt.correct) btn.classList.add("is-correct");
          else if (picked) btn.classList.add("is-wrong");
          btn.appendChild(h("span", { class: "why", html: "<b>" + (opt.correct ? "Correct. " : (picked ? "Not this one. " : "Why not: ")) + "</b>" + (opt.why || "") }));
        } else {
          btn.addEventListener("click", function () {
            var cur = (state.answers[q.id] || []).slice();
            var at = cur.indexOf(optIndex);
            if (q.select === 1) cur = at === -1 ? [optIndex] : [];
            else if (at !== -1) cur.splice(at, 1);
            else if (cur.length < q.select) cur.push(optIndex);
            state.answers[q.id] = cur;
            render();
          });
        }
        list.appendChild(h("li", null, [btn]));
      });
      card.appendChild(list);

      if (showFeedback) {
        var after = h("div", { class: "q-after" });
        if (q.decider) after.appendChild(h("div", { class: "callout rule", html: '<span class="label">What decides it</span>' + q.decider }));
        if (q.takeaway) after.appendChild(h("div", { class: "callout why", html: '<span class="label">Rule to keep</span>' + q.takeaway }));
        if (q.refs && q.refs.length) {
          var refs = h("p", { style: "font-size:13.5px;color:var(--muted)" }, ["Read more: "]);
          q.refs.forEach(function (r, i) {
            if (i) refs.appendChild(document.createTextNode(" · "));
            refs.appendChild(h("a", { href: r.url, target: "_blank", rel: "noopener", text: r.label }));
          });
          after.appendChild(refs);
        }
        card.appendChild(after);
      }

      var actions = h("div", { class: "q-actions" });
      var last = state.cursor === state.questions.length - 1;
      var complete = chosen.length === q.select;

      if (state.reviewing) {
        actions.appendChild(h("span", { class: "q-verdict " + (isCorrect(q) ? "ok" : "bad"), text: isCorrect(q) ? "You got this one" : "You missed this one" }));
        actions.appendChild(h("div", { class: "grow" }));
        actions.appendChild(h("button", { class: "btn", type: "button", text: "Back to results", onclick: function () { state.reviewing = false; render(); } }));
      } else if (state.mode === "study") {
        if (!state.checked[q.id]) {
          actions.appendChild(h("button", { class: "btn primary", type: "button", text: "Check answer", disabled: complete ? null : "", onclick: function () {
            state.checked[q.id] = true; record(q); render();
          } }));
          if (!complete) actions.appendChild(h("span", { style: "color:var(--muted);font-size:13.5px", text: "Pick " + q.select + (q.select > 1 ? " options" : " option") }));
        } else {
          actions.appendChild(h("span", { class: "q-verdict " + (isCorrect(q) ? "ok" : "bad"), text: isCorrect(q) ? "Correct" : "Not quite" }));
          actions.appendChild(h("div", { class: "grow" }));
          actions.appendChild(h("button", { class: "btn primary", type: "button", text: last ? "See results" : "Next question", onclick: function () {
            if (last) finish(); else { state.cursor++; render(); }
          } }));
        }
      } else {
        actions.appendChild(h("button", { class: "btn", type: "button", text: "Previous", disabled: state.cursor ? null : "", onclick: function () { state.cursor--; render(); } }));
        actions.appendChild(h("button", { class: "btn", type: "button", text: state.flagged[q.id] ? "Unflag" : "Flag for review", onclick: function () { state.flagged[q.id] = !state.flagged[q.id]; render(); } }));
        actions.appendChild(h("div", { class: "grow" }));
        if (!last) actions.appendChild(h("button", { class: "btn primary", type: "button", text: "Next", onclick: function () { state.cursor++; render(); } }));
        actions.appendChild(h("button", { class: last ? "btn primary" : "btn", type: "button", text: "Finish", onclick: function () {
          var open = state.questions.filter(function (x) { return (state.answers[x.id] || []).length !== x.select; }).length;
          if (!open || window.confirm(open + " question(s) are unanswered or incomplete. Finish anyway?")) finish();
        } }));
      }
      card.appendChild(actions);
      return card;
    }

    function renderNavigator() {
      var nav = h("div", { class: "q-nav", "aria-label": "Question navigator" });
      state.questions.forEach(function (q, i) {
        var cls = [];
        if (state.finished) cls.push(isCorrect(q) ? "ok" : "bad");
        else {
          if ((state.answers[q.id] || []).length) cls.push("answered");
          if (state.flagged[q.id]) cls.push("flagged");
        }
        if (i === state.cursor && (!state.finished || state.reviewing)) cls.push("current");
        nav.appendChild(h("button", { type: "button", class: cls.join(" "), text: String(i + 1), onclick: function () {
          state.cursor = i;
          if (state.finished) state.reviewing = true;
          render();
        } }));
      });
      return nav;
    }

    function breakdown(keyFn, title) {
      var groups = {};
      state.questions.forEach(function (q) {
        var k = keyFn(q); if (!k) return;
        groups[k] = groups[k] || { ok: 0, n: 0 };
        groups[k].n++; if (isCorrect(q)) groups[k].ok++;
      });
      var keys = Object.keys(groups).sort();
      if (keys.length < 2) return null;
      var box = h("div", { class: "quiz-breakdown" }, [h("h4", { text: title })]);
      keys.forEach(function (k) {
        var g = groups[k];
        var row = h("div", { class: "bar-row" }, [h("span", { text: k }), h("span", { class: "bar" }, [h("i")]), h("span", { class: "num", text: g.ok + "/" + g.n })]);
        row.querySelector("i").style.width = Math.round(100 * g.ok / g.n) + "%";
        box.appendChild(row);
      });
      return box;
    }

    function renderResult() {
      var total = state.questions.length;
      var score = state.questions.filter(isCorrect).length;
      var pct = total ? Math.round(100 * score / total) : 0;
      var card = h("div", { class: "q-card quiz-result" }, [
        h("div", { class: "score", html: pct + "%<small> · " + score + " of " + total + "</small>" }),
        h("p", { style: "color:var(--muted);margin-top:10px", text: pct >= 80 ? "At or above the 80% target for module quizzes. Move on, and let the daily mixed sets keep this fresh."
          : "Below the 80% target. Open each miss in the navigator and read why every wrong option is wrong, then retry the missed set tomorrow, not today." })
      ]);
      var b1 = breakdown(function (q) { return q.topic; }, "By topic");
      var b2 = breakdown(function (q) { return q.qualifier; }, "By what the question asked for");
      if (b1) card.appendChild(b1);
      if (b2) card.appendChild(b2);
      var actions = h("div", { class: "q-actions", style: "justify-content:center" }, [
        h("button", { class: "btn primary", type: "button", text: "Review answers", onclick: function () { state.reviewing = true; state.cursor = 0; render(); } }),
        h("button", { class: "btn", type: "button", text: "Retry missed (" + missedIds().length + ")", disabled: missedIds().length ? null : "", onclick: function () { state.pool = "missed"; start(); } }),
        h("button", { class: "btn", type: "button", text: "Start over", onclick: function () { state.pool = "all"; start(); } })
      ]);
      card.appendChild(actions);
      return card;
    }

    function render() {
      container.innerHTML = "";
      container.classList.add("quiz");
      container.appendChild(renderBar());
      if (!state.questions.length) {
        container.appendChild(h("div", { class: "q-card", text: "No questions in this set yet." }));
        return;
      }
      var prog = h("div", { class: "quiz-progress" }, [h("i")]);
      var doneCount = state.mode === "study" ? Object.keys(state.checked).length
        : state.questions.filter(function (q) { return (state.answers[q.id] || []).length === q.select; }).length;
      prog.firstChild.style.width = Math.round(100 * (state.finished ? 1 : doneCount / state.questions.length)) + "%";
      container.appendChild(prog);

      if (state.finished && !state.reviewing) {
        container.appendChild(renderResult());
        container.appendChild(renderNavigator());
        return;
      }
      var q = state.questions[state.cursor];
      var feedback = state.reviewing || (state.mode === "study" && state.checked[q.id]);
      container.appendChild(renderQuestion(q, feedback));
      if (state.mode === "timed" || state.reviewing) container.appendChild(renderNavigator());
    }

    /* keyboard: A–E or 1–5 pick an option, Enter activates the primary button */
    container.addEventListener("keydown", function (ev) {
      if (ev.target && /^(INPUT|TEXTAREA|SELECT)$/.test(ev.target.tagName)) return;
      var k = ev.key.toUpperCase();
      var idx = LETTERS.indexOf(k);
      if (idx === -1 && /^[1-8]$/.test(k)) idx = +k - 1;
      var opts = container.querySelectorAll(".q-opt:not([disabled])");
      if (idx >= 0 && idx < opts.length) { opts[idx].click(); ev.preventDefault(); refocus(); }
      else if (ev.key === "Enter" && !(ev.target && ev.target.tagName === "BUTTON")) {
        var primary = container.querySelector(".q-actions .btn.primary:not([disabled])");
        if (primary) { primary.click(); ev.preventDefault(); refocus(); }
      }
    });
    function refocus() { container.focus({ preventScroll: true }); }
    container.setAttribute("tabindex", "0");
    container.style.outline = "none";

    start();
  }

  SAA.quiz = {
    mount: mount,
    mountAll: function () {
      Array.prototype.forEach.call(document.querySelectorAll("[data-quiz]"), function (node) {
        var id = node.getAttribute("data-quiz");
        var bank = (window.SAA_QUIZ || {})[id];
        if (!bank) { node.textContent = "Quiz data for " + id + " did not load."; return; }
        bank.id = id;
        mount(node, bank);
      });
    }
  };
})();
