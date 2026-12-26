"""The AI layer every feature uses: ask a question, get a checked JSON answer from whichever free model can give one.

How a request is answered:
1. The same question for the same job within a few hours is answered from the cache (no quota spent).
2. The models to ask come from measurement (ai_rank.py), best first for this kind of job: quick jobs (the idea
   builder, the ask bar) favour fast models; research reads and long documents favour strong ones, and skip models
   whose context window the document wouldn't fit.
3. Each reply is checked: not empty, not cut off, and holding a JSON object. A bad reply moves straight on to the
   next model; a provider that's down, out of quota or has a bad key is skipped for the rest of the request (and
   for as long as its rate limit lasts).
4. The whole request has a time budget per job, so nobody waits more than about BUDGET seconds.

Providers and models are described in ai_catalog.py, requests are sent by ai_clients.py. Error texts never name a
provider (users may see them); the details are on the Admin page."""
import contextlib
import contextvars
import hashlib
import json
import re
import threading
import time
from collections import OrderedDict

from .ai_catalog import PROVIDERS, TASK_LABELS, TASKS, configured, missing, model_setting, thinks
from .ai_clients import CallError
from .connect.redact import redact_ids
from .ai_reply import (AIBusy, AIConfig, AIError, BadReply, RateLimited, check, extract_json, salvage_items)  # noqa: F401
from .ai_reply import answer as _message_answer
from . import ai_rank as R
from . import ai_spend
from .ai_rank import _status, status  # noqa: F401  (status: the provider state other modules read)
from .config import settings

LABELS = {n: p.label for n, p in PROVIDERS.items()}
DEFAULT_ORDER = sorted(PROVIDERS, key=lambda n: PROVIDERS[n].prior[0])

BUDGET = {"quick": 30.0, "research": 60.0, "long": 120.0}       # seconds a whole request may take, at most
PER_CALL = {"quick": 18.0, "research": 40.0, "long": 80.0}      # seconds one model may take
MAX_TRIES = 8                                                   # models asked per request, at most
WAIT_FOR_COOLDOWN = 10.0        # when every model is briefly rate limited, wait this long at most for the first
# The key is the whole question (job, instructions, facts, reply size), so an answer kept longer is still the answer
# to exactly those facts; research reads were kept only an hour, now as long as long documents (4 Nov: every repeat
# answered here is a Claude request not paid for)
CACHE_TTL = {"quick": 6 * 3600, "research": 12 * 3600, "long": 24 * 3600}
CACHE_MAX = 400


def _answer(choice: dict) -> str:
    """The answer text in an OpenAI-style choice (kept for callers of the old helper)."""
    return _message_answer((choice or {}).get("message") or {})


# ---------- the answer cache ----------
class AnswerCache:
    """Identical questions for the same job, answered once per TTL. Only checked answers are kept."""

    def __init__(self, max_items: int = CACHE_MAX):
        self.max, self.items, self.hits, self.misses = max_items, OrderedDict(), 0, 0
        self.lock = threading.Lock()

    @staticmethod
    def key(task: str, system: str, text: str, max_tokens: int, want_json: bool) -> str:
        raw = json.dumps([task, system, text, max_tokens, want_json], ensure_ascii=False)
        return hashlib.sha256(raw.encode()).hexdigest()

    def get(self, key: str) -> str | None:
        with self.lock:
            hit = self.items.get(key)
            if hit and hit[0] > time.time():
                self.items.move_to_end(key)
                self.hits += 1
                return hit[1]
            self.items.pop(key, None)
            self.misses += 1
            return None

    def set(self, key: str, value: str, ttl: float):
        with self.lock:
            self.items[key] = (time.time() + ttl, value)
            self.items.move_to_end(key)
            while len(self.items) > self.max:
                self.items.popitem(last=False)

    def clear(self):
        with self.lock:
            self.items.clear()
            self.hits = self.misses = 0


cache = AnswerCache()
last_failure: dict = {}


def reset():
    """Forget everything learnt and cached (tests)."""
    _status.clear()
    cache.clear()
    last_failure.clear()
    ai_spend.reset()


# ---------- which providers ----------
def _names(task: str) -> tuple[list[str], bool]:
    """Providers with a key for this job, and whether their order is fixed by a setting. AI_PROVIDERS (and
    AI_PROVIDERS_RESEARCH for research and long reads) can name an order; "auto" lets measurement decide."""
    raw = (settings.AI_PROVIDERS or "auto").strip().lower()
    if task in ("research", "long"):
        own = (getattr(settings, "AI_PROVIDERS_RESEARCH", "") or "auto").strip().lower()
        raw = own if own != "auto" else raw
    if raw == "auto":
        names, fixed = list(PROVIDERS), False
    else:
        names, fixed = [n.strip() for n in raw.split(",") if n.strip() in PROVIDERS], True
    return [n for n in names if configured(n)], fixed


