import { expect, test, type Page } from "@playwright/test";
import { screenGroup } from "./pages-kit";

// site89b (Release 89 site items), proved on the fake world:
// 2. The Results page's "Usual move" says what it stands on: how many earlier results days, and which ones on hover.
// 4. The corporate actions and earnings calls lists come a page at a time from the server; the next page is asked for as the reader
//    nears the end (no button), and "Loaded N of M" says how far the list has come.
// 5. FORMS SWEEP: Chart rules, Business updates and Figures' save form have the Search filings form's layout (site87): labels above
//    boxes, the market, the main box and the action on one line with their boxes level, one column on a phone.
const API = process.env.E2E_API ?? "http://127.0.0.1:8765";
/** An API path on the fake backend (never the page of the same path on the web server). */
const apiPath = (path: string) => (u: URL) => u.origin === new URL(API).origin && u.pathname === path;

async function signIn(page: Page) {
  const user = { id: "u-pro", aud: "authenticated", email: "u-pro@example.com", role: "authenticated", app_metadata: {}, user_metadata: {} };
  await page.addInitScript((u) => {
    try {
      localStorage.setItem("sb-demo-auth-token", JSON.stringify({ access_token: "pro-token", token_type: "bearer", expires_in: 3600, expires_at: 4102444800, refresh_token: "r", user: u }));
      localStorage.setItem("stratlab.tour.v1", "1");
      localStorage.setItem("stratlab.consent.v1", "no");
    } catch { /* none */ }
  }, user);
  await page.route(`${API}/me`, async (r) => { const res = await r.fetch(); await r.fulfill({ response: res, json: { ...(await res.json()), established: true } }); });
}

/** Whether every line of a row of chips is filled edge to edge (each line's last chip ends at the row's right edge, ±2px), each chip's
 *  words on one line (ui-lint R4). */
const filled = (group: ReturnType<Page["getByRole"]>) => group.evaluate((g) => {
  const chips = [...g.querySelectorAll<HTMLElement>("button.k-chip")], right = g.getBoundingClientRect().right;
  const lines = new Map<number, number>();
  for (const c of chips) { const r = c.getBoundingClientRect(); lines.set(Math.round(r.top), Math.max(lines.get(Math.round(r.top)) ?? 0, r.right)); }
  return { lines: lines.size, ragged: [...lines.values()].filter((x) => Math.abs(x - right) > 2).length, tall: chips.filter((c) => c.getBoundingClientRect().height > 44).length };
});
const box = (page: Page, sel: string) => page.locator(sel).first().evaluate((el) => { const r = el.getBoundingClientRect(); return { top: r.top, bottom: r.bottom, left: r.left, right: r.right }; });

test("FORMS: Chart rules has the market, the group and Scan on one line inside its form, their boxes level", async ({ page }, info) => {
  await signIn(page);
  await page.goto("/research/scan");
  const form = page.getByRole("form", { name: "Scan a group" });
  await expect(form.getByRole("button", { name: "Scan", exact: true })).toBeVisible({ timeout: 20_000 });
  // the market toggle is in the form, not floating above the card
  await expect(form.getByRole("radiogroup", { name: "Market" }).or(form.getByRole("group", { name: "Market" })).first()).toBeVisible();
  const select = await form.getByLabel("Group to scan").evaluate((el) => { const r = el.getBoundingClientRect(); return { top: r.top, bottom: r.bottom }; });
  const go = await form.getByRole("button", { name: "Scan", exact: true }).evaluate((el) => { const r = el.getBoundingClientRect(); return { top: r.top, bottom: r.bottom, w: r.width }; });
  if (info.project.name === "desktop") {
    expect(Math.abs(go.bottom - select.bottom), "Scan level with the group's box").toBeLessThanOrEqual(2);
    expect(Math.abs(go.top - select.top)).toBeLessThanOrEqual(2);
  } else {
    expect(go.top, "on a phone Scan is under the group's box").toBeGreaterThan(select.bottom - 1);
    const card = await box(page, "form.k-sform");
    expect(go.w, "a full-width Scan on a phone").toBeGreaterThan(card.right - card.left - 4);
    // the chart rules fill each line edge to edge, each on one line
    const f = await filled(form.getByRole("group", { name: "Scan rule sets" }));
    expect(f.lines).toBeGreaterThan(1);
    expect(f, "every line of chart rules filled, none on two lines").toMatchObject({ ragged: 0, tall: 0 });
  }
  await expect(form.getByText("Chart rule", { exact: true })).toBeVisible();
});

