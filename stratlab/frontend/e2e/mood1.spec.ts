import { expect, test, type Page } from "@playwright/test";
import { typeCustom } from "./calm-kit";

// MOOD-1 (owner, 29 Oct): the Market pulse's mood as tables for both markets, in the fake world (backend/tests/visual_server.py):
// a headline with a few lines whose figures are the tables', the sector count said once, the cards' levels not said again, every
// block of figures a table with a header row (a card per row on a phone), no sideways scroll.

const session = { access_token: "admin-token", token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400,
  refresh_token: "r", user: { id: "u-admin", aud: "authenticated", email: "owner@example.com", role: "authenticated", app_metadata: {}, user_metadata: {} } };

async function open(page: Page, path: string) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, session);
  await page.goto(path);
  const ask = page.getByText("What brings you here?");
  await ask.waitFor({ timeout: 4000 }).then(() => page.getByRole("dialog").getByRole("button", { name: /All of it/ }).first().click()).catch(() => undefined);
  await expect(page.getByTestId("pulse-mood-card")).toBeVisible({ timeout: 60_000 });          // (Release 241: a closed row until asked for; every link here opens the rows it reads)
  return errors;
}

for (const region of ["IN", "US"] as const) {
  test(`the ${region} pulse: a headline, a few lines, and tables that agree with them`, async ({ page }) => {
    const errors = await open(page, `/research/pulse?region=${region}&open=mood,read,levels,breadth,sectors,movers,flows,risk,world`);
    const main = page.locator("main");
    // the mood: one headline and three to five lines
    const headline = (await page.getByTestId("pulse-mood").innerText()).trim();
    const lines = await page.getByTestId("pulse-mood-lines").locator("li").allInnerTexts();
    expect(headline.length).toBeGreaterThan(10);
    expect(lines.length).toBeGreaterThanOrEqual(3);
    expect(lines.length).toBeLessThanOrEqual(5);
    // the sector count is said once, from the table's own rows: the headline, the line and the table agree
    const sectors = page.getByTestId("pulse-sectors");
    const count = (await sectors.getByTestId("pulse-sector-count").innerText()).match(/^(\d+) of (\d+) sector indices rose, (\d+) fell/)!;
    const rows = await sectors.locator("tbody tr").count();
    expect(Number(count[2])).toBe(rows);
    expect(headline + " " + lines.join(" ")).toContain(`${count[1]} of ${count[2]} sector indices`);
    // every sector row has its day, week and month and the companies that moved it
    // the day's column is "Today", or the session's day on a page about the last close (LIVE4-007)
    for (const head of ["Sector index", /^(Today|\d{1,2} [A-Z][a-z]{2})$/, "1 week", "1 month", "Moved by"]) await expect(sectors.getByRole("columnheader", { name: head })).toBeVisible();
    // the cards' levels are not said again in the words
    const levels = await page.locator('table[aria-label="Index levels"] tbody tr th').allInnerTexts();
    expect(levels.length).toBeGreaterThanOrEqual(2);
    const first = (await page.locator('table[aria-label="Index levels"] tbody tr').first().locator("td").first().innerText()).replace(/\..*$/, "");
    expect(headline + lines.join(" ")).not.toContain(first);
    // breadth, volatility, other markets and the headlines are tables with a header row
    for (const [id, heads] of [["pulse-breadth", ["Measure", "Change"]], ["pulse-risk", ["Measure", "Level", "Change", "As of"]], ["pulse-global", ["Market", "Move", "Session"]]] as const) {
      const card = page.getByTestId(id);
      await expect(card).toBeVisible();
      for (const h of heads) await expect(card.getByRole("columnheader", { name: h })).toBeVisible();
      expect(await card.locator("tbody tr").count()).toBeGreaterThan(2);
    }
    // changes carry a sign and an arrow, never colour alone
    const delta = sectors.locator(".k-delta").first();
    await expect(delta).toContainText(/[▲▼]/);
    await expect(delta).toContainText(/[+−]\d|0\.00%/);
    // India has the institutions' flows, both FII and DII, five days
    if (region === "IN") {
      const flows = page.getByTestId("pulse-flows");
      await expect(flows.getByRole("columnheader", { name: "FII net" })).toBeVisible();
      await expect(flows.getByRole("columnheader", { name: "DII net" })).toBeVisible();
      expect(await flows.locator("tbody tr").count()).toBeLessThanOrEqual(5);
      await expect(page.getByTestId("pulse-movers").first()).toBeVisible();
      await expect(page.getByTestId("pulse-movers")).toHaveCount(1);            // the NIFTY 50 (the SENSEX waits for its members from BSE)
    }
    // no page-wide sideways scroll, on a phone as on a laptop
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1)).toBe(true);
    await expect(main).not.toContainText(/and \d+ more/);
    expect(errors).toEqual([]);
  });
}

