"""rel215: what an Indian company holds in other listed companies (figures/stakes.py) and its page (the deck review's F20, Bajaj Holdings)."""
import json
from datetime import date

import pytest

from app import db, shareholders
from app.company_engine.docs import deck, refs as R
from app.company_engine.figures import stakes as K
from app.company_engine.model import build as MB
from tools import company_capture as CC

TODAY = date(2026, 12, 24)


@pytest.fixture(autouse=True)
def _db(monkeypatch):
    from tests.fake_db import FakeSupabase
    monkeypatch.setattr(db, "_client", FakeSupabase())
    K.forget()


def pattern(name, rows, before=None, day="2026-09-30"):
    q = {day: {"filed": "2026-10-15T10:00", "url": "https://nsearchives.nseindia.in/x.xml", "rows": rows}}
    if before is not None:
        q["2026-06-30"] = {"filed": "2026-07-15T10:00", "url": "", "rows": before}
    return {"name": name, "q": q}


def row(name, pct, shares=100, group="promoter"):
    return [name, "Company", group, shares, pct]


@pytest.mark.parametrize("a, b, yes", [
    ("BAJAJ HOLDINGS AND INVESTMENT LIMITED", "Bajaj Holdings & Investment Ltd", True),
    ("Pilani Investment And Industries", "Pilani Investment and Industries Corporation Limited", True),
    ("The Tata Power Company Limited", "Tata Power Company Ltd", True),
    ("GAIL (India) Limited", "GAIL (India) Ltd", True),
    ("BAJAJ FINSERV FLEXI CAP FUND", "Bajaj Finserv Ltd", False),
    ("Tata Steel Long Products Limited", "Tata Steel Ltd", False),
    ("ITC Hotels Limited", "ITC Ltd", False),
    ("Reliance Industries Holding Private Limited", "Reliance Industries Ltd", False),
    ("", "ITC Ltd", False)])
def test_a_filed_name_is_the_company_or_it_is_not(a, b, yes):
    assert K.same(a, b) is yes and K.same(b, a) is yes


@pytest.mark.parametrize("name, filed", [
    ("Bajaj Holdings & Investment Ltd", "BAJAJ HOLDINGS AND INVESTMENT LIMITED"), ("ITC Ltd", "ITC Limited"), ("ITC Ltd", "ITC  Ltd."),
    ("GAIL (India) Ltd", "GAIL (India) Limited"), ("Tata Power Company Ltd", "The Tata Power Company Limited"),
    ("Mahindra & Mahindra Ltd", "Mahindra & Mahindra Limited"), ("Mahindra & Mahindra Ltd", "MAHINDRA AND MAHINDRA LIMITED")])
def test_the_database_is_asked_for_every_way_the_name_is_filed(name, filed):
    db.set_setting(shareholders.KEY + "HELD", json.dumps(pattern("Held Ltd", [row("Someone Else", 3.0), row(filed, 12.0)])))
    db.set_setting(shareholders.KEY + "OTHER", json.dumps(pattern("Other Ltd", [row("Life Insurance Corporation of India", 5.0)])))
    db.set_setting("notshp:X", json.dumps(pattern("X", [row(filed, 12.0)])))
    got = db.settings_like(shareholders.KEY, K.patterns(name))
    assert [k for k, _v in got] == [shareholders.KEY + "HELD"]


def test_a_name_too_short_asks_nothing():
    assert K.patterns("") == [] and K.patterns("L & T") == [] and db.settings_like(shareholders.KEY, []) == []


def test_the_stored_patterns_that_name_it_with_its_stake_and_the_change(monkeypatch):
    from app.intel import routes
    monkeypatch.setattr(routes, "index_rows", lambda region: [{"symbol": "ALPHA", "name": "Alpha Motors Ltd", "market_cap": 1000.0}])
    me = "Sunlit Holdings & Investment Ltd"
    db.set_setting(shareholders.KEY + "SUNLIT", json.dumps(pattern(me, [row("Sunlit Holdings and Investment Limited", 9.0)])))      # its own pattern
    db.set_setting(shareholders.KEY + "ALPHA", json.dumps(pattern("Alpha", [row("SUNLIT HOLDINGS AND INVESTMENT LIMITED", 30.0), row("Sunlit Holdings & Investment Ltd", 4.0, group="public")],
                                                                  [row("Sunlit Holdings and Investment Limited", 33.5)])))
    db.set_setting(shareholders.KEY + "GONE", json.dumps(pattern("Gone", [row("Another", 30.0)], [row(me, 5.0)])))                   # sold since
    db.set_setting(shareholders.KEY + "OLD", json.dumps(pattern("Old", [row(me, 5.0)], day="2025-03-31")))                            # too old to speak of today
    db.set_setting(shareholders.KEY + "FUND", json.dumps(pattern("Fund", [row("Sunlit Holdings Flexi Cap Fund", 5.0)])))               # another holder
    got = K.stored("IN", "SUNLIT", me, TODAY)
    assert [(r["symbol"], r["pct"], r["prev_pct"], r["cap"]) for r in got["rows"]] == [("ALPHA", 34.0, 33.5, 1000.0)]
    monkeypatch.setattr(db, "settings_like", lambda *a: pytest.fail("asked the database again"))                                      # kept for the day's other opens
    assert K.stored("IN", "SUNLIT", me, TODAY) == got
    assert K.stored("US", "SUNLIT", me, TODAY) is None and K.stored("IN", "NONAME", None, TODAY) is None
    s = K.stakes({"region": "IN", "stakes": got}, 200.0, "₹ crore")
    assert (s.total, s.of_cap, s.rows[0].value, s.rows[0].change_pts) == (340.0, 170.0, 340.0, 0.5) and K.worth_a_page(s)
    assert K.stakes({"region": "IN", "stakes": got}, 200.0, "₹ crore", insurer=True).rows == []           # an insurer's stakes back its policies
    assert not K.worth_a_page(K.stakes({"region": "IN", "stakes": got}, 34000.0, "₹ crore"))               # a small part of its own value
    assert not K.worth_a_page(K.stakes({"region": "IN"}, 200.0)) and not K.worth_a_page(K.stakes({"region": "IN", "stakes": got}, None))


