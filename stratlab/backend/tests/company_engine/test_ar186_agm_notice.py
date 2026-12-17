"""ar186: the annual report found through the notice of the annual general meeting. Under Regulation 34 the report is sent with the AGM
notice, and many companies file it under a "Shareholders meeting" subject whose words name only the notice (seen live on 17 Dec 2026: two
large companies with AGMs in 2026 read "no annual report filed in the last 450 days"). The notice filing is a weaker candidate, after every
filing that names the report; a notice of 30 pages or more is read as it is, a shorter one (a covering letter) is followed to the report a
link in it names, and one that names none is remembered and the next filing tried. The filings below are the exchange's own items for those
two companies (subject, text and link as the filings list returned them); the PDFs are fixtures. No network."""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app import db, doc_index, doc_store
from app.company_engine.flags.annual import batch as B
from app.intel.net import SourceError
from tests import fake_annual_report as F
from tests.fake_doc_store import MemoryDocStore

NOW = datetime(2026, 12, 17, 6, 0, tzinfo=timezone.utc)
TODAY = "2026-12-17"
ARC = "https://nsearchives.nseindia.in/corporate/"
SITE = "https://www.example-company.in/investors/"         # the company's own site a covering letter links (a fixture host)


def item(at, category, subject, text, file):
    return {"at": at, "category": category, "subject": subject, "text": text, "url": ARC + file}


SM = "Shareholders meeting"
NEWS = "Copy of Newspaper Publication"
# the first company's filings of the last year (shareholders' meetings, newspaper copies, the board's dividend), as listed live
ONE = [
    item("2026-11-30T17:13", "results", SM, "ACC Limited has submitted the Exchange a copy Srutinizers report of Postal Ballot. Further, the "
         "company has informed the Exchange regarding voting results.", "ACC_1_30112026171332_Voting_Results_and_Scrutinizer_Report.pdf"),
    item("2026-10-29T11:54", "agm", SM, "ACC Limited has informed the Exchange regarding Notice of Postal Ballot",
         "ACC_1_29102026115426_Intimation_Notice_Postal_Ballot_27102026.pdf"),
    item("2026-10-13T17:53", "other", NEWS, "ACC Limited has informed the exchange about newspaper publication regarding hearing of the joint "
         "company petition in the matter of Scheme of Amalgamation of ACC Limited (\"Amalgamating Company\") with Ambuja Cements Limited "
         "(\"Amalgamated Company\" or \"Company\") (\"Scheme\") before Hon''ble National Company Law Tribunal, Ahmedabad Bench (\"Hon''ble "
         "Tribunal\").", "ACC_1_13102026175317_ACC_Newspaper_Advt_final_hearing.pdf"),
    item("2026-09-29T20:07", "court_meeting", SM, "ACC Limited has informed the Exchange regarding outcome and proceedings of NCLT Convened "
         "General Meeting held on September 29, 2026. Further, the company has submitted the Exchange a copy of Scrutinizers report along "
         "with voting results.", "ACC_1_29092026200638_ACC_Outcome_Cover_Final.pdf"),
    item("2026-08-28T15:29", "other", NEWS, "ACC Limited has informed the exchange about the copy of newspaper publication intimating "
         "completion of dispatch of notice of National Company Law Tribunal (NCLT) convened Meeting in respect of Amalgamation of ACC Limited "
         "with Ambuja Cements Limited", "ACC_1_28082026152919_ACC_Newspaper_Advt_Covering.pdf"),
    item("2026-08-27T17:53", "court_meeting", SM, "ACC Limited has informed the exchange about the meeting of Equity Shareholders of the "
         "Company pursuant to the Order passed by Hon'ble National Company Law Tribunal, Ahmedabad Bench, in respect of Scheme of "
         "Amalgamation of ACC Limited with Ambuja Cements Limited.", "ACC_1_27082026175205_ACC_Shareholder_Meeting_Cover.pdf"),
    item("2026-06-29T22:59", "results", SM, "ACC Limited has submitted the Exchange a copy Srutinizers report of Annual General Meeting held "
         "on Jun 26, 2026. Further, the company has informed the Exchange regarding voting results.", "ACC_1_29062026225902_ACC_Voting_Results_Final.pdf"),
    item("2026-06-26T18:54", "agm", SM, "ACC Limited has informed the Exchange regarding Proceedings of 90th Annual General Meeting held on "
         "Jun 26, 2026", "ACC_1_26062026185025_ACC_Covering_Letter.pdf"),
    item("2026-06-01T18:59", "other", NEWS, "ACC Limited has informed the Exchange about Copy of Newspaper Publication 90th Annual General "
         "Meeting, Intimation of Record Date and E-Voting", "ACC_1_01062026185926_ACC_Covering_Letter.pdf"),
    item("2026-05-30T18:15", "agm", SM, "ACC Limited has informed the Exchange regarding Notice of Annual General Meeting to be held on Jun "
         "26, 2026", "ACC_1_30052026181010_ACC_Covering_Letter.pdf"),
    item("2026-05-28T15:27", "other", NEWS, "ACC Limited has informed the Exchange about Copy of Newspaper Publication regarding 90th Annual "
         "General Meeting of the Company - Record Date for Dividend and other related information.", "ACC_1_28052026152729_ACC_Covering_Letter.pdf"),
    item("2026-04-30T17:48", "dividend", "Dividend", "ACC Limited has informed the Exchange that Board of Directors at its meeting held on "
         "April 30, 2026, recommended Final Dividend of Rs. 7.50 per equity share subject to approval of members at the ensuing Annual "
         "General Meeting.", "ACC_1_30042026174438_Outcome_of_BM_30042026.pdf"),
    item("2026-03-02T20:04", "agm", SM, "ACC Limited has informed the Exchange regarding Notice of Postal Ballot",
         "ACC_1_02032026200358_Intimation_Notice_Postal_Ballot_.pdf"),
]
ONE_NOTICE = ARC + "ACC_1_30052026181010_ACC_Covering_Letter.pdf"
# the second company's: the scrutinizer's report, the proceedings, the AGM notice and the newspaper copy of the public notice
TWO = [
    item("2026-09-02T19:51", "results", SM, "360 ONE WAM LIMITED has submitted the Exchange a copy Srutinizers report of Annual General "
         "Meeting held on September 02, 2026. Further, the company has informed the Exchange regarding voting results.",
         "IIFLWAM_02092026195038_Voting_Results_signed.pdf"),
    item("2026-09-02T18:07", "agm", SM, "360 ONE WAM LIMITED has informed the Exchange regarding Proceedings of Annual General Meeting held on "
         "September 02, 2026", "IIFLWAM_02092026175752_20260902Proceedingsof19thAGMsigned.pdf"),
    item("2026-08-11T18:32", "agm", SM, "360 ONE WAM LIMITED has informed the Exchange regarding Notice of Annual General Meeting to be held "
         "on September 02, 2026", "IIFLWAM_11082026183203_Intimation_signed.pdf"),
    item("2026-08-11T14:06", "other", NEWS, "360 ONE WAM LIMITED has informed the Exchange about newspaper clippings of the public notice to "
         "the shareholders published today on August 11, 2026, intimating that the 19th Annual General Meeting of the Company will be held "
         "on Wednesday, September 2, 2026, at 12:00 noon (IST) through Video Conferencing / Other Audio Visual Means.",
         "IIFLWAM_11082026140607_Intimation_signed.pdf"),
]
TWO_NOTICE = ARC + "IIFLWAM_11082026183203_Intimation_signed.pdf"


