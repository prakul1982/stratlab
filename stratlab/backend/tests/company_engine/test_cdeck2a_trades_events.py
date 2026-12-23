"""cdeck2a (company plan 3.3 Ownership trades and Events, pages 16 and 18, section 3.7): 24 months of trades and a 3-year filings look-back,
from what the server keeps of its own reads (figures/kept.py) and the market's stored deal days; what is not stored is said, per kind."""
from app.company_engine.figures import events as E
from app.company_engine.figures import kept
from app.company_engine.figures import trades as T
from app.company_engine.model import build as MB
from tests.company_engine import cdeck1a_fixtures as FX1
from tests.company_engine import cdeck2a_fixtures as FX


# ---------- the kept pieces ----------
def test_a_kept_piece_merges_reads_by_id_and_says_what_it_covers():
    p1 = kept.trade_piece(None, FX.insider_rows()[:2], 365, "2026-10-31")
    assert p1["covered_since"] == "2025-10-31" and p1["covered_until"] == "2026-10-31" and [r["id"] for r in p1["rows"]] == ["t1", "t2"]
    p2 = kept.trade_piece(p1, FX.insider_rows(), 365, "2026-12-16")             # the reads join up: one window
    assert p2["covered_since"] == "2025-10-31" and p2["covered_until"] == "2026-12-16"
    assert [r["id"] for r in p2["rows"]] == ["t1", "t2", "t5", "t4", "t3"]          # newest first; t6 is past TRADE_DAYS
    gap = kept.trade_piece(kept.trade_piece(None, [], 30, "2025-01-31"), [], 30, "2026-12-16")
    assert gap["covered_since"] == "2026-11-16"                                    # a gap between reads: only the newer window counts
    assert kept.trade_piece(None, [{"id": "x", "kind": "bulk", "date": "2026-12-01"}], 30, "2026-12-16")["rows"] == []   # insider only


def test_kept_filings_keep_only_what_a_deck_prints():
    p = kept.filing_piece(None, FX.announcements(), 1100, FX.AS_OF)
    assert all(set(r) <= set(kept.FILING_FIELDS) for r in p["rows"]) and "text" not in p["rows"][0]
    assert p["covered_since"] == "2023-12-12" and len(p["rows"]) == 5


def test_month_end_closes_keep_the_last_close_of_each_finished_month():
    bars = [{"t": "2026-10-30", "c": 10.0}, {"t": "2026-10-31", "c": 11.0}, {"t": "2026-11-27", "c": 12.0}, {"t": "2026-12-15", "c": 13.0},
            {"t": "bad", "c": 1.0}, {"t": "2026-09-30", "c": None}]
    assert kept.month_ends(bars) == [["2026-10-31", 11.0], ["2026-11-27", 12.0], ["2026-12-15", 13.0]]
    p = kept.closes_piece({"rows": [["2026-09-30", 9.0]], "sources": ["a"]}, bars, "2026-12-16", "b")
    assert p["rows"] == [["2026-09-30", 9.0], ["2026-10-31", 11.0], ["2026-11-27", 12.0]] and p["sources"] == ["a", "b"]   # December trades on
    assert len(kept.closes_piece(None, FX.month_end_bars(2000), "2026-12-16")["rows"]) == kept.CLOSE_MONTHS


def test_keep_writes_once_and_never_raises():
    kv = {}
    get = lambda kind, r, s: kv.get((kind, r, s))                                  # noqa: E731

    def put(kind, r, s, v):
        kv[(kind, r, s)] = v
        return True
    a = kept.keep_trades("IN", "EXAMPLE", FX.insider_rows(), 365, get=get, put=put)
    assert a is not None and a["hash"] and kv
    assert kept.keep_trades("IN", "EXAMPLE", FX.insider_rows(), 365, get=get, put=put) is None    # unchanged: not written again
    assert kept.keep_trades("IN", "EXAMPLE", None, 365, get=get, put=put) is None                # a failed read keeps nothing
    assert kept.keep_filings("IN", "EXAMPLE", FX.announcements(), 730, get=lambda *a: 1 / 0, put=put) is None   # a store fault


