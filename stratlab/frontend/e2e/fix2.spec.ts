import { expect, test, type Page } from "@playwright/test";

// FIX-2 (29 Oct 2026): the findings of the live review LIVE-2 and the owner's items, in the browser, on desktop and phone.
// The fake world stores its newest Market Brief of each market (tests/visual_server.py), built from its own closes.
const SHOTS = process.env.E2E_SHOTS;

function sessionFor(n: number) {
  return { access_token: `load-${n}`, token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400, refresh_token: "r",
    user: { id: `u-load-${n}`, aud: "authenticated", email: `load${n}@example.com`, role: "authenticated", app_metadata: {}, user_metadata: {} } };
}

async function open(page: Page, path: string, ready: string, n: number) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, sessionFor(n));
  await page.goto(path);
  const welcome = page.getByRole("dialog", { name: "What brings you here?" });
  const answered = await welcome.waitFor({ timeout: 4000 }).then(async () => {
    await welcome.getByRole("button", { name: /^All of it/ }).click();
    await expect(welcome).toHaveCount(0);
    return true;
  }).catch(() => false);
  if (answered) await page.goto(path);
  await expect(page.getByText(ready, { exact: false }).filter({ visible: true }).first()).toBeVisible({ timeout: 30_000 });
  await page.waitForTimeout(300);
  return errors;
}

async function sane(page: Page, errors: string[]) {
  expect(errors, "uncaught errors in the page").toEqual([]);
  const { scroll, width } = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, width: window.innerWidth }));
  expect(scroll, "the page scrolls sideways").toBeLessThanOrEqual(width + 1);
}

test("O5, O6: a brief's sections are figures and tables, and the PDF button downloads the brief", async ({ page }, info) => {
  const phone = info.project.name === "phone";
  // (updated on purpose, site76 LIVE14A: the page's heading is "Today's brief", as its menu item and tab say; ready on its own line)
  const errors = await open(page, "/news?tab=IN", "After each market close", phone ? 283 : 282);
  // the daily issue, opened by name: on a Saturday the newest issue is the weekly one, whose index table has "Week %" in place of
  // the day's change and the 52-week high (it failed every weekend while the test read whichever issue came first)
  // (changed on purpose, Release 241: the past briefs are tiles, and the brief's tables are under its picture)
  await page.getByRole("button", { name: /Market Brief India/ }).filter({ hasNotText: " to " })      /* (30 Dec 2026: a weekly brief's tile says "21 Dec to 24 Dec") */.first().click();
  const pane = page.locator(".news-issue");
  await expect(pane).toContainText("Market brief, India", { timeout: 30_000 });
  // the indices are tiles with figures, not a bullet list, and their download is the table with a header row
  // (changed on purpose, 30 Dec 2026: a table the brief's top box draws whole is not a second list at the foot; its download stands on that box)
  const indices = page.getByTestId("brief-indices");
  await expect(indices).toBeVisible();
  const tiles = await indices.locator(".kb-tile").allInnerTexts();
  expect(tiles.length, "an index a tile").toBeGreaterThan(1);
  for (const t of tiles) { expect(t).toMatch(/[\d,]+\.\d\d/); expect(t, "the day's change with its sign").toMatch(/[+−]\d+\.\d\d%|0\.00%/); }
  const [table] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "CSV: Indices" }).click()]);
  const { readFileSync: read } = await import("node:fs");
  const lines = read((await table.path())!, "utf8").replace(/^\uFEFF/, "").trim().split(/\r?\n/);
  expect(lines[0].replace(/"/g, "")).toBe("Index,Close,Day %,52-week high");
  expect(lines.length - 1, "every index drawn is in the file").toBe(tiles.length);
  await expect(pane.locator("ul.news-items li")).toHaveCount(0);                                   // no bullet-list section in a market brief
  await expect(pane).not.toContainText("(ST S2)");
  // the PDF: a file is downloaded
  const [download] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Download PDF" }).click()]);
  expect(download.suggestedFilename()).toMatch(/\.pdf$/);
  const path = await download.path();
  const { statSync, readFileSync } = await import("node:fs");
  expect(statSync(path).size).toBeGreaterThan(2000);
  expect(readFileSync(path).subarray(0, 5).toString()).toBe("%PDF-");
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/brief-tables-${info.project.name}.png`, fullPage: true });
  await sane(page, errors);
});
