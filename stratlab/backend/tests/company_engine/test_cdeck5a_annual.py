"""cdeck5a (company plan section 5, 10 and phase 5, builder A): India's annual reports in the search index (doc_index's "annual_report"
kind), the rule-based finder of the parts the checks need (flags/annual/finder.py: the auditor's report and its key audit matters,
emphasis of matter, modified opinion, the CARO annexure, and the notes on contingent liabilities, related parties, exceptional items,
CWIP ageing, borrowing costs capitalised, major customers and segments, each with its page), and the idle-turn batch that reads one
report a turn within the day's cap (flags/annual/batch.py). No AI anywhere here. Fixture reports: tests/fake_annual_report.py."""
from __future__ import annotations

import re
import tracemalloc
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app import computed, db, doc_index, doc_store
from app.company_engine.flags.annual import batch as B
from app.company_engine.flags.annual import finder as FD
from app.intel.net import SourceError
from tests import fake_annual_report as F
from tests.fake_doc_store import MemoryDocStore

# Never import tests.test_doc_search (or anything that imports app.main) here: app.main's import calls doc_index.setup with the live
# filings reader, which would replace the fakes a fixture has just set (this test file once failed alone that way).

NOW = datetime(2026, 12, 16, 6, 0, tzinfo=timezone.utc)
NSE = "https://nsearchives.nseindia.com/corporate/"
ACME, BETA = "Acme Infra Limited", "Beta Foods Limited"


def located(lines_pages, co=ACME):
    return FD.locate(doc_index.chunk_annual(F.pages_of(lines_pages, co)), {"url": "u"}, "IN", "ACME", NOW.isoformat())


@pytest.fixture(scope="module")
def troubled():
    lp = F.troubled()
    return lp, located(lp)


def page(lp, first):
    return F.page_no(lp, first)


def sec(v, kind, basis=None):
    s = FD.section(v, kind, basis)
    assert s is not None, f"{kind} {basis} not located"
    return s


# ---------- the finder ----------
def test_the_auditors_report_parts_are_located_on_their_pages_with_the_kind_of_opinion(troubled):
    lp, v = troubled
    first = page(lp, "INDEPENDENT AUDITOR'S REPORT")
    ar = sec(v, "auditor_report", "standalone")
    assert ar["page_from"] == first and ar["opinion"] == "qualified" and ar["heading"] == "INDEPENDENT AUDITOR'S REPORT"
    assert sec(v, "modified_opinion", "standalone")["page_from"] == first
    eom = sec(v, "eom", "standalone")
    assert eom["page_from"] == first and "Note 41" in FD.text_of(eom) and "Note 38(b)" in FD.text_of(eom)   # going concern, then EoM
    kam = sec(v, "kam", "standalone")
    assert kam["page_from"] == page(lp, "Key Audit Matters") and "capital work-in-progress of Rs 905.00 crore" in FD.text_of(kam)
    assert "Information Other than" not in FD.text_of(kam) and "Other Matter" not in FD.text_of(kam)          # cut at the next heading
    om = sec(v, "other_matter", "standalone")
    assert "predecessor auditor" in FD.text_of(om) and "Report on Other Legal" not in FD.text_of(om)
    cons = sec(v, "auditor_report", "consolidated")
    assert cons["opinion"] == "unmodified" and cons["page_from"] > first
    assert "Impairment of the subsidiary" in FD.text_of(sec(v, "kam", "consolidated"))
    assert "eom:consolidated" in v["none_stated"] and "modified_opinion:consolidated" in v["none_stated"]


