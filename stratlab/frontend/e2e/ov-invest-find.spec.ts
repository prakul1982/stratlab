import { expect, test, type Page } from "@playwright/test";
import { API, open, sane, screenGroup, sessionAs, touchable } from "./pages-kit";

// The redesign of the Invest pages (the owner's approval of 30 Dec 2026), the ones that find a company: Compare (picture 98), Search inside filings (99), Screener (58),
// Themes (59), Results (60) and Look up a company (57). The figures on a page are the server's, for India and the US.
const who = sessionAs("pro-token", "u-pro", "pro@example.com");
const get = async (page: Page, path: string, method: "get" | "post" = "get", data?: unknown) => (await page.request[method](`${API}${path}`, { headers: { Authorization: "Bearer pro-token" }, data })).json();

for (const region of ["IN", "US"] as const) {
  test(`${region} Screener: a ready screen says how many companies meet it, loads its filters, and each subject's box says what is set`, async ({ page }, info) => {
    const errors = await open(page, `/research/screens?region=${region}`, "Screener");
    const ready = page.getByTestId("ready-screens"), want = await get(page, `/research/screens/ready?region=${region}`) as { indexed: number; screens: { id: string; count: number }[] };
    for (const s of want.screens) await expect(ready.getByTestId(`ready-${s.id}`).locator(".kb-val b")).toHaveText(s.count.toLocaleString("en-IN"), { timeout: 30_000 });
    const cheap = want.screens.find((s) => s.id === "cheap")!;
    await ready.getByRole("button", { name: "Low price for its earnings" }).click();
    await expect(page.getByRole("heading", { name: `${cheap.count} of ${want.indexed} companies match` })).toBeVisible({ timeout: 20_000 });
    await expect(page.getByRole("group", { name: "Filters by subject" }).getByRole("button", { name: /^Valuation/ })).toContainText("up to 15");
    await expect(page.getByTestId("screens-on")).toHaveText("1 on");
    await screenGroup(page, "Growth");
    await expect(page.locator("[data-range]").first()).toBeVisible();
    await ready.getByRole("button", { name: "Low price for its earnings" }).click();                    // a second press takes it off
    await expect(page.getByTestId("screens-on")).toContainText("none on");
    if (info.project.name === "phone") await touchable(page);
    await sane(page, errors);
  });
}

for (const [region, a, b] of [["IN", "TCS", "INFY"], ["US", "AAPL", "MSFT"]] as const) {
  test(`${region} Compare: each company's box, their numbers facing each other, their year from the same 100, and the boxes under them`, async ({ page }) => {
    const errors = await open(page, `/research/compare?region=${region}&a=${a}&b=${b}`, "Their numbers, side by side");
    const sides = page.getByRole("group", { name: "The two companies" });
    await expect(sides.getByTestId("pair-a").getByRole("link")).toHaveAttribute("href", `/research/${region}/${a}`);
    await expect(page.getByTestId("pair-lines")).toBeVisible({ timeout: 30_000 });
    await expect(page.getByRole("heading", { name: "Where they differ" })).toBeVisible();
    for (const id of ["table", "flags", "made"]) {
      const under = page.getByTestId("behind"), way = under.locator(`[data-row="${id}"]`);
      if (await way.count()) { await way.click(); await expect(under.locator(`[id="${id}"]`)).toHaveAttribute("data-open", ""); }
      await expect(under.locator(`[id="${id}"]`)).not.toBeEmpty();
    }
    // a different company in one box: the search opens in the box itself
    await sides.getByRole("button", { name: `Change ${b}` }).click();
    await expect(sides.getByTestId("pair-b").getByRole("combobox").or(sides.getByTestId("pair-b").locator("input")).first()).toBeFocused();
    await sane(page, errors);
  });
}

