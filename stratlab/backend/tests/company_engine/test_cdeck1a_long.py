"""cdeck1a (company plan 3.4, gates K1-K3, K5): the long piece kept from a whole Screener read (figures/keep.py), and the 10-year statements
on both bases read from it (figures/long.py), with the stored page's 5 years as the fallback. No network, no store: a fake store and a
made-up page."""
import json

from app.company_engine.figures import keep as KEEP
from app.company_engine.figures import long as L
from app.company_engine.figures import quarters as Q
from tests.company_engine import cdeck1a_fixtures as FX


class FakeStore:
    def __init__(self):
        self.d, self.puts = {}, 0

    def get(self, region, symbol):
        v = self.d.get((region, symbol))
        return json.loads(json.dumps(v)) if v is not None else None

    def put(self, region, symbol, value):
        self.puts += 1
        self.d[(region, symbol)] = json.loads(json.dumps(value))
        return True


class FakeCache:
    def __init__(self, d):
        self.d = d

    def get(self, key):
        return self.d.get(key)


class FakeScreener:
    def __init__(self, parsed):
        self.cache = FakeCache(parsed)


# ---------- the piece ----------
def test_a_whole_page_is_kept_bounded_and_a_partial_one_never():
    page = FX.screener_page()
    p = KEEP.piece_of(page, "IN", "EXAMPLE", kept_at="2026-12-10T10:00+00:00")
    assert p["schema"] == KEEP.SCHEMA and p["basis"] == "consolidated" and p["hash"].startswith("sha256:")
    assert set(p["tables"]) == {"pl", "balance", "cashflow", "ratios_table", "quarters", "shareholding"}
    assert p["tables"]["pl"]["cols"][-1] == "TTM" and len(p["tables"]["pl"]["cols"]) == KEEP.TABLE_COLS["pl"]      # the last 13 columns
    assert len(json.dumps(p)) <= KEEP.MAX_BYTES and p["other"] is None
    assert KEEP.piece_of({**page, "pl": {"cols": [], "rows": {}}}, "IN", "EXAMPLE") is None
    assert KEEP.piece_of(None, "IN", "EXAMPLE") is None


def test_keep_writes_once_a_content_and_records_a_restatement():
    store = FakeStore()
    page = FX.screener_page()
    got = KEEP.keep("IN", "EXAMPLE", page, store=store, now="2026-12-10T10:00+00:00")
    assert got is not None and store.puts == 1 and got["restated"] == []
    assert KEEP.keep("IN", "EXAMPLE", FX.fresh(page), store=store, now="2026-12-11T10:00+00:00") is None and store.puts == 1   # same hash
    moved = FX.fresh(page)
    moved["pl"]["rows"]["Sales +"][-4] = 200.0                 # Mar 2024 sales 190 -> 200 (5.3%), above RESTATED_PCT
    got = KEEP.keep("IN", "EXAMPLE", moved, store=store, now="2026-12-12T10:00+00:00")
    assert store.puts == 2
    assert {"year": "Mar 2024", "line": "sales", "before": 190.0, "now": 200.0, "seen_at": "2026-12-12"} in got["restated"]


def test_keep_never_raises_and_takes_the_other_basis_page_from_the_cache_only():
    other = FX.screener_page(scale=0.5, basis="standalone")
    scr = FakeScreener({("parsed", "/company/EXAMPLE/"): ("<html>", other)})
    store = FakeStore()
    got = KEEP.keep("IN", "EXAMPLE", FX.screener_page(), scr, "EXAMPLE", store=store, now="2026-12-10T10:00+00:00")
    assert got["other"]["basis"] == "standalone" and set(got["other"]["tables"]) == {"pl", "balance"}
    assert KEEP.other_page(FakeScreener({}), "EXAMPLE", "consolidated") is None

    class Broken(FakeStore):
        def get(self, region, symbol):
            raise RuntimeError("store down")
    assert KEEP.keep("IN", "EXAMPLE", FX.screener_page(), store=Broken()) is None