def test_the_caro_annexure_and_its_clauses_are_found_and_the_internal_controls_annexure_is_not_caro(troubled):
    lp, v = troubled
    caro = sec(v, "caro", "standalone")
    a = page(lp, "Annexure A to the Independent Auditor's Report")
    assert caro["page_from"] == a and caro["page_to"] == a + 1                  # its running title on the next page is not an end
    assert caro["clauses"] == {"iii": a, "vii": a + 1, "ix": a + 1}
    t = FD.text_of(caro)
    assert "Acme Holdings Private Limited" in t and "defaulted in the repayment" in t and "Internal Financial Controls" not in t
    c = sec(v, "caro", "consolidated")
    assert c["how"] == "phrase" and "(xxi)" in FD.text_of(c) and c["page_from"] == page(lp, "Report on Other Legal and Regulatory Requirements")


@pytest.mark.parametrize("kind,first,words", [
    ("contingent_liabilities", "38. Contingent liabilities and commitments (to the extent not provided for)", "not acknowledged as debts"),
    ("related_parties", "40. Related party disclosures", "Loans given to Acme Holdings"),
    ("exceptional_items", "34. Exceptional items", "impairment of Rs 64.00 crore"),
    ("cwip_ageing", "5. Property, plant and equipment and capital work-in-progress", "More than 3 years"),
    ("borrowing_costs_capitalised", "5. Property, plant and equipment and capital work-in-progress", "Rs 36.75 crore"),
    ("major_customers", "42. Segment information", "46% of the Company's revenue"),
    ("segments", "42. Segment information", "two reportable segments"),
])
def test_each_note_is_located_on_its_page_and_holds_its_words(troubled, kind, first, words):
    lp, v = troubled
    s = sec(v, kind, "standalone")
    assert s["page_from"] == page(lp, first) and words in FD.text_of(s)


def test_a_note_runs_on_to_the_next_page_and_stops_at_the_next_note(troubled):
    lp, v = troubled
    rp = sec(v, "related_parties", "standalone")
    assert rp["page_to"] == rp["page_from"] + 1 and "Loans receivable from Acme Holdings" in FD.text_of(rp)
    assert "Going concern" not in FD.text_of(rp)
    ex = sec(v, "exceptional_items", "standalone")
    assert "Earnings per share" not in FD.text_of(ex) and ex["page_to"] == ex["page_from"]
    filler = [p for p, t in sec(v, "segments", "standalone")["parts"] if "in plain words" in t]
    assert not filler                                                          # an unrelated page is never taken as the note's


def test_the_contents_the_boards_report_the_policies_and_the_statements_lines_are_never_taken(troubled):
    lp, v = troubled
    never = {page(lp, "Contents"), page(lp, "Board's Report"), page(lp, "Management Discussion and Analysis"),
             page(lp, "1. Material accounting policies"), page(lp, "Standalone Balance Sheet as at 31st March, 2026"),
             page(lp, "Standalone Statement of Profit and Loss for the year ended 31st March, 2026")}
    assert not [s for s in v["sections"] if s["page_from"] in never]
    assert {s["basis"] for s in v["sections"]} == {"standalone", "consolidated"}


def test_the_consolidated_notes_take_the_consolidated_basis(troubled):
    lp, v = troubled
    cl = sec(v, "contingent_liabilities", "consolidated")
    assert cl["page_from"] == page(lp, "36. Contingent liabilities") and "Claims against the Group" in FD.text_of(cl)
    assert "Claims against the Group" not in FD.text_of(sec(v, "contingent_liabilities"))     # standalone first with no basis asked


def test_every_part_is_the_reports_own_text_on_the_page_cited(troubled):
    lp, v = troubled
    pages = dict(FD.pages_of(doc_index.chunk_annual(F.pages_of(lp))))
    for s in v["sections"]:
        assert s["kind"] in FD.KINDS and s["page_from"] <= s["page_to"]
        for p, text in s["parts"]:
            assert text and text in pages[p], (s["kind"], p)
        assert s["chars"] == sum(len(t) for _, t in s["parts"])
    assert v["schema"] == FD.SCHEMA and v["finder"] == FD.FINDER and v["doc"]["year_end"] == "2026-03-31"
    assert not v["trimmed"]


