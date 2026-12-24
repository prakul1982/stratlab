import { CFG } from "./config";
import { isOurs } from "./sentryFilter";

type Sentry = typeof import("@sentry/browser");
let loading: Promise<Sentry | null> | null = null;

/** Download the SDK and start it (once). */
function load(): Promise<Sentry | null> {
  loading ??= import("@sentry/browser").then((S) => {
    S.init({ dsn: CFG.SENTRY_DSN, environment: location.hostname,
      // nothing personal: no user fields, cookies, headers, bodies or query strings
      dataCollection: { userInfo: false, cookies: false, httpHeaders: false, httpBodies: [], urlQueryParams: false },
      ignoreErrors: ["ResizeObserver loop", "AbortError", "Failed to fetch", "Load failed", "NetworkError"],
      // seo161: an error from a browser extension's script, not the site's own (STRATLAB-WEB-6), isn't reported
      beforeSend: (event) => (isOurs(event) ? event : null) });
    return S;
  }).catch(() => null);
  return loading;
}

const NOISE = /ResizeObserver loop|AbortError|Failed to fetch|Load failed|NetworkError|dynamically imported module|importing a module script|loading chunk/i;

type How = "window" | "promise" | "page";
declare global { interface Window { __stratlabCrash?: (err: unknown, how: How) => void; __stratlabCrashes?: [unknown, How][] } }

/** A crash, to PostHog's error tracking. lib/analytics takes it once it has loaded (it sets window.__stratlabCrash);
 *  until then up to 10 wait in window.__stratlabCrashes. Nothing is imported from here, so no page downloads a file
 *  more for it. Dropped connections and failed downloads aren't the page's bugs and are left out. */
export function reportCrash(err: unknown, how: How) {
  if (NOISE.test(`${(err as Error)?.name ?? ""} ${(err as Error)?.message ?? err}`)) return;
  if (window.__stratlabCrash) { window.__stratlabCrash(err, how); return; }
  const waiting = (window.__stratlabCrashes ??= []);
  if (waiting.length < 10) waiting.push([err, how]);
}

let listening = false;

/** Crashes in the browser go to PostHog whether or not Sentry is set up. */
function listen() {
  if (listening) return;
  listening = true;
  window.addEventListener("error", (e) => { if (e.error) reportCrash(e.error, "window"); });    // a script error, not a failed image
  window.addEventListener("unhandledrejection", (e) => reportCrash(e.reason, "promise"));
}

/** Error alerts: only when a Sentry DSN is in config.js. The SDK (about 140 kB compressed) is downloaded when something first goes wrong, never with
 * a page: first on a visitor's pages (R6V-018), then on the signed-in app's too (S5, Release 225: until then it came 4 s after the page, LIVE12A-002,
 * while a phone was still reading the page's own figures). The error that woke it is reported once it has loaded, and so are the others that happen
 * while it downloads (WAITING_MAX at most) and the ones from before this file was here (`before`, kept by entry.tsx). Once it is loaded its own
 * handlers report, and the early ones stop (nothing twice). */
const WAITING_MAX = 10;

export function startErrorReports({ before = [] }: { before?: unknown[] } = {}) {
  listen();
  before.forEach((err) => reportCrash(err, "window"));
  if (!CFG.SENTRY_DSN) return;
  const waiting: unknown[] = [];
  const take = (err: unknown) => {
    if (!err) return;
    if (waiting.length < WAITING_MAX) waiting.push(err);
    if (waiting.length > 1) return;                     // the first one asks for the SDK
    void load().then((S) => {
      removeEventListener("error", onError);
      removeEventListener("unhandledrejection", onRejection);
      if (S) waiting.splice(0).forEach((x) => S.captureException(x));
    });
  };
  const onError = (e: ErrorEvent) => take(e.error);                 // a script error, not a failed image
  const onRejection = (e: PromiseRejectionEvent) => take(e.reason);
  addEventListener("error", onError);
  addEventListener("unhandledrejection", onRejection);
  before.forEach(take);
}
