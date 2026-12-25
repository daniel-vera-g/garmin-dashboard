"""What the pages promise a reader (docs/design.md, "Look and layout"): gauges and
check bars agree with the verdicts, one alert per problem, no dead controls on the hosted
copy, nothing loaded from elsewhere. Built from the synthetic season in tests/demo.py.
"""
import re
import tempfile
import unittest
from datetime import datetime, time, timedelta
from pathlib import Path

import build_dashboard as B
import charts as C
import metrics as M
from tests import demo
from tests.fixtures import MON, act, cfg, model, night, readiness, season, subt_session


def zone_of(zones, v):
    return next(st for lo, hi, st in zones if lo <= v < hi)


class Zones(unittest.TestCase):
    """The colours on a gauge are the verdict's own limits, not a second opinion."""

    def test_weekly_band_zones_match_the_verdict(self):
        for green, under, over in ((0.05, 0.15, 0.10), (0.1, 0.0, 0.0), (0.0, 0.25, 0.15)):
            zones = M.band_zones(40, 50, green, under, over)
            for i in range(1, 900):
                v = i / 10 + 0.013                       # off the edges, where rounding decides
                self.assertEqual(zone_of(zones, v), M.band_verdict(v, 40, 50, green, under, over, True),
                                 (v, green, under, over))

    def test_zones_cover_the_scale_without_gaps(self):
        for zones in (M.band_zones(40, 50, 0.05, 0.15, 0.1), M.band_zones(0, 0, 0.05, 0.15, 0.1),
                      M.cap_zones(3, "warn"), M.range_zones(0.8, 1.3), M.READINESS_ZONES):
            self.assertEqual(zones[0][0], 0)
            for a, b in zip(zones, zones[1:]):
                self.assertEqual(a[1], b[0])

    def test_judged_zone_lights_up_and_a_week_in_progress_stays_quiet(self):
        zones = M.band_zones(50, 50, 0.05, 0.15, 0.10)
        self.assertIn("z-act on", C.gauge(20, zones, 0, 65, status="act"))
        self.assertNotIn(" on\"", C.gauge(20, zones, 0, 65, status="neutral"))

    def test_gauge_keeps_values_beyond_the_scale_on_the_track(self):
        for v in (-5, 500):
            left = float(re.search(r'needle" style="left:([\d.]+)%', C.gauge(v, M.cap_zones(3, "warn"), 0, 5))[1])
            self.assertTrue(0 <= left <= 100, left)


class CheckBars(unittest.TestCase):
    """Each check of the hard-session gate is a bar that is full once it passes."""

    def gate(self, hours_later, *acts):
        now = datetime.combine(MON + timedelta(days=2), time(8)) + timedelta(hours=hours_later)
        nights = [night(MON + timedelta(days=i), "22:30", hours=8, score=85) for i in range(-3, 6)]
        m = model(*acts, nights=nights, readiness=readiness(now.date(), level="HIGH", score=80, recovery_h=2))
        return M.hard_session(m, cfg(), season(), now)

    def test_a_bar_is_full_only_when_its_check_passes(self):
        for h in (0, 6, 24, 60):
            for c in self.gate(h, subt_session(1, [172, 173])).checks:
                self.assertEqual(c.state == "ok", c.progress == 1.0, (h, c))

    def test_a_waiting_bar_fills_up(self):
        bar = lambda h: next(c for c in self.gate(h, subt_session(1, [172])).checks if "over-cap" in c.label).progress
        self.assertLess(0, bar(0))
        self.assertLess(bar(0), bar(10))
        self.assertLess(bar(10), 1)

    def test_no_data_is_not_a_position(self):
        m = model(nights=[])
        checks = M.hard_session(m, cfg(), season(), datetime.combine(MON, time(8))).checks
        for c in checks:
            self.assertEqual(c.state == "nodata", c.progress is None, c)


class GroupedAlerts(unittest.TestCase):
    def rows(self):
        a = lambda lvl, what, do, key: M.Alert(lvl, what, do, key, *M._split(what))
        return [a("warn", "Easy run drifting Mon — 7% above 140", "slow down", "easy"),
                a("act", "Easy-run HR leak Tue — avg 150", "ease off", "easy"),
                a("act", "Easy-run HR leak Wed — avg 152", "ease off", "easy"),
                M.Alert("act", "Bike is displacing running", "ride less", "run_share")]

    def test_a_repeated_problem_is_one_entry_with_every_day(self):
        groups = M.group_alerts(self.rows())
        self.assertEqual([(g.level, g.title, len(g.items)) for g in groups],
                         [("act", "Easy-run HR leak", 2), ("act", "Bike is displacing running", 1),
                          ("warn", "Easy run drifting", 1)])
        self.assertEqual(groups[0].action, "ease off")

    def test_nothing_is_lost_in_grouping(self):
        rows = self.rows()
        self.assertCountEqual([a.what for g in M.group_alerts(rows) for a in g.items], [a.what for a in rows])

    def test_different_actions_are_shown_per_item(self):
        rows = self.rows()[1:3]
        rows[1].action = "walk the hills"
        self.assertEqual(M.group_alerts(rows)[0].action, "")
        html = B.attention(rows)
        self.assertIn("ease off", html)
        self.assertIn("walk the hills", html)

    def test_viewed_marks_survive_a_rebuild_but_not_a_new_occurrence(self):
        first = B.alert_id(M.group_alerts(self.rows())[0])
        self.assertEqual(first, B.alert_id(M.group_alerts(self.rows())[0]))
        more = self.rows() + [M.Alert("act", "Easy-run HR leak Thu — avg 149", "ease off", "easy",
                                      "Easy-run HR leak", "Thu — avg 149")]
        self.assertNotEqual(first, B.alert_id(M.group_alerts(more)[0]))


