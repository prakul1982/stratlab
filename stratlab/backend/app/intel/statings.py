"""Release 260 (Verizon's quarter to Dec 2025 printed with $2,776 m of net profit for $2,342 m, Kimberly-Clark's to Dec 2023 with $1,685 m of sales for
$4,970 m): the quarter a filer never gives on its own, its last of the year and every one of its cash flows, is worked out of two figures it does give:
the year (or the year so far) less the shorter run before it. So are the last twelve months: the year, less its first months, plus the same months of
the year after. Both figures are stated again in later reports: without a business since sold, on a new accounting rule, after a mistake. The one less
the other is right only when both are stated alike, and the filings themselves have to say so. Where they don't, the quarter is in doubt and is left
out, with the twelve months that need it. Nothing here chooses the figure that looks more likely.

The figures used are always the newest of each run, the ones the yearly table prints, so four quarters add up to their year. They are stated alike when
the filings gave both, unchanged, over the same time (the nine months of 10-Qs of Nov 2024 and Nov 2025, the year in the 10-K between them). Where one
was first given after the other last was, the report that gave it says whether anything had changed since: it gives earlier periods again."""
from datetime import date
from typing import NamedTuple

ANNUAL = ("10-K", "10-K/A", "20-F", "20-F/A", "40-F", "40-F/A")
SMALL = 0.005            # a change under this share of the quarter worked out doesn't matter to it: what the page's figures are held to
LEAST = 1000             # ...nor one of a thousand, for a filer that rounds to them
ROUNDED = (1e3, 1e5, 1e6)      # one report's figure in full and another's rounded to one of these are the same figure
LIKE = (0.7, 1.4)        # a year's change this many times its first months' (each for its days) is the same change, made to both
COUNTS_MOVED = 0.10      # average share counts this far apart: figures a share on them aren't taken one from the other
AS_MUCH = (0.4, 2.5)     # ...and two years' changes this near each other, each as a share of its figure


class Said(NamedTuple):
    filed: str
    value: float
    form: str
    accn: str


def days(a: str, b: str) -> int:
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def _rounding(a: float, b: float) -> bool:
    return any(abs(a - b) <= u / 2 and (a % u == 0 or b % u == 0) for u in ROUNDED) and abs(a - b) <= 0.01 * max(abs(a), abs(b))


