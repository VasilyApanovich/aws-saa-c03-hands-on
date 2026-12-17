# Courtside web app: the panel contract

`src/web/` is Courtside's front end: static HTML, CSS and JavaScript with no build step and no dependencies. The shell (`index.html`, `app.js`, `styles.css`) draws one card per entry in `panels/manifest.js` and loads `panels/<id>.js` for each. A lab with a panel writes that one file and its fixtures; it never edits the shell, the manifest or `config.js`.

| Panel id | Lab | Probe route it should use |
|---|---|---|
| `scoreboard` | 0 | `/api/scores` |
| `stats` | 4 | `/api/stats` |
| `plays` | 5 | `/api/plays/{game_id}` with a real id, e.g. `/api/plays/g001` |
| `film` | 6 | `/api/film` |
| `standings` | 7 | `/api/standings` |
| `shots` | 11 | `/api/shots/zones` |

## What you write

- `src/web/panels/<id>.js`: one call to `Courtside.panel(...)`, wrapped in an IIFE.
- `src/web/dev-fixtures/<id>/routes.json` and the JSON files it names (see "Fixtures").

## Registration

```js
Courtside.panel({
  id: "standings",          // required; must match the manifest entry
  title: "Standings",       // optional; overrides the manifest title once the script loads
  lab: 7,                   // optional; if given, must equal the manifest's lab
  probe: "/api/standings",  // required; a concrete GET path starting with /api/
  refreshSeconds: 30,       // optional; re-probe and re-render every N seconds (minimum 5)
  render(el, api, ctx) {},  // required; draws the live panel (below)
});
```

Paths are always written exactly as in the route table, starting with `/api/`. The shell maps them onto the API base from `config.js` (`window.COURTSIDE_CONFIG.api`), which is the full API address plus `/api` in Lab 0 and plain `/api` behind CloudFront from Lab 8. Your panel never sees the difference.

## The probe and the four states

On load the shell sends `GET <probe>`:

| Probe result | Card shows |
|---|---|
| Script `panels/<id>.js` missing, or probe answers **404 or 403** | **Not built yet**: "Lab N adds this", the manifest teaser, and what was missing. A "Check again" button re-probes. |
| Waiting | **Loading**: a skeleton the same size as the card, so nothing jumps. |
| **2xx with JSON** | **Live**: the shell calls your `render`. |
| Any other status, a timeout (8 s), a network failure, a non-JSON body, or `render` throws | **Error**: the status, a one-line hint for a learner, the path, and a Retry button. |

So the probe must be the route your lab adds, and it must answer 200 when the lab is deployed, even with no data (return an empty list, not 404).

## `render(el, api, ctx)`

- `el`: an empty `<div>` inside the card body, already in the page, with 14px padding. On a refresh it is the **same element** with your previous content in it: replace it (`el.replaceChildren(...)`), do not append.
- `api`: the helper below.
- `ctx` (frozen):
  - `ctx.data`: the parsed JSON of the probe response, so you need not fetch it again.
  - `ctx.refresh`: `false` on the first render, `true` on an interval refresh.
  - `ctx.panel`: `{ id, title, lab }`.
  - `ctx.h`, `ctx.escape`, `ctx.teams`: the same as `Courtside.h`, `Courtside.escape`, `Courtside.teams`.

`render` may return nothing or a Promise; the shell waits for it. If it throws or rejects, the card shows the error state (with the HTTP status when the error is an `ApiError`). During a refresh a failure keeps your last content on screen and marks the status "Update failed". Refreshes pause while the tab is hidden and catch up when it is shown again.

## `api`

- `api.get(path, { timeoutMs })` → `Promise<parsed JSON>`. `path` starts with `/api/`. Default timeout 8000 ms.
- On failure it rejects with `Courtside.ApiError`: `status` (HTTP status, or `0` with no answer), `kind` (`"http"`, `"timeout"`, `"network"`, `"json"`), `path`, `url`, `body` (parsed error body, text, or `null`), `message`.
- `api.url(path)` → the full URL; `api.base` → the configured base.

Only `GET` is offered. Writes need IAM signing or a sign-in, which is the lab tool's job, not the page's.

## Helpers on `window.Courtside`

- `escape(value)` → string with `& < > " '` replaced by entities; `null`/`undefined` become `""`.
- `h(tag, attrs?, ...children)` → an element. Children that are strings or numbers become **text nodes**, never HTML; arrays are flattened; `null`, `undefined` and `false` are skipped. `attrs` is an object: `class`, any attribute (`true` → present, `false`/`null` → absent), and `onclick`-style keys with a function become listeners.
  `h("td", { class: "cs-num" }, row.points)` → `<td class="cs-num">104</td>`
- `teams`: `{ falcons, comets, tide, pioneers }`, each `{ id, name, short, arena }`, matching `tools/gamesim.py`.
- `ApiError`: the error class above, for `instanceof` checks.

## Styling

Use these variables, never your own colours (they switch with light and dark mode):

| Variable | Use |
|---|---|
| `--cs-text`, `--cs-muted` | Text, secondary text |
| `--cs-surface`, `--cs-surface-2`, `--cs-border` | Card background, inset background, rules |
| `--cs-accent`, `--cs-accent-soft` | Links, highlights, selected things |
| `--cs-good`, `--cs-bad`, `--cs-warn` | Win/up, loss/down/failure, caution |
| `--cs-board`, `--cs-lamp` | The dark scoreboard plate and its amber digits |
| `--cs-team-falcons`, `--cs-team-comets`, `--cs-team-tide`, `--cs-team-pioneers` | Team colours (charts, markers) |
| `--cs-font`, `--cs-mono`, `--cs-radius`, `--cs-radius-sm`, `--cs-gap` | Type and spacing |

