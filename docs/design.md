# Design decisions

Why the dashboard works the way it does. "Owner" = decided by the person the dashboard
was built for; "Default" = chosen during the build and stated. Personal values (caps,
targets, dates) are never part of a decision here - they live in the config.

## Hosting, privacy, operation

| Decision | By | Why |
|---|---|---|
| Until v1.3: local only, a loopback server with a Sync button, started at login. Replaced by the hosted pages in v2.0.0 (below) | Owner | Health data is sensitive; later, access from any device mattered more |
| No personal information in git; every personal value is configuration, kept outside this repo | Owner | The repo is public |
| Develop v4 in a worktree; live dashboard stays on v1 until merge | Default | Avoid breaking the daily dashboard |
| Delete the old v1 cache at merge | Default (stated, no objection) | Contained banned metrics; v1 can re-sync |

## Scope and content (spec v4.0)

| Decision | By | Why |
|---|---|---|
| A written training-dashboard spec (v4.0; not published) is the source of truth | Owner | — |
| Never-shown list enforced (VO2max, race predictor, training status, endurance/hill score, performance condition, body battery, LT HR, Garmin FTP) incl. tooltips; banned fields never stored | Spec + default | "A metric on screen gets optimised" |
| Keep resting HR, sleep stages, HRV-vs-Garmin-baseline on a separate Health page | Owner | Didn't want to lose them |
| Bike km card, "Other" card, load-by-sport chart, monthly load balance dropped | Default | Owner was asked whether to keep any; **[uncertain]** no answer recorded |
| Season plan values come from the coaching session (in the config) | Owner | Not available from Garmin |
| Execution rate not built (needs workouts on the Garmin calendar; none existed) | Default per spec's own condition | — |

## Metric definitions

| Decision | By | Why |
|---|---|---|
| Sub-T vs speed reps by pace against Garmin LT pace | Owner | Automatic |
| Refined to **session-level** (median rep > 8 s/km faster than LT = speed session) | Default, explained | Per-rep rule hid cap breaches |
| Reps from typed splits; ACTIVE laps < 100 m or < 30 s ignored | Default | Real-data quirks |
| "Under the cap" = at or below | Default | Spec ambiguous |
| Hilly ride = ≥ 10 m/km; flat run for pace-at-HR = ≤ 5 m/km | Default | Spec silent |
| Long run = longest unstructured run ≥ 60 min | Default | Spec silent |
| ACWR from Garmin's own acute/chronic load, not a local EWMA | Default | Local EWMA drifted up to 0.14 |
| Readiness/recovery use the **latest** reading of the day, not the morning one | Owner (overrode spec) | Dashboard contradicted the Garmin app |
| Weekly shortfalls judged at week end / when unreachable; exceeded caps flag at once | Default | Fair mid-week judgement |
| Pace-at-HR excludes runs within 24 h of a quality session | Default (from spec v1.0), flagged to owner | One fatigued run flipped the trend |
| Run share needs ≥ 25 km week volume before it is judged | Default | Noise early in the week |

## Display

| Decision | By |
|---|---|
| Dot = verdict: green on target, amber drifting, red act now, grey **no data only**; no dot when nothing to judge; progress bar for counts in progress | Owner feedback |
| Weekly card grouped Running · Bike · Sleep · Load & gym | Owner feedback |
| The coloured number must be the judged number (easy-run HR shows both rules ✓/✗) | Owner feedback |
| Five hard-session checks always visible; no secondary "now" line | Owner |
| Alerts collapsible, closed by default, state remembered | Owner |
| Season chart: plan as outline bars, phases in their own strip | Owner feedback |

## Review fixes

| Decision | Why |
|---|---|
| A sub-T session without HR starts the 24 h window (not 48 h) | Hard either way; cap can't be checked. Asked the coach |
| Recovery is judged on hours **left now** (reading counted down) | Cell, alert and check contradicted each other |
| Easy runs: the week fails if **any** run fails; pooled numbers shown alongside | One verdict source for cell and alerts. Asked the coach |
| Last week's missed targets shown Mon–Tue, labelled, targets only | Monday duplicates; session/day alerts are stale by then |
| Pre-season weeks have no number | All read "W1" |
| New alerts: HRV out of range, Garmin sleep history moderate/poor, solid nights or gym out of reach | Every amber/red cell needs an explanation. **Action lines are placeholders** — asked the coach |
| Sleep/HRV/activity dates are "covered" once fetched after the re-pull window; load final once fetched 2+ days after the day | Gap repair without re-fetching everything |

## Review fixes and the Coach popup

