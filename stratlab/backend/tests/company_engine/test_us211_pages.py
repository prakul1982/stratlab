"""Lane uspage211: a US company's peers, owners, insiders' trades, cash returned and thin pages (the owner's review of twelve US decks:
no "Who owns it" and no "Who is buying and selling", Exxon "against the median of its 4 peers" on one page and no median on another, three
bars alone on a page). The filings here are made up in the shape the SEC publishes them in."""
import gzip
import json
import pathlib
from datetime import datetime, timezone

import pytest

from app.company_engine.docs import deck
from app.company_engine.figures import us_account, us_owners, us_peers, us_returns
from app.company_engine.gates import company as gate_company
from app.company_engine.model import build as model_build
from app.company_engine.model import peers as model_peers
from app.theme_engine.contracts import to_json

NOW = datetime(2026, 12, 23, tzinfo=timezone.utc)
CIK = 111
GOLDEN = pathlib.Path(__file__).resolve().parents[1] / "golden_company"


# ---------- peers: chosen by business and size ----------
def _row(sym, cap, industry="Machinery", sector="Industrial", **kw):
    return {"symbol": sym, "name": f"{sym} Works", "market_cap": cap, "industry": industry, "sector": sector, **kw}


def test_peers_come_from_the_themes_part_first_then_the_industry_each_of_its_size():
    rows = [_row("BIG", 1000), _row("L1", 900, "Software"), _row("L2", 5, "Software"), _row("I1", 700), _row("I2", 300), _row("I3", 120), _row("I4", 8),
            _row("I5", 2000), _row("FOR", 1000, foreign=True)]
    links = {"BIG": [("t", "T", "Part")], "L1": [("t", "T", "Part")], "L2": [("t", "T", "Part")], "I1": [("t", "T", "Other")]}
    got, by = us_peers.choose("BIG", rows, links)
    assert {r["symbol"] for r in got} == {"L1", "I1", "I2", "I3", "I5"} and by == "industry"      # neither the tiny one of its part nor of its industry
    assert got[0]["symbol"] == "L1"                                                             # the nearest in size leads


def test_a_company_far_larger_than_its_industry_is_set_beside_its_sectors_of_its_size():
    rows = [_row("MEGA", 4000), *[_row(f"S{i}", 10 + i) for i in range(6)], *[_row(f"T{i}", 1500 + i, f"Line {i}", f"Group {i}") for i in range(6)]]
    sectors = {"MEGA": "Tech", **{f"T{i}": "Tech" for i in range(6)}, **{f"S{i}": "Tech" for i in range(6)}}
    got, by = us_peers.choose("MEGA", rows, {}, sectors)
    assert by == "sector" and all(r["symbol"].startswith("T") for r in got)


def test_a_companys_other_share_class_is_not_its_peer_and_no_size_gives_none():
    rows = [{**_row("AA", 100), "name": "Alpha Inc Class A"}, {**_row("AB", 100), "name": "Alpha Inc Class B"}, _row("X", 90), _row("NOCAP", None)]
    assert [r["symbol"] for r in us_peers.choose("AA", rows)[0]] == ["X"]
    assert us_peers.choose("NOCAP", rows) == ([], "none")


# ---------- one rule for a peer and for a median ----------
def _facts(name, pe=20.0, **kw):
    y = ["Dec 2023", "Dec 2024", "Dec 2025"]
    return {"name": name, "currency": "USD", "industry": ["Machinery"], "price": {"market_cap": 1000.0, "pe": pe}, "years": y, **kw}


@pytest.fixture(scope="module")
def msft():
    return json.loads(gzip.open(GOLDEN / "msft" / "inputs.json.gz").read())


@pytest.fixture(scope="module")
def page_facts():
    from tools import golden
    return golden.inputs("us-software")["page_facts"]