def test_the_deep_base_hook_keeps_on_its_pool_and_never_raises(monkeypatch):
    from app import main
    seen = []
    monkeypatch.setattr(KEEP, "keep", lambda *a, **k: seen.append(a) or None)
    main._keep_long("EXAMPLE", "EXAMPLE", {"pl": {"cols": ["Mar 2026"]}})
    assert seen and seen[0][:2] == ("IN", "EXAMPLE")
    monkeypatch.setattr(KEEP, "keep", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    main._keep_long("EXAMPLE", "EXAMPLE", {})                   # never raises


# ---------- statements from the piece ----------
def piece(other=True):
    return FX.long_piece(other)


def test_ten_years_and_the_base_year_on_both_bases():
    inp = FX.capture(long_piece=piece())
    s, gaps = L.statements(inp, lender=False)
    assert s.basis == "consolidated" and s.source.kind == L.LONG_KIND and len(s.years) == L.YEARS_KEPT
    assert [y.label for y in s.years][0] == "Mar 2016" and s.years[-1].label == "Mar 2026" and s.years[-1].end == "2026-03-31"
    sales = [fv.value for fv in s.lines["sales"]]
    assert sales[0] == 110.0 and sales[-1] == 210.0 and all(fv.basis == "consolidated" for fv in s.lines["sales"])
    assert s.lines["net_worth"][-1].value == 610.0                # 10 + 600
    assert [fv.value for fv in s.standalone["sales"]][-1] == 105.0 and all(fv.basis == "standalone" for fv in s.standalone["profit"])
    assert not [g for g in gaps if "standalone" in g.what]


def test_capex_is_the_filed_line_or_none_with_the_reason():
    """(changed on purpose, Release 236: it held an estimate from the balance sheet, 20 more fixed assets + 5 depreciation)"""
    s, _ = L.statements(FX.capture(long_piece=piece()), lender=False)
    fv = s.lines["capex"][-1]
    assert fv.value is None and "companies bought, goodwill and leases" in str(fv.model_dump()) and s.capex_reported[-1] is False
    assert s.lines["fcf"][-1].value is None
    p = piece()
    t = p["tables"]["cashflow"]
    t["rows"]["Capex"] = [None] * (len(t["cols"]) - 1) + [-9.0]
    s, _ = L.statements(FX.capture(long_piece=p), lender=False)
    fv = s.lines["capex"][-1]
    assert fv.value == 9.0 and "as the cash flow reports it" in fv.flags[0] and s.capex_reported[-1] is True
    assert s.lines["fcf"][-1].value == s.lines["cfo"][-1].value - 9.0


def test_a_lenders_non_lender_lines_are_na():
    p = KEEP.piece_of(FX.screener_page(lender=True), "IN", "BANK", kept_at="2026-12-10T10:00+00:00")
    s, _ = L.statements(FX.capture(symbol="BANK", long_piece=p), lender=True)
    for line in ("ebitda", "receivable_days", "ccc", "roce", "capex", "fcf"):
        assert all(fv.state == "n.a." and fv.value is None for fv in s.lines[line]), line
    assert s.lines["sales"][-1].value == 210.0


def test_a_part_year_keeps_its_months_and_is_not_comparable():
    page = FX.screener_page()
    page["pl"]["cols"][-2] = "Mar 2026 15m"
    s, _ = L.statements(FX.capture(long_piece=KEEP.piece_of(page, "IN", "EXAMPLE")), lender=False)
    assert s.years[-1].months == 15 and s.years[-1].label == "Mar 2026"
    assert [n.year for n in s.not_comparable] == ["Mar 2026"]


def test_a_restated_year_carries_both_values():
    p = piece()
    p["restated"] = [{"year": "Mar 2024", "line": "sales", "before": 185.0, "now": 190.0, "seen_at": "2026-12-12"}]
    s, _ = L.statements(FX.capture(long_piece=p), lender=False)
    fv = next(x for x in s.lines["sales"] if x.period.label == "Mar 2024")
    assert "restated: 185 before, 190 now" in fv.flags and s.restated[0].line == "sales"


def test_without_a_long_piece_the_page_in_memory_then_the_stored_five_years():
    s, _ = L.statements(FX.capture(page=FX.screener_page()), lender=False)
    assert s.source.kind == "screener:kept" and len(s.years) == L.YEARS_KEPT
    s, gaps = L.statements(FX.capture(), lender=False)
    assert s.source.kind == "page" and [y.label for y in s.years] == [f"Mar {y}" for y in range(2022, 2027)]
    assert s.lines["sales"][-1].value == 210.0 and s.lines["borrowings"][-1].value == 200.0
    assert all(fv.state == "unavailable" for fv in s.lines["capex"]) and any("5 years stored" in g.what for g in gaps)


def test_quarters_from_the_piece_with_opm_and_eps():
    qs, gaps = Q.quarterly(FX.capture(long_piece=piece()), lender=False)
    assert len(qs.quarters) == 13 and qs.quarters[-1].label == "Sep 2026" and qs.quarters[-1].opm == 20.0
    assert qs.quarters[-1].sales_yoy is not None and qs.seasonality.years >= 2 and not gaps
