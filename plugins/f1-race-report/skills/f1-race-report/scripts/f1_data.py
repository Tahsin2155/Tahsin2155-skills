#!/usr/bin/env python3
"""
f1_data.py - catch-up briefing for one F1 race weekend, from Jolpica + OpenF1.

Two ways to use it
    python f1_data.py --print      readable briefing in the terminal (for a human)
    python f1_data.py              saves f1_<year>_r<round>.json, the full record (for an AI)

Examples
    python f1_data.py                               latest completed race
    python f1_data.py --year 2026 --round 5
    python f1_data.py --print --tz Asia/Kolkata     also show session times in your time zone
    python f1_data.py --list                        list the season's rounds and exit
    python f1_data.py --cache                       reuse API answers fetched in the last 6 hours
    python f1_data.py --no-openf1                   Jolpica only (no practice, tyres, race control)
    python f1_data.py --print --out weekend.json    show it AND save it
    python f1_data.py --copy                        copy the raw JSON to the clipboard (nothing saved to disk)
    python f1_data.py --copy --compact              ...as minified JSON (about 40% smaller: best for pasting into an AI)
    python f1_data.py --compact                     save the JSON file minified
    python f1_data.py --print --copy                show the briefing AND copy it to the clipboard
    python f1_data.py --full-log                    keep every race-control message in the JSON
    python f1_data.py --quiet --debug               no progress lines / full traceback on errors

What is in the JSON (top-level keys)
    weekend             race name, circuit, date, laps, session times
    practice            list of practice sessions, each with a full classification
    sprint_qualifying   sprint weekends only (null otherwise)
    sprint              sprint weekends only (null otherwise)
    qualifying          Q1/Q2/Q3 times, gaps, who was eliminated where
    race                classification with gaps, grid vs finish, pit stops and tyre strategy,
                        fastest lap, retirements, grid penalties, flags/safety cars/penalties,
                        full race-control log
    standings           drivers' + constructors' championship after the race, with changes and
                        a "can still win the title" check
    season              one line per round so far (pole / winner), plus the next race
    derived             facts worked out from the data (podium, biggest movers, teammate battles,
                        championship lead changes...) and a few plain-English highlights
    completeness        per-section status (ok / empty / failed / skipped / fallback / partial /
                        not_applicable) so nothing is silently missing
    warnings, todo_ai   problems met, and things the APIs cannot tell us (left for the AI step)

Needs: Python 3.9+ and  pip install requests     (Windows + --tz also needs: pip install tzdata)
Run the self-tests (no internet needed) with:  python -m unittest test_f1_data -v
OpenF1 login (optional, only if OpenF1 answers 401): set OPENF1_USERNAME and OPENF1_PASSWORD.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import json
import os
import platform
import re
import shutil
import statistics
import subprocess
import sys
import time
from collections import Counter
from datetime import date, datetime, timezone

try:
    from zoneinfo import ZoneInfo
except ImportError:  # Python < 3.9
    ZoneInfo = None

try:
    import requests
except ImportError:
    sys.exit("This script needs the 'requests' package. Install it with:  pip install requests")

SCHEMA_VERSION = "2.1"
JOLPICA = "https://api.jolpi.ca/ergast/f1"
OPENF1 = "https://api.openf1.org/v1"
HEADERS = {"User-Agent": "f1-race-report/2.0"}

# Min seconds between calls. Jolpica allows ~4 req/s and 500/hr.
# OpenF1 free tier allows ~3 req/s and 30/min, so keep ~2s apart (0.4s once logged in).
MIN_GAP = {JOLPICA: 0.3, OPENF1: 2.1}
TIMEOUT = (10, 45)  # connect, read (seconds)
MAX_ATTEMPTS = 5

CACHE = {"enabled": False, "dir": ".f1_cache", "ttl_hours": 6.0, "refresh": False}

SESSION = requests.Session()
_last_call = {}
_token = {"value": None}
WARNINGS = []
COMPLETENESS = {}
DISPLAY_TZ = {"zone": None, "name": None}
OPTIONS = {"full_log": False}  # keep every race-control message (default: drop sector-flag/blue-flag noise)
PROGRESS = {"on": False}  # progress lines on stderr (switched on by the command line)
_MISS = object()


class NoResults(RuntimeError):
    """The race has no published results (yet)."""


# ================================================================ small helpers

def _int(v, default=None):
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def _float(v, default=None):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _car_number(v):
    """Car numbers as ints (Jolpica sends strings, OpenF1 ints); anything odd is kept as it came."""
    n = _int(v)
    return v if n is None else n


def _is_empty(v):
    return v is None or (hasattr(v, "__len__") and len(v) == 0)


_CLOCK_RE = re.compile(r"\d+(:\d+){0,2}(\.\d+)?")


def parse_clock(v):
    """'1:23.456', '23.456', '1:32:07.986', '+5.123', '+1:05.1' or a number -> seconds, else None."""
    if v is None or isinstance(v, bool):
        return None
    if _num(v):
        return float(v)
    s = str(v).strip().lstrip("+")
    if not _CLOCK_RE.fullmatch(s):
        return None
    total = 0.0
    for part in s.split(":"):
        total = total * 60 + float(part)
    return round(total, 3)  # timing is to the millisecond; avoids 84.07300000000001


def fmt_clock(sec):
    """Seconds -> '1:20.123' / '1:32:07.986' / '22.345'. None if not a number."""
    if not _num(sec):
        return None
    ms = int(round(sec * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    if h:
        return f"{h}:{m:02d}:{s:02d}.{ms:03d}"
    if m:
        return f"{m}:{s:02d}.{ms:03d}"
    return f"{s}.{ms:03d}"


def fmt_gap(sec):
    """Seconds -> '+5.123'. None for zero/unknown (the leader has no gap)."""
    if not _num(sec) or sec <= 0:
        return None
    return "+" + fmt_clock(sec)


def parse_iso(s):
    """ISO timestamp (with Z or offset, any number of fraction digits) -> aware datetime, else None."""
    if not s:
        return None
    s = re.sub(r"\.(\d+)", lambda m: "." + (m.group(1) + "000000")[:6], str(s).replace("Z", "+00:00"))
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def iso_utc(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if dt else None


def local_str(dt):
    zone = DISPLAY_TZ["zone"]
    return dt.astimezone(zone).strftime("%a %d %b %H:%M %Z") if (dt and zone) else None


def set_display_tz(name):
    DISPLAY_TZ.update(zone=None, name=None)
    if not name:
        return
    if ZoneInfo is None:
        WARNINGS.append("--tz needs Python 3.9+; showing UTC only.")
        return
    try:
        DISPLAY_TZ.update(zone=ZoneInfo(name), name=name)
    except Exception:
        WARNINGS.append(f"Time zone '{name}' not found (on Windows try: pip install tzdata). Showing UTC only.")


def tidy_name(name):
    """OpenF1 gives 'Max VERSTAPPEN'; make it 'Max Verstappen' like Jolpica."""
    if not name:
        return name
    return " ".join(p.title() if (p.isupper() and len(p) > 1) else p for p in name.split())


TYRE_LETTER = {"SOFT": "S", "MEDIUM": "M", "HARD": "H", "INTERMEDIATE": "I", "WET": "W"}


def say(msg):
    if PROGRESS["on"]:
        print(f"  {msg}", file=sys.stderr, flush=True)


def run(name, source, fn, default=None):
    """Run one fetch step. A failure becomes a warning + completeness entry, never a crash."""
    try:
        val = fn()
    except Exception as e:  # SystemExit/KeyboardInterrupt still pass through
        COMPLETENESS[name] = {"status": "failed", "source": source, "error": f"{type(e).__name__}: {e}"}
        WARNINGS.append(f"{name} failed: {e}")
        return default
    COMPLETENESS[name] = {"status": "empty" if _is_empty(val) else "ok", "source": source}
    return default if val is None else val


def note(name, text, status=None):
    entry = COMPLETENESS.setdefault(name, {})
    entry["note"] = text
    if status:
        entry["status"] = status


# ================================================================ http (+ optional disk cache)

def openf1_token():
    """Bearer token if OPENF1_USERNAME / OPENF1_PASSWORD are set, else None."""
    user, pw = os.environ.get("OPENF1_USERNAME"), os.environ.get("OPENF1_PASSWORD")
    if not (user and pw):
        return None
    if _token["value"] is None:
        r = SESSION.post(f"{OPENF1.rsplit('/v1', 1)[0]}/token",
                         data={"username": user, "password": pw}, timeout=TIMEOUT)
        r.raise_for_status()
        _token["value"] = r.json()["access_token"]
        MIN_GAP[OPENF1] = 0.4  # OpenF1 says logged-in users have no rate limits
    return _token["value"]


def _throttle(base):
    wait = MIN_GAP[base] - (time.time() - _last_call.get(base, 0))
    if wait > 0:
        time.sleep(wait)
    _last_call[base] = time.time()


def _retry_after(r):
    try:
        return min(float(r.headers.get("Retry-After")), 60.0)
    except (TypeError, ValueError, AttributeError):
        return None


def _cache_path(url, params):
    key = url + "?" + json.dumps(params or {}, sort_keys=True)
    return os.path.join(CACHE["dir"], hashlib.sha1(key.encode()).hexdigest() + ".json")


def _cache_read(path):
    if not CACHE["enabled"] or CACHE["refresh"]:
        return _MISS
    try:
        if time.time() - os.path.getmtime(path) > CACHE["ttl_hours"] * 3600:
            return _MISS
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return _MISS


def _cache_write(path, data):
    if not CACHE["enabled"]:
        return
    try:
        os.makedirs(CACHE["dir"], exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.replace(tmp, path)
    except OSError:
        pass  # a cache that cannot be written is not worth failing for


def get(base, path, params=None):
    """GET with throttling, retries (timeouts, 429, 5xx), OpenF1 404-as-empty and optional cache."""
    url = f"{base}/{path}"
    cpath = _cache_path(url, params)
    cached = _cache_read(cpath)
    if cached is not _MISS:
        return cached
    last_err, auth_retried = None, False
    for attempt in range(MAX_ATTEMPTS):
        _throttle(base)
        headers = dict(HEADERS)
        if base == OPENF1:
            token = openf1_token()
            if token:
                headers["Authorization"] = f"Bearer {token}"
        short = min(2 ** attempt, 10)  # 1, 2, 4, 8 s: enough for a hiccup, not a stall
        try:
            r = SESSION.get(url, params=params, headers=headers, timeout=TIMEOUT)
        except (requests.Timeout, requests.ConnectionError) as e:
            last_err, wait = e, short
        else:
            code = r.status_code
            if code == 401 and base == OPENF1:
                if _token["value"] and not auth_retried:  # token may have expired: log in again once
                    _token["value"], auth_retried = None, True
                    continue
                raise RuntimeError(
                    f"OpenF1 answered 401 Unauthorized, body: {r.text[:200].strip()!r}. It may be limiting "
                    "anonymous access right now (for example during a live session). Retry later, or set "
                    "OPENF1_USERNAME and OPENF1_PASSWORD to log in.")
            if code == 429:  # rate limited: be patient, honour Retry-After
                last_err, wait = RuntimeError("HTTP 429 (rate limited)"), _retry_after(r) or min(5 * (attempt + 1), 30)
            elif code >= 500:
                last_err, wait = RuntimeError(f"HTTP {code}"), short
            elif code == 404 and base == OPENF1:
                return []  # OpenF1 answers 404 when a filter matches nothing
            else:
                r.raise_for_status()
                try:
                    data = r.json()
                except ValueError as e:
                    last_err, wait = e, short
                else:
                    if not _is_empty(data):
                        _cache_write(cpath, data)
                    return data
        if attempt < MAX_ATTEMPTS - 1:
            time.sleep(wait)
    raise RuntimeError(f"Giving up on {url} after {MAX_ATTEMPTS} attempts ({last_err})")


def jol(path, params=None):
    p = {"limit": 100}
    p.update(params or {})
    return get(JOLPICA, path + ".json", p)["MRData"]


def merge_races(races):
    """Jolpica can split one race over several pages: stitch the pieces back together."""
    merged, order = {}, []
    for r in races:
        k = (r.get("season"), r.get("round"))
        if k not in merged:
            merged[k] = r
            order.append(k)
        else:
            for name, val in r.items():
                if isinstance(val, list):
                    merged[k].setdefault(name, []).extend(val)
    return [merged[k] for k in order]


def jol_paged(path, max_pages=20):
    """All races for a Jolpica path, following pagination."""
    races, offset = [], 0
    for _ in range(max_pages):
        mr = jol(path, {"offset": offset})
        part = mr["RaceTable"]["Races"]
        races.extend(part)
        offset += _int(mr.get("limit"), 100) or 100  # never step by 0
        if not part or offset >= _int(mr.get("total"), 0):
            break
    else:
        WARNINGS.append(f"{path}: stopped after {max_pages} pages, data may be incomplete")
    return merge_races(races)


# ================================================================ Jolpica: results

def race_row(x):
    """One row of a race or sprint result."""
    d, c = x.get("Driver", {}), x.get("Constructor", {})
    grid, pos = _int(x.get("grid"), 0), _int(x.get("position"))
    t = (x.get("Time") or {}).get("time")
    status = x.get("status") or ""
    fl = x.get("FastestLap")
    fl_time = ((fl or {}).get("Time") or {}).get("time")
    return {
        "position": pos,
        "number": _car_number(x.get("number")),
        "code": d.get("code"),
        "driver": f'{d.get("givenName", "")} {d.get("familyName", "")}'.strip(),
        "driver_id": d.get("driverId"),
        "team": c.get("name"),
        "team_id": c.get("constructorId"),
        "grid": grid,
        "pit_lane_start": grid == 0,  # Jolpica uses grid 0 for a pit-lane start
        "positions_gained": None if (grid == 0 or pos is None) else grid - pos,  # + = gained places
        "laps": _int(x.get("laps"), 0),
        "status": status,
        "points": _float(x.get("points"), 0.0),
        "race_time": t if t and not t.startswith("+") else None,  # winner only
        "race_time_s": parse_clock(t) if t and not t.startswith("+") else None,
        "gap": t if t and t.startswith("+") else (status if status.startswith("+") else None),
        "gap_s": None,
        "fastest_lap": ({"rank": str(fl.get("rank")), "lap": _int(fl.get("lap")), "time": fl_time,
                         "time_s": parse_clock(fl_time),
                         "avg_speed_kph": _float((fl.get("AverageSpeed") or {}).get("speed"))}
                        if fl and fl_time else None),
    }


def is_finished(status):
    """True for cars classified at the flag: 'Finished', 'Lapped' or '+N Lap(s)'."""
    return status in ("Finished", "Lapped") or status.startswith("+")


def retirement_type(r):
    s = r["status"].lower()
    if "disqualif" in s or s == "excluded":
        return "DSQ"
    if s in ("did not start", "withdrew", "did not qualify", "did not prequalify"):
        return "DNS"
    return "DNF"  # includes a first-lap crash (0 laps completed)


def finish_details(rows):
    """Fix gaps for lapped cars, blank them for retirements. Returns the race distance in laps."""
    if not rows:
        return 0
    total = max(r["laps"] for r in rows)
    for r in rows:
        r["finished"] = is_finished(r["status"])
        r["retirement_type"] = None
        if not r["finished"]:
            r["gap"] = None
            r["positions_gained"] = None  # a DNF's classified place says little about racing
            r["retirement_type"] = retirement_type(r)
        elif r["laps"] < total:
            n = total - r["laps"]  # Jolpica's Time for lapped cars is not a gap to the leader
            r["gap"] = f"+{n} Lap" + ("s" if n > 1 else "")
        else:
            r["gap_s"] = parse_clock(r["gap"]) if r["gap"] else None
    return total


def build_race_rows(race, key="Results"):
    rows = [race_row(x) for x in race.get(key, [])]
    rows.sort(key=lambda r: (r["position"] is None, r["position"] or 0))
    return rows, finish_details(rows)


def quali_row(x):
    d, c = x.get("Driver", {}), x.get("Constructor", {})
    return {
        "position": _int(x.get("position")),
        "number": _car_number(x.get("number")),
        "code": d.get("code"),
        "driver": f'{d.get("givenName", "")} {d.get("familyName", "")}'.strip(),
        "driver_id": d.get("driverId"),
        "team": c.get("name"),
        "q1": x.get("Q1") or None,
        "q2": x.get("Q2") or None,
        "q3": x.get("Q3") or None,
    }


def quali_details(rows):
    """Add best time, the session each car was last seen in, who was knocked out where,
    and the gap to the fastest car of that same session (so a Q1 exit is not compared to a Q3 lap)."""
    secs = {q: [parse_clock(r[q]) for r in rows if parse_clock(r[q]) is not None] for q in ("q1", "q2", "q3")}
    fastest = {q: (min(v) if v else None) for q, v in secs.items()}
    for r in rows:
        last = next((q for q in ("q3", "q2", "q1") if parse_clock(r[q]) is not None), None)
        t = parse_clock(r[last]) if last else None
        r["final_session"] = last.upper() if last else None
        r["best_time"] = r[last] if last else None
        r["best_time_s"] = t
        r["gap_in_final_session_s"] = round(t - fastest[last], 3) if t is not None else None
        out = None
        if last == "q1" and fastest["q2"] is not None:
            out = "Q1"
        elif last == "q2" and fastest["q3"] is not None:
            out = "Q2"
        r["eliminated_in"] = out
    return rows


def attach_quali(race_rows, quali_rows):
    by_id = {q["driver_id"]: q["position"] for q in quali_rows if q.get("driver_id")}
    by_code = {q["code"]: q["position"] for q in quali_rows if q.get("code")}
    for r in race_rows:
        qp = by_id.get(r["driver_id"]) or by_code.get(r["code"])
        r["quali_position"] = qp
        # A car only drops on the grid through its own penalty; the cars behind just move up one.
        # So grid_drop > 0 means "penalised, lost this many places". None for pit-lane starts.
        r["grid_drop"] = max(0, r["grid"] - qp) if qp and r["grid"] else None


def retirements_from(rows):
    return [{
        "code": r["code"], "driver": r["driver"], "team": r["team"], "status": r["status"],
        "type": r["retirement_type"], "laps_completed": r["laps"],
        "retired_on_lap": r["laps"] + 1 if r["retirement_type"] == "DNF" else None,
        "grid": r["grid"], "classified_position": r["position"],
    } for r in rows if not r["finished"]]


def grid_penalties_from(rows):
    out = []
    for r in rows:
        if r["pit_lane_start"] and r["laps"] > 0:
            out.append({"code": r["code"], "driver": r["driver"], "type": "pit_lane_start",
                        "quali_position": r.get("quali_position")})
        elif r.get("grid_drop"):
            out.append({"code": r["code"], "driver": r["driver"], "type": "grid_drop",
                        "places_lost": r["grid_drop"], "quali_position": r["quali_position"], "grid": r["grid"]})
    return out


def fastest_lap_of(rows):
    r = next((r for r in rows if r["fastest_lap"] and r["fastest_lap"]["rank"] == "1"), None)
    return r and {"code": r["code"], "driver": r["driver"], "team": r["team"], **r["fastest_lap"]}


# ================================================================ Jolpica: pit stops + strategy

def fetch_pitstops(year, rnd):
    """{driverId: [stop, ...]} from Jolpica. {} when the race has no pit-stop data."""
    races = jol_paged(f"{year}/{rnd}/pitstops")
    out = {}
    for s in (races[0].get("PitStops", []) if races else []):
        out.setdefault(s["driverId"], []).append({
            "stop": _int(s.get("stop")), "lap": _int(s.get("lap")), "time_of_day": s.get("time"),
            "duration": s.get("duration"), "duration_s": parse_clock(s.get("duration")),
        })
    for stops in out.values():
        stops.sort(key=lambda s: s["stop"] or 0)
    return out


def reconcile_stints(stints, stops, laps_done):
    """OpenF1's stint lap numbers are not always right (a first stint 'ending' after the driver already
    pitted, tyre ages equal to the stint end). When the stint count fits the pit stops, rebuild the lap
    ranges from the pit laps. Tyre age of a stint with an unknown compound is not trustworthy: dropped."""
    out = [dict(s, lap_range_source="openf1") for s in stints]
    for st in out:
        if st["compound"] == "UNKNOWN":
            st["tyre_age_at_start"] = None
    if stops is None or not out or len(out) != len(stops) + 1 or not laps_done:
        return out
    bounds = [0] + [x["lap"] for x in stops] + [laps_done]
    if any(a is None for a in bounds) or any(b < a for a, b in zip(bounds, bounds[1:])):
        return out
    for i, st in enumerate(out):
        st["lap_start"], st["lap_end"], st["lap_range_source"] = bounds[i] + 1, bounds[i + 1], "pit_stops"
    return out


def attach_strategy(rows, pits_by_driver, stints_by_num, code_to_num):
    """Add pit stop count, stop list and tyre sequence to each row (None where unknown)."""
    for r in rows:
        num = code_to_num.get(r.get("code")) or _int(r.get("number"))
        raw_stints = stints_by_num.get(num) or []
        stops = (pits_by_driver.get(r.get("driver_id"), []) if pits_by_driver else None)
        stints = reconcile_stints(raw_stints, stops, r.get("laps") or 0)
        if stops is not None:
            count, source = len(stops), "jolpica"
        elif stints:
            count, source = max(len(stints) - 1, 0), "openf1_stints"
        else:
            count, source = None, None
        tyres = [s["compound"] for s in stints]
        r["pit_stop_count"] = count
        r["pit_stop_source"] = source
        r["pit_stops"] = stops
        r["stints"] = stints or None
        r["tyres"] = tyres or None
        r["strategy"] = "-".join(TYRE_LETTER.get(t, "?") for t in tyres) or None


def pit_summary(rows):
    counts = [r["pit_stop_count"] for r in rows if r.get("pit_stop_count") is not None]
    stops = [{"code": r["code"], "driver": r["driver"], "team": r["team"], "lap": s["lap"],
              "duration_s": s["duration_s"]}
             for r in rows for s in (r.get("pit_stops") or []) if s.get("duration_s") is not None]
    stops.sort(key=lambda s: s["duration_s"])
    return {
        "total_stops": sum(counts) if counts else None,
        "fastest_stops": stops[:3],
        "most_stops": max(counts) if counts else None,
    }


# ================================================================ Jolpica: standings

def standings(year, rnd, kind):
    """{id: row} for driver or constructor standings after a round. {} if round < 1."""
    if rnd < 1:
        return {}
    lists = jol(f"{year}/{rnd}/{kind}standings")["StandingsTable"]["StandingsLists"]
    if not lists:
        return {}
    out = {}
    if kind == "driver":
        for s in lists[0]["DriverStandings"]:
            d = s["Driver"]
            out[d["driverId"]] = {
                "position": _int(s.get("position")),
                "code": d.get("code"),
                "driver": f'{d.get("givenName", "")} {d.get("familyName", "")}'.strip(),
                "team": ", ".join(c["name"] for c in s.get("Constructors", [])),
                "points": _float(s.get("points"), 0.0),
                "wins": _int(s.get("wins"), 0),
            }
    else:
        for s in lists[0]["ConstructorStandings"]:
            c = s["Constructor"]
            out[c["constructorId"]] = {
                "position": _int(s.get("position")),
                "team": c["name"],
                "points": _float(s.get("points"), 0.0),
                "wins": _int(s.get("wins"), 0),
            }
    return out


def with_changes(after, before):
    """Add points gained and position change (vs the round before) to each row."""
    rows = []
    for ident, a in sorted(after.items(), key=lambda kv: kv[1]["position"] or 999):
        b = before.get(ident)
        row = dict(a)
        row["points_gained"] = round(a["points"] - (b["points"] if b else 0), 1)
        row["position_before"] = b["position"] if b else None
        row["position_change"] = (b["position"] - a["position"]) if (b and b["position"] and a["position"]) else None
        rows.append(row)  # + = moved up
    return rows


def points_rules(year):
    """Max points one weekend can still give. Edit here if the scoring system changes."""
    fl = 1 if 2019 <= year <= 2024 else 0  # bonus point for fastest lap, top-10 finishers only
    sprint_d = 8 if year >= 2022 else 3 if year == 2021 else 0
    sprint_t = 15 if year >= 2022 else 5 if year == 2021 else 0
    return {"driver_race": 25 + fl, "team_race": 25 + 18 + fl,
            "driver_sprint": sprint_d, "team_sprint": sprint_t}


def add_title_maths(rows, max_points):
    """Add gap to leader and 'can still win' to each standings row. Returns title_decided."""
    if not rows:
        return False
    leader = rows[0]["points"]
    for r in rows:
        r["gap_to_leader"] = round(leader - r["points"], 1)
        r["max_possible_points"] = r["points"] + max_points
        r["can_still_win"] = r["points"] + max_points >= leader  # a tie on points counts as possible
    return len(rows) > 1 and rows[1]["points"] + max_points < leader


def title_status(rows, max_after, max_before, label):
    """Title picture after this round: decided? who is champion? did this round clinch it?
    (also fills gap_to_leader / can_still_win on the rows). max_before = points available before the round."""
    if not rows:
        return {}
    decided = add_title_maths(rows, max_after)
    before = sorted((r["points"] - (r.get("points_gained") or 0) for r in rows), reverse=True)
    was_decided = len(before) > 1 and before[1] + max_before < before[0]
    return {"decided": decided, "champion": rows[0][label] if decided else None,
            "clinched_this_round": bool(decided and not was_decided)}


# ================================================================ Jolpica: schedule, season, career

SCHEDULE_SESSIONS = [
    ("FirstPractice", "Practice 1"), ("SecondPractice", "Practice 2"), ("ThirdPractice", "Practice 3"),
    ("SprintQualifying", "Sprint Qualifying"), ("SprintShootout", "Sprint Shootout"),
    ("Sprint", "Sprint"), ("Qualifying", "Qualifying"),
]


def season_schedule(year):
    return jol_paged(str(year))


def latest_round(year, schedule):
    """Latest round whose date has passed AND whose results are published; None if there is none."""
    today = datetime.now(timezone.utc).date().isoformat()
    past = sorted((r for r in schedule if (r.get("date") or "9999") <= today),
                  key=lambda r: _int(r["round"], 0), reverse=True)
    for r in past[:3]:  # today's race may not have results yet: fall back one or two rounds
        if jol_paged(f"{year}/{r['round']}/results"):
            return int(r["round"])
    return None


def session_entry(name, d, t):
    dt = parse_iso(f"{d}T{t}") if (d and t) else None
    e = {"name": name, "date": d, "start_utc": iso_utc(dt)}
    if dt and DISPLAY_TZ["zone"]:
        e["start_local"], e["tz"] = local_str(dt), DISPLAY_TZ["name"]
    return e


def schedule_sessions(race):
    out = [session_entry(name, race[k].get("date"), race[k].get("time"))
           for k, name in SCHEDULE_SESSIONS if race.get(k)]
    out.append(session_entry("Race", race.get("date"), race.get("time")))
    out.sort(key=lambda s: s["start_utc"] or s["date"] or "")
    return out


def _person(row):
    if not row:
        return None
    d, c = row.get("Driver", {}), row.get("Constructor", {})
    return {"code": d.get("code"), "driver": f'{d.get("givenName", "")} {d.get("familyName", "")}'.strip(),
            "team": c.get("name")}


def season_recap(year, rnd):
    """One entry per round so far: winner, pole and (if any) sprint winner."""
    def p1(races, key):
        return {_int(r["round"]): _person((r.get(key) or [None])[0]) for r in races}

    win_races = jol_paged(f"{year}/results/1")
    wins = p1(win_races, "Results")
    poles = run("season.poles", "jolpica", lambda: p1(jol_paged(f"{year}/qualifying/1"), "QualifyingResults"), {})
    sprints = run("season.sprint_winners", "jolpica",
                  lambda: p1(jol_paged(f"{year}/sprint/1"), "SprintResults"), {})
    out = []
    for r in win_races:
        n = _int(r["round"])
        if n is None or n > rnd:
            continue
        out.append({"round": n, "race": r.get("raceName"), "date": r.get("date"),
                    "country": (r.get("Circuit", {}).get("Location") or {}).get("country"),
                    "winner": wins.get(n), "pole": poles.get(n), "sprint_winner": sprints.get(n),
                    "is_this_round": n == rnd})
    return sorted(out, key=lambda e: e["round"])


def next_race_of(schedule, rnd):
    nxt = next((x for x in sorted(schedule, key=lambda x: _int(x["round"], 0)) if _int(x["round"], 0) > rnd), None)
    if not nxt:
        return None
    start = parse_iso(f'{nxt.get("date")}T{nxt.get("time")}') if nxt.get("time") else None
    days = (datetime.fromisoformat(nxt["date"]).date() - datetime.now(timezone.utc).date()).days if nxt.get("date") else None
    loc = nxt.get("Circuit", {}).get("Location", {})
    return {"round": int(nxt["round"]), "name": nxt.get("raceName"), "circuit": nxt.get("Circuit", {}).get("circuitName"),
            "locality": loc.get("locality"), "country": loc.get("country"), "date": nxt.get("date"),
            "start_utc": iso_utc(start), "has_sprint": "Sprint" in nxt, "days_until": days,
            "sessions": schedule_sessions(nxt)}


def career_count(driver_id, kind, year, rnd):
    """How many wins ('results') or poles ('qualifying') a driver has up to and including this round."""
    races = jol_paged(f"drivers/{driver_id}/{kind}/1")
    return sum(1 for r in races if (_int(r["season"], 0), _int(r["round"], 0)) <= (year, rnd))


# ================================================================ OpenF1

def session_kind(name):
    n = (name or "").lower()
    if n.startswith("practice"):
        return "practice"
    if "qualifying" in n or "shootout" in n:  # checked before 'sprint': 'Sprint Qualifying' is quali
        return "quali"
    if n == "sprint":
        return "sprint"
    if n == "race":
        return "race"
    return "other"


def session_day(s):
    dt = parse_iso(s.get("date_start"))
    return dt.date() if dt else None


def make_who(entries):
    """driver_number (+ session) -> {number, code, driver, team}, using OpenF1's driver list."""
    by_session = {(e.get("session_key"), e.get("driver_number")): e for e in entries}
    by_number = {}
    for e in sorted(entries, key=lambda e: e.get("session_key") or 0):
        by_number[e.get("driver_number")] = e  # most recent session wins

    def who(n, sk=None):
        e = by_session.get((sk, n)) or by_number.get(n) or {}
        return {"number": n, "code": e.get("name_acronym"), "driver": tidy_name(e.get("full_name")),
                "team": e.get("team_name")}
    return who


