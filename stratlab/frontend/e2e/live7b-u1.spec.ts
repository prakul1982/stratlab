import { expect, test, type Page } from "@playwright/test";
import { open, sane, sessionAs } from "./pages-kit";
import { holdingsList } from "./calm-kit";

// LIVE7B (12 Nov review of Release 41), lane u1: the app's general layout fixes checked in the browser. Each test sets its own width, so it is
// the same on the desktop and phone projects.
const BASIC = sessionAs("basic-token", "u-basic", "basic@example.com");
const ADS_ON = { ADS_ENABLED: "true", ADSENSE_CLIENT: "ca-pub-1234567890123456", ADSENSE_SLOT_PUBLIC: "1111111111", ADSENSE_SLOT_AI: "2222222222", CLARITY_PROJECT_ID: "abc123def4" };

async function adsOn(page: Page) {
  await page.route(/connect\.facebook\.net|clarity\.ms|googlesyndication/, (r) => r.fulfill({ status: 200, contentType: "text/javascript", body: "" }));
  await page.route(/\/config\.js(\?|$)/, async (r) => {
    const real = await (await r.fetch()).text();
    await r.fulfill({ status: 200, contentType: "text/javascript", body: `${real}\nObject.assign(window.STRATLAB_CONFIG, ${JSON.stringify(ADS_ON)});\n` });
  });
}

/** What shows through the question's box: every element drawn at a grid of points over it that is neither the question, inside it, nor one
 * of the boxes it sits in. Empty when the question covers nothing. */
async function under(page: Page): Promise<string[]> {
  return page.evaluate(() => {
    const c = document.querySelector("[data-testid=consent]")!;
    const r = c.getBoundingClientRect();
    const hits = new Set<string>();
    for (let i = 1; i < 12; i++) for (let j = 1; j < 4; j++) {
      const x = r.left + (r.width * i) / 12, y = r.top + (r.height * j) / 4;
      for (const e of document.elementsFromPoint(x, y)) {
        if (c.contains(e) || e.contains(c)) continue;
        hits.add(`${e.tagName.toLowerCase()}.${String(e.className).split(" ")[0]} "${(e.textContent ?? "").trim().slice(0, 24)}"`);
      }
    }
    return [...hits];
  });
}

// LIVE7B-006: the analytics question was a bar along the window's foot, over the Markets tiles at 1440 and the P&L card on a phone
for (const width of [1440, 390]) {
  test(`the analytics question covers nothing, signed in and out, and the side menu never moves, at ${width}px (LIVE7B-006)`, async ({ page }) => {
    await page.setViewportSize({ width, height: width < 500 ? 844 : 900 });
    await adsOn(page);
    const errors = await open(page, "/mine", "Markets", BASIC);
    const ask = page.getByTestId("consent");
    await expect(ask).toBeVisible({ timeout: 30_000 });
    for (const y of [0, 400, 1200]) {                                   // at the top, and scrolled: nothing is ever under it
      await page.evaluate((y) => window.scrollTo(0, y), y);
      if (await ask.isVisible() && (await ask.boundingBox())!.y + 10 < page.viewportSize()!.height) expect(await under(page), `under the question, scrolled ${y}`).toEqual([]);
    }
    await page.evaluate(() => window.scrollTo(0, 0));
    expect(Math.round((await page.locator(".shell").boundingBox())!.y)).toBe(0);
    if (width > 900) expect(Math.round((await page.locator(".sidebar").boundingBox())!.y), "the side menu starts at the top").toBe(0);
    // Do Not Track and Global Privacy Control are kept as they were: the question is not asked
    await sane(page, errors);
    await ask.getByRole("button", { name: "No thanks" }).click();
    await expect(ask).toHaveCount(0);
  });

  test(`a visitor's analytics question covers nothing at ${width}px (LIVE7B-006)`, async ({ page }) => {
    await page.setViewportSize({ width, height: width < 500 ? 844 : 900 });
    await adsOn(page);
    await page.route("**/*", (r) => {
      const host = new URL(r.request().url()).hostname;
      return host === "127.0.0.1" || host === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
    });
    for (const path of ["/", "/start"]) {
      await page.goto(path);
      const ask = page.getByTestId("consent");
      await expect(ask).toBeVisible({ timeout: 30_000 });
      await page.waitForTimeout(500);
      expect(await under(page), path).toEqual([]);
    }
  });
}

