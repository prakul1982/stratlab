"""rel-r1 (release 1 integration): what the lanes left open, wired.

- the deck's and guide's keys carry the engine's mode and model only under v2data (v1 and shadow keys are v1's own);
- compat's quarter section is the model's: each counted member's latest quarter against the same quarter a year before, labelled from the
  period ends, in place of v1's (kept only when no member has the two quarters);
- the description index runs once a night, only while some theme is on the engine, from the re-check job's idle turn, and is on Admin."""
from datetime import datetime, timezone

from app.theme_engine import compat, nightly, serve, store
from tests.theme_engine.test_r1b_engine import built, theme


def test_deck_keys_carry_the_mode_and_the_model_of_every_theme():
    # (changed on purpose, rm199: every theme is served by the engine; v1 and shadow keys were v1's own)
    m = {"sector": "Batteries"}
    dive = {"engine_key": "model:sha256:abc"}
    assert serve.deck_key_part("IN", "Batteries", m, dive, {}) == ("engine", "v2", "model:sha256:abc")
    assert serve.deck_key_part("IN", "Batteries", m, dive, {"THEME_ENGINE": "shadow"}) == ("engine", "v2", "model:sha256:abc")
    env = {"THEME_ENGINE_THEMES": "IN:batteries=last_good"}
    assert serve.deck_key_part("IN", "Batteries", m, dive, env) == ("engine", "last_good", "model:sha256:abc")
    assert serve.deck_key_part("IN", "Batteries", m, {"engine_fallback": "not_ready"}, env) == ("engine", "last_good", "fallback:not_ready")
    assert serve.deck_key_part("US", "Batteries", m, dive, env) == ("engine", "v2", "model:sha256:abc")


def test_the_v2data_dive_names_the_model_it_was_made_from(monkeypatch):
    from app.theme_engine import pipeline
    from app.intel import theme_data as D
    from tests.test_theme1 import TODAY
    mem, comps, pages = theme()
    monkeypatch.setattr(pipeline, "membership_for", lambda *a, **k: (mem, comps))
    st = store.Store(store.MemoryBackend())
    got = serve.dive_for("IN", "Batteries", {"sector": "Batteries"}, {"layers": []}, st, (D.Sources(TODAY, facts=pages.get), pages.get, None),
                         {"THEME_ENGINE_THEMES": "IN:batteries=v2data"})
    assert got["engine_key"] == st.published("IN", "batteries")["model_key"]


def _with_quarters(pages):
    for i, (s, p) in enumerate(sorted(pages.items())):
        p["quarters"] = [{"quarter": q, "sales": 100.0 + 10 * k + i, "profit": 10.0 + k} for k, q in
                         enumerate(("Sep 2025", "Dec 2025", "Mar 2026", "Jun 2026", "Sep 2026"))]
    return pages


def test_the_quarter_section_is_the_models_labelled_by_period_end():
    mem, comps, pages = theme()
    b = built(mem, comps, _with_quarters(pages))
    v1 = {"sections": {"quarter": {"companies": [{"symbol": "X", "of": "Nov 2026 vs Nov 2025"}], "quarter": "Nov 2026"}}}
    dive = compat.model_to_dive(b.model, "IN", v1)
    q = dive["sections"]["quarter"]
    assert q["quarter"] == "Sep 2026" and dive["engine"]["quarter"] == "model"
    assert {c["of"] for c in q["companies"]} == {"Sep 2026 vs Sep 2025"} and len(q["companies"]) == 6
    ce0 = next(c for c in q["companies"] if c["symbol"] == "CE0")
    assert ce0["sales"] == round((140.0 / 100.0 - 1) * 100, 1) and ce0["profit"] == 40.0       # (14 / 10 - 1) * 100
    assert q["sales_up"] == 6 and q["profit_up"] == 6


def test_without_two_comparable_quarters_v1s_section_passes_through():
    mem, comps, pages = theme()
    b = built(mem, comps, pages)
    v1 = {"sections": {"quarter": {"companies": [], "quarter": "Sep 2026", "marker": "v1"}}}
    dive = compat.model_to_dive(b.model, "IN", v1)
    assert dive["sections"]["quarter"]["marker"] == "v1" and dive["engine"]["quarter"] == "v1"


NIGHT = datetime(2026, 12, 12, 22, 0, tzinfo=timezone.utc)          # 03:30 IST
DAY = datetime(2026, 12, 12, 6, 0, tzinfo=timezone.utc)             # 11:30 IST


def test_the_index_is_due_only_at_night_for_every_market(monkeypatch):
    # (changed on purpose, rm199: every theme is on the engine, so every market is indexed each night)
    from app import run_marks
    monkeypatch.setattr(run_marks, "status", lambda *a, **k: None)
    assert nightly.regions({}) == ["IN", "US"] and nightly.due(NIGHT, {}) == ["IN", "US"] and nightly.due(DAY, {}) == []
    monkeypatch.setattr(run_marks, "status", lambda *a, **k: "done")
    assert nightly.due(NIGHT, {}) == []


def test_a_night_runs_once_and_keeps_its_outcome(monkeypatch):
    from app import db, run_marks
    marks, kept = {}, {}
    monkeypatch.setattr(db, "get_setting", lambda k: marks.get(k) if k == nightly.RUN_KEY else kept.get(k))
    monkeypatch.setattr(db, "set_setting", lambda k, v: (marks if k == nightly.RUN_KEY else kept).__setitem__(k, v))

    class Idx:
        n = 42
    built_for = []
    env = {"THEME_ENGINE": "v2data"}
    out = nightly.tick(NIGHT, env, store=object(), build=lambda r, st: built_for.append(r) or Idx())
    assert out["companies"] == {"IN": 42, "US": 42} and built_for == ["IN", "US"]
    assert nightly.tick(NIGHT, env, store=object(), build=lambda r, st: built_for.append(r) or Idx()) is None     # once a night
    assert run_marks.read(nightly.RUN_KEY)["status"] == "done" and nightly.status()["companies"]["IN"] == 42
    row = nightly.admin_row()
    assert row["id"] == "engine-index" and row["schedule"] != "Off" and row["state"] == "ok"     # (changed on purpose, rm199: on for every market)
    assert row["run"] == [{"label": "Run now", "path": "/admin/theme-engine/index"}] and "42 companies" in row["log"][0]
