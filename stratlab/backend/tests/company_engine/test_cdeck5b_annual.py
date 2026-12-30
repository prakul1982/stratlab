"""cdeck5b (company plan 5.1, 7 "X", 9.2, 10 and 11 phase 5): "What most investors miss" v2, the annual report.

- The extraction (flags/annual/extract.py) on a made-up annual report (cdeck5b_fixtures) with a fake AI: every fact kept carries its quote
  and its page, and a fact whose quote is not on that page word for word, whose figure is not in the quote, in its unit and the report's
  year, or that says there is none, is dropped with why; every AI call is counted in the day's budget; a part not read says why.
- The v2 checks (flags/rules.py, rules.json, wording.py): each fires on the made-up report and is quiet on a clean one; with no report read
  the v1 checks are unchanged; every annual-report fact cites its page (X1) and reproduces from the stored model (X2).
- The deck: page 19's annual-report table and cards name the page, the method page names the report, its date and the AI's read; nothing
  of it reaches a reader outside COMPANY_FLAGS_AUDIENCE."""
import json

import pytest

from app.company_engine import serve
from app.company_engine.contracts import CompanyModel
from app.company_engine.docs import deck
from app.company_engine.docs import refs as RF
from app.company_engine.docs.sections import base as DB
from app.company_engine.flags import rules as R
from app.company_engine.flags import wording as W
from app.company_engine.flags.annual import extract as E
from app.company_engine.gates import flags as GX
from app.company_engine.gates import run as GR
from app.company_engine.model import baselines as BL
from app.company_engine.model import build as MB
from app.theme_engine.contracts import to_json
from app.theme_engine.docs import spec as S
from tests.company_engine import cdeck3b_fixtures as F3
from tests.company_engine import cdeck5b_fixtures as F5

TODAY = "2026-12-15"
V2 = ("auditor_remarks", "contingent_liabilities", "capitalised_costs")


def read(replies=None, caro=F5.CARO, take_=None, located=None):
    calls = []
    rep, held, n = E.read(F5.DOC, located if located is not None else F5.located(caro), F5.fake_ask(replies, calls),
                          take_=take_ or (lambda: True), symbol="EXAMPLE")
    return rep, held, n, calls


def with_items(group: str, items: list) -> dict:
    return {**F5.GOOD, group: {"items": items}}


def kinds(rep) -> list[str]:
    return [f.kind for f in rep.facts]


@pytest.fixture(scope="module")
def example():
    return F3.example()


@pytest.fixture(scope="module")
def ar_model(example):
    return E.attach(example, F5.report())


def flag(model, fid, baselines=None):
    return next((f for f in R.evaluate(model, baselines, None, TODAY) if f.id == fid), None)


# ---------- the extraction ----------
def test_a_good_read_keeps_every_fact_with_its_quote_and_page_in_four_calls_at_most():
    rep, held, n, calls = read()
    assert held == [] and n == 4 == len(calls) <= E.MAX_CALLS
    assert {s.section: s.state for s in rep.sections} == {"auditor": "read", "contingent": "read", "capex": "read", "concentration": "read"}
    assert kinds(rep) == ["emphasis", "kam", "kam", "caro_dues", "caro_default", "caro_loans", "total", "guarantees", "dispute", "cwip_total",
                          "cwip_over_3y", "capitalised", "finance_costs", "customer"]
    pages = dict(F5.located()["auditor_report"] + F5.located()["caro_annexure"] + F5.located()["contingent_liabilities"]
                 + F5.located()["cwip_ageing"] + F5.located()["segment_information"] + [(160, F5.FINANCE)])
    for f in rep.facts:
        assert f.quote and " ".join(f.quote.split()) in " ".join(pages[f.page].split())      # the quote stands on the page it names
    tot = next(f for f in rep.facts if f.kind == "total")
    assert (tot.value, tot.unit, tot.page, tot.basis) == (245.4, "₹ crore", 180, "consolidated")
    assert rep.year_end == "2026-03-31" and rep.year_label == "Mar 2026" and rep.filed_at == "2026-07-28" and rep.hash


def test_each_call_sends_only_its_groups_located_pages_and_the_unused_sections_are_not_sent():
    _rep, _h, _n, calls = read()
    aud = next(t for _s, t in calls if "Key audit matters" in t)
    assert "=== PAGE 101 ===" in aud and "=== PAGE 106 ===" in aud and "PAGE 180" not in aud and "Related party" not in aud
    assert all("Related party disclosures" not in t for _s, t in calls)
    assert all(len(t) < E.GROUP_CHARS + 3000 for _s, t in calls)


