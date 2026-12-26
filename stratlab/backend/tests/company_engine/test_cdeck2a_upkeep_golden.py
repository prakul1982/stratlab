"""cdeck2a (company plan 3.4, 10, 12): the kept pieces' idle-turn upkeep (weekly sweep, one company's month-end closes a turn, a daily cap),
their place in Admin's store list, and phase 2 depth on the golden set and on a company with every piece stored: zero K P0, the whole
deck still B or better, each new part present or its gap said."""
import contextlib
from datetime import datetime, timezone

import pytest

from app import computed
from app.company_engine import serve
from app.company_engine.figures import kept, keep, upkeep
from app.company_engine.gates import company as G
from app.company_engine.gates import run
from app.company_engine.model import build as MB
from tests.company_engine import cdeck1a_fixtures as FX1
from tests.company_engine import cdeck2a_fixtures as FX

NOW = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)
RANK = {"A": 5, "B": 4, "C": 3, "F": 1}


def test_the_kept_kinds_are_listed_in_admins_store():
    for k in (keep.KIND, *kept.KINDS):
        assert k in computed.LABELS


@pytest.fixture
def store(monkeypatch):
    """The settings table and the shared store's index, in memory."""
    kv, entries, closes = {}, {}, {}
    monkeypatch.setattr(upkeep, "_db", lambda: type("D", (), {"get_setting": staticmethod(kv.get),
                                                               "set_setting": staticmethod(lambda k, v: kv.__setitem__(k, v))}))
    # (rel247: the index lists the closes put in the store too, as the real one does)
    monkeypatch.setattr(computed, "index", lambda kind: {"entries": {f"{r}:{s}": {"label": f"{r}:{s}"} for r, s in closes} if kind == kept.CLOSES_KIND and closes else entries.get(kind, {})})
    monkeypatch.setattr(computed, "remove", lambda kind, hk: entries.get(kind, {}).pop(hk, None) is not None)
    monkeypatch.setattr(kept, "stored", lambda kind, r, s: closes.get((r, s)) if kind == kept.CLOSES_KIND else None)
    monkeypatch.setattr(kept, "_store_get", lambda kind, r, s: closes.get((r, s)))
    monkeypatch.setattr(kept, "_store_put", lambda kind, r, s, v: closes.__setitem__((r, s), v) or True)
    return kv, entries, closes


def test_the_weekly_sweep_runs_first_and_keeps_the_nifty_500(store):
    kv, entries, _closes = store
    old, new = NOW.timestamp() - 200 * 86400, NOW.timestamp() - 86400
    entries[keep.KIND] = {"a": {"label": "IN:OLD", "at": old}, "b": {"label": "IN:TCS", "at": old}, "c": {"label": "IN:NEW", "at": new}}
    entries[kept.TRADES_KIND] = {"d": {"label": "IN:OLD", "at": old}}
    assert upkeep.due(NOW)
    assert upkeep.tick(NOW, chart=lambda *a: None, keep_set={"IN:TCS"}) == {"swept": 2}
    assert set(entries[keep.KIND]) == {"b", "c"} and entries[kept.TRADES_KIND] == {}
    assert not upkeep.sweep_due(upkeep._load(), NOW)


def test_one_companys_closes_a_turn_within_the_days_cap(store, monkeypatch):
    kv, entries, closes = store
    kv[upkeep.STATE_KEY] = '{"swept_at": "2026-12-15T00:00+00:00"}'
    entries[keep.KIND] = {"a": {"label": "IN:AAA", "at": NOW.timestamp()}, "b": {"label": "IN:BBB", "at": NOW.timestamp() - 10}}
    asked = []

    def chart(region, sym, rng, tf):
        asked.append((region, sym, rng, tf))
        return {"candles": FX.month_end_bars(), "source": "Yahoo Finance"}
    assert upkeep.tick(NOW, chart=chart) == {"filled": "IN:^NSEI"}             # the market's index first
    assert upkeep.tick(NOW, chart=chart) == {"filled": "IN:AAA"}
    assert asked == [("IN", "^NSEI", "max", "1d"), ("IN", "AAA", "max", "1d")] and len(closes[("IN", "AAA")]["rows"]) == kept.CLOSE_MONTHS
    assert upkeep.tick(NOW, chart=chart) == {"filled": "IN:BBB"}
    assert upkeep.tick(NOW, chart=chart) == {}                                     # both filled this month: nothing to do
    monkeypatch.setattr(upkeep, "CLOSES_PER_DAY", 3)
    assert not upkeep.due(NOW)
    assert upkeep.tick(NOW, chart=lambda *a: 1 / 0) == {}                         # a failed read never raises


# ---------- depth ----------
@pytest.fixture(scope="module")
def goldens():
    return {s: (FX1.golden(s), MB.build(FX1.golden(s), "2026-12-16T00:00:00+00:00")) for s in FX1.slugs()}


