import { useLayoutEffect, useRef, useState } from "react";

/** A picture's own width (and height, when its box has one), read before the first paint and followed as the page changes. */
export function useSize<T extends HTMLElement>() {
  const ref = useRef<T>(null);
  const [size, setSize] = useState({ w: 0, h: 0 });
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const read = () => { const w = Math.floor(el.clientWidth), h = Math.floor(el.clientHeight); setSize((s) => (s.w === w && s.h === h ? s : { w, h })); };
    read();
    if (typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(read);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, size] as const;
}
