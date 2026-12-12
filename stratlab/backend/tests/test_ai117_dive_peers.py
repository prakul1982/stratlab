"""ai117 (022, 024): a deep-dive read is made again once newer results are filed, labels gross and net revenue and fills the segment shares;
a company's peers number at least five where its sub-industry or segment peers can be had."""
import time

from app import deepdive


def _read(day):
    return {"at": f"{day}T10:00:00+00:00", "ts": time.time()}


def test_read_is_stale_once_newer_results_are_filed():
    docs = [{"kind": "presentation", "at": "2025-07-20T10:00", "title": "Q1 deck", "url": "u"},
            {"kind": "transcript", "at": "2025-10-30T10:00", "title": "Q2 call", "url": "u2"},
            {"kind": "annual_report", "at": "2025-11-20T10:00", "title": "AR", "url": "u3"}]
    old = _read("2025-10-08")
    assert deepdive.newer_results(old, docs) == "2025-10-30"
    assert not deepdive.current(old, docs) and deepdive.fresh(old)
    assert deepdive.newer_results(_read("2025-10-30"), docs) is None and deepdive.current(_read("2025-10-30"), docs)
    assert deepdive.newer_results(None, docs) is None
    assert deepdive.newer_results(old, [{"kind": "annual_report", "at": "2025-11-20T10:00"}]) is None     # an annual report is not new results


def test_segment_shares_are_filled_or_stay_empty():
    d = {"summary": "s", "revenue_basis": "gross", "segments": [{"name": "Oil to chemicals", "revenue": "600", "what": "x"},
                                                                {"name": "Retail", "revenue": 300, "what": "y"}, {"name": "Digital", "revenue": 100, "what": "z"}]}
    b = deepdive.clean_business(d)
    assert [s["share_pct"] for s in b["segments"]] == [60.0, 30.0, 10.0] and all(s["share_of"] == "listed segments" for s in b["segments"])
    assert b["revenue_basis"] == "gross" and "gross" in b["revenue_basis_note"]
    given = deepdive.clean_business({"segments": [{"name": "A", "share_pct": 70, "revenue": 5}, {"name": "B", "share_pct": 30, "revenue": 2}]})
    assert [s["share_pct"] for s in given["segments"]] == [70.0, 30.0] and "share_of" not in given["segments"][0]
    part = deepdive.clean_business({"segments": [{"name": "A", "revenue": 5}, {"name": "B"}]})
    assert [s["share_pct"] for s in part["segments"]] == [None, None]
    assert deepdive.clean_business({"summary": "s", "revenue_basis": "whatever"})["revenue_basis"] is None


# ---------- 024: at least 5 peers; the valuation's own median ----------
def _row(sym, cap, industry="Oil", sector="Energy", **kw):
    return {"symbol": sym, "name": sym, "industry": industry, "sector": sector, "market_cap": cap, "foreign": False, **kw}


def test_a_company_has_at_least_five_peers_by_widening_sector_then_the_band():
    from app import company_tables as T
    assert T.PEERS_WIDEN == 5
    rows = [_row("BIG", 1_000_000), _row("O1", 800_000), _row("O2", 600_000),                      # two in its industry within the band
            *[_row(f"S{i}", 500_000 - i * 1000, industry=f"Other{i}") for i in range(1, 4)],      # three more of the sector
            _row("TINY", 1000, industry="Other9")]                                                  # far outside 20x: not used while 5 are had
    own, peers, basis = T.peer_set(rows, "BIG")
    assert len(peers) >= 5 and basis == "sector" and "TINY" not in {p["symbol"] for p in peers}
    # fewer than five within 20x: the band widens (60x, then none), said in the basis
    rows2 = [_row("BIG", 10_000_000)] + [_row(f"P{i}", 10_000_000 / (30 + i), industry="Oil") for i in range(1, 7)]
    own, peers, basis = T.peer_set(rows2, "BIG")
    assert len(peers) == 6 and basis == "industry_wide" and basis in T.BASIS_WORDS
    rows3 = [_row("BIG", 10_000_000)] + [_row(f"Q{i}", 10_000_000 / (100 + i), industry="Oil") for i in range(1, 7)]
    own, peers, basis = T.peer_set(rows3, "BIG")
    assert len(peers) == 6 and basis == "industry_wide"                 # acc123: 100x is inside the widest band, 200x
    rows4 = [_row("BIG", 10_000_000)] + [_row(f"Z{i}", 10_000_000 / (1000 + i), industry="Oil") for i in range(1, 7)]
    own, peers, basis = T.peer_set(rows4, "BIG")
    assert peers == [] and basis == "none"                              # acc123: never unbounded, micro-caps are no peers of a large company


def test_valuation_compares_the_theme_with_its_own_five_year_median_and_the_market():
    from datetime import date
    from app.intel import theme_data as D
    assert D.PEER_MIN == 5 and D.DIVE_TEXT == 70  # (changed on purpose, fix188, 12 Dec: dive text 70: companies recalled on a word of their description, layers of financiers or of the theme's suppliers and other-principal members out of the core figures); (changed on purpose, fix187, 12 Dec: dive text 69: a layer's line says no cause the figures don't show); (changed on purpose, depth184, 11 Dec: dive text 68); (changed on purpose, rel158 merging place182 and guide183, 11 Dec: dive text 67); (changed on purpose, deck180: dive text 66); (changed on purpose, deck127: rules 81, dive text 64, deck 103, 4 Dec); (changed on purpose, rel106 merging lane-deck105 and lane-ai117, dive text 61)  # (changed on purpose, deck119: dive text 62, deck 101, 3 Dec) # (changed on purpose, rel108 merging lane-acc123 and lane-deck119: dive text 63, deck 102)
    pts = [{"d": f"2025-{m:02d}-01", "pe": 10 + m} for m in range(1, 9)] + [{"d": "2019-01-01", "pe": 99}]    # one point older than five years
    got = D.own_pe_median(pts, date(2026, 12, 3))
    assert got == {"median": 14.5, "n": 8, "since": "2025-01-01"}
    assert D.own_pe_median(pts[:3], date(2026, 12, 3)) is None                                      # too few kept weeks to call it a median
