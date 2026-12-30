import { expect, test, type Page } from "@playwright/test";
import { openRow } from "./calm-kit";

// web246, page 46: under a theme's card every company it counts stands in its part's row, with filters over the picture and its table and the view saved with the theme.
// What the page had below its card is still there, below this.
const API = process.env.E2E_API!, THEME = "/research/themes?region=IN&q=" + encodeURIComponent("India steel and mining");

async function open(page: Page, path: string, who = "admin") {
  const errors: string[] = [], id = who === "admin" ? "u-admin" : `u-${who}`;
  page.on("pageerror", (e) => errors.push(e.message));
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.route("**/*", (r) => { const h = new URL(r.request().url()).hostname; return h === "127.0.0.1" || h === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" }); });
  await page.route(`${API}/me`, async (r) => { const res = await r.fetch(); await r.fulfill({ response: res, json: { ...(await res.json()), established: true } }); });
  await page.addInitScript(([t, u]) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify({ access_token: t, token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 8640000, refresh_token: "r",
    user: { id: u, aud: "authenticated", email: "reader@example.com", role: "authenticated", app_metadata: {}, user_metadata: {} } })); localStorage.setItem("stratlab.tour.v1", "1"); }, [`${who}-token`, id]);
  await page.goto(path);
  await expect(page.getByTestId("theme-parts")).toBeVisible({ timeout: 60_000 });
  return errors;
}
const names = (page: Page) => page.getByTestId("theme-parts-spread").locator("svg > g[data-id]").evaluateAll((gs) => gs.map((g) => g.getAttribute("data-id")).sort());

test("every company stands in its part's row; the filters act on the picture and on its table; what was below the card is below this", async ({ page }) => {
  test.setTimeout(120_000);
  const errors = await open(page, THEME), box = page.getByTestId("theme-parts");
  await expect(page.getByTestId("theme-companies").getByRole("heading", { level: 2, name: "Part by part" })).toBeVisible();          // (changed on purpose, 30 Dec 2026, the Theme page as approved: the page's title names the theme)
  // every company the theme counts is drawn (Vedanta only while the fake world has its figures: another spec's split takes them away for a while)
  const all = await names(page);
  expect(all.filter((x) => x !== "VEDL")).toEqual(["COALINDIA", "JSWSTEEL", "NTPC", "SAIL", "TATASTEEL"]);
  await expect(page.getByTestId("theme-companies")).toContainText(`${all.length} companies, figures for the year to Mar 2026`);
  for (const part of ["Coal and metal mining", "Steel making", "Power generation"]) await expect(box.getByTestId("theme-parts-spread").getByText(part, { exact: true })).toBeVisible();
  // a filter, then one of the reader's own
  await box.getByRole("combobox", { name: "Part", exact: true }).selectOption({ label: "Steel making" });
  expect(await names(page)).toEqual(["JSWSTEEL", "SAIL", "TATASTEEL"]);
  await expect(page.getByTestId("theme-companies")).toContainText(`3 of ${all.length} companies`);
  await box.getByRole("combobox", { name: "Company size" }).selectOption({ label: "Custom…" });
  await box.getByRole("textbox", { name: "To" }).fill("210000"); await page.keyboard.press("Enter");
  expect(await names(page)).toEqual(["SAIL", "TATASTEEL"]);
  // the table behind it holds the same companies, with the columns the reader picks
  await openRow(page, "theme-companies");
  const table = box.getByRole("table", { name: "The theme's companies and their figures" });
  await expect(table.locator("tbody tr")).toHaveCount(2);
  await expect(table.locator("tbody tr").first()).toContainText("Tata Steel");
  await expect(page.getByTestId("theme-companies").getByRole("button", { name: /^Download CSV: The theme's companies/ })).toBeVisible();
  await box.getByRole("button", { name: "Clear filters" }).or(box.getByRole("button", { name: /^(Reset|Clear)$/ })).first().click();
  expect((await names(page)).length).toBe(all.length);
  // how they are drawn
  await box.getByRole("combobox", { name: "Place by" }).selectOption({ label: "P/E" });
  await expect(box.getByRole("heading", { name: "Each company by its P/E" })).toBeVisible();
  await box.getByRole("combobox", { name: "Group by" }).selectOption({ label: "Nothing" });
  await expect(box.getByTestId("theme-parts-spread").getByText("Every company", { exact: true })).toBeVisible();
  // nothing the page had went away
  // (changed on purpose, 30 Dec 2026, the Theme page as approved: each deck section stands in its box)
  await openRow(page, "theme-money"); await expect(page.locator('[id="te-value_chain"]')).toBeVisible();
  await openRow(page, "theme-found");
  for (const id of ["te-cover"]) await expect(page.locator(`[id="${id}"]`)).toBeAttached();
  await expect(page.getByTestId("theme-card")).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(0);
  expect(errors).toEqual([]);
});

test("Save this view keeps the choices with the theme, and its link opens the picture as it was set", async ({ page }) => {
  test.setTimeout(120_000);
  await open(page, `${THEME}&pby=roce&pyear=beat`, "pro");
  const box = page.getByTestId("theme-parts");
  await expect(box.getByRole("heading", { name: "Each company by its ROCE" })).toBeVisible();
  const kept = (await names(page)).join();
  await box.getByRole("button", { name: "Save this view" }).click();
  await expect(box.getByTestId("saved-mark")).toBeVisible();
  await openRow(page, "theme-more");                                                          // (changed on purpose, 30 Dec 2026, the Theme page as approved: the saved themes stand in the box "More themes")
  const link = page.locator("#saved-themes").getByRole("link", { name: /my view|Open/ }).first();
  await expect(link).toHaveAttribute("href", /q=India\+steel\+and\+mining&pyear=beat&pby=roce/);
  await page.goto(await link.getAttribute("href") as string);
  await expect(box.getByRole("heading", { name: "Each company by its ROCE" })).toBeVisible({ timeout: 60_000 });
  expect((await names(page)).join()).toBe(kept);
  // left as it was found
  await page.evaluate(async (api) => { const t = JSON.parse(localStorage.getItem("sb-demo-auth-token")!).access_token, h = { Authorization: `Bearer ${t}` }; for (const x of (await (await fetch(`${api}/me/saved`, { headers: h })).json()).items) if (x.params.view) await fetch(`${api}/me/saved/${x.id}`, { method: "DELETE", headers: h }); }, API);
});

test("a Free account sees the picture and the table; the list as a file stays the plan's", async ({ page }) => {
  await open(page, THEME, "free");
  const box = page.getByTestId("theme-parts");
  await expect(box.getByTestId("theme-parts-spread")).toBeVisible();
  await expect(await openRow(page, "theme-companies")).toContainText("Every company, with its figures");
  await expect(box.locator("[data-csv]")).toHaveCount(0);
});
