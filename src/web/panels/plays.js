// Play-by-play panel (Lab 5). Picks the game to show from GET /api/scores (Lab 0):
// a live game if there is one (the most recently updated), otherwise the game played
// most recently. Then reads GET /api/plays/{game_id}?limit=12: { game_id, count,
// plays: [{ seq, period, clock, type, team, player, text, home_score, away_score,
// points? }], official: { type, text, by, decided_at } | null }, newest first.
// Refreshes every 5 s, so a game that tools/lab05.py play is sending fills in live.
(function () {
  "use strict";

  var STYLE = [
    ".plays-head{display:flex;justify-content:space-between;align-items:baseline;gap:8px;flex-wrap:wrap;margin:0 0 8px}",
    ".plays-score{font-family:var(--cs-mono);font-variant-numeric:tabular-nums;font-weight:700}",
    ".plays-live{color:var(--cs-bad);font-weight:700;font-size:.75rem;letter-spacing:.06em}",
    ".plays-list{margin:0;padding:0;list-style:none;font-size:.875rem}",
    ".plays-list li{display:grid;grid-template-columns:auto 1fr auto;gap:8px;padding:6px 0;border-bottom:1px solid var(--cs-border);align-items:baseline}",
    ".plays-list li:last-child{border-bottom:0}",
    ".plays-when{font-family:var(--cs-mono);font-size:.75rem;color:var(--cs-muted);white-space:nowrap}",
    ".plays-text{min-width:0;overflow-wrap:anywhere}",
    ".plays-scoring .plays-text{font-weight:600}",
    ".plays-flagged .plays-text{color:var(--cs-warn)}",
    ".plays-pts{font-family:var(--cs-mono);font-variant-numeric:tabular-nums;color:var(--cs-muted);white-space:nowrap}",
    ".plays-official{margin:10px 0 0;font-size:.8rem}"
  ].join("\n");

  var SHOWN = 12;

  function pickGame(games) {
    var byUpdate = function (a, b) { return String(b.updated_at || "").localeCompare(String(a.updated_at || "")); };
    var live = games.filter(function (g) { return g.status === "live"; }).sort(byUpdate);
    if (live.length) return live[0];
    var played = games.filter(function (g) { return g.status === "final"; }).sort(byUpdate);
    return played.length ? played[0] : null;
  }

  function when(p) {
    var q = p.period > 4 ? "OT" + (p.period - 4) : "Q" + p.period;
    return q + " " + (p.clock || "");
  }

  Courtside.panel({
    id: "plays",
    title: "Play-by-play",
    lab: 5,
    probe: "/api/plays/g001",
    refreshSeconds: 5,

    render: async function (el, api, ctx) {
      var h = ctx.h;
      var scores = await api.get("/api/scores");
      var game = pickGame((scores && Array.isArray(scores.games)) ? scores.games : []);
      if (!game) {
        el.replaceChildren(h("p", { class: "cs-empty" },
          "No game has been played yet. python tools/lab05.py play sends one through the pipeline."));
        return;
      }
      var data = await api.get("/api/plays/" + encodeURIComponent(game.game_id) + "?limit=" + SHOWN);
      var plays = Array.isArray(data.plays) ? data.plays : [];
      var away = ctx.teams[game.away], home = ctx.teams[game.home];
      var awayName = away ? away.name : game.away, homeName = home ? home.name : game.home;

      var head = h("div", { class: "plays-head" },
        h("span", null,
          h("span", { class: "cs-team", "data-team": game.away }, awayName),
          h("span", { class: "cs-muted" }, " at "),
          h("span", { class: "cs-team", "data-team": game.home }, homeName)),
        h("span", null,
          game.status === "live" ? h("span", { class: "plays-live" }, "LIVE ") : h("span", { class: "cs-muted" }, "Final "),
          h("span", { class: "plays-score" }, game.away_score + "-" + game.home_score)));

      var parts = [h("style", null, STYLE), head];
      if (!plays.length) {
        parts.push(h("p", { class: "cs-empty" },
          "No plays stored for " + game.game_id + " yet. They appear here as the plays consumer stores them."));
      } else {
        parts.push(h("ul", { class: "plays-list" }, plays.map(function (p) {
          var cls = p.type === "flagged" ? "plays-flagged" : (p.points ? "plays-scoring" : "");
          return h("li", { class: cls },
            h("span", { class: "plays-when" }, when(p)),
            h("span", { class: "plays-text" }, p.text || p.type),
            h("span", { class: "plays-pts" }, p.away_score + "-" + p.home_score));
        })));
      }
      if (data.official) {
        parts.push(h("p", { class: "plays-official cs-muted" }, data.official.text +
          (data.official.by && data.official.by !== "nobody" ? " (" + data.official.by + ")" : "")));
      } else if (game.status === "final") {
        parts.push(h("p", { class: "plays-official cs-muted" }, "Waiting for the league office to confirm the result."));
      }
      parts.push(h("p", { class: "cs-muted plays-official" }, game.game_id + " · newest first · refreshes every 5 s"));
      el.replaceChildren.apply(el, parts);
    }
  });
})();