def _with_peers(msft, page_facts, n):
    syms = [s for s in sorted(page_facts) if s != "MSFT" and (page_facts[s] or {}).get("years")][:n]
    inp = {**msft, "peers": {"members": [{"symbol": s, "name": s} for s in syms], "basis": "near:industry"}}
    return model_build.build(inp, NOW.isoformat(), model_build.Readers(peer_facts=page_facts.get))


def _text(o) -> str:
    if isinstance(o, dict):
        return " ".join(_text(v) for v in o.values())
    if isinstance(o, list):
        return " ".join(_text(v) for v in o)
    return o if isinstance(o, str) else ""


def _page(model, kind):
    return next((json.loads(json.dumps(to_json(s), default=str)) for s in deck.build(model, audience="admin").sections if s.kind == kind), None)


def test_every_listed_peer_with_figures_is_counted_and_a_median_is_of_three_or_more(msft, page_facts):
    m = _with_peers(msft, page_facts, 6)
    counted = [p for p in m.peers.members if any(f.usable() for f in p.figures.values())]
    assert m.peers.min_peers == model_peers.MIN_PEERS == 3 and len(counted) >= 3 and m.peers.enough
    for k, a in m.peers.aggregates.items():
        assert a.n >= 3 and a.n == sum(1 for p in counted if (f := p.figures.get(k)) is not None and f.usable()), k
    assert gate_company.k6(m) == []
    k, a = next(iter(m.peers.aggregates.items()))                          # the gate sees a median of fewer
    assert [f.code for f in gate_company.k6(m.model_copy(update={"peers": m.peers.model_copy(update={"aggregates": {k: a.model_copy(update={"n": 2})}})}))]


def test_with_two_peers_no_page_gives_a_median_and_the_peers_page_says_why(msft, page_facts):
    m = _with_peers(msft, page_facts, 2)
    assert not m.peers.enough and not m.peers.aggregates
    kinds = {k: _text(_page(m, k)) for k in ("findings", "peers") if _page(m, k)}
    assert not any("peer median" in t or "median of its" in t for t in kinds.values()), kinds
    if "peers" in kinds:
        assert "three are needed" in kinds["peers"]


def test_a_lender_is_not_a_peer_of_a_maker_whatever_the_list_says():
    assert model_peers.kind_of("banks") == model_peers.kind_of("nbfc") == "lender" and model_peers.kind_of("insurance") == "insurer"
    assert model_peers.kind_of("software") == model_peers.kind_of("auto") == "company" and model_peers.kind_of("software", {"bank": True}) == "lender"


# ---------- the owners' filings ----------
SCHEDULE = """<?xml version="1.0"?><edgarSubmission xmlns="http://www.sec.gov/edgar/schedule13g"><formData><coverPageHeader><issuerInfo>
<issuerCik>0000000111</issuerCik><issuerName>Acme</issuerName></issuerInfo></coverPageHeader>
<coverPageHeaderReportingPersonDetails><reportingPersonName>{name}</reportingPersonName><reportingPersonBeneficiallyOwnedAggregateNumberOfShares>{n}
</reportingPersonBeneficiallyOwnedAggregateNumberOfShares><classPercent>{pct}</classPercent><typeOfReportingPerson>IA</typeOfReportingPerson>
</coverPageHeaderReportingPersonDetails></formData></edgarSubmission>"""


def _form4(rows, planned="0", officer=True):
    tx = "".join(f"<nonDerivativeTransaction><transactionDate><value>{d}</value></transactionDate><transactionCoding><transactionCode>{c}</transactionCode>"
                 f"</transactionCoding><transactionAmounts><transactionShares><value>{n}</value></transactionShares><transactionPricePerShare><value>{p}</value>"
                 f"</transactionPricePerShare></transactionAmounts></nonDerivativeTransaction>" for d, c, n, p in rows)
    return (f"<ownershipDocument><issuer><issuerCik>0000000111</issuerCik></issuer><reportingOwner><reportingOwnerId><rptOwnerName>DOE JANE Q</rptOwnerName>"
            f"</reportingOwnerId><reportingOwnerRelationship><isOfficer>{int(officer)}</isOfficer><isDirector>1</isDirector><officerTitle>CFO</officerTitle>"
            f"</reportingOwnerRelationship></reportingOwner><aff10b5One>{planned}</aff10b5One><nonDerivativeTable>{tx}</nonDerivativeTable></ownershipDocument>")


