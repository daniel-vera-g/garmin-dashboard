#!/usr/bin/env python3
"""The coach loop: what the dashboard needs from the coach, and how the coach's
updates get in.

Garmin can't tell the dashboard the plan or the coach's judgement: weekly
targets, threshold bands, caps and tolerances, the FTP from a test, races, and
whether a session that looks wrong was in fact a planned change. All of that
lives in a private "plan repo" (docs/coach-updates.md):

    config.toml              the base: settings and season plan
    updates/2030-01-31.toml  one small file per coach update, only what changed

The scheduled job replays the updates onto the base, oldest first, and builds the
pages from the result. Updates only ever add files, so writers can't conflict, and
deleting a file undoes it.

An update is parsed strictly: one TOML block, only known tables and keys, values
type- and range-checked. Anything else is reported on the dashboard, never
guessed. The config is edited as text, so comments and layout survive.

    coach.py replay <plan-dir>   write private/config.toml + private/plan-report.json
"""
from __future__ import annotations

import json
import re
import sys
import tomllib
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import settings as S

ROOT = Path(__file__).parent
REPORT = S.PRIVATE / "plan-report.json"            # what the last replay took over, for the pages
AHEAD_WEEKS = S.DEFAULTS["coach"]["ahead_weeks"]    # the current week plus this many
MAX_UPDATE = 64 * 1024
RECENT_DAYS = 14                                    # sessions shown to the coach

WEEK_KEYS = {"n", "run_km", "threshold", "recovery"}
SESSION_KEYS = {"date", "kind", "accept", "note", "name", "pace"}
RACE_KEYS = {"date", "name", "short", "priority", "sport"}
# Settings the coach decides. App, sync and display settings are not the coach's.
COACH_SECTIONS = ("threshold", "easy", "long_run", "runs", "bike", "sleep", "readiness", "load",
                  "pace_at_hr", "hard_session", "speed", "alerts")
FRACTION_KEYS = ("tolerance", "_under", "_over", "share_green", "share_above", "min_run_share", "threshold_pct")


def monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


# --------------------------------------------------------------------------
# what is missing
# --------------------------------------------------------------------------
@dataclass
class WeekNeed:
    n: int
    start: date
    run_km: float | None
    threshold: tuple[float, float] | None

    @property
    def missing(self) -> list[str]:
        return [k for k, v in (("run km", self.run_km), ("threshold km", self.threshold)) if v is None]


@dataclass
class Needs:
    today: date
    current: int | None
    weeks: list[WeekNeed]
    ftp_missing: bool

    @property
    def open_items(self) -> int:
        return sum(len(w.missing) for w in self.weeks) + (1 if self.ftp_missing else 0)

    @property
    def urgent(self) -> bool:
        """Something for this week or next is missing: worth a popup."""
        return any(w.missing for w in self.weeks[:2])


def needs(season: S.Season, cfg: dict, today: date, ahead: int = AHEAD_WEEKS) -> Needs:
    weeks = []
    cur = monday(today)
    for i in range(ahead + 1):
        wk = cur + timedelta(weeks=i)
        n = season.week_number(wk)
        if n is None:
            continue
        t = season.targets(wk)
        weeks.append(WeekNeed(n, wk, t["run_km"], t["threshold"]))
    return Needs(today, season.week_number(cur), weeks, not cfg["bike"].get("ftp_w"))


# --------------------------------------------------------------------------
# the prompt
# --------------------------------------------------------------------------
def recent_sessions(model: Any, cfg: dict, season: S.Season, today: date) -> list[str]:
    """The dashboard's reading of every session of the last two weeks, one line
    each, so the coach can confirm it or say what was planned - and sees that no
    session is missing. Caps are left out (see prompt())."""
    import metrics as M                     # heavy import only when there is a model
    lines = []
    start = today - timedelta(days=RECENT_DAYS)
    for wk in sorted({monday(start + timedelta(days=i)) for i in range(RECENT_DAYS + 1)}):
        for s in M.classify(model.in_range(wk, wk + timedelta(days=7)), model, cfg, season):
            if not start <= s.act.day <= today:
                continue
            bits = [f"{s.act.day:%a %d %b}", s.title, f"{s.act.hours * 60:.0f} min"]
            sub = [r for r in s.reps if r.kind == "subt"]
            spd = [r for r in s.reps if r.kind == "speed"]
            if spd:
                bits.append("rep paces " + "·".join(M._mmss(r.pace) for r in spd))
            if sub:
                bits.append("rep HR " + "·".join(f"{r.avg_hr:.0f}" for r in sub if r.avg_hr))
            elif s.act.avg_hr:
                bits.append(f"avg HR {s.act.avg_hr:.0f}")
            if s.kind == "easy" and s.hr_above:
                bits.append(f"{s.hr_above[0] / s.hr_above[1]:.0%} of the time above the easy cap"
                            + (" plus its tolerance" if cfg["easy"].get("cap_tolerance_bpm") else ""))
            bits += s.flags                                   # rides: which discipline rule
            verdict = {"act": "RED", "warn": "AMBER", "good": "OK", "none": "NO HR"}.get(s.status, "")
            if s.accepted:
                verdict = "ACCEPTED BY YOU"
            if verdict:
                bits.append(f"dashboard: {verdict}")
            if s.coach:
                bits.append(f"your note: {s.coach}")
            lines.append(" · ".join(bits))
    return lines


