#!/usr/bin/env python3
"""Render dashboard.html (home), season.html and health.html from data/cache/.

Every judged value shows where it sits against its target and explains its rule on
tap; amber and red always come with a line saying what to do; missing data is shown
as missing. Never rendered anywhere: VO2 max, race predictor, training status,
endurance/hill score, performance condition, body battery, LT heart rate, Garmin FTP.

The look lives in assets/page.css and assets/page.js; both are inlined, so each page
is one self-contained file. Why it looks the way it does: docs/design.md.
"""
from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import statistics
from datetime import date, datetime, timedelta
from html import escape
from pathlib import Path

import charts as C
import coach
import metrics as M
import settings as S
from model import Model, load_model

ROOT = Path(__file__).parent
ASSETS = ROOT / "assets"


def version() -> str:
    try:
        return (ROOT / "VERSION").read_text().strip()
    except OSError:
        return "dev"


DASH = "–"
NAV = [("home", "Today", "dashboard.html"), ("season", "Season", "season.html"),
       ("health", "Health", "health.html")]


# --------------------------------------------------------------------------
# formatting
# --------------------------------------------------------------------------
def mmss(sec: float | None) -> str:
    if sec is None:
        return DASH
    s = int(round(sec))
    return f"{s // 60}:{s % 60:02d}"


def hmin(sec: float | None) -> str:
    if not sec:
        return DASH
    m = int(round(sec / 60))
    return f"{m // 60}:{m % 60:02d}"


def hmin_s(sec: float | None) -> str:
    """A race result: 39:12 or 1:26:30."""
    if not sec:
        return DASH
    s = int(round(sec))
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else mmss(s)


def clock(dt: datetime | None) -> str:
    return f"{dt:%H:%M}" if dt else DASH


def clock_noon(minutes_after_noon: float | None) -> str:
    if minutes_after_noon is None:
        return DASH
    m = int(round(minutes_after_noon + 720)) % 1440
    return f"{m // 60:02d}:{m % 60:02d}"


def when(dt: datetime | None, now: datetime, morning: bool = False) -> str:
    if dt is None:
        return DASH
    days = (dt.date() - now.date()).days
    day = "today" if days == 0 else "tomorrow" if days == 1 else f"{dt:%a}"
    return f"{day} morning" if morning else f"{day} {dt:%H:%M}"


def countdown(days: int) -> str:
    if days <= 0:
        return "today"
    if days == 1:
        return "tomorrow"
    if days < 14:
        return f"{days} days"
    return f"{round(days / 7)} wks"


def week_label(season: S.Season, wk: date) -> str:
    n = season.week_number(wk)
    return f"W{n}" if n else f"{wk:%d.%m}"


# --------------------------------------------------------------------------
# building blocks
# --------------------------------------------------------------------------
STATUS_LABEL = {"good": "on target", "warn": "drifting", "act": "act now", "none": "no data"}
shown = M.shown


def icon(status: str) -> str:
    """The verdict as a shape and a colour: green disc, amber triangle, red diamond,
    hollow ring for no data. Nothing to judge (yet): an empty slot."""
    label = STATUS_LABEL.get(status)
    return (f'<i class="ic ic-{status}" role="img" aria-label="{label}" title="{label}"></i>' if label
            else '<i class="ic"></i>')


def num(value: str, rest: str = "") -> str:
    return f'<b>{value}</b>{f" <span>{rest}</span>" if rest else ""}'


def row(key: str, label: str, value: str, status: str, rule: str, gauge: str = "", note: str = "",
        prev: str = "", cls: str = "") -> str:
    """One target: verdict, value, where it sits on its scale. Opening it shows the
    rule behind the colour. data-v is the verdict key its alert carries."""
    v = f' data-v="{key}"' if key else ""
    before = f"<p>Same point last week: {prev}.</p>" if prev and prev != DASH else ""
    return (f'<details class="row {cls} st-{status}"{v}><summary>{icon(status)}'
            f'<span class="r-l">{label}{f"<small>{note}</small>" if note else ""}</span>'
            f'<span class="r-v">{value}</span>{gauge}</summary>'
            f'<div class="r-x"><p>{rule}</p>{before}</div></details>')


def zone_text(zones: list[M.Zone], unit: str) -> str:
    """'Green 54–66 km, amber 45–72 km, red beyond.' from the zones a gauge draws."""
    g = next(((a, b) for a, b, s in zones if s == "good"), None)
    f = lambda v: f"{round(v, 1):g}"
    if g is None:
        return ""
    amber = [(a, b) for a, b, s in zones if s == "warn"]
    text = f"Green {f(g[0])}–{f(g[1])} {unit}"
    if any(s == "act" for _, _, s in zones) and amber:
        return f"{text}, amber {f(min(a for a, _ in amber))}–{f(max(b for _, b in amber))} {unit}, red beyond."
    return f"{text}, amber outside."


# --------------------------------------------------------------------------
# today: the gate
# --------------------------------------------------------------------------
GATE_WORD = {"open": "Open", "closed": "Closed", "nodata": "No data yet"}
FIELD = {"open": "#08662f", "closed": "#1a4fc4", "nodata": "#4a4f57"}     # browser bar, as in page.css


def gate(m: Model, cfg: dict, hs: M.HardSession, ts: M.Today, now: datetime) -> str:
    """Is a hard session fine today? Five checks as five lanes that fill towards the
    finish line; the field turns green when all of them are across."""
    today = now.date()
    fails = [c for c in hs.checks if c.state == "fail"]
    if hs.state == "closed":
        top = max((c for c in fails if c.opens), key=lambda c: c.opens, default=None)
        morning = bool(top and top.label in ("Readiness", "Two solid nights"))
        lead = f"Opens {when(hs.opens, now, morning)} at the earliest" if hs.opens else "Not today"
        names = [c.label[:1].lower() + c.label[1:] if not c.label[:1].isdigit() else c.label for c in fails]
        why = f"{len(fails)} of {len(hs.checks)} checks hold it back: {', '.join(names)}."
    elif hs.state == "nodata":
        lead = "Not enough data to say"
        why = " · ".join(c.detail for c in hs.checks if c.state == "nodata")
        why = why[:1].upper() + why[1:] + "."
    else:
        lead, why = "All five checks pass", "Go when you're ready."

    # the reading's own verdict, which can be amber while the check still passes
    side = {"Readiness": ("readiness", ts.readiness.status), "Recovery time": ("recovery", ts.recovery.status)}
    lanes = ""
    for c in hs.checks:
        key, st = side.get(c.label, ("", "neutral"))
        flag = icon(st) if st in ("warn", "act") and c.state == "ok" else ""
        mark = {"ok": "✓", "fail": "✕", "nodata": "?"}[c.state]
        said = {"ok": "passes", "fail": "blocks", "nodata": "no data"}[c.state]
        fill = "" if c.progress is None else f'<i class="ln-f" style="--p:{c.progress:.3f}"></i>'
        lanes += (f'<li class="lane l-{c.state} st-{st}"{f" data-v={chr(34)}{key}{chr(34)}" if key else ""}>{fill}'
                  f'<span class="ln-t"><b>{escape(c.label)}{flag}</b><span>{escape(c.detail)}</span></span>'
                  f'<span class="ln-m" role="img" aria-label="{said}">{mark}</span></li>')

    n = m.nights.get(today)
    if n and n.hours:
        level = M.night_level(n, cfg)
        word = {"good": "solid", "warn": "almost solid", "act": "not solid", None: "no score"}[level]
        night = (f'Last night <b>{n.hours:.1f} h</b>, score {f"{n.score:.0f}" if n.score is not None else DASH}, '
                 f'{word}<br>{clock(n.bedtime)} to {clock(n.wake)}')
    else:
        last_n = max((d for d, x in m.nights.items() if x.hours), default=None)
        night = f'Last night: no sleep data{f" since {last_n:%a}" if last_n else ""}'
    return f"""<section class="gate field"><div class="in">
<div class="gate-h"><p class="over">Hard session today</p><h1>{GATE_WORD[hs.state]}</h1>
<p class="lead">{lead}</p><p>{escape(why)}</p><p class="night">{night}</p></div>
<ol class="lanes">{lanes}</ol>
</div></section>"""


