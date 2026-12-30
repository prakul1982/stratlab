import { expect, test, type Page } from "@playwright/test";
import { openRow } from "./calm-kit";

// A company's full analysis as the owner approved it (30 Dec 2026): its years, one measure in a box of its own colour, the statements as tabs, what the filings show, and everything else in one row of boxes.
const API = process.env.E2E_API!;
async function open(page: Page, path: string) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.route("**/*", (r) => { const h = new URL(r.request().url()).hostname; return h === "127.0.0.1" || h === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" }); });
  await page.route(`${API}/me`, async (r) => { const res = await r.fetch().catch(() => null); if (res) await r.fulfill({ response: res, json: { ...(await res.json()), established: true } }); });
  await page.addInitScript(() => { localStorage.setItem("sb-demo-auth-token", JSON.stringify({ access_token: "admin-token", token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 8640000, refresh_token: "r",
    user: { id: "u-admin", aud: "authenticated", email: "reader@example.com", role: "authenticated", app_metadata: {}, user_metadata: {} } })); localStorage.setItem("stratlab.tour.v1", "1"); });
  await page.goto(path);
  await expect(page.locator("#co-years")).toBeVisible({ timeout: 45_000 });
  return errors;
}
const get = (page: Page, path: string) => page.evaluate(async ([a, p]) => (await fetch(a + p, { headers: { Authorization: "Bearer admin-token" } })).json(), [API, path] as const);
const sideways = (page: Page) => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);


test("the statements are tabs, and each one's figures are the server's", async ({ page }) => {
  test.setTimeout(150_000);
  const errors = await open(page, "/research/IN/TATASTEEL?view=analysis"), card = page.locator("#co-statements"), st = await get(page, "/research/company/IN/TATASTEEL/statements");
  for (const s of [...st.sections, { key: "quarters", title: "Quarters", rows: st.quarters.rows }]) {
    const name = s.key === "pl" ? "Profit and loss" : s.title;
    await card.getByRole("tab", { name }).click();
    const table = card.getByRole("table", { name: new RegExp(name) });
    await expect(table.locator("tbody tr")).toHaveCount(s.rows.length);
    const last = await table.locator("tbody tr td:last-child").allInnerTexts();
    s.rows.forEach((r: { label: string; values: (number | null)[] }, i: number) => { const v = r.values[r.values.length - 1]; if (v == null) expect(last[i], r.label).toMatch(/^[–-]?$/); else expect(Math.abs(Number(last[i].replace(/[^\d.]/g, "")) - Math.abs(v)), r.label).toBeLessThan(0.51); });
  }
  await card.getByRole("tab", { name: "Profit and loss" }).click();
  // on a phone every year the label names is in view, none of them under the row names
  const cut = await card.locator(".ct-statement .k-tbl-wrap").evaluate((w) => w.scrollWidth - w.clientWidth);
  if (await card.getByTestId("ct-window").isVisible()) expect(cut).toBeLessThanOrEqual(1);
  await expect(card.getByRole("button", { name: "Excel" })).toBeVisible();
  expect(await sideways(page)).toBeLessThanOrEqual(0);
  expect(errors).toEqual([]);
});

test("every section of the deck stands in a box, one open at a time, and none is left out", async ({ page }) => {
  test.setTimeout(240_000);
  const errors = await open(page, "/research/IN/TATASTEEL?view=analysis");
  await expect(page.getByTestId("te-section-findings")).toBeVisible({ timeout: 90_000 });
  const web = await get(page, "/research/deep/TATASTEEL/web");   // once the deck is there: the first answer can say it is being made
  const boxes = page.getByTestId("company-web").locator(".kb-box"), n = await boxes.count(), seen = new Set<string>(["findings"]);
  expect(n).toBeGreaterThan(8);
  for (let i = 0; i < n; i++) {
    await boxes.nth(i).click();
    await expect(boxes.nth(i)).toHaveAttribute("aria-expanded", "true");
    expect(await page.locator('.kb-box[aria-expanded="true"]').count()).toBe(1);
    await expect(page.locator(".kb-panel [data-pending]")).toHaveCount(0, { timeout: 30_000 });
    for (const id of await page.locator('.kb-panel [data-testid^="te-section-"]').evaluateAll((els) => els.map((e) => e.getAttribute("data-testid")!.slice(11)))) seen.add(id);
    expect(await sideways(page), await boxes.nth(i).innerText()).toBeLessThanOrEqual(0);
  }
  await page.getByRole("button", { name: "How these figures are made" }).click();
  await expect(page.getByTestId("te-section-method")).toBeVisible({ timeout: 30_000 });
  await expect(page.locator(".behind-foot [data-pending]")).toHaveCount(0, { timeout: 30_000 });
  await expect(page.getByTestId("te-section-appendix")).toBeAttached({ timeout: 30_000 });
  for (const id of await page.locator('.behind-foot [data-testid^="te-section-"]').evaluateAll((els) => els.map((e) => e.getAttribute("data-testid")!.slice(11)))) seen.add(id);
  expect(web.docspec_web.sections.map((s: { id: string }) => s.id).filter((id: string) => !seen.has(id))).toEqual([]);
  await expect(page.getByTestId("company-v2-omitted")).toContainText("Not shown for this company");
  expect(errors).toEqual([]);
});

