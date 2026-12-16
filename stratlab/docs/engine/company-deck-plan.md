# StratLab company deck, full depth: plan

Written 16 Dec 2026 for the owner's 13 Dec asks: "the company decks we make are all not very in depth; if someone wants a whole deck for a stock, everything should be one click away, like we are doing in themes", and "add hidden things in themes and companies which a normal investor would overlook, from filings".

I only read code for this plan; nothing was changed. Paths are relative to `stratlab/backend/` unless they start with `frontend/` or `docs/`.

It builds on:
- `docs/engine/engine-plan.md` (the theme engine);
- `docs/engine/design-brief.md` (depth, details, visuals);
- `docs/engine/RESUME.md` §3 item 4 (the owner's company-deck brief);
- `docs/engine/research-picks.md` ("What most investors miss" is pick 1).

---

## 0. Summary

Today's company deck is the deep-dive deck (`app/deck.py` `plan()`, lines 502–723) with the company page's sections woven in (`app/company_deck.py` `weave`). It has three structural limits:
- **It is thin by construction.** It shows 5–10 years of a few lines, 8 quarters, one peers table, an AI paragraph and an events list. It has no sector lens, no segments over time, no working capital, no valuation history, no peers-vs-theme, no ownership detail beyond the category bars, no who-is-buying, and no forensic checks.
- **It is not one click.** When the document read or the report card is missing, it prints a "Not in this deck yet: press Read the documents / Check past calls" page (deck.py:688–702).
- **It has no blocking gate and no golden set.** Its figures are recomputed on the page itself, with the same procedural layout problems the theme engine replaced (engine-plan D5, D6).

The fix is the theme engine's own recipe, applied to one company:
1. **One validated `CompanyModel`.** Every number is computed once, with its source, period and content hash. The model is built from what the server already stores, plus a small number of new structured readers.
2. **The theme engine's documents, layout, visuals and renderers, reused.** The company deck becomes a new DocSpec kind drawn by the same paginator, viz library and PDF/PPTX/SVG renderers. It is picture-first, with a lead visual and an action title on every page, and sector-aware through the same lens families.
3. **Gates that block, a golden set of 15 real companies, and the same switch-over.** Shadow builds run first, the best graded version is served, the known-issues notice shows when a P0 remains, and rollback is one click per company.

"What most investors miss" is built inside this, in two steps:
- **v1** uses structured filings and stored data only.
- **v2** reads annual reports in a yearly batch.

Every flag is a fact with its filing, year and page, compared with its industry's median. The gate holds any flag it cannot source.

There are six releases (phases), each shippable on its own and sized for one or two builders. Honest effort is about **65–82 agent-days**, about 7–9 calendar weeks with two builders. Phases 1–2 already replace today's deck with a deeper, gated one; phase 3 adds the forensic section.

**Sequencing (RESUME §3).** Start after the theme switch work: polish171 (the engine renderers for downloads) is live, and hospital and private-bank are on v2. Phase 0 depends on polish171's renderer path.

---

## 1. What exists today (read from the repo)

### 1.1 Today's deck and how it is served
- **Route.** `GET /research/deep/{symbol}/deck?format=pptx|pdf` (`app/main.py` `deep_dive_deck`, about line 5030).
  - It builds `deep_base` (a live Screener read through the rate limit, NSE announcements, insider trades and price status), then `deep_view`, `deck_cover` and `company_deck.gather` (stored page, cached candles, holding quarters, peers, the stored AI read, the results calendar).
  - It then calls `deck.build` / `deck.build_pdf`.
  - No gate, no stored model; the file is not kept.
- **Plan limits.** `plans.DECK_RULES`: a company deck is Basic and Pro only, PDF or PPTX. `decks_per_month` is Free 1 (theme PDF only), Basic 5, Pro unlimited, and is counted once per company per month across both formats (`main.check_deep` with mark `deck:{region}:{sym}`). The frontend button is `frontend/src/pages/DeepDive.tsx:222`.
- **Pages today** (deck.py `plan` plus `company_deck.weave`): cover with tiles; at a glance; sales and profit; price over the year; margins and returns; quarters bars and table; capex and cash table; cash and debt columns; business model; operating measures; capex plans; who owns it; peers; AI read; events; report card; investor checklist; "Not in this deck yet"; sources.

### 1.2 Company data the server already holds

| Data | Where | Depth | Notes |
|---|---|---|---|
| Statements: P&L, balance sheet, cash flow, Ratios table, shareholding by category, quarters | `intel/screener.py` `parse` (sections `quarters`, `pl`, `balance`, `cashflow`, `ratios_table`, `shareholding`) | About 12 years, about 13 quarters, about 12 shareholding quarters | Read live in `deep_base`. Kept in memory only (`Screener.kept`, 150 companies, 3 days). `_both` reads the consolidated and the standalone page, but `_pick` throws one away |
| Stored page facts | `stock_pages.facts` (`FACTS_VERSION` 11) | **5 years** (`YEAR_KEYS`), 8 quarters, the Ratios table's working-capital days (`kept_ratios`, 5 years), lender figures | The theme engine reads these (`theme_engine/figures/facts.py`) |
| Derived numbers | `deepdive.numbers` | 10 years: sales, profit, OPM, capex (reported or estimated), CFO, FCF, debt, ROE, other income, interest, depreciation, PBT, tax %; 12 quarters | Pure function over the Screener page |
| Business read, capex plans, operating measures | `deepdive.read` / `stored` | Quote-checked AI read of presentations and annual reports | Made only when a person presses "Read the documents" |
| Management report card | `report_card.py` (`deep:card:v3:<SYM>`) | Targets from calls with quote, call and settled result | Press "Check past calls". The view carries a `score`, which must never be printed (see §9) |
| Sector figures from presentations | `intel/kpi_collect.py` | Quote-checked family measures and segment splits | Runs in an idle turn, only for companies counted in engine themes |
| Banks' and insurers' filed ratios | `intel/sector_metrics.py` (results XBRL, "Integrated Filing – Financials") | GNPA, NNPA, CET1, credit cost, NII/assets; insurers' solvency, claims, combined ratio, persistency | The general Ind AS results format is **not** read |
| Business updates (monthly numbers) | `biz_updates.py` | Up to 60 filings a company | |
| Announcements, classified | `intel/filings.py` `RULES` | 365 days live; market-wide red flags stored 400 days (`redflags.py`) | Covers auditor resigned, pledge, preferential, warrants, QIP, rights, rating downgraded or revised, director or KMP resigned, officer change, default, regulator action |
| Insider trades, SAST, bulk and block deals | `deals.py`, `filings.NSEFilings.insider_trades/sast/bulk_deals/block_deals` | Company list read live (cached an hour); market day lists stored | PIT rows include pledges, releases and invocations |
| Named 1% holders | `shareholders.py` (shareholding XBRL, `shp:co:<SYM>`) | 4 quarters | The promoter **pledge percentage is not parsed** (`company_tables.PLEDGE_NOTE`) |
| Transcripts and presentations, with page numbers | `doc_store.py` / `doc_index.py` | NIFTY 500, last 2 years | India **annual reports are not indexed** (`INDIA_KINDS`); US 10-K business, risk factors and MD&A are |
| Customers and suppliers from order wins | `supply_links.py` | Quote-checked | |
| Results calendar, calls calendar | `results.py`, `concalls.py` | | |
| Theme membership by company | `public_themes.themes_of` (hourly, from stored entries); engine models in the store | Layer, role, layer medians, lens KPIs | |
| Prices | `scan._cache` candles, `research_hub.chart` | 1 year in cache; longer on request | |
| US | `sec.py` company facts (10 years), 8-K items in `redflags.py` (4.01 auditor change, 4.02 non-reliance, 5.02 officers), Form 4 via Finnhub, 13D/G | | |

### 1.3 Theme engine parts to reuse (`app/theme_engine/`)

| Part | Reuse for companies |
|---|---|
| `contracts.py`: SourceRef, Period, FigureValue, Quarter, Holding, Close, Event, Segment, Finding, GateReport, Block, DocSection, DocSpec | **Directly.** DocSpec.kind gains `"company"` and `"company_web"` (an additive change) |
| `hashing.py`, `store.py` (content-hash keys, publish pointer, `good`), `versions.py` pattern, `overrides.py` pattern | **Directly.** Company stages get their own `versions.py` and CHANGELOG |
| `figures/`: `rows.py` (FigureValue states, `period_end`, `NOT_FOR_LENDERS`), `bounds.py` (F7 ranges), `marks.py`, `market_value.py`, `working_capital.py`, `quarters.py`, `segments.py`, `segment_splits.py`, `sector_reads.py`, `kpi_catalog.py`, `sector_kpis.py`, `readers.py` | **Directly.** Called per company, already keyed by (region, symbol, hash), never by theme |
| `lens/library.py` and `lens/lenses/*.json` (24 families: KPIs with ids, units, ranges, readers; segment taxonomy) | **Directly**, plus an additive `"company"` block per family (§3.6) and a company→family picker |
| `docs/fmt.py` (one formatter), `docs/spec.py` (cells, blocks, C/N checks), `docs/sections/base.py` helpers | **Directly.** `ref_cell` takes the refs module as a parameter (an additive change) |
| `narrative/text.py`, `narrative/blurbs.py` (weak-line checks), `narrative/headlines.py` (slots) | **Directly** |
| `layout/` (tokens, measure, grid, templates, paginate, table, scene, blocks), `viz/` (bars, lines, mix, points, multiples, tiles, waterfall, flow, matrix, diagram), `render/` (pdf, pptx, svg), `bridge.py` | **Directly.** A new block kind or two (§4) |
| `gates/`: consistency C1–C5, layout L1–L9, design D1–D3, D5–D7, D10, D12, figures F1, F3, F4, F7–F9, `run.grade` | **Directly**, through the Resolver's refs module. D4 gains a company body range |
| `best.py`, `known_issues.py`, `switch.py`, `serve.py` patterns, `v1_grade.py`, `tools/review_deck.py`, `tools/golden.py` | **Generalised** with a subject (theme or company). Company copies only where the theme ones are theme-shaped |
| `universe/`, `model/aggregates.py`, `lens/claims.py`, the guide | **Not used.** The company has no membership. Peer medians come from the theme's model aggregates or from the company model's own peer aggregates |

---

## 2. Principles (company decks)

1. **One model, two outputs.** The company deck (PDF and PPTX) and, later, the company web page render one `CompanyModel` through the same section builders. No renderer computes a number.
2. **Every number is traced.** Each FigureValue carries its source (stored page and basis, results XBRL, filing URL, document and page), its period end and a content hash. C1 checks every printed number against its model id.
3. **Picture-first.** Every body page leads with a visual and has an action title (the finding with its figure), one message per page and a source line. There are no empty or "continued" pages, and no two of the same chart in a row.
4. **Sector-aware by data.** The company's lens family picks its pages, measures and valuation basis from the lens file. A bank never shows EBITDA or a cash conversion cycle.
5. **Facts, not advice.** No target price, rating, recommendation, "undervalued" or company score. Scenarios are only the user's inputs. Forensic items are worded as filed facts with both plain readings (§9).
6. **The gate blocks.** A P0 is not served. The best graded version is served instead, with the known-issues notice when every candidate has a P0. A forensic flag that cannot be sourced is held, never printed.
7. **One click.** The click gives a deck. Missing reads are started in the background within a shared budget, and the deck says what was not read yet on its method page. It never asks the user to press other buttons.
8. **Bounded.** Nothing runs always-on. A build happens on a click or in an existing idle turn, one at a time. Caches are bounded, and nothing is written to the container's /tmp.

---

## 3. Architecture

### 3.1 Stages

```
stored inputs ─► A Identity: header, lens family (with evidence), theme links, peer set
              ─► B Figures: long statements (both bases), quarters, ownership, trades, events, ratings*, RPT*, results XBRL*, sector KPIs, segments, business read, report card, prices
                 C Model: ratios and growth once, peer aggregates, valuation history, reverse-valuation grid, family baselines
                 D Flags and insights: forensic rules → Flag[]; findings for the cover
                 E Narrative: figure-free titles with {ref} slots; the company's own-words blurb
                 F DocSpec {company, company_web}
                 G Layout → scenes → PDF / PPTX / SVG   (theme_engine/layout, viz, render)
                 H Gates after B, C, D, F, G → GateReport; the publish pointer moves only on pass
(* new readers: phase 3)
```

Every artifact is stored under `hashing.stage_key(stage, COMPANY_STAGE_VERSION[stage], sorted input hashes)` in the shared store (kind `engine:company:<stage>`).

### 3.2 Package (new code; today's deck untouched until the removal step)

```
app/company_engine/
  __init__.py  CHANGELOG.md  versions.py  contracts.py  contracts.schema.json
  pipeline.py            run(region, symbol, readers, store, built_at) -> Built(model, flags, report, model_key)
  identity.py            A: CompanyHeader, theme links (public_themes.themes_of + published engine models), peer set
  family.py              the company's lens family: theme layer family > industries.json > lens "names" regex on its own words; with evidence
  industries.json        exchange/Screener industry path -> lens family (data, owner-editable)
  readers.py             production readers (stored only; the tests' and captures' readers have the same shape)
  figures/
    long.py              10-year statements from the stored long piece, as FigureValues (both bases)
    keep.py              writes the long piece whenever Screener is read whole (deep_base, page build), kind "company:long"
    quarters.py          12 quarters (extends theme_engine/figures/quarters.py: OPM, other income, EPS)
    ownership.py         holding quarters (company_tables.holding_quarters), pledge %, named holders (shareholders.py)
    trades.py            insider/SAST/bulk/block (deals.py), 24 months, by category and side
    events.py            classified filings over 3 years (filings.classify), results calendar, management changes
    sector.py            family KPIs: theme_engine figures/sector_reads + sector_metrics + kpi_collect, with history
    segments.py          theme_engine figures/segments + segment_splits + kpi_collect splits, by period
    business.py          deepdive.stored (business, plans, measures), report_card.view (rows only; never the score)
    price.py             closes, index, 52-week range, results-day moves (price change on each results day vs the index)
    ratings.py           (phase 3) rating actions from the exchange's rating filings
    rpt.py               (phase 3) related-party transactions XBRL (Reg 23(9), half-yearly)
    results_xbrl.py      (phase 3) general-format results XBRL: exceptional items, other income, by quarter
  model/
    build.py             CompanyModel
    ratios.py            every ratio, growth rate and series computed once (the only writer, like model/aggregates.py)
    peers.py             peer aggregates: the theme layer's published aggregates when the company is counted there, else its own (n, of, excluded)
    valuation.py         multiple history (P/E or P/B band), reverse-valuation grid (arithmetic over stated inputs only)
    baselines.py         family medians and percentiles of each checked measure, from stored page facts (weekly idle batch)
  flags/
    rules.json           each check: id, group, inputs, rule, thresholds, rule version, template ids, markets, phase
    rules.py             evaluate rules -> Flag[] with facts, sources and industry standing
    wording.py           templates, the two plain readings, banned words
    holds.py             owner holds with a mandatory reason (overrides.py pattern, admin route)
    annual/              (phase 5) finder.py, extract.py, batch.py: annual-report sections, quote-checked
  narrative/
    headlines.py         action titles with slots (theme_engine/narrative/text.py reused)
    findings.py          the cover's 5–7 findings, each a fact with its figure
  docs/
    refs.py              ids -> display, the same API as theme_engine/docs/refs.py (resolve, display, value, usable)
    deck.py              SECTIONS order; per-family page variants from the lens "company" block
    web.py               (phase 4) the company web page spec
    sections/            cover, findings, business, segments, lens, financials, margins, cash, working_capital, balance,
                         lenders, insurers, quarters, peers, valuation, assumes, management, ownership, trades, risks,
                         events, flags, positives, changes, method, appendix
  gates/
    company.py           K1–K10
    flags.py             X1–X9
    advice.py            S1–S4
    run.py               all of them plus the reused C/N/L/D/F checks; grade = theme_engine.gates.run.grade
  serve.py               mode per company, build on click (202 while building), best version, known issues, files
  switch.py              stored per-company and global modes, rollback, auto rule (theme_engine/switch.py pattern, key "cswitch:")
  v1_grade.py            today's deck graded: deck.probe on its slides + tools/review_deck deterministic pass on the PDF
tools/company_capture.py   freeze a company's inputs through an admin read-only route
tools/golden.py            gains --kind company (diff / approve / check)
tests/golden_company/<SYM>/{inputs.json.gz, truth.yaml, approved.json}
tests/company_engine/      unit, gate, wording, leak and memory tests
```

**Additive changes inside `app/theme_engine/` (phase 0, one small PR; theme golden diffs must be zero):**
- `docs/spec.py`: `ref_cell` and `safe_cell` take an optional refs module. The default stays the theme's.
- `gates/consistency.py`: c1 and c4 use the `Resolver(refs_module)` they are given (the constructor already accepts one).
- `contracts.py`: DocSpec.kind adds `"company"` and `"company_web"`, and `contracts.schema.json` is regenerated.
- `gates/design.py`: `BODY_PAGES["company"] = (16, 26)`.
- `best.py`, `known_issues.py`: a `subject` parameter. `PLAIN` gains wording for the K, X and S codes. Store keys take a subject prefix, so theme keys are unchanged.
- `lens/lenses/*.json`: an additive `"company"` block (§3.6). `lens/library.problems` validates it.

### 3.3 Contracts (`company_engine/contracts.py`, pydantic, `extra="forbid"`, additive-only after phase 1 day 2)

Types reused from `theme_engine.contracts`: FigureValue, SourceRef, Period, Quarter, Holding, Close, Event, Segment, Finding, GateReport, DocSpec.

**CompanyHeader**
- symbol, region, name, former_names[], exchange, isin
- industry_path[], family, family_evidence[{kind: theme_layer | industry | words, text, source_ref}]
- basis (consolidated | standalone), basis_note, fye_month, currency, unit
- listed_on, demerger_on?
- engine_version, built_at, prices_as_of, figures_as_of, latest_filing_at, input_hashes{}

**Statements**
- years[{label "Mar 2026", end, months}]
- lines{line_id: FigureValue[] by year}. The lines:
  - P&L: sales, expenses, ebitda, opm, other_income, interest, dep, pbt, tax_pct, profit, eps, dividend_payout;
  - balance sheet: equity_capital, reserves, net_worth, borrowings, other_liabilities, fixed_assets, cwip, investments, other_assets, cash;
  - cash flow: cfo, cfi, cff, capex, capex_reported (bool by year), fcf;
  - Ratios table: receivable_days, inventory_days, payable_days, ccc, wc_days, roce;
  - derived: roe, shares.
- standalone{sales, profit, net_worth, borrowings: FigureValue[]}. Kept from the page `_both` already reads.
- restated[{year, line, before, now, seen_at}]
- not_comparable[{year, why}] (a 9- or 15-month year, a demerger)
- source: SourceRef (Screener page and basis, with the fetched_at hash). The second source (results XBRL) is in phase 3.

**Quarterly**
- quarters[≤13 × {period_end, label, sales, profit, opm, other_income, exceptional?, eps?, sales_yoy, profit_yoy, state}]
- seasonality{Q1..Q4 share, years}

**Ratios** (model/ratios.py; each a Series or a FigureValue)
- growth: sales and profit CAGR over 3, 5 and 10 years, with n.m. on a tiny base (`deepdive.tiny_base` rule).
- margins: ebitda and net by year. Returns: roe, roce, or roa for lenders.
- cash: cfo_to_profit by year, cumulative over 5 and 10 years.
- capex_to_dep, fcf_margin.
- leverage: debt_equity, debt_ebitda, interest_cover.
- cwip_share, other_income_share_of_pbt, effective tax, share_count_growth over 5 years, dividend payout.

**Lens**
- family, kpis[{id, name, unit, values: FigureValue[] by period, family_median?, status: populated | not_disclosed}], valuation_basis (pe | pb | ev_ebitda | p_ev), pages[] (from the lens "company" block).

**Segments**
- periods[{period_end, segments[{name, revenue, share_pct, ebit?, mapped_to?}], source_ref}], state

**Peers**
- basis (`theme:<id>/layer:<id>` | `industry:<name>`), members[{symbol, name, figures subset, source}], aggregates{id: Aggregate} (median, p10, p90, n, of, excluded), self_excluded = true.

**Valuation**
- close{price, date}, cap, pe, pb, ev_ebitda, div_yield
- history{metric: Series (month-end multiples over 5–10 years from closes and trailing EPS or book), median, p10, p90}
- assumes{grid: [{discount_rate, exit_multiple, implied_growth_10y}], inputs_named[], company_history{3y, 5y, 10y}, family_median}
- Never a single "fair value".

**ThemeLink**
- theme_id, name, layer_id, layer_name, role, counted (bool), url, model_key.

**Ownership**
- quarters[{period_end, promoter, fii, dii, govt, public, others, holders_count, pledge_pct?}]
- named[{holder, pct, change_pts, quarter, kind}]
- trades[{date, kind (insider | sast | bulk | block), who, category, side (bought | sold | pledged | released | invoked), qty, value, pct_after, url}]
- trade_summary{window, promoter_net_value, insider_net_value, pledges, releases, invocations}

**Management**
- promises[{what, period, target, actual, result (met | missed | pending | unchecked), quote, said_on, source_ref}]. The counts are shown; the score never is.
- changes[{date, role (CFO | CS | CEO/MD | independent director | auditor), kind (resigned | appointed | term_ended), reason_quote?, url}]

**Events** — Event[] (theme Event plus `label` and `severity_rule`), next_results{date, purpose}.

**Rating** (phase 3) — date, agency, instrument, rating, outlook, action (upgrade | downgrade | reaffirm | watch | withdrawn | not_cooperating), rationale_quote?, source_ref.

**Business**
- summary{text, source_ref, ai: true}, customers?, drivers[], risks_named[{text, quote, source_ref}], capex_plans[{what, amount, timeline, status, quote, source_ref}].
- Figures inside AI text are not allowed (N1). Measures come only as quote-checked FigureValues.

**Price**
- closes (1y daily, 10y month-end), index rebased, range_52w{low, high, last}
- results_moves[{results_date, move_pct, index_move_pct}] (last 12 results)

**Flag**
- id (rule id), group (cash | working_capital | related_party | pledge | insider | dilution | capex | other_income | exceptional | consolidation | auditor | management | rating | concentration | tax | positive)
- direction (check | positive), period{label, end}
- measure: FigureValue (the number compared, with its inputs' refs)
- facts[{text_template_id, slots{}, value?: FigureValue, source: SourceRef{kind, ref url, title, filed_at, page?, hash}}]
- industry{family, median, p10, p90, n, scope id} | null, standing (beyond_p90 | above_median | within_range | below_p10 | no_comparison)
- rule{id, version, threshold_text}, readings{one, other} (the two plain readings), company_said?{quote, source}
- state (shown | held | history), held_why?, first_seen, last_seen

**DataGap** — section, what, why (not_disclosed | not_read_yet | not_filed_in_market | source_unavailable | too_few_peers).

**CompanyModel**
- header, statements, quarterly, ratios, lens, segments, peers, valuation, themes[ThemeLink], ownership, management, events[], ratings[], business, price
- flags[] (shown and history only; held flags live in the gate report), positives[], changes? (phase 4), data_gaps[]

### 3.4 The long piece (the 10-year data source)
The stored page facts keep 5 years only, and the 12-year Screener page lives only in memory (150 companies, 3 days). A deck must not depend on a live Screener read, which is fragile and rate-limited.

- **What it keeps.** The full P&L, balance sheet, cash flow and Ratios tables, the shareholding table, the quarters, plus the standalone page's sales, profit, net worth and borrowings by year. Both basis pages are already read by `Screener._both`.
- **Where.** Kind `company:long`, key (region, symbol), value {tables, fetched_at, basis, hash}, about 20–40 KB a company, compressed by the store.
- **When.** Written by `figures/keep.py` whenever a Screener read comes whole. The hook is in `main.deep_base` after `research_hub.screener.company`, and in the stock page build. No new reads are made.
- **Bound.** Kept for companies opened in the last 180 days plus the NIFTY 500. A weekly idle sweep removes the rest.
- **Restatements.** When a new piece differs from the last stored one for a past year by more than 1%, `restated[]` records it (K5).

### 3.5 What the company's family decides
`family.py` chooses, in order:
1. the lens family of the theme layer the company is counted in (a published engine model);
2. `industries.json` (the exchange basic industry / Screener path mapped to a family);
3. the lens `names` regex on the company's own description (`lens.library.says`).

The evidence is kept, and a conglomerate (segments in 2 or more families, none above 60%) gets its largest segment's family plus a "diversified" flag. That flag changes the segments page and turns off the family KPIs that need one business.

### 3.6 Lens files: the additive `"company"` block
```json
"company": {
  "valuation_basis": "pb",
  "pages": ["lenders_quality", "lenders_funding", "lenders_capital"],
  "skip": ["working_capital", "cash", "capex", "balance"],
  "flags_skip": ["inventory_days", "receivable_days", "cwip_age", "cfo_to_profit"],
  "flags_extra": ["gnpa_rise", "credit_cost_rise"],
  "peer_scatter": ["pb", "roe"]
}
```
Defaults (manufacturers): valuation P/E, every standard page, scatter EV/EBITDA against sales growth. Rules are data, so a new family needs no code.

### 3.7 Data sources in India: available vs missing

| Need | Available now | Missing (reader to build, phase) |
|---|---|---|
| 10-year statements | Screener page (both bases), `deepdive.numbers` | Stored long piece (P1). A second source for the last 8 quarters and 2 years: results XBRL general format (P3) |
| Working-capital days | Screener Ratios table (10+ years) | Keep all years in the long piece (P1) |
| Segments | Kept splits (`kpi_collect`, `segment_splits`, `biz_updates`) | Results segment XBRL by quarter (P3, with results_xbrl) |
| Sector KPIs | `sector_metrics` (banks, insurers), `kpi_collect`, `biz_updates` (autos' monthly units), `sector_reads` | `kpi_collect` widened from theme members to any company whose deck is opened (P2) |
| Shareholding by category | Screener table, 12 quarters | — |
| **Promoter pledge %** | Pledge events in PIT rows | Encumbered shares from the shareholding XBRL (`shareholders.py`: parser bump, P3). The exact elements are to be confirmed on the reader's first day |
| Named holders | `shareholders.py` (4 quarters) | Keep 8 quarters for decks (P3) |
| Insider, SAST, bulk and block | `deals.py`, live with a 1-hour cache | 24-month window per company, cached in the model (P2) |
| Preferential issues, warrants, QIP, rights | `filings.RULES` (365 days), `redflags` (400 days) | A 3-year announcements look-back per company, read once and kept (P2) |
| Management exits | `kmp_resign`, `officer_change`, `auditor_resign` rules | Reasons quoted from the resignation letter (independent directors' letters state reasons under Reg 30) (P3) |
| **Related-party transactions** | — | Reg 23(9) half-yearly XBRL: counterparties, kinds, amounts, loans, guarantees and investments to related parties (`figures/rpt.py`, P3) |
| **Credit ratings** | Keyword rules only (downgrade, revised) | The exchange's rating filings: agency, instrument, old and new rating, outlook, action, "issuer not cooperating" (rules, then a cheap AI read with a quote check; P3). Agency rationale pages are P5 and optional |
| Exceptional items (recurring) | Not separable in Screener | Results XBRL general format (P3) |
| Auditor's report: modified opinion, EoM, KAM, CARO | Auditor resignation by keyword | Modified opinion from the results filing where stated (P3). EoM, KAM and CARO from the annual report (P5) |
| Contingent liabilities, borrowing costs capitalised, CWIP ageing schedule | — | Annual report notes (P5). CWIP ageing has been required by Schedule III since FY22 |
| Customer or government concentration | Document read `customers` (quote-checked), `supply_links` | Annual report (P5) |
| Mutual-fund scheme-level buys and sells | — | Not planned (AMC formats vary; research-picks #8) |
| US | SEC facts (10 years), 8-K 4.01, 4.02 and 5.02, Form 4, 13D/G, 10-K sections | RPT (10-K Item 13) not indexed. US flags run on what is filed; India-only checks say "not filed in this market" |

---

## 4. Deck contents, page by page

The deck has about 18–24 body pages plus an appendix. Body page range D4: 16–26. Every page has an action title with its figure and a source line. Pages with no data are dropped and listed on the method page, never drawn empty.

Visual kinds come from the existing viz library. Two new kinds are needed:
- `flag_strip`: per check, a p10–p90 bar for the family with the median tick and the company's dot (viz/points.py style);
- `price_events`: a price line with dated markers (viz/lines.py plus markers).

| # | Page (section id) | Lead visual (kind) | Also on the page | Sector variants | Phase |
|---|---|---|---|---|---|
| 0 | **Cover** (`cover`) | `kpi_tiles`: market value; P/E, P/B or EV/EBITDA per family; ROCE or ROE (lenders: ROA, GNPA); sales growth over 5 years; debt/equity (lenders: CET1) | The company's own one-line description (no AI figures), family and theme link, dates (prices as of, figures as of, latest filing), disclaimer, known-issues line when served with a P0 | Tiles from the lens | 1 |
| 1 | **What the filings show** (`findings`) | `scorecard`: the company against the family median on 6 measures, dots | 5–7 one-line findings, each a fact with its ref ("Sales grew 14.2% a year over 10 years; the cement median is 9.1%") | Measures from the lens | 1 |
| 2 | **The business and how it earns** (`business`) | `waterfall`: where each ₹100 of revenue went in the latest year (materials, employees, other costs, depreciation, interest, tax, profit); or `money_flow` from segments to profit when segments exist | What drives revenue and the named customers (quote-checked, with source); capex plans with status | Lenders: interest earned → interest paid → opex → provisions → tax → profit. Insurers: premium → claims → expenses → investment income | 1 (P2 for the cost split from the Expenses schedules) |
| 3 | **Segments** (`segments`) | `segment_mix` stacked by year (share of revenue) | Segment EBIT margin lines when disclosed; mapped to the lens taxonomy | Conglomerate: `treemap` latest year plus mix by year. Single segment: page dropped ("one reported segment") | 2 |
| 4 | **The industry's own measures** (`lens`) | `kpi_tiles` with sparklines and the family median | `small_multiples` of 4–6 KPIs over 8–12 periods; "not disclosed" tiles named | Cement: EBITDA a tonne, volume, utilisation, realisation, capacity. Banks: GNPA, NNPA, credit cost, CET1, NII/assets, deposit growth, CASA/NIM when stated. Hospitals: ARPOB, occupancy, beds, ALOS. IT: deal wins, attrition, utilisation, headcount. Pharma: US/India mix, R&D %, approvals. Autos: monthly units, EV share, mix. Insurers: VNB margin, APE, combined ratio, solvency, persistency. Telecom: ARPU, subscribers. FMCG: volume growth, ad spend. Power: PLF, MW. Real estate: pre-sales, collections. And so on for all 24 families | 2 |
| 5 | **Ten years of sales and profit** (`financials`) | columns (sales) with a net-margin line | CAGR tiles over 3, 5 and 10 years with n.m. rules; restated years marked | Lenders: total income and profit | 1 |
| 6 | **Margins and returns** (`margins`) | `time_line` of the EBITDA margin, net margin, ROCE and ROE over 10 years, with the family's 5-year median band | Other income share of profit before tax as a thin line | Lenders: NII/assets, ROA, ROE. Insurers: combined ratio, ROE | 1 |
| 7 | **Profit into cash** (`cash`) | columns: CFO against net profit by year, with cumulative conversion over 5 and 10 years | Capex against depreciation; FCF; family median of conversion | Skipped for lenders and insurers | 1 |
| 8 | **Working capital** (`working_capital`) | lines: receivable, inventory and payable days and the CCC over 10 years, against the family median | Sales growth beside them | IT: receivable days only. Real estate: inventory and advances. Skipped for lenders | 1 |
| 9 | **Balance sheet quality** (`balance`) | stacked bars: funding (equity, borrowings, other liabilities) against assets (fixed, CWIP, investments, other) | Debt/EBITDA, interest cover, CWIP share of fixed assets by year | **Lenders:** pages `lenders_quality` (GNPA, NNPA, credit cost lines), `lenders_funding` (deposits, CASA), `lenders_capital` (CET1) replace pages 7–9. **Insurers:** solvency and persistency | 1 (lender pages 2) |
| 10 | **Quarterly trend** (`quarters`) | columns: 12 quarters of sales and profit with a YoY line | `seasonality` strip; latest quarter against the same quarter a year before; OPM by quarter | Lenders: NII, provisions | 1 |
| 11 | **Peers and valuation** (`peers`) | `scatter`: P/E against ROCE (lenders P/B against ROE; per lens `peer_scatter`), the company highlighted | Peer table (market value, growth, margin, return, multiple) with the medians, n and basis; "Part of: <theme> → <layer>" linked to the theme deck and guide | Peers from the theme layer when counted, else the industry | 1 (theme basis 2) |
| 12 | **Valuation over time** (`valuation`) | `time_line` of the P/E (or P/B) at each month end over 5–10 years, with its median and p10–p90 | Dividend yield and payout | Basis from the lens | 2 |
| 13 | **What the price assumes** (`assumes`) | table-graphic: the profit growth over 10 years the current price needs at stated discount rates (10/12/14%) and exit multiples (family median and the company's own 10-year median) | Beside it, what the company delivered over 3, 5 and 10 years and the family median. "Arithmetic on today's price, not a forecast." The web page later adds user sliders | Lenders: book-value growth at a stated cost of equity | 2 (exposure owner-gated, §9) |
| 14 | **Management: said and done** (`management`) | `kpi_tiles`: met, missed, pending, can't check (counts only, never a score) | Promise table (what, said on, quote, source, target, actual, result); management changes `event_line` (CFO, CS, MD/CEO, independent directors, auditor) with reasons quoted when filed | — | 2 |
| 15 | **Who owns it** (`ownership`) | `ownership_bars`: 12 quarters by category | Pledge % line (P3); shareholder count; named 1% holders with the change on the quarter | US: holders above 5% (13D/G) | 1 (named 2, pledge 3) |
| 16 | **Who's buying and selling** (`trades`) | `event_line` of promoter and insider trades, pledges, releases and invocations, SAST, bulk and block deals over 12–24 months | Net promoter and insider value by quarter; the largest deals with links | US: Form 4 | 2 |
| 17 | **What moves the stock** (`risks`) | `price_events`: price against its index over 1 and 5 years, with results days and rating actions marked | Results-day moves (12 results, dot strip against the index); risks the company names (quote-checked, dated); sensitivities only where the company states them | — | 2 |
| 18 | **Filings and events** (`events`) | `event_line` of the last 12 months' classified filings (results, ratings, fund raises, orders, acquisitions, management), next results date | — | — | 1 |
| 19 | **What most investors miss** (`flags`) | `flag_strip`: each check's company value against the family p10–p90 and median; those beyond p90 highlighted | The 3–5 that stand out against the industry, each with: the fact, its year, its filing (title, date, link, page), the industry median and n, the two plain readings, and the company's own explanation when filed. "N checks run; M stand out" | `flags_skip` and `flags_extra` per family | 3 (v2 rows 5) |
| 20 | **Overlooked positives** (`positives`) | `event_line`: capacity commissioned, approvals and licences, rating upgrades, debt repaid, promoter buying | Each with its filing | — | 3 |
| 21 | **What changed since the last deck** (`changes`, shown first when a previous version exists) | `kpi_tiles` of the deltas | New results against the last quarter and a year before; flags new or cleared; promises settled; holding and pledge changes; rating actions | — | 4 |
| 22 | **Method and sources** (`method`) | `nodes` diagram: sources → checks → this deck | Definitions, family and peer basis, flag thresholds, data gaps by section (not disclosed / not read yet / not filed in this market), AI-use statement, document list with dates and links, disclaimer | — | 1 |
| A | **Appendix** | — | 10-year statements (P&L, balance sheet, cash flow) with the basis; standalone vs consolidated by year; 12 quarters; the full peer table; every forensic check run (shown, within range, no comparison, history); known issues page when served with a P0 | — | 1 |

Today's "Not in this deck yet" page goes away (§6.3). The investor checklist is folded in: its rules become cover findings and flag rows, and the checklist's own page is dropped to avoid two verdict-like lists.

---

## 5. "What most investors miss": the checks

### 5.1 Rules (in `flags/rules.json`; each has a version, inputs, a threshold, a template and markets)

| id | Check (the fact stated) | Inputs | Industry comparison | Phase |
|---|---|---|---|---|
| `cfo_to_profit` | Cash from operations over net profit, cumulative over 5 and 10 years; years with negative CFO and positive profit | statements | Family median and p10 of 5-year conversion | 3 (v1) |
| `receivable_days_vs_sales` | Receivable days up X days over 3 years while sales growth slowed | Ratios table, sales | Family median of the 3-year change | 3 |
| `inventory_days_vs_sales` | The same for inventory days | Ratios table | yes | 3 |
| `rpt_growth` | Related-party transactions grew faster than sales over 3 half-years or more; RPT as a share of sales | RPT XBRL | Family median RPT/sales | 3 |
| `rpt_loans` | Loans, guarantees or investments to promoter-group entities, against net worth | RPT XBRL | yes | 3 |
| `pledge` | Promoter shares pledged (% of promoter holding) and the change over 4 quarters; invocations | Shareholding XBRL, PIT | Family median pledge | 3 |
| `promoter_selling` | Promoter-group open-market sales over 12 months (value, % of company); promoter stake change over 8 quarters | PIT, SAST, holdings | Family median stake change | 3 |
| `dilution` | Share count growth over 5 years; preferential issues, warrants, QIP and ESOP allotments with dates | equity capital / EPS shares, filings | Family median share growth | 3 |
| `cwip_stuck` | v1: CWIP above 25% of fixed assets for 3 or more years with little change. v2: the CWIP ageing schedule (over 3 years) | statements; AR note (v2) | Family median CWIP share | 3 / 5 |
| `capitalised_costs` | Borrowing costs capitalised against interest expensed | AR note | yes | **5 only** (no v1 proxy, to avoid false flags) |
| `other_income_share` | Other income above 30% of profit before tax in 3 of 5 years | statements | Family median | 3 |
| `exceptional_recurring` | Exceptional items in 3 or more of the last 8 quarters | results XBRL | Family median count | 3 |
| `standalone_vs_consolidated` | Consolidated profit below standalone in N of 5 years (losses in subsidiaries); the gap's trend | both bases | — (company's own) | 3 |
| `tax_rate` | Effective tax rate far from the statutory rate for 3 or more years with no reason filed | statements | Family median | 3 |
| `auditor_change` | Auditor resigned or changed before term end; modified opinion stated with results | filings, results filing | Family count | 3 |
| `auditor_remarks` | Emphasis of matter, key audit matters, CARO remarks (loans, statutory dues disputes, defaults) | AR auditor's report | Family count | 5 |
| `management_exits` | CFO, CS or independent director exits over 3 years, each with the reason filed | filings | Family median count | 3 |
| `rating_action` | Downgrades, negative outlook or watch, "issuer not cooperating", withdrawal | rating filings | — | 3 |
| `contingent_liabilities` | Contingent liabilities and guarantees against net worth; large tax or legal disputes | AR notes | Family median | 5 |
| `concentration` | Top customer, government or single-segment share where stated | document read; AR | — | 3 (stated only) / 5 |
| Positives | Capacity commissioned, approvals, rating upgrades, debt repaid, promoter buying | filings, reads | — | 3 |

### 5.2 Industry baselines (`model/baselines.py`)
- **What.** Family medians, p10 and p90 for every compared measure, from the stored page facts (and the long pieces where 10 years are needed) of every company assigned to the family.
- **Size and rules.** About 24 families × about 15 measures, a few KB in the shared store (kind `company:baselines`). n is printed, and n < 8 means "no industry comparison" (X4).
- **When.** Built weekly in the theme re-check job's idle turn (`theme_recheck.Job.tick`, as `kpi_collect.tick` does), leader only, one family per tick.
- **Theme engine.** Where a published theme model holds a layer median for the same measure and period, the theme's figure is preferred and named.

### 5.3 How a flag is made and held
1. `rules.py` evaluates each rule on the model, producing a measure (FigureValue), its period and the facts with sources.
2. It compares the measure with the baseline to get the standing. Only `beyond_p90` / `below_p10` (or an event rule firing: rating downgrade, pledge invoked, auditor resigned) is headlined. Everything else is listed in the appendix as "within range".
3. `wording.py` fills a template with slots only, adds the two plain readings and the company's explanation when filed.
4. Gate X runs per flag. A failing flag becomes `held` with why. Held flags never print, and Admin lists them.
5. `holds.py`: the owner can hold any flag, with a mandatory reason. The hold persists across versions until lifted.

### 5.4 Theme roll-up (phase 4)
- **In the theme deck and page.** "Which companies in this theme carry these": counts by check and layer, the companies named, each linked to its company deck. These are read from the stored company flag sets of the theme's counted members, so no theme build reads filings.
- **Theme-level trends.** Capacity coming on stream across the theme, margin pressure showing first in the smaller players, where working capital is stretching. These are computed from the members' models by `theme_engine/lens/insights.py`, as an additive input.

---

## 6. Serving, one click, and switch-over

### 6.1 Routes
- `GET /research/deep/{symbol}/deck?format=pdf|pptx` (unchanged URL, so the frontend changes little), served by `company_engine/serve.py` per mode:
  - **v1:** today's path, exactly as now.
  - **shadow:** today's file is served. An engine build is queued behind it (at most `COMPANY_SHADOW_PER_HOUR = 4`, in the memory guard's idle turn), graded, and the switch row is recorded.
  - **v2:** the best graded version.
- **While building:** `202 {"preparing": true, "retry_after": 10, "message": "Preparing <Company>'s deck: reading its filings."}`. `frontend/src/pages/DeepDive.tsx` polls, as the theme guide already does.
- **New entry points (P2):** a "Company deck" button on the public company page and the research company page, and links from each company row in the theme deck's appendix and on the theme page (`theme_engine/docs/sections/appendix.py`, an additive url cell).
- **Admin:**
  - `PUT /admin/company-engine/mode` {scope: company | all, mode, symbol?};
  - `GET /admin/company-engine/compare?symbol=` (v1 against v2 grades and the files);
  - `GET /admin/company-engine/known-issues`;
  - `GET /admin/company-engine/inputs/{region}/{symbol}` (read-only capture for the golden set);
  - `POST /admin/company-engine/flags/hold` {symbol, flag_id, reason};
  - Admin → Library gets a "Company decks" panel.

### 6.2 Best version and known issues (reused, `best.py` and `known_issues.py` with `subject="company"`)
- The candidates are the new build, the last good build (`store.good`) and v1's deck (graded by `company_engine/v1_grade.py`).
- Serve the one with no P0 and the highest score. On equal scores the newer wins; v1 wins only when strictly better.
- If every candidate has a P0, serve the one with the fewest P0, then the highest score, flag the company urgent and show the notice:
  - the cover says "Under review: N known issues, listed on the last page";
  - a "Known issues" last page lists them;
  - the web page (P4) shows the notice at its top.
- P1 never triggers the notice.

### 6.3 One click: missing reads
When the business read (`deepdive.read`), the report card or a `kpi_collect` read is missing or older than the latest results:
- **The click starts them in the background.** It runs on the existing pools, one company at a time, within a shared daily budget (`COMPANY_READS_PER_DAY`, default 60) that is per company, not per user. The reads are stored for everyone.
- **The request waits up to 8 s, then answers 202.** The build runs when the reads land, or after `READ_WAIT_MAX = 90 s` without them.
- **A deck built without them** drops the pages that need them and lists "not read yet" on the method page. The next click after they land gets the fuller deck (a new model key).
- **Plan counting.** These reads count as part of the deck (one `decks_per_month` mark per company per month), not as the user's `ai_reads_per_day`. This is an owner decision (§11).

### 6.4 Switch-over
- **Modes** are per company and global (`company_engine/switch.py`, stored, set from Admin). The environment default is `COMPANY_ENGINE=v1`.
- **Order:**
  1. **P1:** shadow for the 15 golden companies plus every company a person downloads.
  2. **P2:** a company switches to v2 automatically when it has 3 passing builds in a row, grade ≥ B and grade ≥ its v1 grade. Automatic switching starts only once all 15 golden companies pass.
  3. **P2 end:** the owner flips the global default to v2.
- **Rollback.** One click per company or globally (the mode flip). v1's deck path stays live for 14 days after the global default flips.
- **Removal (after 14 clean days).**
  - Delete `deck.plan`'s company parts and `company_deck.py`, and repoint `sample_deck.py` if it uses them.
  - Keep `deck.py`'s primitives that v1 theme decks still use until theme release 3 removes them.
  - Freeze, then delete, the v1 company-deck tests together with the code.

---

## 7. Gates (company)

Grade: score = 100 − 3×P1 − P2. A ≥ 95, B ≥ 85, C ≥ 70. Any P0 is an F, and the build is not published. These are internal quality grades of the document and are **never shown as a grade of the company**.

**K: the company model** (`gates/company.py`)
- **K1 (P0) statements reproduce.** Every printed year's sales, profit, net worth, borrowings and CFO equal the stored source value. Where results XBRL exists (P3), they must agree within 1%; otherwise P1 "sources disagree", with both shown.
- **K2 (P0) one basis per series.** Consolidated and standalone are never mixed in a chart or table; a basis switch is marked.
- **K3 (P0) period labels come from period ends.** A part year is "not comparable" and kept out of growth rates.
- **K4 (P0) every ratio and growth rate comes from `model/ratios.py`**, with tiny bases n.m.
- **K5 (P1) restated years are marked** with both values.
- **K6 (P0) peer set:** same family, 4 or more peers with figures, the company outside its own median, the basis named. Otherwise the peer page says "too few peers" and shows no median.
- **K7 (P0) family-only measures.** No EBITDA, CCC or debt/equity for lenders and insurers (`rows.NOT_FOR_LENDERS`). KPIs in family range (F7).
- **K8 (P1) holdings** add to 100 ± 0.5 each quarter.
- **K9 (P0) freshness.** Figures older than the latest results filing (`stock_pages.annual_behind`) wait for the new piece, or the cover says "figures before the <date> results".
- **K10 (P1) a demerger or merger year** breaks a series as not comparable (`demerger_on`).

**X: forensic flags** (`gates/flags.py`; per flag, a failure holds the flag; on the DocSpec, any printed failure is a P0)
- **X1 (P0) sourced.** Every fact has its document kind, title, filing date and URL (or the stored statement and year). v2 facts also need a page.
- **X2 (P0) reproduces.** The measure recomputes from the model under the rule's version.
- **X3 (P0) worded by template.** Slots only, no banned words (§9.2), no intent, no joining of flags into a story.
- **X4 (P0) fair comparison.** The industry comparison needs n ≥ 8 same-family companies on the same period basis; otherwise "no industry comparison".
- **X5 (P0) dated.** Each flag names its year or quarter. Flags whose latest fact is over 3 years old move to "history".
- **X6 (P1) the company's side.** The company's filed explanation is quoted where the filing carries one.
- **X7 (P1) balance.** The positives page is present when any positive fires. The headline says "N checks run, M stand out".
- **X8 (P0) no verdict.** No composite score, rank, letter or "red flag" label for a company.
- **X9 (P0) holds respected.** A held flag never prints.

**S: the advice line** (`gates/advice.py`)
- **S1 (P0)** No target price, rating or recommendation words (§9.2).
- **S2 (P0)** Valuation pages hold history and arithmetic over named inputs only: no "fair value", "upside", "cheap" or "undervalued", and no single base case.
- **S3 (P0)** The disclaimer and the AI-use line are on the cover and the method page.
- **S4 (P1)** Every price and multiple carries its date.

**Reused from the theme engine:**
- C1–C5, through `company_engine/docs/refs.py`.
- N1–N4 (no figures in AI text; current names; no placeholders or truncation; grammar).
- L1–L9.
- D1–D3, D5–D7, D10, D12, with D4's company range of 16–26 body pages.
- F1 (piece hash), F3, F4, F7, F8, F9.

---

## 8. Golden set (15 companies, `tests/golden_company/`)

| Company | Family | What it tests |
|---|---|---|
| HDFCBANK | banks | Lender pages, P/B basis, no EBITDA/CCC, sector_metrics KPIs |
| BAJFINANCE | nbfc | NBFC lens, AUM and asset quality, dilution (QIP and warrants history) |
| HDFCLIFE | insurance | Insurer pages, VNB/APE "not disclosed" handling, P/EV basis absent |
| APOLLOHOSP | hospitals | ARPOB, occupancy, beds; segments (pharmacy, healthcare); theme link to the hospital golden |
| ULTRACEMCO | cement | EBITDA a tonne matched period, capacity, CWIP |
| MARUTI | autos | Monthly units from business updates, seasonality |
| TCS | it_services | No inventory, receivable days, headcount and attrition from presentations |
| SUNPHARMA | pharma | US/India mix, R&D, approvals; consolidated vs standalone |
| HINDUNILVR | fmcg | Volume growth, ad spend, payable days |
| ITC | fmcg (diversified) | Conglomerate segments, family evidence, treemap |
| TATAPOWER | power | Subsidiaries (standalone vs consolidated gap), debt pages |
| BHARTIARTL | telecom | ARPU and subscribers, leverage |
| VOLTAS | durables | Links to the Air conditioners golden theme, seasonality, working capital |
| GENSOLENG (frozen history) | power / EPC | **Recall test:** pledge, rating downgrades, default and management-exit flags must fire from frozen filed inputs, each sourced. Worded by template only |
| MSFT | software (US) | US path: SEC facts, 8-K items, Form 4, India-only checks said "not filed in this market" |

Each company's folder holds:
- `inputs.json.gz`: frozen inputs, at most 1.5 MB, captured by `tools/company_capture.py` through the admin read-only route;
- `truth.yaml`: hand-checked facts:
  - family and basis;
  - theme links;
  - 15–20 figures checked against the annual report or results filing, each with its page;
  - flags that **must fire**, each with its filing, year and page;
  - flags that **must not fire** (false-flag guards: a normal seasonal working-capital swing, a one-off exceptional item, a demerger year);
- `approved.json`: the snapshot.

Commands: `make golden-diff KIND=company`, `make golden-approve KIND=company`. Tests compare against the snapshots and never hand-edit string asserts. **A test is never weakened.** An expectation change needs the owner's explicit OK.

---

## 9. Risks and rules

### 9.1 SEBI research-analyst rules
- **Scope.** The Dec 2024 amendment and the 2025 FAQs widen the RA definition to technology platforms using algorithmic or AI tools. A further amendment took effect 9 Nov 2026 and is **unread**: read it before phase 3 ships to paying users.
- **The line held in code (S1–S4).** Facts with sources, not opinions on a security:
  - no target price, rating, buy/sell/hold/accumulate, "undervalued" or "fair value";
  - no composite score or rank of a company (the report card's `score` is never printed; the checklist's pass/watch/fail words stay hidden, as today);
  - scenarios only as the user's inputs;
  - the static deck shows a grid over named inputs, not a base case.
- **AI-use disclosure** goes on the method page: what AI read, what it wrote, and that every figure is quote- or source-checked.
- **Release gating.** Phases 3 (forensic) and 2's "What the price assumes" ship first as admin-only, then to the owner, then Pro, then Basic. They go to paying users only after a lawyer's read (research-picks §5). Feature flags: `COMPANY_FLAGS_AUDIENCE` and `COMPANY_ASSUMES_AUDIENCE` (admin | owner | pro | basic).
- **Broker tie-ups** (the Jan 2025 rules on regulated entities and unregistered persons) are not in scope. Note it if a broker partnership comes up.

### 9.2 Wording rules for named companies (false-flag risk)
- **Templates only, with slots** (`flags/wording.py`). A template states the fact, the period, the source and the industry figure, then two plain readings. For example:
  - Fact: "Receivable days rose from 62 to 98 between FY23 and FY26 while sales growth slowed from 18% to 6%."
  - Readings: "This can mean customers were given longer to pay. It can also mean sales were booked before cash came in. The FY26 annual report, page 214, gives the ageing of receivables."
- **Banned words** in any printed text (X3, S1): fraud, fraudulent, manipulation, siphon, diversion, scam, shady, suspicious, cooked, window dressing, red flag, governance failure, risky management, avoid, sell, buy, target, undervalued, overvalued, cheap, expensive, fair value, upside, downside target.
- **No intent and no joining.** Never say why something happened unless the company filed it. Never join flags into a story ("together these suggest").
- **The company's own explanation** is quoted when filed: rating rationale, resignation reason, auditor's EoM text, management's response in the annual report.
- **Only stand-outs are headlined.** Things beyond the family's p90 (or a filed event) are headlined; everything else is "within range" in the appendix. This avoids noise and over-claiming.
- **A correction path.** "Report a fact" on the page. The owner holds a flag within 24 hours (holds.py, reason required). Holds and corrections are logged.
- **History.** A flag whose facts are over 3 years old is "history", dated, and never headlined.

### 9.3 Data gaps and quality
- **Screener is the single source of the 10-year tables and is fragile.**
  - The long piece keeps decks working through a block.
  - Results XBRL (P3) becomes a second source for the latest 8 quarters and 2 years (K1).
  - A company with no long piece builds from the 5-year page facts, and the deck says "5 years stored" (DataGap).
- **The exchanges throttle and block.** Reuse the existing rate limits, circuits and QUIET hours. The rating, RPT and shareholding XBRL readers work as market-wide daily lists, with per-company XBRL read in idle batches (shareholders.py's BATCH and PAUSE pattern).
- **Annual reports** are large, sometimes scanned, and filed once a year (Jul–Sep): P5 reads targeted sections only, in a yearly batch (§10).
- **Format changes in XBRL taxonomies.** Each reader has a version, fixture files and a "not read" state, never a guess.
- **Restatements, mergers and demergers** are handled by K5 and K10.
- **New listings** with under 3 years of data drop the 10-year pages and say so.
- **US** gets fewer checks: what is filed, and "not filed in this market" for the rest.

### 9.4 Product and engineering risks
- **Theme-engine regressions** from the additive hooks: the phase 0 test is that theme golden diffs are zero.
- **Slow first build on a click:** 202 polling. Target: build ≤ 20 s, file ≤ 8 s.
- **Truth labelling takes time:** limit it to 15–20 figures and the flag lists per company.
- **Too many flags read as an accusation list:** headline 3–5 stand-outs, show positives, and keep the rest in the appendix.

---

## 10. Memory and cost (Railway $20 a month; the server at about 1.8 of 2 GB)

- **Nothing always-on.** Builds happen on a click (or the shadow queue, at most 4 an hour). Batches run in the existing idle turns: `theme_recheck.Job.tick` (leader only, `memguard.heavy_idle`), like `kpi_collect`.
- **One build at a time per process.** A semaphore, inside the memory guard's heavy turn. Others get 202.
- **Bounded caches.**
  - Models are kept compressed in the shared store (kind `engine:company:model`, at most 1 MB; `computed.KIND_MAX` entry added).
  - Files are kept in memory only: a TTLCache of 6 files and 24 MB, 6 hours. A restart re-renders from the stored model and DocSpec.
  - No module-level caches of company data. The leak test builds A, then B, then A, and A must be byte-identical.
  - **No files in the container's /tmp.** Render to BytesIO. The RESUME memory note finds about 380 MB growing outside the process.
- **Weekly sweeps** drop long pieces of companies not opened in 180 days (outside the NIFTY 500) and flag sets older than two versions.
- **Measured budgets (tested in CI on the golden set with tracemalloc):** a build's peak added memory is under 120 MB; a PDF render's is under 80 MB.
- **AI calls:**
  - a deck build makes 0–2 calls (a figure-free blurb when no stored words exist; a segment-name mapping when unknown, kept in the store);
  - document and report-card reads are shared per company, under `COMPANY_READS_PER_DAY`;
  - rating filings: one cheap read per new filing, quote-checked;
  - **P5 annual reports:** about 3–6 calls per company per year on targeted sections, NIFTY 500 first (about 2,500 calls a year, about 25 a day across Jul–Oct). One document's text at a time, under the existing pdf child process (`pdf_proc`).
- **Network:** Screener at 20 a minute shared (no new reads; the long piece rides existing reads). Exchange hosts at the existing gaps. Market-wide XBRL lists are read once a day.

---

## 11. Phases (releases)

Each phase is shippable on its own, staffed for one or two builders with no shared files, and ends with a definition of done, tests and a golden diff. "Days" are agent-days.

### Phase 0: hooks and harness (2–3 days, 1 builder)
**Prerequisites:** polish171 live (the engine renderers for downloads); hospital and private-bank switched to v2.

**Work:**
- the theme_engine additive hooks (§3.2);
- `tools/golden.py --kind company`;
- the admin read-only inputs route;
- `tools/company_capture.py`;
- `company_engine/versions.py`, CHANGELOG and contracts skeleton.

**Done when:**
- theme golden diffs are zero;
- the contracts schema test passes;
- 15 golden companies are captured.

### Phase 1: one true company model, today's pages rebuilt and gated, shadow (12–15 days)

**Builder A** owns `contracts.py`, `identity.py`, `family.py`, `industries.json`, `figures/{long,keep,quarters,ownership,events,price,business}.py`, `model/{build,ratios,peers}.py`, `gates/company.py` and the `main.deep_base` keep hook:
- days 1–2: contracts frozen;
- the long piece;
- 10-year statements with both bases;
- ratios computed once;
- the family picker with evidence;
- an industry peer set;
- K1–K10.

**Builder B** owns `docs/`, `narrative/`, `gates/advice.py`, `gates/run.py`, `serve.py`, `switch.py`, `v1_grade.py`, the Admin panel and `DeepDive.tsx`'s 202 handling:
- sections 0, 1, 2 (waterfall), 5–11, 15 (categories), 18, 22 and the appendix, picture-first;
- lender variants of 7–9 deferred;
- refs and C1 through the reused gates;
- S1–S4;
- shadow serving;
- v1 grading;
- best version;
- known issues.

**Done when:**
- all 15 golden companies have zero P0, grade ≥ B and ≥ their v1 grade;
- C1 holds for every printed number;
- the leak and memory tests pass;
- shadow is running on live downloads;
- rollback is proved by a test that flips the mode.

**Ships:** shadow only. Nothing user-visible changes.

### Phase 2: full depth and one click (13–16 days)

**Builder A** owns `figures/{sector,segments,trades}.py`, `model/valuation.py`, the lens `"company"` blocks for 24 families and the `kpi_collect` widening:
- sector lens with history;
- segments by period;
- 24 months of trades;
- a 3-year filings look-back;
- the multiple-history band;
- the reverse-valuation grid;
- lender and insurer page variants.

**Builder B** owns `docs/sections/{segments,lens,valuation,assumes,management,trades,risks}.py`, one-click reads (§6.3), theme links on the peers page, the "Company deck" buttons (`frontend/`) and the theme appendix links:
- pages 3, 4, 12, 13, 14, 16, 17;
- the auto-switch rule.

**Done when:**
- every golden company shows its lens with 3 or more KPIs populated or "not disclosed";
- the body is 16–26 pages with no D-findings at P1 beyond grade A;
- one click produces a deck with no "press a button" page;
- 13 ("What the price assumes") is behind `COMPANY_ASSUMES_AUDIENCE`.

**Ships:** v2 for companies passing the auto rule; then the owner flips the global default.

### Phase 3: "What most investors miss" v1, structured filings (14–18 days)

**Builder A** owns the new readers:
- `figures/rpt.py` (Reg 23(9) XBRL);
- `figures/ratings.py` (rating filings);
- `figures/results_xbrl.py` (general results format: exceptional items, other income, segments);
- the pledge % parser bump in `shareholders.py` (`PARSER` 4, 8 quarters kept for opened companies);
- resignation reasons;
- the standalone summary in the long piece.

Each reader has fixture files (`tests/fake_*`), a version, and states (`ok`, `not_read`, `not_filed`).

**Builder B** owns `flags/{rules.json,rules.py,wording.py,holds.py}`, `model/baselines.py` (weekly idle job), `gates/flags.py` (X1–X9) and `docs/sections/{flags,positives}.py`, plus `viz` `flag_strip`.

**Done when:**
- every "must fire" golden flag fires with its source;
- no "must not fire" fires;
- the Gensol recall test passes;
- the wording test runs every template against the banned-word list;
- the owner reads 5 real decks' flag pages.

**Ships:** admin-only, then owner, then Pro, then Basic, by `COMPANY_FLAGS_AUDIENCE` after the lawyer's read.

### Phase 4: theme roll-up, "what changed", company web page (6–8 days, 1–2 builders)

**Work:**
- the theme deck and page section "which companies in this theme carry these", an additive section in `theme_engine/docs/sections/`;
- theme-level hidden trends;
- the company "what changed since the last deck" page, a diff of the two latest published models (this also feeds research-picks #2's results-day note later);
- `docs/web.py` plus DocSpecView rendering of the company page, with sliders for "What the price assumes".

**Done when:**
- theme golden diffs change only by the new section, reviewed and approved;
- parity P1 holds between the company deck and the company web page.

### Phase 5: "What most investors miss" v2, annual reports (16–20 days)

**Work:**
- `doc_index.py` gains the India `annual_report` kind for NIFTY 500 plus any company whose deck was opened, read once a year, newest first;
- `flags/annual/finder.py` locates the auditor's report, KAM and EoM, the CARO annexure, and the notes on contingent liabilities, related parties, exceptional items, CWIP ageing and borrowing costs capitalised;
- `extract.py` makes a quote-checked AI extraction (the `kpi_collect.check_figure` rules) with page numbers from `doc_chunks.page`;
- `batch.py` runs in the idle turn with per-day caps.

**New checks:** `auditor_remarks`, `contingent_liabilities`, `capitalised_costs`, exact `cwip_stuck`, `concentration` from the AR.

**Done when:**
- for 10 golden companies, every v2 flag cites its page, and the owner spot-checks 20 pages;
- memory and cost are within §10.

**Timing:** FY26 reports are already filed, so start the backfill slowly. Be ready before the Jul–Sep 2027 season.

### Removal (2 days, after 14 days of v2 as the global default)
See §6.4.

### Who owns which files (no two builders edit the same file)

| Phase | Builder A | Builder B |
|---|---|---|
| 0 | all (one builder) | — |
| 1 | contracts, identity, family, figures/*, model/*, gates/company, deep_base hook | docs/*, narrative/*, gates/advice, gates/run, serve, switch, v1_grade, Admin, DeepDive.tsx |
| 2 | figures/{sector,segments,trades}, model/valuation, lens "company" blocks, kpi_collect widening | docs/sections (new pages), one-click reads, buttons and links (frontend), theme appendix links |
| 3 | figures/{rpt,ratings,results_xbrl}, shareholders.py parser, long-piece standalone | flags/*, model/baselines, gates/flags, docs/sections/{flags,positives}, viz flag_strip |
| 4 | theme roll-up section and insights | changes page, docs/web.py, frontend company DocSpecView |
| 5 | doc_index annual_report kind, flags/annual/finder and batch | flags/annual/extract, v2 rules, method page updates |

`company_engine/contracts.py` is frozen after phase 1 day 2; later changes are additive only.

---

## 12. Tests (never weakened)

- **Unit:**
  - each reader on fixture files (`tests/fake_rpt.py`, `fake_ratings.py`, `fake_results_xbrl.py`, extending `fake_shp.py`);
  - `model/ratios.py` with hand-worked numbers;
  - each rule in `rules.json` on synthetic positive and negative cases.
- **Gates:** each K, X and S code has a failing and a passing fixture. The reused C, L and D checks run on company specs.
- **Golden:** `tests/company_engine/test_golden_company.py` builds all 15 from frozen inputs, with zero P0, grade ≥ B, and the snapshot equal to `approved.json` (or a reviewed `golden-approve`).
- **Wording:** every template against the banned-word list; every printed string of the golden decks against S1 and X3.
- **Leak:** build A, then B, then A, and require A byte-identical. **Memory:** the peak-added budget on the golden set.
- **Theme safety:** theme golden diffs are zero after phases 0–3. Phase 4's only change is the reviewed new section.
- **v1:** today's company-deck tests stay as they are until the removal step deletes them with the code.

---

## 13. Owner decisions (defaults the build goes ahead on)

1. **Family source:** theme layer, then industry map, then own words.
2. **Peer basis:** the theme layer when the company is counted there; otherwise the same family and industry; at least 4 peers.
3. **One click** triggers the shared document and report-card reads. They count as the deck, not as the user's AI reads.
4. **Plan limits unchanged:** company decks on Basic (5 a month) and Pro (unlimited). Free gets a sample company deck on the Plans page.
5. **Forensic flags and "What the price assumes"** go admin, then owner, then Pro, then Basic, only after a lawyer's read and the 9 Nov 2026 amendment is read.
6. **Headline only stand-outs** (beyond the family p90, or a filed event). Everything else goes in the appendix.
7. **Company deck body length:** 16–26 pages, plus an appendix with every statement and check.
8. **Golden set:** the 15 companies above. GENSOLENG is a frozen-history recall test, worded by templates only.
9. **Rollback:** one click per company and globally. v1 is kept for 14 days after the global switch.
10. **Builders:** one or two at a time (RESUME 16 Dec: "a few at once is fine; watch the usage limits").

---

### Critical files for implementation
- /home/user/stratlab/stratlab/backend/app/deck.py: today's company deck (`plan` lines 502–723, `build`/`build_pdf` lines 3171–3183), replaced by the engine path and later removed.
- /home/user/stratlab/stratlab/backend/app/company_deck.py: today's woven pages and `gather`, a source map for the readers.
- /home/user/stratlab/stratlab/backend/app/main.py: `deep_dive_deck` (about line 5030), `deep_base`/`deep_view` (lines 3413 and 3603), `check_deep`. This holds the serve hook and the long-piece keep hook.
- /home/user/stratlab/stratlab/backend/app/theme_engine/contracts.py, docs/spec.py, docs/refs.py, gates/consistency.py, gates/run.py, best.py, known_issues.py, switch.py: the parts reused through additive hooks.
- /home/user/stratlab/stratlab/backend/app/intel/screener.py (`parse`, `_pick`, `_both`), /home/user/stratlab/stratlab/backend/app/stock_pages.py (`facts`, `kept_ratios`), /home/user/stratlab/stratlab/backend/app/deepdive.py (`numbers`): the 10-year data and the standalone pages.
- /home/user/stratlab/stratlab/backend/app/intel/filings.py (`RULES`, `NSEFilings`), /home/user/stratlab/stratlab/backend/app/shareholders.py, /home/user/stratlab/stratlab/backend/app/deals.py, /home/user/stratlab/stratlab/backend/app/report_card.py, /home/user/stratlab/stratlab/backend/app/intel/kpi_collect.py, /home/user/stratlab/stratlab/backend/app/intel/sector_metrics.py, /home/user/stratlab/stratlab/backend/app/doc_index.py: the stored sources and where the new readers attach.
- /home/user/stratlab/stratlab/backend/app/theme_engine/lens/lenses/*.json and lens/library.py: the families and KPIs, plus the additive `"company"` block.
