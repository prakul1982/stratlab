// Net worth as approved (30 Dec 2026): every rupee owned is in one row of "How soon you can use it"; the lists keep the sorting their tables had.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const { soonRows } = await import("../src/lib/netWorthPicture.ts"), { sortRows } = await import("../src/lib/sortRows.ts");
const row = (cls, value) => ({ id: cls, kind: cls, class: cls, label: cls, name: cls, value, basis: "calculated" });
const sum = (rows) => rows.reduce((a, r) => a + r.value, 0);

test("how soon: every class the server knows, and one it adds later, falls in one row, and the rows add up to the server's total to the rupee", () => {
  const server = readFileSync(new URL("../../backend/app/money_networth.py", import.meta.url), "utf8");
  const classes = ["stocks_in", "stocks_us", "mf", "cash", "crypto", "deposits", "epf", "ppf", "nps", "gold", "sgb", "property", "other"];
  for (const c of classes) assert.match(server, new RegExp(`"${c}"`), c);
  const all = [...classes, "a_new_class"].map((c, i) => row(c, 1000.4 + i * 10.3));
  const rows = soonRows(all);
  assert.deepEqual(rows.map((r) => r.id), ["week", "matures", "locked", "sell"]);
  assert.equal(sum(rows), all.reduce((a, r) => a + Math.round(r.value), 0));   // the server's total is its rounded classes added up
  assert.equal(rows[1].value, Math.round(all[5].value));
});
test("how soon: the fourth row is there only when something has to be sold first; what has no value yet counts nothing", () => {
  assert.deepEqual(soonRows([row("cash", 500), row("epf", 400), row("gold", null)]).map((r) => [r.id, r.value]), [["week", 500], ["matures", 0], ["locked", 400]]);
});
test("sorting: as they came, by any way, and what has no value stands last either way", () => {
  const rows = [{ n: "b", v: 2 }, { n: "a", v: null }, { n: "c", v: 9 }], ways = [{ value: "up", label: "", of: (r) => r.v }, { value: "down", label: "", of: (r) => r.v, down: true }, { value: "name", label: "", of: (r) => r.n }];
  const names = (w) => sortRows(rows, ways, w).map((r) => r.n).join("");
  assert.deepEqual([names(""), names("up"), names("down"), names("name"), names("gone")], ["bac", "bca", "cba", "abc", "bac"]);
});
