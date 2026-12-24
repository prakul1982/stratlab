/* How a read reaches the server (F7, F10, Release 225): asked again quietly when the connection fails, and never waited for without end. No imports,
 * so the unit tests run it as it is; lib/api.ts is the one caller.
 *
 * - A read (GET) that fails before the server has answered is asked again after 1.5 s and then after 4 s, before the page says anything: during a
 *   release the old server goes and the new one comes, and for some seconds every page said "couldn't be opened" (live, 24 Dec, 19:11 UTC). An
 *   answer that is an error is an answer: it is shown. A write is never sent twice: the server may have done it.
 * - A read with no answer ends after 30 s (the slow ones named below, 90 s; a file, 3 minutes to start), so the page's own "Try again" shows in
 *   place of a loading bar that never ends. That one is not asked again: the server is busy. */

export const RETRY_AFTER_MS = [1500, 4000];
export const READ_LIMIT_MS = 30_000, SLOW_LIMIT_MS = 90_000, FILE_LIMIT_MS = 180_000;

/** Reads that may take longer the first time: worked out from filings, price histories or many accounts' records while the page waits. */
const SLOW = /^\/(admin|tax|export|options|money\/(itr|us-tax|dividends|sip|mutual-funds|net-worth)|invest\/(funds|ipos|holders|groups)|research\/(company|deep|sector|theme-dive|compare|scan|screens|docs|holders|filings|results|rotation|breadth))([/?]|$)|^\/notebooks\/[^/?]+\/|[?&](refresh|open)=/;

export function readLimit(path: string, raw = false): number {
  return raw ? FILE_LIMIT_MS : SLOW.test(path) ? SLOW_LIMIT_MS : READ_LIMIT_MS;
}

export class NoAnswer extends Error {
  why: "network" | "timeout";
  constructor(why: "network" | "timeout") { super(why); this.why = why; }
}

type How = { limitMs: number; signal?: AbortSignal; wait?: (ms: number) => Promise<void>; online?: () => boolean };
const pause = (ms: number) => new Promise<void>((ok) => setTimeout(ok, ms));
const isOnline = () => typeof navigator === "undefined" || navigator.onLine !== false;

/** Ask (`ask` is given the signal that ends it) until there is an answer. Call `read()` once the answer's body is in: the time limit covers it too.
 *  Throws NoAnswer; when the caller itself stopped the read (`signal`), what the browser threw. */
export async function reach(ask: (signal: AbortSignal, attempt: number) => Promise<Response>, { limitMs, signal, wait = pause, online = isOnline }: How):
  Promise<{ r: Response; read: () => void; late: () => boolean }> {
  for (let attempt = 0; ; attempt++) {
    const end = new AbortController();
    let late = false;
    const stop = () => end.abort();
    if (signal?.aborted) stop(); else signal?.addEventListener("abort", stop, { once: true });
    const timer = setTimeout(() => { late = true; end.abort(); }, limitMs);
    try {
      // (the race: an answer asked before the app's code was here has no signal of ours to end it)
      const r = await Promise.race([ask(end.signal, attempt), new Promise<never>((_, no) => end.signal.addEventListener("abort", () => no(new NoAnswer("timeout")), { once: true }))]);
      return { r, read: () => clearTimeout(timer), late: () => late };
    } catch (e) {
      clearTimeout(timer);
      signal?.removeEventListener("abort", stop);
      if (signal?.aborted) throw e;
      if (late) throw new NoAnswer("timeout");
      if (attempt >= RETRY_AFTER_MS.length || !online()) throw new NoAnswer("network");
      await wait(RETRY_AFTER_MS[attempt]);
      if (signal?.aborted) throw e;
    }
  }
}
