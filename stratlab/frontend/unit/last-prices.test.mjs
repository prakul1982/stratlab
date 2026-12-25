import test from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
globalThis.window ??= { STRATLAB_CONFIG: { API_BASE: "", SUPABASE_URL: "", SUPABASE_ANON_KEY: "" } };
const mem = new Map();
globalThis.localStorage ??= { getItem: (k) => mem.get(k) ?? null, setItem: (k, v) => mem.set(k, String(v)), removeItem: (k) => mem.delete(k) };

// Release 242: a price whose source isn't answering is said by its day, whatever the market is doing: never "Last close", never "today"
test("a kept price says its day in every phase of the market", async () => {
  const { priceLabel } = await import("../src/lib/research.ts");
  const day = (d) => `<${d}>`;
  for (const c of [{ market_open: true }, { market_open: false, phase: null }, { market_open: false, phase: "pre_open" }, { market_open: false, phase: "settling" }]) {
    assert.deepEqual(priceLabel({ ...c, quote_day: "2026-10-14", kept: true }, "2026-10-15", day), { label: "Last price we have, <2026-10-14>", since: "on <2026-10-14>" });
  }
  assert.deepEqual(priceLabel({ market_open: true, quote_day: null, kept: true }, "2026-10-15", day), { label: "Last price we have", since: "" });
  assert.deepEqual(priceLabel({ market_open: true, quote_day: "2026-10-15" }, "2026-10-15", day), { label: null, since: "today" });
});
