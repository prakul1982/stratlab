import { AuthClient } from "@supabase/auth-js";
import { fieldWords, invalidField, invalidText, serverProblems } from "./validate";
import { CFG, sessionKey } from "./config";
import { analyticsOff } from "./analyticsGate";
import { ApiError, NO_BACKEND_MESSAGE } from "./http";
import { viewAsHeaders } from "./viewAs";
import { hasSavedSession } from "./entry";
import { callEnded, callStarted } from "./inflight";
import { NoAnswer, reach, readLimit } from "./reach";


export { CFG } from "./config";
export { ApiError } from "./http";

// Only sign-in is used, so the standalone auth client is loaded rather than the whole Supabase client (database,
// storage, realtime): the same settings the full client would use, down to the storage key, so saved logins carry over.
const sbBase = new URL((CFG.SUPABASE_URL || "http://localhost").replace(/\/?$/, "/"));
const sbKey = CFG.SUPABASE_ANON_KEY || "missing";
/** Where the saved login lives in localStorage. */
export const SESSION_KEY = sessionKey();
export const supabase = {
  auth: new AuthClient({
    url: new URL("auth/v1", sbBase).href,
    headers: { Authorization: `Bearer ${sbKey}`, apikey: sbKey },
    storageKey: SESSION_KEY,
    // PKCE (SECMEM 1b): Google comes back with a one-time code in the query, which the library trades for the session and
    // then takes out of the address; the implicit flow put the session's tokens themselves in the address after a #, where
    // the browser's history and anything reading the address could see them. The emailed reviewer links follow (entry.ts).
    autoRefreshToken: true, persistSession: true, detectSessionInUrl: true, flowType: "pkce",
  }),
};


/** `file` sends a file as the request body itself (no JSON, no base64), for uploads too big to wrap. */
type Opts = { method?: string; body?: unknown; raw?: boolean; file?: Blob; /** feat111: one family member's id for this call alone (Settings → Family). */ member?: string; /** Stops the request (a live stream the page has left). */ signal?: AbortSignal };

/** feat111: the family member a page is showing ("" or "me": the account's own), set by the page's member switcher while it is open and sent
 * as X-Member on the calls that hold a person's own figures (holdings, funds, net worth, calendar, tax, the statement inbox). */
let scope = "";
export function setMemberScope(id: string) { scope = id === "me" ? "" : id; }
const PER_PERSON = /^\/(holdings|tax|money\/(mutual-funds|net-worth|calendar|itr|dividends|advance-tax|ltcg|us-tax)|connect($|\?|\/inbox|\/statement))([/?]|$)/;

let onUnauthorized: () => void = () => {};
let onOffline: () => void = () => {};
export function setApiHandlers(h: { unauthorized: () => void; offline: () => void }) {
  onUnauthorized = h.unauthorized;
  onOffline = h.offline;
}

/** The account asked for while the app's code downloaded (lib/accountEarly.ts, LIVE13B-004), taken once by the first GET of /me with the same
 * token, and only while fresh; read from the window so this file doesn't depend on that one. Release 237: only by the app's first read of that
 * path, and never one asked before a write ended (`wroteAt`). The early code can come after the app has asked for itself; its answer then waited here
 * and was given to the refresh after a payment, a pass or a price change, which showed the account as it was before. */
const readOnce = new Set<string>();
let wroteAt = 0;
function takeEarlyMe(path: string, method: string, token: string | undefined): Promise<Response> | null {
  type Early = { token: string; at: number; got: Promise<Response> };
  const w = window as unknown as { __stratlabEarlyMe?: Early | null; __stratlabEarlyReads?: Record<string, Early | undefined> };
  if (method !== "GET") return null;
  const first = !readOnce.has(path);
  readOnce.add(path);
  // site81: the page's first reads public/early.js asked beside /me (the app-wide lists, Trade's strip), each taken once the same way
  const e = path === "/me" ? w.__stratlabEarlyMe : w.__stratlabEarlyReads?.[path];
  if (!e) return null;
  if (path === "/me") w.__stratlabEarlyMe = null; else delete w.__stratlabEarlyReads![path];
  return first && e.at > wroteAt && e.token === token && Date.now() - e.at < 30_000 ? e.got : null;
}

