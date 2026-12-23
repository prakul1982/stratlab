"""cdeck3b (company plan sections 5, 7 "X", 9.2 and 12, phase 3): the checks of the filings, their wording, the families' baselines, the
owner's holds and gate X, each on made-up companies built through the whole model (cdeck3b_fixtures.example) and hand-made pieces.

Each rule has a case where it fires and one where it does not; each X code a failing and a passing case; every template is run against the
banned-word list (the wording test)."""
import re

import pytest

from app.company_engine.contracts import ManagementChange, OwnershipQuarter, Rating, Trade
from app.company_engine.flags import holds as HO
from app.company_engine.flags import rules as R
from app.company_engine.flags import wording as W
from app.company_engine.gates import advice
from app.company_engine.gates import flags as GX
from app.company_engine.model import baselines as BL
from app.theme_engine.contracts import SourceRef
from tests.company_engine import cdeck3b_fixtures as F3

TODAY = "2026-12-15"


def flag(model, fid, baselines=None, extra=None):
    return next((f for f in R.evaluate(model, baselines, extra, TODAY) if f.id == fid), None)


# ---------- wording (plan 9.2, X3) ----------
def test_every_template_and_reading_is_clean_against_the_banned_words():
    assert W.problems() == []
    for tid, (text, _k, _f) in W.TEMPLATES.items():
        fixed = re.sub(r"\{\w+\}", "", text)
        assert advice.banned_in(fixed) == [], tid
        assert not re.search(r"\d", fixed), tid
    for rid, (one, other) in W.READINGS.items():
        assert advice.banned_in(one + " " + other) == [], rid
        assert one.startswith("This can mean") and other.startswith("It can also mean"), rid      # always two plain readings


def test_the_banned_words_are_caught_in_a_filled_template_and_a_free_label():
    assert W.banned("These suggest window dressing; avoid it")
    assert W.banned("a red flag score")
    assert not W.banned("Receivable days rose from 62 to 98 while sales growth slowed")


def test_every_check_has_a_template_readings_and_a_known_kind():
    for r in R.load()["rules"]:
        assert r["kind"] in ("measure", "event", "own", "positive") and r["id"] in W.READINGS and r["id"] in R.CHECKS
        assert r["scope"] in ("all", "extra") and r["markets"]


def test_a_template_fills_figures_as_ids_and_quotes_others_words():
    sp = W.spans("default.filed", {"date": "2025-03-05", "title": "Delay in servicing of debt"}, lambda s: {"text": "X", "ref": f"flf:{s}@default.0"})
    assert sp[1] == {"text": "X", "ref": "flf:date@default.0"} and sp[-2] == {"text": "Delay in servicing of debt", "outlet": "filing"}
    assert W.text("management_exits.change", {"role": "independent director", "move": "resigned", "date": "2025-04-12"}).startswith(
        "An independent director resigned")


# ---------- the checks, one firing and one quiet case each ----------
def test_cash_from_operations_below_half_of_profit_fires_and_a_normal_company_does_not():
    quiet = flag(F3.example(), "cfo_to_profit")
    assert quiet is not None and not R.fired(quiet)

    def low(p):
        F3.set_row(p, "cashflow", "Cash from Operating Activity +", [-5.0, 4.0, -3.0, 6.0, 5.0])
    f = flag(F3.example(low), "cfo_to_profit")
    assert R.fired(f) and f.facts[0].text_template_id == "cfo_to_profit.low"
    assert any(x.text_template_id == "cfo_to_profit.negative" for x in f.facts)
    assert f.measure.unit == "%" and f.measure.value < 50


