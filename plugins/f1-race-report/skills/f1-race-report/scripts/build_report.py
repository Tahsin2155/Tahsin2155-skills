#!/usr/bin/env python3
"""
build_report.py - render the F1 race report HTML from f1_data.py's JSON plus a small prose file.

Every table, card and number comes from the JSON. Claude writes only the words: the summary,
notes, radio quotes and news. That keeps the output to a few KB instead of ~50 KB of HTML.

Usage
    python3 scripts/build_report.py --json f1_2026_r05.json --prose prose.json --out report.html
    python3 scripts/build_report.py --json f1.json --prose-example     # print an example prose file

The visual design (CSS, tabs, standings script) is read from ../assets/template.html, so the
template stays the one place the look is defined. Only the page body is built here.

Exit codes: 0 built (missing optional prose is listed as MISSING lines), 2 cannot build
(unreadable input, or the one required prose field `summary` is empty).
Run scripts/validate.py on the result afterwards, as before.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_TEMPLATE = HERE.parent / "assets" / "template.html"

MISSING = []  # prose that was expected but not supplied (printed at the end)
NOTES = []    # data-side things worth knowing (printed at the end)

# ----------------------------------------------------------------------------- small helpers


def esc(v):
    return html.escape("" if v is None else str(v), quote=True)


def fnum(v):
    """12.0 -> '12', 12.5 -> '12.5'."""
    if v is None:
        return "0"
    f = float(v)
    return str(int(f)) if f.is_integer() else str(f)


def ordinal(n):
    n = int(n)
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def surname(full):
    parts = (full or "").split()
    return parts[-1] if parts else ""


def slug(text):
    t = unicodedata.normalize("NFKD", text or "")
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]", "", t)


def get(d, *path, default=None):
    for p in path:
        if d is None:
            return default
        try:
            d = d[p]
        except (KeyError, IndexError, TypeError):
            return default
    return default if d is None else d


def need(prose_path, value, label=None):
    """Return value; remember it as missing prose when empty."""
    if value in (None, "", [], {}):
        MISSING.append(label or prose_path)
        return None
    return value


def p_get(prose, dotted, default=None):
    cur = prose
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return default
        cur = cur[part]
    return default if cur in (None, "") else cur


def para(text, style=""):
    return f'<p class="lede" style="{style}">{esc(text)}</p>' if text else ""


def card_p(text):
    return f"<p>{esc(text)}</p>" if text else ""


def small_note(text, margin=10):
    if not text:
        return ""
    return (f'<p style="font-size:12px; color:var(--paper-dim); font-family:var(--mono); '
            f'margin-top:{margin}px;">{esc(text)}</p>')


# ----------------------------------------------------------------------------- team colours

# Substring rules, checked in order. The value is a CSS variable name in the template's :root.
TEAM_RULES = [
    (("racing bulls", "rb f1", "visa cash app", "alphatauri", "toro rosso"), "racingbulls"),
    (("red bull",), "redbull"),
    (("mercedes",), "mercedes"),
    (("mclaren",), "mclaren"),
    (("ferrari",), "ferrari"),
    (("alpine",), "alpine"),
    (("aston martin",), "astonmartin"),
    (("williams",), "williams"),
    (("haas",), "haas"),
    (("audi",), "audi"),
    (("cadillac",), "cadillac"),
]
EXTRA_TEAM_COLORS = {}  # var name -> hex, for teams that have no variable in the template


def team_var(team, prose_colors=None):
    """CSS variable name for a team name. Unknown teams get their own variable (grey unless
    prose.team_colors gives a hex) so the page still renders; a NOTE says to check it."""
    name = (team or "").split(",")[-1].strip().lower()
    for needles, var in TEAM_RULES:
        if any(n in name for n in needles):
            return var
    var = slug(name) or "unknown"
    colors = prose_colors or {}
    EXTRA_TEAM_COLORS[var] = colors.get(var) or colors.get(team) or "#8a8d8f"
    if var not in colors and team not in colors:
        NOTES.append(f"no team colour for '{team}': using grey. Add it to prose.team_colors "
                     f'as {{"{var}": "#hex"}} or as a line in the template :root.')
    return var


# ----------------------------------------------------------------------------- tyres

TYRE_CLASS = {"SOFT": "s", "MEDIUM": "m", "HARD": "h", "INTERMEDIATE": "i", "WET": "w"}


def tyre_chips(tyres):
    if not tyres:
        return ""
    out = []
    for t in tyres:
        c = TYRE_CLASS.get((t or "").upper())
        if c:
            out.append(f'<span class="tyre {c}">{c.upper()}</span>')
        else:
            out.append('<span class="tyre u">?</span>')
    return "".join(out)


def compound_on_lap(row, lap):
    for st in (row or {}).get("stints") or []:
        a, b = st.get("lap_start"), st.get("lap_end")
        if a is not None and b is not None and a <= lap <= b:
            return (st.get("compound") or "").title() or None
    return None


# ----------------------------------------------------------------------------- race rows


def driver_cell(name, code, team_v, tags=""):
    return (f'<div class="drv"><span class="swatch" style="background:var(--{team_v})"></span>'
            f'<span class="drv-name">{esc(name)}</span> <span class="drv-code">{esc(code or "")}</span>'
            f'{tags}</div>')


def gap_text(gap):
    """'+5.688' -> '+5.688s'; '+1 Lap' -> '+1 lap'; None -> ''."""
    if not gap:
        return ""
    g = str(gap)
    if re.search(r"lap", g, re.I):
        return g.lower()
    if re.fullmatch(r"\+?[\d:.]+", g):
        return (g if g.startswith("+") else "+" + g) + "s"
    return g


def mark_classified(rows):
    """Jolpica gives every car a numeric position. A retiree who completed at least 90% of the winner's
    laps (rounded down) is classified in the official result and keeps its place in the table;
    the others are not classified (NC). Sets r["_classified_retiree"]."""
    top = max((r.get("laps") or 0 for r in rows), default=0)
    need_laps = int(0.9 * top)
    for r in rows:
        r["_classified_retiree"] = bool(top and r.get("finished") is False and r.get("position") is not None
                                        and (r.get("laps") or 0) >= need_laps)


def finish_cell(r):
    """(fin, time_text) for a race or sprint row, following the template's conventions."""
    pos = r.get("position")
    status = r.get("status") or ""
    rt = r.get("retirement_type")
    if r.get("finished") is not False and (r.get("finished") or r.get("race_time") or r.get("gap")):
        fin = str(pos) if pos is not None else "NC"
        if pos == 1 or (r.get("race_time") and not r.get("gap")):
            return fin, r.get("race_time") or "—"
        return fin, gap_text(r.get("gap")) or "—"
    laps = r.get("laps") or 0
    if rt == "DNS" or status.lower() in ("did not start", "dns"):
        return "DNS", "DNS"
    if rt == "DSQ" or status.upper() == "DSQ":
        return "DSQ", "DSQ"
    dnf = f"DNF — {laps} laps" if laps != 1 else "DNF — 1 lap"
    if r.get("_classified_retiree"):
        return str(pos), dnf
    return "NC", dnf


