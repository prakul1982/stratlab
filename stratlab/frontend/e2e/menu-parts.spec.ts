import { readFileSync, writeFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";
import { sessionAs } from "./pages-kit";

// THE PARTS CHECK of the menu (owner, 29 Dec 2026: "nothing important is removed or hidden, keep a proper check"): every link, button and mark
// of the menu, in each space, for each plan, an admin and a visitor, on a computer and a phone, is still there after the redesign ("Contents").
// The list taken from the menu before it (e2e/fixtures/menu-parts.json) is the baseline: never take a line out to get this green.
// MENU_PARTS_OUT=<file prefix> writes the list as it is now (<prefix>-desktop.json, <prefix>-phone.json).
export interface Part { in: string; kind: string; name: string; to?: string; title?: string; lock?: string; marks?: string[]; current?: boolean }

/** Every link and button inside `sel` with a name: what it says to a screen reader, where it goes, its lock and whether it is the open page. */
const parts = (page: Page, where: string, sel: string) => page.locator(sel).first().evaluate((box, at) => {
  const said = (el: Element): string => {
    const label = el.getAttribute("aria-label");
    if (label) return label;
    const c = el.cloneNode(true) as Element;
    c.querySelectorAll("[aria-hidden=true], svg, kbd").forEach((x) => x.remove());
    return (c.textContent ?? "").replace(/\s+/g, " ").trim();
  };
  return Array.from(box.querySelectorAll<HTMLElement>("a, button, [role=menuitem], [role=menuitemradio], .side-note, .side-note-wrap, li")).filter((el) => el.getAttribute("aria-hidden") !== "true").map((el) => {
    const lock = el.querySelector("[data-plan]")?.getAttribute("data-plan");
    const marks = Array.from(el.querySelectorAll<HTMLElement>("[title]")).map((x) => x.title);       // a pinned notebook's pin, its dot, the plan's tag
    return { in: `${at}${el.closest("[data-group]") ? `/${el.closest("[data-group]")!.getAttribute("data-group")}` : ""}`, kind: el.getAttribute("role") ?? el.tagName.toLowerCase(), name: said(el),
      ...(el.getAttribute("href") ? { to: el.getAttribute("href")! } : {}), ...(el.title ? { title: el.title } : {}), ...(lock ? { lock } : {}), ...(marks.length ? { marks } : {}),
      ...(el.getAttribute("aria-current") === "page" ? { current: true } : {}) };
  });
}, where);

const WHO = { admin: ["admin-token", "u-admin", "owner@example.com"], free: ["free-token", "u-free", "free@example.com"], basic: ["basic-token", "u-basic", "basic@example.com"], pro: ["pro-token", "u-pro", "pro@example.com"] } as const;
const VIEWS = { mine: "/mine", trade: "/trade", notebooks: "/notebooks", invest: "/invest", money: "/money" };
const NOTEBOOKS = Array.from({ length: 8 }, (_, i) => ({ id: `nb-${i}`, name: `Opening range breakout ${i}`, pinned: i < 2, instrument: { market: "IN", symbol: "RELIANCE" }, summary: { experiments: 2, last_verdict: "robust" } }));

/** One part as a line of the baseline: where, name, address, lock, marks. Its group's place in the menu may change (the design's); a wait ("Opens
 * in 8h") moves with the minute; and the account's longer words on a phone ("and settings") are not a loss. */
const line = (x: Part) => plain([x.in.split("/")[0], x.name, x.to ?? "", ...(x.lock ? [`lock ${x.lock}`] : []), ...(x.marks ? [`marks ${x.marks.join(", ")}`] : [])].join(" | "));
const plain = (l: string) => l.replace(/^(bar|menu) /, "menu ").replace(/ in (\d+[dhm] ?)+/, " in a while").replace(/^menu \| Account and settings ?/, "menu | Account").replace(/\s+/g, " ").trim();
/** Named otherwise on purpose: [then, now]. Search keeps its action and says more; on a phone the bar's space button is the menu's button. */
const RENAMED: [RegExp, RegExp][] = [
  [/^menu \| Ask or do anything \|$/, /^menu \| Ask or do anything: .+ \|$/],
  [/^menu \| Open menu \|$/, /^menu \| (My space|Trade|Invest|Money), open menu \|$/],
];

/** The menu's parts in every space and state, by who and view. */
async function readMenu(page: Page, who: keyof typeof WHO, phone: boolean) {
  const [token, id, email] = WHO[who];
  await page.route("**/*", (r) => { const h = new URL(r.request().url()).hostname; return h === "127.0.0.1" || h === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" }); });
  // the question of a first visit is answered already, and no choice of this test reaches the shared accounts
  await page.route("**/me/prefs", (r) => (r.request().method() === "PUT" ? r.fulfill({ json: { prefs: {} } }) : r.fallback()));
  await page.route(/\/me(\?.*)?$/, async (r) => {
    if (r.request().method() !== "GET") return r.fallback();
    const res = await r.fetch(), me = await res.json();
    await r.fulfill({ response: res, json: { ...me, prefs: { ...(me.prefs || {}), level: "some", focus: "both", companies: "all" } } });
  });
  await page.route(/\/notebooks$/, (r) => (r.request().method() === "GET" && r.request().resourceType() !== "document" ? r.fulfill({ json: NOTEBOOKS }) : r.fallback()));
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1");
    localStorage.setItem("stratlab.pins", JSON.stringify(["/holdings", "/research/screens"])); }, sessionAs(token, id, email));
  const out: Record<string, Part[]> = {};
  for (const [view, path] of Object.entries(VIEWS)) {
    await page.goto(path);
    await expect(page.locator("main h1").first()).toBeVisible({ timeout: 30_000 });
    const got: Part[] = phone ? [...await parts(page, "bar", ".topbar"), ...(await page.locator(".phone-bar").count() ? await parts(page, "bar", ".phone-bar") : [])] : [];
    if (phone) await page.getByRole("button", { name: "Open menu" }).click();
    const side = page.locator("aside.sidebar");
    await expect(side.getByRole("navigation", { name: "Main" })).toBeVisible();
    await expect(side.getByTestId("plan-chip")).toBeVisible();
    await expect(side.locator(".mkt-btn")).toContainText("markets open");      // the hours have come (it waits for them)
    if (view === "notebooks") await expect(side.locator(".nb-more")).toBeAttached();
    got.push(...await parts(page, "menu", "aside.sidebar"));
    if (view === "mine") {
      await side.getByRole("button", { name: /account menu$/ }).click();
      got.push(...await parts(page, "account", ".acct-pop"));
      await page.keyboard.press("Escape");
      await side.locator(".mkt-btn").click();
      got.push(...await parts(page, "markets", ".mkt-pop"));
      await page.keyboard.press("Escape");
    }
    out[view] = got;
  }
  return out;
}

test("every link, button and mark the menu held is still in it, for each plan, an admin and a visitor", async ({ page, browser }, info) => {
  test.setTimeout(240_000);
  const phone = info.project.name === "phone";
  const now: Record<string, Record<string, Part[]>> = {};
  for (const who of Object.keys(WHO) as (keyof typeof WHO)[]) {
    const ctx = await browser.newContext({ ...info.project.use, storageState: undefined });
    const p = await ctx.newPage();
    now[who] = await readMenu(p, who, phone);
    await ctx.close();
  }
  // signed out there is no menu: the public pages have their own header
  await page.goto("/library");
  await expect(page.locator("main h1").first()).toBeVisible({ timeout: 30_000 });
  now.visitor = { library: await page.locator("aside.sidebar").count() ? await parts(page, "menu", "aside.sidebar") : [] };
  if (process.env.MENU_PARTS_OUT) writeFileSync(`${process.env.MENU_PARTS_OUT}-${phone ? "phone" : "desktop"}.json`, JSON.stringify(now, null, 1));
  const then = JSON.parse(readFileSync("e2e/fixtures/menu-parts.json", "utf8"))[phone ? "phone" : "desktop"] as Record<string, Record<string, string[]>>;
  const gone: string[] = [];
  for (const [view, ws] of Object.entries(then)) for (const who of Object.keys(WHO)) {
    const have = now[who][view].map(line);
    for (const l of [...ws.everyone, ...ws[who]].map(plain)) {
      const as = RENAMED.find(([from]) => from.test(l))?.[1];
      const at = have.findIndex((h) => (as ? as.test(h) : h === l));
      if (at < 0) gone.push(`${who}, ${view}: ${l}`);
      else have.splice(at, 1);                // each line of the baseline needs its own part: two of a name stay two
    }
  }
  expect(gone, "parts of the menu that are gone").toEqual([]);
  expect(now.visitor.library, "a visitor has no menu, as before").toEqual([]);
});
