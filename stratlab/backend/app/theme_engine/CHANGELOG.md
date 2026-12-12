# Theme engine changelog

Every stage version bump in `versions.py` gets a line here, newest first: the date, the stage and its new version as `<stage> <version>`,
and what its artifacts now hold differently. A test checks that every current version is named.

## release 3 (builder A: data readers)

- 2026-12-12: figures 2. A company's figures now hold its working capital from the page's kept Ratios table (debtor, inventory and payable
  days, cash conversion cycle, working-capital days, fixed assets, fixed-assets turnover, each with its year and F7 range; the days by year in
  `history`), a US maker's filed inventory days where its page keeps none, and its family's sector KPIs from stored business updates and
  document reads (figures/kpi_catalog, sector_reads), each written as a figure or as "not disclosed". Operating KPIs' period ends are the
  period's last day.
- 2026-12-12: membership 2. A layer's lens family no longer reads "pricing power" or "bargaining power" in its definition, or "utility
  vehicle" in its name, as the power family (passenger-vehicle makers and mobile operators were given the power family).

## 2.0.0-r1 (release 1)

- 2026-12-11: first versions. universe 1, membership 1 (builder A); figures 1, model 1, gates 1, compat 1 (builder B);
  lens 1, narrative 1, docspec 1, layout 1 (release 2 placeholders, nothing is built under them yet).
