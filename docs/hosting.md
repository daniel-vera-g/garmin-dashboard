# Hosting (GitHub Actions + Cloudflare Pages + Access)

The dashboard is a set of static pages you can open from any device, behind a login. A
scheduled GitHub Actions job reads the plan, syncs Garmin, builds the pages and deploys
them to Cloudflare Pages; Cloudflare Access asks for a **GitHub login** before any page is
served, and lets in only your account. No computer of yours has to be on.

**Why not GitHub Pages:** on a public repo GitHub Pages are public to everyone (private
Pages need GitHub Enterprise), and putting a login only in front of a custom domain
leaves `<user>.github.io` open. The deployment artifact would also be downloadable.

## What the job does

`.github/workflows/hosted.yml`, about every 2 hours:

1. clones the private plan repo and applies the coach updates
   ([coach-updates.md](coach-updates.md));
2. syncs Garmin into the encrypted cache;
3. builds the pages and deploys them, with `noindex` and `no-store` headers.

The pages are read-only. The plan is changed in the plan repo.

**What starts it:** `.github/workflows/refresh.yml`, a chain. Each run

1. starts the job if its last run began 110 minutes ago or more, whoever started that;
2. waits an hour, then starts the next run of itself.

So the job runs about every 2 hours, and at most about 3 hours after a refresh you started by
hand. The hour is the wait timer of the GitHub environment `refresh-timer`; a waiting run uses
no runner. Only one run waits at a time: a run that finds another one waiting ends after step 1.

GitHub's schedules can't do this alone: they start late and most are dropped (the first day
here: 1 of about 40 tries). They remain as two backups: `refresh.yml` tries every 15 minutes,
which starts the chain again if it broke, and the job has its own schedule every 6 hours.

**When a refresh fails** it is retried when the next one is due. GitHub mails you about failed
scheduled runs, not about runs another workflow started, so the mail comes with the next backup
run that fails too, which can take most of a day. "Data as of" on the page shows it sooner.

## Privacy rules (the repo is public)

| Risk | Handling |
|---|---|
| Personal config and plan | A **private repo**, cloned to the runner with a deploy key that can only read that repo; its name and key are secrets. The page leaves out the coach's session notes |
| Garmin tokens | A repository **secret**, written to the runner with `umask 077` |
| Garmin cache between runs (health data) | Stored in the Actions cache **encrypted** with `CACHE_KEY` (AES-256, PBKDF2); caches can be read by pull-request workflows |
| Public workflow logs | Clone, sync, build and deploy output is discarded (the deploy output names the deployment URL); only counts or a failure category are printed |
| Write access to this repo | Only `refresh.yml` has any (`actions: write`, to start the job and renew the schedule). It gets no secrets, checks out nothing and only calls the GitHub API |
| Third-party code in the job | Actions pinned by commit, wrangler by exact version; the cache key is visible only to the two encryption steps |
| Deployment | Straight to Cloudflare with wrangler; nothing uploaded to GitHub Pages or as a downloadable artifact |
| Search engines | `X-Robots-Tag: noindex` + `<meta name="robots">` |
| Garmin rate limits | The encrypted cache keeps each run at ~9 API calls (a cold run backfills ~250 calls once) |
| Who can read the secrets | `gh` encrypts each secret on your computer with the repo's public key (libsodium sealed box); GitHub holds the private key and decrypts the secrets only into the job's runner. Secrets are write-only through the UI/API. This means **trusting GitHub with the plaintext**; the alternative (sync on your own computer, upload only the built pages) keeps the tokens off GitHub but only refreshes while that computer is on |
| Garmin token exposure | Anyone holding the tokens can use the Garmin account until they expire (about a year **[uncertain: exact lifetime]**). Revoke by changing the Garmin password, then `./run.sh login` |
| Garmin token expiry | The cache carries the tokens as last refreshed; tokens uploaded later with `./run.sh login` take precedence (the cache remembers which upload it came from) |

## Setup (once)

1. **Cloudflare Pages project.** Cloudflare dashboard → Workers & Pages → Create →
   Pages → *Direct upload*, name it (e.g. `training-dashboard`). Upload any file once
   to create it. If the name is taken on `pages.dev`, Cloudflare adds a suffix to the
   address (e.g. `training-dashboard-x1y.pages.dev`); the project name stays the same.
   Below, `<host>` is that address.
2. **Cloudflare API token.** My Profile → API Tokens → Create token → template
   *Edit Cloudflare Workers* or a custom token with **Account → Cloudflare Pages → Edit**.
   Note your **Account ID** (Workers & Pages overview).
