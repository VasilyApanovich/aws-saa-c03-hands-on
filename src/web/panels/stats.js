// Lab 4: team stats, served by the shared stats service on Lambda (GET /api/stats…).
(function () {
  "use strict";

  function pct(v) {
    return typeof v === "number" ? (v * 100).toFixed(1) + "%" : "–";
  }

  Courtside.panel({
    id: "stats",
    title: "Team stats",
    lab: 4,
    probe: "/api/stats",
    refreshSeconds: 120,

    async render(el, api, ctx) {
      const { h, teams } = ctx;
      const data = ctx.data || {};
      const rows = data.standings || [];
      if (!rows.length) {
        el.replaceChildren(h("p", { class: "cs-empty" }, "No standings yet. The season file fills this table."));
        return;
      }

      const detail = h("div", { class: "stats-detail", "aria-live": "polite" },
        h("p", { class: "cs-muted" }, "Pick a team for its season averages."));
      const footer = h("p", { class: "cs-muted" }, "Season " + (data.season || "") + ".");

      const show = async (teamId) => {
        const name = (teams[teamId] && teams[teamId].name) || teamId;
        detail.replaceChildren(h("p", { class: "cs-muted" }, "Loading " + name + "…"));
        try {
          const t = await api.get("/api/stats/" + encodeURIComponent(teamId));
          const s = t.stats || {};
          const scorers = (s.top_scorers || []).slice(0, 3);
          detail.replaceChildren(
            h("p", null, h("span", { class: "cs-team", "data-team": teamId }, t.name || name),
              " · ", h("span", { class: "cs-muted" }, t.arena || "")),
            h("div", { class: "cs-stats" },
              h("div", { class: "cs-stat" }, h("b", null, s.ppg), h("span", null, "points per game")),
              h("div", { class: "cs-stat" }, h("b", null, s.opp_ppg), h("span", null, "allowed")),
              h("div", { class: "cs-stat" }, h("b", null, pct(s.fg_pct)), h("span", null, "field goals")),
              h("div", { class: "cs-stat" }, h("b", null, pct(s.fg3_pct)), h("span", null, "threes"))),
            scorers.length
              ? h("ul", { class: "cs-list" }, scorers.map((p) =>
                  h("li", null, p.name, " ", h("span", { class: "cs-muted" }, p.ppg + " ppg"))))
              : null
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
              h("th", { class: "cs-num" }, "W"), h("th", { class: "cs-num" }, "L"), h("th", null, ""))),
            h("tbody", null, rows.map((r) => {
              const team = teams[r.team] || { name: r.team };
              return h("tr", null,
                h("td", { class: "cs-num" }, r.rank),
                h("td", null, h("span", { class: "cs-team", "data-team": r.team }, team.name)),
                h("td", { class: "cs-num" }, r.wins),
                h("td", { class: "cs-num" }, r.losses),
                h("td", { class: "cs-num" },
                  h("button", { type: "button", class: "cs-btn cs-btn-quiet", onclick: () => show(r.team) }, "Stats")));
            })))),
        detail,
        footer
      );

      try {
        const who = await api.get("/api/whoami", { timeoutMs: 4000 });
        footer.textContent = "Season " + (data.season || "") + " · served by " + (who.compute || "?") +
          (who.function_version ? ", version " + who.function_version : "") + ".";
      } catch (err) {
        // whoami is decoration; the table is the panel.
      }
    },
  });
})();
