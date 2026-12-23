"""Content hashing (plan section 6): one canonical JSON form and its sha256, so the same content always has the same key on every machine and
every run, and any change in it a new key.

Canonical form: JSON with sorted keys, no spaces, UTF-8 (no ASCII escaping); pydantic contracts by their JSON form (aliases on); sets sorted;
tuples as lists; dates and datetimes in ISO form; -0.0 as 0.0; floats in Python's shortest round-trip repr. NaN and infinities are refused:
a figure that is not a number is a state (FigureValue.state), never a float.
"""
from __future__ import annotations

import hashlib
import json
import math
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel

PREFIX = "sha256:"


def _plain(x: Any) -> Any:
    if isinstance(x, BaseModel):
        return _plain(x.model_dump(mode="json", by_alias=True))
    if isinstance(x, dict):
        return {str(k): _plain(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_plain(v) for v in x]
    if isinstance(x, (set, frozenset)):
        return sorted((_plain(v) for v in x), key=lambda v: json.dumps(v, sort_keys=True, default=str))
    if isinstance(x, bool) or x is None or isinstance(x, (int, str)):
        return x
    if isinstance(x, float):
        if math.isnan(x) or math.isinf(x):
            raise ValueError("a NaN or infinite float has no canonical form: give the figure a state instead")
        return 0.0 if x == 0 else x
    if isinstance(x, (datetime, date)):
        return x.isoformat()
    raise TypeError(f"no canonical form for {type(x).__name__}")


def canonical(x: Any) -> bytes:
    """The canonical JSON bytes of `x`."""
    return _dumped(_plain(x))


def _dumped(plain: Any) -> bytes:
    return json.dumps(plain, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


def content_hash(x: Any) -> str:
    """"sha256:<hex>" of the canonical form."""
    return PREFIX + hashlib.sha256(canonical(x)).hexdigest()


def stage_key(stage: str, version: int, input_hashes) -> str:
    """The key of a stage's artifact (plan 3.1): sha256 of (stage, its version, the sorted input hashes). The inputs' order never matters."""
    return content_hash({"stage": stage, "version": int(version), "inputs": sorted(str(h) for h in input_hashes)})


def model_hash(model) -> str:
    """A theme model's content hash, without the time it was built (header.built_at): two builds of the same inputs hash the same (the leak
    test, plan section 6)."""
    d = _plain(model)
    if isinstance(d, dict) and isinstance(d.get("header"), dict):
        d = {**d, "header": {k: v for k, v in d["header"].items() if k != "built_at"}}
    return PREFIX + hashlib.sha256(_dumped(d)).hexdigest()          # us211: `d` is plain already
