"""feat207ask: ask the deck (app/ask_deck.py). The answer comes only from the page's own DocSpec, every sentence cited to a section with
its period; a figure the lines sent never print is left out (the number check); buy/sell/target/"should I" questions get one fixed line
and no AI call; the feature is OFF until the owner turns it on; each plan has a daily number of questions and the site one more, both
counted on the server; Admin shows the use. The AI is always faked here: no paid call is ever made."""
import json

import pytest

from app import main  # noqa: F401,I001  (first: the app wires the modules)
from app import ask_deck as A
from app import db
from app.theme_engine.contracts import to_json
from tests import world as W
from tests.fake_db import headers


def _company_spec() -> dict:
    from app.company_engine.docs import web
    from tests.company_engine import fake_company2 as F2
    return to_json(web.both(F2.cement_full())["company_web"])


def _theme_spec() -> dict:
    from app.theme_engine import serve_web
    from tests.theme_engine import r2b_fixtures as F
    base, _ = F.golden("cement")
    return serve_web._json(serve_web.doc_builders({}, None)["web"](base))


@pytest.fixture(scope="module")
def company_spec():
    return _company_spec()


@pytest.fixture(scope="module")
def theme_spec():
    return _theme_spec()


class FakeAI:
    """The AI's stand-in: answers from the lines it is sent, with what the test asks for (`reply` builds the reply from the lines)."""

    def __init__(self, reply=None, fail=None):
        self.calls: list[tuple[str, str]] = []
        self.reply, self.fail = reply, fail

    def __call__(self, system, text, max_tokens):
        self.calls.append((system, text))
        if self.fail:
            raise self.fail
        lines = [ln for ln in text.splitlines() if ln.startswith("F")]
        return self.reply(lines) if self.reply else first_line_answer(lines)


def first_line_answer(lines: list[str]) -> dict:
    """A grounded answer: the first line with a figure, quoted, citing it."""
    ln = next((x for x in lines if any(ch.isdigit() for ch in x.split("]", 1)[1])), lines[0])
    fid, body = ln.split(" ", 1)[0], ln.split("] ", 1)[1]
    return {"answerable": True, "sentences": [{"text": f"The analysis shows {body}.", "facts": [fid]}]}


# ---------- the page as lines ----------
def test_every_section_and_every_printed_figure_of_a_company_page_is_in_its_lines(company_spec):
    facts, sections = A.facts_of(company_spec)
    assert [s["title"] for s in sections] == [s["title"] for s in company_spec["sections"]]
    assert {f.sec for f in facts} == {s["n"] for s in sections}
    text = "\n".join(f.text for f in facts)
    have = set(A.numbers(text))
    from app.theme_engine.contracts import DocSpec
    from app.theme_engine.docs.spec import printed
    missing = [t for _, t, r, _ in printed(DocSpec.model_validate(company_spec)) if r and not r.startswith("name:")
               and any(n not in have for n in A.numbers(t))]
    assert not missing, missing[:10]                     # every figure the page prints can be quoted (and so passes the number check)
    assert all(len(f.text) <= A.FACT_CHARS for f in facts)
    cover = facts[0]
    assert cover.section == sections[0]["title"] and "₹23,579 cr" in cover.text and cover.period(company_spec["header"]) == "Mar 2026"
    assert cover.source() == "annual statements"


def test_a_theme_page_reads_into_lines_too_with_its_dates(theme_spec):
    facts, sections = A.facts_of(theme_spec)
    assert len(sections) == len(theme_spec["sections"]) and len(facts) > 100
    hl = next(f for f in facts if f.text.startswith("In Pan-India integrated producers, UltraTech Cement leads"))
    assert "56.5%" in hl.text and hl.period(theme_spec["header"]).startswith("filed figures to ")
    row = next(f for f in facts if f.text.startswith("Its companies: UltraTech Cement"))
    p = row.period(theme_spec["header"])
    assert "filed figures to" in p and "the close of" in p        # revenue as filed, the market value at a close