PROXY = """<html><table><tr><td>Name and address of beneficial owner</td><td>Shares beneficially owned</td><td>Percent of class</td></tr>
<tr><td>Greater Than 5% Owners</td></tr><tr><td>Harbour Investment</td></tr><tr><td>12 Quay Street</td></tr>
<tr><td>Kirkland, WA 98033</td><td>23,689,657</td><td>8.74%</td></tr></table>
<table><tr><td>Name</td><td>Total shares beneficially owned</td><td>Percent</td></tr><tr><td>Jane Q. Doe</td><td>120,000</td><td>*</td></tr>
<tr><td>John Roe</td><td>45,500</td><td>*</td></tr><tr><td>Ann Poe</td><td>9,100</td><td>*</td></tr>
<tr><td>All directors and executive officers as a group (12 persons)</td><td>410,000</td><td>*</td></tr></table></html>"""


def test_a_stake_filed_as_a_schedule_is_read_and_another_companys_is_not():
    got = us_owners.read_schedule(SCHEDULE.format(name="Harbour Capital LLC", n="5000000", pct="7.5"), CIK)
    assert (got["holder"], got["pct"], got["shares"]) == ("Harbour Capital LLC", 7.5, 5_000_000)
    assert us_owners.read_schedule(SCHEDULE.format(name="Harbour Capital LLC", n="1", pct="7.5"), 222) is None
    assert us_owners.read_schedule("<html>an older cover</html>", CIK) is None


def test_purchases_and_sales_in_the_market_stand_apart_from_grants_options_and_tax():
    rows = us_owners.read_form4(_form4([("2026-11-03", "S", 100, 50), ("2026-11-03", "S", 300, 51), ("2026-11-03", "M", 400, 10), ("2026-11-03", "F", 90, 50),
                                        ("2026-11-04", "A", 700, 0)], planned="1"), CIK)
    by = {r["code"]: r for r in rows}
    assert by["S"]["shares"] == 400 and by["S"]["value"] == 100 * 50 + 300 * 51 and by["S"]["planned"] and by["S"]["who"] == "Jane Q Doe"
    assert all(by[c]["value"] is None and not by[c]["planned"] for c in "MFA")
    piece = {"forms": {"a": {"at": "2026-11-05", "url": "https://www.sec.gov/x", "rows": rows}}}
    trades = us_owners.trade_rows(piece)
    assert [(t["side"], t["qty"], t["planned"], t["title"]) for t in trades] == [("sold", 400, True, "CFO")]
    assert {o.kind: o.n for o in us_owners.owners(piece).others} == {"exercise": 1, "tax": 1, "grant": 1}


def test_the_proxy_statements_tables_give_the_officers_shares_and_the_holders_never_a_heading():
    got = us_owners.read_proxy(PROXY)
    assert [(a["holder"], a["pct"]) for a in got["above"]] == [("Harbour Investment", 8.74)]      # its name over its address, not "Greater Than 5% Owners"
    assert [(o["name"], o["shares"], o["under_one"]) for o in got["officers"]] == [("Jane Q. Doe", 120_000, True), ("John Roe", 45_500, True), ("Ann Poe", 9_100, True)]
    assert got["group"]["shares"] == 410_000 and got["group_n"] == 12
    assert us_owners.read_proxy("<table><tr><td>Votes</td><td>1,000</td></tr></table>") is None


