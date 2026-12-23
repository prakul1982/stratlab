"""usmeas211: a US company is read as the industry it is in, with that industry's own US measures (the owner's decks: UnitedHealth as a non-bank lender,
Apple as an appliance maker, pages of measures "not found")."""
from __future__ import annotations

import contextlib
from datetime import date, datetime, timedelta, timezone

import pytest

from app import memguard
from app.company_engine import family as F
from app.company_engine import measure_reads as MR
from app.company_engine import reads as RD
from app.company_engine import us_family as UF
from app.company_engine.docs import deck
from app.company_engine.docs.sections import lens as L
from app.company_engine.docs.sections import lenders as LD
from app.company_engine.docs.sections.base import Ctx
from app.company_engine.figures import sector as S
from app.company_engine.figures import us_lines as U
from app.company_engine.figures import us_measures as UM
from app.intel import kpi_collect as K
from app.intel import sector_metrics as SM
from app.intel import us_release as R
from app.intel import us_tables as T
from app.theme_engine.contracts import CompanyFigures
from app.theme_engine.lens import library
from tests.company_engine import fake_company as FC

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
QS = ("2025-09-30", "2025-12-31", "2026-03-31", "2026-06-30", "2026-09-30")


# ---------- which industry ----------
@pytest.mark.parametrize("sic, words, fam", [
    ("Hospital & Medical Service Plans", "", "managed_care"), ("Electronic Computers", "designs phones and computers", "tech_hardware"),
    ("National Commercial Banks", "", "banks"), ("Finance Services", "card members and merchants; charge cards", "nbfc"),
    ("Fire, Marine & Casualty Insurance", "", "insurance"), ("Life Insurance", "", "life_insurance"), ("Surety Insurance", "", "mortgage_insurance"),
    ("Insurance Agents, Brokers & Service", "", "insurance_brokers"),
    ("Pharmaceutical Preparations", "", "pharma"), ("Wholesale-Drugs, Proprietaries & Druggists' Sundries", "", "drug_distributors"),
    ("Surgical & Medical Instruments & Apparatus", "", "medtech"), ("Services-General Medical & Surgical Hospitals, NEC", "", "hospitals"),
    ("Services-Prepackaged Software", "enterprise software", "software"), ("Services-Business Services, NEC", "a global payments technology company", "payments"),
    ("Semiconductors & Related Devices", "", "semiconductors"),
    ("Railroads, Line-Haul Operating", "", "railroads"), ("Trucking (No Local)", "", "trucking"), ("Air Transportation, Scheduled", "", "airlines"),
    ("Retail-Eating  Places", "", "restaurants"), ("Retail-Variety Stores", "", "retail"), ("Hotels & Motels", "", "hotels"),
    ("Operative Builders", "", "homebuilders"), ("Real Estate Investment Trusts", "owns warehouses", "reits"),
    ("Real Estate Investment Trusts", "an owner of wireless communications towers", "tower_reits"),
    ("Petroleum Refining", "an integrated energy company", "oil_majors"), ("Petroleum Refining", "", "refiners"),
    ("Crude Petroleum & Natural Gas", "", "oil_gas"), ("Oil & Gas Field Services, NEC", "", "oil_services"), ("Natural Gas Transmission", "", "midstream"),
    ("Electric Services", "", "power"), ("Electric Services", "the largest producer of carbon-free electricity in the United States", "power_producers"),
    ("Refuse Systems", "", "waste"), ("Guided Missiles & Space Vehicles & Parts", "", "defense"), ("Aircraft", "", "defense"),
    ("Security & Commodity Brokers, Dealers, Exchanges & Services", "operates a derivatives exchange", "exchanges"),
    ("Services-Video Tape Rental", "streaming entertainment", "media"), ("Beverages", "", "fmcg"), ("Motor Vehicles & Passenger Car Bodies", "", "autos"),
])
def test_a_us_company_is_placed_by_its_sec_industry_and_its_own_words(sic, words, fam):
    got = UF.place(["Finance" if "Insur" in sic or "Medical Service" in sic else "Manufacturing", sic], words)
    assert got and got[0] == fam, got


