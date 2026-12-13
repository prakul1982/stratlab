# StratLab theme engine rebuild: plan, revision 2

This revision folds in the two new inputs:
- the lens185 data inventory (`/tmp/claude-0/-home-user-stratlab/336f6e68-98b8-5cb9-ae6f-089a8eabd8fc/scratchpad/lanes20/lens185-report.md`);
- the lane-depth184 WIP commit `4d2c3cae`, which sits on lane-rel158 (`c8c9c4d5`).

Release 1 is now sized for **2–3 builders**. Everything else from revision 1 still applies. Paths are relative to `stratlab/backend/` unless they start with `frontend/`. I only read code; nothing was changed.

---

## 0. Summary

The decks keep coming out wrong for structural reasons, not for want of rules:

- **Membership.** The AI map is trusted, then about 30 corrective passes run, one per past complaint. Four "keep what was published" stabilisers then hold wrong placements in place.
- **Figures.** They are cached forever, and five special cases decide when they are read again.
- **Counts and medians.** At least six surfaces compute them separately: dive, deck, guide, public page, React page and tally.
- **The gate.** It regex-scans the printed text, drops sentences, logs the result and serves the deck anyway.
- **Layout.** A single 1,231-line function lays out the deck, then a refit pass repairs it.
- **Tests.** They pin exact strings on synthetic fixtures; there are 986 "changed on purpose" edits.

The sprawl is still growing. rel158 has just taken RULES to 85, PLACE_CARRY to 85:84, EARLIER_MAX to 40, DIVE_TEXT to 67, the deck version to 113, the guide to 8 and the primer to 3.

The fix has three parts:
1. One validated theme model: every member has evidence and a role, and every number is computed once with its provenance.
2. One design system and one infographic library, feeding three renderers (web page, analysis deck, guide).
3. Gates that block serving, proven on a golden set of real themes.

There are three releases. Honest effort is about **95–110 agent-days**. Release 1 is about 33–37 agent-days, about 2.5–3 weeks with 3 builders. Release 1 already fixes most data defects on today's renderers.

---

## 1. Diagnosis

**D1. No single source of truth (RC5, RC4, claim counts).** The same counts and figures are computed in at least six places:
- `theme_data.checked_tally` (theme_data.py:4243) and `layer_block` (:1865).
- `deck.coverage` (deck.py:3503), `reconciled_counts` (:3598), `member_total`, `population` (:4549) and `value_share` (:3549).
- `public_themes.counts`.
- `guide_deck.kind_of`, `ratio_value` and `largest` (guide_deck.py:312, 370, 1351).
- `frontend/src/components/ThemeDive.tsx`, which keeps its own grouping (:103) and its own `MIN_BASE` (`frontend/src/lib/themeFormat.ts:24`), and formats with its own `pc`/`pcw`.

`dive_of` also patches layer counts after the build. That is how the deck ends up with 52 vs 50 core members, 9 vs 8 parts, claim counts that differ between deck and guide, and a 38.2x headline next to a 37.6x chart.

**D2. Membership is an AI guess plus patches.** `theme_base.place_rest` (theme_base.py:799–1271) chains about 30 passes. Among them: `definition_fit`, `by_model` (about 850 lines, :2124–2978), `stage_moves`, `without_off_industry`, `fallback_layer`, `restore_vanished`, `share_guard`, `truthful_layers`, `whole_company_out`, `misfit_moves`, `audit_moves`, `scale_moves`, `hold_published`, `compute_fit`, `property_moves`, `business_moves`, `off_theme_compute`, `unsaid_moves`, `words_from_other`, `by_how_back`, `format_moves`, `kind_apart`, `single_layers`, `printed_names`, `domicile_moves`, `listed_out`, `kind_bars`, `hold_reversals`, `lend_kind_moves`, `fold_scope_layers`, `layer_answer_removals` and `outsiders_of_other`.

- Four of these are stabilisers that keep a wrong answer once it has been published: `hold_published`, `hold_reversals`, `share_guard` and `restore_vanished`.
- Membership logic is also split across `theme_data` (`membership`, `supplier_of`, `adjacent_of`, `scope_adjacent`, `not_of_kind`, `product_gate`; :3668–4724) and `theme_check` (`model_supported`, `MODELS`/`FAMILIES`).
- Recall is thin: `must_consider.json` is 1.2 KB with 2 lists.
- There is no layer contract, no minimum layer size and no cap on "Other".

The depth184 WIP shows the pattern again. To fix Hindalco it adds another heuristic (`industry_far`, `_INDUSTRY_PLAIN`) inside `theme_data.build`. To fix "AC" it adds an acronym rule to `truthful_layers` (`name_acronyms`, `acronym_said`, `theme_phrase`). Each is right for the case in front of it, but each is one more layer of patches.

**D3. Figure validation is scattered and aggregates leak.**
- `layer_block` leaves whole-company rows out of the medians but adds them into `"revenue"`, which sums `sure`. That is RC2 (Grasim, ITC, M&M).
- A missing market value prints "–", but the totals still claim to be complete (RC3).
- There are no family bounds on figures (RC12).
- Quarters are labelled by filing date (RC7).
- `sector_ops.profile_of` picks the wrong operating profile: chemicals, pharma and textiles get the cement, realty or EPC profile (lens185). That is where implausible operating figures such as the 29,000 ARPOB come in.

**D4. The data the decks could use is not reaching the dive (lens185).**
- Kept page facts hold 8 quarters plus yearly debt, CFO and capex share, but these are never passed into the dive. That is why seasonality and quarterly series are missing.
- Working-capital days (inventory, receivable, payable, cash conversion cycle), fixed assets, segment revenue splits and the shareholding table are not stored at all.
- Screener's Ratios table is parsed for exports and then thrown away.
- No KPI source exists for autos (monthly unit-sales filings), telecom (ARPU, subscribers), FMCG (volume growth, ad spend) or durables (volumes, import content). Banks rarely have CASA or NIM; insurers rarely have VNB or APE.

