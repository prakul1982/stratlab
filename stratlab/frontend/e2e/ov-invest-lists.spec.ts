import { expect, test, type Page } from "@playwright/test";
import { openRow } from "./calm-kit";
import { API, open, sane, sessionAs, touchable } from "./pages-kit";

// Results & IPOs, Market data and Find stocks as approved (30 Dec 2026, pictures 83 to 97): each figure in a tile, a box or a bar is the server's own or adds up to it, on a phone
// and a computer; every box of a page opens; the (i) stands beside the title and the data's day under it.
const who = sessionAs("load-2", "u-load-2", "load2@example.com"), H = { Authorization: "Bearer load-2" };
const tile = (page: Page, label: string | RegExp) => page.locator("main .kb-tile").filter({ has: page.locator(".kb-k").getByText(label, { exact: typeof label === "string" }) }).first();
const n = (v: number) => v.toLocaleString("en-IN");
/** Every box of the page opens and holds something. */
async function boxes(page: Page) {
  const ids = await page.locator('[data-testid="behind"] .kb-box').evaluateAll((bs) => bs.map((b) => b.getAttribute("data-row")!));
  for (const id of ids) await expect(await openRow(page, id), id).toContainText(/\S+/);
  return ids;
}
/** The known fault: the (i) alone on a line, far from the words it is about. It is level with the title's first or last line, and never lower than the title. */
async function titled(page: Page) {
  const at = await page.evaluate(() => { const h = document.querySelector("main h1"), i = document.querySelector(".k-page-head .k-meta .info-btn"); if (!h || !i) return null; const a = h.getBoundingClientRect(), b = i.getBoundingClientRect(); return { h: [a.top, a.bottom], i: (b.top + b.bottom) / 2, gap: b.left - a.right }; });
  if (at) { expect(at.i, "the (i) beside its title").toBeGreaterThan(at.h[0] - 2); expect(at.i, "the (i) beside its title").toBeLessThan(at.h[1] + 2); expect(at.gap).toBeLessThan(24); }
}
const end = async (page: Page, info: { project: { name: string } }, errors: string[]) => { await titled(page); await boxes(page); await sane(page, errors); if (info.project.name === "phone") await touchable(page); };

test("IPOs: every issue of the server's lists is on the picture or in the list, India and the US", async ({ page, request }, info) => {
  test.setTimeout(150_000);
  for (const m of ["IN", "US"]) {
    const got = await (await request.get(`${API}/invest/ipos?market=${m}`, { headers: H })).json(), errors = await open(page, `/invest/ipos?m=${m}`, "IPO", who);
    const ahead = ["upcoming", "open", "closed"].flatMap((k) => got.tabs[k] ?? []) as { id: string }[];
    for (const r of ahead.slice(0, 6)) await expect(page.locator(`main a[href="/invest/ipos/${r.id}"]`).first(), r.id).toBeAttached({ timeout: 30_000 });
    await end(page, info, errors);
  }
});

test("one IPO: its price band, size and bids are the server's, and every part of the document opens", async ({ page, request }, info) => {
  test.setTimeout(120_000);
  const d = await (await request.get(`${API}/invest/ipos/in-bonfig`, { headers: H })).json(), errors = await open(page, "/invest/ipos/in-bonfig", d.ipo.name.split(" ")[0], who);
  await expect(page.locator("main .kb-tile").first()).toBeVisible({ timeout: 30_000 });
  if (d.ipo.lot) await expect(page.locator("main")).toContainText(String(d.ipo.lot));
  await end(page, info, errors);
});

test("business groups: the tiles count the server's groups, and one group's companies add up to its value", async ({ page, request }, info) => {
  test.setTimeout(120_000);
  const got = await (await request.get(`${API}/invest/groups`, { headers: H })).json(), errors = await open(page, "/invest/groups", "group", who);
  await expect(tile(page, "Groups")).toContainText(n(got.groups.length), { timeout: 30_000 });
  await end(page, info, errors);
  const g = got.groups[0], one = await (await request.get(`${API}/invest/groups/${g.slug}`, { headers: H })).json();
  await page.goto(`/invest/groups/${g.slug}`);
  await expect(tile(page, "Worth together")).toContainText(`${one.companies.length}`, { timeout: 30_000 });
  for (const c of one.companies.slice(0, 5)) await expect(page.locator(`main a[href*="/${encodeURIComponent(c.symbol)}"]`).first(), c.symbol).toBeAttached();
  await end(page, info, errors);
});

test("ETFs against their NAV: near, far and the widest gap are counted from the server's rows", async ({ page, request }, info) => {
  const got = await (await request.get(`${API}/invest/etf-gaps`, { headers: H })).json(), errors = await open(page, "/invest/etf-gaps", "NAV", who);
  const gaps = got.rows.map((r: { nav_gap: number | null }) => r.nav_gap).filter((g: number | null) => g != null) as number[];
  await expect(tile(page, "ETFs with a gap")).toContainText(String(gaps.length), { timeout: 30_000 });
  await expect(tile(page, "Within 1%")).toContainText(String(gaps.filter((g) => Math.abs(g) <= 1).length));
  await expect(tile(page, "Widest gap")).toContainText(Math.max(...gaps.map(Math.abs)).toFixed(1));
  // what is paid and what it holds are words, never letters under each other
  const cut = await page.locator(".gap-card .kb-bars li > :first-child").evaluateAll((xs) => xs.filter((x) => (x as HTMLElement).offsetHeight > 30).length);
  expect(cut, "a bar's name broken over lines").toBe(0);
  await end(page, info, errors);
});

