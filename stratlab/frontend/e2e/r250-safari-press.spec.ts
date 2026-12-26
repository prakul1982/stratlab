import { expect, test } from "@playwright/test";

// The owner, 27 Dec 2026, in Safari on the tax report: "calendar button not working". Safari gives a pressed button no focus: the focus goes to the nearest focusable part
// behind it (the page's <main>), and the calendar took that for leaving it and shut before the press counted. This page answers presses as Safari does.
const session = { access_token: "basic-token", token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400,
  refresh_token: "r", user: { id: "u-basic", aud: "authenticated", email: "basic@example.com", role: "authenticated", app_metadata: {}, user_metadata: {} } };

test("in Safari a day, the months, the years and Today can be pressed on a date box's calendar", async ({ page }) => {
  await page.route("**/*", (r) => (["127.0.0.1", "localhost"].includes(new URL(r.request().url()).hostname) ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" })));
  await page.addInitScript((s) => {
    localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1");
    window.addEventListener("mousedown", (e) => {
      const b = (e.target as Element).closest?.("button, a");
      if (!b || e.defaultPrevented) return;
      e.preventDefault();
      const behind = b.parentElement?.closest<HTMLElement>("[tabindex]");
      if (behind) behind.focus(); else (document.activeElement as HTMLElement | null)?.blur();
    });
  }, session);
  await page.goto("/money/calendar");
  const box = page.locator("main .k-date").first(), cal = box.getByRole("dialog"), input = box.locator("input"), title = cal.locator(".k-dp-title");
  await expect(box).toBeVisible({ timeout: 30_000 });
  await box.getByRole("button", { name: /on a calendar$/ }).click();
  await expect(cal).toBeVisible();
  const was = (await title.textContent())!;
  await cal.getByRole("button", { name: "Previous month" }).click();
  await expect(cal, "the calendar shut as its button was pressed").toBeVisible({ timeout: 3000 });
  await expect(title).not.toHaveText(was);
  await cal.getByRole("button", { name: "Next month" }).click();
  await expect(title).toHaveText(was);
  await cal.getByRole("button", { name: "Previous year" }).click();
  await expect(title).toHaveText(was.replace(/\d{4}/, (y) => String(+y - 1)));
  await cal.locator(".k-dp-day:not(.out)").nth(13).click();
  await expect(cal).toHaveCount(0);
  await expect(input).toHaveValue(new RegExp(`^14 ${was.slice(0, 3)} ${+was.slice(-4) - 1}$`));
  await box.getByRole("button", { name: /on a calendar$/ }).click();
  await cal.getByRole("button", { name: "Today" }).click();
  await expect(cal).toHaveCount(0);
  await expect(input).toHaveValue(/^28 Oct 2026$/);
});
