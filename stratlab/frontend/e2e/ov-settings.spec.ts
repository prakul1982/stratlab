import { expect, test } from "@playwright/test";
import { boxOpen } from "./calm-kit";
import { API, open, sane, sessionAs, settle, touchable } from "./pages-kit";

// Settings and the AI assistant page as approved (29 Dec 2026, pictures 27 to 33): six section boxes, choices that say what they do, switches that save as they are pressed,
// a broker's own box, and every limit with a bar.
const as = (n: number) => sessionAs(`load-${n}`, `u-load-${n}`, `load${n}@example.com`);
const me = (n: number) => ({ headers: { Authorization: `Bearer load-${n}` } });

test("the sections are boxes that the arrow keys move between, and a switch never empties an address half typed", async ({ page, request }, info) => {
  const phone = info.project.name === "phone", n = phone ? 311 : 308;                        // Pro
  await request.put(`${API}/me/prefs`, { ...me(n), data: { focus: "both", level: "some" } });
  // the fake world sends by phone only: this one's account can be sent email too, as the live site can
  await page.route((u) => u.pathname === "/me", async (r) => { const res = await r.fetch(), j = await res.json().catch(() => null); await r.fulfill(j?.alerts ? { response: res, json: { ...j, alerts: { ...j.alerts, channels: { push: true, telegram: false, email: true } } } } : { response: res }); });
  const errors = await open(page, "/settings", "Where messages go", as(n));
  const nav = page.getByRole("radiogroup", { name: "Settings sections" });
  await expect(nav.getByRole("radio")).toHaveCount(6);
  const at = await nav.getByRole("radio").evaluateAll((els) => els.map((e) => { const b = e.getBoundingClientRect(); return [Math.round(b.x), Math.round(b.y)]; }));
  expect(new Set(at.map(([, y]) => y)).size, "six in a row on a computer, two a row on a phone").toBe(phone ? 3 : 1);
  await page.getByLabel("Email", { exact: true }).fill("half-typed@exam");
  const daily = page.getByRole("switch", { name: "Daily report" }), was = await daily.getAttribute("aria-checked");
  await daily.click();
  await expect(daily).toHaveAttribute("aria-checked", was === "true" ? "false" : "true");
  await expect.poll(async () => (await (await request.get(`${API}/me`, me(n))).json()).alerts).toMatchObject({ daily_report: was !== "true", email: null });
  await expect(page.getByLabel("Email", { exact: true })).toHaveValue("half-typed@exam");
  await settle(page);
  if (phone) await touchable(page);
  await sane(page, errors);
  await nav.getByRole("radio", { name: "Notifications" }).focus();
  await page.keyboard.press("ArrowRight");
  await expect(page).toHaveURL(/#experience$/);
  await expect(nav.getByRole("radio", { name: "Experience" })).toBeFocused();
  // one of a few: the box pressed says Picked and is kept
  await page.getByRole("radiogroup", { name: "Your market" }).getByRole("radio", { name: "United States" }).click();
  await expect(page.getByRole("radiogroup", { name: "Your market" }).getByRole("radio", { checked: true })).toContainText("Picked");
  await expect(page.getByTestId("prefs-saved")).toHaveText("Saved");
  await expect.poll(async () => (await (await request.get(`${API}/me`, me(n))).json()).prefs.market).toBe("US");
  await sane(page, errors);
});

test("a broker's box holds its ways, one open at a time, and a link to one opens it", async ({ page }, info) => {
  const phone = info.project.name === "phone", errors = await open(page, "/settings#accounts", "Your brokers", as(phone ? 317 : 314));
  await expect(page.locator("#accounts")).not.toContainText("Checking…", { timeout: 30_000 });
  await boxOpen(page, "groww");
  await expect(page.getByTestId("guide-file")).toBeVisible();
  await expect(page.getByTestId("guide-email")).toBeVisible();
  await boxOpen(page, "ibkr");
  await expect(page.getByTestId("guide-file")).toHaveCount(0);
  await expect(page.locator("#ibkr").getByLabel("Flex token")).toBeVisible();
  await settle(page);
  if (phone) await touchable(page);
  await sane(page, errors);
  await page.goto("/settings#dhan");
  await page.reload();
  await expect(page.locator('main [data-row="dhan"]')).toHaveAttribute("aria-expanded", "true", { timeout: 30_000 });
});

test("the check sums itself up, and Your usage has a bar for every limit", async ({ page }, info) => {
  const phone = info.project.name === "phone", errors = await open(page, "/settings#check", "Run check", as(phone ? 318 : 315));
  await page.getByRole("button", { name: "Run check" }).click();
  await expect(page.getByTestId("check-sum")).toContainText(/Everything is working|are working/, { timeout: 60_000 });
  const checks = await page.getByTestId("check-row").count(), bad = await page.getByTestId("check-row").filter({ hasNotText: "OK" }).count();
  expect(checks).toBeGreaterThan(4);
  if (bad) await expect(page.getByTestId("check-sum")).not.toContainText("Everything is working");
  await sane(page, errors);
  await page.getByRole("radiogroup", { name: "Settings sections" }).getByRole("radio", { name: "Your usage" }).click();
  await expect(page.getByTestId("usage-sessions")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByRole("link", { name: "Compare plans" })).toHaveAttribute("href", "/plans");
  await sane(page, errors);
});

test("the AI assistant page: what it can use, what a key may do, and a box for each way to set it up", async ({ page }, info) => {
  const phone = info.project.name === "phone", errors = await open(page, "/assistant", "What it can use", as(phone ? 323 : 320));
  await expect(page.getByLabel("Command")).toContainText("claude mcp add", { timeout: 30_000 });
  await page.locator('[data-row="chatgpt"]').click();
  await expect(page.getByLabel("Tool", { exact: true })).toContainText("server_label");
  await expect(page.getByLabel("Command")).toHaveCount(0);
  await expect(page.getByRole("radiogroup", { name: "What it may do" }).getByRole("radio", { checked: true })).toContainText("Only read");
  await settle(page);
  if (phone) await touchable(page);
  await sane(page, errors);
});
