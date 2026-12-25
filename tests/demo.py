"""A synthetic season to look at: a made-up runner, plan and cache.

    python -m tests.demo OUT_DIR [--open]

Writes OUT_DIR/cache, OUT_DIR/config.toml and the built pages. Used for screenshots
and for checking the layout; nothing in it is anybody's data. --open makes last night
a good one, so the hard-session gate is open.
"""
from __future__ import annotations

import argparse
import json
import math
import random
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

WEEK1 = date(2030, 1, 7)
NOW = datetime(2030, 5, 17, 18, 40)        # a Friday evening, week 19
ROOT = Path(__file__).resolve().parent.parent

PLAN = """
[season]
week1_start = 2030-01-07
phase_short = { recovery = "Rec", taper = "Tpr" }

[[race]]
date = 2030-03-10
name = "Spring 10k"
short = "10k"
priority = "B"

[[race]]
date = 2030-04-21
name = "River Half Marathon"
short = "Half"
priority = "A"

[[race]]
date = 2030-06-16
name = "Midsummer 15k"
short = "15k"
priority = "B"

[[race]]
date = 2030-08-04
name = "Harbour 10k (maybe)"
short = "10k"
priority = "C"

[[race]]
date = 2030-09-22
name = "Lakeside Marathon"
short = "Lakeside"
priority = "A"

[[phase]]
name = "Base"
start = 2030-01-07
end = 2030-02-24
run_km = 45
threshold = [4, 8]

[[phase]]
name = "Half marathon build"
start = 2030-02-25
end = 2030-04-14
run_km = 58
threshold = [10, 14]

[[phase]]
name = "Taper"
start = 2030-04-15
end = 2030-04-21
run_km = 38
threshold = [4, 4]

[[phase]]
name = "Recovery"
start = 2030-04-22
end = 2030-05-05
run_km = 30
recovery = true

[[phase]]
name = "Speed"
start = 2030-05-06
end = 2030-06-16
run_km = 60
threshold = [8, 12]

[[phase]]
name = "Marathon build"
start = 2030-06-17
end = 2030-09-01
run_km = 72
threshold = [12, 16]

[[phase]]
name = "Taper"
start = 2030-09-02
end = 2030-09-22
run_km = 48
threshold = [6, 8]
"""
OVERRIDES = {6: 32, 11: 45, 23: 48, 26: 58, 27: 66, 30: 55, 34: 58, 36: 40, 37: 30}

SETTINGS = {
    "run_km_amber_under = 0.0": "run_km_amber_under = 0.25", "run_km_amber_over = 0.0": "run_km_amber_over = 0.20",
    "threshold_amber_under = 0.0": "threshold_amber_under = 0.25", "threshold_amber_over = 0.0": "threshold_amber_over = 0.25",
    "cap_tolerance_long_bpm = 0": "cap_tolerance_long_bpm = 3",
    "share_green = 0.0": "share_green = 0.05",
}


def write(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj))


def ms(dt: datetime) -> int:
    return int(dt.replace(tzinfo=timezone.utc).timestamp() * 1000)


def config(out: Path) -> Path:
    text = (ROOT / "config.example.toml").read_text().split("[season]")[0]
    for a, b in SETTINGS.items():
        assert a in text, a
        text = text.replace(a, b, 1)
    weeks = "".join(f"\n[[week]]\nn = {n}\nrun_km = {km}\n" for n, km in OVERRIDES.items())
    path = out / "config.toml"
    path.write_text(text + PLAN + weeks)
    return path


