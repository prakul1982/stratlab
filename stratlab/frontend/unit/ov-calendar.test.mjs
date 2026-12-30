import assert from "node:assert/strict";
import { register } from "node:module";
import { test } from "node:test";

// The Calendar as approved on 29 Dec 2026 (picture 48): what a day's box says, and which day the page opens on
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const { dayLines, firstDay, spanName, weeksGrid } = await import("../src/lib/calendarWeeks.ts");
const { actionRows, callRows, factWords } = await import("../src/lib/calendarRows.ts");
const at = (type, name, more = {}) => ({ id: `${type}:${name}`, date: "2026-12-29", type, name, to: "/", detail: "", ...more });
const cell = (rows, waiting = 0) => ({ date: "2026-12-29", rows, count: rows.length + waiting, weekend: false });
const say = (lines) => lines.map((l) => ("row" in l ? l.row.name : `${l.n} ${l.type}`));

test("a day's first lines: every date by name while they fit, then the kind with the most says how many", () => {
  assert.deepEqual(say(dayLines(cell([at("event", "Expiry"), at("ipo", "A"), at("ipo", "B")]), "kind")), ["Expiry", "A", "B"]);
  const busy = [at("event", "Expiry"), at("action", "Can Fin"), at("action", "Vedanta"), ...Array.from({ length: 14 }, (_, i) => at("call", `Call ${i}`))];
  assert.deepEqual(say(dayLines(cell(busy), "kind")), ["Expiry", "Can Fin", "Vedanta", "14 call"]);
  const all = [at("event", "E1"), at("event", "E2"), at("action", "A1"), at("action", "A2"), at("results", "R1"), at("ipo", "I1"), at("ipo", "I2"), at("call", "C1")];
  assert.equal(dayLines(cell(all), "kind").reduce((n, l) => n + ("row" in l ? 1 : l.n), 0), 8, "no date is left out of the lines");
});

test("results still to be read are in the count, and the reader's own stock keeps its name when theirs come first", () => {
  assert.deepEqual(say(dayLines(cell([at("results", "R1")], 40), "kind")), ["41 results"]);
  const rows = [at("results", "Mine", { mine: true }), ...Array.from({ length: 9 }, (_, i) => at("results", `R${i}`))];
  assert.deepEqual(say(dayLines(cell(rows), "mine")), ["Mine", "9 results"]);
});

test("the page opens on today, or on the first day with a date", () => {
  const on = (date) => ({ ...at("event", `E${date}`), date });
  assert.equal(firstDay(weeksGrid([on("2026-12-29"), on("2026-12-31")], "2026-12-29", "2", "kind"), "2026-12-29"), "2026-12-29");
  assert.equal(firstDay(weeksGrid([on("2026-12-31")], "2026-12-29", "2", "kind"), "2026-12-29"), "2026-12-31");
  assert.equal(firstDay(weeksGrid([], "2026-12-29", "2", "kind"), "2026-12-29"), "2026-12-29");
  assert.equal(spanName("2026-12-29", "2"), "Two weeks");
  assert.equal(spanName("2026-12-29", "c:2026-12-30..2027-01-14"), "30 Dec to 14 Jan");
});

test("a call's time stands alone and an assumed zone is said in words; a dividend's box names its record date", () => {
  const call = { id: "1", region: "IN", symbol: "X", name: "X Ltd", date: "2026-12-29", until: "2026-12-30", time: "16:00", type_label: "Analyst or investor meet", mine: false };
  const [a] = callRows([call], "2027-01-10", () => "16:00 IST (assumed: the notice gives no zone)"), [b] = callRows([{ ...call, until: null, time: null }], "2027-01-10", () => null);
  assert.deepEqual([a.value, a.line], ["16:00 IST", "Analyst or investor meet, to Wed 30 Dec, time zone assumed"]);
  assert.deepEqual([b.value, b.line], ["no time given", "Analyst or investor meet"]);
  const [d] = actionRows([{ id: "9", region: "IN", symbol: "CANFIN", name: "Can Fin Homes", ex_date: "2026-12-29", kind: "dividend", label: "Interim dividend", amount: 8.5, currency: "INR", record_date: "2026-12-29" }], "2027-01-10");
  assert.equal(d.line, "Interim dividend, ex-date");
  assert.deepEqual(d.fact, ["Record date 29 Dec", "₹8.50 a share"]);
  // on a long day, drawn as rows, nothing the box said is lost: the record date, a published figure's hour
  assert.equal(factWords(d), "record date 29 Dec");
  assert.equal(factWords({ fact: ["Record date", "29 Dec"] }), "record date");
  assert.equal(factWords({ fact: ["Published, 16:00 IST", "4.2%"] }), "published, 16:00 IST");
  assert.equal(factWords({ fact: ["Time", "16:00 IST"] }), null);
});
