import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
import { test } from "node:test";

// Invite friends, Get the app and All features as approved on 29 Dec 2026 (pictures 39 to 41)
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const { earned, inviteRows } = await import("../src/lib/invite.ts");
const { ALL_PAGES } = await import("../src/lib/nav.ts");
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

test("every case of the old invites table is a box, and a count with a cap has a bar", () => {
  const all = { code: "x", link: "y", joined: 6, months: 3, use_months: 2, paid_months: 2, extras: 1, extra_days: 8, waiting_to_subscribe: 1, bonus_this_month: 5, bonus_used: 1, bonus_cap: 5, bonus: 5, banked_days: 30, free_basic_until: "2026-11-01T00:00:00Z" };
  for (const plan of ["free", "pro"]) {
    const boxes = earned(all, plan);
    assert.equal(boxes.length, inviteRows(all, plan).length + 1);
    assert.ok(boxes.every((b) => b.note && !/^This (year|month):/.test(b.name)), "each has its own words, none falls through");
    assert.deepEqual(boxes.filter((b) => b.cap).map((b) => [b.id, b.used, b.cap]), [["use", 2, 2], ["paid", 2, 2], ["ran", 1, 5]]);
  }
  assert.equal(earned(all, "pro").find((b) => b.id === "kept").note, "starts if your Pro plan stops");
  assert.equal(earned(all, "free").find((b) => b.id === "until").value, "Until 1 Nov 2026");
});

test("every page of the menu has a drawing of its own in All features", () => {
  const look = read("src/lib/pageLook.ts");
  for (const { page } of ALL_PAGES) assert.ok(look.includes(`"${page.to}": [`), page.to);
});

test("the install steps keep every way in, and a browser that can't notify is told so", () => {
  const steps = read("src/components/InstallSteps.tsx");
  for (const w of ["Android", "iPhone or iPad", "Computer", "Add to Home Screen, then Add", "Install app"]) assert.ok(steps.includes(w), w);
  assert.match(read("src/components/PhoneCard.tsx"), /This browser can't show notifications/);
});
