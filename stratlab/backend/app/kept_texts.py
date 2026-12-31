"""Long texts kept in memory in packed form (mem253).

The stored company pages, kept whole in memory (db's copy of the "stocks:" settings), were the largest thing the server held between jobs:
some 330 MB of JSON text, read one page at a time by a page view and one after another by a job. Here each text is kept compressed and
unpacked when it is asked for (under a tenth of a millisecond a page), so the same pages take a fraction of that, and a pass over all of them
holds one page's text at a time instead of a list of every text.

`Texts` is used like a dict of texts. `Pairs` is a list of its (key, text) pairs as they were when it was taken; a text is unpacked as it is
reached. What comes out is exactly the text that went in."""
import zlib
from collections.abc import Sequence

LEVEL = 3                # 6 packs a page 6% smaller in half as much time again, and the pages are packed while a new server warms up
SHORT = 200              # a shorter text is kept as it is: packing would not pay
SAMPLE = 32 * 1024       # the first long texts are the dictionary for the rest (zlib looks back at most this far): pages share their field names


class Texts:
    """{key: text}, the longer texts compressed. Not locked: its owner holds a lock around writes, as around a dict."""
    __slots__ = ("_d", "_dict", "_choosing")

    def __init__(self, like: "Texts | None" = None):
        """`like`: another Texts whose packed texts this one may take over as they are (the copy a new read replaces)."""
        self._d: dict = {}
        self._dict: bytes = like._dict if like is not None else b""
        self._choosing: list | None = [] if not self._dict else None

    def _pack(self, text: str):
        if not isinstance(text, str) or len(text) < SHORT:
            return text
        try:
            raw = text.encode("utf-8")
        except UnicodeEncodeError:           # half a character pair: kept as it is
            return text
        if not self._dict:
            c = zlib.compressobj(LEVEL)
        else:
            c = zlib.compressobj(LEVEL, zdict=self._dict)
        return c.compress(raw) + c.flush()

    def _text(self, v):
        if not isinstance(v, bytes):
            return v
        return zlib.decompressobj(zdict=self._dict).decompress(v).decode("utf-8")

    def _sample(self, text) -> None:
        """The dictionary, chosen once from the first long texts (some of each, so more than one market's pages are in it), then never
        changed: what was packed before has none and is read all the same."""
        if self._choosing is None or not isinstance(text, str) or len(text) < SAMPLE // 8:
            return
        self._choosing.append(text[:SAMPLE // 2].encode("utf-8", "ignore"))
        if sum(map(len, self._choosing)) >= SAMPLE:
            self._dict, self._choosing = b"".join(self._choosing)[-SAMPLE:], None

    def __setitem__(self, key, text) -> None:
        self._d[key] = self._pack(text)
        self._sample(text)

    def take(self, key, text, old: "Texts | None") -> None:
        """Set `key` to `text`, keeping `old`'s packed copy when it holds the same text (nothing new made for it)."""
        have = old._d.get(key) if old is not None and old._dict == self._dict else None
        if have is not None and old._text(have) == text:
            self._d[key] = have
        else:
            self[key] = text

    def get(self, key, default=None):
        v = self._d.get(key)
        return default if v is None else self._text(v)

    def __getitem__(self, key):
        return self._text(self._d[key])

    def pop(self, key, default=None):
        v = self._d.pop(key, None)
        return default if v is None else self._text(v)

    def drop(self, key) -> None:
        self._d.pop(key, None)

    def __contains__(self, key) -> bool:
        return key in self._d

    def __len__(self) -> int:
        return len(self._d)

    def __iter__(self):
        return iter(self._d)

    def held(self) -> int:
        """Its size in bytes, about, from a sample of its texts (memguard.module_sizes)."""
        import sys
        kept = list(self._d.items())
        some = kept[::max(1, len(kept) // 200)]
        return sys.getsizeof(self._d) + int(sum(sys.getsizeof(k) + sys.getsizeof(v) + 16 for k, v in some) / max(1, len(some)) * len(kept))

    def keys(self):
        return self._d.keys()

    def items(self) -> "Pairs":
        return self.pairs()

    def pairs(self, prefix: str = "") -> "Pairs":
        """The (key, text) pairs whose key starts with `prefix`, in the keys' order, as they are now."""
        return Pairs(self, sorted((k for k in self._d if k.startswith(prefix)) if prefix else self._d))


class Pairs(Sequence):
    """The (key, text) pairs of a Texts as they were when this was made, each text unpacked when it is reached. A later write to the Texts
    doesn't change it."""
    __slots__ = ("_of", "_kv")

    def __init__(self, of: Texts, keys: list):
        self._of, self._kv = of, [(k, of._d[k]) for k in keys]

    def __len__(self) -> int:
        return len(self._kv)

    def __getitem__(self, i):
        if isinstance(i, slice):
            return [(k, self._of._text(v)) for k, v in self._kv[i]]
        k, v = self._kv[i]
        return k, self._of._text(v)

    def __iter__(self):
        text = self._of._text
        for k, v in self._kv:
            yield k, text(v)

    def keys_only(self) -> list:
        return [k for k, _ in self._kv]

    def packed(self) -> list:
        """The pairs as they are held, nothing unpacked: a pass that saw a key's text knows by the same object that it hasn't changed since."""
        return self._kv

    def __eq__(self, other) -> bool:
        return isinstance(other, (list, tuple, Pairs)) and list(self) == list(other)

    __hash__ = None