def row_cells(r, overrides):
    """(fin, time, grid, pts) exactly as shown in the race table, after any prose overrides."""
    fin, time_s = finish_cell(r)
    cells = {"fin": fin, "time": time_s, "grid": grid_cell(r), "pts": fnum(r.get("points"))}
    cells.update({k: v for k, v in ((overrides or {}).get(r.get("code") or "", {})).items() if k in cells})
    return cells["fin"], cells["time"], cells["grid"], cells["pts"]


def is_dnf(fin, time_s):
    """Same rule scripts/validate.py uses to count DNFs."""
    return fin == "NC" or str(time_s).upper().startswith("DNF")


def grid_cell(r):
    if r.get("pit_lane_start"):
        q = r.get("quali_position")
        return "PL" if not q else f"PL (P{q} in quali)"
    g = r.get("grid")
    if not g:
        return "—"
    q, drop = r.get("quali_position"), r.get("grid_drop")
    if drop:
        return f"{g} ({q} in quali, −{drop} pen.)"
    return str(g)


def change_cell(r, fin):
    pg = r.get("positions_gained")
    if fin == "NC" or pg is None:
        return '<td class="same">—</td>'
    if pg > 0:
        return f'<td class="up">▲{pg}</td>'
    if pg < 0:
        return f'<td class="down">▼{abs(pg)}</td>'
    return '<td class="same">—</td>'


def race_table(rows, fl_code, prose_colors, overrides):
    body = []
    for r in rows:
        fin, time_s, grid, pts = row_cells(r, overrides)
        tags = ' <span class="tag fl">FL</span>' if r.get("code") == fl_code and fl_code else ""
        v = team_var(r.get("team"), prose_colors)
        hl = ' class="row-highlight"' if fin == "1" else ""
        body.append(
            f'<tr{hl}><td class="num-mono">{esc(fin)}</td>'
            f'<td>{driver_cell(r.get("driver"), r.get("code"), v, tags)}</td>'
            f'<td>{esc(r.get("team"))}</td><td class="num-mono">{esc(grid)}</td>'
            f'{change_cell(r, fin)}<td>{tyre_chips(r.get("tyres"))}</td>'
            f'<td class="num-mono">{esc(time_s)}</td><td class="num-mono">{esc(pts)}</td></tr>')
    return ("<thead><tr><th>Fin.</th><th>Driver</th><th>Team</th><th>Grid</th><th>Change</th>"
            "<th>Strategy</th><th>Time / Retired</th><th>Pts</th></tr></thead>"
            "<tbody>" + "".join(body) + "</tbody>")


# ----------------------------------------------------------------------------- sections


def sec(title, note, inner):
    """One <section> with the template's header block. `title` is already HTML-safe."""
    note_html = f'<div class="note">{esc(note)}</div>' if note else ""
    return (f'<section>\n<div class="sec-head"><h2>{title}</h2>{note_html}</div>\n'
            f'{inner}\n</section>')


def date_range(weekend):
    days = sorted({(s.get("date") or (s.get("start_utc") or "")[:10]) for s in weekend.get("sessions") or []
                   if (s.get("date") or s.get("start_utc"))})
    race_day = weekend.get("date")
    if race_day and race_day not in days:
        days.append(race_day)
    days = sorted(d for d in days if d)
    if not days:
        return ""
    a, b = (datetime.fromisoformat(days[0]), datetime.fromisoformat(days[-1]))
    if a.month == b.month and a.year == b.year:
        txt = f"{a.day}–{b.day} {b.strftime('%b').upper()} {b.year}" if a.day != b.day else f"{b.day} {b.strftime('%b').upper()} {b.year}"
    else:
        txt = f"{a.day} {a.strftime('%b').upper()} – {b.day} {b.strftime('%b').upper()} {b.year}"
    return txt


def split_title(name):
    name = (name or "Grand Prix").strip()
    m = re.match(r"^(.*?)(\s*Grand Prix)$", name, re.I)
    if m and m.group(1):
        return m.group(1), m.group(2).strip()
    words = name.split()
    return (" ".join(words[:-1]), words[-1]) if len(words) > 1 else ("", name)


def neutralisation_text(events):
    if not events:
        return ""
    names = {"SC": "Safety Car", "VSC": "VSC", "RED": "Red flag"}
    bits = []
    for n in events.get("neutralisations") or []:
        a, b = n.get("start_lap"), n.get("end_lap")
        lap = (f" lap {a}" if b in (None, a) else f" laps {a}–{b}") if a is not None else ""
        bits.append(names.get(n.get("type"), n.get("type", "")) + lap)
    return ", ".join(bits)


def build_hero(d, rows, prose, colors):
    wk = d["weekend"]
    derived = d.get("derived") or {}
    qrows = get(d, "qualifying", "results", default=[]) or []
    events = get(d, "race", "events")
    winner = next((r for r in rows if r.get("position") == 1), rows[0] if rows else {})
    pole = next((q for q in qrows if q.get("position") == 1), None)
    total = p_get(prose, "total_rounds") or wk.get("total_rounds")
    rnd = f'ROUND {wk.get("round")}' + (f" OF {total}" if total else "")
    if not total:
        NOTES.append('rounds in the season: add "total_rounds" to the prose file for the "ROUND X OF Y" kicker.')
    place = ", ".join(x for x in (wk.get("circuit"), wk.get("locality"), wk.get("country")) if x)
    kicker = f'{rnd} &nbsp;·&nbsp; {esc(date_range(wk))} &nbsp;·&nbsp; {esc(place)}'
    base, hl = split_title(wk.get("name"))
    hl = p_get(prose, "hero.highlight", hl)
    summary = p_get(prose, "hero.summary")

    # winner
    wsub = [winner.get("race_time") or ""]
    sw = get(derived, "winner", "season_wins")
    if sw:
        wsub.append(f"{ordinal(sw)} win of the season")
    # pole
    psub = ""
    pname, pteam = "—", ""
    if pole:
        pname, pteam = pole.get("driver"), pole.get("team")
        bits = [pole.get("best_time") or pole.get("q3") or ""]
        second = next((q for q in qrows if q.get("position") == 2), None)
        gap = second.get("gap_in_final_session_s") if second else None
        if gap and second.get("final_session") == pole.get("final_session"):
            bits.append(f"+{gap:.3f}s to {surname(second.get('driver'))}")
        psub = " · ".join(b for b in bits if b)
    # neutralisations
    neu = neutralisation_text(events)
    nsub = neu if neu else ("No Safety Car / VSC" if events else "")
    # DNFs: counted exactly as the table shows them (validator uses the same rule)
    shown = [row_cells(r, p_get(prose, "overrides.race", {})) for r in rows]
    dns = sum(1 for c in shown if c[0] == "DNS")
    dnf_rows = [r for r, c in zip(rows, shown) if is_dnf(c[0], c[1])]
    starters = len(rows) - dns
    dnf_names = ", ".join(surname(r.get("driver")) for r in dnf_rows)
    stats = [
        (esc(winner.get("driver")), f'RACE WINNER — {esc((winner.get("team") or "").upper())}', esc(" · ".join(x for x in wsub if x))),
        (esc(pname), f'POLE POSITION — {esc((pteam or "").upper())}', esc(psub)),
        (f'{wk.get("total_laps") or winner.get("laps") or "?"} laps', "RACE DISTANCE", esc(nsub)),
        (f"{len(dnf_rows)} / {starters}", "DNFs", esc(dnf_names or "none")),
    ]
    cells = "".join(f'<div class="hero-stat"><div class="num">{n}</div><div class="lbl">{l}</div>'
                    f'<div class="sub">{s}</div></div>' for n, l, s in stats)
    return (f'<div class="hero">\n  <div class="hero-inner">\n    <div class="kicker"><span class="dot"></span>{kicker}</div>\n'
            f'    <h1 class="title">FORMULA 1<br>{esc(base)} <em>{esc(hl)}</em></h1>\n'
            f'    <p class="subtitle">{esc(summary)}</p>\n    <div class="hero-stats">{cells}</div>\n  </div>\n</div>')