test("with Do Not Track the analytics question is not asked, as before (LIVE7B-006)", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await adsOn(page);
  await page.addInitScript(() => Object.defineProperty(Navigator.prototype, "globalPrivacyControl", { get: () => true }));
  await open(page, "/mine", "Markets", BASIC);
  await page.waitForTimeout(800);
  await expect(page.getByTestId("consent")).toHaveCount(0);
});


// LIVE7B-007: a panel kept open under the guest's key showed while the account loaded, then went (the person's own was shut), and its
// button took focus on every page load: the first Tab left the page and the skip links were skipped
test("the Markets button never takes focus as a page loads; the first Tab is the skip link (LIVE7B-007)", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.addInitScript(() => {
    localStorage.setItem("stratlab.watch.layout.guest", JSON.stringify({ open: true, mode: "dock", w: 380, h: 560 }));
    localStorage.setItem("stratlab.watch.layout.u-basic", JSON.stringify({ open: false, mode: "dock", w: 380, h: 560 }));
  });
  for (const path of ["/mine", "/invest"]) {
    await open(page, path, path === "/mine" ? "Markets" : "Invest home", BASIC);
    await page.waitForTimeout(1500);
    await expect(page.getByTestId("markets-launch")).toBeVisible();
    await expect(page.getByTestId("markets-launch")).not.toBeFocused();
    await page.keyboard.press("Tab");
    await expect(page.getByRole("link", { name: "Skip to content" })).toBeFocused();
  }
  // closing the panel from inside it still gives focus back to the button
  await page.getByTestId("markets-launch").click();
  await page.getByTestId("market-watch").getByRole("button", { name: "Close Market Watch" }).click();
  await expect(page.getByTestId("markets-launch")).toBeFocused();
});

// LIVE7B-008: /login opened a dialog "Sign in to StratLab" over a page with the same h1 and a subtitle saying it again, and a lower band with a
// third Google button: one sign-in panel now, the heading said once, one button
for (const width of [1440, 390]) {
  test(`/login and /signup are one sign-in panel with one Google button at ${width}px (LIVE7B-008)`, async ({ page }) => {
    await page.setViewportSize({ width, height: width < 500 ? 844 : 900 });
    for (const [path, h] of [["/login", "Sign in to StratLab"], ["/signup", "Sign up for StratLab"]]) {
      await page.goto(path);
      await expect(page.getByRole("heading", { level: 1, name: h })).toBeVisible({ timeout: 30_000 });
      await page.waitForTimeout(600);
      await expect(page.getByRole("dialog"), path).toHaveCount(0);
      await expect(page.getByRole("button", { name: /Continue with Google|Sign in/ }).filter({ visible: true }), path).toHaveCount(1);
      const text = await page.locator("main").innerText();
      expect(text.split(h).length - 1, `${path}: the heading said once`).toBe(1);
      await expect(page.getByRole("link", { name: "Privacy policy" }).first()).toBeVisible();
    }
  });
}

