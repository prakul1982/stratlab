# Research picks: what to build next for one-click stock and theme research

Written 16 Dec 2026 by the read-only researcher. Status: IN PROGRESS (sections fill in as research lands).

## 0. What StratLab already has (from the repo, so we don't rebuild it)

| Area | What exists | Where |
|---|---|---|
| Theme analysis deck + industry guide | Theme engine v2 (staged pipeline, gates, grades), "How the industry works" guide deck | `app/theme_engine/`, `app/guide_deck.py`, `app/deck.py` |
| Company deck | Thin today: deep-dive slides + company-page sections (price, margins, quarters, cash/debt, holding, peers, AI read, events) | `app/deck.py`, `app/company_deck.py` |
| Company deep dive | Growth, margins, capex from reported numbers; business model and capex plans read from presentations and call transcripts | `app/deepdive.py` |
| Promise tracker | Already built as the **Management report card**: targets stated on calls vs reported numbers | `app/report_card.py` |
| Investor checklist | Fixed rules: growth, ROE/ROCE, debt, profit-to-cash, FCF, promoter holding, insider flow, red-flag filings, fund raises, report card | `app/checklist.py` |
| Red-flag filings | Daily keyword rules on exchange announcements: fund raises, pledges, auditor/director exits, defaults, regulator action, rating downgrades | `app/redflags.py`, `app/intel/filings.py` |
| Who's buying and selling | Insider trades (with pledges), SAST, bulk and block deals; named 1% holders by quarter; FII/DII cash flows; participant OI | `app/deals.py`, `app/shareholders.py`, `app/investors.py`, `app/positioning.py` |
| Portfolio X-ray | XIRR vs index twin, sector mix, MF look-through; Zerodha link | `app/xray.py`, `app/holdings.py`, `app/kite_service.py` |
| Results and calls | Results calendar + results-day messages to trackers; earnings-call calendar with transcript/audio/presentation links | `app/results.py`, `app/concalls.py` |
| Filings search | Full-text search inside filings and transcripts (snippets + link) | `app/doc_search.py`, `app/doc_store.py` |
| Monthly business updates | Auto sales, bank deposits/advances etc. read from filings into numbers | `app/biz_updates.py` |
| Customer/supplier map | Links between companies named in order-win filings | `app/supply_links.py` |
| Theme "What changed" | Change log per theme (companies added/removed/moved, figures) | `app/intel/theme_changes.py` |
| Excel | Theme workbook (companies, medians, peers, valuation, what changed, sources) | `app/intel/theme_workbook.py` |
| Peers / statements | Peer tables, statements by year and quarter, shareholding by quarter | `app/company_tables.py` |
| Alerts, watchlists | Price/indicator alerts, insider/bulk alerts, multiple watchlists, Telegram/email, My Stocks newsletter | `app/stock_alerts.py`, `app/watch_store.py`, `app/newsletter/` |
| Surveillance | ASM/GSM/ESM, T2T, F&O ban | `app/surveillance.py` |
| Screens, backtests, tax, money | Screens + backtests, formula screens, tax tools, MF, net worth | many |
| Ask | Search box AI that routes to actions/answers; MCP server for AI assistants (Pro) | `app/ask.py`, `app/mcp_server.py` |

Prices today: Free, Basic Rs 699/month (Rs 6,999/yr), Pro Rs 1,999/month (Rs 19,999/yr) (`app/plans.py`).

### Gaps (not found in the code)
- No reverse valuation / "what the price assumes" / bull-base-bear.
- No head-to-head company comparison deck (peer tables exist; no 2-3 company deck).
- No company-level "what changed since last time" note (theme-level exists).
- No forensic reads from annual reports: related-party transactions, contingent liabilities, auditor's report text (KAM, emphasis of matter, CARO), CWIP ageing, standalone vs consolidated gap, exceptional items recurrence. Today's red flags are announcement keywords only.
- No company Excel model with sourced numbers (theme workbook only).
- No "ask the deck" with filing citations (search exists, answers with citations do not).
- Portfolio X-ray does not yet roll holdings up to themes or carry red flags across holdings.

## Notes in progress (raw evidence, kept so a stop loses nothing)
- Prices (Oct 2026, from Tapetide's table, a competitor's page, so check before quoting): Screener Premium Rs 4,999/yr; Tijori Rs 330/mo or Rs 3,500/yr (paid adds reverse DCF, metric history); Trendlyne GuruQ Rs 2,990/yr, StratQ Rs 9,900/yr; Tickertape Pro Rs 399/mo, Rs 2,999/yr; Value Research Stock Advisor Rs 9,990/yr; StockEdge Rs 1,499 to Rs 11,994/yr; MarketsMojo ~Rs 9,999/yr; Moneycontrol Pro Rs 499/yr (coupon). https://tapetide.com/compare/stock-research-subscription-prices-india
- Global: Koyfin $39/$79 a month; Fiscal.ai $39-$79/mo yearly; Seeking Alpha Premium $299/yr; AlphaSense ~$10-20k/seat/yr.
- ValuePickr posts routinely carry "Reverse DCF: what is the market assuming", "Risks, red flags and contingent liabilities", RPT scrutiny, "monitorables tracker". Search: forum.valuepickr.com search.json.
- Zerodha put $5M into Tijori (Nov 2025) for Concall Monitor and WhatsApp filing alerts; 90% of Tijori customers come via Zerodha.
- PrimeInvestor shut its research subscription (Apr 2026) citing SEBI compliance cost and track-record communication limits.
- RPT data: half-yearly Reg 23(9) RPT disclosures are filed in XBRL on NSE (machine-readable). Pledge: NSE/BSE pledge data (depositories, daily) + Reg 31 filings.