def build_podium(d, rows, prose, colors):
    wk = d["weekend"]
    top = [r for r in rows if r.get("position") in (1, 2, 3)]
    top.sort(key=lambda r: r["position"])
    cards = []
    for r in top:
        p = r["position"]
        v = team_var(r.get("team"), colors)
        grid = "from the pit lane" if r.get("pit_lane_start") else f'P{r.get("grid")}'
        gap = (f'<div class="gap leader">WINNER — {esc(r.get("race_time") or "")}</div>' if p == 1
               else f'<div class="gap">{esc(gap_text(r.get("gap")))}</div>')
        note = need(f"podium_notes.{p}", p_get(prose, f"podium_notes.{p}"))
        meta = f'<div class="meta">{esc(note)}</div>' if note else ""
        cards.append(
            f'<div class="podium-card p{p}"><div class="pos-badge"><span class="swatch" style="background:var(--{v})"></span>'
            f'<span class="n">P{p}</span> · {esc(r.get("team"))}</div><h3>{esc(r.get("driver"))}</h3>'
            f'<div class="team">Started {grid}</div>{gap}{meta}</div>')
    # fastest lap + driver of the day
    extra = []
    fl = get(d, "race", "fastest_lap")
    if fl:
        frow = next((r for r in rows if r.get("code") == fl.get("code")), {})
        v = team_var(fl.get("team"), colors)
        auto = []
        if fl.get("lap"):
            comp = compound_on_lap(frow, fl["lap"])
            auto.append(f'Set on lap {fl["lap"]}' + (f" on {comp} tyres" if comp else "") + ".")
        if fl.get("avg_speed_kph"):
            auto.append(f'Average speed {fl["avg_speed_kph"]:.3f} km/h.')
        note = p_get(prose, "fastest_lap_note") or " ".join(auto)
        fin = frow.get("position")
        finish = f"finished P{fin}" if frow.get("finished") and fin else "did not finish" if frow else ""
        extra.append(
            f'<div class="dnf-card" style="border-left-color:var(--{v});"><div class="lap" style="color:var(--{v});">FASTEST LAP OF THE RACE</div>'
            f'<h4>{esc(fl.get("driver"))} — {esc(fl.get("time"))}</h4><div class="team">{esc(fl.get("team"))} · {esc(finish)}</div>'
            f'{card_p(note)}</div>')
    dotd = p_get(prose, "driver_of_the_day")
    if isinstance(dotd, dict) and (dotd.get("driver") or dotd.get("note")):
        who = dotd.get("driver")
        row = next((r for r in rows if who and (slug(who) in slug(r.get("driver")) or slug(r.get("driver")) in slug(who)
                                                  or slug(who) == slug(r.get("code")))), None)
        v = team_var(row.get("team"), colors) if row else "haas"
        sub = (f'{row.get("team")} · finished P{row.get("position")}' if row and row.get("finished") else
               (row.get("team") if row else ""))
        extra.append(
            f'<div class="dnf-card" style="border-left-color:var(--{v});"><div class="lap" style="color:var(--{v});">DRIVER OF THE DAY — FAN VOTE</div>'
            f'<h4>{esc(row.get("driver") if row else (who or "Not yet published"))}</h4><div class="team">{esc(sub)}</div>'
            f'{card_p(dotd.get("note"))}</div>')
    else:
        MISSING.append("driver_of_the_day {driver, note} (always needs a web search; the card is left out without it)")
    note = f'Gap is to the race winner, at the chequered flag after {wk.get("total_laps") or ""} laps.'
    inner = (f'<div class="podium">{"".join(cards)}</div>'
             + (f'<div class="dnf-grid" style="margin-top:16px;">{"".join(extra)}</div>' if extra else ""))
    return sec("The podium", note, inner)


def fmt_range(st, unit="", digits=0):
    if not st:
        return "—"
    lo, hi = st.get("min"), st.get("max")
    if digits == -1:  # whole numbers
        f = lambda x: str(int(round(x)))
    else:
        f = (lambda x: f"{x:.{digits}f}") if digits else (lambda x: fnum(x))
    return f"{f(lo)}{unit}" if lo == hi else f"{f(lo)}–{f(hi)}{unit}"


def session_blocks(d):
    """[(label, block)] in running order for everything that has results."""
    out = []
    for p in d.get("practice") or []:
        out.append((p.get("session"), p))
    for key in ("sprint_qualifying", "sprint", "qualifying"):
        b = d.get(key)
        if b and (b.get("results")):
            out.append((b.get("session") or key.replace("_", " ").title(), b))
    race = d.get("race")
    if race:
        out.append(("Race", race))
    return out


def day_label(block, wk):
    iso = (block.get("start_utc") or "")
    try:
        dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except ValueError:
        return ""
    local = None
    for s in wk.get("sessions") or []:
        if s.get("start_utc") == block.get("start_utc") and s.get("start_local"):
            local = s["start_local"]
    if local:  # 'Sun 08 Jun 14:00 CEST'
        return local
    return dt.strftime("%a %d %b") + (f", {dt.strftime('%H:%M')} UTC" if block.get("session") == "Race" else "")


