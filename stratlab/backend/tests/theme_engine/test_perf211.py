"""perf211 (the live US software build, 23 Dec: 794 s): a build keeps no company's figures in the shared store (each cost a row and a rewrite
of the kind's whole index, for a few milliseconds of work), and a slow build's log line says which stage took the time."""
from app import computed
from app.intel import theme_data as D
from app.theme_engine import pipeline, store
from tests.synthetic_themes_r27 import THEMES
from tests.test_theme1 import TODAY
from tests.theme_engine import r2b_fixtures as F


def _telecom():
    region, m, f, market = next(fn for n, fn in THEMES if n.startswith("telecom (US)"))()
    src = D.Sources(TODAY, facts=f.get, index_rows=lambda mk=market: mk)
    return region, m, f, src, D.build(region, m["sector"], m, src)


def test_a_build_writes_no_row_a_company(monkeypatch):
    region, m, f, src, v1 = _telecom()
    wrote, read = [], []
    monkeypatch.setattr(computed, "put", lambda kind, key, value, **kw: wrote.append(kind) or {"hk": "x"})
    monkeypatch.setattr(computed, "get", lambda kind, key, count=True: read.append(kind))
    b = pipeline.run(region, m["sector"], m, v1, src, f.get, None, store.Store(), built_at=F.WHEN)
    assert len(b.figures) >= 5 and "engine:figures" not in wrote + read
    # the same model as with every stage kept in memory
    st = store.Store(store.MemoryBackend(1000))
    kept = pipeline.run(region, m["sector"], m, v1, src, f.get, None, st, built_at=F.WHEN)
    assert kept.model_key == b.model_key and any(k == "engine:figures" for k, _ in st.backend._d)


def test_other_stages_are_still_kept(monkeypatch):
    wrote = []
    monkeypatch.setattr(computed, "put", lambda kind, key, value, **kw: wrote.append(kind) or {"hk": "x"})
    store.Store().put("model", ["a"], {"x": 1})
    store.Store().put("figures", ["a"], {"x": 1})
    assert wrote == ["engine:model"]


def test_a_build_times_its_stages():
    region, m, f, src, v1 = _telecom()
    b = pipeline.run(region, m["sector"], m, v1, src, f.get, None, store.Store(store.MemoryBackend(1000)), built_at=F.WHEN)
    assert set(b.took) == {"members", "companies", "operating measures", "documents", "events", "model", "checks"}
    assert all(v >= 0 for v in b.took.values())
