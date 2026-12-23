/* Product analytics (PostHog): which features get used, as a funnel from sign-up to payment.
 *
 * Off until POSTHOG_KEY is in config.js (or VITE_POSTHOG_KEY at build time): with no key nothing is downloaded and
 * nothing is sent. With a key, posthog-js is fetched after the page has drawn, and only if the browser doesn't ask
 * not to be tracked. No session recordings, no autocapture of clicks or inputs, no surveys or remote scripts.
 * People are identified by their internal user id only; event properties pass an allowlist, so an email, a name,
 * a symbol or an amount can't slip in from a call site. Addresses lose their query string and anything that looks
 * like an id or a share token. */

// the slim build: capture and identify only, no recorder, surveys or other add-ons (about a third of the full size)
import type { PostHog } from "posthog-js/dist/module.slim.no-external";

import { markSignup } from "./track";
import { accountPending, accountSettled, analyticsOff, doNotTrack, setAccountInternal, whenAccountSettled } from "./analyticsGate";

type Value = string | number | boolean | null | undefined;
export type Props = Record<string, Value>;

/** The only properties an event may carry: short words (a region, a plan, where it came from) ... */
const WORDS = new Set(["region", "plan", "period", "focus", "level", "kind", "source", "channel", "method", "tf", "medium", "campaign", "remind", "tried", "due"]);
/** ... and counts. Never money, prices or quantities. */
const COUNTS = new Set(["count", "filters", "rows", "matched", "results", "stocks", "secs", "scroll_pct"]);   // perf159: time on the tax page, how far down
const WORD = /^[a-z][a-z0-9_-]{0,23}$/i;

/** Drop every property that isn't on the allowlist or doesn't look like what it should be. */
export function cleanProps(props?: Props | null): Record<string, string | number | boolean> {
  const out: Record<string, string | number | boolean> = {};
  for (const [k, v] of Object.entries(props ?? {})) {
    if (WORDS.has(k) && typeof v === "string" && WORD.test(v) && !v.includes("@")) out[k] = v;
    else if (WORDS.has(k) && typeof v === "boolean") out[k] = v;
    else if (COUNTS.has(k) && typeof v === "number" && Number.isInteger(v) && v >= 0 && v < 1e6) out[k] = v;
  }
  return out;
}

/** A page address with nothing personal in it: no query or hash, and ids and share tokens replaced.
 *  Company routes keep their symbol (/research/IN/RELIANCE), which is public information. */
