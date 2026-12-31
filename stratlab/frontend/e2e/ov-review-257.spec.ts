import { expect, test, type Page } from "@playwright/test";
import { API, open, sane, sessionAs } from "./pages-kit";

// The review of 31 Dec 2026, checked on the page as it is drawn: every figure here is read from the server and then looked for on the screen, and every size is measured, never read from the code.
const who = sessionAs("load-2", "u-load-2", "load2@example.com"), H = { Authorization: "Bearer load-2" };

test("India VIX shows the day's open, its low and high and the year's low and high, each in its own box with its bar", async ({ page }) => {
  // the test world's exchange gives no opening value: one is put into the server's own answer, so all three are drawn
  await page.route(/\/trade\/vix$/, async (r) => { const res = await r.fetch(), v = await res.json(); v.quote.open = 14.61; await r.fulfill({ response: res, json: v }); });
  const errors = await open(page, "/trade/positioning?open=india-vix", "India VIX", who);
  const q = (await (await page.request.get(`${API}/trade/vix`, { headers: H })).json()).quote as { value: number; low: number; high: number; year_low: number; year_high: number };
  const tile = (id: string) => page.getByTestId("vix-panel").getByTestId(id);
  await expect(tile("vix-open")).toContainText("14.61", { timeout: 30_000 });
  for (const [id, lo, hi] of [["vix-day-range", q.low, q.high], ["vix-year-range", q.year_low, q.year_high]] as const) {
    await expect(tile(id)).toContainText(`${lo.toFixed(2)} – ${hi.toFixed(2)}`);
    // the dot stands on the bar where the value stands in the range
    const at = await tile(id).locator(".kb-range").evaluate((b) => { const r = b.getBoundingClientRect(), u = b.querySelector("u")!.getBoundingClientRect(); return (u.x + u.width / 2 - r.x) / r.width; });
    expect(Math.abs(at - (q.value - lo) / (hi - lo)), `${id}: the dot's place`).toBeLessThan(0.06);
  }
  await sane(page, errors);
});

test("Positioning's history draws each recorded day's index level and max pain, and lists them", async ({ page }) => {
  const errors = await open(page, "/trade/positioning?open=pos-history", "History", who);
  const points = (await (await page.request.get(`${API}/trade/positioning/history?kind=chain&range=all&name=NIFTY`, { headers: H })).json()).points as { spot: number; max_pain: number }[];
  const c = page.getByTestId("chain-pain"), last = points[points.length - 1], n = (v: number) => v.toLocaleString("en-IN");
  await expect(c.locator("svg.ch-svg path").first()).toBeVisible({ timeout: 30_000 });
  await c.getByRole("button", { name: "Table" }).click();
  const row = c.getByRole("table").getByRole("row").filter({ hasText: n(last.max_pain) }).first();
  await expect(row).toContainText(n(Math.round(last.spot)));
  await sane(page, errors);
});