def prompt(season: S.Season, cfg: dict, today: date, model: Any = None, repo: str = "") -> str:
    """The message for the coach. Targets, caps and tolerances are not in it: the coach
    reads those in the plan repo, so the page that holds this prompt adds nothing
    personal that isn't on the page already."""
    nd = needs(season, cfg, today, cfg["coach"]["ahead_weeks"])
    where = f"the private GitHub repo {repo}" if repo else "my private plan repo on GitHub"
    intro = (f"The plan lives in {where}: config.toml holds the base values, updates/ your later "
             "changes, applied in date order. Read README.md there first (format and rules), then "
             "config.toml and updates/.")
    if not season.week1_start or not nd.weeks:
        return (f"I need the season plan for my training dashboard. {intro}\n\n"
                "There is no season yet. Add it to config.toml: [season] week1_start (the Monday of "
                "Wk1); every race as [[race]]; the phases as [[phase]]; and per week a [[week]] entry "
                "with n, run_km and threshold = [low, high]. Where the plan doesn't decide a value, "
                "leave it out and tell me. Don't invent one.")
    missing = [f"- Wk{w.n} (Mon {w.start.day} {w.start:%b}): {' and '.join(w.missing)}" for w in nd.weeks if w.missing]
    if nd.ftp_missing:
        missing.append("- bike.ftp_w (my own test result only, never Garmin's estimate)")
    sessions = recent_sessions(model, cfg, season, today) if model is not None else []
    return f"""Update for my training dashboard. Today is {today:%a %d %b %Y}, Wk{nd.current}.
Week numbering: Wk1 = the week starting Monday {season.week1_start:%d %b %Y}.

{intro}

A. WEEKLY TARGETS, Wk{nd.weeks[0].n}-Wk{nd.weeks[-1].n}
Check run_km and threshold of each week against what we agreed. Missing:
{chr(10).join(missing) or "- nothing"}

B. RECENT SESSIONS - the last two weeks, with the dashboard's verdict
{chr(10).join(sessions) or "(none)"}
If a session was a planned change, or its verdict is fine as it is, add a [[session]] entry. Leave out sessions that are read correctly.

C. RULES, CAPS, TOLERANCES, RACES
Correct anything in the repo that is out of date.

Save only what changes as ONE new file: updates/{today:%Y-%m-%d}.toml (add -2, -3 ... if that name is taken). Don't edit or delete other files. Where the plan doesn't decide a value, leave it out and tell me here. Don't invent one. If you can't write to the repo, give me the file's content and I'll add it.

Then tell me here in the chat: what you changed, what is uncertain or missing, and anything the keys can't express."""


# --------------------------------------------------------------------------
# reading an update
# --------------------------------------------------------------------------
@dataclass
class Update:
    weeks: dict[int, dict[str, Any]] = field(default_factory=dict)
    settings: dict[tuple[str, str], Any] = field(default_factory=dict)
    sessions: list[dict[str, Any]] = field(default_factory=list)
    races: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def empty(self) -> bool:
        return not (self.weeks or self.settings or self.sessions or self.races)


def _number(v: Any, lo: float, hi: float) -> float | None:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return float(v) if lo <= v <= hi else None


def _date(v: Any) -> date | None:
    if isinstance(v, date) and not isinstance(v, datetime):
        return v
    try:
        return date.fromisoformat(str(v))
    except ValueError:
        return None