def test_a_measure_stands_out_only_in_the_familys_far_tail_and_never_without_eight_companies():
    def low(p):
        F3.set_row(p, "cashflow", "Cash from Operating Activity +", [-5.0, 4.0, -3.0, 6.0, 5.0])
    m = F3.example(low)
    alone = flag(m, "cfo_to_profit")
    assert alone.standing == "no_comparison" and alone.industry is None and not R.stands_out(alone)
    with_fam = flag(m, "cfo_to_profit", F3.baselines("hospitals"))
    assert with_fam.standing == "below_p10" and with_fam.industry.n == 12 and R.stands_out(with_fam)
    few = flag(m, "cfo_to_profit", F3.baselines("hospitals", n=7))
    assert few.standing == "no_comparison" and few.industry is None                      # X4: under eight is no comparison
    other_period = {"families": {"hospitals": F3.family_baseline(F3.TYPICAL, end="2023-03-31", end_label="Mar 2023")}}
    assert flag(m, "cfo_to_profit", other_period).standing == "no_comparison"            # X4: the same period basis


def test_receivable_days_rising_while_sales_slow_fires_and_a_seasonal_quarter_swing_does_not():
    def rise(p):
        F3.set_row(p, "ratios_table", "Debtor Days", [40.0, 45.0, 52.0, 60.0])
        F3.set_row(p, "pl", "Sales +", [150.0, 170.0, 180.0, 185.0, 188.0])
    f = flag(F3.example(rise), "receivable_days_vs_sales")
    assert R.fired(f) and f.facts[0].slots["from_days"] == 40.0 and f.facts[0].slots["to_days"] == 60.0

    def seasonal(p):                     # a summer quarter's swing: the quarters move, the year's days do not
        p["quarters"]["rows"]["Sales +"] = [v * (1.6 if i % 4 == 1 else 0.8) for i, v in enumerate(p["quarters"]["rows"]["Sales +"])]
    g = flag(F3.example(seasonal), "receivable_days_vs_sales")
    assert g is not None and not R.fired(g)


def test_a_demerger_year_inside_the_window_is_never_measured():
    from app.company_engine.contracts import NotComparable
    m = F3.example()
    st = m.statements.model_copy(update={"not_comparable": [NotComparable(year="Mar 2024", why="demerger or merger")]})
    m2 = m.model_copy(update={"statements": st})
    ms = R.measures_of(m2)
    assert "cfo_to_profit_5y" not in ms and "other_income_share_5y" not in ms          # a blank year is a gap, never a shorter window
    assert flag(m2, "cfo_to_profit") is None


def test_other_income_and_the_tax_rate_fire_on_their_own_thresholds():
    def oi(p):
        F3.set_row(p, "pl", "Other Income +", [20.0, 22.0, 24.0, 25.0, 26.0])
    f = flag(F3.example(oi), "other_income_share")
    assert R.fired(f) and f.facts[0].text_template_id == "other_income_share.high"

    def tax(p):
        F3.set_row(p, "pl", "Tax %", [5.0, 6.0, 7.0, 25.0, 25.0])
    t = flag(F3.example(tax), "tax_rate")
    assert R.fired(t) and t.facts[0].slots["k"] == 3
    assert not R.fired(flag(F3.example(), "tax_rate"))


def test_consolidated_profit_below_the_listed_companys_own_fires_against_itself():
    def up(o):
        F3.set_row(o, "pl", "Net Profit +", [30.0, 30.0, 30.0, 30.0, 30.0])
    f = flag(F3.example(standalone_change=up), "standalone_vs_consolidated")
    assert R.fired(f) and R.stands_out(f)                                                # the company against itself: no family needed
    assert not R.fired(flag(F3.example(), "standalone_vs_consolidated"))


def test_exceptional_items_in_three_of_eight_quarters_fire_and_a_one_off_does_not():
    m = F3.example()
    qs = m.quarterly.quarters

    def with_exc(idx):
        q2 = [q.model_copy(update={"exceptional": (12.0 if i in idx else 0.0)}) for i, q in enumerate(qs)]
        return m.model_copy(update={"quarterly": m.quarterly.model_copy(update={"quarters": q2})})
    n = len(qs)
    assert R.fired(flag(with_exc({n - 1, n - 3, n - 6}), "exceptional_recurring"))
    one = flag(with_exc({n - 2}), "exceptional_recurring")
    assert one is not None and not R.fired(one) and not R.stands_out(one)


