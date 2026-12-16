"""cdeck0 (company plan phase 0, section 8): the company deck's golden set harness, offline.

- tests/golden_company/companies.json lists the plan's 15 companies;
- tools/company_capture.py asks the owner's read-only route only (GET, the theme capture's polite `get`), keeps what it answers, and
  trims a capture to 1.5 MB gzipped, largest optional parts first, naming each; the file is the same bytes for the same capture;
- tools/golden.py --kind company checks, diffs and approves the set (tests/golden_company), and every theme command is as before.
Nothing here reads the network: the route's answers are made up in the test."""
import gzip
import json
import os
import random

import pytest

from tools import company_capture as CC
from tools import golden as G

PLAN = {"HDFCBANK", "BAJFINANCE", "HDFCLIFE", "APOLLOHOSP", "ULTRACEMCO", "MARUTI", "TCS", "SUNPHARMA", "HINDUNILVR", "ITC", "TATAPOWER",
        "BHARTIARTL", "VOLTAS", "GENSOL", "MSFT"}


def a_capture(sym="TCS", region="IN", years=("Mar 2025", "Mar 2026")):
    return {"schema": "company-inputs/1", "source": "admin", "region": region, "symbol": sym, "as_of": "2026-12-16",
            "page_facts": {"years": [{"year": y, "sales": 100.0 + i, "profit": 10.0 + i} for i, y in enumerate(years)],
                           "quarters": [{"quarter": "Sep 2026"}]},
            "quarters": [{"quarter": "Jun 2026"}, {"quarter": "Sep 2026"}],
            "long": {"page": {"basis": "consolidated", "pl": {"cols": ["Mar 2015", "Mar 2026", "TTM"]}, "quarters": {"cols": ["Sep 2026"]},
                              "shareholding": {"cols": ["Jun 2026", "Sep 2026"]}}, "basis": "consolidated"},
            "long_piece": None, "shareholding": {"categories": None, "named": {"q": {"2026-09-30": {}}}},
            "deals": {"items": [{"id": "a"}]}, "report_card": None, "business": None, "segments": [{"name": "BFSI"}], "kpi_collect": None,
            "sector_metrics": None, "filings": {"page": [], "red_flags": [{"id": 1}], "documents": [], "results": None},
            "prices": {"bars": [{"t": "2026-12-15", "c": 1.0}]}, "peers": {"members": [{"symbol": "INFY", "name": "Infosys Ltd"}]}, "themes": []}


# ---------- the set ----------
def test_the_set_is_the_plans_fifteen_companies():
    cs = G.companies()
    assert len(cs) == 15 and {c["symbol"] for c in cs} == PLAN and len({c["slug"] for c in cs}) == 15
    assert all(c["region"] in ("IN", "US") and c.get("family") and c.get("tests") for c in cs)
    assert [c["slug"] for c in cs if c.get("frozen_history")] == ["gensoleng"]
    assert next(c for c in cs if c["symbol"] == "MSFT")["region"] == "US"
    # before the capture runs on the deployed route, the only problems are the captures still to take
    assert all("no inputs.json.gz" in p for p in G.company_check())


# ---------- the capture ----------
def test_a_capture_asks_the_owners_route_once_and_keeps_its_answer():
    asked = []

    def get(base, path, params, tries=30, timeout=900):
        asked.append((base, path, params))
        return a_capture()
    c = {"slug": "tcs", "symbol": "TCS", "region": "IN"}
    got = CC.capture("https://x", c, get)
    assert asked == [("https://x", "/admin/company-engine/inputs/IN/TCS", {})]
    assert got["slug"] == "tcs" and got["captured_at"] and got["page_facts"]["years"][-1]["year"] == "Mar 2026"
    # an answer that is not this company's company-inputs/1 capture is no capture
    assert CC.capture("https://x", c, lambda *a, **k: {**a_capture(), "symbol": "INFY"}) is None
    assert CC.capture("https://x", c, lambda *a, **k: {"schema": "golden-inputs/1", "symbol": "TCS"}) is None
    assert CC.capture("https://x", c, lambda *a, **k: None) is None
    # the polite get of the theme capture: GET only, spaced, never refreshed
    assert CC.capture.__defaults__ == (None,) and CC.GC.GAP >= 2


_RND = random.Random(7)


