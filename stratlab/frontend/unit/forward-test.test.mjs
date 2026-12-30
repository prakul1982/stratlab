import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { SAMPLE, SAMPLE_START, sampleSession } from "../src/lib/forwardTest.ts";

test("Forward test's sample adds up as a real session does, and is said to be a sample", () => {
  const x = sampleSession(), results = x.rows.filter((r) => r.result != null).map((r) => r.result);
  assert.equal(x.rows.length, SAMPLE.length);
  assert.equal(results.length, x.trades);
  assert.ok(Math.abs(results.reduce((a, b) => a + b, 0) - x.made) < 1e-9);
  assert.ok(Math.abs(x.curve.at(-1) - SAMPLE_START - x.made) < 1e-9);
  assert.equal(x.won, results.filter((r) => r > 0).length);
  assert.ok(x.won < x.trades && x.fall > 0);                                    // a loss is shown, not only gains
  // charges on both sides are taken off: 40 shares from 1,398 to 1,431.50 less 40 and 42
  assert.ok(Math.abs(results[0] - (40 * 33.5 - 82)) < 1e-9);
  const page = readFileSync(new URL("../src/pages/trade/SignalsPage.tsx", import.meta.url), "utf8");
  assert.match(page, /<KeptBox id="sample" testId="sg-sample" name="Your sessions" note="a sample, until you start your own" tools=\{<Tag>Sample<\/Tag>\}/);  // (changed on purpose, 30 Dec, the overhaul the owner approved 29 Dec: the box can be closed and moved again)
  assert.match(page, /\{!own && <SampleOne \/>\}/);
});