def test_a_preferential_issue_fires_dilution_and_a_qip_alone_is_listed_not_headlined():
    def ev(cat):
        def change(inp):
            inp["filings"]["red_flags"] = [{"category": cat, "at": "2026-10-01T10:00", "subject": "Allotment of securities", "url": "https://x/a1",
                                            "label": "Fund raise"}]
        return change
    pref = flag(F3.example(inputs_change=ev("preferential")), "dilution")
    assert R.event_fired(pref) and R.stands_out(pref)
    qip = flag(F3.example(inputs_change=ev("qip")), "dilution")
    assert not R.event_fired(qip) and not R.stands_out(qip)


def test_pledges_fire_on_the_share_pledged_and_on_an_invocation():
    m = F3.example()
    qs = [OwnershipQuarter(period_end=e, promoter=50.0, fii=20.0, dii=15.0, public=15.0, pledge_pct=p)
          for e, p in (("2025-09-30", 2.0), ("2025-12-31", 3.0), ("2026-03-31", 5.0), ("2026-06-30", 9.0), ("2026-09-30", 14.0))]
    m2 = m.model_copy(update={"ownership": m.ownership.model_copy(update={"quarters": qs})})
    f = flag(m2, "pledge")
    assert f.facts[0].text_template_id == "pledge.high" and f.facts[0].slots["before"] == 2.0 and f.measure.value == 14.0
    tail = flag(m2, "pledge", F3.baselines("hospitals", pledge_pct=(0.0, 0.0, 5.0)))
    assert tail.standing == "beyond_p90" and R.stands_out(tail)
    low = [q.model_copy(update={"pledge_pct": 1.0}) for q in qs]
    assert not R.fired(flag(m.model_copy(update={"ownership": m.ownership.model_copy(update={"quarters": low})}), "pledge"))
    inv = m.model_copy(update={"ownership": m.ownership.model_copy(update={"trades": [
        Trade(date="2026-05-02", kind="insider", who="Promoter One", category="promoter", side="invoked", url="https://x/p1")]})})
    g = flag(inv, "pledge")
    assert R.event_fired(g) and R.stands_out(g)


def test_promoters_stake_down_three_points_fires():
    m = F3.example()
    qs = [OwnershipQuarter(period_end=e, promoter=p, fii=20.0, dii=15.0, public=65.0 - p)
          for e, p in (("2024-09-30", 55.0), ("2025-09-30", 53.5), ("2026-09-30", 51.0))]
    f = flag(m.model_copy(update={"ownership": m.ownership.model_copy(update={"quarters": qs})}), "promoter_selling")
    assert R.fired(f) and f.measure.value == -4.0 and f.measure.unit == "pts"


def test_management_exits_count_only_named_roles_and_fire_from_two():
    m = F3.example()

    def ch(*roles):
        return m.model_copy(update={"management": m.management.model_copy(update={"changes": [
            ManagementChange(date=f"2026-0{i + 3}-10", role=r, kind="resigned", url=f"https://x/c{i}", reason_quote=("personal reasons" if i == 0 else None))
            for i, r in enumerate(roles)]})})
    one = flag(ch("CFO"), "management_exits")
    assert not R.fired(one)
    two = flag(ch("CFO", "independent director"), "management_exits")
    assert R.fired(two) and R.stands_out(two) and two.company_said.quote == "personal reasons"     # X6: the reason filed is quoted

    def unnamed(inp):
        inp["filings"]["red_flags"] = [{"category": "resign_unnamed", "at": f"2026-0{i}-10T10:00", "subject": "Resignation of Director/KMP/SMP",
                                        "url": f"https://x/u{i}"} for i in (3, 5)]
    u = flag(F3.example(inputs_change=unnamed), "management_exits")
    assert not R.fired(u) and [x.text_template_id for x in u.facts][0] == "management_exits.none"
    assert sum(1 for x in u.facts if x.text_template_id == "management_exits.unnamed") == 2


