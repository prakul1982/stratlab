"""D: where the parts the checks need stand in an Indian annual report's text (company plan section 5, phase 5). Rules only, no AI: the
printed headings, a few fixed phrases and the report's own structure, read page by page, so every located part keeps its page.

Input: the report's passages as the search index keeps them, [(page from 1, text)] (doc_chunks.page and body; doc_index.chunk_annual keeps
their lines). Output (`locate`): the stored value builder B's extract.py reads (see SCHEMA's shape in the phase 5 report):
- the independent auditor's report on each basis (standalone, consolidated): its opinion part and the kind of opinion, the key audit
  matters, the emphasis of matter (with a material uncertainty about going concern), the basis for a modified opinion, other matters;
- the CARO annexure (Companies (Auditor's Report) Order, 2020), with the page of clauses (iii) loans and guarantees, (vii) statutory dues
  and (ix) defaults;
- in the financial statements' notes: contingent liabilities, related parties, exceptional items, the CWIP ageing schedule, borrowing
  costs capitalised, major customers and segments.

How the structure is read:
- A page that lists the report's parts (the contents) is never a match.
- An auditor's report starts at "Independent Auditor's Report" with "To the Members" or "Report on the Audit of" just after it; its basis
  is the one it names. Its span runs to the balance sheet (the statements begin), or the next report, at most AUDIT_PAGES pages. The
  statements and notes run from there to the next report or the end; they take the report's basis.
- The auditor's parts are looked for only inside an auditor's span (a board's report quoting "emphasis of matter" is not the auditor's).
  The notes are looked for only inside the statements' spans (or the whole report when no auditor's report was found), scored on their
  heading, their words and their figures, with the accounting policy's sentences and the statement's own line marked down.

Pure: no store, no network, no clock (the time located is passed in)."""
from __future__ import annotations

import re
from collections import Counter

SCHEMA = "company-ar-sections/1"
FINDER = 2                         # bumped when the rules change: batch.py locates the stored reports again
KINDS = ("auditor_report", "kam", "eom", "modified_opinion", "other_matter", "caro", "contingent_liabilities", "related_parties",
         "exceptional_items", "cwip_ageing", "borrowing_costs_capitalised", "major_customers", "segments")
AUDITOR_KINDS = KINDS[:6]
NOTE_KINDS = KINDS[6:]
BASES = ("standalone", "consolidated")
OPTIONAL_PARTS = ("eom", "modified_opinion", "other_matter")   # an auditor's report without them states none
AUDIT_PAGES = 25                   # an auditor's report with its annexures runs to at most this many pages
# (characters, pages) a section's text keeps at most, from its heading
CAPS = {"auditor_report": (6000, 3), "kam": (24000, 8), "eom": (6000, 3), "modified_opinion": (8000, 3), "other_matter": (5000, 2),
        "caro": (36000, 12), "contingent_liabilities": (9000, 3), "related_parties": (24000, 6), "exceptional_items": (5000, 2),
        "cwip_ageing": (5000, 2), "borrowing_costs_capitalised": (3000, 1), "major_customers": (4000, 2), "segments": (12000, 4)}
TOTAL_CHARS = 200_000              # the whole stored value's section text at most (the longest sections are cut first)
MIN_SCORE = 3                      # a note's match scores at least this

AP = r"[’'`]?"
INDEP = re.compile(rf"independent\s+auditor{AP}s?{AP}\s+report", re.I)
REPORT_OPEN = re.compile(r"to\s+the\s+members|report\s+on\s+the\s+audit\s+of", re.I)
ICFR = re.compile(r"internal\s+financial\s+controls?\s+(?:with\s+reference|over|under)", re.I)
BALANCE = re.compile(r"(?:standalone\s+|consolidated\s+)?balance\s+sheet\s+as\s+at", re.I)
KAM = re.compile(r"key\s+audit\s+matters?", re.I)
EOM = re.compile(r"emphasis\s+of\s+matters?|material\s+uncertainty\s+(?:related|relating)\s+to\s+going\s+concern", re.I)
MODIFIED = re.compile(r"basis\s+for\s+(?:qualified|adverse)\s+opinion|basis\s+for\s+disclaimer\s+of\s+opinion", re.I)
OTHER_MATTER = re.compile(r"other\s+matters?", re.I)
OTHER_INFO = re.compile(r"information\s+other\s+than\s+the|other\s+information\b", re.I)
MGMT_RESP = re.compile(r"(?:management{AP}s?|board\s+of\s+directors{AP}?)\s+(?:and\s+[a-z ]{0,40})?responsibilit|responsibilit(?:y|ies)\s+of\s+"
                       r"(?:the\s+)?(?:management|board)".replace("{AP}", AP), re.I)
