"""coach.py: the prompt asks for what's missing; updates from the plan repo are parsed
strictly and merged into the config as text (comments and layout survive)."""
import contextlib
import io
import json
import re
import tempfile
import tomllib
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import coach
import settings as S

SEASON = """# my plan
[season]
week1_start = 2030-01-07

[[phase]]
name = "Base"
start = 2030-01-07
end = 2030-03-31
run_km = 40

# ---- weeks ----

[[week]]  # Mon 7 Jan
n = 1
run_km = 30               # easy start

[[week]]  # Mon 21 Jan
n = 3
run_km = 50
"""
ATHLETE = """[easy]
hr_cap_bpm = 140

[bike]
max_hours = 3.0
# ftp_w = 250
"""
TODAY = date(2030, 1, 9)            # Wk1


def answer(body: str) -> str:
    return f"Here you go.\n```toml\n{body}\n```\nFLAGS: none\nMISSING: none"


class Coach(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        # one config file, as in real use: settings first, then the season plan
        self.season = self.athlete = root / "config.toml"
        self.season.write_text(ATHLETE + "\n" + SEASON)

    def apply(self, text):
        new, changes = coach.merge(self.season.read_text(), coach.parse(text), "09 Jan 2030")
        self.season.write_text(new)
        return changes

    def test_prompt_lists_the_coming_weeks_and_what_is_missing(self):
        sea, cfg = S.load_season(self.season), S.load_athlete(self.athlete)
        nd = coach.needs(sea, cfg, TODAY)
        self.assertEqual([w.n for w in nd.weeks], [1, 2, 3, 4, 5])
        self.assertTrue(nd.urgent and nd.ftp_missing)
        p = coach.prompt(sea, cfg, TODAY)
        self.assertIn("- Wk1 (Mon 7 Jan): threshold km\n", p)
        self.assertIn("- Wk2 (Mon 14 Jan): threshold km\n", p)       # run km from the phase
        self.assertIn("- bike.ftp_w", p)
        self.assertIn("updates/2030-01-09.toml", p)
        self.assertIn("repo me/plan:", coach.prompt(sea, cfg, TODAY, repo="me/plan"))

    def test_prompt_repeats_no_targets_or_caps(self):
        """The prompt is on the page; plan values stay in the plan repo."""
        self.season.write_text((ATHLETE + "\n" + SEASON).replace("= 140", "= 143").replace("run_km = 30 ", "run_km = 37 "))
        p = coach.prompt(S.load_season(self.season), S.load_athlete(self.season), TODAY)
        self.assertNotIn("143", p)
        self.assertNotIn("37", p)

    def test_existing_week_is_updated_in_place_and_comments_survive(self):
        changes = self.apply(answer("[[week]]\nn = 1\nrun_km = 35\nthreshold = [4, 6]"))
        self.assertEqual(changes, ["Wk1 run_km: 30 → 35", "Wk1 threshold: — → [4, 6]"])
        text = self.season.read_text()
        self.assertIn("# my plan", text)
        self.assertIn("hr_cap_bpm = 140", text)                     # settings untouched
        self.assertIn("# ---- weeks ----", text)
        self.assertEqual(text.count("n = 1\n"), 1)
        sea = S.load_season(self.season)
        self.assertEqual(sea.weeks[1]["run_km"], 35)
        self.assertEqual(sea.targets(date(2030, 1, 7))["threshold"], (4.0, 6.0))

    def test_new_week_goes_in_order(self):
        self.apply(answer("[[week]]\nn = 2\nthreshold = [0, 0]\n\n[[week]]\nn = 9\nrun_km = 60"))
        text = self.season.read_text()
        self.assertLess(text.index("n = 1\n"), text.index("n = 2\n"))
        self.assertLess(text.index("n = 2\n"), text.index("n = 3\n"))
        self.assertLess(text.index("n = 3\n"), text.index("n = 9\n"))
        self.assertIn("[[week]]  # Mon 14 Jan\nn = 2", text)
        weeks = tomllib.loads(text)["week"]
        self.assertEqual([w["n"] for w in weeks], [1, 2, 3, 9])

    def test_ftp_goes_into_the_bike_section(self):
        self.assertEqual(self.apply(answer("[bike]\nftp_w = 251")), ["bike FTP: — → 251 W"])
        cfg = tomllib.loads(self.athlete.read_text())
        self.assertEqual(cfg["bike"], {"max_hours": 3.0, "ftp_w": 251})
        self.assertEqual(self.apply(answer("[bike]\nftp_w = 251")), [])

    def test_bad_values_are_reported_not_guessed(self):
        up = coach.parse(answer("[[week]]\nn = 4\nrun_km = \"about 50\"\nthreshold = [16, 12]\nnote = 1\n"
                                "[[week]]\nn = 5\nrun_km = 45\n[race]\nname = 'x'"))
        self.assertEqual(up.weeks, {5: {"run_km": 45.0}})
        joined = " ".join(up.warnings)
        for bit in ("run_km 'about 50'", "threshold [16, 12]", "ignored 'note'", "[[race]] entries"):
            self.assertIn(bit, joined)

    def test_answers_without_values_are_refused(self):
        for text in ("no block, just prose", answer("[[week]]\nn = 3\n# threshold = MISSING"),
                     answer("[[week]\nn = 3"), answer("x = 1") + answer("y = 2")):
            with self.assertRaises(ValueError, msg=text):
                coach.parse(text)

    def test_sessions_settings_and_races_are_merged(self):
        changes = self.apply(answer(
            '[[session]]\ndate = 2030-01-08\nkind = "speed"\nnote = "planned fast session"\n\n'
            '[[race]]\ndate = 2030-03-01\nname = "Spring 10k"\npriority = "A"\n\n'
            '[threshold]\ncap_tolerance_bpm = 2\n\n[runs]\nthreshold_tolerance = 0.1\n\n'
            '[easy]\nhr_cap_bpm = 142'))
        self.assertIn("easy.hr_cap_bpm: 140 → 142", changes)
        self.assertIn("threshold.cap_tolerance_bpm: — → 2", changes)
        sea, cfg = S.load_season(self.season), S.load_athlete(self.season)
        self.assertEqual((cfg["easy"]["hr_cap_bpm"], cfg["threshold"]["cap_tolerance_bpm"],
                          cfg["runs"]["threshold_tolerance"]), (142, 2, 0.1))
        self.assertEqual(sea.sessions[0].kind, "speed")
        self.assertEqual([r.name for r in sea.races], ["Spring 10k"])
        # the same answer again changes nothing
        self.assertEqual(self.apply(answer('[[session]]\ndate = 2030-01-08\nkind = "speed"\n'
                                           'note = "planned fast session"\n[easy]\nhr_cap_bpm = 142')), [])

    def test_unknown_or_wrong_typed_settings_are_refused(self):
        up = coach.parse(answer('[easy]\nhr_cap_bpm = "high"\nnew_rule = 3\n[app]\nport = 80\n'
                                '[runs]\nthreshold_tolerance = 5\n[[week]]\nn = 2\nrun_km = 40'))
        self.assertEqual(up.settings, {})
        joined = " ".join(up.warnings)
        for bit in ("easy.hr_cap_bpm", "unknown key 'new_rule'", "ignored 'app'", "threshold_tolerance 5"):
            self.assertIn(bit, joined)

    def test_pace_band_and_readiness_rule_from_an_answer(self):
        up = coach.parse(answer('[[session]]\ndate = 2030-01-08\npace = "3:35 - 3:42"\n'
                                '[hard_session]\nred_night_ok_readiness = "moderate"\n'
                                '[runs]\nrun_km_amber_under = 0.15\n[sleep]\namber_hours = 6.5'))
        self.assertEqual(up.sessions[0]["pace"], "3:35-3:42")
        self.assertEqual(up.settings[("hard_session", "red_night_ok_readiness")], "MODERATE")
        self.assertEqual(up.settings[("sleep", "amber_hours")], 6.5)       # hours, not a fraction
        bad = coach.parse(answer('[[session]]\ndate = 2030-01-08\npace = "fast"\n[[week]]\nn = 1\nrun_km = 30\n'
                                 '[hard_session]\nred_night_ok_readiness = "SOMETIMES"'))
        self.assertTrue(any("pace" in w for w in bad.warnings))
        self.assertTrue(any("red_night_ok_readiness" in w for w in bad.warnings))


    def test_interval_sessions_are_listed_without_their_cap(self):
        rep = SimpleNamespace(kind="subt", avg_hr=161.0, cap=159, pace=None)
        s = SimpleNamespace(act=SimpleNamespace(day=TODAY, hours=1.0, avg_hr=150.0), title="Sub-T 5x1k",
                            reps=[rep, rep], kind="subt", hr_above=None, flags=[], status="warn",
                            accepted=False, coach="")
        model = SimpleNamespace(in_range=lambda a, b: [])
        with mock.patch("metrics.classify", lambda acts, m, cfg, season: [s]):
            lines = coach.recent_sessions(model, S.load_athlete(self.season), S.load_season(self.season), TODAY)
        self.assertIn("rep HR 161·161", lines[0])
        self.assertIn("dashboard: AMBER", lines[0])
        self.assertNotIn("159", lines[0])

    def test_entries_that_are_not_tables_are_reported(self):
        up = coach.parse("week = [1, 2]\nsession = ['x']\n[easy]\nhr_cap_bpm = 141")
        self.assertEqual(up.settings, {("easy", "hr_cap_bpm"): 141})
        self.assertEqual(len(up.warnings), 2)


class Replay(unittest.TestCase):
    """The plan repo: config.toml with the files in updates/ merged in, by date."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.plan = Path(self.tmp.name)
        (self.plan / "updates").mkdir()
        (self.plan / "config.toml").write_text(ATHLETE + "\n" + SEASON)

    def update(self, name, body):
        (self.plan / "updates" / name).write_text(body)

    def km(self, n=1):
        text, report = coach.replay(self.plan, date(2030, 2, 1))
        return {w["n"]: w.get("run_km") for w in tomllib.loads(text)["week"]}.get(n), report

    def test_no_updates_gives_the_base_config(self):
        text, report = coach.replay(self.plan, TODAY)
        self.assertEqual(text, ATHLETE + "\n" + SEASON)
        self.assertEqual((report["as_of"], report["updates"], report["last"]), (None, 0, None))

    def test_newest_file_wins_whatever_the_order_on_disk(self):
        for i in (10, 2, 3):
            self.update(f"2030-01-20-{i}.toml", f"[[week]]\nn = 1\nrun_km = {i}")
        self.update("2030-01-20.toml", "[[week]]\nn = 1\nrun_km = 1")
        self.update("2030-01-09.toml", "[[week]]\nn = 1\nrun_km = 99")
        km, report = self.km()
        self.assertEqual(km, 10)                           # -10 comes after -2 and -3
        self.assertEqual(report["last"]["file"], "2030-01-20-10.toml")
        self.assertEqual((report["as_of"], report["updates"]), ("2030-01-20", 5))

    def test_deleting_an_update_undoes_it(self):
        self.update("2030-01-20.toml", "[[week]]\nn = 1\nrun_km = 44")
        self.assertEqual(self.km()[0], 44)
        (self.plan / "updates" / "2030-01-20.toml").unlink()
        self.assertEqual(self.km()[0], 30)

    def test_a_broken_update_is_skipped_and_reported(self):
        self.update("2030-01-10.toml", "[[week]]\nn = 1\nrun_km = 41")
        self.update("2030-01-11.toml", "[[week]\nn = 1")
        km, report = self.km()
        self.assertEqual(km, 41)
        self.assertIn("doesn't parse", report["last"]["problems"][0])
        # a corrected, newer update clears the report
        self.update("2030-01-11-2.toml", "[[week]]\nn = 1\nrun_km = 42")
        km, report = self.km()
        self.assertEqual((km, report["last"]["problems"]), (42, []))

    def test_rejected_values_are_reported_the_rest_is_taken(self):
        self.update("2030-01-10.toml", '[[week]]\nn = 1\nrun_km = 41\n[easy]\nhr_cap_bpm = "high"')
        km, report = self.km()
        self.assertEqual((km, report["last"]["changes"]), (41, 1))
        self.assertIn("easy.hr_cap_bpm", report["last"]["problems"][0])

    def test_names_that_give_no_usable_date_are_reported(self):
        body = "[[week]]\nn = 1\nrun_km = 77"
        for name in ("plan.toml", "2030-13-01.toml", "2031-01-01.toml"):     # none, invalid, future
            self.update(name, body)
        self.update("README.md", "not an update")
        self.update("notes.txt", "not an update")
        km, report = self.km()
        self.assertEqual((km, report["updates"], len(report["misnamed"])), (30, 0, 3))

    def test_markdown_answer_with_one_block_works(self):
        self.update("2030-01-10.md", answer("[[week]]\nn = 1\nrun_km = 41"))
        self.assertEqual(self.km()[0], 41)

    def test_plan_date_falls_back_to_the_stamps_in_the_base(self):
        base = (ATHLETE + "\n" + SEASON).replace("run_km = 50", "run_km = 50  # coach 8 Jan 2030")
        (self.plan / "config.toml").write_text(base)
        self.assertEqual(coach.replay(self.plan, TODAY)[1]["as_of"], "2030-01-08")

    def test_unusable_base_config_raises(self):
        (self.plan / "config.toml").write_text("[easy\n")
        with self.assertRaises(ValueError):
            coach.replay(self.plan, TODAY)
        (self.plan / "config.toml").unlink()
        with self.assertRaises(ValueError):
            coach.replay(self.plan, TODAY)

    def test_command_prints_counts_only(self):
        """Its stdout ends up in a public job log."""
        self.update("2020-01-10.toml", '[[week]]\nn = 1\nrun_km = 41\n[easy]\nhr_cap_bpm = "SECRET"')
        self.update("SECRET.toml", "x = 1")
        private = Path(self.tmp.name) / "private"
        old = S.PRIVATE, coach.REPORT
        S.PRIVATE, coach.REPORT = private, private / "plan-report.json"
        try:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(coach.main(["coach.py", "replay", str(self.plan)]), 0)
            self.assertRegex(out.getvalue(), r"\Aplan ok: 1 updates, 2 problems \(shown on the page\)\n\Z")
            self.assertEqual(S.load_season(private / "config.toml").weeks[1]["run_km"], 41)
            self.assertEqual(json.loads(coach.REPORT.read_text())["last"]["changes"], 1)
            (self.plan / "config.toml").write_text("SECRET = [\n")
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(coach.main(["coach.py", "replay", str(self.plan)]), 1)
            self.assertNotIn("SECRET", out.getvalue())
        finally:
            S.PRIVATE, coach.REPORT = old


class CoachInstructions(unittest.TestCase):
    """docs/plan-repo-readme.md is what the coach follows: it must match the parser."""
    text = (Path(coach.__file__).parent / "docs" / "plan-repo-readme.md").read_text()

    def test_the_example_update_is_accepted_whole(self):
        block = re.search(r"```toml\n(.*?)```", self.text, re.S).group(1)
        up = coach.parse(block)
        self.assertEqual(up.warnings, [])
        self.assertTrue(up.weeks and up.sessions and up.races and up.settings)

    def test_it_lists_exactly_the_sections_an_update_may_change(self):
        part = self.text.split("in these sections:")[1].split("- **Caps")[0]
        self.assertEqual(set(re.findall(r"`\[(\w+)\]`", part)), set(coach.COACH_SECTIONS))


if __name__ == "__main__":
    unittest.main()
