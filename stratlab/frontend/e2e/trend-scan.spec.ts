import { expect, test, type Page } from "@playwright/test";
import { clearFilters, openRow, typeCustom } from "./calm-kit";
import { API, open, sane, sessionAs, settle, touchable } from "./pages-kit";

// The trend scan (Release 249, page 70): the eight ready-made rules down, a group's companies across, then the alert, the figures, the companies and the rules. The made-up
// world's daily run has read its companies (backend/tests/visual_server.py). Each project has users of its own.
const as = (n: number) => sessionAs(`load-${n}`, `u-load-${n}`, `load${n}@example.com`);
const listed = (page: Page) => page.locator("tr[data-scan-stock]");

test("Trend scan: every rule in one picture, its filters, its ways of drawing, and a company's page from a mark", async ({ page }, info) => {
  const phone = info.project.name === "phone";
  const errors = await open(page, "/research/scan?region=IN&set=nifty50", "Rules down, companies across", as(phone ? 292 : 289));
  const grid = page.getByTestId("scan-grid"), all = Number(await grid.getAttribute("data-n"));
  await expect(grid.getByRole("img")).toHaveAttribute("aria-label", new RegExp(`^${all} companies and the rules each meets: Stage 2 \\+ Supertrend \\d+, `));
  await expect(page.getByTestId("scan-any")).toContainText(`Meet a rule${all}of 50 read`);
  await expect(page.getByTestId("scan-n")).toHaveText(String(all));          // (changed on purpose, 30 Dec, the overhaul the owner approved 29 Dec: the companies are a card of their own)
  await expect(page.getByText(/A match is a fact about the chart on 27 Oct/)).toBeVisible();
  // the picture and the list take the same filters
  await page.getByTestId("scan-rule-pick").selectOption("pullback");
  const n = await listed(page).count();
  expect(n).toBeGreaterThan(0); expect(n).toBeLessThan(all);
  await expect(grid).toHaveAttribute("data-n", String(n));
  await expect(page.getByTestId("scan-companies").locator("th", { hasText: "The numbers" })).toBeAttached();
  await clearFilters(page);
  await page.getByLabel("Find a company").fill("bpcl");
  await expect(listed(page)).toHaveCount(1);
  await clearFilters(page);
  await typeCustom(page, "scan-held", "3", "5");
  await expect(page).toHaveURL(/held=c%3A3\.\.5/);
  await expect.poll(() => grid.count().then((c) => (c ? grid.getAttribute("data-n").then(Number) : 0))).toBeLessThan(all);
  await clearFilters(page);
  // drawn another way
  await page.getByLabel("Show", { exact: true }).selectOption("all");
  await expect(grid).toHaveAttribute("data-n", "50");
  await expect(grid).toContainText("50 companies, one mark each");
  await page.getByLabel("Colour by", { exact: true }).selectOption("when");
  await expect(page.getByTestId("scan-picture")).toContainText("Matched on the latest close");
  await page.getByLabel("Show", { exact: true }).selectOption("two");
  const two = Number(await page.getByTestId("scan-two").innerText().then((t) => t.match(/\d+/)?.[0]));
  await expect(grid).toHaveAttribute("data-n", String(two));
  // a rule's words, and its button; how the figures are made
  await page.getByLabel("Show", { exact: true }).selectOption("hit");
  // (changed on purpose, the redesign, picture 96, 30 Dec 2026: the eight rules are a box, opened by a press)
  await (await openRow(page, "scan-rules")).getByRole("button", { name: "RSI oversold bounce" }).click();
  await expect(page).toHaveURL(/scan=rsi_bounce/);
  await expect(page.getByTestId("scan-rule")).toContainText("crossed back above 30");
  expect(await (await openRow(page, "scan-made")).innerText()).toContain("nothing here is investment advice");
  if (phone) await touchable(page);
  await settle(page);
  await sane(page, errors);
  // a mark says whose it is; a press opens the company (on a phone, the second one)
  await clearFilters(page);
  const mark = grid.locator("g[data-id=BPCL]");
  await mark.scrollIntoViewIfNeeded();
  if (phone) { await mark.tap(); await expect(grid.getByRole("status")).toContainText("(BPCL)"); await mark.tap(); }
  else { await mark.hover(); await expect(grid.getByRole("status")).toContainText("(BPCL)"); await mark.click(); }
  await expect(page).toHaveURL(/\/research\/IN\/BPCL/);
});

