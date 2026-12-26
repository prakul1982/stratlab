import { expect, test, type Page, type Route as Req } from "@playwright/test";
import { mkdirSync, rmSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { lintPage, type LintResult, type Violation } from "./ui-lint-rules";
import { seedWorld, session, WEB, type Route } from "./ui-lint-world";

// BUSY-LINT (owner, 26 Dec 2026: "check these types of glitches"): ui-lint measures a page at rest, so what a page shows while a file is being
// made, or after the server refused, was never measured: a deck's loading bar was drawn over its card's words. This presses every kind of
// action button in a page's body once (at each width), measures the page while its request is still out, answers it with a failure, and measures
// again. Only what the press added counts. Nothing pressed reaches the server: a deck, a workbook or a CSV is told "being made", all else waits.
//   npm run build && UI_LINT=1 npx playwright test e2e/busy-lint.spec.ts --project=ui-lint
// Env: BUSY_OUT (report folder), BUSY_ROUTES=<regex>, BUSY_WIDTHS=1440,390, BUSY_LANES=3, BUSY_STRICT=1 (fail on what is found).
const HERE = dirname(fileURLToPath(import.meta.url));
const OUT = resolve(process.env.BUSY_OUT ?? resolve(HERE, "../test-results/busy-lint"));
const LANES = Number(process.env.BUSY_LANES ?? 3);
const WIDTHS = (process.env.BUSY_WIDTHS ?? "1440,390").split(",").map(Number);
// (R15 is ui-lint's: a filter chip added by a press has its cross's press area against its words, the cross itself 8px clear)
const MEASURED = new Set(["R4", "R10", "R14", "R26", "R1", "R13", "R19"]);
const TABS = new Set(["R5", "R16", "R18", "R23", "R27", "R28", "R32"]);
const NEVER = /sign out|log out|delete|remove|erase|close account|buy|pay |upgrade/i;
const MADE = /\/(deck|guide|workbook|xlsx|export)\b|\.csv|format=(pdf|pptx)/;

interface Found extends Violation { page: string; width: number; button: string; state: string; shot?: string }
const lint = (page: Page, phone: boolean): Promise<LintResult> => page.evaluate(lintPage, { phone, mark: false });
const same = (v: Violation) => `${v.rule}|${v.element.replace(/\d+/g, "#")}|${v.rule === "R10" ? v.detail.replace(/\d+/g, "#").slice(0, 60) : ""}`;

/** every action button in the page's body, with a name for its kind: the test id, or its words and the part of the page it is in */
const buttons = (): { i: number; kind: string; text: string }[] => Array.from(document.querySelectorAll<HTMLElement>("main button")).map((b, i) => {
  const r = b.getBoundingClientRect(), text = (b.getAttribute("aria-label") || b.innerText || "").replace(/\s+/g, " ").trim();
  const skip = r.width < 2 || r.height < 2 || (b as HTMLButtonElement).disabled || b.matches("[role=tab], [role=radio], [role=option], [role=switch], [aria-haspopup], [aria-expanded], [aria-pressed], .info *, .k-seg *, .viz-tip *, th *") || !text;
  const card = b.closest("section, article, form, .k-card");
  return skip ? null : { i, text: text.slice(0, 60), kind: b.dataset.testid ?? `${text.split(/[:,]/)[0].replace(/\b(Mon|Tue|Wed|Thu|Fri|Sat|Sun)[a-z]*\b/g, "day").replace(/[\d,.₹$%]+/g, "#").slice(0, 40)} in ${(card?.className || "page").toString().split(" ").slice(0, 2).join(".")}` };
}).filter((x): x is { i: number; kind: string; text: string } => !!x);

async function settle(page: Page, path: string) {
  await page.goto(WEB + path, { timeout: 45_000 });
  await page.waitForLoadState("networkidle", { timeout: 4000 }).catch(() => undefined);
  await expect(page.locator("[aria-busy=true], .spinner")).toHaveCount(0, { timeout: 8000 }).catch(() => undefined);
  await page.evaluate(() => document.fonts.ready).catch(() => undefined);
  await page.waitForTimeout(250);
}

test("a file being made is told on a line of its own: the old card fires, the new one doesn't", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(WEB + "/plans");
  await page.waitForLoadState("networkidle").catch(() => undefined);
  const card = (inside: boolean) => {
    const working = `<div class="k-working sm" role="status"><span class="k-working-bar"><span></span></span><span class="k-working-t">Preparing Interglobe Aviation Ltd's deck: reading its filings</span></div>`;
    return `<main style="padding:40px"><div class="viz-hero" style="width:1100px"><div class="dl-shelf"><div class="dl-row">${["Company slides", "Excel model"].map((t) => `<section class="dl-card"><svg class="dl-pic" width="18" height="18"></svg>
      <div class="dl-words"><p class="dl-name">${t}</p><p class="dl-about">The whole company, with sources.</p></div>
      <div class="dl-formats"><button class="btn quiet sm">Making…</button>${inside ? working : ""}<button class="btn quiet sm">PowerPoint</button></div></section>`).join("")}</div>${inside ? "" : `<div class="dl-note">${working}</div>`}</div></div></main>`;
  };
  const fire = async (inside: boolean) => { await page.evaluate((h) => { document.body.innerHTML = h; }, card(inside)); return (await lint(page, false)).violations.map((v) => v.rule); };
  expect(await fire(true), "the bar among the buttons").toContain("R10");
  expect(await fire(false), "the bar under the row").not.toContain("R10");
});