def test_a_quote_on_another_page_or_reworded_is_dropped():
    moved = dict(F5.GOOD["auditor"]["items"][0], page=106)                  # the emphasis of matter cited on the CARO page
    rep, held, _n, _c = read(with_items("auditor", [moved]))
    assert "emphasis" not in kinds(rep) and held[0]["why"] == "its quote is not on page 106 word for word"
    elsewhere = dict(F5.GOOD["contingent"]["items"][0], page=150)          # a page of another section
    reworded = dict(F5.GOOD["contingent"]["items"][1], quote="Guarantees given to the banks on behalf of others 60.00 50.00")
    rep, held, _n, _c = read(with_items("contingent", [elsewhere, reworded]))
    assert "total" not in kinds(rep) and "guarantees" not in kinds(rep)
    assert [h["why"] for h in held] == ["page 150 is not one of the pages read", "its quote is not on page 180 word for word"]


def test_a_figure_not_in_its_quote_or_of_the_previous_year_is_dropped():
    worked = dict(F5.GOOD["contingent"]["items"][0], value="245.00")
    last_year = dict(F5.GOOD["contingent"]["items"][0], value="218.30")
    rep, held, _n, _c = read(with_items("contingent", [worked, last_year]))
    assert "total" not in kinds(rep)
    assert held[0]["why"] == "the figure is not in its quote" and "column" in held[1]["why"]


def test_an_amount_needs_its_scale_written_on_the_page():
    page = F5.CONTINGENT.replace("(All amounts in ₹ crore, unless otherwise stated)\n", "")
    loc = {**F5.located(), "contingent_liabilities": [(180, page)]}
    rep, held, _n, _c = read(located=loc)
    assert "total" not in kinds(rep) and any("written beside it" in h["why"] or "scale" in h["why"] for h in held)


def test_a_statement_that_there_is_none_is_never_read_as_one():
    clean = [{"kind": "caro_default", "value": "", "unit": "", "page": 106, "quote": "In our opinion, the Company has not defaulted in the "
              "repayment of loans or other borrowings or in the payment of interest thereon to any lender."},
             {"kind": "caro_loans", "value": "", "unit": "", "page": 106, "quote": "The Company has not granted any loans or provided any "
              "guarantee to companies, firms or other parties during the year."},
             {"kind": "modified", "value": "", "unit": "", "page": 101, "quote": "Our opinion is not modified in respect of this matter."}]
    rep, held, _n, _c = read(with_items("auditor", clean), caro=F5.CARO_CLEAN)
    assert kinds(rep) == ["total", "guarantees", "dispute", "cwip_total", "cwip_over_3y", "capitalised", "finance_costs", "customer"]
    assert [h["why"] for h in held] == ["its quote says there is none", "its quote says there is none",
                                        "it does not stand under its own heading in the auditor's report"]
    none_customer = {"kind": "customer", "value": "10", "unit": "%", "page": 200, "quote": "Revenue from one customer, a state government "
                     "health scheme, amounted to 28.5% of the Group's revenue from operations for the year ended March 31, 2026 (previous year 22.0%)."}
    rep2, held2, _n, _c = read(with_items("concentration", [none_customer]))
    assert "customer" not in kinds(rep2) and held2[0]["why"] == "the figure is not in its quote"


def test_the_cwip_ageing_figure_must_be_in_its_column_and_of_the_reports_year():
    wrong_col = dict(F5.GOOD["capex"]["items"][1], value="4.50")
    old_table = {"kind": "cwip_over_3y", "value": "9.00", "unit": "₹ crore", "page": 150, "quote": "Total 10.00 5.00 6.00 9.00 30.00"}
    rep, held, _n, _c = read(with_items("capex", [F5.GOOD["capex"]["items"][0], wrong_col, old_table]))
    assert kinds(rep).count("cwip_over_3y") == 0 and "cwip_total" in kinds(rep)
    assert held[0]["why"] == "the figure is not in its column of the ageing schedule" and "Mar 2025" in held[1]["why"]


def test_a_kind_or_page_the_group_was_not_asked_for_is_dropped():
    rep, held, _n, _c = read(with_items("concentration", [{"kind": "total", "value": "245.40", "unit": "₹ crore", "page": 180,
                                                             "quote": "Total 245.40 218.30"},
                                                            dict(F5.GOOD["concentration"]["items"][0], page=999)]))
    assert "customer" not in kinds(rep) and kinds(rep).count("total") == 1
    assert "not a kind" in held[0]["why"] and "not one of the pages read" in held[1]["why"]


def test_a_section_not_located_is_not_found_and_costs_no_call():
    loc = {k: v for k, v in F5.located().items() if k != "segment_information"}
    rep, _h, n, calls = read(located=loc)
    sec = next(s for s in rep.sections if s.section == "concentration")
    assert (sec.state, sec.code) == ("not_found", "not_found") and n == 3 == len(calls) and "not found" in sec.why