LEGAL = re.compile(r"report\s+on\s+other\s+legal\s+and\s+regulatory\s+requirements", re.I)
ANNEXURE = re.compile(r"annexure\s*[-–]?\s*[‘'\"“]?\s*(?:[A-D1-4])?\s*[’'\"”]?", re.I)
CARO_WORDS = re.compile(rf"auditor{AP}s?{AP}\s+report\)\s*order|\bCARO\b|\(i\)\s*\(a\)|property,?\s+plant\s+and\s+equipment", re.I)
CLAUSE = re.compile(r"(?:^|[\s(\[])\(?(iii|vii|ix)\s*[).]\s", re.I | re.M)
CLAUSE_WORDS = {"iii": re.compile(r"loans?|guarantees?|advances|investments?", re.I),
                "vii": re.compile(r"statutory\s+dues|undisputed|provident\s+fund|goods\s+and\s+services\s+tax|income[- ]tax", re.I),
                "ix": re.compile(r"default|repayment\s+of\s+(?:loans|borrowings)|wilful\s+defaulter|borrowings", re.I)}

NOTE_RE = {
    "contingent_liabilities": re.compile(r"contingent\s+liabilit(?:y|ies)(?:\s+and\s+commitments)?", re.I),
    "related_parties": re.compile(r"related\s+part(?:y|ies)\s+(?:disclosures?|transactions?)|disclosures?\s+(?:of|on|in\s+respect\s+of)\s+"
                                  r"related\s+part(?:y|ies)|related\s+party\s+relationships?", re.I),
    "exceptional_items": re.compile(r"exceptional\s+items?", re.I),
    "cwip_ageing": re.compile(r"(?:capital\s+work[\s-]*in[\s-]*progress|cwip)\s*(?:\(cwip\)\s*)?(?:\w+\s+){0,3}?age?ing|"
                              r"age?ing\s+(?:schedule\s+)?(?:of|for)\s+(?:the\s+)?(?:capital\s+work[\s-]*in[\s-]*progress|cwip)", re.I),
    "borrowing_costs_capitalised": re.compile(r"borrowing\s+costs?\s+(?:\w+\s+){0,2}?capitali[sz]ed|capitali[sz]ed\s+borrowing\s+costs?|"
                                              r"interest\s+(?:\w+\s+){0,2}?capitali[sz]ed|capitali[sz]ation\s+rate", re.I),
    "major_customers": re.compile(r"(?:information\s+(?:about|on|regarding|in\s+respect\s+of)\s+)?major\s+customers?|single\s+customer|one\s+customer|(?:largest|top)\s+(?:\w+\s+)?customers?|"
                                  r"entity[\s-]*wide\s+disclosures?", re.I),
    "segments": re.compile(r"segment\s+(?:information|reporting)|operating\s+segments?|reportable\s+segments?", re.I),
}
# words that make a match the note itself (+), and the accounting policy's sentences or a statement's line (-)
NOTE_PLUS = {
    "contingent_liabilities": re.compile(r"not\s+acknowledged\s+as\s+debts?|guarantees?\s+(?:given|issued)|bank\s+guarantees?|demands?|"
                                         r"disputed|claims\s+against|income\s+tax|indirect\s+tax|goods\s+and\s+services\s+tax|excise", re.I),
    "related_parties": re.compile(r"ind\s*as\s*24|nature\s+of\s+relationship|key\s+management\s+personnel|names?\s+of\s+(?:the\s+)?related|"
                                  r"subsidiar(?:y|ies)|holding\s+company|transactions?\s+during\s+the\s+year|outstanding\s+balances?", re.I),
    "exceptional_items": re.compile(r"represents?|relates?\s+to|pertains?\s+to|on\s+account\s+of|comprises?|impairment|write[\s-]*(?:off|down)|"
                                    r"settlement|voluntary\s+retirement|profit\s+on\s+sale|loss\s+on\s+sale", re.I),
    "cwip_ageing": re.compile(r"less\s+than\s+1\s+year|more\s+than\s+3\s+years|1\s*[-–]\s*2\s+years|2\s*[-–]\s*3\s+years|"
                              r"projects?\s+in\s+progress|temporarily\s+suspended", re.I),
    "borrowing_costs_capitalised": re.compile(r"during\s+the\s+(?:year|period)|capitali[sz]ation\s+rate|weighted\s+average|"
                                              r"amount\s+of\s+borrowing", re.I),
    "major_customers": re.compile(r"10\s*%|ten\s+per\s*cent|more\s+than\s+10|revenue\s+from|of\s+the\s+(?:company|group){AP}s\s+"
                                  r"(?:total\s+)?revenue|contributed|accounted\s+for".replace("{AP}", AP), re.I),
    "segments": re.compile(r"segment\s+revenue|segment\s+results?|segment\s+assets|ind\s*as\s*108|chief\s+operating\s+decision\s+maker|"
                           r"codm|geographical", re.I),
}
POLICY = re.compile(r"is\s+a\s+possible\s+obligation|are\s+not\s+recogni[sz]ed|is\s+disclosed\s+(?:in\s+the\s+notes|when|by\s+way)|"
                    r"accounting\s+polic|directly\s+attributable\s+to\s+the\s+acquisition|qualifying\s+assets?\s+(?:are|is)|"
                    r"are\s+reported\s+in\s+a\s+manner\s+consistent|recogni[sz]ed\s+as\s+an?\s+expense|are\s+capitali[sz]ed\s+as\s+part|"
                    r"of\s+such\s+(?:size|nature|incidence)|are\s+disclosed\s+separately", re.I)