**D5. The gate never blocks.**
- `publication_gate` (deck.py:8333) sweeps the printed text with `reconcile_flag`, `share_flag`, `headline_flag` and `family_sweep`.
- `layout_gate` (:8293) re-fits pages afterwards.
- `theme_routes.deck_file` stores the gate result in `meta` and serves the body anyway.
- `guide_gate` (guide_deck.py:1489) is separate.

**D6. Layout is procedural.**
- `theme_plan` is one function of lines 9151–10382 in deck.py; `guide_plan` is about 640 lines.
- About 50 tuning constants are each tagged with a release (`SPLIT_ROOM` r58, `FLOW_FILL` r68e, `COL_PLOT_MIN` deck171…).
- There is no grid, type scale or template.
- Worth keeping: real-font measurement (deck.py:58–160) and the `Canvas`, `PptxRenderer` and `PdfRenderer` primitives (deck.py:1723, 2456, 2747).

**D7. Caches never expire and versions are bumped by hand.**
- `computed.py` says it plainly: "Nothing expires on its own".
- Version comments run on single lines of 13–28k characters (theme_base.py:25, theme_data.py:40, deck.py:6542).
- `PLACE_CARRY` and `EARLIER_MAX` (theme_routes.py:706–709) carry old placements across rules bumps.
- `dive_key` (theme_routes.py:1920) mixes counts and versions.
- `facts_piece` (theme_routes.py:1544–1610) has five special-case re-reads. Stale figures leak through here; this is how bank P/Es went missing.

**D8. Tests and process.**
- 49 deck, theme and guide test files, about 9k lines, all on synthetic fixtures (`tests/fake_theme.py`, `tests/synthetic_themes_r27.py`).
- 986 "changed on purpose" markers.
- 166 commits to deck.py since 1 Nov.

**D9. The three outputs read three shapes.**
- The page reads `/theme-dive` plus the map and 4 side endpoints, then derives in TypeScript.
- The deck reads `deck_view` (theme_routes.py:2608) and derives again in `theme_plan`.
- The guide reads the same view plus the primer, and picks the "main kind" by company count (guide_deck.py:312). That is how the power and telecom guides came to use manufacturers' ratios.

**D10. Text is unconstrained.**
- Descriptions come from heuristic sentence pickers (`one_line`, `own_line`, `names_other`, `earlier_name`; theme_base.py:6853–7232). Result: old names, placeholders and truncated text (RC6).
- Tailwinds and risks are selected differently by deck and guide, with no balance rule and no source filter (RC13).
- Money flows in the guide only go to and from the hub (RC14).

---

## 2. Core principles (all three outputs)

1. **One model, three renderers.** Page, analysis deck and guide render from one `ThemeModel` through the same section builders, formatter and visual library. No renderer computes a count, median, share or selection of its own.
2. **Check everything, no leak.**
   - Every number carries its provenance: source, period, as-of date and content hash.
   - Every member has a role and evidence, and only `core` members enter totals.
   - Caches are keyed by content hash.
   - Builds are pure, so nothing is shared between themes.
3. **Precision over recall in totals.** A doubtful member is listed with its reason and never counted. Recall is still measured.
4. **Gates block.** A P0 means the result is not published. The service falls back to the last-known-good version, then to a section-reduced document, then to HTTP 202 "being rebuilt".
5. **Picture-first.** Every section leads with a chart, diagram or infographic. Text is short labels plus a one-line "how to read".
6. **Sector depth everywhere.** The lens covers family KPIs, segment mix, seasonality, working capital and listed-peer shares, on the page and in the analysis deck as well as in the guide.
7. **Rules are data.** Layer contracts, lenses, bounds and overrides live in data files. Changelogs live in `CHANGELOG.md`, not in comments.
8. **Tests are invariants on real themes.** Changes are approved through a golden diff report, never by hand-edited asserts.

---

## 3. Target architecture

### 3.1 Stages

```
stored inputs ─► A Universe & membership ─► Membership
              ─► B Figures ─► CompanyFigures[]
                 C Theme model (all aggregates once) ─► ThemeModel
                 D Lens & insights ─► Insights
                 E Narrative (figure-free, {agg:id} slots) ─► Narrative
                 F DocSpecs {web, analysis, guide}
                 G Layout → Scene → PDF / PPTX / SVG(web) + LayoutReport
                 H Gates after A, B, C, E, G → GateReport; the publish pointer moves only on pass
```

Every artifact is stored under `sha256(stage, STAGE_VERSION[stage], sorted input hashes)`.

### 3.2 Package (new code; v1 untouched until release 3)

```
app/theme_engine/
  contracts.py  hashing.py  store.py  versions.py  overrides.py  serve.py  compat.py  CHANGELOG.md
  universe/   candidates.py recall.py layers.py classify.py verify.py roles.py revalidate.py
  figures/    facts.py rows.py bounds.py market_value.py consolidation.py segments.py quarters.py
              working_capital.py sector_kpis.py events.py
  model/      build.py aggregates.py
  lens/       families.py lenses/*.yaml superseded.yaml insights.py claims.py
  narrative/  text.py blurbs.py layer_text.py headlines.py primer.py
  docs/       fmt.py spec.py sections/*.py analysis.py guide.py web.py
  viz/        (infographic library → scenes)
  layout/     tokens.json tokens.py measure.py grid.py templates.py paginate.py scene.py
  render/     canvas.py pdf.py pptx.py svg.py
  gates/      membership.py figures.py consistency.py narrative.py layout.py parity.py run.py
tools/        golden_capture.py review_deck.py compare_engines.py trace.py
tests/golden/<slug>/{inputs.json.gz, truth.yaml, answers.json.gz}   tests/theme_engine/
frontend/src/components/theme/DocSpecView.tsx (+ blocks/*), frontend/src/lib/designTokens.json (generated)
```

