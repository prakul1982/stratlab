"""F: the company's web page DocSpec (kind "company_web", company plan 2.1 "one model, two outputs", phase 4): the deck's own sections
from the same builders and the same model (docs/deck.py), so every id the page prints is the string the deck prints (parity P1, checked by
gates/run.parity) and the page shows every fact the deck shows. What differs is only where a section sits: on the page "What changed since
the last deck" comes first, right after the cover (a page has no "two pictures of a kind in a row" rule; the deck keeps it after the
findings, D3). What the price assumes (page 13) is in it only for COMPANY_ASSUMES_AUDIENCE (default admin), as in the deck; there the
page's sliders pick a cell of the same grid (frontend: CompanyAssumesSliders), never compute one.

Pure in the model: the same model and audience give the same DocSpec."""
from __future__ import annotations

from ...theme_engine.contracts import DocSpec
from ..contracts import CompanyModel
from . import deck

KIND = "company_web"


def order(sections: list) -> list:
    """The deck's sections with "changes" moved to just after the cover."""
    out = list(sections)
    ch = next((s for s in out if s.kind == "changes"), None)
    if ch is None:
        return out
    out.remove(ch)
    at = next((i + 1 for i, s in enumerate(out) if s.kind == "cover"), 0)
    out.insert(at, ch)
    return out


def build(model: CompanyModel, audience: str = "", unread: list[str] | None = None, spec: DocSpec | None = None) -> DocSpec:
    """The web page's DocSpec: `spec` (the deck's, drawn for the same audience) when given, else the deck's made here."""
    d = spec if spec is not None else deck.build(model, audience=audience, unread=unread)
    return DocSpec(kind=KIND, theme_id=d.theme_id, sections=order(list(d.sections)), header=dict(d.header), counts=dict(d.counts),
                   omitted=list(d.omitted))


def both(model: CompanyModel, audience: str = "", unread: list[str] | None = None) -> dict[str, DocSpec]:
    """{"company": the deck, "company_web": the page} from one run of the section builders."""
    d = deck.build(model, audience=audience, unread=unread)
    return {"company": d, KIND: build(model, spec=d)}
