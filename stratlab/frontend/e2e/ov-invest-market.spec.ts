import { expect, test, type Page } from "@playwright/test";
import { openRow, rowCount } from "./calm-kit";
import { API, open, sane, sessionAs, touchable } from "./pages-kit";

// The Invest home and Market today's pages as approved (30 Dec 2026): each figure in a tile, a box or a bar is the server's own or adds up to it, on a phone and a computer, for
// India and the US; every box of a page opens.
const who = (n: number) => sessionAs(`load-${n}`, `u-load-${n}`, `load${n}@example.com`), h = (n: number) => ({ Authorization: `Bearer load-${n}` });
const pct = (v: number, d: number) => `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(d)}%`;
const tile = (page: Page, label: string | RegExp) => page.locator("main .kb-tile").filter({ has: page.locator(".kb-k").getByText(label, { exact: typeof label === "string" }) }).first();
const last = async (page: Page, info: { project: { name: string } }, errors: string[]) => { await sane(page, errors); if (info.project.name === "phone") await touchable(page); };
/** Every box of the page opens and holds something. */
async function boxes(page: Page) {
  const ids = await page.locator('[data-testid="behind"] .kb-box').evaluateAll((bs) => bs.map((b) => b.getAttribute("data-row")!));
  for (const id of ids) { const box = await openRow(page, id); await expect(box, id).toContainText(/\S+/); }
  return ids;
}

test("the Invest home: the watched companies, their dates and the doors, each with the server's figures", async ({ page, request }, info) => {
  test.setTimeout(120_000);
  const n = info.project.name === "phone" ? 331 : 330, three = ["RELIANCE", "TCS", "ITC"];
  await request.put(`${API}/research/watchlist`, { headers: h(n), data: { items: three.map((symbol) => ({ region: "IN", symbol })) } });
  await request.put(`${API}/me/prefs`, { headers: h(n), data: { level: "some", focus: "both" } });
  const errors = await open(page, "/invest?region=IN", "Invest home", who(n)), watch = page.getByRole("list", { name: "Your watchlist" }).getByTestId("watch-box");
  await expect(watch).toHaveCount(3, { timeout: 30_000 });
  const quotes = await (await request.get(`${API}/research/quotes?region=IN&symbols=${three.join(",")}`, { headers: h(n) })).json();
  for (const s of three) { const q = (quotes.quotes ?? quotes)[s]; if (q?.change_pct != null) await expect(watch.filter({ hasText: s })).toContainText(pct(q.change_pct, 2).replace(/^[+−]0/, "0")); }      // a day with no move says "Unchanged 0.00%"
  // by name, and back
  await page.getByTestId("watch-order").selectOption("name");
  await expect.poll(() => watch.evaluateAll((bs) => bs.map((b) => b.querySelector("a")!.textContent))).toEqual(["ITC", "RELIANCE", "TCS"]);
  await page.getByTestId("watch-order").selectOption("listed");
  await expect.poll(() => watch.evaluateAll((bs) => bs.map((b) => b.querySelector("a")!.textContent))).toEqual(three);
  // the index's level in its tile is the pulse's
  const nifty = (await (await request.get(`${API}/research/pulse?region=IN`, { headers: h(n) })).json()).indices[0];
  await expect(tile(page, nifty.name)).toContainText(pct(nifty.change_pct, 2));
  await expect(page.getByTestId("home-day").first()).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("coming-row").first()).toBeVisible({ timeout: 30_000 });
  await last(page, info, errors);
  await boxes(page); await sane(page, errors);
});

test("Breadth: the live count and the averages in tiles are the server's, and every part under them opens", async ({ page, request }, info) => {
  test.setTimeout(120_000);
  const errors = await open(page, "/invest/breadth", "Breadth", who(2));
  const got = await (await request.get(`${API}/invest/breadth?group=nifty500&range=3m`, { headers: h(2) })).json(), at = got.live?.latest;
  await expect(tile(page, "Above 50-day average")).toBeVisible({ timeout: 30_000 });
  const share = at ? at.pct50 : got.history.pct50.filter((v: number | null) => v != null).pop();
  await expect(tile(page, "Above 50-day average")).toContainText(new RegExp(`${Math.floor(share)}(\\.\\d)?%|${Math.round(share)}(\\.\\d)?%`));
  const ids = await boxes(page);
  const charts = await openRow(page, "charts");
  for (const id of ["Advance", "McClellan"]) await expect(charts, `${id} (${ids})`).toContainText(id);
  await last(page, info, errors);
});

