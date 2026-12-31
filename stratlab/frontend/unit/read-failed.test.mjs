// 31 Dec 2026: a US company that files no statements said "The statements couldn't be read" three times, each with a Try again that could only say it again.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
globalThis.window ??= {};
const { ApiError, unread } = await import("../src/lib/http.ts");
const read = (p) => readFileSync(new URL(`../src/components/${p}`, import.meta.url), "utf8");

test("an answer of 'there is none' is told apart from a read that failed", () => {
  const e = new ApiError("ZZZ files no annual reports."); e.status = 404;
  assert.deepEqual(unread(e, "x"), { text: "ZZZ files no annual reports.", none: true });
  const f = new ApiError("The source didn't answer."); f.status = 502;
  assert.deepEqual(unread(f, "x"), { text: "The source didn't answer.", none: false });
  assert.deepEqual(unread(undefined, "The peers couldn't be read."), { text: "The peers couldn't be read.", none: false });
});
test("every card of a company's stored figures uses it, and a box never repeats what the card above says", () => {
  for (const f of ["ShareholdingHistory", "CompanyPeers", "company/DcfCard", "UsFilings", "Deals", "company/CompanyYears"]) assert.match(read(`${f}.tsx`), /<ReadFailed title=.* none=.* why=\{error\} again=/, f);
  assert.match(read("company/CompanyYears.tsx"), /!\(error && !v\) && \{ id: "co-statements"/);
  assert.match(read("kit/States.tsx"), /why\.none \? <EmptyState title=\{none\}>/);
});
