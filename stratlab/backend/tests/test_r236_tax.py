"""Release 236, the tax side of the scoring round (25 Dec 2026): each finding fixed as one rule for every page, file and year.
- a year with nothing entered is never "nothing due" or "nothing left to pay"; it says what to add (money_routes._nothing_entered)
- every step that makes the tax has its line, so it can be followed by hand (tax_total, tax_tryout._working)
- an income-tax form is named as it is for the year (tax_forms), on every page and file
- a company's line says what it does, not whose group it is in (theme_base.one_line)
- a button's words say whether it asks for sign-in, the same everywhere on a page (stock_pages)"""
import io
import re
from datetime import date
from pathlib import Path

import pytest

from app import guest_try, money_advance_tax as adv, money_itr, money_us_tax, stock_pages, tax_forms, tax_tryout, what_it_does
from tests import world

APP = Path(__file__).parents[1] / "app"
PRO = world.headers("pro-token")
TODAY = date(2026, 12, 25)


@pytest.fixture
def w(monkeypatch):
    built = world.build(monkeypatch)
    from app import money_routes
    monkeypatch.setattr(money_routes, "today", lambda: TODAY)
    yield built
    built["close"]()


# ---------- a year with nothing entered ----------
def test_an_empty_year_says_what_to_add_and_never_that_nothing_is_due(w):
    c = w["client"]
    d = c.get("/money/advance-tax", headers=PRO).json()
    assert d["empty"] is True and d["payable"] is None
    assert d["standing"]["status"] == "empty" and "Add your salary and other income" in d["standing"]["steps"][0]
    assert "nothing left to pay" not in str(d).lower()
    kinds = {x.get("kind") for x in _calendar(c)}
    assert "advance_none" not in kinds, "the plain dates stand; none says 'none due'"


def test_the_same_year_with_an_income_is_worked_out(w):
    c = w["client"]
    r = c.put("/tax/inputs", headers=PRO, json={"fy": 2026, "other": 2500000, "salary": 2500000})
    assert r.status_code == 200, r.text
    d = c.get("/money/advance-tax", headers=PRO).json()
    assert not d["empty"] and d["standing"]["status"] == "to_pay" and d["schedule"]["due"]


def _calendar(c) -> list[dict]:
    r = c.get("/money/calendar", headers=PRO)
    assert r.status_code == 200, r.text
    d = r.json()
    return d.get("events") or d.get("items") or []


def test_the_files_have_no_payment_line_for_an_empty_year():
    st = adv.nothing_yet(2026, TODAY)
    assert st["status"] == "empty" and st["amount"] == 0
    src = (APP / "money_itr.py").read_text(encoding="utf-8")
    assert 'st["status"] in ("to_pay", "refund")' in src


# ---------- every step of the tax has a line ----------
def test_the_gains_the_unused_exemption_covers_have_their_line_and_the_figures_add_up():
    y = tax_tryout.sample(TODAY)["year"]
    rows = {r["label"]: r["amount"] for r in y["working"]}
    covered = -next(v for k, v in rows.items() if "basic exemption" in k)
    taxed = {k: v for k, v in rows.items() if k.startswith("Gains taxed at")}
    assert covered > 0 and taxed
    special = sum(v * float(re.search(r"([\d.]+)%", k).group(1)) / 100 for k, v in taxed.items())
    assert special == pytest.approx(rows["Tax on share gains at special rates"], abs=1)
    whole = sum(v for k, v in rows.items() if re.match(r"(Slab tax|Tax on share gains|.*[Ss]urcharge|.*[Cc]ess|.*[Rr]ebate)", k))
    assert whole == pytest.approx(y["tax"], abs=10), "slab, special rates, surcharge and cess give the tax shown (rounded to ₹10)"


def test_the_try_out_says_the_interest_so_far_on_dates_already_passed():
    a = tax_tryout.sample(TODAY)["advance"]
    assert a["passed"] == sum(1 for _, d in _due(2026) if d < TODAY) and a["interest"] >= 0


def _due(fy: int) -> list:
    return [(1, date(fy, 6, 15)), (2, date(fy, 9, 15)), (3, date(fy, 12, 15)), (4, date(fy + 1, 3, 15))]