def stat(rows, key, drop_zeros=False):
    v = [r[key] for r in rows if r.get(key) is not None]
    if drop_zeros and len(v) > 3 and statistics.median(v) > 5:
        v = [x for x in v if x != 0]  # OpenF1 sensors report 0.0 before they warm up: not real weather
    return {"min": min(v), "max": max(v), "avg": round(sum(v) / len(v), 1)} if v else None


def weather_summary(rows):
    if not rows:
        return None
    return {
        "air_temp_c": stat(rows, "air_temperature", True),
        "track_temp_c": stat(rows, "track_temperature", True),
        "humidity_pct": stat(rows, "humidity", True),
        "wind_speed_ms": stat(rows, "wind_speed"),  # calm (0) is a real reading here
        "rain_seen": sum(1 for r in rows if r.get("rainfall")) >= 2,  # one stray sample is a sensor blip
        "rain_samples": sum(1 for r in rows if r.get("rainfall")),
        "samples": len(rows),
    }


def norm_openf1_result(kind, r, who, sk):
    """One OpenF1 session_result row in a shape close to the Jolpica rows."""
    n = r.get("driver_number")
    dnf, dns, dsq = bool(r.get("dnf")), bool(r.get("dns")), bool(r.get("dsq"))
    row = {"position": r.get("position"), **who(n, sk), "laps": r.get("number_of_laps"),
           "dnf": dnf, "dns": dns, "dsq": dsq}
    dur, gap = r.get("duration"), r.get("gap_to_leader")
    if kind == "quali":  # OpenF1 gives [Q1, Q2, Q3] lists here
        durs = (list(dur) if isinstance(dur, (list, tuple)) else [dur]) + [None] * 3
        row.update(q1=fmt_clock(durs[0]), q2=fmt_clock(durs[1]), q3=fmt_clock(durs[2]))
    elif kind == "practice":
        row.update(best_lap=fmt_clock(dur), best_lap_s=dur if _num(dur) else None,
                   gap=fmt_gap(gap), gap_s=gap if _num(gap) else None)
    else:  # sprint / race
        row.update(finished=not (dnf or dns or dsq),
                   status="DSQ" if dsq else "DNS" if dns else "DNF" if dnf else "Finished",
                   duration_s=dur if _num(dur) else None,
                   race_time=fmt_clock(dur) if (_num(dur) and r.get("position") == 1) else None,
                   gap=fmt_gap(gap) if _num(gap) else (gap if isinstance(gap, str) else None),
                   gap_s=gap if _num(gap) else None)
    return row


