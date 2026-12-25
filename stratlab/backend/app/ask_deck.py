"""feat207ask: ask the deck. A question box beside a company's deck page and a theme's page; the answer comes only from that page's own
stored DocSpec (the deck's figures and words, as the page prints them: the company's filed figures included), every sentence cited to the
section it rests on and its source period. Nothing else is read: no live source, no web, no other company.

The rules, in order (POST /ask-deck):
- the admin switch (app_settings ASK_ROW; the owner turned it on, 23 Dec 2026, so it is on until switched off there) and the reader's plan: a daily number of questions a plan
  (DEFAULTS["caps"], the owner sets them in Admin within MAX_PER_ACCOUNT), and one daily number for the whole site (DEFAULTS["global"],
  within MAX_GLOBAL), both counted on the server in usage_events (KIND) from midnight India time; the site's admins have no cap of
  their own but count in the site's;
- a question asking whether to buy, sell or hold, for a target price, a forecast of the price, or "should I" is answered with one fixed
  line (REFUSAL) and nothing is asked of the AI or counted;
- the page the reader sees is read from what is stored (the company page as GET /research/deep/<sym>/web serves it, under the same plan
  rule and month's deck mark; a theme only when the library holds it, as GET /research/theme-dive serves it, plan-gated as there), and
  only the sections the question is about go to the AI (pick: a few sections, MAX_FACTS lines, MAX_CHARS characters);
- the AI (ai_writer.ask_json: the app's own provider chain and model routing, the "quick" job) answers in sentences, each naming the
  numbered lines it rests on; the server then keeps a sentence only when it names a line it was given, gives no advice (ask.recommends)
  and prints no figure that is not in the lines it was given (grounded: the number check); what was left out is said. When nothing is
  left, or the AI says the lines can't answer it, the answer is that the deck does not hold it.

Every question that reaches the AI counts (an answer or "the deck does not hold that"); a refusal, an error or a refused cap never does.
Admin -> Decks and engines -> Ask this analysis (frontend AskDeckPanel) shows the switch, the caps and the day's use (questions by plan, what was left out, the AI's cost)."""
from __future__ import annotations

import json
import re
import threading
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from . import admin, db
from .auth import current_profile
from .responses import err

router = APIRouter(tags=["research"])
admin_router = APIRouter(prefix="/admin/ask-deck", tags=["admin"])

KIND = "ask_deck"                     # usage_events kind: one a question that reached the AI
ASK_ROW = "askdeck:settings"          # app_settings: {"on", "caps": {plan: n}, "global"}
DAYS_ROW = "askdeck:days"             # app_settings: the last DAYS_KEPT days' use, {day: {...}} (one small row, bounded)
DEFAULTS = {"on": True, "caps": {"free": 2, "basic": 15, "pro": 40}, "global": 500}
MAX_PER_ACCOUNT = 200                 # the most a plan may be given a day, whatever is saved
MAX_GLOBAL = 3000                     # the site's hard daily ceiling, whatever is saved
DAYS_KEPT = 14
RECENT_KEPT = 20
MAX_Q = 300                           # characters of a question
MAX_FACTS = 70                        # lines of the page sent with a question
MAX_CHARS = 7000                      # their characters
MAX_SECTIONS = 3                      # sections picked for a question
FACT_CHARS = 420                      # one line's characters at most
MAX_TOKENS = 900

REFUSAL = ("StratLab answers questions about what this analysis shows. It doesn't say whether to buy, sell or hold, or where a price "
           "may go. Ask about a figure, a period or a section instead.")
UNANSWERABLE = ("This analysis doesn't hold what's needed to answer that. Try asking about a figure, a period or a section it shows.")
OFF = "Asking questions of an analysis is turned off just now."

# the AI's call: (system, text, max_tokens) -> dict. None: the app's own (ai_writer.ask_json); tests and the fake world set their own
ASK = None


# ---------- the switch and the caps ----------
def _clamp(v, hi: int, default: int) -> int:
    try:
        n = int(v)
    except (TypeError, ValueError):
        return default
    return max(0, min(hi, n))


def settings() -> dict:
    """The owner's switch and caps, as saved (DEFAULTS for what was never saved), each cap within its ceiling."""
    raw, saved = None, True
    try:
        row = db.get_setting(ASK_ROW)
        saved = bool(row)
        raw = json.loads(row or "null")
    except Exception as e:                       # noqa: BLE001  (a row that can't be read is OFF, never the default: the owner may have
        print("ask deck: settings not read:", type(e).__name__)          # switched it off)
    raw = raw if isinstance(raw, dict) else {}
    caps = raw.get("caps") if isinstance(raw.get("caps"), dict) else {}
    return {"on": raw.get("on") is True if saved else DEFAULTS["on"],
            "caps": {p: _clamp(caps.get(p, d), MAX_PER_ACCOUNT, d) for p, d in DEFAULTS["caps"].items()},
            "global": _clamp(raw.get("global", DEFAULTS["global"]), MAX_GLOBAL, DEFAULTS["global"])}


def save_settings(on: bool | None = None, caps: dict | None = None, global_cap: int | None = None) -> dict:
    cur = settings()
    if on is not None:
        cur["on"] = bool(on)
    for p, n in (caps or {}).items():
        if p in cur["caps"]:
            cur["caps"][p] = _clamp(n, MAX_PER_ACCOUNT, cur["caps"][p])
    if global_cap is not None:
        cur["global"] = _clamp(global_cap, MAX_GLOBAL, cur["global"])
    db.set_setting(ASK_ROW, json.dumps(cur))
    return cur


def paid_plan(profile: dict) -> str:
    """The plan the person pays for (the search box's and the AI reads' rule: never a launch offer's Pro or a "View as" plan)."""
    from .plans import effective_plan
    p = profile.get("_paid_plan") or effective_plan(profile)
    return p if p in DEFAULTS["caps"] else "free"


def cap_of(profile: dict, s: dict | None = None) -> int | None:
    """Questions a day for this person: None (no cap of their own) for the site's admins."""
    if admin.is_admin(profile):
        return None
    return (s or settings())["caps"][paid_plan(profile)]


