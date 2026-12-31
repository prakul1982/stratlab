import { expect, test, type Page } from "@playwright/test";
import { clearFilters } from "./calm-kit";
import { API, open, sane, sessionAs, settle, touchable } from "./pages-kit";
import { giveWatch, WATCH_IN } from "./watch-kit";

// web246, page 48: the watchlist's picture first, its companies under it. Every stored figure is the server's own (GET /research/watchlist/facts), every price its quote.
const as = (n: number) => sessionAs(`load-${n}`, `u-load-${n}`, `load${n}@example.com`);
const HEAD = "Companies you're watching", box = (page: Page, name: string) => page.getByRole("combobox", { name, exact: true }).first();
const table = (page: Page) => page.getByRole("table", { name: "Your watchlist" }), names = (page: Page) => table(page).getByTestId("watch-symbol").allInnerTexts();
// (changed on purpose, the owner's pictures of 29 Dec 2026: the list, the dates and the other lists are cards that stand open, each with its count beside its name; a row leads with the company's name)
const list = (page: Page) => page.getByTestId("watch-list-row"), dates = (page: Page) => page.getByTestId("watch-dates");
type Facts = { facts: Record<string, { name: string; chg_1m: number | null; chg_1y: number | null; sector: string | null; stage: number | null; from_high: number | null }>; days: string[]; closes: Record<string, (number | null)[]>; ahead: Record<string, { date: string; text: string }[]> };

/** "Custom…" on one of the picture's or the row's own drop-downs. */
async function custom(page: Page, name: string, ...typed: string[]) {
  await box(page, name).selectOption({ label: "Custom…" });
  const b = page.locator(".viz-custom");
  for (const [i, v] of typed.entries()) await b.locator("input").nth(i).fill(v);
  await b.getByRole("button", { name: "Apply" }).click();
}

// (30 Dec 2026: a company stands without its "Ltd" on the page; the file keeps the whole name)
test("the picture leads: each company by two periods or a bar each for one, any two dates of your own, the list under it with every figure", async ({ page, request }, info) => {
  const phone = info.project.name === "phone", n = phone ? 178 : 215;
  await giveWatch(request, `load-${n}`);
  const f = await (await request.get(`${API}/research/watchlist/facts?region=IN&symbols=${WATCH_IN.join(",")}`, { headers: { Authorization: `Bearer load-${n}` } })).json() as Facts;
  const errors = await open(page, "/research/watchlist?region=IN", HEAD, as(n));
  const pic = page.getByTestId("watch-picture");
  if (phone) {
    await expect(pic.getByTestId("watch-bars")).toBeVisible({ timeout: 30_000 });          // one period a bar on a phone, two a circle one pick away
    await expect(pic.getByRole("heading", { name: "How each one moved" })).toBeVisible();
    const best = [...WATCH_IN].sort((a, b) => (f.facts[b].chg_1m ?? -999) - (f.facts[a].chg_1m ?? -999))[0];
    await expect(pic.getByTestId("watch-bars")).toContainText(new RegExp(`^${f.facts[best].name.replace(/ Ltd$/, "")}`));
    await page.getByTestId("watch-draw").selectOption("two");
  }
  const dots = pic.getByTestId("watch-scatter");
  await expect(dots).toBeVisible({ timeout: 30_000 });
  await expect(pic.getByRole("heading", { name: "Past month across, past year up" })).toBeVisible();
  await expect(page.getByTestId("watch-note")).toHaveText(new RegExp(`^${WATCH_IN.length} companies`));
  await box(page, "Up").selectOption("day");
  await expect(pic.locator("h2")).toContainText("Past month across, ");
  await box(page, "Colour by").selectOption("stage");
  await expect(pic.locator(".viz-keys")).toContainText("Stage 2, rising");
  await custom(page, "Across", "2 Mar 2026", "30 Sep 2026");
  await expect(pic.locator("h2")).toContainText("2 Mar to 30 Sep 2026 across");
  await expect(page).toHaveURL(/[?&]x=/);
  // the list: under the picture, a row a company in the order it was added
  await expect(list(page).locator(".k-card-titlerow").first()).toContainText(`${WATCH_IN.length} companies`);
  expect(await names(page)).toEqual(WATCH_IN);
  const first = table(page).locator("tbody tr").first();
  await expect(first).toContainText("Reliance Industries");
  if (phone) { await first.getByRole("button", { name: /^Every figure of / }).click(); await expect(table(page)).toContainText("Market value"); await expect(page.getByRole("button", { name: "Remove RELIANCE from your watchlist" })).toBeVisible(); await touchable(page); }
  else {
    await expect(table(page).locator("thead")).toContainText("52-week range");
    await expect(table(page).locator("thead")).not.toContainText("P/E");
    await page.getByTestId("column-pick").locator("summary").click();
    await page.getByRole("checkbox", { name: "P/E" }).check();
    await page.keyboard.press("Escape");
    await expect(table(page).locator("thead")).toContainText("P/E");
  }
  await page.getByTestId("watch-sort").selectOption("y1");
  const byYear = [...WATCH_IN].sort((a, b) => (f.facts[b].chg_1y ?? -999) - (f.facts[a].chg_1y ?? -999));
  await expect.poll(() => names(page)).toEqual(byYear);
  await settle(page);
  await sane(page, errors);
});