/** site81: a public read public/early.js asked as /config.js ran (a saved sign-in's /public/data-online), taken once while fresh (30 s), as the
 * page's own publicGet would answer it; null when there is none. Here, in the app's code, so a visitor's download is unchanged. */
export function bootPublic<T>(path: string): Promise<T> | null {
  const w = window as unknown as { __stratlabEarlyPublic?: Record<string, { at: number; got: Promise<Response> } | undefined> };
  const e = w.__stratlabEarlyPublic?.[path];
  if (!e || Date.now() - e.at >= 30_000) return null;
  delete w.__stratlabEarlyPublic![path];
  return e.got.then(async (r) => {
    const body = await r.json().catch(() => null);
    if (!r.ok) { const x = new ApiError(body?.detail?.message || `Something went wrong (${r.status}). Try again.`); x.status = r.status; throw x; }
    return body as T;
  }, () => { const x = new ApiError("Can't reach the StratLab server. Check your connection and try again."); x.code = "network"; throw x; });
}

/** Every call to the server, counted while it is out (lib/inflight: a page's later cards start once the first screen's are back). */
export function api<T = any>(path: string, opts: Opts = {}): Promise<T> {
  callStarted();
  return send<T>(path, opts).finally(callEnded);
}

/* S7 (Release 225): two parts of a page that ask for the same thing at the same moment (Invest's own results, its company actions and the market's
 * results each went out twice) share one call; each gets its own copy, so neither sees what the other does with it. Only while the call is out, for
 * the same sign-in, view and family member; a write ends the sharing, so what is asked after it is read after it. */
const sharing = new Map<string, Promise<unknown>>();
const copy = <T,>(x: T): T => (x === null || typeof x !== "object" ? x : typeof structuredClone === "function" ? structuredClone(x) : JSON.parse(JSON.stringify(x)));
function shared<T>(key: string, ask: () => Promise<T>): Promise<T> {
  const out = sharing.get(key) as Promise<T> | undefined;
  if (out) return out.then(copy);
  const mine = ask();
  sharing.set(key, mine);
  const end = () => { if (sharing.get(key) === mine) sharing.delete(key); };
  mine.then(end, end);
  return mine.then((x) => x);        // a step after the copies are made, so nobody copies what the first has already changed
}

/** What a page says when no answer came: the connection failed, or the server took too long. */
function noAnswer(x: unknown): ApiError {
  const slow = x instanceof NoAnswer && x.why === "timeout";
  const e = new ApiError(slow ? "StratLab is taking too long to answer. Try again in a moment." : "Can't reach the StratLab server. Check your connection and try again.");
  e.code = slow ? "timeout" : "network";
  return e;
}

async function send<T = any>(path: string, { method = "GET", body, raw = false, file, signal, member }: Opts = {}): Promise<T> {
  if (!CFG.API_BASE) {
    const e = new ApiError(NO_BACKEND_MESSAGE);
    console.warn("StratLab: API_BASE is missing from config.js, so no request can be sent.");
    e.code = "no_backend";
    throw e;
  }
  const { data } = await supabase.auth.getSession();
  const token = data.session?.access_token;
  // a saved sign-in the sign-in service couldn't renew just now: not a request without a token (the 401 would sign the person out)
  if (!token && hasSavedSession(CFG.SUPABASE_URL, (() => { try { return localStorage; } catch { return null; } })())) {
    const e = new ApiError("Can't reach the sign-in service. Check your connection and try again.");
    e.code = "network";
    throw e;
  }
  const headers: Record<string, string> = {
    // conv101 (T3): a browser left out of analytics (Do Not Track, a robot, StratLab's own device) says so, and the server then records no
    // event of its own for the call either (a sign-up, a checkout step)
    "Content-Type": file ? "application/octet-stream" : "application/json", ...(token ? { Authorization: `Bearer ${token}`, ...viewAsHeaders() } : {}),
    ...(analyticsOff() ? { "X-Analytics": "off" } : {}), ...(token && (member || (scope && PER_PERSON.test(path))) ? { "X-Member": member || scope } : {}) };
  const go = () => answer<T>(path, { method, body, raw, file, signal }, headers, token);
  if (method !== "GET") {
    const wrote = () => { sharing.clear(); wroteAt = Date.now(); };
    wrote();
    return go().finally(wrote);
  }
  return raw || signal ? go() : shared(`${path}\n${JSON.stringify(headers)}`, go);
}

