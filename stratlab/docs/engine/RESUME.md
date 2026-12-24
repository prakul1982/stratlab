# RESUME HERE

Kept in the repository (stratlab/docs/engine/) so it survives a machine restart. The scratchpad copies of the reports may be gone after a restart; this file, the engine plan and the design brief beside it are the durable ones. The production sign-in kit is machine-local and holds a secret, so it is NOT in the repository: after a restart, ask the owner how to sign in again (never guess credentials).
 (written 13 Dec 2026 ~09:40 UTC, before the usage pause until Wed 16 Dec 10:30 IST)

Read this file first, then act. Do not re-derive state from the long handoff log; it is history only.

## 0c. State at 23 Dec 2026 23:15 UTC (latest; read first)

**Release 211 is live** (PR 568, main 51bc430b, 20:50 UTC 23 Dec) and checked on the real site. **Release 212** (live, PR 569, 21:50 UTC): a promise is settled only
by a figure that can show it (`app/report_card.py`: `out_of_reach`, `part_of`, `per_share`, `past_result`, `beaten`), a US company's in dollars; a US
deck's chart note without "rupee". **Release 213** (live, PR 570, main 01d841ff, 23:12 UTC; rules 88): what a company's customers do with its products, and a word of the
theme's own name, name no layer (`theme_base._THEIR_USE`, `kind_score(plain)`, `sells_layer`): Applied Materials out of the contract foundries. Also in it: a lens for
medical devices (`lens/lenses/medtech.json`) and biotechs read as pharma; the industry measures ranked among the six largest; US market values kept
for a small book borne out by revenue (`stock_pages.sales_backed`) or counts filed in thousands (`sec.shares_agree`). A new lens family is wired in
four places: the lens file, `figures/kpi_catalog.py`, `intel/kpi_collect.py` ASKS and `company_engine/figures/worked.py`. Any placement change is replayed on `tests/golden/*/inputs.json.gz` "placement" first (`tests/test_place213.py` shows how to put moved companies back).

**Release 214** (branch rel214, rules 89): the placement's last step reads the filed accounts (`theme_base.grown_moves`: no company with large sales in an
early-stage layer), a drug maker is no tools supplier and a company with its own plants is not fabless (`kind_bar`; the deck engine's `universe/verify.vetoes_of` reads kind_bar as a reason to leave a company out,
so a kind that only says which part it is of goes in `theme_base.PART_KINDS`), and a theme made again by the
re-check is looked at on its next view (`theme_routes.look_again`). After a rules change all ~60 stored themes are re-checked one by one (1 to 2 hours);
polling their pages meanwhile makes the re-check give way, so look rarely.

**Release 225, theme placements** (membership 13, docspec 18, no rules bump): what kind of company a part can hold is one set of rules in `app/intel/theme_kinds.py`
(banks by licence and owner; memory, fabless, foundry and materials in a chip theme; a drug theme's sellers of other goods; approved products out of a
clinical-stage part; parts that say the same thing). `settle(value_chain, words_of, theme)` runs as the last step of `theme_base.place_rest`, at the start of the
engine's build (`universe.kinds_settled`) and on every public or shared page (`public_themes.settled`), so a stored map follows a new rule without a re-check: **add
a rule of this sort there, once, and bump only `membership`.** A rules bump would ask the AI's fit and audit questions again for every theme
(`theme_base.misfit_moves`, `audit_moves` keep their answer by RULES). Replay: 21 golden themes and live captures of the three US and Indian themes, before and after.