def build_weather(d, prose):
    wk = d["weekend"]
    rain_prose = p_get(prose, "rain_chance", {}) or {}
    cond_prose = p_get(prose, "weather_conditions", {}) or {}
    body, any_wx = [], False
    for label, b in session_blocks(d):
        w = b.get("weather")
        if not w:
            continue
        any_wx = True
        rain = rain_prose.get(label) or ("Rain recorded" if w.get("rain_seen") else "None recorded")
        cond = cond_prose.get(label) or ("Rain recorded" if w.get("rain_seen") else "Dry")
        hl = ' class="row-highlight"' if label == "Race" else ""
        body.append(f'<tr{hl}><td>{esc(label)} ({esc(day_label(b, wk))})</td>'
                    f'<td class="num-mono">{esc(fmt_range(w.get("air_temp_c"), "°C", 1))}</td>'
                    f'<td class="num-mono">{esc(fmt_range(w.get("track_temp_c"), "°C", 1))}</td>'
                    f'<td class="num-mono">{esc(fmt_range(w.get("humidity_pct"), "%", -1))}</td>'
                    f'<td class="num-mono">{esc(fmt_range(w.get("wind_speed_ms"), " m/s", 1))}</td>'
                    f'<td>{esc(cond)}</td><td class="num-mono">{esc(rain)}</td></tr>')
    if not any_wx:
        NOTES.append("no weather in the JSON (OpenF1 missing): weather section left out.")
        return ""
    summary = need("weather_summary", p_get(prose, "weather_summary"))
    note = f'{wk.get("circuit") or ""}' + (f" — {summary}" if summary else "")
    inner = ('<div class="table-scroll"><table><thead><tr><th>Session</th><th>Air Temp</th><th>Track Temp</th>'
             '<th>Humidity</th><th>Wind</th><th>Conditions</th><th>Rain</th></tr></thead><tbody>'
             + "".join(body) + "</tbody></table></div>"
             + para(need("weather_note", p_get(prose, "weather_note")), "margin-top:18px;"))
    return sec("Weather conditions", note, inner)


def build_grid(d, rows, prose, colors):
    fl = get(d, "race", "fastest_lap") or {}
    table = race_table(rows, fl.get("code"), colors, p_get(prose, "overrides.race", {}))
    note = ("Starting position (grid) — where different from qualifying, the quali position is shown alongside — "
            "finishing position and points. Sorted by finish.")
    kept = [r.get("driver") for r in rows if r.get("_classified_retiree")
            and finish_cell(r)[0].isdigit() and finish_cell(r)[1].startswith("DNF")]
    auto = (f"Classified despite retiring (completed at least 90% of the race distance): {', '.join(kept)}."
            if kept else "")
    foot = " ".join(x for x in (auto, p_get(prose, "grid_footnote")) if x)
    inner = (f'<div class="table-scroll"><table>{table}</table></div>' + small_note(foot))
    return sec(f"Grid → Result — all {len(rows)} drivers", note, inner)


def pit_cells(r, width):
    stops = r.get("pit_stops")
    cells = []
    if stops is not None:
        for s in stops[:width]:
            dur = s.get("duration_s")
            cells.append(f'L{s.get("lap")} · {dur:.3f}s' if dur is not None else f'L{s.get("lap")}')
    else:  # tyre-stint fallback: only the lap each stint ended on
        st = r.get("stints") or []
        for s in st[:-1][:width]:
            cells.append(f'L{s.get("lap_end")}' if s.get("lap_end") else "—")
    return cells + ["—"] * (width - len(cells))


def build_strategy(d, rows, prose, colors):
    have = [r for r in rows if r.get("pit_stops") or r.get("stints")]
    if not have:
        NOTES.append("no pit-stop or tyre-stint data: Strategy & pit stops section left out.")
        return ""
    width = max(3, max((len(r.get("pit_stops") or []) for r in rows), default=0))
    winner = next((r for r in rows if r.get("position") == 1), rows[0])
    wv = team_var(winner.get("team"), colors)
    wstops = ", ".join(str(s["lap"]) for s in (winner.get("pit_stops") or [])) or \
        ", ".join(str(s.get("lap_end")) for s in (winner.get("stints") or [])[:-1] if s.get("lap_end"))
    wnote = need("strategy.winner_note", p_get(prose, "strategy.winner_note"))
    cards = [
        f'<div class="dnf-card" style="border-left-color:var(--{wv});"><div class="lap" style="color:var(--{wv});">WINNING STRATEGY</div>'
        f'<h4>{esc(winner.get("driver"))} — {esc(winner.get("strategy") or "n/a")}</h4>'
        f'<div class="team">{esc(winner.get("team"))}{" · stops on laps " + esc(wstops) if wstops else " · no stops recorded"}</div>'
        f'{card_p(wnote)}</div>']
    fs = (get(d, "race", "pit_stops", "summary", "fastest_stops", default=[]) or [None])[0]
    if fs:
        cards.append(
            f'<div class="dnf-card" style="border-left-color:var(--accent-yellow);"><div class="lap">FASTEST PIT STOP</div>'
            f'<h4>{esc(fs.get("driver"))} — {fs["duration_s"]:.3f}s</h4><div class="team">{esc(fs.get("team"))} · lap {esc(fs.get("lap"))}</div>'
            f'{card_p(p_get(prose, "strategy.fastest_stop_note"))}</div>')
    # split of strategies among classified finishers
    fin_rows = [r for r in rows if r.get("finished") and r.get("pit_stop_count") is not None]
    if fin_rows:
        names = {0: "no-stopper", 1: "one-stopper", 2: "two-stopper", 3: "three-stopper"}
        counts = {}
        for r in fin_rows:
            counts[r["pit_stop_count"]] = counts.get(r["pit_stop_count"], 0) + 1
        head = " · ".join(f'{c} {names.get(k, f"{k}-stop")}{"s" if c != 1 else ""}' for k, c in sorted(counts.items(), key=lambda kv: kv[0]))
        seqs = {}
        for r in fin_rows:
            if r.get("strategy"):
                seqs[r["strategy"]] = seqs.get(r["strategy"], 0) + 1
        top = max(seqs.items(), key=lambda kv: kv[1]) if seqs else None
        sub = f'{top[0]} used by {top[1]} finisher{"s" if top[1] != 1 else ""}' if top else ""
        cards.append(
            f'<div class="dnf-card" style="border-left-color:var(--accent-yellow);"><div class="lap">STRATEGY SPLIT</div>'
            f'<h4>{esc(head)}</h4><div class="team">{esc(sub)}</div>{card_p(p_get(prose, "strategy.split_note"))}</div>')
    head_cells = "".join(f"<th>Stop {i + 1}</th>" for i in range(width))
    body = []
    for r in rows:
        fin, _ = finish_cell(r)
        cells = "".join(f'<td class="num-mono">{esc(c)}</td>' for c in pit_cells(r, width))
        body.append(f'<tr><td class="num-mono">{esc(fin)}</td><td>{esc(r.get("driver"))}</td><td>{esc(r.get("team"))}</td>{cells}</tr>')
    inner = (f'<div class="dnf-grid">{"".join(cards)}</div>'
             f'<div class="table-scroll" style="margin-top:20px;"><table><thead><tr><th>Pos</th><th>Driver</th><th>Team</th>{head_cells}</tr></thead>'
             f'<tbody>{"".join(body)}</tbody></table></div>' + small_note(p_get(prose, "strategy.table_note")))
    note = "Compounds are per stint; stop times are the pit-lane stationary-plus-transit time the timing feed reports."
    return sec("Strategy &amp; pit stops", note, inner)


