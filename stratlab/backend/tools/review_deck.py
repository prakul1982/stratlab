"""r1c (theme engine rebuild, release 1, builder C): the deck reviewer (engine plan section 5, "Reviewer").

    python -m tools.review_deck DECK.pdf [GUIDE.pdf] [--truth tests/golden/<slug>/truth.yaml] [--json] [--llm]

Two passes:
- deterministic (always): the text of every page (pypdf) and, when pypdfium2 is installed, a low-resolution image of it for how full it is;
  then the checks below re-run on the actual file, each finding coded by the invariant it breaks (plan section 5: M membership, F figures,
  C consistency, N narrative, L layout, P parity) with its severity, file and page. Cross-document checks compare a deck with its guide.
  With a truth file (tests/golden/<slug>/truth.yaml) each adjudicated company's layer on the layer pages is checked too (M11).
- LLM vision (--llm, off by default): each page image sent with a rubric built from the 14 root causes of the v1 review; costs model calls,
  so it runs once per engine release on the golden set, never in CI (no key there: it says so and stops).

Grade (plan section 5): score = 100 - 3 x P1 - P2; A >= 95, B >= 85, C >= 70, else D; any P0 is an F."""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import statistics
import sys
from dataclasses import asdict, dataclass, field

DASH = "–"
MONTHS = "Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec"
Q_END = {"Mar", "Jun", "Sep", "Dec"}
MONTH_NO = {m: i for i, m in enumerate(MONTHS.split("|"), 1)}
SUPERSEDED = {r"\bFAME\b(?! (?:II )?ended)": "the FAME scheme (ended March 2024, replaced by PM E-DRIVE)"}
SOURCE_DENY = re.compile(r"linkedin|facebook\.com|instagram|twitter\.com|x\.com/|reddit|quora", re.I)
GENERIC = {"and", "the", "of", "a", "an", "in", "for", "other", "companies", "company", "makers", "maker", "services", "service", "india",
           "indian", "large", "larger", "small", "smaller", "mid", "sized", "mid-sized", "regional", "players", "producers", "manufacturers",
           "manufacturing", "manufacture", "their", "own", "products", "with", "to", "by", "on", "&", "adjacent", "layer", "bank", "banks",
           "lenders", "insurers", "insurance", "national", "smallest", "largest", "medium", "top", "tier", "mid-tier"}


@dataclass
class Finding:
    code: str            # the invariant (plan section 5) and a short name, e.g. "L3 wrapped-number"
    severity: str        # P0 | P1 | P2
    file: str
    page: int            # 0: the whole document
    message: str


@dataclass
class Page:
    no: int
    text: str
    lines: list[str]
    gap: float | None = None          # the largest blank band below the title, share of the page's height
    collide: list = field(default_factory=list)     # pairs of labels drawn over each other

    @property
    def title(self) -> str:
        return self.lines[0] if self.lines else ""


@dataclass
class Doc:
    path: pathlib.Path
    kind: str            # deck | guide
    pages: list[Page] = field(default_factory=list)

    @property
    def name(self) -> str:
        return self.path.stem


# ---------- extraction ----------

def _gaps(path: pathlib.Path) -> list[float] | None:
    """Each page's largest blank band below its title, as a share of the page's height (pypdfium2 renders it; None without it)."""
    try:
        import pypdfium2 as pdfium
    except ImportError:
        return None
    out = []
    doc = pdfium.PdfDocument(str(path))
    for i in range(len(doc)):
        img = doc[i].render(scale=24 / 72).to_pil().convert("L")
        w, h = img.size
        band = img.crop((0, int(h * 0.18), w, int(h * 0.95)))
        rows = [band.crop((0, y, w, y + 1)).getextrema()[0] < 200 for y in range(band.size[1])]
        best = cur = 0
        for r in rows:
            cur = 0 if r else cur + 1
            best = max(best, cur)
        out.append(round(best / h, 3))
    return out


def page_text(page) -> str:
    """A page's text with each separately placed piece (a table's cell, a label) on a line of its own, as pypdf wrote it before 7: from 7 it joins
    what stands on one line of the page into one line, and the checks below read a figure's cell by itself."""
    out: list[str] = []

    def visit(text, cm, tm, fd, fs):
        if not text:
            return
        if text.startswith(" ") and out and not out[-1].endswith("\n"):       # the space 7 puts between two pieces of one line
            out.append("\n")
            text = text[1:]
        out.append(text)
    page.extract_text(visitor_text=visit)
    return "".join(out)


def _runs(page) -> list[tuple[str, float, float, float]]:
    """(text, x, y, size) of each text run on a page (pypdf's visitor; the run's matrix times the page's)."""
    out = []

    def visit(text, cm, tm, fd, fs):
        t = text.strip()
        if not t or not tm:
            return
        cm = cm or [1, 0, 0, 1, 0, 0]
        size = abs(fs * (tm[3] or 1) * (cm[3] or 1))
        out.append((t, cm[0] * tm[4] + cm[2] * tm[5] + cm[4], cm[1] * tm[4] + cm[3] * tm[5] + cm[5], size))
    try:
        page.extract_text(visitor_text=visit)
    except Exception:
        return []
    return out


