"""rm199: moved unchanged from app/guide_primer.py (the industry primer is the theme engine guide's, not the v1 deck's).

guide168 (the owner's verdict on the live Airlines and travel guide, 11 Dec: "you need to work on them so much"): the industry primer
the "How the industry works" guide (guide_deck.py) is built around: how the money flows between the industry's actors, how each part of the
value chain earns, the industry's own measures, its main costs, what moves it, the regulators and rules of its market, questions to ask
when reading a company of it, and its own words.

Education only, from general knowledge, written by AI once a theme map and kept for everyone in the shared store (app/computed.py, kind
KIND), keyed by the market, the theme, the map's time and PRIMER_VERSION: one AI call a map, and one more for the parts it gave no usable
steps for (ask_missing), asked by the guide's route in the theme AI parts' background thread (theme_routes.later), never in a loop. Nothing
in it is a figure: every sentence with a digit in it (but a year or a rule's own number, "Section 234C") is dropped, and so is every
sentence the decks' prose gate (deck.prose_flag) or the guide's advice words would fault. The figures the guide prints are the companies'
reported ones only."""
import hashlib
import json
import re
import time

from . import text as D          # rm199: the text rules moved out of deck.py (deckkit/text.py), unchanged

PRIMER_VERSION = 4                    # guide201 (19 Dec): 4, the beginner's explainer: what the industry makes and who buys it, how it is made, its product types, its cost lines, drivers and glossary with drawn icons, and questions with what good looks like
# 3: part of the stored primer's key: a change of prompt or rules writes it again (guide183, rel158, 11 Dec: 3, the prompt asks for rules, regulators and schemes in force on today's date, with an "in_force" field and as_of)
# guide172: 2 (the live Airlines guide's "Hotels and resorts" and the NBFC guide's "Vehicle finance" parts given no steps, the generic
# "Service providers" template in their place): a part keeps two steps or more that pass, a step's name may be four words and its line a
# longer sentence, and the parts the answer gave no usable steps for are asked about once more, alone (ask_missing)
KIND = "theme:primer"
RETRY_AFTER = 24 * 3600               # an answer that gave nothing usable is asked again after a day, not on every guide
LIMITS = {"actors": (4, 7), "flows": (3, 9), "steps": (2, 4), "kpis": (4, 8), "costs": (3, 6), "drivers": (4, 8), "rules": (2, 6),
          "questions": (4, 6), "glossary": (0, 15),
          # guide201: the explainer's lists (fewer than the first is too little to draw: left out, and asked about once more)
          "makes": (2, 6), "buyers": (2, 5), "making": (4, 7), "types": (2, 6)}
GLOSSARY_MIN = 10                     # guide201: the words to know; fewer are asked about once more (ask_missing), and the gate counts them
# guide201: steps that would fit any business (the fixture's "Buy materials, Make goods, Offer to dealers" on every part): a part whose steps
# are mostly these, or whose steps repeat another part's, has none (asked about once more; never one generic chain repeated across parts)
GENERIC_STEPS = frozenset({
    "buy materials", "purchase materials", "source materials", "procure materials", "buy inputs", "purchase inputs", "get materials",
    "make goods", "make products", "produce goods", "manufacture goods", "manufacture products", "manufacture", "produce", "production",
    "offer goods", "offer products", "sell goods", "sell products", "offer to dealers", "sell to dealers", "offer to customers",
    "sell to customers", "deliver goods", "deliver products", "distribute goods", "distribute products", "market products", "marketing",
    "sales", "collect payment", "collect payments", "get paid", "earn revenue", "earn money", "make money", "serve customers",
    "provide services", "offer services", "deliver services", "find customers", "win customers"})
DRIVER_KINDS = ("demand", "prices", "input costs", "regulation", "cycle", "seasonality", "competition", "technology", "funding")
# words that make a fact advice, a forecast or a judgement of a share (the guide's tests' list, beside deck.prose_flag's)
ADVICE = re.compile(r"\b(?:buy|sell|hold|holds|target|targets|recommend\w*|undervalued|overvalued|cheap|expensive|attractive|outperform\w*|"
                    r"underperform\w*|forecast\w*|expect\w*|likely|should|upside|downside|multibagger|"
                    r"good stock|bad stock|best|worst)\b", re.I)
_YEAR = re.compile(r"\b(?:19|20)\d{2}\b")
_RULE_NO = re.compile(r"\b(?:Sections?|Sec\.|Rules?|Regulations?|Articles?|Schedule|Chapter|Clause|Form|Part|Title|Ind AS|IFRS|ASC|"
                      r"Basel)\s+[0-9]+[A-Za-z]{0,2}(?:\s*\([0-9A-Za-z]+\))*(?:-[0-9A-Za-z]+)?", re.I)
_SHARE_WORDS = re.compile(r"\b(?:per ?cent|percentage points?|two[- ]thirds|one[- ]third|a third of|three[- ]quarters|a quarter of|half of|"
                          r"basis points?|bps)\b", re.I)