Utility classes:

| Class | Gives |
|---|---|
| `cs-table` | Compact data table; put it inside `cs-scroll` if it may be wider than 380px |
| `cs-scroll` | Horizontal scroll container that runs to the card's edges |
| `cs-num` | Tabular, right-aligned numbers (cells and headers) |
| `cs-muted` | Secondary text |
| `cs-list` | Unstyled list with dividers |
| `cs-stats` + `cs-stat` | A row of stat tiles: `<div class="cs-stat"><b>104</b><span>points</span></div>` |
| `cs-team` + `data-team="<id>"` | Team name with its colour chip; `data-team` alone sets `--cs-team` for your own marks |
| `cs-empty` | Centred "nothing here yet" message |
| `cs-btn`, `cs-btn cs-btn-quiet` | Buttons (use real `<button type="button">`) |

## Rules

1. No dependencies, no CDN, no fetches outside `api.get`, no build step.
2. No globals: wrap the file in `(function () { "use strict"; … })();`. The only thing you touch on `window` is `Courtside.panel`.
3. Never put API data into `innerHTML` unescaped. Build with `h(...)` (text is always safe) or pass every value through `escape(...)`. Do not put API data into `href`/`src` without checking it.
4. Works at 380px wide: wrap wide tables in `cs-scroll`, let SVG scale with a `viewBox`.
5. Colours only from the `--cs-*` variables; style only inside your `el` (prefix any class you add with your panel id).
6. Show real data from the platform. An empty answer gets a `cs-empty` line that says what will fill it.
7. Every interactive thing is a real `<button>` or link with visible focus (the shell's focus ring applies automatically).

## Fixtures

`src/web/dev-fixtures/<id>/routes.json` maps route patterns to JSON files in the same directory:

```json
{
  "$comment": "Keys starting with $ are ignored.",
  "/api/scores": "scores.json",
  "/api/scores/{game_id}": "games/{game_id}.json",
  "/api/scores/g024": { "status": 503, "file": "unavailable.json" },
  "/api/scores/g023": { "status": 500 }
}
```

- A key is a GET path pattern. `{name}` matches one path segment made of letters, digits, `_` and `-`, and is substituted into the file name. The query string is ignored.
- A value is a file name relative to the panel's directory, or an object with `status` (default 200) and optional `file` (without one the body is `{"message": "<reason>"}`). Use it to preview the error state.
- Literal patterns win over patterns with parameters. A pattern that matches but whose file does not exist answers 404, as does every path no panel claims: that is how the preview shows "Not built yet".
- Make the data with `tools/gamesim.py` (teams, `schedule()`, `simulate_game`, `box_score`) so names and numbers match the rest of the course, and shape it exactly like your real route's response.
- Files are re-read on every request; edit and reload.

## Preview

```sh
python tools/webdev.py                    # http://127.0.0.1:8770/
python tools/webdev.py --latency-ms 800   # see the loading state
python tools/webdev.py --missing standings # force 404 for one panel's routes: "Not built yet"
```

It serves `src/web/` with the committed `config.js` (`api: "/api"`) and answers `GET /api/…` from every panel's fixtures. Check your panel in all four states (`--missing` for not built, a `status` entry for error), in light and dark mode, and at 380px.

## Worked example

A made-up panel `example` that lists the four arenas. It is not a real file; copy its shape.

`src/web/dev-fixtures/example/routes.json`:

```json
{
  "/api/example/teams": "teams.json",
  "/api/example/teams/{team}": "teams/{team}.json"
}
```

`src/web/dev-fixtures/example/teams.json` (one entry shown; the real file has all four teams):

```json
{ "teams": [ { "id": "falcons", "name": "Falcons", "short": "FAL", "arena": "Ridgeline Dome" } ] }
```

`src/web/panels/example.js`:

```js
(function () {
  "use strict";

  Courtside.panel({
    id: "example",
    title: "Arenas",
    lab: 0,
    probe: "/api/example/teams",
    refreshSeconds: 60,

    async render(el, api, ctx) {
      const { h } = ctx;
      const teams = (ctx.data && ctx.data.teams) || [];
      if (!teams.length) {
        el.replaceChildren(h("p", { class: "cs-empty" }, "No teams yet. Seeding the league fills this list."));
        return;
      }

      const detail = h("p", { class: "cs-muted", "aria-live": "polite" }, "Pick a team to see its roster size.");
      const show = async (team) => {
        detail.textContent = "Loading " + team.name + "…";
        try {
          const full = await api.get("/api/example/teams/" + encodeURIComponent(team.id));
          detail.textContent = full.name + ": " + full.roster.length + " players";
        } catch (err) {
          detail.textContent = "Could not load " + team.name + (err.status ? " (" + err.status + ")" : "");
        }
      };

      el.replaceChildren(
        h("div", { class: "cs-scroll" },
          h("table", { class: "cs-table" },
            h("thead", null, h("tr", null, h("th", null, "Team"), h("th", null, "Arena"), h("th", null, ""))),
            h("tbody", null, teams.map((t) =>
              h("tr", null,
                h("td", null, h("span", { class: "cs-team", "data-team": t.id }, t.name)),
                h("td", null, t.arena),
                h("td", { class: "cs-num" },
                  h("button", { type: "button", class: "cs-btn cs-btn-quiet", onclick: () => show(t) }, "Roster"))))))),
        detail
      );
    },
  });
})();
```

With these in place (and `example` in the manifest, which only the shell owner adds), `python tools/webdev.py` shows the panel live; `--missing example` shows it as not built.