def collisions(runs) -> list[tuple[str, str]]:
    """L5: two short labels (a figure among them) drawn over each other: their boxes (width ~ half the size a character) overlap on one line."""
    hits = []
    short = [r for r in runs if len(r[0]) <= 12]
    for i, (a, xa, ya, sa) in enumerate(short):
        for b, xb, yb, sb in short[i + 1:]:
            if a == b or not any(ch.isdigit() for ch in a + b):
                continue
            if xa < xb + len(b) * sb * 0.5 and xb < xa + len(a) * sa * 0.5 and abs(ya - yb) < 0.6 * min(sa, sb) and (xa, ya) != (xb, yb):
                hits.append((a, b))
    return hits


def extract(path, kind: str | None = None) -> Doc:
    from pypdf import PdfReader
    path = pathlib.Path(path)
    r = PdfReader(str(path))
    pages = []
    for i, p in enumerate(r.pages, 1):
        t = page_text(p) or ""
        pages.append(Page(i, t, [x.strip() for x in t.split("\n") if x.strip()], collide=collisions(_runs(p))))
    for p, k in zip(pages, _gaps(path) or []):
        p.gap = k
    if kind is None:
        first = pages[0].text if pages else ""
        kind = "guide" if ("INDUSTRY GUIDE" in first or "how the industry works" in first or "guide" in path.stem.lower()) else "deck"
    return Doc(path, kind, pages)


# ---------- helpers ----------

def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


def stems(name: str) -> set[str]:
    return {w[:6] for w in re.findall(r"[a-z][a-z-]+", name.lower()) if w not in GENERIC and len(w) > 2}


def num(s: str) -> float | None:
    s = s.replace("−", "-").replace(",", "").replace("+", "")
    m = re.match(r"^-?\d+(?:\.\d+)?", s)
    return float(m.group(0)) if m else None


def body(p: Page) -> list[str]:
    """The page's lines below its running header and footer."""
    out, past = [], False
    for x in p.lines:
        if past:
            out.append(x)
        elif x.startswith("Not investment advice ·"):
            past = True
    return out if past else p.lines[1:]


def layer_title(p: Page) -> str | None:
    m = re.match(r"^Layer \d+ · (.+?)(?: \(\d+ of \d+\))?$", p.title)
    return m.group(1).strip() if m else None


VAL = re.compile(r"^[−+-]?[₹$]?[\d,]+(?:\.\d+)?(?: lakh)? ?(?:cr|%|x|bn|m|mn)?[*‡†]*$")


def is_value(x: str) -> bool:
    return x == DASH or bool(VAL.match(x)) or x.startswith("₹") and bool(re.search(r"\d", x))


# ---------- per-page checks ----------

