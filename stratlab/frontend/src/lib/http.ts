/* The smallest piece of talking to the server: the error type and a read that needs no account. Pages that anyone can
 * open (the landing page's prices, the policies, a shared verdict, the public library) use `publicGet`, so they don't
 * download the sign-in library just to ask a public question. */
import { CFG } from "./config";

/** What anyone sees when the server address (config.js) is missing: plain words, the developer detail goes to the console. */
export const NO_BACKEND_MESSAGE = "Check your connection and try again.";

export class ApiError extends Error {
  status = 0;
  code?: string;
  /** For a 422: each field the server turned down, with what's wrong in plain words and its limit (lib/validate). */
  fields?: Record<string, string>;
  /** For a 402: the plan its words send the reader to, so the toast adds that plan's price (DP2-022). */
  plan?: "basic" | "pro";
}

/** Public reads started before the page's code arrived (entry.tsx), each taken once by the page that asks for it. */
const early = new Map<string, Promise<unknown>>();

/** Start a public read now, while the page's code is still downloading (R8V-013: /library showed "Opening StratLab…"
 * for about 3 s, its one question to the server asked only after some forty files). The page's own `publicGet` for the
 * same address then takes this answer instead of asking again. */
// rel116 (site82: /public/data-online asked twice in CI): the prefetch's own code comes as a separate file, and when the app's start asked
// first (publicGet with nothing ahead) the prefetch then asked again; a path the app asked in the last RECENT_MS is not prefetched
const RECENT_MS = 30_000;
const asked = new Map<string, number>();

export function prefetchPublic(path: string): void {
  if (!CFG.API_BASE || early.has(path) || Date.now() - (asked.get(path) ?? -Infinity) < RECENT_MS) return;
  const got = readPublic(path);
  got.catch(() => undefined);             // a failure is the page's to report, when it asks
  early.set(path, got);
}

/** The server's answer to a public address, no sign-in. A failure is an `ApiError` with the server's own words. */
/** A plain POST with no sign-in, for a visitor (Help & feedback): the same answers and errors as publicGet. */
export const publicPost = <T = any>(path: string, body: unknown): Promise<T> =>
  readPublic<T>(path, undefined, { method: "POST", headers: { "Content-Type": "application/json", Accept: "application/json" }, body: JSON.stringify(body) });

export async function publicGet<T = any>(path: string, signal?: AbortSignal): Promise<T> {
  const ahead = early.get(path);
  if (ahead) {
    early.delete(path);                    // once: asking again (a retry, a later visit) reads afresh
    return ahead as Promise<T>;
  }
  asked.set(path, Date.now());
  return readPublic<T>(path, signal);
}

async function readPublic<T = any>(path: string, signal?: AbortSignal, init?: RequestInit): Promise<T> {
  if (!CFG.API_BASE) {
    const e = new ApiError(NO_BACKEND_MESSAGE);
    console.warn("StratLab: API_BASE is missing from config.js, so no request can be sent.");
    e.code = "no_backend";
    throw e;
  }
  let r: Response;
  try {
    // speed260: a read that finds nobody is asked again quietly while a release changes the server over (lib/reach, loaded only then: the landing
    // page's size); a post is sent once
    const ask = (s?: AbortSignal) => fetch(CFG.API_BASE + path, init ?? { headers: { Accept: "application/json" }, signal: s });
    const first = await ask(signal).catch((x) => { if (init || x?.name === "AbortError") throw x; return null; });
    if (first && (init || first.status < 502 || first.status > 504)) r = first;
    else {
      const got = await (await import("./reach")).reach(ask, { limitMs: 90_000, signal });
      r = got.r; got.read();
    }
  } catch (x) {
    if ((x as Error)?.name === "AbortError") throw x;
    const e = new ApiError("Can't reach the StratLab server. Check your connection and try again.");
    e.code = "network";
    throw e;
  }
  let payload: any = null;
  try { payload = await r.json(); } catch { /* empty body */ }
  if (!r.ok) {
    const d = payload?.detail;
    const e = new ApiError((d && (d.message || (typeof d === "string" ? d : ""))) || `Something went wrong (${r.status}). Try again.`);
    e.status = r.status;
    e.code = d?.code;
    throw e;
  }
  return payload as T;
}

/** Why a card has nothing to draw: the server's words, and whether it answered that there is nothing (404), which asking again can't change. */
export interface Unread { text: string; none: boolean }
export const unread = (e: unknown, words: string): Unread => ({ text: e instanceof Error && e.message ? e.message : words, none: (e as { status?: number } | null)?.status === 404 });