def test_rating_downgrades_fire_and_an_upgrade_is_a_positive():
    m = F3.example()
    src = SourceRef(kind="filing", ref="https://x/r1", as_of="2026-05-01")
    down = m.model_copy(update={"ratings": [Rating(date="2026-05-01", agency="CARE Ratings", instrument="bank facilities", rating="CARE BB",
                                                   action="downgrade", source_ref=src, rationale_quote="Delays in collection of receivables")]})
    f = flag(down, "rating_action")
    assert R.fired(f) and R.stands_out(f) and f.company_said.quote.startswith("Delays")
    up = m.model_copy(update={"ratings": [Rating(date="2026-05-01", agency="ICRA", rating="[ICRA]AA", action="upgrade", source_ref=src)]})
    quiet = flag(up, "rating_action")
    assert quiet is None or not R.fired(quiet)            # the rating filings not all read (coverage not_read): no claim either way
    p = flag(up, "rating_upgrade")
    assert p.direction == "positive" and R.stands_out(p)


def test_related_party_checks_read_builder_as_piece_when_given():
    m = F3.example()
    g = flag(m, "rpt_growth", extra={"rpt": F3.rpt_halves()})
    assert R.fired(g) and g.facts[0].slots["k"] == 3
    quiet = flag(m, "rpt_growth", extra={"rpt": F3.rpt_halves(total=(100.0, 100.0, 100.0, 100.0))})
    assert not R.fired(quiet)
    loans = flag(m, "rpt_loans", extra={"rpt": F3.rpt_halves()})
    assert R.fired(loans) and loans.measure.value == 20.0
    assert flag(m, "rpt_growth") is None                                                   # not stored: not run, not counted


def test_debt_repaid_and_promoter_buying_are_positives():
    def repay(p):
        F3.set_row(p, "balance", "Borrowings +", [200.0, 180.0, 120.0, 100.0])
    d = flag(F3.example(repay), "debt_repaid")
    assert d is not None and d.direction == "positive" and R.stands_out(d)
    m = F3.example()
    t = [Trade(date="2026-06-01", kind="insider", who="Promoter One", category="promoter", side="bought", value=3.0, url="https://x/b",
               mode="market"),
         Trade(date="2026-07-01", kind="insider", who="Promoter Two", category="promoter", side="sold", value=1.0, url="https://x/s",
               mode="market")]
    b = flag(m.model_copy(update={"ownership": m.ownership.model_copy(update={"trades": t})}), "promoter_buying")
    assert b is not None and b.facts[0].slots["bought"] == 3.0
    assert flag(F3.example(), "promoter_buying") is None


def test_an_approval_of_a_debt_programme_is_not_an_overlooked_positive():
    def ev(subject):
        def change(inp):
            inp["filings"]["page"] = [{"at": "2026-12-02", "name": subject, "title": subject, "url": "https://x/e1"}]
        return change
    assert flag(F3.example(inputs_change=ev("Final approval received for establishment of Medium Term Note Programme")), "approvals") is None
    assert flag(F3.example(inputs_change=ev("Receipt of USFDA approval for the Halol facility")), "approvals") is not None


def test_a_lenders_family_skips_its_checks_and_an_india_only_check_never_runs_in_the_us():
    from tests.company_engine import cdeck1a_fixtures as FX
    from app.company_engine.model import build as MB
    bank = MB.build(FX.golden("hdfcbank"), F3.BUILT_AT, MB.Readers())
    ids = {f.id for f in R.evaluate(bank)}
    assert not ids & {"cfo_to_profit", "receivable_days_vs_sales", "inventory_days_vs_sales", "cwip_stuck", "other_income_share"}
    us = MB.build(FX.golden("msft"), F3.BUILT_AT, MB.Readers())
    ids = {f.id for f in R.evaluate(us)}
    assert not ids & {"pledge", "promoter_selling", "rpt_growth", "rpt_loans", "receivable_days_vs_sales", "rating_action", "tax_rate"}


