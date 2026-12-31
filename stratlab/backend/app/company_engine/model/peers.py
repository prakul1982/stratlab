"""C: the company's peer set and its medians (company plan 3.3 "Peers", page 11; gate K6; owner decision 2).

Phase 1's basis is the industry: the peers the stored index lists for the company (company_tables' peers: same industry, market value
between a twentieth and 20 times its own, nearest first), with the basis named ("industry:<the most specific industry name>"). The theme
layer's basis (the layer's published aggregates when the company is counted there) is phase 2.

Each peer's figures are the theme engine's figures of its stored page (theme_engine/figures/company.company_figures, called), read with
`peer_facts(symbol)` (the stored public page in production, `production_peer_facts`; a test's or a capture's own reader).

us211, one rule for every page (Exxon's deck said "against the median of its 4 peers" on one page and gave none on another; Apple's six
peers with a P/E were "too few": a peer was listed by its industry and counted by its family, another list): a peer is a company of the set
that files the same kind of accounts (`kind_of`: a lender beside lenders, an insurer beside insurers, any other company beside the others)
and has figures; every peer listed is counted. A median of a measure is made from MIN_PEERS or more peers that have it, the theme engine's
house rule (aggregates.median, its one writer of a median; F7 bounds applied by the figures stage); with fewer it is not made and the page says how many have
it. The company is never in its own peers' median (`self_excluded`).

cfix191 (the live MARUTI deck: its own ROCE and ROE "–" beside its peers', every peer's five-year sales growth "–", no scorecard on its
findings page): a peer's figures and the peers' medians are kept under the company's own ids (contracts.RATIO_IDS: "sales_cagr_5y",
"ebitda_margin", "net_margin", "profit_cagr_5y", ...), the ids every page and the company's own figures are read by, never under the theme
engine's row keys ("sales_5y", "ebitda", "net", ...), which no page asked for (`OWN_KEY`). The five-year profit growth is kept too, the
family median "What the price assumes" prints beside the company's five years."""
from __future__ import annotations

from typing import Callable

from ...theme_engine import hashing
from ...theme_engine.contracts import FigureValue, SourceRef
from ...theme_engine.figures.rows import NOT_FOR_LENDERS
from ...theme_engine.model import aggregates
from ..contracts import DataGap, PeerMember, Peers
from ..family import INSURER_FAMILIES, LENDER_FAMILIES, by_industry, industry_path
from .ratios import no_margin

MIN_PEERS = 3
MAX_PEERS = 15
METRICS = ("cap", "revenue", "sales_3y", "sales_5y", "profit_3y", "profit_5y", "ebitda", "net", "roce", "roe", "debt_equity", "pe", "pb",
           "ev_ebitda", "div_yield")
# the theme engine's row key of a figure -> the company's own id of the same measure (contracts.RATIO_IDS); the others are the same id
OWN_KEY = {"sales_3y": "sales_cagr_3y", "sales_5y": "sales_cagr_5y", "profit_3y": "profit_cagr_3y", "profit_5y": "profit_cagr_5y",
           "ebitda": "ebitda_margin", "net": "net_margin"}


def own_key(k: str) -> str:
    """The company's own id of a peer figure's theme row key ("sales_5y" -> "sales_cagr_5y"; "roce" -> "roce")."""
    return OWN_KEY.get(k, k)


def basis_of(inputs: dict) -> str:
    p = inputs.get("peers") if isinstance(inputs.get("peers"), dict) else {}
    path = industry_path(inputs)
    if str(p.get("basis") or "industry").split("_")[0] in ("industry", "sector"):          # the exchange's industry (India)
        return f"industry:{path[-1]}" if path else "industry:"
    return str(p.get("basis"))


def us_words(region: str, sym: str) -> str:
    """R211: a US peer's own words (its stored document read's summary and segments, its earnings release's "About"), which tell the businesses one SEC industry name covers apart."""
    if region != "US":
        return ""
    try:
        from ... import deepdive
        b = (deepdive.stored(f"US:{sym}") or {}).get("business") or {}
        segs = "; ".join(str(s.get("name") or "") for s in b.get("segments") or [] if isinstance(s, dict))
        from ...intel import us_release
        about = (us_release.stored(sym) or {}).get("about") or ""
        return f"{b.get('summary') or ''}\n{about}\n{segs}"
    except Exception as e:                      # a store down: placed by its industry's name alone
        print("company peers: words not read:", sym, type(e).__name__, str(e)[:100])
        return ""


