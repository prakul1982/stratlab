"""Release 242: official rates read every day are proposed to the owner and used only at the press of "Use this"; an unchanged quarter
moves its dates on alone; the typed value comes back at once, and wins again when a release changes it."""
from datetime import date, datetime, timezone

import pytest

from app import db, fixed_income as F, money_networth as N, owner_rates as O, rules, rules_watch as W
from app.engine import costs as C
from tests import world
from tests.fake_db import headers

NOW, TODAY = datetime(2027, 1, 4, 3, 0, tzinfo=timezone.utc), date(2027, 1, 4)
LABELS = (("Savings Account", "posb"), ("1 Year Time Deposit", "td1"), ("2 Year Time Deposit", "td2"), ("3 Year Time Deposit", "td3"), ("5 Year Time Deposit", "td5"),
          ("5 Year Recurring Deposit", "rd5"), ("5 Year Senior Citizens Savings Scheme", "scss"), ("5 Year Monthly Income Account", "mis"),
          ("5 Year National Savings Certificate", "nsc"), ("Public Provident Fund", "ppf"), ("Sukanya Samriddhi Account Scheme", "ssy"), ("Kisan Vikas Patra", "kvp"))
RATES = {"posb": 4.0, "td1": 6.9, "td2": 7.0, "td3": 7.1, "td5": 7.5, "rd5": 6.7, "mis": 7.4, "scss": 8.2, "nsc": 7.7, "kvp": 7.5, "ppf": 7.1, "ssy": 8.2}


def page(*quarters, skip=None):
    """The National Savings Institute's page as it is laid out: years across, a value a quarter so far, the older tables under it."""
    qs = [{**RATES, **q} for q in quarters]
    rows = "".join(f"<tr><td>{label}</td>" + "".join(f"<td>{q[k]}{' (will mature in 115 months)' if k == 'kvp' else ''}</td>" for q in qs[: len(qs) - (skip == k)]) + "</tr>"
                   for label, k in LABELS)
    old = "".join(f"<tr><td>{label}</td><td>5.5</td></tr>" for label, _ in LABELS)
    return ("<h1>Scheme Wise Interest Rate</h1><p>w.e.f. 1 <sup>st</sup> April 2025 onwards</p><table><tr><td>2025- 2026</td><td>2026- 2027</td></tr><tr>"
            + "".join(f"<td>{q}</td>" for _ in (1, 2) for q in ("April-June", "July-Sep", "Oct-Dec", "Jan-Mar")) + f"</tr>{rows}</table><p>w.e.f. 1 st April 2022 onwards</p><table>{old}</table>")


@pytest.fixture
def w(monkeypatch):
    built = world.build(monkeypatch)
    O.reset()
    yield built
    O.reset()
    built["close"]()


class Fetch:
    def __init__(self, **answers):
        self.answers = answers

    def get(self, src, today):
        if src["id"] in self.answers:
            return self.answers[src["id"]]
        raise RuntimeError("not read in this test")


def source(id):
    return next(s for s in W.state()["sources"] if s["id"] == id)


# ---------- reading ----------
def test_the_table_says_its_newest_quarter_for_every_scheme():
    v = O.read_small_savings(W._text(page(*[{}] * 7)))
    assert (v["year"], v["quarter"]) == (2026, 4) and v["rates"] == RATES and v["kvp_months"] == 115
    v = O.read_small_savings(W._text(page(*[{}] * 7, {"nsc": 7.5})))
    assert (v["year"], v["quarter"]) == (2027, 1) and v["rates"]["nsc"] == 7.5 and v["before"]["nsc"] == 7.7
    assert (lambda x: (x["year"], x["quarter"]))(O.read_small_savings(W._text(page({})))) == (2025, 2)
    for bad in (page(*[{}] * 7, skip="scss"), "<p>The site is under maintenance</p>", page(*[{"mis": 1.1}] * 7)):
        with pytest.raises(ValueError):
            O.read_small_savings(W._text(bad))


def test_the_bond_keeps_its_half_years_rate():
    read = lambda y, q, nsc, before: {"year": y, "quarter": q, "rates": {**RATES, "nsc": nsc}, "before": {**RATES, "nsc": before}, "kvp_months": 115}  # noqa: E731
    v = O.next_small(read(2027, 1, 7.5, 7.7))
    assert v["frb_nsc"] == 7.5 and v["frb"] == ["2027-01-01", "2027-06-30"]                  # reset on 1 January
    assert O.next_small(read(2027, 2, 7.2, 7.5))["frb_nsc"] == 7.5                            # April's NSC rate doesn't move it
    assert O.next_small(read(2026, 4, 7.0, 7.7))["frb_nsc"] == F.FRB_NSC