### 3.3 What moves where

| From | To |
|---|---|
| theme_base `industries_for`, `curated`, `ai_pick`, `words_pick`, `subset_pick`, `size_band`, `in_band`, `with_base` | `universe/candidates.py` |
| must_consider `must_for`, `with_must`, `missing_report`, plus depth184 `product_phrases`, `names_product`, `described_recall`, `described_pool` | `universe/recall.py` (one recall source among several) |
| theme_base move passes and `place_rest` | **not ported.** Replaced by `layers.py`, `classify.py` and `verify.py`. Their useful predicates become lens-file vetoes and features: `kind_bar`, `lend_kind_bar`, `layer_lend_kinds`, `company_property_types`, plus depth184 `industry_far` as one verify feature |
| theme_base `one_line`, `own_line`, `own_words`, `names_other`, `earlier_name`, `quotable`, `encyclopedia_*`, plus depth184 `name_acronyms`, `theme_phrase` | `narrative/blurbs.py` and `universe/layers.py` (name validation) |
| theme_data `company_row`, `validate_row`, `verify_net`, `verify_ebitda`, `one_off`, `distress_of`, `capital_*`, `at_close`, `page_shares` | `figures/rows.py` |
| theme_data `same_company`, `consolidated_in`, `holding_across`, `parents_of` | `figures/consolidation.py` |
| theme_data `is_diversified`, `business_shares`, `theme_segment` | `figures/segments.py` |
| theme_data `stat`, `stat_mid`, `together`, `size_section`, `valuation_section`, `peers_section`, `quarter_section`, `balance_section`, `aggregate_growth`, `margin_history`, `margin_drivers`, `round_to_sum`, `comparison_basis`, `rank_pair` | `model/aggregates.py` and `lens/insights.py` |
| theme_data `supplier_of`, `adjacent_of`, `scope_adjacent`, `not_of_kind`, `membership` | `universe/roles.py` (as features) |
| theme_check `MODELS`, `FAMILIES`; metric_registry groups | `lens/families.py` |
| sector_metrics and sector_ops readers (kept as readers) | wrapped by `figures/sector_kpis.py`. The profile is chosen from the model's lens family, **not** `sector_ops.profile_of` (which misfires) |
| theme_routes `facts_piece` special cases, `dive_key`, `deck_key`, `PLACE_CARRY`, `EARLIER_MAX`, `kept_placement` | `figures/facts.py`, `store.py` and the decision cache |
| deck `_fonts`, `_face`, `_measure`, `_width`, `wrap`, `_lh`, `fit`, `fit_paras` | `layout/measure.py` |
| deck `Canvas`, `PdfRenderer`, `PptxRenderer` | `render/` |
| deck `_b_moneymap`/`moneymap_layout`, `icons_layout`, `lanes_layout`, `nice_ticks`, `column_plot`, `axis_labels`; guide `_b_nodes`, `_b_dots` | `viz/` |
| deck `_cr`, `cap_inr`, `_pc`, `_pcw`, `_chg`, `_times`, `_pts`, `_day`, `_month`, `money`; frontend `themeFormat.ts` (for v2) | `docs/fmt.py` |
| deck `sentences`, `whole_clause`, `clip`, `short_label`, `label_forms` | `narrative/text.py` |
| deck `prose_flag`, `text_flags`, `token_flags`, `untwin`; `precision_problems` | `gates/narrative.py` and `gates/layout.py` |
| guide_primer | `narrative/primer.py`, with any-to-any flows and dated rules |
| guide `kind_of` | replaced by the lens's dominant family **by revenue** |

### 3.4 Contracts (`contracts.py`; exported as JSON Schema with generated TS types)

**Company**
- symbol, region, name, former_names[]
- listing{exchange, listed_on, status, page_status (ok | 404 | missing)}
- industry_path[]
- description_ref{source, as_of, hash}
- segments[{name, share_pct, revenue, period_end, source_ref}]
- parent{symbol, pct}

**Evidence**
- kind (description_quote | segment | industry_code | index_list | filing | owner), text, source_ref, hash.

**LayerDef**
- id, name (6 words or fewer, a single business, theme acronyms kept), role (core | adjacent), family, definition, includes[], excludes[], order, min_members = 3.

**MembershipDecision**
- symbol, role (core | adjacent | supplier | customer | conglomerate_segment | excluded | unconfirmed), layer_id, confidence (high | medium | low)
- evidence[], reasons[], vetoes[], decided_by (rule | ai:<model> | owner), input_hash, stage_version

**Membership**
- theme_id, region, name, concept_terms[], layers[], decisions[]
- candidates{total, by_source{industry, description_recall, segment_recall, must_list, map}}
- recall_report[{symbol, source, outcome, why}], data_gaps[{symbol, gap (no_description | page_404 | no_segments)}], hash

**FigureValue**
- key (metric_registry id), value, unit, currency, period{label, end, months}
- state (ok | n.a. | unavailable | not_comparable | not_meaningful | one_off | check), flags[]
- basis (consolidated | standalone | segment), source{kind, ref, hash, as_of}

