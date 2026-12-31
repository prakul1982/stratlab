"""The engine's artifact store (plan sections 3.1 and 6), on top of the shared store (app/computed.py).

- An artifact is kept under hashing.stage_key(stage, STAGE_VERSION[stage], sorted input hashes): the same inputs under the same code find
  it, any change in an input or a stage bump is a new key. Nothing is ever "kept forever and re-read on five special cases": a changed input
  is simply another key.
- What is kept is {"hash": content hash, "value": JSON} (large values zlib-compressed); a read whose content no longer matches its hash is a
  miss, never served.
- The publish pointer (`publish` / `published`) names the last model of a theme that passed its gates: readers get that one
  (last-known-good) whatever the newest build did. It moves only through `publish`, which serve.py calls on a pass.
- Backends: ComputedBackend (the shared store, kinds "engine:<stage>" and "engine:publish") and MemoryBackend (bounded; tests, golden runs,
  and the fallback for a value the shared store refuses as too large). No module-level cache holds theme data: a Store is an object, the
  caller decides its lifetime (no-leak, plan section 6).
"""
from __future__ import annotations

import base64
import hashlib
import json
import time
import zlib
from collections import OrderedDict
from typing import Any, Callable

from . import hashing, versions

KIND_PREFIX = "engine:"
PUBLISH_KIND = "engine:publish"
COMPRESS_OVER = 64 * 1024           # bytes of canonical JSON above which a value is kept compressed
MEMORY_MAX = 256                    # items a MemoryBackend keeps (oldest dropped first)


class MemoryBackend:
    """A bounded in-process backend: {(kind, key): entry}, least recently used dropped past `max_items`."""

    def __init__(self, max_items: int = MEMORY_MAX):
        self.max_items = max_items
        self._d: OrderedDict = OrderedDict()

    def get(self, kind: str, key: str) -> dict | None:
        k = (kind, key)
        if k not in self._d:
            return None
        self._d.move_to_end(k)
        return self._d[k]

    def put(self, kind: str, key: str, entry: dict, label: str = "", region: str = "") -> bool:
        k = (kind, key)
        self._d[k] = entry
        self._d.move_to_end(k)
        while len(self._d) > self.max_items:
            self._d.popitem(last=False)
        return True

    def drop(self, kind: str, key: str) -> None:
        self._d.pop((kind, key), None)

    def __len__(self) -> int:
        return len(self._d)


# perf211 (the live US software build, 23 Dec: 794 s holding the heavy-work turn): one company's figures take 2 to 4 ms to work out from its
# stored pieces and are keyed by its close, so each day's build kept every company's again: a row and a rewrite of the kind's whole index (one
# entry a company a day, never trimmed) for each of some hundreds of companies. They are worked out in the build instead, never kept
NOT_KEPT = frozenset({KIND_PREFIX + "figures"})


class ComputedBackend:
    """The shared store (app/computed.py): kind "engine:<stage>", key [stage key]. A value it refuses (too large, store down) is kept in a
    bounded memory backend instead, so a build is never lost within the process. The stages in NOT_KEPT are never read or kept."""

    def __init__(self, spill: MemoryBackend | None = None):
        self.spill = spill if spill is not None else MemoryBackend(32)

    def get(self, kind: str, key: str) -> dict | None:
        if kind in NOT_KEPT:
            return None
        from .. import computed
        got = computed.get(kind, [key], count=False)
        if got is not None and isinstance(got.get("value"), dict):
            return got["value"]
        return self.spill.get(kind, key)

    def put(self, kind: str, key: str, entry: dict, label: str = "", region: str = "") -> bool:
        if kind in NOT_KEPT:
            return True
        from .. import computed
        kept = computed.put(kind, [key], entry, label=label, region=region, meta={"rules": versions.ENGINE_VERSION})
        if kept is None:
            self.spill.put(kind, key, entry)
        return True

    def drop(self, kind: str, key: str) -> None:
        from .. import computed
        self.spill.drop(kind, key)
        if computed.has(kind, [key]):
            computed.remove(kind, computed.hkey([key]))


def _pack(value: Any) -> dict:
    raw = hashing.canonical(value)
    h = hashing.PREFIX + hashlib.sha256(raw).hexdigest()
    if len(raw) > COMPRESS_OVER:
        return {"hash": h, "z": base64.b64encode(zlib.compress(raw, 6)).decode("ascii")}
    return {"hash": h, "value": json.loads(raw)}