def plan(task: str = "quick", need_tokens: int = 0, bulk: bool | None = None) -> list[tuple[str, str]]:
    """(provider, model) in the order a request for this job would ask them right now. `bulk` (default: inside a
    bulk() block) is a background job: Claude Haiku only, never Sonnet."""
    names, fixed = _names(task)
    only_ = _only.get()
    if only_:
        names = [n for n in names if n == only_]        # fill107: the owner's "Fill the site" run asks Claude alone
    bulk = _bulk.get() if bulk is None else bulk
    pairs = R.route(task, names, need_tokens, fixed, bulk)
    if fixed:
        return pairs                                    # AI_PROVIDERS names the order by hand: Claude goes where it says
    if (getattr(settings, "AI_PROVIDER", "") or "").lower() == "anthropic":   # older setting: Claude first for every job
        return [x for x in pairs if x[0] == "anthropic"] + [x for x in pairs if x[0] != "anthropic"]
    return claude_place(task, pairs, bulk)


def claude_place(task: str, pairs: list[tuple[str, str]], bulk: bool = False) -> list[tuple[str, str]]:
    """Where Claude goes in a job's chain (owner, 4 Nov: spend the monthly credit where quality shows). Research reads
    and long documents: Claude first (its models come from this month's spend, ai_spend), the free models after it as
    the fallback. Quick jobs: the reliable free providers named in AI_QUICK_BEFORE_CLAUDE (Groq) first, then Claude
    Haiku, then the other free ones. A Claude model paused right now (rate limited, out of budget) stays where the
    measured order put it: at the end."""
    now = time.time()
    claude = [x for x in pairs if x[0] == "anthropic" and R.ready(x[0], x[1], now) == 0]
    if not claude:
        return pairs
    # in the spend's order (Sonnet, then Haiku), not by measured score: Haiku's quick answers mustn't put it ahead of
    # Sonnet for a research read
    tier = R.models_for("anthropic", task, bulk)
    claude.sort(key=lambda x: tier.index(x[1]) if x[1] in tier else len(tier))
    rest = [x for x in pairs if x not in claude]
    if task != "quick":
        return claude + rest
    first = {n.strip().lower() for n in (getattr(settings, "AI_QUICK_BEFORE_CLAUDE", "groq") or "").split(",") if n.strip()}
    before = [x for x in rest if x[0] in first and R.ready(x[0], x[1], now) == 0]
    return before + claude + [x for x in rest if x not in before]


def order(kind: str = "quick") -> list[str]:
    """Providers in the order a request for this job asks them first."""
    task = kind if kind in TASKS else "quick"
    return list(dict.fromkeys(n for n, _ in plan(task)))


# ---------- asking ----------
def _override(fn, name: str, system: str, text: str, max_tokens: int, want_json: bool) -> str:
    """A provider replaced by a plain function (the tests do this): same checks and bookkeeping."""
    t0 = time.time()
    try:
        out = fn(system, text, max_tokens=max_tokens)
        out = check(out, None, want_json)
    except RateLimited as e:
        err = CallError("rate", e.detail, wait=e.wait, scope="provider")
    except AIConfig as e:
        err = CallError("auth", e.detail, scope="provider")
    except AIBusy as e:
        err = CallError("rate", e.detail, scope="provider")
    except AIError as e:
        err = CallError("model", e.detail)
    except BadReply as e:
        R.record_fail(name, "default", e)
        raise
    else:
        R.record_ok(name, "default", (time.time() - t0) * 1000)
        return out
    R.record_fail(name, "default", err)
    raise err


_asking_again: contextvars.ContextVar[bool] = contextvars.ContextVar("asking_again", default=False)


_from_cache: contextvars.ContextVar[bool] = contextvars.ContextVar("answer_from_cache", default=False)
_bulk: contextvars.ContextVar[bool] = contextvars.ContextVar("ai_bulk", default=False)


_only: contextvars.ContextVar[str] = contextvars.ContextVar("ai_only", default="")


@contextlib.contextmanager
def only(provider: str):
    """Inside the block every complete() asks this one provider and no other (fill107: the owner's one-time "Fill the site" run spends
    Claude's monthly credit, never the free providers' quota that people's own requests fall back on). Outside it nothing changes: the
    routing and its fallback order are the same for everyone else."""
    tok = _only.set(provider)
    try:
        yield
    finally:
        _only.reset(tok)


