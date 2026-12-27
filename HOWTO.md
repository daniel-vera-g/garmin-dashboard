# How to use this

## Every day

Open your dashboard address (bookmark it) and sign in with GitHub. It refreshes about
every 2 hours; the header shows when Garmin was last read, the bottom of the page which date
the plan is from. To refresh now:

```bash
gh workflow run hosted.yml
```

## When something's wrong

| What you see | What to do |
|---|---|
| "Data as of" is more than 4 hours old | Look at the job: `gh run list --workflow hosted.yml`. If the last run failed, its log says why ([docs/hosting.md](docs/hosting.md)). If there was no run, `gh workflow run refresh.yml` starts the automatic refreshes again |
| `sync failed: Garmin login` in the log | `./run.sh login` |
| "no target" everywhere | The config has no phases or weekly targets - use **Coach** (below) |
| "Coach update … not fully taken over" | Ask the coach to save a corrected update |
| A quality session shows as "Easy" | It wasn't run as a structured workout or with the watch's Intervals feature - see below |

## Updating the plan with your coach

Garmin can't give the dashboard your plan, so it lives in a private GitHub repo that your
coach can write to. When you agree a change in the chat, the coach saves it there and the
page follows at its next refresh. This also works from your phone.

The **Coach** button in the header (the badge counts missing values) shows what is missing
and how the last update went. **Copy prompt** gives you a message for the coach with the
last two weeks of sessions and their verdicts, so it can reclassify a planned change or
accept a verdict. The popup opens by itself, once a day, while this week or next is missing
a target.

To undo an update, delete its file in the plan repo. Setup and format:
[docs/coach-updates.md](docs/coach-updates.md).

## Alerts

**Needs attention** sits next to the week on Today. What's red is always open; *Drifting*
folds away while something more urgent is there. A problem that happened several times
is one entry with its days, and one thing to do about it. **Got it** marks an entry as
viewed: it moves to *Viewed* and leaves the counts; **Undo** brings it back. An entry
whose wording changes (new numbers, one more day) shows up as new again. Viewed marks and
opened sections are kept in this browser.

## Version

The bottom of every page shows the running version (e.g. `v2.1.0`); what changed in each
version is in [CHANGELOG.md](CHANGELOG.md).

## Common changes

Ask the coach, or add a file to `updates/` in the plan repo yourself
([format](docs/plan-repo-readme.md)):

| You want | Write |
|---|---|
| Next weeks' run km / threshold band | a `[[week]]` entry |
| Add a race | a `[[race]]`; `priority = "A"` for the header countdown |
| Change a cap or threshold | its section, e.g. `[easy]` with `hr_cap_bpm` |
| Bike threshold minutes | `ftp_w` under `[bike]` |
| Your coach's wording for an alert | `[alerts]` |

Phases and gym targets are edited in the plan repo's `config.toml`
([docs/configuration.md](docs/configuration.md)).

---

# Reading the dashboard

Three pages: **Today** answers "can I go hard, how is the week, what needs attention",
**Season** shows the plan against what you ran, **Health** the trends of your body
signals. The top line has the week, the phase, the next main race and how old the data is.

**Colours mean the same everywhere:** green = on target, amber = drifting, red = act now.
White is a number nobody judges, or one that can still get there this week. Missing data
is a grey dash. Everything amber or red also appears under **Needs attention** with what
to do.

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

**Green = open, red = closed**, grey = a reading is missing. The five checks are next to
it, each with its value: green passes, amber passes but is on the low side, red blocks.

Open only when all five checks pass: readiness not POOR; the last two nights solid;
24 h since the last sub-T session within cap; 48 h since an over-cap session, a race
or a test; Garmin's recovery time at or under 24 h. When closed it names what failed
and the **earliest** it can open - a lower bound, since sleep and readiness can't be
predicted.

Readiness and recovery time come from Garmin's **latest** reading at the last refresh.
They drop after every workout, so the Garmin app can be ahead by a few hours.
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

The two numbers are threshold km and running km against this week's target; the line above
says what is left. Below, one bar per session: the height is time, the colour its verdict,
grey = not judged (gym, races). Tap a bar to open the session.

**All targets** holds the rest, in four groups. A closed group names what's off, or says
"on target": **Running** (run days, easy runs, long run), **Load and gym** (load ratio, gym
sessions), **Sleep and recovery** (solid nights, bedtime, HRV, sleep history) and
**Bike** (hours, running share, discipline, threshold time).

- **Long run** - the week's longest unstructured run of an hour or more, judged on
  its average HR.
- **Easy-run HR** - two rules, each on its own line: average HR at or under the
  cap, and under 10 % of the run's time above it ("55% of the time above 140" = more than
  half the run was over 140). With a `cap_tolerance_bpm`, an average just over the cap is
  amber, and time above counts from cap + tolerance. Either failing makes the line red; the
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

Every week is one column: the grey bar is the plan, the bar in front what you ran, blue =
this week. Higher than the grey is a week over plan. Thin lines are races (bold = main
race), the strip underneath the phases. Hover or tap for the numbers.
**Phase by phase** lists the weeks behind it, with the same limits as on Today.

## Health

Ninety days per signal: faint dots are single days, the line is the 7-day average, the
shaded band or dashed line is what's normal or needed for you. The coloured
number is the current average, not one night. HRV is compared with Garmin's own
baseline here, while Today uses your own range from the config.

## Missing data

Missing is shown as missing - a dash and "no data", never a zero, and it is left out
of every average.
