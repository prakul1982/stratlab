"""31 Dec: a mail to the owner had the subject "IN DCL: Busy": one company's page whose source was busy, said as the whole job's failure."""
import pytest

from app import job_status, job_watch, screens, stock_pages


@pytest.fixture
def indexer(monkeypatch):
    monkeypatch.setattr(screens, "build_index", lambda region, store=True: {"rows": [1, 2], "_ages": {}})
    monkeypatch.setattr(screens.Indexer, "_due", lambda self, region, *a, **k: [(s, {}) for s in {"IN": ("TCS", "DCL"), "US": ("IBM", "KO")}[region]])
    down: set[str] = set()

    def warm(region, sym, co):
        if sym in down:
            raise stock_pages.Busy()
    return screens.Indexer(warm), down


def _run(ix):
    job_status.one_pass("hd-screens", lambda: ix.run_once(sleep=lambda s: None), ix.status)
    return ix.status


@pytest.mark.parametrize("sym, region", [("DCL", "IN"), ("KO", "US")])
def test_one_busy_company_is_no_failure_of_the_job(indexer, sym, region):
    ix, down = indexer
    down.add(sym)
    st = _run(ix)
    assert st["last_error"] is None and st["warmed"] == 3
    assert st["skipped"] == [f"{region}: 1 page left for the next run ({sym}: busy just then)"]
    row = next(x for x in job_watch.LOOPS if x.rows == ("screens-index",))
    assert st["skipped"][0] in row.say(st, None)                                            # Admin's log still says it
    down.clear()
    assert _run(ix)["skipped"] == []


def test_a_market_with_no_page_built_run_after_run_is_a_failure(indexer):
    ix, down = indexer
    down.update(("TCS", "DCL"))
    said = [_run(ix)["last_error"] for _ in range(ix.DRY_RUNS)]
    assert said[:-1] == [None] * (ix.DRY_RUNS - 1) and "IN: no company page could be built" in said[-1]
    down.clear()
    assert _run(ix)["last_error"] is None


def test_figures_that_cant_be_gathered_are_a_failure_until_a_run_goes_well(indexer, monkeypatch):
    ix, _ = indexer
    good = screens.build_index
    monkeypatch.setattr(screens, "build_index", lambda region, store=True: (_ for _ in ()).throw(RuntimeError("the database didn't answer")))
    assert "the database didn't answer" in _run(ix)["last_error"]
    monkeypatch.setattr(screens, "build_index", good)
    assert _run(ix)["last_error"] is None
