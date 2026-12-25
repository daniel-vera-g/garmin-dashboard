# TODO

Generic open work is tracked as **GitHub issues**:
https://github.com/daniel-vera-g/garmin-dashboard/issues

Personal open items (plan values still to come from the coach, decisions about one
season) live in the gitignored `private/notes/open-items.md`.

Each item should come with a regression test or a reproducible check before it is
closed. Close it from the commit or PR (`Fixes #N`) and note it in `CHANGELOG.md`.

| Area | Issue |
|---|---|
| Feature | #5 Execution rate: planned vs done workouts |
| UI | Check the target ranges on the bars: how far under or over still counts as green or amber, and whether that is easy to see (no issue yet) |
| Data quality | #6 Detect quality sessions run with manual laps |
| Data quality | #7 Re-try empty activity details fetched while Garmin is still processing |
| Data quality | #8 Pace-at-HR trend: temperature correction instead of excluding warm runs |
| Hosted | #9 Warn before hosted credentials expire (the data age is shown since v2.1.0) |
| Maintenance | #10 Keep pinned dependencies current (Dependabot) |

## Done

The full review backlog (two code reviews, Oct 2026) is closed; see
[docs/design.md](docs/design.md) for the resulting rules.