def test_the_days_budget_stops_the_calls_and_the_rest_says_why():
    left = [2]

    def take_():
        left[0] -= 1
        return left[0] >= 0
    rep, _h, n, calls = read(take_=take_)
    st = {s.section: (s.state, s.code) for s in rep.sections}
    assert n == 2 == len(calls)
    assert st == {"auditor": ("read", ""), "contingent": ("read", ""), "capex": ("not_read", "budget"), "concentration": ("not_read", "budget")}
    assert "used up" in next(s.why for s in rep.sections if s.section == "capex")
    assert not any(f.check in ("capitalised_costs", "cwip_stuck", "concentration") for f in rep.facts)       # never guessed


def test_a_failed_or_unreadable_reply_is_not_read_with_why():
    rep, _h, n, _c = read({**F5.GOOD, "auditor": RuntimeError("down"), "contingent": "not json at all"})
    st = {s.section: (s.state, s.code) for s in rep.sections}
    assert st["auditor"] == ("not_read", "ai") and st["contingent"] == ("not_read", "reply") and n == 4
    assert not any(f.check in ("auditor_remarks", "contingent_liabilities") for f in rep.facts)


def test_the_day_budget_is_counted_in_one_settings_row_under_the_cap(monkeypatch):
    rows = {}

    class FakeDb:
        @staticmethod
        def get_setting(k):
            return rows.get(k)

        @staticmethod
        def set_setting(k, v):
            rows[k] = v
    monkeypatch.setattr(E, "_db", lambda: FakeDb)
    monkeypatch.setenv("ANNUAL_READS_PER_DAY", "3")
    assert E.per_day() == 3
    assert [E.take() for _ in range(4)] == [True, True, True, False]
    assert E.status()["used"] == 3 and json.loads(rows[E.DAY_KEY]) == {E._day(): 3}
    monkeypatch.setenv("ANNUAL_READS_PER_DAY", "nonsense")
    assert E.per_day() == E.PER_DAY


def test_a_run_keeps_the_read_and_reads_again_only_what_the_budget_left(monkeypatch):
    kept = {}
    get = lambda r, s: kept.get((r, s))                       # noqa: E731
    put = lambda r, s, v: kept.__setitem__((r, s), json.loads(json.dumps(v))) or True     # noqa: E731
    left = [1]

    def take_():
        left[0] -= 1
        return left[0] >= 0
    first = E.run("IN", "EXAMPLE", F5.DOC, F5.located(), F5.fake_ask(), take_=take_, get=get, put=put)
    assert first["calls"] == 1 and E.due("IN", "EXAMPLE", F5.DOC, get)
    rep = E.stored("IN", "EXAMPLE", get)
    assert [s.state for s in rep.sections] == ["read", "not_read", "not_read", "not_read"]
    calls = []
    again = E.run("IN", "EXAMPLE", F5.DOC, F5.located(), F5.fake_ask(None, calls), take_=lambda: True, get=get, put=put)
    assert again["calls"] == 3 == len(calls) and all("Key audit matters" not in t for _s, t in calls)     # the auditor's part is not asked again
    rep = E.stored("IN", "EXAMPLE", get)
    assert [s.state for s in rep.sections] == ["read"] * 4 and len(rep.facts) == 14 and not E.due("IN", "EXAMPLE", F5.DOC, get)
    assert E.run("IN", "EXAMPLE", F5.DOC, F5.located(), F5.fake_ask(), take_=lambda: True, get=get, put=put)["why"] == "already read"
    newer = {**F5.DOC, "url": "https://nsearchives.nseindia.com/annual_reports/AR_EXAMPLE_2027.pdf", "filed_at": "2027-07-30"}
    assert E.due("IN", "EXAMPLE", newer, get)                  # a new year's report is read whole
    assert not E.due("US", "MSFT", F5.DOC, get) and E.run("US", "MSFT", F5.DOC, {})["calls"] == 0


def test_the_reports_year_is_the_march_before_it_was_filed():
    assert E.year_end_of({"filed_at": "2026-07-28"}).isoformat() == "2026-03-31"
    assert E.year_end_of({"filed_at": "2027-02-10"}).isoformat() == "2026-03-31"
    assert E.year_end_of({"filed_at": "2026-07-28", "year_end": "2025-12-31"}).isoformat() == "2025-12-31"
    assert E.read({**F5.DOC, "url": ""}, F5.located(), F5.fake_ask(), take_=lambda: True)[0] is None


def test_the_finders_section_names_fall_in_their_groups():
    assert [E.group_of(n) for n in ("key_audit_matters", "caro_annexure", "contingent_liabilities", "cwip_ageing", "borrowing_costs_capitalised",
                                    "segment_information", "related_parties", "exceptional_items")] == \
        ["auditor", "auditor", "contingent", "capex", "capex", "concentration", None, None]