// LIVE7B-010: on a phone a company page's "Last quarters" table was 805px in a 322px card, and Key numbers stayed four-column tables (a basis
// wrapping to seven lines, "₹11,808 cr" broken over two)
test("a company page's quarters and Key numbers fit a phone: no sideways table, each value on one line (LIVE7B-010)", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  // (changed on purpose, 30 Dec 2026, the company page's redesign: the quarters stand under Sales and profit, their unit said once under the table, and every key number is a box that opens: both asked for in the address)
  const errors = await open(page, "/research/IN/TCS?part=trend", "Sales and profit");
  const q = page.locator("#co-quarters");
  await q.scrollIntoViewIfNeeded();
  await expect(q).toBeVisible({ timeout: 30_000 });
  await expect(q.getByRole("table").or(q.locator(".pt-cards, table")).first()).toBeVisible();
  const wide = await q.evaluate((e) => [e, ...Array.from(e.querySelectorAll("*"))].filter((x) => getComputedStyle(x).overflowX !== "visible" && x.scrollWidth > x.clientWidth + 1 && x.clientWidth > 40).map((x) => `${x.className}: ${x.scrollWidth} in ${x.clientWidth}`));
  expect(wide, "the quarters table scrolls sideways").toEqual([]);
  await expect(page.getByText(/^Money in ₹/).first()).toBeVisible();                       // the unit is still said
  await sane(page, errors);
  await page.goto("/research/IN/TCS?open=co-every");
  await expect(page.locator(".inv-mt").first()).toBeVisible({ timeout: 30_000 });
  const bad = await page.locator(".inv-mt").evaluateAll((els) => els.flatMap((g) => {
    const out: string[] = [];
    const wrap = g.querySelector(".k-tbl-wrap") as HTMLElement;
    if (wrap.scrollWidth > wrap.clientWidth + 1) out.push(`${g.textContent?.slice(0, 20)}: ${wrap.scrollWidth} in ${wrap.clientWidth}`);
    for (const v of Array.from(g.querySelectorAll("td:nth-child(2)")) as HTMLElement[]) {
      const lh = parseFloat(getComputedStyle(v).lineHeight) || 20;
      if (v.getBoundingClientRect().height > lh * 1.6) out.push(`value "${v.textContent}" on ${Math.round(v.getBoundingClientRect().height)}px`);
    }
    for (const b of Array.from(g.querySelectorAll("td:nth-child(3)")) as HTMLElement[]) {
      const lh = parseFloat(getComputedStyle(b).lineHeight) || 20;
      if (b.getBoundingClientRect().height > lh * 3.5) out.push(`basis "${b.textContent?.slice(0, 30)}" on ${Math.round(b.getBoundingClientRect().height / lh)} lines`);
    }
    return out;
  }));
  expect(bad).toEqual([]);
  await expect(page.locator(".inv-mt-title").first()).toBeVisible();              // each group keeps its name
  await sane(page, errors);
  // a wide window keeps the tables
  await page.setViewportSize({ width: 1440, height: 900 });
  await expect(page.locator(".inv-mt thead th").first()).toBeVisible();
  await expect(page.locator(".inv-mt-title").first()).toBeHidden();
});

// LIVE7B-011: Net worth's history: no negative label though the line went to −₹7.7 L; the points one step apart whatever the dates; the
// line stopping at the last snapshot, not today; "5 snapshots" said three times
test("Net worth's history is placed by date, names its negative side, ends today, and says the snapshot count once (LIVE7B-011)", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const H = [["2026-09-01", 2_100_000], ["2026-09-03", 1_800_000], ["2026-09-28", -400_000], ["2026-10-01", -770_000], ["2026-10-05", -600_000]] as const;
  await page.route(/\/money\/net-worth(\?.*)?$/, async (r) => {
    if (r.request().method() !== "GET" || r.request().url().includes("live=") || r.request().resourceType() === "document") return r.fallback();
    const real = await (await r.fetch()).json();
    real.history = H.map(([d, net]) => ({ d, net, assets: Math.max(net, 0) + 4_000_000, liabilities: 4_000_000 - Math.min(net, 0), why: "change" }));
    real.history_allowed = true; real.history_count = H.length;
    real.totals = { ...real.totals, net: -650_000 };
    await r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(real) });
  });
  const errors = await open(page, "/money/net-worth?open=history", "Where you stand");          // (changed on purpose, Release 241, the owner's calm rule: the chart is under the picture; the address opens it)
  const chart = page.getByTestId("networth-chart");
  await chart.scrollIntoViewIfNeeded();
  await expect(chart).toBeVisible({ timeout: 30_000 });
  const ticks = await chart.locator("text.ch-tick").allTextContents();
  expect(ticks.some((t) => /^[−-]₹/.test(t)), `a negative label among ${ticks}`).toBe(true);
  // the line's points: placed by date, and one more than the snapshots (today's total)
  const xs = await chart.locator("path.ch-line").first().evaluate((e) => (e.getAttribute("d") ?? "").split(/[ML]/).filter(Boolean).map((p) => Number(p.split(",")[0])));
  expect(xs.length).toBe(H.length + 1);
  const days = [...H.map(([d]) => Date.parse(d)), Date.parse(await page.evaluate(() => new Date().toISOString().slice(0, 10)))];
  const per = (xs[xs.length - 1] - xs[0]) / (days[days.length - 1] - days[0]);
  for (let i = 1; i < xs.length; i++) expect(Math.abs((xs[i] - xs[i - 1]) - (days[i] - days[i - 1]) * per), `gap ${i}`).toBeLessThan(3);
  await expect(page.getByText("the line ends today at the total above")).toBeVisible();
  const text = await page.locator("main").innerText();
  expect(text.match(/\b5 snapshots\b/g)?.length ?? 0, "the count said once").toBe(1);
  await sane(page, errors);
});

