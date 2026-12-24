"""rel218: (1) a large theme model is written, hashed and read back in pieces, byte for byte as before (the live stall watch, 24 Dec: the server
stood still 4 s and more while one model was written whole); (2) statements kept before Release 217's readers are read again at the company's
next click, and a deck or workbook begun before they were stored is not served after."""
import json
import time

import pytest

from app import main
from app.company_engine import inputs, serve
from app.company_engine.figures import keep
from app.theme_engine import hashing as H
from app.theme_engine.contracts import ModelCompany, ThemeModel, from_json, to_json
from app.theme_engine.docs.sections import guide
from tests.company_engine import cdeck1a_fixtures as FX
from tests.theme_engine import r2b_fixtures as F


def whole(x) -> bytes:
    return json.dumps(x, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


@pytest.fixture(scope="module")
def model():
    m, _ = F.golden("us-software")
    assert len(m.companies) > H.PIECE_ITEMS
    return m


def test_a_model_in_pieces_is_the_same_bytes(model):
    old = model.model_dump(mode="json", by_alias=True)
    new = to_json(model)
    assert new == old and list(new) == list(old) and list(new["companies"]) == list(old["companies"])
    assert H.canonical(model) == whole(H._plain(old))
    bare = {**H._plain(old), "header": {k: v for k, v in old["header"].items() if k != "built_at"}}
    import hashlib
    assert H.model_hash(model) == "sha256:" + hashlib.sha256(whole(H._plain(bare))).hexdigest()
    assert from_json(ThemeModel, new) == ThemeModel.model_validate(old) == model


@pytest.mark.parametrize("x", [{}, [], {"b": 1, "a": {}}, [[], {}, None], {"é": ["₹", 1.5, -2, True, None, {"z": [1, [2, [3, {"q": "\"\\"}]]]}]}, "a", 0, None])
def test_any_value_in_pieces_is_the_same_bytes(x):
    assert H._dumped(x) == whole(x)


def test_a_figure_that_is_not_a_number_is_still_refused():
    for depth in ({"a": float("nan")}, {"a": {"b": {"c": {"d": [float("inf")]}}}}):
        with pytest.raises(ValueError):
            H.canonical(depth)


def test_no_piece_is_a_whole_model(model, monkeypatch):
    took = []
    text = H._text
    monkeypatch.setattr(H, "_text", lambda p: took.append(len(s := text(p))) or s)
    raw = H._dumped(H._plain(model))
    assert max(took) < len(raw) / 20
    dumped = []
    real = ModelCompany.model_dump
    monkeypatch.setattr(ModelCompany, "model_dump", lambda self, **kw: dumped.append(1) or real(self, **kw))
    to_json(model)
    assert len(dumped) == len(model.companies)                       # a company at a time, never all of them in one call


class Kept:
    def __init__(self, piece=None):
        self.piece, self.puts = piece, 0

    def get(self, region, symbol):
        return self.piece

    def put(self, region, symbol, value):
        self.piece, self.puts = value, self.puts + 1
        return True


def test_an_older_reader_s_piece_is_read_and_kept_again(monkeypatch):
    st = Kept()
    assert keep.keep("IN", "EXAMPLE", FX.screener_page(), store=st) and st.piece["reader"] == keep.READER and st.puts == 1
    assert keep.keep("IN", "EXAMPLE", FX.screener_page(), store=st) is None and st.puts == 1          # the same figures: not written again
    monkeypatch.setattr(inputs, "long_piece", lambda r, s: st.piece)
    assert main._long_held("IN", "EXAMPLE")
    old = {k: v for k, v in st.piece.items() if k != "reader"}                                       # kept before Release 218
    st.piece = old
    assert not main._long_held("IN", "EXAMPLE")
    assert keep.keep("IN", "EXAMPLE", FX.screener_page(), store=st) and st.puts == 2                   # the same figures, today's readers: once
    assert main._long_held("IN", "EXAMPLE") and st.piece["hash"] == old["hash"]


def test_a_build_begun_before_the_statements_were_stored_is_made_again(monkeypatch):
    monkeypatch.setattr(serve, "_clicks", type(serve._clicks)())
    monkeypatch.setattr(serve, "keep", lambda *a, **k: None)
    monkeypatch.setattr(keep, "_landed", {})
    made = []
    build = lambda r, s, st: made.append(1) or len(made)                                             # noqa: E731
    assert serve._built_for_click("IN", "EXAMPLE", object(), build, 10) == 1
    assert serve._built_for_click("IN", "EXAMPLE", object(), build, 10) == 1                           # served from the first build
    time.sleep(0.02)
    keep.keep("IN", "EXAMPLE", FX.screener_page(), store=Kept())
    assert keep.landed_at("IN", "EXAMPLE") and not keep.landed_at("IN", "OTHER")
    time.sleep(0.02)
    assert serve._built_for_click("IN", "EXAMPLE", object(), build, 10) == 2
    assert serve._built_for_click("IN", "EXAMPLE", object(), build, 10) == 2


def test_the_rules_cards_stand_in_even_rows():
    assert [guide._cols(n) for n in (2, 3, 4, 5, 6)] == [2, 3, 2, 3, 3]


def test_the_money_arrows_say_what_the_figures_say(model, monkeypatch):
    """The live Biotech page: "tax and dividends, from a median net margin of -4.3%" and "interest, on a median debt of 0.0x equity"."""
    from app.theme_engine.docs.sections import depth
    from app.theme_engine.docs.sections.base import Ctx
    ctx = Ctx(model, "web")
    said = lambda: [f["text"][0]["text"] for f in depth._maker_flow(ctx)[1][1:]]                       # noqa: E731
    real = depth.raw
    fig = {"theme:ebitda:weighted": 20.0, "theme:debt_equity:median": 0.4, "theme:net:median": 8.0}
    monkeypatch.setattr(depth, "usable", lambda c, r: True)
    monkeypatch.setattr(depth, "raw", lambda c, r: fig[r] if r in fig else real(c, r))
    assert said() == ["running costs, leaving an EBITDA margin of ", "interest, on a median debt of ", "tax and dividends, from a median net margin of "]
    fig.update({"theme:ebitda:weighted": -12.0, "theme:debt_equity:median": 0.02, "theme:net:median": -4.3})
    assert said() == ["running costs above revenue, an EBITDA margin of ", "interest; the median company has almost no debt",
                      "tax; the median net margin is a loss, "]
    assert "left after running costs" not in "".join(x.get("text", "") for x in depth._maker_flow(ctx)[2])
    monkeypatch.setattr(depth, "usable", lambda c, r: r == "theme:revenue:sum")
    assert said() == ["running costs", "interest on what they borrow", "tax and dividends, from the profit"]