# ---------- the checks ----------
def test_with_no_annual_report_the_v2_checks_do_not_run_and_v1_is_unchanged(example):
    flags = R.evaluate(example, None, None, TODAY)
    assert not any(f.id in V2 for f in flags)
    cw = next(f for f in flags if f.id == "cwip_stuck")
    assert [fa.text_template_id for fa in cw.facts] == ["cwip_stuck.share"] and cw.measure.key == "cwip_share"
    assert E.attach(example, None) is example


def test_the_auditors_remarks_fire_as_a_filed_event_with_their_pages(ar_model):
    f = flag(ar_model, "auditor_remarks")
    assert R.stands_out(f) and f.measure is None and f.period.label == "Mar 2026"
    tids = [fa.text_template_id for fa in f.facts]
    assert tids[:2] == ["auditor_remarks.emphasis", "auditor_remarks.caro_default"] and tids.count("auditor_remarks.kam") == 2
    for fa in f.facts:
        assert fa.source.kind == "annual_report" and fa.source.page in (101, 106) and fa.source.ref.startswith("https://")
        assert fa.slots["page"] == fa.source.page and fa.slots["quote"]
    assert "page 101" in W.text(f.facts[0].text_template_id, f.facts[0].slots)


def test_a_clean_auditors_report_says_it_was_read_and_stands_out_for_nothing(example):
    clean = {**F5.GOOD, "auditor": {"items": [F5.GOOD["auditor"]["items"][1]]}}
    m = E.attach(example, F5.report(clean, F5.CARO_CLEAN))
    f = flag(m, "auditor_remarks")
    assert [fa.text_template_id for fa in f.facts] == ["auditor_remarks.read", "auditor_remarks.kam"] and not R.stands_out(f)
    assert f.facts[0].slots["page"] == 101


def test_contingent_liabilities_against_net_worth_and_the_family(ar_model):
    f = flag(ar_model, "contingent_liabilities")
    assert f.measure.value == 40.23 and f.facts[0].text_template_id == "contingent_liabilities.high" and f.facts[0].slots["page"] == 180
    assert f.standing == "no_comparison" and not R.stands_out(f)               # no family figure: listed, never headlined
    base = {"families": {"hospitals": F3.family_baseline({"contingent_share_of_net_worth": (12.0, 3.0, 30.0)})}}
    g = flag(ar_model, "contingent_liabilities", base)
    assert g.standing == "beyond_p90" and R.stands_out(g) and g.industry.n == 12
    small = F5.CONTINGENT.replace("Total 245.40 218.30", "Total 45.40 18.30")
    q = E.attach(ar_model, E.read(F5.DOC, {**F5.located(), "contingent_liabilities": [(180, small)]},
                                  F5.fake_ask(with_items("contingent", [{"kind": "total", "value": "45.40", "unit": "₹ crore", "page": 180,
                                                                          "quote": "Total 45.40 18.30"}])), take_=lambda: True)[0])
    h = flag(q, "contingent_liabilities")
    assert h.measure.value == 7.44 and h.facts[0].text_template_id == "contingent_liabilities.share" and not R.fired(h)


def test_borrowing_costs_capitalised_against_those_charged_to_profit(ar_model, example):
    f = flag(ar_model, "capitalised_costs")
    assert f.measure.value == 44.44 and R.fired(f) and [fa.text_template_id for fa in f.facts] == ["capitalised_costs.high", "capitalised_costs.finance"]
    only_cap = with_items("capex", [F5.GOOD["capex"]["items"][2]])
    m = E.attach(example, F5.report(only_cap))
    g = flag(m, "capitalised_costs")                    # no finance cost read: the statements' interest of the same year and basis
    assert g.measure.value == round(3.2 / (3.2 + 4.0) * 100, 2) and g.facts[1].text_template_id == "capitalised_costs.expensed"
    assert g.facts[1].source.kind == "statement"


def test_cwip_stuck_reads_the_ageing_schedule_where_the_report_is_read(ar_model):
    f = flag(ar_model, "cwip_stuck")
    assert f.measure.key == "cwip_over_3y_share" and f.measure.value == 40.0 and f.rule.version == 2
    assert [fa.text_template_id for fa in f.facts] == ["cwip_stuck.aged", "cwip_stuck.share"] and R.fired(f)
    base = {"families": {"hospitals": F3.family_baseline({"cwip_over_3y_share": (5.0, 0.0, 20.0), "cwip_share": (90.0, 80.0, 99.0)})}}
    assert flag(ar_model, "cwip_stuck", base).standing == "beyond_p90"            # compared on the ageing measure, not the v1 share


def test_concentration_takes_the_reports_stated_share(ar_model):
    f = flag(ar_model, "concentration")
    assert f.measure.value == 28.5 and f.facts[0].text_template_id == "concentration.annual" and R.stands_out(f)
    assert f.facts[0].source.page == 200