class Season:
    def __init__(self, cache: Path, open_gate: bool):
        self.cache, self.open_gate = cache, open_gate
        self.rnd = random.Random(7)
        self.acts: dict[str, dict] = {}
        self.n = 5000

    def add(self, day: date, hour: float, kind: str, km: float, minutes: float, hr: float, name: str,
            elev: float = 0.0, event: str = "uncategorized", reps: list[tuple[float, float, float]] | None = None,
            temp_f: float = 52) -> None:
        self.n += 1
        aid = str(self.n)
        start = datetime.combine(day, time(int(hour), int(hour % 1 * 60)))
        self.acts[aid] = {
            "id": self.n, "name": name, "type": kind, "event": event, "start_local": f"{start}",
            "start_gmt": f"{start}", "distance_m": km * 1000, "duration_s": minutes * 60,
            "elapsed_s": minutes * 60 + 40, "avg_hr": round(hr), "max_hr": round(hr + 14),
            "elev_gain_m": elev, "avg_power": None,
            "intervals": ["INTERVAL_ACTIVE", "INTERVAL_COOLDOWN", "INTERVAL_WARMUP"] if reps else ["INTERVAL_ACTIVE"]}
        folder = self.cache / "activity" / aid
        if reps:
            rows, t = [], start
            for intensity, dist, pace, rep_hr in ([("WARMUP", 3000, 330, 128)]
                                                  + [x for d, p, h in reps for x in
                                                     (("ACTIVE", d, p, h), ("REST", 200, 400, 140))]
                                                  + [("COOLDOWN", 2000, 340, 130)]):
                secs = dist / 1000 * pace
                rows.append({"n": len(rows) + 1, "start_gmt": f"{t}", "distance_m": dist, "duration_s": secs,
                             "avg_hr": rep_hr, "max_hr": rep_hr + 4, "avg_speed": dist / secs, "intensity": intensity})
                t += timedelta(seconds=secs)
            write(folder / "intervals.json", rows)
        elif kind in ("running", "road_biking") and (NOW.date() - day).days < 91:
            step, n = 15, int(minutes * 4)
            speed = km * 1000 / (minutes * 60)
            series = {"t": [i * step for i in range(n)], "hr": [], "v": []}
            for i in range(n):
                drift = min(i / n * 8, 8) - 4
                h = hr + drift + 3 * math.sin(i / 9) + self.rnd.uniform(-1.5, 1.5) - (12 if i < 12 else 0)
                series["hr"].append(round(h))
                series["v"].append(round(speed * (1 + (h - hr) / 400), 3))
            write(folder / "series.json", series)
        if kind == "running":
            write(folder / "weather.json", {"temp_raw": temp_f, "dew_point_raw": temp_f - 12, "humidity": 60})

    def week(self, n: int, target: float, quality: bool) -> None:
        mon, r = WEEK1 + timedelta(weeks=n - 1), self.rnd
        done = r.uniform(0.9, 1.06) if n not in (5, 13) else 0.68
        km = target * done
        temp = 40 + n * 1.1
        long_km = km * 0.3
        fit = n * 0.55                                   # easy pace improves a little over the season
        left = km - long_km
        if quality:
            k = 4 + n % 3
            reps = [(1600, 250 - fit * 0.8 + r.uniform(-2, 2), 159 + i * 0.9 + r.uniform(-2, 2)) for i in range(k)]
            if n in (12, 18):
                reps[-1] = (1600, 246, 171)
            dist = 5 + k * 1.8
            self.add(mon + timedelta(days=1), 18, "running", dist, dist * 5.1, 150, "Threshold", reps=reps)
            left -= dist
        easy = max(left, 12)
        for d, share in ((0, 0.24), (2, 0.28), (3, 0.24), (4, 0.24)):
            pace = 5.55 - fit / 60 * 1.4 + r.uniform(-0.08, 0.08)
            self.add(mon + timedelta(days=d), 7, "running", easy * share, easy * share * pace,
                     r.uniform(131, 137), "Easy run", elev=easy * share * 3, temp_f=temp)
        self.add(mon + timedelta(days=6), 9, "running", long_km, long_km * 5.35, r.uniform(134, 141),
                 "Long run", elev=long_km * 4, temp_f=temp)
        self.add(mon + timedelta(days=3), 18, "strength_training", 0, 45, 98, "Gym")
        if n % 2:
            self.add(mon + timedelta(days=5), 10, "road_biking", 48, 105, 118, "Ride", elev=260)

    def build(self) -> None:
        plan = {**{n: 45 for n in range(1, 8)}, **{n: 58 for n in range(8, 15)}, 15: 38, 16: 30, 17: 30, 18: 60, **OVERRIDES}
        for n in range(1, 19):
            self.week(n, plan[n], quality=n >= 4 and n not in (15, 16, 17))
        for day, km, minutes, name in ((date(2030, 3, 10), 10, 39.2, "Spring 10k"),
                                       (date(2030, 4, 21), 21.1, 86.5, "River Half Marathon")):
            for k in [k for k, a in self.acts.items() if a["start_local"][:10] == str(day)]:
                del self.acts[k]
            self.add(day, 10, "running", km, minutes, 168, name, event="race")
        # this week, up to Friday evening
        mon = NOW.date() - timedelta(days=NOW.weekday())
        self.add(mon, 7, "running", 8.2, 45, 134, "Easy run", elev=20, temp_f=57)
        self.add(mon + timedelta(days=1), 18, "running", 14, 72, 150, "Threshold",
                 reps=[(1600, 243, 160), (1600, 242, 163), (1600, 240, 166), (1600, 238, 170), (1600, 241, 164)])
        self.add(mon + timedelta(days=2), 7, "running", 7.1, 38, 147, "Easy run", elev=30, temp_f=60)
        self.add(mon + timedelta(days=2), 18, "strength_training", 0, 50, 101, "Gym")
        self.add(mon + timedelta(days=3), 7, "running", 9.4, 51, 135, "Easy run", elev=25, temp_f=58)
        self.add(mon + timedelta(days=4), 16, "road_biking", 41, 92, 121, "Ride", elev=210)
        write(self.cache / "activities.json", self.acts)
        self.body()

    def body(self) -> None:
        r, today = self.rnd, NOW.date()
        sleep, hrv, week_hrv = {}, {}, []
        for i in range(119, -1, -1):
            d = today - timedelta(days=i)
            tired = max(0.0, math.sin((d.toordinal() % 28) / 28 * math.pi) - 0.45)
            late = r.gauss(22, 24) + (35 if d.weekday() in (5, 6) else 0) + (30 if i < 6 else 0)
            hours = min(max(r.gauss(7.25, 0.55) - tired * 0.9, 4.9), 8.8)
            if i == 0:
                late, hours = (8, 7.6) if self.open_gate else (74, 6.1)
            if i == 1:
                late, hours = 12, 7.3
            if i == 41:
                continue                                  # the watch was off
            bed = datetime.combine(d - timedelta(days=1), time(22, 40)) + timedelta(minutes=round(late))
            total = hours * 3600
            score = min(max(round(hours * 10.2 + r.uniform(-4, 6) - tired * 6), 38), 96)
            if i <= 1:
                score = 82 if (i or self.open_gate) else 61
            deep, rem, awake = total * r.uniform(.15, .21), total * r.uniform(.18, .25), r.uniform(900, 2700)
            sleep[str(d)] = {
                "totalSleepTimeInSeconds": round(total), "sleepScore": score, "sleepNeed": 460 + round(tired * 40),
                "restingHeartRate": round(46 + tired * 6 + (2.5 if i < 5 else 0) + r.uniform(-1.4, 1.4)),
                "deepTime": round(deep), "remTime": round(rem), "lightTime": round(total - deep - rem),
                "awakeTime": round(awake), "localSleepStartTimeInMillis": ms(bed),
                "localSleepEndTimeInMillis": ms(bed + timedelta(seconds=total + awake))}
            night = 62 - tired * 15 - (6 if i < 6 else 0) + r.gauss(0, 4)
            week_hrv = (week_hrv + [night])[-7:]
            avg = sum(week_hrv) / len(week_hrv)
            hrv[str(d)] = {"last_night": round(night), "weekly_avg": round(avg), "base_low": 54, "base_high": 68,
                           "status": "BALANCED" if avg >= 54 else "UNBALANCED"}
        write(self.cache / "sleep.json", sleep)
        write(self.cache / "hrv.json", hrv)
        for i in range(90, -1, -1):
            d = today - timedelta(days=i)
            ratio = 1.05 + 0.22 * math.sin(i / 11) + r.uniform(-.03, .03)
            write(self.cache / "load" / f"{d}.json", {"date": str(d), "acute": round(620 * ratio), "chronic": 620})
        good = self.open_gate
        reading = {"calendarDate": str(today), "timestampLocal": f"{today}T18:05:00", "level": "HIGH" if good else "LOW",
                   "score": 78 if good else 41, "recoveryTime": 60 * (9 if good else 33),
                   "sleepHistoryFactorPercent": 84 if good else 58,
                   "sleepHistoryFactorFeedback": "GOOD" if good else "MODERATE",
                   "hrvWeeklyAverage": 60 if good else hrv[str(today)]["weekly_avg"]}
        write(self.cache / "readiness_now" / f"{today}.json", reading)
        write(self.cache / "lactate.json", {
            "speed_raw": [{"date": str(WEEK1 + timedelta(weeks=w)), "value": round(100 / (252 - w * 0.75), 5)}
                          for w in range(0, 19, 3)], "power_w": []})
        write(self.cache / "meta.json", {"synced_at": NOW.replace(minute=12).isoformat(), "failed_calls": 0})


def make(out: Path, open_gate: bool = False) -> tuple[Path, Path]:
    """The cache and the config; returns both paths."""
    cache = out / "cache"
    cache.mkdir(parents=True, exist_ok=True)
    Season(cache, open_gate).build()
    return cache, config(out)


def main() -> int:
    import build_dashboard as B
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("out", type=Path)
    ap.add_argument("--open", action="store_true", help="a day on which a hard session is fine")
    args = ap.parse_args()
    cache, conf = make(args.out, args.open)
    for p in B.build(cache, args.out, config=conf, now=NOW, repo="me/training-plan",
                     report={"as_of": "2030-05-13", "updates": 3, "misnamed": [],
                             "last": {"date": "2030-05-13", "changes": 4, "problems": []}}):
        print(p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