def test_a_quotes_page_is_found_word_for_word_and_across_a_page_break(troubled):
    lp, v = troubled
    rp = sec(v, "related_parties", "standalone")
    assert FD.page_of(rp, "Loans given to Acme Holdings Private Limited 85.00 20.00") == rp["page_from"]
    assert FD.page_of(rp, "Loans receivable  from Acme Holdings Private Limited 105.00") == rp["page_from"] + 1     # spacing aside
    assert FD.page_of(rp, "Loans given to Acme Holdings Private Limited 95.00") is None
    caro = sec(v, "caro", "standalone")
    tail = caro["parts"][0][1][-40:]
    head = caro["parts"][1][1][:40]
    assert FD.page_of(caro, f"{tail} {head}") == caro["page_from"]


def test_a_clean_report_states_no_emphasis_and_names_what_it_does_not_hold():
    lp = F.clean()
    v = located(lp, BETA)
    ar = sec(v, "auditor_report")
    assert ar["basis"] == "" and ar["opinion"] == "unmodified"
    assert {"eom", "modified_opinion", "other_matter"} <= set(v["none_stated"])
    assert "exceptional_items" in v["missing"] and "borrowing_costs_capitalised" in v["missing"]
    mc = sec(v, "major_customers")
    assert "No single customer accounted for 10% or more" in FD.text_of(mc)
    a = page(lp, "Annexure 'A' to the Independent Auditor's Report")
    assert sec(v, "caro")["clauses"] == {"iii": a, "vii": a, "ix": a}
    cw = sec(v, "cwip_ageing")
    assert cw["page_from"] == page(lp, "4. Capital work-in-progress ageing schedule") and "Contingent" not in FD.text_of(cw)


def test_passages_with_no_page_are_not_located_and_the_size_is_bounded(monkeypatch, troubled):
    lp, _ = troubled
    v = FD.locate([(None, t) for _, t in doc_index.chunk_annual(F.pages_of(lp))])
    assert v["sections"] == [] and "auditor_report" in v["missing"]
    monkeypatch.setattr(FD, "TOTAL_CHARS", 3000)
    small = located(lp)
    assert small["trimmed"] and sum(s["chars"] for s in small["sections"]) <= 3000
    assert all(s["parts"] and s["chars"] == sum(len(t) for _, t in s["parts"]) for s in small["sections"])


def test_the_finder_is_rules_only():
    here = Path(FD.__file__).parent
    for name in ("finder.py", "batch.py"):
        src = (here / name).read_text()
        assert not re.search(r"ai_clients|ai_reply|ai_writer|ai_text|complete\(|anthropic|gemini|openai", src), name


# ---------- the search index's annual_report kind ----------
def test_an_annual_reports_passages_keep_their_lines_and_pages_without_the_running_header():
    lp = F.troubled()
    chunks = doc_index.chunk_annual(F.pages_of(lp))
    assert {p for p, _ in chunks} <= set(range(1, len(lp) + 1))
    text = "\n".join(t for _, t in chunks)
    assert "Acme Infra Limited | Annual Report 2025-26" not in text and "Page 3 of" not in text
    p = page(lp, "Key Audit Matters")
    assert any(pg == p and t.startswith("Key Audit Matters\nKey audit matters are") for pg, t in chunks)
    assert all(len(t) <= doc_index.CHUNK_CHARS for _, t in chunks)


def filing(n, subject, at, url=None):
    return {"url": url or f"{NSE}ACME_{n}.pdf", "subject": subject, "text": "", "category": "", "at": at}


def test_annual_report_filings_are_picked_newest_first_without_newspaper_copies_or_brsr():
    items = [filing(1, "Annual Report", "2025-10-01T10:00"), filing(2, "Reg. 34 (1) Annual Report.", "2026-08-05T10:00"),
             filing(3, "Newspaper Publication of Annual Report dispatch", "2026-08-07T10:00"),
             filing(4, "Business Responsibility and Sustainability Report forming part of the Annual Report", "2026-08-05T11:00"),
             filing(5, "Notice of AGM and Annual Report", "2026-08-06T10:00"), filing(6, "Annual Report", "2024-08-01T10:00"),
             filing(7, "Transcript of earnings call", "2026-08-10T10:00")]
    got = doc_index.annual_filings(items, today="2026-12-16")
    assert [g["url"].rsplit("_", 1)[1] for g in got] == ["5.pdf", "2.pdf", "1.pdf"]      # within AR_DAYS; 2024's is too old
    assert all(g["kind"] == "annual_report" for g in got)


