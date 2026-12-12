"""A: every AI call stage A makes goes through one `Asker`: bounded, cached and recordable (plan 5 "answers.json.gz", owner decision 9).

- Each call is keyed by the content hash of (purpose, system prompt, text). A recorded answer under that key is used as it is (golden runs
  and tests: no live call, no cost); else a kept answer in the store (stage "membership", key ["ai", <hash>]); else, when an `ask` is given
  and the theme's budget is not spent, the provider is asked once and its answer kept (and recorded, when recording).
- The budget (BUDGET, about 25 calls per theme build) counts live calls only. A call refused by the budget, or with no `ask`, answers None:
  the stage then uses its rule path, which every stage has.
- `ask(system, text) -> dict` is the app's provider (theme_routes._ask in production). Nothing here holds theme data between builds: an
  Asker is made per build."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from .. import hashing

BUDGET = 25


@dataclass
class Asker:
    ask: Callable[[str, str], Any] | None = None
    recorded: dict[str, Any] | None = None          # {key: answer}: answers to replay (golden answers.json.gz, tests)
    record: bool = False                            # keep every answer this build got in `recorded`
    budget: int = BUDGET
    store: Any = None                               # a theme_engine.store.Store, or None
    model: str = "ai:quick"
    calls: int = 0                                  # live calls made
    replayed: int = 0                               # answers taken from `recorded` or the store
    skipped: list[str] = field(default_factory=list)   # purposes refused (no ask, budget spent)
    log: list[dict] = field(default_factory=list)   # [{purpose, key, how: live|recorded|kept|skipped}]

    @staticmethod
    def key(purpose: str, system: str, text: str) -> str:
        return hashing.content_hash({"purpose": purpose, "system": system, "text": text})

    def __call__(self, purpose: str, system: str, text: str) -> Any:
        k = self.key(purpose, system, text)
        if self.recorded is not None and k in self.recorded:
            self.replayed += 1
            self.log.append({"purpose": purpose, "key": k, "how": "recorded"})
            return self.recorded[k]
        if self.store is not None:
            got = self.store.get("membership", ["ai", k])
            if got is not None:
                self.replayed += 1
                self.log.append({"purpose": purpose, "key": k, "how": "kept"})
                if self.record:
                    self._keep(k, got.get("answer"))
                return got.get("answer")
        if self.ask is None or self.calls >= self.budget:
            self.skipped.append(purpose)
            self.log.append({"purpose": purpose, "key": k, "how": "skipped"})
            return None
        self.calls += 1
        try:
            ans = self.ask(system, text)
        except Exception as e:                  # the provider busy or down: the rule path for this part, asked again next build
            print("theme engine: AI not answered:", purpose, type(e).__name__, str(e)[:120])
            self.log.append({"purpose": purpose, "key": k, "how": "failed"})
            return None
        self.log.append({"purpose": purpose, "key": k, "how": "live"})
        if self.store is not None and ans is not None:
            self.store.put("membership", ["ai", k], {"answer": ans}, label=purpose)
        if self.record:
            self._keep(k, ans)
        return ans

    def _keep(self, k: str, ans: Any) -> None:
        if self.recorded is None:
            self.recorded = {}
        self.recorded[k] = ans

    def has(self, purpose: str, system: str, text: str) -> bool:
        """Whether an answer to this call is recorded or kept (a replay, free of the budget)."""
        k = self.key(purpose, system, text)
        if self.recorded is not None and k in self.recorded:
            return True
        return self.store is not None and self.store.get("membership", ["ai", k]) is not None

    @property
    def available(self) -> bool:
        """Whether a call may still be answered live (replays are always available)."""
        return self.ask is not None and self.calls < self.budget