def test_a_none_filed_fact_names_only_the_days_the_stored_filings_cover():
    f = flag(F3.example(), "default")
    sl = f.facts[0].slots
    assert f.facts[0].text_template_id == "default.none" and sl["until"] == TODAY
    assert sl["since"] >= "2025-11-01"                                    # about a year of red-flag filings stored, not three years claimed


# ---------- gate X ----------
def _gensol():
    b, spec = F3.gensol_built()
    return b, spec


def test_x1_a_fact_with_no_source_is_held_and_a_sourced_one_passes():
    b, _ = _gensol()
    f = next(x for x in b.model.flags if x.id == "default")
    assert GX._x1(f) == []
    bad = f.model_copy(update={"facts": [f.facts[0].model_copy(update={"source": f.facts[0].source.model_copy(update={"ref": "", "title": ""})})]})
    assert [x.code for x in GX._x1(bad)] == ["X1"]


def test_x2_a_measure_that_does_not_reproduce_is_held():
    b, _ = _gensol()
    f = next(x for x in b.model.flags if x.id == "cfo_to_profit")
    assert GX._x2(f, b.model, None, None) == []
    bad = f.model_copy(update={"measure": f.measure.model_copy(update={"value": 99.0})})
    assert GX._x2(bad, b.model, None, None)[0].code == "X2"
    old = f.model_copy(update={"rule": f.rule.model_copy(update={"version": 0})})
    assert GX._x2(old, b.model, None, None)[0].code == "X2"


def test_x3_free_words_in_a_slot_or_a_foreign_template_are_held():
    b, _ = _gensol()
    f = next(x for x in b.model.flags if x.id == "cfo_to_profit")
    assert GX._x3(f) == []
    free = f.model_copy(update={"facts": [f.facts[0].model_copy(update={"slots": {**f.facts[0].slots, "end": "a red flag year"}})]})
    assert any(x.code == "X3" for x in GX._x3(free))
    alien = f.model_copy(update={"facts": [f.facts[0].model_copy(update={"text_template_id": "default.filed"})]})
    assert any(x.code == "X3" for x in GX._x3(alien))
    readings = f.model_copy(update={"readings": f.readings.model_copy(update={"one": "This means fraud."})})
    assert any(x.code == "X3" for x in GX._x3(readings))


def test_x4_an_industry_figure_of_too_few_companies_is_held():
    def low(p):
        F3.set_row(p, "cashflow", "Cash from Operating Activity +", [-5.0, 4.0, -3.0, 6.0, 5.0])
    m = F3.example(low)
    f = flag(m, "cfo_to_profit", F3.baselines("hospitals"))
    assert GX._x4(f) == []
    bad = f.model_copy(update={"industry": f.industry.model_copy(update={"n": 5})})
    assert GX._x4(bad)[0].code == "X4"
    assert GX._x4(f.model_copy(update={"industry": None}))[0].code == "X4"               # a standing with no industry figure


def test_x5_a_flag_over_three_years_old_is_history_not_shown():
    m = F3.example()
    src = SourceRef(kind="filing", ref="https://x/r0", as_of="2022-05-01")
    old = m.model_copy(update={"ratings": [Rating(date="2022-05-01", agency="CARE Ratings", rating="CARE BB", action="downgrade", source_ref=src)]})
    f = flag(old, "rating_action")
    assert f is None or not any(x.text_template_id.startswith("rating_action.downgrade") for x in f.facts)   # out of the look-back
    up = flag(m, "tax_rate")
    assert GX._x5(up, TODAY) == []
    shown_old = up.model_copy(update={"facts": [up.facts[0].model_copy(update={"source": up.facts[0].source.model_copy(update={"filed_at": "2021-01-01"})})],
                                      "period": up.period.model_copy(update={"end": "2021-03-31"})})
    assert any(x.code == "X5" for x in GX._x5(shown_old, TODAY))