_HALF_NAME = re.compile(r"\s*\((?:larger|smaller)\)\s*$", re.I)


# a business's own trade said without the words the guide keeps for advice: "sell seats" as "offer seats", "buy fuel" as "purchase fuel"
# (only after the decks' gate has read the sentence as written, so "buy the shares" is still left out)
_TRADE = re.compile(r"\b(sell|buy)\b", re.I)


def _trade_words(text: str) -> str:
    def swap(m):
        w = {"sell": "offer", "buy": "purchase"}[m.group(1).lower()]
        return w.capitalize() if m.group(1)[0].isupper() else w
    return _TRADE.sub(swap, text)


# deck._TRADE_ADVICE without its sentence-start rule: a step's name is said as a command ("Sell seats"), which is a business's trade
_TRADE_ADVICE = re.compile(
    r"\b(?:should|must|to consider|consider|a|strong|rated|rating|upgraded to|downgraded to|time to)\s+(?:not\s+)?(?:buy|sell|accumulate)\b(?!-)"
    r"|\b(?:buy|sell|accumulate)\s+(?:(?:the|its|this|these|their|more|some|our)\s+)?(?:shares?|stocks?|stakes?|positions?|rating|calls?|signals?|"
    r"now|on (?:dips|weakness|strength|declines)|the dips?|the rally|for the long term)\b", re.I)


def _advice_trade(text: str) -> str | None:
    """"Buy the shares", "should sell", "a buy": a trade word used as advice, read before the words are swapped (_trade_words)."""
    m = _TRADE_ADVICE.search(text or "")
    return f"advice: {m.group(0).strip()}" if m else None


# ---------- the words a primer may carry ----------
def numberless(text: str) -> bool:
    """No figure in it: no digit once its years and rules' own numbers are set aside, and no share said in words."""
    t = _YEAR.sub(" ", _RULE_NO.sub(" ", str(text or "")))
    return not re.search(r"\d", t) and not _SHARE_WORDS.search(t)


def why_not(text: str) -> str | None:
    """Why a sentence can't go in the guide: a figure, an advice word or forecast, an inferred cause; None when it can."""
    if not numberless(text):
        return "a figure"
    flag = D.prose_flag(text)
    if flag:
        return flag
    m = ADVICE.search(str(text).replace("shareholders", ""))
    return f"advice word: {m.group(0)}" if m else None


def plain(text, limit: int, dropped: list | None = None) -> str:
    """AI prose for a page: its sentences that pass (why_not), whole, up to `limit` characters; "" when none do."""
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    if not text:
        return ""
    keep = []
    for s in D._SENT.split(text):
        s = s.strip()
        if not s:
            continue
        why = _advice_trade(s) or why_not(_trade_words(s))
        if why:
            if dropped is not None:
                dropped.append({"text": s[:200], "why": why})
            continue
        s = _trade_words(s)
        keep.append(s if s[-1:] in ".!?" else s + ".")
    if not keep:
        return ""
    got = D.sentences(" ".join(keep), limit)
    if "…" in got:              # guide172: a sentence longer than the page holds was left out without a word; now it is said
        if dropped is not None:
            dropped.append({"text": text[:200], "why": "too long"})
        return ""
    return got


def label(text, chars: int, words: int, dropped: list | None = None) -> str:
    """A short AI name (an actor, a step, a measure): one phrase, at most `words` words and `chars` characters, passing why_not; no full stop."""
    t = re.sub(r"\s+", " ", str(text or "")).strip().strip(" .;:,")
    if not t:
        return ""
    why = _advice_trade(t) or why_not(_trade_words(t)) or ("too long" if len(t) > chars or len(t.split()) > words else None)
    if why:
        if dropped is not None:
            dropped.append({"text": t[:200], "why": why})
        return ""
    t = _trade_words(t)
    return t[:1].upper() + t[1:]


def norm(name) -> str:
    """A part's name for matching: a split half's "(larger)"/"(smaller)" left off, lower case, letters and digits only."""
    return re.sub(r"[^a-z0-9]+", " ", _HALF_NAME.sub("", str(name or "")).lower()).strip()


def part_names(m: dict) -> list[str]:
    """The map's parts as the guide shows them: each layer once, the halves of a layer split by market value as one; guide172: as the guide
    (guide_deck.parts_of), the official industries' leftover companies ("Other airlines and travel companies") not a part of their own
    when the map has two or more parts of its own, so the primer is never asked how a leftover group earns."""
    layers = [x for x in m.get("value_chain") or [] if isinstance(x, dict) and x.get("layer")]
    own = [x for x in layers if not x.get("official") and x.get("basis") != "rest"]
    if len({norm(x["layer"]) for x in own}) >= 2:
        layers = own
    out, seen = [], set()
    for x in layers:
        name = _HALF_NAME.sub("", str(x["layer"])).strip()
        if norm(name) and norm(name) not in seen:
            seen.add(norm(name))
            out.append(name)
    return out[:12]