# --------------------------------------------------------------------------
# this week
# --------------------------------------------------------------------------
KIND = {"subt": "q", "speed": "q", "race": "q", "test": "q", "long": "l", "easy": "e", "ride": "r"}


def week_headline(w: M.Week, now: datetime) -> tuple[str, str]:
    """What is left of the week, in words."""
    rk, thr = w.run_km, w.threshold
    ran_today = any(s.act.sport == "run" and s.act.day == now.date() for s in w.sessions)
    days = w.days_left + (0 if ran_today else 1)
    bits = ["no days left" if days == 0 else "last day" if days == 1 else f"{days} days left"]
    if not rk.target:
        title = f"{rk.value:.0f} km so far"
    elif rk.status == "good":
        title = "Running target reached"
    elif rk.value > rk.target:
        title = f"{rk.value - rk.target:.0f} km over the running target"
    else:
        left = rk.target - rk.value
        title = f"{left:.0f} km to go"
        if days > 1:
            bits.append(f"about {left / days:.0f} km a day")
    if thr.target and thr.status == "neutral":
        bits.append(f"{thr.target[0] - thr.value:.0f} km of threshold still open")
    elif thr.target and thr.status == "good" and thr.value > 0:
        bits.append("threshold work done")
    text = ", ".join(bits)
    return title, text[:1].upper() + text[1:]


def week_strip(w: M.Week, m: Model, cfg: dict, season: S.Season, now: datetime) -> str:
    """Monday to Sunday: what was done, how long it took, how the nights were."""
    by_day: dict[date, list[M.Session]] = {}
    for s in w.sessions:
        by_day.setdefault(s.act.day, []).append(s)
    longest = max([sum(s.act.duration_s or 0 for s in ss) for ss in by_day.values()] + [5400])
    out = ""
    for i in range(7):
        d = w.start + timedelta(days=i)
        ss = by_day.get(d, [])
        blocks = "".join(
            f'<a class="bk k-{KIND.get(s.kind, "g")}" href="#s-{escape(s.act.id)}" '
            f'style="height:{max((s.act.duration_s or 0) / longest * 100, 5):.1f}%" '
            f'data-tip="{escape(s.title)}\n{hmin(s.act.duration_s)} h{f" · HR {s.act.avg_hr:.0f}" if s.act.avg_hr else ""}" '
            f'aria-label="{d:%A}: {escape(s.title)}, {hmin(s.act.duration_s)} hours'
            f'{f", {STATUS_LABEL[s.status]}" if s.status in ("warn", "act") else ""}">'
            f'{f"<span class=flagged>{icon(s.status)}</span>" if s.status in ("warn", "act") else ""}</a>' for s in ss)
        km = sum(s.act.km for s in ss if s.act.sport == "run")
        level = M.night_level(m.nights.get(d), cfg) if d <= now.date() else None
        race = season.race_on(d)
        sleep = {"good": "solid", "warn": "almost solid", "act": "not solid"}.get(level, "")
        cls = " today" if d == now.date() else " ahead" if d > now.date() else ""
        out += (f'<li class="day{cls}"><div class="d-b">{blocks}'
                f'{f"<span class=d-r>{escape(race.short)}</span>" if race else ""}</div>'
                f'<span class="d-d">{d:%a}</span>'
                f'<span class="d-k">{f"{km:.1f}" if km else ("" if d > now.date() else DASH)}</span>'
                f'<i class="moon m-{level or "none"}"'
                f'{f" role=img aria-label={chr(34)}Night: {sleep}{chr(34)} title={chr(34)}Night to {d:%a}: {sleep}{chr(34)}" if sleep else ""}></i></li>')
    legend = "".join(f'<span><i class="sw k-{k}"></i>{t}</span>' for k, t in
                     (("q", "quality"), ("l", "long"), ("e", "easy"), ("r", "ride"), ("g", "gym, other")))
    return (f'<ol class="strip">{out}</ol><p class="legend">{legend}'
            f'<span class="lg-r">Height is time, the number is running km, the dot is the night before</span></p>')


def km_rows(w: M.Week, cfg: dict) -> str:
    """The two numbers the week is about."""
    thr, oc, rk, th = w.threshold, w.over_cap, w.run_km, cfg["threshold"]
    late = " Falling short only counts once the week is over."
    band = thr.target
    hi = max((band[1] if band else 0) * 1.45, (thr.value + oc.value) * 1.08, 4)
    over = (f'<span class="t-act st-act" data-v="over_cap">{oc.value:.1f} km over the cap</span>' if oc.value > 0
            else "none over the cap")
    marks = [(v, f"{v:g}") for v in dict.fromkeys(band)] if band and band[1] else []
    a = row("threshold", "Threshold", num(f"{thr.value:.1f}", f"of {M.band_text(*band)} km" if band else "km, no target"),
            thr.status,
            f"Distance of threshold reps at or under their heart-rate cap: {th['cap_long_bpm']} for reps from "
            f"{th['long_rep_m']} m, {th['cap_short_bpm']} for shorter ones. Reps over the cap are the red part and don't count. "
            + (zone_text(thr.zones, "km") + late if band else "This week has no threshold target."),
            C.gauge(thr.value, thr.zones, 0, hi, thr.status, fill=True, extra=oc.value, marks=marks),
            note=over, prev=f"{thr.prev:.1f} km" if thr.prev is not None else "", cls="big")
    b = row("run_km", "Running", num(f"{rk.value:.1f}", f"of {rk.target:g} km" if rk.target else "km, no target"), rk.status,
            (zone_text(rk.zones, "km") + late) if rk.target else "This week has no running target.",
            C.gauge(rk.value, rk.zones, 0, max((rk.target or 0) * 1.35, rk.value * 1.08, 10), rk.status, fill=True,
                    marks=[(rk.target, f"{rk.target:g}")] if rk.target else []),
            prev=f"{rk.prev:.1f} km" if rk.prev is not None else "", cls="big")
    return a + b


def week_section(w: M.Week, m: Model, cfg: dict, season: S.Season, now: datetime) -> str:
    title, sub = week_headline(w, now)
    return (f'<section class="week"><h2>{title}</h2><p class="sub">{sub}</p>'
            f'{week_strip(w, m, cfg, season, now)}<div class="km">{km_rows(w, cfg)}</div></section>')


# --------------------------------------------------------------------------
# what needs attention
# --------------------------------------------------------------------------
def alert_id(g: M.AlertGroup) -> str:
    """Stable while the alert says the same thing; a changed alert is a new one."""
    return hashlib.sha1("|".join([g.key, *(a.what for a in g.items)]).encode()).hexdigest()[:12]


def attention(alerts: list[M.Alert]) -> str:
    """One entry per problem, by urgency: what to do first, then what happened."""
    groups = M.group_alerts(alerts)

    def entry(g: M.AlertGroup) -> str:
        if len(g.items) == 1 and not g.items[0].title:
            facts = ""
        else:
            facts = "<ul>" + "".join(
                f"<li>{escape(a.detail or a.what)}{'' if g.action else f'<br><b>{escape(a.action)}</b>'}</li>"
                for a in g.items) + "</ul>"
        many = f' <span class="times">{len(g.items)}×</span>' if len(g.items) > 1 else ""
        return (f'<li class="al al-{g.level}" data-k="{g.key}" data-id="{alert_id(g)}">{icon(g.level)}<div>'
                f'<p class="al-w">{escape(g.title)}{many}</p>'
                f'{f"<p class=al-a>{escape(g.action)}</p>" if g.action else ""}{facts}</div>'
                f'<button class="al-v" type="button" aria-pressed="false" aria-label="Mark as viewed" title="Mark as viewed">'
                f'✓</button></li>')

    act = [g for g in groups if g.level == "act"]
    warn = [g for g in groups if g.level != "act"]
    body = ""
    if act:
        body += (f'<div class="al-g" data-lvl="act"><h3>Act now <span class="n">{len(act)}</span></h3>'
                 f'<ul class="als">{"".join(map(entry, act))}</ul></div>')
    if warn:
        body += (f'<details class="al-g" data-lvl="warn" data-keep="drifting" data-start="{"closed" if act else "open"}"><summary><h3>Drifting '
                 f'<span class="n">{len(warn)}</span></h3></summary><ul class="als">{"".join(map(entry, warn))}</ul></details>')
    body += ('<details class="al-g" data-lvl="seen" hidden><summary><h3>Viewed <span class="n">0</span></h3></summary>'
             '<ul class="als"></ul></details>') if groups else ""
    clear = f'<p class="clear"{" hidden" if groups else ""}>{icon("good")}Nothing needs your attention.</p>'
    return f'<section class="att" id="alerts"><h2>Needs attention</h2>{clear}{body}</section>'