# ---------- 24 months of trades ----------
def test_trades_over_24_months_with_their_summary():
    inp = FX.rich()
    tr, s, cov, gaps = T.trades(inp)
    assert [(t.date, t.kind, t.side) for t in tr] == [("2026-12-12", "sast", "sold"), ("2026-12-10", "bulk", "bought"),
                                                       ("2026-10-03", "insider", "sold"), ("2026-02-10", "insider", "bought"),
                                                       ("2025-11-20", "insider", "invoked"), ("2025-09-03", "insider", "released"),
                                                       ("2025-06-03", "insider", "pledged")]
    assert tr[2].value == 5.0 and tr[2].category == "promoter" and tr[1].value == 1.01 and s.unit == "₹ crore"      # filed rupees in crore
    assert (s.promoter_net_value, s.insider_net_value) == (-5.0, 2.0)
    assert (s.pledges, s.releases, s.invocations) == (1, 1, 1) and s.counts == {"insider": 5, "sast": 1, "bulk": 1, "block": 0}
    assert s.since == "2024-12-16" and s.until == "2026-12-16" and [tr[i].value for i in s.largest] == [5.0, 2.0, 1.01]
    assert len(s.by_quarter) == 9 and s.by_quarter[-1].quarter == "Dec 2026" and s.by_quarter[-1].promoter_net_value == -5.0
    q = next(x for x in s.by_quarter if x.quarter == "Sep 2025")
    assert (q.released, q.pledged) == (1, 0)
    by = {c.kind: c for c in cov}
    assert by["insider"].state == "ok" and by["insider"].since <= s.since and by["block"].state == "none_filed"
    assert by["sast"].since == "2026-12-06"                                        # the market's lists are kept 10 days
    assert any("block deals: stored from 2026-12-06 only" in g.what for g in gaps)
    assert not any(g.what.startswith("insider") for g in gaps)


def test_trades_not_stored_are_said_never_invented():
    inp = FX1.capture()
    tr, s, cov, gaps = T.trades(inp)
    assert tr == [] and all(c.state == "not_read_yet" for c in cov) and s.promoter_net_value is None
    assert any("none of the company's deal lists is stored" in g.what for g in gaps)
    us = FX1.capture(region="US")
    _tr, _s, cov, gaps = T.trades(us)
    assert {c.kind: c.state for c in cov} == {"insider": "not_read_yet", "sast": "not_filed_in_market", "bulk": "not_filed_in_market",
                                             "block": "not_filed_in_market"}
    # changed on purpose, R211: a US deck no longer lists India's kinds of filing ("SAST", bulk deals) as gaps of its own; only what its
    # market has and is not read yet
    assert [g.why for g in gaps] == ["not_read_yet"]


def test_the_model_carries_the_trades():
    m = MB.build(FX.rich(), "x")
    assert len(m.ownership.trades) == 7 and m.ownership.trade_summary.counts["insider"] == 5 and len(m.ownership.trade_coverage) == 4


# ---------- the 3-year filings look-back ----------
def test_the_filings_look_back_classifies_three_years_and_counts_the_routine():
    evs, _nxt, gaps, cov = E.look_back(FX.rich())
    kept_evs = [e for e in evs if e.kind == "filing" and e.category]
    assert {e.category for e in kept_evs} >= {"fund_raise", "auditor_resign", "rating"}
    assert not any(e.category == "other" for e in evs if e.kind == "filing")      # routine filings are counted, not listed
    assert cov.state == "ok" and cov.counts == {"auditor_resign": 1, "fund_raise": 1, "other": 2, "rating": 1} and cov.red == 2
    assert cov.amber == 1 and cov.years >= 3 and not any("look-back" in g.what for g in gaps)
    assert all(e.category and e.severity for e in evs)


def test_a_short_look_back_says_how_far_it_reaches():
    inp = FX.rich()
    inp["kept"]["filings"] = kept.filing_piece(None, FX.announcements()[2:], 200, FX.AS_OF)
    _evs, _nxt, gaps, cov = E.look_back(inp)
    assert cov.state == "not_read_yet" and cov.since == "2026-05-30"
    assert any("kept from 2026-05-30 only" in g.what for g in gaps)
    _evs, _nxt, gaps, cov = E.look_back(FX1.capture())
    assert cov.state == "not_read_yet" and any("not kept yet" in g.what for g in gaps)


def test_a_kept_announcement_already_on_the_page_is_listed_once():
    inp = FX.rich()
    inp["filings"]["page"] = [{"at": "2026-08-01", "name": "Credit rating revised", "title": "Credit Rating", "url": "https://x/a3"}]
    evs, *_ = E.look_back(inp)
    assert sum(1 for e in evs if e.source and e.source.ref == "https://x/a3") == 1