# ---------- the forms' names ----------
def test_a_form_is_named_as_it_is_for_the_year():
    assert tax_forms.form("ftc", 2025) == "Form 67" and tax_forms.form("ftc", 2026) == "Form 44"
    assert tax_forms.form("no_tds", 2025) == "Form 15G or 15H" and tax_forms.form("no_tds", 2026) == "Form 121"
    assert money_itr.file_name("form67", 2025) == "form-67-workings.csv" and money_itr.file_name("form67", 2026) == "form-44-workings.csv"
    assert money_itr.file_name("112a", 2026) == "schedule-112A.csv"


@pytest.mark.parametrize("name", ["fixed_income.py", "money_dividends.py", "money_itr.py", "rules.py"])
def test_no_page_or_file_writes_an_old_form_by_hand(name):
    code = "\n".join(re.sub(r"(^|\s)#.*", "", ln) for ln in (APP / name).read_text(encoding="utf-8").splitlines())
    code = re.sub(r'""".*?"""', "", code, flags=re.S)
    assert not re.search(r"Form 67|Form 15G", code), f"{name} asks tax_forms"


def test_shares_from_an_employer_are_told_their_cost():
    assert any("RSU" in a and "market price on the day" in a for a in money_us_tax.ASSUMPTIONS)


# ---------- what a company does ----------
TCS = ("Tata Consultancy Services is the flagship company and a part of Tata group. It is an IT services, consulting and business solutions "
       "organization that has been partnering with many of the world's largest businesses in their transformation journeys for over 50 years.")
SBI = ("State Bank of India is a Fortune 500 company. It is an Indian Multinational, Public Sector banking and financial services statutory body "
       "headquartered in Mumbai.")
STAKES = ("Example Industries Limited holds key business stakes, including 66.43% in Example Platforms. Additionally, it maintains an 83.56% "
          "ownership each in Example Retail Ventures and Example Consumer Products.")


# (changed on purpose, ov r1's one gate: by the company's name, and a sentence with a count of years or a rank in it is not the line)
@pytest.mark.parametrize("name, about, says", [("Tata Consultancy Services Ltd", TCS, ""), ("Tata Consultancy Services Ltd", TCS.replace(" that has been partnering with many of the world's largest businesses in their transformation journeys for over 50 years", ""), "Tata Consultancy Services Ltd is an IT services, consulting"),
                                               ("State Bank of India", SBI, ""),          # (ov266: "... financial services statutory body" is no line)
                                               ("State Bank of India", SBI.replace("statutory body", "company"), "State Bank of India is an Indian Multinational, Public Sector banking"),
                                               ("Example Industries Limited", STAKES, ""), ("Foo Ltd", "Foo Ltd is a part of the Bar group.", ""),
                                               ("ITC Ltd", "ITC is the largest cigarette manufacturer and seller in the country. It was founded in 1910.", "")])
def test_the_line_says_what_the_company_does_or_nothing(name, about, says):
    got = what_it_does.tidy(about, "IN", name)
    assert got.startswith(says) if says else got == ""


# ---------- buttons on public pages ----------
def test_a_company_pages_buttons_agree_about_sign_in():
    site = "https://stratlab.studio"
    known = next(s for m, s, _ in guest_try.INSTRUMENTS.values() if m == "IN")
    top, foot = (f(known, f"{site}/new?market=IN&symbol={known}", f"{site}/research/IN/{known}/deep", "IN") for f in (stock_pages._cta_top, stock_pages._cta))
    assert f"no sign-in: test an idea on {known}<" in top and f"Test a strategy on {known}, no sign-in<" in foot
    page = stock_pages._mark_app_links(top + foot)
    assert "no sign-in (needs sign-in)" not in page
    top, foot = (f("ZZTOP", f"{site}/new?market=IN&symbol=ZZTOP", f"{site}/research/IN/ZZTOP/deep", "IN") for f in (stock_pages._cta_top, stock_pages._cta))
    assert "test an idea on a well-known stock<" in top and "ZZTOP</a><a" in top + foot
    assert "Test a strategy on ZZTOP (needs sign-in)<" in stock_pages._mark_app_links(foot)


def test_a_visitors_result_carries_the_rules_plain_name():
    assert set(guest_try.PLAIN) == set(guest_try.IDEAS)
    assert '"plain": PLAIN[idea]' in (APP / "guest_try.py").read_text(encoding="utf-8")


def test_the_zip_uses_the_years_file_name():
    src = (APP / "money_itr.py").read_text(encoding="utf-8")
    assert 'z.writestr(file_name(t["key"], g["fy"])' in src and "FILE_NAMES[t[" not in src
