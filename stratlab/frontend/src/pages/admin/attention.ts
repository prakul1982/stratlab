import type { HealthState } from "../../components/kit";
import { IST, ago, dateOnly, fmtDate, istToday, plainDates, quoteAt } from "../../lib/format";
import { aiCountText } from "../../lib/connection";
import { reconnectAt } from "../../lib/dataBack";
import type { AIRow, AutofixStatus, InvoiceSeller, JobRow, Overview, Reported, SocialRow, SourceRow } from "./AdminContext";
import { jobLight, notRun } from "./jobsView";
import { moved, placeAt } from "./places";

/* One reading of the server's status for all of Admin: Home's lights and "Needs your attention", the rows on Data and
 * jobs and on System all come from services() below, so two pages can never tell the same fact two ways. */

export type Attention = { text: string; to: string; label: string; bad: boolean; /** the whole text, when `text` was cut to one line */ full?: string };

/** A provider's own error on one line: its first sentence, cut at `max` characters, so a long message with an
 * unbreakable link in it can't push a phone's page sideways (R10O-001). The whole text stays in `full` for a tooltip. */
export function oneLine(text: string, max = 120): { text: string; full?: string } {
  const flat = String(text ?? "").replace(/\s+/g, " ").trim();
  const first = flat.match(/^.*?[.!?](?=\s|$)/)?.[0] ?? flat;
  // cut at a word, never inside one (DJ-007: "…currently experie…")
  const head = first.slice(0, max - 1), space = head.lastIndexOf(" ");
  const cut = first.length > max ? `${(space > max / 2 ? head.slice(0, space) : head).replace(/[\s,;:(]+$/, "")}…` : first;
  return cut === flat ? { text: flat } : { text: cut, full: flat };
}
/** A job's raw network error as one plain line, the raw text kept in `full` for the tooltip (R18-010: "HTTPSConnectionPool(host='api.kite.trade'…) Read timed out"). */
export function plainError(text: string | null | undefined): { text: string; full?: string } {
  const flat = String(text ?? "").replace(/\s+/g, " ").trim();
  const m = /HTTPSConnectionPool\(host='([^']+)'/.exec(flat);
  if (!m) return { text: flat };
  const who = /kite/i.test(m[1]) ? "Kite" : "The data provider";
  const why = /timed out/i.test(flat) ? " didn't answer in time" : " couldn't be reached";
  return { text: `${flat.slice(0, m.index)}${who}${why}`, full: flat };
}
/** A provider's error with each long link in it cut to its address ("https://vercel.com/d?to=…" for a 150-character one), whole sentences
 * kept: oneLine() keeps only the first sentence, which is right for Overview's one-line list but would drop "Fix the key, then press Test."
 * on System (R11P-007: a 150-character Vercel link in the AI lines). The whole text stays in `full` for a tooltip. */
export function shortLinks(text: string | null | undefined, max = 48): { text: string; full?: string } {
  const flat = String(text ?? "").replace(/\s+/g, " ").trim();
  const cut = flat.replace(/https?:\/\/[^\s)\]]+/g, (u) => (u.length <= max ? u : `${u.slice(0, max - 1)}…`));
  return cut === flat ? { text: flat } : { text: cut, full: flat };
}
export type Light = { key: string; label: string; state: HealthState; detail: string; to?: string };
/** A service: its light, and `fix`, the longer words for the page where it's set up (Services, Jobs). */
export type Service = Light & { fix?: string };

const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

/** The India paper sessions that need the broker's live feed (other markets are polled). Older servers sent only the total. */
export const indiaSessions = (sv: Overview["server"]): number => sv.india_sessions ?? sv.live_sessions;

/** The live price feed's light. India's options paper sessions run on the broker's quotes read every few seconds, not on its
 * streaming feed, and are counted as running all the same (R7T-012: "Idle: no India paper sessions running" beside a
 * running NIFTY options session). */
export function feedTile(sv: Overview["server"]): Service {
  const india = indiaSessions(sv), options = sv.options_sessions ?? 0;
  // every user's sessions: said when they are more than one person's (R8O-011: "2 options paper sessions" beside the owner's 1)
  const across = (sv.options_users ?? 0) > 1 ? ` across ${sv.options_users} users` : "";
  const opts = options ? `${plural(options, "options paper session")} running${across} on quotes read every few seconds` : "";
  // with only options sessions the feed is shut and that is fine: said as one plain fact, not "OK" beside "Not needed"
  // (R24-011: "Live price feed OK / Not needed: 2 options paper sessions running…" read as a contradiction)
  const detail = sv.feed_connected ? [`Connected${india ? `, ${plural(india, "India paper session")} running` : ""}`, opts].filter(Boolean).join(" · ")
    : india ? [`Not connected, with ${plural(india, "India paper session")} running`, opts].filter(Boolean).join(" · ")
    : options ? `Not connected, and no session needs it: the ${plural(options, "options paper session")} running${across} read quotes every few seconds instead`
    : "Idle: no India paper sessions running";
  return { key: "feed", label: "Live price feed", state: sv.feed_connected || india === 0 ? "ok" : "warn", to: "/admin/data/broker", detail };
}

/** Whether a provider with a key can answer now: the server's own reading (a short rate limit still counts as up; a
 * used-up free quota or a paused provider does not; one listed model it can't use doesn't make it down). Older servers
 * sent only the last error. */
export const aiUp = (a: AIRow): boolean => (a.answering ?? null) !== null ? !!a.answering : !a.last_error || !!a.quota;

/** The AI providers' light, from each provider's last real result (R7M-008: "11 of 12 answering" over providers whose free
 * credit was used up, that needed a card, returned empty replies or had never been tried): how many are working, and, said
 * plainly, how many are out of credit, failing, paused or not tried yet. */