# ---- race control: condense the message feed into the things a fan wants to know

_PENALTY_WORDS = ("PENALTY", "DISQUALIFIED", "DRIVE THROUGH", "DRIVE-THROUGH", "STOP/GO", "STOP AND GO",
                  "REPRIMAND", "BLACK FLAG")
_INCIDENT_WORDS = ("INCIDENT", "INVESTIGAT", "NOTED", "COLLISION")
_OUTCOME_PHRASES = ("NO FURTHER", "UNDER INVESTIGATION", "WILL BE INVESTIGATED", "NOTED", "REVIEWED")
_CAR_FIRST = re.compile(r"\bCARS?\s+(\d+)\s*\(([A-Z]{3})\)")
_CAR_MORE = re.compile(r"\b(?:AND|,)\s+(\d+)\s*\(([A-Z]{3})\)")
_TS_RE = re.compile(r"\((\d{1,2}:\d{2}:\d{2})\)")  # stewards tag an incident with its time of day
_TURN_RE = re.compile(r"\bTURN\s+(\d+)")


def cars_in(text):
    """[(number, code)] for the cars a message names: 'CARS 41 (LIN) AND 10 (GAS)'. Needs the CAR(S) prefix
    so things like '17:49:40 (PIT)' are not mistaken for a driver."""
    seen, out = set(), []
    for n, c in _CAR_FIRST.findall(text) + _CAR_MORE.findall(text):
        if c not in seen:
            seen.add(c)
            out.append((int(n), c))
    return out


