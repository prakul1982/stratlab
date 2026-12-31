"""ov252, step 6 (keep it): the nightly look at a changing sample of the finished decks (engine_nightly)."""
import contextlib
import json
from datetime import datetime, timedelta, timezone

import pytest

from app import db, engine_nightly as N, engine_watch

NIGHT = datetime(2026, 12, 30, 22, 30, tzinfo=timezone.utc)          # 4 AM in India


@pytest.fixture
def kept(monkeypatch):
    rows: dict = {}
    monkeypatch.setattr(db, "get_setting", lambda k: rows.get(k))
    monkeypatch.setattr(db, "set_setting", lambda k, v: rows.__setitem__(k, v))
    monkeypatch.setattr(db, "update_setting", lambda k, fn: rows.__setitem__(k, fn(rows.get(k))))
    engine_watch._said.clear()
    engine_watch._open.update(at=0.0, d=None)
    yield rows
    engine_watch._said.clear()
    engine_watch._open.update(at=0.0, d=None)


def _rows(themes=9, companies=40):
    one = lambda kind, i: {"kind": kind, "region": ("IN", "US")[i % 2], "id": f"{kind[0]}{i}", "name": f"{kind} {i}", "key": "k", "served": "new", "since": "2026-12-30T00:00:00+00:00", "why": ""}      # noqa: E731
    return [one("theme", i) for i in range(themes)] + [one("company", i) for i in range(companies)]


OK = {"n": 0, "codes": [], "more": []}


def test_it_runs_once_a_night_and_only_at_night(kept):
    looked = []
    look = lambda x, store: looked.append(x["id"]) or OK          # noqa: E731
    assert N.tick(NIGHT - timedelta(hours=8), store=1, rows=_rows(), looker=look) is None and not looked
    st = N.tick(NIGHT, store=1, rows=_rows(), looker=look)
    assert st["done"] and len(looked) == N.THEMES + N.COMPANIES == st["looked"]
    assert N.tick(NIGHT + timedelta(minutes=20), store=1, rows=_rows(), looker=look) is None and len(looked) == st["looked"]


def test_the_sample_changes_every_night_and_comes_round_to_every_deck_of_both_markets(kept):
    nights = []
    for d in range(4):
        got: list = []
        N.tick(NIGHT + timedelta(days=d), store=1, rows=_rows(), looker=lambda x, store: got.append(x["id"]) or OK)
        nights.append(got)
    assert not set(nights[0]) & set(nights[1])
    assert {x for n in nights for x in n} == {x["id"] for x in _rows()}
    assert {("IN", "US")[int(x[1:]) % 2] for x in nights[0]} == {"IN", "US"}


def test_it_stops_when_the_nights_time_is_spent(kept, monkeypatch):
    clock = iter(range(0, 10_000, 50))                                # every look takes 50 seconds of work
    monkeypatch.setattr(N.time, "thread_time", lambda: float(next(clock)))
    st = N.tick(NIGHT, store=1, rows=_rows(), looker=lambda x, store: OK)
    assert st["done"] and st["looked"] == 4 and st["skipped"] == N.THEMES + N.COMPANIES - 4 and "left for another night" in N.words(st)


def test_it_gives_way_to_another_job_and_goes_on_where_it_stopped(kept):
    seen = []

    @contextlib.contextmanager
    def turn(words):
        if len(seen) == 3:
            raise RuntimeError("the turn is wanted")
        yield
    look = lambda x, store: seen.append(x["id"]) or OK          # noqa: E731
    with pytest.raises(RuntimeError):
        N.tick(NIGHT, turn=turn, store=1, rows=_rows(), looker=look)
    assert N.due(NIGHT)
    st = N.tick(NIGHT + timedelta(minutes=15), store=1, rows=[], looker=look)
    assert st["done"] and len(seen) == len(set(seen)) == N.THEMES + N.COMPANIES


def test_companies_of_the_nights_themes_take_half_the_places_at_the_most(kept):
    looked = []

    def look(x, store):
        looked.append(x)
        return {**OK, "more": [(f"m{x['id']}{i}", f"Member {i}") for i in range(9)] if x["kind"] == "theme" else []}
    N.tick(NIGHT, store=1, rows=_rows(), looker=look)
    cos = [x for x in looked if x["kind"] == "company"]
    assert len(cos) == N.COMPANIES and sum(1 for x in cos if x.get("member")) == N.COMPANIES // 2


