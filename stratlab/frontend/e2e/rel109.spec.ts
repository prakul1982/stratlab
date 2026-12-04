import { expect, test } from "@playwright/test";

// rel109: a focus or key event whose target is the document or window (phone in-app browsers) must not throw
// "t.closest is not a function" from the dialog, tour or replay listeners.
test("focusin and keydown from the document and window do not throw", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  await page.goto("/tax/advance-tax");
  await expect(page.locator("h1").first()).toBeVisible({ timeout: 30_000 });
  await page.evaluate(() => {
    document.dispatchEvent(new FocusEvent("focusin"));
    window.dispatchEvent(new FocusEvent("focusin"));
    document.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowRight" }));
    window.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowRight" }));
    document.dispatchEvent(new KeyboardEvent("keydown", { key: "Tab" }));
  });
  expect(errors.filter((m) => /closest/.test(m))).toEqual([]);
});