def test_the_annual_universe_is_the_opened_companies_first_then_the_nifty_500(monkeypatch):
    monkeypatch.setattr(doc_index, "universe", lambda region: [{"symbol": s} for s in ("TCS", "INFY", "ACME")])
    assert doc_index.annual_universe(["ZETA", "ACME", "ZETA"]) == ["ZETA", "ACME", "TCS", "INFY"]


class FakeFilings:
    def __init__(self, items):
        self.items, self.asked = items, []

    def announcements(self, symbol, days):
        self.asked.append((symbol, days))
        got = self.items.get(symbol, [])
        if isinstance(got, Exception):
            raise got
        return got


class FakeDocs:
    def __init__(self, files):
        self.files, self.asked, self.ocr_asked = files, [], 0

    def _download(self, url, extra_hosts, limit):
        self.asked.append((url, limit))
        got = self.files.get(url)
        if isinstance(got, Exception):
            raise got
        if got is None:
            raise SourceError("the exchange", "The document couldn't be downloaded (404).")
        return got

    def _ocr(self, data):
        self.ocr_asked += 1
        return "scanned text " * 500


@pytest.fixture(scope="module")
def acme_pdf():
    return F.pdf(F.troubled())


def test_the_annual_reader_reads_past_the_decks_page_cap_and_never_through_ocr(acme_pdf):
    docs = FakeDocs({f"{NSE}a.pdf": acme_pdf, f"{NSE}scan.pdf": F.scan_pdf(40)})
    r = doc_index.AnnualReader(docs, sleep=lambda s: None, clock=lambda: 0.0)
    got = doc_index.read_annual(r, {"url": f"{NSE}a.pdf", "filed_at": "2026-08-05", "title": "Annual Report"})
    meta, chunks = got
    assert meta["pages"] == len(F.troubled()) and not meta["ocr"] and docs.asked[0][1] == doc_index.AR_MAX_BYTES
    assert max(p for p, _ in chunks) == len(F.troubled())
    assert doc_index.read_annual(r, {"url": f"{NSE}scan.pdf", "filed_at": "2026-08-05"}) is None and docs.ocr_asked == 0


def test_the_nightly_run_does_not_look_for_indias_annual_reports(monkeypatch, kv):
    s = MemoryDocStore()
    doc_store.use(s)
    try:
        monkeypatch.setattr(doc_index, "universe", lambda region: [{"symbol": "ACME", "company": ACME, "sector": "Industrials", "cik": None}]
                            if region == "IN" else [])
        items = {"ACME": [filing(1, "Reg. 34 (1) Annual Report.", "2026-08-05T10:00"), filing(2, "Transcript of earnings call", "2026-11-10T10:00")]}
        doc_index.setup(lambda: FakeFilings(items), lambda: None, lambda: FakeDocs({items["ACME"][1]["url"]: F.pdf([F.filler(n, "the call") for n in range(3)])}))
        j = doc_index.Job()
        j.sleep = lambda x: None
        out = j.run(cap=5, discover=5)
        assert out["found"] == 1 and [d["kind"] for d in s.docs.values()] == ["transcript"]
    finally:
        doc_store.use(None)