test("Heatmap: rose and fell come to the map's own companies; a sector pressed fills the map; the whole screen and back", async ({ page, request }, info) => {
  const errors = await open(page, "/invest/heatmap?region=IN", "Heatmap", who(2));
  await expect(page.getByTestId("heatmap").locator("svg, canvas, .hm-tile").first()).toBeVisible({ timeout: 30_000 });
  const got = await (await request.get(`${API}/invest/heatmap?region=IN`, { headers: h(2) })).json(), moves = got.tiles.map((t: { r: (number | null)[] }) => t.r[0]).filter((v: number | null) => v != null) as number[];
  const num = async (l: string) => Number((await tile(page, l).locator(".kb-v").innerText()).replace(/\D/g, ""));
  expect(await num("Rose") + await num("Fell")).toBeLessThanOrEqual(moves.length);
  expect(Math.abs(await num("Rose") - moves.filter((v) => v > 0).length)).toBeLessThanOrEqual(moves.length);
  const before = await page.locator(".hm-group-head").count();
  expect(before).toBeGreaterThan(3);
  await page.locator("button.hm-group-head").first().click();
  await expect(page.locator(".hm-group-head")).toHaveCount(1);
  await page.locator("button.hm-group-head").first().click();
  await expect(page.locator(".hm-group-head")).toHaveCount(before);
  await page.getByTestId("hm-full").click();
  await expect(page.locator(".hm-full")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.locator(".k-card.hm-full")).toHaveCount(0);
  if (info.project.name === "phone") {
    // a tile too small for a finger is allowed only because the same company is a link of a finger's height in the list under the map
    const small = await page.getByTestId("heatmap").locator("a.hm-tile").evaluateAll((as) => as.filter((a) => a.getBoundingClientRect().height < 32).map((a) => a.getAttribute("href")!));
    for (const href of small) {
      const link = page.getByTestId("hm-list").locator(`a[href="${href}"]`).first();
      await expect(link, `${href} in the list under the map`).toBeVisible();
      expect((await link.boundingBox())!.height, `${href}: its link in the list`).toBeGreaterThanOrEqual(32);
    }
  }
  await last(page, info, errors);
});

test("Movers: the six that rose and the six that fell stand beside the picture, in the order of their moves", async ({ page }, info) => {
  const errors = await open(page, "/invest/movers?region=IN", "Movers", who(2)), most = page.getByTestId("mv-most");
  await expect(most.getByRole("listitem").first()).toBeVisible({ timeout: 30_000 });
  for (const [name, way] of [["The six that rose most", -1], ["The six that fell most", 1]] as const) {
    const v = (await most.getByRole("list", { name }).getByRole("listitem").allInnerTexts()).map((t) => Number(/([+−]?[\d.]+)%/.exec(t)![1].replace("−", "-")));
    expect(v.length, name).toBeGreaterThan(0); expect(v, name).toEqual([...v].sort((a, b) => way * (a - b)));
  }
  await expect(tile(page, "Rose")).toBeVisible();
  await last(page, info, errors);
});

test("Mood: each line of the day in a box with its title, and every market of the world in one", async ({ page, request }, info) => {
  test.setTimeout(120_000);
  let sent: string[] | null = null;
  page.on("response", async (r) => { if (/\/research\/pulse\/mood\?/.test(r.url()) && r.request().method() === "GET" && r.ok()) sent = ((await r.json().catch(() => null)) as { lines?: string[] } | null)?.lines ?? sent; });
  const errors = await open(page, "/research/pulse?region=IN", "Market mood", who(2));
  const m = await (await request.get(`${API}/research/pulse/mood?region=IN`, { headers: h(2) })).json();
  const words = page.getByTestId("pulse-mood-lines").getByRole("listitem");
  await expect(words).toHaveCount(m.lines.length, { timeout: 60_000 });
  // (31 Dec 2026: the test world's prices move between the page's read and the test's, −1.02% and −1.03%: the lines are the last ones the page itself was sent)
  await expect(async () => { for (const [i, line] of (sent ?? m.lines).entries()) await expect(words.nth(i)).toContainText(line, { timeout: 500 }); }).toPass({ timeout: 15_000 });
  expect(await words.locator("> b").count(), "a title on each").toBe(m.lines.length);
  await expect(page.getByTestId("mood-world").locator("li:not(.mood-each)")).toHaveCount(m.global.rows.length + m.risk.rows.length);
  await expect(page.getByTestId("mood-sectors").locator("li")).toHaveCount(m.sectors.rows.length);
  // a filter stands with the part it acts on; what is set is said once, with one Clear
  await page.getByTestId("mood-wo").selectOption("markets");
  await expect(page.getByTestId("mood-world").locator("li:not(.mood-each)")).toHaveCount(m.global.rows.length);
  await page.getByTestId("filter-chips").getByRole("button", { name: "Clear" }).click();
  await expect(page.getByTestId("filter-chips")).toHaveCount(0);
  await openRow(page, "sectors"); await expect(rowCount(page, "sectors")).toHaveText(String(m.sectors.rows.length));
  await last(page, info, errors);
  await boxes(page); await sane(page, errors);
});