def test_lenders_and_insurers_do_not_run_the_guarantee_and_borrowing_checks(ar_model):
    bank = ar_model.model_copy(update={"header": ar_model.header.model_copy(update={"family": "banks"})})
    ids = {f.id for f in R.evaluate(bank, None, None, TODAY)}
    assert "contingent_liabilities" not in ids and "capitalised_costs" not in ids and "auditor_remarks" in ids


def test_every_v2_fact_cites_its_page_passes_gate_x_and_reproduces_from_the_stored_model(ar_model):
    ap = R.apply(ar_model, None, None, None, TODAY)
    assert ap.held == []
    stored = CompanyModel.model_validate(json.loads(json.dumps(to_json(ap.model))))
    assert stored.annual_report is not None
    for f in stored.flags:
        assert GX.check_flag(f, stored, None, TODAY) == [], f.id
        for fa in f.facts:
            if fa.source.kind == "annual_report":
                assert fa.source.page and fa.slots.get("page") == fa.source.page
    f = next(x for x in stored.flags if x.id == "auditor_remarks")
    no_page = f.model_copy(update={"facts": [f.facts[0].model_copy(update={"source": f.facts[0].source.model_copy(update={"page": None})})]})
    assert "an annual report's fact with no page" in GX._x1(no_page)[0].message
    gone = stored.model_copy(update={"annual_report": None})
    assert GX._x2(f, gone, None, TODAY)[0].message == "the model no longer gives this check"


def test_the_v2_templates_and_readings_are_clean():
    assert W.problems() == []
    for rid in V2:
        one, other = W.READINGS[rid]
        assert one.startswith("This can mean") and other.startswith("It can also mean")
    for tid in W.TEMPLATES:
        if tid.split(".")[0] in V2 or tid in ("cwip_stuck.aged", "cwip_stuck.ageing", "concentration.annual"):
            kinds_ = W.TEMPLATES[tid][1]
            assert "page" in kinds_ or tid == "capitalised_costs.expensed", tid      # an annual-report fact names its page


def test_the_family_baselines_add_the_annual_report_measures():
    def pf(sym):
        years = [{"year": f"Mar {y}", "sales": 100.0, "profit": 10.0, "cfo": 10.0, "pbt": 13.0, "other_income": 1.0, "tax_pct": 25.0,
                  "worth": 100.0, "debt": 20.0} for y in range(2022, 2027)]
        return {"symbol": sym, "industry": ["Cement & Cement Products"], "years": years, "basis": "consolidated", "unit": "₹ crore", "v": 11}
    per = {}
    for i in range(9):
        page = F5.CONTINGENT.replace("Total 245.40 218.30", f"Total {10 + i * 5}.00 9.00")
        rep = E.read(F5.DOC, {"contingent_liabilities": [(180, page)]},
                     F5.fake_ask({"contingent": {"items": [{"kind": "total", "value": f"{10 + i * 5}.00", "unit": "₹ crore", "page": 180,
                                                            "quote": f"Total {10 + i * 5}.00 9.00"}]}}), take_=lambda: True)[0]
        per[f"C{i}"] = BL.member_measures("IN", f"C{i}", pf(f"C{i}"), family="cement", annual=rep)
    assert per["C0"]["contingent_share_of_net_worth"][0] == 10.0
    agg = BL.aggregate("cement", per)["contingent_share_of_net_worth"]
    assert agg["n"] == 9 and agg["median"] == 30.0 and agg["end_label"] == "Mar 2026"
    assert "contingent_share_of_net_worth" not in BL.member_measures("IN", "X", pf("X"), family="cement")


# ---------- the deck ----------
@pytest.fixture(scope="module")
def built():
    from app.company_engine.figures import keep
    from tests.company_engine import cdeck1a_fixtures as FX1
    page, other = FX1.screener_page(), FX1.screener_page(scale=0.5, basis="standalone")
    piece = keep.piece_of(page, "IN", "EXAMPLE", other, kept_at="2026-12-10T10:00+00:00")
    inp = FX1.capture(long_piece=piece, industry=("Healthcare Services", "Hospital"))
    with_ar = serve.build("IN", "EXAMPLE", built_at=F3.BUILT_AT, inputs=inp, readers=MB.Readers(), annual=F5.report())
    without = serve.build("IN", "EXAMPLE", built_at=F3.BUILT_AT, inputs=inp, readers=MB.Readers())
    return with_ar, without


def test_a_build_puts_the_read_on_the_model_and_a_new_read_is_a_new_model_key(built):
    with_ar, without = built
    assert with_ar.model.annual_report is not None and without.model.annual_report is None
    assert "annual_report" in with_ar.model.header.input_hashes and with_ar.model_key != without.model_key
    assert {f.id for f in with_ar.model.flags} - {f.id for f in without.model.flags} == set(V2) | {"concentration"}   # its v1 had no stated share


