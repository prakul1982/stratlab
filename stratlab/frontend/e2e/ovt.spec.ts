import { expect, test, type Page } from "@playwright/test";
import { API, open, ownUser, sessionAs } from "./pages-kit";

// Lane T (31 Dec 2026): what a fresh tester found by using every feature of the redesigned site, one test a fault, on a phone and a computer.
const heads = (token: string) => ({ Authorization: `Bearer ${token}` });
/** Every answer of the API that says "you asked for something you can't have", while the page is used. */
const refused = (page: Page) => { const out: string[] = []; page.on("response", (r) => { if (r.url().startsWith(API) && r.status() >= 400) out.push(`${r.status()} ${r.url().slice(API.length)}`); }); return out; };

test("Trade home: a list of notebooks that couldn't be read is not 'no notebooks', and Try again reads it", async ({ page }) => {
  let down = true;
  await page.route(`${API}/notebooks`, (r) => (down && r.request().method() === "GET" ? r.fulfill({ status: 500, contentType: "application/json", body: '{"detail":"It didn\'t answer."}' }) : r.fallback()));
  await open(page, "/trade", "Have an idea?");
  const box = page.getByTestId("trade-recent-failed");
  await expect(box).toContainText("Your notebooks couldn't be read");
  await expect(page.getByTestId("trade-start")).toHaveCount(0);
  down = false;
  await box.getByRole("button", { name: "Try again" }).click();
  await expect(box).toHaveCount(0);
});

test("Homes and Settings: what couldn't be read is never said to be empty", async ({ page }) => {
  await page.route((u) => u.origin === new URL(API).origin && /^\/(live\/sessions|trade\/journal\/brief|trade\/events|research\/(results|earnings-calls|corp-actions)|invest\/ipos|holdings|tax|money\/mutual-funds)$/.test(u.pathname),
    (r) => (r.request().method() === "GET" ? r.fulfill({ status: 500, contentType: "application/json", body: '{"detail":"It didn\'t answer."}' }) : r.fallback()));
  await open(page, "/trade", "Have an idea?");
  await expect(page.getByTestId("paper-summary")).toContainText("Couldn't be read just now");
  await expect(page.locator("main")).not.toContainText("No trades yet");
  await page.goto("/invest");
  await expect(page.locator("main")).toContainText("The days ahead couldn't be read just now");
  await page.goto("/settings#accounts");
  const accounts = page.getByRole("region", { name: "What StratLab reads now" });
  await expect(accounts).toContainText("Couldn't be read just now");
  await expect(accounts).not.toContainText("None yet");
});

test("A short idea is asked when to buy back, never when to sell", async ({ page }) => {
  await open(page, "/new", "What trading idea do you want to test?");
  await page.getByRole("textbox", { name: "Describe your trading idea" }).fill("Short NIFTY 50 when the price crosses below the 20-day average, with a 2% trailing stop");
  await page.getByRole("button", { name: "Build my notebook" }).click();
  await page.getByRole("button", { name: "Build with these rules" }).click();
  await expect(page.locator("main")).toContainText("When should it buy back?");
  await expect(page.locator("main")).toContainText("Your idea says when to sell short but not when to buy back");
  await expect(page.locator("main")).not.toContainText("when to buy but not when to sell");
});

test("Earnings calls: 'Every day' opens, now and from the choice kept on this device", async ({ page }) => {
  const errors = await open(page, "/research/earnings-calls?days=every", "Earnings calls and meets");
  await expect(page.locator("main")).toContainText("calls and meetings");
  await page.goto("/research/earnings-calls");
  await expect(page.getByRole("heading", { level: 1, name: "Earnings calls and meets" })).toBeVisible();
  expect(errors).toEqual([]);
});

test("Market events: the kind and the list stay after a refresh, and in the address", async ({ page }) => {
  await open(page, "/trade/events", "Market events");
  const every = page.getByRole("region", { name: "Every event" });
  await every.getByRole("radio", { name: "List", exact: true }).click();
  await every.getByRole("button", { name: "India data", exact: true }).or(every.getByRole("radio", { name: "India data", exact: true })).click();
  await expect(page).toHaveURL(/see=list/);
  await expect(page).toHaveURL(/kind=india/);
  await page.reload();
  await expect(every.getByRole("radio", { name: "List", exact: true })).toHaveAttribute("aria-checked", "true");
  await expect(every).toContainText("India CPI inflation");
  await expect(every).not.toContainText("SENSEX weekly expiry");
});

