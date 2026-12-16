"""B: credit rating actions (company plan 3.3 "Rating", 3.7 "Credit ratings", phase 3), read from the company's rating filings with the
exchange.

Where they come from (no read of its own; what the server already holds):
- the company's announcements kept from its deep dive's reads (figures/kept.py, "company:filings", 3 years), whose rating filings keep
  the exchange's summary (`text`);
- the market's stored red-flag filings (redflags.py, 400 days: "Credit rating downgraded" and "Credit rating revised"), with their
  summary.
A rating filing is one the app's own rules (filings.classify) put under "rating", "rating_down" or "rating_revised".

How a filing is read (`read_filing`, fixed rules over the filing's own words, READER the version):
- the agency (CRISIL, ICRA, CARE, India Ratings, Acuité, Brickwork, Infomerics, and the global three for a company rated abroad);
- the rating symbols it states ("CRISIL AA+/Stable", "[ICRA]A1+", "CARE D; ISSUER NOT COOPERATING", "IND BBB-"), the one before
  ("from X to Y", "revised to Y from X") and the outlook or watch;
- the action, in this order: issuer not cooperating, withdrawn, downgrade, upgrade, watch, reaffirmed, assigned; when the words name
  none but the filing states the rating before and after on one scale, the direction of that change;
- the term (long or short) and the instrument where named.
Every field is read from the words kept in `quote` (the filing's own clause), never inferred beyond them. A rating filing whose stored
words name no action (the exchange's summary often says only "Credit Rating", or "Credit Rating- Revision" without the direction: the
agency's letter has it) is listed in the coverage's `not_read`, with its link, never guessed. The agency's rationale is phase 5.

Pure: everything is read from the inputs passed in."""
from __future__ import annotations

import re
from datetime import date, timedelta

from ...theme_engine.contracts import SourceRef
from ..contracts import DataGap, Rating, RatingFiling, RatingsCoverage

READER = 1
CATEGORIES = ("rating", "rating_down", "rating_revised")
RED_FLAG_DAYS = 400                     # redflags.KEEP_DAYS: the market's stored red-flag filings
QUOTE_MAX = 240
NOT_READ_MAX = 20

AGENCIES = (
    ("CRISIL", re.compile(r"\bcrisil\b", re.I)),
    ("ICRA", re.compile(r"\bicra\b", re.I)),
    ("CARE", re.compile(r"\bCARE\b|(?i:\bcare ?(?:ratings|edge)\b|\bcareedge\b)")),
    ("India Ratings", re.compile(r"(?i:india ratings|\bind[- ]?ra\b)|\bIND\s+(?:AAA|AA|A|BBB|BB|B|C|D)\b")),
    ("Acuité", re.compile(r"\bacuit[eé]\b", re.I)),
    ("Brickwork", re.compile(r"\bbrickwork\b|\bBWR\b", re.I)),
    ("Infomerics", re.compile(r"\binfomerics\b|\bIVR\b", re.I)),
    ("Moody's", re.compile(r"\bmoody'?s\b", re.I)),
    ("S&P", re.compile(r"\bS&P\b|standard (?:&|and) poor", re.I)),
    ("Fitch", re.compile(r"\bfitch\b", re.I)),
)
_PREFIX = r"(?:\[ICRA\]\s?|ICRA\s|CRISIL\s|CARE\s|IND\s|ACUITE\s|Acuite\s|BWR\s|IVR\s|PP-MLD\s?)"
_GRADE = r"(?:AAA|AA[+-]?|A[+-]?|BBB[+-]?|BB[+-]?|B[+-]?|C[+-]?|D|A1\+?|A2\+?|A3\+?|A4\+?)"
RATING = re.compile(rf"{_PREFIX}{_GRADE}(?:\s?\((?:CE|SO)\))?(?![\w+-])")
FROM_TO = re.compile(rf"from\s+[\"'‘“(]?({_PREFIX}?{_GRADE})[\"'’”)]?.{{0,40}}?\bto\s+[\"'‘“(]?({_PREFIX}?{_GRADE})(?![\w+-])", re.I)
TO_FROM = re.compile(rf"to\s+[\"'‘“(]?({_PREFIX}?{_GRADE})[\"'’”)]?.{{0,40}}?\bfrom\s+[\"'‘“(]?({_PREFIX}?{_GRADE})(?![\w+-])", re.I)
OUTLOOK = re.compile(r"(?:outlook[: ]+(?:revised to |changed to |as |is )?|/\s?|;\s?|\(\s?)(stable|positive|negative|developing)\b", re.I)
WATCH = re.compile(r"(?:rating|credit)\s+watch\s+with\s+(negative|positive|developing)|watch\s+with\s+(negative|positive|developing)\s+implications|"
                   r"\b(?:placed|kept|continues?|retained)\s+(?:on|under)\s+(?:rating\s+|credit\s+)?watch(?:\s+with\s+(negative|positive|developing))?", re.I)
