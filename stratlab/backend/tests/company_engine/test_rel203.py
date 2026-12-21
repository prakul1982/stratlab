"""rel203: a click on a company's deck or page queues a lender's or insurer's earlier quarters once, even when the file is served as kept
(R201 queued them only while a build read the deck's inputs)."""
from app.company_engine import serve
from app.intel import sector_metrics


def test_a_click_asks_for_the_earlier_quarters_even_when_nothing_is_built(monkeypatch):
    asked = []
    monkeypatch.setattr(sector_metrics, "stored", lambda r, s: {"family": "bank", "metrics": {"gnpa": {"v": 1.1}}, "end": "2026-09-30"})
    monkeypatch.setattr(sector_metrics, "want_history", lambda r, s, piece, family="": asked.append((r, s, piece["family"])) or True)
    serve._want_history("IN", "HDFCBANK")
    assert asked == [("IN", "HDFCBANK", "bank")]


def test_the_ask_never_breaks_a_click(monkeypatch):
    def boom(r, s):
        raise RuntimeError("store down")
    monkeypatch.setattr(sector_metrics, "stored", boom)
    serve._want_history("IN", "HDFCBANK")          # no exception


def test_the_picker_asks_first(monkeypatch):
    asked = []
    monkeypatch.setattr(serve, "_want_history", lambda r, s: asked.append((r, s)))
    monkeypatch.setattr(serve, "_reads_first", lambda *a, **k: True)
    out = serve._pick("IN", "HDFCBANK", "HDFC Bank", store=None, builder=None, wait=0, runners=None)
    assert asked == [("IN", "HDFCBANK")] and isinstance(out, dict) and out.get("preparing")
