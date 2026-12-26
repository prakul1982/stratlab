"""F: the company's web page DocSpec (kind "company_web", company plan 2.1 "one model, two outputs", phase 4): the deck's own sections
from the same builders and the same model (docs/deck.py), so every id the page prints is the string the deck prints (parity P1, checked by
gates/run.parity) and the page shows every fact the deck shows, in the deck's order (deck241: but for
the pictures drawn for the deck alone, S.web_sections, whose filed figures are all in the blocks behind them). What the price assumes (page 13) is in it only for COMPANY_ASSUMES_AUDIENCE (default admin), as in the deck; there the
page's sliders pick a cell of the same grid (frontend: CompanyAssumesSliders), never compute one.

Pure in the model: the same model and audience give the same DocSpec."""
from __future__ import annotations

from ...theme_engine.contracts import DocSpec
from ...theme_engine.docs import spec as S
from ..contracts import CompanyModel
from . import deck

KIND = "company_web"


def build(model: CompanyModel, audience: str = "", unread: list[str] | None = None, spec: DocSpec | None = None) -> DocSpec:
    """The web page's DocSpec: `spec` (the deck's, drawn for the same audience) when given, else the deck's made here."""
    d = spec if spec is not None else deck.build(model, audience=audience, unread=unread)
    return DocSpec(kind=KIND, theme_id=d.theme_id, sections=S.web_sections(d.sections), header=dict(d.header), counts=dict(d.counts),
                   omitted=list(d.omitted))


def both(model: CompanyModel, audience: str = "", unread: list[str] | None = None) -> dict[str, DocSpec]:
    """{"company": the deck, "company_web": the page} from one run of the section builders."""
    d = deck.build(model, audience=audience, unread=unread)
    return {"company": d, KIND: build(model, spec=d)}
