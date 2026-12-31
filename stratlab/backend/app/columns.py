"""A long list of alike rows kept by column (mem253).

The broker's instrument lists (some hundred thousand derivatives contracts, read each trading day) were kept as one dict a contract, over a
kilobyte each: some 350 MB of the server once an Indian page and an options page had been opened, and twice that while a day's lists were
replaced. `Columns` keeps the same rows as a few arrays, some 50 bytes a contract, and gives each back as the dict it was when it is read: a
new dict each time, with the same keys, values and types. It never changes once made."""
from array import array
from bisect import bisect_left
from collections.abc import Sequence
from weakref import WeakValueDictionary


class _Said:
    """A column of few different values: each said once, a row holding its number."""
    __slots__ = ("values", "at")

    def __init__(self, col: list, seen: dict):
        self.values = [v for _t, v in seen]
        n = len(seen)
        self.at = array("B" if n <= 256 else "H" if n <= 65536 else "I", [seen[(type(v), v)] for v in col])

    def __getitem__(self, i):
        return self.values[self.at[i]]

    def __iter__(self):
        return map(self.values.__getitem__, self.at)


class _Texts:
    """A column of different ASCII texts, end to end in one string."""
    __slots__ = ("all", "ends", "__weakref__")

    def __init__(self, col: list):
        self.all = "".join(col)
        ends, n = array("Q" if len(self.all) >= 2 ** 32 else "I", [0]), 0
        for v in col:
            n += len(v)
            ends.append(n)
        self.ends = ends

    @classmethod
    def of(cls, col: list) -> "_Texts":
        """The one kept already when another list holds the same column (the dates of a year's candles are every company's)."""
        new = cls(col)
        had = _shared.get(new.all)
        return had if had is not None and had.ends == new.ends else _shared.setdefault(new.all, new) if had is None else new

    def __getitem__(self, i):
        return self.all[self.ends[i]:self.ends[i + 1]]

    def __iter__(self):
        a = 0
        for b in self.ends[1:]:
            yield self.all[a:b]
            a = b


_shared: "WeakValueDictionary" = WeakValueDictionary()


def _column(col: list):
    seen: dict = {}
    most = max(16, len(col) // 4)
    try:
        for v in col:
            seen.setdefault((type(v), v), len(seen))
            if len(seen) > most:
                break
        else:
            return _Said(col, seen)
    except TypeError:                                   # a value that can't be a key: the column as it is
        return col
    kinds = {type(v) for v in col}
    if kinds == {str} and all(v.isascii() for v in col):
        return _Texts.of(col)
    if kinds == {int} and all(-2 ** 63 <= v < 2 ** 63 for v in col):
        return array("q", col)
    if kinds == {float}:
        return array("d", col)
    return col


def each(rows, *fields: str):
    """These fields of every row in turn, of a list of dicts or of Columns (which makes no dict for it); None for a field a row hasn't."""
    if isinstance(rows, Columns):
        return zip(*(rows.column(f) for f in fields)) if len(rows) else iter(())
    return ([r.get(f) for f in fields] for r in rows)


class Columns(Sequence):
    """The rows of `rows` (dicts with the same keys in the same order). Read like the list it was made from: by place, one after another, its
    length. `column(key)` is one column, `where(key, value)` the rows with a value, `find(key, value)` the first of them."""
    __slots__ = ("_keys", "_cols", "_n", "_groups", "_orders", "__weakref__")

    def __init__(self, rows: list):
        rows = list(rows)
        self._n = len(rows)
        self._keys = tuple(rows[0]) if rows else ()
        if any(tuple(r) != self._keys for r in rows):
            raise ValueError("the rows don't all have the same fields")
        self._cols = tuple(_column([r[k] for r in rows]) for k in self._keys)
        self._groups: dict = {}
        self._orders: dict = {}

    @classmethod
    def of(cls, rows: list, least: int = 64):
        """The rows by column, or the list as it is when they aren't alike (or too few to matter: fewer than `least`)."""
        try:
            return cls(rows) if len(rows) >= least else rows
        except (ValueError, TypeError, AttributeError):
            return rows

    def __len__(self) -> int:
        return self._n

    def __getitem__(self, i):
        if isinstance(i, slice):
            return [self[j] for j in range(*i.indices(self._n))]
        if i < 0:
            i += self._n
        if not 0 <= i < self._n:
            raise IndexError(i)
        return {k: c[i] for k, c in zip(self._keys, self._cols)}

    def __iter__(self):
        keys = self._keys
        for vals in zip(*self._cols):
            yield dict(zip(keys, vals))

    def __eq__(self, other) -> bool:
        return self is other or isinstance(other, (list, tuple, Columns)) and len(other) == self._n and all(a == b for a, b in zip(self, other))

    __hash__ = None

    def column(self, key: str):
        return self._cols[self._keys.index(key)]

    def places(self, key: str, value) -> array:
        """The places of the rows whose `key` is `value`, in order (worked out for the whole column the first time it is asked)."""
        got = self._groups.get(key)
        if got is None:
            got = {}
            for i, v in enumerate(self.column(key)):
                if (at := got.get(v)) is None:
                    at = got[v] = array("I")
                at.append(i)
            self._groups[key] = got
        return got.get(value) or array("I")

    def where(self, key: str, value) -> list[dict]:
        return [self[i] for i in self.places(key, value)]

    def order(self, *keys: str) -> array:
        """The rows' places in the order of these columns (None as "")."""
        got = self._orders.get(keys)
        if got is None:
            cols = [self.column(k) for k in keys]
            got = self._orders[keys] = array("I", sorted(range(self._n), key=lambda i: tuple("" if (v := c[i]) is None else v for c in cols)))
        return got

    def find(self, key: str, value) -> dict | None:
        """The first row whose `key` is `value` (a search in the column's order: for a column of different values)."""
        order, col = self.order(key), self.column(key)
        j = bisect_left(order, value, key=lambda i: col[i])
        return self[order[j]] if j < self._n and col[order[j]] == value else None

    def starting(self, key: str, text: str, then: tuple = ()):
        """The rows whose `key` starts with `text`, in the order of `key` (and `then`)."""
        order, col = self.order(key, *then), self.column(key)
        j = bisect_left(order, text, key=lambda i: col[i])
        while j < self._n and col[order[j]].startswith(text):
            yield self[order[j]]
            j += 1

    def held(self) -> int:
        """Its size in bytes, about (memguard.module_sizes)."""
        import sys
        n = 0
        for c in self._cols:
            if isinstance(c, _Said):
                n += sys.getsizeof(c.at) + 100 * len(c.values)
            elif isinstance(c, _Texts):
                n += sys.getsizeof(c.all) + sys.getsizeof(c.ends)
            else:
                n += sys.getsizeof(c)
        return n + sum(sys.getsizeof(a) for a in self._orders.values()) + sum(sys.getsizeof(a) for g in self._groups.values() for a in g.values())
