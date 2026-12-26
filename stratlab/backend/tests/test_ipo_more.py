"""Release 241, picture 71: more of the offer document read by rules (ipo_more.py), on the saved pages of real red herring prospectuses
(December 2026) and a real US prospectus. Every figure below was checked by eye against the page it names."""
import gzip
import json

import pytest

from app import main  # noqa: F401  (main first: it loads the modules in the order they need)
from app import ipo_docs as D, ipo_more as M

from . import fake_ipo as F

DOCS = json.loads(gzip.open(F.DIR / "rhp_more_pages.json.gz").read())


def pages(name):
    d = DOCS[name]
    return [d["pages"].get(str(i), "") for i in range(d["count"])]


def rows(t):
    return {r["key"]: r for r in t["rows"]}


def test_the_split_of_an_offer_by_kind_of_bidder():
    s = M.offer_split(pages("conceptia"))
    r = rows(s)
    assert s["page"] == 55 and (s["before"], s["after"]) == (7040000, 9641600)
    assert {k: v.get("shares") for k, v in r.items()} == {"total": 2601600, "maker": 131200, "net": 2470400, "qib": 1228800, "anchor": 736000, "nii": 374400, "retail": 867200}
    # the parts the table prints add up to the whole, and the whole to what is new
    assert r["maker"]["shares"] + r["net"]["shares"] == r["total"]["shares"] == s["after"] - s["before"]
    assert r["qib"]["shares"] + r["nii"]["shares"] + r["retail"]["shares"] == r["net"]["shares"]


def test_a_count_the_document_leaves_open_is_left_out_and_the_share_of_the_offer_is_read_instead():
    s = M.offer_split(pages("sfil"))
    r = rows(s)
    assert (r["fresh"]["shares"], r["ofs"]["shares"], r["staff"]["shares"], r["net"]["shares"]) == (21200000, 5200000, 100000, 26300000)
    assert "after" not in s and "shares" not in r["qib"]                    # "[●] Equity Shares"
    assert (r["qib"]["pct"], r["qib"]["least"], r["retail"]["pct"], r["retail"]["least"]) == (1.0, False, 70.0, True)
    k = rows(M.offer_split(pages("kbuild")))
    assert (k["total"]["shares"], k["fresh"]["shares"], k["ofs"]["shares"]) == (9900000, 9000000, 900000)


def test_what_the_owners_paid_with_the_column_read_from_the_tables_own_heading():
    c = M.cost_paid(pages("conceptia"))
    assert c["page"] == 48 and [(r["name"], r["cost"]) for r in c["rows"]] == [("Anildas Narayanapillai Thulasidas", 2.12), ("Geetha Das", 0.04), ("Jithesh Keedathu Ayyappan Pillai", 12.5)]
    # this table prints the holding's percentage before the cost: 15.87 is a percentage, 0.34 the cost
    k = M.cost_paid(pages("kbuild"))
    assert {r["cost"] for r in k["rows"]} == {0.34, 0.35} and len(k["rows"]) == 6
    # and this one the last year's own average after it
    assert M.cost_paid(pages("carlindia"))["rows"] == [{"name": "South Asian Breweries Pte. Ltd", "shares": 576125910, "cost": 34.81}]
    t = {r["name"]: r for r in M.cost_paid(pages("transline"))["rows"]}
    assert t["RKG Enterprises Private Limited"]["cost"] == 2.49 and t["Drishti Gupta"]["cost"] == 0 and t["Rahul Jain"]["role"] == "Selling Shareholders"
    assert [r["cost"] for r in M.cost_paid(pages("sfil"))["rows"]] == [2.88, 0, 0, 2.86, 2.86]         # a table with no share counts


@pytest.mark.parametrize("name,assets,equity,cash", [
    ("conceptia", [39.58, 35.46, 26.76], [21.19, 15.37, 13.55], ([3.68, -1.86, 4.04], [-0.07, -0.65, -4.24], [-3.75, 2.96, -3.52])),
    ("kbuild", [227.49, 149.04, 125.59], [81.62, 46.07, 29.8], ([-1.6, 0.29, -9.73], [-3.47, -4.14, 0.19], [13.31, 4.5, 8.29]))])
def test_the_balance_sheet_and_the_cash_of_the_last_three_years(name, assets, equity, cash):
    p = pages(name)
    s = M.statements(p, D.financials(p))
    r = rows(s)
    assert s["years"] == ["Mar 2026", "Mar 2025", "Mar 2024"] and s["unit"] == "₹ crore"
    assert r["assets"]["values"] == assets and r["equity"]["values"] == equity
    assert tuple(r[k]["values"] for k in ("cash_ops", "cash_invest", "cash_finance")) == cash