test("the filters: a sector, a trend and dates coming up, each a chip with one Clear; a company that isn't known never meets one", async ({ page, request }, info) => {
  const n = info.project.name === "phone" ? 178 : 215;
  await giveWatch(request, `load-${n}`);
  const f = await (await request.get(`${API}/research/watchlist/facts?region=IN&symbols=${WATCH_IN.join(",")}`, { headers: { Authorization: `Bearer load-${n}` } })).json() as Facts;
  const errors = await open(page, "/research/watchlist?region=IN", HEAD, as(n));
  await expect(list(page).locator(".k-card-titlerow").first()).toContainText(`${WATCH_IN.length} companies`, { timeout: 30_000 });
  const sector = f.facts.HDFCBANK.sector!, banks = WATCH_IN.filter((s) => f.facts[s].sector === sector);
  await box(page, "Sector").selectOption(sector);
  await expect.poll(() => names(page)).toEqual(banks);
  await expect(page.getByTestId("filter-chips")).toContainText(sector);
  await clearFilters(page);
  await expect.poll(() => names(page)).toEqual(WATCH_IN);
  await box(page, "Trend").selectOption("2");
  await expect.poll(() => names(page)).toEqual(WATCH_IN.filter((s) => f.facts[s].stage === 2));
  await box(page, "Trend").selectOption("");
  await custom(page, "Coming up", "3");
  const by = (d: number) => WATCH_IN.filter((s) => f.ahead[s]?.[0] && f.ahead[s][0].date <= new Date(Date.UTC(2026, 9, 28 + d)).toISOString().slice(0, 10));
  await expect.poll(() => names(page)).toEqual(by(3));
  await expect(page.getByTestId("filter-chips")).toContainText("3 days");
  // every date ahead of the companies left
  const n3 = by(3).reduce((t, s) => t + f.ahead[s].length, 0);
  await expect(dates(page).locator(".k-card-titlerow").first()).toContainText(`${n3} date${n3 === 1 ? "" : "s"}`);
  await expect(dates(page).getByTestId("watch-date")).toHaveCount(n3);
  await sane(page, errors);
});