def test_the_epf_rate_needs_three_outlets_and_a_declared_year():
    h = lambda t, s: {"headline": t, "source": s}  # noqa: E731
    say = [h("EPFO fixes 8.5% interest rate on EPF for 2026-27", s) for s in ("A", "B")]
    assert O.read_epf(say + [h("EPF rate for 2026-27 may rise to 8.5%", "C"), h("EPFO likely to declare 8.5% for 2026-27", "D")]) == {}
    assert O.read_epf(say + [h("PF interest rate: CBT recommends 8.5 per cent for FY 2026-27", "C"), h("EPFO retains 8.25% for 2025-26", "A")]) == {"rate": 8.5, "fy": 2026}
    with pytest.raises(ValueError):
        O.read_epf([])
    with pytest.raises(ValueError):
        O.read_epf([h(f"EPF rate for 2026-27 is {r}%", s) for r in (8.5, 8.3) for s in "ABC"])


def test_finras_schedule_is_the_typed_one_and_each_year_has_its_fee():
    cells = " ".join(f"${a:.6f} per share (up to ${b:.2f} max per trade)" for a, b in (C.us_finra(date(y, 6, 1)) for y in range(2026, 2032)))
    text = f"Trading Activity Fee Security Type 2026 2027 2028 2029 2030 2031 Covered Equity Security {cells} Options $0.00329 per contract"
    got = O.read_finra(text)
    assert got["2026"] == got["2027"] == got["2028"] == [0.000195, 9.79] and got["2029"] == [0.000232, 11.61]
    assert all(got[y] == v for y, v in W._expected_finra(TODAY).items())
    assert C.us_finra(date(2028, 12, 31)) == (0.000195, 9.79) and C.us_finra(date(2029, 1, 1)) == (0.000232, 11.61) and C.us_finra(date(2040, 1, 1))[1] == 12.5


def test_the_lists_of_circulars_keep_what_moves_a_rule():
    tax = ('<div class="up-date"> 28-Sep-2026</div></div><div><p>CBDT extends the due date for furnishing the audit report to 21 October 2026. '
           '<a href="https://x.gov.in/c7.pdf###">Click here</a></p></div><div class="up-date"> 16-Dec-2026</div></div><p>CBDT has notified Forms 173C.</p>')
    got = W.read_tax_news(tax)
    assert [(e["date"], e["url"]) for e in got] == [("28-Sep-2026", "https://x.gov.in/c7.pdf")] and got[0]["subject"].startswith("CBDT extends the due date")
    row = '<tr><td>Dec 09, 2026</td> <td><a href="https://s/{0}" class="p"> {0}</a></tr>'
    assert [e["subject"] for e in W.read_sebi(row.format("Review of the closing auction session") + row.format("Common Advertisement Code"))] == ["Review of the closing auction session"]
    item = "<item><title>{}</title><link>https://b/1.pdf</link><pubDate>Thu, 24 Dec 2026 17:55:13 GMT</pubDate></item>"
    bse = item.format("Quantity Freeze Limit for SENSEX contracts") + item.format("Mock trading: revised trading hours") + item.format("CHANGES IN PRICE BAND")
    assert [(e["date"], e["subject"]) for e in W.read_bse(bse)] == [("24 Dec 2026", "Quantity Freeze Limit for SENSEX contracts")]
    for read in (W.read_tax_news, W.read_sebi, W.read_bse):
        with pytest.raises(ValueError):                    # a page with no entry at all is a page that changed, not "nothing new"
            read("<html>sign in</html>")


# ---------- proposed, used, gone back ----------
def test_a_quarter_with_every_rate_unchanged_moves_its_dates_alone_and_mails_nobody(w):
    assert W.run(Fetch(small_savings=page(*[{}] * 8)), TODAY, NOW) == []
    assert F.SMALL_SAVINGS["quarter"] == "January to March 2027" and F.SMALL_SAVINGS["to"] == "2027-03-31" and F.FRB_PERIOD == ("2027-01-01", "2027-06-30")
    assert {r[0]: r[2] for r in F.SMALL_SAVINGS["rows"]} == RATES and "January-March 2027" in N.PPF_RATE_NOTE
    s = source("small_savings")
    assert s["in_use"]["auto"] and not s["pending"]
    # 1 January's small-savings day no longer asks for a review
    due = {a["area"]: a for a in rules.review_status(TODAY, {a: "2026-12-20" for a in rules.AREAS})}
    assert not due["interest_rates"]["due"] and not due["trading_costs"]["due"] and not due["market_rules"]["due"]          # (Release 266: the lots are the contract list's, read each day)


