"""r3m (membership quality, M11 on the golden set): rules that hold for every theme, proven on the golden captures.

1. a company whose own first business sentence states a principal business of another kind than the theme's (v1's reviewed kinds,
   theme_data.PRINCIPAL_KINDS) is not of the theme, whatever placed it: a cable maker in Air conditioners, a paper trader, a consumer goods
   maker, a packaging maker and a plant engineer in Hospitals; the same kind stays where the theme's name homes it (cables in Utilities)."""
from __future__ import annotations

from functools import lru_cache

from app.theme_engine.universe import build as U
from tools import golden


@lru_cache(maxsize=None)
def _gold(slug: str):
    data = golden.inputs(slug)
    return U(data["region"], data["theme"], data["map"], golden.GoldenSource(data))


def _d(slug: str) -> dict:
    return {d.symbol: d for d in _gold(slug).membership.decisions}


def _layer(slug: str, sym: str) -> str | None:
    b = _gold(slug)
    d = _d(slug)[sym]
    return next((x.name for x in b.membership.layers if x.id == d.layer_id), None)


# ---------- 1. another principal kind than the theme's ----------
def test_a_company_whose_own_first_sentence_states_another_kind_is_not_of_the_theme():
    for slug, sym, kind in (("hospitals", "DECCAN", "fast-moving consumer products"), ("hospitals", "BANDARAM", "paper and paperboard"),
                            ("hospitals", "BI", "packaging"), ("hospitals", "FABTECH", "process plant engineering"),
                            ("air-conditioners", "POLYCAB", "cables and wires")):
        d = _d(slug)[sym]
        assert d.role in ("excluded", "supplier") and not d.counted() and d.layer_id is None, (slug, sym, d.role)
        assert any(f"a principal business of {kind}" in r for r in d.reasons), (slug, sym, d.reasons)


def test_a_kind_the_themes_name_homes_stays_in_the_theme():
    d = _d("utilities")
    for s in ("POLYCAB", "KEI"):                 # cable makers in Utilities: adjacent, listed in their layer, as before
        assert d[s].role == "adjacent" and _layer("utilities", s) == "Cable and wire makers", s
        assert not any("another kind than the theme's" in r for r in d[s].reasons), s
    assert _d("hospitals")["APOLLOHOSP"].counted()


# ---------- 2. a retailer of the theme's product is a customer ----------
def test_a_retailer_of_the_themes_product_is_a_customer():
    d = _d("air-conditioners")
    for s in ("EMIL", "AVL"):                    # consumer electronics retailers that sell ACs
        assert d[s].role == "customer" and not d[s].counted(), s
        assert any("a customer of the theme's makers" in r for r in d[s].reasons), s
    f = _d("fmcg")
    for s in ("DMART", "VMM"):                   # FMCG's supermarket chains are a core layer of the theme: retailing is its own work
        assert f[s].counted() and _layer("fmcg", s) == "Value retail supermarket chains", s