@pytest.mark.parametrize("slug", FX1.slugs())
def test_each_golden_company_carries_phase_2_parts_or_says_why(goldens, slug):
    inp, m = goldens[slug]
    assert G.report(m, inp).counts["P0"] == 0
    assert len(m.ownership.trade_coverage) == 4 and m.events_coverage is not None
    assert m.segments.state in ("ok", "one_segment", "not_disclosed", "not_read_yet") and (m.segments.periods or m.segments.note)
    lead = m.valuation.history.get(m.lens.valuation_basis)
    assert lead is not None and (lead.state == "ok" or any(g.section == "valuation" for g in m.data_gaps))
    assert m.valuation.assumes.state == "ok" or any(g.section == "assumes" for g in m.data_gaps)
    for k in m.lens.kpis:
        assert len(k.medians) == len(k.history) and all(x.state == "few" or (x.n >= 3 and x.value is not None) for x in k.medians)
        if k.status == "populated" and k.gap is None and k.history:
            assert k.history[-1].period.end >= (k.values[0].period.end or "")[:10] or k.values[0].source.kind == "page"
    if m.header.family in ("banks", "nbfc", "insurance"):
        assert m.sector_inputs is not None and m.lens.groups


def test_the_golden_set_gains_depth(goldens):
    """Page measures over the stored years, segments where stored, a bank's deposits, the NBFC's stored deal days."""
    by = {s: m for s, (_i, m) in goldens.items()}
    tcs = {k.id: k for k in by["tcs"].lens.kpis}
    # (changed on purpose, gold196: recaptured inputs 19 Dec) TCS's recapture keeps its 11-year statements (long_piece), so the page
    # measures run over every stored year (5 and 4 on the 16 Dec capture's five years)
    assert len(by["tcs"].statements.years) == 11
    assert len(tcs["ebitda"].history) == 11 and len(tcs["sales_1y"].history) == 10
    assert by["sunpharma"].segments.state == "ok" and len(by["sunpharma"].segments.periods[0].segments) == 5
    assert by["hdfcbank"].sector_inputs.amounts["deposits"][-1].value == 3327448.9
    assert by["bajfinance"].ownership.trades and sum(by["bajfinance"].ownership.trade_summary.counts.values()) == len(by["bajfinance"].ownership.trades)


def test_a_company_with_every_piece_stored_builds_a_whole_deck_at_b_or_better():
    b = serve.build("IN", "EXAMPLE", built_at="2026-12-16T00:00:00+00:00", inputs=FX.rich(), readers=MB.Readers())
    m = b.model
    assert m.valuation.history["ev_ebitda"].state == "ok" and m.valuation.assumes.state == "ok" and len(m.ownership.trades) == 7
    assert m.segments.state == "ok" and m.events_coverage.state == "ok" and m.lens.history_periods == 11
    r = run.whole(b, b.spec)
    assert r.counts["P0"] == 0, [(f.code, f.subject, f.message) for f in r.findings if f.severity == "P0"]
    assert RANK.get(r.grade, 0) >= RANK["B"], (r.grade, r.score, [(f.code, f.subject) for f in r.findings])


def test_the_deep_dive_keeps_what_it_read(monkeypatch):
    from app import main
    from app.deckkit import market as company_deck          # rm199: the candle-cache helpers moved out of company_deck.py
    got = []
    monkeypatch.setattr(kept, "keep_filings", lambda *a, **k: got.append(("filings", a[1], len(a[2] or []), a[3])))
    monkeypatch.setattr(kept, "keep_trades", lambda *a, **k: got.append(("trades", a[1], len(a[2]), a[3])))
    monkeypatch.setattr(kept, "keep_closes", lambda *a, **k: got.append(("closes", a[1], len(a[2] or []))))
    monkeypatch.setattr(company_deck, "bars_from_cache", lambda s, r: [{"t": "2026-11-28", "c": 10.0}])
    monkeypatch.setattr(company_deck, "index_from_cache", lambda r: [{"t": "2026-11-28", "c": 20.0}, {"t": "2026-11-27", "c": 19.0}])
    main._keep_reads("TCS", FX.announcements(), FX.insider_rows(), 732)
    assert got == [("filings", "TCS", 5, 732), ("trades", "TCS", 6, 365), ("closes", "TCS", 1), ("closes", "^NSEI", 2)]
    got.clear()
    from app.intel.filings import StaleRows
    main._keep_reads("TCS", None, StaleRows(FX.insider_rows(), "2026-12-01T00:00"), 732)    # a stale list is not kept as a read
    assert [g[0] for g in got] == ["filings", "closes", "closes"]
    with contextlib.suppress(Exception):
        main._keep_reads("TCS", None, None, 732)