def test_only_the_sections_a_question_is_about_are_sent_and_they_stay_small(company_spec, theme_spec):
    facts, sections = A.facts_of(company_spec)
    for q, want in (("How much debt does it have?", "Balance sheet"), ("Who owns the shares?", "Who owns it"),
                    ("What was the EBITDA margin in Mar 2026?", "Margins and returns"), ("What does the company sell?", "The business and how it earns"),
                    ("What were sales in the latest quarter?", "The quarters")):
        got = A.pick(facts, sections, q)
        assert want in {f.section for f in got}, q
        assert len({f.sec for f in got}) <= A.MAX_SECTIONS and len(got) <= A.MAX_FACTS and sum(len(f.text) for f in got) <= A.MAX_CHARS + 200
    tf, ts = A.facts_of(theme_spec)
    assert "Balance sheets" in {f.section for f in A.pick(tf, ts, "How much debt do these companies carry?")}
    # nothing matches: the page's first two sections, so the AI can say the page does not hold it
    assert {f.sec for f in A.pick(facts, sections, "zzz qqq")} == {1, 2}


# ---------- the number check and the refusal ----------
def test_numbers_are_read_as_printed_and_a_number_not_in_the_lines_is_found():
    assert A.numbers("₹23,579 cr in Mar 2026, +10.0%, −3.8%, Q1 FY26, CET1 16.2%, 0.30x, 1,000.00") == \
        ["23579", "2026", "10", "3.8", "16.2", "0.3", "1000"]
    ctx = "Sales ₹23,579 cr in Mar 2026; margin −3.8%; EV/EBITDA 21.3x"
    assert A.ungrounded("Sales were ₹23,579 cr in Mar 2026 and the margin −3.8%.", ctx) == []
    assert A.ungrounded("EV/EBITDA was 21.30x in Q1.", ctx) == []               # the same figure written with a zero more; Q1 is a word
    assert A.ungrounded("Sales grew 12% a year to ₹23,580 cr.", ctx) == ["12", "23580"]


@pytest.mark.parametrize("q", ["Should I buy this stock?", "Is it a good buy?", "What is the target price?", "Will the stock go up?",
                               "Is it undervalued?", "Buy or sell?", "What is the fair value?", "When to sell?", "Would you buy it?",
                               "Do you think it will rise?", "What could the price hit?", "Can I add more?", "Give me a price target",
                               "Is this a multibagger?", "Should we hold?"])
def test_advice_questions_are_refused(q):
    assert A.asks_for_advice(q)


@pytest.mark.parametrize("q", ["What does the company sell?", "How did sales grow?", "What was the promoter holding in Sep 2026?",
                               "Who is buying and selling shares?", "How much did insiders sell?", "What are the risks?",
                               "Can you summarise the quarters?", "What did management promise?", "How did it move on results days?",
                               "Would the margin improve?"])
def test_questions_about_the_page_are_not_refused(q):
    assert not A.asks_for_advice(q)


def test_the_reply_keeps_only_cited_grounded_sentences_that_give_no_advice(company_spec):
    facts, sections = A.facts_of(company_spec)
    chosen = A.pick(facts, sections, "What were sales and profit in Mar 2026?")
    f1 = next(f for f in chosen if "₹23,579 cr" in f.text)
    raw = {"answerable": True, "sentences": [
        {"text": "Sales were ₹23,579 cr in the year to Mar 2026 [F%d]." % f1.n, "facts": [f"F{f1.n}"]},
        {"text": "Sales were ₹30,000 cr in the year to Mar 2026.", "facts": [f"F{f1.n}"]},     # a figure no line prints
        {"text": "Sales will reach ₹23,579 cr again next year.", "facts": [f"F{f1.n}"]},      # a forecast reads as advice
        {"text": "Acme Cement is a strong buy.", "facts": [f"F{f1.n}"]},                       # advice
        {"text": "Margins are the best in the industry.", "facts": ["F99999"]},                 # names no line it was given
        {"text": "Profit was ₹3,006 cr.", "facts": []},                                         # names none
    ]}
    got = A.check(raw, chosen, company_spec["header"])
    assert got["answerable"] and [s["text"] for s in got["sentences"]] == ["Sales were ₹23,579 cr in the year to Mar 2026."]
    assert got["sentences"][0]["cites"] == [1]
    c = got["citations"][0]
    assert c["section"] == f1.section and c["section_id"] == f1.section_id and c["period"] == "Mar 2026" and c["source"] == "annual statements"
    assert got["left_out"] == {"figures": 1, "advice": 2, "uncited": 2}
    assert A.note_of(got["left_out"]).startswith("Left out of this answer: 1 sentence with a figure the analysis doesn't print")
    # nothing left, or the AI says the lines can't answer: not answerable
    assert A.check({"answerable": True, "sentences": raw["sentences"][1:]}, chosen, {})["answerable"] is False
    assert A.check({"answerable": False, "sentences": raw["sentences"][:1]}, chosen, {})["answerable"] is False
    assert A.check("not json", chosen, {})["answerable"] is False