def test_the_division_alone_places_no_us_company():
    """The cause: the industry's own line was not in the table, so the division ("Finance") made a health insurer a non-bank lender."""
    assert UF.place(["Finance", "An industry nobody has heard of"], "") is None
    got = F.pick({"region": "US", "symbol": "UNH", "page_facts": {"industry": ["Finance", "Hospital & Medical Service Plans"], "about": "A health care company."}})
    assert got.family == "managed_care" and got.evidence[0].kind == "industry"
    assert F.pick({"region": "US", "symbol": "X", "page_facts": {"industry": ["Finance", "An industry nobody has heard of"]}}).family == ""


def test_a_company_s_own_words_come_from_its_release_or_its_annual_report(monkeypatch):
    """A SEC industry of many kinds ("business services") with no stored words left Uber, Booking and Accenture among the business services."""
    about = "About Acme Holdings\nAcme Holdings is the world's leading provider of online travel and related services to consumers and local partners in many lands.\n"
    assert R.about_of("Third quarter\n" + about).startswith("Acme Holdings is the world's")
    assert R.about_of("Acme (NYSE: ACM), a global payments technology company working to connect people and firms everywhere.").startswith("a global payments")
    assert R.about_of("Acme (NYSE: ACM) today reported results for the three months ended September 30, 2026.") == ""
    assert R.about_of("About Non-GAAP financial measures\nWe use these measures in the ordinary course to look at how the business has done over time.\n") == ""
    path = ["Transportation", "Transportation Services"]
    assert UF.place(path)[0] == "logistics" and UF.undecided(path) and UF.place(path, about)[0] == "travel" and not UF.undecided(path, about)
    assert not UF.undecided(["Finance", "National Commercial Banks"])

    kept = {}
    monkeypatch.setattr(R, "stored", kept.get)
    monkeypatch.setattr(R, "save", lambda s, rec: kept.__setitem__(s, rec))
    monkeypatch.setattr(memguard, "heavy", lambda *_a, **_k: contextlib.nullcontext())
    monkeypatch.setattr(R, "newest", lambda _s, _d: {"accn": "0001", "doc": "x.htm", "at": "2026-10-13"})
    monkeypatch.setattr(R, "exhibits", lambda *_a: [("https://www.sec.gov/0", "<p>Third Quarter 2026</p>")])
    opened = []

    class Sec:
        def cik(self, _s): return 1
        def submissions(self, _c): return {"name": "Acme", "fiscalYearEnd": "1231", "cik": "1", "filings": {"recent": {"form": ["10-K"], "accessionNumber": ["k1"]}}}
        def business(self, _s): return opened.append(1) or {"text": about}
    R.run("ACM", "logistics", NOW, Sec(), ai=False, place=lambda w: (UF.place(path, w)[0], UF.undecided(path, w)))
    assert kept["ACM"]["family"] == "travel" and "online travel" in kept["ACM"]["about"] and opened == [1]             # its release says nothing of it: its 10-K does
    R.run("ACM", "logistics", NOW + timedelta(days=2), Sec(), ai=False, place=lambda w: (UF.place(path, w)[0], UF.undecided(path, w)))
    assert opened == [1] and kept["ACM"]["family"] == "travel"
    inp = {"region": "US", "symbol": "ACM", "page_facts": {"industry": path}, "kpi_collect": kept["ACM"]}
    assert F.pick(inp).family == "travel"                                                                                # the next build places it so


def test_the_us_tables_are_whole():
    assert UF.problems() == [] and library.us_problems() == []
    fams = set(library.us_data()["families"])
    named = {f for v in [*UF.data()["groups"].values(), *UF.data()["sic"].values()] for f in ([v] if isinstance(v, str) else [v.get("is"), *(v.get("or") or [])]) if f}
    assert named <= fams                                              # every family a US company can be read as has its US measures
    for fam in fams:
        words = " ".join(k["name"] for k in library.raw(fam, "US")["kpis"])
        assert not any(x in words for x in ("CASA", "NPA", "ANDA", "crore", "lakh", "₹", "RASK", "CASK")), fam
        assert library.get(fam, "US").name and "_" not in L.family_word(fam, "US")
    assert library.get("banks").kpi("casa") and library.get("banks", "US").kpi("casa") is None           # India's lens as before