class Pages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        out = Path(cls.tmp.name)
        cls.cache, cls.config = demo.make(out)
        build = lambda name, **kw: {p.name: p.read_text() for p in
                                    B.build(cls.cache, out / name, config=cls.config, now=demo.NOW, **kw)}
        cls.local, cls.hosted = build("local"), build("hosted", hosted=True)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_pages_load_nothing_from_elsewhere(self):
        """One file per page: no CDN, font, script or image request."""
        for name, html in {**self.local, **{f"hosted {k}": v for k, v in self.hosted.items()}}.items():
            self.assertIsNone(re.search(r'<(?:script|img|iframe|source)[^>]*\bsrc=|<link[^>]*rel="?stylesheet|@import|url\(\s*["\']?(?!data:)',
                                        html), name)
            for url in set(re.findall(r'https?://[^\s"\'<>)]+', html)):
                self.assertRegex(url, r"^(https://connect\.garmin\.com/|http://www\.w3\.org/2000/svg)", name)

    def test_every_page_says_how_old_its_data_is(self):
        for name, html in {**self.local, **self.hosted}.items():
            stamp = re.search(r'<time id="syncedat" data-at="\d+"[^>]*>Data as of (.+?)</time>', html)
            self.assertIsNotNone(stamp, name)
            self.assertRegex(stamp[1].replace("&nbsp;", " "), r"^\w{3} \d\d \w{3}, \d\d:\d\d$")

    def test_hosted_copy_has_no_dead_controls(self):
        for name, html in self.hosted.items():
            buttons = re.findall(r"<button[^>]*>", html)
            self.assertTrue(all('class="al-v"' in b for b in buttons), f"{name}: {buttons}")
        self.assertIn('id="syncbtn"', self.local["dashboard.html"])

    def test_first_things_first(self):
        """Readiness, the week, what needs attention; the details come after."""
        html = self.local["dashboard.html"]
        order = [html.index(s) for s in ("Hard session today", "km to go", "Needs attention", "All targets",
                                         "Sessions this week")]
        self.assertEqual(order, sorted(order))

    def test_season_shows_plan_done_and_races(self):
        html = self.local["season.html"]
        weeks = len(re.findall(r'<div class="wk[ "]', html))
        self.assertEqual(weeks, 37)                                     # 7 Jan to 22 Sep
        self.assertEqual(html.count('class="wk now'), 1)
        self.assertEqual(len(re.findall(r'<span class="flag', html)), 5)

    def test_a_coloured_check_says_in_words_what_is_wrong(self):
        """Colour is never the only sign: each of the five checks has its value next to it."""
        checks = re.findall(r'<li class="chk c-(\w+)[^>]*>(.*?)</li>', self.local["dashboard.html"], re.S)
        self.assertEqual(len(checks), 5)
        for status, body in checks:
            self.assertRegex(body, r'class="c-v"[^>]*>(?:<span class="vh">[^<]+</span>)?[^<]+<', status)

    def test_no_icons(self):
        """Owner's choice: colour and plain words, no marks to look up."""
        for name, html in self.local.items():
            self.assertNotRegex(html, r'class="(?:ic|moon)\b', name)

    def test_names_from_garmin_and_the_plan_are_escaped(self):
        bad = '<img src=x onerror="alert(1)">'
        m = model(act(day=0, name=bad), act(day=1, name=bad, minutes=90, km=16))
        import settings as S
        sea = season(races=[S.Race(MON + timedelta(days=20), bad, bad[:12], "A")])
        now = datetime.combine(MON + timedelta(days=2), time(12))
        for html in (B.home(m, cfg(), sea, now), B.season_page(m, cfg(), sea, now)):
            self.assertNotIn("<img", html)

    def test_open_is_green_and_closed_is_red(self):
        with tempfile.TemporaryDirectory() as d:
            cache, conf = demo.make(Path(d), open_gate=True)
            page = B.build(cache, Path(d) / "o", config=conf, now=demo.NOW)[0].read_text()
        self.assertIn('data-gate="open"', page)
        self.assertRegex(page, r'<h1 class="c-good">Open')
        self.assertIn('data-gate="closed"', self.local["dashboard.html"])
        self.assertRegex(self.local["dashboard.html"], r'<h1 class="c-act">Closed')

    def test_an_empty_cache_still_builds(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "cache").mkdir()
            pages = B.build(Path(d) / "cache", Path(d) / "o", config=B.ROOT / "config.example.toml", now=demo.NOW)
            self.assertEqual(len(pages), 3)
            self.assertIn("Never synced", pages[0].read_text())


if __name__ == "__main__":
    unittest.main()