@contextlib.contextmanager
def bulk():
    """Inside the block every complete() is a background or batch job (the daily filing reader, the IPO catch-up): it
    asks Claude Haiku 5.5 only, never Sonnet, so this month's Sonnet share goes to the reads a person is waiting for
    (owner, 4 Nov). A user's own request for the same read keeps Sonnet first."""
    tok = _bulk.set(True)
    try:
        yield
    finally:
        _bulk.reset(tok)


def last_from_cache() -> bool:
    """Whether the latest complete() call in this request was answered from the answer cache (no model was asked)."""
    return _from_cache.get()


@contextlib.contextmanager
def ask_again():
    """Inside the block complete() skips its answer cache: a "Refresh" asks the provider again."""
    tok = _asking_again.set(True)
    try:
        yield
    finally:
        _asking_again.reset(tok)


def complete(system: str, text: str, gemini=None, anthropic=None, transport=None, max_tokens: int = 1500,
             kind: str = "quick", want_json: bool = True, use_cache: bool = True, bulk: bool | None = None) -> str:
    """Ask the best available models in turn and return the first checked reply (a JSON object, unless
    want_json=False). `kind` is the job: "quick", "research" or "long". `gemini`/`anthropic` replace those
    providers with a plain function (tests); the app's own wrappers are marked `_builtin` and ignored. Every reply goes
    through ai_text.clean_reply: no sentence about the prompt ("given in the FACTS") reaches a page (LIVE5-005)."""
    from .ai_text import clean_reply
    return clean_reply(_complete(system, text, gemini, anthropic, transport, max_tokens, kind, want_json, use_cache, bulk))


def _complete(system: str, text: str, gemini=None, anthropic=None, transport=None, max_tokens: int = 1500,
              kind: str = "quick", want_json: bool = True, use_cache: bool = True, bulk: bool | None = None) -> str:
    task = kind if kind in TASKS else "quick"
    names, _ = _names(task)
    if not names:
        raise AIConfig("The AI isn't set up on the server yet.",
                       detail="No AI provider has a key. Add a free one such as GROQ_API_KEY or GEMINI_API_KEY in Railway → Variables.")
    key = AnswerCache.key(task, system, text, max_tokens, want_json)
    use_cache = use_cache and not _asking_again.get()
    _from_cache.set(False)
    if use_cache:
        hit = cache.get(key)
        if hit is not None:
            _from_cache.set(True)
            return hit
    overrides = {n: f for n, f in (("gemini", gemini), ("anthropic", anthropic)) if callable(f) and not getattr(f, "_builtin", False)}
    need = int((len(system) + len(text)) / 3.5) + max_tokens
    pairs, seen = [], set()
    for name, model in plan(task, need, bulk):
        if name in overrides:
            if name in seen:
                continue
            seen.add(name)
            model = "default"
        pairs.append((name, model))
    if not pairs:
        raise AIBusy(detail="No AI model in use can take a document this long.")
    deadline = time.time() + BUDGET[task]
    errors, tries, gone, failed = [], 0, {}, set()
    for attempt in (0, 1):
        cooling, skip = [], set()
        for name, model in pairs:
            now = time.time()
            if name in skip or (name, model) in failed or tries >= MAX_TRIES or deadline - now < 2:
                continue
            wait = R.ready(name, model, now)
            if wait > 0:
                cooling.append(wait)
                if attempt == 0:
                    errors.append(f"{LABELS[name]} · {model}: waiting {wait:.0f}s ({R.status(name).cool_reason or R.stats(name, model).open_reason or 'rate limit'})")
                continue
            tries += 1
            try:
                if name in overrides:
                    out = _override(overrides[name], name, system, text, max_tokens, want_json)
                else:
                    out = R.ask_model(name, model, system, text, max_tokens, want_json, min(deadline, now + PER_CALL[task]), transport,
                                      task=task)
            except CallError as e:
                errors.append(f"{LABELS[name]} · {model}: {e.detail}")
                if e.scope == "provider" or e.kind in ("auth", "credit", "transient"):
                    skip.add(name)                      # down, out of quota or slow: its other models would be too
                if e.kind == "rate":
                    left = R.ready(name, model)
                    if left > 0:
                        cooling.append(left)
                else:
                    failed.add((name, model))           # asked once in this request is enough
                gone.setdefault(name, []).append(e.kind in ("model", "forbidden"))
                continue
            except BadReply as e:
                errors.append(f"{LABELS[name]} · {model}: {e.why.replace('_', ' ')} reply")
                failed.add((name, model))
                gone.setdefault(name, []).append(True)
                continue
            if use_cache:
                cache.set(key, out, CACHE_TTL[task])
            return out
        # every model failed: if one is only briefly rate limited, wait for it once rather than give up
        soonest = min(cooling) if cooling else None
        if attempt == 0 and soonest is not None and soonest <= min(WAIT_FOR_COOLDOWN, deadline - time.time() - 5):
            _sleep(soonest + 0.5)
            continue
        break
    for name, fails in gone.items():                    # every model asked there is gone: measure that provider again
        if fails and all(fails) and len(fails) >= min(len(R.in_use(name)), 2):
            R.heal(name)
    detail = "No AI model could answer. " + " · ".join(dict.fromkeys(errors)) if errors else "Every AI model is cooling down."
    last_failure.update(at=time.time(), task=task, detail=detail[:1500])
    raise AIBusy(detail=detail)


