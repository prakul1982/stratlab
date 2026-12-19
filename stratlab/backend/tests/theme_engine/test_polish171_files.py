"""polish171, part 1 (the owner: users must download what the engine graded): under mode v2, when an engine version is served, the analysis
deck and the guide a user downloads are the engine's own laid-out documents (theme_engine/files.py: the DocSpecs the grade built, laid out
as the gates lay them out, drawn by render/pdf.py and render/pptx.py), with the known-issues line and last page, now with the file's own
page numbers. v1, shadow and v2data are served exactly as before (v1's renderers, v1's keys); a file of one version or renderer is never
served for another."""
import io
from datetime import timedelta, timezone
from types import SimpleNamespace

import pytest

from app.intel import theme_data as D
from app.theme_engine import files, known_issues, pipeline, serve, store
from tests.test_theme1 import TODAY
from tests.theme_engine.test_r1b_engine import theme
from tests.theme_engine.test_r3c_switch import kept  # noqa: F401  (the settings-table fixture)

IST = timezone(timedelta(hours=5, minutes=30))
M = {"sector": "Batteries"}
V1_DIVE = {"layers": [], "sector": "Batteries", "marker": "v1"}
V2 = {"THEME_ENGINE_THEMES": "IN:batteries=v2"}


def _summ(model):
    first = sorted(model.companies)[0]
    return {"counts": {"P0": 4}, "findings": [
        {"code": "M8", "severity": "P0", "subject": first, "message": "a supplier counted"},
        {"code": "L1", "severity": "P0", "subject": "analysis:page 3", "message": "cut"},
        {"code": "L1", "severity": "P0", "subject": "analysis:page 2", "message": "cut"},
        {"code": "C1", "severity": "P0", "subject": "guide:page 2", "message": "x"}]}


# ---------- the notice says the engine's own pages under v2 ----------
def test_under_v2_a_finding_on_a_page_says_the_page_of_the_served_file_and_under_v2data_it_does_not():
    summ = {"counts": {"P0": 3}, "findings": [{"code": "L1", "severity": "P0", "subject": "analysis:page 3"},
                                              {"code": "L1", "severity": "P0", "subject": "analysis:page 12"},
                                              {"code": "C1", "severity": "P0", "subject": "guide:page 2"}]}
    paged = known_issues.notice(summ, None, "v2", paged=True)
    assert [(x["where"], x.get("doc_pages")) for x in paged["items"]] == [
        ("The analysis deck: pages 3 and 12", {"analysis": [3, 12]}), ("The industry guide: page 2", {"guide": [2]})]
    flat = known_issues.notice(summ, None, "v2")                    # v2data: the files are v1's, so no engine page is said
    assert [x["where"] for x in flat["items"]] == ["The analysis deck", "The industry guide"] and "doc_pages" not in flat["items"][0]
    assert known_issues.digest(paged) != known_issues.digest(flat)  # their files are keyed apart


# ---------- the files ----------
@pytest.fixture(scope="module")
def batteries():
    """A small theme built and served under v2: (the dive served, the store holding its model, the readers)."""
    mem, comps, pages = theme()
    st = store.Store(store.MemoryBackend())
    readers = (D.Sources(TODAY, facts=pages.get), pages.get, None)
    mp = pytest.MonkeyPatch()
    mp.setattr(pipeline, "membership_for", lambda *a, **k: (mem, comps))
    mp.setattr(serve, "served_mode", lambda r, tid, env=None: serve.mode(r, tid, env))     # the environment's mode (no settings table)
    try:
        dive = serve.dive_for("IN", "Batteries", M, V1_DIVE, st, readers, V2)
    finally:
        mp.undo()
    return dive, st, readers


