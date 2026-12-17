// Courtside shell: draws a card for every panel in panels/manifest.js, loads
// panels/<id>.js for each, probes the panel's API route and shows one of four
// states: loading, not built yet, live (drawn by the panel) or error.
// The panel contract is src/web/README.md. No dependencies, no build step.
(function () {
  "use strict";

  const config = window.COURTSIDE_CONFIG || {};
  const manifest = Array.isArray(window.COURTSIDE_PANELS) ? window.COURTSIDE_PANELS : [];
  const API_BASE = String(config.api || "/api").replace(/\/+$/, "");
  const TIMEOUT_MS = Number(config.timeoutMs) > 0 ? Number(config.timeoutMs) : 8000;
  const MIN_REFRESH_S = 5;

  // ------------------------------------------------------------ helpers

  const ESCAPES = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };

  /** Text made safe for innerHTML: & < > " ' become entities. null/undefined become "". */
  function escape(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, (c) => ESCAPES[c]);
  }

  /**
   * Build an element. h("td", { class: "cs-num" }, 42) -> <td class="cs-num">42</td>
   * attrs is optional. Strings and numbers become text nodes (never parsed as HTML);
   * arrays are flattened; null, undefined and false are skipped. An attribute whose
   * name starts with "on" and whose value is a function becomes an event listener.
   */
  function h(tag, attrs, ...children) {
    const el = document.createElement(tag);
    if (attrs != null && (typeof attrs !== "object" || attrs instanceof Node || Array.isArray(attrs))) {
      children.unshift(attrs);
      attrs = null;
    }
    if (attrs) {
      for (const [key, value] of Object.entries(attrs)) {
        if (value == null || value === false) continue;
        if (key.startsWith("on") && typeof value === "function") {
          el.addEventListener(key.slice(2).toLowerCase(), value);
        } else if (key === "class") {
          el.className = String(value);
        } else {
          el.setAttribute(key, value === true ? "" : String(value));
        }
      }
    }
    append(el, children);
    return el;
  }

  function append(el, children) {
    for (const child of children) {
      if (child == null || child === false) continue;
      if (Array.isArray(child)) append(el, child);
      else el.appendChild(child instanceof Node ? child : document.createTextNode(String(child)));
    }
  }

  const TEAMS = Object.freeze({
    falcons: Object.freeze({ id: "falcons", name: "Falcons", short: "FAL", arena: "Ridgeline Dome" }),
    comets: Object.freeze({ id: "comets", name: "Comets", short: "COM", arena: "Starfield Pavilion" }),
    tide: Object.freeze({ id: "tide", name: "Tide", short: "TID", arena: "Harborfront Arena" }),
    pioneers: Object.freeze({ id: "pioneers", name: "Pioneers", short: "PIO", arena: "Frontier Fieldhouse" }),
  });

  // ------------------------------------------------------------ api

  const PHRASES = {
    400: "Bad Request", 401: "Unauthorized", 403: "Forbidden", 404: "Not Found", 405: "Method Not Allowed",
    408: "Request Timeout", 429: "Too Many Requests", 500: "Internal Server Error", 502: "Bad Gateway",
    503: "Service Unavailable", 504: "Gateway Timeout",
  };

  /** A failed API call. status is the HTTP status, or 0 when there was no HTTP answer. */
  class ApiError extends Error {
    constructor(message, { status = 0, kind = "http", url = "", path = "", body = null } = {}) {
      super(message);
      this.name = "ApiError";
      this.status = status; // HTTP status, 0 if none
      this.kind = kind; // "http" | "timeout" | "network" | "json"
      this.url = url; // the full URL that was requested
      this.path = path; // the route path the panel asked for, e.g. "/api/scores"
      this.body = body; // parsed JSON error body, or text, or null
    }
  }

  /** "/api/scores" -> "<base>/scores". Paths must start with /api/, exactly as in the route table. */
  function url(path) {
    if (typeof path !== "string" || !(path === "/api" || path.startsWith("/api/"))) {
      throw new TypeError('Courtside.api paths start with "/api/", got ' + JSON.stringify(path));
    }
    return API_BASE + path.slice(4);
  }

  async function get(path, { timeoutMs = TIMEOUT_MS } = {}) {
    const target = url(path);
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    const info = { url: target, path };
    let res, text;
    try {
      res = await fetch(target, { headers: { Accept: "application/json" }, signal: controller.signal });
      text = await res.text();
    } catch (err) {
      if (controller.signal.aborted) {
        throw new ApiError("No answer within " + timeoutMs / 1000 + " s", { ...info, kind: "timeout" });
      }
      throw new ApiError("Could not reach the API", { ...info, kind: "network" });
    } finally {
      clearTimeout(timer);
    }
    let body = null;
    if (text) {
      try {
        body = JSON.parse(text);
      } catch (err) {
        if (res.ok) {
          throw new ApiError("The answer was not JSON", { ...info, kind: "json", status: res.status, body: text });
        }
        body = text;
      }
    }
    if (!res.ok) {
      const phrase = res.statusText || PHRASES[res.status] || "";
      throw new ApiError((res.status + " " + phrase).trim(), { ...info, status: res.status, body });
    }
    return body;
  }

  const api = Object.freeze({ get, url, base: API_BASE, timeoutMs: TIMEOUT_MS });

  function hintFor(err) {
    if (!(err instanceof ApiError)) {
      return "The route answered, but the panel's own code failed while drawing it. The browser console has the details.";
    }
    if (err.kind === "network") {
      return "The browser could not reach " + API_BASE + ". Check the address in config.js, and that the API allows this site's origin (CORS).";
    }
    if (err.kind === "timeout") {
      return "Nothing came back in time. A cold start or a paused database can be slow on the first request; retry.";
    }
    if (err.kind === "json") {
      return "Something answered, but not with JSON. Is config.js pointing at the API rather than at the website?";
    }
    const s = err.status;
    if (s === 401) return "The route wants credentials. Public read routes should not; check the route's authorization.";
    if (s === 403) return "Access was denied for this request. Check the route's authorization and any resource policy in front of it.";
    if (s === 404) return "The panel's probe route exists, but this follow-up path does not. Check the path the panel asks for.";
    if (s === 429) return "Throttled: the API's rate limit was reached. Wait a few seconds, then retry.";
    if (s === 500) return "The function behind the route raised an error. Its CloudWatch log group has the traceback.";
    if (s === 502) return "API Gateway got no usable answer from the integration: a crash, a timeout or a malformed response. Check the function's logs.";
    if (s === 503) return "The service behind the route is unavailable or overloaded. Retry in a moment.";
    if (s === 504) return "The integration took longer than the API is willing to wait. Check the function's duration and timeout.";
    if (s >= 500) return "The server side failed. Check the logs of whatever serves this route.";
    return "The route refused the request. Check the path and parameters the panel sends.";
  }

  // ------------------------------------------------------------ cards

  const board = document.getElementById("panels");
  const slots = new Map();
  const pad2 = (n) => String(n).padStart(2, "0");

  function makeSlot(meta) {
    const titleId = "panel-" + meta.id + "-title";
    const status = h("span", { class: "panel-status", role: "status" });
    const body = h("div", { class: "panel-body" });
    const card = h(
      "article",
      { class: "panel", "data-panel": meta.id, "aria-labelledby": titleId },
      h("header", { class: "panel-head" },
        h("span", { class: "panel-lab", title: "Added in Lab " + meta.lab }, "L" + pad2(meta.lab)),
        h("h2", { class: "panel-title", id: titleId }, meta.title),
        status),
      body
    );
    return { meta, card, status, body, def: null, problem: null, content: null, runs: 0, timer: null, due: false, state: "" };
  }

  function setState(slot, state, label, title) {
    slot.state = state;
    slot.card.dataset.state = state;
    slot.card.setAttribute("aria-busy", state === "loading" ? "true" : "false");
    slot.status.textContent = label;
    if (title) slot.status.title = title;
    else slot.status.removeAttribute("title");
    updateTally();
  }

  function showLoading(slot) {
    slot.content = null;
    slot.body.replaceChildren(
      h("div", { class: "skeleton", "aria-hidden": "true" },
        h("span", { class: "skeleton-line w-80" }),
        h("span", { class: "skeleton-line w-60" }),
        h("span", { class: "skeleton-line w-90" }),
        h("span", { class: "skeleton-line w-40" }))
    );
    setState(slot, "loading", "Loading");
  }

  function showMissing(slot, reason) {
    stopTimer(slot);
    slot.content = null;
    const { meta } = slot;
    const why = reason === "script"
      ? ["panels/" + meta.id + ".js is not on the site yet."]
      : [h("code", null, "GET " + reason.path), " answered " + reason.status + ": the route is not deployed yet."];
    slot.body.replaceChildren(
      h("div", { class: "roadmap" },
        h("div", { class: "roadmap-lab", "aria-hidden": "true" },
          h("span", { class: "roadmap-lab-label" }, "Lab"),
          h("span", { class: "roadmap-lab-num" }, pad2(meta.lab))),
        h("div", { class: "roadmap-text" },
          h("p", { class: "roadmap-title" }, "Not built yet: Lab " + meta.lab + " adds this"),
          h("p", { class: "roadmap-teaser" }, meta.teaser),
          h("p", { class: "roadmap-why" }, why),
          reason === "script" ? null
            : h("button", { type: "button", class: "cs-btn cs-btn-quiet", onclick: () => run(slot) }, "Check again")))
    );
    setState(slot, "missing", "Not built yet");
  }

  function faultHeadline(err) {
    if (err instanceof ApiError) {
      if (err.kind === "http") return [String(err.status), PHRASES[err.status] || err.message.replace(/^\d+\s*/, "") || "Error"];
      if (err.kind === "timeout") return ["—", "No answer"];
      if (err.kind === "network") return ["—", "Unreachable"];
      if (err.kind === "json") return [String(err.status), "Not JSON"];
    }
    return ["!", "Panel code failed"];
  }

  function showError(slot, err, where) {
    stopTimer(slot);
    slot.content = null;
    const [code, phrase] = faultHeadline(err);
    const path = err instanceof ApiError ? err.path : null;
    slot.body.replaceChildren(
      h("div", { class: "fault" },
        h("p", { class: "fault-code" }, h("span", { class: "fault-num" }, code), " ", h("span", null, phrase)),
        h("p", { class: "fault-hint" }, where || hintFor(err)),
        path ? h("p", { class: "fault-where" }, h("code", null, "GET " + path), " via ", h("code", null, API_BASE || "/")) : null,
        !(err instanceof ApiError) && err && err.message ? h("p", { class: "fault-where" }, h("code", null, String(err.message))) : null,
        h("button", { type: "button", class: "cs-btn", onclick: () => run(slot) }, "Retry"))
    );
    setState(slot, "error", err instanceof ApiError && err.status ? "Error " + err.status : "Error");
  }

  function updateTally() {
    const live = [...slots.values()].filter((s) => s.state === "live").length;
    const el = document.getElementById("tally-live");
    if (el) el.textContent = String(live);
  }

  // ------------------------------------------------------------ lifecycle

  function stopTimer(slot) {
    clearTimeout(slot.timer);
    slot.timer = null;
    slot.due = false;
  }

  function schedule(slot) {
    stopTimer(slot);
    const seconds = Number(slot.def.refreshSeconds);
    if (!(seconds > 0) || slot.state !== "live") return;
    slot.timer = setTimeout(() => {
      slot.timer = null;
      if (document.hidden) slot.due = true; // picked up when the tab is visible again
      else run(slot, { refresh: true });
    }, Math.max(MIN_REFRESH_S, seconds) * 1000);
  }

  function liveLabel(slot) {
    const s = Number(slot.def.refreshSeconds);
    return s > 0 ? "Live · " + Math.max(MIN_REFRESH_S, s) + " s" : "Live";
  }

  /** Probe the panel's route, then render. refresh=true keeps the current content on screen. */
  async function run(slot, { refresh = false } = {}) {
    stopTimer(slot);
    const token = ++slot.runs;
    const { def } = slot;
    if (!refresh) showLoading(slot);

    let data;
    try {
      data = await api.get(def.probe);
    } catch (err) {
      if (token !== slot.runs) return;
      if (err instanceof ApiError && err.kind === "http" && (err.status === 404 || err.status === 403)) {
        showMissing(slot, { path: def.probe, status: err.status });
      } else if (refresh && slot.content) {
        setState(slot, "live", "Update failed" + (err.status ? " · " + err.status : ""), hintFor(err));
        schedule(slot);
      } else {
        showError(slot, err);
      }
      return;
    }
    if (token !== slot.runs) return;

    if (!slot.content) {
      slot.content = h("div", { class: "panel-content" });
      slot.body.replaceChildren(slot.content);
    }
    const ctx = Object.freeze({
      data,
      refresh,
      panel: Object.freeze({ id: slot.meta.id, title: slot.meta.title, lab: slot.meta.lab }),
      h,
      escape,
      teams: TEAMS,
    });
    try {
      await def.render(slot.content, api, ctx);
    } catch (err) {
      if (token !== slot.runs) return;
      console.error("[courtside] panel " + slot.meta.id + " failed to render:", err);
      if (refresh) {
        setState(slot, "live", "Update failed" + (err && err.status ? " · " + err.status : ""), hintFor(err));
        schedule(slot);
      } else {
        showError(slot, err);
      }
      return;
    }
    if (token !== slot.runs) return;
    setState(slot, "live", liveLabel(slot), "Updated " + new Date().toLocaleTimeString());
    schedule(slot);
  }

  document.addEventListener("visibilitychange", () => {
    if (document.hidden) return;
    for (const slot of slots.values()) {
      if (slot.due && slot.state === "live") {
        slot.due = false;
        run(slot, { refresh: true });
      }
    }
  });

  // ------------------------------------------------------------ registration

  /**
   * Called once by panels/<id>.js:
   * Courtside.panel({ id, title, lab, probe, render, refreshSeconds })
   */
  function panel(def) {
    const id = def && def.id;
    const slot = slots.get(id);
    if (!slot) {
      console.error("[courtside] Courtside.panel: no panel with id " + JSON.stringify(id) + " in panels/manifest.js");
      return;
    }
    if (slot.def) {
      console.error("[courtside] Courtside.panel: " + id + " registered twice; keeping the first");
      return;
    }
    const problems = [];
    if (typeof def.probe !== "string" || !def.probe.startsWith("/api/")) problems.push('probe must be a path starting with "/api/"');
    if (typeof def.render !== "function") problems.push("render must be a function");
    if (def.refreshSeconds != null && !(Number(def.refreshSeconds) > 0)) problems.push("refreshSeconds must be a positive number");
    if (def.lab != null && Number(def.lab) !== slot.meta.lab) problems.push("lab is " + def.lab + " but the manifest says " + slot.meta.lab);
    if (problems.length) {
      slot.problem = "panels/" + id + ".js: " + problems.join("; ") + ".";
      console.error("[courtside] " + slot.problem);
      return;
    }
    slot.def = Object.freeze({ ...def });
    if (def.title && def.title !== slot.meta.title) {
      slot.card.querySelector(".panel-title").textContent = def.title;
    }
  }

  function load(slot) {
    showLoading(slot);
    const script = document.createElement("script");
    script.src = "panels/" + encodeURIComponent(slot.meta.id) + ".js";
    script.async = true;
    script.onerror = () => showMissing(slot, "script");
    script.onload = () => {
      if (slot.def) return run(slot);
      showError(slot, new Error(slot.problem || "panels/" + slot.meta.id + ".js loaded but never called Courtside.panel"),
        slot.problem
          ? "The panel file registered itself with something missing or wrong."
          : "The panel file loaded but did not register. A syntax error stops a script before it runs; the browser console says where.");
    };
    document.body.appendChild(script);
  }

  // ------------------------------------------------------------ boot

  window.Courtside = Object.freeze({ panel, api, ApiError, h, escape, teams: TEAMS });

  for (const id of ["api-base", "api-base-footer"]) {
    const el = document.getElementById(id);
    if (el) {
      el.textContent = API_BASE || "/";
      el.title = "API base from config.js: " + (API_BASE || "/");
    }
  }
  const total = document.getElementById("tally-total");
  if (total) total.textContent = String(manifest.length);

  if (!manifest.length) {
    board.replaceChildren(h("p", { class: "noscript" }, "panels/manifest.js is missing or empty, so there is nothing to show."));
    return;
  }
  for (const meta of manifest) {
    const slot = makeSlot(meta);
    slots.set(meta.id, slot);
    board.appendChild(slot.card);
  }
  for (const slot of slots.values()) load(slot);
})();
