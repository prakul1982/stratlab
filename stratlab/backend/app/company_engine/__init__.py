"""The company engine (docs/engine/company-deck-plan.md): one validated company model, built in pure stages keyed by content hash, drawn by the
theme engine's documents, layout and renderers, behind gates that block publishing.

Phase 0 (this package's first release) holds only the skeleton: the stage versions (versions.py, CHANGELOG.md), the contracts
(contracts.py, contracts.schema.json) and the owner's read-only capture of one company's stored inputs (inputs.py, for the golden set in
tests/golden_company). rm199 (the plan's removal step): today's company deck (app/deck.py, app/company_deck.py) is gone; every company's
deck and web page are this engine's (serve.py).

Stages (plan 3.1): A identity -> B figures -> C model -> D flags -> E narrative -> F docspec -> G layout -> H gates."""
