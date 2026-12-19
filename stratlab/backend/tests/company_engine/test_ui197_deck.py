"""ui197: the owner's read of the new-engine HDFC Bank deck ("bad ui"; "the previous ones had good design"), the company deck's part:

- the ownership page's headline says the change its chart shows: the share against the first quarter the chart draws, for the
  promoters, else (a company with no promoter, a widely held bank) the foreign investors; never "71.8%, against 71.8%";
- the What changed page is not drawn for HDFC Bank when nothing a reader can see changed (chg197, b77cda0f: confirmed here);
- the served file opens with v1's cover, its name in ordinary case, its tiles' labels whole."""
from __future__ import annotations

import pytest

from app.company_engine import serve
from app.company_engine.model import build as MB
from app.theme_engine import files
from app.theme_engine.layout.checks import check_scene
from app.theme_engine.layout.scene import Text
from tests.company_engine import cdeck1a_fixtures as FX

BUILT_AT = "2026-12-16T00:00:00+00:00"


@pytest.fixture(scope="module")
def built():
    out = {}
    for slug in ("hdfcbank", "tcs", "msft"):
        c = FX.companies()[slug]
        b = serve.build(c["region"], c["symbol"], built_at=BUILT_AT, inputs=FX.golden(slug), readers=MB.Readers())
        out[slug] = serve.document_json(b.model)
    return out


def _head(js, sid):
    s = next(s for s in js["sections"] if s["id"] == sid)
    return s.get("headline") or "".join(x.get("text", "") for x in s.get("headline_spans") or [])


def test_the_ownership_headline_says_the_change_its_chart_shows(built):
    h = _head(built["hdfcbank"], "ownership")
    assert h.startswith("Foreign investors held 39.4% of the shares in Sep 2026, against 49.2% in Dec 2024"), h
    t = _head(built["tcs"], "ownership")
    assert t.startswith("Promoters held 71.8% of the shares in Sep 2026") and "against" not in t, t


def test_no_page_for_a_non_change_on_hdfc_bank(built):
    assert not [s for s in built["hdfcbank"]["sections"] if s["id"] == "changes"]


def test_the_company_file_opens_with_v1s_cover(built):
    for slug, js in built.items():
        cover = files.pages_of(js)[0]
        texts = {it.role: " ".join(it.lines) for it, *_ in cover.walk() if isinstance(it, Text)}
        assert texts["kicker"].endswith("COMPANY DEEP DIVE")
        assert not texts["title"].isupper()                              # "Microsoft", never "MICROSOFT CORP"
        labels = [" ".join(it.lines) for it, *_ in cover.walk() if isinstance(it, Text) and it.role == "label"]
        nums = [it for it, *_ in cover.walk() if isinstance(it, Text) and it.role == "number"]
        assert len(labels) == len(nums) >= 3, slug                         # every card has its label
        assert check_scene(cover) == [], slug