def _sleep(seconds: float):
    time.sleep(seconds)


def ask_provider(name: str, system: str, text: str, max_tokens: int = 1500, transport=None, want_json: bool = True) -> str:
    """One provider only, its models in turn (the app's `_gemini` / `_anthropic` wrappers)."""
    if not configured(name):
        raise AIConfig("The AI isn't set up on the server yet.", detail=f"{PROVIDERS[name].key_env} is missing.")
    last: Exception | None = None
    deadline = time.time() + BUDGET["research"]
    for model in R.in_use(name):
        if R.ready(name, model) > 0:
            continue
        try:
            from .ai_text import clean_reply
            return clean_reply(R.ask_model(name, model, system, text, max_tokens, want_json, deadline, transport))   # LIVE5-005
        except (CallError, BadReply) as e:
            last = e
            if isinstance(e, CallError) and e.scope == "provider":
                break
    raise AIBusy(detail=f"{LABELS[name]}: {getattr(last, 'detail', None) or getattr(last, 'why', 'no model ready')}")


# ---------- the Admin page ----------
def model_name(st, model: str) -> str:
    """The name Admin shows for a model: its own id, or for an id Cloudflare lists as a UUID the usable name it was read
    with (R7M-008); a UUID with no name known is shortened, never shown whole."""
    if not R._UUID.match(model):
        return model
    return (st.aliases or {}).get(model) or f"unnamed model ({model[:8]}…)"


_UUID_IN = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)


def named(st, text):
    """An error text with any model UUID in it given the model's name (or shortened, as model_name does)."""
    if not isinstance(text, str):
        return text
    return redact_ids(_UUID_IN.sub(lambda m: model_name(st, m.group(0)), text))      # then any account id left (R29C-001)


QUOTA_TEXT = "Free quota used up for now; it resets on its own."
TEST_SYSTEM = 'Reply with ONLY this JSON object and nothing else: {"ok": true}'


def test_all(gemini=None, anthropic=None, transport=None) -> list[dict]:
    """Send a tiny request to every provider that has a key, ignoring breakers and cooldowns, and report each
    result. A provider's next model is tried when the first fails, so this shows whether the provider works."""
    overrides = {n: f for n, f in (("gemini", gemini), ("anthropic", anthropic)) if callable(f) and not getattr(f, "_builtin", False)}
    names = [n for n in order() if configured(n)]
    names += [n for n in DEFAULT_ORDER if configured(n) and n not in names]
    out = []
    for name in names:
        t0, error, model, quota = time.time(), None, None, False
        # Claude (paid) is asked only here, when the owner presses Test: one tiny question to the cheapest model it may use
        models = ["default"] if name in overrides else R.models_for(name, "quick")[:1] if name == "anthropic" else R.in_use(name)[:2]
        if not models:
            error = "this month's Claude budget is used up; the free models answer until the month turns" \
                if name == "anthropic" else "no model to ask"
        for m in models:
            try:
                if name in overrides:
                    _override(overrides[name], name, TEST_SYSTEM, "ping", 200, True)
                else:
                    R.ask_model(name, m, TEST_SYSTEM, "ping", 200, True, time.time() + 20, transport, live=False)
                model, error = m, None
                break
            except CallError as e:
                error, quota = named(status(name), e.detail), e.kind in ("rate", "credit")
                if e.scope == "provider":
                    break
            except BadReply as e:
                error = f"{e.why.replace('_', ' ')} reply ({m})"
        if quota:
            error = QUOTA_TEXT
        out.append({"name": name, "label": LABELS[name], "ok": error is None, "error": error, "quota": quota,
                    "model": model, "ms": round((time.time() - t0) * 1000)})
    return out