# ---------- the earnings release ----------
AIR = """<p>Third Quarter 2026 results</p><p>For the September quarter, the third quarter 2026.</p>
<table><tr><td></td><td colspan=2>Three Months Ended September 30,</td><td></td></tr>
<tr><td>Consolidated operating statistics</td><td>2026</td><td>2025</td><td>Change</td></tr>
<tr><td>TRASM (cents)</td><td>25.46</td><td>24.10</td><td>6%</td></tr>
<tr><td>CASM (cents)</td><td>23.63</td><td>22.00</td><td>7%</td></tr>
<tr><td>Passenger load factor</td><td>86%</td><td>87%</td><td>(1) pt</td></tr>
<tr><td>Available seat miles (millions)</td><td>79,288</td><td>79,054</td><td>- %</td></tr></table>"""


def _read(fam, *html, filed=date(2026, 10, 13), ask=None):
    return R.read("X", fam, filed, [(f"https://www.sec.gov/{i}", h) for i, h in enumerate(html)], 12, "X Inc", ask)


def test_a_release_s_table_is_read_by_its_columns_with_its_quote_and_period():
    rec = _read("airlines", AIR)
    got = {m["key"]: m for m in rec["measures"]}
    assert (got["trasm"]["v"], got["casm"]["v"], got["load_factor_us"]["v"], got["asm_us"]["v"]) == (25.46, 23.63, 86.0, 79.288)
    m = got["trasm"]
    assert m["how"] == "table" and "25.46" in m["quote"] and m["period"] == "Quarter to Sep 2026" and m["source"]["url"].startswith("https://www.sec.gov/") and m["source"]["at"] == "2026-10-13"
    assert [p["v"] for p in rec["series"]["trasm"]] == [24.10, 25.46]
    lz = UM.with_release(CompanyFigures(symbol="X", region="US"), {"region": "US", "symbol": "X", "kpi_collect": rec}, "airlines")
    fv = lz.ops.kpis["trasm"]
    assert fv.value == 25.46 and fv.period.end == "2026-09-30" and fv.source.ref and any("as stated: " in f for f in fv.flags)


def test_a_level_is_not_what_was_added_beside_it_and_a_paragraph_is_no_heading():
    c = T.context(date(2026, 10, 29), 12, "")
    t = """<table><tr><td>(in thousands)</td><td></td><td></td><td colspan=2>Net Additions / (Losses)</td></tr>
    <tr><td></td><td>3Q26</td><td>3Q25</td><td>3Q26</td><td>3Q25</td></tr>
    <tr><td>Total Domestic Broadband Customers</td><td>28,343</td><td>28,897</td><td>(144)</td><td>(91)</td></tr></table>"""
    assert _read("telecom", t)["measures"][0]["v"] == 28.343
    long = "The numbers above reflect the current estimate given data available as of the end of the third quarter of 2026 and may be adjusted when full statements on operations are received."
    t = f"<table><tr><td colspan=3>{long}</td></tr><tr><td>Marker data</td><td>3Q26</td><td>2Q26</td></tr><tr><td>Indicative Refining Margin ($/b)</td><td>50.3</td><td>29.0</td></tr></table>"
    row = T.rows(T.parse(t)[0], c)[-1]
    assert [f.col.end for f in row.figs] == [date(2026, 9, 30), date(2026, 6, 30)]                 # each column its own quarter


def test_a_row_named_between_its_figures_is_read():
    t = """<table><tr><td>3Q26</td><td>2Q26</td><td>Refinery throughput, thousand barrels per day (kbd)</td><td>YTD 2026</td><td>YTD 2025</td></tr>
    <tr><td>1,941</td><td>1,908</td><td>United States</td><td>1,882</td><td>1,909</td></tr>
    <tr><td>3,735</td><td>3,562</td><td>Worldwide</td><td>3,598</td><td>3,952</td></tr></table>"""
    got = {m["key"]: m["v"] for m in _read("oil_majors", t)["measures"]}
    assert got["throughput_us"] == 3735.0