def test_a_stake_in_a_company_with_no_market_value_is_listed_and_not_valued():
    rows = [{"symbol": "A", "name": "A Ltd", "pct": 20.0, "prev_pct": None, "cap": None, "quarter": "2026-09-30"},
            {"symbol": "B", "name": "B Ltd", "pct": 10.0, "prev_pct": 10.0, "cap": 500.0, "quarter": "2026-09-30"}]
    s = K.stakes({"region": "IN", "stakes": {"rows": rows}}, 100.0, "₹ crore")
    assert [(r.symbol, r.value) for r in s.rows] == [("B", 50.0), ("A", None)] and s.total == 50.0


def _deck(n, holding=False, slug="itc"):
    inp = CC.load(slug)
    cap = (inp.get("page_facts") or {})["market_cap"]
    inp["stakes"] = {"names": ["ITC Limited"], "rows": [
        {"symbol": f"S{i}", "name": f"Sample {'ABCDEFGH'[i]} Ltd", "pct": 20.0 + i, "prev_pct": 20.0, "cap": cap * (i + 1) / 2, "quarter": "2026-09-30",
         "filed": "2026-10-15", "url": "https://nsearchives.nseindia.in/x.xml"} for i in range(n)]}
    if holding:
        inp["page_facts"] = {**inp["page_facts"], "industry": ["Financial Services", "Finance", "Finance", "Holding Company"]}
        inp["themes"], inp["segments"] = [], None
        if isinstance(inp.get("business"), dict):
            inp["business"] = None
    model = MB.build(inp, "2026-12-24T05:30:00+00:00")
    return model, deck.build(model)


@pytest.mark.parametrize("n, lead", [(1, "kpi_tiles"), (2, "kpi_tiles"), (3, "share_bars"), (7, "share_bars")])
def test_the_page_is_drawn_with_its_worth_and_what_the_sum_leaves_out(n, lead):
    model, spec = _deck(n)
    sec = next(s for s in spec.sections if s.kind == "stakes")
    assert sec.blocks[0].kind == lead and len(model.stakes.rows) == n
    assert model.stakes.rows == sorted(model.stakes.rows, key=lambda r: -r.value)
    note = "".join(s["text"] for b in sec.blocks if b.id == "stake_note" for s in b.rows[0]["spans"])
    assert "not a value of the company" in note and "at the" in note                      # and the values carry their date
    head = "".join(s["text"] for s in sec.headline_spans)
    assert ("holds stakes in" in head) is (n > 1) and R.display(model, "stake:total") in head
    for ref in ("stake:of_cap", "stake:pct@0", "stake:value@0", "stake:change_pts@0"):
        assert R.usable(model, ref)
    with pytest.raises(R.UnknownRef):
        R.resolve(model, f"stake:pct@{n}")


def test_no_page_and_no_word_of_it_when_nothing_is_known():
    inp = CC.load("itc")
    inp.pop("stakes", None)
    spec = deck.build(MB.build(inp, "2026-12-24T05:30:00+00:00"))
    assert "stakes" not in [s.kind for s in spec.sections] and "stakes" not in [o["id"] for o in spec.omitted]


def test_a_holding_company_is_not_called_a_lender():
    model, spec = _deck(3, holding=True)
    assert model.header.family == "nbfc" and model.stakes.holding_company
    said = json.dumps([s.model_dump() for s in spec.sections], ensure_ascii=False) + json.dumps(spec.omitted)
    assert "A holding company: read on its book value" in said and "makes no loans of its own" in said
    assert "non-bank lenders family" not in said and "gross NPA" not in said


def test_the_title_counts_the_companies_it_values():
    """rel216 (the live Bajaj Holdings deck: "7 listed companies" over six bars): one with no market value stored is in the table, not in the sum."""
    inp = CC.load("itc")
    cap = inp["page_facts"]["market_cap"]
    row_ = lambda s, c: {"symbol": s, "name": f"Sample {s} Ltd", "pct": 20.0, "prev_pct": 20.0, "cap": c, "quarter": "2026-09-30"}      # noqa: E731
    inp["stakes"] = {"rows": [row_("A", cap), row_("B", cap), row_("C", None)]}
    spec = deck.build(MB.build(inp, "2026-12-24T05:30:00+00:00"))
    sec = next(s for s in spec.sections if s.kind == "stakes")
    assert "holds stakes in 2 listed companies" in "".join(s["text"] for s in sec.headline_spans)
    assert len(next(b for b in sec.blocks if b.id == "stake_rows").rows) == 3
    inp["stakes"] = {"rows": [row_("A", cap), row_("C", None)]}
    sec = next(s for s in deck.build(MB.build(inp, "2026-12-24T05:30:00+00:00")).sections if s.kind == "stakes")
    assert "holds 20.0% of Sample A Ltd" in "".join(s["text"] for s in sec.headline_spans)
