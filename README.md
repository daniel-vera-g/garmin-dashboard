# Training dashboard

A personal training dashboard built from Garmin Connect data. Three static pages,
built by a scheduled GitHub Actions job and served behind a login, so it works from any
device:

- **Today** - is a hard session OK, how is the week going, what needs attention
- **Season** - countdown, every week planned vs run, phases and races
- **Health** - HRV, resting HR, sleep and load as trends against what's normal for you

![The dashboard on a phone: hard session closed, open (light mode), the season, health](docs/screenshots/phones.png)

*Made-up data (`python -m tests.demo`).*

Day to day use and how to read the numbers: **[HOWTO.md](HOWTO.md)**. This file is the reference.

## Setup

1. Sign in with your Garmin account in your own terminal (email, password, MFA code).
   Only the resulting OAuth tokens are kept, in `~/.garminconnect` and as a secret of this
   repo:

   ```bash
   ./run.sh login
   ```
2. Fill in your own values. `private/` is gitignored:

   ```bash
   mkdir -p private && cp config.example.toml private/config.toml
   ```
3. Create the private repo that holds them, and connect your coach:
   [docs/coach-updates.md](docs/coach-updates.md)

   ```bash
   ./run.sh setup-plan
   ```
4. Set up Cloudflare and switch the job on: [docs/hosting.md](docs/hosting.md). The first
   run backfills 13 weeks (about 250 API calls, 3-4 minutes); later ones take about a
   minute.

## Commands

| Command | What it does |
|---|---|
| `./run.sh login` | Sign in to Garmin and hand the tokens to the job |
| `./run.sh setup-plan` | Once: create the private plan repo and the job's read-only key |
| `./run.sh plan` | Fetch the plan repo and rebuild `private/config.toml` from it |
| `./run.sh preview` | Development: plan, sync, build, and open the pages from disk |
| `./run.sh test` | Run the test suite |

## Configuration

One file, **`config.toml` in your private plan repo**, holds every personal value: every
threshold the metrics use (HR caps, bike limits, sleep targets, HRV band, ACWR band,
hard-session timings, gym targets, FTP), the alert texts, and the season plan (week
numbering, races, phases, weekly targets). `config.example.toml` documents each key;
[docs/configuration.md](docs/configuration.md) gives the overview. Changes to the plan
arrive as small files in the same repo, usually written by the coach.

## Data and privacy

- A GitHub Actions job builds the pages; Cloudflare Access asks for a GitHub login before
  serving any of them. What is stored where, and who can read it:
  [docs/hosting.md](docs/hosting.md).
- `garmin_sync.py` writes **only whitelisted fields** to `data/cache/`. Garmin's
  training-status label, VO2 max, race predictor, body battery, performance
  condition, LT heart rate and FTP never reach disk.
- `tests/test_guard.py` builds every page from a cache seeded with all of those and
  fails if any label or value becomes visible, tooltips included.
- `data/` and `private/` (generated config, plan repo clone, notes) are gitignored. The repo itself holds no personal values; a test checks tracked files
  against the local config.

## Garmin quirks handled

| Quirk | Handling |
|---|---|
| Lactate-threshold speed arrives as m/s ÷ 10 | multiplied by 10 in `model.py` |
| Station weather is Fahrenheit with no unit field | converted; flagged if the dew point exceeds the temperature |
| Watch "Intervals" runs label every lap `INTERVAL` | reps read from typed splits, not lap DTOs |
| Lap-button artefacts (a 27 m "rep") | ACTIVE laps under 100 m or 30 s ignored |
| Lap timestamps are GMT | activity dates come from local start time |
| Races are rarely tagged as races | a race date from the config also counts |

## Layout

```
garmin_sync.py       incremental, whitelisted pull -> data/cache/
model.py             cache -> typed objects; unit quirks fixed here
metrics.py           every spec rule as a pure function
charts.py            gauges and charts as plain HTML + inline SVG
build_dashboard.py   renders dashboard.html, season.html, health.html
assets/              page.css, page.js, keep.js - written into each page at build time
coach.py             applies the coach updates to the config; what's missing; the coach prompt
settings.py          reads private/config.toml (defaults = config.example.toml)
.github/workflows/   the job (plan, sync, build, deploy) and the starter that runs it when due
run.sh               Garmin login, setup and development commands
VERSION, CHANGELOG.md  release version and per-release changes (docs/releasing.md)
tests/               unittest suite on synthetic data; tests/demo.py builds a demo season
```

## Disclaimer and license

Not affiliated with or endorsed by Garmin. Data comes through
[`garminconnect`](https://github.com/cyberjunky/python-garminconnect), an unofficial
client for Garmin Connect; use it with your own account and at your own risk. The
dashboard is a training aid, not medical advice. MIT licensed, see [LICENSE](LICENSE).