def test_page_19_lists_every_annual_report_fact_with_its_page_and_its_words(built, monkeypatch):
    monkeypatch.delenv("COMPANY_FLAGS_AUDIENCE", raising=False)
    m = built[0].model
    spec = deck.build(m, audience="admin")
    sec = next(s for s in spec.sections if s.kind == "flags")
    rows = [r for b in sec.blocks if b.id.startswith("flags_annual") for r in b.rows]
    n_ar = sum(1 for f in m.flags for fa in f.facts if fa.source.kind == "annual_report")
    assert len(rows) == n_ar
    for r in rows:
        assert r["cells"]["page"]["ref"].startswith("flf:page@") and RF.usable(m, r["cells"]["page"]["ref"])
        assert r["cells"]["words"]["outlet"] == "filing" and "#page=" in r["cells"]["words"]["url"]
    assert rows[0]["cells"]["what"]["text"] == "An emphasis of matter"                  # what stands out first
    cards = next(b for b in sec.blocks if b.id == "flags_out")
    assert "page" in S.joined_text(cards.meta["items"][0]["text"])
    assert S.c1(spec, m, RF) == []


def test_the_method_page_names_the_report_its_date_and_the_ais_read_for_the_flags_reader_only(built, monkeypatch):
    monkeypatch.delenv("COMPANY_FLAGS_AUDIENCE", raising=False)
    m = built[0].model

    def method_rows(a):
        sp = deck.build(m, audience=a)
        meth = next(s for s in sp.sections if s.kind == "method")
        return {r["key"]: r["cells"] for b in meth.blocks if b.kind == "table" for r in b.rows}
    adm = method_rows("admin")
    words = "".join(c["text"] for c in adm["annual_report"]["text"])
    assert "year to Mar 2026" in words and "Annual Report 2025-26" in words and "Jul 2026" in words and "AI read" in words
    # (changed on purpose, 30 Dec 2026, ov252: this model stores no description, so none of its lines says that AI wrote one: `ai_use` says what was read)
    said = DB.ai_use(m)
    assert not m.business.summary and "wrote the description" not in said and said.startswith("How AI was used")
    assert "the page it names" in adm["ai"]["text"]["text"] and adm["ai"]["text"]["text"].startswith(said)
    pub = method_rows("")
    assert "annual_report" not in pub and pub["ai"]["text"]["text"] == said
    assert "flags" not in [s.kind for s in deck.build(m, audience="pro").sections]


def test_a_part_of_the_report_not_read_is_named_on_the_method_page(example, monkeypatch):
    monkeypatch.delenv("COMPANY_FLAGS_AUDIENCE", raising=False)
    left = [1]

    def take_():
        left[0] -= 1
        return left[0] >= 0
    rep = E.read(F5.DOC, F5.located(), F5.fake_ask(), take_=take_)[0]
    m = R.apply(E.attach(example, rep), None, None, None, TODAY).model
    sp = deck.build(m, audience="admin")
    meth = next(s for s in sp.sections if s.kind == "method")
    gaps = {r["key"]: r["cells"]["what"]["text"] for b in meth.blocks if b.kind == "table" for r in b.rows if r["key"].startswith("annual:")}
    assert set(gaps) == {"annual:contingent", "annual:capex", "annual:concentration"}
    assert "used up" in gaps["annual:capex"] and not any(ch.isdigit() for t in gaps.values() for ch in t)


def test_the_admin_deck_with_the_report_grades_as_without_it_and_the_served_deck_is_unchanged(built, monkeypatch):
    monkeypatch.delenv("COMPANY_FLAGS_AUDIENCE", raising=False)
    with_ar, without = built
    a = GR.whole(with_ar, deck.build(with_ar.model, audience="admin"))
    b = GR.whole(without, deck.build(without.model, audience="admin"))
    assert not [f for f in a.findings if f.severity == "P0"] and a.grade == b.grade
    pub_a = deck.build(with_ar.model, audience="")
    pub_b = deck.build(without.model, audience="")
    assert [s.kind for s in pub_a.sections] == [s.kind for s in pub_b.sections]
    assert GR.whole(with_ar, pub_a).grade == GR.whole(without, pub_b).grade


def test_the_cover_keeps_its_ai_line_and_the_method_page_says_the_annual_read(built, monkeypatch):
    monkeypatch.delenv("COMPANY_FLAGS_AUDIENCE", raising=False)
    sp = deck.build(built[0].model, audience="admin")
    cover = next(s for s in sp.sections if s.kind == "cover")
    ai = next(r["cells"]["text"]["text"] for b in cover.blocks if b.kind == "table" for r in b.rows if r["key"] == "ai")
    assert ai == DB.ai_use(built[0].model) and "annual report" not in ai and "wrote the description" not in ai          # (30 Dec 2026, ov252: no description is stored)
    # a longer cover line would move the paginator (cdeck3b); the method page carries it