# ---------- the finder of filings ----------
def test_the_agm_notice_is_the_only_candidate_among_meetings_outcomes_newspaper_copies_and_postal_ballots():
    one = doc_index.annual_filings(ONE, today=TODAY)
    two = doc_index.annual_filings(TWO, today=TODAY)
    assert [c["url"] for c in one] == [ONE_NOTICE] and [c["url"] for c in two] == [TWO_NOTICE]
    assert all(c["kind"] == "annual_report" and c["notice"] and not c["strong"] for c in one + two)
    assert one[0]["title"].endswith("Notice of Annual General Meeting to be held on Jun 26, 2026")    # its words, not "Shareholders meeting"
    assert one[0]["at"] == "2026-05-30T18:15"


def test_within_a_year_a_filing_that_names_the_report_comes_first_and_this_years_notice_before_last_years_report():
    named = item("2025-10-01T10:00", "agm", "Reg. 34 (1) Annual Report.", "", "X_AR.pdf")
    in_text = item("2025-11-01T10:00", "agm", SM, "The company has submitted the Annual Report for the year", "X_LETTER.pdf")
    got = doc_index.annual_filings(ONE + [in_text, named], today=TODAY)
    # last year's report (more than AR_CYCLE_DAYS before this year's notice) never comes before this year's notice
    assert [c["url"] for c in got] == [ONE_NOTICE, named["url"], in_text["url"]]
    assert [(c["strong"], c["notice"]) for c in got] == [(False, True), (True, False), (False, False)]
    # within one year (the report and its notice): the filing naming the report first, then the one whose text names it, then the notice
    named_now = item("2026-05-20T10:00", "agm", "Reg. 34 (1) Annual Report.", "", "X_AR26.pdf")
    in_text_now = item("2026-05-25T10:00", "agm", SM, "The company has submitted the Annual Report for the year", "X_LETTER26.pdf")
    got = doc_index.annual_filings(ONE + [in_text, named, in_text_now, named_now], today=TODAY)
    assert [c["url"] for c in got] == [named_now["url"], in_text_now["url"], ONE_NOTICE, named["url"], in_text["url"]]
    # a filing that names both the notice and the report is one candidate, a strong one
    both = item("2026-05-30T18:15", "agm", "Notice of AGM and Annual Report", "", "ACC_1_30052026181010_ACC_Covering_Letter.pdf")
    got = doc_index.annual_filings([both], today=TODAY)
    assert len(got) == 1 and got[0]["strong"] and not got[0]["notice"]