def incident_reason(text):
    """'... NOTED - TRACK LIMITS' -> 'TRACK LIMITS' (outcome phrases and time stamps stripped)."""
    parts = [p.strip() for p in _TS_RE.sub("", text).split(" - ")[1:]]
    parts = [p for p in parts if p and not any(w in p for w in _OUTCOME_PHRASES)]
    return " - ".join(parts) or None


def incident_outcome(text):
    if "NO FURTHER" in text:
        return "no further action"
    if "UNDER INVESTIGATION" in text:
        return "under investigation"
    if "WILL BE INVESTIGATED" in text:
        return "to be investigated after the race" if "AFTER THE RACE" in text else "to be investigated after the session"
    return "noted"


def incident_key(text, cars):
    """Messages about one incident share a time stamp, or else the same cars and reason."""
    ts = _TS_RE.search(text)
    if ts:
        return ("t", ts.group(1))
    return ("c", tuple(sorted(c for _, c in cars)), incident_reason(text) or "")


def penalty_kind(text):
    m = re.search(r"(\d+)\s+SECOND\s+(?:TIME|STOP)", text)
    if "DRIVE THROUGH" in text or "DRIVE-THROUGH" in text:
        return "drive-through"
    if "STOP/GO" in text or "STOP AND GO" in text:
        return f"{m.group(1)}s stop/go" if m else "stop/go"
    if "DISQUALIFIED" in text:
        return "disqualified"
    if "REPRIMAND" in text:
        return "reprimand"
    if "BLACK FLAG" in text:
        return "black flag"
    if "GRID" in text and "PLACE" in text:
        return "grid penalty"
    return f"{m.group(1)}s time penalty" if m else "penalty"


def summarise_race_control(msgs):
    """From compact race-control messages (in time order) pull out:
      neutralisations      safety cars, VSCs, red flags with start/end lap
      penalties            real sanctions (time penalties, drive-throughs, DSQ...), with the drivers named
      warning_flags        black-and-white flags (a warning, not a penalty)
      incidents            one entry per incident: the repeated 'noted / under investigation / decision'
                           messages are merged and the final outcome kept
      track_limits_deleted lap times deleted for track limits, in total and per driver
    The full message feed stays in the raw log."""
    out = {"neutralisations": [], "penalties": [], "warning_flags": [], "incidents": [],
           "track_limits_deleted": 0, "track_limits_by_driver": {}}
    open_, groups, limits, pen_keys = {}, {}, Counter(), []

    def start(kind, m):
        if kind not in open_:
            p = {"type": kind, "start_lap": m.get("lap"), "end_lap": None, "message": m.get("message")}
            open_[kind] = p
            out["neutralisations"].append(p)

    def end(kind, m):
        p = open_.pop(kind, None)
        if p:
            p["end_lap"] = m.get("lap")

    for m in msgs:
        text = (m.get("message") or "").upper()
        flag = (m.get("flag") or "").upper()
        cars = cars_in(text)
        number = m.get("driver_number") if m.get("driver_number") is not None else (cars[0][0] if cars else None)
        code = m.get("code") or (cars[0][1] if cars else None)
        codes = [c for _, c in cars] or ([code] if code else [])
        base = {"lap": m.get("lap"), "driver_number": number, "code": code, "codes": codes,
                "message": m.get("message")}
        reason = incident_reason(text)

        # Safety car / VSC announcements ("SAFETY CAR DEPLOYED", "VSC ENDING"...) carry their own category.
        # A penalty that merely mentions the safety car is category 'Other' and falls through below.
        if m.get("category") == "SafetyCar" or text.startswith(("SAFETY CAR", "VIRTUAL SAFETY CAR", "VSC", "SC ")):
            kind = "VSC" if ("VSC" in text or "VIRTUAL" in text) else "SC"
            if "DEPLOYED" in text:
                start(kind, m)
            elif any(w in text for w in ("ENDING", "ENDED", "IN THIS LAP")):
                end(kind, m)
        elif flag == "RED" or text.startswith("RED FLAG"):
            start("RED", m)
        elif "RED" in open_ and ("RESUME" in text or "PIT EXIT OPEN" in text):
            end("RED", m)  # approximate: the lap on which running restarted
        elif "DELETED" in text and ("TRACK LIMITS" in text or "LEAVING THE TRACK" in text):
            out["track_limits_deleted"] += 1
            if cars:
                limits[cars[0][1]] += 1
        elif flag == "BLACK AND WHITE" or "BLACK AND WHITE" in text:
            out["warning_flags"].append({**base, "reason": reason.lower() if reason else None})
        elif any(w in text for w in _PENALTY_WORDS):
            if "SERVED" not in text and "NO PENALTY" not in text:
                out["penalties"].append({**base, "penalty": penalty_kind(text), "reason": reason.lower() if reason else None})
                pen_keys.append(incident_key(text, cars))
        elif any(w in text for w in _INCIDENT_WORDS):
            key = incident_key(text, cars)
            g = groups.setdefault(key, {"lap": m.get("lap"), "turn": None, "codes": [], "reason": None,
                                        "outcome": "noted", "penalty": None, "messages": 0,
                                        "message": m.get("message")})
            g["messages"] += 1
            g["codes"] += [c for c in codes if c not in g["codes"]]
            g["reason"] = g["reason"] or (reason.lower() if reason else None)
            turn = _TURN_RE.search(text)
            g["turn"] = g["turn"] or (int(turn.group(1)) if turn else None)
            g["outcome"] = incident_outcome(text)  # messages are in time order: the last one wins
    for pen, key in zip(out["penalties"], pen_keys):
        g = groups.get(key)
        if g:
            g["outcome"], g["penalty"] = "penalty", pen["penalty"]
    out["incidents"] = list(groups.values())
    out["track_limits_by_driver"] = dict(limits.most_common())
    return out


def compact_race_control(rows, who=None, sk=None):
    """Race-control feed in time order, with the driver's code added where a car is named."""
    rows = sorted(rows, key=lambda m: m.get("date") or "")
    return [{"date": m.get("date"), "lap": m.get("lap_number"), "category": m.get("category"),
             "flag": m.get("flag"), "driver_number": m.get("driver_number"),
             "code": who(m["driver_number"], sk)["code"] if (who and m.get("driver_number") is not None) else None,
             "message": m.get("message")} for m in rows]


def noise_kind(m):
    """Routine marshalling chatter that adds nothing to a race recap (all of it is still counted)."""
    text, flag = (m.get("message") or "").upper(), (m.get("flag") or "").upper()
    if "TRACK SECTOR" in text and flag in ("CLEAR", "YELLOW", "DOUBLE YELLOW"):
        return "sector_flags"
    if flag == "BLUE" or text.startswith("WAVED BLUE FLAG"):
        return "blue_flags"
    if "DELETED" in text and ("TRACK LIMITS" in text or "LEAVING THE TRACK" in text):
        return "track_limit_deletions"  # summarised per driver in the events
    if text.startswith("MARSHALS ON TRACK") or text in ("YELLOW IN PIT LANE", "PIT LANE CLEAR"):
        return "marshals_and_pit_lane"
    return None


def trim_race_control(log):
    kept, dropped = [], Counter()
    for m in log:
        kind = noise_kind(m)
        if kind:
            dropped[kind] += 1
        else:
            kept.append(m)
    return kept, dict(dropped)


def openf1_session(s, who, weather_rows):
    """Everything we keep about one OpenF1 session; None when it has no results (not run yet)."""
    sk, name = s["session_key"], s["session_name"]
    kind = session_kind(name)
    raw = sorted(get(OPENF1, "session_result", {"session_key": sk}),
                 key=lambda r: (r.get("position") is None, r.get("position") or 0))
    if not raw:
        return None
    results = [norm_openf1_result(kind, r, who, sk) for r in raw]
    if kind == "quali":
        quali_details(results)
    block = {"session": name, "kind": kind, "source": "openf1", "session_key": sk,
             "start_utc": iso_utc(parse_iso(s.get("date_start"))), "results": results,
             "weather": weather_summary([w for w in weather_rows if w.get("session_key") == sk]),
             "events": None, "race_control_log": None, "race_control_dropped": None}
    if kind in ("quali", "sprint", "race"):
        full = compact_race_control(get(OPENF1, "race_control", {"session_key": sk}), who, sk)
        block["events"] = summarise_race_control(full)  # always from the complete feed
        if kind in ("sprint", "race"):
            if OPTIONS["full_log"]:
                block["race_control_log"] = full
            else:
                block["race_control_log"], block["race_control_dropped"] = trim_race_control(full)
                block["race_control_dropped"] = block["race_control_dropped"] or None
    return block


def openf1_stints(session_key):
    """{driver_number: [stint, ...]} with the tyre compound of each stint."""
    out = {}
    rows = sorted(get(OPENF1, "stints", {"session_key": session_key}),
                  key=lambda s: (s.get("driver_number") or 0, s.get("stint_number") or 0))
    for s in rows:
        out.setdefault(s["driver_number"], []).append({
            "stint": s.get("stint_number"), "compound": (s.get("compound") or "UNKNOWN").upper(),
            "lap_start": s.get("lap_start"), "lap_end": s.get("lap_end"),
            "tyre_age_at_start": s.get("tyre_age_at_start")})
    return out


