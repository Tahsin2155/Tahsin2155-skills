#!/usr/bin/env python3
"""Check a filled-in F1 race report (HTML) for structural and internal-consistency mistakes.

Usage:  python3 scripts/validate.py path/to/report.html

Prints PASS / WARN / FAIL lines and a summary.
Exit code: 0 = no FAIL, 1 = at least one FAIL, 2 = file could not be read.

What it checks: leftover {{tokens}}, CSS variables, session tabs/panels, the race
table (order, count, points scale), podium vs race table, hero stats, the standings
data (order, parseable, team colors), and standings vs race table / constructor totals.
What it cannot check: whether the real-world data is correct. Facts still need sources.
"""
import re
import sys
import unicodedata
from html.parser import HTMLParser

SCALE = [25, 18, 15, 12, 10, 8, 6, 4, 2, 1]
HALF_SCALE = [12.5, 9, 7.5, 6, 5, 4, 3, 2, 1, 0.5]
EXPECTED_SECTIONS = [
    ("podium", "The podium"),
    ("weather", "Weather"),
    ("grid", "Grid -> Result"),
    ("weekend sessions", "Weekend sessions"),
    ("retirements", "Retirements, penalties & incidents"),
    ("championship standings", "Championship standings"),
    ("radio", "Team radio, quotes & headlines"),
]

results = []  # (level, message)


# optional sections (key in the lowercase h2, label, a header cell that identifies its table)
OPTIONAL_SECTIONS = [
    ("strategy", "Strategy & pit stops", "Stop 1"),
    ("team-mate", "Team-mate head-to-head", "Ahead in qualifying"),
    ("season so far", "Season so far", "Grand Prix"),
]


def add(level, msg):
    results.append((level, msg))


def norm(s):
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[^a-z0-9 ]", "", s.lower())
    return re.sub(r"\s+", " ", s).strip()


def same_driver(a, b):
    a, b = norm(a), norm(b)
    return bool(a and b) and (a == b or a in b or b in a)


def num(text):
    m = re.match(r"\s*(-?\d+(?:\.\d+)?)", text or "")
    return float(m.group(1)) if m else None


def fmt(x):
    return str(int(x)) if float(x).is_integer() else str(x)


def strip_comments(h):
    h = re.sub(r"<!--.*?-->", "", h, flags=re.S)
    h = re.sub(r"/\*.*?\*/", "", h, flags=re.S)
    h = re.sub(r"(?m)^\s*//.*$", "", h)
    return h


class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.h2 = []
        self._h2 = None
        self.divs = []  # stack of (classes, id)
        self.panels = {}  # id -> {'rows': int, 'active': bool}
        self.tabs = []  # attribute dicts of button.tab
        self.tables = []  # {'head': [...], 'rows': [[cell,...]], 'panel': id|None}
        self._t = None
        self._row = None
        self._cell = None
        self._in_head = False
        self._namecap = False
        self.podium = []
        self._pod = None
        self._h3 = False
        self.hero = []
        self._cap = None

    def _panel(self):
        for cls, i in reversed(self.divs):
            if "session-panel" in cls:
                return i
        return None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = set((a.get("class") or "").split())
        if tag == "div":
            self.divs.append((cls, a.get("id")))
            depth = len(self.divs)
            if "session-panel" in cls and a.get("id"):
                self.panels[a["id"]] = {"rows": 0, "active": "active" in cls}
            if "podium-card" in cls:
                self._pod = {"cls": cls, "name": "", "text": "", "depth": depth}
                self.podium.append(self._pod)
            if "hero-stat" in cls:
                self.hero.append({"num": "", "lbl": ""})
            if ("num" in cls or "lbl" in cls) and self.hero and any(
                "hero-stat" in c for c, _ in self.divs[:-1]
            ):
                self._cap = (self.hero[-1], "num" if "num" in cls else "lbl", depth)
        elif tag == "h2":
            self._h2 = ""
        elif tag == "h3" and self._pod is not None:
            self._h3 = True
        elif tag == "button" and "tab" in cls:
            self.tabs.append({"class": cls, **a})
        elif tag == "table":
            self._t = {"head": [], "rows": [], "panel": self._panel()}
            self.tables.append(self._t)
        elif tag == "thead":
            self._in_head = True
        elif tag == "tr":
            self._row = []
        elif tag in ("td", "th"):
            self._cell = {"text": "", "name": ""}
        elif tag == "span" and "drv-name" in cls and self._cell is not None:
            self._namecap = True

    def handle_endtag(self, tag):
        if tag == "div" and self.divs:
            depth = len(self.divs)
            if self._cap and self._cap[2] == depth:
                self._cap = None
            if self._pod is not None and self._pod["depth"] == depth:
                self._pod = None
            self.divs.pop()
        elif tag == "h2" and self._h2 is not None:
            self.h2.append(self._h2.strip())
            self._h2 = None
        elif tag == "h3":
            self._h3 = False
        elif tag == "thead":
            self._in_head = False
        elif tag in ("td", "th"):
            if self._row is not None and self._cell is not None:
                self._row.append(self._cell)
            self._cell = None
        elif tag == "tr":
            if self._row is not None and self._t is not None:
                if self._in_head:
                    self._t["head"] = [c["text"].strip() for c in self._row]
                else:
                    self._t["rows"].append(self._row)
                    if self._t["panel"] in self.panels:
                        self.panels[self._t["panel"]]["rows"] += 1
            self._row = None
        elif tag == "table":
            self._t = None
        elif tag == "span":
            self._namecap = False

    def handle_data(self, d):
        if self._h2 is not None:
            self._h2 += d
        if self._cap:
            self._cap[0][self._cap[1]] += d
        if self._cell is not None:
            self._cell["text"] += d
            if self._namecap:
                self._cell["name"] += d
        if self._pod is not None:
            self._pod["text"] += d
            if self._h3:
                self._pod["name"] += d


