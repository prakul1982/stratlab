import { useLayoutEffect, useRef } from "react";
/** The marker of a switch or a row of tabs: it stands under the chosen one (`sel`) and slides to the next. Its place is read from the choices themselves, so it is right at any
 * width, with any words. Gives the ref of the row; the row draws it from --mx, --my, --mw and --mh (blocks.css .kb-slide). */
export function useMarker<T extends HTMLElement>(at: string, sel: string) {
  const ref = useRef<T>(null);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const put = () => {
      const on = el.querySelector<HTMLElement>(sel);
      if (!on) { el.removeAttribute("data-marked"); return; }
      const s = el.style;
      s.setProperty("--mx", `${on.offsetLeft}px`); s.setProperty("--my", `${on.offsetTop}px`); s.setProperty("--mw", `${on.offsetWidth}px`); s.setProperty("--mh", `${on.offsetHeight}px`);
      // the first time it is put, not slid, into place
      if (!el.hasAttribute("data-marked")) { el.setAttribute("data-marked", "still"); requestAnimationFrame(() => el.isConnected && el.setAttribute("data-marked", "")); }
    };
    put();
    if (typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(put);
    ro.observe(el); for (const c of el.children) ro.observe(c);
    return () => ro.disconnect();
  }, [at, sel]);
  return ref;
}