def test_a_companys_older_annual_reports_are_dropped_once_a_newer_one_is_stored():
    s = MemoryDocStore()
    for n, at in ((1, "2025-08-01"), (2, "2026-08-05")):
        s.save({"region": "IN", "symbol": "ACME", "kind": "annual_report", "filed_at": at, "url": f"u{n}"}, [(1, "text of the report " * 3)])
    s.save({"region": "IN", "symbol": "ACME", "kind": "transcript", "filed_at": "2026-11-10", "url": "t"}, [(1, "a call transcript passage")])
    assert doc_index.keep_newest_annual(s, "ACME", "u2") == 1
    assert sorted(d["url"] for d in s.docs.values()) == ["t", "u2"]


# ---------- the batch ----------
@pytest.fixture
def kv(monkeypatch):
    from tests.fake_db import FakeSupabase
    monkeypatch.setattr(db, "_client", FakeSupabase())
    db.forget_mirror()


@pytest.fixture
def world(monkeypatch, kv, acme_pdf):
    s = MemoryDocStore()
    doc_store.use(s)
    url = f"{NSE}ACME_AR.pdf"
    items = {"ACME": [filing(9, "Reg. 34 (1) Annual Report.", "2026-08-05T10:00", url), filing(8, "Notice of the 30th AGM", "2026-08-05T09:00")],
             "BETA": [], "GAMMA": SourceError("the exchange", "busy (503)", busy=True)}
    feed, docs = FakeFilings(items), FakeDocs({url: acme_pdf})
    monkeypatch.setattr(doc_index, "universe", lambda region: [{"symbol": x, "company": x.title(), "sector": "Industrials", "cik": None}
                                                               for x in ("BETA", "GAMMA", "ACME")] if region == "IN" else [])
    doc_index.setup(lambda: feed, lambda: None, lambda: docs)
    monkeypatch.setattr(B, "opened", lambda now=None: [])
    monkeypatch.setattr(doc_index.PageReader, "_wait", lambda self: None)
    yield {"store": s, "feed": feed, "docs": docs, "url": url, "items": items}
    doc_store.use(None)
    doc_index.setup(None, None, None)


def test_a_companys_report_is_read_stored_with_its_pages_and_its_sections_kept(world):
    co = B.fill("ACME", None, NOW, info={"company": ACME, "sector": "Industrials"})
    assert co["status"] == "located" and co["url"] == world["url"] and co["filed"] == "2026-08-05" and co["finder"] == FD.FINDER
    assert co["counted"] and world["feed"].asked == [("ACME", doc_index.AR_DAYS)] and len(world["docs"].asked) == 1
    v = B.stored("IN", "ACME")
    lp = F.troubled()
    assert v["doc"]["doc_id"] in world["store"].docs and v["doc"]["pages"] == len(lp) and v["doc"]["filed_at"] == "2026-08-05"
    assert sec(v, "kam", "standalone")["page_from"] == page(lp, "Key Audit Matters")
    doc = world["store"].docs[v["doc"]["doc_id"]]
    assert doc["kind"] == "annual_report" and doc["region"] == "IN" and doc["sector"] == "Industrials"
    assert {c["page"] for (i, _), c in world["store"].chunks.items() if i == doc["id"]} == set(range(1, len(lp) + 1))


def test_the_day_is_capped_the_opened_companies_come_first_and_a_located_report_is_left_for_the_year(world, monkeypatch):
    monkeypatch.setattr(B, "opened", lambda now=None: ["ACME"])
    got = B.tick(NOW)
    assert got["annual"] == "ACME" and got["status"] == "located"
    seen = [B.tick(NOW + timedelta(minutes=15 * k))["annual"] for k in range(1, 3)]
    assert seen == ["BETA", "GAMMA"]                                           # then the NIFTY 500, in its order
    st = B._load()
    assert st["co"]["BETA"]["status"] == "none" and st["co"]["GAMMA"]["status"] == "refused"
    assert B.tick(NOW + timedelta(hours=1)) == {}                               # nothing due
    assert not B.is_due(st["co"]["ACME"], NOW + timedelta(days=150))
    assert B.is_due(st["co"]["ACME"], datetime(2027, 7, 2, tzinfo=timezone.utc))   # 330 days after its filing
    assert B.is_due(st["co"]["GAMMA"], NOW + timedelta(hours=25)) and not B.is_due(st["co"]["GAMMA"], NOW + timedelta(hours=5))
    assert B.is_due(st["co"]["BETA"], NOW + timedelta(days=31)) and not B.is_due(st["co"]["BETA"], NOW + timedelta(days=20))
    monkeypatch.setattr(B, "AR_PER_DAY", 3)
    monkeypatch.setattr(B, "candidate", lambda *a: "BETA")
    assert not B.due(NOW) and B.tick(NOW + timedelta(hours=2)) == {}          # the day's 3 spent
    assert B.due(NOW + timedelta(days=1))