# ---------- the answer, checked ----------
STEP_CHARS, STEP_WORDS, LINE_CHARS = 28, 4, 120          # guide172: a step's name ("Host weddings and events") and its line


def parts_of_answer(items, parts: list[str], dropped: list | None = None, why: dict | None = None) -> dict:
    """{norm name: {"part", "what", "steps"}} of the parts asked about (`parts`, by name) from the answer's "parts" list: each step whose
    name and line both pass (label, plain), the part's steps only when at least LIMITS["steps"][0] pass (else []). `why`, when given, is
    filled with {norm name: [why each step was left out]} for the parts left with no steps (ask_missing tells the AI)."""
    want = {norm(p): p for p in parts}
    out: dict = {}
    for p in items if isinstance(items, list) else []:
        if not isinstance(p, dict) or norm(p.get("part")) not in want:
            continue
        key = norm(p["part"])
        if key in out and out[key]["steps"]:
            continue              # the part named twice: the first with steps stands
        steps, lost = [], []
        for st in p.get("steps") or []:
            if isinstance(st, dict):
                d_: list = []
                t, x = label(st.get("step"), STEP_CHARS, STEP_WORDS, d_), plain(st.get("line"), LINE_CHARS, d_)
                if t and x and not any(t.lower() == y["title"].lower() for y in steps):
                    steps.append({"title": t, "text": x})
                else:
                    lost += [f"{d['why']}: {d['text'][:80]}" for d in d_] or ["a step with no name, no line or a repeated name"]
                if dropped is not None:
                    dropped += d_
        lo, hi = LIMITS["steps"]
        what = plain(p.get("what"), 130, dropped) or (out.get(key) or {}).get("what", "")
        steps = steps[:hi] if len(steps) >= lo else []
        if steps and generic_steps(steps):
            lost.append("steps that would fit any business: " + ", ".join(x["title"] for x in steps)[:120])
            steps = []
        out[key] = {"part": want[key], "what": what, "steps": steps}
        if why is not None and not steps:
            why[key] = lost[:6]
    # guide201: a part whose steps repeat another's (the same chain given to two parts) keeps none: each part earns in its own way
    seen: list = []
    for key, p in out.items():
        names = {x["title"].lower() for x in p["steps"]}
        if names and any(len(names & other) * 3 >= 2 * min(len(names), len(other)) for other in seen):
            lost_ = f"the same steps as another part: {', '.join(x['title'] for x in p['steps'])}"[:120]
            p["steps"] = []
            if why is not None:
                why.setdefault(key, []).append(lost_)
        elif names:
            seen.append(names)
    if why is not None:
        for key, p in out.items():
            if not p["steps"] and key not in why:
                why[key] = ["fewer than two steps passed the rules"]
    return out


def _step_key(t: str) -> str:
    return re.sub(r"[^a-z ]", "", str(t or "").lower()).strip()


def generic_steps(steps: list[dict]) -> bool:
    """guide201: whether a part's steps would fit any business: half of them or more are GENERIC_STEPS."""
    names = [_step_key(x.get("title")) for x in steps or []]
    return bool(names) and sum(1 for n in names if n in GENERIC_STEPS) * 2 >= len(names)


# ---------- guide201: the beginner's explainer (what it makes, how, its types, its costs, what moves it, its words, what to ask) ----------
def icon_key(x) -> str:
    """The icon key an item names (viz/icons.KEYS or an alias), as given: an unknown key is kept, drawn as a neutral dot and counted."""
    return re.sub(r"[^a-z -]", "", str(x or "").strip().lower())[:24]


EXPLAINER = {   # key: (name field, line field, name chars, name words, line chars)
    "makes": ("product", "line", 34, 5, 120),
    "buyers": ("who", "line", 30, 4, 110),
    "making": ("step", "line", 28, 4, 110),
    "types": ("name", "line", 34, 5, 130),
}


def explainer(raw: dict, figure_ids=(), dropped: list | None = None) -> dict:
    """The explainer's lists from an answer (or a kept primer): {"makes", "buyers", "making", "types"}: [{"title", "text", "icon"}], each
    item's name and line passing the primer's rules (label, plain); a list shorter than its least (LIMITS) is []; and "checks": the
    questions with what good looks like, [{"question", "good", "figure"}] ("figure" only an id StratLab stores)."""
    if not isinstance(raw, dict):
        return {}
    out: dict = {}
    for key, (nk, tk_, chars, words, limit) in EXPLAINER.items():
        got = []
        for x in raw.get(key) or [] if isinstance(raw.get(key), list) else []:
            if not isinstance(x, dict):
                continue
            t = label(x.get(nk) or x.get("title"), chars, words, dropped)
            line = plain(x.get(tk_) or x.get("text"), limit, dropped)
            if t and line and not any(t.lower() == y["title"].lower() for y in got):
                got.append({"title": t, "text": line, "icon": icon_key(x.get("icon"))})
        lo, hi = LIMITS[key]
        out[key] = got[:hi] if len(got) >= lo else []
    ids = set(figure_ids or ())
    checks = []
    for q in raw.get("checks") or raw.get("questions") or [] if isinstance(raw.get("checks") or raw.get("questions"), list) else []:
        if not isinstance(q, dict):
            continue
        qq = plain(q.get("question"), 150, dropped)
        good = plain(q.get("good"), 140, dropped)
        fig = str(q.get("figure") or "")
        if qq and qq.endswith("?") and good and not any(qq == c["question"] for c in checks):
            checks.append({"question": qq, "good": good, "figure": fig if fig and (not ids or fig in ids) else ""})
    out["checks"] = checks[:LIMITS["questions"][1]]
    return out