**Release 219** (branch rel219, the owner's page requests of 24 Dec): the company page has four views (`Research.tsx` COMPANY_VIEWS: overview,
analysis, filings, dcf); the deep dive is the lower part of Full analysis (`pages/DeepDive.tsx` DeepPart; `/deep` redirects there; its growth
and cash tables show only where the deck's own sections are not open to the reader: `CompanyWebPage onState`). A link to one part
(`#filings`, `#co-peers`) opens its view (PART_VIEW, `lib/seekTo`). Every file is in one Download menu (`kit/DownloadMenu`), for a theme and a company.
"Ask this analysis" is a button that opens a box. UI checker rule R31: a switch filled by its choices. `/research/deep/*` API paths, the usage key
"deepdive" and the plan field `deepdives_per_month` keep their names; readers see "company analyses".

**Release 218** (live, PR 575, main c3de0da, 11:39 UTC 24 Dec): a theme's model is written, hashed and read back in pieces (`theme_engine/hashing.dump_model`, `_pieces`,
`contracts.model_from_json`): the live stall watch (`memguard.stall_watch`, "Timeout (0:00:04)!" in the logs) showed the server standing still
4 s and more in one json.dumps of a 10 MB model; the bytes and keys are the same, so nothing is rebuilt for it. A company's kept statements carry
their reader (`company_engine/figures/keep.READER`): raise it when a reader learns to read more, and the next click reads the company again.
The website's own charts: `e2e/web203-charts.spec.ts` now fails on words past their box or over other words, at five widths.

