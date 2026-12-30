import { expect, test } from "@playwright/test";
import { open, sane, screenGroup } from "./pages-kit";

// Release 247 (the owner, 26 Dec: "screener page is crash when i am changing values in it"): every value of every control over the picture, one after another, in
// both markets, and quickly, before the last answer is in.
for (const region of ["IN", "US"]) test(`every value of every control draws the picture, ${region}`, async ({ page }) => {
  test.setTimeout(240_000);
  const errors = await open(page, `/research/screens?region=${region}`, "Screener");
  await expect(page.getByTestId("screen-picture").locator("circle.viz-pt").first()).toBeVisible({ timeout: 30_000 });
  for (const label of ["Across", "Up", "Size by", "Colour by"]) {
    const pick = page.getByRole("combobox", { name: label, exact: true });
    const values = (await pick.locator("option").evaluateAll((os) => os.map((o) => (o as HTMLOptionElement).value))).filter((v) => v !== "custom");
    expect(values.length, label).toBeGreaterThan(2);
    // quickly, one over the other, then each until its own answer is drawn
    for (const settle of [60, 900]) for (const v of values) {
      await pick.selectOption(v);
      await page.waitForTimeout(settle);
      expect(errors, `${label}: ${v}`).toEqual([]);
      await expect(page.locator(".viz-scatter").first(), `${label}: ${v}`).toBeVisible();
    }
  }
  await sane(page, errors);
});

// Safari refuses more than 100 address changes in a short time by throwing. A slider pulled from end to end made more than that, and the page fell over.
test("a slider pulled end to end keeps the page, with Safari's limit on address changes", async ({ page }) => {
  await page.addInitScript(() => {
    const times: number[] = [];
    for (const k of ["replaceState", "pushState"] as const) {
      const real = History.prototype[k];
      History.prototype[k] = function (this: History, ...a: Parameters<History["replaceState"]>) {
        const now = Date.now();
        while (times.length && now - times[0] > 30_000) times.shift();
        if (times.length >= 100) throw new DOMException("Attempt to use history.replaceState() more than 100 times per 30 seconds", "SecurityError");
        times.push(now);
        real.apply(this, a);
      };
    }
  });
  const errors = await open(page, "/research/screens?region=IN", "Screener");
  await expect(page.getByTestId("screen-picture")).toBeVisible({ timeout: 30_000 });
  await screenGroup(page, "Profitability");
  const low = page.getByRole("slider", { name: /ROE.*lowest kept/ }).first();
  await low.evaluate(async (el: HTMLInputElement) => {
    const put = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!;
    for (let n = 1; n <= 400; n++) {
      put.call(el, String(n <= 200 ? n : 400 - n + 60 * Number(n > 340)));
      el.dispatchEvent(new Event("input", { bubbles: true }));
      await new Promise((r) => setTimeout(r, 4));
    }
  });
  await expect(page.getByTestId("screen-picture")).toBeVisible();
  await expect(page.getByRole("heading", { name: /companies match$/ })).toBeVisible();      // (changed on purpose, the redesign, picture 58, 30 Dec 2026)
  await expect(low).not.toHaveAttribute("aria-valuetext", "no lowest limit");
  await expect(page).toHaveURL(/roe/, { timeout: 40_000 });            // the last value reaches the address
  await sane(page, errors);
});

// The owner's picture of 26 Dec: the card on a circle in the lower half stretched to the picture's top, its lines far apart.
test("the card on a circle is as tall as its lines, wherever the circle is", async ({ page }, info) => {
  await open(page, "/research/screens?region=IN", "Screener");
  const dots = page.getByTestId("screen-picture").locator("circle.viz-pt");
  await expect(dots.first()).toBeVisible({ timeout: 30_000 });
  for (let i = 0, n = Math.min(await dots.count(), 20); i < n; i++) {
    await dots.nth(i).evaluate((el, mouse) => { if (mouse) el.dispatchEvent(new PointerEvent("pointerover", { bubbles: true, pointerType: "mouse" })); else (el as SVGCircleElement).dispatchEvent(new MouseEvent("click", { bubbles: true })); }, info.project.name === "desktop");
    const tip = page.locator(".viz-scatter .viz-tip"), lines = await tip.locator("> *").count();
    expect((await tip.boundingBox())!.height, `circle ${i}`).toBeLessThan(lines * 22 * 2 + 20);
  }
});