# --------------------------------------------------------------------------
# all targets
# --------------------------------------------------------------------------
def targets(w: M.Week, cfg: dict, ts: M.Today) -> str:
    ec, bc, sc, rc, lc = cfg["easy"], cfg["bike"], cfg["sleep"], cfg["readiness"], cfg["load"]
    p0 = lambda v: f"{v:.0f}" if v is not None else ""

    # running
    rd, need = w.run_days, cfg["runs"]["run_days_min"]
    rows_run = [row("run_days", "Run days", num(f"{rd.value:.0f}", f"of {rd.target}"), rd.status,
                    f"Goal {rd.target} days, green from {need}. Amber once {need} can't be reached any more.",
                    C.pips(["done"] * int(rd.value), rd.target), prev=p0(rd.prev))]
    easy = [s for s in w.sessions if s.kind == "easy"]
    easy_rule = (f"Every easy run has to pass both lines below: average heart rate at or under {ec['hr_cap_bpm']}, and less than "
                 f"{ec['max_share_above']:.0%} of the time above it"
                 + (f" (amber from {ec['share_green']:.0%})" if ec.get("share_green") else "") + ". One run over turns the week red.")
    if easy:
        n_over = len(w.easy_failed)
        text = (num(f"{n_over} of {len(easy)}", "over") if n_over else
                num(f"{len(w.easy_drift)} of {len(easy)}", "drifting") if w.easy_drift else num(f"{len(easy)}", "within"))
        rows_run.append(row("easy", "Easy runs", text, w.easy.status, easy_rule, C.pips([s.status for s in easy])))
        avg, share, cap = w.easy_avg_hr, w.easy_share, ec["hr_cap_bpm"]
        rows_run.append(row("easy", "Average HR", num(shown(avg.value, cap), f"max {cap}") if avg.value else num(DASH),
                            avg.status, f"All easy runs of the week together, by time. Green up to {cap}, red above.",
                            C.gauge(avg.value, avg.zones, cap - 30, cap + 20, avg.status), cls="part"))
        top = max(ec["max_share_above"] * 4, (share.value or 0) * 1.1)
        rows_run.append(row("easy", f"Time above {cap}",
                            num(shown(share.value, ec["max_share_above"], pct=True), f"max {ec['max_share_above']:.0%}")
                            if share.value is not None else num(DASH), share.status,
                            "Catches a run where a slow end hides that the heart rate drifted up in the middle.",
                            C.gauge(share.value, share.zones, 0, top, share.status), cls="part"))
    else:
        rows_run.append(row("easy", "Easy runs", num(DASH, "none yet"), w.easy.status, easy_rule))
    lr, cap = w.long_run, cfg["long_run"]["hr_cap_bpm"]
    lr_rule = (f"Average heart rate of the week's longest unstructured run of {cfg['long_run']['min_minutes']} min or more. "
               f"Green up to {cap}, red above.")
    if lr:
        hr = lr.act.avg_hr
        rows_run.append(row("long_run", "Long run", num(shown(hr, cap), f"bpm, max {cap}") if hr else num(DASH, "no heart rate"),
                            lr.status, lr_rule, C.gauge(hr, M.cap_zones(cap, "act"), cap - 30, cap + 20, lr.status),
                            note=f"{lr.act.km:.1f} km in {hmin(lr.act.duration_s)}"))
    else:
        rows_run.append(row("long_run", "Long run", num(DASH, "none yet"), "neutral", lr_rule))

    # bike
    bh, rs, disc, bt = w.bike_hours, w.run_share, w.discipline, w.bike_thr_min
    rows_bike = [
        row("bike_hours", "Hours", num(shown(bh.value, bc["max_hours"], 1), f"max {bc['max_hours']:g} h"), bh.status,
            f"Green up to {bc['max_hours']:g} h a week, amber above.",
            C.gauge(bh.value, bh.zones, 0, max(bc["max_hours"] * 1.6, bh.value * 1.08), bh.status, fill=True),
            prev=f"{bh.prev:.1f} h" if bh.prev is not None else ""),
        row("run_share", "Running share", num(shown(rs.value, bc["min_run_share"], pct=True) if rs.value is not None else DASH,
                                              f"min {bc['min_run_share']:.0%}"), rs.status,
            f"Running km against bike km converted to running ({bc['run_equiv_flat']:g} flat or {bc['run_equiv_hilly']:g} hilly bike km "
            f"are one running km). Red below {bc['min_run_share']:.0%}. Off in recovery weeks, and until the week has "
            f"{bc['min_volume_for_share_km']:g} km.",
            C.gauge(rs.value, rs.zones, 0, 1, rs.status), note=rs.note, prev=f"{rs.prev:.0%}" if rs.prev is not None else ""),
        row("discipline", "Discipline", num(str(len(disc)), "issues" if len(disc) != 1 else "issue"), w.discipline_m.status,
            f"Counts rides on a hard-run day, rides the day before the long run, easy rides above {bc['easy_hr_cap_bpm']} bpm and "
            f"rides over {bc['max_km']:g} km.",
            note=escape(disc[0][1]) + (f" and {len(disc) - 1} more" if len(disc) > 1 else "") if disc else ""),
        row("", "Threshold time", num(f"{bt.value:.0f}", "min") if bt.value is not None else num(DASH), bt.status,
            f"Minutes at {bc['threshold_pct']:.0%} of FTP or more. Never added to the threshold km." +
            ("" if bc.get("ftp_w") else " Needs your tested FTP, which comes in through the Coach update."), note=bt.note)]

    # sleep and recovery
    sn, bed, hv, sh = w.solid_nights, ts.bedtime, ts.hrv, ts.sleep_history
    lo, hi = rc["hrv_low"], rc["hrv_high"]
    bed_t = (S.bedtime_target_minutes(cfg) - 720) % 1440
    span = hi - lo
    rows_sleep = [
        row("solid_nights", "Solid nights", num(f"{sn.value:.0f}", f"of {sn.target}"), sn.status,
            f"A solid night has a score of {sc['solid_score']} or more and at least {sc['solid_hours']:g} h. Goal {sn.target} a week"
            + (f", amber with {sc['ok_nights_target']} solid or almost solid ones" if sc.get("ok_nights_target") else "")
            + ". Judged once the goal is reached or out of reach.",
            C.pips(["done"] * int(sn.value), sn.target), note=sn.note),
        row("bedtime", "Bedtime", num(clock_noon(bed.value), f"by {sc['bedtime_target']}"), bed.status,
            f"Average of the last 7 nights. Green up to {sc['bedtime_target']}, amber later.",
            C.gauge(bed.value, bed.zones, bed_t - 90, bed_t + 150, bed.status),
            prev=clock_noon(bed.prev)),
        row("hrv", "HRV", num(shown(hv.value, lo if hv.value < lo else hi) if hv.value else DASH, f"range {lo}–{hi}"), hv.status,
            f"Garmin's 7-day average against your own range {lo}–{hi}. Amber outside it, on either side.",
            C.gauge(hv.value, hv.zones, min(lo - 2 * span, (hv.value or lo) - span / 2),
                    max(hi + 2 * span, (hv.value or hi) + span / 2), hv.status), note=hv.note, prev=p0(hv.prev)),
        row("sleep_history", "Sleep history", num(f"{sh.value:.0f}%") if sh.value is not None else num(DASH), sh.status,
            "Garmin's own verdict on your recent nights, one part of its readiness score. The colour follows Garmin's word.",
            C.gauge(sh.value, [], 0, 100, sh.status, fill=True) if sh.value is not None else "",
            note=f"Garmin: {escape(sh.note)}" if sh.note else "")]

    # load and gym
    ac, gym = ts.acwr, w.gym
    alo, ahi = lc["acwr_low"], lc["acwr_high"]
    rows_load = [
        row("acwr", "Load ratio", num(shown(ac.value, ahi if ac.value > ahi else alo, 2) if ac.value is not None else DASH,
                                      f"band {alo:g}–{ahi:g}"), ac.status,
            f"Garmin's acute load divided by the chronic one, 7-day average. Above {ahi:g} the ramp outruns the base; amber only "
            "when that lasts two weeks.",
            C.gauge(ac.value, ac.zones, max(alo - 0.5, 0), ahi + 0.5, ac.status),
            note=ac.note if ac.status != "good" else ""),
        row("gym", "Gym", num(f"{gym.value:.0f}", f"of {gym.target}" if gym.target else "sessions"), gym.status,
            f"Goal {gym.target} sessions. Amber once that can't be reached any more." if gym.target else "No gym target set.",
            C.pips(["done"] * int(gym.value), gym.target or 0), prev=p0(gym.prev))]

    def group(key: str, title: str, rows: list[str], statuses: list[str]) -> str:
        judged = [s for s in statuses if s in STATUS_LABEL]
        off = sum(s in ("warn", "act") for s in statuses)
        text = f"{off} off target" if off else "on target" if "good" in judged else "in progress"
        return (f'<details class="grp" data-keep="{key}"><summary><h3>{title}</h3><span class="g-i">'
                f'{"".join(icon(s) for s in judged)}</span><span class="g-t">{text}</span></summary>{"".join(rows)}</details>')

    long_st = lr.status if lr else "neutral"
    return f"""<section class="targets"><h2>All targets</h2><p class="sub">Tap a line for the rule behind it.</p><div class="grps"><div>
{group("running", "Running", rows_run, [rd.status, w.easy.status, long_st])}
{group("load", "Load and gym", rows_load, [ac.status, gym.status])}</div><div>
{group("sleep", "Sleep and recovery", rows_sleep, [sn.status, bed.status, hv.status, sh.status])}
{group("bike", "Bike", rows_bike, [bh.status, rs.status, w.discipline_m.status])}</div></div></section>"""