@pytest.mark.parametrize("subject,text", [
    (SM, "The company has informed the Exchange regarding Proceedings of 19th Annual General Meeting held on September 02, 2026"),
    (SM, "The company has submitted a copy of Scrutinizers report of Annual General Meeting and the Notice of AGM"),
    (SM, "The company has submitted the Exchange a copy Srutinizers report of the Notice of Annual General Meeting"),
    (NEWS, "Newspaper publication of the notice of the 30th Annual General Meeting"),
    (SM, "The company has informed the Exchange regarding Notice of Postal Ballot and of the annual general meeting"),
    (SM, "Notice of the meeting of equity shareholders convened by the National Company Law Tribunal (NCLT) and the AGM"),
    (SM, "The company has informed the Exchange regarding Notice of Extra-Ordinary General Meeting"),
    (SM, "Notice of EGM"),
    (SM, "Corrigendum to the Notice of Annual General Meeting"),
    (SM, "Outcome of the Annual General Meeting held on Notice of AGM"),
    (SM, "Voting results of the notice of AGM"),
    (SM, "Intimation of Record Date for the Annual General Meeting"),
])
def test_proceedings_scrutinizers_newspaper_postal_ballot_tribunal_and_extraordinary_meetings_are_never_candidates(subject, text):
    assert doc_index.annual_filings([item("2026-08-01T10:00", "agm", subject, text, "X.pdf")], today=TODAY) == []


def test_the_notice_keeps_the_450_day_window():
    old = item("2025-09-01T10:00", "agm", SM, "The company has informed the Exchange regarding Notice of the 18th Annual General Meeting", "O.pdf")
    assert doc_index.annual_filings([old], today=TODAY) == []
    assert len(doc_index.annual_filings([old], today="2026-08-01")) == 1


# ---------- the reader ----------
class FakeDocs:
    def __init__(self, files):
        self.files, self.asked = files, []

    def _download(self, url, extra_hosts, limit):
        self.asked.append(url)
        got = self.files.get(url)
        if isinstance(got, Exception):
            raise got
        if got is None:
            raise SourceError("the exchange", "The document couldn't be downloaded (404).")
        return got

    def _ocr(self, data):
        raise AssertionError("an annual report is never read through OCR")


@pytest.fixture(scope="module")
def report_pdf():
    return F.pdf(F.troubled())


REPORT = SITE + "Integrated-Annual-Report-2025-26.pdf"
OTHER = SITE + "Attendance-Slip-and-Proxy-Form.pdf"


def letter(links: list[str], pages: int = 3) -> bytes:
    """A covering letter of a few pages (long enough to be read as it is, short of AR_MIN_PAGES) with `links` on its first page."""
    body = [f"Line {k} of the covering letter to the stock exchange under Regulation 30 and Regulation 34 of the Listing Regulations, "
            f"sending the notice of the annual general meeting." for k in range(30)]
    first = ["Sub: Notice of the Annual General Meeting"] + [f"Available at {u}" for u in links] + body
    return F.pdf([first] + [body] * (pages - 1))


def reader(files):
    docs = FakeDocs(files)
    return docs, doc_index.AnnualReader(docs, sleep=lambda s: None, clock=lambda: 0.0)


def test_a_covering_letter_is_followed_to_the_report_it_links_the_one_naming_the_report_first(report_pdf):
    docs, r = reader({ONE_NOTICE: letter([OTHER, REPORT]), REPORT: report_pdf, OTHER: letter([])})
    got = doc_index.read_annual(r, {"url": ONE_NOTICE, "filed_at": "2026-05-30", "title": "Notice of Annual General Meeting"})
    assert got is not None
    meta, chunks = got
    assert meta["link"] == REPORT and meta["host"] == "www.example-company.in" and meta["pages"] == len(F.troubled())
    assert docs.asked == [ONE_NOTICE, REPORT]                                  # the report's link first; the proxy form never downloaded
    assert max(p for p, _ in chunks) == len(F.troubled())


def test_a_one_page_letter_follows_the_report_link_first_too(report_pdf):
    short = F.pdf([["Sub: Notice of the Annual General Meeting", f"Proxy form: {OTHER}", f"Annual report: {REPORT}"]])
    docs, r = reader({TWO_NOTICE: short, REPORT: report_pdf, OTHER: letter([])})
    meta, _ = doc_index.read_annual(r, {"url": TWO_NOTICE, "filed_at": "2026-08-11"})
    assert meta["link"] == REPORT and docs.asked == [TWO_NOTICE, REPORT]


