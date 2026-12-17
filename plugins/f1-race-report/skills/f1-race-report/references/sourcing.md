# Sourcing strategy

> **With the data script:** `scripts/f1_data.py` (see SKILL.md) already supplies the results, grid, qualifying, sprint, practice, standings, penalties, fastest lap, weather actuals, pit stops and tyres. Use the stages below only for what its JSON lacks (SKILL.md lists what). Every rule in this file is unchanged. If the script cannot run, SKILL.md says to stop and ask the user, not to search. Work through all the stages here only when Jolpica has not published the race yet (Step 0).

> **With the build script, findings go into `prose.json`, never into HTML.** Stage 8 (DNFs, incidents, penalties) fills `retirement_notes`, `penalty_notes`, `grid_notes` and `incidents_note`. Stage 9 (fastest lap) fills `fastest_lap_note`, which is optional. Stage 10 fills `driver_of_the_day`. Stage 11 (weather) fills `rain_chance`, `weather_conditions`, `weather_summary` and `weather_note`. Stage 12 fills `radio` and `news`. Any web page you actually relied on goes in `sources_extra`. Stages 2-7 and the fallback table below matter only for a web-only build, or for a JSON section whose `completeness` status is `failed`, `empty` or `skipped` (`build_report.py` prints a `NOTE:` line for a failed one).

Gather data in stages with separate, targeted searches — one combined search for "everything about race X" returns shallow results for all of it. Budget roughly 8-15 searches/fetches for a full web-only report; with the script, search only for the gaps.

## Stage order

1. **Confirm the race** — the race itself was already picked in SKILL.md Step 0 (completed races only). Just re-confirm the official race name, circuit, and date before going further (circuit names change — e.g. a Grand Prix moving venues keeps the country name but a new track name).
2. **Race result** — `web_fetch` official race classification directly if you have/can guess the F1.com results URL pattern (`formula1.com/en/results/<year>/races/<round-id>/<country>/race-result`); otherwise search `<race name> <year> full race results all drivers finishing order` first to find the right URL, since race IDs aren't guessable and `web_fetch` on an un-searched URL will be rejected.
3. **Starting grid** — same domain, `/starting-grid` page, or search if needed.
4. **Qualifying** — `/qualifying` page — gives Q1/Q2/Q3 times for all 22 (or however many) drivers.
5. **Practice sessions** — `/practice/1`, `/practice/2`, `/practice/3` pages. FP2 is often *not* covered as thoroughly by F1.com's own recap articles as FP1/FP3, so cross-check with a PlanetF1 or RacingNews365 "FP2 results" search — these usually print the full classification in the article body, which is faster than parsing a results table.
6. **Sprint sessions (if applicable)** — same pattern with `/sprint-qualifying` and `/sprint-results` (naming varies by season — F1 has renamed sprint format sessions more than once; search rather than guessing the URL).
7. **Standings** — search `F1 <year> driver standings after <race name>` and `F1 <year> constructor standings after <race name>` — team/fan sites and dedicated standings trackers (f1-fansite.com, statsf1.com) usually print the full list in one place, which is faster than reconstructing it from F1.com's paginated standings pages.
8. **DNFs, incidents, penalties** — search `<race name> <year> DNF retirement lap` and `<race name> <year> penalty stewards` — Wikipedia's race article (created within hours of most modern races) is a reliable single source for a clean incident list with lap numbers and penalty footnotes, cross-check against news articles for narrative detail.
9. **Fastest lap** — search `<race name> <year> fastest lap` — team sites (mercedesamgf1.com/races/, redbullracing.com, etc.) often list this cleanly on their race hub page alongside quali/practice fastest laps.
10. **Driver of the Day** — search `"Driver of the Day" <race name> <year>` — F1.com publishes a dedicated article for this after every race with the vote breakdown; if no article is found, the race may predate the award (introduced 2016) or the search didn't surface it yet — don't guess a winner.
11. **Weather** — search `<race name> <year> weather forecast` — F1.com publishes a pre-weekend weather article with per-session temperature/rain-chance tables; for race-day actuals, a Sunday-morning update article (RacingNews365, Sky Sports) usually has the most current numbers.
12. **News/radio/quotes** — search `<race name> <year> team radio` and `<race name> <year> reaction` — RaceFans, PlanetF1 and Motorsport.com are strongest for radio transcripts and press-conference quotes; team sites' own race reports are strongest for strategy-call detail (why a driver pitted when they did, what the team was thinking).

