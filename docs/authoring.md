# Authoring guide for Courtside pages

Courtside is a local, static study site for the AWS Certified Solutions Architect - Associate exam (SAA-C03). This guide is the contract every page follows, whoever writes it.

## The learner

An experienced software engineer who has used a few AWS services and has gaps in the rest. They learn through visuals and hands-on work, and they want to understand AWS, not memorize answers. They always want the reason behind a step or a rule.

## Voice

- Write to "you". Plain, direct, confident sentences. No filler, no hype, no emoji.
- Every rule comes with its reason. "SCPs never grant permissions, because they are a filter applied on top of whatever IAM grants" beats "SCPs never grant permissions".
- Define an acronym the first time it appears on a page.
- Sentence case for headings. Short paragraphs. Prefer a table or a diagram to a long list of prose comparisons.
- Use the running example where it helps, and only where it helps: a fictional basketball league. Teams are the Falcons, Comets, Tide and Pioneers (ids `falcons`, `comets`, `tide`, `pioneers`). The platform is called Courtside. Roles in the story: coach, scout, league office, auditor, junior developer. Never use real leagues, teams or players.
- Write original text. Do not copy sentences from AWS documentation, and never use questions from real exams or exam-dump sites.

## Accuracy

- Check every limit, default, name and edge case against current AWS documentation (docs.aws.amazon.com) before writing it. If you cannot confirm a claim, leave it out or mark it in your report.
- Use current service names: IAM Identity Center (not AWS SSO), Amazon Data Firehose, Amazon Quick, SageMaker AI.
- Separate "what the exam asks" from "what is true in general" when they differ in emphasis, and say which is which.

## File rules

- Plain HTML, CSS and JavaScript. No build step, no frameworks, no CDNs, no web fonts, no external images. Pages must work when opened from `file://`, so: classic `<script>` tags only (no ES modules), no `fetch()` of local files.
- Never edit files in `site/assets/`. If a page needs extra styling or behaviour, put a `<style>` block in the page head and a `<script>` block at the end of the body, and prefix page-local class names (for example `iam-`).
- Colours come from the CSS variables in `site/assets/styles.css` (`--text`, `--muted`, `--surface`, `--surface-2`, `--border`, `--border-strong`, `--accent`, `--accent-soft`, `--accent-text`, `--allow`, `--allow-soft`, `--deny`, `--deny-soft`, `--info`, `--info-soft`, `--new`, `--new-soft`, `--warn`, `--warn-soft`). Never hard-code a hex colour: the site has light and dark themes.
- Interactive pieces must be keyboard-usable real `<button>`/`<input>` elements, and must still read sensibly at 380px wide.
- Persist learner state only through `SAA.store.get(key, fallback)` / `SAA.store.set(key, value)`.

## Page skeleton

The top bar, side navigation, "on this page" list, "mark done" bar and previous/next links are injected by `assets/app.js`. A page provides only `<main>`.

```html
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Mental model: IAM core · Module 1 · Courtside</title>
<script>try{var t=localStorage.getItem("saa:theme");if(t)document.documentElement.setAttribute("data-theme",JSON.parse(t));}catch(e){}</script>
<link rel="stylesheet" href="../../assets/styles.css">
</head>
<body data-root="../../" data-module="m01" data-page="concepts">
<main class="content">
  <div class="page-head">
    <p class="eyebrow">Module 1 · Mental model</p>
    <h1>Page title</h1>
    <p class="lede">One or two sentences: what you will be able to decide after this page.</p>
    <ul class="chips"><li class="chip">About 60 min</li><li class="chip accent">Exam task 1.1</li></ul>
  </div>

  <section>
    <h2 id="short-id">Section heading</h2>
    …
  </section>
</main>
<script src="../../assets/course.js"></script>
<script src="../../assets/app.js"></script>
<!-- page-local script, if any, goes here -->
</body>
</html>
```

`data-page` must match the page id in `site/assets/course.js`. Every `<h2>` needs a short `id`; the "on this page" list is built from them. Sections are 760px wide; add `class="wide"` to a `<section>` that holds a wide diagram or table.

## Components

Callouts. The `label` text is fixed per type.

```html
<div class="callout why"><span class="label">Why</span><p>The reason behind a rule or a step.</p></div>
<div class="callout trap"><span class="label">Exam trap</span><p>A plausible wrong answer and why it is wrong.</p></div>
<div class="callout rule"><span class="label">Rule to keep</span><p>A one-line decision rule.</p></div>
<div class="callout new"><span class="label">Newer feature</span><p>Something added since the exam was written in 2022.</p></div>
<div class="callout cost"><span class="label">Cost</span><p>What this costs and how to avoid surprises.</p></div>
<div class="callout checkpoint"><span class="label">Checkpoint</span><p>What you should see before moving on.</p></div>
```