def test_a_deck_served_from_an_older_version_for_days_is_listed_until_it_is_not(kept):
    rows = _rows(2, 0)
    rows[0].update(name="Gold miners", served="good", since="2026-12-20T00:00:00+00:00", why="the new build has 2 P0")
    N.tick(NIGHT, store=1, rows=rows, looker=lambda x, store: OK)
    got = engine_watch.rows()
    assert [(x["name"], x["part"]) for x in got] == [("Gold miners", "served")] and "older version is served since 2026-12-20" in got[0]["words"]
    rows[0]["served"] = "new"
    N.tick(NIGHT + timedelta(days=1), store=1, rows=rows, looker=lambda x, store: OK)
    assert not engine_watch.rows()


# ---------- a real theme and a real company ----------
@pytest.fixture(scope="module")
def theme():
    from tests.theme_engine import r2b_fixtures as F
    return F.golden("cement")[0]


class _Store:
    def __init__(self, model):
        from app.theme_engine.contracts import to_json
        self.d = to_json(model)

    def get_model(self, key):
        return json.loads(json.dumps(self.d))


X = {"kind": "theme", "region": "IN", "id": "cement", "name": "Cement", "key": "k"}


def test_a_themes_served_version_is_made_and_checked_again_and_a_wrong_total_reaches_admin(kept, theme, monkeypatch):
    from app.intel import theme_routes
    monkeypatch.setattr(theme_routes, "kept_about", lambda r: (lambda s: None))
    got = N.look(X, _Store(theme))
    assert got["n"] == 0, got
    assert got["more"] and not engine_watch.rows()
    agg = dict(theme.aggregates)
    a = agg["theme:revenue:sum"]
    agg["theme:revenue:sum"] = a.model_copy(update={"value": a.value * 1.5})
    bad = N.look(X, _Store(theme.model_copy(update={"aggregates": agg})))
    assert bad["n"] and "F10" in bad["codes"]
    rows = {x["part"]: x for x in engine_watch.rows()}
    assert rows[N.PART]["how"] == "refused"
    assert all(p.endswith(", a line left out") and x["codes"] == ["Z9"] for p, x in rows.items() if p != N.PART)          # the document's own check of its totals (adds_up)
    assert N.look(X, _Store(theme))["n"] == 0 and not engine_watch.rows()          # it closes when the same check passes


def test_a_company_is_built_from_what_is_stored_and_nothing_is_asked_for_or_kept(kept, monkeypatch):
    from app.company_engine import inputs as I, serve
    from app.company_engine.model import build as MB
    from app.intel import sector_metrics
    from tests.company_engine import cdeck1a_fixtures as FX
    slug = next(s for s in FX.slugs() if FX.companies()[s]["symbol"] == "MARUTI")
    asked = []
    monkeypatch.setattr(sector_metrics, "want_history", lambda *a, **k: asked.append(a))
    monkeypatch.setattr(serve, "inputs_empty", lambda r, s: False)
    monkeypatch.setattr(I, "collect", lambda r, s, today=None, wants=True: asked.append("wants") if wants else FX.golden(slug))
    real = serve.build
    monkeypatch.setattr(serve, "build", lambda r, s, store, inputs: real(r, s, store, built_at="2026-12-16T00:00:00+00:00", inputs=inputs, readers=MB.Readers()))
    got = N.look({"kind": "company", "region": "IN", "id": "MARUTI", "name": "Maruti Suzuki", "key": ""}, None)
    assert got["n"] == 0 and not asked and not engine_watch.rows(), engine_watch.rows()
    monkeypatch.setattr(serve, "build", lambda *a, **k: 1 / 0)
    assert N.look({"kind": "company", "region": "IN", "id": "MARUTI", "name": "Maruti Suzuki", "key": ""}, None)["codes"] == ["ZeroDivisionError"]
    assert engine_watch.rows()[0]["how"] == "crashed"


def test_no_ai_is_called_from_it():
    import inspect
    src = inspect.getsource(N)
    assert "asker" not in src and "_ask" not in src and "ai_" not in src


def test_it_has_its_row_in_admin_and_its_place_in_the_idle_turn(kept):
    import inspect
    from app.intel import theme_recheck
    assert "engine_nightly.tick(turn=_turn)" in inspect.getsource(theme_recheck.Job.tick)
    N.tick(NIGHT, store=1, rows=_rows(), looker=lambda x, store: {**OK, "n": 1, "codes": ["F10"]} if x["id"] == "t0" else OK)
    row = N.admin_row()
    assert row["id"] == "engine-nightly" and row["state"] == "warn" and "theme 0 (IN): F10" in row["error"]