// LIVE7B-014: the Trade, Invest, Money and notebooks homes repeated the side menu as tables at their foot ("More you can do · 13 tools",
// "Elsewhere in StratLab", "9 tools", "19 tools"), and Trade home said the first steps again as a 380px checklist. LIVE7B-027: the one line
// of first steps was a full-width card with half of it empty
test("the homes don't repeat the side menu; the first steps are one short line (LIVE7B-014, LIVE7B-027)", async ({ page, request }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const API = process.env.E2E_API ?? "http://127.0.0.1:8765";
  const auth = { Authorization: "Bearer basic-token" };
  await request.put(`${API}/me/prefs`, { headers: auth, data: { level: "some", focus: "both" } });
  await request.put(`${API}/me/first-steps`, { headers: auth, data: { dismissed: false } });
  for (const [path, ready] of [["/trade", "See if it ever worked"], ["/invest", "Invest home"], ["/money", "Your money"], ["/notebooks", "Your notebooks"]]) {
    await open(page, path, ready, BASIC);
    await page.waitForTimeout(800);
    await expect(page.getByTestId("more-tools"), path).toHaveCount(0);
    await expect(page.getByText("Elsewhere in StratLab"), path).toHaveCount(0);
    const steps = page.locator(".first-steps");
    if (await steps.count()) {
      await expect(steps, path).toHaveClass(/fs-compact/);
      // (updated on purpose, LIVE11B-009: one slim row across the page, its middle the steps-done bar, the list only on a click; the card as
      // wide as its words left the rest of its row empty)
      await expect(steps.locator("ol"), `${path}: no checklist until asked`).toHaveCount(0);
      const [s, m] = [(await steps.boundingBox())!, (await page.locator("#main .page").boundingBox())!];
      expect(s.width, `${path}: the row runs across the page`).toBeGreaterThan(m.width * 0.95);
      expect(s.height, `${path}: one slim row`).toBeLessThan(80);
      await steps.getByRole("button", { name: /^All \d steps$/ }).click();
      await expect(steps.locator("ol li"), `${path}: the list on a click`).not.toHaveCount(0);
      await steps.getByRole("button", { name: "Fewer" }).click();
    }
  }
  await expect(page.locator(".sidebar").getByRole("link").first()).toBeVisible();
});

// LIVE7B-013: with holdings, "Import from your broker" and "Pick your broker" (about 420px) came before the person's own figures, and
// "Download CSV" sat alone on a line under the Positions header
// (changed on purpose, Release 246, the calm rule: the figures lead with their picture, the import is a box under its button in the title row,
// taking no room of its own, and the positions with their CSV are behind Picture | List)
test("Holdings shows the person's own figures first, the import in the title row, and the CSV in the Positions header (LIVE7B-013)", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const errors = await open(page, "/holdings", "What you own");
  await expect(page.locator("#h-import")).toHaveCount(0);
  await expect(page.locator(".calm-actions").getByTestId("holdings-import")).toBeVisible();
  expect((await page.getByTestId("holdings-value").boundingBox())!.y, "the figures start on the first screen").toBeLessThan(700);
  await holdingsList(page);
  const pos = page.locator("#h-positions");
  const csv = pos.locator("[data-csv]");
  await expect(csv).toHaveCount(1);
  const head = (await pos.locator(".k-card-head, .card-head").first().boundingBox())!, b = (await csv.boundingBox())!;
  expect(b.y + b.height / 2, "the CSV button is in the header row").toBeLessThan(head.y + head.height + 2);
  await sane(page, errors);
});

