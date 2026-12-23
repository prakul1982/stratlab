"""feat207ask: the fake world's AI for "Ask this analysis" (app/ask_deck.py): no model is asked. It reads the numbered lines it is sent
and answers with the line that shares most words with the question (and prints a figure), quoted as the line prints it and cited to it;
a question none of the lines shares a word with ("the chairman's name") gets "the analysis can't answer that". So the browser tests see a
grounded, cited answer, the number check passes it, and nothing is ever paid for."""
import re

_STOP = {"what", "was", "were", "the", "of", "in", "a", "an", "is", "are", "how", "much", "many", "did", "does", "do", "it", "its", "to",
         "and", "for", "on", "this", "that", "which", "who", "has", "have", "had", "by"}


def _words(t: str) -> set[str]:
    return {w.rstrip("s") for w in re.findall(r"[a-z0-9/]+", t.lower()) if w not in _STOP and len(w) > 2}


def answer(system: str, text: str, max_tokens: int = 900) -> dict:
    q = text.rsplit("Question:", 1)[-1]
    want = _words(q)
    best, score = None, 0
    for ln in text.splitlines():
        if not re.match(r"^F\d+ \[", ln):
            continue
        body = ln.split("] ", 1)[1] if "] " in ln else ln
        if not re.search(r"\d", body):
            continue
        s = len(want & _words(body))
        if s > score:
            best, score = ln, s
    if best is None:
        return {"answerable": False, "sentences": []}
    fid, body = best.split(" ", 1)[0], best.split("] ", 1)[1]
    return {"answerable": True, "sentences": [{"text": f"The analysis shows {body.rstrip('.')}.", "facts": [fid]}]}
