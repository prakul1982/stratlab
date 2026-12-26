import { worldDate, expect, test, type Page } from "@playwright/test";

// fill107 (owner, 2 Dec): Admin → System → AI: the Console's credit per Claude key ("Credit left (from Console)", "Renews at") and the
// one-time "Fill the site with AI" run: Start with a confirmation, a live progress table, Stop, the automatic run's checkbox. The API is
// answered here (no request reaches Claude); signed in as the fake database's site owner, on desktop and phone.
const session = { access_token: "admin-token", token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400,
  refresh_token: "r", user: { id: "u-admin", aud: "authenticated", email: "owner@example.com", role: "authenticated", app_metadata: {}, user_metadata: {} } };
const now = () => worldDate().getTime() / 1000;

const key = (slot: 1 | 2, extra: Record<string, unknown> = {}) => ({
  slot, variable: slot === 1 ? "ANTHROPIC_API_KEY" : "ANTHROPIC_API_KEY_2", configured: true, fingerprint: slot === 1 ? "…cAAA" : "…_wAA",
  usd: slot === 1 ? 0 : 0.55, credit_usd: slot === 1 ? 99 : 100, requests: 3, state: slot === 1 ? "active" : "standby", state_text: "",
  console_left_usd: null, console_set_at: null, renews_at: null, credit_left_usd: null, ...extra });

function aiView(credit: Record<number, { left: number; renews: number }>) {
  const k = (s: 1 | 2) => key(s, credit[s] ? { console_left_usd: credit[s].left, renews_at: credit[s].renews, credit_left_usd: credit[s].left, console_set_at: now() } : {});
  return {
    providers: [{ name: "anthropic", label: "Claude", configured: true, missing: [], key_url: "https://example.com", free: "", terms: "paid", note: "",
      variables: ["ANTHROPIC_API_KEY"], model_variable: "ANTHROPIC_MODEL", state: "ok", state_text: "Working.", result: "working",
      quota: { limited: false, reset_at: null, remaining: null, remaining_at: null }, last_ok: now() - 60, last_error: null, last_used_model: "claude-sonnet-5-5",
      pinned: null, pinned_by: null, ranked_at: now() - 3600, rank_error: null, discovered: 2, skipped: {}, probing: false, models: [], blocked: [] }],
    routes: { research: { label: "Research reads", budget_s: 60, steps: [{ provider: "anthropic", label: "Claude", model: "claude-sonnet-5-5", ready: true }] } },
    cache: { entries: 0, hits: 0, misses: 0 }, rerank_every_hours: 6, last_failure: null,
    claude: { month: "2026-12", known: true, usd: 0, cap_usd: 99, sonnet_until_usd: 75, requests: 3, input_tokens: 9000, output_tokens: 3000,
      cache_write_tokens: 0, cache_read_tokens: 0, cache_hit_share: null, refusals: 0, tier: "sonnet", resets_at: now() + 28 * 86400, models: {},
      keys: [k(1), k(2)], active_key: 1, budget_usd: 199, budget_spent_usd: 0.55 },
  };
}

const part = (queued: number, done: number, written: number, usd: number) => ({ queued, done, written, skipped: done - written, failed: 0, usd, input: written * 4000, output: written * 1500, requests: written });

function fillView(state: string, running: boolean, auto = false) {
  return {
    state, running, started_at: running || state !== "idle" ? now() - 600 : null, ended_at: running ? null : state === "idle" ? null : now() - 60,
    cap_usd: state === "idle" ? null : 166.11, reads_target: 500, part: running ? "reads" : null,
    parts: { reads: running ? part(500, 120, 96, 3.41) : part(0, 0, 0, 0), intros: part(0, 0, 0, 0), drafts: part(0, 0, 0, 0) },
    labels: { reads: "Company AI reads", intros: "Theme intros", drafts: "Weekly theme drafts" },
    usd: running ? 3.41 : 0, input: running ? 384000 : 0, output: running ? 144000 : 0, requests: running ? 96 : 0,
    last_error: null, stop_reason: state === "stopped" ? "Stopped by the owner." : null,
    room: { keys: { 1: 69.66, 2: 96.45 }, total: 166.11 }, reserve_usd: 3, default_cap_usd: 166.11, ready: null,
    auto: { on: auto, days: 2, next: { at: now() + 1.5 * 86400, until: now() + 3.5 * 86400, why: "key 1's credit renews" } },
    estimate_note: "Spend is an estimate from token counts at each model's price; the Anthropic Console shows the real balance.",
  };
}

