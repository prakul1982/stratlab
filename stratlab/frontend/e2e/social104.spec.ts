import { expect, test, type Page } from "@playwright/test";

// Lane social104 (owner, 2 Dec: "its posting on my personal ac from which i made the page not on the stratlab page … dont post from my ac"):
// Admin → Social's LinkedIn card is the StratLab Company Page's. The fake world has no LinkedIn app keys, so its own state shows the setup
// steps; a second test answers /admin/social with a signed-in state (several pages, the old personal sign-in still stored, a next post with
// its image) to see the page picker, the old sign-in shown as not used for posting, the days and the image. Nothing calls LinkedIn.
const session = { access_token: "admin-token", token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400,
  refresh_token: "r", user: { id: "u-admin", aud: "authenticated", email: "owner@example.com", role: "authenticated", app_metadata: {}, user_metadata: {} } };
const PNG = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGP4+v7rfwAJSgPXFbQm5AAAAABJRU5ErkJggg==";
const TEXT = "Just 3 of the 84 listed US aerospace and defense companies make up 46% of their combined market value.\n\n→ GE Aerospace ($348.2B), RTX ($270.2B) and Lockheed Martin ($138.4B): $756.8B of $1.64T at the 1 Dec 2026 close.\n→ The 10 largest make up 81%.\n\nAll 84 companies, with market value and revenue, free:\nhttps://stratlab.studio/themes/us/aerospace-and-defense?from=linkedin\n\n#Aerospace #Defense #USStocks #MarketCap\nFacts, not investment advice.";

function signedIn() {
  return { networks: [{ key: "linkedin", name: "LinkedIn", configured: true, connected: false, enabled: false, expires_at: "2027-01-31T04:00:00+00:00", days_left: 59,
    problem: null, failed: null, vars: ["LINKEDIN_PAGE_CLIENT_ID", "LINKEDIN_PAGE_CLIENT_SECRET"],
    callback: "https://stratlab-production-ca25.up.railway.app/admin/social/linkedin-page/callback", scopes: "w_organization_social rw_organization_admin",
    account: null, connected_at: "2026-12-02T04:00:00+00:00", renews: false, days: [0, 2, 4], schedule: "9:40 AM India time, Monday, Wednesday and Friday",
    signed_in: true, page: null, pages: [{ id: "111", name: "Owner's Old Shop" }, { id: "222", name: "StratLab" }],
    legacy: { name: "The Owner", connected_at: "2026-11-29T05:00:00+00:00" },
    next: { at: "Fri 4 Dec, 9:40 AM IST", parts: [TEXT], theme: "Aerospace and defense", link: "https://stratlab.studio/themes/us/aerospace-and-defense?from=linkedin",
      insight: "concentration", image: PNG }, next_note: null }],
  posts: [], vault_ready: true, schedule: "9:40 AM India time", offline: true };
}

async function open(page: Page, path: string, ready: string, mock?: () => unknown) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route("**/*", (r) => {
    const url = new URL(r.request().url());
    const api = ["fetch", "xhr"].includes(r.request().resourceType());
    if (mock && api && url.pathname === "/admin/social" && r.request().method() === "GET") {
      return r.fulfill({ status: 200, body: JSON.stringify(mock()), contentType: "application/json" });
    }
    return url.hostname === "127.0.0.1" || url.hostname === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, session);
  await page.goto(path);
  const ask = page.getByText("What brings you here?");
  await ask.waitFor({ timeout: 4000 }).then(() => page.getByRole("button", { name: /All of it/ }).first().click()).catch(() => undefined);
  await expect(page.getByText(ready, { exact: false }).filter({ visible: true }).first()).toBeVisible({ timeout: 30_000 });
  await page.waitForTimeout(300);
  return errors;
}

test("social104: until the page's own LinkedIn app is set up, the card lists the owner's steps and nothing can post", async ({ page }) => {
  const errors = await open(page, "/admin/posts/linkedin", "Last posts");
  const card = page.getByTestId("social-linkedin");
  await expect(card).toContainText("LinkedIn posts go out only as the StratLab Company Page");
  const steps = page.getByTestId("social-page-steps");
  await expect(steps.getByRole("listitem")).toHaveCount(5);
  await expect(steps).toContainText("Products → Community Management API → Request access");
  await expect(steps).toContainText("/admin/social/linkedin-page/callback");
  await expect(steps).toContainText("LINKEDIN_PAGE_CLIENT_ID");
  await expect(card.getByRole("button", { name: "Connect the StratLab page" })).toBeDisabled();
  await expect(card.getByRole("checkbox", { name: /^Post on the StratLab page/ })).toBeDisabled();
  await expect(card.getByRole("group", { name: "Days LinkedIn posts on" }).getByRole("checkbox", { name: "Wed" })).toBeChecked();
  await expect(card.getByRole("group", { name: "Days LinkedIn posts on" }).getByRole("checkbox", { name: "Tue" })).not.toBeChecked();
  const sw = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(sw).toBeLessThanOrEqual(1);
  expect(errors).toEqual([]);
});

test("social104: signed in with several pages, the owner picks StratLab's; the old personal sign-in shows as not used; the next post shows its image", async ({ page }) => {
  const errors = await open(page, "/admin/posts/linkedin", "Last posts", signedIn);
  const card = page.getByTestId("social-linkedin");
  await expect(card).toContainText("Pick the page");
  await expect(card).toContainText("Nothing posts until one is picked");
  const pick = page.getByTestId("social-page-pick");
  await expect(pick.getByRole("combobox")).toHaveValue("111");
  await expect(pick.getByRole("button", { name: "Use this page" })).toBeEnabled();
  await expect(card.getByRole("checkbox", { name: /^Post on the StratLab page, 9:40 AM India time, Monday, Wednesday and Friday/ })).toBeDisabled();
  await expect(card.getByRole("button", { name: "Post now" })).toBeDisabled();
  const old = page.getByTestId("social-legacy");
  await expect(old).toContainText("Old personal sign-in — not used for posting");
  await expect(old).toContainText("The Owner");
  await old.getByRole("button", { name: "Disconnect" }).click();
  await expect(page.getByRole("dialog", { name: "Disconnect the old personal sign-in?" })).toBeVisible();
  await page.getByRole("button", { name: "Cancel" }).click();
  const next = page.getByTestId("social-next-linkedin");
  await expect(next).toContainText("Facts, not investment advice.");
  await expect(next).not.toContainText(/layers|map made|membership check/i);
  await expect(next.getByRole("img", { name: /The image that goes with the post: Aerospace and defense/ })).toBeVisible();
  const sw = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(sw).toBeLessThanOrEqual(1);
  expect(errors).toEqual([]);
});
