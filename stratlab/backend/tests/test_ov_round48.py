"""Release 266: a group counted by one of its businesses is said to be, beside its own whole figures, and every figure set against its part is that business's; who is
outside a theme; which companies are of no part; and what a part is said to hold."""
from __future__ import annotations

import copy

import pytest

from app import adds_up as A
from app.theme_engine import files
from app.theme_engine.docs import refs as R
from app.theme_engine.docs import spec as S
from app.theme_engine.model.build import by_segment
from app.theme_engine.narrative import text as T
from tests.theme_engine.test_wb211_workbook import _small


# ---------- a group counted by one of its businesses ----------
def _spec(model, kind):
    return files.document(model, kind, {}, None)


@pytest.fixture(scope="module")
def grouped():
    """Eight companies in two parts, the largest by its steel alone (a quarter of it)."""
    model, syms = _small(segs={0: 25.0, 5: 40.0})
    return model, syms


@pytest.mark.parametrize("kind", ["analysis", "web", "guide"])
def test_a_group_counted_by_a_business_adds_up_and_is_said_to_be(grouped, kind):
    """Two live themes had no build that passes (31 and 33 P0): the table at the back prints the group whole, its totals hold one business of it, and nothing said so."""
    model, syms = grouped
    spec = _spec(model, kind)
    assert [f"{x.section}/{x.block}: {x.what}" for x in A.faults(kind, spec)] == []
    assert [f for f in S.c5(S.DocSpec.model_validate(spec))] == [] == [f for f in S.c7(S.DocSpec.model_validate(spec))]
    if kind == "guide":
        return
    rows = {r["key"]: r for s in spec["sections"] for b in s["blocks"] if b.get("id") == "notes" for r in b["rows"]}
    assert {f"counted:{syms[0]}", f"counted:{syms[5]}"} <= set(rows)
    said = "".join(c["text"] for c in rows[f"counted:{syms[0]}"]["cells"]["means"])
    assert said.startswith("Counted by its Steel business: ") and "in no median" in said
    # without that line the totals do not come to what is printed, and the check still says so
    bare = copy.deepcopy(spec)
    for s in bare["sections"]:
        for b in s["blocks"]:
            if b.get("id") == "notes":
                b["rows"] = [r for r in b["rows"] if not str(r["key"]).startswith("counted:")]
    assert any("printed added up gives" in x.what for x in A.faults(kind, bare))


def test_what_stands_against_a_part_s_total_is_what_the_part_counts(grouped):
    """A group's whole sales stood beside "73.5%" of a part that sells less than they are."""
    model, syms = grouped
    s, t = syms[0], syms[1]
    assert R.in_part(model, t, "revenue") == f"co:{t}:revenue" and R.own_part(model, t) == ""
    assert R.in_part(model, s, "revenue") == f"co:{s}:counted:revenue" and R.own_part(model, s) == "Steel"
    name, rev, cap = by_segment(model)[s]
    assert name == "Steel" and rev == pytest.approx(R.value(model, f"co:{s}:revenue") / 4) and cap == pytest.approx(R.value(model, f"co:{s}:cap") / 4)
    assert R.value(model, f"co:{s}:share:a") == pytest.approx(rev / R.value(model, "layer:a:revenue:sum") * 100, abs=0.06)
    with pytest.raises(R.UnknownRef):
        R.resolve(model, f"co:{t}:counted:revenue")
    assert S.measure_of(f"co:{s}:counted:revenue") == S.measure_of(f"co:{t}:revenue") == "revenue"


def test_a_row_that_leaves_a_table_takes_its_bar_with_it():
    bar = lambda k: {"key": k}          # noqa: E731
    s = {"blocks": [{"id": "t", "kind": "table", "rows": [{"key": "a"}, {"key": "b"}]},
                    {"id": "v", "kind": "layer_bars", "meta": {"table": "t", "members": ["a", "b", "c"], "layers": [bar("a"), bar("b"), bar("c")], "dropped": []}},
                    {"id": "w", "kind": "layer_bars", "meta": {"table": "elsewhere", "members": ["c"], "layers": [bar("c")]}}]}
    A._with_their_table(s)
    assert s["blocks"][1]["meta"]["members"] == ["a", "b"] and s["blocks"][1]["meta"]["layers"] == [bar("a"), bar("b")]
    assert s["blocks"][2]["meta"]["members"] == ["c"]


# ---------- a sentence in spans is read whole ----------
@pytest.mark.parametrize("spans,whole", [
    ([{"text": "The line on "}, {"text": "A Co", "name": "A", "url": "https://x"}, {"text": " is from Wikipedia, CC BY-SA."}], True),
    ([{"text": "The lines on "}, {"text": "A Co", "name": "A"}, {"text": " and "}, {"text": "B Co", "name": "B"}, {"text": " are from Wikipedia, CC BY-SA."}], True),
    ([{"text": "Its largest business, "}, {"text": "A Co", "name": "A"}, {"text": " said, is sold on to"}], False),
    ([{"text": "The rest of the sales are of"}], False)])
def test_a_sentence_is_judged_whole_and_a_cut_one_still_fails(spans, whole):
    got = [t for _, t in S._span_texts(S.words("w", spans).rows, "w")]
    assert len(got) == 1 and (T.placeholder(got[0]) is None) is whole