**Release 217** (live, PR 574, main 519b4001, 10:17 UTC 24 Dec): a theme part's industry is settled by its own companies, never by a word of its description
(`theme_engine/lens/placing.py`; `LayerDef.family_by`; the lens files' `part_names` and `part_vetoes` read a part's name, `names` still read a company's own words;
`industries.json` has `map`, `no_lens` and `parts`, the last read only for a theme's part). A paper and packaging lens. No word drawn in two pieces (`Scene.cut`, gate L3 P1).
The Excel model's two DCF sheets (`company_engine/docs/workbook_dcf.py`), opened at today's price for every reader, as the page's calculator is
(`frontend/src/lib/dcf.ts`; both held to one fixture). A company's ten-year statements are read before its first deck or workbook; a group whose years skip gives way to the
company's own accounts (`screener._gapped_group`); US statements hold interest, tax, other assets and liabilities (`sec.more_lines`). The contents list is a one-line
sticky bar (`kit/PageNav.tsx`, `lib/themeNav.ts`). A draft request runs every check and does not merge: use one to test in Indian market hours.

- **Model:** the owner moved all work from Opus 5.5 to Opus 5.6 on 23 Dec. The commit trailer is
  `Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>` plus the Claude-Session line; older notes that say 5.5 mean this one. No other
  model names in commits, code or PRs. The product's own AI (`app/ai_spend.py`, Sonnet and Haiku with a dollar cap) is a separate thing
  and did not change: a dearer model there needs the owner's OK.
- **Live:** Releases 207 and 208 (main 09e3abc, PR 565), checked on the site: the bank figure fixes, public IPO and market pages, mutual funds,
  the Excel model, ask-the-deck ON (daily limits Free 2, Basic 15, Pro 40), Basic at 4,999 rupees a year for good, NSE's 2027 holidays,
  the web unit tests in CI. A corrupt ask-the-deck settings row reads as OFF.
- **The owner's orders, 23 Dec:** build every parked idea except WhatsApp; deep checks; the whole Admin up to date and old parts removed;
  clean the whole repo; send the results of reviews. SBI's and PNB's deposit history: use the free AI credit, no need to ask, inside the
  app's own cap. Build "follow this company" emails and a single deck for 99 rupees. "Finish everything else, let me know once done."
- **Release 209 (this branch):** the industries' own measures in every deck and a stricter grade (depth210, with SBI's and PNB's deposit
  history), follow a company by email and one company's deck for 99 rupees (follow211), the 2-4 company comparison (feat207cmp), Motilal Oswal,
  Mirae Asset and Invesco portfolios with index funds counted apart (funds211), page spacing and a phone's sideways slide (gap211), theme builds
  that keep no row a company (perf211: after it is live read the US software build's log line, which names its stages), pypdf 7.4.
- Release 209 went live 23 Dec 16:24 UTC (main f0b9ffd, PR 566), checked on the site.
- **Release 210:** the whole Admin (admin209), the repo's dead code out (clean209), "What changed since the last deck" gone from every company deck,
  no near-empty positives page, promises as cards (deck210), and the owner's Admin round of 23 Dec (admin210): the nightly storage cleaner
  (app/storage_clean.py, from 4 AM IST; the owner's order replaces "nothing is removed on its own" for what nobody can be served), the blog's
  daily tidy-up (app/blog_tidy.py: one good theme draft up on Mon, Thu and Sat, drafts that can never go up removed; a post hidden by hand stays
  hidden), supplier names settled each night (supply_links.settle), the US IPO calendar asked twice, standing market-check problems re-checked
  weekly, the web app's commit from Railway's names. Live 23 Dec 18:25 UTC (main 457438e, PR 567), checked on the site; the blog's first
  tidy-up ran at 18:29 (34 dead drafts removed, 2 repeated articles hidden). The cleaner's first run is due from 22:30 UTC ("storage cleaner:").
- Supabase's 59 MB of old copies of users' data were removed on 23 Dec with the owner's OK (the row `maindb:state` stays).
- **Release 211 (the US on par with India, the owner's order of 23 Dec):** three lanes. usdata211: names, fiscal months, missing 10-Qs, ten years,
  S&P 500 closes. uspage211: theme pages and decks served from the last version made, never built in the request; US peers by business and size,
  one median rule (three peers) in both markets; owners and insiders from SEC filings; cash returned; exit multiples. usmeas211: US industry
  families (us_industries.json), their own measures (lens/us.json), the earnings release's reader. Test on 12 US companies: AAPL JPM UNH XOM NVDA
  PLD KO DAL NEE PGR DE LLY, and the semiconductors, regional banks, medical devices and software themes.
  Also in it, the owner's round of 24 Dec (IST): a theme's page is one bar until everything is in, then whole (ThemesPage EXTRAS); "What changed" is shown
  to nobody (the log is kept for the placement's checks); section links are a grouped contents list; the money page has both sides; Ask answers in part
  and names the closest section; the company page has three views (?view=analysis, ?view=dcf); a DCF calculator (GET /research/deep/{sym}/dcf,
  app/dcf_inputs.py, frontend lib/dcf.ts) that opens on today's price, StratLab putting no value on a share; a DCF sheet in every copy of the company
  Excel, its assumptions blank outside the page-13 audience; the theme Excel made from the deck's model (theme_engine/docs/workbook.py, wb211).
- **Release 216 live 24 Dec 03:40 UTC (main 3dbae31a, PR 573), checked:** Biotech's Lilly, AbbVie, Novo, Takeda, Jazz and Bausch out of the clinical-stage part.
  **Release 217 (branch rel217, membership 12):** Amgen, placed by the map with the tools suppliers: what a company says it is (`theme_base.IS_DRUG_MAKER`) counts before a
  word of supplies elsewhere in its description. No rules bump: the engine applies it on the next view, the map at its next re-check.
- **Release 216 also (membership 11):** Release 214's rules ran on the map only; the deck engine then places the companies of the map's "Other" group itself
  (`universe/classify.best_layer`: the part most of its official industry's companies are in), so Eli Lilly, AbbVie, Novo and Takeda went straight back to Biotech's
  clinical-stage part. `classify.settled_part` applies both rules there, and `industry_says` drops what an industry's name says it is not ("(No Diagnostic
  Substances)" had sent Amgen to the diagnostics suppliers). **A placement rule belongs in both places: the map (theme_base) and the engine (universe).**
- **Release 216 (branch rel216):** theme_routes' and must_consider's stored-read lookups used a bare symbol for US companies too, so a US company took an Indian
  company's business read when their symbols are the same (IEX). They read India's only now. US themes still place nothing by a segment split: few US
  reads state shares (MSFT, META), the rules are written for Indian segment names, and the deck engine reads "US:" itself (figures/readers.py).

- **Release 214 live 24 Dec 01:21 UTC (main 4259b9f4, PR 571).** **Release 215 live 03:08 UTC (main 6215eac1, PR 572), checked on Bajaj Holdings and Grasim: F20 done** by a page, "What it owns in listed companies"
  (company_engine/figures/stakes.py, docs/sections/stakes.py), for any Indian company whose listed stakes are worth a tenth or more of its own market value,
  read from the stored shareholding patterns that name it (db.settings_like; the patterns live in the market database). US companies: none, no such filing.
- **Left:** (F26 and F31 closed 24 Dec; F20 is in Release 215; F33, F35 and F36 are in Release 211), rows of kind "engine:figures" in the shared store
  (the storage cleaner removes them). SBI's, Nippon's and Kotak's robots.txt keep their fund files from readers
  like ours, HDFC's site refuses, ICICI Prudential's shows no plain file.
- **Check on 24 Dec:** a fund page's direct NAV, and a company's shareholding page (404 until its stored page is rebuilt).
- **How to ship them:** merge a finished lane into claude/repo-setup-tdvo6x, look at its screenshots, run its related tests (CI runs the full
  suite in about 40 minutes; never run it here beside other lanes), `git fetch origin main && git merge origin/main`, push, open the release
  PR, let the merge job merge it, then check it live. Never 02:00-03:00 UTC. New tables need their migration applied before the code is live.
- **Left by the deck review** (lanes20/deep206deck-findings.md): 19 of 25 theme guides have no beginner's explainer until opened; US software takes about 13 minutes to build and
  holds the heavy-work lock meanwhile.

**Release 220** (branch rel220): `memguard.collect` replaces `gc.collect()` everywhere in the app: what outlives a slow collection is set aside with
`gc.freeze`, a whole pass (`deep_collect`) runs from the janitor every 6 hours while nobody is on the site; GET /admin/memory `collections` has the
seconds. An alert mail is remembered for 12 hours after its issue closes (`autofix.REOPEN`), and "Market data is offline" before the morning's
login is no alert (`main.before_login`). Stalls are the log lines "Timeout (0:00:04)" and "the process stood still".

**Release 221** (branch rel221): small page fixes from looking at the live pages: "Price now" over a live price, the follow button drawn while it
loads, the US Filings tab's contents in the page's order, SEC filers' names in one style (`themeFormat.filerName`), Refresh beside the other
buttons on a phone. Deck notes F26 and F31 are closed: the grader flags neither page on any of the 35 built themes (24 Dec).

**Release 222** put a theme's Refresh, Save and Share in one row on a phone. **Release 223** (branch rel223): the minute after a deploy was slow for
everyone (24 Dec 17:11 UTC: every request 6-30 s). The stall watch starts with the process now, not with the leader's jobs, and Python's own whole
collections are timed (GET /admin/memory `collections.all`, "whole collections since the start" in the log) and their survivors set aside. After
its deploy, read the stacks of the first two minutes: they name what is left, if anything.

**Release 224** (branch rel224): the slow minute after a deploy. Its cause was not the collections (2.6 s in all, R223's log): the day's instrument list was
read on the first page's request, once per page asking at the same time, and the old container was killed at once (no draining time), so the new
one led 55-60 s late. Now: one read at a time (`KiteService._inst_lock`); /health answers 503 "starting" on the host until `main.warm_first` is done
(45 s at most), so people are sent over only then; railway.json has `drainingSeconds` 30 and uvicorn 10 s for its last requests, and the shell execs
the server so the stop signal reaches it. Look for "startup: ready for people in", "Application shutdown complete" and "leads" within seconds of the stop.

## 0b. State at 20 Dec 2026 17:00 UTC (read after 0c)

- Live: Release 201 (main df0ca4d); Release 202 (PR 560: bank catch-up log line + Vite 8.3.7) in CI, merges itself on green.
- **The new engines serve everything.** rm199 (R198) deleted the v1 deck code (`deck.py`, `company_deck.py`, `guide_deck.py`, the v1_grade
  files). Modes are `v2` and `last_good` only; stored v1/shadow values read as v2. A missing input answers 202, then 404
  `figures_not_stored`; a failed build serves the last passing build, else 503 `deck_not_ready`. Build log lines still say "shadow"
  (wording only).
- Releases, 19-20 Dec:
  - R197: v1 design restored + page fill (`tools.page_fill`).
  - R198: rm199, lens200 (7 lens families) and int198.
  - R199: guide201, the beginner's explainer guide (8 pages, 91 drawn icons, PRIMER_VERSION 4).
  - R200: fix200 (list capitals, money map dropped from explainer guides, cash headline = chart points, gate W7).
  - R201: hist201 (quarterly `series` per lens measure, max 12 periods; one-time catch-up of 3 earlier filings per bank/insurer on the
    sector-metrics worker; per-period family median where 3+ hold it).
- Open:
  - Verify R201's catch-up fills (HDFCBANK showed 1-2 periods on 20 Dec; the exchange feed refused requests that Sunday). Monday
    04:30 UTC check: trig_01RVNr6tVCCWgM5bjkVSa8Sm.
- The repo's merge job (tests.yml `merge`) merges claude/* PRs once backend, frontend, browser and ui-lint are green.

- **21 Dec 05:00 UTC update** (usage at 97% for the week, resets Wed 10:30 IST; work may pause until then):
  - Live: R203 (51136a4); R204 PR 562 in CI. R204 adds per-quarter drop-out counts to the 'sector metrics earlier quarters:' log line, and
    HIST_V 2 so every bank/insurer is re-read. After it is live, open IN bank decks (GET) and read those lines: R203's reads kept
    0 earlier quarters for ICICIBANK, AXISBANK, KOTAKBANK and SBIN. Fix the cause the counts show. The exchange refuses the sandbox (403),
    so it can't be reproduced locally.
  - Lane web203 (worktree .claude/worktrees/web203, branch lane-web203, local, not pushed): the owner wants the web pages' charts drawn as
    native interactive web charts in the site's tokens (light and dark), at the page's text size, with no white panels and no scaled
    pictures. Report and next steps: scratchpad lanes20/web203-report.md. If the machine was replaced, the lane is lost: redo it from that
    brief (owner screenshots 21 Dec: HDFCBANK peers heatmap giant on dark; theme scatter tiny in a white box).
  - The daily deck check routine (trig_01DjGNGMQJvhKubk85yEkxWe) is paused to save usage; re-enable it after Wednesday's reset.
- **21 Dec 11:20 UTC (usage 99%, all work stopped until the Wed 10:30 IST reset):**
  - Live: R204 (0f40ea9): native web charts (web203), the a11y fix, bank history. HDFCBANK's NPA/CET1 now draw 5 quarters with the bank
    median.
  - R205 PR 563 (web205, the web pages polished on real data) is in CI and merges itself on green. After the reset: check the live HDFCBANK page
    (capital, quarters, assumes) in dark and light.
  - Leftovers: the assumes 6-row table duplicates the heatmap; RELIANCE's measures table is mostly n/a; flag strip bands; long line labels; the
    'earlier quarters kept' log counts after with_history (reads 0); a line chart's Table button on its own row; the bank waterfall's
    'sales' title.
  - Paused to save usage: the daily deck check (trig_01DjGNGMQJvhKubk85yEkxWe) and the 12h health check (trig_01EM7ja5RVaNqmcFUNMmsVR1).
    RE-ENABLE BOTH after the reset.
  - Then: the owner's "full deep check of everything".

## 0a. State at 17 Dec 2026 01:00 UTC (read before section 0)

- Live: Release 181 (main b7a01c6). All five company-deck phases are built and live, shadow-only: users still get today's company deck; the auto switch is OFF.
  - R176 widened measures (core on lens page, extended in appendix/guide). R177-178 phase 2 (full depth, price line). R179 phase 3 "What most investors miss" v1. R180 phase 4 (what changed, results-day notes stored only, company web page, theme roll-up admin-only, X-ray themes/cards). R181 phase 5 (annual reports: rules finder 10/day, quote-checked AI extract <= 4 calls/company/yr, 25/day).
  - Flags, roll-up, price-assumes sliders: COMPANY_FLAGS_AUDIENCE / COMPANY_ASSUMES_AUDIENCE = admin only.
- Theme engine v2 for users: hospital, private-bank, it-service, cement, insurance (all A 97). Telecom shadow (B 94).
- Owner standing OK (16 Dec): "do as per need no need to stop and ask for simple things". Still ask for: mail/Telegram sending, money, anything irreversible.
- Owner dropped: trader-session reply; lawyer read on SEBI.
- Open owner questions: send results-day note + weekly X-ray email? widen flags audience beyond admin?
- Next: (1) verify first live reads of filings (store kind company:filed) and annual reports (company:ar_sections, company:annual_reads) — readers were built on fixtures (exchange 403 in the sandbox); (2) recapture the 15 golden companies a few days after 16 Dec (kept closes need time), regrade; (3) then decide the company auto switch; (4) phase-5 done-when: 10 goldens citing real AR pages + owner spot check of 20 pages.
- Running notes: scratchpad lanes20/handoff.md (may be lost on machine replacement; this file is the durable copy).

## 0. Owner approvals, 16 Dec 2026
- **Switch to v2.** Switch hospital and private-bank to v2 once Release 171 (polish171: engine renderers for downloads plus 10 global
  fixes) is live and both decks read clean. Use `PUT /admin/theme-engine/mode`; rollback is one click.
- **Daily failure check** (trig_01DjGNGMQJvhKubk85yEkxWe, 10:23 UTC). It reads the engine's failures, groups them by cause and fixes the
  top causes through normal releases.
- **Parallel agents.** A few at once is fine; watch the usage limits.
- **Earlier pending items.** He said yes to the creator outreach and the BIMI item. Check which creator drafts are actually pending
  before sending anything, and tell him what goes out. The BIMI DNS record is his to add.
- **Research top 5 approved.** Go ahead, in this order (details in `research-picks.md`):
  1. "What most investors miss" inside the company deck. v1 from structured data; v2 reads annual reports in a yearly batch.
  2. "What changed", with a results-day note and watchlist alerts.
  3. Portfolio X-ray with flags and themes.
  4. The promise tracker in every deck.
  5. "What the price assumes".

  Facts only, never advice, no target prices. Wait for the owner's lawyer before charging for picks 1 and 5 if he raises it.
- **Kite Connect app** (paid, expires 19 Dec): the owner says it renews automatically.
- **Dhinesh's Pro year.** When dhinesh.nkt@gmail.com signs up, give him Pro for 365 days (owner OK). Run `scratchpad/grant_pro.sh` at each
  health check, then confirm to him in the same email thread.
- **Done 16 Dec:**
  - Releases 170, 171 and 172 are live (6804f1d).
  - Hospital and private-bank were **switched to v2** at 11:43 UTC (A 97, streaks 6 and 3). Downloads are now the engine's files.
    Rollback: `POST /admin/theme-engine/rollback` with scope theme.
  - The company golden set is captured. Its long history, segments and report card are null until phase 1 keeps them; then capture
    it again.
  - Next: company engine phase 1 (builders A and B, plan §11), then more themes into shadow.
- **In flight 16 Dec:**
  - Release 170 (PR #526): best-version serving.
  - polish171: builder, worktree `.claude/worktrees/polish171`.
  - Researcher: writes `stratlab/docs/engine/research-picks.md`.

## 1. Check state first (GET only, nothing else)
- `curl -s --cacert /root/.ccr/ca-bundle.crt https://stratlab-production-ca25.up.railway.app/health`: note the version.
- `gh api repos/prakul1982/stratlab/pulls/525 --jq '.state,.merged'`: Release 169 (sector KPI collector `app/intel/kpi_collect.py` +
  shadow build queue). Expected: merged and live.
  - If not merged: read its check runs (`gh api "repos/prakul1982/stratlab/commits/<head>/check-runs?per_page=100"`), fix the real cause,
    or use the one allowed re-run for a one-off browser failure.
  - Then ship with `scratchpad/ship160.sh`: set `SHA=<head>; PR=525`; it merges on green, never between 02:00 and 03:00 UTC, and waits
    for /health.
- Shadow grades: `python3 scratchpad/shadowcheck.py` (opens the hospital, private bank and it service pages, then reads
  /admin/theme-engine/switch/IN/<id>). Shadow themes (owner approved): IN hospital, private-bank, it-service, cement, insurance, telecom.
  - Last known (13 Dec 09:00 UTC): hospital A97, streak 2; private-bank A97, streak 1; it-service F (old build); the rest not built yet.
  - A theme needs 3 passing builds in a row.
- If the machine was replaced, the scratchpad is gone: everything is on GitHub (branch `claude/repo-setup-tdvo6x`, main).
  - The prod sign-in kit (`scratchpad/prod-kit/token.sh`) would be gone too. Ask the owner how to sign in again; never guess
    credentials.

## 2. Rules (owner's, unchanged)
- ONE builder (subagent) at a time; watch usage; the owner says when to stop.
- Every fix global, never per theme or company.
- Never weaken or skip a test. A test-expectation change needs the owner's explicit OK when the safety check asks.
- Production writes only with the owner's OK. Reads are GET only.
- Push only to `claude/repo-setup-tdvo6x`, fast-forward only. The Railway budget is $20/month: no always-on work.
- Commit trailer, exactly these two lines:
  - `Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>`
  - `Claude-Session: https://claude.ai/code/session_01QCGeNSveSSmNFs12Q4F29N`
- PR bodies end with the 🤖 Generated line, a blank line, then the session link.

## 3. Next work, in order
1. **Builder "serve"** (owner asked, 13 Dec). Branch from origin/main. Two parts:
   - **Best version served.** On every build, grade the candidates with the same checks: the new v2 build, the last good v2 build, and
     v1's deck (`theme_engine/v1_grade.py`).
     - Serve the candidate with no P0 and the highest score.
     - If every candidate has a P0, serve the one with the fewest P0, then the highest score, and flag the theme urgent in Admin.
     - v1 is served only when it genuinely grades better. Today v1 is F on almost every theme.
     - Grades: any P0 is F; score = 100 − 3×P1 − P2; A ≥ 95, B ≥ 85, C ≥ 70.
   - **Known-issues notice.** Shown whenever the served version has any P0:
     - deck cover (PDF and PPTX): "Under review: N known issues, listed on the last page";
     - a last page "Known issues": each P0 in plain words, with its page;
     - web page: a notice at the top, plus a "See known issues" list.
     - P1 never triggers it. It disappears by itself when a passing build is served.
     - Admin lists the themes serving with known issues, worst first.
2. **Read the live v2 decks myself**: hospital and private-bank (deck, guide and web page, from the theme's own page and
   downloads; the grades in `/admin/theme-engine/switch/IN/<theme_id>`; the v1 comparison route was removed in admin209), every page.
   - Fix anything wrong globally.
   - Then ask the owner to switch them to v2: `PUT /admin/theme-engine/mode` with `{"scope":"theme","mode":"v2",...}`.
   - Rollback is one click.
3. **Then:**
   - Ask the owner about a daily scheduled check: read the failure log, group by cause, fix the top causes through normal releases.
   - Shadow more themes in batches.
   - End state: v2 is the default for all themes, with the serving rule and fallback.
4. **Company deck, full depth, one click** (owner asked, 13 Dec). Today's company deck (`app/deck.py` `build`/`build_pdf`) is thin.
   - Goal: one click gives a complete deck for any listed stock, as deep as the theme decks.
   - Do it the way the theme engine does it: the same staged pipeline, gates and grades (`app/theme_engine/`).
   - Scope it after the theme switch (items 1–3), as its own plan in `stratlab/docs/engine/`, then build it phase by phase.
   - Contents: the business and how it earns, segments, 10-year financials and ratios with charts, quarterly trend, peers and
     valuation against them, cash flow and balance sheet quality, management and shareholding, risks and what moves the stock,
     filings and events, and a method/sources page.
   - Every figure is checked against its filing. One measure per chart. No empty or "continued" pages.
   - **"What most investors miss"** section (owner, 13 Dec): the point is real research in one click, including things buried in filings.
     For companies, and rolled up for themes ("which companies in this theme carry these"). Each flag is a fact with its filing,
     year and page, and what it means in plain words. Facts only, never an accusation. The gate holds any flag it can't source.
     Candidates, each read from annual reports, results, exchange filings and rating reports:
     - Related-party dealings growing faster than sales; loans, guarantees or investments into promoter-group companies.
     - Contingent liabilities and guarantees against net worth; large pending tax or legal disputes.
     - Auditor's report: qualifications, emphasis of matter, key audit matters, CARO remarks; an auditor resigning or changing.
     - Promoter pledge, and changes to it; insider and promoter selling; preferential issues and warrants; ESOP dilution.
     - Profit not turning into cash: operating cash flow against profit, receivable and inventory days rising faster than sales.
     - Capital work in progress stuck for years; interest or costs capitalised; depreciation or accounting policy changes.
     - Other income or one-off "exceptional" items that recur; tax rate oddities.
     - Standalone against consolidated gap (losses parked in subsidiaries); segment numbers reclassified.
     - CFO, company secretary or independent director exits; key managers' pay against profit.
     - Credit rating actions and their wording; customer or government concentration; order book quality.
     - Business updates the market overlooks: capacity additions, new approvals or licences, regulatory notices.
     Themes also get theme-level hidden trends: capacity coming on stream across the theme, margin pressure showing first in the
     smaller players, and where working capital is stretching.
   - **One-stop research: suggestions put to the owner, 13 Dec (awaiting his pick after the researcher below; don't build before he picks).**
     End state: 3 full decks for every user (theme analysis, industry guide, company deck). Suggested additions:
     - Recommended first:
       - "What changed": after each result or filing, a short update to the deck saying what's new, plus an alert for watchlists.
       - Promise tracker: what management said on calls and in reports against what was delivered.
       - "What the price assumes": a reverse valuation, plus bull, base and bear cases.
     - Others:
       - head-to-head comparison deck for 2–3 companies;
       - results-day note within hours of results;
       - who's buying and selling (funds, FIIs, bulk and block deals);
       - portfolio X-ray: a user's holdings, their theme exposure and flags across them;
       - ask questions of the deck, answered with filing citations;
       - an Excel model download with every number sourced;
       - links from a theme deck to each company's deck.
   - **Researcher before choosing (owner, 13 Dec):** before building any of the suggestions above, run one research agent (one at a
     time, read-only, web and our own data) to find the best things to build for a one-stop stock and theme research product:
     - what Indian investors pay for and complain about;
     - what competitors offer and miss (Screener, Tijori, Trendlyne, Tickertape, Smallcase, Value Research, global tools);
     - which filing-based insights matter most;
     - what our PostHog usage says people use.
     Output: a ranked list (impact, effort, fit with the three decks), merged with the suggestions above, in
     `stratlab/docs/engine/research-picks.md`. Then put the ranked list to the owner to pick.
5. **Open live findings:**
   - P&G Hygiene sits in packaged foods (should be personal care).
   - ITC's segments need a results-XBRL segment reader.
   - The Telecom map counts power-equipment makers (Exide, Shilchar, Skipper, Exicom).
   - MTAR is unconfirmed in defence.
   - Atul Auto's business update stopped arriving.
   - The insurance golden capture is a public one (14 body pages).
   - Memory since Release 169: Railway showed 1.57 GB, with an hourly peak of 1.85 GB, on 14 Dec 00:15 UTC. /admin/memory: rss 1318 MB,
     caches 155 of 256 MB, 464k lists (52 MB). Find what holds it (likely the KPI collector or the shadow builds' stores) and bound it.
     Restart only past 2.0 GB.
     15 Dec 00:15 UTC: Railway showed 1.75 GB but the process held only 1376 MB. The gap, about 380 MB and growing by about 130 MB a day, is
     outside the Python process. Look at files the app writes to the container's /tmp (temporary files count as memory there) and at
     page cache. /admin/memory does not report either yet; add them.
6. **Other:**
   - Meta ads end 15 Dec 23:59 IST (cap ₹2,500, about ₹979 left; never touch ad account 1941268029894819).
   - Creator outreach drafts need the owner's OK before sending.
   - Gmail BIMI needs a DNS record from the owner.

## 4. Key files
- Engine plan: `stratlab/docs/engine/engine-plan.md`.
- Design brief: `stratlab/docs/engine/design-brief.md`.
- Reports: `scratchpad/lanes20/*-report.md` (design, vet, ops, data, f4).
- v2 sample decks: `scratchpad/v2deck/round6/` (fmcg, it-services, private-banks), built from live captures.
