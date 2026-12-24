"""R211: the lens family of a US company, by the industry the SEC files it under and, where that name is given to unlike businesses, by the
company's own words.

Why (the live decks of 23 Dec): UnitedHealth's page asked for gross NPA, cost of funds and net interest margin. Its stored industry is
["Finance", "Hospital & Medical Service Plans"]; the description had no line in industries.json, and the division "Finance" is an Indian
exchange's name for a lender there, so every US health insurer, card network and holding company was read as a non-bank lender. Apple
("Electronic Computers") was read as a maker of consumer durables, with import content and dealers for its measures.

The rule (data: us_industries.json): the SEC's description decides, on its own line or through its industry group (app/us_industry); the division
never does. Where a line names other families a company under that description may be of, its own words (its document read's summary, its
reported segments' names, the theme layers it is listed in) are matched against their patterns, in order, and the first that matches is it. A
theme layer alone does not place a US company: a layer is where a theme lists it, and its lens names were written for Indian layer names.

`place(path, words)` -> (family, the evidence in words) or None. Pure; the file is read once."""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).with_name("us_industries.json")


def norm(t) -> str:
    return re.sub(r"\s+", " ", str(t or "")).strip().lower()


@lru_cache(maxsize=1)
def data() -> dict:
    d = json.loads(DATA.read_text(encoding="utf-8"))
    return {"groups": dict(d["groups"]), "sic": {norm(k): v for k, v in d["sic"].items()},
            "words": {k: re.compile(v, re.I) for k, v in d["words"].items()}}


def problems() -> list[str]:
    """What is wrong with us_industries.json: a family with no US lens, a group app/us_industry does not make, an alternative with no words."""
    from .. import us_industry
    from ..theme_engine.lens import library
    d, out = data(), []
    for where, m in (("groups", d["groups"]), ("sic", d["sic"])):
        for k, v in m.items():
            is_, ors = (v, []) if isinstance(v, str) else (v.get("is"), v.get("or") or [])
            for f in ([is_] if is_ else []) + list(ors):
                if library.get(f, "US") is None:
                    out.append(f"{where}.{k}: {f} has no lens")
            out += [f"{where}.{k}: {f} has no words" for f in ors if f not in d["words"]]
            if where == "groups" and k not in us_industry.GROUPS:
                out.append(f"groups.{k}: not a group of us_industry")
    return out


def line_of(path) -> tuple[dict | str, str] | None:
    """(the data's line, the description it is of) for a stored industry path [division, description]; None when nothing names it."""
    from .. import us_industry
    names = [str(x) for x in path or [] if x]
    if not names:
        return None
    desc = names[-1]
    d = data()
    if norm(desc) in d["sic"]:
        return d["sic"][norm(desc)], desc
    g = us_industry.group(desc)
    return (d["groups"][g], desc) if g in d["groups"] else None


def place(path, words: str = "") -> tuple[str, str] | None:
    hit = line_of(path)
    if hit is None:
        return None
    line, desc = hit
    if isinstance(line, str):
        return (line, f"the SEC files it under {desc!r}") if line else None
    # rel225 (Apple read as "a company of the software family" because its description of iPhones, Macs and iPads says "software" once): on a line
    # marked "most_said", another family takes the company only when the description speaks of that one more often than of the line's own
    own = data()["words"].get(line.get("is") or "") if line.get("most_said") else None
    stays = len(own.findall(words or "")) if own else 0
    for f in line.get("or") or []:
        m = data()["words"][f].search(words or "")
        if m and (not stays or len(data()["words"][f].findall(words or "")) > stays):
            return f, f"the SEC files it under {desc!r}, and its own description says {' '.join(m.group(0).split())[:80]!r}"
    return (line["is"], f"the SEC files it under {desc!r}") if line.get("is") else None


def undecided(path, words: str = "") -> bool:
    """Whether the industry's name covers several families and the words choose none of them (the family is its usual one, on the name alone)."""
    hit = line_of(path)
    return bool(hit) and isinstance(hit[0], dict) and not any(data()["words"][f].search(words or "") for f in hit[0].get("or") or [])


def words_of(inputs: dict) -> str:
    """The company's own words the choice between families reads: its description, its segments' names, the theme layers it is listed in."""
    from . import family as F
    seg = "; ".join(str(s.get("name") or "") for s in F.segments_of(inputs) if isinstance(s, dict))
    layers = "; ".join(str(t.get("layer") or "") for t in inputs.get("themes") or [] if isinstance(t, dict))     # the layer's words, never its theme's name
    kc = inputs.get("kpi_collect") if isinstance(inputs.get("kpi_collect"), dict) else {}
    return "\n".join(x for x in (F.own_words(inputs), str(kc.get("about") or ""), seg, layers) if x)                # "about": its earnings release's (us_release)