def glossary_of(items: list, dropped: list | None = None) -> list[dict]:
    """The glossary's words that pass: [{"term", "means", "icon"}], at most LIMITS["glossary"][1]."""
    out: list = []
    for g in items or []:
        if isinstance(g, dict):
            t, x = label(g.get("term"), 30, 4, dropped), plain(g.get("means"), 130, dropped)
            if t and x and not any(t.lower() == y["term"].lower() for y in out):
                out.append({"term": t, "means": x, "icon": icon_key(g.get("icon"))})
    return out[:LIMITS["glossary"][1]]


def missing_explainer(primer: dict | None) -> list[str]:
    """guide201: the explainer's lists a primer lacks (or holds too few of: the glossary under GLOSSARY_MIN words), asked about once more."""
    p = primer or {}
    miss = [k for k in ("makes", "buyers", "making", "types") if not p.get(k)]
    if len(p.get("glossary") or []) < GLOSSARY_MIN:
        miss.append("glossary")
    if len(p.get("checks") or []) < 3:
        miss.append("checks")
    return miss


def missing_parts(primer: dict | None, parts: list[str]) -> list[str]:
    """The parts asked about that a primer gives no steps for."""
    pp = (primer or {}).get("parts") or {}
    return [p for p in parts if not (pp.get(norm(p)) or {}).get("steps")]


# guide183 (the live Automotive guide, p16: "FAME scheme: Supports the purchase and making of electric vehicles", a scheme that ended in March
# 2024): a rule the answer says has ended, or whose own words say so, is left out (rule_ended)
_ENDED = re.compile(r"\b(?:has ended|had ended|ended in|ended on|expired|lapsed|discontinued|scrapped|withdrawn|wound up|phased out|was replaced|"
                    r"been replaced|replaced by|superseded|no longer in force|no longer applies|ceased|former scheme|earlier scheme)\b", re.I)
_UNTIL = re.compile(r"\b(?:until|till|up to|ran to|ran until|ran till|ending|ended|expired|valid to|valid till|through)\s+(?:[A-Z][a-z]+\s+)?((?:19|20)\d{2})\b")
_SPAN = re.compile(r"\b((?:19|20)\d{2})\s*[-–]\s*((?:19|20)?\d{2})\b")
IN_FORCE = ("", "yes", "in force", "current", "true")


def rule_ended(text: str, today=None) -> bool:
    """Whether a rule's words say it has ended: a word for its end ("expired", "was replaced"), or a year it ran to before this one
    ("until 2024", "FAME II (2019-2024)")."""
    import datetime as _dt
    t = str(text or "")
    if _ENDED.search(t):
        return True
    year = (today or _dt.date.today()).year
    ends = [int(m.group(1)) for m in _UNTIL.finditer(t)]
    for m in _SPAN.finditer(t):
        a, b = m.group(1), m.group(2)
        ends.append(int(b) if len(b) == 4 else int(a[:2] + b) if int(b) >= int(a[2:]) else int(a[:2]) * 100 + 100 + int(b))
    return any(e < year for e in ends)


