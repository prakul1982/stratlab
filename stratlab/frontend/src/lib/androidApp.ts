/* feat112: the Android app (a Trusted Web Activity that opens stratlab.studio) is told apart from the website by its start address,
 * /?source=android-app (public/site.webmanifest's start_url, and the address android/ launches). The answer is kept in session storage
 * for the rest of the session, so it holds on pages that drop the query. Google Play's payments policy: a digital subscription bought on
 * the website is not sold inside the app, so in the app the buy buttons are hidden and the page says where the plan is managed. */
export const ANDROID_KEY = "stratlab.android-app";
export const MANAGE_LINE = "Manage your plan on stratlab.studio";

type Where = { search?: string; referrer?: string; store?: Pick<Storage, "getItem" | "setItem"> | null };

/** True inside the Android app. `where` is for tests; the browser's own page, referrer and sessionStorage by default. */
export function inAndroidApp(where?: Where): boolean {
  const search = where?.search ?? (typeof location !== "undefined" ? location.search : "");
  const referrer = where?.referrer ?? (typeof document !== "undefined" ? document.referrer : "");
  let store: Where["store"] = where?.store;
  if (store === undefined) { try { store = typeof sessionStorage !== "undefined" ? sessionStorage : null; } catch { store = null; } }
  const fresh = /[?&]source=android-app(&|$)/.test(search) || referrer.startsWith("android-app://");
  try {
    if (fresh) { store?.setItem(ANDROID_KEY, "1"); return true; }
    return store?.getItem(ANDROID_KEY) === "1";
  } catch { return fresh; }
}
