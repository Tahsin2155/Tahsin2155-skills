# Edge cases and specific details to check

## Weekend format

- **Not every race weekend has FP2 or FP3.** Sprint weekends run FP1 → Sprint Qualifying → Sprint → Qualifying → Race, with only ONE practice session (FP1) and no FP2/FP3 at all. Don't build empty FP2/FP3 tabs for a sprint weekend — replace them with one Sprint tab (Sprint Qualifying + Sprint Race) instead.
- **Confirm whether the specific race is a sprint round before building session tabs.** The sprint calendar changes every season (roughly 6 sprint races/year recently, but which venues host them varies). Never assume based on a previous year's calendar for the same venue.
- If it's *not* a sprint weekend, leave Sprint out completely: no Sprint tab, no Sprint panel, no placeholder text. The template keeps the Sprint blocks commented out for exactly this reason. `build_report.py` handles this by itself: it builds tabs only for sessions that have results in the JSON, so a sprint weekend gets FP1, Sprint and Qualifying and a standard weekend gets FP1-FP3 and Qualifying.
- A session can be **cancelled, red-flagged and not resumed, or heavily shortened** (rain, crash damage to barriers, track invasion, red flag with no restart). Note this explicitly next to that session's table rather than presenting a partial/no classification as if it were a full clean session.

## Grid and qualifying

- **Grid ≠ qualifying position** whenever there's a grid penalty (power unit component changes, causing a collision, impeding, red-flag infringement, parc fermé changes) — always show both if they differ, and state the penalty reason.
- A driver can **fail to set a qualifying time** (mechanical issue, red flag before their lap, session-ending crash) but still be permitted to start, usually from the back or pit lane. Mark this clearly ("No time" in the quali column) rather than leaving it blank. `build_report.py` does this: "No time" plus a NO Qx TIME tag for a driver who reached a stage without a time, and PIT LANE or -N GRID tags from the race data. It cannot know the reason, so give it in `grid_notes` in `prose.json`.
- **Pit lane starts** happen for parc fermé changes made after qualifying (setup changes outside allowed parameters) — note as "grid: pit lane" not a numbered grid slot.
- A qualifying **lap time can be deleted** (track limits, impeding another driver) after the session, changing the driver's grid slot after the on-track result — if a source specifically flags a deleted time, mention it.

## Race result and classification

- **"Classified" vs "not classified" (NC) vs "DNF"**: a driver who retires but completes enough race distance (typically >90%) can still be officially *classified* in the final result, just not "finishing" in the traditional sense — official classification pages will show this correctly; don't override it with your own "DNF" label if F1's own classification shows them placed. `build_report.py` applies the 90% rule itself: a retiree who completed at least 90% of the winner's laps (rounded down) keeps their numeric place and shows "DNF — N laps" with an automatic footnote, and every other non-finisher is NC. If the official classification differs from Jolpica (for example after a post-race penalty), correct that row with `overrides.race` in `prose.json`.
- **Lapped cars**: gap column shows "+1 lap", "+2 laps" etc. instead of a time once a car falls a lap down — don't try to convert this to a time gap.
- **Disqualification (DSQ) post-race**: technical infractions (fuel irregularity, plank wear, floor deflection) are sometimes found *after* the race, changing the final classification hours or days later. Check for a "post-race" or "stewards" follow-up search if the race is more than a few hours old — a driver who finished on the road might not be in the final official classification. If the JSON was fetched before the disqualification, run `f1_data.py` again and rebuild; do not patch the HTML.
- **Co-driven or reserve-driver entries**: if a regular driver is unavailable (illness, injury, or a mid-season team change) a reserve/substitute drives that car for the weekend — the grid/results table should show who actually drove, not the nominal season-long driver, and it's worth a note in the news section.

## DNFs and incidents

- Always give **the lap number**, not just "retired" — if a source only says "later in the race," search once more for the specific lap before settling for a vague description.
- Distinguish **mechanical failure** (brakes, engine, gearbox, hydraulics), **crash/contact** (single-car error vs. collision with another driver — name both cars if a collision), and **team-called retirement** (e.g. pulling a car in to save the engine/gearbox for the next race) — these read very differently and the cause matters.
- A **Safety Car, Virtual Safety Car, or red flag** is often triggered directly by a specific DNF/crash — connect these explicitly (e.g. "X's crash on lap N brought out the VSC, which reshaped the pit strategy for the leaders") since it's usually the most consequential story of the race, not just a footnote.

## Standings

- Points systems: **25-18-15-12-10-8-6-4-2-1** for the top 10 in a Grand Prix; **8-7-6-5-4-3-2-1** for the top 8 in a Sprint. No bonus point for fastest lap under the current-era system (this rule has changed across F1's history — verify for the season in question if unsure, don't assume).
- **Constructors' standings count both cars' points**, including a reserve/substitute driver's points if they scored — don't drop those. `build_report.py` adds a footer line naming any driver who scored for two teams, which explains why a constructor total can differ from the sum of its current drivers.
- If a team has fewer than the full ~20-22 driver field's worth of constructors (an odd number of full-season entries due to a mid-season driver change), don't assume every team always has exactly 2 full-season point scorers — check who actually scored for that constructor across the season.
- **Team name changes mid-season or year-to-year** are common: a title sponsor changing, a full rebrand (e.g. a team being renamed after an ownership or manufacturer change), or a team entering/exiting the grid entirely. Verify current team names and the full entry list for the season in question — don't reuse a prior season's team list from memory without checking. If a team has no color variable in the template's `:root`, add one line there, or pass `team_colors` in `prose.json` (`build_report.py` otherwise falls back to grey and prints a NOTE).

## Weather

- Distinguish **forecast** (published before the session) from **actual reported conditions** (published during/after) — prefer actuals when available, but forecast is acceptable with a note if actuals weren't published.
- **Wet or mixed-conditions races** need more than one weather line per session — note when conditions changed mid-session/mid-race (e.g. "started wet, track dried by lap 20") since this usually drives the whole strategic story and should be reflected in the DNF/strategy narrative too.

## Driver of the Day

- Only awarded since **2016** — don't include this section (or clearly mark "not awarded this era") for older races.
- It's a **fan vote**, not a stewards/media decision — phrase it that way ("fans voted for..." not "was awarded...").

## General

- **Verify the current season's full driver/team lineup before building the tables and the standings JS array** — mid-season driver changes (injury cover, a seat swap, a rookie promotion) are common. A quick "current F1 grid" search resolves this. Team colors are not part of this check: they are hardcoded in the template's CSS `:root` block (add one line there, or use `team_colors` in `prose.json`, only if a team on the grid has no variable).
- If the user asks for a race from a **format Formula 1 no longer uses** (e.g. an old refueling-era race, a pre-points-system-change era, a season with a different sprint format), note the applicable rules for *that* season rather than applying current-era assumptions.
