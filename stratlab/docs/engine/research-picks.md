# Research picks: what to build next for one-click stock and theme research

Written 16 Dec 2026 by the read-only researcher, for the owner to pick from. Nothing here is built yet.

**Short answer.** Build **"What most investors miss"** first. It is the one thing no Indian retail tool does well: forensic checks from filings, each with its page. Then build **"What changed"**, which also covers the results-day note. Then extend the **Portfolio X-ray** so it shows flags and theme exposure across a person's Zerodha holdings. Three of the ten suggestions already exist in the product and only need to go into the decks: the promise tracker (`report_card.py`), who's buying and selling (`deals.py`, `shareholders.py`) and the Portfolio X-ray (`xray.py`). Rebuilding them would waste effort.

---

## 1. What StratLab already has (from the repo)

| Area | What exists | Where |
|---|---|---|
| Theme deck + industry guide | Theme engine v2 (staged pipeline, gates, grades), "How the industry works" guide | `app/theme_engine/`, `app/guide_deck.py` |
| Company deck | Thin: deep-dive slides plus page sections (price, margins, quarters, cash/debt, holders, peers, AI read, events) | `app/deck.py`, `app/company_deck.py` |
| Deep dive | Growth, margins, capex (CWIP included) from reported numbers; business model and capex plans from presentations and transcripts | `app/deepdive.py` |
| **Promise tracker** | **Already built** as the Management report card: targets stated on calls vs the reported numbers | `app/report_card.py` |
| Investor checklist | Fixed rules on growth, ROE/ROCE, debt, profit-to-cash, FCF, promoter holding, insider flow, red-flag filings, fund raises, report card | `app/checklist.py` |
| Red-flag filings | Keyword rules on exchange announcements: fund raises, pledges, auditor/director exits, defaults, regulator action, rating revisions | `app/redflags.py`, `app/intel/filings.py` |
| **Who's buying and selling** | **Already built**: insider trades with pledges, SAST, bulk and block deals, named 1% holders by quarter, FII/DII cash flows, participant OI | `app/deals.py`, `app/shareholders.py`, `app/positioning.py` |
| **Portfolio X-ray** | **Already built**: XIRR against an index twin, MF look-through, concentration, fund overlap, drawdowns. Zerodha link | `app/xray.py`, `app/kite_service.py` |
| Company comparison | Two-company compare page with an AI read (`/research/compare`) | `frontend/src/pages/Research.tsx` (`ComparePage`) |
| Results and calls | Results calendar with results-day messages (date, numbers, link); earnings-call calendar with transcript links | `app/results.py`, `app/concalls.py` |
| Filings search | Full-text search in filings and transcripts (snippets plus link) | `app/doc_search.py` |
| Business updates, supply map | Monthly numbers read from filings; customer/supplier links from order-win filings | `app/biz_updates.py`, `app/supply_links.py` |
| Theme "What changed", theme Excel | Theme change log; theme workbook with a sources sheet | `app/intel/theme_changes.py`, `app/intel/theme_workbook.py` |
| Alerts, watchlists, newsletter | Price/indicator/insider alerts, Telegram/email, "My Stocks" newsletter | `app/stock_alerts.py`, `app/alerts.py`, `app/newsletter/` |
| Ask, MCP | Search box AI; MCP server for AI assistants (Pro) | `app/ask.py`, `app/mcp_server.py` |

Prices today: Free; Basic Rs 699/month (Rs 6,999/year); Pro Rs 1,999/month (Rs 19,999/year) (`app/plans.py`).

**Gaps (not found in the code):**
- No reading of annual reports for:
  - related-party transactions;
  - contingent liabilities;
  - the auditor's report (key audit matters, emphasis of matter, CARO);
  - the gap between standalone and consolidated numbers;
  - recurring "exceptional" items.

  Today's red flags come only from keywords in exchange announcements.