# ---- sessions

def practice_panel(pid, blk, note, active):
    rows = []
    for r in blk.get("results") or []:
        if r.get("best_lap"):
            t = r["best_lap"] if r.get("position") == 1 or not r.get("gap") else r["gap"]
        else:
            t = "No time"
        rows.append(f'<tr><td class="num-mono">{esc(r.get("position") if r.get("position") is not None else "—")}</td>'
                    f'<td>{esc(r.get("driver"))}</td><td>{esc(r.get("team"))}</td>'
                    f'<td class="num-mono">{esc(t)}</td><td class="num-mono">{esc(r.get("laps") if r.get("laps") is not None else "—")}</td></tr>')
    return panel(pid, '<thead><tr><th>Pos</th><th>Driver</th><th>Team</th><th>Time / Gap</th><th>Laps</th></tr></thead>', rows, note, active)


def panel(pid, head, rows, note, active):
    cls = "session-panel active" if active else "session-panel"
    return (f'<div class="{cls}" id="{pid}" role="tabpanel" aria-labelledby="tab-{pid}">\n'
            f'<div class="table-scroll"><table>{head}<tbody>{"".join(rows)}</tbody></table></div>\n{small_note(note)}\n</div>')


def quali_stage_limits(rows):
    n = len(rows)
    has_q3 = any(r.get("q3") for r in rows)
    has_q2 = any(r.get("q2") for r in rows)
    n_q3 = 10 if has_q3 else 0
    q1_out = 5 if n <= 20 else 6
    n_q2 = max(sum(1 for r in rows if r.get("q2")), n - q1_out) if has_q2 else 0
    return {"q1": n, "q2": n_q2, "q3": n_q3}


def quali_panel(pid, blk, race_by_code, note, active):
    rows_in = blk.get("results") or []
    lim = quali_stage_limits(rows_in)
    out = []
    for r in rows_in:
        pos = r.get("position")
        tags = ""
        if pos == 1:
            tags += ' <span class="tag pole">POLE</span>'
        rr = race_by_code.get(r.get("code")) or {}
        if rr.get("pit_lane_start"):
            tags += ' <span class="tag dnf">PIT LANE</span>'
        elif rr.get("grid_drop"):
            tags += f' <span class="tag dnf">−{rr["grid_drop"]} GRID</span>'
        cells = []
        for q in ("q1", "q2", "q3"):
            t = r.get(q)
            if t:
                cells.append(t)
            elif pos is not None and pos <= lim[q]:
                cells.append("No time")
                tags += f' <span class="tag dnf">NO {q.upper()} TIME</span>'
            else:
                cells.append("—")
        hl = ' class="row-highlight"' if pos == 1 else ""
        out.append(f'<tr{hl}><td class="num-mono">{esc(pos)}</td><td>{esc(r.get("driver"))}{tags}</td><td>{esc(r.get("team"))}</td>'
                   + "".join(f'<td class="num-mono">{esc(c)}</td>' for c in cells) + "</tr>")
    auto = []
    p1 = next((r for r in rows_in if r.get("position") == 1), None)
    p2 = next((r for r in rows_in if r.get("position") == 2), None)
    if p1 and p2 and p2.get("gap_in_final_session_s") and p2.get("final_session") == p1.get("final_session"):
        auto.append(f'Pole by {p2["gap_in_final_session_s"]:.3f}s over {surname(p2.get("driver"))}.')
    tl = get(blk, "events", "track_limits_deleted", default=0)
    if tl:
        auto.append(f"{tl} lap time(s) deleted for track limits.")
    text = " ".join(auto + ([note] if note else []))
    return panel(pid, '<thead><tr><th>Pos</th><th>Driver</th><th>Team</th><th>Q1</th><th>Q2</th><th>Q3</th></tr></thead>', out, text, active)


def sprint_panel(pid, d, race_by_code, note, active):
    sp = d.get("sprint") or {}
    mark_classified(sp.get("results") or [])
    sq = {r.get("code"): r for r in (get(d, "sprint_qualifying", "results", default=[]) or [])}
    out = []
    for r in sp.get("results") or []:
        fin, time_s = finish_cell(r)
        sqr = sq.get(r.get("code"))
        sq_txt = f'P{sqr["position"]}' if sqr and sqr.get("position") else "—"
        grid = r.get("grid")
        grid_txt = ("PL" if r.get("pit_lane_start") else str(grid)) if grid not in (None, "") else "—"
        if r.get("points") is not None:
            pts = fnum(r["points"])
        else:
            pts = str([8, 7, 6, 5, 4, 3, 2, 1][r["position"] - 1]) if fin.isdigit() and int(fin) <= 8 else "0"
        out.append(f'<tr><td class="num-mono">{esc(fin if fin.isdigit() else r.get("position") or fin)}</td><td>{esc(r.get("driver"))}</td>'
                   f'<td>{esc(r.get("team"))}</td><td class="num-mono">{esc(sq_txt)}</td><td class="num-mono">{esc(grid_txt)}</td>'
                   f'<td class="num-mono">{esc(time_s)}</td><td class="num-mono">{esc(pts)}</td></tr>')
    auto = get(sp, "events")
    extra = []
    if auto:
        for p in auto.get("penalties") or []:
            extra.append(f'{"/".join(p.get("codes") or []) or "?"}: {p.get("penalty")}' + (f' ({p["reason"]})' if p.get("reason") else ""))
    text = " ".join(x for x in ["Sprint points: 8-7-6-5-4-3-2-1 for the top 8.", ("Penalties: " + "; ".join(extra) + ".") if extra else "", note] if x)
    return panel(pid, '<thead><tr><th>Pos</th><th>Driver</th><th>Team</th><th>Sprint Quali</th><th>Sprint Grid</th><th>Sprint Result</th><th>Pts</th></tr></thead>', out, text, active)