def openf1_weekend(year, race_date):
    """Find the weekend OpenF1 knows under this race date and pull every session of it."""
    target = date.fromisoformat(race_date)
    cands = [s for s in get(OPENF1, "sessions", {"year": year, "session_name": "Race"})
             if session_day(s) and abs((session_day(s) - target).days) <= 1]  # +/- 1 day: time zones
    if not cands:
        raise RuntimeError(f"No OpenF1 Race session within a day of {race_date}")
    race_s = min(cands, key=lambda s: abs((session_day(s) - target).days))
    meeting, race_key = race_s["meeting_key"], race_s["session_key"]
    sessions = sorted(get(OPENF1, "sessions", {"meeting_key": meeting}), key=lambda s: s.get("date_start") or "")

    entries = run("openf1.drivers", "openf1", lambda: get(OPENF1, "drivers", {"meeting_key": meeting}), [])
    if not entries:
        entries = run("openf1.drivers_race", "openf1", lambda: get(OPENF1, "drivers", {"session_key": race_key}), [])
    who = make_who(entries)
    weather = run("openf1.weather", "openf1", lambda: get(OPENF1, "weather", {"meeting_key": meeting}), [])

    blocks, stints = [], {}
    for s in sessions:
        slug = re.sub(r"\W+", "_", s["session_name"].lower()).strip("_")
        say(f"OpenF1: {s['session_name']}")
        block = run(f"openf1.{slug}", "openf1", lambda s=s: openf1_session(s, who, weather))
        if block:
            blocks.append(block)
        if s["session_name"] in ("Race", "Sprint") and block:
            st = run(f"openf1.stints_{slug}", "openf1", lambda s=s: openf1_stints(s["session_key"]), {})
            if st:
                stints[s["session_name"]] = st

    def grid():
        g = get(OPENF1, "starting_grid", {"session_key": race_key})
        if not g:  # unsure which session OpenF1 keys the grid to, so try qualifying too
            q = next((s for s in sessions if s["session_name"] == "Qualifying"), None)
            g = get(OPENF1, "starting_grid", {"session_key": q["session_key"]}) if q else []
        g = sorted(g, key=lambda x: x.get("position") or 99)
        return [{"position": x.get("position"), **who(x.get("driver_number"), race_key),
                 "quali_lap_time": fmt_clock(x.get("lap_duration")), "quali_lap_time_s": x.get("lap_duration")}
                for x in g]

    race_entries = [e for e in entries if e.get("session_key") == race_key] or entries
    return {
        "meeting_key": meeting,
        "sessions": blocks,
        "starting_grid": run("openf1.starting_grid", "openf1", grid, []),
        "stints": stints,
        "entry_list": [{"number": e.get("driver_number"), "code": e.get("name_acronym"),
                        "driver": tidy_name(e.get("full_name")), "team": e.get("team_name")}
                       for e in sorted(race_entries, key=lambda e: e.get("driver_number") or 0)],
        "code_to_num": {e.get("name_acronym"): e.get("driver_number") for e in race_entries if e.get("name_acronym")},
    }


def harmonise_names(of1, jolpica_rows):
    """Use Jolpica's driver/team spelling everywhere ('Red Bull', not 'Red Bull Racing'), matched by
    driver code. Teams of drivers Jolpica did not list (e.g. a practice reserve) follow the same mapping."""
    ref = {r["code"]: r for r in jolpica_rows if r.get("code")}
    team_map = {e["team"]: ref[e["code"]]["team"] for e in of1["entry_list"]
                if e.get("team") and e.get("code") in ref}

    def fix(row):
        j = ref.get(row.get("code"))
        if j:
            row["driver"], row["team"] = j["driver"], j["team"]
        elif row.get("team") in team_map:
            row["team"] = team_map[row["team"]]

    for blk in of1["sessions"]:
        for row in blk["results"]:
            fix(row)
    for row in of1["starting_grid"] + of1["entry_list"]:
        fix(row)


# ================================================================ derived facts + highlights

def _who(r):
    return {"code": r.get("code"), "driver": r.get("driver"), "team": r.get("team")}


def teammate_battles(race_rows):
    teams = {}
    for r in race_rows:
        teams.setdefault(r["team"], []).append(r)
    out = []
    for team, pair in teams.items():
        if len(pair) != 2:
            continue
        a, b = pair
        qa, qb = a.get("quali_position"), b.get("quali_position")
        pa, pb = a["position"], b["position"]
        out.append({
            "team": team, "drivers": [a["code"], b["code"]],
            "quali_ahead": (a["code"] if qa < qb else b["code"]) if (qa and qb and qa != qb) else None,
            "race_ahead": (a["code"] if pa < pb else b["code"]) if (pa and pb and pa != pb) else None,
        })
    return out


def title_fight(rows, label):
    if not rows:
        return None
    leader = rows[0]
    prev = next((r for r in rows if r.get("position_before") == 1), None)
    return {
        "leader": leader[label], "leader_points": leader["points"],
        "lead_over_second": round(leader["points"] - rows[1]["points"], 1) if len(rows) > 1 else None,
        "previous_leader": prev[label] if prev else None,
        "lead_changed": bool(prev and prev[label] != leader[label]),
        "moved_up_2plus": [r[label] for r in rows if (r.get("position_change") or 0) >= 2],
        "moved_down_2plus": [r[label] for r in rows if (r.get("position_change") or 0) <= -2],
    }


def build_derived(race_rows, quali_rows, drivers, teams, events, pit_sum, weather, career, fastest, retirements,
                  title=None):
    d = {}
    winner = race_rows[0] if race_rows else None
    second = race_rows[1] if len(race_rows) > 1 else None
    pole = next((q for q in quali_rows if q.get("position") == 1), None)
    d["podium"] = [{"position": r["position"], **_who(r)} for r in race_rows[:3] if r["finished"]]
    d["pole_sitter"] = pole and {**_who(pole), "career_poles": career.get("pole")}
    if winner:
        wrow = next((x for x in drivers if x.get("code") == winner["code"]), {})
        d["winner"] = {
            **_who(winner), "grid": winner["grid"], "from_pole": bool(pole and pole["code"] == winner["code"]),
            "margin_s": second["gap_s"] if (second and second["finished"]) else None,
            "season_wins": wrow.get("wins"), "career_wins": career.get("win"),
        }
    d["pole_to_win"] = (d["winner"]["from_pole"] if (winner and pole) else None)
    fin = [r for r in race_rows if r["finished"] and r["positions_gained"] is not None]
    mover = lambda r: {**_who(r), "from_grid": r["grid"], "finished": r["position"], "positions_gained": r["positions_gained"]}
    d["biggest_gainers"] = [mover(r) for r in sorted(fin, key=lambda r: -r["positions_gained"])[:3] if r["positions_gained"] > 0]
    d["biggest_losers"] = [mover(r) for r in sorted(fin, key=lambda r: r["positions_gained"])[:3] if r["positions_gained"] < 0]
    d["classified_count"] = sum(1 for r in race_rows if r["finished"])
    d["retirement_count"] = sum(1 for r in retirements if r["type"] == "DNF")
    d["dsq_count"] = sum(1 for r in retirements if r["type"] == "DSQ")
    d["teammate_battles"] = teammate_battles(race_rows)
    d["championship"] = {"drivers": title_fight(drivers, "driver"), "constructors": title_fight(teams, "team")}
    nl = (events or {}).get("neutralisations", [])
    d["safety_cars"] = sum(1 for n in nl if n["type"] == "SC") if events else None
    d["virtual_safety_cars"] = sum(1 for n in nl if n["type"] == "VSC") if events else None
    d["red_flags"] = sum(1 for n in nl if n["type"] == "RED") if events else None
    d["rain_seen"] = (weather or {}).get("rain_seen")
    d["fastest_pit_stop"] = (pit_sum.get("fastest_stops") or [None])[0]
    d["highlights"] = highlights(d, race_rows, retirements, fastest, events, pit_sum, title)
    return d


def _laps(n):
    a, b = n.get("start_lap"), n.get("end_lap")
    if a is None:
        return ""
    return f" (lap {a}" + (f"-{b}" if b not in (None, a) else "") + ")"


def highlights(d, race_rows, retirements, fastest, events, pit_sum, title=None):
    h = []
    w = d.get("winner")
    if w:
        how = "from pole" if w["from_pole"] else ("from the pit lane" if not w["grid"] else f"from P{w['grid']} on the grid")
        s = f"{w['driver']} ({w['team']}) won {how}"
        if w.get("margin_s"):
            s += f", {w['margin_s']:.3f}s ahead of second place"
        if w.get("career_wins"):
            s += " - first career win!" if w["career_wins"] == 1 else f" - career win #{w['career_wins']}"
        h.append(s)
    p = d.get("pole_sitter")
    if p and w and not w["from_pole"]:
        pr = next((r for r in race_rows if r["code"] == p["code"]), None)
        if pr:
            h.append(f"Pole-sitter {p['driver']} " + (f"finished P{pr['position']}" if pr["finished"]
                                                      else f"retired ({pr['status']})"))
    if d["biggest_gainers"]:
        g = d["biggest_gainers"][0]
        h.append(f"Biggest climber: {g['driver']} +{g['positions_gained']} (P{g['from_grid']} -> P{g['finished']})")
    if d["biggest_losers"]:
        g = d["biggest_losers"][0]
        h.append(f"Biggest drop among finishers: {g['driver']} {g['positions_gained']} (P{g['from_grid']} -> P{g['finished']})")
    if retirements:
        h.append("Out: " + ", ".join(
            f"{r['code']} ({r['status']}" + (f", lap {r['retired_on_lap']}" if r["retired_on_lap"] else "") + ")"
            for r in retirements[:6]) + (f" +{len(retirements) - 6} more" if len(retirements) > 6 else ""))
    else:
        h.append("No retirements")
    if events:
        bits = []
        for n in events["neutralisations"]:
            bits.append({"SC": "Safety car", "VSC": "VSC", "RED": "Red flag"}[n["type"]] + _laps(n))
        h.append("Neutralisations: " + ", ".join(bits) if bits else "No safety cars, VSCs or red flags")
        pens = events.get("penalties", [])
        if pens:
            h.append("Penalties: " + ", ".join(
                f"{'/'.join(p['codes']) or '?'} ({p['penalty']}" + (f", {p['reason']}" if p.get("reason") else "") + ")"
                for p in pens[:6]) + (f" +{len(pens) - 6} more" if len(pens) > 6 else ""))
        wf = events.get("warning_flags", [])
        if wf:
            h.append(f"{len(wf)} black-and-white flag warning(s): " + ", ".join(w["code"] or "?" for w in wf))
        pending = [i for i in events.get("incidents", []) if i["outcome"].startswith("to be investigated")]
        if pending:
            h.append("Referred for post-race investigation (no outcome in the race-control feed): " + ", ".join(
                "/".join(i["codes"]) + (f" ({i['reason']})" if i.get("reason") else "") for i in pending[:4]))
    if fastest:
        h.append(f"Fastest lap: {fastest['driver']} {fastest['time']} (lap {fastest['lap']})")
    fp = d.get("fastest_pit_stop")
    if fp:
        h.append(f"Fastest pit stop: {fp['driver']} {fp['duration_s']:.2f}s (lap {fp['lap']})")
    if d.get("rain_seen"):
        h.append("Rain seen in the race weather data")
    t = title or {}
    ch = (d.get("championship") or {}).get("drivers")
    if ch:
        if t.get("driver_title_decided"):
            h.append(f"{t['driver_champion']} clinched the drivers' championship this weekend"
                     if t.get("driver_title_clinched_this_round") else f"{t['driver_champion']} is the drivers' champion")
        elif ch["lead_changed"]:
            h.append(f"Drivers' lead changed hands: {ch['leader']} now leads ({ch['previous_leader']} was ahead)")
        elif ch["lead_over_second"] is not None:
            h.append(f"{ch['leader']} leads the drivers' championship by {ch['lead_over_second']:g}")
    ct = (d.get("championship") or {}).get("constructors")
    if ct:
        if t.get("constructor_title_decided"):
            h.append(f"{t['constructor_champion']} clinched the constructors' championship this weekend"
                     if t.get("constructor_title_clinched_this_round")
                     else f"{t['constructor_champion']} are the constructors' champions")
        else:
            h.append(f"{ct['leader']} lead the constructors' championship"
                     + (" (new leader)" if ct["lead_changed"] else ""))
    return h


# ================================================================ assemble the report