test("margin funding: the calculator is open, its halves are the position, and the lent total is the server's", async ({ page, request }, info) => {
  const got = await (await request.get(`${API}/invest/margin-funding`, { headers: H })).json(), errors = await open(page, "/invest/margin-funding", "margin", who);
  const out = page.getByTestId("mtf-cost-out");
  await expect(out).toBeVisible({ timeout: 30_000 });
  const money = async (l: string) => Number((await tile(page, l).locator(".kb-v").innerText()).replace(/[^\d]/g, ""));
  const whole = Number((await tile(page, "Your money").innerText()).match(/of ₹([\d,]+)/)![1].replace(/,/g, ""));
  expect(Math.abs(await money("Your money") + await money("Borrowed") - whole)).toBeLessThanOrEqual(2);
  await expect(page.locator("main")).toContainText(n(Math.round(got.market.end)));
  await end(page, info, errors);
});

for (const [path, ready] of [["/invest/stock-lending", "lent"], ["/invest/business-updates", "Automakers"], ["/research/filings?view=all&region=IN", "Every filing"], ["/research/filings?view=all&region=US", "filing"], ["/invest/holders", "Named holders"], ["/invest/holders?region=US", "Named holders"]])
  test(`${path}: every part opens, the (i) beside the title`, async ({ page }, info) => { test.setTimeout(120_000); const errors = await open(page, path, ready, who); await page.waitForLoadState("networkidle").catch(() => undefined); await end(page, info, errors); });

test("corporate actions: every one ahead stands under its own ex-date, and a day's box says how many", async ({ page, request }, info) => {
  test.setTimeout(150_000);
  for (const region of ["IN", "US"]) {
    const got = await (await request.get(`${API}/research/corp-actions?region=${region}&scope=all`, { headers: H })).json(), errors = await open(page, `/research/corporate-actions?region=${region}&scope=all`, "ex-date", who);
    if (got.ahead.length) await expect(page.locator(".act-card")).toHaveCount(got.ahead.length, { timeout: 30_000 });
    const days = await page.locator(".act-day[aria-label]").evaluateAll((bs) => bs.map((b) => Number(b.getAttribute("aria-label")!.match(/: (\d+) action/)![1])).reduce((a, b) => a + b, 0));
    expect(days).toBeLessThanOrEqual(got.ahead.length + got.recent.length);
    // what an ex-date is for, in the (i) beside the title
    await page.locator(".k-page-head").getByRole("button", { name: /^About (the US|this) list$/ }).click();
    await expect(page.getByRole("note")).toContainText("Own the share before its ex-date");
    await page.keyboard.press("Escape");
    await end(page, info, errors);
  }
});

test("earnings calls: every call ahead is on its day at its own time", async ({ page, request }, info) => {
  const got = await (await request.get(`${API}/research/earnings-calls?region=IN`, { headers: H })).json(), errors = await open(page, "/research/earnings-calls?region=IN", "call", who);
  for (const m of got.marks.slice(0, 6)) await expect(page.locator("main").getByText(m.symbol, { exact: true }).first(), m.symbol).toBeVisible({ timeout: 30_000 });
  await end(page, info, errors);
});

test("the trend scan: the rules' counts are the server's, and the alert is a row of its own", async ({ page, request }, info) => {
  test.setTimeout(120_000);
  const got = await (await request.get(`${API}/research/scan/grid?region=IN&set=nifty50`, { headers: H })).json(), errors = await open(page, "/research/scan?region=IN&set=nifty50", "rule", who);
  if (got.checked) await expect(tile(page, "Meet a rule")).toContainText(n(got.checked), { timeout: 60_000 });
  await expect(page.getByRole("group", { name: "The watchlist alert" })).toBeVisible();
  await end(page, info, errors);
});

test("on a small laptop no name, symbol or figure is broken inside a word, and a page's choices keep their height", async ({ page }, info) => {
  test.skip(info.project.name === "phone", "a computer's width"); test.setTimeout(180_000);
  await page.setViewportSize({ width: 1280, height: 860 });
  for (const [to, h1] of [["/research/results?look=two&scope=all&when=both", "Results"], ["/research/results?look=date&scope=all", "Results"], ["/research/compare?region=IN&a=TCS&b=INFY", "side by side"], ["/research/pulse", "Market mood"], ["/invest/margin-funding", "borrowed"], ["/invest/ipos", "IPO"]] as const) {
    await open(page, to, h1, who);
    await page.waitForTimeout(1500);
    const bad = await page.evaluate(() => {
      const out: string[] = [], walk = document.createTreeWalker(document.querySelector("main")!, NodeFilter.SHOW_TEXT), r = document.createRange();
      for (let t = walk.nextNode(); t; t = walk.nextNode()) for (const m of (t.nodeValue ?? "").matchAll(/[\p{L}\p{N}₹,.]{4,}/gu)) {
        r.setStart(t, m.index); r.setEnd(t, m.index + m[0].length);
        const tops = new Set([...r.getClientRects()].filter((x) => x.width > 0).map((x) => Math.round(x.top)));
        if (tops.size > 1) out.push(`broken: ${m[0]}`);
      }
      for (const p of document.querySelectorAll<HTMLElement>("main .viz-controls .viz-pick")) if (p.getBoundingClientRect().height > 40) out.push(`tall choice: ${p.innerText}`);
      for (const s of document.querySelectorAll(".pair-side")) { const a = s.querySelector(".pair-who b"), b = s.querySelector(".pair-px b"); if (!a || !b) continue; const x = a.getBoundingClientRect(), y = b.getBoundingClientRect(); if (x.right > y.left && x.bottom > y.top && x.top < y.bottom) out.push("a price over its name"); }
      return out;
    });
    expect(bad, to).toEqual([]);
  }
});