def test_a_judging_word_or_a_claim_from_nowhere_is_left_out_and_a_paraphrase_is_kept(company_spec):
    facts, sections = A.facts_of(company_spec)
    chosen = A.pick(facts, sections, "Who owns the shares and how much debt is there?")
    own = next(f for f in chosen if f.text.startswith("Promoters held"))
    debt = next(f for f in chosen if "Borrowings were" in f.text)
    raw = {"answerable": True, "sentences": [
        {"text": "Promoters owned 60.0% of the shares in Sep 2026.", "facts": [f"F{own.n}"]},                    # the line in other words
        {"text": "Borrowings were ₹7,074 cr, a healthy level.", "facts": [f"F{debt.n}"]},                       # a judgement the line never makes
        {"text": "The company plans to double its kiln capacity with new plants in Rajasthan.", "facts": [f"F{debt.n}"]},  # not in the line
    ]}
    got = A.check(raw, chosen, company_spec["header"])
    assert [s["text"] for s in got["sentences"]] == ["Promoters owned 60.0% of the shares in Sep 2026."]
    assert got["left_out"] == {"figures": 0, "advice": 1, "uncited": 1}
    assert A.judges("Sales were strong.", "Sales were ₹10 cr") and not A.judges("Demand stayed strong, the company says.", "Demand stayed strong")
    assert A.tied("Promoters owned 60.0% of the shares.", "Who owns the shares, by quarter: Sep 2026: Promoters 60.0%")
    assert not A.tied("Management expects exports to triple.", "Who owns the shares, by quarter: Sep 2026: Promoters 60.0%")


def test_the_prompt_holds_the_lines_and_the_question_and_only_those(company_spec, monkeypatch):
    ai = FakeAI()
    monkeypatch.setattr(A, "ASK", ai)
    got = A.answer(company_spec, "company", "How much debt does it have?")
    system, text = ai.calls[0]
    assert system == A.SYSTEM and "ONLY the" in system and "never say whether to buy" in system
    assert "whole sentences in plain English" in system and "never a line pasted as it is" in system
    assert text.startswith("Document: Acme Cement Ltd (a company's analysis), figures to 31 Mar 2026, prices to the close of 15 Dec 2026.")
    assert text.endswith("Question: How much debt does it have?") and "[section " in text and "§" not in text and len(text) < A.MAX_CHARS + 3000
    assert got["answerable"] and got["citations"] and got["micros"] == 0


# ---------- the routes ----------
@pytest.fixture
def w(monkeypatch, company_spec, theme_spec):
    world = W.build(monkeypatch)
    A.forget()
    ai = FakeAI()
    monkeypatch.setattr(A, "ASK", ai)
    monkeypatch.setattr(A, "PAGES", {"company": lambda p, r, s: (company_spec, s.upper()), "theme": lambda p, r, s: (theme_spec, s)})
    world["ai"] = ai
    yield world
    world["close"]()
    A.forget()


def ask(c, token, question="How much debt does it have?", kind="company", subject="ACME"):
    return c.post("/ask-deck", json={"kind": kind, "region": "IN", "subject": subject, "question": question}, headers=headers(token))


def turn_on(c, **kw):
    r = c.put("/admin/ask-deck", json={"on": True, **kw}, headers=headers("admin-token"))
    assert r.status_code == 200, r.text
    return r.json()