def test_x6_a_filed_reason_not_quoted_is_a_p1():
    m = F3.example()
    m2 = m.model_copy(update={"management": m.management.model_copy(update={"changes": [
        ManagementChange(date="2026-03-10", role="CFO", kind="resigned", url="https://x/c0", reason_quote="to pursue other interests"),
        ManagementChange(date="2026-04-10", role="CS", kind="resigned", url="https://x/c1")]})})
    f = flag(m2, "management_exits")
    assert GX._x6(f, m2) == []
    bare = f.model_copy(update={"company_said": None})
    got = GX._x6(bare, m2)
    assert got and got[0].code == "X6" and got[0].severity == "P1"


def test_a_failing_flag_is_held_with_why_and_never_in_the_model():
    b, _ = _gensol()
    from app.company_engine.flags import rules as RR
    model = b.model.model_copy(update={"flags": [], "positives": []})
    orig = GX.check_flag
    try:
        GX.check_flag = lambda f, *a, **k: ([] if f.id != "default" else [GX._f("X1", "P0", "flag:default", "made to fail")])
        got = RR.apply(model)
    finally:
        GX.check_flag = orig
    assert "default" in {h.id for h in got.held} and "default" not in {f.id for f in got.model.flags}
    assert next(h for h in got.held if h.id == "default").held_why.startswith("X1")


def test_x7_x8_x9_on_the_deck():
    from app.company_engine.docs import deck
    from app.theme_engine.contracts import to_json
    b, spec = _gensol()
    js = to_json(spec)
    assert [x for x in GX.check_doc(b.model, js, b.flags) if x.severity == "P0"] == []
    sec = next(s for s in js["sections"] if s["kind"] == "flags")
    sec["headline_spans"] = [{"text": "What the filings show"}]
    assert any(x.code == "X7" for x in GX.check_doc(b.model, js))
    js2 = to_json(spec)
    sec2 = next(s for s in js2["sections"] if s["kind"] == "flags")
    sec2["blocks"][0]["title"] = "The company's red flag score"
    assert any(x.code == "X8" and x.severity == "P0" for x in GX.check_doc(b.model, js2))
    held = [next(f for f in b.model.flags if f.id == "default").model_copy(update={"state": "held"})]
    assert any(x.code == "X9" and x.severity == "P0" for x in GX.check_doc(b.model, to_json(spec), held))
    gone = b.model.model_copy(update={"flags": [f for f in b.model.flags if f.id != "default"]})
    assert any(x.code == "X9" for x in GX.check_doc(gone, to_json(spec)))                 # printed, not a flag of the model
    assert deck is not None


# ---------- the owner's holds ----------
class Settings(dict):
    def get_setting(self, k):
        return self.get(k)

    def set_setting(self, k, v):
        self[k] = v


def test_a_hold_needs_a_reason_holds_the_flag_and_is_lifted_with_a_log():
    s = Settings()
    with pytest.raises(ValueError):
        HO.put_hold("IN", "GENSOL", "pledge", "short", get_setting=s.get_setting, set_setting=s.set_setting)
    with pytest.raises(ValueError):
        HO.put_hold("IN", "GENSOL", "no_such_check", "a reason long enough", get_setting=s.get_setting, set_setting=s.set_setting)
    HO.put_hold("IN", "GENSOL", "pledge", "company disputes the invocation; checking the filing", by="owner",
                get_setting=s.get_setting, set_setting=s.set_setting)
    holds = HO.holds_for("IN", "GENSOL", get_setting=s.get_setting)
    assert holds == {"pledge": "company disputes the invocation; checking the filing"}
    b, _ = _gensol()
    got = R.apply(b.model.model_copy(update={"flags": [], "positives": []}), holds=holds)
    assert "pledge" not in {f.id for f in got.model.flags} and next(h for h in got.held if h.id == "pledge").held_why.startswith("held by the owner")
    assert got.model.header.input_hashes["flags"] != b.model.header.input_hashes["flags"]   # a hold moves the model's key
    HO.note_held("IN", "GENSOL", got.held, "k1", get_setting=s.get_setting, set_setting=s.set_setting)
    view = HO.listing(get_setting=s.get_setting)
    assert view["holds"][0]["flag_id"] == "pledge" and view["gate_held"][0]["held"][0]["id"] == "pledge"
    assert HO.lift("IN", "GENSOL", "pledge", "owner", "checked", get_setting=s.get_setting, set_setting=s.set_setting)
    assert HO.holds_for("IN", "GENSOL", get_setting=s.get_setting) == {}
    assert [x["what"] for x in HO.listing(get_setting=s.get_setting)["log"]] == ["lift", "hold"]