GOLDEN_AR = ("hdfcbank", "hdfclife", "ultracemco", "tcs", "itc", "gensoleng")


@pytest.mark.parametrize("slug", GOLDEN_AR)
def test_golden_companies_with_a_read_annual_report_draw_with_no_p0_grade_b_and_every_v2_fact_on_its_page(slug, monkeypatch):
    """The made-up report put on golden companies of six families (bank, insurer, cement, IT, conglomerate, the Gensol recall): the
    admin deck draws with zero P0 and grade B or better, and every annual-report fact it prints names its page (the frozen goldens
    themselves have no report read and keep their grades: test_cdeck3b_golden)."""
    from tests.company_engine import cdeck1a_fixtures as FX
    monkeypatch.delenv("COMPANY_FLAGS_AUDIENCE", raising=False)
    c = FX.companies()[slug]
    b = serve.build(c["region"], c["symbol"], built_at=F3.BUILT_AT, inputs=FX.golden(slug), readers=MB.Readers(), annual=F5.report())
    assert b.flags == []                          # nothing held by gate X
    spec = deck.build(b.model, audience="admin")
    rep = GR.whole(b, spec)
    assert not [f for f in rep.findings if f.severity == "P0"] and rep.grade in ("A", "B"), (rep.grade, rep.score)
    v2 = [f for f in b.model.flags if any(fa.source.kind == "annual_report" for fa in f.facts)]
    assert {f.id for f in v2} >= {"auditor_remarks", "concentration"}
    lender = c.get("family") in ("banks", "nbfc", "insurance")
    assert ("contingent_liabilities" in {f.id for f in v2}) is not lender
    sec = next(s for s in spec.sections if s.kind == "flags")
    rows = [r for bl in sec.blocks if bl.id.startswith("flags_annual") for r in bl.rows]
    assert len(rows) == sum(1 for f in v2 for fa in f.facts if fa.source.kind == "annual_report")
    assert all(RF.usable(b.model, r["cells"]["page"]["ref"]) for r in rows)


# ---------- through builder A's finder (merged lane-cdeck5a): its fake annual report, located by rules, then read ----------
def _acme():
    from app.company_engine.flags.annual import finder
    from tests import fake_annual_report as FA
    pages = FA.pages_of(FA.troubled())
    value = finder.locate([(i + 1, t) for i, t in enumerate(pages)], {"url": "https://nsearchives.nseindia.com/corporate/ACME_AR_2026.pdf",
                                                                     "title": "Annual Report 2025-26", "filed_at": "2026-08-20"},
                          "IN", "ACME", "2026-12-01")
    return pages, value


ACME = {
    "auditor": ["modified|The Company has not recognised interest of Rs 42.10 crore on its overdue loans from banks for the year ended",
                "going_concern|We draw attention to Note 41 which indicates that the Company's current liabilities exceeded its current assets",
                "emphasis|We draw attention to Note 38(b) regarding a demand of Rs 128.40 crore from the tax authorities, which the Company has contested.",
                "kam|1. Recoverability of trade receivables from a state utility of Rs 640.20 crore",
                "caro_loans|(iii) During the year the Company has granted unsecured loans of Rs 85.00 crore to Acme Holdings Private Limited",
                "caro_dues|Income-tax Act, 1961 Income tax 128.40 Commissioner of Income Tax (Appeals)|128.40|Rs crore",
                "caro_default|The Company has defaulted in the repayment of loans and borrowings to banks of Rs 210.00 crore|210.00|Rs crore"],
    "contingent": ["dispute|(a) Claims against the Group not acknowledged as debts 260.30 230.15|260.30|Rs crore",
                   "dispute|(b) Income tax demands under appeal 140.40 52.00|140.40|Rs crore"],
    "capex": ["cwip_total|Projects in progress 40.10 35.60 60.30 769.00 905.00|905.00|Rs crore",
              "cwip_over_3y|Projects in progress 40.10 35.60 60.30 769.00 905.00|769.00|Rs crore",
              "capitalised|(b) Borrowing costs capitalised during the year amounted to Rs 36.75 crore (previous year Rs 31.20 crore).|36.75|Rs crore"],
    "concentration": ["customer|Revenue from one customer, a state utility, amounted to Rs 1,108.95 crore, 46% of the Company's revenue|46|%"],
}


def _acme_ask(pages):
    """The AI, faked on the Acme report: each group's items with the page their quote is on (as a good read returns them)."""
    def page_of(q):
        flat = " ".join(q.split())
        return next(i + 1 for i, t in enumerate(pages) if flat in " ".join(t.split()))

    def ask(system, text):
        g = ("auditor" if "- kam:" in text else "contingent" if "- total:" in text else "capex" if "- capitalised:" in text else "concentration")
        items = []
        for row in ACME[g]:
            kind, quote, *rest = row.split("|")
            items.append({"kind": kind, "quote": quote, "page": page_of(quote), "value": rest[0] if rest else "", "unit": rest[1] if rest else ""})
        return json.dumps({"items": items})
    return ask