async function answer<T>(path: string, { method = "GET", body, raw, file, signal }: Opts, headers: Record<string, string>, token: string | undefined): Promise<T> {
  const request = (signal?: AbortSignal) => fetch(CFG.API_BASE + path, {
    method, headers,
    body: file ?? (body === undefined ? undefined : JSON.stringify(body)),
    signal,
  });
  let r: Response, read: (() => void) | undefined, late: (() => boolean) | undefined;
  try {
    // F7, F10 (Release 225): a read is asked again quietly when the connection fails, and ends at its time limit; a write is sent once (lib/reach)
    if (method === "GET") ({ r, read, late } = await reach((s, n) => (n === 0 ? takeEarlyMe(path, method, token) : null) ?? request(s), { limitMs: readLimit(path, raw), signal }));
    else r = await request(signal);
  } catch (x) { throw noAnswer(x); }
  if (raw && r.ok) { read?.(); return r as unknown as T; }
  let payload: any = null;
  try {
    payload = await r.json();
  } catch {
    if (late?.()) throw noAnswer(new NoAnswer("timeout"));
    /* empty body */
  }
  read?.();
  if (!r.ok) {
    const d = payload?.detail;
    const msg = (d && (d.message || (typeof d === "string" ? d : ""))) ||
      (Array.isArray(d) ? invalidMessage(d) : "") ||
      `Something went wrong (${r.status}). Try again.`;
    const e = new ApiError(msg);
    e.status = r.status;
    e.code = d?.code;
    if (d?.plan === "basic" || d?.plan === "pro") e.plan = d.plan;
    if (Array.isArray(d)) e.fields = serverProblems(d);
    else if (d && typeof d.fields === "object" && d.fields) e.fields = d.fields;      // a check of the server's own, per field (LIVE1B-003)
    if (r.status === 401) onUnauthorized();
    if (d?.code === "data_offline") onOffline();
    throw e;
  }
  return payload as T;
}

const FIELD_HELP: Record<string, string> = {
  alert_email: "That email address doesn't look right.",
  telegram_chat_id: "The Telegram chat ID is a number, like 123456789 (from @userinfobot).",
  endpoint: "This browser's notification service isn't supported.",
};

/** A readable message for FastAPI's list of invalid fields: the field named, with its limit ("Check the quantity:
 * enter at most 1,00,00,00,000."). A page that shows problems under its boxes reads `ApiError.fields` instead. */
function invalidMessage(items: { loc?: (string | number)[]; type?: string; msg?: string; ctx?: Record<string, unknown> }[]): string {
  for (const it of items) {
    const field = [...(it.loc ?? [])].reverse().find((x) => typeof x === "string" && FIELD_HELP[x as string]);
    if (field) return FIELD_HELP[field as string];
  }
  const first = items[0];
  const f = first ? invalidField(first) : null;
  if (first && f) return `Check the ${fieldWords(f)}: ${invalidText(first).replace(/^./, (c) => c.toLowerCase())}`;
  // a rule over more than one box ("The backtest's start has to come before its end."): the server's own words (Release 225: "Some settings are out of
  // range" named neither)
  const own = first?.type === "value_error" ? /^Value error, (.{10,200}\.)$/.exec(first.msg ?? "")?.[1] : null;
  if (own) return own;
  return "Some settings are out of range. Check the numbers and try again.";
}

/** A file or a drawn image as a base64 data URL, the way the server takes uploads in a JSON body. */
export function dataUrl(blob: Blob): Promise<string> {
  return new Promise((ok, bad) => {
    const r = new FileReader();
    r.onload = () => ok(String(r.result));
    r.onerror = () => bad(new Error("That file couldn't be read. Pick it again."));
    r.readAsDataURL(blob);
  });
}

export async function loadRazorpay(): Promise<void> {
  if (window.Razorpay) return;
  await new Promise<void>((resolve, reject) => {
    const s = document.createElement("script");
    s.src = "https://checkout.razorpay.com/v1/checkout.js";
    s.onload = () => resolve();
    s.onerror = () => reject(new Error("Couldn't load the payment window. Check your connection."));
    document.head.appendChild(s);
  });
}