test("a company added from the row, one removed with Undo, and a list made in the Markets panel picked, added to and opened", async ({ page, request }, info) => {
  const n = info.project.name === "phone" ? 187 : 214;
  await giveWatch(request, `load-${n}`, ["RELIANCE", "TCS"], [], true);
  const errors = await open(page, "/research/watchlist?region=IN", HEAD, as(n));
  await expect.poll(() => names(page), { timeout: 30_000 }).toEqual(["RELIANCE", "TCS"]);
  const add = page.getByTestId("watch-add").getByRole("combobox");
  await add.fill("INFY");
  await page.getByRole("option").filter({ hasText: "INFY" }).first().click();
  await expect.poll(() => names(page)).toEqual(["RELIANCE", "TCS", "INFY"]);
  const remove = async (s: string, from = "your watchlist") => { if (info.project.name === "phone") await table(page).locator("tbody tr").filter({ hasText: s }).first().getByRole("button", { name: /^Every figure of / }).click(); await page.getByRole("button", { name: `Remove ${s} from ${from}` }).click(); };
  await remove("TCS");
  await expect.poll(() => names(page)).toEqual(["RELIANCE", "INFY"]);
  await page.locator(".toast").getByRole("button", { name: "Undo" }).click();
  await expect.poll(() => names(page)).toEqual(["RELIANCE", "TCS", "INFY"]);
  // the panel's own list: named under the picture, picked in the row, its Indian companies here
  const lists = page.getByTestId("watch-other-lists");
  await expect(lists).toContainText("Metals");
  await expect(lists).toContainText("4 symbols");
  await expect(lists.getByRole("button", { name: "Open Metals in the Markets panel" })).toBeVisible();
  await page.getByTestId("watch-list").selectOption({ label: "Metals" });
  await expect.poll(() => names(page)).toEqual(["TATASTEEL", "JSWSTEEL", "VEDL"]);
  await expect(page.getByTestId("watch-list-row")).toContainText("Metals");
  await remove("VEDL", "Metals");
  await expect.poll(() => names(page)).toEqual(["TATASTEEL", "JSWSTEEL"]);
  // (changed on purpose, 31 Dec 2026: the screen changes at once and the save follows, so the server is asked until it has it)
  const kept = async () => ((await (await request.get(`${API}/watch/lists`, { headers: { Authorization: `Bearer load-${n}` } })).json()) as { lists: { name: string; items: { id: string }[] }[] }).lists.find((l) => l.name === "Metals")!.items.map((i) => i.id);
  await expect.poll(kept).toEqual(["IN:TATASTEEL", "IN:JSWSTEEL", "CMDTY:GC=F"]);       // its gold future stays
  await sane(page, errors);
});

test("a removal right after an addition is saved after it: its Undo stays and the company stays off (31 Dec: both saves went out at once, the slower one last)", async ({ page, request }, info) => {
  const n = info.project.name === "phone" ? 187 : 214, sent: string[][] = [];
  await giveWatch(request, `load-${n}`, ["RELIANCE", "TCS"], [], true);
  let first = true;
  await page.route("**/research/watchlist", async (r) => {
    if (r.request().method() !== "PUT") return r.fallback();
    const slow = first; first = false;
    if (slow) await new Promise((ok) => setTimeout(ok, 2500));           // the addition's save is the slow one
    sent.push((r.request().postDataJSON() as { items: { symbol: string }[] }).items.map((i) => i.symbol));
    return r.fallback();
  });
  const errors = await open(page, "/research/watchlist?region=IN", HEAD, as(n));
  await expect.poll(() => names(page), { timeout: 30_000 }).toEqual(["RELIANCE", "TCS"]);
  await page.getByTestId("watch-add").getByRole("combobox").fill("INFY");
  await page.getByRole("option").filter({ hasText: "INFY" }).first().click();
  await expect.poll(() => names(page)).toEqual(["RELIANCE", "TCS", "INFY"]);
  if (info.project.name === "phone") await table(page).locator("tbody tr").filter({ hasText: "TCS" }).first().getByRole("button", { name: /^Every figure of / }).click();
  await page.getByRole("button", { name: "Remove TCS from your watchlist" }).click();
  await expect.poll(() => names(page)).toEqual(["RELIANCE", "INFY"]);              // the screen changes at once
  await expect.poll(() => sent.length, { timeout: 10_000 }).toBe(2);
  expect(sent).toEqual([["RELIANCE", "TCS", "INFY"], ["RELIANCE", "INFY"]]);
  await expect(page.locator(".toast")).toContainText("TCS removed from your watchlist.");
  await expect(page.locator(".toast").getByRole("button", { name: "Undo" })).toBeVisible();
  const kept = await (await request.get(`${API}/research/watchlist`, { headers: { Authorization: `Bearer load-${n}` } })).json() as { items: { symbol: string }[] };
  expect(kept.items.map((i) => i.symbol)).toEqual(["RELIANCE", "INFY"]);
  await sane(page, errors);
});