def health() -> list[dict]:
    """Every provider, for the Admin overview and the public "is AI on" flag."""
    ranks = {t: order(t) for t in ("quick", "research")}
    out, now = [], time.time()
    for name in DEFAULT_ORDER:
        st = status(name)
        q, r = ranks["quick"], ranks["research"]
        # the same reading as the provider's own row in Admin → System: whether it can answer now, and why not, in
        # the provider's own words (status code and message, keys taken out) (R5O-016)
        view = _provider_view(name, now) if configured(name) else None
        answering = None if view is None else view["answering"]
        out.append({"name": name, "label": LABELS[name], "configured": configured(name), "in_use": name in q,
                    "quick_rank": q.index(name) + 1 if name in q else None,
                    "research_rank": r.index(name) + 1 if name in r else None,
                    "model": st.model or (R.in_use(name)[:1] or [None])[0] if configured(name) else None,
                    "last_ok": st.last_ok, "last_error": named(st, st.last_error), "quota": st.quota,
                    "answering": answering, "result": view["result"] if view else None, "state": view["state"] if view else "off",
                    "state_text": view["state_text"] if view else None,
                    "paused_models": view["paused_models"] if view else 0,
                    "quota_used": bool(view and view["quota"]["limited"])})
    return out


def _gone_never_answered(name: str, model: str) -> bool:
    s = R.stats(name, model)
    said = f"{s.probe_error or ''} {s.last_error or ''}"
    return not s.counts()[0] and bool(R._GONE.search(said))


def last_result(name: str, st, is_on: bool, cooling: bool, all_closed: bool, models: list, now: float) -> str | None:
    """What the provider's last real result says (R7M-008: "11 of 12 answering" over providers that were only configured
    or never tried): "working" (it answered and nothing newer failed, or only a short rate limit or one unavailable
    model did), "quota" (free credit used up, or the account needs a card), "paused", "failed" (a rejected key, empty
    replies, an error after its last answer), "untested" (a key, and nothing tried yet). None without a key."""
    if not is_on:
        return None
    stats = [R.stats(name, m["id"]) for m in models]
    good = max([st.last_ok or 0.0] + [s.last_ok_at or 0.0 for s in stats] + [s.probe_at or 0.0 for s in stats if s.probe_ok > 0])
    bad = st.last_error_at or 0.0
    newer_bad = bad > good                      # the last thing that happened was a failure
    wall = newer_bad and (st.last_error_kind == "credit" or "payment method" in (st.last_error or ""))
    if wall or (st.quota and (cooling or all_closed)):
        return "quota"
    if st.config_error and cooling:
        return "failed"
    if cooling or all_closed:
        return "paused"
    if not good and not bad:
        # nothing real tried yet, but the last measuring of its models stopped on the provider's answer: that answer, as
        # System shows it (R8O-008: Cerebras and SambaNova "not tried yet" on Overview beside System's "stopped measuring:
        # the free credit is used up")
        return measured_result(st) or "untested"
    # the last measuring of its models stopped on used-up credit (or another answer of the provider's) after the last good
    # answer: the same reading as the line that tells it, not "working" (R11P-007: Hugging Face "OK, Working" beside
    # "stopped measuring: the free credit is used up")
    measured = measured_result(st)
    if measured and (st.ranked_at or 0) > good:
        return measured
    if not newer_bad:
        return "working"
    if good and st.last_error_kind == "rate":
        return "working"                       # a short rate limit: it answers again in a moment
    if good and st.last_error_kind in ("model", "forbidden") and any(m["in_use"] and not m["open_until"] for m in models):
        return "working"                       # one listed model isn't served to this key; the ones in use answer
    return "failed"


_QUOTA_WORDS = re.compile(r"credit|quota|payment method|billing|insufficient (funds|balance)", re.I)


def measured_result(st) -> str | None:
    """What the last measuring of a provider's models says when it stopped on the provider's own answer: "quota" (free
    credit or quota used up), "failed" (anything else that stopped it); None when it didn't stop."""
    why = str(st.rank_error or "")
    if not why.startswith("stopped measuring") or re.search(r"rate limit|\b429\b|too many requests", why, re.I):
        return None                   # a short rate limit stops a measuring without saying anything about the key
    return "quota" if _QUOTA_WORDS.search(why) else "failed"