# --------------------------------------------------------------------------
# sessions and the last twelve weeks
# --------------------------------------------------------------------------
def session_detail(s: M.Session, cfg: dict) -> tuple[str, str]:
    """Key figure for the row, and the tap-open detail."""
    a = s.act
    bits: list[str] = []
    if s.reps:
        rows = []
        for i, r in enumerate(s.reps, 1):
            if r.kind == "subt":
                cls = ("t-warn" if r.near else "t-good" if r.within
                       else ("dim" if s.accepted else "t-act") if r.within is False else "dim")
                hr = f'<span class="{cls}">{r.avg_hr:.0f}</span> <span class="dim">/ {r.cap}</span>' if r.avg_hr else DASH
            else:
                hr = f'<span class="dim">{r.avg_hr:.0f} · {r.kind}</span>' if r.avg_hr else r.kind
            pace_cls = {"good": "t-good", "warn": "t-warn", "act": "t-act"}.get(r.pace_verdict or "", "")
            if r.kind == "subt":
                pace_cls = ""
            rows.append(f"<tr><td>{i}</td><td class=num>{r.distance_m:.0f} m</td>"
                        f"<td class=num><span class=\"{pace_cls}\">{mmss(r.pace)}</span></td>"
                        f"<td class=num>{hr}</td></tr>")
        bits.append(f'<table class="reps"><tr><th>Rep</th><th class=num>Dist</th><th class=num>Pace /km</th>'
                    f'<th class=num>HR / cap</th></tr>{"".join(rows)}</table>')
        sub = [r for r in s.reps if r.kind == "subt"]
        tone = lambda r: "dim" if s.accepted else "t-act" if r.within is False else "t-warn" if r.near else ""
        fig = "reps at " + " ".join(f'<span class="{tone(r)}">{r.avg_hr:.0f}</span>' for r in (sub or s.reps) if r.avg_hr)
    elif s.kind == "easy":
        fig = f"HR {a.avg_hr:.0f}" if a.avg_hr else ""
        if s.hr_above:
            ab, tot = s.hr_above
            fig += f", {ab / tot:.0%} above {cfg['easy']['hr_cap_bpm']}"
            bits.append(f"{ab / 60:.0f} of {tot / 60:.0f} min above {cfg['easy']['hr_cap_bpm']} bpm ({ab / tot:.0%}).")
    elif s.kind in ("long", "race", "test"):
        fig = f"{hmin(a.duration_s)}" + (f" h, HR {a.avg_hr:.0f}" if a.avg_hr else " h")
        if a.pace and a.sport == "run":
            bits.append(f"Pace {mmss(a.pace)}/km.")
    elif s.kind == "ride":
        fig = f"{hmin(a.duration_s)} h" + (f", HR {a.avg_hr:.0f}" if a.avg_hr else "")
        bits += [f'<span class="t-warn">{escape(f)}</span>' for f in s.flags]
        if s.thr_min is not None:
            bits.append(f"{s.thr_min:.0f} min at threshold power.")
    else:
        fig = f"{hmin(a.duration_s)} h"
    if a.sport == "run" and not a.indoor:
        if a.temp_c is not None:
            bits.append(f"Weather {a.temp_c:.0f} °C" + (" (reading looks wrong)" if a.temp_suspect else "") + ".")
        else:
            bits.append('<span class="dim">No weather data.</span>')
    for note in s.notes:
        bits.append(f'<span class="dim">{escape(note)}.</span>')
    if s.coach or s.accepted:           # the note is empty on the hosted copy
        text = " ".join(t for t in (f"{escape(s.coach)}." if s.coach else "",
                                    "Verdict accepted." if s.accepted else "") if t)
        bits.insert(0, f'<b>Coach:</b> {text}')
    bits.append(f'<a class="out" href="https://connect.garmin.com/modern/activity/{escape(a.id)}" '
                f'target="_blank" rel="noopener">Open in Garmin Connect</a>')
    return fig, "".join(f"<p>{b}</p>" if not b.startswith("<table") else b for b in bits)


def sessions_section(w: M.Week, cfg: dict) -> str:
    rows = ""
    for s in w.sessions:
        fig, detail = session_detail(s, cfg)
        st = s.status if s.kind not in ("race", "other") else "neutral"
        rows += (f'<details class="sess" id="s-{escape(s.act.id)}"><summary><span class="sd">{s.act.start:%a}</span>'
                 f'<i class="sw k-{KIND.get(s.kind, "g")}"></i><span class="stt">{escape(s.title)}{" ✓" if s.accepted else ""}</span>'
                 f'<span class="sf">{fig}</span>{icon(st)}</summary><div class="sdet">{detail}</div></details>')
    return (f'<section class="sessions"><h2>Sessions this week</h2>'
            f'{rows or "<p class=sub>No sessions yet this week.</p>"}</section>')


def last_weeks(m: Model, cfg: dict, season: S.Season, now: datetime, n: int = 12) -> list[M.Week]:
    """The last n weeks, oldest first; the last one is the current week."""
    cur = M.monday(now.date())
    return [M.week_summary(cur - timedelta(weeks=n - 1 - i), m, cfg, season, now) for i in range(n)]


def panel(title: str, value: str, note: str, body: str, legend: str = "", status: str = "", cls: str = "") -> str:
    """A chart with its finding on top: title, the number that matters, one line of reading help."""
    return (f'<div class="panel {cls}{f" st-{status}" if status else ""}"><div class="p-h"><h3>{icon(status) if status in STATUS_LABEL else ""}{title}</h3>'
            f'<p class="p-v">{value}</p></div>{f"<p class=p-n>{note}</p>" if note else ""}{body}'
            f'{f"<p class=legend>{legend}</p>" if legend else ""}</div>')


def sw(cls: str, text: str) -> str:
    return f'<span><i class="sw {cls}"></i>{text}</span>'


