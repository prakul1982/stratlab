import { expect, test, type Page } from "@playwright/test";

// speed260: a release takes the API away for some fifteen seconds: a page opened then waits and opens, saying nothing; and a theme's page keeps its place as its late rows come.
const API = process.env.E2E_API!, THEME = "India steel and mining", URL_ = `/research/themes?region=IN&q=${encodeURIComponent(THEME)}`;
async function signIn(page: Page) {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.route("**/*", (r) => { const h = new URL(r.request().url()).hostname; return h === "127.0.0.1" || h === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" }); });
  await page.addInitScript(() => { localStorage.setItem("sb-demo-auth-token", JSON.stringify({ access_token: "admin-token", token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400, refresh_token: "r",
    user: { id: "u-admin", aud: "authenticated", email: "reader@example.com", role: "authenticated", app_metadata: {}, user_metadata: {} } })); localStorage.setItem("stratlab.tour.v1", "1"); });
}

test("the server away for 15 seconds as a page opens: it opens when the server is back, and no error is shown", async ({ page }) => {
  test.setTimeout(120_000);
  await signIn(page);
  await page.goto("/research/themes?region=IN");
  await expect(page.getByTestId("theme-boxes").or(page.getByRole("heading", { level: 1 })).first()).toBeVisible({ timeout: 60_000 });
  const until = Date.now() + 15_000; let away = 0;
  await page.route(`${API}/**`, (r) => { if (Date.now() < until && r.request().method() === "GET") { away++; return r.fulfill({ status: 502, contentType: "application/json", headers: { "access-control-allow-origin": "*" }, body: '{"status":"error","code":502,"message":"Application failed to respond"}' }); } return r.fallback(); });
  const said: string[] = [];
  const watch = setInterval(() => { page.locator("main").innerText({ timeout: 500 }).then((t) => { const m = /couldn't be [a-z]+|Something went wrong|Can't reach/.exec(t); if (m) said.push(m[0]); }).catch(() => undefined); }, 700);
  await page.goto(URL_);
  await expect(page.getByTestId("theme-about")).toBeVisible({ timeout: 60_000 });
  clearInterval(watch);
  expect(away).toBeGreaterThan(2); expect(Date.now()).toBeGreaterThan(until); expect(said).toEqual([]);
});

test("a theme's late rows come into room kept for them", async ({ page }) => {
  test.setTimeout(150_000);
  await signIn(page);
  await page.addInitScript(() => {
    const w = window as unknown as { __cls: number; __moved: string[] }; w.__cls = 0; w.__moved = [];
    new PerformanceObserver((l) => { for (const e of l.getEntries() as unknown as { value: number; hadRecentInput: boolean; startTime: number; sources?: { node?: Element; previousRect: DOMRect; currentRect: DOMRect }[] }[]) if (!e.hadRecentInput) {
      w.__cls += e.value;
      w.__moved.push(`${Math.round(e.startTime)} ${e.value.toFixed(3)} ${(e.sources ?? []).map((s) => `${(s.node as HTMLElement)?.dataset?.testid || (s.node as HTMLElement)?.className || s.node?.nodeName} ${Math.round(s.previousRect.y)}>${Math.round(s.currentRect.y)} h${Math.round(s.previousRect.height)}>${Math.round(s.currentRect.height)}`).join(" | ")}`);
    } }).observe({ type: "layout-shift", buffered: true });
  });
  const late = (ms: number) => async (r: { fallback: () => Promise<void> }) => { await new Promise((ok) => setTimeout(ok, ms)); await r.fallback(); };
  await page.route(/\/research\/theme-dive\/prices/, late(11_000));       // past the time the page waits for its extras: it is drawn without them
  await page.route(/\/research\/theme-dive\/(news|business|listings)/, late(13_000));
  await page.goto(URL_);
  await expect(page.getByTestId("theme-about")).toBeVisible({ timeout: 60_000 });
  await expect(page.getByTestId("theme-beat")).toBeVisible({ timeout: 45_000 });
  await page.waitForTimeout(3500);
  const got = await page.evaluate(() => { const w = window as unknown as { __cls: number; __moved: string[] }; return { cls: w.__cls, moved: w.__moved }; });
  console.log(`theme CLS ${got.cls.toFixed(3)}\n${got.moved.join("\n")}`);
  expect(got.cls, got.moved.join("\n")).toBeLessThan(0.02);
});
