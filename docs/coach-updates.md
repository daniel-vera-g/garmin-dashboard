# Coach updates and the plan repo

Garmin has no access to the plan or the coach's judgement. Both live in a small **private
GitHub repo** (the "plan repo"), which is the single source of truth for the config:

```
config.toml               the base: settings, races, phases, weekly targets
updates/2030-01-31.toml   one small file per coach update, only what changed
README.md                 format and rules, written for the coach
```

The scheduled job ([hosting.md](hosting.md)) reads the repo on every run, applies the
updates to the base, oldest first, and builds the pages from the result.

## Updating the plan

1. The **Coach** button on the page opens a popup: which targets are missing, how the
   last update went, and a prompt with the last two weeks of sessions. Send the prompt to
   the coach, or just agree a change in the chat.
2. The coach saves the change as a new file in `updates/`, through its GitHub connector.
   This works from a phone.
3. The page shows it after the next run (about every 2 hours). The header says which date the
   plan is from. Values that weren't taken over appear in **Alerts** and in the popup.

**By hand:** add a file to `updates/` on github.com or in the GitHub app. The format is in
the plan repo's README ([template](plan-repo-readme.md)).

**Undo:** delete the file. **Correct:** add a newer one.

**Phases, `[season]`, `[gym]`, `[app]`, `[sync]`, `[health]`:** edit `config.toml` in the
plan repo. An update wins over `config.toml`, so change a coach-set value with an update.

## Setup (once)

1. Create the repo from your config:

   ```bash
   ./run.sh setup-plan
   ```

   This creates the private repo `<you>/training-plan` from `private/config.toml`, adds a
   deploy key that can only read that repo, and stores its name and key as the secrets
   `PLAN_REPO` and `PLAN_DEPLOY_KEY`.
2. Let the coach write to it. For Claude: connect **GitHub** under Settings → Connectors,
   then open the [connector's GitHub app](https://github.com/apps/claude-github-mcp-connector),
   install it and choose **Only select repositories** → `training-plan`. Without the
   install, reading works but writing fails with a 403.
3. Add this to the coach's project instructions:

   > My training plan lives in the private GitHub repo `<you>/training-plan`. Read its
   > README.md first. When we agree a change to the plan, save it there as a new file in
   > `updates/`, as the README describes.

## Rules for updates

- Parsing is strict: one TOML block (or the whole file). `[[week]]`: `n` 1–104, `run_km`
  0–250, `threshold` [lo, hi] with 0 ≤ lo ≤ hi ≤ 60, `recovery` true/false. `[[session]]`: a
  date, `kind` from a fixed list, `accept`, `pace` as "m:ss-m:ss", text up to 200
  characters; it needs `kind`, `accept` or `pace`. `[[race]]`: date and name, priority
  A/B/C, sport run/bike. Settings: only keys that exist in `settings.DEFAULTS` for a
  coach-set section, with the default's type (numbers ≥ 0; shares and tolerances ≤ 1;
  bedtime as HH:MM; texts up to 160 characters); `ftp_w` 50–600 W.
- Everything else is reported, nothing is guessed. A file that doesn't parse is skipped
  and never stops the build.
- Order comes from the file name: the date, then the number (`-10` after `-2`). Names
  without a valid date, or dated more than a day ahead, are skipped and reported.
- Only the newest update's problems are shown, so a corrected update clears them.
- Updates are merged **as text** (`coach.py replay`): comments survive, and every changed
  line carries `# coach <date>`. The result must parse before it is used.
- If `config.toml` itself is missing or doesn't parse, the job fails and the page stays at
  its last version.

## Privacy

- The page holds no targets, caps or tolerances beyond what it displays: the prompt tells
  the coach to read those in the repo. The coach's session notes are never on the page.
- The job's public log shows only counts (`plan ok: 3 updates`).
- The plan repo is readable by you, by the job's key and by the apps you install on it.

## Development

`./run.sh plan` clones or updates the plan repo in `private/plan` and rebuilds
`private/config.toml`. That file is generated: edit the plan repo instead.