ACTIONS = (
    ("not_cooperating", re.compile(r"issuer[s]? not cooperating|\bnon[- ]cooperati\w*|\bnot cooperating\b|\bINC\b", re.I)),
    ("withdrawn", re.compile(r"\bwithdraw\w*|\bwithdrawal\b", re.I)),
    ("downgrade", re.compile(r"\bdowngrad\w*|\brevised downwards?\b|\blowered\b", re.I)),
    ("upgrade", re.compile(r"\bupgrad\w*|\brevised upwards?\b|\braised\b", re.I)),
    ("watch", WATCH),
    ("reaffirm", re.compile(r"\bre-?affirm\w*|\baffirmed\b|\bretained\b|\bmaintained\b", re.I)),
    ("assigned", re.compile(r"\bassign\w*\b|\bnew (?:credit )?rating\b|credit rating\s*-\s*new\b", re.I)),
)
TERM = (("long", re.compile(r"long[- ]term|\bNCDs?\b|debentures?|bonds?|term loans?|issuer rating", re.I)),
        ("short", re.compile(r"short[- ]term|commercial papers?|\bCP\b|\bA[1-4]\+?(?![\w+-])")))
INSTRUMENT = re.compile(r"(long[- ]term bank (?:loan )?facilit\w+|short[- ]term bank (?:loan )?facilit\w+|bank (?:loan )?facilit\w+|"
                        r"non[- ]convertible debentures?|\bNCDs?\b|commercial papers?|fixed deposits?|term loans?|bonds?|issuer rating|"
                        r"working capital (?:facilit\w+|limits?)|market linked debentures?)", re.I)
# the long-term scale, highest first; short-term on its own (a change across scales has no direction)
LONG_SCALE = ("AAA", "AA+", "AA", "AA-", "A+", "A", "A-", "BBB+", "BBB", "BBB-", "BB+", "BB", "BB-", "B+", "B", "B-", "C+", "C", "C-", "D")
SHORT_SCALE = ("A1+", "A1", "A2+", "A2", "A3+", "A3", "A4+", "A4", "D")


def _day(v) -> str | None:
    s = str(v or "")[:10]
    try:
        date.fromisoformat(s)
    except ValueError:
        return None
    return s


def _grade(r: str) -> str:
    g = re.sub(_PREFIX, "", r.strip(), flags=re.I)
    return re.sub(r"\s?\((?:CE|SO)\)", "", g).strip().upper()


def _rank(r: str) -> tuple[str, int] | None:
    g = _grade(r)
    if g in SHORT_SCALE and g != "D" and g.startswith("A") and g[1:2].isdigit():
        return "short", SHORT_SCALE.index(g)
    if g in LONG_SCALE:
        return "long", LONG_SCALE.index(g)
    return None