NOTE_HEAD = re.compile(r"(?m)^\s*(?:note\s*)?(\d{1,3})\s*[.)]?\s+[A-Z][A-Za-z ,&'’()/-]{2,80}$")
HEAD_REQUIRED = ("contingent_liabilities", "related_parties", "exceptional_items", "cwip_ageing", "segments")
REFER = re.compile(r"\(?\s*(?:refer|see)\s+note", re.I)
STATEMENT = re.compile(r"statement\s+of\s+profit\s+and\s+loss\s+for\s+the|profit\s+before\s+exceptional\s+items|total\s+income", re.I)
AMOUNT = re.compile(r"(?<![\w.])\(?\d{1,3}(?:,\d{2,3})+(?:\.\d+)?\)?|(?<![\w.,])\d+\.\d{1,2}(?![\d.])")
NOTE_NO = re.compile(r"^\s*(?:note\s*(?:no\.?\s*)?)?(\d{1,3})\s*[.):]?\s*(?:\(?[a-z]\)\s*)?", re.I)
PREFIX_OK = re.compile(r"^(?:note\s*(?:no\.?\s*)?)?[(\[]?(?:\d{1,3}|[ivxlc]{1,5}|[a-h])?[)\].:–-]?\s*(?:[(\[]?(?:\d{1,2}|[ivx]{1,4}|[a-h])[)\].]?)?$",
                       re.I)
# contents: a page that lists the report's parts by name, with their page numbers
PARTS = re.compile(r"board{AP}s\s+report|directors{AP}\s+report|management\s+discussion|corporate\s+governance|business\s+responsibility|"
                   r"notice\s+of\s+(?:the\s+)?(?:annual\s+general\s+meeting|agm)|financial\s+statements|auditor{AP}s?{AP}\s+report|"
                   r"financial\s+highlights|corporate\s+information|chairman{AP}s\s+(?:message|letter)".replace("{AP}", AP), re.I)
LEADER = re.compile(r"(?:\.{3,}|…+|\s{3,})\s*\d{1,3}\s*$|\s\d{1,3}\s*[-–]\s*\d{1,3}\s*$", re.M)
YEAR_END = re.compile(r"year\s+ended\s+(?:on\s+)?(?:(\d{1,2})(?:st|nd|rd|th)?\s+(january|february|march|april|may|june|july|august|september|"
                      r"october|november|december),?\s+(\d{4})|(january|february|march|april|may|june|july|august|september|october|november|"
                      r"december)\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4}))", re.I)
MONTHS = {m: i for i, m in enumerate(("january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
                                      "november", "december"), start=1)}


# ---------- pages ----------
def pages_of(chunks) -> list[tuple[int, str]]:
    """[(page, the page's text)] in page order, the passages of a page joined by a line. Passages with no page (a scan read by OCR) are left
    out: a part's page could not be cited."""
    by: dict[int, list[str]] = {}
    for page, text in chunks or []:
        if isinstance(page, int) and not isinstance(page, bool) and page >= 1 and text:
            by.setdefault(page, []).append(str(text))
    return [(p, "\n".join(by[p])) for p in sorted(by)]


