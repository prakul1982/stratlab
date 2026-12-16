"""cdeck0 (company plan phase 0, section 3.3): the company engine's contracts skeleton, its committed JSON Schema and its stage versions."""
import json

import pytest
from pydantic import ValidationError

from app.company_engine import contracts as K
from app.company_engine import versions
from app.theme_engine import contracts as TK
from app.theme_engine import hashing

SRC = K.SourceRef(kind="page", ref="IN:TCS", hash="sha256:abc")


def fv(key, value, label="Mar 2026", end="2026-03-31"):
    return K.FigureValue(key=key, value=value, unit="₹ crore", period=K.Period(label=label, end=end, months=12), source=SRC)


def a_model() -> K.CompanyModel:
    flag = K.Flag(id="cfo_to_profit", group="cash", period=K.Period(label="Mar 2026", end="2026-03-31"), measure=fv("cfo_to_profit", 62.0),
                  facts=[K.FlagFact(text_template_id="cfo_to_profit.fact", slots={"years": 5},
                                    source=K.FlagSource(kind="statement", ref="IN:TCS:cashflow:Mar 2026", title="Cash flow statement"))],
                  industry=K.IndustryStanding(family="it_services", median=95.0, p10=70.0, p90=110.0, n=12, scope="family:it_services"),
                  standing="below_p10", rule=K.FlagRule(id="cfo_to_profit", version=1, threshold_text="under the family's p10"),
                  readings=K.Readings(one="This can mean customers were given longer to pay.", other="It can also mean sales were booked before cash came in."))
    return K.CompanyModel(
        header=K.CompanyHeader(symbol="TCS", region="IN", name="Tata Consultancy Services Ltd", exchange="NSE", industry_path=["IT", "IT services"],
                               family="it_services", family_evidence=[K.FamilyEvidence(kind="industry", text="IT - Software")], fye_month=3,
                               currency="INR", unit="₹ crore", engine_version=versions.ENGINE_VERSION, built_at="2026-12-16T00:00:00+00:00"),
        statements=K.Statements(years=[K.YearCol(label="Mar 2026", end="2026-03-31", months=12)], lines={"sales": [fv("sales", 255000.0)]},
                                capex_reported=[True], standalone={"sales": [fv("sales", 230000.0)]}, source=SRC),
        quarterly=K.Quarterly(quarters=[K.CompanyQuarter(period_end="2026-09-30", label="Sep 2026", sales=65000.0, opm=26.0, eps=35.1)],
                              seasonality=K.Seasonality(shares={"Q1": 24.0, "Q2": 25.0, "Q3": 25.5, "Q4": 25.5}, years=3)),
        ratios=K.Ratios(values={"sales_cagr_5y": fv("sales_cagr_5y", 11.0)}, series={"roe": [fv("roe", 51.0)]}),
        lens=K.CompanyLens(family="it_services", kpis=[K.LensKpi(id="attrition", name="Attrition", unit="%", status="not_disclosed")]),
        peers=K.Peers(basis="industry:IT services", members=[K.PeerMember(symbol="INFY", name="Infosys Ltd")]),
        management=K.Management(promises=[K.Promise(what="Margin band of 26-28%", result="met")]),
        ownership=K.Ownership(trades=[K.Trade(date="2026-11-02", kind="insider", side="bought")]),
        ratings=[K.Rating(date="2026-06-01", agency="CRISIL", action="reaffirm")],
        flags=[flag], data_gaps=[K.DataGap(section="segments", what="segment EBIT", why="not_disclosed")])


def test_a_company_model_round_trips_through_json_unchanged():
    m = a_model()
    d = K.to_json(m)
    back = K.from_json(K.CompanyModel, json.loads(json.dumps(d)))
    assert back == m and K.to_json(back) == d


def test_the_theme_engines_shapes_are_reused_unchanged():
    assert K.FigureValue is TK.FigureValue and K.SourceRef is TK.SourceRef and K.DocSpec is TK.DocSpec and K.GateReport is TK.GateReport
    assert issubclass(K.CompanyQuarter, TK.Quarter) and issubclass(K.CompanyEvent, TK.Event)
    assert TK.DocSpec(kind="company", theme_id="IN:TCS").kind == "company"