# ---------- the families' baselines (plan 5.2) ----------
def _pf(sym, cfo_scale):
    years = [{"year": f"Mar {y}", "sales": 100.0 + 10 * i, "profit": 10.0 + i, "cfo": (10.0 + i) * cfo_scale, "pbt": 13.0 + i, "other_income": 1.0,
              "tax_pct": 25.0, "worth": 100.0, "debt": 20.0} for i, y in enumerate(range(2022, 2027))]
    return {"symbol": sym, "industry": ["Cement & Cement Products"], "years": years, "basis": "consolidated", "unit": "₹ crore", "v": 11}


def test_a_family_baseline_needs_eight_companies_on_one_period_basis():
    per = {f"C{i}": BL.member_measures("IN", f"C{i}", _pf(f"C{i}", 0.5 + i * 0.1), family="cement") for i in range(10)}
    agg = BL.aggregate("cement", per)
    a = agg["cfo_to_profit_5y"]
    assert a["n"] == 10 and a["p10"] < a["median"] < a["p90"] and a["end_label"] == "Mar 2026"
    few = BL.aggregate("cement", dict(list(per.items())[:7]))
    assert "median" not in few["cfo_to_profit_5y"] and few["cfo_to_profit_5y"]["n"] == 7
    shifted = dict(per)
    shifted["OLD"] = {k: (v[0], "2022-03-31", "Mar 2022") for k, v in per["C0"].items()}
    assert BL.aggregate("cement", shifted)["cfo_to_profit_5y"]["n"] == 10                 # another period's company is left out


def test_a_family_is_built_from_the_index_and_the_stored_pages_without_a_source_read():
    rows = [{"symbol": f"C{i}", "industry": "Cement & Cement Products", "market_cap": 1000 - i} for i in range(9)] + \
           [{"symbol": "BANK", "industry": "Private Sector Bank", "market_cap": 5000}]
    from app.company_engine import family as FAM
    fam = FAM.by_industry(["Cement & Cement Products"])
    assert fam is not None
    got = BL.build_family("IN", fam[0], rows, read_facts=lambda s: _pf(s, 1.0))
    assert got["members"] == 9 and got["measures"]["cfo_to_profit_5y"]["median"] == 100.0


def test_the_weekly_job_builds_one_family_a_turn_oldest_first(monkeypatch):
    from datetime import datetime, timezone
    now = datetime(2026, 12, 16, tzinfo=timezone.utc)
    st = {"done": {"IN:cement": "2026-12-15T00:00", "IN:banks": "2026-11-01T00:00"}}
    assert BL.next_due(st, now, ["cement", "banks"]) == ("US", "banks")                     # never built first
    st["done"].update({"US:cement": "2026-12-15T00:00", "US:banks": "2026-12-15T00:00"})
    assert BL.next_due(st, now, ["cement", "banks"]) == ("IN", "banks")
    st["done"]["IN:banks"] = "2026-12-14T00:00"
    assert BL.next_due(st, now, ["cement", "banks"]) is None
    kept = {}
    monkeypatch.setattr(BL, "_load_state", lambda: {"done": {}})
    monkeypatch.setattr(BL, "_save_state", lambda s: kept.update(state=s))
    monkeypatch.setattr(BL, "_families", lambda _region="IN": ["cement"])          # (R211: a market's own families)
    monkeypatch.setattr(BL, "keep", lambda region, fam, entry, **k: kept.update(entry=(region, fam, entry)))
    rows = [{"symbol": f"C{i}", "industry": "Cement & Cement Products", "market_cap": 10} for i in range(8)]
    got = BL.tick(now, rows_of=lambda r: rows, read_facts=lambda s: _pf(s, 1.0))
    assert got == {"built": "IN:cement", "n": 8} and kept["entry"][1] == "cement" and "IN:cement" in kept["state"]["done"]