async function open(page: Page) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, session);
  await page.goto("/admin/system/ai");
  const ask = page.getByText("What brings you here?");
  await ask.waitFor({ timeout: 4000 }).then(() => page.getByRole("button", { name: /All of it/ }).first().click()).catch(() => undefined);
  await page.getByTestId("ai-credit").locator("summary").first().click({ timeout: 30_000 });       // (R210: the form and the run are one click away)
  await expect(page.getByTestId("fill-site")).toBeVisible({ timeout: 30_000 });
  return errors;
}

test("admin: enter each Claude key's Console credit, start the fill run with a confirmation, watch it and stop it", async ({ page }, info) => {
  const sent: { path: string; body: unknown }[] = [];
  const credit: Record<number, { left: number; renews: number }> = {};
  let fill = fillView("idle", false);
  await page.route((u) => u.pathname.startsWith("/admin/ai"), async (r) => {
    const req = r.request();
    const path = new URL(req.url()).pathname;
    const body = req.method() === "POST" ? req.postDataJSON() : null;
    if (body !== null) sent.push({ path, body });
    let out: unknown;
    if (path === "/admin/ai/credit") {
      credit[body.slot] = { left: body.left_usd, renews: body.renews_at };
      out = aiView(credit);
    } else if (path === "/admin/ai/fill/start") out = fill = fillView("running", true);
    else if (path === "/admin/ai/fill/stop") out = fill = fillView("stopped", false);
    else if (path === "/admin/ai/fill/auto") out = fill = fillView(fill.state, fill.running, body.on);
    else if (path === "/admin/ai/fill") out = fill;
    else out = aiView(credit);
    await r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(out) });
  });
  const errors = await open(page);
  const box = page.getByTestId("fill-site");
  await expect(box.getByText("Claude credit from the Anthropic Console")).toBeVisible();
  // key 1: $72.66 left, renewing 6 Dec 2026 05:30 IST
  await box.getByLabel("Key 1 credit left (from Console)").fill("72.66");
  await box.getByLabel("Renews at").first().fill("2026-12-06T05:30");
  await box.getByRole("button", { name: "Save" }).first().click();
  await expect.poll(() => sent.find((s) => s.path === "/admin/ai/credit")?.body).toMatchObject({ slot: 1, left_usd: 72.66 });
  expect((sent.find((s) => s.path === "/admin/ai/credit")!.body as { renews_at: number }).renews_at).toBeGreaterThan(0);
  await expect(box.getByText("Left now: $72.66")).toBeVisible();
  // the run: the default cap is what the keys have left less $3 each
  await expect(box.getByText("Not run yet")).toBeVisible();
  await expect(box.getByText(/Empty: \$166\.11/)).toBeVisible();
  await box.getByRole("button", { name: "Start", exact: true }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByText(/spends up to \$166\.11 of Claude credit \(an estimate/)).toBeVisible();
  await dialog.getByRole("button", { name: "Start" }).click();
  await expect(box.getByText("Running", { exact: true })).toBeVisible();
  expect(sent.find((s) => s.path === "/admin/ai/fill/start")?.body).toEqual({ reads: 500 });
  const table = box.getByRole("table", { name: "Fill the site: progress per part" });
  await expect(table.getByRole("row")).toHaveCount(4);
  await expect(table.getByText("$3.41")).toBeVisible();
  await expect(box.getByText(/Spent by the run: \$3\.41 of a \$166\.11 cap/)).toBeVisible();
  await expect(box.getByText(/the Anthropic Console shows the real balance/)).toBeVisible();
  await page.screenshot({ path: info.outputPath("fill-running.png"), fullPage: false });
  await box.getByRole("button", { name: "Stop" }).click();
  await expect(box.getByText("Stopped by the owner.")).toBeVisible();
  await expect(box.getByRole("button", { name: "Start again (carries on)" })).toBeVisible();
  // the automatic run, off by default
  const auto = box.getByLabel("Use leftover credit automatically 2 days before each renewal");
  await expect(auto).not.toBeChecked();
  await auto.click();                                                  // saved, then shown as the server answers
  await expect(auto).toBeChecked();
  await expect(box.getByText(/Next automatic run: from/)).toBeVisible();
  expect(sent.some((s) => s.path === "/admin/ai/fill/auto" && (s.body as { on: boolean }).on === true)).toBe(true);
  expect(errors, "uncaught errors in the page").toEqual([]);
  const { scroll, width } = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, width: window.innerWidth }));
  expect(scroll, "the page scrolls sideways").toBeLessThanOrEqual(width + 1);
  const text = await page.locator("main").innerText();
  for (const bad of [/\bNaN\b/, /\bundefined\b/, /\[object Object\]/, /\bInfinity\b/]) expect(text, `"${bad}" on the page`).not.toMatch(bad);
});