test("a link to a section opens its box and goes there; figure tiles stand side by side", async ({ page }, info) => {
  test.setTimeout(120_000);
  const errors = await open(page, "/research/IN/TATASTEEL?view=analysis#te-financials"), part = page.getByTestId("te-section-financials");
  await expect(part).toBeInViewport({ timeout: 60_000 });
  await expect(page.locator('[data-row="co-growth"]')).toHaveAttribute("aria-expanded", "true");
  const tops = await part.locator(".te-tile").evaluateAll((els) => els.map((e) => Math.round(e.getBoundingClientRect().top)));
  expect(tops.length).toBeGreaterThan(1);
  if (info.project.name !== "phone") expect(new Set(tops).size, "one row of tiles").toBe(1);
  expect(errors).toEqual([]);
});

test("what is read from its documents: the checks, and a promise with no period says so", async ({ page }) => {
  test.setTimeout(120_000);
  const errors = await open(page, "/research/IN/RELIANCE?view=analysis"), deep = await get(page, "/research/deep/RELIANCE");
  const checks = await openRow(page, "co-checks").catch(() => null);
  await expect(page.getByTestId("check-counts")).toBeVisible({ timeout: 45_000 }); expect(checks).not.toBeUndefined();
  await expect(page.locator(".checklist tbody tr")).toHaveCount(deep.checklist.checks.length);
  await page.locator('[data-row="co-promises"]').click();
  const table = page.getByRole("table", { name: /Management targets/ });
  await expect(table.locator("tbody tr")).toHaveCount(deep.card.rows.length);
  const open_ = deep.card.rows.filter((r: { period: string | null }) => !r.period).length;
  expect(open_, "the test world has a promise with no period").toBeGreaterThan(0);
  await expect(table.getByText("No period named")).toHaveCount(open_);
  expect(errors).toEqual([]);
});

test("a company whose deck is not made yet keeps its figures, checks and documents, and says why", async ({ page }) => {
  test.setTimeout(120_000);
  await page.route(/\/research\/deep\/TATASTEEL\/web/, (r) => r.fulfill({ status: 200, contentType: "application/json", headers: { "access-control-allow-origin": "*" }, body: JSON.stringify({ engine_mode: "v2", engine_web_fallback: "figures_not_stored", message: "The figures aren't stored yet, so there is no deck for it yet." }) }));
  const errors = await open(page, "/research/IN/TATASTEEL?view=analysis");
  await expect(page.getByTestId("company-web-none")).toBeVisible({ timeout: 45_000 });
  for (const id of ["co-checks", "co-growth", "co-peers", "co-holding-history", "co-promises", "co-cash"]) await expect(page.locator(`[data-row="${id}"]`), id).toBeVisible({ timeout: 45_000 });
  await page.locator('[data-row="co-cash"]').click();
  await expect(page.getByRole("table", { name: "Capex and cash by year" })).toBeVisible();
  expect(errors).toEqual([]);
});

// (30 Dec 2026: Orion was in one of these states before the new page and in another after it, so the parts check saw words and parts "go")
test("a company whose deck isn't there yet says so in words, and its own growth and cash stand in their place once none is coming", async ({ page }) => {
  test.setTimeout(200_000);
  let answer: object = { engine_mode: "v2", preparing: true, retry_after: 1 };
  await page.route(/\/research\/deep\/ORIONPOLY\/web/, (r) => r.fulfill({ json: answer, headers: { "access-control-allow-origin": "*" } }));
  const errors = await open(page, "/research/IN/ORIONPOLY?view=analysis&open=all"), main = page.locator("main");
  await expect(main.getByText("Preparing Orion Polymers Ltd's full analysis from its filings").first()).toBeVisible({ timeout: 45_000 });
  await expect(page.getByTestId("company-web-none")).toContainText("full analysis is still being prepared from its filings, longer than it usually takes. This page asks again on its own", { timeout: 90_000 });   // past its first dozen asks
  for (const [why, words] of [["figures_not_stored", "figures aren't stored yet, so there is no full analysis of it yet. Company slides, near the top of this page, starts reading them"], ["gates", "full analysis is held back"]]) {
    answer = { engine_mode: "v2", engine_web_fallback: why };
    await page.reload();
    await expect(page.getByTestId("company-web-none")).toContainText(words, { timeout: 45_000 });
    for (const name of ["Growth and margins", "Capex and cash", "Financial statements"]) await expect(main.getByText(name, { exact: true }).filter({ visible: true }).first(), name).toBeVisible({ timeout: 30_000 });
  }
  expect(await sideways(page)).toBeLessThanOrEqual(0);
  expect(errors).toEqual([]);
});