def test_a_sentence_is_read_for_the_company_and_the_quarter_only():
    say = lambda t, fam: {m["key"]: m["v"] for m in _read(fam, f"<p>Third Quarter 2026</p><p>{t}</p>")["measures"]}                                     # noqa: E731
    assert say("In Q3 2026, worldwide revenue was $24.4 billion, an increase of 39% compared with Q3 2025, driven by a 53% increase in volume, partially offset by a 15% "
               "decrease in realized prices.", "pharma") == {"sales_volume_pct": 53.0, "price_mix": -15.0}
    assert say("Revenue in the U.S. increased 34% to $15.1 billion in Q3 2026, driven by a 41% increase in volume.", "pharma") == {}                    # a part's
    assert say("The medical cost ratio was 88.4% for the third quarter 2026.", "managed_care")["mcr"] == 88.4
    assert "mcr" not in say("The medical cost ratio is expected to be 89.0% for the full year 2026.", "managed_care")                                      # a plan


def test_an_ai_figure_needs_its_quote_and_the_collector_s_own_caps(monkeypatch):
    text = "<p>Third Quarter 2026</p><p>Orders came to 1.21x our sales in the third quarter, a record book-to-bill.</p>"
    said = {"figures": [{"key": "book_to_bill_us", "value": "1.21", "unit": "x", "quote": "Orders came to 1.21x our sales in the third quarter, a record book-to-bill"}]}
    got = _read("defense", text, ask=lambda _s, _t: said)
    assert [(m["key"], m["v"], m["how"]) for m in got["measures"]] == [("book_to_bill_us", 1.21, "ai")]
    made_up = {"figures": [{"key": "book_to_bill_us", "value": "1.30", "unit": "x", "quote": "book-to-bill of 1.30 for the quarter"}]}
    assert _read("defense", text, ask=lambda _s, _t: made_up)["measures"] == []                       # not in the release word for word: not kept

    kept, asked = {}, []
    monkeypatch.setattr(R, "stored", kept.get)
    monkeypatch.setattr(R, "save", lambda s, rec: kept.__setitem__(s, rec))
    monkeypatch.setattr(memguard, "heavy", lambda *_a, **_k: contextlib.nullcontext())
    monkeypatch.setattr(R, "newest", lambda _s, _d: {"accn": "0001", "doc": "x.htm", "at": "2026-10-13"})
    monkeypatch.setattr(R, "exhibits", lambda *_a: [("https://www.sec.gov/0", text)])

    class Sec:
        def cik(self, _s): return 1
        def submissions(self, _c): return {"name": "X Inc", "fiscalYearEnd": "1231", "cik": "1"}

    def ask(_s, _t):
        asked.append(1)
        return said
    monkeypatch.setattr(K, "ai_left", lambda: False)                                                    # the month's cap is reached: nothing is asked
    R.run("X", "defense", NOW, Sec(), ask)
    assert not asked and kept["X"]["left"] == ["book_to_bill_us"] or not asked and "book_to_bill_us" in kept["X"]["left"]
    monkeypatch.setattr(K, "ai_left", lambda: True)
    took = []
    monkeypatch.setattr(K, "take", lambda kind, most, now=None: took.append((kind, most)) or True)
    R.run("X", "defense", NOW + timedelta(days=2), Sec(), ask)
    assert asked == [1] and took == [("click", K.CLICKS_MOST)] and kept["X"]["left"] == []             # owed, asked once, counted with the collector's
    assert R.run("X", "defense", NOW + timedelta(days=4), Sec(), ask)["outcome"] == "same" and asked == [1]