def page_checks(doc: Doc) -> list[Finding]:
    out: list[Finding] = []
    f = doc.name

    def add(code, sev, page, msg):
        out.append(Finding(code, sev, f, page, msg))

    texts = [len(" ".join(body(p))) for p in doc.pages]
    med_text = statistics.median(texts) if texts else 0
    for p in doc.pages:
        t, L, B = p.text, p.lines, body(p)
        flat = re.sub(r"\s+", " ", t)
        # N3: placeholders and truncated text
        for pat, what in ((r"Description read; no sentence", "a placeholder printed instead of a description"),
                          (r"is an India-based company", "a boilerplate first sentence as the description"),
                          (r"Incorporated in (?:the year )?(?:\w+ )?\d{4}", "a description that starts with the incorporation date"),
                          (r"(?:^|[.;] )In (?:" + MONTHS + r")\w* \d{4}, [A-Z][\w&.]* acquired", "a description that is a dated history line"),
                          (r"; among its work: \w+(?:\s|$)(?![a-z])", "a description cut to one word after 'among its work'"),
                          (r"business of [A-Z][a-z]+;", "a description truncated mid-phrase"),
                          (r"\w…|\.\.\.(?!\))", "an ellipsis: text cut off")):
            for m in re.finditer(pat, flat):
                add("N3 placeholder-or-truncated", "P0", p.no, f"{what}: “{flat[max(0, m.start() - 30):m.end() + 20].strip()}”")
                break
        # N2: a description naming another (former) company as its subject
        names = {norm(x)[:8] for x in L if re.search(r"\b(?:Ltd|Limited|Inc|Corp)\b", x)}
        for m in re.finditer(r"(?:^|\n)([A-Z][A-Za-z&.]+(?: [A-Z][A-Za-z&.]+){0,3}) (?:Ltd|Limited)\s?(?:\([A-Z]+\) )?(is (?:in|engaged)|provides|is a)\b", t):
            subj = m.group(1)
            if norm(t).count(norm(subj)[:10]) >= 2:          # the row's own name, printed beside its description
                continue
            if norm(subj)[:8] and not any(n.startswith(norm(subj)[:8]) for n in names - {norm(m.group(0))[:8]}):
                if not any(norm(x).startswith(norm(subj)[:6]) for x in L if x is not None and not x.startswith(subj)):
                    add("N2 stale-or-other-name", "P0", p.no, f"the description's subject “{subj}” is not the company on its row")
        for m in re.finditer(r"\b([A-Z]{3,6}) is engaged", flat):
            if not any(m.group(1).lower() in norm(x) for x in L if "is engaged" not in x):
                add("N2 stale-or-other-name", "P0", p.no, f"the description's subject “{m.group(1)}” is not the company on its row")
        # N4: grammar
        for m in re.finditer(r"\b([A-Z][\w()]*(?: [\w()]+)*s) has (\d+) listed", flat):
            add("N4 grammar", "P1", p.no, f"“{m.group(0)}”: a plural name with 'has'")
        if re.search(r"\d+ layers: its median", flat):
            add("N4 grammar", "P1", p.no, "“N layers: its median …”")
        # N5 / N6: sources and superseded schemes
        if SOURCE_DENY.search(flat):
            add("N5 source-not-allowed", "P1", p.no, "a source outside the allowlist: “" + SOURCE_DENY.search(flat).group(0) + "”")
        for pat, what in SUPERSEDED.items():
            if re.search(pat, flat):
                add("N6 superseded-scheme", "P1", p.no, f"names {what}")
        # F8: quarter labels from the period end
        for m in re.finditer(r"quarter to (" + MONTHS + r") (\d{4})", flat):
            mon, yr = m.group(1), int(m.group(2))
            if mon not in Q_END:
                add("F8 quarter-label", "P0", p.no, f"“{m.group(0)}”: not a quarter end (the filing month)")
                continue
            d = re.search(r"(\d{2}) (" + MONTHS + r") (\d{4})", flat[m.end():m.end() + 40])
            if d and (int(d.group(3)), MONTH_NO[d.group(2)]) < (yr, MONTH_NO[mon]) or d and (int(d.group(3)), MONTH_NO[d.group(2)]) == (yr, MONTH_NO[mon]) and int(d.group(1)) < 28:
                add("F8 quarter-label", "P0", p.no, f"“{m.group(0)}” dated {d.group(0)}, before that quarter ended")
        # L7: number formats
        if re.search(r"₹\d{1,2}(?:,\d{2})+,\d{3}(?!\d)|(?<![\d,])\d{1,2}(?:,\d{2})+,\d{3} crore", flat):
            add("L7 number-format", "P1", p.no, "Indian digit grouping and 'crore' where the deck uses ₹ lakh cr")
        iso = re.search(r"\b20\d\d-\d\d-\d\d\b", flat)
        if iso:
            add("L7 iso-date", "P1", p.no, f"an ISO date in prose: {iso.group(0)}")
        one = re.findall(r"(?<![\d.,])[−+-]?\d{1,3}\.\d[%x]", flat)
        INT = r"[−+-]?[1-9]\d?[%x][*‡†]?"
        ints = [x for i, x in enumerate(L) if re.fullmatch(INT, x)
                and not any(0 <= j < len(L) and re.fullmatch(INT, L[j]) for j in (i - 1, i + 1))]
        if len(one) >= 3 and ints:
            add("L7 precision", "P1", p.no, f"{len(ints)} value(s) without the decimal beside {len(one)} with one: {', '.join(ints[:4])}")
        rv = p.text.split("Revenue by layer", 1)
        if len(rv) == 2:
            first = re.search(r"(\d+(?:\.\d)?)%", rv[1])
            if first and float(first.group(1)) > 50:
                add("M6 dominant-layer", "P1", p.no, f"one layer holds {first.group(0)} of the theme's revenue")
        # L3: wrapped numbers and names
        for a, b in zip(L, L[1:]):
            if re.search(r"\d[%x] to$", a) and re.match(r"^[−-]?[\d.,]+[%x]", b):
                add("L3 wrapped-number", "P0", p.no, f"a range cell wraps: “{a} / {b}”")
                break
        for a, b in zip(L, L[1:]):
            if a.count("(") > a.count(")") and re.match(r"^[\w ']{1,14}\)$", b) and re.search(r"\b(?:Ltd|Limited|Inc|Corp\w*)\b[^(]*\(", a):
                add("L3 wrapped-name", "P1", p.no, f"a name's tag wraps to a second line: “{a} / {b}”")
                break
        # M5 / RC8: rows of dashes (a layer or group with no figures)
        run, label = 0, ""
        for i, x in enumerate(L):
            if x == DASH:
                run += 1
                if run == 3:
                    j = i - 3
                    while j >= 0 and (is_value(L[j]) or re.match(r"^\d+( of \d+)?$", L[j])):
                        j -= 1
                    label = L[j] if j >= 0 else "?"
                    if not label.startswith(("Company", "Layer", "Measure")) and not re.fullmatch(r"Q\d FY\d\d|\d\d \w{3} \d{4}", label):
                        add("M5 dash-row", "P1", p.no, f"“{label}”: every figure is a dash")
            else:
                run = 0
        # F3 / F4: values beyond the n.m. rule, ratios above 100%, year-on-year jumps
        if not p.title.startswith("Every company's figures"):
            for m in re.finditer(r"(?<![\d.,])[−-]?(\d{3,4}\.\d)%[‡*†]?", flat):
                ctx = flat[max(0, m.start() - 60):m.start()].lower()
                if "share" in ctx or "of the" in ctx[-12:] or m.group(1) == "100.0" or flat[max(0, m.start() - 1):m.start()] == "+":
                    continue
                add("F3 beyond-nm-rule", "P0", p.no, f"{m.group(0)} shown where the deck's own rule says n.m. beyond ±100%")
                break
        for m in re.finditer(r"([\d.]+)% → ([\d.]+)%", flat):
            if abs(float(m.group(1)) - float(m.group(2))) > 15:
                add("F4 jump", "P1", p.no, f"a margin moves {m.group(0)} in a year with no flag")
        out.extend(_row_checks(f, p))
        # M1: low-confidence members counted
        if layer_title(p) and "(read at low confidence)" in flat:
            add("M1 low-confidence-counted", "P0", p.no, "members read at low confidence sit in the layer's table and totals")
        # F5: whole-company figures in a layer's or the theme's totals
        if re.search(r"\(whole company\)|(?:is|are) the whole company's", flat) and (layer_title(p) or p.title.startswith(("The industry at a glance", "The value chain", "The parts"))):
            add("F5 whole-company-in-total", "P0", p.no, "a whole-company (conglomerate) row inside a layer's revenue")
        if re.search(r"with the whole-company figures of \d+", flat):
            add("F5 whole-company-in-total", "P0", p.no, "a total stated 'with the whole-company figures' of a company")
        if re.search(r"Not in the total or shares", flat):
            add("F2 scoped-total", "P1", p.no, "large companies left out of the total, said only in small print")
        # C4: counts on one layer page that disagree
        m1 = re.search(r"(\d+) companies \((\d+) in the layer's calculations\)", flat)
        m2 = re.search(r"(\d+) of (\d+) (?:is|are) listed but left out", flat)
        if m1 and m2 and (int(m2.group(2)) != int(m1.group(1)) or int(m1.group(1)) - int(m2.group(1)) != int(m1.group(2))):
            add("C4 count-mismatch", "P0", p.no, f"“{m1.group(0)}” but “{m2.group(0)}”")
        # In common: a goods line on a services layer
        lt = layer_title(p) or ""
        if re.search(r"In common: they earn mainly from the margin on goods", flat) and re.search(r"servic|process|outsourc|consult", lt, re.I):
            add("N-in-common-mismatch", "P1", p.no, f"“In common: … margin on goods” on a services layer ({lt})")
        # C5: a 'by company' chart drawing fewer companies than the table minus the declared exclusions
        if lt or p.title.startswith("Layers of two"):
            out.extend(_chart_rows(f, p))
        # L6: a page with no headline line
        if doc.kind == "deck" and p.no > 1 and len(L) > 2 and re.match(r"^[A-Z0-9 ()&,.'-]+ · [A-Z ]+$", L[1]):
            add("L6 no-headline", "P1", p.no, f"“{p.title}” has no headline line under its title")
        if p.collide:
            add("L5 label-collision", "P0", p.no, "labels drawn over each other: " + "; ".join(f"“{a}” and “{b}”" for a, b in p.collide[:3]))
        # L4: pages mostly empty
        last = p.no == len(doc.pages)
        if p.no > 1 and not last and not p.title.startswith("Contents") and (
                (p.gap is not None and p.gap >= 0.27) or (p.gap is None and med_text and texts[p.no - 1] < 0.35 * med_text)):
            add("L4 mostly-empty", "P1", p.no, f"a blank band of {p.gap:.0%} of the page" if p.gap is not None
                else f"the page holds {texts[p.no - 1]} characters against a median of {int(med_text)}")
        # RC11: a 'revenue … every year' chart with two years
        bflat = " ".join(B)
        if doc.kind == "guide" and re.search(r"every year", bflat) and len(set(re.findall(r"(?<!\d\d )\b(?:Mar|Dec|Jun|Sep) 20\d\d\b", bflat))) <= 2:
            add("L8 chart-two-years", "P1", p.no, "a chart said to show every year draws two")
        # money-flow: flows between outside actors pushed into a footnote
        if doc.kind == "guide" and re.search(r"\bAlso, from \w+", flat):
            add("L8 money-flow-orphan", "P1", p.no, "a money flow only in a footnote: “" + re.search(r"Also, from [^.]{0,60}", flat).group(0) + "”")
        # cover: revenue-weighted headline margin
        if p.no == 1 and doc.kind == "deck" and re.search(r"revenue-weighted|margin together", flat, re.I):
            add("C2 cover-weighted-margin", "P1", p.no, "the cover's margin is the revenue-weighted one where the set uses the median")
    return out


