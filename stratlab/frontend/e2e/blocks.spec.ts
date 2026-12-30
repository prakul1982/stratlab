import { expect, test, type Page } from "@playwright/test";
import { session } from "./pages-kit";

// The shared boxes (Release 253, the owner's approval of 29 Dec), on the kit page: how a box opens, one at a time, at the full width under its row; the marker of a switch; the
// site's own drop-down for a mouse; and nothing cut off or sticking out, in both themes. KIT_SHOTS=<folder> also keeps a picture of each block.
const SHOTS = process.env.KIT_SHOTS;
async function kit(page: Page, theme: "dark" | "light") {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route("**/*", (r) => { const host = new URL(r.request().url()).hostname; return host === "127.0.0.1" || host === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" }); });
  await page.addInitScript(([s, t]) => { localStorage.setItem("sb-demo-auth-token", s); localStorage.setItem("stratlab.tour.v1", "1"); localStorage.setItem("stratlab-theme", t); }, [JSON.stringify(session), theme]);
  await page.goto("/dev/kit");
  await expect(page.getByTestId("kit-openboxes")).toBeVisible({ timeout: 30_000 });
  return errors;
}
const box = (page: Page, id: string) => page.getByTestId("kit-open").locator(`[data-row="${id}"]`);
const panel = (page: Page) => page.getByTestId("kit-open").locator(".kb-panel:not([data-leaving])");

test("a box opens under its row at the full width, one at a time, and shuts again", async ({ page }, info) => {
  const phone = info.project.name === "phone", errors = await kit(page, "dark");
  await expect(panel(page)).toHaveCount(0);
  await box(page, "k-rate").click();
  await expect(box(page, "k-rate")).toHaveAttribute("aria-expanded", "true");
  await expect(page.locator('[id="k-rate"][role="region"]')).toContainText("₹36,875");
  await page.waitForTimeout(350);
  const g = (await page.getByTestId("kit-open").boundingBox())!, p = (await panel(page).boundingBox())!, b = (await box(page, "k-rate").boundingBox())!;
  expect(Math.abs(p.width - g.width)).toBeLessThan(2);
  expect(p.y - (b.y + b.height)).toBeGreaterThan(4); expect(p.y - (b.y + b.height)).toBeLessThan(20);           // right under the row (on a phone right under the box)
  // another in its row: the same place, the point moves; one of another row: the old one goes
  for (const id of ["k-check", "k-rules", "k-steps"]) {
    await box(page, id).click();
    await expect(page.getByTestId("kit-open").locator("[aria-expanded=true]")).toHaveCount(1);
    await expect(page.locator(".kb-panel[data-leaving]")).toHaveCount(0);
    await expect(panel(page)).toHaveCount(1);
    const q = (await panel(page).boundingBox())!, c = (await box(page, id).boundingBox())!;
    if (phone) expect(q.y - (c.y + c.height)).toBeLessThan(20);
    const point = q.x + parseFloat(await panel(page).evaluate((e) => getComputedStyle(e).getPropertyValue("--x")));
    expect(Math.abs(point - (c.x + c.width / 2))).toBeLessThan(3);
  }
  // by the keyboard: the panel is the next stop after its row, Enter shuts it
  await box(page, "k-steps").focus(); await page.keyboard.press("Enter");
  await expect(panel(page)).toHaveCount(0); await expect(box(page, "k-steps")).toBeFocused();
  expect(errors).toEqual([]);
});

test("an open box stays the same one when the boxes come to stand in other rows: what is in it is never read twice", async ({ page }) => {
  await kit(page, "dark");
  await box(page, "k-check").click();
  await panel(page).locator(".kb-pane").evaluate((e) => { (e as HTMLElement).dataset.same = "yes"; });
  for (const width of [1440, 700, 390, 1024]) {
    await page.setViewportSize({ width, height: 844 });
    await expect(page.getByTestId("kit-open").locator(".kb-panel")).toHaveCount(1);
    await expect(panel(page).locator(".kb-pane")).toHaveAttribute("data-same", "yes");
    // under its own box, once the row has been measured at the new width
    await expect.poll(async () => { const q = (await panel(page).boundingBox())!, c = (await box(page, "k-check").boundingBox())!; return q.y - c.y - c.height; }).toBeGreaterThan(0);
    await expect(panel(page).locator(".kb-pane")).toHaveAttribute("data-same", "yes");
  }
});

test("the switch's marker stands under the chosen one, and a mouse opens the site's own list", async ({ page }, info) => {
  await kit(page, "dark");
  const seg = page.getByTestId("kit-tabs").getByRole("radiogroup", { name: "Period" });
  await seg.getByRole("radio", { name: "Month" }).click(); await page.waitForTimeout(300);
  const at = await seg.evaluate((e) => { const on = e.querySelector<HTMLElement>("[aria-checked=true]")!, s = getComputedStyle(e, "::before"); return [on.offsetWidth, parseFloat(s.width), on.offsetLeft, new DOMMatrix(s.transform).m41]; });
  expect(Math.abs(at[0] - at[1])).toBeLessThan(1); expect(Math.abs(at[2] - at[3])).toBeLessThan(1);
  await page.getByRole("tab", { name: "Notes" }).click();
  await expect(page.getByRole("tabpanel", { name: "Notes" })).toContainText("A line of words");
  const pick = page.getByTestId("kit-pick");
  if (info.project.name === "phone") return;
  await pick.click();
  const list = page.locator(".viz-list");
  await expect(list).toBeVisible(); await expect(list.locator("[data-on]")).toHaveText("3 months"); await expect(list.locator("button").last()).toHaveText("Custom…");
  await list.getByText("1 year").click();
  await expect(list).toHaveCount(0); await expect(pick).toHaveValue("1y"); await expect(pick).toBeFocused();
  await pick.click(); await page.keyboard.press("Escape"); await expect(list).toHaveCount(0);
  await pick.selectOption("1m"); await expect(pick).toHaveValue("1m");                                         // a screen reader's or a phone's way is the device's own
});

test("a box just pressed never pulls the page back from the reader's own scroll", async ({ page }) => {
  // 30 Dec: a box holds its place for 300 ms while the page grows around it; a scroll begun in that time was undone, and the next touch landed on the box and shut it
  const errors = await kit(page, "dark"), b = box(page, "k-rate");
  const [from, to] = await b.evaluate(async (e: HTMLElement) => {
    e.click();                                       // and the scroll in the same moment, so a slow machine can't let the 300 ms run out first
    const at = window.scrollY; window.scrollBy({ top: 160, behavior: "instant" });
    await new Promise((r) => setTimeout(r, 600));
    return [at, window.scrollY];
  });
  expect(Math.abs(from + 160 - to)).toBeLessThan(3);
  await expect(b).toHaveAttribute("aria-expanded", "true");
  expect(errors).toEqual([]);
});

for (const theme of ["dark", "light"] as const) test(`every block fits its place (${theme})`, async ({ page }, info) => {
  const errors = await kit(page, theme);
  await box(page, "k-rules").click(); await page.waitForTimeout(700);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
  const out = await page.evaluate(() => [...document.querySelectorAll<HTMLElement>("[class*='kb-']")].filter((e) => {
    const r = e.getBoundingClientRect(), p = e.parentElement!.closest<HTMLElement>(".kb-card, .kb-panel, .kb-tile, .kb-row, .k-section")?.getBoundingClientRect();
    return r.width > 0 && p && (r.right > p.right + 1 || r.left < p.left - 1);
  }).map((e) => `${e.className}: ${e.textContent?.slice(0, 40)}`));
  expect(out).toEqual([]);
  if (SHOTS) for (const s of await page.locator("[data-testid^='kit-'].k-section").all()) await s.screenshot({ path: `${SHOTS}/${theme}-${info.project.name}-${(await s.getAttribute("data-testid"))!.slice(4)}.png` });
  expect(errors).toEqual([]);
});