def day_start() -> str:
    from .intel.routes import ai_day_start
    return ai_day_start()


def day_key() -> str:
    return day_start()[:10]


def used_today(profile: dict) -> int:
    return db.count_usage(profile["id"], KIND, day_start())


def site_today() -> int:
    return admin._count_since(KIND, day_start())


_site_lock = threading.Lock()
_site_held = {"n": 0}


class _SiteSlot:
    """One of the site's questions for the day, held while the AI answers (parallel questions can't all pass the check)."""

    def __init__(self, limit: int):
        self.limit = limit

    def __enter__(self):
        with _site_lock:
            if site_today() + _site_held["n"] >= self.limit:
                err(429, "ask_site_limit", "Questions to the analyses are full for today. They open again at midnight India time.")
            _site_held["n"] += 1
        return self

    def __exit__(self, *exc):
        with _site_lock:
            _site_held["n"] = max(0, _site_held["n"] - 1)
        return False


def _own_slot(profile: dict, limit: int | None):
    import contextlib
    from . import usage_slots
    if limit is None:
        return contextlib.nullcontext()

    def check(held):
        if used_today(profile) + held >= limit:
            err(429, "ask_daily_limit", f"You've asked today's {limit} questions on your plan. The count starts again at midnight India time."
                + more_words(profile))
    return usage_slots.hold(profile["id"], KIND, check)


def more_words(profile: dict) -> str:
    plan = paid_plan(profile)
    s = settings()["caps"]
    nxt = {"free": "basic", "basic": "pro"}.get(plan)
    if nxt and s[nxt] > s[plan]:
        return f" {nxt.title()} gives {s[nxt]} a day."
    return ""


# ---------- refusing advice ----------
_ACT = r"(buy|sell|hold|invest|exit|enter|add|accumulate|short|book (?:profits?|gains?)|average (?:down|up))"
ADVICE = re.compile(
    r"\b(should|shall|must|ought)\s+(i|we|one|someone|investors?|people)\b"                  # "should I…"
    rf"|\b(can|could|would|do|will)\s+(i|we|you)\s+(?:still\s+)?{_ACT}\b"                        # "would you buy…", "can I add…"
    r"|\b(?:is|are|was)\s+(?:it|this|the (?:stock|share|company))\s+(?:a\s+)?(?:good|bad|great|safe|right|wise)?\s*(?:buy|sell|hold|investment|bet)\b"
    r"|\b(?:a|good|strong|great|safe) (?:buy|sell|investment|bet)\b|\bbuy,? sell or hold\b|\bbuy or sell\b|\bsell or hold\b|\bbuy or hold\b"
    rf"|\b(?:worth|time to|right time to|good time to|when to|where to)\s+{_ACT}\w*\b|\b{_ACT}\s+(?:it|this|now|today|more|the (?:stock|shares?))\b"
    r"|\b(?:target|fair|intrinsic|true)\s+(?:price|value)s?\b|\bprice\s+targets?\b|\bupside\b|\bdownside\b|\bmulti-?baggers?\b"
    r"|\b(?:under|over)[- ]?valued\b|\bcheap or expensive\b|\brecommend\w*\b|\b(?:your|ur) (?:view|opinion|call|pick)\b"
    r"|\b(?:will|would|could|might|may|is going to|going to)\s+(?:the\s+)?(?:stock|shares?|price|it|nifty|sensex)\s+(?:go|rise|fall|climb|drop|hit|reach|"
    r"double|crash|rally|recover|move|be)\b|\b(?:price|stock|share)s?\s+(?:prediction|forecast|outlook)\b|\bpredict\w*\b|\bforecast\b"
    r"|\b(?:it|stock|shares?|price)\s+(?:will|would|could|might|may|is going to)\s+(?:go|rise|fall|climb|drop|hit|reach|double|crash|rally|"
    r"recover|move up|move down)\b",
    re.I)


def asks_for_advice(q: str) -> bool:
    """A question that wants a call (buy, sell or hold; a target or fair price; where the price goes; "should I"), never one about what
    the company sells or what a figure was."""
    return bool(ADVICE.search(" ".join(str(q or "").split())))


# ---------- the page as numbered lines ----------
_PERIOD = re.compile(r"^(?:(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]* (?:19|20)\d{2}|(?:Q[1-4] )?FY ?\d{2,4}|H[12] FY ?\d{2,4}"
                     r"|(?:19|20)\d{2}(?:-\d{2}(?:-\d{2})?)?|Q[1-4](?: (?:19|20)\d{2})?)$")
_SOURCES = (
    ("sa:", "standalone annual statements"), ("st:", "annual statements"), ("rs:", "annual statements"), ("fund:", "annual statements"),
    ("uses:", "annual statements"), ("pl:", "annual statements"), ("restated:", "restated annual statements"),
    ("q:", "quarterly results"), ("season", "quarterly results"), ("hold:", "shareholding filings"), ("holders:", "shareholding filings"),
    ("named:", "shareholding filings"), ("kpi:", "the company's disclosures"), ("seg:", "segment reporting"),
    ("val:", "exchange closes and filed figures"), ("px:", "exchange closes"), ("assume:", "exchange closes and filed figures"),
    ("mgmt:", "management's statements on calls and in releases"), ("trade", "insider and promoter trade filings"),
    ("move:", "exchange closes on results days"), ("rating:", "credit rating filings"), ("event:", "exchange filings"),
    ("fl:", "the family's filed figures"), ("flf:", "exchange filings"), ("flags:", "the family's filed figures"),
    ("chg", "the latest results against earlier filings"), ("co:peers:", "the peers' filed figures"), ("header:", "the analysis' dates"),
    ("model:", "the analysis' counts"), ("theme:", "the theme's companies' filed figures"), ("layer:", "the theme's companies' filed figures"),
    ("family:", "the family's filed figures"), ("lens:", "the theme's companies' filed figures"), ("claim", "dated news and filings"),
)
_PRICE_KEYS = {"cap", "pe", "pb", "ev_ebitda", "div_yield", "close", "close_date"}
_LABEL_KEYS = ("label", "name", "title", "measure", "metric", "period")
_SKIP = {"text", "ref", "kind", "state", "url", "name", "layer", "ai", "outlet", "bare", "of", "series", "symbol", "group", "better", "id",
         "unit", "keep_order", "top_n", "members", "dropped", "table", "appendix", "two_up", "up", "shared", "span"}
