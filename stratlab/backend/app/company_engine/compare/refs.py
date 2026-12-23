"""F (feat207cmp): a comparison deck's printed number -> its id, and the one way from an id to its display string (C1: every number printed
names its id and the id reproduces it; C2: one id prints one string on the deck and on the web page). The API is the company engine's
docs/refs.py's (resolve, display, value, usable, UnknownRef, COUNT_REFS), so the theme engine's docs/spec helpers (ref_cell, safe_cell,
c1, c5) and the layout take this module as their `refs_module`.

An id here is one company's own id (docs/refs.py) with the company it is of after it: "<id>~<SYM>" when the id names a period
("st:sales@Mar 2026~TCS"), "<id>@~<SYM>" when it does not ("co:TCS:roe@~TCS"). So the measure a chart reads from an id (theme
docs/spec.measure_of: the part before "@") is the same for every company of the set, and one chart stays one measure (C7).

Two ids print otherwise than on a company's own deck, by rule: a multiple under SMALL_X, and a debt ratio (debt to equity, debt to
EBITDA) always, print two decimals ("0.04x" beside "0.20x", where one decimal would print "0.0x" beside "0.2x"), and the years of filings read print as a count ("2"). One id is the comparison's own, worked out here from two of the company's stored figures and never stored: "dhold:<category>@<from>><to>",
a holder category's change in percentage points between two quarters of the shareholding pattern (both are "hold:<quarter>@<category>").
Nothing else is computed."""
from __future__ import annotations

from dataclasses import dataclass, field

from ..contracts import CompanyModel
from ..docs import refs as CR

UnknownRef = CR.UnknownRef
Resolved = CR.Resolved
COUNT_REFS: dict[str, str] = {}     # a comparison prints no document-wide counts (C4 compares an empty set)
SEP = "~"


@dataclass
class CompareSet:
    """The companies compared, each its served CompanyModel, in the reader's order."""
    members: dict[str, CompanyModel]
    order: list[str] = field(default_factory=list)

    def __post_init__(self):
        if not self.order:
            self.order = list(self.members)

    @property
    def models(self) -> list[CompanyModel]:
        return [self.members[s] for s in self.order]


def ref(sym: str, inner: str) -> str:
    """The comparison's id of company `sym`'s own id `inner`."""
    return f"{inner}{SEP}{sym}" if "@" in inner else f"{inner}@{SEP}{sym}"


def split(r: str) -> tuple[str, str]:
    """(the company's own id, its symbol) of a comparison id; UnknownRef for one that names no company."""
    if not isinstance(r, str) or SEP not in r:
        raise UnknownRef(r)
    inner, _, sym = r.rpartition(SEP)
    if inner.endswith("@"):
        inner = inner[:-1]
    if not inner or not sym:
        raise UnknownRef(r)
    return inner, sym


def member(cs: CompareSet, sym: str) -> CompanyModel:
    m = cs.members.get(sym)
    if m is None:
        raise UnknownRef(sym)
    return m


def _hold_change(m: CompanyModel, inner: str) -> Resolved:
    cat, _, span = inner[len("dhold:"):].partition("@")
    a, _, b = span.partition(">")
    if cat not in CR.HOLD_FIELDS or not a or not b:
        raise UnknownRef(inner)
    x = CR.resolve(m, f"hold:{a}@{cat}")
    y = CR.resolve(m, f"hold:{b}@{cat}")
    if x.value is None or y.value is None or x.state != "ok" or y.state != "ok":
        return Resolved(None, "pts", "unavailable")
    return Resolved(round(float(y.value) - float(x.value), 2), "pts")


def resolve(cs: CompareSet, r: str) -> Resolved:
    inner, sym = split(r)
    m = member(cs, sym)
    if inner.startswith("dhold:"):
        return _hold_change(m, inner)
    x = CR.resolve(m, inner)
    if inner == "events:years" and isinstance(x.value, (int, float)) and abs(float(x.value) - round(float(x.value))) < 0.05:
        return Resolved(int(round(float(x.value))), "count")     # years of filings read, a count: "2", never "2.0"
    return x


SMALL_X = 0.095                 # a multiple under this prints two decimals ("0.04x"): at one it would print "0.0x" beside "0.2x"


def display(cs: CompareSet, r: str) -> str:
    from ...theme_engine.docs import fmt
    inner, sym = split(r)
    m = member(cs, sym)
    x = resolve(cs, r)
    if inner.startswith("dhold:") or inner == "events:years":
        return fmt.show(x.value, x.kind, x.state, x.unit)
    debt = "debt_equity" in inner or "debt_ebitda" in inner      # a debt ratio prints two decimals always: one column, one precision (L7)
    if x.kind == "x" and x.state == "ok" and isinstance(x.value, (int, float)) and (debt or abs(float(x.value)) < SMALL_X):
        v = float(x.value)
        return ("−" if v < 0 else "") + f"{abs(v):.2f}x" + (x.mark or "")
    return CR.display(m, inner)


def value(cs: CompareSet, r: str):
    try:
        return resolve(cs, r).value
    except UnknownRef:
        return None


def usable(cs: CompareSet, r: str) -> bool:
    """Whether the id resolves to a plain value."""
    try:
        x = resolve(cs, r)
    except UnknownRef:
        return False
    return x.value is not None and x.state == "ok"


def state(cs: CompareSet, r: str) -> str:
    """The id's state ("ok", "not_meaningful", "unavailable", ...), "" when it names nothing the model holds."""
    try:
        return resolve(cs, r).state
    except UnknownRef:
        return ""
