import { useEffect, useState } from "react";

/** upd174 (the owner, 11 Dec: a theme summary still capped two releases after its fix, in a tab opened before the release): an open
 * tab learns when StratLab has been released again and offers one Reload. It compares the page's own main script with the one the site
 * serves now, at most every 15 minutes while the tab is in view (one small HTML request), and never reloads by itself. */
export const MAIN_SCRIPT = /<script type="module"[^>]*src="([^"]+)"/;
const EVERY_MS = 15 * 60 * 1000;

export function servedScript(html: string): string | null {
  const m = MAIN_SCRIPT.exec(html);
  return m ? m[1] : null;
}

function ownScript(): string | null {
  const el = document.querySelector<HTMLScriptElement>('script[type="module"][src*="/assets/"]');
  return el ? new URL(el.src, location.href).pathname : null;
}

export function UpdateBanner() {
  const [stale, setStale] = useState(false);
  useEffect(() => {
    const mine = ownScript();
    if (!mine) return;                       // the dev server (no built script): nothing to compare
    let last = Date.now();
    const check = async () => {
      if (document.visibilityState !== "visible" || Date.now() - last < EVERY_MS) return;
      last = Date.now();
      try {
        const r = await fetch("/", { cache: "no-store", credentials: "omit" });
        if (!r.ok) return;
        const now = servedScript(await r.text());
        if (now && now !== mine) setStale(true);
      } catch { /* offline: try again later */ }
    };
    const t = window.setInterval(check, 60 * 1000);
    document.addEventListener("visibilitychange", check);
    return () => { window.clearInterval(t); document.removeEventListener("visibilitychange", check); };
  }, []);
  if (!stale) return null;
  return (
    <div className="update-banner" role="status" data-testid="update-banner">
      <span>StratLab has been updated.</span>
      <button type="button" className="btn sm" onClick={() => location.reload()}>Reload</button>
    </div>
  );
}