- No credit-rating rationale reader. Rating revisions are caught by keyword; their wording is not read.
- No reverse valuation and no bull/base/bear cases.
- No company-level "what changed" note. A theme-level one exists.
- No comparison deck. The compare page exists.
- No company Excel model with sourced numbers. The theme workbook only.
- No answers with filing citations. Search exists.
- The X-ray has no theme exposure and no red flags across holdings.

**What our PostHog says (last 30 days, read 16 Dec):**
- Usage is too thin to rank features by use.
- 1,270 people visited `/tax` (from the ads) and 211 visited `/research` (mostly company pages: 129 US, 82 India).
- 84 visited the public `/stocks` pages.
- There were 2 "signed up" events.
- Feature events such as "alert created", "watchlist add" and "checkout started" have not fired in 30 days.

**What this means.** People arrive through public pages, so a feature that makes the public company page worth sharing also helps growth. The ranking below therefore rests on outside evidence, not our own usage.

---

## 2. Ranked features

Effort is given for what already exists: S is under a week, M is 1–3 weeks, L is over 3 weeks. Impact means the effect on paying users: would someone pay, or keep paying, for it?

| # | Feature | Impact | Effort | Fit with the 3 decks | Evidence |
|---|---|---|---|---|---|
| 1 | **What most investors miss**: forensic flags from filings, each with its filing, year and page. Includes the credit-rating rationale reader and an "overlooked positives" side (capacity, approvals). Each flag is set against the industry median from the theme engine. Rolled up per theme | Very high | Phase 1 **M**, phase 2 **L** | Core section of the company deck. Theme deck: "which companies carry these". Guide: "what's normal in this industry" | Ambit's and Marcellus's institutional forensic models use these checks ([Ambit Good & Clean, Jun 2026](https://www.ambit.co/public/Ambit%20Good%20%20Clean%20Portfolio_Jun_26.pdf); [Marcellus](https://marcellus.in/blogs/spotting-the-liar-in-the-boardroom/)). Gensol: 82–85% pledge, a related party's default and a rating downgrade came before the fall; about 1 lakh retail holders were stuck ([Business Standard](https://business-standard.com/markets/news/diversionary-tactics-fund-misuse-at-gensol-raises-red-flags-again-125042401585_1.html), [Finshots](https://finshots.in/markets/the-curious-case-of-gensol-engineering-2)). ValuePickr write-ups carry "Risks, red flags & contingent liabilities" and RPT sections by hand ([1](https://forum.valuepickr.com/t/193728/190), [2](https://forum.valuepickr.com/t/53110/110), [3](https://forum.valuepickr.com/t/157945/41)). No Indian retail tool does this with page citations |
| 2 | **What changed + results-day note**: one pipeline. On each result, filing, call, rating action or holding change it writes a short dated "what's new vs last time" on the company's deck, sends it to watchlists and holders, and turns results day into a note within hours | Very high (retention) | **M** | A "what changed since your last deck" page in front of the company deck; theme deck gets the roll-up. Reuses `theme_changes.py` | Zerodha put $5M into Tijori mainly for Concall Monitor and WhatsApp filing alerts ([Entrackr](https://entrackr.com/news/zerodha-invests-5-mn-in-tijori-10817854)). myAlerts users value "being able to track results and concalls reliably" ([ValuePickr](https://forum.valuepickr.com/t/201905/22)). Screener sells "AI summaries" and "key insights" ([Screener premium](https://www.screener.in/premium/)) |
| 3 | **Portfolio X-ray, flags and themes**: the user's holdings (from Zerodha) → exposure by theme, plus every "investors miss" flag and "what changed" item across them | High (conversion: personal and urgent) | **S–M** once #1 exists | Links holdings to the theme and company decks | Moneycontrol Pro sells "Portfolio X-Ray" ([Tapetide price table](https://tapetide.com/compare/stock-research-subscription-prices-india)). Tickertape users complain that portfolio sync is paywalled and incomplete ([TradingQnA](https://tradingqna.com/t/what-happened-to-tickertape/188122)). We already have the Zerodha link and `xray.py` |
| 4 | **Promise tracker in the deck, upgraded**: the existing report card plus non-number promises (plant commissioning dates, approvals, launches) and what management stopped mentioning | High | **S–M** | A company-deck page; theme roll-up ("who delivers in this industry") | ValuePickr posts build "monitorables trackers" and "promise trackers" by hand ([Beta Drugs](https://forum.valuepickr.com/t/67797/156), [Venus Pipes](https://forum.valuepickr.com/t/90194/61)). Inve sells a Promise Tracker ([Inve deck](https://speakerdeck.com/invemoney/7-red-flags-to-catch-on-a-concall-management-quality-warning-signs)). A ValuePickr chrome extension added a "Management Credibility Score" in 2026 ([ValuePickr](https://forum.valuepickr.com/t/218186/110)) |
| 5 | **What the price assumes**: a reverse valuation (the growth the price needs) set against the company's own history and its industry. Bull/base/bear cases are inputs the user can change, never a target price | Medium-high | **M** | A company-deck valuation page; theme deck: "what the theme's prices assume" | ValuePickr posts often run "Reverse DCF: what is the market assuming" by hand ([QPOWER](https://forum.valuepickr.com/t/221878/22), [Panama Petrochem](https://forum.valuepickr.com/t/74530/15)). Tijori puts reverse DCF in its paid plan ([Tijori features](https://www.tijorifinance.com/in/features/)) |
| 6 | **Ask the deck**: questions answered from the company's own filings, each answer quoting the filing and page, and refusing when no source is found | Medium | **M** (`doc_store` plus search exist) | Sits on all three decks | AI chat is now everywhere (Screener AI, Trendlyne MarketMind, Fiscal.ai Copilot), so on its own it no longer sets us apart. Investors distrust unsourced AI ("cannot trust the output blindly": [ValuePickr](https://forum.valuepickr.com/t/212899/8)). Citations are where we can differ |
| 7 | **Comparison deck** (2–3 companies) | Medium | **S–M** (compare page plus deck engine exist) | Built from company-deck pages side by side | Screener charges for "detailed peer comparison" and more comparison columns ([Screener premium](https://www.screener.in/premium/)) |
| 8 | **Who's buying and selling, in the deck**, plus mutual-fund scheme-level buys and sells (from AMC monthly portfolios) | Medium | **S** for the deck page. **M–L** for scheme level (AMC files vary in format) | A company-deck ownership page; theme deck: "where funds are adding" | We already have deals and named holders. Scheme level is the missing piece |
| 9 | **Excel model with every number sourced** | Medium-low (serious users only) | **S–M** (`xlsx_write.py` plus the theme workbook pattern) | Downloaded beside the company deck | Screener gives exports and Excel even on Free ([Screener premium](https://www.screener.in/premium/)). Only the per-number sources would be new |
| 10 | **Theme-to-company links** | Low alone, needed for the "one click" promise | **S** | Ties all three decks together | Plumbing. Do it while building the company deck |
| + | **WhatsApp delivery** of #2 and #3 | Medium (reach) | **S–M** (WhatsApp Business costs per message) | Delivery only | Tijori Alerts and myAlerts both lead with WhatsApp ([Tijori Alerts](https://www.tijorialerts.com/), [myAlerts](https://forum.valuepickr.com/t/201905/10)). Telegram and email exist today |

---

## 3. Top 5 recommendations

**1. What most investors miss.** This is the feature the owner already wants, and the evidence backs it.
- Institutional investors in India pay for forensic screens: Ambit's checks cover contingent liabilities, delayed commissioning, negative FCF, advances to related parties and auditor pay; Marcellus sorts every company into forensic deciles.
- Retail investors only get checklists after a blow-up, like the ones written after Gensol.
- Nobody gives a retail investor each flag with its filing, year and page, compared against what is normal for the industry. The theme engine already has industry medians and a sourcing gate, so we have both ingredients.

The first version should use only data that is machine-readable or already stored:
- related-party transactions from the half-yearly XBRL filings to the exchange (Reg 23(9)), set against sales;
- promoter pledge and how it changed (exchange and depository data);
- promoter and insider selling; preferential issues and warrants;
- operating cash flow against profit; receivable and inventory days against sales growth;
- CWIP as a share of fixed assets and how long it has sat (already in `deepdive.py`);
- auditor, CFO, company secretary and independent director exits (already caught by keywords);
- rating actions, with their rationale read from the rating agency's page;
- each flag compared against the industry's median.

Phase 2 reads the annual report itself, only the sections that matter (notes on contingent liabilities, related parties and exceptional items; the auditor's report with key audit matters, emphasis of matter and CARO), plus the standalone vs consolidated gap.
- Every flag gets a plain-words line and a source.
- The gate holds any flag it cannot source.
- Show positives too (capacity coming on stream, new approvals) so the section is not only an accusation list.

**2. What changed (with the results-day note).** This is what turns a one-time deck into a reason to pay every month.
- Competitors sell alerts ("a filing happened"); Zerodha's $5M into Tijori was for exactly that.
- We can do one better: say what the filing changes in the company's story since the user last looked.
- First version, a dated card at the front of the company deck and in the watchlist email/Telegram, covering:
  - new results against the last quarter and the year before;
  - promises met or missed (`report_card.py`);
  - new red flags or flags cleared (#1);
  - holding and pledge changes;
  - rating actions;
  - business updates (`biz_updates.py`).
- On results day, the same card goes out within hours as the "results-day note".
- No new data source is needed. It is a diff over stores we already keep.

**3. Portfolio X-ray: flags and themes across my holdings.** Once #1 and #2 exist, this is the cheapest feature that gets people to pay.
- "3 of your 18 holdings have a rising pledge; 22% of your money sits in one theme" is personal and urgent.
- We already have the Zerodha link, holdings and `xray.py` (look-through, concentration).
- First version:
  - each holding's theme from the theme library, with the share of money in each theme;
  - every open flag and every "what changed" card across the holdings;
  - one weekly email.
- Facts only, never "sell".

**4. Promise tracker, upgraded and put in the deck.** It is mostly built (`report_card.py`), so the work is presentation plus one addition.
- Serious investors keep these trackers by hand on ValuePickr, and Inve sells one, so the demand is proven.
- First version:
  - a company-deck page with each target, the call it came from (quote and date), the result, and met/missed;
  - promises without a number, such as "plant commissioned by Q3" or "USFDA approval expected", checked against later filings;
  - topics management stopped mentioning, as a fact ("mentioned on 4 calls, not on the last 2").
- For themes: which companies in the theme deliver what they guide.

**5. What the price assumes.** Investors do this by hand today, and Tijori puts it behind its paywall.
- The value is honesty: show the growth the current price needs next to what the company and its industry actually delivered over 3, 5 and 10 years.
- First version:
  - one reverse-DCF line ("today's price needs about X% profit growth for 10 years");
  - the company's own history and the industry median beside it;
  - a slider where the user changes growth, margin and discount rate.
- Bull, base and bear are the user's inputs, shown as a range. No target price, no "undervalued"; that keeps it on the information side of SEBI's line (see risks).

---

## 4. What competitors charge, and where StratLab can win

| Product | Price | What they're known for | What users say is missing |
|---|---|---|---|
| Screener.in Premium | Rs 4,999/yr | Fundamentals, custom screens, AI summaries, exports | No forecasts or analyst targets; Premium mainly pays off for heavy alert and export users ([Tapetide review](https://tapetide.com/compare/screener-in-review)) |
| Tijori | Rs 330/mo, about Rs 3,500/yr; Concall Monitor sold separately | Segments, 1,000+ operating metrics, reverse DCF, WhatsApp filing alerts | Stingier exports; 90% of customers come through Zerodha ([Entrackr](https://entrackr.com/news/zerodha-invests-5-mn-in-tijori-10817854)) |
| Trendlyne | GuruQ Rs 2,990/yr; StratQ Rs 9,900/yr; Pro Rs 8,900/yr | Deepest screener, forecasts, backtests, MCP | Steep learning curve, limited MF tools |
| Tickertape Pro | Rs 399/mo, Rs 2,999/yr | Simple screener, forecasts, red flags | "Gone downhill", requests open for years, basic filters paywalled ([TradingQnA, Oct 2025](https://tradingqna.com/t/what-happened-to-tickertape/188122)) |
| StockEdge | Rs 1,499 to Rs 11,994/yr | Ready-made scans, mobile | Technical-leaning |
| Value Research Stock Advisor | Rs 9,990/yr | Stock recommendations (SEBI-registered) | It is advice, not tools |
| MarketsMojo | About Rs 9,999/yr | Scores and recommendations | Opaque scores |
| Moneycontrol Pro | Rs 499/yr (coupon) | News, forecasts, Portfolio X-Ray | Shallow |
| Koyfin | $39 / $79 a month | Global data and dashboards | Little India depth |
| Fiscal.ai | $39–$79/mo (yearly) | KPIs and segments, Copilot with citations | US-centric |
| Seeking Alpha Premium | $299/yr | Crowd research, quant ratings | US only |
| AlphaSense | About $10–20k per seat per year | Search over filings and expert calls | Institutional price |
| Simply Wall St | About $10/mo | Snowflake visuals, narratives | Generic, light on India |

Indian prices are from [Tapetide's Oct 2026 table](https://tapetide.com/compare/stock-research-subscription-prices-india). Tapetide is itself a competitor, so check before quoting. Global prices: [Koyfin](https://www.koyfin.com/pricing/), [Seeking Alpha](https://about.seekingalpha.com/premium-subscription-price-update), [Sacra on AlphaSense](https://sacra.com/c/alphasense/), [Business Quant](https://businessquant.com/resources/top-stock-research-tools).

**Where we sit on price.** Basic at Rs 699/month (Rs 6,999/yr) is above Screener, Tijori and Tickertape. It sits with Value Research and MarketsMojo, which sell recommendations. So we must give clearly more than data. The three decks plus forensics are that "more".

**Where StratLab can clearly win:**
1. **Forensics with page citations, for retail.** Only PMS houses like Ambit and Marcellus do this, and only for their own portfolios.
2. **Theme → industry guide → company in one click.** No Indian tool explains how an industry works and then places each company in it. Tijori has sector data, but no guides and no decks.
3. **Every number traced to its filing, held by a gate.** The AI tools (Screener AI, Trendlyne MarketMind, Tapetide, Multibagg) answer fast, but investors say they can't trust unsourced output. Our grading gate is a selling point; say so on the page.
4. **Personal.** The Zerodha holdings link plus flags and "what changed" across the portfolio. Tijori has the Zerodha channel for alerts but not the forensic layer.

---

## 5. Risks

**SEBI research-analyst rules.**
- **Who the rules now reach.** The Dec 2024 amendment and the 2025 FAQs widened the RA definition. Commentary on the FAQs says it now reaches "fintech enterprises, digital advisory platforms, and technology-driven research aggregators that use algorithmic or AI-based analytical tools". RAs must also disclose how far they use AI. ([SCC Online](https://www.scconline.com/blog/post/2024/12/19/sebi-research-analyst-third-amendment-regulations-2024/), [Legal500 on the FAQs](https://www.legal500.com/intelligence/india/corporate-commercial-law/understanding-sebi%27s-2025-faqs-on-research-analysts-a-business-centric-analysis))
- **The newest rules are unread.** A further amendment took effect 9 Nov 2026 ([SEBI](https://www.sebi.gov.in/sebi_data/attachdocs/oct-2026/1792127227860.pdf)). Its text has not been read for this note.
- **The line to stay on.** StratLab today keeps to facts only, never a view. Keep it there:
  - no target prices, ratings, "buy/sell/undervalued" or scores that read as a verdict;
  - bull/base/bear only as the user's own inputs;
  - forensic flags worded as facts with sources, never "fraud".
- **Hidden scores.** The checklist already keeps pass/watch/fail out of the words shown. Keep doing that.
- **Get a lawyer's read before charging for #1 and #5.** Paid, company-specific analysis is exactly what the RA rules target.
- **Cost of registering, if ever needed.** PrimeInvestor shut its research subscription in Apr 2026, citing compliance cost and limits on showing its track record ([PrimeInvestor FAQ](https://primeinvestor.in/reports/whats-changing-at-primeinvestor-faq/)).
- **Partner tie-ups.** SEBI's Jan 2025 rules bar regulated entities, such as brokers, from associating with unregistered people who give advice. "Education" may use only prices at least three months old. ([Business Today](https://businesstoday.in/markets/stocks/story/sebis-clampdown-on-finfluencers-cannot-use-live-stock-market-data-in-educational-content-462704-2025-01-31)) This matters if a broker tie-up is ever on the table.

**Data availability in India.**

Good:
- Half-yearly related-party transactions are filed in XBRL on NSE ([NSE circular](https://nsearchives.nseindia.com/web/sites/default/files/inline-files/NSE_Circular_06092021.pdf)).
- Pledge data comes from the depositories, updated daily, plus Reg 31 filings ([NSE](https://www.nseindia.com/companies-listing/corporate-filings-pledged-data), [BSE](https://bseindia.com/corporates/Regulation_31.aspx)).
- Results XBRL, call transcripts and presentations are on the exchanges.
- Rating rationales are free on the rating agencies' sites.

Hard:
- Contingent liabilities, the auditor's report detail, CARO and exceptional items live only in annual-report PDFs. Layouts vary, small caps file scans, and reports arrive once a year (Jul–Sep).
- Mutual-fund scheme portfolios come from each AMC in different formats.
- Screener scraping (`intel/screener.py`) is fragile and could be blocked.
- Keep the gate's rule: a flag we can't source is not shown.

**Cost.**
- Railway is held to $20/month, so annual-report reading must run as a batch once a year per company, on the relevant sections only, stored and shared (as deep-dive reads already are). A rough order: a few lakh tokens per large company per year, done once for everyone, not per user.
- "What changed" is mostly a diff with no AI. AI is used only for the short summary line.
- WhatsApp costs per message, so keep it to Basic and Pro.

**Product risk.**
- A false red flag on a named company is a reputation and legal risk. Word every flag as a fact with its source and the company's own explanation where one is filed, and let the gate hold anything uncertain.
- Too many flags become noise. Show the 3–5 that stand out against the industry, and list the rest below.

---

## Sources (main)
- Screener premium features and price: https://www.screener.in/premium/
- Indian price table (Oct 2026): https://tapetide.com/compare/stock-research-subscription-prices-india
- Tijori features (reverse DCF in paid): https://www.tijorifinance.com/in/features/
- Zerodha $5M into Tijori: https://entrackr.com/news/zerodha-invests-5-mn-in-tijori-10817854
- Tickertape complaints: https://tradingqna.com/t/what-happened-to-tickertape/188122
- Ambit forensic signals: https://www.ambit.co/public/Ambit%20Good%20%20Clean%20Portfolio_Jun_26.pdf
- Marcellus forensic deciles: https://marcellus.in/blogs/spotting-the-liar-in-the-boardroom/
- Gensol warning signs: https://finshots.in/markets/the-curious-case-of-gensol-engineering-2 and https://business-standard.com/markets/news/diversionary-tactics-fund-misuse-at-gensol-raises-red-flags-again-125042401585_1.html
- ValuePickr posts (reverse DCF, red flags, promise trackers): linked in the table above
- SEBI RA amendment: https://www.scconline.com/blog/post/2024/12/19/sebi-research-analyst-third-amendment-regulations-2024/
- RPT XBRL on NSE: https://nsearchives.nseindia.com/web/sites/default/files/inline-files/NSE_Circular_06092021.pdf
- Koyfin: https://www.koyfin.com/pricing/; AlphaSense: https://sacra.com/c/alphasense/; Seeking Alpha: https://about.seekingalpha.com/premium-subscription-price-update

Not reached: Reddit (r/IndianStreetBets, r/IndiaInvestments) blocked automated reads from this machine, so community evidence comes from ValuePickr and TradingQnA instead. App-store reviews were reached only through aggregators.
