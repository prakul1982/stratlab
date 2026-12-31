// 31 Dec 2026: "ATM 25000" stood beside "NIFTY 25,010" and the Legs table said 25400 where every line round it said 25,400: a level or a strike goes through strikeText.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
test("no page prints a bare strike or centre", () => {
  for (const p of ["src/pages/OptionsPage.tsx", "src/components/paper/OptionSession.tsx", "src/pages/OptionsSession.tsx", "src/components/OptionModel.tsx"]) {
    const s = readFileSync(new URL("../" + p, import.meta.url), "utf8");
    assert.doesNotMatch(s, /(?:ATM|centre|Strike) \{\w+\.(?:atm|center|strike)\}/, p);
  }
});