test("every kind of button: the page while it waits, and after a refusal", async ({ browser, request }) => {
  test.setTimeout(90 * 60_000);
  const world = await seedWorld(request);
  const only = process.env.BUSY_ROUTES ? new RegExp(process.env.BUSY_ROUTES) : null;
  const routes = world.routes.filter((r) => r.signedIn && !r.path.includes("open=all") && (!only || only.test(r.label)));
  rmSync(OUT, { recursive: true, force: true }); mkdirSync(resolve(OUT, "shots"), { recursive: true });
  const found: Found[] = [], notes: string[] = [], done = new Set<string>();
  const seen: string[] = [];
  let opened = 0, pressed = 0, waited = 0, next = 0;
  const tasks = WIDTHS.flatMap((width) => routes.map((r) => ({ r, width })));
  const run = async (r: Route, width: number) => {
    const phone = width <= 500;
    const ctx = await browser.newContext({ viewport: { width, height: phone ? 844 : 900 }, hasTouch: phone, isMobile: phone, colorScheme: "dark" });
    let holding = false, held: Req[] = [];
    await ctx.route("**/*", async (q) => {
      const u = new URL(q.request().url());
      if (u.hostname !== "127.0.0.1" && u.hostname !== "localhost") return q.fulfill({ status: 200, body: "{}", contentType: "application/json" });
      if (!holding || !["fetch", "xhr"].includes(q.request().resourceType())) return q.fallback();
      if (MADE.test(u.pathname + u.search)) { waited++; return q.fulfill({ status: 202, contentType: "application/json", headers: { "Retry-After": "30", "Access-Control-Allow-Origin": "*" }, json: { preparing: true, retry_after: 30, message: "Preparing it" } }); }
      held.push(q);
    });
    await ctx.addInitScript(([s, space]) => {
      localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); localStorage.setItem("stratlab-theme", "dark");
      if (space) localStorage.setItem("stratlab.space", space as string);
    }, [session, r.space ?? ""] as const);
    const page = await ctx.newPage();
    page.on("dialog", (d) => { void d.dismiss().catch(() => undefined); });
    try {
      await settle(page, r.path);
      // the tabs a page opens closed are never measured by ui-lint: each is opened and measured as it is
      const rest = new Set((await lint(page, phone)).violations.map(same)), tabs = page.locator("main [role=tab]");
      for (let i = 0; i < Math.min(await tabs.count(), 40); i++) {
        const name = (await tabs.nth(i).innerText().catch(() => "")).replace(/\s+/g, " ").trim();
        if (await tabs.nth(i).getAttribute("aria-selected") === "true") continue;
        if (!await tabs.nth(i).click({ timeout: 3000 }).then(() => true, () => false)) { notes.push(`${r.path} @${width}: tab "${name}" couldn't be opened`); continue; }
        opened++;
        await expect(page.locator("main [aria-busy=true], main .spinner")).toHaveCount(0, { timeout: 6000 }).catch(() => undefined);
        await page.waitForTimeout(300);
        if (!page.url().startsWith(WEB + r.path.split(/[?#]/)[0])) { await settle(page, r.path); continue; }
        const now = (await lint(page, phone)).violations.filter((v) => (MEASURED.has(v.rule) || TABS.has(v.rule)) && !(phone && ["R1", "R13"].includes(v.rule)) && !rest.has(same(v)));
        if (!now.length) continue;
        const shot = `${r.path.replace(/[^a-z0-9]+/gi, "-").slice(1, 50)}-tab-${name.replace(/[^a-z0-9]+/gi, "-").slice(0, 30)}-${width}.jpg`;
        await page.screenshot({ path: resolve(OUT, "shots", shot), type: "jpeg", quality: 70 }).catch(() => undefined);
        for (const v of now) { found.push({ ...v, page: r.path, width, button: name, state: "tab", shot }); rest.add(same(v)); }
      }
      if (await tabs.count()) await settle(page, r.path);
      const mine = (await page.evaluate(buttons)).filter((b) => !NEVER.test(b.text) && !NEVER.test(b.kind)).filter((b) => { const k = `${width}|${b.kind}`; if (done.has(k)) return false; done.add(k); return true; });
      if (!mine.length) return;
      let base = new Set((await lint(page, phone)).violations.map(same)), fresh = true;
      const at0 = page.url();
      for (const b of mine) {
        // read again only when the last press took the page elsewhere, left a dialog open or took this button away
        holding = false; await Promise.all(held.splice(0).map((q) => q.fulfill({ status: 503, json: { detail: "Not now" }, headers: { "Access-Control-Allow-Origin": "*" } }).catch(() => undefined)));
        const here = async () => page.url() === at0 && !(await page.locator("[role=dialog]:visible, dialog[open]").count()) && (await page.evaluate(buttons)).some((x) => x.kind === b.kind);
        if (!fresh && !await here()) { await settle(page, r.path); base = new Set((await lint(page, phone)).violations.map(same)); }
        let at: { i: number } | undefined;
        for (let n = 0; n < 12 && !(at = (await page.evaluate(buttons)).find((x) => x.kind === b.kind)); n++) await page.waitForTimeout(500);
        if (!at) { notes.push(`${r.path} @${width}: "${b.text}" wasn't there a second time`); continue; }
        holding = true; held = []; fresh = false;
        const el = page.locator("main button").nth(at.i);
        try { await el.click({ timeout: 4000 }); } catch { notes.push(`${r.path} @${width}: "${b.text}" couldn't be pressed`); continue; }
        pressed++;
        const measure = async (state: string) => {
          await page.waitForTimeout(500);
          if (!page.url().startsWith(WEB + r.path.split(/[?#]/)[0])) return;                 // it was a link to another page: that page has its own turn
          // (after a refusal a short line stands where a result would: the room left for the result is not a fault)
          const now = (await lint(page, phone)).violations.filter((v) => MEASURED.has(v.rule) && !((phone || state === "refused") && ["R1", "R13"].includes(v.rule)) && !(v.rule === "R13" && v.element.startsWith("div.viz-part")) && !base.has(same(v)));          // (a column of a card is as tall as the one beside it)
          if (!now.length) return;
          const shot = `${r.path.replace(/[^a-z0-9]+/gi, "-").slice(1, 50)}-${b.kind.replace(/[^a-z0-9]+/gi, "-").slice(0, 40)}-${state}-${width}.jpg`;
          await page.screenshot({ path: resolve(OUT, "shots", shot), type: "jpeg", quality: 70 }).catch(() => undefined);
          for (const v of now) { found.push({ ...v, page: r.path, width, button: b.text, state, shot }); base.add(same(v)); }
        };
        await measure("waiting");
        if (held.length) {
          waited++;
          for (const q of held.splice(0)) await q.fulfill({ status: 503, contentType: "application/json", headers: { "Access-Control-Allow-Origin": "*" }, json: { detail: "This couldn't be read just now. Try again in a minute." } }).catch(() => undefined);
          await measure("refused");
        }
      }
    } catch (e) { notes.push(`${r.path} @${width}: ${String(e).slice(0, 160)}`); }
    finally { seen.push(`${r.path} @${width}`); await ctx.close(); }
  };
  await Promise.all(Array.from({ length: LANES }, async () => { for (;;) { const t = tasks[next++]; if (!t) break; await run(t.r, t.width); writeFileSync(resolve(OUT, "report.json"), JSON.stringify({ seen, opened, pressed, waited, found, notes }, null, 1)); } }));
  const md = [`# Pages while they wait`, "", `${routes.length} pages, ${opened} tabs opened, ${pressed} buttons pressed, ${waited} of them asked the server; ${found.length} new layout faults.`, "",
    ...found.map((f) => `- **${f.rule}** ${f.page} @${f.width}, "${f.button}" (${f.state}): \`${f.element}\` ${f.detail} (${f.shot})`), "", "## Notes", "", ...notes.map((n) => `- ${n}`)];
  writeFileSync(resolve(OUT, "report.md"), md.join("\n"));
  expect(pressed, "buttons were pressed").toBeGreaterThan(0);
  if (process.env.BUSY_STRICT === "1") expect(found.map((f) => `${f.page} @${f.width} ${f.button} (${f.state}) ${f.rule} ${f.element}: ${f.detail}`)).toEqual([]);
});
