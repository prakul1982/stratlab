import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const css = readFileSync(new URL("../src/styles.css", import.meta.url), "utf8");

test("a card's summary fills the card's width (no 92ch cap leaving the right third empty)", () => {
  const rule = css.match(/^\.k-lede \{[^}]*\}/m)?.[0] ?? "";
  assert.match(rule, /max-width: none/);
  assert.doesNotMatch(rule, /92ch/);
  assert.match(css, /\.k-page-head > \.k-lede \{[^}]*max-width: 64ch/);      // a page's own lede under its title keeps its reading width
});