test("FORMS: Business updates' choices are in one card, each under its label, the kinds filling each line on a phone", async ({ page }, info) => {
  await signIn(page);
  await page.goto("/invest/business-updates");
  // (updated on purpose, Release 241: the owner, "the kind and the year as drop-downs that look like drop-downs", so the two choices are drop-downs in the page's one
  //  row of filters, each with its name and what it stands at, instead of a card of pills)
  const card = page.getByTestId("filter-bar");
  await expect(card.getByText("Kind", { exact: true })).toBeVisible({ timeout: 20_000 });
  await expect(card.getByText("Charts", { exact: true })).toBeVisible();
  await expect(card.getByRole("combobox", { name: "Kind" })).toHaveValue("autos");
  await expect(card.getByRole("combobox", { name: "Charts" })).toHaveValue("24");
  if (info.project.name === "desktop") {
    const tops = await card.locator(".viz-pick, .viz-find").evaluateAll((els) => els.map((e) => { const r = e.getBoundingClientRect(); return Math.round(r.top + r.height / 2); }));
    expect(Math.max(...tops) - Math.min(...tops), "every filter on one line").toBeLessThanOrEqual(2);
  }
});

// (changed on purpose, Release 241, the calm rule, owner: "why do we have two buttons? … the box is not even properly aligned": one Save by the title opens a small box)
test("FORMS: the Screener's one Save opens a small box under it: the name, the weekly email and Save screen under each other, their edges level", async ({ page }) => {
  await signIn(page);
  await page.goto("/research/screens");
  await page.getByTestId("screens-save").click({ timeout: 30_000 });
  const form = page.getByRole("form", { name: "Save this screen" });
  await expect(form.getByRole("button", { name: "Save screen" })).toBeVisible({ timeout: 20_000 });
  const at = async (l: ReturnType<Page["locator"]>) => (await l.boundingBox())!;
  const name = await at(form.getByLabel("Name")), tick = await at(form.locator(".k-check").first()), go = await at(form.getByRole("button", { name: "Save screen" }));
  expect(tick.y, "the weekly email under the name").toBeGreaterThan(name.y + name.height - 1);
  expect(go.y, "Save screen under both").toBeGreaterThan(tick.y + tick.height - 1);
  expect(Math.abs(go.x - name.x), "one left edge").toBeLessThanOrEqual(2);
  expect(Math.abs(go.x + go.width - (name.x + name.width)), "one right edge").toBeLessThanOrEqual(2);
  await expect(page.getByRole("button", { name: /^Save/ })).toHaveCount(2);                 // the button and the one in its box
  await page.keyboard.press("Escape");
  await expect(form).toHaveCount(0);
  // the page's buttons are one height and end on the card's right edge; the filters' boxes of a subject are one height
  const btns = await page.locator(".calm-actions > *").evaluateAll((els) => els.map((e) => { const r = e.getBoundingClientRect(); return { h: Math.round(r.height), y: Math.round(r.top + r.height / 2), right: r.right }; }));
  if (page.viewportSize()!.width > 1080) {
    expect(Math.max(...btns.map((b) => b.h)) - Math.min(...btns.map((b) => b.h)), "one height").toBeLessThanOrEqual(2);
    expect(Math.max(...btns.map((b) => b.y)) - Math.min(...btns.map((b) => b.y)), "one line").toBeLessThanOrEqual(1);
    expect(Math.abs(btns[btns.length - 1].right - (await box(page, ".screens-filters")).right), "the card's right edge").toBeLessThanOrEqual(1);
  }
  await screenGroup(page, "Sector, size and price");
  const tall = await page.getByTestId("filter-bar").locator(".viz-pick").evaluateAll((els) => [...new Set(els.map((e) => Math.round(e.getBoundingClientRect().height)))]);
  expect(tall, "the filters' boxes are one height").toHaveLength(1);
});

test("PAGING: the earnings calls list asks the server for its next page as the reader scrolls, and says how far it has come", async ({ page }) => {
  await signIn(page);
  const rows = Array.from({ length: 130 }, (_, i) => ({ id: `C${i}|2026-12-0${1 + (i % 5)}|results`, region: "US", symbol: `C${String(i).padStart(3, "0")}`, name: `Company ${i}`,
    date: `2026-12-0${1 + (i % 5)}`, until: null, dates: null, time: null, tz: "ET", session: "after the close", type: "results", type_label: "Results", links: [], noticed: true, mine: false }));
  const asked: number[] = [];
  await page.route(apiPath("/research/earnings-calls"), (r) => {
    const off = Number(new URL(r.request().url()).searchParams.get("offset") ?? 0);
    asked.push(off);
    return r.fulfill({ json: { region: "US", scope: "all", when: "upcoming", kind: "all", today: "2026-11-30", from: "2026-11-30", to: "2026-12-30", updated_at: null,
      matching: rows.length, rows: rows.slice(off, off + 50), offset: off, more: Math.max(0, rows.length - off - 50), counts: { call: 0, meet: 0, results: rows.length },
      note: "", pending: false, full: true, plan_needed: null, mine_count: 0 } });
  });
  await page.goto("/research/earnings-calls?region=US&open=calls");       // (web246: the list is a row under the picture)
  const loaded = page.getByTestId("calls-table").getByTestId("k-loaded");
  await expect(loaded).toContainText("Loaded 50 of 130", { timeout: 20_000 });
  expect(asked).toEqual([0]);
  await expect(page.getByText(/The first .* are shown/)).toHaveCount(0);
  for (let i = 0; i < 12 && !(await loaded.textContent())?.includes("Loaded 130 of 130"); i++) {
    await page.getByTestId("calls-table").locator(".k-tbl-wrap").first().evaluate((el) => { el.scrollTop = el.scrollHeight; window.scrollTo(0, document.body.scrollHeight); });
    await page.waitForTimeout(400);
  }
  await expect(loaded).toContainText("Loaded 130 of 130");
  expect(asked).toEqual([0, 50, 100]);
});

