// Lab 11: the shot chart (GET /api/shots/zones).
// The zone numbers come from an Athena query over the shot lake (Parquet on S3), run by
// `python tools/lab11.py publish` with the learner's credentials and stored as one S3
// object. The route only reads that object, so looking at this panel never runs a query;
// the footer says when the result was taken.
(function () {
  "use strict";

  const SVG = "http://www.w3.org/2000/svg";
  const PUBLISH_HINT = "No shot chart yet. Lab 11 queries the shot lake with Athena and publishes the result here.";
  const LABELS = {
    restricted_area: "At the rim",
    paint: "Paint",
    midrange: "Mid-range",
    corner_three: "Corner 3",
    above_break_three: "Above-the-break 3",
    free_throw: "Free throws",
  };
  let selected = null;

  // Court in feet, hoop at (25, 5.25), baseline at y = 0, looking down at one half.
  function s(tag, attrs, text) {
    const el = document.createElementNS(SVG, tag);
    Object.keys(attrs || {}).forEach((k) => el.setAttribute(k, attrs[k]));
    if (text !== undefined) el.textContent = String(text);
    return el;
  }

  function pct(z) {
    return z && z.attempts ? z.makes / z.attempts : null;
  }

  function pctText(z) {
    const p = pct(z);
    return p === null ? "–" : Math.round(p * 100) + "%";
  }

  // 30% shoots pale, 70% shoots solid: the colour carries the efficiency.
  function shade(z) {
    const p = pct(z);
    if (p === null) return "0.06";
    return Math.max(0.12, Math.min(0.9, 0.12 + (p - 0.3) * 1.95)).toFixed(2);
  }

  function court(team, zones) {
    const fill = "var(--cs-team-" + team + ", var(--cs-accent))";
    const zone = (id) => zones[id];
    const area = (d, id, extra) => s(d.tag || "path", Object.assign({
      style: "fill:" + fill + ";fill-opacity:" + shade(zone(id)) + ";stroke:var(--cs-border);stroke-width:0.25",
    }, d.attrs, extra || {}));
    const label = (x, y, id, size, rotate) => {
      const t = s("text", {
        x: x, y: y, "text-anchor": "middle", "dominant-baseline": "middle",
        style: "font:600 " + (size || 2.2) + "px var(--cs-font);fill:var(--cs-text);stroke:var(--cs-surface);" +
          "stroke-width:0.5;paint-order:stroke",
      }, pctText(zone(id)));
      if (rotate) t.setAttribute("transform", "rotate(-90 " + x + " " + y + ")");
      return t;
    };
    const svg = s("svg", { viewBox: "0 0 50 34", role: "img", width: "100%",
      "aria-label": "Shooting percentage by court zone", style: "display:block;max-width:440px;margin:0 auto" });
    svg.appendChild(s("title", {}, "Field-goal percentage by zone; darker means more accurate"));
    svg.appendChild(area({ tag: "rect", attrs: { x: 0, y: 0, width: 50, height: 34 } }, "above_break_three"));
    svg.appendChild(area({ attrs: { d: "M3 0 L3 14.2 A23.75 23.75 0 0 0 47 14.2 L47 0 Z" } }, "midrange"));
    svg.appendChild(area({ tag: "rect", attrs: { x: 0, y: 0, width: 3, height: 14.2 } }, "corner_three"));
    svg.appendChild(area({ tag: "rect", attrs: { x: 47, y: 0, width: 3, height: 14.2 } }, "corner_three"));
    svg.appendChild(area({ tag: "rect", attrs: { x: 17, y: 0, width: 16, height: 19 } }, "paint"));
    svg.appendChild(area({ attrs: { d: "M21 0 L21 5.25 A4 4 0 0 0 29 5.25 L29 0 Z" } }, "restricted_area"));
    const line = "fill:none;stroke:var(--cs-muted);stroke-width:0.3";
    svg.appendChild(s("circle", { cx: 25, cy: 19, r: 6, style: line + ";stroke-dasharray:1 1" }));
    svg.appendChild(s("circle", { cx: 25, cy: 5.25, r: 0.75, style: line }));
    svg.appendChild(s("line", { x1: 22, y1: 4, x2: 28, y2: 4, style: line }));
    svg.appendChild(label(25, 8.2, "restricted_area"));
    svg.appendChild(label(25, 14.5, "paint"));
    svg.appendChild(label(10, 9, "midrange"));
    svg.appendChild(label(40, 9, "midrange"));
    svg.appendChild(label(1.5, 7, "corner_three", 1.6, true));
    svg.appendChild(label(48.5, 7, "corner_three", 1.6, true));
    svg.appendChild(label(25, 31, "above_break_three"));
    svg.appendChild(s("text", {
      x: 25, y: 22.6, "text-anchor": "middle", "dominant-baseline": "middle",
      style: "font:1.7px var(--cs-font);fill:var(--cs-muted)",
    }, "FT " + pctText(zone("free_throw"))));
    return svg;
  }

  function when(iso) {
    if (!iso) return "unknown";
    const d = new Date(iso);
    return isNaN(d.getTime()) ? String(iso) : d.toLocaleString();
  }

  function kb(bytes) {
    if (typeof bytes !== "number") return "?";
    return bytes >= 1e6 ? (bytes / 1e6).toFixed(2) + " MB" : (bytes / 1e3).toFixed(1) + " KB";
  }

  Courtside.panel({
    id: "shots",
    title: "Shot chart",
    lab: 11,
    probe: "/api/shots/zones",
    refreshSeconds: 300,

    render(el, api, ctx) {
      const { h, teams } = ctx;
      const data = ctx.data || {};
      const rows = data.teams || [];
      if (data.state === "no-snapshot" || !rows.length) {
        el.replaceChildren(h("p", { class: "cs-empty" }, PUBLISH_HINT));
        return;
      }
      if (!selected || !rows.some((t) => t.team === selected)) selected = rows[0].team;

      const draw = () => {
        const t = rows.find((r) => r.team === selected) || rows[0];
        const zones = {};
        (t.zones || []).forEach((z) => { zones[z.zone] = z; });
        const name = (teams[t.team] && teams[t.team].name) || t.name || t.team;
        const fg = (t.zones || []).filter((z) => z.zone !== "free_throw");
        const fga = fg.reduce((a, z) => a + z.attempts, 0);
        const fgm = fg.reduce((a, z) => a + z.makes, 0);
        el.replaceChildren(
          h("div", { role: "group", "aria-label": "Team", style: "display:flex;flex-wrap:wrap;gap:6px;margin-bottom:10px" },
            rows.map((r) => h("button", {
              type: "button", class: r.team === t.team ? "cs-btn" : "cs-btn cs-btn-quiet",
              "aria-pressed": r.team === t.team ? "true" : "false",
              onclick: () => { selected = r.team; draw(); },
            }, h("span", { class: "cs-team", "data-team": r.team }, (teams[r.team] && teams[r.team].short) || r.team)))),
          h("div", { class: "cs-stats" },
            h("div", { class: "cs-stat" }, h("b", null, fga ? (100 * fgm / fga).toFixed(1) + "%" : "–"), h("span", null, "field goals")),
            h("div", { class: "cs-stat" }, h("b", null, fgm + "/" + fga), h("span", null, "made / tried")),
            h("div", { class: "cs-stat" }, h("b", null, t.games ? (t.points / t.games).toFixed(1) : "–"), h("span", null, "points a game"))),
          h("div", { "data-team": t.team, style: "margin:10px 0" }, court(t.team, zones)),
          h("p", { class: "cs-muted", style: "margin:0 0 8px" }, name + ": darker zones are more accurate."),
          h("div", { class: "cs-scroll" },
            h("table", { class: "cs-table" },
              h("thead", null, h("tr", null, h("th", null, "Zone"), h("th", { class: "cs-num" }, "Made"),
                h("th", { class: "cs-num" }, "Tried"), h("th", { class: "cs-num" }, "%"), h("th", { class: "cs-num" }, "Pts"))),
              h("tbody", null, (t.zones || []).map((z) => h("tr", null,
                h("td", null, LABELS[z.zone] || z.zone),
                h("td", { class: "cs-num" }, z.makes),
                h("td", { class: "cs-num" }, z.attempts),
                h("td", { class: "cs-num" }, pctText(z)),
                h("td", { class: "cs-num" }, z.points)))))),
          h("p", { class: "cs-muted" }, (data.shots || 0) + " shots from " + (data.games || 0) + " games · as of " +
            when(data.as_of) + " · Athena scanned " + kb(data.query && data.query.scanned_bytes) + " of Parquet.")
        );
      };
      draw();
    },
  });
})();