_PLAIN_KEYS = {"", "value", "cell", "title", "text", "label", "note", "sub", "body", "what", "words", "line", "headline"}
_STOP = set("""a an the of in on at to for and or is are was were be been by with from as it its this that these those what which who whom
how many much does did has have had their there than then about over under into per vs versus show shows shown tell me give list
deck page analysis company companies theme industry sector any all each latest last year years""".split())
_SYN = {"average": "median typical", "typical": "median", "loan": "borrowings debt balance", "owe": "borrowings debt balance",
        "interest": "interest cover", "inventory": "working capital", "receivable": "working capital",
        "npa": "asset quality gnpa nnpa", "npas": "asset quality gnpa nnpa", "debt": "borrowings debt leverage balance", "borrowing": "borrowings debt balance",
        "leverage": "debt borrowings balance", "sell": "business makes sold segments", "sells": "business makes sold segments",
        "make": "business makes segments", "makes": "business makes segments", "product": "business makes segments",
        "do": "business makes", "customers": "business sold customers",
        "profit": "profit earned net", "earnings": "profit eps earned", "revenue": "sales revenue", "sales": "sales revenue",
        "turnover": "sales revenue", "promoter": "promoters holding owns", "promoters": "promoters holding owns",
        "shareholding": "holders owns promoters", "owner": "owns holders", "owns": "holders promoters", "pledge": "pledge pledges",
        "dividend": "dividends payout", "dividends": "dividends payout", "valuation": "valued ev/ebitda p/e", "pe": "p/e",
        "multiple": "ev/ebitda p/e valued", "margin": "margin margins ebitda", "margins": "margin margins ebitda",
        "growth": "grew growth", "grow": "grew growth", "grew": "grew growth", "quarter": "quarters quarter", "quarterly": "quarters quarter",
        "cash": "cash cfo", "peer": "peers peer", "peers": "peers peer", "competitors": "peers", "risk": "risks risk", "risks": "risks risk",
        "management": "management promises", "promise": "promises management", "guidance": "promises management",
        "segment": "segments segment", "business": "business segments earns", "roe": "roe return", "roce": "roce return",
        "insider": "trades insiders", "seasonal": "seasons quarter", "season": "seasons", "capital": "capital cet1 car"}


@dataclass
class Fact:
    n: int
    sec: int                     # the section's place on the page, from 1
    section_id: str
    section: str
    text: str
    refs: list[str] = field(default_factory=list)

    def period(self, header: dict) -> str:
        """The period(s) its figures are for: from each ref's "@<period>", else the page's dates (prices or filed figures)."""
        ps: list[str] = []
        for r in self.refs:
            for part in reversed(re.split(r"[@:]", r)[1:]):          # "st:sales@Mar 2026", "hold:Sep 2026@promoter", "px:close@2026-01-12"
                lab = part.split("#")[0].strip()
                if _PERIOD.match(lab):
                    if lab not in ps:
                        ps.append(lab)
                    break
        if ps:
            return ps[0] if len(ps) == 1 else f"{ps[0]} to {ps[-1]}"
        is_price = [r.startswith(("px:", "val:", "assume:")) or (r.startswith("co:") and r.split(":")[-1] in _PRICE_KEYS)
                    for r in self.refs if not r.startswith("header:")]
        out = []
        for want, key, words in ((not all(is_price) or not is_price, "figures_as_of", "filed figures to"),
                                 (any(is_price), "prices_as_of", "the close of")):
            h = (header or {}).get(key) if want else None
            t = h.get("text") if isinstance(h, dict) else h if isinstance(h, str) else ""
            if t:
                out.append(f"{words} {t}")
        return "; ".join(out)

    def source(self) -> str:
        """Where its figures come from, in words (two at most: "annual statements and exchange closes")."""
        out: list[str] = []
        for r in self.refs:
            what = _source_of(r)
            if what and what not in out:
                out.append(what)
        return " and ".join(out[:2]) if out else "the analysis' own words"

    def line(self) -> str:
        return f"F{self.n} [section {self.sec}, {self.section}] {self.text}"


def _source_of(r: str) -> str:
    if r.startswith("co:") and not r.startswith("co:peers:"):
        parts = r.split(":")
        key = parts[2] if len(parts) > 2 else ""
        return {"kpi": "the company's disclosures", "hist": "annual statements", "holding": "shareholding filings",
                "event": "exchange filings", "share": "annual statements"}.get(key, "exchange closes" if key in _PRICE_KEYS else "annual statements")
    return next((what for pre, what in _SOURCES if r.startswith(pre)), "")


def _cell_text(c) -> str:
    if isinstance(c, dict):
        if isinstance(c.get("text"), str):
            return c["text"]
        if isinstance(c.get("spans"), list):
            return _spans(c["spans"])
    if isinstance(c, list):
        return _spans(c)
    return str(c) if isinstance(c, (int, float)) and not isinstance(c, bool) else ""


def _spans(xs) -> str:
    return "".join(str(x.get("text") or "") for x in xs if isinstance(x, dict))


def _is_spans(x) -> bool:
    return isinstance(x, list) and bool(x) and all(isinstance(v, dict) and isinstance(v.get("text"), str) and not set(v) - {
        "text", "ref", "value", "kind", "state", "name", "layer", "ai", "fmt", "url", "outlet"} for v in x)


def _refs(x) -> list[str]:
    out: list[str] = []
    if isinstance(x, dict):
        if isinstance(x.get("ref"), str) and x["ref"]:
            out.append(x["ref"])
        for k, v in x.items():
            if k not in ("ref", "text"):
                out += [r for r in _refs(v) if r not in out]
    elif isinstance(x, list):
        for v in x:
            out += [r for r in _refs(v) if r not in out]
    return out


