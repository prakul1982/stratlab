"""Release 236: a stop StratLab added is said wherever the rules run. The builder's own line is tested in frontend/unit/trader236.test.mjs."""
from app import library_seed, research
from app.models import GroupLiveReq, LiveStartReq, Strategy
from tests.test_notebooks import api  # noqa: F401  (fixture)


def _rules(sl=2.0):
    return Strategy(entry=[{"l": {"t": "price"}, "op": "gt", "r": {"t": "num", "v": 1}}], risk={"sl": sl})


def test_the_verdict_says_a_stop_the_idea_never_set_and_how_to_remove_it():
    note = research.assumed_stop_note({"mentioned": [], "answered": {}}, _rules())
    assert note.startswith("A 2% stop loss was applied by default, because the idea didn't set one.") and "remove it" in note
    assert research.assumed_stop_note({"mentioned": ["sl"]}, _rules()) is None            # the idea gave it
    assert research.assumed_stop_note({"answered": {"sl": 2}}, _rules()) is None          # the person chose it
    assert research.assumed_stop_note({"mentioned": []}, _rules(0)) is None               # there is none


def test_a_paper_session_can_be_told_the_stop_is_stratlabs_own():
    for req in (LiveStartReq, GroupLiveReq):
        assert req.model_fields["stopDefault"].default is False, req


def test_every_ready_made_rule_set_names_its_stop_in_the_words_the_try_out_shows():
    for slug, spec in library_seed.STRATEGIES.items():
        for market in ("IN", "US"):
            words = library_seed.rules_text(spec, market)
            assert words.startswith(spec["text"]) and "stop" in words.lower(), (slug, market)


def test_a_new_notebook_and_a_file_without_a_stop_have_none(api):  # noqa: F811
    """Release 240 (owner, 26 Dec 2026): no stop is added to a new idea; a stored row without the field keeps the 2 it always ran with."""
    from app import importer
    from app.models import Strategy
    nb = api.post("/notebooks", json={"name": "Blank"}).json()
    assert nb["strategy"]["risk"]["sl"] == 0
    rule = {"l": {"t": "price"}, "op": "xa", "r": {"t": "sma", "p": 50}}
    import json
    assert importer.from_json(json.dumps({"name": "x", "entry": [rule]}))["strategy"]["risk"]["sl"] == 0
    assert importer.from_json(json.dumps({"name": "x", "entry": [rule], "risk": {"tgt": 5}}))["strategy"]["risk"]["sl"] == 0
    assert importer.from_json(json.dumps({"name": "x", "entry": [rule], "risk": {"sl": 3}}))["strategy"]["risk"]["sl"] == 3
    assert Strategy(name="x", entry=[rule]).risk.sl == 2
