"""B: a conglomerate counted by its theme segment only (F5; owner decision 3; plan 3.3: theme_data is_diversified, business_shares,
theme_segment). A `conglomerate_segment` member is counted with the segment its evidence names (an Evidence of kind "segment"), else the
stored segment whose name says the layer's or the theme's words; its revenue is its revenue times that segment's share (or the segment's own
revenue when stored). With no such segment stored it is listed, never counted (state "unavailable")."""
from __future__ import annotations

import re

from ..contracts import Company, LayerDef, MembershipDecision, SegmentAttr

_STOP = {"and", "the", "of", "for", "in", "other", "others", "companies", "makers", "services", "products", "business", "segment"}


def _stems(text: str) -> set[str]:
    return {w[:6] for w in re.findall(r"[a-z]{3,}", str(text or "").lower()) if w not in _STOP}


def attribute(company: Company, decision: MembershipDecision, layer: LayerDef | None, revenue: float | None, theme_words: str = "") -> SegmentAttr:
    """The segment a conglomerate member is counted by, with its share and attributed revenue."""
    named = [e.text for e in decision.evidence if e.kind == "segment" and e.text]
    segs = [s for s in company.segments if s.name]
    pick = None
    for n in named:
        pick = next((s for s in segs if s.name.lower() == n.lower()), None) or pick
    if pick is None:
        words = _stems(" ".join([theme_words] + ([layer.name, " ".join(layer.includes)] if layer else [])))
        hits = [s for s in segs if _stems(s.name) & words]
        pick = max(hits, key=lambda s: s.share_pct or 0, default=None)
    if pick is None:
        return SegmentAttr(segment="", state="unavailable", why="no stored segment of the theme's business: listed, not counted")
    if pick.revenue is not None:
        return SegmentAttr(segment=pick.name, share_pct=pick.share_pct, revenue=pick.revenue, period_end=pick.period_end)
    if pick.share_pct is not None and revenue is not None:
        return SegmentAttr(segment=pick.name, share_pct=pick.share_pct, revenue=round(revenue * pick.share_pct / 100, 4), period_end=pick.period_end)
    return SegmentAttr(segment=pick.name, share_pct=pick.share_pct, state="unavailable", why="the segment's share of revenue is not stored")
