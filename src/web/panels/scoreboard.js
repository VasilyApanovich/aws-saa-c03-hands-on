// Scoreboard panel (Lab 0). Reads GET /api/scores: { "games": [ { game_id, date,
// home, away, home_score, away_score, status, last_seq, updated_at } ] }, ordered
// by date then id. Live games first, then the latest finals, then what is next.
// Refreshes every 10 s, so a game that Lab 5's pipeline is playing moves on screen.
(function () {
  "use strict";

  var STYLE = [
    ".scoreboard-board{background:var(--cs-board);color:var(--cs-board-text);border-radius:var(--cs-radius-sm);padding:6px 12px;margin:0 0 12px}",
    ".scoreboard-head{display:flex;justify-content:space-between;align-items:baseline;gap:8px;margin:10px 0 2px;font-size:.75rem;text-transform:uppercase;letter-spacing:.06em;color:var(--cs-board-muted)}",
    ".scoreboard-game{display:grid;grid-template-columns:1fr auto;gap:2px 10px;padding:8px 0;border-bottom:1px solid var(--cs-board-2)}",
    ".scoreboard-game:last-child{border-bottom:0}",
    ".scoreboard-team{display:flex;align-items:center;gap:8px;min-width:0;font-weight:600}",
    ".scoreboard-team::before{content:'';flex:none;width:8px;height:8px;border-radius:50%;background:var(--cs-team,var(--cs-board-muted))}",
    ".scoreboard-loser{color:var(--cs-board-muted);font-weight:500}",
    ".scoreboard-pts{font-family:var(--cs-mono);font-variant-numeric:tabular-nums;font-size:1.15rem;text-align:right;color:var(--cs-lamp)}",
    ".scoreboard-pts.scoreboard-loser{color:var(--cs-board-muted)}",
    ".scoreboard-meta{grid-column:1 / -1;font-size:.75rem;color:var(--cs-board-muted)}",
    ".scoreboard-live{color:var(--cs-lamp);font-weight:700}",
    ".scoreboard-next{margin:0;padding:0;list-style:none;font-size:.875rem}",
    ".scoreboard-next li{display:flex;justify-content:space-between;gap:8px;padding:6px 0;border-bottom:1px solid var(--cs-border)}",
    ".scoreboard-next li:last-child{border-bottom:0}",
    ".scoreboard-foot{margin:10px 0 0;font-size:.75rem}"
  ].join("\n");

  var MAX_FINALS = 4;
  var MAX_NEXT = 4;

  function teamName(ctx, id) {
    var t = ctx.teams[id];
    return t ? t.name : String(id || "?");
  }

  function niceDate(iso) {
    // "2026-11-12" -> "Thu 12 Nov", without trusting the browser's time zone.
    var p = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(iso || ""));
    if (!p) return String(iso || "");
    var d = new Date(Date.UTC(+p[1], +p[2] - 1, +p[3]));
    var days = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
    var months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    return days[d.getUTCDay()] + " " + d.getUTCDate() + " " + months[d.getUTCMonth()];
  }

  function gameRow(ctx, g) {
    var h = ctx.h;
    var live = g.status === "live";
    var homeLeads = g.home_score > g.away_score;
    var awayLeads = g.away_score > g.home_score;
    // Away team on top, home below: the way a box score reads ("Falcons at Pioneers").
    function line(team, pts, behind) {
      var cls = behind && !live ? " scoreboard-loser" : "";
      return [
        h("span", { class: "scoreboard-team" + cls, "data-team": team }, teamName(ctx, team)),
        h("span", { class: "scoreboard-pts" + cls }, pts)
      ];
    }
    return h("div", { class: "scoreboard-game" },
      line(g.away, g.away_score, homeLeads),
      line(g.home, g.home_score, awayLeads),
      h("span", { class: "scoreboard-meta" },
        live ? h("span", { class: "scoreboard-live" }, "LIVE") : "Final",
        " · " + niceDate(g.date) + " · " + g.game_id));
  }

  Courtside.panel({
    id: "scoreboard",
    title: "Scoreboard",
    lab: 0,
    probe: "/api/scores",
    refreshSeconds: 10,

    render: function (el, api, ctx) {
      var h = ctx.h;
      var games = (ctx.data && Array.isArray(ctx.data.games)) ? ctx.data.games : [];
      if (!games.length) {
        el.replaceChildren(h("p", { class: "cs-empty" },
          "No games yet. Seeding the season (python tools/lab00.py seed) fills this board."));
        return;
      }
      var live = games.filter(function (g) { return g.status === "live"; });
      var finals = games.filter(function (g) { return g.status === "final"; });
      var next = games.filter(function (g) { return g.status === "scheduled"; });

      var board = h("div", { class: "scoreboard-board" });
      if (live.length) {
        board.append(h("div", { class: "scoreboard-head" }, h("span", null, "Live now"), h("span", null, live.length + " on")));
        live.forEach(function (g) { board.append(gameRow(ctx, g)); });
      }
      if (finals.length) {
        var recent = finals.slice(-MAX_FINALS).reverse();
        board.append(h("div", { class: "scoreboard-head" }, h("span", null, "Latest results"),
          h("span", null, finals.length + " played")));
        recent.forEach(function (g) { board.append(gameRow(ctx, g)); });
      }

      var parts = [
        h("style", null, STYLE),
        h("div", { class: "cs-stats" },
          h("div", { class: "cs-stat" }, h("b", null, finals.length), h("span", null, "final")),
          h("div", { class: "cs-stat" }, h("b", null, live.length), h("span", null, "live")),
          h("div", { class: "cs-stat" }, h("b", null, next.length), h("span", null, "to play"))),
        h("div", { style: "height:12px" })
      ];
      if (live.length || finals.length) parts.push(board);
      if (next.length) {
        parts.push(h("p", { class: "cs-muted", style: "margin:0 0 4px;font-size:.75rem;text-transform:uppercase;letter-spacing:.06em" }, "Next up"));
        parts.push(h("ul", { class: "scoreboard-next" }, next.slice(0, MAX_NEXT).map(function (g) {
          return h("li", null,
            h("span", null,
              h("span", { class: "cs-team", "data-team": g.away }, teamName(ctx, g.away)),
              h("span", { class: "cs-muted" }, " at "),
              h("span", { class: "cs-team", "data-team": g.home }, teamName(ctx, g.home))),
            h("span", { class: "cs-muted cs-num" }, niceDate(g.date)));
        })));
      }
      parts.push(h("p", { class: "cs-muted scoreboard-foot" },
        games.length + " games this season · refreshes every 10 s"));
      el.replaceChildren.apply(el, parts);
    }
  });
})();