3. **GitHub login (Cloudflare Access).** The only way in is your GitHub account.
   - Cloudflare Zero Trust: choose the **Free** plan (50 seats, $0). Settings shows your
     **team domain** (`<team>.cloudflareaccess.com`); Cloudflare may assign a random one.
   - GitHub → Settings → Developer settings → OAuth Apps → **New OAuth app**:
     homepage `https://<team>.cloudflareaccess.com`, callback
     `https://<team>.cloudflareaccess.com/cdn-cgi/access/callback`. Copy the Client ID,
     generate a client secret.
   - Zero Trust → Integrations → Identity providers → **Add → GitHub**: paste the
     Client ID (App ID) and secret, save, **Test**.
   - Pages project → Settings → General → *Preview access* → **Restrict previews**. This
     creates an Access application for `*.<host>` (the per-deployment addresses) with
     an Allow policy for your Cloudflare account email. It does **not** cover `<host>`
     itself. Open it in Zero Trust → Access controls → Applications and edit:
     - *Destinations*: **add a public hostname** with an empty subdomain and domain
       `<host>`, so the production address is covered too (keep the `*` row);
     - *Login methods*: **GitHub only** (remove One-time PIN), *Apply instant
       authentication* on;
     - *Policy*: Allow, Include → **Emails** → the primary email of your GitHub account
       (change it if it differs from the Cloudflare account email). Save.
   - Test in a private window, both `https://<host>` and any `https://abc.<host>`:
     each must land on GitHub's login, not the dashboard
     (`curl -sI https://<host>` returns a 302 to `<team>.cloudflareaccess.com`).
   (Cloudflare docs: Pages → Preview deployments → access; Zero Trust → Identity providers → GitHub.)
4. **GitHub secrets and variables** (repo → Settings → Secrets and variables → Actions):
   - secrets `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`;
   - variables `CF_PAGES_PROJECT` (the project name), `TZ` (your timezone, e.g.
     `Europe/Berlin` - "today", weeks and clock times use it) and `HOSTED_ENABLED` = `true`;
   - `./run.sh login` sets the Garmin tokens and, the first time, a random `CACHE_KEY`;
   - `./run.sh setup-plan` sets `PLAN_REPO` and `PLAN_DEPLOY_KEY`
     ([coach-updates.md](coach-updates.md)).
5. **Wait timer** (free for public repos; a private one needs GitHub Enterprise):

   ```bash
   gh api -X PUT "repos/{owner}/{repo}/environments/refresh-timer" -F wait_timer=60
   ```

   It shows under Settings → Environments. Without it the chain stops after one run, with a
   message, and only GitHub's schedules are left.
6. **First run:** `gh workflow run refresh.yml` starts the first refresh and the chain. Then
   open `https://<host>` (a `_redirects` file sends `/` to the dashboard page; the build has
   no `index.html`).

## Day to day

The job log says only **plan ok** / **sync ok** / **deployed**, or why it failed:

| Log line | Do |
|---|---|
| `plan ok: … problems` | Open the page: **Alerts** and **Coach** say which values weren't taken over |
| `plan failed: can't read the plan repo` | The repo was renamed or its deploy key removed: add a new read-only key and set `PLAN_REPO` / `PLAN_DEPLOY_KEY` |
| `plan failed: config.toml …` | Fix or revert `config.toml` in the plan repo (`./run.sh plan` shows the error) |
| `sync failed: Garmin login` | `./run.sh login` |
| `sync failed: Garmin returned no data` | Nothing; Garmin was down or rate-limited, the next run retries |
| `deploy failed` | Check the Cloudflare token (Pages → Edit) and `CF_PAGES_PROJECT` |
| `build failed` | A value in `config.toml` can't be used, or a bug: `./run.sh preview` shows the error |
| `missing secret …` | Step 4 above says which command sets it |

| Symptom (not in the log) | Do |
|---|---|
| GitHub login works, then Cloudflare says access denied | The policy email is not your GitHub account's **primary** email: edit the Allow policy (Include → Emails) |
| `/` still shows the first placeholder upload | Fixed in v1.3.1 (`_redirects`); if it persists it is the browser cache - open `/dashboard` or a private window |

- After a plan update there is nothing to do: the next run picks it up. To see it at once:
  `gh workflow run hosted.yml`, or **Run workflow** in the GitHub app.
- Renew the Cloudflare API token before the expiry you gave it (then
  `gh secret set CLOUDFLARE_API_TOKEN`); expiry warnings are open
  ([#9](https://github.com/daniel-vera-g/garmin-dashboard/issues/9)).
- To stop: set `HOSTED_ENABLED` to `false` (and delete the Pages project if wanted). The chain
  ends at its next run. To start again: set it to `true`, then `gh workflow run refresh.yml`.
- GitHub switches a public repo's schedule off after 60 days without activity in it, and
  coach updates land in the other repo. `refresh.yml` therefore enables both workflows again
  whenever it starts a refresh. GitHub documents the 60 days, but not that this restarts the count
  **[uncertain]**.
- If "Data as of" on the page stops moving, look at both lists:
  `gh run list --workflow refresh.yml` (one run should be `waiting`) and
  `--workflow hosted.yml` (does it work?). `gh workflow run refresh.yml` starts the chain again;
  if GitHub says the workflow is disabled, `gh workflow enable refresh.yml` first.