export function aiTile(ai: AIRow[]): Service {
  const keys = ai.filter((a) => a.configured);
  const up = keys.filter(aiUp).length;
  if (!keys.some((a) => a.result !== undefined)) {
    // an older server sends no last result: what it says about answering is all there is
    const quota = keys.filter((a) => a.quota_used).length;
    const paused = keys.filter((a) => aiUp(a) && (a.paused_models ?? 0) > 0).length;
    const notes = [quota ? `${quota} out of free quota` : "", paused ? `${paused} with a model paused` : ""].filter(Boolean);
    const state: HealthState = !keys.length ? "bad" : up === 0 ? "bad" : up < keys.length || paused ? "warn" : "ok";
    return { key: "ai", label: "AI providers", state, to: "/admin/system/ai",
      detail: keys.length ? [`${up} of ${keys.length} answering`, ...notes].join(" · ") : "No keys set" };
  }
  const count = (r: string) => keys.filter((a) => (a.result ?? "untested") === r).length;
  const working = count("working"), quota = count("quota"), failing = count("failed"), paused = count("paused"), untested = count("untested");
  const slow = keys.filter((a) => a.result === "working" && (a.paused_models ?? 0) > 0).length;
  const notes = [quota ? `${quota} out of credit` : "", failing ? `${failing} failing` : "", paused ? `${paused} paused` : "",
    untested ? `${untested} not tried yet` : "", slow ? `${slow} with a model paused` : ""].filter(Boolean);
  // amber only when a provider needs the owner (a rejected key, a model it can't use): out of free credit, paused, a passing fault on the
  // provider's side or not measured yet all clear by themselves while the others answer, and are said as notes (owner, 4 Nov: "6 working
  // of 10 · 2 out of credit · 2 not tried yet" sat on Check every day with nothing to do)
  const state: HealthState = !keys.length ? "bad" : up === 0 ? "bad" : keys.some(needsOwner) ? "warn" : "ok";
  // the denominator is the providers with a key, said as System says it ("12 of 13 providers set up") when some have none (R8O-008); one denominator, not two ("12" beside "12 of 13"), R7M-008; Settings' Connection check words it the same way (aiCountText)
  return { key: "ai", label: "AI providers", state, to: "/admin/system/ai",
    detail: [aiCountText(working, keys.length, ai.length), ...notes].join(" · ") };
}

/** The invoice seller details still empty, said for Overview and Money (R7M-001): until a GSTIN is set every invoice is a
 * plain one that says the supplier is not registered under GST, with the Plans page promising otherwise. */
export function invoiceWarning(s: InvoiceSeller | undefined): string | null {
  if (!s || s.complete) return null;
  const all = s.missing.length >= 4;
  return `${all ? "The invoice seller details are empty" : `The invoice seller details are missing the ${s.missing.join(", ")}`}. `
    + (s.gst ? "Invoices carry GST, but are incomplete without them."
      : "Until the GSTIN is set, every invoice is a plain one that says the supplier isn't registered under GST and charges none, and the Plans page says no GST is added. If you are registered, fill the details in before the first payment.");
}

/** The next automatic data login with its day, as the top banner says it: "Sun 25 Oct, 08:00 IST" (DJ-003: "08:00 IST"
 * didn't say which day). */
export const loginAt = (iso: string): string => reconnectAt({ closed: null, back_at: iso }, "Asia/Kolkata") ?? quoteAt(iso, IST);

/** The alert-email row's words, without promising Telegram when the server has none (DJ-033). */
export function mailFix(fix: string | undefined, telegram: boolean | undefined): string | undefined {
  if (!fix || telegram !== false) return fix;
  return fix.replace(", plus your phone or Telegram if set in Account.", ", plus your phone if set in Account (Telegram isn't set up on the server).")
    .replace("Until then alerts reach only your phone or Telegram.", "Until then alerts reach only your phone.");
}

/** Brevo's sends today against what its plan has left today (DJ-034), or null when Brevo said nothing. `low`: under a
 * tenth of the day's sends left. */