def _clause(text: str, start: int, end: int) -> str:
    """The clause of `text` around [start, end): from the sentence's start to its end, at most QUOTE_MAX characters, verbatim."""
    a = max(text.rfind(". ", 0, start) + 2 if text.rfind(". ", 0, start) >= 0 else 0, 0)
    b = text.find(". ", end)
    b = len(text) if b < 0 else b + 1
    if b - a > QUOTE_MAX:
        a = max(a, start - QUOTE_MAX // 3)
        b = min(b, a + QUOTE_MAX)
    return text[a:b].strip()


def agency_of(words: str) -> str:
    return next((name for name, rx in AGENCIES if rx.search(words)), "")


def read_filing(subject: str, text: str) -> dict | None:
    """One rating filing's action and details from its subject and summary (see the module's note), or None when they name no action.
    {"agency", "action", "rating", "previous", "outlook", "watch", "term", "instrument", "quote"}."""
    subject, text = " ".join(str(subject or "").split()), " ".join(str(text or "").split())
    words = f"{subject}. {text}".strip(". ") if text else subject
    if not words:
        return None
    action, at = None, None
    for kind, rx in ACTIONS:
        m = rx.search(words)
        if m:
            action, at = kind, m
            break
    prev = now = ""
    m2 = FROM_TO.search(words)
    if m2:
        prev, now = m2.group(1), m2.group(2)
    else:
        m3 = TO_FROM.search(words)
        if m3:
            now, prev = m3.group(1), m3.group(2)
    if action in (None, "reaffirm", "assigned") and prev and now:
        a, b = _rank(prev), _rank(now)
        if a and b and a[0] == b[0] and a[1] != b[1]:
            action, at = ("downgrade" if b[1] > a[1] else "upgrade"), m2 or m3
    if action is None:
        return None
    ratings = [m.group(0) for m in RATING.finditer(words)]
    rating = now or (ratings[-1] if action in ("downgrade", "upgrade") and ratings else ratings[0] if ratings else "")
    w = WATCH.search(words)
    watch = next((g for g in w.groups() if g), "").lower() if w else ""
    o = OUTLOOK.search(words)
    term = next((t for t, rx in TERM if rx.search(words)), "")
    ins = INSTRUMENT.search(words)
    span = (min(at.start(), m2.start() if m2 else at.start()), max(at.end(), m2.end() if m2 else at.end()))
    return {"agency": agency_of(words), "action": action, "rating": rating.strip(), "previous": prev.strip(),
            "outlook": o.group(1).capitalize() if o else "", "watch": watch, "term": term,
            "instrument": ins.group(1) if ins else "", "quote": _clause(words, *span)}


def _rows(inputs: dict) -> tuple[list[dict], dict | None]:
    """The rating filings stored for the company (kept announcements and the market's red-flag filings), one per filing, newest first;
    and the kept piece (for its window)."""
    kept = inputs.get("kept") if isinstance(inputs.get("kept"), dict) else {}
    piece = kept.get("filings") if isinstance(kept.get("filings"), dict) else None
    f = inputs.get("filings") if isinstance(inputs.get("filings"), dict) else {}
    rows, seen = [], set()
    for src, items in (("filing", (piece or {}).get("rows")), ("red_flag", f.get("red_flags"))):
        for i in items or []:
            if not isinstance(i, dict) or i.get("category") not in CATEGORIES or not _day(i.get("at")):
                continue
            d, url = _day(i["at"]), str(i.get("url") or "")
            k = (d, url) if url else (d, " ".join(str(i.get("subject") or "").lower().split())[:80])
            if k in seen:
                for r in rows:          # the same filing from the other source: keep the longer summary
                    if r["key"] == k and len(str(i.get("text") or "")) > len(r["text"]):
                        r["text"] = str(i.get("text") or "")
                continue
            seen.add(k)
            rows.append({"key": k, "date": d, "url": url, "subject": str(i.get("subject") or i.get("label") or ""),
                         "text": str(i.get("text") or ""), "source": src})
    rows.sort(key=lambda r: (r["date"], r["url"]), reverse=True)
    return rows, piece


def ratings(inputs: dict) -> tuple[list[Rating], RatingsCoverage, list[DataGap]]:
    """The company's rating actions (newest first), what was looked at, and the gaps (see the module's note)."""
    region = str(inputs.get("region") or "")
    if region != "IN":
        return [], RatingsCoverage(state="not_filed", source="rating actions are not filed with the market's regulator by the company",
                                   reader=READER), []
    as_of = _day(inputs.get("as_of")) or date.today().isoformat()
    rows, piece = _rows(inputs)
    out, unread = [], []
    for r in rows:
        got = read_filing(r["subject"], r["text"])
        if got is None:
            unread.append(RatingFiling(date=r["date"], subject=r["subject"], url=r["url"],
                                       why="the stored summary names no action: the agency's letter states it (not read)"))
            continue
        out.append(Rating(date=r["date"], agency=got["agency"], instrument=got["instrument"], rating=got["rating"], outlook=got["outlook"],
                          action=got["action"], previous=got["previous"], term=got["term"], watch=got["watch"], quote=got["quote"],
                          subject=r["subject"], reader=READER, source_ref=SourceRef(kind="filing", ref=r["url"], as_of=r["date"])))
    flagged = isinstance((inputs.get("filings") or {}).get("red_flags"), list)
    starts = [d for d in ((piece or {}).get("covered_since"),
                          (date.fromisoformat(as_of) - timedelta(days=RED_FLAG_DAYS)).isoformat() if flagged else None) if d]
    since = min(starts) if starts else None
    until = (piece or {}).get("covered_until") or (as_of if flagged else None)
    # with no kept announcements, the red-flag filings alone cannot say that no rating filing was made (they hold downgrades and
    # revisions only): "not_filed" needs the kept window
    state = "not_read" if unread or (not rows and not piece) else "not_filed" if not rows else "ok"
    cov = RatingsCoverage(state=state, since=since, until=until, filings=len(rows), read=len(out), not_read=unread[:NOT_READ_MAX],
                          source="the company's rating filings with the exchange: its announcements kept from its deep dive's reads "
                                 "and the market's stored red-flag filings", reader=READER)
    # nothing stored is said by the coverage's state (the deck names it from there); a gap is only what was found and not read
    gaps = []
    if unread:
        gaps.append(DataGap(section="ratings", what=f"{len(unread)} rating filing{'s' if len(unread) != 1 else ''} whose action the "
                            "exchange's summary does not state (the agency's letter is not read)", why="not_read_yet"))
    return out, cov, gaps