def validate(raw: dict, parts: list[str], figure_ids=(), today=None) -> dict | None:
    """The AI's answer as the guide may use it, every field checked (see the module's docstring); None when nothing usable is left.
    {"money_flow": {"actors": [{"name", "role"}], "flows": [{"from": i, "to": j, "for"}]} | None, "parts": {norm name: {"part", "what",
    "steps": [{"title", "text"}]}}, "kpis": [{"name", "means", "how", "part", "figure"}], "costs": [{"title", "text"}], "drivers": [{"kind",
    "title", "text"}], "rules": [{"title", "text"}], "questions": [str], "glossary": [{"term", "means"}], "dropped": n}."""
    if not isinstance(raw, dict):
        return None
    dropped: list = []
    lists = lambda k: [x for x in raw.get(k) or [] if isinstance(x, (dict, str))] if isinstance(raw.get(k), list) else []      # noqa: E731
    out: dict = {"money_flow": None, "parts": {}, "kpis": [], "costs": [], "drivers": [], "rules": [], "questions": [], "glossary": []}

    # how the money flows: 4-7 actors, the first the industry's own companies; each flow one actor paying another for something
    mf = raw.get("money_flow") if isinstance(raw.get("money_flow"), dict) else {}
    actors, seen = [], {}
    for a in mf.get("actors") or []:
        if not isinstance(a, dict):
            continue
        name = label(a.get("name"), 26, 4, dropped)
        if name and name.lower() not in seen:
            seen[name.lower()] = len(actors)
            actors.append({"name": name, "role": plain(a.get("role"), 90, dropped)})
    flows, pairs = [], set()
    for f in mf.get("flows") or []:
        if not isinstance(f, dict):
            continue
        a, b = seen.get(str(f.get("from") or "").strip().lower()), seen.get(str(f.get("to") or "").strip().lower())
        what = label(f.get("for"), 34, 5, dropped)
        if a is None or b is None or a == b or not what or (a, b, what.lower()) in pairs:
            continue
        pairs.add((a, b, what.lower()))
        flows.append({"from": a, "to": b, "for": what})
    flows = flows[:LIMITS["flows"][1]]
    used = {i for f in flows for i in (f["from"], f["to"])}
    if actors and 0 in used:
        keep = [i for i in range(len(actors)) if i in used][:LIMITS["actors"][1]]
        at = {old: new for new, old in enumerate(keep)}
        actors = [actors[i] for i in keep]
        flows = [{**f, "from": at[f["from"]], "to": at[f["to"]]} for f in flows if f["from"] in at and f["to"] in at]
        if len(actors) >= LIMITS["actors"][0] and len(flows) >= LIMITS["flows"][0] and sum(1 for f in flows if 0 in (f["from"], f["to"])) >= 3:
            out["money_flow"] = {"actors": actors, "flows": flows}

    # how each part earns: the parts asked about, by name; each with the steps that pass (two or more), else none (asked again: ask_missing)
    out["parts"] = parts_of_answer(raw.get("parts"), parts, dropped)
    want = {norm(p): p for p in parts}

    # the industry's own measures: never a figure; "figure" only an id StratLab stores
    ids = set(figure_ids or ())
    for k in lists("kpis"):
        if not isinstance(k, dict):
            continue
        name, means = label(k.get("name"), 34, 5, dropped), plain(k.get("means"), 150, dropped)
        if not name or not means or any(name.lower() == x["name"].lower() for x in out["kpis"]):
            continue
        part = str(k.get("part") or "").strip()
        out["kpis"].append({"name": name, "means": means, "how": plain(k.get("worked_out"), 130, dropped),
                            "part": want.get(norm(part), ""), "figure": str(k.get("figure") or "") if str(k.get("figure") or "") in ids else ""})
    out["kpis"] = out["kpis"][:LIMITS["kpis"][1]]

    for key, name_key, text_key, chars in (("costs", "cost", "line", 110), ("rules", "name", "line", 140)):
        for c in lists(key):
            if isinstance(c, dict) and key == "rules" and (str(c.get("in_force", "")).strip().lower() not in IN_FORCE
                                                           or rule_ended(f"{c.get(name_key) or ''}. {c.get(text_key) or ''}", today)):
                dropped.append({"text": str(c.get(name_key) or "")[:200], "why": "a rule that has ended"})
                continue
            if isinstance(c, dict):
                t, x = label(c.get(name_key), 48 if key == "rules" else 30, 7 if key == "rules" else 5, dropped), plain(c.get(text_key), chars, dropped)
                if t and x and not any(t.lower() == y["title"].lower() for y in out[key]):
                    # guide201: a cost line's icon, and the id of the stored measure that is its share of revenue (if StratLab stores one)
                    extra = ({"icon": icon_key(c.get("icon")), **({"figure": str(c["figure"])} if str(c.get("figure") or "") in ids else {})}
                             if key == "costs" else {})
                    out[key].append({"title": t, "text": x, **extra})
        out[key] = out[key][:LIMITS[key][1]]
    for d in lists("drivers"):
        if isinstance(d, dict):
            kind = str(d.get("kind") or "").strip().lower()
            t, x = label(d.get("driver"), 30, 5, dropped), plain(d.get("line"), 110, dropped)
            if t and x and not any(t.lower() == y["title"].lower() for y in out["drivers"]):
                out["drivers"].append({"kind": kind if kind in DRIVER_KINDS else "", "title": t, "text": x, "icon": icon_key(d.get("icon"))})
    out["drivers"] = out["drivers"][:LIMITS["drivers"][1]]
    for q in lists("questions"):
        q = plain(q if isinstance(q, str) else q.get("question"), 150, dropped)
        if q and q.endswith("?") and q not in out["questions"]:
            out["questions"].append(q)
    out["questions"] = out["questions"][:LIMITS["questions"][1]]
    out["glossary"] = glossary_of(lists("glossary"), dropped)
    out.update(explainer(raw, ids, dropped))          # guide201: the beginner's explainer
    for key in ("costs", "drivers", "questions"):           # a list of one says too little for a page of its own
        if len(out[key]) < 2:
            out[key] = []
    out["dropped"] = len(dropped)
    out["as_of"] = (today or __import__("datetime").date.today()).isoformat()          # guide183: the day the rules were asked for
    usable = out["money_flow"] or any(p["steps"] for p in out["parts"].values()) or out["kpis"] or out.get("making") or out.get("makes")
    return out if usable else None


