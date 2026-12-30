import { expect, test, worldDate, type Page } from "@playwright/test";
import { openRow } from "./calm-kit";

// LIVE3 (live review of production, Wed 4 Nov), the FIXB lane. Each test sets its own width, so it is the same on the desktop and
// phone projects; signed-in tests only read.
const session = (token: string, id: string, email: string) => ({ access_token: token, token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400,
  refresh_token: "r", user: { id, aud: "authenticated", email, role: "authenticated", app_metadata: {}, user_metadata: {} } });
const ADMIN = session("admin-token", "u-admin", "owner@example.com");
const TRACK = { META_PIXEL_ID: "1234567890", CLARITY_PROJECT_ID: "abc123def4" };

async function open(page: Page, path: string, s: object | null, width: number, o: { track?: boolean; tour?: boolean; height?: number } = {}) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.setViewportSize({ width, height: o.height ?? 860 });
  await page.route("**/*", (r) => { const h = new URL(r.request().url()).hostname; return h === "127.0.0.1" || h === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" }); });
  if (o.track) await page.route(/\/config\.js(\?|$)/, async (r) => { const real = await (await r.fetch()).text(); await r.fulfill({ status: 200, contentType: "text/javascript", body: `${real}\nObject.assign(window.STRATLAB_CONFIG, ${JSON.stringify(TRACK)});\n` }); });
  await page.addInitScript(([x, tour]) => { if (x) localStorage.setItem("sb-demo-auth-token", JSON.stringify(x)); if (!tour) localStorage.setItem("stratlab.tour.v1", "1"); }, [s, !!o.tour] as const);
  await page.goto(path);
  return errors;
}

test.use({ serviceWorkers: "block" });          // each visit reads the config.js the test gives, never one a service worker kept
test.afterEach(async ({ page }) => { await page.unrouteAll({ behavior: "ignoreErrors" }); });

// LIVE3-010 / 023: on a phone the analytics question stood over a company page's main buttons, Invest's shortcut cards and a
// result's headline figures (about 190px of an 860px screen). Now, on every page that asks it, signed in or out, it is a slim bar
// along the window's foot: one sentence, "What this means" and the two answers on one row; wide screens keep the full wording.
test("the analytics question is a slim bar on a phone on every page that asks it, the full card on a wide screen (LIVE3-010)", async ({ page }) => {
  const pages: [string, object | null][] = [["/", null], ["/library", null], ["/pricing", null], ["/research/IN/RELIANCE", ADMIN], ["/invest", ADMIN], ["/library/seed-supertrend-us", ADMIN]];
  for (const [path, who] of pages) {
    await page.unrouteAll({ behavior: "ignoreErrors" });
    await page.context().clearCookies();
    await open(page, path, who, 390, { track: true });
    const ask = page.getByTestId("consent");
    await expect(ask, path).toBeVisible({ timeout: 30_000 });
    const box = (await ask.boundingBox())!;
    expect(box.height, `${path}: the bar's height`).toBeLessThanOrEqual(112);
    // (updated on purpose, LIVE7B-006: along the window's foot it covered the P&L card on a phone) it is in the page's own flow, so it covers
    // nothing; the app itself still starts at the top of the window (LIVE6-014)
    // (updated on purpose, LIVE8B-004: at the top of the page its arrival after the first paint pushed the page down) it comes after the page
    expect(await ask.evaluate((e) => getComputedStyle(e).position), `${path}: in the page's flow`).not.toBe("fixed");
    const main = (await page.locator("main#main").boundingBox())!;
    expect(Math.round(box.y), `${path}: after the page`).toBeGreaterThanOrEqual(Math.round(main.y + main.height) - 1);
    if (who && await page.locator(".shell").count()) expect(Math.round((await page.locator(".shell").boundingBox())!.y), `${path}: the app not moved`).toBe(0);
    await expect(ask.locator(".consent-short"), path).toBeVisible();
    await expect(ask.locator(".consent-long"), path).toBeHidden();
    await expect(ask.getByRole("link", { name: "What this means" }), path).toBeVisible();
    // both answers on the row with the link, one width
    const ys = await ask.locator(".consent-btns > *").evaluateAll((els) => els.map((e) => Math.round(e.getBoundingClientRect().top + e.getBoundingClientRect().height / 2)));
    expect(Math.max(...ys) - Math.min(...ys), `${path}: one row ${ys}`).toBeLessThanOrEqual(4);
    await page.evaluate(() => localStorage.clear());
  }
  await page.setViewportSize({ width: 1440, height: 900 });
  const ask = page.getByTestId("consent");
  await page.reload();
  await expect(ask).toBeVisible({ timeout: 30_000 });
  await expect(ask.locator(".consent-long")).toBeVisible();
  await expect(ask).toContainText("all text hidden");
  await expect(ask.locator(".consent-short")).toBeHidden();
});

// LIVE3-012: /library moved by 0.75 (CLS) when its list replaced the placeholder (the page widened 92px and its note dropped out of
// view), the policies by 0.14 ("Loading…" swapped for the text), Pulse by 0.29 and Screens by 0.23 on a phone (an as-of line
// arriving, a short index placeholder, a 70vh filter placeholder that folded). Each page the review measured, and the busiest
// public and signed-in pages beside them, stays under 0.1 (Google's "good") from the first frame to six seconds later.
const SHIFT_PAGES: [string, boolean, number][] = [
  ["/library", false, 1440], ["/library", false, 390], ["/privacy", false, 1440], ["/terms", false, 1440], ["/privacy", false, 390], ["/", false, 1440],
  ["/library", true, 1440], ["/research/pulse", true, 390], ["/research/pulse", true, 1440], ["/research/screens", true, 390], ["/research/screens", true, 1440],
  ["/tour", true, 390], ["/trade", true, 1440], ["/research", true, 390],
  // LIVE5-008: sector rotation moved by 0.25 (the chart and the header's date arriving) and Admin's Data by 0.34 (the jobs' table under a short placeholder)
  ["/research/rotation", true, 1440], ["/research/rotation?view=map", true, 1440], ["/admin/data/jobs", true, 1440], ["/research/results", true, 1440],
];
test("pages hold still while they load: layout shift under 0.1 on every page the review measured, phone and desktop (LIVE3-012)", async ({ page }) => {
  test.setTimeout(400_000);
  const over: string[] = [];
  for (const [path, signed, w] of SHIFT_PAGES) {
    const p = await page.context().newPage();
    await p.setViewportSize({ width: w, height: w < 500 ? 844 : 900 });
    await p.route("**/*", (r) => { const h = new URL(r.request().url()).hostname; return h === "127.0.0.1" || h === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" }); });
    await p.addInitScript(([s, on]) => {
      try { localStorage.clear(); localStorage.setItem("stratlab.tour.v1", "1"); if (on) localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); } catch { /* none */ }
      const w = window as unknown as { __shift: { v: number; n: string[] }[] };
      w.__shift = [];
      new PerformanceObserver((l) => { for (const e of l.getEntries() as unknown as { value: number; hadRecentInput: boolean; sources?: { node?: Element; previousRect: DOMRect; currentRect: DOMRect }[] }[]) if (!e.hadRecentInput) w.__shift.push({ v: e.value, n: (e.sources ?? []).map((x) => `${(x.node as Element | undefined)?.className ?? x.node?.nodeName} ${Math.round(x.previousRect.y)}->${Math.round(x.currentRect.y)}`) }); }).observe({ type: "layout-shift", buffered: true });
    }, [ADMIN, signed] as const);
    await p.goto(path);
    await p.waitForTimeout(6000);
    const shifts = await p.evaluate(() => (window as unknown as { __shift: { v: number; n: string[] }[] }).__shift);
    const cls = shifts.reduce((a, x) => a + x.v, 0);
    if (cls >= 0.1) over.push(`${path} ${w}${signed ? " signed in" : ""}: ${cls.toFixed(3)} ${JSON.stringify(shifts.filter((x) => x.v > 0.005))}`);
    await p.unrouteAll({ behavior: "ignoreErrors" });
    await p.close();
  }
  expect(over, over.join("\n")).toEqual([]);
});

// Release 245: the index levels came before the mood, so three figures were drawn wide and then moved to make room for three more (0.105 in
// CI, on a slow run only). Whichever read lands first, no figure changes its place.
for (const late of ["pulse", "pulse/mood"]) test(`the day's figures keep their places when ${late} is read last (Market mood and Invest home)`, async ({ page }) => {
  for (const path of ["/research/pulse", "/invest"]) for (const w of [1440, 390]) {
    await page.unrouteAll({ behavior: "ignoreErrors" });
    await open(page, path, ADMIN, w, {});
    await page.unrouteAll({ behavior: "ignoreErrors" });
    await page.route((u) => u.pathname === `/research/${late}`, async (r) => { await new Promise((done) => setTimeout(done, 2500)); await r.fallback().catch(() => undefined); });
    await page.addInitScript(() => {
      const w = window as unknown as { __cells: string[]; __dash?: boolean };
      w.__cells = [];
      const tick = () => {
        const s = document.querySelector('[data-testid="figure-strip"]');
        if ([...document.querySelectorAll(".viz-figures .k-stat-v")].some((v) => /^\s*[-–—]\s*$/.test(v.textContent ?? ""))) w.__dash = true;   // a figure still being read is blank, never a bare dash
        if (s) { const b = s.getBoundingClientRect(), now = `${s.children.length} ${Math.round(b.height)} ${[...s.children].map((e) => Math.round(e.getBoundingClientRect().left)).join(",")}`; if (now !== w.__cells[w.__cells.length - 1]) w.__cells.push(now); }
        requestAnimationFrame(tick);
      };
      requestAnimationFrame(tick);
    });
    await page.evaluate(() => { for (const k of Object.keys(localStorage)) if (/pulse|mood/i.test(k)) localStorage.removeItem(k); for (const k of Object.keys(sessionStorage)) if (/pulse|mood/i.test(k)) sessionStorage.removeItem(k); });
    await page.reload();
    await expect(page.getByTestId("figure-strip"), path).toBeVisible({ timeout: 30_000 });
    await page.waitForTimeout(3500);
    const seen = await page.evaluate(() => (window as unknown as { __cells: string[] }).__cells);
    expect(await page.evaluate(() => !!(window as unknown as { __dash?: boolean }).__dash), `${path} ${w}: no bare dash while ${late} is read`).toBe(false);
    expect(new Set(seen.map((x) => x.split(" ").filter((_, i) => i !== 1).join(" "))).size, `${path} ${w}: ${seen.join(" | ")}`).toBe(1);
  }
});

// LIVE3-014: on a phone the tour's first step ("Four spaces") ringed a thin strip half under its own note: the four spaces are in the
// menu, which the step opens. Every step that points into the menu rings the real thing, whole, on screen and clear of the note.
test("the phone tour's menu steps ring the thing they describe, on screen and clear of the note (LIVE3-014)", async ({ page }) => {
  await open(page, "/tour", ADMIN, 390, { tour: true, height: 844 });
  const note = page.locator(".k-coach-note");
  const ring = page.locator(".k-coach-ring");
  const rect = (sel: string) => page.locator(sel).first().evaluate((e) => { const r = e.getBoundingClientRect(); return { x: r.left, y: r.top, w: r.width, h: r.height }; });
  // (updated on purpose, R42 i1: /tour opens the list of tours; Getting around's menu step is its second)
  await page.getByRole("dialog", { name: "Take a tour" }).getByRole("button", { name: /^Getting around/ }).click({ timeout: 30_000 });
  await note.getByRole("button", { name: "Next" }).click({ timeout: 30_000 });
  const steps: [string, string][] = [["Four spaces", ".sidebar .space-switch"], ["Ask or do anything", ".phone-bar [aria-label='Search or ask anything']"]];
  for (const [title, sel] of steps) {
    await expect(note.getByRole("heading", { name: title })).toBeVisible({ timeout: 30_000 });
    await page.waitForTimeout(600);           // the drawer's slide and the ring's move
    const t = await rect(sel), r = await rect(".k-coach-ring"), n = await rect(".k-coach-note");
    await expect(ring).not.toHaveAttribute("data-off", /./);
    expect(t.y >= 0 && t.y + t.h <= 844 && t.x >= 0 && t.x + t.w <= 390, `${title}: the thing is on screen ${JSON.stringify(t)}`).toBe(true);
    expect(Math.abs(r.x - (t.x - 4)) <= 3 && Math.abs(r.y - (t.y - 4)) <= 3 && Math.abs(r.w - (t.w + 8)) <= 3 && Math.abs(r.h - (t.h + 8)) <= 3, `${title}: the ring ${JSON.stringify(r)} is round the thing ${JSON.stringify(t)}`).toBe(true);
    const overlap = !(n.x >= t.x + t.w || n.x + n.w <= t.x || n.y >= t.y + t.h || n.y + n.h <= t.y);
    expect(overlap, `${title}: the note ${JSON.stringify(n)} covers the thing ${JSON.stringify(t)}`).toBe(false);
    await note.getByRole("button", { name: "Next" }).click();
  }
});

// LIVE3-013: a strategy's result page said its main figure four times (the headline, an 8-line paragraph, a green line, then tiles
// with "Trades" alone on a row). Both kinds of result page, a library strategy and a shared verdict, now say it once in the headline,
// then one table of the figures, then the explanation folded; no tiles, nothing before the figures but the headline.
const API = process.env.E2E_API ?? "http://127.0.0.1:8765";
const EMA = { name: "Trend follower", tf: "1d", entry: [{ l: { t: "ema", p: 10 }, op: "xa", r: { t: "ema", p: 30 } }],
  exit: [{ l: { t: "ema", p: 10 }, op: "xb", r: { t: "ema", p: 30 } }], risk: { capital: 10000, riskPct: 2, sl: 4, tgt: 0, brokerage: 0, slippage: 0.05 } };
test("a result page says its result once: headline, one table of figures, the explanation folded (LIVE3-013)", async ({ page, request }, info) => {
  test.setTimeout(240_000);
  const auth = { Authorization: `Bearer live3b-${info.project.name === "phone" ? 1 : 0}` };
  const post = async (path: string, data: object) => { const r = await request.post(API + path, { headers: auth, data }); expect(r.ok(), `${path}: ${await r.text()}`).toBeTruthy(); return r.json(); };
  await request.put(`${API}/me/prefs`, { headers: auth, data: { level: "some", focus: "both" } });
  const nb = await post("/notebooks", { name: "LIVE3 verdict", question: "Does the cross work?", strategy: EMA, instrument: "CRYPTO:BTC-USD" });
  await post(`/notebooks/${nb.id}/experiments`, { days: 1500 });
  const shared = await post(`/notebooks/${nb.id}/experiments/1/share`, {});
  // (changed on purpose, rel106 merging lane-bt114: a verdict whose run has an exposure-matched buy and hold shows it as a row, "Buy and hold, same capital in use"
  // (changed on purpose, Release 226: buy and hold's worst fall is a row of its own beside the strategy's, one more figure and no sentence)
  for (const [path, rows] of [["/library/seed-supertrend-us", 6], [`/verdict/${shared.token}`, 6]] as const) {
    for (const w of [390, 1440]) {
      await page.unrouteAll({ behavior: "ignoreErrors" });
      await open(page, path, null, w);
      const main = page.locator("main");
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible({ timeout: 30_000 });
      const table = main.getByRole("table", { name: "Results after costs" });
      await expect(table, `${path} ${w}`).toBeVisible();
      await expect(table.locator("tbody tr"), `${path} ${w}`).toHaveCount(rows);
      await expect(table.getByRole("row", { name: /Buy and hold's worst fall/ }), `${path} ${w}`).toHaveCount(1);
      await expect(main.locator(".k-stat"), `${path} ${w}: no tiles`).toHaveCount(0);
      await expect(main.getByTestId("lib-hold"), `${path} ${w}: no second line restating it`).toHaveCount(0);
      // nothing between the headline and the figures but the eyebrow, the dates and (on a verdict) the chart: no paragraph
      await expect(main.locator(".k-lede"), `${path} ${w}`).toHaveCount(0);
      // (changed on purpose, 30 Dec 2026: on both pages the explanation is the shared box "What the result means", closed as before)
      const why = main.locator("details[data-testid=verdict-why], details[data-testid=lib-why]");
      await expect(why, `${path} ${w}`).toHaveCount(1);
      await expect(why).not.toHaveAttribute("open", /.*/);
      await why.locator("summary").click();
      await expect(why.locator("p")).toBeVisible();
    }
  }
});

// LIVE3-015 / LIVE3-021: the Invest home's watchlist was tiles two across (three stocks left an empty cell), its "Coming up" a text
// list with other events than My space's, and figure tables kept a note column blank in most rows (the breadth card's "Day",
// Holdings' "Change"). The watchlist and Coming up are tables now, Coming up follows My space's rule, and no figure table on these
// pages has a column blank in half its rows or more, on a phone or a desktop.
test("Invest's watchlist and Coming up are boxes with every fact on screen, Coming up agrees with My space, and no figure table has a half-empty column (LIVE3-015, LIVE3-021)", async ({ page, request }, info) => {
  test.setTimeout(240_000);
  const n = info.project.name === "phone" ? 3 : 2;
  const who = session(`live3b-${n}`, `u-live3b-${n}`, `live3b${n}@example.com`);
  const head = { Authorization: `Bearer live3b-${n}` };
  await request.put(`${API}/me/prefs`, { headers: head, data: { focus: "both", level: "some", space: "all" } });
  await request.put(`${API}/research/watchlist`, { headers: head, data: { items: ["RELIANCE", "TCS", "ITC"].map((symbol) => ({ region: "IN", symbol })) } });
  const halfEmpty = () => page.locator("main table").evaluateAll((ts) => ts.flatMap((t) => {
    const body = Array.from(t.querySelectorAll("tbody tr"));
    const cols = t.querySelectorAll("thead th").length;
    if (body.length < 2 || cols > 4 || (t as HTMLElement).offsetParent === null) return [];
    const out: string[] = [];
    for (let c = 1; c < cols; c++) {
      const blank = body.filter((r) => !(r.children[c]?.textContent ?? "").replace(/[\s–-]/g, "")).length;
      if (blank * 2 >= body.length) out.push(`${t.getAttribute("aria-label") ?? "table"}: column ${t.querySelectorAll("thead th")[c]?.textContent} blank in ${blank} of ${body.length}`);
    }
    return out;
  }));
  for (const w of [390, 1440]) {
    await page.unrouteAll({ behavior: "ignoreErrors" });
    await open(page, "/invest?open=all", who, w);          // (changed on purpose, Release 241, owner: the address picks the part read here)
    // (changed on purpose, 30 Dec 2026, the Invest pages as approved: a box a company with its price and the day's change, a table before; the same three facts, all on screen, and no empty place at a row's end)
    const watch = page.getByRole("list", { name: "Your watchlist" }), boxes = watch.getByTestId("watch-box");
    await expect(boxes).toHaveCount(3, { timeout: 30_000 });
    for (const b of await boxes.all()) await expect(b).toContainText(/₹[\d,.]+[\s\S]*%/, { timeout: 30_000 });
    expect(await boxes.evaluateAll((bs) => bs.every((b) => b.scrollWidth <= b.clientWidth + 1)), `${w}: every box whole on screen`).toBe(true);
    const ends = await watch.evaluate((l) => { const r = l.getBoundingClientRect(), last = l.lastElementChild!.getBoundingClientRect(); return r.right - last.right; });
    expect(ends, `${w}: the last row reaches the edge`).toBeLessThanOrEqual(2);
    await expect(page.locator(".inv-tile")).toHaveCount(0);
    const coming = page.getByTestId("invest-events").getByRole("group", { name: "Your companies ahead" }), dates = coming.getByTestId("coming-row");
    await expect(dates.first()).toBeVisible({ timeout: 30_000 });
    await expect(page.getByTestId("breadth-card")).toBeVisible({ timeout: 30_000 });
    expect(await halfEmpty(), `/invest ${w}`).toEqual([]);
    if (w === 1440) {
      // (changed on purpose, inv96: Invest's Coming up lists the person's own stocks' dates now, the watched three's results days among
      // them: each company links to its page, and every results day it lists up to the last day My space's list reaches is in My space's
      // list too, by the company's symbol, as My space names them. The agreement below is that check; the market events it compared
      // before are on the Trade home.)
      const own = await dates.evaluateAll((rs) => rs.map((r) => ({ to: r.querySelector("a")?.getAttribute("href") ?? "", what: r.querySelector("em")?.textContent?.trim() ?? "" })));
      expect(own.length, JSON.stringify(own)).toBeGreaterThan(0);
      for (const o of own) expect(o.to, JSON.stringify(own)).toMatch(/^\/research\/IN\/(RELIANCE|TCS|ITC)$/);
      // every event the Invest home lists up to the last day My space's list reaches is in My space's list too
      // (updated on purpose, R43 earnings calls: the watched TCS's call on the world's day is one more of the person's own dates, so
      // My space's five now end on 29 Oct, before Invest's first market event on 2 Nov, and "some event in both" no longer held
      // although nothing was missing. The check is now the one this comment states, day by day, and it still fails when My space
      // stops short with room to spare: its list must either reach an event Invest lists or be full, with more in the calendar.)
      const inv = await dates.evaluateAll((rs) => rs.filter((r) => !/^Ex-date/.test(r.querySelector("em")?.textContent?.trim() ?? ""))
        .map((r) => ({ name: (r.querySelector("a")?.getAttribute("href") ?? "").split("/").pop() ?? "", day: new Date(`${r.querySelector("time")!.dateTime}T00:00:00Z`).toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: "UTC" }) })));
      await page.goto("/mine");
      const mine = page.getByTestId("mine-coming");
      await expect(mine.getByTestId("mine-coming-row").first()).toBeVisible({ timeout: 30_000 });
      // (30 Dec 2026: the dates stand a day at a time; a day is the name of its part, not words in each row)
      const mineText = `${(await mine.locator(".day").evaluateAll((ds) => ds.map((d) => `${d.getAttribute("aria-label")}:`))).join(" ")} ${await mine.innerText()}`;
      const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
      const dayKey = (m: RegExpMatchArray) => MONTHS.indexOf(m[2]) * 100 + Number(m[1]);
      const last = Math.max(...[...mineText.matchAll(/\b(\d{1,2}) (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec):/g)].map(dayKey));
      const inRange = inv.filter((r) => { const m = r.day.match(/(\d{1,2}) (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)/); return !!m && dayKey(m) <= last; });
      const said = `Invest ${JSON.stringify(inv)} vs My space ${mineText}`;
      expect(Number.isFinite(last), said).toBe(true);
      expect(inRange.filter((r) => !mineText.includes(r.name)), said).toEqual([]);
      expect(inRange.length > 0 || /more in the calendar/.test(mineText), said).toBe(true);
    }
    await page.unrouteAll({ behavior: "ignoreErrors" });
    await open(page, "/holdings", ADMIN, w);
    // (changed on purpose, Release 246: the totals lead the picture; their table is a closed row, opened by the address)
    await expect(page.getByTestId("holdings-lines").getByRole("img")).toBeVisible({ timeout: 30_000 });
    await openRow(page, "h-summary");
    await expect(page.getByTestId("h-gains")).toBeVisible({ timeout: 30_000 });          // (changed on purpose, 30 Dec 2026, Holdings as approved: the totals are in the picture alone, and a bar for each stock's gain stands here)
    expect(await halfEmpty(), `/holdings ${w}`).toEqual([]);
  }
});

// LIVE3-022: Paper's empty state had one button, with the options route as a link inside its sentence.
test("Paper's empty state offers both ways to start as buttons side by side (LIVE3-022)", async ({ page, request }, info) => {
  const n = info.project.name === "phone" ? 5 : 4;
  await request.put(`${API}/me/prefs`, { headers: { Authorization: `Bearer live3b-${n}` }, data: { focus: "both", level: "some", space: "all" } });
  for (const w of [390, 1440]) {
    await page.unrouteAll({ behavior: "ignoreErrors" });
    await open(page, "/paper", session(`live3b-${n}`, `u-live3b-${n}`, `live3b${n}@example.com`), w);
    const box = page.locator(".k-state", { hasText: "No paper trades yet" });
    await expect(box).toBeVisible({ timeout: 30_000 });
    const a = box.getByRole("link", { name: "Go to your notebooks" }), b = box.getByRole("link", { name: "Build an options strategy" });
    await expect(a).toHaveClass(/\bbtn\b/);
    await expect(b).toHaveClass(/\bbtn\b/);
    await expect(box.locator("p a")).toHaveCount(0);
    const [ra, rb] = [await a.boundingBox(), await b.boundingBox()];
    // side by side on a wide screen; on a phone one under the other at one width (two answers of equal weight)
    if (w > 640) expect(Math.abs(ra!.y - rb!.y), `${w}: one row`).toBeLessThanOrEqual(2);
    else expect(Math.abs(ra!.width - rb!.width), `${w}: one width`).toBeLessThanOrEqual(1);
    await b.click();
    await expect(page).toHaveURL(/\/options/);
  }
});

// LIVE3-026: pro-1's stored session met "Sign in to see …" on 22 pages in a row, and a minute later was signed in everywhere. A sign-in
// wall needs the saved session to be gone from the browser (with one saved, a page that can't confirm it says it couldn't load), so
// a session that comes back by itself was written back by another process using the profile. What a returning user meets: an expired
// access token is renewed once and every page is signed in; a renewal the service can't answer is "couldn't load", never a wall.
test("a returning user with an expired access token is renewed, never shown a sign-in wall (LIVE3-026)", async ({ page, request }, info) => {
  const n = info.project.name === "phone" ? 7 : 6;
  const token = `live3b-${n}`;
  await request.put(`${API}/me/prefs`, { headers: { Authorization: `Bearer ${token}` }, data: { focus: "both", level: "some", space: "all" } });
  const fresh = { ...session(token, `u-live3b-${n}`, `live3b${n}@example.com`), refresh_token: "r2" };
  const worldNow = () => Math.floor(worldDate().getTime() / 1000);          // the page's clock is the fake world's, not this machine's
  const expired = { ...fresh, access_token: "expired-token", refresh_token: "r1", expires_at: worldNow() - 3600 };
  let renewals = 0, down = false;
  await page.route("**/*", (r) => { const h = new URL(r.request().url()).hostname; return h === "127.0.0.1" || h === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" }); });
  await page.route("https://demo.supabase.co/auth/v1/token?grant_type=refresh_token", (r) => {
    renewals++;
    return down ? r.fulfill({ status: 503, body: "upstream unavailable" }) : r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ ...fresh, expires_at: worldNow() + 3600 }) });
  });
  await page.addInitScript((s) => { if (!sessionStorage.getItem("seeded")) { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); sessionStorage.setItem("seeded", "1"); } }, expired);
  for (const path of ["/mine", "/invest", "/holdings", "/research/IN/RELIANCE", "/account"]) {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 }), path).not.toHaveText(/^Sign in|You were signed out/, { timeout: 30_000 });
    await expect(page.locator("main .gate"), path).toHaveCount(0);
    // the renewed session is in the browser before the next page opens: a reload in the moment between the renewal's answer and
    // its being saved renews again (CI desktop counted 2 on a slow runner); what a later page uses is what this checks
    await expect.poll(() => page.evaluate(() => JSON.parse(localStorage.getItem("sb-demo-auth-token") || "{}").access_token), { timeout: 15_000 }).not.toBe("expired-token");
  }
  expect(renewals, "renewed once, then the new session is used").toBe(1);
  // the next visit's renewal can't be answered: the page says it couldn't load your account, not "Sign in to see"
  down = true;
  await page.evaluate((s) => localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)), expired);
  await page.goto("/invest");
  await expect(page.getByText(/couldn't load|Reload/i).first()).toBeVisible({ timeout: 40_000 });
  await expect(page.getByRole("heading", { name: /^Sign in to see/ })).toHaveCount(0);
});
