// Release 245 (the owner, 26 Dec: "just give me as many data points in admins as you can ... I need every data point of everything"): Admin is Home and
// one page for each job, in seven groups, with a search box; the jobs are drawn on a clock and the payments by month.
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";
import { readFileSync, readdirSync } from "node:fs";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const P = await import("../src/pages/admin/places.ts");
const J = await import("../src/pages/admin/jobsView.ts");
const M = await import("../src/pages/admin/money.ts");
const A = await import("../src/pages/admin/attention.ts");

test("the list of pages, the routes and the menu agree: every page has a view, a group and words of its own", () => {
  const page = read("src/pages/AdminPage.tsx"), views = [...page.matchAll(/^ {2}"([a-z]+\/[a-z-]+)": load\(/gm)].map((m) => m[1]);
  const keys = P.PLACES.map((p) => `${p.group}/${p.path}`);
  assert.deepEqual([...views].sort(), [...keys].sort());
  assert.equal(new Set(keys).size, keys.length);
  assert.equal(new Set(P.PLACES.map((p) => p.label)).size, P.PLACES.length, "no two pages share a name");
  for (const g of P.GROUPS) assert.ok(P.placesOf(g.id).length >= 5, g.id);
  for (const p of P.PLACES) assert.ok(p.lede.endsWith(".") && p.lede.length > 20, p.path);
  assert.match(page, /PLACES\.flatMap\(/);                                   // no page is routed by hand
  assert.match(read("src/pages/admin/AdminMenu.tsx"), /GROUPS\.map\(/);
});

test("no panel of Admin is left without a page", () => {
  const all = readdirSync(new URL("../src/pages/admin/", import.meta.url)).filter((f) => f.endsWith(".tsx"));
  const text = Object.fromEntries([...all.map((f) => [f, read(`src/pages/admin/${f}`)]), ["AdminPage.tsx", read("src/pages/AdminPage.tsx")]]);
  for (const f of all) {
    const name = f.replace(".tsx", "");
    assert.ok(Object.entries(text).some(([other, t]) => other !== f && new RegExp(`/${name}"`).test(t)), `${f} is opened from somewhere`);
  }
});

test("every address of the Admin before opens the page that took its place, with what followed it", () => {
  for (const [from, to] of Object.entries({
    "/admin/users": "/admin/people/users", "/admin/feedback": "/admin/people/feedback", "/admin/money": "/admin/money/payments", "/admin/social": "/admin/posts/linkedin", "/admin/emails": "/admin/posts/emails",
    "/admin/emails/brief": "/admin/posts/emails/brief", "/admin/data": "/admin/data/jobs", "/admin/data?job=ipo": "/admin/data/jobs?job=ipo", "/admin/data?kite=login": "/admin/data/broker?kite=login",
    "/admin/quality": "/admin/checks/market", "/admin/library": "/admin/decks/kept", "/admin/engines": "/admin/decks/themes", "/admin/system": "/admin/system/errors", "/admin/people": "/admin/people/users",
    "/admin?tab=billing": "/admin/money/payments", "/admin?tab=users&x=1": "/admin/people/users?x=1" })) {
    const [path, q] = from.split("?");
    assert.equal(P.moved(path, q ? `?${q}` : ""), to, from);
  }
  for (const here of ["/admin", "/admin/", "/admin/nothing", "/research", ...P.PLACES.map(P.placePath)]) assert.equal(P.moved(here), null, here);
  assert.equal(P.placeAt("/admin/data/jobs").label, "Jobs");
  assert.equal(P.placeAt("/admin"), null);
  // the server's links in emails: each opens a page
  const py = ["source_health", "typed_tables", "admin_jobs", "ai_providers", "autofix", "mood_job", "kite_auto", "main"].map((f) => read(`../backend/app/${f}.py`)).join("\n");
  for (const m of py.matchAll(/(?:to=|url=|, |= )"(\/admin\/[a-z]+(?:\/[a-z-]+)?)(\?[a-z=]+)?"/g)) {
    if (/"\/admin\/(billing|kite|jobs|autofix|ai|breadth|breaches)/.test(m[0])) continue;
    const to = P.moved(m[1], m[2] ?? "") ?? m[1];
    if (/^\/admin\/(users|money|social|emails|data|quality|library|engines|system|feedback|people|posts|decks|checks)/.test(m[1]) && !/\/(run|refresh)/.test(m[1])) assert.ok(P.placeAt(to.split("?")[0]), m[1]);
  }
});

test("the search box finds a page by its name first, then by what it shows, then a job or a source", () => {
  assert.equal(P.find("refund")[0].label, "Refund check");
  assert.equal(P.find("zerodha")[0].to.startsWith("/admin/data/"), true);
  assert.ok(P.find("gst").some((h) => h.label === "Invoices"));
  assert.ok(P.find("claude").some((h) => h.label === "AI and its cost"));
  const extra = [{ key: "job:x", label: "Dividends read", where: "Job", to: "/admin/data/jobs?job=corp" }];
  assert.deepEqual(P.find("dividends", extra).at(-1), extra[0]);
  assert.deepEqual(P.find("   "), []);
  assert.deepEqual(P.find("zzzz"), []);
});

test("every job the server lists has a kind, once", () => {
  const ids = J.KINDS.flatMap((k) => k.jobs);
  assert.equal(new Set(ids).size, ids.length);
  const clock = read("../backend/app/admin_jobs.py");
  for (const id of ["breadth", "ipo", "corp", "results", "fo", "holidays"]) assert.ok(clock.includes(`"${id}"`), id);
  assert.equal(J.kindOf("ipo"), "ipo");
  assert.equal(J.kindOf("a-job-made-tomorrow"), "upkeep");
  assert.equal(J.kindLabel("fo"), "F&O and exchange files");
  assert.deepEqual([J.marketOf("vix"), J.marketOf("audit-us"), J.marketOf("ipo"), J.marketOf("memory")], ["IN", "US", "both", null]);
});

test("a job's day: runs written down, what is still to come, and a planned time with nothing beside it", () => {
  const now = Date.parse("2026-12-26T06:30:00Z");                      // noon in India
  const job = { plan: { times: [540, 660, 1200], spans: [] }, last_run: null, state: "ok" };
  const runs = [["2026-12-26T03:32:00Z", "ok", null], ["2026-12-25T03:32:00Z", "bad", "x"]];
  assert.deepEqual(J.dayMarks(job, runs, "2026-12-26", now, "2026-12-20T00:00:00Z"), [{ from: 542, state: "ok" }, { from: 1200, state: "next" }]);
  // 1:30 pm: the 11:00 am one has nothing beside it for more than an hour and a half
  assert.deepEqual(J.dayMarks(job, runs, "2026-12-26", now + 90 * 60e3, "2026-12-20T00:00:00Z").map((m) => [m.from, m.state]), [[542, "ok"], [660, "none"], [1200, "next"]]);
  // never "nothing written down" for a time before the runs were first kept
  assert.deepEqual(J.dayMarks(job, [], "2026-12-26", now + 90 * 60e3, "2026-12-26T07:30:00Z").map((m) => m.state), ["next"]);
  assert.deepEqual(J.dayMarks(job, runs, "2026-12-25", now, null), [{ from: 542, state: "bad", error: "x" }]);
  // one that runs every few minutes is a stretch
  const often = { plan: { times: [], spans: [[540, 930, 1]] }, last_run: null, state: "ok" };
  assert.deepEqual(J.dayMarks(often, [["2026-12-26T03:40:00Z", "ok", null], ["2026-12-26T04:40:00Z", "ok", null]], "2026-12-26", now, null),
    [{ from: 550, to: 610, state: "ok" }, { from: 720, to: 930, state: "next" }]);
});

test("a job's two weeks are a square a day with the worst of that day", () => {
  const days = J.lastDays(Date.parse("2026-12-26T20:00:00Z"));          // 1:30 am on the 27th in India
  assert.equal(days.length, 14);
  assert.equal(days[0], "2026-12-27");
  const cells = J.dayCells([["2026-12-26T20:00:00Z", "ok", null], ["2026-12-26T19:00:00Z", "warn", "x"]], days);
  assert.deepEqual(cells.at(-1), { day: "2026-12-27", runs: 2, bad: 1, state: "warn" });
  assert.deepEqual(cells[0], { day: days[13], runs: 0, bad: 0, state: null });
  assert.equal(J.clock(0), "12:00 am");
  assert.equal(J.clock(815), "1:35 pm");
});

test("the jobs' line counts trouble apart from a job that has not run yet", () => {
  const j = (state, last_run = "2026-12-26T00:00:00Z", error = null) => ({ state, last_run, error });
  assert.equal(J.jobsLine([j("ok"), j("ok")]), "2 jobs run by themselves. Every one of them is fine.");
  assert.equal(J.jobsLine([j("ok"), j("bad"), j("warn", null)]), "3 jobs run by themselves. One is having trouble and is trying again. One hasn't run yet.");
  assert.equal(J.jobsLine([j("ok"), j("warn", null, "refused"), j("bad")]), "3 jobs run by themselves. Two are having trouble and are trying again.");
});

test("money by month: every month kept, a dollar payment in rupees, any other currency counted apart", () => {
  const row = (date, bought, total, currency = "INR") => ({ number: null, date, email: null, bought, total, currency });
  const { bars, left } = M.monthBars([row("2026-10-02", "basic", 699), row("2026-12-01", "pro", 10, "USD"), row("2026-12-05", "mystery", 99), row("2026-12-06", "pro", 9, "EUR"), row("2026-09-30", "pro", 1)], "2026-10-01", "2026-12-26", 90);
  assert.deepEqual(bars.map((b) => [b.month, b.total, b.count]), [["2026-10", 699, 1], ["2026-11", 0, 0], ["2026-12", 999, 2]]);
  assert.equal(left, 1);
  assert.equal(bars[2].parts.find((p) => p.id === "other").value, 99);
  assert.deepEqual(M.periodDays("6m", "2026-12-26"), { from: "2026-07-01", to: "2026-12-26" });
  assert.deepEqual(M.periodDays("3m", "2026-01-15"), { from: "2025-11-01", to: "2026-01-15" });
  assert.deepEqual(M.periodDays("c:2026-11-03..2026-11-20", "2026-12-26"), { from: "2026-11-03", to: "2026-11-20" });
  assert.deepEqual([940, 38400, 120000, 21000000].map(M.shortRupees), ["₹940", "₹38.4k", "₹1.2 L", "₹2.1 cr"]);
  assert.deepEqual(["halted", "pending", "cancelled", "created", "active"].map((status) => M.subState({ status, paid_count: 0 })), ["trouble", "trouble", "ended", "unpaid", "paid"]);
  assert.deepEqual(M.weeksOf([{ date: "2026-12-21" }, { date: "2026-12-26" }, { date: "2026-12-20" }, { date: "2025-01-01" }], "2026-12-26", () => 1), [0, 0, 0, 0, 0, 0, 1, 2]);
});

test("a source nobody has asked yet is not one that answers, and not one in trouble", () => {
  const s = (word, state = "ok") => ({ key: word, label: word, word, state });
  const all = [s("Working"), s("Not asked yet"), s("Retrying"), s("Fix", "bad")];
  assert.deepEqual(all.map(A.sourceDot), ["ok", "idle", "warn", "bad"]);
  assert.equal(A.sourcesLine(all), "1 of 3 answering, 1 not asked yet");
  assert.match(read("src/pages/admin/SourcesPage.tsx"), /<Light state=\{answering\(r\) \? "ok"/);   // the word's light is the dot's
});

test("a picture's box is measured when it appears, not only when its page first draws", () => {
  const s = read("src/components/viz/useSize.ts");
  assert.match(s, /const \[el, ref\] = useState<T \| null>\(null\)/);
  assert.match(s, /\}, \[el\]\);/);
});

test("Payments keeps every list and figure Money had, read only", () => {
  const s = read("src/pages/admin/PaymentsPage.tsx");
  for (const n of ["Payments", "Subscriptions", "Unpaid checkouts", "Failed payments", "Refunds", "Money by month"]) assert.ok(s.includes(`name: "${n}"`), n);
  assert.ok(s.includes("name: `${who}'s connection`"));          // (changed on purpose, Release 266: Razorpay or Cashfree, whichever takes the payments)
  assert.doesNotMatch(s, /method: "(PUT|DELETE)"/);
  assert.equal((s.match(/method: "POST"/g) ?? []).length, 1);            // "Check the setup", which only asks Razorpay
});

test("the menu's pages hold every place once, each part under the group it is listed in", () => {
  const at = P.PAGES.flatMap((p) => p.parts.map((t) => t.at));
  assert.deepEqual([...at].sort(), P.PLACES.map((p) => `${p.group}/${p.path}`).sort(), "nothing is left out and nothing stands twice");
  assert.equal(new Set(P.PAGES.map((p) => p.label)).size, P.PAGES.length);
  for (const g of P.GROUPS) assert.ok(P.pagesOf(g.id).length >= 2 && P.pagesOf(g.id).length <= 5, `${g.id} is a short list`);
  for (const p of P.PAGES) {
    assert.ok(p.lede.endsWith("."), p.label);
    assert.equal(new Set(p.parts.map((t) => t.name)).size, p.parts.length, `${p.label}: each box has a name of its own`);
    if (p.parts.length > 1) for (const t of p.parts) assert.ok(t.what && t.what.length <= 28, `${t.at}: a few words under the name`);
  }
  for (const p of P.PLACES) assert.ok(P.pageOf(p), p.path);
  assert.match(read("src/pages/AdminPage.tsx"), /<AdminHead \/>/);
  for (const f of ["JobsPage", "PaymentsPage", "SourcesPage"]) assert.match(read(`src/pages/admin/${f}.tsx`), /<AdminHead lede=/, f);   // the pages with their own words use the same top
});

test("a job that has not had its first run is grey and said so, and one that failed is not", () => {
  const j = (state, last_run = null, error = null, running = false) => ({ state, last_run, error, running });
  assert.deepEqual([j("warn"), j("warn", "2026-12-29T01:00:00Z"), j("warn", null, "It failed"), j("ok", "2026-12-29T01:00:00Z"), j("bad", null, "It failed")].map(J.jobLight), ["idle", "warn", "warn", "ok", "bad"]);
  assert.deepEqual([j("warn"), j("warn", null, "x"), j("ok", "x")].map(J.jobWord), ["not run yet", "needs a look", "fine"]);
});

test("the hours over a day's clock have room between them at every width", () => {
  for (const w of [260, 320, 390, 560, 640, 900, 1200]) {
    const at = J.hourMarks(w).map((h) => { const wide = h.text.length * 7.5, x = (h.m / 1440) * w; return h.end === "start" ? [x, x + wide] : h.end === "end" ? [x - wide, x] : [x - wide / 2, x + wide / 2]; });
    for (let i = 1; i < at.length; i++) assert.ok(at[i][0] - at[i - 1][1] >= 8, `${w}px: label ${i} touches the one before it`);
  }
});

test("Home says the invites and the students that wait for the owner, and the names that settle themselves", () => {
  const ov = (waiting) => ({ server: { waiting, ai: [], billing_enabled: true }, stats: {} });
  const mine = A.attention(ov({ invites: 2, students: 1, names: 7 }), null, []), own = A.selfFixing(ov({ invites: 2, students: 1, names: 7 }), null, []);
  assert.ok(mine.some((a) => a.to.startsWith("/admin/people/invites") && a.text.startsWith("2 ")));
  assert.ok(mine.some((a) => a.to.startsWith("/admin/money/offers") && a.text.startsWith("1 ")));
  assert.ok(!mine.some((a) => /customer/i.test(a.text)) && own.some((a) => /\b7\b/.test(a.text) && /customer/i.test(a.text)));
  const none = (w) => [...A.attention(ov(w), null, []), ...A.selfFixing(ov(w), null, [])].filter((a) => /invite|student|customer/i.test(a.text));
  assert.equal(none({ invites: 0, students: 0, names: 0 }).length, 0);
  assert.equal(none({ invites: null, students: null, names: null }).length, 0);   // a count that couldn't be read says nothing
  assert.equal(none(undefined).length, 0);
});

test("how the decks are served is drawn in one place for themes and companies, with what needs a look first", () => {
  const s = read("src/pages/admin/Serving.tsx");
  for (const f of ["EngineSwitchPanel", "CompanyDeckPanel"]) assert.match(read(`src/pages/admin/${f}.tsx`), /<Serving one=/, f);
  for (const n of ["Go back to the last good ones", "What the checks found", "What was changed here"]) assert.ok(s.includes(`name: "${n}"`), n);
});
