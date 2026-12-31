import { expect, test, type Page } from "@playwright/test";
import { openRow } from "./calm-kit";

// web246, page 52: a holder's companies are drawn first, by the stake held and what the share did over a year; the lists stay behind it. The US tab draws the
// 13D and 13G filings by month and who files most.
const API = process.env.E2E_API!;
async function open(page: Page, path: string, who = "admin", h1: RegExp = /^Named holders$/) {
  const errors: string[] = [], id = who === "admin" ? "u-admin" : `u-${who}`;
  page.on("pageerror", (e) => errors.push(e.message));
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.route("**/*", (r) => { const h = new URL(r.request().url()).hostname; return h === "127.0.0.1" || h === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" }); });
  await page.route(`${API}/me`, async (r) => { const res = await r.fetch(); await r.fulfill({ response: res, json: { ...(await res.json()), established: true } }); });
  await page.addInitScript(([t, u]) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify({ access_token: t, token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 8640000, refresh_token: "r",
    user: { id: u, aud: "authenticated", email: "reader@example.com", role: "authenticated", app_metadata: {}, user_metadata: {} } })); localStorage.setItem("stratlab.tour.v1", "1"); }, [`${who}-token`, id]);
  await page.goto(path);
  await expect(page.getByRole("heading", { level: 1, name: h1 })).toBeVisible({ timeout: 60_000 });
  return errors;
}
const fits = async (page: Page) => expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), "no sideways scroll").toBeLessThanOrEqual(1);
/** The holder's three companies and three more with a price, so there is enough to draw. */
const more = (page: Page) => page.route((u) => u.href.startsWith(API) && u.pathname === "/invest/holders/holdings", async (r) => {
  const res = await r.fetch(), body = await res.json(), first = body.rows[0];
  body.rows = [...body.rows, ...[["AXISBANK", 6.2, "up", 0.4, 12], ["ITC", 2.1, "down", -0.3, -8], ["TITAN", 5.3, "new", null, 22]].map(([symbol, pct, change, pct_change, chg_1y]) => ({ ...first, symbol, company: `${symbol} Ltd`, pct, change, pct_change, chg_1y,
    prev_pct: change === "new" ? null : Number(pct) - Number(pct_change), sector: symbol === "AXISBANK" ? "Banks" : "Consumer", cap: 100000, last: 100, value: 1e10 }))];
  body.count = body.rows.length; body.new = 1;
  await r.fulfill({ response: res, json: body });
});
const drawn = (page: Page) => page.getByTestId("holder-picture").locator("[data-id]").evaluateAll((cs) => cs.map((c) => c.getAttribute("data-id")).sort());

test("before a search: the names most companies name, a press away", async ({ page }) => {
  const errors = await open(page, "/invest/holders");
  const bars = page.getByTestId("holder-popular");
  await expect(bars).toContainText("Ashish Kacholia");
  await expect(page.getByTestId("filter-bar")).toHaveCount(0);                    // nothing to filter yet
  // (changed on purpose, the redesign, picture 97, 30 Dec 2026: each name has its own Follow button beside it)
  await expect(bars.getByRole("button", { name: "Follow Ashish Kacholia" })).toBeVisible();
  // the list has its file, every name and count that is on the screen
  const [file] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Download CSV: Holders named in the most companies" }).click()]);
  const csv = await (await import("node:fs/promises")).readFile((await file.path())!, "utf8");
  expect(csv.replace(/^\uFEFF/, "").trim().split(/\r?\n/)).toHaveLength(1 + await bars.locator("li").count());
  expect(csv).toMatch(/^"?Ashish Kacholia"?,"?3"?$/m);
  await bars.locator("li", { hasText: "Ashish Kacholia" }).getByRole("button").first().click();
  await expect(page.getByTestId("holder-count")).toContainText("Listed in 3 companies");
  // (changed on purpose, picture 97, 30 Dec 2026: the companies stand on one line by the stake, which needs no price, so all three are drawn whatever is priced)
  await expect.poll(() => drawn(page)).toHaveLength(3);
  await expect(page.getByTestId("holder-companies")).toContainText("3.91%");
  await fits(page);
  expect(errors).toEqual([]);
});

test("a long name is whole: two funds of one house never read the same", async ({ page }) => {
  const names = ["Nippon Life India Trustee Ltd-A/C Nippon India Small Cap Fund", "Nippon Life India Trustee Ltd-A/C Nippon India Multi Cap Fund"];
  await page.route((u) => u.href.startsWith(API) && u.pathname.startsWith("/invest/holders"), async (r) => {
    const res = await r.fetch(), body = await res.json();
    if (Array.isArray(body.popular)) body.popular = names.map((label, i) => ({ ...body.popular[0], label, companies: 315 - i }));
    await r.fulfill({ response: res, json: body });
  });
  const errors = await open(page, "/invest/holders");
  const rows = page.getByTestId("holder-popular").locator("li > button:first-of-type");
  await expect(rows).toHaveCount(2);
  for (const [i, name] of names.entries()) {
    const label = rows.nth(i).locator("span").first();
    await expect(label).toHaveText(name);
    expect(await label.evaluate((e) => e.scrollWidth <= e.clientWidth + 1 && getComputedStyle(e).whiteSpace !== "nowrap"), name).toBe(true);
  }
  await fits(page);
  expect(errors).toEqual([]);
});