def _measured_quota_text(rank_error: str | None) -> str:
    """The Check line for a provider whose last measuring stopped on used-up credit, in one sentence: the provider's own
    words are added only when they say more than "the free credit is used up" (R11P-007: "Free credit was used up ...
    (the free credit is used up)")."""
    why = str(rank_error or "").split(": ", 1)[-1].strip().rstrip(".")
    said = re.sub(r"[^a-z]+", " ", why.lower()).strip()
    if not why or re.fullmatch(r"(the )?(free )?(credit|quota)( is| was)? (used up|exhausted|gone)", said):
        return "Free credit was used up when its models were last measured; it resets on its own."
    return f"Free credit was used up when its models were last measured ({why}); it resets on its own."


def _provider_view(name: str, now: float) -> dict:
    p, st = PROVIDERS[name], status(name)
    is_on = configured(name)
    use = R.in_use(name) if is_on else []
    pin_admin = R.pins().get(name)
    pin_env = model_setting(name)          # Anthropic too: ANTHROPIC_MODEL is a pin now ("auto" by default), not the only model
    listed = list(dict.fromkeys(use + list(st.order) + [m for m, s in st.models.items() if s.probe_tries or s.live]))
    # a model no job can use (a music or agent model measured before the filter knew it) isn't listed, unless it is in
    # use, pinned or blocked (DJ-036: "lyria-3-clip-preview" among the chat models)
    from .ai_catalog import unusable
    keep = set(use) | {pin_admin, pin_env} | {b.split("/", 1)[1] for b in R.blocks() if b.startswith(name + "/")}
    listed = [m for m in listed if m in keep or unusable(name, m) != "not a chat model"]
    # a model the provider says is gone (retired, "no such model", not served to this key) and that never answered isn't listed:
    # it is not asked again, and a column of 0% rows read as a broken provider (owner, 5 Nov: "check all the AI properly")
    listed = [m for m in listed if m in keep or not (R.retired(name, m) or _gone_never_answered(name, m))]
    models = []
    for m in listed[:12]:
        s = R.stats(name, m)
        ok, tries = s.counts()
        med = s.median_ms()
        models.append({"id": m, "name": model_name(st, m), "in_use": m in use, "rank": use.index(m) + 1 if m in use else None,
                       "success": round(ok * 100 / tries) if tries else None, "tries": tries,
                       "median_ms": round(med) if med is not None else None,
                       "probe": {"ok": s.probe_ok, "tries": s.probe_tries, "at": s.probe_at or None, "error": named(st, s.probe_error)},
                       "last_error": named(st, s.last_error), "last_error_at": s.last_error_at,
                       "open_until": s.open_until if s.open_until > now else None, "open_reason": named(st, s.open_reason) if s.open_until > now else None,
                       "blocked": R.blocked(name, m), "blocked_by": (R.block_info(name, m) or {}).get("by"),
                       "blocked_at": (R.block_info(name, m) or {}).get("at"), "pinned": m == (pin_admin or pin_env), "ctx": s.ctx, "thinks": thinks(m)})
    cooling = st.cooldown_until > now
    all_closed = bool(use) and all(R.ready(name, m, now) > 0 for m in use)
    # a stored Cloudflare id that a model of the same name already covers is the same model listed twice
    names = {m["name"] for m in models if m["name"] == m["id"]}
    models = [m for m in models if m["name"] == m["id"] or m["name"] not in names]
    result = last_result(name, st, is_on, cooling, all_closed, models, now)
    if not is_on:
        state, text = "off", "No key yet."
    elif st.config_error and cooling:
        state, text = "fail", f"The key was rejected: {st.last_error or 'check it in Railway'}. Fix the key, then press Test."
    elif st.quota and (cooling or all_closed):
        state, text = "warn", QUOTA_TEXT
    elif cooling or all_closed:
        state, text = "warn", f"Paused for now: {st.cool_reason or st.last_error or 'its models keep failing'}. The others take over."
    elif st.last_error and (st.last_error_at or 0) >= (st.last_ok or 0) and st.last_error_kind == "rate":
        # a short rate limit on one model or the key: it answers again in a moment, so it isn't "down" (R5O-016)
        state, text = "ok", f"Working; rate limited for a moment on the last try ({st.last_error})."
    elif st.last_error and (st.last_error_at or 0) >= (st.last_ok or 0) and st.last_error_kind in ("model", "forbidden") \
            and st.last_ok and any(R.ready(name, m, now) == 0 for m in use):
        # one listed model isn't served to this key; the ones in use answer
        state, text = "ok", f"Working; one other model isn't available to this key ({st.last_error})."
    elif st.last_error and (st.last_error_at or 0) >= (st.last_ok or 0):
        state, text = "warn", f"Last try failed: {st.last_error}"
    elif result == "quota":
        # the same reading as the overview's tile: the last measuring stopped on used-up free credit (R8O-008, R11P-007)
        state, text = "warn", _measured_quota_text(st.rank_error)
    elif result == "failed" and measured_result(st) == "failed" and (st.ranked_at or 0) > (st.last_ok or 0) and not st.last_error:
        state, text = "warn", f"The last measuring of its models stopped: {st.rank_error.split(': ', 1)[-1]}. Press Test to try it again."
    elif st.last_ok or st.order:
        state, text = "ok", "Working."
    else:
        state, text = "idle", "Key set. Press Test to check it." if st.ranked_at else "Key set. Press Test to check it, or Re-rank to measure its models."
    if is_on and result == "failed" and state in ("ok", "idle"):
        # the badge says what the summary counts (DJ-031: SambaNova "OK, Working" while its only model timed out, counted
        # among the failing): the last real result was a failure
        why = st.last_error or next((m["last_error"] for m in models if m["in_use"] and m["last_error"]), None) \
            or "its models in use didn't answer on the last tries"
        state, text = "fail", f"Failing: {why}. The others take over; press Test to try it again."
    elif is_on and state == "idle" and st.ranked_at and st.discovered == 0:
        # measured, but the provider listed no models: nothing was tried, and that often means the key is wrong (DJ-031)
        text = "Not tried yet, and the provider listed no models when asked, which often means the key is wrong. Check the key, then press Test."
    pin = pin_admin or pin_env
    if pin and R.pin_gone(name, pin):
        text += (f" The pinned model {pin} isn't available any more ({R.stats(name, pin).last_error}), so the measured models "
                 f"answer instead: " + (f"remove {p.model_env} in Railway." if pin_env and not pin_admin else "unpin it here."))
    # can it answer now: a short rate limit (it answers again in a moment) counts as yes; a used-up free quota, a
    # paused provider, a rejected key or a model gone does not (R5O-016; R6O-003: "12 of 12 answering" beside a paused
    # provider and one whose free credit was used up)
    answering = None if not is_on else (state in ("ok", "idle") or (state == "warn" and st.last_error_kind == "rate" and not st.quota)) \
        and result not in ("quota", "failed")
    paused_models = sum(1 for m in models if m["in_use"] and m["open_until"])
    reset_at = st.quota_reset if (st.quota_reset or 0) > now else (st.cooldown_until if cooling else None)
    return {"name": name, "label": p.label, "configured": is_on, "missing": missing(name), "key_url": p.key_url,
            "free": p.free, "terms": p.terms, "note": p.note, "model_variable": p.model_env,
            "variables": [p.key_env, *([p.alt_key_env] if p.alt_key_env else []), *p.extra_env],
            # Claude's two keys side by side: set or not, last four characters at most, this month's spend, which answers now
            "keys": ai_spend.keys_view() if name == "anthropic" else None,
            "state": state, "state_text": named(st, text), "answering": answering, "result": result, "paused_models": paused_models,
            "quota": {"limited": bool(st.quota and (cooling or all_closed)) or result == "quota", "reset_at": reset_at,
                      "remaining": {k: v for k, v in st.remaining.items() if k in ("requests", "tokens", "requests_reset", "tokens_reset")} or None,
                      "remaining_at": st.remaining.get("at")},
            "last_ok": st.last_ok, "last_error": named(st, st.last_error), "last_used_model": st.model,
            # when its last failure was, beside its last answer (admin100: each source's row says both)
            "last_error_at": getattr(st, "last_error_at", None) or None,
            "pinned": pin_admin or pin_env or None, "pinned_by": "admin" if pin_admin else "railway" if pin_env else None,
            "ranked_at": st.ranked_at or None, "rank_error": named(st, st.rank_error), "discovered": st.discovered, "skipped": st.skipped,
            "probing": st.probing, "models": models,
            "blocked": [b.split("/", 1)[1] for b in R.blocks() if b.startswith(name + "/")],
            "blocked_info": {b.split("/", 1)[1]: R.block_info(name, b.split("/", 1)[1]) or {} for b in R.blocks() if b.startswith(name + "/")}}


