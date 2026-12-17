---
name: "f1-race-report"
description: Build a complete, visually designed HTML race report for a Formula 1 Grand Prix, covering the full grid-to-result table, finish gaps, championship standings, DNFs and penalties, every session, fastest lap, Driver of the Day, weather, and radio/news. Use ONLY when the user explicitly invokes /f1-race-report by name, optionally followed by a race and year (e.g. "/f1-race-report Monaco 2025"). Do NOT use for general F1 questions, results, or standings requests that do not include the slash command.
---

# F1 Race Report Builder

Produces a single self-contained HTML page summarizing an F1 race weekend — grid vs. result, finish gaps, full standings, DNFs/incidents, every session, fastest lap, Driver of the Day, weather, and news/radio — styled as a distinctive editorial motorsport page (not a generic dashboard).

## Step 0: Pick the race (do this FIRST)

Do this before reading anything else in this skill. Do NOT open `assets/template.html` or anything in `references/` until this step passes. They are large, and if there is no finished race to report on, loading them wastes tokens.

A race counts as **completed** only when the Grand Prix itself has finished and the official classification is published. A weekend where only practice, qualifying or the sprint has run, or where the race is under way, is **in progress**. An in-progress race never counts.

1. Run `python3 scripts/f1_data.py --list --quiet`. It prints the season's rounds with dates and a done/upcoming state (one cheap API call, no web search). Compare with today's date. If it exits with "Could not fetch the race data" (domain blocked or API down), follow "If the script cannot run" in the Data script section below and stop there until the user answers.
2. `/f1-race-report` with no race named: use the latest round marked done. If no round is done yet this year, list last year instead (`--year <last year>`).
3. A race named (e.g. `/f1-race-report Monaco 2025`): find its round in the list (add `--year` for another season). If it is upcoming, do NOT build a report. Say so in one or two lines and name the most recent completed race as an alternative.
4. Fetch the data for that round (foreground; the OpenF1 part is throttled, so allow about a minute):
   `python3 scripts/f1_data.py --year <Y> --round <R> --compact --quiet --out /home/claude/f1_<Y>_r<RR>.json`
   "done" in the list only means the race date has passed. If the script exits with "No results published yet", the classification is not out. Do one quick search to tell the cases apart. Race still in progress: it never counts (no race named: use the round before it; race named: do NOT build a report, say so in one or two lines and name the most recent completed race). Race finished but Jolpica has not published it yet: build this race with the web-search process in `references/sourcing.md` instead of the script.
5. Confirm the official race name, circuit, round number and date, then continue.

## Workflow

