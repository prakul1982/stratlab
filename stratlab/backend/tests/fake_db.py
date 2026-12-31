"""An in-memory stand-in for the Supabase client: the query-builder calls app/db.py and app/admin.py make, plus
auth.get_user for sign-in tokens. Lets the whole app run, signed in, with no database."""
import copy
import fnmatch
import threading
import uuid
from types import SimpleNamespace

USERS = {
    **{f"load-{i}": (f"u-load-{i}", f"load{i}@example.com", ("free", "basic", "pro")[i % 3]) for i in range(400)},
    # lane ops49's e2e (e2e/review-di1.spec.ts, My space's order): its own accounts, one per project and repeat (Basic on a desktop and
    # Pro on a phone, as the load accounts it used), so a repeat or a second run on a server kept running never starts from another's layout
    **{f"ops49-{i}": (f"u-ops49-{i}", f"ops49{i}@example.com", ("basic", "pro")[i % 2]) for i in range(40)},
    # the MONEY lane's e2e (e2e/money-imports.spec.ts): its own Pro accounts, one per test and project, so nothing it saves meets another spec
    **{f"money-{i}": (f"u-money-{i}", f"money{i}@example.com", "pro") for i in range(24)},
    # the SECMEM lane's e2e (e2e/auth-pkce.spec.ts, e2e/consent.spec.ts): its own accounts, one per test and project
    **{f"secmem-{i}": (f"u-secmem-{i}", f"secmem{i}@example.com", "pro") for i in range(12)},
    # the REVIEW lane's e2e (e2e/review-w5.spec.ts): the same, its own Pro accounts
    **{f"review-{i}": (f"u-review-{i}", f"review{i}@example.com", "pro") for i in range(32)},
    # the FIXB lane's e2e (e2e/live3b.spec.ts): its own Pro accounts, one per test and project
    **{f"live3b-{i}": (f"u-live3b-{i}", f"live3b{i}@example.com", "pro") for i in range(8)},
    # the R15 lane's e2e (e2e/r15-pages.spec.ts): its own Pro accounts, one per project and repeat
    **{f"r15-{i}": (f"u-r15-{i}", f"r15{i}@example.com", "pro") for i in range(12)},
    # lane price102's e2e (e2e/price102.spec.ts): its own Free accounts, one per test and project (a student request is kept per person)
    **{f"price102-{i}": (f"u-price102-{i}", f"price102{i}@example.com", "free") for i in range(60)},
    # the payments pause's e2e (e2e/pay-pause.spec.ts): its own Free accounts, one per test and project
    **{f"paypause-{i}": (f"u-paypause-{i}", f"paypause{i}@example.com", "free") for i in range(16)},
    # lane web246's e2e (e2e/viz246-xray.spec.ts): its own accounts, Free, Basic and Pro in turn, one per test and project
    **{f"web246-{i}": (f"u-web246-{i}", f"web246{i}@example.com", ("free", "basic", "pro")[i % 3]) for i in range(24)},
    # the EXPORT lane's e2e (e2e/export.spec.ts): its own accounts, one per test and project (Pro, then a Free pair for the deck limit)
    **{f"export-{i}": (f"u-export-{i}", f"export{i}@example.com", "free" if i >= 20 else "pro") for i in range(24)},
    # the R19 lane's e2e (e2e/r19-library.spec.ts): its own Free accounts, one per test, project and repeat (refreshes are counted per person)
    **{f"r19-{i}": (f"u-r19-{i}", f"r19{i}@example.com", "free") for i in range(48)},
    # lane b1's e2e (e2e/doc-search.spec.ts): its own accounts, Free, Basic and Pro in turn, one per test and project
    **{f"b1-{i}": (f"u-b1-{i}", f"b1{i}@example.com", ("free", "basic", "pro")[i % 3]) for i in range(18)},
    # the B3 lane's e2e (e2e/b3-share.spec.ts): its own Pro accounts, one per test and project (share links are counted per person)
    **{f"b3-{i}": (f"u-b3-{i}", f"b3{i}@example.com", "pro") for i in range(12)},
    # lane c-f2's e2e (e2e/company-tables.spec.ts): its own accounts, Free, Basic and Pro, one per test and project
    **{f"cf2-{i}": (f"u-cf2-{i}", f"cf2{i}@example.com", ("free", "basic", "pro")[i // 8]) for i in range(24)},
    # the F3 lane's e2e (e2e/f3-import-report.spec.ts): its own accounts, one per test and project (free, basic, pro in turn)
    **{f"f3-{i}": (f"u-f3-{i}", f"f3{i}@example.com", ("free", "basic", "pro")[i % 3]) for i in range(12)},
    # lane su1's e2e (e2e/su1-email-usd.spec.ts): its own Free accounts, one per test and project; su1-0 to su1-5 signed in by email
    **{f"su1-{i}": (f"u-su1-{i}", f"su1{i}@example.com", "free") for i in range(12)},
    # lane fix16's e2e (e2e/fix16.spec.ts): its own accounts, one per test and project (fix16-0 to 7 Free, 8 to 15 Pro)
    **{f"fix16-{i}": (f"u-fix16-{i}", f"fix16{i}@example.com", "free" if i < 8 else "pro") for i in range(16)},
    # lane site82's e2e (e2e/site82.spec.ts): its own accounts, one per test and project (site82-0 to 11 Pro, 12 to 23 Free)
    **{f"site82-{i}": (f"u-site82-{i}", f"site82{i}@example.com", "pro" if i < 12 else "free") for i in range(24)},
    # lane site83's e2e (e2e/site83.spec.ts, e2e/site83-align.spec.ts): its own accounts, one per test and project (site83-0 to 11 Pro, 12 to 23 Free)
    **{f"site83-{i}": (f"u-site83-{i}", f"site83{i}@example.com", "pro" if i < 12 else "free") for i in range(24)},
    # lane site85's e2e (e2e/site85.spec.ts): its own accounts, one per test and project (site85-0 to 11 Pro, 12 to 23 Free)
    **{f"site85-{i}": (f"u-site85-{i}", f"site85{i}@example.com", "pro" if i < 12 else "free") for i in range(24)},
    # lane inv96's e2e (e2e/inv96.spec.ts): its own Pro accounts, one per test and project
    **{f"inv96-{i}": (f"u-inv96-{i}", f"inv96{i}@example.com", "pro") for i in range(8)},
    # lane auto105's e2e (e2e/auto105.spec.ts): its own Free accounts, one per test and project (a guest test is saved once per account)
    **{f"auto105-{i}": (f"u-auto105-{i}", f"auto105{i}@example.com", "free") for i in range(24)},
    # lane feat207xls's e2e (e2e/feat207xls.spec.ts, a company's Excel model): its own accounts, one per test and project (0 to 7 Pro, 8 to
    # 15 Free: a company's deck and its Excel model are Basic's and up)
    **{f"feat207xls-{i}": (f"u-feat207xls-{i}", f"feat207xls{i}@example.com", "pro" if i < 8 else "free") for i in range(16)},
    # lane feat207cal's e2e (e2e/feat207cal.spec.ts): its own Free accounts, one per test, project and repeat (an exit survey answer is
    # limited per account, and one account is deleted for real)
    **{f"cal207-{i}": (f"u-cal207-{i}", f"cal207{i}@example.com", "free") for i in range(40)},
    # lane follow211's e2e (e2e/follow211.spec.ts): its own accounts, one per test and project (0 to 15 Free, 16 to 23 Basic)
    **{f"follow211-{i}": (f"u-follow211-{i}", f"follow211{i}@example.com", "free" if i < 16 else "basic") for i in range(24)},
    # lane B of the overhaul's e2e (e2e/ov-help, ov-invite, ov-plans, ov-popups and ov-settings.spec.ts): its own accounts, Free, Basic and
    # Pro in turn, one per test and project (the load accounts end at 339)
    **{f"own-{i}": (f"u-own-{i}", f"own{i}@example.com", ("free", "basic", "pro")[i % 3]) for i in range(110)},
    "free-token": ("u-free", "free@example.com", "free"),
    "basic-token": ("u-basic", "basic@example.com", "basic"),
    "pro-token": ("u-pro", "pro@example.com", "pro"),
    "email-pro-token": ("u-pro", "pro@example.com", "pro"),   # the pro user, but by email sign-up: Google proved nothing (site115 LIVE20B-016)
    "email-signup-admin-token": ("u-imposter", "owner@example.com", "free"),   # the admin's address, but by email sign-up
    "admin-token": ("u-admin", "owner@example.com", "pro"),
}


def _instants(a, b):
    """Two timestamps compared as the database does: as moments, not as text. 19:00 UTC on 31 March is after the start of
    1 April in India (00:00+05:30), though as text it sorts before it. Anything that isn't a pair of timestamps compares as is."""
    from datetime import datetime, timezone
    try:
        x, y = datetime.fromisoformat(a), datetime.fromisoformat(b)
    except (TypeError, ValueError):
        return a, b
    if (x.tzinfo is None) != (y.tzinfo is None):
        return a, b
    return (x, y) if x.tzinfo else (x.replace(tzinfo=timezone.utc), y.replace(tzinfo=timezone.utc))


def _get(row: dict, path: str):
    """'body->>kind' or 'body->instrument' or a plain column."""
    if "->" not in path:
        return row.get(path)
    col, *steps = [x.lstrip(">") for x in path.split("->")]
    v = row.get(col)
    for key in steps:                       # 'body->experiments->-1->stats': a place in a list may count from its end
        if isinstance(v, list) and key.lstrip("-").isdigit():
            v = v[int(key)] if -len(v) <= int(key) < len(v) else None
        else:
            v = v.get(key) if isinstance(v, dict) else None
    return v


def _project(row: dict, cols: str) -> dict:
    if cols.strip() in ("*", ""):
        return copy.deepcopy(row)
    out = {}
    for part in cols.split(","):
        part = part.strip()
        alias, _, path = part.partition(":") if ":" in part else (part, "", part)
        out[alias] = copy.deepcopy(_get(row, path))
    return out


class Query:
    def __init__(self, db, table):
        self.db, self.table, self.filters = db, table, []
        self.op, self.cols, self.count, self.payload = "select", "*", None, None
        self._order, self._limit, self.returning = None, None, None

    # building
    def select(self, cols="*", count=None):
        self.op, self.cols, self.count = "select", cols, count
        return self

    def insert(self, payload):
        self.op, self.payload = "insert", payload
        return self

    def upsert(self, payload, ignore_duplicates=False, on_conflict=None):
        self.op, self.payload, self.ignore, self.on_conflict = "upsert", payload, ignore_duplicates, on_conflict
        return self

    def update(self, payload, count=None, returning=None):
        self.op, self.payload, self.count, self.returning = "update", payload, count, returning
        return self

    def delete(self, count=None, returning=None):
        """returning="minimal": no rows come back; count="exact": how many were removed, as .count."""
        self.op, self.count, self.returning = "delete", count, returning
        return self

    def _f(self, fn):
        self.filters.append(fn)
        return self

    def eq(self, c, v): return self._f(lambda r: r.get(c) == v)
    def neq(self, c, v): return self._f(lambda r: r.get(c) != v)
    def gte(self, c, v): return self._f(lambda r: r.get(c) is not None and (lambda p: p[0] >= p[1])(_instants(r.get(c), v)))
    def gt(self, c, v): return self._f(lambda r: r.get(c) is not None and (lambda p: p[0] > p[1])(_instants(r.get(c), v)))
    def lte(self, c, v): return self._f(lambda r: r.get(c) is not None and (lambda p: p[0] <= p[1])(_instants(r.get(c), v)))
    def lt(self, c, v): return self._f(lambda r: r.get(c) is not None and (lambda p: p[0] < p[1])(_instants(r.get(c), v)))
    def in_(self, c, vs): return self._f(lambda r, vs=set(vs): r.get(c) in vs)
    def like(self, c, p): return self._f(lambda r: fnmatch.fnmatchcase(str(r.get(c) or ""), p.replace("%", "*")))
    def ilike(self, c, p): return self._f(lambda r: fnmatch.fnmatch(str(r.get(c) or "").lower(), p.lower().replace("%", "*").replace("_", "?")))       # "_" is any one character

    def order(self, c, desc=False):
        self._order = (c, desc)
        return self

    def limit(self, n):
        self._limit = n
        return self

    # running
    def execute(self):
        if self.db.fail:
            raise self.db.fail
        with self.db.lock:
            rows = self.db.tables.setdefault(self.table, [])
            match = [r for r in rows if all(f(r) for f in self.filters)]
            if self.op == "insert":
                if self.table == "app_settings":      # key is the primary key
                    from postgrest.exceptions import APIError
                    for p in (self.payload if isinstance(self.payload, list) else [self.payload]):
                        if any(r.get("key") == p.get("key") for r in rows):
                            raise APIError({"message": 'duplicate key value violates unique constraint "app_settings_pkey"',
                                            "code": "23505"})
                new = [self._fill(p) for p in (self.payload if isinstance(self.payload, list) else [self.payload])]
                rows += new
                return SimpleNamespace(data=copy.deepcopy(new), count=None)
            if self.op == "upsert":
                key = getattr(self, "on_conflict", None) or ("key" if self.table == "app_settings" else "id")
                out = []
                for p in self.payload if isinstance(self.payload, list) else [self.payload]:
                    old = next((r for r in rows if r.get(key) == p.get(key)), None)
                    if old and getattr(self, "ignore", False):     # ON CONFLICT DO NOTHING: no row comes back
                        continue
                    if old:
                        old.update(copy.deepcopy(p))
                        out.append(old)
                    else:
                        r = self._fill(p)
                        rows.append(r)
                        out.append(r)
                return SimpleNamespace(data=copy.deepcopy(out), count=None)
            if self.op == "update":
                for r in match:
                    r.update(copy.deepcopy(self.payload))
                return self._answer(match)
            if self.op == "delete":
                self.db.tables[self.table] = [r for r in rows if r not in match]
                return self._answer(match)
            if self._order:
                c, desc = self._order
                match.sort(key=lambda r: (r.get(c) is None, str(r.get(c))), reverse=desc)
            n = len(match)
            if self._limit is not None:
                match = match[: self._limit]
            return SimpleNamespace(data=[_project(r, self.cols) for r in match], count=n if self.count else None)

    def _answer(self, match):
        """What a write answers: the rows, or with returning="minimal" none of them; the count when asked for."""
        return SimpleNamespace(data=[] if self.returning == "minimal" else copy.deepcopy(match),
                               count=len(match) if self.count else None)

    def _fill(self, p):
        """Column defaults, as in supabase/schema.sql."""
        from datetime import datetime, timezone
        now = datetime.now(timezone.utc).isoformat()
        r = copy.deepcopy(p)
        if self.table not in ("app_settings", "blog_posts"):       # these two are keyed by "key" and "slug"
            r.setdefault("id", str(uuid.uuid4()))
        if self.table != "blog_posts":
            r.setdefault("created_at", now)
        else:
            r.setdefault("indexable", True)
            r.setdefault("published", True)
        if self.table in ("profiles", "strategies", "app_settings"):
            r.setdefault("updated_at", now)
        if self.table == "profiles":
            r.setdefault("plan", "free")
            r.setdefault("cancel_at_period_end", False)
            r.setdefault("alerts_enabled", False)
        if self.table == "live_sessions":
            r.setdefault("status", "running")
            r.setdefault("started_at", now)
        if self.table == "live_orders":
            r.setdefault("ts", now)
        return r


class FakeAuthAdmin:
    """auth.admin: deleting a user removes the sign-in record and what hangs from it (on delete cascade in schema.sql)."""
    def __init__(self, db):
        self.db = db
        self.deleted: list[str] = []
        self.fail = None

    def delete_user(self, uid, should_soft_delete=False):
        if self.fail:
            raise self.fail
        with self.db.lock:
            self.deleted.append(uid)
            for name in ("profiles", "usage_events", "strategies", "live_sessions", "live_orders"):
                key = "id" if name == "profiles" else "user_id"
                self.db.tables[name] = [r for r in self.db.tables.get(name, []) if r.get(key) != uid]


class FakeAuth:
    def __init__(self, db):
        self.db = db
        self.admin = FakeAuthAdmin(db)

    def get_user(self, token):
        from supabase_auth.errors import AuthApiError, AuthRetryableError
        if self.db.fail:
            raise AuthRetryableError("Connection refused", 0)
        u = USERS.get(token)
        if u and u[0] in self.admin.deleted:
            u = None                          # the sign-in record is gone: the token no longer checks out
        if not u:
            raise AuthApiError("invalid JWT: unable to parse or verify signature", 401, "bad_jwt")
        provider = "email" if token in ("email-signup-admin-token", "email-pro-token") or token in {f"su1-{i}" for i in range(6)} else "google"
        return SimpleNamespace(user=SimpleNamespace(id=u[0], email=u[1], email_confirmed_at="2026-01-01T00:00:00Z",
                                                    app_metadata={"provider": provider, "providers": [provider]}))


class FakeSupabase:
    def __init__(self):
        self.tables: dict[str, list[dict]] = {}
        self.fail = None                     # an exception every query raises: the database is down
        self.lock = threading.RLock()
        self.auth = FakeAuth(self)
        self.tables["profiles"] = [{"id": uid, "email": email, "plan": plan, "created_at": "2026-09-01T00:00:00+00:00",
                                    "plan_status": "active" if plan != "free" else None,
                                    "current_period_end": None}          # paid plans given by hand, with no end date
                                   for uid, email, plan in {u[0]: u for u in USERS.values()}.values()]

    def table(self, name):
        return Query(self, name)

    def rpc(self, name, params=None):
        """stratlab_db_usage: the sizes in self.usage, or the error PostgREST gives while the function isn't created."""
        db = self

        class Call:
            def execute(self):
                if name == "stratlab_db_usage" and getattr(db, "usage", None) is not None:
                    return SimpleNamespace(data=copy.deepcopy(db.usage))
                raise RuntimeError(f"{{'code': 'PGRST202', 'message': 'Could not find the function public.{name} in the schema cache'}}")
        return Call()


def headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}