# ---------- asking ----------
def system_prompt(region: str | None, today=None) -> str:
    where = ("MARKET: India. Name Indian regulators, laws and rules (for example the RBI, SEBI, IRDAI, DGCA, AERA, CERC, TRAI, the Companies "
             "Act), and Indian business practice." if region != "US" else
             "MARKET: the United States. Name US regulators, laws and rules (for example the SEC, the FAA, the FDA, FERC, the FCC, the Federal "
             "Reserve), and US business practice.")
    import datetime as _dt
    day = (today or _dt.date.today()).strftime("%d %B %Y")
    return f"""You are an educator writing a plain-words primer on how one industry works, for a reader who knows nothing about it.
{where}
TODAY: {day}.
Return ONLY this JSON:
{{"money_flow": {{"actors": [{{"name": "1-3 words", "role": "one short sentence on what it does"}}],
                 "flows": [{{"from": "an actor's name (who pays)", "to": "an actor's name (who is paid)", "for": "what the money is for, 1-4 words"}}]}},
 "parts": [{{"part": "a PART's name exactly as given", "what": "one sentence, at most 18 words: what companies of this part do",
             "steps": [{{"step": "1-3 words", "line": "one sentence, at most 14 words"}}]}}],
 "kpis": [{{"name": "the measure's usual name", "means": "one sentence in plain words", "worked_out": "how it is worked out, in words",
            "part": "the PART's exact name it applies to, or empty for every part", "figure": "the id from FIGURES that is exactly this measure, or empty"}}],
 "makes": [{{"product": "1-4 words: a main product or service", "icon": "an ICON key", "line": "one sentence: what it is and what it is used for"}}],
 "buyers": [{{"who": "1-3 words: who buys it", "icon": "an ICON key", "line": "one sentence: what they buy it for"}}],
 "making": [{{"step": "1-3 words", "icon": "an ICON key", "line": "one sentence, at most 14 words: what happens at this step"}}],
 "types": [{{"name": "a product type's usual name", "icon": "an ICON key", "line": "one sentence: what sets this type apart"}}],
 "costs": [{{"cost": "1-4 words", "icon": "an ICON key", "line": "one sentence", "figure": "the id from FIGURES that is exactly this cost as a share of revenue, or empty"}}],
 "drivers": [{{"kind": "one of {', '.join(DRIVER_KINDS)}", "driver": "1-4 words", "icon": "an ICON key", "line": "one sentence on how it moves the industry"}}],
 "rules": [{{"name": "the regulator, law or rule", "line": "one sentence on what it governs for this industry",
             "in_force": "yes if it is in force on TODAY, else ended"}}],
 "questions": [{{"question": "a question", "good": "one sentence: what a sound answer looks like, in words", "figure": "the id from FIGURES the answer is read from, or empty"}}],
 "glossary": [{{"term": "an industry word", "icon": "an ICON key, or empty", "means": "one sentence"}}]}}
Sizes: money_flow 4-7 actors, the first one the industry's own companies (the centre), and 4-9 flows, most of them to or from the centre;
parts: one entry for every PART given, 3-4 steps each, specific to how that part earns (never generic steps that would fit any business);
kpis 4-8 measures specific to this industry (such as load factor, yield, occupancy, average room rate, take rate, gross NPA), never generic
ratios like EBITDA margin, ROCE or P/E; costs 3-6 main cost lines of a typical company, the largest first; drivers 4-8 (what moves the
industry: demand, prices, input costs, regulation, the cycle, seasonality); rules 3-6, only regulators, laws, rules and schemes in force on
TODAY (a scheme that has ended, lapsed or been replaced is never named; name what replaced it, if anything did); questions 5-6 a reader can ask to understand a company
of this industry, each with what a sound answer looks like (a fact about the business, never a judgement of its shares); glossary 10-15 of
the industry's own words.
The reader knows nothing about the industry: makes 2-6 of its main products or services; buyers 2-5 (such as households, builders,
government, other industries); making 4-7 steps from raw material to the buyer, in order, specific to this industry (for a service, how it
is set up and delivered); types 3-6 of the real product types and what sets each apart; drivers with the three to five that matter most
first, each a reason the industry behaves as it does (a heavy product sold near its plants, a season, new capacity, input prices).
ICON keys (pick the closest for each item; never a brand): {', '.join(_icon_keys())}.
Rules: general knowledge only. No figures at all: no numbers, percentages, amounts, counts, growth rates, shares, sizes, rankings by size or
years of targets (a law's or rule's own name or number, such as "Section 234C", may stay). No company names. Never advice, a recommendation,
an opinion on any company or share, or a forecast: never words like buy, sell, hold, target, recommend, undervalued, overvalued, cheap,
expensive, attractive, best, outperform, forecast, expect, likely, should, must or invest. No causes stated as fact: never "because",
"driven by", "due to", "thanks to", "led by", "on the back of" or "reflects". The questions help a reader understand a company, never judge
whether to own its shares. Plain words, short sentences."""


