# Theme engine changelog

Every stage version bump in `versions.py` gets a line here, newest first: the date, the stage and its new version as `<stage> <version>`,
and what its artifacts now hold differently. A test checks that every current version is named.

## release 3

- 2026-12-12: lens 2 (builder B). The lens library is built: one file per family (lens/lenses/*.json), each layer read through its
  family's lens (with evidence), the family KPIs as medians (scope "family:<family>") or "not disclosed", the counts of KPIs disclosed and
  not disclosed (printed by every surface), the segment mix and who sells what. Segment-name mappings the AI makes are kept under
  stage "lens".

## 2.0.0-r1 (release 1)

- 2026-12-11: first versions. universe 1, membership 1 (builder A); figures 1, model 1, gates 1, compat 1 (builder B);
  lens 1, narrative 1, docspec 1, layout 1 (release 2 placeholders, nothing is built under them yet).