def test_an_engine_version_served_under_v2_is_drawn_from_its_own_documents_pdf_and_a_pptx_that_reopens(batteries):
    from pptx import Presentation
    dive, st, readers = batteries
    assert dive.get("engine_key") and dive.get("engine_served") in ("new", "good")
    for kind in files.KINDS:
        spec = files.document(files.model_of(dive, None, st), kind, *serve.words_for("IN", "Batteries", M, files.model_of(dive, None, st), readers))
        want = files.pages_of(spec)
        pdf = files.file_for(kind, "pdf", "IN", "Batteries", M, dive, None, store=st, readers=readers)
        assert pdf.startswith(b"%PDF") and pdf.count(b"/Type /Page\n") + pdf.count(b"/Type /Page\r") + pdf.count(b"/Type /Page ") >= 1
        pptx = files.file_for(kind, "pptx", "IN", "Batteries", M, dive, None, store=st, readers=readers)
        prs = Presentation(io.BytesIO(pptx))                     # opens cleanly
        assert len(prs.slides) == len(want)
        first = " ".join(sh.text_frame.text for sh in prs.slides[0].shapes if sh.has_text_frame)
        assert files.page_text(want[0]).split()[0] in first
        last = " ".join(sh.text_frame.text for sh in prs.slides[-1].shapes if sh.has_text_frame)
        # (changed on purpose, ui197: the file opens with v1's cover, unnumbered; the pages after it keep the grade's numbers)
        assert f"{len(want) - 1} / {len(want) - 1}" in last       # numbered as the file's own pages


def test_the_known_issues_line_and_last_page_carry_the_files_own_page_numbers(batteries):
    dive, st, readers = batteries
    model = files.model_of(dive, None, st)
    ki = known_issues.notice(_summ(model), known_issues.names_of(model), "v2", paged=True)
    spec = files.document(model, "analysis", *serve.words_for("IN", "Batteries", M, model, readers))
    plain = files.pages_of(spec)
    pages = files.pages_of(spec, ki)
    assert len(pages) == len(plain) + 1
    # (changed on purpose, ui197: the file opens with v1's cover, unnumbered, the notice's line on it; the pages after it are numbered as
    # the grade numbered them, so "page 2" of a finding is the page printed "2 / N")
    cover = files.page_text(pages[0])
    assert "Under review: 3 known issues, listed on the last page" in cover and " / " not in cover
    assert f"1 / {len(pages) - 1}" in files.page_text(pages[1])
    last = files.page_text(pages[-1])
    assert "KNOWN ISSUES" in last and f"{len(pages) - 1} / {len(pages) - 1}" in last           # its name in the small capitals
    assert "The analysis deck: pages 2 and 3" in last and "The industry guide: page 2" in last
    # a company named is looked up in the file's own pages (by the name the pages print)
    first = sorted(model.companies)[0]
    on = [i + 1 for i, p in enumerate(plain) if model.companies[first].company.name.split(" Ltd")[0] in files.page_text(p)]
    row = next(r for r in files.issue_rows(plain, ki) if r[0] == known_issues.PLAIN["M8"])
    assert (": page" in row[1]) == bool(on)
    # a Free plan's file: the mark on every page's foot
    marked = files.pages_of(spec, ki, mark="Made with StratLab · stratlab.studio · stratlab.studio/themes/in/batteries")
    assert all("Made with StratLab · stratlab.studio" in files.page_text(p) for p in marked)


def test_the_files_are_the_engines_with_an_engine_version_and_keyed_apart(kept):  # noqa: F811
    # (changed on purpose, rm199: every mode is the engine's; only a dive with no engine version served has no file)
    k = {"engine_key": "model:abc", "engine_served": "new"}
    part = files.key_part("IN", "Batteries", M, k, V2)
    assert part[:2] == ("render", "engine") and len(part) == 4
    for env in ({}, {"THEME_ENGINE": "shadow"}, {"THEME_ENGINE_THEMES": "IN:batteries=v2data"}, {"THEME_ENGINE": "last_good"}):
        assert files.key_part("IN", "Batteries", M, k, env) == part
    assert files.key_part("IN", "Batteries", M, {"engine_fallback": "not_ready", "engine_served": "none"}, V2) == ()
    assert files.key_part("IN", "Batteries", M, {"engine_fallback": "v1"}, V2) == ()
    assert files.file_for("analysis", "pdf", "IN", "Batteries", M, {}, None) is None


