import { expect, test } from "@playwright/test";

// A private Pro link (?pass=CODE): said on the sign-in page, taken out of the address, and used once the person has signed in.
const CODE = "acme-0123456789abcdef";

test("a private Pro link is kept until sign-in, then switches Pro on and says until when", async ({ page }) => {
  const sent: unknown[] = [];
  await page.route("**/*", (r) => {
    const u = new URL(r.request().url());
    if (u.pathname.endsWith("/me/pass") && r.request().method() === "POST") {
      sent.push(r.request().postDataJSON());
      return r.fulfill({ status: 200, contentType: "application/json", headers: { "access-control-allow-origin": "*" }, body: JSON.stringify({ status: "given", until: "2027-03-25T10:00:00+00:00", label: "Acme team" }) });
    }
    return ["127.0.0.1", "localhost"].includes(u.hostname) ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  await page.goto(`/research/themes?pass=${CODE}`);
  await expect(page.getByTestId("pass-ready")).toContainText("Your Pro link is ready");
  expect(new URL(page.url()).search).toBe("");
  if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/pass-gate.png` });
  const at = Math.floor(Date.now() / 1000) + 86400;
  await page.evaluate((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); },
    { token_type: "bearer", expires_in: 86400, expires_at: at, refresh_token: "r", access_token: "load-1", user: { id: "u-load-1", aud: "authenticated", email: "load1@example.com", role: "authenticated", app_metadata: { provider: "google" }, user_metadata: {} } });
  await page.reload();
  const hello = page.getByRole("dialog", { name: "Welcome, Acme team" });
  await expect(hello).toBeVisible();
  await expect(hello).toContainText("StratLab Pro is on for this account");
  await expect(hello).toContainText("25 Mar 2027");
  expect(sent).toEqual([{ code: CODE }]);
  if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/pass-in.png` });
  if (process.env.E2E_SHOTS) {
    await page.evaluate(() => document.documentElement.setAttribute("data-theme", "dark"));
    await page.screenshot({ path: `${process.env.E2E_SHOTS}/pass-dark.png` });
  }
  await hello.getByRole("link", { name: "Look up a company" }).click();
  await expect(hello).toHaveCount(0);
  expect(new URL(page.url()).pathname).toBe("/research");
  expect(await page.evaluate(() => localStorage.getItem("stratlab.pass"))).toBeNull();
});