def table_rows(p: Page) -> tuple[list[str], list[tuple[str, list[str]]]]:
    """(the header's columns, [(row label, its cells)]) of a company table: a layer page's or the appendix's."""
    L = p.lines
    try:
        start = next(i for i, x in enumerate(L) if x == "Company")
    except StopIteration:
        return [], []
    end = next((i for i in range(start, min(len(L), start + 16)) if L[i] in ("Year", "P/B")), None)
    if end is None:
        return [], []
    head = L[start:end + 1]
    rows, label, cells = [], [], []
    for x in L[end + 1:]:
        if x.startswith(("Median", "Range", "Together", "Market value by company", "What the marks", "Each ", "Rows in")):
            break
        if is_value(x) or re.fullmatch(r"(?:" + MONTHS + r") \d{4}", x) or x in ("n.m.", "n.m.*", "n.c."):
            cells.append(x)
        else:
            if cells:
                rows.append((" ".join(label), cells))
                label, cells = [], []
            label.append(x)
    if cells:
        rows.append((" ".join(label), cells))
    return head, rows


def _row_checks(f: str, p: Page) -> list[Finding]:
    """F2: a member's market value missing (the appendix); F4: net margin above EBITDA margin, ROCE or ROE above 100%."""
    head, rows = table_rows(p)
    if not rows:
        return []
    out = []
    appendix = p.title.startswith("Every company's figures")
    vcols = [h for h in head[1:] if h not in ("Layer", "margin")]          # the value columns, in order
    vcols = ["EBITDA" if h.startswith("EBITDA") else "Net" if h.startswith("Net") else h for h in vcols]
    first_page = appendix and not re.search(r"\((?:[2-9]|\d\d) of \d+\)", p.title)
    for i, (label, cells) in enumerate(rows):
        if len(cells) != len(vcols):         # a row read short or long: its cells can't be told apart
            continue
        v = dict(zip(vcols, cells))
        mv, rev = v.get("Market value"), v.get("Revenue")
        if appendix and mv == DASH and rev not in (None, DASH):
            out.append(Finding("F2 market-value-missing", "P0", f, p.no, f"{label}: market value '–' (revenue {rev}), so totals and shares leave it out"))
        if first_page and i == 0 and DASH in (v.get("Growth"), v.get("P/E")):
            out.append(Finding("F2 key-figure-missing", "P1", f, p.no, f"{label}, the largest member, shows growth {v.get('Growth')} and P/E {v.get('P/E')}"))
        ebitda, net, roce = v.get("EBITDA") or "", v.get("Net") or "", v.get("ROCE") or ""
        e, n, r = num(ebitda), num(net), num(roce)
        marked = any(c.endswith(("‡", "*", "†")) for c in (ebitda, net))
        if e is not None and n is not None and n > e + 5 and n > 0 and not marked:
            out.append(Finding("F4 implausible", "P1", f, p.no, f"{label}: net margin {net} above EBITDA margin {ebitda}, unflagged"))
        if r is not None and r > 100 and not roce.endswith(("‡", "*", "†")):
            out.append(Finding("F4 implausible", "P1", f, p.no, f"{label}: ROCE {roce}, unflagged"))
    return out