def test_the_company_and_its_family_are_measured_by_the_same_function():
    m = F3.example()
    own = R.measures_of(m)["cfo_to_profit_5y"]
    assert own.value == m.ratios.values["cfo_to_profit_5y"].value                           # the ratio worked out once (K4)
    assert own.end == "Mar 2026" and own.end_date == "2026-03-31"


# ---------- the owner's fixed levels (cdeck3b follow-up): above them a check stands out with no family figure ----------
def _with_pledge(m, last):
    qs = [OwnershipQuarter(period_end=e, promoter=50.0, fii=20.0, dii=15.0, public=15.0, pledge_pct=p)
          for e, p in (("2025-09-30", 40.0), ("2025-12-31", 42.0), ("2026-03-31", 44.0), ("2026-06-30", 46.0), ("2026-09-30", last))]
    return m.model_copy(update={"ownership": m.ownership.model_copy(update={"quarters": qs})})


@pytest.mark.parametrize("pct,out", [(50.0, True), (49.0, False)])
def test_a_pledge_at_the_fixed_level_stands_out_without_a_family_figure(pct, out):
    f = flag(_with_pledge(F3.example(), pct), "pledge")
    assert f.industry is None and f.standing == "no_comparison"
    assert R.stands_out(f) is out and R.absolute_fired(f) is out
    if out:
        assert f.facts[0].text_template_id == "pledge.extreme" and f.facts[0].slots["level"] == 50.0
        assert "above the fixed level of 50" in W.text(f.facts[0].text_template_id, f.facts[0].slots)
        assert GX._x2(f, _with_pledge(F3.example(), pct), None, None) == [] and GX._x3(f) == []
    else:
        assert f.facts[0].text_template_id == "pledge.high"                   # its own threshold, compared with the family only


@pytest.mark.parametrize("share,out", [(50.0, True), (49.0, False)])
def test_related_party_loans_at_the_fixed_level_stand_out_without_a_family_figure(share, out):
    f = flag(F3.example(), "rpt_loans", extra={"rpt": F3.rpt_halves(loans=share * 15.0, net_worth=1500.0)})
    assert f.measure.value == share and f.industry is None
    assert R.stands_out(f) is out
    assert (f.facts[0].text_template_id == "rpt_loans.extreme") is out
    if out:
        assert "above the fixed level of" in W.text(f.facts[0].text_template_id, f.facts[0].slots)


def test_the_fixed_levels_are_data_and_never_said_against_the_industry():
    by = R.by_id()
    assert by["pledge"]["absolute"] == {"level_pct": 50} and by["rpt_loans"]["absolute"] == {"level_pct": 50}
    assert [r["id"] for r in R.load()["rules"] if r.get("absolute")] == ["rpt_loans", "pledge"]
    for tid in W.ABSOLUTE:
        assert "industry" not in W.TEMPLATES[tid][0] and "family" not in W.TEMPLATES[tid][0]
    assert "not a comparison with the industry" in W.ABSOLUTE_WORDS
    assert {by[k]["group"] for k in ("default", "gnpa_rise", "credit_cost_rise", "stage2_rise", "solvency_fall", "persistency_fall",
                                     "sbc_share_rise")} == {"other"}