test("the option chain shows each side's last price and volume, and on a phone its strike stays in view", async ({ page }, info) => {
  const errors = await open(page, "/options?open=opt-more", "Options", who);
  const table = page.getByTestId("chain-quotes").getByRole("table");
  await expect(table.locator("tbody tr").first()).toBeVisible({ timeout: 30_000 });
  const heads = (await table.locator("thead th").allInnerTexts()).map((t) => t.trim()), rows = await table.locator("tbody tr").evaluateAll((rs) => rs.map((r) => [...r.children].map((c) => (c as HTMLElement).innerText.trim())));
  const col = (h: string) => rows.map((r) => Number((r[heads.indexOf(h)] ?? "").replace(/,/g, "")));
  for (const h of ["Call last", "Put last", "Call volume", "Put volume", "Strike"]) { expect(heads, h).toContain(h); expect(col(h).every((v) => v > 0), h).toBe(true); }
  const bids = rows.map((r) => r[heads.indexOf("Call bid / ask")].split(" / ").map(Number)), last = col("Call last");
  bids.forEach(([bid, ask], i) => { expect(last[i]).toBeGreaterThanOrEqual(bid - 0.01); expect(last[i]).toBeLessThanOrEqual(ask + 0.01); });
  if (info.project.name === "phone") {
    const at = await page.getByTestId("chain-quotes").evaluate((b) => {
      const w = [b, ...b.querySelectorAll("*")].find((x) => x.scrollWidth > x.clientWidth + 40) as HTMLElement; w.scrollLeft = w.scrollWidth;
      const k = b.querySelector("tbody th")!.getBoundingClientRect(), o = w.getBoundingClientRect(); return { moved: w.scrollLeft, x: k.x - o.x, w: k.width };
    });
    expect(at.moved).toBeGreaterThan(100); expect(at.x).toBeGreaterThanOrEqual(-1); expect(at.x).toBeLessThan(3); expect(at.w).toBeGreaterThan(40);
  }
  await sane(page, errors);
});

/** Every word and figure drawn under 12px: an SVG's own scaling counted, and the letters only the eye gets. */
const small = (page: Page) => page.evaluate(() => {
  const out: string[] = [], walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let t = walk.nextNode(); t; t = walk.nextNode()) {
    const e = t.parentElement!, said = (t.textContent ?? "").trim(), svg = e instanceof SVGElement ? (e as SVGGraphicsElement).getScreenCTM?.() : null, r = e.getBoundingClientRect();
    if (!/[\p{L}\p{N}]/u.test(said) || e.closest("script, style, noscript, .sr-only") || r.width < 2) continue;
    const px = parseFloat(getComputedStyle(e).fontSize) * (svg ? Math.hypot(svg.a, svg.b) : 1); if (px < 11.95) out.push(`${said.slice(0, 20)} ${px.toFixed(1)}`);
  }
  return out;
});

