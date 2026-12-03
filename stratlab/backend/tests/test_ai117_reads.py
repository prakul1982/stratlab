"""ai117 (020): an AI company read never freezes a price fact, gives no ROCE to a bank, tells a dated event only on a date its facts carry, and is
written again after new results; the price facts are filled live at render time."""
from datetime import date

from app.intel import ai as A, grounding, key_facts


def test_price_facts_are_never_frozen_in_text():
    froze = ["The stock is down 19% over the past year.", "Its 52-week range is ₹1,017.5 to ₹1,200.",
             "The 52-week low is ₹1,008.", "The one-year price change is -19.0%."]
    for s in froze:
        assert grounding.frozen_price_fact(s), s
    keep = ["Revenue grew 12% over the past year.", "Net profit rose 9% over one year.", "The price is above its 200-day average.",
            "The bank has 52-week reporting periods."]
    for s in keep:
        assert not grounding.frozen_price_fact(s), s
    out = grounding.plain_sentences("It earns interest on loans. The stock fell 19% over the past year. NIM is 3.4%.")
    assert "19%" not in out and "NIM is 3.4%" in out


def test_no_roce_for_a_bank():
    assert not grounding.plain_ok("ROCE is 8%.", lender=True) and grounding.plain_ok("ROCE is 18%.", lender=False)
    rows = [{"id": "margins", "label": "Margins and returns", "items": [{"label": "ROCE", "text": "8%"}, {"label": "ROE", "text": "15%"}]}]
    assert [i["label"] for i in key_facts.lender_labels(rows, True)[0]["items"]] == ["ROE"]
    assert len(key_facts.lender_labels(rows, False)[0]["items"]) == 2
    row = key_facts.margins_and_returns({"bank": True, "metrics": [{"title": "Returns and quality", "items": [
        {"label": "ROCE", "value": 8.0}, {"label": "ROE", "value": 15.0}]}]}, None, {})
    assert [i["label"] for i in row["items"]] == ["ROE"]


def test_event_dates_must_be_in_the_facts_or_filings():
    known = "HDFC merger effective 2023-07-01 in the filings. First traded on 1996-11-08."
    assert grounding.event_dates_checked("The merger took effect on 1 July 2023.", known)
    assert not grounding.event_dates_checked("The merger took effect on 13 July 2023.", known)
    assert not grounding.event_dates_checked("It was acquired in March 2019.", known)
    assert grounding.event_dates_checked("Results were filed on 12 July 2023.", known)           # not an event sentence
    read = {"summary": "A lender. The merger took effect on 13 July 2023. NIM is 3.4%.", "bull": ["Merged on 2 Feb 2020 with 5 lakh crore of loans."], "bear": ["Gross NPA is 1.2%."], "watch": []}
    got = A.without_unfiled_events(read, known)
    assert "13 July" not in got["summary"] and "NIM is 3.4%" in got["summary"] and got["bull"] == [] and got["bear"] == ["Gross NPA is 1.2%."]


def test_price_facts_live_at_render_time():
    bars = [{"c": 100 + i * 0.1} for i in range(260)]
    c = {"range52": {"low": 1008.0, "high": 1200.0}, "metrics": [{"title": "Per share and returns", "items": [{"label": "1Y return", "value": -13.0, "unit": "%"}]}]}
    stale = {"summary": "x", "facts": [{"id": "price", "label": "Price trend", "items": [{"label": "1-year price change", "text": "-19%"}]}]}
    out = A.with_live_price(stale, c, bars)
    assert out["price_facts"]["range_52w"] == {"low": 1008.0, "high": 1200.0} and "13" in out["price_facts"]["one_year_change"]
    assert out["facts"][0]["items"][2]["text"] != "-19%" or any("13" in i["text"] for i in out["facts"][0]["items"])
    assert A.with_live_price(stale, None) == stale


def test_read_written_before_new_results_is_written_again():
    key = ("IN", "ZZTEST", True)
    out = {"summary": "s", "generated_at": 1000.0}
    A._cache.set(A._key("company", *key), out, 60)
    assert A.get("company", key) == out
    cal = {"last": {"date": "2026-10-30"}, "next": {"date": "2026-11-05"}}
    ts = A.after_results_ts(cal, date(2026, 12, 3))
    assert ts and ts > 1000.0
    A.need_after("company", key, ts)
    assert A.get("company", key) is None and not A.peek("company", key)
    A.need_after("company", key, None)
    assert A.get("company", key) == out
    assert A.results_day({"next": {"date": "2026-12-10", "out": True}, "last": {"date": "2026-10-30"}}, date(2026, 12, 3)) == "2026-10-30"
    assert A.after_results_ts(None, date(2026, 12, 3)) is None
