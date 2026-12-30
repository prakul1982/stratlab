"""How each company writes its own name (app/data/own_names.json), read from its own words: `python tools/own_names.py <file of {"region|name": text}>`.

A market's list and a filing's header give a name in capitals or in title case ("Eog Resources", "Crisil"); the company's own text writes the word its own
way ("EOG operates", "CRISIL is India's"). A word of the name is written in capitals when its company's text always writes it so, standing by itself: not in a
line that is all capitals, not as a ticker, not as an earlier name, and not only in a data page's opening ("Incorporated in 1993, ACME Ltd is"), which is
the page's style and not the company's. Only words are kept, never the text."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
OUT = Path(__file__).resolve().parents[1] / "app" / "data" / "own_names.json"
_NOT_NAME = re.compile(r"(?:symbol|ticker|NYSE|Nasdaq|BSE|NSE|trading as|formerly(?: known as)?|previously(?: known as)?|under the name|name(?: of)?|renamed|controlled by|control of|"
                       r"trust)\W{0,4}$", re.I)
_OPENING = re.compile(r"(?:incorporated|established|founded|set up|started|formed) in (?:\w+,? )?\d{4}, $", re.I)
_CAPS = re.compile(r"[A-Z]{4,}")


def writes_in_capitals(word: str, text: str) -> bool:
    """Whether `text`, the company's own words, writes this word of its name in capitals wherever it says it."""
    up, seen = word.upper(), 0
    if re.search(rf"(?<!\w){re.escape(word[:1].upper() + word[1:].lower())}(?![\w])", text):
        return False
    for m in re.finditer(rf"(?<![\w.-]){re.escape(up)}(?![\w]|-\w)", text):
        before, after = text[max(0, m.start() - 40):m.start()], text[m.end():m.end() + 40]
        near = [re.sub(r"^\W+|\W+$", "", x) for x in (before.split(" ")[-2:-1] if before.endswith(" ") else []) + after.split(" ")[1:2]]
        if any(_CAPS.fullmatch(x) and x != up for x in near) or _NOT_NAME.search(before) or _OPENING.search(before[-32:]):
            continue
        seen += 1
    return seen > 0


def own_name(name: str, text: str) -> str:
    """The name's own part (its legal ending left off) as the company writes it, or "" when its text says nothing new."""
    from app import stock_pages as SP
    core, _tail = SP.name_and_ending(name)
    words = []
    for w in core.split(" "):
        c = re.sub(r"[^A-Za-z]", "", w)
        ours = len(c) >= 3 and c in w and c.lower() not in SP._IN_SMALL and c != c.upper() and writes_in_capitals(c, text)
        words.append(w.replace(c, c.upper()) if ours else w)
    got = " ".join(words)
    return got if got != core else ""


def main(path: str) -> None:
    from app import stock_pages as SP
    from app.universes import sp500_names
    kept = json.loads(OUT.read_text()) if OUT.exists() else {}
    marked = {SP._squash(SP.name_and_ending(n)[0]) for n in sp500_names().values() if "!" in n}          # "Yum! Brands": the market list has more of the name than its capitals
    for key, text in json.loads(Path(path).read_text()).items():
        region, name = key.split("|", 1)
        name = (SP.proper_name(name) if region == "US" else SP.tidy_in_name(name)) or name
        if (got := own_name(name, text)) and SP._squash(got) not in marked:
            kept[SP._squash(got)] = got
    OUT.write_text(json.dumps(dict(sorted(kept.items())), ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    SP.own_names.cache_clear()
    print(len(kept), "names")


if __name__ == "__main__":
    main(sys.argv[1])