test("an alert on a company from its own row; the US list; At a glance keeps its cards; and an empty list says what to do", async ({ page, request }, info) => {
  const phone = info.project.name === "phone", n = phone ? 187 : 214;
  await giveWatch(request, `load-${n}`, [], ["AAPL", "MSFT"]);
  const errors = await open(page, "/research/watchlist?region=IN", HEAD, as(n));
  await expect(page.getByText("Nothing in your India watchlist yet")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("watch-picture")).toHaveCount(0);
  await page.getByRole("radiogroup", { name: "Market" }).getByRole("radio", { name: "US" }).click();
  await expect.poll(() => names(page), { timeout: 30_000 }).toEqual(["AAPL", "MSFT"]);
  await expect(page.getByRole("combobox", { name: "Filings", exact: true })).toHaveCount(0);                 // no US feed of red-flag filings
  await expect(table(page)).toContainText("$183.00");
  if (phone) await table(page).locator("tbody tr").first().getByRole("button", { name: /^Every figure of / }).click();
  await page.getByRole("button", { name: "Set an alert on AAPL" }).click();
  await expect(page.getByRole("dialog", { name: "Alert on AAPL" })).toBeVisible();
  await page.keyboard.press("Escape");
  await page.getByRole("radiogroup", { name: "Watchlist view" }).getByRole("radio", { name: "At a glance" }).click();
  await expect(page).toHaveURL(/\/research\/investor/);
  await expect(page.locator(".glance-cards .k-card")).toHaveCount(2, { timeout: 30_000 });
  await expect(page.locator(".glance-cards")).toContainText("Checklist");
  await sane(page, errors);
});

test("the four figures over the picture say what the list says: up and down, best and worst of the month, the next day with a date", async ({ page, request }, info) => {
  const n = info.project.name === "phone" ? 178 : 215;
  await giveWatch(request, `load-${n}`);
  const f = await (await request.get(`${API}/research/watchlist/facts?region=IN&symbols=${WATCH_IN.join(",")}`, { headers: { Authorization: `Bearer load-${n}` } })).json() as Facts;
  const errors = await open(page, "/research/watchlist?region=IN", HEAD, as(n));
  const tiles = page.getByTestId("watch-tiles").getByRole("listitem"), ranked = [...WATCH_IN].filter((s) => f.facts[s].chg_1m != null).sort((a, b) => f.facts[b].chg_1m! - f.facts[a].chg_1m!);
  await expect(tiles).toHaveCount(4, { timeout: 30_000 });
  await expect(tiles.nth(0)).toContainText(/\d+ up, \d+ down/);
  // (changed on purpose, 30 Dec 2026: names stand without "Ltd")
  await expect(tiles.nth(1)).toContainText(f.facts[ranked[0]].name.replace(/ Ltd$/, ""));
  await expect(tiles.nth(2)).toContainText(f.facts[ranked[ranked.length - 1]].name.replace(/ Ltd$/, ""));
  const first = WATCH_IN.flatMap((s) => (f.ahead[s] ?? []).map((a) => a.date)).sort();
  await expect(tiles.nth(3)).toContainText(`${first.filter((d) => d === first[0]).length} date`);
  // a day's dates stand in one box beside its tile, each company by its whole name
  await expect(dates(page).getByRole("group", { name: "Dates ahead" }).getByRole("region").first()).toBeVisible();
  await expect(dates(page).getByRole("link", { name: "Calendar" })).toHaveAttribute("href", "/calendar");
  await sane(page, errors);
});
