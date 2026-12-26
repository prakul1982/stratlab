import { useLayoutEffect, useState } from "react";

/** A picture's own width (and height, when its box has one), read before the first paint and followed as the page changes. The box may come later than the
 * picture's own first render (its data was still on the way): it is measured the moment it is there, so no picture stays empty for it. */
export function useSize<T extends HTMLElement>() {
  const [el, ref] = useState<T | null>(null);
  const [size, setSize] = useState({ w: 0, h: 0 });
  useLayoutEffect(() => {
    if (!el) return;
    el.dataset.sized = "";                    // until it is drawn again its picture is no wider than the box (styles.css)
    const read = () => { const w = Math.floor(el.clientWidth), h = Math.floor(el.clientHeight); setSize((s) => (s.w === w && s.h === h ? s : { w, h })); };
    read();
    if (typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(read);
    ro.observe(el);
    return () => ro.disconnect();
  }, [el]);
  return [ref, size, el] as const;
}