def test_it_is_on_until_switched_off_and_only_the_owner_can(w):
    # (changed on purpose, 23 Dec: the owner turned it on) never saved, it is on; switched off in Admin, it stays off
    c = w["client"]
    assert A.settings() == {"on": True, "caps": {"free": 2, "basic": 15, "pro": 40}, "global": 500}
    assert c.get("/ask-deck/status", headers=headers("pro-token")).json()["on"] is True
    c.put("/admin/ask-deck", json={"on": False}, headers=headers("admin-token"))
    st = c.get("/ask-deck/status", headers=headers("pro-token")).json()
    assert st["on"] is False and st["limit"] == 40
    r = ask(c, "pro-token")
    assert r.status_code == 409 and r.json()["detail"]["code"] == "ask_off" and not w["ai"].calls
    assert c.put("/admin/ask-deck", json={"on": True}, headers=headers("pro-token")).status_code == 403
    assert c.get("/admin/ask-deck", headers=headers("basic-token")).status_code == 403
    v = turn_on(c)
    assert v["settings"]["on"] is True and v["limits"] == {"per_account": 200, "global": 3000}
    r = ask(c, "pro-token")
    assert r.status_code == 200 and r.json()["status"] == "answered" and len(w["ai"].calls) == 1
    # off again: nothing more is asked
    c.put("/admin/ask-deck", json={"on": False}, headers=headers("admin-token"))
    assert ask(c, "pro-token").status_code == 409 and len(w["ai"].calls) == 1


def test_an_answer_is_cited_and_counted_once(w):
    c = w["client"]
    turn_on(c)
    r = ask(c, "basic-token", "What were sales in Mar 2026?")
    b = r.json()
    assert r.status_code == 200 and b["status"] == "answered" and b["sentences"] and b["sentences"][0]["cites"] == [1]
    assert b["citations"][0]["section"] and b["citations"][0]["period"] and b["citations"][0]["source"]
    assert b["used"] == 1 and b["limit"] == 15 and b["left"] == 14 and b["note"] == ""
    assert db.count_usage("u-basic", A.KIND, A.day_start()) == 1


def test_advice_questions_get_the_fixed_line_with_no_ai_call_and_nothing_counted(w):
    c = w["client"]
    turn_on(c)
    r = ask(c, "pro-token", "Should I buy Acme Cement now?")
    assert r.status_code == 200 and r.json()["status"] == "refused" and r.json()["message"] == A.REFUSAL and r.json()["sentences"] == []
    assert not w["ai"].calls and db.count_usage("u-pro", A.KIND, A.day_start()) == 0
    assert c.get("/admin/ask-deck", headers=headers("admin-token")).json()["today"]["refused"] == 1


def test_each_plan_has_its_daily_number_and_free_can_be_given_none(w):
    c = w["client"]
    turn_on(c, caps={"free": 1, "basic": 2})
    assert ask(c, "free-token").status_code == 200
    r = ask(c, "free-token")
    assert r.status_code == 429 and r.json()["detail"]["code"] == "ask_daily_limit" and "Basic gives 2 a day" in r.json()["detail"]["message"]
    assert len(w["ai"].calls) == 1
    for _ in range(2):
        assert ask(c, "basic-token").status_code == 200
    assert ask(c, "basic-token").status_code == 429
    st = c.get("/ask-deck/status", headers=headers("basic-token")).json()
    assert st == {"on": True, "limit": 2, "used": 2, "left": 0, "plan": "basic"}
    # Free given none: an upgrade, before anything is read or asked
    turn_on(c, caps={"free": 0})
    r = ask(c, "free-token")
    assert r.status_code == 402 and r.json()["detail"]["code"] == "ask_plan" and "Basic plan" in r.json()["detail"]["message"]
    # caps are kept within their ceilings
    assert c.put("/admin/ask-deck", json={"caps": {"pro": 500}}, headers=headers("admin-token")).status_code == 400
    assert c.put("/admin/ask-deck", json={"global_cap": 99999}, headers=headers("admin-token")).status_code == 422
    assert c.put("/admin/ask-deck", json={"caps": {"gold": 5}}, headers=headers("admin-token")).status_code == 400


def test_the_sites_daily_number_stops_everyone_admins_included(w):
    c = w["client"]
    turn_on(c, global_cap=2)
    assert ask(c, "pro-token").status_code == 200
    assert ask(c, "admin-token").status_code == 200            # the owner has no cap of their own but counts in the site's
    for tok in ("basic-token", "admin-token"):
        r = ask(c, tok)
        assert r.status_code == 429 and r.json()["detail"]["code"] == "ask_site_limit"
    assert len(w["ai"].calls) == 2
    assert c.get("/ask-deck/status", headers=headers("admin-token")).json()["limit"] is None