test("a holder's companies: the filters act on the picture and the table, a stake typed by hand too", async ({ page }) => {
  await more(page);
  const errors = await open(page, "/invest/holders?q=kacholia");
  await expect.poll(() => drawn(page)).toHaveLength(6);      // one row: every stake is on it
  // (changed on purpose, the redesign, picture 97, 30 Dec 2026: the page opens on one row; with the year up, the ones without that figure are left out and counted)
  await page.getByRole("combobox", { name: "Up", exact: true }).selectOption({ label: "Share, 1 year" });
  await expect.poll(() => drawn(page)).toEqual(["AXISBANK", "ITC", "RELIANCE", "TITAN"]);
  await expect(page.locator("#holder")).toContainText("4 of 6 drawn");
  await page.getByRole("combobox", { name: "Change", exact: true }).selectOption({ label: "New above 1%" });
  await expect(page.getByTestId("holder-count")).toContainText("1 shown");
  await page.getByTestId("filter-chips").getByRole("button", { name: "Clear", exact: true }).click();
  await page.getByRole("combobox", { name: "Stake", exact: true }).selectOption({ label: "Custom…" });
  await page.getByRole("textbox", { name: "Stake, from" }).fill("2"); await page.getByRole("textbox", { name: "Stake, to" }).fill("6"); await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/stake=c/);
  const table = (await openRow(page, "companies")).getByRole("table", { name: "Companies where the holder is named" });
  await expect(table.locator("tbody tr")).toHaveCount(3);                          // XPROINDIA 3.91, ITC 2.1, TITAN 5.3
  await expect(table.locator("tbody tr[data-company=TITAN]")).toContainText("₹1,000 cr");
  await page.getByTestId("filter-chips").getByRole("button", { name: "Clear", exact: true }).click();
  await page.getByRole("combobox", { name: "Up", exact: true }).selectOption({ label: "Change in the stake" });
  await expect.poll(async () => (await drawn(page)).length).toBe(6);
  // the names most companies name stay beside a search too, a tab away
  await expect((await openRow(page, "popular")).getByRole("button", { name: /Ashish Kacholia/ })).toBeVisible();
  await fits(page);
  expect(errors).toEqual([]);
});

test("the US tab: filings by month, who files most, and a press on a holder shows its stakes", async ({ page }) => {
  const errors = await open(page, "/invest/holders?region=US", "admin", /^US holders above 5%/);
  await expect(page.getByTestId("us-holders-picture")).toBeVisible();
  const side = page.getByTestId("us-holders-side"), first = side.getByRole("button").first(), name = (await first.innerText()).split("\n")[0].trim();
  await first.click();
  await expect(page).toHaveURL(/holder=/);
  await expect(page.getByTestId("us-holders-count")).toContainText(`by holders named like “${name}”`);
  await expect(page.getByRole("heading", { name: "Its largest stakes" })).toBeVisible();
  await expect(side).toContainText("%");
  await page.getByTestId("filter-chips").getByRole("button", { name: "Clear", exact: true }).click();
  await expect(page).not.toHaveURL(/holder=/);
  await fits(page);
  expect(errors).toEqual([]);
});

test("a Free account: one plan note and what the page holds, no filter or list; one US company stays open to it", async ({ page }) => {
  await open(page, "/invest/holders", "free");
  await expect(page.locator(".plan-note")).toHaveCount(1);
  await expect(page.getByTestId("locked-preview")).toBeVisible();
  await expect(page.getByTestId("filter-bar")).toHaveCount(0);
  await page.goto("/invest/holders?region=US");
  await expect(page.locator(".plan-note")).toHaveCount(1);
  await page.goto("/invest/holders?region=US&symbol=MSFT");
  await expect(page.getByTestId("us-holders-count")).toContainText("for MSFT");
  await expect(page.getByTestId("behind")).toBeVisible();
});

test("the line under a short title keeps its own row, however wide the page", async ({ page }) => {
  await open(page, "/invest/holders");
  await expect(page.locator(".calm-head .k-lede")).toBeVisible();
  for (const width of [390, 1080, 1280, 1440, 1720, 1920]) {
    await page.setViewportSize({ width, height: 900 });
    const [h1, lede] = await page.evaluate(() => [".calm-head .k-h1", ".calm-head .k-lede"].map((q) => { const r = document.querySelector(q)!.getBoundingClientRect(); return { top: r.top, bottom: r.bottom }; }));
    expect(lede.top, `at ${width}`).toBeGreaterThanOrEqual(h1.bottom);
  }
});
