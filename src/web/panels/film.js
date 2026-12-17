// Lab 6: the game-film archive in S3, as the upload indexer recorded it (GET /api/film).
(function () {
  "use strict";

  function kb(bytes) {
    return typeof bytes === "number" ? Math.round(bytes / 1024) + " KB" : "–";
  }

  function when(iso) {
    if (!iso) { return "–"; }
    const d = new Date(iso);
    if (isNaN(d.getTime())) { return String(iso); }
    return d.toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
  }

  Courtside.panel({
    id: "film",
    title: "Game film",
    lab: 6,
    probe: "/api/film",
    refreshSeconds: 20,

    render(el, api, ctx) {
      const { h, teams } = ctx;
      const data = ctx.data || {};
      const films = data.films || [];
      const hidden = data.hidden || 0;
      const team = (id) => h("span", { class: "cs-team", "data-team": id }, (teams[id] && teams[id].short) || id || "?");
      const footer = h("p", { class: "cs-muted" },
        films.length + " film" + (films.length === 1 ? "" : "s") + " in the archive" +
        (hidden ? " · " + hidden + " hidden behind a delete marker" : "") + ".");

      if (!films.length) {
        el.replaceChildren(
          h("p", { class: "cs-empty" }, "No film yet. python tools/lab06.py upload adds some."),
          hidden ? footer : null);
        return;
      }

      el.replaceChildren(
        h("div", { class: "cs-scroll" },
          h("table", { class: "cs-table" },
            h("thead", null, h("tr", null,
              h("th", null, "Game"), h("th", null, "Teams"),
              h("th", { class: "cs-num" }, "Size"), h("th", null, "Uploaded"),
              h("th", { class: "cs-num", title: "Versions S3 keeps of this film" }, "Ver."))),
            h("tbody", null, films.map((f) =>
              h("tr", null,
                h("td", null, f.game_id, h("br"), h("span", { class: "cs-muted" }, f.date || "")),
                h("td", null, team(f.home), " v ", team(f.away)),
                h("td", { class: "cs-num" }, kb(f.size_bytes)),
                h("td", null, when(f.uploaded_at)),
                h("td", { class: "cs-num" }, f.versions == null ? "–" : f.versions)))))),
        footer
      );
    },
  });
})();