def kind_of(family: str, facts: dict | None = None) -> str:
    """The kind of accounts a company files: "insurer", "lender" or "company" (its page's own mark first, then its family)."""
    if family in INSURER_FAMILIES:
        return "insurer"
    return "lender" if (facts or {}).get("bank") or family in LENDER_FAMILIES else "company"


def _year_debt(figs: dict[str, FigureValue], facts: dict) -> None:
    """rel225: a peer's debt to equity at its financial year's end, as the company's own beside it is (the stored page's is on the latest half-year's
    balance sheet), where the page keeps the year's borrowings and equity."""
    from ... import stock_pages as sp
    last = next((y for y in reversed(facts.get("years") or []) if isinstance(y, dict) and str(y.get("year") or "").upper() != "TTM"), {})
    d, w, fv = sp._num(last.get("debt")), sp._num(last.get("worth")), figs.get("debt_equity")
    if fv is not None and fv.usable() and d is not None and w and w > 0:
        figs["debt_equity"] = fv.model_copy(update={"value": round(d / w, 4), "flags": [*fv.flags, "worked out: borrowings over net worth at the year's end"]})


def _member(sym: str, name: str, region: str, facts: dict | None) -> PeerMember:
    """One peer with its figures (the theme engine's, of its stored page) and its own family; a US peer named as every US company is
    (R211: stock_pages.proper_name)."""
    name = name or str((facts or {}).get("name") or "")
    if region == "US" and name:
        from ... import stock_pages
        name = stock_pages.proper_name(name, sym) or name
    if not isinstance(facts, dict) or not facts:
        return PeerMember(symbol=sym, name=name)
    from ...theme_engine.figures import company as fig_company
    from ...theme_engine.figures.facts import Piece
    fam = by_industry([str(x) for x in facts.get("industry") or [] if x], region, us_words(region, sym))
    family = fam[0] if fam else ""
    h = hashing.content_hash({"region": region, "symbol": sym, "facts": facts})
    try:
        cf = fig_company.company_figures(region, sym, Piece(symbol=sym, region=region, facts=facts, hash=h), family)
    except Exception as e:                      # a peer page that can't be read: listed with no figures, never counted
        print("company peers: figures not read:", sym, type(e).__name__, str(e)[:100])
        return PeerMember(symbol=sym, name=name, family=family)
    from ...stock_pages import close_day
    from ...theme_engine.figures.bounds import from_a_tiny_base
    tiny = {own_key(k) for k in METRICS if k in cf.figures and from_a_tiny_base(k, cf.figures[k].value)}
    figs = {own_key(k): cf.figures[k].model_copy(update={"key": own_key(k)}) for k in METRICS if k in cf.figures}
    for k in tiny:                                 # ov r36 (B2Gold's "+289.8%" beside a company whose own such growth is n.m.): the company's own rule for its peers too
        figs[k] = figs[k].model_copy(update={"state": "not_meaningful", "value": None})
    _year_debt(figs, facts)
    for k in ("ebitda_margin", "net_margin"):       # ov252 (Camp4 beside Altimmune: "−2,297.1%"): the company's own rule for its peers too
        if k in figs and no_margin(figs[k].value):
            figs[k] = figs[k].model_copy(update={"state": "not_meaningful", "value": None})
        elif k in figs and figs[k].state == "not_meaningful" and (figs[k].value or 0) < 0:
            # ov r1 (MeiraGTx: its own −114.8% beside a median of 0.3%, every peer that lost more than its sales left out as n.m.): the same bound for both
            figs[k] = figs[k].model_copy(update={"state": "ok"})
    return PeerMember(symbol=sym, name=name, family=family, figures=figs,
                      source=SourceRef(kind="page", ref=f"{region}:{sym}", hash=h, as_of=str(facts.get("built_at") or "")[:10] or None),
                      price_at=close_day(facts))


