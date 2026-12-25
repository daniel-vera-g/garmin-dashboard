# How to use this

## Every day

Open **http://127.0.0.1:8765** (bookmark it). The service starts by itself at login.
If the data is more than 6 hours old the page syncs on its own; otherwise press
**Sync**. A sync takes a few seconds and the page reloads.

## When something's wrong

| What you see | What to do |
|---|---|
| Page won't load | `./run.sh status` - if *not installed*, run `./run.sh install` |
| "Sync failed: ..." in the header | Usually expired tokens: `./run.sh login` |
| No Sync button | You opened the `.html` file directly - use the bookmark |
| "no target" everywhere | the config has no phases or weekly targets - use **Coach** (below) |
| A quality session shows as "Easy" | It wasn't run as a structured workout or with the watch's Intervals feature - see below |
| Want to see what happened | `tail -20 data/serve.log` |

`data/cache/` is only a cache. Delete it and the next sync rebuilds it.

## Updating the plan from your coach

Garmin can't give the dashboard your plan, so the weekly run km, the threshold-km
band and the bike FTP come from your coach. The **Coach** button in the header (the
badge counts missing values) opens a popup:

1. **Copy prompt** and send it to your coaching session. It lists the dashboard's
   current targets for this week and the next four, so the coach can confirm,
   correct or fill them in.
2. Paste the whole reply into the box and press **Check**. You see exactly what would
   change, and what was not taken over.
3. **Apply** writes `private/config.toml` (a backup goes to `private/backups/`),
   rebuilds the pages and reloads.