def _setting(sec: str, key: str, v: Any) -> tuple[Any, str | None]:
    """A coach-set value checked against the default's type. (value, error)."""
    if (sec, key) == ("bike", "ftp_w"):
        n = _number(v, 50, 600)
        return (int(round(n)), None) if n is not None else (None, f"bike.ftp_w {v!r} is not watts between 50 and 600")
    if key not in S.DEFAULTS.get(sec, {}):
        return None, f"[{sec}]: ignored unknown key '{key}'"
    default = S.DEFAULTS[sec][key]
    if (sec, key) == ("hard_session", "red_night_ok_readiness"):
        ok = v == "" or (isinstance(v, str) and v.upper() in ("LOW", "MODERATE", "HIGH", "PRIME"))
        return (v.upper(), None) if ok else (None, f"{sec}.{key} must be \"\", LOW, MODERATE, HIGH or PRIME")
    if isinstance(default, str):
        if not isinstance(v, str) or not 0 < len(v) <= 160:
            return None, f"{sec}.{key} must be text (up to 160 characters)"
        if sec == "sleep" and key == "bedtime_target" and not re.fullmatch(r"\d{1,2}:\d{2}", v):
            return None, f"sleep.bedtime_target {v!r} is not HH:MM"
        return v, None
    if isinstance(default, bool) or not isinstance(default, (int, float)):
        return None, f"{sec}.{key} can't be set by an update"
    hi = 1.0 if any(k in key for k in FRACTION_KEYS) and not key.endswith("_bpm") and not key.endswith("_s") else 10000
    n = _number(v, 0, hi)
    if n is None:
        return None, f"{sec}.{key} {v!r} is not a number between 0 and {hi:g}"
    return (int(n) if isinstance(default, int) and n == int(n) else n), None