def _icon_keys() -> tuple:
    from ..theme_engine.viz.icons import KEYS          # int199: this module moved to app/deckkit (rm199)
    return KEYS


def ask_text(region: str | None, sector: str, m: dict, figures: dict) -> str:
    names = part_names(m)
    by = {}
    for x in m.get("value_chain") or []:
        if isinstance(x, dict) and x.get("layer"):
            got = by.setdefault(norm(x["layer"]), {"desc": "", "cos": []})
            got["desc"] = got["desc"] or str(x.get("description") or "")[:300]
            got["cos"] += [str(c.get("name") or c.get("ticker") or "") for c in x.get("companies") or [] if isinstance(c, dict)][:4]
    lines = [f"INDUSTRY: {sector}", f"MARKET: {'United States' if region == 'US' else 'India'}",
             f"OVERVIEW: {str(m.get('summary') or '')[:600]}", "PARTS:"]
    for p in names:
        g = by.get(norm(p)) or {}
        lines.append(f"- {p}: {g.get('desc') or ''} (for example {', '.join(g.get('cos', [])[:4])})".rstrip())
    lines.append("FIGURES: " + "; ".join(f"{k}: {v}" for k, v in figures.items()))
    return "\n".join(lines)


def figure_ids(region: str | None) -> dict:
    """{id: label} of the industry measures StratLab can store for companies (metric_registry): the sector operating measures and the
    lenders' and insurers' figures; a measure of the primer names one of these when it is exactly that measure."""
    from ..intel.metric_registry import METRICS
    return {x.id: x.label for x in METRICS if x.group and x.group not in ("us", "orders") and (not getattr(x, "regions", None) or (region or "IN") in x.regions)}


def primer_key(region: str | None, theme: str, m: dict) -> list:
    return ["primer", region, str(theme or "").lower(), int(float(m.get("generated_at") or 0)), PRIMER_VERSION]


def stored(region: str | None, theme: str, m: dict) -> dict | None:
    """The primer kept for this map: the checked primer, {} when the answer gave nothing usable lately (the guide is made without one),
    None when none is kept (the route asks for it)."""
    from .. import computed
    got = computed.get(KIND, primer_key(region, theme, m))
    val = (got or {}).get("value")
    if not isinstance(val, dict):
        return None
    if val.get("primer"):
        return val["primer"]
    return {} if time.time() - float(val.get("at") or 0) < RETRY_AFTER else None


def write(region: str | None, theme: str, m: dict, ask) -> dict:
    """Ask the AI for the primer once (`ask`: theme_routes._ask, the theme AI parts' JSON answer), check it and keep it; an answer with
    nothing usable is kept as such (asked again after RETRY_AFTER) and raises, so the job says it failed. guide172: when the answer is usable
    but gave no usable steps for some parts, those parts alone are asked about once more (ask_missing): at most two AI calls a map, kept."""
    from .. import computed
    sector = str(m.get("sector") or theme)
    figs = figure_ids(region)
    names = part_names(m)
    raw = ask(system_prompt(region), ask_text(region, sector, m, figs))
    got = validate(raw, names, figs, today=__import__("datetime").date.today())
    # guide201: the parts with no usable steps and the explainer's lists it lacks are asked about together, once (still two calls at most)
    miss = missing_parts(got, names) if got else []
    if got and (miss or missing_explainer(got)):
        got = ask_missing(region, sector, m, got, miss, ask, raw, keys=missing_explainer(got))
    computed.put(KIND, primer_key(region, theme, m), {"primer": got, "at": time.time()}, label=f"{sector} (industry primer)", region=region or "")
    if not got:
        raise ValueError("the industry primer's answer had nothing usable")
    return got


EXPLAINER_ASK = {      # guide201: what the second call asks for, a key the first answer lacked: (its JSON, its size)
    "makes": ('"makes": [{"product": "1-4 words", "icon": "an ICON key", "line": "one sentence: what it is and what it is used for"}]',
              "makes 2-6 of the industry's main products or services"),
    "buyers": ('"buyers": [{"who": "1-3 words", "icon": "an ICON key", "line": "one sentence: what they buy it for"}]',
               "buyers 2-5 (such as households, builders, government, other industries)"),
    "making": ('"making": [{"step": "1-3 words", "icon": "an ICON key", "line": "one sentence, at most 14 words"}]',
               "making 4-7 steps from raw material to the buyer, in order, specific to this industry"),
    "types": ('"types": [{"name": "a product type\'s usual name", "icon": "an ICON key", "line": "one sentence: what sets it apart"}]',
              "types 3-6 of the real product types and what sets each apart"),
    "glossary": ('"glossary": [{"term": "an industry word", "icon": "an ICON key, or empty", "means": "one sentence"}]',
                 "glossary 10-15 of the industry's own words"),
    "checks": ('"questions": [{"question": "a question", "good": "one sentence: what a sound answer looks like, in words", "figure": "an id '
               'from FIGURES, or empty"}]', "questions 5-6 a reader can ask, each with what a sound answer looks like"),
}