def test_unknown_fields_and_values_off_their_closed_sets_are_refused():
    with pytest.raises(ValidationError):
        K.CompanyHeader(symbol="X", region="IN", name="X", colour="red")
    with pytest.raises(ValidationError):
        K.Statements(lines={"salse": []})                                       # a line id typo
    with pytest.raises(ValidationError):
        K.Statements(standalone={"cfo": []})
    with pytest.raises(ValidationError):
        K.Ratios(values={"fair_value": fv("fair_value", 1.0)})
    with pytest.raises(ValidationError):
        K.Seasonality(shares={"Q5": 1.0})
    with pytest.raises(ValidationError):
        K.Trade(date="2026-01-01", kind="insider", side="gifted")
    with pytest.raises(ValidationError):
        K.Quarterly(quarters=[K.CompanyQuarter(period_end=None, label=str(i)) for i in range(14)])      # at most 13 quarters
    with pytest.raises(ValidationError):
        K.CompanyHeader(symbol="X", region="IN", name="X", fye_month=13)


def test_what_is_never_printed_has_no_place_in_the_model():
    # the management report card's score (plan 9.1): no field, so a view carrying one is refused
    with pytest.raises(ValidationError):
        K.Management(promises=[], score=72)
    # a held flag lives in the gate report only (X9)
    held = a_model().flags[0].model_copy(update={"state": "held", "held_why": "owner hold"})
    with pytest.raises(ValidationError):
        K.CompanyModel(header=a_model().header, flags=[held])
    # the company is never inside its own peers' median (K6)
    with pytest.raises(ValidationError):
        K.Peers(self_excluded=False)
    # a flag always carries both plain readings
    with pytest.raises(ValidationError):
        K.Readings(one="only one")


def test_defaults_are_never_shared_between_instances():
    a, b = K.CompanyModel(header=K.CompanyHeader(symbol="A", region="IN", name="A")), K.CompanyModel(header=K.CompanyHeader(symbol="B", region="IN", name="B"))
    a.statements.lines["sales"] = [fv("sales", 1.0)]
    a.data_gaps.append(K.DataGap(section="x", what="y", why="not_read_yet"))
    assert b.statements.lines == {} and b.data_gaps == []


def test_the_committed_json_schema_is_the_contracts_schema():
    assert K.SCHEMA_FILE.read_text(encoding="utf-8") == K.schema_text(), "run app.company_engine.contracts.write_schema()"
    sch = K.json_schema()
    assert set(sch) == {c.__name__ for c in K.ALL} and "CompanyModel" in sch
    assert "score" not in sch["Management"]["properties"] and set(sch["Management"]["properties"]) == {"promises", "changes"}


def test_a_model_hash_leaves_out_only_the_build_time():
    m = a_model()
    later = m.model_copy(update={"header": m.header.model_copy(update={"built_at": "2026-12-17T00:00:00+00:00"})})
    assert hashing.model_hash(m) == hashing.model_hash(later)
    other = m.model_copy(update={"header": m.header.model_copy(update={"prices_as_of": "2026-12-15"})})
    assert hashing.model_hash(m) != hashing.model_hash(other)


# ---------- versions ----------
def test_the_changelog_names_every_stage_version():
    assert versions.changelog_names_every_version() == []
    assert set(versions.COMPANY_STAGE_VERSION) == {"identity", "figures", "model", "flags", "narrative", "docspec", "layout", "gates"}


def test_a_company_stage_key_moves_with_its_version_and_never_meets_a_theme_key(monkeypatch):
    from app.theme_engine import versions as TV
    k = versions.key("model", ["sha256:a", "sha256:b"])
    assert k == versions.key("model", ["sha256:b", "sha256:a"])                 # order-free
    assert k != hashing.stage_key("model", TV.version("model"), ["sha256:a", "sha256:b"])
    monkeypatch.setitem(versions.COMPANY_STAGE_VERSION, "model", 2)
    assert versions.key("model", ["sha256:a", "sha256:b"]) != k
    assert versions.kind("figures") == "engine:company:figures"
    with pytest.raises(KeyError):
        versions.version("membership")
    with pytest.raises(KeyError):
        versions.kind("modle")