**CompanyFigures** (data-model fields follow lens185)
- symbol, piece_hash, fx
- figures{revenue, ebitda_margin, net_margin, roe, roce, de, debt_ebitda, cfo_to_profit, interest_cover, pe, pb, market_value, …}
- history{key: FigureValue[] by year, 5 years: sales, profit, opm, debt, cfo, capex_pct_sales}
- **quarters**[8 × {period_end, sales, profit, sales_yoy}], taken from the kept page facts (stored today, not passed through today)
- **working_capital**{inventory_days, receivable_days, payable_days, ccc, fixed_assets}. Each value has its state; they are `unavailable` until the Ratios table is kept (release 3).
- lender{gnpa, nnpa, nii_assets, roa, nii_growth, deposit_growth, cet1, credit_cost, nim?, casa?}
- insurer{solvency, claims, combined, persistency, premium_growth, vnb?, ape?}
- us{sbc_share, capex_share, inventory_days, rd_share, rpo_cover, deferred_rev, fcf_margin, ffo…}
- ops{profile, kpis{key: FigureValue}}, where the profile is chosen by the lens family
- segments_attr[], shareholding[{period_end, promoter, fii, dii}], close{price, date}

**Aggregate**
- id (e.g. `layer:<id>:ebitda_margin:median`), metric, method, value, n, of, members[], excluded[{symbol, why}], complete, scope.

**ThemeModel**
- header{theme_id, region, name, engine_version, built_at, prices_as_of, figures_as_of, input_hashes}
- layers[{def, members[], adjacent[], aggregate_ids[]}]
- companies{symbol: {company, decision, figures}}
- aggregates{}, series{}
- lens{family, kpis[], segments{}, seasonality{}, working_capital{}, peer_shares{}, capex_intensity, operating_leverage, family_ratios{}}
- claims{tailwinds[], risks[]}, events{}, ownership{}, changes{}

**Insight, Narrative, DocSpec, Block, GateReport**
- Unchanged from revision 1.
- Block carries: kind, data_refs, display rows (pre-formatted strings plus raw values), priority, span, min_h, splittable, how_to_read and excluded_note.

### 3.5 The three outputs, today and in the target

- **Page.** Today it fetches separately and derives in TypeScript. In the target, `/theme-dive` returns `{header, docspec_web, scenes}`, which `DocSpecView` renders generically. Live prices and news stay live and are labelled as such; every figure that also appears in a deck comes from the model snapshot.
- **Analysis deck.** It is built from `docs/analysis.py` using the same section builders as the page.
- **Guide.** It is built from `docs/guide.py` using the same model, plus the primer and the lens.
- **Parity.** A gate in CI (P1/P2, section 5) checks that page, deck and guide agree.

---

## 4. Design system and infographic library

**Tokens.** `layout/tokens.json` is generated into the frontend, and CI checks the two copies are equal.
- Page: 13.333 × 7.5 in. Margin 0.6 in. Title band 0.95 in. Footer 0.35 in.
- Grid: 12 columns with a 0.2 in gutter, on a 6 pt baseline.
- Type (pt): 30 / 22 / 15 / 12 / 11. 11 pt is the floor. Numerals are tabular.
- Spacing (pt): 4 / 8 / 12 / 16 / 24 / 32.
- Palette: categorical colours validated by colour-blindness simulation, plus sign colours and neutrals.

**Layout engine.**
- Page templates: full, 8/4, 6/6, tiles plus visual, visual over table, and appendix.
- Each block declares its priority, span and minimum/ideal height; the paginator measures it with real fonts.
- Overflow is handled in this order:
  1. Split a table, keeping 5 or more rows per part and repeating the header.
  2. Move a secondary block to a continuation page.
  3. Shorten names using the short-label dictionary only.
  4. Move the block to the appendix.
- Never shrink text below 11 pt and never print an ellipsis. Numeric cells never wrap: ranges get a measured width or are split into low and high columns.
- Fill rule: pages must be at least 45% full; under that, merge pages. Appendix tables of 1–3 rows are combined on one page.