def parse(text: str) -> Update:
    """One update (plain TOML, or text with one ```toml block) -> validated changes.
    Raises ValueError when there is nothing usable in it."""
    if len(text) > MAX_UPDATE:
        raise ValueError("the update is too long")
    blocks = list(re.finditer(r"```(?:toml)?[ \t]*\n(.*?)```", text, re.S))
    if len(blocks) > 1:
        raise ValueError("found more than one ``` block - one per file")
    body = blocks[0].group(1) if blocks else text
    try:
        raw = tomllib.loads(body)
    except tomllib.TOMLDecodeError as exc:
        raise ValueError(f"the TOML doesn't parse: {exc}") from None

    up = Update()
    known = {"week", "session", "race", *COACH_SECTIONS}
    for key in sorted(set(raw) - known):
        up.warnings.append(f"ignored '{key}': not something the coach sets")
    for key in ("week", "session", "race"):
        if key in raw and not (isinstance(raw[key], list) and all(isinstance(x, dict) for x in raw[key])):
            up.warnings.append(f"ignored '{key}': write it as [[{key}]] entries")
            del raw[key]

    for w in raw.get("week", []):
        n = w.get("n")
        if not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= 104:
            up.warnings.append(f"ignored a [[week]] without a valid n ({n!r})")
            continue
        row: dict[str, Any] = {}
        for key in sorted(set(w) - WEEK_KEYS):
            up.warnings.append(f"Wk{n}: ignored '{key}'")
        if "run_km" in w:
            v = _number(w["run_km"], 0, 250)
            if v is None:
                up.warnings.append(f"Wk{n}: run_km {w['run_km']!r} is not a number between 0 and 250")
            else:
                row["run_km"] = v
        if "threshold" in w:
            t = w["threshold"]
            vals = [_number(x, 0, 60) for x in t] if isinstance(t, list) and len(t) == 2 else []
            if len(vals) != 2 or None in vals or vals[0] > vals[1]:
                up.warnings.append(f"Wk{n}: threshold {t!r} is not [low, high] with 0 ≤ low ≤ high ≤ 60")
            else:
                row["threshold"] = (vals[0], vals[1])
        if "recovery" in w:
            if isinstance(w["recovery"], bool):
                row["recovery"] = w["recovery"]
            else:
                up.warnings.append(f"Wk{n}: recovery must be true or false")
        if row:
            if n in up.weeks:
                up.warnings.append(f"Wk{n} appears twice; the later entry wins")
            up.weeks.setdefault(n, {}).update(row)

    for o in raw.get("session", []):
        d = _date(o.get("date"))
        if d is None:
            up.warnings.append(f"ignored a [[session]] without a valid date ({o.get('date')!r})")
            continue
        for key in sorted(set(o) - SESSION_KEYS):
            up.warnings.append(f"session {d}: ignored '{key}'")
        row = {"date": d}
        if "kind" in o:
            if o["kind"] in S.SESSION_KINDS:
                row["kind"] = o["kind"]
            else:
                up.warnings.append(f"session {d}: kind {o['kind']!r} is not one of {', '.join(S.SESSION_KINDS)}")
        if "accept" in o:
            if isinstance(o["accept"], bool):
                row["accept"] = o["accept"]
            else:
                up.warnings.append(f"session {d}: accept must be true or false")
        if "pace" in o:
            band = S.pace_band(o["pace"])
            if band:
                row["pace"] = f"{int(band[0]) // 60}:{int(band[0]) % 60:02d}-{int(band[1]) // 60}:{int(band[1]) % 60:02d}"
            else:
                up.warnings.append(f"session {d}: pace {o['pace']!r} is not \"m:ss-m:ss\"")
        for key in ("note", "name"):
            if key in o:
                if isinstance(o[key], str) and len(o[key]) <= 200:
                    row[key] = o[key]
                else:
                    up.warnings.append(f"session {d}: {key} must be text up to 200 characters")
        if "kind" in row or "accept" in row or "pace" in row:
            up.sessions.append(row)
        else:
            up.warnings.append(f"session {d}: needs kind and/or accept to change anything")

    for r in raw.get("race", []):
        d = _date(r.get("date"))
        if d is None or not isinstance(r.get("name"), str) or not r["name"].strip():
            up.warnings.append(f"ignored a [[race]] without a valid date and name ({r.get('date')!r})")
            continue
        for key in sorted(set(r) - RACE_KEYS):
            up.warnings.append(f"race {d}: ignored '{key}'")
        row = {"date": d, "name": r["name"].strip()[:80]}
        if isinstance(r.get("short"), str) and r["short"].strip():
            row["short"] = r["short"].strip()[:20]
        if r.get("priority") in ("A", "B", "C"):
            row["priority"] = r["priority"]
        elif "priority" in r:
            up.warnings.append(f"race {d}: priority must be A, B or C")
        if r.get("sport") in ("run", "bike"):
            row["sport"] = r["sport"]
        elif "sport" in r:
            up.warnings.append(f"race {d}: sport must be run or bike")
        up.races.append(row)

    for sec in COACH_SECTIONS:
        table = raw.get(sec)
        if table is None:
            continue
        if not isinstance(table, dict):
            up.warnings.append(f"ignored '{sec}': expected a [{sec}] table")
            continue
        for key, v in table.items():
            val, err = _setting(sec, key, v)
            if err:
                up.warnings.append(err)
            else:
                up.settings[(sec, key)] = val

    if up.empty:
        raise ValueError("no usable values found - an update needs [[week]], [[session]], [[race]] "
                         "entries or settings such as [bike] ftp_w"
                         + (f" ({'; '.join(up.warnings)})" if up.warnings else ""))
    return up


# --------------------------------------------------------------------------
# merging updates into the config (as text)
# --------------------------------------------------------------------------
def _toml_value(v: Any) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, tuple):
        return f"[{v[0]:g}, {v[1]:g}]"
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, str):
        return json.dumps(v, ensure_ascii=False)
    return f"{v:g}" if isinstance(v, float) else str(v)


def _blocks(text: str, table: str) -> list[re.Match]:
    return list(re.finditer(rf"^\[\[{table}\]\][^\n]*\n(?:(?!\[)[^\n]*\n?)*", text, re.M))


def _ident(block: str, table: str) -> Any:
    try:
        row = tomllib.loads(block)[table][0]
    except (tomllib.TOMLDecodeError, KeyError, IndexError):
        return None
    if table == "week":
        return row.get("n")
    if table == "session":
        return (row.get("date"), row.get("name", ""))
    return row.get("date")


def _set_key(block: str, key: str, line: str, after: str) -> str:
    pat = re.compile(rf"^{key}\s*=.*$", re.M)
    if pat.search(block):
        return pat.sub(lambda _: line, block, count=1)
    m = re.search(rf"^{after}\s*=.*\n?", block, re.M)
    end = m.end() if m else len(block)
    sep = "" if block[:end].endswith("\n") else "\n"
    return block[:end] + sep + line + "\n" + block[end:]