class Line:
    """One concept as every report gave it: {(start, end): what was said of it, oldest report first}."""

    def __init__(self, rows: list[dict], least: float = LEAST, add_up: bool = False, counts: dict[tuple[str, str], float] | None = None):
        self.least = least
        self.counts = counts or {}               # of a line a share: the average share counts behind it, all on one basis
        self.runs: dict[tuple[str, str], list[Said]] = {}
        self.reports: dict[str, list[tuple[str, str]]] = {}
        for f in rows:
            if f.get("start") and f.get("val") is not None:
                k = (f["start"], f["end"])
                self.runs.setdefault(k, []).append(Said(f.get("filed") or "", float(f["val"]), f.get("form") or "", f.get("accn") or f.get("filed") or ""))
        for (start, end), said in self.runs.items():
            said.sort(key=lambda s: s.filed)
            # of a year, what the annual reports say, as in the yearly table: a 10-Q that tags a quarter as the year is mistaken
            if 340 <= days(start, end) <= 380 and any(s.form in ANNUAL for s in said):
                self.runs[start, end] = said = [s for s in said if s.form in ANNUAL]
            for s in said:
                self.reports.setdefault(s.accn, []).append((start, end))
        if add_up:
            self._add_up()

    def _add_up(self) -> None:
        """The year so far of a filer that gives this line by the quarter only (SiteOne's net profit): its quarters added up, as each report left them."""
        for start, end in [k for k in self.runs if 340 <= days(*k) <= 380]:
            parts, at = [], start
            while len(parts) < 3:
                nxt = next((k for k in self.runs if 80 <= days(*k) <= 125 and 0 <= days(at, k[0]) + 1 <= 4 and k[1] < end), None)
                if nxt is None:
                    break
                parts.append(nxt)
                at = nxt[1]
                if len(parts) > 1 and not any(k[0] == start and abs(days(k[1], at)) <= 3 for k in self.runs):
                    said = [Said(day, sum(v), "", "") for day in sorted({s.filed for k in parts for s in self.runs[k]})
                            if None not in (v := [next((s.value for s in reversed(self.runs[k]) if s.filed <= day), None) for k in parts])]
                    if said:
                        self.runs[start, at] = said

    def rest(self, whole: tuple[str, str], first: tuple[str, str], w: float, f: float) -> float | None:
        """A run less its first months. A line a share is a profit over an average share count: where the count grew inside the run, the profit of the rest
        is over the rest's own count, which the two averages give (X4 Pharmaceuticals' loss of 2025: $1.87 a share over 42 m shares, less $2.87 over 19 m
        for its nine months, is $0.21 for the last quarter, not a profit of $1.00). None when they give none."""
        a, b = self.counts.get(first), self.counts.get(whole)
        if not a or not b or abs(a / b - 1) <= COUNTS_MOVED:
            return w - f
        n, m = days(*whole) + 1, days(*first) + 1
        left = (b * n - a * m) / (n - m)
        return (w * b - f * a) / left if left > 0 else None

    def newest(self, k: tuple[str, str]) -> Said:
        last = self.runs[k][-1].filed
        return next(s for s in self.runs[k] if s.filed == last)          # two figures on one day: the first, as everywhere

    def stale(self, end: str, *runs: tuple[str, str]) -> bool:
        """Whether a quarter filed on its own was last given before both runs it is the difference of."""
        own = max((self.newest(k).filed for k in self.runs if k[1] == end and days(*k) <= 125), default="")
        return bool(own) and all(self.newest(k).filed > own for k in runs)

    def less(self, start: str, e0: str, e1: str) -> float | None:
        """The run to e1 less the run to e0, both as last stated; None when the filings don't show the two to be stated alike."""
        a, b = self.newest((start, e0)), self.newest((start, e1))
        q = self.rest((start, e1), (start, e0), b.value, a.value)
        if q is None:
            return None
        room = max(SMALL * abs(q), self.least)

        def same(x: float, y: float) -> bool:
            return abs(x - y) <= room or _rounding(x, y)
        if a.accn == b.accn and a.accn:
            return q
        a_from, b_from = self._since((start, e0), same), self._since((start, e1), same)
        if a_from.filed <= b.filed and b_from.filed <= a.filed:          # both given, unchanged, over the same time
            return q
        if any(k[1] == e1 and 0 <= days(e0, k[0]) <= 3 and same(self.newest(k).value, q) for k in self.runs):
            return q                                                     # the quarter filed on its own is what they leave for it (Lennox's to Dec 2025)
        if b_from.filed > a.filed:                                       # the longer run was first given so after the shorter last was
            return None if self._changed_since(b_from, a, (start, e1), same) else q
        # the shorter was changed, or first given, after the longer was last stated: right only when the longer was already stated the new way
        was = [s for s in self.runs[start, e0] if s.filed < a_from.filed]
        if not was:
            return None if self._changed_since(a_from, b, (start, e0), same) else q
        parts = self._parts(start, e0, after=b.filed)
        if parts is not None and not same(parts, a.value):
            return None                                                  # changed once more between the quarters of the year after
        by = (a.value - was[-1].value) / abs(was[-1].value) if was[-1].value else 0.0
        early = [s for s in was if s.filed <= b_from.filed]
        for k, old, new in self._changes(b_from, (start, e1), same) if early else ():
            if old.filed < early[-1].filed and not self._made_before(k, old, new, early[-1].filed, same) and old.value and by \
                    and AS_MUCH[0] <= (new.value - old.value) / abs(old.value) / by <= AS_MUCH[1]:
                return q
        return None

    def _near(self, start: str, e0: str, e1: str) -> tuple[float, float] | None:
        """(the run to e1 less the run to e0, how far off it may be now), where the two were stated alike once and one of them was changed since: the
        change of the months given anew, for as many days as the rest has. None when they never were."""
        for k, other in (((start, e0), (start, e1)), ((start, e1), (start, e0))):
            now, there = self.newest(k), self.newest(other)
            q = there.value - now.value
            room = max(SMALL * abs(q), self.least)

            def same(x: float, y: float) -> bool:
                return abs(x - y) <= room or _rounding(x, y)
            first = self._since(k, same)
            was = [s for s in self.runs[k] if s.filed < first.filed]
            if not was or self._since(other, same).filed > was[-1].filed and self._changed_since(self._since(other, same), was[-1], other, same):
                continue
            rest = there.value - was[-1].value if k[1] == e0 else was[-1].value - there.value
            return rest, abs(now.value - was[-1].value) / days(*k) * days(e0, e1) * LIKE[1]
        return None

    def _since(self, k: tuple[str, str], same) -> Said:
        """The first of the reports that have all given the run's newest figure."""
        last = self.newest(k)
        first = last
        for s in reversed(self.runs[k]):
            if s.filed == last.filed:
                continue
            if not same(s.value, last.value):
                break
            first = s
        return first

    def _changes(self, said: Said, but: tuple[str, str], same) -> list[tuple[tuple[str, str], Said, Said]]:
        """[(period, as last given before, as given now)] of what a report gives otherwise than before: the run itself where it was given before, else
        the newest period before it that it gives again, by length (a change to the business or the rules is in every year shown)."""
        out, seen = [], set()
        if but in self.runs and any(s.filed < said.filed for s in self.runs[but]):
            was = [s for s in self.runs[but] if s.filed < said.filed][-1]
            return [] if same(was.value, said.value) else [(but, was, said)]
        for k in sorted(self.reports.get(said.accn, ()), key=lambda k: k[1], reverse=True):
            if k[1] > but[1]:
                continue
            now = next(s for s in self.runs[k] if s.accn == said.accn)
            before = [s for s in self.runs[k] if s.filed < said.filed]
            size = round(days(*k) / 91)
            if not before or k != but and size in seen:
                continue
            if k != but:
                seen.add(size)
            if not same(before[-1].value, now.value):
                out.append((k, before[-1], now))
        return out

    def _changed_since(self, said: Said, other: Said, k: tuple[str, str], same) -> bool:
        """Whether a report brings a change that `other`, given before it, does not have in it."""
        return any(old.filed >= other.filed or not self._made_before(p, old, new, other.filed, same) for p, old, new in self._changes(said, k, same))

    def _made_before(self, k: tuple[str, str], old: Said, new: Said, by: str, same) -> bool:
        """Whether the change of a period was already in its first months when a report of the day `by`, or one before it, gave those again."""
        for p in sorted((p for p in self.runs if p[0] == k[0] and p[1] < k[1]), key=lambda p: p[1], reverse=True):
            was = [s for s in self.runs[p] if s.filed <= old.filed]
            now = [s for s in self.runs[p] if old.filed < s.filed <= by]
            if was and now:
                share = (new.value - old.value) / days(*k)
                part = (now[-1].value - was[-1].value) / days(*p)
                return bool(part) and LIKE[0] <= share / part <= LIKE[1]
        return False

    def _parts(self, start: str, end: str, after: str) -> float | None:
        """The quarters inside a run added up, each as first given again after a day; None when they aren't all there."""
        total, at = 0.0, start
        while at < end:
            nxt = next((k for k in self.runs if 80 <= days(*k) <= 125 and abs(days(at, k[0])) <= 3 and k[1] <= end), None)
            said = next((s for s in self.runs[nxt] if s.filed > after), None) if nxt else None
            if said is None:
                return None
            total, at = total + said.value, nxt[1]
            if abs(days(at, end)) <= 3:
                return total
        return None

    def restated(self, since: str, same=None) -> bool:
        """Whether any run that ends after a day was given two ways."""
        same = same or (lambda x, y: abs(x - y) <= max(SMALL / 4 * max(abs(x), abs(y)), self.least))
        return any(not same(s.value, said[0].value) for k, said in self.runs.items() if k[1] > since for s in said)

    def twelve_months(self) -> dict[str, tuple[float, bool]]:
        """(`year`: the year they are worked out from.) {the end of the newest year so far: (the twelve months to it, whether the filings show them to be stated alike)}: the year before, less its
        first months, plus the same months of this one. Empty where the newest figures are a year's, or no year so far is given."""
        years = sorted((k for k in self.runs if 340 <= days(*k) <= 380), key=lambda k: k[1])
        if not years:
            return {}
        y = self.year = years[-1]
        now = [k for k in self.runs if k[1] > y[1] and 0 <= days(y[1], k[0]) <= 3 and 80 <= days(*k) <= 285]
        if not now:
            return {}
        now = max(now, key=lambda k: k[1])
        n = days(*now)
        first = [k for k in self.runs if k[0] == y[0] and abs(days(*k) - n) <= 10]
        if not first:
            return {}
        first = min(first, key=lambda k: abs(days(*k) - n))
        whole = self.rest(y, first, self.newest(y).value, self.newest(first).value)
        rest = self.less(y[0], first[1], y[1]) if whole is not None else None
        if rest is None and whole is not None and (near := self._near(y[0], first[1], y[1])) and near[1] <= SMALL * abs(near[0] + self.newest(now).value):
            rest = near[0]                      # one was changed since by too little to matter over a year (eBay's nine months of 2025, by $12 m)
        this, last = self.newest(now), self.newest(first)
        if whole is None:
            return {now[1]: (self.newest(y).value - last.value + this.value, False)}
        # the months of this year and of the last are in one report, stated alike; the older may be missing from it
        sure = rest is not None and not (this.accn != last.accn and self._changes(this, now, lambda a, b: abs(a - b) <= max(SMALL * abs(b), self.least)))
        return {now[1]: ((rest if rest is not None else whole) + this.value, sure)}