def build_sessions(d, rows, prose):
    race_by_code = {r.get("code"): r for r in rows}
    notes = p_get(prose, "session_notes", {}) or {}
    tabs, panels, names = [], [], []

    def add(pid, title, make):
        active = not tabs
        tabs.append(f'<button type="button" class="tab{" active" if active else ""}" role="tab" id="tab-{pid}" '
                    f'aria-selected="{"true" if active else "false"}" aria-controls="{pid}" data-tab="{pid}">{esc(title.upper())}</button>')
        panels.append(make(active))
        names.append(title)

    for blk in d.get("practice") or []:
        m = re.search(r"(\d)", blk.get("session") or "")
        if not (blk.get("results") and m):
            continue
        pid = f"fp{m.group(1)}"
        add(pid, blk["session"], lambda a, b=blk, p=pid: practice_panel(p, b, notes.get(p), a))
    if get(d, "sprint", "results"):
        add("sprint", "Sprint", lambda a: sprint_panel("sprint", d, race_by_code, notes.get("sprint"), a))
    if get(d, "qualifying", "results"):
        add("quali", "Qualifying", lambda a: quali_panel("quali", d["qualifying"], race_by_code, notes.get("quali"), a))
    if not tabs:
        NOTES.append("no session data: Weekend sessions section left out.")
        return ""
    note = "Sessions shown: " + ", ".join(names) + "."
    inner = (f'<div class="tabs" role="tablist" aria-label="Weekend sessions">{"".join(tabs)}</div>\n' + "\n".join(panels))
    return sec("Weekend sessions", note, inner)


# ---- retirements, penalties, incidents

def build_incidents(d, rows, prose, colors):
    r_notes = p_get(prose, "retirement_notes", {}) or {}
    p_notes = p_get(prose, "penalty_notes", {}) or {}
    g_notes = p_get(prose, "grid_notes", {}) or {}
    retired = sorted((r for r in rows if r.get("finished") is False), key=lambda r: (r.get("laps") or 0, r.get("position") or 99))
    cards = []
    for r in retired:
        code = r.get("code")
        n = r_notes.get(code)
        lap_override, text = (n.get("lap"), n.get("text")) if isinstance(n, dict) else (None, n)
        laps = r.get("laps") or 0
        rt = r.get("retirement_type")
        if rt == "DNS":
            label, verb = "DID NOT START", "Did not start"
        elif rt == "DSQ":
            label, verb = "DISQUALIFIED", "Disqualified"
        elif lap_override:
            label, verb = f"LAP {lap_override} (RETIRED)", "Retired"
        elif laps == 0:
            label, verb = "LAP 1 (RETIRED)", "Retired on the first lap"
        else:
            label, verb = f"AFTER {laps} LAPS", f"Retired after {laps} completed laps"
        auto = f'{verb}. Classification status: {r.get("status")}.'
        if text is None:
            what = {"DNS": "why they did not start", "DSQ": "why they were disqualified"}.get(rt, f"cause of the '{r.get('status')}' retirement")
            MISSING.append(f"retirement_notes.{code} ({what}; the card shows only the status label)")
        grid = "pit lane" if r.get("pit_lane_start") else f'P{r.get("grid")}' if r.get("grid") else "—"
        cards.append(f'<div class="dnf-card"><div class="lap">{esc(label)}</div><h4>{esc(r.get("driver"))} — {esc(r.get("team"))}</h4>'
                     f'<div class="team">Started {esc(grid)}</div>{card_p(text or auto)}</div>')
    # penalties and grid penalties
    events = get(d, "race", "events") or {}
    for p in events.get("penalties") or []:
        code = "/".join(p.get("codes") or []) or p.get("code") or "?"
        who = next((r for r in rows if r.get("code") == (p.get("codes") or [p.get("code")])[0]), {})
        lap = p.get("lap")
        text = p_notes.get(code) or (p.get("reason") or "").capitalize()
        if not p_notes.get(code) and not p.get("reason"):
            MISSING.append(f"penalty_notes.{code} (reason for the {p.get('penalty')})")
        cards.append(f'<div class="dnf-card" style="border-left-color:var(--accent-yellow);"><div class="lap">PENALTY{" · LAP " + esc(lap) if lap else ""}</div>'
                     f'<h4>{esc(who.get("driver") or code)} — {esc(p.get("penalty"))}</h4><div class="team">{esc(who.get("team") or "")}</div>{card_p(text)}</div>')
    for g in get(d, "race", "grid_penalties", default=[]) or []:
        who = next((r for r in rows if r.get("code") == g.get("code")), {})
        what = "Pit-lane start" if g.get("type") == "pit_lane_start" else f'Grid penalty: {g.get("places_lost")} places'
        sub = f'Qualified P{g.get("quali_position")}' + (f', started P{g.get("grid")}' if g.get("grid") else "")
        text = g_notes.get(g.get("code"))
        if not g_notes.get(g.get("code")):
            MISSING.append(f"grid_notes.{g.get('code')} (reason for the grid penalty / pit-lane start)")
        cards.append(f'<div class="dnf-card" style="border-left-color:var(--accent-yellow);"><div class="lap">GRID</div>'
                     f'<h4>{esc(who.get("driver") or g.get("driver"))} — {esc(what)}</h4><div class="team">{esc(sub)}</div>{card_p(text)}</div>')
    auto_bits = []
    neu = neutralisation_text(events)
    if neu:
        auto_bits.append(neu)
    if events.get("track_limits_deleted"):
        auto_bits.append(f'{events["track_limits_deleted"]} lap time(s) deleted for track limits')
    shown = [row_cells(r, p_get(prose, "overrides.race", {})) for r in rows]
    dnf_count = sum(1 for c in shown if is_dnf(c[0], c[1]))
    starters = sum(1 for c in shown if c[0] != "DNS")
    note = f"How, when, and on which lap — {dnf_count} DNFs from {starters} starters."
    inner = (f'<div class="dnf-grid">{"".join(cards)}</div>' if cards else para("No retirements or penalties were recorded."))
    inner += small_note("Race control: " + " · ".join(auto_bits) + ".", 14) if auto_bits else ""
    inner += para(p_get(prose, "incidents_note"), "margin-top:22px;")
    return sec("Retirements, penalties &amp; incidents", note, inner)


def build_teammates(d, rows, colors):
    battles = get(d, "derived", "teammate_battles", default=[]) or []
    if not battles:
        return ""
    by_code = {r.get("code"): r for r in rows}
    body = []
    for b in battles:
        v = team_var(b.get("team"), colors)
        q = by_code.get(b.get("quali_ahead")) or {}
        rc = by_code.get(b.get("race_ahead")) or {}
        body.append(f'<tr><td><div class="drv"><span class="swatch" style="background:var(--{v})"></span>{esc(b.get("team"))}</div></td>'
                    f'<td>{esc(q.get("driver") or "—")}</td><td>{esc(rc.get("driver") or "—")}</td></tr>')
    inner = ('<div class="table-scroll"><table><thead><tr><th>Team</th><th>Ahead in qualifying</th><th>Ahead in the race</th></tr></thead>'
             f'<tbody>{"".join(body)}</tbody></table></div>')
    return sec("Team-mate head-to-head", "Qualifying order and race finishing order within each team.", inner)


