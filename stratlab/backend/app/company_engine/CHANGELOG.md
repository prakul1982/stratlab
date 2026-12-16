# Company engine changelog

Every stage version bump in `versions.py` gets a line here, newest first: the date, the stage and its new version as `<stage> <version>`,
and what its artifacts now hold differently. A test checks that every current version is named.

## phase 0

- 2026-12-16: identity 1, figures 1, model 1, flags 1, narrative 1, docspec 1, layout 1, gates 1 (cdeck0, the company plan's phase 0).
  The package's first versions: no stage builds anything yet. What ships: the contracts skeleton (`contracts.py`, its committed JSON
  Schema `contracts.schema.json`), and the owner's read-only capture of one company's stored inputs (`inputs.py`,
  GET /admin/company-engine/inputs/{region}/{symbol}, schema `company-inputs/1`) that `tools/company_capture.py` freezes into
  `tests/golden_company/<slug>/inputs.json.gz` for the golden set of 15 companies. The theme engine gained additive hooks so the
  company engine can reuse its documents, gates, best version and known-issues notice with `subject="company"`; no theme output changed.