def is_contents(text: str, index: int, total: int) -> bool:
    """A page of the report's contents: early in the report and naming three or more of its parts, or holding five or more lines that end
    in a page number after a leader."""
    early = index < max(15, total // 10)
    names = {re.sub(r"\W+", " ", m.group(0).lower()) for m in PARTS.finditer(text)}
    numbered = len(re.findall(r"(?m)[A-Za-z)]\s*[.…]*\s+\d{1,3}\s*$", text))     # lines ending in a page number
    return (early and len(names) >= 3 and numbered >= 3) or len(LEADER.findall(text)) >= 5


# ---------- headings ----------
def _line(text: str, start: int, end: int) -> tuple[str, str]:
    a = text.rfind("\n", 0, start) + 1
    b = text.find("\n", end)
    return text[a:start].strip(), text[end:b if b >= 0 else len(text)].strip()


def _casey(s: str) -> bool:
    words = [w for w in re.findall(r"[A-Za-z]+", s) if w.lower() not in ("of", "to", "the", "and", "on", "in", "for", "as", "at", "by", "than",
                                                                         "with", "from", "under", "or", "a", "an", "its", "s")]
    return bool(words) and (s.upper() == s or all(w[0].isupper() for w in words))


VERB = re.compile(r"\b(?:is|are|was|were|has|have|had|be|been|we|our|which|that)\b", re.I)


def headlike(text: str, m: re.Match) -> bool:
    """The match is printed as a heading: at the start of its line (after a note's number at most), starting with a capital, and the line
    is in title or capital letters, or holds nothing else, or is a short line with no sentence in it; or, in text whose lines were lost, in
    title or capital letters just after a sentence's end."""
    before, after = _line(text, m.start(), m.end())
    word = m.group(0)
    casey = _casey(word)
    if PREFIX_OK.match(before):
        if not word[:1].isupper():
            return False
        line = f"{word} {after}".strip()
        return (casey or _casey(line) or not after or after[:1] in (":", "(", "-", "–")
                or (len(before) + len(line) <= 100 and not line.endswith((".", ",", ";")) and not VERB.search(after)))
    return casey and before[-1:] in (".", ":", ";", ")")


def _first(rx: re.Pattern, text: str, start: int = 0, end: int | None = None, head: bool = True) -> re.Match | None:
    for m in rx.finditer(text, start, len(text) if end is None else end):
        if not head or headlike(text, m):
            return m
    return None


# ---------- taking a section's text ----------
def _take(pages: list[tuple[int, str]], i: int, pos: int, kind: str, until: list[re.Pattern] | None = None,
          stop_i: int | None = None, note_no: int | None | bool = False, cont=None) -> dict:
    """The section's text from `pos` on page index `i`: page by page up to its caps, cut at the first end marker (a heading in `until`,
    or a note's heading: a later note's (up to 30 on) when `note_no` is the section's number, any note's when it is None, none when it
    is False), never past page index `stop_i`, and not onto a page that `cont` says does not carry the
    section on."""
    max_chars, max_pages = CAPS[kind]
    parts: list[list] = []
    total, trimmed = 0, False
    last = min(len(pages), i + max_pages, (stop_i if stop_i is not None else len(pages)))
    for j in range(i, max(last, i + 1)):
        page, text = pages[j]
        if j > i and cont is not None and not cont(text):
            break
        a = pos if j == i else 0
        seg = text[a:]
        cut = None
        skip = 40 if j == i else 0                   # past the section's own heading
        for rx in until or []:
            m = _first(rx, seg, skip)
            if m and (cut is None or m.start() < cut):
                cut = m.start()
        if note_no is not False:
            for m in NOTE_HEAD.finditer(seg):
                n = int(m.group(1))
                # the next notes (when the section's own number is known), else any note's heading
                if (j > i or m.start() > skip) and (note_no is None or note_no < n <= note_no + 30):
                    cut = m.start() if cut is None else min(cut, m.start())
                    break
        if cut is not None:
            seg = seg[:cut]
        seg = seg.strip()
        if seg:
            room = max_chars - total
            if len(seg) > room:
                seg, trimmed = seg[:room], True
            parts.append([page, seg])
            total += len(seg)
        if cut is not None or total >= max_chars:
            break
    return {"parts": parts, "chars": total, "trimmed": trimmed, "page_from": parts[0][0] if parts else pages[i][0],
            "page_to": parts[-1][0] if parts else pages[i][0]}


def _section(kind: str, basis: str, m: re.Match, pages, i: int, how: str, **kw) -> dict | None:
    text = pages[i][1]
    a = text.rfind("\n", 0, m.start()) + 1
    before = text[a:m.start()]
    pos = a if len(before) <= 16 else m.start()      # from the line's start, so a note's number stays with its heading
    took = _take(pages, i, pos, kind, **kw)
    if not took["parts"]:
        return None
    return {"kind": kind, "basis": basis, "heading": " ".join(m.group(0).split()), **took, "how": how}


# ---------- the auditor's reports ----------
def _basis_of(window: str) -> str:
    w = window.lower()
    c = re.search(r"consolidated\s+(?:ind\s*as\s+)?financial\s+statements|consolidated\s+financial\s+results", w)
    s = re.search(r"standalone\s+(?:ind\s*as\s+)?financial\s+statements|standalone\s+financial\s+results", w)
    if c and (not s or c.start() < s.start()):
        return "consolidated"
    return "standalone" if s else ""


def auditor_starts(pages, contents: set[int]) -> list[dict]:
    """[{"i": page index, "pos", "basis", "m"}] of each independent auditor's report (not its annexures), in page order."""
    out: list[dict] = []
    for i, (page, text) in enumerate(pages):
        if i in contents:
            continue
        for m in INDEP.finditer(text):
            window = text[m.end():m.end() + 1500]
            lead = text[max(0, m.start() - 120):m.start()]
            if re.search(r"annexure|referred\s+to\s+in", lead, re.I) or not headlike(text, m) or not REPORT_OPEN.search(window[:300]) \
                    or not re.search(r"\bopinion\b|we\s+have\s+audited", window, re.I):
                continue
            if ICFR.search(window[:500]) and not re.search(r"report\s+on\s+the\s+audit\s+of\s+the\s+(?:standalone|consolidated)?\s*"
                                                           r"(?:ind\s*as\s+)?financial\s+statements", window[:500], re.I):
                continue
            basis = _basis_of(window)
            if out and out[-1]["basis"] == basis and i - out[-1]["i"] < AUDIT_PAGES:
                break                                # the same report's running title
            out.append({"i": i, "pos": m.start(), "basis": basis, "m": m})
            break
    if len(out) >= 2:
        named = {s["basis"] for s in out if s["basis"]}
        for s in out:
            if not s["basis"] and len(named) == 1:
                s["basis"] = "standalone" if named == {"consolidated"} else "consolidated"
    return out


def _opinion(text: str) -> str:
    head = text[:4000]
    if re.search(r"disclaimer\s+of\s+opinion", head, re.I):
        return "disclaimer"
    if re.search(r"basis\s+for\s+adverse\s+opinion|^\s*adverse\s+opinion", head, re.I | re.M):
        return "adverse"
    if re.search(r"basis\s+for\s+qualified\s+opinion|^\s*qualified\s+opinion", head, re.I | re.M):
        return "qualified"
    return "unmodified"


def _span_text(pages, i0: int, pos: int, i1: int, limit: int = 400_000) -> tuple[str, list[tuple[int, int]]]:
    """The pages i0..i1 (exclusive) joined from `pos`, with [(offset where page index starts, page index)]."""
    out, marks, n = [], [], 0
    for j in range(i0, i1):
        t = pages[j][1][pos:] if j == i0 else pages[j][1]
        marks.append((n, j))
        out.append(t)
        n += len(t) + 1
        if n > limit:
            break
    return "\n".join(out), marks


def _at(marks, off: int, i0: int, pos: int) -> tuple[int, int]:
    """The page index and the position in that page of offset `off` of a span's text."""
    j, start = marks[0][1], 0
    for s, idx in marks:
        if s <= off:
            j, start = idx, s
        else:
            break
    return j, off - start + (pos if j == i0 else 0)


def _in_span(rx: re.Pattern, pages, i0: int, pos: int, i1: int, head: bool = True, after: int = 0, before: int | None = None):
    """The first match in the span (pages i0..i1 from pos) and its page index and position in that page, or None."""
    text, marks = _span_text(pages, i0, pos, i1)
    m = _first(rx, text, after, before, head)
    if m is None:
        return None
    j, p = _at(marks, m.start(), i0, pos)
    m2 = rx.match(pages[j][1], p)
    return (m2 or m), j, p, m.start()


def auditor_sections(pages, start: dict, end_i: int) -> list[dict]:
    """One auditor's report's parts (its span: page index start["i"] to end_i, exclusive)."""
    basis, i0, pos = start["basis"], start["i"], start["pos"]
    out: list[dict] = []
    text, marks = _span_text(pages, i0, pos, end_i)
    caro_at = None
    # the CARO annexure: a heading "Annexure ..." past the main report, whose first words are the Order's
    for m in ANNEXURE.finditer(text, 400):
        if not headlike(text, m) and not re.match(r"\s*(?:to|referred)", text[m.end():m.end() + 30], re.I):
            continue
        window = text[m.end():m.end() + 1500]
        if ICFR.search(window[:700]) and not CARO_WORDS.search(window[:300]):
            continue
        if CARO_WORDS.search(window):
            caro_at = m.start()
            break
    main_end = caro_at if caro_at is not None else len(text)
    # the opinion part
    opinion_end = [KAM, EOM, MODIFIED, OTHER_INFO, MGMT_RESP, ANNEXURE]
    sec = _section("auditor_report", basis, start["m"], pages, i0, "heading", until=opinion_end, stop_i=end_i)
    if sec:
        sec["opinion"] = _opinion(text[:main_end])
        out.append(sec)
    plan = (("modified_opinion", MODIFIED, [EOM, KAM, OTHER_INFO, MGMT_RESP, ANNEXURE]),
            ("eom", EOM, [KAM, OTHER_INFO, MGMT_RESP, OTHER_MATTER, LEGAL, ANNEXURE]),
            ("kam", KAM, [OTHER_INFO, MGMT_RESP, LEGAL, ANNEXURE]),
            ("other_matter", OTHER_MATTER, [LEGAL, MGMT_RESP, ANNEXURE]))
    for kind, rx, until in plan:
        got = _in_span(rx, pages, i0, pos, end_i, head=True, after=100, before=main_end)
        if got:
            m, j, p, _ = got
            s = _section(kind, basis, m, pages, j, "heading", until=until, stop_i=end_i)
            if s:
                out.append(s)
    if caro_at is not None:
        j, p = _at(marks, caro_at, i0, pos)
        m = ANNEXURE.match(pages[j][1], p) or ANNEXURE.search(pages[j][1], p)
        if m:
            s = _section("caro", basis, m, pages, j, "heading", until=[ICFR_HEAD, ICFR_TITLE, BALANCE], stop_i=end_i)
            if s:
                s["clauses"] = clauses(s["parts"])
                out.append(s)
    else:
        got = _in_span(re.compile(r"\(xxi\)", re.I), pages, i0, pos, end_i, head=False)
        if got and re.search(rf"auditor{AP}s?{AP}\s+report\)\s*order|\bCARO\b", text, re.I):
            m, j, p, _ = got
            s = _section("caro", basis, m, pages, j, "phrase", until=[LEGAL, MGMT_RESP], stop_i=end_i)
            if s:
                s["clauses"] = clauses(s["parts"])
                out.append(s)
    return out


# the next annexure, when it is the report on internal financial controls (the CARO annexure's own running title is not an end)
ICFR_HEAD = re.compile(r"annexure\s*[-–]?\s*[‘'\"“]?\s*[A-D1-4]?\s*[’'\"”]?(?=[\s\S]{0,500}internal\s+financial\s+controls?\s+"
                       r"(?:with\s+reference|over|under))", re.I)
ICFR_TITLE = re.compile(r"report\s+on\s+the\s+internal\s+financial\s+controls?", re.I)


def clauses(parts: list[list]) -> dict[str, int]:
    """The page each CARO clause of interest starts on: (iii) loans, investments and guarantees, (vii) statutory dues, (ix) defaults."""
    out: dict[str, int] = {}
    for page, text in parts:
        for m in CLAUSE.finditer(text):
            c = m.group(1).lower()
            if c in out:
                continue
            if CLAUSE_WORDS[c].search(text[m.end():m.end() + 400]):
                out[c] = page
    return out


# ---------- the notes ----------
def _score(kind: str, text: str, m: re.Match) -> int:
    after = text[m.end():m.end() + 1500]
    near = text[max(0, m.start() - 200):m.end() + 400]
    s = 0
    if headlike(text, m):
        s += 2
    if NOTE_PLUS[kind].search(after):
        s += 2
    if len(AMOUNT.findall(after)) >= 3:
        s += 2
    if POLICY.search(near):
        s -= 4
    if REFER.search(text[m.end():m.end() + 60]):
        s -= 4                                       # a statement's line pointing to the note
    if STATEMENT.search(text) or BALANCE.search(text):
        s -= 3                                       # the statement's page, not the note
    if kind in HEAD_REQUIRED and not headlike(text, m):
        s -= 2
    if kind == "cwip_ageing" and not re.search(r"more\s+than\s+3\s+years|>\s*3\s+years", after, re.I):
        s -= 3
    if kind == "cwip_ageing" and re.search(r"intangible\s+assets?\s+under\s+development", text[max(0, m.start() - 120):m.start()], re.I):
        s -= 3
    if kind == "borrowing_costs_capitalised" and AMOUNT.search(text[max(0, m.start() - 200):m.end() + 200]):
        s += 2
    if kind == "major_customers" and not re.search(r"revenue|sales|turnover", near, re.I):
        s -= 3
    if kind == "major_customers" and re.search(r"(?:10\s*%|ten\s+per\s*cent)\s+or\s+more|more\s+than\s+10\s*%", near, re.I):
        s += 2                                       # the threshold stated (a customer above it, or none)
    return s


def _carries(kind: str, text: str) -> bool:
    """A page after a note's first carries the note on: its first part holds figures (a table runs on) or the note's own words."""
    head = text[:1500]
    return len(AMOUNT.findall(head)) >= 3 or bool(NOTE_RE[kind].search(head) or NOTE_PLUS[kind].search(head))


def note_sections(pages, i0: int, i1: int, basis: str, contents: set[int]) -> list[dict]:
    """The best match of each note in pages i0..i1 (exclusive), when it scores MIN_SCORE or more."""
    out = []
    for kind in NOTE_KINDS:
        best = None
        for j in range(i0, i1):
            if j in contents:
                continue
            text = pages[j][1]
            for m in NOTE_RE[kind].finditer(text):
                sc = _score(kind, text, m)
                if sc >= MIN_SCORE and (best is None or sc > best[0]):
                    best = (sc, j, m)
        if best is None:
            continue
        sc, j, m = best
        text = pages[j][1]
        a = text.rfind("\n", 0, m.start()) + 1
        no = NOTE_NO.match(text[a:m.start()] + " ")
        note_no = int(no.group(1)) if no and no.group(1) else None
        if kind == "borrowing_costs_capitalised":
            # the disclosure is a sentence or a table row: from the start of its sentence (at most two lines back)
            b = a
            for _ in range(2):
                prev = text.rfind("\n", 0, max(0, b - 1)) + 1
                if b == 0 or text[b:b + 1].isupper() or text[b:b + 1] == "(" or text[prev:b].rstrip().endswith("."):
                    break
                b = prev
            took = _take(pages, j, b, kind)
            s = {"kind": kind, "basis": basis, "heading": " ".join(m.group(0).split()), **took, "how": "phrase"} if took["parts"] else None
        else:
            s = _section(kind, basis, m, pages, j, "heading" if headlike(text, m) else "phrase", note_no=note_no,
                         cont=lambda t, k=kind: _carries(k, t))
            if s and kind == "cwip_ageing":
                above = as_at_above(text, a)
                if above:                            # the schedule's date printed over it: the section starts there, so it can be quoted
                    s.update(_take(pages, j, above[0], kind, note_no=note_no, cont=lambda t, k=kind: _carries(k, t)))
                    s["as_at"], s["as_at_words"] = above[1], above[2]
                else:
                    own = AS_AT.search(text_of(s)[:600])
                    if own and _date_of(own):
                        s["as_at"], s["as_at_words"] = _date_of(own), " ".join(own.group(0).split())
        if s:
            out.append(s)
    return out


# ---------- the statements' unit line, and a schedule's date ----------
UNIT_LINE = re.compile(r"(?:₹|`|\brs\.?|\binr\b|\brupees?\b)[^\n]{0,40}?\b(?:crores?|crs?\.?|lakhs?|lacs?|millions?|mn|billions?|thousands?)\b|"
                       r"\b(?:crores?|lakhs?|lacs?|millions?)\s+of\s+(?:₹|rs\.?|rupees)", re.I)
UNIT_PAGES = 6                     # the statements' first pages looked at for their unit line


def unit_line(pages, i0: int, i1: int, contents: set[int] | None = None) -> tuple[str, int] | None:
    """The statements' own unit line ("(Rs in crore)", "All amounts in ₹ lakhs, unless otherwise stated") on their first pages (the balance
    sheet first), as printed, and its page; None when none is printed."""
    for j in range(i0, min(i1, i0 + UNIT_PAGES)):
        if contents and j in contents:
            continue
        text = pages[j][1]
        for m in UNIT_LINE.finditer(text):
            a = text.rfind("\n", 0, m.start()) + 1
            b = text.find("\n", m.end())
            line = text[a:b if b >= 0 else len(text)].strip()
            # a unit line states the unit and nothing else: no figure in it ("Rs 36.75 crore" is an amount, not the unit line)
            if len(line) <= 120 and not re.search(r"\d", line) and re.search(r"\bin\b", line, re.I):
                return line, pages[j][0]
    return None


AS_AT = re.compile(r"as\s+(?:at|on)\s+(?:(\d{1,2})(?:st|nd|rd|th)?\s+(january|february|march|april|may|june|july|august|september|october|"
                   r"november|december),?\s+(\d{4})|(january|february|march|april|may|june|july|august|september|october|november|"
                   r"december)\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})|(\d{1,2})[./-](\d{1,2})[./-](\d{4}))", re.I)


def _date_of(m: re.Match) -> str | None:
    import calendar
    g = m.groups()
    if g[0]:
        d, mon, y = int(g[0]), MONTHS[g[1].lower()], int(g[2])
    elif g[3]:
        d, mon, y = int(g[4]), MONTHS[g[3].lower()], int(g[5])
    else:
        d, mon, y = int(g[6]), int(g[7]), int(g[8])
    if 1990 <= y <= 2100 and 1 <= mon <= 12 and 1 <= d <= calendar.monthrange(y, mon)[1]:
        return f"{y:04d}-{mon:02d}-{d:02d}"
    return None


def as_at_above(text: str, start: int, lines: int = 3) -> tuple[int, str, str] | None:
    """An "As at 31st March, 2026" line within `lines` lines above `start` (a schedule's caption printed over its heading): (where its
    line starts, the date, the words), or None."""
    a = start
    for _ in range(lines):
        if a <= 0:
            break
        a = text.rfind("\n", 0, a - 1) + 1
        m = AS_AT.search(text, a, start)
        if m and _date_of(m):
            return a, _date_of(m), " ".join(m.group(0).split())
    return None


# ---------- the year ----------
def year_end(pages) -> str | None:
    """The year the report is for, as most often stated ("for the year ended 31st March, 2026"): "2026-03-31", or None."""
    import calendar
    seen: Counter = Counter()
    for _, text in pages:
        for m in YEAR_END.finditer(text):
            if m.group(1):
                d, mon, y = int(m.group(1)), MONTHS[m.group(2).lower()], int(m.group(3))
            else:
                d, mon, y = int(m.group(5)), MONTHS[m.group(4).lower()], int(m.group(6))
            if 1990 <= y <= 2100 and 1 <= d <= calendar.monthrange(y, mon)[1]:
                seen[f"{y:04d}-{mon:02d}-{d:02d}"] += 1
    if not seen:
        return None
    top = max(seen.values())
    return max(k for k, v in seen.items() if v == top)


# ---------- the whole report ----------
def _bound(sections: list[dict], limit: int | None = None) -> bool:
    """Cut the longest sections' last parts until the text is within `limit` (TOTAL_CHARS); True when anything was cut."""
    limit = TOTAL_CHARS if limit is None else limit
    cut = False
    while sum(s["chars"] for s in sections) > limit:
        s = max(sections, key=lambda x: x["chars"])
        over = sum(x["chars"] for x in sections) - limit
        page, text = s["parts"][-1]
        keep = max(0, len(text) - over)
        if keep and len(s["parts"]) >= 1:
            s["parts"][-1] = [page, text[:keep]]
        else:
            s["parts"].pop()
        s["chars"] = sum(len(t) for _, t in s["parts"])
        s["page_to"] = s["parts"][-1][0] if s["parts"] else s["page_from"]
        s["trimmed"] = cut = True
        if not s["parts"]:
            sections.remove(s)
    return cut


def locate(chunks, doc: dict | None = None, region: str = "IN", symbol: str = "", located_at: str = "") -> dict:
    """The stored value (SCHEMA): every located part of the report, in document order, and what was looked for and not found."""
    pages = pages_of(chunks)
    contents = {i for i, (_, t) in enumerate(pages) if is_contents(t, i, len(pages))}
    starts = auditor_starts(pages, contents)
    sections: list[dict] = []
    units: dict[str, str] = {}
    units_at: dict[str, int] = {}

    def unit(basis: str, i0: int, i1: int) -> None:
        got = unit_line(pages, i0, i1, contents)
        if got and basis not in units:
            units[basis], units_at[basis] = got
    for k, st in enumerate(starts):
        nxt = starts[k + 1]["i"] if k + 1 < len(starts) else len(pages)
        span_end = min(nxt, st["i"] + AUDIT_PAGES)
        fs = next((j for j in range(st["i"] + 1, span_end) if j not in contents and BALANCE.search(pages[j][1])), None)
        audit_end = fs if fs is not None else span_end
        sections += auditor_sections(pages, st, max(audit_end, st["i"] + 1))
        sections += note_sections(pages, audit_end, nxt, st["basis"], contents)
        unit(st["basis"], audit_end, nxt)
    if not starts:
        sections += note_sections(pages, 0, len(pages), "", contents)
        bs = next((j for j, (_, t) in enumerate(pages) if j not in contents and BALANCE.search(t)), None)
        if bs is not None:
            unit("", bs, len(pages))
    sections.sort(key=lambda s: (s["page_from"], KINDS.index(s["kind"])))
    trimmed = _bound(sections)
    bases = [st["basis"] for st in starts] or [""]
    have = {(s["kind"], s["basis"]) for s in sections}
    missing, none_stated = [], []
    for b in dict.fromkeys(bases):
        for k in KINDS:
            if (k, b) in have:
                continue
            # an auditor's report found that holds no emphasis of matter, modified opinion or other matter states none
            stated = k in OPTIONAL_PARTS and ("auditor_report", b) in have
            (none_stated if stated else missing).append(f"{k}:{b}" if b else k)
    d = dict(doc or {})
    d.setdefault("pages", pages[-1][0] if pages else 0)
    d["year_end"] = d.get("year_end") or year_end(pages[starts[0]["i"]:] if starts else pages)
    return {"schema": SCHEMA, "finder": FINDER, "region": region, "symbol": symbol, "doc": d, "located_at": located_at,
            "sections": sections, "missing": missing, "none_stated": none_stated, "trimmed": trimmed, "units": units, "units_at": units_at}


# ---------- reading the stored value (builder B) ----------
def sections(value: dict | None, kind: str) -> list[dict]:
    return [s for s in (value or {}).get("sections") or [] if s.get("kind") == kind]


def section(value: dict | None, kind: str, basis: str | None = None) -> dict | None:
    """The located section of `kind` on `basis`; with no basis, the standalone one first, then the one with no basis, then consolidated."""
    got = sections(value, kind)
    if basis is not None:
        return next((s for s in got if s.get("basis") == basis), None)
    order = {"standalone": 0, "": 1, "consolidated": 2}
    return min(got, key=lambda s: order.get(s.get("basis") or "", 3)) if got else None


def text_of(sec: dict | None) -> str:
    return "\n".join(t for _, t in (sec or {}).get("parts") or [])


def page_of(sec: dict | None, quote: str) -> int | None:
    """The page a quote stands on word for word in the section (the quote check's own rule, kpi_collect.locate), or None. A quote that runs
    over a page break is on the page it starts on."""
    from ....intel import kpi_collect
    parts = (sec or {}).get("parts") or []
    for k, (page, text) in enumerate(parts):
        if kpi_collect.locate(quote, text):
            return page
        if k + 1 < len(parts):
            joined = text + "\n" + parts[k + 1][1]
            at = kpi_collect.locate(quote, joined)
            if at and at[0] < len(text):
                return page
    return None