test("Look up a company: Enter opens the first match of a name typed in words", async ({ page }) => {
  await open(page, "/research", "Look up a company");
  const box = page.locator("main").getByRole("combobox", { name: "Company" }).or(page.locator("main").getByRole("textbox", { name: "Company" })).first();
  await box.fill("hdfc bank");
  await expect(page.getByRole("option", { name: /HDFCBANK|HDFC Bank/i }).first()).toBeVisible();
  await box.press("Enter");
  await expect(page).toHaveURL(/\/research\/IN\/HDFCBANK/);
});

test("Capital gains tax: the year picked is still the year after a refresh", async ({ page }) => {
  await open(page, "/tax-report", "Capital gains tax");
  const year = page.getByLabel("Tax year").first(), other = (await year.locator("option").evaluateAll((a) => a.map((o) => (o as HTMLOptionElement).value))).find((v) => v !== "")!;
  const now = await year.inputValue(), to = other === now ? (await year.locator("option").nth(1).getAttribute("value"))! : other;
  await year.selectOption(to);
  await expect(page).toHaveURL(new RegExp(`fy=${to}`));
  await page.reload();
  await expect(page.getByLabel("Tax year").first()).toHaveValue(to);
});

test("The whole family's total asks for nothing it can't show", async ({ page, request }, info) => {
  const who = ownUser(info, 371, 374), headers = heads(who.access_token);
  const made = await request.post(`${API}/family/members`, { headers, data: { name: "Ravi", relation: "Sibling", consent: true } });
  expect(made.ok(), await made.text()).toBeTruthy();
  const no = refused(page);
  await open(page, "/money/mutual-funds", "Your mutual funds", who);
  await page.getByLabel("Whose figures").selectOption("family");
  await expect(page.locator("main")).toContainText("Pick one person");
  await page.waitForLoadState("networkidle");
  expect(no).toEqual([]);
  await expect(page.getByText("couldn't be loaded")).toHaveCount(0);
});

test("A scan's group of companies changes with its market: nothing is asked for that isn't there", async ({ page }) => {
  await open(page, "/research/scan", "Trend scan");
  const no = refused(page);
  await page.locator("main").getByRole("radio", { name: "US", exact: true }).first().click();
  await expect(page).toHaveURL(/region=US|market=US/i);
  await page.waitForLoadState("networkidle");
  expect(no).toEqual([]);
});

test("A company's buttons stand in one row at desk width", async ({ page }, info) => {
  test.skip(info.project.name.includes("phone"), "one row is the desk's");
  await page.setViewportSize({ width: 1440, height: 900 });
  await open(page, "/research/IN/RELIANCE", "Reliance Industries");
  const tops = await page.locator(".co-title > .inv-actions > *").evaluateAll((a) => a.filter((e) => (e as HTMLElement).offsetHeight > 0).map((e) => { const r = e.getBoundingClientRect(); return Math.round(r.top + r.height / 2); }));
  expect(tops.length).toBeGreaterThan(4);
  expect(Math.max(...tops) - Math.min(...tops)).toBeLessThan(6);
});

test("On a phone a menu opened low on the page ends above the bottom bar", async ({ page }, info) => {
  test.skip(!info.project.name.includes("phone"), "the bar is the phone's");
  await open(page, "/research/screens", "Screener");
  const pick = page.locator("main").getByRole("button", { name: /^Growth Any/ }).first();
  await pick.evaluate((e) => window.scrollTo(0, e.getBoundingClientRect().top + window.scrollY - window.innerHeight + 130));
  await pick.click();
  const ends = () => page.evaluate(() => { const bar = [...document.querySelectorAll("nav")].map((n) => n.getBoundingClientRect()).find((r) => r.height > 30 && r.bottom >= innerHeight - 2 && r.width > innerWidth * 0.8);
    const pop = [...document.querySelectorAll<HTMLElement>(".k-pop, .more-pop, [role=dialog]")].filter((e) => e.offsetHeight > 0).pop(); return bar && pop ? Math.round(bar.top - pop.getBoundingClientRect().bottom) : null; });
  const gap = await ends();
  if (gap != null) await expect.poll(ends).toBeGreaterThanOrEqual(-1);
});

test("The forward test keeps where the alerts come from", async ({ page }) => {
  await open(page, "/trade/signals", "Forward test", sessionAs("load-2", "u-load-2", "load2@example.com"));
  await page.getByRole("radio", { name: "Chartink", exact: true }).click();
  await page.reload();
  await expect(page.getByRole("radio", { name: "Chartink", exact: true })).toHaveAttribute("aria-checked", "true", { timeout: 15_000 });
});