def test_cash_lines_that_do_not_add_up_to_the_documents_own_change_are_left_out():
    keys = ("cash_ops", "cash_invest", "cash_finance", "change")
    made = [{"key": k, "values": v} for k, v in zip(keys, ([10, 5, 5], [-4, -1, -1], [-3, 0, 0], [3, 4, 4]))]
    assert M._cash_adds_up(made)
    assert not M._cash_adds_up([*made[:3], {"key": "change", "values": [9, 4, 4]}])


def test_a_dotted_date_in_a_tables_heading_names_its_years():
    # "30.06.2026 31.03.2026 31.03.2025 31.03.2024": this document gave no revenue table before
    f = D.financials(pages("conceptia"))
    assert f["page"] == 59 and f["years"] == ["Mar 2026", "Mar 2025", "Mar 2024"] and f["rows"][0]["values"] == [91.78, 62.2, 68.19]


def test_contingent_liabilities_with_the_lines_that_add_up_to_them():
    c = M.contingent(pages("transline"))
    assert (c["page"], c["amount"], c["on"]) == (72, 46.5, "30 June 2026") and [r["amount"] for r in c["rows"]] == [46.44, 0.06]
    assert M.contingent(pages("conceptia"))["amount"] == 10.79
    k = M.contingent(pages("kbuild"))                                                             # its lines run together in the text: the total only
    assert k["amount"] == 71.81 and "rows" not in k


def test_the_cases_in_both_layouts():
    c = M.cases(pages("conceptia"))
    assert c["page"] == 34 and c["rows"] == [{"who": "Company", "kind": "tax", "label": "Tax", "count": 7, "amount": 10.77}, {"who": "Promoters", "kind": "tax", "label": "Tax", "count": 1}]
    s = M.cases(pages("sfil"))["rows"]
    assert {"who": "Company", "kind": "tax", "label": "Tax", "count": 142, "amount": 10.56} in s and len(s) == 5
    k = M.cases(pages("carlindia"))["rows"]                                                       # a row a party, a column a kind; "34(1)" is 34 and a note
    assert [(r["who"], r["kind"], r.get("side"), r["count"]) for r in k][:4] == [("Company", "criminal", "by", 34), ("Company", "criminal", "against", 3), ("Company", "tax", None, 40), ("Company", "regulator", None, 13)]
    assert k[0]["amount"] == 19.6 and "amount" not in k[1]                                        # one amount for several kinds is given to none of them


def test_the_managers_and_the_registrar_with_its_contact():
    h = M.handlers(pages("carlindia"))
    assert h["managers"] == ["Kotak Mahindra Capital Company Limited", "Citigroup Global Markets India Private Limited", "J.P. Morgan India Private Limited"]
    assert h["registrar"] == "MUFG Intime India Private Limited" and h["registrar_email"] == "carlsberg.ipo@in.mpms.mufg.com"
    # a manager the rule can't name (BNP Paribas has no "Limited"): no short list is shown
    assert "managers" not in M.handlers(F.pages_of("bonfig_rhp"))


def test_the_documents_own_sentences_with_their_pages():
    got = {s["key"]: s for s in M.says(pages("kbuild"))}
    assert got["orders"]["text"] == "We have Order Book of ₹ 7,038.32 million as on October 31, 2026." and got["orders"]["page"] == 59
    assert got["staff"]["text"] == "As of October 31, 2026, we had 229 permanent employees and 209 contract labourers."
    for name in DOCS:
        for s in M.says(pages(name)):
            page = M.flat(pages(name)[s["page"] - 1]).replace(" ,", ",").replace(" .", ".").replace(" %", "%")
            assert s["text"].rstrip(".")[1:] in page, (name, s)                                   # quoted as printed, on the page it names


def test_every_risk_the_document_numbers_not_only_the_first_ones():
    # this document leaves no blank line under a risk's heading, so only 7 of its first 10 risks were read before
    r = D.risk_headings(pages("conceptia"))
    assert [(x["n"], x["page"]) for x in r] == [(1, 26), (2, 26), (3, 27), (4, 27), (6, 28), (7, 28), (8, 28), (9, 29), (10, 29)]
    assert r[0]["text"].startswith("If we fail to protect the confidentiality of our technical knowledge")
    assert all(x["text"].endswith(".") and len(x["text"]) <= 700 for x in r)


