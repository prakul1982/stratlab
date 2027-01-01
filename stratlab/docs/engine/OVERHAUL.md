# The overhaul: plan of work from Wed 30 Dec 2026

Owner, 29 Dec: update all the pages as soon as possible; use parallel agents for the other work; launch reviews to find bugs and
fix them (text, padding, everything); check that every feature really works; use and show every data point we have; easy for
anyone, with the power an expert needs; Admin too; and fix the engine once and for all: no new deck, company or any other, may
print nonsense, and every deck must be fully correct.

Designs: RESUME.md 0f, all approved. Company, full analysis and theme pages: the full clickable pages. The parts check in 0f holds for every page.

## Where it stands (1 Jan, about 3 pm IST; read this first after a restart)
- LIVE since 2:15 pm IST: PR 621 (Release 264), main 54dc39c82: India against filed totals (short years, excise and below-nil notes, no growth over odd years), five combined US companies answer
  "no figures, and why", L3Harris's missing part. No unanswered ask at the switch. Checked live: HOS, KPLT, ALOY, RTB, OPNW, GILLETTE, PGHH, ITC, ONGC, LASA, LHX, RELIANCE, HUL, TCS, SBIN, AMBUJACEM.
- NOW, for 265: claude/engine-265 (worktree ov-eng, local until FROZEN): Ambuja, New India Assurance and Varun net profit; shareholders' losses; growth over moved year ends and across two bases.
  claude/pages-265 (worktree ov-main, pushed, two commits, goes into engine-265): statements from the last stored read while the source is busy; no growth row on sales below nil; LASA has its page
  signed in; HOS and the like say why they show no figures. After it goes live: reading rounds of decks until two are clean in a row, review 4 of the whole site, clean-up.
- LIVE since 12:39 pm IST: PR 620 (Release 263), main d865499da: a year never read as a quarter (L3Harris, NatWest), losses keep their minus, changed year-ends, lines no longer left out by the
  checks, an old Indian symbol opens its page signed in. No unanswered ask at the switch. Checked live: LHX, NWG, NAMM, KG, WRLD, AAPL, MSFT, D, KDP, RDDT, ETOR, UWMC, TAJGVK, US aerospace. 260 US
  companies hold back some lines until their page is made again.
- NOW: claude/engine-264 (worktree ov-eng, local only until frozen): India against filed totals for about 150 companies (Garnet and Lasa first); LHX's and VEDL's flags page left out (N3, "looks
  at"); HOS, KPLT, ALOY, RTB, OPNW answer 502 on /statements where they should answer "no figures, and why". After it: two clean deck reading rounds in a row, review 4 of the whole site, clean-up.
- LIVE since 9:08 am IST: PR 619 (Release 262), main b8cc6f7bb: US cash flow, capex, dividends, interest, share counts by class; a foreign company leaves its theme two years after its last annual
  report, not at the turn of the year; the two missing US theme parts are back. No unanswered ask at the switch. Checked live: 37 companies' tables and 10 analyses equal the checked figures;
  1,495 companies hold back the changed lines until their page is made again (public pages: a few a minute).
- NOW: branch claude/engine-263 (worktree ov-eng, from 8afb98777) with the engine agent, plus claude/pages-263 (worktree ov-main, one commit: an old Indian symbol opens its page signed in).
  Found live, for 263: L3Harris's year read as its fourth quarter (sales blank, 12 months 39,550); KB and NWG newest year blank; check Z9 leaves out true "against a year before" lines (MSFT, AAPL,
  D); a held-back market value says "no count of the shares". Then half-yearly filers, changed year-ends, EPS guard, LION; then India against filed totals. PSKY and TAJGVK redirect now.
