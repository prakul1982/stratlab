"""Release 236: a theme's median is the group's, not a few small companies' (the live Defence theme led with "median order book ₹1,724 crore
(of the 3 capital goods that disclose it)" without Bharat Electronics' ₹68,717 crore and Hindustan Aeronautics' ₹2,54,538 crore, which both
say on their results calls and nowhere the collector looked). The calls' words below are the filed transcripts' own."""
import json
from datetime import date

from app.intel import kpi_collect as C
from app.theme_engine.contracts import FigureValue
from app.theme_engine.model import aggregates as A

HAL = ("Coming to order book. The order book of the company further improved to INR2,54,538 crores\n against the previous year order book "
       "position of INR1,89,302 crores as on 1st April 2025, and we expect this to grow.\n")
BEL = ("The earnings per share has\n increased to INR3.54 up to Q2 as compared to INR3.09. The order\n book position as on 01/10/2026 is "
       "INR68,717 crores, and orders\n received up to the date are as follows.\n")


CALL = BEL + "Moderator: The first question is from the line of an analyst. Your order book is INR48,000 crores, sir.\n"


def item():
    return next(i for i in C.items_for("capital_goods") if i.key == "orders_held")


def check(text, quote, value, period, filed):
    return C.check_figure(item(), {"key": "orders_held", "value": value, "unit": "INR crores", "period": period, "quote": quote}, text,
                          C.compact(text), filed)


def test_an_order_book_said_on_a_call_is_read_with_the_currency_against_the_number_and_the_words_over_two_lines():
    got, why = check(HAL, "The order book of the company further improved to INR2,54,538 crores", "2,54,538", "Mar 2026", date(2026, 5, 22))
    assert why == "" and got["v"] == 254538 and got["end"] == "2026-03-31"
    for period in ("Sep 2026", "1 October 2026", "Q2 FY27"):
        got, why = check(BEL, "book position as on 01/10/2026 is INR68,717 crores", "68,717", period, date(2026, 11, 6))
        assert why == "" and got["v"] == 68717 and got["end"] == "2026-09-30", (period, why)
    assert "68,717" in C.excerpts("x " * 30000 + BEL, (item(),), False)            # the passage reaches the reader, line break and all


def test_the_first_of_a_month_is_the_close_of_the_month_before():
    assert C.labels("as on 1st April 2025")[0][:2] == (date(2025, 3, 31), "point")
    assert C.labels("01.01.2026")[0][0] == date(2025, 12, 31) and C.labels("31 March 2026")[0][0] == date(2026, 3, 31)


def test_an_analyst_s_question_is_never_the_company_s_figure():
    t = "Is the order book now INR48,000 crores? Where did you get that number?\n"
    got, why = check(t, "Is the order book now INR48,000 crores?", "48,000", "Mar 2026", date(2026, 5, 22))
    assert got is None and "question" in why
    assert check(t, "Is the order book now INR48,000 crores", "48,000", "Mar 2026", date(2026, 5, 22))[0] is None


def test_a_company_with_no_presentation_is_read_from_its_results_call_and_a_yearly_speaker_from_its_last_year(monkeypatch):
    from app import deepdive
    asked = []

    class Feed:
        def announcements(self, symbol, days):
            asked.append((symbol, days))
            call = {"subject": "Analysts/Institutional Investor Meet/Con. Call Updates", "text": "Transcript of the conference call",
                    "url": f"https://x/{symbol}_Transcript.pdf", "category": "meet"}
            deck = {"subject": "Investor Presentation", "text": "Investor Presentation", "url": f"https://x/{symbol}_deck.pdf", "category": "presentation"}
            return {"ONCALL": [{**call, "at": "2026-11-06T15:00"}], "YEARLY": [{**call, "at": "2026-05-22T11:00"}] if days >= 365 else [],
                    "DECK": [{**call, "at": "2026-11-06T15:00"}, {**deck, "at": "2026-11-04T15:00"}]}[symbol]
    monkeypatch.setattr(deepdive, "readable", lambda api, docs, n, problems: [(docs[0], CALL)] if docs else [])
    C.setup(feed=lambda: Feed(), docs=lambda: object())
    try:
        day = date(2026, 12, 25)
        doc, text = C.from_exchange("ONCALL", day, [])
        assert doc["kind"] == "transcript" and "68,717" in text and "48,000" not in text           # the company's opening, never an analyst's words
        assert C.from_exchange("YEARLY", day, [])[0]["filed_at"] == "2026-05-22"
        assert C.from_exchange("DECK", day, [])[0]["kind"] == "presentation"              # a presentation, where there is one, comes first
        assert [d for s, d in asked if s == "DECK"] == [C.DOC_DAYS]                        # and costs no second look
    finally:
        C.setup()