def admin_view() -> dict:
    """Everything the Admin page's AI panel shows."""
    now = time.time()
    names = [n for n in DEFAULT_ORDER if configured(n)] + [n for n in DEFAULT_ORDER if not configured(n)]
    views = [_provider_view(n, now) for n in names]
    # a provider whose free credit is used up goes after the ones that can answer, and is marked, so "Who is asked" never
    # leads with one the same page calls out of credit (R11P-007)
    spent = {v["name"] for v in views if v["configured"] and v["quota"]["limited"]}
    routes = {}
    for task in TASKS:
        steps = [{"provider": n, "label": LABELS[n], "model": m, "ready": R.ready(n, m, now) == 0, "out_of_credit": n in spent}
                 for n, m in plan(task)]
        steps.sort(key=lambda x: x["out_of_credit"])              # stable: the order among the rest is the route's
        routes[task] = {"label": TASK_LABELS[task], "budget_s": BUDGET[task], "steps": steps[:10]}
    return {"providers": views, "routes": routes,
            "cache": {"entries": len(cache.items), "hits": cache.hits, "misses": cache.misses},
            "claude": ai_spend.view(),
            "rerank_every_hours": R.RERANK_EVERY / 3600, "last_failure": dict(last_failure) or None}


def rerank(names: list[str] | None = None, transport=None, wait: bool = False) -> list[str]:
    """Measure providers' models again (all free ones with a key, or just these). In the background unless `wait`."""
    names = [n for n in (names or [n for n in PROVIDERS if PROVIDERS[n].terms != "paid"]) if n in PROVIDERS and configured(n)]
    if wait:
        R.rerank_many(names, transport)
        return names
    return R.start_rerank(names, transport)


