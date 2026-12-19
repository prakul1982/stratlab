"""The small pieces the deck engines (company_engine, theme_engine) and the app's other writers share (rm199, the owner: "scrap the old one
fully and let the new one take over everything"): moved out of the old deck modules (deck.py, company_deck.py, guide_deck.py,
guide_primer.py) unchanged, so nothing live imports a v1 deck module.

- text: whole sentences and clauses, a company's name as printed, the prose check, whether a theme's name is a plural;
- mark: "Made with StratLab", the theme's public address and the StratLab mark's shapes;
- fonts: the PDF fonts the tax, ITR and newsletter PDFs register;
- market: the market index each region's prices are read against, the candles the scan cache holds, a market's time zone;
- figures: one way of printing figures (percentages, multiples, medians with their base, whole figures, one money unit) and a theme's funds;
- versions: the frozen version part of a kept theme file's key and of the theme re-check's mark;
- primer: the industry primer the guide is built around (the AI-written, stored one; was guide_primer.py)."""
