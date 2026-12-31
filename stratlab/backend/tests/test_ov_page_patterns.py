"""No page of a document can hold the server (30 Dec 2026: one page of an offer document held every request for 5.3 seconds). A pattern
search can't be shared with other work, so every pattern of the readers that go over whole pages is run here over made-up nasty pages: long
runs of blanks, empty lines, dots, digits, and the pattern's own words over and over. One that goes back over itself fails at its line."""

import ast
import importlib
import inspect
import re
import signal
import time

import pytest

from app import ipo_docs, ipo_more, pdf_proc

READERS = ("ipo_docs", "ipo_more", "docs", "concalls", "doc_index", "biz_updates")
PLACE = {"compile": 1, "search": 2, "match": 2, "fullmatch": 2, "findall": 2, "finditer": 2, "split": 3, "sub": 4, "subn": 4}     # where each call takes its flags
SIZE, LIMIT = 20_000, 1.0
# what a pattern put together inside a function is given for its parts
PARTS = {"title": "RISK FACTORS", "start": "The offering", "count": 3, "num": r"\(?-?[\d,]+\.\d+\)?", "pat": r"\bRevenue\b", "rx": "EPS", "shown": [1, 2, 3],
         "both": False, "k": "tax", "kw": "revenue"}


def patterns(module) -> list[tuple[int, str, int]]:
    """(line, pattern, flags) of every pattern in a reader's code."""
    out = []
    for n in ast.walk(ast.parse(inspect.getsource(module))):
        if not (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name) and n.func.value.id == "re" and n.func.attr in PLACE):
            continue
        flags = [k.value for k in n.keywords if k.arg == "flags"] + n.args[PLACE[n.func.attr]:PLACE[n.func.attr] + 1]
        names = {**vars(module), **PARTS}
        said = eval(compile(ast.Expression(n.args[0]), "pattern", "eval"), names)
        if isinstance(said, str):
            out.append((n.lineno, said, int(eval(compile(ast.Expression(flags[0]), "flags", "eval"), names)) if flags else 0))
    return out


def nasty(pattern: str) -> dict[str, str]:
    words = list(dict.fromkeys(re.findall(r"[A-Za-z₹%]{2,}", re.sub(r"\\[a-zA-Z]", " ", pattern))))[:40]
    said = {"blanks": " ", "empty lines": "\n", "blank lines": " \n", "dots": ".", "digits": "7", "commas": "1,", "figures": "1,234 ", "numbers": "1. ", "capitals": "A",
            "names": "Ab ", "prose": "the offer ", "a word a line": "word\n", "brackets": "( ", "dashes": "- "}
    if words:
        said |= {"its words": " ".join(words) + " ", "its words, by line": " ".join(words) + "\n", "its words, apart": " ".join(words) + " \n \n "}
    said |= {f"'{w}'": w + " " for w in words[:12]} | {f"'{w}' by line": w + "\n" for w in words[:12]}
    return {k: pdf_proc.calm((v * (SIZE // len(v) + 1))[:SIZE]) for k, v in said.items()}


class Slow(Exception):
    pass


@pytest.fixture
def held():
    """Runs a search and gives its seconds of processor time (a busy machine is not a slow pattern), stopped at the limit."""
    def stop(*_):
        raise Slow
    before = signal.signal(signal.SIGVTALRM, stop)

    def run(work) -> float:
        t = time.process_time()
        signal.setitimer(signal.ITIMER_VIRTUAL, LIMIT)
        try:
            work()
        except Slow:
            return LIMIT
        finally:
            signal.setitimer(signal.ITIMER_VIRTUAL, 0)
        return time.process_time() - t
    yield run
    signal.signal(signal.SIGVTALRM, before)


@pytest.mark.parametrize("reader", READERS)
def test_no_pattern_goes_back_over_a_page(reader, held):
    found = patterns(importlib.import_module(f"app.{reader}"))
    assert len(found) >= 10
    slow = []
    for line, said, flags in found:
        rx = re.compile(said, flags)
        slow += [f"{reader}.py:{line} on {name}: {said[:80]}" for name, page in nasty(said).items() if held(lambda: [0 for _ in rx.finditer(page)]) >= LIMIT][:1]
    assert slow == []


def test_the_test_sees_a_pattern_that_goes_back_over_itself(held):
    old = re.compile(r"^\s*(?:\d+\.|\([ivx]+\))?\s*(?:Details of )?Shareholding of our Promoters", re.I | re.M)       # the shape of 30 Dec
    assert held(lambda: old.search(" " * SIZE)) >= LIMIT and held(lambda: old.search("\n" * 8000)) >= LIMIT


@pytest.mark.parametrize("page", [" " * 20_000, "\n" * 8_000, " \n" * 10_000, "\t \n \n" * 4_000], ids=["blanks", "line breaks", "blank lines", "tabs"])
def test_the_holders_heading_reads_the_page_of_30_december_at_once(page, held):
    for _, head in ipo_docs.HOLD_HEADS:                    # as the page came, before any run is cut short
        assert held(lambda: head.search(page)) < LIMIT / 2


def test_a_whole_document_of_nasty_pages_is_read(held):
    pages = [pdf_proc.calm(p) for p in (" " * 20_000, "\n" * 20_000, "7" * 20_000, "1,234 " * 3_000, "RISK FACTORS\n" * 1_500, "Average cost of acquisition 1,234 " * 500, "." * 20_000)] * 5
    for read in (ipo_docs.promoters, ipo_docs.selling_holders, ipo_docs.objects, ipo_docs.financials, ipo_docs.utilisation, ipo_docs.risk_headings, ipo_docs.kpis,
                 ipo_docs.shareholding, ipo_docs.peer_table, ipo_docs.eps_rows, ipo_docs.india_excerpt, lambda p: ipo_more.read(p, None, ["Asha Rao"])):
        assert held(lambda: read(pages)) < LIMIT, read


def test_only_endless_runs_are_cut_short():
    page = "RISK FACTORS\n\n\n  1. We depend on   a few customers ........ 32\n" + " " * 60 + "Total 12"
    assert pdf_proc.calm(page) == page
    assert pdf_proc.calm("A" + " " * 5000 + "B") == "A" + " " * 60 + "B"
    assert pdf_proc.calm("A" + "\n" * 5000 + "B") == "A" + "\n" * 20 + "B"
    assert pdf_proc.calm("Objects" + "." * 900 + "71") == "Objects" + "." * 60 + "71"


def test_every_reader_gets_its_pages_cut_short(monkeypatch):
    monkeypatch.setattr(pdf_proc, "_here", lambda data, most: (["A" + " " * 900 + "B", None], 2))
    assert pdf_proc.page_texts(b"%PDF", 5) == (["A" + " " * 60 + "B", None], 2)
    monkeypatch.setattr(pdf_proc, "_child", lambda data, most: (["\n" * 900], 1))
    assert pdf_proc.page_texts(b"%PDF" + b" " * pdf_proc.SUBPROCESS_BYTES, 5) == (["\n" * 20], 1)


def test_the_closing_price_note_and_the_cost_heading_still_read():
    on = ipo_docs._closing_on("P/E is on the closing market price of the peers\non BSE as on July 10, 2026.")
    assert on and on.group(1) == "July 10, 2026"
    assert ipo_docs._closing_on("closing price\n" + "x" * 80 + " as on July 10, 2026") is None
    assert ipo_more._cost_column("average cost of acquisition\nName Shares Cost\nAsha Rao 12,345 10.50\n") == "only"
    assert ipo_more._cost_column("average cost\nName Shares, percentage of total, average cost of each share\nAsha Rao 12,345 10.50\n") == "second"