- LIVE since 4:11 am IST: PR 617 (Release 260), main 5d0df3b09: reviews 2 and 3, data gaps, texts, first opens. The switch had no 502 (69 asks through it, none unanswered): the health
  check, draining 30 and overlap 10 now stand in Railway's dashboard, not in railway.json (which the host stops reading on 1 Jan 2027). US semiconductors' first open: 2.2 s (was 12). The IPO
  list's first open is still 4 s. PSKY and TAJGVK redirect only after their page is opened or the next daily price pass.
- LIVE since 4:59 am IST: PR 618 (Release 261), main 0e565d9a3: US sales, net profit, EPS from each filing's own totals. No unanswered ask at the switch, no 5xx. Checked live: 37 companies' sales
  and net profit and 26 companies' yearly EPS are the checked figures (LANV live already reads its 2025 report). US semiconductors was made again in 2 minutes ("preparing" meanwhile). 2,453
  companies' pages are made again when opened, else 40 an hour by day, 120 at night: about two days; "-" until then.
- NOW: round 44 on branch claude/engine-262 (worktree ov-eng). Two more for it, seen in the live log: US aerospace's "Capital goods: their own measures" left out (N10, a rupee order book in US
  text); US semiconductors' "Chip equipment" part left out (N3 "ends on a joining word: on", from the credit "The line on").
- Round 44 (Release 262), its list: cash flow, capex, interest, depreciation (12-month margin blank for AMD, COP, RF, AAL, SOLS, AXS, GATX, GGAL), share counts; half-yearly filers, changed
  year-ends; a wider EPS guard; LION March 2023; India against filed totals (negative sales at Garnet and Lasa); the standing check and its cost; known-issues lines naming the P0; "$2.72 tn"
  against "$2.72T"; rounding under $10 m; margin titles naming an older year. Then reading rounds until two in a row are clean. Whole-set results and scripts: /tmp/hold/ov/r1.
- Review 4 (whole site) still to do: the last one was partial. Its open small ones: stock futures list at 768; 3 + 1 tiles on filings and Admin memory at 1024; group pages' title 40px low;
  "Latest quarter" for a half-yearly company; "Reported numbers as of" with none; Admin payments "Accepted" with no keys; and the list in review 2's report (split line on a sale, INR dividend file,
  one-row Compare with, /about hole, Settings i on its own line).
- For the owner's CA: Schedule FA's initial value at the purchase day's rate (two professional guides say so; the form's own words weren't readable from here).
- LIVE since 12:09 am IST, 1 Jan: PR 616 (Release 259), main 67956f8e1. Checked live: 18 pages on phone and computer, US Semiconductors (87 US-listed companies), the
  founding price gone from Plans at midnight, no errors but 15 seconds of 502 while it restarted (every release has them: worth ending). Memory held 0.88 GB before it.
  Not checked live: the Screener's list (its request is a POST, which the live kit blocks), the tax report's zero, own scan alerts, the DCF Excel. The first open of a theme
  after a restart took 16 seconds: for the speed pass. PSKY's public page is still a 404: Release 260.