def _chart_rows(f: str, p: Page) -> list[Finding]:
    L = p.lines
    try:
        start = next(i for i, x in enumerate(L) if re.match(r"^Company$|^Layer$", x))
    except StopIteration:
        return []
    chart = next((i for i, x in enumerate(L) if re.search(r"by company$", x)), None)
    if chart is None:
        return []
    stop = next((i for i in range(start, chart) if L[i].startswith(("Median", "Range", "Each of these"))), chart)
    rows = sum(1 for i in range(start + 1, stop) if re.match(r"^(?:Mar|Dec|Jun|Sep) \d{4}$", L[i]))
    vals, i = 0, chart + 1
    while i < len(L) and not is_value(L[i]):
        i += 1
    while i < len(L) and is_value(L[i]):
        vals += 1
        i += 1
    flat = re.sub(r"\s+", " ", p.text)
    m = re.search(r"(\d+) of (\d+) (?:is|are) listed but left out", flat)
    expect = {rows, rows - int(m.group(1))} if m else {rows}
    if rows >= 2 and vals and vals not in expect and vals < min(rows, 8):
        return [Finding("C5 chart-drops-members", "P0", f, p.no, f"the ‘{L[chart]}’ chart draws {vals} of the table's {rows} companies"
                        + (f" ({m.group(0)})" if m else " with no note"))]
    return []


# ---------- document checks ----------

