# Hosted copy (Cloudflare Pages + Access)

Optional. The dashboard runs locally; this adds a copy you can open from any device
while the Mac is off, behind a login. A scheduled GitHub Actions job syncs Garmin,
builds the pages and deploys them to Cloudflare Pages; Cloudflare Access asks for a
**GitHub login** before any page is served, and lets in only your account.

**Why not GitHub Pages:** on a public repo GitHub Pages are public to everyone (private
Pages need GitHub Enterprise), and putting a login only in front of a custom domain
leaves `<user>.github.io` open. The deployment artifact would also be downloadable.

## What the hosted copy is

- Built with `build_dashboard.py --hosted`: no Sync button, no Coach popup and none of
  its data (prompt, caps, coach notes); `noindex` and `no-store` headers.
- Refreshed every 3 hours (`.github/workflows/hosted.yml`). Read-only: Sync and Coach
  updates happen on the Mac, then `./run.sh hosted-secrets` sends the config up.

## Privacy rules (the repo is public)

| Risk | Handling |
|---|---|
| Personal config, Garmin tokens | Repository **secrets**, written to the runner with `umask 077` |
| Garmin cache between runs (health data) | Stored in the Actions cache **encrypted** with `CACHE_KEY` (AES-256, PBKDF2); caches can be read by pull-request workflows |
| Public workflow logs | Sync and deploy output is discarded (the deploy output names the deployment URL); only a failure category is printed |
| Third-party code in the job | Actions pinned by commit, wrangler by exact version; the cache key is visible only to the two encryption steps |
| Deployment | Straight to Cloudflare with wrangler; nothing uploaded to GitHub Pages or as a downloadable artifact |
| Search engines | `X-Robots-Tag: noindex` + `<meta name="robots">` |
| Garmin rate limits | The encrypted cache keeps each run at ~9 API calls (a cold run backfills ~250 calls once) |
| Who can read the secrets | `gh` encrypts each secret on the Mac with the repo's public key (libsodium sealed box); GitHub holds the private key and decrypts the secrets only into the job's runner. Secrets are write-only through the UI/API. This means **trusting GitHub with the plaintext**; the alternative (sync on the Mac, upload only the built pages) keeps the tokens off GitHub but only refreshes while the Mac is on |
| Garmin token exposure | Anyone holding the tokens can use the Garmin account until they expire (about a year **[uncertain: exact lifetime]**). Revoke by changing the Garmin password, then `./run.sh login` + `./run.sh hosted-secrets` |
| Garmin token expiry | The cache carries the tokens as last refreshed; tokens uploaded later with `./run.sh hosted-secrets` take precedence (the cache remembers which upload it came from) |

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
   - then on the Mac: `./run.sh hosted-secrets` (config, Garmin tokens, and a random
     `CACHE_KEY` the first time).
5. **First run:** `gh workflow run hosted.yml`, then open `https://<host>` (a `_redirects`
   file sends `/` to the dashboard page; the build has no `index.html`).

## Day to day

The job log says only **sync ok** / **deployed**, or why it failed:

| Log line | Do |
|---|---|
| `sync failed: Garmin login` | `./run.sh login`, then `./run.sh hosted-secrets` |
| `sync failed: Garmin returned no data` | Nothing; Garmin was down or rate-limited, the next run retries |
| `deploy failed` | Check the Cloudflare token (Pages → Edit) and `CF_PAGES_PROJECT` |
| `missing secret …` | `./run.sh hosted-secrets` (or the Cloudflare secrets in step 4) |

| Symptom (not in the log) | Do |
|---|---|
| GitHub login works, then Cloudflare says access denied | The policy email is not your GitHub account's **primary** email: edit the Allow policy (Include → Emails) |
| `/` still shows the first placeholder upload | Fixed in v1.3.1 (`_redirects`); if it persists it is the browser cache - open `/dashboard` or a private window |


- After a Coach update or a config edit on the Mac: `./run.sh hosted-secrets`. Until then
  the hosted copy judges against the old plan; automating this is open
  ([#3](https://github.com/daniel-vera-g/garmin-dashboard/issues/3)).
- Renew the Cloudflare API token before the expiry you gave it (then
  `gh secret set CLOUDFLARE_API_TOKEN`); expiry warnings are open
  ([#9](https://github.com/daniel-vera-g/garmin-dashboard/issues/9)).
- To stop: set `HOSTED_ENABLED` to `false` (and delete the Pages project if wanted).
- GitHub pauses scheduled workflows after 60 days without repository activity; any
  commit or a manual run re-enables it.