TODO_AI = [
    "driver_of_the_day",
    "team_radio_quotes",
    "news_items",
    "retirement_causes_in_detail (Jolpica only gives a status label)",
    "penalty_reasons_not_in_race_control_messages",
    "rain_chance_forecast",
    "race_pace_and_tyre_degradation_analysis (needs lap-by-lap data, not collected)",
    "overtake_counts (not collected)",
]

CONVENTIONS = {
    "positions_gained": "grid minus finish; positive = gained places; null for pit-lane starts and retirements",
    "grid_drop": "places lost to a grid penalty (grid vs qualifying position); null for pit-lane starts",
    "gap_s / *_s fields": "seconds as numbers; the matching string field is the human format",
    "strategy": "tyre letters per stint: S soft, M medium, H hard, I intermediate, W wet, ? unknown",
    "pit_stop_count": "from Jolpica pit stops; falls back to stints-1 (see pit_stop_source)",
    "retired_on_lap": "approximate: laps completed + 1",
    "standings position_change": "positive = moved up compared with the previous round",
    "events.penalties": "real sanctions (time penalty, drive-through, DSQ...) with the drivers named",
    "events.warning_flags": "black-and-white flags: a warning, NOT a penalty",
    "events.incidents": "one entry per incident: the repeated noted/investigation/decision messages are merged; "
                        "outcome is the last known state ('penalty' links to events.penalties)",
    "race_control_log": "routine noise (sector flags, blue flags, track-limit deletions, marshals) is removed and "
                        "counted in race_control_dropped; events are always built from the full feed; "
                        "run with --full-log to keep everything",
    "stints": "lap ranges are rebuilt from the pit stops when the stint count fits (lap_range_source); "
              "compound UNKNOWN = OpenF1 does not know it; its tyre_age_at_start is dropped as unreliable",
    "weather": "sensor start-up zeros (0.0 temperatures/humidity) are ignored; rain_seen needs 2+ rainfall "
               "samples (rain_samples has the raw count)",
    "all times": "UTC unless a field says otherwise",
    "names": "driver and team names follow Jolpica's spelling in every section (OpenF1 rows are matched by driver code)",
}


def fetch_quali(year, rnd):
    q = jol_paged(f"{year}/{rnd}/qualifying")
    rows = [quali_row(x) for x in q[0].get("QualifyingResults", [])] if q else []
    rows.sort(key=lambda r: (r["position"] is None, r["position"] or 0))
    return quali_details(rows)


def fetch_sprint(year, rnd):
    s = jol_paged(f"{year}/{rnd}/sprint")
    return build_race_rows(s[0], "SprintResults")[0] if s else []


def build_report(year, rnd, use_openf1=True, tz_name=None):
    """Fetch everything for one weekend and return the report dict. Only the race result is required;
    every other section degrades to a warning + completeness entry."""
    WARNINGS.clear()
    COMPLETENESS.clear()
    set_display_tz(tz_name)
    fetched_at = datetime.now(timezone.utc)

    schedule = run("schedule", "jolpica", lambda: season_schedule(year), [])
    sched_race = next((x for x in schedule if _int(x.get("round")) == rnd), {})

    # ---- required: the race itself
    races = jol_paged(f"{year}/{rnd}/results")
    if not races:
        raise NoResults(f"No results published yet for {year} round {rnd}.")
    race = races[0]
    race_rows, total_laps = build_race_rows(race)
    COMPLETENESS["race_results"] = {"status": "ok", "source": "jolpica"}

    # ---- Jolpica extras
    say("Jolpica: qualifying, sprint, pit stops")
    quali_rows = run("qualifying", "jolpica", lambda: fetch_quali(year, rnd), [])
    sprint_rows = run("sprint", "jolpica", lambda: fetch_sprint(year, rnd), [])
    if not sprint_rows and schedule and "Sprint" not in sched_race:
        note("sprint", "not a sprint weekend", "not_applicable")
    pits = run("pit_stops", "jolpica", lambda: fetch_pitstops(year, rnd), {})

    # ---- OpenF1
    of1 = None
    if use_openf1:
        say("OpenF1: finding the weekend (throttled, about a minute in total)")
        of1 = run("openf1", "openf1", lambda: openf1_weekend(year, race["date"]))
    else:
        COMPLETENESS["openf1"] = {"status": "skipped", "source": "openf1", "note": "--no-openf1"}
    of_status = COMPLETENESS["openf1"]["status"]
    if of1:
        harmonise_names(of1, race_rows)
    of_sessions = {s["session"]: s for s in (of1 or {}).get("sessions", [])}
    of_quali, of_sprint, of_race = of_sessions.get("Qualifying"), of_sessions.get("Sprint"), of_sessions.get("Race")

    def depends_on_openf1(name, present):
        COMPLETENESS[name] = {"status": "ok" if present else
                              ("skipped" if of_status == "skipped" else "failed" if of_status == "failed" else "empty"),
                              "source": "openf1"}

    quali_from = sprint_from = "jolpica"
    if not quali_rows and of_quali:
        quali_rows, quali_from = of_quali["results"], "openf1"
        note("qualifying", "filled from OpenF1 because Jolpica had nothing", "fallback")
    if not sprint_rows and of_sprint:
        sprint_rows, sprint_from = of_sprint["results"], "openf1"
        note("sprint", "filled from OpenF1 because Jolpica had nothing", "fallback")
    has_sprint = bool(sprint_rows) or "Sprint" in sched_race

    attach_quali(race_rows, quali_rows)
    code_to_num = (of1 or {}).get("code_to_num", {})
    stints = (of1 or {}).get("stints", {})
    attach_strategy(race_rows, pits, stints.get("Race", {}), code_to_num)
    if sprint_rows and sprint_from == "jolpica":
        attach_strategy(sprint_rows, {}, stints.get("Sprint", {}), code_to_num)
    pit_sum = pit_summary(race_rows)
    unknown_tyres = sum(1 for r in race_rows if r.get("tyres") and "UNKNOWN" in r["tyres"])
    if of1 and stints.get("Race") and unknown_tyres:
        note("openf1.stints_race", f"tyre compound unknown for at least one stint of {unknown_tyres} of "
             f"{len(race_rows)} drivers (OpenF1 data gap; shown as '?')", "partial")

    if of_race and of_race["results"] and race_rows:  # the two sources should agree on the winner
        a, b = race_rows[0]["code"], of_race["results"][0].get("code")
        if a and b and a != b:
            WARNINGS.append(f"Winner mismatch between sources: Jolpica {a} vs OpenF1 {b}")

    # ---- standings + title maths
    say("Jolpica: standings and season context")
    def stand(kind):
        return with_changes(standings(year, rnd, kind), standings(year, rnd - 1, kind))

    drivers = run("driver_standings", "jolpica", lambda: stand("driver"), [])
    teams = run("constructor_standings", "jolpica", lambda: stand("constructor"), [])
    title = None
    if schedule and (drivers or teams):
        left = [x for x in schedule if _int(x.get("round"), 0) > rnd]
        n_races, n_sprints = len(left), sum("Sprint" in x for x in left)
        rules = points_rules(year)
        max_d = n_races * rules["driver_race"] + n_sprints * rules["driver_sprint"]
        max_t = n_races * rules["team_race"] + n_sprints * rules["team_sprint"]
        this_d = rules["driver_race"] + (rules["driver_sprint"] if has_sprint else 0)
        this_t = rules["team_race"] + (rules["team_sprint"] if has_sprint else 0)
        d_stat = title_status(drivers, max_d, max_d + this_d, "driver")
        t_stat = title_status(teams, max_t, max_t + this_t, "team")
        title = {"remaining_races": n_races, "remaining_sprints": n_sprints, "points_rules": rules,
                 "max_driver_points_available": max_d, "max_constructor_points_available": max_t,
                 "driver_title_decided": d_stat.get("decided", False),
                 "driver_champion": d_stat.get("champion"),
                 "driver_title_clinched_this_round": d_stat.get("clinched_this_round", False),
                 "constructor_title_decided": t_stat.get("decided", False),
                 "constructor_champion": t_stat.get("champion"),
                 "constructor_title_clinched_this_round": t_stat.get("clinched_this_round", False)}
        if sprint_rows and "Sprint" not in sched_race:
            WARNINGS.append("Schedule has no 'Sprint' flag for this round, so remaining-sprint count may be off.")
    elif drivers or teams:
        WARNINGS.append("Schedule unavailable, so title maths (can still win / decided) was skipped.")

    # ---- season context
    recap = run("season_recap", "jolpica", lambda: season_recap(year, rnd), [])
    next_race = next_race_of(schedule, rnd) if schedule else None

    career = {}
    winner = race_rows[0] if race_rows else None
    pole = next((q for q in quali_rows if q.get("position") == 1), None)
    if winner and winner.get("driver_id"):
        career["win"] = run("career_wins", "jolpica", lambda: career_count(winner["driver_id"], "results", year, rnd))
    if pole and pole.get("driver_id"):
        career["pole"] = run("career_poles", "jolpica", lambda: career_count(pole["driver_id"], "qualifying", year, rnd))

    # ---- derived
    events = (of_race or {}).get("events")
    race_weather = (of_race or {}).get("weather")
    fastest = fastest_lap_of(race_rows)
    retirements = retirements_from(race_rows)
    grid_pen = grid_penalties_from(race_rows)
    derived = build_derived(race_rows, quali_rows, drivers, teams, events, pit_sum, race_weather, career,
                            fastest, retirements, title)

    # ---- weekend + session blocks
    sessions = schedule_sessions(sched_race) if sched_race else []
    if not sessions and of1:
        sessions = [{"name": s["session"], "date": (s["start_utc"] or "")[:10], "start_utc": s["start_utc"]}
                    for s in of1["sessions"]]
    start_by_name = {s["name"]: s["start_utc"] for s in sessions}
    loc = race.get("Circuit", {}).get("Location", {})
    weekend = {
        "season": _int(race.get("season")), "round": rnd, "name": race.get("raceName"),
        "circuit": race.get("Circuit", {}).get("circuitName"), "locality": loc.get("locality"),
        "country": loc.get("country"), "date": race.get("date"), "total_laps": total_laps,
        "has_sprint": has_sprint, "sessions": sessions, "display_timezone": DISPLAY_TZ["name"],
    }

    def block(name, rows, source, of=None, **extra):
        b = {"session": name, "kind": session_kind(name), "source": source,
             "session_key": (of or {}).get("session_key"),
             "start_utc": start_by_name.get(name) or (of or {}).get("start_utc"),
             "weather": (of or {}).get("weather"), "events": (of or {}).get("events"),
             "race_control_log": None, "race_control_dropped": (of or {}).get("race_control_dropped"),
             "results": rows}
        b.update(extra)
        return b

    practice = [s for s in (of1 or {}).get("sessions", []) if s["kind"] == "practice"]
    depends_on_openf1("practice", bool(practice))
    sq = next((s for s in (of1 or {}).get("sessions", []) if s["kind"] == "quali" and s["session"] != "Qualifying"), None)
    if has_sprint:
        depends_on_openf1("sprint_qualifying", bool(sq))

    qualifying = (block("Qualifying", quali_rows, "jolpica", of_quali) if quali_from == "jolpica" and quali_rows
                  else of_quali)
    sprint = None
    if sprint_rows:
        sprint = (block("Sprint", sprint_rows, "jolpica", of_sprint,
                        race_control_log=(of_sprint or {}).get("race_control_log"))
                  if sprint_from == "jolpica" else of_sprint)

    race_block = block(
        "Race", race_rows, "jolpica", of_race,
        total_laps=total_laps, fastest_lap=fastest, retirements=retirements, grid_penalties=grid_pen,
        pit_stops={"source": "jolpica" if pits else ("openf1_stints" if stints.get("Race") else None),
                   "summary": pit_sum},
        race_control_log=(of_race or {}).get("race_control_log"),
        starting_grid=(of1 or {}).get("starting_grid"),
        entry_list=(of1 or {}).get("entry_list"),
    )

    return {
        "schema_version": SCHEMA_VERSION,
        "fetched_at": iso_utc(fetched_at),
        "sources": {"jolpica": JOLPICA, "openf1": OPENF1 if of1 else None},
        "conventions": CONVENTIONS,
        "weekend": weekend,
        "practice": practice,
        "sprint_qualifying": sq,
        "sprint": sprint,
        "qualifying": qualifying,
        "race": race_block,
        "standings": {"after_round": rnd, "drivers": drivers, "constructors": teams, "title_picture": title},
        "season": {"recap": recap, "next_race": next_race},
        "derived": derived,
        "completeness": dict(COMPLETENESS),
        "warnings": list(WARNINGS),
        "todo_ai": TODO_AI,
    }