const READY = Array.from({ length: 17 }, (_, i) => ({ name: ["Cement (Indian cement makers and their suppliers)", "Defence", "Private banks", "Fertilisers and agro"][i] ?? `Theme ${String.fromCharCode(65 + i)}`, at: null, day: null, members: 10 + i, searched: 1 }));
for (const region of ["IN", "US"] as const) {
  test(`${region} Themes: every ready theme is a box with its companies and its year, sorted and picked, and a press opens it`, async ({ page }, info) => {
    const rows = READY.map((r) => { const name = region === "IN" ? r.name : r.name.replace(/Indian /g, ""); return { ...r, name, q: name.toLowerCase(), region }; });   // a US list never shows a theme named for India
    await page.route("**/research/theme-library/suggest**", (r) => { const typed = new URL(r.request().url()).searchParams.get("q")!.toLowerCase(); return r.fulfill({ json: { items: rows.filter((x) => x.q.includes(typed)) } }); });
    await page.route("**/research/theme-library/years**", (r) => r.fulfill({ json: { day: "2026-10-27", items: Object.fromEntries(rows.slice(0, 15).map((x, i) => [x.q, { year: i === 1 ? 28.4 : 5 - i, of: 8, listed: i === 0 ? 9 : null }])) } }));
    const errors = await open(page, `/research/themes?region=${region}`, "Ready to open");
    const boxes = page.getByTestId("theme-open");
    await expect(boxes).toHaveCount(17);
    await expect(boxes.filter({ hasText: "Cement" })).toContainText("9 companies");            // its own page's count, not its map's
    await expect(boxes.filter({ hasText: "Defence" })).toContainText("+28%");
    await expect(page.getByTestId("theme-holds")).toContainText("Its numbers");
    await sane(page, errors);
    if (info.project.name === "phone") await touchable(page);
    await page.getByTestId("theme-already").getByRole("combobox", { name: "Sort" }).selectOption("best");
    await expect(boxes.first()).toContainText("Defence");
    await page.getByTestId("theme-already").getByRole("combobox", { name: "Show" }).selectOption("up");
    await expect(boxes).toHaveCount(5);
    await page.getByRole("textbox", { name: "Theme" }).fill("zinc");
    await expect(page.getByText("No ready theme has that name")).toBeVisible();
    await page.getByRole("textbox", { name: "Theme" }).fill("");
    const asked = page.waitForRequest((r) => /\/research\/sector\?/.test(r.url()) && /private(%20|\+)banks/i.test(r.url()));
    await boxes.first().waitFor();
    await page.getByTestId("theme-already").getByRole("combobox", { name: "Show" }).selectOption("all");
    await boxes.getByRole("button", { name: "Private banks" }).click();
    await asked;
    await expect(page).toHaveURL(/q=Private/);
  });
}

for (const region of ["IN", "US"] as const) {
  test(`${region} Results: five boxes count the companies, the chosen ones stand by their day, and a row opens to its earlier results days`, async ({ page }, info) => {
    const errors = await open(page, `/research/results?region=${region}&scope=all`, "Results this week and next", who);
    const want = await get(page, `/research/results?region=${region}&scope=all`) as { groups: Record<string, number> };
    for (const [id, n] of Object.entries(want.groups)) await expect(page.getByTestId(`results-${id}`).locator(".kb-val b")).toHaveText(n.toLocaleString("en-IN"), { timeout: 30_000 });
    const list = page.getByTestId("results-by-date");
    await expect(list.getByTestId("results-date").first()).toBeVisible();
    const more = list.getByRole("button", { name: /^More on / }).first(), sym = (await more.getAttribute("aria-label"))!.replace("More on ", "");
    await more.click();
    await expect(page.getByTestId("results-more")).toContainText(`Open ${sym}`);
    await expect(page.getByTestId("results-more")).toContainText(/results days/);
    if (info.project.name === "phone") await touchable(page);
    await sane(page, errors);
    // the next week by its box; a second press shows both weeks; the reader's own are a box too, kept in the address
    await page.getByTestId("results-next").getByRole("button").click();
    await expect(page.getByTestId("results-picture").getByRole("heading", { level: 2 })).toContainText("Next week");
    await page.getByTestId("results-next").getByRole("button").click();
    await expect(page.getByTestId("results-picture").getByRole("heading", { level: 2 })).toContainText("Both weeks");
    await page.getByRole("radio", { name: "Two weeks", exact: true }).click();
    await expect(page.getByTestId("week-circles").locator(".viz-week-day")).toHaveCount(14);
    await page.getByRole("radio", { name: "By date", exact: true }).click();
    await page.getByTestId("results-mine").getByRole("button").click();
    await expect(page).toHaveURL(/scope=mine/);
    await sane(page, errors);
  });
}

