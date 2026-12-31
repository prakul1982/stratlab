"""31 Dec: the US IPO list's newest filing was of 14 Dec, the calendars answering and standing still, while Artios Pharma had filed its F-1 on
the 18th; and two bond issues (BMO Commercial Mortgage Securities, Wheeling Power) stood among the offerings that had listed. The SEC's own
list of registrations fills what no calendar gives, all its pages are read, and only shares are an IPO."""
from datetime import date, datetime, timezone

from app import db, ipo
from app.intel import ipo_sources as S
from tests.test_ipo import w  # noqa: F401  (the fake world)

TODAY = date(2026, 12, 31)
NOW = datetime(2026, 12, 31, 16, 0, tzinfo=timezone.utc)


def sub(cik, *filed, sic="2834", tickers=(), exchanges=()):
    """A filing list: filed = (form, day), newest first."""
    n = range(len(filed))
    return {"cik": cik, "name": f"CO {cik}", "sic": sic, "sicDescription": "Things", "tickers": list(tickers), "exchanges": list(exchanges),
            "filings": {"recent": {"form": [f for f, _ in filed], "filingDate": [d for _, d in filed], "accessionNumber": [f"0001-26-{i:06d}" for i in n],
                                   "primaryDocument": [f"d{i}.htm" for i in n]}}}


SUBS = {"1": sub("1", ("F-1", "2026-12-18")),                                                         # a company filing for the first time
        "2": sub("2", ("S-1", "2026-12-17"), ("10-K", "2026-03-01")),                                 # one already reporting
        "3": sub("3", ("S-1/A", "2026-12-23"), ("S-1", "2026-10-02")),                                # an amendment this month, first filed in October
        "4": sub("4", ("S-1", "2026-12-16"), sic="6221"),                                             # a commodity pool
        "5": sub("5", ("RW", "2026-12-20"), ("S-1", "2026-12-15")),                                   # withdrawn since
        "6": sub("6", ("F-1", "2026-12-22"), tickers=("SIX",), exchanges=("Nasdaq",)),                # already trading: a resale
        "7": sub("7", ("424B1", "2026-12-18"), ("SF-3", "2026-01-05"), sic="6189"),                   # bonds backed by mortgages
        "8": sub("8", ("424B1", "2026-11-20"), ("SF-1/A", "2026-10-28"), ("SF-1", "2026-09-23"), sic="4911"),        # bonds backed by a utility's charges
        "9": sub("9", ("424B4", "2026-12-21"), ("S-1/A", "2026-12-10"), ("S-1", "2026-11-20"))}       # an IPO


def hit(cik, form, day, name=None):
    return {"form": form, "date": day, "cik": cik, "name": name or f"COMPANY {cik} HOLDINGS INC", "symbol": None, "accession": f"{cik}-{day}", "file": "x.htm"}


class Sec:
    def __init__(self, finals=(), filed=()):
        self.finals, self.filed, self.asked = list(finals), list(filed), []

    def final_prospectuses(self, a, b):
        return [h for h in self.finals if a.isoformat() <= h["date"] <= b.isoformat()]

    def registrations(self, a, b):
        return self.filed

    def filings(self, cik):
        self.asked.append(str(cik))
        return SUBS[str(cik)]

    def docs_for(self, name, today):
        return None


class Still:
    """A calendar that answers and holds nothing new."""

    def ipos(self, month):
        return [{"id": "1413928-120217", "stage": "filed", "symbol": "EACU", "name": "Energia Acquisition Corp", "exchange": "NYSE", "low": None, "high": None, "shares": None,
                 "amount": None, "expected": None, "priced": None, "filed": "2026-12-14", "withdrawn": None}] if month.month == 12 else []