# ================================================================ clipboard (--copy)

_PS_COPY = "[Console]::InputEncoding = [Text.Encoding]::UTF8; Set-Clipboard -Value ([Console]::In.ReadToEnd())"


def clipboard_candidates(plat=None, which=None, environ=None, release=None):
    """Clipboard programs worth trying on this machine, best first: [(argv, encoding)]."""
    plat = plat or sys.platform
    which = which or shutil.which
    env = os.environ if environ is None else environ
    found = []

    def add(argv, enc="utf-8"):
        if which(argv[0]):
            found.append((argv, enc))

    if plat == "darwin":
        add(["pbcopy"])
    elif plat.startswith("win") or plat == "cygwin":
        for ps in ("powershell", "pwsh"):
            add([ps, "-NoProfile", "-Command", _PS_COPY])
        add(["clip"], "utf-16")  # clip.exe only reads Unicode reliably as UTF-16 with a BOM
    else:
        tools = [["wl-copy"], ["xclip", "-selection", "clipboard"], ["xsel", "--clipboard", "--input"]]
        if not env.get("WAYLAND_DISPLAY"):
            tools.append(tools.pop(0))  # no Wayland session: try the X11 tools first
        for t in tools:
            add(t)
        wsl = "microsoft" in (release if release is not None else platform.uname().release).lower()
        if wsl:  # Linux inside Windows: reach the Windows clipboard
            add(["powershell.exe", "-NoProfile", "-Command", _PS_COPY])
            add(["clip.exe"], "utf-16")
    return found


def _encode_for_clipboard(text, enc):
    return b"\xff\xfe" + text.encode("utf-16-le") if enc == "utf-16" else text.encode(enc)


def copy_to_clipboard(text):
    """Copy text to the system clipboard using whatever tool the OS has. Returns (ok, detail)."""
    cands = clipboard_candidates()
    if not cands:
        hint = {"darwin": "pbcopy is missing (it normally ships with macOS)"}.get(
            sys.platform, "on Linux install one of: xclip, xsel or wl-clipboard (e.g. sudo apt install xclip)")
        return False, f"no clipboard tool found; {hint}"
    env = dict(os.environ, LC_CTYPE="UTF-8")  # pbcopy otherwise mangles non-ASCII names
    problems = []
    for argv, enc in cands:
        try:
            # DEVNULL, not pipes: xclip leaves a background process that would keep a pipe open forever
            r = subprocess.run(argv, input=_encode_for_clipboard(text, enc), stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, timeout=20, env=env)
        except (OSError, subprocess.SubprocessError) as e:
            problems.append(f"{argv[0]}: {e}")
            continue
        if r.returncode == 0:
            return True, argv[0]
        problems.append(f"{argv[0]} exited with code {r.returncode}")
    return False, "; ".join(problems)


def capture(fn, *args):
    """Run fn and return everything it printed, as a string."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        fn(*args)
    return buf.getvalue()


def to_json(data, compact=False):
    """The report as JSON text. compact=True: no indentation or spaces (about 40% smaller, same content)."""
    if compact:
        return json.dumps(data, separators=(",", ":"), ensure_ascii=False)
    return json.dumps(data, indent=2, ensure_ascii=False)


def write_stdout(text):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")  # old Windows consoles choke on some characters
    sys.stdout.write(text)


# ================================================================ terminal view (--print)

def _cell(v):
    if v is None:
        return "-"
    if isinstance(v, bool):
        return "yes" if v else ""
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() else str(v)
    if isinstance(v, list):
        return "/".join(_cell(x) for x in v)
    return str(v)


def table(rows, cols, drop_empty=()):
    """Print rows as a fixed-width table. cols = [(header, key or function)].
    Columns named in drop_empty are left out when every row is empty."""
    if not rows:
        print("  (none)")
        return
    body = [[_cell(k(r) if callable(k) else r.get(k)) for _, k in cols] for r in rows]
    keep = [i for i, (h, _) in enumerate(cols) if not (h in drop_empty and all(b[i] == "-" for b in body))]
    heads = [cols[i][0] for i in keep]
    body = [[b[i] for i in keep] for b in body]
    widths = [max([len(h)] + [len(b[i]) for b in body]) for i, h in enumerate(heads)]

    def line(cells):
        return "  " + "  ".join(c.ljust(w) for c, w in zip(cells, widths)).rstrip()

    print(line(heads))
    print(line(["-" * w for w in widths]))
    for b in body:
        print(line(b))


def section(title):
    print(f"\n== {title} ==")


def signed(v):
    return None if v is None else ("0" if v == 0 else f"{v:+d}")


def yes_no(v):
    return "yes" if v else "no"


def span(st):
    if not st:
        return "n/a"
    return f'{st["min"]}' if st["min"] == st["max"] else f'{st["min"]}-{st["max"]}'


def weather_line(w):
    if not w:
        return None
    return (f'air {span(w["air_temp_c"])} C, track {span(w["track_temp_c"])} C, '
            f'humidity {span(w["humidity_pct"])} %, wind {span(w["wind_speed_ms"])} m/s, '
            f'rain seen: {yes_no(w["rain_seen"])}')


def _grid_cell(r):
    return "PL" if r.get("pit_lane_start") else r.get("grid")


def _result_cell(r):
    if r.get("finished") is False:
        lap = f" (lap {r['laps'] + 1})" if r.get("retirement_type") == "DNF" and r.get("laps") is not None else ""
        return f"{r.get('status')}{lap}"
    return r.get("race_time") or r.get("gap")


def _stops_cell(r):
    return r.get("pit_stop_count")


PRACTICE_COLS = [("P", "position"), ("Driver", "driver"), ("Team", "team"), ("Best lap", "best_lap"),
                 ("Gap", "gap"), ("Laps", "laps")]
QUALI_COLS = [("P", "position"), ("Driver", "driver"), ("Team", "team"), ("Q1", "q1"), ("Q2", "q2"), ("Q3", "q3"),
              ("Gap", lambda r: fmt_gap(r.get("gap_in_final_session_s"))), ("Out", "eliminated_in")]
RACE_COLS = [
    ("P", "position"), ("Driver", "driver"), ("Team", "team"), ("Grid", _grid_cell),
    ("+/-", lambda r: signed(r.get("positions_gained"))), ("Time/Gap", _result_cell),
    ("Stops", _stops_cell), ("Tyres", "strategy"), ("Pts", "points"),
    ("Best lap", lambda r: (r.get("fastest_lap") or {}).get("time")),
]
STAND_COLS = [("P", "position"), ("Pts", "points"), ("+Pts", "points_gained"),
              ("Move", lambda r: signed(r.get("position_change"))), ("Gap", "gap_to_leader"),
              ("Max", "max_possible_points"), ("Can win", lambda r: yes_no(r.get("can_still_win"))),
              ("Wins", "wins")]


def _where(lap, turn=None):
    bits = ([f"lap {lap}"] if lap is not None else []) + ([f"turn {turn}"] if turn else [])
    return (", " + ", ".join(bits)) if bits else ""


def print_events(ev, cap=8, indent="  "):
    """Condensed safety cars / red flags / penalties / incidents for one session."""
    if not ev:
        return
    bits = [{"SC": "Safety car", "VSC": "VSC", "RED": "Red flag"}[n["type"]] + _laps(n) for n in ev["neutralisations"]]
    if bits:
        print(f"{indent}Neutralisations: " + ", ".join(bits))
    pens = ev.get("penalties", [])
    for p in pens[:cap]:
        print(f"{indent}Penalty{_where(p['lap'])}: {'/'.join(p['codes']) or '?'} - {p['penalty']}"
              + (f" ({p['reason']})" if p.get("reason") else ""))
    if len(pens) > cap:
        print(f"{indent}...and {len(pens) - cap} more penalties (see JSON)")
    wf = ev.get("warning_flags", [])
    if wf:
        print(f"{indent}Black-and-white flag warnings: "
              + ", ".join(f"{w['code'] or '?'} (lap {_cell(w['lap'])})" for w in wf))
    incs = ev.get("incidents", [])
    for i in incs[:cap]:
        res = f"penalty ({i['penalty']})" if i["outcome"] == "penalty" else i["outcome"]
        print(f"{indent}Incident{_where(i['lap'], i.get('turn'))}: {', '.join(i['codes']) or '?'}"
              + (f" - {i['reason']}" if i.get("reason") else "") + f" -> {res}")
    if len(incs) > cap:
        print(f"{indent}...and {len(incs) - cap} more incidents (see JSON)")
    if ev["track_limits_deleted"]:
        top = list(ev.get("track_limits_by_driver", {}).items())[:3]
        print(f"{indent}Track limits: {ev['track_limits_deleted']} lap time(s) deleted"
              + (f" (most: {', '.join(f'{c} {n}' for c, n in top)})" if top else ""))


def show_session(title, blk, cols, drop_empty=()):
    if not blk or not blk.get("results"):
        return
    section(title)
    wl = weather_line(blk.get("weather"))
    if wl:
        print(f"  Weather: {wl}")
    table(blk["results"], cols, drop_empty)
    print_events(blk.get("events"), cap=5)


def show(data):
    """Print the whole briefing as readable tables."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")  # old Windows consoles choke on some characters
    w, d = data["weekend"], data.get("derived") or {}
    bar = "=" * 78
    print(bar)
    print(f'{w["name"]} {w["season"]}  -  round {w["round"]}')
    print(f'{w["circuit"]}, {w["locality"]}, {w["country"]}  |  {w["date"]}  |  {w["total_laps"]} laps'
          + ("  |  SPRINT WEEKEND" if w["has_sprint"] else ""))
    print(bar)

    section("Storylines")
    for h in d.get("highlights", []) or ["(no highlights available)"]:
        print(f"  - {h}")
    race = data["race"]
    wl = weather_line(race.get("weather"))
    if wl:
        print(f"  - Weather (race): {wl}")

    if w.get("sessions"):
        section("Session times" + (f' (UTC / {w["display_timezone"]})' if w.get("display_timezone") else " (UTC)"))
        table(w["sessions"], [("Session", "name"), ("UTC", lambda s: (s["start_utc"] or s["date"] or "").replace("T", " ").replace("Z", "")),
                              ("Local", "start_local")], drop_empty=("Local",))

    for p in data.get("practice") or []:
        show_session(p["session"], p, PRACTICE_COLS)
    show_session((data.get("sprint_qualifying") or {}).get("session", "Sprint Qualifying"),
                 data.get("sprint_qualifying"), QUALI_COLS)
    show_session("Sprint", data.get("sprint"), RACE_COLS, drop_empty=("Stops", "Tyres", "Best lap"))
    show_session("Qualifying", data.get("qualifying"), QUALI_COLS)

    section("Race  (Grid PL = pit-lane start, +/- = places gained vs grid, Stops/Tyres = pit stops and tyre sequence)")
    table(race["results"], RACE_COLS, drop_empty=("Stops", "Tyres"))
    fl = race.get("fastest_lap")
    if fl:
        print(f'\n  Fastest lap: {fl["driver"]} ({fl["team"]}) {fl["time"]} on lap {fl["lap"]}')
    ps = (race.get("pit_stops") or {}).get("summary") or {}
    if ps.get("total_stops") is not None:
        fast = ", ".join(f'{s["code"]} {s["duration_s"]:.2f}s' for s in ps["fastest_stops"])
        print(f'  Pit stops: {ps["total_stops"]} in total' + (f"; fastest: {fast}" if fast else ""))

    section("Key events")
    print_events(race.get("events"), cap=12)
    if race.get("retirements"):
        print("  Retirements / DNS / DSQ:")
        table(race["retirements"], [("Driver", "driver"), ("Team", "team"), ("Type", "type"), ("Status", "status"),
                                    ("Laps done", "laps_completed")])
    for g in race.get("grid_penalties") or []:
        what = "started from the pit lane" if g["type"] == "pit_lane_start" else f'dropped {g["places_lost"]} place(s) on the grid'
        print(f'  Grid: {g["driver"]} {what}')
    if not race.get("events") and not race.get("retirements"):
        print("  (no event data)")

    st = data["standings"]
    t = st.get("title_picture")
    over = bool(t) and t["remaining_races"] == 0  # nothing left to win: 'Max points' and 'Can win' say nothing
    cols = [c for c in STAND_COLS if not (over and c[0] in ("Max", "Can win"))]
    section(f'Drivers\' championship after round {st["after_round"]}')
    table(st["drivers"], cols[:1] + [("Driver", "driver"), ("Team", "team")] + cols[1:], drop_empty=("Max", "Can win"))
    section(f'Constructors\' championship after round {st["after_round"]}')
    table(st["constructors"], cols[:1] + [("Team", "team")] + cols[1:], drop_empty=("Max", "Can win"))
    if t:
        print(f'\n  Remaining: {t["remaining_races"]} race(s), {t["remaining_sprints"]} sprint(s). '
              f'Max points still available: drivers {t["max_driver_points_available"]}, '
              f'constructors {t["max_constructor_points_available"]}.')
        for kind, label, rows in (("driver", "Drivers", st["drivers"]), ("constructor", "Constructors", st["constructors"])):
            if t.get(f"{kind}_title_decided"):
                print(f'  {label}\' title: DECIDED - champion: {t.get(f"{kind}_champion")}'
                      + (" (clinched this weekend)" if t.get(f"{kind}_title_clinched_this_round") else ""))
            else:
                alive = sum(1 for r in rows if r.get("can_still_win"))
                print(f"  {label}' title: open - {alive} can still win it")

    recap = data["season"]["recap"]
    if recap:
        section("Season so far")
        who = lambda k: (lambda r: (r.get(k) or {}).get("code"))
        table(recap, [("R", "round"), ("Grand Prix", "race"), ("Date", "date"), ("Pole", who("pole")),
                      ("Winner", who("winner")), ("Win team", lambda r: (r.get("winner") or {}).get("team")),
                      ("Sprint win", who("sprint_winner")), ("", lambda r: "<- this race" if r["is_this_round"] else "")],
              drop_empty=("Sprint win",))

    n = data["season"]["next_race"]
    if n:
        section("Next race")
        when = f'{n["date"]}' + (f' ({n["days_until"]} days from the time of fetching)' if n.get("days_until") is not None else "")
        print(f'  Round {n["round"]}: {n["name"]} - {n["circuit"]}, {n["locality"]}, {n["country"]} - {when}'
              + (" - sprint weekend" if n["has_sprint"] else ""))
    elif st["after_round"]:
        print("\n  (No further rounds on the schedule.)")

    problems = [f'{k}: {v["status"]}' + (f' ({v["note"]})' if v.get("note") else (f' ({v["error"]})' if v.get("error") else ""))
                for k, v in data["completeness"].items()
                if v["status"] in ("failed", "skipped", "fallback", "partial") or (v["status"] == "empty" and not k.startswith("season."))]
    if problems or data["warnings"]:
        section("Data notes")
        for p in problems:
            print(f"  - {p}")
        for wmsg in data["warnings"]:
            if not any(wmsg.startswith(k) for k in data["completeness"]):
                print(f"  - WARNING: {wmsg}")