def trends(m: Model, cfg: dict, season: S.Season, now: datetime, summ: list[M.Week]) -> str:
    today = now.date()
    labels = [week_label(season, s.start) for s in summ]
    start, n_days = summ[0].start, 7 * len(summ)
    days = [start + timedelta(days=i) for i in range(n_days)]
    last = len(summ) - 1
    xl = [(7 * i + 3, labels[i]) for i in range(len(summ)) if (last - i) % 2 == 0]

    # whole weeks only: the running one would always look like a drop
    mean = lambda vals: statistics.fmean(vals) if vals else 0.0
    thr4, thr8 = mean([s.threshold.value for s in summ[-5:-1]]), mean([s.threshold.value for s in summ[-9:-5]])
    km4, km8 = mean([s.run_km.value for s in summ[-5:-1]]), mean([s.run_km.value for s in summ[-9:-5]])
    before = lambda a, b: f"Average of the last four full weeks; {b:.0f} km in the four before"

    def tip(i: int, bits: list[str]) -> str:
        return "\n".join([f"{labels[i]} from {summ[i].start:%d %b}", *bits])

    t1 = C.columns([C.Col(labels[i], tip(i, [f"{s.threshold.value:.1f} km within the cap", f"{s.over_cap.value:.1f} km over"]
                                         + ([f"planned {M.band_text(*s.threshold.target)}"] if s.threshold.target else [])),
                          [("s1", s.threshold.value), ("over", s.over_cap.value)], band=s.threshold.target, now=i == last)
                    for i, s in enumerate(summ)], "Threshold km per week")
    t2 = C.columns([C.Col(labels[i], tip(i, [f"{s.run_km.value:.1f} km"] + ([f"planned {s.run_km.target:g}"] if s.run_km.target else [])),
                          [("s1", s.run_km.value)], target=s.run_km.target, now=i == last)
                    for i, s in enumerate(summ)], "Running km per week")

    # pace at a fixed heart rate
    pc = cfg["pace_at_hr"]
    quality_ends = [se.act.end for s in summ for se in s.sessions if se.kind in ("subt", "speed", "race", "test")]
    pts = [p for s in summ for se in s.sessions
           if se.kind in ("easy", "long") and (p := M.pace_at_hr(se.act, cfg, quality_ends))]
    good = [((p.day - start).days, p.pace) for p in pts if p.valid]
    fit = M.linear_fit([x for x, _ in good], [y for _, y in good])
    if fit and len(good) >= 3:
        per_wk = fit[0] * 7
        value = num(f"{abs(per_wk):.1f}", f"s/km {'faster' if per_wk < 0 else 'slower'} per week")
    else:
        value = num(DASH, "too few runs")
    t3 = (C.scatter(n_days, [((p.day - start).days, p.pace, p.valid,
                              f"{p.day:%a %d %b}\n{mmss(p.pace)}/km over {p.minutes:.0f} min"
                              + ("" if p.valid else f"\nleft out: {', '.join(p.reasons)}")) for p in pts],
                    fit, xl, "Pace at a fixed heart rate, one dot per run", mmss, invert=True)
          if pts else '<p class="empty">No easy runs with enough time at this heart rate yet.</p>')

    lt = [m.lt_pace_on(d) if d <= today and m.lt_pace and d >= m.lt_pace[0][0] else None for d in days]
    lt_now = next((v for v in reversed(lt) if v), None)
    lt_then = next((v for v in lt if v), None)
    pw = m.lt_power[-1][1] if m.lt_power else None
    t4 = (C.daily(n_days, xl, "Threshold pace from Garmin", line=lt, fmt=mmss, steps=(5, 10, 15, 30, 60), invert=True, height=170, pad=2,
                  tips=[f"{d:%a %d %b}\n{mmss(v)}/km" if v else "" for d, v in zip(days, lt)])
          if any(lt) else '<p class="empty">No threshold pace from Garmin yet.</p>')
    gain = lt_then - lt_now if lt_then and lt_now else 0
    lt_note = (f"{abs(gain):.0f} s/km {'faster' if gain > 0 else 'slower'} than twelve weeks ago" if round(gain) else "Same as twelve weeks ago")
    return f"""<section class="trends"><div class="in"><h2>Last twelve weeks</h2><div class="panels">
{panel("Threshold km", num(f"{thr4:.0f}", "km a week"), before(thr4, thr8), t1, sw("s1", "within the cap") + sw("over", "over") + sw("band", "planned"))}
{panel("Running km", num(f"{km4:.0f}", "km a week"), before(km4, km8), t2, sw("s1", "done") + sw("tick", "planned"))}
{panel(f"Pace at heart rate {pc['hr_low']}–{pc['hr_high']}", value, "Higher is faster. Flat, cool easy runs on fresh legs count.", t3,
       sw("dot", "counts") + sw("ring", "left out: warm, hilly, indoor or tired") + sw("fit", "trend"))}
{panel("Threshold pace", num(mmss(lt_now), "/km" + (f", {pw:.0f} W" if pw else "")), lt_note + ". From Garmin; higher is faster." if lt_now else "", t4)}
</div></div></section>"""


def home(m: Model, cfg: dict, season: S.Season, now: datetime,
         ts: M.Today | None = None, hs: M.HardSession | None = None) -> str:
    # computed once and shared: the week summaries feed the week, the alerts and the trends
    summ = last_weeks(m, cfg, season, now)
    w, previous = summ[-1], summ[-2]
    ts = ts or M.today_state(m, cfg, now)
    hs = hs or M.hard_session(m, cfg, season, now, ts)
    rows = M.alerts(w, m, cfg, now, ts)
    if now.date().weekday() < cfg["app"]["carryover_days"]:
        # last week's missed targets stay visible for the first days of the new week
        rows += M.carryover_alerts(previous, cfg, f"Last week ({week_label(season, previous.start)})")
    return f"""{gate(m, cfg, hs, ts, now)}
<main><div class="in two">{week_section(w, m, cfg, season, now)}{attention(rows)}</div>
<div class="in">{targets(w, cfg, ts)}<script>keep()</script>{sessions_section(w, cfg)}</div>
{trends(m, cfg, season, now, summ)}</main>"""


# --------------------------------------------------------------------------
# season
# --------------------------------------------------------------------------
def fact_list(facts: list[tuple[str, str]]) -> str:
    """Up to a handful of figures next to a page's headline."""
    return '<ul class="facts">' + "".join(f"<li><b>{big}</b><span>{text}</span></li>" for big, text in facts) + "</ul>"


def race_results(m: Model, cfg: dict, season: S.Season, today: date) -> dict[date, M.Session]:
    out: dict[date, M.Session] = {}
    for r in season.races:
        if r.date <= today:
            wk = M.monday(r.date)
            for s in M.classify(m.in_range(wk, wk + timedelta(days=7)), m, cfg, season):
                if s.kind == "race" and s.act.day == r.date:
                    out[r.date] = s
    return out


