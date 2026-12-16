# r1c: the theme engine's golden set (tests/golden, tools/golden.py). PY defaults to the interpreter on PATH.
# cdeck0: KIND=company runs diff, approve and check over the company deck's golden set (tests/golden_company; THEMES= its slugs).
PY ?= python
KIND_ARG = $(if $(KIND),--kind $(KIND),)

.PHONY: golden-diff golden-approve golden-check golden-capture golden-truth golden-baseline

golden-diff:            ## what the engine makes of each golden theme against its approved snapshot (membership moves, aggregate deltas)
	$(PY) -m tools.golden diff $(KIND_ARG) $(THEMES)

golden-approve:         ## accept the current output as each theme's approved snapshot
	$(PY) -m tools.golden approve $(KIND_ARG) $(THEMES)

golden-check:           ## the golden set is whole (inputs <= 1.5 MB, truth.yaml valid)
	$(PY) -m tools.golden check $(KIND_ARG)

golden-capture:         ## re-capture the inputs (production GETs; needs STRATLAB_TOKEN or STRATLAB_TOKEN_CMD); KIND=company: tools.company_capture
	$(if $(filter company,$(KIND)),$(PY) -m tools.company_capture,$(PY) -m tools.golden_capture) $(if $(THEMES),--only $(THEMES),)

golden-truth:           ## re-draft truth.yaml (owner-decided entries are kept)
	$(PY) -m tools.golden_truth $(THEMES)

golden-baseline:        ## re-run the reviewer on the v1 PDFs (PDFS=<folder holding rand3/ rand2/ rand5/ ac/>) and rewrite BASELINE.md
	$(PY) -m tools.golden baseline --pdfs $(PDFS)
