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

Follow-up, the letter read (`read_letters`, AI_READER): for such a filing, the attached letter is read once (the document reader the
deep dive uses) and a cheap AI read asked for the action, with the sentence that states it copied word for word. The reply is kept only
when (`check_reply`) its quote stands in the letter word for word, the fixed rules above read the same action from that quote, and every
other field it gives (agency, ratings, outlook, instrument) stands in the letter; a field that does not is dropped, and a reply that fails
any of the first two is "not_read" with why. Bounded: at most AI_PER_DAY reads a day across the app (a settings row), each counted as
the company's deck reads (company_engine/reads.py's daily budget); only from the idle turn (figures/filings_upkeep.py) or a deck's click,
never on a page view. What was read is kept in the store (LETTERS_KIND, [region, symbol]: {url: read}, bounded) and reaches the model
as the inputs' "rating_reads" part; a rating read this way has `source_ref.kind` "rating_letter_ai" and its quote.

`ratings` is pure: everything is read from the inputs passed in."""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta, timezone

from ...theme_engine.contracts import SourceRef
from ..contracts import DataGap, Rating, RatingFiling, RatingsCoverage

READER = 1
CATEGORIES = ("rating", "rating_down", "rating_revised")
RED_FLAG_DAYS = 400                     # redflags.KEEP_DAYS: the market's stored red-flag filings
QUOTE_MAX = 240
NOT_READ_MAX = 20
# the letter read (follow-up)
AI_READER = 1
AI_PER_DAY = 5                          # AI reads of rating letters a day, across the app
AI_DAY_KEY = "company:rating_reads:day"
LETTERS_KIND = "company:rating_reads"
LETTER_CHARS = 12000                    # of the letter's text sent
LETTERS_MAX = 40                        # reads kept a company
TRIES_MAX = 2                           # a letter that failed is tried again once, a week later
TRY_AGAIN = timedelta(days=7)
AI_SOURCE = "rating_letter_ai"
SYSTEM = """You read one letter a listed Indian company filed with the stock exchange about its credit rating.
Reply with ONLY one JSON object:
{"action": one of "upgrade", "downgrade", "reaffirm", "watch", "withdrawn", "not_cooperating", "assigned", or null,
 "agency": the rating agency's name as written, "rating": the rating now as written (e.g. "CARE BBB-"), "previous": the rating before
 as written or "", "outlook": "Stable", "Positive", "Negative", "Developing" or "", "instrument": the rated facility as written or "",
 "quote": ONE sentence copied word for word from the letter that states the action}
- Copy the quote exactly; never shorten, join or reword it. Every other value must be written in the letter as you give it.
- If the letter states no rating action, reply {"action": null}. Never guess."""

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
    letters = inputs.get("rating_reads") if isinstance(inputs.get("rating_reads"), dict) else {}
    for r in rows:
        got = read_filing(r["subject"], r["text"])
        ai = (letters.get(r["url"]) or {}) if got is None and r["url"] else {}
        if got is None and ai.get("state") == "ok" and isinstance(ai.get("read"), dict):
            a = ai["read"]
            out.append(Rating(date=r["date"], agency=a.get("agency") or "", instrument=a.get("instrument") or "", rating=a.get("rating") or "",
                              outlook=a.get("outlook") or "", action=a["action"], previous=a.get("previous") or "", term=a.get("term") or "",
                              watch=a.get("watch") or "", quote=a.get("quote") or "", subject=r["subject"], reader=AI_READER,
                              source_ref=SourceRef(kind=AI_SOURCE, ref=r["url"], as_of=r["date"])))
            continue
        if got is None:
            unread.append(RatingFiling(date=r["date"], subject=r["subject"], url=r["url"],
                                       why=f"the stored summary names no action, and the letter's read did not state one ({ai['why']})"
                                       if ai.get("why") else "the stored summary names no action: the agency's letter states it (not read)"))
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


# ---------- the letter read (follow-up): an AI read, quote-checked ----------
def _found(value: str, text: str) -> bool:
    """`value` stands in `text` (spacing, case and quote marks aside)."""
    from ...intel import kpi_collect
    v, _ = kpi_collect.compact(value)
    return bool(v) and v in kpi_collect.compact(text)[0]


def check_reply(reply: str, letter: str) -> tuple[dict | None, str]:
    """The AI's reply checked against the letter: (the read, "") or (None, why). The quote must stand in the letter word for word and the
    fixed rules must read the reply's action from it; every other field is kept only where the letter states it as given."""
    from ...intel import kpi_collect
    try:
        t = str(reply or "").strip()
        t = re.sub(r"^```(?:json)?|```$", "", t).strip()
        got = json.loads(t[t.find("{"):t.rfind("}") + 1]) if "{" in t else None
    except ValueError:
        got = None
    if not isinstance(got, dict):
        return None, "the reply was not a JSON object"
    action = got.get("action")
    if not action:
        return None, "the letter states no rating action"
    if action not in [a for a, _rx in ACTIONS]:
        return None, f"not an action: {str(action)[:30]}"
    quote = " ".join(str(got.get("quote") or "").split())
    where = kpi_collect.locate(quote, letter)
    if not quote or where is None:
        return None, "the quote is not in the letter word for word"
    quote = " ".join(letter[where[0]:where[1]].split())
    ruled = read_filing("", quote)
    if ruled is None or ruled["action"] != action:
        return None, "the quote does not state that action"
    out = {"action": action, "quote": quote[:QUOTE_MAX], "term": ruled["term"], "watch": ruled["watch"]}
    for k in ("agency", "rating", "previous", "outlook", "instrument"):
        v = " ".join(str(got.get(k) or "").split())[:60]
        out[k] = v if v and _found(v, letter) else (ruled.get(k) or "")
    if out["outlook"]:
        out["outlook"] = out["outlook"].capitalize()
    return out, ""