def test_a_company_that_filed_after_the_calendars_stopped_is_on_the_list(w):
    sec = Sec(filed=[hit("1", "F-1", "2026-12-18", "ARTIOS PHARMA LTD"), hit("2", "S-1", "2026-12-17"), hit("3", "S-1/A", "2026-12-23"), hit("4", "S-1", "2026-12-16"),
                     hit("5", "S-1", "2026-12-15"), hit("6", "F-1", "2026-12-22")])
    rows, problems = ipo.refresh_us(Still(), sec, TODAY, NOW)
    got = {r["id"]: r for r in rows}
    assert problems == [] and set(got) == {"us-1413928-120217", "us-sec-1", "us-sec-3"}
    a = got["us-sec-1"]
    assert (a["name"], a["filed"], ipo.stage_of(a, NOW)) == ("Artios Pharma Ltd", "2026-12-18", "filed") and a["docs"][0]["form"] == "F-1"
    assert got["us-sec-3"]["filed"] == "2026-10-02"
    # each company is asked about once, and a row stays through later reads
    ipo.save("US", rows, {})
    n = len(sec.asked)
    again, _ = ipo.refresh_us(Still(), sec, TODAY, NOW)
    assert {r["id"] for r in again} == set(got) and len(sec.asked) == n


def test_the_calendar_naming_it_later_keeps_its_row_and_address(w):
    rows, _ = ipo.refresh_us(Still(), Sec(filed=[hit("1", "F-1", "2026-12-18", "ARTIOS PHARMA LTD")]), TODAY, NOW)
    cal = [{"id": "99-1", "stage": "upcoming", "symbol": "ARTO", "name": "Artios Pharma Ltd", "exchange": "NASDAQ", "low": 14.0, "high": 16.0, "shares": 7_000_000, "amount": None,
            "expected": "2027-01-14", "priced": None, "filed": None, "withdrawn": None}]
    got = [r for r in ipo.merge_us(rows, cal, TODAY) if r["nkey"] == S.name_key("Artios Pharma Ltd")]
    assert len(got) == 1 and got[0]["id"] == "us-sec-1" and got[0]["expected"] == "2027-01-14" and got[0]["docs"]


def test_bonds_are_not_ipos_and_one_already_on_the_list_leaves_it(w):
    kept = [{"id": f"us-sec-{c}", "market": "US", "name": n, "nkey": S.name_key(n), "priced": d, "priced_from": "sec", "currency": "USD"}
            for c, n, d in (("8", "WHEELING POWER CO", "2026-11-20"), ("9", "Laris Growth Acquisition Corp.", "2026-12-21"))]
    ipo.save("US", kept, {})
    db.set_setting(ipo.FIRST_KEY, '{"8":1,"9":1}')
    sec = Sec(finals=[hit("7", "424B1", "2026-12-18", "BMO Commercial Mortgage Securities LLC"), hit("8", "424B1", "2026-12-02", "WHEELING POWER CO")])
    rows, problems = ipo.refresh_us(Still(), sec, TODAY, NOW)
    assert problems == [] and {r["id"] for r in rows} == {"us-1413928-120217", "us-sec-9"}
    ipo.save("US", rows, {})
    assert {r["id"] for r in ipo.refresh_us(Still(), sec, TODAY, NOW)[0]} == {"us-1413928-120217", "us-sec-9"}


def test_every_page_of_the_secs_answer_is_read():
    pages = []

    class E(S.Edgar):
        def fetch(self, path, params=None, ttl=0, **k):
            at = (params or {}).get("from", 0)
            pages.append(at)
            return {"hits": {"total": {"value": 230}, "hits": [
                {"_id": f"a{i}:d.htm", "_source": {"display_names": [f"Co {i}  (CIK 000{i})"], "ciks": [str(i + 1)], "adsh": f"a{i}", "form": "S-1", "file_date": "2026-12-20"}}
                for i in range(at, min(at + 100, 230))]}}
    e = E()
    assert len(e.registrations(date(2026, 12, 1), TODAY)) == 230 and pages == [0, 100, 200]
    assert len(e.final_prospectuses(date(2026, 12, 1), TODAY)) == 230


def test_the_paid_summary_is_not_written_ahead_for_a_company_that_has_only_filed(w, monkeypatch):
    rows, _ = ipo.refresh_us(Still(), Sec(filed=[hit("1", "F-1", "2026-12-18")]), TODAY, NOW)
    ipo.save("US", rows, {})
    made = []
    monkeypatch.setattr(ipo, "facts_of", lambda d: {"excerpt": "text"} if d else None)
    monkeypatch.setattr(ipo, "facts_stale", lambda f: False)
    monkeypatch.setattr(ipo, "summary_of", lambda d: None)
    monkeypatch.setattr(ipo, "make_summary", lambda r, *a: made.append(r["id"]))
    monkeypatch.setitem(ipo._wire, "sebi", lambda: None)
    ipo.Job().read_docs(NOW)
    assert made == []