def doc_checks(doc: Doc) -> list[Finding]:
    out: list[Finding] = []
    f = doc.name
    flat = {p.no: re.sub(r"\s+", " ", p.text) for p in doc.pages}
    if doc.kind == "deck":
        # C4: the cover's core count against the appendix
        cover = re.search(r"Core with figures (\d+)", flat.get(1, ""))
        app = next(((n, re.search(r"(\d+) core members", t)) for n, t in flat.items() if re.search(r"(\d+) core members", t)), None)
        if cover and app and int(cover.group(1)) != int(app[1].group(1)):
            for n in (1, app[0]):
                out.append(Finding("C4 count-mismatch", "P0", f, n, f"cover 'Core with figures' {cover.group(1)} vs appendix '{app[1].group(0)}'"))
        # L8: required pages
        if not any(re.match(r"How to read", p.title) for p in doc.pages):
            out.append(Finding("L8 required-page", "P1", f, 0, "no 'How to read this deck' page"))
        # C3: the valuation headline against the weekly chart's last point
        for p in doc.pages:
            t = flat[p.no]
            h = re.search(r"median P/E (\d+\.\d)x", t)
            if not h or "weekly" not in t:
                continue
            L = p.lines
            k = next((i for i, x in enumerate(L) if x.startswith("The theme's median P/E, weekly")), None)
            leg = next((i for i, x in enumerate(L) if x == "Median P/E"), None)
            if k is None or leg is None or leg <= k:
                continue
            pts = [x for x in L[k:leg] if re.match(r"^\d+\.\dx$", x)]
            if pts and pts[-1] != h.group(1) + "x":
                out.append(Finding("C3 headline-vs-series", "P0", f, p.no, f"headline median P/E {h.group(1)}x, the chart's last point {pts[-1]}"))
        # tailwinds and risks shown against the headline's count and the map's
        for p in doc.pages:
            t = flat[p.no]
            h = re.search(r"(\d+) tailwinds? and (\d+) risks?", t)
            if not h or not p.title.startswith("Tailwinds"):
                continue
            tw = sum(1 for x in p.lines if x == "Tailwind")
            rk = sum(1 for x in p.lines if x == "Risk")
            if (tw, rk) != (int(h.group(1)), int(h.group(2))):
                out.append(Finding("C4 claim-count", "P0", f, p.no, f"headline says {h.group(0)}, the page shows {tw} and {rk}"))
            mp = re.search(r"map names (?:fewer|more) \w+ \((\d+)\) than \w+ \((\d+)\)", t)
            if mp:
                a, b = int(mp.group(1)), int(mp.group(2))
                tws, rks = (a, b) if "tailwinds (" in mp.group(0).split("than")[0] else (b, a)
                if tws and rks and rk / rks < tw / tws:
                    out.append(Finding("N7 claims-unbalanced", "P1", f, p.no, f"{tw} of {tws} tailwinds shown, {rk} of {rks} risks"))
    else:
        parts = [(n, int(m.group(1))) for n, t in flat.items() for m in re.finditer(r"\b(\d+) parts\b", t)]
        if len({v for _, v in parts}) > 1:
            for n in sorted({n for n, _ in parts}):
                out.append(Finding("C4 count-mismatch", "P0", f, n, "the guide's part counts disagree: "
                                   + ", ".join(f"p{a}: {b}" for a, b in parts)))
    # M4 / M10: layer names (a grab-bag, a non-business name, two layers of one business)
    names = layer_names(doc)
    for n, pg in names.items():
        if re.match(r"^\w+, [\w-]+ and [\w-]+ (?:makers|producers|companies|manufacturers)$", n) or re.search(r"their own products|miscellaneous", n, re.I):
            out.append(Finding("M10 grab-bag-layer", "P1", f, pg, f"layer name “{n}” is a grab-bag, not one business"))
    ks = list(names)
    for i, a in enumerate(ks):
        for b in ks[i + 1:]:
            if a.startswith("Other") or b.startswith("Other"):
                continue
            size = r" \((?:larger|smaller|both halves)\)$"
            a0, b0 = re.sub(size, "", a), re.sub(size, "", b)
            if a0.startswith(b0) or b0.startswith(a0):        # a size split's halves (one business on purpose), or one name cut short
                continue
            sa, sb = stems(a), stems(b)
            jac = len(sa & sb) / max(1, len(sa | sb))
            if sa & sb and (jac >= 0.5 or jac >= 0.25 and re.search(r"manufactur", a, re.I) and re.search(r"manufactur", b, re.I)) \
                    and not (" (larger)" in a or " (smaller)" in a):
                for n in (names[a], names[b]):
                    out.append(Finding("M4 duplicate-layers", "P1", f, n, f"“{a}” and “{b}” cover the same business"))
    return out


def layer_names(doc: Doc) -> dict[str, int]:
    """Every layer name the deck prints: its own pages' titles, the value chain's table rows, the small layers' table."""
    out: dict[str, int] = {}
    own: set[int] = set()
    for p in doc.pages:
        lt = layer_title(p)
        if lt:
            out[lt] = min(p.no, out[lt]) if lt in out and out[lt] in own else p.no
            own.add(p.no)
        if p.title.startswith("The value chain by layer"):
            L = p.lines
            for i, x in enumerate(L[:-1]):
                if re.fullmatch(r"\d+(?: of \d+)?", L[i + 1]) and not is_value(x) and not x.startswith(("Layer", "Companies")):
                    j, nm = i, x
                    while (nm[:1].islower() or nm.startswith("(")) and j > 0 and not is_value(L[j - 1]):
                        j -= 1
                        nm = L[j] + " " + nm
                    nm = re.sub(r" \((?:adjacent|larger|smaller|larger and smaller halves)\)$", "", nm)
                    if len(nm) > 6 and not nm[:1].islower() and not nm.startswith("("):
                        out.setdefault(nm, p.no)
        if p.title.startswith("Layers of two"):
            b = body(p)
            k = next((i for i, x in enumerate(b) if x in ("Year",)), None)
            if k is not None and k + 1 < len(b):
                nm = [b[k + 1]]
                j = k + 2
                while j < len(b) and b[j][:1].islower():
                    nm.append(b[j])
                    j += 1
                out.setdefault(" ".join(nm), p.no)
    return out


# ---------- deck against guide ----------