def _noise(n: int) -> str:
    """n characters that gzip cannot shrink much (hex of random bytes)."""
    return _RND.randbytes((n + 1) // 2).hex()[:n]


def test_a_large_capture_is_trimmed_to_the_limit_largest_optional_parts_first(tmp_path, monkeypatch):
    big = a_capture()
    big["prices"]["bars"] = [{"t": _noise(10), "c": _noise(20)} for _ in range(20_000)]       # about 0.4 MB gzipped
    big["filings"]["documents"] = [{"title": _noise(100)} for _ in range(30_000)]             # about 1.7 MB gzipped
    big["trimmed"] = ["deals.items 900 -> 300"]                                               # the route's own cut, kept
    p = CC.write({"slug": "tcs"}, json.loads(json.dumps(big)), tmp_path)
    assert p.stat().st_size <= CC.LIMIT
    got = CC.load("tcs", tmp_path)
    assert got["prices"]["bars"] is None and got["filings"]["documents"] is None
    assert got["trimmed"] == ["deals.items 900 -> 300", "prices.bars", "filings.documents"]
    assert got["long"]["page"]["pl"]["cols"] and got["deals"]["items"] == [{"id": "a"}]        # dropped only as far as needed
    # a capture under the limit is kept whole, and the same capture is the same bytes
    small = CC.write({"slug": "voltas"}, a_capture("VOLTAS"), tmp_path)
    assert "trimmed" not in CC.load("voltas", tmp_path)
    assert small.read_bytes() == CC.packed(a_capture("VOLTAS")) == CC.packed(json.loads(json.dumps(a_capture("VOLTAS"))))
    assert gzip.decompress(small.read_bytes()).startswith(b'{"as_of":"2026-12-16","business":null')       # sorted keys


def test_the_capture_command_asks_nothing_on_a_dry_run_and_never_recaptures_frozen_history(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(CC.GC, "get", lambda *a, **k: pytest.fail("a request"))
    monkeypatch.setattr(CC, "GOLDEN_COMPANY", tmp_path)
    (tmp_path / "companies.json").write_text(json.dumps({"companies": [
        {"slug": "tcs", "symbol": "TCS", "region": "IN", "family": "it_services"},
        {"slug": "gensoleng", "symbol": "GENSOL", "region": "IN", "family": "power", "frozen_history": True}]}))
    CC.write({"slug": "gensoleng"}, a_capture("GENSOL"), tmp_path)
    CC.main(["--dry-run", "--base", "https://example.test"])
    out = capsys.readouterr().out
    assert "tcs: GET https://example.test/admin/company-engine/inputs/IN/TCS" in out and "gensoleng: kept (frozen history)" in out


# ---------- tools/golden.py --kind company ----------
def _set(tmp_path, captured=("tcs",)):
    cs = [{"slug": f"co{i}", "symbol": f"CO{i}", "region": "IN", "family": "fmcg", "tests": "x"} for i in range(14)]
    cs.append({"slug": "tcs", "symbol": "TCS", "region": "IN", "family": "it_services", "tests": "x"})
    (tmp_path / "companies.json").write_text(json.dumps({"companies": cs}))
    for s in captured:
        CC.write({"slug": s}, a_capture("TCS"), tmp_path)
    return cs


def test_check_names_what_the_company_set_lacks(tmp_path):
    _set(tmp_path)
    probs = G.company_check(tmp_path)
    assert len(probs) == 14 and all("no inputs.json.gz" in p for p in probs)
    (tmp_path / "tcs" / "truth.yaml").write_text("symbol: INFY\nfamily: it_services\nbasis: consolidated\n")
    assert "tcs: truth.yaml is of INFY, not TCS" in G.company_check(tmp_path)
    (tmp_path / "tcs" / "truth.yaml").write_text("symbol: TCS\nfamily: it_services\n")
    assert "tcs: truth.yaml has no basis" in G.company_check(tmp_path)
    (tmp_path / "tcs" / "truth.yaml").write_text("symbol: TCS\nfamily: it_services\nbasis: consolidated\n")
    assert len(G.company_check(tmp_path)) == 14
    CC.write({"slug": "co0"}, a_capture("INFY"), tmp_path)                                 # another company's capture in its folder
    assert "co0: not a company-inputs/1 capture of IN:CO0" in G.company_check(tmp_path)
    (tmp_path / "companies.json").write_text(json.dumps({"companies": [{"slug": "tcs", "symbol": "TCS", "region": "IN", "family": "x"}]}))
    assert G.company_check(tmp_path)[0].startswith("companies.json lists 1 companies")


def test_diff_shows_what_a_recapture_changed_until_it_is_approved(tmp_path):
    _set(tmp_path)
    snap = G.company_snapshot("tcs", tmp_path)
    assert snap["counts"]["page_years"] == 2 and snap["counts"]["long_years"] == 2 and snap["counts"]["holding_quarters"] == 2
    assert snap["latest"] == {"year": "Mar 2026", "sales": 101.0, "profit": 11.0, "quarter": "Sep 2026", "long_year": "Mar 2026",
                              "basis": "consolidated"}
    assert snap["parts"]["long"] and not snap["parts"]["report_card"] and not snap["parts"]["long_piece"]
    assert G.company_diff(None, snap)[0].startswith("tcs: no approved snapshot yet")
    G.company_approve("tcs", tmp_path)
    assert G.company_diff(G.company_approved("tcs", tmp_path), G.company_snapshot("tcs", tmp_path)) == ["tcs: no change"]
    CC.write({"slug": "tcs"}, a_capture("TCS", years=("Mar 2026",)), tmp_path)             # a re-capture that lost a year
    got = G.company_diff(G.company_approved("tcs", tmp_path), G.company_snapshot("tcs", tmp_path))
    assert got[0] == "tcs: 3 change(s)" and "  counts.page_years: 2 -> 1" in got
    assert G.company_snapshot("nowhere", tmp_path) is None


def test_the_command_runs_the_company_set_and_the_theme_set_as_before(tmp_path, monkeypatch, capsys):
    _set(tmp_path)
    monkeypatch.setattr(G, "GOLDEN_COMPANY", tmp_path)
    G.main(["approve", "--kind", "company"])
    assert (tmp_path / "tcs" / "approved.json").exists() and not (tmp_path / "co0" / "approved.json").exists()
    G.main(["diff", "--kind", "company"])
    assert "tcs: no change" in capsys.readouterr().out
    with pytest.raises(SystemExit) as e:
        G.main(["check", "--kind", "company"])
    assert e.value.code == 1 and "co0: no inputs.json.gz" in capsys.readouterr().out
    with pytest.raises(SystemExit) as e:
        G.main(["recall", "--kind", "company"])
    assert "theme set's only" in str(e.value.code)
    # no --kind: the theme set, as before
    with pytest.raises(SystemExit) as e:
        G.main(["recall"])
    assert "--pdfs" in str(e.value.code)
    assert G.GOLDEN.name == "golden" and len(G.themes()) == 21
    assert os.path.basename(G.GOLDEN_COMPANY) == tmp_path.name