def _db():
    from ... import db
    return db


def _day_used(day: str) -> int:
    try:
        got = json.loads(_db().get_setting(AI_DAY_KEY) or "{}")
    except (ValueError, TypeError):
        got = {}
    return int(got.get(day) or 0) if isinstance(got, dict) else 0


def _day_take(day: str, cap: int) -> bool:
    n = _day_used(day)
    if n >= cap:
        return False
    _db().set_setting(AI_DAY_KEY, json.dumps({day: n + 1}))
    return True


def _letters_get(region: str, symbol: str) -> dict | None:
    from ... import computed
    hit = computed.get(LETTERS_KIND, [region, symbol], count=False)
    return hit.get("value") if isinstance(hit, dict) and isinstance(hit.get("value"), dict) else None


def _letters_put(region: str, symbol: str, value: dict) -> bool:
    from ... import computed
    return computed.put(LETTERS_KIND, [region, symbol], value, label=f"{region}:{symbol}", region=region) is not None


def stored_reads(region: str, symbol: str) -> dict | None:
    """The kept letter reads ({url: read}), the capture route's reader (company_engine/inputs)."""
    got = _letters_get(region, symbol)
    return got.get("reads") if isinstance(got, dict) and isinstance(got.get("reads"), dict) else None


def unread_filings(region: str, symbol: str, piece: dict | None = None) -> list[dict]:
    """The company's kept rating filings whose stored words name no action, newest first (each with a link)."""
    from . import kept
    piece = piece if piece is not None else kept.stored(kept.FILINGS_KIND, region, symbol)
    rows, _ = _rows({"kept": {"filings": piece}, "filings": {}})
    return [r for r in rows if r["url"] and read_filing(r["subject"], r["text"]) is None]


def _default_ask(system: str, text: str) -> str:
    from ... import ai_providers
    return ai_providers.complete(system, text, max_tokens=500, kind="quick", bulk=True)


def deck_spend(region: str, symbol: str) -> bool:
    """The deck reads' daily budget (company_engine/reads.py: once a day a company, COMPANY_READS_PER_DAY companies)."""
    import time
    from .. import reads
    with reads._lock:
        return reads._spend(region, symbol, time.time(), None)


def _default_docs():
    from ...intel import kpi_collect
    return kpi_collect._get(kpi_collect._wire.get("docs"))


def read_letters(region: str, symbol: str, limit: int = 1, docs=None, ask=None, now: datetime | None = None, piece: dict | None = None,
                 get=None, put=None, day_take=None, spend=None) -> dict:
    """Read up to `limit` of the company's rating letters not read yet (see the module's note): {"read", "ok", "left", "why"}. Never raises.
    `day_take(day, cap)` and `spend(region, symbol)` are the two budgets (the app's AI_PER_DAY, the deck reads' daily budget)."""
    out = {"read": 0, "ok": 0, "left": 0, "why": ""}
    if region != "IN" or limit <= 0:
        return out
    try:
        now = now or datetime.now(timezone.utc)
        old = (get or _letters_get)(region, symbol) or {}
        reads = dict(old.get("reads") or {}) if isinstance(old.get("reads"), dict) else {}

        def due(r):
            had = reads.get(r["url"])
            if not had:
                return True
            if had.get("state") == "ok" or int(had.get("tries") or 0) >= TRIES_MAX:
                return False
            try:
                return now - datetime.fromisoformat(had.get("at") or "") >= TRY_AGAIN
            except ValueError:
                return True
        todo = [r for r in unread_filings(region, symbol, piece) if due(r)]
        out["left"] = len(todo)
        if not todo:
            return out
        docs = docs if docs is not None else _default_docs()
        if docs is None:
            out["why"] = "the document reader is not set up"
            return out
        ask = ask or _default_ask
        day = now.date().isoformat()
        for r in todo[:limit]:
            if spend is not None and not spend(region, symbol):        # once a day a company: asked first, so no AI read is used up
                out["why"] = "the day's company reads are spent"
                break
            if not (day_take or _day_take)(day, AI_PER_DAY):
                out["why"] = "the day's rating letter reads are spent"
                break
            had = reads.get(r["url"]) or {}
            rec = {"at": now.isoformat(timespec="minutes"), "reader": AI_READER, "date": r["date"], "tries": int(had.get("tries") or 0) + 1}
            try:
                letter = str(docs.text(r["url"]) or "")[:LETTER_CHARS * 2]
                if not letter.strip():
                    raise ValueError("the letter has no readable text")
                got, why = check_reply(ask(SYSTEM, f"Subject: {r['subject']}\n\nLetter:\n{letter[:LETTER_CHARS]}"), letter)
            except Exception as e:
                got, why = None, f"not read: {type(e).__name__}: {str(e)[:80]}"
            rec.update({"state": "ok", "read": got} if got else {"state": "not_read", "why": why})
            reads[r["url"]] = rec
            out["read"] += 1
            out["ok"] += 1 if got else 0
        out["left"] = max(0, out["left"] - out["read"])
        keep = dict(sorted(reads.items(), key=lambda kv: str(kv[1].get("date") or ""), reverse=True)[:LETTERS_MAX])
        if out["read"] and keep != old.get("reads"):
            (put or _letters_put)(region, symbol, {"reader": AI_READER, "reads": keep})
        return out
    except Exception as e:
        print("company ratings: letters not read:", region, symbol, type(e).__name__, str(e)[:100])
        out["why"] = f"{type(e).__name__}"
        return out
