# StratLab autopilot runbook

StratLab runs without the owner. Scheduled Claude sessions keep it healthy, follow market and tax rule changes, and fix what breaks. Each one starts fresh from this file. The owner pays Railway and reads short notes; he doesn't operate anything.

## Where things are

| What | Where |
|---|---|
| Code | `prakul1982/stratlab`, `main` is production |
| API | Railway project `196855be-26b8-448f-bd41-7d38a1a738b7`, service `3b0a21fe-d23e-4e52-9b87-c07914602261`, environment `ae44f1b8-5149-451f-be05-1046f9338491` |
| Health | https://stratlab-production-ca25.up.railway.app/health (its `version` is the deployed merge commit) |
| Site | https://stratlab.studio (Caddy on Railway forwards some paths to the API: `stratlab/frontend/Caddyfile` and `vercel.json`) |
| Market hours and sessions | `backend/app/data/markets.py`; India's dated session timetable `backend/app/data/sessions.py`; holidays `backend/app/data/calendar.py` |
| Tax rules | `backend/app/tax_*.py`, `money_advance_tax.py`; the rules register `backend/app/rules.py` lists every rule with its source |
| Tests | `cd stratlab/backend && python -m pytest -q -n 6 tests/`; `cd stratlab/frontend && npm run test:unit && npx tsc --noEmit -p .` |

## Hard limits (never)

- No real payments or orders.
- No Zerodha CAPTCHA automation or broker connection change.
- No other users' data.
- No secrets in chat, code or commits. Values go into Railway only, by the owner.
- No money spent beyond the owner's approved caps (Meta ads ₹2,500).
- No email to people without the owner's OK. Approved automated mail is already in code.
- No Google Drive.
- Never touch ad account 1941268029894819.
- Never regenerate the Razorpay live key.
- Never skip, weaken or quarantine a test to get green.
- Production reads use GET only.
- Nothing runs always-on, and caches stay bounded: Railway is about $20 a month.
- No model ids in commits, except the session's attribution trailer lines.

## How changes ship

1. Branch, change, and add or adjust tests in the same change. Pins changed on purpose say "(changed on purpose, <lane>)".
2. Run the fast checks above locally. Run every test that scans `main.app.routes` when routes change: `test_security.py`, `test_family.py`, `test_upload_gate.py`, `test_email_links.py`.
3. Open a PR, and merge it when CI is all green.
   - Never merge between 02:00 and 03:00 UTC, the Kite login window.
   - A red check is root-caused and fixed, never re-run blindly. One re-run at most, and only for an infra failure.
4. After the merge, wait for `/health` to show the merge commit, then check the changed page or endpoint live with GET.

## Daily ops check

- **Deploys.** `list-deployments` should show only merges of our PRs or the owner's redeploys. Anything else is a security issue: tell the owner at once.
- **Memory.** Check `get-service-metrics`. Above about 1.5 GB, find what grew. Above 2.0 GB, restart the service and say so.
- **Logs.**
  - Each weekday's 02:30 UTC "Kite auto-login:" result. If it failed and didn't recover, tell the owner; the fix is his login.
  - Python tracebacks and 5xx bursts: root-cause them and fix them by PR.
- **Health.** `/health` should answer with the latest `main` merge.
- **Open PRs from these sessions.** Drive them to green and merged.
- **Messages.** Tell the owner only when something needs him, or when a fix shipped. Two lines at most.

## Weekly rules watch

Check what changed in the past 8 days, from primary sources first (SEBI and NSE/BSE circulars, CBDT/Income-tax notifications, Nasdaq/NYSE notices), then reputable news:

- **Indian trading sessions** (closing auction, F&O hours, expiry days, settlement prices). Add a dated row in `data/sessions.py` and update the notes in `markets.py`, `closing_auction.py` and `rules.py`.
- **Exchange holidays** for the next year: `data/calendar.py`.
- **US market hours**, holidays and early closes. 23/5 overnight trading started 6–7 Dec 2026. StratLab keeps the regular session for prices, closes and paper fills, and says so.
- **Tax** (slabs, surcharge, LTCG/STCG rates and exemption, advance tax dates, ITR due dates, TDS on dividends). Update the tax tables and `rules.py` with sources.
- **The consolidated account statement (CAS) format** for the CAS importer: `connect/`.

A change with a date gets a dated rule, so history stays right; never overwrite the old one. Write the source (circular number and date) beside the change.

## Weekly product check

- Fresh theme decks (`/research/theme-dive/deck`) of US semiconductors, US REITs, Indian cement, Indian public sector banks and Indian defence, read for wrong or contradictory figures.
- The AI reads of a few companies against their pages.
- The public pages on a phone.

Fix what is wrong by PR. Note the scores in `docs/audits/`.

## Railway from a scheduled session (no connector needed)

The cloud environment holds a Railway workspace token for `backboard.railway.com`. The network proxy adds it to every request, so send any placeholder bearer:

```bash
rq(){ curl -s https://backboard.railway.com/graphql/v2 -H "Authorization: Bearer x" -H "Content-Type: application/json" -d "$1"; }
P=196855be-26b8-448f-bd41-7d38a1a738b7; S=3b0a21fe-d23e-4e52-9b87-c07914602261; E=ae44f1b8-5149-451f-be05-1046f9338491
# recent deploys (each meta has commitHash, commitMessage, branch)
rq "{\"query\":\"query { deployments(first: 5, input: {projectId: \\\"$P\\\", serviceId: \\\"$S\\\", environmentId: \\\"$E\\\"}) { edges { node { id status createdAt meta } } } }\"}"
# memory over the last 6 hours (GB)
rq "{\"query\":\"query { metrics(projectId: \\\"$P\\\", serviceId: \\\"$S\\\", environmentId: \\\"$E\\\", startDate: \\\"$(date -u -d '-6 hour' +%FT%TZ)\\\", measurements: [MEMORY_USAGE_GB]) { measurement values { ts value } } }\"}"
# logs of a deployment (search for "Kite auto-login:", "Traceback", " 500 ")
rq '{"query":"query { deploymentLogs(deploymentId: \"<id>\", limit: 500) { timestamp message } }"}'
# restart the running deployment: only above 2.0 GB, and say so
rq '{"query":"mutation { deploymentRestart(id: \"<id>\") }"}'
```

If a call answers "Not Authorized", the token was revoked. Tell the owner once that it needs replacing in the environment's Network secrets (RAILWAY_API), and carry on with the checks that don't need it.