test("PAGING: the corporate actions list loads its next page as its table's end nears, the day filter knowing every ex-date", async ({ page }, info) => {
  await signIn(page);
  const act = (i: number, day: string) => ({ id: `CO${i}|dividend|${day}|`, region: "IN", symbol: `CO${i}`, name: `Company ${i}`, kind: "dividend", sub: "", label: "Dividend",
    text: "Dividend ₹1 a share", short: "Dividend", amount: 1, ratio: null, factor: null, premium: null, currency: "INR", ex_date: day, record_date: null, purpose: "", src: "exchange",
    mine: false, cap: null, band: null, sector: null, last: null, last_at: null, fo: false, indices: [], yield_pct: null });
  const days = ["2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04", "2026-12-07"];
  const ahead = Array.from({ length: 120 }, (_, i) => act(i, days[Math.floor(i / 24)]));
  const asked: string[] = [];
  await page.route(apiPath("/research/corp-actions"), (r) => {
    const q = new URL(r.request().url()).searchParams, part = q.get("part") ?? "", off = Number(q.get("offset") ?? 0);
    asked.push(`${part}:${off}`);
    return r.fulfill({ json: { region: "IN", scope: "all", kind: "", today: "2026-11-30", updated_at: null, ahead: part === "recent" ? [] : ahead.slice(off, off + 50), recent: [],
      ahead_total: ahead.length, recent_total: 0, part, offset: off, days, more: 0, mine_count: 0, alerts: false, kinds: ["dividend"], ahead_known: true, note: "", recent_days: 14,
      ahead_note: null, universe: null, total: ahead.length, matching: ahead.length, unknown_size: 0, filters: { size: [], sector: "", index: "", fo: false, on: "", sort: "date" },
      facets: { sizes: [], sectors: [], indices: [], fo: null } } });
  });
  // (Release 241, the calm rule: one table a list, in a row that are parts under the picture; the picture's cards load by the same pages)
  await page.goto("/research/corporate-actions?region=IN&open=ahead");
  await expect(page.getByTestId("k-loaded")).toContainText("Loaded 50 of 120", { timeout: 20_000 });
  // the day filter lists every ex-date, not only those of the first page (a phone folds the filters)
  if (info.project.name === "desktop") await expect(page.getByLabel("Day").locator("option", { hasText: "7 Dec" })).toHaveCount(1);
  for (let i = 0; i < 12 && !(await page.getByTestId("k-loaded").textContent())?.includes("Loaded 120 of 120"); i++) {
    await page.evaluate(() => { document.querySelectorAll(".k-tbl-wrap, .k-tbl-scroll, .viz-scroll").forEach((el) => { el.scrollTop = el.scrollHeight; }); window.scrollTo(0, document.body.scrollHeight); });
    await page.waitForTimeout(400);
  }
  await expect(page.getByTestId("k-loaded")).toContainText("Loaded 120 of 120");
  expect(asked).toEqual([":0", "ahead:50", "ahead:100"]);
  await expect(page.getByTestId("actions-ahead").getByRole("table").locator("tbody tr")).toHaveCount(120);
});

test("USUAL MOVE: the figure says how many earlier results days it stands on, and which ones on hover", async ({ page }, info) => {
  test.skip(info.project.name !== "desktop", "one size is enough for a label");
  await signIn(page);
  await page.route(apiPath("/research/results/moves"), async (r) => {
    const asked = (new URL(r.request().url()).searchParams.get("symbols") ?? "").split(",").filter(Boolean);
    return r.fulfill({ json: { moves: Object.fromEntries(asked.map((s) => [s, { moves: { avg: 6.7, n: 3, last: [10, -4, 6], dates: ["2026-08-27", "2026-05-28", "2026-03-05"],
      basis: "close before the results day to the close of the session after it" }, since: null }])), pending: [] } });
  });
  await page.goto("/research/results?region=IN&scope=all&open=this-week,next-week");         // (web246: the day tables are in the week's row)
  const n = page.getByTestId("res-mv-n").first();
  await expect(n).toHaveText("3 results days", { timeout: 30_000 });
  // the dates in the browser's own short form: some builds write "Thu, 27 Aug" (CI), others "Thu 27 Aug"; the days and their count are what's checked
  await expect(page.locator("b[title^='Average size of the move over 3 earlier results days (']").first())
    .toHaveAttribute("title", /^Average size of the move over 3 earlier results days \(Thu,? 27 Aug, Thu,? 28 May, Thu,? 5 Mar\): close before the results day/);
});