def _subs(rows):
    keys = ("form", "filingDate", "accessionNumber", "primaryDocument", "reportDate", "items", "primaryDocDescription", "acceptanceDateTime")
    return {"cik": CIK, "name": "Acme", "filings": {"recent": {k: [str(r.get(k, "")) for r in rows] for k in keys}}}


@pytest.fixture()
def piece():
    docs = {}
    rows = []

    def add(form, day, acc, body, doc="primary_doc.xml"):
        rows.append({"form": form, "filingDate": day, "accessionNumber": acc, "primaryDocument": doc})
        docs[acc.replace("-", "")] = body
    add("4", "2026-11-05", "0000000900-26-000001", _form4([("2026-11-03", "S", 40_000, 50)], planned="1"))
    add("4", "2026-08-05", "0000000900-26-000002", _form4([("2026-08-03", "P", 1_000, 1500)]))
    add("SCHEDULE 13G/A", "2026-05-01", "0000000901-26-000002", SCHEDULE.format(name="Harbour Capital LLC", n="5000000", pct="7.5"))
    add("DEF 14A", "2026-04-01", "0000000111-26-000003", PROXY, "proxy.htm")
    add("SCHEDULE 13G", "2026-02-01", "0000000901-26-000001", SCHEDULE.format(name="Harbour Capital LLC", n="4000000", pct="6.0"))
    asked = []

    def read(url, limit):
        asked.append(url)
        return next(b for a, b in docs.items() if a in url)
    got = us_owners.piece_from(None, _subs(rows), read, lambda u: "", NOW)
    return {"piece": got, "asked": asked, "read": read, "subs": _subs(rows)}


def test_a_filing_read_once_is_not_read_again_and_a_moved_stake_carries_its_change(piece):
    n = len(piece["asked"])
    assert n == 5 and piece["piece"]["left"] == 0
    again = us_owners.piece_from(piece["piece"], piece["subs"], piece["read"], lambda u: "", NOW)
    assert len(piece["asked"]) == n and again["forms"] == piece["piece"]["forms"]
    named = us_owners.named(piece["piece"])
    assert [(h.holder, h.pct, h.change_pts, h.kind) for h in named] == [("Harbour Investment", 8.74, None, "Named in the proxy statement"),
                                                                        ("Harbour Capital LLC", 7.5, 1.5, "Passive stake")]
    assert not us_owners.due("X", NOW, again) and us_owners.due("X", NOW, {}) and us_owners.due("X", datetime(2027, 3, 1, tzinfo=timezone.utc), again)


# ---------- the pages ----------
def _years():
    return [{"end": f"{y}-06-30", "dividends": 10_000.0 + y, "buybacks": 15_000.0, "cfo": 60_000.0, "capex": 20_000.0, "profit": 50_000.0, "shares": 7_600.0 - 10 * (y - 2020)}
            for y in range(2020, 2027)]


@pytest.fixture()
def inputs(msft, page_facts, piece):
    syms = [s for s in sorted(page_facts) if s != "MSFT"][:6]
    return {**msft, "us_owners": piece["piece"], "filed": {**(msft.get("filed") or {}), "returns": _years()}, "as_of": "2026-12-23",
           "peers": {"members": [{"symbol": s, "name": s} for s in syms], "basis": "near:industry"}}


@pytest.fixture()
def whole(inputs, page_facts):
    return model_build.build(inputs, NOW.isoformat(), model_build.Readers(peer_facts=page_facts.get))


def test_a_us_deck_has_its_owners_insiders_and_cash_returned_in_its_own_markets_words(whole):
    own, trades, back = (_page(whole, k) for k in ("ownership", "trades", "returned"))
    assert own and trades and back
    assert "Harbour Investment" in _text(own) and "Jane Q. Doe" in _text(own) and "under one per cent" in _text(own)
    assert "under a set plan" in _text(trades).lower() and "Bought in the market" in _text(trades)
    assert "Dividends paid" in _text(back) and "Shares bought back" in _text(back) and "free cash flow" in _text(back)
    words = _text(json.loads(json.dumps(to_json(deck.build(whole, audience="admin")), default=str))).lower()
    assert not [w for w in ("promoter", "pledge", " fii", " dii", "crore", "lakh") if w in words]