def test_the_next_look_finds_the_same_report_current_without_a_download(world):
    co = B.fill("ACME", None, NOW)
    n = len(world["docs"].asked)
    world["store"].docs.clear()
    world["store"].chunks.clear()
    again = B.fill("ACME", co, datetime(2027, 7, 10, tzinfo=timezone.utc))
    assert again["status"] == "current" and len(world["docs"].asked) == n


def test_a_filing_that_holds_no_report_is_remembered_and_never_downloaded_again(world, acme_pdf):
    notice = f"{NSE}NOTICE.pdf"
    world["items"]["ACME"] = [filing(1, "Annual Report", "2026-08-06T10:00", notice)]
    world["docs"].files[notice] = F.pdf([F.filler(n, "the meeting's notice") for n in range(35)])
    co = B.fill("ACME", None, NOW)
    assert co["status"] == "unread" and co["tried"] == [notice] and B.stored("IN", "ACME") is None
    n = len(world["docs"].asked)
    again = B.fill("ACME", co, NOW + timedelta(days=31))
    assert again["status"] == "none" and len(world["docs"].asked) == n


def test_a_refused_download_is_tried_again_later_not_remembered_as_no_report(world):
    world["docs"].files[world["url"]] = SourceError("the exchange", "The document couldn't be downloaded (403).")
    co = B.fill("ACME", None, NOW)
    assert co["status"] == "refused" and co["tried"] == []


def test_a_change_of_the_finders_rules_locates_again_from_the_index_without_a_download_or_the_days_count(world, monkeypatch):
    co = B.fill("ACME", None, NOW)
    n = len(world["docs"].asked)
    monkeypatch.setattr(FD, "FINDER", FD.FINDER + 1)
    assert B.is_due(co, NOW + timedelta(days=1))
    again = B.fill("ACME", co, NOW + timedelta(days=1))
    assert again["status"] == "located" and again["counted"] is False and again["finder"] == FD.FINDER
    assert len(world["docs"].asked) == n and B.stored("IN", "ACME")["finder"] == FD.FINDER
    assert sec(B.stored("IN", "ACME"), "caro", "standalone")["clauses"]["ix"]


def test_the_batch_runs_on_the_leader_only_and_never_raises(world, monkeypatch):
    from app import leader
    monkeypatch.setattr(leader, "leading", lambda: False)
    assert B.tick(NOW) == {} and world["feed"].asked == []
    monkeypatch.setattr(leader, "leading", lambda: True)
    assert B.tick(NOW, fill_fn=lambda *a, **k: 1 / 0) == {}


def test_the_weekly_sweep_drops_companies_neither_kept_nor_opened(world):
    B.fill("ACME", None, NOW)
    B._put("IN", "OLDCO", {"schema": FD.SCHEMA, "sections": []})
    ix = computed.index(B.KIND)["entries"]
    assert {e["label"] for e in ix.values()} == {"IN:ACME", "IN:OLDCO"}
    later = NOW + timedelta(days=200)
    assert B.sweep(later, {"IN:ACME"}) == 1
    assert {e["label"] for e in computed.index(B.KIND)["entries"].values()} == {"IN:ACME"}
    assert B.sweep(NOW, set()) == 0                                            # within the 180 days: kept