# ---------- worked out from the filed lines ----------
def _facts(**lines) -> dict:
    out = {}
    for c, (kind, by_end) in lines.items():
        rows = []
        for e, v in by_end.items():
            d = date.fromisoformat(e)
            row = {"end": e, "val": v * 1e6, "form": "10-Q", "filed": e, "accn": e}
            if kind == "q":
                row["start"] = (d - timedelta(days=90)).isoformat()
            elif kind == "y":
                row["start"], row["form"] = (d - timedelta(days=364)).isoformat(), "10-K"
            rows.append(row)
        out[c] = {"units": {"USD": rows}}
    return {"facts": {"us-gaap": out}}


def test_a_us_bank_s_measures_come_from_its_filed_quarters_with_their_arithmetic():
    q = lambda *v: ("q", dict(zip(QS, v)))                       # noqa: E731
    b = lambda *v: ("i", dict(zip(QS, v)))                       # noqa: E731
    docs = U.docs_from(_facts(InterestIncomeExpenseNet=q(23966, 24500, 25200, 26100, 27036), NoninterestIncome=q(22000, 21000, 23000, 24000, 23136),
                              NoninterestExpense=q(24000, 24500, 25000, 26000, 27295), Deposits=b(2548476, 2600000, 2650000, 2700000, 2780793),
                              Assets=b(4560205, 4600000, 4800000, 5015000, 5091545), RevenuesNetOfInterestExpense=q(45966, 45500, 48200, 50100, 50172)))
    inp = {"region": "US", "symbol": "JPM", "filed": {"docs": docs}}
    work = UM.worked(inp, "banks")
    now = {k: round(w.points[-1].value, 1) for k, w in work.items()}
    assert now["efficiency_ratio"] == 54.4 and now["deposit_growth_us"] == 9.1 and now["nii_growth_us"] == 12.8
    p = work["efficiency_ratio"].points[-1]
    assert p.end == "2026-09-30" and len(p.words) == len(p.parts) + 1
    lz, _ = S.company_lens(S.company_figures({**inp, "page_facts": {}}, "banks", ""), "banks", False, True, "US", "JPM", notes=S.us_notes(inp, "banks"))
    gone = next(k for k in lz.kpis if k.id == "allowance_ratio")
    assert gone.gap != "not_disclosed" and "not disclosed" not in str(gone.values)                    # not in what was read is not "not disclosed"


def test_borrowings_are_the_whole_of_what_is_filed_or_not_said():
    """Marriott's net debt read minus $430 million: one of its debt tags is $23 million of $16.8 billion."""
    b = lambda *v: ("i", dict(zip(QS, v)))                       # noqa: E731
    q = lambda *v: ("q", dict(zip(QS, v)))                       # noqa: E731
    sales = q(6000, 6100, 6200, 6300, 6400)
    debt = lambda **x: U.docs_from(_facts(Revenues=sales, **x))[QS[-1]]["balance"].get("debt")                                      # noqa: E731
    assert debt(LongTermDebt=b(55, 55, 23, 23, 23), LongTermDebtAndCapitalLeaseObligations=b(15000, 15100, 15200, 15900, 16434),
                LongTermDebtAndCapitalLeaseObligationsCurrent=b(400, 400, 400, 400, 409), DebtAndCapitalLeaseObligations=b(15400, 15500, 15600, 16300, 16843)) == 16843
    assert debt(ShortTermBorrowings=b(700, 700, 700, 700, 731)) is None                              # its short-term part alone is not its debt


def test_a_measure_whose_line_stopped_being_filed_is_not_the_latest_figure():
    q = lambda *v: ("q", dict(zip(QS, v)))                       # noqa: E731
    docs = U.docs_from(_facts(Revenues=q(100, 100, 100, 100, 100), GrossProfit=("q", {QS[0]: 40.0}), ResearchAndDevelopmentExpense=q(5, 5, 5, 5, 5)))
    work = UM.worked({"region": "US", "symbol": "X", "filed": {"docs": docs}}, "capital_goods")
    assert "gross_margin" not in work and work["rd_share"].points[-1].end == QS[-1]