def parse_array(js, name):
    """Return list of entry dicts (or None if the array is missing), plus unparsable count."""
    m = re.search(r"const\s+%s\s*=\s*\[" % name, js)
    if not m:
        return None, 0
    end = js.find("];", m.end())
    if end < 0:
        return None, 0
    entries, bad = [], 0
    for obj in re.findall(r"\{[^{}]*\}", js[m.end():end]):
        p = re.search(r"\bp\s*:\s*(\d+)", obj)
        nm = re.search(r"\bname\s*:\s*(['\"])((?:\\.|(?!\1).)*)\1", obj)
        tm = re.search(r"\bteam\s*:\s*(['\"])((?:\\.|(?!\1).)*)\1", obj)
        pt = re.search(r"\bpts\s*:\s*(-?\d+(?:\.\d+)?)", obj)
        if not (p and nm and tm and pt):
            bad += 1
            continue
        entries.append(
            {
                "p": int(p.group(1)),
                "name": nm.group(2).replace("\\'", "'"),
                "team": tm.group(2),
                "pts": float(pt.group(1)),
            }
        )
    return entries, bad


def check_standings(name, entries, bad, css_vars):
    label = name.capitalize()
    if entries is None:
        add("FAIL", f"{label} standings: `const {name} = [...]` not found in the script")
        return False
    if bad:
        add("FAIL", f"{label} standings: {bad} entr{'y' if bad == 1 else 'ies'} could not be read "
                    "(each needs p, name, team, pts)")
    if not entries:
        add("FAIL", f"{label} standings: the list is empty (the page script would crash)")
        return False
    ok = True
    pos = [e["p"] for e in entries]
    if pos != list(range(1, len(entries) + 1)):
        add("FAIL", f"{label} standings: positions are not 1..{len(entries)} in order (got {pos[:8]}...)")
        ok = False
    for i in range(1, len(entries)):
        if entries[i]["pts"] > entries[i - 1]["pts"]:
            add("FAIL", f"{label} standings: P{entries[i]['p']} {entries[i]['name']} "
                        f"({fmt(entries[i]['pts'])}) has more points than P{entries[i-1]['p']} "
                        f"{entries[i-1]['name']} ({fmt(entries[i-1]['pts'])})")
            ok = False
            break
    names = [norm(e["name"]) for e in entries]
    dupes = sorted({n for n in names if names.count(n) > 1})
    if dupes:
        add("FAIL", f"{label} standings: duplicate entries: {', '.join(dupes)}")
        ok = False
    unknown = sorted({e["team"] for e in entries} - css_vars)
    if unknown:
        add("FAIL", f"{label} standings: team color variable(s) not defined in CSS :root: {', '.join(unknown)}")
        ok = False
    if ok:
        add("PASS", f"{label} standings: {len(entries)} entries, ordered, all team colors defined")
    return ok