def test_a_made_up_figure_is_left_out_and_said_and_nothing_left_is_unanswerable(w):
    c = w["client"]
    turn_on(c)

    def invent(lines):
        good = first_line_answer(lines)["sentences"]
        return {"answerable": True, "sentences": good + [{"text": "Debt will fall to ₹1,234 cr by 2030.", "facts": [lines[0].split(" ")[0]]}]}
    w["ai"].reply = invent
    b = ask(c, "pro-token").json()
    assert b["status"] == "answered" and len(b["sentences"]) == 1 and "1,234" not in json.dumps(b["sentences"])
    assert b["note"] == "Left out of this answer: 1 sentence with a figure the analysis doesn't print."
    w["ai"].reply = lambda lines: {"answerable": True, "sentences": [{"text": "Profit was ₹9,999,999 cr.", "facts": [lines[0].split(" ")[0]]}]}
    b = ask(c, "pro-token").json()
    assert b["status"] == "unanswerable" and b["message"] == A.UNANSWERABLE and b["sentences"] == [] and b["used"] == 2
    w["ai"].reply = lambda lines: {"answerable": False, "sentences": []}
    assert ask(c, "pro-token", "What is the chairman's name?").json()["status"] == "unanswerable"
    v = c.get("/admin/ask-deck", headers=headers("admin-token")).json()
    assert v["today"]["questions"] == 3 and v["today"]["answered"] == 1 and v["today"]["unanswerable"] == 2
    assert v["today"]["left_figures"] == 2 and v["today"]["by_plan"] == {"pro": 3} and v["site_today"] == 3
    assert [x["status"] for x in v["recent"]] == ["unanswerable", "unanswerable", "answered"] and v["recent"][0]["q"] == "What is the chairman's name?"
    assert v["days"][0]["day"] == v["day"] and "recent" not in v["days"][0]


def test_an_ai_failure_uses_no_question(w):
    from app.ai_reply import AIBusy, AIError
    c = w["client"]
    turn_on(c)
    for e, code in ((AIBusy(), "ai_busy"), (AIError(), "ai_failed")):
        w["ai"].fail = e
        r = ask(c, "pro-token")
        assert r.status_code == 503 and r.json()["detail"]["code"] == code
    assert db.count_usage("u-pro", A.KIND, A.day_start()) == 0 and A._site_held["n"] == 0


def test_a_theme_page_is_asked_the_same_way(w):
    c = w["client"]
    turn_on(c)
    r = ask(c, "free-token", "Which part has the widest EBITDA margin?", kind="theme", subject="Cement")
    b = r.json()
    assert r.status_code == 200 and b["status"] == "answered" and b["citations"][0]["section_id"]
    assert "an industry theme's analysis" in w["ai"].calls[0][1]


# ---------- who may ask about which page ----------
def test_a_company_page_follows_the_decks_plan_rule_and_its_months_mark(w, monkeypatch, company_spec):
    from app.company_engine import serve as company_serve
    c = w["client"]
    turn_on(c)
    monkeypatch.setattr(A, "PAGES", {**A.PAGES, "company": A.company_page})
    monkeypatch.setattr(company_serve, "v2_web", lambda *a, **k: {"engine_mode": "v2", "docspec_web": company_spec})
    # Free makes no company deck: an upgrade, nothing asked
    r = ask(c, "free-token", subject="TCS")
    assert r.status_code == 402 and r.json()["detail"]["code"] == "ask_plan" and not w["ai"].calls
    # Basic before opening this month's analysis of the company: open it first (nothing counted)
    r = ask(c, "basic-token", subject="TCS")
    assert r.status_code == 409 and r.json()["detail"]["code"] == "ask_open_first"
    db.add_usage("u-basic", "deck:IN:TCS")                   # the reader opened it (GET /research/deep/TCS/web?open=1 counts this)
    assert ask(c, "basic-token", subject="TCS").status_code == 200
    # Pro (no monthly cap on decks) asks at once
    assert ask(c, "pro-token", subject="TCS").status_code == 200
    # nothing stored for the company: not ready, nothing counted
    monkeypatch.setattr(company_serve, "v2_web", lambda *a, **k: {"engine_mode": "v2", "engine_web_fallback": "not_stored"})
    r = ask(c, "pro-token", subject="INFY")
    assert r.status_code == 409 and r.json()["detail"]["code"] == "ask_not_ready"
    assert db.count_usage("u-pro", A.KIND, A.day_start()) == 1


