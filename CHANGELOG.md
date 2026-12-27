# Changelog

All notable changes, newest first. Versions follow [semantic versioning](https://semver.org):
**major** = a change that needs action (config format, removed feature), **minor** = new
features, **patch** = fixes. The running version is shown at the bottom of each page.
How to release: [docs/releasing.md](docs/releasing.md).

## [2.4.0] - 2026-12-27

### Added
- **A range around the easy-run and long-run HR caps**: `cap_tolerance_bpm` in `[easy]` and
  `[long_run]`. An average up to cap + tolerance is amber instead of red, and time above the
  easy cap counts from there. Off (0) until your config or a coach update sets it.
- Season: how many weeks into the season you are.
- A coach's `[[session]]` entry of the last two weeks that fits no session is now reported
  under "Not taken over". Before, it was dropped without a word.

### Changed
- Easy runs say "55% of the time above 140" instead of "55% above 140".
- Season: "97% of the plan run so far" is now "97% of the planned km done in finished weeks".
  It never meant how far through the plan you are.

### Fixed
- A session marked as a race or test was ignored when the day also had a warm-up or cool-down
  run. The mark now goes to the day's fastest run.

## [2.3.0] - 2026-12-26

### Changed
- **Refreshes every 2 hours no longer depend on GitHub's schedule**, which ran 1 of about 40
  tries on its first day. Each run of `refresh.yml` now waits an hour and starts the next one,
  using the wait timer of a GitHub environment. The schedules stay as backups.
- If you host this yourself: create the environment `refresh-timer` once
  ([docs/hosting.md](docs/hosting.md), setup step 5).

## [2.2.1] - 2026-12-26

### Fixed
- The job has its own schedule again, every 6 hours, as a backup. Since 2.2.0 it relied on
  the starter alone, and GitHub can take hours to begin running a new schedule.

## [2.2.0] - 2026-12-26

### Changed
- **Shorter gaps between refreshes.** GitHub drops some scheduled runs, which left the page
  more than 7 hours old. A small starter (`refresh.yml`) now tries every 15 minutes and starts a
  refresh when the last one is about 2 hours old.
- A failed refresh is still reported by GitHub's mail, through the starter.

## [2.1.1] - 2026-12-25

### Fixed
- The 3-hourly refresh would have stopped after 60 days without a change to this repo, a
  GitHub rule for public repos. Every run now renews the schedule, in a separate job that
  has no access to any secret.

## [2.1.0] - 2026-12-25

New look and layout for an at-a-glance overview (#4). No config change, no new Garmin
data, and every verdict is computed as before.

### Added
- **Today** opens with the answer to "can I go hard today": green when open, red when
  closed, with the earliest opening time. The five checks next to it show a
  short value in green, amber or red, so you see which one blocks and why.
- **This week as a strip**, Monday to Sunday: a bar per session in the colour of its
  verdict, the kind of session and the running km. The line above says what's left of
  the running target.
- **Limits drawn as green / amber / red stretches** next to each number instead of text.
  Tap a line for the rule behind it and the value at the same point last week.
- **Season**: the whole season in one picture that fits a phone - plan and running done
  per week, phases, races as flags - plus every phase with its weeks.
- **Health**: six signals over 90 days as 7-day averages against what's normal, with a
  summary of which ones are off.
- The header says **how old the data is** ("Data as of Fri 17 May, 18:12 (3 h ago)").
- `python -m tests.demo OUT_DIR`: the pages with a made-up season, for screenshots and
  layout work.

### Changed
- **Alerts are grouped by problem**: the same problem on several days is one entry with
  one action. *Act now* is always open. Alerts already marked as viewed show up once more,
  because the entries changed.
- Black ground in dark mode, white in light. Green, amber and red mean the same
  everywhere; status marks and icons are gone, a plain word says it instead.
- Alert texts are plainer ("Easy run too hard").
- The groups under *All targets* are closed and name what's off.
- On phones the pages sit in a bar at the bottom; controls are at least 40 px high.
- Bedtime, sleep score and load ratio trends moved from the first page to Health. The
  version and the plan's date moved from the header to the bottom of the page.
- Styles and scripts live in `assets/` and are written into each page at build time; the
  pages still load nothing from elsewhere.

## [2.0.1] - 2026-12-25

### Fixed
- A coach update that marks a session as sub-T (`kind = "subt"`) was ignored when the reps
  looked too slow or too fast, for example on a treadmill. Every recorded interval now
  counts and is judged against the HR cap. A run without recorded intervals says so.

### Changed
- `./run.sh plan` gives its clone of the plan repo this repo's git author.
- The plan repo's README template explains that `run_km` includes races.

## [2.0.0] - 2026-12-25

The dashboard is online only, and the training plan lives in its own private repo that the
coach can write to, also from a phone.

### Changed
- **Needs action:** the config moves to a private "plan repo". Run `./run.sh setup-plan`
  once; it creates the repo from `private/config.toml` and gives the job read-only access.
  The secret `DASHBOARD_CONFIG_TOML` is no longer used.
- **Coach updates** are small files in the plan repo's `updates/` folder. Every run applies
  them on top of the config, newest last; deleting a file undoes it. No upload, no pasting.
- The **Coach** popup is now on the hosted page: missing targets, how the last update went,
  and a prompt that repeats no targets or caps.
- `./run.sh login` also uploads the Garmin tokens (before: `hosted-secrets`).

### Added
- The header shows which date the plan is from. Values an update couldn't change appear as
  an alert and in the Coach popup.
- `./run.sh plan` and `./run.sh preview` for development.

### Removed
- The local dashboard: `serve.py`, the Sync button, the login service (`install`,
  `uninstall`, `status`), pasting answers into the page, and the config keys `[app] host`,
  `port` and `auto_sync_hours`. Before updating, run `./run.sh uninstall` once.
- `build_dashboard.py --hosted`: every build is the hosted one.

### Fixed
- The job no longer prints a traceback, which could quote config values, when a build fails.

## [1.3.1] - 2026-12-25

### Fixed
- Hosted copy: the bare address (`https://<host>/`) now redirects to the dashboard;
  the build writes `dashboard.html`, not `index.html`, so `/` showed the old placeholder.

## [1.3.0] - 2026-12-25

### Added
- **Optional hosted copy** behind a login, refreshed while the Mac is off: scheduled
  GitHub Actions sync + build, deployed to Cloudflare Pages behind Cloudflare Access
  (GitHub login). Off unless `HOSTED_ENABLED` is set. The Garmin cache
  is kept encrypted between runs, logs show only pass/fail, nothing is published on
  GitHub. See [docs/hosting.md](docs/hosting.md).
- `build_dashboard.py --hosted`: pages without Sync, without the Coach popup and its
  data, with `noindex`.
- `./run.sh hosted-secrets`: uploads config, Garmin tokens (from the configured
  tokenstore) and a cache key.
- `garmin_sync.py` exits with 3 for a failed Garmin login and 4 when no data came
  back, so failures can be told apart without printing the output.

## [1.2.0] - 2026-10-17

### Added
- **Three-level bands (green / amber / red)** - amber counts as done, red doesn't:
  - rep caps per rep length (`cap_tolerance_long_bpm`, `cap_tolerance_short_bpm`): reps
    up to cap + tolerance are amber and count as threshold km; only red reps are over cap;
  - weekly run km and threshold km: green ± `*_tolerance`, amber down to
    `-*_amber_under` / up to `+*_amber_over`, red beyond;
  - easy runs: time above the cap amber from `share_green`, red from `max_share_above`;
  - sleep: amber nights (`amber_score`, `amber_hours`) and `ok_nights_target`.
- **Pre-quality gate**: both nights at least amber pass; one red night passes when
  readiness is at least `red_night_ok_readiness`.
- **Speed sessions judged on pace**: a `[[session]]` can carry `pace = "m:ss-m:ss"`;
  reps outside the band (± `speed.pace_tolerance_s`) are amber / red, with an alert.
- The coach prompt lists **every** session of the last two weeks and the **exact key
  names** for all bands.

### Changed
- A long run over its HR cap is red (was amber).
- "Cap breached" alerts name only the red reps; reps inside the tolerance are listed
  separately.

### Fixed
- **Reps merged by the workout steps**: an extra rep run inside one workout step was
  read as one long rep. Structured runs now also fetch the watch's laps, and a step
  holding several laps is split into reps and recoveries by pace. Run a sync to fetch
  the laps for older runs.

## [1.1.0] - 2026-10-16

### Added
- **Mark alerts as viewed**: a ✓ on each alert moves it below the others and out of the
  counts. Remembered per browser; an alert whose wording changes comes back as new.
- **Session verdicts from the coach**: `[[session]]` entries in the config (or a coach
  answer) reclassify a session (e.g. a planned fast session → `speed`) and/or accept its
  verdict, with a note shown in the session list. A reclassified or accepted hard session
  still starts the 48 h rest window.
- **Tolerances**: `threshold.cap_tolerance_bpm` (reps just over the cap count as within,
  shown amber with a "near the cap" alert) and `runs.threshold_tolerance` (± around the
  threshold-km band).
- **Coach prompt asks for everything**: weekly targets, the dashboard's reading of the
  last two weeks' sessions (with the reason for each verdict), all caps, rules and
  tolerances with current values, races ahead, and anything else relevant.
- **Coach answers update more**: `[[session]]`, `[[race]]` and any coach-set setting
  (caps, tolerances, sleep, HRV band, alert texts …), each type- and range-checked. The
  coach's notes are shown before applying and archived with the answer.
- Version shown in the header; this changelog.

### Fixed
- A JavaScript syntax error in a page script now fails the tests (node check).

## [1.0.0] - 2026-10-16

First public release: incremental whitelisted Garmin sync; training metrics (threshold
km within the HR cap, hard-session gate, weekly targets, easy-run discipline, bike rules,
sleep, load); home, season and health pages on localhost; Coach popup for plan values;
one gitignored config file for every personal value.