def test_the_store_kind_is_listed_and_the_idle_turn_calls_the_batch_within_its_cap(monkeypatch):
    assert B.KIND in computed.LABELS
    from app.intel import theme_recheck as TR
    calls = []
    monkeypatch.setattr(TR, "queue", lambda: None)
    monkeypatch.setattr(TR, "_load", lambda: {"todo": []})
    monkeypatch.setattr(B, "due", lambda now=None: True)
    monkeypatch.setattr(B, "tick", lambda now=None: calls.append("tick") or {"annual": "ACME"})
    src = Path(TR.__file__).read_text()
    assert "annual_batch.due()" in src and 'with _turn("company annual report")' in src
    import contextlib
    monkeypatch.setattr(TR, "_turn", lambda phase: contextlib.nullcontext())
    for mod, fn in (("app.theme_engine.nightly", "due"), ("app.intel.kpi_collect", "due"), ("app.company_engine.figures.upkeep", "due"),
                    ("app.company_engine.figures.filings_upkeep", "due"), ("app.company_engine.model.baselines", "due"),
                    ("app.company_engine.changes", "results_due")):
        import importlib
        monkeypatch.setattr(importlib.import_module(mod), fn, lambda *a, **k: False)
    from app.intel import theme_routes
    monkeypatch.setattr(theme_routes, "refresh_sample", lambda who: None)
    TR.Job().tick()
    assert calls == ["tick"]


# ---------- memory (company plan 10) ----------
def test_reading_and_locating_a_long_report_stays_inside_the_memory_budget(world):
    """A 160-page report read end to end (download, the PDF read, passages, the finder, the index and the store) adds under 80 MB at its
    peak in this process (the plan's PDF budget), and a 600-page report's text located adds under 60 MB."""
    lp = F.troubled() + [F.filler(n, "the remaining notes to the statements, " * 3) for n in range(111)]
    world["docs"].files[world["url"]] = F.pdf(lp)
    tracemalloc.start()
    try:
        base = tracemalloc.get_traced_memory()[0]
        co = B.fill("ACME", None, NOW)
        peak = tracemalloc.get_traced_memory()[1] - base
    finally:
        tracemalloc.stop()
    assert co["status"] == "located" and B.stored("IN", "ACME")["doc"]["pages"] == len(lp)
    assert peak < 80 * 1024 * 1024, peak
    big = F.pages_of(F.troubled() + [F.filler(n, "dense notes and tables, " * 12) * 2 for n in range(551)])
    chunks = doc_index.chunk_annual(big)
    assert sum(len(t) for _, t in chunks) > 3_000_000
    tracemalloc.start()
    try:
        base = tracemalloc.get_traced_memory()[0]
        v = FD.locate(chunks, {"url": "u"}, "IN", "ACME", NOW.isoformat())
        peak = tracemalloc.get_traced_memory()[1] - base
    finally:
        tracemalloc.stop()
    assert FD.section(v, "kam", "standalone") and peak < 60 * 1024 * 1024, peak


