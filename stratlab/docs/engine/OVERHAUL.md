# The overhaul: plan of work from Wed 30 Dec 2026

Owner, 29 Dec: update all the pages as soon as possible; use parallel agents for the other work; launch reviews to find bugs and
fix them (text, padding, everything); check that every feature really works; use and show every data point we have; easy for
anyone, with the power an expert needs; Admin too; and fix the engine once and for all: no new deck, company or any other, may
print nonsense, and every deck must be fully correct.

Designs: RESUME.md 0f, all approved. Company, full analysis and theme pages: the full clickable pages. The parts check in 0f holds for every page.

## Where it stands (1 Jan, about 6 pm IST; read this first after a restart)
- LIVE since 4:21 pm IST: PR 622 (Release 265), main dbcd92892. No unanswered ask at the switch. Checked live: LASA (page back), HOS (says why no figures), statements of COALINDIA, VEDL, SIEMENS,
  AMBUJACEM, NIACL, VBL, LASA (11 to 12 years each, the note, quarters without growth over the change), CODI, CCM, FOA.
- NEXT, 266, two branches to join: claude/pages-266 (worktree ov-main, pushed): one page a company whatever series the broker lists it in (HMT-BZ, ETML-SM), the source's own yearly growth blank over a
  change of basis too, old Indian symbols on every part (ZOMATO), "a loss" not "gain-driven", a share without the broker's candles has the year its chart draws. claude/engine-266 (worktree ov-eng, LOCAL
  until FROZEN, the engine agent): causes repeating in the live known-issues list (credit line read span by span, rupees in US industry measures, cover shares, margins members, PANW obligations; IN utility and
  IN consumer staple have no passing build), then the step 5 reading findings (Quantum part name, Siemens under fuel retail, companies in the wrong part, whole-company sales wording, marks list).
- Then: reading rounds until two are clean in a row (India IT services, FMCG, US Software, Semiconductors next), review 4 of the whole site, clean-up.
- LASA is off the exchange's equity list (last trade 28 Dec): right that search and public pages leave it out.
- Daily deck check 1 Jan, 10:40 UTC: nothing new logged since 264 (08:45 UTC); the repeating causes before it are the engine lane's first item. Its old log file (lanes20/handoff.md) is gone: log here.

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

## When the owner types "update" (owner, 1 Jan 2027)

Always answer with all of these, short, in plain words: what is done, what is left, what is being done right now, how much time
everything will take, and how much of the plan is done (where we are, part by part).

Order of work while usage is short (80% of the week used on 1 Jan; it resets Wed 6 Jan, 10:30 am IST): Release 266 first, live and
checked; then the deck readings one at a time; the whole-site review and the clean-up after the reset. One agent at a time.

Railway's limit (owner, 1 Jan): never bring it up again. Railway mails the owner when it is reached and the owner raises it. The reminder is deleted.

## Scores (owner, 1 Jan: "when reviews are done, give me scores")

The next whole-site review has the same six customers as 25 Dec, each with a score out of 10 beside the old one, and a reader's score for each deck
read. 25 Dec: engineer 7.5, trader 7, beginner 6.5, taxpayer 6, analyst 6, investor 6; average 6.5. The overhaul's rounds 1 to 3 listed
faults and gave no scores.

## Target for the scores and the deck rule (owner, 1 Jan, evening)
- "I need every score above 9 at least. So work on that." Every one of the six reviewers at 9 or more. Scores stay honest; a reviewer is never told the target.
- Decks: a fix may never make another problem, and nothing big or senseless is left; small things are fine.
- State of the 25 Dec reports on the live site: most of the 30 main problems are fixed; speed was the real one left. In claude/pages-266: the Indian IPO list
  (and so the Calendar) is kept ready for everyone, and a theme page waiting to be made again is answered from its ready copy. The first open of a
  theme after a restart still goes the whole way (about 7 s while the server builds decks): measure after 266 is live.

## Admin's list, 1 Jan evening (owner: "I'm seeing some issues in admin")
Nine lines stood under Needs your attention; one was the owner's (new payments paused, on purpose). All fixed on claude/pages-266, live with 266:
- "49 subjects" were about 28 decks counted once per file. Now one deck, one count, in the "Being handled without you" list, never mailed. Two Indian decks (Utility, Consumer staple) have no version to open until 266.
- Left-out notes never closed: the night's clean look, or a whole page, closes them; listed decks are looked at first (half the places).
- Two real changes of 1 Jan put in the code: NSE quantity freeze limits (NSE/FAOP/78316) and BSE's Sensex/Bankex option charge (3,550 a crore; two secondary sources, BSE's own page refuses us).
- Ministry's 2027 release list answers 204 (nothing yet); Invesco refuses programs (asked weekly); Z.ai wants credit (others answer); the nightly check's job is not "bad" for what it finds.
- Rule kept: a job that failed after its retries still shows under Needs your attention.
After 266 is live: refresh the three saved answers and run Admin's own rules over them; expect one line.