# ---- standings

def js_entries(items):
    lines = []
    for it in items:
        parts = [f'p: {it["p"]}', f'name: {json.dumps(it["name"], ensure_ascii=False)}',
                 f'team: {json.dumps(it["team"])}', f'pts: {fnum(it["pts"])}']
        if it.get("gain"):
            parts.append(f'gain: {fnum(it["gain"])}')
        if it.get("chg"):
            parts.append(f'chg: {int(it["chg"])}')
        lines.append("  {" + ", ".join(parts) + "},")
    return "\n".join(lines)


def standings_data(d, rows, colors):
    by_code = {r.get("code"): r for r in rows}
    st = d.get("standings") or {}
    drivers, cons = [], []
    for x in st.get("drivers") or []:
        team = (by_code.get(x.get("code")) or {}).get("team") or x.get("team")  # current team wins
        drivers.append({"p": x["position"], "name": x["driver"], "team": team_var(team, colors), "pts": x["points"],
                        "gain": x.get("points_gained"), "chg": x.get("position_change"), "_team": team})
    for x in st.get("constructors") or []:
        cons.append({"p": x["position"], "name": x["team"], "team": team_var(x["team"], colors), "pts": x["points"],
                     "gain": x.get("points_gained"), "chg": x.get("position_change")})
    return drivers, cons


def title_line(d):
    """Auto footer for the standings: title picture, plus an explanation for drivers who scored for two teams."""
    st = d.get("standings") or {}
    tp = st.get("title_picture") or {}
    done = tp.get("remaining_races") == 0
    bits = []
    for label, key, name_key, left in (("Drivers", "drivers", "driver", "max_driver_points_available"),
                                       ("Constructors", "constructors", "team", "max_constructor_points_available")):
        rows = st.get(key) or []
        if len(rows) < 2:
            continue
        gap = fnum(round(rows[0]["points"] - rows[1]["points"], 1))
        if done:
            bits.append(f"{label}' champion: {rows[0][name_key]}, {gap} pts clear of {rows[1][name_key]}")
        else:
            verb = "leads" if key == "drivers" else "lead"
            bit = f"{label}: {rows[0][name_key]} {verb} {rows[1][name_key]} by {gap} pts"
            if tp.get(left) is not None:
                bit += f" with {fnum(tp[left])} still available"
            bits.append(bit)
    if done:
        bits.insert(0, "Final standings of the season")
    elif tp.get("remaining_races"):
        bits.append(f'{tp["remaining_races"]} rounds left ({tp.get("remaining_sprints", 0)} with a sprint)')
    line = " · ".join(bits) + "." if bits else ""
    swaps = [x for x in st.get("drivers") or [] if "," in (x.get("team") or "")]
    for x in swaps:
        teams = " and ".join(t.strip() for t in x["team"].split(","))
        line += (f" {x['driver']} scored for both {teams} this season, so those constructors' totals "
                 f"differ from the sum of their current drivers' points.")
    return line.strip()


def build_standings(d, prose, drivers, cons):
    wk = d["weekend"]
    tp = get(d, "standings", "title_picture") or {}
    rules = tp.get("points_rules") or {}
    pts_txt = "25-18-15-12-10-8-6-4-2-1" + (" (+1 for fastest lap, top 10)" if rules.get("driver_race") == 26 else "")
    note = f"All {len(drivers)} drivers and all {len(cons)} constructors. Points system: {pts_txt}."
    foot = " ".join(x for x in (title_line(d), p_get(prose, "standings_note")) if x)
    inner = ('<div class="standings-grid"><div><h3 style="font-weight:400; font-size:1.1rem; margin-bottom:14px;">Drivers\' Championship</h3>'
             '<div id="drv-standings"></div></div><div><h3 style="font-weight:400; font-size:1.1rem; margin-bottom:14px;">'
             'Constructors\' Championship</h3><div id="con-standings"></div></div></div>'
             + small_note(foot, 24))
    return sec(f'Championship standings — after Round {d["standings"].get("after_round") or wk.get("round")}', note, inner)


def build_season(d):
    recap = get(d, "season", "recap", default=[]) or []
    if not recap:
        return ""
    body = []
    for e in recap:
        hl = ' class="row-highlight"' if e.get("is_this_round") else ""
        sw = (e.get("sprint_winner") or {}).get("driver") or "—"
        body.append(f'<tr{hl}><td class="num-mono">{esc(e.get("round"))}</td><td>{esc(e.get("race"))}</td>'
                    f'<td>{esc((e.get("winner") or {}).get("driver") or "—")}</td><td>{esc((e.get("pole") or {}).get("driver") or "—")}</td><td>{esc(sw)}</td></tr>')
    inner = (f'<details class="season"><summary>SHOW ALL {len(recap)} ROUNDS</summary><div class="table-scroll"><table>'
             '<thead><tr><th>Rnd</th><th>Grand Prix</th><th>Winner</th><th>Pole</th><th>Sprint winner</th></tr></thead>'
             f'<tbody>{"".join(body)}</tbody></table></div></details>')
    return sec("Season so far", "Winners and pole-sitters, round by round.", inner)


def build_news(d, prose):
    radio = p_get(prose, "radio", []) or []
    news = p_get(prose, "news", []) or []
    if len(radio) < 2:
        MISSING.append("radio (2-3 team radio / quote blocks: {who, line})")
    if len(news) < 3:
        MISSING.append("news (3-6 cards: {headline, text})")
    if not radio and not news:
        return ""
    r_html = "".join(f'<div class="radio"><span class="who">{esc(x.get("who"))}</span><span class="line">"{esc(x.get("line"))}"</span></div>'
                     for x in radio)
    n_html = ('<div class="news-grid" style="margin-top:28px;">' + "".join(
        f'<div class="news-card"><h4>{esc(x.get("headline"))}</h4><p>{esc(x.get("text"))}</p></div>' for x in news) + "</div>") if news else ""
    return sec("Team radio, quotes &amp; headlines", f'Selected statements and storylines from {d["weekend"].get("circuit") or "the weekend"}.', r_html + n_html)


# ----------------------------------------------------------------------------- assembly


def load_template(path):
    raw = Path(path).read_text(encoding="utf-8")
    raw = re.sub(r"<!--.*?-->", "", raw, flags=re.S)  # comments may mention the tags; only real elements count
    style = re.search(r"<style>.*?</style>", raw, re.S)
    script = re.search(r"<script>.*?</script>", raw, re.S)
    if not style or not script:
        sys.exit(f"build_report: {path} has no <style> or <script> block")
    if len(re.findall(r"<script>", raw)) != 1 or len(re.findall(r"<style>", raw)) != 1:
        sys.exit(f"build_report: {path} must contain exactly one <style> and one <script> element")
    css = re.sub(r"/\*.*?\*/", "", style.group(0), flags=re.S)  # template-editing notes are not for the report
    return css, script.group(0)