def test_a_report_at_the_size_cap_read_through_the_real_download_and_the_pdf_child_process_stays_inside_the_budget():
    """A report of about 28 MB (under AR_MAX_BYTES, so past pdf_proc's child-process size) read through docs.Docs's own download and the
    pdf child process adds under 80 MB at its peak in this process; one over the cap is refused without being read."""
    import io
    import os

    import httpx
    from PIL import Image
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas

    from app import docs as D, pdf_proc

    def report(w, h):
        img = Image.frombytes("RGB", (w, h), os.urandom(w * h * 3))           # a picture that does not compress
        buf = io.BytesIO()
        c = canvas.Canvas(buf, pagesize=A4)
        for n, lines in enumerate(F.troubled(), start=1):
            y = 810
            for ln in lines:
                c.drawString(20, y, ln[:160])
                y -= 11
            if n == 1:
                c.drawImage(ImageReader(img), 0, 0, 50, 50)
            c.showPage()
        c.save()
        return buf.getvalue()

    def read(data):
        tr = httpx.MockTransport(lambda req: httpx.Response(200, content=data))
        docs = D.Docs(transport=tr, check_host=lambda h: True)
        r = doc_index.AnnualReader(docs, sleep=lambda s: None, clock=lambda: 0.0)
        tracemalloc.start()
        try:
            base = tracemalloc.get_traced_memory()[0]
            got = doc_index.read_annual(r, {"url": f"{NSE}big.pdf", "filed_at": "2026-08-05"})
            return got, tracemalloc.get_traced_memory()[1] - base
        finally:
            tracemalloc.stop()

    data = report(2200, 3450)
    assert pdf_proc.SUBPROCESS_BYTES < len(data) < doc_index.AR_MAX_BYTES
    got, peak = read(data)
    assert got is not None and got[0]["pages"] == len(F.troubled()) and peak < 80 * 1024 * 1024, peak
    del data
    over, _ = read(report(2400, 3800))
    assert over is None


def test_a_contents_page_without_leaders_is_skipped_and_a_short_reports_early_auditors_report_is_still_found():
    plain = ["Contents", "Corporate Information 2", "Board's Report 4", "Management Discussion and Analysis 6",
             "Corporate Governance Report 8", "Independent Auditor's Report 11", "Financial Statements 13", "Key Audit Matters 11"]
    lp = [F.clean()[0], plain] + [F.filler(n, "the brands") for n in range(3, 11)] + F.clean()[19:]
    v = located(lp, BETA)
    assert FD.is_contents("\n".join(plain), 1, len(lp))
    ar = sec(v, "auditor_report")
    assert ar["page_from"] == 11 and sec(v, "kam")["page_from"] == 11 and sec(v, "caro")["page_from"] == 12
    assert all(s["page_from"] != 2 for s in v["sections"])


# ---------- follow-ups: the statements' unit line per basis, the CWIP schedule's date ----------
def test_the_statements_unit_line_is_kept_per_basis_with_its_page(troubled):
    lp, v = troubled
    assert v["units"] == {"standalone": "(Rs in crore)", "consolidated": "(Rs in crore)"}
    assert v["units_at"] == {"standalone": page(lp, "Standalone Balance Sheet as at 31st March, 2026"),
                             "consolidated": page(lp, "Consolidated Balance Sheet as at 31st March, 2026")}
    pages = dict(FD.pages_of(doc_index.chunk_annual(F.pages_of(lp))))
    assert all(v["units"][b] in pages[p] for b, p in v["units_at"].items())
    c = located(F.clean(), BETA)
    assert c["units"] == {"": "(All amounts in ₹ lakhs, unless otherwise stated)"}
    lp2 = [[ln for ln in p if ln != "(Rs in crore)"] for p in F.troubled()]
    assert located(lp2)["units"] == {}                                         # none printed: none kept, never guessed


def test_the_cwip_schedules_date_is_kept_when_printed_over_it_or_in_its_heading():
    lp = F.troubled()
    i = page(lp, "5. Property, plant and equipment and capital work-in-progress") - 1
    k = lp[i].index("(a) Capital work-in-progress (CWIP) ageing schedule")
    above = [list(p) for p in lp]
    above[i].insert(k, "As at 31st March, 2026")
    cw = sec(located(above), "cwip_ageing", "standalone")
    assert cw["as_at"] == "2026-03-31" and cw["as_at_words"] == "As at 31st March, 2026"
    assert cw["parts"][0][1].startswith("As at 31st March, 2026\n(a) Capital work-in-progress")       # quotable
    inside = [list(p) for p in lp]
    inside[i][k] = "(a) Capital work-in-progress (CWIP) ageing schedule as at March 31, 2026"
    assert sec(located(inside), "cwip_ageing", "standalone")["as_at"] == "2026-03-31"
    assert "as_at" not in sec(located(lp), "cwip_ageing", "standalone")