def test_the_whole_deck_of_a_us_company_passes_its_gates(whole, inputs):
    from app.company_engine import serve
    from app.company_engine.gates import run as gates_run
    built = serve.Built(model=whole, report=gate_company.report(whole, inputs), model_key="k", spec=deck.build(whole, audience=""))
    # (changed on purpose, R211: this fixture holds no earnings release and no filed quarters of its industry's measures, which W8 says)
    from tests.depth210_expect import but_for
    rep = but_for(gates_run.whole(built, None))
    assert rep.grade == "A" and not rep.incomplete, rep.incomplete or [(f.code, f.message) for f in rep.findings if f.severity in ("P0", "P1")]


def test_an_indian_company_has_no_page_of_cash_returned_and_keeps_its_own_owners_page():
    inp = json.loads(gzip.open(GOLDEN / "tcs" / "inputs.json.gz").read())
    m = model_build.build(inp, NOW.isoformat(), model_build.Readers(peer_facts=lambda s: None))
    assert _page(m, "returned") is None and m.ownership.us is None
    assert "promoter" in _text(_page(m, "ownership")).lower()


def test_what_was_returned_is_set_against_free_cash_flow_and_a_missing_line_is_never_nought():
    r = us_returns.returns({"region": "US", "filed": {"returns": [{"end": "2025-12-31", "dividends": 30.0, "cfo": 100.0, "capex": 40.0, "shares": 90.0},
                                                                  {"end": "2024-12-31", "buybacks": 20.0, "cfo": 10.0, "capex": 40.0, "shares": 100.0}]}})
    a, b = r.years
    assert (a.total, a.fcf, a.of_fcf, a.dividends) == (20.0, -30.0, None, None) and (b.total, b.of_fcf, b.buybacks) == (30.0, 50.0, None)
    assert r.share_change == -10.0
    assert not us_returns.returns({"region": "IN"}).years


# ---------- thin pages ----------
def test_a_us_account_is_drawn_from_sales_to_net_profit_and_adds_up(whole):
    st, page = whole.statements, _page(whole, "business")
    i = len(st.years) - 1
    v = {k: st.lines[k][i].value for k in ("sales", "expenses", "ebitda", "dep", "after_ebitda", "profit")}
    assert abs(v["sales"] - v["expenses"] - v["ebitda"]) < 0.01 and abs(v["ebitda"] - v["dep"] - v["after_ebitda"] - v["profit"]) < 0.01
    assert "waterfall" in [b["kind"] for b in page["blocks"]] and len(page["blocks"]) >= 2


def test_a_lender_has_no_line_of_costs_before_ebitda():
    from app.company_engine.contracts import Statements
    st = Statements()
    assert us_account.derived(st, "US", True) is st and us_account.derived(st, "IN", False) is st


def test_what_the_price_assumes_has_a_low_a_middle_and_a_high_exit(whole):
    grid = next(b for b in _page(whole, "assumes")["blocks"] if b["id"] == "assumes_grid")
    exits = whole.valuation.assumes.exits
    assert grid and len(exits) >= 3
    got = sorted(f.value for p in whole.peers.members if (f := p.figures.get("pe")) is not None and f.usable())
    vals = [v.value for v in exits.values()]
    assert got[0] < min(vals) and max(vals) < got[-1]            # neither end is the one peer furthest out


def test_a_card_never_holds_one_number_across_the_page(whole):
    tiles = [b for b in _page(whole, "financials")["blocks"] if b["kind"] == "kpi_tiles"]
    assert all(len(b["meta"]["tiles"]) >= 2 for b in tiles)