1. **Gather data** in two passes. First the script's JSON from Step 0 (see "Data script" below). Then web search only for what the JSON lacks, using the source strategy in `references/sourcing.md` (its rules are unchanged). Do the searches in stages, not in one search.
2. **Reconcile conflicts**: different outlets round gaps differently or lag on late corrections. See "Handling conflicting sources" below.
3. **Build the page.** With the script's JSON, do NOT open `assets/template.html` and do NOT type table rows. Write a small prose file (see "Build script" below) and run `scripts/build_report.py`: it renders every table, card, number and the standings from the JSON. Only with no JSON at all (a web-search-only build) fill in `assets/template.html` by hand instead: read it first, replace its `{{PLACEHOLDER}}` tokens, and repeat the row/card patterns as many times as the field, sessions and standings need.
4. **Don't add a "gaps" section.** If something couldn't be confirmed, either leave it out or note it briefly inline (a table footnote, a short caveat in a paragraph) rather than adding a dedicated closing section about what's missing.
5. **Validate** the built HTML by running `python3 scripts/validate.py <path-to-html>` (the script is in this skill's `scripts/` folder). Fix every `FAIL` and run it again until there are none. When a FAIL or WARN comes from generated content, fix the JSON-side cause or the prose file and rebuild; do not hand-edit the HTML. For each `WARN`, either fix it or confirm it is genuine (for example, a mid-season driver swap explains a constructor-points mismatch, and a shortened race explains half points). If the user narrowed the request to a few sections, "section not found" warnings are expected. The script only checks structure and internal consistency (leftover placeholders, ordering, counts, points scale, podium vs table, standings totals, tabs, colors). It cannot tell whether the facts are right, so sourcing still matters.
6. **Deliver** by saving the HTML to `/mnt/user-data/outputs/` and calling `present_files` (see "Delivery" below).

Read `references/sourcing.md` before searching — it has the exact source priority, search query patterns, and what each source is good/bad for. Read `references/edge_cases.md` for anything unusual about the specific race (mid-season team changes, sprint weekends, red-flagged sessions, wet races, disqualifications, etc.) — check it whenever something about the weekend doesn't fit the standard shape.

## Data script (`scripts/f1_data.py`)

Collects the weekend from the Jolpica and OpenF1 APIs into one JSON file, so most of the report needs no web search. It needs the `requests` package and network access to `api.jolpi.ca` and `api.openf1.org`.

Read the JSON in pieces, never the whole file at once. Start with the overview:

```
python3 -c "import json;d=json.load(open('<json>'));print(json.dumps({k:d[k] for k in ('weekend','completeness','warnings','todo_ai')},indent=1))"
```

Then print one section at a time as you fill the matching part of the template (`d['race']['results']`, `d['standings']`, `d['qualifying']['results']`, and so on). `race.race_control_log` is the raw feed and `race.events` already summarises it, so open the log only to answer a specific question.

**What still needs a web search:**
- Everything in `todo_ai` that the report needs (Driver of the Day, radio quotes, news items, retirement causes, penalty reasons, rain-chance forecast).
- Any section whose `completeness` status is `failed`, `empty` or `skipped`, and the missing pieces of a `partial` one.
- Nothing for status `ok`, `fallback` (the data is there, just from OpenF1 instead of Jolpica) or `not_applicable` (for example no sprint this weekend). Do not re-search data the JSON already has.

**If the script cannot run** (the error says the domain could not be reached, or the proxy denied it), do not start searching yet. Ask the user to do one of these:
1. Run the script on their own machine and give you the output. Give them the exact command: `python f1_data.py --compact --out f1.json` for the latest completed race, or with `--year <Y> --round <R>` for a named race (`--list` shows the round numbers). They upload `f1.json` here, or paste it if they used `--copy --compact` instead of `--out`. Then skip the fetch in Step 0 and carry on from the JSON, with the gaps filled by web search as above.
2. Add `api.jolpi.ca` and `api.openf1.org` to the allowed domains in their network settings, then ask you to run it again.

Wait for them to pick one. Do not fall back to web search on your own, and do not start the report until they have.

## Build script (`scripts/build_report.py`)

Renders the whole page from the JSON, using `assets/template.html` only for its CSS and page script. So the output you write is a prose file of a few KB, not ~50 KB of HTML.

```
python3 scripts/build_report.py --json /home/claude/f1_<Y>_r<RR>.json --prose /home/claude/prose.json --out /mnt/user-data/outputs/<race>-<year>-race-report.html
```

**The script produces from the JSON, with no input from you:** hero stats and kicker, podium cards, fastest-lap card (with lap and compound), weather table, grid-to-result table (tyre chips, FL tag, grid-penalty text, NC/DNS/DSQ rows), strategy and pit-stop section, every session tab (FP1-FP3, Sprint on sprint weekends only, Qualifying with POLE / grid / no-time tags), retirement and penalty cards, team-mate table, standings with title maths, season recap, footer. Sections whose data is missing are left out and reported as `NOTE:` lines.

**You write, in `prose.json`** (plain text only, no HTML; the script escapes it). Run `python3 scripts/build_report.py --json <json> --prose-example` to print the full example. Keys:

```
total_rounds                  number of rounds in the season (the "ROUND X OF Y" kicker; from --list)
hero.summary                  REQUIRED. 1-2 sentences: who won, how, the turning point
hero.highlight                optional red word(s) in the title (default "Grand Prix")
podium_notes.{1,2,3}          1-2 sentences each
fastest_lap_note              optional (the card has an automatic line)
driver_of_the_day             {driver, note}; leave the key out if the vote is not published
weather_summary, weather_note one line for the section header; 1-3 sentences under the table
rain_chance                   {"Race": "40%"} only when race control published a figure
weather_conditions            optional {"Race": "Overcast, dry"} (default Dry / Rain recorded)
grid_footnote                 time penalties applied, DSQ notes (omit if none)
strategy                      {winner_note, fastest_stop_note, split_note, table_note}
session_notes                 {fp1, fp2, fp3, quali, sprint}: session-defining incidents
retirement_notes              {CODE: "what happened"} or {CODE: {lap: 23, text: "..."}}; one per retirement/DNS/DSQ
penalty_notes                 {CODE: reason} only where race control gave none
grid_notes                    {CODE: reason} for each grid penalty or pit-lane start
incidents_note                a flashpoint that was not a retirement (omit if none)
standings_note                e.g. a mid-season driver swap explaining a constructor total
radio                         2-3 x {who: "LAP 19 · Speaker → Recipient (Team)", line: "..."}
news                          3-6 x {headline, text}
sources_extra                 web sources actually used, e.g. ["formula1.com", "The Race"]
team_colors                   {"sauber": "#52e252"} only for a team with no variable in the template :root
overrides.race                {CODE: {fin, time, grid, pts}} to correct one row, e.g. a retiree the official
                              classification still places (the script already keeps a retiree who completed 90% of the winner's laps in their official place and marks the other non-finishers NC)
```

The script prints `MISSING prose:` lines for anything expected but not supplied (retirement causes, grid reasons, radio, news, Driver of the Day). Search for those, add them to `prose.json`, and run the script again. `NOTE:` lines report data gaps, for example a JSON section that failed when it was fetched. It exits 2 only when `hero.summary` is empty. Re-running is cheap: edit `prose.json` rather than the HTML.

## Required content (always include)

Match this checklist against what you've gathered before building the page. If the user's request lists their own required sections, treat those as additive to this list, not a replacement:

- [ ] All drivers' qualifying result, starting grid (note if different from quali due to penalties), and final race classification
- [ ] Gap at the flag for at least the top 3 (podium), full gap column for the whole field if available
- [ ] Full Drivers' Championship standings (all drivers with points) and Constructors' standings (all teams), as they stand *after* this race
- [ ] Every DNF/DNS/crash: which lap, what happened, which driver/team — never just "retired"
- [ ] Every penalty (grid drops, time penalties, disqualifications) with the reason
- [ ] Results for every session held that weekend: FP1, FP2, FP3 (if held — some calendars cut practice for sprint weekends), Sprint Qualifying + Sprint Race (sprint weekends only; on any other weekend leave Sprint out completely, with no placeholder tab), Qualifying, Race
- [ ] Fastest lap of the race — driver, time, and context (which lap/stint if known)
- [ ] Driver of the Day (F1's fan vote) if the race is post-2016 and the vote has been published
- [ ] Weather across the weekend (air/track temp, humidity, wind, and a Rain column: the published chance if race control gave one, otherwise "none recorded" from the sensors; never invent a percentage) — by session if available, otherwise race day at minimum
- [ ] Tyre strategy for every driver (one chip per stint in the race table)
- [ ] At least 2-3 team radio quotes or driver statements, plus 3-6 short news items covering the weekend's storylines (strategy calls, notable incidents, penalties, team drama)

Where each item comes from (JSON key, or web search for what the script does not have):

| Item | From the JSON | Web search for |
|---|---|---|
| Qualifying, grid, race classification, gaps | `qualifying.results`, `race.results` | nothing |
| Standings after the race | `standings.drivers`, `standings.constructors` | nothing |
| DNF / DNS / DSQ | `race.retirements`, `race.events.incidents` | the cause in detail (the script only has a status label); the lap is approximate (laps completed + 1) |
| Penalties | `race.events.penalties`, `race.grid_penalties` | the reason, when race control does not state it |
| Every session | `practice`, `sprint_qualifying`, `sprint`, `qualifying`, `race` | any session whose completeness status is missing |
| Fastest lap | `race.fastest_lap` | lap/stint context, if wanted |
| Driver of the Day | none | always |
| Weather | `race.weather` and each session's `weather` | rain-chance forecast |
| Radio quotes, news items | none | always |
| Tyre strategy (race table chips) | `race.results[].tyres` / `.strategy` | nothing |
| Strategy & pit stops (optional section) | `race.results[].pit_stops`, `race.pit_stops.summary` | nothing |
| Team-mate head-to-head (optional section) | `derived.teammate_battles` | nothing |
| Standings points gained / places moved (`gain`, `chg`) | `standings.*[].points_gained`, `.position_change` | nothing |
| Season so far (optional section) | `season.recap` | nothing |

The three optional sections (Strategy & pit stops, Team-mate head-to-head, Season so far) are filled entirely from the JSON, and `build_report.py` includes them automatically when the data exists. In a web-only build (no JSON), delete the section instead of leaving it empty or guessing. The validator checks each one has rows when present.

If something in this list genuinely can't be confirmed after a reasonable search effort, leave it out (or note it in one short line where it would have gone) rather than fabricating a value or adding a separate section about the gap.

If the user's message (or a memory/preference note) narrows the request — e.g. "just show me the results table" — build only what they asked for and skip the rest of this checklist; don't over-deliver past what was requested.

## Handling conflicting sources

F1 reporting has real inconsistencies, especially within the first 24–48 hours after a race:
- **The script's data (Jolpica, plus OpenF1 for sessions, tyres and race control) is the primary data** and can lag official corrections by hours. If an official formula1.com page you open for another reason shows a different result, penalty or points total, formula1.com wins; note the difference inline.
- **Trust formula1.com (official results/classification pages) over all secondary outlets** for anything numeric: finishing order, gaps, lap counts, penalty seconds, points. Secondary outlets (RacingNews365, PlanetF1, GPFans, Crash.net, Motorsport.com, Autosport, The Race, Total Motorsport) are good for narrative, quotes, and session reports that F1.com doesn't cover in as much depth (radio transcripts, driver reactions, strategy explanations).
- If two secondary sources disagree on a detail F1.com doesn't cover (e.g. exact words in a radio message, or which lap a car "beached" vs. "retired"), prefer the source with the more specific, first-person detail (team's own post-race report > journalist paraphrase). If the discrepancy is material (different finishing positions, different lap numbers) and can't be resolved, use the official classification's version since it takes precedence over any secondary account.
- Points totals and standings can lag by a few hours after a race while outlets update; if a standings page still shows pre-race numbers, compute the post-race standings yourself from the pre-race standings + this race's points (points system: 25-18-15-12-10-8-6-4-2-1 for top 10, plus 8-7-6-5-4-3-2-1 for a sprint race top 8; fastest lap has NOT awarded a bonus point since 2025 — verify current-season rules if unsure).
- For a very recent race (same day or next day), official F1.com session pages are usually live first; team sites (mercedesamgf1.com, redbullracing.com, etc.) often publish detailed race reports within a few hours with lap-specific strategy detail that's useful for the DNF/strategy narrative sections.

## Delivery

- Save the HTML to `/mnt/user-data/outputs/` (for example `monaco-2025-race-report.html`) and call `present_files` with that path.
- Do NOT publish it as an Artifact.
- Keep the file self-contained (inline CSS/JS, no external requests; the template is dependency-free).

## Design notes

The template's aesthetic (dark "track" background, serif display type, monospace data, thin rules, driver-color swatches) is a *style choice*, not a hard requirement. Keep the same underlying pattern: editorial/print-inspired rather than generic corporate-dashboard, real data density (tables should be genuinely scannable), and a consistent color per constructor used throughout (swatches, standings bars). If the user asks for a different visual identity, keep the structural sections and the JS-driven standings pattern but restyle freely.

**Tyre-compound colours** (`--tyre-s`, `--tyre-m`, `--tyre-h`, `--tyre-i`, `--tyre-w`) also live in `:root` and are used only by the `.tyre` strategy chips (class `s`/`m`/`h`/`i`/`w`, plus `u` for an unknown compound).

**Team colors live only in the template's CSS `:root` block** (`build_report.py` reads the CSS from the template, so editing it there restyles every report), one hardcoded `--team` variable per team (mercedes, redbull, mclaren, ferrari, alpine, astonmartin, williams, racingbulls, haas, audi, cadillac). Nothing else defines colors: HTML swatches use `var(--team)` and the standings script reads the same variables through each entry's `team` field. Do not add a color map in JS and do not look colors up online. If a team on the current grid has no variable in `:root`, add one line there in the same pattern and nothing else. You still need to verify the current season's driver and team *names* (teams rebrand and merge, e.g. Sauber to Audi). Check `references/edge_cases.md` for known season-specific naming issues.