export function maskPath(path: string): string {
  const p = (path || "/").split(/[?#]/)[0] || "/";
  if (/^\/(verdict|v|c)\//.test(p)) return p.replace(/^(\/\w+\/).*$/, "$1:token");
  return p.split("/").map((seg) => (
    /@/.test(seg) ? ":hidden"
      : /^[0-9a-f-]{16,}$/i.test(seg) || (seg.length >= 12 && /\d/.test(seg) && /[a-z]/.test(seg) && !/^[A-Z0-9&_.-]+$/.test(seg)) ? ":id"
        : seg)).join("/");
}

/** A full address the same way: the origin and a masked path; anything else (a referrer from another site) is cut
 *  to its origin. */
function maskUrl(url: unknown): unknown {
  if (typeof url !== "string" || !url) return url;
  try {
    const u = new URL(url);
    return typeof location !== "undefined" && u.origin === location.origin ? u.origin + maskPath(u.pathname) : u.origin;
  } catch { return null; }
}

type Cfg = { key: string; host: string };

/** The key and host from config.js, else from the build; null when analytics is off. */
function analyticsConfig(): Cfg | null {
  const w = typeof window === "undefined" ? undefined : window.STRATLAB_CONFIG;
  let env: Record<string, string | undefined> = {};
  try { env = (import.meta as unknown as { env?: Record<string, string | undefined> }).env ?? {}; } catch { /* not built by Vite */ }
  const key = (w?.POSTHOG_KEY || env.VITE_POSTHOG_KEY || "").trim();
  if (!key) return null;
  const host = (w?.POSTHOG_HOST || env.VITE_POSTHOG_HOST || "https://us.i.posthog.com").trim().replace(/\/+$/, "");
  return { key, host };
}

/** Where the owner reads the numbers: the PostHog app for the same region as the host. */
export function analyticsDashboard(): string | null {
  const c = analyticsConfig();
  if (!c) return null;
  // the site's own address that forwards to PostHog (vercel.json /ingest, T4) is the US project's
  return /us\.i\.posthog\.com/.test(c.host) || c.host.startsWith("/") ? "https://us.posthog.com" : /eu\.i\.posthog\.com/.test(c.host) ? "https://eu.posthog.com" : c.host;
}

export { doNotTrack };

// conv101 (T2): ?internal=1 marks this device as StratLab's own (left out of analytics from now on), ?internal=0 undoes it; ?from=… on a
// link from a page the server draws is kept for the sign-up (lib/analyticsGate.ts)
// (lib/analyticsExtras, asked for only when the address carries either; an event before it is here is dropped by before_send once the mark is set)
if (typeof location !== "undefined" && /[?&](internal|from)=/.test(location.search)) {
  import("./analyticsExtras").then((m) => { m.readInternalSwitch(); m.rememberFrom(); }).catch(() => undefined);
}

/* ---------- the client, loaded once on demand ---------- */
let ph: PostHog | null = null;
let loading: Promise<PostHog | null> | null = null;
const queue: ((p: PostHog) => void)[] = [];
let context: { backtests?: number; newAccount?: boolean } = {};

/** Strip anything address-shaped down to its masked form, on every event (the library's own ones included). */
function scrub<T extends { properties?: Record<string, unknown>; $set?: Record<string, unknown>; $set_once?: Record<string, unknown> } | null>(ev: T): T {
  if (!ev) return ev;
  for (const bag of [ev.properties, ev.$set, ev.$set_once]) {
    if (!bag) continue;
    for (const k of Object.keys(bag)) {
      if (/_url$|referrer$/.test(k)) bag[k] = maskUrl(bag[k]);
      else if (/pathname$/.test(k)) bag[k] = typeof bag[k] === "string" ? maskPath(bag[k] as string) : bag[k];
      else if (/^\$?title$|email|^\$?name$/i.test(k)) delete bag[k];
    }
  }
  return ev;
}

function load(): Promise<PostHog | null> {
  const cfg = analyticsConfig();
  if (!cfg || analyticsOff()) return Promise.resolve(null);
  loading ??= new Promise<void>((ok) => {
    // after the first paint, when the browser is idle: analytics never slows the page down
    const idle = (window as Window & { requestIdleCallback?: (f: () => void, o?: { timeout: number }) => void }).requestIdleCallback;
    if (idle) idle(() => ok(), { timeout: 3000 }); else setTimeout(ok, 1500);
  }).then(() => import("posthog-js/dist/module.slim.no-external")).then(({ default: posthog }) => {
    posthog.init(cfg.key, {
      api_host: cfg.host,
      autocapture: false, capture_pageview: false, capture_pageleave: false, rageclick: false,
      capture_dead_clicks: false, capture_heatmaps: false, capture_exceptions: false, capture_performance: false,
      disable_session_recording: true, disable_surveys: true, disable_web_experiments: true,
      disable_product_tours: true, disable_conversations: true,
      disable_external_dependency_loading: true, advanced_disable_flags: true,
      disable_compression: true,          // plain JSON, so what is sent can be read in the browser's network panel
      respect_dnt: true, mask_personal_data_properties: true, mask_all_text: true, mask_all_element_attributes: true,
      person_profiles: "identified_only", persistence: "localStorage",
      // an account the server marks as StratLab's own can sign in after the library loaded: nothing more is sent from then on
      before_send: (ev) => (analyticsOff() ? null : scrub(ev)),
    });
    ph = posthog;
    flush();
    return posthog;
  }).catch(() => null);
  return loading ?? Promise.resolve(null);
}

/** What waited goes to the loaded client, once the account's answer is here (R205): an answer that turns analytics off drops it all. */
function flush() {
  whenAccountSettled(() => {
    if (!ph) return;
    const waiting = queue.splice(0);
    if (analyticsOff()) return;
    waiting.forEach((f) => { try { f(ph as PostHog); } catch { /* one bad call doesn't stop the rest */ } });
  });
}

/** Run something on the client once it's loaded and the signed-in account's answer is here; nothing at all when analytics is off. */
function withClient(f: (p: PostHog) => void) {
  try {
    if (ph && !accountPending()) { f(ph); return; }
    if (!analyticsConfig() || analyticsOff()) return;
    if (queue.length < 100) queue.push(f);
    if (ph) flush(); else void load();
  } catch { /* analytics never breaks the app */ }
}

/** Record a product event: `track("backtest run", { region: "IN" })`. Never throws, and does nothing without a key. */
export function track(event: string, props?: Props | null) {
  const clean = cleanProps(props);
  withClient((p) => p.capture(event, clean));
}

/** perf159 (owner, 9 Dec: "do the ad's visitors leave because the page is slow?"): one event as the visitor leaves the page (it is hidden or
 * closed), with what `props` says then (seconds on the page, how far down they read), sent by the browser's beacon so it survives the page
 * closing. Only once the analytics library has loaded (it waits for the browser to be idle, up to 3 s): an earlier leave is not counted,
 * as no other event is. Returns the clean-up for the listeners. */
export function trackLeave(event: string, props: () => Props): () => void {
  let sent = false;
  const fire = () => {
    if (sent || document.visibilityState !== "hidden" || !ph) return;
    sent = true;
    try { ph.capture(event, cleanProps(props()), { send_instantly: true, transport: "sendBeacon" }); } catch { /* analytics never breaks the app */ }
  };
  const hide = () => { if (document.visibilityState === "hidden") fire(); };
  document.addEventListener("visibilitychange", hide);
  window.addEventListener("pagehide", fire);
  return () => { document.removeEventListener("visibilitychange", hide); window.removeEventListener("pagehide", fire); };
}

/** A page was opened (called on every route change). */
export function pageview(path: string) {
  const masked = maskPath(path);
  withClient((p) => p.capture("$pageview", { $current_url: location.origin + masked, $pathname: masked }));
}

/** Tie this browser's events to the signed-in account, by its internal id only. The plan rides along on every event.
 *  `backtests` (this month) and `createdAt` stay in this file, to tell a first backtest from the rest. */
export function identify(userId: string, o: { plan?: string | null; backtests?: number; createdAt?: string | null; internal?: boolean } = {}) {
  if (!userId) return;
  if (o.internal) { setAccountInternal(true); accountSettled(); return; }     // StratLab's own account (the server says so): nothing is sent, ever
  const age = o.createdAt ? Date.now() - new Date(o.createdAt).getTime() : NaN;
  context = { backtests: o.backtests, newAccount: age < 31 * 86_400_000 };
  // the account first, then what waited for it: its events carry its id
  queue.unshift((p) => {
    if (p.get_distinct_id() !== userId) p.identify(userId);
    if (o.plan && WORD.test(o.plan)) p.register({ plan: o.plan });
  });
  accountSettled();
  if (ph) flush(); else if (analyticsConfig() && !analyticsOff()) void load(); else queue.length = 0;
}

/** An error's message with nothing personal in it: addresses, links, ids, tokens, amounts and phone-like numbers, and
 *  a quoted symbol ('RELIANCE') masked, 200 characters at most. */
export function cleanError(text: unknown): string {
  return String(text ?? "")
    .replace(/https?:\/\/[^\s"')]+/g, (u) => String(maskUrl(u) ?? ":url"))
    .replace(/[^\s@"'<>]+@[^\s@"'<>]+/g, ":email")
    .replace(/\bBearer\s+\S+/gi, "Bearer :token")
    .replace(/\b[\w-]{8,}\.[\w-]{8,}\.[\w-]{8,}\b/g, ":token")                 // a JWT
    .replace(/\b[0-9a-f]{8}-[0-9a-f-]{20,}\b|\b[0-9a-f]{16,}\b/gi, ":id")
    .replace(/\b(?=[\w-]*\d)[\w-]{20,}\b/g, ":token")                         // a long key with digits in it
    .replace(/\+?\d[\d ,.]{3,}\d/g, (m) => (m.replace(/\D/g, "").length >= 5 ? ":n" : m))   // 12,34,567.89 · 98765 43210
    .replace(/\b\d{6,}\b/g, ":n")
    .replace(/'[A-Z][A-Z0-9&-]{2,}'/g, "':sym'")
    .slice(0, 200);
}

const errorsSeen = new Set<string>();

/** A crash in the browser, to PostHog's error tracking: its type, the cleaned message, how it was caught and the masked
 *  page. Each distinct error once, and at most 10 a page load; nothing at all without a key. */
export function trackError(err: unknown, how: "window" | "promise" | "page") {
  const e = err as { name?: unknown; message?: unknown } | null | undefined;
  const type = typeof e?.name === "string" && WORD.test(e.name) ? e.name : "Error";
  const value = cleanError(e && typeof e === "object" && "message" in e ? e.message : err);
  const key = `${type}:${value}`;
  if (errorsSeen.has(key) || errorsSeen.size >= 10) return;
  errorsSeen.add(key);
  const page = typeof location === "undefined" ? "" : maskPath(location.pathname);
  withClient((p) => p.capture("$exception", {
    $exception_list: [{ type, value, mechanism: { handled: how === "page", synthetic: false } }],
    $exception_type: type, $exception_message: value, $exception_source: how, $pathname: page,
  }));
}

// lib/sentry hands crashes over through the window, so it never imports this file; the ones it kept waiting go now
if (typeof window !== "undefined") {
  window.__stratlabCrash = (err, how) => trackError(err, how);
  for (const [err, how] of window.__stratlabCrashes?.splice(0) ?? []) trackError(err, how);
}

/** Signed out: forget the account, so the next person on this browser starts fresh. */
export function resetAnalytics() {
  context = {};
  if (ph) { try { ph.reset(); } catch { /* ignore */ } }
}

/** A backtest finished: also "first backtest run" when it's the account's first one this month on a new account. */
export function trackBacktest(source: string) {
  if (context.newAccount && context.backtests === 0) track("first backtest run", { source });
  if (typeof context.backtests === "number") context.backtests += 1;
  track("backtest run", { source });
}

/** A new account's first sign-in on this browser (made in the last day): the server records "signed up" once per account (T3: our own API,
 *  which an ad blocker doesn't drop, with where the visit came from: ?from=stock|theme|blog…), and the Meta Pixel's CompleteRegistration
 *  follows when the server says this was the account's first. Nothing at all when this browser is left out of analytics. */
export function trackSignup(userId: string, createdAt: string | null | undefined, report: (from: string | null) => Promise<{ first?: boolean } | null | undefined>) {
  if (!createdAt || Date.now() - new Date(createdAt).getTime() > 86_400_000 || analyticsOff()) return;
  const key = "stratlab.signedup";
  try { if (localStorage.getItem(key) === userId) return; } catch { /* storage off */ }
  void import("./analyticsExtras").then((m) => report(m.signupFrom())).then((r) => {
    try { localStorage.setItem(key, userId); } catch { /* storage off */ }
    if (r?.first) markSignup();          // the Meta Pixel's CompleteRegistration, if the visitor allowed it (lib/track.ts)
  }).catch(() => undefined);
}