# ================================================================ main

def pick_round(args):
    """Work out (year, round). Default: latest completed race, falling back to last year in early January."""
    today = datetime.now(timezone.utc).date()
    year = args.year or today.year
    if args.round:
        return year, args.round
    rnd = latest_round(year, season_schedule(year))
    if rnd is None and args.year is None:  # new season has not started yet
        year -= 1
        print(f"No completed race in {year + 1} yet, using {year}.", file=sys.stderr)
        rnd = latest_round(year, season_schedule(year))
    if rnd is None:
        sys.exit(f"No completed races found for {year}.")
    return year, rnd


def list_rounds(year):
    sched = season_schedule(year)
    if not sched:
        sys.exit(f"No schedule found for {year}.")
    today = datetime.now(timezone.utc).date().isoformat()
    rows = [{"round": int(r["round"]), "name": r.get("raceName"), "date": r.get("date"),
             "where": f'{r["Circuit"]["Location"]["locality"]}, {r["Circuit"]["Location"]["country"]}',
             "sprint": "Sprint" in r, "state": "done" if (r.get("date") or "9999") <= today else "upcoming"}
            for r in sorted(sched, key=lambda r: int(r["round"]))]
    print(f"{year} season")
    table(rows, [("R", "round"), ("Grand Prix", "name"), ("Where", "where"), ("Date", "date"),
                 ("Sprint", "sprint"), ("State", "state")])


def main():
    ap = argparse.ArgumentParser(description="Catch-up briefing for one F1 race weekend (Jolpica + OpenF1).")
    ap.add_argument("--year", type=int, help="season; default = current year")
    ap.add_argument("--round", type=int, help="race round; default = latest completed")
    ap.add_argument("--out", help="JSON output file; default f1_<year>_r<round>.json")
    ap.add_argument("--print", dest="show", action="store_true",
                    help="show the briefing in the terminal instead of saving a JSON file "
                         "(add --out to also save)")
    ap.add_argument("--copy", action="store_true",
                    help="copy the output to the clipboard: with --print the printed briefing, otherwise the "
                         "raw JSON (which is then NOT saved to disk, unless you also give --out)")
    ap.add_argument("--compact", action="store_true",
                    help="minified JSON (about 40%% smaller, same content) for the saved file and for --copy; "
                         "does not change the --print view")
    ap.add_argument("--no-openf1", action="store_true", help="skip OpenF1 (Jolpica only, much faster)")
    ap.add_argument("--tz", help="also show session times in this time zone, e.g. Asia/Kolkata")
    ap.add_argument("--list", action="store_true", help="list the season's rounds and exit")
    ap.add_argument("--cache", action="store_true", help="reuse API answers from earlier runs (see --cache-ttl)")
    ap.add_argument("--refresh", action="store_true", help="re-download everything and update the cache")
    ap.add_argument("--cache-ttl", type=float, default=6.0, help="hours a cached answer stays valid (default 6)")
    ap.add_argument("--full-log", action="store_true",
                    help="keep every race-control message in the JSON (default drops sector-flag/blue-flag noise)")
    ap.add_argument("--quiet", action="store_true", help="no progress messages")
    ap.add_argument("--debug", action="store_true", help="show the full traceback if something unexpected breaks")
    args = ap.parse_args()
    if args.round is not None and args.round < 1:
        ap.error("--round must be 1 or higher")
    if args.year is not None and not (1950 <= args.year <= 2100):
        ap.error("--year looks wrong")

    CACHE.update(enabled=args.cache or args.refresh, refresh=args.refresh, ttl_hours=args.cache_ttl)
    PROGRESS["on"] = not args.quiet
    OPTIONS["full_log"] = args.full_log
    copy_failed = []

    def deliver_copy(text, what):
        ok, how = copy_to_clipboard(text)
        if ok:
            print(f"Copied {what} to the clipboard ({len(text.encode('utf-8')) / 1024:.0f} KB).", file=sys.stderr)
        else:
            print(f"Could not copy to the clipboard: {how}", file=sys.stderr)
            copy_failed.append(True)
        return ok

    try:
        if args.list:
            text = capture(list_rounds, args.year or datetime.now(timezone.utc).year)
            write_stdout(text)
            if args.copy:
                deliver_copy(text, "the round list")
            sys.exit(1 if copy_failed else 0)
        year, rnd = pick_round(args)
        say(f"Fetching {year} round {rnd}...")
        data = build_report(year, rnd, use_openf1=not args.no_openf1, tz_name=args.tz)
    except KeyboardInterrupt:
        sys.exit("Cancelled.")
    except NoResults as e:
        sys.exit(str(e))
    except (requests.RequestException, RuntimeError) as e:
        if args.debug:
            raise
        sys.exit(f"Could not fetch the race data: {e}")
    except Exception as e:  # an API answered in a shape we did not expect
        if args.debug:
            raise
        sys.exit(f"Unexpected problem ({type(e).__name__}: {e}). Run again with --debug for the full "
                 "traceback; the API may have changed its format.")

    # What goes where:  --print            -> show it (no file)
    #                   --print --copy     -> show it and copy the printed text
    #                   (neither)          -> save the JSON file
    #                   --copy             -> copy the JSON, save nothing
    #                   --out FILE         -> always also saves the JSON to FILE
    save_path = args.out or (None if (args.show or args.copy) else f"f1_{year}_r{rnd:02d}.json")
    json_text = (to_json(data, args.compact)
                 if (save_path or (args.copy and not args.show)) else None)
    if args.compact and json_text is None and PROGRESS["on"]:
        say("Note: --compact only applies to JSON output (a saved file via --out, or --copy without --print).")

    if args.show:
        text = capture(show, data)  # warnings appear in its "Data notes" section
        write_stdout(text)
    else:
        text = None
        for w in data["warnings"]:
            print("WARNING:", w, file=sys.stderr)
    if save_path:
        try:
            with open(save_path, "w", encoding="utf-8") as f:
                f.write(json_text)
        except OSError as e:
            sys.exit(f"Could not write {save_path}: {e}")
        print(f"Saved {save_path} ({len(json_text.encode('utf-8')) / 1024:.0f} KB"
              + (", compact" if args.compact else "") + ")", file=sys.stderr if args.show else sys.stdout)
    if args.copy:
        if args.show:
            deliver_copy(text, "the printed briefing")
        elif not deliver_copy(json_text, "the raw JSON") and not save_path:
            write_stdout(json_text + "\n")  # copying failed: do not lose the data we just fetched
    if copy_failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