def test_builder_as_located_report_is_read_with_its_pages_and_bases():
    pages, value = _acme()
    # first as a report whose statements print no unit line (the finder keeps one for Acme since cdeck5a's follow-up: set aside here)
    value = {k: v for k, v in value.items() if k not in ("units", "units_at")}
    doc, located, basis_of = E.from_finder(value)
    assert doc["year_end"] == "2026-03-31" and next(iter(located)).startswith("modified_opinion")
    rep, held, n = E.read(doc, located, _acme_ask(pages), take_=lambda: True, symbol="ACME", basis_of=basis_of)
    got = {f.kind for f in rep.facts}
    assert got == {"modified", "going_concern", "emphasis", "kam", "caro_loans", "caro_dues", "caro_default", "cwip_total", "cwip_over_3y",
                   "capitalised", "customer"} and n == 4
    assert [h["why"] for h in held] == ["its unit (crore) is not written beside it"] * 2       # the note's page names no unit
    assert {f.basis for f in rep.facts if f.check == "auditor_remarks"} == {"standalone"}
    cw = next(f for f in rep.facts if f.kind == "cwip_over_3y")
    assert cw.value == 769.0 and pages[cw.page - 1].count("769.00") == 1
    value["units"] = {"consolidated": "(Rs in crore)", "standalone": "(Rs in crore)"}          # the statements' unit line, where kept
    doc, located, basis_of = E.from_finder(value)
    rep2, held2, _n = E.read(doc, located, _acme_ask(pages), take_=lambda: True, symbol="ACME", basis_of=basis_of)
    assert held2 == [] and [f.value for f in rep2.facts if f.kind == "dispute"] == [260.3, 140.4]


def test_builder_as_report_through_the_checks(example):
    pages, value = _acme()
    doc, located, basis_of = E.from_finder({**value, "units": {"consolidated": "(Rs in crore)", "standalone": "(Rs in crore)"}})
    rep = E.read(doc, located, _acme_ask(pages), take_=lambda: True, symbol="ACME", basis_of=basis_of)[0]
    m = E.attach(example, rep)
    au = flag(m, "auditor_remarks")
    assert [fa.text_template_id for fa in au.facts][:4] == ["auditor_remarks.modified", "auditor_remarks.going_concern",
                                                            "auditor_remarks.emphasis", "auditor_remarks.caro_default"]
    cg = flag(m, "contingent_liabilities")                # no total stated: its claims listed, never added up
    assert cg.measure is None and [fa.text_template_id for fa in cg.facts] == ["contingent_liabilities.dispute"] * 2
    cw = flag(m, "cwip_stuck")
    assert cw.measure.value == round(769 / 905 * 100, 2) and cw.facts[0].text_template_id == "cwip_stuck.aged"
    cap = flag(m, "capitalised_costs")                    # a standalone note, and no standalone interest stored: the amount alone
    assert [fa.text_template_id for fa in cap.facts] == ["capitalised_costs.amount"] and cap.measure is None
    assert flag(m, "concentration").measure.value == 46.0
    ap = R.apply(m, None, None, None, TODAY)
    assert ap.held == []


def test_the_idle_turn_reads_one_located_company_and_not_again(monkeypatch):
    rows, kept = {}, {}

    class FakeDb:
        @staticmethod
        def get_setting(k):
            return rows.get(k)

        @staticmethod
        def set_setting(k, v):
            rows[k] = v
    monkeypatch.setattr(E, "_db", lambda: FakeDb)
    import app.leader as leader
    monkeypatch.setattr(leader, "leading", lambda: True)
    pages, value = _acme()
    state = {"co": {"ACME": {"url": value["doc"]["url"], "status": "located", "looked": "2026-12-01T00:00"},
                    "GONE": {"url": "x", "status": "none", "looked": "2026-12-02T00:00"}}}
    get = lambda r, s: kept.get((r, s))                       # noqa: E731
    put = lambda r, s, v: kept.__setitem__((r, s), json.loads(json.dumps(v))) or True     # noqa: E731
    from datetime import datetime, timezone
    now = datetime(2026, 12, 16, 6, tzinfo=timezone.utc)
    got = E.tick(now, _acme_ask(pages), state, lambda s: value, get=get, put=put)
    assert got["annual_read"] == "ACME" and got["calls"] == 4 and got["facts"] >= 10
    assert E.used(now) == 4 and E.stored("IN", "ACME", get).facts
    assert E.tick(now, _acme_ask(pages), state, lambda s: value, get=get, put=put) == {}         # read: nothing left to do
    monkeypatch.setenv("ANNUAL_READS_PER_DAY", "4")
    assert not E.tick_due(now)
