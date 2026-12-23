"""Release 1 builder B: the engine's contracts, content hashing, the artifact store and the stage versions (plan rev 2, sections 3.4 and 6)."""
import json
from datetime import date

import pytest
from pydantic import ValidationError

from app.theme_engine import contracts as K
from app.theme_engine import hashing, store, versions


def a_model() -> K.ThemeModel:
    layer = K.LayerDef(id="l1", name="Room AC makers", family="durables", definition="Makers of room air conditioners", includes=["room AC"])
    co = K.Company(symbol="VOLTAS", region="IN", name="Voltas Ltd", industry_path=["Consumer Durables", "Household Appliances"],
                   segments=[K.Segment(name="Unitary cooling", share_pct=70.0)])
    dec = K.MembershipDecision(symbol="VOLTAS", role="core", layer_id="l1", confidence="high",
                               evidence=[K.Evidence(kind="description_quote", text="makes room air conditioners")], decided_by="rule")
    fig = K.CompanyFigures(symbol="VOLTAS", region="IN", piece_hash="sha256:abc",
                           figures={"revenue": K.FigureValue(key="revenue", value=12500.0, unit="₹ crore", period=K.Period(label="Mar 2026", end="2026-03-31", months=12))},
                           quarters=[K.Quarter(period_end="2026-09-30", label="Sep 2026", sales=3000.0)])
    agg = K.Aggregate(id="layer:l1:revenue:sum", metric="revenue", method="sum", value=12500.0, n=1, of=1, members=["VOLTAS"], scope="layer:l1")
    return K.ThemeModel(header=K.Header(theme_id="air-conditioners", region="IN", name="Air conditioners", engine_version=versions.ENGINE_VERSION,
                                        built_at="2026-12-11T00:00:00+00:00"),
                        layers=[K.ModelLayer(**{"def": layer}, members=["VOLTAS"], aggregate_ids=[agg.id])],
                        companies={"VOLTAS": K.ModelCompany(company=co, decision=dec, figures=fig)}, aggregates={agg.id: agg})


def test_every_contract_round_trips_through_json_unchanged():
    m = a_model()
    d = K.to_json(m)
    assert d["layers"][0]["def"]["name"] == "Room AC makers"           # the plan's field name, an alias of def_
    back = K.from_json(K.ThemeModel, json.loads(json.dumps(d)))
    assert back == m and K.to_json(back) == d


def test_an_unknown_field_or_a_value_off_its_closed_set_is_refused():
    with pytest.raises(ValidationError):
        K.MembershipDecision(symbol="X", role="maybe")
    with pytest.raises(ValidationError):
        K.FigureValue(key="pe", state="fine")
    with pytest.raises(ValidationError):
        K.Company(symbol="X", region="IN", name="X", colour="red")


def test_only_core_members_at_high_or_medium_confidence_are_counted():
    assert K.MembershipDecision(symbol="A", role="core", confidence="medium").counted()
    assert not K.MembershipDecision(symbol="A", role="core", confidence="low").counted()
    assert not K.MembershipDecision(symbol="A", role="supplier", confidence="high").counted()


def test_defaults_are_never_shared_between_instances():
    a, b = K.CompanyFigures(symbol="A"), K.CompanyFigures(symbol="B")
    a.figures["pe"] = K.FigureValue(key="pe", value=10.0)
    a.ops.kpis["beds"] = K.FigureValue(key="beds", value=1.0)
    assert b.figures == {} and b.ops.kpis == {}


def test_the_committed_json_schema_is_the_contracts_schema():
    assert K.SCHEMA_FILE.read_text(encoding="utf-8") == K.schema_text(), "run app.theme_engine.contracts.write_schema()"
    sch = K.json_schema()
    assert "ThemeModel" in sch and "def" in json.dumps(sch["ModelLayer"])