- 1 Jan, 7 pm IST, the reviewers' "still to check" list, read on the live site: Infosys's promises and its ten-year tables, HDFC Bank's growth table and results date, /help#words, the tax page's jump and its basic-exemption line are right. Only "would you pay" (price, overnight paper options) stays a decision.
- 266 also carries: a company's last finished analysis at once while a newer one is made; an Indian company's page from its last whole read, the source read behind it (first opens of the day took 3 to 6 s). Time both after 266 is live.

### Visitors and buyers (owner, 1 Jan evening: "All I need is visitors and people buying the actual thing"; "Do whatever you want to do")
- ChatGPT opens our public pages live and sends people on: the movers, the S&P 500 list, India VIX, the F&O ban list, FII/DII, shareholding pages. 266: the index lists whole with sector, value and a file; Bing told daily (app/indexnow.py); visits to public pages no longer filed as robots.
- Next: the same look at the other pages ChatGPT uses (movers first), each with a clear next step that needs no sign-in; then see which one brings sign-ups.
- The sitemap stays whole (the 25 Dec idea of cutting it to 2,000 is dropped).

## Left for the deck engine after Release 266 (1 January 2027)

Decks with big faults still open (each needs a general rule, not a fix for one theme):

- US Software (5/10): most companies in one catch-all part; several in the wrong part; two companies' lines are mission statements; two counts of companies unexplained.
- India IT services (5/10): tiny shells drive the medians; a leftover part is named like the theme; five companies in the wrong part or theme.
- India FMCG (6/10): a holding company stands beside its own subsidiary; four companies that aren't FMCG are counted; 1 of 12 industry measures.
- US Semiconductors (6.5/10): the "grew fastest" title skips a faster part; the value map doesn't say which large company has no value; two companies misplaced.
- US Quantum computing: much changed in 266 (323 to 201 companies), not read since.

Rules to write: a size floor for medians; a part named like the theme becomes Other; a growth title names the fastest part; a map says which large company has no value; a mission statement is no line on a company; a holding company isn't ranked beside the subsidiary it counts.

Small: back pages titled only "Appendix"; "Other (3)" naming four parts; one column mixing 34% and 18.3%; a loose one-row table; a continued page without its heading; lens_season shares adding to 101.2%.

## Cashfree (Release 266)

`app/cashfree.py` (client, events), `app/plan_pass.py` (a plan for one payment), `components/PayPhone.tsx`, `lib/checkout.ts`, `lib/settleOrder.ts`. On only when CASHFREE_APP_ID and CASHFREE_SECRET_KEY are set; its events come to `/billing/cashfree`. With test keys on the live site only the owner can buy. Not yet tried against the real Cashfree.

## Update 266 is live (1 Jan 2027, 8:51 pm IST)
Merge d8761c5, no outage at the switch. Checked live: old names open the current company, search, S&P 500 and NIFTY lists with their files, Plans, Account,
Calendar, IPOs, company and theme pages on phone and computer, Cashfree's event address present and closed until its keys are set. Theme pages whole in 3 to 5 s.
To check after the next nightly run: Admin's list down to the owner's own line (the older entries clear when each job runs again), Bing's first daily send.
Seen 2 Jan, 5:45 am IST (next release): "Deal alerts: the exchange feed refused the request (403)" stands on the owner's list; an exchange's refusal is nothing
the owner can fix, so it belongs with the lines handled apart (app/autofix.py), as the fund house's and the ministry's do. Bing's first send went out (500 pages).
Daily deck check, 2 Jan, 3:53 pm IST (next release, first deck item): IN utility and consumer staple still serve no deck; their last graded builds are of
31 Dec, before 266's fixes. Cause, for every theme: theme_recheck.mark() holds no engine-code version, so a release that fixes the builder queues nothing, and
engine_nightly.served() skips a theme that serves none, so nobody tries it again by itself. Rule to write: a theme (or company) left with no deck that passes is
built once more after each new release, in the nightly run, before the sample. New since 266: one P0 only, LHX ownership page, a dagger printed after a name.
