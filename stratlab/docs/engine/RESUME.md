# RESUME HERE

Kept in the repository (stratlab/docs/engine/) so it survives a machine restart. The scratchpad copies of the reports may be gone after a restart; this file, the engine plan and the design brief beside it are the durable ones. The production sign-in kit is machine-local and holds a secret, so it is NOT in the repository: after a restart, ask the owner how to sign in again (never guess credentials).
 (written 13 Dec 2026 ~09:40 UTC, before the usage pause until Wed 16 Dec 10:30 IST)

Read this file first, then act. Do not re-derive state from the long handoff log; it is history only.

## 0d. State at 25 Dec 2026 12:40 UTC (latest; read before 0c)

- Live: Releases 229 to 232 (PRs 586, 588, 590) and the private Pro links (PRs 587, 589, 591, another session's work).
- PR 592: Release 233 (the people we write to are read from the server setting `OUTREACH_PEOPLE`, never from this public repository) and Release 234
  (pages of companies with no annual report build again; a new parent company is matched to its old registrant by ticker; depositary shares of a
  preferred series are not the common shares; no hole beside the phone's buttons while the analysis loads).
- After it is live, check: SYY, HONA, MCD and ACGL on the US map; the outreach status counts.
- Release 235, in the same PR: `/streak-alternative` (backend/app/streak_page.py), for people who used Zerodha's Streak. The owner said yes on 25 Dec
  ("Do both": the page, and the approved creator email to 31 more creators from Monday 28 Dec; they are in `OUTREACH_PEOPLE`, 94 creators now).
- Next: the scoring round (six test customers) and the US on par with India.
- Release 237: dividends rule 2 (`app/dividends.py`). India: a payment is special only by the exchange's word, never by its size (TCS's yearly final made its
  yield 1.41%, it is 2.67%). US: a larger final paid every year is regular (HSBC), and so are payments that vary or come as a second line (Petrobras, Itau,
  Bradesco); Costco, CME, Buckle, Progressive and Old Republic keep their specials. Checked on 67 companies' real lists. Stored pages are worked out again when opened.
- Release 237, also: a foreign filer's page built while the SEC was too busy to give its report (`ads_unread`) is built again within the hour, not after
  days (Arch Capital had no market value; CAP_CHECKS 3 puts such pages first); a quarter with no depreciation no longer breaks a US page's build
  (`sec._da_quarters`: Concrete Leveling, Boty); a busy home-listing read is asked again in 10 minutes, not 12 hours. The S&P 500 list (`app/data/sp500.json`) is of
  25 Dec 2026: 8 members in, 8 out since October. It is a committed file, so refresh it every quarter; a member that was bought leaves a hole in the US map. A new member's tile no longer waits
  for the next daily run (Release 238, `heatmap.group_missing`: read behind the answer, up to 24 a group, both markets).
- **US share counts (Release 239).** The SEC's company facts leave out a cover page that counts shares per class, so a count can stop
  (Skydance: November 2025's after its Warner Bros. purchase). One more than 150 days older than the newest 10-K/10-Q is read from that
  report's cover (`sec.newest_cover`). A company in its first year (`sec.FIRST_YEAR`: no annual results yet) has a market value from its
  newest report's cover (`sec.first_shares`), on its page, the map and the screener; the page says why the figures are missing. The start's early answers (`/me`, `/notebooks`…, `lib/api.ts`
  `takeEarlyMe`) are used only by the app's first read of that path and never after a write: a late one was given to the refresh after a payment or a price
  change (found by a browser test that failed once).
- Release 236, the scoring round's fixes: `docs/audits/2026-12-25-scoring-round.md` (repository root) lists every finding and its rule. Theme page answers:
  `theme_routes.for_page` (WEB_UNREAD: row fields no page reads; the page's type `DiveRow` must never name one) and `_READY` (the finished answer of the 16
  themes read last, used only while the kept page, its map, the engine's versions and the newest close are unchanged). `branding.public_text` drops a server
  setting's name for everyone but the owner (`for_the_owner`: /admin and the payment provider's address).
- Release 236, figures: US depreciation and amortisation is whole or EBITDA is not given (`intel/sec.py` `da_lines`); India's purchases of fixed assets are
  as filed or not given (`deepdive.py`, `data_rules.py`); promises settle on the measure they name (`report_card.py`, SCORE_MIN 5); "not found" is one
  wording (`data_rules.NOT_FOUND`); a median that speaks for few prints "few" (`aggregates.speaks_for_few`); order books are read from a company's own
  opening remarks too (`intel/kpi_collect.py`, at the collector's next lookup). Demergers: `app/demergers.py` (`hold` before a test of a whole group).
- Release 236, theme placements (membership 14, no rules bump; the customer's report on Defence, Paper, Airlines, Semiconductors and Biotech): new rules
  in `app/intel/theme_kinds.py` only (`outside`: another main line, a business left, no chip of its own, no biotechnology company; `halves_of`: a size
  word in a part's name holds for every company; `plain_part`: the name a part is shown under, the stored map keeps its own). Replayed on 21 golden themes
  and 5 live captures. Largest part and company: `docs/sections/base.py` (`sized_layers`, `largest_companies`). `/decks/india-defence.pdf` in the
  frontend is a fixed file: replaced in Release 237 with the deck of 25 Dec 2026, and never by itself.

## 0c. State at 23 Dec 2026 23:15 UTC (read after 0d)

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

- Release 231 also (25 Dec): the first pass of `screens.Indexer` after a deploy saves the screens' index at its start. Before, a page built since the last
  saved index was in it only in the memory of its process, so a deploy lost it from the market map for up to half an hour (Everpure's market value).
- Creator hunt (25 Dec): the old scratch folder with hunt.py, the skip list and the spreadsheet is gone; a rebuilt script read about 300 YouTube pages in
  two minutes and YouTube answered with a CAPTCHA, so it was stopped with nothing added. Don't get around it. The proper way is the YouTube Data API
  (a free key from the owner's Google account); the people already written to are the server's private setting `OUTREACH_PEOPLE` (Release 233: the repository is public, so never in a file here).
- Release 232 (25 Dec): the sample deck is made again when a release changes how pages are drawn, not only at a newer close (Release 230's decks had no
  symbols beside figures, the sample still did, and Christmas Day has no close). Each kept deck records what drew it (`files.drawn_by`, meta "drawn");
  `theme_routes.refresh_sample` compares. `/decks/india-defence.pdf` (a file in the repo, linked directly) is that day's sample; it does not renew itself.
- Release 231 (25 Dec, the owner: "how would I know there is a theme guide unless I click on download?"): a theme's and a company's files are named on the page
  itself, a small box each, its formats as buttons of one size (`kit/DownloadShelf.tsx`, the industry guide first), no Download button. The owner sees a picture of it before it ships. Open for task 42: the US medical devices theme's build of 23 Dec was held at C (D24: a
  figure for 3 of the 15 medtech measures), a B is served.
**Release 230 (25 Dec, the owner's notes).** No symbol is printed beside a figure anywhere (§ ◊ ‡ †): `figures/marks.py` holds names in words, both engines'
docspec versions bumped (theme 19, company 28), gate F4 finds one that comes back; a flagged figure is in "Figures to read with care" with why. The
Download menu is a card a file (`kit/DownloadMenu.tsx` DownloadCard): what it is, then PDF / PowerPoint / Excel; a sheet on a phone. Large companies with
no market value (IndiGo in the owner's picture; read off the live heatmap on 25 Dec: 6 members of the NIFTY 500 and 9 of the S&P 500, besides trusts and
second share classes). An Indian company with a high price to book or to sales keeps its value when its sales (₹250 cr or more) and its own equity bear
it out (`stock_pages.sales_backed_in`: IndiGo, Nykaa, FACT, Max Financial, PTC Industries, Cupid). US averages filed in millions are read as such
(`sec.build`: McDonald's); a new parent company with no annual report takes the reports of the registrant the S&P 500 list names (`sec.predecessor`,
`index_registrant`: Sysco). A page of a business of that size with a price and no market value is built again right after the pages behind a report
(`stock_pages.cap_gap_due`, CAP_CHECKS: Colgate, Clorox, Gartner, Arch, Everpure and SBI Cards were waiting for someone to open them). Honeywell Aerospace
has no annual report yet. After the deploy read GET /invest/heatmap?market=IN&universe=nifty500 and ?market=US&universe=sp500 again.

**Release 229** (25 Dec): a ₹99 deck isn't refunded once one of its files is downloaded (`deck_pass.downloaded`, `refundable`; Admin's table says so); decks bought
before 26 Dec keep the 7-day terms. Plans (once a person) and the tax pass follow the same rule: `refunds.py` notes every deck, Excel and tax file sent
("file:deck", "file:tax") and answers Admin → Money's "Can this be refunded?". The sample deck: decks up to 3 MB are kept (`computed.KIND_MAX`), and
`library_admin.old_decks` never gives the cleaner the one visitors are offered. The calculator's Excel download is at its top.

**Release 228** (25 Dec): `members_filed.tick` reads up to 6 companies a turn, 160 a day; `routes.with_page_close`: a US page whose quote couldn't be read shows its
public page's last close (NVIDIA, a minute after a restart); the US results days list companies the app has a page for, largest first (`concalls.us_rows`); "Hybrid"
right in the funds list; a theme's kept headlines are read again behind the page once 8 hours old (`theme_routes._news_read`: they were kept for the map's whole life). **The machine was replaced on 25 Dec**: the live test sign-in is `POST auth/v1/otp` for the StratLab mailbox, its code read from that mailbox
(owner's standing OK, 24 Dec), the session kept in the scratchpad only; production reads stay GET.

**Release 227** (branch rel227, 25 Dec IST; what the reviews of 24 Dec left): a US company's quarterly earnings a share put on one share count across a split
(`intel/sec.py` `share_splits`, `one_share_basis`: KLA's P/E); `stock_pages.pe_missing_why` says why a P/E is missing, on the public page and in the app; a book
value below zero gives no ROE and no P/B; `earnings_filed` names the newest filed quarter the estimates source hasn't reached. **`theme_engine/figures/members_filed.py`**:
an opened theme's counted members have their filed lines read in the idle turn (60 a day, each once in 30 days, no AI), so gross margin rests on all of them, not
only the companies whose own deck somebody opened. `main.price_status_page`: while the broker's login is off (each morning until about 8:00 IST) the full analysis stands on
the page's own candles, not the fundamentals source's whole-rupee price. US calendar: next year's CPI and jobs dates (`market_events.read_bls_year`), New York days
and times. Crore in lakh on the yearly charts.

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
- **Release 226 (24 Dec 2026):** notebooks and options (a verdict lists its rules and brings them back; tests between two dates, `start`/`end` on a run;
  buy and hold's worst fall), the screener's promoter holding, profit growth and five-year growth (`screens.RANGES`, `INDIA_RANGES`), "Value it yourself" for
  a bank on book value (`dcf_inputs` basis "book", `lib/dcf.ts` bookValue, the Excel sheet's own sum). Release 225 went live 22:28 UTC the same day.
- **Release 225 (PR 582, draft while the lanes finish, 24 Dec 2026):** six reviews of the site as customers and an engineer (reports in the session's
  scratchpad `review225/<name>/report.md`), and their fixes. On the branch: monthly updates read by the line's own words (`biz_updates.now_and_before`), prices as
  traded on the chart and in the year's change, ten-year growth, index and VIX closes past midnight (`company._with_today`, `vix.feed_quote`), the SME IPO
  minimum (`ipo.min_lots`), "Your market" (`prefs.market`, `lib/homeMarket`), failed reads said so on My space and Trade home, `what_it_does.py`, `lib/recent.ts`,
  the auction by its day's timetable (`closing_auction.read_hours`), Chartink alerts (`signals._from_chartink`), group names (`groups.shown_name`).
  Lanes to merge: `lane-fig225` (figures agree), `lane-place225` (theme parts), `lane-tax225`, `lane-speed225`, `lane-clean225`; `lane-trade226` is Release 226.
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
- **A creator's promised Pro year.** Who it is, and the address, are in the private hand-off notes, not here. When they sign up, give Pro for 365 days (owner OK). Run `scratchpad/grant_pro.sh` at each
  health check, then confirm to them in the same email thread.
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

## 3. Left from 13 to 15 Dec
Items 1 to 4 (best version served, the switch to v2, the company deck in full, the research picks) are done and live; their text is in this
file's git history before clean225.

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
   - Creator outreach drafts need the owner's OK before sending.
   - Gmail BIMI needs a DNS record from the owner.

## 4. Key files
- Engine plan: `stratlab/docs/engine/engine-plan.md`.
- Design brief: `stratlab/docs/engine/design-brief.md`.
- Reports: `scratchpad/lanes20/*-report.md` (design, vet, ops, data, f4).
- v2 sample decks: `scratchpad/v2deck/round6/` (fmcg, it-services, private-banks), built from live captures.

### 0e. Release 241, the graphics round (owner, 26 Dec 2026, about 1:30 am IST)

**ORDER OF WORK (owner, 26 Dec, about 3:45 am IST: "segment all this work and do it one by one. Don't do everything together, else it will just fuck the limits"). At most two builders at once.**
1. Release 240 (PR 597, branch rel240, worktree /home/user/wt240): green, merge, check live.
2. Automation and weak spots (branch auto242, worktree /home/user/wt242): every row of the data list's "Weak spots" and "Needs a person" the code can do; own release, before 241.
3. Pages already started, one builder at a time, to the calm rule + "Custom…": web241a (1-5, 14), web241b (6, 7, 23, 8, 9, 10, 19, 25, 20), web241c (12, 15, 24, 17, 11, 18, 21, 22, 16), web241d (53 half done, then 55 + email, 71, 73).
4. Admin (drawings 79-81 approved: "nice work… just give me as many data points in admin as you can, every data point of everything").
5. Remaining approved pages 42-52, 54, 56-70, 72, 74-78, public company page 83 (approved).
6. Decks: deck241theme (3 red tests, tables right behind their slide, 13 themes' quality check left), then deck241company (done, 1,664 passed; conflicts in 5 files with the theme branch).
7. The final numbered set of photos of the real build for the owner's yes; only then Release 241 merges.

**Owner, 26 Dec, about 3:55 am IST, before going to sleep:** no small questions ("don't ask me for small things like custom button… go ahead, do it"); pictures wait for tomorrow; "finish the work… majorly, you know what I want. If you want, you can implement it also. We can change it again tomorrow. Up to you." So finished and fully checked redesign pages may go live without waiting for the picture set; the picture set is still sent to the owner afterwards. Prices: find free second sources for the US and for India's major prices (Yahoo is fine for major Indian prices; look at what NSE and BSE offer, including any MCP server). There is no alternative to the Zerodha account for now.

**Price sources, looked up 26 Dec:** NSE has official MCP servers (daily prices, and live 1 to 3 minutes late, no key), but two write-ups say its terms exclude commercial products; NSE's own page answered 503, so read its terms before any use. No official BSE one found. No free US source found whose own page clearly allows display on a commercial site. Finnhub's terms (read on its page) say its plans are for personal use unless stated otherwise, and we use it today for US company data: the owner must be told and decide. Building instead: Yahoo behind Zerodha for major Indian prices on read-only pages; our own last kept price with its date behind Yahoo.

**The calm rule (owner, 26 Dec, after the first real builds):** the important parts are cards that are always open and the less important ones share one card of tabs, first one open, "How these figures are made" a link at the foot (components/viz/Behind.tsx: a row's `open: "wide" | "main" | "side"`, none = a tab; `now` = what a part holds right now, always readable; changed the same afternoon on the owner's word: "the important things are always shown and the non-important things can be interchangeable"; tables started closed before); one row of at most five drop-downs + "More filters" and chips (FilterBar); one button per job, page buttons top right (CalmHead, PopButton); no lone or doubled buttons on any page. **Custom everywhere:** every filter with fixed steps of a number, date or period ends with "Custom…", worked out exactly. **IPOs:** split by stage (upcoming, open, closed, listed), every name opens its own page. Approved: screener, IPOs, dividends, Admin, public company page.

The owner's picks, from pictures shown first: **company first card** = price and returns on the left, the year's line on the right, six figures,
the downloads row; **theme first card** = the middle company's year and its returns against the index on the left, every company as a circle
(size = market value, place = 1-year move, line = the index) on the right, "What it's made of" band, six figures, the downloads row.
"Probably we should add these kind of graphics in our deck too" and "do this to our whole website and everywhere else where it's possible".
Order: the two cards; the decks (theme, company, comparison, guide), drawn by our code with no AI call; then the other pages, pictures in batches
before each goes live. One shared set of graphics: `frontend/src/components/viz/` on the web, `backend/app/theme_engine/viz/` in the decks.
Local branch `viz241`, on top of `rel240`.

**Live (26 Dec, 7:05 am IST): Release 242 (PR 598, da1903118):** every job watched (`job_watch.py`), kept last prices, daily official rates with "Use this", second mail
service, memory given back when it has grown (`memguard.deep_due`). Order from here: pages one builder at a time (web241a merged first, then web241c, web241b, web241d),
Admin, the remaining pages, decks (deck241company + deck241theme), then the numbered picture set for the owner. Finished, fully checked pages may go live before the pictures
(owner, 26 Dec). Finnhub's terms say personal use only: the owner decides (analyst ratings, estimates, surprises and logos have no other source).

Reviewed 26 Dec, 7:15 am IST: deck241company's gate changes (L6 lets a table open the page behind its own section's picture; P1 reads what is missing from the deck's shared blocks;
N3 reads a block's page title whole) are narrow and its moved tests guard the same faults. It merges together with deck241theme, not before.

**Release 242, first morning (26 Dec, 7:57 am IST):** small savings, EPF, FINRA fee, tax news, SEBI circulars, PPF, SEC fee, NSE lots all read; BSE's notice list refuses our
server too (403), so its row stays an error until another way is found. Memory 0.97 GB an hour after the start.

**Release 243 (PR 599, claude/ipo-names-243):** an IPO SEBI's list names a little differently was a second, empty row and a false Check mailed to the owner. When web241b's IPO page
is resumed: its counts must be read after this (3 "filed" rows fewer).

**Release 240 (26 Dec, about 3:20 am IST):** draft PR 597, on its own branch (`cat /tmp/b240`, `claude/release-240-...`), because the shared branch holds the 241 work.
Phone lists, no default stop, and "Alert me" on a notebook's own rules (`backend/app/rule_alerts.py`, `components/RuleAlertButton.tsx`). Pictures of
the alert box were sent to the owner; it stays a draft until his yes, then mark it ready (it merges itself when green) and check it live. `rel240` is merged
into `viz241`. Side-by-side pictures 42 to 78 were sent too.

**The owner's answers on 42 to 78 (26 Dec, after 3:30 am IST): ALL APPROVED, "if everything is there"** (same rule: picture on top, every data point kept). Notes by page:
- 42 company overview: is the price chart there? It must be. 43: the deck downloads stay as they are; the page only summarises.
- 53 one fund: pull everything the fund house publishes each month (every holding with shares, value, weight and the rest) and link the document.
- 55 today's brief: the emailed brief should look the same as the page.
- 69 closing auction: is it still relevant after the rule change? Check it; remove it only if it isn't.
- 71 one IPO: everything the DRHP and RHP give.
- 73 backtest of a screen: everything; the Run again and Reset buttons are placed oddly, fix them.
- 75 X-ray of holdings: on the phone too. 76 to 78: phones matter less than laptops, but nothing may be cut off and spacing must be right.
- 240: the owner said "Put 240 live" (26 Dec, about 3:30 am IST). PR 597 is ready and merges itself when green; then check it live.

**The owner's answers on pages 1 to 25 (26 Dec, about 2:30 am IST).** The rule for every page: **the new picture on top, and everything the page
already has stays on the page below it.** No data point, filter, download, tab, formula or option is removed or hidden behind a Table button; only how
the main data is shown changes. Expert level: "don't make them beginner friendly", every figure an expert needs. Filters are always on show, look like
drop-downs, and act on the picture and the table together.

**The gate (the owner, about 3:30 am IST): "when done, give me final designs for everything for a final yes, and then you can just make them and
implement them."** So every page, card and slide of Release 241 is built on `viz241`, photographed from the real build (light and dark, phone and
computer), and sent as one numbered set. **Nothing of 241 merges before that yes.** Release 240 (his four picks) doesn't wait for it.

**Level (the owner, the same night):** "maximum level of filtering, maximum level of a person can personalize how he wants to see a certain type of data", but
"don't make it so complicated that a beginner also can't use": just above intermediate. So: the first look is one clear picture with good defaults; every control
is on show in one filter row (drop-downs that name their current choice); where a picture has a choice to make, its own small controls say Place by, Size by, Colour by; the
table under it sorts by every column, picks its columns and exports what is shown; a person's choices are kept for their next visit and in the page's
address, with one Reset. "As many data points as we can in a single place, not in a cluttered way, in a very visual form."

| Page | Answer | Must also have |
|---|---|---|
| 1 Invest home | build | the shortcut boxes stay (top or bottom) |
| 2 Market breadth | build | the full table of measures and every chart below |
| 3 Movers | build | the filter bar, the table, CSV |
| 4 Sectors | build | the rotation map too: a switch between the two views |
| 5 Flows | build as drawn | everything else below |
| 6 IPOs | build | tabs upcoming / open / closed / recently listed; the IPO alert named plainly |
| 7 Calendar | build | its filters on show |
| 8 Mutual funds | build | its filters on show |
| 9 Business updates | build | kind and year as drop-downs that look like drop-downs |
| 10 Business groups | build | more periods, or a custom one |
| 11 Compare | build | never a ready pair: boxes to put companies in, a "?" outline until then |
| 12 Screener | build | every filter, and the formula option in plain view |
| 13 Map a theme | **no: leave the page as it is** | |
| 14 Market mood | build | every data point still there |
| 15 Positioning | build | every contract number and every filter below; expert level |
| 16 Trade home | build | |
| 17 Strategy library | build | the whole filter bar |
| 18 Rates | build as drawn ("the best one") | the rest below |
| 19 ETF prices | build | the filters on show |
| 20 Margin funding | build | |
| 21 Test a SIP | build | |
| 22 Net worth | build | |
| 23 Dividends and splits | build | every data point exactly right: people use it for tax filing |
| 24 Options builder | build | every option, leg, time, stop, target and paper trading still there |
| 25 Stock lending fees | build | a person can also see their own shares' lending fees |

Deck slides 26 to 39: **all approved** (26 Dec, about 3 am IST: "this is how the decks should be properly looking"). Same rule: "check every data point
is present there and no data point is left out". A figure that leaves a slide for a picture stays in the same deck, on the slide or on a full table slide
behind it. The engine draws every deck of its kind this way, both markets, with no AI call.

**Live (26 Dec): Release 243 (PR 599)** one IPO is one row however SEBI writes its name; **Release 244 (PR 600, 0299897, 10:12 am IST)** the company and theme cards and six market
pages (Invest home, Movers, Breadth, Sector rotation, Flows, Mood), looked at live on a phone and a computer, India and US. With them: shareholder pages read only the holder's own
companies in one read, positioning's cache is 32 MB (the memory build-up of 25-26 Dec). Typed dates on company moves work once the first daily run after the release has stored closes.

**Release 245 (branch viz241, being made ready):** (1) Admin in seven groups, 51 pages, one list (`frontend/src/pages/admin/places.ts`) behind the menu, the search box and Home; old
addresses and mailed links land on the page that took over (`moved`); jobs drawn on a clock (`backend/app/job_clock.py`) with two weeks of runs kept (`job_runs.py`, setting `job-runs`);
Payments lists every payment (`/admin/billing/activity` `payments`). (2) The US IPO list reads its calendar in small steps with a pause (`ipo.read_calendar`), with a source row
"US market calendar": the live list was last read on 17 Dec. (3) Heatmap to the calm rule with Custom. (4) web241b's pages 6, 7, 8, 9, 23 and web241c's 11, 12, 15 to 18, 21, 22, 24, merged. Next: web241b 10, 19, 25, 20 and the issue price of new listings; web241d 53, 55, 71, 73.
Also in 245 (added 26 Dec): Business groups, ETF prices, Stock lending fees and Margin funding (`web241b`); a new listing's issue price comes from the exchange file's previous close on its first

**Release 246 (branch `rel246` = 245 + `deck241theme` + `deck241company`, 26 Dec):** the approved deck slides 26 to 39: covers, value map, profit pool, past year, one part, one company, how the parts connect, the company deck's hills / hundred coins / peers, the comparison's panels, the guide's 100 and dial. Theme docspec 21 + layout 16, company docspec 30 + layout 12: both kinds of kept deck are redrawn once, no paid stage. Slides 29 and 31 appear only where prices are kept. PowerPoint draws flat (no template shadows). A part's five years need companies with half its revenue (`depth._speaks`).
Also in 246 (`web241d`): pages 53, 55 (page and emails from one list, `newsletter/pictures.py` + `draw_email.py`), 71 (`ipo_more.py`), 73 (`screen_backtest.py`; the backtest is the Screener's third view). Fund files: `mf_book.py`, stored as `mfbook:`, filled in by the fund houses' own reads. In work: `web246a` (42 to 47, 49 to 52), `web246b` (57 to 61, 48, 56, 74, 75).
trading day (82 of 82 known prices agree; only inside the price band; BSE-only listings stay without). Shared picture styles: one class name per picture (`unit/viz-names.test.mjs`): the slider is
`viz-slide`, a picture's key `viz-keys`, `viz-spread` is Spread's alone. The Heatmap waits for the markets' hours (`marketsRead`) before it draws, so nothing moves.

**NSE's own data terms, read 26 Dec 2026 (for the owner to decide, nothing changed in code):** NSE's connector for AI apps (nseindia.in/nse-mcp) says it is "not meant for real-time trading, investment advice or commercial products": not added. NSE's website terms also forbid storing, displaying or selling its content without written permission (files offered for download are treated apart in the copying line) and any use for "virtual trading or simulation". The site reads NSE files in 18 backend modules, and paper trading uses market prices: a written licence question for NSE, or a lawyer's read, before growth.
**Owner's decision, 26 Dec, about 3:15 pm IST (closes the Finnhub and NSE questions above; don't ask again):** "zerodha and dinnhub allows until their name is not shown and same with nse you can use it". Finnhub, Zerodha and NSE data all stay in use; no replacement of Finnhub. None of them is ever named as a source on a public screen, link, file or email (`app/branding.py`; `app/news_links.py` for US headlines' links; Admin may name them; NSE as the exchange a share is listed on, and a broker a person connects or uploads from, are not sources).

### 0f. New designs to build (owner, 29 Dec 2026: "keep taking note of the new design and remember to build them")
Every design the owner approves in this round goes here; all are built together, after the gold miners fix. Status: FINAL. Items 1 to 12 below approved or asked for by the owner (29 Dec: "do all these final and add them to be done"), 0 built; 13 (My space), 14 (Today's brief) 15 (Watchlist, Settings, Connect an AI assistant) 16 (Account) and 18 (Plans, Invite friends, Get the app, All features, Help, pop-ups) approved the same day. 19 (the two Calendar pages) approved too. 17 (side menu) is NOT approved: leave the menu alone. The list is complete, so start without asking again; a design sent later is added at the end. Build 8 (the shared blocks) FIRST, then the pages from it. The latest pictures are the ones approved on 29 Dec, up to number 49 (35 to 37 and 44 to 47 are menu ideas, not taken) (the pictures aren't in the repo; the specs below are the record).

#### 1. Money home: Tax card and bottom row (approved 29 Dec; not built)
My Holdings and Coming up stay as they are. Page: `frontend/src/pages/MoneyHome.tsx` (`taxes`, `more`), figures in `frontend/src/lib/moneyHome.ts`.
- **Tax card ("what you keep")**: title, Year and Regime pickers and the big figure as today. Line under it: "An estimate, on N sales." then, in the
  orange ink, "₹X to pay now, with interest" (the same figure as the Calendar's unpaid item, `money_routes` `payable.total`; left out when nothing is unpaid).
  Then "Out of the ₹X made in the year" over one thick bar (rounded, 4px gaps) of three parts: You keep (`--up`), Tax (`--blue`), Late interest
  (`--orange`, only where there is any). Under it each part's name, share and exact amount. Shares add up to 100 (largest remainder).
  Under a rule, four small figures side by side, nothing dropped: F&O and other business, Short-term gains, Long-term gains, Of that, tax-free
  (and Intraday income where there is any). "Tax report" link at the foot, level with "Open My Holdings".
- **Cases the bar can't show**: a year with a loss or nothing made has no bar: the four figures and one line saying why. Tax already paid or TDS: the "to pay"
  figure is after them, the bar still shows the whole tax. The current year has no late interest until some is due. No tax due: the whole bar is You keep.
- **Bottom row**: four boxes with a thin line between, name and arrow on top, the figure larger and in the page's sans (not the serif), the same small
  line under it, then a small picture from the person's own data: Net worth, a bar of what it is made of (and what is owed); Mutual funds, a bar by scheme
  (the largest four, then Others); Dividends, twelve monthly bars; Sold, lots at a gain and at a loss. No data: today's words and link, no picture.
- Phone: the Tax card's four figures and the bottom row become two by two; nothing cut off. The calm rule and the usual checks hold (both themes, 390 px).

#### 2. Money home: the three lower cards (approved 29 Dec; not built)
They repeated the top's figures as plain tables; every figure, note and CSV button stays. Same file, `Behind` rows `holdings`, `tax`, `dates`.
- **My Holdings** (narrow, left): "N stocks" by the title; Value, Gain or loss (with %), Today in a row; then a row per stock, largest first: name, a bar
  (blue = put in, green = gain on top, red outline = what was lost), value, gain or loss in its colour. More than 6 stocks scroll inside the card. A stock
  with no buy price has a bar of its value and no gain. Key: Put in, Gain, Loss. The "prices as of" line and every note on what is left out stay.
- **How your tax adds up** (wide, right): bars that climb: Income tax, Surcharge (with its rate), Cess 4%, then a solid Tax bar, Late interest (orange), a
  solid To pay bar; a step of nothing is left out, and a rebate or tax already paid is a step down. Under it F&O and other business, Short-term, Long-term, Sales.
  Then two small boxes: the regimes compared (which one costs less and by how much, only where the report has both) and Tax audit (section 44AB),
  which opens in place. The year, upload and "check with your CA" lines stay. Follows the Year and Regime picked at the top.
- **Dates ahead** (full width): in groups (This week, By 31 March, Later in the year), a row each: a date tile (orange within a week, blue tax, gold other),
  the title, its first line, the amount where there is one, and "due today" or "in N days"; a tap opens the whole detail. All dates listed, scrolling in the card.
  Wording: an instalment says "paid by 15 March", never "paid by today" (`money_routes`, the advance tax items).
- Phone: the cards stack; stock rows keep name, value and gain with the bar under them; the climbing bars fit 390 px without a cut label.

#### 3. One style for every list of coming dates (owner, 29 Dec: "what you did for calendar you have to do that everywhere"; not built)
One shared part (`components/kit/DateList`), used by every page; no page keeps its own version. Row: date tile (day over month), title, one line, the amount,
"today", "tomorrow" or "in N days", tap for the whole detail; grouped (This week, then by month or quarter). Tile colour: orange within a week; else blue
results and tax, green dividends and splits, purple IPOs, gold the person's own dates; the kind is always said in words too.
- **Simple lists**: My space home and Trade and Invest homes ("Coming up"), Invest's "The days ahead", Money home (2 above), the Calendar page's and the Money
  calendar's List view, market events (`/trade/events`), Watchlist dates, Pulse's and Research's "Coming up", the tax calendar (tools and public page),
  announced dividends in My Holdings.
- **Lists with many columns** (dividends and splits, results, earnings calls, IPOs): the tile replaces the plain date column and "in N days" goes after the kind, under the company name;
  every column, sort, filter, column picker and CSV stays.
- **Left as they are**: the calendars' Month view, the date strip (`DateLine`), and tables of past days (prices, filings, deals, trades) where the date is
  only a label. India and US, both themes, phone and computer. A test finds any coming-dates table not using the shared part.

#### 4. Net worth: the whole page, and one Add an entry (approved 29 Dec; not built)
`frontend/src/pages/money/NetWorthPage.tsx`. Every figure, filter, note and CSV stays; nothing is said twice. Top to bottom:
- **Header**: breadcrumb, title, "Prices as of", the "i", and ONE button, Add an entry. **Quick add goes** (`QUICK`, `MoreMenu`): all its kinds are in the box.
- **Filters**: Show, Valued, Worth, count of assets, as now.
- **Where you stand** (now first; replaces the "You are worth" hero and the Totals table): three outlined boxes as a sum: Net worth (blue outline, change since
  the last snapshot) = What you own (in N places) − What you owe ("no loans entered"). Notes on NAV and the oldest value under it. The rounded headline goes.
- **What you own**: "A block is" and "Order" pickers, CSV; one thick bar, and under it an outlined box per part (icon, name, exact value, share), so no part is
  without a name. This is also the By asset class card (its CSV and US/other classes kept). With loans, a second bar to the same scale and their boxes.
- **Four outlined tiles**: In shares and funds, The largest part, Loans, Entries.
- **How soon you can use it** (narrow, left): This week, When it matures, Locked away, each with amount, bar, share. Every kind must fall in one row
  (gold, property and other: a fourth row, "Has to be sold first", only when held), and the rows sum to what you own.
- **Over time** (right): the history line from the third snapshot, Period, CSV; "See every date" opens the snapshots table in place (with its delete and
  "partial" marks). Under three snapshots: the note that says when it starts. Free plan: the plan note as now.
- **Assets**, then **Loans** and **Insurance** when held: an outlined row each: class icon in the class's colour, name, how it is worked out, value, as-of date,
  its buttons inside the row (Open, Edit, prepay). Rate check stays by the loans. Sorting stays.
- **Your data**: a slim row, Download and Delete all. Foot: How the values are worked out; "Arithmetic on what you enter, not advice."
- **One colour per class everywhere on the page** (deposits gold, Indian shares blue, funds purple; the rest from the shared set).
- **Add an entry box** (`TILES`): all 13 kinds once, outlined tiles in five groups: Cash and deposits (savings, FD, RD), Retirement (EPF, PPF, NPS), Gold, property and
  other (gold, SGB, property, crypto, other), What you owe (loan or card), Insurance (policy). A line says shares and funds come in on their own. Then the form as now.
- Phone: the sum stacks; tiles two by two; rows put the value under the name; the add box one or two across.

#### 5. X-ray: a PDF report, and more indices to compare with (owner asked, 29 Dec; not built)
- **PDF report** ("can we make a nice pdf report than a csv and we can give a csv too"): a box on the X-ray, Download PDF first, CSV beside it (all the page's
  tables in one file; each card keeps its own CSV). The PDF is made from the page's own figures with the deck's drawing kit, no AI: cover with the date and
  the return beside the index, the line, the largest holdings, what it is made of, the falls, the funds and their overlap, the checks, what changed, how it is made. It
  follows the filters picked. Private: made on request for the signed-in person, never stored or cached for anyone else; no supplier names.
- **More indices** (`xray.INDICES`, `lib/xrayPage.XRAY_VS`; today NIFTY 50 and NIFTY 500, or the S&P 500): pick several at once, grouped: whole market (NIFTY 50,
  SENSEX, Next 50, 500), by size (Midcap 150, Smallcap 250), by sector (Bank, IT, Auto, Pharma, FMCG, Metal), outside shares (gold, a fixed deposit at a rate, Custom),
  US (S&P 500, Nasdaq, Dow). Each one picked joins the return list and the line at the top (at most four lines drawn, the rest in the list). CHECK FIRST how far
  back each one's daily closes go; an index with no closes back to the first buy says from when it can be compared, never a guessed figure. Pick kept in the
  address, on the device, in the CSV and the PDF. Bounded cache: closes are the same for everyone.

#### 6. Holdings, everything under the picture (approved 29 Dec; not built)
`pages/HoldingsPage.tsx`. The top (value card, line, What you own, sector bars) stays exactly as it is. Under it, all CSVs and notes kept:
- **What made your gain** (replaces the totals table `h-summary`, whose figures the top already has; its CSV and notes stay): a row per stock, most gained
  first: name, bar from a middle line (green right, red left, ONE scale both sides), rupees, percent; total at the foot. No buy price: listed, no bar.
- **By sector**: outlined box each: name, the stocks in it, value, share, bar. **Dividends**: two boxes (last 12 months; announced), 12 monthly bars, Coming
  and Paid rows with date tiles (item 3). **Recent filings**: outlined rows: date tile, stock, kind tag, title, Open; filter tags by kind with counts.
- **Your holdings file**: slim row: count, when imported and how old, Import again, Delete my holdings. Foot: How these figures are made.
- More than 8 rows scroll in the card. The List view keeps its table.

#### 7. X-ray, everything under the picture (approved 29 Dec; not built)
`pages/XrayTab.tsx`, `XrayThemes.tsx`. The top stays as it is. Under it: the report box (item 5); **Your yearly return against each index** (bars, "you: +N points"
green or "you: −N points" red, US holdings their own rows in dollars) with the picker (item 5); **Your largest holdings** (Top 5, Top 10, Largest stock, then ranked rows
with bars, funds in purple); **What it is made of** (one split bar each: sectors, size, funds by category, themes; largest five then Others; a tap lists all, with holdings);
**Past falls** (bars hanging down, one scale, dates and when made up); **Your funds** (two funds: circles with the shared share; three or more: a grid of
pairs; "not available" said); **What the filings show** (a box per holding, orange tags stand out, green positives, date of the deck); **What changed**
(date tile, tag, lines, the results filing link). A part with nothing to show keeps its one-line reason. Notes and CSVs all kept.

#### 8. The same block looks the same everywhere (owner, 29 Dec: "some blocks here are same in other places too so keep everything consistent")
Build each once in `components/kit`, use it on every page that has that block, India and US, both themes, phone and computer; delete the old one:
- **OutlinedBox / BoxRow** (border, icon, name, line under it, value, button inside): assets, loans, policies, filings, funds, dates.
- **SumRow** (A = B − C), **FigureTiles** (replaces `StatRow`: 13 files, incl. Options, Breadth, Journal, Replay, Investors), **ShareBoxes** and **SplitBar** (replaces `ShareTable`:
  Holdings, Mutual funds, Net worth, and every "by sector / size / class / theme" split), **GainBars** (gain by stock: Holdings, Money home, Paper, Journal),
  **DateList** (item 3), **FilingRow** (Holdings, company page, Red flags), **DividendBlock** (Holdings, company page, Money home),
  **IndexBars** (you against an index: X-ray, Mutual funds, Paper, backtests), **FallBars** (X-ray, funds, backtests), **SlimRow** (your data or file, delete).
- **One colour for one thing across the site**: deposits gold, Indian shares blue, funds purple, US shares teal; gain green, loss red, attention orange.
- **One button per job**: other pages with a second menu repeating the main button lose it as Net worth does (check `MoreMenu` uses).
- Wide tables that people sort and filter (screener, IPOs, movers, results) stay tables. `FactTable` pages: look at each, change only where it is a plain list of figures.
- Before building: list every page each block is on, with a picture of before and after; nothing leaves a page. A test fails when a page draws one of these by hand.

#### 9. Mutual funds: the whole page (approved 29 Dec; not built)
`pages/money/MutualFundsPage.tsx`, `FundsPicture.tsx`, `FundCosts.tsx`, `FundBehaviour.tsx`. Title row (date of the NAV as a chip, one filled button Upload a statement)
and the filter row stay. The tabs go: every part is open. Made from item 8's blocks. All CSVs, notes, "i" texts, plan locks and empty states kept. In order:
- **Where you stand**: SumRow: Worth now = You put in + Gain, then Your yearly return and Ahead of their index (N of M, over the period). The old totals table goes; its
  notes (no known cost, waiting for a NAV) go under the row. When costs are unknown or a NAV is missing the sum doesn't hold: no "=" and "+", say what is left out.
- **Each fund and its index**: a box per fund, two bars (the fund, its index or the average of its kind) on ONE scale, tag "ahead by N points" green or "behind by N points" red;
  Period, Compare with, Sort stay. "Size by" goes (it only sized the dots). No index or no figure: said in the box. A loss is drawn left of a zero line.
- **What you hold**: split bar by kind, a box per kind (schemes, class, value, share; the official categories), Direct or regular plan split.
- **Your schemes**: an outlined box per fund: icon, name, plan tag, kind and folio, then ONE outlined strip of figures with dividers, all on one line (Value and
  share, Put in, Gain and %, Your return, Cost a year and TER; follows the Columns pick). Opened (brighter outline): eight small outlined boxes with an icon each: Units, NAV with date and source,
  Taxed as and why, Direct plan would cost, SIP, Your timing, Redeemed, Held longest; plus what is there today (ELSS lock-in, TER parts and since you bought, warnings, 31 Jan 2018 NAV). Buttons See redemptions, Change how it
  is taxed. Schemes no longer held: a dashed row, Show them. More than 8 scroll in the card.
- **What your funds cost** (total a year and average TER; regular over direct; a bar per fund, and what a regular one would cost if direct) beside **How you invested**
  (timing in rupees, how long redeemed money was held, sold after a fall, held over 3 years, 12-month SIP strip with missed months outlined).
- **Capital gains by year**: year picker; boxes Short-term, Long-term, Tax at special rates, Dividends; a row per rate in the same outlined strip (Gains, Exempt, Taxable, Tax); slab-rate rows say so;
  set-off steps and the tax report link kept.
- **Your statement**: slim row (covers up to, Delete my fund data). Foot: How these figures are made.
- The figure strip of the schemes is a shared block too (`FigureLine`, item 8): use it for Holdings' List rows opened, loans, policies and tax rows. Phone: two figures a row inside the same outline.

#### 10. Connect by email, a button on Mutual funds (owner asked 29 Dec; picture sent; not built)
The statement inbox EXISTS and is on live (`GET /connect` says `inbox.ready: true`, 29 Dec): `app/connect/inbound.py`, `statements.py`, Settings card `InboxCard` in
`components/ConnectedAccounts.tsx`, small line `components/InboxNote.tsx`. Only the way in is hidden. No backend change expected.
- **Title row**: outlined "Connect by email" (mail icon) beside the filled Upload a statement; blue "Email is connected" once an address exists. Replaces the InboxNote line.
- **Panel under it** (one part, used by Settings too, never a second copy of the logic): 1 Pick a password (`PUT /connect/inbox/password`); 2 Ask for your statement (Open CAMS, Open KFintech:
  their official request pages, checked by hand first; Detailed, from the first investment, same password); 3 Forward that email to us (the private address, made by `POST /connect/inbox` when the panel is first
  used, Copy). Dashed row "Want it to happen by itself?": Gmail steps, Outlook steps (today's text); Gmail's confirmation code shown here too. Foot: read once and thrown away.
- **Once on**: one row: On, last statement read (or why it couldn't be), Copy address, Change password, Turn off (asks first).
- Same button on Holdings (NSDL and CDSL statements) beside Import.
- CHECK FIRST: one whole run with a real forwarded statement on live; only the setting is confirmed, no real email has been seen to arrive. Also check the "monthly schedule" sentence in the Settings text is true at CAMS and
  KFintech; drop it if not.

#### 11. The four tax pages (approved by the owner 29 Dec; not built)
**Owner's rule, 29 Dec: "you didn't remove any feature or anything right, like we need to explain everything and have all the data."** Before building, write the list of every figure, column, filter,
button, download, note and state on each page today; a test opens each page and finds every one of them, open or one tap away. Only the same figure said twice goes. Made from item 8's blocks. All four keep the family member
switcher ("For Me"), the tax year, plan locks, the estimate-only note, empty and error states, "as of" chips.
- **Tax report** (`TaxReportPage.tsx`, `TaxPicture.tsx`): title row with year and regime; Download (Excel, CSV, PDF), Your income, Upload trades. Hero: tax for the year = on income + on sales, Next to pay (date tile; opens Taxes
  paid), regime comparison row. How your gains are taxed: long-term and short-term boxes, split bars. Your sales: ONE list in place of chart + table (name, term, from the day bought to the day sold, gain); opened: shares, both prices and
  totals, charges, days held, rate, broker, day it turned long-term. Keep Sort, Group by, Colour by, Columns, all filters (broker, kind, term, gain, days), CSV. A row of eight doors opening in place: Step by step (with the same working in words), By rate,
  Taxes paid, Past losses, Below cost, Intraday and F&O (turnover, which return, audit), Funds and US shares, To check (31 Jan 2018 prices, holdings check, unmatched sales). A door with something to do says so in orange; To check opens by itself when it isn't empty. Delete my tax data in the foot part.
- **Tax tools** (`TaxToolsPage.tsx`, `TaxToolsPicture.tsx`): Advance tax: four boxes, one per date (share, due, paid, short, 234C interest, interest if not paid), Show and Columns; What is left: tax - TDS/TCS (Add) - paid (Edit) + interest = still to pay;
  234B row; payable-now card when the year is over; doors: AIS or 26AS, a filed return, the working in words, the rules. Remind me. Dividends: figures, counted-in-the-estimate switch, by company (market, tax cut, amount, sort, columns), still coming, by year,
  upload, delete uploaded. Tax-free gains (was Long-term exemption): meter, turning long-term (within, term, gain, columns; the 30, 60, 90-day counts), already long-term. Old `?tab=` links keep working.
- **US stocks tax** (`UsTaxPage.tsx`): figures; each sale in rupees with both rates; dividends and credit; shares still held; Schedule FA (year, lines, CSV); shares with no purchase (Add its purchase); doors: deadlines, rules, shares from your employer, rupee rates and the
  working; Your US trades (see all, delete one, delete all). Add US trades opens the file upload and the by-hand form.
- **ITR export** (`ItrExportPage.tsx`): three downloads, year at a glance and See every figure, schedules as boxes (opened: the full table and its notes; empty ones dashed), doors: not in the file, where figures come from, what is assumed, last date.
- Figures in the drawings are the test world's or invented.
- Every box was also drawn open for the owner (29 Dec): Tax report's menus (Download, Your income, Columns, More filters) and eight boxes, Tax tools' four, US stocks tax's four, ITR export's four and one schedule. The rules and notes in those
  pictures are shortened: build with the site's full wording. The US tax credit form is Form 44 from FY 2026-27, Form 67 before (`tax_forms.py`).

#### 12. Plan: Test a SIP and Rates (approved 29 Dec; not built)
Owner: the top of Test a SIP "is good, rest is not"; "rate is all good, just check if it needs any change". Item 11's keep-everything rule applies. Built from item 8's blocks.
- **Test a SIP** (`SipTestPage.tsx`): title, menus, chart and figure strip stay EXACTLY as built. Below, in place of the closed rows: More settings (day, first buy, valued on, brokerage, dip rule as tiles; Change settings opens the whole form,
  several stocks, shares or an amount, dip fields, plan note); The same money, two ways (this SIP and all on day one: worth, a year, deepest fall, average cost; a third box, the plain SIP, when a dip rule is on); What you would hold now (one box a stock,
  longest wait below the money put in with its dates, cash waiting, charges and stamp duty); If you had started in another month (lowest, middle, highest, runs below zero, a bar per start month, the dip rule's comparison, plan lock);
  three doors: date by date, the rule in words with Copy, how it is worked out. Every table and CSV stays.
- **Rates** (`RatesPage.tsx`): menus, chart, words and figures stay. Three small fixes: "Kisan Vikas Patra, doubles in 115 months" and "10-year government bond" each on one line on a computer, and the note under the chart on one line. Below, in place of the
  closed rows: Your deposits as boxes (end date tile, rate, after tax, interest, interest after tax; Add a deposit), then three doors: bonds, bills and repo (7), small savings (13), how it is worked out and TDS. A bar pressed opens its full row.

#### 13. My space home (approved 29 Dec, "rest look good", with more commodities and an Edit for Markets; not built)
Owner: "we have a lot of gaps", "seems fine to me", "maybe more outline and border". Same ten cards, same order and Arrange; only how each is drawn. `MineHome.tsx`, `MineCells.tsx`, `minehome.css`, on item 8's blocks. Separate cards with a gap, in place of one board with lines.
- **Your holdings**: three figure boxes (worth with the money put in, since bought, today), then the chart in a box as tall as the card beside it, "Prices as of" at its foot. Period and Open stay; the US part and no-buy-price notes stay.
- **What moved your money**: two boxes, Today and Since you bought, each with its total; bars at equal rows; hover text, "N more moved by less" and the title's day when it isn't today stay.
- **Markets** (owner, 29 Dec: "we can add more commodities", "should we give editing options here"): two rows of six outlined tiles, left aligned, the month's line along the foot. Indices and currency: NIFTY 50, SENSEX, NIFTY BANK, S&P 500, NASDAQ, USD/INR.
  Commodities in rupees with their unit: Gold (the price Net worth uses, with the world price and duty behind the i, as today), Silver, Crude oil, Natural gas, Copper, Aluminium (`data/mcx.py`; when that feed is out, the world price times the dollar, said so; else a dash).
  Every tile stays green or red by its own day (the owner's VR4 choice, `lib/mine.ts`); the i still says the dollar and gold stay blue: fix the words, not the colours. Read time beside the title; kept (faded) levels stay.
  **Edit** beside Open: showing now (up, down, remove), a search, and groups to tick (Indian indices, world indices, currencies and coins, metals and energy, farm goods), up to 12; Change over Day, Week or Month; commodity prices in Rupees or Dollars; Reset, Done. Kept in the account's prefs like Arrange.
  Prices and lines through `watch_quotes.py` (one read, up to 24 ids, shared and kept), never one call a tile. On a phone two tiles a row. A group left empty goes; a short row fills its width. Offer only what the feed really answers.
- **Your watchlist**: one outlined table; the company's name whole under its symbol (today "Relianc…"); an earlier day beside the name, not a line of its own; count in the title; scrolls inside.
- **Coming up**: one date tile a day with that day's rows in one box (today the same date is repeated six times), an icon per kind, "You hold it" as a tag; one Calendar button in place of two links; tax dates stay orange; scrolls inside. Same height as the watchlist.
- **Alerts**: a box each, with a bar that fills as the price nears its level. **Paper sessions**: worth together, since the first day, and a row a session saying whether it holds shares (from `/live/overview`); the paused and other-currency notes stay.
- **Net worth**: takes the whole row when it is last alone: the figure with its change, what it is made of (from the same read), and the history line (from the third date; Basic plan note stays). No empty right half.
- **Empty cards**: one slim dashed box with its button. Two short cards side by side never leave a hole; a lone card fills its row. Arrange: "Larger" reads "Whole row".

#### 14. Today's brief (APPROVED 29 Dec, "ok great"; not built)
Owner: "today's brief is most good, but this heatmap block can be bigger, rest do something". `NewsPage.tsx`, `components/brief/BriefParts.tsx`, `brief.css`. Every part, filter, tab (India, US, My stocks), PDF, email button, CSV and note stays; the email and PDF keep their own look.
- **Past briefs** as a big calendar: a row a week, Monday to Friday and The whole week in its own column, 82px tiles with the date and a large move, the open brief outlined; days to come and closed days as dashed tiles (closed only when the holiday calendar says so, else "no brief"); month names at the left; six weeks showing, the rest scroll inside.
  Above it: days the lead index rose, best day, worst day, of the ones kept. Calendar / List switch: List is today's Past briefs table with its CSV, so its row under "The figures behind it" goes. Kind, Past briefs and Find fade or drop what doesn't match, with the count. On a phone the day number and move only, the week's move on a line over its row. My stocks briefs have no lead index: plain tiles.
- **Top**: the lead index's move was said three times (title, line, box): the page leads with the words, then four outlined boxes (three indices with their 52-week line, and rose/fell of the NIFTY 500). The one-line summary stays only when it says something the boxes don't (e.g. new in Stage 2).
- **Industries / Who moved the market**: two boxes each (rose most, fell most; added most, lost most), the largest first, bars from the left, the count or the day's % under the name so no long name wraps or is cut. Links stay.
- **Headlines**: a box each with its time; **What is next**: one date tile a day; **Newly in Stage 2** keeps its chart rows, a slim dashed box on a day with none. A weekly, US or My stocks brief uses the same blocks for its own parts (dates, moved, paper).
- **The figures behind it**: boxes to tap, one open at a time, full width, CSV each.

#### 15. Watchlist, Settings (six sections), Connect an AI assistant (APPROVED 29 Dec, "ok all good"; not built)
Owner: "now the remaining pages on my space, just check and design them, they are pretty small". Every control, note, address (#notifications, #accounts and the old aliases), CSV and test id's job stays; the "i" texts keep the full wording the pictures shorten.
- **Watchlist** (`WatchlistPage.tsx`, `WatchPicture.tsx`): four outlined figures on top (up and down today, best and worst in a month, next date); same picture with its five menus, full company names, no label over a circle; the list is one outlined table with the company's name first and symbol, SEBI and F&O flags under it, sort, 16 columns, bell and remove as small outlined buttons; Coming up is DateList in two columns; Your other lists are boxes with Open. Stocks/Alerts, India/US, List/At a glance, Import, Set alert stay.
- **Settings** (`SettingsPage.tsx`): the six sections are six boxes with an icon and a line of what is inside (phone: two a row), blue outline on the open one.
  Notifications: Where messages go (email, Telegram with its code step, phone; Save, Send a test with its reasons), What to send (switches: daily report, every paper trade, tips), Newsletters (three boxes, Daily/Weekly/Off, confirm email state), Companies you follow (a box each with Stop; scrolls in its block; Mailed state when over the plan). Basic plan notes stay.
  Experience: every choice is a box that says what it does; theme boxes show a small preview. Saved/Couldn't save stays.
  Connected accounts: what is read now (three boxes), brokers in ONE card (Pick your broker + Brokers + Interactive Brokers: 12 boxes, one opens at full width with connect, refresh, disconnect, file steps, email steps), Statements by email (address, forwarding code, password, filter steps, upload by hand), EPF, NPS, AIS. Works with item 10 (Connect by email).
  Family: a box a person, Add form under them, permission, inbox, delete with the typed name. Connection check: a line that sums it up, then a box a check; owner's per-provider rows stay. Your usage: two cards of rows with a bar where there is a limit, orange past 80%.
- **Connect an AI assistant** (`AssistantCard.tsx`): what it can use (six boxes) and the no-real-orders line; Make a key beside Your assistants (Revoke, revoked keys); Set it up (three boxes, one opens, Copy server address and command); What your assistants did as rows with Done / Couldn't / Refused / Too many.

#### 16. Account page (APPROVED 29 Dec, "Only the Account page"; Admin is left alone; not built)
`AccountPage`, `InvoicesCard.tsx`, `ResearchSharesCard.tsx`, `FreeChangeNotice.tsx`. Admin is not touched.
- Profile (name, email, how you sign in, Sign out, Sign out everywhere, so Sign-in and security goes into this card; a password account keeps its password and two-step controls) beside Your plan (blue outline: renews or ends on, price, what happens on cancelling, Change plan, Cancel subscription; "Given by StratLab" and Free states as today).
- Closest to a limit: four boxes with a bar, orange past 80%, See all usage opens Settings, Your usage. **Your usage must first carry every row Account shows today** (paper sessions running and the "not enforced" and admin wordings included), or the row stays on Account.
- Invoices: rows with an icon and Open; Details on your invoices opens as one box under the title (name, address, country, state, GSTIN). Shared research links: rows with Turn off / Off and the month's count. Invite a friend: a slim row. Your data: six boxes that open their page, then Download everything, Delete all my data, Delete my account as three boxes (red outline on the two deletes); same confirm steps and full wording. The Free change notice and the footer links stay.

#### 17. The side menu: "Contents" (APPROVED 29 Dec, "first menu design 1 works"; pictures `money/fin/50-menu-1-contents.png`, `money/m3.py 1a|1b`; replaces every earlier drawing A to G)
`Shell.tsx`, `SideMenus.tsx`; `lib/nav.ts` keeps the same entries, order, names, locks and folding. Real sizes, dark tokens (light theme the same way):
- 272px wide, 12px padding. In order: logo 44; space switch 40 (all four names at 13px, only the chosen one has its icon and tint, never overflowing its box); the space's main button 40; search 40 "Company, page, question"; two boxes 44: the space's home, and Calendar with today's date tile.
- Groups in one outlined box (corner 15, fill #1F1D1A, edge #34312A, thin lines between). Row 48: 28px icon square in the space's colour (My space blue, Trade orange, Invest green, Money gold), name 14/600, second line 12.5 saying what is inside, arrow. An open group shows its pages under it at 32px, 13.5. One group open at a time in Invest; Trade and Money show all if there is room. My space: every day, Pinned by you (keeps the "Nothing pinned yet" line), Set up.
- The only blue outline is the open page (#1B2133 fill, #7EA0F0). Foot: Account with plan, and market state. Nothing reorders itself; no live prices, no red dots.
- Collapsed: 76px, icon over word. Phone: bottom bar with four spaces and Search; the same list opens as a page with 62px rows (`fin/62-phone.png`).
- Lock marks, unread marks, keyboard use, tours and the tests' names for entries stay.

#### 18. Plans, Invite friends, Get the app, All features, Help, and the pop-ups (APPROVED 29 Dec, "all rest is good to go"; not built)
- **Plans** (`PlansPage.tsx`, `PlanCompare.tsx`): Monthly/Yearly and ₹/$ switches with the refund line; three cards of the same height; At a glance table with icons, the person's own plan's column lit; paid features as bars a plan; four boxes (Only in Pro, Not in Free, Row by row, On every plan), one open at full width; separate tools as four boxes with the source link and date, and two bars; Students, sample deck, How pricing works, Who Pro is for. Prices, the founding-member notice (while it runs), US prices, coupon and pay buttons, plan states and the compared total all come from the live code, never from the picture. Every line of today's lists stays whole.
- **Invite friends** (`InvitePage.tsx`, `lib/invites`): link with Copy and Share, three steps, six boxes with bars where there is a cap, what you get as rows. Every `inviteRows` case stays (extra time, waiting to subscribe, free Basic until).
- **Get the app** (`PhoneCard.tsx`): a drawn phone beside Install and the link; three device boxes; Notifications on this device with On/Off, Send a test, Turn off here, and the unsupported and installed states.
- **All features** (`NavPages.tsx`): four space boxes with their page count, one open at a time; pages as boxes under their group with the plan tag; the search looks across all four; "was ..." old names stay findable and shown.
- **Help**: search on top, four quick boxes (Plans link stays reachable from the account menu and the page's search), tours with their progress, 22 words in four boxes, 44 explanations in their five groups, Where things are by space with old names.
- **Pop-ups**: account menu (Account, Settings, Plan as three tiles; Admin and View as stay for admins), the tours list, a tour's step card, Help and feedback (Broken, Not working, Idea; reply switch; email box when signed out). Contents, focus order and keys unchanged.

**29 Dec, later: "nah i dont like any design" after seeing A to G together: the menu stays exactly as it is today. Later the owner asked for a researcher to study good menus, design language and the psychology behind them; new drawings come from that report and still need a yes.**

#### 19. Calendar, both pages (APPROVED 29 Dec, "calendar is good to go"; not built)
- **The next two weeks** (`/calendar`): the eight filters as boxes with their count; the same search and filters in one row; the two weeks as ten day boxes, each with its count, a bar of what kinds it holds and its first lines (a kind with many says how many); pressing a day shows it below, with a switch to all dates; market events and dividends as boxes, calls as rows with their time, "time zone assumed" said in words. India/US, Order in a day, Custom days, Kinds, Company size, Sector, More filters, CSV and Add to my phone's calendar stay. Same colours as item 3. The dates of a picked day are not cut: the block scrolls.
- **My money dates** (`/money/calendar`): the same eight boxes; List and Month; Tax, Holdings, Money and Your events as switches; date tiles grouped by time (item 3); Add your own date in one row with every field; In your calendar app and Reminders as two equal cards; the notes, market dates and Delete my money calendar at the foot. Advance tax says "paid by 15 March", never "by today".

#### 20. Review of the whole website by a researcher (owner asked 29 Dec; running; suggestions only, nothing built without a yes)
Covers the menu, all of today's drawings, every Trade and Invest page, the public pages and the phone, against papers, design guides and what people say. Report: scratchpad `menu-research/report.md`; live pictures in `menu-research/live/`. The owner is also sending faults seen in Trade and Invest: list them here.
- Seen while taking the pictures: IPOs took about 7 seconds to answer on a first open (29 Dec, India); on the Screener the "i" sits far from the title.
- Report in, 29 Dec (menu, designs, Trade, Invest, public pages, phone). Three new menu drawings sent: 1 Contents (each group has a second line saying what is inside; recommended), 2 The company in your hand, 3 The drawer (`money/m3.py 1a|1b|2|3`). Nothing chosen yet. Admin review running (owner: "if smh in admin also can be done i dont mind").
- **Faults found, fix Wednesday (faults, not design changes):** (a) the company chart's year high can disagree with the 52-week high under it: INFY's stored daily high for 3 Feb 2026 is 1,805.83 while its 52-week high is 1,728; one general rule, one figure on the card, and count how many companies differ; (b) Filings title counts 782 amber items as red flags: say red and amber apart; (c) X-ray drawing names two different falls "Deepest fall": name each; (d) one colour and icon for each kind of date everywhere; (e) dark tiles in Past briefs need readable text (4.5 to 1); (f) drawings are larger than real size: keep the site's text sizes, nothing under 12px.
- **Offered, waiting for a yes:** redesigns of Options builder, Trade home, Positioning, F&O changes, Forward test, Company page, Look up a company, Screener, Themes, Results; pages start higher on the phone; home page speaks to investors too.
- **Admin review in, 29 Dec (report Part 8; suggestions, no yes yet):** faults: Home's "needs you" list has no line for waiting invites, student requests or unsettled customer and supplier names; jobs not run yet show orange, should be grey; hour labels touch. Ideas needing a yes: 51 pages become 30 by putting small ones together as boxes or tabs (nothing removed, old addresses kept; the owner approved the 43 small pages earlier, so show one merged page first, Themes); the site's own menu folds to its strip in Admin; one row of buttons on the phone; plainer names.
- The founding price closes by itself at 31 Dec 23:59 IST (`offers.py` FOUNDING_UNTIL): check the Plans page on 1 January.

#### 21 to 33. Drawn 29 Dec from the review. **21 to 25 (the five Trade pages) APPROVED 29 Dec ("in trade the 5 you made are good"). 27 to 33 APPROVED 29 Dec ("other than the theme and the company page all are good"). **26 (company page) APPROVED 29 Dec, as the full clickable page ("ok good to go ig").** The rest of Trade is being drawn to match (34 on). Pictures `money/fin/51` to `63`; scripts `money/np1.py`, `np2.py`, `np3.py`. Example figures in the pictures. Nothing the page has today may go: what isn't in the picture stays one press away.
- 21 Options builder: "It will rise / fall / stay put" first; the 12 trades in two groups, loss limited and loss without limit; opens on a bull call spread and the next expiry that isn't today; most you can lose beside most you can make; Legs, When it trades, More settings and option chain as three boxes; SEBI line at the foot (check wording in SEBI's PDF first).
- 22 Trade home: idea box, your notebooks, four figures, 43 rules picture with what went wrong, table as a box that opens, date tiles.
- 23 Positioning: two lines, then one same box for each kind of trader with a bought and sold bar, full table as a box; calls blue, puts gold; six lists as boxes.
- 24 F&O changes: kinds as boxes with counts; by date with names as chips, opened date gives each sentence and notice; Picture and List kept.
- 25 Forward test: three-picture line, three numbered steps, a marked sample session, message format in its own box.
- 26 Company page: price and year first with one yearly high; Watch, Set alert, More (names all the rest); one row of four boxes, then a sticky bar of parts; "usual for large companies".
- 27 Look up a company: large search; opened, watched and held companies as boxes; other ways in; indices and headlines.
- 28 Screener: six ready screens in plain words with counts, eight filter groups as boxes showing what is set, then picture and list; "i" beside the title.
- 29 Themes: every theme as a card (companies, middle company's year as a bar), by name; the double "Non-bank lenders" becomes one if they are the same.
- 30 Results: kinds as boxes with counts, one table head, by date, usual move as a bar with past moves in the opened row; Two weeks and List kept.
- 31 Home page: speaks to traders, investors and tax; one main button; three boxes; 43 rules picture; how it works; two questions.
- 32 Phone: price and picture first; one row of buttons; Screener switch in one row (India/US stays beside the title); Heatmap names only where they fit; bottom bar.
- 33 Admin: small pages joined, shown for Themes; the site's menu as a strip; counts for invites, students and names.

#### 34 to 45. The rest of Trade, drawn 29 Dec to match 21 to 25 ("they will lose consistency"), **APPROVED 29 Dec** ("ok all looks good, remember nothing important is removed or hidden"). Pictures `money/fin/64` to `75`, script `money/np4.py`. Example figures. Everything each page has today stays.
- 34 Notebooks: one box per idea with its chart, five figures and four checks; not-run ideas get "Run it"; table (12 columns, CSV) and Compare as boxes that open.
- 35 New notebook: two numbered steps (where, then say it), examples to press, classic ideas with a small picture, the 12 other tools in a box.
- 36 Inside a notebook: last result on top, rules as sentences in three boxes (buys, sells, how much), test again; every test, lab notes, name and question, test as a SIP as boxes.
- 37 A test's result: chart, six figures, Skill or luck as four same boxes, what you keep beside where costs went, every trade as a table, three boxes that open.
- 38 Strategy library: five figures, one table with the gap drawn in each row; an opened row gives the rule in words and Copy.
- 39 Import: drop or paste side by side, then the three places it can end up.
- 40 Options backtest: same blocks as 37, the "big move" picture beside the expiries.
- 41 Paper trading: total and chart, five figures, one box per session (Boxes or Table), Stop on each.
- 42 Chart replay: start row in one card, the chart with the future hidden, order box beside it, practice trades.
- 43 Stock futures: five kinds as boxes with counts and plain names (New buying = long buildup, New selling = short buildup, Sellers leaving = short covering, Buyers leaving = long unwinding; give the market's own names in the "i"), then picture and table.
- 44 Closing auction: five figures, expiry note as one box, picture, indices, table.
- 45 Trade journal: total and chart, three breakdowns as boxes, the four checks, every trade.
- Found by the parts check after the first drawing and given a place: test result (Price and trades chart with its drawing tools, The account up close, The checks in full, Walk-forward test, Similar stocks), Options backtest (account, checks), Closing auction (Past auctions, Today's timetable, How an index closes), Positioning (Option chain facts, cash bought and sold, Put-call ratio by index, India VIX, History).
- Not drawn, take the same blocks: one paper session, one options session, Change market, Compare two tests or notebooks, a menu group's page.

#### 46 to 85. All of Invest, and every other page that had no design, drawn 29 Dec (**ALL APPROVED 29 Dec; 70 one theme and 71 company Full analysis as the full clickable pages, "ok good to go ig"**). Pictures `money/fin/76` to `115`; scripts `money/np5.py` to `np9.py`, shared pieces `money/kit5.py`. Market figures were read from the live pages on 29 Dec, the rest are examples.
One look for all: title with the finding, tabs of the group at the top right, one row of filters, one large picture, four to six figures as tiles, the full table open with its CSV and Columns, then boxes that open. Every filter, column and button of today stays (parts check).
- 46 Invest home (76), 47 Breadth (77), 48 Heatmap (78), 49 Movers (79), 50 Market mood (80), 51 Sector rotation, rows and map (81), 52 Flows (82).
- 53 IPOs (83): open and closed as a line of dates with bids, the listed ones as circles by gain, newest as boxes. 54 One IPO (84): bids by group, dates, who owns it after, who shares are kept for.
- 55 Business groups (85), 56 One group (86), 57 Mutual funds list (87), 58 One fund (88), 59 ETF vs NAV (89), 60 Margin funding with the calculator always open (90), 61 Stock lending fees (91), 62 Business updates (92).
- 63 Corporate actions (93), 64 Calls (94), 65 Filings (95), 66 Trend scan (96), 67 Named holders (97; the lower card is what opens when a holder is pressed), 68 Compare (98), 69 Search inside filings (99).
- 70 One theme (100), 71 Company, Full analysis (101), 72 Watchlist at a glance (102), 73 Stock alerts (103; Fired today and Fired earlier stay open).
- Outside Invest: 74 a menu group's page (104), 75 full chart (105), 76 an open paper session (106), 77 an open options session (107), 78 compare two tests (108), 79 change market (109).
- Without signing in: 80 company page (110), 81 sign in and sign up (111), 82 tax page (112), 83 blog (113), 84 strategy library and one rule's public page (114), 85 About, Contact, Terms, Privacy, Refunds and Questions (115).
- Same blocks, no picture of their own: the A to Z company lists, public themes and market data pages, one blog post, the comparison deck page, compare two notebooks, the ad landing page, the other Admin pages (they follow 33), US versions of every page.
- To check when built: Transline's page says "all new shares" while its own prospectus line speaks of an offer for sale, and the ownership bar counts the same number of shares twice (sold and new). Find the general cause in the IPO reader, fix once, test. Also: BIGBLOC and others under business groups, and Vedanta group has no change figure.

Seen in the side-by-side, must stay whichever is chosen: theme page: the returns against NIFTY 500 for 1, 3, 6 months, 1 and 3 years beside the picture, the map-a-theme search with its examples, the part-by-part picture and its filters; company page: day's range, open, volume, previous close, book and face value, debt, share price over 3, 5 and 10 years, last quarters, every key number.

**Parts the pictures don't show that must stay (found by comparing titles in the code, 29 Dec):** Holdings: Instrument type. X-ray: Your XIRR against the index (India, US). Tax report: Totals checked against your broker's summary, Losses brought forward. Net worth: Remove this snapshot, Purity, Tenure, Net worth at each snapshot. Money calendar: Include my amounts. SIP: Weekday, XIRR by start month, lowest, median and highest XIRR. Tax tools: How the payable figure adds up, Declared, ex-date still ahead. US tax: Schedule FA, Table A3. Loan check: What the draft proposes. Journal: Setup, Planned stop, Planned target, How you felt, R-multiples, Longest streaks, Stats. Forward test: Signal log, Send a test signal, Test qty, Signals that reached no session. Stock futures: Alert on MWPL use, Basis a year. Breadth: Advance/decline line, McClellan oscillator and summation, Breadth thrust, TRIN. Heatmap: Equal size, Layer. IPOs: Withdrawn, postponed or cancelled. One IPO: Summary of the offer document, Objects of the issue, Open cases and possible dues. One fund: how what it lends is rated, NAVs over the month, Riskometer. Trend scan: Your scans. Theme page: value chain, segment mix, measures by part, appendix.

**29 Dec, 26 + 70 + 71 drawn in full and APPROVED ("ok good to go ig"). Build from the clickable pages, not from the earlier pictures 56, 100, 101.** The complete clickable company page (Infosys) and theme page (Private banks) on real figures were sent to the owner as `stratlab-company-and-theme.html` (scratchpad `demo/`: `c.js` company, `th.js` theme, `e.js` movement, `t2.js` check). The theme page has 4 parts that open + 12 boxes; the company page has 4 main tabs, 6 small tabs, 9 yearly charts with a choice of measures, 5 statements, 12 boxes, filings / holders / funds / deals with filters, and the valuation. Every part the live pages have stays.

**Faults seen on the way, for Wednesday:** the theme map says "No companies are placed here." as the description of Small finance banks, which holds 8 (a part's description must be written again when companies are placed in it: one general rule, all themes); a promise with no period reads as an empty period.

#### HOW BOXES AND TABS OPEN, AND ALL MOVEMENT (drawn 29 Dec as a page to click: scratchpad demo/stratlab-boxes-and-tabs.html, sources demo/app.js and s.css; asked by the owner; APPROVED 29 Dec with the full pages)
One shared component for every page, India and US, phone and computer:
- Box pressed: blue outline, arrow turns over in 200 ms; its panel opens at full width right under that row of boxes (on a phone right under the box) in 260 ms, with a small point under the box. Another box in the same row: same panel, new contents slide in 14 px from that side, 200 ms, the point moves. In another row: the old panel closes in 200 ms and the page keeps the pressed box where it was if there is room. One open at a time; pressed again it closes.
- Tabs: the marker slides 220 ms, contents cross over 200 ms, the height follows, nothing jumps. Small menus drop down in 150 ms, tick on the chosen one, last line "Custom..." where the choice is a number, date or period.
- Pictures draw once when opened: bars grow 380 ms, lines draw 620 ms, dots appear one after another. Nothing loops, no figure counts up. People who turned movement off on their device see everything at once.
- Contents: tiles for a few figures, bars, a line, dots with the middle marked, a table with rows, date tiles for dated things, icon rows for sentences, a flow picture for who pays whom. Never plain text on its own.
- Every box on every other page is drawn the same way at build, from its live contents (page-parts.json), and the owner gets a picture of each page with its boxes opened BEFORE it goes live.

#### THE PARTS CHECK (owner, 29 Dec: "nothing important is removed or hidden, keep a proper check"). Do it for EVERY page in this list, before and after.
1. Before changing a page, list its parts: headings, buttons, menus and what is in them, drop-downs and their choices, inputs, table columns, downloads, "i" notes. Live baseline of 29 Dec: `docs/engine/page-parts.json` (computer, an account with little data). Take the same list in the test world with the FULL account (load-2) and the empty one, computer and phone, because holdings, journal, paper sessions and tax show most parts only when filled.
2. Keep that list as a test (`e2e/page-parts.spec.ts`): after the redesign every part must still be on the page, by its old name or by a named swap written in the test ("Buildup" is now "Kind"). A part with no match fails the test. Never delete a line to get green: a removal needs the owner's yes.
3. Important parts stay OPEN. What the page is for (its main figure, picture, list, verdict, warning, price, main button) is never put inside a box that opens. Boxes that open hold only detail, method and history, and their second line says what is inside.
4. A drawing never overrules this check: if a part is not in the picture, it still gets a place.
5. Also kept on every page though the pictures don't show them: Pin to My space (the page name's menu), Move and Close section with Reset order, "How these figures are made", sort on every column, Custom, saved filters, keyboard use.
6. In each message about a built page, tell the owner the count: parts before, parts after, and any part renamed.

#### Rule for every page in this list (29 Dec)
**How a box opens (owner, 29 Dec, on boxes opened side by side with a hole beside them: "why so weirdly kept?"):** on every page with a row of small boxes to tap (tax, Test a SIP, Rates and the rest), one opens at a time; the tapped box gets the blue
outline and what is in it shows under the row at the card's FULL width, never in a half column, so no empty space is left beside it. A table there is the whole table with its CSV, not a sample. Notes sit in even pairs of boxes with an icon, not loose bullets.
On a phone it opens straight under the tapped box. The "everything opened" pictures lay many boxes on one sheet only to show them; the page never looks like that. A test opens each box and checks that nothing is left half empty.

Item 11's keep-everything rule covers items 1 to 12, not only tax: before building a page, list every figure, column, filter, button, download, note and state it has today, and a test finds each one after, open or one tap away. All pages were
compared with the code by 29 Dec (the owner asked: "do this for every so that I can see the design and everything properly") and drawn a second time with every menu and box opened; the pictures can still miss a word or a rare note, so the test above decides.
Added in that check, all in the shared blocks of item 8:
- **Money home**: Arrange cards and Add what you own opened (six ways), every menu's choices, the card's totals (worth, put in, gain, today, stocks), every tax line incl. Intraday and US stocks, Tax audit opened, a date opened, the three empty states. One "Ahead" menu, on Coming up, serves the lower card too.
- **Net worth**: a For menu (me, each member, whole family; read-only for the family), Loans as rows (owed, EMI, interest this year, EMIs left, ends, Prepay, Edit), Prepay box, Rate check (expected, statement, difference, each reset, next reset, draft rules, where to raise it), Insurance rows, every date with Remove, the Edit box, the partial-total and kept-history notes, the entries count.
- **Holdings**: title row (Positions / X-ray, Import a file, Add a stock), the filter row and More filters, the list view with its columns, both boxes at the top opened, what is said after a file is read, split and bonus notice (Apply, Already in my file, Undo), the dividends table, every note. "By sector" at the foot of the top picture goes: the card under it says the same and more.
- **X-ray**: title row, menus (For, Account, Compare with, Period, Funds, Dividends, India / US), cash flows, the full tables of return, falls, themes, funds and largest holdings (direct and through funds), plan notes.
- **Mutual funds**: For menu, Connect by email beside Upload, upload opened (password, add or start again, lines left out), redemptions, sold after a fall, timing by fund, a fund's cost and its parts, change how it is taxed with the 31 Jan 2018 NAV, how gains are worked out, the waiting states. The drawings are the computer's dark view only: work out the phone and
light views while building, and look at each before release, with an empty account and a full one.