def test_a_call_whose_questions_cannot_be_told_from_its_opening_gives_nothing():
    assert C.opening_remarks("The order book is INR900 crores. Thank you.") == ""


def test_a_few_small_companies_are_no_median_of_the_group():
    sizes = {"BIG": 60000, "MID": 25000, **{f"S{i}": 500 for i in range(8)}}
    assert A.speaks_for_few({"S1", "S2", "S3"}, sizes, sizes)                             # three of ten, 1.7% of the revenue
    assert not A.speaks_for_few({"BIG", "S1", "S2"}, sizes, sizes)                       # three of ten, most of the revenue
    assert not A.speaks_for_few({f"S{i}" for i in range(5)}, sizes, sizes)                # half the companies
    assert not A.speaks_for_few({"S1", "S2", "S3"}, sizes, {})                           # sizes unknown: judged by count alone, as before


def _theme(orders: dict):
    """The golden Defence theme with an order book for the companies named."""
    from tests.theme_engine import r2b_fixtures as F
    from tests.theme_engine.test_r3b_lens_docs import _rebuild
    model, about = F.golden("defence")
    figs = {}
    for s, mc in model.companies.items():
        f = mc.figures
        if f is not None:
            kpis = {k: v for k, v in f.ops.kpis.items() if k != "orders_held"}
            if s in orders:
                from app.theme_engine.contracts import Period
                kpis["orders_held"] = FigureValue(key="orders_held", value=orders[s], unit="₹ crore",
                                                  period=Period(end="2026-09-30", label="Sep 2026"))
            figs[s] = f.model_copy(update={"ops": f.ops.model_copy(update={"kpis": kpis})})
    return _rebuild(model, figs=figs), about


def test_the_group_s_order_book_is_led_with_only_when_enough_of_the_group_is_in_it_on_every_surface():
    from app.theme_engine.docs import refs
    from app.theme_engine.docs import workbook as W
    from tests.theme_engine.test_r3b_lens_docs import three
    base, _ = _theme({})
    group = {x.symbol for x in base.aggregates["family:capital_goods:orders_held:median"].excluded}
    by = sorted((s for s in group if (v := refs.company_figure(base, s, "revenue")) and v.value),
                key=lambda s: refs.company_figure(base, s, "revenue").value)
    ref = "family:capital_goods:orders_held:median"
    small, about = _theme({s: 1000.0 + i for i, s in enumerate(by[:3])})
    a = small.aggregates[ref]
    assert a.n == 3 and refs.thin(small, a) and refs.display(small, ref) == "few" and not refs.usable(small, ref)
    for kind, d in three(small, about).items():
        raw = json.dumps([s.model_dump() for s in d.sections if s.id in ("sector_lens", "numbers")], default=str)
        assert "1,001" not in raw, kind
        assert "Median Order book" not in raw
    big, about = _theme({s: 50000.0 + i for i, s in enumerate(by[-3:])})
    assert not refs.thin(big, big.aggregates[ref]) and refs.usable(big, ref)
    k = {"ref": ref}                                                                       # the workbook's live formula asks the same rule
    assert W._Builder(small, date(2026, 12, 25)).enough(k) * 2 >= a.of > 6 and W._Builder(big, date(2026, 12, 25)).enough(k) == W.MIN_N
    from app.company_engine.figures.sector import medians
    hist = [FigureValue(key="x", value=1, period=big.companies[by[-1]].figures.ops.kpis["orders_held"].period)]
    peers = {"BIG": {}, "MID": {}, **{f"S{i}": ({"2026-09": 5.0} if i < 3 else {}) for i in range(8)}}
    sizes = {"BIG": 60000, "MID": 25000, **{f"S{i}": 500 for i in range(8)}}
    assert medians(hist, peers, sizes)[0].state == "few" and medians(hist, peers)[0].state == "ok"
