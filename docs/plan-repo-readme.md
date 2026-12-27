# Training plan

This private repo holds the plan and the rules my training dashboard judges with.

- `config.toml`: the base values (settings, races, phases, weekly targets).
- `updates/`: one small file per change. The dashboard applies them on top of
  `config.toml`, oldest first, so the newest file wins.

The current value of anything is therefore the newest file in `updates/` that sets it, or
else `config.toml`.

## For the coach

When we agree a change to the plan, a cap, a target or a race, or when a session needs a
verdict, save it here:

1. Read `config.toml` and the files in `updates/` to see the current values.
2. Create **one new file**, `updates/YYYY-MM-DD.toml`, with today's date. If that name is
   taken, use `YYYY-MM-DD-2.toml`, then `-3`.
3. Put in **only what changes**, in the format below.
4. Don't edit or delete existing files. To correct something, add a newer file.
5. Don't invent values. If the plan doesn't decide something, leave it out and say so in
   the chat.

Keep health remarks out of the files and tell me those in the chat. The dashboard
refreshes about every 2 hours. It lists every value it couldn't take over.

## Format

Plain TOML. Everything is optional; this shows every kind of entry with made-up values:

```toml
[[week]]                      # n = week number, counted from [season] week1_start
n = 12
run_km = 55
threshold = [12, 16]          # low, high; [8, 8] for one planned figure, [0, 0] for none
recovery = false

[[session]]                   # only when the dashboard reads a session wrongly
date = 2030-03-20
kind = "speed"                # speed, subt, race or test: what the session really was
pace = "3:35-3:42"            # planned rep pace; speed reps are then judged on pace
accept = true                 # the verdict is fine as it is
note = "planned change"       # up to 200 characters
# name = "Evening"            # part of the activity name, if the day has several

[[race]]
date = 2030-05-12
name = "Example 10k"
short = "10k"
priority = "A"                # A, B or C
sport = "run"                 # run or bike

[threshold]
cap_long_bpm = 165

[bike]
ftp_w = 250                   # own test result only, never Garmin's estimate
```

- A `[[session]]` needs `kind`, `accept` or `pace`. An entry with only a note is ignored.
- On a day with several sessions, add `name` (part of the activity's name), unless the entry
  means the run with intervals, or the race or test (the day's fastest run). An entry that
  fits no session is reported on the dashboard.
- `kind = "subt"`: every recorded interval counts, whatever its pace, and is judged against
  the HR cap. Use it when the watch misread the pace, for example on a treadmill.
- `threshold` km counts sub-threshold rep distance only, at or under the HR cap.
- `run_km` is judged against **all** running of the week, races included. In a race week,
  add the race distance.

## Settings an update may change

Use exactly the section and key names from `config.toml`, in these sections:

`[threshold]` `[easy]` `[long_run]` `[runs]` `[speed]` `[bike]` `[sleep]` `[readiness]`
`[load]` `[pace_at_hr]` `[hard_session]` `[alerts]`

- **Caps:** a rep up to cap + `cap_tolerance_*_bpm` is amber and still counts as threshold
  km. Above that it is red.
- **Weekly targets:** within ± `*_tolerance` is green, down to `-*_amber_under` or up to
  `+*_amber_over` is amber, beyond that red. These are fractions: 0.1 means 10 %.
- **Easy and long runs:** an average up to cap + `cap_tolerance_bpm` is amber, beyond it red
  (0 = no tolerance). Set it in `[easy]` and `[long_run]` separately.
- **Easy runs, time above:** the share of the run's time spent above cap + tolerance is amber
  from `share_green` and red from `max_share_above`. Both rules have to pass.
- **Sleep:** a solid night needs `solid_score` and `solid_hours`, an amber one `amber_score`
  and `amber_hours`.
- **`hard_session.red_night_ok_readiness`:** one red night before quality is fine at this
  readiness or better. `""` means never.

Phases (`[[phase]]`), `[season]` and `[gym]` can't be changed by an update. Tell me in the
chat and I'll edit `config.toml`.
