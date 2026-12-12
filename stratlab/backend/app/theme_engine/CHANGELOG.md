# Theme engine changelog

Every stage version bump in `versions.py` gets a line here, newest first: the date, the stage and its new version as `<stage> <version>`,
and what its artifacts now hold differently. A test checks that every current version is named.

## release 3

- 2026-12-12: no stage bump (builder C, switch-over). The mode a theme is served in is now the owner's stored choice over the
  environment's (switch.py, Admin -> Library), with a global rollback and automatic promotion from shadow (off by default). Each shadow
  build is graded against v1's deck (v1_grade.py) under stage "gates" keys `switch:*` and `v1-grade:*`; a failed build gets one stricter
  rebuild (strict.py: industry layers only), whose models are keyed like any other.
- 2026-12-12: figures 2. A company's figures now hold its working capital from the page's kept Ratios table (debtor, inventory and payable
  days, cash conversion cycle, working-capital days, fixed assets, fixed-assets turnover, each with its year and F7 range; the days by year in
  `history`), a US maker's filed inventory days where its page keeps none, and its family's sector KPIs from stored business updates and
  document reads (figures/kpi_catalog, sector_reads), each written as a figure or as "not disclosed". Operating KPIs' period ends are the
  period's last day.
- 2026-12-12: membership 2. A layer's lens family no longer reads "pricing power" or "bargaining power" in its definition, or "utility
  vehicle" in its name, as the power family (passenger-vehicle makers and mobile operators were given the power family).
- 2026-12-12: lens 2 (builder B). The lens library is built: one file per family (lens/lenses/*.json), each layer read through its
  family's lens (with evidence), the family KPIs as medians (scope "family:<family>") or "not disclosed", the counts of KPIs disclosed and
  not disclosed (printed by every surface), the segment mix and who sells what. Segment-name mappings the AI makes are kept under
  stage "lens".

## 2.0.0-r1 (release 1)

- 2026-12-11: first versions. universe 1, membership 1 (builder A); figures 1, model 1, gates 1, compat 1 (builder B);
  lens 1, narrative 1, docspec 1, layout 1 (release 2 placeholders, nothing is built under them yet).