def cross_checks(deck: Doc, guide: Doc) -> list[Finding]:
    out: list[Finding] = []
    dflat = {p.no: re.sub(r"\s+", " ", p.text) for p in deck.pages}
    gflat = {p.no: re.sub(r"\s+", " ", p.text) for p in guide.pages}
    # the map's tailwind and risk counts
    d = next(((n, m) for n, t in dflat.items() for m in [re.search(r"map names (?:fewer|more) (\w+) \((\d+)\) than (\w+) \((\d+)\)", t)] if m), None)
    g = next(((n, m) for n, t in gflat.items() for m in [re.search(r"(\d+) tailwinds? and (\d+) risks? the AI's map names", t)] if m), None)
    if d and g:
        dc = {d[1].group(1): int(d[1].group(2)), d[1].group(3): int(d[1].group(4))}
        gc = {"tailwinds": int(g[1].group(1)), "risks": int(g[1].group(2))}
        if dc.get("tailwinds") != gc["tailwinds"] or dc.get("risks") != gc["risks"]:
            msg = f"the deck says the map names {dc.get('tailwinds')} tailwinds and {dc.get('risks')} risks, the guide {gc['tailwinds']} and {gc['risks']}"
            out += [Finding("C4 claim-count", "P0", deck.name, d[0], msg), Finding("C4 claim-count", "P0", guide.name, g[0], msg)]
    # the guide's 'numbers that matter' against the deck's cover margin (C6: the family chosen by revenue)
    cov = re.search(r"(?:Median EBITDA margin|EBITDA margin,? together|revenue-weighted EBITDA margin)\D{0,40}?(−?\d+\.\d)%", dflat.get(1, ""))
    for n, t in gflat.items():
        m = re.search(r"The ratios used to read (\w+), the main kind of business here.*?EBITDA margin (−?\d+\.\d)%", t)
        if m and cov and abs(float(m.group(2).replace("−", "-")) - float(cov.group(1).replace("−", "-"))) > 5:
            out.append(Finding("C6 guide-family", "P1", guide.name, n, f"the guide reads the theme as {m.group(1)} (EBITDA margin {m.group(2)}%) "
                               f"where the deck's cover gives {cov.group(1)}%"))
    # P1: the same metric's theme median on both
    for metric in ("combined ratio",):
        dv = {m.group(1) for t in dflat.values() for m in re.finditer(metric + r"[^.%]{0,80}?(\d+\.\d)%", t, re.I)}
        for n, t in gflat.items():
            for m in re.finditer(r"(\d+\.\d)%\s*Median of \d+", t):
                if metric in t[max(0, m.start() - 80):m.start()].lower() and dv and m.group(1) not in dv:
                    out.append(Finding("P1 parity", "P0", guide.name, n, f"the guide's {metric} median {m.group(1)}% is not the deck's ({', '.join(sorted(dv))})"))
    return out


# ---------- truth (M11) ----------

def load_truth(path) -> dict:
    from tools import golden
    return golden.load_truth(path)


def truth_checks(docs: list[Doc], truth: dict) -> list[Finding]:
    """Each adjudicated company found on a layer page (or a guide's part) under a layer its truth doesn't accept: M11."""
    out: list[Finding] = []
    comps = [c for c in truth.get("companies") or [] if c.get("role") != "unconfirmed"]
    for doc in docs:
        for p in doc.pages:
            ctx = _layer_contexts(doc, p)
            if not ctx:
                continue
            for c in comps:
                nm = c.get("match") or c.get("name") or ""
                key = norm(nm)[:14]
                if len(key) < 3:
                    continue
                for layer, text in ctx:
                    if len(key) < 6:          # a short name (UPL, ITC, GTL): the word itself, not letters inside another
                        if not re.search(r"(?<![\w&])" + re.escape(nm.strip()) + r"(?![\w&])", text):
                            continue
                    elif key not in norm(text):
                        continue
                    if c.get("role") == "conglomerate_segment" and doc.kind == "deck" and _accepts(c, layer) \
                            and not re.search(r"segment", _near(text, c.get("match") or c.get("name") or ""), re.I):
                        out.append(Finding("F5 whole-company-in-total", "P0", doc.name, p.no,
                                           f"{c.get('name')} counts in “{layer}” with its whole-company figures; truth: its segment only"))
                    if not _accepts(c, layer):
                        want = c.get("layer") if c.get("role") in ("core", "adjacent") else c.get("role")
                        out.append(Finding("M11 truth-layer", "P0", doc.name, p.no, f"{c.get('name')} is in “{layer}”; truth: {want}"))
    return out


def _near(text: str, name: str, span: int = 160) -> str:
    """The text just after a company's name (its row's tags)."""
    i = text.lower().find(name.lower().split()[0]) if name.split() else -1
    return text[i:i + span] if i >= 0 else ""


def _accepts(c: dict, layer: str) -> bool:
    if c.get("role") not in ("core", "adjacent", "conglomerate_segment"):
        return False
    cut = r" \((?:larger|smaller|adjacent|both halves)\)$"
    ok = [re.sub(cut, "", x) for x in [c.get("layer") or ""] + list(c.get("also") or [])]
    base = re.sub(cut, "", layer)
    return any(norm(base) == norm(x) or (stems(base) and len(stems(base) & stems(x)) / len(stems(base) | stems(x)) >= 0.6) for x in ok if x)


def _layer_contexts(doc: Doc, p: Page) -> list[tuple[str, str]]:
    """(layer, the page text that lists its companies) on a deck layer page or a guide's 'Each part in brief' page."""
    lt = layer_title(p)
    if lt:
        b = body(p)
        k = next((i for i, x in enumerate(b) if re.search(r"by company$", x)), len(b))
        return [(lt, " ".join(b[:k]))]
    if p.title.startswith("Layers of two"):
        text = " ".join(body(p))
        names = sorted(layer_names(doc), key=len, reverse=True)
        cuts = sorted({(text.find(n), n) for n in names if text.find(n) >= 0})
        keep = []
        for (i, n), nxt in zip(cuts, cuts[1:] + [(len(text), "")]):
            if not any(a <= i < a + len(m) for a, m in keep):
                keep.append((i, n))
        keep.sort()
        return [(n, text[i + len(n):j]) for (i, n), (j, _) in zip(keep, keep[1:] + [(len(text), "")])]
    if doc.kind == "guide" and p.title.startswith("Each part in brief"):
        out, b = [], body(p)
        cur, buf = None, []
        for i, x in enumerate(b):
            if x.startswith("Largest:"):
                j = i
                text = x
                while not text.rstrip().endswith(".") and j + 1 < len(b):
                    j += 1
                    text += " " + b[j]
                # the part's name: the lines before its description (first lines of the block)
                k = i
                while k > 0 and not b[k - 1].startswith(("Largest:", "What this page shows")) and not b[k - 1].endswith("."):
                    k -= 1
                start = k
                while start > 0 and not b[start - 1].endswith(".") and not b[start - 1].startswith("What this page"):
                    start -= 1
                out.append(("", text))
        names = re.findall(r"([A-Z][^.]*?)\n(?:They|It) ", "\n".join(b))
        res = []
        for (_, text), nm in zip(out, names):
            res.append((re.sub(r"\s+", " ", nm.split(".")[-1]).strip(), text))
        return res
    return []


