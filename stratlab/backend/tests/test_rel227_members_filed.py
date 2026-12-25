"""Release 227 (analyst's F27: "Median gross margin 67.7%" on 5 of 79 US semiconductors): an opened theme's counted members have their filed lines
read in the idle turn, both markets, within a day's cap, with no AI."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app import db
from app.theme_engine.figures import members_filed as M
from app.theme_engine.lens import library

NOW = datetime(2026, 12, 24, 20, 0, tzinfo=timezone.utc)


@pytest.fixture
def kv(monkeypatch):
    rows, writes = {}, []
    monkeypatch.setattr(db, "get_setting", lambda k, *a: rows.get(k))
    monkeypatch.setattr(db, "set_setting", lambda k, v: (rows.__setitem__(k, v), writes.append(k)))
    monkeypatch.setattr(library, "family_for", lambda layer, theme: (layer.family, []))
    return writes


def _built(rows, family):
    return SimpleNamespace(membership=SimpleNamespace(name="T", layers=[SimpleNamespace(id="l", family=family, name="l")],
                                                      decisions=[SimpleNamespace(symbol=s, role=role, layer_id="l") for s, role, _ in rows]),
                           figures={s: SimpleNamespace(figures={"revenue": SimpleNamespace(value=v)}) for s, _, v in rows})


CHIPS = [("AMD", "core", 34.6), ("NVDA", "core", 215.9), ("AAPL", "adjacent", 416.0), ("SONY", "conglomerate_segment", 80.0)]


def test_counted_members_are_noted_largest_first_and_written_once(kv):
    assert M.note_theme("US", _built(CHIPS, "semiconductors"), NOW) == 3
    assert M._load(M.WANT_KEY) == {"US:NVDA": [0, "2026-12-24"], "US:SONY": [1, "2026-12-24"], "US:AMD": [2, "2026-12-24"]}
    M.note_theme("US", _built(CHIPS, "semiconductors"), NOW)
    assert kv == [M.WANT_KEY]
    # India: only families a measure is worked out for from the results filings
    assert M.note_theme("IN", _built([("ITC", "core", 1.0)], "fmcg"), NOW) == 1 and M.note_theme("IN", _built([("X", "core", 1.0)], ""), NOW) == 0


def test_a_few_a_turn_each_once_in_the_window_and_a_refused_one_never_holds_the_list(kv, monkeypatch):
    M.note_theme("US", _built(CHIPS, "semiconductors"), NOW)
    asked = []

    def read(region, sym, now):
        asked.append((region, sym))
        if sym == "NVDA":
            raise RuntimeError("busy")
        return {"kept": True}
    # (Release 228: a few companies a turn, stopping at its time)
    ticks = iter([0.0, 5.0, 25.0, 0.0])
    got = [M.tick(NOW, read, clock=lambda: next(ticks)), M.tick(NOW, read, clock=lambda: next(ticks)), M.tick(NOW, read)]
    assert asked == [("US", "NVDA"), ("US", "SONY"), ("US", "AMD")] and list(got[0]) == ["US:NVDA", "US:SONY"] and list(got[1]) == ["US:AMD"]
    assert got[0]["US:NVDA"].startswith("not read: RuntimeError") and got[2] == {}
    assert not M.due(NOW) and M.due(NOW + timedelta(days=M.EVERY_DAYS + 1))
    monkeypatch.setattr(M, "PER_DAY", 3)
    M.note_theme("IN", _built([("ITC", "core", 1.0)], "fmcg"), NOW)
    assert not M.due(NOW) and M.tick(NOW, read) == {} and M.due(NOW + timedelta(days=1))


def test_the_reads_are_the_decks_own_and_a_fresh_one_costs_nothing(kv, monkeypatch):
    from app.company_engine.figures import results_xbrl, us_lines
    asked = []
    monkeypatch.setattr(us_lines, "due", lambda s, now=None: s != "AMD")
    monkeypatch.setattr(us_lines, "refresh", lambda s, now=None: asked.append(s) or {"kept": True})
    monkeypatch.setattr(results_xbrl, "refresh", lambda r, s, now=None: asked.append(f"{r}:{s}") or {"kept": True})
    M.note_theme("US", _built(CHIPS, "semiconductors"), NOW)
    M.note_theme("IN", _built([("ITC", "core", 1.0)], "fmcg"), NOW)
    assert len(M.tick(NOW)) == 4
    assert sorted(asked) == ["IN:ITC", "NVDA", "SONY"] and M._load(M.STATE_KEY)["day"] == {"2026-12-24": 3}