test("the old tiles and run-on lists are gone from the pulse", async ({ page }) => {
  const errors = await open(page, "/research/pulse?region=IN&open=mood,read,sectors,themes,topics,companies");
  await expect(page.locator(".inv-rows, .inv-themes")).toHaveCount(0);
  await expect(page.getByText("Where money is flowing")).toHaveCount(0);
  expect(errors).toEqual([]);
});

// ---------- Market breadth: the controls, the ranges and the one table (MOOD-1, owner 29 Oct) ----------
test("breadth: the group and the range are one compact row; the figures are one table with the 20-day average", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route("**/*", (r) => { const host = new URL(r.request().url()).hostname; return host === "127.0.0.1" || host === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" }); });
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, session);
  await page.goto("/invest/breadth?open=today");          // (changed on purpose, Release 241, owner: a page's tables start closed; the address opens the ones read here)
  const bar = page.getByRole("group", { name: "What to show" });
  await expect(bar).toBeVisible({ timeout: 60_000 });
  await expect(bar.getByLabel("Group of stocks")).toBeVisible();
  await expect(bar.getByLabel("History charts' range")).toBeVisible();
  // one row on a laptop: the two drop-downs share a line (Release 241: the range is a drop-down ending with "Custom…", as every length of time)
  const [a, b] = await Promise.all([bar.getByLabel("Group of stocks").boundingBox(), bar.getByLabel("History charts' range").boundingBox()]);
  if ((page.viewportSize()?.width ?? 0) > 900) expect(Math.abs((a!.y + a!.height / 2) - (b!.y + b!.height / 2))).toBeLessThan(30);
  const today = page.getByTestId("breadth-today");
  await expect(today.getByRole("table")).toBeVisible();
  for (const head of ["Measure", "Change", "20-day average"]) await expect(today.getByRole("columnheader", { name: head })).toBeVisible();
  // no tiles any more, and no alert card between the figures and the charts
  await expect(today.locator(".k-stat")).toHaveCount(0);
  await expect(page.getByRole("region", { name: "Breadth alerts" })).toHaveCount(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1)).toBe(true);
  expect(errors).toEqual([]);
});