def _clip(t: str) -> str:
    t = " ".join(str(t or "").split())
    return t if len(t) <= FACT_CHARS else t[:FACT_CHARS - 1].rsplit(" ", 1)[0] + "…"


def _table_lines(b: dict) -> list[tuple[str, list[str]]]:
    """A table's rows, one line each: "<title>: <row name>: <column> <figure>; ...", with the refs it prints."""
    cols = {c.get("id"): str(c.get("label") or "") for c in b.get("columns") or [] if isinstance(c, dict)}
    title = str(b.get("title") or "").strip()
    out = []
    for r in b.get("rows") or []:
        if not isinstance(r, dict):
            continue
        if isinstance(r.get("spans"), list):
            t = _spans(r["spans"])
            if t.strip():
                out.append((f"{title}: {t}" if title else t, _refs(r["spans"])))
            continue
        cells = r.get("cells") if isinstance(r.get("cells"), dict) else {}
        name, parts = "", []
        for cid, c in cells.items():
            t = _cell_text(c).strip()
            if not t or t in ("–", "-"):
                continue
            is_name = isinstance(c, dict) and ("name" in c or "layer" in c or "of" in c) and not c.get("ref")
            if not name and (is_name or (isinstance(c, dict) and not c.get("ref") and cid == next(iter(cells)))):
                name = t
                continue
            lab = cols.get(cid, "")
            parts.append(f"{lab} {t}".strip() if lab else t)
        if not parts:
            continue
        body = "; ".join(parts)
        line = ": ".join(x for x in (title, name, body) if x)          # a row with no name of its own is its figures (its key is an id)
        out.append((line, _refs(cells)))
    return out


def _meta_lines(b: dict) -> list[tuple[str, list[str]]]:
    """A visual's printed figures and words (its meta), one line per item that holds them: the item's name, then each figure with its
    label ("Return on equity: Mar 2017 18.4%; Mar 2018 18.4%")."""
    meta = b.get("meta") if isinstance(b.get("meta"), dict) else {}
    names = {}
    for k in ("cols", "columns"):
        for c in meta.get(k) if isinstance(meta.get(k), list) else []:
            if isinstance(c, dict) and c.get("id"):
                names[str(c["id"])] = str(c.get("label") or c["id"])
    for k, lab in (("x", meta.get("x_label")), ("y", meta.get("y_label"))):
        if isinstance(lab, str) and lab:
            names[k] = lab
    groups: dict[tuple, list[tuple[str, str, str | None]]] = {}
    order: list[tuple] = []

    def label_of(d: dict) -> str:
        for k in _LABEL_KEYS + ("date",):
            v = d.get(k)
            if isinstance(v, str) and v.strip():
                return v.strip()
        return ""

    def add(path: tuple, item: tuple[str, str, str | None]) -> None:
        if path not in groups:
            groups[path] = []
            order.append(path)
        groups[path].append(item)

    def is_cell(v) -> bool:
        return isinstance(v, dict) and isinstance(v.get("text"), str) and not isinstance(v.get("cells"), dict)

    def walk(x, path: tuple, key: str):
        if isinstance(x, dict):
            if is_cell(x):
                t = x["text"].strip()
                if t and t not in ("–", "-"):
                    add(path, (names.get(key, "" if key in _PLAIN_KEYS else key.replace("_", " ")), t, x.get("ref")))
                return
            lab = label_of(x)
            sub = next((_spans(v).strip() for k, v in x.items() if k != "text" and _is_spans(v)), "")
            direct = [(k, v) for k, v in x.items() if k not in _SKIP and is_cell(v)]
            deeper = [v for k, v in x.items() if k not in _SKIP and not _is_spans(v) and not is_cell(v) and isinstance(v, (dict, list)) and v]
            if lab and len(direct) == 1 and not deeper:
                # an item with one figure (a chart's point, a tile): "<its label> <its figure>", beside its siblings
                t = direct[0][1]["text"].strip()
                if t and t not in ("–", "-"):
                    add(path, (lab, f"{t} ({sub})" if sub else t, direct[0][1].get("ref")))
                return
            here = path + ((lab,) if lab else ())
            for k, v in x.items():
                if k in _SKIP or (k == "value" and not isinstance(v, (dict, list))) or _is_spans(v):
                    continue
                if k in _LABEL_KEYS + ("date",) and isinstance(v, str):
                    continue
                walk(v, here, k if not lab else (k if k not in ("value", "cell") else ""))
            if sub and here in groups:
                groups[here] = [(lf, f"{t} ({sub})" if i == len(groups[here]) - 1 else t, r) for i, (lf, t, r) in enumerate(groups[here])]
        elif isinstance(x, list):
            for v in x:
                walk(v, path, key)

    walk(meta, (), "")
    title = str(b.get("title") or "").strip()
    out = []
    for p in order:
        head = ", ".join(x for x in p if x)
        lead = ": ".join(x for x in (title, head) if x)
        chunk, refs, size = [], [], len(lead)
        for lf, t, r in groups[p] + [("", "", None)]:
            item = f"{lf} {t}".strip() if lf else t
            if chunk and (not item or size + len(item) + 2 > FACT_CHARS - 10):
                body = "; ".join(chunk)
                out.append((f"{lead}: {body}" if lead else body, refs))
                chunk, refs, size = [], [], len(lead)
            if item:
                chunk.append(item)
                size += len(item) + 2
                if r:
                    refs.append(r)
    return out