def parts_prompt(region: str | None, keys=()) -> str:
    """guide172: the system prompt for the parts the first answer gave no usable steps for: the same rules, the parts' list alone.
    guide201: and the explainer's lists it lacked (`keys`, EXPLAINER_ASK), in the same call."""
    base = system_prompt(region)
    rules = base[base.index("Rules: "):]
    keys = [k for k in keys if k in EXPLAINER_ASK]
    more = "".join(", " + EXPLAINER_ASK[k][0] for k in keys)
    sizes = ("Also: " + "; ".join(EXPLAINER_ASK[k][1] for k in keys) + ". Each item specific to this industry, never words that would fit any "
             f"industry. ICON keys: {', '.join(_icon_keys())}.\n") if keys else ""
    return (base[:base.index("Return ONLY")] +
            "Return ONLY this JSON:\n"
            '{"parts": [{"part": "a PART\'s name exactly as given", "what": "one sentence, at most 18 words: what companies of this part do", '
            '"steps": [{"step": "1-3 words", "line": "one sentence, at most 14 words"}]}]' + more + '}\n'
            "One entry for every PART given, 3-4 steps each, specific to how that part earns (never generic steps that would fit any business). "
            "Each step's line is checked word by word: a line with any word or figure the rules forbid is left out, so keep each line plain.\n"
            + sizes + rules)


def ask_missing(region: str | None, sector: str, m: dict, got: dict, miss: list[str], ask, raw=None, keys=()) -> dict:
    """guide172: the parts `miss` asked about once more, alone, with why the first answer's steps were left out; the steps that pass join
    the primer (got), the first answer's "what" kept where the second gives none. The primer as it was when the call fails.
    guide201: the explainer's lists the first answer lacked (`keys`) are asked for in the same call; a list that passes takes the place of
    the first answer's (a glossary: the longer of the two)."""
    why: dict = {}
    parts_of_answer((raw or {}).get("parts") if isinstance(raw, dict) else None, miss, None, why)
    by = {}
    for x in m.get("value_chain") or []:
        if isinstance(x, dict) and x.get("layer"):
            g = by.setdefault(norm(x["layer"]), {"desc": "", "cos": []})
            g["desc"] = g["desc"] or str(x.get("description") or "")[:300]
            g["cos"] += [str(c.get("name") or c.get("ticker") or "") for c in x.get("companies") or [] if isinstance(c, dict)][:4]
    lines = [f"INDUSTRY: {sector}", f"MARKET: {'United States' if region == 'US' else 'India'}", "PARTS:" if miss else "PARTS: none"]
    for p in miss:
        g = by.get(norm(p)) or {}
        lines.append(f"- {p}: {g.get('desc') or ''} (for example {', '.join(g.get('cos', [])[:4])})".rstrip())
        if why.get(norm(p)):
            lines.append("  Left out of the last answer: " + "; ".join(why[norm(p)]))
    try:
        if keys:
            lines.append("FIGURES: " + "; ".join(f"{k}: {v}" for k, v in figure_ids(region).items()))
        again = ask(parts_prompt(region, keys), "\n".join(lines))
    except Exception as e:                      # the primer stands as it was; the guide's own fallback covers the part
        print("industry primer: parts not asked again:", sector, type(e).__name__, str(e)[:120])
        return got
    more = parts_of_answer((again or {}).get("parts") if isinstance(again, dict) else None, miss, [])
    out = {**got, "parts": dict(got.get("parts") or {})}
    for key, p in more.items():
        had = out["parts"].get(key) or {}
        if p["steps"] or not had:
            out["parts"][key] = {**p, "what": had.get("what") or p["what"]}
    if keys and isinstance(again, dict):
        ex = explainer(again, figure_ids(region), [])
        for k in keys:
            if k == "glossary":
                g2 = glossary_of(again.get("glossary") if isinstance(again.get("glossary"), list) else [], [])
                if len(g2) > len(out.get("glossary") or []):
                    out["glossary"] = g2
            elif ex.get(k) and len(ex[k]) > len(out.get(k) or []):
                out[k] = ex[k]
    out["asked_again"] = list(miss) + [k for k in keys if k not in miss]
    left = missing_parts(out, miss)
    if left:
        print("industry primer: still no steps for:", sector, "; ".join(left)[:200])
    return out


def digest(primer: dict | None) -> str:
    """A short name for a primer, for the guide file's key: a guide made without one is made again once it is in."""
    if not primer:
        return "none"
    return hashlib.sha1(json.dumps(primer, sort_keys=True, default=str).encode(), usedforsecurity=False).hexdigest()[:12]