def _route(monkeypatch, env, drawn_body=b"%PDF-engine", fail=False):
    # (changed on purpose, rm199: v1's deck and guide builders are gone, so nothing of theirs is stood in; a v1 file would show in `made`)
    from app import computed
    from app.intel import theme_routes as T
    monkeypatch.setenv("THEME_ENGINE", "v1")
    monkeypatch.setenv("THEME_ENGINE_THEMES", env)
    put, made = [], []
    monkeypatch.setattr(computed, "put", lambda *a, **k: put.append((a, k)))
    monkeypatch.setattr(computed, "get", lambda *a, **k: None)
    monkeypatch.setattr(files, "file_for", lambda kind, fmt, *a, **k: made.append(f"engine-{kind}-{fmt}") or (None if fail else drawn_body))
    monkeypatch.setattr(T, "dive_of", lambda r, theme, m: {"as_of": "2026-12-15"})
    monkeypatch.setattr(T, "engine_dive", lambda r, theme, m, dive, profile=None: {**dive, "engine_key": "model:abc", "engine_served": "new",
                                                                                  "engine_grade": "A"})
    monkeypatch.setattr(T, "figures_waiting", lambda dive: 0)
    T.DECK_CACHE._d.clear()
    return T, put, made


def test_the_routes_serve_the_engines_file_under_every_mode(monkeypatch, kept):  # noqa: F811
    R = SimpleNamespace(IST=IST)
    m = {"sector": "Batteries", "generated_at": 1}
    T, put, made = _route(monkeypatch, "IN:batteries=v2")
    assert T.deck_file(R, "IN", "Batteries", m, {"id": "u"}, "pdf", False) == b"%PDF-engine"
    assert T.guide_file(R, "IN", "Batteries", m, {"id": "u"}, "pptx") == b"%PDF-engine"
    assert made == ["engine-analysis-pdf", "engine-guide-pptx"]
    (args, kw), = put                                     # the analysis deck kept in the shared store, with its engine gate
    assert "render" in args[1] and kw["meta"]["gate"]["engine"] and kw["meta"]["gate"]["items"]
    assert T.deck_file(R, "IN", "Batteries", m, {"id": "u"}, "pdf", False) == b"%PDF-engine" and len(made) == 2      # kept, not drawn again
    # (changed on purpose, rm199: v2data, shadow and the default drew v1's files; every mode is the engine's now)
    for env in ("IN:batteries=v2data", "IN:batteries=shadow", ""):
        T, put, made = _route(monkeypatch, env)
        assert T.deck_file(R, "IN", "Batteries", m, {"id": "u"}, "pdf", False) == b"%PDF-engine"
        assert T.guide_file(R, "IN", "Batteries", m, {"id": "u"}, "pdf") == b"%PDF-engine"
        assert made == ["engine-analysis-pdf", "engine-guide-pdf"] and all("render" in a[1] for a, _k in put)


def test_when_the_engine_cannot_draw_the_file_it_is_not_ready_and_nothing_is_kept(monkeypatch, kept):  # noqa: F811
    # (changed on purpose, rm199: v1's file was sent instead; now the deck and the guide are "not ready", never v1's)
    R = SimpleNamespace(IST=IST)
    m = {"sector": "Batteries", "generated_at": 1}
    T, put, made = _route(monkeypatch, "IN:batteries=v2", fail=True)
    with pytest.raises(T.DeckNotReady, match="deck isn't ready"):
        T.deck_file(R, "IN", "Batteries", m, {"id": "u"}, "pdf", False)
    with pytest.raises(T.DeckNotReady, match="industry guide isn't ready"):
        T.guide_file(R, "IN", "Batteries", m, {"id": "u"}, "pdf")
    assert not put and not T.DECK_CACHE._d and "v1-deck" not in made and "v1-guide" not in made