for (const region of ["IN", "US"] as const) {
  test(`${region} Look up a company: the companies opened lately with their price and year, the other ways in, the levels and the headlines`, async ({ page }, info) => {
    const list = region === "IN" ? [["TCS", "Tata Consultancy Services"], ["INFY", "Infosys"], ["ITC", "ITC"]] : [["AAPL", "Apple"], ["NVDA", "NVIDIA"]];
    await page.addInitScript(([r, l]) => localStorage.setItem("stratlab.recent.co.u-pro", JSON.stringify((l as string[][]).map(([symbol, name]) => ({ region: r, symbol, name })))), [region, list] as const);
    const errors = await open(page, `/research?region=${region}`, "Look up a company", who);
    const mine = page.getByTestId("your-companies"), boxes = mine.getByTestId("your-company");
    await expect(boxes).toHaveCount(list.length);
    const ids = list.map(([s]) => `${region}:${s}`), want = (await get(page, `/watch/quotes?ids=${ids.join(",")}`) as { quotes: Record<string, { price: number }> }).quotes;
    for (const [i, id] of ids.entries()) await expect(boxes.nth(i).locator(".lookup-co-head b")).toContainText(want[id].price.toLocaleString(region === "IN" ? "en-IN" : "en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }), { timeout: 30_000 });
    await expect(boxes.first().getByRole("img", { name: /the past year/ })).toBeVisible();
    await expect(page.getByTestId("lookup-ways").getByRole("link")).toHaveCount(4);
    await expect(page.getByTestId("lookup-ways").getByRole("link", { name: "Screener" })).toHaveAttribute("href", `/research/screens?region=${region}`);
    await expect(page.getByTestId("lookup-levels").getByRole("table")).toContainText(region === "IN" ? "NIFTY 50" : "S&P 500");
    if (info.project.name === "phone") await touchable(page);
    await sane(page, errors);
    await mine.getByRole("radio", { name: "Held" }).click();
    await expect(page).toHaveURL(/yours=held/);
    await expect(boxes.first().or(mine.getByText("No holdings added yet"))).toBeVisible();
    await mine.getByRole("radio", { name: "Opened lately" }).click();
    await boxes.first().getByRole("link").click();
    await expect(page).toHaveURL(new RegExp(`/research/${region}/${list[0][0]}`));
  });
}

test("Look up a company: a box closes to its title and moves, both kept after a reload; Reset order puts it back", async ({ page }) => {
  await open(page, "/research?region=IN", "Look up a company", who);
  const ways = page.getByTestId("lookup-ways"), yours = page.getByTestId("your-companies"), y = async (b: typeof ways) => (await b.boundingBox())!.y;
  await expect(ways.getByRole("link")).toHaveCount(4);
  await ways.getByRole("button", { name: "Close section" }).click();
  await expect(ways.getByRole("link")).toHaveCount(0);
  await ways.getByRole("button", { name: "Move section" }).click();
  await page.getByRole("menuitem", { name: "Move up" }).click();
  await expect.poll(async () => (await y(ways)) < (await y(yours))).toBe(true);
  await page.reload();
  await expect(ways.getByRole("button", { name: "Open section" })).toBeVisible({ timeout: 30_000 });
  await expect.poll(async () => (await y(ways)) < (await y(yours))).toBe(true);
  await ways.getByRole("button", { name: "Open section" }).click();
  await expect(ways.getByRole("link")).toHaveCount(4);
  await ways.getByRole("button", { name: "Move section" }).click();
  await page.getByRole("menuitem", { name: "Reset order" }).click();
  await expect.poll(async () => (await y(ways)) > (await y(yours))).toBe(true);
});