| Decision | By | Why |
|---|---|---|
| Band tolerance only for single-figure bands; ranges judged as written | Default (review #2) | A green number outside its band broke the "coloured number is judged" rule |
| Activity list re-pulled whole once a day, recent window otherwise | Default (review #4) | Garmin edits to older activities must arrive; still 1 call |
| In-app **Coach** popup with a generated prompt (until v1.3 also: paste the answer, preview, apply) | Owner request | Re-prompting the coach is routine and the plan isn't in Garmin |
| Popup opens itself once a day while this or next week lacks a target; FTP alone doesn't open it | Default | Nudge without nagging |
| Coach answers merged as text with `# coach <date>` | Default | Keep the file readable |

## Coach verdicts, tolerances, releases

| Decision | By | Why |
|---|---|---|
| The coach can reclassify a session or accept its verdict (`[[session]]`) | Owner | Planned changes (a fast session instead of sub-T) shouldn't read as failures |
| `kind = "subt"` counts every recorded interval, whatever its pace, and still judges it against the cap | Default (v2.0.1) | The pace can be wrong (a treadmill), the HR cap is the rule. A run without intervals says so instead of counting |
| A reclassified or accepted hard session still starts the 48 h window | Default | It was still a hard session for the body |
| Cap tolerance: reps within `cap_tolerance_bpm` count as within cap, shown amber with their own alert | Owner | A rep 2–3 bpm over the cap isn't the same as 10 over |
| `threshold_tolerance` widens the band both ways; 0 keeps "judged as written" | Owner | Same idea for weekly targets |
| One prompt asks for everything; the answer may set any coach-set key, type-checked | Owner | The coach knows more than the dashboard asks for |
| Alerts can be marked viewed, per browser, keyed by their text | Owner | Acknowledge without hiding a new problem |
| Semantic-versioned releases with a changelog; version in the header | Owner | Track what changed and check features |

## Three-level bands (v1.2.0)

| Decision | By | Why |
|---|---|---|
| Green / amber / red around caps, weekly targets, easy runs and sleep; amber counts as executed, red doesn't | Owner (coach's model) | Close misses aren't failures |
| A session's colour is its worst rep; threshold km counts green and amber reps, over-cap km only red ones | Coach | |
| Amber zones default to "not set", which keeps the old behaviour (outside green = amber) | Default | Existing configs keep working |
| Speed sessions with a planned pace band are judged on pace, not HR | Coach | Track reps are pace work |
| A long run over its cap is red | Coach | |
| Pre-quality gate: both nights at least amber pass; one red night passes at readiness ≥ a configured level | Coach | |
| Structured runs also fetch the watch's laps; an ACTIVE step holding several laps is split into reps and recoveries by pace | Default | An extra rep inside one workout step merged two reps and the jog |
| The coach prompt lists every session of the last two weeks and the exact key names | Default | The coach thought sessions were missing and invented key names |

## Hosted copy (v1.3.0, v1.3.1)

| Decision | By | Why |
|---|---|---|
| Hosted copy on Cloudflare Pages behind Cloudflare Access, not GitHub Pages | Owner request, design by default | Reachable with the Mac off, behind a login; GitHub Pages on a public repo is public |
| Garmin cache between runs encrypted in the Actions cache | Default | ~9 calls per run instead of ~250; caches are readable by PR workflows |
| Off by default (`HOSTED_ENABLED`) | Default | The public repo must not try to deploy for others |
| Access app covers `<host>` and `*.<host>` in one application, GitHub as the only login, one allowed email | Owner request ("just GitHub login") | Per-deployment addresses must not bypass the login; Cloudflare's *Restrict previews* covers only `*.<host>` |
| Garmin tokens (and until v2.0.0 the config) live in GitHub secrets (GitHub can decrypt them) | Owner, after asking how decryption works | Needed for refreshes with the Mac off; trade-off documented in hosting.md |
| `/` redirects to `/dashboard` via `_redirects` (v1.3.1) instead of renaming the page | Default | The build's page names and nav stay the same |

## Online only, plan in its own repo (v2.0.0)

| Decision | By | Why |
|---|---|---|
| The local dashboard is gone: no server, Sync button, login service or paste-back | Owner | Only the hosted page is used; one copy can't drift from another |
| The config and plan live in a small private GitHub repo, the single source of truth | Owner chose a private repo over a calendar | The coach can write there from any device; versioned; no new provider. Secrets can't be read back, so they can't be edited in place |
| The whole config moved, not just the plan | Default | With one reader there is nothing to split; one file fewer to keep in sync |
| The coach adds one file per update; nobody rewrites `config.toml` for a plan change | Default | A model rewriting a long file can drop entries unnoticed. Adding files can't conflict, and deleting one undoes it |
| Updates are replayed on every run and never merged back | Default | No state to keep, no write access for the job |
| Updates apply without a preview step; rejected values are shown on the page | Default | Checks are strict, ranges are limited, undo is one deletion |
| The prompt names missing targets but repeats no plan values | Default | The coach reads them in the repo, so the page holds nothing extra |
| The job stays in the public repo and reads the plan with a read-only deploy key | Default | No personal access token to renew. Cost: an update waits for the next run (up to 3 h) |

**Considered for the plan's home and not used:**

- *Garmin calendar:* holds single sessions, about a week ahead; no caps, tolerances or
  verdicts, and time-based sessions have no distance.
- *A form on the hosted page (Pages Function + storage):* needs server code, a database
  and more tokens, can't run `coach.py`, and still means pasting.
- *A calendar feed:* works from a phone, but it isn't a place for a config.
- *Reading the coach chat through an API:* only exists for Claude Enterprise organisations.
- *A scheduled model call as the coach:* a different conversation without the history.
