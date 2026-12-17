// Lab 7: league standings (GET /api/standings, GET /api/teams/{team}).
// The standings are computed in SQL on the league database (Aurora) by Lab 7's sync
// step and stored as a snapshot. These routes read only the snapshot, so looking at
// this panel never wakes the database; the footer says how old the snapshot is.
(function () {
  "use strict";

  const SYNC_HINT = "No standings yet. Lab 7's sync step computes them in the league database and publishes a snapshot here.";

  function pct(v) {
    return typeof v === "number" ? v.toFixed(3).replace(/^0/, "") : "–";
  }

  function when(iso) {
    if (!iso) return "unknown";
    const d = new Date(iso);
    return isNaN(d.getTime()) ? String(iso) : d.toLocaleString();
  }

  Courtside.panel({
    id: "standings",
    title: "Standings",
    lab: 7,
    probe: "/api/standings",
    refreshSeconds: 300,

    async render(el, api, ctx) {
      const { h, teams } = ctx;
      const data = ctx.data || {};
      const rows = data.standings || [];
      if (data.state === "no-snapshot" || !rows.length) {
        el.replaceChildren(h("p", { class: "cs-empty" }, SYNC_HINT));
        return;
      }

      const detail = h("div", { class: "standings-detail", "aria-live": "polite" },
        h("p", { class: "cs-muted" }, "Pick a team for its roster and results."));

      const show = async (teamId) => {
        const name = (teams[teamId] && teams[teamId].name) || teamId;
        detail.replaceChildren(h("p", { class: "cs-muted" }, "Loading " + name + "…"));
        try {
          const t = await api.get("/api/teams/" + encodeURIComponent(teamId));
          if (t.state !== "ready") {
            detail.replaceChildren(h("p", { class: "cs-muted" }, SYNC_HINT));
            return;
          }
          const results = (t.games || []).filter((g) => g.result).slice(-5);
          detail.replaceChildren(
            h("p", null, h("span", { class: "cs-team", "data-team": teamId }, t.name || name),
              " · ", h("span", { class: "cs-muted" }, (t.arena || "") + " · " + t.wins + "-" + t.losses)),
            results.length
              ? h("ul", { class: "cs-list" }, results.map((g) => {
                  const opp = (teams[g.opponent] && teams[g.opponent].name) || g.opponent;
                  return h("li", null, h("b", null, g.result), " ", g.score_for, "-", g.score_against,
                    " ", g.home ? "vs " : "at ", opp, " ", h("span", { class: "cs-muted" }, g.date));
                }))
              : h("p", { class: "cs-muted" }, "No finished games yet."),
            h("p", { class: "cs-muted" }, "Roster: " + (t.roster || []).map((p) => "#" + p.number + " " + p.name).join(", "))
          );
        } catch (err) {
          detail.replaceChildren(h("p", { class: "cs-muted" },
            "Could not load " + name + (err && err.status ? " (HTTP " + err.status + ")" : "") + "."));
        }
      };

      el.replaceChildren(
        h("div", { class: "cs-scroll" },
          h("table", { class: "cs-table" },
            h("thead", null, h("tr", null,
              h("th", { class: "cs-num" }, "#"), h("th", null, "Team"),
              h("th", { class: "cs-num" }, "W"), h("th", { class: "cs-num" }, "L"),
              h("th", { class: "cs-num" }, "Pct"), h("th", { class: "cs-num" }, "GB"), h("th", null, ""))),
            h("tbody", null, rows.map((r) => {
              const team = teams[r.team] || { name: r.name || r.team };
              return h("tr", null,
                h("td", { class: "cs-num" }, r.rank),
                h("td", null, h("span", { class: "cs-team", "data-team": r.team }, team.name)),
                h("td", { class: "cs-num" }, r.wins),
                h("td", { class: "cs-num" }, r.losses),
                h("td", { class: "cs-num" }, pct(r.pct)),
                h("td", { class: "cs-num" }, r.games_behind ? r.games_behind.toFixed(1) : "–"),
                h("td", { class: "cs-num" },
                  h("button", { type: "button", class: "cs-btn cs-btn-quiet", onclick: () => show(r.team) }, "Team")));
            })))),
        detail,
        h("p", { class: "cs-muted" }, "Season " + (data.season || "") + " · " + (data.games_counted || 0) +
          " finished games · as of " + when(data.as_of) + " (computed in the league database on Aurora).")
      );
    },
  });
})();