def test_changed_rates_wait_for_the_owner_and_go_back(w):
    c, admin = w["client"], headers("admin-token")
    got = Fetch(small_savings=page(*[{}] * 7, {"ppf": 7.0, "nsc": 7.5, "ssy": 8.0}))
    lines = W.run(got, TODAY, NOW)
    assert len(lines) == 1 and "PPF 7," in lines[0] and "press Use this" in lines[0]
    assert N.PPF_RATE == 7.1 and F.SMALL_SAVINGS["quarter"] == "October to December 2026"          # nothing changed by itself
    assert W.run(got, TODAY, NOW) == []                                                            # and mailed once
    assert c.post("/admin/rules/watch/small_savings/use", headers=headers("pro-token")).status_code == 403
    r = c.post("/admin/rules/watch/small_savings/use", headers=admin)
    assert r.status_code == 200, r.text
    assert N.PPF_RATE == 7.0 and "January-March 2027" in N.PPF_RATE_NOTE and F.FRB_NSC == 7.5
    rates = c.get("/money/rates", headers=headers("pro-token")).json()
    assert rates["bonds"][0]["rate"] == 7.85 and rates["small_savings"]["quarter"] == "January to March 2027"
    s = next(x for x in r.json()["watch"]["sources"] if x["id"] == "small_savings")
    assert not s["pending"] and s["in_use"]["was"].startswith("October to December 2026")
    assert W.run(got, TODAY, NOW) == [] and c.post("/admin/rules/watch/small_savings/use", headers=admin).status_code == 404
    assert c.post("/admin/rules/watch/small_savings/back", headers=admin).status_code == 200
    assert N.PPF_RATE == 7.1 and F.SMALL_SAVINGS["quarter"] == "October to December 2026" and F.SMALL_SAVINGS["notified"] == "2026-09-30"
    assert c.post("/admin/rules/watch/small_savings/back", headers=admin).status_code == 404


def test_a_stored_rate_comes_back_after_a_restart_until_a_release_types_a_newer_one(w, monkeypatch):
    O.use("epf", {"rate": 8.5, "fy": 2026}, by="owner")
    assert N.EPF_RATE == 8.5 and N.EPF_RATE_NOTE == "8.5%, the EPF rate declared for FY 2026-27"
    O.reset()                                                       # a restart: the typed values, then the stored ones
    assert N.EPF_RATE == 8.25
    assert O.apply_stored() == ["epf"] and N.EPF_RATE == 8.5
    O.reset()
    monkeypatch.setattr(N, "EPF_RATE", 8.4)
    monkeypatch.setattr(N, "EPF_RATE_NOTE", "8.4%, the EPF rate declared for FY 2027-28")
    assert O.apply_stored() == [] and N.EPF_RATE == 8.4 and O.in_use() == {}


def test_a_first_day_still_ahead_is_waited_for_and_a_wrong_value_never_used(w):
    O.use("sec_fee", {"rate": 25.0}, frm="2099-01-01")
    assert round(C.US_SEC_FEE * 1e6, 2) == 20.6
    assert O.apply_stored(date(2099, 1, 1)) == ["sec_fee"] and round(C.US_SEC_FEE * 1e6, 2) == 25.0
    assert O.go_back("sec_fee") and round(C.US_SEC_FEE * 1e6, 2) == 20.6
    for k, v in (("epf", {"rate": 82.5, "fy": 2026}), ("epf", {"rate": 8.5}), ("sec_fee", {"rate": -1}), ("small_savings", {"rates": {"ppf": 7}}), ("nse_lots", {"NIFTY": 75})):
        with pytest.raises(ValueError):
            O.use(k, v)
    assert db.json_value(db.get_setting(O.KEY), {}) == {}


def test_a_backtest_worker_is_sent_the_fee_in_use(w):
    assert O.fees() == {}
    O.use("sec_fee", {"rate": 30.0})
    sent = O.fees()
    C.US_SEC_FEE = 0.0000206                                       # another process: only the typed one
    O.put_fees(sent)
    assert C.order_costs("us", "sell", 1, 1_000_000, 0)["sec"] == pytest.approx(30.0)
    O.put_fees({})


def test_a_source_that_only_the_code_can_change_offers_no_use(w):
    W.run(Fetch(nse_lots="U,SYMBOL,OCT\nX,NIFTY,65\n"), TODAY, NOW)
    lines = W.run(Fetch(nse_lots="U,SYMBOL,OCT\nX,NIFTY,75\n"), TODAY, NOW)
    assert "Use this" not in lines[0] and not source("nse_lots")["pending"]["use"]
    assert w["client"].post("/admin/rules/watch/nse_lots/use", headers=headers("admin-token")).status_code == 404