def _unpack(entry: dict | None) -> Any:
    """The value of a kept entry, or None when there is none or its content no longer matches its hash."""
    if not isinstance(entry, dict) or "hash" not in entry:
        return None
    if "z" in entry:
        try:
            raw = zlib.decompress(base64.b64decode(entry["z"]))
        except (ValueError, zlib.error):
            return None
        value = json.loads(raw)
    elif "value" in entry:
        value = entry["value"]
    else:
        return None
    return value if hashing.content_hash(value) == entry["hash"] else None


class Store:
    def __init__(self, backend=None):
        self.backend = backend if backend is not None else ComputedBackend()

    @staticmethod
    def key(stage: str, input_hashes) -> str:
        return hashing.stage_key(stage, versions.version(stage), input_hashes)

    def get(self, stage: str, input_hashes) -> Any:
        """The artifact kept for these inputs under the stage's current version, or None."""
        return _unpack(self.backend.get(KIND_PREFIX + stage, self.key(stage, input_hashes)))

    def put(self, stage: str, input_hashes, value: Any, label: str = "", region: str = "") -> str:
        """Keep an artifact; returns its stage key."""
        k = self.key(stage, input_hashes)
        self.backend.put(KIND_PREFIX + stage, k, _pack(value), label=label, region=region)
        return k

    def get_or_build(self, stage: str, input_hashes, build: Callable[[], Any], label: str = "", region: str = "") -> Any:
        """The kept artifact, else `build()` kept and returned. `build` must be pure in its inputs (the leak test holds it to that)."""
        got = self.get(stage, input_hashes)
        if got is not None:
            return got
        value = build()
        self.put(stage, input_hashes, value, label=label, region=region)
        return value

    # ---------- the publish pointer (last-known-good) ----------
    @staticmethod
    def _pub_key(region: str, theme_id: str) -> str:
        return f"{region}:{theme_id}"

    def publish(self, region: str, theme_id: str, model_key: str, model_hash: str, grade: str, report_hash: str = "") -> dict:
        """Move the theme's publish pointer to a model that passed its gates. Only serve.py calls this, and only on a pass."""
        ptr = {"model_key": model_key, "model_hash": model_hash, "grade": grade, "report_hash": report_hash, "at": time.time(),
               "engine": versions.ENGINE_VERSION}
        self.backend.put(PUBLISH_KIND, self._pub_key(region, theme_id), _pack(ptr), label=theme_id, region=region)
        return ptr

    def published(self, region: str, theme_id: str) -> dict | None:
        return _unpack(self.backend.get(PUBLISH_KIND, self._pub_key(region, theme_id)))

    # ---------- the last good build (serve170: best.py) ----------
    # One pointer a theme and market, beside the publish pointer: the last build whose whole grade (its model's gates and its documents', the
    # switch's checks) had no P0, with that grade. Overwritten in place, so it never grows; the model it names is the one kept under its key.
    def keep_good(self, region: str, theme_id: str, model_key: str, graded: dict) -> dict:
        ptr = {"model_key": model_key, "graded": graded, "at": time.time(), "engine": versions.ENGINE_VERSION}
        self.backend.put(PUBLISH_KIND, self._pub_key(region, theme_id) + ":good", _pack(ptr), label=theme_id, region=region)
        return ptr

    def good(self, region: str, theme_id: str) -> dict | None:
        return _unpack(self.backend.get(PUBLISH_KIND, self._pub_key(region, theme_id) + ":good"))

    # ov r32: the last passing build's medians with the companies in each (median_watch.py): one record a theme, written over
    def keep_medians(self, region: str, theme_id: str, value: dict) -> None:
        self.backend.put(PUBLISH_KIND, self._pub_key(region, theme_id) + ":medians", _pack(value), label=theme_id, region=region)

    def medians(self, region: str, theme_id: str) -> dict | None:
        return _unpack(self.backend.get(PUBLISH_KIND, self._pub_key(region, theme_id) + ":medians"))

    def put_model(self, model_key: str, value: Any, label: str = "", region: str = "") -> None:
        """Keep a built model under its own stage key (serve.py: the key the publish pointer names)."""
        self.backend.put(KIND_PREFIX + "model", model_key, _pack(value), label=label, region=region)

    def get_model(self, model_key: str) -> Any:
        return _unpack(self.backend.get(KIND_PREFIX + "model", model_key))