def pin(name: str, model: str | None):
    R.pin(name, model)


def block(name: str, model: str, on: bool = True, by: str | None = None):
    R.block(name, model, on, by)


def snapshot_rank(names: list[str] | None = None) -> dict:
    return R.snapshot_rank(names or [n for n in PROVIDERS if configured(n)])


def restore_rank(snap: dict) -> list[str]:
    return R.restore_rank(snap)


job = R.RerankJob()


# ---------- self-healing (owner, 4 Nov): a provider that can't answer is measured again; a rejected key goes to the owner ----------
PASSING_KINDS = ("rate", "credit", "transient", "busy", "refusal", "context")     # clear by themselves; the others take over meanwhile


def ai_checks() -> list:
    """A check per provider with a key: a rejected key (only the owner can replace it: escalated at once), a provider that lists no
    models for its key, or one failing on something that won't pass by itself (a model gone, a refused request shape): measured again
    (never a provider measured only by hand or with a tight daily allowance, whose measuring would spend what answers need). A rate
    limit, used-up free credit or a server fault on the provider's side is not an issue: it clears by itself and the others answer.
    And one check that every provider is out: all measured again, then the owner."""
    from . import autofix
    out, rows = [], [r for r in health() if r["configured"]]
    for r in rows:
        name, p, st = r["name"], PROVIDERS[r["name"]], status(r["name"])
        kind = st.last_error_kind if st.last_error and (st.last_error_at or 0) >= (st.last_ok or 0) else None
        problem, owner = None, kind == "auth"
        if owner:
            problem = f"rejected its key ({redact_ids(st.last_error)})"
        elif "listed no models" in (r.get("state_text") or ""):
            problem = "lists no models for its key"
        elif r.get("state") == "fail" and kind not in PASSING_KINDS:
            problem = r.get("state_text") or "failing"
        manual = p.probe_every_h <= 0 or p.tight_daily_tokens or p.terms == "paid"
        out.append(autofix.Check(
            id=f"ai:{name}", name=f"AI provider {p.label}", problem=problem, owner_only=owner, to="/admin/system/ai",
            fix=None if (owner or manual) else (lambda n=name: rerank([n], wait=True)), fix_text="measured its models again",
            action=(f"Make a new key at {p.key_url}, put it in Railway → Variables as {p.key_env}, redeploy, then press Re-rank models in "
                    "Admin → System. Until then the other providers answer.")))
    down = bool(rows) and not any(r.get("answering") for r in rows)
    out.append(autofix.Check(id="ai:all", name="AI providers", problem="no provider is answering, so the idea builder and research reads are off" if down else None,
                             fix=lambda: rerank(None, wait=True), fix_text="measured every provider again", to="/admin/system/ai",
                             action="Open Admin → System → AI and its cost: each provider says why it isn't answering (a rejected key, used-up credit). "
                                    "Adding credit or a new key to one of them brings the AI back."))
    return out


def _register():
    from . import autofix
    autofix.source(ai_checks)


_register()