// LIVE7B-012: layout shift on load was 0.30 on /trade, 0.28 /options, 0.25 /library, 0.23-0.26 /mine (cards and tiles arriving late and
// moving what was under them). The server's answers arrive late and out of order here, as on the live site; each page stays under 0.1, and
// My space's market tiles hold their height while their levels are read (a 64px tile grew to 167px and moved every card under it)
test("pages hold still while late answers arrive: layout shift under 0.1, market tiles at their final height (LIVE7B-012)", async ({ page }) => {
  test.setTimeout(300_000);
  const API = new URL(process.env.E2E_API ?? "http://127.0.0.1:8765");
  const over: string[] = [];
  for (const path of ["/trade", "/options", "/library", "/mine"]) {
    const p = await page.context().newPage();
    await p.setViewportSize({ width: 1440, height: 900 });
    let n = 0;
    await p.route("**/*", (r) => {
      const u = new URL(r.request().url());
      if (u.host === API.host) return new Promise((ok) => setTimeout(ok, /\/chart\//.test(u.pathname) ? 3000 : 300 + ((n++ * 700) % 2600))).then(() => r.fallback());
      return u.hostname === "127.0.0.1" || u.hostname === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
    });
    await p.addInitScript((s) => {
      try { localStorage.clear(); localStorage.setItem("stratlab.tour.v1", "1"); localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); } catch { /* none */ }
      const w = window as unknown as { __cls: number };
      w.__cls = 0;
      new PerformanceObserver((l) => { for (const e of l.getEntries() as unknown as { value: number; hadRecentInput: boolean }[]) if (!e.hadRecentInput) w.__cls += e.value; }).observe({ type: "layout-shift", buffered: true });
    }, BASIC);
    await p.goto(path);
    let tiles: number[] = [];
    if (path === "/mine") {
      await p.locator(".mine-mkt").first().waitFor({ timeout: 30_000 });
      tiles = await p.locator(".mine-mkt").evaluateAll((els) => els.map((e) => Math.round(e.getBoundingClientRect().height)));
    }
    await p.waitForTimeout(8000);
    if (path === "/mine") {
      const after = await p.locator(".mine-mkt").evaluateAll((els) => els.map((e) => Math.round(e.getBoundingClientRect().height)));
      expect(Math.abs(Math.max(...after) - Math.max(...tiles)), `tiles ${tiles} while read, ${after} once read`).toBeLessThanOrEqual(4);
    }
    const cls = await p.evaluate(() => (window as unknown as { __cls: number }).__cls);
    if (cls >= 0.1) over.push(`${path}: ${cls.toFixed(3)}`);
    await p.close();
  }
  expect(over, over.join("\n")).toEqual([]);
});

// The low ones: LIVE7A-021 (a visitor's plan cards 48px in from the phone's gutter), LIVE7B-021 (the screen results and Download CSV flush to
// the card's edge), LIVE7B-017 (a one-line download note centred beside two-line ones), LIVE7B-026 (Pro listed "Tax tools" though Basic has
// its dividends)
test("plan cards on a phone use the gutter, screens keep the card's padding, a download's words stand in its middle, Pro names what it adds (LIVE7A-021, LIVE7B-017, 021, 026)", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.route("**/*", (r) => { const h = new URL(r.request().url()).hostname; return h === "127.0.0.1" || h === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" }); });
  await page.goto("/plans");
  const card = page.locator(".lp-price").first();
  await expect(card).toBeVisible({ timeout: 30_000 });
  expect(Math.round((await card.boundingBox())!.x), "the plan card on the 16px gutter").toBeLessThanOrEqual(17);
  await expect(page.locator(".lp-price").filter({ hasText: "Pro" }).last()).toContainText("Advance tax, long-term exemption");
  await page.unrouteAll({ behavior: "ignoreErrors" });
  await page.setViewportSize({ width: 1440, height: 900 });
  const errors = await open(page, "/research/screens?show=list", "companies match");
  const res = page.locator("section.k-card").filter({ has: page.getByRole("heading", { name: /companies match/ }) });      // (changed on purpose, 30 Dec 2026, the Screener as approved: the count heads the results' card, which was "Every match")
  const csv = res.locator("[data-csv]");
  await expect(csv).toBeVisible({ timeout: 30_000 });
  const [c, b] = [(await res.boundingBox())!, (await csv.boundingBox())!];
  expect(c.x + c.width - (b.x + b.width), "the CSV button keeps the card's padding").toBeGreaterThanOrEqual(16);
  await page.goto("/money/itr");
  const dl = page.locator(".k-downloads .btn > span");
  await expect(dl.first()).toBeVisible({ timeout: 30_000 });
  // (changed on purpose, 30 Dec 2026, the owner: "everything is center aligned": the words were held level at the top, with a one-line note's box empty under them; now each box's
  // words stand in its middle, with its icon and its arrow)
  const off = await dl.evaluateAll((els) => els.flatMap((e) => { const m = (x: Element) => { const r = x.getBoundingClientRect(); return (r.top + r.bottom) / 2; }; const b = e.closest(".btn")!; return [e, ...b.querySelectorAll(":scope > .kb-ic, :scope > svg")].map((x) => Math.round(Math.abs(m(x) - m(b)))); }));
  expect(Math.max(...off), `everything in a download box on its middle ${off}`).toBeLessThanOrEqual(2);
  await sane(page, errors);
});