test("the heatmap says nothing under 12px: a small tile is its symbol, and its card has the figure", async ({ page }, info) => {
  const errors = await open(page, "/invest/heatmap", "Heatmap", who), tiles = page.locator(".hm-map a.hm-tile");
  await expect(tiles.first()).toBeVisible({ timeout: 30_000 });
  expect(await small(page)).toEqual([]);
  // no word is cut by its tile, unless it ends in "…"
  expect(await tiles.evaluateAll((as) => as.flatMap((a) => [...a.querySelectorAll<HTMLElement>(".hm-sym:not(.clip), .hm-fig")].filter((w) => { const b = w.getBoundingClientRect(), t = a.getBoundingClientRect(); return b.width > t.width + 1 || b.height > t.height + 1; }).map((w) => w.innerText)))).toEqual([]);
  const at = await tiles.evaluateAll((as) => as.findIndex((a) => a.querySelector(".hm-sym") && !a.querySelector(".hm-fig")));
  expect(at, "a tile with room for its symbol alone").toBeGreaterThanOrEqual(0);
  const t = tiles.nth(at), said = (await t.getAttribute("aria-label"))!, card = page.locator(".hm-tip"), before = page.url();
  if (info.project.name === "phone") await t.tap(); else await t.hover();
  await expect(card).toContainText(/1 day[+−][\d.]+%/);
  const num = (t: string) => Number(/([+−])([\d.]+)%/.exec(t)!.slice(1).join("").replace("−", "-").replace("+", ""));
  expect(Math.abs(num((await card.innerText()).split("1 day")[1]) - num(said)), "the card's figure is the tile's, to two places").toBeLessThanOrEqual(0.051);
  expect(page.url(), "the first press opens the card, not the company").toBe(before);
  await t.scrollIntoViewIfNeeded();
  if (info.project.name === "phone") await t.tap(); else await t.click();
  await expect(page).toHaveURL(/\/research\/IN\//);
  expect(errors).toEqual([]);
});

test("a finger's card on the heatmap stays when the page moves under it, and goes at a press elsewhere", async ({ page }, info) => {
  test.skip(info.project.name !== "phone", "a finger's card");
  await open(page, "/invest/heatmap", "Heatmap", who);
  const tile = page.locator(".hm-map a.hm-tile").first(), card = page.locator(".hm-tip");
  await expect(tile).toBeVisible({ timeout: 30_000 });
  await tile.tap();
  await expect(card).toContainText("Press it again for its page");
  // a part that comes in late above the map: the browser says the pointer has left it
  await page.locator(".hm-map").evaluate((e) => { const d = document.createElement("div"); d.style.height = "900px"; e.parentElement!.insertBefore(d, e); e.dispatchEvent(new MouseEvent("mouseout", { bubbles: true, relatedTarget: d })); });
  await page.waitForTimeout(400);
  await expect(card).toContainText("Press it again for its page");
  await page.getByRole("heading", { name: "Heatmap", level: 1 }).tap();
  await expect(card).toHaveCount(0);
});

test("the trend scan's companies share the picture's whole width, two of them or five", async ({ page }) => {
  // the world's scan matches a handful; its answer is cut to two, as a quiet day's is
  for (const keep of [2, 5]) {
    await page.unroute(/\/research\/scan\/grid/);
    await page.route(/\/research\/scan\/grid/, async (r) => { const res = await r.fetch(), v = await res.json(); v.rows = v.rows.filter((x: { matches: object }) => Object.keys(x.matches).length).slice(0, keep); await r.fulfill({ response: res, json: v }); });
    const errors = await open(page, "/research/scan", "Trend scan", who), grid = page.getByTestId("scan-grid");
    await expect(grid.locator("circle[data-tone]").first()).toBeVisible({ timeout: 30_000 });
    const at = await grid.evaluate((g) => { const b = g.getBoundingClientRect(), xs = [...g.querySelectorAll("g[data-id] .rg-touch")].map((c) => c.getBoundingClientRect()); return { n: xs.length, left: Math.min(...xs.map((x) => x.left)) - b.left, right: b.right - Math.max(...xs.map((x) => x.right)) }; });
    expect(at.n).toBeLessThanOrEqual(keep);
    expect(at.right, `${at.n} companies: room left at the right`).toBeLessThanOrEqual(36);
    expect(errors).toEqual([]);
  }
});

test("Business updates: two bars of a year stand together, each with its month and figure", async ({ page }) => {
  const errors = await open(page, "/invest/business-updates", "vehicle makers", who), pic = page.getByTestId("updates-picture");
  await expect(pic.locator(".upd-bars i").first()).toBeVisible({ timeout: 30_000 });
  const cards = await pic.locator("[data-company]").evaluateAll((ls) => ls.map((l) => {
    const box = l.getBoundingClientRect(), b = [...l.querySelectorAll<HTMLElement>(".upd-bars > span:has(i)")].map((s) => ({ bar: s.querySelector("i")!.getBoundingClientRect(), says: s.innerText }));
    return { said: b.map((x) => x.says), gap: b.length === 2 ? b[1].bar.left - b[0].bar.right : 0, off: b.length ? (b[0].bar.left + b[b.length - 1].bar.right) / 2 - (box.left + box.width / 2) : 0 };
  }));
  expect(cards.length).toBeGreaterThan(0);
  for (const c of cards) { expect(c.said.length).toBeGreaterThan(0); for (const w of c.said) expect(w).toMatch(/[A-Z][a-z]{2} \d{4}\s+[\d,.]+/); expect(c.gap, "the space between two bars").toBeLessThan(110); expect(Math.abs(c.off), "off the tile's middle").toBeLessThan(6); }
  await sane(page, errors);
});

test("every table's download is the same arrow, and on a phone Columns and Sort share a line", async ({ page }, info) => {
  const looks: { said: string; w: number; h: number }[] = [];
  let errors: string[] = [];
  for (const [path, title] of [["/research/results", "Results"], ["/invest/heatmap", "Heatmap"], ["/trade/positioning/stocks", "Stock futures"]]) {
    errors = await open(page, path, title, who);
    const csv = page.getByRole("button", { name: /^(Download )?CSV: / });
    await expect(csv.first()).toBeVisible({ timeout: 30_000 });
    looks.push(...await csv.evaluateAll((bs) => bs.map((b) => ({ said: (b as HTMLElement).innerText.trim(), w: Math.round(b.getBoundingClientRect().width), h: Math.round(b.getBoundingClientRect().height) }))));
  }
  expect(looks.length).toBeGreaterThan(2);
  for (const l of looks) { expect(l.said).toBe(""); expect(l).toEqual(looks[0]); }
  await sane(page, errors);
  if (info.project.name !== "phone") return;
  await open(page, "/trade/positioning/stocks?open=all", "Stock futures", who);
  const sort = page.locator(":is(.behind-bar, .kb-head) .k-sort-by").first();
  await expect(sort).toBeVisible({ timeout: 30_000 });
  const line = await sort.evaluate((s) => { const c = s.closest(".behind-bar, .kb-head")!.querySelector('[data-testid="column-pick"]')!.getBoundingClientRect(), r = s.getBoundingClientRect(); return { mid: (r.top + r.bottom) / 2 - (c.top + c.bottom) / 2, gap: r.left - c.right, end: innerWidth - r.right }; });
  expect(Math.abs(line.mid)).toBeLessThan(2); expect(line.gap).toBeGreaterThan(0); expect(line.end).toBeGreaterThan(0);
  // and it still sorts that part's table
  const said = await sort.locator("b").getAttribute("data-says"), first = page.locator(".kb-card:has(.kb-head .k-sort-by) .k-table tbody tr").first(), was = await first.innerText();
  await sort.locator("select").selectOption({ index: 1 });
  await expect(sort.locator("b")).not.toHaveAttribute("data-says", said!);
  await sort.locator("select").selectOption({ index: 2 });
  await expect(first).not.toHaveText(was);
});

test("Admin's jobs: the hours over the clock keep clear of each other at every width, and Home names what waits", async ({ page }, info) => {
  const admin = sessionAs("admin-token", "u-admin", "admin@example.com");
  const waits = (await (await page.request.get(`${API}/admin/overview`, { headers: { Authorization: "Bearer admin-token" } })).json()).server.waiting;
  expect(Object.keys(waits).sort()).toEqual(["invites", "names", "students"]);
  await page.route(/\/admin\/overview/, async (r) => { const res = await r.fetch(), v = await res.json(); v.server.waiting = { invites: 2, students: 1, names: 7 }; await r.fulfill({ response: res, json: v }); });
  const errors = await open(page, "/admin/data/jobs", "Jobs", admin);
  for (const w of info.project.name === "phone" ? [360, 390, 430] : [768, 1024, 1280, 1440]) {
    await page.setViewportSize({ width: w, height: 900 });
    await expect(page.locator(".jobs-axis text").first()).toBeVisible({ timeout: 30_000 });
    await expect.poll(() => page.locator(".jobs-axis text").evaluateAll((ts) => { const b = ts.map((t) => t.getBoundingClientRect()).sort((x, y) => x.left - y.left); return Math.min(...b.slice(1).map((x, i) => x.left - b[i].right)); }), { message: `the narrowest space between two hours at ${w}px` }).toBeGreaterThan(10);
  }
  await page.goto("/admin?open=handled");
  await expect(page.getByTestId("needs-you")).toContainText("2 invite rewards", { timeout: 30_000 });
  await expect(page.getByTestId("needs-you")).toContainText("1 student asks");
  await expect(page.getByTestId("self-fixing")).toContainText("7 customer or supplier names");
  expect(errors).toEqual([]);
});

test("the shared boxes: tags that wrap start at the name's edge, and a row that leads to a page points on", async ({ page }, info) => {
  const errors = await open(page, "/mine", "Markets", who);          // the welcome question, answered here, ends on My space
  await page.goto("/invest?open=all");
  const tags = page.locator(".kb-words > b:has(> .kb-tags)");
  await expect(tags.first()).toBeVisible({ timeout: 30_000 });
  for (const w of info.project.name === "phone" ? [320, 360, 412] : [1024, 1440]) {
    await page.setViewportSize({ width: w, height: 900 });
    // beside the name with a space, or on a line of its own from the name's left edge: never a few px in
    const at = await tags.evaluateAll((bs) => bs.map((b) => { const r = document.createRange(); r.selectNodeContents(b); return b.querySelector(".kb-tags")!.getBoundingClientRect().left - r.getBoundingClientRect().left; }));
    for (const x of at) expect(x < 1 || x > 14, `${x}px in at ${w}px`).toBe(true);
  }
  await open(page, "/chart/IN/RELIANCE", "Reliance", who);
  const turn = page.locator(".chart-next .kb-row:has(a.kb-cover) .kb-turn").first();
  await expect(turn).toBeVisible({ timeout: 30_000 });
  const m = await turn.evaluate((t) => { const v = new DOMMatrix(getComputedStyle(t).transform); return Math.round((Math.atan2(v.b, v.a) * 180) / Math.PI); });
  expect(m, "the arrow's turn, in degrees").toBe(-90);
  expect(errors).toEqual([]);
});

test("a table that grows after it was measured, as its font arrives, still fits its box", async ({ page }, info) => {
  test.skip(info.project.name === "phone", "a phone's rows are cards");
  await page.setViewportSize({ width: 1440, height: 900 });
  await open(page, "/trade/events", "Index changes", who);
  const table = page.getByRole("table", { name: /^Index changes/ }).first();
  await expect(table).toBeVisible({ timeout: 30_000 });
  await table.evaluate((t) => { t.parentElement!.id = "grows"; });
  const wrap = page.locator("#grows");
  await expect(wrap).toHaveClass(/^(?!.*k-fit).*k-tbl-wrap/);
  await page.addStyleTag({ content: "#grows:not(.k-fit) > table { min-width: calc(100% + 40px); }" });        // nothing is drawn again: the table is only wider than when it was measured
  await expect(wrap).toHaveClass(/k-fit/);
  expect(await wrap.evaluate((w) => w.scrollWidth - w.clientWidth)).toBeLessThanOrEqual(1);
});

test("in light, a name inside a circle reads at 4.5:1, and circles with and without a name are one colour", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "light" });
  await open(page, "/mine", "My space", who);
  await page.goto("/invest");
  const big = page.locator(".home-swarm .viz-dotm.named circle");
  await expect(big.first()).toBeAttached({ timeout: 30_000 });
  const see = await big.evaluateAll((cs) => cs.map((c) => getComputedStyle(c).fillOpacity));
  expect(new Set(see).size).toBe(1);
  const said = page.locator(".home-swarm .viz-dotm text").first();
  const ratio = await said.evaluate((t) => {
    const rgb = (c: string) => c.match(/[\d.]+/g)!.slice(0, 3).map(Number), lum = (c: number[]) => { const [r, g, b] = c.map((v) => { const x = v / 255; return x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4; }); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
    const c = getComputedStyle(t.parentElement!.querySelector("circle")!), a = Number(c.fillOpacity), card = rgb(getComputedStyle(t.closest(".k-card, .viz-hero, main")!).backgroundColor), on = rgb(c.fill).map((v, i) => v * a + (card[i] ?? 255) * (1 - a));
    const x = lum(on), y = lum(rgb(getComputedStyle(t).fill)); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05);
  });
  expect(ratio).toBeGreaterThanOrEqual(4.5);
});