def _insurer(**more):
    y = lambda v: ("y", {"2025-12-31": v})                      # noqa: E731
    i = lambda v: ("i", {"2025-12-31": v})                      # noqa: E731
    return _facts(Revenues=y(48000), PremiumsEarnedNet=y(44000), PolicyholderBenefitsAndClaimsIncurredNet=y(27300), DeferredPolicyAcquisitionCostAmortizationExpense=y(7300),
                  LiabilityForClaimsAndClaimsAdjustmentExpense=i(68000), **{k: (y if kind == "y" else i)(v) for k, (kind, v) in more.items()})


def test_an_insurer_s_combined_ratio_has_both_its_costs_and_property_premiums_alone():
    """Progressive's 87.4% stood beside "a family median of 77.5%": its peers were counted on what they paid to sell policies alone."""
    read = lambda f: {k: v["v"] for k, v in SM.us_figures(f).items() if k.endswith("_ratio")}            # noqa: E731
    assert read(_insurer()) == {"loss_ratio": 62.0}                                                      # its other costs not filed: no expense ratio
    assert read(_insurer(SellingGeneralAndAdministrativeExpense=("y", 6100))) == {"loss_ratio": 62.0, "expense_ratio": 30.5, "combined_ratio": 92.5}
    assert read(_insurer(OtherUnderwritingExpense=("y", 4400), SellingGeneralAndAdministrativeExpense=("y", 6100)))["expense_ratio"] == 26.6
    life = _insurer(SellingGeneralAndAdministrativeExpense=("y", 6100), LiabilityForFuturePolicyBenefits=("i", 200000))
    assert read(life) == {"loss_ratio": 62.0}                                                             # a life insurer has no combined ratio


def test_an_insurer_read_before_is_read_once_more_and_shows_no_half_ratio_meanwhile():
    old = {"family": "us", "reit_v": SM.REIT_V, "rev_v": SM.REV_V, "end": "2025-12-31", "metrics": {k: {"v": 77.5, "period": "FY", "source": "s"} for k in ("loss_ratio", "combined_ratio")}}
    assert SM.stale_for_underwriting(old) and not SM.current_piece(old)
    row: dict = {}
    SM.apply(row, old)
    assert row.get("loss_ratio") == 77.5 and "combined_ratio" not in row
    new = {**old, "ins_v": SM.INS_V}
    assert SM.current_piece(new) and not SM.stale_for_underwriting({**old, "metrics": {"sbc_share": {"v": 1}}})
    SM.apply(row, new)
    assert row["combined_ratio"] == 77.5


# ---------- the page ----------
def test_a_us_insurer_s_pages_have_us_names_and_an_indian_one_s_are_as_before():
    m = FC.cement()
    for region, fam, want in (("US", "insurance", "Underwriting"), ("US", "life_insurance", "Underwriting"), ("IN", "insurance", "Solvency and claims")):
        c = Ctx(m.model_copy(update={"header": m.header.model_copy(update={"region": region, "family": fam}), "lens": m.lens.model_copy(update={"family": fam, "pages": []})}))
        assert LD.pages_for(c) == ("insurers_solvency", "insurers_persistency") and LD.page_words(c, "insurers_solvency")[0] == want


def test_a_unit_the_name_says_is_said_once():
    assert L._label({"name": "Core FFO a share", "unit": "$ a share"}) == "Core FFO a share ($)"
    assert L._label({"name": "Revenue a customer", "unit": "₹ a month"}) == "Revenue a customer (₹ a month)"
    assert L.family_word("oil_gas") == "oil and gas"


def test_an_outlook_for_each_share_is_never_set_beside_the_whole_profit():
    from app.company_engine.figures import business as B
    r = {"metric": "profit", "low": 24.65, "high": 25.15, "unit": "million", "period": "FY25", "what": "Net earnings outlook per share for 2025"}
    assert B.per_share(r) and B._each(r, True) == "$24.65 to $25.15 a share"
    assert not B.per_share({**r, "what": "Net earnings outlook for 2025", "low": 24650.0}) and not B.per_share({**r, "unit": "%"})