def test_a_content_hash_is_stable_and_order_free_and_changes_with_any_value():
    a = {"b": [1, 2.5, "x"], "a": {"z": None, "y": date(2026, 3, 31)}, "s": {3, 1, 2}}
    b = {"s": {2, 3, 1}, "a": {"y": "2026-03-31", "z": None}, "b": (1, 2.5, "x")}
    assert hashing.content_hash(a) == hashing.content_hash(b)
    # a fixed input's hash never moves between runs or machines
    assert hashing.content_hash({"a": 1, "b": [1.5, "₹"]}) == "sha256:" + __import__("hashlib").sha256('{"a":1,"b":[1.5,"₹"]}'.encode()).hexdigest()
    assert hashing.content_hash({"a": 1.0}) != hashing.content_hash({"a": 1.01})
    assert hashing.content_hash({"a": -0.0}) == hashing.content_hash({"a": 0.0})
    with pytest.raises(ValueError):
        hashing.content_hash({"a": float("nan")})


def test_a_model_hash_leaves_out_only_the_build_time():
    m = a_model()
    later = m.model_copy(update={"header": m.header.model_copy(update={"built_at": "2026-12-12T00:00:00+00:00"})})
    assert hashing.model_hash(m) == hashing.model_hash(later)
    other = m.model_copy(update={"header": m.header.model_copy(update={"prices_as_of": "2026-12-11"})})
    assert hashing.model_hash(m) != hashing.model_hash(other)


def test_a_stage_key_is_the_stage_its_version_and_the_inputs_in_any_order(monkeypatch):
    k = hashing.stage_key("figures", 1, ["sha256:b", "sha256:a"])
    assert k == hashing.stage_key("figures", 1, ["sha256:a", "sha256:b"])
    assert k != hashing.stage_key("figures", 2, ["sha256:a", "sha256:b"]) != hashing.stage_key("model", 1, ["sha256:a", "sha256:b"])
    s = store.Store(store.MemoryBackend())
    s.put("figures", ["sha256:a"], {"x": 1})
    assert s.get("figures", ["sha256:a"]) == {"x": 1}
    monkeypatch.setitem(versions.STAGE_VERSION, "figures", 99)        # a stage bump: nothing kept under the old version is found
    assert s.get("figures", ["sha256:a"]) is None


def test_the_store_builds_once_and_never_serves_a_value_whose_content_changed():
    s = store.Store(store.MemoryBackend())
    calls = []
    build = lambda: calls.append(1) or {"v": [1, 2, 3]}          # noqa: E731
    assert s.get_or_build("model", ["sha256:i"], build) == {"v": [1, 2, 3]}
    assert s.get_or_build("model", ["sha256:i"], build) == {"v": [1, 2, 3]} and len(calls) == 1
    k = s.key("model", ["sha256:i"])
    s.backend.get("engine:model", k)["value"]["v"].append(4)              # tampered in place
    assert s.get("model", ["sha256:i"]) is None


def test_a_large_value_is_kept_compressed_and_read_back_whole():
    s = store.Store(store.MemoryBackend())
    big = {"rows": [{"symbol": f"S{i}", "name": "x" * 200} for i in range(600)]}
    s.put("figures", ["sha256:big"], big)
    entry = s.backend.get("engine:figures", s.key("figures", ["sha256:big"]))
    assert "z" in entry and "value" not in entry
    assert s.get("figures", ["sha256:big"]) == big


def test_the_memory_backend_is_bounded():
    b = store.MemoryBackend(max_items=3)
    for i in range(5):
        b.put("k", str(i), {"hash": "", "value": i})
    assert len(b) == 3 and b.get("k", "0") is None and b.get("k", "4") is not None


def test_the_publish_pointer_names_the_last_model_that_passed():
    s = store.Store(store.MemoryBackend())
    assert s.published("IN", "ac") is None
    s.put_model("mk1", {"m": 1})
    s.publish("IN", "ac", "mk1", "sha256:m1", "B")
    assert s.published("IN", "ac")["model_key"] == "mk1" and s.get_model("mk1") == {"m": 1}


def test_the_shared_store_backend_spills_to_memory_when_the_store_refuses(monkeypatch):
    from app import computed
    monkeypatch.setattr(computed, "put", lambda *a, **k: None)
    monkeypatch.setattr(computed, "get", lambda *a, **k: None)
    s = store.Store(store.ComputedBackend())
    s.put("lens", ["sha256:q"], {"a": 1})          # (changed on purpose, admin209 after perf211: "figures" is never kept now)
    assert s.get("lens", ["sha256:q"]) == {"a": 1}


def test_every_stage_version_is_named_in_the_changelog():
    assert versions.changelog_names_every_version() == []
    with pytest.raises(KeyError):
        versions.version("figure")