def inject_team_colors(style):
    if not EXTRA_TEAM_COLORS:
        return style
    lines = "".join(f"\n    --{k}:{v};" for k, v in EXTRA_TEAM_COLORS.items())
    return style.replace(":root{", ":root{" + lines, 1)


def fill_script(script, drivers, cons):
    def swap(src, name, items):
        pat = re.compile(r"(const\s+%s\s*=\s*\[)(.*?)(\];)" % name, re.S)
        if len(pat.findall(src)) != 1:
            sys.exit(f"build_report: the template script must contain exactly one `const {name} = [...]`")
        return pat.sub(lambda m: m.group(1) + "\n" + js_entries(items) + "\n" + m.group(3), src, count=1)
    script = swap(script, "drivers", drivers)
    return swap(script, "constructors", cons)


def build(d, prose, template_path):
    colors = p_get(prose, "team_colors", {}) or {}
    rows = get(d, "race", "results", default=[]) or []
    if not rows:
        sys.exit("build_report: JSON has no race.results")
    style, script = load_template(template_path)
    if not p_get(prose, "hero.summary"):
        print("build_report: prose.hero.summary is required (1-2 sentences on the race's headline story).", file=sys.stderr)
        sys.exit(2)

    mark_classified(rows)
    for key, c in (d.get("completeness") or {}).items():
        if c.get("status") == "failed":
            NOTES.append(f"JSON section '{key}' failed when f1_data.py fetched it ({c.get('error')}); "
                         "whatever depends on it (for example a weather row) is missing from the page.")
    drivers, cons = standings_data(d, rows, colors)
    hero = build_hero(d, rows, prose, colors)
    sections = [
        build_podium(d, rows, prose, colors),
        build_weather(d, prose),
        build_grid(d, rows, prose, colors),
        build_strategy(d, rows, prose, colors),
        build_sessions(d, rows, prose),
        build_incidents(d, rows, prose, colors),
        build_teammates(d, rows, colors),
        build_standings(d, prose, drivers, cons) if drivers and cons else "",
        build_season(d),
        build_news(d, prose),
    ]
    if not (drivers and cons):
        NOTES.append("no standings in the JSON: standings section and script data left out. Validator will FAIL; add them by hand.")
    wk = d["weekend"]
    src = ["Jolpica (Ergast-compatible API)"] + (["OpenF1"] if get(d, "sources", "openf1") else [])
    src += [s for s in (p_get(prose, "sources_extra", []) or [])]
    fetched = (d.get("fetched_at") or "")[:10] or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    footer = f'DATA COMPILED FROM {esc(" & ".join(s.upper() for s in src))} · {esc(fetched)}'
    style = inject_team_colors(style)
    script = fill_script(script, drivers, cons) if drivers and cons else script
    title = f'{wk.get("name")} {wk.get("season") or ""} — Race Report'.replace("  ", " ")
    out = ("<!DOCTYPE html>\n<html lang=\"en\">\n<head>\n<meta charset=\"UTF-8\">\n"
           "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1.0\">\n"
           f"<title>{esc(title)}</title>\n{style}\n</head>\n<body>\n\n{hero}\n\n<div class=\"wrap\">\n\n"
           + "\n\n".join(s for s in sections if s)
           + f"\n\n</div>\n\n<footer>\n  {footer}\n</footer>\n\n{script}\n\n</body>\n</html>\n")
    return out


EXAMPLE_PROSE = {
    "total_rounds": 24,
    "hero": {"summary": "1-2 sentences: who won, how, and the key turning point.", "highlight": "optional: word(s) shown in red, default 'Grand Prix'"},
    "podium_notes": {"1": "how they won", "2": "their race", "3": "their race"},
    "fastest_lap_note": "optional; the card has an automatic line without it",
    "driver_of_the_day": {"driver": "Full Name", "note": "why fans picked them (omit the key if the vote is not published)"},
    "weather_summary": "dry all weekend",
    "weather_note": "1-3 sentences on how the weather shaped the race",
    "rain_chance": {"Race": "20%"},
    "weather_conditions": {"Race": "Overcast, dry"},
    "grid_footnote": "time penalties, DSQ notes... (omit if none)",
    "overrides": {"race": {"CODE": {"fin": "17", "time": "optional", "grid": "optional", "pts": "optional"}}},
    "strategy": {"winner_note": "why it worked", "fastest_stop_note": "", "split_note": "", "table_note": ""},
    "session_notes": {"fp1": "", "fp2": "", "fp3": "", "quali": "", "sprint": ""},
    "retirement_notes": {"CODE": {"lap": 23, "text": "what happened, and any Safety Car it caused"}},
    "penalty_notes": {"CODE": "reason, only when race control did not state one"},
    "grid_notes": {"CODE": "why this driver started from a penalised slot or the pit lane"},
    "incidents_note": "a flashpoint that was not a retirement (omit if none)",
    "standings_note": "optional: a mid-season swap, etc.",
    "radio": [{"who": "LAP 12 · Driver → Engineer (Team)", "line": "verbatim or flagged as paraphrase"}],
    "news": [{"headline": "storyline", "text": "2-4 sentences"}],
    "sources_extra": ["formula1.com", "RacingNews365"],
    "team_colors": {"sauber": "#52e252"},
}


def main():
    ap = argparse.ArgumentParser(description="Render the F1 race report HTML from f1_data.py JSON + a prose file.")
    ap.add_argument("--json", help="the file written by f1_data.py")
    ap.add_argument("--prose", help="prose JSON written by Claude (see --prose-example)")
    ap.add_argument("--out", help="output HTML path")
    ap.add_argument("--template", default=str(DEFAULT_TEMPLATE), help="template.html to take the CSS and script from")
    ap.add_argument("--prose-example", action="store_true", help="print an example prose file and exit")
    a = ap.parse_args()
    if a.prose_example:
        print(json.dumps(EXAMPLE_PROSE, indent=2, ensure_ascii=False))
        return 0
    if not (a.json and a.prose and a.out):
        ap.error("--json, --prose and --out are required (use --prose-example to see the prose format)")
    try:
        d = json.load(open(a.json, encoding="utf-8"))
        prose = json.load(open(a.prose, encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        print(f"build_report: cannot read input: {e}", file=sys.stderr)
        return 2
    page = build(d, prose, a.template)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(page, encoding="utf-8")
    print(f"built {a.out} ({len(page) / 1024:.0f} KB)")
    for m in dict.fromkeys(MISSING):
        print(f"MISSING prose: {m}")
    for n in dict.fromkeys(NOTES):
        print(f"NOTE: {n}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