def facts_of(spec: dict) -> tuple[list[Fact], list[dict]]:
    """Every section of a page as numbered lines (its headline, each table row, each visual's items; a figure printed twice in a section
    once), and the sections [{"n", "id", "title"}] in the page's order."""
    facts: list[Fact] = []
    sections = []
    for si, s in enumerate((spec or {}).get("sections") or [], start=1):
        if not isinstance(s, dict):
            continue
        sid, title = str(s.get("id") or si), str(s.get("title") or s.get("id") or f"Section {si}")
        sections.append({"n": si, "id": sid, "title": title})
        seen: set[str] = set()
        lines: list[tuple[str, list[str]]] = []
        head = _spans(s["headline_spans"]) if _is_spans(s.get("headline_spans")) else str(s.get("headline") or "")
        if head.strip():
            lines.append((head, _refs(s.get("headline_spans") or [])))
        blocks = [b for b in s.get("blocks") or [] if isinstance(b, dict)]
        for b in sorted(blocks, key=lambda b: 0 if b.get("kind") in ("table", "text") else 1):     # a table names its figures best
            got = _table_lines(b) if b.get("kind") in ("table", "text") or b.get("rows") else []
            got += _meta_lines(b) if b.get("meta") else []
            for text, refs in got:
                if refs and all(r in seen for r in refs) and len(refs) > 0:
                    continue
                seen.update(refs)
                lines.append((text, refs))
            if b.get("how_to_read") and b.get("kind") == "text":
                lines.append((str(b["how_to_read"]), []))
        for text, refs in lines:
            t = _clip(text)
            if t:
                facts.append(Fact(len(facts) + 1, si, sid, title, t, refs))
    return facts, sections


def _words(t: str) -> list[str]:
    out = []
    for w in re.findall(r"[a-z0-9/&%]+", str(t or "").lower()):
        if w in _STOP or len(w) < 2:
            continue
        out.append(w[:-1] if len(w) > 4 and w.endswith("s") else w)
    return out


