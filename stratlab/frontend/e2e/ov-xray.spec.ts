import { expect, test } from "@playwright/test";
import { openRow } from "./calm-kit";
import { API, open, sane, settle, touchable } from "./pages-kit";
import { giveXray, xrayUser } from "./xray-kit";

// The X-ray under its picture, as approved (29 Dec 2026): the return beside any index picked, what is held and what it is made of, and the whole page as one PDF.
const pct = (v: number) => `${v < 0 ? "−" : ""}${Math.abs(v).toFixed(1)}%`;

test("pick any index: the list, the line and the address follow, and every figure is the server's", async ({ page, request }, info) => {
  const phone = info.project.name === "phone", n = phone ? 17 : 14, u = xrayUser(n);
  await giveXray(request, n);
  const errors = await open(page, "/holdings?tab=xray", "X-ray of your holdings", u.session);
  const bars = page.getByTestId("xray-bars-in").getByRole("listitem");
  await expect(bars).toHaveCount(3, { timeout: 30_000 });      // your money, NIFTY 50, NIFTY 500
  await page.getByTestId("xray-vs").click();
  const pick = page.getByTestId("xray-against");
  await pick.getByLabel("Gold").check();
  await expect(bars).toHaveCount(4, { timeout: 30_000 });
  await pick.getByLabel("Fixed deposit", { exact: true }).check();
  await expect(bars).toHaveCount(5, { timeout: 30_000 });
  await pick.getByLabel("The deposit's rate a year, percent").fill("6.5"); await page.keyboard.press("Enter");
  await expect(page.getByTestId("xray-bars-in")).toContainText("Fixed deposit, 6.5%", { timeout: 30_000 });
  await expect(page).toHaveURL(/xi=nifty50\.nifty500\.gold\.fd\.sp500/);
  const x = await (await request.get(`${API}/holdings/xray?vs=nifty50,nifty500,gold,fd,sp500&fd=6.5`, { headers: u.headers })).json();
  await expect(bars.first()).toContainText(pct(x.xirr.india.xirr * 100));
  for (const i of x.xirr.india.index) if (i.xirr != null) { const row = bars.filter({ hasText: i.key === "fd" ? "Fixed deposit" : i.name }).first(); await expect(row).toContainText(pct(i.xirr * 100)); await expect(row).toContainText(`${Math.abs(i.gap_pp).toFixed(1)} points`); }
  await expect(page.getByTestId("xray-lines").getByRole("img")).toHaveAttribute("aria-label", /Same money in the NIFTY 50: .*Same money in gold: /, { timeout: 30_000 });
  // compared with gold: the picture's own list and its words
  await page.getByLabel("Compare with", { exact: true }).first().selectOption("gold");
  await expect(page.getByTestId("figure-strip")).toContainText("Same money in gold", { timeout: 30_000 });
  await expect(page.getByText("Deepest fall as held", { exact: true }), "each fall says what it covers").toHaveCount(1); await expect(page.getByText("Deepest fall", { exact: true })).toHaveCount(0);
  await settle(page);
  if (phone) await touchable(page);
  await sane(page, errors);
});

test("what is held, what it is made of, the falls, the funds and the cash flows, then one PDF of it all", async ({ page, request }) => {
  // the answer the page itself was given: another test beside this one saves the same account's holdings again (pages-money), so a read before it may be of other holdings
  let x: any; page.on("response", async (r) => { if (r.request().method() === "GET" && r.ok() && new URL(r.url()).pathname === "/holdings/xray") x = await r.json().catch(() => x); });
  const errors = await open(page, "/holdings?tab=xray", "X-ray of your holdings"); await expect.poll(() => !!x, { timeout: 30_000 }).toBe(true);
  const rows = page.getByTestId("xray-largest").getByRole("listitem");
  await expect(rows).toHaveCount(x.concentration.holdings.length, { timeout: 30_000 });
  for (const [i, h] of x.concentration.holdings.slice(0, 5).entries()) await expect(rows.nth(i)).toContainText(pct(h.pct));
  // a press on the bar itself opens the whole mix, with what is held in each
  const sectors = page.getByTestId("x-sectors"), whole = sectors.getByRole("group", { name: "Sectors, every one" });
  await expect(whole).toHaveCount(0);
  await sectors.scrollIntoViewIfNeeded();
  const at = (await sectors.boundingBox())!; await page.mouse.click(at.x + at.width / 2, at.y + 60);
  await expect(whole).toBeVisible();
  for (const s of x.mix.sector) await expect(sectors).toContainText(`${s.pct.toFixed(1)}%`);
  await expect(sectors).toContainText(x.mix.sector[0].holdings[0]);
  if (x.fall.result?.episodes?.length) { await expect(page.getByTestId("xray-falls").getByRole("listitem")).toHaveCount(x.fall.result.episodes.length); await openRow(page, "x-fall-rows"); await expect(page.getByRole("table", { name: "Past falls, the full table" }).locator("tbody tr")).toHaveCount(x.fall.result.episodes.length); }
  if (x.concentration.funds.length) await expect(page.getByTestId("xray-funds")).toContainText("own shares are added to yours");
  const flows = await openRow(page, "x-flows");
  await expect(flows).toContainText("Your yearly return is worked out from these");
  const report = page.getByTestId("xray-report"), got = page.waitForEvent("download"), answer = page.waitForResponse((r) => r.url().includes("/holdings/xray/pdf"));
  await report.getByRole("button", { name: "Download PDF" }).click();
  expect((await got).suggestedFilename()).toMatch(/^stratlab-x-ray-\d{4}-\d\d-\d\d\.pdf$/);
  const r = await answer; expect(r.status()).toBe(200); expect(r.headers()["cache-control"]).toContain("no-store");
  expect((await request.get(`${API}/holdings/xray/pdf`)).status(), "only for the account itself").toBe(401);
  await sane(page, errors);
});