def _one_set_of_accounts(me: PeerMember, members: list[PeerMember]) -> dict[str, str]:
    """ov r1 (Erayak: Rantizo and SKK Holdings, one filer under its new and its old symbol, both among ten peers and twice in the median): {a peer whose
    stored accounts are another's: that other}, by the theme engine's own rule (consolidation.same_accounts); the company itself is always the one kept."""
    from types import SimpleNamespace
    from ...theme_engine.figures import consolidation
    of = {m.symbol: SimpleNamespace(figures={"revenue": m.figures.get("revenue"), "ebitda": m.figures.get("ebitda_margin"), "net": m.figures.get("net_margin"),
                                             "cap": m.figures.get("cap")}) for m in [*members, me] if m.figures.get("revenue") is not None}
    whole = {m.symbol: m.figures for m in [*members, me]}

    def other_returns(a: str, b: str) -> bool:          # one set of accounts has one return on equity and on capital
        x, y = whole[a], whole[b]
        return any(x.get(k) is not None and y.get(k) is not None and x[k].usable() and y[k].usable() and abs(x[k].value - y[k].value) > 0.2 for k in ("roe", "roce"))
    same = {a: b for a, b in consolidation.same_accounts(set(of), of).items() if not other_returns(a, b)}
    if me.symbol in same:
        top = same.pop(me.symbol)
        same = {**{s: me.symbol if k == top else k for s, k in same.items()}, top: me.symbol}
    return same


def peer_set(inputs: dict, family: str, lender: bool, peer_facts: Callable[[str], dict | None] | None = None) -> tuple[Peers, list[DataGap]]:
    region, sym = str(inputs.get("region") or ""), str(inputs.get("symbol") or "")
    p = inputs.get("peers") if isinstance(inputs.get("peers"), dict) else {}
    listed = [m for m in p.get("members") or [] if isinstance(m, dict) and m.get("symbol") and m.get("symbol") != sym][:MAX_PEERS]
    members, other_kind = [], []
    kind = "insurer" if family in INSURER_FAMILIES else "lender" if lender else "company"
    for m in listed:
        facts = None
        if callable(peer_facts):
            try:
                facts = peer_facts(str(m["symbol"]))
            except Exception as e:              # a store down is a data gap, never a failed build
                print("company peers: page not read:", m.get("symbol"), type(e).__name__, str(e)[:100])
        one = _member(str(m["symbol"]), str(m.get("name") or ""), region, facts)
        if one.figures and kind_of(one.family, facts) != kind:
            other_kind.append(f"{one.name} ({one.symbol})" if one.name else one.symbol)       # its margins and returns are of other accounts: not a peer on any page
            continue
        members.append(one)
    own = inputs.get("page_facts") if isinstance(inputs.get("page_facts"), dict) else None
    twice = _one_set_of_accounts(_member(sym, "", region, own), members)
    said = {m.symbol: m.name or m.symbol for m in members}
    members = [m for m in members if m.symbol not in twice]
    basis = basis_of(inputs)
    counted = [m for m in members if any(fv.usable() for fv in m.figures.values())]
    enough = len(counted) >= MIN_PEERS
    aggs = {}
    if enough:
        scope = f"peers:{basis}"
        for k in METRICS:
            if lender and k in NOT_FOR_LENDERS:
                continue
            ck = own_key(k)
            vals: dict[str, FigureValue | None] = {m.symbol: m.figures.get(ck) for m in counted}
            a = aggregates.median(scope, ck, vals)
            if a.n >= MIN_PEERS:
                aggs[ck] = a
    gaps = []
    if not callable(peer_facts) and members:
        gaps.append(DataGap(section="peers", what="the peers' stored page figures (not in this build's inputs)", why="not_read_yet"))
    if not enough:
        gaps.append(DataGap(section="peers", what=f"too few peers: {len(counted)} with figures, {MIN_PEERS} needed for a median", why="too_few_peers"))
    if twice:
        gaps.append(DataGap(section="peers", what="counted once, the accounts stored for the two being one: " + ", ".join(
            f"{said[s]} ({s}) and {said.get(k, 'the company itself')}" + (f" ({k})" if k in said else "") for s, k in sorted(twice.items())), why="too_few_peers"))
    if other_kind:
        gaps.append(DataGap(section="peers", what=f"left out, their accounts being of another kind than the company's: {', '.join(other_kind)}", why="too_few_peers"))
    return Peers(basis=basis, family=family, min_peers=MIN_PEERS, enough=enough, members=members, aggregates=aggs, self_excluded=True), gaps


def production_peer_facts(region: str) -> Callable[[str], dict | None]:
    """The stored public page of a peer (intel/routes.public_facts: the store only, never a read from a source)."""
    from ...intel import routes

    def read(sym: str) -> dict | None:
        got = routes.public_facts(region, sym) if callable(routes.public_facts) else None
        return got if isinstance(got, dict) else None
    return read
