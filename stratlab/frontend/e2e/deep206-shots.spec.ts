import { expect, test, type Browser, type Page } from "@playwright/test";
import { existsSync, mkdirSync, writeFileSync } from "node:fs";
import { seedWorld, session, WEB, type Route } from "./ui-lint-world";

// deep206web (a review tool, off unless DEEP_OUT is set): every route, at 1440/1280/390 in dark and light, as a plain screenshot for review by eye.
// DEEP_OUT=<folder> DEEP_ROUTES=<regex> DEEP_PASSES=1440-dark,390-light DEEP_LANES=6
const OUT = process.env.DEEP_OUT ?? "";
const LANES = Number(process.env.DEEP_LANES ?? 6);
const ALL = ["1440-dark", "1440-light", "1280-dark", "1280-light", "390-dark", "390-light"];
const PASSES = (process.env.DEEP_PASSES ?? ALL.join(",")).split(",");
const slug = (s: string) => s.replace(/[^a-zA-Z0-9]+/g, "-").replace(/^-|-$/g, "") || "home";

async function shoot(browser: Browser, r: Route, pass: string, spaces: Record<string, string>, notes: string[]) {
  if (existsSync(`${OUT}/${slug(r.label)}--${pass}.jpg`)) return;
  const [w, theme] = pass.split("-");
  const W = Number(w);
  const ctx = await browser.newContext({ viewport: { width: W, height: W < 500 ? 844 : W === 1280 ? 800 : 900 }, hasTouch: W < 500, isMobile: W < 500, colorScheme: theme as "dark" | "light", deviceScaleFactor: 1 });
  await ctx.route("**/*", (q) => { const h = new URL(q.request().url()).hostname; return h === "127.0.0.1" || h === "localhost" ? q.fallback() : q.fulfill({ status: 200, body: "{}", contentType: "application/json" }); });
  await ctx.addInitScript(([s, signedIn, theme, spaces]) => {
    if (signedIn) localStorage.setItem("sb-demo-auth-token", JSON.stringify(s));
    localStorage.setItem("stratlab.tour.v1", "1");
    localStorage.setItem("stratlab-theme", theme as string);
    const space = (spaces as Record<string, string>)[location.pathname];
    if (space) localStorage.setItem("stratlab.space", space); else localStorage.removeItem("stratlab.space");
  }, [session, r.signedIn, theme, spaces] as const);
  const page: Page = await ctx.newPage();
  const errs: string[] = [];
  page.on("pageerror", (e) => errs.push(String(e).slice(0, 160)));
  try {
    await page.goto(WEB + r.path, { timeout: 45_000 });
    await page.waitForLoadState("networkidle", { timeout: 8000 }).catch(() => undefined);
    await expect(page.locator(".spinner")).toHaveCount(0, { timeout: 15_000 }).catch(() => notes.push(`${r.label} ${pass}: still loading`));
    await expect(page.locator("[aria-busy=true]")).toHaveCount(0, { timeout: 10_000 }).catch(() => notes.push(`${r.label} ${pass}: skeleton`));
    await page.evaluate(() => document.fonts.ready).catch(() => undefined);
    await page.waitForTimeout(500);
    const h = await page.evaluate(() => Math.max(document.documentElement.scrollHeight, document.body.scrollHeight));
    const sideways = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
    if (sideways > 1) notes.push(`${r.label} ${pass}: page scrolls sideways by ${sideways}px`);
    await page.screenshot({ path: `${OUT}/${slug(r.label)}--${pass}.jpg`, type: "jpeg", quality: 72, fullPage: true, clip: { x: 0, y: 0, width: W, height: Math.min(h, 7000) } });
  } catch (e) { notes.push(`${r.label} ${pass}: ${String(e).slice(0, 160)}`); }
  if (errs.length) notes.push(`${r.label} ${pass}: page errors ${errs.join(" | ")}`);
  await ctx.close();
}

test("deep206 shots", async ({ browser, request }) => {
  test.skip(!process.env.DEEP_OUT, "a review tool: set DEEP_OUT to shoot every route");
  test.setTimeout(4 * 3600_000);
  mkdirSync(OUT, { recursive: true });
  const world = await seedWorld(request);
  const rx = process.env.DEEP_ROUTES ? new RegExp(process.env.DEEP_ROUTES) : null;
  const routes = world.routes.filter((r) => !rx || rx.test(r.label));
  const spaces: Record<string, string> = {};
  for (const r of world.routes) if (r.space) spaces[r.path.split(/[?#]/)[0]] = r.space;
  writeFileSync(`${OUT}/routes.json`, JSON.stringify(routes, null, 1));
  const notes: string[] = [...world.notes];
  const jobs = PASSES.flatMap((p) => routes.map((r) => [r, p] as const));
  let i = 0;
  await Promise.all(Array.from({ length: LANES }, async () => { while (i < jobs.length) { const [r, p] = jobs[i++]; await shoot(browser, r, p, spaces, notes); } }));
  writeFileSync(`${OUT}/notes.txt`, notes.join("\n"));
});
