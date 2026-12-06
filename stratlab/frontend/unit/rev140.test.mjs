// rev140 (LIVE24 B, 6 Dec: on a phone the Library's "Rules and details" toggle was 20 px tall): every row's detail toggle is at least the
// 24 px tap target WCAG 2.2 asks for
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const css = readFileSync(new URL("../src/styles.css", import.meta.url), "utf8");

test("the table's detail toggle is a 24 px tap target", () => {
  const rule = css.match(/\.k-detail-btn \{[^}]*\}/)?.[0] ?? "";
  assert.match(rule, /min-height: 24px/);
});