def merge_array(text: str, table: str, ident: Any, row: dict[str, Any], stamp: str,
                label: str = "") -> tuple[str, list[str]]:
    """Set row's keys in the [[table]] block with this identity, or add a block
    in order after the last one before it."""
    first_key = {"week": "n"}.get(table, "date")
    what = f"Wk{ident}" if table == "week" else f"{table} {row.get('date')}"
    blocks = _blocks(text, table)
    match = next((b for b in blocks if _ident(b.group(0), table) == ident), None)
    changes: list[str] = []
    if match:
        block = new = match.group(0)
        current = tomllib.loads(block)[table][0]
        for key, v in row.items():
            if key in ("n", "date") or (key == "name" and table == "session"):
                continue
            old = current.get(key)
            old_cmp = tuple(old) if isinstance(old, list) else old
            same = old_cmp == v or (isinstance(old, (int, float)) and not isinstance(old, bool)
                                    and isinstance(v, (int, float)) and float(old) == float(v))
            if same:
                continue
            new = _set_key(new, key, f"{key} = {_toml_value(v)}  # coach {stamp}", first_key)
            changes.append(f"{what} {key}: {_toml_value(old_cmp) if old is not None else '—'} → {_toml_value(v)}")
        if new != block:
            text = text[:match.start()] + new + text[match.end():]
        return text, changes
    lines = [f"[[{table}]]" + (f"  # {label}" if label else "")]
    lines += [f"{k} = {_toml_value(v)}" + ("" if k in ("n", "date") else f"  # coach {stamp}")
              for k, v in sorted(row.items(), key=lambda kv: kv[0] not in ("n", "date"))]
    new_block = "\n".join(lines) + "\n"
    order = (lambda k: k[0]) if table == "session" else (lambda k: k)     # by week number / date
    before = [b for b in blocks
              if (k := _ident(b.group(0), table)) is not None and order(k) is not None
              and order(k) <= order(ident)]
    if before:
        at = before[-1].end()
        prefix = "" if text[:at].endswith("\n\n") else ("\n" if text[:at].endswith("\n") else "\n\n")
        text = text[:at] + prefix + new_block + ("" if text[at:].startswith("\n") else "\n") + text[at:]
    else:
        text = text.rstrip("\n") + "\n\n" + new_block
    changes += [f"{what} {k}: — → {_toml_value(v)}" for k, v in row.items() if k not in ("n", "date")]
    return text, changes


def merge_season(text: str, weeks: dict[int, dict[str, Any]], week1: date | None,
                 stamp: str) -> tuple[str, list[str]]:
    changes: list[str] = []
    for n in sorted(weeks):
        ws = week1 + timedelta(weeks=n - 1) if week1 else None
        text, ch = merge_array(text, "week", n, {"n": n, **weeks[n]}, stamp,
                               f"Mon {ws.day} {ws:%b}" if ws else "")
        changes += ch
    return text, changes


def merge_setting(text: str, sec: str, key: str, value: Any, stamp: str) -> tuple[str, list[str]]:
    try:
        current = tomllib.loads(text).get(sec, {}).get(key) if text.strip() else None
    except tomllib.TOMLDecodeError:
        current = None
    if current == value or (isinstance(current, (int, float)) and not isinstance(current, bool)
                            and isinstance(value, (int, float)) and float(current) == float(value)):
        return text, []
    line = f"{key} = {_toml_value(value)}  # coach {stamp}"
    sect = re.search(rf"^\[{re.escape(sec)}\][^\n]*\n(?:(?!\[)[^\n]*\n?)*", text, re.M)
    if sect:
        block = sect.group(0)
        pat = re.compile(rf"^{re.escape(key)}\s*=.*$", re.M)
        new = pat.sub(lambda _: line, block, count=1) if pat.search(block) else \
            block[:block.index("\n") + 1] + line + "\n" + block[block.index("\n") + 1:]
        text = text[:sect.start()] + new + text[sect.end():]
    else:
        text = text.rstrip("\n") + f"\n\n[{sec}]\n{line}\n"
    label = "bike FTP" if (sec, key) == ("bike", "ftp_w") else f"{sec}.{key}"
    unit = " W" if (sec, key) == ("bike", "ftp_w") else ""
    old = _toml_value(current) if current is not None else "—"
    return text, [f"{label}: {old} → {_toml_value(value)}{unit}"]