for (const group of ["nifty500", "sp500"]) {
  // (changed on purpose, Release 241, owner: the range chips and their "+ Custom" are one drop-down that ends with "Custom…", which takes any two days held; what it does to the charts is the same)
  test(`breadth ${group}: every range redraws both history charts and their tables; Custom applies, is remembered and can be cleared`, async ({ page }) => {
    const errors: string[] = [];
    page.on("pageerror", (e) => errors.push(e.message));
    await page.route("**/*", (r) => { const host = new URL(r.request().url()).hostname; return host === "127.0.0.1" || host === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" }); });
    await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, session);
    await page.goto(`/invest/breadth?group=${group}&open=charts`);
    const range = page.getByTestId("bx-range");
    await expect(range).toBeEnabled({ timeout: 60_000 });
    const frame = (title: string) => page.getByTestId("breadth-charts").locator("section.k-card", { has: page.getByRole("heading", { name: title }) }).first();
    // the first and last day a chart shows, from its Table view (newest day first, so the last row is the first day)
    const dayRange = async (title: string) => {
      const f = frame(title);
      const btn = f.getByRole("button", { name: "Table", exact: true });
      if ((await btn.getAttribute("aria-pressed")) !== "true") await btn.click();
      // (changed on purpose, site87, owner: no paging buttons: every day is in the table, a block sized to the screen, newest first)
      await expect(f.getByRole("navigation", { name: "Pages" })).toHaveCount(0);
      const rows = f.locator("tbody tr");
      const n = await rows.count();
      const at = async (i: number) => (await rows.nth(i).locator("th").innerText()).trim();
      return { day: await at(n - 1), last: await at(0), n };
    };
    const A = "Advance/decline line", B = "Share above averages"   /* (updated on purpose, LIVE9A-016: one-line title) */;
    const steps = (await range.locator("option").allInnerTexts()).map((t) => t.trim()).filter((t) => t !== "Custom…");
    expect(steps.length).toBeGreaterThanOrEqual(2);
    const seen: Record<string, string> = {}, long: Record<string, number> = {};
    for (const step of steps) {
      await range.selectOption({ label: step });
      const a = await dayRange(A), b = await dayRange(B);
      // both charts and both tables start on the same day, which is the range's
      expect(b.day, `${step}: the two charts share their first day`).toBe(a.day);
      seen[step] = a.day; long[step] = a.n;
    }
    // a longer range starts no later than a shorter one, and "Every day held" is the earliest: the steps really cut the history
    expect(new Set(steps.map((s) => seen[s])).size, "each step starts its charts on a different day").toBe(steps.length);
    expect(steps[steps.length - 1]).toBe("Every day held");
    expect(long["Every day held"]).toBe(Math.max(...Object.values(long)));
    // Custom: any two days, both counted; remembered over a reload, and taken off by its chip
    await typeCustom(page, "bx-range", "1 Sep 2026", "30 Sep 2026");
    await expect(page.getByTestId("filter-chips")).toContainText("1 Sep to 30 Sep 2026");
    const custom = await dayRange(A);
    expect(custom.day).toContain("1 Sep"); expect(custom.last).toContain("30 Sep");
    expect(custom.n).toBeGreaterThan(15); expect(custom.n).toBeLessThanOrEqual(22);
    await page.reload();
    await expect(page.getByTestId("filter-chips")).toContainText("1 Sep to 30 Sep 2026", { timeout: 60_000 });
    expect((await dayRange(A)).day).toBe(custom.day);
    await page.getByRole("button", { name: "Remove History charts' range" }).click();
    await expect(page.getByTestId("filter-chips")).toHaveCount(0);
    await range.selectOption({ label: "Every day held" });
    expect((await dayRange(A)).day).toBe(seen["Every day held"]);
    expect(errors).toEqual([]);
  });
}

// ---------- Sector rotation: every sector a row, the counts in the filter chips, sortable, ticks tied to the chart (MOOD-1) ----------
for (const region of ["IN", "US"] as const) {
  test(`rotation ${region}: a table of every one with its quadrant, was-to-now and returns; filter counts add up; ticks drive the chart`, async ({ page }, info) => {
    const errors: string[] = [];
    page.on("pageerror", (e) => errors.push(e.message));
    await page.route("**/*", (r) => { const host = new URL(r.request().url()).hostname; return host === "127.0.0.1" || host === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" }); });
    await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, session);
    await page.goto(`/research/rotation?region=${region}&view=map&open=table`);          // (changed on purpose, Release 241: the page opens on every company by sector; the map is its other view)
    const table = page.getByRole("table", { name: "Where each one stands" });
    await expect(table).toBeVisible({ timeout: 90_000 });
    const total = await table.locator("tbody tr").count();
    expect(total).toBeGreaterThanOrEqual(8);
    for (const head of ["Quadrant", "Strength", "Momentum", "1W", "1M", "3M"]) await expect(table.getByRole("columnheader", { name: new RegExp(head) })).toBeVisible();
    // LIVE4-011: where each one was a trail ago is a line under its quadrant now (a column of its own pushed 3M off the card)
    await expect(table.getByTestId("rot-was").first()).toHaveText(/^(From \w+, |Same as )\d+ (weeks?|days?) ago$/);
    // every one is a row, and the quadrant chips' counts add up to all of them: no "and 7 more"
    const bar = page.getByRole("group", { name: "Show quadrant" });
    const labels = await bar.getByRole("button").allInnerTexts();
    expect(labels[0]).toBe(`All ${total}`);
    const counts = labels.slice(1).map((l) => Number(l.match(/(\d+)$/)![1]));
    expect(counts.reduce((a, b) => a + b, 0)).toBe(total);
    await expect(page.locator("main")).not.toContainText(/and \d+ more/);
    // a quadrant's chip filters the table to exactly its count
    const k = counts.findIndex((n) => n > 0);
    await bar.getByRole("button").nth(k + 1).click();
    await expect(table.locator("tbody tr")).toHaveCount(counts[k]);
    await bar.getByRole("button").first().click();
    await expect(table.locator("tbody tr")).toHaveCount(total);
    // sorting by a column: the header says so, and the figures follow (a phone shows each row as a card, with no header to press)
    if (info.project.name !== "phone") {
    await table.getByRole("button", { name: /^Momentum/ }).click();
    await expect(table.getByRole("columnheader", { name: /^Momentum/ })).toHaveAttribute("aria-sort", "descending");
    const mom = (await table.locator("tbody tr").evaluateAll((rows) => rows.map((r) => parseFloat((r.querySelectorAll("td")[2]?.textContent ?? "").replace("−", "-"))))).filter((v) => !Number.isNaN(v));
    expect(mom).toEqual([...mom].sort((a, b) => b - a));
    }
    // the returns carry an arrow and a sign
    await expect(table.locator(".k-delta").first()).toContainText(/[▲▼]/);
    // the ticks choose what the chart draws: "Show all" draws every one
    // (changed on purpose, Release 241: "Show all" and "Clear the chart" are two choices of the one drop-down "On the chart")
    await page.getByTestId("rot-drawn").selectOption({ label: `All ${total}` });
    await expect(page.getByTestId("rot-count")).toContainText(`All ${total} on the chart`);
    await page.getByTestId("rot-drawn").selectOption({ label: "None" });
    await expect(page.getByText("Nothing is ticked")).toBeVisible();
    await table.locator("tbody").getByRole("checkbox").first().check();
    await expect(page.getByTestId("rot-count")).toContainText(`1 of ${total} on the chart`);
    // the chart (the map) is above the table (owner, 31 Oct), and the page doesn't scroll sideways
    const [t, c] = await Promise.all([table.boundingBox(), page.getByTestId("rot-count").boundingBox()]);
    expect(c!.y).toBeLessThan(t!.y);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1)).toBe(true);
    expect(errors).toEqual([]);
  });
}