# ---------- grade, run ----------

def grade(findings: list[Finding]) -> dict:
    p0 = sum(1 for x in findings if x.severity == "P0")
    p1 = sum(1 for x in findings if x.severity == "P1")
    p2 = sum(1 for x in findings if x.severity == "P2")
    score = 100 - 3 * p1 - p2
    g = "F" if p0 else "A" if score >= 95 else "B" if score >= 85 else "C" if score >= 70 else "D"
    return {"grade": g, "score": score, "P0": p0, "P1": p1, "P2": p2}


def review(deck=None, guide=None, truth: dict | None = None) -> dict:
    docs = [extract(x, k) for x, k in ((deck, "deck"), (guide, "guide")) if x]
    findings: list[Finding] = []
    for d in docs:
        findings += page_checks(d) + doc_checks(d)
    if len(docs) == 2:
        findings += cross_checks(docs[0], docs[1])
    if truth:
        findings += truth_checks(docs, truth)
    seen, uniq = set(), []
    for x in findings:
        k = (x.code, x.file, x.page, x.message)
        if k not in seen:
            seen.add(k)
            uniq.append(x)
    per = {d.name: grade([x for x in uniq if x.file == d.name]) for d in docs}
    return {"files": {d.name: {"pages": len(d.pages), "kind": d.kind, **per[d.name]} for d in docs}, "findings": [asdict(x) for x in uniq]}


# ---------- the LLM vision pass (off by default) ----------

RUBRIC = """You review one page of an equity research deck about an industry theme. Report only defects you can see on the page, as JSON
{"defects": [{"code": "<RC1..RC14>", "what": "<one sentence>"}]}. Root causes: RC1 a company in a layer named for a business it doesn't do,
or an obvious member left in "Other"; RC2 a conglomerate's whole revenue counted in a layer; RC3 a large company's market value missing;
RC4 a chart that draws fewer companies than its table with no note; RC5 counts or figures that contradict; RC6 a stale name, placeholder
or truncated description; RC7 a quarter label from a filing month; RC8 a layer of 1-2 companies shown as dashes; RC9 inconsistent number
formats; RC10 wrapped numbers, label collisions, a missing headline; RC11 a mostly empty page or a missing chart; RC12 an implausible value
with no flag; RC13 one-sided tailwinds/risks or a weak source; RC14 an orphaned box in a money-flow diagram or an outdated scheme."""


def llm_pass(pdf, model: str = "claude-opus-5-5", pages: list[int] | None = None) -> list[Finding]:
    try:
        import anthropic
        import pypdfium2 as pdfium
    except ImportError as e:
        print(f"the LLM pass needs the anthropic and pypdfium2 packages ({e}); skipped", file=sys.stderr)
        return []
    import base64
    import io
    client = anthropic.Anthropic()
    doc = pdfium.PdfDocument(str(pdf))
    out = []
    for i in range(len(doc)):
        if pages and i + 1 not in pages:
            continue
        buf = io.BytesIO()
        doc[i].render(scale=110 / 72).to_pil().save(buf, format="PNG")
        msg = client.beta.messages.create(
            model=model, max_tokens=4000, betas=["server-side-fallback-2026-07-01"], fallbacks="default", system=RUBRIC,
            messages=[{"role": "user", "content": [
                {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": base64.b64encode(buf.getvalue()).decode()}},
                {"type": "text", "text": f"Page {i + 1}. JSON only."}]}])
        if msg.stop_reason == "refusal":
            continue
        text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
        try:
            got = json.loads(text[text.find("{"):text.rfind("}") + 1])
        except ValueError:
            continue
        for d in got.get("defects") or []:
            out.append(Finding(f"LLM {d.get('code')}", "P1", pathlib.Path(pdf).stem, i + 1, str(d.get("what"))[:300]))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="Review a theme deck (and its guide) deterministically; --llm adds the vision pass.")
    ap.add_argument("deck")
    ap.add_argument("guide", nargs="?")
    ap.add_argument("--truth")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--llm", action="store_true", help="also run the LLM vision pass (model calls; off by default)")
    a = ap.parse_args(argv)
    res = review(a.deck, a.guide, load_truth(a.truth) if a.truth else None)
    if a.llm:
        extra = [asdict(x) for p in (a.deck, a.guide) if p for x in llm_pass(p)]
        res["findings"] += extra
    if a.json:
        print(json.dumps(res, indent=1, ensure_ascii=False))
        return
    for name, g in res["files"].items():
        print(f"{name}: {g['pages']} pages, grade {g['grade']} (score {g['score']}, P0 {g['P0']}, P1 {g['P1']}, P2 {g['P2']})")
    for x in res["findings"]:
        print(f"  {x['file']} p{x['page']} [{x['severity']}] {x['code']}: {x['message']}")


if __name__ == "__main__":
    main()