def pick(facts: list[Fact], sections: list[dict], q: str) -> list[Fact]:
    """The lines of the sections the question is about (the best MAX_SECTIONS by the question's words, a word that every section has
    counting little), at most MAX_FACTS lines and MAX_CHARS characters; with no section matching, the page's first two."""
    want = []
    for w in _words(q):
        want.append(w)
        want += _words(_SYN.get(w, "")) if w in _SYN else []
    want = list(dict.fromkeys(want))
    by_sec: dict[int, list[Fact]] = {}
    for f in facts:
        by_sec.setdefault(f.sec, []).append(f)
    bag = {s["n"]: set(_words(s["title"] + " " + " ".join(f.text for f in by_sec.get(s["n"], [])))) for s in sections}
    title_words = {s["n"]: set(_words(s["title"])) for s in sections}
    df = {w: sum(1 for b in bag.values() if w in b or any(x.startswith(w) for x in b if len(w) >= 4)) for w in want}
    score = {}
    for s in sections:
        b, n = bag[s["n"]], max(1, len(sections))
        sc = 0.0
        for w in want:
            hit = w in b or (len(w) >= 4 and any(x.startswith(w) for x in b))
            if hit:
                sc += (1.0 + (2.0 if w in title_words[s["n"]] else 0.0)) * (1.0 + (n - df[w]) / n)
        if s["id"] in ("appendix",) or s["id"].startswith("app"):
            sc *= 0.6                                    # the appendix repeats the pages in long tables: last among equals
        score[s["n"]] = sc
    ranked = [n for n in sorted(score, key=lambda n: (-score[n], n)) if score[n] > 0][:MAX_SECTIONS]
    if not ranked:
        ranked = [s["n"] for s in sections[:2]]
    # each section its share of the room, so one long section (an appendix) never crowds out the others; within a section its headline
    # first, then the lines with most of the question's words
    room, out = max(1500, MAX_CHARS // len(ranked)), []
    per = max(10, MAX_FACTS // len(ranked))

    def hits(f: Fact) -> int:
        ws = set(_words(f.text))
        return sum(1 for w in want if w in ws or (len(w) >= 4 and any(x.startswith(w) for x in ws)))
    for n in ranked:
        fs = by_sec.get(n, [])
        lead = fs[:1]                    # the section's headline (or its first line)
        rest = sorted(fs[1:], key=lambda f: (-hits(f), f.n))
        chars, took = 0, []
        for f in lead + rest:
            if len(took) >= per or chars + len(f.text) > room:
                continue
            took.append(f)
            chars += len(f.text)
        out += took
    return sorted(out[:MAX_FACTS], key=lambda f: f.n)


# ---------- the number check ----------
_NUM = re.compile(r"(?<![A-Za-z0-9.])[+\-−–]?\d[\d,]*(?:\.\d+)?")


def _norm(tok: str) -> str:
    t = tok.replace(",", "").replace("−", "").replace("–", "").replace("-", "").lstrip("+")
    try:
        return format(Decimal(t).normalize(), "f")
    except InvalidOperation:
        return t


def numbers(text: str) -> list[str]:
    """The numbers a text prints, normalised (no commas, no sign, no trailing zeros): "₹1,234.50 cr" -> "1234.5", "−2.2%" -> "2.2".
    A digit inside a word (Q1, FY26, CET1, EV/EBITDA's none) is part of the word, never a number."""
    return [_norm(m.group(0)) for m in _NUM.finditer(str(text or ""))]


_YEAR = re.compile(r"(?:19|20)\d{2}")


def ungrounded(sentence: str, context: str, cited: str | None = None) -> list[str]:
    """The numbers in `sentence` that the lines never print: a figure must be in the lines the sentence cites (`cited`), so a figure of
    one line is never shown under another's source; a year may be any line's (`context`)."""
    have = set(numbers(context))
    own = have if cited is None else set(numbers(cited))
    return [n for n in numbers(sentence) if n not in (have if _YEAR.fullmatch(n) else own)]


# a word that judges (a call in other words) is left out unless the lines it cites print it themselves (the analysis' own words)
_JUDGE = re.compile(r"\b(cheap|cheaper|expensive|attractive|unattractive|bargain|undervalued|overvalued|healthy|unhealthy|risky|safe|safer|"
                    r"good|bad|great|poor|excellent|impressive|worrying|concerning|solid|robust|weak|strong|stellar|disappointing|"
                    r"best|worst|better|worse)\b", re.I)


def judges(sentence: str, cited: str) -> bool:
    """A judging word ("cheap", "strong", "worrying") the lines the sentence cites never print."""
    have = {w.lower() for w in _JUDGE.findall(cited)}
    return any(w.lower() not in have for w in _JUDGE.findall(sentence))


def tied(sentence: str, cited: str, share: float = 0.4) -> bool:
    """Whether a sentence's own words come from the lines it cites: at least `share` of its content words (four letters or more, its
    figures aside) are in them, a word matching on its first five letters (paraphrase allowed, a claim from nowhere not)."""
    def stems(t: str) -> list[str]:
        return [w[:5] for w in re.findall(r"[a-z][a-z/&'-]{3,}", t.lower()) if w not in _STOP and w not in _TIE_SKIP]
    words = stems(sentence)
    if not words:
        return True
    have = set(stems(cited))
    return sum(1 for w in words if w in have) >= share * len(words)


_TIE_SKIP = {"analysis", "shows", "showed", "show", "this", "that", "with", "were", "was", "from", "against", "while", "also", "which",
             "where", "when", "their", "there", "these", "those", "than", "then", "into", "over", "under", "since", "about", "each", "both",
             "year", "years", "period", "periods", "latest", "figure", "figures", "company", "companies", "theme", "part", "parts"}


# ---------- the AI ----------
SYSTEM = """You answer a reader's question about one research document (a company's or an industry theme's analysis) using ONLY the
numbered lines given (F1, F2, ...). Reply with JSON only:
{"answerable": true or false, "sentences": [{"text": "...", "facts": ["F3", "F7"]}], "missing": "..."}
Rules:
- 1 to 4 short, whole sentences in plain English, written as a reader would say them ("Promoters held 39.1% of the shares in Sep
  2026."), never a line pasted as it is with its labels, colons and semicolons. Each sentence lists the lines it rests on in "facts".
- Copy every figure exactly as a line prints it, with its unit and period. Never round, add, subtract, divide or work out a new figure,
  a change or a growth rate that no line prints.
- The question may be misspelt or loosely put: answer what the reader means. If the lines hold only part of it, or the nearest measure
  of it (a median when an average is asked, debt to equity when the amount of debt is asked, a figure for each part when one for the
  whole is asked), that IS an answer: give those figures, and say in "missing", in one short sentence with no figure, what the analysis
  doesn't hold ("The analysis doesn't split debt into working-capital loans and other loans."). Otherwise "missing" is "".
- Reply {"answerable": false, "sentences": [], "missing": ""} only when no line bears on the question at all.
- Facts only: never say whether to buy, sell or hold, never give a price target, a fair value or a forecast, never call anything cheap,
  expensive, good or bad.
- Never mention the line numbers, the section numbers, "the lines" or "the facts" in a sentence's text; say "the analysis shows" if
  you must."""


def _ask_ai(system: str, text: str) -> dict:
    if ASK is not None:
        return ASK(system, text, MAX_TOKENS)
    from .ai_writer import ask_json
    return ask_json(system, text, MAX_TOKENS)


def prompt(page: dict, kind: str, chosen: list[Fact], q: str) -> str:
    h = page.get("header") or {}
    name = str(h.get("name") or page.get("theme_id") or "")
    dates = []
    for k, w in (("figures_as_of", "figures to"), ("prices_as_of", "prices to the close of")):
        v = h.get(k)
        t = v.get("text") if isinstance(v, dict) else v if isinstance(v, str) else ""
        if t:
            dates.append(f"{w} {t}")
    what = "a company's analysis" if kind == "company" else "an industry theme's analysis"
    return (f"Document: {name} ({what}){', ' + ', '.join(dates) if dates else ''}.\nLines:\n"
            + "\n".join(f.line() for f in chosen) + f"\n\nQuestion: {q}")


_FREF = re.compile(r"\s*[\[(]?\b(?:F\d+(?:\s*[,;&]\s*|\s+and\s+)?)+[\])]?")


_NOT_HELD = re.compile(r"\b(?:doesn't|does not|isn't|is not|aren't|are not|don't|do not|no|not|without|only)\b", re.I)


def missing_of(raw) -> str:
    """What the AI says the analysis doesn't hold, kept only as that: one short sentence that says so, with no figure, call or judging word."""
    from .ask import recommends
    t = " ".join(_FREF.sub(" ", str((raw if isinstance(raw, dict) else {}).get("missing") or "").replace("’", "'")).split())
    if not 12 <= len(t) <= 220 or numbers(t) or not _NOT_HELD.search(t) or recommends(t) or asks_for_advice(t) or _JUDGE.search(t):
        return ""
    return t if t.endswith((".", "!", "?")) else t + "."


def nearest(facts: list[Fact], sections: list[dict], q: str) -> dict | None:
    """R211 (the owner's "what the average amount of debt these companies carry…" got a bare "doesn't hold what's needed" over a page with a
    balance sheets section): with no answer, the page's own line closest to the question: the lead line of the section whose title or lead
    holds the question's own words, a word most sections have counting for nothing. None when no such section is there."""
    own = list(dict.fromkeys(_words(q)))
    want = {w: 1.0 for w in own} | {x: 0.5 for w in own for x in _words(_SYN.get(w, "")) if x not in own}
    lead: dict[int, Fact] = {}
    for f in facts:
        if f.refs and f.sec not in lead:
            lead[f.sec] = f
    bags = {s["n"]: set(_words(s["title"] + " " + lead[s["n"]].text)) for s in sections if s["n"] in lead and not s["id"].startswith("app")}
    rare = {w: v for w, v in want.items() if 0 < sum(1 for b in bags.values() if w in b) <= max(1, len(bags) // 3)}
    best = max(bags, key=lambda n: (sum(v for w, v in rare.items() if w in bags[n]), -n), default=None)
    if best is None or not any(w in bags[best] for w in rare):
        return None
    f = lead[best]
    return {"section_id": f.section_id, "section": f.section, "line": f.text}


def check(raw, chosen: list[Fact], header: dict) -> dict:
    """The AI's reply kept to what the lines hold: a sentence stays only when it names a line it was given, gives no advice and prints
    no figure those lines don't (the number check). {"answerable", "sentences": [{"text", "cites": [n]}], "citations", "left_out"}."""
    from .ask import recommends
    given = {f"F{f.n}": f for f in chosen}
    context = "\n".join(f.text for f in chosen)
    left = {"figures": 0, "advice": 0, "uncited": 0}
    raw = raw if isinstance(raw, dict) else {}
    sents = raw.get("sentences") if isinstance(raw.get("sentences"), list) else []
    kept, cited = [], []
    for s in sents[:6]:
        if not isinstance(s, dict):
            continue
        text = re.sub(r"\s+([.,;:!?])", r"\1", " ".join(_FREF.sub(" ", str(s.get("text") or "")).split()))[:500].strip()
        if not text:
            continue
        ids = [str(x).strip().upper() for x in (s.get("facts") or []) if isinstance(x, (str, int))]
        ids = [i if i.startswith("F") else f"F{i}" for i in ids]
        mine = [given[i] for i in dict.fromkeys(ids) if i in given]
        if not mine:
            left["uncited"] += 1
            continue
        cited_text = " ".join(f.text for f in mine)
        if recommends(text) or asks_for_advice(text) or judges(text, cited_text):
            left["advice"] += 1
            continue
        if ungrounded(text, context, cited_text):
            left["figures"] += 1
            continue
        if not tied(text, cited_text):
            left["uncited"] += 1
            continue
        nums = []
        for f in mine:
            if f.n not in cited:
                cited.append(f.n)
            nums.append(cited.index(f.n) + 1)
        kept.append({"text": text, "cites": nums})
    by_n = {f.n: f for f in chosen}
    cites = [{"n": i + 1, "section_id": by_n[fn].section_id, "section": by_n[fn].section, "sec": by_n[fn].sec,
              "period": by_n[fn].period(header), "source": by_n[fn].source(), "line": by_n[fn].text} for i, fn in enumerate(cited)]
    answerable = bool(raw.get("answerable", True)) and bool(kept)
    return {"answerable": answerable, "sentences": kept if answerable else [], "citations": cites if answerable else [], "left_out": left}


def note_of(left: dict) -> str:
    """What was left out of the answer, in words ("" when nothing was)."""
    parts = []
    if left.get("figures"):
        n = left["figures"]
        parts.append(f"{n} sentence{'s' if n > 1 else ''} with a figure the analysis doesn't print")
    if left.get("advice"):
        n = left["advice"]
        parts.append(f"{n} sentence{'s' if n > 1 else ''} that read{'' if n > 1 else 's'} as advice or opinion")
    if left.get("uncited"):
        n = left["uncited"]
        parts.append(f"{n} sentence{'s' if n > 1 else ''} not tied to what the analysis says")
    return ("Left out of this answer: " + "; ".join(parts) + ".") if parts else ""


def answer(page: dict, kind: str, q: str) -> dict:
    """Ask the AI about this page and check its reply (raises AIError / AIBusy when it can't answer)."""
    from . import ai_spend
    facts, sections = facts_of(page)
    chosen = pick(facts, sections, q)
    if not chosen:
        return {"answerable": False, "sentences": [], "citations": [], "left_out": {}, "micros": 0}
    meter: dict = {}
    with ai_spend.metered(meter):
        raw = _ask_ai(SYSTEM, prompt(page, kind, chosen, q))
    out = check(raw, chosen, page.get("header") or {})
    out["micros"] = int(meter.get("micros") or 0)
    if out["answerable"]:
        out["missing"] = missing_of(raw)
    else:
        out["nearest"] = nearest(facts, sections, q)
    return out


# ---------- the day's use, for Admin ----------
def _record(plan: str, status: str, kind: str, subject: str, q: str, left: dict | None = None, micros: int = 0) -> None:
    """Add one question to today's row (kept DAYS_KEPT days, the last RECENT_KEPT questions). Never raises."""
    day = day_key()
    from .intel.routes import IST
    now = datetime.now(IST).isoformat(timespec="minutes")

    def fn(cur):
        try:
            data = json.loads(cur or "{}")
        except ValueError:
            data = {}
        data = data if isinstance(data, dict) else {}
        d = data.get(day) if isinstance(data.get(day), dict) else {}
        d["questions"] = int(d.get("questions") or 0) + (status != "refused")
        d[status] = int(d.get(status) or 0) + 1
        bp = d.get("by_plan") if isinstance(d.get("by_plan"), dict) else {}
        if status != "refused":
            bp[plan] = int(bp.get(plan) or 0) + 1
        d["by_plan"] = bp
        for k, v in (left or {}).items():
            d[f"left_{k}"] = int(d.get(f"left_{k}") or 0) + int(v or 0)
        d["micros"] = int(d.get("micros") or 0) + int(micros or 0)
        rec = d.get("recent") if isinstance(d.get("recent"), list) else []
        rec = ([{"at": now, "kind": kind, "subject": subject[:80], "q": q[:140], "status": status, "plan": plan, "micros": int(micros or 0)}]
               + rec)[:RECENT_KEPT]
        d["recent"] = rec
        data[day] = d
        keep = sorted(data, reverse=True)[:DAYS_KEPT]
        return json.dumps({k: data[k] for k in keep})
    try:
        db.update_setting(DAYS_ROW, fn)
    except Exception as e:                       # noqa: BLE001  (the count of record is usage_events; this row is Admin's view)
        print("ask deck: the day's row not written:", type(e).__name__)


def days() -> dict:
    try:
        data = json.loads(db.get_setting(DAYS_ROW) or "{}")
        return data if isinstance(data, dict) else {}
    except Exception:                            # noqa: BLE001
        return {}


# ---------- the pages ----------
def company_page(profile: dict, region: str, symbol: str) -> tuple[dict, str]:
    """The company's web page as GET /research/deep/<sym>/web gives this reader, under its rules: a plan that makes company decks, and
    the company's deck counted this month on a capped plan (the reader opened it). Built from what is stored only."""
    from . import main
    from .company_engine import serve as company_serve
    region = main.deep_region(region)
    sym = main.deep_symbol(symbol, region)
    if main.deck_refusal(profile, "company", "pdf"):
        main.upgrade("Questions about a company's full analysis come with the plans that make company decks (Basic and Pro).", "ask_plan")
    mark = f"deck:{region}:{sym}"
    counted = admin.is_admin(profile) or main.decks_limit(profile) is None or bool(db.count_usage(profile["id"], mark, main.month_start_iso()))
    if not counted:
        err(409, "ask_open_first", "Open the full analysis on this page first; then ask about it.")
    md = company_serve.served_mode(region, sym)
    got = company_serve.v2_web(region, sym, "", wait=0.0, audience=main.company_deck_audience(profile), last_good=md == "last_good")
    if not isinstance(got, dict) or not isinstance(got.get("docspec_web"), dict) or got.get("preparing"):
        err(409, "ask_not_ready", "This company's full analysis isn't ready yet, so there is nothing to ask about.")
    return got["docspec_web"], sym


def theme_page(profile: dict, region: str, q: str) -> tuple[dict, str]:
    """A theme's web page as GET /research/theme-dive gives this reader (its plan's variant), only for a theme the library holds: asking
    never maps a new theme."""
    from .intel import theme_library, theme_routes
    from .intel.routes import region_of
    r = region_of(region)
    name = " ".join(str(q or "").split())[:80]
    if not name or theme_library.stored(r, name) is None:
        err(409, "ask_not_ready", "This theme's analysis isn't ready yet, so there is nothing to ask about.")
    resp = theme_routes.theme_dive(name, r, False, profile)
    body = json.loads(resp.body) if hasattr(resp, "body") else resp
    spec = body.get("docspec_web") if isinstance(body, dict) else None
    if not isinstance(spec, dict) or not spec.get("sections"):
        err(409, "ask_not_ready", "This theme's analysis isn't ready yet, so there is nothing to ask about.")
    return spec, name


# page sources (tests and the fake world may set their own: (profile, region, subject) -> (DocSpec dict, subject))
PAGES = {"company": company_page, "theme": theme_page}


# ---------- routes ----------
class AskReq(BaseModel):
    kind: str = Field(..., pattern="^(company|theme)$")
    region: str = Field("IN", max_length=4)
    subject: str = Field(..., min_length=1, max_length=120)       # the company's symbol, or the theme's name
    question: str = Field(..., min_length=1, max_length=600)


def _status(profile: dict, s: dict | None = None) -> dict:
    s = s or settings()
    limit = cap_of(profile, s)
    used = used_today(profile) if s["on"] else 0
    return {"on": s["on"], "limit": limit, "used": used, "left": None if limit is None else max(0, limit - used), "plan": paid_plan(profile)}


@router.get("/ask-deck/status")
def ask_status(profile=Depends(current_profile)):
    """Whether the question box shows (the switch), and the reader's questions today: {"on", "limit", "used", "left", "plan"}."""
    return _status(profile)


@router.post("/ask-deck")
def ask_route(req: AskReq, profile=Depends(current_profile)):
    s = settings()
    if not s["on"]:
        err(409, "ask_off", OFF)
    q = " ".join(req.question.split())[:MAX_Q]
    if not q:
        err(400, "ask_empty", "Type a question about this analysis.")
    limit = cap_of(profile, s)
    plan = paid_plan(profile)
    if limit == 0:
        nxt = next((p for p in ("basic", "pro") if s["caps"][p] > 0 and p != plan), None)
        err(402, "ask_plan", f"Asking questions of an analysis comes with the {nxt.title() if nxt else 'Pro'} plan.")
    if asks_for_advice(q):
        _record(plan, "refused", req.kind, req.subject, q)
        return {"status": "refused", "message": REFUSAL, "sentences": [], "citations": [], **_status(profile, s)}
    page, subject = PAGES[req.kind](profile, req.region, req.subject)
    from .ai_reply import AIBusy, AIError
    with _own_slot(profile, limit), _SiteSlot(s["global"]):
        try:
            got = answer(page, req.kind, q)
        except AIBusy:
            err(503, "ai_busy", "The AI is busy right now. Try again in a minute; this didn't use a question.")
        except AIError:
            err(503, "ai_failed", "The AI couldn't answer just now. Try again in a minute; this didn't use a question.")
        db.add_usage(profile["id"], KIND)
    status = "answered" if got["answerable"] else "unanswerable"
    _record(plan, status, req.kind, subject, q, got.get("left_out"), got.get("micros", 0))
    out = {"status": status, "sentences": got["sentences"], "citations": got["citations"], "note": note_of(got.get("left_out") or {}),
           "missing": got.get("missing") or "", **_status(profile, s)}
    if status == "unanswerable":
        out["message"], out["nearest"] = UNANSWERABLE, got.get("nearest")
    return out


class AskSettingsReq(BaseModel):
    on: bool | None = None
    caps: dict[str, int] | None = None
    global_cap: int | None = Field(None, ge=0, le=MAX_GLOBAL)


def admin_view() -> dict:
    from . import pricing
    s = settings()
    rows = days()
    today = rows.get(day_key()) or {}
    try:
        fx = float(pricing.usd_inr()["rate"])
    except Exception:                            # noqa: BLE001
        fx = None
    week = [{"day": d, **{k: v for k, v in rows[d].items() if k != "recent"}} for d in sorted(rows, reverse=True)]
    return {"settings": s, "limits": {"per_account": MAX_PER_ACCOUNT, "global": MAX_GLOBAL}, "site_today": site_today(), "day": day_key(),
            "today": {k: v for k, v in today.items() if k != "recent"}, "recent": today.get("recent") or [], "days": week, "usd_inr": fx}


@admin_router.get("")
def ask_admin(_=Depends(admin.admin_profile)):
    """The switch, the caps and the use: today's questions (by plan, what was left out, the AI's cost), the last days and the latest
    questions."""
    return admin_view()


@admin_router.put("")
def ask_admin_save(req: AskSettingsReq, _=Depends(admin.admin_profile)):
    if req.caps is not None and any(p not in DEFAULTS["caps"] or not 0 <= int(n) <= MAX_PER_ACCOUNT for p, n in req.caps.items()):
        err(400, "bad_caps", f"Each plan's questions a day is 0 to {MAX_PER_ACCOUNT}.")
    save_settings(req.on, req.caps, req.global_cap)
    return admin_view()


def forget() -> None:
    """Tests: nothing held."""
    with _site_lock:
        _site_held["n"] = 0

