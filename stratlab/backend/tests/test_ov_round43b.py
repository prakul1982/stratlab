"""Release 261: a kept page printed under an earlier rounding, and the filings' own words on "What most investors miss"."""
import json
from types import SimpleNamespace as NS

from app import engine_door as D
from tests.test_ov_one_door import _entry, theme          # noqa: F401 - the fixture


def _cells(x):
    if isinstance(x, dict):
        if x.get("ref") and str(x.get("text") or "").startswith("₹"):
            yield x
        for v in x.values():
            yield from _cells(v)
    elif isinstance(x, list):
        for v in x:
            yield from _cells(v)


def test_an_earlier_releases_rounding_is_no_fault_of_a_kept_page(theme, monkeypatch, capsys):          # noqa: F811
    """26 lines told to Admin of one US theme: "prints '$5 m', the model gives '$4.5 m'". It is made again; nothing in it was wrong."""
    from app.theme_engine import served
    store, entry = _entry(theme)
    served._unfit.clear()
    told = []
    monkeypatch.setattr(D, "tell", lambda *a, **k: told.append(a))
    sums = [c for c in _cells(entry["dive"]) if c["ref"] == "theme:revenue:sum"]
    was = {c["text"] for c in sums}.pop()
    entry["dive"] = json.loads(json.dumps(entry["dive"], ensure_ascii=False).replace(was, f"₹{theme.aggregates['theme:revenue:sum'].value:.0f} cr"))
    assert not served.fit("IN", "t", entry, store=store) and not told
    entry["dive"]["docspec_web"]["sections"][1]["title"], entry["built"] = "A strong buy", 2.0
    # (changed on purpose, Release 266: a kept page is only built again, whatever the newest rules find in it; the log says what, and the new build's checks tell Admin)
    capsys.readouterr()
    assert not served.fit("IN", "t", entry, store=store) and not told and "kept page built again: IN t" in capsys.readouterr().out


def test_a_filings_words_beside_a_check_never_stop_on_a_joining_word():
    """VEDL's page of flags, refused for "Notice of the meeting of the equity shareholders to be held at"."""
    from app.company_engine.docs.sections import flags as F
    q = "Notice of the meeting of the equity shareholders to be held at"
    f = NS(id="auditor_change", company_said=NS(quote=q))
    ctx = NS(model=NS(header=NS(region="IN")))
    rows = F.said_table(ctx, [f], "x")
    rows = rows.rows if hasattr(rows, "rows") else rows["rows"]
    assert "to be held at" not in str(rows) and "equity shareholders to be held" in str(rows)