def main(path):
    try:
        raw = open(path, encoding="utf-8").read()
    except OSError as e:
        print(f"Cannot read {path}: {e}")
        return 2

    html = strip_comments(raw)

    # 1. leftover tokens
    toks = [(raw_i, m.group(0)) for raw_i, m in enumerate(re.finditer(r"\{\{[^}\n]{0,80}\}?\}?", html))]
    if toks:
        lines = html.split("\n")
        where = []
        for i, line in enumerate(lines, 1):
            if "{{" in line:
                where.append(f"line {i}: {line.strip()[:70]}")
            if len(where) >= 5:
                break
        add("FAIL", f"{len(toks)} leftover {{{{token}}}} placeholder(s) still in the page:\n        " + "\n        ".join(where))
    else:
        add("PASS", "no leftover {{tokens}} outside comments")

    # 2. CSS variables
    defined = set(re.findall(r"(--[a-z0-9-]+)\s*:", html))
    used = set(re.findall(r"var\(\s*(--[a-z0-9-]+)", html))
    missing = sorted(used - defined)
    if missing:
        add("FAIL", f"CSS variable(s) used but not defined: {', '.join(missing)}")
    else:
        add("PASS", f"all {len(used)} CSS variables used are defined")
    css_vars = {v[2:] for v in defined}

    page = Page()
    page.feed(html)

    # 3. sections present
    low = [h.lower() for h in page.h2]
    gone = [label for key, label in EXPECTED_SECTIONS if not any(key in h for h in low)]
    if gone:
        add("WARN", "section(s) not found: " + "; ".join(gone) + " (fine only if the request was narrowed)")
    else:
        add("PASS", "all expected sections are present")
    for key, label, head_key in OPTIONAL_SECTIONS:
        if any(key in h for h in low):
            tbl = next((t for t in page.tables if any(head_key in h for h in t["head"])), None)
            if tbl is None:
                add("FAIL", f"'{label}' section is present but its table was not found")
            elif not tbl["rows"]:
                add("FAIL", f"'{label}' section has an empty table (delete the section if there is no data)")
            else:
                add("PASS", f"'{label}' section: {len(tbl['rows'])} rows")
    body_text = re.sub(r"<[^>]+>", " ", html)
    if "FASTEST LAP" not in body_text.upper():
        add("WARN", "no Fastest lap card found")
    if "DRIVER OF THE DAY" not in body_text.upper():
        add("WARN", "no Driver of the Day card found (fine if the vote was not published; say so inline)")

    # 4. tabs and panels
    ids = set(page.panels)
    tab_targets = []
    for t in page.tabs:
        tgt = t.get("aria-controls") or t.get("data-tab")
        tab_targets.append(tgt)
        if tgt not in ids:
            add("FAIL", f"tab '{tgt}' has no matching session panel")
    for pid in sorted(ids - set(tab_targets)):
        add("FAIL", f"session panel '{pid}' has no tab")
    n_active_tabs = sum(1 for t in page.tabs if "active" in t["class"])
    n_active_panels = sum(1 for p in page.panels.values() if p["active"])
    if page.tabs and (n_active_tabs != 1 or n_active_panels != 1):
        add("FAIL", f"expected exactly 1 active tab and 1 active panel, found {n_active_tabs} and {n_active_panels}")
    empty = sorted(pid for pid, p in page.panels.items() if p["rows"] == 0)
    if empty:
        add("FAIL", f"session panel(s) with no rows (empty or placeholder session): {', '.join(empty)}")
    if page.tabs and not empty and set(tab_targets) == ids and n_active_tabs == 1 and n_active_panels == 1:
        add("PASS", f"{len(page.tabs)} session tabs match {len(ids)} panels, all filled"
                    + (" (sprint weekend)" if "sprint" in ids else ""))
    if not page.tabs:
        add("WARN", "no session tabs found")

    # 5. race table
    race = None
    for t in page.tables:
        if t["head"] and t["head"][0].startswith("Fin") and "Grid" in t["head"]:
            race = t
            break
    race_rows = []
    if race is None:
        add("FAIL", "race table (Grid -> Result) not found")
    else:
        hd = [h.strip() for h in race["head"]]
        def col(prefix, default):
            return next((i for i, h in enumerate(hd) if h.lower().startswith(prefix)), default)
        i_grid, i_time, i_pts = col("grid", 3), col("time", 5), col("pts", 6)
        i_strat = col("strategy", None)
        short = [i + 1 for i, r in enumerate(race["rows"]) if len(r) < len(hd)]
        if short:
            add("FAIL", f"race table: row(s) {short[:5]} have fewer cells than the {len(hd)} header columns")
        else:
            for r in race["rows"]:
                race_rows.append(
                    {
                        "fin": r[0]["text"].strip(),
                        "name": (r[1]["name"] or r[1]["text"]).strip(),
                        "grid": r[i_grid]["text"].strip(),
                        "time": r[i_time]["text"].strip(),
                        "pts": r[i_pts]["text"].strip(),
                        "strat": r[i_strat]["text"].strip() if i_strat is not None else None,
                    }
                )
            if i_strat is not None:
                nostrat = [r["name"] for r in race_rows if not r["strat"] and not r["time"].upper().startswith("DNS")]
                if nostrat:
                    add("WARN", "race table: no tyre strategy shown for " + ", ".join(nostrat[:6]))
            ok = True
            classified = []
            seen_unclassified = False
            for rr in race_rows:
                v = num(rr["fin"])
                if v is None or not re.fullmatch(r"\d+", rr["fin"]):
                    seen_unclassified = True
                else:
                    if seen_unclassified:
                        add("FAIL", f"race table: classified P{rr['fin']} {rr['name']} appears after a non-classified row")
                        ok = False
                    classified.append(int(rr["fin"]))
            if classified != list(range(1, len(classified) + 1)):
                add("FAIL", f"race table: finishing positions are not 1..{len(classified)} in order (got {classified[:10]}...)")
                ok = False
            heading = next((h for h in page.h2 if "grid" in h.lower()), "")
            m = re.search(r"all\s+(\d+)\s+drivers", heading, re.I)
            if m and int(m.group(1)) != len(race_rows):
                add("FAIL", f"race table has {len(race_rows)} rows but the heading says {m.group(1)} drivers")
                ok = False
            names = [norm(r["name"]) for r in race_rows]
            dupes = sorted({n for n in names if names.count(n) > 1})
            if dupes:
                add("FAIL", f"race table: duplicate driver(s): {', '.join(dupes)}")
                ok = False
            if ok:
                add("PASS", f"race table: {len(race_rows)} rows, {len(classified)} classified in order, count matches heading")

            # grid column duplicates (numeric only)
            grids = [int(g) for g in (num(r["grid"]) for r in race_rows) if g is not None]
            gd = sorted({g for g in grids if grids.count(g) > 1})
            if gd:
                add("WARN", f"race table: grid slot(s) used by more than one driver: {gd}")

            # points scale
            bad = []
            for rr in race_rows:
                if re.fullmatch(r"\d+", rr["fin"]):
                    pos = int(rr["fin"])
                    exp = SCALE[pos - 1] if pos <= 10 else 0
                    got = num(rr["pts"]) if num(rr["pts"]) is not None else 0
                    if got != exp:
                        bad.append((pos, got, exp))
                else:
                    got = num(rr["pts"]) if num(rr["pts"]) is not None else 0
                    if got != 0:
                        bad.append((rr["fin"], got, 0))
            if bad:
                half = all(
                    (num(rr["pts"]) or 0) == (HALF_SCALE[int(rr["fin"]) - 1] if int(rr["fin"]) <= 10 else 0)
                    for rr in race_rows if re.fullmatch(r"\d+", rr["fin"])
                )
                if half:
                    add("WARN", "race points follow the HALF-points scale (12.5-9-7.5-...): correct only for a shortened race")
                else:
                    shown = "; ".join(f"P{p}: shows {fmt(g)}, scale says {fmt(e)}" for p, g, e in bad[:5])
                    add("WARN", f"race points differ from the standard scale 25-18-15-12-10-8-6-4-2-1 ({shown}). "
                                "Check for a shortened race, a penalty re-order, or a typo")
            else:
                add("PASS", "race points match the standard scale")

            # podium vs table
            pod = {}
            for c in page.podium:
                for k in ("p1", "p2", "p3"):
                    if k in c["cls"]:
                        pod[int(k[1])] = c
            if len(page.podium) != 3 or sorted(pod) != [1, 2, 3]:
                add("FAIL", f"podium: expected exactly 3 cards (p1, p2, p3), found {len(page.podium)}")
            else:
                pod_ok = True
                for pos in (1, 2, 3):
                    row = next((r for r in race_rows if r["fin"] == str(pos)), None)
                    name = pod[pos]["name"].strip()
                    if row is None or not same_driver(name, row["name"]):
                        add("FAIL", f"podium P{pos} is '{name}' but the race table has "
                                    f"'{row['name'] if row else 'nothing'}' in P{pos}")
                        pod_ok = False
                        continue
                    sm = re.search(r"Started\s+P(\d+)", pod[pos]["text"])
                    gnum = num(row["grid"])
                    if sm and gnum is not None and int(sm.group(1)) != int(gnum):
                        add("WARN", f"podium P{pos} says started P{sm.group(1)} but the table grid is {int(gnum)}")
                if pod_ok:
                    add("PASS", "podium names match race table P1-P3")

            # hero stats
            if race_rows:
                win = next((r for r in race_rows if r["fin"] == "1"), None)
                if page.hero and win and not same_driver(page.hero[0]["num"], win["name"]):
                    add("WARN", f"hero 'race winner' is '{page.hero[0]['num'].strip()}' but the table P1 is '{win['name']}'")
                dh = next((h for h in page.hero if "dnf" in h["lbl"].lower()), None)
                if dh:
                    m = re.search(r"(\d+)\s*/\s*(\d+)", dh["num"])
                    if m:
                        dns = sum(1 for r in race_rows if r["time"].upper().startswith("DNS"))
                        dnf = sum(1 for r in race_rows if r["time"].upper().startswith("DNF") or r["fin"].upper() == "NC")
                        starters = len(race_rows) - dns
                        if int(m.group(2)) != starters or int(m.group(1)) != dnf:
                            add("WARN", f"hero says {m.group(1)} DNFs of {m.group(2)} starters; the table implies "
                                        f"{dnf} of {starters}")

    # 6. standings data
    js = "\n".join(re.findall(r"<script[^>]*>(.*?)</script>", html, flags=re.S))
    drivers, dbad = parse_array(js, "drivers")
    cons, cbad = parse_array(js, "constructors")
    d_ok = check_standings("drivers", drivers, dbad, css_vars)
    c_ok = check_standings("constructors", cons, cbad, css_vars)

    if d_ok and race_rows:
        if len(race_rows) > len(drivers):
            add("FAIL", f"race table has {len(race_rows)} drivers but the drivers' standings list only {len(drivers)}")
        unmatched = [r["name"] for r in race_rows if not any(same_driver(r["name"], d["name"]) for d in drivers)]
        if unmatched:
            add("WARN", "race table driver(s) not found in the standings by name: " + ", ".join(unmatched[:6]))
        elif len(race_rows) <= len(drivers):
            add("PASS", "every driver in the race table is in the drivers' standings")

    if d_ok and c_ok:
        d_by_team, issues = {}, []
        for d in drivers:
            d_by_team[d["team"]] = d_by_team.get(d["team"], 0) + d["pts"]
        c_teams = {c["team"] for c in cons}
        for t in sorted(set(d_by_team) - c_teams):
            issues.append(f"team '{t}' has drivers but is missing from the constructors' standings")
        for c in cons:
            if c["team"] not in d_by_team:
                issues.append(f"constructor {c['name']} has no drivers in the drivers' standings")
            elif abs(d_by_team[c["team"]] - c["pts"]) > 1e-9:
                issues.append(f"{c['name']}: constructor total {fmt(c['pts'])} but its drivers sum to "
                              f"{fmt(d_by_team[c['team']])}")
        if issues:
            add("WARN", "constructor vs driver points (a mid-season driver swap can explain a mismatch):\n        "
                        + "\n        ".join(issues[:8]))
        else:
            add("PASS", "every constructor total equals the sum of its drivers' points")

    # summary
    icons = {"PASS": "PASS", "WARN": "WARN", "FAIL": "FAIL"}
    for level, msg in results:
        print(f"{icons[level]}  {msg}")
    n = {k: sum(1 for l, _ in results if l == k) for k in icons}
    print(f"\nResult: {n['PASS']} passed, {n['WARN']} warning(s), {n['FAIL']} failure(s)")
    return 1 if n["FAIL"] else 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