export function quotaLine(q: NonNullable<Overview["server"]["admin_alerts"]>["quota"]): { text: string; sent: string | null; left: string | null; low: boolean } | null {
  if (!q || (q.sent_today == null && q.left_today == null)) return null;
  const sent = q.sent_today != null ? `${plural(q.sent_today, "email")} sent today` : null;
  const left = q.left_today != null ? `${q.left_today.toLocaleString("en-IN")} left of today's limit${q.plan ? ` (Brevo's ${q.plan} plan)` : ""}` : null;
  const total = (q.sent_today ?? 0) + (q.left_today ?? 0);
  return { text: [sent, left].filter(Boolean).join(", "), sent, left, low: q.left_today != null && total > 0 && q.left_today < total / 10 };
}

/** Invoiced revenue by currency in one line: "₹6,990 · $16" (DJ-004). */
/** A sum of money as the owner reads every rupee figure (admin90, owner rule: rupees with their dollar figure): "₹6,990 (about $79)" for
 * rupees at `rate` rupees a dollar; any other currency, and ₹0, as it is. */
export function withUsd(v: number, currency: string, fmt: (v: number, c: string) => string, rate: number): string {
  return currency === "INR" && v > 0 ? `${fmt(v, currency)} (about $${Math.max(1, Math.round(v / rate)).toLocaleString("en-US")})` : fmt(v, currency);
}

export function revenueText(by: Record<string, number>, fmt: (v: number, c: string) => string = (v, c) => `${c} ${v.toLocaleString("en-IN")}`): string {
  const rows = Object.entries(by).sort(([a], [b]) => (a === "INR" ? -1 : b === "INR" ? 1 : a.localeCompare(b)));
  return rows.length ? rows.map(([c, v]) => fmt(v, c)).join(" · ") : fmt(0, "INR");
}

/** Every service's light, worded once. */
export function services(ov: Overview | null, jobs: JobRow[] | null = null): Service[] {
  if (!ov) return [];
  const sv = ov.server;
  const out: Service[] = [];
  // India shut today anyway (a weekend or an exchange holiday): a logged-out broker is expected, said as the top banner
  // says it, not an amber Check that teaches the owner to ignore amber (DJ-003)
  const closed = !sv.kite_ready ? sv.data_note?.closed ?? null : null;
  const shut = closed ? `Markets closed ${closed === "weekend" ? "for the weekend" : "today for an exchange holiday"}${sv.auto_login_next ? `; next login ${loginAt(sv.auto_login_next)}` : ""}.` : "";
  // before today's automatic login the data is offline every morning (Zerodha's own reset ends yesterday's login): that is
  // a wait, not a Problem to fix (R49-008: "Problem … Not logged in today" at 06:48, logged in by itself at 08:03)
  const dueToday = !sv.kite_ready && !!sv.auto_login_next && sv.auto_login_next.slice(0, 10) === istToday() && sv.auto_login.ok !== false;
  out.push({ key: "kite", label: "Broker data (India)", state: sv.kite_ready || closed ? "ok" : dueToday ? "warn" : "bad", to: "/admin/data/broker",
    detail: sv.kite_ready ? `Logged in${sv.kite_token_day ? ` for ${dateOnly(sv.kite_token_day)}` : ""}`
      : closed ? shut
      : dueToday ? `Not logged in yet today. The automatic login at ${quoteAt(sv.auto_login_next!, IST)} logs in again; nothing to do.`
      : sv.kite_invalid ? sv.kite_invalid : "Not logged in today, so Indian prices and paper trading are offline." });
  out.push(feedTile(sv));
  // a login that worked but was cancelled by Zerodha since is not "OK" beside the broker's Problem (R46-001)
  const undone = !!sv.kite_invalid && sv.auto_login.ok === true;
  const next = sv.auto_login_next ? ` Next automatic login: ${loginAt(sv.auto_login_next)}.` : "";
  out.push({ key: "auto", label: "Automatic daily login", to: "/admin/data/broker",
    state: !sv.auto_login_configured ? "warn" : sv.auto_login.ok === false ? "bad" : undone && !closed ? "warn" : sv.auto_login.ok ? "ok" : "warn",
    detail: !sv.auto_login_configured ? "Off"
      : undone && closed ? `OK: ${shut}`
      : undone ? `Logged in${sv.auto_login.at ? ` ${ago(sv.auto_login.at)}` : ""}, but Zerodha has cancelled that login since.${next}`
      // the next run is said every time, as every other job's is (R60-010)
      // the sentence's full stop comes after the time, never before it ("Logged in to Kite. (14 h ago)."), and the hour it went through is
      // said with what started it, so 14 hours ago against an 08:00 schedule is explained (LIVE1C-016)
      : `${sv.auto_login.message.replace(/\.$/, "")}${sv.auto_login.at ? ` ${ago(sv.auto_login.at)} (${quoteAt(sv.auto_login.at, IST)}${sv.auto_login.how ? `, ${sv.auto_login.how}` : ""})` : ""}${next ? `.${next}` : ""}`,
    fix: !sv.auto_login_configured ? "Off. Log in by hand each morning, or set the automatic login variables (setup guide, step 2)." : undefined });
  out.push(aiTile(sv.ai));
  if (sv.admin_alerts) {
    const a = sv.admin_alerts;
    const quota = quotaLine(a.quota);
    // the email service refusing the server's sends (twice in a row) is the owner's to fix, said with the step (admin100)
    const failing = a.email_ready ? sourceRow(sv, "mail") : undefined;
    const refused = !!failing?.owner;
    out.push({ key: "mail", label: "Alert emails", state: !a.email_ready || refused ? "bad" : quota?.low ? "warn" : "ok", to: "/admin/system/services",
      detail: refused ? `Sending fails: ${failing!.error ?? "the service turns the server away"}`
        : a.email_ready ? `${a.via ? `Sent through ${a.via}` : "Ready"}${quota ? ` · ${quota.text}` : ""}` : "Not set up: no email service on the server",
      fix: refused ? failing!.detail
        : a.email_ready ? `Emailed to ${a.to.join(", ")}${a.via ? ` through ${a.via}` : ""}${quota ? `; ${quota.text}` : ""}, plus your phone or Telegram if set in Account.`
        : "No email service is set up on the server. Add one in Railway: RESEND_API_KEY (a free account at resend.com made with this address), "
          + "or BREVO_API_KEY, or SMTP_HOST, SMTP_USER and SMTP_PASSWORD. Until then alerts reach only your phone or Telegram." });
  }
  out.push({ key: "co", label: "US company data", state: sv.research?.finnhub ? "ok" : "warn", to: "/admin/system/services",
    detail: sv.research?.finnhub ? "Key is set" : "No key",
    fix: sv.research?.finnhub ? undefined : "No key. Add the company-data key in Railway for US company pages (setup guide, step 6). India needs no key." });
  // live keys and no payment event ever received: a first real payment would not upgrade the plan by itself, so Check, not OK (LIVE1C-008)
  const noHook = sv.billing_enabled && sv.billing_hook?.mode === "live" && !sv.billing_hook.last_at;
  // Razorpay turning the server's reads down (twice in a row) is the owner's to fix (admin100); the last payment event's time is said
  const rz = sv.billing_enabled ? sourceRow(sv, "payments") : undefined;
  const lastEvent = sv.billing_hook?.last_at ? ` · last payment event ${ago(sv.billing_hook.last_at)}` : "";
  const paused = sv.payments_paused ? "New payments paused · " : "";
  out.push({ key: "pay", label: "Payments", state: sv.billing_enabled ? (rz?.owner ? "bad" : noHook ? "warn" : "ok") : "warn",
    detail: !sv.billing_enabled ? "Not set up" : rz?.owner ? `The payment service turns the server down: ${rz.error ?? "no answer"}`
      : noHook ? "Connected, but no payment event has ever arrived: send a test event before the first payment" : `${paused}Connected${lastEvent}`, to: "/admin/money/payments",
    fix: rz?.owner ? rz.detail : undefined });
  if (sv.calendar?.days_left != null) {
    // the holidays on file and the exchange's live list are two facts: with the daily read failing the light says both, so
    // it never reads "OK" beside "The exchange feed isn't answering" in Needs your attention (R12-010)
    const left = sv.calendar.days_left;
    const down = (jobs ?? []).some(holidaysDown);
    // the server's season-aware light when it sends one: holidays to 31 Dec are all the exchange has published until mid-December, so
    // 57 days left on 4 Nov is fine, said as such (owner, 4 Nov); an older server's days-left thresholds otherwise
    const season = sv.calendar.state;
    const state: HealthState = season ? (season !== "ok" ? (left < 14 ? "bad" : "warn") : down ? "warn" : "ok")
      : left < 30 ? "bad" : left < 60 || down ? "warn" : "ok";
    const awaited = season === "ok" && !!sv.calendar.note && left < 60;
    out.push({ key: "cal", label: "Exchange holidays", to: "/admin/data/holidays", state,
      detail: down ? `Holidays on file for ${left} more days · live feed down` : `Known for ${left} more days${awaited ? " · next year's list comes out in mid-December" : ""}` });
  }
  return out;
}

/** The exchange holidays read failing: a Problem from an older server, or the Check it is while the holidays on file still
 * cover the weeks ahead (R13-012: "Problem, couldn't reach the exchange" with 83 days on file). Said once, in the
 * Services light's words, never also among the feeds on Check. */
export function holidaysDown(j: { id: string; state: string; error?: string | null }): boolean {
  return j.id === "holidays" && (j.state === "bad" || (j.state === "warn" && !!j.error));
}

/** One service by its key, for the page that shows it as a row. */
export function service(ov: Overview | null, key: string): Service | undefined {
  return services(ov).find((s) => s.key === key);
}

/** A provider's error that clears by itself: a server fault (5xx), a timeout, a busy or rate-limited answer. A rejected key or a
 * missing model is not one. */
export const passingFault = (text: string | null | undefined): boolean =>
  /\b(?:server error|5\d\d|timed out|time ?out|overloaded|busy|high demand|rate.?limit|try again|unavailable|temporar\w*)/i.test(String(text ?? ""))
  && !/\b(?:40[0-9]|invalid|rejected|unauthori[sz]ed|forbidden|key)\b/i.test(String(text ?? ""));

/** A provider that can't answer for a reason only the owner can clear: not out of quota or paused (they reset), not a passing fault of
 * its own (LIVE1C-003). */
const PAID_ONLY = /isn't free for this key|insufficient balance/i;
export function needsOwner(a: AIRow): boolean {
  if (!a.configured || aiUp(a)) return false;
  // out of free credit or paused resets by itself; not tried yet is measured by the self-healing, which escalates a key it lists nothing for
  if (a.result === "quota" || a.result === "paused" || a.result === "untested" || (a.result === undefined && a.quota_used)) return false;
  return !passingFault(a.state_text || a.last_error);
}

/** An Admin page as a link: its address and its name in the menu (places.ts). An address the server wrote for the Admin before Release 245 opens the page that took its place. */
const on = (key: string): { to: string; label: string } => linkTo(`/admin/${key}`);
const linkTo = (path: string): { to: string; label: string } => {
  const [from, query = ""] = path.split("?");
  const to = moved(from, query && `?${query}`) ?? path;
  return { to, label: placeAt(to.split("?")[0])?.label ?? "Home" };
};
const jobsAt = "/admin/data/jobs";

/** The share of Claude's monthly credit from which Needs your attention says so (admin209). */
export const CLAUDE_NEAR = 0.9;

/** One source's row from the server (admin100), by its key. */
export const sourceRow = (sv: Overview["server"], key: string): SourceRow | undefined => (sv.sources ?? []).find((r) => r.key === key);

/** A source that has not been asked since the server started: neither answering nor failing. */
export const unasked = (r: SourceRow): boolean => r.word === "Not asked yet";
export const answering = (r: SourceRow): boolean => r.state === "ok" && r.word !== "Retrying" && r.word !== "Fix" && !unasked(r);
/** A source's dot. */
export const sourceDot = (r: SourceRow): "ok" | "warn" | "bad" | "idle" => (answering(r) ? "ok" : unasked(r) ? "idle" : r.state === "bad" ? "bad" : "warn");
/** "13 of 13 answering", and how many nobody has asked since the server started. */
export function sourcesLine(all: SourceRow[]): string {
  const idle = all.filter(unasked).length, asked = all.length - idle;
  return `${all.filter(answering).length} of ${asked} answering${idle ? `, ${idle} not asked yet` : ""}`;
}


/** Home's two lists (owner, 26 Nov, Release 93: "in overview … just put things there which I need to fix manually"):
 * `owner`, what only the owner can do (log the broker in, a key, a setting, a payment detail, a report to read, what the self-healing
 * gave up on), worst first; `auto`, what StratLab is handling or a developer looks at (a feed being retried, a source not answering,
 * server errors, the audit's mismatches), listed apart under "nothing for you to do". Each item says where it is, in the same words as
 * the service's own light. */
export function triage(ov: Overview | null, reported: Reported | null, jobs: JobRow[] | null): { owner: Attention[]; auto: Attention[] } {
  if (!ov) return { owner: [], auto: [] };
  const sv = ov.server;
  const out: Attention[] = [];
  const auto: Attention[] = [];
  const s = Object.fromEntries(services(ov, jobs).map((x) => [x.key, x]));
  if (s.kite.state === "bad") out.push({ text: `Broker data (India): ${s.kite.detail}`, ...on("data/broker"), bad: true });
  if (s.auto.state === "bad") out.push({ text: `The automatic broker login failed: ${sv.auto_login.message}`, ...on("data/broker"), bad: true });
  // the feed reconnects by itself once the broker is logged in (a logged-out broker is the line above): not the owner's (admin100)
  if (s.feed.state !== "ok") auto.push({ text: `Live price feed: ${s.feed.detail}.`, ...on("data/broker"), bad: false });
  const aiKeys = sv.ai.filter((a) => a.configured);
  const aiDown = aiKeys.filter((a) => !aiUp(a));
  if (!aiKeys.length) out.push({ text: "No AI keys are set, so the idea builder and research reads are off.", ...on("system/ai"), bad: true });
  // one line per provider that can't answer for a reason only the owner can clear (a rejected key, a model it can't use), with the
  // provider's own reason (R5O-016); one out of free quota, paused or failing on a passing fault of its own resets by itself: the AI
  // light on Services says so and System lists each (DJ-002, LIVE1C-003)
  // the self-healing's escalations (owner, 4 Nov): what it couldn't fix, with what was tried and the exact action; a job's own Problem
  // line already says it (with the retries), so only the others are added, each said once
  const given = new Map((sv.autofix?.escalated ?? []).map((e) => [e.id, e]));
  const act = aiDown.filter((a) => needsOwner(a) && !given.has(`ai:${a.name}`));
  const others = aiKeys.length - aiDown.length;
  for (const a of act) {
    const why = oneLine(a.state_text || a.last_error || "not answering");
    // Release 266: a provider that wants money for its model, while the others answer, leaves nothing to do
    (others > 0 && PAID_ONLY.test(a.state_text || a.last_error || "") ? auto : out).push({ text: `AI, ${a.label}: ${why.text}`, ...(why.full ? { full: `AI, ${a.label}: ${why.full}` } : {}), ...on("system/ai"), bad: false });
  }
  for (const e of given.values()) {
    if (e.id.startsWith("job:")) continue;
    // owner, 26 Nov: a theme's coverage or data-gap note is the engine's work, not a manual fix; it is listed on Quality → Theme engine notes
    if (isEngineNote(e.id)) continue;
    // Release 266 (owner, 1 Jan: "I don't know why I'm seeing 6 issues"): what the engine's next build or the next work on the code settles is listed apart
    if (e.ours) { auto.push({ text: `${e.name}: ${e.problem ?? "not working"}. ${e.action ?? ""}`.trim(), ...linkTo(e.to), bad: false }); continue; }
    out.push({ text: `${e.name}: ${e.problem ?? "not working"}. ${e.tries ? `Fixed automatically ${e.tries} time${e.tries === 1 ? "" : "s"} without luck` : "Only you can fix this"}`
      + `${e.mailed ? "; you were emailed" : ""}. ${e.action ?? ""}`.trim(), ...linkTo(e.to), bad: true });
  }
  if (aiDown.length && aiDown.length === aiKeys.length && !given.has("ai:all")) out.push({ text: "No AI provider is answering, so the idea builder and research reads are off.", ...on("system/ai"), bad: true });
  if (s.mail?.state === "bad") out.push(sv.admin_alerts?.email_ready
    ? { text: `Alert emails are failing: ${s.mail.fix ?? s.mail.detail}`, ...on("system/services"), bad: true }
    : { text: "Alert emails can't be sent yet: no email service (Resend, Brevo or SMTP) is set up on the server.", ...on("system/services"), bad: true });
  // admin209: the day's mail nearly used up holds back alerts, newsletters and follow emails; Claude at (or near) its cap leaves the free
  // providers alone to answer. Both are the owner's: a bigger plan, or more credit
  const quota = quotaLine(sv.admin_alerts?.quota);
  if (s.mail?.state !== "bad" && quota?.low) out.push({ text: `Emails: ${quota.left}. What doesn't fit waits for tomorrow.`, ...on("system/services"), bad: false });
  const spend = ov.stats?.ai_spend;
  if (spend?.usd != null && spend.budget_usd && (spend.tier === "off" || spend.usd >= spend.budget_usd * CLAUDE_NEAR)) {
    const of = `$${spend.usd.toFixed(2)} of $${spend.budget_usd.toFixed(2)} this month`;
    out.push({ text: spend.tier === "off" || spend.usd >= spend.budget_usd ? `Claude has reached its cap (${of}): the free AI providers answer until the month turns.`
      : `Claude is close to its cap (${of}).`, ...on("system/ai"), bad: false });
  }
  // only the errors since this server started are "since the last restart"; ones kept from before it aren't news (R7O-006). A developer's
  // to look at, not the owner's by hand (admin100)
  const errs = errorCounts(sv);
  if (errs.since) auto.push({ text: `${plural(errs.since, "server error")} since the last restart.`, ...on("system/errors"), bad: false });
  // Help & feedback reports nobody has looked at yet (owner, 4 Nov): only the owner reads and answers them
  if (sv.feedback_new) out.push({ text: `${plural(sv.feedback_new, "new feedback report")} from users.`, ...on("people/feedback"), bad: false });
  // what waits for the owner on the People and Money pages (30 Dec 2026): it was only on those pages
  const w = sv.waiting ?? {};
  if (w.invites) out.push({ text: `${plural(w.invites, "invite reward")} ${w.invites === 1 ? "waits" : "wait"} for your look. Many people joined from one link on one day.`, ...on("people/invites"), bad: false });
  if (w.students) out.push({ text: `${plural(w.students, "student")} ${w.students === 1 ? "asks" : "ask"} for the student price. Approve it, give a year by hand, or turn it down.`, ...on("money/offers"), bad: false });
  if (w.names) auto.push({ text: `${plural(w.names, "customer or supplier name")} not matched to a company yet. The next run settles ${w.names === 1 ? "it" : "them"}.`, ...on("data/customers"), bad: false });
  const pending = (reported?.entries ?? []).filter((r) => r.hidden_by !== "admin").length;
  if (pending) out.push({ text: `${pending} library entr${pending > 1 ? "ies were" : "y was"} reported by users.`, ...on("checks/reported"), bad: false });
  for (const j of jobs ?? []) {
    if (j.state !== "bad" && !holidaysDown(j)) continue;
    // the holidays read failing isn't holidays missing: said the way the Services light says it (R12-010)
    const err = plainError(j.error);
    const text = j.id === "holidays" && s.cal ? `Exchange holidays: ${s.cal.detail.replace(/^Holidays/, "holidays")}. ${err.text}` : `${j.name}: ${err.text}`;
    // a Problem is what the self-healing gave up on, or a run stuck for hours (the server makes a fresh failure a Check while it retries):
    // the owner's to look at; the holidays' live list down while the days on file cover the weeks ahead fixes itself (admin100)
    (j.state === "bad" ? out : auto).push({ text, ...(err.full ? { full: `${j.name}: ${err.full}` } : {}), to: `${jobsAt}?job=${j.id}`, label: "Jobs", bad: false });
  }
  // feeds on "Check": being retried, never run, or only partly read (R5O-016). Each read again by itself: listed apart (admin100). A job
  // switched off on purpose isn't listed.
  const waiting = (jobs ?? []).filter((j) => j.state === "warn" && j.schedule !== "Off" && !holidaysDown(j) && !notRun(j));
  // each feed's words as Jobs writes them, not lowercased (DJ-007: "not read: index provider:")
  if (waiting.length) auto.push({ text: `${plural(waiting.length, "data feed")} on Check: ${waiting.map((j) => `${j.name} (${jobDetail(j)})`).join("; ")}.`,
    to: `${jobsAt}?state=look`, label: "Jobs", bad: false });
  // a job waiting for its first hour is not in trouble (30 Dec 2026): said, and never counted with the ones that are
  const first = (jobs ?? []).filter((j) => notRun(j) && j.schedule !== "Off");
  if (first.length) auto.push({ text: `${plural(first.length, "job")} not run yet: ${first.map((j) => j.name).join(", ")}. ${first.length === 1 ? "It runs" : "Each runs"} at ${first.length === 1 ? "its" : "its own"} hour.`, to: `${jobsAt}?state=new`, label: "Jobs", bad: false });
  // said once: when the holidays job's line above already speaks for them, not again here (R45A-017). Pasting the exchange's list is
  // the owner's (Data → Holidays)
  const holidaysSaid = [...out, ...auto].some((o) => o.text.startsWith("Exchange holidays"));
  if (!holidaysSaid && s.cal && s.cal.state !== "ok" && (sv.calendar?.days_left ?? 0) < 60) out.push({ text: `Exchange holidays are only known for ${sv.calendar!.days_left} more days.`, ...on("data/holidays"), bad: false });
  // official rate and rule sources: one unread for days is the reader's (a developer's), a change waiting for a look the owner's review
  // (R50-008: three sources unread for 16 days, Overview silent)
  const rw = sv.rules_watch;
  if (rw?.failing.length) auto.push({ text: `Rate and rule sources unread: ${rw.failing.map((f) => `${f.name} (${f.fails} runs in a row)`).join(", ")}.`,
    ...on("checks/rules"), bad: false });
  if (rw?.pending.length) out.push({ text: `Rate and rule sources changed, waiting for a look: ${rw.pending.join(", ")}.`, ...on("checks/rules"), bad: false });
  if (rw?.noted?.length) auto.push({ text: `Rate and rule sources with something new to read into the code: ${rw.noted.join(", ")}.`, ...on("checks/rules"), bad: false });
  // the whole-market audit's companies with a number that disagrees with its source (R50-008): the engine's and a developer's
  const mm = sv.audit_mismatches ?? {};
  // with when those rows were checked: a mismatch from weeks ago isn't today's (DJ-026)
  const checkedOn = (r: "IN" | "US") => { const c = sv.audit_checked?.[r]; if (!c) return "";
    const a = fmtDate(c.oldest, { year: false, tz: IST }), b = fmtDate(c.newest, { year: false, tz: IST });
    return a === b ? ` (checked ${a})` : ` (checked ${a} to ${b})`; };
  const mmText = (["IN", "US"] as const).filter((r) => mm[r]).map((r) => `${mm[r]} in ${r === "IN" ? "India" : "the US"}${checkedOn(r)}`);
  if (mmText.length) auto.push({ text: `The whole-market audit has companies whose numbers disagree with their source: ${mmText.join(", ")}.`, ...on("checks/market"), bad: false });
  // the outside sources (admin100): one not answering is the source's side and StratLab keeps asking; one only the owner fixes (the
  // email service, Razorpay) is said through its service's light above, so it is never listed twice
  for (const r of sv.sources ?? []) {
    if (r.owner || r.state === "ok") continue;
    auto.push({ text: `${r.label}: ${r.word} (${r.error ?? "no answer"}). StratLab keeps asking and uses its last good copy meanwhile.`,
      ...on("data/sources"), bad: false });
  }
  out.push(...socialItems(sv.social));
  const invoice = invoiceWarning(sv.invoice_seller);
  if (invoice) out.push({ text: invoice, ...on("money/invoices"), bad: sv.billing_enabled });
  // the owner's own switch, said for as long as it is on, so it is never forgotten
  if (sv.payments_paused) out.push({ text: "New payments are paused: nobody can buy a plan, a tax pass or a deck until you accept payments again.", ...on("money/payments"), bad: false });
  if (sv.billing_enabled && s.pay.state === "warn") out.push({ text: `Payments: ${s.pay.detail}.`, ...on("money/payments"), bad: false });
  if (sv.billing_enabled && s.pay.state === "bad") out.push({ text: `Payments: ${s.pay.fix ?? s.pay.detail}`, ...on("money/payments"), bad: true });
  if (!sv.billing_enabled) out.push({ text: "Payments aren't connected, so paid plans show \"Coming soon\".", ...on("money/payments"), bad: false });
  return { owner: out.sort((x, y) => Number(y.bad) - Number(x.bad)), auto };
}

/** social103: the daily post's items for Needs your attention, each only the owner's to do. LinkedIn's sign-in lasts about 60 days with no
 * renewal: "reconnect within N days" from LINKEDIN_WARN_DAYS before it ends; a network switched on whose sign-in was turned down; a post that
 * failed both tries, or may not have gone out. A network never connected or switched off asks for nothing. */
export const LINKEDIN_WARN_DAYS = 7;
export function socialItems(rows: SocialRow[] | undefined): Attention[] {
  const out: Attention[] = [];
  for (const r of rows ?? []) {
    const at = on("posts/linkedin");
    if (r.key === "linkedin" && r.connected && r.days_left !== null && r.days_left <= LINKEDIN_WARN_DAYS) {
      const end = r.expires_at ? fmtDate(r.expires_at, { tz: IST }) : null;
      out.push(r.days_left < 0
        ? { text: `LinkedIn's sign-in has ended${end ? ` (${end})` : ""}: the daily post there waits until you press Reconnect LinkedIn.`, ...at, bad: r.enabled }
        : { text: `Reconnect LinkedIn within ${r.days_left <= 0 ? "a day" : plural(r.days_left, "day")}: its sign-in ends${end ? ` on ${end}` : ""} (LinkedIn gives 60 days and no renewal).`, ...at, bad: false });
    }
    if (r.enabled && r.problem) out.push({ text: `${r.name} daily post: ${oneLine(r.problem).text}`, ...at, bad: true });
    else if (r.enabled && r.failed) {
      const why = oneLine(r.failed.error ?? "no answer").text;
      out.push({ text: r.failed.status === "unknown" ? `${r.name} daily post may not have gone out: ${why}` : `${r.name} daily post failed twice: ${why}`, ...at, bad: r.failed.status !== "unknown" });
    }
  }
  return out;
}

/** What needs the owner, worst first: only what only the owner can fix (Release 93; triage). */
export function attention(ov: Overview | null, reported: Reported | null, jobs: JobRow[] | null): Attention[] {
  return triage(ov, reported, jobs).owner;
}

/** What StratLab is handling itself or a developer looks at: listed apart from the owner's, "nothing for you to do" (admin100). */
export function selfFixing(ov: Overview | null, reported: Reported | null, jobs: JobRow[] | null): Attention[] {
  return triage(ov, reported, jobs).auto;
}

/** Overview's paid-users figure: those paying (a subscription) apart from those on a plan the owner gave by hand, so a
 * count of paid plans never sits beside "Payments aren't connected" and ₹0 as if they paid. */
export function paidUsers(st: Overview["stats"]): { label: string; value: number; note: string } {
  if (!st.paying || !st.given) return { label: "Paid users", value: st.plans.basic + st.plans.pro, note: `${st.plans.basic} Basic · ${st.plans.pro} Pro` };
  const paying = st.paying.basic + st.paying.pro, given = st.given.basic + st.given.pro;
  return { label: "Paying users", value: paying,
    note: [paying ? `${st.paying.basic} Basic · ${st.paying.pro} Pro` : "", given ? `${given} on a plan you gave, not paying` : ""].filter(Boolean).join(" · ") || "No paid plans" };
}

/** A job's line on Home: its problem, or when it last ran; "Running" first while it runs, as Jobs says it
 * (R7O-006: "Running" on one page and "OK" on the other for the same breadth run). */
const jobDetail = (j: JobRow): string => {
  const base = j.error ? plainDates(plainError(j.error).text) : j.last_run ? `Last finished run ${ago(j.last_run)}` : j.schedule === "Off" ? "Off" : "Not run yet";
  return j.running ? `${runningFor(j)} · ${base}` : base;
};

/** "Running for 12 min", from when the run began: never the last finished run's time beside the word (LIVE3-006). */
export function runningFor(j: Pick<JobRow, "running" | "running_since">): string {
  if (!j.running) return "";
  const since = j.running_since ? ago(j.running_since).replace(/ ago$/, "") : "";
  return since && since !== "just now" ? `Running for ${since}` : "Running";
}

/** The server errors listed: those since this server started, and those kept from before it (the list survives a
 * restart). A server that doesn't say when it started has every one counted as kept, never as "since the restart". */
export function errorCounts(sv: { recent_errors?: { at: string }[]; server_started_at?: string | null }): { since: number; before: number } {
  const all = sv.recent_errors ?? [];
  const start = sv.server_started_at ? Date.parse(sv.server_started_at) : NaN;
  if (!Number.isFinite(start)) return { since: 0, before: all.length };
  const since = all.filter((e) => Date.parse(e.at) >= start).length;
  return { since, before: all.length - since };
}

/** A light for every service and every data feed. */
export function lights(ov: Overview | null, jobs: JobRow[] | null): { services: Light[]; feeds: Light[] } {
  if (!ov) return { services: [], feeds: [] };
  const feeds: Light[] = (jobs ?? []).map((j) => ({ key: j.id, label: j.name, state: jobLight(j), detail: jobDetail(j), to: `${jobsAt}?job=${j.id}` }));
  return { services: services(ov, jobs).map(({ fix: _fix, ...l }) => l), feeds };
}

/** The server errors as groups (DJ-035: 22 of 24 rows the same "RemoteProtocolError … contextlib.py:158 in __exit__"): one row
 * per kind of error and place, newest first, with how many and the newest's ref; a known upstream fault said in plain words. */
/** `build`: the build the newest of the group happened on, when it was kept with it (ops49: the list outlives a deploy, so an error a
 * later build fixed read as a live one). */
export type ErrorGroup = { key: string; count: number; at: string; ref: string; path: string; error: string; where: string; plain: string | null; build: string | null };
export function groupErrors(rows: { ref: string; at: string; method: string; path: string; error: string; where: string; build?: string | null }[]): ErrorGroup[] {
  const by = new Map<string, ErrorGroup>();
  for (const e of rows) {
    const kind = String(e.error ?? "").split(":")[0].trim();
    const key = `${kind}|${e.where}`;
    const g = by.get(key);
    if (!g) by.set(key, { key, count: 1, at: e.at, ref: e.ref, path: `${e.method} ${e.path}`, error: e.error, where: e.where, plain: plainServerError(e.error), build: e.build ?? null });
    else {
      g.count += 1;
      if (Date.parse(e.at) > Date.parse(g.at)) Object.assign(g, { at: e.at, ref: e.ref, path: `${e.method} ${e.path}`, error: e.error, build: e.build ?? null });
    }
  }
  return [...by.values()].sort((a, b) => Date.parse(b.at) - Date.parse(a.at));
}

/** Which build an error happened on, against the live one: "on this build", "on an earlier build (abc1234)", or "" when either isn't
 * known (an error kept from before builds were recorded). */
export function errorBuild(build: string | null | undefined, live: string | null | undefined): string {
  if (!build || !live) return "";
  const n = Math.min(build.length, live.length, 40);
  if (n < 7) return "";
  return build.slice(0, n).toLowerCase() === live.slice(0, n).toLowerCase() ? "on this build" : `on an earlier build (${build.slice(0, 7)})`;
}

/** A known upstream fault in words, or null: the raw text stays beside it. */
export function plainServerError(text: string): string | null {
  const t = String(text ?? "");
  if (/RemoteProtocolError|Server disconnected|ConnectionResetError|connection (was )?(reset|closed)/i.test(t))
    return "A connection to an outside service (usually the database) dropped in the middle of a request; the user was asked to try again.";
  if (/ReadTimeout|timed out/i.test(t)) return "An outside service (usually the database) didn't answer in time.";
  if (/PoolTimeout/i.test(t)) return "Every database connection was busy, so the request waited too long.";
  return null;
}

/** The self-healing's rows for Overview (owner, 4 Nov: "Admin shows each auto-fix in a short history"): what is being fixed now, then
 * what happened in the last week, newest first, each as when · check · what happened ("IPOs · re-ran the job at 4 Nov 11:15 PM IST —
 * fixed"). */
export type FixRow = { key: string; at: string | null; name: string; to: string; what: string; tone: "ok" | "warn" | "plain" };
export function fixRows(af: AutofixStatus | undefined): FixRow[] {
  if (!af) return [];
  const now = af.trying.map((t): FixRow => ({ key: `t-${t.id}`, at: t.since, name: t.name, to: t.to, tone: "plain",
    what: `Being fixed: ${t.problem ?? "a problem"}.${t.tries ? ` Tried ${t.tries} of ${t.of} times.` : ""}${t.next && t.tries < t.of ? ` Next try ${quoteAt(t.next, IST)}.` : t.next ? "" : " Its next run retries it by itself."}` }));
  const past = af.history.map((h, i): FixRow => ({ key: `h-${i}`, at: h.at, name: h.name, to: h.to,
    tone: h.event === "fixed" ? "ok" : h.event === "escalated" ? "warn" : "plain",
    what: h.event === "fixed" ? `${h.text[0].toUpperCase()}${h.text.slice(1)}` : h.event === "escalated" ? `Couldn't fix it; ${h.text}` : `${h.text[0].toUpperCase()}${h.text.slice(1)}` }));
  return [...now, ...past];
}

/** owner, 26 Nov: the self-healing's theme notes (a theme's coverage, its companies' missing data) are the engine's to fix, never the
 * owner's by hand: Quality lists them, Needs your attention leaves them out. */
export function isEngineNote(id: string): boolean {
  return id.startsWith("theme-coverage:") || id.startsWith("theme-gaps:");
}