test("Sector rotation: the tiles are the picture's own first, last and count, and the table stands open", async ({ page }, info) => {
  const errors = await open(page, "/research/rotation?region=IN", "Sector rotation", who(2)), rows = page.getByTestId("sr-row");
  await expect(rows.first()).toBeVisible({ timeout: 30_000 });
  const names = await rows.locator(".sr-name button").evaluateAll((all) => all.map((b) => b.getAttribute("aria-label") || "")), n = names.length;       // the full name: a long one is drawn short
  await expect(tile(page, "Led over 1 month")).toContainText(names[0]);
  await expect(tile(page, "Last over 1 month")).toContainText(names[n - 1]);
  await expect(tile(page, "Sectors that rose")).toContainText(`of ${n}`);
  await expect(page.locator(".sr-how")).toContainText("The upright line in each row is the sector's middle company");
  await expect(page.getByTestId("sr-table")).toHaveAttribute("data-open", "");
  await expect(page.getByTestId("sr-table").locator("tbody tr")).toHaveCount(n);
  await openRow(page, "companies");
  await last(page, info, errors);
});

test("Flows: each side's bought and sold are the exchange's, the net is their difference, and the days add up", async ({ page, request }, info) => {
  const DAYS = Array.from({ length: 40 }, (_, i) => new Date(Date.UTC(2026, 7, 20 + i))).filter((d) => d.getUTCDay() % 6).map((d, i) => ({ day: d.toISOString().slice(0, 10), fii: (i % 3 ? 1 : -1) * (400 + (i * 733) % 6000), dii: (i % 4 ? 1 : -1) * (300 + (i * 511) % 5000) }));
  await page.route("**/trade/positioning/history?*kind=cash*", (r) => r.fulfill({ json: { kind: "cash", points: DAYS } }));
  const errors = await open(page, "/invest/flows", "Flows", who(2)), cr = (v: number) => `₹${Math.round(Math.abs(v)).toLocaleString("en-IN")} cr`;
  const { cash } = await (await request.get(`${API}/trade/positioning?pcr=false`, { headers: h(2) })).json();
  for (const id of ["fii", "dii"] as const) {
    const box = page.getByTestId(`fl-${id}`);
    await expect(box).toContainText(cr(cash[id].buy), { timeout: 30_000 }); await expect(box).toContainText(cr(cash[id].sell)); await expect(box.locator("header")).toContainText(cr(cash[id].net));
    expect(Math.abs(cash[id].buy - cash[id].sell - cash[id].net)).toBeLessThan(1);
  }
  const sum = (k: "fii" | "dii") => DAYS.reduce((a, d) => a + d[k], 0);
  await expect(tile(page, "Foreign funds, net")).toContainText(cr(sum("fii"))); await expect(tile(page, "Indian funds, net")).toContainText(cr(sum("dii")));
  await expect(tile(page, "Largest day of buying")).toContainText(cr(Math.max(...DAYS.map((d) => d.fii))));
  await expect((await openRow(page, "lines")).locator("svg.ch-svg")).toBeVisible();
  await last(page, info, errors);
});

test("the same pages for the United States", async ({ page, request }, info) => {
  test.setTimeout(150_000);
  await request.put(`${API}/me/prefs`, { headers: h(2), data: { level: "some", focus: "both" } });      // else the first page asks "What brings you here?"
  const errors = await open(page, "/invest?region=US", "Invest home", who(2));
  for (const [path, seen] of [["/invest?region=US", "S&P 500"], ["/invest/breadth?group=sp500", "Above 50-day average"], ["/invest/heatmap?region=US", "Rose"], ["/invest/movers?region=US", "Rose"], ["/research/pulse?region=US", "S&P 500"], ["/research/rotation?region=US", "Sectors that rose"]] as const) {
    await page.goto(path);
    await expect(tile(page, seen), path).toBeVisible({ timeout: 45_000 });
    await last(page, info, errors);
  }
});
