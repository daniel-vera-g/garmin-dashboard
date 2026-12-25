# Docs

Usage is in [../HOWTO.md](../HOWTO.md), setup and the code map in
[../README.md](../README.md), open work as [GitHub issues](https://github.com/daniel-vera-g/garmin-dashboard/issues)
(index in [../TODO.md](../TODO.md)).

| File | What's in it |
|---|---|
| [configuration.md](configuration.md) | The one config file: every section and key |
| [hosting.md](hosting.md) | The scheduled job, Cloudflare Pages and the login; setup and troubleshooting |
| [design.md](design.md) | Why the dashboard works the way it does: metric definitions, display rules |
| [coach-updates.md](coach-updates.md) | The private plan repo: how updates get in, setup, rules |
| [plan-repo-readme.md](plan-repo-readme.md) | Template for the plan repo's README: the format, written for the coach |
| [reference.md](reference.md) | Garmin endpoints and quirks, verification baselines, dev workflow |
| [releasing.md](releasing.md) | How versions and GitHub releases are made |

**Privacy rule:** everything in this repo is generic. Personal values (HR caps, HRV
band, races, dates, FTP, plan targets, health readings) and the personal project record
(dated history, decisions about one person's plan, reviews) never go into it. The config
and plan live in the private plan repo; notes and backups in the gitignored `private/`.
