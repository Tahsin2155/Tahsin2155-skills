---
name: "f1-race-report"
description: Build a complete, visually designed HTML race report for a Formula 1 Grand Prix, covering the full grid-to-result table, finish gaps, championship standings, DNFs and penalties, every session, fastest lap, Driver of the Day, weather, and radio/news. Use ONLY when the user explicitly invokes /f1-race-report by name, optionally followed by a race and year (e.g. "/f1-race-report Monaco 2025"). Do NOT use for general F1 questions, results, or standings requests that do not include the slash command.
---

# F1 Race Report Builder

Produces a single self-contained HTML page summarizing an F1 race weekend — grid vs. result, finish gaps, full standings, DNFs/incidents, every session, fastest lap, Driver of the Day, weather, and news/radio — styled as a distinctive editorial motorsport page (not a generic dashboard).

## Step 0: Pick the race (do this FIRST)

Do this before reading anything else in this skill. Do NOT open `assets/template.html` or anything in `references/` until this step passes. They are large, and if there is no finished race to report on, loading them wastes tokens.

A race counts as **completed** only when the Grand Prix itself has finished and the official classification is published. A weekend where only practice, qualifying or the sprint has run, or where the race is under way, is **in progress**. An in-progress race never counts.

1. Run one quick search (F1 calendar / latest result) and compare it with today's date.
2. `/f1-race-report` with no race named: use the most recent completed race. If a race is in progress right now, skip it and use the one before it.
3. A race named (e.g. `/f1-race-report Monaco 2025`): use that race if it is completed. If it is in progress or has not happened yet, do NOT build a report. Say so in one or two lines and name the most recent completed race as an alternative.
4. Confirm the official race name, circuit, round number and date, then continue.

## Workflow

1. **Gather data** using the source strategy below. Do this in stages, not in one search.
2. **Reconcile conflicts**: different outlets round gaps differently or lag on late corrections. See "Handling conflicting sources" below.
3. **Build the page** by filling in `assets/template.html` (read it first: it has the complete design system, every section's structure, and inline comments explaining what to fill in and how many rows/cards to generate per section). It is a genuine fill-in template with `{{PLACEHOLDER}}` tokens and single representative rows, not real race data. Replace the tokens with real values and repeat the row/card patterns as many times as the actual field, session and standings size requires.
4. **Don't add a "gaps" section.** If something couldn't be confirmed, either leave it out or note it briefly inline (a table footnote, a short caveat in a paragraph) rather than adding a dedicated closing section about what's missing.
5. **Validate** the saved HTML by running `python3 scripts/validate.py <path-to-html>` (the script is in this skill's `scripts/` folder). Fix every `FAIL` and run it again until there are none. For each `WARN`, either fix it or confirm it is genuine (for example, a mid-season driver swap explains a constructor-points mismatch, and a shortened race explains half points). If the user narrowed the request to a few sections, "section not found" warnings are expected. The script only checks structure and internal consistency (leftover placeholders, ordering, counts, points scale, podium vs table, standings totals, tabs, colors). It cannot tell whether the facts are right, so sourcing still matters.
6. **Deliver** by saving the HTML to `/mnt/user-data/outputs/` and calling `present_files` (see "Delivery" below).

Read `references/sourcing.md` before searching — it has the exact source priority, search query patterns, and what each source is good/bad for. Read `references/edge_cases.md` for anything unusual about the specific race (mid-season team changes, sprint weekends, red-flagged sessions, wet races, disqualifications, etc.) — check it whenever something about the weekend doesn't fit the standard shape.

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
- [ ] Weather across the weekend (air/track temp, rain chance) — by session if available, otherwise race day at minimum
- [ ] At least 2-3 team radio quotes or driver statements, plus 3-6 short news items covering the weekend's storylines (strategy calls, notable incidents, penalties, team drama)

If something in this list genuinely can't be confirmed after a reasonable search effort, leave it out (or note it in one short line where it would have gone) rather than fabricating a value or adding a separate section about the gap.

If the user's message (or a memory/preference note) narrows the request — e.g. "just show me the results table" — build only what they asked for and skip the rest of this checklist; don't over-deliver past what was requested.

## Handling conflicting sources

F1 reporting has real inconsistencies, especially within the first 24–48 hours after a race:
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

**Team colors live only in the template's CSS `:root` block**, one hardcoded `--team` variable per team (mercedes, redbull, mclaren, ferrari, alpine, astonmartin, williams, racingbulls, haas, audi, cadillac). Nothing else defines colors: HTML swatches use `var(--team)` and the standings script reads the same variables through each entry's `team` field. Do not add a color map in JS and do not look colors up online. If a team on the current grid has no variable in `:root`, add one line there in the same pattern and nothing else. You still need to verify the current season's driver and team *names* (teams rebrand and merge, e.g. Sauber to Audi). Check `references/edge_cases.md` for known season-specific naming issues.