Comparison table:

```html
<div class="table-wrap"><table class="compare">
  <thead><tr><th></th><th>Option A</th><th>Option B</th></tr></thead>
  <tbody><tr><th>What it is</th><td>…</td><td>…</td></tr></tbody>
</table></div>
```

Code. Use `data-lang` (`json`, `bash`, `python`, `typescript`, `text`). A copy button is added automatically. Escape `<`, `>` and `&`. Optional spans inside `<code>`: `class="c"` comment, `class="k"` keyword, `class="s"` string, `class="hl"` highlight.

```html
<pre data-lang="json"><code>{ "Effect": "Allow" }</code></pre>
```

Diagram. Inline SVG with a `viewBox`, no fixed width or height, a `<title>` for accessibility, and only the helper classes below for paint, so it follows the theme. Keep text at 12–14px in viewBox units and never let labels overlap.

```html
<figure class="diagram">
  <svg viewBox="0 0 720 300" role="img" aria-labelledby="fig-x-title"><title id="fig-x-title">What the figure shows</title>…</svg>
  <figcaption>One sentence that says what to notice.</figcaption>
</figure>
```

SVG helper classes: boxes `d-box`, `d-box-accent`, `d-box-allow`, `d-box-deny`, `d-box-info`, `d-box-new`; dashed zone `d-zone`; lines `d-line`, `d-line-accent`, `d-line-allow`, `d-line-deny`; arrowheads (for `<marker>` paths) `d-arrowhead`, `d-arrowhead-accent`, `d-arrowhead-allow`, `d-arrowhead-deny`; text `d-title`, `d-muted`, `d-mono`, `d-accent`, `d-allow`, `d-deny`. Give each `<marker>` an id that is unique within the page.

Reveal (hints, answers) and the "check yourself" block that ends each major section with two or three retrieval questions:

```html
<div class="check-yourself">
  <h3>Check yourself</h3>
  <details class="reveal"><summary>Question the learner should answer from memory?</summary>
    <div class="reveal-body"><p>Answer, with the reason.</p></div></details>
</div>
```

Confusable pair (the body is hidden until clicked, and the learner rates themselves). Give each a unique `id` starting with `pair-`.

```html
<div class="pairs">
  <article class="pair" id="pair-scp-vs-boundary">
    <h3>SCP <span class="vs">vs</span> permissions boundary</h3>
    <div class="pair-body"><p>The distinguishing rule, then when the exam points at each.</p></div>
  </article>
</div>
```

Tabs:

```html
<div class="tabs">
  <div class="tablist"><button data-tab="a">First</button><button data-tab="b">Second</button></div>
  <div class="tabpanel" data-tab="a">…</div>
  <div class="tabpanel" data-tab="b">…</div>
</div>
```

Chips and buttons: `<span class="chip">`, with variants `accent`, `allow`, `deny`, `info`, `new`; `<button class="btn">`, with `primary` and `small`.

Lab steps (lab pages only). Each step needs a unique `id`; a persisted "Step done" checkbox is added automatically.

```html
<ol class="steps">
  <li class="step" id="p1-s1">
    <h3>What you do in this step</h3>
    <p>Instruction.</p>
    <pre data-lang="bash"><code>command</code></pre>
    <div class="expected"><span class="label">Expected</span><pre data-lang="text" data-nocopy><code>output</code></pre></div>
    <div class="callout why"><span class="label">Why</span><p>The concept behind the step.</p></div>
  </li>
</ol>
```

## Quiz questions

Quiz data lives in `site/modules/<slug>/quiz-data.js`; the schema is documented at the top of `site/assets/quiz.js`. Standards:

- Scenario questions in the exam's style: a short business situation, one or two constraints, then "Which solution meets these requirements?" with a qualifier where natural (most cost-effective, least operational overhead, most secure).
- Four options for single-answer questions; five for "select TWO". Every distractor is a real AWS feature that would be right in a slightly different scenario.
- `why` is written for every option: why the right one is right, and the specific reason each wrong one fails here.
- `decider` names the phrase in the stem that decides the answer. `takeaway` is the rule to remember.
- Options are shuffled at run time, so never write "A and B", "all of the above" or refer to an option by letter.
- Keep options similar in length so the longest one is not a giveaway.
