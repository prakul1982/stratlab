"""deep206deck: backend leftovers the deck review named.

- the sector-metrics worker's "earlier quarters" line counts the periods the read added to the piece's history; it counted the read's
  "earlier" list after with_history had taken it into the history, so it printed 0 on every read."""
from __future__ import annotations

from app import memguard
from app.intel import sector_metrics as S


def test_the_earlier_quarters_line_counts_the_periods_the_read_added(monkeypatch, capsys):
    was = {"family": "bank", "end": "2026-06-30", "metrics": {"gnpa_f": {"v": 1.17}}}
    store = {"BANKA": was}
    fresh = {"family": "bank", "kind": "x", "end": "2026-09-30", "metrics": {"gnpa_f": {"v": 1.11}},
             "earlier": [{"end": "2026-03-31", "metrics": {"gnpa_f": {"v": 1.24}}}, {"end": "2025-12-31", "metrics": {"gnpa_f": {"v": 1.3}}},
                         {"end": "2026-06-30", "metrics": {"gnpa_f": {"v": 1.17}}}], "earlier_why": ""}
    monkeypatch.setattr(S, "as_read", lambda region, sym: store.get(sym))      # live206: a new read adds to the piece as it was read
    monkeypatch.setattr(S, "_feeds", {"nse": lambda: object(), "sec": None})
    monkeypatch.setattr(S, "read_india", lambda *a, **k: dict(fresh))
    monkeypatch.setattr(S.computed, "put", lambda kind, k, got, **kw: store.__setitem__("BANKA", got))
    said = {}
    got = S.read("IN", "BANKA", "bank", kept=said)
    assert [h["end"] for h in got["history"]] == ["2026-06-30", "2026-03-31", "2025-12-31"]
    assert said == {"earlier": 2}                       # the June quarter was the piece's latest before: kept, not added
    assert "earlier" not in got and "earlier_kept" not in got   # the kept piece is as before
    assert S.new_periods(got, got) == 0 and S.new_periods(None, was) == 0
    store["BANKA"] = was
    monkeypatch.setattr(S, "hist_due", lambda piece, family: True)
    monkeypatch.setattr(memguard, "heavy", lambda name, force_release=False: __import__("contextlib").nullcontext())
    S._q[:] = [("IN", "BANKA", "bank", "hist")]
    S._worker["on"] = True
    S._work()
    assert "sector metrics earlier quarters: IN BANKA 2 earlier quarter(s) kept" in capsys.readouterr().out