def test_a_us_prospectus_gives_its_terms_risks_years_and_sentences():
    text = D.html_text(gzip.open(F.DIR / "iambic_424b4_head.htm.gz").read())
    m = M.us_read(text)
    assert m["us"] == {"discount": 1.12, "discount_total": 10500000.0, "net_total": 139500000.0, "option": 1406250, "after": 47400796, "before": 38025796, "lockup_days": 180,
                       "underwriters": ["J.P. Morgan", "Jefferies", "BofA Securities", "Citigroup"]}
    assert len(m["risks"]) == 17 and m["risks"][0]["page"] == 5 and m["risks"][-1]["page"] == 6
    assert m["financials"] == {"page": 12, "unit": "$ million", "years": ["Dec 2025", "Dec 2024"], "rows": [
        {"key": "revenue", "label": "Revenue", "values": [9.43, 1.19]}, {"key": "operating", "label": "Operating result", "values": [-82.35, -53.88]},
        {"key": "profit", "label": "Net income (or loss)", "values": [-77.3, -47.88]}]}
    assert {s["key"]: s["text"] for s in m["says"]}["staff"] == "As of September 18, 2026, we had 171 full-time employees."


def test_the_use_of_the_money_is_never_a_line_of_the_contents():
    # two November prospectuses with their headings in capitals showed the contents' next titles as the use of the money
    front = "x\n" * 200 + "USE OF PROCEEDS\n93\nDILUTION\n97\nCAPITALIZATION\n" + "y\n" * 4000
    assert "proceeds" not in D.us_facts(front)
    assert D.us_facts(front + "USE OF PROCEEDS\nWe estimate that the net proceeds to us will be approximately $90 million.\n")["proceeds"].startswith("We estimate")


def test_one_rule_that_fails_leaves_out_its_own_fact_only(monkeypatch):
    monkeypatch.setattr(M, "cases", lambda p: 1 / 0 if False else [][1])
    got = M.read(pages("conceptia"))
    assert "cases" not in got and got["split"] and got["cost"]


def test_the_peers_ratios_with_two_revenue_columns_and_footnote_marks():
    """Carlsberg India's table has the revenue twice and "(4)" beside a return: the marks were read as the return, and two figures of the row
    were left in the peer's name (seen on its page, Dec 2026)."""
    t = D.peer_table(pages("carlindia"))
    assert t["page"] == 131 and t["price_on"] == "December 10, 2026"
    assert t["company"] == {"revenue": 8708.79, "eps": 9.28, "nav": 37.31, "ronw": 24.87}
    assert [p["name"] for p in t["peers"]] == ["United Breweries Limited", "United Spirits Limited", "Radico Khaitan Limited", "Allied Blenders and Distillers Limited"]
    assert t["peers"][0] == {"name": "United Breweries Limited", "price": 1302.1, "revenue": 17463.49, "eps": 15.63, "nav": 171.03, "pe": 83.31, "ronw": 9.14}


def test_a_us_documents_use_of_proceeds_ends_with_a_sentence():
    words = "Use of proceeds\n" + "We will use the proceeds for trials of our medicine. " * 40
    assert D.us_facts("x" * 6100 + "\n" + words)["proceeds"].endswith("medicine.")


def test_the_earnings_a_share_stop_before_the_return_on_net_worth():
    """The page for Carlsberg India showed earnings of ₹24.87 and ₹3.00 a share: the return on net worth and its weight, from the table below
    the one meant, with the same years beside it (Dec 2026). The prospectus says ₹9.28 and ₹6.75."""
    c = D.eps_rows(pages("carlindia"))
    assert c["page"] == 127 and c["rows"][0] == {"period": "March 31, 2026", "basic": 9.28, "diluted": 6.75}
    assert c["rows"][-1] == {"period": "Six months ended September 30, 2025", "basic": 5.05, "diluted": 3.54} and len(c["rows"]) == 5
    one = D.eps_rows(pages("conceptia"))                                                          # one column for both, and a part year
    assert one["rows"][0] == {"period": "March 31, 2026", "basic": 8.57, "diluted": 8.57} and one["rows"][-1]["period"] == "Period ended June 30, 2026"
    assert [r["period"] for r in D.eps_rows(pages("kbuild"))["rows"]] == ["Fiscal 2026", "Fiscal 2025", "Fiscal 2024", "Six months ended September 30, 2026"]