def season_page(m: Model, cfg: dict, season: S.Season, now: datetime) -> str:
    today = now.date()
    if season.missing or not (season.races or season.phases):
        return ('<section class="field head"><div class="in"><h1>No season plan yet</h1><p class="lead">Copy '
                '<code>config.example.toml</code> to <code>private/config.toml</code> and fill in '
                '<code>[season]</code>, races, phases and weekly targets.</p></div></section><main></main>')

    first = M.monday(season.week1_start or M.monday(today) - timedelta(weeks=16))
    # the season's own span; a finished season doesn't stretch out to today
    last_day = max([r.date for r in season.races] + [p.end for p in season.phases], default=today)
    starts = [first + timedelta(weeks=i) for i in range((last_day - first).days // 7 + 1)]
    plan = [season.targets(w)["run_km"] for w in starts]
    done = [sum(a.km for a in m.in_range(w, w + timedelta(days=7)) if a.sport == "run") if w <= today else None for w in starts]
    cur = next((i for i, w in enumerate(starts) if w <= today < w + timedelta(days=7)), None)
    results = race_results(m, cfg, season, today)

    weeks = []
    for i, w in enumerate(starts):
        bits = [f"{week_label(season, w)} from {w:%d %b}"]
        bits += [f"{done[i]:.0f} km done"] if done[i] is not None else []
        bits += [f"{plan[i]:g} km planned"] if plan[i] else []
        weeks.append(C.SeasonWeek(w, plan[i], done[i], "\n".join(bits), i == cur))
    spans = []
    for p in season.phases:
        idx = [i for i, w in enumerate(starts) if p.start <= w + timedelta(days=3) <= p.end]
        if idx:
            spans.append((p, idx[0], idx[-1]))
    nxt = season.next_race(today)
    main_race = season.next_race(today, a_only=True) or nxt
    ribbon = C.season_ribbon(
        weeks, [(p.name, a, b, f"{p.name}\n{p.start:%d %b} to {p.end:%d %b}", p.recovery) for p, a, b in spans],
        [(r.date, r.short, r.priority == "A", r is nxt, f"{r.name}\n{r.date:%a %d %b}") for r in season.races
         if first <= r.date <= last_day], season.phase_short)

    if main_race:
        days = (main_race.date - today).days
        big = "Today" if days <= 0 else "1 day" if days == 1 else f"{days} days" if days < 14 else f"{round(days / 7)} weeks"
        head = f'<p class="over">{escape(main_race.name)}, {main_race.date:%a %d %B}</p><h1>{big}</h1>'
        lead = "The main race on the plan" if main_race.priority == "A" else "The next race on the plan"
    else:
        head, lead = '<p class="over">Season</p><h1>Done</h1>', "No more races on the plan"
    # done against planned over the weeks that are finished and had a target
    full = [(a, t) for i, (a, t) in enumerate(zip(done, plan)) if a is not None and t and i != cur and starts[i] < today]
    ran, planned = sum(a for a, _ in full), sum(t for _, t in full)
    facts = []
    if nxt and nxt is not main_race:
        facts.append((countdown((nxt.date - today).days), f"until {escape(nxt.name)}"))
    if planned:
        facts.append((f"{ran / planned:.0%}", f"of the plan run so far, {ran:.0f} of {planned:.0f} km"))
    here = next(((p, a, b) for p, a, b in spans if cur is not None and a <= cur <= b), None)
    if here:
        p, a, b = here
        facts.append((f"{cur - a + 1} of {b - a + 1}", f"weeks into the {escape(p.name)} phase"))
    track = "" if planned else "<p>No weekly targets yet. Add them with the Coach button, or as phases in the config.</p>"

    def week_row(i: int) -> str:
        w, a, t = starts[i], done[i], plan[i]
        zones = M.run_km_zones(cfg, t)
        if a is None:                    # still ahead: only where the target sits
            zones = [z for z in zones if z[2] == "good"]
        rc = cfg["runs"]
        st = ("neutral" if not t or a is None else
              M.band_verdict(a, t, t, rc["run_km_tolerance"], rc.get("run_km_amber_under", 0.0),
                             rc.get("run_km_amber_over", 0.0), i != cur))
        races = "".join(f'<span class="wr">{escape(r.name)}</span>' for r in season.races if w <= r.date < w + timedelta(days=7))
        km = (num(f"{a:.0f}", f"of {t:g}" if t else "km") if a is not None else f'<span>{f"{t:g} km" if t else DASH}</span>')
        bar = C.gauge(a, zones, 0, max((t or 0) * 1.35, (a or 0) * 1.05, 10), st, fill=True) if t or a else '<span class="gauge"></span>'
        return (f'<li class="wkr st-{st}{" now" if i == cur else ""}">{icon(st)}<span class="w-l">{week_label(season, w)}'
                f'<small>{w:%d %b}</small></span>{bar}<span class="r-v">{km}</span>{races}</li>')

    phases = ""
    for p, a, b in spans:
        here = cur is not None and a <= cur <= b
        past = [(done[i], plan[i]) for i in range(a, b + 1) if done[i] is not None and plan[i] and i != cur]
        ahead_km = sum(plan[i] or 0 for i in range(a, b + 1))
        km = (f"{sum(x for x, _ in past):.0f} of {sum(t for _, t in past):.0f} km" if past
              else f"{ahead_km:.0f} km planned" if ahead_km and not here else "")
        when_ = "now" if here else "done" if b < (cur if cur is not None else len(starts)) and p.end < today else f"in {countdown((p.start - today).days)}"
        n = b - a + 1
        phases += (f'<details class="phase{" here" if here else ""}"{" open" if here else ""}><summary><h3>{escape(p.name)}</h3>'
                   f'<span class="ph-d">{p.start:%d %b} to {p.end:%d %b}, {n} week{"s" if n > 1 else ""}</span>'
                   f'<span class="ph-k">{km}</span><span class="ph-w">{when_}</span></summary>'
                   f'<ul>{"".join(week_row(i) for i in range(a, b + 1))}</ul></details>')

    def race_row(r: S.Race) -> str:
        res = results.get(r.date)
        if res:
            a = res.act
            text = f"<b>{hmin_s(a.duration_s)}</b> {mmss(a.pace)}/km" + (f", HR {a.avg_hr:.0f}" if a.avg_hr else "")
        elif r.date < today:
            text = "no activity found"
        else:
            text = f"<b>{countdown((r.date - today).days)}</b>"
        return (f'<li class="race{" a" if r.priority == "A" else ""}"><span class="rd">{r.date:%d %b}</span>'
                f'<span class="rn">{escape(r.name)}</span><span class="rx">{text}</span></li>')

    ahead = "".join(race_row(r) for r in season.races if r.date >= today and r.date not in results)
    past = "".join(race_row(r) for r in reversed(season.races) if r.date < today or r.date in results)
    return f"""<section class="field head season"><div class="in"><div class="head-t">{head}<p class="lead">{lead}</p>{track}</div>{fact_list(facts)}{ribbon}
<p class="legend">{sw("dn", "run")}{sw("pl", "planned")}{sw("fl", "race")}</p></div></section>
<main><div class="in two">
<section><h2>Phase by phase</h2><p class="sub">Running km per week against the plan.</p>{phases or '<p class="sub">No phases in the plan yet.</p>'}</section>
<section class="races">{f"<h2>Races ahead</h2><ul>{ahead}</ul>" if ahead else ""}{f"<h2>Results</h2><ul>{past}</ul>" if past else ""}</section>
</div></main>"""


# --------------------------------------------------------------------------
# health
# --------------------------------------------------------------------------
HRV_STATUS = {"BALANCED": "good", "UNBALANCED": "warn", "LOW": "warn", "POOR": "act"}      # Garmin's own words


def rolling(vals: list[float | None], n: int = 7, need: int = 3) -> list[float | None]:
    """Average of the last n days, from at least `need` readings."""
    out: list[float | None] = []
    for i in range(len(vals)):
        have = [v for v in vals[max(0, i - n + 1):i + 1] if v is not None]
        out.append(statistics.fmean(have) if len(have) >= need else None)
    return out


def health_page(m: Model, cfg: dict, now: datetime) -> str:
    today = now.date()
    N = 90
    days = [today - timedelta(days=N - 1 - i) for i in range(N)]
    xl = [(i, f"{d:%d %b}") for i, d in enumerate(days) if (N - 1 - i) % 21 == 7]
    nights = [n if (n := m.nights.get(d)) and n.hours else None for d in days]
    hc, sc, lc = cfg["health"], cfg["sleep"], cfg["load"]
    mean = lambda vals: statistics.fmean(vals) if vals else None
    tips = lambda vals, f: [f"{d:%a %d %b}\n{f(v)}" if v is not None else "" for d, v in zip(days, vals)]
    off: list[str] = []             # the signals the headline names
    panels, glance = [], []

    def add(name: str, title: str, value: str, note: str, chart: str, status: str, legend: str) -> None:
        if status in ("warn", "act"):
            off.append(name)
        key = title.lower().replace(" ", "-")
        panels.append(f'<div id="{key}">{panel(title, value, note, chart, legend, status)}</div>')
        glance.append(f'<li><a href="#{key}">{icon(status)}<span>{title}</span>{value}</a></li>')

    dots, avg = sw("raw", "single days"), sw("line", "7-day average")

    # HRV, against Garmin's own baseline
    hrv = [m.hrv.get(d) for d in days]
    last = next((h for h in reversed(hrv) if h), None)
    base = next(((h.base_low, h.base_high) for h in reversed(hrv) if h and h.base_low and h.base_high), None)
    st = HRV_STATUS.get(((last.status if last else None) or "").upper(), "none" if last is None else "neutral")
    add("HRV", "HRV", num(f"{last.weekly_avg:.0f}" if last and last.weekly_avg else DASH, f"normal {base[0]:.0f}–{base[1]:.0f}" if base else "ms"),
        (f"Garmin calls it {escape((last.status or 'unknown').lower())}. " if last else "")
        + f"This is Garmin's baseline; Today judges against your own range {cfg['readiness']['hrv_low']}–{cfg['readiness']['hrv_high']}.",
        C.daily(N, xl, "HRV, last 90 days", line=[h.weekly_avg if h else None for h in hrv],
                dots=[h.last_night if h else None for h in hrv], band=base,
                tips=[f"{d:%a %d %b}\nnight {h.last_night or 0:.0f}, 7-day {h.weekly_avg or 0:.0f}" if h else "" for d, h in zip(days, hrv)]),
        st, dots + avg + sw("band", "Garmin's baseline"))

    # resting heart rate, against the last 30 days
    rhr = [n.rhr if (n := m.nights.get(d)) else None for d in days]
    last3, last30 = [v for v in rhr[-3:] if v], [v for v in rhr[-30:] if v]
    norm, up = mean(last30), hc["rhr_rise_bpm"]
    if last3 and norm:
        now3 = statistics.fmean(last3)                    # the judged number is the 3-night mean
        st = "warn" if now3 - norm >= up else "good"
        note = (f"{now3 - norm:+.0f} bpm against your normal, often fatigue or illness." if st == "warn"
                else f"Average of the last 3 nights. {up} bpm above normal would turn amber.")
        value = num(f"{now3:.0f}", f"normal {norm:.0f}")
    else:
        seen = next((v for v in reversed(rhr) if v), None)
        st, value, note = "none", num(DASH), f"Last reading {seen:.0f} bpm." if seen else "No readings."
    add("resting heart rate", "Resting heart rate", value, note,
        C.daily(N, xl, "Resting heart rate, last 90 days", line=rolling(rhr), dots=rhr,
                band=(norm - up, norm + up) if norm else None, tips=tips(rhr, lambda v: f"{v:.0f} bpm")),
        st, dots + avg + sw("band", f"30-day normal ±{up}"))

    # how long, against Garmin's estimate of the need
    hours = [n.hours if n else None for n in nights]
    h30 = mean([v for v in hours[-30:] if v])
    need = mean([n.need_min for n in nights[-30:] if n and n.need_min])
    need = need / 60 if need else None
    short = need - h30 if need and h30 else None
    st = "none" if h30 is None else "neutral" if short is None else "warn" if short > hc["sleep_short_h"] else "good"
    add("sleep length", "Sleep length", num(f"{h30:.1f}" if h30 else DASH, f"h, need {need:.1f}" if need else "h"),
        "Average of the last 30 nights. " + ("" if short is None else f"{short:.1f} h short of your need." if st == "warn" else "That covers your need."),
        C.daily(N, xl, "Sleep length, last 90 days", line=rolling(hours), dots=hours,
                ref=need, tips=tips(hours, lambda v: f"{hmin(v * 3600)} h")),
        st, dots + avg + (sw("rule", "your need") if need else ""))

    # bedtime, and how regular it is
    beds = [M.bedtime_minutes(n.bedtime) if n and n.bedtime else None for n in nights]
    wakes = [n.wake.hour * 60 + n.wake.minute if n and n.wake else None for n in nights]
    b30, w30 = [v for v in beds[-30:] if v is not None], [v for v in wakes[-30:] if v is not None]
    bed_t = (S.bedtime_target_minutes(cfg) - 720) % 1440
    bed7 = M.mean_bedtime(m, today)
    drift = statistics.fmean([statistics.pstdev(b30), statistics.pstdev(w30)]) if len(b30) > 1 and len(w30) > 1 else None
    drift_st = ("neutral" if drift is None else "good" if drift < hc["consistency_good_min"]
                else "warn" if drift < hc["consistency_warn_min"] else "act")
    st = "none" if bed7 is None else M.worst("warn" if bed7 > bed_t else "good", drift_st)
    regular = {"good": "Bed and wake times are regular", "warn": "Bed and wake times drift",
               "act": "Bed and wake times are far too irregular"}.get(drift_st)
    wake = mean(w30)
    lo = min([bed_t - 60, *[v for v in beds if v is not None]]) // 60 * 60
    hi = -(-max([bed_t + 60, *[v for v in beds if v is not None]]) // 60) * 60
    hi, lo = min(hi, bed_t + 240), max(lo, bed_t - 180)            # one nap or night flight must not flatten the rest
    add("bedtime", "Bedtime", num(clock_noon(bed7), f"by {sc['bedtime_target']}"),
        "Average of the last 7 nights." + (f" You usually wake at {int(wake) // 60:02d}:{int(wake) % 60:02d}." if wake else "")
        + (f" {regular} (±{drift:.0f} min)." if regular else ""),
        C.daily(N, xl, "Bedtime, last 90 days", line=rolling(beds), dots=beds, ref=bed_t, fmt=clock_noon,
                y_range=(lo, hi), ticks=[lo + 60 * k for k in range(int((hi - lo) // 60) + 1) if (hi - lo) <= 240 or k % 2 == 0],
                late=lambda v: v > bed_t, invert=True, tips=tips(beds, clock_noon)),
        st, sw("raw", "in time") + sw("raw late", "later") + avg + sw("rule", f"target {sc['bedtime_target']}"))

    # sleep score
    score = [n.score if n else None for n in nights]
    s7 = rolling(score)[-1]
    add("sleep score", "Sleep score", num(f"{s7:.0f}" if s7 else DASH, f"solid from {sc['solid_score']}"),
        f"Average of the last 7 nights. A night counts as solid from {sc['solid_score']}, with {sc['solid_hours']:g} h or more.",
        C.daily(N, xl, "Sleep score, last 90 days", line=rolling(score), dots=score, ref=sc["solid_score"],
                late=lambda v: v < sc["solid_score"], tips=tips(score, lambda v: f"score {v:.0f}")),
        "none" if s7 is None else "neutral", sw("raw", "solid score") + sw("raw late", "below") + avg + sw("rule", f"solid from {sc['solid_score']}"))

    # load
    ts = M.today_state(m, cfg, now)
    ratio = [m.load[d].ratio if d in m.load else None for d in days]
    ac = ts.acwr
    add("training load", "Load ratio", num(f"{ac.value:.2f}" if ac.value is not None else DASH, f"band {lc['acwr_low']:g}–{lc['acwr_high']:g}"),
        "Recent load against what you're used to, 7-day average. Above the band the ramp outruns the base.",
        C.daily(N, xl, "Load ratio, last 90 days", line=ratio, band=(lc["acwr_low"], lc["acwr_high"]),
                tips=tips(ratio, lambda v: f"{v:.2f}")), ac.status, sw("line", "acute ÷ chronic load") + sw("band", "band"))

    # stages: a typical night per week
    keys = [("deep", "Deep", "deep_s"), ("rem", "REM", "rem_s"), ("light", "Light", "light_s"), ("awake", "Awake", "awake_s")]
    cols = []
    for k in range(11, -1, -1):
        part = [n for n in nights[N - 7 * (k + 1):N - 7 * k] if n]
        means = [(cls, name, mean([(getattr(n, a) or 0) / 3600 for n in part]) or 0.0) for cls, name, a in keys]
        end = today - timedelta(days=7 * k)
        cols.append(C.Col(f"{end:%d %b}", "\n".join([f"7 nights to {end:%d %b}", *(f"{name} {hmin(v * 3600)} h" for _, name, v in means)])
                          if part else f"7 nights to {end:%d %b}\nno sleep data", [(cls, v) for cls, _, v in means], now=k == 0))
    # this week against the 90 days
    cmp_ = ""
    for cls, name, attr in keys:
        week = mean([getattr(n, attr) / 3600 for n in nights[-7:] if n and getattr(n, attr) is not None])
        usual = mean([getattr(n, attr) / 3600 for n in nights if n and getattr(n, attr) is not None])
        if week is None or usual is None:
            continue
        diff = round((week - usual) * 60)
        cmp_ += (f'<li><i class="sw {cls}"></i><span>{name}</span><b>{hmin(week * 3600)}</b>'
                 f'<span class="cd">{f"{chr(43) if diff > 0 else chr(8722)}{abs(diff)} min" if abs(diff) >= 5 else "as usual"}</span></li>')
    gaps = sum(n is None for n in nights[-30:])
    stages = (f'<section class="stages"><h2>What a night is made of</h2><p class="sub">An average night per week, in hours. '
              f'The list compares the last 7 nights with your last 90.</p><div class="st-g">{C.columns(cols, "Sleep stages per week", 210, every=3)}'
              f'<ul class="cmp">{cmp_}</ul></div>'
              f'{f"<p class=sub>{gaps} of the last 30 nights have no sleep recording and are left out of every average.</p>" if gaps else ""}</section>')

    if off:
        names = off[0] if len(off) == 1 else ", ".join(off[:-1]) + " and " + off[-1]
        head = f"{len(off)} off track"
        lead = f"Look at {names}"
    else:
        head, lead = "All normal", "Every signal is inside its normal range"
    return f"""<section class="field head"><div class="in"><div class="head-t"><p class="over">Body signals</p><h1>{head}</h1><p class="lead">{lead}</p>
<p>The last 90 days, each signal against what is normal for you.</p></div><ul class="glance">{"".join(glance)}</ul></div></section>
<main><div class="in"><div class="panels">{"".join(panels)}</div>{stages}</div></main>"""


# --------------------------------------------------------------------------
# page shell
# --------------------------------------------------------------------------
def coach_dialog(nd: coach.Needs, prompt_text: str) -> tuple[str, str]:
    """The Coach button and its popup: the prompt to send, and a box for the answer."""
    n = nd.open_items
    badge = f' <span class="badge" title="{n} values missing">{n}</span>' if n else ""
    button = f'<button id="coachbtn" class="btn" title="Update the plan from your coach">Coach{badge}</button>'
    rows = "".join(
        f'<li class="{"miss" if w.missing else ""}">Wk{w.n} · {w.start:%d %b}: '
        + (f"missing {' and '.join(w.missing)}" if w.missing else "complete") + "</li>"
        for w in nd.weeks)
    if nd.ftp_missing:
        rows += '<li class="miss">Bike FTP: missing</li>'
    signature = ";".join(f"{w.n}:{','.join(w.missing)}" for w in nd.weeks) + (";ftp" if nd.ftp_missing else "")
    data = json.dumps({"prompt": prompt_text, "urgent": nd.urgent, "today": nd.today.isoformat(),
                       "signature": signature}).replace("</", "<\\/")
    dialog = f"""<dialog id="coachdlg" class="coach">
<button class="btn x" id="coachclose" type="button">Close</button>
<h2>Coach update</h2>
<p>Garmin can't tell the dashboard your plan. These targets come from your coach:</p>
<ul class="needs">{rows}</ul>
<h3>1 · Send this to your coach</h3>
<textarea id="coachprompt" rows="9" readonly></textarea>
<div class="row"><button class="btn" id="coachcopy">Copy prompt</button></div>
<div id="coachpaste">
<h3>2 · Paste the coach's answer</h3>
<p>Paste the whole reply. The TOML block updates weekly targets, session verdicts, caps, tolerances, races and the FTP; the coach's notes around it are shown and saved with the update.</p>
<textarea id="coachans" rows="8" placeholder="Paste the reply here"></textarea>
<div class="row"><button class="btn" id="coachchk">Check</button><button class="btn" id="coachapply" disabled>Apply</button></div>
<div id="coachout"></div>
</div>
</dialog><script type="application/json" id="coachdata">{data}</script>"""
    return button, dialog


def asset(name: str) -> str:
    return (ASSETS / name).read_text()


def shell(title: str, active: str, context: tuple[str, str], synced: datetime | None, body: str, auto_sync: float,
          coach_ui: tuple[str, str] = ("", ""), hosted: bool = False, field: str = "closed") -> str:
    nav = "".join(f'<a href="{href}"{" class=on aria-current=page" if key == active else ""}>{name}</a>' for key, name, href in NAV)
    # always with the day: a phone may show a page that was loaded yesterday
    asof = (f'<time id="syncedat" data-at="{synced.timestamp():.0f}" datetime="{synced.isoformat()}">Data as of {synced:%a&nbsp;%d&nbsp;%b, %H:%M}</time>'
            if synced else '<span id="syncedat">Never synced</span>')
    legend = "".join(f"<span>{icon(s)}{t}</span>" for s, t in STATUS_LABEL.items())
    svg = f"%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' rx='7' fill='%23{FIELD['closed'][1:]}'/%3E%3Cpath d='M5 11h22M5 16h22M5 21h22' stroke='%23fff' stroke-width='2'/%3E%3Cpath d='M23 7v18' stroke='%23fff' stroke-width='3'/%3E%3C/svg%3E"
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">{'<meta name="robots" content="noindex,nofollow">' if hosted else ""}
<meta name="theme-color" content="{FIELD[field]}"><link rel="icon" href="data:image/svg+xml,{svg}">
<title>{escape(title)}</title><style>{asset("page.css")}</style><script>{asset("keep.js")}</script></head>
<body class="f-{field}" data-auto-sync="{auto_sync:g}" data-hosted="{1 if hosted else 0}">
<header class="top field"><div class="in"><p class="ctx"><b>{context[0]}</b><span>{context[1]}</span></p><nav>{nav}</nav>
<div class="act">{asof}{coach_ui[0]}{"" if hosted else '<button id="syncbtn" class="btn" type="button" hidden>Sync</button>'}</div></div></header>
{body}
<footer class="in"><p class="legend">{legend}</p><p>{"Hosted copy, read only. " if hosted else ""}v{version()}</p></footer>
{coach_ui[1]}<div id="tip" role="status"></div><script>{asset("page.js")}</script></body></html>
"""


def header_context(season: S.Season, now: datetime) -> tuple[str, str]:
    today = now.date()
    wk = M.monday(today)
    n = season.week_number(wk)
    phase = season.targets(wk)["phase"]
    race = season.next_race(today, a_only=True) or season.next_race(today)
    rest = [escape(phase)] if phase else []
    if race:
        rest.append(f"{escape(race.short)} {'' if race.date == today else 'in '}{countdown((race.date - today).days)}")
    return f"Week {n}" if n else f"Week of {wk:%d %b}", " · ".join(rest)


def build(cache: Path, out: Path, config: Path | None = None,
          now: datetime | None = None, hosted: bool = False) -> list[Path]:
    """hosted=True renders the copy for the hosted site: no Sync button, no Coach
    popup and none of its data (prompt, caps, coach notes) in the page - those only
    work against the local server anyway - and a noindex tag."""
    now = now or datetime.now()
    cfg = S.load_athlete(config)
    season = S.load_season(config)
    if hosted:          # coach notes on sessions stay local; the verdicts still apply
        season.sessions = [dataclasses.replace(o, note="") for o in season.sessions]
    m = load_model(cache)
    auto = 0.0 if hosted else float(cfg["app"]["auto_sync_hours"])
    ctx = header_context(season, now)
    cu = ("", "") if hosted else coach_dialog(coach.needs(season, cfg, now.date(), cfg["coach"]["ahead_weeks"]),
                                              coach.prompt(season, cfg, now.date(), m))
    ts = M.today_state(m, cfg, now)
    hs = M.hard_session(m, cfg, season, now, ts)
    page = lambda title, key, body, field="closed": shell(title, key, ctx, m.synced_at, body, auto, cu, hosted, field)
    pages = {
        "dashboard.html": page("Today", "home", home(m, cfg, season, now, ts, hs), hs.state),
        "season.html": page("Season", "season", season_page(m, cfg, season, now)),
        "health.html": page("Health", "health", health_page(m, cfg, now)),
    }
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for name, html in pages.items():
        (out / name).write_text(html)
        written.append(out / name)
    return written


def main() -> int:
    ap = argparse.ArgumentParser(description="Render the dashboard pages.")
    ap.add_argument("--cache", type=Path, default=ROOT / "data" / "cache")
    ap.add_argument("--out", type=Path, default=ROOT)
    ap.add_argument("--hosted", action="store_true",
                    help="render the hosted copy: no Sync, no Coach popup or its data, noindex")
    args = ap.parse_args()
    for p in build(args.cache, args.out, hosted=args.hosted):
        print(f"Built {p.name:16s} {p.stat().st_size / 1024:5.0f} KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