// ---------- owner, 5 Nov: "give a select all option", and a loading bar when "What to compare" changes ----------
test("rotation: select all ticks every row the quadrant filter shows, and a new set dims the chart under the loading bar", async ({ page }, info) => {
  const phone = info.project.name === "phone";
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  let slow = false;
  await page.route("**/*", async (r) => {
    const url = new URL(r.request().url());
    if (url.hostname !== "127.0.0.1" && url.hostname !== "localhost") return r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
    if (slow && url.pathname.endsWith("/research/rotation")) await new Promise((ok) => setTimeout(ok, 2500));
    return r.fallback();
  });
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, session);
  await page.goto("/research/rotation?region=IN&view=map&open=table");          // (changed on purpose, Release 241: the page opens on every company by sector; the map is its other view)
  const table = page.getByRole("table", { name: "Where each one stands" });
  await expect(table).toBeVisible({ timeout: 90_000 });
  const total = await table.locator("tbody tr").count();
  // the box: in the first header cell on a desktop, over the cards on a phone
  const all = phone ? page.getByTestId("rot-table").locator(".k-select-all input") : table.locator("thead").getByRole("checkbox");
  await expect(all).toHaveCount(1);
  await all.check();
  await expect(page.getByTestId("rot-count")).toContainText(`All ${total} on the chart`);
  await all.uncheck();
  await expect(page.getByText("Nothing is ticked")).toBeVisible();
  // with a quadrant picked, it ticks that quadrant's rows only, and is mixed while some of them are ticked
  const bar = page.getByRole("group", { name: "Show quadrant" });
  const labels = await bar.getByRole("button").allInnerTexts();
  const counts = labels.slice(1).map((l) => Number(l.match(/(\d+)$/)![1]));
  const k = counts.findIndex((n) => n > 1);
  await bar.getByRole("button").nth(k + 1).click();
  await expect(table.locator("tbody tr")).toHaveCount(counts[k]);
  await all.check();
  await expect(page.getByTestId("rot-count")).toContainText(`${counts[k]} of ${total} on the chart`);
  await table.locator("tbody").getByRole("checkbox").first().uncheck();
  await expect.poll(() => all.evaluate((el) => (el as HTMLInputElement).indeterminate)).toBe(true);
  await bar.getByRole("button").first().click();
  // a new set: the chart dims under the loading bar until its answer comes
  slow = true;
  const pickSet = page.getByLabel("What to compare");
  const other = await pickSet.locator("option").evaluateAll((os, cur) => os.map((o) => (o as HTMLOptionElement).value).find((v) => v !== cur), await pickSet.inputValue());
  await pickSet.selectOption(other!);
  await expect(page.locator(".k-chart-busy").getByRole("status")).toContainText("Comparing each one with the market");
  await expect(page.getByTestId("rot-body")).toHaveClass(/is-stale/);          // (Release 241: the table is a closed row's body now; what dims is the body)
  await expect(page.locator(".k-chart-busy")).toHaveCount(0, { timeout: 30_000 });
  await expect(page.getByTestId("rot-body")).not.toHaveClass(/is-stale/);
  expect(errors).toEqual([]);
});