The prompt asks for everything at once: targets for the coming weeks, the coach's view
on recent sessions the dashboard flagged (a planned fast session can be reclassified,
a verdict that's fine can be accepted), all caps and tolerances, races, and anything
else relevant. The popup opens by itself, once a day, while this week or next is missing
a target. Phases and gym targets are still edited by hand (or ask Claude).

## Alerts

**Needs attention** sits next to the week on Today. *Act now* is always open; *Drifting*
folds away while something more urgent is there. A problem that happened several times
is one entry with every day listed, and one thing to do about it (the → line). **✓**
marks an entry as viewed: it moves to *Viewed* and leaves the counts; click it again to
undo. An entry whose wording changes (new numbers, one more day) shows up as new again.
Viewed marks and opened sections are kept in this browser.

## Version

The bottom of every page shows the running version (e.g. `v1.4.0`); what changed in each
version is in [CHANGELOG.md](CHANGELOG.md).

## Common changes

All in `private/config.toml` ([docs/configuration.md](docs/configuration.md)):

| You want | Edit |
|---|---|
| Next weeks' run km / threshold band | **Coach** button, or a `[[phase]]` / `[[week]]` override |
| Add a race | a `[[race]]`; `priority = "A"` for the header countdown |
| Change a cap or threshold | its section, e.g. `[easy] hr_cap_bpm` |
| Bike threshold minutes | `ftp_w` under `[bike]` (or the Coach popup) |
| Your coach's wording for an alert | `[alerts]` |
| Never auto-sync | `[app] auto_sync_hours = 0` |

Changes show up on the next sync, or instantly with `./run.sh build`.

---

# Reading the dashboard

Three pages: **Today** answers "can I go hard, how is the week, what needs attention",
**Season** shows the plan against what you ran, **Health** the trends of your body
signals. The top line has the week, the phase, the next main race and how old the data is.

**Colours mean action, and every colour has its own shape:** green disc = on target,
amber triangle = drifting, red diamond = act now, hollow ring = **no data** (never
"neutral"). Nothing to judge yet - a count still in progress, a baseline - has no mark;
it turns green once reached and amber once it can't be reached any more. Everything
amber or red also appears under **Needs attention** with what to do.

**Bars show where the limits are.** The faint green, amber and red stretches are the
rule; the marker (a reading) or the blue fill (an amount that grows) is you. Only the
stretch you're judged by lights up.

**Tap a line for the rule behind it** and the value at the same point last week. Hover
or tap a bar in a chart for its numbers.

Readiness follows Garmin's level: High/Prime/Moderate green, Low amber, Poor red.
Sleep history uses Garmin's own verdict for that component.

**Weekly totals are judged fairly mid-week.** A cap that's already exceeded flags at
once (bike hours, over-cap km, too much running). Falling short only flags when the
week is over, or once the target can no longer be reached (run days).

## Hard session: open or closed

The big field on top: **green = open, blue = closed**, grey = a reading is missing. The
five checks are lanes. A lane that reaches the finish line passes; one that falls short
shows how far along it is (hours waited, recovery time still to run off).

Open only when all five checks pass: readiness not POOR; the last two nights solid;
24 h since the last sub-T session within cap; 48 h since an over-cap session, a race
or a test; Garmin's recovery time at or under 24 h. When closed it names what failed
and the **earliest** it can open - a lower bound, since sleep and readiness can't be
predicted.

Readiness and recovery time come from Garmin's **latest** reading, refreshed at
every sync - they drop after every workout, so the dashboard matches the Garmin app.
Values from the night (sleep, HRV, sleep history) don't change during the day.

## Threshold km - the hero number

Rep distance from sub-threshold reps whose average HR stayed at or under the cap.
The cap depends on rep length (long reps get the lower cap). Warm-up, cool-down and
recoveries never count. **Over-cap km** is shown separately in red.

How reps are recognised:
- Run quality sessions as a **structured workout** or with the watch's **Intervals**
  feature - that's what marks reps apart from recoveries. Manually lapped runs are
  treated as easy runs.
- Laps under 100 m or 30 s are lap-button artefacts and ignored.
- A session is **speed work** when its median rep is clearly faster than your Garmin
  LT pace; speed sessions don't count toward threshold km and can't go over cap.
  Everything else is sub-T - so a single rep run too hard is still judged against the
  cap rather than excused as speed.

## This week

One column per day: the height is time, the colour the kind of session, the number
running km, the mark below it the night before. A mark on a block is that session's
verdict; tap the block to open the session. The heading says what is left of the
running target and how much that is per day.

**All targets** below holds the rest, in four groups that show their verdicts while
closed: **Running** (run days, easy runs, long run), **Load and gym** (load ratio, gym
sessions), **Sleep and recovery** (solid nights, bedtime, HRV, sleep history) and
**Bike** (hours, running share, discipline, threshold time).

- **Long run** - the week's longest unstructured run of an hour or more, judged on
  its average HR.
- **Easy-run HR** - two rules, each on its own line: average HR at or under the
  cap, and under 10 % of the time above it. Either failing makes the line red; the
  failing part is the red number. The share is what catches a run where a walk at
  the end hides HR drifting up.
- **Run share** - running km against bike km converted to running (flat and hilly
  rides convert differently). Off in recovery weeks; not judged until there's enough
  volume in the week to mean something.
- **Bike discipline** - a ride on a hard-run day, the day before the long run, an
  easy ride above the HR cap, or a ride over the distance cap.
- **Bike threshold** - minutes at or above the threshold share of FTP (30-s smoothed
  power). Never added to threshold km. Grey until you set your own FTP.
- **Load ratio** (ACWR) - Garmin's own acute load divided by its chronic load. Amber when above the band for two
  weeks running.

## The last 12 weeks

- **Threshold km** and **running km** per week against each week's target.
- **Pace at fixed HR** - pace while HR sits in the window, first 10 minutes ignored.
  Runs that are warm, hilly, indoor, have no reliable weather, or come within 24 h of
  a quality session are drawn grey and left out of the trend line - tired legs would
  otherwise read as lost fitness. Faster is up.
- **Threshold pace** - Garmin's estimate over time.

## Season

Every week is one column: the pale bar is the plan, the white bar what you ran. A white
bar above the pale one is a week over plan. Flags are races (brighter = main race), the
strip underneath the phases, the small arrow today. Hover or tap for the numbers.
**Phase by phase** lists the weeks behind it, with the same limits as on Today.

## Health

Ninety days per signal: faint dots are single days, the line is the 7-day average, the
shaded band or dashed line is what's normal or needed for you. The mark next to each
title judges the current average, not one night. HRV is compared with Garmin's own
baseline here, while Today uses your own range from the config.

## Missing data

Missing is shown as missing - a dash and "no data", never a zero, and it is left out
of every average.
