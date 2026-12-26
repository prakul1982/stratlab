/* Safari refuses a page that changes its address more than 100 times in a few seconds (a slider dragged end to end) by throwing, and the page then fell over
 * (Release 247, the owner on a Mac: "screener page is crash when i am changing values in it"). Two rules, for every page: a control that moves fast writes its
 * address through `paced`, and a refusal is never thrown at the page: the newest address waits and goes in as soon as the browser takes it. */

/** True for the browser's "too many address changes", which says nothing is wrong with the address itself. */
const refused = (e: unknown) => (e as { name?: string } | null)?.name === "SecurityError";

export interface Win { history: History; location: { href: string }; setTimeout: (f: () => void, ms: number) => number; clearTimeout: (t: number) => void; tell: (state: unknown) => void }

/** Makes the history's replaceState safe to call as often as a page likes. `again`: how long to wait before trying the newest one again. */
export function guardAddress(w: Win, again = 1000) {
  const h = w.history, put = h.replaceState.bind(h), push = h.pushState.bind(h);
  let waiting: [unknown, string, (string | URL | null)?] | null = null, timer = 0;
  const drop = () => { waiting = null; if (timer) w.clearTimeout(timer); timer = 0; };
  const retry = () => {
    timer = 0;
    if (!waiting) return;
    const [state, , url] = waiting;
    try { put(state, "", url); } catch (e) { if (refused(e)) timer = w.setTimeout(retry, again); else drop(); return; }
    waiting = null;
    w.tell(state);              // the router reads the address again: it was told of this one while the browser still held the last
  };
  h.replaceState = (state: unknown, title: string, url?: string | URL | null) => {
    try { put(state, title, url); drop(); } catch (e) {
      if (!refused(e) || (url != null && new URL(String(url), w.location.href).origin !== new URL(w.location.href).origin)) throw e;
      waiting = [state, title, url];
      if (!timer) timer = w.setTimeout(retry, again);
    }
  };
  // a page left while an address waited: that address was the old page's
  h.pushState = (state: unknown, title: string, url?: string | URL | null) => { drop(); push(state, title, url); };
  return drop;
}

/** The guard on this window, once, before the router starts (main.tsx, visitorMain.tsx). */
export const guardThisPage = () => void guardAddress({ history: window.history, location: window.location, setTimeout: (f, ms) => window.setTimeout(f, ms), clearTimeout: (t) => window.clearTimeout(t),
  tell: (state) => window.dispatchEvent(new PopStateEvent("popstate", { state })) });

/** Runs the newest of many calls: the first at once, then at most one each `gap` ms, and always the last. `stop` forgets one that waits. */
export function paced(gap = 500, now: () => number = Date.now, later: (f: () => void, ms: number) => unknown = setTimeout, cancel: (t: never) => void = clearTimeout as never) {
  let last = -Infinity, timer: unknown = null;
  const stop = () => { if (timer != null) cancel(timer as never); timer = null; };
  const run = (f: () => void) => {
    stop();
    const wait = last + gap - now();
    if (wait <= 0) { last = now(); f(); } else timer = later(() => { timer = null; last = now(); f(); }, wait);
  };
  return Object.assign(run, { stop });
}
