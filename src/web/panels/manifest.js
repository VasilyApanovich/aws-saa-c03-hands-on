// The panels Courtside shows, in display order. Owned by the shell; lab authors
// write panels/<id>.js and do not edit this list. `lab` is the lab that adds the
// panel's API route; `teaser` says, in one line, what the panel will show.
window.COURTSIDE_PANELS = [
  {
    id: "scoreboard",
    title: "Scoreboard",
    lab: 0,
    teaser: "Every game of the season: final scores, and live scores while a game is on.",
  },
  {
    id: "stats",
    title: "Team stats",
    lab: 4,
    teaser: "Season averages for each team, served by the stats API on Lambda.",
  },
  {
    id: "plays",
    title: "Play-by-play",
    lab: 5,
    teaser: "Each shot, foul and turnover of a game, arriving through SNS and SQS.",
  },
  {
    id: "film",
    title: "Game film",
    lab: 6,
    teaser: "The film archive in S3: every uploaded game film and its versions.",
  },
  {
    id: "standings",
    title: "Standings",
    lab: 7,
    teaser: "Wins, losses and games behind, computed in the league database on Aurora.",
  },
  {
    id: "shots",
    title: "Shot chart",
    lab: 11,
    teaser: "Where each team scores from, queried from the data lake with Athena.",
  },
];
