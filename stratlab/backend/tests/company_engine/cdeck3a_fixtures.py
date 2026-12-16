"""cdeck3a: made-up stored pieces for the company engine's phase 3 readers (no network, no store), and whole companies that carry them,
for builder A's tests and builder B's flags:

- `filed_piece(rpt_lines)`: the kept results filings (figures/results_xbrl: 8 quarters on both bases, segments, audit, the half-years'
  related-party lines), read from tests/fake_results_xbrl's documents through `refresh` with a fake exchange and an in-memory store;
- `named_with_pledge(pcts)`: shareholders.py's stored quarters (8 quarter ends) with the promoter pledge as the parser keeps it;
- `sunlit()`: a Gensol-like company (fake_ratings.gensol_like, fake_rpt.gensol_like, a pledge rising to 85%, officers leaving);
- `steady()`: a company whose filings carry nothing out of the way (reaffirmed and upgraded ratings, sales to its associate, no pledge).
Every number is made up and chosen so a test can work its answer out by hand."""
from __future__ import annotations

from app.company_engine.figures import kept
from app.company_engine.figures import results_xbrl as RX
from tests import fake_ratings, fake_results_xbrl, fake_rpt
from tests.company_engine import cdeck2a_fixtures as FX2

AS_OF = FX2.AS_OF
QUARTERS = ("2024-12-31", "2025-03-31", "2025-06-30", "2025-09-30", "2025-12-31", "2026-03-31", "2026-06-30", "2026-09-30")
NOW = "2026-12-16T06:00+00:00"


def filed_piece(symbol: str = "SUNLIT", rpt_lines=fake_rpt.gensol_like, **kw) -> dict:
    """The results filings piece as the idle turn keeps it after reading every document."""
    from datetime import datetime
    docs = fake_results_xbrl.company(symbol, rpt_lines=rpt_lines, **kw)
    ex = fake_results_xbrl.Exchange(symbol, docs)
    box: dict = {}
    for _ in range(6):
        RX.refresh("IN", symbol, nse=ex, now=datetime.fromisoformat(NOW), get=lambda r, s: box.get(s),
                   put=lambda r, s, v: box.__setitem__(s, v) or True, sleep=lambda x: None)
    return box[symbol]


def named_with_pledge(pcts=(0.0, 0.0, 10.0, 25.0, 40.0, 60.0, 82.0, 85.0), promoter_shares: float = 1.0e8, ppct: float = 60.0,
                      read=(True,) * 8) -> dict:
    """shareholders.py's stored company row: 8 quarter ends, each with the promoter group's pledged-or-encumbered shares at `pcts` % of
    its holding (pledges alone not stated apart, as the older format files them); a quarter with `read` False was read before pledges
    were parsed."""
    q = {}
    for end, pct, ok in zip(QUARTERS, pcts, read):
        row = {"rec": end, "filed": end + "T20:00", "url": f"https://nsearchives.nseindia.com/corporate/xbrl/SHP_{end}.xml", "parser": 3,
               "rows": [["Promoter One", "Promoter", "promoter", int(promoter_shares * 0.7), ppct * 0.7]], "ppct": ppct}
        if ok:
            row.update(pv=1, pl=[promoter_shares, None, promoter_shares * pct / 100])
        q[end] = row
    return {"name": "Sunlit Engineering Limited", "isin": "INE000000000", "q": q}


def _with(inp: dict, filings: list[dict], red: list[dict], named: dict, filed: dict) -> dict:
    inp["kept"]["filings"] = kept.filing_piece(None, FX2.announcements() + filings, 1100, AS_OF)
    inp["filings"]["red_flags"] = red
    inp["shareholding"] = {**(inp.get("shareholding") or {}), "named": named}
    inp["filed"] = filed
    return inp


def sunlit(symbol: str = "SUNLIT") -> dict:
    """A Gensol-like company: two downgrades to default and an "issuer not cooperating", a withdrawal, a rating filing whose summary
    names no action; loans and guarantees to promoter-group entities growing each half-year; the pledge rising to 85% of the promoter
    holding; a CFO, an independent director and a company secretary leaving; exceptional items in 3 of 8 quarters."""
    rows = fake_ratings.gensol_like()
    red = [{**r, "symbol": symbol, "company": "Sunlit Engineering Limited", "text": r["text"][:240]} for r in rows if r["severity"] == "red"]
    return _with(FX2.rich(symbol), rows + fake_ratings.exits(), red, named_with_pledge(), filed_piece(symbol, fake_rpt.gensol_like))


def steady(symbol: str = "STEADY") -> dict:
    """A company whose filings carry nothing out of the way."""
    return _with(FX2.rich(symbol), fake_ratings.steady(), [], named_with_pledge((0.0,) * 8),
                 filed_piece(symbol, lambda half: fake_rpt.steady(), exceptional=(0,) * 8))