def merge(text: str, up: Update, stamp: str) -> tuple[str, list[str]]:
    """The config text with one update merged in, and the list of changes."""
    changes: list[str] = []
    if up.weeks:
        w1 = _date(tomllib.loads(text).get("season", {}).get("week1_start"))
        text, ch = merge_season(text, up.weeks, w1, stamp)
        changes += ch
    for o in up.sessions:
        text, ch = merge_array(text, "session", (o["date"], o.get("name", "")), o, stamp)
        changes += ch
    for r in up.races:
        text, ch = merge_array(text, "race", r["date"], r, stamp)
        changes += ch
    for (sec, key), v in up.settings.items():
        text, ch = merge_setting(text, sec, key, v, stamp)
        changes += ch
    tomllib.loads(text)                          # never hand on a config that doesn't parse
    return text, changes


# --------------------------------------------------------------------------
# the plan repo: base config + updates
# --------------------------------------------------------------------------
def update_date(p: Path) -> date | None:
    """2030-01-31.toml, 2030-01-31-2.toml ... -> the date; None for any other name."""
    m = re.match(r"(\d{4}-\d{2}-\d{2})(?!\d)", p.stem)
    return _date(m.group(1)) if m else None


def replay(plan: Path, today: date) -> tuple[str, dict[str, Any]]:
    """config.toml with every file in updates/ merged in, oldest first, and a report
    for the pages. A bad update is skipped and reported; it never stops the build.
    Raises ValueError when the base config itself can't be used."""
    try:
        text = (plan / "config.toml").read_text()
        tomllib.loads(text)
    except OSError:
        raise ValueError("config.toml is missing in the plan repo") from None
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        raise ValueError(f"config.toml in the plan repo doesn't parse: {exc}") from None

    folder = plan / "updates"
    files = [p for p in folder.iterdir() if p.is_file() and p.suffix in (".toml", ".md")
             and p.stem.lower() != "readme"] if folder.is_dir() else []
    misnamed, dated = [], []
    for p in files:
        d = update_date(p)
        if d is None:
            misnamed.append(f"{p.name}: the name must start with the date, like {today:%Y-%m-%d}.toml")
        elif d > today + timedelta(days=1):      # it would override every later update
            misnamed.append(f"{p.name}: the date is in the future")
        else:
            dated.append((d, [int(x) for x in re.findall(r"\d+", p.stem)], p))   # -10 after -2

    last: dict[str, Any] | None = None
    for d, _, p in sorted(dated, key=lambda x: (x[1], x[2].name)):
        last = {"file": p.name, "date": d.isoformat(), "changes": 0, "problems": []}
        try:
            up = parse(p.read_text())
            text, changes = merge(text, up, f"{d:%d %b %Y}")
            last.update(changes=len(changes), problems=up.warnings)
        except (ValueError, UnicodeDecodeError) as exc:      # TOMLDecodeError is a ValueError
            last["problems"] = [str(exc)]
    # Only the newest update's problems count: a corrected update replaces the report
    # of the one before it. Files that can't be put in order stay listed until fixed.
    stamps = [datetime.strptime(s, "%d %b %Y").date()
              for s in re.findall(r"# coach (\d{1,2} [A-Z][a-z]{2} \d{4})", text)]
    as_of = max(stamps + ([date.fromisoformat(last["date"])] if last else []), default=None)
    return text, {"as_of": as_of.isoformat() if as_of else None, "updates": len(dated),
                  "last": last, "misnamed": sorted(misnamed)}


# --------------------------------------------------------------------------
def main(argv: list[str]) -> int:
    if len(argv) != 3 or argv[1] != "replay":
        print(__doc__)
        return 2
    # What is printed here ends up in a public job log: counts only, no plan content.
    try:
        text, report = replay(Path(argv[2]), date.today())
    except ValueError as exc:
        print("plan failed: config.toml in the plan repo is missing or doesn't parse")
        print(f"  {exc}", file=sys.stderr)       # the detail; the job discards stderr
        return 1
    S.PRIVATE.mkdir(exist_ok=True)
    (S.PRIVATE / "config.toml").write_text(
        "# GENERATED by coach.py replay from the plan repo - edit it there, not here.\n" + text)
    REPORT.write_text(json.dumps(report))
    problems = len(report["misnamed"]) + len((report["last"] or {}).get("problems", []))
    print(f"plan ok: {report['updates']} updates" + (f", {problems} problems (shown on the page)" if problems else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