def test_a_theme_not_in_the_library_is_never_mapped_for_a_question(w, monkeypatch):
    from app.intel import theme_routes
    c = w["client"]
    turn_on(c)
    monkeypatch.setattr(A, "PAGES", {**A.PAGES, "theme": A.theme_page})
    monkeypatch.setattr(theme_routes, "theme_dive", lambda *a, **k: pytest.fail("a theme not in the library was opened"))
    r = ask(c, "pro-token", "What is the margin?", kind="theme", subject="Underwater basket weaving")
    assert r.status_code == 409 and r.json()["detail"]["code"] == "ask_not_ready" and not w["ai"].calls


def test_the_settings_row_is_read_safely_and_the_days_are_bounded(w):
    db.set_setting(A.ASK_ROW, "{not json")
    assert A.settings()["on"] is False
    db.set_setting(A.ASK_ROW, json.dumps({"on": True, "caps": {"free": -5, "pro": 10 ** 6}, "global": "x"}))
    assert A.settings() == {"on": True, "caps": {"free": 0, "basic": 15, "pro": 200}, "global": 500}
    db.set_setting(A.DAYS_ROW, json.dumps({f"2026-10-{d:02d}": {"questions": 1} for d in range(1, 29)}))
    A._record("pro", "answered", "company", "ACME", "q")
    assert len(A.days()) == A.DAYS_KEPT and A.day_key() in A.days()


def test_a_figure_must_be_in_the_line_its_sentence_cites():
    """A figure of another line, right in itself, would be shown under a source that never prints it."""
    ctx = "Promoters held 39.1% in Sep 2026\nPublic held 24.9% in Sep 2026\nSales in Mar 2026"
    assert A.ungrounded("Promoters held 24.9% in Sep 2026.", ctx, "Promoters held 39.1% in Sep 2026") == ["24.9"]
    assert A.ungrounded("Promoters held 39.1% in Sep 2026.", ctx, "Promoters held 39.1%") == []           # a year may be any line's


# ---------- R211: part of an answer, and the closest section ----------
def test_what_the_page_does_not_hold_is_said_beside_what_it_does_and_kept_plain(company_spec):
    m = lambda t: A.missing_of({"missing": t})                                                            # noqa: E731
    assert m("The analysis doesn't split debt into working-capital loans and other loans") == \
        "The analysis doesn't split debt into working-capital loans and other loans."
    assert m("It has only 3 of them") == "" and m("Debt is high") == "" and m(None) == "" and m("The debt isn't healthy at all") == ""
    assert m("The analysis doesn't say, but you should buy it") == "" and A.missing_of("not json") == ""
    assert "that IS an answer" in A.SYSTEM and '"missing"' in A.SYSTEM


def test_with_no_answer_the_closest_section_is_named_never_one_off_the_subject():
    F = A.Fact
    facts = [F(1, 1, "cover", "Automotive", "187 companies counted, with revenue of ₹15.72 lakh cr", ["theme:n"]),
             F(2, 2, "balance", "Balance sheets", "26 companies owe more than their equity; median debt to equity 0.3x", ["theme:de"]),
             F(3, 3, "price", "Prices", "The median company is up 12% in a year", ["px:x"]),
             F(4, 4, "appendix", "Appendix", "Debt: borrowings, as filed", ["theme:x"])]
    secs = [{"n": f.sec, "id": f.section_id, "title": f.section} for f in facts]
    got = A.nearest(facts, secs, "what the average amt od debt these companies carry for their working capital requirements")
    assert got == {"section_id": "balance", "section": "Balance sheets", "line": facts[1].text}
    assert A.nearest(facts, secs, "What is the chairman's name?") is None and A.nearest([], [], "debt") is None