**Infographic library (`viz/`)**, one scene per visual:
- value-chain flow; segment mix (stacked bar or treemap); share bars (top-N plus the rest, with missing values called out); seasonality strip (from the 8 kept quarters); KPI tiles with sparklines and the peer median
- money-flow map (any-to-any); margin vs growth scatter; who-sells-what matrix; layer comparison bars with ranges and n; time lines (the P/E headline is the series' last point); margin waterfall; ownership bars; valuation dots; icons, lanes and nodes

Every visual:
- avoids label collisions with leader lines, and reports any collision to the gate;
- starts bars at zero and gives lines a minimum span;
- carries a one-line "how to read";
- lists the members it drops, with reasons.

**Renderers.** PDF uses reportlab, PPTX uses python-pptx, and the web gets SVG at 2 width classes. All three draw the same scene. Web tables are HTML built from the block's display rows.

---

## 5. Quality system

**Golden set.**
- **Release 1: 15 themes.** The 11 reviewed (private banks, insurance, IT services, pharma, hospitals, FMCG, autos, chemicals, power, telecom, textiles), plus NBFCs, **Air conditioners (user-made)**, and US semiconductors and REITs.
- **Release 2 adds 6:** defence, cement, real estate, travel, US software and US regional banks.
- `tools/golden_capture.py` freezes every input into `inputs.json.gz`.
- `truth.yaml` records the adjudicated role and layer for every company the review named, plus the 30 largest by revenue.
- `answers.json.gz` records the AI answers, so CI runs deterministically and costs nothing.

**Invariants**

Membership:
- **M1 (P0):** every member counted in totals is core, with high or medium confidence, and its quote appears verbatim in the source.
- **M2 (P0):** each member satisfies its layer's contract.
- **M3 (P0):** "Other" holds at most 10% of members and of revenue, each with a reason.
- **M4 (P1):** no two layers cover the same business.
- **M5 (P0):** a layer with fewer than 3 members is merged or shown as a list.
- **M6 (P1):** a single layer above 50% of revenue needs the lens to justify it.
- **M7 (P0):** every must-consider company is in, or has a stated exclusion reason. Must-consider covers index lists, segment share of 25% or more, and the top 10 by description-recall or segment-recall hits. Data gaps are reported with the exclusion: JCHAC's page 404, and Whirlpool and Symphony profiles that never say "AC".
- **M8 (P0):** no supplier, customer or whole conglomerate is in totals.
- **M9 (P1):** churn against the last published membership is explained.
- **M10 (P1):** layer names are clean and keep the theme's acronyms.
- **M11 (P0, golden set):** at least 98% agreement with truth on role and 95% on layer.

Figures:
- **F1 (P0):** every figure's provenance and piece hash match the current piece.
- **F2 (P0):** totals that are missing a top-quartile market value are marked incomplete, and statements built on them are scoped or suppressed.
- **F3 (P0):** n.m. is decided on the model, inside family bounds.
- **F4 (P1):** YoY jumps above 15 pp, ROCE or ROE above 100%, or net margin above EBITDA margin are flagged.
- **F5 (P0):** conglomerates count by their segment only.
- **F6 (P0):** parent and subsidiary figures are netted.
- **F7 (P1):** KPIs fall within family ranges, and the ops profile matches the family.
- **F8 (P0):** quarter labels come from the period end.
- **F9 (P0):** one currency and unit per figure.

Consistency:
- **C1 (P0):** every printed number maps to a model id (a reproduce check).
- **C2 (P0):** the same id prints the same display string everywhere.
- **C3 (P0):** a series headline equals the series' last point.
- **C4 (P0):** claim counts come from the model.
- **C5 (P0):** a chart's members are the table's members minus the declared exclusions.
- **C6 (P1):** the guide's family is chosen by revenue.

Narrative:
- **N1 (P0):** no figures in AI text.
- **N2 (P0):** no unknown or former company names.
- **N3 (P0):** no placeholders or truncated text.
- **N4 (P1):** grammar.
- **N5 (P1):** sources come from an allowlist.
- **N6 (P1):** no superseded schemes.
- **N7 (P1):** tailwinds and risks are balanced.

Layout:
- **L1 (P0):** nothing is cut off.
- **L2 (P0):** nothing below 11 pt.
- **L3 (P0):** no wrapped numbers, and names take at most 2 lines.
- **L4 (P1):** pages are at least 45% full.
- **L5 (P0):** no label collisions.
- **L6 (P1):** every page has a headline and a lead visual.
- **L7 (P1):** consistent precision.
- **L8 (P1):** required pages are present.
- **L9 (P1):** the palette is colour-blind safe.

Parity:
- **P1 (P0):** shared ids show identical values on page and deck.
- **P2 (P1):** the guide's figures are a subset of the model's.

**Grades.** Score = 100 − 3 × (P1 count) − (P2 count). A is 95 or more, B is 85 or more, C is 70 or more. Any P0 is an F and blocks publication.

**Reviewer.** `tools/review_deck.py` runs in two passes:
- **Deterministic pass:** extracts text and page images and re-runs the checks on the actual file. It runs in CI on the golden set and nightly on every live theme.
- **LLM vision pass:** uses a rubric built from the 14 root causes. Because overnight plan limits are tight, it runs only once per engine release on the golden set, not nightly.

Grades appear in Admin → Library.

**Tests.** `make golden-diff` produces a review report of membership moves and aggregate deltas, and `make golden-approve` accepts it. New tests never hand-edit string asserts. The v1 tests are frozen and are deleted along with v1.

---

## 6. Versioning, caching and no-leak

- **Content-hash keys.** Every stage key is built from content hashes plus a per-stage version, recorded in `CHANGELOG.md`. This replaces RULES, DIVE_TEXT, THEME_DECK_VERSION, GUIDE_VERSION, PRIMER_VERSION, PLACE_CARRY, EARLIER_MAX, `dive_key`, `deck_key` and `computed.VERSIONS["deck:theme"]`.
- **Decision cache.** Placement decisions are cached on (theme, symbol, layer-definitions hash, evidence hash, classifier version). Stability comes from owner overrides with a reason, not from carrying old answers forward.
- **Freshness.**
  - Prices refresh daily; the close date is in the hash.
  - The facts piece hash is checked on every build, and F1 blocks a mismatch.
  - Membership is re-validated whenever candidates or descriptions change, and weekly otherwise.
  - A nightly job rebuilds every published theme whose inputs changed.
- **Publishing.** The publish pointer moves only when the gates pass, so readers get the last-known-good version.
- **No leak.**
  - Stages are pure functions, with no module caches holding theme data.
  - Company artifacts are keyed only by (region, symbol, hash); aggregates use only core members.
  - A leak test builds A, then B (sharing a company with A), then A again, and requires A to be byte-identical both times.
- **Trace.** Each printed number carries a `data-ref` in the scene and in the PDF text map. `tools/trace.py` walks it back: display → aggregate → members → values → source and hash.

---

## 7. Sector depth (grounded in lens185)

**Families.** About 22, built from `theme_check.MODELS`/`FAMILIES` and the metric_registry groups. Each gets a `lenses/<family>.yaml` with:
- layer archetypes and vetoes (gas transmission ≠ power distribution; card issuer ≠ vehicle finance);
- headline ratios and the valuation basis;
- KPIs with registry ids and ranges, segment taxonomy, seasonality, working capital, peer-share definition and visuals.

**Three tiers of data.**

1. **Computable now from stored data (release 2, every family).**
   - Seasonality from the 8 kept quarters (needs `figures/quarters.py` to pass them through).
   - Capex intensity and operating leverage.
   - Layer concentration and listed-peer shares.
   - Family ratios: revenue per bed, per employee, per MW and per room; order book in years; market value per tonne; collections against pre-sales.
   - Existing filed sector figures: bank and insurer `sector_metrics`; US non-financial metrics.
   - `sector_ops` profiles for airlines, hospitals, cement, power, payments, hotels, EPC, realty and IT, chosen by family rather than by `profile_of`.
2. **Stored source exists but is not kept (release 3).** Keep Screener's Ratios table (already parsed for exports) in the page facts: inventory, receivable and payable days, CCC and fixed assets. Store segment revenue splits from segment reporting in results filings and annual reports.
3. **No source yet (release 3 readers, in priority order).**
   - Autos: monthly unit-sales filings.
   - Telecom: ARPU and subscribers, from presentations and the regulator's monthly data.
   - Durables and FMCG: volumes, import content, ad spend and volume growth, from presentations via the `sector_ops` passage reader.
   - Banks: CASA and NIM from presentations.
   - Insurers: VNB and APE.
   - Cement: EBITDA per tonne on a matched period.

**Where it shows.**
- On the page and in the deck, a "Sector lens" section follows the value chain: KPI tiles with sparklines, segment mix, who-sells-what matrix, seasonality strip, working capital and peer shares. Each layer page also shows its family's KPIs.
- The guide's "numbers that matter" uses the same visuals. Each layer has its own family; figures are never pooled across families.
- Air conditioners: segments for room AC, commercial HVAC and projects, components and EMS, and compressors. Plus summer seasonality, working-capital days and peer shares.

---

## 8. Releases

### RELEASE 1: one true model, data correctness, golden set, blocking gates

About 33–37 agent-days. With **3 builders** it takes about 2.5–3 weeks; with 2, about 4 weeks.

**Pre-step (builder A, about 1 day): finish depth184 as the last v1 P0 fix.**
- Its two data-correctness parts fix a live wrong total:
  - far-industry "Other" members with no words of their own go out of the totals (`industry_far`, `far_other_why` in `theme_data.build`), the Hindalco case;
  - the description-recall pass in `must_consider` (`described_recall`) recalls LG Electronics India.
- The acronym name fix (the garbled "Conditioning consumer AC sellers" layer name) is small and visible. Keep it.
- Turn `tests/ac_fixture.py` into a test and run the existing deck and theme suites.
- Merge with one RULES and DIVE_TEXT bump. This is the **last v1 rules bump**.
- In release 1, these are **rebuilt, not ported**: recall becomes one source in `universe/recall.py`, which reuses `product_phrases` and `names_product`. `industry_far` becomes one feature in `verify.py`. The acronym rule moves into `layers.py` name validation.
- The remaining AC gaps go to the recall report: JCHAC's page 404 is a data-ingestion gap, and Whirlpool and Symphony profiles never say "AC", which needs segment recall plus the AI concept expansion and owner must-lists.

**Builder A: membership** (owns `universe/`, `overrides.py`; about 13 days)
1. **Days 1–2:** move the candidate functions. `recall.py` merges four sources: industries, description recall (from depth184), segment recall and must lists. It adds a TF-IDF index over stored descriptions and segment names, built nightly, plus AI concept-term expansion.
2. **Days 3–5:** `layers.py` writes an AI layer proposal, validates it against the layer contract (distinct, single business, 3 or more expected members, no grab-bag, acronyms kept), and repairs it once.
3. **Days 6–8:**
   - `classify.py` classifies in batches of 20, returning {role, layer, confidence, quote}.
   - `verify.py` checks the quote verbatim, applies lens vetoes and the `industry_far` feature, and checks listing, page status, name history, supplier/customer and the conglomerate rule (segment share under 50%).
   - An adversarial second pass covers the top 20 by revenue and any verdict that conflicts with the company's industry.
4. **Days 9–10:** `roles.py`; `overrides.py`.
5. **Days 11–13:** `revalidate.py` runs over every library entry (computed kind `theme`, built-in and user-made) and writes a per-theme diff report with evidence to Admin → Library.

**Definition of done:**
- M1–M11 pass on all 15 golden themes.
- In Air conditioners: LG Electronics India, Voltas, Blue Star, Amber, EPACK and PG Electroplast are core; Whirlpool is core or carries a reasoned recall gap; JCHAC is reported as a data gap; Hindalco is a supplier.
- All 14 RC1 instances are resolved.
- Every live theme has a diff report.

**Builder B: figures, model, gates, integration** (owns `contracts.py`, `hashing.py`, `store.py`, `versions.py`, `figures/`, `model/`, `gates/membership.py`, `gates/figures.py`, `gates/run.py`, `compat.py`, `serve.py`, and the hook in `intel/theme_routes.py`; about 15 days)
1. **Days 1–2:** contracts, hashing, store and versions, merged first; builder A codes against them from day 3.
2. **Days 3–7:**
   - `facts.py` reads by content hash, with no special cases.
   - `rows.py` (moved functions); `bounds.py`.
   - `market_value.py` with fallbacks and completeness.
   - `consolidation.py`; `segments.py` (attribution from what is stored).
   - `quarters.py` passes the 8 kept quarters through, with period-end labels.
   - `working_capital.py` (state `unavailable` until release 3).
   - `sector_kpis.py` chooses the profile by family; `events.py`.
3. **Days 8–10:** `model/aggregates.py`, the only place counts, medians, sums, shares, weighted margins and series are computed; `model/build.py`.
4. **Days 11–13:** the gates (M and F at P0 block, plus grade), and `compat.model_to_view()`, which fills every field `deck_view` and the dive JSON carry today. That covers layers, companies, members, members_with_figures, with_figures, tally, coverage, population inputs, sections' medians, adjacent and too_small. News, listings, business and prices pass through. `company_wide` is empty, because conglomerates are attributed by segment.
5. **Days 14–15:** `serve.py`, with the `THEME_ENGINE` flag per theme (v1 | v2data | shadow), last-known-good serving and 202 handling. One hook in `deck_file`, `guide_file` and `theme_dive`. Shadow builds run on the existing worker (`theme_routes.later` / `theme_recheck`) with a call budget.

**Definition of done:**
- Zero F and C3 P0s on the golden set.
- The leak test passes.
- The RC2, RC3, RC7 and RC12 instances are gone.
- `compare_engines` explains every numeric difference from v1.

**Builder C: golden set and reviewer** (owns `tools/`, `tests/golden/`, `tests/theme_engine/` harness; about 7 days)
1. **Days 1–3:** `golden_capture.py`, through an admin read-only endpoint modelled on `placement_inputs` (theme_routes.py:1884) and extended with facts, quarters, metrics, closes, segments and the primer. Capture the 15 themes and write `truth.yaml` for each.
2. **Days 4–6:** `review_deck.py`, deterministic pass first, then the LLM pass. Record v1 baseline grades in `tests/golden/BASELINE.md`.
3. **Day 7:** CI wiring and `make golden-diff` / `make golden-approve`.

**Definition of done:** the reviewer reproduces at least 80% of the defects.md findings.

**With only 2 builders:** C's work is split. B takes capture after its day 2, and A takes truth labelling after day 13. Calendar time is then about 4 weeks.

**Release 1 ships:**
- v2 membership and figures under today's renderers (v2data), switched on automatically for each theme that has zero P0s and a grade at least equal to its v1 baseline.
- Blocking gates.
- Every live theme re-validated, with a report.
- The golden set in CI.

**Release 1 risks:**
- v1 renderers re-derive from the view, so the adapter must fill every derived input, and the reviewer checks C1 on the produced files.
- AI cost is about 15–25 calls per theme. Batching, the decision cache and recorded answers keep CI free.
- Truth labelling takes time, which is why the scope is limited to the companies named in the review plus the 30 largest.

### RELEASE 2: one design system, picture-first, three renderers, parity in CI

About 38–45 agent-days; about 3–4 weeks with 3 builders.

**Builder A: layout and visuals** (`layout/`, `viz/`, `render/`)
- Tokens, measurement port, grid, templates, paginator and scene.
- The full infographic library.
- PDF, PPTX and SVG renderers.
- **Done:** L1–L9 pass on stress pages and golden data; scene geometry is identical in PDF and SVG.

**Builder B: narrative, insights, docs** (`narrative/`, `lens/insights.py`, `lens/claims.py`, `docs/`, generic lens computed from tier-1 data)
- `fmt.py`, with these rules:
  - 1 dp for % and x;
  - ₹ cr below 1 lakh cr, ₹ x.xx lakh cr above, and no Indian digit grouping in prose;
  - dates as "11 Dec 2026";
  - n.m., n.a. and n.c. come from state.
- Blurbs (constrained AI, current name, no digits), layer text from contracts, headlines with slots, primer v2, insights, balanced claims with an allowlist and `superseded.yaml`.
- Section builders, picture-first:
  - **Analysis:** cover (KPI tiles and value-chain flow), how to read, findings, value chain, each layer, **sector lens**, economics, size and valuation, quarter, balance sheet, price, ownership, tailwinds and risks, events, appendix.
  - **Guide:** money-flow map, lanes, how each part earns, numbers that matter (lens), costs, drivers, rules, the industry in figures, questions, glossary.
  - **Web:** the analysis sections.
- **Done:** N1–N7 and C1–C6 pass, and every section has a lead visual.

**Builder C: web page, parity, integration** (`frontend/src/components/theme/`, `frontend/src/lib/designTokens.json`, the switch in `ThemeDive.tsx`, `gates/parity.py`, `gates/consistency.py`, `gates/layout.py`, `serve.py` v2 mode, Admin compare view, 6 more golden themes)
- `DocSpecView` with block components, inline SVG with hover, and width classes.
- Playwright parity: page text against the analysis DocSpec ids.
- **Done:** CI green on 21 themes, zero P0s, every grade B or better, and no finding in any of the 14 RC classes.

**Release 2 ships:** v2 rendering for each theme whose grade is B or better and at least its v1 grade.

**Release 2 risks:**
- Font parity in PPTX: use the same scene and fit text boxes to measured sizes.
- Mobile layout: handled by the second width class.
- Page features people use today (live prices, news, CSV, workbook) stay as live blocks.

### RELEASE 3: sector depth, switch-over, v1 removed

About 22–28 agent-days; about 2 weeks with 3 builders.

**Builder A: data readers.**
- Keep the Ratios table: working-capital days and fixed assets.
- Segment revenue splits from results and annual reports.
- Autos monthly unit sales; telecom ARPU and subscribers; durables and FMCG KPIs; bank CASA/NIM; insurer VNB/APE; cement EBITDA per tonne on a matched period.
- Each reader writes FigureValues with ranges (F7).

**Builder B: lens library.**
- 22 `lenses/*.yaml` files.
- AI mapping of segment names onto the taxonomy, with evidence.
- Who-sells-what matrix and segment mix for every family with a taxonomy.
- **Done:** every golden theme shows its lens on page, deck and guide with 3 or more populated KPIs, or an explicit "not disclosed".

**Builder C: switch-over and removal.**
- Every live theme moves to v2. A theme that fails gets one stricter rebuild (industry layers only); if it still fails, it is served 202 with an admin alert.
- v1 stays as a read-only fallback for 14 days.
- Inventory the callers of `dive_of`, `deck_view` and the dive JSON (`auto_post`, `public_themes`, `theme_changes`, CSV and workbook, sample deck) and repoint each to the model or `compat`.
- Then delete:
  - the theme parts of `deck.py` (check `build()` at deck.py:3097 and the company-deck callers first);
  - `guide_deck.py` and `guide_primer.py`;
  - the theme_base placement passes;
  - `theme_data.build` and its sections;
  - the v1 helpers in theme_routes;
  - the version constants;
  - the 49 v1 test files;
  - the `computed.VERSIONS` entry.
- **Done:** a grep for RULES, DIVE_TEXT, THEME_DECK_VERSION, PLACE_CARRY and EARLIER_MAX finds nothing, and every live theme is on v2 with grade B or better.

### Who owns which files (no two builders edit the same file)

| Release | Builder A | Builder B | Builder C |
|---|---|---|---|
| R1 | `universe/`, `overrides.py` | `contracts.py`, `hashing.py`, `store.py`, `versions.py`, `figures/`, `model/`, `gates/` (M, F, run), `compat.py`, `serve.py`, the theme_routes hook | `tools/`, `tests/golden/` |
| R2 | `layout/`, `viz/`, `render/` | `narrative/`, `lens/insights.py`, `lens/claims.py`, `docs/` | frontend, `gates/` (C, L, P), `serve.py` v2 mode |
| R3 | data readers (`figures/*` additions, stock_pages Ratios keep) | `lens/` | removal and switch-over |

`contracts.py` is frozen after B's day 2; later changes are additive only.

---

## 9. Keeping v1 live, and switching over

- v1 is frozen except for P0 data-wrong fixes. depth184 is the last of those, and each later one also becomes a golden invariant.
- Each theme carries a flag: v1 → v2data (release 1) → v2 (release 2).
- In shadow mode, `compare_engines` writes grades and diffs to Admin.
- **A theme switches when:**
  - it has zero P0s;
  - its grade is B or better and at least its v1 grade;
  - its membership diff against v1 is fully reasoned.

  Automatic switching starts only once the whole golden set passes.
- **Rollback** is a flag flip. v1 artifacts are kept for 14 days.

## 10. Stop now

- Adding passes to `place_rest` or special cases to `facts_piece`, `theme_plan` or `guide_plan`.
- Bumping RULES, DIVE_TEXT or deck versions for wording or layout. rel158 and depth184 are the last bumps.
- Writing changelog comments in code.
- Hand-editing test expectations.
- Serving a deck whose gate failed.

## 11. Owner decisions (building goes ahead on these defaults)

1. **v1 freeze:** yes, now. The only exception is a P0 data-wrong fix; depth184 is merged as the last one.
2. **Strictness:** only core members at high or medium confidence are counted. Low confidence is listed as "under review". Recall is reported.
3. **Conglomerates:** count their segment revenue where it is disclosed; otherwise list them without counting.
4. **Layer floor:** at least 3 members per layer, and "Other" at most 10%.
5. **Blocking:** a P0 falls back in order to last-known-good, then a section-reduced document, then 202. This applies to every plan.
6. **Re-validation:** every built-in and user-made theme is re-validated automatically. Changes apply when the gates pass. The owner reviews only when churn exceeds 20%.
7. **Golden fixtures:** gzip in the repo, capped at 1.5 MB per theme; if larger, they go in release assets.
8. **Web:** renders server DocSpecs and SVG, with all formatting done server-side. Live prices and news are labelled.
9. **AI:** use the existing providers. A strong model for layer design and the adversarial check, a cheaper one for batch classification and blurbs. About 25 calls per theme build. The LLM reviewer runs only per release (overnight plan limits).
10. **Length:** the analysis deck is 22–30 pages and the guide 14–18. The full companies appendix stays. Audit records are kept with the deck, not printed.
11. **US themes:** same engine. US lenses arrive in release 3.
12. **Overrides:** stored through `overrides.py` (admin route, JSON in settings). A reason is mandatory, and overrides persist across versions.
13. **Builders:** release 1 is staffed for 3 builders and also works with 2 at about 4 weeks (see the builder C note).

---

### Critical files

- `/home/user/stratlab/.claude/worktrees/agent-abc9c4c22e6bd49d3/stratlab/backend/app/intel/theme_routes.py` — `dive_of`, `deck_view`, `deck_file`/`guide_file`, `facts_piece`, `dive_key`/`deck_key`, `PLACE_CARRY`. This is the single integration hook.
- `/home/user/stratlab/.claude/worktrees/agent-abc9c4c22e6bd49d3/stratlab/backend/app/intel/theme_base.py` — the candidate functions (they move), `place_rest` and its passes (replaced), and the description filters.
- `/home/user/stratlab/.claude/worktrees/agent-abc9c4c22e6bd49d3/stratlab/backend/app/intel/theme_data.py` — the row and validation functions, `layer_block` (where the RC2 leak is), and the sections that move into `model/aggregates.py`.
- `/home/user/stratlab/.claude/worktrees/agent-abc9c4c22e6bd49d3/stratlab/backend/app/deck.py` — measurement and `Canvas`/renderers (ported), plus `theme_plan`, `publication_gate` and `coverage` (replaced). `guide_deck.py` and `guide_primer.py` are their guide counterparts.
- `/home/user/stratlab/.claude/worktrees/agent-abc9c4c22e6bd49d3/stratlab/backend/app/intel/must_consider.py` — together with the depth184 commit `4d2c3cae`, this is the recall source for `universe/recall.py`.
- `/home/user/stratlab/.claude/worktrees/agent-abc9c4c22e6bd49d3/stratlab/backend/app/computed.py`, `app/intel/sector_metrics.py`, `app/intel/sector_ops.py`, `app/intel/metric_registry.py` — the store and the sector data sources.
- `/home/user/stratlab/.claude/worktrees/agent-abc9c4c22e6bd49d3/stratlab/frontend/src/components/ThemeDive.tsx` and `frontend/src/lib/themeFormat.ts` — the page's own derivations and formatting, which `DocSpecView` replaces.