- USAGE (owner's screen, 1:16 am IST, 1 Jan): the week's Claude usage is 72% used and may end this afternoon; it resets Wed 6 Jan, 10:30 am IST. Order until then:
  (1) engine round 43 in ov-eng (US sales, net profit, EPS; FROZEN by about 6 am) into claude/pages-260 (69fe29b49, holds data gaps, texts and review 2), full run, live, checked;
  (2) ov-sp (a stored theme's slow first open) and ov-r3 (review 3, cut to the parts review 2 couldn't check) if done in time, else Wednesday. Nothing half done: every step committed.
  Round 44 (cash flow, capex, interest, share counts, half-yearly filers, India's comparison, the standing check), more reviews and the clean-up: from Wednesday if the usage ends.
- Railway: the owner raises 25 to 27 themself when it is close (by the morning of 3 Jan).
- NEXT, Release 260 (`claude/pages-260`, local, worktree /home/user/ov-main): the data gaps (US IPO list from the SEC's registrations, every company on the widest map,
  index tiles on the exchange's close, old tickers) and every standing text checked are merged. It waits for the engine's round 43: WRONG ON LIVE, the revenue of some US lenders,
  insurers and property lenders and, found later, a year or a quarter of sales or net profit of about 1,085 US companies (300 to be checked by hand; a part or a double count in place of the filed total: Ally, Blackstone Mortgage, KKR Real Estate, Ladder, Granite Point, Cincinnati
  Financial 2022, some banks' single quarters). Asked for: the whole US set against filed totals, India too, a standing check, a slow rebuild of stored pages.
- RUNNING: engine agent (`ov-eng`, round 43 frozen alone, then 44 and 45: two clean rounds in a row wanted); a fresh confirming review of the whole site (`ov-r2`,
  twelve jobs). A round counts as clean only with no serious or medium fault.
- THEN: clean-up (branches, code, website), page-parts test in the full run, issue 371, one last look at every page.
- For a person: a lawyer reads the new Privacy and Terms lines and says whether help reports and invite notes may stay after an account closes; whether the alerts that
  need a saved address should also use the sign-in email; public pages for property trusts; SKK (now RNTZ) has no source for its rename.
- Creators: no paid promotion (owner, 31 Dec); the free Pro year only. Next batch picked, goes in when the queue is empty.
- Releases go as soon as the full run is clean, any hour but 7:30 to 8:30 am IST (owner, 30 Dec). Three agents at a time.
- Railway: the limit stays 25 (owner, 31 Dec): 22.20 at 12:14 am IST, 1 Jan; about 24.9 to 25.8 expected at the reset (4 Jan 4:55 pm IST). Read it morning and evening,
  tell the owner at least a day before it looks set to be reached, ask by 2 Jan if it is still tight. Grouped releases.

## Railway usage (owner, 29 Dec: "we need to check what's up with this Railway usage"): do this FIRST, before the lanes
Read on 29 Dec: get-bill says the period's use is past the plan's included amount and near the hard limit, and at the hard limit the
workloads go offline. Memory is about nine tenths of the cost, and the app alone about two thirds of it: it starts near 1.2 GB after a
restart or release and climbs to 2.3 to 2.4 GB within about a day, then stays until the next one. Processor use is small (about 0.13 cores).
1. Read get-bill again (limit, use, projection) and tell the owner in one line. The limit is the owner's to change, never ours.
   Owner, 29 Dec: the limit stays as it is; do not ask again unless the figures get worse. So the memory fix is the first release (after
   3:45 pm IST), use is read every morning and evening until the period ends on 4 January, other releases before then go out as one or two
   grouped ones, and until the fix is live the app is restarted outside market hours when it holds over 1.6 GB (the app only, never the trader).
   Reaching the limit stops every service, the trader too: if a day's reading says it will be reached, tell the owner at least a day before.
2. Find what grows: which caches and jobs hold memory between restarts (measure on a local copy, before and after each job); one general
   rule: every cache has a size cap in bytes and is let go when idle, and memory is handed back to the system after a heavy job.
3. Postgres (about 0.5 GB) and web (0.05 GB): check they need what they hold. The trader service belongs to another session: only report it.
4. Group releases: each one runs two copies for a few minutes and starts every cache cold.
5. Done when a full day stays under 1.5 GB with no slower first view, with a test for each cap, and an Admin alert before the limit is near.

Head start (29 Dec night, code and live log read; nothing changed yet):
- `app/memguard.py` already collects, trims and keeps `intel.net`'s caches under CACHE_BUDGET (256 MB). So this is not missing clean-up: the log line
  "the whole heap collected" shows each whole pass frees only 21 to 292 MB (28 Dec 22:30 UTC: 2,338 to 2,050 MB). What is left is really held, or is
  heap that is broken up: about 0.7 GB more after a day than after the morning restart.
- Suspects outside that budget (not proved): `swr._kept` (2,000 keys, no limit in bytes, kept a day), `xlsx_book.parse` (8,192 formula trees, all
  reference cycles or tuples) and the one at line 731, `shareholders.entity` (65,536 names), `data/calendar.py:15` (no limit), and the 28 module-level
  dicts named cache, memo or kept (`grep` in app). First step: a sizes line per cache (count, approximate bytes) on a local copy after a replayed day.
- Second fault, same place: each whole pass stops the whole site for 7 to 24 seconds ("the process stood still 12.6s", 29 Dec 14:47 IST). Less held
  memory shortens it; the pass should also never run while someone is on the site in market hours. Test both.

- Begun (draft PR 608, branch claude/memory-252, worktree /home/user/wt252): `swr` bounded at 48 MB and in the one budget; `memguard.say_sizes` prints
  "memguard: ... held by ..." half an hour after a start and every six hours. Next: read that line on live twice, some hours apart; fix what grew.

## Pause new payments (owner, 29 Dec: "stop accepting payment for now"): in the first release, with the memory fix
One switch in Admin, read by the server and the pages: while it is on, no new order, subscription, tax pass, deck or trial that needs a card can
start (the server refuses, not only the button), and every pay button on every page, phone and computer, shows one calm notice instead. Free
accounts, sign-in, existing plans, renewals already set up, refunds and the payment events stay as they are. Wording: the owner asked for
"technical issue"; suggested instead "Payments are paused for a short while as we update our payment system. Your account and free features
work as usual."; use the owner's choice. The founding price ends 31 December while payments are off: ask the owner whether to extend it.
Test: each way to pay refuses with the notice; turned off again, each works. Turn off once the new payment account is live.

## Order and lanes (at most 5 building agents at a time: 4 CPUs, 15 GB)
Step 0, main session alone, first: worktrees from origin/main; the shared blocks (outlined box, tile, date tile, row list, box that
opens, tabs, menus with Custom, bars, range, table that scrolls), the movement, the colours, and the side menu, with unit tests.
Commit to the integration branch `claude/overhaul`. Every page lane starts from it and never edits the shared files: it asks for the change.

| Lane | Work | Owns |
|---|---|---|
| A | Money and tax: items 1, 2, 4 to 7, 9 to 12 | `pages/money`, tax, holdings, X-ray |
| B | My space, account, plans, calendar, help, pop-ups: 13 to 16, 18, 19 | those pages |
| C | Trade: 21 to 25, 27 to 45 as listed under Trade | `pages/trade`, options, paper, backtests |
| D | Invest: 46 to 85 under Invest, with 26, 70, 71 | invest, research, company, theme, IPO, funds |
| E | Engine and decks (below) | `theme_engine`, `company_engine`, deck, guide, Excel code |
| F, when A or B ends | Public pages, then Admin (item 33 and all its other pages in the same blocks), moved pages for Google | public pages, `pages/admin`, sitemaps |
| H, last | Update and clean everything (below) | whole repository, GitHub, website texts |
| G, when C ends | The held work and the faults in 0f item 20 | per fault |

Rules for every agent: own git worktree and own ports; never `git stash`; never push to main; plain commits with the trailer; one
focused browser test at a time through a shared lock (`flock /tmp/hold/e2e.lock`), the full set in CI; test-world data only for
Admin; production is read only; no per-company or per-theme patch, always one general rule with a test; never weaken a test;
report: parts before, parts after, renamed, not done.

## Releases
No half-new site inside one space: a space goes live whole. Not before 3:45 pm IST on a market day, not 02:00 to 03:00 UTC. As many
spaces as are reviewed and green go in the same evening; the rest the next evening or before 9:15 am. Before each: pictures to the
owner with the boxes open. After each: check live on phone and computer, both themes, then real pictures. A way back: the previous
release can be put back at once if a page fails on live.

Old reviews and what is used again: docs/audits/REVIEWS.md.

## Reviews (fresh agents that did not build the page; each finding with page, size, theme, steps and a picture)
Per space before it goes live, then once over the whole site after the last release:
1. **Looks:** every address, phone 390, 768, 1024, 1280, 1440, 1920, light and dark, full and empty account, every box, tab and menu open:
   text touching or cut, uneven padding, holes beside boxes, wrapped titles, overlap, small text, sideways scroll. The automatic
   check (ui-lint, busy-lint) gains a rule for each kind found, so it can't return.
2. **Works:** press every button, menu, choice, form, download, link and sort; compare the result with the figures; back button,
   refresh, shared address, signed out, Free, Basic, Pro; errors and slow answers. page-parts test for each page.
3. **Data:** for each page list every field its answers carry and mark it shown, inside a box, or left out with the reason. A useful
   field left out is a fault. The same figure must be the same on every page and in the deck.
4. **Beginner:** a person who never invested does five jobs with no help; every word explained where it is used.
5. **Expert:** a daily trader and an analyst do ten jobs each; filters, Custom, columns, export, keyboard, saved views.
6. **Speed and access:** first view, memory under 2 GB, keyboard, screen reader names, contrast, less motion.
Fix by general rule, then a new reviewer checks again. A space is ready when a fresh round finds no serious or medium fault.

## The engine, once and for all
1. **See it:** one server log line and an alert whenever a new build is refused or crashes (theme or company, market, codes, subject).
2. **One door:** list every way a deck, guide, workbook, comparison, IPO deck, brief or X-ray report leaves the server (PDF, PowerPoint, Excel,
   web), kept copies included. All pass the same final check at the moment of serving; a test fails if a new way skips it.
3. **What the final check holds:** every printed number traces to a kept figure with its unit, period and company, and is recomputed
   from it; totals, shares and medians add up and count the same companies everywhere (page, deck, guide, Excel); each claim is
   backed by its source and date; each company belongs in its part by its own business; no empty slide or table, no $0, null, NaN,
   dash-only table, half word, cut or overlapping text, tiny table, symbol like a dagger, placeholder ("No companies are placed here"),
   or words that contradict the figures; one name and one count for the same thing; no advice; no supplier name.
4. **When it fails:** the faulty slide is rebuilt, or left out and said so. A kept older copy is served only if it passes today's check too.
   If neither passes, the page says the deck is being checked, no download is used up and no money is taken, and the alert goes out. Never a deck that failed.
5. **Prove it:** replay every saved theme (both markets) and at least 150 companies over all industries (banks, insurers, loss makers, new
   listings, holding companies, US and foreign filers), comparisons, IPOs and workbooks. Fresh agents read finished decks page by page as pictures and
   check figures against the filings. Each fault becomes a general rule with a test. Repeat with a new sample until two rounds in a row
   find no wrong figure and no wrong statement.
6. **Keep it:** a nightly check of a changing sample within the present AI budget, with an alert.
Known to start with: Gold miners US served old (cause not known); US-listed companies based abroad counted (owner's yes); hotels in Airlines;
Adani Power under renewables; lubricant makers in Automotive; Ally Financial in small community banks; "Non-bank lenders" twice;
the Gold miners deck's empty slides 3 and 5 and tiny slides 30 to 32; Transline IPO's double-counted shares; Infosys two yearly highs.
Not without the owner: more AI spending than today's cap, `flags_expect.json`, mail, prices.

## Held work (from the earlier reminders)
- Turn on again: trig_01DjGNGMQJvhKubk85yEkxWe (daily deck failures) and trig_01EM7ja5RVaNqmcFUNMmsVR1 (12-hourly health).
- Trend scan on a phone: "Filters" stays on the first line, everywhere. SKYD about $44bn, HONA, VYLR (task 64). US IPO list newer than 17 Dec.
  8 NSE companies missing from the widest map, SENSEX 24 Dec, SBIN ROE. US on par (task 42). Slow first open of the IPO list (7 s) and filings (3 to 5 s).
- Google: moved pages send visitors on (301), each by a general rule: renamed IPO addresses (/ipo/in/foodlink-f-and-b-holdings-india-4943,
  sagar-defence-engineering-limite, shriram-food-industry-red-herring-prospectus), weekly posts of renamed themes
  (/blog/weekly-airlines-and-travel-in-2026-w51, weekly-airline-and-travel-in-2026-w50), /stocks/us/PSKY to SKYD; an empty company sub-page goes to
  the company's page (AMBIKCO/peers, 500500/results, JKIPL/peers); find the public page that links to /stocks/us/ESMR and SWDR; check TAJGVK, EMBASSY,
  TECH, AES, KVUE, CMA are really gone. Then tell the owner to press "Validate fix".

## Update and clean everything (owner, 29 Dec: "we need to update everything and clean everything too, the GitHub, website and everything")
- **Code:** old page code, styles, parts, pictures and tests of parts that no longer exist, unused functions and packages; every package on its newest safe version; one place for each block.
- **GitHub:** README, SECURITY, FEATURES, change log and docs say the site as it is now, with new pictures; old notes put together; security alerts at zero; labels, description and topics; old
  branches (about 17 besides main, the working branch and the trader's; the seven `backup-*` of 28 Nov too): look at each, list what is not in main, ask the owner once, then delete. Not `claude/live-trader` or `claude/nice-tesla-bpdkm1` (other sessions).
- **Website:** help, FAQ, tours, feature list, About, plans, legal pages, blog, emails, share pictures, app pictures and names, sitemaps, page titles: all match the new pages; no dead link, no old picture, no old menu name.
- **Services:** unused services and settings listed for the owner; server storage and old files; jobs that no longer do anything.
Nothing a person made or can use is removed without the owner's yes.

## Payment account change (owner, 29 Dec: "we will soon change it"; do nothing until the owner says the new account is ready)

1. The new account passes its business check (KYC) and takes live payments; its business name matches the invoices and the legal page.
2. Seven plans made again there at today's prices (the names `RAZORPAY_PLAN_*` in `config.py`) after the owner approves the list; founding plans only if still sold.
3. A webhook there to our address with the events `billing.py` handles (including `order.paid`, `payment.captured`, `refund.processed`).
4. The owner saves the new key id, key secret and webhook secret in the server's settings, never in chat.
5. First count people with a live subscription on the old account: `billing.py` knows one account at a time, so cancelling, renewals and refunds for them break the moment the keys change. Either keep both accounts read until the last one ends (build and test that first) or, if there are none, change over directly.
6. Change over outside market hours; the owner makes one small purchase and one refund as a test. The old account stays open until every old refund window has ended.

## Saving
Every agent commits often; this file gets a line per finished piece under "Done". If the limit runs out, work goes on from here.

## Done
- 30 Dec: Release 253, memory and the payments pause (task G's memory step and the owner's pause), live and checked.
- 30 Dec: failure notices (the owner: some fifty a day): PR 611. A push to a draft tests nothing; the `report` label on a draft lists its failures once without red checks; ready for review runs the strict set. The overhaul's branch has it already. So: push the draft freely, take the label off and put it on again for a full list (about hourly), and mark ready only when a whole space is done.

### Where it stands (30 Dec, 6:40 pm IST)
- **THREE agents at a time** (owner, 30 Dec 9:50 pm: their own work is done; it was two earlier that evening). Photos once per finished page, only the tests a change touches, GitHub runs the full set, few full runs.
- **Live:** Release 254 (PR 612), small currencies' dollar rates; checked on the Full analysis of BCH, KB, PKX, EC, BBAR: P/E and P/B now sit beside the data supplier's own. The company overview page takes its ratios from the supplier and was never wrong.
- **Shared build** (PR 609, `claude/overhaul`): run on 88bb09b07: 13,247 server tests pass; browser faults left are two phone filter rows and the phone's scan page (Trade lane), plus R10/R29 in the layout check.
- **Finished:** side menu; My space; Money and tax; Invest built (wrapping up photos); the engine's steps 1 to 6.
- **Running (9:50 pm):** Theme page and the company page's 10 browser tests (`ov-p`); My space and Money review, then the centring rule in the shared blocks, then the Trade and Invest review (`ov-r`); engine review, fixes F1 to F4 and rounds of 10 decks until two are clean (`ov-eng`). Merged in `claude/overhaul`: menu, My space, Money, Trade, Invest, company, Full analysis, engine lane E.
- **11:10 pm:** Theme page built and committed (`ov-p`), its tests and the company page's browser tests being settled, pictures next. Centring rule R33 is in the layout check and the shared boxes are put right (`ov-r`). Engine: rounds 1 and 2 read (round 2: 18 decks and a workbook), faults fixed as rules, not yet a clean round (`ov-eng`). Railway $21.33 at 17:38 UTC, about $24.9 expected at the reset: next reading in the morning.
- **No waiting for a clock (owner, 31 Dec 12:05 am: "don't wait for 3:45 or anything … for releasing a new update. Nobody is currently using it").** A release goes as soon as its full run is clean, market hours included, and doesn't wait for pictures; the owner gets the pictures from the live site after. Only 7:30 to 8:30 am IST stays closed (the day's broker login and morning jobs run then).
- **12:10 am, 31 Dec:** My space, Money and centring review (`ov-r`) and the Theme page (`ov-p`) merged: 37c8367d4, full run started. `ov-r` reviews Trade, then Invest, then what its first report did not check (light theme, pop-ups, keyboard, slow loading, every field sent is shown). After the release every stored theme is made again on its own, one at a time with a minute between (`theme_recheck`), as after earlier engine releases; no AI map is written.
- **Paused, work kept in their folders** (patches in `/tmp/hold/ov/wip-*.patch`): deck reviewer (`ov-eng`), My space and Money reviewer (`ov-r`). One comes back each time a place frees up.
- **`ov-p` is paused, don't merge it yet** (last commit 2886560fa is half done). Company page built, checks open (parts, layout, older browser tests). Full analysis written, never opened in a browser: update the unit tests that name the old layout, look at it, fix the "Operating margin" heading (10px off at 1280, US AAPL), test "No period named". Then the parts and layout checks for both (before copies in `/tmp/hold/ov/p/before/`), then the theme page, with "No companies are placed here."
- **Then:** F public pages and Admin; review of Trade and Invest; G held work and faults; H clean-up of everything.
- **Invest: the owner saw the real pictures and said "looks good to go"** (30 Dec, 6:50 pm). Its small faults are in `/tmp/hold/ov/r3/INVEST-SEEN.md`, for the review.
- **Everything centre aligned (owner, 30 Dec 9:45 pm: "keep in check that keep everything center aligned").** In every box, on every page and size: the icon, the words and the buttons share one middle line; a box standing beside a taller one has its contents in its middle, with equal space over and under; a button's words and icon sit in its middle; figures in a row of tiles stand on one line. Paragraphs still start at the left and a table's figures keep their column. Tables, heads, folds and switches are held by the layout check already (R28, R29, R31); boxes with an icon and buttons get a rule of their own, run on every route.
- **Shown to the owner:** real pictures of My space and Money (6 pm), Invest (6:45 pm), Trade (7:50 pm, approved from its real pictures 8:10 pm), company and Full analysis (8:55 pm, approved 9:45 pm; faults in `/tmp/hold/ov/r3/COMPANY-SEEN.md`; Trade's faults seen in `/tmp/hold/ov/r3/TRADE-SEEN.md`). Before any space goes live the owner sees its pictures with the boxes open.
- **Tests:** a push to the draft tests nothing; take the `report` label off and on for one full run that stays green, then read the logs.