test("Trend scan: the charts read now, and the watchlist's alert on a rule, kept", async ({ page, request }, info) => {
  const n = info.project.name === "phone" ? 292 : 289, me = { Authorization: `Bearer load-${n}` };
  for (const rule of ["st_s2", "golden_cross"]) await request.put(`${API}/research/scan/alerts`, { headers: me, data: { on: false, rule } });
  const errors = await open(page, "/research/scan?region=US&set=us_mega", "Rules down, companies across", as(n));
  const asked = page.waitForResponse((r) => /\/research\/scan\/grid\?.*now=true/.test(r.url()));
  await page.getByRole("button", { name: "Scan now" }).click();
  expect((await asked).status()).toBe(200);
  await expect(page.getByTestId("scan-any")).toContainText("of 20 read");
  await page.getByTestId("scan-group").selectOption("sp500");
  await expect(page.getByRole("button", { name: "Scan now" }), "read once a day").toBeDisabled();
  await page.getByTestId("scan-alert-rule").selectOption("golden_cross");
  await page.getByTestId("scan-alert").click();
  await expect(page.getByTestId("scan-alert")).toHaveText("Turn off");
  await expect(page.getByTestId("scan-alert-rule").locator("option:checked")).toHaveText("Golden cross (50/200) (on)");
  expect((await (await request.get(`${API}/research/scan/sets?region=US`, { headers: me })).json()).alert_rules).toEqual(["golden_cross"]);
  await page.getByTestId("scan-alert").click();
  await expect(page.getByTestId("scan-alert")).toHaveText("Turn on");
  await sane(page, errors);
});

test("Trend scan: an empty watchlist opens on a group with companies, and Free sees the rules and one lock", async ({ page }, info) => {
  const errors = await open(page, "/research/scan?region=IN&set=watchlist", "Your India watchlist is empty", as(info.project.name === "phone" ? 328 : 325));
  await expect(page.getByTestId("scan-grid")).toBeVisible();
  await expect(page.getByTestId("scan-group").locator("option:checked")).not.toContainText("Your watchlist");
  await sane(page, errors);
  const free = await page.context().browser()!.newContext({ baseURL: info.project.use.baseURL, viewport: page.viewportSize() });
  const p2 = await free.newPage(), e2 = await open(p2, "/research/scan", "The eight rules", as(info.project.name === "phone" ? 327 : 324));
  await expect(p2.locator("main .plan-note")).toHaveCount(1);
  await expect(p2.getByTestId("scan-rules").locator("tr[data-rule]")).toHaveCount(8);
  await expect(p2.getByTestId("scan-grid")).toHaveCount(0);
  await sane(p2, e2);
  await free.close();
});

test("Trend scan: a reader's own kept scan takes an alert as the ready-made rules do, and the Alerts page names it", async ({ page, request }, info) => {
  const n = info.project.name === "phone" ? 292 : 289, me = { Authorization: `Bearer load-${n}` };
  for (const x of (await (await request.get(`${API}/research/scan/custom`, { headers: me })).json()).items) await request.delete(`${API}/research/scan/custom/${x.id}`, { headers: me });
  const kept = await request.put(`${API}/research/scan/custom`, { headers: me, data: { name: "Over its 50-day line", region: "IN",
    rules: [{ l: { t: "price" }, op: "gt", r: { t: "sma", p: 50 } }] } });
  expect(kept.status(), await kept.text()).toBe(200);
  const id = (await kept.json()).items[0].id;
  const errors = await open(page, "/research/scan?region=IN&set=nifty50", "Rules down, companies across", as(n));
  await page.getByTestId("scan-alert-rule").selectOption(id);
  await page.getByTestId("scan-alert").click();
  await expect(page.getByTestId("scan-alert")).toHaveText("Turn off");
  await expect(page.getByTestId("scan-alert-rule").locator("option:checked")).toHaveText("Over its 50-day line, your own (on)");
  await page.goto("/alerts");
  await expect(page.getByTestId("alerts-scans")).toContainText("1 trend scan alert is on");
  await expect(page.getByTestId("alerts-scans")).toContainText("Over its 50-day line");
  await expect(page.locator("main")).not.toContainText("No alerts on");
  await sane(page, errors);
  // a scan that is deleted takes its alert with it
  await request.delete(`${API}/research/scan/custom/${id}`, { headers: me });
  expect((await (await request.get(`${API}/research/scan/sets?region=IN`, { headers: me })).json()).alert_rules).toEqual([]);
});