## Fallback sources (when formula1.com pages won't fetch or render)

formula1.com is still the first choice. Try it **at least twice** (a second attempt can be a retry of the same page or a fresh search for that page's URL) before switching. Only use these if both attempts fail to load, come back empty, or are clearly out of date. Then try them in this order and stop at the first one that gives the full data:

| Data | Fallback order |
|---|---|
| Race result, starting grid, qualifying, sprint | 1. **Jolpica-F1 API**  2. **Wikipedia race article** |
| Practice sessions (FP1-FP3) | **PlanetF1 / RacingNews365** "FPx results" articles (they print the full classification in the article body). Jolpica has no practice data. |
| Standings | f1-fansite.com / statsf1.com (see stage 7), then Jolpica standings, then compute from prior standings + this race's points |

- **Jolpica-F1 API** is the free, community-run successor to the old Ergast API, with Ergast-style routes: `https://api.jolpi.ca/ergast/f1/<year>/<round>/results.json` (also `/qualifying.json`, `/sprint.json`, `/driverstandings.json`, `/constructorstandings.json`). It returns clean JSON, but it is rate-limited, so make few requests. The data can lag the race by a little.
- **Wikipedia race article** (`<year> <Name> Grand Prix`): has the classification, qualifying table, grid penalties, standings after the race, and incident notes. Pages for a race from the last few hours may be incomplete.
- Not tested from this environment: if a fetch of one of these URLs is rejected, search for the page first and fetch the URL from the search result.
- Do not use FIA PDFs as a fallback: they cost more tokens to parse and are slow.
- If a fallback source disagrees with a formula1.com page you did get, formula1.com wins (see "Handling conflicting sources" in SKILL.md).

## Source quality by type

| Data type | Best source | Why |
|---|---|---|
| Finishing order, times, gaps, points | formula1.com official results pages | Authoritative, matches FIA classification |
| Lap-by-lap incident detail | Wikipedia race article, RaceFans interactive data | Consolidated, usually has lap numbers cited |
| Radio transcripts | RaceFans, PlanetF1, Sky Sports clips | Direct transcription, often verbatim |
| Strategy reasoning ("why did X pit then") | Team's own site (mercedesamgf1.com, redbullracing.com, scuderiaferrari.com, mclaren.com) | Written with telemetry access, most specific |
| Standings tables | f1-fansite.com, statsf1.com, or compute manually from prior standings + this race's points | Full-field lists in one place |
| Weather | formula1.com weather preview article + a same-day update article | Official session-by-session forecast |
| Driver of the Day | formula1.com dedicated article | Only official source for the fan vote |

## Practical notes

- `web_fetch` in this environment only works on URLs that have already appeared in a search result or been given by the user — don't try to construct and fetch a guessed F1.com URL cold. Search for the race first, grab a results-page URL from the results, *then* fetch adjacent pages on the same domain (e.g. once you have `/race-result`, you can usually fetch `/starting-grid` and `/qualifying` on the same domain without a fresh search, since the tool allows fetching same-page variations once the base has appeared — if a fetch is rejected, fall back to searching for that specific page).
- Keep queries short (3-6 words) and reformulate rather than repeat if a search misses — see the main skill's parent search guidance.
- If the race is very recent (same-day), expect some sources to be thin or contradictory — say so inline (a short caveat or footnote where the figure appears) rather than presenting an uncertain figure as fact.