# ---------- when it is read ----------
@pytest.fixture
def wired(monkeypatch):
    log = []
    monkeypatch.setenv("MEASURE_READS", "1")
    monkeypatch.setattr(U, "due", lambda s, now=None, piece=None: True)
    monkeypatch.setattr(U, "refresh", lambda s, now=None, **_k: log.append(("lines", s)) or {"read": 1})
    monkeypatch.setattr(RD, "read_filings", lambda r, s, now=None: log.append(("lines", s)) or {"read": 1})
    monkeypatch.setattr(R, "due", lambda s, fam="", now=None, rec=None: True)
    monkeypatch.setattr(R, "stored", lambda s: None)
    monkeypatch.setattr(R, "run", lambda s, fam, now=None, ai=True, **_k: log.append(("release", s, fam, ai)) or {"outcome": "read"})
    monkeypatch.setattr(MR, "within_cap", contextlib.nullcontext)
    MR.forget()
    yield log
    MR.forget()


def test_the_opened_company_is_read_first_and_a_few_of_its_peers_last_without_ai(wired, monkeypatch):
    got = MR.runners("US", "UNH")
    assert set(got) == {"measures", "peer_measures"}
    order = RD.KINDS
    assert order.index("measures") < order.index("documents") < order.index("peer_measures") == len(order) - 1 and RD.WORDS["peer_measures"]
    monkeypatch.setattr(MR, "_family", lambda r, s: ("managed_care", False))
    monkeypatch.setattr(MR, "_placer", lambda s: None)
    got["measures"]()
    assert wired == [("lines", "UNH"), ("release", "UNH", "managed_care", True)] and MR.landed_at("US", "UNH") > 0
    wired.clear()
    monkeypatch.setattr(MR, "peers_due", lambda s, now=None: [(p, "managed_care") for p in ("ELV", "CI")])
    assert MR.read_peers("UNH") == {"read": ["ELV", "CI"]}
    assert [x[-1] for x in wired if x[0] == "release"] == [False, False]


def test_peers_read_for_the_medians_are_of_the_family_and_at_most_four(wired, monkeypatch):
    from types import SimpleNamespace as NS

    from app.company_engine import inputs as I
    from app.company_engine.model import peers as P
    monkeypatch.setattr(I, "collect", lambda r, s: {"region": "US", "symbol": s, "page_facts": {"industry": ["Finance", "Hospital & Medical Service Plans"]}})
    ms = [NS(symbol=f"P{i}", family="managed_care" if i % 2 else "banks") for i in range(12)]
    monkeypatch.setattr(P, "peer_set", lambda *_a: (NS(members=ms), []))
    monkeypatch.setattr(P, "production_peer_facts", lambda _r: lambda _s: {"industry": ["Finance", "National Commercial Banks"]})
    assert MR.peers_due("UNH", NOW) == [(s, "managed_care") for s in ("P1", "P3", "P5", "P7")]
    assert MR.PEERS == 4


def test_a_family_s_median_counts_each_peer_s_own_quarters():
    rel = lambda v: {"measures": [], "series": {"mcr": [{"end": "2026-09-30", "v": v, "span": "quarter"}]}}                     # noqa: E731
    pts = [UM.points(s, {"kpi_collect": rel(v)}, "managed_care") for s, v in (("A", 88.0), ("B", 90.0), ("C", 91.0))]
    assert [p["mcr"]["2026-09"] for p in pts] == [88.0, 90.0, 91.0]


def test_the_us_deck_with_nothing_read_has_no_industry_page():
    m = FC.cement()
    us = m.model_copy(update={"header": m.header.model_copy(update={"region": "US", "family": "managed_care"}), "lens": m.lens.model_copy(update={"family": "managed_care", "kpis": []})})
    spec = deck.build(us)
    why = next(o["why"] for o in spec.omitted if o["id"] == "lens")
    assert "lens" not in [s.kind for s in spec.sections] and "medical cost ratio" in why
    assert isinstance(CompanyFigures(symbol="X", region="US"), CompanyFigures)