def test_a_notice_that_is_the_report_itself_is_read_as_it_is(report_pdf):
    docs, r = reader({ONE_NOTICE: report_pdf})
    meta, _ = doc_index.read_annual(r, {"url": ONE_NOTICE, "filed_at": "2026-05-30"})
    assert meta["link"] == ONE_NOTICE and docs.asked == [ONE_NOTICE]


def test_a_letter_with_no_link_or_only_short_or_dead_links_holds_no_report():
    docs, r = reader({ONE_NOTICE: letter([])})
    assert doc_index.read_annual(r, {"url": ONE_NOTICE, "filed_at": "2026-05-30"}) is None and docs.asked == [ONE_NOTICE]
    dead = SITE + "Annual-Report-gone.pdf"
    docs, r = reader({ONE_NOTICE: letter([OTHER, dead, SITE + "third.pdf"]), OTHER: letter([])})
    assert doc_index.read_annual(r, {"url": ONE_NOTICE, "filed_at": "2026-05-30"}) is None
    assert docs.asked == [ONE_NOTICE, dead, OTHER]                             # at most AR_LINKS links followed
    assert doc_index.AR_LINKS == 2


# ---------- the batch ----------
class FakeFilings:
    def __init__(self, items):
        self.items = items

    def announcements(self, symbol, days):
        return self.items[symbol]


@pytest.fixture
def kv(monkeypatch):
    from tests.fake_db import FakeSupabase
    monkeypatch.setattr(db, "_client", FakeSupabase())
    db.forget_mirror()


@pytest.fixture
def world(monkeypatch, kv):
    s = MemoryDocStore()
    doc_store.use(s)
    monkeypatch.setattr(doc_index.PageReader, "_wait", lambda self: None)
    yield s
    doc_store.use(None)


def test_the_batch_locates_the_report_through_the_notice_and_skips_a_letter_with_no_link(world, report_pdf):
    feed = FakeFilings({"ONE": ONE, "TWO": TWO})
    docs = FakeDocs({ONE_NOTICE: letter([REPORT]), REPORT: report_pdf, TWO_NOTICE: letter([])})
    one = B.fill("ONE", None, NOW, feed=feed, docs=docs, store=world)
    assert one["status"] == "located" and one["url"] == ONE_NOTICE and one["filed"] == "2026-05-30" and one["tried"] == []
    v = B.stored("IN", "ONE")
    assert v["doc"]["link"] == REPORT and v["doc"]["pages"] == len(F.troubled())
    assert [d["url"] for d in world.docs.values()] == [ONE_NOTICE]            # kept in the search index under the filing it came with
    two = B.fill("TWO", None, NOW, feed=feed, docs=docs, store=world)          # no error: the letter is remembered and nothing else is due
    assert two["status"] == "unread" and two["tried"] == [TWO_NOTICE] and B.stored("IN", "TWO") is None
    n = len(docs.asked)
    again = B.fill("TWO", two, NOW, feed=feed, docs=docs, store=world)
    assert again["status"] == "none" and len(docs.asked) == n                  # never downloaded again


def test_a_letter_with_no_link_is_skipped_and_the_next_filing_is_tried_in_the_same_turn(world, report_pdf):
    older = item("2025-12-01T10:00", "agm", SM, "The company has informed the Exchange regarding Notice of Annual General Meeting", "OLD.pdf")
    feed = FakeFilings({"TWO": TWO + [older]})
    docs = FakeDocs({TWO_NOTICE: letter([]), older["url"]: report_pdf})
    co = B.fill("TWO", None, NOW, feed=feed, docs=docs, store=world)
    assert co["status"] == "located" and co["url"] == older["url"] and co["tried"] == [TWO_NOTICE]


def test_a_company_site_turning_the_linked_report_away_skips_the_filing_but_the_exchange_refusing_leaves_it_for_later(world):
    feed = FakeFilings({"ONE": ONE})
    docs = FakeDocs({ONE_NOTICE: letter([REPORT]), REPORT: SourceError("the company's site", "The document couldn't be downloaded (403).")})
    co = B.fill("ONE", None, NOW, feed=feed, docs=docs, store=world)
    assert co["status"] == "unread" and co["tried"] == [ONE_NOTICE] and docs.asked == [ONE_NOTICE, REPORT]
    docs = FakeDocs({ONE_NOTICE: SourceError("the exchange", "The document couldn't be downloaded (403).")})
    co = B.fill("ONE", None, NOW, feed=feed, docs=docs, store=world)
    assert co["status"] == "refused" and co["tried"] == []
