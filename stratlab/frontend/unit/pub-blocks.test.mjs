// The public pages in the shared boxes (30 Dec 2026, the overhaul): what the build writes and what the app draws are the same words, and the pictures' sums are right.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const { DEFAULT_BUSINESS, inline, LEGAL_BLOCKS, legalCards, legalRow } = await import("../src/content/legal.ts");
const { ABOUT_BLOCKS } = await import("../src/content/about.ts");
const { inOrder, libFacts, ORDERS, stackDots } = await import("../src/lib/ruleMarks.ts");
import { dueYear, nextAdvanceTaxDue, TAX_TRIAL_LINE, TAX_TRIAL_PAUSED, taxMissLine } from "../src/content/taxLanding.ts";

const read = (p) => readFileSync(new URL("../" + p, import.meta.url), "utf8");

test("a policy's cards hold every line of it, in its order", () => {
  for (const [path, blocks] of [...Object.entries(LEGAL_BLOCKS), ["/about", ABOUT_BLOCKS]]) {
    const { lead, cards } = legalCards(blocks);
    const back = [...lead, ...cards.flatMap((c) => [...(c.h ? [{ h: c.h }] : []), ...c.blocks])];
    assert.deepEqual(back, blocks, path);
    // halves stand in pairs, so no card has a hole beside it
    let run = 0;
    for (const c of [...cards, {}]) { if (c.half) run += 1; else { assert.equal(run % 2, 0, `${path}: halves in pairs`); run = 0; } }
  }
});

test("a line of a list keeps every word: a page to open, an address to write to, or words", () => {
  const letters = (w) => w.replace(/[^A-Za-z0-9@.₹]+/g, "");
  for (const blocks of [...Object.values(LEGAL_BLOCKS), ABOUT_BLOCKS]) for (const b of blocks) if ("ul" in b) for (const li of b.ul) {
    const line = typeof li === "string" ? li : li.text, r = legalRow(line, DEFAULT_BUSINESS);
    assert.equal(letters((r.head?.s ?? "") + r.rest.map((t) => t.s).join("")), letters(inline(line, DEFAULT_BUSINESS).map((t) => t.s).join("")), line);
  }
});

test("the sign-in page's own HTML says what the app draws beside the card", () => {
  const app = read("src/components/pub/SignInParts.tsx"), html = read("scripts/seoPages.mjs");
  for (const w of ["Test it on years of real prices, read any company from its own filings, and work out your share tax.", ">Sign in</", ">Sign up</"]) {
    assert.ok(app.includes(w), `the app: ${w}`); assert.ok(html.includes(w), `the HTML: ${w}`);
  }
});

const rule = (id, ret, hold, mdd, more = {}) => ({ id, stats: { ret, buy_hold: hold, mdd, unseen: null, trades: 5 }, vs_hold: hold == null ? null : { ret, hold, gap: ret - hold }, verdict: { verdict: "mixed", checks: [] }, ...more });
test("the rules stand in the order asked for, one with no such figure last, and the list as it was is not touched", () => {
  const rows = [rule("a", 10, 50, -30), rule("b", 90, 20, -60), rule("c", 40, null, -5), rule("never", 99, 1, -1, { ran: false })];
  const ids = (by) => inOrder(rows, by).map((e) => e.id);
  assert.deepEqual(ids(""), ["a", "b", "c", "never"]);
  assert.deepEqual(ids("ret"), ["b", "c", "a", "never"]);
  assert.deepEqual(ids("fall"), ["c", "a", "b", "never"]);
  assert.deepEqual(ids("gap").slice(-1), ["c"], "nothing to compare with: last");
  assert.deepEqual(rows.map((e) => e.id), ["a", "b", "c", "never"]);
  assert.ok(ORDERS.every((o) => o.label && !/best|top/i.test(o.label)), "an order is a figure's name, never a ranking");
});

test("two rules at the same place stand one over the other, each in its place left to right", () => {
  assert.deepEqual(stackDots([0.1, 0.5, 0.9], 40), [0, 0, 0]);
  const same = stackDots([0.5, 0.5, 0.5], 40);
  assert.equal(new Set(same).size, 3, "no dot hides another");
  assert.equal(libFacts([rule("a", 10, 50, -30), rule("b", 90, 20, -60)]).ahead, 1);
});

test("the tax page's year of due dates, and its words while payments are paused", () => {
  assert.deepEqual(dueYear(nextAdvanceTaxDue(new Date("2026-12-30T06:00:00Z"))).map((d) => d.date), ["2026-06-15", "2026-09-15", "2026-12-15", "2027-03-15"]);
  assert.deepEqual(dueYear(nextAdvanceTaxDue(new Date("2027-04-02T06:00:00Z"))).map((d) => d.date), ["2027-06-15", "2027-09-15", "2027-12-15", "2028-03-15"]);
  assert.match(TAX_TRIAL_LINE, /₹499/); assert.doesNotMatch(TAX_TRIAL_PAUSED, /₹/, "nothing to pay is offered while nothing can be paid");
  const due = nextAdvanceTaxDue(new Date("2026-12-30T06:00:00Z"));
  assert.match(taxMissLine(due), /on the sample below\.$/); assert.doesNotMatch(taxMissLine(due, false), /sample/, "beside the visitor's own figures no sample is on the page");
});
