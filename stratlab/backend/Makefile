# r1c: the theme engine's golden set (tests/golden, tools/golden.py). PY defaults to the interpreter on PATH.
PY ?= python

.PHONY: golden-diff golden-approve golden-check golden-capture golden-truth golden-baseline

golden-diff:            ## what the engine makes of each golden theme against its approved snapshot (membership moves, aggregate deltas)
	$(PY) -m tools.golden diff $(THEMES)

golden-approve:         ## accept the current output as each theme's approved snapshot
	$(PY) -m tools.golden approve $(THEMES)

golden-check:           ## the golden set is whole (inputs <= 1.5 MB, truth.yaml valid)
	$(PY) -m tools.golden check

golden-capture:         ## re-capture the inputs (production GETs; needs STRATLAB_TOKEN or STRATLAB_TOKEN_CMD)
	$(PY) -m tools.golden_capture $(if $(THEMES),--only $(THEMES),)

golden-truth:           ## re-draft truth.yaml (owner-decided entries are kept)
	$(PY) -m tools.golden_truth $(THEMES)

golden-baseline:        ## re-run the reviewer on the v1 PDFs (PDFS=<folder holding rand3/ rand2/ rand5/ ac/>) and rewrite BASELINE.md
	$(PY) -m tools.golden baseline --pdfs $(PDFS)
